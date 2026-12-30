"""Sicherung herunterladen und beim Einrichten eines neuen Geräts wieder einspielen."""

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from .auth import AuthError
from .db import Database

MAX_BYTES = 100 * 1024 * 1024
# Reihenfolge wegen der Verweise. Anmeldungen, Siri-Schlüssel und Mitteilungsgeräte gelten nur für das alte Gerät.
TABLES = ("users", "events", "lists", "tasks")


def create(db: Database) -> bytes:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "backup.db"
        with db.connect() as con, closing(sqlite3.connect(path)) as copy:
            con.backup(copy)
            copy.execute("DELETE FROM sessions")
            copy.execute("DELETE FROM push")
            copy.execute("DELETE FROM siri_keys")
            copy.commit()
            copy.execute("VACUUM")
        return path.read_bytes()


def restore(db: Database, content: bytes) -> None:
    """Übernimmt nur bekannte Spalten in eine noch leere Datenbank."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "backup.db"
        path.write_bytes(content)
        try:
            with closing(sqlite3.connect(path)) as source, db.connect() as con:
                source.row_factory = sqlite3.Row
                con.execute("BEGIN IMMEDIATE")
                if con.execute("SELECT 1 FROM users").fetchone():
                    raise AuthError("Jarvis ist schon eingerichtet.")
                for table in TABLES:
                    known = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
                    rows = source.execute(f"SELECT * FROM {table}").fetchall()
                    for row in rows:
                        columns = [c for c in row.keys() if c in known]
                        con.execute(f"INSERT INTO {table} ({', '.join(columns)}) "
                                    f"VALUES ({', '.join('?' * len(columns))})", [row[c] for c in columns])
                if not con.execute("SELECT 1 FROM users WHERE role = 'admin'").fetchone():
                    raise AuthError("In der Sicherung fehlt eine Person für die Verwaltung.")
        except sqlite3.Error:
            raise AuthError("Diese Datei ist keine gültige Jarvis-Sicherung.") from None
