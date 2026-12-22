# Testergebnisse PDF Editor 2.1.2

Stand 22.12.2026. Kennzeichnung: **bestanden** · **fehlgeschlagen** · **übersprungen** (mit Grund) · **nicht durchgeführt**. Übersprungene Tests zählen nie als bestanden. Befunde B1–B9: `docs/SECURITY_AUDIT_2.1.2.md`.

**Gesamtstatus Version 2.1.2: NICHT FREIGEGEBEN** (siehe Abschnitt 5)

## 1. Windows 11 (automatisch) – alle ausgeführten Tests bestanden

Umgebung:
- Windows 11 Pro 10.0.26300, x86_64, Python 3.14.10.
- Gehärtete Engine PyMuPDF 1.28.2 / MuPDF 1.28.7 mit PDFED-001/-002/-003, neu gebaut am 22.12.2026. Wheel-SHA-256 `0539cd70…bd3f`, siehe `engine-build.lock.json`.
- PDF-Dienst im echten AppContainer, Quellmodus.

Protokoll: `docs/nachweise/2.1.2/run_all-windows11-2026-12-22.log`.

**936 von 936 ausgeführten Prüfungen bestanden, 0 fehlgeschlagen, 12 übersprungen.** Es wurden 28 Testdateien gestartet; drei davon sind unter Windows ganz übersprungen.

| Testdatei | Ergebnis | Bezug |
|---|---|---|
| `architecture_test` | 29/29 bestanden | AppContainer, Job-Objekt, Mitigations, Trennung Oberfläche/Dienst |
| `security_test` | 40/40 bestanden | Datenschutz, Netzwerksperre |
| `function_test` | 36/36 bestanden | Öffnen, Bearbeiten, Text, Anmerkungen, Bilder, Schwärzen, Speichern |
| `pages_test` | 21/21 bestanden | Seitenoperationen |
| `boxes_test` | 38/38 bestanden | Textfelder |
| `objects_test` | 56/56 bestanden | Objekte, Bilder |
| `hardening_test` | 64/64 bestanden | Grenzen, Prüffehler gemeldet statt verschluckt |
| `redaction_test` | 65/65 bestanden | Schwärzung, Restprüfung, inkrementelles Speichern |
| `review_test` | 42/42 bestanden | Sandbox-Review |
| `textredact_test` | 42/42 bestanden | Text-Schwärzung |
| `deps_test` | 65/65 bestanden | Engine-Lock, PDFED-001/-002/-003, Laufzeit lange Textabschnitte |
| `qt_test` | 45/45 bestanden, 3 übersprungen | Qt-Plugins, Bildleser |
| `streams_test` | 71/71 bestanden | Filterketten, Bomben, sichere Speicherung (TOCTOU) |
| `dll_test` | 32/32 bestanden, 1 übersprungen | DLL-Positivliste |
| `harfbuzz_test` | 5/5 bestanden, 1 übersprungen | HarfBuzz |
| `update_check_test` | 28/28 bestanden | Abhängigkeitsprüfung |
| `v202_test` | 54/54 bestanden, 2 übersprungen | Geschützte Ansicht, aktive Inhalte |
| `textinline_test` | 28/28 bestanden | Direkteingabe |
| `reboot_resistance_test` | 6/6 bestanden | |
| `editing_regression_test` | 16/16 bestanden | Textbearbeitung (Regression) |
| `v210_text_test` | 47/47 bestanden, 1 übersprungen | Tabstopps, Schriftübernahme, Fett/Kursiv, gedrehter Text |
| `cve_82035_test` | 27/27 bestanden, 1 übersprungen | B2 |
| `textblocks_perf_test` | 21/21 bestanden | B1 (50'000–100'000 Fragmente, 7 Angriffsformen, Speicher) |
| `malicious_pdf_test` | 35/35 bestanden | 14 manipulierte PDFs gegen den echten Dienst, B4, B6 |
| `v212_test` | 23/23 bestanden | B4, B5, B7, B8, B9 |
| `linux_sandbox_test` | **übersprungen** (nur Linux) | B3 |
| `nixos_vm_test` | **übersprungen** (nur Linux) | |
| `wx_test` | **übersprungen** (nur Linux) | B3, W^X |

### Übersprungene Einzelprüfungen unter Windows

| Prüfung | Grund |
|---|---|
| Präparierte Plugin-Datei + `QT_DEBUG_PLUGINS` | nur Linux mit gcc |
| Gegenprobe mit Qt 6.12.0 | `PDFEDITOR_QT_GEGENPROBE_PY` nicht gesetzt |
| Echte Windows-DLLs (pefile) | `PDFEDITOR_QT_WHEEL_DIR` nicht gesetzt |
| Verknüpfung im Programmordner auf fremde Datei | Recht zum Anlegen symbolischer Verknüpfungen fehlt dem Testkonto |
| HarfBuzz-Erreichbarkeit (gdb) | nur Linux |
| Speichermessung Inhaltsstrom-Bombe | `ru_maxrss` nur POSIX |
| CPU-Grenze im laufenden Dienst | wird als äussere Prüfung im Selbsttest geprüft (Abschnitt 2) |
| Schriftzuordnung DejaVu | Schrift nicht installiert |
| NixOS-Paket gebaut und geprüft | `nix` nicht verfügbar |
| Linux-Sandbox A–G, NixOS-Befunde N1–N3, W^X-Tests | nur Linux |

## 2. Windows-Programm (Bau ohne Installer) – bestanden

Bau mit `build.py --no-installer` am 22.12.2026 (gehärtete Engine, Python 3.14.10, Qt 6.11.3).

