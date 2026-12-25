# -*- coding: utf-8 -*-
"""Bilder zu «Text einfügen» (N): Text ohne Umbruch darf nicht über Bild/Seitenrand hinauslaufen.
Aufruf: python tests/shots_n_text.py <Ordner>"""
import os, sys
OUT = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe, theme  # noqa: E402,E401
fz = ts.engine()
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

os.makedirs(OUT, exist_ok=True)
pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv); app.setStyle("Fusion")
d = fz.open(); pg = d.new_page(width=595, height=300)
pix = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 80, 60)); pix.set_rect(pix.irect, (230, 140, 60))
pg.insert_image(fz.Rect(330, 40, 410, 100), pixmap=pix)
d.save("n.pdf")
w = pe.MainWindow(); w.resize(1300, 600); w.show()
assert w.open_file(os.path.join(_WORK, "n.pdf"))


def settle(n=8):
    for _ in range(n):
        QTest.qWait(30); app.processEvents()


settle(10)
w.view.set_zoom(1.0); settle()
LONG = "Dieser neue Text ist viel länger als der Platz neben dem Bild"


def fake(text):
    def f(title, mode, **kw):
        return {"segs": [[text, False, False, 0]], "text": text, "size": 12, "font": {"family": "sans"},
                "color": (0, 0, 0), "align": 0, "deleted": False}
    return f


def shot(name):
    w.view.select_obj(None); settle(12)
    w.view.viewport().grab().save(os.path.join(OUT, name + ".png"))


w._text_dialog = fake(LONG)
w.add_text_at(0, fz.Point(100, 70)); shot("dialog_neben_bild")             # Dialog: neben dem Bild
w.start_inline_text(0, fz.Point(300, 200)); settle()
w.inline_edit.insertPlainText("Direkt getippt bis zum rechten Seitenrand und noch weiter darüber hinaus")
settle(); w.finish_inline_text(); shot("tippen_seitenrand")                 # direktes Tippen am Seitenrand
print("fertig", OUT)
