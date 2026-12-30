# -*- coding: utf-8 -*-
"""
Eine geänderte Textzeile genau ersetzen («Text bearbeiten»). Läuft nur im PDF-Dienst.

Die alten Zeichen werden wirklich entfernt (Schwärzungsfunktion der Engine) und der Zeilenabschnitt an derselben
Stelle im Seiteninhalt neu geschrieben – mit den Schriften, die die Seite schon hat (es wird keine Schrift aus der
PDF geladen und keine neue eingebettet). Unveränderte Zeichen behalten ihre Position. Geht das nicht sicher, meldet
edit_line() den Grund; das Ergebnis wird am Ende geprüft (Zeichen und Bild ausserhalb der Stelle unverändert).
"""
import difflib
import hashlib
import re
import unicodedata

import pymupdf as fz

import textblocks as tb

MAX_CMAP = 2_000_000            # Bytes: grössere ToUnicode-Tabellen werden nicht ausgewertet
MAX_CODES = 70_000
MAX_CONTENT = 8_000_000         # Bytes Seiteninhalt
MAX_SCAN_PAGES = 100            # so viele Seiten werden nach verwendeten Zeichen einer Teilschrift durchsucht
_DPI = 96


class NotExact(Exception):
    def __init__(self, reason, chars="", like=None):
        super().__init__(reason)
        self.reason, self.chars = reason, chars
        self.like = like            # (Schriftname, fett, kursiv) der Stelle – für die Ersatzschrift


def _plain(t):
    return t.replace("\xa0", " ")


# --------------------------------------------------------------------------
# Schriften der Seite: Zeichen -> Code und Breite
# --------------------------------------------------------------------------
def _ref(value):
    return int(value.split()[0])


def _to_unicode(doc, xref):
    """ToUnicode-Tabelle: text -> [codes]."""
    typ, val = doc.xref_get_key(xref, "ToUnicode")
    if typ != "xref":
        return {}
    src = doc.xref_stream(_ref(val)) or b""
    if len(src) > MAX_CMAP:
        raise NotExact("font")
    out, count = {}, 0

    def uni(h):
        return bytes.fromhex(h.zfill((len(h) + 3) // 4 * 4)).decode("utf-16-be", "ignore")

    def put(code, text):
        nonlocal count
        count += 1
        if count > MAX_CODES:
            raise NotExact("font")
        if text:
            out.setdefault(text, []).append(code)
            plain = unicodedata.normalize("NFKD", text)       # «ﬀ» als ein Zeichen liest die Engine als «ff»
            if plain != text:
                out.setdefault(plain, []).append(code)

    s = src.decode("latin-1")
    for block in re.findall(r"beginbfchar(.*?)endbfchar", s, re.S):
        for c, u in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block):
            put(int(c, 16), uni(u))
    for block in re.findall(r"beginbfrange(.*?)endbfrange", s, re.S):
        for a, b, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<[0-9A-Fa-f]*>|\[[^\]]*\])", block):
            lo, hi = int(a, 16), int(b, 16)
            if hi - lo > 0xFFFF:
                continue
            if dst.startswith("["):
                for i, u in enumerate(re.findall(r"<([0-9A-Fa-f]*)>", dst)[:hi - lo + 1]):
                    put(lo + i, uni(u))
            else:
                start = uni(dst[1:-1])
                for i in range(hi - lo + 1):
                    if start:
                        put(lo + i, start[:-1] + chr(min(ord(start[-1]) + i, 0x10FFFF)))
    return out


def _cid_widths(doc, font_xref):
    typ, val = doc.xref_get_key(font_xref, "DescendantFonts")
    if typ == "xref":
        val = doc.xref_object(_ref(val), compressed=True)
    m = re.search(r"(\d+) 0 R", val or "")
    if not m:
        raise NotExact("font")
    desc = int(m.group(1))
    if doc.xref_get_key(desc, "CIDToGIDMap")[0] not in ("null", "name"):
        identity = False
    else:
        identity = True
    typ, val = doc.xref_get_key(desc, "DW")
    default = float(val) if typ in ("int", "float", "real") else 1000.0
    typ, val = doc.xref_get_key(desc, "W")
    if typ == "xref":
        val = doc.xref_object(_ref(val), compressed=True)
    widths = {}
    if typ in ("array", "xref"):
        if len(val) > MAX_CMAP or " R" in val:
            raise NotExact("font")
        toks = re.findall(r"\[|\]|-?[\d.]+", val)[1:-1]
        i = 0
        while i + 1 < len(toks):
            first = int(float(toks[i]))
            if toks[i + 1] == "[":
                j = toks.index("]", i + 2)
                for k, w in enumerate(toks[i + 2:j]):
                    widths[first + k] = float(w)
                i = j + 1
            else:
                last, w = int(float(toks[i + 1])), float(toks[i + 2])
                for c in range(first, min(last, first + MAX_CODES) + 1):
                    widths[c] = w
                i += 3
            if len(widths) > MAX_CODES:
                raise NotExact("font")
    return widths, default, identity


