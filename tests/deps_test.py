# -*- coding: utf-8 -*-
"""
Tests zur Abhängigkeitssicherheit (ab 2.0 mit isoliertem PDF-Dienst und gehärteter Engine):
  A  Abhängigkeitsdateien: feste Versionen, SHA-256, nur PyPI; Engine NICHT von PyPI, sondern per Lock
  B  Getestete Versionen = festgelegte Versionen; installierte Engine = geprüftes Wheel aus dem Lock
  C  CVE-Prüfung (cve_check.py): Bereiche, Backports, Ausnahmeregeln (Owner, Begründung, Nachweis, max. 365 Tage,
     kein Zukunftsdatum), Prüfvermerke je Bestandteil, unbekannte Versionen, OSV, fail-closed, Exit-Codes
  D  CVE-2026-112036: im gebauten Stand behoben (MuPDF 1.28.7); Signier-Funktionen trotzdem gesperrt; PDF mit
     Signaturfeld + Sperre wird im Dienst sicher geöffnet, dargestellt, bearbeitet und gespeichert
  E  Nicht erreichbare Qt-Lücken: Module nicht im Quelltext, im Bundle verboten, nicht geladen
  F  Ungewöhnlich grosse PDFs im Dienst (viele Seiten, riesige Seite, viele Objekte) – Grenzen statt Absturz
Nur selbst erzeugte Testdateien in einem temporären Ordner, ohne Netzwerk. Aufruf: python tests/deps_test.py
"""
import datetime
import json
import os
import subprocess
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts                                  # noqa: E402
FITZ = ts.allow_dev_engine()
import security as sec                                    # noqa: E402
sec.block_network()
import pdf_editor as pe                                   # noqa: E402  (Oberfläche ohne PDF-Engine)
import cve_check as cc                                    # noqa: E402
import build                                              # noqa: E402
fz = ts.engine()                                          # Prüfstand
from PySide6.QtCore import QSettings                      # noqa: E402
from PySide6.QtWidgets import QApplication                # noqa: E402

ROOT = ts.ROOT
WORK = ts.workdir("pdfeditor-deps-")
check = ts.check


def path(n):
    return os.path.join(WORK, n)


def read(n):
    return open(os.path.join(ROOT, n), encoding="utf-8").read()


# =========================================================================
print("\n== A: Abhängigkeitsdateien ==")
REQ = ("requirements.txt", "requirements-build.txt", "requirements-pip.txt", "requirements-engine-build.txt")
pins, problems = {}, []
for req in REQ:
    cur = None
    for line in read(req).splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if re.match(r"^-|^--", s) and not s.startswith("--hash"):
            problems.append("%s: Option %s" % (req, s.split()[0]))
        if re.search(r"git\+|https?://|file:", s.split("#")[0]):
            problems.append("%s: fremde Quelle %s" % (req, s))
        m = re.match(r"^([A-Za-z0-9_.\-]+)(==|>=|<=|~=|>|<|!=)?([^\s\\]*)", s)
        if m and not s.startswith("--hash"):
            if m.group(2) != "==":
                problems.append("%s: %s ohne feste Version" % (req, m.group(1)))
            cur = m.group(1).lower().replace("_", "-")
            pins.setdefault(cur, {"version": m.group(3), "hashes": [], "file": req})
        for h in re.findall(r"--hash=sha256:([0-9a-f]+)", s):
            if len(h) != 64:
                problems.append("%s: ungültiger Hash" % req)
            elif cur:
                pins[cur]["hashes"].append(h)
check("Alle Pakete mit fester Version (==), keine fremden Quellen/Optionen", not problems, problems)
check("Jedes Paket mit SHA-256-Hash", pins and all(p["hashes"] for p in pins.values()),
      [k for k, p in pins.items() if not p["hashes"]])
need = {"pyside6-essentials", "shiboken6", "fonttools", "pyinstaller", "pyinstaller-hooks-contrib",
        "altgraph", "packaging", "pefile", "pywin32-ctypes", "setuptools", "pip", "swig", "pipcl", "libclang"}
check("Direkte und indirekte Abhängigkeiten vollständig festgelegt (inkl. pip, Engine-Werkzeuge)",
      need <= set(pins), need - set(pins))
