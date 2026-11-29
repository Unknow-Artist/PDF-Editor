# -*- coding: utf-8 -*-
"""
Sicherheit, Datenschutz und Stabilität des PDF Editors (zentral und testbar).

- Grenzen für Dateigrösse, Seitenzahl, Objekte, Bildgrössen und Render-Auflösung
- Sicheres Öffnen (Format-Prüfung, JavaScript aus, Reparatur-Hinweis)
- Atomares, geprüftes Speichern (Original bleibt bei Fehlern unverändert)
- Gründliches Schwärzen (inkl. Notizen, Formularfelder, Links, Metadaten)
- Netzwerksperre im Programm (Socket-Sperre + Audit-Hook; ersetzt KEINE Windows-Firewall)
- Verschlüsselte Ablage der Unterschrift (Windows DPAPI, nur für den eigenen Benutzer)
- Prüfprozess: jede fremde PDF wird zuerst in einem eigenen Prozess mit Zeit- und Speichergrenze
  geöffnet und geprüft (ab 1.8.0) – stürzt die PDF-Engine dort ab oder hängt sie, bleibt das
  Programm stabil und die Datei wird abgelehnt.
- Aktive Inhalte (JavaScript, automatische Aktionen, Programmstart, Anhänge) werden erkannt,
  nie ausgeführt und können entfernt werden (ab 1.8.0).
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time

import pymupdf as fz

# --------------------------------------------------------------------------
# Grenzen (bewusst grosszügig für normale Dokumente, schützen vor Missbrauch)
# --------------------------------------------------------------------------
MAX_FILE_BYTES = 512 * 1024 * 1024        # 512 MB pro PDF
MAX_PAGES = 10_000                        # Seiten pro Dokument
MAX_OBJECTS = 5_000_000                   # PDF-Objekte (xref-Einträge)
MAX_RENDER_PIXELS = 40_000_000            # max. Pixel pro gerenderter Seite (~ 6300 x 6300)
MAX_IMAGE_BYTES = 100 * 1024 * 1024       # Bilddatei zum Einfügen
MAX_IMAGE_PIXELS = 100_000_000            # Bildauflösung zum Einfügen (100 Megapixel)
UNDO_BUDGET_BYTES = 768 * 1024 * 1024     # Speicher für Rückgängig/Wiederholen zusammen
MAX_EMBEDDED_FILES = 1_000                # eingebettete Dateien / Anhänge pro PDF
MAX_EMBEDDED_BYTES = 512 * 1024 * 1024    # deren angegebene Gesamtgrösse
MAX_ANNOTS_PER_PAGE = 20_000              # Anmerkungen pro Seite
MAX_WIDGETS = 50_000                      # Formularfelder im Dokument
MAX_TOC = 100_000                         # Lesezeichen
MAX_FIELD_VALUE = 1_000_000               # Zeichen in einem Formularfeld-Wert
PROBE_TIMEOUT_S = 90                      # Prüfprozess: höchstens so lange (Sekunden)
PROBE_MEMORY_MB = 3072                    # Prüfprozess: höchstens so viel Arbeitsspeicher
PROBE_RENDER_PAGES = 20                   # Prüfprozess: so viele Seiten probehalber rendern
TEMP_PREFIX = ".~pdfeditor-"
STALE_TEMP_SECONDS = 15 * 60              # ältere eigene Zwischendateien gelten als Reste


class SecurityError(Exception):
    """Fehler mit verständlicher Meldung für den Benutzer."""


class RedactionError(SecurityError):
    """Die Schwärzung konnte nicht vollständig durchgeführt oder nicht bestätigt werden."""


def fmt_mb(n):
    return "%.0f MB" % (n / 1024 / 1024)


# --------------------------------------------------------------------------
# Öffnen
# --------------------------------------------------------------------------
def read_pdf_bytes(path, max_bytes=None):
    """Liest eine PDF mit Grössen- und Formatprüfung (ohne sie zu interpretieren)."""
    max_bytes = MAX_FILE_BYTES if max_bytes is None else max_bytes
    try:
        size = os.path.getsize(path)
    except OSError as ex:
        raise SecurityError("Die Datei ist nicht lesbar: %s" % ex.strerror)
    if size == 0:
        raise SecurityError("Die Datei ist leer.")
    if size > max_bytes:
        raise SecurityError("Die Datei ist zu gross (%s). Erlaubt sind höchstens %s."
                            % (fmt_mb(size), fmt_mb(max_bytes)))
    with open(path, "rb") as f:
        data = f.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise SecurityError("Die Datei ist zu gross.")
    if b"%PDF-" not in data[:1024]:
        raise SecurityError("Die Datei ist keine PDF (PDF-Kennung fehlt).")
    return data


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
    die gründliche Prüfung macht der Prüfprozess, siehe probe_pdf)."""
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
    for i in range(n):              # jede Seite muss sich laden lassen (manipulierte Seitenbäume)
        try:
            r = doc.load_page(i).rect
        except Exception:
            raise SecurityError("Seite %d ist beschädigt – die PDF kann nicht sicher angezeigt werden." % (i + 1))
        if not (math.isfinite(r.width) and math.isfinite(r.height)):
            raise SecurityError("Seite %d hat ungültige Abmessungen." % (i + 1))


