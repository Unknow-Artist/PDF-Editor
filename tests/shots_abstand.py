# -*- coding: utf-8 -*-
"""Abstand über und unter der Kopfzeile der Pillen-Designs (Testkopie, offscreen). Aufruf: python tests/shots_abstand.py <Ordner>"""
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
for i in range(3):
    d.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
d.save("abstand_in.pdf")
w = pe.MainWindow(); w.resize(1389, 800); w.show()
assert w.open_file(os.path.join(_WORK, "abstand_in.pdf")); QTest.qWait(400)
for key in ("lime", "pink"):
    w.set_design(key); w.resize(1920, 800); QTest.qWait(250); w.resize(1389, 800); QTest.qWait(400)
    w.grab().copy(0, 0, w.width(), 260).save(os.path.join(out, "%s_1389.png" % key))
    print(key, "oben/unten:", ts.pill_gaps(w))
