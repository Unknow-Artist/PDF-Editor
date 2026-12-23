# Abschlussbericht Sicherheitsprüfung PDF Editor 2.1.2

Stand 22.12.2026 · Basis: Commit `b90f521` · **Release-Empfehlung: NICHT FREIGEGEBEN**

Dieser Bericht fasst Phase 1 (`SECURITY_AUDIT_2.1.2_PHASE1.md`) und Phase 2 zusammen. Einzelheiten: `SECURITY_AUDIT_2.1.2.md`, `SECURITY_FIXES_2.1.2.md`, `SECURITY_TEST_RESULTS_2.1.2.md`, `CVE_UEBERSICHT_2.1.2.md`, `ABHAENGIGKEITEN_2.1.2.md`. Nachweise: `docs/nachweise/2.1.2/`.

**Kurzfassung:** Auf Windows 11 sind die Korrekturen umgesetzt und getestet (936/936 ausgeführte Prüfungen). Für **Linux, NixOS und aarch64 wurde in 2.1.2 kein einziger Laufzeittest ausgeführt**, weil dafür keine geeignete Umgebung verfügbar war. Die Abnahmekriterien von Phase 2 für Linux-Sandbox, cgroup v2 und NixOS sind damit **nicht erfüllt**.

## 1. Änderungen aus Phase 1 und Phase 2

| # | Prio | Änderung | Datei / Funktion | Stand |
|---|---|---|---|---|
| B1 | hoch | Textgruppierung: Budgets für Raster, Kandidaten, Arbeit, Zeit; NaN/∞/riesige Masse; Ausschluss-Raster; `text_status` | `textblocks.py`, `service.py`, `protocol.py`, `pdf_editor.py` | behoben + getestet (Windows) |
| B2 | hoch | CVE-2026-82035: vollständige Erkennung (pyc/pyo/`__pycache__`/`fitz`/PYZ/tar.gz/Nix) | `build.py`, `build_linux.py`, `flake.nix`, `service.py` | Windows: behoben, am fertigen Programm geprüft. Linux/Nix: nur Code, Paket nicht gebaut |
| B3 | mittel | Linux: Wurzel und Geräte `noexec`, Proben `/proc/self/mem` und `/dev/zero` mit `PROT_EXEC` | `sandbox.py` | im Code, **nicht getestet** |
| B4 | hoch | Aktionsketten: `/Next` nur bei Aktionen, indirektes `/S`, `/A` als Text, Arrays, Grenzen, abgeschnittene Prüfung = «nicht vollständig überprüft» | `engine.py` | behoben + getestet (Windows) |
| B5 | hoch | Windows 11: Dienststart (`DETACHED_PROCESS` statt `CREATE_NO_WINDOW`) | `sandbox.py`, `pdf_service.py` | behoben + getestet |
| B6 | mittel | MuPDF PDFED-003 (linearer statt quadratischer Wachstum langer Textabschnitte) | `tools/build_pymupdf.py`, `patches/PDFED-003-…` | Windows behoben + getestet; Linux-Engine nicht gebaut |
| B7 | mittel | ToUnicode geschriebener Texte | `textengine.py` | behoben + getestet |
| B8 | mittel | Anhangsuche meldet unlesbare Objekte | `engine.py` | behoben + getestet |
| B9 | niedrig | Seiteninformation meldet Grenze/Fehler | `service.py`, `protocol.py`, `pdf_editor.py` | behoben + getestet |
| – | – | Prüfstand: eigene Einstellungen statt Registry, `run_all` zählt Übersprungenes nie als bestanden, UTF-8-Ausgabe | `tests/testsupport.py`, `tests/run_all.py` | getestet |

Der Commit `b90f521` enthält neben 2.1.2 auch die bis dahin nicht committeten Arbeiten von 2.1.0 und 2.1.1 (Linux-/NixOS-Unterstützung, `seccompbpf.py`, Packaging). Dazu gehören gelöschte alte Dokumente (`AENDERUNGEN_1.9.x`) und `engine-dist/msvc-runtime/*` (der Windows-Bau nimmt die C++-Laufzeit aus der Visual-Studio-Installation, Signatur geprüft).

## 2. Sicherheitsbewertung Windows-Sandbox

Details und Tabelle: `SECURITY_AUDIT_2.1.2_PHASE1.md` §4.