def check_embedded(doc):
    """Grenzen für eingebettete Dateien (Anzahl und angegebene Gesamtgrösse)."""
    try:
        n = doc.embfile_count()
    except Exception:
        raise SecurityError("Die eingebetteten Dateien der PDF sind beschädigt.")
    if n > MAX_EMBEDDED_FILES:
        raise SecurityError("Die PDF enthält zu viele eingebettete Dateien (%d, erlaubt: %d)."
                            % (n, MAX_EMBEDDED_FILES))
    total = 0
    for i in range(n):
        try:
            total += max(0, int(doc.embfile_info(i).get("size") or 0))
        except Exception:
            raise SecurityError("Eine eingebettete Datei der PDF ist beschädigt.")
    if total > MAX_EMBEDDED_BYTES:
        raise SecurityError("Die eingebetteten Dateien der PDF sind zu gross (%s)." % fmt_mb(total))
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
# Bilder
# --------------------------------------------------------------------------
def check_image_file(path):
    """Prüft Grösse und Auflösung eines Bildes, bevor es gelesen wird. Gibt (w, h) zurück."""
    from PySide6.QtGui import QImageReader
    try:
        size = os.path.getsize(path)
    except OSError as ex:
        raise SecurityError("Das Bild ist nicht lesbar: %s" % ex.strerror)
    if size == 0 or size > MAX_IMAGE_BYTES:
        raise SecurityError("Das Bild ist leer oder zu gross (höchstens %s)." % fmt_mb(MAX_IMAGE_BYTES))
    r = QImageReader(path)
    s = r.size()
    if not s.isValid() or s.width() <= 0 or s.height() <= 0:
        raise SecurityError("Das Bild ist beschädigt oder hat ein nicht unterstütztes Format.")
    if s.width() * s.height() > MAX_IMAGE_PIXELS:
        raise SecurityError("Das Bild hat eine zu hohe Auflösung (%d × %d Pixel)." % (s.width(), s.height()))
    return s.width(), s.height()


# --------------------------------------------------------------------------
# Speichern
# --------------------------------------------------------------------------
def file_fingerprint(path):
    try:
        st = os.stat(path)
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def cleanup_stale_temp(folder, max_age=STALE_TEMP_SECONDS):
    """
    Entfernt eigene Zwischendateien (.~pdfeditor-*.tmp), die nach einem Absturz/Stromausfall im Ordner
    liegen geblieben sind. Nur Dateien mit genau diesem Muster und älter als max_age – nie andere Dateien.
    """
    n = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    now = time.time()
    for fn in names:
        if not (fn.startswith(TEMP_PREFIX) and fn.endswith(".tmp")):
            continue
        p = os.path.join(folder, fn)
        try:
            if os.path.isfile(p) and not os.path.islink(p) and now - os.path.getmtime(p) > max_age:
                os.remove(p)
                n += 1
        except OSError:
            pass
    return n


def atomic_save(doc, path, password=None, expected_pages=None, verify=None, **save_kwargs):
    """
    Speichert sicher:
    1. in eine temporäre Datei im Zielordner,
    2. auf die Festplatte geschrieben (fsync),
    3. neu geöffnet und geprüft (lesbar, Seitenzahl stimmt, optional verify(chk) – z. B. Schwärzungsprüfung),
    4. erst dann atomar über das Ziel ersetzt.
    Bei jedem Fehler bleibt die Originaldatei unverändert und die temporäre Datei wird gelöscht.
    """
    folder = os.path.dirname(os.path.abspath(path))
    expected = doc.page_count if expected_pages is None else expected_pages
    fd, tmp = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=".tmp", dir=folder)
    os.close(fd)
    try:
        save_kwargs.setdefault("incremental", False)
        doc.save(tmp, **save_kwargs)
        with open(tmp, "rb+") as f:
            os.fsync(f.fileno())
        chk = fz.open(tmp)
        try:
            if chk.needs_pass and not chk.authenticate(password or ""):
                raise SecurityError("Prüfung fehlgeschlagen: gespeicherte Datei lässt sich nicht entsperren.")
            if chk.page_count != expected:
                raise SecurityError("Prüfung fehlgeschlagen: Seitenzahl stimmt nicht (%d statt %d)."
                                    % (chk.page_count, expected))
            if verify is not None:
                verify(chk)          # wirft SecurityError -> Original bleibt unverändert
        finally:
            chk.close()
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


