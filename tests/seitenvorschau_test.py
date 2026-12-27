# -*- coding: utf-8 -*-
"""
Seitenvorschau: folgt der Breite der Seitenleiste (60 bis 400), schwebende Kacheln in Limette/Rosa zeigen die Seite,
Griff, Strg+Mausrad, Doppelklick, Speichern der Breite, F4, nur sichtbare/nahe Seiten, kein altes Bild nach Änderungen.
Offscreen, nur selbst erzeugte Testkopien. Aufruf: python tests/seitenvorschau_test.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-vorschau-")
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


src = make("a.pdf", 5)
w = window(src)

print("\n== Liste: Breite ==")
base = w.thumbs.tw
for width in (w.sidebar.minimumWidth(), 340, 460):
    w.set_sidebar_width(width)
    settle()
    tw = w.thumbs.tw
    fill = pe.thumb_clamp(w.thumbs.width() - 2 * w.thumbs.MARGIN -
                          w.thumbs.style().pixelMetric(pe.QStyle.PM_ScrollBarExtent))
    check("Leiste %d px: Vorschau füllt die Breite (%d)" % (width, tw), tw == fill and 60 <= tw <= 400,
          (w.thumbs.width(), tw))
    h0 = w.thumbs.item(0).data(pe.THUMB_H_ROLE)
    h1 = w.thumbs.item(1).data(pe.THUMB_H_ROLE)
    check("Leiste %d px: Hoch- und Querformat behalten ihr Verhältnis" % width,
          abs(h0 / tw - 842 / 595) < .05 and abs(h1 / tw - 595 / 842) < .05, (h0, h1))
    check("Leiste %d px: Bild scharf erzeugt" % width,
          w.thumb_imgs[0].width() >= .9 * tw * max(1.5, w.devicePixelRatioF()), w.thumb_imgs[0].width())
w.set_sidebar_width(300)
w.view.goto_page(2)
settle()
w.set_sidebar_width(460)
settle()
cur = w.thumbs.visualItemRect(w.thumbs.item(2))
check("Aktive Seite bleibt beim Ändern im Bild und markiert",
      w.thumbs.currentRow() == 2 and cur.bottom() > 0 and cur.top() < w.thumbs.viewport().height(), cur)

print("\n== Liste: Griff, Mausrad, F4, Neustart, kleines Fenster ==")
w.set_sidebar_width(pe.SIDEBAR_W)
settle()
before = w.main_split.sizes()[0]
ev = QWheelEvent(QPointF(20, 20), QPointF(20, 20), QPoint(0, 0), QPoint(0, 120), Qt.NoButton, Qt.ControlModifier,
                 Qt.NoScrollPhase, False)
app.sendEvent(w.thumbs.viewport(), ev)
settle(300)
check("Strg+Mausrad vergrössert", w.main_split.sizes()[0] == before + 24, (before, w.main_split.sizes()[0]))
QTest.mouseDClick(w.main_split.handle(1), Qt.LeftButton)
settle(300)
std = max(pe.SIDEBAR_W, w.sidebar.minimumWidth())
check("Doppelklick auf den Griff: Standardbreite", w.main_split.sizes()[0] == std, w.main_split.sizes())
w.set_sidebar_width(450)
settle()
w.a_sidebar.trigger()
settle(300)
w.a_sidebar.trigger()
settle(300)
check("Nach F4 aus und ein: gleiche Breite", w.main_split.sizes()[0] == 450, w.main_split.sizes())
w.resize(760, 700)
settle()
check("Kleinstes Fenster: Dokument behält Platz", w.main_split.sizes()[1] >= w.DOC_MIN, w.main_split.sizes())
w.main_split.setSizes([450, 300, 0])
w._fit_side_width()
check("Zu wenig Platz: zuerst die Leiste schmaler", sum(w.main_split.sizes()) - w.main_split.sizes()[0] >=
      min(w.DOC_MIN, sum(w.main_split.sizes()) - w.sidebar.minimumWidth()), w.main_split.sizes())
w.resize(1400, 900)
settle()
check("Wieder gross: gewählte Breite zurück", w.main_split.sizes()[0] == 450, w.main_split.sizes())
close(w)
w = window(src)
check("Neustart: Breite wiederhergestellt", w.main_split.sizes()[0] == 450, w.main_split.sizes())

print("\n== Liste: kein altes Bild ==")
check("Seite 1 rot", hue(w.thumb_imgs[0]) == "r")
w.thumbs.setCurrentRow(0)
w.rotate_pages(90)
settle(900)
check("Nach Drehen: Querformat", w.thumbs.item(0).data(pe.THUMB_H_ROLE) < w.thumbs.tw)
w.undo()
settle(900)
check("Nach Rückgängig: Hochformat", w.thumbs.item(0).data(pe.THUMB_H_ROLE) > w.thumbs.tw)
close(w)

print("\n== Limette und Rosa: Kacheln ==")
for design in ("lime", "pink"):
    w = window(src, oberflaeche={"lime": "limette", "pink": "rosa"}[design])
    tiles = w._page_tiles
    check("%s: keine Reiter-Leiste, Box sichtbar" % design, w.sidebar.isHidden() and w.sidebar_strip.isHidden() and
          not w.cw["pagepill"].isHidden() and w.a_sidebar.isChecked())
    check("%s: Kachel zeigt die richtige Seite, keine grosse Zahl" % design,
          [hue(t.image) for t in tiles[:3]] == ["r", "g", "b"] and all(t.text() == "" for t in tiles))
    check("%s: Hoch/Quer im Verhältnis" % design, tiles[0].height() > tiles[1].height(),
          (tiles[0].height(), tiles[1].height()))
    check("%s: aktive Kachel markiert" % design, tiles[0].property("current") is True
          or str(tiles[0].property("current")) == "True")
    for mode, dark in (("dark", True), ("light", False)):
        w.apply_theme(mode)
        settle(900)
        light = w._page_tiles[0].image.pixelColor(5, 5).red() > 200
        check("%s %s: Kachelbild folgt dem Farbmodus" % (design, mode), w._page_tiles[0].night == dark)
    for width in (60, 200, 400):
        w.set_pill_width(width)
        settle(700)
        t = w._page_tiles[0]
        pages = w.cw["pagepill"]
        check("%s Breite %d: Kachel und Leiste wachsen mit" % (design, width),
              t.width() == w.pill_width_shown() + 16 and pages.width() > t.width(), (t.width(), pages.width()))
        low = max(pages.geometry().bottom() - w.cw["f_sub"].geometry().top(), -1)
        check("%s Breite %d: Leiste bleibt über den Werkzeugen" % (design, width), low < 0, low)
    check("%s: gespeichert" % design, int(w.settings.value("pill_thumb_width")) == 400)
    grip = w.cw["pagegrip"]
    QTest.mouseDClick(grip, Qt.LeftButton)
    settle()
    check("%s: Doppelklick auf den Griff = Standard" % design, w.pill_tw == pe.PILL_TW)
    # seit «Reiter-Leiste entfernt»: Lesezeichen im schwebenden Feld, F4 blendet die Box aus und ein
    w._show_side_tab(1)
    settle(300)
    check("%s: Lesezeichen öffnet das Feld, keine Reiter-Leiste" % design, not w.cw["fly"].isHidden() and
          w.sidebar.isHidden())
    w._close_flyout()
    w.a_sidebar.trigger()
    settle(300)
    check("%s: F4 blendet die Box aus" % design, w.cw["pagepill"].isHidden() and w.sidebar.isHidden())
    w.a_sidebar.trigger()
    settle(300)
    check("%s: F4 blendet sie wieder ein, gleiche Breite" % design, not w.cw["pagepill"].isHidden() and
          w.pill_tw == pe.PILL_TW)
    w.apply_theme("light")
    w.thumbs.setCurrentRow(0)
    w.rotate_pages(90)
    settle(900)
    check("%s: nach Drehen Querformat in der Kachel" % design, w._page_tiles[0].height() < w._page_tiles[2].height())
    w.undo()
    settle(900)
    w.a_blank_after.trigger()
    settle(900)
    check("%s: nach Einfügen 6 Kacheln, die neue ist weiss" % design, len(w._page_tiles) == 6 and
          w._page_tiles[1].image is not None and w._page_tiles[1].image.pixelColor(20, 20).green() > 240)
    # die aktive Seite bleibt beim Ändern der Breite im Bild
    w.view.goto_page(w.doc.page_count - 1)
    settle(600)
    for breite in (260, pe.THUMB_MIN, 200):
        w.set_pill_width(breite)
        settle(500)
        t = w._page_tiles[w.doc.page_count - 1]
        sicht = w.cw["pagescroll"].viewport()
        oben = t.mapTo(sicht, t.rect().topLeft()).y()
        check("%s: aktive Seite bei %d px im Bild" % (design, breite),
              oben < sicht.height() and oben + t.height() > 0 and (oben >= -2 or t.height() > sicht.height()),
              (oben, t.height(), sicht.height()))
    w.view.goto_page(0)
    settle(400)
    # Schwärzen: danach darf in keiner Grösse ein altes Vorschaubild übrig bleiben
    dunkel = lambda img: img is not None and img.pixelColor(img.width() // 2, img.height() // 2).value() < 40
    check("%s: vor dem Schwärzen ist die Kachel nicht schwarz" % design, not dunkel(w._page_tiles[0].image))
    w.mark_redaction(0, pe.geom.Rect(20, 20, 575, 822))
    ok = w.apply_redaction_marks(confirm=False)
    settle(1200)
    for breite in (pe.THUMB_MIN, 200):
        w.set_pill_width(breite)
        settle(900)
        check("%s: Kachel bei %d px zeigt die Schwärzung" % (design, breite), ok and dunkel(w._page_tiles[0].image))
        check("%s: Zwischenspeicher bei %d px ohne altes Bild" % (design, breite),
              0 in w.thumb_imgs and dunkel(w.thumb_imgs[0]))
    w._build_thumbs()
    check("%s: beim Neuaufbau kein altes Bild" % design, all(t.image is None for t in w._page_tiles))
    w.settings.setValue("oberflaeche", "klassisch")
    close(w)

print("\n== 1000 Seiten ==")
big = make("big.pdf", 1000)
for design in ("classic", "lime"):
    t0 = time.time()
    w = window(None, oberflaeche={"classic": "klassisch", "lime": "limette"}[design])
    w.open_file(big)
    settle(1500)
    check("%s: nur sichtbare und nahe Seiten erzeugt" % design, 0 < len(w.thumb_imgs) <= 40, len(w.thumb_imgs))
    w.view.goto_page(700)
    settle(1800)
    check("%s: Seite 701 nach Sprung vorhanden" % design, 700 in w.thumb_imgs and len(w.thumb_imgs) <= pe.THUMB_CACHE,
          len(w.thumb_imgs))
    t = time.time()
    if design == "classic":
        w.set_sidebar_width(400)
    else:
        w.set_pill_width(200)
    app.processEvents()
    dt = time.time() - t
    check("%s: Breite ändern unter 1,5 s" % design, dt < 1.5, "%.2f s" % dt)
    w.settings.setValue("oberflaeche", "klassisch")
    close(w)

bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
