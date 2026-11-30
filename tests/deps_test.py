# -*- coding: utf-8 -*-
"""
Tests zur Abhängigkeitssicherheit (ab 1.9.3):
  A  Abhängigkeitsdateien: feste Versionen, SHA-256, nur PyPI, Python-Mindestversion passt zu allen Paketen
  B  Getestete Versionen = festgelegte Versionen
  C  CVE-Prüfung (cve_check.py): Versionsbereiche, Schweregrade, Ausnahmen, Release-Blockade, fail-closed
  D  CVE-2026-112036: Signier-Funktionen der PDF-Engine gesperrt; PDF mit Signaturfeld + Sperre wird
     trotzdem sicher geöffnet, dargestellt, bearbeitet und gespeichert
  E  Nicht erreichbare Qt-Lücken: kein QCborValue/QJsonDocument/QtNetwork im Quelltext, Module im Bundle gesperrt
  F  Ungewöhnlich grosse PDFs (viele Seiten, riesige Seite, viele Objekte) – ohne Absturz, mit Grenzen
Nur selbst erzeugte Testdateien in einem temporären Ordner, ohne Netzwerk. Aufruf: python tests/deps_test.py
"""
import datetime
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
_WORK = tempfile.mkdtemp(prefix="pdfeditor-deps-")
os.chdir(_WORK)

import security as sec  # noqa: E402
sec.block_network()
import pymupdf as fz  # noqa: E402
fz.TOOLS.mupdf_display_errors(False)
fz.TOOLS.mupdf_display_warnings(False)
import cve_check as cc  # noqa: E402

RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(72), str(info)[:110])


def path(n):
    return os.path.join(_WORK, n)


def read(n):
    return open(os.path.join(ROOT, n), encoding="utf-8").read()


# =========================================================================
print("\n== A: Abhängigkeitsdateien ==")
REQ = ("requirements.txt", "requirements-build.txt", "requirements-pip.txt")
pins = {}
problems = []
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
            pins[cur] = {"version": m.group(3), "hashes": [], "file": req}
        for h in re.findall(r"--hash=sha256:([0-9a-f]+)", s):
            if len(h) != 64:
                problems.append("%s: ungültiger Hash" % req)
            elif cur:
                pins[cur]["hashes"].append(h)
check("Alle Pakete mit fester Version (==), keine fremden Quellen/Optionen", not problems, problems)
check("Jedes Paket mit SHA-256-Hash", pins and all(p["hashes"] for p in pins.values()),
      [k for k, p in pins.items() if not p["hashes"]])
need = {"pymupdf", "pyside6-essentials", "shiboken6", "fonttools", "pyinstaller", "pyinstaller-hooks-contrib",
        "altgraph", "packaging", "pefile", "pywin32-ctypes", "setuptools", "pip"}
check("Direkte und indirekte Abhängigkeiten vollständig festgelegt (inkl. pip)", need <= set(pins), need - set(pins))
bat = read("build.bat")
check("build.bat installiert zuerst pip aus requirements-pip.txt, alles mit --require-hashes",
      "-r requirements-pip.txt" in bat and bat.index("-r requirements-pip.txt") < bat.index("-r requirements.txt")
      and bat.count("--require-hashes") >= 2)
check("build.bat: kein anderer Paket-Index (--index-url/--extra-index-url/--find-links)",
      not re.search(r"--index-url|--extra-index-url|--find-links|\s-i\s|\s-f\s", bat))
m = re.search(r"\((3), (\d+)\) <= sys.version_info\[:2\] <= \((3), (\d+)\)", bat)
py_min = (3, int(m.group(2))) if m else None
from importlib import metadata  # noqa: E402
from packaging.specifiers import SpecifierSet  # noqa: E402
bad_py = []
for name in ("pymupdf", "pyside6-essentials", "shiboken6", "fonttools"):
    try:
        rp = metadata.metadata(name).get("Requires-Python") or ""
    except metadata.PackageNotFoundError:
        bad_py.append(name + " nicht installiert")
        continue
    if py_min and rp and "%d.%d" % py_min not in SpecifierSet(rp):
        bad_py.append("%s verlangt %s" % (name, rp))
check("Python-Mindestversion in build.bat (%s) passt zu allen Laufzeitpaketen" % (py_min,), py_min and not bad_py,
      bad_py)
