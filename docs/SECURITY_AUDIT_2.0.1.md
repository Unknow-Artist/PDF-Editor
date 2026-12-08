# Sicherheitsprüfung PDF Editor 2.0.1

Stand: 07.12.2026, Windows-Build ergänzt am 08.12.2026 (Abschnitt 9) · Grundlage: Repository 2.0.0 · Bearbeitung: KI-gestützt (Claude) · **Der Inhaber muss die Ergebnisse unter Windows 11 bestätigen.**

Statusbegriffe: **BEHOBEN UND GETESTET** · **BEHOBEN, ABER NICHT UNTER WINDOWS GETESTET** · **TEILWEISE MITIGIERT** · **WEITERHIN OFFEN** · **NICHT VERIFIZIERBAR**
«Getestet» heisst in diesem Bericht immer: **unter Linux** (Python-Code identisch, gehärtete Engine neu gebaut, Linux-Testbuild des fertigen Programms). Am 07.12.2026 wurde unter Windows 11 nichts ausgeführt. **Nachtrag 08.12.2026:** Build und Sicherheits-Selbsttest unter Windows 11 Pro 26H2 in einer VM – Ergebnisse und Korrekturen W1–W12 in Abschnitt 9 und `docs/AENDERUNGEN_2.0.1_WINDOWS.md`.

---

## 1. Zusammenfassung

Die Bestandsaufnahme von 2.0.0 ergab **22 Befunde** (7 hoch, 8 mittel, 7 niedrig; kein kritischer). Die vom Auftrag genannten Punkte wurden am Code bestätigt und darüber hinaus weitere Lücken gefunden, u. a.:

- **Anhänge** wurden vollständig entpackt, bevor die Grösse geprüft wurde (Dekompressionsbombe), Anhänge **in** eingebetteten PDFs und zugeordnete Dateien (`/AF`) wurden **still** nicht durchsucht.
- Das begrenzte Entpacken (`_bounded_stream`) wertete das Ende des Datenstroms nicht aus und **ignorierte Prädiktoren** – Daten mit PNG-Prädiktor galten als «durchsucht», obwohl der Begriff so nie gefunden werden konnte.
- Die Endprüfung erkannte ein **Originalbild auf einer anderen Seite** (geteiltes Bildobjekt) nicht; der Bericht behauptete dennoch «Originalbilder … nicht mehr in der Datei» (mit Probe bestätigt).
- Der Windows-Dienststart (`CreateProcessAsUserW`) braucht je nach Konto Privilegien, die Standardbenutzer nicht haben; im Programm gab es **abgeschwächte Startvarianten**; die **DLL-Prüfung akzeptierte unbekannte Pfade**.
- HarfBuzz 13.0.1 mit zwei bekannten Fehlern (Ausnahme nur per Quelltextlektüre begründet).
- Zwischenablage-Bilder wurden **in der Oberfläche** mit Qt dekodiert.

Alle Befunde sind im Code korrigiert (Abschnitt 2/3). **645 automatische Prüfungen bestehen** (15 Testdateien, 2 übersprungen: nur unter Windows sinnvoll); der Linux-Testbuild des fertigen Programms besteht den Sicherheits-Selbsttest inklusive DLL-Positivliste, und **vier Negativtests** am fertigen Programm (veränderte bzw. unbekannte Bibliotheken, fehlende Liste) werden wie verlangt abgewiesen (Gegenprobe mit unverändertem Programm: bestanden). Die gehärtete Engine wurde mit **HarfBuzz 13.1.1** neu gebaut (Korrekturen per `git merge-base` nachgewiesen) und ohne die Leser für HTML/EPUB/FB2/MOBI/TXT/Markdown/Office.

**Nicht erfüllt / offen:** restliche Windows-11-Validierung (Start als ausdrücklicher Standardbenutzer und als Administrator, Virenschutz, Zwischenablage über Win32, DPAPI, Installer/Update/Deinstallation – Build, Engine-Bau, AppContainer-Start, Aussen-/Innenprüfung und DLL-Positivliste sind seit 08.12.2026 im Selbsttest bestanden), neu gemeldete OSV-2026-962 (HarfBuzz), vollständige Online-CVE-Prüfung (OSV hier nicht erreichbar – vom Werkzeug korrekt als **UNVOLLSTÄNDIG** gemeldet). **Release-Empfehlung: noch nicht freigeben** (Abschnitt 11).

