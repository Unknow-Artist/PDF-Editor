@echo off
rem ======================================================================
rem  PDF Editor - nach neueren Versionen der Bestandteile suchen
rem  Nur Hinweis: Es wird nichts geaendert und nichts installiert.
rem  (Laeuft auch automatisch bei jedem build.bat.)
rem ======================================================================
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -I update_check.py
) else (
    py -3 -I update_check.py
)
echo.
pause
