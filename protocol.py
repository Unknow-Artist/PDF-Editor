# -*- coding: utf-8 -*-
"""
Feste Nachrichtenformate zwischen Oberfläche und PDF-Dienst (ab 2.0).

Jede Operation hat:
  req      – Schema der Anfrage-Argumente (prüft der Dienst)
  resp     – Schema des Ergebnisses (prüft die Oberfläche)
  pin      – höchste Grösse des Binärteils der Anfrage (0 = keiner erlaubt)
  pout     – höchste Grösse des Binärteils der Antwort (0 = keiner erlaubt)
  timeout  – Zeitlimit in Sekunden; danach beendet die Oberfläche den Dienst (Job-Objekt) und startet ihn neu
  mutating – ändert das Dokument: der Dienst arbeitet transaktional (bei Fehler Rückkehr zum vorherigen
             Stand) und liefert den neuen Stand als Binärteil (Wiederherstellungspunkt der Oberfläche)

Es gibt nur diese Operationen. Unbekannte Operationen, unbekannte Schlüssel, falsche Typen, zu lange Werte und
zu grosse Binärteile werden abgelehnt (fail-closed). Der Dienst sendet nie Anfragen an die Oberfläche; die
Oberfläche führt keine Inhalte aus Antworten aus (nur Daten: Zahlen, Texte, Bildpunkte, PDF-Bytes).
"""
from ipc import (Bool, COLOR, Dict, Enum, Int, List, MATRIX, Num, Opt, OneOf, PNO, POINT, RECT, SHORT, Str, TEXT,
                 Tuple, XREF)

from limits import (MAX_FILE_BYTES, MAX_DOC_BYTES, MAX_PAGES, MAX_RENDER_PIXELS, MAX_IMAGE_BYTES,  # noqa: E402
                    MAX_IMAGE_PIXELS, MAX_FONT_BYTES, MAX_TERM)            # zentrale Grenzen (ab 2.0.1)

NAME = Str(127, min_len=1, pattern=r"[\x21-\x7e]{1,127}")             # Objektname (Textfeld)
HEX64 = Str(128, min_len=8, pattern=r"[0-9a-f]{8,128}")
TERM = Str(MAX_TERM, min_len=1)
TERMS = List(TERM, 100_000)
SEG = Tuple(Str(50_000), Bool(), Bool(), Int(-1, 1))
FONTVARIANTS = Dict(optional={"b": Str(1000, min_len=1), "i": Str(1000, min_len=1), "bi": Str(1000, min_len=1)})
FONTSPEC = Dict(optional={"family": Enum("sans", "serif", "mono"), "path": Str(1000, min_len=1),
                          "name": Str(200), "bold": Bool(), "italic": Bool(), "variants": FONTVARIANTS})
LINE_RESULT = {"done": Bool(), "reason": Enum("", "lines", "font", "chars", "space", "layout"), "chars": Str(200),
               "font": Str(300), "bold": Bool(), "italic": Bool(),           # «Text bearbeiten»
               "wrapped": Bool(), "size": Num(0, 1000)}
TABS = List(Num(0, 1e4), 64, min_len=0)                                  # eigene Tabstopps (ab 2.1.0)
BOXDATA = Dict(required={"v": Enum(1), "kind": Enum("text", "formula", "image")},
               optional={"segs": List(SEG, 5000), "tex": Str(2000), "font": FONTSPEC, "size": Num(0, 1000),
                         "color": COLOR, "align": Int(0, 2), "wrap": Bool(), "autofit": Bool(),
                         "border": Opt(COLOR), "border_width": Num(0, 100), "fill": Opt(COLOR), "prect": RECT,
                         "w": Num(0, 1e6), "h": Num(0, 1e6), "line_gap": Num(0, 10), "tabs": TABS,
                         "label": Enum("Bild", "Unterschrift"), "irot": Enum(0, 90, 180, 270)})
PAGE = Dict(required={"rect": RECT, "rotation": Enum(0, 90, 180, 270), "rot": MATRIX, "derot": MATRIX,
                      "xref": XREF})
PAGES = List(PAGE, MAX_PAGES, min_len=0)
DOCSTATE = Dict(required={"page_count": Int(0, MAX_PAGES), "changed": List(PNO, MAX_PAGES),
                          "structure": Bool()},
                optional={"pages": PAGES})
WORD = Tuple(Num(-1e6, 1e6), Num(-1e6, 1e6), Num(-1e6, 1e6), Num(-1e6, 1e6), Str(2000),
             Int(0, 10_000_000), Int(0, 10_000_000), Int(0, 10_000_000))
