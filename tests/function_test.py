# -*- coding: utf-8 -*-
"""Funktions-/Regressionstest (offscreen, ohne Netzwerk) – ab 2.0 über den isolierten PDF-Dienst.
Aufruf: python tests/function_test.py"""
import os, sys, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402  (lädt die Oberfläche OHNE PDF-Engine)
import dialogs as dg  # noqa: E402
fz = ts.engine()          # Prüfstand: PyMuPDF nur zum Erzeugen/Prüfen der Testdateien
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QInputDialog, QFileDialog  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage, QColor, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402


def D():
    """Dokumentstand im PDF-Dienst (Prüfstand)."""
    return ts.snap(w)


RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(46), info)

# --- Testdokument -----------------------------------------------------------
d = fz.open()
p = d.new_page()
p.insert_text((72, 80), "Offerte Nr. 2026-117", fontsize=20, fontname="hebo")
for i in range(25):
    p.insert_text((72, 140 + i * 13), "Zeile %02d: Lorem ipsum dolor sit amet, consectetur." % i, fontsize=10, fontname="tiro")
q = d.new_page(); q.insert_text((72, 100), "Seite zwei", fontsize=14); q.set_rotation(90)
d.new_page().insert_text((72, 100), "Seite drei", fontsize=14)
d.save("full_in.pdf")

app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
import dialogs as _dlg_mod  # noqa: E402
_dlg_mod.SanitizeDialog.exec = lambda self: 1          # Bereinigen-Dialog: mit Vorgaben annehmen
w = pe.MainWindow(); w.resize(1400, 900); w.apply_theme("light"); w.show()
assert w.open_file("full_in.pdf"); QTest.qWait(300)
v = w.view

def vp(pno, x, y):
    return v.mapFromScene(v.pt_to_scene(pno, fz.Point(x, y)))
def drag(pno, a, b, steps=6):
    A, B = vp(pno, *a), vp(pno, *b)
    QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, A)
    for i in range(1, steps + 1):
        QTest.mouseMove(v.viewport(), A + (B - A) * i / steps)
    QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, B)
def click(pno, x, y):
    QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, vp(pno, x, y))
def show(pno):
    v.goto_page(pno); QTest.qWait(80)
def annots(pno):
    pg = D()[pno]; return [a.type[1] for a in pg.annots()]
def text(pno):
    return D()[pno].get_text()

# Dialog-Automatik
TEXT_ANSWERS = []
def fake_text_exec(self):
    ans = TEXT_ANSWERS.pop(0)
    if ans is None: return QDialog.Rejected
    if callable(ans):
        ans = ans(self.edit.toPlainText())
    if isinstance(ans, dict):
        t = ans.pop("text");
        for k, val in ans.items():
            if k == "size": self.size.setValue(val)
            if k == "align": self.align.setCurrentIndex(val)
            if k == "autofit": self.autofit.setChecked(val)
            if k == "fill": self.fill.set_color(val)
        ans = t
    if hasattr(self.edit, "setPlainText"): self.edit.setPlainText(ans)
    else: self.edit.setText(ans)
    self._update()
    if self.warn.text(): print("     Warnung im Dialog:", self.warn.text())
    return QDialog.Accepted
pe.TextDialog.exec = fake_text_exec


def type_inline(txt):
    """Ab 2.0.2: «T+ Text» schreibt direkt auf der Seite (kein Dialog) – Text eintippen und übernehmen."""
    ed = w.inline_edit
    if ed is None:
        return False
    ed.setPlainText(txt)
    w.finish_inline_text()
    return True

# 1) Text bearbeiten
show(0); w.set_tool(pe.T_EDIT)
# v1.4.0: Der ganze Absatz (alle 25 Zeilen) wird als ein Block erkannt; geändert wird nur Zeile 05
TEXT_ANSWERS.append(lambda old: old.replace("Zeile 05: Lorem ipsum dolor sit amet, consectetur.",
                                            "Zeile 05: GEÄNDERT € 中文"))
blk = w.block_at(0, pe.geom.Point(120, 140 + 5 * 13 - 3))
check("Block statt Einzelteile erkannt", blk is not None and blk["n_lines"] == 25,
      "%d Zeilen" % (blk["n_lines"] if blk else 0))
click(0, 120, 140 + 5 * 13 - 3)
t = text(0)
check("Text bearbeiten + Unicode", "GEÄNDERT € 中文" in t and "Zeile 04" in t and "Zeile 06" in t
      and "Zeile 05: Lorem" not in t)