# --------------------------------------------------------------------------
# Schwärzen
# --------------------------------------------------------------------------
def redact_rects(page, rects, fill=(0, 0, 0)):
    """
    Entfernt alles Sichtbare und Versteckte in den Rechtecken dauerhaft:
    Text (auch in eingebetteten Objekten), Bildpixel, überdeckte Grafiken
    sowie Notizen, Kommentare, Formularfelder und Links, die den Bereich berühren.
    Gibt die Anzahl entfernter Anmerkungen/Felder/Links zurück.
    """
    rects = [fz.Rect(r) for r in rects if not fz.Rect(r).is_empty]
    if not rects:
        return 0

    def hits(r):
        r = fz.Rect(r)
        return any(not (r & x).is_empty for x in rects)

    removed = 0
    # Bearbeitungsdaten von Textfeldern im Bereich löschen (enthalten sonst den Originaltext).
    # Fehler hier brechen die ganze Schwärzung ab (keine stillen Reste).
    import boxes
    doc, pno = page.parent, page.number
    try:
        removed += boxes.strip_data(doc, pno, rects)
    except Exception as ex:
        raise RedactionError("Die gespeicherten Daten eines Textfelds im Bereich konnten nicht entfernt "
                             "werden (%s). Es wurde nichts geschwärzt." % type(ex).__name__)
    page = doc[pno]
    skip = (fz.PDF_ANNOT_REDACT, fz.PDF_ANNOT_POPUP)   # Popups werden mit ihrer Notiz entfernt
    for a in [a for a in page.annots() if a.type[0] not in skip and hits(a.rect)]:
        page.delete_annot(a)
        removed += 1
    for w in [w for w in page.widgets() if hits(w.rect)]:
        page.delete_widget(w)
        removed += 1
    for lnk in [l for l in page.get_links() if hits(l.get("from") or fz.Rect())]:
        page.delete_link(lnk)
        removed += 1
    for r in rects:
        page.add_redact_annot(r, fill=fill)
    page.apply_redactions(images=fz.PDF_REDACT_IMAGE_PIXELS,
                          graphics=fz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                          text=fz.PDF_REDACT_TEXT_REMOVE)
    problems = verify_redaction(page, rects)
    if problems:
        raise RedactionError("Die Schwärzung konnte nicht bestätigt werden: %s. Es wurde nichts geschwärzt."
                             % "; ".join(problems))
    return removed


def _words_inside(page, rect):
    """Wörter, deren Mittelpunkt in rect liegt."""
    rect = fz.Rect(rect)
    out = []
    for w in page.get_text("words", clip=rect):
        wr = fz.Rect(w[:4])
        if w[4].strip() and rect.contains(fz.Point((wr.x0 + wr.x1) / 2, (wr.y0 + wr.y1) / 2)):
            out.append(w[4])
    return out


def verify_redaction(page, rects):
    """
    Prüft eine Seite nach dem Schwärzen. Gibt eine Liste von Problemen zurück (leer = bestätigt):
    kein Text mehr in den Flächen, keine Anmerkungen/Formularfelder/Links und keine Textfeld-Daten,
    die sie berühren.
    """
    import boxes
    problems = []
    rects = [fz.Rect(r) for r in rects if not fz.Rect(r).is_empty]

    def hits(x):
        x = fz.Rect(x)
        return any(not (x & r).is_empty for r in rects)
    try:
        if any(_words_inside(page, r) for r in rects):
            problems.append("Text in der geschwärzten Fläche gefunden")
        if any(hits(a.rect) for a in page.annots() if a.type[0] != fz.PDF_ANNOT_POPUP):
            problems.append("Anmerkung im Bereich")
        if any(hits(w.rect) for w in page.widgets()):
            problems.append("Formularfeld im Bereich")
        if any(hits(lnk.get("from") or fz.Rect()) for lnk in page.get_links()):
            problems.append("Link im Bereich")
        if any(hits(b.rect) for b in boxes.list_boxes(page.parent, page.number) if b.data.get("kind") != "image"):
            problems.append("Textfeld-Daten im Bereich")
    except Exception as ex:
        problems.append("Prüfung nicht möglich (%s)" % type(ex).__name__)
    return sorted(set(problems))


