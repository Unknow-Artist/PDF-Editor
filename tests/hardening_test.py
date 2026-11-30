# -*- coding: utf-8 -*-
"""
Härtungstests (ab 1.8.0): Netzwerk, aktive Inhalte, Prüfprozess, Schwärzung (inkl. Fehlerfälle),
Bereinigung, Dateien/Windows, Einstellungen, Stabilität.
Nur mit erzeugten Testdateien – nie mit echten Dokumenten. Aufruf: python tests/hardening_test.py
"""
import os
import re
import subprocess
import sys
import tempfile
import time
import zlib

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
_WORK = tempfile.mkdtemp(prefix="pdfeditor-hardening-")
os.chdir(_WORK)

# Netzwerk-Ereignisse aufzeichnen, BEVOR irgendetwas anderes läuft (auch blockierte Versuche)
NET_EVENTS = []
_NET_NAMES = ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto",
              "urllib.Request", "http.client.connect", "webbrowser.open")
sys.addaudithook(lambda ev, args: NET_EVENTS.append(ev) if ev in _NET_NAMES else None)

import security as sec  # noqa: E402
NET_FAILURES = sec.block_network()
import pymupdf as fz  # noqa: E402
fz.TOOLS.mupdf_display_errors(False)
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

import boxes as bx  # noqa: E402
import dialogs as dg  # noqa: E402

RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(62), str(info)[:110])


app = QApplication(sys.argv)
app.setOrganizationName("TimoTest")
app.setApplicationName("PDF Editor Hardening")
MSGS = []
ANSWERS = []          # Antworten für QMessageBox.question (der Reihe nach), sonst Yes


def _q(*a, **k):
    MSGS.append(("question", a[2] if len(a) > 2 else ""))
    return ANSWERS.pop(0) if ANSWERS else QMessageBox.Yes


QMessageBox.question = staticmethod(_q)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, _n=_n, **k: (MSGS.append((_n, a[2] if len(a) > 2 else "")),
                                                                  QMessageBox.Ok)[1]))
dg.SanitizeDialog.exec = lambda self: QDialog.Accepted

import pdf_editor as pe  # noqa: E402

SECRET = "Kontonummer4711"


def path(n):
    return os.path.join(_WORK, n)


def raw_text(p):
    """Alle Bytes + alle entpackten Streams einer PDF (für die Suche nach Resten)."""
    data = open(p, "rb").read()
    out = [data]
    d = fz.open(p)
    for x in range(1, d.xref_length()):
        try:
            if d.xref_is_stream(x):
                out.append(d.xref_stream(x) or b"")
            out.append((d.xref_object(x, compressed=False) or "").encode("utf-8", "replace"))
        except Exception:
            pass
    for chunk in re.findall(rb"stream\r?\n(.*?)endstream", data, re.S):
        try:
            out.append(zlib.decompress(chunk))
        except Exception:
            pass
    return b"\n".join(out)


def pdftotext(p):
    if not _which("pdftotext"):
        return None
    r = subprocess.run(["pdftotext", "-q", p, "-"], stdout=subprocess.PIPE, timeout=60)
    return r.stdout.decode("utf-8", "replace")


def _which(n):
    from shutil import which
    return which(n)


w = pe.MainWindow()
w.resize(1200, 900)

# =========================================================================
print("\n== Netzwerk ==")
check("Netzwerksperre wirkt (Python, C-Ebene, DNS)", NET_FAILURES == [], NET_FAILURES)
try:
    import urllib.request
    urllib.request.urlopen("http://127.0.0.1:9/", timeout=1)
    blocked = False
except OSError as ex:
    blocked = sec.NET_BLOCK_MSG in str(ex)
check("urllib (HTTP) gesperrt", blocked)
try:
    sec._audit_hook("ctypes.dlopen", ("C:\\Windows\\System32\\ws2_32.dll",))
    dll_blocked = False
except OSError:
    dll_blocked = True
check("Laden der Windows-Netzwerk-DLLs über ctypes gesperrt", dll_blocked)
# Fehlende Sperre wird erkannt (eigener Prozess ohne Sperre)
r = subprocess.run([sys.executable, "-E", "-s", "-c",
                    "import sys; sys.path.insert(0, %r); import security; print(len(security.verify_network_block()))"
                    % ROOT], stdout=subprocess.PIPE, timeout=60)
