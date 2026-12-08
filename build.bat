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
if not exist "tools\build_pymupdf.py" goto :nozip
if not exist "requirements-engine-build.txt" goto :nozip

rem --- Hinweis bei Administratorrechten (nicht noetig; Dateien gehoeren dann den Administratoren) ---
net session >nul 2>&1 && (
    echo [HINWEIS] build.bat laeuft mit Administratorrechten. Das ist nicht noetig - besser per
    echo           Doppelklick im Explorer starten. Der Build laeuft trotzdem weiter.
    echo.
)

rem --- git: auch finden, wenn es installiert, aber nicht im PATH ist ---
where git >nul 2>&1 || if exist "%ProgramFiles%\Git\cmd\git.exe" set "PATH=%ProgramFiles%\Git\cmd;%PATH%"

rem --- Python suchen ---
rem "<nul": verhindert, dass ein Installations-Dialog (y/N) unsichtbar wartet
echo Suche Python...
rem Benoetigt wird Python 3.14: die mitgelieferte, gehaertete PDF-Engine (engine-dist) ist fuer 3.14 gebaut
set "PY="
py -3.14 -c "import sys" <nul >nul 2>&1 && set "PY=py -3.14"
if defined PY goto :pyfound
python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 14) else 1)" <nul >nul 2>&1 && set "PY=python"
if defined PY goto :pyfound
py -3 -c "import sys" <nul >nul 2>&1 && set "PY=py -3"
if defined PY goto :badpython
python -c "import sys" <nul >nul 2>&1 && set "PY=python"
if defined PY goto :badpython
goto :nopython

:pyfound
echo Python gefunden:
%PY% --version
echo.

rem --- Virtuelle Umgebung (wird bei Defekt neu erstellt) ---
if not exist ".venv\Scripts\python.exe" goto :makevenv
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 14) else 1)" >nul 2>&1 && goto :haveenv
echo Vorhandene Umgebung ist defekt oder nicht Python 3.14 und wird neu erstellt...
rmdir /s /q ".venv"
:makevenv
echo [1/4] Virtuelle Umgebung wird erstellt...
%PY% -m venv .venv || goto :error
:haveenv
set "VPY=.venv\Scripts\python.exe"

echo.
echo [2/4] Pakete werden installiert und geprueft (beim ersten Mal einige Minuten)...
echo       Quelle: pypi.org - nur exakt festgelegte Versionen mit SHA-256-Pruefung
echo       Zuerst pip selbst auf die festgelegte, gepruefte Version (requirements-pip.txt)
"%VPY%" -m pip install --disable-pip-version-check --no-input --require-hashes --only-binary=:all: --no-deps -r requirements-pip.txt || goto :error
"%VPY%" -m pip install --disable-pip-version-check --no-input --require-hashes --only-binary=:all: --no-deps -r requirements.txt -r requirements-build.txt || goto :error

echo.
echo [3/4] Gehaertete PDF-Engine (PyMuPDF 1.28.2 + MuPDF 1.28.7, ohne JavaScript)...
echo       Mitgeliefert in engine-dist (SHA-256 aus engine-build.lock.json) - kein Neubau noetig.
"%VPY%" -I build.py --engine-status && goto :engineok
echo       Mitgelieferte Engine fehlt oder passt nicht - sie wird aus den Quellen gebaut (20-60 Minuten).
echo       Benoetigt: git und Visual Studio 2026 (oder 2022 mit MSVC v142) mit "Desktopentwicklung mit C++".
echo       Internet noetig (github.com, pypi.org) - kurze Aussetzer werden automatisch wiederholt.
echo       Quellen: pypi.org (PyMuPDF-Quellpaket, SHA-256 geprueft) und github.com/ArtifexSoftware
echo       (exakte Commits geprueft). Eigene Umgebung .venv-engine (getrennt vom Programm).
where git >nul 2>&1 || goto :nogit
if not exist ".venv-engine\Scripts\python.exe" (
    %PY% -m venv .venv-engine || goto :error
)
".venv-engine\Scripts\python.exe" -m pip install --disable-pip-version-check --no-input --require-hashes --only-binary=:all: --no-deps -r requirements-pip.txt || goto :error
".venv-engine\Scripts\python.exe" -I tools\build_pymupdf.py || goto :error
:engineok
"%VPY%" -I build.py --install-engine || goto :error

echo.
echo [4/4] Programm und Setup werden gebaut (inkl. Pruefungen und Sandbox-Selbsttest)...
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

:nogit
echo [FEHLER] git wurde nicht gefunden (wird zum Holen der MuPDF-Quellen benoetigt).
echo   Installation z. B.:  winget install -e --id Git.Git
echo   Danach dieses Fenster schliessen und build.bat erneut doppelklicken.
goto :eof

:nopython
echo [FEHLER] Python wurde nicht gefunden.
echo.
echo   1. Python 3.14 installieren: https://www.python.org/downloads/
echo   2. Im Installer unten "Add python.exe to PATH" anhaken
echo   3. build.bat erneut doppelklicken
echo.
echo Hinweis: Auf deinem PC gibt es zwar den Befehl "py" bzw. "python", aber noch
echo keine installierte Python-Version (Microsoft-Store-Platzhalter oder Python
echo Install Manager ohne Laufzeit). Am einfachsten:
echo.
echo   Diesen Befehl hier eingeben und Enter druecken:
echo      winget install -e --id Python.Python.3.14
echo   Danach dieses Fenster schliessen und build.bat erneut doppelklicken.
goto :eof

:badpython
echo [FEHLER] Diese Python-Version wird nicht unterstuetzt:
%PY% --version
echo Benoetigt wird Python 3.14 (die mitgelieferte PDF-Engine ist dafuer gebaut;
echo PySide6 6.11.3 unterstuetzt keine neuere Version).
echo Installation z. B.:  winget install -e --id Python.Python.3.14
goto :eof

:error
echo.
echo [FEHLER] Der Build ist fehlgeschlagen. Die Ursache steht in den Meldungen oben.
echo Tipp: Ein Foto/Screenshot dieses Fensters hilft bei der Fehlersuche.
goto :eof
