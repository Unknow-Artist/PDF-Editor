# -*- coding: utf-8 -*-
"""
«Text bearbeiten», Schritt 2: Innerhalb einer Zeile werden nur die geänderten Zeichen ersetzt. Schrift, Grösse,
Farbe und Position des Übrigen bleiben; der alte Text ist wirklich weg; ausserhalb der Stelle ändert sich kein Pixel.
Nur mit selbst erzeugten Test-PDFs in einem temporären Ordner. Aufruf: python tests/textedit_line_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-textzeile-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QTextEdit  # noqa: E402

import dialogs as dg  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()

check = ts.check
app = QApplication.instance() or QApplication([])
ts.quiet_messageboxes()
ASKED, ANSWERS, CHANGE, LOOK = [], [], [], []


def question(*a, **k):
    ASKED.append(a[2])
    return ANSWERS.pop(0) if ANSWERS else QMessageBox.No


NOTES, PICS, BOXES = [], [], []


def dialog_exec(self):
    for old, new in CHANGE:
        edit_ = self.findChild(QTextEdit)
        cursor = edit_.document().find(old)
        assert not cursor.isNull(), (old, edit_.toPlainText())
        cursor.insertText(new)
    if LOOK:                                    # auf die Vorschau warten, wie jemand, der hinschaut
        QTest.qWait(900)
        NOTES.append(self.note.text())
        PICS.append(shown_page())
        BOXES.append(self.frameGeometry())
        if LOOK[0] == "cancel":
            self.reject()
            return QDialog.Rejected
    self.accept()
    return QDialog.Accepted


QMessageBox.question = staticmethod(question)
dg.TextDialog.exec = dialog_exec
F = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
RED, BLUE = (.8, 0, 0), (0, 0, .8)


def writer(p, parts, fontfile="calibri.ttf"):
    """parts: (x, y, text, grösse, farbe[, schrift]); eingebettet (Teilschrift kommt durch subset_fonts)."""
    for x, y, t, size, color, *ff in parts:
        tw = fz.TextWriter(p.rect)
        tw.append((x, y), t, font=fz.Font(fontfile=os.path.join(F, ff[0] if ff else fontfile)), fontsize=size)
        tw.write_text(p, color=color)


def helv(p):
    p.insert_text((72, 100), "Der Preis betraegt 40 Franken im Monat.", fontsize=12, color=RED)
    p.insert_text((72, 116), "Die Kuendigung ist jederzeit moeglich.", fontsize=12)


def subset(p):
    writer(p, [(72, 100, "Die Miete betraegt 1250 Franken im Monat.", 14, BLUE),
               (72, 118, "Sie ist jeweils am Ersten zu bezahlen.", 14, (0, 0, 0))])


def mixed(p):
    f = fz.Font("helv")
    x = 72
    for t, size, color, name in (("Summe ", 12, (0, 0, 0), "helv"), ("gross ", 18, RED, "hebo"),
                                 ("und klein gedruckt", 9, BLUE, "helv")):
        p.insert_text((x, 100), t, fontsize=size, color=color, fontname=name)
        x += fz.Font(name).text_length(t, size)


def columns(p):
    for y, a, b in ((100, "Linke Spalte erste Zeile", "Rechte Spalte erste Zeile"),
                    (115, "Linke Spalte zweite Zeile", "Rechte Spalte zweite Zeile")):
        p.insert_text((72, y), a, fontsize=11)
        p.insert_text((320, y), b, fontsize=11)


def table(p):
    for i, row in enumerate((("Artikel", "Menge", "Preis"), ("Schraube", "200", "14.50"), ("Mutter", "150", "9.20"))):
        for j, cell in enumerate(row):
            p.insert_text((80 + 120 * j, 100 + 20 * i), cell, fontsize=11)
    for x in (72, 192, 312, 432):
        p.draw_line((x, 86), (x, 146))
    for y in (86, 106, 126, 146):
        p.draw_line((72, y), (432, y))


def tabs(p):
    p.insert_text((72, 100), "Name:", fontsize=12)
    p.insert_text((200, 100), "Muster Hans", fontsize=12)


def right_aligned(p):
    f = fz.Font("helv")
    for i, t in enumerate(("Bern, den 3. Mai", "Herr Beispiel")):
        p.insert_text((500 - f.text_length(t, 12), 100 + 15 * i), t, fontsize=12)


def tight(p):                   # rundum eng: rechts und darunter eine Linie
    p.insert_text((72, 100), "Kurzer Text", fontsize=12)
    p.draw_line((145, 80), (145, 120))
    p.draw_line((60, 106), (200, 106))


def paragraph(p):
    for i, t in enumerate(("Der Vertrag beginnt am ersten Januar und gilt", "danach jeweils weiter fuer ein Jahr, sofern er",
                           "nicht vorher gekuendigt wird.")):
        p.insert_text((72, 100 + 15 * i), t, fontsize=12)
    p.insert_text((72, 190), "Naechster Absatz bleibt stehen.", fontsize=12, color=RED)


def crowded(p):                 # unter dem Absatz ist kein Platz für eine weitere Zeile
    for i, t in enumerate(("Erste Zeile des vollen Absatzes hier", "zweite Zeile ebenfalls ganz gefuellt hier")):
        p.insert_text((72, 100 + 15 * i), t, fontsize=12)
    p.insert_text((72, 131), "Ueberschrift direkt darunter", fontsize=16, fontname="hebo")


def over_picture(p):
    pix = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 20, 20), False)
    pix.set_rect(pix.irect, (255, 230, 150))
    p.insert_image(fz.Rect(40, 60, 500, 160), pixmap=pix, keep_proportion=False)
    p.insert_text((72, 100), "Text auf farbigem Grund", fontsize=12)


def invisible(p):
    p.insert_text((72, 100), "Unsichtbare Texterkennung", fontsize=12, render_mode=3)


def turned(p):
    p.set_rotation(180)
    p.insert_text((72, 100), "Kopfueber auf der Seite", fontsize=12)


def raw(p, content):
    """Eigener Seiteninhalt, wie ihn andere Programme schreiben (Schrift: /helv)."""
    p.insert_text((0, 0), " ", fontsize=1)                     # trägt die Schrift in die Seite ein
    d = p.parent
    p.wrap_contents()
    x = d.get_new_xref()
    d.update_object(x, "<<>>")
    d.update_stream(x, content.encode("latin-1"))
    p.set_contents(x)


def one_block(p):               # alle Zeilen in einem Textblock, mit Unterschneidung (TJ)
    raw(p, "BT /helv 12 Tf 72 742 Td [(Erste Zeile ) -40 (mit Unterschneidung)] TJ 0 -16 TD (Zweite Zeile bleibt) Tj "
           "0 -16 TD (Dritte Zeile bleibt) Tj ET")


def scaled(p):                  # gespiegelte und verkleinerte Zeichenfläche (z. B. «Drucken als PDF» aus Browsern)
    raw(p, "q .5 0 0 -.5 0 842 cm BT /helv 24 Tf 1 0 0 -1 144 200 Tm (Verkleinert gezeichnete Zeile) Tj ET Q")


def cropped(p):
    p.insert_text((150, 200), "Seite mit beschnittenem Rand", fontsize=12)
    p.set_cropbox(fz.Rect(50, 80, 500, 700))


def linked(p):
    p.insert_text((72, 100), "Mehr auf der Webseite lesen", fontsize=12)
    p.insert_link({"kind": fz.LINK_URI, "from": fz.Rect(72, 88, 250, 104), "uri": "https://example.org/"})


def ligature(p):                # «tt» als eine gemeinsame Form, wie Word oder Browser es mit Calibri schreiben
    font = fz.Font(fontfile=os.path.join(F, "calibri.ttf"))
    tw = fz.TextWriter(p.rect)
    tw.append((72, 100), "Mutter und Tochter", font=font, fontsize=14)
    tw.write_text(p)
    d = p.parent
    xref, res = p.get_fonts()[0][0], p.get_fonts()[0][4]
    cmap = int(d.xref_get_key(xref, "ToUnicode")[1].split()[0])
    d.update_stream(cmap, d.xref_stream(cmap).replace(
        b"endcmap", b"1 beginbfchar\n<01a9> <00740074>\nendbfchar\nendcmap"))
    hexa = "".join("%04x" % (0x1a9 if g == "tt" else font.has_glyph(ord(g)))
                   for g in ["M", "u", "tt", "e", "r"] + list(" und Tochter"))
    p.wrap_contents()
    x = d.get_new_xref()
    d.update_object(x, "<<>>")
    d.update_stream(x, ("BT /%s 14 Tf 1 0 0 1 72 742 Tm <%s> Tj ET" % (res, hexa)).encode())
    p.set_contents(x)


def shown_page():
    """Das Bild der ersten Seite, wie es gerade im Fenster steht."""
    if w.view.items[0].pixmap().isNull():
        w.view.render_page(0)
    img = w.view.items[0].pixmap().toImage()
    return bytes(img.constBits())


def make(name, fn):
    d = fz.open()
    fn(d.new_page())
    if fn is subset:
        d.subset_fonts()
    path = os.path.join(_WORK, name + ".pdf")
    d.save(path, garbage=3)
    return path


def open_doc(name, fn):
    path = make(name, fn)
    w.modified = False
    assert w.open_file(path)
    QTest.qWait(60)
    ASKED.clear()


def edit(*changes, answer=None, at=None):
    CHANGE[:] = list(changes)
    ANSWERS[:] = [] if answer is None else [answer]
    blocks = w.blocks(0)
    r = blocks[0]["rect"] if at is None else next(b["rect"] for b in blocks if b["rect"].x0 > at - 5
                                                   and b["rect"].x0 < at + 5)
    w.edit_text_at(0, fz.Point(r.x0 + 3, r.y0 + 3))
    QTest.qWait(60)


def page():
    return ts.snap(w)[0]


def text():
    return " ".join(page().get_text().replace("\xa0", " ").split())


def chars():
    out = []
    for b in page().get_text("rawdict")["blocks"]:
        for ln in b.get("lines", []):
            for s in ln["spans"]:
                for c in s["chars"]:
                    out.append((c["c"], round(c["origin"][0], 1), round(c["origin"][1], 1), s["font"],
                                round(s["size"], 1), s["color"]))
    return out


def fonts_used():
    return sorted({f[3] for f in page().get_fonts()})


def samples(hide):
    pix = page().get_pixmap(dpi=110)
    z = 110 / 72
    pix.set_rect((fz.Rect(hide) * fz.Matrix(z, z)).irect, (255, 255, 255))
    return pix.samples


def outside_same(name, hide, *changes, **kw):
    """Ändern und prüfen, dass ausserhalb von `hide` kein Pixel anders ist."""
    before = samples(hide)
    edit(*changes, **kw)
    check("%s: keine Rückfrage" % name, not ASKED, ASKED)
    check("%s: ausserhalb der Stelle kein Unterschied" % name, samples(hide) == before)


w = pe.MainWindow()
w.resize(1200, 800)
w.show()

print("\n== Wort ändern, löschen, verlängern (Standardschrift) ==")
open_doc("helv", helv)
old, fonts_before = chars(), fonts_used()
outside_same("Wort ändern", (60, 86, 400, 105), ("40", "55"))
check("Wort ändern: neuer Text da, alter weg", "55 Franken" in text() and "40" not in text(), text())
check("Wort ändern: Zeile durchsuchbar", len(page().search_for("betraegt 55 Franken im")) == 1)
check("Wort ändern: Zeilenreihenfolge beim Kopieren", text().index("55 Franken") < text().index("Kuendigung"), text())
new = chars()
check("Unveränderte Zeichen: Ort, Schrift, Grösse, Farbe gleich",
      [c for c in old if not (c[1] < 210 and c[2] == 100.0 and c[0] in "40")] ==
      [c for c in new if not (c[1] < 210 and c[2] == 100.0 and c[0] == "5")])
check("Keine neue Schrift im PDF", fonts_used() == fonts_before, fonts_used())
check("Alter Text auch nicht unsichtbar im Inhalt", b"3430" not in page().read_contents().lower())
w.undo()
QTest.qWait(60)
check("Rückgängig stellt das Original her", chars() == old)
outside_same("Löschen", (60, 86, 400, 105), (" im Monat", ""))
check("Löschen: Text weg, Rest da", "Franken." in text() and "Monat." not in text(), text())
open_doc("helv2", helv)
outside_same("Verlängern", (60, 86, 460, 105), ("Monat", "Kalendermonat"))
check("Verlängern: neuer Text", "Kalendermonat." in text(), text())

print("\n== Eingebettete Teilschrift ==")
open_doc("subset", subset)
fonts_before = fonts_used()
outside_same("Teilschrift", (60, 84, 460, 105), ("1250", "1520"))
check("Teilschrift: neuer Text", "1520 Franken" in text() and "1250" not in text(), text())
check("Teilschrift: dieselbe Schrift", fonts_used() == fonts_before, fonts_used())
check("Teilschrift: Farbe bleibt", {c[5] for c in chars() if c[2] == 100.0} == {0x0000CC})
open_doc("subset2", subset)
before = bytes(w.checkpoint)
edit(("1250", "1389"), answer=QMessageBox.No)
check("Fehlende Zeichen: vorher gefragt, mit Zeichen und Ersatzschrift",
      len(ASKED) == 1 and "fehlen" in ASKED[0] and "3 8 9" in ASKED[0] and "Ersatzschrift: Calibri" in ASKED[0], ASKED)
check("Fehlende Zeichen + Nein: PDF unverändert", bytes(w.checkpoint) == before and not w.modified)
old = chars()
outside_same_after = samples((60, 84, 460, 105))
ASKED.clear()
edit(("1250", "1389"), answer=QMessageBox.Yes)
check("Ersatzschrift + Ja: neuer Text", "1389 Franken" in text() and "1250" not in text(), text())
check("Ersatzschrift: ausserhalb der Stelle kein Unterschied", samples((60, 84, 460, 105)) == outside_same_after)
new = chars()
check("Ersatzschrift: Grösse und Farbe bleiben", {(c[4], c[5]) for c in new if c[2] == 100.0} == {(14.0, 0x0000CC)})
check("Ersatzschrift: alles Übrige behält die Schrift des PDFs",
      [c for c in old if c[0] not in "125"] == [c for c in new if c[0] not in "1389"] or len(fonts_used()) == 2,
      fonts_used())
check("Ersatzschrift: Zeile durchsuchbar", len(page().search_for("betraegt 1389 Franken")) == 1)
edit(("1389", "1938"))
check("Zweite Änderung mit der Ersatzschrift geht genau", "1938 Franken" in text() and len(ASKED) == 1, (text(), ASKED))
saved = os.path.join(_WORK, "gespeichert.pdf")
assert w._write_reported(saved)
d = fz.open(saved)
check("Gespeicherte Datei: Text und Suche stimmen", "1938" in d[0].get_text() and len(d[0].search_for("Franken")) == 1)

print("\n== Vorschau ==")
open_doc("look", subset)
before, pic = bytes(w.checkpoint), shown_page()
LOOK[:] = ["cancel"]
edit(("1250", "1520"))
check("Vorschau zeigt die Änderung auf der Seite", PICS[-1] != pic)
check("Vorschau ohne Hinweis, wenn die Schrift reicht", NOTES[-1] == "", NOTES[-1])
check("Abbrechen: Bild und PDF wie vorher", shown_page() == pic and bytes(w.checkpoint) == before and not w.modified)
edit(("1250", "1389"))
check("Vorschau nennt fehlende Zeichen und Ersatzschrift",
      "3 8 9" in NOTES[-1] and "Ersatzschrift: Calibri" in NOTES[-1] and PICS[-1] != pic, NOTES[-1])
edit(("Monat.", "Monat" + "x" * 90 + "."))
check("Vorschau nennt den Grund, wenn es nicht geht", "Platz" in NOTES[-1], NOTES[-1])
LOOK[:] = ["apply"]
ASKED.clear()
edit(("1250", "1389"))
check("Nach gesehenem Hinweis: Übernehmen ohne Rückfrage", "1389" in text() and not ASKED, (text(), ASKED))
LOOK.clear()

print("\n== Gemischte Grössen und Farben ==")
open_doc("mixed", mixed)
look = {(c[3], c[4], c[5]) for c in chars()}
outside_same("Gemischt", (60, 76, 420, 108), ("klein", "sehr klein"))
check("Gemischt: alle Formate erhalten", {(c[3], c[4], c[5]) for c in chars()} == look)
check("Gemischt: neuer Text im Format der Stelle",
      {(c[4], c[5]) for c in chars()[-len("sehr klein gedruckt"):]} == {(9.0, 0x0000CC)}, text())

print("\n== Spalten, Tabelle, Tabstopp ==")
open_doc("columns", columns)
outside_same("Spalten", (60, 88, 310, 104), ("erste", "neue"), at=72)
check("Spalten: nur links geändert", "Linke Spalte neue Zeile" in text() and "Rechte Spalte erste Zeile" in text())
open_doc("table", table)
outside_same("Tabelle", (195, 107, 310, 125), ("200", "250"), at=200)
check("Tabelle: Zelle geändert", "250" in text() and "200" not in text(), text())
open_doc("tabs", tabs)
outside_same("Tabstopp", (195, 86, 320, 106), ("Hans", "Anna"), at=200)
check("Tabstopp: Ort bleibt", any(c[0] == "M" and c[1] == 200.0 for c in chars()) and "Muster Anna" in text())
open_doc("right", right_aligned)
edge = max(w_[2] for w_ in page().get_text("words") if w_[1] < 100)
outside_same("Rechtsbündig", (300, 86, 510, 104), ("3. Mai", "13. Mai"))
check("Rechtsbündig: rechter Rand bleibt",
      abs(max(w_[2] for w_ in page().get_text("words") if w_[1] < 100) - edge) < 0.6, text())
open_doc("picture", over_picture)
outside_same("Auf Bild", (60, 86, 300, 106), ("farbigem", "gelbem"))

print("\n== Andere Bauweisen ==")
for name, fn, hide, change, expect in (
        ("oneblock", one_block, (60, 86, 420, 105), ("Erste", "Neue"), "Neue Zeile mit Unterschneidung Zweite"),
        ("scaled", scaled, (60, 86, 420, 108), ("Zeile", "Reihe"), "Verkleinert gezeichnete Reihe"),
        ("cropped", cropped, (90, 108, 400, 126), ("Rand", "Band"), "beschnittenem Band"),
        ("linked", linked, (60, 86, 300, 106), ("lesen", "sehen"), "Webseite sehen")):
    open_doc(name, fn)
    outside_same(name, hide, change)
    check("%s: neuer Text, richtige Reihenfolge" % name, expect in text(), text())
    check("%s: ganze Zeile durchsuchbar" % name, len(page().search_for(expect.split(" Zweite")[0])) == 1)
check("Link bleibt erhalten", [ln.get("uri") for ln in page().get_links()] == ["https://example.org/"])

print("\n== Buchstabenverbindung ==")
open_doc("liga", ligature)
check("Ausgangslage: Verbindung wird als zwei Buchstaben gelesen", "Mutter und Tochter" in text(), text())
outside_same("Neben der Verbindung", (60, 86, 300, 106), ("Tochter", "Toch"))
check("Neben der Verbindung: Wort bleibt ganz", "Mutter und Toch" in text() and "Tochter" not in text(), text())
check("Verbindung bleibt als eine Form erhalten", b"01a9" in page().read_contents().lower())
open_doc("liga2", ligature)
outside_same("Verbindung selbst", (60, 86, 300, 106), ("Mutter", "Muter"))
check("Verbindung selbst geändert", "Muter und Tochter" in text(), text())

print("\n== Umbruch im Absatz ==")


def lines():
    return [" ".join(ln_[4] for ln_ in words) for words in (
        [x for x in page().get_text("words") if abs(x[3] - y) < 6] for y in (103, 118, 133, 148, 163)) if words]


open_doc("para", paragraph)
old = chars()
edit(("ersten Januar", "ersten ganz besonderen und langen Januar"))
check("Umbruch: ohne Rückfrage", not ASKED, ASKED)
now = lines()
check("Umbruch: Text vollständig und in Reihenfolge",
      "am ersten ganz besonderen und langen Januar und gilt danach jeweils weiter fuer ein Jahr, sofern er nicht "
      "vorher gekuendigt wird." in text(), text())
check("Umbruch: eine Zeile mehr, keine zu breit", len(now) == 4
      and max(x[2] for x in page().get_text("words") if x[3] < 160) <= 340, (now, len(now)))
check("Umbruch: vor der Stelle bleibt alles, wo es war", old[:24] == chars()[:24] or
      [c for c in old if c[2] == 100.0 and c[1] < 190] == [c for c in chars() if c[2] == 100.0 and c[1] < 190])
check("Umbruch: nächster Absatz unberührt",
      [c for c in old if c[2] == 190.0] == [c for c in chars() if c[2] == 190.0])
check("Umbruch: Zeilenabstand gleich", sorted({c[2] for c in chars()}) == [100.0, 115.0, 130.0, 145.0, 190.0],
      sorted({c[2] for c in chars()}))
w.undo()
QTest.qWait(60)
check("Umbruch: Rückgängig stellt das Original her", chars() == old)

open_doc("para3", paragraph)
LOOK[:] = ["apply"]
edit(("ersten Januar", "ersten ganz besonderen und langen Januar"))
check("Umbruch: Vorschau sagt es vorher an", "umbrochen" in NOTES[-1], NOTES[-1])
view_box = w.view.mapFromScene(w.view.to_scene(0, pe.geom.Rect(72, 88, 340, 149))).boundingRect()
para_box = view_box.translated(w.view.viewport().mapToGlobal(pe.QPoint(0, 0)))
check("Umbruch: Fenster verdeckt auch die neue Zeile nicht", not BOXES[-1].intersects(para_box), (BOXES[-1], para_box))
LOOK.clear()


def ff_font(p):                # Schrift mit «ff» als eigener Form (ToUnicode nennt das Zeichen U+FB00)
    font = fz.Font(fontfile=os.path.join(F, "calibri.ttf"))
    tw = fz.TextWriter(p.rect)
    tw.append((72, 100), "Wir treffen uns morgen", font=font, fontsize=14)
    tw.write_text(p)
    d = p.parent
    xref, res = p.get_fonts()[0][0], p.get_fonts()[0][4]
    cmap = int(d.xref_get_key(xref, "ToUnicode")[1].split()[0])
    gid = font.has_glyph(0xFB00)
    d.update_stream(cmap, d.xref_stream(cmap).replace(
        b"endcmap", b"1 beginbfchar\n<%04x> <fb00>\nendbfchar\nendcmap" % gid))
    code = lambda s: "".join("%04x" % font.has_glyph(ord(g)) for g in s)
    p.wrap_contents()
    x = d.get_new_xref()
    d.update_object(x, "<<>>")
    d.update_stream(x, ("BT /%s 14 Tf 1 0 0 1 72 742 Tm <%s> Tj /Span <</ActualText <FEFF00660066>>> BDC <%04x> Tj EMC "
                        "<%s> Tj ET" % (res, code("Wir tre"), gid, code("en uns morgen"))).encode())
    p.set_contents(x)


open_doc("ff", ff_font)
edit(("Wir", "Wir alle"))
check("«ff»-Form: verschoben und weiterhin als «ff» lesbar",
      not ASKED and "Wir alle treffen uns morgen" in text() and len(page().search_for("treffen")) == 1, (ASKED, text()))

open_doc("para2", paragraph)
edit(("Januar und gilt danach", "Januar. Er gilt dann"))
check("Änderung über zwei Zeilen", not ASKED and "ersten Januar. Er gilt dann jeweils weiter" in text(), (ASKED, text()))

open_doc("tight", tight)
open_doc("crowded", crowded)
before = bytes(w.checkpoint)
edit(("Erste Zeile", "Erste, wirklich sehr viel laengere Zeile"), answer=QMessageBox.No)
check("Kein Platz unter dem Absatz: fragt nach kleinerer Schrift",
      len(ASKED) == 1 and "verkleinern" in ASKED[0], ASKED)
check("Kein Platz + Nein: nichts überdeckt, PDF unverändert", bytes(w.checkpoint) == before and not w.modified)

open_doc("tight2", tight)
before, old = bytes(w.checkpoint), chars()
edit(("Text", "Text viel länger"), answer=QMessageBox.No)
check("Eng: Frage nennt die neue Grösse", len(ASKED) == 1 and "verkleinern" in ASKED[0] and "pt" in ASKED[0], ASKED)
check("Eng + Nein: PDF unverändert", bytes(w.checkpoint) == before and not w.modified)
ASKED.clear()
edit(("Text", "Text viel länger"), answer=QMessageBox.Yes)
check("Eng + Ja: Zeile verkleinert, nichts überdeckt",
      "Kurzer Text viel länger" in text() and {c[4] for c in chars()} == {max(c[4] for c in chars())}
      and max(c[4] for c in chars()) < 12 and max(x[2] for x in page().get_text("words")) < 145,
      (text(), {c[4] for c in chars()}))
open_doc("tight3", tight)
before = bytes(w.checkpoint)
edit(("Text", "Text " + "sehr viel länger " * 6))
check("Viel zu lang: nichts wird geändert", bytes(w.checkpoint) == before and not w.modified)

print("\n== Nicht möglich: Rückfrage, nichts verändert ==")
for name, fn, change, word in (("invisible", invisible, ("Texterkennung", "Erkennung"), "nicht genau"),):
    open_doc(name, fn)
    before = bytes(w.checkpoint)
    edit(change, answer=QMessageBox.No)
    check("%s: Grund genannt" % name, len(ASKED) == 1 and word in ASKED[0], ASKED)
    check("%s: PDF unverändert" % name, bytes(w.checkpoint) == before and not w.modified)
open_doc("turned", turned)
edit(("Seite", "Sache"), answer=QMessageBox.No)
check("Gedreht: Rückfrage vor dem Dialog", len(ASKED) == 1 and "gedreht" in ASKED[0], ASKED)

w.modified = False
w.close()
ts.finish(_WORK)
