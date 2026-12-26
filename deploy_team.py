"""Deploy (or update) the LZ Management AI team on Claude Managed Agents.

Needs two environment variables:
  ANTHROPIC_API_KEY   a Claude Console API key (console.anthropic.com > API keys)
  RESEND_API_KEY      a Resend API key with sending access (resend.com > API keys)

  python deploy_team.py            create/update everything; schedules stay PAUSED
  python deploy_team.py first-run  run the market analyst once, right now
  python deploy_team.py start      turn the weekly/monthly schedules on
  python deploy_team.py pause      turn them off
  python deploy_team.py status     show what exists

IDs are kept in team_state.json so running it again updates instead of duplicating.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import anthropic
import yaml

ROOT = Path(__file__).resolve().parent
AGENTS = ROOT / "agents"
DATA = AGENTS / "chief-of-staff" / "data"
STATE = ROOT / "team_state.json"
TEAM = ["market-analyst", "sales-researcher", "chief-of-staff"]
DEPLOYMENTS = {  # agent -> deployment file
    "market-analyst": "deployment-monthly.yaml",
    "sales-researcher": "deployment-weekly.yaml",
    "chief-of-staff": "deployment-weekly.yaml",
}
MEMORY_FILES = ["settings", "playbook", "pipeline", "log"]

EMAIL_BLOCK = '''

## Emailing the owner

Send exactly one email per run, only to `owner_email` in /mnt/memory/business/settings.md.
Never email anyone else. Write the plain-text body to /tmp/report.txt, then run:

```bash
python3 - "<owner_email>" "<subject>" <<'PY'
import json, os, sys, urllib.request
to, subject = sys.argv[1], sys.argv[2]
body = open("/tmp/report.txt").read()[:100000]
req = urllib.request.Request("https://api.resend.com/emails",
    data=json.dumps({"from": "LZ Management AI Team <onboarding@resend.dev>", "to": [to],
                     "subject": subject[:200], "text": body}).encode(),
    headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"],
             "Content-Type": "application/json", "User-Agent": "lz-ai-team/1.0"})
print(urllib.request.urlopen(req, timeout=30).read().decode())
PY
```

RESEND_API_KEY is a placeholder that is swapped for the real key when the request leaves
the sandbox; never print or change it. If sending fails, say so in your final message and
put the whole report there instead.
'''


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(s: dict) -> None:
    STATE.write_text(json.dumps(s, indent=2))


def read_agent(name: str) -> tuple[dict, str]:
    text = (AGENTS / name / "agent.md").read_text()
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm), body.strip() + EMAIL_BLOCK


def check_settings() -> str:
    settings = (DATA / "settings.md").read_text()
    m = re.search(r"owner_email:\s*(\S+)", settings)
    if not m or "YOUR_" in m.group(1) or "@" not in m.group(1):
        sys.exit("Set owner_email in agents/chief-of-staff/data/settings.md first.")
    return m.group(1)


def deploy(c: anthropic.Anthropic) -> None:
    check_settings()
    resend = os.environ.get("RESEND_API_KEY")
    s = load_state()

    if "environment" not in s:
        env_cfg = yaml.safe_load((AGENTS / "chief-of-staff" / "environment.yaml").read_text())
        s["environment"] = c.beta.environments.create(name=env_cfg["name"], config=env_cfg["config"]).id
        print("created environment", s["environment"])
    save_state(s)

    if "vault" not in s:
        s["vault"] = c.beta.vaults.create(display_name="LZ Management AI team").id
        print("created vault", s["vault"])
        save_state(s)
    if not s.get("resend_credential"):
        if not resend:
            sys.exit("Set RESEND_API_KEY so the team can email you, then run this again.")
        s["resend_credential"] = c.beta.vaults.credentials.create(
            vault_id=s["vault"],
            display_name="Resend (reports to owner)",
            auth={
                "type": "environment_variable",
                "secret_name": "RESEND_API_KEY",
                "secret_value": resend,
                "networking": {"type": "limited", "allowed_hosts": ["api.resend.com"]},
                "injection_location": {"header": True, "body": False},
            },
        ).id
        print("stored Resend key in the vault (only ever sent to api.resend.com)")
        save_state(s)

    if "memory_store" not in s:
        ms = yaml.safe_load((AGENTS / "chief-of-staff" / "memory_store-business.yaml").read_text())
        s["memory_store"] = c.beta.memory_stores.create(name=ms["name"], description=ms["description"]).id
        print("created shared memory", s["memory_store"])
        save_state(s)
    seeded = s.setdefault("seeded", [])
    for f in MEMORY_FILES:
        if f in seeded:
            continue
        c.beta.memory_stores.memories.create(s["memory_store"], path=f"/{f}.md", content=(DATA / f"{f}.md").read_text())
        seeded.append(f)
        save_state(s)
        print("loaded memory", f)

    agents = s.setdefault("agents", {})
    for name in TEAM:
        cfg, system = read_agent(name)
        fields = dict(name=cfg["name"], model=cfg["model"], tools=cfg["tools"], system=system)
        if name not in agents:
            a = c.beta.agents.create(**fields)
            agents[name] = {"id": a.id, "version": a.version}
            print("hired", name, a.id)
        else:
            a = c.beta.agents.update(agents[name]["id"], version=agents[name]["version"], **fields)
            agents[name] = {"id": a.id, "version": a.version}
            print("updated", name, "-> version", a.version)
        save_state(s)

    deps = s.setdefault("deployments", {})
    for name, fname in DEPLOYMENTS.items():
        if name in deps:
            continue
        d = yaml.safe_load((AGENTS / name / fname).read_text())
        created = c.beta.deployments.create(
            name=f"{name} schedule",
            agent=agents[name]["id"],
            environment_id=s["environment"],
            vault_ids=[s["vault"]],
            resources=[{
                "type": "memory_store", "memory_store_id": s["memory_store"], "access": "read_write",
                "instructions": "The business's shared files. Read settings.md and playbook.md first.",
            }],
            budget=d["budget"],
            schedule=d["schedule"],
            initial_events=d["initial_events"],
        )
        c.beta.deployments.pause(created.id)  # nothing fires until you say start
        deps[name] = created.id
        save_state(s)
        print("scheduled", name, "(paused)")
    print("\nDone. Everything is set up and paused. Next: python deploy_team.py first-run")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "deploy"
    c = anthropic.Anthropic()
    s = load_state()
    if cmd == "deploy":
        deploy(c)
    elif cmd == "first-run":
        r = c.beta.deployments.run(s["deployments"]["market-analyst"])
        print("Market analyst started. Its report arrives by email in about 15-30 minutes.", getattr(r, "id", ""))
    elif cmd in ("start", "pause"):
        for name, dep in s.get("deployments", {}).items():
            (c.beta.deployments.unpause if cmd == "start" else c.beta.deployments.pause)(dep)
            print(name, "running on schedule" if cmd == "start" else "paused")
    elif cmd == "status":
        print(json.dumps(s, indent=2))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
