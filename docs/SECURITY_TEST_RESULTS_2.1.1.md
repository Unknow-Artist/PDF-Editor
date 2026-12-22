# Testergebnisse PDF Editor 2.1.1

Stand 22.12.2026. Kennzeichnung: **bestanden** · **fehlgeschlagen** · **übersprungen** (mit Grund) · **nicht durchgeführt**. Übersprungene Tests zählen nie als bestanden.

## Linux (automatisch) – bestanden

Umgebung: Linux x86_64, Kernel 6.18 (mit `PR_SET_MDWE`), Python 3.13, gehärtete Engine 1.28.2 / MuPDF 1.28.7 aus `engine-dist`, `PDFEDITOR_DEV_OHNE_CGROUP=1` (Umgebung hat nur cgroup v1). Protokoll: `docs/nachweise/2.1.1/tests-linux-2026-12-22.log`.

**1'032 Prüfungen bestanden, 0 fehlgeschlagen, 6 übersprungen** (27 Testdateien).

| Bereich | Testdatei | Ergebnis |
|---|---|---|
| W^X: Gegenprobe, alte Regel (Lücke nachgewiesen), nur seccomp (= ohne MDWE), nur MDWE, echter Dienst, simuliertes EINVAL, fail-closed | `wx_test` | 27/27 bestanden |
| CVE-2026-82035: Aufrufpfad, Wheel, Bau, Nix, Dienstprüfung, CVE-Liste | `cve_82035_test` | 20/20 bestanden |
| Textgruppierung: identisch mit 2.1.0, 50'000 Teile in 1,1 s, Obergrenze, unsinnige Masse | `textblocks_perf_test` | 6/6 bestanden |
| 14 manipulierte PDFs gegen den echten Dienst, Aktions-Ketten | `malicious_pdf_test` | 35/35 bestanden |
| Linux-Sandbox (40 Prüfungen innen, 27 aussen, Ausbruchsproben) | `linux_sandbox_test` | bestanden (1 übersprungen, s. u.) |
| Text 2.1.0 + Seitentext unter Feld | `v210_text_test` | 51/51 bestanden |
| alle übrigen (Schwärzung, Ströme, Härtung, Architektur, Funktionen, Qt, CVE-Liste, NixOS-Befunde, …) | 21 Dateien | bestanden |

### Übersprungen (nicht bestanden, nicht durchgeführt)

| Test | Grund |
|---|---|
| cgroup v2 am echten Dienst + Speichergrenze greift | Prüfumgebung ohne cgroup v2 – **auf einem System mit cgroup v2 ohne `PDFEDITOR_DEV_OHNE_CGROUP` ausführen** |
| Windows: exklusiver Handle + Umbenennen über den Handle | nur unter Windows 11 |
| Windows: CPU-Grenze, LPAC im laufenden Dienst | nur unter Windows 11 |
| Windows: ProcessImageLoadPolicy der Oberfläche | nur unter Windows 11 |
| Gegenprobe mit Qt 6.12.0 | Variable nicht gesetzt |
| Echte Windows-DLLs (pefile) | Variable nicht gesetzt |

## Weitere Nachweise

| Prüfung | Ergebnis |
|---|---|
| `nix flake check --no-build` (nixos-25.11) | bestanden (Auswertung, Ableitungen `pdf-editor-2.1.1`, `pymupdf-gehaertet`) |
| `cve_check.py --release` | **Release blockiert** – erwartet: Online-Prüfung unvollständig (api.osv.dev hier gesperrt), KI-Bewertungen unbestätigt. Protokoll `docs/nachweise/2.1.1/cve-check-release-2026-12-22.txt` |

## Nicht durchgeführt (Voraussetzung für den Release)

| Bereich | Was |
|---|---|
| Windows 11 | Installation und Upgrade von 2.1.0, AppContainer/LPAC, CPU/Speicher, DLL-Positivliste, Prozessisolation, Protected View, Netzwerk, Öffnen/Rendering, Textbearbeitung, Speichern/Speichern unter, Schwärzung und Bericht, Anhänge/aktive Inhalte (inkl. neue Ketten-Prüfung), `build.bat` mit `verify_bundle` (Kommandozeile der Engine entfernt) – Anleitung: `tests/run_all.py` und Testpaket Abschnitte 1–11 |
| Linux live | cgroup v2 am echten Dienst (siehe oben), aarch64 (BTI-Ausnahme) |
| NixOS | tatsächlicher `nix build`, Start des installierten Pakets, Dienstisolation (`tests/nixos_vm_test.py` + `run_all` in `nix develop`), Nix-Closure/Bibliothekspins, systemd-Socket-Modus, Update und Neuinstallation |
| CVE | vollständige Online-Abfrage (pypi.org + api.osv.dev) mit `cve_check.py --release` |

Windows-Test von **2.1.0** am 22.12.2026 auf `vpc-pdfTest-01` (Funktionen, Schwärzung, geschützte Ansicht, gespeicherte Unterschrift): bestanden – siehe `docs/AENDERUNGEN_2.1.0.md` Abschnitt 14. Er gilt nicht als Test von 2.1.1.
