@echo off
rem Startet Jarvis unter Windows. Beim ersten Mal wird alles Noetige eingerichtet.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -m venv .venv || goto fehler
.venv\Scripts\python -m pip install -q -r app\requirements.txt || goto fehler
.venv\Scripts\python -m pip install -q -r app\requirements-stimme.txt || echo Die eigene Stimme liess sich nicht installieren. Der Browser liest vor.
.venv\Scripts\python app --browser %*
goto ende
:fehler
echo.
echo Das hat nicht geklappt. Ist Python installiert? https://www.python.org/downloads/
:ende
pause