BLOCKINFO = Dict(required={"segs": List(SEG, 10_000), "size": Num(0, 1000), "font": Str(300),
                           "color": COLOR, "line_gap": Num(0, 10)},
                 optional={"tabs": TABS, "hint": Enum("rotated", "justified", "encoding")})
BLOCK = Dict(required={"rect": RECT, "span_rects": List(RECT, 50_000), "n_lines": Int(0, 1_000_000),
                       "info": BLOCKINFO})
OBJ = Dict(required={"kind": Enum("box", "img"), "key": OneOf(NAME, XREF), "rect": RECT},
           optional={"data": BOXDATA})
ANNOT = Dict(required={"xref": XREF, "type": Int(-1, 64), "type_name": SHORT, "rect": RECT, "content": TEXT,
                       "title": SHORT, "subject": SHORT})
WIDGET = Dict(required={"xref": XREF, "rect": RECT, "name": Str(2000), "label": Str(2000),
                        "type": Int(-1, 16), "value": Str(1_000_000), "checked": Bool(), "multiline": Bool(),
                        "choices": List(Str(2000), 5000)})
CHAR = Tuple(Tuple(Int(0, 10_000_000), Int(0, 10_000_000), Int(0, 10_000_000), Int(0, 10_000_000)),
             Str(8), RECT, POINT)
TOC_ENTRY = Tuple(Int(1, 1000), Str(4000), Int(-1, 1_000_000))
REGION_XREF = Tuple(XREF, RECT)
REGION_PNO = Tuple(PNO, RECT)
FOUND = List(Tuple(Str(4000), List(Tuple(Str(500), Int(0, 10 ** 12)), 1000)), 100_000)   # [(begriff, [(ort, n)])]
UNCHECKED = List(Str(4000), 100_000)
ACTIVE = List(Tuple(Str(500), Int(0, 10 ** 9)), 1000)
SANDBOX = Dict(required={"platform": Str(40), "level": Enum("windows-appcontainer", "linux-namespaces-seccomp",
                                                              "linux-namespaces-seccomp-ohne-cgroup"),
                         "checks": List(Tuple(Str(200), Bool(), Str(500)), 200)},
               optional={"pid": Int(0, 2 ** 32)})
CLEAN_OPTS = Dict(optional={k: Bool() for k in ("metadata", "javascript", "embedded", "thumbnails", "links",
                                                 "hidden_text")})
RGB_IMAGE = Dict(required={"w": Int(1, 100_000), "h": Int(1, 100_000), "stride": Int(1, 10 ** 7)})
EMPTY = Dict()


class Op:
    __slots__ = ("name", "req", "resp", "pin", "pout", "timeout", "mutating")

    def __init__(self, name, req=EMPTY, resp=EMPTY, pin=0, pout=0, timeout=30, mutating=False):
        self.name, self.req, self.resp = name, req, resp
        self.pin, self.pout, self.timeout, self.mutating = pin, pout, timeout, mutating


def _mut(name, req, resp=None, pin=0, timeout=60):
    """Ändernde Operation: Ergebnis enthält immer «doc» (Seitenzahl, geänderte Seiten, ggf. Geometrie)."""
    r = dict(resp.required) if resp else {}
    o = dict(resp.optional) if resp else {}
    r["doc"] = DOCSTATE
    return Op(name, req, Dict(r, o), pin=pin, pout=MAX_DOC_BYTES, timeout=timeout, mutating=True)