- **Aktiv und bestätigt:** AppContainer ohne Fähigkeiten, Job-Objekt (1 Prozess, Speicher- und CPU-Grenze, Ende beim Schliessen), Kindprozess-Sperre, Sperre für dynamischen Code, DLL-Positivliste, genau zwei vererbte Pipe-Enden, entfernte Privilegien. Der Selbsttest im fertigen Programm besteht (30 innere und 36 äussere Prüfungen).
- **Fail-closed:** Startfehler, nicht bestätigte Sandbox, ungültige oder doppelte Antworten, Replay, Absturz und Hänger führen zum Abbruch. Es gibt keinen Weg zur Verarbeitung ohne Sandbox.
- **LPAC: eingebaut, aber nicht aktiv** (`LPAC_ENABLED = False`). Der Dienst läuft als normaler AppContainer mit dem Zugriff von «ALLE ANWENDUNGSPAKETE». Der LPAC-Laufzeittest wurde nicht durchgeführt (siehe §8).
- **Einschränkung:** Alle Windows-Tests liefen auf dem Entwicklungsrechner, nicht in einer isolierten VM. Die Sandbox wurde nicht mit einem echten Exploit eines MuPDF-Fehlers geprüft.

## 3. Sicherheitsbewertung Linux-Sandbox

**Bewertung nur am Quelltext, nicht am Laufzeitverhalten für 2.1.2.**

Vorhanden im Code (`sandbox.py`, `seccompbpf.py`, `linuxpaths.py`):
- Namensräume (Benutzer, Mount, Netz, PID, IPC), `pivot_root`, Landlock, seccomp-BPF mit Allowlist, Capabilities entfernt, RLIMITs, cgroup v2 (`memory.max`, `memory.swap.max = 0`, `cpu.max`), MDWE (`PR_SET_MDWE`) mit seccomp-Regeln gegen `mprotect`/`pkey_mprotect` mit `PROT_WRITE|PROT_EXEC` und Wechsel RW→RX als gleichwertige Schutzmassnahme.
- Fehlt der Kernel-Schutz, wird das nicht als aktiv gemeldet: Die Proben prüfen das tatsächliche Verhalten (RW→RX muss scheitern). Ein fehlschlagender Schutz beendet den Dienst (fail-closed).
- Neu in 2.1.2 (B3): `noexec` auf Wurzel und Geräten sowie die Proben für `/proc/self/mem` und `/dev/zero`.

Nachweise, die vorliegen:
- 2.1.1 (Linux x86_64, Kernel 6.18 mit MDWE, cgroup v1, `PDFEDITOR_DEV_OHNE_CGROUP=1`): 1'032 Prüfungen bestanden, 6 übersprungen (`docs/nachweise/2.1.1/tests-linux-2026-12-22.log`).
- Diese Ergebnisse gelten **nicht** für 2.1.2, weil `sandbox.py` für Linux geändert wurde.

Nicht getestet:
- Linux-Sandbox, W^X (mit und ohne MDWE) und die neuen `noexec`-Prüfungen mit dem Stand 2.1.2.
- cgroup v2: Wirkung der CPU-, Speicher- und Prozessgrenzen sowie Verhalten bei Überschreitung am laufenden Dienst. Auch 2.1.1 hatte diese Prüfung übersprungen.
- aarch64: seccomp-Syscall-Tabellen, BTI und Speichermechanismen sind nicht geprüft. Es gibt dafür keine Laufzeitumgebung.

Verfügbare Umgebung: WSL2 Ubuntu 24.04, Kernel 5.15 (kein MDWE), cgroup v1, nur Python 3.12 (Projekt verlangt ≥ 3.13). Ein Python 3.13 herunterzuladen war nicht freigegeben. Docker in WSL würde denselben Kernel nutzen und würde die Lücke (MDWE, cgroup v2) nicht schliessen.

## 4. Abhängigkeits- und CVE-Übersicht

Vollständige Tabellen: `ABHAENGIGKEITEN_2.1.2.md` (Paket, Version, Zielversion, Lücken, Risiko, Massnahme, Restrisiko) und `CVE_UEBERSICHT_2.1.2.md`.

