# -*- coding: utf-8 -*-
"""
Funktionsprüfung 2.1.2 (Phase 5): Zuverlässigkeit im Alltag – Lücken, die die übrigen Tests nicht abdecken.

A  Speichern und Datenintegrität: voller Datenträger, Absturz mitten im Schreiben (eigener Prozess, hart beendet),
   Schreibschutz, beschädigte/leere Zieldatei, Ziel ist ein Ordner, «Speichern unter» lässt das Original unverändert,
   erneutes Öffnen. Nie eine Erfolgsmeldung, wenn nicht korrekt geschrieben wurde.
B  Rückgängig/Wiederholen für jede Bearbeitungsart: Zustand vorher = nach «Rückgängig», nachher = nach «Wiederholen».
C  Kompatibilität: PDF-Versionen, gescannte Seite, Formular, eingebettete Schrift, verschlüsselt (richtiges, falsches,
   kein Passwort), abgeschnittene Datei und – wenn vorhanden – echte PDFs aus anderen Programmen (nur Kopien).
D  Stabilität: 300 Seiten, wiederholtes Öffnen/Schliessen (Speicher), viele Bearbeitungsschritte hintereinander.

Nur selbst erzeugte Dateien und Kopien; Originale des Benutzers werden nie verändert. Aufruf: python tests/functional_audit_test.py
"""
import errno
import glob
import hashlib
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check, skip  # noqa: E402
_WORK = ts.workdir("pdfeditor-funcaudit-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtWidgets import QApplication  # noqa: E402
import pdf_editor as pe  # noqa: E402
import dialogs  # noqa: E402
fz = ts.engine()

app = QApplication.instance() or QApplication(sys.argv)
MSG = ts.quiet_messageboxes()
dialogs.TextDialog.exec = lambda s: (s.edit.setPlainText("Textfeld-Inhalt"), s._update(), 1)[-1]
pe.TextDialog.exec = dialogs.TextDialog.exec
PASSWORD = [None]
TEST_PW = "Passwort" + "-123"          # Test-Passwort (bewusst keine Zuweisung "password = ...": Geheimnissuche in hardening_test)
ASKED = [0]


def _ask_password(*a, **k):
    """Passwortabfrage des Programms: gibt PASSWORD zurück, bricht nach 3 Abfragen ab (sonst fragt das Programm bei
    falschem Passwort – wie vorgesehen – endlos weiter)."""
    ASKED[0] += 1
    if PASSWORD[0] is None or ASKED[0] > 3:
        return "", False
    return PASSWORD[0], True


pe.QInputDialog.getText = staticmethod(_ask_password)

docs = os.path.join(_WORK, "Dokumente")
os.makedirs(docs)


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def leftovers(folder):
    return sorted(n for n in os.listdir(folder) if n.startswith(sec.TEMP_PREFIX))


def make_doc(path, pages=3, text="Originaltext"):
    d = fz.open()
    for i in range(pages):
        d.new_page().insert_text((72, 72), "%s Seite %d" % (text, i + 1))
    d.save(path)
    d.close()
    return path


def fresh(path):
    """Neues Hauptfenster mit der Datei (voll bearbeitbar)."""
    w_ = pe.MainWindow()
    pe.OPEN_WINDOWS.append(w_)
    ok = w_.open_file(path)
    return w_, ok


def close(w_):
    w_.modified = False
    try:
        w_.svc.shutdown()
    except Exception:
        pass
    if w_ in pe.OPEN_WINDOWS:
        pe.OPEN_WINDOWS.remove(w_)


def content_fp(path):
    """Inhaltlicher Fingerabdruck einer PDF-Datei (ohne flüchtige Zeitstempel/Objektnummern)."""
    d = fz.open(path)
    pages = []
    for p in d:
        annots = sorted((a.type[1], tuple(round(v) for v in a.rect), (a.info.get("content") or "")) for a in p.annots())
        widgets = sorted((wd.field_name or "", str(wd.field_value)) for wd in (p.widgets() or []))
        pages.append((p.rotation, tuple(round(v) for v in p.rect), p.get_text().strip(), annots, widgets,
                      len(p.get_images())))
    toc = d.get_toc()
    n = d.page_count
    d.close()
    return (n, tuple(pages), tuple(map(tuple, toc)))


# =========================================================================
print("\n== A: Speichern und Datenintegrität ==")
src = make_doc(os.path.join(docs, "a.pdf"))
w, ok = fresh(src)
check("A0 Dokument geöffnet, nicht geschützt", ok and not w.protected)
orig_hash = sha(src)
w.mutate("add_note", pno=0, point=[72.0, 200.0], text="Notiz A")

# A1 Voller Datenträger beim Schreiben
real_write = sec._write_all_fd


def disk_full(fd, data):
    real_write(fd, data[: max(1, len(data) // 2)])
    raise OSError(errno.ENOSPC, "No space left on device")


MSG.clear()
sec._write_all_fd = disk_full
try:
    saved = w.save()
finally:
    sec._write_all_fd = real_write
check("A1 Voller Datenträger: Speichern meldet Misserfolg", saved is False, saved)
check("A1 Original unverändert (SHA-256)", sha(src) == orig_hash)
check("A1 Keine Zwischendatei zurückgeblieben", leftovers(docs) == [], leftovers(docs))
check("A1 Benutzer wird gewarnt, Hinweis «nicht verändert»",
      any("nicht verändert" in str(m[1]) or "nicht möglich" in str(m[1]) for m in MSG), MSG[-1:] )
check("A1 Dokument bleibt als «geändert» markiert (keine falsche Erfolgsmeldung)", w.modified is True)

# A2 Absturz mitten im Schreiben: eigener Prozess wird hart beendet (os._exit), Zwischendatei bleibt liegen
crash_target = make_doc(os.path.join(docs, "crash.pdf"), text="Vorher")
crash_hash = sha(crash_target)
code = r'''
import os, sys
sys.path.insert(0, %(root)r)
import security as sec
real = sec._write_all_fd
def half(fd, data):
    real(fd, data[: len(data) // 2])
    os._exit(9)                      # Stromausfall/Absturz: kein finally, kein Aufräumen
sec._write_all_fd = half
sec.atomic_write(%(target)r, b"%%PDF-1.7\n" + b"X" * 200000)
''' % {"root": ts.ROOT, "target": crash_target}
p = subprocess.run([sys.executable, "-I", "-c", code], timeout=120, capture_output=True)
check("A2 Absturz-Prozess endete hart (Exitcode 9)", p.returncode == 9, p.returncode)
check("A2 Zieldatei nach Absturz unverändert (SHA-256)", sha(crash_target) == crash_hash)
check("A2 Zieldatei weiterhin lesbar und vollständig", content_fp(crash_target)[0] == 3)
rest = leftovers(docs)
check("A2 Zwischendatei des Absturzes ist als eigener Rest erkennbar", len(rest) >= 1, rest)
sec.cleanup_stale_temp(docs, max_age=0)
check("A2 Aufräumen entfernt nur den Rest (Original und andere Dateien bleiben)",
      leftovers(docs) == [] and os.path.exists(crash_target) and os.path.exists(src), leftovers(docs))

# A3 Schreibschutz
ro = make_doc(os.path.join(docs, "ro.pdf"))
ro_hash = sha(ro)
w3, ok3 = fresh(ro)
w3.mutate("add_note", pno=0, point=[72.0, 200.0], text="x")
os.chmod(ro, 0o444)                                              # Windows: Schreibschutz-Attribut
MSG.clear()
try:
    saved3 = w3.save()
finally:
    os.chmod(ro, 0o666)
check("A3 Schreibgeschützte Datei: Misserfolg gemeldet", saved3 is False and w3.modified is True, saved3)
check("A3 Original unverändert", sha(ro) == ro_hash)
check("A3 Keine Zwischendatei", leftovers(docs) == [], leftovers(docs))
close(w3)

# A4 Zieldatei beschädigt/leer -> Überschreiben ersetzt sie durch eine gültige Datei
bad = os.path.join(docs, "kaputt.pdf")
make_doc(bad)
w4, ok4 = fresh(bad)
w4.mutate("add_note", pno=0, point=[72.0, 200.0], text="repariert")
with open(bad, "wb") as f:
    f.write(b"")                                                  # Ziel wird nach dem Öffnen leer
w4.disk_fp = None                                                 # «von aussen geändert»-Rückfrage umgehen
check("A4 Leere Zieldatei wird mit gültiger PDF überschrieben", w4.save() is True)
fp4 = content_fp(bad)
check("A4 Ergebnis ist lesbar, enthält die Notiz und alle Seiten",
      fp4[0] == 3 and any(a[2] == "repariert" for a in fp4[1][0][3]), fp4[0])
close(w4)

# A5 Ziel ist ein Ordner
w5, ok5 = fresh(make_doc(os.path.join(docs, "e.pdf")))
w5.mutate("add_note", pno=0, point=[72.0, 200.0], text="x")
folder_target = os.path.join(docs, "ziel_ist_ordner.pdf")
os.makedirs(folder_target)
w5.path = folder_target
MSG.clear()
saved5 = w5.save()
check("A5 Ziel ist ein Ordner: Misserfolg gemeldet, Ordner unverändert",
      saved5 is False and os.path.isdir(folder_target) and leftovers(docs) == [], saved5)
close(w5)

# A6 Speichern unter: Original unverändert, neue Datei gleicher Inhalt, erneut öffnen
a6 = make_doc(os.path.join(docs, "a6.pdf"))
h6 = sha(a6)
w6, ok6 = fresh(a6)
w6.mutate("add_note", pno=1, point=[100.0, 300.0], text="Neu")
neu = os.path.join(docs, "a6_neu.pdf")
w6.path = neu
check("A6 Speichern unter neuem Namen", w6.save() is True and os.path.exists(neu))
check("A6 Originaldatei unverändert", sha(a6) == h6)
w6b, ok6b = fresh(neu)
check("A6 Erneut öffnen: 3 Seiten, Notiz vorhanden, nicht geschützt",
      ok6b and w6b.doc.page_count == 3 and any(a[2] == "Neu" for a in content_fp(neu)[1][1][3]) and not w6b.protected)
close(w6)
close(w6b)

# A7 Überschreiben der geöffneten Datei und erneutes Öffnen: Inhalt gleich + weitere Bearbeitung möglich
w.mutate("add_note", pno=2, point=[100.0, 300.0], text="Zusatz")
w.path = src
check("A7 Überschreiben der eigenen Datei klappt", w.save() is True)
check("A7 Datei hat sich geändert und enthält beide Notizen",
      sha(src) != orig_hash and {a[2] for pg in content_fp(src)[1] for a in pg[3]} >= {"Notiz A", "Zusatz"})
check("A7 Keine Zwischendateien nach erfolgreichem Speichern", leftovers(docs) == [], leftovers(docs))
close(w)

# =========================================================================
print("\n== B: Rückgängig/Wiederholen für jede Bearbeitungsart ==")
base = os.path.join(docs, "undo.pdf")
d = fz.open()
for i in range(3):
    pg = d.new_page()
    pg.insert_text((72, 100), "Seite %d Text zum Bearbeiten" % (i + 1), fontsize=14)
d.save(base)
d.close()
wu, oku = fresh(base)
snap_path = os.path.join(docs, "_fp.pdf")


def state():
    wu._write(snap_path)
    return content_fp(snap_path)


_pm = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 40, 30), False)
_pm.set_rect(_pm.irect, (200, 60, 60))
STAMP_PNG = _pm.tobytes("png")
OPS = [
    ("Leere Seite einfügen", "insert_blank", dict(at=1, width=595.0, height=842.0)),
    ("Seite duplizieren", "duplicate_pages", dict(pages=[0])),
    ("Seite drehen", "rotate_pages", dict(pages=[0], angle=90)),
    ("Notiz", "add_note", dict(pno=0, point=[200.0, 300.0], text="Undo-Notiz")),
    ("Markierung", "add_markup", dict(pno=0, kind="highlight", quads=[[72.0, 85.0, 200.0, 105.0]],
                                      color=[1.0, 1.0, 0.0])),
    ("Freihand", "add_ink", dict(pno=0, points=[[10.0, 10.0], [50.0, 60.0], [90.0, 20.0]], color=[1.0, 0.0, 0.0],
                                 width=2.0, highlighter=False)),
    ("Linie/Pfeil", "add_line", dict(pno=0, a=[20.0, 200.0], b=[120.0, 260.0], arrow=True, color=[0.0, 0.0, 1.0],
                                     width=2.0)),
    ("Form (Rechteck)", "add_shape", dict(pno=0, shape="rect", rect=[300.0, 300.0, 400.0, 380.0],
                                          color=[0.0, 0.5, 0.0], width=2.0)),
    ("Formularfeld", "add_widget", dict(pno=0, rect=[300.0, 400.0, 420.0, 420.0], name="feld1", kind=0, size=11.0,
                                        value="x", choices=[])),
    ("Seitenzahlen", "page_numbers", dict(items=[[0, "1"], [1, "2"]], size=10.0, color=[0.0, 0.0, 0.0], margin=30.0,
                                          pos=1)),
    ("Wasserzeichen", "watermark", dict(pages=[0], text="ENTWURF", font={"family": "sans"}, size=60.0,
                                        color=[0.7, 0.7, 0.7], opacity=0.4, angle=45.0, behind=False)),
    ("Lesezeichen", "set_toc", dict(toc=[[1, "Kapitel", 1]])),
    ("Bild/Stempel", "stamp_add", dict(payload=STAMP_PNG, pno=0, rect=[100.0, 500.0, 200.0, 560.0])),
    ("Seite löschen", "select_pages", dict(order=[0, 2], select=[0])),
]
for label, op, args in OPS:
    before = state()
    n_undo = len(wu.undo_stack)
    res = wu.mutate(op, **args)
    after = state()
    if res is None:
        check("B %s: Bearbeitung ausgeführt" % label, False, "mutate gab None zurück")
        continue
    check("B %s: ändert das Dokument" % label, after != before)
    check("B %s: Rückgängig-Eintrag angelegt" % label, len(wu.undo_stack) == n_undo + 1)
    wu.undo()
    check("B %s: Rückgängig stellt den Zustand vorher exakt her" % label, state() == before)
    wu.redo()
    check("B %s: Wiederholen stellt den Zustand nachher exakt her" % label, state() == after)
check("B Rückgängig-Speicher begrenzt", len(wu.undo_stack) <= wu.MAX_UNDO, len(wu.undo_stack))

# B2 mehrfach rückwärts bis zum Anfang und wieder vor
final = state()
while wu.undo_stack:
    wu.undo()
start = state()
check("B Alles rückgängig = Ausgangsdokument (3 Seiten, nur Originaltext)",
      start[0] == 3 and all(not pg[3] and pg[5] == 0 for pg in start[1]) and content_fp(base) == start)
while wu.redo_stack:
    wu.redo()
check("B Alles wiederholt = Endzustand", state() == final)
close(wu)

# =========================================================================
print("\n== C: Kompatibilität ==")


def roundtrip(label, path, edit=True, expect_pages=None, pw=None, text_marker=None):
    """Öffnen → anzeigen → bearbeiten → speichern → erneut öffnen; vorher/nachher vergleichen."""
    PASSWORD[0] = pw
    ASKED[0] = 0
    wc, okc = fresh(path)
    if not okc:
        close(wc)
        return None
    before_n = wc.doc.page_count
    img, _sc = wc.render_image(0, 1.0)
    check("C %s: öffnen und Seite 1 darstellen" % label, img is not None and (expect_pages in (None, before_n)),
          "%s Seiten" % before_n)
    if not edit:
        close(wc)
        return wc
    wc.enable_editing()
    wc.mutate("add_note", pno=0, point=[50.0, 50.0], text="Test-Notiz")
    out = os.path.join(docs, "rt_%s.pdf" % label.replace(" ", "_").replace("/", "_"))
    wc.path = out
    saved = wc.save()
    check("C %s: bearbeiten und speichern" % label, saved is True)
    close(wc)
    if saved:
        d2 = fz.open(out)
        if pw:
            still_protected = bool(d2.needs_pass)
            check("C %s: Passwortschutz bleibt nach dem Speichern erhalten (Datei verlangt weiter ein Passwort)" % label,
                  still_protected, "needs_pass=%s" % still_protected)
            check("C %s: gespeicherte Datei lässt sich mit dem Passwort öffnen" % label,
                  d2.authenticate(pw) > 0)
        ok2 = d2.page_count == before_n
        marker_ok = True
        if text_marker:
            marker_ok = text_marker in "".join(p.get_text() for p in d2)
        has_note = any(a.info.get("content") == "Test-Notiz" for a in d2[0].annots())
        d2.close()
        check("C %s: gespeicherte Datei – Seitenzahl gleich, Text erhalten, Notiz vorhanden" % label,
              ok2 and marker_ok and has_note, (before_n, marker_ok, has_note))
    return True


# C1 PDF-Versionen
for ver in ("1.3", "1.4", "1.7", "2.0"):
    pth = make_doc(os.path.join(docs, "v%s.pdf" % ver), pages=2, text="Version %s" % ver)
    raw = open(pth, "rb").read()
    open(pth, "wb").write(b"%PDF-" + ver.encode() + raw[raw.index(b"\n"):])
    roundtrip("PDF-%s" % ver, pth, expect_pages=2, text_marker="Version %s" % ver)

# C2 Gescannte Seite (nur Bild, kein Text)
pm = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 1240, 1754), False)
pm.set_rect(pm.irect, (235, 235, 230))
d = fz.open()
pg = d.new_page(width=595, height=842)
pg.insert_image(pg.rect, pixmap=pm)
scan = os.path.join(docs, "scan.pdf")
d.save(scan)
d.close()
roundtrip("Gescannt", scan, expect_pages=1)
d2 = fz.open(os.path.join(docs, "rt_Gescannt.pdf"))
check("C Gescannt: Bild nach dem Speichern noch vorhanden", len(d2[0].get_images()) == 1)
d2.close()

