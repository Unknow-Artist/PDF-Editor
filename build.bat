@echo off
rem ======================================================================
rem  PDF Editor - Programm + Setup erstellen
rem  Doppelklick genuegt. Das Fenster bleibt immer offen, auch bei Fehlern.
rem ======================================================================

rem In einem eigenen, offen bleibenden Fenster neu starten
if /i "%~1"=="/run" goto :main
start "PDF Editor - Build" cmd /k call "%~f0" /run
exit /b

:main
setlocal EnableExtensions
cd /d "%~dp0"

echo.
echo ============================================
echo   PDF Editor - Programm + Setup erstellen
echo ============================================
echo Ordner: %CD%
echo.

rem --- Wurde die ZIP-Datei entpackt? ---
if not exist "pdf_editor.py" goto :nozip
if not exist "build.py" goto :nozip
if not exist "requirements.txt" goto :nozip
if not exist "requirements-build.txt" goto :nozip
if not exist "requirements-pip.txt" goto :nozip
if not exist "installer\setup.iss" goto :nozip

rem --- Python suchen ---
rem "<nul": verhindert, dass ein Installations-Dialog (y/N) unsichtbar wartet
echo Suche Python...
set "PY="
py -3 -c "import sys" <nul >nul 2>&1 && set "PY=py -3"
if defined PY goto :pyfound
echo   - "py" liefert kein Python
python -c "import sys" <nul >nul 2>&1 && set "PY=python"
if defined PY goto :pyfound
echo   - "python" liefert kein Python
goto :nopython
:pyfound
%PY% -c "import sys; sys.exit(0 if (3, 11) <= sys.version_info[:2] <= (3, 15) else 1)" >nul 2>&1 || goto :badpython
echo Python gefunden:
%PY% --version
echo.

rem --- Virtuelle Umgebung (wird bei Defekt neu erstellt) ---
if not exist ".venv\Scripts\python.exe" goto :makevenv
".venv\Scripts\python.exe" -c "import sys" >nul 2>&1 && goto :haveenv
echo Vorhandene Umgebung ist defekt und wird neu erstellt...
rmdir /s /q ".venv"
:makevenv
echo [1/3] Virtuelle Umgebung wird erstellt...
%PY% -m venv .venv || goto :error
:haveenv
set "VPY=.venv\Scripts\python.exe"

echo.
echo [2/3] Pakete werden installiert und geprueft (beim ersten Mal einige Minuten)...
echo       Quelle: pypi.org - nur exakt festgelegte Versionen mit SHA-256-Pruefung
echo       Zuerst pip selbst auf die festgelegte, gepruefte Version (requirements-pip.txt)
"%VPY%" -m pip install --disable-pip-version-check --no-input --require-hashes --only-binary=:all: --no-deps -r requirements-pip.txt || goto :error
"%VPY%" -m pip install --disable-pip-version-check --no-input --require-hashes --only-binary=:all: --no-deps -r requirements.txt -r requirements-build.txt || goto :error

echo.
echo [3/3] Programm und Setup werden gebaut...
"%VPY%" build.py || goto :error

echo.
echo ============================================
echo   FERTIG - das Setup liegt im Ordner "output"
echo ============================================
if exist "output" explorer "output"
echo.
echo Dieses Fenster kann jetzt geschlossen werden.
goto :eof

:nozip
echo [FEHLER] Es fehlen Dateien neben build.bat.
echo.
echo Wahrscheinlich wurde build.bat direkt aus der ZIP-Datei gestartet.
echo So geht es:
echo   1. Rechtsklick auf PDF-Editor.zip, dann "Alle extrahieren..."
echo   2. Im entpackten Ordner "pdf-editor" build.bat doppelklicken
goto :eof

:nopython
echo [FEHLER] Python wurde nicht gefunden.
echo.
echo   1. Python 3.11 oder neuer installieren: https://www.python.org/downloads/
echo   2. Im Installer unten "Add python.exe to PATH" anhaken
echo   3. build.bat erneut doppelklicken
echo.
echo Hinweis: Auf deinem PC gibt es zwar den Befehl "py" bzw. "python", aber noch
echo keine installierte Python-Version (Microsoft-Store-Platzhalter oder Python
echo Install Manager ohne Laufzeit). Am einfachsten:
echo.
echo   Diesen Befehl hier eingeben und Enter druecken:
echo      winget install -e --id Python.Python.3.15
echo   Danach dieses Fenster schliessen und build.bat erneut doppelklicken.
goto :eof

:badpython
echo [FEHLER] Diese Python-Version wird nicht unterstuetzt:
%PY% --version
echo Benoetigt wird Python 3.11 bis 3.15 (PyInstaller unterstuetzt noch keine neuere Version).
echo Installation z. B.:  winget install -e --id Python.Python.3.15
goto :eof

:error
echo.
echo [FEHLER] Der Build ist fehlgeschlagen. Die Ursache steht in den Meldungen oben.
echo Tipp: Ein Foto/Screenshot dieses Fensters hilft bei der Fehlersuche.
goto :eof