check("Fehlende Netzwerksperre wird erkannt", r.stdout.strip() not in (b"", b"0"), r.stdout.strip())
NET_BASE = len(NET_EVENTS)          # ab hier: Netzwerkversuche der eigentlichen Bearbeitung

# =========================================================================
print("\n== Prüfprozess und manipulierte PDFs ==")


def make_raw_pdf(objs, root=1):
    """Minimal-PDF aus Objekt-Texten (1-basiert) mit korrekter xref-Tabelle."""
    out = bytearray(b"%PDF-1.7\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o.encode("latin-1") + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, root, x)
    return bytes(out)


# tief verschachtelter Seitenbaum (2000 Ebenen)
depth = 2000
objs = ["<< /Type /Catalog /Pages 2 0 R >>"]
for i in range(depth):
    n = 2 + i
    kid = n + 1
    objs.append("<< /Type /Pages /Kids [%d 0 R] /Count 1 %s>>" % (kid, "" if i == 0 else "/Parent %d 0 R " % (n - 1)))
objs.append("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 200 200] >>" % (depth + 1))
open(path("deep.pdf"), "wb").write(make_raw_pdf(objs))
t = time.time()
ok_deep = w.open_file(path("deep.pdf"))
check("Tief verschachtelter Seitenbaum: kein Absturz/Hänger", time.time() - t < 60,
      "%s nach %.1f s" % ("geöffnet" if ok_deep else "abgelehnt", time.time() - t))
# Kreisbezug im Seitenbaum
objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [2 0 R 3 0 R] /Count 2 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>"]
open(path("loop.pdf"), "wb").write(make_raw_pdf(objs))
t = time.time()
w.open_file(path("loop.pdf"))
check("Kreisbezug im Seitenbaum: kein Absturz/Hänger", time.time() - t < 60, "%.1f s" % (time.time() - t))
# riesige /Count-Angabe
objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 999999999 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>"]
open(path("count.pdf"), "wb").write(make_raw_pdf(objs))
check("Falsche Seitenanzahl (999 Mio.) sicher behandelt", w.open_file(path("count.pdf")) in (True, False))
# Absturz und Hänger der PDF-Engine (simuliert) -> Datei abgelehnt, Programm läuft
good = fz.open()
good.new_page().insert_text((72, 72), "Gut")
good.save(path("gut.pdf"))
assert w.open_file(path("gut.pdf"))
orig_cmd = sec.probe_command
sec.probe_command = lambda: [sys.executable, "-c", "import os; os._exit(139)"]
MSGS.clear()
ok = w.open_file(path("gut.pdf"))
check("Absturz im Prüfprozess: Datei abgelehnt, Programm läuft weiter",
      not ok and w.doc is not None and any("Absturz" in m[1] for m in MSGS), MSGS[-1:] if MSGS else "")
sec.probe_command = lambda: [sys.executable, "-c", "import time; time.sleep(30)"]
t = time.time()
try:
    sec.probe_pdf(good.tobytes(), timeout=2)
    hung = False
except sec.SecurityError as ex:
    hung = "zu lange" in str(ex)
check("Hänger im Prüfprozess: nach Zeitgrenze abgebrochen", hung and time.time() - t < 10, "%.1f s" % (time.time() - t))
sec.probe_command = lambda: ["/nicht/vorhanden/pdf-editor"]
try:
    sec.probe_pdf(good.tobytes())
    failclosed = False
except sec.SecurityError:
    failclosed = True
check("Prüfprozess nicht startbar: PDF wird NICHT geöffnet (fail-closed)", failclosed)
sec.probe_command = orig_cmd
# Speichergrenze des Prüfprozesses wirkt
r = subprocess.run([sys.executable, "-E", "-s", "-c",
                    "import sys; sys.path.insert(0, %r); import security\n"
                    "security._limit_own_process(300, 20)\n"
                    "try:\n    x = bytearray(800*1024*1024); print('kein Limit')\n"
                    "except MemoryError:\n    print('begrenzt')" % ROOT], stdout=subprocess.PIPE, timeout=60)
check("Speichergrenze des Prüfprozesses wirkt (800 MB bei Grenze 300 MB)", b"begrenzt" in r.stdout, r.stdout.strip())

# Formularfeld mit riesigem Wert, kaputte Metadaten
d = fz.open()
p = d.new_page()
wd = fz.Widget()
wd.rect = fz.Rect(50, 50, 300, 70)
wd.field_type = fz.PDF_WIDGET_TYPE_TEXT
wd.field_name = "riesig"
wd.field_value = "A" * (sec.MAX_FIELD_VALUE + 10)
p.add_widget(wd)
d.save(path("feld.pdf"))
MSGS.clear()
check("Formularfeld mit überlangem Wert abgelehnt", not w.open_file(path("feld.pdf"))
      and any("Formularfeld" in m[1] for m in MSGS), MSGS[-1:] if MSGS else "")
d = fz.open()
d.new_page().insert_text((72, 72), "Meta")
d.set_metadata({"title": "\udcff" * 0 + "T" * 100000, "author": "\x00\x01\x02 kaputt ☃"})
d.save(path("meta.pdf"))
data = open(path("meta.pdf"), "rb").read().replace(b"/Author", b"/Author <FEFFD800D800> /X")
open(path("meta2.pdf"), "wb").write(data)
check("Manipulierte Metadaten (riesig, ungültiges UTF-16) ohne Absturz",
      w.open_file(path("meta.pdf")) is True and w.open_file(path("meta2.pdf")) in (True, False))
# Eingebettete Dateien: Grenze
d = fz.open()
d.new_page()
for i in range(5):
    d.embfile_add("f%d.txt" % i, b"x")
old = sec.MAX_EMBEDDED_FILES
sec.MAX_EMBEDDED_FILES = 3
try:
    sec.check_embedded(d)
    emb_limited = False
except sec.SecurityError:
    emb_limited = True
sec.MAX_EMBEDDED_FILES = old
check("Grenze für eingebettete Dateien", emb_limited)

# =========================================================================
print("\n== JavaScript, automatische Aktionen, Links, Anhänge ==")


def active_pdf(name):
    d = fz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Aktive PDF " + SECRET, fontsize=12)
    cat = d.pdf_catalog()
    js = d.get_new_xref()
    d.update_object(js, "<< /S /JavaScript /JS (app.alert\\(1\\)) >>")
    d.xref_set_key(cat, "OpenAction", "%d 0 R" % js)
    d.xref_set_key(cat, "Names", "<< /JavaScript << /Names [(a) %d 0 R] >> >>" % js)
    d.xref_set_key(p.xref, "AA", "<< /O << /S /JavaScript /JS (app.alert\\(2\\)) >> >>")
    p.insert_link({"kind": fz.LINK_LAUNCH, "from": fz.Rect(72, 200, 200, 220), "file": "calc.exe"})
    p.insert_link({"kind": fz.LINK_URI, "from": fz.Rect(72, 250, 200, 270), "uri": "https://example.invalid/x"})
    d.embfile_add("anhang.txt", ("Inhalt " + SECRET).encode(), desc="Anhang")
    d.save(path(name))
    return path(name)


ap = active_pdf("aktiv.pdf")
MSGS.clear()
opened = w.open_file(ap)
pdoc = fz._as_pdf_document(w.doc)
check("PDF mit JavaScript öffnet – JavaScript nachweislich aus", opened and not fz.mupdf.pdf_js_supported(pdoc))
ai = w.active_info
check("Aktive Inhalte erkannt (JavaScript, Programmstart, Aktion beim Öffnen, Anhang)",
      ai.get("JavaScript", 0) >= 2 and ai.get("Dokument-JavaScript", 0) == 1 and ai.get("Programmstart (Launch)", 0) >= 1
      and ai.get("Automatische Aktion (/OpenAction)", 0) == 1 and ai.get("Eingebettete Datei", 0) == 1, ai)
check("Sicherheitshinweis in der Statusleiste", "Sicherheitshinweis" in w.statusBar().currentMessage())
# JavaScript-Abschaltung nicht bestätigbar -> Öffnen abgebrochen
orig = fz.mupdf.pdf_js_supported
fz.mupdf.pdf_js_supported = lambda *_a: 1
try:
    sec.open_pdf_bytes(open(ap, "rb").read())
    js_abort = False
except sec.SecurityError:
    js_abort = True
fz.mupdf.pdf_js_supported = orig
check("JavaScript-Abschaltung nicht bestätigt -> PDF wird nicht geöffnet", js_abort)
orig = fz.mupdf.pdf_disable_js
fz.mupdf.pdf_disable_js = lambda *_a: (_ for _ in ()).throw(RuntimeError("x"))
try:
    sec.open_pdf_bytes(open(ap, "rb").read())
    js_abort2 = False
except sec.SecurityError:
    js_abort2 = True
fz.mupdf.pdf_disable_js = orig
check("Fehler beim Abschalten von JavaScript wird nicht verschluckt", js_abort2)
# Links werden nie geöffnet
opened_urls = []
from PySide6.QtGui import QDesktopServices  # noqa: E402
QDesktopServices.openUrl = staticmethod(lambda u: opened_urls.append(u) or True)
import webbrowser  # noqa: E402
webbrowser.open = lambda *a, **k: opened_urls.append(a)
w.set_tool(pe.T_VIEW)
w.click_in_view(0, fz.Point(100, 260))
w.click_in_view(0, fz.Point(100, 210))
check("Klick auf Web-Link/Programmstart-Link öffnet nichts", opened_urls == [], opened_urls)
src = "".join(open(os.path.join(ROOT, f), encoding="utf-8").read()
              for f in ("pdf_editor.py", "dialogs.py", "security.py", "boxes.py", "textengine.py", "theme.py"))
check("Quelltext: kein Öffnen von Links/Dateien (openUrl, webbrowser, startfile, shell)",
      not re.search(r"openUrl\(|webbrowser\.(open|get)\w*\(|startfile|shell=True|os\.system\(|ShellExecute",
                    src))
check("Quelltext: keine dynamische Codeausführung (eval/exec/pickle/marshal)",
      not re.search(r"\beval\(|(?<![.\w])exec\(|\bpickle\b|\bmarshal\b|__import__\(", src))
# Bereinigen entfernt aktive Inhalte nachweislich (auch in der gespeicherten Datei)
report = w._run_sanitize(dict(sec.SANITIZE_DEFAULTS))
w.path, w.disk_fp = path("aktiv_bereinigt.pdf"), None
w.save()
rb = raw_text(path("aktiv_bereinigt.pdf"))
left = [k for k in (b"/JavaScript", b"/Launch", b"/OpenAction", b"/AA", b"/EmbeddedFile", b"app.alert")
        if k in rb]
check("Bereinigen: JavaScript, Aktionen, Programmstart, Anhänge aus der Datei entfernt",
      report is not None and not report["rest"] and not left, ((report or {}).get("rest"), left))
check("Bereinigen: Anhang-Inhalt nicht mehr in der Datei", SECRET.encode() not in rb.replace(
    ("Aktive PDF " + SECRET).encode(), b"") or rb.count(SECRET.encode()) <= 1)
check("Bereinigen: Web-Link bleibt (Option «Links» aus), Text bleibt",
      any(l.get("uri") for l in fz.open(path("aktiv_bereinigt.pdf"))[0].get_links())
      and "Aktive PDF" in fz.open(path("aktiv_bereinigt.pdf"))[0].get_text())
# Option «Anhänge behalten»
w.open_file(ap)
rep2 = w._run_sanitize(dict(sec.SANITIZE_DEFAULTS, embedded=False))
check("Bereinigen-Option «Anhänge behalten» wird respektiert", w.doc.embfile_count() == 1, rep2)

# =========================================================================
print("\n== Schwärzung ==")


def redaction_pdf(name):
    d = fz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Sichtbar links " + SECRET + " rechts sichtbar", fontsize=12)
    p.insert_text((72, 130), "Andere Zeile bleibt", fontsize=12)
    pix = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 200, 100), 0)
    pix.set_rect(pix.irect, (255, 0, 0))
    p.insert_image(fz.Rect(72, 300, 272, 400), pixmap=pix)
    p.add_text_annot((80, 500), "Notiz " + SECRET)
    d.set_metadata({"title": "Titel " + SECRET, "author": "A"})
    d.set_toc([[1, "Kapitel " + SECRET, 1]])
    d.save(path(name))
    return path(name)