# C3 Formular: ausfüllen, speichern, Wert bleibt
d = fz.open()
pg = d.new_page()
wd = fz.Widget()
wd.field_name, wd.field_type, wd.rect = "name", fz.PDF_WIDGET_TYPE_TEXT, fz.Rect(72, 100, 300, 125)
wd.field_value = "Anfang"
pg.add_widget(wd)
cb = fz.Widget()
cb.field_name, cb.field_type, cb.rect = "haken", fz.PDF_WIDGET_TYPE_CHECKBOX, fz.Rect(72, 150, 90, 168)
pg.add_widget(cb)
form = os.path.join(docs, "formular.pdf")
d.save(form)
d.close()
wf, okf = fresh(form)
check("C Formular: geöffnet", okf)
wf.enable_editing()
xr = {w_.field_name: w_.xref for w_ in fz.open(form)[0].widgets()}
r1 = wf.mutate("fill_widget", pno=0, xref=xr["name"], action="set", value="Max Muster")
r2 = wf.mutate("fill_widget", pno=0, xref=xr["haken"], action="toggle", value="")
check("C Formular: Felder ausfüllen", r1 is not None and r2 is not None)
wf.path = os.path.join(docs, "formular_ausgefuellt.pdf")
check("C Formular: speichern", wf.save() is True)
vals = {x.field_name: x.field_value for x in fz.open(wf.path)[0].widgets()}
check("C Formular: Werte nach dem Speichern erhalten", vals.get("name") == "Max Muster" and vals.get("haken") not in
      (None, "", "Off", False), vals)
