# CVE-Bericht PDF Editor 2.0.2

Stand 08.12.2026 · Grundlage: `cve_review.json` (reviewed 2026-12-08), Windows-Engine-Lock 2.0.1, Online-Abfrage pypi.org (erfolgreich) und api.osv.dev (**aus der Prüfumgebung nicht erreichbar**). Maschinenlesbar: `docs/nachweise/2.0.2/cve-report-2.0.2.json`. Ergebnis: **UNVOLLSTÄNDIG** (OSV fehlt) – ein Release verlangt `build.py --release` mit vollständiger Online-Prüfung.

**Wichtig (Auftrag §12):** Alle Bewertungen «nicht erreichbar»/«Ausnahme» in dieser Liste sind **KI-gestützt**. Sie ersetzen keine menschliche Entscheidung. Ab 2.0.2 blockiert `cve_check.py --release`, bis der Inhaber jeden Eintrag durchgesehen und mit `"owner_confirmed": "JJJJ-MM-TT"` (am Eintrag oder an der Ausnahme) bestätigt hat.

## 1. Befunde für die eingebauten Versionen

| Kennung | Bestandteil | Version | Schwere | Status | Begründung (Kurz) | Bestätigung Inhaber |
|---|---|---|---|---|---|---|
| OSV-2026-962 | HarfBuzz (MuPDF) | 13.1.1 | mittel | nicht erreichbar | Subsetter-Code übersetzt, MuPDF ruft nur `hb_shape`/`hb_buffer_*` auf, kein `hb_subset*`; keine Python-Bindung (Nachweis `docs/nachweise/2.0.2/harfbuzz-osv-2026-962.txt`); Korrektur ab 14.4.0 | **offen** |
| CVE-2026-113679 | HarfBuzz (MuPDF und Qt) | 13.1.1 / 14.6.0 | hoch | Ausnahme | experimenteller WebAssembly-Shaper nicht übersetzt | **offen** |
| CVE-2026-113680 | HarfBuzz (MuPDF und Qt) | 13.1.1 / 14.6.0 | unbekannt | Ausnahme | wie oben | **offen** |
| CVE-2026-107080 | OpenJPEG | 2.5.4 | unbekannt | Ausnahme | betrifft den Encoder-Pfad (siehe `cve_review.json`) | **offen** |
| WS-2026-0126 | OpenJPEG | 2.5.4 | unbekannt | Ausnahme | Code-Prüfung: Schreibzugriffe auf `tp_index` im gebauten Stand begrenzt (siehe `cve_review.json`) | **offen** |
| CVE-2026-6192 | OpenJPEG | 2.5.4 | niedrig | nicht erreichbar | Encoder, im Programm nicht verwendet | – (nicht als KI markiert) |
| CVE-2026-38076 | jbig2dec | 0.20 | hoch | behoben | Korrektur-Commit per merge-base nachgewiesen | – |
| CVE-2026-85091 | zlib (Engine und Qt) | 1.3.2 | hoch | Ausnahme | Fehler nur in `gzwrite.c`; MuPDF übersetzt `gzwrite.c` nicht (Qt: siehe `cve_review.json`) | **offen** |
| CVE-2026-76844 | zlib (Engine und Qt) | 1.3.2 | unbekannt | Ausnahme | wie oben | **offen** |
| CVE-2026-118968 | Qt Multimedia | 6.11.3 | mittel | Ausnahme | Modul nicht im Programm | **offen** |
| CVE-2026-15037 | Qt XML | 6.11.3 | niedrig | Ausnahme | Modul nicht im Programm | Ausnahme ohne KI-Vermerk |
| CVE-2026-116337 | Qt Network | 6.11.3 | niedrig | Ausnahme | Modul nicht im Programm | Ausnahme ohne KI-Vermerk |

Python-Pakete (pypi.org/OSV, 08.12.2026): PySide6-Essentials 6.11.3, shiboken6 6.11.3, fonttools 4.68.0, pip 26.3, pyinstaller 6.22.3, pyinstaller-hooks-contrib 2026.10, altgraph 0.17.5, pefile 2024.8.26, pywin32-ctypes 0.2.3, setuptools 84.2.1, packaging 26.4 → **keine gemeldeten Lücken**.

## 2. Was der Inhaber tun muss
1. Jeden Eintrag mit «offen» in `cve_review.json` lesen (Begründung, Nachweis, Quellen).
2. Bei Zustimmung `"owner_confirmed": "2026-12-xx"` ergänzen (am Eintrag; bei Ausnahmen alternativ im `exception`-Objekt). Bei Zweifel: nicht bestätigen – dann bleibt der Release gesperrt, bis die Komponente aktualisiert ist.
3. `build.py --release` mit Netzzugang (pypi.org **und** api.osv.dev) und Python ≥ 3.14.10 ausführen.

## 3. Keine CVE ohne Begründung ignoriert
Jeder Befund hat in `cve_review.json` eine technische Begründung (`reachability`/`evidence`) und Quellen; Ausnahmen haben Ablaufdatum (≤ 365 Tage) und CycloneDX-Begründung. Unbekannte OSV-Funde per Commit blockieren automatisch.
