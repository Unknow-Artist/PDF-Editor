# -*- coding: utf-8 -*-
"""
Tests «Text schwärzen» (ab 1.9.2): Text wie beim Markieren auswählen und genau diesen Text schwärzen.
Das bisherige «Bereich schwärzen» bleibt unverändert und wird hier zusätzlich kurz geprüft.
Nur mit selbst erzeugten Test-PDFs in einem temporären Ordner. Aufruf: python tests/textredact_test.py
"""
import os
import shutil
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
_WORK = tempfile.mkdtemp(prefix="pdfeditor-textredact-")
os.chdir(_WORK)

import security as sec  # noqa: E402
sec.block_network()
import pymupdf as fz  # noqa: E402
fz.TOOLS.mupdf_display_errors(False)
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

import dialogs as dg  # noqa: E402

RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(70), str(info)[:110])


app = QApplication(sys.argv)
app.setOrganizationName("TimoTest")
app.setApplicationName("PDF Editor Textschwaerzung")
MSGS, ANSWERS = [], []


def _q(*a, **k):
    MSGS.append(("question", a[2] if len(a) > 2 else ""))
    return ANSWERS.pop(0) if ANSWERS else QMessageBox.Yes


QMessageBox.question = staticmethod(_q)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, _n=_n, **k: (MSGS.append((_n, a[2] if len(a) > 2 else "")),
                                                                  QMessageBox.Ok)[1]))
dg.SanitizeDialog.exec = lambda self: QDialog.Rejected

import pdf_editor as pe  # noqa: E402

SECRET = "GEHEIMWORT"
SECRET2 = "ZWEITZEILE"


def path(n):
    return os.path.join(_WORK, n)


d = fz.open()
p = d.new_page()
p.insert_text((72, 100), "Vorher sichtbar %s nachher sichtbar" % SECRET, fontsize=12)
p.insert_text((72, 114), "Direkt darunter bleibt alles", fontsize=12)
p.insert_text((72, 200), "Erste Zeile endet mit Anfang", fontsize=12)
p.insert_text((72, 215), "%s und Rest der Zeile" % SECRET2, fontsize=12)
p.insert_text((72, 400), "Bereich Test FLAECHE123 bleibt", fontsize=12)
p2 = d.new_page()
p2.set_rotation(90)
p2.insert_text((72, 100), "Gedreht DREHGEHEIM Ende", fontsize=12)
d.save(path("text.pdf"))

w = pe.MainWindow()
w.resize(1300, 900)
w.show()
assert w.open_file(path("text.pdf"))
v = w.view
v.set_zoom(1.0)
QTest.qWait(50)


def vp(pno, pt):
    return v.mapFromScene(v.pt_to_scene(pno, fz.Point(pt)))


DRAGS = []


def drag(pno, a_pt, b_pt, record=True):
    if record:
        DRAGS.append((v.tool, pno, a_pt, b_pt))
    v.goto_page(pno)
    QTest.qWait(30)
    a, b = vp(pno, a_pt), vp(pno, b_pt)
    QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, a)
    for i in range(1, 7):
        QTest.mouseMove(v.viewport(), a + (b - a) * i / 6)
    QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, b)
    QTest.qWait(20)


def word_rect(pno, word):
    return fz.Rect(next(x[:4] for x in w.doc[pno].get_text("words") if x[4] == word))


def words(pno):
    return [(x[4], round(x[0], 1), round(x[1], 1)) for x in w.doc[pno].get_text("words")]


# --------------------------------------------------------------------------
print("\n== Werkzeug ==")
QTest.keyClick(w, Qt.Key_J)
QTest.qWait(20)
check("Taste J wählt «Text schwärzen»", v.tool == pe.T_REDACT_TEXT, v.tool)
check("Werkzeugleiste: Schwärzen-Knopf zeigt «Text schwärzen»", w.redact_btn.defaultAction()
      is w.tool_actions[pe.T_REDACT_TEXT])
w.set_tool(pe.T_REDACT)
check("Dropdown wechselt auf «Bereich schwärzen», Taste Q unverändert",
      w.redact_btn.defaultAction() is w.tool_actions[pe.T_REDACT]
      and w.tool_actions[pe.T_REDACT].shortcut().toString() == "Q")
check("Beide Varianten im Dropdown", [a for a in w.redact_btn.menu().actions()]
      == [w.tool_actions[pe.T_REDACT_TEXT], w.tool_actions[pe.T_REDACT]])
