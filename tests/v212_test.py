# -*- coding: utf-8 -*-
"""
2.1.2 – Regressionstests für die Korrekturen dieser Version (ohne Dienst, wo möglich; Teil D mit echtem Dienst).
  A. Aktionsketten (engine.py): Lesezeichen sind keine Aktionsketten (2.1.1: Fehlalarm ab zwei Lesezeichen),
     /S als Verweis, /A als Text, riesige /Next-Arrays, Kreise, tiefe Verschachtelung, abgeschnittene Prüfung,
     «Rest»-Meldung der Bereinigung für alle Aktionsarten
  B. Geschriebener Text (textengine.py): ToUnicode zeigt die eingegebenen Zeichen (2.1.1: Leerzeichen -> U+00A0,
     Bindestrich -> U+00AD; Suchen/Kopieren in der gespeicherten PDF lieferte andere Zeichen)
  C. Quellmodus unter Windows (sandbox.py, pdf_service.py): Dienst startet ohne venv-Weiterleiter
  D. Seiteninformation meldet den Grund, wenn Textblöcke nicht bearbeitbar sind (text_status, echter Dienst)
Aufruf: python tests/v212_test.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-v212-")
ts.allow_dev_engine()
fz = ts.engine()
import engine  # noqa: E402


def raw_pdf(objs, root=1):
    out = bytearray(b"%PDF-1.7\n")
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
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, root, xref)
    return bytes(out)


def base(extra_cat="", extra_page=""):
    c = b"BT /F1 12 Tf 72 720 Td (Hallo) Tj ET"
    return {1: "<< /Type /Catalog /Pages 2 0 R %s >>" % extra_cat,
            2: "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            3: "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 << /Type /Font "
               "/Subtype /Type1 /BaseFont /Helvetica >> >> >> /Contents 4 0 R %s >>" % extra_page,
            4: b"<< /Length %d >>\nstream\n" % len(c) + c + b"\nendstream"}


def opened(objs):
    return fz.open("pdf", raw_pdf(objs))


print("\n== A: Aktionsketten ==")
d = fz.open()
for i in range(5):
    d.new_page().insert_text((72, 72), "Seite %d" % (i + 1))
d.set_toc([[1, "Kapitel %d" % (i + 1), i + 1] for i in range(5)] + [[2, "Unterkapitel", 3]])
ac = engine.active_content(fz.open("pdf", d.tobytes()))
check("PDF mit 6 Lesezeichen: keine aktiven Inhalte, nicht «unbekannt» (2.1.1: /Next der Lesezeichen als "
      "Aktionskette gewertet)", ac == {}, ac)

o = base(extra_page="/Annots [10 0 R]")
o[10] = "<< /Type /Annot /Subtype /Link /Rect [0 0 50 50] /A 11 0 R >>"
o[11] = "<< /S 12 0 R /JS (app.alert(1)) >>"
o[12] = "/JavaScript"
d = opened(o)
ac = engine.active_content(d)
check("/S als Verweis auf den Namen /JavaScript wird als JavaScript erkannt", ac.get("JavaScript", 0) >= 1, ac)
engine.remove_active_content(d)
d2 = fz.open("pdf", d.tobytes(garbage=3))
ac2 = engine.active_content(d2)
check("… und beim Bereinigen entfernt (danach keine aktiven Inhalte)", ac2 == {}, ac2)

o = base(extra_page="/Annots [10 0 R]")
o[10] = "<< /Type /Annot /Subtype /Link /Rect [0 0 50 50] /A (javascript:app.alert(1)) >>"
ac = engine.active_content(opened(o))
check("/A als Text (keine gültige Aktion) -> «nicht vollständig überprüfbar» statt übergangen",
      ac.get(engine.UNKNOWN_ACTION, 0) >= 1, ac)

o = base(extra_cat="/OpenAction 10 0 R")
o[10] = "<< /S /GoTo /D [3 0 R /Fit] /Next [%s] >>" % " ".join("<< /S /GoTo /D [3 0 R /Fit] >>" for _ in range(20_000))
t0 = time.perf_counter()
ac = engine.active_content(opened(o))
dt = time.perf_counter() - t0
check("/Next-Array mit 20 000 Aktionen: Grenze -> «unbekannt», %.2f s" % dt,
      ac.get(engine.UNKNOWN_ACTION, 0) >= 1 and dt < 10, ac)

o = base(extra_cat="/OpenAction 10 0 R")
o[10] = "<< /S /GoTo /D [3 0 R /Fit] /Next 11 0 R >>"
o[11] = "<< /S /GoTo /D [3 0 R /Fit] /Next [10 0 R 11 0 R] >>"
t0 = time.perf_counter()
d = opened(o)
ac = engine.active_content(d)
kinds, _refs = engine._action_chain(d, 1, "OpenAction")
check("Kreis in der Aktionskette: endet, nur harmlose Sprünge (%.2f s)" % (time.perf_counter() - t0),
      time.perf_counter() - t0 < 5 and set(kinds) == {"/GoTo"}, (ac, kinds))

nest = "<< /S /GoTo /D [3 0 R /Fit] >>"
for _ in range(400):
    nest = "<< /S /GoTo /D [3 0 R /Fit] /Next %s >>" % nest
o = base(extra_cat="/OpenAction %s" % nest)
try:
    d = opened(o)
    ac = engine.active_content(d)
    import secstate
    ok = any(w in k for k in ac for w in secstate._UNVERIFIABLE_ACTIVE)    # «unbekannt» oder «unlesbar»
except Exception as ex:                 # Ablehnen beim Öffnen ist ebenfalls sicher – nie aber «geprüft»
    ac, ok = type(ex).__name__, True
check("400-fach verschachtelte /Next-Kette: «nicht vollständig überprüft», kein Absturz", ok, ac)

o = base(extra_cat="/OpenAction << /S /GoTo /D [3 0 R /Fit] /Next << /S /JavaScript /JS (x) >> >>")
d = opened(o)
ac = engine.active_content(d, max_objects=2)
check("Abgeschnittene Prüfung (max_objects) gilt als «nicht vollständig überprüft»",
      ac.get(engine.UNKNOWN_ACTION, 0) >= 1, ac)

o = base(extra_page="/Annots [10 0 R]")
o[10] = "<< /Type /Annot /Subtype /Screen /Rect [0 0 50 50] /A 11 0 R >>"
o[11] = "<< /S /Rendition /R << /C << /D << /F (film.mp4) >> >> >> >>"
d = opened(o)
real_remove = engine.remove_active_content
engine.remove_active_content = lambda doc, keep_uri=True: 0          # Entfernen schlägt unbemerkt fehl
try:
    rep = engine.sanitize(d, {"javascript": True, "metadata": False, "embedded": False, "thumbnails": False})
finally:
    engine.remove_active_content = real_remove
check("Bereinigung meldet übrig gebliebene Medienwiedergabe als «nicht bestätigt» (2.1.1: Erfolg gemeldet)",
      any("Medienwiedergabe" in r for r in rep["rest"]), rep)

# B8: ein nicht lesbares Objekt darf bei der Anhangsuche nicht still übergangen werden
o = base()
o[5] = "<< /Type /Filespec /F (geheim.txt) /EF << /F 6 0 R >> >>"
o[6] = b"<< /Type /EmbeddedFile /Length 6 >>\nstream\ngeheim\nendstream"
d = opened(o)
real_obj = fz.Document.xref_object


def broken_obj(self, xref, *a, **k):
    if xref == 5:
        raise RuntimeError("kaputt")
    return real_obj(self, xref, *a, **k)


fz.Document.xref_object = broken_obj
try:
    items, problems = engine._attachment_streams(d)
    _out, unchecked = engine._search_attachments(d, {"count": 0, "total": 0})
finally:
    fz.Document.xref_object = real_obj
check("Anhangsuche: nicht lesbares Objekt wird als «nicht durchsucht» gemeldet (2.1.1: still übergangen)",
      any("Objekt 5 nicht lesbar" in p for p in problems)
      and any("Objekt 5 nicht lesbar" in u for u in unchecked), (items, problems, unchecked))
items, problems = engine._attachment_streams(opened(o))
check("… Gegenprobe ohne Fehler: Anhang in Objekt 6 gefunden, kein Problem gemeldet",
      [it["xref"] for it in items] == [6] and problems == [], (items, problems))

print("\n== B: Zeichenzuordnung (ToUnicode) geschriebenen Textes ==")
import textengine as te  # noqa: E402
TEXT = "Preis: 34'000-50 a b\tc – Ä ö ü ß"
for family in ("sans", "serif"):
    d = fz.open()
    p = d.new_page()
    fs = te.fontset({"family": family})
    te.write_block(p, (72, 72), [TEXT.replace("\t", " ")], fs, 12)
    want = TEXT.replace("\t", " ")
    got = p.get_text().strip()
    d2 = fz.open("pdf", d.tobytes(garbage=3))
    d2.subset_fonts()
    got2 = fz.open("pdf", d2.tobytes(garbage=3))[0].get_text().strip()
    check("%s: ausgelesener Text = eingegebener Text (2.1.1: U+00A0 statt Leerzeichen, U+00AD statt «-»)" % family,
          got == want, ascii(got))
    check("%s: auch nach Schrift-Teilmenge und erneutem Öffnen" % family, got2 == want, ascii(got2))

cmap = "\n".join(["/CIDInit /ProcSet findresource begin", "begincmap", "1 begincodespacerange", "<0000> <FFFF>",
                  "endcodespacerange", "2 beginbfrange", "<0003> <0005> <00A0>", "<0010> <0010> <00AD>",
                  "endbfrange", "1 beginbfchar", "<0020> <0041>", "endbfchar", "endcmap"])
new = te.remap_tounicode(cmap, {4: " ", 0x10: "-"})
check("remap_tounicode: Bereich aufgeteilt, nur gewünschte Glyphen geändert",
      "<0004> <0020>" in new.replace("<0004> <0004> <0020>", "<0004> <0020>") and "00AD" not in new
      and "<0003>" in new and "<0005>" in new and "<0020> <0041>" in new, new)
weird = "begincmap\n1 beginbfrange\n<0003> <0005> [<0041> <0042> <0043>]\nendbfrange\nendcmap"
check("remap_tounicode: unbekannte Form -> Tabelle unverändert (nie halb umgeschrieben)",
      te.remap_tounicode(weird, {4: " "}) == weird)

print("\n== C: Quellmodus unter Windows ==")
import sandbox  # noqa: E402
if sys.platform == "win32":
    in_venv = sys.prefix != sys.base_prefix
    exe = sandbox.source_python()
    check("Dienst-Interpreter im Quellmodus: Basis-Interpreter statt venv-Weiterleiter (dieser startet ein "
          "Kindprozess -> im AppContainer verboten)",
          (not in_venv and exe == sys.executable) or (in_venv and os.path.normcase(exe) ==
                                                      os.path.normcase(sys._base_executable)), exe)
    env = sandbox._service_env() if hasattr(sandbox, "_service_env") else {}
    site = env.get(sandbox.DEV_SITE_ENV)
    check("Pakete der venv werden als Pfad übergeben (keine .pth-Ausführung)",
          not in_venv or (site and os.path.basename(site).lower() == "site-packages"), site)
    src = open(os.path.join(ts.ROOT, "pdf_service.py"), encoding="utf-8").read()
    check("pdf_service.py nimmt den Pfad nur im Quellmodus und nur als absoluten «site-packages»-Ordner an",
          'os.path.basename(_SITE).lower() == "site-packages"' in src and "os.path.isabs(_SITE)" in src)
    check("Startflags: DETACHED_PROCESS statt CREATE_NO_WINDOW (sonst Konsolen-Kindprozess -> 0xC0000142)",
          sandbox.DETACHED_PROCESS == 0x8 and "CREATE_NO_WINDOW" not in
          open(os.path.join(ts.ROOT, "sandbox.py"), encoding="utf-8").read().split("def _spawn", 1)[-1][:20000]
          or "CREATE_NO_WINDOW |" not in open(os.path.join(ts.ROOT, "sandbox.py"), encoding="utf-8").read())
else:
    ts.skip("Quellmodus unter Windows", "nur unter Windows")

print("\n== D: Seiteninformation meldet den Grund (echter Dienst) ==")
import client  # noqa: E402
# Senkrecht gestreckte, schmale Zeichen (Textmatrix 0.001 × 3630): je 4988 pt hoch, MuPDF-Grösse 1.9 pt, 5 pt Abstand –
# sie verschmelzen nicht zu Zeilen und belegen je ~620 Rasterzellen (2.1.1: 2000 solche Teile = 101 s)
tall = b"BT /F1 1 Tf " + b"".join(b"0.001 0 0 3630 %d 2 Tm (x) Tj " % (i * 5) for i in range(20_000)) + b"ET"
o = base()
o[3] = o[3].replace("/MediaBox [0 0 612 792]", "/MediaBox [0 0 100000 7000]")
o[4] = b"<< /Length %d >>\nstream\n" % len(tall) + tall + b"\nendstream"
svc = client.ServiceClient()
svc.start()
try:
    r = svc.call("open", payload=raw_pdf(o), password="")
    t0 = time.perf_counter()
    info = svc.call("page_info", pno=0)[0]
    dt = time.perf_counter() - t0
    check("20 000 gestreckte Zeichen (4988 pt hoch): Seiteninformation in %.1f s, text_status=%s, keine Blöcke"
          % (dt, info.get("text_status")),
          dt < 60 and info.get("text_status") == "limit" and info["blocks"] == [], len(info["blocks"]))
    r = svc.call("open", payload=raw_pdf(base()), password="")
    info = svc.call("page_info", pno=0)[0]
    check("Normale Seite: text_status=ok, Block vorhanden", info.get("text_status") == "ok" and info["blocks"],
          info.get("text_status"))
finally:
    svc.shutdown()
sys.exit(ts.finish(_WORK))
