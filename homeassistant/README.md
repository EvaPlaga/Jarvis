# Haussteuerung

Konfiguration für Home Assistant auf dem Raspberry Pi. Einrichtung Schritt für Schritt:
[docs/pi-1-home-assistant.md](../docs/pi-1-home-assistant.md). Bis die echten Geräte
angeschlossen sind, laufen alle Funktionen mit simulierten Geräten.

| Ort | Inhalt | Bei Aktualisierung |
|---|---|---|
| `packages/jarvis/` | Rollos, Sonnenschutz, Markise, Heizung, Garten, Haushalt, Staubsauger | wird ersetzt |
| `jarvis/haus.yaml` | technische Übersicht „Haus“ | wird ersetzt |
| `packages/jarvis_eigene/` | eigene Heizzeiten, Zuordnung der Rollos zu Ost- und Westseite | bleibt |
| `packages/jarvis_simulation/` | ein simuliertes Gerät pro Datei, wird nach und nach gelöscht | bleibt |
| `einrichten.sh` | kopiert alles nach `/config`, prüft und startet neu | |

Die Automatik für Rollos, Sonnenschutz und Heizung ist nach der Einrichtung aus.

**Markise:** „Geschlossen“ heißt eingefahren. Der Schutz ist nur so gut wie der Windwert,
deshalb braucht `sensor.wind` einen echten Windsensor am Haus.

Für den Alltag ist die Jarvis-App da. Welche Geräte sie zeigt, steht in ihrer `jarvis.yaml`,
mehr dazu in [docs/anpassen.md](../docs/anpassen.md).

Dieses Repo ist öffentlich. Adresse, Passwörter und Schlüssel gehören nicht hinein.

## Testen

    python3 homeassistant/test/pruefen.py /pfad/zu/hass

Richtet mit `einrichten.sh` eine Wegwerf-Kopie ein (geprüft mit Home Assistant 2026.12.4)
und spielt Wind, Regen, Sonne, Abwesenheit und die übrigen Abläufe durch.