class Font:
    """Eine Schrift aus den Ressourcen der Seite."""

    def __init__(self, doc, xref, ftype, basefont, name, encoding):
        self.xref, self.name = xref, name
        self.base = basefont.split("+", 1)[-1]
        self.seen_as = self.base
        self.subset = subset = "+" in basefont
        self.doc, self.page_no, self._used = doc, 0, None
        self.map = _to_unicode(doc, xref)
        self.two = ftype == "Type0"
        self.base14 = None
        if self.two:
            if encoding != "Identity-H" or not self.map:
                raise NotExact("font")
            self.widths, self.default, self.identity = _cid_widths(doc, xref)
            self.encoding = None
            return
        if ftype not in ("Type1", "TrueType", "MMType1"):
            raise NotExact("font")
        self.identity = False
        self.encoding = {"WinAnsiEncoding": "cp1252", "MacRomanEncoding": "mac_roman"}.get(encoding)
        first = doc.xref_get_key(xref, "FirstChar")
        typ, val = doc.xref_get_key(xref, "Widths")
        if typ == "xref":
            val = doc.xref_object(_ref(val), compressed=True)
        self.widths, self.default = {}, 0.0
        if typ in ("array", "xref") and first[0] == "int" and " R" not in val and len(val) < MAX_CMAP:
            for i, w in enumerate(re.findall(r"-?[\d.]+", val)[:256]):
                self.widths[int(first[1]) + i] = float(w)
        else:
            try:
                self.base14 = fz.Font({"Helvetica": "helv", "Times-Roman": "tiro", "Courier": "cour",
                                       "Helvetica-Bold": "hebo", "Times-Bold": "tibo", "Courier-Bold": "cobo",
                                       "Helvetica-Oblique": "heit", "Times-Italic": "tiit",
                                       "Courier-Oblique": "coit", "Helvetica-BoldOblique": "hebi",
                                       "Times-BoldItalic": "tibi", "Courier-BoldOblique": "cobi"}[self.base])
            except KeyError:
                raise NotExact("font")

    def codes(self, ch):
        """Mögliche Codes für ein Zeichen (leer: Zeichen fehlt in dieser Schrift)."""
        keys = [ch, " ", "\xa0"] if ch in " \xa0" else [ch, unicodedata.normalize("NFKD", ch)]
        for k in keys:
            if k in self.map:
                return self.map[k]
        if self.encoding or self.base14:
            try:
                return [ch.encode(self.encoding or "cp1252")[0]]
            except UnicodeEncodeError:
                return []
        return []

    def has_glyph(self, code, ch):
        """
        Teilschrift: Die Tabelle nennt oft auch Zeichen, deren Form nicht mitgespeichert ist (sie blieben
        unsichtbar). Deshalb zählen nur Zeichen, die mit dieser Schrift irgendwo im Dokument gesetzt sind.
        """
        if not self.subset:
            return True
        if self._used is None:
            self._used = set()
            others = [i for i in range(min(self.doc.page_count, MAX_SCAN_PAGES)) if i != self.page_no]
            for i in [self.page_no] + others:
                if not any(f[0] == self.xref for f in self.doc.get_page_fonts(i)):
                    continue
                for t in self.doc[i].get_texttrace():
                    if t["font"] == self.seen_as and t["type"] != 3:
                        self._used.update((c[1] if self.two and self.identity else chr(c[0])) for c in t["chars"])
        return (code if self.two and self.identity else ch) in self._used

    def width(self, code, ch):
        """Breite in Tausendsteln der Schriftgrösse (None: unbekannt)."""
        if self.base14 is not None:
            return self.base14.text_length(ch, fontsize=1000)
        w = self.widths.get(code, self.default if self.two else None)
        return w if w and w > 0 else None

    def operand(self, code):
        return "%04X" % code if self.two else "%02X" % code


class SubFont:
    """Installierte Ersatzschrift, die für neue Zeichen in die Seite eingebettet wird (fehlen sie im PDF)."""
    two, subset = True, False

    def __init__(self, doc, page, font):
        data = font.buffer
        if not data:
            raise NotExact("font")
        base = name = "PE" + hashlib.md5(data).hexdigest()[:8]
        k = 0
        while any(f[3] == name and "+" in f[2] for f in _page_fonts(doc, page)):   # verkleinert gespeichert: neue Kopie
            k += 1
            name = "%s-%d" % (base, k)
        self.name, self.font = name, font
        self.xref = page.insert_font(fontname=name, fontbuffer=data)

    def codes(self, ch):
        gid = self.font.has_glyph(ord(ch))
        return [gid] if gid else []

    def width(self, code, ch):
        return self.font.glyph_advance(ord(ch)) * 1000.0 or None

    def has_glyph(self, code, ch):
        return True

    def operand(self, code):
        return "%04X" % code


def _page_fonts(doc, page):
    out = []
    for xref, _ext, ftype, basefont, name, encoding, referencer in page.get_fonts(full=True):
        if referencer == 0:
            out.append((xref, ftype, basefont, name, encoding))
    return out


# --------------------------------------------------------------------------
# Zeichen des Blocks
# --------------------------------------------------------------------------
def _key(name):
    """Schriftname zum Vergleichen (die Engine nennt «Calibri Regular» je nach Datei auch nur «Calibri»)."""
    k = re.sub(r"[^a-z0-9]", "", name.lower())
    return k[:-7] if k.endswith("regular") else k


def _raw(page):
    d = page.get_text("rawdict", flags=fz.TEXTFLAGS_RAWDICT & ~fz.TEXT_PRESERVE_IMAGES)
    for b in d.get("blocks", []):
        for line in b.get("lines", []):
            for s in line["spans"]:
                s["text"] = "".join(c["c"] for c in s["chars"])
    return d


def _trace(page):
    """(x, y) gerundet -> (gid, Textteil) aus der Zeichen-Aufzeichnung."""
    out = {}
    for t in page.get_texttrace():
        for _uni, gid, origin, _bbox in t["chars"]:
            out.setdefault((round(origin[0], 1), round(origin[1], 1)), (gid, t))
    return out


