# -*- coding: utf-8 -*-
"""
Sicherheit, Datenschutz und Stabilität des PDF Editors (zentral und testbar).

- Grenzen für Dateigrösse, Seitenzahl, Objekte, Bildgrössen und Render-Auflösung
- Sicheres Öffnen (Format-Prüfung, JavaScript aus, Reparatur-Hinweis)
- Atomares, geprüftes Speichern (Original bleibt bei Fehlern unverändert)
- Echte, dauerhafte Schwärzung (True Redaction): Markieren -> Vorschau -> ausdrücklich anwenden ->
  Inhalte werden entfernt (nicht nur überdeckt) und geprüft; Prüfung auch der gespeicherten Datei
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
PROBE_TIMEOUT_S = 120                     # Prüfprozess: höchstens so lange (Sekunden, auch CPU-Zeit)
PROBE_MEMORY_MB = 3072                    # Prüfprozess: höchstens so viel Arbeitsspeicher
PROBE_RENDER_PIXELS = 500_000             # Prüfprozess: jede Seite verkleinert darstellen (max. Pixel)
PROBE_TEXT_PAGES = 20                     # Prüfprozess: so viele Seiten mit vollständiger Textanalyse
TEMP_PREFIX = ".~pdfeditor-"
STALE_TEMP_SECONDS = 15 * 60              # ältere eigene Zwischendateien gelten als Reste


class SecurityError(Exception):
    """Fehler mit verständlicher Meldung für den Benutzer."""


class RedactionError(SecurityError):
    """Die Schwärzung konnte nicht vollständig durchgeführt oder nicht bestätigt werden."""


def fmt_mb(n):
    return "%.0f MB" % (n / 1024 / 1024)


# --------------------------------------------------------------------------
# Digitale Signaturen der PDF-Engine sperren (CVE-2026-112036)
# --------------------------------------------------------------------------
# CVE-2026-112036 (Double Free in MuPDF 1.28.0–1.28.5, «Signature Locking») ist nur über die Signier-
# Funktionen der PDF-Engine erreichbar (pdf_sign_signature… / pdf_signature_set_value -> enact_sig_locking).
# Der PDF Editor signiert nicht digital (die «Unterschrift» ist ein Bild). Damit diese Funktionen auch
# nicht versehentlich (z. B. durch künftigen Code) aufgerufen werden, werden sie beim Laden ersetzt.
# Eine verfügbare PyMuPDF-Version mit der Korrektur gibt es derzeit nicht (siehe cve_review.json).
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
# Erlaubte Bildformate (Qt-Namen), erkannt am INHALT der Datei, nicht an der Endung. Alle anderen Qt-Bildleser
# (SVG, TGA, WebP, ICO, ICNS, WBMP, PDF …) dürfen fremde Bilder nicht verarbeiten – auch wenn eine Datei «bild.png»
# heisst, aber z. B. SVG enthält. (1.9.4; im Programm sind diese Leser ausserdem nicht enthalten, build.py)
ALLOWED_IMAGE_FORMATS = ("png", "jpeg", "bmp", "gif", "tiff")


def image_format(path):
    """Bildformat laut Dateiinhalt (Qt-Name, klein), '' wenn unbekannt."""
    from PySide6.QtGui import QImageReader
    return bytes(QImageReader.imageFormat(path)).decode("ascii", "replace").lower()


def _image_reader(path):
    """QImageReader mit fest vorgegebenem, erlaubtem Format (keine automatische Format-Erkennung danach)."""
    from PySide6.QtGui import QImageReader
    try:
        size = os.path.getsize(path)
    except OSError as ex:
        raise SecurityError("Das Bild ist nicht lesbar: %s" % ex.strerror)
    if size == 0 or size > MAX_IMAGE_BYTES:
        raise SecurityError("Das Bild ist leer oder zu gross (höchstens %s)." % fmt_mb(MAX_IMAGE_BYTES))
    fmt = image_format(path)
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise SecurityError("Das Bildformat wird nicht unterstützt%s. Erlaubt sind PNG, JPEG, BMP, GIF und TIFF."
                            % (" (%s)" % fmt.upper() if fmt else ""))
    r = QImageReader(path, fmt.encode("ascii"))
    r.setAutoDetectImageFormat(False)
    r.setDecideFormatFromContent(False)
    return r


def check_image_file(path):
    """Prüft Grösse, Format (am Inhalt erkannt) und Auflösung eines Bildes, bevor es gelesen wird.
    Gibt (w, h) zurück."""
    r = _image_reader(path)
    s = r.size()
    if not s.isValid() or s.width() <= 0 or s.height() <= 0:
        raise SecurityError("Das Bild ist beschädigt oder hat ein nicht unterstütztes Format.")
    if s.width() * s.height() > MAX_IMAGE_PIXELS:
        raise SecurityError("Das Bild hat eine zu hohe Auflösung (%d × %d Pixel)." % (s.width(), s.height()))
    return s.width(), s.height()


def read_image_file(path):
    """Liest ein Bild nach check_image_file() mit genau dem geprüften Format. Gibt ein QImage zurück
    (kann bei beschädigten Dateien leer sein – Aufrufer prüft isNull())."""
    check_image_file(path)
    return _image_reader(path).read()


# --------------------------------------------------------------------------
# Speichern
# --------------------------------------------------------------------------
def file_fingerprint(path, data=None):
    """
    Änderungsnachweis einer Datei: (Grösse, Änderungszeit, SHA-256 des Inhalts). Der Inhalts-Hash erkennt
    auch Änderungen, bei denen ein anderes Programm Grösse und Änderungszeit beibehält. data = bereits
    gelesener Inhalt (spart ein zweites Lesen beim Öffnen). None, wenn die Datei nicht lesbar ist.
    """
    import hashlib
    try:
        st = os.stat(path)
        h = hashlib.sha256()
        if data is not None:
            h.update(data)
        else:
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
        return (st.st_size, st.st_mtime_ns, h.hexdigest())
    except OSError:
        return None


def fingerprint_changed(old, path):
    """True, wenn sich die Datei seit `old` geändert hat (oder nicht mehr lesbar ist)."""
    if not old:
        return False
    now = file_fingerprint(path)
    if now is None:
        return True
    return now[0] != old[0] or now[2] != old[-1]


def cleanup_stale_temp(folder, max_age=STALE_TEMP_SECONDS):
    """
    Entfernt eigene Zwischendateien (.~pdfeditor-*.tmp), die nach einem Absturz/Stromausfall im Ordner
    liegen geblieben sind. Nur Dateien mit genau diesem Muster und älter als max_age – nie andere Dateien.
    Zusätzliche Schutzregeln, damit nie eine fremde Datei gelöscht wird: genauer Namensaufbau von
    tempfile.mkstemp, reguläre Datei (keine Verknüpfung), unter POSIX dem eigenen Benutzer gehörend und
    Inhalt leer oder mit PDF-Kennung beginnend.
    """
    n = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    now = time.time()
    pat = re.compile(r"^" + re.escape(TEMP_PREFIX) + r"[A-Za-z0-9_]{8}\.tmp$")
    for fn in names:
        if not pat.match(fn):
            continue
        p = os.path.join(folder, fn)
        try:
            st = os.lstat(p)
            import stat as _stat
            if not _stat.S_ISREG(st.st_mode) or now - st.st_mtime <= max_age:
                continue
            if hasattr(os, "getuid") and st.st_uid != os.getuid():
                continue
            with open(p, "rb") as f:
                head = f.read(8)
            if head and not head.startswith(b"%PDF-"):
                continue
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
    # mkstemp: neue Datei mit zufälligem Namen, exklusiv erstellt; unter POSIX nur für den eigenen Benutzer
    # lesbar (0600). Unter Windows gelten die Rechte des Zielordners – dieselben wie für die Zieldatei.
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
        if hasattr(os, "O_DIRECTORY"):            # POSIX: auch den Ordnereintrag dauerhaft schreiben
            try:
                dfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except OSError:
                pass
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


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
    """Prüfsummen (dekodierter Bildinhalt) aller Bilder, die eine Fläche berühren."""
    out = set()
    for info in page.get_image_info(hashes=True):
        if _touches(info["bbox"], rects) and info.get("digest"):
            out.add(bytes(info["digest"]).hex())
    return out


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
        data = doc.xref_stream(x) or b""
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
        data = doc.xref_stream(x) or b""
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
    Wörter in einer geschwärzten Fläche, die NICHT zu einem eigenen, nachträglich gesetzten Textfeld
    gehören. Ausgenommen sind nur Wörter innerhalb eines Textfelds, das diese Fläche tatsächlich
    überlappt (z. B. «GESCHWÄRZT»), und bei Textfeldern nur, wenn das Wort zu dessen Inhalt gehört;
    fremder Text unter einem Textfeld wird also erkannt. Jede Fläche wird einzeln geprüft. Textfelder, die vor dem Schwärzen
    die Fläche berührten, verlieren beim Schwärzen ihre Daten und zählen hier nicht mehr als Textfeld.
    """
    import boxes
    rect = fz.Rect(rect)
    page = doc[pno]
    words = page.get_text("words", clip=rect)
    if not words:
        return []
    own = []
    for b in boxes.list_boxes(doc, pno):
        if b.data.get("kind") == "image" or (fz.Rect(b.rect) & rect).is_empty:
            continue
        segs = b.data.get("segs")
        if isinstance(segs, list) and segs:
            # Textfeld: nur Wörter, die tatsächlich zum Inhalt des Textfelds gehören, sind ausgenommen
            content = "".join(sg[0] for sg in segs if isinstance(sg, (list, tuple)) and sg and isinstance(sg[0], str))
            content = re.sub(r"\s+", "", content)
        else:
            content = None              # Formel o. Ä.: Darstellung weicht vom Quelltext ab -> Fläche des Felds
        own.append((fz.Rect(b.rect), content))
    out = []
    for w in words:
        wr = fz.Rect(w[:4])
        c = fz.Point((wr.x0 + wr.x1) / 2, (wr.y0 + wr.y1) / 2)
        word = w[4].strip()
        if not word or not rect.contains(c):
            continue
        if any(br.contains(c) and (content is None or word in content) for br, content in own):
            continue
        out.append(w[4])
    return out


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
# Prüfung der gespeicherten Datei (Revisionen, nicht referenzierte Objekte, Rohdaten)
# --------------------------------------------------------------------------
def file_structure_problems(path, doc=None):
    """
    Prüft eine gespeicherte PDF auf Spuren früherer Fassungen:
    genau eine Revision (ein startxref, kein /Prev), keine nicht referenzierten Objekte.
    Gibt eine Liste von Problemen zurück (leer = in Ordnung).
    """
    problems = []
    with open(path, "rb") as f:
        raw = f.read()
    if raw.count(b"startxref") != 1:
        problems.append("Datei enthält %d Revisionen (frühere Fassungen)" % raw.count(b"startxref"))
    # /Prev nur im Trailer bzw. Querverweis-Strom (Lesezeichen haben ebenfalls /Prev – das ist harmlos)
    trailers = re.findall(rb"trailer\s*(<<.*?>>)\s*startxref", raw, re.S)
    trailers += re.findall(rb"<<[^<>]*?/Type\s*/XRef[^<>]*?>>", raw)
    if any(re.search(rb"/Prev\s+\d+", t) for t in trailers):
        problems.append("Datei verweist auf frühere Fassungen (/Prev)")
    own = doc is None
    doc = fz.open(path) if own else doc
    try:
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
    finally:
        if own:
            doc.close()
    return problems


