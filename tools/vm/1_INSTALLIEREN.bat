@echo off
rem Startet installieren.ps1 MIT Adminrechten. Windows fragt nach dem Admin-Passwort.
powershell -NoProfile -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"%~dp0installieren.ps1\"'"