rt = re.findall(r"^([A-Za-z0-9_.\-]+)==", read("requirements.txt"), re.M)
check("PDF-Engine NICHT aus PyPI (pymupdf nicht in requirements.txt)", "pymupdf" not in [x.lower() for x in rt], rt)
bat = read("build.bat")
check("build.bat: pip zuerst aus requirements-pip.txt, alles mit --require-hashes",
      "-r requirements-pip.txt" in bat and bat.index("-r requirements-pip.txt") < bat.index("-r requirements.txt")
      and bat.count("--require-hashes") >= 3)
check("build.bat: Engine in eigener Umgebung (.venv-engine) bauen, nur geprüftes Wheel installieren",
      ".venv-engine" in bat and "tools\\build_pymupdf.py" in bat and "--engine-status" in bat
      and "--install-engine" in bat and bat.index("--install-engine") < bat.index('"%VPY%" build.py ||'))
check("build.bat: kein anderer Paket-Index (--index-url/--extra-index-url/--find-links)",
      not re.search(r"--index-url|--extra-index-url|--find-links|\s-i\s|\s-f\s", bat))
m = re.search(r"\((3), (\d+)\) <= sys.version_info\[:2\] <= \((3), (\d+)\)", bat)
py_min, py_max = ((3, int(m.group(2))), (3, int(m.group(4)))) if m else (None, None)
from importlib import metadata  # noqa: E402
from packaging.specifiers import SpecifierSet  # noqa: E402
bad_py = []
for name in ("pymupdf", "pyside6-essentials", "shiboken6", "fonttools"):
    try:
        rp = metadata.metadata(name).get("Requires-Python") or ""
    except metadata.PackageNotFoundError:
        bad_py.append(name + " nicht installiert")
        continue
    for lim in (py_min, py_max):
        if lim and rp and "%d.%d" % lim not in SpecifierSet(rp):
            bad_py.append("%s verlangt %s" % (name, rp))
check("Python-Bereich in build.bat (%s–%s) passt zu allen Laufzeitpaketen" % (py_min, py_max),
      py_min and not bad_py, bad_py)

# =========================================================================
print("\n== B: Getestete Versionen = festgelegte Versionen ==")
mism = []
for name in ("pyside6-essentials", "shiboken6", "fonttools"):
    try:
        v = metadata.version(name)
    except metadata.PackageNotFoundError:
        v = None
    if v != pins[name]["version"]:
        mism.append("%s %s (festgelegt %s)" % (name, v, pins[name]["version"]))
check("Tests laufen mit genau den festgelegten Laufzeit-Versionen", not mism, mism)

# ab 2.1.0 (Regression): build.bat ruft «build.py --engine-status/--install-engine» mit -I auf – ohne Projektordner
# im Importpfad. 2.1.0 stürzte dabei ab (import enginelock), build.bat baute deshalb die Engine unnötig neu.
for _mod, _arg in (("build.py", "--engine-status"),):
    _r = subprocess.run([sys.executable, "-I", os.path.join(ts.ROOT, _mod), _arg], cwd=ts.ROOT,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    _out = _r.stdout.decode("utf-8", "replace")
    check("«python -I %s %s» (wie build.bat) läuft ohne Absturz" % (_mod, _arg),
          "Traceback" not in _out and _r.returncode in (0, 1), _out[-300:])
for _mod in ("cve_check", "update_check"):
    _r = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import %s as m; "
                         "print(type(m.load_engine_lock()).__name__)" % _mod, ts.ROOT],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    _out = _r.stdout.decode("utf-8", "replace")
    check("%s.load_engine_lock() ohne Projektordner im Arbeitsverzeichnis" % _mod,
          _r.returncode == 0 and "Traceback" not in _out, _out[-300:])
lock = cc.load_engine_lock()
check("engine-build.lock.json vorhanden, Wheel mit passendem SHA-256",
      lock and os.path.exists(os.path.join(ROOT, "engine-dist", lock["wheel"]))
      and build.sha256_file(os.path.join(ROOT, "engine-dist", lock["wheel"])) == lock["wheel_sha256"],
      lock and lock.get("wheel"))
check("Gehärtete Engine: PyMuPDF %s / MuPDF %s (Lock: %s)" % (fz.VersionBind, fz.VersionFitz,
                                                             lock and lock["mupdf"]["version"]),
      lock and fz.VersionFitz == lock["mupdf"]["version"] == "1.28.7" and fz.VersionBind == lock["pymupdf"]["version"])
inst = {}
for dp, _dn, fns in os.walk(os.path.dirname(fz.__file__)):
    for fn in fns:
        if build.ENGINE_NATIVE.search(fn):
            inst[fn.lower()] = build.sha256_file(os.path.join(dp, fn))
