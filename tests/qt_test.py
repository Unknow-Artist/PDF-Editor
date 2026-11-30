# -*- coding: utf-8 -*-
"""
Qt-/PySide6-Tests (ab 1.9.4):
  A  Versionen: Qt-Laufzeit = PySide6 = shiboken6 = festgelegte Version (keine Versionsmischung)
  B  CVE-2026-105924 praktisch geprüft: präparierte CBOR-Daten (3 Byte) im eigenen Prozess umwandeln -> kein Absturz;
     dazu der Weg OHNE eigenen API-Aufruf: präparierte Plugin-Datei + QT_DEBUG_PLUGINS (nur mit gcc/ELF)
  C  CVE-Liste: mehrere Versionsbereiche je CVE (Qt-Zweige), Stand für 6.11.3 und 6.12.0,
     jede Qt-Ausnahme mit Modul ist im Bundle verboten
  D  Bundle-Regeln (build.py): Plugin-Positivliste, verbotene Module, Versionsmischung, Byte-Vergleich
  E  Bildformate: nur PNG/JPEG/BMP/GIF/TIFF, am Inhalt erkannt (SVG/TGA/WebP/ICO/XPM … abgewiesen, auch als .png)
  F  Oberfläche: Start, Fenster, Menüs, Werkzeugleisten, Dialoge, Dateiauswahl, gerenderte Seiten, Themes (SVG)
  G  PDF-Prüfprozess: lädt kein Qt; Absturz/Hänger des Prozesses -> Fenster bleibt bedienbar, klare Meldung
  H  Qt-Umgebungsvariablen im fertigen Programm entfernt
Optional (nicht in run_all nötig):
  PDFEDITOR_QT_WHEEL_DIR=<entpacktes Windows-Wheel PySide6-Essentials>  -> echte DLL-Prüfung (pefile)
  PDFEDITOR_QT_GEGENPROBE_PY=<python mit PySide6 6.12.0>                  -> Gegenprobe: dort MUSS es abstürzen
Nur selbst erzeugte Testdateien in einem temporären Ordner, ohne Netzwerk. Aufruf: python tests/qt_test.py
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
_WORK = tempfile.mkdtemp(prefix="pdfeditor-qt-")
os.chdir(_WORK)

import security as sec  # noqa: E402
sec.block_network()
import pymupdf as fz  # noqa: E402
fz.TOOLS.mupdf_display_errors(False)
fz.TOOLS.mupdf_display_warnings(False)
import cve_check as cc  # noqa: E402
import build  # noqa: E402
from importlib import metadata  # noqa: E402
import PySide6  # noqa: E402
import shiboken6  # noqa: E402
from PySide6.QtCore import QLibraryInfo, Qt, qVersion  # noqa: E402
from PySide6.QtGui import QImage, QImageReader, QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QToolBar  # noqa: E402

RESULTS = []
SKIPPED = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(74), str(info)[:120])


def skip(name, why):
    SKIPPED.append(name)
    print("SKIP", name.ljust(74), why)


def path(n):
    return os.path.join(_WORK, n)


def pinned(name):
    txt = open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8").read()
    m = re.search(r"^%s==([^\s\\]+)" % re.escape(name), txt, re.M | re.I)
    return m.group(1) if m else None


def run_py(code, env_extra=None, python=None, timeout=60):
    env = dict(os.environ)
    env.update(env_extra or {})
    p = subprocess.run([python or sys.executable, "-I", "-c", code], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=timeout, env=env)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


# =========================================================================
print("\n== A: Versionen ==")
QT_PIN = pinned("PySide6-Essentials")
check("Festgelegt: PySide6-Essentials = shiboken6", QT_PIN and QT_PIN == pinned("shiboken6"), QT_PIN)
check("Qt-Laufzeit = festgelegte Version", qVersion() == QT_PIN, "qVersion %s, festgelegt %s" % (qVersion(), QT_PIN))
check("QLibraryInfo = PySide6 = shiboken6 = Qt", QLibraryInfo.version().toString() == PySide6.__version__
      == shiboken6.__version__ == qVersion(), (QLibraryInfo.version().toString(), PySide6.__version__,
                                               shiboken6.__version__))
check("Installierte Pakete = festgelegt", metadata.version("PySide6-Essentials") == QT_PIN
      and metadata.version("shiboken6") == QT_PIN)
try:
    others = [d.metadata["Name"] for d in metadata.distributions()
              if (d.metadata["Name"] or "").lower().replace("_", "-") in ("pyside6", "pyside6-addons", "pyqt6", "pyqt5",
                                                                          "pyside2")]
except Exception as ex:
    others = [str(ex)]
check("Keine zweite Qt-Bindung/kein PySide6-Addons installiert", not others, others)

# =========================================================================
print("\n== B: CVE-2026-105924 praktisch ==")
CBOR_CODE = ("from PySide6.QtCore import QCborValue, QByteArray\n"
             "v = QCborValue.fromCbor(QByteArray(bytes.fromhex('d82060')))\n"   # Tag 32 (URL) mit leerem Text
             "print('typ', v.type()); j = v.toJsonValue(); print('json ok', repr(j.toVariant()))\n")
rc, out, err = run_py(CBOR_CODE)
check("Präpariertes CBOR (URL-Tag, leer) -> JSON: kein Absturz", rc == 0 and "json ok" in out,
      "Code %s %s" % (rc, out.strip().replace("\n", " | ")))


def make_evil_plugin(folder, qt_minor):
    """ELF-Bibliothek mit Qt-Plugin-Metadaten (ELF-Note «qt-project!»), deren CBOR einen leeren URL-Tag enthält.
    Wird nie geladen (Qt liest die Metadaten aus der Datei) – nur zum Test."""
    os.makedirs(os.path.join(folder, "imageformats"), exist_ok=True)
    src = os.path.join(folder, "note.c")
    open(src, "w").write(
        '__asm__(".section .note.qtmeta,\\"a\\",@note\\n.balign 8\\n.long 12\\n.long 22\\n.long 0x74510001\\n'
        '.asciz \\"qt-project!\\"\\n.byte 1,6,%d,0\\n'
        '.byte 0xa3,0x02,0x63,0x61,0x2e,0x62,0x03,0x63,0x46,0x6f,0x6f,0x04,0xa1,0x61,0x75,0xd8,0x20,0x60\\n'
        '.balign 4\\n.text\\n");\nint harmless(void) { return 0; }\n' % qt_minor)
    os.makedirs(os.path.join(folder, "imageformats"), exist_ok=True)
    subprocess.run(["gcc", "-shared", "-fPIC", "-o", os.path.join(folder, "imageformats", "libqcvetest.so"), src],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


SCAN_CODE = ("import os; os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
             "from PySide6.QtGui import QGuiApplication, QImageReader\n"
             "app = QGuiApplication([]); print('formate', len(QImageReader.supportedImageFormats()))\n")
plug = path("plugtest")
if sys.platform.startswith("linux") and shutil.which("gcc"):
    try:
        make_evil_plugin(plug, int(QT_PIN.split(".")[1]))
        rc, out, err = run_py(SCAN_CODE, {"QT_PLUGIN_PATH": plug, "QT_DEBUG_PLUGINS": "1"})
        seen = "libqcvetest" in err
        check("Präparierte Plugin-Datei + QT_DEBUG_PLUGINS=1 (ohne eigenen CBOR-Aufruf): kein Absturz",
              rc == 0 and "formate" in out and seen, "Code %s, Datei von Qt gelesen: %s" % (rc, seen))
    except Exception as ex:
        check("Präparierte Plugin-Datei: Test vorbereitet", False, ex)
else:
    skip("Präparierte Plugin-Datei + QT_DEBUG_PLUGINS", "nur unter Linux mit gcc (ELF-Note)")
gp = os.environ.get("PDFEDITOR_QT_GEGENPROBE_PY")
if gp:
    rc, out, err = run_py("from PySide6.QtCore import qVersion; print(qVersion())", python=gp)
    gq = out.strip()
    rc1, _, _ = run_py(CBOR_CODE, python=gp)
    check("Gegenprobe Qt %s: präpariertes CBOR -> Absturz (Lücke vorhanden)" % gq, rc1 != 0, "Code %s" % rc1)
    if sys.platform.startswith("linux") and shutil.which("gcc"):
        plug2 = path("plugtest2")
        make_evil_plugin(plug2, int(gq.split(".")[1]))
        rc2, _, _ = run_py(SCAN_CODE, {"QT_PLUGIN_PATH": plug2, "QT_DEBUG_PLUGINS": "1"}, python=gp)
        rc3, _, _ = run_py(SCAN_CODE, {"QT_PLUGIN_PATH": plug2, "QT_DEBUG_PLUGINS": "0"}, python=gp)
        check("Gegenprobe Qt %s: Plugin-Datei + QT_DEBUG_PLUGINS=1 -> Absturz, ohne Variable kein Absturz" % gq,
              rc2 != 0 and rc3 == 0, "Codes %s / %s" % (rc2, rc3))
else:
    skip("Gegenprobe mit Qt 6.12.0", "PDFEDITOR_QT_GEGENPROBE_PY nicht gesetzt")

# =========================================================================
print("\n== C: CVE-Liste mit Versionsbereichen ==")
db = json.load(open(os.path.join(ROOT, "cve_review.json"), encoding="utf-8"))
E = {e["id"]: e for e in db["entries"]}
r105 = E["CVE-2026-105924"]
check("CVE-2026-105924: 6.11.2 und 6.12.0 betroffen, 6.11.3 / 6.12.1 / 6.8.10 nicht",
      cc.in_range("6.11.2", r105) and cc.in_range("6.12.0", r105) and not cc.in_range("6.11.3", r105)
      and not cc.in_range("6.12.1", r105) and not cc.in_range("6.8.10", r105) and cc.in_range("6.8.9", r105)
      and not cc.in_range("5.11.3", r105))
check("CVE-2026-15037: 6.11.3 betroffen, 6.12.0 nicht", cc.in_range("6.11.3", E["CVE-2026-15037"])
      and not cc.in_range("6.12.0", E["CVE-2026-15037"]))
try:
    cc.in_range("6.11.3", {"id": "X", "affected": []})
    empty_ok = False
except cc.CveCheckError:
    empty_ok = True
check("Leere Bereichsliste: Fehler statt «nicht betroffen»", empty_ok)
T = datetime.date(2026, 11, 30)
qt_entries = [e for e in db["entries"] if e["component"] == "qt"]


def qt_findings(ver):
    rep = cc.evaluate(db, {"qt": ver}, [], {}, today=T, release=True)
    return {f["id"]: f for f in rep["findings"]}, rep


f113, rep113 = qt_findings(QT_PIN)
check("Qt %s: offen nur CVE-2026-15037 (Qt XML) und -116337 (Qt Network), beide mit Ausnahme" % QT_PIN,
      set(f113) == {"CVE-2026-15037", "CVE-2026-116337"} and all(f["status"] == "Ausnahme" for f in f113.values())
      and not rep113["blocked"], sorted(f113))
f120, _ = qt_findings("6.12.0")
check("Gegenprobe Qt 6.12.0: CVE-2026-105924 (Qt Core) offen, ohne Ausnahme",
      f120.get("CVE-2026-105924", {}).get("status") == "offen", sorted(f120))
f121, _ = qt_findings("6.12.1")
check("Qt 6.12.1: keine bekannte Lücke aus der Liste", not f121, sorted(f121))
MODLIB = {"QtNetwork": "qt6network", "QtHttpServer": "qt6httpserver", "QtWebSockets": "qt6websockets",
          "Qt3D": "qt63d", "Qt5Compat": "qt6core5compat", "QtXml": "qt6xml", "QtCoap": "qt6coap",
          "QtQuick": "qt6quick", "QtQuickVectorImage": "qt6quick"}
need = sorted({e["module"] for e in qt_entries if e.get("exception") and e.get("module")})
miss = [m for m in need if MODLIB.get(m) not in build.FORBIDDEN_BUNDLE]
check("Jede Qt-Ausnahme betrifft ein Modul, das im Bundle verboten ist", need and not miss, (need, miss))
check("Kein Qt-Core/Gui/Widgets-Eintrag mit Ausnahme (diese Module sind immer im Programm)",
      not [e["id"] for e in qt_entries if e.get("exception") and e.get("module") in ("QtCore", "QtGui", "QtWidgets")])
check("Jeder Qt-Eintrag mit Versionsbereichen, Quelle, Erreichbarkeits-Begründung",
      all(e.get("affected") and e.get("sources") and e.get("reachability") for e in qt_entries))

# =========================================================================
print("\n== D: Bundle-Regeln (build.py) ==")
app_dir = Path(path("app"))
pdir = app_dir / "_internal" / "PySide6"
names = {"plugins/platforms": ["qwindows.dll", "qminimal.dll", "qoffscreen.dll", "qdirect2d.dll"],
         "plugins/imageformats": ["qjpeg.dll", "qgif.dll", "qtiff.dll", "qsvg.dll", "qtga.dll", "qwebp.dll",
                                  "qico.dll", "qicns.dll", "qwbmp.dll", "qpdf.dll"],
         "plugins/iconengines": ["qsvgicon.dll"], "plugins/styles": ["qmodernwindowsstyle.dll"],
         "plugins/generic": ["qtuiotouchplugin.dll"], "plugins/tls": ["qschannelbackend.dll"],
         "plugins/platforminputcontexts": ["qtvirtualkeyboardplugin.dll"], "plugins/sqldrivers": ["qsqlite.dll"],
         "": ["Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6PrintSupport.dll", "Qt6Svg.dll", "Qt6Xml.dll",
              "Qt6Network.dll", "Qt6Pdf.dll", "Qt6Qml.dll", "Qt6Sql.dll", "opengl32sw.dll", "QtXml.pyd"]}
for sub, files in names.items():
    (pdir / sub).mkdir(parents=True, exist_ok=True)
    for f in files:
        (pdir / sub / f).write_bytes(b"MZtest")
build.prune(app_dir, windows=True)
left = sorted(str(p.relative_to(pdir)).replace("\\", "/") for p in pdir.rglob("*") if p.is_file())
check("Nur erlaubte Qt-Plugins bleiben (qwindows, qjpeg, qgif, qtiff, qsvg)",
      [x for x in left if x.startswith("plugins/")] == ["plugins/imageformats/qgif.dll",
                                                        "plugins/imageformats/qjpeg.dll",
                                                        "plugins/imageformats/qsvg.dll",
                                                        "plugins/imageformats/qtiff.dll",
                                                        "plugins/platforms/qwindows.dll"], left)
check("Nicht benötigte Qt-Module entfernt (Xml, Network, Pdf, Qml, Sql, opengl32sw)",
      [x for x in left if not x.startswith("plugins/")] == ["Qt6Core.dll", "Qt6Gui.dll", "Qt6PrintSupport.dll",
                                                           "Qt6Svg.dll", "Qt6Widgets.dll"], left)
check("Danach keine unerwarteten Plugins, keine verbotenen Dateien",
      not build.unexpected_plugins(app_dir, windows=True)
      and not [p for p in app_dir.rglob("*") if any(x in p.name.lower() for x in build.FORBIDDEN_BUNDLE)])
(pdir / "plugins" / "imageformats" / "qtga.dll").write_bytes(b"MZ")
check("Später hinzugekommenes Plugin wird erkannt (Build bricht ab)",
      build.unexpected_plugins(app_dir, windows=True) == ["_internal/PySide6/plugins/imageformats/qtga.dll"]
      or build.unexpected_plugins(app_dir, windows=True) == ["_internal\\PySide6\\plugins\\imageformats\\qtga.dll"])
check("Linux-Testbuild: Plattform-Plugins des Systems erlaubt, Bildleser trotzdem nur Positivliste",
      build.plugin_allowed("platforms", Path("libqxcb.so"), windows=False)
      and not build.plugin_allowed("imageformats", Path("libqtga.so"), windows=False)
      and build.plugin_allowed("imageformats", Path("libqjpeg.so"), windows=False))
inv = [{"file": "_internal/PySide6/Qt6Core.dll", "file_version": "6.11.3.0", "sha256": "a"},
       {"file": "_internal/PySide6/Qt6Gui.dll", "file_version": "6.12.0.0", "sha256": "b"},
       {"file": "_internal/PySide6/plugins/imageformats/qjpeg.dll", "file_version": "6.10.1.0", "sha256": "c"},
       {"file": "_internal/vcruntime140.dll", "file_version": "14.44.35211.0", "sha256": "d"}]
bad = build.inventory_problems(inv, "6.11.3", "3.13.0")
check("Versionsmischung erkannt (Qt6Gui 6.12.0, qjpeg 6.10.1), Laufzeit-DLLs nicht beanstandet",
      len(bad) == 2 and "Qt6Gui" in bad[0] and "qjpeg" in bad[1], bad)
ref = build.reference_hashes()
key = next((k for k in ref if re.search(r"pyside6/.*(qt6core|libqt6core)", k)), None)
if key:
    inv2 = [{"file": "_internal/" + key, "sha256": ref[key]}, {"file": "_internal/" + key.upper(), "sha256": "0" * 64}]
    hm = build.hash_mismatches(inv2, ref)
    check("Byte-Vergleich mit installiertem PySide6: gleich ok, abweichend erkannt", len(hm) == 1, hm)
else:
    check("Referenz-Hashes der installierten PySide6-Bibliotheken vorhanden", False, len(ref))
wd = os.environ.get("PDFEDITOR_QT_WHEEL_DIR")
if wd:
    sim = Path(path("winsim"))
    src = Path(wd) / "PySide6"
    dst = sim / "_internal" / "PySide6"
    (dst / "plugins").mkdir(parents=True)
    for f in ("Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6PrintSupport.dll", "Qt6Svg.dll", "Qt6Xml.dll",
              "Qt6Network.dll", "pyside6.abi3.dll", "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd", "QtPrintSupport.pyd"):
        shutil.copy2(src / f, dst / f)
    for d in ("generic", "iconengines", "imageformats", "platforms", "styles"):
        shutil.copytree(src / "plugins" / d, dst / "plugins" / d)
    shib = next(Path(wd).rglob("shiboken6.abi3.dll"), None)       # shiboken6-Wheel in denselben Ordner entpacken
    if shib:
        shutil.copy2(shib, sim / "_internal" / "shiboken6.abi3.dll")
    build.prune(sim, windows=True)
    vinv = [{"file": str(f.relative_to(sim)).replace("\\", "/"), "file_version": build._pe_version(f)}
            for f in sim.rglob("*") if f.suffix.lower() in (".dll", ".pyd")]
    vers = sorted({i["file_version"] for i in vinv if i["file_version"] and i["file_version"].startswith("6.")})
    check("Windows-Wheel: alle Qt-DLLs/Plugins Version %s.0" % QT_PIN, vers == [QT_PIN + ".0"], vers)
    check("Windows-Wheel: nach prune keine fehlende Qt-Abhängigkeit (pefile)",
          not build.missing_qt_dependencies(sim), build.missing_qt_dependencies(sim)[:5])
else:
    skip("Echte Windows-DLLs (pefile)", "PDFEDITOR_QT_WHEEL_DIR nicht gesetzt")

# =========================================================================
print("\n== E: Bildformate (am Inhalt erkannt) ==")
app = QApplication.instance() or QApplication(sys.argv)
app.setStyle("Fusion")
img = QImage(40, 30, QImage.Format_RGB32)
img.fill(QColor("#3366cc"))
ok_fmt = []
# Qt kann GIF nur lesen, nicht schreiben -> kleines GIF (1 × 1) als Bytes
GIF = bytes.fromhex("47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b")
open(path("ok.gif"), "wb").write(GIF)
for fmt, ext in (("PNG", "png"), ("JPEG", "jpg"), ("BMP", "bmp"), ("GIF", "gif"), ("TIFF", "tif")):
    fn = path("ok." + ext)
    saved = True if fmt == "GIF" else img.save(fn, fmt)
    size = (1, 1) if fmt == "GIF" else (40, 30)
    try:
        wh = sec.check_image_file(fn)
        q = sec.read_image_file(fn)
        ok_fmt.append((fmt, saved and wh == size and not q.isNull() and q.width() == size[0]))
    except sec.SecurityError as ex:
        ok_fmt.append((fmt, str(ex)))
check("PNG, JPEG, BMP, GIF, TIFF: angenommen und gelesen", all(x is True for _, x in ok_fmt), ok_fmt)
svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="30"><rect width="40" height="30" '
       'fill="red"/></svg>')
rej = []
open(path("tarnung.png"), "w").write(svg)
open(path("bild.svg"), "w").write(svg)
for fmt, ext in (("TGA", "tga"), ("WEBP", "webp"), ("ICO", "ico"), ("XPM", "xpm"), ("PPM", "ppm"),
                 ("XBM", "xbm")):
    if img.save(path("x." + ext), fmt):
        shutil.copy(path("x." + ext), path("x_%s_als.png" % ext))
        rej += [path("x." + ext), path("x_%s_als.png" % ext)]
rej += [path("tarnung.png"), path("bild.svg")]
res = []
for fn in rej:
    try:
        sec.check_image_file(fn)
        res.append((os.path.basename(fn), "ANGENOMMEN"))
    except sec.SecurityError:
        res.append((os.path.basename(fn), "abgewiesen"))
    try:
        sec.read_image_file(fn)
        res.append((os.path.basename(fn), "GELESEN"))
    except sec.SecurityError:
        pass
check("SVG/TGA/WebP/ICO/XPM/PPM/XBM abgewiesen – auch unter dem Namen .png (%d Dateien)" % len(rej),
      len(rej) >= 8 and all(r == "abgewiesen" for _, r in res), [x for x in res if x[1] != "abgewiesen"] or len(res))
open(path("kaputt.png"), "wb").write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 40)
try:
    sec.check_image_file(path("kaputt.png"))
    broken = False
except sec.SecurityError:
    broken = True
check("Beschädigtes PNG: abgewiesen", broken)

# =========================================================================
print("\n== F: Oberfläche ==")
import pdf_editor as pe  # noqa: E402
import dialogs as dg  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
warnings = []
QMessageBox.warning = staticmethod(lambda *a, **k: warnings.append(a[2] if len(a) > 2 else "") or QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
d = fz.open()
for i in range(3):
    pg = d.new_page()
    pg.insert_text((72, 90), "Qt-Test Seite %d" % (i + 1), fontsize=22)
    pg.draw_rect(fz.Rect(72, 120, 300, 220), color=(0, 0, 1), fill=(0.8, 0.9, 1))
d.save(path("qt.pdf"))
w = pe.MainWindow()
w.resize(1300, 860)
w.apply_theme("light")
w.show()
QTest.qWait(150)
check("Hauptfenster startet und ist sichtbar", w.isVisible() and w.width() > 600)
menus = [a.menu() for a in w.menuBar().actions() if a.menu()]
check("Menüleiste: Menüs mit Einträgen", len(menus) >= 4 and all(m.actions() for m in menus),
      [m.title().replace("&", "") for m in menus])
tbs = w.findChildren(QToolBar)
check("Werkzeugleisten mit Aktionen", len(tbs) >= 2 and sum(len(t.actions()) for t in tbs) >= 10,
      "%d Leisten, %d Aktionen" % (len(tbs), sum(len(t.actions()) for t in tbs)))
ok_open = w.open_file(path("qt.pdf"))
QTest.qWait(400)
for pno in range(3):
    w.view.render_page(pno)
pms = [w.view.items[i].pixmap() for i in range(3)]
rendered = [not p.isNull() and p.width() > 100 for p in pms]
im = pms[0].toImage() if not pms[0].isNull() else QImage()
colored = False
if not im.isNull():
    colored = any(QColor(im.pixel(x, y)).blue() > QColor(im.pixel(x, y)).red() + 20
                  for x in range(0, im.width(), 7) for y in range(0, im.height(), 7))
check("PDF geöffnet, Seiten gerendert (Bild nicht leer, Farbfläche sichtbar)", ok_open and all(rendered) and colored,
      rendered)
shot = w.grab().toImage()
check("Fensterdarstellung (Screenshot nicht leer)", not shot.isNull() and shot.width() > 600)
for mode in ("dark", "light"):
    w.apply_theme(mode)
    QTest.qWait(50)
chk = re.search(r"url\(([^)]+check_[0-9a-fA-F]+\.svg)\)", app.styleSheet())
svg_img = QImage(chk.group(1).strip("'\"")) if chk else QImage()
check("Themes hell/dunkel; Häkchen-SVG des Stylesheets lesbar (SVG-Plugin nötig)", chk and not svg_img.isNull(),
      chk.group(1) if chk else "kein SVG im Stylesheet")
dlg_ok = []
for name, make in (("Notiz", lambda: dg.NoteDialog(w, "Text")),
                   ("Formel", lambda: dg.FormulaDialog(w, "a^2+b^2")),
                   ("Unterschrift", lambda: dg.SignatureDialog(w)),
                   ("Wasserzeichen", lambda: dg.WatermarkDialog(w)),
                   ("Seitenzahlen", lambda: dg.PageNumberDialog(w)),
                   ("Passwort", lambda: dg.PasswordDialog(w)),
                   ("Formularfeld", lambda: dg.FormFieldDialog(w, "Feld1")),
                   ("Datenschutz", lambda: dg.PrivacyDialog(w, w.settings)),
                   ("Tastenkürzel", lambda: dg.ShortcutsDialog(w, [("Datei", "Strg+O", "Öffnen")])),
                   ("Bereinigen", lambda: dg.SanitizeDialog(w, intro="Test"))):
    try:
        dl = make()
        dl.show()
        QTest.qWait(20)
        vis = dl.isVisible() and not dl.grab().toImage().isNull()
        dl.reject()
        dlg_ok.append((name, vis))
    except Exception as ex:
        dlg_ok.append((name, "%s: %s" % (type(ex).__name__, ex)))
check("Dialoge öffnen und schliessen (%d)" % len(dlg_ok), all(v is True for _, v in dlg_ok),
      [x for x in dlg_ok if x[1] is not True] or "")
fdlg = QFileDialog(w, "PDF öffnen", _WORK, "PDF-Dateien (*.pdf)")
fdlg.setOption(QFileDialog.DontUseNativeDialog, True)        # Windows-Systemdialog ist hier nicht prüfbar
fdlg.show()
QTest.qWait(300)
from PySide6.QtWidgets import QLineEdit  # noqa: E402
fname = fdlg.findChild(QLineEdit, "fileNameEdit")
if fname is not None:
    fname.setText("qt.pdf")
QTest.qWait(100)
check("Dateiauswahl (Qt-Dialog): öffnet, Filter, Auswahl", fdlg.isVisible() and fdlg.selectedNameFilter()
      == "PDF-Dateien (*.pdf)" and fdlg.selectedFiles() and fdlg.selectedFiles()[0].endswith("qt.pdf"),
      fdlg.selectedFiles())
fdlg.reject()
img.save(path("einfuegen.png"), "PNG")
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path("einfuegen.png"), ""))
nw = len(warnings)
w.prepare_image()
check("«Bild einfügen» mit PNG: ohne Warnung vorbereitet", len(warnings) == nw, warnings[nw:])
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path("tarnung.png"), ""))
w.prepare_image()
check("«Bild einfügen» mit getarntem SVG: Warnung, kein Einfügen", len(warnings) == nw + 1
      and "Bildformat" in warnings[-1], warnings[-1:] if len(warnings) > nw else "keine Warnung")

# =========================================================================
print("\n== G: PDF-Prüfprozess (isolierter PDF-Dienst) ==")
code = ("import sys, atexit; sys.path.insert(0, %r)\n"
        "import security as s\n"
        "atexit.register(lambda: sys.stderr.write('QT=%%s' %% sorted(m for m in sys.modules "
        "if m.startswith('PySide6'))))\n"
        "sys.exit(s.probe_main())\n" % ROOT)
p = subprocess.run([sys.executable, "-I", "-c", code], input=b'{"mode": "open"}\n' + open(path("qt.pdf"), "rb").read(),
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
qt_loaded = re.search(r"QT=(\[.*?\])", p.stderr.decode("utf-8", "replace"))
check("Prüfprozess verarbeitet das PDF und lädt kein Qt", p.returncode == 0 and b"PDFEPROBE2" in p.stdout
      and qt_loaded and qt_loaded.group(1) == "[]", (p.returncode, qt_loaded.group(1) if qt_loaded else "?"))
real_cmd = sec.probe_command
for label, cmd in (("Absturz (Speicherzugriffsfehler)", [sys.executable, "-c", "import os; os._exit(139)"]),
                   ("Abbruch (abort)", [sys.executable, "-c", "import os; os.abort()"]),
                   ("unsinnige Antwort", [sys.executable, "-c", "import sys; sys.stdout.write('PDFEPROBE2\\nxx')"])):
    sec.probe_command = lambda c=cmd: c
    w2 = pe.MainWindow()
    nw = len(warnings)
    try:
        res = w2.open_file(path("qt.pdf"))
        err = ""
    except Exception as ex:
        res, err = "AUSNAHME", "%s: %s" % (type(ex).__name__, ex)
    QTest.qWait(50)
    check("Prüfprozess-%s: GUI bleibt bedienbar, Datei abgelehnt, Meldung" % label,
          res is False and w2.doc is None and len(warnings) == nw + 1 and w2.menuBar().actions(),
          err or (warnings[-1][:90] if len(warnings) > nw else "keine Meldung"))
    w2.close()
sec.probe_command = real_cmd
check("Nach den Fehlern: Prüfprozess wieder normal nutzbar", w.open_file(path("qt.pdf")) is True)

# =========================================================================
print("\n== H: Qt-Umgebungsvariablen ==")
env = {"QT_DEBUG_PLUGINS": "1", "QT_LOGGING_RULES": "qt.core.plugin*=true", "PATH": "x", "QT_PLUGIN_PATH": "y"}
removed = sec.harden_qt_environment(frozen=True, env=env)
check("Fertiges Programm: QT_DEBUG_PLUGINS/QT_LOGGING_RULES entfernt, andere Variablen unverändert",
      sorted(removed) == ["QT_DEBUG_PLUGINS", "QT_LOGGING_RULES"] and env == {"PATH": "x", "QT_PLUGIN_PATH": "y"},
      env)
env = {"QT_DEBUG_PLUGINS": "1"}
check("Entwicklungsumgebung (nicht gebaut): nichts entfernt", sec.harden_qt_environment(frozen=False, env=env) == []
      and env == {"QT_DEBUG_PLUGINS": "1"})
check("main() ruft die Härtung vor QApplication auf", (lambda s: s.index("sec.harden_qt_environment()")
                                                       < s.index("app = QApplication(sys.argv)"))(
    open(os.path.join(ROOT, "pdf_editor.py"), encoding="utf-8").read()))

ok_n = sum(1 for _, c in RESULTS if c)
print("\n%d/%d Tests bestanden%s" % (ok_n, len(RESULTS), (", %d übersprungen" % len(SKIPPED)) if SKIPPED else ""))
w.close()
shutil.rmtree(_WORK, ignore_errors=True)
sys.exit(0 if ok_n == len(RESULTS) else 1)
