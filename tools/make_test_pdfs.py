# -*- coding: utf-8 -*-
"""
Erzeugt harmlose Test-PDFs für die manuellen Tests (Testanleitung 2.0.1, VM).

Alle Dateien werden hier selbst erzeugt – keine fremden oder schädlichen Inhalte. Die «Bombe» ist ein Anhang aus
komprimierten Nullbytes; das «JavaScript» ist ein harmloses app.alert, das der PDF Editor nie ausführt.

Aufruf (Projektordner, Entwicklungsumgebung mit der gehärteten Engine):
    .venv\\Scripts\\python.exe -I tools\\make_test_pdfs.py C:\\Testdaten
"""
import os
import sys
import zlib

import pymupdf as fz

MB = 1024 * 1024
SECRET = "GEHEIMWORT"


def bomb(size):
    c = zlib.compressobj(9)
    chunk = b"\0" * (4 * MB)
    return b"".join([c.compress(chunk) for _ in range(size // len(chunk))] + [c.flush()])


def png(color=(200, 30, 30), w=120, h=80):
    pix = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, w, h), False)
    pix.set_rect(pix.irect, color)
    return pix.tobytes("png")


def base(text="Testseite"):
    d = fz.open()
    p = d.new_page()
    p.insert_text((72, 80), text, fontsize=14)
    p.insert_text((72, 110), "Kunde: Max Muster, Vertrag %s" % SECRET, fontsize=12)
    return d


def save(d, folder, name, **kw):
    path = os.path.join(folder, name)
    d.save(path, garbage=kw.pop("garbage", 1), deflate=True, **kw)
    return path


def main(folder):
    os.makedirs(folder, exist_ok=True)
    made = []

    d = base("01 Normales Dokument")
    d[0].insert_image(fz.Rect(72, 150, 312, 310), stream=png())
    made.append(save(d, folder, "01_normal.pdf"))

    d = base("02 Gleiches Bild auf zwei Seiten")
    x = d[0].insert_image(fz.Rect(72, 150, 312, 310), stream=png())
    d.new_page().insert_image(fz.Rect(72, 150, 312, 310), xref=x)
    made.append(save(d, folder, "02_geteiltes_bild.pdf"))

    d = base("03 Anhang-Bombe (1 GB Nullbytes, komprimiert)")
    d.embfile_add("bombe.txt", b"klein", filename="bombe.txt")
    d = fz.open(stream=d.tobytes())
    ef = [i for i in range(1, d.xref_length()) if d.xref_get_key(i, "Type")[1] == "/EmbeddedFile"][0]
    d.update_stream(ef, bomb(1024 * MB), compress=False)
    d.xref_set_key(ef, "Filter", "/FlateDecode")
    made.append(save(d, folder, "03_anhang_bombe.pdf", garbage=0))

    inner = fz.open()
    inner.new_page().add_file_annot((50, 50), ("Vertrag %s innen" % SECRET).encode(), "innen.txt")
    d = base("04 Eingebettete PDF mit eigenem Dateianhang")
    d.embfile_add("innen.pdf", inner.tobytes(), filename="innen.pdf")
    made.append(save(d, folder, "04_anhang_verschachtelt.pdf"))

    d = base("05 Zugeordnete Datei (/AF) ausserhalb der Anhangliste")
    sx = d.get_new_xref()
    d.update_object(sx, "<</Type/EmbeddedFile>>")
    d.update_stream(sx, ("AF-Inhalt %s" % SECRET).encode())
    fx = d.get_new_xref()
    d.update_object(fx, "<</Type/Filespec/F(af.txt)/UF(af.txt)/EF<</F %d 0 R>>>>" % sx)
    d.xref_set_key(d.pdf_catalog(), "AF", "[%d 0 R]" % fx)
    made.append(save(d, folder, "05_anhang_af.pdf"))

    d = base("06 JavaScript beim Öffnen (harmlos, wird nie ausgeführt)")
    d.xref_set_key(d.pdf_catalog(), "OpenAction", "<</S/JavaScript/JS(app.alert('Test'))>>")
    made.append(save(d, folder, "06_javascript.pdf"))

    d = fz.open()
    for i in range(3500):
        d.new_page(width=200, height=200).insert_text((20, 50), "Seite %d" % (i + 1), fontsize=10)
    made.append(save(d, folder, "07_gross_3500_seiten.pdf"))

    raw = base("08 Beschädigt").tobytes()
    with open(os.path.join(folder, "08_beschaedigt.pdf"), "wb") as f:
        f.write(raw[: len(raw) * 2 // 3])
    made.append(os.path.join(folder, "08_beschaedigt.pdf"))

    d = base("09 Privater Datenstrom mit PNG-Prädiktor")
    data = ("Name: %s " % SECRET).encode() * 40
    cols, rows = 16, []
    for r0 in range(0, len(data), cols):
        rows.append(b"\x00" + data[r0:r0 + cols].ljust(cols, b"\0"))
    px = d.get_new_xref()
    d.update_object(px, "<<>>")
    d.update_stream(px, zlib.compress(b"".join(rows)), compress=False)
    d.xref_set_key(px, "Filter", "/FlateDecode")
    d.xref_set_key(px, "DecodeParms", "<</Predictor 12/Columns %d>>" % cols)
    d.xref_set_key(d.pdf_catalog(), "PrivateDaten", "%d 0 R" % px)
    made.append(save(d, folder, "09_praediktor.pdf"))

    d = base("10 Verschlüsselt (Passwort: test)")
    made.append(save(d, folder, "10_verschluesselt.pdf", encryption=fz.PDF_ENCRYPT_AES_256, user_pw="test",
                     owner_pw="test"))

    d = base("11 Formularfeld")
    w = fz.Widget()
    w.field_name, w.field_type, w.field_value = "Kunde", fz.PDF_WIDGET_TYPE_TEXT, "Max Muster %s" % SECRET
    w.rect = fz.Rect(72, 150, 350, 175)
    d[0].add_widget(w)
    made.append(save(d, folder, "11_formular.pdf"))

    with open(os.path.join(folder, "12_bild_fuer_zwischenablage.png"), "wb") as f:
        f.write(png((30, 90, 200), 400, 200))
    made.append(os.path.join(folder, "12_bild_fuer_zwischenablage.png"))

    with open(os.path.join(folder, "LIESMICH.txt"), "w", encoding="utf-8") as f:
        f.write("Harmlose Testdateien für PDF Editor 2.0.1 (erzeugt mit tools/make_test_pdfs.py).\n"
                "Suchbegriff für Schwärzungstests: %s\n\n%s\n" % (SECRET, "\n".join(os.path.basename(m) for m in made)))
    for m in made:
        print("%-40s %10d Byte" % (os.path.basename(m), os.path.getsize(m)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Aufruf: python -I tools\\make_test_pdfs.py <Zielordner>")
    main(os.path.abspath(sys.argv[1]))