ref = build.wheel_natives(os.path.join(ROOT, "engine-dist", lock["wheel"])) if lock else {}
check("Installierte Engine-Bibliotheken byte-gleich mit dem geprüften Wheel",
      ref and all(inst.get(n) == h for n, h in ref.items()) and not set(inst) - set(ref),
      sorted(set(inst) ^ set(ref)))
check("Lock: kein --reuse-wheel, JavaScript aus, PDFED-001, Korrekturen nachgewiesen",
      lock and lock["reused_wheel"] is False and lock["check"]["js_supported_after_enable"] == 0
      and lock["check"]["redaction_keeps_position"] is True and "PDFED-001" in lock["mupdf"]["patches"]
      and "4d1565c1d07bb4c26f2b8a9bd1350817ca35c9d2" in lock["mupdf"]["required_fixes"])
# ab 2.1.0: PDFED-002 (FreeType 2.15.0 ULABS) – im Lock, beim Bau geprüft und in der installierten Engine wirksam
import engine as _engine  # noqa: E402
check("Lock: Korrektur PDFED-002 (gedrehter Text) vermerkt und beim Bau geprüft",
      lock and "PDFED-002" in lock["mupdf"]["patches"] and lock["check"].get("rotated_text_ok") is True,
      lock and lock["check"].get("rotated_ink"))
check("Installierte Engine zeichnet gedrehten Text richtig (PDFED-002)", _engine.rotated_text_selftest())
check("build.py verlangt PDFED-001 und PDFED-002 (ab 2.1.2 unter Windows auch PDFED-003) für ein vorhandenes "
      "Engine-Wheel",
      set(build.ENGINE_REQUIRED_PATCHES) == {"PDFED-001", "PDFED-002"} | ({"PDFED-003"} if sys.platform == "win32"
                                                                         else set()), build.ENGINE_REQUIRED_PATCHES)
if sys.platform == "win32":
    check("Lock: Korrektur PDFED-003 (lange Textabschnitte linear) vermerkt und beim Bau gemessen (< 1.5 s)",
          lock and "PDFED-003" in lock["mupdf"]["patches"]
          and 0 <= float(lock["check"].get("long_span_seconds", 99)) < 1.5,
          lock and lock["check"].get("long_span_seconds"))
if lock:
    import copy, contextlib, io  # noqa: E401,E402
    _old = copy.deepcopy(lock)
    _old["mupdf"]["patches"].pop("PDFED-002", None)            # Stand vor 2.1.0 (z. B. vorhandenes Windows-Wheel)
    _orig_load = build.load_engine_lock
    try:
        build.load_engine_lock = lambda: _old
        with contextlib.redirect_stdout(io.StringIO()) as _out:
            _rc_old = build.engine_status()
        build.load_engine_lock = lambda: lock
        with contextlib.redirect_stdout(io.StringIO()):
            _rc_new = build.engine_status()
    finally:
        build.load_engine_lock = _orig_load
    check("--engine-status: Wheel ohne PDFED-002 -> Neubau, mit PDFED-002 -> kein Neubau",
          _rc_old == 1 and "PDFED-002" in _out.getvalue() and _rc_new == 0, (_rc_old, _rc_new))
ft = [t for t in (lock or {}).get("thirdparty", []) if t["path"] == "thirdparty/freetype"]
check("Lock: FreeType 2.15.0 (Override, Commit geprüft)", ft and ft[0]["version"] == "2.15.0"
      and ft[0]["commit"] == "37515cf56ba3349656049edbed89ffc6f6466f2d", ft and ft[0]["version"])

# =========================================================================
print("\n== C: CVE-Prüfung (cve_check.py) ==")
db = json.loads(read("cve_review.json"))
T = datetime.date(2026, 12, 22)         # Prüfdatum 2.1.1 (cve_review.json «reviewed»)
check("Versionsbereiche (einfach, mehrere Zweige, gfm-Suffix, libjpeg-Format)",
      cc.in_range("1.28.2", {"introduced": "1.28.0", "fixed": "1.28.7"})
      and not cc.in_range("1.28.7", {"introduced": "1.28.0", "fixed": "1.28.7"})
      and cc.in_range("1.28.6", {"introduced": "1.28.0", "fixed": "1.28.7"})
      and cc.in_range("6.12.0", {"affected": [{"introduced": "6.9.0", "last_affected": "6.11.2"},
                                             {"introduced": "6.12.0", "last_affected": "6.12.0"}]})
      and not cc.in_range("6.11.3", {"affected": [{"introduced": "6.9.0", "last_affected": "6.11.2"},
                                                 {"introduced": "6.12.0", "last_affected": "6.12.0"}]})
      and not cc.in_range("0.29.0.gfm.13", {"fixed": "0.29.0.gfm.12"})
      and cc.in_range("0.29.0.gfm.11", {"fixed": "0.29.0.gfm.12"})
      and cc.in_range("10  25-Jan-2026", {"last_affected": "10"}))
