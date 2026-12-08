# PDF Editor 2.0.0 – Sicherheitsüberarbeitung (technischer Bericht)

Stand: 01.12.2026 · Grundlage: Version 1.9.4 · Bearbeitet in einer Linux-Umgebung (Python 3.13.18, PySide6 6.11.3 «offscreen»). **Eine Windows-11-Umgebung stand nicht zur Verfügung** – alles, was nur unter Windows nachweisbar ist, ist unten ausdrücklich als **UNGETESTET** gekennzeichnet.

---

## 0. Ergebnis der Sicherheitsabnahme (Master-Prompt §16)

| # | Bedingung | Stand | Nachweis |
|--:|---|---|---|
| 1 | Die GUI verarbeitet keine fremden PDF-Daten mehr mit einer nativen PDF-Engine | **erfüllt** | Importsperre (`security.install_gui_import_guard`), AST-Prüfung aller Oberflächen-Module, Laufzeitnachweis in eigenem Prozess (kompletter Ablauf, danach keine Engine-Module geladen), getrennte Programmdateien, Build-Prüfung «keine Engine in der Oberfläche» (`architecture_test.py` A/B, Linux-Testbuild) |
| 2 | Sämtliche PDF-Operationen im isolierten Dienst | **erfüllt** | 65 Dienst-Operationen (`protocol.py`); Liste der migrierten Aufrufstellen: `docs/AUFRUFSTELLEN_2.0.0.md` (183 Funktionen, 634 Fundstellen) |
| 3 | Windows-Sandbox funktioniert nachweislich | **NICHT nachgewiesen – UNGETESTET** | Implementiert (`sandbox.py`), unter Windows nicht ausgeführt |
| 4 | Sandbox-Aufbau schlägt fail-closed fehl | **Logik erfüllt; Windows UNGETESTET** | Gefälschter Dienst (behauptet Sandbox / meldet Fehler) wird abgelehnt, kein Rückfall (`review_test.py` B6); Build bricht ab, wenn der Selbsttest die Sandbox nicht bestätigt |
| 5 | IPC-Schnittstelle abgesichert | **erfüllt** | `architecture_test.py` C–G (Fuzzing, Schemas, Replay, 7 Arten kompromittierter Antworten, Zeitlimit) |
| 6 | Relevante native CVEs behoben oder nachvollziehbar ausgeschlossen | **erfüllt, mit Einschränkung** | Abschnitte 9/10, `cve_review.json`; Online-Abfrage bei api.osv.dev war in dieser Umgebung nicht erreichbar (Prüfung meldet «unvollständig») |
| 7 | Alle ausgelieferten nativen Komponenten inventarisiert | **für den Linux-Testbuild erfüllt; Windows-Build UNGETESTET** | 176 native Dateien, 0 ohne Zuordnung (`docs/nachweise/build-linux-testbuild-2026-12-01.log`); Release bricht bei unbekannten Dateien ab |
| 8 | SBOM vollständig | **für den Linux-Testbuild erfüllt; Windows-SBOM entsteht erst beim Windows-Build** | `docs/nachweise/sbom-linux-testbuild-2.0.0.cdx.json` |
| 9 | Schwärzung der gespeicherten Datei wird überprüft | **erfüllt** | Prüfung in einem frischen Dienst (`architecture_test.py` I, `redaction_test.py`, `review_test.py`) |
| 10 | Ressourcenlimits wirksam | **Linux erfüllt; Windows-Job UNGETESTET** | Speicher-/Zeitgrenzen, Hänger, Absturz (`hardening_test.py`, `architecture_test.py` G) |
| 11 | Offline-Betrieb nachgewiesen | **Linux erfüllt; Windows UNGETESTET** | Netzwerksperre der Oberfläche, eigener Netzwerk-Namensraum des Dienstes (Linux), Selbsttest |
| 12 | Windows-11-Regressionstests bestanden | **NICHT ausgeführt** | – |
| 13 | Fertige EXE und Installer überprüft | **Linux-Testbuild geprüft; Windows-EXE und Installer UNGETESTET** | – |

**Folge:** Gemäss §16 darf 2.0.0 **nicht als uneingeschränkt sicherer Release freigegeben werden**, bis die Windows-Nachweise (Bedingungen 3, 4, 7, 8, 10–13 unter Windows) erbracht sind. Der Quellcode, der Build und die Prüfungen sind dafür vollständig vorbereitet; der Release-Modus (`PDFEDITOR_RELEASE=1`) bricht ab, solange die Sandbox im fertigen Programm nicht bestätigt ist, die CVE-Prüfung unvollständig ist oder unbekannte Dateien enthalten sind.

---

## 1. Ursprüngliche Sicherheitsprobleme (1.9.4)

