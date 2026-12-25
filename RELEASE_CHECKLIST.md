# Release-Checkliste PDF Editor

Eine Version darf nur dann «sicherheitsgeprüfter Release» heissen, wenn **jeder** Punkt mit Nachweis abgehakt ist. Nicht prüfbare Punkte werden als offene Voraussetzung eingetragen – nie durch Abschwächen einer Anforderung «erfüllt».

Version: **2.2.0 (Vorabversion)** · Stand 24.12.2026 · Status: **NICHT FREIGEGEBEN**

| # | Kriterium | Nachweis | 2.2.0 |
|---|---|---|---|
| 1 | Keine ungeklärten kritischen Sicherheitslücken | `docs/SECURITY_AUDIT_2.1.2.md` | ☐ für 2.2.0 nicht erneut geprüft (Stand 2.1.2: keine gefunden) |
| 2 | Keine ungeklärten hohen Sicherheitslücken | `SECURITY_AUDIT_2.1.2.md`, `docs/CVE_UEBERSICHT_2.1.2.md` | ☐ offen (Stand 2.1.2: B1, B2, B4, B5 behoben; hohe CVE-Einträge mit KI-Bewertung → Bestätigung durch Inhaber offen) |
| 3 | Inhaber hat alle KI-Bewertungen in `cve_review.json` bestätigt (`owner_confirmed`) | `cve_check.py --release` ohne Problem «KI-gestützte …» | ☐ offen – Bestätigung (`owner_confirmed`) ist **nicht** gesetzt und wird nur vom Inhaber gesetzt |
| 4 | Vollständige Online-CVE-Prüfung (pypi.org + api.osv.dev), Python ≥ 3.14.10 | `build.py --release`, `output/cve-report.json` «complete: true, blocked: false» | ☐ für 2.2.0 nicht ausgeführt |
| 5 | CVE-2026-82035 behandelt: keine Engine-Kommandozeile (`pymupdf`/`fitz` `__main__` als .py/.pyc/.pyo, auch im Modul-Archiv) im fertigen Programm | `verify_bundle`, Dienstprüfung, `cve_82035_test`, `docs/nachweise/2.1.2/cve-2026-82035-windows-artefakt.txt` | ☐ für 2.2.0 nicht erneut nachgewiesen (`cve_82035_test` im Gesamtlauf ☑) |
| 6 | W^X unter Linux: alle Proben bestanden (ab 2.1.2 inkl. `/proc/self/mem`, `/dev/zero` mit PROT_EXEC) – mit **und** ohne MDWE | `wx_test`, innere Prüfungen des Dienstes | ☐ x86_64 · ☐ aarch64 (für 2.2.0 nicht ausgeführt) |
| 7 | Windows-Build mit gehärteter Engine, Selbsttest bestanden (inkl. CPU-Grenze, `image_load`) | `docs/nachweise/2.1.2/windows-build-selbsttest-2026-12-22.txt` | ☑ Build 24.12.2026 mit `build.bat`: Sandbox-Selbsttest 30 innere + 36 äussere Prüfungen bestanden, MuPDF 1.28.7 · ☐ Setup nicht signiert, Installation nicht getestet |
| 8 | `tests\run_all.py` unter Windows mit gehärteter Engine: alle bestanden | `docs/nachweise/2.1.2/run_all-windows11-2026-12-22.log` | ☑ 6064/6064, 15 übersprungen, gehärtete Engine (MuPDF 1.28.7), Windows 11, Qt «offscreen» – `docs/nachweise/2.2.0/run_all-windows11-2026-12-25-nach-bildkorrekturen.log` (frühere Läufe: 5974/5974 `run_all-windows11-2026-12-24.log`, 6029/6029 `run_all-windows11-2026-12-24-nach-textkorrekturen.log`) |
| 9 | Funktionierende Prozessisolation Windows (Konten A und B, Virenschutz) | Testplan W-SBX, W-JOB, W-MIT, W-DLL | ☐ offen |
| 10 | Linux: Sandbox live, **cgroup v2 am echten Dienst** (ohne `PDFEDITOR_DEV_OHNE_CGROUP`) | `linux_sandbox_test` ohne übersprungene Prüfung | ☐ (für 2.2.0 nicht ausgeführt) |
| 11 | NixOS: `nix build`, installiertes Paket startet, `nixos_vm_test` + `run_all` in `nix develop`, systemd-Socket, Update/Neuinstallation | Protokoll der NixOS-VM | ☐ (nicht durchgeführt) |
| 12 | Keine unerklärten Netzwerkverbindungen | Testplan W-NET; Linux: `linux_sandbox_test` | ☐ Linux / ☐ Windows (automatisch `security_test` F ☑ im Gesamtlauf, Testplan offen) |
| 13 | Kontrollierte Bibliotheks-Ladevorgänge | Testplan W-DLL; Linux-Positivliste | ☐ Linux / ☐ Windows (automatisch `dll_test` ☑ im Gesamtlauf, Testplan offen) |
| 14 | Vollständig begrenzte PDF-Verarbeitung, manipulierte PDFs | `streams_test`, `v202_test`, `malicious_pdf_test`, `textblocks_perf_test` | ☐ Linux / ☑ Windows (Gesamtlauf 24.12.2026) |
| 15 | Echte und überprüfbare Schwärzung | `redaction_test`, `textredact_test`, `review_test` | ☐ Linux / ☑ Windows (Gesamtlauf 24.12.2026) |
| 16 | Sichere Speicherung | `streams_test`, Testplan W-SAVE | ☐ Linux / ☐ Windows (automatisch ☑ im Gesamtlauf, Testplan offen) |
| 17 | Geschützte Ansicht, aktive Inhalte inkl. Ketten | `v202_test` F, `malicious_pdf_test` A, `v212_test` A | ☐ Linux / ☑ Windows (Gesamtlauf 24.12.2026) |
| 18 | Neue Funktionen ohne Regression (Tabstopps, Schrift, Direkteingabe, leere Felder, PDFED-002, Text unter Feldern) | `v210_text_test`, `editing_regression_test`, `textinline_test` | ☐ Linux / ☑ Windows (Gesamtlauf 24.12.2026, inkl. `textinline_test`, `vorabversion_test`, `schrift_textfeld_test`, `ntext_umbruch_test`, `bild_bereinigen_test`) |
| 19 | Installation, Update von 2.1.1, Deinstallation (inkl. still) | Testplan W-INST | ☐ offen (Installation von Hand nicht getestet) |
| 20 | Code-Signatur (EXE, Dienst, Setup, Deinstallation) | `build.py --release` | ☐ offen – Setup **nicht signiert** |
| 21 | SBOM des Release-Builds erzeugt und abgelegt | `output/PDF-Editor-<v>-sbom.cdx.json` | ☐ (nur für den Testbau erzeugt) |
| 22 | Dokumentation = getesteter Stand | `docs/*_2.1.2.md`, `CHANGELOG.md` | ☑ README, CHANGELOG, `docs/RELEASE_NOTES_2.2.0.md` auf dem Stand 24.12.2026 |
| 23 | Keine Sicherheitsgarantie, kein Gleichwertigkeitsanspruch in Texten | Durchsicht | ☑ Durchsicht der Release Notes 2.2.0 |

Die zehn verbindlichen Kriterien des Auftrags 2.1.2 (Abschnitt 9) sind zusätzlich einzeln bewertet in `docs/SECURITY_TEST_RESULTS_2.1.2.md` §5 – Ergebnis ebenfalls NICHT FREIGEGEBEN. Für 2.2.0 (Vorabversion) wurde keine neue Sicherheitsbewertung durchgeführt; Einträge «☐» sind offen, nicht «erfüllt».

Optional vor dem nächsten Release (Risiko senken): Umstieg auf eine korrigierte PyMuPDF-Version (2.x); LPAC nach W-LPAC einschalten; PySide6 6.12.1; Engine ohne XPS/SVG/CBZ-Leser; `hb-subset*.cc` aus dem Engine-Bau entfernen; schrittweise Aufteilung von `sandbox.py`/`engine.py`/`pdf_editor.py` (Vorschlag in `SECURITY_AUDIT_2.1.1.md` §3).
