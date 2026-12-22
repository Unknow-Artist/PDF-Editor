# -*- coding: utf-8 -*-
"""
Regressionstests zu den Befunden der Sicherheitsüberprüfung (ab 1.9.1), angepasst an die Architektur 2.0
(Oberfläche ohne PDF-Engine, isolierter PDF-Dienst). Je Befund mindestens ein Test.

  B1  Jede Schwärzungsfläche wird geprüft – auch wenn auf der Seite ein eigenes Textfeld steht. NEU: Die Prüfung
      der gespeicherten Datei läuft in einem FRISCHEN Dienst-Prozess; selbst wenn der bearbeitende Dienst
      fehlerhafte/manipulierte Bytes liefert, wird nichts gespeichert.
  B2  Nicht prüfbare Inhalte gelten nie still als geprüft (fail-closed, getrennte Ausnahme, Bericht)
  B3  Eingebettete PDFs werden durchsucht (Text, Metadaten, Kommentare, Lesezeichen); passwortgeschützte/
      beschädigte/zu grosse Anhänge werden als «nicht geprüft» gemeldet; eine Entpack-Bombe belastet die
      Oberfläche nicht (Verarbeitung nur im Dienst)
  B4  Wörter aus geschwärzten Flächen werden auch in weiteren PDF-Objekten/Datenströmen gesucht
  B5  Die Oberfläche arbeitet nur mit dem im Dienst neu geschriebenen Stand; manipulierte PDFs werden im
      Dienst abgelehnt, das Programm und das vorherige Dokument bleiben
  B6  Ohne bestätigte Isolation wird nichts verarbeitet (fail-closed): ein Dienst, der eine Sandbox nur
      behauptet oder einen Fehler meldet, wird abgelehnt
  B7  Schwärzung verschiebt nachfolgenden Text nicht (Regression in MuPDF 1.28.5–1.28.7, Korrektur PDFED-001)
  B8  Änderungsnachweis über den Dateiinhalt
  B9  (ab 2.1.0) Menübefehle reichen den checked-Wert von QAction.triggered nicht als Parameter weiter
      (vorher: «Endgültig schwärzen…» über Menü/Strg+Umschalt+Q übersprang die Sicherheitsabfrage, weil
      confirm=False ankam; «Speichern unter…» brach mit TypeError ab)
  B10 (ab 2.1.0) Gedrehter Text wird gedreht gezeichnet (Korrektur PDFED-002, FreeType 2.15.0 ULABS)

Nur mit selbst erzeugten Testdateien in einem temporären Ordner. Aufruf: python tests/review_test.py
"""
import os
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-review-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox  # noqa: E402

import client  # noqa: E402
import dialogs as dg  # noqa: E402
import pdf_editor as pe  # noqa: E402
import sandbox  # noqa: E402
fz = ts.engine()                     # Prüfstand
import engine as eng  # noqa: E402

check, RESULTS = ts.check, ts.RESULTS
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


def path(n):
    return os.path.join(_WORK, n)


def D():
    return ts.snap(w)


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
_real_call = w.svc.call


def leaky_export(region, secret, page=0):
    """Simuliert einen fehlerhaften/manipulierten bearbeitenden Dienst: «export» liefert Bytes, in denen in der
    geschwärzten Fläche wieder Text steht. Die Prüfung im frischen Dienst muss das erkennen."""
    def call(op, payload=b"", timeout=None, **a):
        res, data = _real_call(op, payload, timeout, **a)
        if op == "export":
            d = fz.open(stream=data, filetype="pdf")
            d[page if page >= 0 else d.page_count - 1].insert_text((region.x0 + 1, region.y1 - 3), secret, fontsize=9)
            data = d.tobytes(garbage=3)
        return res, data
    return call


