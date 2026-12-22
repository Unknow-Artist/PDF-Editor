# -*- coding: utf-8 -*-
"""
Text-Engine: schreibt beliebige Unicode-Texte in PDFs.

- Pro Zeichen wird eine Schrift gewählt, die das Zeichen enthält
  (gewählte Schrift -> Windows-Ersatzschriften -> eingebaute CJK-Schrift).
- Zeilenumbruch für Textfelder (auch für Text ohne Leerzeichen, z. B. Chinesisch).
- Funktioniert auf gedrehten Seiten (Text steht im Viewer immer aufrecht).
- Beim Speichern werden die Schriften auf die benutzten Zeichen reduziert.
"""
import os
import re
import sys

import pymupdf as fz

# Tabstopps: EINE Definition für Vorschau (Oberfläche) und PDF (Dienst) – fonts.py ist in beiden Teilen enthalten
# und frei von der PDF-Engine (ab 2.1.1; vorher getrennt definiert)
from fonts import TAB_EM, MAX_TABS  # noqa: F401

WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
if sys.platform == "win32":
    FONT_DIRS = [WIN_FONTS,
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
else:
    # ab 2.1.0: aus der tatsächlichen Umgebung (linuxpaths.font_dirs: linux-pfade.json -> PDFEDITOR_FONT_DIRS ->
    # (im Dienst: von der Oberfläche übergeben) -> FHS-Standardordner); unter NixOS die Store-Pfade der Schriften. Nur root-eigene, nicht beschreibbare
    # Ordner; keine Windows-Pfade unter Linux.
    import linuxpaths as _lp
    FONT_DIRS = _lp.font_dirs(discover=False)

# Standardfamilien (Fett/Kursiv wählbar)
STD_FILES = {
    ("sans", False, False): ["arial.ttf", "LiberationSans-Regular.ttf"],
    ("sans", True, False): ["arialbd.ttf", "LiberationSans-Bold.ttf"],
    ("sans", False, True): ["ariali.ttf", "LiberationSans-Italic.ttf"],
    ("sans", True, True): ["arialbi.ttf", "LiberationSans-BoldItalic.ttf"],
    ("serif", False, False): ["times.ttf", "LiberationSerif-Regular.ttf"],
    ("serif", True, False): ["timesbd.ttf", "LiberationSerif-Bold.ttf"],
    ("serif", False, True): ["timesi.ttf", "LiberationSerif-Italic.ttf"],
    ("serif", True, True): ["timesbi.ttf", "LiberationSerif-BoldItalic.ttf"],
    ("mono", False, False): ["cour.ttf", "LiberationMono-Regular.ttf"],
    ("mono", True, False): ["courbd.ttf", "LiberationMono-Bold.ttf"],
    ("mono", False, True): ["couri.ttf", "LiberationMono-Italic.ttf"],
    ("mono", True, True): ["courbi.ttf", "LiberationMono-BoldItalic.ttf"],
}
BASE14 = {
    ("sans", False, False): "helv", ("sans", True, False): "hebo",
    ("sans", False, True): "heit", ("sans", True, True): "hebi",
    ("serif", False, False): "tiro", ("serif", True, False): "tibo",
    ("serif", False, True): "tiit", ("serif", True, True): "tibi",
    ("mono", False, False): "cour", ("mono", True, False): "cobo",
    ("mono", False, True): "coit", ("mono", True, True): "cobi",
}
STD_FAMILIES = [("sans", "Serifenlos (Arial)"), ("serif", "Serif (Times New Roman)"),
                ("mono", "Monospace (Courier New)")]

# Ersatzschriften in dieser Reihenfolge (fehlende Dateien werden übersprungen)
FALLBACK_FILES = [
    "arial.ttf", "segoeui.ttf", "seguisym.ttf", "seguiemj.ttf", "seguihis.ttf",
    "Nirmala.ttc", "Nirmala.ttf", "ebrima.ttf", "leelawui.ttf", "gadugi.ttf", "mmrtext.ttf",
    "himalaya.ttf", "msyi.ttf", "monbaiti.ttf", "phagspa.ttf", "javatext.ttf", "taile.ttf",
    "msyh.ttc", "YuGothR.ttc", "yugothr.ttc", "malgun.ttf", "simsun.ttc", "mingliub.ttc",
    "cambria.ttc", "arialuni.ttf",
    "LiberationSans-Regular.ttf", "DejaVuSans.ttf",
]
_IGNORABLE = {"\u200d", "\ufe0e", "\ufe0f", "\u200b", "\u2060"}   # ZWJ, Variantenwähler …

_font_cache = {}
_fallbacks = None
_REGISTERED = {}            # Pfad -> Schriftdaten (von der Oberfläche übergeben; ab 2.0)
_FONT_SUFFIXES = (".ttf", ".otf", ".ttc")


def register_font(path, data):
    """Schriftdatei, die der Dienst in der Sandbox nicht selbst lesen darf (z. B. benutzerinstallierte Schrift):
    Die Oberfläche liest sie (nur Pfade aus ihrem eigenen Schriftenverzeichnis) und übergibt die Bytes.
    Die Daten werden sofort mit der PDF-Engine geprüft."""
    f = fz.Font(fontbuffer=bytes(data))          # wirft bei ungültigen Daten
    _REGISTERED[path] = bytes(data)
    _font_cache[path] = f
    _FS_CACHE.clear()
    return f


def _allowed_font_file(spec):
    """Nur Schriftdateien in den bekannten Schriftordnern (keine beliebigen Pfade, z. B. aus fremden PDFs)."""
    if not isinstance(spec, str) or not spec.lower().endswith(_FONT_SUFFIXES):
        return False
    try:
        real = os.path.normcase(os.path.realpath(spec))
    except (OSError, ValueError):
        return False
    for d in FONT_DIRS:
        if d and os.path.isabs(d):
            base = os.path.normcase(os.path.realpath(d))
            if real.startswith(base + os.sep):
                return True
    return False


def find_file(names):
    for n in names:
        for d in FONT_DIRS:
            p = os.path.join(d, n)
            if d and os.path.isfile(p):
                return p
    return None


def load_font(spec):
    """spec: Dateipfad (nur in den Schriftordnern oder von der Oberfläche übergeben) oder Name einer
    eingebauten Schrift ('helv', 'cjk', …)."""
    if spec not in _font_cache:
        try:
            if spec in _REGISTERED:
                f = fz.Font(fontbuffer=_REGISTERED[spec])
            elif _allowed_font_file(spec) and os.path.isfile(spec):
                f = fz.Font(fontfile=spec)
            elif re.fullmatch(r"[a-z0-9-]{2,20}", spec or ""):
                f = fz.Font(spec)                       # eingebaute Schrift
            else:
                f = None
            _font_cache[spec] = f
        except Exception:
            _font_cache[spec] = None
    return _font_cache[spec]


def fallback_fonts():
    global _fallbacks
    if _fallbacks is None:
        _fallbacks, seen = [], set()
        for n in FALLBACK_FILES:
            p = find_file([n])
            if p and p.lower() not in seen:
                seen.add(p.lower())
                f = load_font(p)
                if f is not None:
                    _fallbacks.append(f)
        cjk = load_font("cjk")          # in PyMuPDF eingebaut: Chinesisch/Japanisch/Koreanisch
        if cjk is not None:
            _fallbacks.append(cjk)
    return _fallbacks


def system_fonts():
    """Installierte Schriften -> sortierte Liste [(Anzeigename, Pfad)]."""
    found = {}
    if sys.platform == "win32":
        import winreg
        key = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                k = winreg.OpenKey(root, key)
            except OSError:
                continue
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                i += 1
                if not isinstance(val, str) or not val.lower().endswith((".ttf", ".otf", ".ttc")):
                    continue
                path = val if os.path.isabs(val) else os.path.join(WIN_FONTS, val)
                if os.path.isfile(path):
                    disp = re.sub(r"\s*\((TrueType|OpenType)\)\s*$", "", name).strip()
                    found.setdefault(disp, path)
    else:
        for d in FONT_DIRS:
            if d and os.path.isdir(d):
                for fn in os.listdir(d):
                    if fn.lower().endswith((".ttf", ".otf", ".ttc")):
                        found.setdefault(os.path.splitext(fn)[0].replace("-", " "), os.path.join(d, fn))
    return sorted(found.items(), key=lambda x: x[0].lower())


class FontSet:
    """Hauptschrift + automatische Ersatzschriften."""

    def __init__(self, family="sans", bold=False, italic=False, path=None):
        self.primary = None
        if path:
            self.primary = load_font(path)
        if self.primary is None:
            p = find_file(STD_FILES[(family, bool(bold), bool(italic))])
            self.primary = load_font(p) if p else None
        if self.primary is None:
            self.primary = load_font(BASE14[(family, bool(bold), bool(italic))])
        self._cache = {}

    @classmethod
    def from_spec(cls, spec):
        """spec = dict(family, bold, italic, path)"""
        return cls(spec.get("family", "sans"), spec.get("bold"), spec.get("italic"), spec.get("path"))

    def font_for(self, ch):
        f = self._cache.get(ch)
        if f is None:
            cp = ord(ch)
            f = self.primary
            if ch not in " \t" and not self.primary.has_glyph(cp):
                f = next((fb for fb in fallback_fonts() if fb.has_glyph(cp)), self.primary)
            self._cache[ch] = f
        return f

    def runs(self, text):
        out = []
        for ch in text:
            if ch in _IGNORABLE:
                continue
            f = self.font_for(ch)
            if out and out[-1][0] is f:
                out[-1][1] += ch
            else:
                out.append([f, ch])
        return out

    def width(self, text, size):
        return sum(f.text_length(t, fontsize=size) for f, t in self.runs(text))

    def missing(self, text):
        """Zeichen, die keine verfügbare Schrift darstellen kann."""
        return sorted({ch for ch in text if ch not in _IGNORABLE and not ch.isspace()
                       and not self.font_for(ch).has_glyph(ord(ch))})

    @property
    def ascender(self):
        a = getattr(self.primary, "ascender", 0.8) or 0.8
        return min(max(a, 0.6), 1.1)


def wrap(text, fs, size, width):
    """Bricht Text auf 'width' Punkte um (Wortgrenzen; zu lange Wörter zeichenweise)."""
    lines = []
    for para in text.split("\n"):
        if not width or width <= 0:
            lines.append(para)
            continue
        cur = ""
        for tok in re.findall(r"\s+|\S+", para):
            if tok.isspace():
                if cur:
                    cur += tok
                continue
            if fs.width(cur + tok, size) <= width:
                cur += tok
                continue
            if cur.strip():
                lines.append(cur.rstrip())
                cur = ""
            for ch in tok:
                if not cur or fs.width(cur + ch, size) <= width:
                    cur += ch
                else:
                    lines.append(cur)
                    cur = ch
        lines.append(cur.rstrip())
    return lines


def block_size(lines, fs, size, line_gap=1.2):
    w = max((fs.width(l, size) for l in lines), default=0)
    h = size * (line_gap * (len(lines) - 1) + 1.0) if lines else 0
    return w, h


ANGLE_SIGN = 1    # positive Winkel = gegen den Uhrzeigersinn (im Test bestätigt)


# --------------------------------------------------------------------------
# ab 2.1.2: ToUnicode der geschriebenen Schriften korrigieren
# --------------------------------------------------------------------------
# MuPDF bildet die ToUnicode-Tabelle aus der Zeichentabelle der Schrift. Teilen sich zwei Zeichen ein Glyph (Arial:
# Leerzeichen/geschütztes Leerzeichen, Bindestrich/weiches Trennzeichen), nimmt MuPDF das HÖHERE Zeichen – gespeicherte
# Texte enthielten dann U+00A0 statt Leerzeichen und U+00AD statt «-» (Suchen, Kopieren und Schwärzen per Suchbegriff
# in anderen Programmen fanden den Text nicht). Gefunden mit dem Windows-Testlauf (Arial ist dort Standardschrift).
_CMAP_LINE = re.compile(r"^<([0-9A-Fa-f]{1,8})>\s*<([0-9A-Fa-f]{1,8})>(?:\s*<([0-9A-Fa-f]{1,8})>)?\s*$")


def _utf16_hex(cp):
    if cp > 0xFFFF:
        cp -= 0x10000
        return "%04x%04x" % (0xD800 + (cp >> 10), 0xDC00 + (cp & 0x3FF))
    return "%04x" % cp


def remap_tounicode(src, desired):
    """
    ToUnicode-CMap (Text) so ändern, dass jedes Glyph aus desired {glyph: zeichen} auf genau dieses Zeichen zeigt.
    Nur einfache Einträge (<a> <b> bzw. <a> <b> <c>, wie MuPDF sie schreibt) werden verstanden; bei allem anderen
    bleibt die Tabelle unverändert (nie eine halb umgeschriebene Tabelle). Rückgabe: neuer Text (oder src).
    """
    lines = src.splitlines()
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == "endcodespacerange") + 1
        end = next(i for i, ln in enumerate(lines) if ln.strip() == "endcmap")
    except StopIteration:
        return src
    singles, ranges, section = {}, [], None
    for ln in lines[start:end]:
        t = ln.strip()
        if t.endswith("beginbfchar"):
            section = "char"
        elif t.endswith("beginbfrange"):
            section = "range"
        elif t in ("endbfchar", "endbfrange"):
            section = None
        elif t:
            m = _CMAP_LINE.match(t)
            if not m or section is None or (section == "char") != (m.group(3) is None):
                return src                                    # unbekannte Form – nichts ändern
            if section == "char":
                singles[int(m.group(1), 16)] = m.group(2).lower()
            else:
                ranges.append((int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16)))
    changed = False
    for gid, ch in desired.items():
        want = _utf16_hex(ord(ch))
        if gid in singles:
            if singles[gid] != want:
                singles[gid], changed = want, True
            continue
        for k, (lo, hi, cp) in enumerate(ranges):
            if lo <= gid <= hi:
                if "%04x" % (cp + gid - lo) != want:              # Bereich teilen, Glyph einzeln eintragen
                    parts = [(lo, gid - 1, cp)] if gid > lo else []
                    parts += [(gid + 1, hi, cp + gid + 1 - lo)] if gid < hi else []
                    ranges[k:k + 1] = parts
                    singles[gid], changed = want, True
                break
    if not changed:
        return src
    out = lines[:start]
    rs = sorted(ranges)
    for i in range(0, len(rs), 100):
        chunk = rs[i:i + 100]
        out.append("%d beginbfrange" % len(chunk))
        out += ["<%04x> <%04x> <%04x>" % r for r in chunk]
        out.append("endbfrange")
    cs = sorted(singles.items())
    for i in range(0, len(cs), 100):
        chunk = cs[i:i + 100]
        out.append("%d beginbfchar" % len(chunk))
        out += ["<%04x> <%s>" % c for c in chunk]
        out.append("endbfchar")
    out += lines[end:]
    return "\n".join(out) + "\n"


