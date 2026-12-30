# -*- coding: utf-8 -*-
"""
PDF-Engine-Funktionen des PDF Editors – läuft AUSSCHLIESSLICH im isolierten PDF-Dienst (service.py).

Ab 2.0 darf die Oberfläche dieses Modul nicht laden (Importsperre in pdf_editor.py, Test architecture_test.py).
Inhalt (aus security.py bis 1.9.4 übernommen und angepasst):
- Öffnen und Prüfen fremder PDFs (Grenzen, jede Seite darstellen, aktive Inhalte erkennen, neu schreiben)
- Echte, dauerhafte Schwärzung (True Redaction) und ihre Prüfung – auch der gespeicherten Datei
- Suche nach geschwärzten Begriffen in allen PDF-Objekten und blockweise in den Rohdaten
- Bereinigen (Metadaten, JavaScript, Aktionen, Anhänge, Vorschaubilder, Links, unsichtbarer Text)
- Bilder: Format am Inhalt erkennen (formats.py), erst danach dekodieren
- Anhänge entpacken und durchsuchen (begrenzt)
Die Prozess-Isolation (Sandbox, Ressourcengrenzen, Netzwerksperre des Betriebssystems) richtet sandbox.py ein.
"""
import math
import re

import pymupdf as fz

import formats
import limits
import pdfstreams
from limits import (MAX_FILE_BYTES, MAX_PAGES, MAX_OBJECTS, MAX_RENDER_PIXELS, MAX_IMAGE_PIXELS,
                    MAX_EMBEDDED_FILES, MAX_EMBEDDED_BYTES, MAX_ANNOTS_PER_PAGE, MAX_ANNOTS_TOTAL,
                    MAX_WIDGETS, MAX_TOC, MAX_FIELD_VALUE, PROBE_RENDER_PIXELS, MAX_STREAM_DECODE,
                    MAX_SCAN_STREAM, MAX_SCAN_TOTAL, STD_FILE_BYTES, STD_PAGES, STD_OBJECTS)
from security import SecurityError, RedactionError, fmt_mb

PROBE_TEXT_PAGES = 20                     # Prüfung beim Öffnen: so viele Seiten mit vollständiger Textanalyse
SCAN_BLOCK = 4 * 1024 * 1024              # Rohdaten blockweise durchsuchen (Treffer über Blockgrenzen: Überlappung)

# --------------------------------------------------------------------------
# Digitale Signaturen der PDF-Engine sperren (CVE-2026-112036)
# --------------------------------------------------------------------------
# CVE-2026-112036 (Double Free in MuPDF bis 1.28.6, «Signature Locking») ist ab 2.0 in der Engine behoben:
# MuPDF 1.28.7 enthält den Fix (Backport 4d1565c1d von Upstream 3984925b), gebaut mit tools/build_pymupdf.py.
# Zusätzlich (Verteidigung in der Tiefe): Der PDF Editor signiert nicht digital (die «Unterschrift» ist ein
# Bild). Die Signier-Funktionen der Engine werden beim Laden ersetzt, damit sie auch nicht versehentlich
# (z. B. durch künftigen Code) aufgerufen werden.
_SIGNING_NAMES = ("pdf_sign_signature", "pdf_signature_set_value", "pdf_create_signature_widget",
                  "pdf_clear_signature")
SIGNING_BLOCK_MSG = "Digitale Signaturfunktionen der PDF-Engine sind im PDF Editor gesperrt (CVE-2026-112036)."


def _signing_blocked(*_a, **_k):
    raise SecurityError(SIGNING_BLOCK_MSG)


def disable_signing_api():
    """Ersetzt die Signier-Funktionen der PDF-Engine (auch als Methoden) durch eine Sperre.
    Rückgabe: Anzahl gesperrter Funktionen."""
    n = 0
    mod = getattr(fz, "mupdf", None)
    if mod is None:
        return 0
    targets = [mod] + [getattr(mod, k) for k in dir(mod) if k[:1].isupper() and isinstance(getattr(mod, k, None), type)]
    for obj in targets:
        for name in list(vars(obj)):
            base = name[3:] if name.startswith("ll_") else name
            if any(base.startswith(x) for x in _SIGNING_NAMES):
                try:
                    setattr(obj, name, _signing_blocked)
                    n += 1
                except (AttributeError, TypeError):
                    pass
    return n


SIGNING_FUNCTIONS_BLOCKED = disable_signing_api()


# --------------------------------------------------------------------------
# Öffnen
# --------------------------------------------------------------------------
def disable_javascript(doc):
    """
    JavaScript der PDF-Engine für dieses Dokument ausschalten und das Ergebnis PRÜFEN.
    Lässt sich die Abschaltung nicht bestätigen, wird das Dokument nicht verwendet (SecurityError).
    Hinweis: Der PDF Editor selbst führt nie PDF-Aktionen aus; dies ist eine zusätzliche Sicherung
    der PDF-Engine (z. B. für Formular-Berechnungen).
    """
    try:
        pdoc = fz._as_pdf_document(doc)
        fz.mupdf.pdf_disable_js(pdoc)
        still_on = bool(fz.mupdf.pdf_js_supported(pdoc))
    except Exception as ex:
        raise SecurityError("Sicherheitsprüfung fehlgeschlagen: JavaScript der PDF-Engine konnte nicht "
                            "sicher abgeschaltet werden (%s). Die PDF wird nicht geöffnet." % type(ex).__name__)
    if still_on:
        raise SecurityError("Sicherheitsprüfung fehlgeschlagen: JavaScript der PDF-Engine ist noch aktiv. "
                            "Die PDF wird nicht geöffnet.")
    return True


def redaction_position_selftest():
    """
    Korrektur PDFED-001 wirksam? Schwärzt in einem selbst erzeugten Dokument ein einzelnes Zeichen und prüft,
    dass der Rest der Zeile an seiner Position bleibt (MuPDF 1.28.5–1.28.7 ohne Korrektur: verschoben).
    """
    d = fz.open()
    try:
        p = d.new_page()
        p.insert_text((72, 100), "AAAA X BBBB", fontsize=12, fontname="helv")

        def xs():
            return [round(c["origin"][0], 2) for b in p.get_text("rawdict")["blocks"] for ln in b.get("lines", [])
                    for s in ln["spans"] for c in s["chars"] if c["c"] == "B"]
        before = xs()
        p.add_redact_annot(p.search_for("X")[0])
        p.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE, graphics=fz.PDF_REDACT_LINE_ART_NONE,
                           text=fz.PDF_REDACT_TEXT_REMOVE)
        return len(before) == 4 and xs() == before and "X" not in p.get_text()
    finally:
        d.close()


def rotated_text_selftest():
    """
    Ab 2.1.0: Korrektur PDFED-002 wirksam? Rastert «VERTRAULICH» einmal waagrecht und einmal um 45° gedreht und
    vergleicht die geschwärzte Fläche. Ohne Korrektur (FreeType 2.15.0, ULABS) verwirft FreeType die gedrehte
    Matrix und zeichnet riesige ungedrehte Glyphen: Fläche ein Vielfaches (gemessen ~40x) statt etwa gleich.
    """
    def ink(ang):
        d = fz.open()
        try:
            p = d.new_page(width=595, height=842)
            tw = fz.TextWriter(p.rect)
            tw.append((150, 421), "VERTRAULICH", font=fz.Font("helv"), fontsize=40)
            tw.write_text(p, color=(0, 0, 0), morph=(fz.Point(297, 421), fz.Matrix(ang)))
            pm = p.get_pixmap(dpi=40, alpha=False, colorspace=fz.csGRAY)
            return sum(1 for v in pm.samples if v < 128) / float(pm.width * pm.height)
        finally:
            d.close()
    i0, i45 = ink(0), ink(45)
    return i0 > 0 and i45 < 2 * i0


def open_pdf_bytes(data):
    try:
        doc = fz.open(stream=data, filetype="pdf")
    except Exception:
        raise SecurityError("Die PDF ist beschädigt oder ungültig und kann nicht geöffnet werden.")
    if not doc.is_pdf:
        raise SecurityError("Die Datei ist keine gültige PDF.")
    disable_javascript(doc)
    return doc


def check_limits(doc):
    """Nach dem Entsperren aufrufen: Seiten- und Objektgrenzen prüfen (schnelle Prüfung im Hauptprozess;
    die gründliche Prüfung beim Öffnen macht inspect_document)."""
    try:
        n = doc.page_count
        objs = doc.xref_length()
    except Exception:
        raise SecurityError("Die PDF-Struktur ist beschädigt.")
    if n <= 0:
        raise SecurityError("Die PDF enthält keine Seiten.")
    if n > MAX_PAGES:
        raise SecurityError("Die PDF hat zu viele Seiten (%d, erlaubt: %d)." % (n, MAX_PAGES))
    if objs > MAX_OBJECTS:
        raise SecurityError("Die PDF ist zu komplex (%d Objekte, erlaubt: %d)." % (objs, MAX_OBJECTS))
    total = 0
    for i in range(n):              # jede Seite muss sich laden lassen (manipulierte Seitenbäume)
        try:
            pg = doc.load_page(i)
            r = pg.rect
            na = len(pg.annot_xrefs())          # linear gezählt, bevor irgendetwas Anmerkungen durchläuft
        except Exception:
            raise SecurityError("Seite %d ist beschädigt – die PDF kann nicht sicher angezeigt werden." % (i + 1))
        if not (math.isfinite(r.width) and math.isfinite(r.height)):
            raise SecurityError("Seite %d hat ungültige Abmessungen." % (i + 1))
        if na > MAX_ANNOTS_PER_PAGE:
            raise SecurityError("Seite %d hat zu viele Anmerkungen (%d, erlaubt: %d)." % (i + 1, na, MAX_ANNOTS_PER_PAGE))
        total += na
        if total > MAX_ANNOTS_TOTAL:
            raise SecurityError("Die PDF hat zu viele Anmerkungen (über %d)." % MAX_ANNOTS_TOTAL)


def check_embedded(doc):
    """Grenzen für eingebettete Dateien: Anzahl (alle Fundorte, siehe _attachment_streams) und Gesamtgrösse.
    Ab 2.0.1 zählt nicht nur die im PDF ANGEGEBENE Grösse (frei wählbar), sondern auch die tatsächliche
    Rohgrösse der Datenströme; entpackt wird hier nichts (das geschieht begrenzt in attachments_text)."""
    try:
        items, _problems = _attachment_streams(doc)
        n = max(len(items), doc.embfile_count())
        declared = sum(max(0, int(doc.embfile_info(i).get("size") or 0)) for i in range(doc.embfile_count()))
        raw = 0
        for it in items:
            raw += len(doc.xref_stream_raw(it["xref"]) or b"")
            if raw > MAX_EMBEDDED_BYTES:
                break
    except SecurityError:
        raise
    except Exception:
        raise SecurityError("Die eingebetteten Dateien der PDF sind beschädigt.")
    if n > MAX_EMBEDDED_FILES:
        raise SecurityError("Die PDF enthält zu viele eingebettete Dateien (%d, erlaubt: %d)."
                            % (n, MAX_EMBEDDED_FILES))
    if max(declared, raw) > MAX_EMBEDDED_BYTES:
        raise SecurityError("Die eingebetteten Dateien der PDF sind zu gross (%s)." % fmt_mb(max(declared, raw)))
    return n


def decrypted_copy(doc):
    """Entschlüsselte Kopie im Speicher (für Rückgängig/Speichern)."""
    d = fz.open(stream=doc.tobytes(encryption=fz.PDF_ENCRYPT_NONE), filetype="pdf")
    disable_javascript(d)
    return d


def reopen(data):
    """Öffnet Daten aus dem Rückgängig-Speicher."""
    d = fz.open(stream=data, filetype="pdf")
    disable_javascript(d)
    return d

# --------------------------------------------------------------------------
# Rendern
# --------------------------------------------------------------------------
# Dunkle Seitendarstellung (nur Anzeige): Weiss -> Dunkelgrau, Schwarz -> Hellgrau, Farbtöne bleiben
DARK_TINT_BLACK, DARK_TINT_WHITE = 0x1b1b1b, 0xe6e6e6     # Ergebnis: Papier ca. #1e1e1e
DARK_BAR_EDGE = (170, 170, 170)                           # Rand um schwarze Balken (Schwärzungen)
DARK_SCAN_COVER = 0.9                                     # Bilder ab diesem Flächenanteil: Scan, mit abdunkeln
DARK_MAX_BARS = 2000


def dark_view(page, pix, scale):
    """
    Dunkle Fassung eines gerenderten Seitenbilds (RGB, ohne Alpha). Fotos bleiben im Original (ausser die Seite
    besteht fast ganz aus Bildern = Scan), schwarze Flächen bleiben schwarz und bekommen einen hellen Rand, damit
    eine Schwärzung als Schwärzung erkennbar bleibt. Ändert das Dokument nicht.
    """
    dark = fz.Pixmap(fz.csRGB, pix.irect, False)
    dark.copy(pix, pix.irect)
    fz.mupdf.fz_invert_pixmap_luminance(dark.this)
    dark.tint_with(DARK_TINT_BLACK, DARK_TINT_WHITE)
    to_view = page.rotation_matrix
    to_pix = fz.Matrix(scale, scale)

    def area_of(rect):
        return ((fz.Rect(rect) * to_view) & page.rect)

    try:
        images = [r for r in (area_of(i["bbox"]) for i in page.get_image_info()) if not r.is_empty]
        if sum(r.get_area() for r in images) < DARK_SCAN_COVER * page.rect.get_area():
            for r in images:
                box = (r * to_pix).irect & dark.irect
                if not box.is_empty:
                    dark.copy(pix, box)
    except Exception:                       # beschädigte Bildangaben: Seite bleibt ganz dunkel
        pass
    try:
        bars = 0
        edge = max(1, int(round(1.2 * scale)))
        for path in page.get_cdrawings():
            fill = path.get("fill")
            if not fill or tuple(fill) != (0.0, 0.0, 0.0) or path.get("fill_opacity", 1) < 1:
                continue
            for item in path["items"]:
                if item[0] == "re":
                    rect = fz.Rect(item[1])
                elif item[0] == "qu":
                    rect = fz.Quad(item[1]).rect
                else:
                    continue
                rect = area_of(rect)
                if rect.width < 6 or rect.height < 6:       # Linien und Kleinteile sind keine Balken
                    continue
                box = (rect * to_pix).irect & dark.irect
                if box.is_empty:
                    continue
                dark.copy(pix, box)                         # Original: schwarz samt heller Schrift darauf
                for side in ((box.x0, box.y0, box.x1, box.y0 + edge), (box.x0, box.y1 - edge, box.x1, box.y1),
                             (box.x0, box.y0, box.x0 + edge, box.y1), (box.x1 - edge, box.y0, box.x1, box.y1)):
                    dark.set_rect(fz.IRect(side) & box, DARK_BAR_EDGE)
                bars += 1
                if bars >= DARK_MAX_BARS:
                    return dark
    except Exception:
        pass
    return dark


def safe_scale(rect, scale, max_pixels=MAX_RENDER_PIXELS):
    """Verkleinert den Massstab, damit eine Seite nie mehr als max_pixels ergibt."""
    w, h = max(rect.width, 0), max(rect.height, 0)
    if w < 1 or h < 1 or not math.isfinite(w * h):
        return 0
    px = w * h * scale * scale
    if px > max_pixels:
        scale *= math.sqrt(max_pixels / px) * 0.995   # Sicherheitsabstand für Pixel-Rundung
    return scale


