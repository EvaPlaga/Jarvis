"""Liest jarvis.yaml und .env. Fehlt eine Angabe, gilt der Standardwert."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

APP = Path(__file__).resolve().parent.parent
# Persönliche Dateien liegen auf dem PC neben dem Ordner app/, nie darin.
HOME = APP.parent


@dataclass
class Config:
    household: str = "Zuhause"
    timezone: ZoneInfo = field(default_factory=lambda: ZoneInfo("Europe/Berlin"))
    calendar: str = "lokal"
    tasks: str = "lokal"
    assistant_name: str = "Jarvis"
    assistant_model: str = "claude-opus-5-6"
    assistant_rules: str = "Antworte kurz und freundlich auf Deutsch und duze alle."
    voice: str = "auto"  # mit Google-Schlüssel "google", sonst "lokal"
    voice_name: str = ""
    home: str = "demo"
    home_url: str = ""
    home_devices: list[dict] = field(default_factory=list)
    data_dir: Path = HOME / "data"


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and value.strip() and not key.lstrip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def load(path: Path | None = None) -> Config:
    load_env(HOME / ".env")
    path = path or Path(os.environ.get("JARVIS_CONFIG", HOME / "jarvis.yaml"))
    raw = yaml.safe_load(path.read_text(encoding="utf-8-sig")) if path.exists() else None
    raw = raw or {}
    assistant = raw.get("assistent") or {}
    home = raw.get("haus") or {}
    voice = raw.get("stimme") or {}
    base = Config()
    return Config(
        household=raw.get("haushalt", base.household),
        timezone=ZoneInfo(raw.get("zeitzone", "Europe/Berlin")),
        calendar=raw.get("termine", base.calendar),
        tasks=raw.get("aufgaben", base.tasks),
        assistant_name=assistant.get("name", base.assistant_name),
        assistant_model=assistant.get("modell", base.assistant_model),
        assistant_rules=assistant.get("regeln", base.assistant_rules),
        voice=voice.get("anbieter", base.voice),
        voice_name=voice.get("sprecher", base.voice_name),
        home=home.get("anbieter", base.home),
        home_url=home.get("url", ""),
        home_devices=home.get("geraete") or [],
        data_dir=Path(os.environ.get("JARVIS_DATA", base.data_dir)),
    )
