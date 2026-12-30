@echo off
rem Startet Jarvis unter Windows. Beim ersten Mal wird alles Noetige eingerichtet.
setlocal
cd /d "%~dp0"
set "UMGEBUNG=.venv\Scripts\python.exe"

rem Die eigene Stimme gibt es nur fuer Python 3.11 bis 3.14. py allein nimmt das neueste.
if not exist %UMGEBUNG% goto einrichten
%UMGEBUNG% -c "import pip, sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 14))" >nul 2>&1
if not errorlevel 1 goto pakete

:einrichten
call :suchen
if defined VERSION goto anlegen
echo Fuer die eigene Stimme fehlt Python 3.11 bis 3.14. Python 3.13 wird jetzt geladen.
py install 3.13 2>nul
if errorlevel 1 pymanager install 3.13 2>nul
call :suchen
if defined VERSION goto anlegen

echo.
echo Es liess sich keine passende Python-Version finden. Jarvis laeuft, aber der Browser liest vor.
echo Fuer die eigene Stimme Python 3.13 installieren und Jarvis neu starten: https://www.python.org/downloads/
echo.
if not exist %UMGEBUNG% py -m venv .venv
if not exist %UMGEBUNG% goto fehler
goto pakete

:anlegen
echo Jarvis wird mit Python %VERSION% eingerichtet. Das dauert einige Minuten.
py -%VERSION% -m venv --clear .venv
if errorlevel 1 goto fehler

:pakete
%UMGEBUNG% -m pip install -q --disable-pip-version-check -r app\requirements.txt
if errorlevel 1 goto fehler
%UMGEBUNG% -m pip install -q --disable-pip-version-check -r app\requirements-stimme.txt
if errorlevel 1 echo Die eigene Stimme liess sich nicht installieren. Der Browser liest vor.
%UMGEBUNG% app --browser %*
goto ende

:suchen
set "VERSION="
for %%v in (3.11 3.12 3.14 3.13) do call :probieren %%v
exit /b 0

:probieren
py -%1 -c "" >nul 2>&1
if not errorlevel 1 set "VERSION=%1"
exit /b 0

:fehler
echo.
echo Das hat nicht geklappt. Ist Python installiert? https://www.python.org/downloads/
:ende
pause
