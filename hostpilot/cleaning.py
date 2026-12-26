"""Cleaning schedule: one cleaning per checkout, cleaner notified, reminded the day before."""
from __future__ import annotations

from datetime import date, timedelta

from .config import Config
from .db import DB
from .mailer import Mailer


def schedule_cleanings(cfg: Config, db: DB, mailer: Mailer, today: date | None = None) -> None:
    today = today or date.today()
    for p in cfg.properties:
        res = db.q("SELECT * FROM reservations WHERE property_id=? AND end>=? ORDER BY start",
                   (p.id, today.isoformat()))
        active = [r for r in res if r["status"] == "active"]
        checkins = {r["start"] for r in active}
        cleaner = p.cleaners[0] if p.cleaners else None

        for r in active:
            same_day = int(r["end"] in checkins)
            existing = db.q("SELECT * FROM cleanings WHERE reservation_uid=?", (r["uid"],))
            if existing and existing[0]["date"] == r["end"] and existing[0]["status"] == "scheduled":
                if existing[0]["same_day_turnover"] != same_day:
                    db.x("UPDATE cleanings SET same_day_turnover=? WHERE id=?", (same_day, existing[0]["id"]))
                continue
            if existing:  # dates changed
                db.x("UPDATE cleanings SET date=?, same_day_turnover=?, status='scheduled', notified=0, reminded=0 WHERE id=?",
                     (r["end"], same_day, existing[0]["id"]))
            else:
                db.x("INSERT INTO cleanings (reservation_uid, property_id, date, cleaner, same_day_turnover) VALUES (?,?,?,?,?)",
                     (r["uid"], p.id, r["end"], cleaner.name if cleaner else "", same_day))
            db.log("cleaning", f"{p.id}: cleaning on {r['end']}{' (SAME-DAY TURNOVER)' if same_day else ''}")

        # cancelled bookings -> cancel their cleaning
        for r in res:
            if r["status"] == "cancelled":
                for c in db.q("SELECT * FROM cleanings WHERE reservation_uid=? AND status='scheduled'", (r["uid"],)):
                    db.x("UPDATE cleanings SET status='cancelled' WHERE id=?", (c["id"],))
                    if cleaner and c["notified"]:
                        mailer.send(cleaner.email, f"CANCELLED: cleaning at {p.name} on {c['date']}",
                                    f"Hi {cleaner.name}, the booking was cancelled, so the cleaning on {c['date']} is off. Thank you!",
                                    "cleaner")

        if not cleaner:
            continue
        for c in db.q("SELECT * FROM cleanings WHERE property_id=? AND status='scheduled' AND date>=?",
                      (p.id, today.isoformat())):
            rush = (f"\nSAME-DAY TURNOVER: next guests arrive at {p.check_in_time}, so it must be ready by then."
                    if c["same_day_turnover"] else "")
            window = f"between {p.check_out_time} and {p.check_in_time}" if c["same_day_turnover"] else f"after {p.check_out_time}"
            if not c["notified"]:
                mailer.send(cleaner.email, f"New cleaning: {p.name} on {c['date']}",
                            f"Hi {cleaner.name},\n\nPlease clean {p.name} ({p.address}) on {c['date']} {window} "
                            f"(about {p.cleaning_minutes} min).{rush}\n\nReply to this email if you can't make it. Thanks!",
                            "cleaner")
                db.x("UPDATE cleanings SET notified=1 WHERE id=?", (c["id"],))
            if not c["reminded"] and c["date"] == (today + timedelta(days=1)).isoformat():
                mailer.send(cleaner.email, f"Reminder: cleaning tomorrow at {p.name}",
                            f"Hi {cleaner.name}, quick reminder: {p.name} tomorrow ({c['date']}) {window}.{rush}",
                            "cleaner")
                db.x("UPDATE cleanings SET reminded=1 WHERE id=?", (c["id"],))
