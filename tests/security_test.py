# -*- coding: utf-8 -*-
"""
Automatisierte Sicherheitstests des PDF Editors.

    python tests/security_test.py

Prüft: fehlerhafte/manipulierte PDFs (inkl. Fuzzing), Grenzen für Datei-, Seiten- und
Bildgrössen, Render-Speicherschutz, sicheres Speichern, gründliches Schwärzen,
Datenschutz (Benutzername, Unterschrift, Verlauf, Löschen) und Netzwerksperre.
Läuft ohne Bildschirm (offscreen) und ohne Netzwerk.
"""
import hashlib
import os
import random
import shutil
import socket
import sys
import tempfile
import zlib
import struct

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts                               # noqa: E402
ts.allow_dev_engine()
import security as sec                                 # noqa: E402

sec.block_network()                                    # wie im echten Programm

import pdf_editor as pe                                # noqa: E402  (Oberfläche ohne PDF-Engine)
import dialogs as dg                                   # noqa: E402
import formats                                         # noqa: E402
fz = ts.engine()                                       # Prüfstand: Testdateien erzeugen/prüfen
from PySide6.QtCore import QSettings, Qt               # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog, QFileDialog  # noqa: E402
from PySide6.QtTest import QTest                       # noqa: E402

WORK = tempfile.mkdtemp(prefix="pdfeditor-sectest-")
RESULTS = []
SECRET = "GEHEIM4711"


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(58), info)


def D():
    return ts.snap(w)


def path(name):
    return os.path.join(WORK, name)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def temp_leftovers(folder):
    return [f for f in os.listdir(folder) if f.startswith(sec.TEMP_PREFIX)]


def make_pdf(name, pages=3, text="Seite"):
    d = fz.open()
    for i in range(pages):
        d.new_page().insert_text((72, 100), "%s %d" % (text, i + 1), fontsize=14)
    d.save(path(name))
    return path(name)


def leaks(pdf_path, s=SECRET):
    """Sucht das Geheimnis überall in der Datei: roh, in allen Objekten und (entpackten) Streams."""
    found = []
    if s.encode() in open(pdf_path, "rb").read():
        found.append("roh")
    d = fz.open(pdf_path)
    for x in range(1, d.xref_length()):
        try:
            if s in d.xref_object(x):
                found.append("obj%d" % x)
            if d.xref_is_stream(x) and s.encode() in (d.xref_stream(x) or b""):
                found.append("stream%d" % x)
        except Exception:
            pass
    for k, v in (d.metadata or {}).items():
        if v and s in v:
            found.append("meta:" + k)
    if any(s in e[1] for e in d.get_toc()):
        found.append("toc")
    return found


# --------------------------------------------------------------------------
app = QApplication(sys.argv)
app.setOrganizationName("Timo-Test")
app.setApplicationName("PDF Editor Test")
QSettings("Timo-Test", "PDF Editor Test").clear()
MSG = []
QMessageBox.warning = staticmethod(lambda *a, **k: MSG.append(a[2] if len(a) > 2 else "") or QMessageBox.Ok)
QMessageBox.critical = staticmethod(lambda *a, **k: MSG.append(a[2] if len(a) > 2 else "") or QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: MSG.append(a[2] if len(a) > 2 else "") or QMessageBox.Ok)
QUESTION_ANSWER = [QMessageBox.Yes]
QMessageBox.question = staticmethod(lambda *a, **k: QUESTION_ANSWER[0])


import dialogs as _dlg_mod  # noqa: E402
_dlg_mod.SanitizeDialog.exec = lambda self: 1          # Bereinigen-Dialog: mit Vorgaben annehmen
class W(pe.MainWindow):
    pass


pe.ORG, pe.APP_NAME = "Timo-Test", "PDF Editor Test"
w = W()
w.settings = QSettings("Timo-Test", "PDF Editor Test")
w.resize(1200, 800)
w.show()

