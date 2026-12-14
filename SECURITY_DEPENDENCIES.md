# Abhängigkeiten und Lieferkette PDF Editor 2.0.2

Stand 08.12.2026. **2.0.2 ändert keine Abhängigkeit** – nur eigenen Code, Setup-Skript und `cve_review.json`. Grundlage der Versionen: Windows-Build 2.0.1 (`output/PDF-Editor-2.0.1-sbom.cdx.json`, `docs/nachweise/2.0.1/windows-11-26h2/engine-build.lock.windows.json`) und Update-Bericht `output/update-report.json` vom 08.12.2026.

## 1. Laufzeit – Oberfläche (`PDF-Editor.exe`)
| Bestandteil | Version | Festlegung | Neuere Version | Bewertung |
|---|---|---|---|---|
| CPython | 3.14.10 (Windows-Build) | Build-Python | – | Release nur mit ≥ 3.14.10 (cve_check) |
| PySide6-Essentials / shiboken6 (Qt) | 6.11.3 | `requirements.txt` + SHA-256 | **6.12.1** | Qt 6.11.3: offene Lücken nur in nicht enthaltenen Modulen (Ausnahmen, Bestätigung offen). Update auf 6.12.1 empfohlen – nur mit vollem Windows-Test (S2-14) |
| Qt-Bestandteile | libpng 1.6.59, FreeType 2.15.0, HarfBuzz 14.6.0, PCRE2 10.49, zlib 1.3.2, libjpeg-turbo 3.2.0, md4c 0.6.0 … | mit Qt | – | HarfBuzz 14.6.0 von OSV-2026-962 **nicht** betroffen (> 14.3.1) |
| fonttools | 4.68.0 | `requirements.txt` + SHA-256 | 4.69.1 | pypi.org: keine gemeldete Lücke (08.12.2026); Update optional |

## 2. Laufzeit – PDF-Dienst (`PDF-Editor-Dienst.exe`)
| Bestandteil | Version / Commit | Festlegung | Bewertung |
|---|---|---|---|
| PyMuPDF (Bindung) | 1.28.2 | `tools/build_pymupdf.py` (sdist + SHA-256) | 2.2 verfügbar; bewusst 1.28.2 (Schwärzungs-Textposition geprüft, PDFED-001) |
| MuPDF | 1.28.7 (7f219ad8) | Lock | aktuell; CVE-2026-112036 behoben; kein JavaScript, keine Barcodes, Dokumentarten HTML/EPUB/… aus |
| HarfBuzz | 13.1.1 (70b812d8 + HB-ARTIFEX-001) | Lock | **OSV-2026-962**: betroffen, nicht erreichbar (S2-11); Korrektur ab 14.4.0, aber MuPDF 1.28.7 übersetzt `hb-ot-fetch.cc` nicht → kein Update ohne MuPDF-Wechsel |
| FreeType | 2.15.0 | Lock (Override) | aktuell |
| OpenJPEG | 2.5.4 | Lock | Ausnahmen (Bestätigung offen) |
| jbig2dec | 0.20 + cc37d09 | Lock | CVE-2026-38076 per Korrektur-Commit behoben |
| zlib | 1.3.2 | Lock | Ausnahmen (Bestätigung offen) |
| lcms2mt, libjpeg (IJG), Brotli 1.2.1, Gumbo, extract, cmark-gfm | siehe SBOM | Lock | keine offenen Einträge |
| MuJS, zint, zxing-cpp | im Quellbaum | **nicht übersetzt** (Härtung) | – |
| Python-Laufzeit (Dienst) | 3.14.10 | – | – |

## 3. Build-Werkzeuge (nicht im Programm)
| Paket | Version | Neuere | Hinweis |
|---|---|---|---|
| pip | 26.3 | – | `requirements-pip.txt` + SHA-256 |
| pyinstaller / pyinstaller-hooks-contrib | 6.22.3 / 2026.10 | – / 2026.11 | optional |
| altgraph, pefile, pywin32-ctypes, setuptools, packaging | festgelegt + SHA-256 | aktuell | – |
| swig | 4.4.1 | 4.5.1 | bewusst 4.4.1 (4.5 bricht PyMuPDF 1.28.2) |
| libclang, pipcl | 18.1.1, 13 | aktuell | nur Engine-Bau |
| Inno Setup | per winget | – | Setup |

## 4. Lieferketten-Massnahmen (geprüft)
- Alle Python-Pakete mit exakter Version **und** SHA-256 (`--require-hashes`, `--only-binary=:all:`, kein fremder Index) – Test `deps_test`.
- PDF-Engine nicht von PyPI: reproduzierbarer Eigenbau mit festen Commits, Submodul-Overrides, Patches (`patches/`), Lock-Datei mit Wheel-SHA-256; das Programm prüft beim Build, dass genau dieses Wheel gebündelt ist.
- Nicht benötigte Qt-Module, Bildleser-Plugins und Netzwerkmodule werden beim Build entfernt und im Selbsttest geprüft.
- SBOM (CycloneDX) wird bei jedem Build erzeugt; für 2.0.2 liegt eine **abgeleitete** SBOM (Quelltextstand) unter `docs/nachweise/2.0.2/SBOM_2.0.2-quelltextstand.cdx.json` – die gültige SBOM entsteht beim Windows-Build.
- CVE-Prüfung (`cve_check.py`): pypi.org/OSV für Python-Pakete, api.osv.dev per Commit für native Bestandteile; **ab 2.0.2 blockieren KI-Bewertungen den Release bis zur Bestätigung durch den Inhaber**.

## 5. Abgleich Quelltext ↔ ausgelieferte Binärdateien
Im ZIP liegen `dist/` und `output/PDF-Editor-Setup-2.0.1.exe` (Windows-Build 2.0.1). Sie wurden **nicht ausgeführt**. Der Abgleich ist nur über die beim Build erzeugten Listen möglich (`dll-positivliste.json` je Anwendung, `PDF-Editor-2.0.1-dateien.txt`, SBOM) – eine unabhängige Reproduktion des Windows-Builds war hier nicht möglich (**NICHT ÜBERPRÜFBAR**). Diese Binärdateien entsprechen **2.0.1**, nicht 2.0.2; sie sind vor einer Weitergabe durch einen neuen Build zu ersetzen.

## 6. Empfohlene nächste Schritte (nicht umgesetzt, jeweils mit vollständigem Windows-Test)
1. PySide6/shiboken6 6.12.1 (Hashes von pypi.org, `qt_target` in `cve_review.json`, Qt-Ausnahmen neu prüfen).
2. fonttools 4.69.1, pyinstaller-hooks-contrib 2026.11.
3. MuPDF-Wechsel prüfen, sobald eine Version HarfBuzz ≥ 14.4 übersetzt; alternativ `hb-subset*.cc` aus dem Engine-Bau entfernen.
4. Engine ohne XPS/SVG/CBZ/Bild-Leser bauen (O10).