MAX_SCAN_STREAM = 20 * 1024 * 1024       # Datenstrom: höchstens so viel wird entpackt und durchsucht
MAX_SCAN_TOTAL = 300 * 1024 * 1024       # alle Datenströme zusammen
_HEX_STR = re.compile(r"<([0-9A-Fa-f\s]{2,})>")       # «<<» kann nicht passen (kein Hex-Zeichen)
_NAME = re.compile(r"/[^\s/<>\[\]()%{}]+")
_FONT_TYPES = ("/Font", "/FontDescriptor", "/CMap", "/EmbeddedFile", "/XRef", "/ObjStm")
_FONT_SUBTYPES = ("/Image", "/Type1C", "/CIDFontType0C", "/OpenType")


def _bounded_stream(doc, x, limit, encrypted=False):
    """
    Inhalt eines Datenstroms, höchstens `limit` Bytes entpackt (Schutz vor «Entpack-Bomben»).
    Ohne Filter: Rohdaten; FlateDecode: begrenzt entpackt mit zlib. Andere Filter: None (= nicht prüfbar).
    Bei verschlüsselten (eigenen) Dateien entschlüsselt die PDF-Engine.
    """
    import zlib
    if encrypted:
        data = doc.xref_stream(x) or b""
        return data[:limit] if len(data) <= limit else None
    t, filt = doc.xref_get_key(x, "Filter")
    raw = doc.xref_stream_raw(x) or b""
    if t == "null":
        return raw if len(raw) <= limit else None
    if filt.strip("[] ") == "/FlateDecode":
        d = zlib.decompressobj()
        out = d.decompress(raw, limit + 1)
        return out if len(out) <= limit else None
    return None


