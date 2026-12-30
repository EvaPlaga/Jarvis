# Jarvis

Ein Assistent für den Haushalt: Termine, Listen, Projekte und Erinnerungen für mehrere Personen, dazu Gespräche in natürlicher Sprache und die Steuerung des Hauses. Jarvis läuft auf einem eigenen Gerät, zum Beispiel einem Raspberry Pi oder PC, und wird im Browser auf Desktop, Handy und Touchscreen bedient.

Das ist ein erstes Gerüst. Was noch fehlt, steht unter [Stand](#stand).

## Starten

Du brauchst [Python](https://www.python.org/downloads/) ab Version 3.11.

**Windows:** Repo herunterladen und `start.bat` doppelklicken.

**Raspberry Pi, Linux, Mac:**

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m jarvis
```

Öffne dann http://localhost:8080. Beim ersten Mal fragt Jarvis nach einem Einrichtungscode, der im Startfenster steht. Wer ihn eingibt, verwaltet Jarvis und legt unter „Mehr“ die anderen Personen an.

**Handys und Touchscreen im WLAN:** Starte mit `start.bat --netzwerk` oder `python -m jarvis --netzwerk` und öffne auf dem Gerät `http://<IP-Adresse des Rechners>:8080`. Die Verbindung ist dann unverschlüsselt. Nutze das nur im eigenen WLAN und gib den Port nicht ins Internet frei.

**Touchscreen:** Lege unter „Mehr“ einen Zugang der Art „Touchscreen“ an und melde das Gerät damit an. Es zeigt nur Gemeinsames, kann Aufgaben abhaken und Geräte bedienen.

## Gespräche einrichten

Kopiere `.env.example` nach `.env` und trage bei `ANTHROPIC_API_KEY` einen Schlüssel aus der [Claude Console](https://platform.claude.com/) ein. Abgerechnet wird nach Verbrauch, getrennt von einem Claude-Abo. Setze dort am besten ein Ausgabenlimit.

Deine Nachricht und die Einträge, die Jarvis zum Antworten liest, gehen dabei an Anthropic. Ohne Schlüssel bleibt alles auf deinem Gerät, nur die Gespräche fehlen. Der Knopf „Sprechen“ nutzt die Spracherkennung des Browsers. Sie schickt Ton je nach Browser an dessen Hersteller und braucht https oder `localhost`.

## Anpassen

Kopiere `jarvis.example.yaml` nach `jarvis.yaml`. Dort stellst du Namen, Regeln für Gespräche und Geräte ein. Wie du Jarvis für deinen eigenen Haushalt übernimmst oder andere Dienste anschließt, steht in [docs/anpassen.md](docs/anpassen.md).

Alles Persönliche liegt in `data/`, `jarvis.yaml` und `.env`. Diese Dateien werden nicht ins Repo geladen. Sichere sie selbst.

## Stand

| Funktion | Stand |
|---|---|
| Termine mit Wiederholung, privat oder gemeinsam | fertig |
| Listen, Projekte, Aufgaben | fertig |
| Erinnerungen | nur solange die App geöffnet ist |
| Gespräche | gebaut, mit echtem Schlüssel noch nicht getestet |
| Haus | ausgedachte Geräte; Home Assistant angebunden, noch nicht mit echtem Haus getestet |
| Mitteilungen aufs Handy bei geschlossener App | offen, braucht https |
| Zugriff von unterwegs | offen |
| Abgleich mit anderen Kalendern | offen |
