# Hilfsskripte für die Windows-Test-VM

Mit diesen Skripten wurde 2.0.1 am 08.12.2026 in einer Hyper-V-VM (Windows 11 Pro 26H2, Build 26300.9974)
gebaut. Sie erwarten den Projektordner unter **`C:\Build\pdf-editor`** und die Skripte selbst in **`C:\Build`**.
Protokolle schreiben sie nach `C:\Build\logs`.

| Datei | Rechte | Zweck |
|---|---|---|
| `1_INSTALLIEREN.bat` → `installieren.ps1` | **Admin** (Windows fragt per UAC; Passwort tippt der Mensch selbst) | Installiert nur, was fehlt: Git (alle Benutzer), Visual Studio 2022 Community mit «Desktopentwicklung mit C++» und MSVC v142, Inno Setup 6.7.4. Jeder Download wird vor dem Start auf eine gültige Authenticode-Signatur des erwarteten Herausgebers geprüft (Johannes Schindelin, Microsoft Corporation, Pyrsys B.V.), sonst Abbruch. Protokoll: `installieren.log`. |
| `2_BAUEN.bat` | **ohne** Admin, als der Benutzer, dem `C:\Build` gehört | Startet `build.bat` mit Git im PATH und `PDFED_VS_YEAR=2026` (Engine mit Visual Studio 2026). Protokoll: `build.log`, danach `build_OK.txt` oder `build_ENDE_ohne_Setup.txt`. Für Visual Studio 2022 die Zeile `set "PDFED_VS_YEAR=2026"` entfernen. |
| `3_DIAGNOSE.bat` | **ohne** Admin | Messwerkzeug `tools\sandbox_probe.py` (Start des Dienstes im AppContainer, Varianten je ein Baustein weggelassen; der Dienst läuft dabei nie) und `PDF-Editor.exe --sandbox-diagnose`. Ergebnisse: `sandbox_probe.txt`, `diagnose.txt`. |

Hinweise
- Während des Builds braucht die VM Internet (pypi.org, github.com, Visual-Studio-Downloads). Für die Tests
  danach den Netzwerkadapter auf «Nicht verbunden» stellen.
- Der Build muss immer unter **demselben** Benutzer laufen, dem der Projektordner gehört (sonst meldet git
  «dubious ownership»). Kein `safe.directory` eintragen.
- Diese Skripte gehören nicht zum Programm und werden nicht ins Setup übernommen.