rp = redaction_pdf("red.pdf")
w.open_file(rp)
hit = w.doc[0].search_for(SECRET)[0]
w.redact_rect(0, hit + (-1, -1, 1, 1))
w.redact_rect(0, fz.Rect(100, 320, 180, 380))         # Teil des Bildes
w.redact_rect(0, fz.Rect(70, 480, 300, 520))          # Notiz
ANSWERS[:] = [QMessageBox.Yes]                         # Reste (Metadaten, Lesezeichen) entfernen
MSGS.clear()
w.path, w.disk_fp = path("red_out.pdf"), None
saved = w.save()
out = path("red_out.pdf")
dout = fz.open(out)
check("Geschwärzt gespeichert", saved and os.path.exists(out))
check("Geschwärzter Text: nicht extrahierbar (get_text, Suche)",
      SECRET not in dout[0].get_text() and not dout[0].search_for(SECRET))
pt = pdftotext(out)
check("Geschwärzter Text: auch mit anderem Programm (pdftotext/poppler) nicht lesbar",
      pt is None or SECRET not in pt, "pdftotext fehlt" if pt is None else "")
check("Geschwärzter Text: nirgends in Datei, Objekten, Streams, Metadaten, Lesezeichen",
      SECRET.encode() not in raw_text(out))