py_max = (3, int(m.group(4))) if m else None
bad_max = []
for name in ("pymupdf", "pyside6-essentials", "shiboken6", "fonttools"):
    try:
        rp = metadata.metadata(name).get("Requires-Python") or ""
    except metadata.PackageNotFoundError:
        continue
    if py_max and rp and "%d.%d" % py_max not in SpecifierSet(rp):
        bad_max.append("%s verlangt %s" % (name, rp))
check("Python-Höchstversion in build.bat (%s) passt zu allen Laufzeitpaketen (1.9.4)" % (py_max,),
      py_max and not bad_max, bad_max)

# =========================================================================
print("\n== B: Getestete Versionen = festgelegte Versionen ==")
mism = []
for name in ("pymupdf", "pyside6-essentials", "shiboken6", "fonttools"):
    try:
        v = metadata.version(name)
    except metadata.PackageNotFoundError:
        v = None
    if v != pins[name]["version"]:
        mism.append("%s %s (festgelegt %s)" % (name, v, pins[name]["version"]))
check("Tests laufen mit genau den festgelegten Laufzeit-Versionen", not mism, mism)
check("PDF-Engine: PyMuPDF %s / MuPDF %s" % (fz.VersionBind, fz.VersionFitz), fz.VersionFitz == "1.28.2")

# =========================================================================
print("\n== C: CVE-Prüfung (cve_check.py) ==")
db = json.loads(read("cve_review.json"))
T = datetime.date(2026, 11, 30)
check("Versionsbereich: 1.28.2 in [1.28.0, 1.28.5], 1.28.6 nicht",
      cc.in_range("1.28.2", {"introduced": "1.28.0", "last_affected": "1.28.5"})
      and not cc.in_range("1.28.6", {"introduced": "1.28.0", "last_affected": "1.28.5"})
      and not cc.in_range("1.27.9", {"introduced": "1.28.0", "last_affected": "1.28.5"})
      and cc.in_range("6.12.0", {"fixed": "6.12.1"}) and not cc.in_range("6.12.1", {"fixed": "6.12.1"}))
check("Schweregrad aus CVSS", [cc.severity_of({"cvss": x}) for x in (9.8, 7.0, 5.3, 2.0)]
      == ["critical", "high", "medium", "low"] and cc.severity_of({}) == "unknown")
good = {"reason": "r", "reviewed_by": "p", "date": "2026-11-01", "expires": "2027-01-01"}
check("Ausnahme: gültig / abgelaufen / unvollständig / ungültiges Datum",
      cc.exception_status(good, T)[0] and not cc.exception_status(dict(good, expires="2026-11-29"), T)[0]
      and not cc.exception_status({"reason": "r"}, T)[0]
      and not cc.exception_status(dict(good, expires="morgen"), T)[0])
fake_db = {"entries": [
    {"id": "CVE-TEST-HIGH", "component": "mupdf", "introduced": "1.28.0", "last_affected": "1.28.5", "cvss": 8.1},
    {"id": "CVE-TEST-MED", "component": "mupdf", "last_affected": "1.28.5", "severity": "medium"},
    {"id": "CVE-TEST-OLD", "component": "mupdf", "last_affected": "1.27.0", "severity": "critical"}]}
comps = {"mupdf": "1.28.2", "python": "3.13.0"}
r_dev = cc.evaluate(fake_db, comps, [], {}, today=T, release=False)
r_rel = cc.evaluate(fake_db, comps, [], {}, today=T, release=True)
ids = {f["id"]: f for f in r_rel["findings"]}
check("Hohe Lücke ohne Ausnahme: Release blockiert, normaler Build nur Warnung",
      r_rel["blocked"] and not r_dev["blocked"] and ids["CVE-TEST-HIGH"]["blocking"])
check("Mittlere Lücke: aufgeführt, blockiert nicht; behobene Lücke: nicht aufgeführt",
      not ids["CVE-TEST-MED"]["blocking"] and "CVE-TEST-OLD" not in ids)
fake_db["entries"][0]["exception"] = good
check("Hohe Lücke mit gültiger, begründeter Ausnahme: Release erlaubt",
      not cc.evaluate(fake_db, comps, [], {}, today=T, release=True)["blocked"])
