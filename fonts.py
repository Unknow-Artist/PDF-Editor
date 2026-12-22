# -*- coding: utf-8 -*-
"""
Installierte Schriften auflisten (Oberfläche) – ohne PDF-Engine.

Die Oberfläche kennt die Schriften (Namen, Pfade) für die Schriftauswahl. Schriftdateien, die der isolierte
PDF-Dienst in der Sandbox nicht selbst lesen darf (z. B. benutzerinstallierte Schriften), liest die Oberfläche –
nur Pfade aus diesem Verzeichnis, begrenzte Grösse – und übergibt die Bytes (client.ensure_font).
"""
import os
import re
import sys

import security as sec

WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
if sys.platform == "win32":
    FONT_DIRS = [WIN_FONTS,
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
else:
    # ab 2.1.0: aus der tatsächlichen Umgebung (linuxpaths.font_dirs: linux-pfade.json -> PDFEDITOR_FONT_DIRS ->
    # fontconfig (fc-list) -> FHS-Standardordner); unter NixOS die Store-Pfade der Schriften. Nur root-eigene, nicht beschreibbare
    # Ordner; keine Windows-Pfade unter Linux.
    import linuxpaths as _lp
    FONT_DIRS = _lp.font_dirs(discover=True)

STD_FAMILIES = [("sans", "Serifenlos (Arial)"), ("serif", "Serif (Times New Roman)"),
                ("mono", "Monospace (Courier New)")]
_CATALOG = None
TAB_EM = 3.0      # Tabstopp-Abstand in Geviert (bei 12 pt = 36 pt ≈ Word 1.25 cm) – Vorschau UND PDF (textengine), ab 2.1.0
MAX_TABS = 64     # höchstens so viele eigene Tabstopps je Textfeld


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


def catalog():
    """Liste der Pfade aller installierten Schriften (einmal ermittelt)."""
    global _CATALOG
    if _CATALOG is None:
        _CATALOG = [p for _n, p in system_fonts()]
    return _CATALOG


# --------------------------------------------------------------------------------------------------------
# Ab 2.1.0: Schrift eines PDF-Textes einer installierten Schrift zuordnen (Bearbeiten übernimmt die Schrift)
# --------------------------------------------------------------------------------------------------------
_STYLE_WORDS = ("semibold", "demibold", "extrabold", "bold", "italic", "oblique", "kursiv", "fett",
                "regular", "normal", "standard")
_STD_KEYS = {"arial": "sans", "helvetica": "sans", "liberationsans": "sans", "arimo": "sans",
             "timesnewroman": "serif", "times": "serif", "liberationserif": "serif", "tinos": "serif",
             "couriernew": "mono", "courier": "mono", "liberationmono": "mono", "cousine": "mono"}
_FAMILIES = None


def _style_split(name):
    """'Calibri-BoldItalic' / 'ABCDEF+Arial,Bold' / 'Calibri Bold Italic' -> ('calibri', fett, kursiv)."""
    n = re.sub(r"^[A-Z]{6}\+", "", name or "")
    n = re.sub(r"\s*\((TrueType|OpenType)\)\s*$", "", n)
    low = re.sub(r"([a-z])([A-Z])", r"\1 \2", n).lower()
    bold = bool(re.search(r"bold|black|heavy|fett", low))
    italic = bool(re.search(r"italic|oblique|kursiv", low))
    key = re.sub(r"[^a-z0-9]", "", low)
    for suf in ("psmt", "mt", "ps"):
        if key.endswith(suf) and len(key) > len(suf) + 2:
            key = key[:-len(suf)]
    changed = True
    while changed:
        changed = False
        for w in _STYLE_WORDS:
            if key.endswith(w) and len(key) > len(w) + 1:
                key, changed = key[:-len(w)], True
        for suf in ("psmt", "mt", "ps"):
            if key.endswith(suf) and len(key) > len(suf) + 2:
                key, changed = key[:-len(suf)], True
    return key, bold, italic


def families():
    """Installierte Schriften nach Familie: schlüssel -> {'name', (fett, kursiv): pfad}."""
    global _FAMILIES
    if _FAMILIES is None:
        fam = {}
        for disp, path in system_fonts():
            key, b, i = _style_split(disp)
            if not key:
                continue
            e = fam.setdefault(key, {"name": disp})
            if (b, i) == (False, False):
                e["name"] = disp
            e.setdefault((b, i), path)
        _FAMILIES = fam
    return _FAMILIES


def with_style_files(spec):
    """Schriftwahl einer installierten Schrift um ihre Fett-/Kursiv-Dateien ergänzen (sonst unverändert)."""
    spec = dict(spec or {"family": "sans"})
    path = spec.get("path")
    if not path:
        return spec
    for e in families().values():
        if path in (e.get((False, False)), e.get((True, False)), e.get((False, True)), e.get((True, True))):
            va = {k: e[st] for k, st in (("b", (True, False)), ("i", (False, True)), ("bi", (True, True)))
                  if e.get(st) and e[st] != path}
            if va:
                spec["variants"] = va
            else:
                spec.pop("variants", None)
            break
    return spec


def match_pdf_font(pdf_name, fallback="sans"):
    """
    Schriftname aus einer PDF (z. B. 'ABCDEF+Calibri-Bold', 'ArialMT', 'TimesNewRomanPSMT') -> Schriftwahl:
    Arial/Times/Courier und ihre Gegenstücke -> Standardfamilie (mit echtem Fett/Kursiv); sonst die gleichnamige
    installierte Schrift (mit Fett/Kursiv-Dateien); sonst die ähnliche Standardfamilie 'fallback'.
    Es wird nur der Name verglichen – nie eine Schrift aus der PDF geladen.
    """
    key, _b, _i = _style_split(pdf_name)
    if key in _STD_KEYS:
        return {"family": _STD_KEYS[key]}
    e = families().get(key)
    if e is None and key:
        e = next((v for k, v in families().items() if len(k) >= 4 and (k.startswith(key) or key.startswith(k))
                  and abs(len(k) - len(key)) <= 2), None)
    if e is not None:
        path = e.get((False, False)) or next((e[k] for k in e if isinstance(k, tuple)), None)
        if path:
            return with_style_files({"path": path, "name": e["name"]})
    return {"family": fallback if fallback in ("sans", "serif", "mono") else "sans"}


def read_font(path):
    """Schriftdatei lesen – nur Pfade aus dem eigenen Verzeichnis (nie Pfade aus Dokumenten/Antworten)."""
    if path not in set(catalog()):
        return None
    try:
        return sec.read_file_bounded(path, sec.MAX_FONT_BYTES, "Die Schriftdatei")
    except sec.SecurityError:
        return None


def segs_text(segs):
    return "".join(s[0] for s in segs)