- `cve_check.py --release` am 22.12.2026: PyPI (12 Pakete) und OSV erreichbar und ausgewertet. GitHub Security Advisories werden nicht einzeln abgefragt (OSV enthält GHSA-Einträge für PyPI-Pakete und Commits). Ergebnis: **RELEASE BLOCKIERT**, «vollständig: NEIN». Einziger Grund: 16 KI-gestützte Bewertungen ohne Bestätigung des Inhabers.
- Jede der 16 Bewertungen wurde einzeln an den Quellen der Engine nachgeprüft und keine automatisch bestätigt. Beispiele: zlib-`gz*` nicht kompiliert, kein WASM in HarfBuzz, `hb_subset` nie aufgerufen, OpenJPEG-Encoder nicht im Produktcode, jbig2dec-Stand enthält den Fix. Nicht verifizierbar blieben Qt-gebündeltes zlib und HarfBuzz sowie WS-2026-0126.
- Gebaute Engine: PyMuPDF 1.28.2 / MuPDF 1.28.7 mit PDFED-001/-002/-003. Qt 6.11.3, Python 3.14.10.
- Werkzeuge mit verfügbarer Fehlerbehebung (nicht im Programm): pip 26.3.1, Python 3.14.11, Inno Setup 6.7.4. Es wurde nichts aktualisiert, weil das Release ohnehin blockiert ist und jede Aktualisierung einen neuen Build mit vollständiger Prüfung braucht.
- Es kann **keine vollständige CVE-Freiheit** behauptet werden.

## 5. Clean Code

Durchgeführt (jeweils mit Regressionstests):
- Statische Suche nach unbenutzten Importen in den Produktmodulen: nur absichtliche Re-Exports in `security.py`.
- Review aller breiten `except`-Blöcke. Sicherheitsrelevante enden fail-closed. Geändert wurden B8 und B9, der Rest betrifft Anzeige oder wird durch unabhängige Restprüfungen abgesichert.
- `textblocks.py`: Kandidatenschleife ohne langsame `Rect.height`-Aufrufe (Messung mit Profiler), Auswahl bearbeitbarer Blöcke aus `service.py` nach `editable_blocks()` verlagert.
- Tests mit eigenen Einstellungen statt der Registry des Benutzers.

**Nicht durchgeführt**, bewusst, weil ohne konkreten Sicherheitsnutzen und ohne Linux-Tests zu riskant:
- Aufteilung von `sandbox.py`, `engine.py` und `pdf_editor.py` (Vorschlag in `SECURITY_AUDIT_2.1.1.md` §3).
- Systematisches Ergänzen von Typannotationen.
- Suche nach doppelten Implementierungen über Modulgrenzen, Prüfung auf unerreichbaren Code, Messung von Funktionsgrössen.

## 6. Testergebnisse

Windows 11 (`tests/run_all.py`, Protokoll `run_all-windows11-2026-12-22.log`): **936/936 ausgeführte Prüfungen bestanden, 0 fehlgeschlagen, 12 übersprungen**. Übersprungene zählen nicht als bestanden. Gründe je Prüfung: `SECURITY_TEST_RESULTS_2.1.2.md`.

Abgedeckt (Windows): normale, fehlerhafte und manipulierte PDFs (14 Fälle gegen den echten Dienst), JavaScript, OpenAction/AA, eingebettete Dateien, verschachtelte Aktionen, Zyklen, 20'000er `/Next`-Array, Dekompressionsbomben und Filterketten, 50'000–100'000 Textfragmente (7 Angriffsformen, Prozessspeicher < 1 GB), Absturz und Hänger des Dienstes, Funktionstests, Schwärzen, Direkteingabe.

Gebautes Windows-Programm (`build.py --no-installer`): Selbsttest bestanden, Engine-Kommandozeile weder in Dateien noch in den Modul-Archiven, SBOM mit 195 Einträgen.

## 7. Plattformtests

| Plattform | Stand 2.1.2 |
|---|---|
| Windows 11 (Entwicklungsrechner) | ausgeführt, bestanden (siehe oben); keine VM |
| Linux x86_64 | **nicht ausgeführt** |
| Linux aarch64 | **nicht ausgeführt** (keine Umgebung) |
| NixOS (Bau, Start, systemd-Scope/-Socket, Update) | **nicht ausgeführt** (kein `nix`, keine VM) |
| Linux cgroup v2 | **nicht ausgeführt** |

## 8. Nicht durchgeführte Tests

- Linux: `linux_sandbox_test`, `wx_test`, `nixos_vm_test`, cgroup-v2-Wirkung, Linux-Paket mit CVE-2026-82035-Prüfung des tar.gz, Linux-Engine mit PDFED-003.
- NixOS: `nix build`, Start, `nixos_vm_test`, Bibliotheksintegrität im Store.
- aarch64.
- Windows: isolierte VM, LPAC im laufenden Dienst, Testpläne W-SBX/W-JOB/W-MIT/W-DLL/W-NET/W-SAVE/W-INST mit zwei Konten und Virenschutz, Installer, Code-Signatur.
- Echter Exploit-Versuch gegen die Sandbox.

## 9. Verbleibende Sicherheitsrisiken

