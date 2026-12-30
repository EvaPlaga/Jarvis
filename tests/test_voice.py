import io
import wave
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from jarvis.app import create_app
from jarvis.config import Config
from jarvis.providers import voice as voice_module
from jarvis.providers.voice import LocalVoice, spoken


@pytest.mark.parametrize("written, said", [
    ("Am 5.1. um 15:30 Uhr", "Am fünften Januar um fünfzehn Uhr dreißig"),
    ("Dienstag, den 05.01.2027", "Dienstag, den fünften Januar zweitausendsiebenundzwanzig"),
    ("Heute ist der 3. März.", "Heute ist der dritte März."),
    ("19,5 °C und -3 °C", "neunzehn Komma fünf Grad und minus drei Grad"),
    ("**Milch** 2 l für 1.250 €", "Milch zwei Liter für eintausendzweihundertfünfzig Euro"),
    ("Um 1:00 Uhr", "Um ein Uhr"),
])
def test_numbers_are_written_out(written, said):
    assert spoken(written) == said


class FakeEngine:
    sample_rate = 44100

    def __init__(self):
        self.said = []
        self.model = SimpleNamespace(text_processor=SimpleNamespace(
            validate_text=lambda text: (True, [c for c in text if c == "🥛"])))

    def get_voice_style(self, name):
        return name

    def synthesize(self, text, voice_style, lang, total_steps):
        self.said.append((text, voice_style, lang))
        return np.array([[0.0, 1.0, -2.0]], dtype=np.float32), 0.1


@pytest.mark.parametrize("speeds, threads, steps", [
    ({None: 0.1}, None, 8), ({None: 6.0, 4: 0.2}, 4, 8), ({None: 6.0, 4: 3.0, 2: 0.5, 1: 0.7}, 2, 5),
    ({None: 6.0, 4: 5.0, 2: 5.0, 1: 5.0}, 4, 4)])
def test_voice_finds_the_fastest_setting(tmp_path, monkeypatch, speeds, threads, steps):
    clock = SimpleNamespace(now=0.0)

    class Engine(FakeEngine):
        def synthesize(self, text, voice_style, lang, total_steps):
            clock.now += speeds[self.threads]
            return np.zeros((1, 44100), dtype=np.float32), 1.0

    def load(self, count):
        engine = Engine()
        engine.threads = count
        return engine

    monkeypatch.setattr(LocalVoice, "_load", load)
    monkeypatch.setattr(voice_module, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(voice_module.os, "cpu_count", lambda: 12)
    voice = LocalVoice(tmp_path, "M2")
    voice._tune()
    assert (voice.engine.threads, voice.steps) == (threads, steps)


def test_speech(tmp_path):
    app = create_app(Config(data_dir=tmp_path))
    anna = TestClient(app)
    body = {"text": "Milch 🥛", "voice": "M2"}
    assert anna.post("/api/speech", json=body).status_code == 401
    anna.post("/api/setup", json={"code": app.state.auth.setup_code, "name": "Anna", "password": "geheim123"})
    assert anna.get("/api/overview").json()["voice"]["state"] == "loading"
    assert anna.post("/api/speech", json=body).status_code == 502
    voice = app.state.voice
    voice.engine, voice.state = FakeEngine(), "ready"
    with wave.open(io.BytesIO(anna.post("/api/speech", json=body).content)) as sound:
        assert (sound.getframerate(), sound.getnframes()) == (44100, 3)
    assert voice.engine.said == [("Milch ", "M2", "de")]
    assert anna.post("/api/speech", json={**body, "voice": "../x"}).status_code == 502
    # Gerade erst gesprochen, da braucht es kein Aufwärmen.
    assert anna.post("/api/speech/warm").status_code == 204 and len(voice.engine.said) == 1
    voice.ran -= 60
    assert anna.post("/api/speech/warm").status_code == 204 and len(voice.engine.said) == 2
    voice.lock.acquire()
    voice.ran -= 60
    assert anna.post("/api/speech/warm").status_code == 204 and len(voice.engine.said) == 2