# --------------------------------------------------------------------------
# Bilder (fremde Bilddateien, Zwischenablage, Unterschrift)
# --------------------------------------------------------------------------
ALLOWED_IMAGE_FORMATS = formats.ALLOWED_IMAGE_FORMATS


def _decode_image(data):
    """Format am Inhalt erkennen (ohne Decoder), Grenzen prüfen, dann mit der PDF-Engine dekodieren.
    Rückgabe (format, pixmap). Die dekodierte Grösse muss zu den Kopfdaten passen."""
    try:
        fmt, w, h = formats.sniff_image(data)
    except formats.ImageFormatError as ex:
        raise SecurityError(str(ex))
    try:
        pix = fz.Pixmap(bytes(data))
    except Exception:
        raise SecurityError("Das Bild ist beschädigt und kann nicht gelesen werden.")
    if (pix.width, pix.height) != (w, h):
        raise SecurityError("Das Bild ist widersprüchlich aufgebaut (Grösse) und wird nicht verwendet.")
    if pix.width * pix.height > MAX_IMAGE_PIXELS:
        raise SecurityError("Das Bild hat eine zu hohe Auflösung.")
    if pix.colorspace is None or pix.colorspace.n not in (1, 3) or pix.n - pix.alpha != pix.colorspace.n:
        pix = fz.Pixmap(fz.csRGB, pix)
    elif pix.colorspace.n == 1:
        pix = fz.Pixmap(fz.csRGB, pix)
    return fmt, pix


def import_image(data):
    """Fremde Bilddatei für «Bild einfügen» prüfen. Rückgabe (format, breite, höhe, einzufügende_bytes):
    PNG/JPEG werden unverändert eingefügt (geprüft und probeweise dekodiert), BMP/GIF/TIFF als PNG
    neu kodiert (von der PDF-Engine aus den dekodierten Bildpunkten erzeugt)."""
    fmt, pix = _decode_image(data)
    if fmt in ("png", "jpeg"):
        return fmt, pix.width, pix.height, bytes(data)
    return fmt, pix.width, pix.height, pix.tobytes("png")


def image_preview(data, max_w, max_h):
    """Verkleinerte Vorschau als RGBA-Bildpunkte (für die Oberfläche: kein Bild-Parser dort)."""
    _fmt, pix = _decode_image(data)
    f = min(1.0, max_w / pix.width, max_h / pix.height)
    w, h = max(1, int(pix.width * f)), max(1, int(pix.height * f))
    if not pix.alpha:
        pix = fz.Pixmap(pix, 1)                                   # Alphakanal hinzufügen
    if (w, h) != (pix.width, pix.height):
        pix = fz.Pixmap(pix, w, h, None)
    if pix.n != 4:
        raise SecurityError("Bild konnte nicht umgewandelt werden.")
    return pix.width, pix.height, bytes(pix.samples)


def image_from_raw(w, h, rgba):
    """RGBA-Bildpunkte (z. B. aus der Zwischenablage) -> PNG, kodiert von der PDF-Engine."""
    if w <= 0 or h <= 0 or w * h > MAX_IMAGE_PIXELS or len(rgba) != w * h * 4:
        raise SecurityError("Ungültige Bilddaten.")
    pix = fz.Pixmap(fz.csRGB, w, h, bytes(rgba), 1)
    return pix.tobytes("png")


def check_insert_image(data):
    """Vor dem Einfügen in die PDF: nur erlaubte, gültige Bilder (auch bei Daten der Oberfläche)."""
    fmt, pix = _decode_image(data)
    return fmt, pix.width, pix.height

# --------------------------------------------------------------------------
# Schwärzen
# --------------------------------------------------------------------------
MARK_COLOR = (0.85, 0.1, 0.1)          # Rahmenfarbe der Schwärzungs-Markierung (Vorschau)
_ALT_KEYS = ("ActualText", "Alt", "E")  # alternative Texte in markierten Inhalten / Strukturbaum
_HIDDEN_PAGE_KEYS = ("PieceInfo", "Thumb", "Metadata")   # private Anwendungsdaten, Vorschaubild, XMP der Seite
_HIDDEN_XOBJ_KEYS = ("PieceInfo", "Metadata", "Alternates", "OPI")
_MAX_XOBJ_DEPTH = 12


class RedactionResult(int):
    """Rückgabe von redact_rects: Anzahl entfernter Anmerkungen/Felder/Links (int) plus Details."""
    complex_removed = 0       # Vektorgrafiken, die über die Fläche hinausragten und ganz entfernt wurden
    alternatives = 0          # entfernte Alternativtexte / private Daten / Vorschaubilder
    images = 0                # betroffene Bilder (Pixel entfernt)


def redaction_marks(page):
    """Rechtecke der (noch nicht angewendeten) Schwärzungs-Markierungen einer Seite."""
    return [fz.Rect(a.rect) for a in page.annots(types=[fz.PDF_ANNOT_REDACT])]


def add_mark(page, rect):
    """Bereich zur Schwärzung markieren (Vorschau). Der Inhalt bleibt unverändert, bis die
    Markierungen ausdrücklich angewendet werden."""
    a = page.add_redact_annot(fz.Rect(rect), fill=None, cross_out=True)
    a.set_colors(stroke=MARK_COLOR)
    a.set_info(content="Zur Schwärzung markiert – noch nicht angewendet")
    a.update()
    return a


def suspend_marks(page):
    """Markierungen vorübergehend entfernen (damit eine andere Aktion sie nicht mit anwendet)."""
    marks = redaction_marks(page)
    for a in list(page.annots(types=[fz.PDF_ANNOT_REDACT])):
        page.delete_annot(a)
    return marks


def restore_marks(page, marks):
    for r in marks:
        add_mark(page, r)


def _touches(x, rects, pad=0.0):
    x = fz.Rect(x)
    if pad:
        x = x + (-pad, -pad, pad, pad)
    return any(not (x & r).is_empty for r in rects)


def _simple_drawing(dr):
    """
    Einfache Form ohne inhaltliche Information: nur Rechtecke/Vierecke (z. B. Hintergründe, Zellen)
    oder waagrechte/senkrechte Linien (z. B. Tabellenlinien). Alles andere (Kurven, schräge Linienzüge –
    z. B. Unterschriften, Text als Umriss, Diagramme) gilt als «komplex».
    """
    items = dr.get("items") or []
    if not items:
        return True
    if all(it[0] in ("re", "qu") for it in items):
        return True
    if all(it[0] == "l" for it in items):
        return all(abs(it[1].x - it[2].x) < 0.01 or abs(it[1].y - it[2].y) < 0.01 for it in items)
    return False


def _drawing_hits(dr, rects):
    pad = (dr.get("width") or 0) / 2 + 0.5
    return _touches(dr["rect"], rects, pad)


def _complex_paths(page, rects):
    """Komplexe Vektorgrafiken, die eine Fläche berühren (nach dem Schwärzen darf es keine geben)."""
    out = []
    for dr in page.get_drawings():
        if _drawing_hits(dr, rects) and not _simple_drawing(dr):
            out.append(dr)
    return out


def _image_digests(page, rects):
    """Prüfsummen (dekodierter Bildinhalt) aller Bilder, die eine Fläche berühren – auf zwei Wegen ermittelt
    (Darstellungsinformation und Bildobjekt), damit der dateiweite Abgleich (original_images_left) sie sicher
    wiedererkennt."""
    out = set()
    for info in page.get_image_info(hashes=True):
        if _touches(info["bbox"], rects) and info.get("digest"):
            out.add(bytes(info["digest"]).hex())
    doc = page.parent
    for item in page.get_images(full=True):
        x = item[0]
        try:
            if any(_touches(r, rects) for r in page.get_image_rects(x)):
                out.add(bytes(fz.Pixmap(doc, x).digest).hex())
        except Exception:
            # bewusst ohne Abbruch (geprüft 2.1.1): ein Bild, das hier nicht dekodierbar ist, ist es auch in
            # original_images_left() nicht – dort wird es als «nicht dekodierbar» gemeldet (nicht geprüft), und der
            # Schwärzungsbericht verlangt dafür die ausdrückliche Bestätigung. Nichts geht still verloren.
            pass
    return out


def original_images_left(doc, digests):
    """
    Endprüfung: Liegt eines der Originalbilder (Prüfsumme des dekodierten Inhalts) noch IRGENDWO in der Datei –
    auf einer anderen Seite, als nicht gezeichnete Ressource, in einer Anmerkung? Geprüft werden alle
    Bildobjekte. Rückgabe (probleme, nicht_geprüft).
    """
    digests = set(digests)
    problems, unchecked = [], []
    if not digests:
        return problems, unchecked
    total = 0
    for x in range(1, doc.xref_length()):
        try:
            if not doc.xref_is_stream(x) or doc.xref_get_key(x, "Subtype")[1] != "/Image":
                continue
            w = int(float(doc.xref_get_key(x, "Width")[1] or 0))
            h = int(float(doc.xref_get_key(x, "Height")[1] or 0))
        except Exception as ex:
            unchecked.append("Bildobjekt %d (%s)" % (x, type(ex).__name__))
            continue
        px = max(w, 0) * max(h, 0)
        total += px
        if px > limits.MAX_VERIFY_IMAGE_PIXELS or total > limits.MAX_VERIFY_IMAGES_PIXELS:
            unchecked.append("Bildobjekt %d (zu gross für den Abgleich mit den Originalbildern)" % x)
            continue
        try:
            if bytes(fz.Pixmap(doc, x).digest).hex() in digests:
                problems.append("Originalbild noch in der Datei (Objekt %d)" % x)
        except Exception as ex:
            unchecked.append("Bildobjekt %d (nicht dekodierbar: %s)" % (x, type(ex).__name__))
    return problems, unchecked


IMAGES_NOT_SEARCHABLE = "Bildinhalte: %d Bildobjekt(e) in der Datei – Begriffe IN Bildern (z. B. eingescannter " \
                        "Text) sind ohne Texterkennung (OCR) nicht prüfbar"


def image_object_count(doc):
    """Anzahl Bildobjekte der Datei (ab 2.0.2, für die Endprüfung von Begriff-Schwärzungen, Befund F09/O4)."""
    n = 0
    for x in range(1, doc.xref_length()):
        try:
            if doc.xref_is_stream(x) and doc.xref_get_key(x, "Subtype")[1] == "/Image":
                n += 1
        except Exception:
            n += 1                                    # nicht lesbar -> vorsichtshalber als Bild zählen
    return n


def _redraw_simple(page, drawings):
    """Einfache Formen, die beim zweiten Durchgang mit entfernt wurden, hinter dem Inhalt neu zeichnen."""
    if not drawings:
        return
    sh = page.new_shape()
    for dr in drawings:
        for it in dr["items"]:
            if it[0] == "re":
                sh.draw_rect(it[1])
            elif it[0] == "qu":
                sh.draw_quad(it[1])
            elif it[0] == "l":
                sh.draw_line(it[1], it[2])
        sh.finish(color=dr.get("color"), fill=dr.get("fill"), width=dr.get("width") or 1,
                  even_odd=bool(dr.get("even_odd")), closePath=bool(dr.get("closePath")),
                  stroke_opacity=dr.get("stroke_opacity") if dr.get("stroke_opacity") is not None else 1,
                  fill_opacity=dr.get("fill_opacity") if dr.get("fill_opacity") is not None else 1)
    sh.commit(overlay=False)


def _sig(dr):
    return (tuple(round(v, 2) for v in dr["rect"]), dr.get("type"), len(dr.get("items") or []))


def _page_xobjects(doc, page_xref, depth=0, seen=None):
    """Alle Formular-/Bild-Objekte, die eine Seite (auch verschachtelt) verwendet."""
    seen = set() if seen is None else seen

    def walk(holder, depth):
        if depth > _MAX_XOBJ_DEPTH:
            return
        t, v = doc.xref_get_key(holder, "Resources/XObject")
        if t == "null":
            t0, v0 = doc.xref_get_key(holder, "Resources")
            if t0 == "xref":
                t, v = doc.xref_get_key(int(v0.split()[0]), "XObject")
        if t == "xref":
            v = doc.xref_object(int(v.split()[0]))
        for m in re.finditer(r"(\d+) 0 R", v or ""):
            x = int(m.group(1))
            if x in seen or not (0 < x < doc.xref_length()):
                continue
            seen.add(x)
            if doc.xref_get_key(x, "Subtype")[1] == "/Form":
                walk(x, depth + 1)
    walk(page_xref, depth)
    return seen


# PDF-Zeichenketten im Inhaltsstrom: (…) mit Klammer-Verschachtelung/Escapes oder <hex>
_PDF_STR = rb"(?:\((?:\\.|[^\\()]|\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\))*\)|<[0-9A-Fa-f\s]*>)"
_ALT_IN_STREAM = re.compile(rb"/(?:ActualText|Alt|E)\s*" + _PDF_STR)


def _decode_pdf_string(b):
    """Zeichenkette aus einem Inhaltsstrom lesbar machen (für die Suche)."""
    try:
        if b.startswith(b"<"):
            raw = bytes.fromhex(re.sub(rb"\s", b"", b[1:-1]).decode() + ("0" if len(re.sub(rb"\s", b"", b[1:-1])) % 2 else ""))
        else:
            body = b[1:-1]
            raw = re.sub(rb"\\([nrtbf()\\]|[0-7]{1,3})",
                         lambda m: {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}.get(
                             m.group(1), bytes([int(m.group(1), 8) & 255]) if m.group(1)[:1].isdigit()
                             else m.group(1)), body)
        if raw.startswith(b"\xfe\xff"):
            return raw[2:].decode("utf-16-be", "replace")
        return raw.decode("latin-1")
    except Exception:
        return ""


def _stream_xrefs(doc, page):
    """Inhaltsströme einer Seite und ihrer (verschachtelten) Formular-Objekte."""
    out = list(page.get_contents())
    for x in _page_xobjects(doc, page.xref):
        if doc.xref_get_key(x, "Subtype")[1] == "/Form" and doc.xref_is_stream(x):
            out.append(x)
    return out


def alt_texts_in_page(doc, page):
    """Alternativtexte (/ActualText, /Alt, /E) in den Inhaltsströmen einer Seite: [(xref, text)]."""
    out = []
    for x in _stream_xrefs(doc, page):
        data = stream_bytes(doc, x)
        for m in _ALT_IN_STREAM.finditer(data):
            s = re.sub(rb"^/\w+\s*", b"", m.group(0))
            out.append((x, _decode_pdf_string(s)))
    return out


def _struct_elems(doc):
    """Strukturelemente (barrierefreies PDF) mit Alternativtexten: [(xref, seiten-xrefs, {schlüssel: text})]."""
    out = []
    page_of = {}
    for x in range(1, doc.xref_length()):
        try:
            if doc.xref_get_key(x, "Type")[1] != "/StructElem" and doc.xref_get_key(x, "S")[0] != "name":
                continue
            if doc.xref_get_key(x, "P")[0] != "xref":
                continue
            texts = {}
            for k in _ALT_KEYS + ("T",):
                t, v = doc.xref_get_key(x, k)
                if t == "string" and v:
                    texts[k] = v
            pg = doc.xref_get_key(x, "Pg")
            pages = {int(pg[1].split()[0])} if pg[0] == "xref" else set()
            for m in re.finditer(r"/Pg\s+(\d+) 0 R", doc.xref_object(x) or ""):
                pages.add(int(m.group(1)))
            page_of[x] = (pages, int(doc.xref_get_key(x, "P")[1].split()[0]))
            if texts:
                out.append((x, texts))
        except Exception:
            continue

    def pages_for(x, depth=0):
        if x not in page_of or depth > 64:
            return set()
        pages, parent = page_of[x]
        return pages or pages_for(parent, depth + 1)
    return [(x, pages_for(x), texts) for x, texts in out]


