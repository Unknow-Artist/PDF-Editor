# Sicherheitsprüfung PDF Editor 2.1.2 – Phase 1

Stand 22.12.2026 · Status: **NICHT FREIGEGEBEN** (keine neue Version veröffentlicht, nichts committet).

Phase 1 umfasst die Punkte 1–4 des Auftrags. Die Befunde stammen aus der Prüfung für 2.1.2; ausführliche Fassung: `docs/SECURITY_AUDIT_2.1.2.md`. Fixes: `docs/SECURITY_FIXES_2.1.2.md`. Alle Testergebnisse: `docs/SECURITY_TEST_RESULTS_2.1.2.md`. Nachweise: `docs/nachweise/2.1.2/`.

Kennzeichnung: **behoben + getestet** · **behoben, nicht getestet** · **geprüft, kein Fehler** · **offen** · **nicht durchgeführt**.

## 1. Textgruppierung (`textblocks.py`)

| Befund | Schwere | Datei / Funktion | Änderung | Tests | Ergebnis |
|---|---|---|---|---|---|
| B1: Raster-DoS bei sehr vielen oder sehr hohen Textfragmenten (Höhe knapp unter 5000 pt), NaN/∞, riesige Koordinaten. Quadratische Vergleiche durch das Ausschluss-Raster eigener Textfelder. | hoch | `textblocks.py`: `_buckets`, `_group`, `group_blocks`, `_Exclusions`, `editable_blocks`; `service.py` `op_page_info` | Obergrenzen für Zellen je Fragment (2500), Rastereinträge gesamt (1 Mio.), Kandidaten (4096), Arbeitsbudget (3 Mio. Schritte) und Zeit (15 s). Ungültige Masse werden übergangen. Beim Überschreiten kontrollierter Abbruch (`TextLimit`) mit `text_status`. | `textblocks_perf_test` (21): 7 Angriffsformen, 50'000 und 100'000 Fragmente, Prozessspeicher < 1 GB, echte 50'000-Fragment-Seite; `v212_test` D | **behoben + getestet** (Windows). Schlechteste Angriffsform 3.1 s. Legitime 50'000-Seite bleibt `ok`. |

Rest-Risiko: Bei Überschreiten der Grenzen sind Seiten nicht bearbeitbar (bewusst, mit Meldung `limit`).

## 2. PyMuPDF, CVE-2026-82035

| Befund | Schwere | Datei / Funktion | Änderung | Tests | Ergebnis |
|---|---|---|---|---|---|
| B2: Erkennung der Engine-Kommandozeile unvollständig (`__pycache__`, `.pyc/.pyo`, `fitz`, PYZ-Archiv, Linux-tar.gz) | hoch | `build.py`: `is_engine_cli_path`, `archive_cli_modules`, `release_cli_problems`, `prune`, `verify_bundle`; `build_linux.py`; `flake.nix`; `service.py` | Regel erkennt alle Fassungen für `pymupdf` und `fitz`; PYZ-Archiv wird gelesen (unlesbar → Bau bricht ab); tar.gz und Nix-Paket werden geprüft | `cve_82035_test` (27, 1 übersprungen); **fertiges Windows-Programm** nachgeprüft | **Windows: behoben + am Artefakt geprüft**: 158 Dateien und beide Modul-Archive ohne Fund; Positivkontrolle 13 pymupdf-Module im Dienst-Archiv. **Linux-tar.gz und NixOS: im Code behoben, Paket nicht gebaut → nicht durchgeführt.** |

## 3. Aktionsketten und aktive Inhalte