check("Inhalt ausserhalb der Flächen bleibt erhalten",
      "Sichtbar links" in dout[0].get_text() and "rechts sichtbar" in dout[0].get_text()
      and "Andere Zeile bleibt" in dout[0].get_text())
imgs = [x for x in range(1, dout.xref_length()) if dout.xref_get_key(x, "Subtype")[1] == "/Image"]
pix = fz.Pixmap(dout, imgs[0]) if imgs else None
inside = pix.pixel(int(pix.width * 0.5), int(pix.height * 0.5)) if pix else None
outside = pix.pixel(5, 5) if pix else None
check("Geschwärztes Bild: Pixel im Bereich ersetzt, ausserhalb erhalten",
      pix is not None and inside[:3] != (255, 0, 0) and outside[:3] == (255, 0, 0), (inside, outside))
check("Schwärzungsbericht angezeigt", any("Schwärzungsbericht" in str(m) or "kein Text mehr" in m[1] for m in MSGS))
check("Rückgängig-Verlauf nach dem Speichern gelöscht (enthielt Originalinhalt)", not w.undo_stack)

# Fehler beim Entfernen der Textfeld-Daten -> Schwärzung abgebrochen, nichts geändert
rp = redaction_pdf("red2.pdf")
w.open_file(rp)
pe.TextDialog.exec = lambda self: (self.edit.setPlainText("Box " + SECRET), QDialog.Accepted)[1]
w.add_text_at(0, fz.Point(72, 600))
before = w.doc.tobytes()
orig_strip = bx.strip_data
bx.strip_data = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("defekt"))
MSGS.clear()
n_undo = len(w.undo_stack)
w.redact_rect(0, fz.Rect(60, 590, 400, 630))
bx.strip_data = orig_strip
check("Fehler beim Entfernen der Textfeld-Daten: Schwärzung abgebrochen",
      any("Textfelds" in m[1] or "nichts geschwärzt" in m[1] for m in MSGS) and not w.redaction_regions
      and "Box " + SECRET in w.doc[0].get_text(), MSGS[-1:] if MSGS else "")
