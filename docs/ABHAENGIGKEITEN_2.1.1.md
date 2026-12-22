# Abhängigkeiten PDF Editor 2.1.1

Stand 22.12.2026 · Quelle: `engine-build.lock.json`, `requirements*.txt`, `flake.lock`, `cve_check.py`

## PDF-Dienst (isoliert)

| Bestandteil | Version / Stand | Herkunft | Anmerkung |
|---|---|---|---|
| PyMuPDF | 1.28.2 (Wheel selbst gebaut, SHA-256 im Lock) | `tools/build_pymupdf.py` | **ohne** `pymupdf/__main__.py` im Programm (CVE-2026-82035); PyMuPDF 2.2 verfügbar – Umstieg als eigener Schritt |
| MuPDF | 1.28.7, ohne PDF-JavaScript | Quellarchiv + Lock | Patches PDFED-001 (Schwärzungsposition), PDFED-002 (FreeType ULABS) |
| FreeType | 2.15.0 | MuPDF-Unterbau | PDFED-002 |
| HarfBuzz | 13.1.1 | MuPDF-Unterbau | WASM-Shaper nicht übersetzt; Subsetter nicht aufgerufen |
| OpenJPEG | 2.5.4 | MuPDF-Unterbau | Encoder nie benutzt |
| jbig2dec | 0.20 (+ Korrektur cc37d093) | MuPDF-Unterbau | |
| zlib | 1.3.2 | MuPDF-Unterbau | gz*-Schnittstelle nicht benutzt |
| lcms2mt, libjpeg, brotli, gumbo, mujs, extract | siehe Lock | MuPDF-Unterbau | mujs: JavaScript abgeschaltet |
| fontTools | aus `requirements.txt` | PyPI | nur Subsetting im Dienst |
| Python | Windows-Release: 3.14 ≥ 3.14.10; Nix: 3.13 (Standard) / 3.14 (Variante) | python.org / nixpkgs | |

## Oberfläche (ohne PDF-Engine)

| Bestandteil | Version | Anmerkung |
|---|---|---|
| PySide6 / Shiboken6 / Qt | 6.11.3 | Qt Network, XML, Multimedia nicht im Programm (`build.py` prune/verify_bundle) |
| Qt-Unterbau | qt-freetype 2.15.0, qt-harfbuzz 14.6.0, qt-libpng 1.6.59, qt-libjpeg-turbo 3.2.0, qt-zlib 1.3.2, qt-pcre2 10.49, qt-sqlite 3.54.0 | aus der Qt-Version abgeleitet |

## Nur beim Bauen (nicht im Programm)

`build.py`, `build_linux.py`, `cve_check.py`, `update_check.py`, `tools/*`, PyInstaller, Inno Setup, Nix (`flake.lock`: nixpkgs nixos-25.11, rev b6018f87…).

## Linux-Systembibliotheken

Nur aus vertrauenswürdigen Ordnern (`linuxpaths.py`) bzw. der Nix-Closure (`nix/linux-pfade.json`, Engine-Pins) – fail-closed bei Abweichung.
