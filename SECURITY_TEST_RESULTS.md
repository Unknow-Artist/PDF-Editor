# Testergebnisse PDF Editor 2.0.2

**Umgebung:** Linux (Container), Python 3.13.18, PyMuPDF 1.28.2 / MuPDF 1.28.2 **von PyPI** (nicht die gehärtete Engine; Tests laufen dann ausdrücklich als «Entwicklungsnachweis» mit `PDFEDITOR_ALLOW_JS_ENGINE=1`), PySide6 6.11.3 (Qt offscreen), Entwicklungs-Sandbox des Dienstes (Namensräume, Landlock, no_new_privs). Datum: 08.–09.12.2026.
**Nicht getestet:** alles Windows-Spezifische (siehe `SECURITY_TESTPLAN_WINDOWS.md`). Linux-Ergebnisse bestätigen keine Windows-Eigenschaften.
**Testdaten:** ausschliesslich von den Tests selbst erzeugte, harmlose PDFs/Bilder (keine fremden oder vertraulichen Dokumente). Die «Bomben» sind Leerzeichen-/Nullbyte-Ströme.

## 1. Gesamtlauf `tests/run_all.py`

| Testdatei | vorher (2.0.1) | nachher (2.0.2) |
|---|---|---|
| architecture_test | 28/28 | 29/29 (neu: geschützte Ansicht im eigenen Prozess) |
| security_test | 40/40 | 40/40 |
| function_test | 29/29 | 30/30 («T+ Text» jetzt per Direkteingabe statt Dialog) |
| pages_test | 21/21 | 21/21 |
| boxes_test | 38/38 | 38/38 |
| objects_test | 56/56 | 56/56 |
| hardening_test | 65/65 | 65/65 |
| redaction_test | 67/67 | 67/67 |
| review_test | 39/39 | 39/39 |
| textredact_test | 42/42 | 42/42 |
| deps_test | 54/56 ¹ | 55/57 ¹ (neu: Release-Sperre für KI-Bewertungen) |
| qt_test | 46/46, 2 übersprungen | 46/46, 2 übersprungen (neue Fehlerfälle im Selbsttest-Bericht) |
| streams_test | 70/70 | 71/71 (Austausch der Zwischendatei: 2 Fälle, jetzt vor dem Ersetzen) |
| dll_test | 35/35 | 35/35 |
| harfbuzz_test | 17/17 | 17/17 |
| update_check_test | 28/28 | 28/28 |
| **v202_test (neu)** | – | **60/60, 3 übersprungen** |
| **textinline_test (neu)** | – | **28/28** (Direkteingabe «T+ Text», Strg+C/Strg+V für Textfelder) |
| **reboot_resistance_test (neu)** | – | **6/6** (bösartige PDF kann den PC nicht neu starten) |
| **editing_regression_test (neu)** | – | **16/16** (eigene PDFs bleiben voll bearbeitbar) |
| **Summe** | – | **789/791 bestanden, 5 übersprungen** |

¹ Die 2 Fehlschläge sind in beiden Läufen dieselben: «Gehärtete Engine: PyMuPDF 1.28.2 / MuPDF 1.28.2 (Lock: 1.28.7)» und «Installierte Engine-Bibliotheken byte-gleich mit dem geprüften Wheel». Ursache: In der Prüfumgebung ist absichtlich das PyPI-PyMuPDF installiert. Das ist **kein** Programmfehler, aber auch **kein** Nachweis mit der gehärteten Engine (Testplan W-0.3).
Protokolle: `docs/nachweise/2.0.2/tests-linux.log` (nachher), `docs/nachweise/2.0.2/tests-linux-vorher-2.0.1.log` (vorher; dort brachen deps_test/qt_test zunächst wegen eines fehlenden Prüfwerkzeugs `packaging` ab und wurden nach dessen Installation einzeln wiederholt: 54/56 bzw. 46/46).

## 2. Neue Regressionstests (`tests/v202_test.py`)

Alle mit selbst erzeugten Testdaten; «Nebenwirkungen» = Auswirkungen des Tests selbst auf das System.

