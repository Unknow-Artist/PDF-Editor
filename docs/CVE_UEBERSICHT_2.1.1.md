# CVE-Übersicht PDF Editor 2.1.1

Stand **22.12.2026** · Werkzeug: `cve_check.py` mit `cve_review.json` (geprüft 22.12.2026) · Protokoll: `docs/nachweise/2.1.1/cve-check-release-2026-12-22.txt`, Bericht `docs/nachweise/2.1.1/cve-report-2026-12-22.json`

> **UNVOLLSTÄNDIG.** api.osv.dev war in der Prüfumgebung nicht erreichbar (Netzwerkfreigabe fehlt); pypi.org wurde abgefragt. `cve_check.py` meldet das korrekt («online: NEIN, vollständig: NEIN») und **blockiert den Release**. Vor einem Release mit Internet erneut ausführen: `python cve_check.py --release`.

## Neu bewertet am 22.12.2026

| Kennung | Bestandteil | Schwere | Betroffen? | Erreichbar? | Behandlung | Bestätigt (Inhaber) |
|---|---|---|---|---|---|---|
| CVE-2026-82035 | PyMuPDF 1.28.2 (`__main__.py`, `extract_objects`) | hoch (7.1) | ja (≤ 1.28.2, Korrektur nur als Commit `b2c8f3a`) | **nein** – nur Kommandozeile, nie aufgerufen, nicht importiert, kein Programmstart im Dienst, Dienst kann nicht schreiben | Kommandozeile ab 2.1.1 aus dem Programm entfernt + Pflichtprüfung; Umstieg auf korrigierte PyMuPDF beim nächsten Engine-Bau (PyPI: 2.2) | **ausstehend** |
| CVE-2026-3029 | PyMuPDF (`embedded_get`) | – | nein (behoben in 1.26.7, im Programm 1.28.2) | – | zusätzlich durch das Entfernen von `__main__.py` gegenstandslos | – |

## Gesamtbild (aus `cve_check.py --release`)

| Status | Einträge |
|---|---|
| Ausnahme (begründet, Ablaufdatum) | 15 Funde in openjpeg, harfbuzz, qt-harfbuzz, zlib, qt-zlib, qt, pymupdf |
| nicht erreichbar (begründet) | OSV-2026-962 (HarfBuzz-Subsetter), CVE-2026-6192 (OpenJPEG-Encoder) |
| behoben (Korrektur-Commit nachgewiesen) | CVE-2026-38076 (jbig2dec) |
| **Problem** | Online-Abfrage per Commit für 12 native Bestandteile fehlgeschlagen; Python 3.13 der Linux-Testumgebung (Release nur mit Python ≥ 3.14.10) |
| **Problem** | 52 KI-gestützte Bewertungen ohne `owner_confirmed` (seit 2.1.1 markiert, vorher fälschlich ohne Bestätigungspflicht) |

**Ergebnis: RELEASE BLOCKIERT** – bis (1) die vollständige Online-Prüfung ohne neue Funde durchläuft und (2) der Inhaber jede KI-Bewertung bestätigt oder korrigiert hat. Keine Abhängigkeit wurde ungeprüft als sicher erklärt; unbekannte Versionen (extract, zint, zxing-cpp) bleiben als «unbekannt» gelistet.