def _strings_in_object(text):
    """Text eines Objekts mit entschlüsselten Hex-Zeichenketten (Latin-1 und UTF-16)."""
    extra = []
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


def pdf_residues(doc, terms, strict, path=None):
    """
    Sucht Begriffe in den PDF-Objekten und (begrenzt entpackten) Datenströmen eines Dokuments.
      strict=True  («Alle Treffer»-Begriffe): überall, auch in Inhaltsströmen, als Teilwort, dazu in den
                   Rohdaten der Datei (path), auch als UTF-16.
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
    encrypted = bool(getattr(doc, "is_encrypted", False))
    content = set()
    for page in doc:
        try:
            content.update(page.get_contents())
        except Exception:
            pass
    budget, n_unchecked = MAX_SCAN_TOTAL, 0
    box_str = re.compile(r"/" + boxes.KEY + r"\s*(?:\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>)")
    for x in range(1, doc.xref_length()):
        try:
            obj = doc.xref_object(x, compressed=True) or ""
        except Exception:
            n_unchecked += 1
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
        data = None
        if budget > 0:
            try:
                data = _bounded_stream(doc, x, min(MAX_SCAN_STREAM, budget), encrypted)
            except Exception:
                data = None
        if data is None:
            n_unchecked += 1
            continue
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
    if strict and path:
        with open(path, "rb") as f:
            raw = f.read().lower()
        for t in terms:
            n = sum(raw.count(p) for p in {t.lower().encode("utf-8"), t.lower().encode("latin-1", "ignore"),
                                           t.lower().encode("utf-16-be"), t.upper().encode("utf-16-be")} if p)
            if n:
                found[t] = found.get(t, 0) + n
    if n_unchecked:
        unchecked.append("Datenströme mit unbekanntem Filter, zu gross oder fehlerhaft (nicht durchsuchbar)")
    return found, unchecked


def raw_occurrences(path, doc, terms):
    """«Alle Treffer»-Begriffe in Rohdaten, Objekten und entpackten Datenströmen. Rückgabe {begriff: anzahl}."""
    return pdf_residues(doc, terms, True, path)[0]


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
                data = doc.xref_stream(x)
                if data is None:
                    continue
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
            data = doc.xref_stream(x) or b""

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
            if ident[0] == "emb":
                doc.embfile_del(ident[1])
            else:
                page = doc[ident[1]]
                a = next((x for x in page.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT]) if x.xref == ident[2]), None)
                if a is not None:
                    page.delete_annot(a)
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
    # Schwärzungs-Markierungen werden hier NIE angewendet (das geschieht nur nach ausdrücklicher Bestätigung)
    marks = {p.number: suspend_marks(p) for p in doc}
    try:
        doc.scrub(attached_files=o["embedded"], clean_pages=False, embedded_files=o["embedded"],
                  hidden_text=o["hidden_text"], javascript=o["javascript"], metadata=o["metadata"],
                  redactions=False, redact_images=0, remove_links=o["links"], reset_fields=False,
                  reset_responses=False, thumbnails=o["thumbnails"], xml_metadata=o["metadata"])
        if o["embedded"]:               # Dateianhang-Anmerkungen ganz entfernen (nicht nur leeren)
            for p in doc:
                for a in list(p.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT])):
                    p.delete_annot(a)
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


# Umgebungsvariablen, mit denen Qt fremde Plugin-Ordner durchsucht oder Plugin-Metadaten zusätzlich in JSON
# umwandelt (Diagnose). Beispiel: Mit Qt 6.12.0 und QT_DEBUG_PLUGINS=1 bringt eine präparierte Datei in einem
# Plugin-Ordner das Programm zum Absturz (CVE-2026-105924, ohne dass das Programm CBOR-/JSON-Klassen von Qt aufruft;
# Test qt_test). Im fertigen Programm haben diese Variablen keinen Nutzen und werden vor dem Start von Qt entfernt.
QT_RISKY_ENV = ("QT_DEBUG_PLUGINS", "QT_LOGGING_RULES", "QT_QPA_PLATFORM_PLUGIN_PATH", "QT_QPA_PLATFORMTHEME",
                "QT_STYLE_OVERRIDE", "QT_LOGGING_CONF")


def harden_qt_environment(frozen=None, env=None):
    """Entfernt QT_RISKY_ENV im fertigen Programm (vor QApplication aufrufen). QT_PLUGIN_PATH setzt PyInstaller
    beim Start fest auf den Plugin-Ordner des Programms. Gibt die entfernten Namen zurück."""
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    env = os.environ if env is None else env
    if not frozen:
        return []
    removed = [k for k in QT_RISKY_ENV if k in env]
    for k in removed:
        env.pop(k, None)
    return removed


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
    """
    Im Prüfprozess: eigene Ressourcen begrenzen und die Begrenzung NACHPRÜFEN.
      Windows:  Job-Objekt (Speicher je Prozess, CPU-Zeit, höchstens 1 Prozess, beim Schliessen beenden),
                danach Abfrage der tatsächlich gesetzten Grenzen und der Zugehörigkeit zum Job.
      sonst:    setrlimit (RLIMIT_AS, RLIMIT_CPU) – für Entwicklung und Tests (Linux/macOS),
                danach getrlimit-Kontrolle.
    Gibt eine Beschreibung der aktiven Grenzen zurück. Wirft OSError, wenn eine Grenze nicht gesetzt oder
    nicht bestätigt werden kann (der Aufrufer lehnt die PDF dann ab – fail-closed).
    """
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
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
        flags = 0x2 | 0x8 | 0x100 | 0x2000   # CPU-Zeit, Prozessanzahl, Speicher, beenden beim Schliessen
        job = k32.CreateJobObjectW(None, None)
        if not job:
            raise OSError("Job-Objekt konnte nicht erstellt werden")
        info = EXT()
        info.Basic.LimitFlags = flags
        info.Basic.PerProcessUserTimeLimit = int(cpu_s * 10_000_000)
        info.Basic.ActiveProcessLimit = 1       # Prüfprozess kann keine weiteren Prozesse starten
        info.ProcessMemoryLimit = mem_mb * 1024 * 1024
        if not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
            raise OSError("Job-Grenzen konnten nicht gesetzt werden")
        me = wintypes.HANDLE(k32.GetCurrentProcess())
        if not k32.AssignProcessToJobObject(wintypes.HANDLE(job), me):
            raise OSError("Prozess konnte dem Job-Objekt nicht zugeordnet werden")
        # Nachprüfen: wirklich im Job, und sind die Grenzen so gesetzt?
        inside = wintypes.BOOL(False)
        if not k32.IsProcessInJob(me, wintypes.HANDLE(job), ctypes.byref(inside)) or not inside.value:
            raise OSError("Prozess ist nicht im Job-Objekt")
        chk = EXT()
        if not k32.QueryInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(chk), ctypes.sizeof(chk), None):
            raise OSError("Job-Grenzen konnten nicht abgefragt werden")
        if (chk.Basic.LimitFlags & flags) != flags or chk.ProcessMemoryLimit != info.ProcessMemoryLimit \
                or chk.Basic.ActiveProcessLimit != 1:
            raise OSError("Job-Grenzen nicht wie verlangt aktiv")
        k32.SetPriorityClass(me, 0x4000)      # BELOW_NORMAL
        _limit_own_process.job = job          # Handle offen halten (Prozessende = Job-Ende)
        return "Windows-Job-Objekt: %d MB Speicher, %d s CPU, 1 Prozess" % (mem_mb, cpu_s)
    import resource
    want = mem_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (want, want))
    resource.setrlimit(resource.RLIMIT_CPU, (int(cpu_s), int(cpu_s) + 5))
    if resource.getrlimit(resource.RLIMIT_AS)[0] != want or resource.getrlimit(resource.RLIMIT_CPU)[0] != int(cpu_s):
        raise OSError("rlimit nicht wie verlangt aktiv")
    try:
        os.nice(5)
    except OSError:
        pass
    return "rlimit: %d MB Adressraum, %d s CPU" % (mem_mb, cpu_s)


def _probe_open(data, password=None):
    """Im Prüfprozess: öffnen, JavaScript aus, ggf. entsperren. Rückgabe (doc, info)."""
    doc = open_pdf_bytes(data)
    info = {"pages": doc.page_count, "objects": doc.xref_length(), "encrypted": bool(doc.needs_pass),
            "repaired": bool(getattr(doc, "is_repaired", False)), "auth": True}
    if info["objects"] > MAX_OBJECTS:
        raise SecurityError("Die PDF ist zu komplex (%d Objekte, erlaubt: %d)." % (info["objects"], MAX_OBJECTS))
    if doc.needs_pass:
        if password is None or not doc.authenticate(password):
            info["auth"] = False
            return doc, info
        doc = fz.open(stream=doc.tobytes(encryption=fz.PDF_ENCRYPT_NONE), filetype="pdf")
        disable_javascript(doc)
        info["pages"], info["objects"] = doc.page_count, doc.xref_length()
    return doc, info


def _probe_inspect(data, password=None, rewrite=True):
    """
    Läuft im Prüfprozess: öffnet, prüft Grenzen, lädt JEDE Seite, stellt JEDE Seite verkleinert dar
    (verarbeitet dabei alle Bilder, Schriften und Inhaltsströme), liest Text, sucht aktive Inhalte und
    schreibt das Dokument neu (bereinigte Struktur). Nur dieses neu geschriebene Dokument öffnet der
    Hauptprozess. Rückgabe (info, neu_geschriebene_bytes_oder_None).
    """
    fz.TOOLS.mupdf_display_errors(False)
    fz.TOOLS.mupdf_display_warnings(False)
    doc, out = _probe_open(data, password)
    if out["encrypted"] and not out["auth"]:
        return out, None              # ohne (richtiges) Passwort: nur die Struktur – Hauptprozess fragt nach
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
        sc = safe_scale(page.rect, 1.0, max_pixels=PROBE_RENDER_PIXELS)
        if sc > 0:                    # alle Seiten: Bilder, Schriften, Inhaltsströme werden hier verarbeitet
            page.get_pixmap(matrix=fz.Matrix(sc, sc), alpha=False, annots=True)
        if i < PROBE_TEXT_PAGES:
            page.get_text("dict")
        else:
            page.get_text("text")
    toc = doc.get_toc(simple=True)
    if len(toc) > MAX_TOC:
        raise SecurityError("Die PDF hat zu viele Lesezeichen (%d)." % len(toc))
    out["active"] = active_content(doc)
    clean = None
    if rewrite:
        clean = doc.tobytes(garbage=1, deflate=True)
        if len(clean) > 2 * MAX_FILE_BYTES:
            raise SecurityError("Die PDF wird beim Bereinigen zu gross.")
        chk = fz.open(stream=clean, filetype="pdf")       # das Ergebnis muss sich selbst wieder öffnen lassen
        if chk.page_count != doc.page_count:
            raise SecurityError("Die PDF lässt sich nicht verlustfrei neu schreiben.")
        chk.close()
    return out, clean


# ---- Anhänge im Prüfprozess durchsuchen (Entpacken nur unter Ressourcengrenzen) ----
_TEXTLIKE_ZIP = (".xml", ".rels", ".txt", ".csv", ".htm", ".html", ".json")
MAX_ATTACHMENT_SEARCH = 50 * 1024 * 1024       # einzelner Anhang: höchstens so gross (entpackt)
MAX_ATTACHMENT_TOTAL = 200 * 1024 * 1024       # alle Anhänge zusammen (entpackt)
MAX_ATTACHMENT_TEXT = 10 * 1024 * 1024         # Text pro Anhang, der zurückgegeben wird
MAX_ATTACHMENT_PDFS = 20                       # so viele eingebettete PDFs werden durchsucht
MAX_ZIP_ENTRIES = 5_000                        # Einträge in einem ZIP/Office-Anhang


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


def _attachment_items(doc):
    """Liste (id, bezeichnung, get) aller Anhänge – ohne sie zu entpacken."""
    items = []
    for i in range(doc.embfile_count()):
        info = doc.embfile_info(i)
        items.append((["emb", info.get("name")], "Eingebettete Datei «%s»" % (info.get("filename") or info.get("name") or i),
                      lambda i=i: doc.embfile_get(i)))
    for page in doc:
        for a in page.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT]):
            try:
                fn = (a.file_info or {}).get("filename") or "Anhang"
            except Exception:
                fn = "Anhang"
            items.append((["annot", page.number, a.xref], "Dateianhang «%s» (Seite %d)" % (fn, page.number + 1),
                          lambda a=a: a.get_file()))
    return items


def _probe_attachments(data):
    """Läuft im Prüfprozess: Inhalte aller Anhänge als Text. Rückgabe {"items": [...], "unchecked": [...]}."""
    import io
    import zipfile
    fz.TOOLS.mupdf_display_errors(False)
    fz.TOOLS.mupdf_display_warnings(False)
    doc = open_pdf_bytes(data)
    out, unchecked = [], []
    total, pdfs = 0, 0
    for ident, label, get in _attachment_items(doc):
        try:
            data_a = get() or b""
        except MemoryError:
            unchecked.append("%s (zu gross zum Entpacken – Speichergrenze)" % label)
            continue
        except Exception as ex:
            unchecked.append("%s (nicht lesbar: %s)" % (label, type(ex).__name__))
            continue
        total += len(data_a)
        if len(data_a) > MAX_ATTACHMENT_SEARCH or total > MAX_ATTACHMENT_TOTAL:
            unchecked.append("%s (zu gross zum Durchsuchen)" % label)
            continue
        text = None
        try:
            if b"%PDF-" in data_a[:1024]:
                pdfs += 1
                if pdfs > MAX_ATTACHMENT_PDFS:
                    unchecked.append("%s (zu viele eingebettete PDFs)" % label)
                    continue
                try:
                    sub = fz.open(stream=data_a, filetype="pdf")
                except Exception:
                    unchecked.append("%s (eingebettete PDF beschädigt)" % label)
                    continue
                disable_javascript(sub)
                if sub.needs_pass:
                    unchecked.append("%s (eingebettete PDF passwortgeschützt – nicht geprüft)" % label)
                    continue
                check_limits(sub)                       # dieselben Grenzen wie für normale PDFs
                check_embedded(sub)
                if sub.embfile_count():
                    unchecked.append("%s (enthält selbst Anhänge – diese nicht durchsucht)" % label)
                text = _pdf_texts(sub)
            elif data_a[:2] == b"PK":
                z = zipfile.ZipFile(io.BytesIO(data_a))
                infos = z.infolist()
                if len(infos) > MAX_ZIP_ENTRIES:
                    unchecked.append("%s (zu viele Einträge)" % label)
                    continue
                parts, used = [], 0
                for zi in infos:
                    if not zi.filename.lower().endswith(_TEXTLIKE_ZIP):
                        continue
                    with z.open(zi) as fh:                  # tatsächlich entpackte Menge begrenzen
                        chunk = fh.read(MAX_ATTACHMENT_SEARCH - used + 1)
                    used += len(chunk)
                    if used > MAX_ATTACHMENT_SEARCH:
                        raise ValueError("entpackt zu gross")
                    parts.append(chunk.decode("utf-8", "ignore"))
                if not parts:
                    unchecked.append("%s (Format nicht durchsuchbar)" % label)
                    continue
                text = re.sub(r"<[^>]{0,2000}>", "", "\n".join(parts))
            elif data_a[:2] in (b"\xff\xfe", b"\xfe\xff"):
                text = data_a.decode("utf-16", "ignore")
            elif b"\x00" not in data_a[:4096]:
                text = data_a.decode("utf-8", "ignore") + "\n" + data_a.decode("latin-1", "ignore")
            else:
                unchecked.append("%s (Binärformat, Inhalt nicht durchsuchbar – beim Bereinigen entfernen)" % label)
                continue
        except SecurityError as ex:
            unchecked.append("%s (%s)" % (label, ex))
            continue
        except MemoryError:
            unchecked.append("%s (zu gross zum Durchsuchen – Speichergrenze)" % label)
            continue
        except Exception as ex:
            unchecked.append("%s (nicht durchsuchbar: %s)" % (label, type(ex).__name__))
            continue
        if len(text) > MAX_ATTACHMENT_TEXT:
            text = text[:MAX_ATTACHMENT_TEXT]
            unchecked.append("%s (nur teilweise durchsucht)" % label)
        out.append({"id": ident, "label": label, "text": text})
    return {"items": out, "unchecked": unchecked}


# ---- Kommunikation mit dem Prüfprozess ----
_PROBE_MAGIC = b"PDFEPROBE2\n"


def _probe_read_stdin(limit):
    """Liest die Eingabe über die Pipe (auch im fensterlosen Programm, wo sys.stdin fehlen kann)."""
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


def _probe_write(obj, payload=None):
    """Ergebnis: MAGIC, Länge + JSON, Länge + Daten (z. B. die neu geschriebene PDF)."""
    js = json.dumps(obj).encode("utf-8")
    payload = payload or b""
    data = _PROBE_MAGIC + b"%012d" % len(js) + js + b"%012d" % len(payload) + payload
    while data:
        n = os.write(1, data)
        data = data[n:]


def _probe_parse(raw):
    i = raw.find(_PROBE_MAGIC)
    if i < 0:
        return None, None
    j = i + len(_PROBE_MAGIC)
    try:
        n = int(raw[j:j + 12])
        obj = json.loads(raw[j + 12:j + 12 + n].decode("utf-8"))
        k = j + 12 + n
        m = int(raw[k:k + 12])
        payload = raw[k + 12:k + 12 + m]
        if len(payload) != m:
            return None, None
        return obj, payload
    except (ValueError, UnicodeDecodeError):
        return None, None


def probe_main():
    """
    Einstieg des Prüfprozesses. Eingabe über stdin: eine Kopfzeile (JSON: mode, password) und die PDF-Daten.
    Ausgabe über stdout (siehe _probe_write). Ohne bestätigte Ressourcengrenze wird NICHTS verarbeitet.
    """
    try:
        limits = _limit_own_process(PROBE_MEMORY_MB, PROBE_TIMEOUT_S)
    except Exception as ex:
        try:
            _probe_read_stdin(MAX_FILE_BYTES + 4096)       # Eingabe abnehmen, aber NICHT verarbeiten
        except OSError:
            pass
        _probe_write({"ok": False, "limited": False,
                      "error": "Die Ressourcenbegrenzung des Prüfprozesses konnte nicht aktiviert werden (%s). "
                               "Die PDF wird aus Sicherheitsgründen nicht verarbeitet." % type(ex).__name__})
        return 3
    block_network()
    try:
        raw = _probe_read_stdin(MAX_FILE_BYTES + 4096)
        nl = raw.find(b"\n")
        head = json.loads(raw[:nl].decode("utf-8")) if 0 <= nl < 4096 and raw[:1] == b"{" else {}
        data = raw[nl + 1:] if head else raw
        if len(data) > MAX_FILE_BYTES:
            raise SecurityError("Die Datei ist zu gross.")
        mode = head.get("mode", "open")
        if mode == "optimize":
            res, out = _probe_optimize(data, head)
            res["limited"], res["limits"] = True, limits
            _probe_write({"ok": True, "info": res}, out)
            return 0
        if mode == "attachments":
            res = _probe_attachments(data)
            res["limited"], res["limits"] = True, limits
            _probe_write({"ok": True, "info": res})
            return 0
        info, clean = _probe_inspect(data, head.get("password"), rewrite=head.get("rewrite", True))
        info["limited"], info["limits"] = True, limits
        _probe_write({"ok": True, "info": info}, clean)
        return 0
    except SecurityError as ex:
        _probe_write({"ok": False, "limited": True, "error": str(ex)})
        return 2
    except MemoryError:
        _probe_write({"ok": False, "limited": True,
                      "error": "Die PDF benötigt zu viel Arbeitsspeicher und wird nicht geöffnet."})
        return 2
    except Exception as ex:
        _probe_write({"ok": False, "limited": True,
                      "error": "Die PDF ist beschädigt und kann nicht sicher angezeigt werden (%s)."
                               % type(ex).__name__})
        return 2


_OPT_IMAGE_KEYS = ("dpi_threshold", "dpi_target", "quality")


def _probe_optimize(data, head):
    """
    Läuft im Prüfprozess (ab 1.9.3): Schriften reduzieren (subset_fonts) und optional Bilder neu komprimieren
    (rewrite_images). Beides verarbeitet eingebettete Schriften und Bilder aus fremden PDFs mit der PDF-Engine
    (u. a. MuPDFs CFF-Subsetter, betroffen von CVE-2026-7233) – darum nur hier, unter Speicher-/Zeitgrenze
    und ohne Netzwerk. Rückgabe (info, pdf_bytes). Fehler einzelner Schritte werden gemeldet, nicht verschluckt.
    """
    fz.TOOLS.mupdf_display_errors(False)
    fz.TOOLS.mupdf_display_warnings(False)
    doc = open_pdf_bytes(data)
    if doc.needs_pass:
        raise SecurityError("Die Daten sind verschlüsselt (interner Fehler).")
    check_limits(doc)
    notes = []
    img = head.get("images")
    if isinstance(img, dict):
        kw = {k: int(img[k]) for k in _OPT_IMAGE_KEYS if isinstance(img.get(k), (int, float))}
        try:
            doc.rewrite_images(**kw)
        except Exception as ex:
            notes.append("images:%s" % type(ex).__name__)
    if head.get("subset"):
        try:
            doc.subset_fonts()
        except Exception as ex:
            notes.append("fonts:%s" % type(ex).__name__)
    out = doc.tobytes()
    return {"pages": doc.page_count, "notes": notes}, out


def probe_command():
    """Befehl zum Start des Prüfprozesses (fertiges Programm: die eigene EXE; Entwicklung: Python + Skript)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--pdf-probe"]
    return [sys.executable, "-E", "-s", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pdf_editor.py"),
            "--pdf-probe"]


