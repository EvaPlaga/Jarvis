"""Wählt anhand der Konfiguration aus, woher Daten kommen.

Ein neuer Dienst braucht eine Klasse mit den Methoden aus base.py und einen
Eintrag in einer der Tabellen unten.
"""

from ..config import Config
from ..db import Database
from .base import CalendarProvider, HomeProvider, TaskProvider
from .home import DemoHome, HomeAssistant
from .local import LocalCalendar, LocalTasks

CALENDARS = {"lokal": lambda cfg, db: LocalCalendar(db)}
TASKS = {"lokal": lambda cfg, db: LocalTasks(db, cfg.timezone)}
HOMES = {"demo": lambda cfg: DemoHome(), "homeassistant": HomeAssistant}


def _pick(table: dict, name: str, setting: str):
    if name not in table:
        raise SystemExit(f"jarvis.yaml: '{setting}: {name}' gibt es nicht. Möglich: {', '.join(table)}")
    return table[name]


def build(cfg: Config, db: Database) -> tuple[CalendarProvider, TaskProvider, HomeProvider]:
    return (
        _pick(CALENDARS, cfg.calendar, "termine")(cfg, db),
        _pick(TASKS, cfg.tasks, "aufgaben")(cfg, db),
        _pick(HOMES, cfg.home, "haus.anbieter")(cfg),
    )
