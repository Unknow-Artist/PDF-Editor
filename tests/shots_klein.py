# -*- coding: utf-8 -*-
"""Limette beim Verkleinern (Testkopie, offscreen). Aufruf: python tests/shots_klein.py <Ordner>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
d = fz.open()
for i in range(12):
    d.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
d.save("klein_in.pdf")
w = pe.MainWindow(); w.resize(1389, 900); w.show()
assert w.open_file(os.path.join(_WORK, "klein_in.pdf")); QTest.qWait(400)
w.set_design("lime"); w.resize(1400, 900); QTest.qWait(400)


def settle(wd, ht):
    for _ in range(3):
        w.resize(wd, ht); QTest.qWait(250)


for wd in (1000, 880, 800, "min"):
    for i in range(len(w.cw["modes"].buttons())):
        pass
    if wd == "min":
        settle(1000, 900)
        wd = w.minimumWidth()
        tag = "min_%d" % wd
    else:
        tag = str(wd)
    settle(wd, 900)
    w.grab().save(os.path.join(out, "lime_%s.png" % tag))
    print("lime", tag, "Fenster", w.width(), "x", w.height(), "min", w.minimumWidth(), w.minimumHeight())
settle(1400, 900)
h = w.minimumHeight() or 420
settle(1400, h)
w.grab().save(os.path.join(out, "lime_minhoehe_%d.png" % w.height()))
print("minhoehe", w.height(), w.minimumHeight())
# kleinstes Fenster (Breite und Höhe), und Betriebsart «Einfügen» mit Menü «⋯»
mw = w.minimumWidth()
settle(mw, 900)
w.cw["modes"].button(4).click()
settle(mw, w.minimumHeight())
w.grab().save(os.path.join(out, "lime_minbreite_minhoehe_einfuegen_%dx%d.png" % (w.width(), w.height())))
print("klein", w.width(), w.height(), w.minimumWidth(), w.minimumHeight())
