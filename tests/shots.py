# -*- coding: utf-8 -*-
"""Bildschirmfotos aller Oberflächen bei 1389 px (offscreen, isolierte Einstellungen, Testkopie eines PDFs).
Aufruf: python tests/shots.py <Zielordner>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

NAMES = {"classic": "01_klassisch", "twobar": "02_zwei_werkzeugleisten", "ribbon": "03_buero",
         "sidebar": "04_werkzeugleiste_links", "palette": "05_kompakt", "lime": "06_limette", "pink": "07_rosa"}
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
d = fz.open()
for i in range(3):
    d.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
d.save("shots_in.pdf")
w = pe.MainWindow(); w.resize(1389, 800); w.show()
assert w.open_file(os.path.join(_WORK, "shots_in.pdf")); QTest.qWait(400)
for key, name in NAMES.items():
    if key not in theme.DESIGN_KEYS:
        print("fehlt:", name); continue
    w.set_design(key); w.resize(1920, 800); QTest.qWait(250); w.resize(1389, 800); QTest.qWait(400); w.resize(1389, 800); QTest.qWait(300)
    w.grab().save(os.path.join(out, name + ".png"))
    print("ok", name, w.width(), "Stufe", getattr(w, "_stage", "-"))
