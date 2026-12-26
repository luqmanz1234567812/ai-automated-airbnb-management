"""Pull reservations from each listing's Airbnb iCal export (the one official,
free, read-only feed Airbnb gives every host)."""
from __future__ import annotations

import re
import urllib.request
from dataclasses import dataclass
from datetime import date

from .db import DB, now


@dataclass
class Booking:
    uid: str
    start: date  # check-in day
    end: date    # check-out day
    summary: str
    details_url: str
    phone_last4: str

    @property
    def is_reservation(self) -> bool:
        # Airbnb marks real stays "Reserved"; host blocks are "Airbnb (Not available)".
        return "not available" not in self.summary.lower()


def _d(value: str) -> date:
    v = value.strip()[:8]
    return date(int(v[:4]), int(v[4:6]), int(v[6:8]))


def parse_ical(text: str) -> list[Booking]:
    # unfold folded lines (RFC 5545: continuation lines start with a space/tab)
    text = re.sub(r"\r?\n[ \t]", "", text)
    out: list[Booking] = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        fields: dict[str, str] = {}
        for line in block.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                fields[k.split(";")[0].upper()] = v.strip()
        if "DTSTART" not in fields or "DTEND" not in fields:
            continue
        desc = fields.get("DESCRIPTION", "").replace("\\n", "\n").replace("\\,", ",")
        url = re.search(r"https?://\S+", desc)
        phone = re.search(r"Last 4 Digits\)?:\s*(\d{4})", desc)
        out.append(Booking(
            uid=fields.get("UID", fields["DTSTART"] + fields["DTEND"]),
            start=_d(fields["DTSTART"]), end=_d(fields["DTEND"]),
            summary=fields.get("SUMMARY", ""),
            details_url=url.group(0) if url else "",
            phone_last4=phone.group(1) if phone else "",
        ))
    return out


def fetch_ical(url: str) -> str:
    if url.startswith("file://") or not url.startswith("http"):
        with open(url.removeprefix("file://")) as f:
            return f.read()
    req = urllib.request.Request(url, headers={"User-Agent": "hostpilot/0.1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def sync_property(db: DB, prop_id: str, ical_text: str) -> dict[str, list[str]]:
    """Upsert bookings; mark ones that vanished from the feed as cancelled."""
    today = date.today()
    seen: set[str] = set()
    changes: dict[str, list[str]] = {"new": [], "changed": [], "cancelled": []}
    for b in parse_ical(ical_text):
        if not b.is_reservation or b.end < today:
            continue
        b.uid = f"{prop_id}:{b.uid}"  # namespace per listing so IDs can never collide
        seen.add(b.uid)
        row = db.q("SELECT * FROM reservations WHERE uid=?", (b.uid,))
        if not row:
            db.x("INSERT INTO reservations VALUES (?,?,?,?,?,?,?,'active',?,?)",
                 (b.uid, prop_id, b.start.isoformat(), b.end.isoformat(), b.summary,
                  b.details_url, b.phone_last4, now(), now()))
            changes["new"].append(b.uid)
        else:
            r = row[0]
            if (r["start"], r["end"], r["status"]) != (b.start.isoformat(), b.end.isoformat(), "active"):
                changes["changed"].append(b.uid)
            db.x("UPDATE reservations SET start=?, end=?, status='active', last_seen=? WHERE uid=?",
                 (b.start.isoformat(), b.end.isoformat(), now(), b.uid))
    for r in db.q("SELECT uid FROM reservations WHERE property_id=? AND status='active' AND end>=?",
                  (prop_id, today.isoformat())):
        if r["uid"] not in seen:
            db.x("UPDATE reservations SET status='cancelled' WHERE uid=?", (r["uid"],))
            changes["cancelled"].append(r["uid"])
    for kind, uids in changes.items():
        if uids:
            db.log("calendar", f"{prop_id}: {len(uids)} {kind} reservation(s)")
    return changes
