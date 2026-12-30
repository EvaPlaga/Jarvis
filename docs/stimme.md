# Stimme von Google einrichten

Ohne weitere Einrichtung berechnet Jarvis seine Stimme selbst. Auf langsamen Rechnern dauert das. Die Stimmen „Chirp 3 HD“ von Google klingen natürlicher und rechnen nicht auf deinem Gerät. Voreingestellt ist die Männerstimme Charon.

**Datenschutz:** Jeder Text, den Jarvis vorliest, geht an Google, auch private Termine, nach denen jemand fragt. Google [protokolliert die Texte laut eigener Angabe nicht](https://docs.cloud.google.com/text-to-speech/docs/data-logging). Jarvis nutzt die [Rechenzentren in der EU](https://docs.cloud.google.com/text-to-speech/docs/endpoints).

**Kosten:** [Eine Million Zeichen im Monat sind frei](https://cloud.google.com/text-to-speech/pricing?hl=de), danach kosten sie 30 US-Dollar je Million. 100 Antworten am Tag sind grob 450.000 Zeichen im Monat. Google verlangt trotzdem ein Zahlungsmittel.

## 1. Konto anlegen

1. Öffne https://cloud.google.com/free?hl=de, klicke auf **Jetzt kostenlos starten** und melde dich mit einem Google-Konto an.
2. Google fragt nach Adresse und Zahlungsmittel. In Deutschland ist der Kontotyp [mit „Unternehmen“ vorbelegt, wählbar ist „Einzelunternehmer“](https://docs.cloud.google.com/billing/docs/how-to/create-billing-account?hl=de). Lies, was Google dort verlangt, der Kontotyp lässt sich später nicht ändern.
3. Der [Testzeitraum endet nach 90 Tagen](https://docs.cloud.google.com/free/docs/free-cloud-features?hl=de). Danach liest Google nur weiter vor, wenn du in der Console das kostenpflichtige Konto aktivierst. Die freie Million gilt auch dann.

## 2. Schlüssel erstellen

1. Öffne [Cloud Text-to-Speech API](https://console.cloud.google.com/apis/library/texttospeech.googleapis.com) und klicke auf **Aktivieren**.
2. Öffne [Anmeldedaten](https://console.cloud.google.com/apis/credentials) und wähle **Anmeldedaten erstellen > API-Schlüssel**.
3. Wähle unter **API-Einschränkungen** nur **Cloud Text-to-Speech API**. Das Häkchen beim Dienstkonto bleibt leer.
4. Kopiere den Schlüssel. Behandle ihn wie ein Passwort.
5. Lege unter [Budgets](https://console.cloud.google.com/billing/budgets) am besten ein kleines Budget an, dann schreibt Google dir, falls Kosten entstehen. Eine Benachrichtigung allein stoppt die Ausgaben nicht.

## 3. In Jarvis eintragen

- **PC:** Öffne `.env` im Jarvis-Ordner mit dem Editor und ergänze eine Zeile `GOOGLE_TTS_KEY=` mit dem Schlüssel dahinter. Starte Jarvis neu.
- **Pi:** Trage den Schlüssel in Home Assistant bei Jarvis unter **Konfiguration** ein und starte die App neu.

Steht in deiner `jarvis.yaml` unter `stimme` schon `anbieter: lokal`, ändere das in `anbieter: google`.

Unter **Mehr > Stimme** hörst du eine Probe und kannst für jedes Gerät eine andere Stimme wählen. Klappt etwas nicht, steht der Grund dort und im Startfenster. Fällt Google aus, liest die Stimme zu Hause vor. Beim ersten Ausfall muss sie erst laden, so lange liest der Browser.