check("Schweregrad aus CVSS", [cc.severity_of({"cvss": x}) for x in (9.8, 7.0, 5.3, 2.0)]
      == ["critical", "high", "medium", "low"] and cc.severity_of({}) == "unknown")
good = {"reason": "r", "owner": "Timo", "reviewed_by": "p", "date": "2026-11-01", "expires": "2027-01-01",
        "justification": "code_not_reachable", "evidence": "Funktion X wird nirgends aufgerufen (Quelltextsuche)."}
bad = {
    "abgelaufen": dict(good, expires="2026-11-29"),
    "unvollständig": {"reason": "r"},
    "ohne Owner": {k: v for k, v in good.items() if k != "owner"},
    "ohne Nachweis": dict(good, evidence=""),
    "zu kurzer Nachweis": dict(good, evidence="nicht relevant"),
    "ungültige Begründung": dict(good, justification="weil"),
    "Datum in der Zukunft": dict(good, date="2026-12-24", expires="2027-01-24"),
    "länger als 365 Tage": dict(good, date="2026-11-01", expires="2027-12-01"),
    "ungültiges Datum": dict(good, expires="morgen"),
    "läuft vor Prüfdatum ab": dict(good, date="2026-11-30", expires="2026-12-01T00"),
}
res_bad = {k: cc.exception_status(v, T) for k, v in bad.items()}
check("Ausnahme gültig nur vollständig, begründet, mit Nachweis, ≤ 365 Tage, nicht in der Zukunft",
      cc.exception_status(good, T)[0] and not any(r[0] for r in res_bad.values()),
      {k: r[1] for k, r in res_bad.items() if r[0]})
REV = {"checked": "2026-11-20", "sources": ["x"]}
fake_db = {"reviewed": "2026-11-30", "components": {"mupdf": dict(REV, version="1.28.2"),
                                                    "python": dict(REV, min_versions={"3.13": "3.13.0"})},
           "entries": [
    {"id": "CVE-2026-0001", "component": "mupdf", "introduced": "1.28.0", "last_affected": "1.28.5", "cvss": 8.1,
     "sources": ["x"]},
    {"id": "CVE-2026-0002", "component": "mupdf", "last_affected": "1.28.5", "severity": "medium", "sources": ["x"]},
    {"id": "CVE-2026-0003", "component": "mupdf", "last_affected": "1.27.0", "severity": "critical", "sources": ["x"]}]}
comps = {"mupdf": "1.28.2", "python": "3.13.0"}
r_dev = cc.evaluate(fake_db, comps, [], {}, today=T, release=False)
r_rel = cc.evaluate(fake_db, comps, [], {}, today=T, release=True)
ids = {f["id"]: f for f in r_rel["findings"]}
check("Hohe Lücke ohne Ausnahme: Release blockiert, normaler Build nur Warnung (Exit-Code 1, nicht 0)",
      r_rel["blocked"] and not r_dev["blocked"] and ids["CVE-2026-0001"]["blocking"]
      and cc.exit_code(r_rel) == 2 and cc.exit_code(r_dev) == 1, r_rel["problems"])
check("Mittlere Lücke: aufgeführt, blockiert nicht; behobene Lücke: nicht aufgeführt",
      not ids["CVE-2026-0002"]["blocking"] and "CVE-2026-0003" not in ids)
fake_db["entries"][0]["exception"] = good
check("Hohe Lücke mit gültiger, begründeter Ausnahme: Release erlaubt",
      not cc.evaluate(fake_db, comps, [], {}, today=T, release=True)["blocked"])
fake_db["entries"][0]["exception"] = dict(good, expires="2026-11-01")
r = cc.evaluate(fake_db, comps, [], {}, today=T, release=True)
check("…mit abgelaufener Ausnahme: blockiert UND als Problem gemeldet", r["blocked"]
      and any("Ungültige Ausnahme" in p for p in r["problems"]), r["problems"])
