# -*- coding: utf-8 -*-
"""
2.1.1 – CVE-2026-82035 (PyMuPDF <= 1.28.2: Pfadüberschreitung in extract_objects() der Kommandozeile __main__.py).
Prüft den tatsächlichen Aufrufpfad statt «nicht erreichbar» zu behaupten:
  1. Kein Programmcode ruft extract_objects / embedded_get / pymupdf.__main__ auf (AST, alle .py ausser tests/tools)
  2. pymupdf/__init__.py importiert __main__ nicht (Wheel aus engine-dist)
  3. Bau: PyInstaller schliesst pymupdf.__main__ aus, prune() entfernt die Datei, verify_bundle() bricht ab
  4. flake.nix entfernt die Datei und prüft das beim Bauen
  5. Fertiger Dienst: Pflichtprüfung «Engine-Kommandozeile nicht im Programm» (fail-closed)
  6. cve_review.json: Eintrag vorhanden, als KI-Bewertung markiert, NICHT vom Inhaber bestätigt -> blockiert Release
Aufruf: python tests/cve_82035_test.py
"""
import ast
import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-cve82035-")
ROOT = pathlib.Path(ts.ROOT)

print("\n== 1: Aufrufpfad im Programmcode ==")
FORBIDDEN = {"extract_objects", "embedded_get", "__main__"}
hits = []
for f in ROOT.glob("*.py"):
    tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and n.attr in FORBIDDEN - {"__main__"}:
            hits.append("%s:%d %s" % (f.name, n.lineno, n.attr))
        if isinstance(n, ast.Name) and n.id in FORBIDDEN - {"__main__"}:
            hits.append("%s:%d %s" % (f.name, n.lineno, n.id))
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in n.names] + ([n.module] if isinstance(n, ast.ImportFrom) and n.module else [])
            if any(x and ("pymupdf.__main__" in x or "fitz.__main__" in x) for x in names):
                hits.append("%s:%d import %s" % (f.name, n.lineno, names))
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in ("pymupdf.__main__",
                                                                                  "-m pymupdf"):
            if f.name not in ("build.py", "service.py"):        # dort: Ausschluss bzw. Prüfung, kein Aufruf
                hits.append("%s:%d %r" % (f.name, n.lineno, n.value))
check("Kein Aufruf von extract_objects/embedded_get und kein Import von pymupdf.__main__", not hits, hits[:5])

print("\n== 2: Engine-Wheel ==")
lock = json.loads((ROOT / "engine-build.lock.json").read_text(encoding="utf-8"))
wheels = [ROOT / "engine-dist" / lock["wheel"]] + [ROOT / "engine-dist" / p["wheel"]
                                                    for p in (lock.get("platforms") or {}).values()]
wheels = [w for w in dict.fromkeys(wheels) if w.exists()]
check("Engine-Wheel vorhanden", bool(wheels), [w.name for w in wheels])
for w in wheels:
    with zipfile.ZipFile(w) as z:
        init = z.read("pymupdf/__init__.py").decode("utf-8", "replace")
        has_cli = "pymupdf/__main__.py" in z.namelist()
    check("%s: __init__ importiert __main__ nicht" % w.name,
          "from . import __main__" not in init and "import pymupdf.__main__" not in init
          and "from .__main__" not in init)
    check("%s: Version betroffen (1.28.2) – darum wird die Kommandozeile im Programm entfernt" % w.name,
          lock["pymupdf"]["version"] == "1.28.2" or not has_cli, lock["pymupdf"]["version"])

