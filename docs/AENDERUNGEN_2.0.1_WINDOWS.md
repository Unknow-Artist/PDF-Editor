# PDF Editor 2.0.1 – Erster Windows-Build (08.12.2026)

Am 08.12.2026 wurde 2.0.1 zum ersten Mal unter Windows gebaut: Hyper-V-VM, **Windows 11 Pro 26H2
(Build 26300.9974)**, Python 3.14.10, Visual Studio Community 2026 (Laufzeit MSVC 14.52.37025), Git 2.56.1,
Inno Setup 6.7.4. Dabei sind Fehler aufgetreten, die unter Linux nicht sichtbar waren. Alle wurden behoben,
**ohne** eine Schutzmassnahme wegzulassen oder abzuschwächen. Versionen unverändert: PyMuPDF 1.28.2,
MuPDF 1.28.7, HarfBuzz 13.1.1, FreeType 2.15.0, Qt 6.11.3.

Nachweise: `docs/nachweise/2.0.1/windows-11-26h2/`. Hilfsskripte der VM: `tools/vm/`.

## Ergebnis des Builds

- PDF-Engine aus den Quellen gebaut, Lock `engine-build.lock.windows.json`: Wheel
  `pymupdf-1.28.2-cp314-abi3-win_amd64.whl` (SHA-256 `bc4886fc…3926d4b`), MuPDF 1.28.7, JavaScript nicht
  eingebaut (`js_supported_after_enable: 0`), Dokumentarten HTML/EPUB/TXT/MD/FB2 abgelehnt, PDFED-001 wirksam,
  Windows-Projekte ohne Tesseract/Leptonica.
- Sicherheits-Selbsttest des fertigen Programms: Dienst im **AppContainer** gestartet, **26 innere und
  34 äussere Prüfungen bestanden**, Signier-Funktionen gesperrt (15), Oberfläche ohne PDF-Engine.
- 143 native Dateien erfasst, 0 ohne Zuordnung; SBOM mit 194 Einträgen.
- Setup `PDF-Editor-Setup-2.0.1.exe`, SHA-256
  `d2ff0ff9f93b3a134a2179b0522f44d52992ce928c8d2d484f2bfed028810ee7` (nicht signiert – kein Zertifikat).
- CVE-Prüfung online (pypi.org, api.osv.dev): **ein offener Punkt**, siehe unten (OSV-2026-962). Der Build ist
  damit ausdrücklich **kein** geprüfter Release.

## Korrekturen

