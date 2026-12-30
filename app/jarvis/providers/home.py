"""Hausgeräte: ausgedachte zum Ausprobieren oder echte über Home Assistant."""

import os

import httpx

from ..config import Config
from .base import NotFound, ProviderError

ACTIONS = {
    "light": ["on", "off"],
    "switch": ["on", "off"],
    "cover": ["open", "stop", "close"],
    "climate": ["set_temperature"],
    "script": ["start"],
    "vacuum": ["start", "pause", "dock"],
    "sensor": [],
    "binary_sensor": [],
}
MIN_TEMPERATURE, MAX_TEMPERATURE = 5, 28
MAX_MINUTES = 30


def check(kind: str, action: str, value: float | None) -> None:
    if action not in ACTIONS[kind]:
        raise ProviderError("Diese Aktion kann das Gerät nicht.")
    if action == "set_temperature" and (value is None or not MIN_TEMPERATURE <= value <= MAX_TEMPERATURE):
        raise ProviderError(f"Die Temperatur muss zwischen {MIN_TEMPERATURE} und {MAX_TEMPERATURE} Grad liegen.")


def check_minutes(value: float | None, choices: list) -> None:
    """Nur Abläufe mit hinterlegter Dauer nehmen Minuten an, dann sind sie Pflicht."""
    if not choices and value is not None:
        raise ProviderError("Dieser Ablauf hat keine Dauer.")
    if choices and (value is None or not 1 <= value <= MAX_MINUTES or value != int(value)):
        raise ProviderError(f"Die Dauer muss zwischen 1 und {MAX_MINUTES} ganzen Minuten liegen.")


def describe(device_id: str, **values) -> dict:
    kind = device_id.split(".")[0]
    return {"id": device_id, "kind": kind, "actions": ACTIONS[kind],
            "value": None, "current": None, "minutes": [], "hint": "", **values}


class DemoHome:
    def __init__(self):
        self.items = {
            "script.gute_nacht": {"name": "Gute Nacht", "state": "off"},
            "light.wohnzimmer": {"name": "Licht Wohnzimmer", "state": "on"},
            "cover.wohnzimmer": {"name": "Rollo Wohnzimmer", "state": "open"},
            "cover.markise": {"name": "Markise", "state": "closed"},
            "binary_sensor.markise_gesperrt": {
                "name": "Markisensperre", "state": "off",
                "hint": "Die Markise bleibt wegen Wind oder Regen eingefahren."},
            "climate.bad": {"name": "Fußboden Bad", "state": "heat", "value": 21.5, "current": 20.8},
            "switch.bewaesserung": {"name": "Bewässerung", "state": "off"},
            "script.garten": {"name": "Garten gießen", "state": "off", "minutes": [5, 10, 20]},
            "vacuum.staubsauger": {"name": "Staubsauger", "state": "docked"},
            "sensor.waschmaschine": {"name": "Waschmaschine", "state": "in_use"},
        }

    def devices(self) -> list[dict]:
        return [describe(key, **item) for key, item in self.items.items()]

    def command(self, device_id: str, action: str, value: float | None) -> None:
        if device_id not in self.items:
            raise NotFound
        kind = device_id.split(".")[0]
        check(kind, action, value)
        item = self.items[device_id]
        if kind == "vacuum":
            item["state"] = {"start": "cleaning", "pause": "paused", "dock": "docked"}[action]
        elif kind == "script":
            check_minutes(value, item.get("minutes", []))
        elif action == "set_temperature":
            item["value"] = value
        elif action != "stop":
            item["state"] = {"close": "closed"}.get(action, action)


class HomeAssistant:
    SERVICES = {
        "on": "turn_on", "off": "turn_off", "set_temperature": "set_temperature",
        "open": "open_cover", "stop": "stop_cover", "close": "close_cover",
        "start": "start", "pause": "pause", "dock": "return_to_base",
    }

    def __init__(self, cfg: Config):
        url, token = cfg.home_url, os.environ.get("HOME_ASSISTANT_TOKEN")
        if not url and os.environ.get("SUPERVISOR_TOKEN"):
            # Als App in Home Assistant gibt es Adresse und Token automatisch.
            url, token = "http://supervisor/core", os.environ["SUPERVISOR_TOKEN"]
        if not url or not token:
            raise SystemExit("Home Assistant braucht haus.url in jarvis.yaml und HOME_ASSISTANT_TOKEN in .env.")
        self.items = {d["id"]: d for d in cfg.home_devices}
        for device_id, item in self.items.items():
            if device_id.split(".")[0] not in ACTIONS:
                raise SystemExit(f"jarvis.yaml: Gerätetyp von '{device_id}' wird nicht unterstützt.")
            minutes = item.get("minuten") or []
            if not isinstance(minutes, list) or not all(
                    type(m) is int and 1 <= m <= MAX_MINUTES for m in minutes):
                raise SystemExit(f"jarvis.yaml: 'minuten' bei '{device_id}' muss eine Liste "
                                 f"von Zahlen zwischen 1 und {MAX_MINUTES} sein.")
        self.client = httpx.Client(
            base_url=url, timeout=5, headers={"Authorization": f"Bearer {token}"})

    def _request(self, method: str, path: str, **kwargs):
        try:
            response = self.client.request(method, path, **kwargs)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError("Home Assistant antwortet nicht wie erwartet.") from error

    def devices(self) -> list[dict]:
        states = {s["entity_id"]: s for s in self._request("GET", "/api/states")}
        result = []
        for device_id, item in self.items.items():
            state = states.get(device_id, {"state": "unavailable", "attributes": {}})
            result.append(describe(
                device_id, name=item.get("name", device_id), state=state["state"],
                value=state["attributes"].get("temperature"),
                current=state["attributes"].get("current_temperature"),
                minutes=item.get("minuten") or [], hint=item.get("hinweis", "")))
        return result

    def command(self, device_id: str, action: str, value: float | None) -> None:
        if device_id not in self.items:
            raise NotFound
        kind = device_id.split(".")[0]
        check(kind, action, value)
        body = {"entity_id": device_id}
        if action == "set_temperature":
            body["temperature"] = value
        service = self.SERVICES[action]
        if kind == "script":
            service = "turn_on"
            check_minutes(value, self.items[device_id].get("minuten") or [])
            if value is not None:
                body["variables"] = {"minuten": int(value)}
        self._request("POST", f"/api/services/{kind}/{service}", json=body)
