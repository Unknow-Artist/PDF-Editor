# Sicherheitskorrekturen PDF Editor 2.0.1

Stand: 07.12.2026 · Grundlage: 2.0.0 · KI-gestützt (Claude), **vom Inhaber unter Windows 11 zu bestätigen**.
Befunde, Schweregrade und Status: `SECURITY_AUDIT_2.0.1.md`. Hier: was technisch geändert wurde, warum, und wie es geprüft ist.
Hinweis: Ein früherer Projekt-Eintrag gleichen Namens stammt aus einer anderen Sitzung, deren Code hier nicht vorlag; dieser Bericht ersetzt ihn und beschreibt ausschliesslich den hier geprüften Code.

---

## A. Anhänge und Dekompressionsbomben (Phase 2) – F01, F02, F03
- **Neu `pdfstreams.py`** – eigene, begrenzte Decoderkette auf den Rohdaten der Engine (`xref_stream_raw`; bei verschlüsselten Dateien bereits entschlüsselt – mit Probe bestätigt). Jede Stufe zählt die erzeugten Bytes und bricht mit `LimitExceeded` ab, **bevor** mehr im Speicher liegt. Flate liest in 64-KB-Stücken mit `max_length` und `unconsumed_tail`; nach dem Ende werden `eof` und `unused_data` ausgewertet (Restdaten → Problem), ein fehlendes Ende → «abgeschnitten». Unterstützt: Flate, LZW (EarlyChange 0/1), ASCIIHex, ASCII85, RunLength, Prädiktoren TIFF 2 (8 Bit) und PNG 10–15, Ketten bis 8 Filter, `Crypt /Identity`. Alles andere → `Unsupported`.
- **`engine._attachment_streams`** findet Anhänge an **allen** Stellen: Namensbaum `/EmbeddedFiles` (Tiefe ≤ 32, Zyklen erkannt, jede Variante in `/EF`), Dateianhang-Anmerkungen, jede weitere Dateispezifikation mit `/EF` (z. B. `/AF`) und jeden Strom `/Type /EmbeddedFile`. Verknüpfte Dateien (`/RF`) → «nicht durchsucht».
- **`_search_attachments`** entpackt jeden Anhang begrenzt (50 MB je Anhang, 200 MB gesamt, inkl. verschachtelter), öffnet eingebettete PDFs mit denselben Grenzen und durchsucht deren Anhänge **rekursiv** (Tiefe 3, höchstens 20 PDFs, 2'000 Anhänge). Jede Lücke wird als `unchecked` mit Anhangname und Grund gemeldet (z. B. «… (entpackt grösser als 50 MB – nicht durchsucht)», «… (nur teilweise durchsucht)», «… → Anhänge in eingebetteten PDFs ab Tiefe 4 … – nicht durchsucht»). `unchecked` führt in der Schwärzungsprüfung zur Rückfrage (Vorgabe «Nein») und zum Zustand «Schwärzung nicht verifizierbar».
- **`check_embedded`** zählt alle Fundorte und prüft das Maximum aus angegebener (`/Size`) und tatsächlicher Rohgrösse.
- Begriffe entfernen und Bereinigen entfernen auch Anhänge ausserhalb des Verzeichnisses (`remove_attachment`).
- Tests: `streams_test` (Bombe 1 GB im eigenen Prozess und im Dienst, verschachtelt, Tiefe, `/AF`, F+UF, falsche Grösse, abgeschnitten).

## B. Datenströme und Schwärzungsprüfung (Phase 3) – F04, F05, F06, F07, F08, F09, F20
- `_bounded_stream` nutzt die Decoderkette; `pdf_residues` meldet jede Lücke **mit Grund und Objektnummern** (z. B. «Datenströme nicht (vollständig) durchsuchbar: Filter nicht unterstützt (Filter /DCTDecode) – 1 Objekt(e), z. B. 7»). Teilweise entpackte Ströme werden durchsucht **und** als ungeprüft gemeldet.
- `stream_bytes` (64 MB) ersetzt `xref_stream` beim Lesen/Bearbeiten von Inhalts-/Formularströmen in `engine.py`.
- Literal-Zeichenketten mit Escape-Folgen werden dekodiert (vorher wurde z. B. «Müller» als `(M\374ller)` nicht gefunden).
- **Originalbilder:** `_image_digests` ermittelt Prüfsummen auf zwei Wegen; `original_images_left` prüft in der Endprüfung **jedes** Bildobjekt der Datei (Pixelgrenzen; sonst `unchecked`). Treffer erscheinen als Fund «Originalbild aus geschwärzter Fläche» – Speichern nur nach ausdrücklicher Bestätigung. Auch die Prüfung **vor** dem Speichern (`audit`) erhält die Prüfsummen.
- **Flächen:** `region_words` prüft an einer Seitenkopie ohne die Aufrufe der eigenen Textfeld-Objekte – nur Text, der wirklich aus einem eigenen Feld stammt, ist ausgenommen.
- **Bericht:** `secstate.redaction_report_lines` – Gesamturteil «verifiziert» nur ohne Funde und ohne offene Punkte; ✓ je Bereich nur, wenn dieser vollständig geprüft wurde; Hinweis auf nicht textdurchsuchbare Bild- und Schriftinhalte.
- Endprüfung im frischen Dienst: `check_limits`, Fläche auf fehlender Seite = Fehler.

## C. HarfBuzz und Schriftpfade (Phase 4) – F14
- Schriftpfade nachverfolgt: Dokumentschriften → FreeType (Darstellung/Text); Benutzerschriften: Oberfläche liest nur Pfade aus dem eigenen Verzeichnis, Dienst prüft mit `fz.Font(fontbuffer=…)` (FreeType); Textfelder/Formeln: `TextWriter` (FreeType, kein Shaping). HarfBuzz nur im HTML-Satz (Rich-Text-Anmerkungen, Story) – vom Programm nicht verwendet.
- **Gemessen** mit gdb (`tests/harfbuzz_test.py`, `tests/hb_reach_probe.py`): keine HarfBuzz-Aufrufe bei eingebetteten (1/60), beschädigten, grossen, Benutzer- und fremden Rich-Text-Schriften; nur bei neu erzeugten Rich-Text-Anmerkungen (eingebaute Schriften).
- **Update auf HarfBuzz 13.1.1** (`tools/build_pymupdf.py`, `SUBMODULE_OVERRIDES`): Tag-Commit 70b812d8, Artifex-Symbolumbenennung als Patch `HB-ARTIFEX-001` (SHA-256 geprüft; nur zusätzlich nicht umbenannte Funktionen: `hb_raster_*`, nicht übersetzt). Pflicht-Korrekturen 7b7d54e3, 708bf4a0, 2c99665d, 07a9ad2e, 91085cd9 per `git merge-base` beim Bau nachgewiesen. 14.x/15.x nicht gewählt: braucht `hb-ot-fetch.cc`, das MuPDF 1.28.7 nicht übersetzt.
- **Kleinere Angriffsfläche:** `FZ_ENABLE_HTML/MD/EPUB/FB2/MOBI/TXT/OFFICE = 0` (der HTML-Satz bleibt ausdrücklich an); die Wheel-Prüfung verlangt, dass diese Dokumentarten abgelehnt werden. Erneuter Bau setzt Submodule vorher zurück (Robustheit).
- `cve_review.json`: AIKIDO-Ausnahmen entfernt, `fixed_commits` eingetragen.

## D. Windows-Prozessstart und Sandbox (Phase 5) – F10, F11, F12 *(08.12.2026 unter Windows 11 26H2 gebaut, Selbsttest bestanden – Korrekturen W6–W10 in `docs/AENDERUNGEN_2.0.1_WINDOWS.md`)*
- `_WinProc`: `CreateProcessW(cmd[0], beschreibbarer Befehlszeilenpuffer, …, EXTENDED_STARTUPINFO_PRESENT | CREATE_SUSPENDED | CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT)` mit `SECURITY_CAPABILITIES` (AppContainer, 0 Fähigkeiten), `HANDLE_LIST` (2 Pipe-Enden), allen Mitigationen, `CHILD_PROCESS_POLICY`, `JOB_LIST`.
- `strip_privileges`: am angehaltenen Prozess alle Privilegien ausser SeChangeNotify mit `SE_PRIVILEGE_REMOVED` entfernen; `ERROR_NOT_ALL_ASSIGNED` oder Rest → `SandboxError`, Job beendet, Prozess nie fortgesetzt.
- Aussenprüfung: Positivliste der Privilegien (`ALLOWED_PRIVILEGES = {"SeChangeNotifyPrivilege"}`), zusätzlich DEP.
- Entfernt: `restricted_token`, `skip_mitigations`, `mitigation_words(skip)`, `ServiceClient(start_options)`, Diagnose-Varianten. `--sandbox-diagnose` startet nur die vollständige Variante und zeigt alle Einzelprüfungen, die DLL-Prüfung der Oberfläche und die Grenzen-Konsistenz.

## E. DLL-Positivliste (Phase 6) – F13 *(08.12.2026 unter Windows im Selbsttest bestanden – Korrekturen W3–W5)*
- **Neu `dllguard.py`:** `harden_dll_search()` (`SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)`) als erster Schritt in `pdf_editor.py` und `pdf_service.py`. `write_manifest()` (build.py) schreibt je Anwendung `dll-positivliste.json` (relativer Pfad + SHA-256; Oberfläche ohne Dienst-Ordner). `ModuleGuard.check()`: alle geladenen Module (Windows `EnumProcessModulesEx`; Linux `/proc/self/maps`), Datei über einen Handle ohne Schreib-/Löschfreigabe geöffnet, Endpfad (`GetFinalPathNameByHandleW` bzw. `realpath`+`fstat`), dann: Programmordner → Liste + SHA-256; System32/WinSxS → Besitzer TrustedInstaller/SYSTEM/Administratoren; sonst Verstoss. Ausnahmen nur über `dll-ausnahmen.json` im Programmordner (exakter Pfad + SHA-256).
- Prüfstellen: Start der Oberfläche (fertiges Programm: Abbruch mit Meldung), Dienst nach dem Laden der Engine (Teil der Begrüssung → Oberfläche verweigert), Dienst **vor jeder Anfrage** (neu geladene Module; Verstoss → Dienst beendet sich). Selbsttest (`build.py`): DLL-Suchreihenfolge, Positivliste der Oberfläche vorhanden und bestanden, Dienst meldet die Prüfung.
- Linux-Entwicklungs-Sandbox: `/usr/local/lib` lesbar (sonst nicht prüfbar); Besitzer im User-Namensraum siehe Audit O11.
- Tests: `dll_test` (erlaubt, unbekannt, verändert, ausserhalb, Verknüpfung, gelöscht, Systemordner mit falschem Besitzer/Rechten, fehlende Liste, Admin-Ausnahme exakt/Platzhalter/verändert, LD_PRELOAD, echter Dienst), Negativtests am Linux-Testbuild.

## F. Aktive Inhalte (Phase 7) – F21
- Erkennung und Nicht-Ausführung unverändert (kein JS in der Engine). Neu: Die **gespeicherte**, bereinigte Datei wird im frischen Dienst geprüft (`verify_clean`): aktive Inhalte, Anhänge (alle Fundorte), Vorschaubilder, Links, Metadaten, unsichtbarer Text. Rest → Rückfrage, Zustand «Bereinigung nicht bestätigt». `sanitize` meldet zusätzlich übrig gebliebene Vorschaubilder und unsichtbaren Text. Das Original wird beim Öffnen nie verändert (nur im Speicher neu geschrieben).

## G. Bilder und Zwischenablage (Phase 8) – F15
- **Neu `clipimg.py`:** Windows: Win32-Zwischenablage direkt («PNG», dann CF_DIBV5/CF_DIB; DIB → BMP-Dateikopf berechnet, nur Kopfwerte plausibilisiert); andere Systeme: kodierte MIME-Daten. Dekodiert wird ausschliesslich im Dienst (`image_import`: Format am Inhalt, Pixel-/Grössengrenzen). Qt dekodiert in der Oberfläche nur noch selbst erzeugte Grafiken (Stempel, Unterschrift).

## H. Ressourcengrenzen (Phase 9) – F17
- **Neu `limits.py`:** alle Grenzen an einer Stelle; Standard- und harte Grenzen (Datei 200/512 MB, Seiten 3'000/10'000, Objekte 1/5 Mio.); `consistency_problems()` im Selbsttest. Über der Standardgrenze antwortet der Dienst mit `status: "confirm"`; die Oberfläche fragt (Vorgabe «Nein») und öffnet erst dann mit `extended=true` – harte Grenzen, Sandbox und Speichergrenze bleiben.

## I. Temporäre Dateien und Speichern (Phase 10) – F18, F19
- `atomic_write`: nach dem Ersetzen SHA-256 der Zieldatei = geprüfte Bytes, sonst Fehlermeldung. `save_signature`: zufälliger, exklusiver Zwischendateiname, fsync; Lesen begrenzt. Unverändert: kein Klartext, wenn DPAPI fehlt; Fingerabdruck mit SHA-256.

## J. IPC (Phase 12) – F16
- `read_exact` reserviert nicht mehr die angekündigte Grösse. Schemata: `open`/`insert_pdf` (`extended`, `confirm`, `reason`), `audit` (`digests`), `verify_saved` (`clean`, `clean_left`).

## K. Sicherheitszustände (Phase 13) – F22
- **Neu `secstate.py`** + ständige Anzeige in der Statusleiste (Zustände siehe DOKUMENTATION 3.3). Grün nur, wenn alles zugehörige vollständig geprüft wurde; Dienst beendet, nicht vollständig geprüft, aktive Inhalte, Anhänge, erweiterte Grenzen, Schwärzungs- und Bereinigungsstatus.

## L. CVE/SBOM (Phase 11)
- `cve_review.json` (07.12.2026): HarfBuzz 13.1.1; neue Einträge CVE-2026-92413, -118968, -105925; `build.py` verbietet zusätzlich Qt Multimedia im Programm. Nicht erreichbare Online-Prüfung wird als Fehler gemeldet (unverändert, bestätigt).
