# -*- coding: utf-8 -*-
"""
Tests 2.0.1: Update-Prüfung beim Bauen (update_check.py) – ohne Netzwerk (Abfragen werden ersetzt).

- Versionen werden richtig gelesen (requirements, Tags) und eingestuft (aktuell / Fehlerbehebung / neuer).
- Nicht mögliche Abfragen heissen «nicht prüfbar», nie «aktuell».
- Es wird nichts verändert (requirements*.txt und Engine-Lock bleiben byte-gleich).
- Das Programm (Oberfläche und Dienst) enthält die Update-Prüfung nicht und fragt nie nach Updates.
Aufruf: python tests/update_check_test.py
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
import update_check as uc  # noqa: E402

print("\n== Versionen lesen und vergleichen ==")
req = "pip==26.3 \\\n    --hash=sha256:abc\n# Kommentar\nPySide6-Essentials==6.11.3 \\\n    --hash=sha256:def\n"
check("requirements: Name==Version, Hash-Zeilen übersprungen",
      uc.parse_requirements(req) == {"pip": "26.3", "PySide6-Essentials": "6.11.3"}, uc.parse_requirements(req))
refs = "\n".join("abc\trefs/tags/%s" % t for t in ("VER-2-14-3", "VER-2-15-0", "VER-2-9-1", "VER-2-15-0-rc1",
                                                   "random"))
check("Tags: nur Release-Tags, numerisch sortiert",
      uc.tag_versions(refs, r"^VER-(\d+)-(\d+)-(\d+)$") == ["2.9.1", "2.14.3", "2.15.0"])
check("Tags: zlib mit und ohne dritte Stelle",
      uc.tag_versions("x\trefs/tags/v1.3\nx\trefs/tags/v1.3.2\nx\trefs/tags/v1.2.13", r"^v(\d+)\.(\d+)(?:\.(\d+))?$")
      == ["1.2.13", "1.3", "1.3.2"])
check("Einstufung: gleich = aktuell", uc.classify("6.11.3", "6.11.3") == uc.AKTUELL)
check("Einstufung: 6.11.3 → 6.11.4 = Fehlerbehebung", uc.classify("6.11.3", "6.11.4") == uc.PATCH)
check("Einstufung: 6.11.3 → 6.12.1 = neuere Version", uc.classify("6.11.3", "6.12.1") == uc.NEUER)
check("Einstufung: 0.20 → 0.21 (zweistellig) = neuere Version", uc.classify("0.20", "0.21") == uc.NEUER)
check("Einstufung: 0.20 vs. 0.9 (nicht kleiner)", uc.classify("0.20", "0.9") == uc.AKTUELL)
check("Einstufung: unlesbar = nicht prüfbar", uc.classify("unbekannt", "1.0") == uc.UNBEKANNT)
check("Neueste derselben Reihe", uc.newest(["3.13.9", "3.14.9", "3.14.10", "3.15.2"], "3.14.1") == "3.14.10")

print("\n== Prüfung mit ersetzten Abfragen ==")
LOCK = {"pymupdf": {"version": "1.28.2"}, "mupdf": {"version": "1.28.7"},
        "thirdparty": [{"name": "FreeType", "version": "2.15.0"}, {"name": "HarfBuzz", "version": "13.1.1"},
                       {"name": "OpenJPEG", "version": "2.5.4"}, {"name": "Brotli", "version": "1.2.1"},
                       {"name": "zlib", "version": "1.3.2"}, {"name": "jbig2dec", "version": "0.20"},
                       {"name": "lcms2mt (Little CMS, Artifex-Fork)", "version": "2.19"}]}
TAGS = {"ArtifexSoftware/mupdf": ["1.28.7", "1.28.8", "1.27.0"],
        "ArtifexSoftware/thirdparty-freetype2": ["VER-2-15-0"],
        "ArtifexSoftware/thirdparty-harfbuzz": ["13.1.1", "13.1.2", "15.2.0"],
        "ArtifexSoftware/thirdparty-openjpeg": ["v2.5.4"],
        "ArtifexSoftware/thirdparty-brotli": ["v1.2.1"],
        "ArtifexSoftware/thirdparty-zlib": ["v1.3.2"],
        "ArtifexSoftware/jbig2dec": ["0.20"],
        "python/cpython": ["v3.14.10", "v3.14.11", "v3.15.2"],
        "jrsoftware/issrc": ["is-6_7_4", "is-7_1_1"]}


def fake_tags(repo):
    return "\n".join("x\trefs/tags/%s" % t for t in TAGS[repo])


def fake_pypi(name):
    return {"pymupdf": "2.2", "pyside6-essentials": "6.11.4"}.get(name.lower(), "0")


before = {f: hashlib.sha256(open(os.path.join(ts.ROOT, f), "rb").read()).hexdigest() for f in uc.REQ_FILES}
rep = uc.run(engine_lock=LOCK, pypi=fake_pypi, tags=fake_tags, python_version="3.14.10", inno="6.7.4")
E = {e["name"]: e for e in rep["entries"]}
check("MuPDF 1.28.7 → 1.28.8: Fehlerbehebung, Stelle im Projekt genannt",
      E["MuPDF"]["status"] == uc.PATCH and "build_pymupdf" in E["MuPDF"]["where"], E["MuPDF"])
check("HarfBuzz 13.1.1 → 15.2.0: neuere Version + Hinweis auf 13.1.2",
      E["HarfBuzz"]["status"] == uc.NEUER and "13.1.2" in E["HarfBuzz"]["note"], E["HarfBuzz"])
check("FreeType aktuell", E["FreeType"]["status"] == uc.AKTUELL)
check("PySide6 6.11.3 → 6.11.4: Fehlerbehebung", E["PySide6-Essentials"]["status"] == uc.PATCH)
check("PyMuPDF: neuere Version, als bewusst festgelegt gekennzeichnet",
      E["PyMuPDF"]["status"] == uc.NEUER and "bewusst" in E["PyMuPDF"]["note"])
check("Python: massgebend ist 3.14.x (3.14.11), 3.15 nur als Hinweis",
      E["Python"]["latest"] == "3.14.11" and E["Python"]["status"] == uc.PATCH and "3.15.2" in E["Python"]["note"])
check("Inno Setup: massgebend ist 6.x (aktuell), 7.x nur als Hinweis",
      E["Inno Setup"]["status"] == uc.AKTUELL and "7.1.1" in E["Inno Setup"]["note"])
check("Artifex-Fork lcms2mt: ausdrücklich «nicht prüfbar»",
      E["lcms2mt (Little CMS, Artifex-Fork)"]["status"] == uc.UNBEKANNT)
txt = uc.format_report(rep)
check("Bericht nennt Treffer und sagt, dass nichts geändert wurde",
      "1.28.7 → 1.28.8" in txt and "nichts geändert" in txt, txt[-200:])
after = {f: hashlib.sha256(open(os.path.join(ts.ROOT, f), "rb").read()).hexdigest() for f in uc.REQ_FILES}
check("Es wird nichts verändert (requirements*.txt byte-gleich)", before == after)

print("\n== Ohne Netzwerk / Abfrage scheitert ==")


def broken(*_a):
    raise OSError("Could not resolve host")


rep2 = uc.run(engine_lock=LOCK, pypi=broken, tags=broken, python_version="3.14.10", inno="6.7.4")
st = {e["status"] for e in rep2["entries"]}
check("Gescheiterte Abfragen: alles «nicht prüfbar», nichts «aktuell»", st == {uc.UNBEKANNT}, st)
check("Grund der Lücke steht im Bericht", all(e["note"] for e in rep2["entries"]))
rep3 = uc.run(online=False, engine_lock=LOCK, python_version="3.14.10", inno="6.7.4")
check("Offline: nichts «aktuell»", all(e["status"] == uc.UNBEKANNT for e in rep3["entries"]))
_real_inno = uc.inno_version
uc.inno_version = lambda: None          # «nicht installiert» nachstellen, unabhängig vom Prüfrechner (2.1.2)
try:
    rep4 = uc.run(engine_lock={}, pypi=fake_pypi, tags=fake_tags, python_version="3.14.10", inno=None)
finally:
    uc.inno_version = _real_inno
E4 = {e["name"]: e for e in rep4["entries"]}
check("Ohne Engine-Lock: Fremdbibliotheken «nicht prüfbar», MuPDF aus den Konstanten",
      E4["HarfBuzz"]["status"] == uc.UNBEKANNT and E4["MuPDF"]["current"] == "1.28.7", (E4["HarfBuzz"], E4["MuPDF"]))
check("Inno Setup nicht gefunden: «nicht prüfbar»", E4["Inno Setup"]["status"] == uc.UNBEKANNT)

print("\n== Nicht im Programm ==")
src = {f: open(os.path.join(ts.ROOT, f), encoding="utf-8").read()
       for f in ("pdf_editor.py", "pdf_service.py", "service.py", "engine.py", "client.py", "sandbox.py")}
check("Oberfläche und Dienst importieren update_check nicht",
      not any("update_check" in t for t in src.values()))
build_src = open(os.path.join(ts.ROOT, "build.py"), encoding="utf-8").read()
check("build.py: Update-Prüfung bricht nie ab und ist abschaltbar",
      "def run_update_check" in build_src and "--no-update-check" in build_src
      and "nie Grund für einen Abbruch" in build_src)
uc_src = open(os.path.join(ts.ROOT, "update_check.py"), encoding="utf-8").read()
check("update_check.py installiert nichts (kein pip/winget, schreibt nur output/update-report.json)",
      "pip install" not in uc_src and "winget" not in uc_src and uc_src.count(', "w"') == 1
      and '"update-report.json"), "w"' in uc_src)

sys.exit(ts.finish())
