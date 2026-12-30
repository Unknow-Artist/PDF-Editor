# -*- coding: utf-8 -*-
"""
Limette/Rosa ohne Reiter-Leiste: nie sichtbar; Seiten-Funktionen direkt an den Kacheln (Menü, Ziehen, Mehrfachauswahl,
PDF hineinziehen), Lesezeichen/Kommentare im schwebenden Feld, F4 = Box ein/aus. Offscreen, nur selbst erzeugte
Testkopien. Aufruf: python tests/pillbox_test.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-pillbox-")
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


from PySide6.QtCore import QMimeData, QUrl  # noqa: E402
from PySide6.QtGui import QContextMenuEvent, QDropEvent  # noqa: E402

QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
src = make("a.pdf", 5)
extra = make("extra.pdf", 2)


def colors(w):
    w._thumb_later.start(0)
    settle(1200)
    return "".join(hue(t.image) if t.image is not None else "?" for t in w._page_tiles)


def rails_hidden(w, label):
    check("%s: keine Reiter-Leiste, kein Pfeil-Streifen, kein Griff" % label,
          w.sidebar.isHidden() and w.sidebar_strip.isHidden() and w.main_split.sizes()[0] == 0,
          (w.sidebar.isHidden(), w.sidebar_strip.isHidden(), w.main_split.sizes()))


print("\n== Nie sichtbar ==")
for design, label in (("limette", "lime"), ("rosa", "pink")):
    for mode in ("light", "dark"):
        for lang in ("de", "en"):
            theme.LANG = lang
            w = window(src, oberflaeche=design, theme=mode, sidebar_visible="true", pill_box_visible="true")
            tag = "%s %s %s" % (label, mode, lang)
            rails_hidden(w, tag)
            w.resize(100, 100)
            settle(600)
            rails_hidden(w, tag + " kleines Fenster")
            f = app.font()
            old = f.pointSizeF()
            f.setPointSize(16)
            app.setFont(f)
            settle(600)
            rails_hidden(w, tag + " 16 pt")
            f.setPointSizeF(old)
            app.setFont(f)
            w.settings.setValue("oberflaeche", "klassisch")
            close(w)
theme.LANG = "de"

print("\n== Wechsel Klassisch -> Rosa -> Klassisch ==")
for want in (True, False):
    w = window(src, sidebar_visible="true" if want else "false", theme="light")
    width = w.main_split.sizes()[0]
    w.set_design("pink")
    settle(600)
    rails_hidden(w, "Wechsel nach Rosa (vorher %s)" % want)
    w.a_sidebar.trigger()
    settle(300)
    w.a_sidebar.trigger()
    settle(300)
    w.set_design("classic")
    settle(600)
    check("zurück in Klassisch: Leiste wie vorher (%s)" % want,
          (not w.sidebar.isHidden()) == want and w.a_sidebar.isChecked() == want and
          (not want or w.main_split.sizes()[0] == width), (w.main_split.sizes(), width))
    check("Lesezeichen und Kommentare zurück in ihren Reitern",
          w.bm_box.parentWidget() is w._bm_page and w.comments.parentWidget() is w._cm_page)
    close(w)

print("\n== Seiten an den Kacheln ==")
for design in ("limette", "rosa"):
    w = window(src, oberflaeche=design, pill_box_visible="true", theme="light")
    start = colors(w)
    check("%s: Ausgang" % design, start == "rgbrg", start)
    menu = w._build_page_menu(2)
    texts = [a.text() for a in menu.actions() if a.text()]
    needed = [w.a_blank_before, w.a_blank_after, w.a_images_pages, w.a_page_up, w.a_page_down, w.a_rot_left,
              w.a_rot_right, w.a_dup, w.a_extract]
    check("%s: Rechtsklick-Menü wie in der Leiste, gilt für die Kachel" % design,
          all(a in menu.actions() for a in needed) and len(menu.actions()) >= 13 and w.selected_pages() == [2], texts)
    shown = []
    real = w._page_menu
    w._page_menu = lambda n, pos: shown.append(n)
    for target in (w._page_tiles[3], w.cw["pagepill"]):
        app.sendEvent(target, QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(5, 5), target.mapToGlobal(QPoint(5, 5))))
    w._page_menu = real
    check("%s: Rechtsklick auf Kachel und Box ruft das Menü auf" % design, shown == [3, None], shown)
    # Mehrfachauswahl
    w.view.goto_page(0)
    settle(300)
    QTest.mouseClick(w._page_tiles[1], Qt.LeftButton)
    settle(300)
    check("%s: Klick wählt und zeigt die Seite" % design, w.selected_pages() == [1] and w.page_spin.value() == 2)
    QTest.mouseClick(w._page_tiles[3], Qt.LeftButton, Qt.ControlModifier)
    check("%s: Strg-Klick fügt hinzu" % design, w.selected_pages() == [1, 3] and
          bool(w._page_tiles[3].property("picked")), w.selected_pages())
    QTest.mouseClick(w._page_tiles[3], Qt.LeftButton, Qt.ControlModifier)
    check("%s: Strg-Klick entfernt" % design, w.selected_pages() == [1], w.selected_pages())
    QTest.mouseClick(w._page_tiles[3], Qt.LeftButton, Qt.ShiftModifier)
    check("%s: Umschalt-Klick wählt den Bereich" % design, w.selected_pages() == [1, 2, 3], w.selected_pages())
    # Aktionen wirken auf die Auswahl, Rückgängig
    w.a_dup.trigger()
    settle(700)
    check("%s: Duplizieren wirkt auf die ausgewählten Seiten" % design, w.doc.page_count == 8, w.doc.page_count)
    w.a_undo.trigger()
    settle(700)
    check("%s: Rückgängig" % design, colors(w) == start)
    w._tile_clicked(0)
    w._build_page_menu(0).actions()[-1].trigger()           # «Seite löschen»
    settle(700)
    check("%s: Löschen trifft die richtige Seite" % design, colors(w) == "gbrg", colors(w))
    w.a_undo.trigger()
    settle(700)
    # Ziehen: Seite 1 ans Ende, dann zwei Seiten an den Anfang
    w._tile_clicked(0)
    w._drop_pages(5)
    settle(700)
    check("%s: Ziehen ans Ende" % design, colors(w) == "gbrgr", colors(w))
    w.a_undo.trigger()
    settle(700)
    check("%s: Ziehen rückgängig" % design, colors(w) == start)
    w._tile_clicked(1)
    w._tile_clicked(2, Qt.ControlModifier)
    w._drop_pages(0)
    settle(700)
    check("%s: zwei Seiten gemeinsam verschieben" % design, colors(w) == "gbrrg" and w.selected_pages() == [0, 1],
          (colors(w), w.selected_pages()))
    w.a_undo.trigger()
    settle(700)
    third = w._page_tiles[2]
    above = third.mapToGlobal(QPoint(third.width() // 2, 2))
    check("%s: Einfügestelle aus der Zeigerhöhe" % design, w._pill_row(above) == 2, w._pill_row(above))
    # PDF in die Box ziehen (echtes Ablege-Ereignis)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(extra)])
    box = w.cw["pagepill"]
    pos = QPointF(third.mapTo(box, QPoint(third.width() // 2, 2)))
    check("%s: Box nimmt Ablagen an" % design, box.acceptDrops() and not any(c.acceptDrops() for c in box.findChildren(pe.PageTile)))
    box.dropEvent(QDropEvent(pos, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier))
    settle(900)
    check("%s: PDF an der Stelle eingefügt" % design, w.doc.page_count == 7 and colors(w)[:5] == "rgrgb", colors(w))
    w.a_undo.trigger()
    settle(700)
    check("%s: Einfügen rückgängig" % design, colors(w) == start, colors(w))
    check("%s: PDF anhängen weiterhin im Menü" % design,
          any(w.a_append_pdf in m.menu().actions() for m in w.menuBar().actions() if m.menu()))

    print("\n== %s: Lesezeichen und Kommentare ==" % design)
    fly, btn = w.cw["fly"], w.cw["flybtns"]
    check("%s: Knöpfe mit Tooltip" % design, btn[1].toolTip() == "Lesezeichen" and btn[2].toolTip() == "Kommentare")
    QTest.mouseClick(btn[1], Qt.LeftButton)
    settle(400)
    box = w.cw["pagepill"]
    check("%s: Klick öffnet das Feld rechts neben der Box" % design, not fly.isHidden() and
          fly.x() >= box.x() + box.width() and fly.isAncestorOf(w.bookmarks) and btn[1].isChecked(),
          (fly.geometry(), box.geometry()))
    check("%s: Fokus im Feld" % design, app.focusWidget() is w.bookmarks, app.focusWidget())
    QTest.mouseClick(btn[1], Qt.LeftButton)
    check("%s: erneuter Klick schliesst" % design, fly.isHidden() and not btn[1].isChecked())
    w._show_side_tab(1)
    w._toc_op([[1, "Kapitel drei", 3]], "x")
    settle(500)
    item = w.bookmarks.topLevelItem(0)
    w.bookmarks.setCurrentItem(item)
    w.bookmarks.setFocus()
    QTest.keyClick(w.bookmarks, Qt.Key_Return)
    settle(300)
    check("%s: Enter springt zum Lesezeichen" % design, w.page_spin.value() == 3 and not fly.isHidden(),
          w.page_spin.value())
    QTest.keyClick(w.bookmarks, Qt.Key_Tab)
    check("%s: Tab erreicht die Lesezeichen-Knöpfe oder bleibt bedienbar" % design,
          app.focusWidget() is not None and app.focusWidget() is not w.bookmarks, app.focusWidget())
    QTest.keyClick(app.focusWidget(), Qt.Key_Escape)
    check("%s: Esc schliesst" % design, fly.isHidden())
    w.a_undo.trigger()
    settle(600)
    check("%s: Lesezeichen rückgängig" % design, w.bookmarks.topLevelItemCount() == 0)
    w.mutate("add_note", pno=1, point=[50, 50], text="Hallo Notiz")
    settle(500)
    w._show_side_tab(2)
    settle(400)
    check("%s: Kommentare im Feld" % design, fly.isAncestorOf(w.comments) and w.comments.count() == 1 and
          "Hallo Notiz" in w.comments.item(0).text())
    w.view.goto_page(0)
    w.comments.setCurrentRow(0)
    QTest.keyClick(w.comments, Qt.Key_Return)
    settle(300)
    check("%s: Kommentar springt zur Seite" % design, w.page_spin.value() == 2, w.page_spin.value())
    QTest.mouseClick(w.view.viewport(), Qt.LeftButton, pos=QPoint(w.view.width() - 40, 40))
    check("%s: Klick daneben schliesst" % design, fly.isHidden())

    w.a_sidebar.trigger()
    settle(300)
    check("%s: F4 blendet die Box aus" % design, box.isHidden() and not w.a_sidebar.isChecked())
    w._show_side_tab(1)
    check("%s: Lesezeichen auch ohne Box" % design, not fly.isHidden() and box.isHidden())
    w._close_flyout()
    w.modified = False
    w.close()
    w = window(src, oberflaeche=design)
    check("%s: Neustart: Box bleibt aus" % design, w.cw["pagepill"].isHidden() and not w.a_sidebar.isChecked())
    rails_hidden(w, "%s nach Neustart" % design)
    w.a_sidebar.trigger()
    settle(300)
    check("%s: F4 blendet sie ein" % design, not w.cw["pagepill"].isHidden())
    w.settings.setValue("oberflaeche", "klassisch")
    close(w)

bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