fake_db["entries"][0]["exception"] = dict(good, expires="2026-11-01")
check("…mit abgelaufener Ausnahme: wieder blockiert", cc.evaluate(fake_db, comps, [], {}, today=T, release=True)["blocked"])
pkgs = [("pip", "25.1.1"), ("fonttools", "4.68.0")]
vul = {"pip": [{"id": "GHSA-6vgw-5pg2-w6jp", "aliases": ["CVE-2026-1703"], "fixed_in": ["26.0"]},
               {"id": "PYSEC-2026-1796", "aliases": ["CVE-2026-1703"], "fixed_in": ["26.0"]},
               {"id": "GHSA-zurueck", "aliases": [], "withdrawn": "2026-01-01"}], "fonttools": []}
r = cc.evaluate({"entries": []}, {}, pkgs, vul, today=T, release=True)
check("PyPI/OSV meldet Lücke (unbekannter Schweregrad): Release blockiert; doppelt/zurückgezogen nur einmal bzw. nicht",
      r["blocked"] and [f["id"] for f in r["findings"]] == ["CVE-2026-1703"]
      and r["findings"][0]["fixed_in"] == ["26.0"], r["findings"])
r = cc.evaluate({"entries": [], "pypi_exceptions": [dict(good, id="CVE-2026-1703")]}, {}, pkgs, vul, today=T,
                release=True)
check("…mit begründeter Ausnahme für diese CVE: erlaubt", not r["blocked"], r["findings"])
r = cc.evaluate({"entries": []}, {}, pkgs, {"pip": OSError("kein Netz"), "fonttools": []}, today=T, release=True,
                online_ok=False)
check("Online-Abfrage fehlgeschlagen: Release blockiert (fail-closed)", r["blocked"] and r["problems"], r["problems"])
db_file = path("db.json")
open(db_file, "w").write(json.dumps({"entries": []}))
r = cc.run(release=True, online=False, db_file=db_file, packages=pkgs, comps={}, log=lambda *a: None)
check("Release mit --cve-offline: blockiert", r["blocked"])
r = cc.run(release=False, online=True, db_file=db_file, packages=pkgs, comps={}, today=T, log=lambda *a: None,
           fetch=lambda n, v: (_ for _ in ()).throw(OSError("offline")))
check("Normaler Build ohne Netz: läuft weiter, Problem wird gemeldet", not r["blocked"] and r["problems"])
open(db_file, "w").write("{kaputt")
try:
    cc.run(release=True, online=False, db_file=db_file, packages=[], comps={}, log=lambda *a: None)
    broken = False
except cc.CveCheckError:
    broken = True
check("Beschädigte cve_review.json: Fehler statt stiller Erfolg", broken)
# echte Liste mit den echten Versionen (ohne Netz: PyPI-Ergebnisse leer vorgegeben)
real = cc.evaluate(db, cc.native_components(), [], {}, today=T, release=True)
rid = {f["id"]: f for f in real["findings"]}
check("Echte Liste: CVE-2026-112036 für MuPDF 1.28.2 erkannt (offen, mittel, nicht erreichbar)",
      rid.get("CVE-2026-112036", {}).get("status") == "offen" and rid["CVE-2026-112036"]["severity"] == "medium"
      and rid["CVE-2026-112036"]["reachable"] is False, rid.get("CVE-2026-112036"))
check("Echte Liste: CVE-2026-3308/-25556/-7233 für 1.28.2 nicht mehr zutreffend",
      not {"CVE-2026-3308", "CVE-2026-25556", "CVE-2026-7233"} & set(rid))
check("Echte Liste: Qt-Lücken der verwendeten Qt-Version nur mit gültiger, begründeter Ausnahme; nichts blockiert",
      all(f["status"] in ("Ausnahme", "unklar") for f in real["findings"] if f["component"] == "qt")
      and not [f for f in real["findings"] if f["blocking"]], [f["id"] for f in real["findings"] if f["blocking"]])
bad_e = [e.get("id") for e in db["entries"] if not (e.get("id") and e.get("component") and e.get("sources")
                                                     and ("severity" in e or "cvss" in e))]
long_exc = []
for e in db["entries"]:
    x = e.get("exception")
    if x and (datetime.date.fromisoformat(x["expires"]) - datetime.date.fromisoformat(x["date"])).days > 366:
        long_exc.append(e["id"])
check("Jeder Eintrag mit Quelle und Schweregrad; Ausnahmen höchstens 1 Jahr gültig", not bad_e and not long_exc,
      (bad_e, long_exc))