| # | Problem | Bewertung |
|--:|---|---|
| P1 | **PDF-Engine im Hauptprozess:** Darstellung, Textanalyse, Bearbeitung, Schwärzung und Speichern der (vom Prüfprozess neu geschriebenen) PDF liefen mit MuPDF in der Oberfläche. Ein Speicherfehler der Engine hätte das ganze Programm mit den Rechten des Benutzers übernommen. Der Prüfprozess fing nur Fehler ab, die schon beim ersten Öffnen auftraten. | hoch |
| P2 | **Prüfprozess ohne Sandbox:** gleiche Benutzerrechte, Dateizugriff auf das ganze Profil, Netzwerk nur programmintern gesperrt. | hoch |
| P3 | **CVE-2026-112036** (MuPDF 1.28.0–1.28.6, Double Free in der Signatur-Sperre) offen, nur durch Sperre der Signier-Funktionen eingedämmt. | mittel |
| P4 | **CVE-2026-111497** (Brotli 1.0.3–1.2.0, Schreiben ausserhalb des Puffers im Decoder, Codeausführung möglich): MuPDF 1.28.2 enthielt Brotli **1.2.0** (Submodul-Commit 2523f331, `version.h` 1.2.0, Korrektur b418fa81 **nicht** Vorfahr) und dekodiert `BrotliDecode` in PDF-Datenströmen. In 1.9.4 **nicht erkannt**, weil Fremdbibliotheken in MuPDF nicht geprüft wurden – und im Hauptprozess erreichbar. | hoch |
| P5 | **FreeType 2.14.3** in MuPDF: CVE-2026-95512 (DoS im CID-Lader), CVE-2026-50811 (Lesen ausserhalb des Puffers, ttgxvar.c) – über eingebettete Schriften erreichbar. | mittel |
| P6 | **PDF-JavaScript (MuJS) eingebaut**, nur zur Laufzeit abgeschaltet. | mittel (Angriffsfläche) |
| P7 | **Qt dekodierte fremde Bilder** in der Oberfläche (JPEG/GIF/TIFF/SVG-Plugins, Qt SVG für das Theme); «Bilder als Seiten einfügen» übergab Bilddateien der Engine im Hauptprozess. | mittel |
| P8 | **CVE-Prüfung unvollständig:** nur MuPDF/Qt als Ganzes und PyPI; Fremdbibliotheken (FreeType, HarfBuzz, OpenJPEG, jbig2dec, Brotli, lcms2 …), Qt-Fremdbibliotheken und Python nicht erfasst; Ausnahmen ohne Owner/technische Begründung; eine fehlgeschlagene Online-Abfrage ergab im normalen Build Exit-Code 0. | mittel |
| P9 | **SBOM ohne native Bestandteile**; unbekannte DLLs blockierten nicht. | mittel |
| P10 | **Grenzprüfung mit quadratischem Aufwand** (Zählung über `page.annots()`): PDFs mit sehr vielen Anmerkungen liefen bis in das Zeitlimit (beim Umbau gefunden). | niedrig (DoS) |

Beim Umbau zusätzlich gefunden und behoben (betrifft neue Versionen, nicht 1.9.4): **PDFED-001** – MuPDF 1.28.5–1.28.7 verschiebt beim Schwärzen den Text nach entfernten Zeichen (Regression aus Commit 5962a9346); die eigene Schwärzungsprüfung hat das erkannt. Ausserdem: doppelte Zählung derselben Fundstelle in der Rohdatensuche (Gross-/Kleinschreibungsvarianten), Qt im gebauten Dienst (PyInstaller-Laufzeithook), Symlinks im Linux-Bundle.

---

## 2. Vorgenommene Änderungen