w.set_tool(pe.T_REDACT_TEXT)
check("Textcursor wie beim Markieren", v.viewport().cursor().shape() == Qt.IBeamCursor)

# --------------------------------------------------------------------------
print("\n== Ein Wort markieren ==")
before = words(0)
r = word_rect(0, SECRET)
drag(0, (r.x0 + 1, (r.y0 + r.y1) / 2), (r.x1 - 1, (r.y0 + r.y1) / 2))
marks = w.marks(0)
check("Über das Wort ziehen: genau eine Markierung", len(marks) == 1, marks)
m = marks[0] if marks else fz.Rect()
check("Markierung umfasst das Wort in der ganzen Breite", m.x0 <= r.x0 + 0.1 and m.x1 >= r.x1 - 0.1
      and m.intersects(r), (m, r))
gone = sorted(sec._dry_run_removed(w.doc[0], marks).elements())
check("Probe-Schwärzung entfernt genau das Wort (keine Nachbarwörter, keine Zeile darunter)",
      [g_[0] for g_ in gone] == [SECRET], gone)
check("Vorschau: Inhalt noch vollständig vorhanden", SECRET in w.doc[0].get_text())
check("Vorschau sichtbar (dunkel schraffiert, roter Rahmen)", len(v.mark_items.get(0, [])) >= 2,
      len(v.mark_items.get(0, [])))
w.undo()
DRAGS.pop()
check("Rückgängig entfernt die Markierung", w.mark_count() == 0)
drag(0, (r.x0 + 1, (r.y0 + r.y1) / 2), (r.x1 - 1, (r.y0 + r.y1) / 2))

# --------------------------------------------------------------------------
print("\n== Über zwei Zeilen ==")
a = word_rect(0, "Anfang")
b = word_rect(0, SECRET2)
drag(0, (a.x0 + 1, (a.y0 + a.y1) / 2), (b.x1 - 1, (b.y0 + b.y1) / 2))
marks = w.marks(0)
check("Zwei Zeilen ausgewählt: je Zeile eine Markierung", len(marks) == 3, len(marks))
gone = sorted(g_[0] for g_ in sec._dry_run_removed(w.doc[0], marks).elements())
check("Probe-Schwärzung: genau die ausgewählten Wörter", gone == sorted([SECRET, "Anfang", SECRET2]), gone)

# --------------------------------------------------------------------------
print("\n== Leerer Bereich ==")
n0 = w.mark_count()
MSGS.clear()
drag(0, (300, 600), (400, 650), record=False)
check("Ziehen ohne Text: keine Markierung, Hinweis auf «Bereich schwärzen»", w.mark_count() == n0
      and "Bereich schwärzen" in w.statusBar().currentMessage(), w.statusBar().currentMessage())

# --------------------------------------------------------------------------
print("\n== Gedrehte Seite ==")
g = word_rect(1, "DREHGEHEIM")
drag(1, (g.x0 + 1, (g.y0 + g.y1) / 2), (g.x1 - 1, (g.y0 + g.y1) / 2))
gm = w.marks(1)
check("Gedrehte Seite: genau das Wort markiert",
      len(gm) == 1 and [g_[0] for g_ in sec._dry_run_removed(w.doc[1], gm).elements()] == ["DREHGEHEIM"], gm)

# --------------------------------------------------------------------------
print("\n== Bereich schwärzen (bisherige Variante) unverändert ==")
w.set_tool(pe.T_REDACT)
f = word_rect(0, "FLAECHE123")
drag(0, (f.x0 + 1, f.y0 + 1), (f.x1 - 1, f.y1 - 1))
check("Bereich aufziehen markiert weiterhin ein Rechteck", any(mk.intersects(f) and mk.width > 50
                                                               for mk in w.marks(0)))

# --------------------------------------------------------------------------
print("\n== Enger Zeilenabstand und überlappende Zeichen ==")
for font in ("helv", "tiro", "cour"):
    for gap in (14, 11, 9):
        t = fz.open()
        tp = t.new_page()
        tp.insert_text((72, 100), "Vorher ENGGEHEIMgpq nachher", fontsize=12, fontname=font)
        tp.insert_text((72, 100 + gap), "Unten bleibt alles Égal", fontsize=12, fontname=font)
        tp.insert_text((72, 100 - gap), "Oben bleibt alles gpqy", fontsize=12, fontname=font)
        keys = {(x[5], x[6], x[7]) for x in tp.get_text("words") if x[4] == "ENGGEHEIMgpq"}
        rr = sec.text_redaction_rects(tp, keys)
        for q in rr:
            tp.add_redact_annot(q)
        tp.apply_redactions(images=0, graphics=0, text=0)
        rest = [x[4] for x in tp.get_text("words")]
        ok_font = "ENGGEHEIMgpq" not in rest and rest.count("bleibt") == 2 and rest.count("alles") == 2 \
            and {"Vorher", "nachher", "Unten", "Oben", "Égal", "gpqy"} <= set(rest)
        check("Schrift %s, Zeilenabstand %d pt: nur das Wort entfernt" % (font, gap), ok_font, rest)
