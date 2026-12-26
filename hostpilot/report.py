"""Daily owner briefing (email) and a local HTML dashboard."""
from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from pathlib import Path

from .config import Config
from .db import DB
from .pricing import recommend


def gather(cfg: Config, db: DB, today: date | None = None) -> dict:
    today = today or date.today()
    t = today.isoformat()
    since = (datetime.now() - timedelta(hours=24)).isoformat()
    upcoming = [dict(r) for r in db.q(
        "SELECT property_id, start, end, phone_last4 FROM reservations WHERE status='active' AND end>=? ORDER BY start", (t,))]
    cleanings = [dict(r) for r in db.q(
        "SELECT property_id, date, cleaner, same_day_turnover FROM cleanings WHERE status='scheduled' AND date>=? ORDER BY date", (t,))]
    escalations = [dict(r) for r in db.q(
        "SELECT guest_name, property_id, category, body, note, created FROM messages WHERE status IN ('escalated','error') AND created>=? ORDER BY id DESC", (since,))]
    pricing = {}
    for p in cfg.properties:
        tips = recommend(db, p, today)[:14]
        pricing[p.id] = [(tp.day.isoformat(), tp.price, tp.why) for tp in tips]
    return {
        "date": t,
        "checkins_today": [r for r in upcoming if r["start"] == t],
        "checkouts_today": [r for r in upcoming if r["end"] == t],
        "upcoming": upcoming,
        "cleanings": cleanings,
        "unassigned_cleanings": [c for c in cleanings if not c["cleaner"]],
        "same_day_turnovers": [f"{c['property_id']} {c['date']}" for c in cleanings if c["same_day_turnover"]],
        "escalations": escalations,
        "auto_replied_24h": db.q("SELECT COUNT(*) n FROM messages WHERE status='answered' AND created>=?", (since,))[0]["n"],
        "pricing": pricing,
    }


def daily_report(cfg: Config, db: DB, brain, mailer, force: bool = False) -> bool:
    today = date.today().isoformat()
    if not force and db.q("SELECT 1 FROM log WHERE kind='report' AND ts LIKE ?", (today + "%",)):
        return False
    facts = gather(cfg, db)
    try:
        summary = brain.daily_summary(facts)
    except Exception as e:
        summary = f"(AI summary unavailable: {e})"
    price_lines = "\n".join(
        f"  {pid}: " + "; ".join(f"{d} ${p}" for d, p, _ in rows[:7]) for pid, rows in facts["pricing"].items())
    body = (f"Good morning! Here's your rentals briefing for {today}.\n\n{summary}\n\n"
            f"Suggested prices for open nights this week (set them in the Airbnb app):\n{price_lines}\n\n"
            f"Full dashboard: {Path(cfg.data_dir, 'dashboard.html').resolve()}\n")
    mailer.send(cfg.owner.email, f"[HostPilot] Daily briefing {today}", body, "report")
    db.log("report", "daily briefing sent")
    return True


def write_dashboard(cfg: Config, db: DB) -> Path:
    f = gather(cfg, db)
    e = html.escape

    def table(rows, cols):
        if not rows:
            return "<p class=muted>Nothing here.</p>"
        head = "".join(f"<th>{e(c)}</th>" for c in cols)
        body = "".join("<tr>" + "".join(f"<td>{e(str(r.get(c, '')))}</td>" for c in cols) + "</tr>" for r in rows)
        return f"<table><tr>{head}</tr>{body}</table>"

    recent = [dict(r) for r in db.q(
        "SELECT created, guest_name, property_id, direction, category, status, body FROM messages "
        "WHERE direction!='system' ORDER BY id DESC LIMIT 30")]
    for r in recent:
        r["body"] = (r["body"] or "")[:160]
    log = [dict(r) for r in db.q("SELECT ts, kind, text FROM log ORDER BY id DESC LIMIT 40")]
    price_rows = [{"property": pid, "night": d, "price": f"${p}", "why": w}
                  for pid, rows in f["pricing"].items() for d, p, w in rows]
    mode = "DRY RUN: nothing is being sent" if cfg.autopilot.dry_run else "LIVE: sending emails"
    page = f"""<!DOCTYPE html><html><head><meta charset=utf-8><title>HostPilot</title>
<meta name=viewport content="width=device-width,initial-scale=1">
<style>
body{{font:15px/1.45 system-ui,sans-serif;margin:0;background:#f6f5f2;color:#222}}
header{{background:#1f2a37;color:#fff;padding:18px 24px}} header small{{opacity:.75}}
main{{max-width:1100px;margin:auto;padding:20px;display:grid;gap:18px}}
section{{background:#fff;border-radius:10px;padding:16px 18px;box-shadow:0 1px 3px #0001}}
h2{{font-size:16px;margin:0 0 10px}} .kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}}
.kpi{{background:#fff;border-radius:10px;padding:14px;box-shadow:0 1px 3px #0001}} .kpi b{{font-size:26px;display:block}}
table{{border-collapse:collapse;width:100%;font-size:13px}} td,th{{text-align:left;padding:6px 8px;border-bottom:1px solid #eee;vertical-align:top}}
.muted{{color:#888}} .warn b{{color:#b42318}}
</style></head><body>
<header><b>HostPilot</b> &nbsp; <small>{e(mode)} · updated {e(datetime.now().strftime('%Y-%m-%d %H:%M'))}</small></header>
<main>
<div class=kpis>
<div class="kpi{' warn' if f['escalations'] else ''}"><b>{len(f['escalations'])}</b>need you (24h)</div>
<div class=kpi><b>{f['auto_replied_24h']}</b>auto-answered (24h)</div>
<div class=kpi><b>{len(f['checkins_today'])} / {len(f['checkouts_today'])}</b>check-ins / outs today</div>
<div class=kpi><b>{len(f['cleanings'])}</b>cleanings scheduled</div>
<div class="kpi{' warn' if f['same_day_turnovers'] else ''}"><b>{len(f['same_day_turnovers'])}</b>same-day turnovers</div>
</div>
<section><h2>Needs you</h2>{table(f['escalations'], ['created','guest_name','property_id','category','body','note'])}</section>
<section><h2>Upcoming stays</h2>{table(f['upcoming'], ['property_id','start','end','phone_last4'])}</section>
<section><h2>Cleanings</h2>{table(f['cleanings'], ['property_id','date','cleaner','same_day_turnover'])}</section>
<section><h2>Guest messages</h2>{table(recent, ['created','guest_name','property_id','direction','category','status','body'])}</section>
<section><h2>Suggested prices, next 14 days (open nights)</h2>{table(price_rows, ['property','night','price','why'])}</section>
<section><h2>Activity log</h2>{table(log, ['ts','kind','text'])}</section>
</main></body></html>"""
    out = Path(cfg.data_dir, "dashboard.html")
    out.write_text(page)
    return out