def _find_block(raw, rect, own):
    blocks, _status = tb.editable_blocks(raw, own)
    for b in blocks:
        if all(abs(a - c) < 0.1 for a, c in zip(b["rect"], rect)):
            return b
    raise NotExact("layout")


def _align(block, old):
    """Für jede Stelle im Dialogtext das Zeichen der Seite (None: vom Programm ergänzter Abstand)."""
    chars = []
    for li, ln in enumerate(block["lines"]):
        for s in sorted(ln["spans"], key=lambda s: s["bbox"].x0):
            for c in s["chars"]:
                chars.append(dict(c=_plain(c["c"]), x=c["origin"][0], y=c["origin"][1],
                                  bbox=fz.Rect(c["bbox"]), line=li, span=s))
    out, j = [], 0
    for ch in old:
        while j < len(chars) and chars[j]["c"] != ch and chars[j]["c"] == " ":
            j += 1
        if j < len(chars) and chars[j]["c"] == ch:
            out.append(chars[j])
            j += 1
        elif ch in " \t\n":
            out.append(None)
        else:
            raise NotExact("layout")
    return out, chars


def _ligatures(chars, align):
    """Zusammengezogene Buchstaben (z. B. «tt» als eine Form) zu einer Einheit verbinden."""
    out, head = [], {}
    for c in chars:
        c["parts"] = [(c["c"], c["x"], c["y"])]
        # weitere Buchstaben derselben Form haben keine Breite und stehen am Ende des ersten
        if out and c["bbox"].width < 0.01 and c["line"] == out[-1]["line"] \
                and abs(c["x"] - out[-1]["bbox"].x1) < 0.5:
            u = out[-1]
            u["c"] += c["c"]
            u["bbox"] = u["bbox"] | c["bbox"]
            u["parts"] += c["parts"]
            head[id(c)] = u
        else:
            out.append(c)
    return out, [None if a is None else head.get(id(a), a) for a in align]


def _segment(line_chars, hit):
    """Zeichen derselben Zeile, die ohne grossen Abstand (Spalte, Tabulator) an die geänderte Stelle anschliessen."""
    row = sorted(line_chars, key=lambda c: c["x"])
    segs = [[row[0]]]
    for c in row[1:]:
        prev = segs[-1][-1]
        if c["bbox"].x0 - prev["bbox"].x1 > tb.TAB_GAP * c["span"]["size"] and c["c"] != " ":
            segs.append([])
        segs[-1].append(c)
    for i, seg in enumerate(segs):
        if any(c is h for c in seg for h in hit):
            if not all(any(c is h for c in seg) for h in hit):
                raise NotExact("lines")
            return seg
    raise NotExact("layout")


def _occupied(page, strip, old_box):
    """Liegt im Streifen, in den die Zeile neu hineinwächst, schon etwas anderes? (Hintergründe zählen nicht.)"""
    return bool(_obstacles(page, strip, old_box))


def _obstacles(page, strip, old_box):
    probe = fz.Rect(strip.x0, strip.y0 + strip.height * 0.2, strip.x1, strip.y1 - strip.height * 0.2)
    text = [fz.Rect(w[:4]) for w in page.get_text("words")]
    text += [a.rect for a in page.annots()] + [w.rect for w in page.widgets()]
    background = [fz.Rect(i["bbox"]) for i in page.get_image_info()]
    background += [fz.Rect(d["rect"]) + (-0.5, -0.5, 0.5, 0.5) for d in page.get_drawings()]   # auch Linien
    hit = lambda r, a: r.x0 < a.x1 and r.x1 > a.x0 and r.y0 < a.y1 and r.y1 > a.y0
    # Bilder und Linien gegen den ganzen Streifen (eine Trennlinie zwischen zwei Zeilen zählt)
    return [r for r in text if hit(r, probe)] + [r for r in background
                                                 if not r.contains(old_box | strip) and hit(r, strip)]


def _paragraph(ctx):
    """Der Absatz um die Änderung: (Anfang, Ende im Dialogtext, Zeilen, läuft er im Fliesstext um?)."""
    old, align = ctx["old"], ctx["align"]
    p0 = old.rfind("\n", 0, ctx["first"]) + 1
    p1 = old.find("\n", ctx["last"])
    p1 = len(old) if p1 < 0 else p1
    para = sorted({a["line"] for a in align[p0:p1] if a is not None})
    soft = len(para) >= 3
    if len(para) == 2:             # zwei ganze Sätze untereinander sind eher zwei Zeilen als ein Umbruch
        head = "".join(a["c"] for a in align[p0:p1] if a is not None and a["line"] == para[0]).rstrip()
        soft = not head.endswith((".", "!", "?", ":"))
    return p0, p1, para, soft


def _anchor_shift(block, li, delta):
    """Verschiebung des Anfangs: rechtsbündig -> ganz, zentriert -> halb, sonst gar nicht."""
    mine = block["lines"][li]["rect"]
    others = [ln["rect"] for i, ln in enumerate(block["lines"]) if i != li]
    if not others or any(abs(r.x0 - mine.x0) < 1 for r in others):
        return 0.0
    if any(abs(r.x1 - mine.x1) < 1 for r in others):
        return -delta
    if any(abs((r.x0 + r.x1) - (mine.x0 + mine.x1)) < 2 for r in others):
        return -delta / 2
    return 0.0


