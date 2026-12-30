# Jarvis

Ein Assistent für den Haushalt: Termine, Listen, Projekte und Erinnerungen für mehrere Personen, dazu Gespräche in natürlicher Sprache und die Steuerung des Hauses. Jarvis läuft auf einem eigenen Gerät, zum Beispiel einem Raspberry Pi oder PC, und wird im Browser auf Desktop, Handy und Touchscreen bedient.

Das ist ein erstes Gerüst. Was noch fehlt, steht unter [Stand](#stand).

## Starten

Du brauchst [Python](https://www.python.org/downloads/) ab Version 3.11.

**Windows:** Repo herunterladen und `start.bat` doppelklicken.

**Raspberry Pi:** Hier läuft Jarvis als App in Home Assistant. Folge [Teil 1](docs/pi-1-home-assistant.md) und [Teil 2](docs/pi.md).

**Linux und Mac:**

```sh
python3 -m venv .venv
.venv/bin/pip install -r app/requirements.txt
.venv/bin/python app
```

Unter Windows öffnet sich Jarvis von selbst im Browser, sonst öffne http://localhost:8080. Beim ersten Mal fragt Jarvis nach einem Einrichtungscode. `start.bat` trägt ihn automatisch ein, sonst steht er im Fenster, in dem du Jarvis gestartet hast. Lass dieses Fenster offen, solange du Jarvis nutzt. Wer den Code eingibt, verwaltet Jarvis und legt unter „Mehr“ die anderen Personen an.

**Handys und Touchscreen im WLAN:** Starte mit `start.bat --netzwerk` oder `python app --netzwerk` und öffne auf dem Gerät `http://<IP-Adresse des Rechners>:8080`. Die Verbindung ist dann unverschlüsselt. Nutze das nur im eigenen WLAN und gib den Port nicht ins Internet frei.

**iPhone mit Mitteilungen testen, ohne Pi:** Mit [Tailscale](https://tailscale.com/) auf PC und iPhone geht das über den PC.

1. Starte Jarvis mit `start.bat` und prüfe, dass http://localhost:8080 am PC lädt.
2. Gib in der Eingabeaufforderung `tailscale serve 8080` ein und lass das Fenster offen. Erscheint ein Link, öffne ihn und erlaube HTTPS.
3. Öffne die angezeigte `https`-Adresse zuerst am PC, dann am iPhone in Safari. Weiter geht es wie in [Teil 2, Schritt 4](docs/pi.md#4-jedes-iphone-einrichten).

Lädt die Adresse nicht: Läuft Jarvis noch? Ist Tailscale auf beiden Geräten verbunden, mit demselben Konto? Sind auf der Seite [DNS](https://login.tailscale.com/admin/dns) **MagicDNS** und **HTTPS Certificates** eingeschaltet? Beim ersten Aufruf kann es etwas dauern, bis das Zertifikat da ist.

**Unter Windows aktualisieren:** Schließe das schwarze Fenster, [lade die neue ZIP-Datei](https://github.com/EvaPlaga/Jarvis/archive/refs/heads/main.zip) und entpacke sie. Kopiere den Inhalt des Ordners `Jarvis-main` in deinen bisherigen Jarvis-Ordner und wähle „Dateien im Ziel ersetzen“. Starte dann wieder `start.bat`. `data`, `.env` und `jarvis.yaml` stehen nicht in der ZIP-Datei und bleiben deshalb erhalten. Lösche den alten Ordner nicht.

**Touchscreen:** Lege unter „Mehr“ einen Zugang der Art „Touchscreen“ an und melde das Gerät damit an. Es zeigt nur Gemeinsames, kann Aufgaben abhaken und Geräte bedienen.

## Gespräche einrichten

Kopiere `.env.example` nach `.env` und trage bei `ANTHROPIC_API_KEY` einen Schlüssel aus der [Claude Console](https://platform.claude.com/) ein. Abgerechnet wird nach Verbrauch, getrennt von einem Claude-Abo. Setze dort am besten ein Ausgabenlimit.

Deine Nachricht und die Einträge, die Jarvis zum Antworten liest, gehen dabei an Anthropic. Ohne Schlüssel bleibt alles auf deinem Gerät, nur die Gespräche fehlen. Der Knopf „Sprechen“ nutzt die Spracherkennung des Browsers. Sie schickt Ton je nach Browser an dessen Hersteller und braucht https oder `localhost`.

**Stimme:** Jarvis liest Antworten auf gesprochene Fragen vor. Die Stimme berechnet er selbst mit [Supertonic 3](https://huggingface.co/Supertone/supertonic-3), die Texte bleiben dafür auf deinem Gerät. Beim ersten Start lädt er einmal rund 400 MB, so lange liest der Browser vor. Unter „Mehr“ wählt jedes Gerät eine von zehn Stimmen. Natürlicher und ohne Rechenzeit auf deinem Gerät klingt eine Stimme von Google. Dann gehen die vorgelesenen Texte an Google, die Einrichtung steht in [docs/stimme.md](docs/stimme.md).

**Ohne die App zu öffnen:** Auf dem iPhone startest du Jarvis mit „Hey Siri, Jarvis“ oder der Aktionstaste. Die Einrichtung steht in [docs/siri.md](docs/siri.md).

## Anpassen

Kopiere `app/jarvis.example.yaml` als `jarvis.yaml` in den Hauptordner. Dort stellst du Namen, Regeln für Gespräche und Geräte ein. Wie du Jarvis für deinen eigenen Haushalt übernimmst oder andere Dienste anschließt, steht in [docs/anpassen.md](docs/anpassen.md).

Alles Persönliche liegt in `data/`, `jarvis.yaml` und `.env`. Diese Dateien werden nicht ins Repo geladen. Eine Sicherung der Termine, Listen und Personen lädst du unter „Mehr“ herunter.

## Stand

| Funktion | Stand |
|---|---|
| Termine mit Wiederholung, privat oder gemeinsam | fertig |
| Listen, Projekte, Aufgaben | fertig |
| Erinnerungen an Termine und Aufgaben | fertig |
| Gespräche | fertig, vorgelesen mit eigener Stimme oder einer von Google (mit echtem Schlüssel noch nicht getestet) |
| Siri und Aktionstaste auf dem iPhone | gebaut, auf echtem iPhone noch nicht getestet |
| Haus | ausgedachte Geräte; Home Assistant angebunden, noch nicht mit echtem Haus getestet |
| Mitteilungen bei geschlossener App | fertig, auf dem iPhone getestet |
| Betrieb auf dem Pi und sicherer Zugang über Tailscale | gebaut, auf echtem Pi noch nicht getestet |
| Abgleich mit anderen Kalendern | offen |
