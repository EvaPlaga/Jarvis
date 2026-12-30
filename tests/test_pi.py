"""Mitteilungen, Sicherung, Passwörter und Zugang über die sichere Adresse."""

import base64
import json
import sqlite3
from datetime import datetime, timedelta
from types import SimpleNamespace

import http_ece
import pytest
import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
from pywebpush import WebPushException, webpush

from jarvis.app import create_app
from jarvis.auth import Auth
from jarvis.config import Config
from jarvis.db import Database
from jarvis.providers.home import HomeAssistant
from jarvis.providers.local import LocalCalendar, LocalTasks
from jarvis.push import Push, Reminders, allowed

ZONE = Config().timezone
KEYS = {"p256dh": "x", "auth": "y"}


def device(name):
    return {"endpoint": f"https://web.push.apple.com/{name}", "keys": KEYS}


@pytest.fixture
def home(tmp_path):
    """Datenbank mit zwei Personen und einem Touchscreen, Mitteilungen landen in sent."""
    db = Database(tmp_path / "jarvis.db")
    auth = Auth(db)
    people = {n: auth.create_user(n, "geheim123", r)
              for n, r in [("Anna", "admin"), ("Ben", "member"), ("Flur", "display")]}
    sent = []
    push = Push(db, tmp_path, send=lambda sub, data, **kw: sent.append((sub["endpoint"][-1], json.loads(data)["title"])))
    for name in ("Anna", "Ben"):
        push.subscribe(people[name], device(name[0])["endpoint"], "x", "y", "https://jarvis.example.ts.net")
    clock = SimpleNamespace(now=datetime(2027, 1, 5, 12, 0))
    calendar, tasks = LocalCalendar(db, lambda: clock.now), LocalTasks(db, ZONE)
    reminders = Reminders([calendar, tasks], push, db, lambda: clock.now)
    reminders.check()
    return SimpleNamespace(db=db, people=people, sent=sent, push=push, clock=clock,
                           calendar=calendar, tasks=tasks, reminders=reminders)


def add_event(home, who, title, start, remind, shared, repeat="none"):
    home.calendar.add(home.people[who], title=title, start=start, end=start + timedelta(hours=1), all_day=False,
                      location="", repeat=repeat, shared=shared, remind=remind)


def test_reminders_reach_the_right_people_once(home):
    add_event(home, "Anna", "Geheim", datetime(2027, 1, 5, 13, 0), 60, shared=False)
    add_event(home, "Anna", "Grillen", datetime(2027, 1, 5, 12, 10), 10, shared=True)
    add_event(home, "Anna", "Ohne", datetime(2027, 1, 5, 12, 0), None, shared=True)
    private = home.tasks.add_list(home.people["Ben"], name="Bens Liste", kind="list", shared=False)
    home.tasks.add_task(home.people["Ben"], private, title="Müll", due=datetime(2027, 1, 5, 12, 0))
    done = home.tasks.add_task(home.people["Ben"], private, title="Erledigt", due=datetime(2027, 1, 5, 12, 0))
    home.tasks.set_done(home.people["Ben"], done, True)
    home.clock.now += timedelta(seconds=20)
    home.reminders.check()
    assert sorted(home.sent) == [("A", "Geheim"), ("A", "Grillen"), ("B", "Grillen"), ("B", "Müll")]
    home.clock.now += timedelta(seconds=20)
    home.reminders.check()
    assert len(home.sent) == 4


def test_short_notice_event_reminds_immediately_and_once(home):
    home.clock.now += timedelta(seconds=5)
    add_event(home, "Anna", "Gleich", datetime(2027, 1, 5, 12, 5), 10, shared=False)
    add_event(home, "Anna", "Vorbei", datetime(2027, 1, 5, 11, 0), 10, shared=False)
    for _ in range(40):
        home.clock.now += timedelta(seconds=20)
        home.reminders.check()
    assert home.sent == [("A", "Gleich")]


