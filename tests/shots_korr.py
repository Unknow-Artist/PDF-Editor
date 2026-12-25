# -*- coding: utf-8 -*-
"""Bilder zu den zwei Korrekturen (Schriftliste/Knöpfe englisch, einzeiliger Text wächst). Aufruf: python tests/shots_korr.py <Ordner>"""
import os, sys
OUT = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import dialogs, pdf_editor as pe, theme  # noqa: E402,E401
fz = ts.engine()
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

os.makedirs(OUT, exist_ok=True)
pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv); app.setStyle("Fusion")
theme.set_language("en"); theme.install_language_hooks(app)
d = fz.open(); pg = d.new_page(width=595, height=300)
pg.insert_text((72, 60), "Short", fontsize=12, fontname="helv")
pg.insert_text((72, 120), "Middle", fontsize=12, fontname="helv"); pg.insert_text((300, 120), "RIGHT", fontsize=12, fontname="helv")
d.save("k.pdf")
w = pe.MainWindow(); w.resize(1000, 600); w.show()
assert w.open_file(os.path.join(_WORK, "k.pdf"))


def settle(n=8):
    for _ in range(n):
        QTest.qWait(30); app.processEvents()


settle(10)
dlg = dialogs.TextDialog(w, "Text", mode="add", missing_fn=lambda *a: [])
dlg.show(); settle(); dlg.font.showPopup(); settle()
dlg.grab().save(os.path.join(OUT, "englisch_text_dialog.png"))
dlg.font.hidePopup(); dlg.close()
w.view.set_zoom(1.5); settle()


def fake(text):
    def f(title, mode, **kw):
        return {"segs": [[text, False, False, 0]], "text": text, "size": kw.get("size", 12), "font": kw["font_spec"],
                "color": (0, 0, 0), "align": 0, "deleted": False}
    return f


for name, pt, txt in (("kurz_waechst", (76, 56), "Short text that is now much longer than before"),
                      ("bis_naechster_inhalt", (76, 116), "Middle text that is much longer and has to wrap before RIGHT")):
    w._text_dialog = fake(txt)
    w.edit_text_at(0, fz.Point(*pt)); settle(12)
    w.view.select_obj(None); settle()
    w.view.viewport().grab().save(os.path.join(OUT, name + ".png"))
print("fertig", OUT)