| Prüfung | Ergebnis | Nachweis |
|---|---|---|
| `verify_bundle`: verbotene Bestandteile, Qt-Plugin-Positivliste, Engine-Kommandozeile (Dateien und Modul-Archiv des Dienstes), Engine-Bestandteile, Trennung | bestanden | `windows-build-selbsttest-2026-12-22.txt` |
| Sandbox-Selbsttest im fertigen Programm: `windows-appcontainer`, 30 innere + 36 äussere Prüfungen; MuPDF 1.28.7, JavaScript nicht eingebaut, Signier-Funktionen gesperrt, PDFED-001/-002 wirksam | bestanden | dto. |
| Oberfläche lädt keine PDF-Engine | bestanden | dto. |
| CVE-2026-82035 nachgeprüft: 158 Dateien, Modul-Archive beider Programmdateien → 0 Funde; Positivkontrolle 13 pymupdf-Module im Dienst-Archiv | bestanden | `cve-2026-82035-windows-artefakt.txt` |
| 144 native Dateien zugeordnet (0 ohne Zuordnung), SBOM mit 195 Einträgen | bestanden | `output/PDF-Editor-2.1.2-sbom.cdx.json`, `PDF-Editor-2.1.2-dateien.txt` |

Nicht durchgeführt:
- Installer
- Code-Signatur
- Installation, Update und Deinstallation
- manuelle Testpläne W-SBX, W-JOB, W-MIT, W-DLL, W-NET, W-LPAC mit zwei Benutzerkonten und Virenschutz

## 3. CVE- und Abhängigkeitsprüfung

`cve_check.py --release` online am 22.12.2026. pypi.org (12 Pakete) und api.osv.dev waren erreichbar.

- **Ergebnis: RELEASE BLOCKIERT, «vollständig: NEIN».** Einziger Grund: 16 KI-gestützte Bewertungen in `cve_review.json` sind nicht vom Inhaber bestätigt (`owner_confirmed`).
- Die Bewertungen wurden einzeln an den Quellen der Engine nachgeprüft; Ergebnisse stehen in `docs/CVE_UEBERSICHT_2.1.2.md`. **Keine** davon wurde automatisch bestätigt.
- Nachweise: `cve-check-release-2026-12-22.txt`, `cve-report-build-2026-12-22.json`.
- Offene Aktualisierungen von Werkzeugen (nicht im Programm): pip 26.3.1, Python 3.14.11, Inno Setup 6.7.4.

## 4. Linux, NixOS, aarch64 – nicht durchgeführt

| Bereich | Status | Grund |
|---|---|---|
| Linux-Sandbox live mit den Änderungen aus B3 (`noexec`, Proben `/proc/self/mem` und `/dev/zero`) | **nicht durchgeführt** | Prüfumgebung WSL (Ubuntu 24.04, Kernel 5.15) hat nur Python 3.12, das Projekt verlangt ≥ 3.13; das Laden eines Python-Builds wurde in dieser Sitzung nicht freigegeben |
| W^X (`wx_test`) mit und ohne MDWE | **nicht durchgeführt** | wie oben; Kernel 5.15 hat zudem kein MDWE |
| cgroup v2 am echten Dienst | **nicht durchgeführt** | WSL nutzt einen cgroup-v1-Hybrid; Umstellung der WSL-Konfiguration nicht vorgenommen |
| Linux-Paket (`build_linux.py`) inkl. CVE-2026-82035-Prüfung des tar.gz | **nicht durchgeführt** | wie oben |
| Linux-Engine mit PDFED-003 | **nicht gebaut** | |
| NixOS: `nix build`, Start, systemd-Scope/-Socket, Update | **nicht durchgeführt** | kein `nix`, keine NixOS-VM |
| Linux aarch64 / BTI | **nicht durchgeführt** | keine aarch64-Umgebung |

Die Linux-Ergebnisse von 2.1.1 (`docs/SECURITY_TEST_RESULTS_2.1.1.md`) gelten **nicht** für 2.1.2, weil `sandbox.py` für Linux geändert wurde.

## 5. Verbindliche Release-Kriterien (Auftrag 2.1.2, Abschnitt 9)

| # | Kriterium | Status |
|---|---|---|
| 1 | Alle kritischen und hohen Sicherheitslücken behoben | ☐ Befunde B1, B2, B4, B5 im Code behoben und unter Windows getestet. Offen: hohe CVE-Einträge mit KI-Bewertung ohne Bestätigung des Inhabers; B3 unter Linux nicht getestet |
| 2 | Textgruppierungs-DoS ausreichend abgesichert | ☑ Windows (`textblocks_perf_test` 21/21, `v212_test` D); plattformunabhängiger Code |
| 3 | PyMuPDF-CLI-Entfernung in allen Release-Builds bestätigt | ☐ Windows ☑; Linux-tar.gz und NixOS nicht gebaut |
| 4 | W^X-Schutz vollständig überprüft | ☐ nicht ausgeführt (Linux) |
| 5 | Windows-11-Sandbox praktisch getestet | ☐ automatisch ☑ (echter AppContainer, Selbsttest im fertigen Programm); manuelle Testpläne mit zwei Konten offen |
| 6 | Linux mit aktivem cgroup v2 getestet | ☐ nicht durchgeführt |
| 7 | NixOS gebaut und gestartet | ☐ nicht durchgeführt |
| 8 | Abhängigkeiten vollständig geprüft | ☐ Online-Prüfung vollständig erreichbar, aber 16 Bewertungen ohne Bestätigung des Inhabers |
| 9 | Keine Regressionen bei bestehenden Funktionen | ☐ Windows ☑ (936/936); Linux nicht geprüft |
| 10 | Änderungen nachvollziehbar dokumentiert | ☑ |

**Status: NICHT FREIGEGEBEN.**