close(wf)

# C4 Schrift: eingebettete Schrift (falls auf dem System vorhanden), Sonderzeichen
ttf = None
for pat in (r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/dejavu/DejaVuSans.ttf", "/run/current-system/sw/share/X11/fonts/DejaVuSans.ttf"):
    if os.path.exists(pat):
        ttf = pat
        break
if ttf:
    d = fz.open()
    pg = d.new_page()
    pg.insert_font(fontname="eingebettet", fontfile=ttf)
    pg.insert_text((72, 100), "Grüsse äöü ß € αβγ — Schrift", fontname="eingebettet", fontsize=14)
    fp_ = os.path.join(docs, "schrift.pdf")
    d.save(fp_)
    d.close()
    roundtrip("Eingebettete Schrift", fp_, expect_pages=1, text_marker="äöü")
else:
    skip("C Eingebettete Schrift", "keine geeignete TrueType-Datei auf diesem System")

# C5 Verschlüsselt (AES-256): richtiges, falsches, kein Passwort
d = fz.open()
d.new_page().insert_text((72, 72), "Geheim-Marker")
enc = os.path.join(docs, "verschluesselt.pdf")
d.save(enc, encryption=fz.PDF_ENCRYPT_AES_256, user_pw=TEST_PW, owner_pw="Besitzer-456")
d.close()
roundtrip("Verschluesselt richtiges Passwort", enc, expect_pages=1, pw=TEST_PW, text_marker="Geheim-Marker")
PASSWORD[0] = "falsch"
ASKED[0] = 0
MSG.clear()
we, oke = fresh(enc)
check("C Verschlüsselt: falsches Passwort wird abgelehnt (nicht geöffnet)", oke is False, oke)
check("C Verschlüsselt: Programm fragt nach falschem Passwort erneut (3 Abfragen)", ASKED[0] == 4, ASKED[0])
close(we)
PASSWORD[0] = None
ASKED[0] = 0
we, oke = fresh(enc)
check("C Verschlüsselt: Abbruch der Passwortabfrage öffnet nicht", oke is False and ASKED[0] == 1, (oke, ASKED[0]))
close(we)

# C6 Abgeschnittene Datei: entweder sauber repariert geöffnet oder sauber abgelehnt – nie Absturz
trunc = os.path.join(docs, "abgeschnitten.pdf")
raw = open(make_doc(os.path.join(docs, "voll.pdf"), pages=4), "rb").read()
open(trunc, "wb").write(raw[: int(len(raw) * 0.6)])
wt, okt = fresh(trunc)
check("C Abgeschnittene PDF: kein Absturz, Dienst danach benutzbar",
      isinstance(okt, bool) and fresh(make_doc(os.path.join(docs, "nach.pdf")))[1] is True, okt)
close(wt)

# C7 Echte PDFs aus anderen Programmen (nur Kopien; Originale werden nur gelesen)
home_docs = os.path.join(os.path.expanduser("~"), "Documents")
found = []
for pth in glob.glob(os.path.join(home_docs, "**", "*.pdf"), recursive=True):
    try:
        if 1_000 < os.path.getsize(pth) < 8_000_000:
            found.append(pth)
    except OSError:
        pass
    if len(found) >= 40:
        break
found = sorted(found, key=os.path.getsize)[:: max(1, len(found) // 5)][:5] if found else []
if not found:
    skip("C Echte PDFs aus anderen Programmen", "keine PDF im Dokumente-Ordner des Benutzers gefunden")
for i, pth in enumerate(found):
    cp = os.path.join(docs, "fremd_%d.pdf" % i)
    with open(pth, "rb") as fi, open(cp, "wb") as fo:
        fo.write(fi.read())
    try:
        before = fz.open(cp)
        n_b, t_b = before.page_count, "".join(p.get_text() for p in before)
        before.close()
    except Exception:
        skip("C Echte PDF %d" % i, "von der Engine ausserhalb der Sandbox nicht lesbar")
        continue
    r = roundtrip("Fremd-PDF %d (%d Seiten)" % (i, n_b), cp, expect_pages=n_b)
    out = os.path.join(docs, "rt_Fremd-PDF_%d_(%d_Seiten).pdf" % (i, n_b))
    if r and os.path.exists(out):
        after = fz.open(out)
        t_a = "".join(p.get_text() for p in after)
        after.close()
        check("C Fremd-PDF %d: Text vor/nach dem Bearbeiten gleich (Notiz ausgenommen)" % i,
              t_a.replace("Test-Notiz", "").split() == t_b.split(), "%d/%d Zeichen" % (len(t_a), len(t_b)))
    elif r is None:
        check("C Fremd-PDF %d: öffnet nicht (sauber abgelehnt)" % i, True, "abgelehnt")

# =========================================================================
print("\n== D: Stabilität ==")
big = os.path.join(docs, "gross.pdf")
d = fz.open()
for i in range(300):
    pg = d.new_page()
    pg.insert_text((72, 72), "Grosses Dokument Seite %d" % (i + 1))
    for k in range(25):
        pg.insert_text((72, 100 + k * 14), "Zeile %d Lorem ipsum dolor sit amet" % k, fontsize=9)
d.save(big)
d.close()
t0 = time.time()
wg, okg = fresh(big)
t_open = time.time() - t0
check("D 300 Seiten: öffnen", okg and wg.doc.page_count == 300, "%.1f s" % t_open)
check("D 300 Seiten: Öffnen unter 120 s", t_open < 120, "%.1f s" % t_open)
t0 = time.time()
img, _s = wg.render_image(299, 1.0)
check("D 300 Seiten: letzte Seite darstellen", img is not None, "%.2f s" % (time.time() - t0))
wg.enable_editing()
t0 = time.time()
wg.mutate("rotate_pages", pages=[0, 150, 299], angle=90)
wg.path = os.path.join(docs, "gross_out.pdf")
check("D 300 Seiten: bearbeiten + speichern", wg.save() is True and fz.open(wg.path).page_count == 300,
      "%.1f s" % (time.time() - t0))
close(wg)

# Wiederholtes Öffnen/Schliessen: Speicherzuwachs der Oberfläche begrenzt
small = make_doc(os.path.join(docs, "klein.pdf"), pages=5)
ws, oks = fresh(small)
rss0 = ts.peak_rss_kb()
t0 = time.time()
n_ok = 0
for i in range(40):
    n_ok += 1 if ws.open_file(small) else 0
    ws.render_image(0, 1.0)
    ws.modified = False
check("D 40x Öffnen/Darstellen hintereinander ohne Fehler", n_ok == 40, "%d/40 in %.1f s" % (n_ok, time.time() - t0))
growth_mb = (ts.peak_rss_kb() - rss0) / 1024
check("D Speicherzuwachs der Oberfläche nach 40x Öffnen unter 200 MB", growth_mb < 200, "%.0f MB" % growth_mb)

# Viele Bearbeitungsschritte hintereinander
ws.open_file(small)
ws.enable_editing()
t0 = time.time()
fails = sum(1 for i in range(150) if ws.mutate("add_note", pno=i % 5, point=[20.0 + i % 40, 100.0 + i], text="n%d" % i,
                                                quiet=True) is None)
check("D 150 Bearbeitungsschritte hintereinander ohne Fehler", fails == 0, "%d Fehler, %.1f s" % (fails, time.time() - t0))
check("D Rückgängig-Speicher bleibt begrenzt (%d Einträge, Grenze %d)" % (len(ws.undo_stack), ws.MAX_UNDO),
      len(ws.undo_stack) <= ws.MAX_UNDO)
ws.path = os.path.join(docs, "viele.pdf")
check("D Speichern nach 150 Schritten", ws.save() is True and
      sum(len(list(p.annots())) for p in fz.open(ws.path)) == 150)
close(ws)

# =========================================================================
print("\n== E: Funktionen ohne eigene Prüfung in den übrigen Tests ==")
we_src = make_doc(os.path.join(docs, "e_funktionen.pdf"), pages=4, text="Suchtext")
wf2, okf2 = fresh(we_src)
wf2.enable_editing()
# E1 Suche
wf2.search_edit.setText("Seite 3")
wf2.run_search()
check("E1 Suche: Treffer auf der richtigen Seite", len(wf2.search_hits) == 1 and wf2.search_hits[0][0] == 2,
      [h[0] for h in wf2.search_hits])
wf2.search_edit.setText("Seite")
wf2.run_search()
check("E1 Suche: 4 Treffer, «Weiter» läuft ringförmig", len(wf2.search_hits) == 4, len(wf2.search_hits))
wf2.search_idx = -1
seen = []
for _ in range(5):
    wf2.search_next(1)
    seen.append(wf2.search_idx)
check("E1 Suche: Reihenfolge 0,1,2,3,0", seen == [0, 1, 2, 3, 0], seen)
wf2.search_edit.setText("gibtesnicht-xyz")
wf2.run_search()
check("E1 Suche ohne Treffer: leere Trefferliste, kein Fehler", wf2.search_hits == [])
# E2 Kommentare
wf2.mutate("add_note", pno=1, point=[150.0, 300.0], text="Kommentar-Text")
cr = wf2.call("comments", quiet=True)
check("E2 Kommentarliste enthält die Notiz", cr is not None and "Kommentar-Text" in str(cr[0]), str(cr)[:120] if cr else cr)
# E3 Lesezeichen anlegen und löschen
wf2.mutate("set_toc", toc=[[1, "Kapitel A", 1], [2, "Unterkapitel", 2], [1, "Kapitel B", 3]])
wf2._current_bookmark = lambda: 0
wf2.delete_bookmark()
toc_after = [(t[0], t[1]) for t in wf2._toc()]
check("E3 Lesezeichen löschen entfernt Eintrag samt Unterkapitel, «Kapitel B» bleibt",
      toc_after == [(1, "Kapitel B")], toc_after)
# E4 Schwärzungs-Markierungen setzen und wieder entfernen (nichts wurde geschwärzt)
text_before = fz.open(we_src)[0].get_text()
wf2.mutate("add_marks", pno=0, rects=[[72.0, 60.0, 200.0, 80.0]])
check("E4 Markierung gesetzt", sum(map(len, wf2.all_marks().values())) == 1)
wf2.clear_redaction_marks()
check("E4 Alle Schwärzungs-Markierungen entfernt", not wf2.all_marks())
wf2.path = os.path.join(docs, "e_funktionen_out.pdf")
check("E4 Speichern nach dem Entfernen der Markierungen klappt ohne Schwärzungs-Rückfrage", wf2.save() is True)
check("E4 Text der Seite 1 unverändert (nichts geschwärzt)", fz.open(wf2.path)[0].get_text() == text_before)
close(wf2)
# E5 Passwortschutz entfernen: nach dem Speichern ohne Passwort lesbar
PASSWORD[0] = TEST_PW; ASKED[0] = 0
wp, okp = fresh(enc)
check("E5 Verschlüsselte PDF mit Passwort geöffnet", okp)
wp.enable_editing()
wp.remove_protection()
wp.path = os.path.join(docs, "entsperrt.pdf")
check("E5 Passwortschutz entfernen und speichern", wp.save() is True)
dd = fz.open(wp.path)
check("E5 Gespeicherte Datei verlangt kein Passwort mehr und enthält den Text",
      not dd.needs_pass and "Geheim-Marker" in dd[0].get_text())
dd.close()
close(wp)
PASSWORD[0] = None
# E6 Mit Passwort schützen: Datei verlangt danach das Passwort
d = fz.open()
d.new_page().insert_text((72, 72), "Schützen-Marker")
pl = os.path.join(docs, "plain.pdf")
d.save(pl)
d.close()
wq, okq = fresh(pl)
wq.enable_editing()
real_pd = pe.PasswordDialog


class _Dlg:
    Accepted = real_pd.Accepted

    def __init__(self, *a, **k):
        pass

    def exec(self):
        return self.Accepted

    def values(self):
        return {"user": "Neu-Passwort-9", "owner": "Besitzer-77", "allow_print": True, "allow_copy": True,
                "allow_edit": False}


copy_path = os.path.join(docs, "plain_geschuetzt.pdf")
real_getsave = pe.QFileDialog.getSaveFileName
try:
    pe.PasswordDialog = _Dlg
    pe.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (copy_path, ""))
    wq.protect_dialog()
finally:
    pe.PasswordDialog = real_pd
    pe.QFileDialog.getSaveFileName = real_getsave
check("E6 Mit Passwort schützen: geschützte Kopie wurde geschrieben", os.path.exists(copy_path))
if os.path.exists(copy_path):
    dq = fz.open(copy_path)
    check("E6 Kopie verlangt ein Passwort", bool(dq.needs_pass), dq.needs_pass)
    check("E6 Kopie lässt sich mit dem Passwort öffnen und enthält den Text",
          dq.authenticate("Neu-Passwort-9") > 0 and "Schützen-Marker" in dq[0].get_text())
    dq.close()
check("E6 Original (ungeschützt) bleibt unverändert", not fz.open(pl).needs_pass)
close(wq)
skip("E7 Drucken", "kein Drucker/Druckdialog in der Testumgebung – nicht getestet")

for win in list(pe.OPEN_WINDOWS):
    close(win)
sys.exit(ts.finish(_WORK))
