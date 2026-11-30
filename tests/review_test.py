# -*- coding: utf-8 -*-
"""
Regressionstests zur Sicherheitsüberprüfung von 1.9.0 (ab 1.9.1): je Befund mindestens ein Test.

  B1  Jede Schwärzungsfläche wird geprüft – auch wenn auf der Seite ein eigenes Textfeld steht
  B2  Nicht prüfbare Inhalte gelten nie still als geprüft (fail-closed, getrennte Ausnahme, Bericht)
  B3  Eingebettete PDFs werden im Prüfprozess durchsucht (Text, Metadaten, Kommentare, Lesezeichen);
      passwortgeschützte/beschädigte/zu grosse Anhänge werden als «nicht geprüft» gemeldet
  B4  Wörter aus geschwärzten Flächen werden auch in weiteren PDF-Objekten/Datenströmen gesucht
  B5  Der Hauptprozess öffnet nur die vom Prüfprozess neu geschriebene Fassung; manipulierte PDFs
      werden im Prüfprozess abgelehnt, das Programm läuft weiter
  B6  Ohne bestätigte Ressourcenbegrenzung wird nichts verarbeitet (fail-closed)
  B7  Abhängigkeiten: Schwärzung verschiebt nachfolgenden Text nicht (Regression bei MuPDF 1.28.5/1.28.6)
  B8  Änderungsnachweis über den Dateiinhalt

Nur mit selbst erzeugten Testdateien in einem temporären Ordner. Aufruf: python tests/review_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import zlib

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
_WORK = tempfile.mkdtemp(prefix="pdfeditor-review-")
os.chdir(_WORK)

import security as sec  # noqa: E402
sec.block_network()
import pymupdf as fz  # noqa: E402
fz.TOOLS.mupdf_display_errors(False)
fz.TOOLS.mupdf_display_warnings(False)
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox  # noqa: E402

import dialogs as dg  # noqa: E402

RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(70), str(info)[:120])


app = QApplication(sys.argv)
app.setOrganizationName("TimoTest")
app.setApplicationName("PDF Editor Review")
MSGS, ANSWERS = [], []


def _q(*a, **k):
    MSGS.append(("question", a[2] if len(a) > 2 else ""))
    return ANSWERS.pop(0) if ANSWERS else QMessageBox.Yes


QMessageBox.question = staticmethod(_q)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, _n=_n, **k: (MSGS.append((_n, a[2] if len(a) > 2 else "")),
                                                                  QMessageBox.Ok)[1]))
dg.SanitizeDialog.exec = lambda self: QDialog.Rejected       # Bereinigen hier bewusst NICHT ausführen

import pdf_editor as pe  # noqa: E402


def path(n):
    return os.path.join(_WORK, n)


def secret_doc(name, secret, extra=None):
    d = fz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Kontoangabe " + secret + " Ende", fontsize=12)
    p.insert_text((72, 700), "Unbeteiligter Text", fontsize=12)
    if extra:
        extra(d)
    d.save(path(name))
    return path(name)


w = pe.MainWindow()
w.resize(1200, 800)
w.show()

# =========================================================================
print("\n== B1: jede Fläche wird geprüft, auch mit eigenem Textfeld auf der Seite ==")
S1 = "GEHEIMFLAECHE1001"
assert w.open_file(secret_doc("b1.pdf", S1))
region = w.doc[0].search_for(S1)[0]
w.redact_rect(0, region)
pe.TextDialog.exec = lambda self: (self.edit.setPlainText("Notiz weit weg"), QDialog.Accepted)[1]
w.add_text_at(0, fz.Point(72, 600))                          # eigenes Textfeld weit ausserhalb der Fläche
check("Ausgangslage: Fläche geschwärzt, eigenes Textfeld ausserhalb", S1 not in w.doc[0].get_text()
      and len(w.boxes(0)) == 1 and (w.boxes(0)[0].rect & region).is_empty)
# Fehler simulieren: in der gespeicherten Datei steht wieder Text in der Fläche
real_copy = w._prepared_copy


def leaky_copy():
    d = real_copy()
    d[0].insert_text((region.x0 + 1, region.y1 - 3), S1, fontsize=9)
    return d


w._prepared_copy = leaky_copy
w.path, w.source_path, w.disk_fp = path("b1_out.pdf"), None, None
ANSWERS[:] = []
MSGS.clear()
res = w.save()
w._prepared_copy = real_copy
check("Rest in der Fläche wird in der gespeicherten Datei erkannt (trotz Textfeld auf der Seite)",
      res is False and not os.path.exists(path("b1_out.pdf"))
      and any("NICHT gespeichert" in m[1] for m in MSGS), [m[1][:80] for m in MSGS[-1:]])
# Textfeld, das die Fläche überlappt («GESCHWÄRZT»): nur dessen Inhalt ist ausgenommen
pe.TextDialog.exec = lambda self: (self.edit.setPlainText("GESCHWÄRZT"), QDialog.Accepted)[1]
w.add_text_at(0, fz.Point(region.x0, region.y0 + 1))
found, unc = sec.redaction_audit(w.doc, [(0, region)])
check("Eigenes Textfeld IN der Fläche ist erlaubt (kein Fund)", not found, found)
w._prepared_copy = leaky_copy
res = w.save()
w._prepared_copy = real_copy
check("…aber fremder Text daneben in derselben Fläche wird trotzdem erkannt", res is False)
res = w.save()
check("Ohne Rest: Speichern mit Textfeldern klappt", res is True and S1 not in open(path("b1_out.pdf"), "rb").read().decode("latin-1"))
# Export einzelner Seiten wird ebenso geprüft
w.doc.new_page()
w._structure_changed()
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path("b1_seite.pdf"), ""))
w.thumbs.clearSelection()
w.thumbs.item(0).setSelected(True)
w._prepared_copy = real_copy
real_insert = fz.Document.insert_pdf


def leaky_insert(self, src, *a, **k):
    real_insert(self, src, *a, **k)
    self[-1].insert_text((region.x0 + 1, region.y1 - 3), S1, fontsize=9)


fz.Document.insert_pdf = leaky_insert
MSGS.clear()
w.extract_pages()
fz.Document.insert_pdf = real_insert
check("Seiten-Export: Rest in der Fläche erkannt, Datei nicht geschrieben",
      not os.path.exists(path("b1_seite.pdf")) and any(m[0] == "critical" for m in MSGS))
w.extract_pages()
check("Seiten-Export ohne Rest: geschrieben", os.path.exists(path("b1_seite.pdf")))
w.modified = False

# =========================================================================
print("\n== B2: nicht prüfbare Inhalte ==")
S2 = "GEHEIMANHANG2002"


def with_attachment(d):
    d.embfile_add("notiz.txt", ("Kontakt " + S2).encode())


assert w.open_file(secret_doc("b2.pdf", S2, with_attachment))
w.redact_rect(0, w.doc[0].search_for(S2)[0])
real_probe_att = sec.probe_attachments
sec.probe_attachments = lambda data, timeout=0: (_ for _ in ()).throw(sec.SecurityError("simulierter Fehler"))
found, unc = w._audit()
check("Fehler bei der Anhang-Prüfung erscheint als «nicht geprüft»", any("Anhänge" in u for u in unc), unc)
w.path, w.source_path, w.disk_fp = path("b2_out.pdf"), None, None
ANSWERS[:] = [QMessageBox.No]          # «Trotzdem speichern?» für nicht prüfbare Inhalte -> Nein
MSGS.clear()
res = w.save()
check("Standard: nicht geprüft -> NICHT gespeichert", res is False and not os.path.exists(path("b2_out.pdf"))
      and any("NICHT geprüft" in m[1] for m in MSGS if m[0] == "question"))
ANSWERS[:] = [QMessageBox.Yes]         # ausdrückliche Ausnahme
MSGS.clear()
res = w.save()
rep = [m[1] for m in MSGS if m[0] == "information" and "Gespeichert:" in m[1]]
check("Mit ausdrücklicher Ausnahme gespeichert", res is True and os.path.exists(path("b2_out.pdf")))
check("Bericht unterscheidet: «NICHT GEPRÜFT» getrennt, keine Vollständigkeits-Behauptung",
      rep and "NICHT GEPRÜFT" in rep[0] and "UNVOLLSTÄNDIG" in rep[0]
      and "Gespeicherte Datei vor dem Ersetzen geprüft (" not in rep[0], rep[0][:200] if rep else MSGS)
check("Ausnahme getrennt von Resten gespeichert", not w._accepted_residue and w._accepted_unchecked)
# Ein erst in der gespeicherten Datei auftretender Prüffehler wird nicht still übergangen
sec.probe_attachments = real_probe_att


def harmless_attachment(d):
    d.embfile_add("notiz.txt", b"nur harmloser Inhalt")


assert w.open_file(secret_doc("b2b.pdf", S2, harmless_attachment))
w.redact_rect(0, w.doc[0].search_for(S2)[0])
real_full = w._full_check


def late_failure(doc, regions, p=None):
    found, unc = real_full(doc, regions, p)
    if p:                                   # nur bei der Prüfung der gespeicherten Datei
        unc = unc + ["Simulierter Prüffehler in der gespeicherten Datei"]
    return found, unc


w._full_check = late_failure
w.path, w.source_path, w.disk_fp = path("b2b_out.pdf"), None, None
ANSWERS[:] = [QMessageBox.No]           # erst die gespeicherte Datei meldet etwas Ungeprüftes -> «Nein»
MSGS.clear()
res = w.save()
w._full_check = real_full
check("Prüffehler erst in der gespeicherten Datei: Rückfrage, «Nein» = nicht gespeichert",
      res is False and not os.path.exists(path("b2b_out.pdf"))
      and any(m[0] == "question" and "Simulierter Prüffehler" in m[1] for m in MSGS), [m[1][:60] for m in MSGS])
w.modified = False

# =========================================================================
print("\n== B3: eingebettete PDFs und Anhänge ==")


def sub_pdf(text=None, meta=None, note=None, toc=None, password=None):
    d = fz.open()
    p = d.new_page()
    p.insert_text((72, 72), text or "harmlos", fontsize=12)
    if meta:
        d.set_metadata({"title": meta})
    if note:
        p.add_text_annot((100, 100), note)
    if toc:
        d.set_toc([[1, toc, 1]])
    if password:
        return d.tobytes(encryption=fz.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password)
    return d.tobytes()


T = {"text": "EMBTEXT3001", "meta": "EMBMETA3002", "note": "EMBNOTE3003", "toc": "EMBTOC3004",
     "pw": "EMBPASS3005"}
host = fz.open()
host.new_page().insert_text((72, 72), "Hauptdokument", fontsize=12)
host.embfile_add("a_text.pdf", sub_pdf(text="Seite " + T["text"]))
host.embfile_add("b_meta.pdf", sub_pdf(meta="Titel " + T["meta"]))
host.embfile_add("c_note.pdf", sub_pdf(note="Kommentar " + T["note"]))
host.embfile_add("d_toc.pdf", sub_pdf(toc="Kapitel " + T["toc"]))
host.embfile_add("e_pass.pdf", sub_pdf(text=T["pw"], password="pw123"))
host.embfile_add("f_kaputt.pdf", b"%PDF-1.7\n1 0 obj << /Type /Catalog /Pages 9 0 R >> kaputt" + os.urandom(200))
host.embfile_add("g_gross.txt", b"A" * (sec.MAX_ATTACHMENT_SEARCH + 1024))
host.save(path("host.pdf"))
hd = fz.open(path("host.pdf"))
found, unc = sec.redaction_audit(hd, hidden_terms=list(T.values()))
for k in ("text", "meta", "note", "toc"):
    check("Eingebettete PDF: Geheimnis in %s gefunden" % {"text": "Seiteninhalt", "meta": "Metadaten",
                                                          "note": "Kommentar", "toc": "Lesezeichen"}[k],
          "Eingebettete Datei" in found.get(T[k], {}), found.get(T[k]))
check("Passwortgeschützte eingebettete PDF: «nicht geprüft»", any("e_pass.pdf" in u and "passwort" in u for u in unc)
      and T["pw"] not in found, [u for u in unc if "e_pass" in u])
check("Beschädigte eingebettete PDF: «nicht geprüft»", any("f_kaputt.pdf" in u for u in unc),
      [u for u in unc if "f_kaputt" in u])
check("Anhang über der Grenze: «nicht geprüft» (zu gross)", any("g_gross.txt" in u and "gross" in u for u in unc),
      [u for u in unc if "g_gross" in u])
# Entpack-Bombe: 2 GB Nullen, komprimiert wenige MB – darf den Hauptprozess nicht belasten
bomb = fz.open()
bomb.new_page().insert_text((72, 72), "Bombe", fontsize=12)
bomb.embfile_add("bombe.txt", b"x")
x = next(i for i in range(1, bomb.xref_length()) if bomb.xref_get_key(i, "Type")[1] == "/EmbeddedFile")
co = zlib.compressobj(9)
chunks = [co.compress(b"\0" * (64 * 1024 * 1024)) for _ in range(32)] + [co.flush()]
bomb.update_stream(x, b"".join(chunks), compress=False)
bomb.xref_set_key(x, "Filter", "/FlateDecode")
bomb.save(path("bomb.pdf"))
bd = fz.open(path("bomb.pdf"))
import resource  # noqa: E402
before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
found_b, unc_b = sec.redaction_audit(bd, hidden_terms=["NICHTDA"])
after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
check("Entpack-Bombe im Anhang: im Prüfprozess abgefangen, «nicht geprüft»", any("bombe.txt" in u for u in unc_b)
      or any("Anhänge" in u for u in unc_b), unc_b)
check("…und der Hauptprozess wurde nicht belastet (< 200 MB mehr Speicher)", after - before < 200 * 1024,
      "%d MB" % ((after - before) // 1024))

# =========================================================================
print("\n== B4: Wörter aus Flächen auch in weiteren PDF-Objekten ==")
S4 = "GEHEIMOBJEKT4004"


def private_objects(d):
    cat = d.pdf_catalog()
    d.xref_set_key(cat, "PrivatInfo", "(%s)" % S4)
    sx = d.get_new_xref()
    d.update_object(sx, "<< >>")
    d.update_stream(sx, ("Interne Notiz: " + S4).encode())          # komprimierter Datenstrom
    d.xref_set_key(cat, "PrivatStrom", "%d 0 R" % sx)
    hx = d.get_new_xref()
    d.update_object(hx, "<< /Wert <%s> >>" % ("FEFF" + S4.encode("utf-16-be").hex().upper()))
    d.xref_set_key(cat, "PrivatHex", "%d 0 R" % hx)


assert w.open_file(secret_doc("b4.pdf", S4, private_objects))
w.redact_rect(0, w.doc[0].search_for(S4)[0])
found, unc = w._audit()
check("Rest in zusätzlichem Objekt/Datenstrom (auch UTF-16-Hex) erkannt", found.get(S4, {}).get("Weitere PDF-Objekte", 0) >= 3,
      found.get(S4))
w.path, w.source_path, w.disk_fp = path("b4_out.pdf"), None, None
ANSWERS[:] = [QMessageBox.No, QMessageBox.No]      # nicht automatisch entfernen – mit Resten speichern? nein
MSGS.clear()
res = w.save()
check("Standard: mit Rest wird nicht gespeichert", res is False and not os.path.exists(path("b4_out.pdf")),
      [(m[0], m[1][:50]) for m in MSGS])
ANSWERS[:] = [QMessageBox.Yes]                    # «Dort ebenfalls entfernen?» -> ja
MSGS.clear()
res = w.save()
raw4 = open(path("b4_out.pdf"), "rb").read() if os.path.exists(path("b4_out.pdf")) else b""
chk4 = sec.pdf_residues(fz.open(path("b4_out.pdf")), [S4], True, path("b4_out.pdf"))[0] if raw4 else None
check("Nach «entfernen»: gespeichert, Begriff nirgends mehr (Objekte, Ströme, Rohdaten)", res is True and chk4 == {},
      (res, chk4, [(m[0], m[1][:50]) for m in MSGS]))
# keine Fehlalarme: dasselbe Wort sichtbar an anderer Stelle bzw. als PDF-Name
fa = fz.open()
pg = fa.new_page()
pg.insert_text((72, 100), "Vertrag Nummer", fontsize=12)
pg.insert_text((72, 300), "Vertrag bleibt hier sichtbar", fontsize=12)
fa.xref_set_key(fa.pdf_catalog(), "Vertrag", "true")                  # als PDF-Name
fa.save(path("fa.pdf"))
fd = fz.open(path("fa.pdf"))
res_fa, unc_fa = sec.pdf_residues(fd, ["Vertrag"], False)
check("Kein Fehlalarm: Wort sichtbar an anderer Stelle oder als PDF-Name", not res_fa, res_fa)
w.modified = False

# =========================================================================
print("\n== B5: Verarbeitung im Prüfprozess ==")
MARK = b"%ORIGINAL-MARKIERUNG-5005"
d = fz.open()
d.new_page().insert_text((72, 72), "Isolation", fontsize=12)
raw = d.tobytes()
raw = raw.replace(b"\n", b"\n" + MARK + b"\n", 1)
open(path("b5.pdf"), "wb").write(raw)
seen = []
real_open = sec.open_pdf_bytes
sec.open_pdf_bytes = lambda data: (seen.append(bytes(data[:4096])), real_open(data))[1]
ok = w.open_file(path("b5.pdf"))
sec.open_pdf_bytes = real_open
check("Hauptprozess öffnet nur die vom Prüfprozess neu geschriebene Fassung",
      ok and seen and all(MARK not in s for s in seen) and all(b"Written by MuPDF" in s for s in seen),
      [s[:40] for s in seen])
# manipulierte, harmlose PDF: zu viele Anmerkungen auf einer Seite -> im Prüfprozess abgelehnt
m = fz.open()
pg = m.new_page()
for i in range(50):
    pg.add_text_annot((10 + i, 10), "n")
m.save(path("viele.pdf"))


real_cmd = sec.probe_command
sec.probe_command = lambda: [sys.executable, "-E", "-s", "-c",
                             "import sys; sys.path.insert(0, %r); import security as s; s.MAX_ANNOTS_PER_PAGE = 10; "
                             "sys.exit(s.probe_main())" % ROOT]
assert w.open_file(path("b5.pdf"))
before_doc = w.doc
MSGS.clear()
ok = w.open_file(path("viele.pdf"))
sec.probe_command = real_cmd
check("Manipulierte PDF im Prüfprozess abgelehnt, Programm läuft, vorheriges Dokument bleibt",
      ok is False and w.doc is before_doc and any("Anmerkungen" in m_[1] for m_ in MSGS), MSGS[-1:])
# Passwortgeschützt: entsperrt wird im Prüfprozess, nicht im Hauptprozess
pw_doc = fz.open()
pw_doc.new_page().insert_text((72, 72), "Geschützt 5006", fontsize=12)
pw_doc.save(path("pw.pdf"), encryption=fz.PDF_ENCRYPT_AES_256, user_pw="geheim", owner_pw="geheim")
from PySide6.QtWidgets import QInputDialog  # noqa: E402
answers_pw = ["falsch", "geheim"]
QInputDialog.getText = staticmethod(lambda *a, **k: (answers_pw.pop(0), True))
seen.clear()
sec.open_pdf_bytes = lambda data: (seen.append(bytes(data[:4096])), real_open(data))[1]
ok = w.open_file(path("pw.pdf"))
sec.open_pdf_bytes = real_open
check("Passwortgeschützte PDF: falsches Passwort abgelehnt, richtiges entsperrt im Prüfprozess",
      ok and not answers_pw and w.open_password == "geheim" and "5006" in w.doc[0].get_text()
      and len(seen) == 1 and b"/Encrypt" not in seen[0])

# =========================================================================
print("\n== B6: Ressourcenbegrenzung fail-closed ==")
good = fz.open()
good.new_page().insert_text((72, 72), "Gut", fontsize=12)
gb = good.tobytes()
sec.probe_command = lambda: [sys.executable, "-E", "-s", "-c",
                             "import sys; sys.path.insert(0, %r); import security as s\n"
                             "def fail(*a): raise OSError('Job-Objekt (simuliert)')\n"
                             "s._limit_own_process = fail\nsys.exit(s.probe_main())" % ROOT]
try:
    sec.probe_document(gb)
    fc = None
except sec.SecurityError as ex:
    fc = str(ex)
check("Begrenzung nicht aktivierbar (simulierter Job-Objekt-Fehler): PDF abgelehnt",
      fc is not None and "Ressourcenbegrenzung" in fc, fc)
MSGS.clear()
ok = w.open_file(path("b5.pdf"))
check("…auch über die Oberfläche: nicht geöffnet, verständliche Meldung", ok is False
      and any("Ressourcenbegrenzung" in m_[1] for m_ in MSGS))
# Prüfprozess meldet Erfolg, aber ohne «limited» -> abgelehnt
fake = {"ok": True, "info": {"pages": 1, "encrypted": False, "auth": True}}
js = json.dumps(fake).encode()
script = ("import os, sys; js=%r; os.write(1, b'PDFEPROBE2\\n' + b'%%012d' %% len(js) + js + b'%%012d' %% 0); "
          "sys.exit(0)" % js)
sec.probe_command = lambda: [sys.executable, "-c", script]
try:
    sec.probe_document(gb)
    fc2 = None
except sec.SecurityError as ex:
    fc2 = str(ex)
check("Erfolgsmeldung ohne bestätigte Begrenzung (limited fehlt): abgelehnt", fc2 is not None
      and "Ressourcenbegrenzung" in fc2, fc2)
sec.probe_command = real_cmd
info, clean = sec.probe_document(gb)
check("Normalfall: Begrenzung aktiv und benannt", info.get("limited") is True and info.get("limits"), info.get("limits"))

# =========================================================================
print("\n== B7: Abhängigkeiten – Schwärzung verschiebt keinen Text ==")
d = fz.open()
p = d.new_page()
p.insert_text((72, 100), "Vertrag mit Musterfirma AG", fontsize=12)
x_before = [round(wd[0], 1) for wd in p.get_text("words") if wd[4] == "AG"]
sec.redact_rects(p, [p.search_for("Musterfirma")[0]])
x_after = [round(wd[0], 1) for wd in d[0].get_text("words") if wd[4] == "AG"]
check("Text nach einer geschwärzten Stelle bleibt an seiner Position", x_before == x_after,
      "%s -> %s (PyMuPDF %s / MuPDF %s)" % (x_before, x_after, fz.VersionBind, fz.VersionFitz))

# =========================================================================
print("\n== B8: Änderungsnachweis ==")
pf = path("fp.pdf")
open(pf, "wb").write(b"%PDF-1.7 AAAA")
fp = sec.file_fingerprint(pf)
st = os.stat(pf)
open(pf, "wb").write(b"%PDF-1.7 BBBB")                          # gleiche Grösse
os.utime(pf, ns=(st.st_atime_ns, st.st_mtime_ns))               # gleiche Änderungszeit
check("Inhalt geändert bei gleicher Grösse und Zeit: erkannt", sec.fingerprint_changed(fp, pf))
check("Unverändert: kein Fehlalarm", not sec.fingerprint_changed(sec.file_fingerprint(pf), pf))

w.modified = False
ok_n = sum(1 for _, c in RESULTS if c)
print("\n%d/%d Tests bestanden" % (ok_n, len(RESULTS)))
shutil.rmtree(_WORK, ignore_errors=True)
sys.exit(0 if ok_n == len(RESULTS) else 1)