check("Bearbeiteter Block ist verschiebbares Textfeld", len(w.boxes(0)) == 1)

# 2) Text hinzufügen mit vielen Schriften
w.set_tool(pe.T_ADD)
uni = "Grüsse € ✓ → Привет Ελληνικά 中文 日本語 한국어"
click(0, 330, 60)
check("«T+ Text» öffnet die Direkteingabe statt eines Dialogs", type_inline(uni + "\nZweite Zeile")
      and not TEXT_ANSWERS)
t = text(0)
check("Text hinzufügen (alle Zeichen)", all(s in t for s in ["Grüsse", "€", "Привет", "Ελληνικά", "中文", "日本語", "한국어", "Zweite Zeile"]))

# 3) Textfeld mit Umbruch + Autofit
w.set_tool(pe.T_TEXTBOX)
long = "Dies ist ein langer Text in einem Textfeld, der automatisch umgebrochen wird. " * 4 + "中文没有空格的长句子也要正确换行"
TEXT_ANSWERS.append({"text": long, "size": 14, "autofit": True, "fill": "#fff8d6", "align": 0})
drag(0, (330, 120), (540, 240))
pg = D()[0]
inside = pg.get_text("text", clip=fz.Rect(325, 115, 545, 245))
words_out = [x for x in pg.get_text("words") if x[4] in ("Textfeld,", "umgebrochen") and not fz.Rect(325, 115, 545, 245).contains(fz.Rect(x[:4]))]
check("Textfeld: Umbruch im Rahmen", "Textfeld" in inside and "换行" in inside and not words_out, w.statusBar().currentMessage()[:60])

# 4) Markieren / Unterstreichen
w.set_tool(pe.T_HIGHLIGHT); drag(0, (75, 140 + 13 - 5), (300, 140 + 2 * 13 - 5))
w.set_tool(pe.T_UNDERLINE); drag(0, (75, 140 + 10 * 13 - 5), (200, 140 + 10 * 13 - 5))
check("Markieren + Unterstreichen", annots(0).count("Highlight") == 1 and "Underline" in annots(0))

# 5) Notiz
NoteAns = ["Bitte prüfen: Preis 中文 €"]
def fake_note_exec(self):
    self.edit.setPlainText(NoteAns.pop(0)); return QDialog.Accepted
pe.NoteDialog.exec = fake_note_exec
w.set_tool(pe.T_NOTE); click(0, 500, 300)
pg = D()[0]
notes = [a.info["content"] for a in pg.annots() if a.type[0] == fz.PDF_ANNOT_TEXT]
check("Notiz hinzufügen", notes == ["Bitte prüfen: Preis 中文 €"])

# 6) Freihand, Formen
w.set_tool(pe.T_INK); drag(0, (80, 520), (200, 560), steps=12)
for tool, a, b in [(pe.T_RECT, (80, 580), (180, 640)), (pe.T_ELLIPSE, (200, 580), (300, 640)),
                   (pe.T_LINE, (320, 580), (420, 640)), (pe.T_ARROW, (440, 580), (540, 620))]:
    w.set_tool(tool); drag(0, a, b)
at = annots(0)
check("Freihand + Rechteck/Ellipse/Linie/Pfeil", all(k in at for k in ["Ink", "Square", "Circle"]) and at.count("Line") == 2, str(at))

# 7) Bild / Unterschrift / Stempel (auch auf gedrehter Seite)
img = QImage(300, 120, QImage.Format_ARGB32); img.fill(QColor("#2e7d32"))
pp = QPainter(img); pp.setPen(QColor("white")); pp.drawText(img.rect(), Qt.AlignCenter, "BILD OBEN"); pp.end()
png = dg.png_bytes(img)
w.pending_image = (png, 300 / 120); w.set_tool(pe.T_IMAGE); drag(0, (330, 660), (480, 720))
c = dg.SignatureCanvas(); c.resize(560, 200)
from PySide6.QtCore import QPointF
c.strokes = [[QPointF(30 + i * 4, 100 + (i % 7) * 6) for i in range(80)]]
w.pending_signature = (c.to_png(), 3.0); w.set_tool(pe.T_SIGN); click(0, 80, 700)
w.prepare_stamp("GENEHMIGT", "#2e7d32"); click(0, 400, 760)
show(1)
w.pending_image = (png, 300 / 120); w.set_tool(pe.T_IMAGE)
vr = fz.Rect(60, 150, 260, 230) * D()[1].derotation_matrix
drag(1, vr.tl, vr.br)
w.prepare_stamp("ENTWURF", "#1a4fd6")
cp = fz.Point(400, 300) * D()[1].derotation_matrix; click(1, cp.x, cp.y)
# ab 1.7.0: Bild und Unterschrift sind Objekte im Seiteninhalt (vor/hinter Text anordenbar), Stempel = Anmerkung
nimg = [sum(1 for o in w.objects(p) if o.is_image and o.kind == "box") for p in (0, 1)]
check("Bild + Unterschrift + Stempel", annots(0).count("Stamp") == 1 and annots(1).count("Stamp") == 1
      and nimg == [2, 1], "%s %s" % (annots(0), nimg))

