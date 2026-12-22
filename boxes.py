# -*- coding: utf-8 -*-
"""
Verschiebbare und später bearbeitbare Textfelder (Text, formatierter Text, Formeln) und Bilder.

Technik: Jedes Textfeld ist ein eigenes PDF-Formularobjekt (Form XObject) auf der Seite.
- Der Inhalt (Text, Rahmen, Formel) ist normaler PDF-Inhalt: in jedem PDF-Programm sichtbar,
  durchsuchbar, kopierbar.
- Die Einstellungen (Text, Formatierung, Schrift …) stehen als JSON im Schlüssel /PDFEditorBox
  des Objekts – damit kann der PDF Editor das Feld später wieder bearbeiten.
- Verschieben ändert nur die Positionsmatrix des Objekts (kein Neusetzen nötig).
- Schriften werden mit dem restlichen Dokument geteilt (kleine Dateien).

Sicherheit: Daten aus fremden PDFs werden streng geprüft (Grösse, Typen, Wertebereiche).
Ab 2.0.2 liest dieses Modul Inhaltsströme NUR noch begrenzt entpackt (pdfstreams, höchstens
limits.MAX_STREAM_DECODE je Seite) – nie mehr über page.read_contents()/doc.xref_stream(), die ohne
Obergrenze entpacken (Befund F05/O5: Dekompressionsbombe im Inhaltsstrom einer fremden Seite).
"""
import json
import math
import re
import uuid

import pymupdf as fz

import formula as fm
import limits
import pdfstreams
import textengine as te
from security import SecurityError

KEY = "PDFEditorBox"
NAME_PREFIX = "PEBox"
MAX_JSON = 200_000
MAX_TEXT = 50_000
MAX_SEGS = 5_000
_KNOWN_FONTS = None


def _known_fonts():
    global _KNOWN_FONTS
    if _KNOWN_FONTS is None:
        _KNOWN_FONTS = {p for _, p in te.system_fonts()}
    return _KNOWN_FONTS


def set_known_fonts(paths):
    """Ab 2.0: Schriftenverzeichnis kommt von der Oberfläche (der Dienst darf die Registry des Benutzers und
    benutzerinstallierte Schriften in der Sandbox nicht lesen)."""
    global _KNOWN_FONTS
    _KNOWN_FONTS = set(paths)


class Box:
    __slots__ = ("name", "xref", "rect", "data")

    def __init__(self, name, xref, rect, data):
        self.name, self.xref, self.rect, self.data = name, xref, rect, data


