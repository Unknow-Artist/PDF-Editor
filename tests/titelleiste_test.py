# -*- coding: utf-8 -*-
"""
Titelleiste in den Farben des Designs: Farbwerte je Design und Modus, RGB -> COLORREF, Rückfall auf die normale
Titelleiste, Färben jedes Fensters beim Anzeigen. Offscreen, ohne echte Windows-Aufrufe (ausser unter Windows: Laden
von dwmapi.dll aus System32). Aufruf: python tests/titelleiste_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-titel-")
import theme  # noqa: E402
import titlebar as tb  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QMessageBox, QWidget  # noqa: E402

RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(72), info)


class Fake:
    def __init__(self, build=26100, contrast=False, fail=None, raises=False):
        self._build, self._contrast, self._fail, self._raises = build, contrast, fail, raises
        self.calls = []

    def build(self):
        return self._build

    def high_contrast(self):
        return self._contrast

    def set(self, hwnd, attribute, value):
        if self._raises:
            raise OSError("kaputt")
        self.calls.append((hwnd, attribute, value))
        return -1 if attribute == self._fail and value != tb.DWMWA_COLOR_DEFAULT else 0


app = QApplication(sys.argv)

print("\n== Umrechnung ==")
check("Rot -> 0x0000FF", tb.colorref("#ff0000") == 0x0000FF)
check("Blau -> 0xFF0000", tb.colorref("#0000ff") == 0xFF0000)
check("#123456 -> 0x563412", tb.colorref("#123456") == 0x563412)

print("\n== Farbwerte je Design und Modus ==")
for design in theme.DESIGN_KEYS:
    for mode in ("light", "dark"):
        c = theme.apply_theme(app, mode, design)
        a = dict(tb.attributes(c))
        check("%s %s: Hintergrund = $bg, Rahmen = $bg" % (design, mode),
              a[35] == tb.colorref(c["bg"]) and a[34] == tb.colorref(c["bg"]))
        check("%s %s: Schrift = $text" % (design, mode), a[36] == tb.colorref(c["text"]))
        check("%s %s: dunkle Knöpfe nur dunkel" % (design, mode), a[20] == (1 if mode == "dark" else 0))
        ratio = theme.contrast_ratio(c["text"], c["bg"])
        check("%s %s: Kontrast mindestens 4.5:1" % (design, mode), ratio >= 4.5, "%.1f" % ratio)

print("\n== Aufrufe und Rückfall ==")
c = theme.apply_theme(app, "dark", "lime")
f = Fake()
check("Erfolg: vier Attribute", tb.apply(7, c, f) is True and [x[1] for x in f.calls] == [20, 35, 36, 34])
f = Fake(build=19045)
check("Windows 10: kein Aufruf", tb.apply(7, c, f) is False and not f.calls)
for name, f in (("Kontrastdesign", Fake(contrast=True)), ("fehlgeschlagener Aufruf", Fake(fail=35))):
    ok = tb.apply(7, c, f)
    check("%s: am Ende Windows-Standard" % name,
          ok is False and [(a, v) for _h, a, v in f.calls[-4:]] == tb.DEFAULTS)
check("Ausnahme: kein Absturz", tb.apply(7, c, Fake(raises=True)) is False)

print("\n== Jedes Fenster beim Anzeigen ==")
f = Fake()
painter = tb._Painter(app, f)
painter.colors = c
app.installEventFilter(painter)
shown = []
for w in (QMainWindow(), QDialog(), QMessageBox()):
    w.show()
    app.processEvents()
    check("%s gefärbt" % type(w).__name__, any(h == int(w.winId()) for h, _a, _v in f.calls))
    shown.append(w)
for name, w in (("Popup", QWidget(None, Qt.Popup)), ("Hinweis", QWidget(None, Qt.ToolTip)),
                ("rahmenlos", QWidget(None, Qt.Window | Qt.FramelessWindowHint))):
    n = len(f.calls)
    w.show()
    app.processEvents()
    check("%s bleibt unberührt" % name, len(f.calls) == n)
    w.close()
n = len(f.calls)
child = QWidget(shown[0])
child.show()
app.processEvents()
check("Unterelement bleibt unberührt", len(f.calls) == n)
app.removeEventFilter(painter)

if sys.platform == "win32":
    print("\n== Windows ==")
    real = tb._Windows()
    check("dwmapi.dll mit vollem Pfad aus System32",
          os.path.basename(os.path.dirname(real._dwm._name)).lower() == "system32", real._dwm._name)
    check("Abfragen laufen", isinstance(real.high_contrast(), bool) and real.build() > 0)

bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