bp = read("build.py")
check("build.py: CVE-Prüfung vor dem Bauen, Ergebnis in SBOM", "CVE_REPORT = run_cve_check()" in bp
      and "bom[\"vulnerabilities\"]" in bp and bp.index("run_cve_check()") < bp.index("build_app(version)\n    if"))

# =========================================================================
print("\n== D: CVE-2026-112036 – Signier-Funktionen gesperrt ==")
check("Signier-Funktionen der PDF-Engine beim Laden gesperrt", sec.SIGNING_FUNCTIONS_BLOCKED >= 4,
      sec.SIGNING_FUNCTIONS_BLOCKED)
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
meth = [getattr(fz.mupdf.PdfDocument, n, None) for n in dir(fz.mupdf.PdfDocument) if "sign_signature" in n]
meth += [getattr(fz.mupdf.PdfAnnot, n, None) for n in dir(fz.mupdf.PdfAnnot) if "sign_signature" in n]
check("…auch als Methode der Klassen", meth and all(m is sec._signing_blocked for m in meth), len(meth))
src = "".join(read(f) for f in ("pdf_editor.py", "dialogs.py", "security.py", "boxes.py", "textengine.py",
                                "formula.py", "theme.py"))
_st_a = src.index('sys.argv[1] == "--selftest-security"')
_st_b = src.index("sys.exit(0 if not _fail", _st_a)
src_ohne_selbsttest = src[:_st_a] + src[_st_b:]                 # der Selbsttest ruft absichtlich auf (muss scheitern)
check("Quelltext ruft keine Signier-Funktion auf (ausser dem Sperr-Selbsttest)",
      not re.search(r"mupdf\.(ll_)?pdf_(sign_signature|signature_set_value)", src_ohne_selbsttest)
      and re.search(r"mupdf\.pdf_sign_signature", src[_st_a:_st_b]))
# PDF mit Signaturfeld und Sperr-Wörterbuch (Lock) – wie in Angriffs-PDFs zu CVE-2026-112036, aber harmlos
d = fz.open()
pg = d.new_page()
pg.insert_text((72, 100), "Signaturfeld-Test", fontsize=12)
lock = d.get_new_xref()
d.update_object(lock, "<< /Type /SigFieldLock /Action /Include /Fields [(Text1)] >>")
wid = d.get_new_xref()
d.update_object(wid, "<< /Type /Annot /Subtype /Widget /FT /Sig /T (Signatur1) /Rect [72 600 272 650] /F 4 "
                     "/P %d 0 R /Lock %d 0 R >>" % (pg.xref, lock))
d.xref_set_key(pg.xref, "Annots", "[%d 0 R]" % wid)
d.xref_set_key(d.pdf_catalog(), "AcroForm", "<< /Fields [%d 0 R] /SigFlags 3 >>" % wid)
d.save(path("sig.pdf"))
t0 = time.time()
try:
    info, clean = sec.probe_document(open(path("sig.pdf"), "rb").read())
    opened = sec.open_pdf_bytes(clean)
    pix = opened[0].get_pixmap(dpi=50)
    opened[0].insert_text((72, 300), "bearbeitet", fontsize=12)
    opened.save(path("sig_out.pdf"), garbage=1, deflate=True)
    ok_sig = info.get("limited") is True and pix.width > 0 and "bearbeitet" in fz.open(path("sig_out.pdf"))[0].get_text()
    err = ""
except Exception as ex:
    ok_sig, err = False, "%s: %s" % (type(ex).__name__, ex)
check("PDF mit Signaturfeld + Sperre: Prüfprozess, Öffnen, Darstellen, Bearbeiten, Speichern ohne Absturz",
      ok_sig, err or "%.1f s" % (time.time() - t0))

# =========================================================================
print("\n== E: Nicht erreichbare Qt-Lücken ==")
check("Kein QCborValue/QJsonDocument/QCbor* im Quelltext (CVE-2026-105924, CVE-2026-101201)",
      not re.search(r"QCbor|QJson", src))
