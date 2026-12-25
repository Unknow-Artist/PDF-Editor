# -*- coding: utf-8 -*-
"""Bilder zu den Meldungen auf Englisch (Rückfrage mit Resten, Meldung nach «Dokument bereinigen»).
Aufruf: python tests/shots_bild.py <Ordner>"""
import os, sys
OUT = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe, theme  # noqa: E402,E401
fz = ts.engine()
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

os.makedirs(OUT, exist_ok=True)
pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv); app.setStyle("Fusion")
theme.set_language("en"); theme.install_language_hooks(app)
d = fz.open(); d.new_page(width=300, height=300); d.save("b.pdf")
w = pe.MainWindow(); w.resize(900, 600); w.show()
assert w.open_file(os.path.join(_WORK, "b.pdf"))
for _ in range(10):
    QTest.qWait(30); app.processEvents()
SHOTS = []


def fake(kind):
    def f(parent, title, text, *a, **k):
        SHOTS.append((kind, title, text))
        return QMessageBox.Yes
    return f


QMessageBox.information = staticmethod(fake("sanitize"))
QMessageBox.question = staticmethod(fake("frage"))
pe.SanitizeDialog.exec = lambda self: QDialog.Accepted
w.sanitize_dialog()
found = {"Originalbild aus geschwärzter Fläche": {"Objekt 7": 1}, "Geheim": {"Seitentext": 2, "Textfeld-Daten": 1}}
QMessageBox.question(w, "Schwärzung unvollständig",
                     "Die Schwärzung ist NICHT vollständig: geschwärzte Inhalte sind noch vorhanden:\n\n%s\n\n"
                     "Trotzdem mit diesen Resten speichern?" % w._format_found(found))
for kind, title, text in SHOTS:
    box = QMessageBox(QMessageBox.Information if kind == "sanitize" else QMessageBox.Question, title, text, QMessageBox.Ok, w)
    box.show()
    for _ in range(8):
        QTest.qWait(30); app.processEvents()
    box.grab().save(os.path.join(OUT, kind + ".png"))
    box.close()
print("fertig", OUT)