check("…und kein falscher Erfolg (Dokument unverändert, kein Rückgängig-Schritt)",
      len(w.undo_stack) == n_undo and fz.open(stream=before)[0].get_text() == w.doc[0].get_text()
      and len(w.boxes(0)) == 1)
# Prüfung nach dem Schwärzen schlägt fehl -> rückgängig, Meldung
orig_verify = sec.verify_redaction
sec.verify_redaction = lambda page, rects, digests=None: ["Text in der geschwärzten Fläche gefunden"]
MSGS.clear()
w.redact_rect(0, fz.Rect(60, 90, 400, 110))
sec.verify_redaction = orig_verify
check("Prüfung nach dem Schwärzen fehlgeschlagen: keine Erfolgsmeldung, nichts geändert",
      any("nicht bestätigt" in m[1] for m in MSGS) and SECRET in w.doc[0].get_text() and not w.redaction_regions)
# Textfeld-Daten werden zuverlässig entfernt
w.redact_rect(0, fz.Rect(60, 590, 400, 630))
leak = [x for x in bx.all_data_xrefs(w.doc) if SECRET in bx.data_text(w.doc, x)]
check("Textfeld-Daten im Bereich zuverlässig entfernt", not leak and w.redaction_regions)

# Unvollständige Schwärzung: Nutzer lehnt Entfernen ab -> nicht gespeichert
w.open_file(redaction_pdf("red3.pdf"))
w.redact_rect(0, w.doc[0].search_for(SECRET)[0] + (-1, -1, 1, 1))
ANSWERS[:] = [QMessageBox.No, QMessageBox.No]          # Reste nicht entfernen, nicht trotzdem speichern
w.path, w.disk_fp = path("red3_out.pdf"), None
w._sanitized = True
check("Unvollständige Schwärzung + «Nicht speichern»: keine Datei, kein Erfolg",
      w.save() is False and not os.path.exists(path("red3_out.pdf")))