# =========================================================================
print("\n== B1: jede Fläche wird geprüft – unabhängig vom bearbeitenden Dienst ==")
S1 = "GEHEIMFLAECHE1001"
assert w.open_file(secret_doc("b1.pdf", S1))
region = D()[0].search_for(S1)[0]
w.redact_rect(0, region)
pe.TextDialog.exec = lambda self: (self.edit.setPlainText("Notiz weit weg"), QDialog.Accepted)[1]
w.add_text_at(0, fz.Point(72, 600))                          # eigenes Textfeld weit ausserhalb der Fläche
check("Ausgangslage: Fläche geschwärzt, eigenes Textfeld ausserhalb", S1 not in D()[0].get_text()
      and len(w.boxes(0)) == 1 and (w.boxes(0)[0].rect & tuple(region)).is_empty)
w.svc.call = leaky_export(region, S1)
w.path, w.source_path, w.disk_fp = path("b1_out.pdf"), None, None
ANSWERS[:] = []
MSGS.clear()
res = w.save()
w.svc.call = _real_call
check("Rest in der Fläche der GESPEICHERTEN Datei erkannt (frischer Prüf-Dienst), nichts geschrieben",
      res is False and not os.path.exists(path("b1_out.pdf"))
      and any("NICHT gespeichert" in m[1] for m in MSGS), [m[1][:90] for m in MSGS[-1:]])
pe.TextDialog.exec = lambda self: (self.edit.setPlainText("GESCHWÄRZT"), QDialog.Accepted)[1]
w.add_text_at(0, fz.Point(region.x0, region.y0 + 1))
found, unc = w._audit()
check("Eigenes Textfeld IN der Fläche ist erlaubt (kein Fund)", not found, found)
w.svc.call = leaky_export(region, S1)
res = w.save()
w.svc.call = _real_call
check("…aber fremder Text daneben in derselben Fläche wird trotzdem erkannt", res is False)
res = w.save()
check("Ohne Rest: Speichern mit Textfeldern klappt",
      res is True and S1.encode() not in open(path("b1_out.pdf"), "rb").read())
# Export einzelner Seiten wird ebenso geprüft
w.thumbs.setCurrentRow(0)
w.insert_blank(True)
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path("b1_seite.pdf"), ""))
w.thumbs.clearSelection()
w.thumbs.item(0).setSelected(True)
w.svc.call = leaky_export(region, S1)
MSGS.clear()
w.extract_pages()
w.svc.call = _real_call
check("Seiten-Export: Rest in der Fläche erkannt, Datei nicht geschrieben",
      not os.path.exists(path("b1_seite.pdf")) and any(m[0] in ("critical", "warning") and "NICHT gespeichert" in m[1]
                                                        for m in MSGS), [m[1][:80] for m in MSGS[-1:]])
w.extract_pages()
check("Seiten-Export ohne Rest: geschrieben", os.path.exists(path("b1_seite.pdf")))
w.modified = False

# =========================================================================
print("\n== B2: nicht prüfbare Inhalte ==")
S2 = "GEHEIMANHANG2002"


def with_locked_attachment(d):
    sub = fz.open()
    sub.new_page().insert_text((72, 72), "Anhang " + S2, fontsize=12)
    d.embfile_add("geschuetzt.pdf", sub.tobytes(encryption=fz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="x"))


assert w.open_file(secret_doc("b2.pdf", S2, with_locked_attachment))
w.redact_rect(0, D()[0].search_for(S2)[0])
found, unc = w._audit()
check("Passwortgeschützter Anhang erscheint als «nicht geprüft»", any("geschuetzt.pdf" in u for u in unc), unc)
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
      rep and "NICHT GEPRÜFT" in rep[0] and "NICHT VERIFIZIERBAR" in rep[0]      # Wortlaut ab 2.0.1
      and "SCHWÄRZUNG VERIFIZIERT" not in rep[0], rep[0][:200] if rep else MSGS)
check("2.0.1: Zustandsanzeige «Schwärzung nicht verifizierbar», nicht grün",
      w.redaction_state == "unverified" and "nicht verifizierbar" in w.sec_label.text()
      and "#1b7f3b" not in w.sec_label.styleSheet(), w.sec_label.text())