# 8) Text in gedrehter Seite hinzufügen (muss aufrecht stehen)
w.set_tool(pe.T_ADD)
cp = fz.Point(60, 80) * D()[1].derotation_matrix; click(1, cp.x, cp.y)
type_inline("Aufrecht auf gedrehter Seite 中文")
pg = D()[1]
dirs = [l["dir"] for b in pg.get_text("dict")["blocks"] if b["type"] == 0 for l in b["lines"] if "Aufrecht" in "".join(s["text"] for s in l["spans"])]
check("Text auf gedrehter Seite aufrecht", bool(dirs) and dirs[0] == (0.0, -1.0) or (bool(dirs) and abs(dirs[0][1]) > 0.9), str(dirs))

# 9) Schwärzen
show(0); w.set_tool(pe.T_REDACT)
r20 = D()[0].search_for("Zeile 20")[0]
drag(0, (r20.x0 - 1, r20.y0 + 1), (r20.x1 + 1, r20.y1 - 1))
check("Schwärzen: Aufziehen markiert nur (Vorschau)", "Zeile 20" in text(0) and w.mark_count() == 1)
# ab 2.1.0: über die Menüaktion (Strg+Umschalt+Q) – die Sicherheitsabfrage MUSS kommen (vorher übergab
# QAction.triggered «False» als confirm und übersprang sie). Erst «Nein»: nichts geschwärzt; dann «Ja».
_asked = []
QMessageBox.question = staticmethod(lambda *a, **k: (_asked.append(a[1] if len(a) > 1 else ""), QMessageBox.No)[1])
w.a_apply_marks.trigger()
check("Schwärzen über Menü fragt vorher nach (Nein = nichts geschwärzt)",
      _asked == ["Endgültig schwärzen"] and "Zeile 20" in text(0) and w.mark_count() == 1, str(_asked))
QMessageBox.question = staticmethod(lambda *a, **k: (_asked.append(a[1] if len(a) > 1 else ""), QMessageBox.Yes)[1])
w.a_apply_marks.trigger()          # ab 1.9.0: erst nach Bestätigung (hier: Ja) wird geschwärzt
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
check("Schwärzen entfernt Text", "Zeile 20" not in text(0) and "Zeile 19" in text(0) and "Zeile 21" in text(0))

# 10) Formularfelder + Ausfüllen
FF = [dict(kind=0, name="Name", value="", size=0, choices=[]), dict(kind=2, name="OK", value="", size=0, choices=[])]
def fake_ff_exec(self): return QDialog.Accepted
pe.FormFieldDialog.exec = fake_ff_exec
pe.FormFieldDialog.values = lambda self: FF.pop(0)
w.set_tool(pe.T_FORM); drag(0, (330, 280), (520, 300))
w.set_tool(pe.T_FORM); drag(0, (330, 310), (346, 326))
QInputDialog.getText = staticmethod(lambda *a, **k: ("Müller 中文", True))
w.set_tool(pe.T_VIEW); click(0, 400, 290); click(0, 338, 318)
pg = D()[0]
vals = {x.field_name: x.field_value for x in pg.widgets()}
check("Formularfelder erstellen + ausfüllen", vals.get("Name") == "Müller 中文" and vals.get("OK") not in (False, "Off", None), str(vals))

# 11) Text auswählen + kopieren
r2, r3 = D()[0].search_for("Zeile 02")[0], D()[0].search_for("Zeile 03")[0]
w.set_tool(pe.T_SELECT); drag(0, (r2.x0 + 1, (r2.y0 + r2.y1) / 2), (r3.x1 + 40, (r3.y0 + r3.y1) / 2))
w.copy_selection()
clip = QApplication.clipboard().text()
check("Text auswählen + kopieren", clip.startswith("Zeile 02:") and "Zeile 03:" in clip, repr(clip[:50]))

