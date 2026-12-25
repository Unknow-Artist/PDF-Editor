# -*- coding: utf-8 -*-
"""
Drei Fehler (2.2.0), Windows mit gehärteter Engine:
  1  DATENVERLUST: Bild einfügen, Rand schwärzen, «Dokument bereinigen» (Standardoptionen) -> das ganze Bild war weg, auch in
     der gespeicherten Datei. Ursache: drop_null_keys() schrieb Objekte mit Datenstrom per update_object() neu; MuPDF 1.28.7
     verwirft dabei den Datenstrom von Objekten, die aus der Datei geladen wurden (jedes Objekt nach dem Zwischenspeichern).
     Geprüft: eingefügtes Bild, normales PDF-Bild, Scan mit OCR-Schicht, Bild mit Transparenz – je ein Bildteil schwärzen,
     bereinigen, speichern, neu öffnen: Pixel ausserhalb der Fläche unverändert, in der Fläche entfernt.
  2  FEHLALARM: Die Vorprüfung (op_audit) meldete das Originalbild als Rest, obwohl das unbenutzte Objekt beim Speichern
     wegfällt. Sie prüft jetzt eine so geschriebene Kopie (garbage=4). Wird das Original noch verwendet, bleibt die Meldung;
     die Endprüfung der gespeicherten Datei ist unverändert.
  3  ÜBERSETZUNG: Rückfragen (_format_found: «Textfeld-Daten», «Originalbild aus geschwärzter Fläche», «Objekt 7») und die
     Meldung nach «Dokument bereinigen» auf Englisch; Deutsch unverändert.
Offscreen, nur selbst erzeugte Testkopien. Aufruf: python tests/bild_bereinigen_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-bildber-")
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
fz = ts.engine()                       # erst jetzt (die Oberfläche lädt die PDF-Engine nie selbst)
import engine as eng  # noqa: E402
import service as service_mod  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(80), info)


pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
_rid = [0]


def H(U, op, payload=b"", **a):
    """Operation direkt in einer Dienst-Instanz im Prüfstand (mit Zwischenspeichern wie im Programm)."""
    _rid[0] += 1
    r = service_mod.handle(U, {"id": _rid[0], "op": op, "args": a}, payload)
    return r


def result(r, op):
    assert r[0]["ok"], (op, r[0].get("error"))
    return r[0]["result"]


# ---- Testbilder (selbst erzeugt) ---------------------------------------------------------------------------------
def make_png(alpha=False):
    pix = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 100, 100))
    pix.set_rect(pix.irect, (200, 40, 40))
    for yy in range(100):
        for xx in range(100):
            if (xx // 10 + yy // 10) % 2:
                pix.set_pixel(xx, yy, (40, 40, 200))
    if alpha:
        buf = bytearray()
        for yy in range(100):
            for xx in range(100):
                r, g, b = pix.pixel(xx, yy)[:3]
                buf += bytes((r, g, b, 55 + xx * 2))             # nach rechts undurchsichtiger
        pix = fz.Pixmap(fz.csRGB, 100, 100, bytes(buf), True)
    return pix.tobytes("png")


def render(doc, dpi=72):
    return doc[0].get_pixmap(dpi=dpi, alpha=False)


def differs(a, b, outside):
    """Anzahl Bildpunkte ausserhalb von `outside` (Rect, Bildpunkte, mit 1 px Rand), die sich unterscheiden."""
    n = 0
    x0, y0, x1, y1 = outside
    for yy in range(a.height):
        for xx in range(a.width):
            if x0 - 1 <= xx <= x1 and y0 - 1 <= yy <= y1:
                continue
            if a.pixel(xx, yy)[:3] != b.pixel(xx, yy)[:3]:
                n += 1
    return n


def not_black_inside(pix, rect, shrink=2):
    x0, y0, x1, y1 = rect
    return sum(1 for yy in range(int(y0) + shrink, int(y1) - shrink) for xx in range(int(x0) + shrink, int(x1) - shrink)
               if pix.pixel(xx, yy)[:3] != (0, 0, 0))


def slen(doc, x):
    """Länge des Datenstroms eines Objekts; -1 = kein Datenstrom (verloren)."""
    return len(doc.xref_stream_raw(x)) if doc.xref_is_stream(x) else -1


SANITIZE_STD = dict(metadata=True, javascript=True, embedded=True, thumbnails=True, links=False, hidden_text=False)


def blank_pdf(n=1):
    d = fz.open()
    for _ in range(n):
        d.new_page(width=300, height=300)
    return d


def run_case(tag, build, region):
    """build(U) -> Dienst mit dem Dokument; region = Fläche (Seitenpunkte), die geschwärzt wird."""
    U = service_mod.Service()
    build(U)
    before = render(U.doc)
    r = result(H(U, "redact_rect", pno=0, rect=list(region)), "redact_rect")
    after_redact = render(U.doc)
    check("%s: Schwärzen verändert nur die Fläche (%d Bildpunkte ausserhalb anders)" % (tag, differs(before, after_redact, region)),
          differs(before, after_redact, region) == 0 and not_black_inside(after_redact, region) == 0)
    rep = result(H(U, "sanitize", **SANITIZE_STD), "sanitize")
    after_san = render(U.doc)
    check("%s: nach «Dokument bereinigen» sieht die Seite gleich aus (%d Bildpunkte anders)" % (tag, differs(after_redact, after_san, (0, 0, 0, 0))),
          differs(after_redact, after_san, (0, 0, 0, 0)) == 0, rep.get("rest"))
    ex = H(U, "export", garbage=4, deflate=True, clean=True)
    data = bytes(ex[1])
    path = os.path.join(_WORK, tag.replace(" ", "_") + ".pdf")
    open(path, "wb").write(data)
    saved = fz.open(path)
    pix = render(saved)
    d_out = differs(after_redact, pix, region)
    check("%s: gespeichert + neu geöffnet: ausserhalb der Fläche unverändert (%d Bildpunkte anders)" % (tag, d_out), d_out == 0)
    check("%s: gespeichert + neu geöffnet: in der Fläche entfernt (%d Bildpunkte nicht schwarz)" % (tag, not_black_inside(pix, region)),
          not_black_inside(pix, region) == 0)
    return U, saved, r


# ==========================================================================================================
print("\n== 1: Bild schwärzen, bereinigen, speichern ==")
png = make_png()
REGION = (50, 50, 250, 70)


def b_inserted(U):
    d = blank_pdf()
    raw = d.tobytes()
    result(H(U, "open", raw, password=None), "open")
    result(H(U, "image_create", png, pno=0, vrect=[50, 50, 250, 250], label="Bild"), "image_create")


def b_plain(U):
    d = blank_pdf()
    d[0].insert_image(fz.Rect(50, 50, 250, 250), stream=png)
    result(H(U, "open", d.tobytes(), password=None), "open")


def b_scan(U):
    d = blank_pdf()
    d[0].insert_image(fz.Rect(0, 0, 300, 300), stream=png, keep_proportion=False)
    d[0].insert_text((60, 62), "VERTRAULICH", fontsize=14, render_mode=3)       # unsichtbare Texterkennungs-Schicht
    d[0].insert_text((60, 200), "OEFFENTLICH", fontsize=14, render_mode=3)
    result(H(U, "open", d.tobytes(), password=None), "open")


def b_alpha(U):
    d = blank_pdf()
    d[0].insert_image(fz.Rect(50, 50, 250, 250), stream=make_png(alpha=True))
    result(H(U, "open", d.tobytes(), password=None), "open")


U1, saved1, _ = run_case("Eingefügtes Bild", b_inserted, REGION)
check("Eingefügtes Bild: das Bild ist in der Datei (Bildobjekt vorhanden)",
      any(saved1.xref_get_key(x, "Subtype")[1] == "/Image" for x in range(1, saved1.xref_length())))
run_case("Normales PDF-Bild", b_plain, REGION)
U3, saved3, _ = run_case("Scan mit OCR", b_scan, (40, 40, 260, 80))
txt = saved3[0].get_text()
check("Scan mit OCR: Text in der Fläche entfernt, ausserhalb erhalten", "VERTRAULICH" not in txt and "OEFFENTLICH" in txt, txt.strip())
run_case("Bild mit Transparenz", b_alpha, (150, 150, 250, 250))

# ---- die Ursache einzeln: Objekte mit Datenstrom und «null»-Schlüssel, aus der Datei geladen -------------------
print("\n== 1b: drop_null_keys() erhält Datenströme ==")
d = fz.open()
pg = d.new_page(width=200, height=200)
pg.insert_image(fz.Rect(10, 10, 110, 110), stream=png)
img = [x for x in range(1, d.xref_length()) if d.xref_get_key(x, "Subtype")[1] == "/Image"][0]
cont = pg.get_contents()[0]
d.xref_set_key(img, "ZzNull", "null")                       # Bildobjekt mit «null»-Schlüssel
d.xref_set_key(cont, "ZzNull", "null")                      # Inhaltsstrom mit «null»-Schlüssel
raw = d.tobytes()
r = fz.open(stream=raw, filetype="pdf")                     # wie nach dem Zwischenspeichern: aus der Datei geladen
n_img = slen(r, img)
n_cont = slen(r, cont)
before_px = render(r)
eng.drop_null_keys(r)
check("Bildobjekt mit null-Schlüssel: Datenstrom erhalten (%d Byte), Schlüssel entfernt" % slen(r, img),
      slen(r, img) == n_img and "ZzNull" not in r.xref_object(img, compressed=False))
check("Inhaltsstrom mit null-Schlüssel: Datenstrom erhalten (%d Byte), Schlüssel entfernt" % slen(r, cont),
      slen(r, cont) == n_cont and "ZzNull" not in r.xref_object(cont, compressed=False))
check("Seite sieht nach drop_null_keys() gleich aus", differs(before_px, render(r), (0, 0, 0, 0)) == 0)
# Fail-closed: ginge ein Datenstrom doch verloren, bricht die Bereinigung ab (statt still Inhalt zu verlieren)
r2 = fz.open(stream=raw, filetype="pdf")
orig_set = r2.xref_set_key
r2.xref_set_key = lambda *a, **k: None                      # der Schutz-Schritt fällt aus -> update_object verwirft den Strom
try:
    eng.drop_null_keys(r2)
    lost_detected = False
except eng.SecurityError:
    lost_detected = True
check("Geht ein Datenstrom verloren, bricht die Bereinigung ab (kein stiller Verlust)", lost_detected)

# ==========================================================================================================
print("\n== 2: Vorprüfung – Originalbild ==")
U = service_mod.Service()
b_inserted(U)
red = result(H(U, "redact_rect", pno=0, rect=list(REGION)), "redact_rect")
digs = red["digests"]
regs = [red["region"]]
live_left, _ = eng.original_images_left(U.doc, digs)
check("Arbeitsstand: unbenutztes Originalbild liegt noch als Objekt vor (%d Treffer)" % len(live_left), len(live_left) >= 1, live_left)
au = result(H(U, "audit", regions=regs, full_terms=[], hidden_terms=[], digests=digs), "audit")
keys = [t for t, _p in au["found"]]
check("Vorprüfung meldet das nicht mehr verwendete Originalbild NICHT als Rest", pe.MainWindow._format_found is not None
      and not any(k.startswith("Originalbild") for k in keys), au["found"])
saved = fz.open(stream=bytes(H(U, "export", garbage=4, deflate=True, clean=True)[1]), filetype="pdf")
left, unc = eng.original_images_left(saved, digs)
check("Gespeicherte Datei (garbage=4): wirklich kein Originalbild mehr – Vorprüfung und Endprüfung stimmen überein", not left and not unc, left)
nogc = fz.open(stream=U.doc.tobytes(garbage=0), filetype="pdf")
left0, _ = eng.original_images_left(nogc, digs)
check("Endprüfung bleibt streng: ein nicht aufgeräumt geschriebenes Original wird weiter gefunden", len(left0) >= 1, left0)
# Original noch anderswo verwendet -> Warnung bleibt
U = service_mod.Service()
d = blank_pdf(2)
d[0].insert_image(fz.Rect(50, 50, 250, 250), stream=png)
d[1].insert_image(fz.Rect(50, 50, 250, 250), stream=png)            # dasselbe Bild auf Seite 2 (unverändert)
result(H(U, "open", d.tobytes(), password=None), "open")
red = result(H(U, "redact_rect", pno=0, rect=list(REGION)), "redact_rect")
au = result(H(U, "audit", regions=[red["region"]], full_terms=[], hidden_terms=[], digests=red["digests"]), "audit")
check("Original noch auf einer anderen Seite verwendet: Warnung bleibt", any(t.startswith("Originalbild") for t, _p in au["found"]), au["found"])
saved = fz.open(stream=bytes(H(U, "export", garbage=4, deflate=True, clean=True)[1]), filetype="pdf")
left, _ = eng.original_images_left(saved, red["digests"])
check("… und die gespeicherte Datei enthält es tatsächlich noch (Endprüfung findet es)", len(left) >= 1, left)

# ==========================================================================================================
print("\n== 3: Übersetzung der Rückfragen und der Bereinigungsmeldung ==")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1000, 700)
w.show()
d = blank_pdf()
d.save(os.path.join(_WORK, "leer.pdf"))
assert w.open_file(os.path.join(_WORK, "leer.pdf"))
for _ in range(8):
    QTest.qWait(25)
    app.processEvents()
FOUND = {"Originalbild aus geschwärzter Fläche": {"Objekt 7": 1}, "Geheim": {"Seitentext": 2, "Textfeld-Daten": 1, "Links": 1},
         "Geschwärzte Fläche auf Seite 2": {"Seitentext": 1}}
de = w._format_found(FOUND)
check("Deutsch unverändert: «Textfeld-Daten», «Originalbild aus geschwärzter Fläche», «Objekt 7»",
      "Textfeld-Daten (1)" in de and "«Originalbild aus geschwärzter Fläche»: Objekt 7 (1)" in de and "Links (1)" in de, de)

CAPTURED = []
QMessageBox.information = staticmethod(lambda parent, title, text, *a, **k: CAPTURED.append((title, text)) or QMessageBox.Ok)
pe.SanitizeDialog.exec = lambda self: QDialog.Accepted
pe.SanitizeDialog.options = lambda self: dict(SANITIZE_STD)
CAPTURED.clear()
w.sanitize_dialog()
msg_de = CAPTURED[-1] if CAPTURED else ("", "")
check("Deutsch unverändert: Meldung nach «Dokument bereinigen»",
      msg_de[0] == "Dokument bereinigen" and msg_de[1].startswith("Entfernt:\n✓ Dokumenteigenschaften und XMP-Metadaten\n✓ JavaScript")
      and "Vorschaubilder" in msg_de[1], msg_de)

theme.set_language("en")
theme.install_language_hooks(app)
en = w._format_found(FOUND)
GERMAN = ("Textfeld-Daten", "Originalbild", "Objekt", "Seitentext", "Geschwärzte Fläche", "Entfernt", "Dokument bereinigen",
          "Dokumenteigenschaften", "eingebettete", "Einträge", "Vorschaubilder", "bestätigt", "Aktionen")
check("Englisch: «Text box data», «Original image from redacted area», «Object 7»",
      "Text box data (1)" in en and "«Original image from redacted area»: Object 7 (1)" in en and "Page text (2)" in en
      and "Redacted area on page 2" in en, en)
check("Englisch: «Links» bleibt «Links» (nicht «Left»), der geschwärzte Begriff «Geheim» unverändert",
      "Links (1)" in en and "«Geheim»" in en and "Left" not in en, en)
check("Englisch: kein deutsches Wort in den Rückfragen", not any(g in en for g in GERMAN), en)
CAPTURED.clear()
w.sanitize_dialog()
msg_en = CAPTURED[-1] if CAPTURED else ("", "")
check("Englisch: Meldung nach «Dokument bereinigen» vollständig übersetzt",
      msg_en[0] == "Sanitize document" and msg_en[1].startswith("Removed:\n✓ Document properties and XMP metadata\n"
                                                                "✓ JavaScript and automatic/risky actions (0 item(s))\n"
                                                                "✓ 0 embedded file(s), 0 attachment(s)\n✓ Thumbnails")
      and not any(g in msg_en[1] for g in GERMAN), msg_en)
# Zeilen «NICHT bestätigt» (Reste) – die Texte, die engine.sanitize() melden kann
REST = ["Metadaten (title, author)", "Aktive Inhalte: JavaScript (2), Programmstart (Launch) (1), Ton (1), Unlesbares Objekt (1)",
        "Eingebettete Dateien/Anhänge", "Vorschaubilder", "Links", "unsichtbarer Text (3)"]
real = w._run_sanitize
w._run_sanitize = lambda opts: {"entfernt": ["Links", "unsichtbarer Text"], "rest": REST}
CAPTURED.clear()
w.sanitize_dialog()
w._run_sanitize = real
txt = CAPTURED[-1][1] if CAPTURED else ""
check("Englisch: auch die Zeilen unter «NOT confirmed» sind englisch",
      "\n\nNOT confirmed:\n⚠ Metadata (title, author)\n⚠ Active content: JavaScript (2), Program launch (Launch) (1), Sound (1), "
      "Unreadable object (1)\n⚠ Embedded files/attachments\n⚠ Thumbnails\n⚠ Links\n⚠ invisible text (3)" in txt
      and txt.startswith("Removed:\n✓ Links\n✓ invisible text"), txt)
theme.set_language("de")

for win in list(pe.OPEN_WINDOWS):
    win.modified = False
    try:
        win.svc.shutdown()
    except Exception:
        pass
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
