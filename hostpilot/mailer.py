"""Email in (IMAP: Airbnb notification emails) and out (SMTP).
Every outgoing email goes through the outbox, so dry-run mode sends nothing."""
from __future__ import annotations

import email
import imaplib
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import parseaddr

from .config import Config
from .db import DB, now


@dataclass
class Incoming:
    email_id: str
    from_addr: str
    reply_to: str
    subject: str
    body: str


def _plain_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
        for part in msg.walk():  # fall back to HTML stripped crudely
            if part.get_content_type() == "text/html":
                import re
                html = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                return re.sub(r"<[^>]+>", " ", html)
        return ""
    return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "replace")


def fetch_airbnb_emails(cfg: Config) -> list[Incoming]:
    """Unread emails from airbnb.com. They are left unread-flag-cleared after fetching."""
    out: list[Incoming] = []
    with imaplib.IMAP4_SSL(cfg.email.imap_host) as box:
        box.login(cfg.email.username, cfg.email.password)
        box.select("INBOX")
        _, ids = box.search(None, '(UNSEEN FROM "airbnb.com")')
        for num in ids[0].split():
            _, data = box.fetch(num, "(RFC822)")
            msg = email.message_from_bytes(data[0][1])
            out.append(Incoming(
                email_id=msg.get("Message-ID", f"imap-{num.decode()}"),
                from_addr=parseaddr(msg.get("From", ""))[1],
                reply_to=parseaddr(msg.get("Reply-To", "") or msg.get("From", ""))[1],
                subject=msg.get("Subject", ""),
                body=_plain_body(msg)[:20000],
            ))
    return out


class Mailer:
    def __init__(self, cfg: Config, db: DB, transport=None):
        self.cfg, self.db = cfg, db
        self.transport = transport  # tests/demo pass a fake; None = real SMTP

    def send(self, to: str, subject: str, body: str, kind: str) -> None:
        dry = self.cfg.autopilot.dry_run
        sent = 0
        if not dry:
            if self.transport:
                self.transport(to, subject, body)
            else:
                m = EmailMessage()
                m["From"], m["To"], m["Subject"] = self.cfg.email.username, to, subject
                m.set_content(body)
                with smtplib.SMTP_SSL(self.cfg.email.smtp_host, self.cfg.email.smtp_port) as s:
                    s.login(self.cfg.email.username, self.cfg.email.password)
                    s.send_message(m)
            sent = 1
        self.db.x("INSERT INTO outbox (to_addr, subject, body, kind, sent, created) VALUES (?,?,?,?,?,?)",
                  (to, subject, body, kind, sent, now()))
        self.db.log("email", f"{'SENT' if sent else 'DRY-RUN (not sent)'} [{kind}] to {to}: {subject}")