1. **Linux-Sandbox 2.1.2 ungetestet.** Die Änderung B3 hat noch nie auf einem Linux-Kern gelaufen. Ein Fehler könnte den Dienststart verhindern (fail-closed) oder eine Schutzprobe falsch bewerten.
2. **cgroup-v2-Grenzen nicht am laufenden Dienst nachgewiesen.**
3. **LPAC nicht aktiv** (Windows). Mehr Lesezugriff auf Systemressourcen als nötig, falls der Dienst kompromittiert würde. Dateien des Benutzers und Netzwerk bleiben durch den AppContainer gesperrt.
4. Keine Prüfung der Sandbox gegen eine reale Ausnutzung eines MuPDF-Fehlers.
5. 16 KI-gestützte CVE-Bewertungen warten auf die Bestätigung des Inhabers; zwei Qt-gebündelte Bibliotheken sind nicht verifizierbar.
6. Bekannte CVEs in Qt/PySide6 und anderen nativen Bibliotheken: siehe `CVE_UEBERSICHT_2.1.2.md`.
7. Grenzen der Textgruppierung können bei sehr grossen legitimen Seiten Text unbearbeitbar machen (mit Meldung).
8. Der Linux-tar.gz und das Nix-Paket könnten die Engine-Kommandozeile noch enthalten. Die Prüfregeln sind im Code und getestet, die fertigen Pakete wurden nicht gebaut.

## 10. Release-Empfehlung

**Nicht freigeben.** Die Release-Kriterien 3, 4, 6, 7 und 8 aus dem Auftrag und die Checklisten-Punkte 3, 6, 9–11, 19–21 sind nicht erfüllt (`RELEASE_CHECKLIST.md`, `SECURITY_TEST_RESULTS_2.1.2.md` §5).

Möglich wäre eine **reine Windows-Freigabe** erst nach: Bestätigung der 16 CVE-Bewertungen, Installer-Bau und Signatur, manuellen Windows-Testplänen und Entscheidung zu LPAC. Linux/NixOS sollten bis zu den Laufzeittests nicht als geprüft gelten.

## 11. GitHub Release Notes 2.1.2 (Entwurf, nicht veröffentlicht)

```
# PDF Editor 2.1.2

Sicherheits- und Stabilitätsversion. Status: NICHT FREIGEGEBEN (Entwurf).

## Sicherheit
- Textgruppierung: Grenzen für Arbeit, Speicher, Kandidaten und Zeit; ungültige
  Koordinaten (NaN, ∞) werden übergangen. Bei Überschreitung kontrollierter
  Abbruch mit Meldung statt Hänger. Getestet mit 50'000–100'000 Textteilen.
- CVE-2026-82035: Die PyMuPDF-Kommandozeile wird vollständig erkannt und
  entfernt (.py/.pyc/.pyo, __pycache__, fitz, Modul-Archiv). Im Windows-Programm
  nachgeprüft.
- PDF-Aktionsketten: Lesezeichen lösen keinen Fehlalarm mehr aus; indirekte
  Verweise, Arrays, Zyklen und unbekannte Aktionen werden erkannt. Unvollständige
  Prüfung gilt als «nicht vollständig überprüft».
- Anhangsuche meldet nicht lesbare Objekte.
- Linux: Wurzel und Geräte der Sandbox sind noexec; zusätzliche W^X-Proben
  (nicht getestet).
- MuPDF-Patch PDFED-003: lange Textabschnitte wachsen linear.

## Fehlerbehebungen
- Windows 11: PDF-Dienst startet wieder (Konsolen-Kindprozess blockiert).
- Geschriebener Text: korrekte Zeichenzuordnung (Kopieren/Suchen).
- Seiteninformation meldet Schutzgrenzen und Fehler.

## Tests
- Windows 11: 936/936 ausgeführte Prüfungen bestanden, 12 übersprungen.
- Linux, NixOS, aarch64: für diese Version nicht getestet.

## Bekannte Einschränkungen
- LPAC ist eingebaut, aber ausgeschaltet.
- Keine Sicherheitsgarantie; siehe SECURITY_AUDIT_2.1.2_FINAL.md.
```

## 12. Kurze GitHub-Description

```
PDF Editor 2.1.2 – Sicherheitskorrekturen (Entwurf, nicht freigegeben):
Textgruppierung mit Ressourcengrenzen, CVE-2026-82035 vollständig erkannt,
Aktionsketten, Windows-11-Dienststart, Linux-Sandbox noexec/W^X-Proben.
Windows: 936/936 Prüfungen bestanden. Linux/NixOS/aarch64 ungetestet.
```

