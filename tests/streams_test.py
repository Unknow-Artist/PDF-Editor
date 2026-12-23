# -*- coding: utf-8 -*-
"""
Tests 2.0.1 (Phasen 2, 3, 9, 13): begrenztes Entpacken, Anhänge, Dekompressionsbomben, Schwärzungs-Endprüfung,
zentrale Grenzen und Sicherheitszustände.

Nur selbst erzeugte, harmlose Testdaten (keine echten Dokumente, keine fremden Dateien). Die «Bomben» sind
Datenströme aus Nullbytes, die stark komprimiert sind. Aufruf: python tests/streams_test.py
"""
import os
import subprocess
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-streams-")
ts.allow_dev_engine()
fz = ts.engine()
import limits  # noqa: E402
import pdfstreams as ps  # noqa: E402
import engine as eng  # noqa: E402
import secstate  # noqa: E402

MB = 1024 * 1024


# ----------------------------------------------------------------------------------------------------------
# Hilfen: Encoder für die Testdaten
# ----------------------------------------------------------------------------------------------------------
def lzw_encode(data, early=1):
    table = {bytes([i]): i for i in range(256)}
    nxt, width, out_bits, nbits, out = 258, 9, 0, 0, bytearray()

    def emit(code):
        nonlocal out_bits, nbits
        out_bits = (out_bits << width) | code
        nbits += width
        while nbits >= 8:
            nbits -= 8
            out.append((out_bits >> nbits) & 0xFF)
        out_bits &= (1 << nbits) - 1
    emit(256)
    w = b""
    for c in data:
        wc = w + bytes([c])
        if wc in table:
            w = wc
            continue
        emit(table[w])
        table[wc] = nxt
        nxt += 1
        if nxt + early > (1 << width) and width < 12:
            width += 1
        if nxt >= 4094:
            emit(256)
            table = {bytes([i]): i for i in range(256)}
            nxt, width = 258, 9
        w = bytes([c])
    if w:
        emit(table[w])
    emit(257)
    if nbits:
        out.append((out_bits << (8 - nbits)) & 0xFF)
    return bytes(out)


def a85_encode(data):
    import base64
    return base64.a85encode(data) + b"~>"


def rl_encode(data):
    out = bytearray()
    for i in range(0, len(data), 128):
        seg = data[i:i + 128]
        out.append(len(seg) - 1)
        out += seg
    out.append(128)
    return bytes(out)


def png_predict(data, columns, ftype):
    rows, out, prior = [data[i:i + columns] for i in range(0, len(data), columns)], bytearray(), bytes(columns)
    for row in rows:
        row = row.ljust(columns, b"\0")
        enc = bytearray()
        for i, x in enumerate(row):
            a = row[i - 1] if i else 0
            b = prior[i]
            c = prior[i - 1] if i else 0
            if ftype == 0:
                p = 0
            elif ftype == 1:
                p = a
            elif ftype == 2:
                p = b
            elif ftype == 3:
                p = (a + b) >> 1
            else:
                pp = a + b - c
                pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                p = a if pa <= pb and pa <= pc else b if pb <= pc else c
            enc.append((x - p) & 0xFF)
        out.append(ftype)
        out += enc
        prior = row
    return bytes(out)