def _link_text(lnk):
    return " ".join(str(lnk.get(k) or "") for k in ("uri", "file", "nameddest", "name"))


def hidden_occurrences(doc, term, unchecked=None):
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
    for label, fn in (("Dokumenteigenschaften", meta), ("XMP-Metadaten", xmp), ("Lesezeichen", toc),
                      ("Kommentare/Formularfelder/Links", pages), ("Textfeld-Daten", boxdata),
                      ("Eingebettete Dateien", embedded)):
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
                continue
            if _words_inside(doc[pno], r):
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
    for t in sorted(set(full_terms) | set(hidden_terms)):
        places = hidden_occurrences(doc, t, unchecked)
        if places:
            found.setdefault(t, {}).update(places)
    try:
        n_emb = doc.embfile_count()
        n_att = sum(1 for p in doc for a in p.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT]))
        if n_emb or n_att:
            unchecked.append("Inhalt von %d eingebetteten Datei(en)/Anhängen (wird nicht durchsucht – "
                             "beim Bereinigen entfernen)" % (n_emb + n_att))
    except Exception as ex:
        unchecked.append("Eingebettete Dateien (%s)" % type(ex).__name__)
    return found, sorted(set(unchecked))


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


def active_content(doc, max_objects=None):
    """
    Findet aktive Inhalte (nur lesen, nichts wird ausgeführt). Rückgabe {Bezeichnung: Anzahl}.
    Der PDF Editor führt keine dieser Aktionen aus und öffnet keine Links/Anhänge.
    """
    found = {}

    def add(k, n=1):
        found[k] = found.get(k, 0) + n
    n = doc.xref_length()
    if max_objects is not None:
        n = min(n, max_objects)
    def inline(x, key):
        """Aktion direkt im Objekt (nicht als eigenes Objekt) – sonst zählt sie über ihr eigenes /S."""
        if doc.xref_get_key(x, key)[0] == "dict":
            t2, v2 = doc.xref_get_key(x, key + "/S")
            if t2 == "name" and v2 in RISKY_ACTIONS:
                add(RISKY_ACTIONS[v2])
    for x in range(1, n):
        try:
            t, v = doc.xref_get_key(x, "S")
            if t == "name" and v in RISKY_ACTIONS:
                add(RISKY_ACTIONS[v])
            for key in AUTO_KEYS:
                if doc.xref_get_key(x, key)[0] not in ("null", ""):
                    add("Automatische Aktion (/%s)" % key)
            inline(x, "A")
            inline(x, "OpenAction")
            if doc.xref_get_key(x, "AA")[0] == "dict":
                for trig in AA_TRIGGERS:
                    inline(x, "AA/" + trig)
            st = doc.xref_get_key(x, "Subtype")[1]
            if st in ("/RichMedia", "/3D", "/Screen", "/Movie", "/Sound"):
                add("Multimedia/3D-Inhalt")
            if st == "/FileAttachment":
                add("Dateianhang (Anmerkung)")
        except Exception:
            add("Unlesbares Objekt")
    try:
        cat = doc.pdf_catalog()
        if doc.xref_get_key(cat, "Names/JavaScript")[0] != "null":
            add("Dokument-JavaScript")
        if doc.embfile_count():
            add("Eingebettete Datei", doc.embfile_count())
    except Exception:
        add("Unlesbares Objekt")
    return found