fake_db["entries"][0]["exception"] = good
fake_db["entries"][1]["exception"] = dict(good, owner="")
r = cc.evaluate(fake_db, comps, [], {}, today=T, release=True)
check("Ungültige Ausnahme an mittlerer Lücke: trotzdem Problem (Release blockiert)",
      r["blocked"] and any("CVE-2026-0002" in p for p in r["problems"]), r["problems"])
fake_db["entries"][1].pop("exception")
fx = dict(fake_db, entries=[{"id": "CVE-2026-0010", "component": "mupdf", "introduced": "1.28.0", "fixed": "1.28.9",
                             "cvss": 9.0, "sources": ["x"], "fixed_commits": ["a" * 40]}])
c_fix = {"mupdf": {"version": "1.28.2", "fixes": ["a" * 40]}, "python": {"version": "3.13.0"}}
c_nofix = {"mupdf": {"version": "1.28.2", "fixes": []}, "python": {"version": "3.13.0"}}
r1 = cc.evaluate(fx, c_fix, [], {}, today=T, release=True)
r2 = cc.evaluate(fx, c_nofix, [], {}, today=T, release=True)
check("Backport: Korrektur-Commit im Build nachgewiesen -> behoben; sonst kritisch/blockiert",
      not r1["blocked"] and r1["findings"][0]["status"].startswith("behoben") and r2["blocked"],
      (r1["findings"], r1["problems"]))
nl = dict(fake_db, entries=[{"id": "CVE-2026-0011", "component": "mujs", "fixed": "9.9", "cvss": 9.8, "sources": ["x"]}])
r = cc.evaluate(nl, dict(comps, mujs={"version": "1.3.8", "linked": False}), [], {}, today=T, release=True)
check("Kritische Lücke in nicht eingebauter Bibliothek (MuJS): «nicht enthalten», blockiert nicht",
      not r["blocked"] and r["findings"][0]["status"] == "nicht enthalten", r["findings"])
r = cc.evaluate(fake_db, dict(comps, extract={"version": "unbekannt", "commit": "b" * 40}), [], {}, today=T,
                release=True)
check("Eingebauter Bestandteil ohne Prüfvermerk / mit unbekannter Version: Problem, Release blockiert",
      r["blocked"] and any(p.startswith("extract") for p in r["problems"]), r["problems"])
db2 = dict(fake_db, components=dict(fake_db["components"], mupdf=dict(REV, version="1.28.1")))
r = cc.evaluate(db2, comps, [], {}, today=T, release=True)
check("Prüfvermerk für andere Version: Problem (neue Version ungeprüft)",
      any("1.28.2 nicht geprüft" in p for p in r["problems"]), r["problems"])
db3 = dict(fake_db, components=dict(fake_db["components"], mupdf=dict(REV, version="1.28.2", checked="2026-01-01")))
r = cc.evaluate(db3, comps, [], {}, today=T, release=True)
check("Prüfvermerk älter als %d Tage: Problem" % cc.MAX_REVIEW_AGE_DAYS,
      any("älter als" in p for p in r["problems"]), r["problems"])
db4 = dict(fake_db, reviewed="2027-01-01")
r = cc.evaluate(db4, comps, [], {}, today=T, release=True)
check("Prüfdatum der Liste in der Zukunft: Problem", any("Zukunft" in p for p in r["problems"]), r["problems"])
r = cc.evaluate(fake_db, {"mupdf": "1.28.2", "python": "3.12.9"}, [], {}, today=T, release=True)
check("Python-Zweig ohne geprüften Sicherheitsstand: Problem", any(p.startswith("python") for p in r["problems"]),
      r["problems"])
osv = {"mupdf": [{"id": "OSV-2026-999", "aliases": ["CVE-2026-9999"], "summary": "neu"},
                 {"id": "OSV-2026-1", "aliases": ["CVE-2026-0001"]}]}
r = cc.evaluate(fake_db, {"mupdf": {"version": "1.28.2", "commit": "c" * 40}, "python": "3.13.0"}, [], {}, today=T,
                release=True, osv_results=osv)
oids = [f["id"] for f in r["findings"] if f.get("source", "").startswith("api.osv.dev")]
check("OSV per Commit: neue, unbewertete Lücke blockiert; bereits bewertete nicht doppelt",
      oids == ["CVE-2026-9999"] and r["blocked"], oids)
r = cc.evaluate(fake_db, {"mupdf": {"version": "1.28.2", "commit": "c" * 40}, "python": "3.13.0"}, [], {}, today=T,
                release=True, osv_results={"mupdf": OSError("kein Netz")}, online_ok=False)
