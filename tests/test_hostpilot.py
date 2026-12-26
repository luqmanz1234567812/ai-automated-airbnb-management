import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from hostpilot.ai import GuestEmail
from hostpilot.calendar_sync import parse_ical, sync_property
from hostpilot.cleaning import schedule_cleanings
from hostpilot.config import Config
from hostpilot.db import DB
from hostpilot.inbox import handle_email
from hostpilot.mailer import Incoming, Mailer
from hostpilot.pricing import recommend

T = date.today()


def ics(*stays):
    ev = "".join(
        f"BEGIN:VEVENT\nDTSTART;VALUE=DATE:{(T+timedelta(days=a)):%Y%m%d}\nDTEND;VALUE=DATE:{(T+timedelta(days=b)):%Y%m%d}\n"
        f"SUMMARY:Reserved\nUID:u{a}\nEND:VEVENT\n" for a, b in stays)
    return f"BEGIN:VCALENDAR\n{ev}END:VCALENDAR\n"


def make(dry_run=False):
    d = tempfile.mkdtemp()
    cfg = Config.model_validate({
        "owner": {"name": "Alex Rivera", "email": "owner@x.com"}, "data_dir": d,
        "autopilot": {"dry_run": dry_run},
        "properties": [{"id": "p", "name": "Beach", "base_price": 100, "min_price": 50, "max_price": 300,
                        "cleaners": [{"name": "Maria", "email": "maria@x.com"}]}]})
    sent = []
    db = DB(Path(d, "t.db"))
    return cfg, db, Mailer(cfg, db, transport=lambda *a: sent.append(a)), sent


class FakeBrain:
    def __init__(self, **kw):
        self.r = GuestEmail(**({"is_guest_message": True, "property_id": "p", "guest_name": "G", "guest_message": "hi",
                                "category": "question", "reply": "Hello", "confidence": 0.95,
                                "needs_human": False, "reason": ""} | kw))

    def read_email(self, *a):
        return self.r


MAIL = Incoming("<1>", "automated@airbnb.com", "t@reply.airbnb.com", "Re: stay", "G: hi")


class Tests(unittest.TestCase):
    def test_ical_folded_lines_and_blocks(self):
        text = ("BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270101\r\nDTEND;VALUE=DATE:20270104\r\nSUMMARY:Reserved\r\n"
                "UID:abc\r\nDESCRIPTION:Reservation URL: https://www.airbnb.com/hosting/reservations/details/HM1\\nPhone Nu\r\n"
                " mber (Last 4 Digits): 1234\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270110\r\n"
                "DTEND;VALUE=DATE:20270112\r\nSUMMARY:Airbnb (Not available)\r\nUID:blk\r\nEND:VEVENT\r\n")
        a, b = parse_ical(text)
        self.assertEqual((a.start, a.end, a.phone_last4), (date(2027, 1, 1), date(2027, 1, 4), "1234"))
        self.assertTrue(a.is_reservation)
        self.assertFalse(b.is_reservation)

    def test_confident_question_is_auto_answered(self):
        cfg, db, m, sent = make()
        self.assertEqual(handle_email(cfg, db, FakeBrain(), m, MAIL), "auto_replied")
        self.assertEqual(sent[0][0], "t@reply.airbnb.com")

    def test_money_topics_always_escalate_even_if_model_is_confident(self):
        cfg, db, m, sent = make()
        r = handle_email(cfg, db, FakeBrain(category="refund_or_discount", confidence=0.99), m, MAIL)
        self.assertEqual(r, "escalated")
        self.assertIn("owner@x.com", [s[0] for s in sent])

    def test_low_confidence_goes_to_owner_not_guest(self):
        cfg, db, m, sent = make()
        handle_email(cfg, db, FakeBrain(confidence=0.5), m, MAIL)
        self.assertEqual([s[0] for s in sent], ["owner@x.com"])

    def test_duplicate_email_processed_once(self):
        cfg, db, m, sent = make()
        handle_email(cfg, db, FakeBrain(), m, MAIL)
        self.assertEqual(handle_email(cfg, db, FakeBrain(), m, MAIL), "duplicate")

    def test_dry_run_sends_nothing(self):
        cfg, db, m, sent = make(dry_run=True)
        handle_email(cfg, db, FakeBrain(), m, MAIL)
        self.assertEqual(sent, [])
        self.assertEqual(db.q("SELECT sent FROM outbox")[0]["sent"], 0)

    def test_cleaning_turnover_and_cancellation(self):
        cfg, db, m, sent = make()
        sync_property(db, "p", ics((1, 3), (3, 5)))
        schedule_cleanings(cfg, db, m)
        rows = db.q("SELECT date, same_day_turnover FROM cleanings ORDER BY date")
        self.assertEqual([(r["date"], r["same_day_turnover"]) for r in rows],
                         [((T+timedelta(days=3)).isoformat(), 1), ((T+timedelta(days=5)).isoformat(), 0)])
        sync_property(db, "p", ics((1, 3)))  # second booking cancelled
        schedule_cleanings(cfg, db, m)
        self.assertEqual(db.q("SELECT COUNT(*) n FROM cleanings WHERE status='cancelled'")[0]["n"], 1)
        self.assertTrue(any("CANCELLED" in s[1] for s in sent))

    def test_pricing_respects_bounds_and_skips_booked(self):
        cfg, db, m, _ = make()
        sync_property(db, "p", ics((10, 12), (13, 15)))
        tips = {t.day: t for t in recommend(db, cfg.properties[0])}
        self.assertNotIn(T + timedelta(days=10), tips)
        self.assertIn("gap", tips[T + timedelta(days=12)].why)
        self.assertTrue(all(50 <= t.price <= 300 for t in tips.values()))


if __name__ == "__main__":
    unittest.main()