def fix_written_tounicode(page, runs):
    """
    Nach TextWriter.write_text: ToUnicode der eben verwendeten Schriften auf die tatsächlich geschriebenen Zeichen
    korrigieren. runs: [(fz.Font, text)]. Schriften werden über ihren Namen gefunden (MuPDF: BaseFont = Font.name).
    Fehler beim Lesen einer einzelnen Tabelle lassen diese unverändert (Darstellung ist davon nicht betroffen).
    """
    want = {}
    for f, t in runs:
        m = want.setdefault(f.name, {})
        for ch in t:
            gid = f.has_glyph(ord(ch))
            if gid:
                m.setdefault(gid, ch)                       # zuerst geschriebenes Zeichen gewinnt
    if not want:
        return 0
    doc, fixed = page.parent, 0
    for xref, _ext, _typ, basefont, *_rest in page.get_fonts():
        name = basefont.split("+", 1)[-1]
        if name not in want or not want[name]:
            continue
        t, v = doc.xref_get_key(xref, "ToUnicode")
        if t != "xref":
            continue
        cm = int(v.split()[0])
        src = doc.xref_stream(cm).decode("latin-1")
        new = remap_tounicode(src, want[name])
        if new != src:
            doc.update_stream(cm, new.encode("latin-1"))
            fixed += 1
    return fixed


