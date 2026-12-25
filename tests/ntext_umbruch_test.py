# -*- coding: utf-8 -*-
"""
«Text einfügen» (N), Text ohne Umbruch (2.2.0, Korrektur): beim Anlegen (Dialog und direktes Tippen) und beim Bearbeiten
im Dialog darf der Text nicht über Bilder, anderen Text oder den rechten Seitenrand hinauslaufen. Er wächst nach rechts bis
zum nächsten Inhalt/Seitenrand und bricht dann um. Selbst gesetzte Zeilenumbrüche bleiben. Passt der Text, bleibt er
ein Feld ohne Umbruch. Auch auf gedrehten Seiten; Rückgängig stellt den Zustand davor her.
Offscreen, nur selbst erzeugte Testkopien. Aufruf: python tests/ntext_umbruch_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-ntext-")
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import geom  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(78), info)


pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)


def settle(n=8):
    for _ in range(n):
        QTest.qWait(25)
        app.processEvents()


# Beide Seiten: hohes Bild rechts neben dem Schreibbereich (in der Ansicht 300..380 × 80..480); Seite 1 ist um 90° gedreht
pix = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 80, 60))
pix.set_rect(pix.irect, (230, 140, 60))
d = fz.open()
IMGS = []
VIEW_IMG = fz.Rect(300, 80, 380, 480)
for rot in (0, 90):
    pg = d.new_page(width=595, height=842)
    pg.set_rotation(rot)
    pg.insert_image(VIEW_IMG * pg.derotation_matrix, pixmap=pix, keep_proportion=False)
    IMGS.append(fz.Rect(pg.get_image_info()[0]["bbox"]))
d.save("n.pdf")
w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1100, 900)
w.show()
assert w.open_file(os.path.join(_WORK, "n.pdf"))
settle(12)
LONG = "Dieser neue Text ist viel länger als der Platz neben dem Bild und muss darum umbrechen"


def fake(text):
    def f(title, mode, **kw):
        return {"segs": [[text, False, False, 0]], "text": text, "size": kw.get("size", 12),
                "font": kw.get("font_spec") or {"family": "sans"}, "color": (0, 0, 0), "align": 0, "deleted": False}
    return f


def tboxes(pno):
    return [b for b in w.boxes(pno) if b.data["kind"] == "text"]


def newest(pno, before):
    new = [b for b in tboxes(pno) if b.name not in before]
    return new[-1] if new else None


def vr(pno, b):
    """Feld in Ansichtskoordinaten."""
    return w.doc[pno].page_rect_to_view(b.rect)


def img_view(pno):
    return w.doc[pno].page_rect_to_view(IMGS[pno])


def click(pno, vx, vy):
    """Klickstelle in Seitenkoordinaten (wie von der Ansicht geliefert) aus Ansichtskoordinaten."""
    return fz.Point(*tuple(geom.Point(vx, vy) * w.doc[pno].derotation_matrix))


def add(pno, vx, vy, text):
    before = {b.name for b in tboxes(pno)}
    w._text_dialog = fake(text)
    w.add_text_at(pno, click(pno, vx, vy))
    settle()
    return newest(pno, before)


def type_inline(pno, vx, vy, text):
    before = {b.name for b in tboxes(pno)}
    w.start_inline_text(pno, click(pno, vx, vy))
    settle(4)
    w.inline_edit.insertPlainText(text)
    settle(4)
    w.finish_inline_text()
    settle()
    return newest(pno, before)


LINE = 21          # eine Zeile 12 pt ≈ 21 pt Feldhöhe


for pno, tag in ((0, "Seite 0°"), (1, "Seite 90°")):
    print("\n== %s ==" % tag)
    iv = img_view(pno)
    vw = w.doc[pno].rect.width
    x0 = iv.x0 - 230
    row = [iv.y0 + 10 + 85 * k for k in range(5)]
    # 1  kurzer Text neben dem Bild: bleibt ein Feld ohne Umbruch
    b2 = add(pno, x0, row[0], "Kurz")
    r2 = vr(pno, b2) if b2 else None
    check("%s kurzer Text: bleibt ein Feld ohne Umbruch (wrap=%s)" % (tag, b2.data.get("wrap") if b2 else "?"),
          b2 is not None and not b2.data.get("wrap") and r2.height <= LINE + 2 and r2.width < 80, r2)
    # 2  Dialog: langer Text neben dem Bild
    b = add(pno, x0, row[1], LONG)
    r = vr(pno, b) if b else None
    check("%s Dialog neben Bild: Feld endet vor dem Bild (x1 %.0f, Bild %.0f)" % (tag, r.x1 if r else 0, iv.x0),
          r is not None and r.x1 <= iv.x0 - 3, r)
    check("%s Dialog neben Bild: Text bricht um (%.0f pt hoch)" % (tag, r.height if r else 0), r is not None and r.height > LINE + 8, r)
    check("%s Dialog neben Bild: Feld beginnt an der Klickstelle (x0 %.0f)" % (tag, r.x0 if r else 0), r is not None and abs(r.x0 - x0) <= 2, r)
    # 3  selbst gesetzte Zeilenumbrüche bleiben erhalten
    b3 = add(pno, x0, row[2], "Anfang\n" + LONG)
    r3 = vr(pno, b3) if b3 else None
    check("%s Zeilenumbruch bleibt: «Anfang» steht allein (%.0f pt hoch, mind. 3 Zeilen)" % (tag, r3.height if r3 else 0),
          r3 is not None and r3.height > 2 * 15 + 12 + 8 and r3.x1 <= iv.x0 - 3, r3)
    b3b = add(pno, x0, row[3] + 40, "Erste Zeile\nZweite Zeile")
    r3b = vr(pno, b3b) if b3b else None
    check("%s Zeilenumbruch, Platz genug: zwei Zeilen, kein Umbruch (wrap=%s, %.0f pt hoch)" % (tag, b3b.data.get("wrap") if b3b else "?", r3b.height if r3b else 0),
          b3b is not None and not b3b.data.get("wrap") and 2 * 15 < r3b.height < 3 * 15 + 8, r3b)
    # 4  direktes Tippen neben dem Bild
    b5 = type_inline(pno, x0, row[4] - 10, LONG)
    r5 = vr(pno, b5) if b5 else None
    check("%s Tippen neben Bild: Feld endet vor dem Bild (x1 %.0f)" % (tag, r5.x1 if r5 else 0),
          r5 is not None and r5.x1 <= iv.x0 - 3 and r5.height > LINE + 8, r5)
    # 5  direktes Tippen am Seitenrand (unterhalb des Bildes)
    b4 = type_inline(pno, vw - 200, iv.y1 + 25, "Direkt getippt bis zum rechten Seitenrand und noch weiter darüber hinaus")
    r4 = vr(pno, b4) if b4 else None
    check("%s Tippen am Rand: Feld bleibt auf der Seite (x1 %.0f von %.0f)" % (tag, r4.x1 if r4 else 0, vw),
          r4 is not None and r4.x1 <= vw - 4 and r4.x1 >= vw - 20, r4)
    check("%s Tippen am Rand: Text bricht um (%.0f pt hoch)" % (tag, r4.height if r4 else 0), r4 is not None and r4.height > LINE + 8, r4)
    # 6  bestehendes Feld ohne Umbruch im Dialog verlängern
    w._text_dialog = fake(LONG)
    w.edit_box(pno, b2)
    settle()
    b6 = next((b for b in tboxes(pno) if abs(vr(pno, b).x0 - x0) <= 2 and abs(vr(pno, b).y0 - r2.y0) <= 2), None)
    r6 = vr(pno, b6) if b6 else None
    check("%s Bearbeiten: langer Text stoppt vor dem Bild (x1 %.0f)" % (tag, r6.x1 if r6 else 0),
          r6 is not None and r6.x1 <= iv.x0 - 3 and r6.height > LINE + 8, r6)
    # 7  Rückgängig
    w.undo()
    settle()
    b7 = next((b for b in tboxes(pno) if abs(vr(pno, b).x0 - x0) <= 2 and abs(vr(pno, b).y0 - r2.y0) <= 2), None)
    r7 = vr(pno, b7) if b7 else None
    check("%s Rückgängig: wieder der kurze Text ohne Umbruch (%.0f pt breit)" % (tag, r7.width if r7 else 0),
          r7 is not None and r7.width < 80 and not b7.data.get("wrap"), r7)
    n_before = len(tboxes(pno))
    w.undo()
    settle()
    check("%s Rückgängig entfernt das zuletzt getippte Feld (%d -> %d Felder)" % (tag, n_before, len(tboxes(pno))), len(tboxes(pno)) == n_before - 1)

# ein Textfeld mit Rahmen (Feld mit fester Breite) bleibt unverändert
print("\n== Felder mit fester Breite bleiben ==")
before = {b.name for b in tboxes(0)}
rect = fz.Rect(60, 400, 260, 470)
w._text_dialog = lambda title, mode, **kw: {"segs": [[LONG, False, False, 0]], "text": LONG, "size": 12, "font": {"family": "sans"},
                                            "color": (0, 0, 0), "align": 0, "deleted": False, "autofit": False, "border": None,
                                            "fill": None, "border_width": 1, "border_hex": None, "fill_hex": None}
w.add_textbox(0, rect, fz.Point(60, 400))
settle()
bb = newest(0, before)
check("Textfeld aufziehen: Breite bleibt wie aufgezogen (%.0f pt)" % (bb.rect.width if bb else 0), bb is not None and abs(bb.rect.width - 200) <= 1.5)

for win in list(pe.OPEN_WINDOWS):
    win.modified = False
    try:
        win.svc.shutdown()
    except Exception:
        pass
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
