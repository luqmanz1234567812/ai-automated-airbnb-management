"""Guest messaging: read each Airbnb email, auto-reply when safe, escalate otherwise."""
from __future__ import annotations

from .ai import ALWAYS_ESCALATE
from .config import Config
from .db import DB, now
from .mailer import Incoming, Mailer


def handle_email(cfg: Config, db: DB, brain, mailer: Mailer, m: Incoming) -> str:
    if db.q("SELECT 1 FROM messages WHERE email_id=?", (m.email_id,)):
        return "duplicate"
    history = [dict(r) for r in db.q(
        "SELECT direction, body FROM messages WHERE thread=? ORDER BY id", (m.reply_to,))]
    try:
        r = brain.read_email(m.subject, m.body, history)
    except Exception as e:  # never lose a guest message because the AI failed
        mailer.send(cfg.owner.email, f"[HostPilot] Couldn't process: {m.subject}",
                    f"Error: {e}\n\nReply to the guest yourself in the Airbnb app.\n\n{m.body[:3000]}", "escalation")
        db.x("INSERT INTO messages (email_id, thread, direction, body, status, note, created) VALUES (?,?,?,?,?,?,?)",
             (m.email_id, m.reply_to, "guest", m.body[:4000], "error", str(e), now()))
        return "error"

    if not r.is_guest_message:
        db.x("INSERT INTO messages (email_id, thread, direction, body, category, status, note, created) "
             "VALUES (?,?,?,?,?,?,?,?)", (m.email_id, m.reply_to, "system", m.subject, r.category, "ignored", r.reason, now()))
        return "ignored"

    escalate = (r.needs_human or r.category in ALWAYS_ESCALATE
                or r.confidence < cfg.autopilot.min_confidence or not cfg.autopilot.auto_send_replies)
    db.x("INSERT INTO messages (email_id, thread, property_id, guest_name, direction, body, category, confidence, status, note, created) "
         "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
         (m.email_id, m.reply_to, r.property_id, r.guest_name, "guest", r.guest_message, r.category,
          r.confidence, "escalated" if escalate else "answered", r.reason, now()))

    urgent = r.category == "safety_emergency"
    if not escalate:
        mailer.send(m.reply_to, f"Re: {m.subject}", r.reply, "guest_reply")
        db.x("INSERT INTO messages (thread, property_id, guest_name, direction, body, status, created) VALUES (?,?,?,?,?,?,?)",
             (m.reply_to, r.property_id, r.guest_name, "host", r.reply, "sent", now()))
        return "auto_replied"

    # Holding reply for urgent/complaint cases so the guest isn't left waiting, then alert owner.
    if r.reply and r.category in ALWAYS_ESCALATE and cfg.autopilot.auto_send_replies:
        mailer.send(m.reply_to, f"Re: {m.subject}", r.reply, "guest_holding_reply")
        db.x("INSERT INTO messages (thread, property_id, guest_name, direction, body, status, created) VALUES (?,?,?,?,?,?,?)",
             (m.reply_to, r.property_id, r.guest_name, "host", r.reply, "sent", now()))
    mailer.send(
        cfg.owner.email,
        f"[HostPilot]{' URGENT' if urgent else ''} {r.guest_name} ({r.property_id}): {r.category.replace('_', ' ')}",
        f"Why you're seeing this: {r.reason}\nConfidence: {r.confidence:.0%}\n\n"
        f"Guest said:\n{r.guest_message}\n\nSuggested reply (edit and send from the Airbnb app):\n{r.reply}\n",
        "escalation")
    return "escalated"


def process_inbox(cfg: Config, db: DB, brain, mailer: Mailer, emails: list[Incoming]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for m in emails:
        result = handle_email(cfg, db, brain, mailer, m)
        counts[result] = counts.get(result, 0) + 1
    if emails:
        db.log("inbox", f"processed {len(emails)} email(s): {counts}")
    return counts