check("Kein QtNetwork/QtWebSockets/QtHttpServer/Qt3D/Qt5Compat/QtXml im Quelltext",
      not re.search(r"(from|import)\s+PySide6\.(QtNetwork|QtWebSockets|QtHttpServer|Qt3D\w*|QtCore5Compat|QtXml)|"
                    r"from\s+PySide6\s+import\s+[^\n]*\b(QtNetwork|QtWebSockets|QtHttpServer|Qt3D\w*|QtCore5Compat|QtXml)\b",
                    src))
mods = sorted({e.get("module") for e in db["entries"] if e.get("module") and e.get("exception")})
low_bp = bp.lower()
LIBNAME = {"QtNetwork": "qt6network", "QtHttpServer": "qt6httpserver", "QtWebSockets": "qt6websockets",
           "Qt3D": "qt63d", "Qt5Compat": "qt6core5compat", "QtXml": "qt6xml"}
check("Qt-Module mit Ausnahme in der CVE-Liste sind im Bundle verboten (Build bricht ab)",
      mods and all('"%s"' % LIBNAME.get(m, "?") in low_bp for m in mods), mods)
importlib.import_module("pdf_editor")                     # lädt alle Programm-Module
loaded = [m for m in sys.modules if m.startswith("PySide6.") and m.split(".")[1] in
          ("QtNetwork", "QtWebSockets", "QtHttpServer", "Qt3DCore", "QtCore5Compat", "QtXml")]
check("Programm lädt keines dieser Module", not loaded, loaded)

# =========================================================================
print("\n== F: Ungewöhnlich grosse PDFs ==")
big = fz.open()
for i in range(3000):
    big.new_page(width=200, height=200).insert_text((20, 50), "Seite %d" % (i + 1), fontsize=10)
big.save(path("viele_seiten.pdf"), garbage=1, deflate=True)
t0 = time.time()
try:
    info, clean = sec.probe_document(open(path("viele_seiten.pdf"), "rb").read())
    ok_big = info.get("pages") == 3000 and clean is not None
    err = ""
except sec.SecurityError as ex:
    ok_big, err = False, str(ex)
check("3000 Seiten: im Prüfprozess geprüft und neu geschrieben", ok_big, err or "%.1f s" % (time.time() - t0))
huge = fz.open()
hp = huge.new_page(width=14400, height=14400)                    # grösste erlaubte PDF-Seite (200 × 200 Zoll)
hp.insert_text((100, 200), "Riesige Seite", fontsize=200)
huge.save(path("riesig.pdf"))
try:
    info, clean = sec.probe_document(open(path("riesig.pdf"), "rb").read())
    hd = sec.open_pdf_bytes(clean)
    sc = sec.safe_scale(hd[0].rect, 4.0)
    pix = hd[0].get_pixmap(matrix=fz.Matrix(sc, sc), alpha=False)
    ok_huge = pix.width * pix.height <= sec.MAX_RENDER_PIXELS
    err = "%d × %d Pixel" % (pix.width, pix.height)
except sec.SecurityError as ex:
    ok_huge, err = False, str(ex)
check("Riesige Seite (14'400 pt): Darstellung auf die Pixel-Grenze verkleinert", ok_huge, err)
objs = fz.open()
op = objs.new_page()
for i in range(20000):
    x = objs.get_new_xref()
    objs.update_object(x, "<< /Nr %d >>" % i)
objs.save(path("viele_objekte.pdf"))
old = sec.MAX_OBJECTS
try:
    info, clean = sec.probe_document(open(path("viele_objekte.pdf"), "rb").read())
    ok_obj = clean is not None
except sec.SecurityError:
    ok_obj = False
check("20'000 zusätzliche Objekte: verarbeitet", ok_obj)
real_cmd = sec.probe_command
sec.probe_command = lambda: [sys.executable, "-E", "-s", "-c",
                             "import sys; sys.path.insert(0, %r); import security as s; s.MAX_OBJECTS = 5000; "
                             "sys.exit(s.probe_main())" % ROOT]
try:
    sec.probe_document(open(path("viele_objekte.pdf"), "rb").read())
    limited = False
except sec.SecurityError as ex:
    limited = "komplex" in str(ex)
sec.probe_command = real_cmd
check("…über der Objekt-Grenze: im Prüfprozess abgelehnt", limited)

ok_n = sum(1 for _, c in RESULTS if c)
print("\n%d/%d Tests bestanden" % (ok_n, len(RESULTS)))
shutil.rmtree(_WORK, ignore_errors=True)
sys.exit(0 if ok_n == len(RESULTS) else 1)