| # | Datei | Problem unter Windows | Korrektur |
|---|---|---|---|
| W1 | `tools/build_pymupdf.py` | MuPDF baut unter Windows (Visual-Studio-Projekte) Tesseract/Leptonica fest mit (`HAVE_TESSERACT`, `HAVE_LEPTONICA`, Projektverweis `libtesseract`); `PYMUPDF_SETUP_MUPDF_TESSERACT=0` wirkt dort nicht. Die Quellen werden bewusst nicht geholt → Build-Abbruch. | Härtung auch der Windows-Projektdatei `platform/win32/libmupdf.vcxproj`: Definitionen entfernt (alle Vorkommen, danach muss keines übrig sein), Projektverweis entfernt (genau eine Ersetzung). Fail-closed wie die übrigen Härtungen; im Lock vermerkt. |
| W2 | `tools/build_pymupdf.py` | MuPDF 1.28.7 legt das Toolset v142 (VS 2019) fest; mit Visual Studio 2026 nicht vorhanden. | Neu `PDFED_VS_YEAR=2026`: devenv.com dieser Installation und der von PyMuPDF/MuPDF vorgesehene Weg für neuere Versionen (`PYMUPDF_SETUP_MUPDF_VS_UPGRADE=1`, Kopie der bereits gehärteten Projekte nach `platform/win32-vs-upgrade`, `devenv /upgrade`). Ohne Variable unverändert (VS 2022 + v142). Toolchain steht im Lock (`toolchain`). |
| W3 | `build.py` | PyInstaller legte die C++-Laufzeit für die Engine (`msvcp140.dll`, `vcruntime140*.dll`) aus dem PySide6-Paket unter `PDF-Editor-Dienst\_internal\PySide6\` ab → Prüfung «Qt im PDF-Dienst» schlug (richtig) an; die Kopien waren zudem älter als der Compiler. | `service_msvc_runtime`: Laufzeit aus dem Redist-Ordner genau der Visual-Studio-Installation, mit der die Engine gebaut wurde, nach `_internal\`; jede DLL muss gültig von Microsoft signiert sein; `PySide6\` im Dienst wird nur entfernt, wenn er ausschliesslich Laufzeit-DLLs enthält, sonst Abbruch. Die Prüfung «kein Qt im Dienst» ist unverändert. |
| W4 | `build.py` | Signaturprüfung (W3) übergab die Pfade nicht richtig an PowerShell und stürzte bei Umlauten ab. | Pfade im Skript, Ausgabe UTF-8; jede nicht mögliche Prüfung = Abbruch. |
| W5 | `dllguard.py` | Windows meldet die Programmdatei selbst als geladenes Modul → «PDF-Editor.exe: nicht in der Positivliste». | Programmdatei (`<Name>.exe`) mit SHA-256 in der Positivliste; Test ergänzt. |
| W6 | `sandbox.py` | Fehlercode von `CreateProcessW` wurde erst nach `DeleteProcThreadAttributeList` gelesen (überschrieben). | Code sofort gesichert. |
| W7 | `sandbox.py` | **Ursache des Startfehlers 203** (`ERROR_ENVVAR_NOT_FOUND`): Für den Start eines AppContainer-Prozesses verlangt Windows `TEMP`, `TMP` und `LOCALAPPDATA` im übergebenen Umgebungsblock (Windows setzt sie im Container auf dessen eigene Ordner). Nachweis: `sandbox-diagnose-vor-korrektur.txt` – mit allen Schutzmassnahmen nur ohne AppContainer oder mit vollständiger Umgebung startbar. | Die drei Variablen werden übergeben; Block nach Windows-Regel ohne Gross-/Kleinschreibung sortiert. Der Dienst prüft weiterhin selbst, dass Benutzerdatei, Benutzerordner und Profil nicht zugreifbar sind. |
| W8 | `sandbox.py` | DEP-Abfrage mit 4 statt 8 Byte (`PROCESS_MITIGATION_DEP_POLICY`) → Abfrage abgelehnt, als «DEP nicht aktiv» gewertet (Start richtig verweigert). | Richtige Strukturgrösse; bei fehlgeschlagener Abfrage steht der Windows-Fehler in der Meldung. Prüfung unverändert streng. |
| W9 | `sandbox.py`, `pdf_service.py` | Mit ACG (kein dynamischer Code) ab Prozessbeginn bricht das PyInstaller-Startprogramm beim Import von ctypes (libffi legt ausführbaren Speicher an) mit `MemoryError` ab. | ACG setzt der Dienst **selbst als ersten Schritt** nach dem Python-Start (`enable_dynamic_code_prohibition`), **vor** dem Laden der Engine und vor jeder Anfrage; danach nicht mehr aufhebbar. Geprüft im Dienst (innere Prüfung) **und neu von aussen nach der Begrüssung** (`_WinProc.verify_outer`: alle Mitigationen inkl. ACG, Token, Job). Alle übrigen Mitigationen weiterhin ab Prozessbeginn. Siehe offenen Punkt O15. |
| W10 | `sandbox.py` | Die Probe «Programmstart gesperrt» kannte den Code 367 (`ERROR_CHILD_PROCESS_BLOCKED`) nicht – genau diesen liefert die Kindprozess-Sperre. | 367 als Nachweis anerkannt; jeder andere Fehler und ein erfolgreicher Start gelten weiterhin als nicht bestanden. |
| W11 | `build.bat` | Fehlte Python, erschien die Meldung für git. | Richtige Meldung. |
| W12 | `tools/sandbox_probe.py`, `tools/vm/` | – | Neues Messwerkzeug (nur Diagnose, verändert das Programm nicht) und die Hilfsskripte der Test-VM. |
| W13 | `tools/build_pymupdf.py` | Frischer Klon aus GitHub: (a) kurzer DNS-Aussetzer der VM → `git clone` brach mit «Could not resolve host: github.com» ab; (b) ohne `PDFED_VS_YEAR` hätte der Bau VS 2022 mit v142 vorausgesetzt und erst spät (MSB8020) abgebrochen. | (a) Netzwerkprüfung vor dem ersten Download und bis zu vier Versuche je Netzwerkschritt (Download, clone, fetch, Submodule; halbfertiger Klon wird vor dem nächsten Versuch entfernt), danach klare Meldung; alle Prüfungen (SHA-256, Commits) unverändert danach. (b) Visual Studio wird vor den Downloads geprüft: Standard VS 2026 (wie am 08.12.2026 geprüft) → sonst VS 2022 mit v142 → sonst klare Meldung, was fehlt (Lock `toolchain`). |
| W15 | `tools/build_pymupdf.py` | Projekt in einem tiefen Ordner (`C:\Users\<Name>\Documents\…`): Checkout von HarfBuzz scheiterte mit «Filename too long» (Testdateien mit sehr langen Namen, 260-Zeichen-Grenze). | Alle git-Befehle mit `core.longpaths=true` (gilt auch für Submodule); Hinweis bei langem Arbeitsordner (> 60 Zeichen), falls der Compiler später an die Grenze stösst. |
| W16 | `engine-dist/`, `engine-build.lock.json`, `build.bat`, `.gitignore`, `.gitattributes`, README | Auf anderen PCs scheiterte der Build an der Umgebung (Visual Studio/v142, git, lange Pfade, wackelige Verbindung), weil jede Maschine die Engine aus den Quellen bauen musste. | Das geprüfte Windows-Wheel der gehärteten Engine (gebaut 08.12.2026, Windows 11 26H2, VS 2026; SHA-256 `c1750a0d…24d26e07`, Lock mit allen Quell-Commits) wird im Repository mitgeliefert; `build.bat` prüft es per SHA-256 (`build.py --engine-status`) und installiert genau dieses Wheel – Neubau nur, wenn es fehlt oder nicht passt. Folge: nur noch Python 3.14 nötig (das Wheel ist cp314); `build.bat` sucht gezielt 3.14 und erneuert eine `.venv` mit anderer Version. Administratorrechte: nur noch Hinweis statt Abbruch (bei abgeschalteter Benutzerkontensteuerung läuft jeder Prozess erhöht). Lieferkette: Das Wheel ist eine Binärdatei aus unserem Build – nachprüfbar über den Lock (Quellen, Commits, Härtungen, Prüfergebnisse) und durch einen eigenen Neubau; bitweise Reproduzierbarkeit ist nicht nachgewiesen (offen). |
| W17 | `build.py` (`_bundled_msvc_runtime`), `engine-dist/msvc-runtime/` | Auf einem PC ohne Visual Studio 2026 brach der Build ab: Die C++-Laufzeit für den PDF-Dienst wurde aus dem Redist-Ordner der Visual-Studio-Installation geholt, mit der die Engine gebaut wurde (W3). | Die drei Laufzeit-DLLs (msvcp140, vcruntime140, vcruntime140_1; 14.52.37029.0, aus VS 2026 Redist `Microsoft.VC145.CRT`, App-lokale Weitergabe erlaubt) werden mit `runtime.lock.json` (SHA-256) mitgeliefert. `build.py` nimmt sie bevorzugt – Prüfsumme UND Microsoft-Signatur müssen stimmen, sonst Abbruch (kein stiller Wechsel der Quelle); nur wenn sie fehlen, wie bisher aus Visual Studio. |

## Neu: Update-Prüfung beim Bauen (W14)

`update_check.py` (neu), `build.py` (`run_update_check`, Option `--no-update-check`), `updates.bat` (neu),
`tests/update_check_test.py` (neu, 28 Prüfungen, in `run_all.py`).

- Meldet bei jedem Build (und mit `updates.bat` jederzeit), ob es neuere Versionen gibt: alle Python-Pakete
  aus `requirements*.txt` (pypi.org), PyMuPDF, MuPDF, FreeType, HarfBuzz, OpenJPEG, Brotli, zlib, jbig2dec
  (Versions-Tags derselben Quell-Repositories wie der Engine-Bau, per `git ls-remote`), Python (massgebend
  3.14.x wegen PySide6) und Inno Setup (massgebend 6.x wegen `setup.iss`). Ergebnis zusätzlich in
  `output\update-report.json`.
- Einstufung: aktuell / Fehlerbehebung derselben Reihe / neuere Version / nicht prüfbar. Eine gescheiterte oder
  nicht mögliche Abfrage gilt nie als «aktuell». Bewusst festgelegte Versionen (PyMuPDF, swig) tragen den Grund.
- **Ändert nichts und installiert nichts** – Versionen bleiben mit SHA-256 bzw. geprüften Commits festgelegt; die
  Ausgabe nennt die Stelle im Projekt. Bricht den Build nie ab (Sicherheitslücken: `cve_check.py`, das abbricht).
- Nur Bau-Werkzeug: Oberfläche und PDF-Dienst enthalten das Modul nicht (Test), das Programm hat weiterhin keinen
  Netzwerkzugriff und keine Update-Abfrage (Vorgabe 11/12 des Sicherheitsauftrags gilt für das Programm).
- Erster Lauf (08.12.2026, Linux-Prüfstand mit dem Windows-Lock): 16 aktuell, 8 neuere Versionen (u. a.
  PySide6 6.12.1, fontTools 4.69.1, HarfBuzz 15.2.0, zlib 1.4, PyMuPDF 2.2, swig 4.5.1), 6 nicht prüfbar.

## Noch offen (Windows)

- **OSV-2026-962** (HarfBuzz 13.1.1, «Use-of-uninitialized-value in iup_delta_optimize»): von der CVE-Prüfung
  als BLOCKIERT gemeldet, noch nicht bewertet (`cve_review.json`). Erreichbarkeit im übersetzten Code prüfen
  oder HarfBuzz mit Korrektur verwenden.
- Phase 3–7 der VM-Testanleitung: `tests\run_all.py` unter Windows, `--selftest-security` als
  **Standardbenutzer** und als Administrator, Diagnose-Prüfungen, manuelle Tests mit den Test-PDFs,
  Setup/Update/Deinstallation. Bisher nur der Selbsttest des Builds (als Benutzer «Claude»).
- O15: ACG greift erst nach dem Python-Start des Dienstes (vor jeder Eingabe; in dieser Zeit liest der Dienst
  nichts von aussen). Eine Variante mit ACG ab Prozessbeginn bräuchte ein Startprogramm ohne ctypes/libffi.
