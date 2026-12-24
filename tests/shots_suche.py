# -*- coding: utf-8 -*-
"""Bilder mit geöffneter Suche (Testkopie eines PDFs, offscreen). Aufruf: python tests/shots_suche.py <Zielordner>"""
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
d.save("suche_in.pdf")
w = pe.MainWindow(); w.resize(1389, 800); w.show()
assert w.open_file(os.path.join(_WORK, "suche_in.pdf")); QTest.qWait(400)
for key, width in (("palette", 1389), ("palette", 1000), ("lime", 1389), ("lime", 900)):
    w.set_design(key); w.resize(1920, 800); QTest.qWait(250); w.resize(width, 800); QTest.qWait(400); w.resize(width, 800); QTest.qWait(300)
    w.a_cmd.trigger(); QTest.qWait(100)
    w.cmd_field.edit.setText("Seiten"); QTest.qWait(200)
    w.grab().copy(0, 0, w.width(), 480).save(os.path.join(out, "%s_%d.png" % (key, width)))
    print("ok", key, width, w.width())
    w.cmd_field.deactivate(); QTest.qWait(100)
