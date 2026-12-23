import os, sys, re, zlib
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))   # Projektordner
sys.path.insert(0, ROOT); sys.path.insert(0, ROOT + r"\tests")
import testsupport as ts
ts.allow_dev_engine()
fz = ts.engine()
import engine

def raw_pdf(objs):
    out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n"); offs = {}
    for n in sorted(objs):
        offs[n] = len(out); b = objs[n] if isinstance(objs[n], bytes) else objs[n].encode("latin-1")
        out += b"%d 0 obj\n" % n + b + b"\nendobj\n"
    xref = len(out); size = max(objs) + 1
    out += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for n in range(1, size):
        out += (b"%010d 00000 n \n" % offs[n]) if n in offs else b"0000000000 65535 f \n"
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref)
    return bytes(out)

def base(extra_cat="", extra_page="", more=None):
    o = {1: "<< /Type /Catalog /Pages 2 0 R %s >>" % extra_cat,
         2: "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
         3: "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R %s >>" % extra_page,
         4: b"<< /Length 0 >>\nstream\n\nendstream"}
    o.update(more or {}); return raw_pdf(o)

JS = "(app.alert\\(1\\))"
C = {}
C["OpenAction JS"] = base("/OpenAction << /S /JavaScript /JS (x) >>")
C["Name verschleiert /Java#53cript"] = base("/OpenAction << /S /Java#53cript /JS (x) >>")
C["Schluessel verschleiert /Open#41ction"] = base("/Open#41ction << /S /JavaScript /JS (x) >>")
C["Schluessel /J#53 statt /JS"] = base("/OpenAction << /S /JavaScript /J#53 (x) >>")
C["OpenAction indirekt"] = base("/OpenAction 5 0 R", more={5: "<< /S /Launch /F (cmd.exe) >>"})
C["OpenAction Array mit Aktion"] = base("/OpenAction [5 0 R]", more={5: "<< /S /Launch /F (cmd.exe) >>"})
C["Seite /AA /O"] = base(extra_page="/AA << /O << /S /JavaScript /JS (x) >> >>")
C["Seite /AA indirekt"] = base(extra_page="/AA 5 0 R", more={5: "<< /O << /S /JavaScript /JS (x) >> >>"})
C["Annot Link /A SubmitForm"] = base(extra_page="/Annots [5 0 R]", more={5: "<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] /A << /S /SubmitForm /F (http://x) >> >>"})
C["Annot /A ImportData"] = base(extra_page="/Annots [5 0 R]", more={5: "<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] /A << /S /ImportData /F (x) >> >>"})
C["GoToR"] = base(extra_page="/Annots [5 0 R]", more={5: "<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] /A << /S /GoToR /F (x.pdf) /D [0 /Fit] >> >>"})
C["GoToE"] = base(extra_page="/Annots [5 0 R]", more={5: "<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] /A << /S /GoToE /T << /R /C /N (a) >> >> >>"})
C["Unbekannte Aktion /S /Foo mit /JS"] = base("/OpenAction << /S /Foo /JS (x) >>")
C["Names/JavaScript Baum verschachtelt"] = base("/Names << /JavaScript 5 0 R >>", more={5: "<< /Kids [6 0 R] >>", 6: "<< /Kids [7 0 R] >>", 7: "<< /Names [(a) 8 0 R] >>", 8: "<< /S /JavaScript /JS (x) >>"})
C["Next-Kette 4 tief, JS am Ende"] = base("/OpenAction 5 0 R", more={5: "<< /S /GoTo /D [3 0 R /Fit] /Next 6 0 R >>", 6: "<< /S /GoTo /D [3 0 R /Fit] /Next [7 0 R] >>", 7: "<< /S /GoTo /D [3 0 R /Fit] /Next << /S /GoTo /D [3 0 R /Fit] /Next 8 0 R >> >>", 8: "<< /S /JavaScript /JS (x) >>"})
C["Widget /AA /K JS"] = base("/AcroForm << /Fields [5 0 R] >>", extra_page="/Annots [5 0 R]", more={5: "<< /Type /Annot /Subtype /Widget /FT /Tx /T (a) /Rect [0 0 50 20] /AA << /K << /S /JavaScript /JS (x) >> >> >>"})
C["XFA"] = base("/AcroForm << /Fields [] /XFA [(template) 5 0 R] >>", more={5: b"<< /Length 4 >>\nstream\n<xx>\nendstream"})
C["RichMedia"] = base(extra_page="/Annots [5 0 R]", more={5: "<< /Type /Annot /Subtype /RichMedia /Rect [0 0 10 10] >>"})
C["Movie/Sound/Screen"] = base(extra_page="/Annots [5 0 R 6 0 R 7 0 R]", more={5: "<< /Type /Annot /Subtype /Movie /Rect [0 0 10 10] >>", 6: "<< /Type /Annot /Subtype /Sound /Rect [0 0 10 10] >>", 7: "<< /Type /Annot /Subtype /Screen /Rect [0 0 10 10] /A << /S /Rendition /JS (x) >> >>"})
C["Embedded file (Names/EmbeddedFiles)"] = base("/Names << /EmbeddedFiles << /Names [(a.exe) 5 0 R] >> >>", more={5: "<< /Type /Filespec /F (a.exe) /EF << /F 6 0 R >> >>", 6: b"<< /Type /EmbeddedFile /Length 3 >>\nstream\nMZ.\nendstream"})
C["FileAttachment annot"] = base(extra_page="/Annots [5 0 R]", more={5: "<< /Type /Annot /Subtype /FileAttachment /Rect [0 0 10 10] /FS 6 0 R >>", 6: "<< /Type /Filespec /F (a.exe) /EF << /F 7 0 R >> >>", 7: b"<< /Type /EmbeddedFile /Length 3 >>\nstream\nMZ.\nendstream"})
C["JS als Stream"] = base("/OpenAction 5 0 R", more={5: "<< /S /JavaScript /JS 6 0 R >>", 6: b"<< /Length 8 >>\nstream\napp.exit\nendstream"})
C["Launch in Outline"] = base("/Outlines 5 0 R", more={5: "<< /First 6 0 R /Last 6 0 R /Count 1 >>", 6: "<< /Title (t) /Parent 5 0 R /A << /S /Launch /F (cmd) >> >>"})
C["Thread/Bead Aktion"] = base("/Threads [5 0 R]", more={5: "<< /I << /Title (x) >> /F 6 0 R >>", 6: "<< /T 5 0 R /N 6 0 R /P 3 0 R /R [0 0 1 1] /A << /S /JavaScript /JS (x) >> >>"})