def _run_probe(data, head, timeout):
    """Startet den Prüfprozess. Rückgabe (info, payload). Fail-closed: jeder Fehler -> SecurityError."""
    flags = 0x08000000 if sys.platform == "win32" else 0          # CREATE_NO_WINDOW
    stdin = json.dumps(head).encode("utf-8") + b"\n" + data
    try:
        proc = subprocess.run(probe_command(), input=stdin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=timeout, creationflags=flags)
    except subprocess.TimeoutExpired:
        raise SecurityError("Die Prüfung der PDF dauerte zu lange (über %d Sekunden) – die Datei ist "
                            "möglicherweise manipuliert oder zu umfangreich und wird nicht verarbeitet." % timeout)
    except OSError as ex:
        raise SecurityError("Der Prüfprozess konnte nicht gestartet werden (%s). Die PDF wird aus "
                            "Sicherheitsgründen nicht verarbeitet." % type(ex).__name__)
    res, payload = _probe_parse(proc.stdout)
    res = res or {}
    if proc.returncode == 0 and res.get("ok"):
        info = res.get("info") or {}
        if info.get("limited") is not True:
            raise SecurityError("Der Prüfprozess lief ohne bestätigte Ressourcenbegrenzung. Die PDF wird "
                                "aus Sicherheitsgründen nicht verarbeitet.")
        return info, payload
    if res.get("error"):
        raise SecurityError(res["error"])
    raise SecurityError("Die PDF hat die PDF-Engine im Prüfprozess zum Absturz gebracht (Code %s) – sie ist "
                        "beschädigt oder manipuliert und wird nicht verarbeitet." % proc.returncode)


