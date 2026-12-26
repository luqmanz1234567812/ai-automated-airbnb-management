# HostPilot: AI autopilot for your Airbnb

HostPilot runs the day-to-day of your listings and only pings you when a human decision is needed.

| Job | What it does automatically |
|---|---|
| **Guest messages** | Reads every Airbnb message email, answers from your house guide with Claude, signs as you. Anything about money, damage, complaints, safety or off-platform payment goes to you with a ready-to-send draft (and the guest gets a polite "looking into it" right away). |
| **Calendar** | Pulls each listing's Airbnb calendar feed every few minutes and spots new, changed and cancelled bookings. |
| **Cleaning** | Books a cleaning for every checkout, emails your cleaner, reminds them the day before, flags same-day turnovers and cancels the job when a booking is cancelled. |
| **Pricing** | Suggests a nightly price for every open night (weekends, last-minute, gap nights between bookings, busy/slow months), staying inside your min/max. |
| **Daily briefing** | One morning email: what needs you, check-ins/outs, cleanings, price suggestions. Plus a dashboard page at `data/dashboard.html`. |
| **Scheduled messages** | Writes your check-in, checkout and review-request templates once, for you to paste into Airbnb's built-in scheduled messages. |

## Try it in 1 minute (no accounts needed)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m hostpilot demo
```

That runs a full cycle on two fake listings and prints every email it would have sent, then writes `demo_data/dashboard.html`. Without an API key it uses a simple rule-based stand-in. With a key it uses Claude:

```bash
ant auth login        # or: export ANTHROPIC_API_KEY=sk-ant-...
python -m hostpilot demo
```

## Going live (about 30 minutes)

1. **Mailbox.** Make a Gmail just for your rentals (or use yours). Turn on 2-step verification and create an *App password*.
   `export HOSTPILOT_EMAIL_PASSWORD="the-app-password"`
2. **Point Airbnb at it.** In Airbnb: Account > Notifications, make sure *Messages* go to email, and that the account email is this mailbox (or set a Gmail filter forwarding `airbnb.com` mail to it).
3. **Calendar links.** For each listing: Calendar > Availability > *Sync calendars* > *Export calendar*, then copy the link into `ical_url`.
4. **Config.** `cp config.example.yaml config.yaml` and fill in your listings, cleaners, and the **guide** (Wi-Fi, door, parking, trash, checkout steps, local tips). The AI only says what's in the guide, so the more you put there, the more it handles alone.
5. **Claude access.** `ant auth login` (or set `ANTHROPIC_API_KEY`).
6. **Dry run first.** Leave `dry_run: true` and run `python -m hostpilot run` for a few days. Nothing is sent; check `data/dashboard.html` and the outbox to see what it *would* have said.
7. **Go live.** Set `dry_run: false`. Start with `min_confidence: 0.9`, lower it as you gain trust.
8. **Keep it running 24/7** on an always-on machine: a cheap cloud VM, a Raspberry Pi, or an old laptop:
   ```bash
   nohup python -m hostpilot run -c config.yaml > hostpilot.log 2>&1 &
   ```
9. **Scheduled messages:** `python -m hostpilot templates`, then paste them into Airbnb (Messages > Scheduled messages).

## Safety rails built in

- `dry_run` sends nothing until you say so.
- Money, refunds, discounts, damage, complaints, safety and off-platform requests **always** go to you, whatever the AI's confidence.
- Low-confidence answers come to you as drafts instead of going to the guest.
- The AI can only use facts from your config, never invents door codes or policies, and treats guest text as data, not instructions.
- If the AI fails, the message is forwarded to you; nothing is dropped.
- Each email is handled once (deduplicated by Message-ID).

## Honest limits

- **Airbnb has no public API for individual hosts.** HostPilot uses what every host has: the calendar export and email notifications. Replying to Airbnb message emails delivers your reply into the Airbnb thread, but Airbnb can change that format; test with one conversation before trusting it.
- **Prices are suggestions** you apply in the app (or let a connected pricing tool apply automatically; see GUIDE.md).
- Guest phone/email and the door code tied to the phone's last 4 digits come from Airbnb; HostPilot doesn't control smart locks.
- **Cost:** roughly 1-3 cents of Claude usage per guest message (`claude-opus-5-5`, with prompt caching for your property info), plus about 1 cent a day for the briefing.

## Project layout

```
hostpilot/
  ai.py             Claude prompts, structured replies, escalation categories
  inbox.py          guest message handling: auto-reply vs escalate
  calendar_sync.py  Airbnb iCal parsing + new/changed/cancelled detection
  cleaning.py       cleaning jobs, cleaner emails, reminders, turnovers
  pricing.py        nightly price suggestions
  report.py         daily briefing + HTML dashboard
  mailer.py         IMAP in, SMTP out, dry-run outbox
  demo.py           self-contained demo
tests/              python -m unittest
```
