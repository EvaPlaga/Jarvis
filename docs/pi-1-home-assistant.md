# Teil 1: Home Assistant auf dem Raspberry Pi

Am Ende läuft Home Assistant auf dem Pi und die Haussteuerung ist mit simulierten
Geräten geladen. Plane etwa eine Stunde ein, das meiste davon ist Warten.

**Du brauchst:** Raspberry Pi 4 oder 5 mit Netzteil, eine microSD-Karte ab 32 GB, einen
Kartenleser am PC und am besten ein Netzwerkkabel zum Router.

## 1. Karte beschreiben

1. Lade den Home Assistant Installer von der [Anleitung für den Raspberry Pi](https://www.home-assistant.io/installation/raspberrypi) und öffne ihn.
2. Stecke die Karte in den PC. Alles, was darauf ist, wird gelöscht.
3. Wähle **Let's go**, dann **Raspberry Pi & other boards** und dein Pi-Modell.
4. Wähle die Karte aus. Vergleiche Name und Größe, damit es nicht die falsche Festplatte ist. Unter Windows musst du vorher auf **Restart as administrator** klicken.
5. WLAN lässt du aus, wenn der Pi am Kabel hängt.
6. Wähle **Install** und dann **Erase and install**.

## 2. Pi starten

1. Stecke die Karte in den Pi, dann das Netzwerkkabel, zuletzt den Strom.
2. Warte etwa 20 Minuten.
3. Öffne am PC http://homeassistant.local:8123. Klappt das nicht, zeigt dir der Installer die Adresse.
4. Lege dein Konto an und trage euren Standort ein. Er wird für Sonnenauf- und -untergang gebraucht und bleibt auf dem Pi.
5. Installiere unter **Einstellungen > System > Updates** alles, was angeboten wird.

## 3. Haussteuerung laden

1. Öffne **Einstellungen > Apps > App installieren**, suche **Terminal & SSH** und installiere es. (Apps hießen früher Add-ons.)
2. Starte die App und klicke auf **Benutzeroberfläche öffnen**.
3. Kopiere diese Zeile hinein und drücke Enter:

   ```sh
   curl -fsSL https://raw.githubusercontent.com/EvaPlaga/Jarvis/main/homeassistant/einrichten.sh | bash
   ```

4. Nach dem Neustart steht links im Menü **Haus**. Alle Geräte dort sind noch simuliert, du kannst gefahrlos alles ausprobieren.

Meldet das Skript einen Fehler, hat es den vorherigen Stand schon wiederhergestellt. Mit
derselben Zeile holst du später auch Aktualisierungen. Eigene Heizzeiten bleiben dabei
erhalten. Sicherungen liegen in `/config/jarvis_sicherung`.

## 4. Vorhandene Geräte anbinden

Unter **Einstellungen > Geräte & Dienste > Integration hinzufügen**:

| Gerät | Integration | Du brauchst |
|---|---|---|
| Miele | Miele | Miele-Konto, Gerät ist in der Miele-App angemeldet |
| Somfy | Overkiz | Somfy-Konto |
| Bewässerung mit Smart Life | Tuya | die App Smart Life auf dem Handy |
| Alexa | Alexa Devices | Amazon-Konto mit Zwei-Faktor-Anmeldung per App |

## 5. Simulation durch ein echtes Gerät ersetzen

Am Beispiel von Rollo 1, für jedes Gerät einzeln:

1. Lösche die Simulation im Terminal und starte neu:

   ```sh
   rm /config/packages/jarvis_simulation/sim_rollo_1.yaml && ha core restart
   ```

2. Öffne das echte Gerät in Home Assistant, dann das Zahnrad, und ändere die **Entitäts-ID** auf `cover.rollo_1`.
3. Fahre das Rollo einmal von Hand über **Haus** auf und zu.

| Echtes Gerät | Entitäts-ID | Simulation |
|---|---|---|
| Rollos mit Wandtaster | `cover.rollo_1` bis `cover.rollo_5` | `sim_rollo_1.yaml` bis `sim_rollo_5.yaml` |
| Somfy-Rollos | `cover.somfy_rollo_1`, `cover.somfy_rollo_2` | `sim_somfy.yaml` |
| Markise | `cover.markise` | `sim_markise.yaml` |
| Wind- und Regensensor | `sensor.wind`, `binary_sensor.regen` | `sim_wetter.yaml` |
| Heizkörperthermostate | `climate.heizung_1` bis `climate.heizung_5` | `sim_heizung_1.yaml` bis `sim_heizung_5.yaml` |
| Bewässerung | `switch.bewaesserung` | `sim_bewaesserung.yaml` |
| Waschmaschine, Status | `sensor.waschmaschine_status` | `sim_waschmaschine.yaml` |
| Staubsauger | `vacuum.staubsauger` | `sim_staubsauger.yaml` |
| Licht | `light.licht_1` | `sim_licht.yaml` |

**Markise:** Ersetze sie erst, wenn ein echter Windsensor da ist. Sonst schützt nur der
simulierte Wind, und der ist immer null. Prüfe vorher von Hand, dass „Schließen“ wirklich einfährt.
Die Wetterstation Shelly Ecowitt WS90 liefert Wind und Regen. Nimm als `sensor.wind` den Wert für
**Böen** (gust), nicht den Durchschnitt. Er darf in km/h oder m/s kommen.

**Staubsauger (Dreame L10s Pro Ultra Heat):** Home Assistant hat dafür keine eigene Integration.
Die Erweiterung [Dreame Vacuum](https://dv.tasshack.com/guide/more/supported-devices) führt das Modell
als unterstützt. Sie stammt von der Community, nicht von Dreame oder Home Assistant.

1. Öffne **Einstellungen > Marketplace** (ab Home Assistant 2026.11) und bestätige beim ersten Mal den Hinweis.
2. Suche unter **Durchstöbern** nach „Dreame Vacuum“, installiere die Erweiterung und starte Home Assistant neu.
3. Füge unter **Einstellungen > Geräte & Dienste** die Integration „Dreame Vacuum“ hinzu. Melde dich mit
   E-Mail und Passwort der Dreamehome-App an und wähle das Land, das in der App eingestellt ist.
   Meldest du dich dort mit Apple oder Google an, lege in der App zuerst ein eigenes Passwort fest.
   Eine Anmeldung per Telefonnummer funktioniert nicht.
4. Lösche `sim_staubsauger.yaml` und ändere die Entitäts-ID wie oben auf `vacuum.staubsauger`.

## 6. Automatik einschalten

Unter **Haus > Einstellungen** (Zahnrad) stellst du Uhrzeit, Windgrenze und Temperaturen ein.
Erst danach schaltest du „Rollos automatisch fahren“ und „Heizung nach Zeitplan“ ein.

**Sonnenschutz:** Von Mai bis September fahren morgens die Rollos der Ostseite und nachmittags bis abends
die der Westseite in eine Schattenstellung. Danach öffnen sie wieder. Rollos, die du dazwischen von Hand
verstellst, bleiben stehen.

1. Prüfe unter **Einstellungen > System > Allgemein**, dass der Standort stimmt. Daraus wird der Sonnenstand berechnet.
2. Vergib die Entitäts-IDs passend: Rollo 1 Küche (Ostseite), Rollo 2 bis 4 Wohnzimmerfenster und
   Rollo 5 Wohnzimmertür (Westseite). Andere Zuordnungen trägst du in
   `/config/packages/jarvis_eigene/sonnenschutz_rollos.yaml` ein und startest neu.
3. Kalibriere jeden Shelly einmal in der Shelly-App. Sonst kann er keine Zwischenstellung anfahren.
4. Stelle unter **Haus > Einstellungen** ein, wie weit die Rollos offen bleiben, und schalte „Sonnenschutz im Sommer“ ein.

Mit der Wetterstation WS90 bleibt der Sonnenschutz an trüben Tagen aus. Ändere dafür die Entitäts-ID ihres
Helligkeitswerts auf `sensor.helligkeit`. Sie sollte frei stehen und morgens wie abends Sonne bekommen.

**Rollo vor der Tür:** Damit niemand ausgesperrt wird, fährt es von allein nur herunter, wenn ein Türsensor
„geschlossen“ meldet. Gib dem Sensor die Entitäts-ID `binary_sensor.terrassentuer`. Ohne Sensor bleibt das
Rollo abends und bei Sonne oben. „Gute Nacht“ fährt es herunter, außer der Sensor meldet eine offene Tür.
Der Schalter „Alle Rollos“ fährt es immer mit.

## Weiter

Die Jarvis-App, der Zugriff vom Handy und der Touchscreen folgen in [Teil 2](pi.md).
