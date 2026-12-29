# -*- coding: utf-8 -*-
"""
Tests für Hoch-/Tiefzahlen, Formeln, Block-Erkennung, verschiebbare Textfelder (ab 2.0 über den PDF-Dienst).
Offscreen, ohne Netzwerk. Aufruf: python tests/boxes_test.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-boxtest-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402
import dialogs as dg  # noqa: E402
import fonts  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()                     # Prüfstand (Dienst-Module werden hier als Einheiten geprüft)
import boxes as bx  # noqa: E402
import formula as fm  # noqa: E402
check, RESULTS = ts.check, ts.RESULTS


def D():
    return ts.snap(w)


app = QApplication(sys.argv)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
import dialogs as _dlg_mod  # noqa: E402
_dlg_mod.SanitizeDialog.exec = lambda self: 1          # Bereinigen-Dialog: mit Vorgaben annehmen
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)

# --- Testdokument: Formelzeile wie in einer Übungsaufgabe (viele Einzelteile) ---
d = fz.open()
p = d.new_page()
tw = fz.TextWriter(p.rect)
helv, tiro = fz.Font("helv"), fz.Font("tiro")
tw.append((60, 100), "(a) Start with ", font=helv, fontsize=11)
tw.append((tw.last_point.x, 100), "m", font=tiro, fontsize=11)
tw.append((tw.last_point.x, 103), "1", font=helv, fontsize=8)              # tiefgestellt
tw.append((tw.last_point.x + 1, 100), " = (3, 0) and ", font=helv, fontsize=11)
tw.append((tw.last_point.x, 100), "x", font=tiro, fontsize=11)
tw.append((tw.last_point.x, 95), "2", font=helv, fontsize=8)               # hochgestellt
tw.append((tw.last_point.x + 1, 100), ". Run k-means until it stops and", font=helv, fontsize=11)
tw.append((60, 114), "compute the WCSS.", font=helv, fontsize=11)
tw.append((60, 140), "(b) Second item of the list.", font=helv, fontsize=11)
tw.append((60, 200), "Geheim: Kontonummer 4711", font=helv, fontsize=11)
tw.write_text(p)
r = d.new_page()
r.insert_text((72, 100), "Gedrehte Seite", fontsize=12)
r.set_rotation(90)
d.save("box_in.pdf")

w = pe.MainWindow()
w.resize(1300, 900)
assert w.open_file("box_in.pdf")

# 1) Block-Erkennung
blk = w.block_at(0, fz.Point(300, 98))
check("Block statt Einzelteile", blk is not None and blk["n_lines"] == 2,
      "%d Zeilen" % (blk["n_lines"] if blk else 0))
check("Listenpunkt (b) eigener Block", w.block_at(0, fz.Point(100, 137)) is not blk)
info = blk["info"]                  # im Dienst ausgewertet
scripts = {s[0]: s[3] for s in info["segs"]}
check("Tiefzahl erkannt", scripts.get("1") == -1, str(info["segs"][:5]))
check("Hochzahl erkannt", scripts.get("2") == 1)
plain = fonts.segs_text(info["segs"])
check("Blocktext vollständig", "Run k-means until it stops and compute the WCSS." in plain, repr(plain))

# 2) Rich-Text-Dialog: Hoch-/Tiefzahlen bleiben erhalten
dlg = dg.TextDialog(w, "t", mode="edit", segs=[["H", False, False, 0], ["2", False, False, -1],
                                                ["O x", False, False, 0], ["2", False, False, 1]])
check("Dialog: Hoch-/Tiefzahlen Hin/Zurück", dlg.segs() == [["H", False, False, 0], ["2", False, False, -1],
                                                            ["O x", False, False, 0], ["2", False, False, 1]],
      str(dlg.segs()))

# 3) Block bearbeiten -> verschiebbares Textfeld
# Ohne Änderung bleibt das PDF wie es ist -> kleinste Änderung (Grösse +0.1 pt), der Text bleibt derselbe
pe.TextDialog.exec = lambda self: (self.size.setValue(self.size.value() + 0.1), QDialog.Accepted)[1]
w.edit_text_at(0, fz.Point(300, 98))
boxes = w.boxes(0)
t = D()[0].get_text()
check("Block -> Textfeld", len(boxes) == 1 and "compute the WCSS." in t and t.count("Start with") == 1,
      str(len(boxes)))
b0 = boxes[0]
w.move_box(0, b0, 50, 120)
b1 = w.boxes(0)[0]
check("Textfeld verschieben", abs(b1.rect.x0 - b0.rect.x0 - 50) < 0.01 and abs(b1.rect.y0 - b0.rect.y0 - 120) < 0.01,
      "%s -> %s" % (b0.rect, b1.rect))
w.undo()
check("Verschieben rückgängig", abs(w.boxes(0)[0].rect.y0 - b0.rect.y0) < 0.01)
w.redo()

# 4) Text + Formel neu einfügen, bearbeiten, entfernen
def text_exec(self):
    self.edit.setPlainText("E = mc")
    c = self.edit.textCursor()
    c.movePosition(c.MoveOperation.End)
    self.edit.setTextCursor(c)
    self.sup.click()                        # wie ein Klick auf «x²»
    self.edit.insertPlainText("2")
    return QDialog.Accepted
pe.TextDialog.exec = text_exec
w.add_text_at(0, fz.Point(300, 400))
tb = w.box_at(0, fz.Point(305, 405))
check("Text mit Hochzahl einfügen", tb is not None and tb.data["segs"][-1] == ["2", False, False, 1],
      str(tb.data["segs"] if tb else None))

pe.FormulaDialog.exec = lambda self: QDialog.Accepted
w.last_formula = r"\mu_1=\left(\frac{1+0}{2},\frac{0+1}{2}\right)=(0.5,0.5)"
w.add_formula_at(0, fz.Point(100, 500))
fb = w.box_at(0, fz.Point(110, 510))
check("Formel einfügen", fb is not None and fb.data["kind"] == "formula" and "0.5" in D()[0].get_text())

def formula_edit(self):
    self.edit.setPlainText(r"\sqrt{13}")
    return QDialog.Accepted
pe.FormulaDialog.exec = formula_edit
w.edit_box(0, fb)
fb2 = w.box_at(0, fz.Point(110, 510))
check("Formel bearbeiten", fb2 is not None and fb2.data["tex"] == r"\sqrt{13}" and "13" in D()[0].get_text(),
      fb2.data["tex"] if fb2 else "")
n = len(w.boxes(0))
w.erase_at(0, fz.Point(110, 510))
check("Radierer entfernt Textfeld", len(w.boxes(0)) == n - 1)

try:
    fm.layout(r"\frac{1", {"family": "sans"}, 12)
    bad = False
except fm.FormulaError:
    bad = True
check("Formel-Fehler wird sauber gemeldet", bad)

# ab 2.2: Matrizen, Akzente, Fett
_m = lambda s: fm.layout(s, {"family": "sans"}, 12)  # noqa: E731
h1 = _m("x").__getitem__(2)
hm = _m(r"\begin{pmatrix} a \\ b \\ c \end{pmatrix}")[2]
check("Matrix pmatrix: 3 Zeilen, höher als eine Zeile", hm > 2.2 * h1, "%.1f / %.1f" % (hm, h1))
check("Matrix bmatrix/vmatrix/cases/Akzente/Fett setzen", all(_m(s)[1] > 0 for s in (
    r"\begin{bmatrix} a & b \\ c & d \\ \end{bmatrix}", r"\begin{vmatrix} 1 & 2 \\ 3 & 4 \end{vmatrix}",
    r"\begin{cases} x & x>0 \\ 0 & \text{sonst} \end{cases}", r"\hat y \bar{x} \vec v \tilde a \dot x",
    r"\mathbf{1.14} \boldsymbol{x} \mathbb{R}", r"\max(0,\ 2.6)")))
bad_f = 0
for s_ in (r"\begin{pmatrix} a", r"\begin{foo} a \end{foo}", r"\begin{pmatrix} a \end{bmatrix}", r"\end{pmatrix}", r"\hat"):
    try:
        _m(s_)
    except fm.FormulaError:
        bad_f += 1
check("Matrix/Akzent: Fehler werden gemeldet", bad_f == 5, str(bad_f))
try:
    _m(r"\begin{matrix} " + r" \\ ".join("a" for _ in range(40)) + " \end{matrix}")
    big_ok = False
except fm.FormulaError:
    big_ok = True
check("Matrix: Grössenbegrenzung", big_ok)

try:
    fm.layout("x" * (fm.MAX_LEN + 1), {"family": "sans"}, 12)
    long_ok = False
except fm.FormulaError:
    long_ok = True
check("Formel-Längenbegrenzung", long_ok)

# 5) Gedrehte Seite: Verschieben folgt der Ansicht
pe.TextDialog.exec = lambda self: (self.edit.setPlainText("Rot"), QDialog.Accepted)[1]
cp = fz.Point(80, 80) * D()[1].derotation_matrix
w.add_text_at(1, cp)
rb = w.boxes(1)[0]
v0 = w.doc[1].page_rect_to_view(rb.rect)
w.move_box(1, rb, 40, 0)
v1 = w.doc[1].page_rect_to_view(w.boxes(1)[0].rect)
check("Gedrehte Seite: nach rechts verschieben", abs(v1.x0 - v0.x0 - 40) < 0.5 and abs(v1.y0 - v0.y0) < 0.5,
      "%s -> %s" % (v0, v1))
dirs = [ln["dir"] for b in D()[1].get_text("dict")["blocks"] if b["type"] == 0 for ln in b["lines"]
        if "Rot" in "".join(s["text"] for s in ln["spans"])]
check("Gedrehte Seite: Text aufrecht", bool(dirs) and abs(dirs[0][1]) > 0.9, str(dirs))

# 6) Schwärzen über einem Textfeld entfernt auch die gespeicherten Feld-Daten
pe.TextDialog.exec = lambda self: (self.size.setValue(self.size.value() + 0.1), QDialog.Accepted)[1]
w.edit_text_at(0, fz.Point(100, 197))           # «Geheim» wird Textfeld (Daten enthalten den Text)
gb = w.box_at(0, fz.Point(100, 197))
check("Geheim-Block als Textfeld", gb is not None)
w.redact_rect(0, D()[0].search_for("4711")[0])
w.save_as_path = None
out = os.path.join(_WORK, "box_out.pdf")
w._write(out)
raw = open(out, "rb").read()
chk = fz.open(out)
leak = any("4711" in (bx.data_text(chk, x) or "") for x in bx.all_data_xrefs(chk))
streams = b"".join((chk.xref_stream(x) or b"") for x in range(1, chk.xref_length()) if chk.xref_is_stream(x))
check("Schwärzen: Text weg", "4711" not in chk[0].get_text())
check("Schwärzen: keine Feld-Daten mit Text", not leak and b"4711" not in raw and b"4711" not in streams)

# 7) Gespeicherte Felder bleiben bearbeitbar
lb = bx.list_boxes(chk, 0)
check("Textfelder nach Speichern wiedererkannt", len(lb) >= 2, str(len(lb)))

# 8) Manipulierte Daten aus fremden PDFs
bad = {"v": 1, "kind": "text", "segs": [["x", 0, 0, 7]], "font": {"path": "C:\\evil\\x.ttf", "name": "x"},
       "size": 1e9, "color": [9, -1, "a"], "prect": [0, 0, 10, 10], "line_gap": 99}
c = bx.clean_data(bad)
check("Fremde Daten: Pfad/Werte bereinigt", c is not None and "path" not in c["font"] and c["size"] == 400
      and c["segs"][0][3] == 0 and c["line_gap"] == 3.0 and all(0 <= v <= 1 for v in c["color"]), str(c))
check("Fremde Daten: zu viele Teile abgelehnt",
      bx.clean_data(dict(bad, segs=[["a", 0, 0, 0]] * (bx.MAX_SEGS + 1))) is None)
check("Fremde Daten: falsche Version abgelehnt", bx.clean_data(dict(bad, v=2)) is None)
dd = fz.open()
pp = dd.new_page()
name = bx.create(dd, 0, (50, 50), {"v": 1, "kind": "text", "segs": [["Hallo", 0, 0, 0]], "font": {"family": "sans"},
                                   "size": 12, "color": [0, 0, 0]})
xr = bx.list_boxes(dd, 0)[0].xref
dd.xref_set_key(xr, bx.KEY, fz.get_pdf_str("{kaputt" * 10))
check("Fremde Daten: kaputtes JSON ignoriert", bx.list_boxes(dd, 0) == [])
dd.xref_set_key(xr, bx.KEY, fz.get_pdf_str(json.dumps({"v": 1, "kind": "text", "segs": "x" * 300000})))
check("Fremde Daten: zu gross ignoriert", bx.list_boxes(dd, 0) == [])

# 9) Mit der Maus: Textfeld ziehen = verschieben, klicken = bearbeiten
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
w.show()
w.set_tool(pe.T_EDIT)
v = w.view
v.goto_page(0)
QTest.qWait(100)
mb = w.box_at(0, fz.Point(305, 405))
mc = fz.Point((mb.rect.x0 + mb.rect.x1) / 2, (mb.rect.y0 + mb.rect.y1) / 2)    # Mitte = verschieben


def vp(x, y):
    return v.mapFromScene(v.pt_to_scene(0, fz.Point(x, y)))


A, B = vp(mc.x, mc.y), vp(mc.x + 50, mc.y + 40)
QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, A)
for i in range(1, 6):
    QTest.mouseMove(v.viewport(), A + (B - A) * i / 5)
QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, B)
mb2 = w.box_at(0, mc + (50, 40))
check("Maus: Textfeld ziehen", mb2 is not None and abs(mb2.rect.x0 - mb.rect.x0 - 50) < 2
      and abs(mb2.rect.y0 - mb.rect.y0 - 40) < 2, "%s -> %s" % (mb.rect, mb2.rect if mb2 else None))
opened = []
pe.TextDialog.exec = lambda self: (opened.append(self.text()), QDialog.Rejected)[1]
QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, vp(mc.x + 50, mc.y + 40))
check("Maus: Klick wählt nur aus (kein Dialog)", opened == [] and v.obj_sel is not None
      and v.obj_sel[1] == "box", str(v.obj_sel))
QTest.mouseDClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, vp(mc.x + 50, mc.y + 40))
check("Maus: Doppelklick öffnet Bearbeiten", opened == ["E = mc2"], str(opened))

# 10) Grösse ändern mit der Maus (rechte Kante / Ecke ziehen)
pe.TextDialog.exec = lambda self: (self.edit.setPlainText(
    "Ein langer Text, der beim Schmalerziehen des Feldes umbrechen muss."), QDialog.Accepted)[1]
w.add_text_at(0, fz.Point(60, 600))
rb = w.box_at(0, fz.Point(62, 602))
r0 = pe.geom.Rect(rb.rect)
QTest.qWait(50)
sc = v.to_scene(0, r0)


def scene_vp(x, y):
    return v.mapFromScene(x, y)


QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, scene_vp(sc.center().x(), sc.center().y()))
A = scene_vp(sc.right(), sc.center().y())
B = scene_vp(sc.left() + sc.width() * 0.45, sc.center().y())
QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, A)
for i in range(1, 6):
    QTest.mouseMove(v.viewport(), A + (B - A) * i / 5)
QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, B)
rb2 = w.box_at(0, fz.Point(62, 602))
lines = {round(s0["bbox"][1]) for bl in D()[0].get_text("dict", clip=tuple(rb2.rect))["blocks"]
         for ln in bl.get("lines", []) for s0 in ln["spans"]} if rb2 else set()
check("Maus: Feld schmaler ziehen = Umbruch", rb2 is not None and rb2.rect.width < r0.width * 0.6
      and abs(rb2.rect.x0 - r0.x0) < 1 and len(lines) >= 2 and rb2.data["wrap"],
      "%s -> %s, %d Zeilen" % (r0, rb2.rect if rb2 else None, len(lines)))
sc = v.to_scene(0, rb2.rect)
A = scene_vp(sc.right(), sc.bottom())
B = A + (A - A) + type(A)(60, 50)
QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, A)
for i in range(1, 6):
    QTest.mouseMove(v.viewport(), A + (B - A) * i / 5)
QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, B)
rb3 = w.box_at(0, fz.Point(62, 602))
check("Maus: Ecke ziehen = breiter und länger", rb3 is not None and rb3.rect.width > rb2.rect.width + 20
      and rb3.rect.height > rb2.rect.height + 15, "%s -> %s" % (rb2.rect, rb3.rect if rb3 else None))
w.undo()
check("Grösse ändern rückgängig", abs(w.box_at(0, fz.Point(62, 602)).rect.width - rb2.rect.width) < 0.5)

pe.FormulaDialog.exec = lambda self: QDialog.Accepted
w.last_formula = r"x^{12}+a_{n+1}"
w.add_formula_at(0, fz.Point(300, 650))
f0 = w.box_at(0, fz.Point(302, 652))
w.resize_box(0, f0, pe.geom.Rect(f0.rect.x0, f0.rect.y0, f0.rect.x0 + f0.rect.width * 2,
                                 f0.rect.y0 + f0.rect.height * 2), "br")
f1 = w.box_at(0, fz.Point(302, 652))
check("Formel proportional vergrössern", f1 is not None and abs(f1.data["size"] - 2 * f0.data["size"]) < 0.2,
      "%s -> %s pt" % (f0.data["size"], f1.data["size"] if f1 else None))

# 11) Beliebige Hoch-/Tiefzahlen per Schnelleingabe ^ und _
from PySide6.QtCore import QMimeData  # noqa: E402
dg.RichEdit.quick = True
td = dg.TextDialog(w, "t", mode="add")
td.quick.setChecked(True)
td.show()
td.edit.setFocus()
QTest.keyClicks(td.edit, "x^y + a_{n+1} = e^-x2 z")
segs = td.segs()
check("Schnelleingabe x^y, a_{n+1}, e^-x2", segs == [["x", False, False, 0], ["y", False, False, 1],
                                                     [" + a", False, False, 0], ["n+1", False, False, -1],
                                                     [" = e", False, False, 0], ["-x2", False, False, 1],
                                                     [" z", False, False, 0]], str(segs))
td.edit.clear()
QTest.keyClicks(td.edit, "a^^b und c__d")
check("Schnelleingabe ^^ / __ = Zeichen selbst", td.text() == "a^b und c_d" and
      all(s0[3] == 0 for s0 in td.segs()), str(td.segs()))
td.edit.clear()
md = QMimeData()
md.setText("E = mc^2, x_{i,j}^{n} und datei_name")
td.edit.insertFromMimeData(md)
check("Einfügen wandelt ^… und _{…} um", td.segs() == [["E = mc", False, False, 0], ["2", False, False, 1],
                                                     [", x", False, False, 0], ["i,j", False, False, -1],
                                                     ["n", False, False, 1], [" und datei_name", False, False, 0]],
      str(td.segs()))
td.quick.setChecked(False)
td.edit.clear()
QTest.keyClicks(td.edit, "datei_name x^2")
check("Schnelleingabe abschaltbar", td.text() == "datei_name x^2" and all(s0[3] == 0 for s0 in td.segs()))
td.quick.setChecked(True)
td.close()
items, fw, fh = fm.layout("x^12", {"family": "sans"}, 12)
check("Formel: x^12 = ganze Zahl hoch", [it[3] for it in items if it[0] == "t"] == ["x", "12"],
      str([it[3] for it in items if it[0] == "t"]))

w.modified = False
w.svc.shutdown()
sys.exit(ts.finish())
