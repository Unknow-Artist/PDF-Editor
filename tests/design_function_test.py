# -*- coding: utf-8 -*-
"""Funktionstest je Oberfläche (offscreen, nur selbst erzeugte Testkopien): Text einfügen, Markieren,
Schwärzen (Text und Bereich), Speichern unter, Seite hinzufügen, Rückgängig, Suche mit Treffer-Navigation,
dazu: Schwärzen-Hinweisleiste vollständig sichtbar, Ziehen im Schwärzen-Modus verschiebt nie ein Textfeld.
Aufruf: python tests/design_function_test.py"""
import os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(58), info)

d = fz.open()
p = d.new_page()
p.insert_text((72, 80), "Offerte Nr. 2026-117", fontsize=20, fontname="hebo")
for i in range(12):
    p.insert_text((72, 140 + i * 14), "Zeile %02d: Lorem ipsum dolor sit amet." % i, fontsize=10, fontname="tiro")
d.new_page().insert_text((72, 100), "Seite zwei", fontsize=14)
d.save("df_master.pdf")

app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
import dialogs as _dlg  # noqa: E402
_dlg.SanitizeDialog.exec = lambda self: 1          # Bereinigen-Dialog: mit Vorgaben annehmen
pe.MainWindow.CAP_TO_SCREEN = False          # der Testbildschirm (offscreen) ist nur 800 px breit
w = pe.MainWindow(); w.resize(1280, 800); w.show()
v = w.view

def D():
    return ts.snap(w)
def vp(pno, x, y):
    return v.mapFromScene(v.pt_to_scene(pno, fz.Point(x, y)))
def drag(a, b, steps=8):
    A, B = vp(0, *a), vp(0, *b)
    QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, A)
    for i in range(1, steps + 1):
        QTest.mouseMove(v.viewport(), A + (B - A) * i / steps)
    QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, B)
    QTest.qWait(250)
def text(pno=0):
    return D()[pno].get_text()

for key, _, _ in theme.DESIGNS:
    for mode in (("light", "dark") if key in ("sidebar", "pink") else ("light",)):
        tag = "%s/%s" % (key, mode)
        w.set_design(key); w.apply_theme(mode); QTest.qWait(80)
        src = os.path.abspath("df_%s_%s.pdf" % (key, mode))
        shutil.copy("df_master.pdf", src)                      # immer eine Testkopie
        assert w.open_file(src); QTest.qWait(300)
        # Text einfügen (+ Esc) und gleich danach Text schwärzen: Ziehen darf nie das Textfeld verschieben
        w.choose_tool(pe.T_ADD)
        QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, vp(0, 300, 420)); QTest.qWait(80)
        ed = w.inline_edit
        ok = ed is not None
        if ok:
            ed.insertPlainText("Neuer Text"); QTest.keyClick(ed, Qt.Key_Escape); QTest.qWait(300)
        boxes = lambda: [(round(o.rect.x0), round(o.rect.y0)) for o in w.objects(0)]  # noqa: E731
        b0 = boxes()
        check("%s: Text einfügen" % tag, ok and len(b0) == 1, str(b0))
        w.choose_tool(pe.T_REDACT_TEXT)
        drag((300, 425), (360, 425))
        check("%s: Schwärzen-Modus verschiebt kein Textfeld" % tag, boxes() == b0, "%s %s" % (b0, boxes()))
        w.clear_redaction_marks(); QTest.qWait(150)
        # Markieren
        n0 = len(list(D()[0].annots()))
        w.choose_tool(pe.T_HIGHLIGHT)
        drag((72, 142), (200, 142))
        check("%s: Markieren" % tag, len(list(D()[0].annots())) > n0)
        # Schwärzen Text: Hinweisleiste prüfen, dann anwenden
        w.choose_tool(pe.T_REDACT_TEXT)
        drag((72, 156), (200, 156))
        bn = w.mark_banner
        ok_banner = bn.isVisible() and w.mark_count() == 1
        if ok_banner:
            r = [c for c in bn.findChildren(pe.QPushButton)]
            ok_banner = all(b.mapTo(bn, QPoint(b.width(), 0)).x() <= bn.width() for b in r) and len(r) == 2
        check("%s: Schwärzen Text markiert, Hinweisleiste vollständig" % tag, ok_banner)
        w.a_apply_marks.trigger(); QTest.qWait(600)
        check("%s: Schwärzen (Text) entfernt Inhalt" % tag, "Zeile 01" not in text() and "Zeile 02" in text())
        # Schwärzen Bereich
        w.choose_tool(pe.T_REDACT)
        r5 = D()[0].search_for("Zeile 05")[0]
        drag((r5.x0 - 1, r5.y0 + 1), (r5.x1 + 1, r5.y1 - 1))
        w.a_apply_marks.trigger(); QTest.qWait(600)
        check("%s: Schwärzen (Bereich) entfernt Inhalt" % tag, "Zeile 05" not in text() and "Zeile 06" in text())
        # Seite hinzufügen / Rückgängig
        n = D().page_count
        w.a_blank_after.trigger(); QTest.qWait(400)
        check("%s: Seite hinzufügen" % tag, D().page_count == n + 1)
        w.undo(); QTest.qWait(400)
        check("%s: Rückgängig (Strg+Z)" % tag, D().page_count == n)
        # Suche mit Treffer-Navigation
        w.search_edit.setText("Lorem"); w.run_search() if hasattr(w, "run_search") else None
        w.search_next(); i1 = w.search_idx
        w.search_next(); i2 = w.search_idx
        w.search_next(-1); i3 = w.search_idx
        check("%s: Suche + Treffer vor/zurück" % tag, len(w.search_hits) >= 5 and i2 == i1 + 1 and i3 == i1,
              "%d Treffer" % len(w.search_hits))
        w.search_edit.setText("")
        # Speichern unter
        out = os.path.abspath("df_out_%s_%s.pdf" % (key, mode))
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (out, ""))
        w.a_saveas.trigger(); QTest.qWait(400)
        check("%s: Speichern unter" % tag, os.path.exists(out) and fz.open(out).page_count == n)

bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
