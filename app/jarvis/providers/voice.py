"""Vorlesen auf dem eigenen Gerät. Texte verlassen es dabei nicht."""

import ctypes
import io
import logging
import os
import re
import threading
import time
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


def _full_speed() -> None:
    """Windows drosselt Programme, deren Fenster im Hintergrund liegt. Das macht die Stimme um ein Vielfaches langsamer."""
    if os.name != "nt":
        return

    class State(ctypes.Structure):
        _fields_ = [("version", ctypes.c_ulong), ("control", ctypes.c_ulong), ("state", ctypes.c_ulong)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    process = kernel.GetCurrentProcess()
    state = State(1, 1, 0)  # PROCESS_POWER_THROTTLING_EXECUTION_SPEED ausschalten
    if not kernel.SetProcessInformation(process, 4, ctypes.byref(state), ctypes.sizeof(state)):
        log.info("Windows drosselt Jarvis eventuell im Hintergrund.")
    kernel.SetPriorityClass(process, 0x8000)  # ABOVE_NORMAL_PRIORITY_CLASS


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

    def warm_up(self) -> None: ...

    def speak(self, text: str, voice: str, quick: bool = False) -> bytes:
        raise ProviderError("Es ist keine eigene Stimme eingerichtet.")


class LocalVoice:
    """Supertonic 3. Das Modell (rund 400 MB) wird beim ersten Start einmal geladen."""

    voices = VOICES
    STEPS, MIN_STEPS = 8, 4  # Mehr Schritte klingen etwas feiner und dauern länger.
    QUICK_STEPS = 5  # Für den ersten Satz, auf den jemand wartet
    FAST_ENOUGH = 0.35  # Rechenzeit je Sekunde Ton
    WARM_SECONDS, IN_USE_SECONDS = 30, 10 * 60

    def __init__(self, folder: Path, default: str):
        if default not in VOICES:
            raise SystemExit(f"jarvis.yaml: Sprecher '{default}' gibt es nicht. Möglich: {', '.join(VOICES)}")
        self.folder, self.default, self.state = folder, default, "loading"
        self.engine, self.steps, self.lock = None, self.STEPS, threading.Lock()
        self.used = self.ran = float("-inf")

    def prepare(self) -> None:
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        try:
            import supertonic  # noqa: F401
            log.info("Die Stimme wird vorbereitet. Beim ersten Mal lädt Jarvis dafür rund 400 MB.")
            try:
                _full_speed()
            except (OSError, AttributeError) as error:
                log.info("Die Drosselung von Windows ließ sich nicht abschalten (%s).", type(error).__name__)
            self._tune()
            self.state = "ready"
            log.info("Die Stimme ist bereit.")
            threading.Thread(target=self._keep_warm, daemon=True).start()
        except ImportError:
            self.state = "browser"
            log.warning("Die eigene Stimme ist nicht installiert, der Browser liest vor.")
        except Exception as error:
            self.state = "browser"
            log.warning("Die eigene Stimme konnte nicht geladen werden (%s), der Browser liest vor. "
                        "Beim nächsten Start versucht Jarvis es erneut.", type(error).__name__)

    def warm_up(self) -> None:
        """Nach einer Pause rechnet der erste Satz oft um ein Vielfaches länger. Das fängt ein stiller Satz vorher ab."""
        self.used = time.monotonic()
        self._run_silently()

    def _run_silently(self) -> None:
        if self.state != "ready" or time.monotonic() - self.ran < self.WARM_SECONDS / 2 or not self.lock.acquire(blocking=False):
            return
        try:
            began = time.monotonic()
            self.engine.synthesize("Morgen steht der Zahnarzt im Kalender.", lang="de", total_steps=self.MIN_STEPS,
                                   voice_style=self.engine.get_voice_style(self.default))
            self.ran = time.monotonic()
            log.info("Stimme aufgewärmt in %.1f s.", self.ran - began)
        finally:
            self.lock.release()

    def _keep_warm(self) -> None:
        while True:
            time.sleep(self.WARM_SECONDS)
            if time.monotonic() - self.used < self.IN_USE_SECONDS:
                self._run_silently()

    def _load(self, threads: int | None):
        from supertonic import TTS
        return TTS(model="supertonic-3", model_dir=self.folder, intra_op_num_threads=threads)

    def _tune(self) -> None:
        """Sucht die schnellste Zahl an Rechenkernen. Alle zu nutzen ist auf manchen Prozessoren viel langsamer."""
        best, cores = None, os.cpu_count() or 1
        for threads in dict.fromkeys([None, *(n for n in (4, 2, 1) if n < cores)]):
            engine = self._load(threads)
            style = engine.get_voice_style(self.default)
            engine.synthesize("Hallo.", voice_style=style, lang="de", total_steps=self.MIN_STEPS)  # Aufwärmen
            began = time.monotonic()
            samples, _ = engine.synthesize("Die Waschmaschine ist gleich fertig.", voice_style=style, lang="de",
                                           total_steps=self.STEPS)
            factor = (time.monotonic() - began) / (samples.size / engine.sample_rate)
            log.info("Stimme mit %s Kernen: %.2f s Rechenzeit je Sekunde Ton.", threads or "allen", factor)
            if best is None or factor < best:
                best, self.engine = factor, engine
            if best <= self.FAST_ENOUGH:
                break
        self.steps = max(self.MIN_STEPS, min(self.STEPS, int(self.STEPS * self.FAST_ENOUGH / best)))
        if self.steps < self.STEPS:
            log.info("Die Stimme rechnet mit %d statt %d Schritten, damit sie schneller antwortet.", self.steps, self.STEPS)

    def speak(self, text: str, voice: str, quick: bool = False) -> bytes:
        if self.state != "ready":
            raise ProviderError("Die Stimme ist noch nicht bereit.")
        if voice not in VOICES:
            raise ProviderError("Diese Stimme gibt es nicht.")
        text = spoken(text)
        _, unknown = self.engine.model.text_processor.validate_text(text)
        text = "".join(c for c in text if c not in unknown)
        if not re.search(r"\w", text):
            raise ProviderError("Hier gibt es nichts vorzulesen.")
        asked = time.monotonic()
        with self.lock:  # Eine Ausgabe nach der anderen, sonst werden auf dem Pi alle langsam.
            began = time.monotonic()
            samples, _ = self.engine.synthesize(text, voice_style=self.engine.get_voice_style(voice), lang="de",
                                                total_steps=min(self.steps, self.QUICK_STEPS) if quick else self.steps)
            self.used = self.ran = time.monotonic()
        log.info("Stimme: %.1f s für %.1f s Ton, davor %.1f s gewartet.", self.ran - began,
                 samples.size / self.engine.sample_rate, began - asked)
        out = io.BytesIO()
        with wave.open(out, "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(self.engine.sample_rate)
            file.writeframes((samples.reshape(-1).clip(-1, 1) * 32767).astype("<i2").tobytes())
        return out.getvalue()
