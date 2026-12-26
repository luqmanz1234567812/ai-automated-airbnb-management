"""Load and validate config.yaml."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class Cleaner(BaseModel):
    name: str
    email: str


class Property(BaseModel):
    id: str
    name: str
    ical_url: str = ""
    address: str = ""
    check_in_time: str = "16:00"
    check_out_time: str = "10:00"
    max_guests: int = 4
    base_price: float = 150
    min_price: float = 80
    max_price: float = 500
    cleaning_minutes: int = 180
    cleaners: list[Cleaner] = Field(default_factory=list)
    guide: str = ""
    house_rules: str = ""


class Owner(BaseModel):
    name: str
    email: str


class Autopilot(BaseModel):
    dry_run: bool = True
    auto_send_replies: bool = True
    min_confidence: float = 0.85
    poll_minutes: int = 5


class EmailCfg(BaseModel):
    imap_host: str = "imap.gmail.com"
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    username: str = ""
    password_env: str = "HOSTPILOT_EMAIL_PASSWORD"

    @property
    def password(self) -> str:
        return os.environ.get(self.password_env, "")


class Config(BaseModel):
    owner: Owner
    autopilot: Autopilot = Field(default_factory=Autopilot)
    email: EmailCfg = Field(default_factory=EmailCfg)
    properties: list[Property]
    data_dir: str = "data"

    def property(self, prop_id: str) -> Property | None:
        return next((p for p in self.properties if p.id == prop_id), None)


def load_config(path: str | Path) -> Config:
    with open(path) as f:
        cfg = Config.model_validate(yaml.safe_load(f))
    Path(cfg.data_dir).mkdir(parents=True, exist_ok=True)
    return cfg