_OPS = [
    # --- Verbindung ---
    Op("hello", Dict({"nonce": HEX64, "version": Int(0, 1000), "canary": Str(4000, min_len=1)}),
       Dict({"nonce": HEX64, "version": Int(0, 1000), "sandbox": SANDBOX, "engine": Dict(
           {"pymupdf": SHORT, "mupdf": SHORT, "js_compiled": Bool(), "signing_blocked": Int(0, 100000),
            "redaction_position_ok": Bool(), "rotated_text_ok": Bool()})}),
       timeout=60),
    Op("font_catalog", Dict({"paths": List(Str(1000, min_len=1), 50_000)}), EMPTY),
    Op("font_register", Dict({"path": Str(1000, min_len=1)}), EMPTY, pin=MAX_FONT_BYTES),
    Op("shutdown"),
    # --- Dokument ---
    _mut("new_document", Dict({"width": Num(1, 14400), "height": Num(1, 14400)})),
    Op("open", Dict({"password": Opt(Str(1024))}, {"extended": Bool()}),
       Dict({"status": Enum("ok", "password", "confirm")},
            {"reason": Str(1000), "doc": DOCSTATE, "repaired": Bool(), "active": ACTIVE, "pages_checked": Int(0, MAX_PAGES),
             "embedded": Int(0, 100_000)}),
       pin=MAX_FILE_BYTES, pout=MAX_DOC_BYTES, timeout=300),
    Op("load_state", EMPTY, Dict({"doc": DOCSTATE}), pin=MAX_DOC_BYTES, timeout=120),
    Op("get_state", EMPTY, EMPTY, pout=MAX_DOC_BYTES, timeout=120),
    Op("export", Dict({"garbage": Int(0, 4), "deflate": Bool(), "clean": Bool()},
                      {"deflate_images": Bool(), "deflate_fonts": Bool(), "subset": Bool(),
                       "images": Dict({"dpi_threshold": Int(36, 1200), "dpi_target": Int(36, 1200),
                                       "quality": Int(10, 100)}),
                       "encryption": Dict({"user_pw": Str(1024), "owner_pw": Str(1024)},
                                          {"allow_print": Bool(), "allow_copy": Bool(), "allow_edit": Bool()}),
                       "pages": List(PNO, MAX_PAGES, min_len=1)}),
       Dict({"page_count": Int(0, MAX_PAGES), "notes": List(Str(500), 20), "size": Int(0, MAX_DOC_BYTES)}),
       pout=MAX_DOC_BYTES, timeout=600),
    Op("verify_saved", Dict({"password": Opt(Str(1024)), "expected_pages": Int(1, MAX_PAGES),
                             "redaction": Bool(), "regions": List(REGION_PNO, 1_000_000),
                             "full_terms": TERMS, "hidden_terms": TERMS, "digests": List(HEX64, 1_000_000)},
                            {"clean": CLEAN_OPTS}),
       Dict({"pages": Int(0, MAX_PAGES), "found": FOUND, "unchecked": UNCHECKED, "problems": List(Str(2000), 1000),
             "clean_left": List(Str(2000), 100)}),
       pin=MAX_DOC_BYTES, timeout=900),
    # --- Lesen ---
    Op("render", Dict({"pno": PNO, "scale": Num(0.0001, 100), "annots": Bool(), "invert": Bool(),
                       "max_pixels": Int(1, MAX_RENDER_PIXELS)}),
       Dict({"w": Int(0, 100_000), "h": Int(0, 100_000), "stride": Int(0, 10 ** 7), "scale": Num(0, 100)}),
       pout=3 * MAX_RENDER_PIXELS + 64, timeout=60),
    Op("preview_line", Dict({"pno": PNO, "rect": RECT, "old": Str(60_000), "new": Str(60_000),
                             "scale": Num(0.0001, 100), "invert": Bool(), "max_pixels": Int(1, MAX_RENDER_PIXELS)},
                            {"sub": FONTSPEC, "shrink": Bool()}),
       Dict(dict(LINE_RESULT, w=Int(0, 100_000), h=Int(0, 100_000), stride=Int(0, 10 ** 7), scale=Num(0, 100))),
       pout=3 * MAX_RENDER_PIXELS + 64, timeout=60),
    Op("export_png", Dict({"pno": PNO, "dpi": Int(36, 600)}), Dict({"reduced": Bool()}),
       pout=3 * MAX_RENDER_PIXELS + 10_000_000, timeout=120),
    Op("page_info", Dict({"pno": PNO}),
       Dict({"words": List(WORD, 500_000), "blocks": List(BLOCK, 50_000), "objects": List(OBJ, 50_000),
             "annots": List(ANNOT, 50_000), "widgets": List(WIDGET, 50_000), "marks": List(RECT, 50_000),
             "text_head": Str(200)},
            optional={"text_status": Enum("ok", "partial", "limit", "error"), "tilted": List(RECT, 5000)}),   # ab 2.1.2
       timeout=60),
    Op("chars", Dict({"pno": PNO}), Dict({"chars": List(CHAR, 1_000_000)}), timeout=60),
    Op("marks", Dict({"pages": List(PNO, MAX_PAGES)}), Dict({"marks": List(Tuple(PNO, List(RECT, 50_000)), MAX_PAGES)}),
       timeout=120),
    Op("search", Dict({"term": Str(500, min_len=1)}),
       Dict({"hits": List(REGION_PNO, 200_000), "truncated": Bool()}), timeout=300),
    Op("toc", EMPTY, Dict({"toc": List(TOC_ENTRY, 100_000)})),
    Op("comments", EMPTY, Dict({"items": List(Dict({"pno": PNO, "xref": XREF, "rect": RECT, "type": Int(-1, 64),
                                                     "type_name": SHORT, "who": SHORT, "content": Str(2000)}),
                                                3000)}), timeout=120),
    Op("field_names", EMPTY, Dict({"names": List(Str(2000), 200_000)}), timeout=60),
    Op("active_content", EMPTY, Dict({"active": ACTIVE}), timeout=120),
    Op("text_redaction_rects", Dict({"pno": PNO, "keys": List(Tuple(Int(0, 10 ** 7), Int(0, 10 ** 7),
                                                                     Int(0, 10 ** 7), Int(0, 10 ** 7)), 1_000_000)}),
       Dict({"rects": List(RECT, 100_000)}), timeout=120),
    Op("box_info", Dict({"data": BOXDATA}), Dict({"w": Num(0, 1e7), "h": Num(0, 1e7), "size": Num(0, 1000)})),
    Op("audit", Dict({"regions": List(REGION_XREF, 1_000_000), "full_terms": TERMS, "hidden_terms": TERMS},
                     {"digests": List(HEX64, 1_000_000)}),
       Dict({"found": FOUND, "unchecked": UNCHECKED}), timeout=900),
    # --- Schriften, Formeln, Bilder ---
    Op("font_missing", Dict({"spec": FONTSPEC, "text": Str(60_000)}), Dict({"missing": List(Str(8), 5000)})),
    Op("formula_render", Dict({"tex": Str(2000), "spec": FONTSPEC, "size": Num(1, 400), "color": COLOR,
                               "zoom": Num(0.5, 4)}),
       Dict({"ok": Bool(), "error": Str(2000), "w": Int(0, 20_000), "h": Int(0, 20_000), "stride": Int(0, 10 ** 6)}),
       pout=3 * 8_000_000),
    Op("image_import", EMPTY, Dict({"format": Enum("png", "jpeg", "bmp", "gif", "tiff"), "w": Int(1, 100_000),
                                    "h": Int(1, 100_000)}), pin=MAX_IMAGE_BYTES, pout=4 * MAX_IMAGE_PIXELS + 10_000_000,
       timeout=120),
    Op("image_from_raw", Dict({"w": Int(1, 100_000), "h": Int(1, 100_000)}), Dict({"w": Int(1, 100_000),
                                                                                  "h": Int(1, 100_000)}),
       pin=4 * MAX_IMAGE_PIXELS, pout=4 * MAX_IMAGE_PIXELS + 10_000_000, timeout=120),
    Op("image_preview", Dict({"max_w": Int(1, 4000), "max_h": Int(1, 4000)}),
       Dict({"w": Int(1, 4000), "h": Int(1, 4000)}), pin=MAX_IMAGE_BYTES, pout=4 * 4000 * 4000, timeout=60),
    # --- Ändern: Seiten ---
    _mut("insert_blank", Dict({"at": Int(0, MAX_PAGES), "width": Num(1, 14400), "height": Num(1, 14400)}),
         Dict({"select": List(PNO, MAX_PAGES)})),
    _mut("insert_pdf", Dict({"at": Int(0, MAX_PAGES), "password": Opt(Str(1024))}, {"extended": Bool()}),
         Dict({"status": Enum("ok", "password", "confirm"), "select": List(PNO, MAX_PAGES),
               "inserted": Int(0, MAX_PAGES)}, {"reason": Str(1000)}),
         pin=MAX_FILE_BYTES, timeout=300),
    _mut("insert_images", Dict({"at": Int(0, MAX_PAGES), "sizes": List(Int(1, MAX_IMAGE_BYTES), 1000, min_len=1)}),
         Dict({"select": List(PNO, MAX_PAGES)}), pin=MAX_FILE_BYTES, timeout=300),
    _mut("select_pages", Dict({"order": List(PNO, MAX_PAGES, min_len=1), "select": List(PNO, MAX_PAGES)}),
         Dict({"select": List(PNO, MAX_PAGES)})),
    _mut("rotate_pages", Dict({"pages": List(PNO, MAX_PAGES, min_len=1), "angle": Enum(-90, 90, 180)}),
         Dict({"select": List(PNO, MAX_PAGES)})),
    _mut("duplicate_pages", Dict({"pages": List(PNO, MAX_PAGES, min_len=1)}), Dict({"select": List(PNO, MAX_PAGES)})),
    _mut("set_toc", Dict({"toc": List(TOC_ENTRY, 100_000)})),
    # --- Ändern: Anmerkungen, Formulare ---
    _mut("add_markup", Dict({"pno": PNO, "kind": Enum("highlight", "underline", "strikeout"),
                             "quads": List(RECT, 100_000, min_len=1), "color": COLOR}, {"separate": Bool()})),
    _mut("add_note", Dict({"pno": PNO, "point": POINT, "text": Str(100_000)})),
    _mut("add_ink", Dict({"pno": PNO, "points": List(POINT, 200_000, min_len=2), "color": COLOR,
                          "width": Num(0.1, 100), "highlighter": Bool()})),
    _mut("add_line", Dict({"pno": PNO, "a": POINT, "b": POINT, "arrow": Bool(), "color": COLOR,
                           "width": Num(0.1, 100)})),
    _mut("add_shape", Dict({"pno": PNO, "shape": Enum("rect", "circle"), "rect": RECT, "color": COLOR,
                            "width": Num(0.1, 100)})),
    _mut("edit_annot", Dict({"pno": PNO, "xref": XREF, "delete": Bool(), "content": Str(100_000)})),
    _mut("fill_widget", Dict({"pno": PNO, "xref": XREF, "action": Enum("toggle", "set"), "value": Str(1_000_000)})),
    _mut("add_widget", Dict({"pno": PNO, "rect": RECT, "name": Str(200, min_len=1), "kind": Int(0, 3),
                             "size": Num(0, 200), "value": Str(100_000), "choices": List(Str(2000), 1000)})),
    _mut("erase", Dict({"pno": PNO, "kind": Enum("annot", "widget", "box"), "key": OneOf(NAME, XREF)})),
    _mut("clear_markups", Dict({"pno": PNO})),
    _mut("watermark", Dict({"pages": List(PNO, MAX_PAGES, min_len=1), "text": Str(10_000, min_len=1),
                            "font": FONTSPEC, "size": Num(2, 1000), "color": COLOR, "opacity": Num(0, 1),
                            "angle": Num(-360, 360), "behind": Bool()}), timeout=300),
    _mut("page_numbers", Dict({"items": List(Tuple(PNO, Str(2000)), MAX_PAGES, min_len=1), "size": Num(2, 200),
                               "color": COLOR, "margin": Num(0, 1000), "pos": Int(0, 5)}), timeout=300),
    # --- Ändern: Textfelder, Formeln, Bilder ---
    _mut("box_create", Dict({"pno": PNO, "tl": POINT, "data": BOXDATA}, {"grow": Bool()}),
         Dict({"name": NAME, "w": Num(0, 1e7), "h": Num(0, 1e7), "size": Num(0, 1000)})),
    _mut("box_replace", Dict({"pno": PNO, "name": NAME, "tl": Opt(POINT), "data": Opt(BOXDATA)},
                              {"grow": Bool()}),
         Dict({"name": Opt(NAME)})),
    _mut("box_move", Dict({"pno": PNO, "name": NAME, "dx": Num(-1e5, 1e5), "dy": Num(-1e5, 1e5)}),
         Dict({"name": NAME})),
    _mut("restack", Dict({"pno": PNO, "kind": Enum("box", "img"), "key": OneOf(NAME, XREF),
                          "where": Enum("front", "forward", "backward", "back")}), Dict({"name": NAME})),
    _mut("edit_block", Dict({"pno": PNO, "rect": RECT, "span_rects": List(RECT, 50_000), "data": Opt(BOXDATA)})),
    _mut("edit_line", Dict({"pno": PNO, "rect": RECT, "old": Str(60_000), "new": Str(60_000)},
                           {"sub": FONTSPEC, "shrink": Bool()}),
         Dict(dict(LINE_RESULT))),
    _mut("image_create", Dict({"pno": PNO, "vrect": RECT, "label": Enum("Bild", "Unterschrift")}),
         Dict({"name": NAME}), pin=MAX_IMAGE_BYTES * 2),
    _mut("image_resize", Dict({"pno": PNO, "name": NAME, "vrect": RECT}), Dict({"name": NAME})),
    _mut("stamp_add", Dict({"pno": PNO, "rect": RECT}), pin=MAX_IMAGE_BYTES),
    _mut("annot_move", Dict({"pno": PNO, "xref": XREF, "dx": Num(-1e5, 1e5), "dy": Num(-1e5, 1e5)})),
    _mut("annot_set_rect", Dict({"pno": PNO, "xref": XREF, "vrect": RECT})),
    # --- Schwärzen / Bereinigen ---
    _mut("add_marks", Dict({"pno": PNO, "rects": List(RECT, 100_000, min_len=1)})),
    _mut("add_marks_multi", Dict({"items": List(REGION_PNO, 200_000, min_len=1)})),
    _mut("remove_mark_at", Dict({"pno": PNO, "point": POINT})),
    _mut("clear_marks", Dict({"pages": List(PNO, MAX_PAGES, min_len=1)})),
    _mut("apply_redactions", Dict({"terms": TERMS}),
         Dict({"words": TERMS, "digests": List(HEX64, 1_000_000), "regions": List(REGION_XREF, 1_000_000),
               "n_regions": Int(0, 10 ** 7), "n_pages": Int(0, MAX_PAGES), "removed": Int(0, 10 ** 9),
               "images": Int(0, 10 ** 9), "complex": Int(0, 10 ** 9), "alternatives": Int(0, 10 ** 9),
               "stats": List(Tuple(Str(200), Int(0, 10 ** 9)), 100), "rest": Int(0, 10 ** 9)}), timeout=900),
    _mut("redact_rect", Dict({"pno": PNO, "rect": RECT}),
         Dict({"words": TERMS, "digests": List(HEX64, 100_000), "region": REGION_XREF, "removed": Int(0, 10 ** 9)}),
         timeout=300),
    _mut("purge_terms", Dict({"terms": TERMS, "page_text_terms": TERMS}),
         Dict({"stats": List(Tuple(Str(200), Int(0, 10 ** 9)), 100)}), timeout=900),
    _mut("sanitize", Dict({"metadata": Bool(), "javascript": Bool(), "embedded": Bool(), "thumbnails": Bool(),
                           "links": Bool(), "hidden_text": Bool()}),
         Dict({"entfernt": List(Str(2000), 100), "rest": List(Str(2000), 100)}), timeout=600),
]

