"""Benutzer, Passwörter und Anmeldungen."""

import hashlib
import hmac
import secrets
import sqlite3
import time
from dataclasses import dataclass

from .db import Database

SESSION_SECONDS = 180 * 24 * 3600
MAX_FAILURES = 5
LOCK_SECONDS = 60


@dataclass(frozen=True)
class User:
    id: int
    name: str
    role: str

    @property
    def is_display(self) -> bool:
        return self.role == "display"


class AuthError(Exception):
    pass


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Auth:
    def __init__(self, db: Database):
        self.db = db
        self.failures: dict[str, tuple[int, float]] = {}
        self.setup_code = secrets.token_hex(4)
        self.dummy = hash_password(secrets.token_hex(8))

    def needs_setup(self) -> bool:
        with self.db.connect() as con:
            return con.execute("SELECT 1 FROM users").fetchone() is None

    def check_setup_code(self, code: str) -> None:
        if not hmac.compare_digest(code.strip().encode(), self.setup_code.encode()):
            raise AuthError("Der Einrichtungscode stimmt nicht.")

    def create_first_admin(self, code: str, name: str, password: str) -> User:
        self.check_setup_code(code)
        # Prüfung und Anlage in einer Anweisung, damit nur eine Person gewinnt.
        with self.db.connect() as con:
            cur = con.execute(
                "INSERT INTO users (name, role, password) SELECT ?, 'admin', ? "
                "WHERE NOT EXISTS (SELECT 1 FROM users)",
                (name, hash_password(password)),
            )
            if cur.rowcount != 1:
                raise AuthError("Jarvis ist schon eingerichtet.")
            return User(cur.lastrowid, name, "admin")

    def create_user(self, name: str, password: str, role: str) -> User:
        try:
            with self.db.connect() as con:
                cur = con.execute(
                    "INSERT INTO users (name, role, password) VALUES (?, ?, ?)",
                    (name, role, hash_password(password)),
                )
                return User(cur.lastrowid, name, role)
        except sqlite3.IntegrityError:
            raise AuthError("Diesen Namen gibt es schon.") from None

    def users(self) -> list[User]:
        with self.db.connect() as con:
            rows = con.execute("SELECT id, name, role FROM users ORDER BY name").fetchall()
        return [User(**dict(r)) for r in rows]

    def set_password(self, user_id: int, password: str, keep: str | None = None) -> None:
        """Ändert das Passwort und meldet alle Geräte und Siri ab, außer dem Gerät mit dem Token keep."""
        with self.db.connect() as con:
            cur = con.execute("UPDATE users SET password = ? WHERE id = ?", (hash_password(password), user_id))
            if not cur.rowcount:
                raise AuthError("Diese Person gibt es nicht.")
            con.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                        (user_id, _token_hash(keep) if keep else ""))
            con.execute("DELETE FROM siri_keys WHERE user_id = ?", (user_id,))
            if not keep:
                con.execute("DELETE FROM push WHERE user_id = ?", (user_id,))

    def login(self, name: str, password: str) -> str:
        key = name.casefold()
        count, since = self.failures.get(key, (0, 0.0))
        if count >= MAX_FAILURES:
            if time.time() - since < LOCK_SECONDS:
                raise AuthError("Zu viele Versuche. Bitte warte eine Minute.")
            count = 0
        with self.db.connect() as con:
            row = con.execute("SELECT id, password FROM users WHERE name = ?", (name,)).fetchone()
        ok = check_password(password, row["password"] if row else self.dummy)
        if not row or not ok:
            if len(self.failures) > 1000:
                self.failures.clear()
            self.failures[key] = (count + 1, time.time())
            raise AuthError("Name oder Passwort stimmt nicht.")
        self.failures.pop(key, None)
        return self.start_session(row["id"])

    def start_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        with self.db.connect() as con:
            con.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
            con.execute(
                "INSERT INTO sessions (token_hash, expires, user_id) VALUES (?, ?, ?)",
                (_token_hash(token), time.time() + SESSION_SECONDS, user_id),
            )
        return token

    def user_for(self, token: str | None) -> User | None:
        if not token:
            return None
        with self.db.connect() as con:
            row = con.execute(
                "SELECT u.id, u.name, u.role FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.token_hash = ? AND s.expires > ?",
                (_token_hash(token), time.time()),
            ).fetchone()
        return User(**dict(row)) if row else None

    def logout(self, token: str) -> None:
        with self.db.connect() as con:
            con.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))

    # Schlüssel für Siri-Kurzbefehle: einer je Person, er öffnet nur das Gespräch.

    def create_siri_key(self, user_id: int) -> str:
        key = secrets.token_urlsafe(32)
        with self.db.connect() as con:
            con.execute("INSERT OR REPLACE INTO siri_keys (user_id, key_hash) VALUES (?, ?)",
                        (user_id, _token_hash(key)))
        return key

    def has_siri_key(self, user_id: int) -> bool:
        with self.db.connect() as con:
            return con.execute("SELECT 1 FROM siri_keys WHERE user_id = ?", (user_id,)).fetchone() is not None

    def delete_siri_key(self, user_id: int) -> None:
        with self.db.connect() as con:
            con.execute("DELETE FROM siri_keys WHERE user_id = ?", (user_id,))

    def user_for_siri_key(self, key: str) -> User | None:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT u.id, u.name, u.role FROM siri_keys k JOIN users u ON u.id = k.user_id WHERE k.key_hash = ?",
                (_token_hash(key),),
            ).fetchone()
        return User(**dict(row)) if row else None