def strip_hidden_alternatives(doc, page):
    """
    Entfernt auf einer geschwärzten Seite versteckte bzw. alternative Darstellungen, die den
    Originalinhalt enthalten können: Alternativtexte in markierten Inhalten (/ActualText, /Alt, /E) –
    auch in verschachtelten Formular-Objekten –, Alternativtexte im Strukturbaum für diese Seite,
    private Anwendungsdaten (/PieceInfo), das Seiten-Vorschaubild (/Thumb), seiteneigene XMP-Metadaten
    sowie Bild-Alternativen (/Alternates, /OPI) und Objekt-Metadaten. Gibt die Anzahl zurück.
    """
    n = 0
    for x in _stream_xrefs(doc, page):
        data = stream_bytes(doc, x)
        new, k = _ALT_IN_STREAM.subn(b"", data)
        if k:
            doc.update_stream(x, new)
            n += k
    for key in _HIDDEN_PAGE_KEYS:
        if doc.xref_get_key(page.xref, key)[0] != "null":
            doc.xref_set_key(page.xref, key, "null")
            n += 1
    for x in _page_xobjects(doc, page.xref):
        for key in _HIDDEN_XOBJ_KEYS:
            if doc.xref_get_key(x, key)[0] != "null":
                doc.xref_set_key(x, key, "null")
                n += 1
    for x, pages, texts in _struct_elems(doc):
        if page.xref in pages:
            for k in texts:
                if k in _ALT_KEYS:
                    doc.xref_set_key(x, k, "null")
                    n += 1
    return n


def redact_rects(page, rects, fill=(0, 0, 0)):
    """
    Echte, dauerhafte Schwärzung (True Redaction) der Rechtecke einer Seite – nicht nur überdeckt:
      1. Textfeld-Daten des PDF Editors, Anmerkungen, Kommentare, Formularfelder und Links, die eine
         Fläche berühren, werden gelöscht.
      2. MuPDF entfernt im Inhaltsstrom (auch in verschachtelten Objekten und ausgeblendeten Ebenen):
         alle Textzeichen (sichtbar, unsichtbar, OCR-Schicht), die Bildpixel im Bereich (auch in der
         Transparenzmaske) und vollständig überdeckte Vektorgrafiken.
      3. Ragen komplexe Vektorgrafiken (Kurven, Linienzüge) über die Fläche hinaus, werden sie in einem
         zweiten Durchgang ganz entfernt – ihr Verlauf wäre sonst unter der Schwärzung noch in der Datei.
         Einfache Formen (Rechtecke, waagrechte/senkrechte Linien) werden hinter dem Inhalt neu gezeichnet.
      4. Alternativtexte, private Anwendungsdaten, Vorschaubild und Bild-Alternativen der Seite werden
         entfernt (strip_hidden_alternatives).
      5. Erst danach wird die schwarze Fläche als fester Seiteninhalt gezeichnet (durch MuPDF).
      6. verify_redaction prüft das Ergebnis; bei einem Problem -> RedactionError (der Aufrufer stellt
         den vorherigen Zustand wieder her – es gibt keine «halbe» Schwärzung).
    Noch nicht angewendete Markierungen auf der Seite bleiben Markierungen.
    Rückgabe: RedactionResult (Anzahl entfernter Anmerkungen/Felder/Links + Details).
    """
    rects = [fz.Rect(r) for r in rects if not fz.Rect(r).is_empty]
    res = RedactionResult(0)
    if not rects:
        return res

    def hits(r):
        return _touches(r, rects)

    removed = 0
    import boxes
    doc, pno = page.parent, page.number
    try:
        removed += boxes.strip_data(doc, pno, rects)
    except Exception as ex:
        raise RedactionError("Die gespeicherten Daten eines Textfelds im Bereich konnten nicht entfernt "
                             "werden (%s). Es wurde nichts geschwärzt." % type(ex).__name__)
    page = doc[pno]
    other_marks = [m for m in suspend_marks(page) if not any(m == r for r in rects)]
    for a in [a for a in page.annots() if a.type[0] != fz.PDF_ANNOT_POPUP and hits(a.rect)]:
        page.delete_annot(a)
        removed += 1
    for w in [w for w in page.widgets() if hits(w.rect)]:
        page.delete_widget(w)
        removed += 1
    for lnk in [l for l in page.get_links() if hits(l.get("from") or fz.Rect())]:
        page.delete_link(lnk)
        removed += 1
    digests = _image_digests(page, rects)
    # Durchgang 1: Text, Bildpixel, vollständig überdeckte Grafiken
    for r in rects:
        page.add_redact_annot(r, fill=fill, cross_out=False)
    page.apply_redactions(images=fz.PDF_REDACT_IMAGE_PIXELS,
                          graphics=fz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                          text=fz.PDF_REDACT_TEXT_REMOVE)
    page = doc[pno]                       # Seite neu laden (sonst veraltete Bild-/Grafikangaben)
    # Durchgang 2: komplexe Grafiken, die über die Fläche hinausragen, ganz entfernen
    complex_paths = _complex_paths(page, rects)
    if complex_paths:
        before = [dr for dr in page.get_drawings() if _drawing_hits(dr, rects)]
        for r in rects:
            page.add_redact_annot(r, fill=fill, cross_out=False)
        page.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE,
                              graphics=fz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                              text=fz.PDF_REDACT_TEXT_REMOVE)
        page = doc[pno]
        after = {_sig(dr) for dr in page.get_drawings()}
        fills = {tuple(round(v, 2) for v in r) for r in rects}
        lost = [dr for dr in before if _simple_drawing(dr) and _sig(dr) not in after
                and not (tuple(round(v, 2) for v in dr["rect"]) in fills and dr.get("fill") == tuple(fill))]
        _redraw_simple(page, lost)
        res.complex_removed = len(complex_paths)
    page = doc[pno]
    res.alternatives = strip_hidden_alternatives(doc, page)
    res.images = len(digests)
    page = doc[pno]
    restore_marks(page, other_marks)
    page = doc[pno]
    problems = verify_redaction(page, rects, digests)
    if problems:
        raise RedactionError("Die Schwärzung konnte nicht bestätigt werden: %s. Es wurde nichts geschwärzt."
                             % "; ".join(problems))
    out = RedactionResult(removed)
    out.complex_removed, out.alternatives, out.images = res.complex_removed, res.alternatives, res.images
    return out


# «Text schwärzen» (ab 1.9.3 auf Buchstabenebene): Flächen genau um die ausgewählten ZEICHEN – auch Teile
# eines Wortes. Die Zeichenrechtecke der PDF-Engine sind oft höher als der Zeilenabstand; eine Fläche in
# dieser Höhe würde auch Zeichen der Nachbarzeilen entfernen. Darum: kompakte Glyph-Höhen und je Variante
# ein Probedurchlauf an einer Kopie der Seite. Erst wenn GENAU die ausgewählten Zeichen verschwinden, wird
# die Fläche übernommen.
_TEXT_REDACT_SHRINK_Y = (0.0, 0.15, 0.3, 0.42)      # Einzug oben/unten (Anteil der Zeichenhöhe)
_TEXT_REDACT_SHRINK_X = (0.0, 0.2, 0.35)            # Einzug links/rechts (Anteil der Breite des Randzeichens)
_CHAR_FLAGS = fz.TEXT_PRESERVE_WHITESPACE | fz.TEXT_MEDIABOX_CLIP


def page_chars(page, small=False):
    """
    Alle Zeichen einer Seite in Lesereihenfolge: [(schlüssel, zeichen, rect, ursprung)].
    schlüssel = (block, zeile, span, zeichen) – gleich für normale und kompakte Glyph-Höhen.
    small=True: kompakte Glyph-Höhen (für die Schwärzungsflächen).
    """
    if small:
        fz.TOOLS.set_small_glyph_heights(True)
    try:
        d = page.get_text("rawdict", flags=_CHAR_FLAGS)
    finally:
        if small:
            fz.TOOLS.set_small_glyph_heights(False)
    out = []
    for bi, b in enumerate(d.get("blocks", [])):
        for li, ln in enumerate(b.get("lines", [])):
            for si, sp in enumerate(ln.get("spans", [])):
                for ci, ch in enumerate(sp.get("chars", [])):
                    out.append(((bi, li, si, ci), ch["c"], fz.Rect(ch["bbox"]), fz.Point(ch["origin"])))
    return out


def _char_key(c):
    """Zeichen + Position der Grundlinie (unabhängig von der Glyph-Höhe)."""
    return (c[1], round(c[3].x, 1), round(c[3].y, 1))


def _dry_run_removed(page, rects):
    """Schwärzt eine Kopie der Seite (nur Text) und gibt die entfernten Zeichen zurück (Counter von
    (zeichen, x, y)). Leerzeichen zählen nicht."""
    from collections import Counter
    doc = page.parent
    tmp = fz.open()
    try:
        tmp.insert_pdf(doc, from_page=page.number, to_page=page.number)
        tp = tmp[0]
        for a in list(tp.annots(types=[fz.PDF_ANNOT_REDACT])):    # vorhandene Markierungen nicht mit anwenden
            tp.delete_annot(a)
        tp = tmp[0]
        before = Counter(_char_key(c) for c in page_chars(tp) if c[1].strip())
        for r in rects:
            tp.add_redact_annot(r)
        tp.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE, graphics=fz.PDF_REDACT_LINE_ART_NONE,
                            text=fz.PDF_REDACT_TEXT_REMOVE)
        after = Counter(_char_key(c) for c in page_chars(tmp[0]) if c[1].strip())
        return before - after
    finally:
        tmp.close()


def text_redaction_rects(page, keys):
    """
    Flächen für «Text schwärzen»: je Textzeile ein Rechteck um genau die ausgewählten Zeichen
    (keys = {(block, zeile, span, zeichen)} aus page_chars). Leerzeichen werden nicht geschwärzt.
    Vor der Rückgabe wird an einer Kopie der Seite geprüft, dass das Schwärzen GENAU diese Zeichen
    entfernt – nicht mehr und nicht weniger. Gelingt das mit keiner Variante (z. B. sehr enger
    Zeilenabstand, überlappende Zeichen), SecurityError.
    """
    from collections import Counter
    keys = set(keys)
    if not keys:
        return []
    big = page_chars(page)
    small = page_chars(page, small=True)
    if [(c[0], c[1]) for c in big] != [(c[0], c[1]) for c in small]:
        raise SecurityError("Die Textauswahl konnte nicht eindeutig bestimmt werden.")
    sel = [c for c in small if c[0] in keys and c[1].strip()]
    if not sel:
        return []
    expected = Counter(_char_key(c) for c in sel)
    # zusammenhängende Teile je Zeile (eine Zeile kann bei Lücken mehrere Flächen ergeben)
    order = {c[0]: i for i, c in enumerate(small)}
    groups, cur = [], []
    for c in sel:
        if cur and (c[0][:2] != cur[-1][0][:2] or any(
                small[k][1].strip() and small[k][0] not in keys for k in range(order[cur[-1][0]] + 1, order[c[0]]))):
            groups.append(cur)
            cur = []
        cur.append(c)
    groups.append(cur)
    page_rect = page.rect * page.derotation_matrix if page.rotation else page.rect
    page_rect = fz.Rect(page_rect).normalize()
    for fy in _TEXT_REDACT_SHRINK_Y:
        for fx in _TEXT_REDACT_SHRINK_X:
            rects = []
            for g in groups:
                r = fz.Rect(g[0][2])
                for c in g[1:]:
                    r |= c[2]
                h = r.height * fy
                left = abs(g[0][2].width) * fx
                right = abs(g[-1][2].width) * fx
                n = fz.Rect(r.x0 + left, r.y0 + h, r.x1 - right, r.y1 - h) & page_rect
                if n.width >= 0.5 and n.height >= 1:
                    rects.append(n)
            if len(rects) != len(groups):
                continue
            if _dry_run_removed(page, rects) == expected:
                return rects
    raise SecurityError("Diese Textstelle lässt sich nicht genau schwärzen, ohne benachbarten Text mit zu "
                        "entfernen (z. B. sehr enger Zeilenabstand oder überlappende Zeichen). Bitte «Bereich "
                        "schwärzen» verwenden.")


def _words_inside(page, rect):
    """Wörter, deren Mittelpunkt in rect liegt."""
    rect = fz.Rect(rect)
    out = []
    for w in page.get_text("words", clip=rect):
        wr = fz.Rect(w[:4])
        if w[4].strip() and rect.contains(fz.Point((wr.x0 + wr.x1) / 2, (wr.y0 + wr.y1) / 2)):
            out.append(w[4])
    return out


def _chars_inside(page, rect):
    """Einzelne Zeichen (auch unsichtbare), die eine Fläche berühren – strenger als _words_inside."""
    rect = fz.Rect(rect)
    n = 0
    raw = page.get_text("rawdict", clip=rect + (-1, -1, 1, 1),
                        flags=fz.TEXT_PRESERVE_WHITESPACE | fz.TEXT_MEDIABOX_CLIP)
    for b in raw.get("blocks", []):
        for ln in b.get("lines", []):
            for sp in ln.get("spans", []):
                for ch in sp.get("chars", []):
                    if ch["c"].strip():
                        cr = fz.Rect(ch["bbox"])
                        c = fz.Point((cr.x0 + cr.x1) / 2, (cr.y0 + cr.y1) / 2)
                        if rect.contains(c):
                            n += 1
    return n


def region_words(doc, pno, rect):
    """
    Wörter in einer geschwärzten Fläche, die NICHT aus einem eigenen, nachträglich gesetzten Textfeld stammen.
    Ab 2.0.1 wird die Herkunft geprüft statt des Wortlauts: Die Fläche wird an einer KOPIE der Seite geprüft,
    in der die Aufrufe der Textfeld-Objekte (Text/Formel) entfernt sind. Was dann noch in der Fläche steht,
    gehört zum übrigen Seiteninhalt und wird gemeldet – auch unter einem Formel-Feld oder einem Feld, dessen
    gespeicherte Daten nicht zum dargestellten Inhalt passen. Textfelder, die vor dem Schwärzen die Fläche
    berührten, haben beim Schwärzen ihre Daten verloren und gelten nicht mehr als Textfeld.
    Rückgabe: Liste der Wörter (leer = nichts gefunden).
    """
    import boxes
    rect = fz.Rect(rect)
    page = doc[pno]
    if not page.get_text("words", clip=rect):
        return []
    own = [b for b in boxes.list_boxes(doc, pno)
           if b.data.get("kind") != "image" and not (fz.Rect(b.rect) & rect).is_empty]
    if not own:
        target = page
        tmp = None
    else:
        tmp = fz.open()
        tmp.insert_pdf(doc, from_page=pno, to_page=pno)
        target = tmp[0]
        for b in own:
            boxes._cut(tmp, target, b.name)
            target = tmp[0]
    try:
        out = []
        for w in target.get_text("words", clip=rect):
            wr = fz.Rect(w[:4])
            c = fz.Point((wr.x0 + wr.x1) / 2, (wr.y0 + wr.y1) / 2)
            if w[4].strip() and rect.contains(c):
                out.append(w[4])
        return out
    finally:
        if tmp is not None:
            tmp.close()