# Prüfung der gespeicherten Datei schlägt an -> Original unverändert
open(path("red3_out.pdf"), "wb").write(b"%PDF-1.4 ORIGINAL")
ANSWERS[:] = [QMessageBox.Yes]
real_copy = w._prepared_copy
w._prepared_copy = lambda: fz.open(path("red3.pdf"))        # simuliert: ungeschwärzter Inhalt würde gespeichert
MSGS.clear()
res = w.save()
w._prepared_copy = real_copy
check("Gespeicherte Datei enthielte Reste: Speichern abgebrochen, Original unverändert",
      res is False and open(path("red3_out.pdf"), "rb").read() == b"%PDF-1.4 ORIGINAL"
      and any("NICHT gespeichert" in m[1] for m in MSGS), MSGS[-1:] if MSGS else "")
check("Keine Zwischendateien übrig", not [f for f in os.listdir(_WORK) if f.startswith(sec.TEMP_PREFIX)])

# Prüfung findet Reste in allen versteckten Bereichen
d = fz.open()
p = d.new_page()
p.insert_text((72, 72), "x")
p.add_text_annot((50, 50), "N " + SECRET)
wd = fz.Widget()
wd.rect, wd.field_type, wd.field_name, wd.field_value = fz.Rect(50, 100, 200, 120), fz.PDF_WIDGET_TYPE_TEXT, "f", SECRET
p.add_widget(wd)
p.insert_link({"kind": fz.LINK_URI, "from": fz.Rect(50, 150, 200, 170), "uri": "https://x.invalid/" + SECRET})
d.set_metadata({"title": SECRET})
d.set_toc([[1, SECRET, 1]])
d.embfile_add("e.txt", b"x", filename=SECRET + ".txt")
d = fz.open(stream=d.tobytes())          # wie eine geöffnete Datei
found, unchecked = sec.redaction_audit(d, hidden_terms=[SECRET])
places = set(found.get(SECRET, {}))
check("Restprüfung: Metadaten, Lesezeichen, Kommentare, Felder, Links, Anhang-Namen",
      {"Dokumenteigenschaften", "Lesezeichen", "Kommentare/Notizen", "Formularfelder", "Links",
       "Eingebettete Dateien (Name/Beschreibung)"} <= places, places)
# ab 1.9.0: Anhang-Inhalte werden durchsucht (Text); nicht durchsuchbare Formate als «nicht geprüft» gemeldet
d2 = fz.open()
d2.new_page().insert_text((72, 72), "x")
d2.embfile_add("t.txt", ("Inhalt " + SECRET).encode())
d2.embfile_add("b.bin", b"\x00\x01\x02" + os.urandom(64))
d2 = fz.open(stream=d2.tobytes())
found2, unchecked2 = sec.redaction_audit(d2, hidden_terms=[SECRET])
check("Restprüfung: Anhang-Inhalt (Text) wird durchsucht", "Eingebettete Datei" in found2.get(SECRET, {}),
      found2)
check("Restprüfung: nicht durchsuchbarer Anhang als «nicht geprüft» gemeldet",
      any("Binärformat" in u for u in unchecked2), unchecked2)