def test_push_test_reports_failure(anna):
    endpoint = {"endpoint": device("A")["endpoint"]}
    assert anna.post("/api/push/test", json=endpoint).status_code == 502
    assert anna.post("/api/push", json=device("A")).status_code == 204
    push, sent = anna.app.state.push, []
    push.send = lambda sub, data, **kw: sent.append(sub["endpoint"])
    assert anna.post("/api/push/test", json=endpoint).status_code == 204
    assert sent == [endpoint["endpoint"]]


def test_repeating_event_reminds_every_time(home):
    add_event(home, "Ben", "Tonne", datetime(2026, 12, 1, 12, 30), 30, shared=False, repeat="weekly")
    home.clock.now += timedelta(seconds=20)
    home.reminders.check()
    assert home.sent == [("B", "Tonne")]
    # Nach drei Wochen Ausfall wird nur der heutige Termin nachgeholt.
    home.clock.now = datetime(2027, 1, 26, 12, 5)
    home.reminders.check()
    assert home.sent == [("B", "Tonne")] * 2


def test_gone_device_is_removed_and_errors_do_not_stop_others(home):
    def fail(sub, data, **kw):
        if sub["endpoint"].endswith("A"):
            raise WebPushException("weg", response=SimpleNamespace(status_code=410))
        raise requests.ConnectionError

    home.push.send = fail
    assert home.push.notify("x", "", "t", None) == 0
    with home.db.connect() as con:
        assert [r["endpoint"][-1] for r in con.execute("SELECT endpoint FROM push")] == ["B"]


def test_real_push_message_can_be_decrypted(tmp_path, monkeypatch):
    """Prüft Verschlüsselung und Unterschrift mit der echten Bibliothek, nur der Versand ist ersetzt."""
    posted = {}

    def post(url, data=None, headers=None, **kw):
        posted.update(url=url, data=data, headers=headers)
        return SimpleNamespace(status_code=201, text="", reason="Created", headers={})

    monkeypatch.setattr(requests, "post", post)
    private = ec.generate_private_key(ec.SECP256R1())
    public = private.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)

    def encode(raw):
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    db = Database(tmp_path / "j.db")
    user = Auth(db).create_user("Anna", "geheim123", "admin")
    push = Push(db, tmp_path, send=webpush)
    push.subscribe(user, "https://web.push.apple.com/abc", encode(public), encode(b"0" * 16), "https://jarvis.example.ts.net")
    assert push.notify("Zahnarzt", "um 15 Uhr", "t", user.id) == 1
    plain = http_ece.decrypt(posted["data"], private_key=private, auth_secret=b"0" * 16, version="aes128gcm")
    assert json.loads(plain)["title"] == "Zahnarzt"
    headers = {k.lower(): v for k, v in posted["headers"].items()}
    token = headers["authorization"].split("t=")[1].split(",")[0].split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))
    assert claims["aud"] == "https://web.push.apple.com" and claims["sub"] == "https://jarvis.example.ts.net"
    # Derselbe Schlüssel gilt auch nach einem Neustart.
    assert Push(db, tmp_path).public_key == push.public_key


@pytest.mark.parametrize("url, ok", [
    ("https://web.push.apple.com/x", True), ("https://fcm.googleapis.com/fcm/send/x", True),
    ("http://web.push.apple.com/x", False), ("https://push.apple.com.example.org/x", False),
    ("https://evilpush.apple.com/x", False), ("https://192.168.1.1/x", False),
    ("https://web.push.apple.com:8123/x", False), ("https://a@web.push.apple.com/x", False)])
def test_only_known_push_services(url, ok):
    assert allowed(url) is ok