| Test-ID | Zweck | Testdaten | Schritte | Erwartet | Tatsächlich | Ergebnis | Fehlerprotokoll | Nebenwirkungen |
|---|---|---|---|---|---|---|---|---|
| A1 | Testdatei klein | PDF mit 256-MB-Inhaltsstrom (80:1) | erzeugen | < 6 MB | 3,3 MB | bestanden | – | Datei im Temp-Arbeitsordner, danach gelöscht |
| A2 | Begrenztes Lesen | A1 | `boxes.page_content` in eigenem Prozess | `SecurityError` «zu gross» | «… über 64 MB», 0,07 s | bestanden | – | – |
| A3 | Fail-safe | A1 | `boxes.list_boxes` | 0 Felder, kein Absturz | 0 | bestanden | – | – |
| A4 | Speicher | A1 | ru_maxrss vorher/nachher | < 150 MB zusätzlich | +35 MB | bestanden | – | – |
| A5 | Gegenprobe | A1 | `page.read_contents()` (Methode bis 2.0.1) | entpackt 256 MB | 268'800'079 Byte, +517 MB | bestanden (Lücke war real) | – | kurzzeitig ~0,5 GB RAM |
| A6 | Quelltext | boxes.py | Suche nach `read_contents()`/`xref_stream(` | keine Lesestelle mehr | keine | bestanden | – | – |
| A7 | Funktion | neues Textfeld | anlegen, finden, verschieben | funktioniert | ok | bestanden | – | – |
| B1 | Struktur FILE_RENAME_INFO | Pfad `\\?\C:\Daten\Bericht.pdf` | Puffer berechnen | x64-Layout | ok | bestanden | – | – |
| B2 | Wörtliche Pfade | Laufwerk/UNC | `verbatim_path` | `\\?\…`, `\\?\UNC\…` | ok | bestanden | – | – |
| B3 | Privater Unterordner | Ziel-PDF | während der Prüfung Ordnerrechte lesen | 0700 | 0o700 | bestanden | – | – |
| B4 | Original bei Prüffehler | Ziel-PDF | verify wirft `RedactionError` | Original unverändert, keine Reste | ok | bestanden | – | – |
| B5 | Normales Speichern | Ziel-PDF | speichern | Ziel = Daten, keine Reste | ok | bestanden | – | – |
| B6 | Verknüpfung als Ziel | Symlink → fremde Datei | speichern auf Symlink | fremde Datei unverändert | ok | bestanden | – | – |
| B7 | Aufräumen | alter eigener + fremder Ordner | `cleanup_stale_temp` | nur eigener entfernt | 1 entfernt | bestanden | – | – |
| B8 | Windows: exklusiver Handle | – | – | – | – | **übersprungen** (nur Windows) | – | – |
| streams-Swap | Austausch während Prüfung | Zwischendatei | (a) Inhalt überschreiben, (b) Eintrag ersetzen | Fehler **vor** dem Ersetzen, Original bleibt | beide erkannt, Original «alt» | bestanden | – | – |
| C1–C5 | CPU-Grenze/LPAC statisch | Quelltext, Konstanten | prüfen | 50 %, Flags 0x5, Struktur 8 Byte, Abbruch bei Fehler, Aussen-/Innenprüfung, LPAC aus, Setup-Recht nur mit LPAC | ok | bestanden | – | – |
| C6 | CPU-Grenze/LPAC im Dienst | – | – | – | – | **übersprungen** (nur Windows) | – | – |
| D1 | DLL-Laderichtlinie | – | Linux: nichts zu tun | (True, «nicht Windows») | ok | bestanden; Windows-Teil **übersprungen** | – | – |
| D2 | Abbruch/Selbsttest | Quelltext | prüfen | vorhanden | ok | bestanden | – | – |
| E1–E4 | Unbekannte Aktionen | PDFs mit `/S /SpezialAktion` (Wörterbuch), Aktions-Objekt `/HerstellerErweiterung`, `/GoTo`, Strukturelement `/S /P` | `active_content` | 1, 1, keine, keine | wie erwartet | bestanden | – | – |
| E5 | XFA | PDF mit `/AcroForm/XFA` (enthält `<script>`, nie ausgeführt) | `active_content` | XFA gemeldet | ok | bestanden | – | – |
| E6–E7 | Zustand | Befunde | `secstate.document_states` | «Nicht vollständig überprüft», Gegenprobe «Geprüft» | ok | bestanden | – | – |
| E8–E9 | Bereinigen | E1, E5 | `remove_active_content` + `verify_clean` | entfernt, Endprüfung leer | (1, []) je | bestanden | – | – |
| E2-1 | Begriff + Bild | PDF mit grauem Bild, ohne Begriff | `verify_saved` im frischen Dienst mit Begriff | «nicht verifizierbar», Hinweis Bildinhalte | ok | bestanden | – | Dienst-Prozess gestartet/beendet |
| E2-2 | Gegenprobe | PDF ohne Bild | wie E2-1 | «verifiziert» | ok | bestanden | – | – |
| E2-3 | Bericht | Ergebnis E2-1 | `redaction_report_lines` | kein ✓ beim Begriff | ok | bestanden | – | – |
| F1–F2 | Zone.Identifier | Texte (BOM, Leerzeichen, falsch) | Parser | 3/4 erkannt, sonst None | ok | bestanden | – | – |
| F3–F8 | Gründe | Pfade, Zonen, Funde (Umgebung simuliert) | `protectedview.reasons` | je wie Regel | ok | bestanden | – | – |
| F9 | Sperrliste vollständig | `protocol.OPS` | `blocked` je Operation | 38 ändernde gesperrt, 27 lesende frei | ok | bestanden | – | – |
| F10–F18 | Oberfläche | lokale PDF, PDF mit JavaScript (OpenAction, nie ausgeführt), PDF im Temp-Ordner | öffnen, bearbeiten versuchen, Werkzeug wählen, darstellen, freigeben, Einstellung, neues Dokument | wie Regel; Dokument unverändert solange geschützt | ok | bestanden | – | Testdateien unter `tests/_v202_ausserhalb_temp`, danach gelöscht |
| G1–G2 | Deinstallation | `setup.iss` | statisch | Vorgabe «Nein», keine Benutzerordner | ok | bestanden (Installer **nicht** ausgeführt) | – | – |
| H1 | OSV-2026-962 | `cve_review.json` | Eintrag/Bereich | 11.5.0–14.3.1, nicht erreichbar, KI | ok | bestanden | – | – |
| H2–H5 | Release-Sperre | Test-Datenbank | `evaluate` mit/ohne Bestätigung | blockiert ohne, frei mit, Zukunftsdatum zählt nicht | ok | bestanden | – | – |
| H6 | Bindung ohne Subset | installierte Engine | `dir(pymupdf.mupdf)` | keine `hb_subset` | [] | bestanden | – | – |

