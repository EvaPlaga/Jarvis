@echo off
rem Startet Jarvis unter Windows. Beim ersten Mal wird alles Noetige eingerichtet.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -m venv .venv || goto fehler
.venv\Scripts\python -m pip install -q -r requirements.txt || goto fehler
start "" http://localhost:8080
.venv\Scripts\python -m jarvis %*
goto ende
:fehler
echo.
echo Das hat nicht geklappt. Ist Python installiert? https://www.python.org/downloads/
:ende
pause