check("OSV-Abfrage fehlgeschlagen: Problem, Release blockiert", r["blocked"] and r["problems"])
pkgs = [("pip", "25.1.1"), ("fonttools", "4.68.0")]
vul = {"pip": [{"id": "GHSA-6vgw-5pg2-w6jp", "aliases": ["CVE-2026-1703"], "fixed_in": ["26.0"]},
               {"id": "PYSEC-2026-1796", "aliases": ["CVE-2026-1703"], "fixed_in": ["26.0"]},
               {"id": "GHSA-zurueck", "aliases": [], "withdrawn": "2026-01-01"}], "fonttools": []}
r = cc.evaluate({"entries": [], "reviewed": "2026-11-30"}, {}, pkgs, vul, today=T, release=True)
check("PyPI/OSV meldet Lücke (unbekannter Schweregrad): blockiert; doppelt/zurückgezogen nur einmal bzw. nicht",
      r["blocked"] and [f["id"] for f in r["findings"]] == ["CVE-2026-1703"]
      and r["findings"][0]["fixed_in"] == ["26.0"], r["findings"])
r = cc.evaluate({"entries": [], "reviewed": "2026-11-30", "pypi_exceptions": [dict(good, id="CVE-2026-1703")]}, {},
                pkgs, vul, today=T, release=True)
check("…mit begründeter Ausnahme für diese CVE: erlaubt", not r["blocked"], (r["findings"], r["problems"]))
r = cc.evaluate({"entries": [], "reviewed": "2026-11-30"}, {}, pkgs, {"pip": OSError("kein Netz"), "fonttools": []},
                today=T, release=True, online_ok=False)
check("Online-Abfrage fehlgeschlagen: Release blockiert (fail-closed)", r["blocked"] and r["problems"], r["problems"])
db_file = path("db.json")
open(db_file, "w").write(json.dumps({"entries": [], "reviewed": "2026-11-30"}))
r = cc.run(release=True, online=False, db_file=db_file, packages=pkgs, comps={}, log=lambda *a: None)
check("Release mit --offline: blockiert, nie «vollständig»", r["blocked"] and not r["complete"]
      and cc.exit_code(r) == 2)
r = cc.run(release=False, online=True, db_file=db_file, packages=pkgs, comps={}, today=T, log=lambda *a: None,
           fetch=lambda n, v: (_ for _ in ()).throw(OSError("offline")))
check("Normaler Build ohne Netz: läuft weiter, aber UNVOLLSTÄNDIG (Exit-Code 1, kein Erfolg)",
      not r["blocked"] and r["problems"] and not r["complete"] and cc.exit_code(r) == 1)
r = cc.run(release=False, online=True, db_file=db_file, packages=pkgs, comps={}, today=T, log=lambda *a: None,
           fetch=lambda n, v: [])
check("Vollständige, saubere Prüfung: Exit-Code 0", r["complete"] and cc.exit_code(r) == 0, r["problems"])
open(db_file, "w").write("{kaputt")
try:
    cc.run(release=True, online=False, db_file=db_file, packages=[], comps={}, log=lambda *a: None)
    broken = False
except cc.CveCheckError:
    broken = True
check("Beschädigte cve_review.json: Fehler statt stiller Erfolg", broken)
check("Formal ungültige Einträge werden gemeldet",
      cc.validate_db({"reviewed": "2026-11-30", "entries": [{"id": "XYZ"}, {"id": "CVE-2026-1", "component": "a",
                                                                         "sources": ["x"], "cvss": 5,
                                                                         "fixed_commits": ["kurz"]}]}, T))
# echte Liste mit den echten Bestandteilen (ohne Netz)
real_comps = cc.native_components(lock)
real = cc.evaluate(db, real_comps, [], {}, today=T, release=True)
rid = {(f["id"], f["component"]): f for f in real["findings"]}
check("Echte Liste formal gültig, alle eingebauten Bestandteile geprüft (ausser Python-Zweig der Testumgebung)",
      not [p for p in real["problems"] if not p.startswith(("python", "KI-gestützte"))], real["problems"])
# ab 2.0.2 (O13): KI-gestützte Bewertungen blockieren den Release, bis der Inhaber sie bestätigt (owner_confirmed)
check("Release-Sperre: KI-Bewertungen ohne Bestätigung des Inhabers werden gemeldet (O13 offen bis zur Durchsicht)",
      any(p.startswith("KI-gestützte") for p in real["problems"]) and real["blocked"], real.get("owner_pending"))