def remove_active_content(doc, keep_uri=True):
    """
    Entfernt automatische Aktionen (/OpenAction ausser einfachem Sprung, alle /AA-Auslöser,
    Aktionsketten) und riskante Aktionen (JavaScript, Programmstart, Übermittlung, Import, Sprünge in
    andere Dateien). Webadressen-Links bleiben mit keep_uri=True erhalten (der PDF Editor öffnet sie nie).
    Rückgabe: Anzahl entfernter Einträge. Fehler werden gemeldet (SecurityError), nicht verschluckt.
    """
    risky = set(RISKY_ACTIONS) - ({"/URI"} if keep_uri else set())
    removed = 0

    def action_type(x, key):
        t, v = doc.xref_get_key(x, key)
        if t == "xref":
            return doc.xref_get_key(int(v.split()[0]), "S")[1]
        if t == "dict":
            return doc.xref_get_key(x, key + "/S")[1]
        if t == "array":          # /OpenAction [Seite /Fit] = einfacher Sprung
            return "/GoTo"
        return None
    for x in range(1, doc.xref_length()):
        try:
            # riskante Aktions-Objekte selbst unschädlich machen (auch wenn sie noch irgendwo verknüpft sind)
            t, v = doc.xref_get_key(x, "S")
            if t == "name" and v in risky and not doc.xref_is_stream(x):
                doc.update_object(x, "<< >>")
                removed += 1
                continue
            if doc.xref_get_key(x, "AA")[0] != "null":
                doc.xref_set_key(x, "AA", "null")
                removed += 1
            if doc.xref_get_key(x, "OpenAction")[0] != "null" and action_type(x, "OpenAction") != "/GoTo":
                doc.xref_set_key(x, "OpenAction", "null")
                removed += 1
            if doc.xref_get_key(x, "A")[0] != "null" and action_type(x, "A") in risky:
                doc.xref_set_key(x, "A", "null")
                removed += 1
            if doc.xref_get_key(x, "S")[0] == "name" and doc.xref_get_key(x, "Next")[0] != "null":
                doc.xref_set_key(x, "Next", "null")           # Aktionsketten
                removed += 1
        except Exception as ex:
            raise SecurityError("Aktive Inhalte konnten nicht vollständig entfernt werden (Objekt %d: %s)."
                                % (x, type(ex).__name__))
    cat = doc.pdf_catalog()
    if doc.xref_get_key(cat, "Names/JavaScript")[0] != "null":
        doc.xref_set_key(cat, "Names/JavaScript", "null")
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
            doc.update_object(x, new)
    cat = doc.pdf_catalog()
    if doc.embfile_count() == 0 and doc.xref_get_key(cat, "Names/EmbeddedFiles")[0] != "null":
        doc.xref_set_key(cat, "Names/EmbeddedFiles", "null")
        if doc.xref_get_key(cat, "PageMode")[1] == "/UseAttachments":
            doc.xref_set_key(cat, "PageMode", "/UseNone")
        src = doc.xref_object(cat, compressed=False)
        doc.update_object(cat, _NULL_KEY.sub("", src))


SANITIZE_DEFAULTS = dict(metadata=True, javascript=True, embedded=True, thumbnails=True,
                         links=False, hidden_text=False)
_ACTIVE_LEFT = ("JavaScript", "Automatische", "Programmstart", "Übermittlung", "Import", "andere Datei",
                "eingebettete Datei")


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
    doc.scrub(attached_files=o["embedded"], clean_pages=False, embedded_files=o["embedded"],
              hidden_text=o["hidden_text"], javascript=o["javascript"], metadata=o["metadata"],
              redactions=True, redact_images=0, remove_links=o["links"], reset_fields=False,
              reset_responses=False, thumbnails=o["thumbnails"], xml_metadata=o["metadata"])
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
        if doc.embfile_count() or any(True for p in doc for _ in p.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT])):
            report["rest"].append("Eingebettete Dateien/Anhänge")
    if o["thumbnails"]:
        report["entfernt"].append("Vorschaubilder")
    if o["links"]:
        report["entfernt"].append("Links")
        if any(True for p in doc for _ in p.get_links()):
            report["rest"].append("Links")
    if o["hidden_text"]:
        report["entfernt"].append("unsichtbarer Text")
    return report


# --------------------------------------------------------------------------
# Netzwerk
# --------------------------------------------------------------------------
NET_BLOCK_MSG = "Netzwerkzugriff ist im PDF Editor deaktiviert."
_NET_EVENTS = {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr",
               "socket.sendto", "socket.sendmsg", "socket.bind", "urllib.Request", "http.client.connect",
               "ftplib.connect", "smtplib.connect", "imaplib.open", "poplib.connect", "nntplib.connect",
               "telnetlib.Telnet.open", "webbrowser.open"}
_NET_LIBS = ("ws2_32", "wininet", "winhttp", "wsock32", "urlmon")
_audit_installed = False


def _audit_hook(event, args):
    if event in _NET_EVENTS:
        if event in ("socket.bind", "socket.connect"):    # lokale Unix-Sockets nicht betroffen
            try:
                import socket as _s
                if args[0].family not in (_s.AF_INET, getattr(_s, "AF_INET6", -1)):
                    return
            except Exception:
                pass
        raise OSError(NET_BLOCK_MSG)
    if event == "ctypes.dlopen" and args and any(lib in str(args[0]).lower() for lib in _NET_LIBS):
        raise OSError(NET_BLOCK_MSG)


