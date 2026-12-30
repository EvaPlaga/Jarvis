"""Schnittstellen der austauschbaren Bausteine.

Jede Methode bekommt die angemeldete Person und muss selbst dafür sorgen, dass
private Einträge anderer unsichtbar bleiben. Der Touchscreen (Rolle "display")
sieht nur Gemeinsames.
"""

from datetime import datetime
from typing import Protocol

from ..auth import User

REPEATS = ("none", "daily", "weekly", "monthly", "yearly")


class NotFound(Exception):
    """Eintrag fehlt oder ist für diese Person nicht sichtbar."""


class ProviderError(Exception):
    """Der Dienst ist nicht erreichbar oder lehnt die Aktion ab."""


class CalendarProvider(Protocol):
    def events(self, user: User, start: datetime, end: datetime) -> list[dict]: ...
    def add(self, user: User, *, title: str, start: datetime, end: datetime, all_day: bool,
            location: str, repeat: str, shared: bool, remind: int | None) -> int:
        """remind: Minuten vor Beginn oder None."""
        ...

    def delete(self, user: User, event_id: int) -> None: ...
    def reminders(self, start: datetime, end: datetime) -> list[dict]:
        """Erinnerungen aller Personen mit Zeitpunkt in [start, end).

        Je Eintrag: key (eindeutig), title, body, owner_id, shared.
        """
        ...


class TaskProvider(Protocol):
    def lists(self, user: User) -> list[dict]: ...
    def add_list(self, user: User, *, name: str, kind: str, shared: bool) -> int: ...
    def delete_list(self, user: User, list_id: int) -> None: ...
    def add_task(self, user: User, list_id: int, *, title: str, due: datetime | None) -> int: ...
    def set_done(self, user: User, task_id: int, done: bool) -> None: ...
    def delete_task(self, user: User, task_id: int) -> None: ...
    def reminders(self, start: datetime, end: datetime) -> list[dict]: ...  # wie beim Kalender


class HomeProvider(Protocol):
    def devices(self) -> list[dict]:
        """Je Gerät: id, name, kind, state, actions und, falls vorhanden, value (Zieltemperatur),
        current (gemessene Temperatur), minutes (wählbare Dauer), hint (Hinweis, wenn aktiv)."""
        ...

    def command(self, device_id: str, action: str, value: float | None) -> None: ...


class VoiceProvider(Protocol):
    state: str  # "loading", "ready" oder "browser" (dann liest der Browser vor)
    voices: tuple[str, ...]
    default: str
    sent_to: str  # An wen vorgelesene Texte gehen, leer bei einer Stimme auf dem eigenen Gerät
    problem: str  # Hinweis für die Oberfläche, wenn die Stimme gerade nicht wie gewünscht läuft

    def prepare(self) -> None:
        """Läuft beim Start im Hintergrund und setzt state."""
        ...

    def warm_up(self) -> None:
        """Wird gerufen, sobald jemand zu sprechen beginnt, damit die Antwort schneller kommt."""
        ...

    def speak(self, text: str, voice: str) -> bytes: ...  # WAV
