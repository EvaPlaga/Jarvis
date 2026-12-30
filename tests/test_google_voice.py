import base64
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from jarvis import providers
from jarvis.app import create_app
from jarvis.config import Config
from jarvis.db import Database
from jarvis.providers import google_voice
from jarvis.providers.base import ProviderError
from jarvis.providers.google_voice import GoogleVoice
from jarvis.providers.voice import LocalVoice


class Home:
    """Die Stimme zu Hause als Attrappe."""
    default, state = "M2", "loading"

    def __init__(self):
        self.said = []

    def prepare(self):
        self.state = "ready"

    def warm_up(self): ...

    def speak(self, text, voice):
        if self.state != "ready":
            raise ProviderError("Die Stimme ist noch nicht bereit.")
        self.said.append((text, voice))
        return b"zuhause"


class NowThread:
    def __init__(self, target, daemon):
        self.start = target


def google(monkeypatch, answer):
    monkeypatch.setattr(google_voice.threading, "Thread", NowThread)
    voice = GoogleVoice("geheim", "Charon", Home())
    asked = []

    def handle(request):
        asked.append(request)
        return answer(request)

    voice.client = httpx.Client(headers=voice.client.headers, transport=httpx.MockTransport(handle))
    return voice, asked


def fine(request):
    return httpx.Response(200, json={"audioContent": base64.b64encode(b"RIFF").decode()})


def refused(status, reason=None):
    details = [{"@type": "x"}] + ([{"reason": reason}] if reason else [])
    return lambda request: httpx.Response(status, json={"error": {"code": status, "details": details}})


def test_google_reads_aloud(monkeypatch):
    voice, asked = google(monkeypatch, fine)
    assert voice.state == "loading"
    voice.prepare()
    assert (voice.state, voice.problem, voice.fallback.state) == ("ready", "", "loading")
    assert voice.speak("Um 15:30 Uhr 🥛", "Orus") == b"RIFF"
    request = asked[-1]
    body = json.loads(request.content)
    assert body["input"]["text"].strip() == "Um fünfzehn Uhr dreißig"
    assert body["voice"] == {"languageCode": "de-DE", "name": "de-DE-Chirp3-HD-Orus"}
    assert request.url.host == "eu-texttospeech.googleapis.com"
    assert "geheim" not in str(request.url) and request.headers["x-goog-api-key"] == "geheim"
    for text, name in (("Hallo", "../x"), ("🥛", "Orus")):
        with pytest.raises(ProviderError):
            voice.speak(text, name)
    assert len(asked) == 2


def no_network(request):
    raise httpx.ConnectError("weg")


@pytest.mark.parametrize("answer, problem", [
    (refused(400, "API_KEY_INVALID"), "ungültig"),
    (refused(403, "SERVICE_DISABLED"), "nicht aktiviert"),
    (refused(403, "BILLING_DISABLED"), "Abrechnung"),
    (refused(429), "gerade nicht"),
    (lambda request: httpx.Response(502, text="<html>"), "nicht erreichbar"),
    (no_network, "nicht erreichbar"),
])
def test_voice_at_home_steps_in(monkeypatch, caplog, answer, problem):
    voice, asked = google(monkeypatch, answer)
    voice.prepare()
    assert problem in voice.problem and voice.state == "ready"
    assert voice.speak("Hallo", "Charon") == b"zuhause" and voice.fallback.said == [("Hallo", "M2")]
    assert len(asked) == 1  # Solange die Pause läuft, wartet kein Satz auf Google.
    assert "geheim" not in caplog.text
    voice.client = httpx.Client(transport=httpx.MockTransport(fine))
    voice.retry_at = 0
    assert voice.speak("Hallo", "Charon") == b"RIFF" and voice.problem == ""


def test_one_difficult_sentence_does_not_stop_google(monkeypatch):
    voice, _ = google(monkeypatch, refused(400))
    with pytest.raises(ProviderError):
        voice.speak("Hallo", "Charon")
    assert voice.state == "loading" and voice._reachable() and voice.fallback.state == "loading"


def test_choice_of_voice(tmp_path, monkeypatch):
    def pick(**settings):
        return providers.build(Config(data_dir=tmp_path, **settings), Database(tmp_path / "jarvis.db"))[3]

    monkeypatch.delenv("GOOGLE_TTS_KEY", raising=False)
    assert isinstance(pick(), LocalVoice) and pick().default == "M2"
    with pytest.raises(SystemExit):
        pick(voice="google")
    monkeypatch.setenv("GOOGLE_TTS_KEY", "geheim")
    assert isinstance(pick(voice="lokal"), LocalVoice)
    assert (pick().default, pick().fallback.default) == ("Charon", "M2")
    assert (pick(voice_name="M4").default, pick(voice_name="M4").fallback.default) == ("Charon", "M4")
    assert (pick(voice_name="Orus").default, pick(voice_name="Orus").fallback.default) == ("Orus", "M2")
    with pytest.raises(SystemExit):
        pick(voice_name="Hugo")


def test_app_says_where_texts_go(tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_TTS_KEY", "geheim")
    app = create_app(Config(data_dir=tmp_path))
    anna = TestClient(app)
    anna.post("/api/setup", json={"code": app.state.auth.setup_code, "name": "Anna", "password": "geheim123"})
    voice = anna.get("/api/overview").json()["voice"]
    assert (voice["default"], voice["sent_to"]) == ("Charon", "Google") and "geheim" not in str(voice)
