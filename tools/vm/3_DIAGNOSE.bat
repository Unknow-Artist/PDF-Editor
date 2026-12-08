@echo off
rem Diagnose des Sandbox-Starts - OHNE Adminrechte ausfuehren. Ergebnis: C:\Build\logs\sandbox_probe.txt
cd /d "C:\Build\pdf-editor"
".venv\Scripts\python.exe" -I tools\sandbox_probe.py > "C:\Build\logs\sandbox_probe.txt" 2>&1
cd /d "C:\Build\pdf-editor\dist\PDF-Editor"
powershell -NoProfile -Command "Start-Process '.\PDF-Editor.exe' -ArgumentList '--sandbox-diagnose' -RedirectStandardOutput 'C:\Build\logs\diagnose.txt' -RedirectStandardError 'C:\Build\logs\diagnose_err.txt' -Wait"
echo Fertig. Ergebnisse liegen in C:\Build\logs
pause
