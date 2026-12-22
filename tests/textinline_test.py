# -*- coding: utf-8 -*-
"""
2.0.2 – Bedienung:
  I  «T+ Text» schreibt direkt auf der Seite (kein Dialog), Übernahme mit Esc / Klick daneben / Speichern
  K  Textfelder und Formeln mit Strg+C / Strg+V kopieren und einfügen
Nur selbst erzeugte Test-PDFs. Aufruf: python tests/textinline_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-inline-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtCore import Qt, QMimeData  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
import pdf_editor as pe  # noqa: E402
import dialogs  # noqa: E402
import fonts  # noqa: E402
fz = ts.engine()

app = QApplication.instance() or QApplication(sys.argv)
MSG = ts.quiet_messageboxes()
_dialogs = []
dialogs.TextDialog.exec = lambda self_: _dialogs.append(self_) or 0       # Dialog darf NICHT erscheinen
pe.TextDialog.exec = dialogs.TextDialog.exec

src = fz.open()
for _ in range(2):
    src.new_page()
p_pdf = os.path.join(_WORK, "leer.pdf")
src.save(p_pdf)

w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1100, 900)
w.show()
check("Test-PDF geöffnet", w.open_file(p_pdf))
v = w.view
for _ in range(10):                     # Fenster fertig aufbauen lassen (Zoom «Breite» erst nach dem Anzeigen)
    QTest.qWait(20)
    app.processEvents()


def texts(pno=0):
    return [fonts.segs_text(o.box.data.get("segs", [])) for o in w.objects(pno)
            if o.kind == "box" and o.box.data["kind"] == "text"]


def settle():
    for _ in range(5):
        QTest.qWait(20)
        app.processEvents()


# ==========================================================================================================
print("\n== I: «T+ Text» direkt auf der Seite ==")
w.set_tool(pe.T_ADD)
settle()
click = v.mapFromScene(v.pt_to_scene(0, fz.Point(100, 150)))
QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, click)
settle()
ed = w.inline_edit
check("Klick mit «T+ Text»: Eingabefeld direkt auf der Seite, KEIN Dialog",
      ed is not None and ed.isVisible() and not _dialogs, (ed, len(_dialogs)))
# ab 2.1.0: Rahmen mit Innenabstand MARGIN – der Text selbst beginnt weiterhin genau an der Klickstelle
check("Eingabefeld sitzt an der Klickstelle (Text beginnt dort)", ed is not None
      and abs(ed.pos().x() + ed.MARGIN - click.x()) <= 1
      and abs(ed.pos().y() + ed.MARGIN - click.y()) <= 1, (ed.pos() if ed else None, click))
QTest.keyClicks(ed, "Hallo PDF")
QTest.keyClick(ed, Qt.Key_Return)
QTest.keyClicks(ed, "Zeile 2")
px_before = ed.font().pixelSize()
v.set_zoom(v.zoom * 2)
settle()
check("Zoom während der Eingabe: Feld folgt (Schrift wächst mit), Text bleibt",
      w.inline_edit is ed and ed.font().pixelSize() >= px_before * 2 - 1 and "Zeile 2" in ed.toPlainText(),
      (px_before, ed.font().pixelSize()))
v.set_zoom(v.zoom / 2)
settle()
QTest.keyClick(ed, Qt.Key_Escape)
settle()
check("Esc übernimmt: Textfeld mit beiden Zeilen angelegt, Eingabefeld weg",
      w.inline_edit is None and texts() == ["Hallo PDF\nZeile 2"], texts())
box = next(o for o in w.objects(0) if o.kind == "box")
check("Lage: oben links an der Klickstelle (±2 pt)", abs(box.rect.x0 - 100) <= 2 and abs(box.rect.y0 - 150) <= 2,
      box.rect)
w.undo()
check("Rückgängig: ein Schritt entfernt das Feld", texts() == [], texts())
w.redo()
check("Wiederholen: Feld wieder da", texts() == ["Hallo PDF\nZeile 2"], texts())

# Klick daneben übernimmt; der Klick legt kein zweites Feld an
w.start_inline_text(0, fz.Point(100, 300))
QTest.keyClicks(w.inline_edit, "Zweiter Text")
QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, v.mapFromScene(v.pt_to_scene(0, fz.Point(400, 600))))
settle()
check("Klick daneben übernimmt den Text, der Klick öffnet kein neues Feld",
      w.inline_edit is None and sorted(texts()) == ["Hallo PDF\nZeile 2", "Zweiter Text"], texts())

# leer -> nichts
n_before = len(texts())
w.start_inline_text(0, fz.Point(300, 400))
QTest.keyClick(w.inline_edit, Qt.Key_Escape)
settle()
check("Leer gelassen: kein Feld", w.inline_edit is None and len(texts()) == n_before, texts())

# fett per Strg+B
w.start_inline_text(0, fz.Point(100, 450))
ed = w.inline_edit
QTest.keyClick(ed, Qt.Key_B, Qt.ControlModifier)
QTest.keyClicks(ed, "Fett")
QTest.keyClick(ed, Qt.Key_Escape)
settle()
fb = [o.box.data for o in w.objects(0) if o.kind == "box" and fonts.segs_text(o.box.data["segs"]) == "Fett"]
check("Strg+B in der Direkteingabe: fett", fb and fb[0]["segs"][0][1] is True, fb[0]["segs"] if fb else None)
check("Strg+B löst dabei NICHT «Lesezeichen hinzufügen» aus (Kurzbefehl gehört dem Eingabefeld)",
      not any(type(d).__name__ == "QInputDialog" for d in app.topLevelWidgets() if d.isVisible()))
check("Neues Feld ist sofort ausgewählt (Strg+C kopiert es ohne weiteren Klick)",
      v.obj_sel is not None and v.selected_obj() is not None
      and fonts.segs_text(v.selected_obj()[1].box.data["segs"]) == "Fett")

# Tasten-Kurzbefehle der Werkzeuge (V, A, T, N …) und Entf dürfen das Tippen nicht stören
w.start_inline_text(0, fz.Point(100, 480))
ed = w.inline_edit
QTest.keyClicks(ed, "VATNX")
QTest.keyClick(ed, Qt.Key_Backspace)
QTest.keyClick(ed, Qt.Key_Delete)
check("Buchstaben-Kurzbefehle der Werkzeuge stören das Tippen nicht", w.inline_edit is ed
      and ed.toPlainText() == "VATN" and w.view.tool == pe.T_ADD, (ed.toPlainText(), w.view.tool))
QTest.keyClick(ed, Qt.Key_Escape)
settle()

# Strg+C / Strg+V auf das soeben angelegte Feld – über die echten Tastenkürzel des Fensters
n_vatn = sum(1 for t in texts() if t == "VATN")
QTest.keyClick(w, Qt.Key_C, Qt.ControlModifier)
QTest.keyClick(w, Qt.Key_V, Qt.ControlModifier)
settle()
check("Direkt nach dem Anlegen: Strg+C, Strg+V (Tastatur) erzeugen eine Kopie",
      sum(1 for t in texts() if t == "VATN") == n_vatn + 1, texts())

# Speichern während der Eingabe übernimmt zuerst
w.start_inline_text(0, fz.Point(100, 520))
QTest.keyClicks(w.inline_edit, "Vor dem Speichern")
out = os.path.join(_WORK, "gespeichert.pdf")
w.path = out
check("Speichern während der Eingabe: Text wird zuerst übernommen und gespeichert",
      w.save() and "Vor dem Speichern" in fz.open(out)[0].get_text(), texts())
check("Doppelklick-Bearbeitung mit Dialog bleibt (Schrift/Grösse/Farbe)", hasattr(w, "edit_box"))

# geschützte Ansicht: keine Direkteingabe
w.protected = ["Test"]
w.start_inline_text(0, fz.Point(100, 700))
check("Geschützte Ansicht: keine Direkteingabe", w.inline_edit is None)
w.protected = None

# ==========================================================================================================
print("\n== K: Textfelder kopieren / einfügen ==")
w.set_tool(pe.T_VIEW)
box = next(o for o in w.objects(0) if o.kind == "box" and texts(0) and
           fonts.segs_text(o.box.data["segs"]) == "Zweiter Text")
v.select_obj(0, box)
w.copy_selection()
check("Strg+C auf ausgewähltem Textfeld: Feld kopiert, Text auch in der System-Zwischenablage",
      pe.BOX_CLIPBOARD["data"] is not None and QGuiApplication.clipboard().text() == "Zweiter Text")
v.goto_page(0)
settle()
w.paste_clipboard()
copies = [o for o in w.objects(0) if o.kind == "box" and fonts.segs_text(o.box.data["segs"]) == "Zweiter Text"]
check("Strg+V: Kopie eingefügt (gleiche Seite, 12 pt versetzt), Kopie ausgewählt",
      len(copies) == 2 and any(abs(c.rect.x0 - box.rect.x0 - 12) < 1.5 and abs(c.rect.y0 - box.rect.y0 - 12) < 1.5
                               for c in copies) and v.obj_sel is not None and v.obj_sel[0] == 0,
      [c.rect for c in copies])
w.paste_clipboard()
copies = [o for o in w.objects(0) if o.kind == "box" and fonts.segs_text(o.box.data["segs"]) == "Zweiter Text"]
check("Nochmals Strg+V: dritte Kopie weiter versetzt (24 pt)",
      len(copies) == 3 and any(abs(c.rect.x0 - box.rect.x0 - 24) < 1.5 for c in copies), [c.rect for c in copies])
same = [o.box.data for o in copies]
check("Kopien haben dieselben Felddaten (Schrift, Grösse, Farbe)",
      all(d["size"] == same[0]["size"] and d["color"] == same[0]["color"] and d["font"] == same[0]["font"]
          for d in same))
v.goto_page(1)
settle()
w.paste_clipboard()
check("Auf anderer Seite: an gleicher Stelle eingefügt",
      any(abs(o.rect.x0 - box.rect.x0) < 1.5 and abs(o.rect.y0 - box.rect.y0) < 1.5 for o in w.objects(1)
          if o.kind == "box"), [o.rect for o in w.objects(1)])
n1 = len(w.objects(1))
QGuiApplication.clipboard().setText("anderer Text aus einem anderen Programm")
w.paste_clipboard()
check("Zwischenablage danach geändert: kein Textfeld mehr eingefügt (Bilder gehen wieder vor)",
      len(w.objects(1)) == n1)
md = QMimeData()
md.setData("image/png", pe.png_bytes(QImage(40, 20, QImage.Format_RGB32)))
QGuiApplication.clipboard().setMimeData(md)
w.paste_clipboard()
check("Bild in der Zwischenablage: Strg+V fügt das Bild ein", len(w.objects(1)) == n1 + 1)
# Formel kopieren
fid = w._create_box(0, fz.Point(300, 700), {"v": 1, "kind": "formula", "tex": "x^2", "font": {"family": "sans"},
                                          "size": 14, "color": [0, 0, 0], "w": 100, "h": 1})
v.goto_page(0)
settle()
fo = next(o for o in w.objects(0) if o.kind == "box" and o.box.data["kind"] == "formula")
v.select_obj(0, fo)
w.copy_selection()
w.paste_clipboard()
check("Formel kopieren/einfügen", sum(1 for o in w.objects(0) if o.kind == "box" and o.box.data["kind"] == "formula")
      == 2)
# geschützte Ansicht sperrt auch das Einfügen
w.protected = ["Test"]
n0 = len(w.objects(0))
w.paste_clipboard()
check("Geschützte Ansicht: Einfügen gesperrt", len(w.objects(0)) == n0)
w.protected = None
# Textauswahl weiterhin kopierbar
v.select_obj(None)
w.selected_text = "Seitentext"
w.copy_selection()
check("Ohne ausgewähltes Feld: Strg+C kopiert wie bisher den ausgewählten Text",
      QGuiApplication.clipboard().text() == "Seitentext")

for win in list(pe.OPEN_WINDOWS):
    win.modified = False
    try:
        win.svc.shutdown()
    except Exception:
        pass
sys.exit(ts.finish(_WORK))