def verify_redaction(page, rects, digests=None):
    """
    Prüft eine Seite nach dem Schwärzen. Gibt eine Liste von Problemen zurück (leer = bestätigt):
    kein Textzeichen mehr in den Flächen (auch unsichtbar), keine Anmerkungen/Formularfelder/Links und
    keine Textfeld-Daten, die sie berühren, keine komplexen Vektorgrafiken mehr, die sie berühren,
    keine Originalbilder (gleiche Prüfsumme wie vorher) mehr im Bereich und keine Alternativtexte
    oder privaten Daten mehr auf der Seite.
    """
    import boxes
    problems = []
    rects = [fz.Rect(r) for r in rects if not fz.Rect(r).is_empty]

    def hits(x):
        return _touches(x, rects)
    try:
        if any(_words_inside(page, r) or _chars_inside(page, r) for r in rects):
            problems.append("Text in der geschwärzten Fläche gefunden")
        if any(hits(a.rect) for a in page.annots() if a.type[0] not in (fz.PDF_ANNOT_POPUP, fz.PDF_ANNOT_REDACT)):
            problems.append("Anmerkung im Bereich")
        if any(hits(w.rect) for w in page.widgets()):
            problems.append("Formularfeld im Bereich")
        if any(hits(lnk.get("from") or fz.Rect()) for lnk in page.get_links()):
            problems.append("Link im Bereich")
        if any(hits(b.rect) for b in boxes.list_boxes(page.parent, page.number) if b.data.get("kind") != "image"):
            problems.append("Textfeld-Daten im Bereich")
        if _complex_paths(page, rects):
            problems.append("Vektorgrafik im Bereich")
        if digests and (_image_digests(page, rects) & set(digests)):
            problems.append("Originalbild im Bereich unverändert")
        if alt_texts_in_page(page.parent, page):
            problems.append("Alternativtext auf der Seite")
        if any(page.parent.xref_get_key(page.xref, k)[0] != "null" for k in _HIDDEN_PAGE_KEYS):
            problems.append("Vorschaubild/private Daten der Seite")
    except Exception as ex:
        problems.append("Prüfung nicht möglich (%s)" % type(ex).__name__)
    return sorted(set(problems))


# --------------------------------------------------------------------------
# Prüfung der gespeicherten Datei (Revisionen, nicht referenzierte Objekte, Rohdaten) – blockweise
# --------------------------------------------------------------------------
def iter_blocks(raw, overlap, block=None):
    """Blöcke (start, neu_ab, daten) über raw (bytes/memoryview). Aufeinanderfolgende Blöcke überlappen um
    `overlap` Bytes, damit Treffer über Blockgrenzen gefunden werden; gezählt wird ein Treffer nur im ersten
    Block, in dem er vollständig liegt (Ende > neu_ab)."""
    block = block or SCAN_BLOCK
    mv = memoryview(raw)
    n = len(mv)
    pos = 0
    while pos < n:
        end = min(n, pos + block)
        start = max(0, pos - overlap)
        yield start, pos, bytes(mv[start:end])
        pos = end


def count_raw(raw, pattern, lower=False, block=None):
    """Anzahl Vorkommen von pattern (bytes) in raw – blockweise, ohne raw vollständig zu kopieren."""
    n = 0
    for start, pos, blk in iter_blocks(raw, len(pattern) - 1, block):
        if lower:
            blk = blk.lower()
        i = blk.find(pattern)
        while i >= 0:
            if start + i + len(pattern) > pos:
                n += 1
            i = blk.find(pattern, i + len(pattern))
    return n


def regex_raw(raw, rx, overlap, block=None):
    """Alle Treffer eines Byte-Regex (Treffer bis `overlap` Bytes Länge werden über Blockgrenzen gefunden)."""
    out = []
    for start, pos, blk in iter_blocks(raw, overlap, block):
        for m in rx.finditer(blk):
            if start + m.end() > pos:
                out.append(m.group(0))
    return out


def _raw_term_patterns(t):
    """(muster_für_kleingeschriebene_daten, muster_für_originaldaten). Die zweite Menge enthält nur Schreibweisen,
    die bytes.lower() NICHT auf ein Muster der ersten abbildet (Nicht-ASCII-Grossbuchstaben wie «Ü») – sonst würde
    dieselbe Fundstelle doppelt gezählt."""
    low = {t.lower().encode(e, "ignore") for e in ("utf-8", "latin-1", "utf-16-be", "utf-16-le")}
    other = {v.encode(e, "ignore") for v in {t.upper(), t.title()} for e in ("utf-8", "utf-16-be", "utf-16-le")}
    return {p for p in low if len(p) >= 2}, {p for p in other if p.lower() not in low and len(p) >= 2}


def scan_raw_terms(raw, terms, block=None):
    """Begriffe in den Rohdaten (Gross-/Kleinschreibung egal für ASCII; UTF-8, Latin-1, UTF-16 BE/LE).
    Blockweise mit Überlappung -> auch Treffer genau auf einer Blockgrenze werden gezählt."""
    pats = {t: _raw_term_patterns(t) for t in terms}
    longest = max([len(p) for lo, ot in pats.values() for p in lo | ot] or [1])
    found = {}
    for start, pos, blk in iter_blocks(raw, longest - 1, block):
        low = blk.lower()
        for t, (lo, ot) in pats.items():
            for data, plist in ((low, lo), (blk, ot)):
                for p in plist:
                    i = data.find(p)
                    while i >= 0:
                        if start + i + len(p) > pos:
                            found[t] = found.get(t, 0) + 1
                        i = data.find(p, i + len(p))
    return found


_TRAILER_RX = re.compile(rb"trailer\s*(<<.*?>>)\s*startxref", re.S)
_XREFSTM_RX = re.compile(rb"<<[^<>]*?/Type\s*/XRef[^<>]*?>>")
_PREV_RX = re.compile(rb"/Prev\s+\d+")
TRAILER_OVERLAP = 256 * 1024


def file_structure_problems(raw, doc):
    """
    Prüft eine gespeicherte PDF (raw = Dateiinhalt, doc = daraus geöffnet) auf Spuren früherer Fassungen:
    genau eine Revision (ein startxref, kein /Prev, PDF-Engine zählt genau eine Fassung), keine nicht
    referenzierten Objekte. Rohdaten werden blockweise gelesen. Rückgabe: Liste von Problemen.
    """
    problems = []
    n_sx = count_raw(raw, b"startxref")
    if n_sx != 1:
        problems.append("Datei enthält %d Revisionen (frühere Fassungen)" % n_sx)
    trailers = regex_raw(raw, _TRAILER_RX, TRAILER_OVERLAP) + regex_raw(raw, _XREFSTM_RX, TRAILER_OVERLAP)
    if any(_PREV_RX.search(t) for t in trailers):
        problems.append("Datei verweist auf frühere Fassungen (/Prev)")
    try:
        vc = int(getattr(doc, "version_count", 1))
        if vc != 1:
            problems.append("PDF-Engine zählt %d Fassungen" % vc)
    except Exception:
        problems.append("Anzahl Fassungen nicht prüfbar")
    n = doc.xref_length()
    seen, todo = set(), []
    trailer = doc.pdf_trailer() or ""
    todo += [int(m) for m in re.findall(r"(\d+) 0 R", trailer)]
    while todo:
        x = todo.pop()
        if x in seen or not (0 < x < n):
            continue
        seen.add(x)
        try:
            todo += [int(m) for m in re.findall(r"(\d+) 0 R", doc.xref_object(x, compressed=True) or "")]
        except Exception:
            pass
    unref = []
    for x in range(1, n):
        if x in seen:
            continue
        try:
            obj = doc.xref_object(x, compressed=True)
        except Exception:
            obj = ""
        if obj and obj.strip() not in ("null", ""):
            unref.append(x)
    if unref:
        problems.append("%d nicht referenzierte Objekt(e)" % len(unref))
    return problems

_HEX_STR = re.compile(r"<([0-9A-Fa-f\s]{2,})>")       # «<<» kann nicht passen (kein Hex-Zeichen)
_NAME = re.compile(r"/[^\s/<>\[\]()%{}]+")
_FONT_TYPES = ("/Font", "/FontDescriptor", "/CMap", "/EmbeddedFile", "/XRef", "/ObjStm")
_FONT_SUBTYPES = ("/Image", "/Type1C", "/CIDFontType0C", "/OpenType")


def _bounded_stream(doc, x, limit):
    """
    Inhalt eines Datenstroms, höchstens `limit` Bytes entpackt (Schutz vor «Entpack-Bomben»), über die eigene
    Decoderkette (pdfstreams): Rückgabe (bytes, probleme). Wirft pdfstreams.StreamError (LimitExceeded,
    Unsupported) – der Aufrufer meldet das als «nicht geprüft». Auch bei verschlüsselten Dateien liefert die
    Engine mit xref_stream_raw bereits entschlüsselte Rohdaten (geprüft); entpackt wird immer hier.
    """
    return pdfstreams.decode_xref(doc, x, limit)


def stream_bytes(doc, x, limit=MAX_STREAM_DECODE):
    """Inhalts-/Formular-Datenstrom zum Lesen oder Bearbeiten – begrenzt entpackt. Abgeschnittene Daten werden
    wie von der Engine verwendet (sie stellt dieselben Bytes dar). Nicht entpackbar/zu gross -> SecurityError."""
    try:
        data, _probs = pdfstreams.decode_xref(doc, x, limit)
    except pdfstreams.LimitExceeded:
        raise SecurityError("Ein Datenstrom der PDF ist entpackt zu gross (über %s)." % fmt_mb(limit))
    except pdfstreams.StreamError as ex:
        raise SecurityError("Ein Datenstrom der PDF kann nicht sicher gelesen werden (%s)." % ex)
    return data


def _strings_in_object(text):
    """Text eines Objekts mit entschlüsselten Zeichenketten: Hex (Latin-1 und UTF-16) und – ab 2.0.1 – auch
    Literal-Zeichenketten mit Escape-Folgen (z. B. «M\\374ller»; die Engine gibt Nicht-ASCII-Zeichen so aus)."""
    extra = []
    for m in _LIT_STR.finditer(text):
        lit = m.group(0)
        if "\\" in lit:
            try:
                extra.append(pdfstreams.text_string(pdfstreams.parse(lit)))
            except Exception:
                pass
    for m in _HEX_STR.finditer(text):
        h = re.sub(r"\s", "", m.group(1))
        try:
            b = bytes.fromhex(h + ("0" if len(h) % 2 else ""))
        except ValueError:
            continue
        extra.append(b.decode("utf-16", "ignore") if b[:2] in (b"\xfe\xff", b"\xff\xfe") else b.decode("latin-1"))
    return text + "\n" + "\n".join(extra)


def _term_pattern(term, whole_word):
    t = re.escape(term)
    if whole_word:
        t = r"(?<![0-9A-Za-zÀ-ÖØ-öø-ÿ])" + t + r"(?![0-9A-Za-zÀ-ÖØ-öø-ÿ])"
    return re.compile(t, re.IGNORECASE)

def pdf_residues(doc, terms, strict, raw=None):
    """
    Sucht Begriffe in den PDF-Objekten und (begrenzt entpackten) Datenströmen eines Dokuments.
      strict=True  («Alle Treffer»-Begriffe): überall, auch in Inhaltsströmen, als Teilwort, dazu in den
                   Rohdaten der Datei (raw, blockweise), auch als UTF-16.
      strict=False (Wörter aus geschwärzten Flächen): nur dort, wo kein sichtbarer Text steht – also NICHT in
                   Seiten-Inhaltsströmen, Formular-Objekten, Schriften und Bildern (dort ist dasselbe Wort an
                   anderer Stelle legitim sichtbar; die Flächen selbst prüft region_words). Ganze Wörter,
                   PDF-Namen (/Name) und Textfeld-Daten (eigene Prüfung) zählen nicht.
    Nicht durchsucht werden: eingebettete Dateien (Prüfprozess, siehe attachment_texts), Bilder, Schriften
    sowie Datenströme mit anderen Filtern als FlateDecode oder über MAX_SCAN_STREAM – diese werden in
    `unchecked` gemeldet (nur bei strict oder wenn sie nicht zu Schrift/Bild/Inhalt gehören).
    Rückgabe ({begriff: anzahl}, unchecked).
    """
    import boxes
    terms = [t for t in terms if len(t) >= 3]
    found, unchecked = {}, []
    if not terms:
        return found, unchecked
    pats = {t: _term_pattern(t, not strict) for t in terms}
    content = set()
    for page in doc:
        try:
            content.update(page.get_contents())
        except Exception:
            pass
    budget, reasons = MAX_SCAN_TOTAL, {}

    def note(reason, x):
        reasons.setdefault(reason, []).append(x)
    box_str = re.compile(r"/" + boxes.KEY + r"\s*(?:\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>)")
    for x in range(1, doc.xref_length()):
        try:
            obj = doc.xref_object(x, compressed=True) or ""
        except Exception:
            note("Objekt nicht lesbar", x)
            continue
        typ = doc.xref_get_key(x, "Type")[1]
        sub = doc.xref_get_key(x, "Subtype")[1]
        fontprog = re.search(r"/Length[123]\b", obj) is not None
        if typ in ("/XRef", "/ObjStm"):
            continue
        text = _strings_in_object(box_str.sub(" ", obj))
        if not strict:
            text = _NAME.sub(" ", text)
        for t, rx in pats.items():
            k = len(rx.findall(text))
            if k:
                found[t] = found.get(t, 0) + k
        if not doc.xref_is_stream(x) or typ == "/EmbeddedFile" or sub in _FONT_SUBTYPES or fontprog:
            continue
        visible = x in content or sub == "/Form" or typ in _FONT_TYPES
        if visible and not strict:
            continue
        if budget <= 0:
            note("Gesamtgrenze %s erreicht" % fmt_mb(MAX_SCAN_TOTAL), x)
            continue
        try:
            data, probs = _bounded_stream(doc, x, min(MAX_SCAN_STREAM, budget))
        except pdfstreams.LimitExceeded:
            note("entpackt grösser als %s" % fmt_mb(min(MAX_SCAN_STREAM, budget)), x)
            continue
        except pdfstreams.Unsupported as ex:
            note("Filter nicht unterstützt (%s)" % ex, x)
            continue
        except MemoryError:
            note("Speichergrenze", x)
            continue
        except Exception as ex:
            note("fehlerhaft (%s)" % (ex if isinstance(ex, pdfstreams.StreamError) else type(ex).__name__), x)
            continue
        for pr in probs:                       # Teilinhalt wird durchsucht, gilt aber NICHT als vollständig geprüft
            note(pr, x)
        budget -= len(data)
        stext = data.decode("latin-1")
        if data[:2] in (b"\xfe\xff", b"\xff\xfe"):
            stext += "\n" + data.decode("utf-16", "ignore")
        else:
            stext += "\n" + data.decode("utf-16-be", "ignore")
        if not strict:
            stext = _NAME.sub(" ", stext)
        for t, rx in pats.items():
            k = len(rx.findall(stext))
            if k:
                found[t] = found.get(t, 0) + k
    if strict and raw is not None:
        for t, n in scan_raw_terms(raw, terms).items():
            found[t] = found.get(t, 0) + n
    for reason, xs in sorted(reasons.items()):
        unchecked.append("Datenströme nicht (vollständig) durchsuchbar: %s – %d Objekt(e), z. B. %s"
                         % (reason, len(xs), ", ".join(str(v) for v in xs[:5])))
    return found, unchecked