# --------------------------------------------------------------------------
# Neue Zeichenfolge
# --------------------------------------------------------------------------
def _describe(doc, fonts, cache, trace, ch, page_no):
    """Ergänzt ein vorhandenes Zeichen um Schrift, Code, Grösse, Farbe."""
    hit = trace.get((round(ch["x"], 1), round(ch["y"], 1)))
    if hit is None:
        raise NotExact("layout")
    gid, t = hit
    if t["type"] != 0 or t.get("opacity", 1) < 0.999 or t.get("wmode"):
        raise NotExact("layout")            # unsichtbar, nur Umriss, durchscheinend (z. B. Texterkennung)
    name = ch["span"]["font"]
    best, found = None, []
    same = [f for f in fonts if _key(f[2].split("+", 1)[-1]) == _key(name)]
    for xref, ftype, basefont, res, encoding in same:
        if xref not in cache:
            cache[xref] = Font(doc, xref, ftype, basefont, res, encoding)
        f = cache[xref]
        f.page_no, f.seen_as = page_no, name
        codes = f.codes(ch["c"])
        if codes:
            found.append(f)
        if f.two and f.identity:
            if gid in codes and best is None:
                best = (f, gid)
        elif codes:
            best = best or (f, codes[0])
    if best is None:
        raise NotExact("font")
    f, code = best
    width = f.width(code, ch["c"])
    size = float(t["size"])
    if width is None:
        if ch["c"] != " ":
            raise NotExact("font")
        width = 250.0
    scale = ch["bbox"].width * 1000.0 / width if ch["c"] != " " else size
    if size <= 0 or abs(scale / size - 1) > 0.02:
        raise NotExact("layout")            # gestauchte/gedehnte Schrift
    # gleichnamige Schriften der Seite (z. B. eine früher ergänzte Ersatzschrift) dürfen mit neuen Zeichen aushelfen
    ch.update(font=f, code=code, w=width, size=size, color=tuple(t["color"]), siblings=[o for o in found if o is not f])


def _new_char(ch, like, sub=None):
    """Neues Zeichen im Format des Zeichens `like` (sub: andere Schrift, wenn die der Stelle nicht reicht)."""
    if sub is not None:
        codes = sub.codes(ch)
        width = sub.width(codes[0], ch) if codes else None
        if width is None:
            return None
        return dict(like, c=ch, font=sub, code=codes[0], w=width, parts=None)
    # vollständig gespeicherte Schriften zuerst: eine Teilschrift kennt nur die Zeichen, die schon vorkommen
    for f in sorted([like["font"]] + like.get("siblings", []), key=lambda f: f.subset):
        if f is like["font"] and ch == like["c"]:
            code = like["code"]
        else:
            codes = f.codes(ch)
            code = codes[0] if codes else None
            if code is not None and ch != " " and not f.has_glyph(code, ch):
                code = None
        if code is not None and f.width(code, ch) is not None:
            break
    else:
        f, code = like["font"], None
    width = f.width(code, ch) if code is not None else None
    if width is None:
        if ch != " ":
            return None
        code, width = None, 250.0            # kein Leerzeichen in der Schrift: nur Abstand
    return dict(like, c=ch, font=f, code=code, w=width, parts=None)


def _make(text, like, substitute):
    """Neue Zeichen im Format von `like`; reicht dessen Schrift nicht: das ganze Stück in der Ersatzschrift."""
    style = (like["span"]["font"], tb._span_bold(like["span"]), tb._span_italic(like["span"]))
    missing = "".join(dict.fromkeys(ch for ch in text if _new_char(ch, like) is None))
    sub = None
    if missing:
        if substitute is None:
            raise NotExact("chars", missing, style)
        sub = substitute(*style[1:])
    out = []
    for ch in text:
        n = _new_char(ch, like, sub)
        if n is None:
            raise NotExact("chars", missing, style)
        n["added"] = True
        out.append(n)
    return out


def _nat(c):
    return c["w"] / 1000.0 * c["size"]


