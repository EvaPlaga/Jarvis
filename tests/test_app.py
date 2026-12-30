import json
import re
from contextlib import contextmanager
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from jarvis.app import create_app
from jarvis.config import Config
from jarvis.providers.base import ProviderError
from jarvis.providers.home import HomeAssistant
from jarvis.providers.local import occurrences


class FakeClaude:
    """Spielt vorbereitete Antworten ab und merkt sich die Anfragen."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self.stream))

    @contextmanager
    def stream(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        reply = self.replies.pop(0)
        words = [w for b in reply.content if b.type == "text" for w in re.findall(r"\S+\s*", b.text)]
        yield SimpleNamespace(text_stream=words, get_final_message=lambda: reply)


def text(value):
    return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=value)])


def tool(name, **inputs):
    return SimpleNamespace(stop_reason="tool_use", content=[
        SimpleNamespace(type="tool_use", id="t1", name=name, input=inputs)])


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def build(claude=None):
        app = create_app(Config(data_dir=tmp_path), assistant_client=claude)
        eva = TestClient(app)
        assert eva.post("/api/setup", json={
            "code": app.state.auth.setup_code, "name": "Anna", "password": "geheim123"}).status_code == 200

        def join(name, role):
            assert eva.post("/api/users", json={
                "name": name, "password": "geheim456", "role": role}).status_code == 201
            client = TestClient(app)
            assert client.post("/api/login", json={"name": name, "password": "geheim456"}).status_code == 200
            return client
        return app, eva, join
    return build


def event(title, shared, days=0):
    start = datetime.now().replace(hour=12, minute=0) + timedelta(days=days)
    return {"title": title, "shared": shared, "start": start.isoformat(timespec="minutes"),
            "end": (start + timedelta(hours=1)).isoformat(timespec="minutes")}


def test_setup_needs_code_and_runs_once(tmp_path):
    app = create_app(Config(data_dir=tmp_path))
    client = TestClient(app)
    body = {"code": "falsch", "name": "Anna", "password": "geheim123"}
    assert client.post("/api/setup", json=body).status_code == 403
    body["code"] = app.state.auth.setup_code
    assert client.post("/api/setup", json=body).status_code == 200
    assert client.post("/api/setup", json={**body, "name": "Zweite"}).status_code == 403


def test_api_needs_login_and_locks_after_failures(make):
    app, _, _ = make()
    stranger = TestClient(app)
    assert stranger.get("/api/overview").status_code == 401
    for _ in range(5):
        stranger.post("/api/login", json={"name": "Anna", "password": "falsch"})
    reply = stranger.post("/api/login", json={"name": "anna", "password": "geheim123"})
    assert "Zu viele Versuche" in reply.json()["detail"]


def test_logout_ends_session(make):
    _, anna, _ = make()
    token = anna.cookies["jarvis"]
    assert anna.post("/api/logout").status_code == 200
    assert anna.get("/api/overview", headers={"Cookie": f"jarvis={token}"}).status_code == 401


def test_private_entries_stay_private(make):
    _, anna, join = make()
    ben, wall = join("Ben", "member"), join("Flur", "display")
    private_event = anna.post("/api/events", json=event("Geschenk kaufen", False)).json()["id"]
    anna.post("/api/events", json=event("Grillen", True))
    private_list = anna.post("/api/lists", json={"name": "Geheim", "shared": False}).json()["id"]
    private_task = anna.post(f"/api/lists/{private_list}/tasks", json={"title": "Ring"}).json()["id"]

    for client in (ben, wall):
        view = client.get("/api/overview").json()
        assert [e["title"] for e in view["events"]] == ["Grillen"]
        assert [x["name"] for x in view["lists"]] == ["Einkaufen"]
        assert client.put(f"/api/tasks/{private_task}/done", json={"done": True}).status_code == 404
    assert ben.delete(f"/api/events/{private_event}").status_code == 404
    assert ben.delete(f"/api/lists/{private_list}").status_code == 404
    assert ben.post(f"/api/lists/{private_list}/tasks", json={"title": "x"}).status_code == 404
    assert len(anna.get("/api/overview").json()["events"]) == 2


def test_display_can_tick_and_control_but_not_edit(make):
    _, anna, join = make()
    wall = join("Flur", "display")
    list_id = anna.get("/api/overview").json()["lists"][0]["id"]
    task_id = anna.post(f"/api/lists/{list_id}/tasks", json={"title": "Milch"}).json()["id"]
    assert wall.put(f"/api/tasks/{task_id}/done", json={"done": True}).status_code == 204
    assert anna.get("/api/overview").json()["lists"][0]["tasks"][0]["done"] is True
    assert wall.post("/api/devices/cover.markise", json={"action": "open"}).status_code == 204
    assert wall.post("/api/events", json=event("x", True)).status_code == 403
    assert wall.post("/api/chat", json={"text": "hallo"}).status_code == 403
    assert wall.delete(f"/api/tasks/{task_id}").status_code == 403


def test_only_admin_manages_users(make):
    _, _, join = make()
    ben = join("Ben", "member")
    assert ben.get("/api/users").status_code == 403
    assert ben.post("/api/users", json={"name": "X", "password": "12345678", "role": "member"}).status_code == 403


def test_monthly_event_keeps_last_day():
    hour = timedelta(hours=1)
    days = list(occurrences(datetime(2027, 1, 31, 9), hour, "monthly", datetime(2027, 1, 1), datetime(2027, 4, 1)))
    assert [(d.month, d.day) for d in days] == [(1, 31), (2, 28), (3, 31)]


def test_running_event_is_included_but_finished_is_not():
    day = datetime(2027, 1, 2)
    span = timedelta(hours=4)
    assert list(occurrences(datetime(2027, 1, 1, 22), span, "none", day, day + timedelta(days=1)))
    assert not list(occurrences(datetime(2027, 1, 1, 20), span, "none", day, day + timedelta(days=1)))


def test_rejects_bad_input(make):
    _, anna, _ = make()
    backwards = event("x", True)
    backwards["end"] = backwards["start"]
    assert anna.post("/api/events", json=backwards).status_code == 422
    assert anna.post("/api/devices/climate.bad", json={"action": "set_temperature", "value": 60}).status_code == 502
    assert anna.post("/api/devices/lock.tuer", json={"action": "open"}).status_code == 404


def test_chat_uses_tools_as_the_writing_person(make):
    claude = FakeClaude(
        tool("add_event", title="Zahnarzt", start="2099-01-02T15:00", shared=False),
        text("Der Zahnarzt steht am Freitag im Kalender."), text("Gern."))
    _, anna, _ = make(claude)
    reply = anna.post("/api/chat", json={"text": "Freitag 15 Uhr Zahnarzt"})
    lines = [json.loads(line) for line in reply.text.splitlines()]
    assert lines[0] == {"text": "\n"} and lines[1] == {"text": "Der "}
    assert lines[-1] == {"done": "Der Zahnarzt steht am Freitag im Kalender."}
    result = claude.requests[1]["messages"][-1]["content"][0]
    assert "is_error" not in result and "02.01.2099 15:00" in result["content"]
    assert "Anna" in claude.requests[0]["messages"][0]["content"]
    # Der Verlauf wird nur verlängert, nie umgeschrieben.
    anna.post("/api/chat", json={"text": "Danke"})
    assert claude.requests[2]["messages"][:3] == claude.requests[1]["messages"]


def test_chat_cannot_touch_other_peoples_entries(make):
    claude = FakeClaude(tool("delete_event", event_id=1), text("Den Termin finde ich nicht."))
    _, anna, join = make(claude)
    anna.post("/api/events", json=event("Privat", False))
    join("Ben", "member").post("/api/chat", json={"text": "Lösch Termin 1"})
    assert claude.requests[1]["messages"][-1]["content"][0]["is_error"] is True
    assert len(anna.get("/api/overview").json()["events"]) == 1


def test_chat_tool_errors_go_back_to_claude(make):
    claude = FakeClaude(tool("add_event", title="x", start="Freitag", shared=True), text("Wann genau?"))
    _, anna, _ = make(claude)
    assert anna.post("/api/chat", json={"text": "x"}).status_code == 200
    assert claude.requests[1]["messages"][-1]["content"][0]["is_error"] is True


def test_chat_without_key_explains_itself(make):
    _, anna, _ = make()
    reply = anna.post("/api/chat", json={"text": "hallo"})
    assert reply.status_code == 503 and "ANTHROPIC_API_KEY" in reply.json()["detail"]


def test_home_assistant_calls(monkeypatch):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, data):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_GET(self):
            self.reply([{"entity_id": "climate.bad", "state": "heat", "attributes": {"temperature": 21, "current_temperature": 19.5}},
                        {"entity_id": "sensor.wasch", "state": "in_use", "attributes": {}},
                        {"entity_id": "script.garten", "state": "off", "attributes": {}},
                        {"entity_id": "lock.tuer", "state": "locked", "attributes": {}}])

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            calls.append((self.path, json.loads(body), self.headers["Authorization"]))
            self.reply([])

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("HOME_ASSISTANT_TOKEN", "abc")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    home = HomeAssistant(Config(home_url=f"http://127.0.0.1:{server.server_port}",
                                home_devices=[{"id": "climate.bad", "name": "Bad"},
                                              {"id": "sensor.wasch", "name": "Wäsche"},
                                              {"id": "script.garten", "name": "Garten", "minuten": [5, 10]},
                                              {"id": "vacuum.sauger", "name": "Sauger"},
                                              {"id": "script.nacht", "name": "Nacht"}]))
    bad, wasch, garten, sauger, nacht = home.devices()
    assert (bad["name"], bad["value"], bad["current"]) == ("Bad", 21, 19.5)
    assert (wasch["state"], wasch["actions"]) == ("in_use", [])
    assert garten["minutes"] == [5, 10] and nacht["state"] == "unavailable"
    home.command("climate.bad", "set_temperature", 22)
    home.command("script.garten", "start", 10)
    home.command("script.nacht", "start", None)
    for action in sauger["actions"]:
        home.command("vacuum.sauger", action, None)
    for bad_call in [("script.garten", "start", None), ("script.garten", "start", 31),
                     ("script.garten", "start", 2.5), ("script.nacht", "start", 5), ("sensor.wasch", "on", None)]:
        with pytest.raises(ProviderError):
            home.command(*bad_call)
    server.shutdown()
    assert calls == [("/api/services/climate/set_temperature",
                      {"entity_id": "climate.bad", "temperature": 22}, "Bearer abc"),
                     ("/api/services/script/turn_on",
                      {"entity_id": "script.garten", "variables": {"minuten": 10}}, "Bearer abc"),
                     ("/api/services/script/turn_on", {"entity_id": "script.nacht"}, "Bearer abc"),
                     *((f"/api/services/vacuum/{service}", {"entity_id": "vacuum.sauger"}, "Bearer abc")
                       for service in ("start", "pause", "return_to_base"))]
