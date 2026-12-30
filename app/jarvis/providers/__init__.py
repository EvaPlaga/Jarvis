"""Wählt anhand der Konfiguration aus, woher Daten kommen.

Ein neuer Dienst braucht eine Klasse mit den Methoden aus base.py und einen
Eintrag in einer der Tabellen unten.
"""

import os
from datetime import datetime

from ..config import Config
from ..db import Database
from .base import CalendarProvider, HomeProvider, TaskProvider, VoiceProvider
from . import google_voice, voice
from .home import DemoHome, HomeAssistant
from .local import LocalCalendar, LocalTasks
from .voice import BrowserVoice, LocalVoice


def _speaker(cfg: Config, names: tuple[str, ...], default: str) -> str:
    """Der Sprecher aus jarvis.yaml, falls es ihn bei diesem Anbieter gibt."""
    known = voice.VOICES + google_voice.VOICES
    if cfg.voice_name and cfg.voice_name not in known:
        raise SystemExit(f"jarvis.yaml: Sprecher '{cfg.voice_name}' gibt es nicht. Möglich: {', '.join(known)}")
    return cfg.voice_name if cfg.voice_name in names else default


def _local_voice(cfg: Config) -> LocalVoice:
    return LocalVoice(cfg.data_dir / "stimme", _speaker(cfg, voice.VOICES, "M2"))


def _google_voice(cfg: Config) -> google_voice.GoogleVoice:
    key = os.environ.get("GOOGLE_TTS_KEY")
    if not key:
        raise SystemExit("jarvis.yaml: Für 'stimme.anbieter: google' fehlt GOOGLE_TTS_KEY in .env, siehe docs/stimme.md.")
    return google_voice.GoogleVoice(key, _speaker(cfg, google_voice.VOICES, "Charon"), _local_voice(cfg))


CALENDARS = {"lokal": lambda cfg, db: LocalCalendar(db, lambda: datetime.now(cfg.timezone).replace(tzinfo=None))}
TASKS = {"lokal": lambda cfg, db: LocalTasks(db, cfg.timezone)}
HOMES = {"demo": lambda cfg: DemoHome(), "homeassistant": HomeAssistant}
VOICES = {"browser": lambda cfg: BrowserVoice(),
          "lokal": _local_voice, "google": _google_voice,
          "auto": lambda cfg: (_google_voice if os.environ.get("GOOGLE_TTS_KEY") else _local_voice)(cfg)}


def _pick(table: dict, name: str, setting: str):
    if name not in table:
        raise SystemExit(f"jarvis.yaml: '{setting}: {name}' gibt es nicht. Möglich: {', '.join(table)}")
    return table[name]


def build(cfg: Config, db: Database) -> tuple[CalendarProvider, TaskProvider, HomeProvider, VoiceProvider]:
    return (
        _pick(CALENDARS, cfg.calendar, "termine")(cfg, db),
        _pick(TASKS, cfg.tasks, "aufgaben")(cfg, db),
        _pick(HOMES, cfg.home, "haus.anbieter")(cfg),
        _pick(VOICES, cfg.voice, "stimme.anbieter")(cfg),
    )
