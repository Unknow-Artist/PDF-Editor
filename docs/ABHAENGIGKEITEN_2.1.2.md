# Abhängigkeiten PDF Editor 2.1.2

Stand 22.12.2026 · Quellen: `engine-build.lock.json`, `requirements*.txt`, `flake.lock`, Protokoll von `cve_check.py --release` (`docs/nachweise/2.1.2/`)

Gegenüber 2.1.1 gibt es **keine neuen Abhängigkeiten und keine Versionswechsel**. Geändert hat sich nur die Windows-Engine: Sie wurde mit derselben MuPDF-/PyMuPDF-Version und zusätzlich mit der Korrektur PDFED-003 neu gebaut.

## PDF-Dienst (isoliert)

| Bestandteil | Version / Stand | Herkunft | Anmerkung |
|---|---|---|---|
| PyMuPDF | 1.28.2 | eigenes Wheel, `tools/build_pymupdf.py` | Windows-Wheel neu gebaut am 22.12.2026, SHA-256 `0539cd70…dd9bd3f` (Lock). Linux-Wheel neu gebaut am 23.12.2026 (`98c75c1d…`). **Ohne** `pymupdf/__main__.py` im Programm (CVE-2026-82035). Die korrigierte PyMuPDF 2.x verlangt Anpassungen und ist ein eigener Schritt |
| MuPDF | 1.28.7 (`7f219ad8`), ohne PDF-JavaScript | Git-Tag + Lock | Patches PDFED-001 (Schwärzungsposition), PDFED-002 (FreeType ULABS), **neu PDFED-003** (lange Textabschnitte linear; Windows- und Linux-Wheel) |
| FreeType | 2.15.0 | MuPDF-Unterbau | PDFED-002 |
| HarfBuzz | 13.1.1 | MuPDF-Unterbau | WASM-Shaper nicht übersetzt, Subsetter nicht aufgerufen (nachgeprüft, `CVE_UEBERSICHT_2.1.2.md`) |
| OpenJPEG | 2.5.4 | MuPDF-Unterbau | Encoder nie benutzt |
| jbig2dec | 0.20 (+ Korrektur `cc37d093`) | MuPDF-Unterbau | |
| zlib | 1.3.2 | MuPDF-Unterbau | gz*-Dateien nicht übersetzt |
| lcms2mt 2.19, libjpeg 10, brotli 1.2.1, gumbo 0.10.1, cmark-gfm 0.29.0.gfm.13, mujs 1.3.8 | laut Lock | MuPDF-Unterbau | mujs: JavaScript abgeschaltet (`FZ_ENABLE_JS 0`). Ohne Versionsangabe in den Quellen: extract, zint, zxing-cpp (zint/zxing-cpp nicht eingebaut) |
| fontTools | 4.68.0 | PyPI (`requirements*.txt`, SHA-256) | nur Subsetting im Dienst |
| Python | Windows-Bau: 3.14.10; Linux-Wheel: 3.13.12 | python.org / nixpkgs | |

### PDFED-003 und die Linux-Engine

**Nachtrag 23.12.2026:** Das Linux-Wheel ist unter NixOS (x86_64) mit PDFED-003 neu gebaut (`nix run 'path:.#engine-bauen'`, `nix/engine-bau.nix`), SHA-256 `98c75c1d…8feff34`. 400'000 Zeichen in einem Textabschnitt: 0,17 s. `build.py` verlangt PDFED-003 jetzt auf allen Plattformen. Das Wheel ist für das Nix-Paket bestimmt: Seine Bibliotheken enthalten Suchpfade in den Nix-Store. Für das `tar.gz` (Ubuntu, Fedora …) ist es nicht getestet.

**Abweichende Versionen im Nix-Paket:** Oberfläche und Python kommen aus nixpkgs 26.11 (`flake.lock`, Commit `1fbe61b5`), nicht aus `requirements-linux.txt`: Python 3.14.10 (wie Windows), Qt 6.12.1 und PySide6 6.12.0 statt 6.11.3, fontTools 4.63.0 statt 4.68.0. Bis 23.12.2026 war es nixpkgs 25.11 mit Qt 6.10.2; dafür galten 30 Einträge aus `cve_review.json`, für 6.12.1 keiner. PyPI meldet für diese Versionen keine Lücken.

Offen vor einem Release:
- `cve_review.json` enthält für Qt 6.12.1 und dessen Drittbibliotheken noch keinen Prüfvermerk (nur für 6.11.3).
- **CVE-2026-124650** (Qt GUI, Stapelüberlauf bei präparierten Farbschriften, CVSS 4.0, nur Absturz; veröffentlicht 14.12.2026) betrifft Qt 6.9.0 bis 6.12.1, also **auch das 6.11.3 des Windows-Programms**, und fehlt im Register. Korrektur in Qt 6.12.2, laut Hinweis des Herstellers noch nicht erschienen. Die Oberfläche lädt keine Schriftdateien (kein `QFontDatabase`/`addApplicationFont`); Schriften aus PDFs verarbeitet nur der isolierte Dienst mit der eigenen Engine.
- Die Oberfläche nutzt FreeType 2.14.3 aus nixpkgs (CVE-2026-95512, CVE-2026-50811 dort offen bzw. nicht nachgewiesen behoben). Betroffen wären nur auf dem System installierte Schriften; die Engine im Dienst hat 2.15.0.

## Oberfläche (ohne PDF-Engine)

| Bestandteil | Version | Anmerkung |
|---|---|---|
| PySide6-Essentials / Shiboken6 / Qt | 6.11.3 | Qt Network, XML und Multimedia sind nicht im Programm (`build.py` prune/verify_bundle) |
| Qt-Unterbau | qt-freetype 2.15.0, qt-harfbuzz 14.6.0, qt-libpng 1.6.59, qt-libjpeg-turbo 3.2.0, qt-zlib 1.3.2, qt-pcre2 10.49, qt-sqlite 3.54.0, qt-md4c 0.6.0, qt-double-conversion 3.4.0, qt-tinycbor 7.0, qt-emoji-segmenter 0.4.0 | aus `qt_attribution.json` von Qt 6.11.3 |
| Python-Laufzeit | 3.14.10 (zlib-ng 1.3.1, expat 2.9.0) | |

## Nur beim Bauen (nicht im Programm)

`build.py`, `build_linux.py`, `cve_check.py`, `update_check.py`, `tools/*`, PyInstaller, Inno Setup 6, Visual Studio 2026 (Engine-Bau), Nix (`flake.lock`).

## Nur für die Tests

python-build-standalone 3.13 in WSL war für die Linux-Laufzeittests vorgesehen, wurde aber **nicht installiert** (siehe Testergebnisse). Weitere Testabhängigkeiten gibt es keine.
