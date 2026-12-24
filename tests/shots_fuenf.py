# -*- coding: utf-8 -*-
"""Fünf Punkte (Werkzeugleiste ⋯, Fokus, schmale Seitenleiste, Englisch, Kleinigkeiten). Aufruf: python tests/shots_fuenf.py <Ordner>"""
import os, sys
OUT = os.path.abspath(sys.argv[1])           # vor dem Wechsel ins Arbeitsverzeichnis festhalten
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import theme  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

out = OUT
os.makedirs(out, exist_ok=True)
pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
d = fz.open()
for i in range(12):
    d.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
d.save("fuenf_in.pdf")
w = pe.MainWindow(); w.resize(1389, 800); w.show()
assert w.open_file(os.path.join(_WORK, "fuenf_in.pdf")); QTest.qWait(400)


def settle(wd, ht=800):
    for _ in range(3):
        w.resize(wd, ht); QTest.qWait(200)


def snap(name, crop=None):
    img = w.grab()
    if crop:
        img = img.copy(*crop)
    img.save(os.path.join(out, name + ".png"))


for key in ("classic", "twobar"):
    w.set_design(key); settle(1389); settle(w.minimumWidth())
    snap("%s_min_%d" % (key, w.width()), (0, 0, w.width(), 160))
w.set_design("sidebar")
for wd in (1389, 900, 700):
    settle(wd); snap("sidebar_%d" % wd)
for key in ("palette", "ribbon"):
    w.set_design(key); settle(1100)
    w.statusBar().showMessage("Ein sehr langer Hinweis in der Statusleiste " * 6, 0); QTest.qWait(100)
    snap("status_%s" % key, (0, w.height() - 40, w.width(), 40))
w.statusBar().clearMessage()
w.set_design("lime"); settle(700)
w.view.goto_page(9); QTest.qWait(500)
snap("pillen_700_seite10")
w.set_design("classic"); settle(1389)
w.set_design("palette"); settle(1389)
if os.environ.get("EN"):
    pass
print("fertig", out)
