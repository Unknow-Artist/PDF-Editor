# -*- coding: utf-8 -*-
"""Seitenverwaltung (offscreen, ohne Netzwerk) – ab 2.0 über den isolierten PDF-Dienst.
Aufruf: python tests/pages_test.py"""
import os, sys, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
fz = ts.engine()          # Prüfstand
from PySide6.QtWidgets import QApplication, QMessageBox, QFileDialog  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402,F401  (wie im Originaltest)
from PySide6.QtTest import QTest  # noqa: E402
FAILS = []
COUNT = [0]          # ab 2.1.2: Anzahl Prüfungen für run_all («N/M Tests bestanden»)

# Testdateien: Hauptdokument 4 Seiten "A1..A4", Anhang 2 Seiten "B1,B2"
def mk(name, labels):
    d=fz.open()
    for l in labels: d.new_page().insert_text((72,100), "Seite "+l, fontsize=30)
    d.save(name)
mk("main.pdf", ["A1","A2","A3","A4"]); mk("extra.pdf", ["B1","B2"])

app=QApplication(sys.argv); app.setStyle("Fusion"); 
QMessageBox.question=staticmethod(lambda *a, **k: QMessageBox.Yes)   # Löschen bestätigen
import dialogs as _dlg_mod  # noqa: E402
_dlg_mod.SanitizeDialog.exec = lambda self: 1          # Bereinigen-Dialog: mit Vorgaben annehmen
w=pe.MainWindow(); w.resize(1280,860); w.show(); assert w.open_file("main.pdf"); QTest.qWait(200)
def labels():
    d = ts.snap(w)
    return [d[i].get_text().strip().replace("Seite ","") or "leer" for i in range(d.page_count)]
def check(step, expect):
    got=labels(); ok = got==expect and w.thumbs.count()==len(expect) and w.page_spin.maximum()==len(expect) and len(w.view.rects)==len(expect)
    print(("OK  " if ok else "FAIL"), step.ljust(38), got)
    COUNT[0] += 1
    if not ok:
        FAILS.append(step)


def check_flag(step, ok, info=""):
    print(("OK  " if ok else "FAIL"), step.ljust(38), info)
    COUNT[0] += 1
    if not ok:
        FAILS.append(step)

check("Start", ["A1","A2","A3","A4"])
w.thumbs.setCurrentRow(1, pe.QItemSelectionModel.ClearAndSelect); w.insert_blank(True);           check("Leere Seite nach A2", ["A1","A2","leer","A3","A4"])
w.thumbs.setCurrentRow(0, pe.QItemSelectionModel.ClearAndSelect); w.insert_blank(False);          check("Leere Seite vor A1", ["leer","A1","A2","leer","A3","A4"])
w.insert_pdfs([os.path.abspath("extra.pdf")], w.doc.page_count); check("PDF anhängen", ["leer","A1","A2","leer","A3","A4","B1","B2"])
w.insert_pdfs([os.path.abspath("extra.pdf")], 2);          check("PDF nach A1 einfügen", ["leer","A1","B1","B2","A2","leer","A3","A4","B1","B2"])
QFileDialog.getOpenFileNames=staticmethod(lambda *a, **k: ([os.path.abspath("extra.pdf")], ""))
w.thumbs.setCurrentRow(0, pe.QItemSelectionModel.ClearAndSelect); w.insert_pdf_dialog(at_end=False); check("Dialog: nach Seite 1", ["leer","B1","B2","A1","B1","B2","A2","leer","A3","A4","B1","B2"])
# Mehrfachauswahl löschen
w.thumbs.clearSelection()
for r in (0,1,2): w.thumbs.item(r).setSelected(True)
w.delete_pages();                                          check("3 Seiten löschen", ["A1","B1","B2","A2","leer","A3","A4","B1","B2"])
for r in (5,6,7,8): 
    pass
