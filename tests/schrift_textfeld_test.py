# -*- coding: utf-8 -*-
"""
Zwei kleine Korrekturen (2.2.0):
  1  Englische Oberfläche: «Sans serif (Arial)», Knöpfe B/I (statt F/K), Dateivorschlag «Document.pdf».
     Deutsch unverändert, gespeicherte Schriftnamen unverändert.
  2  Text bearbeiten: ein einzeiliger Text, der länger wird, wächst nach rechts mit (bis Seitenrand oder nächster Inhalt),
     erst dann Umbruch. Mehrzeilige Absätze behalten ihre Breite.
Offscreen, nur selbst erzeugte Testkopien. Aufruf: python tests/schrift_textfeld_test.py
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-schrifttext-")
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import dialogs  # noqa: E402
import fonts  # noqa: E402
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
fz = ts.engine()
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(72), info)


pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)


def settle(n=6):
    for _ in range(n):
        QTest.qWait(25)
        app.processEvents()


# ==========================================================================================================
print("\n== 1: Englische Oberfläche – Schriftname, Knöpfe, Dateivorschlag ==")
SUG = []
QFileDialog.getSaveFileName = staticmethod(lambda parent, title, suggestion="", *a, **k: SUG.append(suggestion) or ("", ""))
w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1100, 800)
w.show()
settle(8)


def probe(tag, sans, bold, italic, docname):
    fp = dialogs.FontPicker()
    td = dialogs.TextDialog(w, "T", mode="add", missing_fn=lambda *a: [])
    check("%s: Schrift-Liste «%s»" % (tag, fp.itemText(0)), fp.itemText(0) == sans, fp.itemText(0))
    fp.setCurrentIndex(0)
    check("%s: gespeicherter Schriftname bleibt {'family': 'sans'}" % tag, fp.current_data() == {"family": "sans"} and
          fp.itemData(0) == {"family": "sans"} and fonts.STD_FAMILIES[0] == ("sans", "Serifenlos (Arial)"), fp.itemData(0))
    fp.set_spec({"family": "serif"})
    check("%s: Auswahl «Serif» per gespeichertem Namen wiederhergestellt" % tag, fp.current_data() == {"family": "serif"})
    check("%s: Knöpfe «%s» / «%s»" % (tag, td.bold.text(), td.italic.text()), td.bold.text() == bold and td.italic.text() == italic)
    SUG.clear()
    w.path = None
    w._ask_save_path("T")
    check("%s: Dateivorschlag «%s»" % (tag, os.path.basename(SUG[0]) if SUG else "?"), SUG and os.path.basename(SUG[0]) == docname, SUG)


probe("deutsch", "Serifenlos (Arial)", "F", "K", "Dokument.pdf")
src = open(os.path.join(ROOT, "pdf_editor.py"), encoding="utf-8").read()
raw = [m.start() for m in re.finditer(r'"Dokument(\.pdf)?"', src)]
untr = [src[max(0, i - 60):i + 20].replace("\n", " ") for i in raw if "theme.tr(" not in src[max(0, i - 12):i + 1]]
check("pdf_editor.py: jeder Dateivorschlag «Dokument…» läuft über theme.tr() (%d Stellen)" % len(raw),
      len(raw) >= 3 and not untr, untr[:3])
theme.set_language("en")
theme.install_language_hooks(app)
probe("englisch", "Sans serif (Arial)", "B", "I", "Document.pdf")
tips = dialogs.TextDialog(w, "T", mode="add", missing_fn=lambda *a: []).bold.toolTip()
check("englisch: Tooltip des Fett-Knopfs «%s»" % tips, tips.startswith("Bold"), tips)
theme.set_language("de")
probe("deutsch (nach Rückwechsel)", "Serifenlos (Arial)", "F", "K", "Dokument.pdf")


# ==========================================================================================================
print("\n== 2: Einzeiliger Text wächst nach rechts mit ==")
d = fz.open()
pg = d.new_page(width=595, height=842)
pg.insert_text((72, 100), "Kurz", fontsize=12, fontname="helv")                    # T1: frei bis zum Rand
pg.insert_text((72, 130), "Kurz", fontsize=12, fontname="helv")                    # T2: Text länger als die Seite
pg.insert_text((72, 200), "Mitte", fontsize=12, fontname="helv")                   # T3: rechts steht anderer Text
pg.insert_text((300, 200), "RECHTS", fontsize=12, fontname="helv")
pg.insert_text((72, 260), "Mitte", fontsize=12, fontname="helv")                   # T3b: zu lang -> bis RECHTS, dann Umbruch
pg.insert_text((300, 260), "RECHTS", fontsize=12, fontname="helv")
for i, line in enumerate(("Dies ist die erste Zeile eines Absatzes", "und hier folgt die zweite Zeile darunter",
                          "sowie die dritte Zeile des Absatzes")):
    pg.insert_text((72, 330 + i * 14.5), line, fontsize=12, fontname="helv")        # T4: Absatz (mehrzeilig)
pg.insert_text((470, 450), "Rand", fontsize=12, fontname="helv")                    # T5: nahe am rechten Rand
d.save("seite.pdf")
P = os.path.join(_WORK, "seite.pdf")
w.close()
w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1100, 900)
w.show()
assert w.open_file(P)
settle(10)
FACTS = {}


def new_dialog(text):
    def fake(title, mode, **kw):
        FACTS["mode"] = mode
        segs = [[text, False, False, 0]]
        return {"segs": segs, "text": text, "size": kw.get("size", 12), "font": kw["font_spec"],
                "color": tuple(int(kw["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)) if kw.get("color") else (0, 0, 0),
                "align": 0, "deleted": False}
    return fake


def boxes():
    return [o.box for o in w.objects(0) if o.kind == "box" and o.box.data["kind"] == "text"]


def box_at(x, y):
    for b in boxes():
        if b.rect.x0 - 6 <= x <= b.rect.x1 + 6 and b.rect.y0 - 6 <= y <= b.rect.y1 + 6:
            return b
    return None


def edit_at(x, y, text):
    blk = w.block_at(0, fz.Point(x, y))
    w._text_dialog = new_dialog(text)
    w.edit_text_at(0, fz.Point(x, y))
    settle(10)
    return blk, box_at(x + 2, y + 2)


def one_line(b):
    return b is not None and b.rect.height < 30                                       # 12 pt: eine Zeile ≈ 21 pt


# T1
blk, b = edit_at(76, 96, "Kurz und plötzlich deutlich länger als vorher geschrieben")
check("Einzeilig länger: bleibt EINE Zeile (Feld %.0f pt breit, Höhe %.0f)" % (b.rect.width if b else 0, b.rect.height if b else 0),
      one_line(b) and b.rect.width > 200, b.rect if b else None)
check("Einzeilig länger: Feld bleibt links an der alten Stelle und innerhalb der Seite", b and abs(b.rect.x0 - 69) <= 2 and b.rect.x1 <= 595, b.rect if b else None)
# T2
blk, b = edit_at(76, 126, "Sehr lang " * 30)
check("Länger als die Seite: Feld reicht höchstens bis zum Seitenrand (x1 %.0f)" % (b.rect.x1 if b else 0),
      b is not None and b.rect.x1 <= 595 - 4 and b.rect.x1 >= 595 - 40, b.rect if b else None)
check("Länger als die Seite: erst dann Umbruch (%d pt hoch)" % (b.rect.height if b else 0), b is not None and b.rect.height >= 30)
# T3 kurz genug bis zum nächsten Inhalt
blk, b = edit_at(76, 196, "Mitte etwas länger")
check("Nächster Inhalt rechts: passt der Text davor, bleibt es eine Zeile", one_line(b) and b.rect.x1 <= 300 - 2, b.rect if b else None)
# T3b zu lang bis zum nächsten Inhalt
blk, b = edit_at(76, 256, "Mitte viel länger als bis zum Wort RECHTS Platz ist, deshalb Umbruch")
check("Nächster Inhalt rechts: Feld endet vor «RECHTS» (x1 %.0f < 300)" % (b.rect.x1 if b else 0), b is not None and b.rect.x1 <= 300 - 2, b.rect if b else None)
check("Nächster Inhalt rechts: erst dann Umbruch", b is not None and b.rect.height >= 30, b.rect if b else None)
# T4 mehrzeiliger Absatz behält seine Breite
blk = w.block_at(0, fz.Point(80, 326))
orig_w = blk["rect"].width if blk else 0
blk, b = edit_at(80, 326, "Dies ist die erste Zeile eines Absatzes, die jetzt deutlich länger geworden ist als vorher\n"
                          "und hier folgt die zweite Zeile darunter\nsowie die dritte Zeile des Absatzes")
check("Mehrzeiliger Absatz: Breite bleibt (%.0f -> %.0f pt)" % (orig_w, b.rect.width if b else 0),
      b is not None and orig_w > 100 and b.rect.width <= orig_w * 1.05 + 12, (orig_w, b.rect if b else None))
check("Mehrzeiliger Absatz: längere Zeile wird umbrochen (mehr als 3 Zeilen)", b is not None and b.rect.height > 3 * 15 + 6, b.rect if b else None)
# T5 nahe am Seitenrand: wächst nur bis zum Rand
blk, b = edit_at(473, 446, "Rand mit sehr viel zusätzlichem Text")
check("Nahe am Rand: Feld bleibt auf der Seite (x1 %.0f)" % (b.rect.x1 if b else 0), b is not None and b.rect.x1 <= 595 - 4, b.rect if b else None)
# T6 bestehendes Textfeld (Doppelklick) – einzeilig wächst ebenfalls mit
b1 = box_at(76, 96)
w._text_dialog = new_dialog("Kurz und plötzlich deutlich länger als vorher geschrieben, und noch ein Stück weiter")
w.edit_box(0, b1)
settle(10)
b1n = box_at(76, 96)
check("Textfeld erneut bearbeiten: einzeiliger Text wächst weiter (%.0f -> %.0f pt)" % (b1.rect.width, b1n.rect.width if b1n else 0),
      b1n is not None and one_line(b1n) and b1n.rect.width > b1.rect.width + 20 and b1n.rect.x1 <= 595, b1n.rect if b1n else None)
# T7 gleicher Text: Breite ändert sich nicht
b2 = box_at(76, 96)
w._text_dialog = new_dialog("Kurz und plötzlich deutlich länger als vorher geschrieben, und noch ein Stück weiter")
w.edit_box(0, b2)
settle(10)
b2n = box_at(76, 96)
check("Gleicher Text: Feldbreite bleibt (%.1f -> %.1f pt)" % (b2.rect.width, b2n.rect.width if b2n else 0),
      b2n is not None and abs(b2n.rect.width - b2.rect.width) <= 1.5, b2n.rect if b2n else None)
# T8 Rückgängig
w.undo()
settle(6)
check("Rückgängig stellt die vorige Breite her", box_at(76, 96) is not None and abs(box_at(76, 96).rect.width - b2.rect.width) <= 1.5)

for win in list(pe.OPEN_WINDOWS):
    win.modified = False
    try:
        win.svc.shutdown()
    except Exception:
        pass
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
