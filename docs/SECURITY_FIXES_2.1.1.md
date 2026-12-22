# Sicherheitskorrekturen PDF Editor 2.1.1

Stand 22.12.2026 · Details und Begründungen: `docs/SECURITY_AUDIT_2.1.1.md` · Tests: `docs/SECURITY_TEST_RESULTS_2.1.1.md`

| # | Korrektur | Dateien | Plattform | Test | Status |
|---|---|---|---|---|---|
| A1 | **W^X ohne MDWE gleichwertig:** seccomp verweigert jedes `PROT_EXEC` bei `mprotect`/`pkey_mprotect` und anonymes ausführbares `mmap` (zusätzlich zu «nie W+X zugleich»). aarch64: nur `R\|X\|BTI` und nur bei bestätigtem MDWE. Ehrliche Meldung ohne MDWE, vier Pflichtproben im fertigen Dienst (RWX, RW→RX `mprotect`, RW→RX `pkey_mprotect`, anonym RX); fehlgeschlagene Probe ⇒ keine PDF-Verarbeitung. Anderer Fehler als EINVAL bei `PR_SET_MDWE` ⇒ Dienst startet nicht. | `seccompbpf.py`, `sandbox.py` | Linux | `wx_test` | behoben, getestet (x86_64) |
| A2 | **Aktions-Ketten vollständig:** `/Next` als Wörterbuch, Array und Verweis, verschachtelt und im Kreis – Erkennung (`active_content`) und Entfernen (`remove_active_content`) bewerten die ganze Kette; Grenze 256 Glieder/Tiefe 64, darüber «unbekannt». | `engine.py` | alle | `malicious_pdf_test` A | behoben, getestet (Linux) |
| A3 | **CVE-2026-82035:** Engine-Kommandozeile `pymupdf/__main__.py` nicht mehr im Programm (PyInstaller-Ausschluss, `prune`, `verify_bundle`, Nix `postInstall` + Prüfung, Pflichtprüfung im Dienst). | `build.py`, `flake.nix`, `service.py`, `cve_review.json` | alle | `cve_82035_test` | behoben, getestet (Linux); Windows-Build offen |
| A4 | **Textgruppierung linear statt quadratisch**, gleiche Ergebnisse; `MAX_SPANS` 100'000; unsinnige Masse übergangen. | `textblocks.py` | alle | `textblocks_perf_test` | behoben, getestet |
| A5 | **Seiteninformation robust** bei Riesenblöcken (`MAX_BLOCK_SPANS`). | `service.py`, `textblocks.py` | alle | `malicious_pdf_test` | behoben, getestet |
| A6 | **Keine unbestätigten KI-Bewertungen:** 52 Einträge als `ai_assessed` markiert; PyPI-Ausnahmen brauchen ebenfalls `owner_confirmed`. `--release` blockiert bis zur Bestätigung durch den Inhaber. | `cve_review.json`, `cve_check.py` | Bau | `cve_82035_test`, `deps_test` | behoben; **Bestätigung offen** |
| A7 | Seitentext unter eigenem Textfeld wieder bearbeitbar. | `textblocks.py`, `service.py` | alle | `v210_text_test` T6 | behoben, getestet |

Nicht geändert (ausdrücklich): Windows-Sandbox (AppContainer/LPAC, Token, Job-Objekt, Mitigations, DLL-Positivliste), Dateizugriff über Handles, Netzwerksperren, bestehende Prüfungen. Keine Prüfung wurde abgeschwächt; Testdaten (Prüfdatum in `deps_test`/`qt_test`) wurden nur an das neue Prüfdatum der CVE-Liste angepasst.

## Wie der Inhaber die KI-Bewertungen bestätigt

1. `python cve_check.py --release` ausführen (mit Internet). Die Liste «KI-gestützte Bewertungen ohne Bestätigung» zeigt alle offenen Einträge.
2. Jeden Eintrag in `cve_review.json` lesen (Begründung `reachability`/`exception.evidence`). Nur wenn er stimmt: am Eintrag `"owner_confirmed": "JJJJ-MM-TT"` ergänzen. Sonst Eintrag korrigieren oder Abhängigkeit aktualisieren.
3. Erneut `cve_check.py --release` – Ergebnis muss «vollständig: JA» und nicht blockiert sein.