| Befund | Schwere | Datei / Funktion | Änderung | Tests | Ergebnis |
|---|---|---|---|---|---|
| B4: `/Next` von Lesezeichen als Aktion gewertet (Fehlalarm); indirektes `/S`, `/A` als Text und `/Next`-Arrays nicht korrekt behandelt; abgeschnittene Prüfung nicht als «unbekannt» gemeldet; Bereinigung meldete Erfolg trotz Rest | hoch | `engine.py`: `_action_chain`, `_is_action`, `_action_type`, `active_content`, `remove_active_content`, `_ACTIVE_LEFT` | `/Next` nur bei Aktionen; Verweis-`/S` erkannt; Unbekanntes und Abgeschnittenes → «Unbekannte Aktion» (= nicht vollständig überprüfbar); Arrays sofort begrenzt; Restprüfung kennt alle Arten | `v212_test` A (Lesezeichen, indirektes `/S`, `/A` als Text, 20'000er `/Next`-Array, Zyklus, 400-fache Verschachtelung, `max_objects`, Rendition-Rest); `malicious_pdf_test` (35), `v202_test` | **behoben + getestet** (Windows) |
| B8: Anhangsuche übersprang unlesbare Objekte still | mittel | `engine.py` `_attachment_streams` | Meldung «Objekt N nicht lesbar – nicht auf Anhänge durchsucht» | `v212_test` A (Fehler erzwungen + Gegenprobe) | **behoben + getestet** (Windows) |

Eingebettete Dateien, `/RF`-Verknüpfungen und externe Verweise: bestehende Prüfungen wurden nicht abgeschwächt; Tests `redaction_test`, `streams_test`, `hardening_test` bestanden. Nicht lesbare oder nicht durchsuchbare Stellen erscheinen in der Liste «nicht geprüft».

## 4. Windows-11-Sandbox

Geprüft am Quelltext (`sandbox.py`, `client.py`) und mit dem echten Dienst auf Windows 11 Pro 10.0.26300.

| Eigenschaft | Implementiert | Tatsächlich aktiv | Nachweis |
|---|---|---|---|
| AppContainer ohne Fähigkeiten (eigenes Profil) | ja | **ja** | Selbsttest im fertigen Programm: `windows-appcontainer`, 30 innere + 36 äussere Prüfungen bestanden; `architecture_test` 29/29 |
| **LPAC** | ja (Startattribut, innere/äussere Prüfung, Programmordner-Recht) | **NEIN** – `LPAC_ENABLED = False` (`sandbox.py:71`), kein Laufzeitschalter | Quelltext; `v202_test` verlangt `False`. Der Dienst läuft als normaler AppContainer mit dem Zugriff der Gruppe «ALLE ANWENDUNGSPAKETE». |
| Job-Objekt: 1 Prozess, Speichergrenze (Prozess und Job), Ende beim Schliessen, Ende bei unbehandelter Ausnahme | ja | ja | äussere Prüfungen des Selbsttests |
| CPU-Grenze (harte Obergrenze) | ja | ja | äussere Prüfung «Job: CPU-Grenze» im Selbsttest; `v202_test` prüft nur statisch |
| Kindprozess-Sperre | ja | ja | Startattribut `CHILD_PROCESS_POLICY`; Test mit `CREATE_NO_WINDOW` bestätigte die Wirkung (B5) |
| Dynamischer Code (ACG), DLL-Positivliste | ja | ja | `dll_test` 32/32 (1 übersprungen) |
| Vererbte Handles: genau die zwei Pipe-Enden | ja | ja | `architecture_test` |
| Privilegien entfernt | ja, sonst `SandboxError` | ja | äussere Prüfung |
| Netzwerk, Registry, Dateizugriffe ausserhalb | AppContainer ohne Fähigkeiten, Audit-Hook in Oberfläche | ja (automatische Tests) | `security_test` F, `architecture_test`, `review_test` 42/42 |
| Fail-closed bei Startfehler / nicht bestätigter Sandbox | ja: `SandboxError`, Dienst beendet, keine Verarbeitung | ja | `client.py`; `architecture_test`: kompromittierter Dienst → Abbruch, Dienst beendet |
| Absturz und Zeitlimit | ja | ja | `hardening_test` (Dienst mitten in Aktion hart beendet → Datei abgelehnt, Programm läuft); `architecture_test` G (hängender Dienst nach 2 s beendet); Replay und ungültige Antworten → Verbindung beendet |

### Befunde Windows

| Befund | Schwere | Datei | Änderung | Ergebnis |
|---|---|---|---|---|
| B5: Dienst startet auf Windows 11 (Build 26300) nicht, weil `CREATE_NO_WINDOW` einen Konsolen-Kindprozess erzeugt, den die Kindprozess-Sperre blockiert (0xC0000142). Verfügbarkeit, fail-closed. | hoch | `sandbox.py` (Startflags), `pdf_service.py` | `DETACHED_PROCESS`; im Quellmodus Basis-Interpreter statt venv-Weiterleiter | **behoben + getestet** (alle Tests mit echtem Dienst, `v212_test` C) |
| **LPAC nicht aktiv** | mittel (fehlende Verschärfung, kein Ausbruch) | `sandbox.py` `LPAC_ENABLED` | **keine** – Laufzeittest nicht durchgeführt | **offen** |

### Windows-VM

**Nicht durchgeführt.** Es stand keine isolierte Windows-11-VM zur Verfügung. Alle Windows-Tests liefen auf dem Entwicklungsrechner (Windows 11, echter AppContainer, echte Prozesse), nicht in einer VM. Dort nicht möglich oder nicht gemacht:
- LPAC im laufenden Dienst (Änderung der Zugriffsrechte der Python- und Projektordner für `S-1-15-2-2` nicht freigegeben)
- Konten A/B und Virenschutz (Testplan W-SBX, W-JOB, W-MIT, W-DLL)
- Neustart, Installation und Update

## 5. Weitere Befunde dieser Prüfung

| Befund | Schwere | Datei | Ergebnis |
|---|---|---|---|
| B3: W^X unter Linux: Umwege über `/proc/self/mem` und Geräte; Wurzel und Geräte nicht `noexec` | mittel | `sandbox.py` | im Code behoben; **nicht getestet** (kein Python ≥ 3.13 in WSL, Kernel 5.15 ohne MDWE) |
| B6: MuPDF: langer Textabschnitt wächst quadratisch (PDFED-003) | mittel | `tools/build_pymupdf.py`, `patches/PDFED-003-…` | Windows: behoben + getestet (0.14 s für 400'000 Zeichen); Linux-Engine nicht gebaut |
| B7: falsche Zeichenzuordnung (ToUnicode) geschriebener Texte | mittel | `textengine.py` | behoben + getestet |
| B9: Seiteninformation verschluckte Grenzen und Fehler | niedrig | `service.py`, `protocol.py`, `pdf_editor.py` | behoben + getestet |

## 6. Tatsächlich ausgeführte Tests

`tests/run_all.py` auf Windows 11, 22.12.2026, Protokoll `docs/nachweise/2.1.2/run_all-windows11-2026-12-22.log`:

**936/936 ausgeführte Prüfungen bestanden, 0 fehlgeschlagen, 12 übersprungen.** Nicht ausgeführt (nur Linux): `linux_sandbox_test`, `wx_test`, `nixos_vm_test`. Übersprungene Prüfungen zählen nicht als bestanden; Gründe stehen in `SECURITY_TEST_RESULTS_2.1.2.md`.

Abdeckung der geforderten Fälle: normale PDFs (`function_test`), grosse PDFs und Dekompressionsbomben (`streams_test`, `hardening_test`), fehlerhafte PDFs (`malicious_pdf_test`), aktive Inhalte (`v202_test`, `malicious_pdf_test`), eingebettete Dateien (`redaction_test`, `streams_test`), verschachtelte Aktionen und Zyklen (`v212_test` A), extrem viele Textblöcke (`textblocks_perf_test`), Absturz und Hänger (`hardening_test`, `architecture_test`).

Windows-Programm (Bau ohne Installer): Selbsttest bestanden; Engine-Kommandozeile nicht enthalten (siehe Punkt 2).

## 7. Nicht durchgeführte Tests

- Windows-11-VM (alle Tests auf dem Entwicklungsrechner)
- LPAC im echten Dienst
- manuelle Windows-Testpläne (zwei Konten, Virenschutz), Installer, Update, Signatur
- Linux: Sandbox mit den Änderungen aus B3, W^X mit und ohne MDWE, cgroup v2, Linux-Paket und Linux-Engine
- NixOS-Bau und -Start, aarch64/BTI

## 8. Offene Risiken

1. **LPAC ist nicht aktiv.** Ein kompromittierter Dienst läuft mit dem Zugriff von «ALLE ANWENDUNGSPAKETE». Das erlaubt mehr Lesezugriffe auf Systemressourcen als LPAC. Dateien des Benutzers und das Netzwerk bleiben durch den AppContainer ohne Fähigkeiten gesperrt.
2. Die Linux-Sandbox in 2.1.2 (B3) ist **ungetestet**. Die Ergebnisse von 2.1.1 gelten dafür nicht.
3. Die Wirksamkeit der Windows-Sandbox gegen eine tatsächliche Ausnutzung eines Fehlers in MuPDF wurde **nicht mit einem echten Exploit** geprüft, sondern über die Konfiguration (Selbsttest) und Verhaltensproben.
4. Die 16 KI-gestützten CVE-Bewertungen sind nicht vom Inhaber bestätigt; die Release-Prüfung blockiert deshalb.
5. Bekannte CVEs in Qt/PySide6, MuPDF-Komponenten und anderen nativen Bibliotheken: siehe `docs/CVE_UEBERSICHT_2.1.2.md`. Die Erreichbarkeit wurde teilweise nur am Quelltext geprüft.
6. Die Grenzen der Textgruppierung können bei sehr grossen, aber legitimen Seiten dazu führen, dass Text nicht bearbeitbar ist (mit Meldung).

Das ist keine Aussage, dass der PDF Editor «sicher» ist. Er ist gegen die getesteten Angriffsformen auf Windows gehärtet; Linux und NixOS sind für 2.1.2 ungeprüft.

## 9. Kurzfassung für GitHub

```
PDF Editor 2.1.2 – Phase 1: Sicherheit (nicht freigegeben)

Behoben und unter Windows 11 getestet:
- Textgruppierung: Budgets für Raster, Kandidaten, Zeit; NaN/∞ und
  riesige Masse übergangen; text_status statt stiller leerer Liste
  (50'000–100'000 Fragmente, 7 Angriffsformen).
- CVE-2026-82035: vollständige Erkennung (pyc/pyo/__pycache__/fitz/PYZ);
  im fertigen Windows-Programm nachgeprüft: nicht enthalten.
- Aktionsketten: Lesezeichen-Fehlalarm, indirektes /S, /A als Text,
  Arrays, Zyklen, abgeschnittene Prüfung = «nicht vollständig überprüft».
- Anhangsuche meldet unlesbare Objekte; Windows-Dienststart (B5) repariert.

Tests: 936/936 ausgeführte Prüfungen bestanden, 12 übersprungen,
3 Linux-Testdateien nicht ausgeführt.

Offen: LPAC ist eingebaut, aber nicht aktiv; keine Windows-VM; Linux-
Sandbox (W^X, cgroup v2), NixOS und aarch64 ungetestet; 16 CVE-Bewertungen
ohne Bestätigung des Inhabers.
```
