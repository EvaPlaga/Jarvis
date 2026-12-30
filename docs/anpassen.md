# Jarvis übernehmen und anpassen

## Für den eigenen Haushalt

1. Erstelle auf GitHub einen Fork oder lade das Repo herunter.
2. Kopiere `jarvis.example.yaml` nach `jarvis.yaml` und `.env.example` nach `.env`.
3. Starte Jarvis wie in der [README](../README.md) beschrieben. Du beginnst mit einer leeren Datenbank.

Ohne Programmieren änderst du in `jarvis.yaml` den Namen des Haushalts und des Assistenten, seine Regeln, das Modell und die Geräte.

## Aufbau

| Ort | Aufgabe |
|---|---|
| `jarvis/app.py` | Webserver, Rechte der Rollen |
| `jarvis/auth.py` | Personen und Anmeldung |
| `jarvis/assistant.py` | Gespräche mit Claude und die Werkzeuge dafür |
| `jarvis/providers/` | austauschbare Bausteine für Termine, Aufgaben und Haus |
| `web/` | Oberfläche ohne Build-Schritt; Farben stehen oben in `style.css` |
| `homeassistant/` | Konfiguration von Home Assistant |

## Einen anderen Dienst anschließen

Oberfläche und Assistent kennen nur die Methoden aus `jarvis/providers/base.py`. Für einen anderen Kalender oder eine andere Aufgaben-App:

1. Schreibe eine Klasse mit denselben Methoden, `LocalCalendar` und `LocalTasks` sind die Vorlage.
2. Trage sie in `jarvis/providers/__init__.py` ein, zum Beispiel als `"google"`.
3. Wähle sie in `jarvis.yaml` mit `termine: google`.

Jede Klasse muss private Einträge anderer Personen selbst ausblenden.

## Home Assistant

Setze in `jarvis.yaml` unter `haus` den Anbieter auf `homeassistant`, dazu `url` und `geraete`. Das langlebige Zugriffstoken aus dem Profil in Home Assistant kommt als `HOME_ASSISTANT_TOKEN` in `.env`. Steuern lassen sich `light`, `switch`, `cover`, `climate` und `script`, nur angezeigt werden `sensor` und `binary_sensor`. Jarvis kann nur die Geräte steuern, die in `geraete` stehen.

## Tests

```sh
pip install -r requirements-dev.txt
python -m pytest
```