OPS = {o.name: o for o in _OPS}
assert len(OPS) == len(_OPS), "doppelte Operation"


def request_envelope(req_id, op, args):
    return {"id": req_id, "op": op, "args": args}


ENVELOPE_REQ = Dict({"id": Int(1, 2 ** 53), "op": Str(64, pattern=r"[a-z_]{1,64}"), "args": Dict(optional={})})
ERROR_CODES = ("security", "redaction", "invalid", "internal", "limit", "notfound")
ENVELOPE_RESP = Dict({"id": Int(1, 2 ** 53), "op": Str(64, pattern=r"[a-z_]{1,64}"), "ok": Bool()},
                     {"result": Dict(optional={}), "error": Dict({"code": Enum(*ERROR_CODES),
                                                                  "message": Str(4000)})})


def check_request_envelope(obj):
    """Hülle prüfen (Argumente prüft danach das Schema der Operation)."""
    if not isinstance(obj, dict) or set(obj) != {"id", "op", "args"}:
        from ipc import ProtocolError
        raise ProtocolError("Ungültige Anfrage-Hülle")
    Int(1, 2 ** 53)(obj["id"], "$.id")
    Str(64, pattern=r"[a-z_]{1,64}")(obj["op"], "$.op")
    if not isinstance(obj["args"], dict):
        from ipc import ProtocolError
        raise ProtocolError("args ist kein Objekt")
    return obj


def check_response_envelope(obj):
    from ipc import ProtocolError
    if not isinstance(obj, dict):
        raise ProtocolError("Ungültige Antwort-Hülle")
    keys = set(obj)
    if keys not in ({"id", "op", "ok", "result"}, {"id", "op", "ok", "error"}):
        raise ProtocolError("Ungültige Antwort-Hülle")
    Int(1, 2 ** 53)(obj["id"], "$.id")
    Str(64, pattern=r"[a-z_]{1,64}")(obj["op"], "$.op")
    Bool()(obj["ok"], "$.ok")
    if obj["ok"] != ("result" in obj):
        raise ProtocolError("ok/result passen nicht zusammen")
    if "error" in obj:
        Dict({"code": Enum(*ERROR_CODES), "message": Str(4000)})(obj["error"], "$.error")
    elif not isinstance(obj["result"], dict):
        raise ProtocolError("result ist kein Objekt")
    return obj