print("\n== 3: Bau (build.py) ==")
import build  # noqa: E402
check("PyInstaller schliesst pymupdf.__main__ aus", "pymupdf.__main__" in build.ENGINE_CLI_EXCLUDE)
src = (ROOT / "build.py").read_text(encoding="utf-8")
check("Dienst-Bau verwendet ENGINE_CLI_EXCLUDE", "ENGINE_CLI_EXCLUDE)" in src)
d = pathlib.Path(tempfile.mkdtemp(dir=_WORK))
(d / "_internal" / "pymupdf").mkdir(parents=True)
(d / "_internal" / "pymupdf" / "__main__.py").write_text("x")
(d / "_internal" / "pymupdf" / "__init__.py").write_text("x")
(d / "_internal" / "pymupdf" / "__pycache__").mkdir()
(d / "_internal" / "pymupdf" / "__pycache__" / "__main__.cpython-314.pyc").write_bytes(b"x")
(d / "_internal" / "pymupdf" / "__pycache__" / "__main__.cpython-314.opt-2.pyc").write_bytes(b"x")
(d / "_internal" / "pymupdf" / "__pycache__" / "__init__.cpython-314.pyc").write_bytes(b"x")
(d / "_internal" / "fitz" / "__pycache__").mkdir(parents=True)
(d / "_internal" / "fitz" / "__main__.pyo").write_bytes(b"x")
(d / "_internal" / "fitz" / "__pycache__" / "__main__.cpython-313.pyc").write_bytes(b"x")
CLI = ["_internal/pymupdf/__main__.py", "a\\pymupdf\\__main__.pyc", "x/pymupdf/__main__.pyo",
       "_internal/pymupdf/__pycache__/__main__.cpython-314.pyc", "p/pymupdf/__pycache__/__main__.cpython-314.opt-1.pyc",
       "fitz/__main__.py", "lib/fitz/__pycache__/__main__.cpython-313.pyc", "PYMUPDF/__MAIN__.PY"]
NOT_CLI = ["_internal/pymupdf/__init__.py", "_internal/pymupdf/__pycache__/__init__.cpython-314.pyc",
           "other/__main__.py", "other/__pycache__/__main__.cpython-314.pyc", "__main__.py",
           "pymupdf/__main__helper.py", "pymupdf/sub/__main__.py", "__pycache__/__main__.cpython-314.pyc"]
check("is_engine_cli_path erkennt .py/.pyc/.pyo, __pycache__/__main__.cpython-*.pyc (2.1.1: übersehen) und fitz",
      all(build.is_engine_cli_path(x) for x in CLI), [x for x in CLI if not build.is_engine_cli_path(x)])
check("is_engine_cli_path: keine Fehltreffer (andere Pakete, __init__, ähnliche Namen)",
      not any(build.is_engine_cli_path(x) for x in NOT_CLI), [x for x in NOT_CLI if build.is_engine_cli_path(x)])
removed = build.prune(d, windows=True)
left = [str(f.relative_to(d)) for f in d.rglob("*") if f.is_file() and build.is_engine_cli_path(f.relative_to(d))]
check("prune() entfernt alle Fassungen der Kommandozeile (pymupdf + fitz, inkl. __pycache__)",
      not left and (d / "_internal" / "pymupdf" / "__init__.py").exists()
      and (d / "_internal" / "pymupdf" / "__pycache__" / "__init__.cpython-314.pyc").exists(), left)
check("release_cli_problems meldet Fundstellen in Paketlisten (Linux-tar.gz)",
      len(build.release_cli_problems(["pdf-editor/lib/pymupdf/__pycache__/__main__.cpython-313.pyc",
                                      "pdf-editor/lib/pymupdf/__init__.py"])) == 1)


class _Mod:                                    # Ersatz für PyInstaller.archive.readers (Archivinhalt nachstellen)
    contents = []
    fail = False

    @staticmethod
    def pkg_archive_contents(_exe, recursive=True):
        if _Mod.fail:
            raise ValueError("kaputt")
        return list(_Mod.contents)


import types  # noqa: E402
_saved = {k: sys.modules.get(k) for k in ("PyInstaller", "PyInstaller.archive", "PyInstaller.archive.readers")}
for k in _saved:
    sys.modules[k] = types.ModuleType(k)
sys.modules["PyInstaller.archive.readers"].pkg_archive_contents = _Mod.pkg_archive_contents
try:
    _Mod.contents = ["pymupdf", "pymupdf.__main__", "fitz.__main__", "pymupdf.utils", "service"]
    found = build.archive_cli_modules("dienst.exe")
    check("archive_cli_modules findet pymupdf.__main__ und fitz.__main__ im PYZ-Archiv",
          found == ["fitz.__main__", "pymupdf.__main__"], found)
    _Mod.contents = ["pymupdf", "pymupdf.utils"]
    check("archive_cli_modules: sauberes Archiv -> keine Funde", build.archive_cli_modules("dienst.exe") == [])
    _Mod.fail = True
    try:
        build.archive_cli_modules("dienst.exe")
        ok = False
    except RuntimeError:
        ok = True
    check("archive_cli_modules: unlesbares Archiv -> Fehler statt «nicht gefunden» (fail-closed)", ok)
finally:
    for k, v in _saved.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v
check("verify_bundle() prüft Dateien UND das Archiv des Dienstes (Quelltext)",
      "Engine-Kommandozeile im Programm (CVE-2026-82035)" in src and "archive_cli_modules(sexe)" in src)