def _spacing(row):
    """Zusätzlicher Zeichenabstand einer Zeile (üblich 0)."""
    gaps = sorted(b["x"] - a["x"] - _nat(a) for a, b in zip(row, row[1:]))
    s = gaps[len(gaps) // 2] if gaps else 0.0
    return s if abs(s) <= 0.3 * row[0]["size"] else 0.0


def _layout(seg, index, first, last, text, substitute=None):
    """
    seg: Zeichen des Abschnitts (nach x); index: Stelle im Dialogtext -> Nummer in seg.
    Ergebnis: neue Zeichenliste mit Positionen.
    """
    nat = lambda c: c["w"] / 1000.0 * c["size"]
    step = [b["x"] - a["x"] for a, b in zip(seg, seg[1:])] + [nat(seg[-1])]
    spacing = sorted(s - nat(c) for c, s in zip(seg[:-1], step))
    spacing = spacing[len(spacing) // 2] if spacing else 0.0
    if abs(spacing) > 0.3 * seg[0]["size"]:
        spacing = 0.0
    # Grenzen der Änderung als Nummern im Abschnitt
    changed = [index[i] for i in range(first, last) if i in index]
    if changed:
        a, b = min(changed), max(changed) + 1
    else:                                    # reines Einfügen
        before = [index[i] for i in index if i < first]
        a = b = max(before) + 1 if before else 0
    like = seg[a] if a < b else seg[max(a - 1, 0)]
    mid = _make(text, like, substitute)
    out = [dict(c) for c in seg[:a]]        # (unveränderte Zeichen: ohne "added")
    x = seg[a]["x"] if a < len(seg) else seg[-1]["x"] + step[-1]
    for n in mid:
        n["x"], n["y"] = x, like["y"]
        x += nat(n) + spacing
        out.append(n)
    if b < len(seg):
        delta = x - seg[b]["x"]
        for c in seg[b:]:
            out.append(dict(c, x=c["x"] + delta))
    end_old = seg[-1]["x"] + nat(seg[-1])
    end_new = out[-1]["x"] + nat(out[-1]) if out else seg[0]["x"]
    return out, end_new - end_old


def _color_op(color):
    if len(color) == 1:
        return "%.4f g" % color
    if len(color) == 4:
        return "%.4f %.4f %.4f %.4f k" % color
    return "%.4f %.4f %.4f rg" % tuple(color[:3])


def _content(chars, to_pdf, inverse):
    """Zeichen als Seiteninhalt (eigener Zustand, an jeder Stelle einsetzbar)."""
    out = ["q %.8f %.8f %.8f %.8f %.8f %.8f cm" % tuple(inverse), "BT", "0 Tc 0 Tw 100 Tz 0 Ts 0 Tr"]
    run = []

    def flush():
        if not run:
            return
        c0 = run[0]
        p = fz.Point(c0["x"], c0["y"]) * to_pdf
        out.append("%s /%s 1 Tf %.4f 0 0 %.4f %.4f %.4f Tm" % (
            _color_op(c0["color"]), c0["font"].name, c0["size"], c0["size"], p.x, p.y))
        arr, hexa = [], ""
        for i, c in enumerate(run):
            hexa += c["font"].operand(c["code"])
            if i + 1 < len(run):
                adj = c["w"] - (run[i + 1]["x"] - c["x"]) * 1000.0 / c["size"]
                if abs(adj) > 0.02:
                    arr.append("<%s> %.3f" % (hexa, adj))
                    hexa = ""
        arr.append("<%s>" % hexa)
        out.append("[%s] TJ" % " ".join(arr))
        run.clear()

    for c in chars:
        if c["code"] is None:
            continue
        if c.get("parts") and len(c["c"]) > 1:        # Buchstabenverbindung: Klartext für Suche und Kopieren mitgeben
            flush()
            out.append("/Span <</ActualText <FEFF%s>>> BDC" % c["c"].encode("utf-16-be").hex().upper())
            run.append(c)
            flush()
            out.append("EMC")
            continue
        if run and (c["font"] is not run[0]["font"] or c["size"] != run[0]["size"]
                    or c["color"] != run[0]["color"] or abs(c["y"] - run[0]["y"]) > 0.01):
            flush()
        run.append(c)
    flush()
    out += ["ET", "Q"]
    return ("\n" + "\n".join(out) + "\n").encode("latin-1")


# --------------------------------------------------------------------------
# Seiteninhalt
# --------------------------------------------------------------------------
_SKIP = re.compile(rb"\((?:\\.|[^\\()])*\)|<<|>>|<[0-9A-Fa-f\s]*>|%[^\r\n]*", re.S)
_MARK = re.compile(rb"/PEm(\d+) MP")


def _ctm_at(data):
    """Aktuelle Abbildungsmatrix am Ende von `data`."""
    ctm, stack, nums = fz.Matrix(1, 0, 0, 1, 0, 0), [], []
    for tok in _SKIP.sub(b" ", data).split():
        if tok == b"q":
            stack.append(fz.Matrix(ctm))
        elif tok == b"Q" and stack:
            ctm = stack.pop()
        elif tok == b"cm" and len(nums) >= 6:
            ctm = fz.Matrix(*nums[-6:]) * ctm
        try:
            nums.append(float(tok))
        except ValueError:
            nums = []
    return ctm


def _set_content(doc, page, data):
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, data)
    page.set_contents(xref)


def _restore_fonts(doc, page, used):
    """Die Schwärzungsfunktion entfernt unbenutzte Schriften aus den Ressourcen – wieder eintragen."""
    present = {f[3] for f in _page_fonts(doc, page)}
    for f in used:
        if f.name in present:
            continue
        target, path = page.xref, ""
        for key in ("Resources", "Font"):
            typ, val = doc.xref_get_key(target, path + key)
            if typ == "xref":
                target, path = _ref(val), ""
            else:
                path += key + "/"
        doc.xref_set_key(target, path + f.name, "%d 0 R" % f.xref)


def _apply(page, rects):
    for r in rects:
        page.add_redact_annot(r, fill=False)
    page.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE, graphics=fz.PDF_REDACT_LINE_ART_NONE)


def _replace(doc, page, seg, new_chars, used, probes):
    """Alten Abschnitt entfernen und den neuen an derselben Stelle im Inhalt einsetzen."""
    page.wrap_contents()
    data = page.read_contents()
    if len(data) > MAX_CONTENT or doc.xref_get_key(page.xref, "Resources")[0] == "null":
        raise NotExact("layout")
    count = [0]

    def mark(m):
        count[0] += 1
        return b"/PEm%d MP\n%s" % (count[0], m.group(0))

    _set_content(doc, page, re.sub(rb"(?<![^\s])BT(?=\s)", mark, data))
    far = fz.Rect(-20000, -20000, -19999, -19999)
    _apply(page, [far])                       # Inhalt einmal in die Schreibweise der Engine bringen
    before = _MARK.split(page.read_contents())
    rects = []
    for c in seg:
        r = c["bbox"]
        h = r.height
        rects.append(fz.Rect(r.x0 + 0.15, r.y0 + h * 0.3, r.x1 - 0.15, r.y1 - h * 0.3))
    _apply(page, [r for r in rects if r.width > 0])
    after = page.read_contents()
    parts = _MARK.split(after)
    if len(parts) != len(before):
        raise NotExact("layout")
    hit = next((i for i in range(2, len(parts), 2) if parts[i] != before[i]), None)
    if hit is None:
        raise NotExact("layout")              # Text steckt z. B. in einem eingebetteten Formular
    offset = 0
    for m in _MARK.finditer(after):
        if m.group(1) == parts[hit - 1]:
            offset = m.end()
            break
    inverse = ~_ctm_at(after[:offset])
    _restore_fonts(doc, page, used)
    empty = [_crop(page, r) for r in probes]
    text = _content(new_chars, ~page.transformation_matrix, inverse)
    _set_content(doc, page, _MARK.sub(b"", after[:offset] + text + after[offset:]))
    if any(_crop(page, r) == e for r, e in zip(probes, empty)):
        raise NotExact("font")                # ein neues Zeichen bliebe unsichtbar