def bomb(size):
    """Komprimierte Nullbytes der Grösse `size` (wird stückweise erzeugt)."""
    c = zlib.compressobj(9)
    chunk = b"\0" * (4 * MB)
    parts = []
    for _ in range(size // len(chunk)):
        parts.append(c.compress(chunk))
    parts.append(c.flush())
    return b"".join(parts)


TEXT = b"BT /F1 12 Tf 72 720 Td (Hallo GEHEIMWORT Welt) Tj ET\n" * 50

# ----------------------------------------------------------------------------------------------------------
print("\n== Decoderkette (pdfstreams) ==")
d, p = ps.decode(zlib.compress(TEXT), ps.Name("FlateDecode"))
check("Flate: korrekt, ohne Probleme", d == TEXT and not p)
d, p = ps.decode(zlib.compress(TEXT)[:-30], ps.Name("FlateDecode"))
check("Flate abgeschnitten: Teildaten + Problem gemeldet", TEXT.startswith(d) and p and "abgeschnitten" in p[0], p)
d, p = ps.decode(zlib.compress(TEXT) + b"VERSTECKT" * 20, ps.Name("FlateDecode"))
check("Flate mit Restdaten nach dem Ende: Problem gemeldet (unused_data)", d == TEXT and any("Restdaten" in x for x in p), p)
d, p = ps.decode(zlib.compress(TEXT) + b"\r\n", ps.Name("FlateDecode"))
check("Flate mit Zeilenende danach: kein Problem", d == TEXT and not p, p)
d, p = ps.decode(b"\x78\x9c" + b"\xff" * 50, ps.Name("FlateDecode"))
check("Flate beschädigt: Problem gemeldet", any("fehlerhaft" in x for x in p), p)
try:
    ps.decode(bomb(64 * MB), ps.Name("FlateDecode"), limit=8 * MB)
    ok = False
except ps.LimitExceeded:
    ok = True
check("Flate-Bombe 64 MB bei Grenze 8 MB: abgebrochen (LimitExceeded)", ok)
d, p = ps.decode(ps.decode(a85_encode(zlib.compress(TEXT)), [ps.Name("A85")])[0], [ps.Name("Fl")])
check("ASCII85 (Kurzname) dann Flate", d == TEXT and not p)
d, p = ps.decode(a85_encode(zlib.compress(TEXT)), [ps.Name("ASCII85Decode"), ps.Name("FlateDecode")])
check("Filterkette ASCII85 + Flate", d == TEXT and not p, p)
d, p = ps.decode(zlib.compress(TEXT).hex().encode() + b">", [ps.Name("ASCIIHexDecode"), ps.Name("FlateDecode")])
check("Filterkette ASCIIHex + Flate", d == TEXT and not p, p)
d, p = ps.decode(lzw_encode(TEXT), ps.Name("LZWDecode"))
check("LZW (EarlyChange 1)", d == TEXT and not p, p)
d, p = ps.decode(lzw_encode(TEXT, early=0), ps.Name("LZWDecode"), {"EarlyChange": 0})
check("LZW (EarlyChange 0)", d == TEXT and not p, p)
try:
    ps.decode(lzw_encode(b"\0" * (3 * MB)), ps.Name("LZWDecode"), limit=1 * MB)
    ok = False
except ps.LimitExceeded:
    ok = True
check("LZW über Grenze: abgebrochen", ok)
d, p = ps.decode(rl_encode(TEXT), ps.Name("RunLengthDecode"))
check("RunLength", d == TEXT and not p, p)
d, p = ps.decode(rl_encode(TEXT)[:-1], ps.Name("RunLengthDecode"))
check("RunLength ohne Endekennung: Problem gemeldet", d == TEXT and p, p)
ok_all = True
for ft in range(5):
    enc = png_predict(TEXT, 37, ft)
    d, p = ps.decode(zlib.compress(enc), ps.Name("FlateDecode"), {"Predictor": 12, "Columns": 37})
    ok_all &= d.rstrip(b"\0") == TEXT.rstrip(b"\0") and not p
check("PNG-Prädiktor: alle 5 Zeilentypen", ok_all)
raw = bytearray(TEXT)
enc = bytearray(raw)
for r0 in range(0, len(enc), 20):
    for i in range(min(r0 + 19, len(enc) - 1), r0, -1):
        enc[i] = (raw[i] - raw[i - 1]) & 0xFF
d, p = ps.decode(zlib.compress(bytes(enc)), ps.Name("FlateDecode"), {"Predictor": 2, "Columns": 20})
check("TIFF-Prädiktor 2", d == TEXT and not p)
for name, filt in (("DCTDecode", ps.Name("DCTDecode")), ("JBIG2Decode", ps.Name("JBIG2Decode")),
                   ("unbekannt", ps.Name("XYZDecode"))):
    try:
        ps.decode(b"abc", filt)
        ok = False
    except ps.Unsupported:
        ok = True
    check("Nicht unterstützter Filter %s -> Unsupported (nie still als geprüft)" % name, ok)
try:
    ps.decode(b"x", [ps.Name("ASCIIHexDecode")] * (limits.MAX_FILTER_CHAIN + 1))
    ok = False
except ps.Unsupported:
    ok = True
check("Zu lange Filterkette -> Unsupported", ok)
try:
    ps.decode(zlib.compress(TEXT), ps.Name("FlateDecode"), {"Predictor": 12, "Columns": 10, "BitsPerComponent": 4,
                                                             "Colors": 3})
    ok = True       # 4 Bit/Komponente mit PNG-Prädiktor ist erlaubt (bytebasiert)
except ps.StreamError:
    ok = True
check("Prädiktor mit ungewöhnlichen Parametern: kein Absturz", ok)
check("Literal-Zeichenkette mit Oktal-Escape wird dekodiert", ps.text_string(ps.parse(r"(M\374ller)")) == "Müller")
check("Parser: verschachtelte Objekte", ps.parse("<</A [1 2.5 /N#20x (s) <4142> true null 3 0 R]>>")
      == {"A": [1, 2.5, "N x", b"s", b"AB", True, None, 3]})

# ----------------------------------------------------------------------------------------------------------
print("\n== Schwärzungsprüfung: Datenströme ==")


def doc_with_private_stream(raw, filt, parms=None):
    doc = fz.open()
    doc.new_page().insert_text((72, 72), "Seite")
    x = doc.get_new_xref()
    doc.update_object(x, "<<>>")
    doc.update_stream(x, raw, compress=False)
    if filt:
        doc.xref_set_key(x, "Filter", filt)
    if parms:
        doc.xref_set_key(x, "DecodeParms", parms)
    doc.xref_set_key(doc.pdf_catalog(), "PrivateDaten", "%d 0 R" % x)
    return fz.open(stream=doc.tobytes())


pred = doc_with_private_stream(zlib.compress(png_predict(b"Name: GEHEIMWORT " * 40, 16, 2)), "/FlateDecode",
                               "<</Predictor 12/Columns 16>>")
found, unc = eng.pdf_residues(pred, ["GEHEIMWORT"], True)
check("Datenstrom mit PNG-Prädiktor: Begriff gefunden (2.0.0: übersehen)", found.get("GEHEIMWORT"), (found, unc))
chain = doc_with_private_stream(a85_encode(zlib.compress(b"GEHEIMWORT im Kettenstrom")), "[/A85/FlateDecode]")
found, unc = eng.pdf_residues(chain, ["GEHEIMWORT"], True)
check("Datenstrom mit Filterkette: Begriff gefunden", found.get("GEHEIMWORT") and not unc, (found, unc))
trunc = doc_with_private_stream(zlib.compress(b"".join(b"GEHEIMWORT %d " % i for i in range(3000)))[:-40],
                                "/FlateDecode")
found, unc = eng.pdf_residues(trunc, ["GEHEIMWORT"], True)
check("Abgeschnittener Datenstrom: Teil durchsucht UND als nicht vollständig geprüft gemeldet",
      found.get("GEHEIMWORT") and any("abgeschnitten" in u for u in unc), (found, unc))
dct = doc_with_private_stream(b"\xff\xd8GEHEIM", "/DCTDecode")
found, unc = eng.pdf_residues(dct, ["GEHEIMWORT"], True)
check("Unbekannter/Bild-Filter in Privatdaten: als nicht geprüft gemeldet", any("nicht unterstützt" in u for u in unc),
      unc)
bombdoc = doc_with_private_stream(bomb(256 * MB), "/FlateDecode")
t0 = time.time()
found, unc = eng.pdf_residues(bombdoc, ["GEHEIMWORT"], True)
check("Bombe (256 MB) in Privatdaten: abgebrochen und gemeldet, schnell",
      any("grösser als" in u for u in unc) and time.time() - t0 < 30, (unc, "%.1f s" % (time.time() - t0)))
lit = fz.open()
lit.new_page()
lx = lit.get_new_xref()
lit.update_object(lx, "<</Notiz (Kunde M\\374ller)>>")
lit.xref_set_key(lit.pdf_catalog(), "Notizen", "%d 0 R" % lx)
lit = fz.open(stream=lit.tobytes())
found, _ = eng.pdf_residues(lit, ["Müller"], True)
check("Begriff mit Umlaut in Literal-Zeichenkette (Oktal-Escape) gefunden (2.0.0: übersehen)", found.get("Müller"),
      found)
enc_doc = fz.open(stream=doc_with_private_stream(zlib.compress(b"GEHEIMWORT verschluesselt"), "/FlateDecode")
                  .tobytes(encryption=fz.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o"))
enc_doc.authenticate("u")
found, unc = eng.pdf_residues(enc_doc, ["GEHEIMWORT"], True)
check("Verschlüsselte Datei: eigene Decoderkette auf entschlüsselten Rohdaten", found.get("GEHEIMWORT"), (found, unc))

# ----------------------------------------------------------------------------------------------------------
print("\n== Anhänge ==")


def with_attachment_stream(doc, x, raw):
    doc.update_stream(x, raw, compress=False)
    doc.xref_set_key(x, "Filter", "/FlateDecode")
    doc.xref_set_key(x, "DecodeParms", "null")


host = fz.open()
host.new_page().insert_text((72, 72), "Host")
host.embfile_add("bombe.txt", b"klein", filename="bombe.txt")
host = fz.open(stream=host.tobytes())
ef = [x for x in range(1, host.xref_length()) if host.xref_get_key(x, "Type")[1] == "/EmbeddedFile"][0]
with_attachment_stream(host, ef, bomb(1024 * MB))
bomb_pdf = host.tobytes()
open(os.path.join(_WORK, "bombe.pdf"), "wb").write(bomb_pdf)
check("Test-PDF mit 1-GB-Anhang-Bombe ist klein", len(bomb_pdf) < 3 * MB, "%d Byte" % len(bomb_pdf))
# in einem eigenen Prozess messen (Spitzen-Speicher)
probe = r"""
import sys, json
sys.path.insert(0, %r)
sys.path.insert(0, %r)
import testsupport as ts
import pymupdf as fz, engine as eng
d = fz.open(%r)
r0 = ts.peak_rss_kb()
res = eng.attachments_text(d)
r1 = ts.peak_rss_kb()
print(json.dumps({"unchecked": res["unchecked"], "items": len(res["items"]), "rss0": r0, "rss1": r1}))
""" % (ts.ROOT, ts.HERE, os.path.join(_WORK, "bombe.pdf"))
r = subprocess.run([sys.executable, "-I", "-c", probe], capture_output=True, text=True, timeout=300)
import json  # noqa: E402
try:
    out = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    out = {"fehler": r.stderr[-500:]}
check("Anhang-Bombe: «nicht geprüft» mit Dateiname und Grund", any("bombe.txt" in u and "grösser als" in u
                                                                  for u in out.get("unchecked", [])), out)
check("Anhang-Bombe (1 GB entpackt): zusätzlicher Spitzenspeicher < 150 MB (2.0.0: vollständig entpackt)",
      out.get("rss1", 1 << 40) - out.get("rss0", 0) < 150 * 1024,
      "+%s KB (Grenze je Anhang %d MB)" % (out.get("rss1", 0) - out.get("rss0", 0), limits.MAX_ATTACHMENT_SEARCH // MB))

# Im echten, isolierten PDF-Dienst (Sandbox): Öffnen + Gesamtprüfung, Spitzenspeicher des Dienstes
import client  # noqa: E402
svc = client.ServiceClient()
try:
    svc.start()
    res, _ = svc.call("open", payload=bomb_pdf, password=None)
    ares, _ = svc.call("audit", regions=[], full_terms=["GEHEIMWORT"], hidden_terms=[])
    hwm = 0
    if sys.platform == "win32":                  # Windows: Spitzen-Arbeitsspeicher des Dienst-Prozesses (KB)
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + \
                       [(n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize",
                                                       "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                                                       "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                                                       "PagefileUsage", "PeakPagefileUsage")]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(pmc)
        psapi = ctypes.WinDLL("psapi")
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        if psapi.GetProcessMemoryInfo(svc.proc.hproc, ctypes.byref(pmc), pmc.cb):
            hwm = max(pmc.PeakWorkingSetSize, pmc.PeakPagefileUsage) // 1024
    else:
        with open("/proc/%d/status" % svc.proc.pid) as f:
            for ln in f:
                if ln.startswith("VmHWM:"):
                    hwm = int(ln.split()[1])
    check("Dienst: Anhang-Bombe als «nicht geprüft» gemeldet (Name + Grund)",
          any("bombe.txt" in u and "grösser als" in u for u in ares["unchecked"]), ares["unchecked"])
    check("Dienst: Spitzenspeicher bleibt weit unter dem entpackten Umfang (1 GB)", 0 < hwm < 600 * 1024,
          "VmHWM %d MB" % (hwm // 1024))
finally:
    svc.shutdown()

# Verschachtelt: eingebettete PDF mit Dateianhang-ANMERKUNG (2.0.0: weder durchsucht noch gemeldet)
inner = fz.open()
inner.new_page().add_file_annot((50, 50), b"Vertrag GEHEIMWORT innen", "innen.txt")
outer = fz.open()
outer.new_page().insert_text((72, 72), "Aussen")
outer.embfile_add("innen.pdf", inner.tobytes(), filename="innen.pdf")
outer = fz.open(stream=outer.tobytes())
res = eng.attachments_text(outer)
check("Verschachtelte PDF: Anmerkungs-Anhang der inneren PDF wird durchsucht",
      any("GEHEIMWORT" in it["text"] for it in res["items"]), res["unchecked"])
# Tiefe
lvl = fz.open()
lvl.new_page().add_file_annot((50, 50), b"tief GEHEIMWORT", "tief.txt")
data = lvl.tobytes()
for k in range(limits.MAX_ATTACHMENT_DEPTH + 1):
    n = fz.open()
    n.new_page()
    n.embfile_add("ebene%d.pdf" % k, data, filename="ebene%d.pdf" % k)
    data = n.tobytes()
res = eng.attachments_text(fz.open(stream=data))
check("Zu tiefe Verschachtelung: ausdrücklich «nicht durchsucht»", any("Tiefe" in u for u in res["unchecked"]),
      res["unchecked"])
# Zugeordnete Datei (/AF) ausserhalb des Verzeichnisses
af = fz.open()
af.new_page()
sx = af.get_new_xref()
af.update_object(sx, "<</Type/EmbeddedFile>>")
af.update_stream(sx, b"AF-Inhalt GEHEIMWORT")
fx = af.get_new_xref()
af.update_object(fx, "<</Type/Filespec/F(af.txt)/UF(af.txt)/EF<</F %d 0 R>>>>" % sx)
af.xref_set_key(af.pdf_catalog(), "AF", "[%d 0 R]" % fx)
af = fz.open(stream=af.tobytes())
res = eng.attachments_text(af)
check("Zugeordnete Datei (/AF) wird gefunden und durchsucht (2.0.0: übersprungen)",
      any("GEHEIMWORT" in it["text"] for it in res["items"]), [it["label"] for it in res["items"]])
# Zwei Varianten (F und UF) mit unterschiedlichem Inhalt
two = fz.open()
two.new_page()
two.embfile_add("zwei.txt", b"harmlos", filename="zwei.txt")
two = fz.open(stream=two.tobytes())
fs = [x for x in range(1, two.xref_length()) if "/EF" in (two.xref_object(x) or "")
      and "/Filespec" in two.xref_object(x)][0]
ux = two.get_new_xref()
two.update_object(ux, "<</Type/EmbeddedFile>>")
two.update_stream(ux, b"zweite Variante GEHEIMWORT")
f_ref = two.xref_get_key(fs, "EF/F")[1]
two.xref_set_key(fs, "EF", "<</F %s/UF %d 0 R>>" % (f_ref, ux))
res = eng.attachments_text(fz.open(stream=two.tobytes()))
check("Dateispezifikation mit zwei Varianten (F, UF): beide durchsucht",
      any("GEHEIMWORT" in it["text"] for it in res["items"]), [it["label"] for it in res["items"]])
# Falsche Grössenangabe
liar = fz.open()
liar.new_page()
liar.embfile_add("luege.bin", b"x", filename="luege.bin")
liar = fz.open(stream=liar.tobytes())
ex = [x for x in range(1, liar.xref_length()) if liar.xref_get_key(x, "Type")[1] == "/EmbeddedFile"][0]
liar.update_stream(ex, os.urandom(2 * MB), compress=False)
liar.xref_set_key(ex, "Filter", "null")
liar.xref_set_key(ex, "Params", "<</Size 1>>")
_save = eng.MAX_EMBEDDED_BYTES
eng.MAX_EMBEDDED_BYTES = 1 * MB
try:
    eng.check_embedded(fz.open(stream=liar.tobytes()))
    ok = False
except eng.SecurityError:
    ok = True
eng.MAX_EMBEDDED_BYTES = _save
check("Grenze der Anhänge prüft Rohgrösse, nicht nur die (falsche) Angabe /Size", ok)
# Abgeschnittener Anhang
cut = fz.open()
cut.new_page()
cut.embfile_add("kaputt.txt", b"x", filename="kaputt.txt")
cut = fz.open(stream=cut.tobytes())
cx = [x for x in range(1, cut.xref_length()) if cut.xref_get_key(x, "Type")[1] == "/EmbeddedFile"][0]
with_attachment_stream(cut, cx, zlib.compress(b"GEHEIMWORT " * 300)[:-30])
res = eng.attachments_text(fz.open(stream=cut.tobytes()))
check("Abgeschnittener Anhang: Teil durchsucht, «nur teilweise durchsucht» gemeldet",
      any("teilweise" in u and "kaputt.txt" in u for u in res["unchecked"]), res["unchecked"])

# ----------------------------------------------------------------------------------------------------------
print("\n== Endprüfung: Originalbilder, Flächen mit Textfeldern ==")
pix = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 60, 60), False)
pix.set_rect(pix.irect, (200, 30, 30))
png = pix.tobytes("png")
sd = fz.open()
p1 = sd.new_page()
ix = p1.insert_image(fz.Rect(0, 0, 200, 200), stream=png)
sd.new_page().insert_image(fz.Rect(0, 0, 200, 200), xref=ix)
dig = eng._image_digests(sd[0], [fz.Rect(10, 10, 50, 50)])
sd[0].add_redact_annot(fz.Rect(10, 10, 50, 50))
sd[0].apply_redactions(images=fz.PDF_REDACT_IMAGE_PIXELS)
saved = fz.open(stream=sd.tobytes(garbage=4, deflate=True))
left, unc = eng.original_images_left(saved, dig)
check("Geteiltes Bild auf Seite 2: Originalbild in der Datei erkannt (2.0.0: nur Fläche geprüft)", left, (left, unc))
hidden = fz.open()
hp = hidden.new_page()
hx = hp.insert_image(fz.Rect(0, 0, 200, 200), stream=png)
dig2 = eng._image_digests(hidden[0], [fz.Rect(10, 10, 50, 50)])
hp2 = hidden.new_page()
res_x = hp2.get_contents()
hidden.xref_set_key(hp2.xref, "Resources", "<</XObject<</Versteckt %d 0 R>>>>" % hx)   # nur Ressource
hidden[0].add_redact_annot(fz.Rect(10, 10, 50, 50))
hidden[0].apply_redactions(images=fz.PDF_REDACT_IMAGE_PIXELS)
left, unc = eng.original_images_left(fz.open(stream=hidden.tobytes(garbage=4)), dig2)
check("Nicht gezeichnete Bild-Ressource mit Originalbild erkannt", left, (left, unc))
distinct = fz.open()
dp = distinct.new_page()
dp.insert_image(fz.Rect(0, 0, 200, 200), stream=png)
dig3 = eng._image_digests(distinct[0], [fz.Rect(10, 10, 50, 50)])
distinct[0].add_redact_annot(fz.Rect(10, 10, 50, 50))
distinct[0].apply_redactions(images=fz.PDF_REDACT_IMAGE_PIXELS)
left, unc = eng.original_images_left(fz.open(stream=distinct.tobytes(garbage=4)), dig3)
check("Einziges Bild geschwärzt: kein Rest, nichts ungeprüft", not left and not unc, (left, unc))

import boxes  # noqa: E402
import textengine as te  # noqa: E402
bd = fz.open()
bp = bd.new_page()
bp.insert_text((100, 120), "RESTTEXT", fontsize=14)
region = fz.Rect(90, 100, 220, 130)
boxes.create(bd, 0, (95, 102), {"v": 1, "kind": "formula", "tex": "x^2+y^2", "size": 14})
check("Formel-Feld über Fläche mit Resttext: Resttext gemeldet (2.0.0: ausgenommen)",
      "RESTTEXT" in " ".join(eng.region_words(bd, 0, region)), eng.region_words(bd, 0, region))
own = fz.open()
own.new_page()
boxes.create(own, 0, (95, 102), {"v": 1, "kind": "text", "segs": [["GESCHWÄRZT", True, False, 0]], "size": 12,
                                 "font": {"family": "sans"}})
check("Eigenes Textfeld in der Fläche: wird nicht als Rest gemeldet", not eng.region_words(own, 0, region),
      eng.region_words(own, 0, region))

# ----------------------------------------------------------------------------------------------------------
print("\n== Bereinigung: erneute Prüfung der gespeicherten Datei ==")
js = fz.open()
js.new_page().insert_text((72, 72), "Text")
js.xref_set_key(js.pdf_catalog(), "OpenAction", "<</S/JavaScript/JS(app.alert(1))>>")
js = fz.open(stream=js.tobytes())
rep = eng.sanitize(js, {"javascript": True, "metadata": True, "embedded": True, "thumbnails": True,
                        "links": True, "hidden_text": True})
clean = fz.open(stream=js.tobytes(garbage=4))
check("Bereinigte Datei: Endprüfung ohne offene Punkte", not eng.verify_clean(clean, {"javascript": True,
                                                                                     "embedded": True}),
      eng.verify_clean(clean, {"javascript": True}))
clean.xref_set_key(clean.pdf_catalog(), "OpenAction", "<</S/JavaScript/JS(app.alert(2))>>")
check("Aktive Inhalte nach der Bereinigung: Endprüfung meldet sie", eng.verify_clean(clean, {"javascript": True}))
emb_left = fz.open()
emb_left.new_page()
emb_left.embfile_add("x.txt", b"inhalt")
check("Anhang nach Bereinigung vorhanden: Endprüfung meldet ihn", eng.verify_clean(emb_left, {"embedded": True}))

# ----------------------------------------------------------------------------------------------------------
print("\n== Zwischenablage-Bitmaps (Phase 8) ==")
import struct  # noqa: E402
import clipimg  # noqa: E402
W, H = 7, 3
row = (bytes([0, 0, 255]) * W).ljust((W * 3 + 3) // 4 * 4, b"\0")
pixels = row * H
info = struct.pack("<IiiHHIIiiII", 40, W, H, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
bmp = b"BM" + struct.pack("<IHHI", 14 + len(info) + len(pixels), 0, 0, 54) + info + pixels
check("DIB -> BMP: Dateikopf korrekt berechnet (nur Kopfwerte, keine Pixelverarbeitung)",
      clipimg.dib_to_bmp(info + pixels) == bmp)
fmt, iw, ih, _data = eng.import_image(clipimg.dib_to_bmp(info + pixels))
check("Aus DIB erzeugte BMP wird im Dienst-Code erkannt und dekodiert", (fmt, iw, ih) == ("bmp", W, H), (fmt, iw, ih))
bad = 0
for dib in (b"\0" * 8, struct.pack("<I", 999) + b"\0" * 60, struct.pack("<IiiHHI", 40, 5, 5, 1, 7, 0) + b"\0" * 40,
            struct.pack("<IiiHHIIiiII", 40, 5, 5, 1, 8, 0, 0, 0, 0, 100000, 0)):
    try:
        clipimg.dib_to_bmp(dib)
    except clipimg.ClipboardImageError:
        bad += 1
check("Fehlerhafte Bitmap-Köpfe aus der Zwischenablage abgewiesen", bad == 4, bad)
src_gui = open(os.path.join(ts.ROOT, "pdf_editor.py"), encoding="utf-8").read()
check("Oberfläche ruft keine Qt-Bilddekodierung der Zwischenablage mehr auf (imageData)",
      "imageData()" not in src_gui)

# ----------------------------------------------------------------------------------------------------------
print("\n== Schnittstelle und Speichern (Phasen 10, 12) ==")
import tracemalloc  # noqa: E402
import ipc  # noqa: E402
import security as sec  # noqa: E402
chunks = [b"x" * 10]
tracemalloc.start()
try:
    ipc.read_exact(lambda n: chunks.pop() if chunks else b"", 512 * MB)
    ok = False
except ipc.ProtocolError:
    ok = True
peak = tracemalloc.get_traced_memory()[1]
tracemalloc.stop()
check("IPC: angekündigte 512 MB ohne Daten -> Abbruch, kein Vorab-Speicher (2.0.0: sofort reserviert)",
      ok and peak < 1 * MB, "Spitze %d Byte" % peak)
target = os.path.join(_WORK, "ziel.pdf")
open(target, "wb").write(b"%PDF-1.7 alt")


def _tmp_files():
    """Zwischendateien (2.0.1: im Zielordner; ab 2.0.2 unter POSIX im privaten Unterordner)."""
    out = []
    for fn in os.listdir(_WORK):
        if fn.startswith(sec.TEMP_PREFIX):
            p = os.path.join(_WORK, fn)
            out += [os.path.join(p, x) for x in os.listdir(p)] if os.path.isdir(p) else [p]
    return out


_BLOCKED = []                          # Angriffe, die das Betriebssystem schon verweigert hat


def swap(_back):                       # anderes Programm schreibt während der Prüfung in die Zwischendatei
    for p in _tmp_files():
        try:
            with open(p, "r+b") as f:
                f.write(b"%PDF-1.7 untergeschoben")
        except PermissionError:        # Windows: Zwischendatei nur mit FILE_SHARE_READ geöffnet
            _BLOCKED.append(p)


def swap_entry(_back):                 # anderes Programm ersetzt den Ordnereintrag der Zwischendatei
    for p in _tmp_files():
        fake = p + ".fremd"
        open(fake, "wb").write(b"%PDF-1.7 neu und geprueft")   # gleicher Inhalt, aber andere Datei
        try:
            os.replace(fake, p)
        except PermissionError:        # Windows: Ersetzen einer offenen Datei ohne FILE_SHARE_DELETE verweigert
            os.remove(fake)
            _BLOCKED.append(p)


for label, fn in (("Inhalt verändert", swap), ("Eintrag ersetzt", swap_entry)):
    # Bestanden, wenn der Angriff entweder VOR dem Ersetzen erkannt wird (Original bleibt) oder vom
    # Betriebssystem gar nicht erst zugelassen wird (dann gilt der geprüfte neue Inhalt). Nie: untergeschobene Daten.
    open(target, "wb").write(b"%PDF-1.7 alt")
    del _BLOCKED[:]
    try:
        sec.atomic_write(target, b"%PDF-1.7 neu und geprueft", verify=fn)
        ok = bool(_BLOCKED) and open(target, "rb").read() == b"%PDF-1.7 neu und geprueft"
        expect = b"%PDF-1.7 neu und geprueft"
    except sec.SecurityError as ex:
        ok = ("verändert" in str(ex) or "ausgetauscht" in str(ex)) and not _BLOCKED
        expect = b"%PDF-1.7 alt"
    check("Speichern (2.0.2): Austausch der Zwischendatei (%s) wird VOR dem Ersetzen erkannt oder vom System "
          "verweigert – nie untergeschobene Daten (2.0.1: erst danach erkannt, Original verloren)" % label,
          ok and open(target, "rb").read() == expect and not _tmp_files(),
          "vom System verweigert" if _BLOCKED else "erkannt")
sec.atomic_write(target, b"%PDF-1.7 normal", verify=lambda b: None)
if sys.platform != "win32" and os.geteuid() != 0:
    # ab 2.1.2: Schreibschutz der Zieldatei gilt auch unter Linux (rename braucht nur Rechte am Ordner)
    import stat as _st
    _ro = os.path.join(os.path.dirname(target), "nur-lesen.pdf")

    def _versuch(vorher, verify=None):
        open(_ro, "wb").write(b"%PDF-1.7 original")
        if vorher:
            os.chmod(_ro, 0o444)
        try:
            sec.atomic_write(_ro, b"%PDF-1.7 neu", verify=verify)
            verweigert = False
        except PermissionError:
            verweigert = True
        inhalt = open(_ro, "rb").read()
        rest = [n for n in os.listdir(os.path.dirname(_ro)) if n.startswith(sec.TEMP_PREFIX)]
        modus = _st.S_IMODE(os.stat(_ro).st_mode)
        os.chmod(_ro, 0o600)
        return verweigert and inhalt == b"%PDF-1.7 original" and not rest and modus == 0o444, (verweigert, rest, oct(modus))
    check("Schreibgeschützte Zieldatei: abgelehnt, Inhalt und Rechte unverändert, kein Rest", *_versuch(True))
    check("Schreibschutz erst während der Prüfung gesetzt: ebenfalls abgelehnt",
          *_versuch(False, verify=lambda b: os.chmod(_ro, 0o444)))
    os.remove(_ro)
check("Speichern ohne Eingriff: Zieldatei = geprüfte Bytes", open(target, "rb").read() == b"%PDF-1.7 normal")

# ----------------------------------------------------------------------------------------------------------
print("\n== Zentrale Grenzen (Phase 9) ==")
check("limits.consistency_problems() leer", not limits.consistency_problems(), limits.consistency_problems())
dupes = []
for fn in os.listdir(ts.ROOT):
    if fn.endswith(".py") and fn != "limits.py":
        src = open(os.path.join(ts.ROOT, fn), encoding="utf-8").read()
        for name in ("MAX_FILE_BYTES", "MAX_PAGES", "MAX_OBJECTS", "MAX_IMAGE_PIXELS", "MAX_EMBEDDED_BYTES",
                     "MAX_SCAN_STREAM", "MAX_ATTACHMENT_SEARCH", "SERVICE_MEMORY_MB"):
            if "\n%s = " % name in src:
                dupes.append("%s:%s" % (fn, name))
check("Keine doppelte Definition der Grenzen ausserhalb limits.py", not dupes, dupes)
big = fz.open()
for _ in range(5):
    big.new_page()
_std = eng.STD_PAGES
eng.STD_PAGES = 3
doc, info = eng.inspect_document(big.tobytes())
check("Über Standardgrenze: Rückfrage («confirm») statt Öffnen", doc is None and info["status"] == "confirm"
      and "5 Seiten" in info["reason"], info)
doc, info = eng.inspect_document(big.tobytes(), extended=True)
check("Mit Bestätigung (erweiterte Grenzen): geöffnet", doc is not None and info["status"] == "ok")
eng.STD_PAGES = _std
_max = eng.MAX_PAGES
eng.MAX_PAGES = 4
try:
    eng.inspect_document(big.tobytes(), extended=True)
    ok = False
except eng.SecurityError:
    ok = True
eng.MAX_PAGES = _max
check("Harte Höchstgrenze gilt auch mit Bestätigung", ok)

# ----------------------------------------------------------------------------------------------------------
print("\n== Sicherheitszustände (Phase 13) ==")
st = secstate.document_states({"pages": 3, "pages_checked": 3, "service_alive": True})
check("Alles geprüft: «Geprüft» (grün)", st == [secstate.CHECKED] and secstate.summary(st)[1] == "ok", st)
st = secstate.document_states({"pages": 3, "pages_checked": 2, "service_alive": True})
check("Nicht alle Seiten geprüft: nie grün, «Nicht vollständig überprüft»",
      secstate.INCOMPLETE in st and secstate.CHECKED not in st and secstate.summary(st)[1] != "ok", st)
st = secstate.document_states({"pages": 1, "pages_checked": 1, "active": {"JavaScript": 1}, "embedded": 2})
check("Aktive Inhalte + Anhänge: angezeigt, nicht grün", secstate.ACTIVE in st and secstate.EMBEDDED in st
      and secstate.CHECKED not in st, st)
st = secstate.document_states({"pages": 1, "pages_checked": 1, "redaction": "unverified"})
check("Schwärzung mit ungeprüften Inhalten: «nicht verifizierbar», nicht grün",
      secstate.REDACTION_UNVERIFIED in st and secstate.summary(st)[1] == "warn", st)
st = secstate.document_states({"pages": 1, "pages_checked": 1, "redaction": "ok"})
check("Schwärzung vollständig ohne Fund: «Schwärzung verifiziert» (grün)",
      secstate.REDACTION_OK in st and secstate.summary(st)[1] == "ok", st)
st = secstate.document_states({"pages": 1, "pages_checked": 1, "service_alive": False})
check("Dienst beendet: angezeigt, nicht grün", secstate.SERVICE_DOWN in st and secstate.summary(st)[1] == "bad", st)
check("Endprüfung: ungeprüft -> «unverified», Rest -> «residue», sonst «ok»",
      secstate.redaction_verdict({}, ["x"]) == "unverified" and secstate.redaction_verdict({"a": {}}, []) == "residue"
      and secstate.redaction_verdict({}, []) == "ok")
v, lines = secstate.redaction_report_lines({}, ["Datenströme nicht (vollständig) durchsuchbar: x"], 2, {"GEHEIM"}, 1,
                                           "Originalbild aus geschwärzter Fläche")
check("Bericht mit ungeprüften Datenströmen: keine ✓-Bestätigung für Begriffe",
      not any(ln.startswith("✓ Begriff") for ln in lines) and v == "unverified", lines)
v, lines = secstate.redaction_report_lines({}, ["Bildobjekt 5 (zu gross für den Abgleich mit den Originalbildern)"],
                                           0, set(), 1, "Originalbild aus geschwärzter Fläche")
check("Bericht mit ungeprüftem Bildobjekt: keine ✓-Bestätigung für Originalbilder",
      not any(ln.startswith("✓ Originalbilder") for ln in lines), lines)

sys.exit(ts.finish(_WORK))
