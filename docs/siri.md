# Jarvis über Siri und die Aktionstaste

Du sagst „Hey Siri, Jarvis“ oder drückst die Aktionstaste, sprichst deinen Satz, und das iPhone liest die Antwort vor. Die App bleibt dabei zu. Jede Person richtet das auf ihrem eigenen iPhone ein, das dauert etwa zehn Minuten.

Die Bezeichnungen in der App „Kurzbefehle“ können je nach iOS-Version leicht abweichen.

## Voraussetzungen

- Jarvis ab Version 0.3.0 läuft, und Gespräche funktionieren in der App.
- Das iPhone erreicht Jarvis über die `https`-Adresse von Tailscale, siehe [README](../README.md#starten) oder auf dem Pi [Teil 2](pi.md#3-sichere-adresse-für-die-iphones).
- Tailscale ist auf dem iPhone verbunden. Damit es das bleibt: Tippe in der App Tailscale auf dein Profilbild, dann auf **VPN On Demand**, schalte es ein und wähle für WLAN und Mobilfunk **Always**.

## 1. Schlüssel erstellen

1. Öffne Jarvis auf dem iPhone und tippe auf **Mehr**.
2. Tippe bei **Siri und Aktionstaste** auf **Schlüssel erstellen**.
3. Lass die Seite offen. Du kopierst von dort gleich **Adresse** und **Schlüssel**. Wechselst du in Jarvis den Bereich, ist der Schlüssel nicht mehr zu sehen, dann erstellst du einfach einen neuen.

## 2. Kurzbefehl anlegen

Öffne die App **Kurzbefehle**, tippe auf **+** und füge nacheinander drei Aktionen hinzu. Du findest sie über die Suche.

1. **Text diktieren**
   - Sprache: Deutsch
   - Stopp: Nach Pause
2. **Inhalte von URL abrufen**
   - URL: die kopierte **Adresse**
   - Tippe auf den Pfeil oder **Mehr anzeigen**.
   - Methode: **POST**
   - Header: Füge einen hinzu. Links kommt `Authorization` hin, rechts der kopierte **Schlüssel**. Er beginnt mit `Bearer`.
   - Haupttext anfordern: **JSON**. Füge ein Feld der Art **Text** hinzu. Links kommt `text` hin, klein geschrieben, rechts wählst du die Variable **Diktierter Text**.
3. **Text sprechen**
   - Als Text wählst du **Inhalte der URL**.
   - Sprache: Deutsch. Hier wählst du auch die Stimme.

Benenne den Kurzbefehl **Jarvis**. Starte ihn einmal von Hand und erlaube Mikrofon und die Verbindung zu deiner Adresse.

## 3. Starten

- **Siri:** Sag „Hey Siri, Jarvis“. Versteht Siri den Namen schlecht, benenne den Kurzbefehl um, zum Beispiel in „Frag Jarvis“.
- **Aktionstaste:** Öffne **Einstellungen > Aktionstaste**, wische zu **Kurzbefehl** und wähle **Jarvis**. Die Taste haben das iPhone 15 Pro und die meisten neueren Modelle.
- **Ältere iPhones:** Unter **Einstellungen > Bedienungshilfen > Tippen > Auf Rückseite tippen** startest du den Kurzbefehl, indem du zweimal auf die Rückseite tippst.

Fragt Jarvis zurück, starte den Kurzbefehl noch einmal und antworte. Jarvis merkt sich das Gespräch eine halbe Stunde lang, auch zusammen mit dem Gespräch in der App.

## Sicherheit

- Der Schlüssel öffnet nur das Gespräch. Darüber kann man aber deine Termine und Listen abfragen und ändern, auch private, und Geräte im Haus steuern. Gib den Kurzbefehl deshalb nicht weiter, er enthält den Schlüssel.
- **Gesperrtes iPhone:** Läuft der Kurzbefehl auch bei gesperrtem Bildschirm, kann ihn jeder benutzen, der das iPhone in der Hand hält. Möchtest du das nicht, schalte es in den Einstellungen des Kurzbefehls unter **Datenschutz** aus.
- **iPhone verloren:** Tippe in Jarvis unter **Mehr > Siri und Aktionstaste** auf **Zugang entfernen**. Ein neues Passwort beendet den Zugang ebenfalls.
- Dein Satz und die Einträge, die Jarvis zum Antworten liest, gehen wie bei jedem Gespräch an Anthropic. Das Diktat übernimmt Apple.

## Umzug auf den Pi

Schlüssel ziehen mit der Sicherung nicht um. Erstelle auf dem Pi einen neuen und ersetze im Kurzbefehl **Adresse** und **Schlüssel**.

## Wenn etwas nicht klappt

| Problem | Lösung |
|---|---|
| Der Server wurde nicht gefunden, oder es dauert lange und bricht ab | Ist Tailscale auf dem iPhone verbunden? Läuft Jarvis, und ist der Rechner wach? Am PC muss auch `tailscale serve 8080` laufen. |
| „Der Siri-Schlüssel gilt nicht mehr“ | Erstelle einen neuen und setze ihn im Header ein. Rechts muss `Bearer`, ein Leerzeichen und der Schlüssel stehen. |
| „Ich habe nichts verstanden“ | Heißt das JSON-Feld genau `text`, und steht rechts **Diktierter Text**? |
| `Not Found` oder `Method Not Allowed` | Endet die Adresse auf `/api/siri`, und steht die Methode auf **POST**? Läuft Jarvis ab Version 0.3.0? |
| Es kommt eine Antwort, aber nichts wird vorgelesen | Steht bei **Text sprechen** die Variable **Inhalte der URL**? Ist die Lautstärke an? |