# 12) Radierer (Anmerkung + Formularfeld)
n_before = len(annots(0)); w.set_tool(pe.T_ERASE)
click(0, 130, 610)          # Rechteck-Rand? -> innerhalb Rechteck-Annot
click(0, 400, 290)          # Formularfeld
pg = D()[0]
check("Radierer", len(annots(0)) == n_before - 1 and "Name" not in [x.field_name for x in pg.widgets()])

# 13) Lesezeichen
QInputDialog.getText = staticmethod(lambda *a, **k: ("Kapitel Test", True))
show(2); w.add_bookmark()
toc = D().get_toc()
check("Lesezeichen hinzufügen", toc and toc[-1][1] == "Kapitel Test" and toc[-1][2] == 3, str(toc))
w.bookmarks.setCurrentItem(w.bookmarks.topLevelItem(0))
QInputDialog.getText = staticmethod(lambda *a, **k: ("Umbenannt", True)); w.rename_bookmark()
check("Lesezeichen umbenennen", D().get_toc()[0][1] == "Umbenannt")

# 14) Kommentarliste
w.sidebar.setCurrentIndex(2); QTest.qWait(50)
items = [w.comments.item(i).text() for i in range(w.comments.count())]
check("Kommentarliste", any("Notiz" in s and "Bitte prüfen" in s for s in items) and any("Markierung" in s for s in items), "%d Einträge" % len(items))
w.sidebar.setCurrentIndex(0)

# 15) Wasserzeichen + Seitenzahlen
pe.WatermarkDialog.exec = lambda self: (self.text.setText("VERTRAULICH"), QDialog.Accepted)[1]
w.add_watermark()
pe.PageNumberDialog.exec = lambda self: QDialog.Accepted
w.add_page_numbers()
check("Wasserzeichen + Seitenzahlen", all("VERTRAULICH" in text(i) for i in range(3)) and "Seite 2 von 3" in text(1) and "Seite 3 von 3" in text(2))

# 16) Suche: alle Treffer schwärzen
w.search_edit.setText("Lorem"); w.redact_all_hits()
check("Suchtreffer schwärzen", "Lorem" not in "".join(text(i) for i in range(3)))

# 17) Undo/Redo über alles
u = len(w.undo_stack); w.undo(); undone = "Lorem" in text(0); w.redo()
check("Rückgängig / Wiederholen", undone and "Lorem" not in text(0) and len(w.undo_stack) == u)

# 18) Speichern (Schriften werden reduziert)
w.path = os.path.abspath("full_out.pdf"); assert w.save()
r = fz.open("full_out.pdf"); size = os.path.getsize("full_out.pdf") // 1024
# ab 2.1.0: «Speichern unter…» über die Menüaktion (Strg+Umschalt+S); vorher TypeError (suffix=False)
_sa = []
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (_sa.append(a[2] if len(a) > 2 else ""),
                                                            (os.path.abspath("full_saveas.pdf"), ""))[1])
w.a_saveas.trigger()
check("Speichern unter (Menü/Tastenkürzel)", os.path.exists("full_saveas.pdf") and w.path.endswith("full_saveas.pdf")
      and _sa and str(_sa[0]).endswith("_geschwaerzt.pdf"), str(_sa))
w.path = os.path.abspath("full_out.pdf"); assert w.save()
r = fz.open("full_out.pdf")
check("Speichern + wieder öffnen", r.page_count == 3 and "中文" in r[0].get_text() and size < 400, "%d KB" % size)
# ab 2.1.0 (PDFED-002): das um 45° gedrehte Wasserzeichen wird gedreht und in richtiger Grösse gezeichnet. Ohne
# Korrektur malte die Engine riesige ungedrehte Glyphen (rötliche Fläche ~25 % der Seite statt ~2 %).
def _tinted(page):
    pm = page.get_pixmap(dpi=40, alpha=False)
    s = pm.samples
    return sum(1 for i in range(0, len(s), 3) if s[i] - s[i + 1] > 30) / float(pm.width * pm.height)
wm_area = _tinted(r[2])
check("Wasserzeichen gedreht gezeichnet (PDFED-002)", 0.002 < wm_area < 0.08, "%.1f %% der Seite" % (wm_area * 100))