@pytest.fixture
def anna(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return setup(tmp_path / "pc")


def setup(folder):
    app = create_app(Config(data_dir=folder))
    client = TestClient(app)
    client.post("/api/setup", json={"code": app.state.auth.setup_code, "name": "Anna", "password": "geheim123"})
    return client


def test_backup_moves_everything_but_sessions(anna, tmp_path):
    anna.post("/api/events", json={"title": "Umzug", "start": "2027-01-05T10:00", "end": "2027-01-05T11:00",
                                   "repeat": "daily", "remind": 60})
    anna.post("/api/lists/1/tasks", json={"title": "Pi anschließen"})
    assert anna.post("/api/push", json=device("A")).status_code == 204
    assert anna.post("/api/siri/key").status_code == 201
    content = anna.get("/api/backup").content
    copy = tmp_path / "copy.db"
    copy.write_bytes(content)
    with sqlite3.connect(copy) as con:
        assert con.execute("SELECT (SELECT count(*) FROM sessions) + (SELECT count(*) FROM push) "
                           "+ (SELECT count(*) FROM siri_keys)").fetchone() == (0,)

    app = create_app(Config(data_dir=tmp_path / "pi"))
    pi = TestClient(app)
    code = {"X-Einrichtungscode": app.state.auth.setup_code}
    assert pi.post("/api/restore", content=content, headers={"X-Einrichtungscode": "falsch"}).status_code == 403
    assert pi.post("/api/restore", content=b"kein sqlite", headers=code).status_code == 403
    assert pi.get("/api/status").json()["setup"] is True
    assert pi.post("/api/restore", content=content, headers=code).status_code == 204
    assert pi.post("/api/restore", content=content, headers=code).status_code == 403
    assert pi.post("/api/login", json={"name": "Anna", "password": "geheim123"}).status_code == 200
    assert pi.get("/api/overview").json()["lists"][0]["tasks"][0]["title"] == "Pi anschließen"
    with app.state.auth.db.connect() as con:
        assert con.execute("SELECT title, remind FROM events").fetchone()[:] == ("Umzug", 60)


def test_database_of_first_version_is_upgraded(tmp_path):
    with sqlite3.connect(tmp_path / "old.db") as con:
        con.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, title TEXT)")
        con.execute("INSERT INTO events (title) VALUES ('alt')")
    db = Database(tmp_path / "old.db")
    with db.connect() as con:
        assert con.execute("SELECT title, remind FROM events").fetchone()[:] == ("alt", None)


def test_password_change_and_reset(anna):
    anna.post("/api/users", json={"name": "Ben", "password": "geheim456", "role": "member"})
    ben = TestClient(anna.app)
    ben.post("/api/login", json={"name": "Ben", "password": "geheim456"})
    ben_id = next(u["id"] for u in anna.get("/api/users").json() if u["name"] == "Ben")
    other = TestClient(anna.app)
    other.post("/api/login", json={"name": "Ben", "password": "geheim456"})
    assert ben.get("/api/backup").status_code == 403
    assert ben.put(f"/api/users/{ben_id}/password", json={"new": "neugeheim"}).status_code == 403
    assert ben.put("/api/password", json={"old": "falsch", "new": "neugeheim"}).status_code == 403
    assert ben.put("/api/password", json={"old": "geheim456", "new": "neugeheim"}).status_code == 204
    assert ben.get("/api/overview").status_code == 200 and other.get("/api/overview").status_code == 401
    assert anna.put(f"/api/users/{ben_id}/password", json={"new": "vonanna12"}).status_code == 204
    assert ben.get("/api/overview").status_code == 401


def test_cookie_is_secure_over_https_only(anna):
    login = {"name": "Anna", "password": "geheim123"}
    assert "secure" not in anna.post("/api/login", json=login).headers["set-cookie"].lower()
    secure = TestClient(anna.app, base_url="https://jarvis.example.ts.net")
    assert "secure" in secure.post("/api/login", json=login).headers["set-cookie"].lower()


def test_home_assistant_app_needs_no_token(monkeypatch):
    monkeypatch.delenv("HOME_ASSISTANT_TOKEN", raising=False)
    monkeypatch.setenv("SUPERVISOR_TOKEN", "automatisch")
    client = HomeAssistant(Config()).client
    assert str(client.base_url).rstrip("/") == "http://supervisor/core"
    assert client.headers["Authorization"] == "Bearer automatisch"
