# -*- coding: utf-8 -*-
"""Kopfzeilen-Test (offscreen): Stufen 1-3 nach Platzbedarf, Zoomfeld, Such-/Befehlsfeld als Überlagerung, Abstände der
Werkzeug-Knöpfe, Statusleiste, Oberflächenauswahl. Schreibt Messwerte in die Ausgabe.
Aufruf: python tests/header_test.py   (optional: PDFEDITOR_DESIGN_SHOTS=<Ordner> speichert Kopfzeilen-Bilder)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QMessageBox, QToolButton, QWidget  # noqa: E402
from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(52), info)

app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
d0 = fz.open()
for i in range(3):
    d0.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
d0.save("header_in.pdf")                                     # Testkopie, nie das Original
pe.MainWindow.CAP_TO_SCREEN = False          # der Testbildschirm (offscreen) ist nur 800 px breit
w = pe.MainWindow(); w.resize(1400, 900); w.show()
assert w.open_file(os.path.join(_WORK, "header_in.pdf")); QTest.qWait(400)
shots = os.environ.get("PDFEDITOR_DESIGN_SHOTS")
if shots:
    os.makedirs(shots, exist_ok=True)
WIDTHS = (1920, 1389, 1100, 1000, 900)


def settle(width):
    w.resize(width, 800); QTest.qWait(200); w.resize(width, 800); QTest.qWait(250)


def rect(x):
    p = x.mapTo(w, QPoint(0, 0))
    return p.x(), p.x() + x.width()


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


def shown(e):
    """Sichtbar und weder selbst noch über ein Elternelement auf Deckkraft 0 gesetzt."""
    if not e.isVisible():
        return False
    p = e
    while p is not None:
        fx = p.graphicsEffect()
        if fx is not None and hasattr(fx, "opacity") and fx.opacity() == 0:
            return False
        p = p.parentWidget()
    return True


def header_elems(cov):
    """Sichtbare Kopfzeilen-Elemente (Knöpfe, Felder, Beschriftungen, Pillen) -> (sichtbar, Rechteck), ohne das Such-Feld."""
    from PySide6.QtWidgets import QSpinBox, QLabel, QLineEdit
    out = {}
    pal = w.palette_popup()
    for wd in w.findChildren(QWidget):
        if wd is w.cmd_field.ov or w.cmd_field.ov.isAncestorOf(wd) or pal.isAncestorOf(wd) or wd is pal:
            continue
        if wd is cov or wd is w.cmd_field or cov.isAncestorOf(wd) or wd.isWindow() or wd.height() >= 80:
            continue
        if not (isinstance(wd, (QToolButton, QSpinBox, QLabel, QLineEdit)) or wd.objectName() == "lightPill"):
            continue
        g = QRect(wd.mapTo(w, QPoint(0, 0)), wd.size())
        if g.top() < 120 and g.width() > 0:
            out[wd] = (shown(wd), g)
    return out


def row_buttons(ref):
    cy = ref.mapTo(w, QPoint(0, 0)).y() + ref.height() / 2
    out = [c for c in w.findChildren(QToolButton) + [w.width_spin, w.cmd_field]
           if c.isVisible() and 0 < c.width() < 200 and abs(c.mapTo(w, QPoint(0, 0)).y() + c.height() / 2 - cy) < 25
           and c.mapTo(w, QPoint(0, 0)).y() < 200]
    return sorted(out, key=lambda c: rect(c)[0])


# --- Oberflächenauswahl: alle Oberflächen stehen im Menü Ansicht
menu_actions = set()
def walk(m):
    for a in m.actions():
        if a.menu():
            walk(a.menu())
        else:
            menu_actions.add(a)
walk(w.menuBar())
check("Menü: alle %d Oberflächen wählbar" % len(theme.DESIGNS),
      all(a in menu_actions for a in w.design_actions.values()) and len(w.design_actions) == len(theme.DESIGNS),
      "%d Einträge" % len(w.design_actions))

# --- Stufen je Breite und Oberfläche
for key, _, _ in theme.DESIGNS:
    w.set_design(key); w.resize(1920, 800); QTest.qWait(300)
    seq = []
    for width in WIDTHS:
        settle(width)
        cf, sp = w.cmd_field, w.width_spin
        st = w._stage
        tag = "%s %d" % (key, width)
        seq.append((w.width(), st))
        cfr = rect(cf)
        ok = cf.height() == 34 and cf.width() == {1: 360, 2: 260, 3: 34}[st] and cfr[0] >= 0 and cfr[1] <= w.width()
        check("%s: Stufe %d, Such-/Befehlsfeld %d px, ganz im Fenster" % (tag, st, cf.width()), ok, "x=%s" % (cfr,))
        check("%s: Seitenanzeige lesbar (Seite [1] / 3)" % tag, w.page_count.text() == "/ 3" and w.page_spin.value() == 1
              and w.page_spin.width() >= 56 and w.page_spin.maximum() == 3, w.page_count.text())
        if key == "sidebar":
            # Genug Platz: sichtbar. Sonst klappt er automatisch ein (Pfeil rechts), damit das Dokument >= 400 px breit bleibt.
            p_shown = w.props_host.isVisible() and w.props_host.width() >= 230
            p_folded = (not w.props_host.isVisible()) and w.props_strip.isVisible() and w.view.width() >= 400
            check("%s: Eigenschaften-Bereich sichtbar (oder mit Pfeil eingeklappt, Dokument >= 400 px)" % tag,
                  p_shown or (p_folded and w.width() < 1100), "Fenster %d, Dokument %d" % (w.width(), w.view.width()))
        if True:
            spr = rect(sp)
            check("%s: Zoomfeld sichtbar, 72x34, mittig, links der Suche" % tag,
                  sp.isVisible() and sp.width() >= 72 and sp.height() == (36 if key in ('lime', 'pink') else 34) and (sp.alignment() & Qt.AlignHCenter)
                  and spr[0] >= 0 and spr[1] <= w.width() and not overlap(spr, cfr), "zoom=%s suche=%s" % (spr, cfr))
        if st == 3:
            check("%s: Lupe 34x34, Symbol mittig" % tag, cf.width() == 34 and cf.height() == 34
                  and abs(cf.icon.geometry().center().x() - 17) <= 1, str(cf.icon.geometry()))
        if shots:
            w.grab().copy(0, 0, w.width(), 150).save(os.path.join(shots, "kopf_%s_%d_stufe%d.png" % (key, width, st)))
        # Suche öffnen: an Ort und Stelle, genau über dem geschlossenen Feld
        w0 = w.width()
        cov = cf._cover()
        cr = QRect(cov.mapTo(w, QPoint(0, 0)), cov.size())
        before = header_elems(cov)
        w.a_cmd.trigger(); QTest.qWait(60)
        w.cmd_field.edit.setText("Seiten"); QTest.qWait(120)
        ov, pal = cf.ov, w._palette
        orr = ov.geometry()
        check("%s: offen: Breite gleich, kein Fenster" % tag,
              w.width() == w0 and not ov.isWindow() and not pal.isWindow() and ov.parentWidget() is w)
        check("%s: gleiche Mittellinie und rechte Kante wie das geschlossene Feld" % tag,
              abs(orr.center().y() - cr.center().y()) <= 1 and abs(orr.right() - cr.right()) <= 1 and orr.height() == cr.height(),
              "offen %s geschlossen %s" % (orr, cr))
        check("%s: geschlossenes Feld vollständig verdeckt (nur ein Feld sichtbar)" % tag,
              orr.left() <= cr.left() + 1 and orr.right() >= cr.right() - 1 and orr.top() <= cr.top() and orr.bottom() >= cr.bottom(),
              "offen %s geschlossen %s" % (orr, cr))
        check("%s: offenes Feld ganz im Fenster, >= 360 px (oder Fensterbreite - 16)" % tag,
              orr.left() >= 8 and orr.right() <= w.width() - 8 and orr.width() >= min(360, w.width() - 16),
              str(orr))
        pg = pal.geometry()
        check("%s: Liste 4 px darunter, gleiche linke und rechte Kante, im Fenster" % tag,
              pg.top() - (orr.bottom() + 1) == 4 and abs(pg.left() - orr.left()) <= 1 and abs(pg.right() - orr.right()) <= 1
              and pg.right() <= w.width() and pg.bottom() <= w.height(), "%s | %s" % (pg, orr))
        over = [e for e in header_elems(cov) if shown(e) and QRect(e.mapTo(w, QPoint(0, 0)), e.size()).intersects(orr)]
        check("%s: kein sichtbares Kopfzeilen-Element unter dem offenen Feld (%d)" % (tag, len(over)), not over,
              str([(type(e).__name__, e.objectName()) for e in over][:4]))
        fe = ov.edit.font() if hasattr(ov, "edit") else cf.edit.font()
        dl = pal.list.itemDelegate()
        first = next(i for i in range(pal.list.count()) if pal.list.item(i).data(Qt.UserRole + 4) != "h")
        check("%s: Schrift der Liste = Schrift des Suchfelds, Zeile = Feldhöhe + 4" % tag,
              dl.sync()[0].pointSizeF() == fe.pointSizeF() and dl.sync()[0].family() == fe.family()
              and dl.sync()[1] == ov.height() and pal.list.sizeHintForRow(first) == ov.height() + 4,
              "%.1f/%.1f h=%d row=%d" % (dl.sync()[0].pointSizeF(), fe.pointSizeF(), ov.height(), pal.list.sizeHintForRow(first)))
        QTest.keyClick(w.cmd_field.edit, Qt.Key_Escape); QTest.qWait(80)
        after = header_elems(cov)
        same = all(shown(e) == vis and (not vis or QRect(e.mapTo(w, QPoint(0, 0)), e.size()) == g)
                   for e, (vis, g) in before.items() if e in after or True)
        check("%s: Esc -> Feld in Stufe %d zurück, alle Elemente wieder da, gleiche Positionen" % (tag, st),
              not cf.active and not ov.isVisible() and pal.isHidden() and cf.width() == {1: 360, 2: 260, 3: 34}[st]
              and w.width() == w0 and same)
    ss = [s for _, s in seq]
    check("%s: Stufen beim Verkleinern nie rückwärts %s" % (key, ss), ss == sorted(ss))

# --- Fenster nie breiter als der Bildschirm (Begrenzung eingeschaltet)
pe.MainWindow.CAP_TO_SCREEN = True
for key in theme.DESIGN_KEYS:
    w.set_design(key); w.resize(1920, 800); QTest.qWait(250); w.resize(500, 800); QTest.qWait(400)
    scr = w.screen().availableGeometry().width()
    check("%s: Mindestbreite %d <= Bildschirm %d" % (key, w.minimumWidth(), scr), w.minimumWidth() <= scr)
pe.MainWindow.CAP_TO_SCREEN = False
w.set_design("classic"); w.resize(1920, 800); QTest.qWait(250)

# --- Stufenfolge 1 -> 2 -> 3 ohne Sprung (Verkleinern und Vergrössern), kein Flackern
for key in ("classic", "ribbon", "palette", "lime", "pink"):
    w.set_design(key); w.resize(1920, 800); QTest.qWait(300)
    down, up = [], []
    for wd in range(1920, 700, -8):
        w.resize(wd, 800); QTest.qWait(30)
        if not down or down[-1] != w._stage:
            down.append(w._stage)
    QTest.qWait(150)
    for wd in range(w.width(), 1920, 8):
        w.resize(wd, 800); QTest.qWait(30)
        if not up or up[-1] != w._stage:
            up.append(w._stage)
    check("%s: runter 1->2->3, hoch 3->2->1 (%s / %s)" % (key, down, up), down == [1, 2, 3] and up == [3, 2, 1])

# --- Kompakt: Abstände der Werkzeug-Knöpfe, Dropdown-Pfeil
w.set_design("palette"); QTest.qWait(300)
for width in (1920, 1389, 1036, 1000):
    settle(width)
    row = row_buttons(w.color_btn)
    i = row.index(w.color_btn)
    keys = [b for b in row[:i] if b.objectName() == "keyBtn"]
    q_e = rect(keys[-1])[0] - rect(keys[-2])[1]
    e_dd = rect(w.color_btn)[0] - rect(keys[-1])[1]
    dd_z = rect(w.width_spin)[0] - rect(w.color_btn)[1]
    da = lambda b: getattr(b, "_a", None)
    redo = next(b for b in row if da(b) is w.a_redo)
    lesen = next(b for b in row if da(b) is w.tool_actions[pe.T_VIEW])
    r_l = rect(lesen)[0] - rect(redo)[1]
    others = [rect(keys[k + 1])[0] - rect(keys[k])[1] for k in range(len(keys) - 1)]
    print("MESS palette %d: Wiederholen-Lesen=%d px, Werkzeuge=%s px, E-Dropdown=%d px, Dropdown-Zoom=%d px" % (
        width, r_l, sorted(set(others)), e_dd, dd_z))
    check("palette %d: Wiederholen -> Lesen exakt 16 px" % width, r_l == 16, str(r_l))
    check("palette %d: alle Werkzeug-Abstände 4 px, E-Dropdown = Q-E" % width,
          set(others) == {4} and e_dd == 4 and q_e == 4, str(others))
    # Mit freiem Platz: Lücke >= 8 px. Genau an der Mindestbreite gibt es keinen freien Platz mehr: dann bleibt der
    # Abstand von 4 px der Leiste (nie überlappend). Früher blieb das Fenster am Stufenwechsel bei 1232 px stehen.
    need_gap = 8 if w.width() > w.minimumWidth() + 4 else 4
    check("palette %d: freier Platz rechts (Lücke Dropdown-Zoom >= %d), Rand rechts 18 px" % (width, need_gap),
          dd_z >= need_gap and w.width() - rect(w.cmd_field)[1] == 18, "%d / %d" % (dd_z, w.width() - rect(w.cmd_field)[1]))
cb = w.color_btn
img = cb.grab().toImage()
bg = QColor(img.pixel(1, 1))
cols = [x for x in range(img.width()) if any(QColor(img.pixel(x, y)).rgb() != bg.rgb() for y in range(8, img.height() - 8))]
groups, cur = [], []
for x in cols:
    if cur and x != cur[-1] + 1:
        groups.append(cur); cur = []
    cur.append(x)
if cur:
    groups.append(cur)
gap = groups[1][0] - groups[0][-1] - 1 if len(groups) >= 2 else -1
print("MESS Dropdown: Flaeche %s, Pfeil %s, Abstand %d px" % ((groups[0][0], groups[0][-1]), (groups[-1][0], groups[-1][-1]), gap))
check("Dropdown: Pfeil rechts neben der Fläche (Abstand ~2 px), im Knopf", len(groups) >= 2 and 1 <= gap <= 3
      and groups[-1][-1] < cb.width(), str(groups))

# --- Statusleiste: langer Hinweis wird gekürzt, nie unter die Anzeigen rechts
w.set_design("classic"); settle(1100)
w.statusBar().showMessage("Bild: ziehen = verschieben, Rand/Ecke = Grösse ändern, Entf löscht " * 6)
QTest.qWait(80)
sb = w.statusBar()
msg_r = sb._msg.mapTo(sb, QPoint(0, 0)).x() + sb._msg.width()
perm = [c for c in sb.findChildren(QWidget) if c.isVisible() and c is not sb._msg and c.parentWidget() is sb
        and c.mapTo(sb, QPoint(0, 0)).x() > 0]
left_perm = min([c.mapTo(sb, QPoint(0, 0)).x() for c in perm] or [sb.width()])
check("Statusleiste: Hinweis gekürzt, endet vor den Anzeigen", sb._msg.text().endswith("…") and msg_r <= left_perm,
      "%d <= %d" % (msg_r, left_perm))

import dialogs  # noqa: E402
dlg = dialogs.SettingsDialog(w, theme.DESIGNS, w.design, w.theme_mode, "de")
check("Einstellungen-Dialog: Zeilenhöhe unverändert 58 px", dlg.list.sizeHintForRow(0) == 58, str(dlg.list.sizeHintForRow(0)))
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
