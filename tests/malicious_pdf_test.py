# -*- coding: utf-8 -*-
"""
2.1.1 – Kontrollierte, absichtlich fehlerhafte/manipulierte PDFs gegen den ECHTEN, isolierten PDF-Dienst
(Auftrag Phase 6). Keine echte Schadsoftware: nur Strukturen, die Parser, Prüfungen und Grenzen belasten.

Für jede Datei: öffnen, erste Seite darstellen, Seiteninformation (Textblöcke), aktive Inhalte, speichern.
Erwartet: entweder sauber verarbeitet oder sauber abgelehnt (Fehlermeldung) – der Dienst stürzt nicht ab,
hängt nicht (Zeitgrenze) und bleibt für die nächste Datei benutzbar. Danach: alle Sandbox-Prüfungen weiterhin
bestanden (die Datei konnte nichts an der Isolation ändern).

Zusätzlich (ohne Dienst): aktive Inhalte in Ketten (/Next als Wörterbuch, Array, Verweis, verschachtelt) werden
erkannt und beim Bereinigen vollständig entfernt (Befund 2.1.1).
Aufruf: python tests/malicious_pdf_test.py
"""
import os
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-malicious-")
ts.allow_dev_engine()
fz = ts.engine()
import client  # noqa: E402
import engine  # noqa: E402
import protocol  # noqa: E402
import sandbox  # noqa: E402


def raw_pdf(objs, root=1, trailer_extra=""):
    """Minimale PDF aus Objekttexten {nr: text|bytes} – mit korrekter xref-Tabelle (soweit möglich)."""
    out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offs = {}
    for n in sorted(objs):
        offs[n] = len(out)
        body = objs[n] if isinstance(objs[n], bytes) else objs[n].encode("latin-1")
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    size = max(objs) + 1
    out += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for n in range(1, size):
        out += (b"%010d 00000 n \n" % offs[n]) if n in offs else b"0000000000 65535 f \n"
    out += b"trailer\n<< /Size %d /Root %d 0 R %s >>\nstartxref\n%d\n%%%%EOF\n" % (size, root,
                                                                                trailer_extra.encode(), xref)
    return bytes(out)


