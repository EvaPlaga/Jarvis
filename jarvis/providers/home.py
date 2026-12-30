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
}
MIN_TEMPERATURE, MAX_TEMPERATURE = 5, 28


def check(kind: str, action: str, value: float | None) -> None:
    if action not in ACTIONS[kind]:
        raise ProviderError("Diese Aktion kann das Gerät nicht.")
    if action == "set_temperature" and (value is None or not MIN_TEMPERATURE <= value <= MAX_TEMPERATURE):
        raise ProviderError(f"Die Temperatur muss zwischen {MIN_TEMPERATURE} und {MAX_TEMPERATURE} Grad liegen.")


class DemoHome:
    def __init__(self):
        self.items = {
            "light.wohnzimmer": {"name": "Licht Wohnzimmer", "state": "on", "value": None},
            "cover.wohnzimmer": {"name": "Rollo Wohnzimmer", "state": "open", "value": None},
            "cover.markise": {"name": "Markise", "state": "closed", "value": None},
            "climate.bad": {"name": "Fußboden Bad", "state": "heat", "value": 21.5},
        }

    def devices(self) -> list[dict]:
        return [{"id": key, "kind": (kind := key.split(".")[0]), "actions": ACTIONS[kind], **item}
                for key, item in self.items.items()]

    def command(self, device_id: str, action: str, value: float | None) -> None:
        if device_id not in self.items:
            raise NotFound
        check(device_id.split(".")[0], action, value)
        item = self.items[device_id]
        if action == "set_temperature":
            item["value"] = value
        elif action != "stop":
            item["state"] = {"close": "closed"}.get(action, action)


class HomeAssistant:
    SERVICES = {
        "on": "turn_on", "off": "turn_off", "set_temperature": "set_temperature",
        "open": "open_cover", "stop": "stop_cover", "close": "close_cover",
    }

    def __init__(self, cfg: Config):
        token = os.environ.get("HOME_ASSISTANT_TOKEN")
        if not cfg.home_url or not token:
            raise SystemExit("Home Assistant braucht haus.url in jarvis.yaml und HOME_ASSISTANT_TOKEN in .env.")
        self.names = {d["id"]: d.get("name", d["id"]) for d in cfg.home_devices}
        for device_id in self.names:
            if device_id.split(".")[0] not in ACTIONS:
                raise SystemExit(f"jarvis.yaml: Gerätetyp von '{device_id}' wird nicht unterstützt.")
        self.client = httpx.Client(
            base_url=cfg.home_url, timeout=5, headers={"Authorization": f"Bearer {token}"})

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
        for device_id, name in self.names.items():
            kind = device_id.split(".")[0]
            state = states.get(device_id, {"state": "unavailable", "attributes": {}})
            result.append({"id": device_id, "name": name, "kind": kind, "state": state["state"],
                           "value": state["attributes"].get("temperature"), "actions": ACTIONS[kind]})
        return result

    def command(self, device_id: str, action: str, value: float | None) -> None:
        if device_id not in self.names:
            raise NotFound
        kind = device_id.split(".")[0]
        check(kind, action, value)
        body = {"entity_id": device_id}
        if action == "set_temperature":
            body["temperature"] = value
        self._request("POST", f"/api/services/{kind}/{self.SERVICES[action]}", json=body)
