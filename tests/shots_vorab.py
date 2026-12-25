# -*- coding: utf-8 -*-
"""Bilder zu den Korrekturen der Vorabversion 2.2.0. Aufruf: python tests/shots_vorab.py <Zielordner>"""
import os, sys
OUT = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
fz = ts.engine()
from PySide6.QtCore import Qt, QPoint, QRect  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

os.makedirs(OUT, exist_ok=True)
pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
d = fz.open()
for i in range(250):
    d.new_page().insert_text((72, 100), "Seite %d" % (i + 1), fontsize=14)
d.save("vs.pdf")
w = pe.MainWindow(); w.resize(1400, 800); w.show()
assert w.open_file(os.path.join(_WORK, "vs.pdf"))


def settle(n=8):
    for _ in range(n):
        QTest.qWait(30); app.processEvents()


def snap(name, crop=None):
    img = w.grab()
    if crop:
        img = img.copy(*[int(round(c * img.devicePixelRatio())) for c in crop])
    img.save(os.path.join(OUT, name + ".png"))


settle(10)
# 1: Eigenschaften-Bereich, Seitenzahl
w.set_design("sidebar"); settle(); w.resize(1400, 800); settle(); w.view.goto_page(119); settle()
r = w.props_host.mapTo(w, QPoint(0, 0))
snap("1_eigenschaften_seite120", (r.x(), w.height() - 120, w.props_host.width(), 120))
# 3: Statusleiste dunkel (Klassisch)
w.set_design("classic"); w.apply_theme("dark"); w.resize(1300, 800); settle()
snap("3_statusleiste_dunkel", (w.width() - 420, w.height() - 30, 420, 30))
w.apply_theme("light"); settle()
# 4: Seitenleiste nach Wechsel der Oberfläche
w.view.goto_page(16); settle(); w.set_design("ribbon"); settle(1)
snap("4_seitenleiste_nach_wechsel", (0, 60, 300, 520))
# 6: Text vor/nach dem Beenden
w.set_design("classic"); w.resize(1200, 900); settle()
v = w.view
for zoom in (1.0, 2.0):
    v.set_zoom(zoom); settle(); w.set_tool(pe.T_ADD); settle(4)
    v.centerOn(v.pt_to_scene(0, fz.Point(100, 150))); settle()
    click = v.mapFromScene(v.pt_to_scene(0, fz.Point(100, 150)))
    QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, click); settle()
    ed = w.inline_edit
    QTest.keyClicks(ed, "Hxg Test"); settle()
    box = QRect(click.x() - 12, click.y() - 12, 200 if zoom < 2 else 300, 70 if zoom < 2 else 110)
    ed.setCursorWidth(0); settle(2)
    v.viewport().grab().copy(box).scaled(box.width() * 3, box.height() * 3).save(os.path.join(OUT, "6_text_%d_beim_tippen.png" % (zoom * 100)))
    QTest.keyClick(ed, Qt.Key_Escape); settle(14); v.select_obj(None); settle()
    v.viewport().grab().copy(box).scaled(box.width() * 3, box.height() * 3).save(os.path.join(OUT, "6_text_%d_nach_beenden.png" % (zoom * 100)))
    w.undo(); settle(4)
print("fertig", OUT)
