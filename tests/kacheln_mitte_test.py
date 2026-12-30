# -*- coding: utf-8 -*-
"""
Limette/Rosa: Seitenkacheln waagrecht mittig in der schwebenden Box (mit und ohne Rollbalken), und die Box beginnt
unter allen sichtbaren Warnbalken. Offscreen, nur selbst erzeugte Testkopien. Aufruf: python tests/kacheln_mitte_test.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-kachelmitte-")
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
fz = ts.engine()
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(80), info)


pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)


def settle(ms=600):
    end = time.time() + ms / 1000
    while time.time() < end:
        QTest.qWait(20)
        app.processEvents()


def make(name, n):
    d = fz.open()
    cols = [(1, 0, 0), (0, .6, 0), (0, 0, 1)]
    for i in range(n):
        land = i % 3 == 1
        p = d.new_page(width=842 if land else 595, height=595 if land else 842)
        p.draw_rect(p.rect, color=None, fill=cols[i % 3])      # jede Seite an ihrer Farbe erkennbar
    path = os.path.join(_WORK, name)
    d.save(path)
    return path


def window(path, **values):
    s = pe.QSettings(pe.ORG, pe.APP_NAME)
    for k, v in {"oberflaeche": "klassisch", **values}.items():
        s.setValue(k, v)
    s.sync()
    w = pe.MainWindow()
    pe.OPEN_WINDOWS.append(w)
    w.show()
    w.resize(1400, 900)                          # nach show: sonst auf den kleinen Testbildschirm begrenzt
    if path:
        w.open_file(path)
    settle(900)
    return w


def hue(img):
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return max((c.red(), "r"), (c.green(), "g"), (c.blue(), "b"))[1]


def close(w):
    w.modified = False
    w.close()


docs = {n: make("m%d.pdf" % n, n) for n in (1, 3, 50)}
pages = None


def x_in(widget, box):
    return widget.mapTo(box, QPoint(0, 0)).x()


def centred(w, label):
    box = w.cw["pagepill"]
    items = list(w._page_tiles[:3]) + [w.cw["pageadd"]]
    gaps = [(x_in(t, box), box.width() - x_in(t, box) - t.width()) for t in items]
    check("%s: links = rechts" % label, all(abs(a - b) <= 1 for a, b in gaps), gaps)
    first = w._page_tiles[0]
    top = first.mapTo(box, QPoint(0, 0)).y()
    if w.cw["pagescroll"].verticalScrollBar().value() == 0:
        check("%s: Abstand oben wie seitlich" % label, abs(top - gaps[0][0]) <= 2, (top, gaps[0][0]))
    bar = w.cw["pagebar"]
    need = w.cw["pagescroll"].verticalScrollBar().maximum() > 0
    check("%s: Rollbalken nur bei Bedarf, neben den Kacheln" % label,
          bar.isVisibleTo(box) == need and (not need or bar.x() >= x_in(first, box) + first.width()),
          (need, bar.x(), x_in(first, box) + first.width()))


def clear_of_banners(w, label):
    box = w.cw["pagepill"]
    hit = []
    for name in ("protect_banner", "mark_banner"):
        b = getattr(w, name)
        if not b.isHidden() and box.geometry().top() < b.mapTo(w.right_host, QPoint(0, b.height())).y():
            hit.append((name, box.geometry().top(), b.mapTo(w.right_host, QPoint(0, b.height())).y()))
    check("%s: Box verdeckt keinen Balken" % label, not hit, hit)
    low = min(x.y() for x in (w.cw["f_color"], w.cw["f_sub"]) if x.geometry().left() < box.geometry().right())
    check("%s: Box endet über den unteren Leisten" % label, box.geometry().bottom() < low,
          (box.geometry().bottom(), low))


for design, label in (("limette", "lime"), ("rosa", "pink")):
    for mode in ("light", "dark"):
        for n, path in docs.items():
            w = window(path, oberflaeche=design, theme=mode, pill_thumb_width=pe.PILL_TW)
            tag = "%s %s %dS" % (label, mode, n)
            centred(w, tag)
            clear_of_banners(w, tag)
            for width in (150, pe.PILL_TW):
                w.set_pill_width(width)
                settle(500)
                centred(w, "%s %dpx" % (tag, width))
            w.settings.setValue("oberflaeche", "klassisch")
            close(w)
    w = window(docs[3], oberflaeche=design)
    w.protected = (["Test: ein sehr langer Grund, damit der Text in einem schmalen Fenster auf mehrere Zeilen umbricht "
                        "und der Balken höher wird"])
    w._update_protect_banner()
    settle(700)
    check("%s: Warnbalken sichtbar" % label, not w.protect_banner.isHidden())
    clear_of_banners(w, "%s geschützt" % label)
    w.resize(760, 100)                          # kleinstmögliche Höhe
    settle(900)
    clear_of_banners(w, "%s geschützt, kleines Fenster" % label)
    centred(w, "%s kleines Fenster" % label)
    check("%s kleines Fenster: eine ganze Kachel passt in die Box" % label,
          w.cw["pagescroll"].viewport().height() >= w._page_tiles[0].height(),
          (w.cw["pagescroll"].viewport().height(), w._page_tiles[0].height()))
    w.resize(1400, 900)
    settle(500)
    w.enable_editing()
    settle(700)
    check("%s: ohne Balken wieder ganz oben" % label, w.cw["pagepill"].y() == 16, w.cw["pagepill"].y())
    w.mark_redaction(0, pe.geom.Rect(50, 50, 200, 200))
    settle(900)
    check("%s: Schwärzungsbalken sichtbar" % label, not w.mark_banner.isHidden())
    clear_of_banners(w, "%s Schwärzung vorgemerkt" % label)
    f = app.font()
    old = f.pointSizeF()
    f.setPointSize(16)
    app.setFont(f)
    w._place_floats()
    settle(900)
    centred(w, "%s Schrift 16 pt" % label)
    clear_of_banners(w, "%s Schrift 16 pt" % label)
    f.setPointSizeF(old)
    app.setFont(f)
    w.settings.setValue("oberflaeche", "klassisch")
    close(w)

bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