check("CVE-2026-112036 für MuPDF 1.28.7 behoben (kein Befund); für 1.28.6 erkannt",
      ("CVE-2026-112036", "mupdf") not in rid
      and any(f["id"] == "CVE-2026-112036" for f in cc.evaluate(db, dict(real_comps, mupdf={"version": "1.28.6"}),
                                                                [], {}, today=T)["findings"]))
check("CVE-2026-38076 (jbig2dec) über nachgewiesenen Korrektur-Commit behoben",
      rid.get(("CVE-2026-38076", "jbig2dec"), {}).get("status", "").startswith("behoben"),
      rid.get(("CVE-2026-38076", "jbig2dec")))
check("FreeType 2.15.0: CVE-2026-95512 nicht mehr zutreffend; mit 2.14.3 erkannt",
      ("CVE-2026-95512", "freetype") not in rid
      and any(f["id"] == "CVE-2026-95512" for f in cc.evaluate(db, dict(real_comps, freetype={"version": "2.14.3"}),
                                                               [], {}, today=T)["findings"]))
check("Echte Liste: keine blockierenden Befunde (alle hohen/unbekannten mit gültiger, begründeter Ausnahme)",
      not [f for f in real["findings"] if f["blocking"]],
      [(f["id"], f["component"]) for f in real["findings"] if f["blocking"]])
bp = read("build.py")
check("build.py: CVE-Prüfung vor dem Bauen, Ergebnis in SBOM, Engine-Prüfung vorher",
      "CVE_REPORT = run_cve_check()" in bp and "bom[\"vulnerabilities\"]" in bp
      and bp.index("ENGINE = verify_engine()") < bp.index("CVE_REPORT = run_cve_check()")
      < bp.index("    build_app(version)"))

# =========================================================================
print("\n== D: CVE-2026-112036 – behoben und Signier-Funktionen trotzdem gesperrt ==")
import engine  # noqa: E402  (Prüfstand: Engine-Modul im Testprozess)
check("Signier-Funktionen der PDF-Engine beim Laden gesperrt", engine.SIGNING_FUNCTIONS_BLOCKED >= 4,
      engine.SIGNING_FUNCTIONS_BLOCKED)
blocked = []
for name in ("pdf_sign_signature", "pdf_sign_signature_with_appearance", "pdf_signature_set_value",
             "ll_pdf_sign_signature", "ll_pdf_signature_set_value"):
    try:
        getattr(fz.mupdf, name)(None, None, None)
        blocked.append((name, False))
    except sec.SecurityError:
        blocked.append((name, True))
    except Exception as ex:
        blocked.append((name, type(ex).__name__))
check("Aufruf (auch Low-Level) wird abgewiesen", all(b is True for _, b in blocked), blocked)
src = "".join(read(f) for f in ("pdf_editor.py", "dialogs.py", "security.py", "boxes.py", "textengine.py",
                                "formula.py", "theme.py", "engine.py", "service.py", "client.py"))
check("Quelltext ruft keine Signier-Funktion auf",
      not re.search(r"mupdf\.(ll_)?pdf_(sign_signature|signature_set_value)\(", src))
app = QApplication.instance() or QApplication(sys.argv)
MSG = ts.quiet_messageboxes()
pe.ORG, pe.APP_NAME = "Timo-Test", "PDF Editor Test"
w = pe.MainWindow()
w.settings = QSettings("Timo-Test", "PDF Editor Test")
d = fz.open()
pg = d.new_page()
pg.insert_text((72, 100), "Signaturfeld-Test", fontsize=12)
lk = d.get_new_xref()
d.update_object(lk, "<< /Type /SigFieldLock /Action /Include /Fields [(Text1)] >>")
wid = d.get_new_xref()
d.update_object(wid, "<< /Type /Annot /Subtype /Widget /FT /Sig /T (Signatur1) /Rect [72 600 272 650] /F 4 "
                     "/P %d 0 R /Lock %d 0 R >>" % (pg.xref, lk))
d.xref_set_key(pg.xref, "Annots", "[%d 0 R]" % wid)
d.xref_set_key(d.pdf_catalog(), "AcroForm", "<< /Fields [%d 0 R] /SigFlags 3 >>" % wid)
d.save(path("sig.pdf"))
t0 = time.time()
ok_open = w.open_file(path("sig.pdf"))
img, _sc = w.render_image(0, 1.0) if ok_open else (None, 0)
added = w.mutate("add_note", pno=0, point=[72.0, 300.0], text="bearbeitet") if ok_open else None
saved = w.save_as_path(path("sig_out.pdf")) if hasattr(w, "save_as_path") else None
if saved is None and ok_open:
    w.path = path("sig_out.pdf")
    saved = w.save()