def objstm_variant(name):
    """Dasselbe Dokument, aber mit Objektströmen neu geschrieben (Aktionen in komprimierten Objekten)"""
    d = fz.open("pdf", C[name]); b = d.tobytes(garbage=0, use_objstms=1, deflate=1); return b

fails = 0
def run(name, data):
    global fails
    try:
        d = fz.open("pdf", data)
    except Exception as ex:
        print("  ABGELEHNT  ", name, "|", str(ex)[:60]); return
    ac = {k: v for k, v in engine.active_content(d).items() if k != "Webadresse (Link)"}
    if not ac:
        print("  NICHT ERKANNT", name); fails += 1; return
    try:
        engine.remove_active_content(d)
        ac2 = {k: v for k, v in engine.active_content(d).items() if k != "Webadresse (Link)"}
    except Exception as ex:
        print("  FEHLER beim Entfernen", name, type(ex).__name__, ex); fails += 1; return
    saved = d.tobytes(garbage=3, deflate=0)
    d2 = fz.open("pdf", saved); ac3 = {k: v for k, v in engine.active_content(d2).items() if k != "Webadresse (Link)"}
    raw = saved + b"".join((d2.xref_stream(x) or b"") for x in range(1, d2.xref_length()) if d2.xref_is_stream(x))
    left = [t for t in (b"JavaScript", b"Launch", b"SubmitForm", b"ImportData", b"GoToR", b"/JS", b"EmbeddedFile", b"RichMedia") if t in raw]
    ok = not ac2 and not ac3
    print("  %-7s %-42s erkannt=%s | nach Entfernen=%s | gespeichert=%s%s" % ("OK" if ok else "LUECKE", name, list(ac)[:2], ac2, ac3, (" | Reste im Dateiinhalt: %s" % left) if left else ""))
    if not ok: fails += 1

print("== Direkt (Klartext-Objekte)")
for n, b in C.items(): run(n, b)
print("== Dieselben Dokumente in Objektströmen (komprimiert)")
for n in C:
    try: run(n + " [ObjStm]", objstm_variant(n))
    except Exception as ex: print("  Variante nicht erzeugbar", n, ex)
print("LUECKEN/FEHLER:", fails)

print("\n== sanitize() + verify_clean() für die Fälle, die remove_active_content nicht entfernt")
for name in ["OpenAction Array mit Aktion","RichMedia","Movie/Sound/Screen","Embedded file (Names/EmbeddedFiles)","FileAttachment annot"]:
    for suffix, getter in (("", lambda n: C[n]), (" [ObjStm]", objstm_variant)):
        d = fz.open("pdf", getter(name))
        opts = dict(engine.SANITIZE_DEFAULTS)
        try:
            rep = engine.sanitize(d, opts)
            saved = d.tobytes(garbage=3)
            d2 = fz.open("pdf", saved)
            left = engine.verify_clean(d2, opts)
            raw = saved + b"".join((d2.xref_stream(x) or b"") for x in range(1, d2.xref_length()) if d2.xref_is_stream(x))
            resid = [t.decode() for t in (b"RichMedia", b"EmbeddedFile", b"/Launch", b"Movie", b"/Sound", b"/Screen") if t in raw]
            print("  %-40s%-10s rest=%s verify_clean=%s Reste in Datei=%s" % (name, suffix, rep.get("rest"), left, resid))
        except Exception as ex:
            print("  %-40s%-10s FEHLER %s %s" % (name, suffix, type(ex).__name__, ex))
