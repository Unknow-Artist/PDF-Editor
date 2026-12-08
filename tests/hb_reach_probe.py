# -*- coding: utf-8 -*-
"""
Messung (ab 2.0.1): Welche Schriftpfade des PDF-Dienstes erreichen HarfBuzz?

Wird von tests/harfbuzz_test.py unter gdb gestartet (Haltepunkte auf den HarfBuzz-Einstiegen der Engine:
fzhb_shape_plan_execute, fzhb_face_create, fzhb_blob_create). Jedes Szenario schreibt vorher/nachher eine
Markierung auf stdout; gdb schreibt bei jedem Treffer «HBHIT <funktion>». Nur selbst erzeugte Testdaten.
Aufruf (ohne gdb nur Funktionsprobe): python -I tests/hb_reach_probe.py <projektordner>
"""
import os
import sys

ROOT = sys.argv[1]
sys.path.insert(0, ROOT)
import pymupdf as fz  # noqa: E402
fz.TOOLS.mupdf_display_errors(False)
fz.TOOLS.mupdf_display_warnings(False)
import engine  # noqa: E402
import fonts  # noqa: E402
import textengine as te  # noqa: E402
import formula as fm  # noqa: E402


def mark(s):
    sys.stdout.write("\n@@ %s\n" % s)
    sys.stdout.flush()


def scenario(name, fn):
    mark("BEGIN " + name)
    try:
        fn()
        res = "ok"
    except Exception as ex:
        res = "Ausnahme %s" % type(ex).__name__
    mark("END %s %s" % (name, res))


FONT = next((p for _n, p in fonts.system_fonts() if p.lower().endswith(".ttf")), None)
FONT_BYTES = open(FONT, "rb").read() if FONT else b""


def pdf_with_embedded_font(n=1, data=None):
    d = fz.open()
    p = d.new_page()
    for i in range(n):
        p.insert_font(fontname="F%d" % i, fontbuffer=data or FONT_BYTES)
        p.insert_text((50, 50 + 12 * (i % 60)), "Schrift %d äöü ﬁ" % i, fontname="F%d" % i, fontsize=10)
    return d.tobytes()


def open_render(data):
    doc, _info = engine.inspect_document(data)
    for p in doc:
        p.get_pixmap(dpi=72)
        p.get_text("dict")


def corrupt(data):
    b = bytearray(data)
    for i in range(200, min(len(b), 20000), 97):
        b[i] ^= 0x5A
    return bytes(b)


def rich_annot_new():
    d = fz.open()
    p = d.new_page()
    p.add_freetext_annot(fz.Rect(50, 50, 300, 150), "<p>Rich <b>Text</b> مرحبا</p>", richtext=True)
    p.get_pixmap(dpi=72)


def rich_annot_untrusted():
    d = fz.open()
    p = d.new_page()
    a = p.add_freetext_annot(fz.Rect(50, 50, 300, 150), "x")
    x = a.xref
    d.xref_set_key(x, "RC", "(<body><p>Fremder Rich Text</p></body>)")
    d.xref_set_key(x, "AP", "null")
    open_render(d.tobytes())


def rich_annot_untrusted_edit():
    """Fremde Rich-Text-Anmerkung, deren Stil auf eine IM DOKUMENT eingebettete Schrift verweist, wird bearbeitet
    (Erscheinungsbild neu erzeugt, wie op_edit_annot)."""
    d = fz.open(stream=pdf_with_embedded_font())
    p = d[0]
    a = p.add_freetext_annot(fz.Rect(50, 200, 300, 300), "x")
    d.xref_set_key(a.xref, "RC", "(<body style=\"font-family:F0\"><p>Fremder Text ﬁ</p></body>)")
    d.xref_set_key(a.xref, "DS", "(font: 12pt F0)")
    d = fz.open(stream=d.tobytes())
    page = d[0]
    a = next(page.annots())
    a.set_info(content="geändert")
    a.update()
    page.get_pixmap(dpi=72)


def user_font():
    te.register_font("/benutzer/schrift.ttf", FONT_BYTES)
    d = fz.open()
    p = d.new_page()
    fs = te.FontSet.from_spec({"path": "/benutzer/schrift.ttf"}) if hasattr(te.FontSet, "from_spec") else None
    p.insert_text((50, 50), "Benutzerschrift", fontsize=12)
    if fs is not None:
        fs.missing("Benutzerschrift äöü")


def formula():
    items, w, h = fm.layout(r"\frac{a^2}{b_1}+\sqrt{x}", {"family": "serif"}, 14)
    d = fz.open()
    p = d.new_page()
    te.render_items(p, (10, 10), items, {"family": "serif"}, (0, 0, 0))


if FONT:
    scenario("eingebettete Schrift (TrueType)", lambda: open_render(pdf_with_embedded_font()))
    scenario("viele eingebettete Schriften (60)", lambda: open_render(pdf_with_embedded_font(60)))
    scenario("beschädigte eingebettete Schrift", lambda: open_render(pdf_with_embedded_font(1, corrupt(FONT_BYTES))))
    scenario("grosse Schrift (Datei 4x)", lambda: open_render(pdf_with_embedded_font(1, FONT_BYTES * 4)))
    scenario("externe/Benutzerschrift (register_font)", user_font)
    scenario("beschädigte Benutzerschrift", lambda: te.register_font("/x/kaputt.ttf", corrupt(FONT_BYTES)))
scenario("Formel (eingebaute Schriften)", formula)
scenario("Rich-Text-Anmerkung neu erzeugt", rich_annot_new)
scenario("Rich-Text-Anmerkung aus fremder PDF ohne Erscheinungsbild", rich_annot_untrusted)
if FONT:
    scenario("fremde Rich-Text-Anmerkung (Stil: Dokumentschrift) bearbeitet", rich_annot_untrusted_edit)
mark("FERTIG")
