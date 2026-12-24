# -*- coding: utf-8 -*-
"""Kopfzeile der Pillen-Designs (Limette, Rosa) bei 1389 px mit geladener Testkopie; misst die Höhen der Elemente.
Aufruf: python tests/shots_pillen.py <Zielordner>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QMessageBox, QFrame, QToolButton  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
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
d.save("pillen_in.pdf")
w = pe.MainWindow(); w.resize(1389, 800); w.show()
assert w.open_file(os.path.join(_WORK, "pillen_in.pdf")); QTest.qWait(400)
for key, name in (("lime", "01_limette"), ("pink", "02_rosa")):
    w.set_design(key); w.resize(1920, 800); QTest.qWait(250); w.resize(1389, 800); QTest.qWait(400)
    w.grab().copy(0, 0, w.width(), 100).save(os.path.join(out, name + ".png"))
    top = w._top_bar
    cy = lambda x: x.mapTo(w, QPoint(0, 0)).y() + x.height() / 2
    items = []
    for f in top.findChildren(QFrame):
        if f.objectName() == "lightPill" and f.isVisible():
            items.append(("Pille", f.width(), f.height(), cy(f)))
    for b in top.findChildren(QToolButton):
        if b.objectName() == "pillSave":
            items.append(("Speichern", b.width(), b.height(), cy(b)))
    items.append(("Zoom", w.width_spin.width(), w.width_spin.height(), cy(w.width_spin)))
    items.append(("Suche/Lupe", w.cmd_field.width(), w.cmd_field.height(), cy(w.cmd_field)))
    for it in sorted(items, key=lambda i: i[3]):
        print(key, "%-10s %3d x %3d  Mittellinie y=%.1f" % it)