# 19) Passwortschutz
pe.PasswordDialog.exec = lambda self: (self.pw1.setText("geheim"), self.pw2.setText("geheim"), QDialog.Accepted)[2]
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (os.path.abspath("full_pw.pdf"), ""))
w.protect_dialog()
e = fz.open("full_pw.pdf")
check("Passwortschutz (AES-256)", e.needs_pass and not e.authenticate("falsch") and e.authenticate("geheim"))
QInputDialog.getText = staticmethod(lambda *a, **k: ("geheim", True))
w2 = pe.MainWindow(); assert w2.open_file("full_pw.pdf")
w2.path = os.path.abspath("full_pw2.pdf"); w2.save()
check("Geschützte PDF öffnen + Schutz bleibt", fz.open("full_pw2.pdf").needs_pass)
w2.modified = False; w2.close(); w2.svc.shutdown()

# 20) Verkleinert speichern
QInputDialog.getItem = staticmethod(lambda *a, **k: (a[3][1], True))
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (os.path.abspath("full_small.pdf"), ""))
w.save_compressed()
check("Verkleinert speichern", os.path.isfile("full_small.pdf") and fz.open("full_small.pdf").page_count == 3)

# 21) Bilder exportieren
QInputDialog.getItem = staticmethod(lambda *a, **k: (a[3][0], True))
QInputDialog.getInt = staticmethod(lambda *a, **k: (72, True))
os.makedirs("export", exist_ok=True)
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: os.path.abspath("export"))
w.export_images()
check("Seiten als Bilder exportieren", len([f for f in os.listdir("export") if f.endswith(".png")]) >= 3)

# 22) Drucken (in PDF-Datei)
from PySide6.QtPrintSupport import QPrinter
pr = QPrinter(QPrinter.HighResolution); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(os.path.abspath("full_print.pdf"))
w.render_to_printer(pr, [0, 1, 2])
check("Drucken", os.path.isfile("full_print.pdf") and fz.open("full_print.pdf").page_count == 3)

# 23) Bilder als Seiten + neues Dokument
img.save("pic.png")
QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([os.path.abspath("pic.png")], ""))
n = w.doc.page_count; w.thumbs.setCurrentRow(0); w.insert_images_as_pages()
check("Bilder als Seiten einfügen", w.doc.page_count == n + 1 and len(D()[1].get_images()) == 1)

# 23b) ab 2.1.0: Entf löscht kein unsichtbares Objekt; in der Seitenübersicht löscht Entf Seiten (mit Rückfrage)
w.activateWindow(); QTest.qWait(50)
objs0 = w.objects(0)
n = w.doc.page_count
w.view.select_obj(0, objs0[0]); show(n - 1); QTest.qWait(100)
w.view.setFocus(); QTest.qWait(50)
w.a_delete.trigger(); QTest.qWait(50)
check("Entf: ausgewähltes, aber nicht sichtbares Objekt bleibt", len(w.objects(0)) == len(objs0) and w.doc.page_count == n)
_q = []
QMessageBox.question = staticmethod(lambda *a, **k: (_q.append(a[2] if len(a) > 2 else ""), QMessageBox.Yes)[1])
w.thumbs.setCurrentRow(n - 1); w.thumbs.setFocus(); QTest.qWait(50)
w.a_delete.trigger(); QTest.qWait(50)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
check("Entf in der Seitenübersicht löscht die Seite (mit Rückfrage), kein Objekt",
      w.doc.page_count == n - 1 and len(w.objects(0)) == len(objs0) and _q and "löschen" in str(_q[0]),
      "%d->%d Seiten, Rückfrage %s" % (n, w.doc.page_count, _q))
w.undo(); QTest.qWait(50)
check("Seite löschen rückgängig", w.doc.page_count == n)
w.view.select_obj(None)

# 24) Screenshots hell / dunkel
show(0); w.set_tool(pe.T_HIGHLIGHT); QTest.qWait(300)
w.grab().save("shot_light.png")
w.apply_theme("dark"); QTest.qWait(300)
w.grab().save("shot_dark.png")
w.night_pages = False

for i, pg in enumerate(fz.open("full_out.pdf")):
    pg.get_pixmap(dpi=70).save("full_out_p%d.png" % i)

import sandbox  # noqa: E402
check("Alle Bearbeitungen liefen im isolierten PDF-Dienst", w.svc.running and w.svc.engine is not None
      and w.svc.sandbox_report["level"] == sandbox.expected_level(), w.svc.sandbox_report["level"])
print("\n%d/%d Tests bestanden" % (sum(r for _, r in RESULTS), len(RESULTS)))
w.modified = False
w.svc.shutdown()

shutil.rmtree(_WORK, ignore_errors=True)
sys.exit(0 if all(r for _, r in RESULTS) else 1)
