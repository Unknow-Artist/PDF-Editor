# -*- coding: utf-8 -*-
"""
2.1.0 – Text (Rückmeldung vom 21.12.2026):
  T1  Tabulatoren bleiben erhalten (Tabstopps statt zusammengeschobener Leerzeichen)
  T2  Bestehenden Text bearbeiten: Spalten/Tabulatoren des Originals bleiben an ihrer Stelle
  T3  Bestehenden Text bearbeiten: Schrift (inkl. Fett/Kursiv) und Format des Originals werden übernommen
  T4  Direkteingabe «T+ Text»: ganzer Text sichtbar («1000» nicht «000»), sauberer gepunkteter Rahmen
  T5  Leere Textfelder verschwinden beim Klick daneben
Nur selbst erzeugte Test-PDFs. Aufruf: python tests/v210_text_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-v210text-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
import pdf_editor as pe  # noqa: E402
import dialogs  # noqa: E402
import fonts  # noqa: E402
fz = ts.engine()                     # Prüfstand: Dienst-Module als Einheiten
import textengine as te  # noqa: E402
import textblocks as tb  # noqa: E402
import boxes as bx  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
ts.quiet_messageboxes()


def settle(n=5):
    for _ in range(n):
        QTest.qWait(20)
        app.processEvents()


def xs(items):
    return {it[3]: round(it[1], 2) for it in items if it[0] == "t"}


# ==========================================================================================================
print("\n== T1: Tabulatoren im Satz ==")
check("Tabstopp-Abstand Oberfläche = Dienst (Vorschau wie PDF)", fonts.TAB_EM == te.TAB_EM, (fonts.TAB_EM, te.TAB_EM))
segs = [["34'000'001\t23\t500\t39\tR\t39\t47", False, False, 0]]
items, w, h = te.layout_rich(segs, {"family": "sans"}, 12)
pos = [round(it[1], 2) for it in items]
step = te.TAB_EM * 12
check("Ohne Umbruch: jedes Stück steht auf einem Tabstopp (36 pt-Raster)",
      pos[0] == 0 and all(abs(p - round(p / step) * step) < 0.01 for p in pos[1:]) and len(set(pos)) == 7, pos)
check("Keine Tabulatorzeichen im gezeichneten Text", all("\t" not in it[3] for it in items))
sp = te.layout_rich([["34'000'001 23 500 39", False, False, 0]], {"family": "sans"}, 12)[1]
check("Mit Tabulatoren deutlich breiter als mit Leerzeichen (nicht zusammengeschoben)", w > sp + 3 * 12, (w, sp))
items2, w2, _ = te.layout_rich(segs, {"family": "sans"}, 12, width=500)
check("Mit Umbruch (Feldbreite 500): gleiche Lage wie ohne Umbruch",
      [round(it[1], 2) for it in items2] == pos, [round(it[1], 2) for it in items2])
lines = te.wrap_rich(segs, {"family": "sans"}, 12, width=120)
check("Schmales Feld: Umbruch zwischen den Spalten, keine leere Zeile", len(lines) > 1
      and all(any(p[0].strip() for p in ln) for ln in lines), len(lines))
it3 = te.layout_rich([["\tEingerückt", False, False, 0]], {"family": "sans"}, 12, width=300)[0]
check("Tab am Absatzanfang = Einzug (bleibt auch mit Umbruch)", it3 and abs(it3[0][1] - step) < 0.01,
      [it[1] for it in it3])
it4 = te.layout_rich([["A\tB\tC", False, False, 0]], {"family": "sans"}, 12, tabs=[100, 250])[0]
check("Eigene Tabstopps werden verwendet", xs(it4) == {"A": 0, "B": 100, "C": 250}, xs(it4))
it5 = te.layout_rich([["A\tB\tC", True, False, 0]], {"family": "sans"}, 12, align=2, width=400)[0]
check("Rechtsbündig mit Tabulatoren: letztes Stück endet am rechten Rand",
      abs(it5[-1][1] + te.fontset({"family": "sans"}, True).width("C", 12) - 400) < 0.05, xs(it5))
d = fz.open()
pg = d.new_page()
data = {"v": 1, "kind": "text", "segs": segs, "font": {"family": "sans"}, "size": 12, "color": [0, 0, 1],
        "align": 0, "wrap": False, "prect": [0, 0, 0, 0]}
bx.create(d, 0, (72, 100), data)
words = d[0].get_text("words")
wx = {w_[4]: w_[0] for w_ in words}
exp = [72 + bx.PAD + p_ for p_ in pos]
got = sorted(w_[0] for w_ in words)
check("Im PDF: jedes Stück an seinem Tabstopp (7 getrennte Wörter, nicht zusammengeschoben)",
      len(got) == 7 and all(abs(a_ - b_) < 1.0 for a_, b_ in zip(got, exp)), (got, exp))
cd = bx.clean_data(dict(data, tabs=[50, "x", 30, 30, -5, 1e9]))
check("Tabstopps in Felddaten werden geprüft (Zahlen, begrenzt, sortiert, ohne Doppelte)",
      cd is not None and cd["tabs"] == [0.5, 30.0, 50.0, 10000.0], cd and cd.get("tabs"))

# ==========================================================================================================
print("\n== T2/T3: bestehenden Text bearbeiten ==")
dv = fonts.families().get("dejavusans")
src = os.path.join(_WORK, "Dokumente")
os.makedirs(src)
d = fz.open()
pg = d.new_page()
font_reg = dv.get((False, False)) if dv else None
font_bold = dv.get((True, False)) if dv else None
if font_reg and font_bold:
    pg.insert_font(fontname="DVS", fontfile=font_reg)
    pg.insert_font(fontname="DVSB", fontfile=font_bold)
    fn, fnb = "DVS", "DVSB"
else:
    fn, fnb = "helv", "hebo"
cols = [72, 160, 190, 225]       # Abstände 1–2 Geviert: gleicher Absatz, aber deutlich mehr als ein Leerzeichen
for k, t in enumerate(["34'000'001", "23", "500", "39"]):
    pg.insert_text((cols[k], 150), t, fontname=fn if k else fnb, fontsize=12, color=(0, 0, 1))
pg.insert_text((72, 300), "Ganz normaler Fliesstext in einer Zeile.", fontname=fn, fontsize=11)
p_pdf = os.path.join(src, "spalten.pdf")
d.save(p_pdf)

pd = fz.open("pdf", open(p_pdf, "rb").read())      # aus dem Speicher: Windows sperrt sonst das Ersetzen der Datei
blocks = tb.group_blocks(pd[0].get_text("dict", flags=fz.TEXTFLAGS_DICT & ~fz.TEXT_PRESERVE_IMAGES))
blk = next((b for b in blocks if "500" in "".join(s["text"] for s in b["spans"])), None)
info = tb.extract_block(blk) if blk else None
txt = fonts.segs_text(info["segs"]) if info else ""
check("Spalten im Original -> Tabulatoren (nicht ein Leerzeichen)", txt == "34'000'001\t23\t500\t39", repr(txt))
check("Tabstopps an den ursprünglichen Stellen", info and [round(t) for t in info["tabs"]] ==
      [round(c - cols[0]) for c in cols[1:]], info and info["tabs"])
blk2 = next((b for b in blocks if "Fliesstext" in "".join(s["text"] for s in b["spans"])), None)
info2 = tb.extract_block(blk2) if blk2 else None
check("Normaler Fliesstext bleibt ohne Tabulator", info2 and "\t" not in fonts.segs_text(info2["segs"])
      and not info2["tabs"], info2 and fonts.segs_text(info2["segs"]))

spec = fonts.match_pdf_font("ABCDEF+DejaVuSans-Bold")
if dv:
    check("Schriftname aus der PDF -> gleiche installierte Schrift mit Fett/Kursiv-Dateien",
          spec.get("path") == dv[(False, False)] and spec.get("variants", {}).get("b") == dv.get((True, False)),
          spec)
else:
    ts.skip("Schriftzuordnung DejaVu", "DejaVu Sans ist hier nicht installiert")
check("Arial/Helvetica -> Standardfamilie «Serifenlos» (echtes Fett/Kursiv)",
      fonts.match_pdf_font("ABCDEF+Arial-BoldMT") == {"family": "sans"}
      and fonts.match_pdf_font("Helvetica-Oblique") == {"family": "sans"}, fonts.match_pdf_font("Arial-BoldMT"))
check("Times New Roman PS MT -> Serif", fonts.match_pdf_font("TimesNewRomanPSMT") == {"family": "serif"})
check("Unbekannte Schrift -> ähnliche Standardfamilie (Ersatz)",
      fonts.match_pdf_font("XYZQWE+GanzUnbekannt", "mono") == {"family": "mono"})
check("Stilnamen werden erkannt (Subset-Präfix, MT/PS, Bold/Italic)",
      fonts._style_split("ABCDEF+Calibri-BoldItalic") == ("calibri", True, True)
      and fonts._style_split("Calibri Bold Italic (TrueType)") == ("calibri", True, True))

w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1100, 900)
w.show()
check("Test-PDF geöffnet", w.open_file(p_pdf))
settle(10)
seen = {}


def fake_dialog(title, mode, **kw):
    seen.update(kw)
    segs_ = kw.get("segs") or []
    return {"segs": segs_, "text": fonts.segs_text(segs_), "size": kw.get("size", 12), "font": kw["font_spec"],
            "color": tuple(int(kw["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)) if kw.get("color") else (0, 0, 0),
            "align": 0, "deleted": False}


w._text_dialog = fake_dialog
w.edit_text_at(0, fz.Point(195, 146))
settle(10)
if dv:
    check("Bearbeiten-Dialog bekommt die Schrift des Originals (nicht nur «Serifenlos»)",
          seen.get("font_spec", {}).get("path") == dv[(False, False)], seen.get("font_spec"))
check("Grösse und Farbe des Originals im Dialog", abs(seen.get("size", 0) - 12) < 0.2
      and (seen.get("color") or "").lower() == "#0000ff", (seen.get("size"), seen.get("color")))
boxes = [o for o in w.objects(0) if o.kind == "box" and o.box.data["kind"] == "text"]
bd = boxes[0].box.data if boxes else {}
check("Geändertes Textfeld: Text mit Tabulatoren, eigene Tabstopps gespeichert",
      fonts.segs_text(bd.get("segs", [])) == "34'000'001\t23\t500\t39" and len(bd.get("tabs", [])) == 3, bd.get("tabs"))
if dv:
    check("Geändertes Textfeld: installierte Schrift inkl. Fett-Datei", bd.get("font", {}).get("path") ==
          dv[(False, False)] and bd["font"].get("variants", {}).get("b") == dv.get((True, False)), bd.get("font"))
check("Erstes Stück bleibt fett (Format übernommen)", bd.get("segs") and bd["segs"][0][1] is True, bd.get("segs"))
check("Speichern", w.save())
if True:
    rd = fz.open(p_pdf)
    ww = {x[4]: x[0] for x in rd[0].get_text("words")}
    check("Nach dem Bearbeiten: Spalten stehen wieder an ihrer Stelle (±1.5 pt)",
          all(k in ww for k in ("23", "500", "39")) and abs(ww["23"] - cols[1]) < 1.5
          and abs(ww["500"] - cols[2]) < 1.5 and abs(ww["39"] - cols[3]) < 1.5, ww)
    spans = [sp_ for bl in rd[0].get_text("dict")["blocks"] for ln in bl.get("lines", []) for sp_ in ln["spans"]
             if sp_["text"].strip() and 140 < sp_["origin"][1] < 160]
    fmap = {sp_["text"].strip(): sp_["font"].replace(" ", "") for sp_ in spans}
    if dv:
        check("Im PDF: geänderter Text in der Original-Schrift (DejaVu Sans, erstes Stück fett)",
              "Bold" in fmap.get("34'000'001", "") and "DejaVuSans" in fmap.get("34'000'001", "")
              and fmap.get("500", "").startswith("DejaVuSans") and "Bold" not in fmap.get("500", ""), fmap)

# ==========================================================================================================
print("\n== T6: Seitentext direkt unter einem eigenen Textfeld (Windows-VM 22.12.2026) ==")
d6 = fz.open()
pg6 = d6.new_page()
bx.create(d6, 0, (69, 82), {"v": 1, "kind": "text", "segs": [["Testdokument Seite 1\nGEAENDERT", False, False, 0]],
                            "font": {"family": "sans"}, "size": 14, "color": [0, 0, 0], "align": 0, "wrap": False,
                            "prect": [0, 0, 0, 0]})
d6[0].insert_text((72, 140), "Zeile zwei mit Umlauten: aeoeue und Zahlen 12345.", fontname="helv", fontsize=11)
p6 = os.path.join(src, "unter-feld.pdf")
d6.save(p6)
own6 = [b.rect for b in bx.list_boxes(fz.open(p6), 0) if b.data and b.data["kind"] != "image"]
g6 = tb.group_blocks(fz.open(p6)[0].get_text("dict", flags=fz.TEXTFLAGS_DICT & ~fz.TEXT_PRESERVE_IMAGES), own6)
check("Gruppierung: Text des eigenen Feldes wird nicht mit dem Seitentext darunter verschmolzen",
      len(g6) == 1 and "".join(s_["text"] for s_ in g6[0]["spans"]).startswith("Zeile zwei")
      and "GEAENDERT" not in "".join(s_["text"] for s_ in g6[0]["spans"]), [len(g6)])
check("Öffnen (Feld über Seitentext)", w.open_file(p6))
settle(10)
b6 = w.block_at(0, fz.Point(300, 136))
check("Seitentext direkt unter dem Textfeld ist bearbeitbar (vorher «kein bearbeitbarer Text»)",
      b6 is not None and fonts.segs_text(b6["info"]["segs"]).startswith("Zeile zwei"),
      b6 and fonts.segs_text(b6["info"]["segs"]))
w.view.select_obj(None)
settle()

# ==========================================================================================================
print("\n== T4: Direkteingabe – alles sichtbar, sauberer Rahmen ==")
v = w.view
w.set_tool(pe.T_ADD)
settle()
for zoom in (1.0, 1.5, 3.0):
    v.set_zoom(zoom)
    settle()
    w.start_inline_text(0, fz.Point(100, 500))
    ed = w.inline_edit
    QTest.keyClicks(ed, "1000")
    settle()
    vis = ed.viewport().width()
    need = ed.document().idealWidth()
    check("Zoom %.1f: «1000» passt ganz ins Feld (kein Verschieben nach links)" % zoom,
          vis >= need + ed.cursorWidth() and ed.horizontalScrollBar().value() == 0, (vis, need))
    QTest.keyClick(ed, Qt.Key_Tab)
    QTest.keyClicks(ed, "23")
    settle()
    check("Zoom %.1f: Tab in der Direkteingabe = Tabulator (Feld bleibt offen, wächst mit)" % zoom,
          w.inline_edit is ed and "\t" in ed.toPlainText() and ed.viewport().width() >= ed.document().idealWidth(),
          repr(ed.toPlainText()))
    check("Zoom %.1f: Tabstopp der Vorschau = PDF-Tabstopp" % zoom,
          abs(ed.tabStopDistance() - fonts.TAB_EM * ed.size * v.zoom) < 0.5, (ed.tabStopDistance(), v.zoom))
    QTest.keyClick(ed, Qt.Key_Escape)
    settle()
ed_ss = pe.InlineTextEdit.__init__.__code__.co_consts
check("Rahmen nicht mehr per Stylesheet «dashed» (unter Windows runde, unsaubere Punkte)",
      not any(isinstance(c, str) and "dashed" in c for c in ed_ss))
w.start_inline_text(0, fz.Point(100, 600))
ed = w.inline_edit
QTest.keyClicks(ed, "Rahmen")
settle()
img = ed.grab().toImage()
wd, ht = img.width(), img.height()
dpr = img.devicePixelRatio() or 1


def blue(x, y):
    c = img.pixelColor(x, y)
    return c.blue() > 180 and c.red() < 90


top = [x for x in range(wd) if blue(x, 0)]
left = [y for y in range(ht) if blue(0, y)]
gaps = {b_ - a_ for a_, b_ in zip(top, top[1:])} | {b_ - a_ for a_, b_ in zip(left, left[1:])}
check("Rahmen: gleichmässige Punkte (überall gleicher Abstand)", len(top) >= 8 and gaps == {pe.InlineTextEdit.DOT_STEP},
      (gaps, len(top)))
check("Rahmen: in allen vier Ecken ein Punkt (keine Rundung, kein Loch)",
      blue(0, 0) and blue(wd - 1, 0) and blue(0, ht - 1) and blue(wd - 1, ht - 1), (wd, ht))
check("Rahmen: zwischen den Punkten kein Blau (keine verschmierten Striche)",
      not any(blue(x, 0) for x in range(1, wd - 1) if x not in top))
QTest.keyClick(ed, Qt.Key_Escape)
settle()

# ==========================================================================================================
print("\n== T5: leere Textfelder ==")


def texts():
    return [fonts.segs_text(o.box.data.get("segs", [])) for o in w.objects(0)
            if o.kind == "box" and o.box.data["kind"] == "text"]


n0 = len(texts())
w.start_inline_text(0, fz.Point(300, 650))
QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, v.mapFromScene(v.pt_to_scene(0, fz.Point(450, 700))))
settle()
check("Direkteingabe leer + Klick daneben: Feld weg, nichts angelegt", w.inline_edit is None and len(texts()) == n0,
      texts())
w.start_inline_text(0, fz.Point(300, 650))
QTest.keyClick(w.inline_edit, Qt.Key_Tab)
QTest.keyClick(w.inline_edit, Qt.Key_Return)
w.finish_inline_text()
settle()
check("Nur Tabulator/Zeilenumbruch: kein Feld", len(texts()) == n0, texts())
# leeres Textfeld (z. B. aus älterer Version) – auswählen, daneben klicken -> gelöscht
r = w.mutate("box_create", pno=0, tl=[300, 650], data={"v": 1, "kind": "text", "segs": [[" \t ", False, False, 0]],
                                                     "font": {"family": "sans"}, "size": 12, "color": [0, 0, 0],
                                                     "align": 0, "wrap": False, "w": 100, "h": 1})
settle()
empt = [o for o in w.objects(0) if o.kind == "box" and o.box.data["kind"] == "text"
        and not fonts.segs_text(o.box.data["segs"]).strip()]
check("Leeres Textfeld vorhanden (Ausgangslage)", r is not None and len(empt) == 1, len(empt))
w.set_tool(pe.T_VIEW)
settle()
if empt:
    v.select_obj(0, empt[0])
    settle()
    check("Ausgewählt bleibt es bestehen", any(o.key == empt[0].key for o in w.objects(0)))
    QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, v.mapFromScene(v.pt_to_scene(0, fz.Point(500, 780))))
    settle(10)
    check("Klick daneben: leeres Textfeld gelöscht", not any(o.key == empt[0].key for o in w.objects(0)),
          [o.key for o in w.objects(0)])
    w.undo()
    settle()
    check("Strg+Z holt es zurück", any(fonts.segs_text(o.box.data.get("segs", [])).strip() == ""
                                       for o in w.objects(0) if o.kind == "box"))
full = next((o for o in w.objects(0) if o.kind == "box" and fonts.segs_text(o.box.data.get("segs", [])).strip()), None)
if full:
    v.select_obj(0, full)
    settle()
    v.select_obj(None)
    settle(10)
    check("Nicht leeres Textfeld bleibt beim Abwählen bestehen", any(o.key == full.key for o in w.objects(0)))

w.close()
sys.exit(ts.finish(_WORK))