# --------------------------------------------------------------------------
# Daten prüfen (Schutz vor manipulierten PDFs)
# --------------------------------------------------------------------------
def _num(v, lo, hi, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return min(max(v, lo), hi) if math.isfinite(v) else default


def _text(v):
    """Zeichenkette ohne einzelne Surrogate (kaputtes Unicode aus fremden PDFs) und ohne NUL."""
    return "".join(ch for ch in v if not (0xD800 <= ord(ch) <= 0xDFFF) and ch != "\x00")


def _color(v, allow_none=False):
    if v is None and allow_none:
        return None
    if isinstance(v, (list, tuple)) and len(v) == 3:
        return [_num(c, 0, 1, 0) for c in v]
    return None if allow_none else [0, 0, 0]


def clean_data(d):
    """Gibt bereinigte Daten zurück oder None, wenn sie ungültig sind."""
    if not isinstance(d, dict) or d.get("v") != 1 or d.get("kind") not in ("text", "formula", "image"):
        return None
    out = {"v": 1, "kind": d["kind"]}
    if d["kind"] == "image":
        r = d.get("prect")
        if not (isinstance(r, list) and len(r) == 4):
            return None
        out["prect"] = [_num(v, -1e5, 1e5, 0) for v in r]
        out["w"] = _num(d.get("w"), 1, 1e5, 100)
        out["h"] = _num(d.get("h"), 1, 1e5, 100)
        lbl = d.get("label")
        out["label"] = lbl if lbl in ("Bild", "Unterschrift") else "Bild"
        irot = int(_num(d.get("irot"), 0, 270, 0))
        out["irot"] = irot if irot in (0, 90, 180, 270) else 0
        return out
    if d["kind"] == "text":
        segs = d.get("segs")
        if not isinstance(segs, list) or len(segs) > MAX_SEGS:
            return None
        clean, total = [], 0
        for s in segs:
            if not (isinstance(s, list) and len(s) == 4 and isinstance(s[0], str)):
                return None
            total += len(s[0])
            if total > MAX_TEXT:
                return None
            clean.append([_text(s[0]), bool(s[1]), bool(s[2]), 1 if s[3] == 1 else (-1 if s[3] == -1 else 0)])
        out["segs"] = clean
    else:
        tex = d.get("tex")
        if not isinstance(tex, str) or len(tex) > fm.MAX_LEN:
            return None
        out["tex"] = _text(tex)
    font = d.get("font") if isinstance(d.get("font"), dict) else {}
    fam = font.get("family")
    path = font.get("path")
    out["font"] = {"family": fam if fam in ("sans", "serif", "mono") else "sans"}
    if isinstance(path, str) and len(path) < 1000:
        # nur installierte Schriften zulassen (keine beliebigen Pfade aus fremden PDFs)
        if path in _known_fonts():
            out["font"] = {"path": path, "name": _text(str(font.get("name", ""))[:200])}
            va = font.get("variants")
            if isinstance(va, dict):         # ab 2.1.0: Fett/Kursiv-Dateien derselben Schrift (auch nur installierte)
                va = {k: va[k] for k in ("b", "i", "bi") if isinstance(va.get(k), str) and va[k] in _known_fonts()}
                if va:
                    out["font"]["variants"] = va
    out["size"] = _num(d.get("size"), 2, 400, 12)
    out["color"] = _color(d.get("color"))
    out["align"] = int(_num(d.get("align"), 0, 2, 0))
    out["wrap"] = bool(d.get("wrap"))
    out["autofit"] = bool(d.get("autofit"))
    out["border"] = _color(d.get("border"), allow_none=True)
    out["border_width"] = _num(d.get("border_width"), 0.1, 20, 1)
    out["fill"] = _color(d.get("fill"), allow_none=True)
    r = d.get("prect")
    if not (isinstance(r, list) and len(r) == 4):
        return None
    out["prect"] = [_num(v, -1e5, 1e5, 0) for v in r]      # Lage in ungedrehten Seitenkoordinaten
    out["w"] = _num(d.get("w"), 1, 1e5, 100)
    out["h"] = _num(d.get("h"), 1, 1e5, 20)
    out["line_gap"] = _num(d.get("line_gap"), 0.8, 3.0, 1.25)
    tabs = d.get("tabs")
    if isinstance(tabs, list) and tabs and out["kind"] == "text":     # ab 2.1.0: eigene Tabstopps (pt)
        out["tabs"] = sorted({round(_num(t, 0.5, 1e4, 0.5), 2) for t in tabs[:te.MAX_TABS]})
    return out


def _load(doc, xref):
    try:
        t, v = doc.xref_get_key(xref, KEY)
    except Exception:
        return None
    if t != "string" or not v or len(v) > MAX_JSON:
        return None
    try:
        return clean_data(json.loads(v))
    except (ValueError, RecursionError):
        return None


# --------------------------------------------------------------------------
# Inhalt setzen
# --------------------------------------------------------------------------
PAD = 3.0


def _tabs(data, size):
    """Eigene Tabstopps – bei automatisch verkleinerter Schrift im gleichen Verhältnis mitverschoben."""
    tabs = data.get("tabs")
    if not tabs:
        return None
    f = size / max(data["size"], 0.1)
    return [t * f for t in tabs]


def build(data):
    """Layout des Inhalts: (items, inhalt_breite, inhalt_höhe, schriftgrösse)."""
    size = data["size"]
    if data["kind"] == "formula":
        items, w, h = fm.layout(data["tex"], data["font"], size)
        return items, w, h, size
    width = None
    if data["wrap"]:
        width = max(data["w"] - 2 * PAD - (data["border_width"] if data["border"] else 0), 5)
    items, w, h = te.layout_rich(data["segs"], data["font"], size, width, data["align"],
                                 data["line_gap"], _tabs(data, size))
    if data["wrap"] and data["autofit"]:
        inner_h = data["h"] - 2 * PAD - (data["border_width"] if data["border"] else 0)
        while size > 4 and h > inner_h:
            size = round(size - 0.5, 1)
            items, w, h = te.layout_rich(data["segs"], data["font"], size, width, data["align"],
                                         data["line_gap"], _tabs(data, size))
    return items, (width if width else w), h, size


def box_size(data):
    """Grösse des Feldes in Ansichtskoordinaten (w, h) und tatsächliche Schriftgrösse."""
    if data["kind"] == "image":
        return data["w"], data["h"], 0, []
    items, w, h, size = build(data)
    bw = data["border_width"] if data["border"] else 0
    if data["wrap"]:
        return data["w"], max(data["h"], h + 2 * (PAD + bw)), size, items
    return w + 2 * (PAD + bw), h + 2 * (PAD + bw), size, items


# --------------------------------------------------------------------------
# Begrenztes Lesen von Inhaltsströmen (ab 2.0.2, Befund F05/O5)
# --------------------------------------------------------------------------
def stream(doc, xref, budget=None):
    """
    Datenstrom eines Objekts, begrenzt entpackt über die eigene Decoderkette (pdfstreams) – höchstens
    limits.MAX_STREAM_DECODE bzw. das verbleibende Budget. Abgeschnittene Daten werden wie von der Engine
    verwendet (sie stellt dieselben Bytes dar). Zu gross oder nicht sicher entpackbar -> SecurityError
    (die ändernde Operation im Dienst wird dann vollständig zurückgenommen).
    """
    limit = limits.MAX_STREAM_DECODE if budget is None else max(0, min(limits.MAX_STREAM_DECODE, budget))
    try:
        data, _problems = pdfstreams.decode_xref(doc, xref, limit)
    except pdfstreams.LimitExceeded:
        raise SecurityError("Ein Inhaltsstrom der Seite ist entpackt zu gross (über %d MB)."
                            % (limits.MAX_STREAM_DECODE // limits.MB))
    except pdfstreams.StreamError as ex:
        raise SecurityError("Ein Inhaltsstrom der Seite kann nicht sicher gelesen werden (%s)." % ex)
    return data


def page_content(doc, page):
    """Alle Inhaltsströme einer Seite (Ersatz für page.read_contents()), zusammen höchstens
    limits.MAX_STREAM_DECODE entpackt. Die Ströme werden mit Zeilenumbruch getrennt (kein Verschmelzen von
    Operatoren über Stromgrenzen hinweg); Positionen dienen nur dem Vergleich innerhalb dieser Zeichenkette."""
    parts, left = [], limits.MAX_STREAM_DECODE
    for c in page.get_contents():
        b = stream(doc, c, left)
        left -= len(b)
        parts.append(b)
    return b"\n".join(parts)


# --------------------------------------------------------------------------
# Hilfsfunktionen für Seiten-Ressourcen
# --------------------------------------------------------------------------
def _resources_target(doc, page_xref):
    """(xref, präfix) zum Setzen eines Eintrags im Ressourcen-Wörterbuch der Seite."""
    t, v = doc.xref_get_key(page_xref, "Resources")
    if t == "xref":
        return int(v.split()[0]), ""
    return page_xref, "Resources/"


def _add_xobject(doc, page, name, xref):
    tx, prefix = _resources_target(doc, page.xref)
    doc.xref_set_key(tx, prefix + "XObject/" + name, "%d 0 R" % xref)


def _drop_resource(doc, pno, name):
    """Entfernt den Verweis auf ein Feld aus den Ressourcen der Seite – ausser eine andere Seite
    mit denselben (geteilten) Ressourcen zeigt das Feld noch an."""
    page = doc[pno]
    tx, prefix = _resources_target(doc, page.xref)
    if prefix == "":
        for i in range(doc.page_count):
            if i == pno:
                continue
            q = doc[i]
            t, v = doc.xref_get_key(q.xref, "Resources")
            if t == "xref" and int(v.split()[0]) == tx and _invoked(page_content(doc, q), name):
                return
    doc.xref_set_key(tx, prefix + "XObject/" + name, "null")


def _append_content(doc, page, data):
    c = doc.get_new_xref()
    doc.update_object(c, "<<>>")
    doc.update_stream(c, data)
    conts = page.get_contents()
    doc.xref_set_key(page.xref, "Contents", "[%s]" % " ".join("%d 0 R" % k for k in conts + [c]))


def _prepend_content(doc, page, data):
    c = doc.get_new_xref()
    doc.update_object(c, "<<>>")
    doc.update_stream(c, data)
    conts = page.get_contents()
    doc.xref_set_key(page.xref, "Contents", "[%s]" % " ".join("%d 0 R" % k for k in [c] + conts))


def _invoked(content, name):
    return re.search(rb"/" + re.escape(name.encode()) + rb"\s+Do\b", content) is not None


# --------------------------------------------------------------------------
# Öffentliche Funktionen
# --------------------------------------------------------------------------
def create(doc, pno, top_left_view, data):
    """
    Setzt ein Textfeld auf Seite pno. top_left_view = obere linke Ecke in Ansichtskoordinaten.
    Gibt den Namen des Feldes zurück. Achtung: Page-Objekte von doc werden ungültig.
    """
    data = clean_data(dict(data, prect=[0, 0, 0, 0]))
    if data is None:
        raise ValueError("Ungültige Textfeld-Daten.")
    w, h, size, items = box_size(data)
    tl = fz.Point(top_left_view)
    vrect = fz.Rect(tl.x, tl.y, tl.x + w, tl.y + h)
    data["w"], data["h"] = w, h
    page = doc[pno]
    pr = te.view_rect_to_page(page, vrect)
    data["prect"] = [pr.x0, pr.y0, pr.x1, pr.y1]
    mb, cb, rot = fz.Rect(page.mediabox), fz.Rect(page.cropbox), page.rotation
    # Inhalt auf einer Hilfsseite gleicher Geometrie erzeugen (gleiche Koordinaten wie die Zielseite)
    tmp = doc.new_page(-1, width=mb.width, height=mb.height)
    try:
        tmp.set_mediabox(mb)
        tmp.set_cropbox(cb)
        tmp.set_rotation(rot)
        bw = data["border_width"] if data["border"] else 0
        if data["border"] or data["fill"]:
            tmp.draw_rect(te.view_rect_to_page(tmp, vrect), color=data["border"], fill=data["fill"],
                          width=bw)
        off = PAD + bw
        te.render_items(tmp, vrect.tl + (off, off), items, data["font"], tuple(data["color"]))
        content = page_content(doc, tmp)
        t, v = doc.xref_get_key(tmp.xref, "Resources")
        res = v if t in ("xref", "dict") else "<<>>"
    finally:
        doc.delete_page(doc.page_count - 1)
    return _finish(doc, pno, mb, content, res, data)


def _finish(doc, pno, mb, content, res, data, where="front", at_name=None):
    """Legt das Formularobjekt an und zeichnet es auf der Seite (standardmässig zuoberst)."""
    name = NAME_PREFIX + uuid.uuid4().hex[:12]
    x = doc.get_new_xref()
    doc.update_object(x, "<< /Type /XObject /Subtype /Form /BBox [%g %g %g %g] /Matrix [1 0 0 1 0 0] "
                         "/Resources %s >>" % (mb.x0, mb.y0, mb.x1, mb.y1, res))
    doc.update_stream(x, content)
    doc.xref_set_key(x, KEY, fz.get_pdf_str(json.dumps(data, ensure_ascii=False)))
    page = doc[pno]
    _add_xobject(doc, page, name, x)
    inv = b"q /" + name.encode() + b" Do Q"
    if where == "replace" and at_name and _replace_invocation(doc, page, at_name, inv):
        _drop_resource(doc, pno, at_name)
    elif where == "back":
        _prepend_content(doc, page, inv)
    else:
        _append_content(doc, page, inv)
    return name


def create_image(doc, pno, vrect, png=None, img_xref=0, label="Bild", irot=None, replace=None):
    """
    Setzt ein Bild als verschiebbares Objekt in den Seiteninhalt (damit es vor oder hinter Text liegen
    kann). vrect in Ansichtskoordinaten. png = Bilddaten oder img_xref = vorhandenes Bild wiederverwenden.
    irot: Drehung beim Einsetzen (Standard: Seitendrehung -> Bild steht in der Ansicht aufrecht).
    replace: Name eines Objekts, dessen Stelle in der Zeichenreihenfolge übernommen wird.
    Gibt den Namen zurück. Achtung: Page-Objekte von doc werden ungültig.
    """
    page = doc[pno]
    vrect = fz.Rect(vrect).normalize()
    rot = page.rotation
    irot = rot if irot is None else irot
    pr = te.view_rect_to_page(page, vrect)
    data = clean_data({"v": 1, "kind": "image", "label": label, "irot": irot, "w": vrect.width,
                       "h": vrect.height, "prect": [pr.x0, pr.y0, pr.x1, pr.y1]})
    mb, cb = fz.Rect(page.mediabox), fz.Rect(page.cropbox)
    tmp = doc.new_page(-1, width=mb.width, height=mb.height)
    try:
        tmp.set_mediabox(mb)
        tmp.set_cropbox(cb)
        tmp.set_rotation(rot)
        if img_xref:
            tmp.insert_image(pr, xref=img_xref, keep_proportion=False, rotate=irot)
        else:
            tmp.insert_image(pr, stream=png, keep_proportion=False, rotate=irot)
        content = page_content(doc, tmp)
        t, v = doc.xref_get_key(tmp.xref, "Resources")
        res = v if t in ("xref", "dict") else "<<>>"
    finally:
        doc.delete_page(doc.page_count - 1)
    return _finish(doc, pno, mb, content, res, data, where="replace" if replace else "front", at_name=replace)


def image_xref(doc, form_xref):
    """Bild (xref) in einem Formularobjekt bzw. Anmerkungs-Erscheinungsbild – oder 0."""
    try:
        t, v = doc.xref_get_key(form_xref, "Resources/XObject")
        if t == "null":
            t0, v0 = doc.xref_get_key(form_xref, "Resources")
            if t0 == "xref":
                t, v = doc.xref_get_key(int(v0.split()[0]), "XObject")
        if t == "xref":
            v = doc.xref_object(int(v.split()[0]))
        for m in re.finditer(r"(\d+) 0 R", v or ""):
            x = int(m.group(1))
            if doc.xref_get_key(x, "Subtype")[1] == "/Image":
                return x
    except Exception:
        pass
    return 0


def resize_image(doc, pno, name, vrect):
    """Bild-Objekt in neuer Grösse/Lage neu setzen (gleiches Bild, gleiche Ebene). Gibt den neuen Namen zurück."""
    box = next((b for b in list_boxes(doc, pno) if b.name == name and b.data["kind"] == "image"), None)
    if box is None:
        return None
    x = image_xref(doc, box.xref)
    if not x:
        return None
    return create_image(doc, pno, vrect, img_xref=x, label=box.data["label"], irot=box.data["irot"],
                        replace=name)


def annot_to_image(doc, pno, annot_xref):
    """Bild-Anmerkung (Bild/Unterschrift aus älteren Versionen) in ein Bild-Objekt umwandeln. -> Name/None."""
    page = doc[pno]
    a = next((x for x in page.annots() if x.xref == annot_xref), None)
    if a is None:
        return None
    t, v = doc.xref_get_key(a.xref, "AP/N")
    if t != "xref":
        return None
    x = image_xref(doc, int(v.split()[0]))
    if not x:
        return None
    rect = fz.Rect(a.rect)
    content = (a.info or {}).get("content", "")
    label = "Unterschrift" if content == "Unterschrift" else "Bild"
    vrect = te.page_rect_to_view(page, rect)
    page.delete_annot(a)
    # Anmerkungs-Bilder wurden schon passend zur Seitendrehung gedreht gespeichert -> irot 0
    return create_image(doc, pno, vrect, img_xref=x, label=label, irot=0)


def _matrix(doc, xref):
    try:
        t, v = doc.xref_get_key(xref, "Matrix")
        vals = [float(n) for n in v.strip("[]").split()]
        return vals if len(vals) == 6 else [1, 0, 0, 1, 0, 0]
    except Exception:
        return [1, 0, 0, 1, 0, 0]


def list_boxes(doc, pno):
    """Alle Textfelder der Seite mit aktueller Lage (ungedrehte Seitenkoordinaten)."""
    page = doc[pno]
    try:
        content = page_content(doc, page)
        xobjs = page.get_xobjects()
    except Exception:
        return []
    out = []
    for xref, name, invoker, _bbox in xobjs:
        # Hinweis: Der Name kann sich ändern (z. B. benennt Schwärzen/Text-Bearbeiten das Objekt in
        # «Fm1» um). Erkannt wird ein Feld darum an seinen (geprüften) Daten, nicht am Namen.
        if invoker != 0 or not _invoked(content, name):
            continue
        data = _load(doc, xref)
        if data is None:
            continue
        m = _matrix(doc, xref)
        base = fz.Rect(data["prect"])
        out.append(Box(name, xref, base + (m[4], -m[5], m[4], -m[5]), data))
    # in Zeichenreihenfolge (unten -> oben)
    out.sort(key=lambda b: _position(content, b.name))
    return out


def _position(content, name):
    m = re.search(rb"/" + re.escape(name.encode()) + rb"\s+Do\b", content)
    return m.start() if m else -1


def _patterns(name):
    n = re.escape(name.encode())
    return re.compile(rb"q\s*/" + n + rb"\s+Do\s*Q"), re.compile(rb"/" + n + rb"\s+Do\b")


def _cut(doc, page, name):
    """Aufruf des Objekts aus dem Seiteninhalt entfernen (Ressource bleibt)."""
    full, single = _patterns(name)
    for c in page.get_contents():
        b = stream(doc, c)
        nb, n = full.subn(b" ", b, count=1)
        if not n:
            nb, n = single.subn(b" ", b, count=1)
        if n:
            doc.update_stream(c, nb)
            return True
    return False


def _insert_near(doc, page, ref_name, inv, after):
    """inv direkt vor/nach dem Aufruf von ref_name einfügen."""
    full, single = _patterns(ref_name)
    for c in page.get_contents():
        b = stream(doc, c)
        m = full.search(b) or single.search(b)
        if m:
            i = m.end() if after else m.start()
            doc.update_stream(c, b[:i] + b" " + inv + b" " + b[i:])
            return True
    return False


def _replace_invocation(doc, page, old, inv):
    full, single = _patterns(old)
    for c in page.get_contents():
        b = stream(doc, c)
        nb, n = full.subn(lambda _m: inv, b, count=1)
        if not n:
            nb, n = single.subn(lambda _m: inv, b, count=1)
        if n:
            doc.update_stream(c, nb)
            return True
    return False


def restack(doc, pno, name, where):
    """
    Zeichenreihenfolge ändern:
      'front'    = ganz nach vorne (über allem Seiteninhalt)
      'forward'  = eine Ebene nach vorne (über das nächste Objekt)
      'backward' = eine Ebene nach hinten (unter das vorherige Objekt)
      'back'     = ganz nach hinten (hinter den Text und alle Grafiken der Seite)
    Gibt True zurück, wenn sich etwas geändert hat.
    """
    page = doc[pno]
    names = [b.name for b in list_boxes(doc, pno)]
    if name not in names:
        return False
    i = names.index(name)
    inv = b"q /" + name.encode() + b" Do Q"
    if where == "forward" and i == len(names) - 1:
        where = "front"
    if where == "backward" and i == 0:
        where = "back"
    if not _cut(doc, page, name):
        return False
    page = doc[pno]
    if where == "front":
        _append_content(doc, page, inv)
    elif where == "back":
        _prepend_content(doc, page, inv)
    elif where == "forward":
        _insert_near(doc, page, names[i + 1], inv, after=True)
    else:
        _insert_near(doc, page, names[i - 1], inv, after=False)
    return True


def box_at(doc, pno, pt):
    hit = None
    for b in list_boxes(doc, pno):
        if b.rect.contains(pt):
            hit = b              # das zuletzt gezeichnete (oberste) Feld gewinnt
    return hit


def move(doc, pno, name, dx_view, dy_view):
    """Verschiebt ein Feld um (dx, dy) in Ansichtskoordinaten. Nur auf dieser Seite (Kopie des Objekts)."""
    page = doc[pno]
    box = next((b for b in list_boxes(doc, pno) if b.name == name), None)
    if box is None:
        return False
    m = page.derotation_matrix
    d = fz.Point(dx_view, dy_view) * fz.Matrix(m.a, m.b, m.c, m.d, 0, 0)
    cur = _matrix(doc, box.xref)
    cur[4] += d.x
    cur[5] -= d.y                       # PDF-Koordinaten zeigen nach oben
    # eigene Kopie für diese Seite (falls das Objekt z. B. nach «Seite duplizieren» geteilt ist)
    newx = doc.get_new_xref()
    doc.update_object(newx, doc.xref_object(box.xref, compressed=False))
    doc.update_stream(newx, stream(doc, box.xref))
    doc.xref_set_key(newx, "Matrix", "[%s]" % " ".join("%g" % v for v in cur))
    new_name = NAME_PREFIX + uuid.uuid4().hex[:12]
    page = doc[pno]
    _add_xobject(doc, page, new_name, newx)
    ok = _rename_invocation(doc, doc[pno], name, new_name)
    if ok:
        _drop_resource(doc, pno, name)
    return new_name if ok else False          # neuer Name (für die Auswahl) bzw. False


def _rename_invocation(doc, page, old, new):
    pat = re.compile(rb"/" + re.escape(old.encode()) + rb"(\s+Do\b)")
    for c in page.get_contents():
        b = stream(doc, c)
        nb, n = pat.subn(b"/" + new.encode() + rb"\1", b)
        if n:
            doc.update_stream(c, nb)
            return True
    return False


def remove(doc, pno, name):
    """Entfernt die Darstellung des Feldes von dieser Seite."""
    page = doc[pno]
    full = re.compile(rb"q\s*/" + re.escape(name.encode()) + rb"\s+Do\s*Q")
    single = re.compile(rb"/" + re.escape(name.encode()) + rb"\s+Do\b")
    for c in page.get_contents():
        b = stream(doc, c)
        nb, n = full.subn(b" ", b)
        if not n:
            nb, n = single.subn(b" ", b)
        if n:
            doc.update_stream(c, nb)
            if not _invoked(page_content(doc, page), name):
                _drop_resource(doc, pno, name)
            return True
    return False


def strip_data(doc, pno, rects=None):
    """
    Entfernt die gespeicherten Bearbeitungsdaten von Feldern (der Inhalt bleibt sichtbar,
    ist aber nicht mehr als Textfeld bearbeitbar). Mit rects nur Felder, die diese berühren.
    Wichtig beim Schwärzen: sonst stünde der Originaltext noch in den Daten.
    """
    n = 0
    for b in list_boxes(doc, pno):
        if rects is None or any(not (b.rect & fz.Rect(r)).is_empty for r in rects):
            doc.xref_set_key(b.xref, KEY, "null")
            n += 1
    return n


def all_data_xrefs(doc):
    """Alle Objekte mit Textfeld-Daten (auch nicht mehr angezeigte) – für die Bereinigung."""
    out = []
    for x in range(1, doc.xref_length()):
        try:
            if doc.xref_get_key(x, KEY)[0] == "string":
                out.append(x)
        except Exception:
            pass
    return out


def data_text(doc, xref):
    """
    Inhalt der gespeicherten Daten für die Suche nach geschwärzten Begriffen: der Text bzw. die Formel
    (nicht die Namen der Einstellungen – sonst wäre z. B. «Text» immer ein Fund). Lassen sich die Daten
    nicht lesen, wird vorsichtshalber der ganze Rohtext durchsucht.
    """
    try:
        t, v = doc.xref_get_key(xref, KEY)
        if t != "string" or not v:
            return ""
    except Exception:
        return ""
    try:
        d = json.loads(v)
        if not isinstance(d, dict):
            return v
        parts = [s[0] for s in d.get("segs") or [] if isinstance(s, list) and s and isinstance(s[0], str)]
        for k in ("tex", "label"):
            if isinstance(d.get(k), str):
                parts.append(d[k])
        font = d.get("font")
        if isinstance(font, dict) and isinstance(font.get("name"), str):
            parts.append(font["name"])
        return "\n".join(parts)
    except (ValueError, RecursionError):
        return v
