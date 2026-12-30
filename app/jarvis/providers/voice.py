"""Vorlesen auf dem eigenen Gerät. Texte verlassen es dabei nicht."""

import io
import logging
import os
import re
import threading
import wave
from pathlib import Path

from .base import ProviderError

log = logging.getLogger("uvicorn.error")

VOICES = ("M1", "M2", "M3", "M4", "M5", "F1", "F2", "F3", "F4", "F5")
MONTHS = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember")
UNITS = {"°C": "Grad", "°": "Grad", "%": "Prozent", "€": "Euro", "km/h": "Kilometer pro Stunde",
         "km": "Kilometer", "kg": "Kilogramm", "ml": "Milliliter", "l": "Liter", "min": "Minuten", "Min.": "Minuten"}


def spoken(text: str) -> str:
    """Schreibt aus, was Sprachmodelle in Ziffern und Zeichen oft falsch vorlesen."""
    from num2words import num2words

    def number(value: str) -> str:
        whole, _, rest = value.partition(",")
        words = num2words(int(whole), lang="de")
        return words + (" Komma " + " ".join(num2words(int(d), lang="de") for d in rest) if rest else "")

    def time(m: re.Match) -> str:
        hour, minute = int(m[1]), int(m[2])
        hours = "ein" if hour == 1 else number(str(hour))
        return f"{hours} Uhr" + (f" {number(str(minute))}" if minute else "")

    def date(m: re.Match) -> str:
        if not (1 <= int(m[1]) <= 31 and 1 <= int(m[2]) <= 12):
            return m[0]
        # Nach "am", "zum" und "vom" heißt es "fünften", sonst "fünfte".
        ordinal = num2words(int(m[1]), lang="de", to="ordinal") + ("n" if m["prep"] else "")
        year = " " + num2words(int(m[3]), lang="de", to="year") if m[3] else ""
        return f"{m['prep'] or ''}{ordinal} {MONTHS[int(m[2]) - 1]}{year}"

    def named_date(m: re.Match) -> str:
        return f"{m['prep'] or ''}{num2words(int(m[1]), lang='de', to='ordinal')}{'n' if m['prep'] else ''} {m[2]}"

    prep = r"(?P<prep>\b(?:am|zum|vom|bis|ab|dem|den)\s+(?:\w+(?:tag|woch|abend),?\s+(?:(?:den|dem)\s+)?)?)?"
    text = re.sub(r"[*_`#]+|^\s*[-•]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)(?:\s*Uhr\b)", time, text)
    text = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", time, text)
    text = re.sub(prep + r"\b(\d{1,2})\.(\d{1,2})\.(?:(\d{4})\b)?", lambda m: date(_Groups(m)), text, flags=re.I)
    text = re.sub(prep + rf"\b(\d{{1,2}})\.\s*({'|'.join(MONTHS)})\b", lambda m: named_date(_Groups(m)), text, flags=re.I)
    text = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", text)
    text = re.sub(r"(?<![\w,])[-−](?=\d)", "minus ", text)
    text = re.sub(r"(\d)\s*(°C|km/h|km|kg|ml|l\b|min\b|Min\.|°|%|€)", lambda m: f"{m[1]} {UNITS[m[2]]}", text)
    text = re.sub(r"\b1 (Uhr|Grad|Prozent|Euro|Kilometer|Kilogramm|Milliliter|Liter)\b", r"ein \1", text)
    return re.sub(r"\d{1,12}(?:,\d+)?", lambda m: number(m[0]), text)


class _Groups:
    """Zählt die Gruppen ohne die benannte Gruppe davor."""

    def __init__(self, match: re.Match):
        self.match = match

    def __getitem__(self, key):
        return self.match[key + 1 if isinstance(key, int) and key else key]


class BrowserVoice:
    """Ohne eigene Stimme liest der Browser vor."""

    state, voices, default = "browser", (), ""

    def prepare(self) -> None: ...

    def speak(self, text: str, voice: str) -> bytes:
        raise ProviderError("Es ist keine eigene Stimme eingerichtet.")


class LocalVoice:
    """Supertonic 3. Das Modell (rund 400 MB) wird beim ersten Start einmal geladen."""

    voices = VOICES

    def __init__(self, folder: Path, default: str):
        if default not in VOICES:
            raise SystemExit(f"jarvis.yaml: Sprecher '{default}' gibt es nicht. Möglich: {', '.join(VOICES)}")
        self.folder, self.default, self.state = folder, default, "loading"
        self.engine, self.lock = None, threading.Lock()

    def prepare(self) -> None:
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        try:
            from supertonic import TTS
            log.info("Die Stimme wird vorbereitet. Beim ersten Mal lädt Jarvis dafür rund 400 MB.")
            self.engine = TTS(model="supertonic-3", model_dir=self.folder)
            self.state = "ready"
            log.info("Die Stimme ist bereit.")
        except ImportError:
            self.state = "browser"
            log.warning("Die eigene Stimme ist nicht installiert, der Browser liest vor.")
        except Exception as error:
            self.state = "browser"
            log.warning("Die eigene Stimme konnte nicht geladen werden (%s), der Browser liest vor. "
                        "Beim nächsten Start versucht Jarvis es erneut.", type(error).__name__)

    def speak(self, text: str, voice: str) -> bytes:
        if self.state != "ready":
            raise ProviderError("Die Stimme ist noch nicht bereit.")
        if voice not in VOICES:
            raise ProviderError("Diese Stimme gibt es nicht.")
        text = spoken(text)
        _, unknown = self.engine.model.text_processor.validate_text(text)
        text = "".join(c for c in text if c not in unknown)
        if not re.search(r"\w", text):
            raise ProviderError("Hier gibt es nichts vorzulesen.")
        with self.lock:  # Eine Ausgabe nach der anderen, sonst werden auf dem Pi alle langsam.
            samples, _ = self.engine.synthesize(text, voice_style=self.engine.get_voice_style(voice), lang="de")
        out = io.BytesIO()
        with wave.open(out, "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(self.engine.sample_rate)
            file.writeframes((samples.reshape(-1).clip(-1, 1) * 32767).astype("<i2").tobytes())
        return out.getvalue()