def page_objs(content=b"BT /F1 12 Tf 72 720 Td (Hallo) Tj ET", extra_page="", extra_cat="", res=None):
    res = res or "<< /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >>"
    return {1: "<< /Type /Catalog /Pages 2 0 R %s >>" % extra_cat,
            2: "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            3: "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources %s /Contents 4 0 R %s >>"
               % (res, extra_page),
            4: b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream"}


def stream_obj(data, filt=""):
    return b"<< /Length %d %s >>\nstream\n" % (len(data), filt.encode()) + data + b"\nendstream"


CASES = {}
# Defekte Objektverweise
o = page_objs(extra_page="/Annots [99 0 R 3 0 R 4 0 R]")
o[2] = "<< /Type /Pages /Kids [3 0 R 77 0 R] /Count 5 >>"
CASES["defekte Verweise (fehlende Objekte, falsche Seitenzahl)"] = raw_pdf(o)
# Rekursive Strukturen
o = page_objs()
o[2] = "<< /Type /Pages /Kids [3 0 R 2 0 R] /Count 2 >>"                       # Seitenbaum zeigt auf sich selbst
o[5] = "<< /Next 6 0 R /S /GoTo /D [3 0 R /Fit] >>"
o[6] = "<< /Next 5 0 R /S /GoTo /D [3 0 R /Fit] >>"                             # Aktionskette im Kreis
o[1] = "<< /Type /Catalog /Pages 2 0 R /OpenAction 5 0 R /Outlines 7 0 R >>"
o[7] = "<< /First 8 0 R /Last 8 0 R >>"
o[8] = "<< /Title (Schleife) /Parent 7 0 R /Next 8 0 R /Prev 8 0 R /Dest [3 0 R /Fit] >>"
CASES["rekursive Strukturen (Seitenbaum, Aktionen, Lesezeichen im Kreis)"] = raw_pdf(o)
# Dekompressionsbombe: 200 MB Nullen, ~200 KB komprimiert, als Seiteninhalt UND als unbenutzter Strom
bomb = zlib.compress(b"\0" * (200 * 1024 * 1024), 9)
o = page_objs()
o[4] = stream_obj(bomb, "/Filter /FlateDecode")
o[5] = stream_obj(bomb, "/Filter /FlateDecode")
CASES["Dekompressionsbombe (200 MB aus %d KB)" % (len(bomb) // 1024)] = raw_pdf(o)
# Überlange Inhalte
o = page_objs(content=b"BT /F1 12 Tf 72 720 Td (" + b"A" * 2_000_000 + b") Tj ET")
o[1] = "<< /Type /Catalog /Pages 2 0 R /Title (" + "T" * 200_000 + ") >>"
CASES["überlange Inhalte (2 MB Zeichenkette, 200 KB Titel)"] = raw_pdf(o)
# Manipulierte Schrift: eingebettete «TrueType» aus Zufallsbytes und unsinnigen Massen
o = page_objs(res="<< /Font << /F1 9 0 R >> >>")
o[9] = ("<< /Type /Font /Subtype /TrueType /BaseFont /../../../etc/passwd /FirstChar 0 /LastChar 65535 "
        "/Widths [1e30 -1e30] /FontDescriptor 10 0 R >>")
o[10] = ("<< /Type /FontDescriptor /FontName /../../x /Flags 4 /FontBBox [0 0 1e9 1e9] /ItalicAngle 0 "
         "/Ascent 1e9 /Descent -1e9 /CapHeight 0 /StemV 0 /FontFile2 11 0 R >>")
o[11] = stream_obj(os.urandom(40_000) + b"\0\1\0\0" * 100)
CASES["manipulierte Schrift (Zufallsbytes, Pfad im Namen, riesige Masse)"] = raw_pdf(o)
# Eingebettete Datei (mit Pfad im Namen) + verschachtelte PDF als Anhang
inner = raw_pdf(page_objs(extra_cat="/OpenAction << /S /JavaScript /JS (app.alert(1)) >>"))
o = page_objs(extra_cat="/Names << /EmbeddedFiles << /Names [(../../evil.pdf) 12 0 R] >> >>")
o[12] = "<< /Type /Filespec /F (../../evil.pdf) /UF (..\\\\..\\\\evil.pdf) /EF << /F 13 0 R >> >>"
o[13] = stream_obj(inner, "/Type /EmbeddedFile")
CASES["eingebettete Datei (Pfad im Namen) mit verschachtelter PDF samt JavaScript"] = raw_pdf(o)
# Doppelte Wörterbuch-Schlüssel
o = page_objs()
o[3] = ("<< /Type /Page /Type /Pages /Parent 2 0 R /MediaBox [0 0 612 792] /MediaBox [0 0 1e9 1e9] "
        "/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> "
        "/Contents 4 0 R /Contents 99 0 R >>")
CASES["doppelte Wörterbuch-Schlüssel (widersprüchlich)"] = raw_pdf(o)
# Manipulierte Filterketten
o = page_objs()
o[4] = stream_obj(b"x" * 1000, "/Filter [/FlateDecode /LZWDecode /ASCII85Decode /RunLengthDecode /FlateDecode "
                             "/DCTDecode /JBIG2Decode /JPXDecode /Crypt] /DecodeParms [<< /Predictor 15 /Columns "
                             "100000000 /Colors 1000 /BitsPerComponent 64 >>]")
o[5] = stream_obj(b"\xff" * 500, "/Filter " + "/FlateDecode " * 500)
CASES["manipulierte Filterketten (ungültig, 500 Stufen)"] = raw_pdf(o)
# Fehlerhafte Bilder
o = page_objs(content=b"q 100 0 0 100 10 10 cm /Im1 Do Q q 100 0 0 100 200 10 cm /Im2 Do Q",
              res="<< /XObject << /Im1 14 0 R /Im2 15 0 R >> >>")
o[14] = stream_obj(b"\0" * 10, "/Type /XObject /Subtype /Image /Width 100000 /Height 100000 /ColorSpace /DeviceRGB "
                               "/BitsPerComponent 8")
o[15] = stream_obj(b"\xff\xd8\xff\xe0" + os.urandom(3000), "/Type /XObject /Subtype /Image /Width 640 /Height 480 "
                                                          "/ColorSpace /DeviceCMYK /BitsPerComponent 8 /Filter /DCTDecode")
CASES["fehlerhafte Bilder (10 Mrd. Pixel angegeben, kaputtes JPEG)"] = raw_pdf(o)
# Aktive Aktionen aller Arten, verkettet
o = page_objs(extra_page="/AA << /O << /S /JavaScript /JS (a) /Next [<< /S /Launch /F (calc.exe) >> 16 0 R] >> >> "
                         "/Annots [17 0 R]",
              extra_cat="/OpenAction << /S /GoTo /D [3 0 R /Fit] /Next << /S /SubmitForm /F (https://example.invalid) "
                        "/Next << /S /ImportData /F (x.fdf) >> >> >> /Names << /JavaScript << /Names [(x) 18 0 R] >> >> "
                        "/AcroForm << /Fields [] /XFA 19 0 R >>")
o[16] = "<< /S /GoToR /F (other.pdf) /D [0 /Fit] /Next << /S /RichMediaExecute >> >>"
o[17] = ("<< /Type /Annot /Subtype /Link /Rect [0 0 100 100] /A << /S /GoTo /D [3 0 R /Fit] /Next << /S /URI "
         "/URI (https://example.invalid) /Next << /S /JavaScript /JS (b) >> >> >> >>")
o[18] = "<< /S /JavaScript /JS (c) >>"
o[19] = stream_obj(b"<xdp:xdp><script>app.alert(1)</script></xdp:xdp>")
CASES["aktive Aktionen (OpenAction, AA, JS, Launch, URI, SubmitForm, ImportData, GoToR, RichMedia, XFA, /Next)"] = \
    raw_pdf(o)
# Extrem viele Textfragmente
frag = b"BT /F1 2 Tf " + b"".join(b"1 0 0 1 %d %d Tm (x) Tj " % ((i % 300) * 2, (i // 300) * 3 % 790)
                                  for i in range(60_000)) + b"ET"
CASES["extrem viele Textfragmente (60 000)"] = raw_pdf(page_objs(content=frag))
# Manipulierte Formularfelder
o = page_objs(extra_page="/Annots [20 0 R 21 0 R]",
              extra_cat="/AcroForm << /Fields [20 0 R 21 0 R 20 0 R] /NeedAppearances true /DA (/F1 1e9 Tf) >>")
o[20] = ("<< /Type /Annot /Subtype /Widget /FT /Tx /T (" + "f" * 5000 + ") /V (" + "v" * 100_000 + ") "
         "/Rect [0 0 1e9 1e9] /MaxLen -5 /Kids [20 0 R] /Parent 20 0 R /AA << /K << /S /JavaScript /JS (k) >> >> >>")
o[21] = "<< /Type /Annot /Subtype /Widget /FT /Ch /T (c) /Opt [1 2 3 [4 5] << /x 1 >>] /V 99 0 R /Rect [0 0 10 10] >>"
CASES["manipulierte Formularfelder (Selbstverweise, riesige Werte, Skripte)"] = raw_pdf(o)
# Kein PDF / abgeschnitten
CASES["abgeschnittene Datei"] = raw_pdf(page_objs())[:300]
CASES["keine PDF (Zufallsbytes mit PDF-Kopf)"] = b"%PDF-1.7\n" + os.urandom(50_000)

# ----------------------------------------------------------------------------------------------------------
# ab 2.1.2 (Phase 3): Ressourcenerschöpfung durch Seiteninhalt
# a) übermässig komplexe Vektorgrafik: 500 000 Pfadsegmente in einem Strich
CASES["komplexe Vektorgrafik (500 000 Pfadsegmente)"] = raw_pdf(page_objs(
    content=b"0.1 w 10 10 m\n" + b"".join(b"%d %d l\n" % (10 + i % 500, 10 + (i * 7) % 700) for i in range(500_000))
    + b"S"))
# b) tief verschachtelte Form-XObjects (3000 Ebenen) und ein Kreis
o = page_objs(content=b"/X Do", res="<< /XObject << /X 100 0 R >> >>")
for k in range(100, 3100):
    o[k] = stream_obj(b"/X Do", "/Type /XObject /Subtype /Form /BBox [0 0 612 792] "
                      "/Resources << /XObject << /X %d 0 R >> >>" % (k + 1))
o[3100] = stream_obj(b"/X Do", "/Type /XObject /Subtype /Form /BBox [0 0 612 792] "
                     "/Resources << /XObject << /X 100 0 R >> >>")                   # schliesst den Kreis
CASES["3000 verschachtelte Form-XObjects im Kreis"] = raw_pdf(o)
# c) sehr viele Schriften im Ressourcenwörterbuch
fonts = " ".join("/F%d << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>" % i for i in range(5000))
CASES["5000 Schriften"] = raw_pdf(page_objs(
    content=b"".join(b"BT /F%d 8 Tf 10 %d Td (x) Tj ET\n" % (i, 780 - i % 700) for i in range(0, 5000, 5)),
    res="<< /Font << %s >> >>" % fonts))
# d) sehr viele Bildverwendungen (20 000 Namen, ein kleines Bild)
o = page_objs(content=b"".join(b"q 1 0 0 1 %d %d cm 5 0 0 5 0 0 cm /I%d Do Q\n" % (i % 600, i % 780, i)
                               for i in range(20_000)),
              res="<< /XObject << %s >> >>" % " ".join("/I%d 9 0 R" % i for i in range(20_000)))
o[9] = stream_obj(b"\x00\xff\x00", "/Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceRGB "
                  "/BitsPerComponent 8")
CASES["20 000 Bildverwendungen"] = raw_pdf(o)
# e) Grafikzustand und Operanden: 1 Mio. «q» ohne «Q» und 200 000 verschachtelte Arrays
CASES["1 Mio. q-Operatoren und 200 000 verschachtelte Arrays"] = raw_pdf(page_objs(
    content=b"q\n" * 1_000_000 + b"[" * 200_000 + b"] " * 200_000 + b"BT /F1 12 Tf 72 720 Td (Hallo) Tj ET"))

# ----------------------------------------------------------------------------------------------------------
print("\n== A: Aktions-Ketten (ohne Dienst) ==")
d = fz.open("pdf", CASES["aktive Aktionen (OpenAction, AA, JS, Launch, URI, SubmitForm, ImportData, GoToR, RichMedia, "
                         "XFA, /Next)"])
ac = engine.active_content(d)
for k in ("JavaScript", "Programmstart (Launch)", "Formular-Übermittlung", "Daten-Import", "Sprung in andere Datei",
          "RichMedia", engine.XFA_FORM, "Dokument-JavaScript"):
    check("erkannt: %s" % k, ac.get(k, 0) >= 1, ac)
engine.remove_active_content(d)
raw = d.tobytes(garbage=3)
left = [k for k in (b"/JavaScript", b"/Launch", b"/SubmitForm", b"/ImportData", b"/GoToR", b"/RichMediaExecute",
                    b"/XFA", b"/OpenAction", b"/AA") if k in raw]
check("nach dem Bereinigen keine aktiven Inhalte mehr in der Datei (auch nicht in /Next-Ketten)", not left, left)
check("Bereinigte Datei meldet keine aktiven Inhalte mehr", not {k: v for k, v in engine.active_content(
    fz.open("pdf", raw)).items() if k != "Webadresse (Link)"}, engine.active_content(fz.open("pdf", raw)))

# ----------------------------------------------------------------------------------------------------------
print("\n== B: echter Dienst ==")
svc = client.ServiceClient()
svc.start()
results = {}
for name, data in CASES.items():
    t0 = time.time()
    steps = []
    try:
        r = svc.call("open", payload=data, password="")
        res = r[0] if isinstance(r, tuple) else r
        steps.append("open:%s" % (res.get("status", "ok") if isinstance(res, dict) else "ok"))
        if isinstance(res, dict) and res.get("status", "ok") == "ok":
            for op, args in (("render", dict(pno=0, scale=0.5, annots=True, invert=False, max_pixels=4_000_000)),
                             ("page_info", dict(pno=0)), ("active_content", {}),
                             ("export", dict(garbage=3, deflate=True, clean=True))):
                try:
                    svc.call(op, **args)
                    steps.append(op)
                except client.ServiceCrashed:
                    raise
                except client.ServiceError as ex:
                    steps.append("%s:abgelehnt(%s)" % (op, str(ex)[:40]))
    except client.ServiceCrashed as ex:
        steps.append("ABSTURZ %s" % ex)
        svc = client.ServiceClient()
        svc.start()
    except client.ServiceError as ex:
        steps.append("abgelehnt: %s" % str(ex)[:60])
    dt = time.time() - t0
    results[name] = (steps, dt)
    check("%s: kein Absturz, kein Hängen (%.1f s)" % (name, dt),
          not any(s.startswith("ABSTURZ") for s in steps) and dt < 180, steps)
    if any(s.startswith("open:ok") for s in steps):
        check("%s: Seiteninformation liefert eine gültige Antwort" % name, "page_info" in steps, steps)
ok_after = svc.call("open", payload=raw_pdf(page_objs()), password="")
check("Dienst danach weiter benutzbar (normale PDF öffnet)", ok_after is not None)
inner = svc.sandbox_report["checks"]
check("Sandbox-Prüfungen von innen bestanden (Stand der Begrüssung)", all(o for _n, o, _d in inner))
svc.shutdown()
svc2 = client.ServiceClient()
svc2.start()
check("neuer Dienst nach der Testreihe: alle Prüfungen von innen bestanden",
      all(o for _n, o, _d in svc2.sandbox_report["checks"]), [c for c in svc2.sandbox_report["checks"] if not c[1]])
svc2.shutdown()
sys.exit(ts.finish(_WORK))
