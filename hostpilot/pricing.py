"""Nightly price recommendations from occupancy, lead time, weekends and gap nights.
Airbnb has no public pricing API for regular hosts, so these are suggestions (in the daily
report) to apply in the app, or replace this module with a connected tool like PriceLabs."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .config import Property
from .db import DB


@dataclass
class PriceTip:
    day: date
    price: int
    why: str


def booked_nights(db: DB, prop_id: str) -> set[date]:
    nights: set[date] = set()
    for r in db.q("SELECT start, end FROM reservations WHERE property_id=? AND status='active'", (prop_id,)):
        d, end = date.fromisoformat(r["start"]), date.fromisoformat(r["end"])
        while d < end:
            nights.add(d)
            d += timedelta(days=1)
    return nights


def recommend(db: DB, p: Property, today: date | None = None, horizon: int = 60) -> list[PriceTip]:
    today = today or date.today()
    booked = booked_nights(db, p.id)
    next30 = [today + timedelta(days=i) for i in range(30)]
    occupancy = sum(d in booked for d in next30) / 30
    tips: list[PriceTip] = []
    for i in range(horizon):
        d = today + timedelta(days=i)
        if d in booked:
            continue
        mult, why = 1.0, []
        if d.weekday() in (4, 5):
            mult *= 1.20; why.append("weekend +20%")
        if i <= 3:
            mult *= 0.75; why.append("last-minute -25%")
        elif i <= 7:
            mult *= 0.85; why.append("within a week -15%")
        elif i > 45:
            mult *= 1.05; why.append("far out +5%")
        if occupancy > 0.7:
            mult *= 1.10; why.append(f"busy month ({occupancy:.0%} booked) +10%")
        elif occupancy < 0.3:
            mult *= 0.90; why.append(f"slow month ({occupancy:.0%} booked) -10%")
        # orphan gap: a run of 1-2 free nights with bookings on both sides is hard to sell
        left, right = d, d
        while left - timedelta(days=1) not in booked and (d - left).days < 3 and left > today:
            left -= timedelta(days=1)
        while right + timedelta(days=1) not in booked and (right - d).days < 3:
            right += timedelta(days=1)
        run = (right - left).days + 1
        if run <= 2 and (left - timedelta(days=1)) in booked and (right + timedelta(days=1)) in booked:
            mult *= 0.80; why.append(f"{run}-night gap between bookings -20%")
        price = max(p.min_price, min(p.max_price, p.base_price * mult))
        tips.append(PriceTip(d, int(round(price)), ", ".join(why) or "base price"))
    return tips
