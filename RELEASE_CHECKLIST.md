# Release-Checkliste PDF Editor

Eine Version darf nur dann «sicherheitsgeprüfter Release» heissen, wenn **jeder** Punkt mit Nachweis abgehakt ist. Nicht prüfbare Punkte werden als offene Voraussetzung eingetragen – nie durch Abschwächen einer Anforderung «erfüllt».

Version: **2.0.2** · Stand 08.12.2026 · Status: **NICHT FREIGEGEBEN**

| # | Kriterium | Nachweis | 2.0.2 |
|---|---|---|---|
| 1 | Keine ungeklärten kritischen Sicherheitslücken | `SECURITY_AUDIT.md` §5 | ☑ (keine) |
| 2 | Keine ungeklärten hohen Sicherheitslücken | `SECURITY_AUDIT.md`, `CVE_REVIEW.md` | ☐ hohe CVE-Einträge mit KI-Ausnahme → Bestätigung durch Inhaber offen |
| 3 | Inhaber hat alle KI-Bewertungen in `cve_review.json` bestätigt (`owner_confirmed`) | `cve_check.py --release` ohne Problem «KI-gestützte …» | ☐ |
| 4 | Vollständige Online-CVE-Prüfung (pypi.org + api.osv.dev), Python ≥ 3.14.10 | `build.py --release`, `output/cve-report.json` «complete: true, blocked: false» | ☐ |
| 5 | Windows-Build mit gehärteter Engine, Selbsttest bestanden (inkl. CPU-Grenze, `image_load`) | `build-windows.log` | ☐ |
| 6 | `tests\run_all.py` unter Windows mit gehärteter Engine: alle bestanden | Protokoll | ☐ |
| 7 | Funktionierende Prozessisolation (Konten A und B, Virenschutz) | Testplan W-SBX, W-JOB, W-MIT, W-DLL | ☐ |
| 8 | Keine unerklärten Netzwerkverbindungen | Testplan W-NET | ☐ (Linux ☑) |
| 9 | Kontrollierte DLL-Ladevorgänge | Testplan W-DLL, Positivlisten | ☐ |
| 10 | Vollständig begrenzte PDF-Verarbeitung | Tests `streams_test`, `v202_test` A | ☑ Linux (O10 offen: nicht genutzte Leser) |
| 11 | Echte und überprüfbare Schwärzung | `redaction_test`, `textredact_test`, `review_test`, `v202_test` E2 | ☑ Linux (Grenze OCR dokumentiert) |
| 12 | Sichere Speicherung | `streams_test`, `v202_test` B; Testplan W-SAVE | ☑ Linux / ☐ Windows |
| 13 | Geschützte Ansicht | `v202_test` F; Testplan W-PV | ☑ Linux / ☐ Windows |
| 14 | Korrekte Fehlerbehandlung | `architecture_test`, `security_test` | ☑ Linux |
| 15 | Installation, Update, Deinstallation (inkl. still) | Testplan W-INST | ☐ |
| 16 | Code-Signatur (EXE, Dienst, Setup, Deinstallation) | `build.py --release` | ☐ |
| 17 | SBOM des Release-Builds erzeugt und abgelegt | `output/PDF-Editor-<v>-sbom.cdx.json` | ☐ (2.0.2: nur abgeleitete SBOM) |
| 18 | Dokumentation aktualisiert (SECURITY_*, CHANGELOG, DOKUMENTATION) | diese Dateien | ☑ |
| 19 | Keine Sicherheitsgarantie, kein Gleichwertigkeitsanspruch in Texten | Durchsicht | ☑ |

Optional vor dem nächsten Release (Risiko senken): LPAC nach W-LPAC einschalten; PySide6 6.12.1; Engine ohne XPS/SVG/CBZ-Leser; `hb-subset*.cc` aus dem Engine-Bau entfernen.