check("Ausnahme getrennt von Resten gespeichert", not w._accepted_residue and w._accepted_unchecked)


def harmless_attachment(d):
    d.embfile_add("notiz.txt", b"nur harmloser Inhalt")


assert w.open_file(secret_doc("b2b.pdf", S2, harmless_attachment))
w.redact_rect(0, D()[0].search_for(S2)[0])
real_verify = w._verify_saved_file


def late_failure(raw, password, expected_pages, regions):
    res = real_verify(raw, password, expected_pages, regions)
    res = dict(res)
    res["unchecked"] = list(res["unchecked"]) + ["Simulierter Prüffehler in der gespeicherten Datei"]
    return res


w._verify_saved_file = late_failure
w.path, w.source_path, w.disk_fp = path("b2b_out.pdf"), None, None
ANSWERS[:] = [QMessageBox.No]           # erst die gespeicherte Datei meldet etwas Ungeprüftes -> «Nein»
MSGS.clear()
res = w.save()
w._verify_saved_file = real_verify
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
host.embfile_add("g_gross.txt", b"A" * (eng.MAX_ATTACHMENT_SEARCH + 1024))
host.save(path("host.pdf"))
hd = fz.open(path("host.pdf"))
found, unc = eng.redaction_audit(hd, hidden_terms=list(T.values()))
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
# Entpack-Bombe: 2 GB Nullen, komprimiert wenige MB – wird nur im PDF-Dienst verarbeitet
bomb = fz.open()
bomb.new_page().insert_text((72, 72), "Bombe " + S2, fontsize=12)
bomb.embfile_add("bombe.txt", b"x")
x = next(i for i in range(1, bomb.xref_length()) if bomb.xref_get_key(i, "Type")[1] == "/EmbeddedFile")
co = zlib.compressobj(9)
chunks = [co.compress(b"\0" * (64 * 1024 * 1024)) for _ in range(32)] + [co.flush()]
bomb.update_stream(x, b"".join(chunks), compress=False)
bomb.xref_set_key(x, "Filter", "/FlateDecode")
bomb.save(path("bomb.pdf"))
del chunks, bomb
before = ts.peak_rss_kb()
MSGS.clear()
opened = w.open_file(path("bomb.pdf"))
unc_b = []
if opened:
    w.redact_rect(0, D()[0].search_for(S2)[0])
    _, unc_b = w._audit()
after = ts.peak_rss_kb()
check("Entpack-Bombe im Anhang: im Dienst abgefangen (abgelehnt oder «nicht geprüft»)",
      (not opened and MSGS) or any("bombe.txt" in u or "Anhänge" in u for u in unc_b), unc_b or MSGS[-1:])