def write_block(page, view_pt, lines, fs, size, color=(0, 0, 0), align=0, box_width=None,
                line_gap=1.2, opacity=1.0, angle=0.0, pivot_view=None, baseline=False,
                overlay=True):
    """
    Schreibt Zeilen ab 'view_pt' (Koordinaten wie im Viewer, also auf der gedrehten Seite).
    view_pt = obere linke Ecke (baseline=False) bzw. Grundlinie der ersten Zeile.
    align: 0 links, 1 zentriert, 2 rechts (bezogen auf box_width).
    angle: zusätzliche Drehung in Grad (gegen den Uhrzeigersinn) um pivot_view.
    """
    rot = page.rotation
    view_pt = fz.Point(view_pt)
    fix_view = fz.Point(pivot_view) if (angle and pivot_view is not None) else view_pt
    fix = fix_view * page.derotation_matrix          # Fixpunkt in Seitenkoordinaten
    base = fix + (view_pt - fix_view)                # Layout relativ zum Fixpunkt (Viewer-Ausrichtung)
    asc = 0 if baseline else fs.ascender * size
    tw = fz.TextWriter(page.rect)
    wrote, runs = False, []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        lw = fs.width(line, size)
        dx = 0
        if box_width and align == 1:
            dx = (box_width - lw) / 2
        elif box_width and align == 2:
            dx = box_width - lw
        x, y = base.x + dx, base.y + asc + i * size * line_gap
        for f, t in fs.runs(line):
            _, last = tw.append((x, y), t, font=f, fontsize=size)
            runs.append((f, t))
            x = last.x
            wrote = True
    if not wrote:
        return False
    morph = None
    if rot or angle:
        morph = (fix, fz.Matrix(rot) * fz.Matrix(ANGLE_SIGN * angle))
    tw.write_text(page, color=color, opacity=opacity, morph=morph, overlay=overlay)
    fix_written_tounicode(page, runs)
    return True