chk = fz.open(path("sig_out.pdf")) if os.path.exists(path("sig_out.pdf")) else None
check("PDF mit Signaturfeld + Sperre: im Dienst geöffnet, dargestellt, bearbeitet, gespeichert",
      ok_open and img is not None and added is not None and chk is not None
      and any(a.info.get("content") == "bearbeitet" for a in chk[0].annots()),
      MSG[-1:] or "%.1f s" % (time.time() - t0))

# =========================================================================
print("\n== E: Nicht erreichbare Qt-Lücken ==")
gui_src = "".join(read(f) for f in ("pdf_editor.py", "dialogs.py", "theme.py", "client.py", "ipc.py", "protocol.py"))
check("Kein QCborValue/QJsonDocument/QCbor* im Quelltext (CVE-2026-105924, CVE-2026-101201)",
      not re.search(r"QCbor|QJson", gui_src))
check("Kein QtNetwork/QtWebSockets/QtHttpServer/Qt3D/Qt5Compat/QtXml/QtSvg im Quelltext",
      not re.search(r"(from|import)\s+PySide6\.(QtNetwork|QtWebSockets|QtHttpServer|Qt3D\w*|QtCore5Compat|QtXml|"
                    r"QtSvg\w*)|from\s+PySide6\s+import\s+[^\n]*\b(QtNetwork|QtWebSockets|QtHttpServer|Qt3D\w*|"
                    r"QtCore5Compat|QtXml|QtSvg\w*)\b", gui_src))
mods = sorted({e.get("module") for e in db["entries"] if e.get("module") and e.get("exception")})
low_bp = bp.lower()
LIBNAME = {"QtNetwork": "qt6network", "QtHttpServer": "qt6httpserver", "QtWebSockets": "qt6websockets",
           "Qt3D": "qt63d", "Qt5Compat": "qt6core5compat", "QtXml": "qt6xml", "QtMultimedia": "qt6multimedia"}
check("Qt-Module mit Ausnahme in der CVE-Liste sind im Bundle verboten (Build bricht ab)",
      mods and all('"%s"' % LIBNAME.get(m, "?") in low_bp for m in mods), mods)
loaded = [m for m in sys.modules if m.startswith("PySide6.") and m.split(".")[1] in
          ("QtNetwork", "QtWebSockets", "QtHttpServer", "Qt3DCore", "QtCore5Compat", "QtXml", "QtSvg")]
check("Programm lädt keines dieser Module", not loaded, loaded)

# =========================================================================
print("\n== F: Ungewöhnlich grosse PDFs (im Dienst) ==")
big = fz.open()
for i in range(3000):
    big.new_page(width=200, height=200).insert_text((20, 50), "Seite %d" % (i + 1), fontsize=10)
big.save(path("viele_seiten.pdf"), garbage=1, deflate=True)
t0 = time.time()
ok_big = w.open_file(path("viele_seiten.pdf")) and w.doc and len(w.doc.pages) == 3000
check("3000 Seiten: im Dienst geprüft und geöffnet", ok_big, MSG[-1:] or "%.1f s" % (time.time() - t0))
huge = fz.open()
hp = huge.new_page(width=14400, height=14400)                    # grösste erlaubte PDF-Seite (200 × 200 Zoll)
hp.insert_text((100, 200), "Riesige Seite", fontsize=200)
huge.save(path("riesig.pdf"))
ok_huge = w.open_file(path("riesig.pdf"))
img, sc = w.render_image(0, 4.0) if ok_huge else (None, 0)
check("Riesige Seite (14'400 pt): Darstellung auf die Pixel-Grenze verkleinert",
      img is not None and img.width() * img.height() <= sec.MAX_RENDER_PIXELS and 0 < sc < 4.0,
      img is not None and "%d × %d Pixel, Massstab %.2f" % (img.width(), img.height(), sc))
objs = fz.open()
objs.new_page()
for i in range(20000):
    x = objs.get_new_xref()
    objs.update_object(x, "<< /Nr %d >>" % i)
objs.save(path("viele_objekte.pdf"))
check("20'000 zusätzliche Objekte: verarbeitet", w.open_file(path("viele_objekte.pdf")), MSG[-1:])
w.svc.shutdown()
sys.exit(ts.finish(WORK))
