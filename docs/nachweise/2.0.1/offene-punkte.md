# Offene Sicherheitspunkte PDF Editor 2.0.1 (Stand 08.12.2026)

| # | Punkt | Was ist zu tun | Status |
|---|---|---|---|
| O1 | Windows-11-Ausführung (08.12.2026: Build + Selbsttest bestanden, siehe AENDERUNGEN_2.0.1_WINDOWS.md) | Auf Testrechner: Standardkonto + Administratorkonto, mit üblichem Virenschutz: `PDF-Editor.exe --sandbox-diagnose`, `--selftest-security`, `python tests\run_all.py` (Windows-Engine) | TEILWEISE ERLEDIGT |
| O1a | Startweg `CreateProcessW` + AppContainer, Entfernen der Privilegien am Lowbox-Token | in O1 enthalten; bei Fehler Meldung/Diagnose prüfen – **keine** Abschwächung einbauen | im Selbsttest bestanden (nach W6/W7); Standard-/Adminkonto offen |
| O1b | `SetDefaultDllDirectories` mit PyInstaller/PySide6/PyMuPDF | in O1 enthalten | bestanden |
| O1c | DLL-Positivliste unter Windows, Virenschutz-DLLs | in O1 enthalten; ggf. `dll-ausnahmen.json` durch Administrator | im Selbsttest bestanden (nach W5); Virenschutz offen |
| O1d | Zwischenablage (Win32: PNG, CF_DIBV5, CF_DIB), Screenshots | in O1 enthalten | offen |
| O1e | DPAPI-Unterschrift (zufällige Zwischendatei) | in O1 enthalten | offen |
| O1f | Installer, Update von 2.0.0, Deinstallation | in O1 enthalten | offen |
| O2 | Windows-Bau der Engine mit HarfBuzz 13.1.1 und abgeschalteten Dokumentarten | `python -I tools\build_pymupdf.py` unter Windows; Lock prüfen | ERLEDIGT (08.12.2026) |
| O3 | Vollständige Online-CVE-Prüfung (pypi.org + api.osv.dev), Python ≥ 3.14.10 | `build.py --release` | offen |
| O4 | Inhalte in Bildern (OCR) und Schriftprogrammen nicht textdurchsucht | bewusst dokumentiert; ggf. künftig OCR im Dienst | teilweise mitigiert |
| O5 | `boxes.py` liest Inhaltsströme eigener Seiten über die Engine | auf `engine.stream_bytes` umstellen (benötigt Umbau der Modulabhängigkeit) | teilweise mitigiert |
| O6 | Speichern trotz nicht prüfbarer Inhalte nach Bestätigung | bestehende Funktion; Zustand «nicht verifizierbar» | teilweise mitigiert |
| O7 | Nicht abfragbare Mitigationen (SEHOP, Heap-Abbruch, Modul-Manipulationsschutz, Seitenkanal) | gesetzt, nicht von aussen geprüft | offen |
| O8 | LPAC | nach Windows-Test prüfen (Programmordner-ACL `S-1-15-2-2`, Schriften) | offen |
| O9 | CPU-Zeitgrenze im Job | Zeitgrenzen je Anfrage beenden den Dienst; Job-CPU-Grenze optional | teilweise mitigiert |
| O10 | Engine-Leser XPS/SVG/CBZ/Bilder noch übersetzt | nur PDF wird geöffnet; optional abschalten (Wrapper-Bau prüfen) | teilweise mitigiert |
| O11 | Linux-Entwicklungs-Sandbox: Besitzer im User-Namensraum | nur Entwicklung | dokumentiert |
| O12 | Austausch der Zwischendatei erkannt, nicht verhindert | Windows: Handle ohne Freigabe bis nach dem Ersetzen halten | teilweise mitigiert |
| O13 | Ausnahmen in `cve_review.json` vom Inhaber bestätigen | Durchsicht | offen |
| O14 | OSV-2026-962 HarfBuzz 13.1.1 (iup_delta_optimize) | Erreichbarkeit im übersetzten Code prüfen oder korrigierte HarfBuzz verwenden; in `cve_review.json` bewerten | NEU, offen |
| O15 | ACG erst nach dem Python-Start des Dienstes (W9) | Startprogramm ohne ctypes/libffi wäre Voraussetzung für ACG ab Prozessbeginn | dokumentiert |