def raw_occurrences(raw, doc, terms):
    """«Alle Treffer»-Begriffe in Rohdaten, Objekten und entpackten Datenströmen. Rückgabe {begriff: anzahl}."""
    return pdf_residues(doc, terms, True, raw)[0]


def _link_text(lnk):
    return " ".join(str(lnk.get(k) or "") for k in ("uri", "file", "nameddest", "name"))


def searchable_extras(doc, unchecked):
    """Zusätzliche Fundorte: Alternativtexte (Inhaltsströme, Strukturbaum) und Anhang-Inhalte."""
    out = []
    for page in doc:
        try:
            for _x, t in alt_texts_in_page(doc, page):
                out.append(("Alternativtexte (Seite %d)" % (page.number + 1), t))
            for key in _HIDDEN_PAGE_KEYS[:1]:
                if doc.xref_get_key(page.xref, key)[0] != "null":
                    out.append(("Private Anwendungsdaten (Seite %d)" % (page.number + 1),
                                doc.xref_object(page.xref)))
        except Exception as ex:
            unchecked.append("Alternativtexte Seite %d (%s)" % (page.number + 1, type(ex).__name__))
    try:
        for _x, _pages, texts in _struct_elems(doc):
            for t in texts.values():
                out.append(("Alternativtexte (Strukturbaum)", t))
    except Exception as ex:
        unchecked.append("Strukturbaum (%s)" % type(ex).__name__)
    out += [(label, text) for label, text, _id in attachment_texts(doc, unchecked)]
    return out


def hidden_occurrences(doc, term, unchecked=None, extras=None):
    """
    Wo kommt der Begriff ausserhalb des sichtbaren Seiteninhalts noch vor?
    Bereiche, die nicht geprüft werden konnten, werden in `unchecked` (Liste) eingetragen –
    sie werden NICHT still als «sauber» behandelt.
    """
    import boxes
    rx = re.compile(re.escape(term), re.IGNORECASE)
    places = {}
    unchecked = unchecked if unchecked is not None else []

    def add(k):
        places[k] = places.get(k, 0) + 1

    def guard(label, fn):
        try:
            fn()
        except Exception as ex:
            unchecked.append("%s (%s)" % (label, type(ex).__name__))

    def meta():
        for v in (doc.metadata or {}).values():
            if isinstance(v, str) and rx.search(v):
                add("Dokumenteigenschaften")

    def xmp():
        if rx.search(doc.get_xml_metadata() or ""):
            add("XMP-Metadaten")

    def toc():
        for e in doc.get_toc(simple=True):
            if rx.search(e[1]):
                add("Lesezeichen")

    def pages():
        for page in doc:
            for a in page.annots():
                info = a.info or {}
                if any(rx.search(info.get(k) or "") for k in ("content", "title", "subject")):
                    add("Kommentare/Notizen")
            for w in page.widgets():
                if isinstance(w.field_value, str) and rx.search(w.field_value):
                    add("Formularfelder")
            for lnk in page.get_links():
                if rx.search(_link_text(lnk)):
                    add("Links")

    def boxdata():
        for x in boxes.all_data_xrefs(doc):
            if rx.search(boxes.data_text(doc, x)):
                add("Textfeld-Daten")

    def embedded():
        for i in range(doc.embfile_count()):
            info = doc.embfile_info(i)
            if any(rx.search(str(info.get(k) or "")) for k in ("name", "filename", "ufilename", "desc")):
                add("Eingebettete Dateien (Name/Beschreibung)")
    def extra():
        for place, text in (extras if extras is not None else searchable_extras(doc, unchecked)):
            if rx.search(text or ""):
                add(re.sub(r" «.*?»| \(Seite \d+\)", "", place))
    for label, fn in (("Dokumenteigenschaften", meta), ("XMP-Metadaten", xmp), ("Lesezeichen", toc),
                      ("Kommentare/Formularfelder/Links", pages), ("Textfeld-Daten", boxdata),
                      ("Eingebettete Dateien", embedded), ("Alternativtexte/Anhänge", extra)):
        guard(label, fn)
    return places


def redaction_audit(doc, regions=(), full_terms=(), hidden_terms=()):
    """
    Gesamtprüfung eines geschwärzten Dokuments (vor und nach dem Speichern).
      regions:      [(seite, rect)] – dort darf kein Text mehr stehen
      full_terms:   «Alle Treffer schwärzen»-Begriffe – dürfen nirgends mehr vorkommen (auch nicht im Seitentext)
      hidden_terms: Wörter aus geschwärzten Flächen – dürfen nicht in versteckten Bereichen vorkommen
                    (Metadaten, Lesezeichen, Kommentare, Felder, Links, Textfeld-Daten, Anhang-Namen)
    Rückgabe: (funde {begriff/bereich: {ort: anzahl}}, nicht_geprüft [text])
    """
    found, unchecked = {}, []
    for pno, r in regions:
        try:
            if pno >= doc.page_count:
                unchecked.append("Fläche auf Seite %d (Seite fehlt)" % (pno + 1))
                continue
            if region_words(doc, pno, r):
                found.setdefault("Geschwärzte Fläche auf Seite %d" % (pno + 1), {})["Seitentext"] = 1
        except Exception as ex:
            unchecked.append("Fläche auf Seite %d (%s)" % (pno + 1, type(ex).__name__))
    for t in full_terms:
        try:
            n = sum(len(p.search_for(t)) for p in doc)
            if n:
                found.setdefault(t, {})["Seitentext"] = n
        except Exception as ex:
            unchecked.append("Seitentext für «%s» (%s)" % (t, type(ex).__name__))
    terms = sorted(set(full_terms) | set(hidden_terms))
    extras = searchable_extras(doc, unchecked) if terms else []
    for t in terms:
        places = hidden_occurrences(doc, t, unchecked, extras)
        if places:
            found.setdefault(t, {}).update(places)
    return found, sorted(set(unchecked))


_LIT_STR = re.compile(r"\((?:\\.|[^\\()])*\)")


def _purge_other_objects(doc, rx):
    """
    Entfernt einen Begriff aus weiteren PDF-Objekten, die nicht sichtbar dargestellt werden (z. B. private
    Einträge im Katalog, unbekannte Datenströme): in Zeichenketten und in Datenströmen wird der Begriff
    durch «XXXXX» ersetzt. Seiteninhalte, Formular-Objekte, Schriften, Bilder, eingebettete Dateien und
    Textfeld-Daten bleiben unberührt (sie werden an anderer Stelle behandelt). Gibt die Anzahl geänderter
    Objekte zurück. Nicht entpackbare Datenströme werden nicht verändert (sie meldet die Prüfung als
    «nicht durchsuchbar»).
    """
    import boxes
    content = set()
    for page in doc:
        try:
            content.update(page.get_contents())
        except Exception:
            pass
    rep = "XXXXX"

    def lit(m):
        return rx.sub(rep, m.group(0))

    def hexs(m):
        h = re.sub(r"\s", "", m.group(1))
        try:
            b = bytes.fromhex(h + ("0" if len(h) % 2 else ""))
        except ValueError:
            return m.group(0)
        u16 = b[:2] in (b"\xfe\xff", b"\xff\xfe")
        txt = b.decode("utf-16", "ignore") if u16 else b.decode("latin-1")
        if not rx.search(txt):
            return m.group(0)
        txt = rx.sub(rep, txt)
        out = (b"\xfe\xff" + txt.encode("utf-16-be")) if u16 else txt.encode("latin-1", "replace")
        return "<" + out.hex().upper() + ">"
    changed = 0
    for x in range(1, doc.xref_length()):
        try:
            typ = doc.xref_get_key(x, "Type")[1]
            sub = doc.xref_get_key(x, "Subtype")[1]
            if typ in ("/XRef", "/ObjStm", "/EmbeddedFile") or typ in _FONT_TYPES or sub in _FONT_SUBTYPES \
                    or sub in ("/Image", "/Form") or x in content:
                continue
            obj = doc.xref_object(x, compressed=False) or ""
            if boxes.KEY in obj:
                continue
            new_obj = _HEX_STR.sub(hexs, _LIT_STR.sub(lit, obj))
            is_stream = doc.xref_is_stream(x)
            data = new_data = None
            if is_stream:
                if re.search(r"/Length[123]\b", obj):
                    continue
                try:
                    data = stream_bytes(doc, x, MAX_SCAN_STREAM)
                except SecurityError:
                    continue                  # bleibt unverändert; die Prüfung meldet ihn als «nicht geprüft»
                t = data.decode("latin-1")
                new_data = rx.sub(rep, t).encode("latin-1")
                if b"\x00" in data:           # UTF-16-Text im Datenstrom
                    for enc in ("utf-16-be", "utf-16-le"):
                        u = new_data.decode(enc, "ignore")
                        if rx.search(u) and len(u) * 2 == len(new_data):
                            new_data = rx.sub(rep, u).encode(enc)
            if new_obj == obj and (not is_stream or new_data == data):
                continue
            if new_obj != obj:
                doc.update_object(x, new_obj)
            if is_stream:
                if doc.xref_get_key(x, "DecodeParms")[0] != "null":
                    doc.xref_set_key(x, "DecodeParms", "null")
                doc.update_stream(x, new_data)          # setzt Filter/Länge neu
            changed += 1
        except Exception:
            continue
    return changed


def purge_term(doc, term):
    """Entfernt einen Begriff auch ausserhalb des Seiteninhalts (für «Treffer schwärzen»)."""
    if not term:
        return {}
    rx = re.compile(re.escape(term), re.IGNORECASE)
    stats = {"metadaten": 0, "lesezeichen": 0, "anmerkungen": 0, "formularfelder": 0, "xmp": 0, "links": 0,
             "textfeld-daten": 0}
    meta = doc.metadata or {}
    new = {k: v for k, v in meta.items() if isinstance(v, str)}
    for k, v in list(new.items()):
        if v and rx.search(v):
            new[k] = rx.sub("█" * 5, v)
            stats["metadaten"] += 1
    if stats["metadaten"]:
        doc.set_metadata({k: v for k, v in new.items() if k in ("title", "author", "subject", "keywords",
                                                                "creator", "producer")})
    try:
        xmp = doc.get_xml_metadata() or ""
        if xmp and rx.search(xmp):
            doc.del_xml_metadata()
            stats["xmp"] += 1
    except Exception:
        pass
    toc = doc.get_toc(simple=True)
    changed = False
    for e in toc:
        if rx.search(e[1]):
            e[1] = rx.sub("█" * 5, e[1])
            changed = True
            stats["lesezeichen"] += 1
    if changed:
        doc.set_toc(toc)
    for page in doc:
        for a in [a for a in page.annots() if a.type[0] != fz.PDF_ANNOT_POPUP and
                  (rx.search((a.info or {}).get("content", "") or "")
                   or rx.search((a.info or {}).get("title", "") or "")
                   or rx.search((a.info or {}).get("subject", "") or ""))]:
            page.delete_annot(a)
            stats["anmerkungen"] += 1
        for w in page.widgets():
            v = w.field_value
            if isinstance(v, str) and rx.search(v):
                w.field_value = rx.sub("", v)
                w.update()
                stats["formularfelder"] += 1
        for lnk in [l for l in page.get_links() if rx.search(_link_text(l))]:
            page.delete_link(lnk)
            stats["links"] += 1
    import boxes
    for x in boxes.all_data_xrefs(doc):        # Fehler hier werden NICHT verschluckt
        if rx.search(boxes.data_text(doc, x)):
            doc.xref_set_key(x, boxes.KEY, "null")
            stats["textfeld-daten"] += 1
    # Alternativtexte (markierte Inhalte, Strukturbaum) mit dem Begriff
    for page in doc:
        for x in _stream_xrefs(doc, page):
            data = stream_bytes(doc, x)

            def drop(m):
                txt = _decode_pdf_string(re.sub(rb"^/\w+\s*", b"", m.group(0)))
                return b"" if rx.search(txt) else m.group(0)
            new = _ALT_IN_STREAM.sub(drop, data)
            if new != data:
                doc.update_stream(x, new)
                stats["alternativtexte"] = stats.get("alternativtexte", 0) + 1
        if doc.xref_get_key(page.xref, "PieceInfo")[0] != "null" and rx.search(doc.xref_object(page.xref)):
            doc.xref_set_key(page.xref, "PieceInfo", "null")
            stats["private daten"] = stats.get("private daten", 0) + 1
    for x, _pages, texts in _struct_elems(doc):
        for k, t in texts.items():
            if rx.search(t):
                doc.xref_set_key(x, k, "null")
                stats["alternativtexte"] = stats.get("alternativtexte", 0) + 1
    # Anhänge, deren Inhalt den Begriff enthält, werden entfernt (entpackt/durchsucht im Prüfprozess)
    hits = [ident for _label, text, ident in attachment_texts(doc, []) if rx.search(text or "")]
    for ident in hits:
        try:
            remove_attachment(doc, ident)
            stats["anhänge"] = stats.get("anhänge", 0) + 1
        except Exception:
            pass
    stats["weitere objekte"] = _purge_other_objects(doc, rx)
    return {k: v for k, v in stats.items() if v}


def words_in_rect(page, rect, min_len=4):
    """Wörter, die eine Schwärzung entfernt (für die Restprüfung beim Speichern)."""
    out = set()
    for w in page.get_text("words", clip=fz.Rect(rect)):
        word = w[4].strip(".,;:!?()[]{}\"'«»“”‘’<>")
        if len(word) >= min_len:
            out.add(word)
    return out


# Aktionen, die etwas ausführen, Dateien/Programme öffnen oder Daten übertragen könnten
AA_TRIGGERS = ("O", "C", "K", "F", "V", "E", "X", "D", "U", "Fo", "Bl", "PO", "PC", "PV", "PI",
               "WC", "WS", "DS", "WP", "DP")
RISKY_ACTIONS = {"/JavaScript": "JavaScript", "/Launch": "Programmstart (Launch)",
                 "/SubmitForm": "Formular-Übermittlung", "/ImportData": "Daten-Import",
                 "/GoToR": "Sprung in andere Datei", "/GoToE": "Sprung in eingebettete Datei",
                 "/URI": "Webadresse (Link)", "/Rendition": "Medienwiedergabe", "/Sound": "Ton",
                 "/Movie": "Film", "/RichMediaExecute": "RichMedia"}
AUTO_KEYS = ("OpenAction", "AA")
# ab 2.0.2: Aktionsarten, die der PDF Editor kennt und die nichts ausführen/übertragen (Sprung, Ebenen, Anzeige).
# Jede ANDERE Aktionsart (auch fehlende/unlesbare /S) gilt als «unbekannt» -> Dokument «nicht vollständig
# überprüft» (secstate). Ausgeführt wird ohnehin keine Aktion.
BENIGN_ACTIONS = {"/GoTo", "/GoToDp", "/Thread", "/Named", "/SetOCGState", "/Hide", "/ResetForm", "/Trans",
                  "/GoTo3DView", "/NOP", "/SetState"}
