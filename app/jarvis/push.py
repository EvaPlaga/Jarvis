"""Mitteilungen auf Handys und PCs, auch wenn Jarvis dort nicht geöffnet ist (Web Push)."""

import base64
import json
import logging
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid, VapidException
from pywebpush import WebPushException, webpush

from .auth import User
from .db import Database

log = logging.getLogger("uvicorn.error")

# Nur die Dienste der Browserhersteller, sonst könnte jemand Jarvis beliebige Adressen aufrufen lassen.
HOSTS = ("push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")
MAX_DEVICES = 10


def allowed(endpoint: str) -> bool:
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError:
        return False
    host = parts.hostname or ""
    return (parts.scheme == "https" and port in (None, 443) and "@" not in parts.netloc
            and any(host == h or host.endswith("." + h) for h in HOSTS))


class Push:
    def __init__(self, db: Database, data_dir: Path, send=webpush):
        self.db = db
        self.send = send
        path = data_dir / "vapid.pem"
        if not path.exists():
            vapid = Vapid()
            vapid.generate_keys()
            path.touch(mode=0o600)
            path.write_bytes(vapid.private_pem())
        self.vapid = Vapid.from_file(str(path))
        raw = self.vapid.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        self.public_key = base64.urlsafe_b64encode(raw).decode().rstrip("=")

    def subscribe(self, user: User, endpoint: str, p256dh: str, auth: str, origin: str) -> None:
        with self.db.connect() as con:
            # Meldet sich auf dem Gerät jemand anderes an, gehört es ab dann dieser Person.
            con.execute("INSERT OR REPLACE INTO push (endpoint, p256dh, auth, origin, user_id) "
                        "VALUES (?, ?, ?, ?, ?)", (endpoint, p256dh, auth, origin, user.id))
            con.execute("DELETE FROM push WHERE user_id = ? AND rowid NOT IN "
                        "(SELECT rowid FROM push WHERE user_id = ? ORDER BY rowid DESC LIMIT ?)",
                        (user.id, user.id, MAX_DEVICES))

    def unsubscribe(self, user: User, endpoint: str) -> None:
        with self.db.connect() as con:
            con.execute("DELETE FROM push WHERE endpoint = ? AND user_id = ?", (endpoint, user.id))

    def notify(self, title: str, body: str, tag: str, user_id: int | None, endpoint: str | None = None) -> int:
        """Schickt an alle Geräte einer Person oder, ohne user_id, an alle Personen. endpoint wählt ein Gerät aus."""
        with self.db.connect() as con:
            rows = con.execute("SELECT * FROM push WHERE (? IS NULL OR user_id = ?) AND (? IS NULL OR endpoint = ?)",
                               (user_id, user_id, endpoint, endpoint)).fetchall()
        sent = 0
        for row in rows:
            try:
                self.send(
                    {"endpoint": row["endpoint"], "keys": {"p256dh": row["p256dh"], "auth": row["auth"]}},
                    json.dumps({"title": title, "body": body, "tag": tag}),
                    vapid_private_key=self.vapid, vapid_claims={"sub": row["origin"]}, ttl=3600, timeout=10)
                sent += 1
            except WebPushException as error:
                status = error.response.status_code if error.response is not None else None
                if status in (404, 410):  # Gerät hat die Mitteilungen abgeschaltet.
                    with self.db.connect() as con:
                        con.execute("DELETE FROM push WHERE endpoint = ?", (row["endpoint"],))
                else:
                    log.warning("Mitteilung nicht zugestellt (Status %s).", status)
            except (requests.RequestException, VapidException, ValueError) as error:
                log.warning("Mitteilung nicht zugestellt (%s).", type(error).__name__)
        return sent


class Reminders:
    """Prüft laufend, was fällig ist, und verschickt es genau einmal."""

    MAX_CATCH_UP_HOURS = 12

    def __init__(self, sources: list, push: Push, db: Database, now):
        self.sources, self.push, self.db, self.now = sources, push, db, now
        self.stop = threading.Event()

    def between(self, start: datetime, end: datetime) -> list[dict]:
        return [r for source in self.sources for r in source.reminders(start, end)]

    def check(self) -> None:
        now = self.now()
        with self.db.connect() as con:
            row = con.execute("SELECT value FROM meta WHERE key = 'reminded_until'").fetchone()
            # Erst merken, dann senden: lieber eine Mitteilung verlieren als sie endlos wiederholen.
            con.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('reminded_until', ?)", (now.isoformat(),))
        if not row:
            return
        start = datetime.fromisoformat(row["value"])
        # Nach einem Ausfall Verpasstes nachholen, aber nichts Uraltes.
        if (now - start).total_seconds() > self.MAX_CATCH_UP_HOURS * 3600:
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        for item in self.between(start, now) if start < now else []:
            sent = self.push.notify(
                item["title"], item["body"], item["key"], None if item["shared"] else item["owner_id"])
            log.info("Erinnerung fällig, an %d Geräte geschickt.", sent)

    def run(self) -> None:
        while not self.stop.wait(20):
            try:
                self.check()
            except Exception:
                log.exception("Erinnerungen konnten nicht geprüft werden.")
