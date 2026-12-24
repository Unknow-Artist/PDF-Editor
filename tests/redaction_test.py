# -*- coding: utf-8 -*-
"""
Schwärzungstests (ab 1.9.0): echte, dauerhafte Schwärzung (True Redaction).

Erzeugt gezielte Test-PDFs mit normalem Text, Text in Bildern, OCR-Schicht, unsichtbarem und
weissem Text, Vektorgrafiken, Kommentaren/Anmerkungen, Formularfeldern, Links, Metadaten,
überlagerten Inhaltsebenen (Text unter Bild, ausgeblendete Ebene), Alternativtexten, Strukturbaum,
privaten Anwendungsdaten, Vorschaubild, Bild mit Transparenzmaske, geteiltem Bild und einer früheren
Dateirevision. Prüft danach die gespeicherte Datei wie ein Angreifer: Text markieren/kopieren,
suchen, pdftotext, Objekte und Datenströme, Bilder extrahieren, Anmerkungen/Felder, Revisionen,
nicht referenzierte Objekte – und dass die schwarze Fläche NICHT die einzige Schutzmassnahme ist.

Nur mit erzeugten Testdateien – nie mit echten Dokumenten. Aufruf: python tests/redaction_test.py
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-redaction-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

import dialogs as dg  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()                     # Prüfstand: Testdateien erzeugen und Ergebnisse prüfen wie ein Angreifer
import engine as eng  # noqa: E402
import service as service_mod  # noqa: E402

check, RESULTS = ts.check, ts.RESULTS


def D():
    return ts.snap(w)


app = QApplication(sys.argv)
app.setOrganizationName("TimoTest")
app.setApplicationName("PDF Editor Redaction")
MSGS = []
ANSWERS = []


def _q(*a, **k):
    MSGS.append(("question", a[2] if len(a) > 2 else ""))
    return ANSWERS.pop(0) if ANSWERS else QMessageBox.Yes


QMessageBox.question = staticmethod(_q)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, _n=_n, **k: (MSGS.append((_n, a[2] if len(a) > 2 else "")),
                                                                  QMessageBox.Ok)[1]))
dg.SanitizeDialog.exec = lambda self: QDialog.Accepted


def path(n):
    return os.path.join(_WORK, n)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


# --------------------------------------------------------------------------
# Test-PDF mit allen Arten von Inhalten. Jeder Bereich hat ein eigenes Geheimnis.
# --------------------------------------------------------------------------
Z = {   # Bereich -> Rechteck (Seite 1)
    "text": fz.Rect(60, 60, 330, 90),
    "bild": fz.Rect(60, 100, 330, 160),
    "ocr": fz.Rect(60, 170, 330, 230),
    "unsichtbar": fz.Rect(60, 240, 330, 290),
    "vektor": fz.Rect(360, 60, 560, 160),
    "kommentar": fz.Rect(360, 170, 560, 230),
    "feld": fz.Rect(360, 240, 560, 290),
    "ebenen": fz.Rect(60, 300, 330, 380),
    "alt": fz.Rect(360, 300, 560, 380),
    "maske": fz.Rect(60, 400, 330, 470),
    "geteilt": fz.Rect(360, 400, 560, 470),
}
S = {   # Geheimnisse (eindeutig, damit jeder Fund zugeordnet werden kann)
    "text": "NORMALGEHEIM111", "bild": "BILDGEHEIM222", "ocr": "OCRGEHEIM333", "unsichtbar": "UNSICHTBAR444",
    "weiss": "WEISSGEHEIM445", "kommentar": "KOMMENTAR666", "freitext": "FREITEXT667", "feld": "FELDWERT777",
    "link": "LINKGEHEIM888", "unter": "UNTERBILD999", "ebene": "EBENEAUS123", "actual": "ACTUALTEXT555",
    "struktur": "STRUKTURALT556", "piece": "PIECEINFO557", "revision": "REVISION321", "maske": "MASKEGEHEIM654",
}
OUTSIDE = "AUSSERHALBBLEIBT"          # muss erhalten bleiben


def text_pixmap(text, w=600, h=120, alpha=False):
    """Bild mit gerendertem Text (Text nur als Pixel, nicht als Text)."""
    d = fz.open()
    p = d.new_page(width=w / 2, height=h / 2)
    p.insert_text((6, h / 4 + 6), text, fontsize=18)
    return p.get_pixmap(matrix=fz.Matrix(2, 2), alpha=alpha)


def build_test_pdf():
    d = fz.open()
    p = d.new_page(width=600, height=800)
    d.new_page(width=600, height=800)
    p, p2 = d[0], d[1]
    # 1) normaler Text
    p.insert_text((70, 80), "Text " + S["text"], fontsize=14)
    p.insert_text((70, 560), OUTSIDE + " Seite eins", fontsize=12)
    # 2) Text nur im Bild
    img_bild = text_pixmap(S["bild"]).tobytes("png")
    p.insert_image(Z["bild"] + (0, 0, 15, 0), stream=img_bild)      # ragt etwas hinaus -> Pixel werden ersetzt
    # 3) Scan mit OCR-Schicht (unsichtbarer Text über dem Bild)
    p.insert_image(Z["ocr"], stream=text_pixmap(S["ocr"]).tobytes("png"))
    p.insert_text((70, 205), S["ocr"], fontsize=16, render_mode=3)
    # 4) unsichtbarer und weisser Text
    p.insert_text((70, 260), S["unsichtbar"], fontsize=14, render_mode=3)
    p.insert_text((70, 280), S["weiss"], fontsize=14, color=(1, 1, 1))
    # 5) Vektorgrafik: «Unterschrift» als Kurve, die über den Bereich hinausragt + Rechteck darin
    sh = p.new_shape()
    sh.draw_bezier((370, 150), (420, 40), (480, 200), (590, 70))
    sh.finish(color=(0, 0, 0.6), width=2)
    sh.draw_rect(fz.Rect(380, 80, 420, 120))
    sh.finish(color=(0, 0, 0), fill=(0.9, 0.2, 0.2))
    sh.commit()
    # 6) Kommentare und Anmerkungen
    p.add_text_annot((380, 180), "Notiz " + S["kommentar"])
    ft = p.add_freetext_annot(fz.Rect(400, 190, 550, 220), S["freitext"], fontsize=10)
    ft.update()
    p.insert_text((380, 600), "markierter Text ausserhalb", fontsize=10)
    # 7) Formularfeld + Link
    wd = fz.Widget()
    wd.rect, wd.field_type, wd.field_name, wd.field_value = fz.Rect(370, 245, 550, 265), \
        fz.PDF_WIDGET_TYPE_TEXT, "konto", S["feld"]
    p.add_widget(wd)
    p.insert_link({"kind": fz.LINK_URI, "from": fz.Rect(370, 270, 550, 285),
                   "uri": "https://beispiel.invalid/" + S["link"]})
    # 8) Überlagerte Ebenen: Text UNTER einem deckenden Bild; Text in ausgeblendeter Ebene
    p.insert_text((70, 330), S["unter"], fontsize=16)
    grey = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 80, 20), False)
    grey.set_rect(grey.irect, (200, 200, 200))
    p.insert_image(fz.Rect(60, 310, 330, 345), stream=grey.tobytes("png"))
    ocg = d.add_ocg("Versteckt", on=False)
    p.insert_text((70, 365), S["ebene"], fontsize=14, oc=ocg)
    # 9) Alternativtext im Inhaltsstrom (/ActualText) + Strukturbaum (/Alt)
    p.insert_text((380, 320), "sichtbar", fontsize=12)          # sorgt für die Schrift-Ressource «helv»
    alt = d.get_new_xref()
    d.update_object(alt, "<<>>")
    d.update_stream(alt, ("/Span <</ActualText (%s)>> BDC BT /helv 12 Tf 1 0 0 1 380 440 Tm (Anzeige) Tj ET EMC"
                          % S["actual"]).encode())
    d.xref_set_key(p.xref, "Contents", "[%s %d 0 R]" % (" ".join("%d 0 R" % c for c in p.get_contents()), alt))
    cat = d.pdf_catalog()
    se = d.get_new_xref()
    root = d.get_new_xref()
    d.update_object(root, "<< /Type /StructTreeRoot /K %d 0 R >>" % se)
    d.update_object(se, "<< /Type /StructElem /S /Figure /P %d 0 R /Pg %d 0 R /Alt (%s) >>"
                    % (root, p.xref, S["struktur"]))
    d.xref_set_key(cat, "StructTreeRoot", "%d 0 R" % root)
    d.xref_set_key(cat, "MarkInfo", "<< /Marked true >>")
    # 10) Private Anwendungsdaten + Vorschaubild der Seite
    d.xref_set_key(p.xref, "PieceInfo", "<< /Editor << /Private (%s) >> >>" % S["piece"])
    th = d.get_new_xref()
    tpix = text_pixmap("VORSCHAU " + S["text"], 120, 40)
    d.update_object(th, "<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB "
                        "/BitsPerComponent 8 >>" % (tpix.width, tpix.height))
    d.update_stream(th, tpix.samples)
    d.xref_set_key(p.xref, "Thumb", "%d 0 R" % th)
    # 11) Bild mit Transparenzmaske: das Geheimnis steckt in der Maske
    mpix = text_pixmap(S["maske"], alpha=True)
    p.insert_image(Z["maske"] + (0, 0, 15, 0), pixmap=mpix)
    # 12) Ein Bild, das auch auf Seite 2 verwendet wird (dort NICHT geschwärzt)
    shared = text_pixmap("GETEILT 42").tobytes("png")
    xs = p.insert_image(Z["geteilt"], stream=shared)
    p2.insert_image(fz.Rect(60, 60, 330, 130), xref=xs)
    p2.insert_text((70, 200), OUTSIDE + " Seite zwei", fontsize=12)
    # Metadaten mit einem Geheimnis aus dem Text
    d.set_metadata({"title": "Akte " + S["text"], "subject": "Bericht", "author": "Test"})
    d.set_toc([[1, "Kapitel " + S["text"], 1], [1, "Anhang", 2]])
    d.save(path("basis.pdf"), garbage=0, deflate=False)
    d.close()
    # 13) Frühere Revision: zuerst mit Geheimnis gespeichert, dann inkrementell überschrieben
    d = fz.open(path("basis.pdf"))
    d[0].insert_text((70, 520), S["revision"], fontsize=12)
    d[0].add_text_annot((300, 520), "Alte Notiz " + S["revision"])      # wird in Fassung 2 gelöscht
    d.save(path("rev1.pdf"))
    d.close()
    d = ts.open_file(path("rev1.pdf"))          # vom Datenträger: inkrementelles Speichern braucht die Datei
    pg = d[0]
    hit = pg.search_for(S["revision"])[0]
    pg.add_redact_annot(hit)
    pg.apply_redactions()
    pg.insert_text((70, 520), "neue Fassung", fontsize=12)
    for an in [an for an in pg.annots() if S["revision"] in (an.info.get("content") or "")]:
        pg.delete_annot(an)
    d.save(path("rev1.pdf"), incremental=True, encryption=fz.PDF_ENCRYPT_KEEP)
    d.close()
    return path("rev1.pdf")


src = build_test_pdf()
raw_src = open(src, "rb").read()
d0 = fz.open(src)
_streams0 = b"".join((d0.xref_stream(x) or b"") for x in range(1, d0.xref_length()) if d0.xref_is_stream(x))
_missing = [k for k, s in S.items() if k not in ("bild", "ocr", "maske")
            and s.encode() not in raw_src and s.encode() not in _streams0
            and not any(s in (d0.xref_object(x) or "") for x in range(1, d0.xref_length()))]
check("Test-PDF: alle Geheimnisse vorhanden, 2 Revisionen (Ausgangslage)",
      not _missing and raw_src.count(b"startxref") == 2, _missing or "2 Revisionen")
check("Test-PDF: unsichtbarer/weisser/OCR-/Ebenen-Text extrahierbar",
      all(s in d0[0].get_text() for s in (S["ocr"], S["unsichtbar"], S["weiss"], S["unter"])))
orig_img_shared = None
for info in d0[1].get_image_info(xrefs=True):
    orig_img_shared = fz.Pixmap(d0, info["xref"]).samples
d0.close()

# --------------------------------------------------------------------------
# A) Bedienung: markieren (Vorschau) -> bestätigen -> anwenden
# --------------------------------------------------------------------------
print("\n== A) Markieren, Vorschau, Bestätigung ==")
h_src = sha(src)
w = pe.MainWindow()
w.resize(1300, 900)
w.show()
assert w.open_file(src)
v = w.view
v.set_zoom(1.0)
QTest.qWait(80)
w.set_tool(pe.T_REDACT)


def vp(x, y):
    return v.mapFromScene(v.pt_to_scene(0, fz.Point(x, y)))


def drag(r):
    a, b = vp(r.x0, r.y0), vp(r.x1, r.y1)
    QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, a)
    for i in range(1, 7):
        QTest.mouseMove(v.viewport(), a + (b - a) * i / 6)
    QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, b)


v.goto_page(0)
QTest.qWait(50)
for k, r in Z.items():
    drag(r + (-2, -2, 2, 2) if k == "ocr" else r)   # Scan-Bild: knapp darüber hinaus ziehen (Pixelrundung der Ansicht)
check("Aufziehen erstellt nur Markierungen (Vorschau)", w.mark_count() == len(Z), w.mark_count())
dd = D()
check("Vorschau: Inhalt noch vollständig vorhanden", S["text"] in dd[0].get_text()
      and len(list(dd[0].widgets())) == 1)
QTest.qWait(30)
check("Vorschau ist sichtbar markiert (dunkel schraffiert, roter Rahmen)",
      len(v.mark_items.get(0, [])) == 2 * len(Z), len(v.mark_items.get(0, [])))
check("Hinweisleiste «noch NICHT geschwärzt» mit Knopf zum Anwenden sichtbar",
      w.mark_banner.isVisible() and "NICHT geschwärzt" in w.mark_banner_label.text())
check("Markierung wird als «noch NICHT geschwärzt» erklärt",
      "NICHT geschwärzt" in (w.tooltip_at(0, Z["text"].tl + (5, 5)) or ""))
# Bearbeiten eines anderen Textblocks darf Markierungen nicht still anwenden
# Undo einer Markierung
w.undo()
check("Strg+Z entfernt die letzte Markierung", w.mark_count() == len(Z) - 1)
w.redo()
pe.TextDialog.exec = lambda self: QDialog.Accepted
w.edit_text_at(0, fz.Point(80, 556))
check("Anderer Text bearbeitet: Markierungen werden NICHT still angewendet",
      w.mark_count() == len(Z) and S["text"] in D()[0].get_text() and OUTSIDE in D()[0].get_text())
# Ablehnen der Bestätigung -> nichts geschwärzt
ANSWERS[:] = [QMessageBox.No]
MSGS.clear()
ok = w.apply_redaction_marks()
check("Bestätigung abgelehnt: nichts geschwärzt, Markierungen bleiben",
      ok is False and S["text"] in D()[0].get_text() and w.mark_count() == len(Z)
      and any("endgültig schwärzen" in m[1] for m in MSGS if m[0] == "question"))
# Speichern mit offenen Markierungen -> Rückfrage; Abbrechen = nicht gespeichert
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path("vorschau.pdf"), ""))
w.path = path("vorschau.pdf")
ANSWERS[:] = [QMessageBox.Cancel]
MSGS.clear()
res = w.save()
check("Speichern mit offenen Markierungen: Rückfrage, Abbrechen = nichts gespeichert",
      res is False and not os.path.exists(path("vorschau.pdf"))
      and any("NICHT angewendete" in m[1] for m in MSGS))
w.path = src
# Anwenden
ANSWERS[:] = [QMessageBox.Yes]
MSGS.clear()
ok = w.apply_redaction_marks()
info = [m[1] for m in MSGS if m[0] == "information"]
check("Nach Bestätigung angewendet + Sicherheitsmeldung", ok is True and w.mark_count() == 0
      and info and "Inhalt entfernt, nicht nur überdeckt" in info[-1], info[-1][:90] if info else MSGS)
check("Meldung sagt ehrlich: endgültig erst nach dem Speichern", info and "beim Speichern" in info[-1])
check("Nach dem Anwenden: Hinweisleiste verschwindet (Unterschied Markierung / angewendet)",
      not w.mark_banner.isVisible())

# --------------------------------------------------------------------------
# B) Zustand im Arbeitsspeicher nach dem Anwenden
# --------------------------------------------------------------------------
print("\n== B) Dokument nach dem Anwenden ==")
dd = D()
pg = dd[0]
txt = pg.get_text()
for k in ("text", "ocr", "unsichtbar", "weiss", "unter", "ebene"):
    check("Text entfernt: %s" % k, S[k] not in txt and not pg.search_for(S[k]))
check("Text ausserhalb bleibt erhalten", OUTSIDE in txt and OUTSIDE in dd[1].get_text())
check("Anmerkungen im Bereich entfernt (Notiz, Freitext)",
      not [a for a in pg.annots() if a.type[0] != fz.PDF_ANNOT_REDACT])
check("Formularfeld und Link entfernt", not list(pg.widgets()) and not pg.get_links())
curves = [dr for dr in pg.get_drawings() if any(it[0] == "c" for it in dr["items"])]
check("Vektor-Kurve, die in den Bereich ragte, vollständig entfernt", not curves, len(curves))
check("Keine Schwärzungs-Annotation übrig (keine blosse Überlagerung)",
      not list(pg.annots(types=[fz.PDF_ANNOT_REDACT])))

# --------------------------------------------------------------------------
# C) Speichern: als neue Datei, Original unverändert
# --------------------------------------------------------------------------
print("\n== C) Speichern ==")
OUT = path("ergebnis_geschwaerzt.pdf")
asked = []
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (asked.append(a[2] if len(a) > 2 else ""), (OUT, ""))[1])
ANSWERS[:] = []                       # alles «Ja»: neue Datei, Reste entfernen, bereinigen
MSGS.clear()
res = w.save()
check("Geschwärzt: Speichern schlägt NEUE Datei vor", res is True and asked and asked[0].endswith("_geschwaerzt.pdf")
      and any("NEUE Datei" in m[1] for m in MSGS), asked[:1])
check("Originaldatei unverändert", sha(src) == h_src)
rep = [m[1] for m in MSGS if m[0] == "information" and "Schwärzungsbericht" in m[1] or "neu geschrieben" in m[1]]
check("Schwärzungsbericht angezeigt", bool(rep))

# --------------------------------------------------------------------------
# D) Angriffe auf die gespeicherte Datei
# --------------------------------------------------------------------------
print("\n== D) Prüfung der gespeicherten Datei (wie ein Angreifer) ==")
raw = open(OUT, "rb").read()
chk = fz.open(OUT)
secret_keys = [k for k in S if k != "revision"] + ["revision"]
allstreams = b"".join((chk.xref_stream(x) or b"") for x in range(1, chk.xref_length()) if chk.xref_is_stream(x))
allobjs = "".join((chk.xref_object(x) or "") for x in range(1, chk.xref_length()))
txt_all = "".join(p.get_text() for p in chk)
for k in secret_keys:
    s = S[k]
    found = [n for n, hit in (("roh", s.encode() in raw), ("Datenstrom", s.encode() in allstreams),
                              ("Objekt", s in allobjs), ("Text", s in txt_all),
                              ("Suche", any(p.search_for(s) for p in chk)),
                              ("UTF-16", s.encode("utf-16-be") in raw + allstreams)) if hit]
    check("Geheimnis nirgends mehr: %s" % k, not found, found)
check("Strg+A/Kopieren: ganzer Seitentext ohne Geheimnisse",
      not any(S[k] in chk[0].get_text("text") for k in S))
pt = subprocess.run(["pdftotext", "-layout", OUT, "-"], capture_output=True, text=True, timeout=60).stdout \
    if shutil.which("pdftotext") else None
if pt is None:
    ts.skip("Anderes Programm (pdftotext): keine Geheimnisse", "pdftotext/poppler nicht installiert")
else:
    check("Anderes Programm (pdftotext): keine Geheimnisse, Text ausserhalb lesbar",
          not any(S[k] in pt for k in S) and OUTSIDE in pt)
check("Anmerkungen/Formularfelder: keine mit Geheimnis",
      not any(S[k] in str(a.info) for p in chk for a in p.annots() for k in S)
      and not any(S[k] in str(wd.field_value) for p in chk for wd in p.widgets() for k in S))
check("Metadaten und Lesezeichen ohne Geheimnis",
      not any(S["text"] in (v or "") for v in chk.metadata.values()) and not any(S["text"] in e[1] for e in chk.get_toc())
      and S["text"] not in (chk.get_xml_metadata() or ""))
check("Genau eine Revision, keine früheren Fassungen", raw.count(b"startxref") == 1
      and "/Prev" not in (chk.pdf_trailer() or ""), raw.count(b"startxref"))
check("Keine nicht referenzierten Objekte", not eng.file_structure_problems(raw, chk),
      eng.file_structure_problems(raw, chk))
check("Kein Vorschaubild, keine privaten Daten der Seite",
      all(chk.xref_get_key(chk[0].xref, k)[0] == "null" for k in ("Thumb", "PieceInfo")))
if shutil.which("qpdf"):
    q = subprocess.run(["qpdf", "--check", OUT], capture_output=True, text=True, timeout=60)
    check("qpdf --check: Datei strukturell in Ordnung", q.returncode in (0, 3), q.stdout[-120:])


def image_region_variance(doc, page, rect):
    """Streuung der Bildpixel innerhalb einer Fläche – direkt aus den Bilddaten (ohne Überlagerung)."""
    out = []
    for inf in page.get_image_info(xrefs=True):
        bb = fz.Rect(inf["bbox"])
        if not inf["xref"] or (bb & rect).is_empty:
            continue
        pm = fz.Pixmap(doc, inf["xref"])
        if pm.alpha:
            pm = fz.Pixmap(pm, 0)
        sx, sy = pm.width / bb.width, pm.height / bb.height
        ir = (rect & bb) - (bb.x0, bb.y0, bb.x0, bb.y0)
        vals = set()
        for y in range(int(ir.y0 * sy) + 1, int(ir.y1 * sy) - 1, 2):
            for x in range(int(ir.x0 * sx) + 1, int(ir.x1 * sx) - 1, 2):
                vals.add(pm.pixel(x, y)[:3])
        out.append((inf["xref"], len(vals)))
    return out


var = image_region_variance(chk, chk[0], Z["bild"] + (2, 2, -2, -2))
check("Bild teilweise geschwärzt: Text-Pixel im Bereich aus den Bilddaten entfernt",
      var and all(n <= 2 for _, n in var), var)
var = image_region_variance(chk, chk[0], Z["ocr"] + (2, 2, -2, -2))
check("Bild ganz in der Fläche (Scan): vollständig aus der Datei entfernt", var == [], var)
# Transparenzmaske: Geheimnis darf auch dort nicht mehr stehen
mask_ok = None
for inf in chk[0].get_image_info(xrefs=True):
    if inf["xref"] and not (fz.Rect(inf["bbox"]) & Z["maske"]).is_empty:
        smask = chk.xref_get_key(inf["xref"], "SMask")
        if smask[0] == "xref":
            m = fz.Pixmap(chk, int(smask[1].split()[0]))
            vals = {m.pixel(x, y)[0] for y in range(5, m.height - 5, 3) for x in range(5, m.width - 5, 3)}
            mask_ok = len(vals) <= 2
        else:
            mask_ok = "keine Maske mehr"
check("Bild mit Transparenzmaske: Geheimnis auch in der Maske entfernt", mask_ok in (True, "keine Maske mehr"),
      mask_ok)
pm2 = None
for inf in chk[1].get_image_info(xrefs=True):
    pm2 = fz.Pixmap(chk, inf["xref"]).samples
check("Geteiltes Bild: auf der nicht geschwärzten Seite 2 unverändert", pm2 == orig_img_shared)
# pdfimages: alle Bilder extrahieren und keines darf noch das unveränderte Originalbild sein
if shutil.which("pdfimages"):
    os.makedirs(path("imgs"), exist_ok=True)
    subprocess.run(["pdfimages", "-png", "-f", "1", "-l", "1", OUT, path("imgs/i")], timeout=60)
    orig_digests = set()
    ds = fz.open(src)
    for inf in ds[0].get_image_info(hashes=True):
        if any(not (fz.Rect(inf["bbox"]) & r).is_empty for k, r in Z.items() if k != "geteilt"):
            orig_digests.add(bytes(inf["digest"]).hex())
    new_digests = {bytes(inf["digest"]).hex() for inf in chk[0].get_image_info(hashes=True)}
    check("Extrahierte Bilder: kein Originalbild aus geschwärzten Flächen mehr", not (orig_digests & new_digests)
          and len(os.listdir(path("imgs"))) > 0, "%d Bilder extrahiert" % len(os.listdir(path("imgs"))))


# Nachweis: keine blosse Überlagerung – schwarze Flächen entfernen, dann ist trotzdem nichts sichtbar/lesbar
def without_black_fills(p_in, p_out):
    d = fz.open(p_in)
    pg = d[0]
    for x in pg.get_contents():
        b = d.xref_stream(x)
        # so zeichnet MuPDF die Schwärzungsfläche: q [0 0 0 rg/RG] <x y w h> re [h] [0 0 0 rg/RG] B Q
        b = re.sub(rb"q\s+(?:0 0 0 (?:rg|RG)\s+){0,2}(?:[-\d.]+\s+){4}re\s+(?:h\s+)?"
                   rb"(?:0 0 0 (?:rg|RG)\s+){0,2}[Bf]\*?\s+Q", b"", b)
        d.update_stream(x, b)
    d.save(p_out)
    return fz.open(p_out)


nb = without_black_fills(OUT, path("ohne_schwarz.pdf"))
fills_left = [dr for dr in nb[0].get_drawings() if dr.get("fill") == (0.0, 0.0, 0.0)
              and any(abs(fz.Rect(dr["rect"]).x0 - r.x0) < 1 and abs(fz.Rect(dr["rect"]).y0 - r.y0) < 1
                      for r in Z.values())]
check("Nachweis: schwarze Flächen entfernt", not fills_left, len(fills_left))
t_nb = nb[0].get_text()
check("Nachweis: ohne schwarze Flächen kein Geheimnis lesbar", not any(S[k] in t_nb for k in S))
pix = nb[0].get_pixmap(dpi=72, clip=Z["text"])
dark = sum(1 for y in range(pix.height) for x in range(pix.width) if max(pix.pixel(x, y)[:3]) < 100)
check("Nachweis: ohne schwarze Fläche ist der Text-Bereich leer (keine Glyphen)", dark == 0, "%d dunkle Pixel" % dark)
var_nb = image_region_variance(nb, nb[0], Z["bild"] + (2, 2, -2, -2))
check("Nachweis: ohne schwarze Fläche ist das Bild im Bereich leer", var_nb and all(n <= 2 for _, n in var_nb), var_nb)

# --------------------------------------------------------------------------
# E) Alle Suchtreffer schwärzen: Markieren -> Bestätigen -> Begriff überall weg
# --------------------------------------------------------------------------
print("\n== E) Alle Suchtreffer schwärzen ==")
d = fz.open()
p = d.new_page()
p.insert_text((72, 100), "Vertrag mit Muster" + "firma AG", fontsize=12)
p.add_text_annot((300, 300), "Rückfrage an Musterfirma")
d.set_metadata({"title": "Musterfirma Vertrag", "keywords": "musterfirma"})
d.set_toc([[1, "Musterfirma", 1]])
d.embfile_add("notiz.txt", "Kontakt Musterfirma".encode())
d.new_page().insert_text((72, 100), "Seite 2 MUSTERFIRMA", fontsize=12)
d.save(path("suche.pdf"))
assert w.open_file(path("suche.pdf"))
w.search_edit.setText("Musterfirma")
ANSWERS[:] = [QMessageBox.No]            # zuerst nur markieren
w.redact_all_hits()
check("Suchtreffer werden zuerst nur markiert", w.mark_count() >= 2 and "Musterfirma" in D()[0].get_text())
ANSWERS[:] = [QMessageBox.Yes]
w.apply_redaction_marks()
OUT2 = path("suche_geschwaerzt.pdf")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (OUT2, ""))
ANSWERS[:] = []
MSGS.clear()
w.save()
if not os.path.exists(OUT2):
    print("     Meldungen:", MSGS[-4:])
raw2 = open(OUT2, "rb").read().lower() if os.path.exists(OUT2) else b"musterfirma"
c2 = fz.open(OUT2)
blob2 = raw2 + b"".join((c2.xref_stream(x) or b"").lower() for x in range(1, c2.xref_length()) if c2.xref_is_stream(x))
check("Begriff überall weg (Text, Notiz, Metadaten, Lesezeichen, Anhang, gross/klein)",
      b"musterfirma" not in blob2 and not any(p.search_for("Musterfirma") for p in c2), "")

# --------------------------------------------------------------------------
# F) Fehlerfälle: nicht bestätigte Schwärzung wird nie als sicher gemeldet
# --------------------------------------------------------------------------
print("\n== F) Fehlerfälle ==")
assert w.open_file(src)
w.set_tool(pe.T_REDACT)
w.mark_redaction(0, Z["text"])
# 1) Im PDF-Dienst selbst (als Einheit im Prüfstand): Prüfung schlägt fehl -> Fehler «redaction», der letzte
#    bestätigte Stand gilt weiter (transaktional), nichts wird als sicher gemeldet.
U = service_mod.Service()
_rid = [0]


def H(op, payload=b"", **a):
    _rid[0] += 1
    return service_mod.handle(U, {"id": _rid[0], "op": op, "args": a}, payload)


r_open, cp_open, _ = H("open", open(src, "rb").read(), password=None)
r_mark, cp_mark, _ = H("add_marks", pno=0, rects=[list(Z["text"])])
orig_verify = eng.verify_redaction
eng.verify_redaction = lambda page, rects, digests=None: ["Text in der geschwärzten Fläche gefunden"]
try:
    r_app, cp_app, _ = H("apply_redactions", terms=[])
finally:
    eng.verify_redaction = orig_verify
check("Dienst: fehlgeschlagene Prüfung -> Fehler «redaction», kein neuer Stand",
      r_open["ok"] and r_mark["ok"] and not r_app["ok"] and r_app["error"]["code"] == "redaction"
      and "nicht bestätigt" in r_app["error"]["message"] and cp_app == b"", r_app.get("error"))
check("Dienst: Stand zurückgesetzt (Text und Markierung noch da)",
      U.checkpoint == cp_mark and S["text"] in U.doc[0].get_text()
      and len(list(U.doc[0].annots(types=[fz.PDF_ANNOT_REDACT]))) == 1)
# 2) In der Oberfläche: Fehler des Dienstes -> deutliche Warnung, keine Erfolgsmeldung, nichts geändert
_real_call = w.svc.call


def _failing_call(op, payload=b"", timeout=None, **a):
    if op == "apply_redactions":
        raise pe.svcmod.ServiceError("redaction", r_app["error"]["message"])
    return _real_call(op, payload, timeout, **a)


w.svc.call = _failing_call
cp_before = w.checkpoint
MSGS.clear()
ANSWERS[:] = [QMessageBox.Yes]
ok = w.apply_redaction_marks()
w.svc.call = _real_call
check("Prüfung schlägt fehl: deutliche Warnung, keine Erfolgsmeldung, nichts geändert",
      ok is False and S["text"] in D()[0].get_text() and w.mark_count() == 1 and w.checkpoint == cp_before
      and any(m[0] in ("critical", "warning") and "nicht bestätigt" in m[1] for m in MSGS)
      and not any("Inhalt entfernt" in m[1] for m in MSGS if m[0] == "information"), MSGS[-1:])
# Beschädigte Datei sicher abgelehnt
open(path("kaputt.pdf"), "wb").write(raw_src[: len(raw_src) // 3])
MSGS.clear()
try:
    r = w.open_file(path("kaputt.pdf"))
    crashed = False
except Exception:
    crashed = True
check("Beschädigte PDF: kein Absturz", not crashed)
w.modified = False
w.svc.shutdown()
sys.exit(ts.finish(_WORK))