## 13. Geänderte Dateien (Commit `b90f521` gegenüber 2.0.2; A = neu, M = geändert, D = gelöscht)

**Produktcode:** M `boxes.py`, `build.py`, `client.py`, `clipimg.py`, `cve_check.py`, `dialogs.py`, `dllguard.py`, `engine.py`, `fonts.py`, `limits.py`, `pdf_editor.py`, `pdf_service.py`, `protectedview.py`, `protocol.py`, `sandbox.py`, `security.py`, `service.py`, `textblocks.py`, `textengine.py`, `update_check.py`, `tools/build_pymupdf.py` · A `build_linux.py`, `enginelock.py`, `linuxgui.py`, `linuxpaths.py`, `seccompbpf.py`, `tools/seccomp_trace.py`

**Build, Packaging, Daten:** M `engine-build.lock.json`, `cve_review.json`, `engine-dist/pymupdf-1.28.2-cp314-abi3-win_amd64.whl` · A `flake.nix`, `flake.lock`, `nix/linux-pfade.py`, `nix/module.nix`, `packaging/apparmor/pdf-editor-dienst`, `packaging/linux/*`, `packaging/systemd/*`, `patches/PDFED-002-freetype-ulabs.patch`, `patches/PDFED-003-text-span-growth.patch`, `requirements-build-linux.txt`, `requirements-linux.txt`, `.github/workflows/linux-nix.yml` · D `engine-dist/msvc-runtime/*` (4 Dateien)

**Tests:** M `architecture_test`, `deps_test`, `fake_service`, `function_test`, `hardening_test`, `harfbuzz_test`, `pages_test`, `qt_test`, `reboot_resistance_test`, `redaction_test`, `review_test`, `run_all`, `security_test`, `streams_test`, `testsupport`, `textinline_test`, `update_check_test` · A `cve_82035_test`, `linux_sandbox_test`, `malicious_pdf_test`, `nixos_vm_test`, `sandbox_escape_probe`, `textblocks_perf_test`, `v210_text_test`, `v212_test`, `wx_test`, `data/textblocks_ref_210.py`

**Dokumentation:** M `CHANGELOG.md`, `README.md`, `RELEASE_CHECKLIST.md` · A `docs/*_2.1.0|2.1.1|2.1.2.md` (Änderungen, Audit, Fixes, Testergebnisse, CVE-Übersicht, Abhängigkeiten), `docs/LINUX_UNTERSCHIEDE.md`, `docs/SECURITY_LINUX_NIXOS_SANDBOX.md`, `docs/nachweise/2.1.0|2.1.1|2.1.2/*` · D `docs/AENDERUNGEN_1.9.0|1.9.1|1.9.2.md`, `docs/nachweise/2.0.1/…/engine-build.lock.windows-vs2026-auto.json`

Noch nicht committet: `docs/SECURITY_AUDIT_2.1.2_PHASE1.md`, `docs/SECURITY_AUDIT_2.1.2_FINAL.md`.

## 14. Offene Aufgaben

1. Linux-Laufzeittests mit dem Stand 2.1.2: `linux_sandbox_test`, `wx_test`, ohne `PDFEDITOR_DEV_OHNE_CGROUP`, auf einem Kern ≥ 6.3 mit cgroup v2 (x86_64 und aarch64).
2. Messung der cgroup-v2-Wirkung am laufenden Dienst (Speicher, CPU, Prozesse, Verhalten bei Überschreitung).
3. NixOS: `nix build`, Installation, Start, `nixos_vm_test`, systemd-Scope und -Socket, Update und Neuinstallation.
4. Linux-Engine mit PDFED-001/-002/-003 bauen, Linux-tar.gz und Nix-Paket auf die Engine-Kommandozeile prüfen.
5. LPAC im echten Dienst testen und über den Standardwert entscheiden.
6. Windows: isolierte VM, Testpläne mit zwei Konten und Virenschutz, Installer, Signatur, Update von 2.1.1.
7. Inhaber: die 16 KI-Bewertungen in `cve_review.json` einzeln bestätigen oder ablehnen; danach `build.py --release` mit vollständiger Online-Prüfung.
8. Werkzeuge aktualisieren (pip 26.3.1, Python 3.14.11, Inno Setup 6.7.4) und neu bauen.
9. Clean-Code-Aufgaben: Aufteilung der grossen Module, Typannotationen, Suche nach Doppelungen, jeweils mit Regressionstests.
10. Dokumente und Checkliste nach den Linux-Tests auf den dann getesteten Stand bringen.
