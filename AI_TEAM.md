# Your AI team

Three AI employees run on Anthropic's servers on a schedule. You don't need a computer
running for them. They share one memory (your settings, playbook, market research and
pipeline) and each one emails you its report.

| Employee | When | What it does | Spend cap per run |
| --- | --- | --- | --- |
| Market analyst | 1st of each month, 6:40am (plus once now) | Compares markets and their short-term rental rules, recommends where to work, keeps checking the chosen market | $8 |
| Sales researcher | Mondays 7:10am | Finds ~20 owners and referral partners who'd benefit, adds them to the pipeline, writes a personal first message for each | $8 |
| Chief of staff | Mondays 8:20am | Reads everything and emails you this week's 3-5 actions, pipeline numbers and anything stuck | $2 |
| Guest ops (HostPilot) | Every 5 minutes, from your first client | Guest messages, cleanings, pricing, daily briefing (see README.md) | ~1-3 cents per message |

Estimated cost before your first client: about $30-50 a month, never more than the caps
(about $80 in the worst month). Times are Pacific time (Los Angeles); change `timezone` in the
`deployment-*.yaml` files to yours.

**What stays with you, on purpose:** the agents never contact owners, guests or anyone
else. You read the drafts and send the ones you like (5-10 minutes on Mondays), take the
calls, sign agreements and hire cleaners. That keeps you within anti-spam rules, Airbnb's
rules, and in control of your reputation.

## Setup

Everything is automated by `deploy_team.py`. It needs two keys, set as environment variables
`ANTHROPIC_API_KEY` (from console.anthropic.com) and `RESEND_API_KEY` (from resend.com,
signed up with the email address you want reports at; don't add a domain, so it can only
email you). Put your report email in `agents/chief-of-staff/data/settings.md` (`owner_email`).

```bash
pip install -r requirements.txt
python deploy_team.py             # hires the 3 agents, loads their memory, creates paused schedules
python deploy_team.py first-run   # market analyst runs now; its report arrives by email
python deploy_team.py start       # turn the schedules on
python deploy_team.py pause       # turn them off again any time
```

Running `deploy_team.py` again after editing an agent's `agent.md` updates that agent.
IDs are saved in `team_state.json`; keep that file.

## Changing things later

- **Mark someone do-not-contact, or record a reply or a signed client:** edit `pipeline.md`
  in the memory store, or ask Claude to do it.
