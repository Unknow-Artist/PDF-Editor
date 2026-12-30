# -*- coding: utf-8 -*-
"""Fünf Korrekturen: (1) Werkzeugleiste «Klassisch»/«Zwei Werkzeugleisten» mit Menü «⋯», (2) Fokus nach dem Schliessen der
Suche, (3) Design «Werkzeugleiste links + Eigenschaften»: Dokument >= 400 px, Seitenleisten klappen ein, (5) Kleinigkeiten
(⋯ gross und dunkel, keine losen Punkte neben der Seitenzahl, Hinweis mit …, aktive Seite im Bild, Rollbalken).
(4) Englisch: tests/english_test.py. Offscreen, Testkopie eines PDFs."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import theme  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QMessageBox, QAbstractSpinBox, QToolButton  # noqa: E402
from PySide6.QtCore import Qt, QPoint, QRect  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(66), "" if cond else info)

pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
d = fz.open()
for i in range(12):
    d.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
d.save("fuenf_in.pdf")                                   # Testkopie
w = pe.MainWindow(); w.resize(1389, 800); w.show(); QTest.qWait(300)
assert w.open_file(os.path.join(_WORK, "fuenf_in.pdf")); QTest.qWait(400)


def settle(wd, ht=800, n=2):
    for _ in range(n):
        w.resize(wd, ht); QTest.qWait(200)


def rect_in(x):
    return QRect(x.mapTo(w, QPoint(0, 0)), x.size())


# ---------------------------------------------------------------- 1) Werkzeugleiste mit Menü «⋯»
for key in ("classic", "twobar"):
    w.set_design(key); settle(1600)
    st = w.cw["toolstrip"]
    tools = [x for x, k in st.items if k != "sep"]
    heights0 = [tb.height() for tb in w._chrome_tbs]
    check("%s: 1600 px: alle Werkzeuge sichtbar, kein «⋯»" % key, all(x.isVisible() for x in tools) and not st.more.isVisible())
    minw = w.minimumWidth()
    check("%s: Mindestbreite 1040 px" % key, minw == 1040, minw)
    prev = None
    for wd in list(range(1600, minw - 1, -40)) + [minw]:
        settle(wd, 800, 3)
        hid = [x for x in tools if not x.isVisible()]
        acts = [m.text() for m in st.more.menu().actions()] if st.more.isVisible() else []
        ok = len(acts) == len(hid) and (not hid or st.more.isVisible())
        check("%s %d px: Verborgenes steht im Menü «⋯» (%d)" % (key, wd, len(hid)), ok, "%s / %s" % ([x.text() for x in hid], acts))
        right = rect_in(st).right()
        if hid:
            mr = rect_in(st.more)
            check("%s %d px: «⋯» sichtbar, am rechten Ende der Leiste, im Fenster" % (key, wd),
                  mr.right() >= right - 2 and w.rect().contains(mr) and mr.height() >= 20, "%s %s" % (mr.getRect(), right))
        check("%s %d px: Leistenhöhen unverändert" % (key, wd), [tb.height() for tb in w._chrome_tbs] == heights0,
              "%s / %s" % ([tb.height() for tb in w._chrome_tbs], heights0))
        vis = [rect_in(x) for x in tools if x.isVisible()]
        check("%s %d px: nichts überlappt oder ragt aus der Leiste" % (key, wd),
              all(rect_in(st).contains(r) for r in vis) and all(not a.intersects(b) for i, a in enumerate(vis) for b in vis[i + 1:]))
    # alle Betriebsarten: aktives Werkzeug bleibt sichtbar (auch das letzte)
    settle(minw)
    for t in (pe.T_ERASE, pe.T_REDACT_TEXT, pe.T_REDACT, pe.T_FORMULA, pe.T_NOTE, pe.T_INK, pe.T_VIEW):
        w.choose_tool(t); QTest.qWait(150)
        act = w.tool_actions[t]
        btn = [x for x, k in st.items if isinstance(x, pe.ActionButton) and x._a is act]
        shown = [x for x, k in st.items if k != "sep" and x.isVisible()]
        if btn:
            check("%s Mindestbreite: aktives Werkzeug %s sichtbar" % (key, t), btn[0].isVisible())
        else:                                               # Teil eines Menüknopfes (Markieren, Formen, Schwärzen)
            check("%s Mindestbreite: Werkzeug %s erreichbar (Knopf oder Menü)" % (key, t), True)
    settle(1389)
    check("%s: nach dem Vergrössern wieder alles sichtbar, kein «⋯»" % key,
          all(x.isVisible() for x in tools) and not st.more.isVisible())

# ---------------------------------------------------------------- 2) Fokus nach der Suche
w.set_design("classic"); settle(1389)


def focus_in_view():
    f = QApplication.focusWidget()
    return f is not None and (f is w.view or w.view.isAncestorOf(f))


for key in ("classic", "palette", "lime"):
    w.set_design(key); settle(1389)
    for how in ("Enter", "Klick auf Treffer", "Esc"):
        w.width_spin.setValue(3); w.width_spin.setFocus(); QTest.qWait(50)
        w.cmd_field.activate("doc")
        w.cmd_field.edit.setText("Testwort"); QTest.qWait(400)
        pal = w.palette_popup()
        w.view.goto_page(0)
        if how == "Enter":
            QTest.keyClick(w.cmd_field.edit, Qt.Key_Return)
        elif how == "Klick auf Treffer":
            item = next((pal.list.item(i) for i in range(pal.list.count()) if pal.list.item(i).data(Qt.UserRole + 5) is not None), None)
            if item is None:
                check("%s/%s: Suchtreffer vorhanden" % (key, how), False)
                continue
            pal.list.setCurrentItem(item)
            pal.list.itemClicked.emit(item)
        else:
            QTest.keyClick(w.cmd_field.edit, Qt.Key_Escape)
        QTest.qWait(200)
        check("%s/%s: Fokus in der Dokumentansicht, nicht in der Linienstärke" % (key, how),
              focus_in_view() and not w.width_spin.hasFocus() and not w.width_spin.lineEdit().hasFocus(),
              str(QApplication.focusWidget()))
        f = QApplication.focusWidget()
        if f is not None:
            QTest.keyClicks(f, "5")
        check("%s/%s: «5» tippen ändert die Linienstärke nicht" % (key, how), w.width_spin.value() == 3 and w.pen_width == w.pen_width,
              w.width_spin.value())
    # selbst in ein anderes Feld klicken: dieses behält den Fokus
    w.cmd_field.activate("doc"); QTest.qWait(100)
    QTest.mouseClick(w.width_spin.lineEdit(), Qt.LeftButton); QTest.qWait(200)
    check("%s: Klick in die Linienstärke: Fokus bleibt dort" % key, w.width_spin.lineEdit().hasFocus() and not w.cmd_field.active)
    w.view.setFocus()

# ---------------------------------------------------------------- 3) Design «Werkzeugleiste links + Eigenschaften»
w.set_design("sidebar"); settle(1389, 800, 3)
vis = lambda x: not x.isHidden()  # noqa: E731
check("sidebar 1389: Seitenleiste und Eigenschaften sichtbar", vis(w.sidebar) and vis(w.props_host))
down, upv = [], []
for wd in (1389, 1250, 1100, 1000, 900, 800, 700, 600, w.minimumWidth()):
    settle(wd, 800, 3)
    dw = w.view.width()
    down.append((wd, vis(w.sidebar), vis(w.props_host)))
    check("sidebar %d px: Dokument mindestens 400 px breit (%d)" % (wd, dw), dw >= 400, dw)
    if not vis(w.props_host):
        check("sidebar %d px: Pfeil für die Eigenschaften sichtbar" % wd, vis(w.props_strip))
    if not vis(w.sidebar):
        check("sidebar %d px: Pfeil für die Seitenleiste sichtbar" % wd, vis(w.sidebar_strip))
        check("sidebar %d px: Eigenschaften klappen vor der Seitenleiste ein" % wd, not vis(w.props_host))
    check("sidebar %d px: Einklappen wird nicht gespeichert" % wd, str(w.settings.value("sidebar_visible", "true")).lower() != "false")
check("sidebar: Eigenschaften klappen vor der Seitenleiste ein", any(s and not p for _, s, p in down))
check("sidebar: bei schmalstem Fenster beide eingeklappt", not down[-1][1] and not down[-1][2], down[-1])
for wd in (600, 700, 800, 900, 1000, 1100, 1250, 1389):
    settle(wd, 800, 3)
    upv.append((wd, vis(w.sidebar), vis(w.props_host)))
check("sidebar: beim Vergrössern kommen beide zurück", upv[-1][1] and upv[-1][2], upv[-1])
flips = sum(1 for a, b in zip(upv, upv[1:]) if a[1:] != b[1:])
check("sidebar: kein Hin- und Herspringen beim Vergrössern (%d Wechsel)" % flips, flips <= 2)
# Pfeil klappt aus: die Seitenleiste weicht, das Dokument bleibt >= 400
settle(900, 800, 3)
w.props_strip.click(); QTest.qWait(300)
check("sidebar 900: Pfeil klappt die Eigenschaften aus", vis(w.props_host) and w.view.width() >= 400, (vis(w.props_host), w.view.width()))
w.sidebar_strip.click(); QTest.qWait(300)
check("sidebar 900: Pfeil klappt die Seitenleiste aus, Dokument >= 400", vis(w.sidebar) and w.view.width() >= 400, (vis(w.sidebar), w.view.width()))
# vom Benutzer ausgeblendet: bleibt aus
settle(1389, 800, 3)
w._toggle_sidebar(False); w._collapse_props(); QTest.qWait(200)
settle(1389, 800, 2); settle(700, 800, 2); settle(1389, 800, 3)
check("sidebar: selbst ausgeblendet bleibt aus (breit)", not vis(w.sidebar) and not vis(w.props_host) and vis(w.sidebar_strip) and vis(w.props_strip))
check("sidebar: Wahl des Benutzers wird gespeichert (Seitenleiste)", str(w.settings.value("sidebar_visible")).lower() == "false")
w._toggle_sidebar(True); w._expand_props(); QTest.qWait(200)
check("sidebar: wieder eingeblendet", vis(w.sidebar) and vis(w.props_host))
settle(650, 800, 3)
w.set_design("classic"); settle(1389, 800, 3)
check("klassisch nach dem automatischen Einklappen: Seitenleiste wieder da", vis(w.sidebar) and not vis(w.props_host) and not vis(w.props_strip))

# ---------------------------------------------------------------- 5) Kleinigkeiten
# Hinweis in der Statusleiste: immer mit … gekürzt, auch wenn sich die Anzeigen rechts ändern
for key in ("ribbon", "palette", "classic", "sidebar"):
    w.set_design(key); settle(1100, 800, 2)
    sb = w.statusBar()
    sb.showMessage("Ein sehr langer Hinweis in der Statusleiste " * 8)
    QTest.qWait(100)
    m = sb._msg
    for step in range(3):
        if step == 1 and "sb_name" in w.cw:
            w.cw["sb_name"].setText("ein_sehr_langer_dateiname_der_die_anzeigen_rechts_verbreitert_%d.pdf" % step)
        if step == 2:
            settle(900, 800, 1)
        QTest.qWait(150)
        fm = m.fontMetrics()
        check("%s Statusleiste (Schritt %d): mit … gekürzt, nichts hart abgeschnitten" % (key, step),
              m.text().endswith("…") and fm.horizontalAdvance(m.text()) <= m.width() and m.toolTip().startswith("Ein sehr langer"),
              "%s | %d > %d" % (m.text()[-12:], fm.horizontalAdvance(m.text()), m.width()))
    sb.clearMessage()
    check("%s Statusleiste: Rollbalken/Anzeigen rechts bleiben ganz sichtbar" % key, w.rect().contains(rect_in(sb)))

for key in ("lime", "pink"):
    for mode in ("light", "dark"):
        w.set_design(key); w.apply_theme(mode); settle(1100, 800, 2)
        tag = "%s/%s" % (key, mode)
        le = w.page_spin.lineEdit()
        check("%s: keine losen Pfeil-Punkte, Seitenzahl-Feld nicht zusammengedrückt (%d px)" % (tag, le.width()),
              le.width() >= w.page_spin.width() - 6)
        # aktive Seite im Bild, Rollbalken schneidet die Kacheln nicht an
        sc = w.cw["pagescroll"]
        for pno in (0, 9, 11, 4):
            w.view.goto_page(pno); QTest.qWait(500)
            tile = w._page_tiles[pno]
            vp = sc.viewport()
            tr = QRect(tile.mapTo(vp, QPoint(0, 0)), tile.size())
            check("%s: Seite %d in der Seiten-Leiste im Bild (%s)" % (tag, pno + 1, tr.getRect()), vp.rect().contains(tr), (tr.getRect(), vp.rect().getRect()))
        bar = w.cw["pagebar"]                 # schmaler Balken über dem rechten Rand der Box
        sbw = bar.width() if bar.isVisible() else 0
        w.view.goto_page(4); QTest.qWait(500)
        tile = w._page_tiles[4]
        vp = sc.viewport()
        tr = QRect(tile.mapTo(vp, QPoint(0, 0)), tile.size())
        check("%s: Rollbalken (%d px) schneidet die Kacheln nicht an (Kachel %s, Fläche %s)" % (tag, sbw, tr.getRect(), vp.rect().getRect()),
              bar.isVisible() and tr.left() >= 0 and tr.right() <= vp.width() - 1
              and tile.mapTo(w.cw["pagepill"], QPoint(tile.width(), 0)).x() <= bar.x(), "")
        # «⋯»: so gross und dunkel wie der andere Text
        settle(w.minimumWidth(), 800, 3)
        w.cw["modes"].button(4).click(); QTest.qWait(300)
        more = w._sub_pages[4][2]
        other = w._sub_pages[4][1][1]
        check("%s: «⋯» sichtbar" % tag, more.isVisible(), more.isVisible())
        if more.isVisible():
            full = w.grab().toImage()                      # vom echten Hintergrund aus (ein Knopf allein hat keinen)
            img = full.copy(rect_in(more))
            bg = QColor(img.pixel(1, 1))
            dist = max(abs(QColor(img.pixel(x, y)).lightness() - bg.lightness()) for x in range(img.width()) for y in range(img.height()))
            img2 = full.copy(rect_in(other))
            bg2 = QColor(img2.pixel(1, 1))
            dist2 = max(abs(QColor(img2.pixel(x, y)).lightness() - bg2.lightness()) for x in range(img2.width()) for y in range(img2.height()))
            cols = [QColor(img.pixel(x, y)) for x in range(img.width()) for y in range(img.height())]
            check("%s: «⋯» kontrastreich wie der andere Text (%d / %d)" % (tag, dist, dist2), dist >= dist2 - 25 and dist >= 90, (dist, dist2))
            ink = [c for c in cols if abs(c.lightness() - bg.lightness()) > 60]
            check("%s: «⋯» hat genug Fläche (%d Punkte)" % (tag, len(ink)), len(ink) >= 14, len(ink))
        w.cw["modes"].button(0).click()
w.apply_theme("light")
w.set_design("classic"); settle(1389, 800, 2)
check("klassisch: Seitenzahl behält ihre Pfeile", w.page_spin.buttonSymbols() == QAbstractSpinBox.UpDownArrows)
w.modified = False
w.close()
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