def block_network():
    """
    Anwendungsschutz gegen Netzwerkzugriffe (2 Ebenen):
    1. Python-Socket-Funktionen werden ersetzt.
    2. Ein Python-Audit-Hook blockiert Socket-, DNS-, HTTP-, FTP-, Mail- und Browser-Ereignisse – auch
       auf der C-Ebene des socket-Moduls – sowie das Laden der Windows-Netzwerk-DLLs über ctypes.
       Audit-Hooks lassen sich nicht wieder entfernen.
    WICHTIG: Das ist ein Schutz innerhalb des Programms, keine Betriebssystem-Sperre. Native
    Bibliotheken könnten Windows-Netzwerkfunktionen direkt aufrufen. Eine echte Sperre bietet nur
    eine Windows-Firewall-Regel (siehe DOKUMENTATION, Abschnitt 3.10).
    Rückgabe: Liste der NICHT gesperrten Wege (leer = Sperre wirkt).
    """
    global _audit_installed
    import socket

    def _blocked(*_a, **_k):
        raise OSError(NET_BLOCK_MSG)

    socket.socket.connect = _blocked
    socket.socket.connect_ex = _blocked
    socket.socket.sendto = _blocked
    if hasattr(socket.socket, "sendmsg"):
        socket.socket.sendmsg = _blocked
    socket.create_connection = _blocked
    socket.getaddrinfo = _blocked
    socket.gethostbyname = _blocked
    socket.gethostbyname_ex = _blocked
    socket.gethostbyaddr = _blocked
    if not _audit_installed:
        sys.addaudithook(_audit_hook)
        _audit_installed = True
    return verify_network_block()


def verify_network_block():
    """
    Prüft, ob die Netzwerksperre wirkt (ohne echten Verkehr: Ziel 127.0.0.1, Port 9).
    Rückgabe: Liste der Wege, die NICHT gesperrt sind (leer = Sperre wirkt).
    """
    import socket
    import _socket
    failures = []

    def expect_block(label, fn):
        try:
            fn()
        except OSError as ex:
            if NET_BLOCK_MSG in str(ex):
                return
            failures.append("%s (anderer Fehler: %s)" % (label, type(ex).__name__))
            return
        except Exception as ex:
            failures.append("%s (%s)" % (label, type(ex).__name__))
            return
        failures.append(label)

    def raw_connect():
        s = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        try:
            s.settimeout(0.2)
            s.connect(("127.0.0.1", 9))
        finally:
            s.close()

    def py_connect():
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.settimeout(0.2)
            s.connect(("127.0.0.1", 9))
        finally:
            s.close()
    expect_block("socket.create_connection", lambda: socket.create_connection(("127.0.0.1", 9), 0.2))
    expect_block("socket.connect", py_connect)
    expect_block("_socket.connect (C-Ebene)", raw_connect)
    expect_block("DNS (getaddrinfo)", lambda: _socket.getaddrinfo("localhost", 80))
    return failures