def view_rect_to_page(page, rect):
    return (fz.Rect(rect) * page.derotation_matrix).normalize()


def page_rect_to_view(page, rect):
    return (fz.Rect(rect) * page.rotation_matrix).normalize()


# ==========================================================================
# Formatierter Text: fett, kursiv, hochgestellt, tiefgestellt (pro Zeichen)
# ==========================================================================
# Ein Segment ist [text, fett, kursiv, script]  (script: 1 = hoch, -1 = tief, 0 = normal)
SCRIPT_SCALE = 0.68      # Schriftgrösse von Hoch-/Tiefzahlen relativ zur Grundgrösse
SUP_RISE = 0.36          # Anhebung der Grundlinie (× Grundgrösse)
SUB_DROP = 0.16          # Absenkung der Grundlinie (× Grundgrösse)
_FS_CACHE = {}


def fontset(spec, bold=False, italic=False):
    """FontSet für eine Schriftwahl (Standardfamilie mit Fett/Kursiv oder installierte Schrift)."""
    spec = spec or {"family": "sans"}
    path = spec.get("path")
    if path and (bold or italic) and isinstance(spec.get("variants"), dict):
        # ab 2.1.0: installierte Schrift mit eigener Fett-/Kursiv-Datei (z. B. beim Bearbeiten übernommen)
        va = spec["variants"]
        k = "bi" if (bold and italic) else ("b" if bold else "i")
        alt = va.get(k) or (va.get("b") if k == "bi" and bold else None) or (va.get("i") if k == "bi" else None)
        if isinstance(alt, str) and load_font(alt) is not None:
            path = alt
    key = (path, spec.get("family", "sans"), bool(bold), bool(italic))
    if key not in _FS_CACHE:
        if path:
            _FS_CACHE[key] = FontSet(path=path)
        else:
            fam = spec.get("family", "sans")
            _FS_CACHE[key] = FontSet(fam if fam in ("sans", "serif", "mono") else "sans", bold, italic)
    return _FS_CACHE[key]


