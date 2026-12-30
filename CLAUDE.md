# Hinweise für Claude

- Oberfläche, Anleitungen und Meldungen auf Deutsch, Bezeichner im Code auf Englisch.
- Das Repo ist öffentlich. Keine persönlichen Daten, Namen, Adressen, Gerätekennungen oder Schlüssel einchecken, auch nicht in Beispielen oder Tests.
- Dienste nur über die Schnittstellen in `jarvis/providers/base.py` anbinden. Private Einträge dürfen nie bei anderen Personen oder auf dem Touchscreen erscheinen; dazu gehört ein Test.
- Zeiten sind Ortszeiten des Haushalts ohne Zeitzone.
- Die Oberfläche kommt ohne Build-Schritt und fremde Skripte aus. Texte nie als HTML einsetzen.
- Tests: `python -m pytest`