def probe_document(data, password=None, timeout=PROBE_TIMEOUT_S):
    """
    Prüft PDF-Daten im Prüfprozess und gibt (info, bereinigte_pdf_bytes) zurück. Der Hauptprozess öffnet
    danach nur die vom Prüfprozess neu geschriebene Fassung. Bei verschlüsselten PDFs ohne (richtiges)
    Passwort: info["encrypted"] = True, info["auth"] = False, keine Daten.
    """
    info, payload = _run_probe(data, {"mode": "open", "password": password}, timeout)
    if info.get("encrypted") and not info.get("auth"):
        return info, None
    if not payload or b"%PDF-" not in payload[:1024]:
        raise SecurityError("Der Prüfprozess hat kein gültiges Ergebnis geliefert. Die PDF wird nicht geöffnet.")
    return info, payload


def probe_pdf(data, timeout=PROBE_TIMEOUT_S):
    """Prüft PDF-Daten im Prüfprozess (ohne Neuschreiben). Gibt die Prüfinfos zurück oder wirft SecurityError."""
    info, _payload = _run_probe(data, {"mode": "open", "rewrite": False}, timeout)
    return info


def probe_optimize(data, subset=True, images=None, timeout=PROBE_TIMEOUT_S):
    """
    Schriften reduzieren / Bilder komprimieren im Prüfprozess (ab 1.9.3). Rückgabe (pdf_bytes, notes).
    Seitenzahl wird kontrolliert; jeder Fehler -> SecurityError (der Aufrufer behält dann das Original).
    """
    head = {"mode": "optimize", "subset": bool(subset)}
    if images:
        head["images"] = {k: images[k] for k in _OPT_IMAGE_KEYS if k in images}
    info, payload = _run_probe(data, head, timeout)
    if not payload or b"%PDF-" not in payload[:1024]:
        raise SecurityError("Der Prüfprozess hat kein gültiges Ergebnis geliefert.")
    return payload, list(info.get("notes") or [])


def probe_attachments(data, timeout=PROBE_TIMEOUT_S):
    """Durchsucht alle Anhänge der PDF-Daten im Prüfprozess. Rückgabe (items, unchecked)."""
    info, _payload = _run_probe(data, {"mode": "attachments"}, timeout)
    return info.get("items") or [], list(info.get("unchecked") or [])


def has_attachments(doc):
    try:
        return doc.embfile_count() > 0 or any(True for p in doc for _ in p.annots(types=[fz.PDF_ANNOT_FILE_ATTACHMENT]))
    except Exception:
        return True


def attachment_texts(doc, unchecked):
    """Anhang-Inhalte als [(bezeichnung, text, id)] – entpackt und durchsucht wird NUR im Prüfprozess."""
    if not has_attachments(doc):
        return []
    try:
        items, unc = probe_attachments(doc.tobytes())
    except SecurityError as ex:
        unchecked.append("Inhalt der Anhänge (Prüfung nicht möglich: %s)" % ex)
        return []
    unchecked.extend(unc)
    return [(it["label"], it["text"], it["id"]) for it in items]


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