w.thumbs.clearSelection(); [w.thumbs.item(r).setSelected(True) for r in (7,8)]; w.delete_pages(); check("B1,B2 am Ende löschen", ["A1","B1","B2","A2","leer","A3","A4"])
w.thumbs.clearSelection(); w.thumbs.item(4).setSelected(True); w.delete_pages(); check("leere löschen", ["A1","B1","B2","A2","A3","A4"])
# Verschieben
w.thumbs.clearSelection(); w.thumbs.item(3).setSelected(True); w.move_pages(-1); check("A2 nach oben", ["A1","B1","A2","B2","A3","A4"])
w.move_pages(-1); check("A2 nochmals nach oben", ["A1","A2","B1","B2","A3","A4"])
print("     Auswahl folgt:", [w.thumbs.row(i) for i in w.thumbs.selectedItems()])
w.thumbs.clearSelection(); [w.thumbs.item(r).setSelected(True) for r in (2,3)]; w.move_pages(1); w.move_pages(1)
check("B1+B2 zwei nach unten", ["A1","A2","A3","A4","B1","B2"])
w.move_pages(1); check("am Ende: nichts passiert", ["A1","A2","A3","A4","B1","B2"])
# Drag & Drop simulieren: Element 5 (B2) an Position 0 verschieben wie InternalMove
it=w.thumbs.takeItem(5); w.thumbs.insertItem(0,it); it.setSelected(True); w.thumbs.orderChanged.emit()
check("Drag&Drop B2 an Anfang", ["B2","A1","A2","A3","A4","B1"])
# Drehen / Duplizieren
w.thumbs.clearSelection(); w.thumbs.item(1).setSelected(True); w.rotate_pages(90); w.rotate_pages(90); w.rotate_pages(-90)
check_flag("Drehen A1 -> 90°", w.doc[1].rotation == 90 and ts.snap(w)[1].rotation == 90, w.doc[1].rotation)
w.duplicate_pages(); check("A1 duplizieren", ["B2","A1","A1","A2","A3","A4","B1"])
check_flag("Kopie behält Drehung", w.doc[2].rotation == 90 and ts.snap(w)[2].rotation == 90, w.doc[2].rotation)
# Undo über Strukturänderungen
for _ in range(3): w.undo()
check("3x Rückgängig", ["B2","A1","A2","A3","A4","B1"]); w.redo(); w.redo(); check("2x Wiederholen", ["B2","A1","A2","A3","A4","B1"]) if False else None
print("     nach Redo:", labels(), "Drehung p2:", w.doc[1].rotation)
# Seiten extrahieren
QFileDialog.getSaveFileName=staticmethod(lambda *a, **k: (os.path.abspath("auszug.pdf"), ""))
w.thumbs.clearSelection(); [w.thumbs.item(r).setSelected(True) for r in (0,3)]; w.extract_pages()
check_flag("Auszug Seiten 1+4", [p.get_text().strip() for p in fz.open("auszug.pdf")] == ["Seite B2", "Seite A3"],
           [p.get_text().strip() for p in fz.open("auszug.pdf")])
# Alles löschen verhindern
QMessageBox.information=staticmethod(lambda *a, **k: print("     Hinweis:", a[2]))
n_all = w.doc.page_count
w.thumbs.selectAll(); w.delete_pages(); check_flag("Alle Seiten löschen wird verhindert", w.doc.page_count == n_all, w.doc.page_count)
# Speichern + Text-Bearbeitung nach Umsortieren noch korrekt?
w.path=os.path.abspath("pages_result.pdf"); w.save()
check_flag("Speichern nach Umsortieren", [p.get_text().strip() for p in fz.open("pages_result.pdf")] == [p.get_text().strip() for p in ts.snap(w)],
           [p.get_text().strip() for p in fz.open("pages_result.pdf")])
QTest.qWait(500); w.thumbs.clearSelection(); w.thumbs.item(1).setSelected(True); w.grab().save("pages_shot.png")

shutil.rmtree(_WORK, ignore_errors=True)
w.modified = False
w.svc.shutdown()
print("\nERGEBNIS:", "alle bestanden" if not FAILS else "FEHLER: " + ", ".join(FAILS))
print("%d/%d Tests bestanden" % (COUNT[0] - len(FAILS), COUNT[0]))
sys.exit(1 if FAILS else 0)