# --------------------------------------------------------------------------
# Prüfung
# --------------------------------------------------------------------------
def _all_chars(page):
    out = []
    for b in _raw(page).get("blocks", []):
        for line in b.get("lines", []):
            for s in line["spans"]:
                for c in s["chars"]:
                    if c["c"].strip():
                        out.append((_plain(c["c"]), round(c["origin"][0], 1), round(c["origin"][1], 1),
                                    s["font"], round(s["size"], 1), s["color"]))
    return out


def _picture(page, hide):
    pix = page.get_pixmap(dpi=_DPI, annots=False)
    z = _DPI / 72.0
    r = (fz.Rect(hide) * page.rotation_matrix) * fz.Matrix(z, z)
    pix.set_rect(r.irect & pix.irect, (255, 255, 255))
    return pix.samples


def _crop(page, rect):
    return page.get_pixmap(dpi=200, clip=(rect * page.rotation_matrix), annots=False).samples


def _probe(c):
    w = c["w"] / 1000.0 * c["size"]
    return fz.Rect(c["x"] + w * 0.1, c["y"] - c["size"], c["x"] + w * 0.9, c["y"] + c["size"] * 0.3)


def _same(a, b):
    a, b = sorted(a), sorted(b)
    return len(a) == len(b) and all(
        x[0] == y[0] and abs(x[1] - y[1]) <= 0.15 and abs(x[2] - y[2]) <= 0.15 and x[3:] == y[3:]
        for x, y in zip(a, b))


# --------------------------------------------------------------------------
def edit_line(doc, pno, rect, old, new, own=(), substitute=None, shrink=False):
    """
    old/new: Text des Blocks, wie er im Dialog stand bzw. steht. Ändert die Seite; NotExact -> der Aufrufer muss den
    letzten Stand wiederherstellen. substitute(fett, kursiv) -> fz.Font: Ersatzschrift für fehlende Zeichen.
    Passt der Text nicht in die Zeile, wird ab der Stelle im selben Absatz umbrochen, sofern dafür Platz frei ist.
    shrink: stattdessen die Schrift dieser Zeile so weit verkleinern, dass sie passt (nur auf Wunsch).
    Rückgabe: dict(wrapped=…, size=neue Grösse).
    """
    page = doc[pno]
    old, new = _plain(old), _plain(new)
    if old == new:
        return dict(wrapped=False, size=0.0)
    ops = [o for o in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if o[0] != "equal"]
    first, last = min(o[1] for o in ops), max(o[2] for o in ops)
    end_new = len(new) - (len(old) - last)
    if any(ch in "\n\t" for ch in old[first:last] + new[first:end_new]):
        raise NotExact("lines")
    raw = _raw(page)
    block = _find_block(raw, rect, own)
    align, chars = _align(block, old)
    trace = _trace(page)
    chars, align = _ligatures(chars, align)
    # ändert sich ein Teil einer Buchstabenverbindung, wird die ganze neu geschrieben
    while 0 < first < len(old) and align[first] is not None and align[first - 1] is align[first]:
        first -= 1
    while 0 < last < len(old) and align[last] is not None and align[last - 1] is align[last]:
        last += 1
        end_new += 1
    fonts, cache, done = _page_fonts(doc, page), {}, set()

    def describe(cs):
        for c in cs:
            if id(c) not in done:
                _describe(doc, fonts, cache, trace, c, pno)
                done.add(id(c))
    make = None if substitute is None else lambda b, i: SubFont(doc, page, substitute(b, i))
    ctx = dict(page=page, block=block, chars=chars, align=align, old=old, new=new, first=first, last=last,
               end_new=end_new, describe=describe, substitute=make)
    try:
        removed, new_chars, hide = _plan_line(ctx, shrink)
        wrapped = False
    except NotExact as ex:
        if shrink or ex.reason not in ("space", "lines"):
            raise
        try:
            removed, new_chars, hide = _plan_flow(ctx)
        except NotExact as again:
            raise again if again.reason in ("chars", "font") else ex
        wrapped = True
    _rewrite(doc, page, removed, new_chars, hide)
    added = [c for c in new_chars if c.get("added")] or new_chars
    return dict(wrapped=wrapped, size=float(added[0]["size"]) if added else 0.0)


