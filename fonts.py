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
FONT_DIRS = [WIN_FONTS,
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"),
             "/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/liberation2",
             "/usr/share/fonts/truetype/dejavu"]

STD_FAMILIES = [("sans", "Serifenlos (Arial)"), ("serif", "Serif (Times New Roman)"),
                ("mono", "Monospace (Courier New)")]
_CATALOG = None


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
