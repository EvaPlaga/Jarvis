# Teil 2: Jarvis auf dem Raspberry Pi

Voraussetzung ist [Teil 1](pi-1-home-assistant.md): Home Assistant läuft unter http://homeassistant.local:8123 und die Haussteuerung ist geladen. Plane etwa eine Stunde ein.

## 1. Daten vom PC mitnehmen

Nur nötig, wenn du Jarvis schon auf dem PC benutzt hast.

1. Melde dich auf dem PC in Jarvis als Verwaltung an.
2. Klicke unter **Mehr > Sicherung** auf **Sicherung herunterladen**. Die Datei enthält auch private Einträge, gib sie nicht weiter.
3. Beende Jarvis auf dem PC. Was du dort danach einträgst, kommt nicht mehr mit.

## 2. Jarvis installieren

1. Öffne in Home Assistant **Einstellungen > Apps > App installieren**.
2. Wähle oben rechts im Menü mit den drei Punkten **Repositories** und füge `https://github.com/EvaPlaga/Jarvis` hinzu.
3. Suche **Jarvis** und installiere es. Der Pi baut die App dabei selbst, das kann mehrere Minuten dauern.
4. Trage unter **Konfiguration** deinen Claude-Schlüssel ein, wenn du Gespräche nutzen möchtest. Du bekommst ihn in der [Claude Console](https://platform.claude.com/). Er kostet nach Verbrauch, setze dort ein Ausgabenlimit.
5. Starte die App und schalte **Beim Systemstart starten** und **Watchdog** ein.
6. Öffne das **Protokoll**. Dort steht der Einrichtungscode.
7. Öffne http://homeassistant.local:8080 und trage den Code ein. Spiele deine Sicherung ein oder lege einen neuen Zugang an.

Die Geräte aus Teil 1 sind schon eingetragen und erscheinen unter **Haus**.

## 3. Sichere Adresse für die iPhones

iPhones erlauben Mitteilungen nur über eine verschlüsselte Adresse. Dafür nutzt Jarvis [Tailscale](https://tailscale.com/), ein privates Netz zwischen euren Geräten. Es funktioniert zu Hause und unterwegs, und am Router wird nichts geöffnet. Für private Nutzung ist es [mit bis zu 6 Personen kostenlos](https://tailscale.com/pricing?plan=personal).

1. Lege ein Konto bei Tailscale an.
2. Öffne in der Verwaltung von Tailscale die Seite [DNS](https://login.tailscale.com/admin/dns). Prüfe, dass **MagicDNS** an ist, und schalte unter **HTTPS Certificates** HTTPS ein. Der Name `jarvis` und der zufällige Name eures Netzes stehen danach in einem [öffentlichen Zertifikatsverzeichnis](https://tailscale.com/docs/how-to/set-up-https-certificates). Erreichbar ist Jarvis trotzdem nur für eure Geräte.
3. Schalte in Home Assistant bei Jarvis unter **Konfiguration** den **sicheren Zugang** ein und starte die App neu.
4. Im **Protokoll** erscheint ein Link. Öffne ihn und melde dich bei Tailscale an. Kurz danach steht im Protokoll die Adresse, etwa `https://jarvis.<euer-netz>.ts.net`.
5. Öffne in Tailscale die Seite [Machines](https://login.tailscale.com/admin/machines) und wähle bei `jarvis` **Disable key expiry**. Sonst musst du den Pi regelmäßig neu anmelden.

## 4. Jedes iPhone einrichten

1. Lege in Jarvis unter **Mehr** für jede Person einen Zugang an.
2. Installiere auf dem iPhone die App **Tailscale**, melde dich im selben Netz an und schalte die Verbindung ein. Ein anderes VPN kann nicht gleichzeitig laufen.
3. Öffne die `https`-Adresse in Safari.
4. Tippe auf **Teilen** und dann auf **Zum Home-Bildschirm**.
5. Öffne Jarvis vom Home-Bildschirm und melde dich an.
6. Tippe unter **Mehr > Mitteilungen** auf **Auf diesem Gerät einschalten**. Es kommt sofort eine Testmitteilung.

Geht ein iPhone verloren, entferne es in Tailscale und setze in Jarvis unter **Mehr** ein neues Passwort für die Person. Damit sind alle ihre Geräte abgemeldet.

## 5. Touchscreen

1. Lege in Jarvis unter **Mehr** einen Zugang der Art **Touchscreen** an.
2. Öffne auf dem Gerät http://homeassistant.local:8080 und melde dich damit an.

Der Touchscreen zeigt nur Gemeinsames. Im eigenen WLAN braucht er kein Tailscale, die Verbindung ist dort aber unverschlüsselt.

## Später

- **Aktualisieren:** Neue Versionen zeigt Home Assistant unter **Einstellungen > System > Updates** an.
- **Sichern:** Die Sicherungen von Home Assistant enthalten auch Jarvis. Richte sie unter **Einstellungen > System > Backups** ein und bewahre eine Kopie außerhalb des Pi auf.
- **Geräte ändern:** Die Liste steht in `jarvis.yaml` im Konfigurationsordner der App. Starte die App danach neu.

## Wenn etwas nicht klappt

| Problem | Lösung |
|---|---|
| Kein Link im Protokoll | Hat der Pi Internet? Danach die App neu starten. |
| Die `https`-Adresse lädt nicht | Ist Tailscale auf dem iPhone verbunden und HTTPS aus Schritt 3 eingeschaltet? Danach die App neu starten. |
| Keine Mitteilungen | Jarvis vom Home-Bildschirm öffnen, nicht in Safari, und unter **Mehr** auf **Testen** tippen. |
| Ein Gerät ist „Nicht erreichbar“ | Die Entitäts-ID in Home Assistant mit `jarvis.yaml` vergleichen. |