bl = (ROOT / "build_linux.py").read_text(encoding="utf-8")
check("build_linux.py prüft das fertige tar.gz (release_cli_problems)", "release_cli_problems(" in bl)

print("\n== 4: flake.nix ==")
fl = (ROOT / "flake.nix").read_text(encoding="utf-8")
check("flake.nix entfernt pymupdf/fitz __main__.py/.pyc/.pyo und __pycache__/__main__.*",
      "for pkg in pymupdf fitz; do" in fl and 'd="$out/${py.sitePackages}/$pkg"' in fl
      and 'rm -f "$d"/__main__.py "$d"/__main__.pyc "$d"/__main__.pyo' in fl
      and 'find "$d" -path "*/__pycache__/__main__.*" -delete' in fl, "Muster nicht gefunden")
check("flake.nix prüft das beim Bauen (installCheck inkl. __pycache__ und fitz)",
      '-path "*/pymupdf/__pycache__/__main__*"' in fl and '-path "*/fitz/__main__*"' in fl)
ts.skip("NixOS-Paket tatsächlich gebaut und geprüft", "nix ist auf diesem Rechner nicht verfügbar")

print("\n== 5: Pflichtprüfung im fertigen Dienst ==")
import service  # noqa: E402
check("engine_cli_modules prüft pymupdf UND fitz (2.1.1: nur pymupdf)",
      'for pkg in ("pymupdf", "fitz")' in (ROOT / "service.py").read_text(encoding="utf-8"))
# Nachgebautes fitz-Paket, das beim Laden auf die Standardausgabe schreibt (= Antwortkanal des Dienstes)
_probe = r"""
import os, sys, tempfile
sys.path.insert(0, %r)
import service
d = tempfile.mkdtemp()
os.makedirs(os.path.join(d, "fitz"))
open(os.path.join(d, "fitz", "__init__.py"), "w").write("print('STOERUNG')")
sys.path.insert(0, d)
ohne = "fitz.__main__" in service.engine_cli_modules()
open(os.path.join(d, "fitz", "__main__.py"), "w").write("print('STOERUNG')")
import importlib; importlib.invalidate_caches()
mit = "fitz.__main__" in service.engine_cli_modules()
print("ohne=%%s mit=%%s geladen=%%s" %% (ohne, mit, "fitz" in sys.modules))
""" % str(ROOT)
_r = subprocess.run([sys.executable, "-c", _probe], capture_output=True, text=True, encoding="utf-8")
check("engine_cli_modules findet fitz.__main__, ohne das Paket zu laden (keine Ausgabe auf dem Antwortkanal)",
      _r.stdout.strip() == "ohne=False mit=True geladen=False", (_r.stdout + _r.stderr)[-300:])
here = service.engine_cli_modules()
check("Entwicklungsumgebung: Kommandozeile wird gefunden (Wheel enthält sie – Prüfung schlägt also wirklich an)",
      "pymupdf.__main__" in here, here)


print("\n== 6: cve_review.json / cve_check ==")
import cve_check  # noqa: E402
db = json.loads((ROOT / "cve_review.json").read_text(encoding="utf-8"))
e = next((x for x in db["entries"] if x["id"] == "CVE-2026-82035" and x["component"] == "pymupdf"), None)
check("Eintrag CVE-2026-82035 vorhanden", e is not None)
today = datetime.date(2026, 12, 22)
check("Version 1.28.2 als betroffen erkannt", e and cve_check.in_range("1.28.2", e))
check("als KI-Bewertung markiert, nicht automatisch bestätigt",
      e and e.get("ai_assessed") is True and not e.get("owner_confirmed")
      and not (e.get("exception") or {}).get("owner_confirmed"))
check("blockiert den Release bis zur Bestätigung", e and cve_check.needs_owner_confirmation(e, today))
check("gültige Ausnahme (Begründung, Nachweis, Ablaufdatum)", e and cve_check.exception_status(e["exception"], today)[0],
      e and cve_check.exception_status(e["exception"], today))
unconfirmed = [x["id"] for x in db["entries"] if (x.get("exception") or x.get("reachable") is False)
               and not cve_check.needs_owner_confirmation(x, today)
               and not (x.get("owner_confirmed") or (x.get("exception") or {}).get("owner_confirmed"))]
check("keine Ausnahme/«nicht erreichbar» gilt ohne Bestätigung des Inhabers", not unconfirmed, unconfirmed[:5])
sys.exit(ts.finish(_WORK))
