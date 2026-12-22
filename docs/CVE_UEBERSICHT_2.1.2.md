# CVE-Übersicht PDF Editor 2.1.2

Stand **22.12.2026** · Werkzeug: `cve_check.py --release` mit `cve_review.json` · Protokoll: `docs/nachweise/2.1.2/cve-check-release-2026-12-22.txt`

## Abfragen (tatsächlich durchgeführt)

| Quelle | Ergebnis |
|---|---|
| pypi.org (Feld `vulnerabilities`, Daten aus OSV) | **abgefragt**, 12 Pakete |
| api.osv.dev (Abfrage per Commit, native Bestandteile mit bekanntem Commit) | **abgefragt** («online: ja»). In 2.1.1 war die Quelle nicht erreichbar |
| GitHub Security Advisories | **nicht einzeln abgefragt.** Für PyPI-Pakete und die per Commit abgefragten Bibliotheken enthält OSV die GHSA-Einträge; eine eigene GHSA-Abfrage gibt es in `cve_check.py` nicht |
| Hersteller-Hinweise (Qt, Artifex, Python) | nur über die Einträge in `cve_review.json`; in dieser Sitzung **nicht neu gelesen** |

`cve_check.py` meldet «vollständig: NEIN». Der einzige Grund sind die 16 unbestätigten KI-Bewertungen weiter unten. Es gibt keine neuen Funde ohne Eintrag und keine fehlgeschlagene Abfrage.

## Ergebnis (aus dem Protokoll)

| Status | Einträge |
|---|---|
| behoben (Korrektur-Commit im gebauten Stand nachgewiesen) | CVE-2026-38076 jbig2dec 0.20 (Commit `cc37d0931aa7` ist Vorfahr des Build-Commits; in dieser Sitzung zusätzlich mit `git merge-base --is-ancestor` im Bauordner bestätigt) |
| nicht erreichbar (begründet) | OSV-2026-962 HarfBuzz (Subsetter), CVE-2026-6192 OpenJPEG (Encoder) |
| Ausnahme (begründet, mit Ablaufdatum) | CVE-2026-107080, WS-2026-0126 (openjpeg); CVE-2026-113679/-113680 (harfbuzz, qt-harfbuzz); CVE-2026-76844/-85091 (zlib, qt-zlib); CVE-2026-82035 (pymupdf); CVE-2026-118968, CVE-2026-116337, CVE-2026-15037 (qt) |
| **Problem** | 16 KI-gestützte Bewertungen ohne `owner_confirmed` |

**Ergebnis: RELEASE BLOCKIERT.** Die KI-Bewertungen wurden **nicht** automatisch bestätigt. Das darf nur der Inhaber.

## Einzelprüfung der offenen KI-Bewertungen (technischer Nachweis in dieser Sitzung)

Geprüft am Quellstand, aus dem die Windows-Engine am 22.12.2026 tatsächlich gebaut wurde (MuPDF `7f219ad8`, Bauordner von `tools/build_pymupdf.py`). «Bestätigt (Inhaber)» bleibt bei allen offen.

| Kennung | Bestandteil | Aussage der Bewertung | Nachprüfung | Ergebnis |
|---|---|---|---|---|
| CVE-2026-85091, CVE-2026-76844 | zlib 1.3.2 (MuPDF) | gz*-Dateischnittstelle nicht verwendet | `Makelists` (`ZLIB_SRC`) und `platform/win32/libthirdparty.vcxproj` übersetzen nur adler32, compress, crc32, deflate, inffast, inflate, inftrees, trees, uncompr und zutil. **gzlib/gzread/gzwrite/gzclose werden nicht übersetzt.** In `source/` und `include/` gibt es keinen gz*-Aufruf | stimmt, Code nicht vorhanden |
| CVE-2026-85091, CVE-2026-76844 | qt-zlib 1.3.2 | gz* in Qt nicht erreichbar | Der Qt-Quellstand liegt hier nicht vor; das Programm verwendet nur QtCore/QtGui/QtWidgets und keine gz*-API | **nicht nachprüfbar** in dieser Sitzung |
| CVE-2026-113679, CVE-2026-113680 | HarfBuzz 13.1.1 (MuPDF) | WebAssembly-Shaper nicht übersetzt | `libharfbuzz.vcxproj` enthält 70 `.cc`-Dateien, **keine** `hb-wasm*`; `HB_HAS_WASM` ist nirgends gesetzt (`Makelists`, vcxproj) | stimmt, Code nicht vorhanden |
| CVE-2026-113679, CVE-2026-113680 | qt-harfbuzz 14.6.0 | wie oben | Qt-Quellstand nicht vorhanden | **nicht nachprüfbar** |
| OSV-2026-962 | HarfBuzz 13.1.1 | Subsetter übersetzt, aber nie aufgerufen | `hb-subset*.cc` wird übersetzt (u. a. `hb-subset-instancer-iup.cc`). `grep hb_subset` in MuPDF `source/` und `include/`: **kein Treffer** | stimmt, nicht erreichbar |
| CVE-2026-107080, CVE-2026-6192 | OpenJPEG 2.5.4 | nur Encoder betroffen, nie benutzt | `opj_encode`/`opj_start_compress` stehen nur in `source/fitz/encode-jpx.c`. `engine.py`/`service.py` verwenden keine JPX-Ausgabe, und keine Dienst-Operation lässt ein Ausgabeformat JPX zu | stimmt |
| WS-2026-0126 | OpenJPEG 2.5.4 | Bounds-Check im gebauten Stand vorhanden | in dieser Sitzung **nicht** erneut am Code nachgesehen | offen |
| CVE-2026-82035 | PyMuPDF 1.28.2 | `pymupdf/__main__.py` nicht im Programm | Erkennung korrigiert (B2 in `SECURITY_AUDIT_2.1.2.md`), `cve_82035_test` 27/27. Fertiges Windows-Programm: siehe `SECURITY_TEST_RESULTS_2.1.2.md`. Linux-Paket und NixOS **nicht gebaut** | Windows: siehe Testergebnisse; Linux/NixOS offen |
| CVE-2026-118968, CVE-2026-116337, CVE-2026-15037 | Qt 6.11.3 (Multimedia, Network, XML) | Module nicht im Programm | `build.py verify_bundle()` prüft das beim Bau; `qt_test` bestanden | durch Bau und Test belegt (Windows) |

## Was der Inhaber tun muss

1. Jede Zeile oben lesen. Wo «stimmt» steht und der Inhaber zustimmt: am Eintrag in `cve_review.json` `"owner_confirmed": "JJJJ-MM-TT"` ergänzen.
2. Bei «nicht nachprüfbar» oder «offen»: selbst nachprüfen (Qt-Quellen 6.11.3, OpenJPEG-Code) oder die Abhängigkeit aktualisieren.
3. `python cve_check.py --release` erneut ausführen. Das Ergebnis muss «vollständig: JA» und nicht blockiert sein.
