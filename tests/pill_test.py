# -*- coding: utf-8 -*-
"""Kopfzeile der Pillen-Designs (Limette, Rosa): einheitliche Höhe PILL_H = 36, gleiche Mittellinie, runde Enden (18 px),
heller Rahmen statt Schwarz, Schrift vertikal mittig, Lupe 36 x 36. Offscreen, Testkopie eines PDFs."""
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
from PySide6.QtWidgets import QApplication, QMessageBox, QFrame, QToolButton  # noqa: E402
from PySide6.QtCore import QPoint, QRect  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(58), info)

pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
d = fz.open()
for i in range(3):
    d.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
d.save("pill_in.pdf")                                    # Testkopie
w = pe.MainWindow(); w.resize(1389, 800); w.show()
assert w.open_file(os.path.join(_WORK, "pill_in.pdf")); QTest.qWait(400)
PH = theme.PILL_H
check("PILL_H = 36, Radius = 18 px", PH == 36 and theme.PILL_H // 2 == 18)


def cy(x):
    return x.mapTo(w, QPoint(0, 0)).y() + x.height() / 2


def light(c):
    return QColor(c).lightnessF()


for key in ("lime", "pink"):
    for mode in ("light", "dark"):
        w.set_design(key); w.apply_theme(mode); w.resize(1920, 800); QTest.qWait(250)
        for width in (1389, 1100, 900, 700):
            w.resize(width, 800); QTest.qWait(300); w.resize(width, 800); QTest.qWait(300)
            tag = "%s/%s %d" % (key, mode, width)
            top = w._top_bar
            pills = [f for f in top.findChildren(QFrame) if f.objectName() == "lightPill" and f.property("head") == "true"
                     and f.isVisible()]
            save = [b for b in top.findChildren(QToolButton) if b.objectName() == "pillSave"][0]
            els = pills + [w.width_spin, save]
            hs = sorted(set(e.height() for e in els))
            check("%s: alle Pillen 36 px hoch %s" % (tag, hs), hs == [PH], str([(type(e).__name__, e.height()) for e in els]))
            mids = [cy(e) for e in els]
            check("%s: Mittellinie gleich (±1 px) %.1f..%.1f" % (tag, min(mids), max(mids)), max(mids) - min(mids) <= 1)
            round_ = [p for p in pills if p.width() == PH]
            check("%s: runde Knöpfe 36 x 36 (%d)" % (tag, len(round_)), len(round_) == 3 + (w._stage == 3))
            cp = w.cmd_field.parentWidget()
            while cp is not None and cp.property("head") != "true":
                cp = cp.parentWidget()
            if w._stage == 3:
                check("%s: Lupe als Pille 36 x 36" % tag, cp.width() == PH and cp.height() == PH, "%dx%d" % (cp.width(), cp.height()))
            check("%s: Zoomfeld >= 72 px breit" % tag, w.width_spin.width() >= 72)
            # Rahmenfarbe: nie dunkel
            pb = w.colors.get("pill_border", "transparent")
            check("%s: Rahmenfarbe %s nicht dunkel" % (tag, pb), pb == "transparent" or light(pb) >= 0.6)
            img = w.width_spin.grab().toImage()
            edge = [QColor(img.pixel(img.width() // 2, 0)), QColor(img.pixel(img.width() // 2, img.height() - 1))]
            check("%s: Zoomfeld ohne dunklen Rand (Bildpunkte)" % tag, all(c.lightnessF() >= 0.6 or c.name() == QColor(w.colors["panel"]).name() for c in edge),
                  str([c.name() for c in edge]))
            img = w.width_spin.grab().toImage()
            check("%s: Zoomfeld rund (Ecke ist Hintergrund)" % tag, QColor(img.pixel(0, 0)).rgb() != QColor(img.pixel(img.width() // 2, img.height() // 2)).rgb())
            # Schrift vertikal mittig
            le = w.width_spin.lineEdit()
            check("%s: Zoomtext mittig" % tag, abs((le.mapTo(w.width_spin, QPoint(0, 0)).y() + le.height() / 2) - w.width_spin.height() / 2) <= 1
                  and w.width_spin.alignment() & 0x4)
            lab = w.cw["name"]
            namep = lab.parentWidget()
            check("%s: Dateiname mittig in der Pille" % tag, abs(cy(lab) - cy(namep)) <= 1)
            e = w.cmd_field.edit
            check("%s: Suchtext mittig (Feld in der Pille)" % tag, abs(cy(w.cmd_field) - cy(cp)) <= 1)
            gt, gb = ts.pill_gaps(w)
            print("MESS %s: Abstand oben %d px, unten %d px" % (tag, gt, gb))
            check("%s: Abstand oben (%d) = unten (%d) ±1 px" % (tag, gt, gb), abs(gt - gb) <= 1)
            fl = [f for f in getattr(w, "_floats", []) if f.isVisible()]
            check("%s: schwebende Leisten ganz sichtbar (%d)" % (tag, len(fl)),
                  width < 900 or all(QRect(f.mapTo(w, QPoint(0, 0)), f.size()).intersected(w.rect()) == QRect(f.mapTo(w, QPoint(0, 0)), f.size())
                      for f in fl))
            check("%s: Speichern-Höhe unverändert nach Deaktivierung" % tag, save.height() == PH)

# Schriftgrösse / Skalierung: der Abstand unten folgt der Menüschrift
from PySide6.QtGui import QFont  # noqa: E402
base = app.font()
for pt in (9, 11, 13, 16):
    f = QFont(base); f.setPointSizeF(pt)
    app.setFont(f)
    for key in ("lime", "pink"):
        w.set_design("classic"); w.set_design(key); w.resize(1389, 800); QTest.qWait(400); w.resize(1389, 800); QTest.qWait(300)
        gt, gb = ts.pill_gaps(w)
        print("MESS Schrift %d pt %s: oben %d unten %d" % (pt, key, gt, gb))
        check("Schrift %d pt %s: Abstand oben (%d) = unten (%d) ±1 px" % (pt, key, gt, gb), abs(gt - gb) <= 1)
app.setFont(base)
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