UNKNOWN_ACTION = "Unbekannte Aktion (nicht vollständig überprüfbar)"
XFA_FORM = "XFA-Formular (Skripte möglich, nicht unterstützt)"
ACTION_KEYS = ("A", "OpenAction", "Next")
MAX_ACTION_CHAIN = 256          # ab 2.1.1: höchstens so viele Aktionen je Kette (/Next), sonst «unbekannt»
_CHAIN_LIMIT = object()          # Marke: Kette zu lang, zu tief oder unlesbar


def _action_chain(doc, x, key, follow_refs=True):
    """
    Ab 2.1.1: ALLE Aktionen einer Aktions-Angabe (x, key) – auch eingebettete Wörterbücher, /Next als einzelnes
    Wörterbuch, als Array und als Verweis, beliebig verschachtelt (vorher wurde nur die erste Stufe geprüft:
    «/A << /S /GoTo /Next << /S /JavaScript … >> >>» blieb unerkannt und beim Bereinigen erhalten).
    Rückgabe: (arten, verweise) – arten: Liste von Aktionsarten ("/GoTo", …; None = fehlende/unlesbare Art,
    _CHAIN_LIMIT = Grenze erreicht); verweise: Objektnummern verwiesener Aktionen (nur follow_refs=False).
    /OpenAction als Array ist ein Sprungziel (wie /GoTo).
    """
    t, v = doc.xref_get_key(x, key)
    if t in ("null", ""):
        return [], []
    if key == "OpenAction" and t == "array":
        return ["/GoTo"], []
    kinds, refs, seen = [], [], set()
    try:
        root = pdfstreams.parse(v)
    except Exception:
        return [None], []
    todo, depth_of = [(root, 0)], 0

    def kind(d):
        s_ = d.get("S")
        return "/" + s_ if isinstance(s_, pdfstreams.Name) else None
    while todo:
        node, depth_of = todo.pop()
        if len(kinds) + len(refs) > MAX_ACTION_CHAIN or depth_of > 64:
            kinds.append(_CHAIN_LIMIT)
            break
        if isinstance(node, pdfstreams.Ref):
            n = int(node)
            if not follow_refs:
                refs.append(n)
                continue
            if n in seen:
                continue
            seen.add(n)
            if not (0 < n < doc.xref_length()):
                kinds.append(None)
                continue
            try:
                node = pdfstreams.parse(doc.xref_object(n, compressed=True) or "")
            except Exception:
                kinds.append(None)
                continue
        if isinstance(node, dict):
            kinds.append(kind(node))
            nxt = node.get("Next")
            if nxt is not None:
                todo.append((nxt, depth_of + 1))
        elif isinstance(node, list):
            if len(node) > MAX_ACTION_CHAIN:                   # ab 2.1.2: riesige /Next-Arrays sofort als Grenze
                kinds.append(_CHAIN_LIMIT)
                break
            for item in reversed(node):
                todo.append((item, depth_of + 1))
        else:
            kinds.append(None)
    return kinds, refs


def _is_action(doc, x):
    """Ab 2.1.2: Ist Objekt x eine Aktion (hat /S oder /Type /Action)? Nur dann ist ein /Next-Eintrag eine
    Aktionskette. Lesezeichen (Outline-Einträge) verweisen mit /Next auf das NÄCHSTE LESEZEICHEN – 2.1.1 wertete
    das als Aktionskette und meldete jede PDF mit mindestens zwei Lesezeichen als «nicht vollständig überprüft»."""
    return doc.xref_get_key(x, "S")[0] not in ("null", "") or doc.xref_get_key(x, "Type")[1] == "/Action"


def _action_type(doc, x):
    """Aktionsart von Objekt x («/JavaScript» …), auch wenn /S ein Verweis auf ein Namensobjekt ist (ab 2.1.2);
    None, wenn keine Art lesbar ist."""
    t, v = doc.xref_get_key(x, "S")
    if t == "name":
        return v
    if t == "xref":
        try:
            n = int(v.split()[0])
            if 0 < n < doc.xref_length():
                obj = (doc.xref_object(n, compressed=True) or "").strip()
                if obj.startswith("/") and " " not in obj:
                    return obj
        except (ValueError, IndexError, RuntimeError):
            return None
    return None


MEDIA_ANNOT_SUBTYPES = ("/RichMedia", "/3D", "/Screen", "/Movie", "/Sound")     # Anmerkungen, die Medien/3D abspielen


def active_content(doc, max_objects=None):
    """
    Findet aktive Inhalte (nur lesen, nichts wird ausgeführt). Rückgabe {Bezeichnung: Anzahl}.
    Der PDF Editor führt keine dieser Aktionen aus und öffnet keine Links/Anhänge.
    """
    found = {}

    def add(k, n=1):
        found[k] = found.get(k, 0) + n
    n = doc.xref_length()
    if max_objects is not None and n > max_objects:
        n = max_objects
        add(UNKNOWN_ACTION)                   # ab 2.1.2: abgeschnittene Prüfung = nicht vollständig überprüft
    action_refs = set()                       # Aktionen als eigene Objekte (über /A, /OpenAction, /AA, /Next)

    def classify(t2, v2):
        if t2 == "name" and v2 in RISKY_ACTIONS:
            add(RISKY_ACTIONS[v2])
        elif not (t2 == "name" and v2 in BENIGN_ACTIONS):
            add(UNKNOWN_ACTION)

    def inline(x, key):
        """Aktion(en) direkt im Objekt bewerten – ab 2.1.1 die ganze eingebettete Kette (/Next als Wörterbuch oder
        Array, verschachtelt); verwiesene Aktions-Objekte werden gemerkt und später bewertet (dort zählt ihr
        eigenes /S, ihre /Next-Kette prüft die Schleife über alle Objekte)."""
        t1, _v1 = doc.xref_get_key(x, key)
        if t1 in ("null", ""):
            return
        if t1 not in ("dict", "array", "xref"):
            add(UNKNOWN_ACTION)                                # ab 2.1.2: z. B. /A (Text) – nicht auswertbar
            return
        if key == "OpenAction" and t1 == "array":
            return                                             # Sprungziel
        kinds, refs = _action_chain(doc, x, key, follow_refs=False)
        for k in kinds:
            if k is _CHAIN_LIMIT or k is None:
                add(UNKNOWN_ACTION)
            else:
                classify("name", k)
        action_refs.update(refs)
    for x in range(1, n):
        try:
            v = _action_type(doc, x)
            if v in RISKY_ACTIONS:
                add(RISKY_ACTIONS[v])
            for key in AUTO_KEYS:
                if doc.xref_get_key(x, key)[0] not in ("null", ""):
                    add("Automatische Aktion (/%s)" % key)
            action = _is_action(doc, x)
            for key in ACTION_KEYS:
                if key != "Next" or action:                    # /Next eines Lesezeichens ist keine Aktion
                    inline(x, key)
            if doc.xref_get_key(x, "AA")[0] == "dict":
                for trig in AA_TRIGGERS:
                    inline(x, "AA/" + trig)
            st = doc.xref_get_key(x, "Subtype")[1]
            if st in MEDIA_ANNOT_SUBTYPES:
                add("Multimedia/3D-Inhalt")
            if st == "/FileAttachment":
                add("Dateianhang (Anmerkung)")
        except Exception as ex:
            if not _is_freed_object(ex):                      # gelöschtes Objekt zählt nicht; sonst nicht prüfbar
                add("Unlesbares Objekt")
    for r in sorted(action_refs):               # Aktionsart der verwiesenen Aktions-Objekte (riskante Arten sind
        try:                                    # oben schon über ihr eigenes /S gezählt)
            if 0 < r < doc.xref_length():
                v2 = _action_type(doc, r)
                if not (v2 in BENIGN_ACTIONS or v2 in RISKY_ACTIONS):
                    add(UNKNOWN_ACTION)
            else:
                add(UNKNOWN_ACTION)
        except Exception as ex:
            if not _is_freed_object(ex):                      # gelöschtes Objekt zählt nicht; sonst nicht prüfbar
                add("Unlesbares Objekt")
    try:
        cat = doc.pdf_catalog()
        if doc.xref_get_key(cat, "Names/JavaScript")[0] != "null":
            add("Dokument-JavaScript")
        if doc.xref_get_key(cat, "AcroForm/XFA")[0] not in ("null", ""):
            add(XFA_FORM)
        if doc.embfile_count():
            add("Eingebettete Datei", doc.embfile_count())
    except Exception:
        add("Unlesbares Objekt")
    return found


def _remove_media_annotations(doc):
    """Multimedia-/3D-Anmerkungen (RichMedia, 3D, Screen, Movie, Sound) ganz entfernen: aus der Anmerkungsliste der
    Seite und danach (auch unverknüpfte Reste) als Objekt leeren. Ab 2.1.2 – vorher blieben sie stehen und die
    Restprüfung meldete trotzdem Erfolg. Fehler brechen ab (SecurityError)."""
    removed = 0
    media = set()
    for x in range(1, doc.xref_length()):
        try:
            if doc.xref_get_key(x, "Subtype")[1] in MEDIA_ANNOT_SUBTYPES and not doc.xref_is_stream(x):
                media.add(x)
        except Exception as ex:
            if _is_freed_object(ex):
                continue
            raise SecurityError("Multimedia-Anmerkungen konnten nicht geprüft werden (Objekt %d: %s)."
                                % (x, type(ex).__name__))
    if not media:
        return 0
    try:
        for page in doc:
            for ax, _t, _i in page.annot_xrefs():
                if ax in media:
                    page.delete_annot(page.load_annot(ax))
                    removed += 1
        for x in sorted(media):
            if doc.xref_get_key(x, "Subtype")[1] in MEDIA_ANNOT_SUBTYPES:
                doc.update_object(x, "<< >>")         # nicht verknüpfte Reste (sonst bleibt der Untertyp stehen)
                removed += 1
    except SecurityError:
        raise
    except Exception as ex:
        raise SecurityError("Multimedia-Anmerkungen konnten nicht entfernt werden (%s)." % type(ex).__name__)
    return removed


def _open_action_is_destination(doc, x):
    """/OpenAction als Array ist nur dann ein harmloses Sprungziel, wenn es auf eine SEITE zeigt (oder mit einer
    Seitenzahl beginnt). Ein Array, das auf ein anderes Objekt (z. B. eine Aktion) verweist, ist keins – ab 2.1.2
    wird es entfernt (vorher blieb «/OpenAction [5 0 R]» mit einer Programmstart-Aktion stehen)."""
    t, v = doc.xref_get_key(x, "OpenAction")
    if t != "array":
        return True                                   # Wörterbuch/Verweis: bewertet chain_ok
    m = re.match(r"\[\s*(\d+) 0 R", v or "")
    if m:
        return doc.xref_get_key(int(m.group(1)), "Type")[1] == "/Page"
    return bool(re.match(r"\[\s*\d+\b", v or ""))


def remove_active_content(doc, keep_uri=True):
    """
    Entfernt automatische Aktionen (/OpenAction ausser einfachem Sprung, alle /AA-Auslöser,
    Aktionsketten) und riskante Aktionen (JavaScript, Programmstart, Übermittlung, Import, Sprünge in
    andere Dateien). Webadressen-Links bleiben mit keep_uri=True erhalten (der PDF Editor öffnet sie nie).
    Rückgabe: Anzahl entfernter Einträge. Fehler werden gemeldet (SecurityError), nicht verschluckt.
    """
    risky = set(RISKY_ACTIONS) - ({"/URI"} if keep_uri else set())
    removed = 0

    allowed_a = BENIGN_ACTIONS | ({"/URI"} if keep_uri else set())

    def chain_ok(x, key, allowed):
        """ab 2.1.1: die GANZE Kette (eingebettet, /Next als Wörterbuch/Array/Verweis) muss erlaubt sein"""
        kinds, _refs = _action_chain(doc, x, key)
        return all(k in allowed for k in kinds)
    for x in range(1, doc.xref_length()):
        try:
            # riskante Aktions-Objekte selbst unschädlich machen (auch wenn sie noch irgendwo verknüpft sind)
            v = _action_type(doc, x)                          # ab 2.1.2: auch /S als Verweis
            if v in risky and not doc.xref_is_stream(x):
                doc.update_object(x, "<< >>")
                removed += 1
                continue
            if doc.xref_get_key(x, "AA")[0] != "null":
                doc.xref_set_key(x, "AA", "null")
                removed += 1
            if doc.xref_get_key(x, "OpenAction")[0] != "null" and (
                    not chain_ok(x, "OpenAction", {"/GoTo"}) or not _open_action_is_destination(doc, x)):
                doc.xref_set_key(x, "OpenAction", "null")
                removed += 1
            # ab 2.0.2: jede NICHT als harmlos bekannte Aktionsart (auch unbekannte) wird entfernt –
            # ab 2.1.1 über die ganze Kette (vorher blieb «/A << /S /GoTo /Next << /S /JavaScript >> >>» erhalten)
            if doc.xref_get_key(x, "A")[0] != "null" and not chain_ok(x, "A", allowed_a - risky):
                doc.xref_set_key(x, "A", "null")
                removed += 1
            if _is_action(doc, x) and doc.xref_get_key(x, "Next")[0] != "null":
                doc.xref_set_key(x, "Next", "null")           # Aktionsketten (nicht /Next von Lesezeichen)
                removed += 1
        except Exception as ex:
            if _is_freed_object(ex):
                continue                                      # gelöschtes Objekt: nicht mehr Teil des Dokuments
            raise SecurityError("Aktive Inhalte konnten nicht vollständig entfernt werden (Objekt %d: %s)."
                                % (x, type(ex).__name__))
    removed += _remove_media_annotations(doc)
    cat = doc.pdf_catalog()
    if doc.xref_get_key(cat, "Names/JavaScript")[0] != "null":
        doc.xref_set_key(cat, "Names/JavaScript", "null")
        removed += 1
    if doc.xref_get_key(cat, "AcroForm/XFA")[0] not in ("null", ""):     # ab 2.0.2: XFA (Skripte) entfernen;
        doc.xref_set_key(cat, "AcroForm/XFA", "null")                    # die AcroForm-Felder bleiben
        removed += 1
    drop_null_keys(doc)
    return removed


# nur ganze Zeilen «  /Schlüssel null» (so gibt PyMuPDF Wörterbücher aus) – Arrays wie [/XYZ null null 0] bleiben
_NULL_KEY = re.compile(r"^[ \t]*/[A-Za-z][A-Za-z0-9]*[ \t]+null[ \t]*\r?\n", re.M)


def drop_null_keys(doc):
    """Schlüssel mit Wert null ganz aus den Objekten entfernen (null = «nicht vorhanden», aber so bleibt
    auch der Name nicht in der Datei stehen). Leere Anhang-Verzeichnisse werden ebenfalls entfernt."""
    for x in range(1, doc.xref_length()):
        try:
            src = doc.xref_object(x, compressed=False)
        except Exception:
            continue
        if not src or "null" not in src or not src.lstrip().startswith("<<"):
            continue
        new = _NULL_KEY.sub("", src)
        if new != src:
            stream_len = None
            if doc.xref_is_stream(x):
                # ab 2.2.0 (Datenverlust-Korrektur): update_object() verwirft bei einem Objekt MIT Datenstrom, das aus der
                # Datei geladen wurde (so ist jedes Objekt nach dem Zwischenspeichern der Bearbeitung), den Datenstrom
                # (MuPDF 1.28.7) – eingefügte Bilder (Formular-Objekt mit «/PDFEditorBox null») verschwanden. Erst
                # einen Schlüssel setzen: das legt einen eigenen Eintrag an, der den Datenstrom behält.
                stream_len = len(doc.xref_stream_raw(x))
                doc.xref_set_key(x, _NULL_KEY.search(src).group(0).split()[0].lstrip("/"), "null")
            doc.update_object(x, new)
            if stream_len is not None and (not doc.xref_is_stream(x) or len(doc.xref_stream_raw(x)) != stream_len):
                raise SecurityError("Bereinigung nicht vollständig möglich (Objekt %d: Datenstrom ginge verloren)." % x)
    cat = doc.pdf_catalog()
    if doc.embfile_count() == 0 and doc.xref_get_key(cat, "Names/EmbeddedFiles")[0] != "null":
        doc.xref_set_key(cat, "Names/EmbeddedFiles", "null")
        if doc.xref_get_key(cat, "PageMode")[1] == "/UseAttachments":
            doc.xref_set_key(cat, "PageMode", "/UseNone")
        src = doc.xref_object(cat, compressed=False)
        doc.update_object(cat, _NULL_KEY.sub("", src))


