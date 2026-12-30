# Haussteuerung

Konfiguration für Home Assistant auf dem Raspberry Pi. Bis die echten Geräte
angeschlossen sind, laufen alle Funktionen mit simulierten Geräten.

| Datei | Inhalt |
|---|---|
| `configuration.yaml` | Einstieg, lädt alles andere |
| `packages/rollos.yaml` | Alle Rollos gemeinsam, morgens auf, abends zu |
| `packages/markise.yaml` | Einfahren bei Wind, Regen, fehlenden Wetterdaten und abends |
| `packages/heizung.yaml` | Zeitplan für fünf Heizkörper, Absenkung bei Abwesenheit |
| `packages/garten.yaml` | Bewässerung, höchstens 30 Minuten am Stück |
| `packages/haushalt.yaml` | Waschmaschine fertig, „Gute Nacht“, „Haus verlassen“ |
| `packages/simulation.yaml` | Simulierte Geräte, wird nach und nach gelöscht |
| `dashboards/haus.yaml` | Technische Übersicht in Home Assistant |

Die Automatik für Rollos und Heizung ist nach der Einrichtung **aus**. Zuerst unter
„Einstellungen“ Uhrzeit, Windgrenze und Temperaturen setzen, dann einschalten.

## Auf den Pi bringen

1. Home Assistant OS installieren und die erste Einrichtung durchgehen.
2. Den Inhalt dieses Ordners (ohne `test/`) nach `/config` kopieren.
3. Unter Entwicklerwerkzeuge die Konfiguration prüfen, dann neu starten.

## Ein echtes Gerät anschließen

1. Gerät in Home Assistant hinzufügen (Shelly, Overkiz für Somfy, Miele, Tuya für die Bewässerung).
2. Seinen Block in `packages/simulation.yaml` löschen und neu starten.
3. Dem echten Gerät dieselbe Entitäts-ID geben, zum Beispiel `cover.rollo_1`.

**Markise:** „Schließen“ muss einfahren. Das vor dem ersten automatischen Lauf von Hand
prüfen. Der Schutz ist nur so gut wie der Windwert: `sensor.wind` braucht einen echten
Windsensor am Haus. Ein Wetterdienst kennt die Böen vor Ort nicht.

## In der Jarvis-App anzeigen

Die App ist die Ansicht für den Alltag, das Dashboard hier dient Einrichtung und
Technik. In `jarvis.yaml` (nicht im Repo) unter `haus` eintragen:

```yaml
haus:
  anbieter: homeassistant
  url: http://homeassistant.local:8123
  geraete:
    - {id: cover.alle_rollos, name: Alle Rollos}
    - {id: cover.markise, name: Markise}
    - {id: climate.heizung_1, name: Heizung 1}
    - {id: switch.bewaesserung, name: Bewässerung}
    - {id: light.licht_1, name: Licht}
```

## Zugangsdaten

Dieses Repo ist öffentlich. Adresse, Passwörter und Schlüssel gehören nicht hinein.

## Testen

    python3 test/pruefen.py /pfad/zu/hass

Startet eine Kopie mit Home Assistant (geprüft mit 2026.12.4) und spielt Wind, Regen,
Abwesenheit und die übrigen Abläufe durch.