t = fz.open()
tp = t.new_page()
tp.insert_text((72, 100), "UEBERLAPPT", fontsize=12)
tp.insert_text((74, 101), "ANDERS", fontsize=12)
try:
    sec.text_redaction_rects(tp, {(x[5], x[6], x[7]) for x in tp.get_text("words") if x[4] == "UEBERLAPPT"})
    refused = False
except sec.SecurityError as ex:
    refused = "Bereich schwärzen" in str(ex)
check("Überlappende Zeichen: abgelehnt mit Hinweis auf «Bereich schwärzen»", refused)
t.save(path("ueber.pdf"))
n_before = w.mark_count()
assert w.open_file(path("ueber.pdf"))
w.set_tool(pe.T_REDACT_TEXT)
uw = word_rect(0, "UEBERLAPPT")
MSGS.clear()
drag(0, (uw.x0 + 1, uw.y1 - 2), (uw.x1 - 1, uw.y1 - 2), record=False)
check("…auch über die Oberfläche: nichts markiert, Warnung", w.mark_count() == 0
      and any(m_[0] == "warning" and "Bereich schwärzen" in m_[1] for m_ in MSGS), MSGS[-1:])
w.modified = False
assert w.open_file(path("text.pdf"))
w.set_tool(pe.T_REDACT_TEXT)
replay = list(DRAGS)
for tool_, pno_, a_, b_ in replay:
    w.set_tool(tool_)
    drag(pno_, a_, b_, record=False)
check("Markierungen nach erneutem Öffnen wiederhergestellt", w.mark_count() == n_before, (w.mark_count(), n_before))

# --------------------------------------------------------------------------
print("\n== Anwenden und Speichern ==")
ANSWERS[:] = [QMessageBox.Yes]
ok = w.apply_redaction_marks()
after = words(0)
txt0 = w.doc[0].get_text()
check("Anwenden erfolgreich, Markierungen weg", ok and w.mark_count() == 0)
check("Geschwärzte Wörter entfernt (auch gedrehte Seite, Bereich)", all(s not in txt0 for s in
                                                                         (SECRET, SECRET2, "Anfang", "FLAECHE123"))
      and "DREHGEHEIM" not in w.doc[1].get_text())
keep = {"Vorher", "sichtbar", "nachher", "Direkt", "darunter", "bleibt", "alles", "Erste", "Zeile", "endet",
        "mit", "und", "Rest", "der", "Bereich", "Test"}
check("Nachbarwörter und Zeile darunter bleiben erhalten", keep <= {x[0] for x in after}, keep - {x[0] for x in after})
pos_b = {(x[0], x[1], x[2]) for x in before if x[0] in keep}
pos_a = {(x[0], x[1], x[2]) for x in after if x[0] in keep}
check("…an unveränderter Position", pos_b <= pos_a, sorted(pos_b - pos_a)[:4])
w.path, w.source_path, w.disk_fp = path("text_out.pdf"), None, None
ANSWERS[:] = []
res = w.save()
raw = open(path("text_out.pdf"), "rb").read() if os.path.exists(path("text_out.pdf")) else b""
chk = fz.open(path("text_out.pdf")) if raw else None
left = sec.pdf_residues(chk, [SECRET, SECRET2, "DREHGEHEIM", "FLAECHE123"], True, path("text_out.pdf"))[0] if chk \
    else None
check("Gespeichert; Begriffe weder im Text noch in Objekten/Datenströmen/Rohdaten", res is True and left == {}
      and SECRET not in chk[0].get_text(), (res, left))
check("Schwärzungsbericht angezeigt", any("Gespeichert:" in m_[1] for m_ in MSGS if m_[0] == "information"))

w.modified = False
ok_n = sum(1 for _, c in RESULTS if c)
print("\n%d/%d Tests bestanden" % (ok_n, len(RESULTS)))
shutil.rmtree(_WORK, ignore_errors=True)
sys.exit(0 if ok_n == len(RESULTS) else 1)