SANITIZE_DEFAULTS = dict(metadata=True, javascript=True, embedded=True, thumbnails=True,
                         links=False, hidden_text=False)
# ab 2.1.2 zusätzlich: «Unlesbares Objekt» (nicht prüfbar = nicht bestätigt) und die übrigen Aktionsarten, die
# remove_active_content entfernt (Medienwiedergabe, Ton, Film, RichMedia) – blieb davon etwas übrig, meldete die
# Bereinigung bisher trotzdem Erfolg.
_ACTIVE_LEFT = ("JavaScript", "Automatische", "Programmstart", "Übermittlung", "Import", "andere Datei",
                "eingebettete Datei", "Unbekannte Aktion", "XFA", "Unlesbares Objekt", "Medienwiedergabe", "Ton",
                "Film", "RichMedia", "Multimedia")      # ab 2.1.2: auch Multimedia-/3D-Anmerkungen


def _is_freed_object(ex):
    """Fehler eines GELÖSCHTEN (freien) Objekteintrags – entsteht nach dem Entfernen von Objekten in dieser Sitzung
    (z. B. «Alle Treffer schwärzen»). Ein gelöschtes Objekt gehört nicht mehr zum Dokument; jeder andere Fehler
    bleibt ein Fehler."""
    return "cannot find object in xref" in str(ex)


def _scrub_objects(doc, javascript, xml_metadata):
    """
    Objekt-Durchlauf von PyMuPDFs scrub() (JavaScript-Aktionsobjekte leeren, XMP-Objekte und /Metadata-Verweise
    entfernen), aber ohne dessen Abbruch bei GELÖSCHTEN (freien) Objekten. Nur der Fehler «cannot find object in
    xref» eines gelöschten Eintrags wird übersprungen; jeder andere Fehler und ein leeres Objekt brechen ab
    (SecurityError) – es gibt keine stille Teil-Bereinigung.
    """
    if not (javascript or xml_metadata):
        return
    for x in range(1, doc.xref_length()):
        try:
            obj = doc.xref_object(x, compressed=False)
        except Exception as ex:
            if _is_freed_object(ex):
                continue
            raise SecurityError("Bereinigung nicht vollständig möglich (Objekt %d: %s)." % (x, type(ex).__name__))
        if not obj:
            raise SecurityError("Bereinigung nicht vollständig möglich (Objekt %d ist leer)." % x)
        if javascript and doc.xref_get_key(x, "S")[1] == "/JavaScript":
            doc.update_object(x, "<</S/JavaScript/JS()>>")
            continue
        if not xml_metadata:
            continue
        if doc.xref_get_key(x, "Type")[1] == "/Metadata":
            doc.update_object(x, "<<>>")
            doc.update_stream(x, b"deleted", new=True)
            continue
        if doc.xref_get_key(x, "Metadata")[0] != "null":
            doc.xref_set_key(x, "Metadata", "null")


def sanitize(doc, options=None):
    """
    Versteckte Informationen entfernen (empfohlen nach dem Schwärzen und vor der Weitergabe).
    options (bool): metadata (Eigenschaften+XMP), javascript (JavaScript + automatische/riskante Aktionen),
    embedded (eingebettete Dateien + Dateianhänge), thumbnails (Vorschaubilder), links (alle Links),
    hidden_text (unsichtbarer Text, z. B. Texterkennungs-Schicht).
    Rückgabe: Bericht {"entfernt": [...], "rest": [...]}. «rest» = konnte NICHT bestätigt werden.
    """
    o = dict(SANITIZE_DEFAULTS, **(options or {}))
    n_emb = doc.embfile_count()
    n_att = sum(1 for p in doc for _ in p.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT]))
    # Schwärzungs-Markierungen werden hier NIE angewendet (das geschieht nur nach ausdrücklicher Bestätigung)
    marks = {p.number: suspend_marks(p) for p in doc}
    try:
        # ab 2.1.2: javascript/xml_metadata erledigt _scrub_objects (PyMuPDFs scrub bricht bei gelöschten Objekten
        # ab – z. B. nach «Alle Treffer schwärzen» – mit «bad xref»/«cannot find object»)
        doc.scrub(attached_files=o["embedded"], clean_pages=False, embedded_files=o["embedded"],
                  hidden_text=o["hidden_text"], javascript=False, metadata=o["metadata"],
                  redactions=False, redact_images=0, remove_links=o["links"], reset_fields=False,
                  reset_responses=False, thumbnails=o["thumbnails"], xml_metadata=False)
        if o["metadata"]:
            doc.del_xml_metadata()
        _scrub_objects(doc, o["javascript"], o["metadata"])
        if o["embedded"]:               # Dateianhang-Anmerkungen ganz entfernen (nicht nur leeren)
            for p in doc:
                for a in list(p.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT])):
                    p.delete_annot(a)
            # ab 2.0.1: auch Anhänge ausserhalb des Verzeichnisses (z. B. zugeordnete Dateien /AF)
            for it in _attachment_streams(doc)[0]:
                remove_attachment(doc, ["stream", it["xref"]])
    finally:
        for pno, rects in marks.items():
            restore_marks(doc[pno], rects)
    removed_actions = remove_active_content(doc, keep_uri=not o["links"]) if o["javascript"] else 0
    drop_null_keys(doc)
    report = {"entfernt": [], "rest": []}
    if o["metadata"]:
        report["entfernt"].append("Dokumenteigenschaften und XMP-Metadaten")
        meta_left = [k for k, v in (doc.metadata or {}).items()
                     if v and k not in ("format", "encryption")]
        if meta_left or (doc.get_xml_metadata() or "").strip():
            report["rest"].append("Metadaten (%s)" % ", ".join(meta_left or ["XMP"]))
    if o["javascript"]:
        report["entfernt"].append("JavaScript und automatische/riskante Aktionen (%d Einträge)" % removed_actions)
        left = {k: v for k, v in active_content(doc).items()
                if any(w in k for w in _ACTIVE_LEFT) and not (o["embedded"] is False and "eingebettete" in k)}
        if not o["embedded"]:
            left = {k: v for k, v in left.items() if "eingebettete" not in k}
        if left:
            report["rest"].append("Aktive Inhalte: " + ", ".join("%s (%d)" % kv for kv in left.items()))
    if o["embedded"]:
        report["entfernt"].append("%d eingebettete Datei(en), %d Dateianhang/-anhänge" % (n_emb, n_att))
        if remaining_attachments(doc):
            report["rest"].append("Eingebettete Dateien/Anhänge")
    if o["thumbnails"]:
        report["entfernt"].append("Vorschaubilder")
        if thumbnails_left(doc):
            report["rest"].append("Vorschaubilder")
    if o["links"]:
        report["entfernt"].append("Links")
        if any(True for p in doc for _ in p.get_links()):
            report["rest"].append("Links")
    if o["hidden_text"]:
        report["entfernt"].append("unsichtbarer Text")
        n = invisible_text_spans(doc)
        if n:
            report["rest"].append("unsichtbarer Text (%s)" % (n if isinstance(n, int) else "nicht prüfbar"))
    return report


def remaining_attachments(doc):
    """Anzahl Anhänge mit Inhalt (alle Fundorte). Fehler zählen als «vorhanden» (nicht bestätigt)."""
    try:
        n = doc.embfile_count() + sum(1 for p in doc for _ in p.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT]))
        return n + sum(1 for it in _attachment_streams(doc)[0] if doc.xref_stream_raw(it["xref"]))
    except Exception:
        return 1


def thumbnails_left(doc):
    try:
        return sum(1 for p in doc if doc.xref_get_key(p.xref, "Thumb")[0] != "null")
    except Exception:
        return 1


def invisible_text_spans(doc):
    """Anzahl Textstellen mit unsichtbarem Darstellungsmodus (z. B. Texterkennungs-Schicht). «?» = nicht prüfbar."""
    n = 0
    try:
        for p in doc:
            n += sum(1 for sp in p.get_texttrace() if sp.get("type") == 3)
    except Exception:
        return "?"
    return n


def verify_clean(doc, expect):
    """Endprüfung einer gespeicherten, BEREINIGTEN Datei (frischer Dienst): was laut Bereinigung entfernt sein
    sollte, darf nicht mehr vorhanden sein. expect: Optionen der Bereinigung. Rückgabe Liste offener Punkte."""
    left = []
    if expect.get("javascript"):
        act = {k: v for k, v in active_content(doc).items() if any(w in k for w in _ACTIVE_LEFT)}
        act = {k: v for k, v in act.items() if expect.get("embedded") or "eingebettete" not in k}
        if act:
            left.append("Aktive Inhalte: " + ", ".join("%s (%d)" % kv for kv in sorted(act.items())))
    if expect.get("embedded") and remaining_attachments(doc):
        left.append("Eingebettete Dateien/Anhänge")
    if expect.get("thumbnails") and thumbnails_left(doc):
        left.append("Vorschaubilder")
    if expect.get("links") and any(True for p in doc for _ in p.get_links()):
        left.append("Links")
    if expect.get("metadata"):
        meta_left = [k for k, v in (doc.metadata or {}).items() if v and k not in ("format", "encryption")]
        if meta_left or (doc.get_xml_metadata() or "").strip():
            left.append("Metadaten (%s)" % ", ".join(meta_left or ["XMP"]))
    if expect.get("hidden_text"):
        n = invisible_text_spans(doc)
        if n:
            left.append("unsichtbarer Text (%s)" % n)
    return left

# ---- Anhänge durchsuchen (ab 2.0.1: eigenes, begrenztes Entpacken aus den Rohdaten; Dienst in der Sandbox) ----
from limits import (MAX_ATTACHMENT_SEARCH, MAX_ATTACHMENT_TOTAL, MAX_ATTACHMENT_TEXT, MAX_ATTACHMENT_PDFS,
                    MAX_ATTACHMENT_DEPTH, MAX_ATTACHMENT_COUNT, MAX_ZIP_ENTRIES)
_TEXTLIKE_ZIP = (".xml", ".rels", ".txt", ".csv", ".htm", ".html", ".json")
_EF_IN_OBJ = re.compile(r"/EF\s*<<")
_MAX_NAMETREE_DEPTH = 32


def _pdf_texts(sub):
    """Alle durchsuchbaren Texte eines (eingebetteten) PDFs: Seiten, Metadaten, XMP, Kommentare,
    Formularwerte, Links, Lesezeichen, Alternativtexte."""
    parts = []
    for p in sub:
        parts.append(p.get_text())
        for a in p.annots():
            info = a.info or {}
            parts += [info.get(k) or "" for k in ("content", "title", "subject")]
        for w in p.widgets():
            if isinstance(w.field_value, str):
                parts.append(w.field_value)
        for lnk in p.get_links():
            parts.append(_link_text(lnk))
        parts += [t for _x, t in alt_texts_in_page(sub, p)]
    parts += [v for v in (sub.metadata or {}).values() if isinstance(v, str)]
    parts.append(sub.get_xml_metadata() or "")
    parts += [e[1] for e in sub.get_toc(simple=True)]
    return "\n".join(parts)


def _ef_streams(doc, spec, seen):
    """Datenstrom-Objekte aus dem /EF-Eintrag einer Dateispezifikation (alle Varianten: F, UF, DOS, Mac, Unix)."""
    out = []
    spec = pdfstreams.parse(doc.xref_object(int(spec), compressed=True)) if isinstance(spec, pdfstreams.Ref) else spec
    if not isinstance(spec, dict):
        return out, None, False
    name = spec.get("UF") or spec.get("F")
    name = pdfstreams.text_string(name) if isinstance(name, bytes) else None
    ef = spec.get("EF")
    if isinstance(ef, pdfstreams.Ref):
        ef = pdfstreams.parse(doc.xref_object(int(ef), compressed=True))
    for v in (ef.values() if isinstance(ef, dict) else ()):
        if isinstance(v, pdfstreams.Ref) and int(v) not in seen and 0 < int(v) < doc.xref_length() \
                and doc.xref_is_stream(int(v)):
            seen.add(int(v))
            out.append(int(v))
    return out, name, "RF" in spec