## 3. Weitere Prüfungen
| Prüfung | Ergebnis |
|---|---|
| CVE-Prüfung online (pypi.org) für 11 festgelegte Pakete | keine gemeldeten Lücken |
| CVE-Prüfung online (api.osv.dev, native Bestandteile per Commit) | **nicht erreichbar** aus der Prüfumgebung (URLError) → UNVOLLSTÄNDIG; Bericht `docs/nachweise/2.0.2/cve-report-2.0.2.json` |
| Statische Prüfung MuPDF 1.28.7 (Commit 7f219ad8) auf `hb_subset`-Aufrufe | keine; Nachweis `docs/nachweise/2.0.2/harfbuzz-osv-2026-962.txt` |
| pyflakes auf geänderte Dateien | keine neuen Warnungen (bestehende: nicht genutzte Re-Exporte in `security.py`) |

## 3b. Neustart/Herunterfahren durch eine bösartige PDF (Wunsch: «nur neu starten und loggen»)

Statt echte Schadsoftware zu schreiben, die den PC neu startet, wurde – wie für Sandboxes üblich und sicher –
nachgewiesen, dass dem isolierten PDF-Dienst GENAU DIE RECHTE FEHLEN, die ein Neustart bräuchte. Es wurde
**keine** Herunterfahren-Funktion aufgerufen und **kein** Rechner neu gestartet. `tests/reboot_resistance_test.py`:

| Prüfung | Ergebnis |
|---|---|
| Dienst-Token erlaubt nur `SeChangeNotifyPrivilege` – kein `SeShutdownPrivilege`/`SeRemoteShutdownPrivilege` | bestanden |
| Shutdown-Privilegien erfasst und nicht in der Positivliste | bestanden |
| Kindprozess-Sperre aktiv (`shutdown.exe` wäre ein Kindprozess) | bestanden |
| Keine Herunterfahren-/Abmelde-Funktion im Programmcode aufgerufen (Quelltext-Scan, Kommentare ausgenommen) | bestanden |
| `shutdown.exe` wird nirgends gestartet | bestanden |
| Entwicklungs-Sandbox: Neustart baulich ausgeschlossen | bestanden |

Diese Schutzrechte sind in **2.0.1 und 2.0.2 identisch** (gleiche Werte in `sandbox.py`), der Nachweis gilt für
beide. Zusätzlich im Dienst-Selbsttest / `--sandbox-diagnose` verankert (zwei neue innere Prüfungen) und im
Windows-Testplan als **W-REBOOT** (am echten Dienst-Token, inkl. Test-PDF mit Launch-Aktion «shutdown /r», die
nicht ausgeführt wird). Warum ein Neustart baulich unmöglich ist: er bräuchte ein Shutdown-Privileg (entfernt)
ODER den Start von `shutdown.exe` (Kindprozess gesperrt); PDF-Aktionen werden ohnehin nie ausgeführt.

## 4. Nicht durchführbare Tests (Begründung)
| Test | Grund |
|---|---|
| Alle Abschnitte von `SECURITY_TESTPLAN_WINDOWS.md` | keine Windows-11-Umgebung in dieser Überarbeitung (Regel 3/4: nicht auf dem Alltagsrechner) |
| Tests mit der gehärteten Engine | Engine-Bau (MuPDF/HarfBuzz) hier nicht durchgeführt; Windows-Wheel aus dem ZIP wird nicht ausgeführt |
| Installer/Update/Deinstallation | nur unter Windows |
| Virenschutz-Verträglichkeit | nur unter Windows |