orig_toc = fz.Document.get_toc
fz.Document.get_toc = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("kaputt"))
found2, unchecked2 = sec.redaction_audit(d, hidden_terms=[SECRET])
fz.Document.get_toc = orig_toc
check("Restprüfung: Prüffehler werden gemeldet statt verschluckt", any("Lesezeichen" in u for u in unchecked2),
      unchecked2)

# =========================================================================
print("\n== Dateien und Windows ==")
old_t = time.time() - 3600
for name, content, age in (("alt12345", b"%PDF-1.7 rest", old_t),       # eigener alter Rest -> löschen
                           ("neu12345", b"%PDF-1.7 aktiv", None),       # gerade in Arbeit -> bleibt
                           ("fremd123", b"kein pdf", old_t)):           # gleiches Muster, fremder Inhalt -> bleibt
    open(path(sec.TEMP_PREFIX + name + ".tmp"), "wb").write(content)
    if age:
        os.utime(path(sec.TEMP_PREFIX + name + ".tmp"), (age, age))
open(path("fremd.tmp"), "w").write("x")
os.utime(path("fremd.tmp"), (old_t, old_t))
open(path(sec.TEMP_PREFIX + "zu-lang-name.tmp"), "wb").write(b"%PDF-1.7")
os.utime(path(sec.TEMP_PREFIX + "zu-lang-name.tmp"), (old_t, old_t))
n = sec.cleanup_stale_temp(_WORK)
check("Alte eigene Zwischendateien aufgeräumt, fremde/aktuelle bleiben",
      n == 1 and not os.path.exists(path(sec.TEMP_PREFIX + "alt12345.tmp"))
      and all(os.path.exists(path(f)) for f in (sec.TEMP_PREFIX + "neu12345.tmp", sec.TEMP_PREFIX + "fremd123.tmp",
                                                "fremd.tmp", sec.TEMP_PREFIX + "zu-lang-name.tmp")), n)
for f in (sec.TEMP_PREFIX + "neu12345.tmp", sec.TEMP_PREFIX + "fremd123.tmp", sec.TEMP_PREFIX + "zu-lang-name.tmp"):
    os.remove(path(f))
iss = open(os.path.join(ROOT, "installer", "setup.iss"), encoding="utf-8").read()
check("Installer: kein Autostart, keine Dienste, keine geplanten Aufgaben",
      not re.search(r"CurrentVersion\\Run|RunOnce|schtasks|sc(\.exe)? create|CreateService|Startup", iss, re.I))
check("Installer: «Nur für mich» ohne Adminrechte möglich, Programmstart ohne Adminrechte",
      "PrivilegesRequiredOverridesAllowed=dialog" in iss and "runasoriginaluser" in iss)
bp = open(os.path.join(ROOT, "build.py"), encoding="utf-8").read()
check("Programm verlangt keine Adminrechte (kein --uac-admin)", "--uac-admin" not in bp)
check("Quelltext: keine Registry-/Autostart-Schreibzugriffe",
      not re.search(r"winreg\.(SetValue|CreateKey)|CurrentVersion\\\\Run", src))
# keine vertraulichen Inhalte in Fehlermeldungen
pe._install_excepthook()
MSGS.clear()
sys.excepthook(ValueError, ValueError("Fehler mit " + SECRET), None)
check("Fehlermeldung zeigt keine Dokumentinhalte", MSGS and SECRET not in MSGS[-1][1], MSGS[-1:] if MSGS else "")
appdata = sec.app_data_dir()
files = [f for f in (os.listdir(appdata) if appdata and os.path.isdir(appdata) else [])
         if not (f.startswith("check_") and f.endswith(".svg"))]
check("Keine Log- oder sonstigen Dateien im Programmdaten-Ordner", files == [], files)
# Zwischenablage wird beim Rechtsklick nicht gelesen
reads = []
_orig_cb = QGuiApplication.clipboard
QGuiApplication.clipboard = staticmethod(lambda: reads.append(1) or _orig_cb())


class _M(pe.QMenu):
    def exec(self, *a, **k):
        return None