---

## 2. Gefundene Schwachstellen (Phase 1) und Status

| # | Schwachstelle | Datei / Funktion (Zeilen 2.0.0) | Ursache | Angriffsszenario | Auswirkung | Schwere | Korrektur | Regressionstest | Status |
|---|---|---|---|---|---|---|---|---|---|
| F01 | Anhänge vor der Grössenprüfung vollständig entpackt | `engine.py` `_attachment_items` 1615–1630, `attachments_text` 1632–1650 (`embfile_get`, `get_file`) | Grenze erst nach dem Entpacken durch MuPDF | 1 MB grosser Anhang, der zu GB entpackt | Speicherspitze bis zur Job-Grenze, Dienst-Abbruch (DoS, eingedämmt); Prüfung bricht ab | Hoch | Eigenes Entpacken aus den Rohdaten mit laufender Zählung (`pdfstreams`), Abbruch vor Überschreitung, `unchecked` mit Name + Grund | `streams_test`: 1-GB-Bombe, +83 MB statt ~1 GB (eigener Prozess); **im Dienst VmHWM 173 MB** | BEHOBEN UND GETESTET |
| F02 | Anhänge in eingebetteten PDFs / zugeordnete Dateien / zweite `/EF`-Variante nicht durchsucht und nicht gemeldet | `engine.py` 1669–1671 | keine Rekursion, nur Namensbaum + Anmerkungen, nur die von der Engine gezeigte Variante | Geheimer Text im Anhang eines eingebetteten PDFs, in `/AF` oder in `/UF` | Schwärzungsprüfung meldet «geprüft», obwohl nicht durchsucht | Hoch | `_attachment_streams`: Namensbaum (alle `/EF`-Varianten), Anmerkungen, jede weitere Dateispezifikation und jeder `/EmbeddedFile`-Strom; rekursiv (Tiefe 3, 20 PDFs, 2'000 Anhänge, gemeinsames Budget); darüber `unchecked` | `streams_test`: verschachtelt, Tiefe, `/AF`, F+UF | BEHOBEN UND GETESTET |
| F03 | Grenze der Anhänge vertraut `/Params /Size` | `engine.py` `check_embedded` 157–183 | Angabe frei wählbar | Angabe 1 Byte, real gross | Grenze wirkungslos | Mittel | Zählung aller Fundorte, Maximum aus angegebener und **Roh**grösse | `streams_test` «falsche Grössenangabe» | BEHOBEN UND GETESTET |
| F04 | Begrenztes Entpacken fehlerhaft | `engine.py` `_bounded_stream` 953–973 | Flate ohne `eof`/`unused_data`/`unconsumed_tail`; Prädiktoren ignoriert; Ketten/LZW/AHx/A85/RL nicht unterstützt; verschlüsselt über `xref_stream` (unbegrenzt) | (a) Strom mit PNG-Prädiktor; (b) Restdaten nach Flate-Ende; (c) verschlüsselte Bombe | falsch-negative Schwärzungsprüfung; DoS | Hoch | `pdfstreams.py`: Flate mit Ende-/Restdaten-/Abschnitts-Erkennung, LZW (EarlyChange), ASCIIHex, ASCII85, RunLength, Prädiktoren 2/10–15, Ketten ≤ 8; Rest → `Unsupported` → `unchecked`. Probe: `xref_stream_raw` liefert bei verschlüsselten Dateien bereits entschlüsselte Rohdaten | `streams_test`: 23 Decoder-Fälle, Prädiktor-Strom gefunden, abgeschnitten gemeldet, Bombe < 1 s abgebrochen, verschlüsselt | BEHOBEN UND GETESTET |
| F05 | Weitere unbegrenzte Entpackstellen | `engine.py` 445, 495, 1262, 1342; `boxes.py` 433–552 | `doc.xref_stream()` | Bombe im Inhaltsstrom | DoS im Dienst | Mittel | `engine.stream_bytes` (64 MB je Strom) für Alternativtexte, Bereinigung, Begriffe entfernen; `_purge_other_objects` lässt nicht Entpackbares unverändert (wird als ungeprüft gemeldet) | indirekt (`redaction_test`, `textredact_test`) | TEILWEISE MITIGIERT – `boxes.py` (Verschieben/Anordnen eigener Textfelder) liest Inhaltsströme weiterhin über die Engine; Dienst bleibt durch Job-Speichergrenze geschützt |
| F06 | Originalbild bleibt in der Datei, Bericht behauptet das Gegenteil | `service.py` `op_verify_saved` 276–280; `pdf_editor.py` 2275 | Prüfsummenvergleich nur in der Fläche der Seite | geteiltes Bild auf 2. Seite, nicht gezeichnete Ressource | ungeschwärzte Pixel in der Datei | Hoch | `original_images_left`: **alle** Bildobjekte der Datei; Treffer als Fund «Originalbild aus geschwärzter Fläche» (Speichern nur nach ausdrücklicher Bestätigung), zu grosse/nicht dekodierbare Bilder `unchecked` | `streams_test` (geteilt, versteckte Ressource, Gegenprobe), `objects_test` (Speichern blockiert) | BEHOBEN UND GETESTET |
| F07 | Flächenprüfung nimmt Textfelder zu weit aus | `engine.py` `region_words` 746–782 | Ausnahme per Wortvergleich; Formel-Felder: **alle** Wörter | Formel-/manipuliertes Feld über Resttext | Resttext unentdeckt | Mittel | Prüfung an einer Seitenkopie **ohne** Aufrufe der Textfeld-Objekte (Herkunft statt Wortlaut) | `streams_test` (Formel über Resttext, eigenes Feld) + alle Schwärzungstests | BEHOBEN UND GETESTET |
| F08 | Grüne Bestätigungen trotz übersprungener Prüfungen | `pdf_editor.py` `_after_redacted_save` 2260–2301 | ✓-Zeilen unabhängig von `unchecked` | Teilprüfung fehlgeschlagen | falsches Sicherheitsgefühl | Mittel | `secstate.redaction_report_lines`: ✓ nur für vollständig geprüfte Teile; Gesamturteil «verifiziert» / «nicht verifizierbar» / «mit Resten» | `streams_test`, `review_test` (Text + Zustandsanzeige) | BEHOBEN UND GETESTET |
| F09 | Schriftprogramme/Bilddaten still nicht durchsucht | `engine.py` `pdf_residues` 1040 | Docstring ≠ Code | – | Bericht suggeriert Vollständigkeit | Niedrig | ausdrücklicher Hinweis im Bericht; Literal-Zeichenketten mit Oktal-Escapes werden jetzt dekodiert (zusätzlich gefunden: «M\374ller» wurde nicht gefunden) | `streams_test` (Umlaut) | TEILWEISE MITIGIERT – Inhalte **in** Bildern (OCR) und Schriftprogrammen bleiben ungeprüft (dokumentiert) |
| F10 | Dienststart per `CreateProcessAsUserW` | `sandbox.py` `_WinProc` 457–473 | verlangt i. d. R. `SE_INCREASE_QUOTA_NAME` | – (Verfügbarkeit) | Dienst startet bei Standardbenutzern ggf. nicht | Hoch | `CreateProcessW` + `SECURITY_CAPABILITIES` (angehalten, `lpApplicationName` explizit, beschreibbarer Befehlszeilenpuffer), danach `strip_privileges` (`SE_PRIVILEGE_REMOVED`), jeder Fehler → Abbruch | `dll_test` (statisch) | BEHOBEN, ABER NICHT UNTER WINDOWS GETESTET |
| F11 | Abgeschwächte Startvarianten im Produktivcode | `pdf_editor.py` 75–80, `client.py` `start_options`, `mitigation_words(skip)`, `restricted_token=False` | Diagnose startete ohne Token-Einschränkung/Mitigationen | Fehlbedienung/manipulierter Aufruf | schwächerer Dienst | Hoch | alle Parameter und Varianten entfernt; Diagnose nur «voll» | `dll_test` (Signaturen, Quelltext) | BEHOBEN UND GETESTET |
| F12 | Unvollständige Aussenprüfung | `sandbox.py` 201–214, 353 | Negativliste «gefährlicher» Privilegien | – | Abweichungen unbemerkt | Mittel | Positivliste (nur SeChangeNotify), DEP zusätzlich geprüft | `dll_test` (statisch) | BEHOBEN, ABER NICHT UNTER WINDOWS GETESTET |
| F13 | DLL-Prüfung akzeptiert unbekannte Pfade | `sandbox.py` `_module_check_windows` 772–794 | kein Abgleich, kein Hash, keine Prüfung der Oberfläche, `PATH` in der Suche | untergeschobene DLL (Programmordner, `PATH`, Downloads) | Codeausführung | Hoch | `dllguard.py` (Positivliste mit SHA-256 je Anwendung, Systemdateien nur aus System32/WinSxS mit vertrauenswürdigem Besitzer, Endpfad über Handle, Admin-Ausnahmen nur exakt), `SetDefaultDllDirectories` als erster Schritt, Prüfung beim Start der Oberfläche, im Dienst nach dem Laden der Engine und **vor jeder Anfrage** | `dll_test` (19 Fälle), Linux-Testbuild: 4 Negativtests + Gegenprobe | BEHOBEN, ABER NICHT UNTER WINDOWS GETESTET (Linux-Gegenstück getestet) |
| F14 | HarfBuzz 13.0.1 (AIKIDO-2026-10356/-10381) | `cve_review.json`, `tools/build_pymupdf.py` | keine Messung, kein Update | präparierte Schrift → `hb_shape` | Speicherfehler im Dienst | Mittel | Update 13.1.1 + Patch HB-ARTIFEX-001; Pflicht-Korrekturen per merge-base; Erreichbarkeit mit gdb gemessen; Dokumentarten HTML/EPUB/… nicht mehr übersetzt; Ausnahmen entfernt | `harfbuzz_test` (17), Engine-Bau | BEHOBEN UND GETESTET (Linux-Engine); Windows-Engine NICHT gebaut |
| F15 | Zwischenablage-Bilder in der Oberfläche dekodiert | `pdf_editor.py` 3731–3732 | `QImage(md.imageData())` | präpariertes Bild in der Zwischenablage | Parserfehler im GUI-Prozess | Mittel | `clipimg.py`: nur kodierte Rohbytes (Windows: Win32 «PNG», CF_DIBV5/CF_DIB → BMP-Kopf), Dekodierung im Dienst | `objects_test` (Dekodier-Sperre), `streams_test` (DIB) | BEHOBEN, ABER NICHT UNTER WINDOWS GETESTET (Win32-Pfad) |
| F16 | IPC reserviert angekündigte Grösse sofort | `ipc.py` `read_exact` 97 | `bytearray(n)` | kompromittierter Dienst | Speicherspitze in der Oberfläche | Niedrig | Puffer wächst mit den Daten | `streams_test` (512 MB angekündigt: Spitze 820 Byte) | BEHOBEN UND GETESTET |
| F17 | Grenzen verteilt und doppelt | `security.py`, `protocol.py`, `engine.py`, `sandbox.py`, `formats.py` | Kopien | – | Widersprüche möglich | Niedrig | `limits.py` (eine Quelle, Standard + harte Grenzen, Konsistenzprüfung im Selbsttest), Bestätigung für erweiterte Grenzen | `streams_test` (Konsistenz, keine Duplikate, Rückfrage, harte Grenze) | BEHOBEN UND GETESTET |
| F18 | Zeitfenster Prüfung → Ersetzen | `security.py` `atomic_write` 221–224 | Umbenennen per Name | Austausch der Zwischendatei | geprüfte ≠ gespeicherte Datei | Niedrig | Zieldatei nach dem Ersetzen gegen den geprüften SHA-256 verglichen, Abweichung gemeldet | `streams_test` | TEILWEISE MITIGIERT (erkannt und gemeldet, nicht verhindert) |
| F19 | Fester Name der Zwischendatei der Unterschrift | `security.py` `save_signature` 471 | vorhersagbar | Verknüpfung im Datenordner | Überschreiben (Benutzerkontext) | Niedrig | `mkstemp`, fsync, begrenztes Lesen | – (DPAPI nur Windows) | BEHOBEN, ABER NICHT UNTER WINDOWS GETESTET |
| F20 | Endprüfung ohne Grenzprüfung | `service.py` 260 | `fz.open` direkt | ersetzte Datei | DoS im frischen Dienst | Niedrig | `check_limits`, fehlende Seite einer Fläche = Fehler | alle Speicher-/Schwärzungstests | BEHOBEN UND GETESTET |
| F21 | Bereinigte Exporte nicht erneut geprüft | `service.py` 269–270 | Endprüfung nur bei Schwärzung | Bereinigung unvollständig | «bereinigt» mit aktiven Inhalten | Mittel | `verify_clean` an der gespeicherten Datei (aktive Inhalte, Anhänge aller Fundorte, Vorschaubilder, Links, Metadaten, unsichtbarer Text); Rest → Rückfrage, Zustand «Bereinigung nicht bestätigt»; Bereinigung entfernt auch `/AF`-Anhänge | `streams_test` (3 Fälle) | BEHOBEN UND GETESTET (Engine); Dialog nur indirekt |
| F22 | Kein dauerhafter Sicherheitszustand | `pdf_editor.py` `_show_active_info` | nur flüchtige Statuszeile | – | Zustand geht verloren | Niedrig | `secstate.py` + ständige Anzeige in der Statusleiste, nie grün bei übersprungenen Prüfungen | `streams_test` (8 Regeln), `review_test` | BEHOBEN UND GETESTET |

**Nachgeprüft und bestätigt (2.0.0):** keine PDF-Verarbeitung im GUI-Prozess (Importsperre, getrennte Dienst-EXE), strenge IPC-Schemata, Zwischendatei + Rückleseprüfung + Prüfung im frischen Dienst, SHA-256-Fingerabdruck, DPAPI ohne Klartext-Rückfall, kein PDF-JavaScript in der Engine.

---

## 3. Behobene Schwachstellen – Überblick
Details je Korrektur: `SECURITY_FIXES_2.0.1.md`. Behoben (mit den Einschränkungen der Tabelle): F01–F04, F06–F08, F10–F17, F19–F22. Teilweise: F05, F09, F18.

## 4. Geänderte und neue Dateien
Neu: `limits.py`, `pdfstreams.py`, `dllguard.py`, `clipimg.py`, `secstate.py`, `patches/HB-ARTIFEX-001-symbol-rename.patch`, `tests/streams_test.py`, `tests/dll_test.py`, `tests/harfbuzz_test.py`, `tests/hb_reach_probe.py`.
Geändert: `engine.py`, `service.py`, `protocol.py`, `sandbox.py`, `client.py`, `pdf_editor.py`, `pdf_service.py`, `security.py`, `ipc.py`, `formats.py`, `build.py`, `tools/build_pymupdf.py`, `cve_review.json`, `DOKUMENTATION.md`, `README.md`, `.gitattributes`, Tests (`objects`, `review`, `qt`, `deps`, `hardening`, `run_all`).
Vollständige Liste mit Zeilenzahlen: `docs/nachweise/2.0.1/geaenderte-dateien.txt`.

## 5. Sicherheitsmechanismen vorher / nachher

| Mechanismus | 2.0.0 | 2.0.1 |
|---|---|---|
| Entpacken | MuPDF unbegrenzt bzw. nur Flate ohne Endeprüfung | eigene Decoderkette, laufende Zählung, `unchecked` mit Grund |
| Anhänge | Namensbaum + Anmerkungen, eine Variante, keine Rekursion | alle Fundorte und Varianten, rekursiv mit Budget |
| Endprüfung Bilder | nur in der Fläche | alle Bildobjekte der Datei |
| Flächenprüfung | Wortvergleich | Herkunft (Seitenkopie ohne Textfelder) |
| Bericht/Zustand | ✓ auch bei Lücken | ✓ nur bei vollständiger Prüfung; ständige Zustandsanzeige |
| Grenzen | verteilt, nur hart | zentral, Standard + hart, Bestätigung, Konsistenzprüfung |
| Dienststart Windows | `CreateProcessAsUserW` + gefiltertes Token | `CreateProcessW` + AppContainer, Privilegien am angehaltenen Prozess entfernt |
| Startvarianten | abgeschwächte Diagnose-Varianten | nur vollständige Variante |
| Privilegienprüfung | Negativliste | Positivliste (SeChangeNotify) |
| DLL | unbekannte Pfade akzeptiert, `PATH` durchsucht | Positivliste + SHA-256 + Besitzer + Endpfad, sichere Suchreihenfolge, Prüfung vor jeder Anfrage |
| HarfBuzz | 13.0.1, Ausnahme | 13.1.1, Korrekturen nachgewiesen, Erreichbarkeit gemessen |
| Engine-Dokumentarten | alle (HTML, EPUB, …) | nur PDF (+ nicht genutzte XPS/SVG/CBZ/Bild-Leser) |
| Zwischenablage | Qt-Dekodierung in der Oberfläche | Rohbytes, Dekodierung im Dienst |
| IPC-Lesen | Vorab-Reservierung | wächst mit Daten |
| Speichern | Prüfung vor Umbenennen | zusätzlich Hash-Vergleich danach |

## 6. Durchgeführte Tests

| Bereich | Test | Umfang |
|---|---|---|
| Architektur, IPC-Manipulation, Prozessabbruch, Hänger, falsche Antworten | `architecture_test` | 28 |
| Sicherheit allgemein, Netzwerkisolation | `security_test` | 40 |
| Funktionen, Seiten, Textfelder, Objekte | `function`, `pages`, `boxes`, `objects` | 29 + 21 + 38 + 56 |
| Härtung, aktive Inhalte (nie ausgeführt), Links | `hardening_test` | 65 |
| Schwärzung (Text, Bilder, OCR, unsichtbar, Vektor, Anmerkungen, Formulare, Links, Metadaten, Ebenen, Alternativtexte, Strukturbaum, Privatdaten, Vorschaubild, Maske, geteiltes Bild, Revisionen) | `redaction_test`, `textredact_test`, `review_test` | 67 + 42 + 39 |
| Abhängigkeiten/CVE-Logik, grosse PDFs | `deps_test` | 56 |
| Qt, Build-Selbsttest-Kriterien | `qt_test` | 46 (+2 übersprungen) |
| **Neu:** Decoder, Bomben, Anhänge, Endprüfung, Bereinigung, Grenzen, Zustände, Zwischenablage, IPC-Speicher, Speichern | `streams_test` | 70 |
| **Neu:** DLL-Positivliste, Startweg ohne Abschwächung | `dll_test` | 31 |
| **Neu:** HarfBuzz-Version/Korrekturen, gemessene Erreichbarkeit (gdb) | `harfbuzz_test` | 17 |
| Fertiges Programm (Linux-Testbuild) | `build.py --no-installer --cve-offline` + Selbsttest | bestanden |
| Negativtests am fertigen Programm | DLL verändert (Dienst, Oberfläche), unbekannt (LD_PRELOAD), Liste fehlt | 4/4 abgewiesen, Gegenprobe ok |

**Testdokumente (Phase 14):** Alle Testdaten sind selbst erzeugt und harmlos; keine fremden oder schädlichen Dateien. Abgedeckt: normale PDF, Bilder (PNG/JPEG/BMP/GIF/TIFF), OCR-Schicht, unsichtbarer/weisser Text, Vektorgrafik, Anmerkungen, Formulare, Links, Metadaten/XMP, Ebenen, Alternativtexte, Strukturbaum, private Daten, Vorschaubilder, Transparenzmaske, geteilte Bilder, Revisionen, verschlüsselte PDF, beschädigte PDF/Ströme, sehr grosse PDF (3'000 Seiten), viele Anmerkungen, eingebettete Dateien (Text, ZIP, PDF, verschachtelt, `/AF`, zwei Varianten, abgeschnitten, falsche Grösse), Dekompressionsbomben (Strom 256 MB, Anhang 1 GB), JavaScript/automatische Aktionen, eingebettete/viele/beschädigte/grosse Schriften. **Nicht unter Windows:** Standardbenutzer, AppContainer, DLL-Hijacking unter Windows, Installer/Update.

## 7. Testergebnisse
- `tests/run_all.py`: **645 bestanden, 0 fehlgeschlagen, 2 übersprungen** (Windows-spezifisch). Protokoll: `docs/nachweise/2.0.1/tests-linux.log`.
- Anhang-Bombe 1 GB: im eigenen Prozess +83 MB Spitzenspeicher; **im isolierten Dienst VmHWM 173 MB**; gemeldet als «Eingebettete Datei «bombe.txt» (entpackt grösser als 50 MB – nicht durchsucht)».
- HarfBuzz-Messung (`docs/nachweise/2.0.1/harfbuzz-erreichbarkeit.txt`): 0 Treffer für eingebettete, 60 eingebettete, beschädigte, grosse und Benutzerschriften sowie fremde Rich-Text-Anmerkungen; 3 Treffer nur bei neu erzeugten Rich-Text-Anmerkungen (eingebaute Schriften), die das Programm nicht erzeugt.
- Linux-Testbuild: Selbsttest bestanden (11 innere + 3 äussere Prüfungen, Positivliste Oberfläche 148 / Dienst 10 Bibliotheken). Negativtests: `docs/nachweise/2.0.1/dll-negativtests-linux-testbuild.txt`.
- Bisherige Tests mussten an drei Stellen angepasst werden, jeweils weil 2.0.1 **strenger** ist (kein Abbau von Schutz): `objects_test` (gleiches Originalbild an anderer Stelle wird jetzt gemeldet), `review_test` (neuer Berichtstext), `objects_test` Zwischenablage (Rohbytes statt Qt-Bild).

## 8. CVE- und Abhängigkeitsstatus (Phase 11)
- Engine-Lock (Linux): MuPDF 1.28.7 (7f219ad8), PyMuPDF 1.28.2, FreeType 2.15.0, **HarfBuzz 13.1.1** (70b812d8 + HB-ARTIFEX-001), Brotli 1.2.1, jbig2dec mit cc37d09, Wheel-SHA-256 `4e295c87…a6e4e`; Härtung: kein JS, keine Barcodes, Dokumentarten HTML/MD/EPUB/FB2/MOBI/TXT/OFFICE aus. Datei: `docs/nachweise/2.0.1/engine-build.lock.linux.json`.
- `cve_review.json` geprüft am 07.12.2026: AIKIDO-2026-10356/-10381 → durch Korrektur-Commits behoben (Ausnahmen entfernt); WASM-CVEs neu begründet (nicht übersetzt); neu aufgenommen: CVE-2026-92413 (MuPDF, einführender Commit nicht im Stand – per merge-base geprüft), CVE-2026-118968 (Qt Multimedia, nicht im Programm; zusätzlich im Build verboten), CVE-2026-105925 (Qt5Compat, nicht betroffen).
- CVE-Werkzeug offline: «UNVOLLSTÄNDIG» (korrekt). Online-Versuch: pypi.org erreichbar, **api.osv.dev nicht erreichbar → als Fehler gemeldet, nicht als bestanden** (`docs/nachweise/2.0.1/cve-check-online-versuch.txt`). Python der Testumgebung 3.13.18 → für den Release verlangt das Werkzeug Python ≥ 3.14.10.
- SBOM (Linux-Testbuild): `docs/nachweise/2.0.1/SBOM_2.0.1-linux-testbuild.cdx.json` (229 Einträge); Bericht: `cve-report-linux.json`. Die Windows-SBOM entsteht beim Windows-Build (`output\PDF-Editor-2.0.1-sbom.cdx.json`).
- DLL-Inventar: `docs/nachweise/2.0.1/dll-positivliste-oberflaeche-linux.json`, `dll-positivliste-dienst-linux.json`; unter Windows erzeugt `build.py` beide Listen im Programm.

## 9. Windows-11-Validierung (Phase 15)
**Teilweise durchgeführt (08.12.2026)** – Hyper-V-VM, Windows 11 Pro 26H2 (Build 26300.9974). Details und
Korrekturen W1–W12: `docs/AENDERUNGEN_2.0.1_WINDOWS.md`, Nachweise: `docs/nachweise/2.0.1/windows-11-26h2/`.

| # | Punkt | Ergebnis |
|---|---|---|
| 1 | Start des Dienstes mit `CreateProcessW` + AppContainer | **bestanden** im Selbsttest des Builds (Benutzer ohne erhöhte Rechte); nach Korrektur W7 (Umgebungsblock). Als ausdrücklicher **Standardbenutzer** und als Administrator: noch offen |
| 2 | Privilegien am angehaltenen Prozess entfernt, Aussenprüfung | **bestanden** (34 äussere Prüfungen, darunter nur SeChangeNotify, DEP nach W8, ACG nach der Begrüssung nach W9) |
| 3 | `SetDefaultDllDirectories` mit PyInstaller/PySide6/PyMuPDF | **bestanden** (Oberfläche und Dienst starten, Engine lädt) |
| 4 | DLL-Positivliste unter Windows | **bestanden** im Selbsttest (nach W5); Verhalten mit Virenschutz-DLLs noch offen |
| 5 | Zwischenablage über Win32 | offen (manueller Test) |
| 6 | Windows-Bau der Engine mit HarfBuzz 13.1.1 | **bestanden** (Lock `engine-build.lock.windows.json`, `other_types` alle «abgelehnt», nach W1/W2) |
| 7 | Installer, Update von 2.0.0, Deinstallation | Setup gebaut; Installation/Update/Deinstallation offen |

Noch auszuführen: `--sandbox-diagnose`, `--selftest-security`, `python tests\run_all.py` mit der
Windows-Engine (Standardkonto **und** Administratorkonto, mit üblichem Virenschutz), manuelle Tests der
VM-Testanleitung.

## 10. Verbleibende Risiken und offene Punkte
Siehe auch `docs/nachweise/2.0.1/offene-punkte.md`.

| # | Punkt | Status |
|---|---|---|
| O1 | Windows-Validierung (Abschnitt 9) | TEILWEISE ERLEDIGT (Build + Selbsttest bestanden; Konten-, Virenschutz-, manuelle und Setup-Tests offen) |
| O2 | Windows-Engine-Bau mit HarfBuzz 13.1.1 | ERLEDIGT (08.12.2026, Lock in den Nachweisen) |
| O3 | Online-CVE-Prüfung (OSV) und Python 3.14 ≥ 3.14.10 für den Release | WEITERHIN OFFEN |
| O4 | Inhalte in Bildern (OCR) und Schriftprogrammen werden nicht per Text durchsucht | TEILWEISE MITIGIERT (dokumentiert, Hinweis im Bericht) |
| O5 | `boxes.py` liest Inhaltsströme eigener Seiten über die Engine (F05) | TEILWEISE MITIGIERT (Job-Speichergrenze) |
| O6 | Nicht prüfbare Inhalte können weiterhin nach ausdrücklicher Bestätigung gespeichert werden (bestehende Funktion) – Zustand dann «Schwärzung nicht verifizierbar» | TEILWEISE MITIGIERT |
| O7 | Mitigationen ohne Abfrage-API (SEHOP, Heap-Abbruch, Modul-Manipulationsschutz, Seitenkanal) werden gesetzt, aber nicht von aussen geprüft | WEITERHIN OFFEN |
| O8 | Kein LPAC (`ALL_APPLICATION_PACKAGES`-Opt-out) | WEITERHIN OFFEN (nur mit Windows-Test einführbar) |
| O9 | Keine CPU-Zeitgrenze im Job; Schutz über Zeitgrenze je Anfrage (Dienst wird beendet) | TEILWEISE MITIGIERT |
| O10 | Engine-Leser für XPS/SVG/CBZ/Bilder noch übersetzt (nicht genutzt; Öffnen nur als PDF) | TEILWEISE MITIGIERT |
| O11 | Linux-Entwicklungs-Sandbox: im User-Namensraum ist root nicht von anderen nicht abgebildeten Besitzern unterscheidbar | dokumentiert (nur Entwicklung) |
| O12 | Austausch der Zwischendatei wird erkannt, nicht verhindert (F18) | TEILWEISE MITIGIERT |
| O13 | Ausnahmen in `cve_review.json` sind KI-gestützt geprüft und vom Inhaber zu bestätigen | WEITERHIN OFFEN |
| O14 | OSV-2026-962 (HarfBuzz 13.1.1, iup_delta_optimize) von der Online-CVE-Prüfung gemeldet, noch nicht bewertet | NEU, OFFEN (blockiert `--release`) |
| O15 | ACG wird vom Dienst selbst nach dem Python-Start gesetzt (vor Engine und jeder Eingabe), nicht ab Prozessbeginn (W9) | DOKUMENTIERT, innen und aussen geprüft |

## 11. Release-Empfehlung
**2.0.1 nicht als Release freigeben, bevor:**
1. die Windows-11-Punkte aus Abschnitt 9 auf einem Testrechner (Standardkonto **und** Administratorkonto, mit dem üblichen Virenschutz) bestanden sind,
2. ~~die Engine unter Windows mit `tools/build_pymupdf.py` gebaut ist~~ – erledigt am 08.12.2026 (Lock: HarfBuzz 13.1.1, `other_types` alle «abgelehnt»),
3. `build.py --release` mit Python ≥ 3.14.10 und vollständiger Online-CVE-Prüfung ohne offene Punkte durchläuft (aktuell offen: OSV-2026-962),
4. der Inhaber die Ausnahmen in `cve_review.json` bestätigt hat.
Danach ist 2.0.1 gegenüber 2.0.0 nach unserer Einschätzung sicherheitstechnisch verbessert (strengere Prüfungen, kleinere Angriffsfläche, keine Abschwächungsparameter). Eine Aussage «vollständig sicher» ist damit **nicht** verbunden.