def plain_segs(text, bold=False, italic=False):
    return [[text, bool(bold), bool(italic), 0]]


def segs_text(segs):
    return "".join(s[0] for s in segs)




def tab_stops(size, tabs=None):
    """Tabstopp-Funktion: x -> nächster Tabstopp rechts von x (eigene Stopps zuerst, dann das Raster)."""
    step = max(TAB_EM * size, 1.0)
    own = sorted(float(t) for t in (tabs or ()) if isinstance(t, (int, float)) and 0 < t < 1e5)[:MAX_TABS]

    def nxt(x):
        for t in own:
            if t > x + 0.01:
                return t
        return (int((x + 0.01) // step) + 1) * step
    return nxt


def _piece_width(piece, spec, size):
    text, b, i, s = piece
    return fontset(spec, b, i).width(text, size * (SCRIPT_SCALE if s else 1))


def _advance(pcs, spec, size, x, stop):
    """Breite von Stücken ab Position x – Tabulatoren springen zum nächsten Tabstopp."""
    x0 = x
    for text, b, i, s in pcs:
        sz = size * (SCRIPT_SCALE if s else 1)
        fs = fontset(spec, b, i)
        for k, part in enumerate(text.split("\t")):
            if k:
                x = stop(x)
            if part:
                x += fs.width(part, sz)
    return x - x0


def _tokens(pieces):
    """Zerlegt formatierte Stücke in Wort- und Leerraum-Tokens (Formatierung bleibt erhalten)."""
    toks = []
    for text, b, i, s in pieces:
        for ch in text:
            sp = ch.isspace()
            if not toks or toks[-1][0] != sp:
                toks.append([sp, []])
            pcs = toks[-1][1]
            if pcs and (pcs[-1][1], pcs[-1][2], pcs[-1][3]) == (b, i, s):
                pcs[-1][0] += ch
            else:
                pcs.append([ch, b, i, s])
    return toks


def _split_paragraphs(segs):
    paras, cur = [], []
    for text, b, i, s in segs:
        parts = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        for k, part in enumerate(parts):
            if k:
                paras.append(cur)
                cur = []
            if part:
                cur.append([part, bool(b), bool(i), int(s)])
    paras.append(cur)
    return paras


def _split_chars(pcs, spec, size, width):
    """Zerlegt ein überlanges Wort zeichenweise in Zeilen. Gibt [(stücke, breite), ...] zurück."""
    out, cur, cur_w = [], [], 0.0
    for text, b, i, s in pcs:
        for ch in text:
            cw = _piece_width([ch, b, i, s], spec, size)
            if cur and cur_w + cw > width:
                out.append((cur, cur_w))
                cur, cur_w = [], 0.0
            if cur and (cur[-1][1], cur[-1][2], cur[-1][3]) == (b, i, s):
                cur[-1][0] += ch
            else:
                cur.append([ch, b, i, s])
            cur_w += cw
    out.append((cur, cur_w))
    return out


def wrap_rich(segs, spec, size, width=None, tabs=None):
    """Bricht formatierten Text um. Ergebnis: Liste von Zeilen, jede Zeile = Liste von Stücken.
    Ab 2.1.0: Tabulatoren bleiben erhalten (Breite bis zum nächsten Tabstopp), auch am Absatzanfang."""
    stop = tab_stops(size, tabs)
    lines = []
    for para in _split_paragraphs(segs):
        if not width or width <= 0:
            lines.append(para)
            continue
        cur, cur_w, pend = [], 0.0, []
        first = True                           # noch in der ersten Zeile des Absatzes
        for is_space, pcs in _tokens(para):
            if is_space:                       # Leerraum nur zwischen Wörtern derselben Zeile …
                if cur:
                    pend = pcs
                elif first and any("\t" in p[0] for p in pcs):
                    cur = [list(p) for p in pcs]          # … oder Einzug per Tab am Absatzanfang
                    cur_w = _advance(cur, spec, size, 0.0, stop)
                continue
            w = _advance(pcs, spec, size, 0.0, stop)
            pend_w = _advance(pend, spec, size, cur_w, stop) if (cur and pend) else 0.0
            if cur and cur_w + pend_w + w > width and any(p[0].strip() for p in cur):
                lines.append(cur)
                cur, cur_w, first = [], 0.0, False
            elif cur:
                cur += [list(p) for p in pend]
                cur_w += pend_w
            pend = []
            if not cur and w > width:          # Wort länger als die Zeile
                parts = _split_chars(pcs, spec, size, width)
                lines.extend(p for p, _ in parts[:-1])
                cur, cur_w = parts[-1]
                first = False
            else:
                cur += [list(p) for p in pcs]
                cur_w += w
        lines.append(cur)
    return lines


def _place(pcs, spec, size, stop):
    """Stücke einer Zeile -> [(x, text, b, i, s)] ohne Tabulatoren und Zeilenbreite."""
    out, x = [], 0.0
    for text, b, i, s in pcs:
        sz = size * (SCRIPT_SCALE if s else 1)
        fs = fontset(spec, b, i)
        for k, part in enumerate(text.split("\t")):
            if k:
                x = stop(x)
            if part:
                out.append((x, part, b, i, s))
                x += fs.width(part, sz)
    return out, x


def layout_rich(segs, spec, size, width=None, align=0, line_gap=1.25, tabs=None):
    """
    Setzt formatierten Text. Gibt (items, breite, höhe) zurück.
    items: ("t", x, y_grundlinie, text, grösse, fett, kursiv) mit Ursprung oben links.
    tabs: eigene Tabstopps in pt ab dem linken Rand (sonst alle TAB_EM Geviert).
    """
    stop = tab_stops(size, tabs)
    lines = wrap_rich(segs, spec, size, width, tabs)
    asc = fontset(spec).ascender * size
    items, placed, widths = [], [], []
    for pcs in lines:
        pl, w = _place(pcs, spec, size, stop)
        placed.append(pl)
        widths.append(w)
    box_w = width if width else max(widths, default=0)
    for k, pl in enumerate(placed):
        dx = 0.0
        if align == 1:
            dx = (box_w - widths[k]) / 2
        elif align == 2:
            dx = box_w - widths[k]
        y = asc + k * size * line_gap
        for x, text, b, i, s in pl:
            sz = size * (SCRIPT_SCALE if s else 1)
            yy = y - SUP_RISE * size if s == 1 else (y + SUB_DROP * size if s == -1 else y)
            if text.strip():
                items.append(("t", dx + x, yy, text, sz, b, i))
    height = size * (line_gap * (len(lines) - 1) + 1.0) + SUB_DROP * size if lines else 0
    return items, max(widths, default=0), height


def render_items(page, top_left_view, items, spec, color=(0, 0, 0), opacity=1.0):
    """
    Zeichnet Text-/Linien-Elemente (aus layout_rich oder dem Formelsatz) auf die Seite.
    Koordinaten wie im Viewer; Text steht auch auf gedrehten Seiten aufrecht.
    Linien: ("l", x0, y0, x1, y1, stärke), Polylinien: ("p", [(x, y), ...], stärke)
    """
    rot = page.rotation
    origin_view = fz.Point(top_left_view)
    fix = origin_view * page.derotation_matrix
    tw = fz.TextWriter(page.rect)
    wrote, runs = False, []
    for it in items:
        if it[0] != "t":
            continue
        _, x, y, text, sz, b, i = it
        fs = fontset(spec, b, i)
        cx = fix.x + x
        for f, t in fs.runs(text):
            _, last = tw.append((cx, fix.y + y), t, font=f, fontsize=sz)
            runs.append((f, t))
            cx = last.x
            wrote = True
    if wrote:
        tw.write_text(page, color=color, opacity=opacity, morph=(fix, fz.Matrix(rot)) if rot else None)
        fix_written_tounicode(page, runs)
    shapes = [it for it in items if it[0] in ("l", "p")]
    if shapes:
        sh = page.new_shape()
        m = page.derotation_matrix
        for it in shapes:
            if it[0] == "l":
                _, x0, y0, x1, y1, w = it
                pts = [(x0, y0), (x1, y1)]
            else:
                _, pts, w = it
            pp = [(origin_view + fz.Point(px, py)) * m for px, py in pts]
            sh.draw_polyline(pp)
            sh.finish(color=color, width=w, closePath=False, lineCap=1, lineJoin=1, stroke_opacity=opacity)
        sh.commit()
