# -*- coding: utf-8 -*-
"""
«Text bearbeiten», Schutz (Schritt 1): Ohne Änderung wird nichts angefasst. Gedrehter Text, Blocksatz und
ungewöhnliche Schriftkodierung werden nur nach Rückfrage mit dem bisherigen Verfahren bearbeitet.
Nur mit selbst erzeugten Test-PDFs in einem temporären Ordner. Aufruf: python tests/textedit_protect_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-textschutz-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QTextEdit  # noqa: E402

import dialogs as dg  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
import textblocks as tb  # noqa: E402

check = ts.check
app = QApplication.instance() or QApplication([])
ts.quiet_messageboxes()
ASKED, ANSWERS, OPENED, CHANGE = [], [], [], []


def question(*a, **k):
    ASKED.append(a[2])
    return ANSWERS.pop(0) if ANSWERS else QMessageBox.No


def dialog_exec(self):
    OPENED.append(True)
    if CHANGE:
        old, new = CHANGE.pop()
        cursor = self.findChild(QTextEdit).document().find(old)
        cursor.insertText(new)
    self.accept()
    return QDialog.Accepted


QMessageBox.question = staticmethod(question)
dg.TextDialog.exec = dialog_exec
F = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def mixed(p):
    p.insert_text((72, 100), "Der Vertrag gilt ab sofort", fontsize=12)
    p.insert_text((72, 115), "und ist verbindlich.", fontsize=15, color=(.8, 0, 0))


def justified(p):
    f = fz.Font("tiro")
    for i, words in enumerate(("Dieser Absatz ist im Blocksatz gesetzt und jede", "Zeile endet genau am selben rechten Rand der")):
        words = words.split()
        gap = (300 - sum(f.text_length(w, 12) for w in words)) / (len(words) - 1)
        x = 72
        for w in words:
            p.insert_text((x, 100 + 15 * i), w, fontname="tiro", fontsize=12)
            x += f.text_length(w, 12) + gap
    p.insert_text((72, 130), "Seite verteilt.", fontname="tiro", fontsize=12)


def ragged(p):
    for i, t in enumerate(("Eine kurze Zeile mit Text und", "noch eine deutlich laengere Zeile mit mehr Text",
                           "dann wieder eine kurze hier", "Ende.")):
        p.insert_text((72, 100 + 15 * i), t, fontsize=12)


def same_width(p):              # Flattersatz mit zufällig gleich langen Zeilen ist kein Blocksatz
    for i, t in enumerate(("eins zwei drei vier fünf", "eins zwei drei vier fünf", "Ende.")):
        p.insert_text((72, 100 + 15 * i), t, fontsize=12)


def turned(p):
    p.set_rotation(90)
    p.insert_text((72, 100), "Gedrehter Text auf der Seite", fontsize=12)


def upright_side(p):
    p.insert_text((300, 500), "Hochkant geschrieben", fontsize=12, rotate=90)


def open_doc(name, fn):
    d = fz.open()
    fn(d.new_page())
    path = os.path.join(_WORK, name + ".pdf")
    d.save(path)
    w.modified = False
    assert w.open_file(path)
    QTest.qWait(60)
    ASKED.clear()
    OPENED.clear()
    return path


def edit(answer=None):
    ANSWERS[:] = [] if answer is None else [answer]
    r = w.blocks(0)[0]["rect"]
    w.edit_text_at(0, fz.Point(r.x0 + 3, r.y0 + 3))
    QTest.qWait(60)


def text():
    return " ".join(ts.snap(w)[0].get_text().split())


w = pe.MainWindow()
w.resize(1200, 800)
w.show()

print("\n== Ohne Änderung ==")
open_doc("mixed", mixed)
before = bytes(w.checkpoint)
edit()
check("Dialog ging auf", OPENED == [True])
check("Ohne Änderung: PDF Byte für Byte gleich", bytes(w.checkpoint) == before)
check("Ohne Änderung: Dokument gilt nicht als geändert", not w.modified and not w.redacted)
check("Ohne Änderung: Hinweis", "Nichts geändert" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
check("Normaler Absatz: keine Rückfrage", not ASKED, ASKED)
CHANGE.append(("Vertrag", "Auftrag"))
edit()
check("Mit Änderung wird ersetzt", "Auftrag" in text() and "Vertrag" not in text(), text())

print("\n== Nicht genau bearbeitbar ==")
for name, fn, word in (("justified", justified, "Blocksatz"), ("turned", turned, "gedreht")):
    open_doc(name, fn)
    before = bytes(w.checkpoint)
    CHANGE.clear()
    edit(QMessageBox.No)
    check("%s: Rückfrage nennt den Grund" % name, len(ASKED) == 1 and word in ASKED[0], ASKED)
    check("%s: Nein -> kein Dialog, PDF unverändert" % name, not OPENED and bytes(w.checkpoint) == before)
    edit(QMessageBox.Yes)
    check("%s: Ja -> bisheriges Verfahren (Dialog)" % name, OPENED == [True])
open_doc("ragged", ragged)
edit()
check("Flattersatz: keine Rückfrage", not ASKED, ASKED)
open_doc("same", same_width)
edit()
check("Gleich lange Zeilen ohne gedehnte Abstände: keine Rückfrage", not ASKED, ASKED)

open_doc("side", upright_side)
w.edit_text_at(0, fz.Point(296, 450))
check("Hochkant-Text: richtiger Hinweis statt «gescannt»",
      "gedreht" in w.statusBar().currentMessage() and not OPENED, w.statusBar().currentMessage())
w.edit_text_at(0, fz.Point(100, 700))
check("Leere Stelle: bisheriger Hinweis", "kein bearbeitbarer Text" in w.statusBar().currentMessage())


def block(*lines, direction=(1, 0)):
    return {"spans": [{"text": t, "dir": direction} for t in lines],
            "lines": [{"rect": fz.Rect(72, 90 + 15 * i, 200 + 20 * i, 102 + 15 * i), "text": t}
                      for i, t in enumerate(lines)]}


m = fz.Matrix(1, 0, 0, 1, 0, 0)
for label, ch in (("Ersatzzeichen", "\ufffd"), ("privater Bereich", "\ue012"), ("Steuerzeichen", "\x02")):
    check("Kodierung erkannt: %s" % label, tb.edit_hint(block("ab" + ch), m) == "encoding")
check("Umlaute und Sonderzeichen sind normal", tb.edit_hint(block("Gebühr 5 € – «ok»"), m) is None)
check("Kopfüber gilt als gedreht", tb.edit_hint(block("abc", direction=(-1, 0)), m) == "rotated")

w.modified = False
w.close()
ts.finish(_WORK)