_real_menu = pe.QMenu
pe.QMenu = _M
w.open_file(path("gut.pdf"))
w.context_menu(0, fz.Point(50, 50), w.pos())
pe.QMenu = _real_menu
QGuiApplication.clipboard = _orig_cb
check("Zwischenablage wird beim Öffnen des Kontextmenüs nicht gelesen", reads == [])
# Manipulierte Einstellungen
s = QSettings("Timo", "PDF Editor")
backup = {k: s.value(k) for k in ("pen_width", "mark_color", "recent", "hl_width")}
s.setValue("pen_width", "abc; rm -rf")
s.setValue("hl_width", "1e309")
s.setValue("mark_color", "javascript:alert(1)")
s.setValue("recent", ["C:\\evil.exe", "x" * 10000 + ".pdf", "ok.pdf", 42])
try:
    w2 = pe.MainWindow()
    ok_settings = (w2.pen_width == 2.0 and w2.mark_color.startswith("#") and 1 <= w2.hl_width <= 40
                   and w2._recent_list() == ["ok.pdf"])
except Exception as ex:
    ok_settings = False
    print(ex)
for k, v in backup.items():
    s.remove(k) if v is None else s.setValue(k, v)
check("Manipulierte Einstellungen: kein Absturz, sichere Standardwerte", ok_settings)
# Keine Schlüssel/Zugangsdaten im Projekt
leaks = []
for dp, dn, fns in os.walk(ROOT):
    if any(x in dp for x in (".venv", "build", "dist", "output", "__pycache__", ".git")):
        continue
    for fn in fns:
        fp = os.path.join(dp, fn)
        if fn.lower().endswith((".pfx", ".p12", ".pem", ".key", ".snk")):
            leaks.append(fn)
        elif fn.endswith((".py", ".txt", ".md", ".iss", ".bat")):
            t = open(fp, encoding="utf-8", errors="replace").read()
            if re.search(r"BEGIN (RSA |EC )?PRIVATE KEY|api[_-]?key\s*=\s*['\"][A-Za-z0-9]{16,}|"
                         r"(password|passwort)\s*=\s*['\"][^'\"]{6,}['\"]", t, re.I) and "hardening_test" not in fn:
                leaks.append(fn)
check("Keine privaten Schlüssel/Zugangsdaten im Projekt", leaks == [], leaks)

# =========================================================================
print("\n== Eingaben und Stabilität ==")
bad = {"v": 1, "kind": "text", "segs": [["Hallo \ud800 Welt\x00", 0, 0, 0]], "font": {"family": "sans", "name": "\udcff"},
       "prect": [0, 0, 10, 10]}
c = bx.clean_data(bad)
check("Kaputtes Unicode in Textfeld-Daten bereinigt", c is not None and c["segs"][0][0] == "Hallo  Welt", c and c["segs"])
d = fz.open()
d.new_page()
name = bx.create(d, 0, (50, 50), {"v": 1, "kind": "text", "segs": [["x", 0, 0, 0]], "font": {"family": "sans"},
                                  "size": 12, "color": [0, 0, 0]})
xr = bx.list_boxes(d, 0)[0].xref
d.xref_set_key(xr, bx.KEY, fz.get_pdf_str("[" * 100000))
check("Tief verschachteltes JSON in Textfeld-Daten ignoriert (kein Absturz)", bx.list_boxes(d, 0) == [])
import formula as fm  # noqa: E402
try:
    fm.layout("{" * 5000 + "x" + "}" * 5000, {"family": "sans"}, 12)
    deep_ok = False
except fm.FormulaError:
    deep_ok = True
check("Formel mit 5000 Verschachtelungen: sauber abgelehnt", deep_ok)
t = time.time()
for pat in ("a" * 50000, "(" * 2000, "\\" * 3000):
    try:
        sec.purge_term(fz.open(path("gut.pdf")), pat)
    except Exception:
        pass
check("Reguläre Ausdrücke mit Benutzereingaben: kein Hänger", time.time() - t < 10, "%.1f s" % (time.time() - t))

# Normale Bearbeitung (Öffnen, Prüfprozess, Bearbeiten, Schwärzen, Bereinigen, Speichern) lief offline
after = NET_EVENTS[NET_BASE:]
check("Öffnen/Bearbeiten/Schwärzen/Speichern: kein einziger Netzwerkversuch", after == [], after[:5])

ok = sum(1 for _, c in RESULTS if c)
print("\n%d/%d Tests bestanden" % (ok, len(RESULTS)))
sys.exit(0 if ok == len(RESULTS) else 1)