def _attachment_streams(doc):
    """
    ALLE Anhang-Datenströme eines Dokuments – ohne sie zu entpacken:
      1. Namensbaum /EmbeddedFiles (jede Variante im /EF-Eintrag, nicht nur die von der Engine gezeigte),
      2. Dateianhang-Anmerkungen,
      3. jede weitere Dateispezifikation mit /EF (z. B. zugeordnete Dateien /AF, Aktionen) und jeder Datenstrom
         mit /Type /EmbeddedFile, der sonst nirgends auftaucht.
    Rückgabe [{"xref", "label", "id"}] und eine Liste nicht auswertbarer Stellen (für «nicht geprüft»).
    """
    items, problems, seen = [], [], set()

    def add(xrefs, label, ident):
        for x in xrefs:
            items.append({"xref": x, "label": label, "id": ident})
        if len(items) > MAX_ATTACHMENT_COUNT:
            raise SecurityError("Die PDF enthält zu viele Anhänge (über %d)." % MAX_ATTACHMENT_COUNT)

    # 1. Namensbaum
    try:
        t, val = doc.xref_get_key(doc.pdf_catalog(), "Names/EmbeddedFiles")
        root = pdfstreams.parse(val) if t not in ("null", "") else None
        if isinstance(root, pdfstreams.Ref):
            root = pdfstreams.parse(doc.xref_object(int(root), compressed=True))
        stack, visited = [(root, 0)] if root is not None else [], set()
        while stack:
            node, depth = stack.pop()
            if isinstance(node, pdfstreams.Ref):
                if int(node) in visited:
                    continue
                visited.add(int(node))
                node = pdfstreams.parse(doc.xref_object(int(node), compressed=True))
            if not isinstance(node, dict) or depth > _MAX_NAMETREE_DEPTH:
                problems.append("Verzeichnis der eingebetteten Dateien (fehlerhaft oder zu tief verschachtelt)")
                continue
            names = node.get("Names")
            if isinstance(names, list):
                for k in range(0, len(names) - 1, 2):
                    key = names[k]
                    key = pdfstreams.text_string(key) if isinstance(key, bytes) else "?"
                    xs, fname, rf = _ef_streams(doc, names[k + 1], seen)
                    add(xs, "Eingebettete Datei «%s»" % (fname or key), ["emb", key])
                    if rf:
                        problems.append("Eingebettete Datei «%s» (verknüpfte Dateien /RF – nicht durchsucht)" % key)
            kids = node.get("Kids")
            for kid in (kids if isinstance(kids, list) else ()):
                stack.append((kid, depth + 1))
    except SecurityError:
        raise
    except Exception as ex:
        problems.append("Verzeichnis der eingebetteten Dateien (%s)" % type(ex).__name__)
    # 2. Dateianhang-Anmerkungen
    for page in doc:
        for a in page.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT]):
            try:
                t, val = doc.xref_get_key(a.xref, "FS")
                spec = pdfstreams.parse(val) if t not in ("null", "") else None
                xs, fname, rf = _ef_streams(doc, spec, seen)
            except Exception as ex:
                problems.append("Dateianhang auf Seite %d (%s)" % (page.number + 1, type(ex).__name__))
                continue
            label = "Dateianhang «%s» (Seite %d)" % (fname or "Anhang", page.number + 1)
            add(xs, label, ["annot", page.number, a.xref])
            if rf:
                problems.append("%s (verknüpfte Dateien /RF – nicht durchsucht)" % label)
    # 3. alle übrigen Dateispezifikationen und /EmbeddedFile-Datenströme
    for x in range(1, doc.xref_length()):
        try:
            obj = doc.xref_object(x, compressed=True) or ""
        except Exception as ex:                 # ab 2.1.2: gemeldet statt übergangen (könnte ein Anhang sein)
            problems.append("Objekt %d nicht lesbar (%s) – nicht auf Anhänge durchsucht" % (x, type(ex).__name__))
            continue
        if _EF_IN_OBJ.search(obj):
            try:
                node = pdfstreams.parse(obj)
                specs = [node] if isinstance(node, dict) and "EF" in node else \
                    [v for v in (node.values() if isinstance(node, dict) else ()) if isinstance(v, dict) and "EF" in v]
                for spec in specs:
                    xs, fname, _rf = _ef_streams(doc, spec, seen)
                    add(xs, "Eingebettete Datei «%s» (Objekt %d)" % (fname or "?", x), ["stream"])
            except SecurityError:
                raise
            except Exception as ex:
                problems.append("Dateispezifikation in Objekt %d (%s)" % (x, type(ex).__name__))
        if x not in seen and doc.xref_is_stream(x) and doc.xref_get_key(x, "Type")[1] == "/EmbeddedFile":
            seen.add(x)
            add([x], "Eingebettete Datei (Objekt %d)" % x, ["stream"])
    for it in items:
        if it["id"] == ["stream"]:
            it["id"] = ["stream", it["xref"]]
    return items, problems


def _attachment_text(data, label, unchecked, state, depth):
    """Text eines entpackten Anhangs (None = nicht durchsuchbar, Grund in unchecked)."""
    import io
    import zipfile
    if b"%PDF-" in data[:1024]:
        state["pdfs"] += 1
        if state["pdfs"] > MAX_ATTACHMENT_PDFS:
            unchecked.append("%s (zu viele eingebettete PDFs – nicht durchsucht)" % label)
            return None
        try:
            sub = fz.open(stream=data, filetype="pdf")
        except Exception:
            unchecked.append("%s (eingebettete PDF beschädigt – nicht durchsucht)" % label)
            return None
        try:
            disable_javascript(sub)
            if sub.needs_pass:
                unchecked.append("%s (eingebettete PDF passwortgeschützt – nicht durchsucht)" % label)
                return None
            check_limits(sub)                       # dieselben Grenzen wie für normale PDFs
            check_embedded(sub)
            text = _pdf_texts(sub)
            inner, inner_unc = _search_attachments(sub, state, depth + 1)
            unchecked += ["%s → %s" % (label, u) for u in inner_unc]
            text += "\n" + "\n".join(it["text"] for it in inner)
            return text
        finally:
            sub.close()
    if data[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            unchecked.append("%s (zu viele Einträge – nicht durchsucht)" % label)
            return None
        parts, used, skipped = [], 0, 0
        for zi in infos:
            if not zi.filename.lower().endswith(_TEXTLIKE_ZIP):
                skipped += 1
                continue
            with z.open(zi) as fh:                  # tatsächlich entpackte Menge begrenzen
                chunk = fh.read(MAX_ATTACHMENT_SEARCH - used + 1)
            used += len(chunk)
            if used > MAX_ATTACHMENT_SEARCH:
                raise pdfstreams.LimitExceeded("ZIP-Inhalt entpackt grösser als %s" % fmt_mb(MAX_ATTACHMENT_SEARCH))
            parts.append(chunk.decode("utf-8", "ignore"))
        if not parts:
            unchecked.append("%s (Format nicht durchsuchbar)" % label)
            return None
        if skipped:
            unchecked.append("%s (%d Einträge in nicht durchsuchbarem Format)" % (label, skipped))
        return re.sub(r"<[^>]{0,2000}>", "", "\n".join(parts))
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "ignore")
    if b"\x00" not in data[:4096]:
        return data.decode("utf-8", "ignore") + "\n" + data.decode("latin-1", "ignore")
    unchecked.append("%s (Binärformat, Inhalt nicht durchsuchbar – beim Bereinigen entfernen)" % label)
    return None


def _search_attachments(doc, state, depth=0):
    """Anhänge eines Dokuments begrenzt entpacken und als Text liefern (rekursiv für eingebettete PDFs)."""
    out, unchecked = [], []
    items, problems = _attachment_streams(doc)
    unchecked += problems
    if items and depth > MAX_ATTACHMENT_DEPTH:
        unchecked.append("Anhänge in eingebetteten PDFs ab Tiefe %d (%d Anhang/Anhänge – nicht durchsucht)"
                         % (MAX_ATTACHMENT_DEPTH + 1, len(items)))
        return out, unchecked
    for it in items:
        label, x = it["label"], it["xref"]
        state["count"] += 1
        if state["count"] > MAX_ATTACHMENT_COUNT:
            unchecked.append("%s (zu viele Anhänge – nicht durchsucht)" % label)
            continue
        room = min(MAX_ATTACHMENT_SEARCH, MAX_ATTACHMENT_TOTAL - state["total"])
        if room <= 0:
            unchecked.append("%s (Gesamtgrenze %s für Anhänge erreicht – nicht durchsucht)"
                             % (label, fmt_mb(MAX_ATTACHMENT_TOTAL)))
            continue
        try:
            data, probs = pdfstreams.decode_xref(doc, x, room)
        except pdfstreams.LimitExceeded:
            unchecked.append("%s (entpackt grösser als %s – nicht durchsucht)" % (label, fmt_mb(room)))
            continue
        except pdfstreams.Unsupported as ex:
            unchecked.append("%s (Komprimierung nicht unterstützt: %s – nicht durchsucht)" % (label, ex))
            continue
        except MemoryError:
            unchecked.append("%s (Speichergrenze – nicht durchsucht)" % label)
            continue
        except Exception as ex:
            unchecked.append("%s (nicht lesbar: %s)" % (label, type(ex).__name__))
            continue
        state["total"] += len(data)
        if probs:
            unchecked.append("%s (%s – nur teilweise durchsucht)" % (label, "; ".join(probs[:3])))
        try:
            text = _attachment_text(data, label, unchecked, state, depth)
        except (SecurityError, pdfstreams.StreamError) as ex:
            unchecked.append("%s (%s – nicht durchsucht)" % (label, ex))
            continue
        except MemoryError:
            unchecked.append("%s (Speichergrenze – nicht durchsucht)" % label)
            continue
        except Exception as ex:
            unchecked.append("%s (nicht durchsuchbar: %s)" % (label, type(ex).__name__))
            continue
        finally:
            del data
        if text is None:
            continue
        if len(text) > MAX_ATTACHMENT_TEXT:
            text = text[:MAX_ATTACHMENT_TEXT]
            unchecked.append("%s (nur teilweise durchsucht – Textgrenze)" % label)
        out.append({"id": it["id"], "label": label, "text": text})
    return out, unchecked


def attachments_text(doc):
    """Inhalte aller Anhänge als Text. Rückgabe {"items": [...], "unchecked": [...]}."""
    state = {"total": 0, "pdfs": 0, "count": 0}
    items, unchecked = _search_attachments(doc, state, 0)
    return {"items": items, "unchecked": unchecked}


def has_attachments(doc):
    try:
        return bool(_attachment_streams(doc)[0]) or doc.embfile_count() > 0
    except Exception:
        return True


def attachment_texts(doc, unchecked):
    """Anhang-Inhalte als [(bezeichnung, text, id)] – entpackt und durchsucht im Dienst (Sandbox)."""
    try:
        if not has_attachments(doc):
            return []
        res = attachments_text(doc)
        items, unc = res["items"], res["unchecked"]
    except MemoryError:
        unchecked.append("Inhalt der Anhänge (zu gross – Speichergrenze)")
        return []
    except Exception as ex:
        unchecked.append("Inhalt der Anhänge (Prüfung nicht möglich: %s)" % type(ex).__name__)
        return []
    unchecked.extend(unc)
    return [(it["label"], it["text"], it["id"]) for it in items]


def remove_attachment(doc, ident):
    """Anhang anhand seiner Kennung aus attachments_text entfernen (Begriffe entfernen / Bereinigen)."""
    if ident[0] == "emb":
        doc.embfile_del(ident[1])
    elif ident[0] == "annot":
        page = doc[ident[1]]
        a = next((x for x in page.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT]) if x.xref == ident[2]), None)
        if a is not None:
            page.delete_annot(a)
    elif ident[0] == "stream":
        doc.update_stream(int(ident[1]), b"")         # Inhalt leeren (Objekt kann mehrfach verwiesen sein)
        doc.xref_set_key(int(ident[1]), "Params", "null")



# --------------------------------------------------------------------------
# Öffnen und Prüfen fremder PDFs (im Dienst; ersetzt den Prüfprozess bis 1.9.4)
# --------------------------------------------------------------------------
def standard_limit_reasons(data_len, doc):
    """Überschreitet ein Dokument die STANDARDgrenzen (innerhalb der harten Höchstgrenzen)? Rückgabe Texte."""
    r = []
    if data_len > STD_FILE_BYTES:
        r.append("Dateigrösse %s (Standard bis %s)" % (fmt_mb(data_len), fmt_mb(STD_FILE_BYTES)))
    if doc.page_count > STD_PAGES:
        r.append("%d Seiten (Standard bis %d)" % (doc.page_count, STD_PAGES))
    if doc.xref_length() > STD_OBJECTS:
        r.append("%d PDF-Objekte (Standard bis %d)" % (doc.xref_length(), STD_OBJECTS))
    return r


def inspect_document(data, password=None, rewrite=True, extended=False):
    """
    Öffnet fremde PDF-Daten mit allen Prüfungen: Grenzen, JEDE Seite laden und verkleinert darstellen
    (verarbeitet alle Bilder, Schriften, Inhaltsströme), Text lesen, Anmerkungen/Formularfelder/Lesezeichen
    zählen, aktive Inhalte erkennen, dann neu schreiben (bereinigte Struktur) und die neu geschriebene Fassung
    öffnen. Rückgabe (doc|None, info). Ohne (richtiges) Passwort: (None, {"status": "password"}).
    """
    if not data or len(data) > MAX_FILE_BYTES:
        raise SecurityError("Die Datei ist leer oder zu gross (höchstens %s)." % fmt_mb(MAX_FILE_BYTES))
    if b"%PDF-" not in bytes(data[:1024]):
        raise SecurityError("Die Datei ist keine PDF (PDF-Kennung fehlt).")
    doc = open_pdf_bytes(data)
    info = {"status": "ok", "repaired": bool(getattr(doc, "is_repaired", False))}
    if doc.xref_length() > MAX_OBJECTS:
        raise SecurityError("Die PDF ist zu komplex (%d Objekte, erlaubt: %d)." % (doc.xref_length(), MAX_OBJECTS))
    if doc.needs_pass:
        if password is None or not doc.authenticate(password):
            doc.close()
            return None, {"status": "password"}
        dec = doc.tobytes(encryption=fz.PDF_ENCRYPT_NONE)
        doc.close()
        doc = open_pdf_bytes(dec)
        del dec
    check_limits(doc)                           # harte Höchstgrenzen – gelten immer
    if not extended:
        reasons = standard_limit_reasons(len(data), doc)
        if reasons:                             # erweiterte Grenzen nur nach ausdrücklicher Bestätigung
            doc.close()
            return None, {"status": "confirm", "reason": "; ".join(reasons)}
    info["embedded"] = check_embedded(doc)
    widgets = 0
    for i in range(doc.page_count):
        page = doc.load_page(i)
        ax = page.annot_xrefs()                 # Anzahl bereits in check_limits begrenzt
        if len(ax) > MAX_ANNOTS_PER_PAGE:
            raise SecurityError("Seite %d hat zu viele Anmerkungen." % (i + 1))
        if not any(a[1] == fz.PDF_ANNOT_WIDGET for a in ax):
            ax = None
        for w in (page.widgets() if ax else ()):
            widgets += 1
            if widgets > MAX_WIDGETS:
                raise SecurityError("Die PDF hat zu viele Formularfelder.")
            v = w.field_value
            if isinstance(v, str) and len(v) > MAX_FIELD_VALUE:
                raise SecurityError("Ein Formularfeld enthält einen zu langen Wert.")
        sc = safe_scale(page.rect, 1.0, max_pixels=PROBE_RENDER_PIXELS)
        if sc > 0:
            page.get_pixmap(matrix=fz.Matrix(sc, sc), alpha=False, annots=True)
        if i < PROBE_TEXT_PAGES:
            page.get_text("dict")
        else:
            page.get_text("text")
    toc = doc.get_toc(simple=True)
    if len(toc) > MAX_TOC:
        raise SecurityError("Die PDF hat zu viele Lesezeichen (%d)." % len(toc))
    info["active"] = active_content(doc)
    info["pages_checked"] = doc.page_count
    if not rewrite:
        return doc, info
    clean = doc.tobytes(garbage=1, deflate=True)
    n = doc.page_count
    doc.close()
    if len(clean) > 2 * MAX_FILE_BYTES:
        raise SecurityError("Die PDF wird beim Bereinigen zu gross.")
    out = open_pdf_bytes(clean)
    if out.page_count != n:
        raise SecurityError("Die PDF lässt sich nicht verlustfrei neu schreiben.")
    check_limits(out)
    return out, info


_OPT_IMAGE_KEYS = ("dpi_threshold", "dpi_target", "quality")


def optimize_document(doc, subset=True, images=None):
    """
    Schriften reduzieren (subset_fonts) und optional Bilder neu komprimieren (rewrite_images) – an einer Kopie.
    Verarbeitet eingebettete Schriften und Bilder auch aus fremden PDFs (u. a. MuPDFs CFF-Subsetter): darum nur
    im Dienst. Rückgabe (neues_dokument, notes). Fehler einzelner Schritte werden gemeldet, nicht verschluckt.
    """
    out = reopen(doc.tobytes())
    notes = []
    if isinstance(images, dict):
        kw = {k: int(images[k]) for k in _OPT_IMAGE_KEYS if isinstance(images.get(k), (int, float))}
        try:
            out.rewrite_images(**kw)
        except Exception as ex:
            notes.append("images:%s" % type(ex).__name__)
    if subset:
        try:
            out.subset_fonts()
        except Exception as ex:
            notes.append("fonts:%s" % type(ex).__name__)
    if out.page_count != doc.page_count:
        raise SecurityError("Seitenzahl stimmt nach dem Optimieren nicht.")
    return out, notes
