"""HostPilot command line.

  python -m hostpilot demo                 # try it with sample data, no accounts needed
  python -m hostpilot once  -c config.yaml # one full cycle
  python -m hostpilot run   -c config.yaml # run forever (every poll_minutes)
  python -m hostpilot report -c config.yaml
  python -m hostpilot templates -c config.yaml   # scheduled-message texts to paste into Airbnb
"""
from __future__ import annotations

import argparse
import time
import traceback
from pathlib import Path

from .ai import make_brain
from .calendar_sync import fetch_ical, sync_property
from .cleaning import schedule_cleanings
from .config import load_config
from .db import DB
from .inbox import process_inbox
from .mailer import Mailer, fetch_airbnb_emails
from .report import daily_report, write_dashboard


def cycle(cfg, db, brain, mailer, emails=None) -> None:
    for p in cfg.properties:
        if not p.ical_url:
            continue
        try:
            sync_property(db, p.id, fetch_ical(p.ical_url))
        except Exception as e:
            db.log("error", f"calendar {p.id}: {e}")
    schedule_cleanings(cfg, db, mailer)
    try:
        if emails is None:
            emails = fetch_airbnb_emails(cfg) if cfg.email.username else []
        process_inbox(cfg, db, brain, mailer, emails)
    except Exception as e:
        db.log("error", f"inbox: {e}")
    daily_report(cfg, db, brain, mailer)
    write_dashboard(cfg, db)


def main() -> None:
    ap = argparse.ArgumentParser(prog="hostpilot")
    ap.add_argument("command", choices=["demo", "once", "run", "report", "templates", "dashboard"])
    ap.add_argument("-c", "--config", default="config.yaml")
    ap.add_argument("--offline", action="store_true", help="use the rule-based stand-in instead of Claude")
    a = ap.parse_args()

    if a.command == "demo":
        from .demo import run_demo
        run_demo(offline=a.offline)
        return

    cfg = load_config(a.config)
    db = DB(Path(cfg.data_dir, "hostpilot.db"))
    brain = make_brain(cfg, offline=a.offline)
    mailer = Mailer(cfg, db)
    if a.command == "once":
        cycle(cfg, db, brain, mailer)
    elif a.command == "report":
        daily_report(cfg, db, brain, mailer, force=True)
    elif a.command == "dashboard":
        print(write_dashboard(cfg, db))
    elif a.command == "templates":
        for p in cfg.properties:
            print(f"===== {p.name} =====\n{brain.scheduled_templates(p)}\n")
    else:
        print(f"HostPilot running every {cfg.autopilot.poll_minutes} min "
              f"({'DRY RUN' if cfg.autopilot.dry_run else 'LIVE'}). Ctrl+C to stop.")
        while True:
            try:
                cycle(cfg, db, brain, mailer)
            except Exception:
                db.log("error", traceback.format_exc(limit=3))
            time.sleep(cfg.autopilot.poll_minutes * 60)


if __name__ == "__main__":
    main()