def _plan_line(ctx, shrink):
    """Änderung innerhalb einer Zeile -> (zu entfernende Zeichen, neue Zeichen, Bereich)."""
    page, block, chars, align, old = (ctx[k] for k in ("page", "block", "chars", "align", "old"))
    first, last = ctx["first"], ctx["last"]
    touched = [c for c in align[first:last] if c is not None]
    if len({c["line"] for c in touched}) > 1:
        raise NotExact("lines")
    if None in align[first:last]:                   # ergänzter Abstand: steht so nicht auf der Seite
        raise NotExact("layout")
    if not touched:                                    # reines Einfügen: an das Zeichen davor (oder danach)
        touched = [_near(ctx)]
    li = touched[0]["line"]
    seg = _segment([c for c in chars if c["line"] == li], touched)
    ctx["describe"](seg)
    index = {i: k for i, a in enumerate(align) if a is not None for k, c in enumerate(seg) if c is a}
    new_chars, delta = _layout(seg, index, first, last, ctx["new"][first:ctx["end_new"]], ctx["substitute"])
    old_box = fz.Rect()
    for c in seg:
        old_box |= c["bbox"]
    shift = _anchor_shift(block, li, delta)
    for c in new_chars:
        c["x"] += shift
    new_box = fz.Rect(old_box)
    if new_chars:
        soft = _paragraph(ctx)[3]

        def fits(end):              # länger: nur in wirklich freien Platz (nie über Rand, Text, Linien oder Bilder)
            # im Fliesstext gilt der Rand des Absatzes, sonst der freie Platz bis zum Seitenrand
            right = block["rect"].x1 if soft else max(block["rect"].x1, page.rect.width - 18)
            return end <= old_box.x1 + 0.5 or (end <= right + 0.5 and not _occupied(page, fz.Rect(old_box.x1 + 0.5, old_box.y0, end,
                                                                               old_box.y1), old_box))
        start, end = new_chars[0]["x"], new_chars[-1]["x"] + _nat(new_chars[-1])
        if not fits(end):
            if not shrink or shift:
                raise NotExact("space")
            for step in range(98, 59, -2):          # höchstens auf 60 % der bisherigen Grösse
                f = step / 100.0
                if fits(start + (end - start) * f):
                    break
            else:
                raise NotExact("space")
            for c in new_chars:
                c.update(x=start + (c["x"] - start) * f, size=round(c["size"] * f, 2), scale=f)
            end = start + (end - start) * f
        if start < old_box.x0 - 0.5 and (start < min(block["rect"].x0, 18) - 0.5 or _occupied(
                page, fz.Rect(start, old_box.y0, old_box.x0 - 0.5, old_box.y1), old_box)):
            raise NotExact("space")
        new_box.x0, new_box.x1 = min(old_box.x0, start), max(old_box.x1, end)
    return seg, new_chars, fz.Rect(old_box | new_box) + (-2, -2, 2, 2)


def _near(ctx):
    align, old, first = ctx["align"], ctx["old"], ctx["first"]
    near = next((c for c in reversed(align[:first]) if c is not None), None)
    if near is None or "\n" in old[align.index(near):first]:
        near = next((c for c in align[first:] if c is not None), None)
    if near is None:
        raise NotExact("layout")
    return near