# --------------------------------------------------------------------------
# Prüfprozess: fremde PDFs zuerst isoliert öffnen (Zeit-/Speichergrenze)
# --------------------------------------------------------------------------
def _limit_own_process(mem_mb, cpu_s):
    """Im Prüfprozess: eigene Ressourcen begrenzen (Windows: Job-Objekt, sonst rlimit)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.GetCurrentProcess.restype = wintypes.HANDLE

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class EXT(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("Io", IO_COUNTERS), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]
        job = k32.CreateJobObjectW(None, None)
        if not job:
            raise OSError("Job-Objekt")
        info = EXT()
        # CPU-Zeit (0x2), Prozessanzahl (0x8), Speicher (0x100), beenden wenn Handle geschlossen (0x2000)
        info.Basic.LimitFlags = 0x2 | 0x8 | 0x100 | 0x2000
        info.Basic.PerProcessUserTimeLimit = int(cpu_s * 10_000_000)
        info.Basic.ActiveProcessLimit = 1       # Prüfprozess kann keine weiteren Prozesse starten
        info.ProcessMemoryLimit = mem_mb * 1024 * 1024
        if not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
            raise OSError("Job-Grenzen")
        if not k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(k32.GetCurrentProcess())):
            raise OSError("Job-Zuordnung")
        k32.SetPriorityClass(wintypes.HANDLE(k32.GetCurrentProcess()), 0x4000)      # BELOW_NORMAL
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (mem_mb * 1024 * 1024, mem_mb * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (int(cpu_s), int(cpu_s) + 5))
        try:
            os.nice(5)
        except OSError:
            pass


def _probe_inspect(data):
    """Läuft im Prüfprozess: öffnet, prüft Grenzen, lädt jede Seite, rendert einige Seiten, sucht aktive Inhalte."""
    fz.TOOLS.mupdf_display_errors(False)
    fz.TOOLS.mupdf_display_warnings(False)
    doc = open_pdf_bytes(data)
    out = {"pages": doc.page_count, "objects": doc.xref_length(), "encrypted": bool(doc.needs_pass),
           "repaired": bool(getattr(doc, "is_repaired", False))}
    if doc.needs_pass:             # ohne Passwort nur die Struktur – nach dem Entsperren erneut prüfen
        if out["objects"] > MAX_OBJECTS:
            raise SecurityError("Die PDF ist zu komplex (%d Objekte, erlaubt: %d)." % (out["objects"], MAX_OBJECTS))
        return out
    check_limits(doc)
    out["embedded"] = check_embedded(doc)
    widgets = 0
    for i in range(doc.page_count):
        page = doc.load_page(i)
        na = 0
        for _a in page.annots():
            na += 1
            if na > MAX_ANNOTS_PER_PAGE:
                raise SecurityError("Seite %d hat zu viele Anmerkungen." % (i + 1))
        for w in page.widgets():
            widgets += 1
            if widgets > MAX_WIDGETS:
                raise SecurityError("Die PDF hat zu viele Formularfelder.")
            v = w.field_value
            if isinstance(v, str) and len(v) > MAX_FIELD_VALUE:
                raise SecurityError("Ein Formularfeld enthält einen zu langen Wert.")
        if i < PROBE_RENDER_PAGES:   # Bilder/Schriften der ersten Seiten probehalber verarbeiten
            sc = safe_scale(page.rect, 0.5, max_pixels=4_000_000)
            if sc > 0:
                page.get_pixmap(matrix=fz.Matrix(sc, sc), alpha=False, annots=True)
            page.get_text("dict")
    toc = doc.get_toc(simple=True)
    if len(toc) > MAX_TOC:
        raise SecurityError("Die PDF hat zu viele Lesezeichen (%d)." % len(toc))
    out["active"] = active_content(doc)
    return out


def _probe_read_stdin(limit):
    """Liest die PDF-Daten über die Pipe (auch im fensterlosen Programm, wo sys.stdin fehlen kann)."""
    chunks, total = [], 0
    while True:
        b = os.read(0, 1 << 20)
        if not b:
            break
        chunks.append(b)
        total += len(b)
        if total > limit:
            break
    return b"".join(chunks)


def _probe_write(obj):
    data = ("\n" + json.dumps(obj) + "\n").encode("utf-8")
    while data:
        n = os.write(1, data)
        data = data[n:]


def probe_main():
    """Einstieg des Prüfprozesses: PDF-Daten von stdin, Ergebnis als JSON auf stdout."""
    try:
        _limit_own_process(PROBE_MEMORY_MB, PROBE_TIMEOUT_S)
        limited = True
    except Exception:
        limited = False          # Zeitgrenze des Hauptprozesses greift trotzdem
    block_network()
    try:
        data = _probe_read_stdin(MAX_FILE_BYTES)
        if len(data) > MAX_FILE_BYTES:
            raise SecurityError("Die Datei ist zu gross.")
        res = _probe_inspect(data)
        res["limited"] = limited
        _probe_write({"ok": True, "info": res})
        return 0
    except SecurityError as ex:
        _probe_write({"ok": False, "error": str(ex)})
        return 2
    except MemoryError:
        _probe_write({"ok": False, "error": "Die PDF benötigt zu viel Arbeitsspeicher und wird nicht geöffnet."})
        return 2
    except Exception as ex:
        _probe_write({"ok": False, "error": "Die PDF ist beschädigt und kann nicht sicher angezeigt werden (%s)."
                                            % type(ex).__name__})
        return 2


def probe_command():
    """Befehl zum Start des Prüfprozesses (fertiges Programm: die eigene EXE; Entwicklung: Python + Skript)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--pdf-probe"]
    return [sys.executable, "-E", "-s", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pdf_editor.py"),
            "--pdf-probe"]


