# -*- coding: utf-8 -*-
"""
Objekte auswählen/verschieben/vergrössern/löschen (Textfelder, Formeln, Bilder), Bild aus der Zwischenablage,
Schriftgrösse -> Feldgrösse, Leuchtstift, Tastenkürzel-Fenster, Speichern-Frage beim Öffnen eines anderen
PDFs, zweites Fenster – ab 2.0 über den isolierten PDF-Dienst.
Offscreen, ohne Netzwerk. Aufruf: python tests/objects_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-objtest-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtCore import QMimeData, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox  # noqa: E402

import dialogs as dg  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()                     # Prüfstand
check, RESULTS = ts.check, ts.RESULTS


def D():
    return ts.snap(w)


def T(r):
    """Rechteck der Oberfläche (geom) für PyMuPDF-Aufrufe im Prüfstand."""
    return tuple(r)


app = QApplication(sys.argv)
ANSWER = [QMessageBox.Yes]
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: ANSWER[0])

import dialogs as _dlg_mod  # noqa: E402
_dlg_mod.SanitizeDialog.exec = lambda self: 1          # Bereinigen-Dialog: mit Vorgaben annehmen
for name, text in (("a.pdf", "Dokument A"), ("b.pdf", "Dokument B")):
    d = fz.open()
    p = d.new_page()
    p.insert_text((72, 100), text, fontsize=14)
    d.save(name)

w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1300, 900)
w.show()
assert w.open_file("a.pdf")
v = w.view
v.set_zoom(1.0)
QTest.qWait(100)


def vp(pno, x, y):
    return v.mapFromScene(v.pt_to_scene(pno, fz.Point(x, y)))


def drag(a, b, steps=6):
    QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, a)
    for i in range(1, steps + 1):
        QTest.mouseMove(v.viewport(), a + (b - a) * i / steps)
    QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, b)


def imgs(pno=0):
    return [o for o in w.objects(pno) if o.is_image]


# 1) Bild aus der Zwischenablage
img = QImage(200, 100, QImage.Format_RGB32)
img.fill(QColor("#d32f2f"))


def clip_png(qimg):
    """Zwischenablage wie von einem anderen Programm: kodierte PNG-Bytes (image/png). Ab 2.0.1 liest die
    Oberfläche nur solche Rohbytes; dekodiert wird im PDF-Dienst."""
    md_ = QMimeData()
    md_.setData("image/png", pe.png_bytes(qimg))
    _CLIPS.append(md_)                                  # Python-Objekt am Leben halten (wie «md» unten)
    QGuiApplication.clipboard().setMimeData(md_)


_CLIPS = []


_orig_imgdata = QMimeData.imageData
QMimeData.imageData = lambda self_: (_ for _ in ()).throw(AssertionError("Oberfläche dekodiert Zwischenablage-Bild"))
clip_png(img)
w.paste_clipboard()
check("Strg+V: Bild aus Zwischenablage eingefügt (Rohbytes, Dekodierung im Dienst)", len(imgs()) == 1,
      str(len(imgs())))
QMimeData.imageData = _orig_imgdata
o = imgs()[0] if imgs() else None
check("Eingefügtes Bild ist ausgewählt", o is not None and v.obj_sel == (0, o.kind, o.key), str(v.obj_sel))
check("Seitenverhältnis 2:1, Grösse 150 × 75 pt",
      o is not None and abs(o.rect.width - 150) < 1 and abs(o.rect.height - 75) < 1, str(o.rect if o else None))
f = os.path.join(_WORK, "bild.png")
img.save(f)
md = QMimeData()
md.setUrls([QUrl.fromLocalFile(f)])
QGuiApplication.clipboard().setMimeData(md)
w.paste_clipboard()
check("Strg+V: kopierte Bilddatei eingefügt", len(imgs()) == 2)
QGuiApplication.clipboard().setText("nur Text")
w.paste_clipboard()
check("Strg+V ohne Bild: nichts eingefügt", len(imgs()) == 2)
w.undo()
check("Einfügen rückgängig", len(imgs()) == 1)

# 2) Bild verschieben, Grösse ändern, löschen (Werkzeug «Lesen»)
w.set_tool(pe.T_VIEW)
o = imgs()[0]
c = fz.Point((o.rect.x0 + o.rect.x1) / 2, (o.rect.y0 + o.rect.y1) / 2)
drag(vp(0, c.x, c.y), vp(0, c.x + 80, c.y + 60))
o2 = imgs()[0]
check("Bild verschieben (ziehen)", abs(o2.rect.x0 - o.rect.x0 - 80) < 1.5 and abs(o2.rect.y0 - o.rect.y0 - 60) < 1.5,
      "%s -> %s" % (o.rect, o2.rect))
pix = D()[0].get_pixmap(dpi=36, clip=T(o2.rect))
red = pix.pixel(pix.width // 2, pix.height // 2)
check("Bild ist nach dem Verschieben sichtbar", red[0] > 180 and red[1] < 90, str(red))
QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, vp(0, (o2.rect.x0 + o2.rect.x1) / 2, o2.rect.y1 - 5))
drag(vp(0, o2.rect.x1, o2.rect.y1), vp(0, o2.rect.x1 + 75, o2.rect.y1 + 10))
o3 = imgs()[0]
check("Bild an der Ecke vergrössern (Seitenverhältnis bleibt)",
      o3.rect.width > o2.rect.width + 60 and abs(o3.rect.width / o3.rect.height - 2) < 0.05
      and abs(o3.rect.x0 - o2.rect.x0) < 1, "%s -> %s" % (o2.rect, o3.rect))
drag(vp(0, o3.rect.x1, (o3.rect.y0 + o3.rect.y1) / 2), vp(0, o3.rect.x1 - 100, (o3.rect.y0 + o3.rect.y1) / 2))
o4 = imgs()[0]
check("Bild am Rand schmaler (frei)", abs(o4.rect.width - (o3.rect.width - 100)) < 1.5
      and abs(o4.rect.height - o3.rect.height) < 1, "%s -> %s" % (o3.rect, o4.rect))
QTest.keyClick(v, Qt.Key_Right)
QTest.keyClick(v, Qt.Key_Down, Qt.ShiftModifier)
o5 = imgs()[0]
check("Pfeiltasten verschieben (1 pt / Shift 10 pt)", abs(o5.rect.x0 - o4.rect.x0 - 1) < 0.2
      and abs(o5.rect.y0 - o4.rect.y0 - 10) < 0.2, "%s -> %s" % (o4.rect, o5.rect))
w.a_delete.trigger()
check("Entf löscht das ausgewählte Bild (nicht die Seite)", len(imgs()) == 0 and w.doc.page_count == 1)
w.undo()
check("Löschen rückgängig", len(imgs()) == 1)

# 3) Textfeld: Klick = auswählen, Darüberfahren = nur aufleuchten, Doppelklick = bearbeiten, Entf = löschen
opened = []


def text_exec(self):
    opened.append(self.text())
    if not self.text():
        self.edit.setPlainText("Textfeld mit etwas längerem Inhalt")
    return QDialog.Accepted


pe.TextDialog.exec = text_exec
w.set_tool(pe.T_TEXTBOX)
drag(vp(0, 80, 300), vp(0, 260, 360))
boxes = [o for o in w.objects(0) if o.kind == "box" and not o.is_image]
check("Textfeld aufgezogen", len(boxes) == 1)
b = boxes[0]
w.set_tool(pe.T_VIEW)
opened.clear()
v.select_obj(None)
bc = fz.Point((b.rect.x0 + b.rect.x1) / 2, (b.rect.y0 + b.rect.y1) / 2)
QTest.mouseMove(v.viewport(), vp(0, bc.x, bc.y))
QTest.qWait(20)
check("Darüberfahren: leuchtet, öffnet nichts, wählt nicht aus",
      opened == [] and v.obj_sel is None and len(v.overlay) >= 1, "overlay=%d" % len(v.overlay))
QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, vp(0, bc.x, bc.y))
check("Klick wählt Textfeld aus (kein Dialog)", opened == [] and v.obj_sel == (0, "box", b.key))
QTest.mouseDClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, vp(0, bc.x, bc.y))
check("Doppelklick öffnet Bearbeiten", len(opened) == 1 and "längerem" in opened[0], str(opened))

# 4) Schrift grösser -> Feld grösser (Dialog und +/−)
b = [o for o in w.objects(0) if o.editable][0]
w0, s0 = b.box.data["w"], b.box.data["size"]


def bigger(self):
    self.size.setValue(self.size.value() * 2)
    return QDialog.Accepted


pe.TextDialog.exec = bigger
w.edit_box(0, b.box)
b2 = [o for o in w.objects(0) if o.editable][0]
check("Schrift ×2 im Dialog -> Feld doppelt so breit", abs(b2.box.data["size"] - 2 * s0) < 0.05
      and abs((b2.box.data["w"] - 2 * 3) - 2 * (w0 - 2 * 3)) < 4, "w %.1f -> %.1f" % (w0, b2.box.data["w"]))
check("Bearbeitetes Feld bleibt ausgewählt", v.obj_sel == (0, "box", b2.key))
QTest.keyClick(v, Qt.Key_Minus)
b3 = [o for o in w.objects(0) if o.editable][0]
check("Taste − : Schrift kleiner, Feld schmaler", b3.box.data["size"] < b2.box.data["size"]
      and b3.rect.width < b2.rect.width, "%.1f pt, %.1f -> %.1f" % (b3.box.data["size"], b2.rect.width, b3.rect.width))
QTest.keyClick(v, Qt.Key_Plus)
b4 = [o for o in w.objects(0) if o.editable][0]
check("Taste + : Schrift grösser, Feld breiter", b4.box.data["size"] > b3.box.data["size"]
      and b4.rect.width > b3.rect.width)
w.a_delete.trigger()
check("Entf löscht ausgewähltes Textfeld", not [o for o in w.objects(0) if o.editable]
      and w.doc.page_count == 1)
w.undo()

# 5) Formel: Doppelklick bearbeitet
pe.FormulaDialog.exec = lambda self: QDialog.Accepted
w.last_formula = r"x^y + a_{n+1}"
w.add_formula_at(0, fz.Point(100, 650))
fo = next(o for o in w.objects(0) if o.kind == "box" and o.box.data["kind"] == "formula")
seen = []
pe.FormulaDialog.exec = lambda self: (seen.append(self.tex()), QDialog.Rejected)[1]
fc = fz.Point((fo.rect.x0 + fo.rect.x1) / 2, (fo.rect.y0 + fo.rect.y1) / 2)
QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, vp(0, fc.x, fc.y))
check("Formel: Klick öffnet nichts", seen == [])
QTest.mouseDClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, vp(0, fc.x, fc.y))
check("Formel: Doppelklick öffnet Bearbeiten", seen == [r"x^y + a_{n+1}"], str(seen))
QTest.keyClick(v, Qt.Key_Escape)
check("Esc hebt Auswahl auf", v.obj_sel is None)

# 6) Leuchtstift
w.set_tool(pe.T_HLPEN)
w.width_spin.setValue(18)
drag(vp(0, 60, 95), vp(0, 260, 97))
pg0 = D()[0]
inks = [a for a in pg0.annots(types=[fz.PDF_ANNOT_INK])]
ok_hl = bool(inks) and abs(inks[-1].opacity - 0.4) < 0.01 and inks[-1].blendmode == "Multiply" \
    and abs(inks[-1].border["width"] - 18) < 0.1
check("Leuchtstift: durchscheinend, Multiplizieren, Breite 18", ok_hl,
      str((inks[-1].opacity, inks[-1].blendmode, inks[-1].border)) if inks else "keine")
w.set_tool(pe.T_INK)
check("Freihand behält eigene Stiftbreite", w.width_spin.value() == int(w.pen_width) and w.hl_width == 18)
check("Text unter Leuchtstift noch auffindbar", D()[0].search_for("Dokument A") != [])

# 7) Tastenkürzel-Fenster
shown = []
orig_exec = dg.ShortcutsDialog.exec
dg.ShortcutsDialog.exec = lambda self: (shown.append(self), self.show(), QTest.qWait(50), 0)[-1]
w.show_shortcuts()
sd = shown[0]
avail = sd.screen().availableGeometry()
check("Tastenkürzel: passt auf den Bildschirm", sd.width() <= avail.width() * 0.8 + 1
      and sd.height() <= avail.height() * 0.8 + 1, "%dx%d von %dx%d" % (sd.width(), sd.height(),
                                                                       avail.width(), avail.height()))
check("Tastenkürzel: Grösse veränderbar", sd.isSizeGripEnabled() and sd.minimumWidth() <= 320)
sd.filter.setText("zwischenablage")
visible = [i for i in range(sd.table.rowCount()) if not sd.table.isRowHidden(i)]
check("Tastenkürzel: Suche filtert", len(visible) == 1 and "Strg+V" in sd.table.item(visible[0], 1).text())
sd.close()

# 8) Anderes PDF öffnen: zuerst Speichern/Verwerfen/Abbrechen
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (os.path.join(_WORK, "b.pdf"), ""))
check("Dokument ist geändert", w.modified)
TARGET = ["here"]
asked = []
w.ask_open_target = lambda path: (asked.append(path), TARGET[0])[1]
ANSWER[0] = QMessageBox.Cancel
w.open_dialog()
check("Abbrechen: bleibt beim geänderten Dokument", w.path.endswith("a.pdf") and w.modified)
ANSWER[0] = QMessageBox.Discard
w.open_dialog()
check("Verwerfen: anderes PDF geöffnet, Änderungen weg", w.path.endswith("b.pdf") and not w.modified
      and "Dokument B" in D()[0].get_text())
check("Verwerfen: Originaldatei unverändert", "Dokument A" in fz.open("a.pdf")[0].get_text()
      and len(list(fz.open("a.pdf")[0].annots())) == 0)
w.set_tool(pe.T_HLPEN)
drag(vp(0, 60, 95), vp(0, 200, 97))
ANSWER[0] = QMessageBox.Save
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (os.path.join(_WORK, "a.pdf"), ""))
w.open_dialog()
check("Speichern: Änderung gesichert, dann geöffnet", w.path.endswith("a.pdf")
      and len(list(fz.open("b.pdf")[0].annots())) == 1)
check("Beim Öffnen wird nach dem Fenster gefragt", len(asked) == 3, str(len(asked)))
TARGET[0] = None
w.open_dialog()
check("Fenster-Frage abgebrochen: nichts passiert", w.path.endswith("a.pdf") and len(pe.OPEN_WINDOWS) == 1)
TARGET[0] = "new"
w.modified = True
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (os.path.join(_WORK, "b.pdf"), ""))
ANSWER[0] = QMessageBox.Cancel        # darf nicht gefragt werden – neues Fenster lässt das alte unberührt
w.open_dialog()
check("«In neuem Fenster»: altes PDF bleibt (mit Änderungen) offen", w.path.endswith("a.pdf") and w.modified
      and len(pe.OPEN_WINDOWS) == 2 and pe.OPEN_WINDOWS[-1].path.endswith("b.pdf"))
pe.OPEN_WINDOWS[-1].close()
w.modified = False
ANSWER[0] = QMessageBox.Yes
w2 = w.open_in_new_window(os.path.join(_WORK, "b.pdf"))
check("In neuem Fenster öffnen: beide Dokumente offen", w2 is not None and w.path.endswith("a.pdf")
      and w2.path.endswith("b.pdf") and len(pe.OPEN_WINDOWS) == 2)
w2.close()
check("Zweites Fenster schliessen", len(pe.OPEN_WINDOWS) == 1)

# 9) Ab 1.7.0: Bilder vor / hinter Text und Textfelder legen
import boxes as bx  # noqa: E402
from PySide6.QtWidgets import QMenu  # noqa: E402
d = fz.open()
pg = d.new_page()
pg.insert_text((60, 160), "HINTERGRUND", fontsize=48)
pg.insert_text((60, 400), "unten", fontsize=12)
d.save("z.pdf")
ANSWER[0] = QMessageBox.Discard
w.modified = False
assert w.open_file("z.pdf")
v.set_zoom(1.0)
w.set_tool(pe.T_VIEW)
red = QImage(400, 120, QImage.Format_RGB32)
red.fill(QColor("#ff0000"))
clip_png(red)
w.paste_clipboard()
im = imgs()[0]
tr = D()[0].search_for("HINTERGRUND")[0]


def dark_in_text():
    pm = D()[0].get_pixmap(dpi=72, clip=tr & T(im.rect))
    return sum(1 for y in range(pm.height) for x in range(pm.width) if max(pm.pixel(x, y)) < 60)


v.select_obj(None)
im = imgs()[0]
# Bild so verschieben, dass es den Text überdeckt
w.move_object(0, im, tr.x0 - im.rect.x0, tr.y0 - 20 - im.rect.y0)
im = imgs()[0]
check("Bild liegt vor dem Text (Text verdeckt)", dark_in_text() == 0, str(dark_in_text()))
w.a_back.trigger()
im = imgs()[0]
check("«Hinter den Text»: Text sichtbar über dem Bild", dark_in_text() > 50 and v.obj_sel == (0, "box", im.key),
      str(dark_in_text()))
w.save_as_path = None
w._write(os.path.join(_WORK, "z_out.pdf"))
chk = fz.open(os.path.join(_WORK, "z_out.pdf"))
pmc = chk[0].get_pixmap(dpi=72, clip=tr & T(im.rect))
check("Reihenfolge bleibt nach dem Speichern", sum(1 for y in range(pmc.height) for x in range(pmc.width)
                                                   if max(pmc.pixel(x, y)) < 60) > 50
      and len(bx.list_boxes(chk, 0)) == 1)
w.a_front.trigger()
check("«Ganz nach vorne»: Bild wieder vor dem Text", dark_in_text() == 0)
# Textfeld über dem Bild, dann Bild eine Ebene nach vorne / hinten
pe.TextDialog.exec = lambda self: (self.edit.setPlainText("TEXTFELD"), self.size.setValue(30), QDialog.Accepted)[2]
im = imgs()[0]
w.add_text_at(0, fz.Point(im.rect.x0 + 10, im.rect.y0 + 10))
order = [o.label for o in w.objects(0)]
check("Neues Textfeld liegt über dem Bild", order == ["Bild", "Textfeld"], str(order))
im = imgs()[0]
v.select_obj(0, im)
w.a_forward.trigger()
order = [o.label for o in w.objects(0)]
check("Bild eine Ebene nach vorne (vor das Textfeld)", order == ["Textfeld", "Bild"], str(order))
w.a_backward.trigger()
order = [o.label for o in w.objects(0)]
check("Bild eine Ebene nach hinten (hinter das Textfeld)", order == ["Bild", "Textfeld"], str(order))
w.undo()
check("Anordnen rückgängig", [o.label for o in w.objects(0)] == ["Textfeld", "Bild"])
# Bild aus älterer Version (Anmerkung) wird beim Anordnen umgewandelt
dd = D()                                  # Stand wie aus einer älteren Version: Bild als Stempel-Anmerkung
a_old = dd[0].add_stamp_annot(fz.Rect(60, 380, 200, 420), stamp=dg.png_bytes(red))
a_old.set_info(content="Bild")
a_old.update()
assert w._restore(dd.tobytes(garbage=0))  # in den Dienst laden (wie Rückgängig)
old = next(o for o in w.objects(0) if o.kind == "img")
w.restack_object(0, old, "back")
check("Alte Bild-Anmerkung -> hinter den Text", not [o for o in w.objects(0) if o.kind == "img"]
      and len([o for o in w.objects(0) if o.is_image]) == 2
      and fz.Rect(59.5, 379.5, 200.5, 420.5).contains(T(w.objects(0)[0].rect))
      and abs(w.objects(0)[0].rect.height - 40) < 0.5,       # sichtbares Bild bleibt gleich (Seitenverh.)
      str([(o.label, o.rect) for o in w.objects(0)]))
# Schwärzen über einem Bild-Objekt entfernt die Bildpixel
im = [o for o in w.objects(0) if o.is_image][-1]
w.redact_rect(0, fz.Rect(im.rect.x0 + 20, im.rect.y0 + 20, im.rect.x0 + 60, im.rect.y0 + 60))
# ab 2.0.1: Das ZWEITE Bild auf der Seite hat denselben Inhalt (gleiches PNG) – die Originalpixel der Fläche
# liegen also weiterhin in der Datei. Die Endprüfung muss das melden (Speichern ohne Bestätigung abgebrochen).
try:
    w._write(os.path.join(_WORK, "z_red_block.pdf"))
    blocked = False
except sec.RedactionError as ex:
    blocked = "Originalbild" in str(ex)
check("2.0.1: gleiches Originalbild an anderer Stelle -> Endprüfung meldet Rest, nicht gespeichert",
      blocked and not os.path.exists(os.path.join(_WORK, "z_red_block.pdf")))
w._accepted_residue = {"Originalbild aus geschwärzter Fläche"}     # bewusst akzeptiert (wie im Dialog)
w._write(os.path.join(_WORK, "z_red.pdf"))
chk = fz.open(os.path.join(_WORK, "z_red.pdf"))
changed = False
for x in range(1, chk.xref_length()):
    if chk.xref_get_key(x, "Subtype")[1] == "/Image":
        pm = fz.Pixmap(chk, x)
        if pm.width >= 300:
            sx, sy = pm.width / im.rect.width, pm.height / im.rect.height
            px = pm.pixel(int(40 * sx), int(40 * sy))
            changed = changed or px[:3] != (255, 0, 0)
check("Schwärzen entfernt Bildpixel im Bild-Objekt", changed)

# 10) Seiten löschen nur per Rechtsklick in der Seitenleiste
w.view.select_obj(None)
w.thumbs.setCurrentRow(0)
w.insert_blank(True)
n = w.doc.page_count
w.a_delete.trigger()
check("Entf ohne Auswahl löscht keine Seite", w.doc.page_count == n)
check("Kein Löschen-Knopf in der Seiten-Werkzeugleiste", w.a_del_page not in w.page_bar.actions())
seiten = next(a.menu() for a in w.menuBar().actions() if a.text() == "&Seiten")
check("Kein «Seite löschen» im Menü Seiten", not any("löschen" in a.text() for a in seiten.actions()))
captured = []


class _CaptureMenu(QMenu):          # Menü nicht wirklich öffnen, nur die Einträge merken
    def exec(self, *a, **k):
        captured.extend(x.text() for x in self.actions())


_real_menu = pe.QMenu
pe.QMenu = _CaptureMenu
w.thumbs.item(1).setSelected(True)
w._thumb_context_menu(w.thumbs.visualItemRect(w.thumbs.item(1)).center())
check("Rechtsklick auf Seite bietet «löschen»", any("löschen" in t for t in captured), str(captured))
pe.QMenu = _real_menu

for win in list(pe.OPEN_WINDOWS) + [w]:
    win.modified = False
    win.svc.shutdown()
sys.exit(ts.finish())
