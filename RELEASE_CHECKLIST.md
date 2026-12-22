# Release-Checkliste PDF Editor

Eine Version darf nur dann «sicherheitsgeprüfter Release» heissen, wenn **jeder** Punkt mit Nachweis abgehakt ist. Nicht prüfbare Punkte werden als offene Voraussetzung eingetragen – nie durch Abschwächen einer Anforderung «erfüllt».

Version: **2.1.2** · Stand 22.12.2026 · Status: **NICHT FREIGEGEBEN**

| # | Kriterium | Nachweis | 2.1.2 |
|---|---|---|---|
| 1 | Keine ungeklärten kritischen Sicherheitslücken | `docs/SECURITY_AUDIT_2.1.2.md` | ☑ (keine gefunden) |
| 2 | Keine ungeklärten hohen Sicherheitslücken | `SECURITY_AUDIT_2.1.2.md`, `docs/CVE_UEBERSICHT_2.1.2.md` | ☐ B1, B2, B4, B5 im Code behoben und unter Windows getestet; hohe CVE-Einträge mit KI-Bewertung → Bestätigung durch Inhaber offen |
| 3 | Inhaber hat alle KI-Bewertungen in `cve_review.json` bestätigt (`owner_confirmed`) | `cve_check.py --release` ohne Problem «KI-gestützte …» | ☐ (16 Einträge offen, einzeln nachgeprüft in `CVE_UEBERSICHT_2.1.2.md`) |
| 4 | Vollständige Online-CVE-Prüfung (pypi.org + api.osv.dev), Python ≥ 3.14.10 | `build.py --release`, `output/cve-report.json` «complete: true, blocked: false» | ☐ (22.12.: Quellen erreichbar, blockiert nur durch Punkt 3) |
| 5 | CVE-2026-82035 behandelt: keine Engine-Kommandozeile (`pymupdf`/`fitz` `__main__` als .py/.pyc/.pyo, auch im Modul-Archiv) im fertigen Programm | `verify_bundle`, Dienstprüfung, `cve_82035_test`, `docs/nachweise/2.1.2/cve-2026-82035-windows-artefakt.txt` | ☑ Windows-Build · ☐ Linux-Paket · ☐ NixOS |
| 6 | W^X unter Linux: alle Proben bestanden (ab 2.1.2 inkl. `/proc/self/mem`, `/dev/zero` mit PROT_EXEC) – mit **und** ohne MDWE | `wx_test`, innere Prüfungen des Dienstes | ☐ x86_64 (für 2.1.2 nicht ausgeführt) · ☐ aarch64 |
| 7 | Windows-Build mit gehärteter Engine, Selbsttest bestanden (inkl. CPU-Grenze, `image_load`) | `docs/nachweise/2.1.2/windows-build-selbsttest-2026-12-22.txt` | ☑ (ohne Installer; 30 innere + 36 äussere Prüfungen) |
| 8 | `tests\run_all.py` unter Windows mit gehärteter Engine: alle bestanden | `docs/nachweise/2.1.2/run_all-windows11-2026-12-22.log` | ☑ 936/936, 12 übersprungen (Gründe in `SECURITY_TEST_RESULTS_2.1.2.md`) |
| 9 | Funktionierende Prozessisolation Windows (Konten A und B, Virenschutz) | Testplan W-SBX, W-JOB, W-MIT, W-DLL | ☐ |
| 10 | Linux: Sandbox live, **cgroup v2 am echten Dienst** (ohne `PDFEDITOR_DEV_OHNE_CGROUP`) | `linux_sandbox_test` ohne übersprungene Prüfung | ☐ (für 2.1.2 nicht ausgeführt) |
| 11 | NixOS: `nix build`, installiertes Paket startet, `nixos_vm_test` + `run_all` in `nix develop`, systemd-Socket, Update/Neuinstallation | Protokoll der NixOS-VM | ☐ (nicht durchgeführt) |
| 12 | Keine unerklärten Netzwerkverbindungen | Testplan W-NET; Linux: `linux_sandbox_test` | ☐ Linux (2.1.2 nicht ausgeführt) / ☐ Windows (automatisch `security_test` F ☑, Testplan offen) |
| 13 | Kontrollierte Bibliotheks-Ladevorgänge | Testplan W-DLL; Linux-Positivliste | ☐ Linux / ☐ Windows (automatisch `dll_test` ☑, Testplan offen) |
| 14 | Vollständig begrenzte PDF-Verarbeitung, manipulierte PDFs | `streams_test`, `v202_test`, `malicious_pdf_test`, `textblocks_perf_test` | ☐ Linux / ☑ Windows |
| 15 | Echte und überprüfbare Schwärzung | `redaction_test`, `textredact_test`, `review_test` | ☐ Linux / ☑ Windows |
| 16 | Sichere Speicherung | `streams_test`, Testplan W-SAVE | ☐ Linux / ☐ Windows (automatisch ☑, Testplan offen) |
| 17 | Geschützte Ansicht, aktive Inhalte inkl. Ketten | `v202_test` F, `malicious_pdf_test` A, `v212_test` A | ☐ Linux / ☑ Windows |
| 18 | Neue Funktionen ohne Regression (Tabstopps, Schrift, Direkteingabe, leere Felder, PDFED-002, Text unter Feldern) | `v210_text_test`, `editing_regression_test`, `textinline_test` | ☐ Linux / ☑ Windows |
| 19 | Installation, Update von 2.1.1, Deinstallation (inkl. still) | Testplan W-INST | ☐ |
| 20 | Code-Signatur (EXE, Dienst, Setup, Deinstallation) | `build.py --release` | ☐ |
| 21 | SBOM des Release-Builds erzeugt und abgelegt | `output/PDF-Editor-<v>-sbom.cdx.json` | ☐ (nur für den Testbau ohne Installer erzeugt) |
| 22 | Dokumentation = getesteter Stand | `docs/*_2.1.2.md`, `CHANGELOG.md` | ☑ |
| 23 | Keine Sicherheitsgarantie, kein Gleichwertigkeitsanspruch in Texten | Durchsicht | ☑ |

Die zehn verbindlichen Kriterien des Auftrags 2.1.2 (Abschnitt 9) sind zusätzlich einzeln bewertet in `docs/SECURITY_TEST_RESULTS_2.1.2.md` §5 – Ergebnis ebenfalls NICHT FREIGEGEBEN.

Optional vor dem nächsten Release (Risiko senken): Umstieg auf eine korrigierte PyMuPDF-Version (2.x); LPAC nach W-LPAC einschalten; PySide6 6.12.1; Engine ohne XPS/SVG/CBZ-Leser; `hb-subset*.cc` aus dem Engine-Bau entfernen; schrittweise Aufteilung von `sandbox.py`/`engine.py`/`pdf_editor.py` (Vorschlag in `SECURITY_AUDIT_2.1.1.md` §3).