def probe_pdf(data, timeout=PROBE_TIMEOUT_S):
    """
    Prüft PDF-Daten in einem eigenen Prozess (Speicher-/Zeitgrenze, kein Netzwerk, kann keine weiteren
    Prozesse starten). Die Daten gehen über eine Pipe – geprüft wird genau das, was danach geöffnet wird.
    Gibt die Prüfinfos zurück oder wirft SecurityError. Fail-closed: lässt sich die Prüfung nicht
    durchführen, wird die PDF nicht geöffnet.
    """
    flags = 0x08000000 if sys.platform == "win32" else 0          # CREATE_NO_WINDOW
    try:
        proc = subprocess.run(probe_command(), input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=timeout, creationflags=flags)
    except subprocess.TimeoutExpired:
        raise SecurityError("Die Prüfung der PDF dauerte zu lange (über %d Sekunden) – die Datei ist "
                            "möglicherweise manipuliert und wird nicht geöffnet." % timeout)
    except OSError as ex:
        raise SecurityError("Der Prüfprozess konnte nicht gestartet werden (%s). Die PDF wird aus "
                            "Sicherheitsgründen nicht geöffnet." % type(ex).__name__)
    res = {}
    out = proc.stdout.decode("utf-8", "replace")
    i = out.rfind('{"ok"')
    if i >= 0:
        try:
            res = json.loads(out[i:].strip())
        except ValueError:
            res = {}
    if proc.returncode == 0 and res.get("ok"):
        return res.get("info") or {}
    if res.get("error"):
        raise SecurityError(res["error"])
    raise SecurityError("Die PDF hat die PDF-Engine im Prüfprozess zum Absturz gebracht (Code %s) – sie ist "
                        "beschädigt oder manipuliert und wird nicht geöffnet." % proc.returncode)


def is_network_path(path):
    p = (path or "").replace("/", "\\")
    return p.startswith("\\\\")


# --------------------------------------------------------------------------
# Lokale Daten
# --------------------------------------------------------------------------
def app_data_dir(create=False):
    from PySide6.QtCore import QStandardPaths
    d = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    if create and d:
        os.makedirs(d, exist_ok=True)
    return d


_MAGIC = b"PDFE-DPAPI1"


def protect_bytes(data):
    """Verschlüsselt Daten für den aktuellen Windows-Benutzer (DPAPI). None, wenn nicht möglich."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), "PDF Editor", None, None, None,
                                                  0x1, ctypes.byref(out)):
        return None
    try:
        return _MAGIC + ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def unprotect_bytes(blob):
    if sys.platform != "win32" or not blob.startswith(_MAGIC):
        return None
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    raw = blob[len(_MAGIC):]
    buf = ctypes.create_string_buffer(raw, len(raw))
    src = BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None,
                                                    0x1, ctypes.byref(out)):
        return None
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def signature_path():
    return os.path.join(app_data_dir(), "unterschrift.dat")


def legacy_signature_path():
    return os.path.join(app_data_dir(), "unterschrift.png")


def load_signature():
    """Gespeicherte Unterschrift (entschlüsselt) oder None. Alte, unverschlüsselte Datei wird migriert."""
    legacy = legacy_signature_path()
    if os.path.isfile(legacy):
        try:
            with open(legacy, "rb") as f:
                data = f.read()
            if save_signature(data):
                os.remove(legacy)
        except OSError:
            pass
    p = signature_path()
    if not os.path.isfile(p):
        return None
    try:
        with open(p, "rb") as f:
            return unprotect_bytes(f.read())
    except OSError:
        return None


def save_signature(png):
    """Speichert die Unterschrift verschlüsselt. False, wenn keine Verschlüsselung verfügbar ist."""
    blob = protect_bytes(png)
    if blob is None:
        return False
    app_data_dir(create=True)
    tmp = signature_path() + ".tmp"
    with open(tmp, "wb") as f:
        f.write(blob)
    os.replace(tmp, signature_path())
    return True


def delete_signature():
    removed = False
    for p in (signature_path(), legacy_signature_path()):
        if os.path.isfile(p):
            os.remove(p)
            removed = True
    return removed


def delete_app_data_files():
    """Alle Dateien im Programmdaten-Ordner löschen (Unterschrift, Häkchen-Grafiken)."""
    d = app_data_dir()
    n = 0
    if d and os.path.isdir(d):
        for fn in os.listdir(d):
            p = os.path.join(d, fn)
            if os.path.isfile(p):
                os.remove(p)
                n += 1
        try:
            os.rmdir(d)
        except OSError:
            pass
    return n