print("\n== A) Fehlerhafte und manipulierte PDFs ==")
valid = make_pdf("valid.pdf", 3)
cases = {
    "leere Datei": b"",
    "Zufallsbytes": os.urandom(4000),
    "PNG mit .pdf-Endung": b"\x89PNG\r\n\x1a\n" + os.urandom(500),
    "nur PDF-Kopf": b"%PDF-1.7\n%%EOF",
    "abgeschnittene PDF": open(valid, "rb").read()[: len(open(valid, "rb").read()) // 2],
    "kaputte Objekte": b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n2 0 obj << /Kids [3 0 R 3 0 R] /Count 99999999 >> endobj\n3 0 obj << /Parent 2 0 R /MediaBox [0 0 -5 1e30] >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF",
}
for name, data in cases.items():
    p = path("bad_%d.pdf" % len(MSG))
    open(p, "wb").write(data)
    MSG.clear()
    try:
        ok = w.open_file(p)
        QTest.qWait(30)
        crashed = False
    except Exception as ex:
        ok, crashed = None, ex
    check("Defekte Datei sicher behandelt: %s" % name, crashed is False and (ok is False or ok is True),
          ("geöffnet (repariert)" if ok else "abgelehnt: " + (MSG[0].split("\n")[-1][:45] if MSG else "")))

# Fuzzing: zufällige Byte-Veränderungen einer gültigen PDF mit Text, Bild, Anmerkung
d = fz.open()
pg = d.new_page()
pg.insert_text((72, 100), "Fuzzing Basis Text " * 3, fontsize=12)
pg.draw_rect(fz.Rect(50, 150, 300, 300), color=(1, 0, 0), fill=(0, 0, 1))
pg.add_text_annot((100, 400), "Notiz")
base = d.tobytes()
random.seed(4711)
crashes, opened, refused = 0, 0, 0
for i in range(80):
    b = bytearray(base)
    for _ in range(random.randint(1, 40)):
        b[random.randrange(len(b))] = random.randrange(256)
    if i % 10 == 0:
        b = b[: random.randrange(len(b))]
    p = path("fuzz.pdf")
    open(p, "wb").write(bytes(b))
    try:
        if w.open_file(p):
            opened += 1
            w.view.render_page(0)
            w._render_thumb(0)
            w.path = path("fuzz_out.pdf")
            w._write_reported(w.path)
        else:
            refused += 1
    except Exception as ex:
        crashes += 1
        print("     Fuzz-Absturz:", type(ex).__name__, ex)
check("Fuzzing (80 manipulierte PDFs): kein Absturz", crashes == 0,
      "%d geöffnet, %d sicher abgelehnt" % (opened, refused))

print("\n== B) Grössen- und Komplexitätsgrenzen ==")
old = sec.MAX_FILE_BYTES
sec.MAX_FILE_BYTES = 100            # Testdatei ist ~700 Bytes
read_calls = []
real_open = open


def spy_open(file, mode="r", *a, **k):
    if "b" in mode and str(file).endswith("valid.pdf"):
        read_calls.append(file)
    return real_open(file, mode, *a, **k)


import builtins  # noqa: E402
builtins.open = spy_open
MSG.clear()
big_ok = w.open_file(valid)
builtins.open = real_open
sec.MAX_FILE_BYTES = old
check("Zu grosse Datei abgelehnt, ohne sie einzulesen", big_ok is False and not read_calls and "zu gross" in MSG[0])

# Die Seitengrenze gilt im PDF-Dienst (eigener Prozess): echte Überschreitung statt geänderter Grenze
dm = fz.open()
for _i in range(sec.MAX_PAGES + 1):
    dm.new_page(width=50, height=50)
dm.save(path("many.pdf"))
del dm
MSG.clear()
check("Zu viele Seiten abgelehnt (im Dienst)", w.open_file(path("many.pdf")) is False and MSG
      and "zu viele seiten" in MSG[0].lower(), MSG[0][-80:] if MSG else "")

d = fz.open()
d.new_page(width=14400, height=14400).insert_text((100, 100), "Riesige Seite", fontsize=40)
d.save(path("huge_page.pdf"))
w.open_file(path("huge_page.pdf"))
w.view.set_zoom(8.0)
w.view.render_page(0)
pm = w.view.items[0].pixmap()
px = pm.width() * pm.height()
check("Riesige Seite: Render-Speicher begrenzt", 0 < px <= sec.MAX_RENDER_PIXELS,
      "%d × %d Pixel statt %d × %d" % (pm.width(), pm.height(), 14400 * 8, 14400 * 8))


def png_header_only(w_, h_):
    def chunk(t, data):
        return struct.pack(">I", len(data)) + t + data + struct.pack(">I", zlib.crc32(t + data) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w_, h_, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00" * 100)) + chunk(b"IEND", b""))


open(path("bomb.png"), "wb").write(png_header_only(30000, 30000))
try:
    formats.sniff_image(open(path("bomb.png"), "rb").read())
    bomb = False
except formats.ImageFormatError as ex:
    bomb = "Pixel" in str(ex) or "gross" in str(ex)
check("Bild-Bombe (30000×30000 px, 200 Byte): Kennungsprüfung lehnt ab", bomb)
try:
    w._import_image_file(path("bomb.png"))
    bomb2 = False
except sec.SecurityError:
    bomb2 = True
check("…auch beim Einfügen (Prüfung im Dienst, vor dem Dekodieren)", bomb2)

oldu = sec.UNDO_BUDGET_BYTES
w.open_file(make_pdf("undo.pdf", 40, "Undo Budget " * 20))
size = len(w.checkpoint)
sec.UNDO_BUDGET_BYTES = size * 3
for i in range(10):
    w.mutate("add_note", pno=0, point=[72, 200 + i * 5], text="x%d" % i)
total = sum(map(len, w.undo_stack))
check("Rückgängig-Speicher begrenzt", total <= sec.UNDO_BUDGET_BYTES and len(w.undo_stack) >= 1,
      "%d Schritte, %d KB (Budget %d KB)" % (len(w.undo_stack), total // 1024, sec.UNDO_BUDGET_BYTES // 1024))
sec.UNDO_BUDGET_BYTES = oldu

d = fz.open()
pg = d.new_page()
pg.insert_text((72, 100), "JS-Test", fontsize=12)
d.set_metadata({})
cat = d.pdf_catalog()
js = d.get_new_xref()
d.update_object(js, "<< /S /JavaScript /JS (app.alert('x');) >>")
d.xref_set_key(cat, "OpenAction", "%d 0 R" % js)
d.save(path("js.pdf"))
check("PDF mit JavaScript öffnet ohne Ausführung", w.open_file(path("js.pdf")) is True)

print("\n== C) Sicheres Speichern ==")
orig = make_pdf("orig.pdf", 3)
h0 = sha(orig)
w.open_file(orig)
w.mutate("add_note", pno=0, point=[72, 300], text="Änderung")
real_fsync = os.fsync


def failing_fsync(fd):
    raise OSError(28, "Simulierter Fehler: Festplatte voll")


os.fsync = failing_fsync
MSG.clear()
res = w.save()
os.fsync = real_fsync
check("Fehler beim Schreiben: Original unverändert", res is False and sha(orig) == h0 and "nicht verändert" in MSG[0])
check("Fehler beim Schreiben: keine Temp-Dateien übrig", not temp_leftovers(WORK), str(temp_leftovers(WORK)))
_real_call = w.svc.call


def corrupt_export(op, payload=b"", timeout=None, **a):
    res_, data_ = _real_call(op, payload, timeout, **a)
    if op == "export":                    # fehlerhafter/manipulierter Dienst liefert kaputte Bytes
        data_ = b"%PDF-1.7\nkein gueltiger Inhalt"
    return res_, data_


w.svc.call = corrupt_export
MSG.clear()
res = w.save()
w.svc.call = _real_call
check("Defekte Ausgabe wird vor dem Ersetzen erkannt (Prüfung im frischen Dienst)",
      res is False and sha(orig) == h0 and not temp_leftovers(WORK), MSG[-1:])

real_commit = (sec._posix_commit, sec._windows_commit)   # ab 2.0.2: Ersetzen über eigene Funktion (Windows:
                                                        # über den Handle) – Verweigerung auf beiden Wegen nachbilden


def deny_replace(*_a):
    raise PermissionError(13, "Zugriff verweigert")


sec._posix_commit = sec._windows_commit = deny_replace
MSG.clear()
res = w.save()
sec._posix_commit, sec._windows_commit = real_commit
check("Schreibschutz/gesperrte Datei: Original bleibt", res is False and sha(orig) == h0
      and not temp_leftovers(WORK) and "Schreibrechte" in MSG[0])

res = w.save()
d2 = fz.open(orig)
check("Normales Speichern atomar + geprüft", res is True
      and any("Änderung" in (a.info.get("content") or "") for a in d2[0].annots()) and not temp_leftovers(WORK))

# Externe Änderung erkennen
open(orig, "ab").write(b"\n% extern geaendert\n")
h_ext = sha(orig)
QUESTION_ANSWER[0] = QMessageBox.No
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
w.mutate("add_note", pno=0, point=[72, 320], text="Noch eine")
res = w.save()
QUESTION_ANSWER[0] = QMessageBox.Yes
check("Externe Änderung erkannt, nicht überschrieben", res is False and sha(orig) == h_ext)

# Export überschreibt nicht ungefragt
os.makedirs(path("exp"), exist_ok=True)
open(path("exp/orig_Seite_001.png"), "wb").write(b"behalten")
QInputDialog.getItem = staticmethod(lambda *a, **k: (a[3][0], True))
QInputDialog.getInt = staticmethod(lambda *a, **k: (50, True))
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: path("exp"))
QUESTION_ANSWER[0] = QMessageBox.No
w.export_images()
QUESTION_ANSWER[0] = QMessageBox.Yes
check("Bild-Export überschreibt nicht ohne Rückfrage", open(path("exp/orig_Seite_001.png"), "rb").read() == b"behalten")

print("\n== D) Schwärzen entfernt Inhalte dauerhaft ==")


def secret_pdf(name):
    d = fz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Normaler Text %s Ende" % SECRET, fontsize=12)
    src = fz.open()
    sp = src.new_page(width=300, height=100)
    sp.insert_text((10, 50), "Im XObject " + SECRET, fontsize=12)
    p.show_pdf_page(fz.Rect(72, 150, 372, 250), src, 0)
    p.add_text_annot((80, 300), "Notizinhalt " + SECRET)
    wd = fz.Widget()
    wd.rect = fz.Rect(72, 400, 300, 420)
    wd.field_type = fz.PDF_WIDGET_TYPE_TEXT
    wd.field_name = "feld"
    wd.field_value = SECRET
    p.add_widget(wd)
    p.insert_link({"kind": fz.LINK_URI, "from": fz.Rect(72, 450, 300, 465), "uri": "https://x.invalid/" + SECRET})
    p.insert_text((72, 500), "TEILWEISE" + SECRET, fontsize=12)
    d.set_metadata({"title": "Titel " + SECRET, "author": "Autor"})
    d.set_toc([[1, "Kapitel " + SECRET, 1]])
    d.save(path(name))
    return path(name)


src_p = secret_pdf("geheim.pdf")
check("Ausgangslage enthält das Geheimnis", len(leaks(src_p)) >= 5, str(leaks(src_p)))
w.open_file(src_p)
for r in (fz.Rect(70, 85, 400, 105), fz.Rect(70, 150, 380, 260), fz.Rect(70, 280, 400, 320),
          fz.Rect(70, 395, 310, 425), fz.Rect(70, 445, 310, 470), fz.Rect(140, 485, 260, 505)):
    w.redact_rect(0, r)
dd = D()
pg = dd[0]
check("Notizen/Formularfelder/Links im Bereich entfernt",
      not list(pg.annots()) and not list(pg.widgets()) and not pg.get_links())
QUESTION_ANSWER[0] = QMessageBox.Yes          # Angebot «versteckte Informationen entfernen» annehmen
w.path = path("geschwaerzt.pdf")
w.disk_fp = None
w.save()
lk = leaks(path("geschwaerzt.pdf"))
check("Gespeicherte Datei enthält das Geheimnis nirgends mehr (roh, Objekte, Streams, Metadaten)",
      lk == [], str(lk))
check("Sichtbarer Rest stimmt (TEILWEISE bleibt, Geheimnis weg)",
      "TEILWEISE" in fz.open(path("geschwaerzt.pdf"))[0].get_text() and
      SECRET not in fz.open(path("geschwaerzt.pdf"))[0].get_text())

# «Alle Suchtreffer schwärzen» bereinigt zusätzlich Lesezeichen, Metadaten, Notizen und Felder auf allen Seiten
d = fz.open(src_p)
p2 = d.new_page()
p2.insert_text((72, 100), "Zweite Seite mit %s" % SECRET.lower(), fontsize=12)
p2.add_text_annot((300, 300), "Kommentar zu " + SECRET)
d.save(path("geheim2.pdf"))
w.open_file(path("geheim2.pdf"))
w.search_edit.setText(SECRET)
w.redact_all_hits()
w.path = path("geschwaerzt2.pdf")
w.disk_fp = None
w.save()
lk2 = leaks(path("geschwaerzt2.pdf"))
lk2l = leaks(path("geschwaerzt2.pdf"), SECRET.lower())
check("Alle Treffer schwärzen: auch Lesezeichen/Metadaten/Notizen (gross/klein)", not lk2 and not lk2l,
      str(lk2 + lk2l))

print("\n== E) Datenschutz ==")
w.open_file(make_pdf("priv.pdf", 1))
w.set_tool(pe.T_HIGHLIGHT)
w.add_mark(0, fz.Point(72, 95), fz.Point(200, 95), pe.T_HIGHLIGHT)
dd = D()
pg = dd[0]
titles = [a.info.get("title") for a in pg.annots()]
check("Kein Windows-Benutzername in Anmerkungen", titles and all(not t for t in titles), str(titles))
captured = {}
real_stamp = pe.make_stamp_png
pe.make_stamp_png = lambda text, color, with_date, author: captured.update(author=author) or real_stamp(text, color, with_date, author)
w.prepare_stamp("GEPRÜFT", "#2e7d32")
pe.make_stamp_png = real_stamp
check("Stempel enthält standardmässig keinen Namen", captured.get("author") == "")

# Unterschrift: nur verschlüsselt speichern (Test mit Ersatz-Verschlüsselung, da DPAPI nur unter Windows)
store = sec.app_data_dir()
shutil.rmtree(store, ignore_errors=True)
dlg = dg.SignatureDialog(None)
check("Unterschrift wird standardmässig NICHT gespeichert", not dlg.remember.isChecked()
      and not os.path.exists(store), "kein Ordner angelegt")
if sys.platform.startswith("linux"):
    # ab 2.1.0: unter Linux ohne Schlüsselbund (kein secret-tool) -> nichts gespeichert, keine Ersatzdatei
    _old_path = os.environ.get("PATH", "")
    os.environ["PATH"] = "/nonexistent"
    check("Linux ohne Schlüsselbund: Unterschrift wird nicht gespeichert (keine unverschlüsselte Datei)",
          sec.signature_storage() is None and sec.save_signature(b"\x89PNG\r\n\x1a\nX") is False
          and not os.path.exists(sec.signature_path()))
    os.environ["PATH"] = _old_path


class _WinSys:
    """Den Windows-Weg (verschlüsselte Datei) auch unter Linux prüfen: security.py sieht «win32» (nur hier)."""
    platform = "win32"

    def __getattr__(self, name):
        return getattr(sys, name)


real_sys = sec.sys
sec.sys = _WinSys()
real_p, real_u = sec.protect_bytes, sec.unprotect_bytes
sec.protect_bytes = lambda b: sec._MAGIC + bytes(x ^ 0x5A for x in b)
sec.unprotect_bytes = lambda b: bytes(x ^ 0x5A for x in b[len(sec._MAGIC):]) if b.startswith(sec._MAGIC) else None
from PySide6.QtGui import QImage  # noqa: E402
_img = QImage(40, 20, QImage.Format_ARGB32)
_img.fill(Qt.black)
png = dg.png_bytes(_img)
sec.save_signature(png)
raw = open(sec.signature_path(), "rb").read()
check("Gespeicherte Unterschrift ist verschlüsselt", raw.startswith(sec._MAGIC) and b"\x89PNG" not in raw
      and sec.load_signature() == png)
os.makedirs(store, exist_ok=True)
open(sec.legacy_signature_path(), "wb").write(png)
sec.load_signature()
check("Alte unverschlüsselte Unterschrift wird migriert und gelöscht", not os.path.exists(sec.legacy_signature_path()))
sec.protect_bytes = lambda b: None
check("Ohne Verschlüsselung wird nichts gespeichert", sec.save_signature(png) is False)
sec.protect_bytes, sec.unprotect_bytes = real_p, real_u
sec.sys = real_sys

# Verlauf abschaltbar, Netzwerkpfade werden beim Menü nicht berührt
w.settings.setValue("recent", [r"\\server\freigabe\vertrag.pdf", path("valid.pdf")])
touched = []
real_isfile = os.path.isfile
os.path.isfile = lambda p: touched.append(p) or real_isfile(p)
w._fill_recent_menu()
os.path.isfile = real_isfile
check("Verlaufsmenü greift nicht auf Netzwerkpfade zu", not any(p.startswith("\\\\") for p in touched))
w.settings.setValue("remember_recent", "false")
w.settings.setValue("recent", [])
w.open_file(path("valid.pdf"))
check("Verlauf abgeschaltet: nichts gespeichert", not w._recent_list())
w.settings.setValue("remember_recent", "true")

# Alles löschen
sec.protect_bytes = lambda b: sec._MAGIC + b
sec.save_signature(png)
sec.protect_bytes = real_p
w.settings.setValue("recent", ["a.pdf"])
w.settings.setValue("pen_color", "#123456")
pd = dg.PrivacyDialog(None, w.settings)
pd._clear_all()
w.settings.sync()
check("«Alles löschen»: Einstellungen, Verlauf, Unterschrift weg",
      not w.settings.allKeys() and not os.path.exists(sec.signature_path()))

# Keine unnötigen Schreibzugriffe beim Start
writes = []
s2 = QSettings("Timo-Test", "PDF Editor Test")
s2.setValue("theme", "light")
w.settings = s2
real_set = s2.setValue
w.settings.setValue = lambda *a: writes.append(a) or real_set(*a)
w.apply_theme("light")
check("Design unverändert: keine Registry-Schreibzugriffe", not writes, str(writes))

print("\n== F) Netzwerk ==")
try:
    socket.create_connection(("pypi.org", 443), timeout=2)
    blocked = False
except OSError as ex:
    blocked = "deaktiviert" in str(ex)
check("Netzwerkverbindungen gesperrt", blocked)
try:
    s = socket.socket()
    s.connect(("127.0.0.1", 9))
    blocked2 = False
except OSError as ex:
    blocked2 = "deaktiviert" in str(ex)
check("Auch direkte Socket-Verbindungen gesperrt", blocked2)
check("Qt-Netzwerkmodul nie geladen", "PySide6.QtNetwork" not in sys.modules)
check("Keine HTTP-/URL-Bibliotheken geladen",
      not any(m in sys.modules for m in ("urllib.request", "http.client", "requests")),
      str([m for m in ("urllib.request", "http.client", "requests") if m in sys.modules]))

# --------------------------------------------------------------------------
w.modified = False
w.svc.shutdown()
QSettings("Timo-Test", "PDF Editor Test").clear()
shutil.rmtree(WORK, ignore_errors=True)
failed = [n for n, r in RESULTS if not r]
print("\n%d/%d Tests bestanden (Sicherheitstests)" % (len(RESULTS) - len(failed), len(RESULTS)))
sys.exit(1 if failed else 0)