check("…und die Oberfläche wurde nicht belastet (< 200 MB mehr Speicher)", after - before < 200 * 1024,
      "%d MB" % ((after - before) // 1024))
w.modified = False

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
w.redact_rect(0, D()[0].search_for(S4)[0])
found, unc = w._audit()
check("Rest in zusätzlichem Objekt/Datenstrom (auch UTF-16-Hex) erkannt",
      found.get(S4, {}).get("Weitere PDF-Objekte", 0) >= 3, found.get(S4))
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
chk4 = eng.pdf_residues(fz.open(path("b4_out.pdf")), [S4], True, raw4)[0] if raw4 else None
check("Nach «entfernen»: gespeichert, Begriff nirgends mehr (Objekte, Ströme, Rohdaten)", res is True and chk4 == {},
      (res, chk4, [(m[0], m[1][:50]) for m in MSGS]))
fa = fz.open()
pg = fa.new_page()
pg.insert_text((72, 100), "Vertrag Nummer", fontsize=12)
pg.insert_text((72, 300), "Vertrag bleibt hier sichtbar", fontsize=12)
fa.xref_set_key(fa.pdf_catalog(), "Vertrag", "true")                  # als PDF-Name
fa.save(path("fa.pdf"))
fd = fz.open(path("fa.pdf"))
res_fa, unc_fa = eng.pdf_residues(fd, ["Vertrag"], False)
check("Kein Fehlalarm: Wort sichtbar an anderer Stelle oder als PDF-Name", not res_fa, res_fa)
w.modified = False

# =========================================================================
print("\n== B5: Verarbeitung nur im Dienst, nur neu geschriebener Stand ==")
MARK = b"%ORIGINAL-MARKIERUNG-5005"
d = fz.open()
d.new_page().insert_text((72, 72), "Isolation", fontsize=12)
raw = d.tobytes()
raw = raw.replace(b"\n", b"\n" + MARK + b"\n", 1)
open(path("b5.pdf"), "wb").write(raw)
ok = w.open_file(path("b5.pdf"))
check("Arbeitsstand = im Dienst neu geschriebene Fassung (Originalbytes nicht übernommen)",
      ok and MARK not in w.checkpoint and w.checkpoint.startswith(b"%PDF-"), w.checkpoint[:40])
m = fz.open()
pg = m.new_page()
pg.add_text_annot((10, 10), "n")
a_x = [a.xref for a in pg.annots()][0]
refs = [a_x]
for i in range(sec.MAX_ANNOTS_PER_PAGE + 5):
    nx = m.get_new_xref()
    m.update_object(nx, "<< /Type /Annot /Subtype /Text /Rect [10 10 20 20] /Contents (n) >>")
    refs.append(nx)
m.xref_set_key(pg.xref, "Annots", "[%s]" % " ".join("%d 0 R" % r for r in refs))
m.save(path("viele.pdf"))
before_doc, before_cp = w.doc, w.checkpoint
MSGS.clear()
ok = w.open_file(path("viele.pdf"))
check("Manipulierte PDF (zu viele Anmerkungen) im Dienst abgelehnt, vorheriges Dokument bleibt",
      ok is False and w.doc is before_doc and w.checkpoint == before_cp
      and any("Anmerkungen" in m_[1] for m_ in MSGS), [m_[1][:100] for m_ in MSGS[-1:]])
check("…Programm und Dienst laufen weiter", w.svc.running and w.page_info(0) is not None)
pw_doc = fz.open()
pw_doc.new_page().insert_text((72, 72), "Geschützt 5006", fontsize=12)
pw_doc.save(path("pw.pdf"), encryption=fz.PDF_ENCRYPT_AES_256, user_pw="geheim", owner_pw="geheim")
answers_pw = ["falsch", "geheim"]
QInputDialog.getText = staticmethod(lambda *a, **k: (answers_pw.pop(0), True))
ok = w.open_file(path("pw.pdf"))
check("Passwortgeschützte PDF: falsches Passwort abgelehnt, richtiges entsperrt im Dienst",
      ok and not answers_pw and w.open_password == "geheim" and "5006" in D()[0].get_text()
      and b"/Encrypt" not in w.checkpoint)
w.modified = False

# =========================================================================
print("\n== B6: Isolation fail-closed ==")
FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_service.py")
real_cmd = sandbox.service_command
for mode, label in (("luege", "Dienst behauptet Sandbox, ist aber nicht isoliert"),
                    ("meldet_fehler", "Dienst meldet eine nicht bestandene Prüfung")):
    sandbox.service_command = lambda mode=mode: [sandbox.source_python(), "-I", FAKE, ts.ROOT, mode]
    c = client.ServiceClient()
    try:
        c.start()
        err = None
    except sandbox.SandboxError as ex:
        err = str(ex)
    finally:
        c.kill()
    check("%s: abgelehnt (SandboxError)" % label, err is not None and "Sandbox" in err, err)
w2 = pe.MainWindow()
MSGS.clear()
ok = w2.open_file(path("b5.pdf"))
sandbox.service_command = real_cmd
check("…über die Oberfläche: nichts geöffnet, verständliche Meldung, kein Rückfall",
      ok is False and w2.doc is None and any(m_[0] == "critical" and "nicht sicher gestartet" in m_[1]
                                            for m_ in MSGS), [m_[1][:100] for m_ in MSGS[-1:]])
w2.svc.kill()
ok = w2.open_file(path("b5.pdf"))
check("Mit echter Sandbox danach normal", ok is True and w2.svc.sandbox_report["level"] == sandbox.expected_level()
      if sys.platform.startswith("linux") else ok is True)
w2.modified = False
w2.svc.shutdown()

# =========================================================================
print("\n== B7: Schwärzung verschiebt keinen Text (Korrektur PDFED-001) ==")
d = fz.open()
p = d.new_page()
p.insert_text((72, 100), "Vertrag mit Musterfirma AG", fontsize=12)
x_before = [round(wd[0], 1) for wd in p.get_text("words") if wd[4] == "AG"]
eng.redact_rects(p, [p.search_for("Musterfirma")[0]])
x_after = [round(wd[0], 1) for wd in d[0].get_text("words") if wd[4] == "AG"]
check("Engine: Text nach einer geschwärzten Stelle bleibt an seiner Position", x_before == x_after,
      "%s -> %s (PyMuPDF %s / MuPDF %s)" % (x_before, x_after, fz.VersionBind, fz.VersionFitz))
d.save(path("b7.pdf"))
d = fz.open()
p = d.new_page()
p.insert_text((72, 100), "AAAA X BBBB", fontsize=12, fontname="helv")
d.save(path("b7b.pdf"))
assert w.open_file(path("b7b.pdf"))
xb = [x for x in w.words(0) if x[4] == "BBBB"][0][0]
w.redact_rect(0, D()[0].search_for("X")[0])
xa = [x for x in w.words(0) if x[4] == "BBBB"]
check("Über den Dienst: einzelnes Zeichen geschwärzt, Rest der Zeile unverändert",
      xa and abs(xa[0][0] - xb) < 0.05, (xb, xa[:1]))
w.modified = False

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

# =========================================================================
print("\n== B9: Menübefehle ohne checked-Wert (Sicherheitsabfrage beim Schwärzen) ==")
import ast  # noqa: E402
_src = open(os.path.join(os.path.dirname(pe.__file__), "pdf_editor.py"), encoding="utf-8").read()
_tree = ast.parse(_src)
_params = {}
for _c in [n for n in _tree.body if isinstance(n, ast.ClassDef)]:
    for _f in _c.body:
        if isinstance(_f, ast.FunctionDef) and len(_f.args.args) > 1:
            _params[_f.name] = [a.arg for a in _f.args.args[1:]]
_direct = []
for _n in ast.walk(_tree):
    if (isinstance(_n, ast.Call) and isinstance(_n.func, ast.Attribute) and _n.func.attr == "connect"
            and isinstance(_n.func.value, ast.Attribute) and _n.func.value.attr in ("triggered", "clicked")
            and _n.args and isinstance(_n.args[0], ast.Attribute) and isinstance(_n.args[0].value, ast.Name)
            and _n.args[0].value.id == "self" and _n.args[0].attr in _params):
        _direct.append("%s (Zeile %d)" % (_n.args[0].attr, _n.lineno))
check("Kein triggered/clicked direkt an eine Methode mit Parametern", not _direct, ", ".join(_direct))
_seen = []
_orig_apply = pe.MainWindow.apply_redaction_marks
try:
    pe.MainWindow.apply_redaction_marks = lambda self, confirm=True: _seen.append(confirm)
    _a = w._act("Test", w.apply_redaction_marks)
    _a.trigger()
finally:
    pe.MainWindow.apply_redaction_marks = _orig_apply
check("Menüaktion «Endgültig schwärzen…» ruft mit Sicherheitsabfrage auf (confirm=True)", _seen == [True], str(_seen))

# =========================================================================
print("\n== B10: Gedrehter Text (Korrektur PDFED-002) ==")
check("Engine zeichnet um 45° gedrehten Text gedreht und in richtiger Grösse", eng.rotated_text_selftest())

w.modified = False
w.svc.shutdown()
sys.exit(ts.finish(_WORK))
