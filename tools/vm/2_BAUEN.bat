@echo off
rem PDF Editor 2.0.1 bauen - OHNE Adminrechte, als der Benutzer, dem C:\Build gehoert (Claude).
rem Protokoll: C:\Build\logs\build.log
if /i "%~1"=="/run" goto :main
start "PDF Editor - Build" cmd /k call "%~f0" /run
exit /b
:main
setlocal
if not exist "C:\Build\logs" mkdir "C:\Build\logs"
del /q "C:\Build\logs\build_*.txt" 2>nul
set "PATH=%ProgramFiles%\Git\cmd;%PATH%"
rem Engine mit Visual Studio 2026 bauen (Projekte werden per devenv /upgrade umgestellt)
set "PDFED_VS_YEAR=2026"
cd /d "C:\Build\pdf-editor"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Continue'; & cmd /c 'C:\Build\pdf-editor\build.bat /run 2>&1' | Tee-Object -FilePath 'C:\Build\logs\build.log'; if (Test-Path 'C:\Build\pdf-editor\output\*.exe') { Set-Content 'C:\Build\logs\build_OK.txt' (Get-Date -Format s) } else { Set-Content 'C:\Build\logs\build_ENDE_ohne_Setup.txt' (Get-Date -Format s) }"
echo.
echo Build beendet. Protokoll: C:\Build\logs\build.log