def _plan_flow(ctx):
    """Ab dem geänderten Wort den Rest des Absatzes neu umbrechen (nur linksbündig, nur in freien Platz)."""
    page, block, chars, align, old, new = (ctx[k] for k in ("page", "block", "chars", "align", "old", "new"))
    first, last = ctx["first"], ctx["last"]
    p0, p1, para, soft = _paragraph(ctx)
    if "\t" in old[p0:p1]:                            # Tabstopps / Spalten: nicht umbrechen
        raise NotExact("space")
    touched = [c for c in align[first:last] if c is not None] or [_near(ctx)]
    li = min(c["line"] for c in touched)
    lend = para[-1]
    rows = {k: sorted((c for c in chars if c["line"] == k), key=lambda c: c["x"]) for k in para}
    for row in rows.values():                       # Spalten in einer Zeile: nicht umbrechen
        if len(_segment(row, [row[0]])) != len(row):
            raise NotExact("space")
    lefts = [rows[k][0]["x"] for k in para[1:]]
    if lefts and max(lefts) - min(lefts) > 1.0:        # zentriert, rechtsbündig, unregelmässig eingerückt
        raise NotExact("space")
    for k in range(li, lend + 1):
        ctx["describe"](rows[k])
    s = first                                          # Anfang des Wortes, in dem die Änderung beginnt
    begin = next(i for i, a in enumerate(align) if a is not None and a["line"] == li)
    while s > begin and old[s - 1] != " ":
        s -= 1
    # Zeichenfolge ab dort: vorhandene Zeichen, geänderte Stücke, Leerzeichen an den Zeilenübergängen
    tail = new[s:p1 + len(new) - len(old)]
    items, seen = [], set()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old[s:p1], tail, autojunk=False).get_opcodes():
        i1, i2 = i1 + s, i2 + s
        like = next((a for a in align[i1:i2] if a is not None), None) \
            or next((a for a in reversed(align[:i1]) if a is not None), None)
        if tag == "equal":
            for i in range(i1, i2):
                c = align[i]
                if c is None:
                    before = next(a for a in reversed(align[:i]) if a is not None)
                    items += _make(" ", before, ctx["substitute"])
                elif id(c) not in seen:
                    seen.add(id(c))
                    items.append(c)
        else:
            items += _make(tail[j1:j2], like, ctx["substitute"])
    size = rows[li][0]["size"]
    spacing = _spacing(rows[li])
    bases = [ln["base"] for ln in block["lines"]]
    gap = bases[li] - bases[li - 1] if li > 0 and bases[li] - bases[li - 1] < 2.5 * size else 1.2 * size
    if li + 1 <= lend:
        gap = bases[li + 1] - bases[li]
    if soft:
        limit = max(block["lines"][k]["rect"].x1 for k in para) + 0.5
    else:                                              # bis zum nächsten Inhalt rechts, höchstens Seitenrand
        line_box = block["lines"][li]["rect"]
        right = fz.Rect(line_box.x1 + 0.5, line_box.y0, page.rect.width - 18, line_box.y1)
        near = [] if right.is_empty else _obstacles(page, right, line_box)
        limit = min([r.x0 - 1 for r in near] + [page.rect.width - 18])
    start_x = next((a["x"] for a in align[s:p1] if a is not None), None)
    if start_x is None:                                # reines Anhängen am Ende
        start_x = rows[li][-1]["x"] + _nat(rows[li][-1])
    left = lefts[0] if lefts else rows[para[0]][0]["x"]

    words, current = [], []                            # [(Leerzeichen davor, Wort)]
    spaces = []
    for c in items:
        if c["c"] == " ":
            if current:
                words.append((spaces, current))
                spaces, current = [], []
            spaces.append(c)
        else:
            current.append(c)
    words.append((spaces, current))
    words = [w for w in words if w[1]]

    def width(cs):
        return sum(_nat(c) + spacing for c in cs)
    out, x, y, line, on_line, stop = [], start_x, rows[li][0]["y"], li, 0, lend + 1
    for n, (before, word) in enumerate(words):
        lead = width(before) if (on_line or (line == li and s > begin)) else 0.0
        if x + lead + width(word) - spacing > limit and (on_line or x > left + 0.5):
            line += 1
            y = rows[line][0]["y"] if line <= lend else y + gap
            x = rows[line][0]["x"] if line <= lend else left
            on_line, lead, before = 0, 0.0, []
            # ab hier wie bisher? Dann die restlichen Zeilen stehen lassen
            rest = [c for _b, w in words[n:] for c in w]
            if line <= lend and word[0] is rows[line][0] and not any(c.get("added") for c in rest) \
                    and all(c["line"] >= line for c in rest) \
                    and len(rest) == sum(1 for k in range(line, lend + 1) for c in rows[k] if c["c"] != " "):
                stop = line
                break
        if x + lead + width(word) - spacing > limit:
            raise NotExact("space")                    # ein Wort ist breiter als die Zeile
        for c in (before if lead else []) + word:
            out.append(dict(c, x=x, y=y))
            x += _nat(c) + spacing
        on_line += 1
    head = [dict(c) for c in rows[li] if c["x"] < start_x - 0.05]
    removed = [c for k in range(li, stop) for c in rows[k]]
    old_box = fz.Rect()
    for c in removed:
        old_box |= c["bbox"]
    hide, previous = fz.Rect(old_box), rows[li][0]["y"]
    for y_line in sorted({c["y"] for c in out}):
        row = [c for c in out if c["y"] == y_line]
        x0, x1 = row[0]["x"], row[-1]["x"] + _nat(row[-1])
        k = next((k for k in range(li, lend + 1) if abs(rows[k][0]["y"] - y_line) < 0.1), None)
        top = y_line - 0.8 * size if k is not None else previous + 0.3 * size     # neue Zeile: auch die Lücke
        previous = y_line
        box = fz.Rect(x0, top, x1, y_line + 0.25 * size)
        hide |= box
        free_from = x0 if k is None else rows[k][-1]["bbox"].x1 + 0.5
        if x1 > free_from + 0.5 and (y_line + 0.25 * size > page.rect.height - 18 or _occupied(
                page, fz.Rect(free_from, box.y0, x1, box.y1), old_box)):
            raise NotExact("space")
    return removed, head + out, hide + (-2, -2, 2, 2)


def _rewrite(doc, page, removed_chars, new_chars, hide):
    """Alte Zeichen entfernen, neue schreiben, Ergebnis prüfen."""
    picture = _picture(page, hide)
    removed = [(t, round(x, 1), round(y, 1)) for c in removed_chars for t, x, y in c["parts"] if t.strip()]
    keep = []
    for item in _all_chars(page):
        for r in removed:
            if item[0] == r[0] and abs(item[1] - r[1]) <= 0.15 and abs(item[2] - r[2]) <= 0.15:
                removed.remove(r)
                break
        else:
            keep.append(item)
    boxes = [c["bbox"] for c in removed_chars]
    links = [ln for ln in page.get_links() if any(fz.Rect(ln["from"]).intersects(b) for b in boxes)]
    _replace(doc, page, removed_chars, new_chars,
             {c["font"].xref: c["font"] for c in removed_chars + new_chars}.values(),
             [_probe(c) for c in new_chars if c.get("added") and c["c"].strip()])
    present = {a[0] for a in page.annot_xrefs()}          # die Schwärzungsfunktion entfernt Links auf der Zeile
    for ln in links:
        if ln.get("xref") not in present:
            page.insert_link(ln)
    _verify(page, keep, new_chars, picture, hide)


def _verify(page, keep, new_chars, picture, hide):
    """Alles andere unverändert, der neue Abschnitt wie geplant – sonst NotExact."""
    after = _all_chars(page)
    wanted = []
    for c in new_chars:
        if c.get("parts"):              # unverändertes Zeichen (evtl. verschoben), auch Buchstabenverbindungen
            x0 = c["parts"][0][1]
            wanted += [(t, c["x"] + (x - x0) * c.get("scale", 1.0), c["y"]) for t, x, _y in c["parts"]]
        else:
            wanted.append((c["c"], c["x"], c["y"]))
    for ch, x, y in wanted:
        if not ch.strip():
            continue
        for i, item in enumerate(after):
            if abs(item[1] - x) <= 0.15 and abs(item[2] - y) <= 0.15 \
                    and unicodedata.normalize("NFKD", item[0]) == unicodedata.normalize("NFKD", ch):
                del after[i]
                break
        else:
            raise NotExact("layout")
    if not _same(keep, after) or _picture(page, hide) != picture:
        raise NotExact("layout")
