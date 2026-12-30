# -*- coding: utf-8 -*-
"""
PDF-Seiten dunkel (nur Anzeige): Farben, Fotos, Scans, Schwärzungsbalken, gedrehte Seiten; Menü «PDF-Seiten»,
Hinweis, Vorschaubilder; Speichern, Druck-Bild und Export in beiden Einstellungen gleich. Alle 7 Oberflächen.
Offscreen, nur selbst erzeugte Testkopien. Aufruf: python tests/dunkle_seiten_test.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-dunkel-")
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
fz = ts.engine()
import engine as eng  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(80), info)


def near(a, b, tol=6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def png(color, w=60, h=40):
    p = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, w, h), False)
    p.set_rect(p.irect, color)
    return p.tobytes("png")


def page_doc(rotate=0):
    d = fz.open()
    p = d.new_page(width=300, height=400)
    p.draw_rect(fz.Rect(20, 20, 60, 60), color=None, fill=(1, 0, 0))
    p.draw_rect(fz.Rect(80, 20, 120, 60), color=None, fill=(1, 1, 0))
    p.draw_line(fz.Point(20, 80), fz.Point(200, 80), color=(0, 0, 0), width=2)
    p.insert_image(fz.Rect(20, 100, 140, 180), stream=png((40, 120, 200)))           # «Foto»
    eng.redact_rects(p, [fz.Rect(20, 200, 140, 230)])                                # echte Schwärzung
    d[0].set_rotation(rotate)
    return d


def views(d, scale=2.0):
    page = d[0]
    pix = page.get_pixmap(matrix=fz.Matrix(scale, scale), alpha=False)
    dark = eng.dark_view(page, pix, scale)

    def at(px, x, y):                                  # Punkt in ungedrehten Seitenkoordinaten
        pt = fz.Point(x, y) * page.rotation_matrix
        return px.pixel(int(pt.x * scale), int(pt.y * scale))
    return pix, dark, at


print("\n== Farben, Foto, Schwärzung (auch gedreht) ==")
for rot in (0, 90, 180, 270):
    d = page_doc(rot)
    before = d[0].read_contents()
    pix, dark, at = views(d)
    t = "%3d°" % rot
    check(t + " Weiss -> dunkelgrau #1e1e1e, nicht schwarz", near(at(dark, 250, 350), (30, 30, 30), 4), at(dark, 250, 350))
    check(t + " Schwarz -> hellgrau", near(at(dark, 100, 80), (230, 230, 230), 8), at(dark, 100, 80))
    r = at(dark, 40, 40)
    check(t + " Rot bleibt rot", r[0] > 180 and r[0] > r[1] + 60 and r[0] > r[2] + 60, r)
    y = at(dark, 100, 40)
    check(t + " Gelb bleibt gelblich", y[0] > y[2] + 30 and y[1] > y[2] + 30, y)
    check(t + " Foto unverändert", at(dark, 80, 140) == at(pix, 80, 140), at(dark, 80, 140))
    check(t + " Schwärzungsbalken bleibt schwarz", near(at(dark, 80, 215), (0, 0, 0), 3), at(dark, 80, 215))
    check(t + " Balken hat hellen Rand", near(at(dark, 80, 200.3), eng.DARK_BAR_EDGE, 3), at(dark, 80, 200.3))
    check(t + " Dokument unverändert", d[0].read_contents() == before)

print("\n== Scan ==")
d = fz.open()
p = d.new_page(width=300, height=400)
p.insert_image(p.rect, stream=png((255, 255, 255), 300, 400), keep_proportion=False)
_pix, dark, at = views(d)
check("Scan (ganze Seite ein Bild) wird abgedunkelt", near(at(dark, 150, 200), (30, 30, 30), 4), at(dark, 150, 200))

pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)


def settle(n=8):
    for _ in range(n):
        QTest.qWait(25)
        app.processEvents()


src = os.path.join(_WORK, "a.pdf")
page_doc().save(src)
w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1100, 800)
w.show()
w.open_file(src)
settle(16)


def paper():
    img = w.view.items[0].pixmap().toImage()
    c = img.pixelColor(int(img.width() * .9), int(img.height() * .9))
    return (c.red(), c.green(), c.blue())


def outputs(name):
    img, _ = w.render_image(0, 1.5)                                   # Weg des Druckens
    out = os.path.join(_WORK, name)
    r = w.call("export_png", pno=0, dpi=72)
    d = fz.open(src)
    d.save(out, no_new_id=True)
    img32 = img.convertToFormat(img.Format.Format_RGB32)             # ohne zufällige Füllbytes je Zeile
    px = bytes(img32.constBits())
    return px, r[1] if r else None, open(out, "rb").read()


print("\n== Menü, Anzeige, Ausgabe ==")
check("Standard: Schalter ein", w.dark_pages and w.a_night.isChecked())
w.apply_theme("light")
settle()
check("Hell: Seite weiss, Schalter ausgegraut",
      not w.night_pages and not w.a_night.isEnabled() and near(paper(), (255, 255, 255), 2), paper())
light = outputs("l.pdf")
def thumb_image():
    """Vorschaubild der ersten Seite in der Grösse, in der die Liste es zeichnet."""
    it = w.thumbs.item(0)
    return it.icon().pixmap(w.thumbs.tw, it.data(pe.THUMB_H_ROLE) + 20).toImage()


w.apply_theme("dark")
settle(12)
check("Dunkel: Seiten dunkel, Schalter bedienbar", w.night_pages and w.a_night.isEnabled())
check("Seite dunkel", near(paper(), (30, 30, 30), 4), paper())
check("Umschalten: Dokument nicht geändert", not w.modified)
icon = thumb_image()
check("Vorschaubild dunkel", icon.pixelColor(icon.width() // 2 + 30, icon.height() - 50).lightness() < 70,
      icon.pixelColor(icon.width() // 2 + 30, icon.height() - 50).name())
dark = outputs("d.pdf")
for i, what in enumerate(("Druck-Bild", "Bilderexport", "gespeicherte Datei")):
    check("%s in beiden Einstellungen gleich" % what, light[i] is not None and light[i] == dark[i])
ed = pe.InlineTextEdit(w, 0, (50, 300), {"family": "sans"}, 12, (0, 0, 0))
css = ed.styleSheet()
check("Schreibfeld: dunkler Grund, helle Schrift; gespeicherte Farbe bleibt schwarz",
      "30,30,30" in css and ed.color == (0, 0, 0) and "color: #e6e6e6" in css, css)
ed.deleteLater()

print("\n== Alle 7 Oberflächen, alle drei Farbmodi ==")
SCHEME = [False]
theme.system_is_dark = lambda a: SCHEME[0]           # nachgestelltes Windows-Farbschema


def icon_light():
    img = thumb_image()
    return img.pixelColor(img.width() // 2 + 30, img.height() - 50).lightness()


for design in theme.DESIGN_KEYS:
    w.set_design(design)
    for mode, sys_dark, dark in (("light", True, False), ("dark", False, True), ("system", False, False),
                                 ("system", True, True)):
        SCHEME[0] = sys_dark
        w.apply_theme(mode)
        settle(10)
        hint = w.night_overlay if design in theme.PILL_DESIGNS else w.night_label
        check("%s %s%s: Seite, Vorschau und Hinweis %s" % (design, mode, " (Windows dunkel)" if
                                                          mode == "system" and sys_dark else "",
                                                          "dunkel" if dark else "hell"),
              near(paper(), (30, 30, 30) if dark else (255, 255, 255), 4) and hint.isVisible() == dark
              and (icon_light() < 70) == dark and w.a_night.isEnabled() == dark, (paper(), icon_light()))
w.apply_theme("dark")
settle(10)
check("Umschalten: Dokument weiter unverändert", not w.modified)
w.set_design("lime")
settle(10)
w.view.set_zoom(3.0)
w.view.verticalScrollBar().setValue(600)
settle(10)
check("Pillen: Hinweis bleibt beim Blättern oben", w.night_overlay.y() == 8, w.night_overlay.y())
w.a_night.trigger()
settle(10)
check("Schalter aus im dunklen Modus: weisse Seiten",
      not w.night_pages and near(paper(), (255, 255, 255), 2) and not w.night_overlay.isVisible(), paper())


def restart(**values):
    global w
    w.modified = False
    w.close()
    for k, v in values.items():
        w.settings.setValue(k, v)
    w = pe.MainWindow()
    pe.OPEN_WINDOWS.append(w)
    w.resize(1100, 800)
    w.show()
    w.open_file(src)
    settle(16)


restart()
check("Neustart: Schalter bleibt aus, Seite weiss", not w.dark_pages and near(paper(), (255, 255, 255), 2))
w.settings.remove("dark_pages")
restart(theme="light", night_pages="true")
check("Alter Wert «night_pages» wird nicht übernommen (hell bleibt weiss)",
      not w.night_pages and near(paper(), (255, 255, 255), 2), paper())
menu = [a for a in w.findChildren(pe.QAction) if a.text() in ("Original", "PDF-Seiten")] if hasattr(pe, "QAction") else []
check("Keine getrennte Auswahl «PDF-Seiten» mehr", not hasattr(w, "pages_actions") and not menu)

print("\n== Geschwindigkeit ==")
d = fz.open()
p = d.new_page()
for i in range(60):
    p.insert_text((40, 40 + i * 12), "Zeile %d – Lorem ipsum dolor sit amet, consectetur adipiscing elit " % i)
    p.draw_line((40, 42 + i * 12), (500, 42 + i * 12))
for scale in (1.0, 2.5):
    t = time.perf_counter()
    for _ in range(10):
        pix = d[0].get_pixmap(matrix=fz.Matrix(scale, scale), alpha=False)
    a = (time.perf_counter() - t) / 10
    t = time.perf_counter()
    for _ in range(10):
        eng.dark_view(d[0], pix, scale)
    b = (time.perf_counter() - t) / 10
    check("Zusatz bei Zoom %.1f unter 60 ms" % scale, b < 0.06, "normal %.0f ms, dunkel +%.0f ms" % (a * 1000, b * 1000))

bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
w.modified = False
w.close()
sys.exit(1 if bad else 0)
