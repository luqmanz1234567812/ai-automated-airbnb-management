"""Self-contained demo: fake calendar + fake Airbnb emails, nothing leaves your computer."""
from __future__ import annotations

import os
import shutil
from datetime import date, timedelta
from pathlib import Path

import yaml

from .ai import make_brain
from .config import load_config
from .db import DB
from .mailer import Incoming, Mailer

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = Path("demo_data")


def _ical(stays: list[tuple[int, int, str]]) -> str:
    t = date.today()
    ev = []
    for i, (a, b, last4) in enumerate(stays):
        s, e = (t + timedelta(days=a)).strftime("%Y%m%d"), (t + timedelta(days=b)).strftime("%Y%m%d")
        ev.append(f"BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:{s}\r\nDTEND;VALUE=DATE:{e}\r\nSUMMARY:Reserved\r\n"
                  f"UID:demo-{i}@airbnb.com\r\nDESCRIPTION:Reservation URL: https://www.airbnb.com/hosting/reservations/details/HMDEMO{i}\\n"
                  f"Phone Number (Last 4 Digits): {last4}\r\nEND:VEVENT")
    return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + "\r\n".join(ev) + "\r\nEND:VCALENDAR\r\n"


EMAILS = [
    ("Reservation at Sunny Beach House", "Emma: Hi! What's the wifi password? We just arrived and the kids want to watch a movie :)"),
    ("Reservation at Sunny Beach House", "Emma: Also, where should we put the trash?"),
    ("Reservation at Sunny Beach House", "Liam: The place was not clean when we arrived and the sofa has a stain. Pretty disappointed."),
    ("Inquiry for Sunny Beach House", "Noah: Can I pay you on Venmo instead and get a discount?"),
    ("Reservation at City Loft", "Ava: Is there a hair dryer in the loft?"),
    ("Your payout was sent", "Airbnb: Your payout of $812.00 was sent."),
]


def run_demo(offline: bool = False) -> None:
    from .__main__ import cycle

    if DEMO_DIR.exists():
        shutil.rmtree(DEMO_DIR)
    DEMO_DIR.mkdir()
    (DEMO_DIR / "beach.ics").write_text(_ical([(-1, 2, "4417"), (2, 5, "9021"), (6, 7, "3380"), (9, 14, "1206")]))
    (DEMO_DIR / "loft.ics").write_text(_ical([(0, 3, "7788"), (5, 6, "5521")]))
    example = yaml.safe_load((ROOT / "config.example.yaml").read_text())
    beach = example["properties"][0] | {"ical_url": str(DEMO_DIR / "beach.ics")}
    loft = {"id": "city-loft", "name": "City Loft", "ical_url": str(DEMO_DIR / "loft.ics"),
            "address": "45 Main St #3B", "base_price": 140, "min_price": 95, "max_price": 260,
            "cleaners": [{"name": "Sam", "email": "sam.cleans@example.com"}],
            "guide": "Wi-Fi: \"Loft5G\", password \"citylights\".\nDoor: lockbox by the front door, code 2580.\n"
                     "Parking: public garage on 2nd St, $15/day.",
            "house_rules": "No parties. No smoking. Quiet hours 10pm-8am."}
    cfg_dict = example | {"owner": {"name": "Alex Rivera", "email": "alex@example.com"}, "properties": [beach, loft], "data_dir": str(DEMO_DIR),
                          "autopilot": example["autopilot"] | {"dry_run": False},
                          "email": example["email"] | {"username": ""}}
    (DEMO_DIR / "config.yaml").write_text(yaml.safe_dump(cfg_dict, sort_keys=False))
    cfg = load_config(DEMO_DIR / "config.yaml")
    db = DB(DEMO_DIR / "hostpilot.db")

    has_creds = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
    if not offline and not has_creds:
        print("No ANTHROPIC_API_KEY found: running the demo with the offline stand-in brain.\n"
              "Set a key (or run `ant auth login`) and use `demo` again to see real Claude replies.\n")
        offline = True
    brain = make_brain(cfg, offline=offline)

    sent: list[tuple[str, str, str]] = []
    mailer = Mailer(cfg, db, transport=lambda to, subj, body: sent.append((to, subj, body)))
    emails = [Incoming(f"<demo-{i}@airbnb>", "automated@airbnb.com", f"thread-{body.split(':')[0].lower()}@reply.airbnb.com",
                       subj, body) for i, (subj, body) in enumerate(EMAILS)]
    cycle(cfg, db, brain, mailer, emails=emails)

    print("\n================ What HostPilot did ================")
    for to, subj, body in sent:
        print(f"\nTO: {to}\nSUBJECT: {subj}\n{body.strip()[:600]}")
    print(f"\nDashboard: {(DEMO_DIR / 'dashboard.html').resolve()}")
