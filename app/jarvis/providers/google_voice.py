"""Vorlesen mit einer Stimme von Google. Vorgelesene Texte gehen dafür an Google (Rechenzentren in der EU)."""

import base64
import logging
import re
import threading
import time
import unicodedata

import httpx

from .base import ProviderError, VoiceProvider
from .voice import spoken

log = logging.getLogger("uvicorn.error")

MALE = ("Achird", "Algenib", "Algieba", "Alnilam", "Charon", "Enceladus", "Fenrir", "Iapetus", "Orus", "Puck",
        "Rasalgethi", "Sadachbia", "Sadaltager", "Schedar", "Umbriel", "Zubenelgenubi")
FEMALE = ("Achernar", "Aoede", "Autonoe", "Callirrhoe", "Despina", "Erinome", "Gacrux", "Kore", "Laomedeia", "Leda",
          "Pulcherrima", "Sulafat", "Vindemiatrix", "Zephyr")
VOICES = MALE + FEMALE
REASONS = {
    "API_KEY_INVALID": "Der Google-Schlüssel ist ungültig.",
    "API_KEY_SERVICE_BLOCKED": "Der Google-Schlüssel ist nicht für „Cloud Text-to-Speech API“ freigegeben.",
    "SERVICE_DISABLED": "In Google Cloud ist „Cloud Text-to-Speech API“ noch nicht aktiviert.",
    "BILLING_DISABLED": "In Google Cloud ist für das Projekt keine Abrechnung eingerichtet.",
}


class Unavailable(Exception):
    """Google antwortet gerade grundsätzlich nicht, unabhängig vom Text."""


class GoogleVoice:
    """Chirp 3 HD. Antwortet Google nicht, liest die Stimme zu Hause vor und bis sie geladen ist der Browser."""

    voices, sent_to = VOICES, "Google"
    URL = "https://eu-texttospeech.googleapis.com/v1"
    RETRY_SECONDS = 60

    def __init__(self, key: str, default: str, fallback: VoiceProvider):
        self.default, self.fallback = default, fallback
        self.client = httpx.Client(headers={"X-Goog-Api-Key": key}, timeout=httpx.Timeout(10, connect=3),
                                   limits=httpx.Limits(keepalive_expiry=120))
        self.checked, self.problem, self.retry_at = False, "", float("-inf")
        self.fallback_lock, self.fallback_started = threading.Lock(), False

    @property
    def state(self) -> str:
        if not self.checked:
            return "loading"
        return "ready" if self._reachable() else self.fallback.state

    def _reachable(self) -> bool:
        return time.monotonic() >= self.retry_at

    def prepare(self) -> None:
        try:
            self._synthesize("Hallo.", self.default)
            log.info("Die Stimme %s von Google ist bereit.", self.default)
        except (Unavailable, ProviderError):
            pass  # Steht schon im Protokoll.
        self.checked = True

    def warm_up(self) -> None:
        """Baut die Verbindung auf, damit der erste Satz nicht darauf wartet."""
        if not self._reachable():
            return self.fallback.warm_up()
        try:
            self.client.get(f"{self.URL}/voices", params={"languageCode": "de-DE"})
        except httpx.HTTPError:
            pass  # Das meldet der erste Satz.

    def speak(self, text: str, voice: str) -> bytes:
        if voice not in VOICES:
            raise ProviderError("Diese Stimme gibt es nicht.")
        text = "".join(c for c in spoken(text) if unicodedata.category(c) not in ("So", "Cs"))
        if not re.search(r"\w", text):
            raise ProviderError("Hier gibt es nichts vorzulesen.")
        if self._reachable():
            try:
                return self._synthesize(text, voice)
            except Unavailable:
                pass
        return self.fallback.speak(text, self.fallback.default)

    def _synthesize(self, text: str, voice: str) -> bytes:
        began = time.monotonic()
        try:
            response = self.client.post(f"{self.URL}/text:synthesize", json={
                "input": {"text": text},
                "voice": {"languageCode": "de-DE", "name": f"de-DE-Chirp3-HD-{voice}"},
                "audioConfig": {"audioEncoding": "LINEAR16"},
            })
            body = response.json()
            if response.is_success:
                sound = base64.b64decode(body["audioContent"], validate=True)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            self._pause("Google ist nicht erreichbar.", type(error).__name__)
        if response.is_success:
            self.problem = ""
            log.info("Stimme von Google: %.1f s für %d Zeichen.", time.monotonic() - began, len(text))
            return sound
        reason = _reason(body)
        if response.status_code == 400 and reason not in REASONS:
            log.warning("Google konnte einen Satz nicht vorlesen (%s).", reason or 400)
            raise ProviderError("Google konnte diesen Satz nicht vorlesen.")
        self._pause(REASONS.get(reason, "Google liest gerade nicht vor."), f"{response.status_code} {reason}".strip())

    def _pause(self, problem: str, detail: str) -> None:
        """Fragt Google eine Weile nicht mehr, damit nicht jeder Satz erneut wartet."""
        self.problem, self.retry_at = problem, time.monotonic() + self.RETRY_SECONDS
        log.warning("%s (%s) Solange liest die Stimme zu Hause vor.", problem, detail)
        with self.fallback_lock:
            if not self.fallback_started:
                self.fallback_started = True
                threading.Thread(target=self.fallback.prepare, daemon=True).start()
        raise Unavailable


def _reason(body) -> str:
    try:
        return next((d["reason"] for d in body["error"].get("details", []) if "reason" in d), "")
    except (KeyError, TypeError, AttributeError):
        return ""