1. **Architektur:** Oberfläche und PDF-Verarbeitung vollständig getrennt (Abschnitt 5). Die Oberfläche kennt nur die Seitengeometrie (`geom.py`), Texte, Rechtecke, Bildpunkte und PDF-Bytes als Wiederherstellungspunkt; sie kann die Engine nicht laden (Importsperre, im fertigen Programm gar nicht enthalten).
2. **PDF-Dienst** (`service.py`, `engine.py`, `pdf_service.py`): 65 Operationen (inkl. Begrüssung und Beenden), jede transaktional (Fehler → Stand unverändert), ändernde Operationen liefern den neuen Dokumentstand; Rückgängig/Wiederholen in der Oberfläche über diese Stände; nach einem Absturz startet ein neuer Dienst und lädt den letzten bestätigten Stand.
3. **Eigene Programmdateien:** `PDF-Editor.exe` (Qt, keine Engine) und `PDF-Editor-Dienst\PDF-Editor-Dienst.exe` (Engine, kein Qt). Grund: PyInstaller lädt Qt über einen Laufzeithook in **jedem** Prozess einer EXE mit PySide6 – das hat die eigene Prüfung «Kein Qt im PDF-Dienst» im ersten Linux-Testbuild aufgedeckt.
4. **Windows-Sandbox** (`sandbox.py`, Abschnitt 6) mit Prüfungen von innen und aussen, fail-closed. **Linux-Entwicklungs-Sandbox** für Tests.
5. **Gesicherte Schnittstelle** (`ipc.py`, `protocol.py`, `client.py`, Abschnitt 7).
6. **Gehärtete PDF-Engine**, reproduzierbar gebaut (`tools/build_pymupdf.py`, `engine-build.lock.json`): MuPDF 1.28.7 (CVE-2026-112036, Brotli 1.2.1), FreeType 2.15.0, ohne JavaScript/Barcodes/Texterkennung, Korrektur PDFED-001, alle Quellen per Commit bzw. SHA-256 geprüft, Korrektur-Commits als Vorfahren geprüft, Prüfung des Wheels.
7. **Bilder** werden am Inhalt erkannt (`formats.py`) und nur im Dienst dekodiert; Qt SVG und alle Qt-Bildformat-Plugins entfernt; Häkchen-Grafik als PNG.
8. **Speichern:** atomar, die gespeicherte Datei wird zurückgelesen und in einem **frischen** Dienst unabhängig geprüft (inkl. vollständiger Schwärzungsprüfung).
9. **Rohdatensuche blockweise** (4 MB, Überlappung = längstes Muster − 1), Treffer über Blockgrenzen genau einmal.
10. **Grenzen linear** gezählt (Anmerkungen 2'000/Seite, 50'000 gesamt, Formularfelder 10'000).
11. **CVE-Prüfung neu** (`cve_check.py`, Abschnitt 4.6 der Dokumentation): alle nativen Bestandteile aus dem Lock, Qt-Fremdbibliotheken, Python; Backports über nachgewiesene Commits; Prüfvermerke je Bestandteil; strenge Ausnahmeregeln; OSV per Commit; Exit-Codes; unvollständig ≠ Erfolg.
12. **Build** (`build.py`, `build.bat`): Engine-Prüfung gegen den Lock, zwei Programme, Trennungsprüfung, Plugin-Positivliste nur `qwindows`, AppContainer-Rechte, Selbsttest mit Sandbox, Zuordnung jeder nativen Datei, SBOM mit nativen Bestandteilen, Dateiliste.
13. **Installer** (`installer/setup.iss`): Lese-/Ausführrecht für «ALLE ANWENDUNGSPAKETE» (S-1-15-2-1) auf den Programmordner, Entfernen des AppContainer-Profils bei der Deinstallation, Prüfliste `DATEIEN-SHA256.txt`, sauberes Update auch des Dienst-Ordners.
14. **Oberfläche:** Meldungen aus dem Dienst nur als reiner Text (`Qt.PlainText`), keine Auswertung von Pfaden/Befehlen aus Antworten.
15. **Tests:** alle bestehenden Tests auf die neue Architektur umgestellt, neu `architecture_test.py`, gefälschter/kompromittierter Dienst (`tests/fake_service.py`).

Keine bestehende Funktion wurde entfernt.

---

## 3. Geänderte Dateien

| Status | Dateien |
|---|---|
| **neu** | `pdf_service.py`, `service.py`, `engine.py`, `sandbox.py`, `client.py`, `ipc.py`, `protocol.py`, `geom.py`, `fonts.py`, `formats.py`, `textblocks.py`, `tools/build_pymupdf.py`, `patches/PDFED-001-redaction-text-position.patch`, `requirements-engine-build.txt`, `tests/architecture_test.py`, `tests/testsupport.py`, `tests/fake_service.py`, `docs/AENDERUNGEN_2.0.0.md`, `docs/AUFRUFSTELLEN_2.0.0.md`, `docs/nachweise/*` |
| **geändert** | `pdf_editor.py` (komplett auf Dienst umgestellt), `security.py` (nur noch Oberflächenseite), `dialogs.py`, `boxes.py`, `textengine.py`, `theme.py`, `build.py`, `build.bat`, `cve_check.py`, `cve_review.json`, `requirements.txt` (PyMuPDF entfernt), `installer/setup.iss`, `README.md`, `DOKUMENTATION.md`, alle Dateien in `tests/` |
| **unverändert** | `formula.py`, `requirements-build.txt`, `requirements-pip.txt`, `icon.ico`, `docs/AENDERUNGEN_1.9.3.md`, `docs/AENDERUNGEN_1.9.4.md`, `docs/screenshots/` |
| **Erzeugnis des Builds** (nicht im Quellcode-Paket) | `engine-dist/*.whl`, `engine-build.lock.json` (der Linux-Lock dieses Berichts liegt als `docs/nachweise/engine-build.lock.linux.json` bei), `build/`, `dist/`, `output/` |

---

## 4. Migrierte PDF-Engine-Aufrufstellen

Vollständige Liste: **`docs/AUFRUFSTELLEN_2.0.0.md`** – 183 Funktionen mit 634 Engine-Fundstellen in 1.9.4, je mit neuem Ort (Dienst-Operationen bzw. Modul im Dienst). Zusammengefasst:

| Bereich 1.9.4 | Neu |
|---|---|
| Öffnen/Prüfprozess (`security.probe_*`, `open_pdf_bytes`, Grenzen, JavaScript, Anhänge) | `open`, `load_state` (Dienst; `engine.check_limits`, `disable_javascript`, `check_embedded` …) |
| Darstellung, Vorschaubilder, Bilder-Export, Drucken | `render`, `export_png` |
| Textauswahl, Suche, Zeichen, Wörter, Textblöcke | `page_info`, `chars`, `search`, `text_redaction_rects` (`textblocks.py`) |
| Anmerkungen, Formulare, Zeichnungen, Stempel, Unterschriften, Bilder | `add_markup`, `add_note`, `add_ink`, `add_line`, `add_shape`, `add_widget`, `fill_widget`, `edit_annot`, `stamp_add`, `image_create`, `image_resize`, `annot_move`, `annot_set_rect`, `erase` … |
| Textfelder, Formeln, Textblock-Bearbeitung | `box_create`, `box_replace`, `box_move`, `box_info`, `restack`, `edit_block`, `formula_render`, Schriften `font_*` |
| Seiten (einfügen, löschen, verschieben, drehen, duplizieren, zusammenführen, teilen) | `insert_blank`, `insert_pdf`, `insert_images`, `select_pages`, `rotate_pages`, `duplicate_pages`, `export` (Seiten als neue PDF) |
| Lesezeichen, Wasserzeichen, Seitenzahlen; Metadaten entfernen/bereinigen | `toc`, `set_toc`, `watermark`, `page_numbers`; `sanitize`, `purge_terms` |
| Schwärzen (Markieren, Anwenden, Prüfen, Reste, Bereinigen) | `add_marks`, `add_marks_multi`, `remove_mark_at`, `clear_marks`, `apply_redactions`, `audit`, `purge_terms`, `sanitize` |
| Speichern, Passwortschutz, Optimierung | `export` (Verschlüsselung, garbage/deflate/clean), `verify_saved` (frischer Dienst) |
| Bilder dekodieren (Qt-Leser bzw. Engine im Hauptprozess) | `image_import`, `image_preview`, `image_from_raw` (Dienst) |

---

## 5. Architektur

```
 Benutzer
    │
    ▼
┌─────────────────────────────────────────────┐        ┌──────────────────────────────────────────────────────┐
│ PDF-Editor.exe  (Oberfläche, Benutzerrechte)│        │ PDF-Editor-Dienst.exe  (PDF-Dienst)                   │
│  Qt 6.11.3 Core/Gui/Widgets, kein Qt-Plugin │        │  PyMuPDF 1.28.2 + MuPDF 1.28.7 (gehärtet), fontTools │
│  ausser qwindows; KEINE PDF-Engine          │        │  KEIN Qt                                             │
│  security.py: Importsperre, Netzwerksperre, │ anonyme│  service.py: 65 Operationen, transaktional           │
│    Dateigrenzen, atomares Speichern         │ Pipes  │  engine.py: Grenzen, JS aus, Schwärzen + Prüfen,      │
│  client.py: Start, Prüfung von aussen,      │◄──────►│    Restsuche, Bereinigen, Anhänge                    │
│    Zeitlimits, Antwortprüfung               │ ipc.py │  sandbox.py: Prüfungen von innen                     │
│  geom.py: nur Seitengeometrie               │ proto- │                                                      │
│  Datei lesen (Bytes) / schreiben (atomar)   │ col.py │ ┌──────────── Windows-Sandbox ─────────────────────┐ │
│                                             │        │ │ AppContainer ohne Fähigkeiten (Low IL)           │ │
│  Prüfung der gespeicherten Datei ──────────────────► │ │ eingeschränktes Token · Job (1 Prozess, 4 GB)    │ │
│  in einem FRISCHEN Dienst                   │        │ │ Mitigationen · nur 2 vererbte Handles            │ │
└─────────────────────────────────────────────┘        │ └──────────────────────────────────────────────────┘ │
                                                       └──────────────────────────────────────────────────────┘
 Dateisystem: nur die Oberfläche liest/schreibt Benutzerdateien. Netzwerk: Oberfläche programmintern gesperrt;
 Dienst vom Betriebssystem gesperrt (AppContainer). Der Dienst sieht nur die Bytes, die ihm die Oberfläche gibt.
```

---

## 6. Windows-Sandbox (technisch) – **unter Windows UNGETESTET**

Start durch die Oberfläche (`sandbox._WinProc`), Reihenfolge:
1. **Job-Objekt** anlegen: `ActiveProcessLimit = 1`, `ProcessMemoryLimit = 4096 MB`, `KILL_ON_JOB_CLOSE`, `DIE_ON_UNHANDLED_EXCEPTION`, UI-Einschränkungen (Zwischenablage lesen/schreiben, Desktop, Display-Einstellungen, Systemparameter, globale Atome, fremde USER-Handles, ExitWindows).
2. **AppContainer-Profil** «Timo.PDFEditor.PdfService» (`CreateAppContainerProfile`, bei Bedarf vorhandenes verwenden), `SECURITY_CAPABILITIES` **ohne Fähigkeiten**.
3. **Eingeschränktes Token:** `CreateRestrictedToken(DISABLE_MAX_PRIVILEGE)`; Start mit `CreateProcessAsUserW` (Integritätsstufe niedrig durch den AppContainer).
4. **Attribute:** `SECURITY_CAPABILITIES`, `HANDLE_LIST` (genau die zwei Pipe-Enden), `MITIGATION_POLICY`, `CHILD_PROCESS_POLICY` (keine Kindprozesse), `JOB_LIST`; `CREATE_SUSPENDED | CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT`; eigene, minimale Umgebung.
5. **Mitigationen:** DEP, SEHOP, ASLR (erzwungen, bottom-up, hohe Entropie), Heap-Abbruch, strikte Handles, Erweiterungspunkte aus, **dynamischer Code verboten**, keine Nicht-System-Schriften, **DLLs nicht von Netzwerkpfaden, nicht mit niedriger Integrität, System32 bevorzugt**, Modul-Manipulationsschutz, Spectre-Schutz (indirekte Sprünge, Store-Bypass).
6. **Prüfung von aussen** (vor `ResumeThread`): Token ist AppContainer, Integrität ≤ niedrig, keine Fähigkeiten, richtiges Profil, keine gefährlichen Privilegien, Prozess im Job, Job-Grenzen, alle Mitigationen (`GetProcessMitigationPolicy`).
7. **Prüfung von innen** (Dienst, bei der Begrüssung, vor jeder PDF-Verarbeitung): dieselben Werte und praktische Proben – Verbindung zu 192.0.2.1:443 muss scheitern, Kanarienvogel-Datei der Oberfläche im Benutzerordner nicht lesbar, Benutzerordner und Programmordner nicht schreibbar, Profil nicht auflistbar, Prozessstart verweigert, Netzwerksperre im Programm, kein Qt geladen, **geladene DLLs nur aus Programm-/Systemordnern** (DLLs aus Benutzer-/Temp-Ordnern = Fehler).
8. **Fail-closed:** jede Ausnahme oder nicht bestandene Prüfung → Dienst beendet, `SandboxError`, die Oberfläche öffnet nichts. Die Engine mit PDF-JavaScript startet im fertigen Programm nie.

Bewusst **nicht** gesetzt (Restrisiko, Abschnitt 15): `WIN32K_SYSTEM_CALL_DISABLE` (PyInstaller-Startprogramm lädt user32), `BLOCK_NON_MICROSOFT_BINARIES` (Python-/MuPDF-DLLs nicht von Microsoft signiert), strikte CFG/CET (nicht alle Module dafür übersetzt).

Diagnose auf einem Windows-PC: `PDF-Editor.exe --sandbox-diagnose` (startet den Dienst testweise auch ohne einzelne Bausteine, nur zur Eingrenzung; das Programm selbst startet immer mit allen).

**Linux (nur Entwicklung, kein Windows-Nachweis):** no_new_privs, eigener User- und Netzwerk-Namensraum, Landlock (nur Lesen in Programm-/Python-/Systemordnern, kein Schreiben, kein Programmstart, kein TCP), RLIMIT_AS 6 GB, RLIMIT_FSIZE 0, keine Core-Dumps; Prüfung von aussen (no_new_privs, Namensräume) und innen.

---

## 7. IPC-Sicherheit

- **Kanal:** zwei anonyme Pipes; nur deren Enden werden vererbt (Windows `HANDLE_LIST`, Linux `close_fds`). Kein Socket, kein benannter Kanal – andere Prozesse können sich nicht verbinden. Der Job lässt keinen weiteren Prozess zu.
- **Begrüssung:** zufällige Nonce (32 Byte) und Protokollversion müssen zurückkommen; dazu der Sandbox-Bericht und die Engine-Daten (Version, JS eingebaut, Signier-Sperre, PDFED-001-Selbsttest).
- **Rahmen:** `>4sBBIQ` (Kennung `PDFS`, Version 2, Art Anfrage/Antwort, JSON-Länge 1…16 MB, Binärlänge ≤ Grenze der Operation) + JSON + Binärteil. Abweichung → Verbindung verworfen.
- **Strenges JSON:** UTF-8 strikt, doppelte Schlüssel, `NaN`/`Infinity`, zu tiefe Verschachtelung → abgewiesen; senden ohne `NaN`.
- **Schemas:** Anfrage **und** Antwort jeder der 65 Operationen (Typen, Wertebereiche, Längen, Muster, Pflicht-/Wahlfelder, unbekannte Felder verboten, Texte ohne Steuerzeichen/Surrogate). Die Oberfläche prüft auch ihre eigenen Anfragen vor dem Senden.
- **Nummern:** streng steigend; eine wiederholte/alte Nummer beendet den Dienst (Replay). Die Antwort muss Nummer und Operation der Anfrage tragen; eine zusätzliche Antwort kann nie als Antwort auf eine spätere Anfrage gelten.
- **Zeitlimits** je Operation; Überschreitung → Dienst beendet.
- **Keine unsichere Deserialisierung:** kein pickle/marshal/eval/exec/shell (geprüft in `architecture_test.py`).
- **Kompromittierter Dienst:** Jede Abweichung → `ServiceCrashed`, Dienst beendet, nichts übernommen. Antworten enthalten nur Zahlen, Texte, Rechtecke, Bildpunkte und PDF-Bytes; die Oberfläche führt nichts daraus aus, öffnet keine Pfade/URLs daraus und zeigt Texte nur als reinen Text an. PDF-Bytes werden in der Oberfläche nie interpretiert, nur gespeichert – und vorher in einem frischen Dienst geprüft.

---

## 8. Abhängigkeiten alt → neu

| Bestandteil | 1.9.4 | 2.0.0 |
|---|---|---|
| PyMuPDF | 1.28.2 (PyPI-Wheel, im Hauptprozess) | 1.28.2, **selbst gebaut**, nur im Dienst |
| MuPDF | 1.28.2 (mit MuJS/JavaScript) | **1.28.7** (Tag-Commit 7f219ad8, ohne JavaScript/Barcodes/Tesseract, + PDFED-001) |
| FreeType (in MuPDF) | 2.14.3 | **2.15.0** (Commit 37515cf5) |
| Brotli (in MuPDF) | **1.2.0** | **1.2.1** (Commit 05d22634) |
| HarfBuzz / OpenJPEG / jbig2dec / lcms2mt / libjpeg / zlib / Gumbo / cmark-gfm / extract | 13.0.1 / 2.5.4 / 0.20 / 2.19 / IJG 10 / 1.3.2 / 0.10.1 / 0.29.0.gfm.13 / 8750ac39 | unverändert (gleiche Commits; jetzt geprüft und inventarisiert) |
| MuJS | eingebaut | **nicht eingebaut** |
| PySide6-Essentials / shiboken6 (Qt) | 6.11.3, Plugins qwindows, qjpeg, qgif, qtiff, qsvg + Qt6Svg | 6.11.3, **nur qwindows**, ohne Qt6Svg |
| fonttools | 4.68.0 | 4.68.0 (nur im Dienst) |
| Python (Build) | 3.11–3.14 | Release **3.14 ≥ 3.14.10**, baubar 3.11–3.14 |
| Build-Werkzeuge | pip 26.3, PyInstaller 6.22.3 … | unverändert; neu für die Engine: swig 4.4.1, pipcl 13, libclang 18.1.1 (mit Hash) |

---

## 9. Behobene CVEs mit Nachweisen

| CVE | Bestandteil | Nachweis |
|---|---|---|
| **CVE-2026-112036** | MuPDF 1.28.0–1.28.6 | MuPDF 1.28.7; `build_pymupdf.py` prüft: Tag 1.28.7 = Commit 7f219ad8, Backport 4d1565c1d ist Vorfahr, Backport und Upstream 3984925b ändern dieselbe Zeile identisch (`c->list = NULL;`), Korrektur im Quelltext (`pdf-xref.c`) vorhanden. Signier-Funktionen zusätzlich gesperrt. Test: `deps_test.py` (für 1.28.6 erkannt, für 1.28.7 kein Befund). |
| **CVE-2026-111497** | Brotli 1.0.3–1.2.0 (in MuPDF 1.28.2 = 1.2.0) | Brotli 1.2.1; Korrektur b418fa81 als Vorfahr des Submodul-Commits im Build geprüft (`verified_fixes` im Lock). |
| **CVE-2026-95512** | FreeType ≤ 2.14.3 | FreeType 2.15.0 (Tag VER-2-15-0 = 37515cf5 geprüft), Korrektur f3ca71c in 2.15.0. |
| **CVE-2026-50811** | FreeType 2.14.3 | in 2.15.0 enthalten (oss-security, 13.10.2026). |
| CVE-2026-38076 | jbig2dec 0.20 | Korrektur cc37d093 (Bug 709176) schon in MuPDF 1.28.2 enthalten; jetzt bei jedem Build als Vorfahr geprüft. |
| CVE-2026-41254, CVE-2026-42798 | lcms2 ≤ 2.18 | lcms2mt 2.19; `CubeSize` mit 64-Bit-Zwischenwert und Prüfung vor der Multiplikation im Quelltext bestätigt. |
| CVE-2026-27171 | zlib < 1.3.2 | zlib 1.3.2 (MuPDF und Qt). |
| CVE-2026-22693 | HarfBuzz < 12.3.0 | 13.0.1 (MuPDF), 14.6.0 (Qt). |
| CVE-2026-46675 | libpng ≤ 1.6.58 | Qt 6.11.3 enthält 1.6.59. |
| CVE-2026-103111, CVE-2026-86145 | PCRE2 < 10.49 / < 10.48 | Qt 6.11.3 enthält 10.49. |
| CVE-2023-37463 u. a. | cmark-gfm < 0.29.0.gfm.12 | 0.29.0.gfm.13; Markdown wird nie geöffnet. |
| (Angriffsfläche) | MuJS / PDF-JavaScript | nicht mehr eingebaut (`FZ_ENABLE_JS 0`, im Wheel und im fertigen Programm geprüft). |
| (Angriffsfläche) | Qt-Bildleser JPEG/GIF/TIFF/SVG, Qt SVG | aus dem Programm entfernt, Build-Prüfung. |

---

## 10. Weiterhin offene CVEs/Befunde (alle mit begründeter, befristeter Ausnahme in `cve_review.json`)

| Kennung | Bestandteil | Warum nicht behoben / nicht erreichbar | Ausnahme bis |
|---|---|---|---|
| CVE-2026-15037 | Qt 6.11.3 (Qt XML) | Modul nicht im Programm (Build-Prüfung) | 28.02.2027 |
| CVE-2026-116337 | Qt 6.11.3 (Qt Network) | Modul nicht im Programm | 28.02.2027 |
| CVE-2026-113679, CVE-2026-113680 | HarfBuzz 13.0.1 (MuPDF), 14.6.0 (Qt) | experimenteller WebAssembly-Shaper nicht übersetzt (MuPDF Makelists/vcxproj, Qt CMakeLists) | 01.03.2027 |
| AIKIDO-2026-10356 | HarfBuzz 13.0.1 | nur mit präparierter Schrift; HarfBuzz formt im Dienst nur mit eingebauten MuPDF-Schriften (Rich-Text-FreeText), das Programm nutzt kein Story/HTML. Behebung: MuPDF mit HarfBuzz ≥ 13.1.1 (ein eigener Override wurde wegen des nicht testbaren Windows-Builds bewusst nicht gemacht) | 01.03.2027 |
| AIKIDO-2026-10381 | HarfBuzz 13.0.1 | wie oben, niedrig | – (nicht blockierend) |
| CVE-2026-107080, CVE-2026-6192 | OpenJPEG 2.5.4 | nur Encoder; das Programm kodiert nie JPX | 01.03.2027 / – |
| WS-2026-0126 | OpenJPEG 2.5.3/2.5.4 (Decoder) | Code-Prüfung des gebauten Artifex-Stands: alle Schreibzugriffe auf `tp_index[]` begrenzt; nicht per Commit belegbar | 28.02.2027 |
| CVE-2026-85091, CVE-2026-76844 | zlib 1.3.2 (MuPDF, Qt) | Fehler nur in `gzwrite.c` (Korrektur df84af25 geprüft); MuPDF übersetzt gz*-Dateien nicht, Qt ruft sie nicht auf | 01.03.2027 |
| – | Gumbo 0.10.1 (Artifex) | keine CVE gefunden; erreichbar über Rich-Text-FreeText-Erscheinungsbilder → Restrisiko, Sandbox | – |
| – | Python-Laufzeit | Prüfung gegen den Stand der Build-Maschine; Release nur mit 3.14 ≥ 3.14.10 | – |

Alle Ausnahmen tragen Owner («Timo»), Prüfer, Datum, Ablauf (≤ 365 Tage, hier ≤ 3 Monate), CycloneDX-Begründung und technischen Nachweis. **Die Prüfungen wurden KI-gestützt durchgeführt und müssen vom Owner bestätigt werden.**

---

## 11. SBOM

- Das Release-SBOM entsteht beim Windows-Build: `output\PDF-Editor-2.0.0-sbom.cdx.json` (CycloneDX 1.5) – **noch nicht erzeugt (Windows-Build UNGETESTET)**.
- Beigelegt: **SBOM des Linux-Testbuilds** `docs/nachweise/sbom-linux-testbuild-2.0.0.cdx.json` (227 Einträge: 46 Bibliotheken/Pakete, 181 Dateien) und Dateiliste `docs/nachweise/dateien-linux-testbuild-2.0.0.txt`. Enthalten: Python-Pakete mit Hash und «im Programm ja/nein»; MuPDF mit Commit, Härtung, Korrekturen; **jede MuPDF-Fremdbibliothek** mit Version, Commit, Lizenz, eingebaut ja/nein, Override und geprüften Korrekturen; Qt mit Fremdbibliotheken; Python-Laufzeit; **jede Programmdatei** mit SHA-256, (Windows: Dateiversion) und Zuordnung; CVE-Befunde als «vulnerabilities».
- Native Dateien ohne Zuordnung: Linux-Testbuild **0**. Im Release bricht der Build bei unbekannten Dateien ab.

---

## 12. Bestandene Tests (Linux, 01.12.2026)

`tests/run_all.py` mit gehärteter Engine (Wheel SHA-256 311f97c2…, MuPDF 1.28.7) und Linux-Entwicklungs-Sandbox: **525 Prüfungen bestanden, 0 fehlgeschlagen, 2 optional übersprungen** (Protokoll `docs/nachweise/tests-linux-2026-12-01.log`).

| Test | Bestanden | Schwerpunkte |
|---|--:|---|
| architecture_test | 28/28 | Trennung statisch/Laufzeit/Bundle, IPC-Fuzzing (3000 Rahmen), JSON/Schemas, Replay, kompromittierter Dienst, Zeitlimit, Blockgrenzen, frischer Prüfdienst |
| security_test | 40/40 | defekte/manipulierte PDFs, Fuzzing, Grenzen, Speichern, Schwärzen, Datenschutz, Netzwerk |
| hardening_test | 65/65 | Netzwerk, Dienst-Absturz/-Hänger/-Grenzen, JavaScript/aktive Inhalte, Installer-Regeln |
| function_test | 29/29 | alle Werkzeuge |
| pages_test | 21/21 | Seiten |
| boxes_test | 38/38 | Textfelder, Formeln |
| objects_test | 55/55 | Objekte, Zwischenablage |
| redaction_test | 67/67 | Schwärzung, Prüfung wie ein Angreifer |
| review_test | 38/38 | Regressionen, Sandbox fail-closed, PDFED-001 |
| textredact_test | 42/42 | zeichengenaues Schwärzen |
| deps_test | 56/56 | Abhängigkeiten, Engine = Lock, CVE-Prüfung, grosse PDFs |
| qt_test | 46/46 (+2 übersprungen) | Qt, Bundle-Regeln, Bilder im Dienst, Oberfläche |

Zusätzlich: **Linux-Testbuild** mit `build.py --no-installer --cve-offline`: Engine-Prüfung, Trennungsprüfung, Selbsttest des **gebauten** Programms (Dienst in der Linux-Sandbox gestartet, 10 innere + 3 äussere Prüfungen bestanden, MuPDF 1.28.7, kein JS, Signier-Sperre, PDFED-001), 0 unbekannte Dateien. **Reproduzierbarkeit:** Die Engine wurde zweimal aus denselben Quellen gebaut; alle Dateien im Wheel sind inhaltlich identisch (inkl. `libmupdf.so`), nur der ZIP-Container unterscheidet sich (SHA-256 des Wheels daher verschieden; massgeblich ist der Lock).

## 13. Fehlgeschlagene Tests

Im abschliessenden Lauf: **keine**. Während der Arbeit fehlgeschlagen und an der Ursache behoben:

| Befund | Ursache | Behebung |
|---|---|---|
| Schwärzungsprüfung «nicht bestätigt» mit MuPDF 1.28.7 | Regression in MuPDF (Textposition nach entfernten Zeichen) | Korrektur PDFED-001 im Engine-Build, Selbsttest im Wheel, im Dienst und im fertigen Programm |
| Zeitüberschreitung bei 20'005 Anmerkungen | quadratische `annots()`-Zählung | lineare Zählung über `annot_xrefs()`, neue Grenzen |
| Restsuche zählte Treffer doppelt | Gross-/Kleinschreibungsmuster überlappten | Muster bereinigt, Test über alle Blockgrenzen |
| Selbsttest des gebauten Programms: «Kein Qt im PDF-Dienst» verletzt | PyInstaller-Laufzeithook lädt Qt in jedem Prozess der EXE | eigene Dienst-EXE ohne Qt |
| Build: Engine-Bibliothek «mehrfach» | Symlinks im Linux-Bundle | Symlinks auf Ziele im Dienst-Ordner zugelassen, nach aussen verboten |
| Build: `_ssl` importierbar | im Linux-Python fest eingebaut | getrennt ausgewiesen; unter Windows (python.org) Abbruch, falls vorhanden |

## 14. Nicht ausgeführte Tests – **UNGETESTET**

- **Alles unter Windows 11**: eingeschränktes Token, Low Integrity, AppContainer, Dateisystemrechte (ACL «ALLE ANWENDUNGSPAKETE»), Prozessmitigationen, Job-Grenzen, Netzwerksperre des AppContainers, IPC unter Windows, DLL-Ladebeschränkungen, Sandbox-Ausbruchsversuche, fertige EXE, Installer (beide Installationsarten), Update von 1.9.4, Deinstallation inkl. Profil-Entfernung, Windows-Build der Engine mit Visual Studio, Signatur, Selbsttest `--selftest-security` unter Windows, `--sandbox-diagnose`.
- `qt_test.py` optional: echte Windows-Qt-DLLs (`PDFEDITOR_QT_WHEEL_DIR`), Gegenprobe Qt 6.12.0.
- Online-Abfrage bei **api.osv.dev** (in dieser Umgebung nicht erreichbar → CVE-Prüfung «unvollständig»).
- Lange Fuzzing-Kampagnen mit präparierten Schriften/JPX/JBIG2 (nur kurzes Rahmen-Fuzzing und die bestehenden PDF-Fuzzing-Tests ausgeführt).

**Testplan für Windows 11** (isolierte VM mit Snapshot): `build.bat` → `dist\PDF-Editor\PDF-Editor.exe --sandbox-diagnose` (alle Prüfungen «True», Stufe `windows-appcontainer`) → `tests\run_all.py` → Setup «für alle» und «nur für mich» installieren, `icacls` des Programmordners prüfen → mit Process Explorer/Process Monitor prüfen: Dienst-Prozess AppContainer/Low, Job, keine Netzwerkversuche nach aussen, keine Dateizugriffe ausser Programmordner → Update von 1.9.4 → Deinstallation (Profil `%LOCALAPPDATA%\Packages\timo.pdfeditor.pdfservice` entfernt) → Release-Build mit `PDFEDITOR_RELEASE=1` und Zertifikat.

## 15. Verbleibende Risiken

1. **Windows-Sandbox unbewiesen** (siehe 14) – höchstes Restrisiko; der Code ist fail-closed, d. h. schlimmstenfalls öffnet das Programm keine PDFs.
2. `WIN32K_SYSTEM_CALL_DISABLE` nicht gesetzt → Win32k-Angriffsfläche im Dienst bleibt.
3. Virenschutz-DLLs im Dienst werden gemeldet, aber nicht blockiert.
4. Der AppContainer hat einen privaten Speicherort (vom Dienst nicht genutzt, RLIMIT/Job begrenzen nur Speicher, nicht Plattenplatz dort).
5. Die Oberfläche verarbeitet weiterhin Zwischenablage-Bilder mit Qt-Lesern (PNG/BMP/PPM/XBM/XPM) und Schriften/Dateinamen.
6. HarfBuzz 13.0.1 mit nicht erreichbaren Befunden; Gumbo ohne bekannte CVE, aber erreichbar (Rich-Text-FreeText).
7. PDFED-001 ist eine lokale Korrektur (an Artifex melden; bei MuPDF-Updates neu prüfen).
8. Die Prüfungen und Ausnahmen in `cve_review.json` sind KI-gestützt erstellt und vom Owner zu bestätigen; Pflege alle 90 Tage.
9. Python-Laufzeit wird nur gegen einen Mindeststand geprüft, nicht gegen eine Lückenliste.
10. Keine vollständige Sicherheit und keine absolute Schwärzungsgarantie.

## 16. Reproduzierbarer Release-Build

1. Saubere Windows-11-VM, Python 3.14.10 oder neuer (python.org), git, Visual Studio 2022 «Desktopentwicklung mit C++», Inno Setup 6, signtool (Windows SDK), Code-Signing-Zertifikat.
2. Quellcode entpacken (keine alten `.venv`, `engine-dist`, `engine-build.lock.json` übernehmen).
3. `set PDFEDITOR_SIGN_THUMBPRINT=…`, optional `set PDFEDITOR_SIGN_TIMESTAMP=…`, `set PDFEDITOR_RELEASE=1`.
4. `build.bat`: baut die Engine aus den festgelegten Quellen (`tools/build_pymupdf.py`, alle Commits/Hashes geprüft, Lock), installiert genau dieses Wheel, prüft es, führt die CVE-Prüfung online aus (Release: Abbruch bei jedem offenen Punkt), baut beide Programme, prüft Bundle, Trennung, Sandbox-Selbsttest, Bibliotheken, erstellt SBOM, Dateiliste, signiert und baut das Setup.
5. Ergebnis in `output\`: Setup + `.sha256`, SBOM, Dateiliste, `cve-report.json`; `engine-build.lock.json` archivieren.
6. Danach Windows-Tests aus Abschnitt 14 ausführen und dokumentieren. Erst wenn alle Bedingungen aus Abschnitt 0 erfüllt sind, ist der Release freigegeben.

---

## Anhang A – Bestandsaufnahme und Migrationsplan (Ausgangslage 1.9.4)

| Modul 1.9.4 | Engine-Nutzung | Migration |
|---|---|---|
| `pdf_editor.py` (4'672 Zeilen) | Öffnen, Darstellen, Text, Bearbeiten, Schwärzen, Speichern, Drucken, Seiten | Oberfläche ohne Engine; jede Engine-Stelle → Dienst-Operation (Anhang `AUFRUFSTELLEN`) |
| `security.py` | Prüfprozess, Öffnen, Grenzen, Schwärzen/Prüfen, Bereinigen, Restsuche, Anhänge, Signier-Sperre | Engine-Teile → `engine.py`/`service.py`; Oberflächenteile bleiben (Importsperre, Dateigrenzen, atomares Schreiben, Netzwerksperre, DPAPI) |
| `boxes.py`, `textengine.py`, `formula.py` | PDF-Objekte, Textsatz, Formeln | nur noch im Dienst geladen |
| `dialogs.py` | Vorschau von Bildern/Unterschriften mit Qt-Lesern | Bilddekodierung im Dienst, Qt nur für eigene Bildpunkte |
| `theme.py` | SVG-Häkchen (Qt SVG) | PNG |
| `build.py`, `installer/setup.iss` | Bundle mit Engine in der Oberfläche | zwei Programme, Prüfungen, ACL, SBOM |

Vorgehen (umgesetzt): (1) Schnittstelle und Schemas, (2) Sandbox, (3) Dienst mit allen Operationen, (4) Oberfläche umstellen, (5) unabhängige Prüfung/Restsuche, (6) gehärtete Engine, (7) CVE/SBOM/Build/Installer, (8) Tests, (9) Bericht. Fallback auf die alte Verarbeitung gibt es nicht.
