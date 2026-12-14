# -*- coding: utf-8 -*-
"""
Regressionsschutz: Nach ALLEN Sicherheitsänderungen von 2.0.2 (geschützte Ansicht, Direkteingabe, sicheres
Speichern …) müssen sich normale, selbst erstellte PDFs weiterhin VOLLSTÄNDIG bearbeiten lassen.

Prüft den kompletten Ablauf an einer lokalen PDF (keine Internet-Markierung, kein Temp-Ordner, keine aktiven
Inhalte): öffnen → alle Werkzeuge aktiv → Text direkt eingeben → Textfeld → Bild → Seite drehen/löschen →
speichern → erneut öffnen → weiter bearbeiten → Rückgängig/Wiederholen. Die geschützte Ansicht darf hier NICHT
anspringen. Nur selbst erzeugte Test-PDFs. Aufruf: python tests/editing_regression_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-editcheck-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtWidgets import QApplication  # noqa: E402
import pdf_editor as pe  # noqa: E402
import dialogs  # noqa: E402
import fonts  # noqa: E402
fz = ts.engine()

app = QApplication.instance() or QApplication(sys.argv)
ts.quiet_messageboxes()
# «▭ Textfeld» öffnet einen Dialog – im Test automatisch mit Inhalt bestätigen (blockiert sonst offscreen).
dialogs.TextDialog.exec = lambda s: (s.edit.setPlainText("Textfeld-Inhalt"), s._update(), 1)[-1]
pe.TextDialog.exec = dialogs.TextDialog.exec


def boxes(pno=0):
    return [o for o in w.objects(pno) if o.kind == "box" and o.box.data["kind"] == "text"]


def box_texts(pno=0):
    return [fonts.segs_text(b.box.data["segs"]) for b in boxes(pno)]


# Normale, selbst erstellte PDF in einem «Dokumente»-Ordner (nicht Temp, keine Herkunftsmarkierung)
docs = os.path.join(_WORK, "Dokumente")
os.makedirs(docs)
d = fz.open()
for _ in range(3):
    d.new_page().insert_text((72, 72), "Originaltext der Seite")
src = os.path.join(docs, "mein_dokument.pdf")
d.save(src)

w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1100, 900)
w.show()

check("Eigene PDF geöffnet", w.open_file(src))
check("Normale lokale PDF ist NICHT in geschützter Ansicht (voll bearbeitbar)", not w.protected)

EDIT_TOOLS = [pe.T_EDIT, pe.T_ADD, pe.T_TEXTBOX, pe.T_FORMULA, pe.T_HIGHLIGHT, pe.T_UNDERLINE, pe.T_STRIKE,
              pe.T_NOTE, pe.T_INK, pe.T_RECT, pe.T_ELLIPSE, pe.T_LINE, pe.T_ARROW, pe.T_IMAGE, pe.T_SIGN,
              pe.T_STAMP, pe.T_REDACT_TEXT, pe.T_REDACT, pe.T_FORM, pe.T_ERASE]
off = [t for t in EDIT_TOOLS if not w.tool_actions[t].isEnabled()]
check("Alle Bearbeiten-Werkzeuge aktiv", not off, off)
check("Speichern und «Speichern unter» aktiv", w.a_save.isEnabled() and w.a_saveas.isEnabled())

w.set_tool(pe.T_ADD)
w.start_inline_text(0, fz.Point(100, 200))
w.inline_edit.setPlainText("Neu eingefügter Text äöü €")
w.finish_inline_text()
check("Text direkt hinzufügen (T+ Text)", any("Neu eingefügter Text" in t for t in box_texts()))

w.set_tool(pe.T_TEXTBOX)
w.add_textbox(0, fz.Rect(300, 300, 500, 360), fz.Point(300, 300))
check("Textfeld mit Rahmen anlegen", any("Textfeld-Inhalt" in t for t in box_texts()))

check("Bestehender Seitentext ist bearbeitbar (Block erkannt)", w.block_at(0, fz.Point(74, 74)) is not None)

png = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 30, 20), False)
png.set_rect(png.irect, (120, 120, 220))
w.place_image(0, fz.Rect(100, 400, 200, 470), png.tobytes("png"), pe.T_IMAGE)
check("Bild einfügen", any(o.is_image for o in w.objects(0)))

n0 = w.doc.page_count
w.mutate("rotate_pages", pages=[2], angle=90)
w.mutate("select_pages", order=[0, 1], select=[0])
check("Seite drehen und löschen", w.doc.page_count == n0 - 1)

out = os.path.join(docs, "bearbeitet.pdf")
w.path = out
check("Speichern", w.save())
w.modified = False
check("Erneut öffnen", w.open_file(out))
check("Nach dem Speichern weiterhin NICHT geschützt (bearbeitbar)", not w.protected)
check("Gespeicherte Datei enthält den eingefügten Text", "Neu eingefügter Text" in fz.open(out)[0].get_text())

w.set_tool(pe.T_ADD)
w.start_inline_text(0, fz.Point(120, 520))
w.inline_edit.setPlainText("Zweite Bearbeitung")
w.finish_inline_text()
check("Nach dem Wiederöffnen erneut Text hinzufügen", any("Zweite Bearbeitung" in t for t in box_texts()))
w.undo()
check("Rückgängig entfernt die letzte Bearbeitung", not any("Zweite Bearbeitung" in t for t in box_texts()))
w.redo()
check("Wiederholen stellt sie wieder her", any("Zweite Bearbeitung" in t for t in box_texts()))

for win in list(pe.OPEN_WINDOWS):
    win.modified = False
    try:
        win.svc.shutdown()
    except Exception:
        pass
sys.exit(ts.finish(_WORK))
