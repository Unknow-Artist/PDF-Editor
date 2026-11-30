# -*- coding: utf-8 -*-
"""
PDF Editor – PDFs lesen, bearbeiten, kommentieren, unterschreiben und verwalten.

Abhängigkeiten:  pip install -r requirements.txt
Start:           python pdf_editor.py [datei.pdf]
"""
import datetime
import os
import re
import sys

if __name__ == "__main__" and len(sys.argv) >= 2 and sys.argv[1] == "--pdf-probe":
    # Prüfprozess (siehe security.probe_pdf): nur PDF-Engine, kein Qt, kein Fenster
    import security as _sec
    sys.exit(_sec.probe_main())

if __name__ == "__main__" and len(sys.argv) >= 2 and sys.argv[1] == "--selftest-security":
    # Selbsttest des fertigen Programms (build.py): Netzwerksperre und geladene Module – ohne Fenster
    import json as _json
    import importlib.util as _ilu
    import security as _sec
    _fail = _sec.block_network()
    import pymupdf as _fz
    import PySide6.QtWidgets as _qtw
    import PySide6.QtCore as _qtc
    import boxes as _bx
    import dialogs as _dg
    import textengine as _te
    import formula as _fm
    _app_modules = (_fz, _qtw, _bx, _dg, _te, _fm)       # wie im echten Programm laden
    _bad_loaded = sorted(m for m in sys.modules if m in ("ssl", "_ssl", "http.client", "urllib.request",
                                                          "ftplib", "smtplib", "PySide6.QtNetwork"))

    def _spec(m):
        try:
            return _ilu.find_spec(m) is not None
        except (ImportError, ValueError):
            return False
    _importable = sorted(m for m in ("PySide6.QtNetwork", "http.client", "urllib.request", "ftplib", "smtplib",
                                     "ssl", "_ssl") if _spec(m))
    try:                                                  # CVE-2026-112036: Signier-Funktionen gesperrt?
        _fz.mupdf.pdf_sign_signature(None, None, None)
        _sign_blocked = False
    except _sec.SecurityError:
        _sign_blocked = True
    except Exception:
        _sign_blocked = False
    try:                                                  # 1.9.4: welche Qt-Bildleser sind im Programm?
        from PySide6.QtGui import QImageReader as _qir
        _img_formats = sorted(bytes(x).decode("ascii", "replace") for x in _qir.supportedImageFormats())
    except Exception as _ex:
        _img_formats = ["FEHLER: %s" % _ex]
    _out = _json.dumps({"network_failures": _fail, "forbidden_loaded": _bad_loaded,
                        "image_formats": _img_formats, "qt_modules": sorted(m for m in sys.modules
                                                                            if m.startswith("PySide6.Qt")),
                        "importable": _importable, "frozen": bool(getattr(sys, "frozen", False)),
                        "signing_blocked": _sign_blocked, "mupdf": _fz.VersionFitz,
                        "qt": _qtc.qVersion()})
    os.write(1, (_out + "\n").encode("utf-8"))
    sys.exit(0 if not _fail and not _bad_loaded and _sign_blocked else 4)

import pymupdf as fz
from PySide6.QtCore import (Qt, QItemSelectionModel, QLibraryInfo, QLocale, QPoint, QPointF, QRectF,
                            QSettings, QSize, QTimer, QTranslator, Signal)
from PySide6.QtGui import (QAction, QActionGroup, QBrush, QColor, QFont, QIcon, QImage,
                           QImageReader, QKeySequence, QPainter, QPainterPath, QPen, QPixmap,
                           QTransform, QGuiApplication)
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QGraphicsPixmapItem, QGraphicsScene,
                               QGraphicsView, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QSpinBox,
                               QSplitter, QTabWidget, QToolBar, QToolButton, QToolTip,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, QProgressDialog,
                               QFrame, QHBoxLayout, QPushButton)

import boxes as bx
import security as sec
import textengine as te
from dialogs import (STAMPS, FormFieldDialog, FormulaDialog, NoteDialog, SanitizeDialog, ShortcutsDialog,
                     PageNumberDialog,
                     PasswordDialog, PrivacyDialog, SignatureDialog, TextDialog, WatermarkDialog,
                     make_stamp_png, png_bytes, swatch_icon)
from theme import apply_theme

APP_NAME = "PDF Editor"
APP_VERSION = "1.9.4"   # <- bei jeder neuen Version erhöhen (wird vom Setup übernommen)
# Muss mit AppMutex in installer/setup.iss übereinstimmen: so erkennt das Setup,
# dass das Programm noch läuft, und bittet beim Update ums Schliessen.
APP_MUTEX = "PDFEditor_BE1E55CD-40AB-433A-A70E-B37E59649488"
ORG = "Timo"
OPEN_WINDOWS = []        # alle offenen Fenster (mehrere PDFs gleichzeitig)


def author_name():
    """Windows-Benutzername – wird nur verwendet, wenn der Benutzer «Stempel mit Name» wählt."""
    try:
        import getpass
        return getpass.getuser()
    except Exception:
        return ""


def guess_family(fontname):
    n = (fontname or "").lower()
    if any(k in n for k in ("courier", "mono", "consol", "typewriter")):
        return "mono"
    if any(k in n for k in ("times", "serif", "roman", "georgia", "garamond",
                            "cambria", "book", "minion", "palatino")) and "sans" not in n:
        return "serif"
    return "sans"


# --------------------------------------------------------------------------
# Textblöcke erkennen (Absätze statt Einzelteile)
# --------------------------------------------------------------------------
LIST_MARK = re.compile(r"^\s*(\(?[a-zA-Z0-9]{1,3}[\).]|[•·▪◦‣\-–—*])\s")


def _span_bold(s):
    f = s["font"].lower()
    return bool(s["flags"] & 16) or "bold" in f or "black" in f or "heavy" in f


def _span_italic(s):
    f = s["font"].lower()
    return bool(s["flags"] & 2) or "italic" in f or "oblique" in f


def group_blocks(page_dict):
    """
    Fasst die Textteile einer Seite zu Absätzen zusammen. PDF-Programme zerlegen Text oft in viele
    Einzelteile (z. B. bei Formeln, Hoch-/Tiefzahlen, Schriftwechseln) – hier werden sie wieder zu
    Zeilen und die Zeilen zu Blöcken verbunden.
    """
    spans = []
    for b in page_dict.get("blocks", []):
        for line in b.get("lines", []):
            if abs(line.get("dir", (1, 0))[1]) > 0.01:
                continue            # gedrehten Text nicht bearbeiten
            for s in line["spans"]:
                if s["text"].strip():
                    s = dict(s)
                    s["bbox"] = fz.Rect(s["bbox"])
                    spans.append(s)
    if not spans:
        return []
    # 1) Zeilen: Teile mit gemeinsamer Höhe und kleinem Abstand
    spans.sort(key=lambda s: (s["bbox"].x0))
    lines = []
    for s in spans:
        r, best = s["bbox"], None
        for ln in lines:
            lr = ln["rect"]
            ov = min(r.y1, lr.y1) - max(r.y0, lr.y0)
            gap = max(r.x0 - lr.x1, lr.x0 - r.x1)       # negativ = liegt horizontal innerhalb der Zeile
            if ov >= 0.5 * min(r.height, lr.height) and gap < 2.5 * max(s["size"], ln["size"]):
                if best is None or abs(gap) < abs(best[1]):
                    best = (ln, gap)
        if best:
            ln = best[0]
            ln["spans"].append(s)
            ln["rect"] = ln["rect"] | r
            ln["size"] = max(ln["size"], s["size"])
        else:
            lines.append({"spans": [s], "rect": fz.Rect(r), "size": s["size"]})
    # Einzelne Symbole (z. B. Wurzelzeichen, grosse Klammern) der passenden Textzeile zuordnen
    for ln in [x for x in lines if len(x["spans"]) == 1 and len(x["spans"][0]["text"].strip()) <= 2
               and not x["spans"][0]["text"].strip().isalnum()]:
        r, best = ln["rect"], None
        for o in lines:
            if o is ln or o.get("merged"):
                continue
            orr = o["rect"]
            hgap = max(r.x0 - orr.x1, orr.x0 - r.x1)
            vgap = max(r.y0 - orr.y1, orr.y0 - r.y1)
            if hgap < o["size"] and vgap < 0.6 * o["size"]:
                score = (vgap, hgap)
                if best is None or score < best[0]:
                    best = (score, o)
        if best:
            o = best[1]
            o["spans"].append(ln["spans"][0])
            o["rect"] = o["rect"] | r
            ln["merged"] = True
    lines = [x for x in lines if not x.get("merged")]
    for ln in lines:
        main = max(ln["spans"], key=lambda s: (s["size"], len(s["text"])))
        ln["base"] = main["origin"][1]
        ln["text"] = "".join(s["text"] for s in ln["spans"])
        core = [s["bbox"] for s in ln["spans"] if s["size"] >= 0.88 * ln["size"] and len(s["text"].strip()) > 1]
        ln["core"] = fz.Rect(core[0]) if core else fz.Rect(ln["rect"])
        for c in core[1:]:
            ln["core"] |= c
    # 2) Blöcke: untereinanderliegende Zeilen gleicher Schriftgrösse
    lines.sort(key=lambda ln: (round(ln["rect"].y0, 1), ln["rect"].x0))
    blocks = []
    for ln in lines:
        r, best = ln["rect"], None
        for b in blocks:
            last = b["lines"][-1]
            br = b["rect"]
            gap = ln["core"].y0 - last["core"].y1      # ohne Wurzelzeichen, Hoch-/Tiefzahlen
            hov = min(r.x1, br.x1) - max(r.x0, br.x0)
            ratio = ln["size"] / max(b["size"], 0.1)
            if -0.3 * ln["size"] < gap < 0.75 * b["size"] and hov > 0 and 0.75 < ratio < 1.33 \
                    and not LIST_MARK.match(ln["text"]):
                best = b
        if best:
            best["lines"].append(ln)
            best["rect"] = best["rect"] | r
        else:
            blocks.append({"lines": [ln], "rect": fz.Rect(r), "size": ln["size"]})
    for b in blocks:
        b["spans"] = [s for ln in b["lines"] for s in ln["spans"]]
    return blocks


def extract_block(block):
    """Textblock -> (segs, schriftgrösse, schriftart, fett, kursiv, farbe) für den Bearbeiten-Dialog."""
    weight = {}
    for s in block["spans"]:
        weight[round(s["size"], 1)] = weight.get(round(s["size"], 1), 0) + len(s["text"])
    main = max(weight, key=weight.get)
    dom = max(block["spans"], key=lambda s: len(s["text"]) * (abs(s["size"] - main) < 0.2))
    segs = []

    def add(text, b, i, sc):
        if segs and sc == segs[-1][3] and not any(c.isalpha() for c in text):
            b, i = segs[-1][1], segs[-1][2]     # Satzzeichen/Ziffern übernehmen das Format davor
        if segs and segs[-1][1:] == [b, i, sc]:
            segs[-1][0] += text
        else:
            segs.append([text, b, i, sc])

    width = block["rect"].width
    for li, ln in enumerate(block["lines"]):
        prev = None
        for s in sorted(ln["spans"], key=lambda s: s["bbox"].x0):
            sc = 0
            if s["size"] < 0.88 * main or s["flags"] & 1:
                oy = s["origin"][1]
                if oy < ln["base"] - 0.15 * main:
                    sc = 1
                elif oy > ln["base"] + 0.05 * main:
                    sc = -1
            text = s["text"]
            if prev is not None and s["bbox"].x0 - prev["bbox"].x1 > 0.22 * main \
                    and not prev["text"].endswith(" ") and not text.startswith(" "):
                add(" ", False, False, 0)
            add(text, _span_bold(s), _span_italic(s), sc)
            prev = s
        if li + 1 < len(block["lines"]):
            nxt = block["lines"][li + 1]
            cur = segs[-1][0] if segs else ""
            if cur.endswith("-"):
                continue
            if ln["rect"].x1 < block["rect"].x0 + 0.88 * width or LIST_MARK.match(nxt["text"]):
                add("\n", False, False, 0)
            elif not cur.endswith(" "):
                add(" ", False, False, 0)
    # Leerzeichen am Rand entfernen
    if segs:
        segs[0][0] = segs[0][0].lstrip()
        segs[-1][0] = segs[-1][0].rstrip()
    segs = [s for s in segs if s[0]]
    # ursprünglicher Zeilenabstand (damit der geänderte Block gleich aussieht)
    bases = [ln["base"] for ln in block["lines"]]
    gap = 1.25
    if len(bases) > 1:
        gap = min(max((bases[-1] - bases[0]) / (len(bases) - 1) / main, 0.9), 2.5)
    return dict(segs=segs, size=main, font=dom["font"], color=dom["color"], line_gap=gap)


def scaled_box_data(d, new_size):
    """Textfeld-Daten für eine neue Schriftgrösse: Breite/Höhe wachsen bzw. schrumpfen im gleichen Verhältnis."""
    d = dict(d)
    old = float(d.get("size") or 12)
    f = new_size / max(old, 0.1)
    d["size"] = new_size
    if d.get("kind") == "text" and d.get("wrap"):
        pad = bx.PAD + (d.get("border_width", 1) if d.get("border") else 0)
        d["w"] = max(12.0, (float(d.get("w", 100)) - 2 * pad) * f + 2 * pad)
        if d.get("h", 1) > 1:
            d["h"] = max(8.0, (float(d["h"]) - 2 * pad) * f + 2 * pad)
    return d


class Obj:
    """Auswählbares Objekt auf einer Seite: Textfeld/Formel ('box') oder Bild/Stempel/Unterschrift ('img')."""
    __slots__ = ("kind", "key", "rect", "box")

    def __init__(self, kind, key, rect, box=None):
        self.kind, self.key, self.rect, self.box = kind, key, fz.Rect(rect), box

    @property
    def label(self):
        if self.kind == "img":
            return "Bild"
        k = self.box.data["kind"]
        if k == "image":
            return self.box.data.get("label", "Bild")
        return "Formel" if k == "formula" else "Textfeld"

    @property
    def is_image(self):
        return self.kind == "img" or self.box.data["kind"] == "image"

    @property
    def editable(self):
        """Per Doppelklick bearbeitbar (Text oder Formel)."""
        return self.kind == "box" and self.box.data["kind"] in ("text", "formula")


class Snap(bytes):
    """Rückgängig-Schritt: PDF-Daten + Schwärzungs-Zustand (welche Flächen/Begriffe geschwärzt sind)."""
    meta = None


def _setting_float(settings, key, default, lo, hi):
    """Zahl aus den Einstellungen – ungültige/manipulierte Werte führen nie zum Absturz."""
    try:
        v = float(settings.value(key, default))
        return min(max(v, lo), hi) if v == v else default
    except (TypeError, ValueError):
        return default


def _setting_color(settings, key, default):
    v = settings.value(key, default)
    return v if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) else default


def unrotated_rect(page):
    """Seitenfläche in ungedrehten Koordinaten (wie Text-/Anmerkungskoordinaten)."""
    return (page.rect * page.derotation_matrix).normalize()


def qcolor_to_pdf(c):
    c = QColor(c)
    return (c.redF(), c.greenF(), c.blueF())


def pdf_to_hex(rgb):
    return QColor.fromRgbF(*rgb).name()


def color_icon(color, size=16):
    return swatch_icon(color, size)


def app_icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#d93025"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(6, 2, 52, 60, 8, 8)
    p.setBrush(QColor("#ffeb3b"))
    p.drawRect(14, 26, 36, 10)
    p.setPen(QPen(QColor("white"), 4))
    p.drawLine(16, 16, 48, 16)
    p.drawLine(16, 46, 40, 46)
    p.end()
    return QIcon(pm)


# --------------------------------------------------------------------------
# Werkzeuge
# --------------------------------------------------------------------------
(T_VIEW, T_SELECT, T_EDIT, T_ADD, T_TEXTBOX, T_HIGHLIGHT, T_UNDERLINE, T_STRIKE, T_NOTE,
 T_INK, T_RECT, T_ELLIPSE, T_LINE, T_ARROW, T_IMAGE, T_SIGN, T_STAMP, T_REDACT, T_FORM,
 T_ERASE) = range(20)
T_FORMULA = 20
T_HLPEN = 21          # Freihand-Leuchtstift
T_REDACT_TEXT = 22    # Text schwärzen (Text wie beim Markieren auswählen)

MARK_TOOLS = (T_HIGHLIGHT, T_UNDERLINE, T_STRIKE)
REDACT_TOOLS = (T_REDACT_TEXT, T_REDACT)        # Text schwärzen / Bereich schwärzen
TEXTSEL_TOOLS = MARK_TOOLS + (T_SELECT, T_REDACT_TEXT)
RECT_TOOLS = (T_TEXTBOX, T_RECT, T_ELLIPSE, T_IMAGE, T_SIGN, T_STAMP, T_REDACT, T_FORM)
LINE_TOOLS = (T_LINE, T_ARROW)
BOX_TOOLS = (T_EDIT, T_ADD, T_TEXTBOX, T_FORMULA)
# Werkzeuge, mit denen sich Textfelder, Formeln und Bilder auswählen/verschieben/vergrössern lassen
OBJ_TOOLS = (T_VIEW, T_EDIT, T_ADD, T_TEXTBOX, T_FORMULA, T_IMAGE, T_SIGN, T_STAMP)
FREEHAND_TOOLS = (T_INK, T_HLPEN)
SHAPE_TOOLS = (T_RECT, T_ELLIPSE, T_LINE, T_ARROW)
PEN_TOOLS = (T_INK,) + SHAPE_TOOLS

# (Werkzeug, Menütext, Kurztext Werkzeugleiste, Taste, Hinweis)
TOOLS = [
    (T_VIEW, "Lesen / Verschieben", "✋ Lesen", "V",
     "Lesen: Ziehen verschiebt die Seite, Strg+Mausrad zoomt. Textfelder/Bilder: Klick = auswählen, ziehen = "
     "verschieben, Doppelklick = bearbeiten, Entf = löschen."),
    (T_SELECT, "Text auswählen & kopieren", "⌶ Auswahl", "A",
     "Text auswählen: Über den Text ziehen, dann Strg+C zum Kopieren."),
    (T_EDIT, "Text bearbeiten", "✎ Bearbeiten", "T",
     "Text bearbeiten: Auf einen Textblock klicken, um ihn zu ändern. Textfelder: Klick = auswählen, "
     "ziehen = verschieben, Rand/Ecke = Grösse, Doppelklick = bearbeiten."),
    (T_ADD, "Text hinzufügen", "T+ Text", "N",
     "Text hinzufügen: An die gewünschte Stelle klicken – beliebige Zeichen, Hoch-/Tiefzahlen (x^y, a_n). "
     "Vorhandene Felder: Klick = auswählen, ziehen = verschieben, Doppelklick = bearbeiten."),
    (T_TEXTBOX, "Textfeld (mit Umbruch, Rahmen)", "▭ Textfeld", "X",
     "Textfeld: Rechteck aufziehen (oder klicken) – Text wird umgebrochen. Vorhandene Felder: ziehen = "
     "verschieben, Rand/Ecke (ausgewählt) = Grösse, Doppelklick = bearbeiten."),
    (T_FORMULA, "Formel", "∑ Formel", "Z",
     "Formel: An die gewünschte Stelle klicken (Brüche, Wurzeln, Hoch-/Tiefzahlen, Symbole). "
     "Vorhandene Formeln: ziehen = verschieben, Ecke = grösser/kleiner, Doppelklick = bearbeiten."),
    (T_HIGHLIGHT, "Markieren", "🖍 Markieren", "M", "Markieren: Mit gedrückter Maustaste über den Text ziehen."),
    (T_UNDERLINE, "Unterstreichen", "U̲ Unterstreichen", "U", "Unterstreichen: Über den Text ziehen."),
    (T_STRIKE, "Durchstreichen", "S̶ Durchstreichen", "D", "Durchstreichen: Über den Text ziehen."),
    (T_NOTE, "Notiz / Kommentar", "💬 Notiz", "K", "Notiz: An die gewünschte Stelle klicken."),
    (T_INK, "Freihand zeichnen", "✒ Freihand", "P", "Freihand: Mit gedrückter Maustaste zeichnen."),
    (T_HLPEN, "Leuchtstift (Freihand)", "🖍 Leuchtstift", "H",
     "Leuchtstift: Mit gedrückter Maustaste frei markieren (durchscheinend; Farbe und Breite oben wählbar)."),
    (T_RECT, "Rechteck", "▢ Rechteck", "R", "Rechteck: Aufziehen."),
    (T_ELLIPSE, "Ellipse / Kreis", "◯ Ellipse", "O", "Ellipse: Aufziehen."),
    (T_LINE, "Linie", "╱ Linie", "L", "Linie: Von Start- zu Endpunkt ziehen."),
    (T_ARROW, "Pfeil", "➜ Pfeil", "W", "Pfeil: Von Start- zu Endpunkt ziehen."),
    (T_IMAGE, "Bild einfügen", "🖼 Bild", "B", "Bild: Klicken oder Rechteck aufziehen, um das Bild zu platzieren."),
    (T_SIGN, "Unterschrift", "✍ Unterschrift", "S",
     "Unterschrift: Klicken oder Rechteck aufziehen, um die Unterschrift zu platzieren."),
    (T_STAMP, "Stempel", "🔖 Stempel", "G", "Stempel: An die gewünschte Stelle klicken."),
    (T_REDACT_TEXT, "Text schwärzen", "⬛ Text schwärzen", "J",
     "Text schwärzen: Über den Text ziehen = genau diese Buchstaben zur Schwärzung MARKIEREN (auch Teile eines Wortes) "
     "(Vorschau, Inhalt noch unverändert). Endgültig entfernen: «⬛ Anwenden» bzw. Strg+Shift+Q."),
    (T_REDACT, "Bereich schwärzen", "⬛ Bereich schwärzen", "Q",
     "Bereich schwärzen: Bereich aufziehen = zur Schwärzung MARKIEREN (Vorschau, Inhalt noch unverändert). "
     "Endgültig entfernen: «⬛ Anwenden» bzw. Strg+Shift+Q."),
    (T_FORM, "Formularfeld erstellen", "☐ Formularfeld", "F", "Formularfeld: Rechteck für das Feld aufziehen."),
    (T_ERASE, "Radierer (Anmerkung entfernen)", "⌫ Radierer", "E",
     "Radierer: Auf eine Markierung, Notiz, Zeichnung, Stempel oder ein Formularfeld klicken."),
]
TOOL_HINTS = {t[0]: t[4] for t in TOOLS}

MARK_COLORS = [("Gelb", "#ffeb3b"), ("Grün", "#7ee07e"), ("Blau", "#7cc4ff"),
               ("Pink", "#ff8ad8"), ("Orange", "#ffb74d"), ("Rot", "#ff6b6b")]
PEN_COLORS = [("Rot", "#d32f2f"), ("Blau", "#1a4fd6"), ("Schwarz", "#000000"),
              ("Grün", "#2e7d32"), ("Orange", "#ef6c00"), ("Violett", "#7b1fa2")]

ANNOT_NAMES = {
    fz.PDF_ANNOT_HIGHLIGHT: "Markierung", fz.PDF_ANNOT_UNDERLINE: "Unterstrichen",
    fz.PDF_ANNOT_STRIKE_OUT: "Durchgestrichen", fz.PDF_ANNOT_SQUIGGLY: "Wellenlinie",
    fz.PDF_ANNOT_TEXT: "Notiz", fz.PDF_ANNOT_FREE_TEXT: "Textkommentar",
    fz.PDF_ANNOT_INK: "Freihand", fz.PDF_ANNOT_SQUARE: "Rechteck", fz.PDF_ANNOT_CIRCLE: "Ellipse",
    fz.PDF_ANNOT_LINE: "Linie", fz.PDF_ANNOT_STAMP: "Stempel / Bild",
    fz.PDF_ANNOT_POLYGON: "Polygon", fz.PDF_ANNOT_POLY_LINE: "Polylinie",
    fz.PDF_ANNOT_FILE_ATTACHMENT: "Dateianhang", fz.PDF_ANNOT_CARET: "Einfügemarke",
}


# --------------------------------------------------------------------------
# Seitenansicht
# --------------------------------------------------------------------------
class PdfView(QGraphicsView):
    GAP = 14          # Abstand zwischen Seiten in PDF-Punkten
    MARGIN = 20

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QColor("#525659"))
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setRenderHint(QPainter.Antialiasing)
        self.setMouseTracking(True)
        self.setAcceptDrops(False)
        self.zoom = 1.0
        self.items, self.rects = [], []
        self.rendered = {}
        self.overlay, self.sel_items, self.search_items = [], [], []
        self.drag_start = None
        self.obj_drag = None              # (pno, obj, start_scene, griff)
        self.obj_sel = None               # (pno, kind, key) – ausgewähltes Objekt
        self.obj_items = []
        self.ink_points = []
        self.tool = T_VIEW
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.timeout.connect(self.render_visible)
        self.verticalScrollBar().valueChanged.connect(self._scrolled)
        self.horizontalScrollBar().valueChanged.connect(lambda _: self.schedule_render())

    @property
    def doc(self):
        return self.win.doc

    # ---------- Aufbau ----------
    def rebuild(self, keep_position=True):
        center = self.mapToScene(self.viewport().rect().center()) if keep_position else None
        self.scene().clear()
        self.items, self.rects, self.overlay, self.sel_items, self.search_items = [], [], [], [], []
        self.obj_items = []
        self.mark_items = {}
        self.rendered = {}
        if not self.doc:
            self.obj_sel = None
            return
        sc, z = self.scene(), self.zoom
        maxw = max(p.rect.width for p in self.doc) * z
        y = self.MARGIN
        for page in self.doc:
            w, h = page.rect.width * z, page.rect.height * z
            x = self.MARGIN + (maxw - w) / 2
            r = QRectF(x, y, w, h)
            sh = sc.addRect(r.translated(3, 3), QPen(Qt.NoPen), QBrush(QColor(0, 0, 0, 80)))
            sh.setZValue(-2)
            bk = sc.addRect(r, QPen(Qt.NoPen), QBrush(QColor("#2b2b2b") if self.win.night_pages else Qt.white))
            bk.setZValue(-1)
            item = QGraphicsPixmapItem()
            item.setPos(x, y)
            item.setTransformationMode(Qt.SmoothTransformation)
            sc.addItem(item)
            self.items.append(item)
            self.rects.append(r)
            y += h + self.GAP * z
        sc.setSceneRect(0, 0, maxw + 2 * self.MARGIN, y + self.MARGIN - self.GAP * z)
        if center is not None:
            self.centerOn(center)
        self.win.redraw_search_hits()
        self.draw_obj_selection()
        self.schedule_render()

    def schedule_render(self):
        self._render_timer.start(15)

    def _scrolled(self, _):
        self.schedule_render()
        self.win.on_view_scrolled(self.current_page())

    def render_visible(self):
        if not self.doc or not self.rects:
            return
        vis = self.mapToScene(self.viewport().rect()).boundingRect()
        visible = [i for i, r in enumerate(self.rects) if r.intersects(vis)]
        if not visible:
            return
        lo, hi = max(0, visible[0] - 1), min(len(self.rects) - 1, visible[-1] + 1)
        for i in range(lo, hi + 1):
            if self.rendered.get(i) != self.zoom:
                self.render_page(i)
        for i in list(self.rendered):
            if i < lo - 6 or i > hi + 6:
                self.items[i].setPixmap(QPixmap())
                del self.rendered[i]

    def render_page(self, pno):
        self.rendered[pno] = self.zoom        # auch bei Fehler nicht endlos neu versuchen
        try:
            page = self.doc[pno]
            dpr = self.devicePixelRatioF()
            want = self.zoom * dpr
            scale = sec.safe_scale(page.rect, want)      # Speicherschutz bei riesigen Seiten
            if scale <= 0:
                return
            pix = page.get_pixmap(matrix=fz.Matrix(scale, scale), alpha=False, annots=True)
            if self.win.night_pages:
                pix.invert_irect(pix.irect)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
            qp = QPixmap.fromImage(img)
            qp.setDevicePixelRatio(dpr * scale / want)   # gleiche Anzeigegrösse, ggf. geringere Schärfe
            self.items[pno].setPixmap(qp)
            self.draw_marks(pno)
        except Exception:
            self.items[pno].setPixmap(QPixmap())
            self.win.statusBar().showMessage("Seite %d konnte nicht angezeigt werden (beschädigter Inhalt)."
                                             % (pno + 1), 6000)

    def draw_marks(self, pno):
        """Schwärzungs-Markierungen (Vorschau) deutlich hervorheben: dunkel schraffiert, rot gestrichelt."""
        for it in getattr(self, "mark_items", {}).pop(pno, []):
            if it.scene() is self.scene():
                self.scene().removeItem(it)
        if not self.win.mark_count(pno):
            return
        items = []
        for r in self.win.marks(pno):
            sr = self.to_scene(pno, r)
            a = self.scene().addRect(sr, QPen(Qt.NoPen), QBrush(QColor(0, 0, 0, 110)))
            b = self.scene().addRect(sr, QPen(QColor("#d93025"), 2, Qt.DashLine),
                                     QBrush(QColor(255, 255, 255, 90), Qt.BDiagPattern))
            for it in (a, b):
                it.setZValue(6)
                items.append(it)
        self.mark_items[pno] = items

    def refresh_page(self, pno):
        self.rendered.pop(pno, None)
        if 0 <= pno < len(self.items):
            self.render_page(pno)

    # ---------- Koordinaten ----------
    def page_at(self, scene_pt):
        for i, r in enumerate(self.rects):
            if r.contains(scene_pt):
                return i
        return None

    def to_pdf(self, pno, scene_pt):
        """Szenenpunkt -> (unrotierter) PDF-Punkt."""
        r = self.rects[pno]
        p = fz.Point((scene_pt.x() - r.x()) / self.zoom, (scene_pt.y() - r.y()) / self.zoom)
        return p * self.doc[pno].derotation_matrix

    def to_scene(self, pno, rect):
        rr = (fz.Rect(rect) * self.doc[pno].rotation_matrix).normalize()
        o, z = self.rects[pno], self.zoom
        return QRectF(o.x() + rr.x0 * z, o.y() + rr.y0 * z, rr.width * z, rr.height * z)

    def pt_to_scene(self, pno, pt):
        p = fz.Point(pt) * self.doc[pno].rotation_matrix
        o = self.rects[pno]
        return QPointF(o.x() + p.x * self.zoom, o.y() + p.y * self.zoom)

    def current_page(self):
        if not self.rects:
            return 0
        vis = self.mapToScene(self.viewport().rect()).boundingRect()
        best, area = 0, -1
        for i, r in enumerate(self.rects):
            inter = r.intersected(vis)
            a = inter.width() * inter.height() if not inter.isEmpty() else 0
            if a > area:
                best, area = i, a
            elif area > 0 and a == 0 and i > best:
                break
        return best

    def goto_page(self, pno, rect=None):
        if not (0 <= pno < len(self.rects)):
            return
        if rect is not None:
            self.centerOn(self.to_scene(pno, rect).center())
        else:
            self.verticalScrollBar().setValue(int(self.rects[pno].top() - self.MARGIN / 2))

    # ---------- Zoom ----------
    def set_zoom(self, z, anchor_view_pt=None):
        z = max(0.1, min(8.0, z))
        if abs(z - self.zoom) < 1e-4 or not self.doc:
            self.zoom = z
            return
        if anchor_view_pt is None:
            anchor_view_pt = self.viewport().rect().center()
        scene_pt = self.mapToScene(anchor_view_pt)
        ratio = z / self.zoom
        self.zoom = z
        self.rebuild(keep_position=False)
        now = self.mapFromScene(QPointF(scene_pt.x() * ratio, scene_pt.y() * ratio))
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + now.x() - anchor_view_pt.x())
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + now.y() - anchor_view_pt.y())
        self.win.on_zoom_changed()

    def fit_width(self):
        if not self.doc:
            return
        maxw = max(p.rect.width for p in self.doc)
        self.set_zoom((self.viewport().width() - 2 * self.MARGIN - 4) / maxw)

    def fit_page(self):
        if not self.doc:
            return
        p = self.doc[self.current_page()].rect
        self.set_zoom(min((self.viewport().width() - 2 * self.MARGIN) / p.width,
                          (self.viewport().height() - 2 * self.MARGIN) / p.height))

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.set_zoom(self.zoom * (1.15 if e.angleDelta().y() > 0 else 1 / 1.15), e.position().toPoint())
            e.accept()
        else:
            super().wheelEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.schedule_render()

    # ---------- Overlays ----------
    def clear_overlay(self):
        for it in self.overlay:
            if it.scene() is self.scene():
                self.scene().removeItem(it)
        self.overlay = []

    def clear_selection(self):
        for it in self.sel_items:
            if it.scene() is self.scene():
                self.scene().removeItem(it)
        self.sel_items = []

    def _add(self, item, persist=False):
        item.setZValue(10)
        (self.sel_items if persist else self.overlay).append(item)
        return item

    def add_overlay_rect(self, srect, pen, brush=Qt.NoBrush, persist=False):
        b = brush if isinstance(brush, QBrush) else QBrush(brush)
        return self._add(self.scene().addRect(srect, pen, b), persist)

    def set_tool(self, tool):
        self.tool = tool
        self.clear_overlay()
        if tool != T_SELECT:
            self.clear_selection()
        self.setDragMode(QGraphicsView.ScrollHandDrag if tool == T_VIEW else QGraphicsView.NoDrag)
        if tool not in OBJ_TOOLS and self.obj_sel is not None:
            self.select_obj(None)
        self.viewport().setCursor(self.tool_cursor())

    def tool_cursor(self):
        t = self.tool
        if t == T_VIEW:
            return Qt.OpenHandCursor
        if t in (T_EDIT, T_ADD) or t in TEXTSEL_TOOLS:
            return Qt.IBeamCursor
        if t == T_ERASE:
            return Qt.PointingHandCursor
        return Qt.CrossCursor

    def _pen(self):
        if self.tool == T_HLPEN:
            c = QColor(self.win.mark_color)
            c.setAlpha(120)
            return QPen(c, max(1.0, self.win.hl_width * self.zoom), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        c = QColor(self.win.pen_color)
        return QPen(c, max(1.0, self.win.pen_width * self.zoom), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    # ---------- Textfelder: Griffe zum Verschieben / Grösse ändern ----------
    HANDLE_CURSORS = {"l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor, "t": Qt.SizeVerCursor,
                      "b": Qt.SizeVerCursor, "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
                      "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor, "move": Qt.SizeAllCursor}

    def obj_handle(self, pno, sp):
        """Objekt unter dem Mauszeiger -> (obj, griff) oder (None, None).
        griff: 'move' (innen) oder – nur beim ausgewählten Objekt – Kante/Ecke 'l','r','t','b','tl','tr','bl','br'."""
        if pno is None or self.tool not in OBJ_TOOLS or not self.doc:
            return None, None
        tol = 6.0                                 # Bildschirmpunkte um die Kante
        objs = self.win.objects(pno)
        sel = self.obj_sel if self.obj_sel is not None and self.obj_sel[0] == pno else None
        if sel is not None:                        # Griffe des ausgewählten Objekts haben Vorrang
            objs = [o for o in objs if o.key != sel[2]] + [o for o in objs if o.key == sel[2]]
        for obj in reversed(objs):                # oberstes zuerst
            r = self.to_scene(pno, obj.rect)
            if sel is not None and obj.key == sel[2] and obj.kind == sel[1]:
                if not r.adjusted(-tol, -tol, tol, tol).contains(sp):
                    continue
                near_l, near_r = abs(sp.x() - r.left()) <= tol, abs(sp.x() - r.right()) <= tol
                near_t, near_b = abs(sp.y() - r.top()) <= tol, abs(sp.y() - r.bottom()) <= tol
                v = "t" if near_t else ("b" if near_b else "")
                h = "l" if near_l else ("r" if near_r else "")
                return obj, (v + h) or "move"
            if r.contains(sp):
                return obj, "move"
        return None, None

    # ---------- Auswahl (Textfeld / Formel / Bild) ----------
    def select_obj(self, pno, obj=None):
        self.obj_sel = None if pno is None or obj is None else (pno, obj.kind, obj.key)
        self.draw_obj_selection()
        self.win.on_obj_selection()

    def selected_obj(self):
        """(pno, obj) des ausgewählten Objekts oder None (prüft, ob es noch existiert)."""
        if self.obj_sel is None or not self.doc:
            return None
        pno, kind, key = self.obj_sel
        if pno >= self.doc.page_count:
            return None
        obj = next((o for o in self.win.objects(pno) if o.kind == kind and o.key == key), None)
        return (pno, obj) if obj is not None else None

    def draw_obj_selection(self):
        for it in self.obj_items:
            if it.scene() is self.scene():
                self.scene().removeItem(it)
        self.obj_items = []
        sel = self.selected_obj()
        if sel is None:
            self.obj_sel = None
            return
        if sel[0] >= len(self.rects):
            return
        self.obj_items = self.draw_box_frame(self.to_scene(sel[0], sel[1].rect), handles=True, persist=True)

    @staticmethod
    def resized_rect(r, handle, d):
        """Szenen-Rechteck r mit Griff um d verändert (Mindestgrösse 12 × 8)."""
        x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
        if "l" in handle:
            x0 = min(x0 + d.x(), x1 - 12)
        if "r" in handle:
            x1 = max(x1 + d.x(), x0 + 12)
        if "t" in handle:
            y0 = min(y0 + d.y(), y1 - 8)
        if "b" in handle:
            y1 = max(y1 + d.y(), y0 + 8)
        return QRectF(x0, y0, x1 - x0, y1 - y0)

    def scene_to_view_rect(self, pno, r):
        """Szenen-Rechteck -> Rechteck in Ansichtskoordinaten der Seite (PDF-Punkte, gedrehte Seite)."""
        o, z = self.rects[pno], self.zoom
        return fz.Rect((r.left() - o.x()) / z, (r.top() - o.y()) / z,
                       (r.right() - o.x()) / z, (r.bottom() - o.y()) / z)

    def draw_box_frame(self, r, active=False, handles=True, persist=False):
        """Rahmen (und Griffe) um ein Objekt. persist=True: bleibt stehen (Auswahl)."""
        items = []
        sc = self.scene()

        def add(item):
            item.setZValue(11 if persist else 10)
            items.append(item)
            if not persist:
                self.overlay.append(item)
        pen = QPen(QColor("#1e8e3e"), 1.5, Qt.SolidLine if persist else Qt.DashLine)
        add(sc.addRect(r, pen, QBrush(QColor(30, 142, 62, 35 if active else (14 if persist else 28)))))
        if handles:
            s = 8.0
            for x in (r.left(), r.center().x(), r.right()):
                for y in (r.top(), r.center().y(), r.bottom()):
                    if x == r.center().x() and y == r.center().y():
                        continue
                    add(sc.addRect(QRectF(x - s / 2, y - s / 2, s, s), QPen(QColor("#1e8e3e"), 1.2),
                                   QBrush(QColor("white"))))
        return items

    def hover_glow(self, r):
        """Leichtes Aufleuchten beim Darüberfahren (ohne Griffe, ohne Aktion)."""
        it = self.scene().addRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), QPen(QColor(30, 142, 62, 200), 2),
                                  QBrush(QColor(30, 142, 62, 30)))
        it.setZValue(9)
        self.overlay.append(it)

    # ---------- Maus ----------
    def mousePressEvent(self, e):
        if not self.doc:
            return super().mousePressEvent(e)
        sp = self.mapToScene(e.position().toPoint())
        pno = self.page_at(sp)
        if e.button() == Qt.RightButton and pno is not None:
            self.win.context_menu(pno, self.to_pdf(pno, sp), e.globalPosition().toPoint())
            return
        if e.button() != Qt.LeftButton or pno is None:
            return super().mousePressEvent(e)
        pt = self.to_pdf(pno, sp)
        t = self.tool
        if t in OBJ_TOOLS:
            obj, handle = self.obj_handle(pno, sp)
            if obj is not None:          # Objekt: Klick = auswählen, ziehen = verschieben/Grösse
                self.setFocus()
                self.select_obj(pno, obj)
                self.obj_drag = (pno, obj, sp, handle)
                return
            if self.obj_sel is not None:
                self.select_obj(None)
        if t == T_VIEW:
            if self.win.click_in_view(pno, pt):
                return
            return super().mousePressEvent(e)
        if t == T_FORMULA:
            self.win.add_formula_at(pno, pt)
            return
        if t in TEXTSEL_TOOLS or t in RECT_TOOLS or t in LINE_TOOLS:
            if t == T_SELECT:
                self.clear_selection()
                self.win.selected_text = ""
            self.drag_start = (pno, pt, sp)
        elif t in FREEHAND_TOOLS:
            self.drag_start = (pno, pt, sp)
            self.ink_points = [pt]
        elif t == T_EDIT:
            self.clear_overlay()
            self.win.edit_text_at(pno, pt)
        elif t == T_ADD:
            self.win.add_text_at(pno, pt)
        elif t == T_NOTE:
            self.win.add_note_at(pno, pt)
        elif t == T_ERASE:
            self.clear_overlay()
            self.win.erase_at(pno, pt)

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        if not self.doc:
            return
        sp = self.mapToScene(e.position().toPoint())
        t = self.tool
        if self.obj_drag is not None:
            pno, obj, ssp, handle = self.obj_drag
            self.clear_overlay()
            if (sp - ssp).manhattanLength() <= 3:
                return
            r = self.drag_rect(pno, obj, handle, sp - ssp)
            self.draw_box_frame(r, active=True, handles=False)
            self.viewport().setCursor(self.HANDLE_CURSORS[handle])
            if handle != "move":
                vr = self.scene_to_view_rect(pno, r)
                self.win.statusBar().showMessage("Grösse: %.0f × %.0f pt" % (vr.width, vr.height))
            return
        if self.drag_start is not None:
            pno, start, ssp = self.drag_start
            end = self.to_pdf(pno, sp)
            self.clear_overlay()
            if t == T_REDACT_TEXT:          # Vorschau wie beim Bereich schwärzen (dunkel, roter Rahmen), zeichengenau
                for r in self.win.select_char_lines(pno, start, end):
                    self.add_overlay_rect(self.to_scene(pno, r), QPen(QColor("#d32f2f"), 1.5, Qt.DashLine),
                                          QColor(0, 0, 0, 120))
            elif t in TEXTSEL_TOOLS:
                c = QColor(self.win.mark_color if t != T_SELECT else "#4a90e2")
                c.setAlpha(110 if t != T_SELECT else 80)
                for r in self.win.select_lines(pno, start, end):
                    self.add_overlay_rect(self.to_scene(pno, r), QPen(Qt.NoPen), c)
            elif t in FREEHAND_TOOLS:
                self.ink_points.append(end)
                path = QPainterPath(self.pt_to_scene(pno, self.ink_points[0]))
                for p in self.ink_points[1:]:
                    path.lineTo(self.pt_to_scene(pno, p))
                self._add(self.scene().addPath(path, self._pen()))
            elif t in LINE_TOOLS:
                a, b = self.pt_to_scene(pno, start), self.pt_to_scene(pno, end)
                self._add(self.scene().addLine(a.x(), a.y(), b.x(), b.y(), self._pen()))
            elif t in RECT_TOOLS:
                r = QRectF(ssp, sp).normalized().intersected(self.rects[pno])
                if t == T_ELLIPSE:
                    self._add(self.scene().addEllipse(r, self._pen()))
                elif t == T_RECT:
                    self._add(self.scene().addRect(r, self._pen()))
                elif t == T_REDACT:
                    self.add_overlay_rect(r, QPen(QColor("#d32f2f"), 1.5, Qt.DashLine), QColor(0, 0, 0, 120))
                else:
                    self.add_overlay_rect(r, QPen(QColor("#1a73e8"), 1.5, Qt.DashLine), QColor(26, 115, 232, 30))
            return
        pno = self.page_at(sp)
        self.clear_overlay()
        if pno is None:
            return
        pt = self.to_pdf(pno, sp)
        obj, handle = self.obj_handle(pno, sp)
        self.viewport().setCursor(self.HANDLE_CURSORS[handle] if obj is not None else self.tool_cursor())
        if obj is not None:
            sel = self.obj_sel is not None and self.obj_sel[0] == pno and self.obj_sel[2] == obj.key
            if not sel:
                self.hover_glow(self.to_scene(pno, obj.rect))
            edit = "Doppelklick = bearbeiten · " if obj.editable else ""
            self.setToolTip("%s: Klick = auswählen (Entf = löschen) · %sziehen = verschieben%s"
                            % (obj.label, edit, " · Rand/Ecke = Grösse" if sel else "")
                            if handle == "move" else "Ziehen = Grösse ändern")
        elif t == T_EDIT:
            self.setToolTip("")
            blk = self.win.block_at(pno, pt)
            if blk:
                self.add_overlay_rect(self.to_scene(pno, blk["rect"]), QPen(QColor("#1a73e8"), 1.5),
                                      QColor(26, 115, 232, 30))
        elif t == T_ERASE:
            hit = self.win.erasable_at(pno, pt)
            if hit is not None:
                self.add_overlay_rect(self.to_scene(pno, hit[1]), QPen(QColor("#d93025"), 2, Qt.DashLine))
        elif t == T_VIEW:
            tip = self.win.tooltip_at(pno, pt)
            if tip:
                QToolTip.showText(e.globalPosition().toPoint(), tip, self)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if self.obj_drag is not None and e.button() == Qt.LeftButton:
            pno, obj, ssp, handle = self.obj_drag
            self.obj_drag = None
            self.clear_overlay()
            sp = self.mapToScene(e.position().toPoint())
            d = sp - ssp
            if d.manhattanLength() <= 3:          # nur ausgewählt
                self.win.statusBar().showMessage(
                    "%s ausgewählt – Entf = löschen · %sziehen = verschieben · Rand/Ecke = Grösse · "
                    "+ / − = %s · Pfeiltasten = fein verschieben"
                    % (obj.label, "Doppelklick = bearbeiten · " if obj.editable else "",
                       "Schrift grösser/kleiner" if obj.editable and obj.box.data["kind"] == "text"
                       else "grösser/kleiner"), 8000)
                return
            if handle == "move":
                self.win.move_object(pno, obj, d.x() / self.zoom, d.y() / self.zoom)
            else:
                r = self.drag_rect(pno, obj, handle, d)
                self.win.resize_object(pno, obj, self.scene_to_view_rect(pno, r), handle)
            return
        if self.drag_start is None or e.button() != Qt.LeftButton:
            return
        pno, start, ssp = self.drag_start
        self.drag_start = None
        self.clear_overlay()
        sp = self.mapToScene(e.position().toPoint())
        end = self.to_pdf(pno, sp)
        t = self.tool
        moved = (sp - ssp).manhattanLength() > 4
        if t == T_SELECT:
            self.win.select_text(pno, start, end)
        elif t in MARK_TOOLS:
            self.win.add_mark(pno, start, end, t)
        elif t == T_REDACT_TEXT:
            self.win.mark_text_redaction(pno, start, end)
        elif t in FREEHAND_TOOLS:
            pts, self.ink_points = self.ink_points + [end], []
            self.win.add_ink(pno, pts, highlighter=(t == T_HLPEN))
        elif t in LINE_TOOLS:
            if moved:
                self.win.add_line(pno, start, end, arrow=(t == T_ARROW))
        elif t in RECT_TOOLS:
            r = fz.Rect(start, end).normalize() & unrotated_rect(self.doc[pno])
            self.win.finish_rect(t, pno, r if moved else None, start)


    def drag_rect(self, pno, obj, handle, d):
        """Neues Szenen-Rechteck beim Ziehen. Bilder behalten an den Ecken ihr Seitenverhältnis."""
        r = self.to_scene(pno, obj.rect)
        if handle == "move":
            return r.translated(d)
        n = self.resized_rect(r, handle, d)
        if obj.is_image and len(handle) == 2 and r.width() > 0 and r.height() > 0:
            f = max(n.width() / r.width(), n.height() / r.height())
            w, h = r.width() * f, r.height() * f
            x = r.right() - w if "l" in handle else r.left()
            y = r.bottom() - h if "t" in handle else r.top()
            n = QRectF(x, y, w, h)
        return n

    def mouseDoubleClickEvent(self, e):
        if not self.doc or e.button() != Qt.LeftButton:
            return super().mouseDoubleClickEvent(e)
        sp = self.mapToScene(e.position().toPoint())
        pno = self.page_at(sp)
        obj, _ = self.obj_handle(pno, sp)
        if obj is not None:
            self.obj_drag = None
            self.clear_overlay()
            self.win.edit_object(pno, obj)
            return
        self.mousePressEvent(e)

    def keyPressEvent(self, e):
        if self.obj_sel is not None and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            k = e.key()
            sel = self.selected_obj()
            if sel is None:
                self.select_obj(None)
                return super().keyPressEvent(e)
            if k == Qt.Key_Escape:
                self.select_obj(None)
                return
            if e.text() in ("+", "-") or k in (Qt.Key_Plus, Qt.Key_Minus):
                self.win.scale_object(sel[0], sel[1], 1 if (e.text() == "+" or k == Qt.Key_Plus) else -1)
                return
            if k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
                step = 10.0 if e.modifiers() & Qt.ShiftModifier else 1.0
                dx = {Qt.Key_Left: -step, Qt.Key_Right: step}.get(k, 0.0)
                dy = {Qt.Key_Up: -step, Qt.Key_Down: step}.get(k, 0.0)
                self.win.move_object(sel[0], sel[1], dx, dy)
                return
            if k in (Qt.Key_Return, Qt.Key_Enter):
                self.win.edit_object(*sel)
                return
        super().keyPressEvent(e)


# --------------------------------------------------------------------------
# Seitenleiste (Miniaturen) mit Drag & Drop
# --------------------------------------------------------------------------
class ThumbList(QListWidget):
    orderChanged = Signal()
    filesDropped = Signal(list, int)
    THUMB_W, THUMB_H = 118, 150

    def __init__(self):
        super().__init__()
        self.setViewMode(QListWidget.ListMode)
        self.setIconSize(QSize(self.THUMB_W, self.THUMB_H + 20))
        self.setUniformItemSizes(True)
        self.setSpacing(3)
        self.setSelectionMode(QListWidget.ExtendedSelection)
        self.setDragDropMode(QListWidget.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.number_color = QColor("#444")

    @staticmethod
    def _pdf_paths(e):
        md = e.mimeData()
        if not md.hasUrls():
            return []
        return [u.toLocalFile() for u in md.urls() if u.toLocalFile().lower().endswith(".pdf")]

    def dragEnterEvent(self, e):
        if e.source() is not self and self._pdf_paths(e):
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.source() is not self and self._pdf_paths(e):
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.source() is self:
            super().dropEvent(e)
            self.orderChanged.emit()
            return
        paths = self._pdf_paths(e)
        if not paths:
            e.ignore()
            return
        pos = e.position().toPoint()
        it = self.itemAt(pos)
        row = self.count() if it is None else self.row(it) + (
            1 if pos.y() > self.visualItemRect(it).center().y() else 0)
        e.acceptProposedAction()
        self.filesDropped.emit(paths, row)

    def make_icon(self, img, number):
        W, H = self.THUMB_W, self.THUMB_H
        pm = QPixmap(W, H + 20)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if img is not None:
            sc = img.scaled(W - 4, H - 4, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            x, y = (W - sc.width()) // 2, (H - sc.height()) // 2
            p.fillRect(x + 2, y + 2, sc.width(), sc.height(), QColor(0, 0, 0, 60))
            p.drawImage(x, y, sc)
            p.setPen(QPen(QColor("#9aa0a6"), 1))
            p.drawRect(x, y, sc.width() - 1, sc.height() - 1)
        else:
            p.fillRect(14, 6, W - 28, H - 12, QColor("#f7f7f7"))
        f = QFont()
        f.setPointSize(9)
        p.setFont(f)
        p.setPen(self.number_color)
        p.drawText(0, H, W, 20, Qt.AlignCenter, str(number))
        p.end()
        icon = QIcon()
        for mode in (QIcon.Normal, QIcon.Selected, QIcon.Active):
            icon.addPixmap(pm, mode)
        return icon


# --------------------------------------------------------------------------
# Hauptfenster
# --------------------------------------------------------------------------
class MainWindow(QMainWindow):
    MAX_UNDO = 30

    def __init__(self):
        super().__init__()
        self.settings = QSettings(ORG, APP_NAME)
        self.doc = None
        self.path = None
        self.modified = False
        self.needs_subset = False
        self.open_password = None
        self.undo_stack, self.redo_stack = [], []
        self.words_cache, self.spans_cache, self.boxes_cache, self.objs_cache = {}, {}, {}, {}
        self.chars_cache = {}
        self.mark_color = _setting_color(self.settings, "mark_color", MARK_COLORS[0][1])
        self.pen_color = _setting_color(self.settings, "pen_color", PEN_COLORS[0][1])
        self.pen_width = _setting_float(self.settings, "pen_width", 2.0, 1, 40)
        self.hl_width = _setting_float(self.settings, "hl_width", 14.0, 1, 40)      # Leuchtstift-Breite
        self.last_font = None
        self.last_box = {}
        self.last_formula, self.last_formula_size = "", 16.0
        self.search_hits, self.search_idx = [], -1
        self.selected_text = ""
        self.pending_image = None
        self.pending_signature = None
        self.pending_stamp = None
        self.stamp_with_date = True
        self.stamp_with_name = False          # Datenschutz: Name nur auf ausdrücklichen Wunsch
        self.redacted = False                 # wurde geschwärzt/ersetzt -> gründlich speichern
        self.redacted_terms = set()           # geschwärzte Wörter (nur im Speicher, für die Restprüfung)
        self.redacted_full_terms = set()      # «Alle Treffer schwärzen»: dürfen nirgends mehr vorkommen
        self.redaction_regions = []           # [(Seiten-xref, Rect)] geschwärzte Flächen (für die Prüfung)
        self.pending_terms = set()            # Suchbegriffe, deren Treffer markiert, aber noch nicht geschwärzt sind
        self.redacted_image_digests = set()   # Prüfsummen der Originalbilder in geschwärzten Flächen
        self.source_path = None               # geöffnete Originaldatei (geschwärzt -> als neue Datei speichern)
        self.marks_cache = {}
        self.active_info = {}                 # aktive Inhalte der geöffneten PDF (Prüfprozess)
        self.disk_fp = None                   # Fingerabdruck der Datei beim Öffnen/Speichern
        self.undo_note_shown = False
        self.night_pages = self.settings.value("night_pages", "false") == "true"
        self.redact_hint_shown = False
        self._thumb_queue = []
        self._comments_dirty = True
        self.colors = {}

        self.setWindowIcon(app_icon())
        self.resize(1320, 880)
        self.setAcceptDrops(True)

        self.view = PdfView(self)
        self._build_sidebar()
        split = QSplitter()
        split.addWidget(self.sidebar)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        rl.addWidget(self._build_mark_banner())
        rl.addWidget(self.view)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([255, 1100])
        self.setCentralWidget(split)

        self._thumb_timer = QTimer(self)
        self._thumb_timer.timeout.connect(self._render_next_thumb)

        self._build_actions()
        self._build_toolbars()
        self._build_menu()
        self.apply_theme(self.settings.value("theme", "system"))
        try:
            QApplication.instance().styleHints().colorSchemeChanged.connect(
                lambda *_: self.apply_theme(self.theme_mode) if self.theme_mode == "system" else None)
        except Exception:
            pass
        self.statusBar().showMessage("PDF öffnen: Strg+O oder Datei ins Fenster ziehen.")
        self._update_title()
        self._update_enabled()

    # ======================================================================
    # UI-Aufbau
    # ======================================================================
    def _act(self, text, slot, shortcut=None, tip=None, checkable=False, short=None):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        tip = tip or text
        a.setToolTip("%s (%s)" % (tip, QKeySequence(shortcut).toString(QKeySequence.NativeText))
                     if shortcut else tip)
        a.setCheckable(checkable)
        if short:
            a.setIconText(short)
        if slot:
            a.triggered.connect(slot)
        return a

    def _build_mark_banner(self):
        """Hinweisleiste über der Seitenansicht, solange Schwärzungs-Markierungen offen sind
        (klare Unterscheidung: markiert = Vorschau  /  angewendet = Inhalt entfernt)."""
        bar = QFrame()
        bar.setObjectName("markBanner")
        bar.setStyleSheet("#markBanner { background: #fde7e9; border-bottom: 2px solid #d93025; }"
                          "#markBanner QLabel { color: #5f1212; font-weight: bold; }")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(10, 4, 10, 4)
        self.mark_banner_label = QLabel()
        self.mark_banner_label.setWordWrap(True)
        lay.addWidget(self.mark_banner_label, 1)
        b_apply = QPushButton("Jetzt endgültig schwärzen…  (Strg+Shift+Q)")
        b_apply.setToolTip("Den markierten Inhalt nach Bestätigung dauerhaft aus dem Dokument entfernen")
        b_apply.clicked.connect(lambda: self.apply_redaction_marks())
        b_clear = QPushButton("Markierungen entfernen")
        b_clear.clicked.connect(self.clear_redaction_marks)
        lay.addWidget(b_apply)
        lay.addWidget(b_clear)
        bar.setVisible(False)
        self.mark_banner = bar
        return bar

    def _build_sidebar(self):
        self.sidebar = QTabWidget()
        self.sidebar.setMinimumWidth(200)
        self.sidebar.setMaximumWidth(340)
        self.sidebar.tabBar().setExpanding(True)
        # Seiten
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.page_bar = QToolBar()
        self.page_bar.setIconSize(QSize(14, 14))
        lay.addWidget(self.page_bar)
        self.thumbs = ThumbList()
        self.thumbs.itemClicked.connect(lambda it: self.view.goto_page(self.thumbs.row(it)))
        self.thumbs.orderChanged.connect(self._thumbs_reordered)
        self.thumbs.filesDropped.connect(lambda paths, row: self.insert_pdfs(paths, row))
        self.thumbs.customContextMenuRequested.connect(self._thumb_context_menu)
        lay.addWidget(self.thumbs)
        self.sidebar.addTab(w, "Seiten")
        # Lesezeichen
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.bm_bar = QToolBar()
        lay.addWidget(self.bm_bar)
        self.bookmarks = QTreeWidget()
        self.bookmarks.setHeaderHidden(True)
        self.bookmarks.itemClicked.connect(self._bookmark_clicked)
        self.bookmarks.itemDoubleClicked.connect(lambda *_: self.rename_bookmark())
        lay.addWidget(self.bookmarks)
        self.sidebar.addTab(w, "Lesezeichen")
        # Kommentare
        self.comments = QListWidget()
        self.comments.setWordWrap(True)
        self.comments.itemClicked.connect(self._comment_clicked)
        self.comments.itemDoubleClicked.connect(self._comment_double_clicked)
        self.sidebar.addTab(self.comments, "Kommentare")
        self.sidebar.currentChanged.connect(lambda i: self.refresh_comments() if i == 2 else None)

    def _build_actions(self):
        A = self._act
        # Datei
        self.a_new = A("Neu", self.new_document, "Ctrl+N", "Neues leeres Dokument")
        self.a_open = A("Öffnen…", self.open_dialog, "Ctrl+O", "PDF öffnen", short="📂 Öffnen")
        self.a_open_new = A("In neuem Fenster öffnen…", self.open_in_new_window, "Ctrl+Shift+O",
                            "PDF in einem weiteren Fenster öffnen – das aktuelle bleibt offen")
        self.a_save = A("Speichern", self.save, "Ctrl+S", short="💾 Speichern")
        self.a_saveas = A("Speichern unter…", self.save_as, "Ctrl+Shift+S")
        self.a_compress = A("Verkleinert speichern…", self.save_compressed)
        self.a_protect = A("Mit Passwort schützen…", self.protect_dialog)
        self.a_unprotect = A("Passwortschutz entfernen", self.remove_protection)
        self.a_export_img = A("Seiten als Bilder exportieren…", self.export_images)
        self.a_privacy = A("Datenschutz && gespeicherte Daten…", self.privacy_dialog)
        self.a_sanitize = A("Dokument bereinigen (versteckte Daten && aktive Inhalte)…", self.sanitize_dialog)
        self.a_print = A("Drucken…", self.print_dialog, "Ctrl+P", short="🖨 Drucken")
        self.a_undo = A("Rückgängig", self.undo, "Ctrl+Z", short="↶")
        self.a_redo = A("Wiederholen", self.redo, "Ctrl+Y", short="↷")
        self.a_copy = A("Ausgewählten Text kopieren", self.copy_selection, "Ctrl+C")
        self.a_paste = A("Einfügen aus Zwischenablage (Bild)", self.paste_clipboard, "Ctrl+V",
                         "Bild aus der Zwischenablage einfügen")
        self.a_delete = A("Auswahl löschen", self.delete_pressed, "Del", "Ausgewähltes Textfeld/Bild löschen")
        self.a_front = A("Ganz nach vorne", lambda: self.restack_selected("front"), "Ctrl+Home",
                         "Ausgewähltes Objekt vor alles andere legen")
        self.a_forward = A("Eine Ebene nach vorne", lambda: self.restack_selected("forward"), "Ctrl+PgUp")
        self.a_backward = A("Eine Ebene nach hinten", lambda: self.restack_selected("backward"), "Ctrl+PgDown")
        self.a_back = A("Hinter den Text (ganz nach hinten)", lambda: self.restack_selected("back"), "Ctrl+End",
                        "Ausgewähltes Objekt hinter den Seitentext legen")
        self.a_zin = A("Vergrössern", lambda: self.view.set_zoom(self.view.zoom * 1.2), "Ctrl++", short="＋")
        self.a_zout = A("Verkleinern", lambda: self.view.set_zoom(self.view.zoom / 1.2), "Ctrl+-", short="－")
        self.a_fit = A("An Breite anpassen", self.view.fit_width, "Ctrl+0", short="↔")
        self.a_fitpage = A("Ganze Seite", self.view.fit_page, "Ctrl+9", short="⤢")
        self.a_find = A("Suchen", lambda: (self.search_edit.setFocus(), self.search_edit.selectAll()), "Ctrl+F")
        self.a_mark_hits = A("Alle Suchtreffer markieren", self.mark_all_hits)
        self.a_redact_hits = A("Alle Suchtreffer schwärzen…", self.redact_all_hits)
        self.a_apply_marks = A("Markierte Bereiche endgültig schwärzen…", self.apply_redaction_marks,
                               "Ctrl+Shift+Q", "Markierte Bereiche endgültig schwärzen (Inhalt wird entfernt)",
                               short="⬛ Anwenden")
        self.a_clear_marks = A("Alle Schwärzungs-Markierungen entfernen", self.clear_redaction_marks)
        self.addAction(self.a_apply_marks)
        self.a_watermark = A("Wasserzeichen hinzufügen…", self.add_watermark)
        self.a_pagenums = A("Seitenzahlen / Kopf- und Fusszeile…", self.add_page_numbers)
        self.a_night = A("Seiten dunkel darstellen (Nachtmodus)", self.toggle_night, checkable=True)
        self.a_night.setChecked(self.night_pages)
        for a in (self.a_find, self.a_copy, self.a_paste, self.a_delete, self.a_front, self.a_forward,
                  self.a_backward, self.a_back):
            self.addAction(a)

        # Seiten
        self.a_blank_after = A("Leere Seite danach einfügen", lambda: self.insert_blank(True), "Ctrl+Shift+N",
                               short="➕")
        self.a_blank_before = A("Leere Seite davor einfügen", lambda: self.insert_blank(False))
        self.a_insert_pdf = A("PDF nach aktueller Seite einfügen…", self.insert_pdf_dialog, "Ctrl+Shift+I")
        self.a_append_pdf = A("PDF anhängen…", lambda: self.insert_pdf_dialog(at_end=True), "Ctrl+Shift+A",
                              short="📎")
        self.a_images_pages = A("Bilder als Seiten einfügen…", self.insert_images_as_pages)
        self.a_page_up = A("Seite nach oben", lambda: self.move_pages(-1), "Ctrl+Shift+Up", short="▲")
        self.a_page_down = A("Seite nach unten", lambda: self.move_pages(1), "Ctrl+Shift+Down", short="▼")
        self.a_rot_left = A("Links drehen", lambda: self.rotate_pages(-90), "Ctrl+L", short="⟲")
        self.a_rot_right = A("Rechts drehen", lambda: self.rotate_pages(90), "Ctrl+R", short="⟳")
        self.a_dup = A("Seite duplizieren", self.duplicate_pages, "Ctrl+Shift+D")
        # Seiten löschen nur über Rechtsklick auf die Seite in der Seitenleiste (Schutz vor Versehen)
        self.a_del_page = A("Seite löschen", self.delete_pages, short="🗑",
                            tip="Seite löschen (Rechtsklick auf die Seite im Reiter «Seiten»)")
        self.a_extract = A("Ausgewählte Seiten als neue PDF speichern…", self.extract_pages)
        self.page_actions = [self.a_blank_after, self.a_blank_before, self.a_insert_pdf, self.a_append_pdf,
                             self.a_images_pages, self.a_page_up, self.a_page_down, self.a_rot_left,
                             self.a_rot_right, self.a_dup, self.a_del_page, self.a_extract]
        for a in self.page_actions:
            self.addAction(a)

        # Lesezeichen
        self.a_bm_add = A("Lesezeichen hinzufügen", self.add_bookmark, "Ctrl+B", short="➕")
        self.a_bm_ren = A("Lesezeichen umbenennen", self.rename_bookmark, short="✎")
        self.a_bm_del = A("Lesezeichen löschen", self.delete_bookmark, short="🗑")
        self.addAction(self.a_bm_add)

        # Werkzeuge
        self.tool_group = QActionGroup(self)
        self.tool_actions = {}
        for tool, text, short, key, hint in TOOLS:
            a = A(text, None, key, hint.split(":")[0], checkable=True, short=short)
            a.triggered.connect(lambda _=False, t=tool: self.choose_tool(t))
            self.tool_group.addAction(a)
            self.tool_actions[tool] = a
        self.tool_actions[T_VIEW].setChecked(True)

        # Theme
        self.theme_group = QActionGroup(self)
        self.theme_actions = {}
        for key, label in (("system", "Wie Windows (automatisch)"), ("light", "Hell"), ("dark", "Dunkel")):
            a = A(label, None, checkable=True)
            a.triggered.connect(lambda _=False, k=key: self.apply_theme(k))
            self.theme_group.addAction(a)
            self.theme_actions[key] = a

    def _build_toolbars(self):
        tb = QToolBar("Datei")
        tb.setObjectName("tb_file")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)
        for a in (self.a_open, self.a_save, self.a_print):
            tb.addAction(a)
        tb.addSeparator()
        tb.addAction(self.a_undo)
        tb.addAction(self.a_redo)
        tb.addSeparator()
        tb.addAction(self.a_zout)
        self.zoom_label = QLabel("100 %")
        self.zoom_label.setMinimumWidth(52)
        self.zoom_label.setAlignment(Qt.AlignCenter)
        tb.addWidget(self.zoom_label)
        tb.addAction(self.a_zin)
        tb.addAction(self.a_fit)
        tb.addAction(self.a_fitpage)
        tb.addSeparator()
        tb.addWidget(QLabel(" Seite "))
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.valueChanged.connect(lambda v: self.view.goto_page(v - 1))
        tb.addWidget(self.page_spin)
        self.page_count = QLabel(" / 0 ")
        tb.addWidget(self.page_count)
        tb.addSeparator()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("🔍 Im Dokument suchen…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setFixedWidth(230)
        self.search_edit.returnPressed.connect(self.search_next)
        self.search_edit.textChanged.connect(self._search_text_changed)
        tb.addWidget(self.search_edit)
        self.a_sprev = self._act("Vorheriger Treffer", lambda: self.search_next(-1), "Shift+F3", short="▲")
        self.a_snext = self._act("Nächster Treffer", lambda: self.search_next(1), "F3", short="▼")
        tb.addAction(self.a_sprev)
        tb.addAction(self.a_snext)
        self.search_label = QLabel("")
        self.search_label.setMinimumWidth(60)
        tb.addWidget(self.search_label)

        self.addToolBarBreak()
        tt = QToolBar("Werkzeuge")
        tt.setObjectName("tb_tools")
        tt.setMovable(False)
        tt.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tt)
        ta = self.tool_actions
        for t in (T_VIEW, T_SELECT):
            tt.addAction(ta[t])
        tt.addSeparator()
        for t in (T_EDIT, T_ADD, T_TEXTBOX, T_FORMULA):
            tt.addAction(ta[t])
        tt.addSeparator()
        # Markieren / Unterstreichen / Durchstreichen (Dropdown)
        self.mark_btn = QToolButton()
        self.mark_btn.setPopupMode(QToolButton.MenuButtonPopup)
        m = QMenu(self)
        for t in MARK_TOOLS:
            m.addAction(ta[t])
        m.addSeparator()
        m.addAction(ta[T_HLPEN])
        self.mark_btn.setMenu(m)
        self.mark_btn.setDefaultAction(ta[T_HIGHLIGHT])
        tt.addWidget(self.mark_btn)
        tt.addAction(ta[T_NOTE])
        tt.addAction(ta[T_INK])
        # Formen (Dropdown)
        self.shape_btn = QToolButton()
        self.shape_btn.setPopupMode(QToolButton.MenuButtonPopup)
        m = QMenu(self)
        for t in SHAPE_TOOLS:
            m.addAction(ta[t])
        self.shape_btn.setMenu(m)
        self.shape_btn.setDefaultAction(ta[T_RECT])
        tt.addWidget(self.shape_btn)
        # Farbe + Stärke
        self.color_btn = QToolButton()
        self.color_btn.setToolTip("Farbe für Markierungen, Zeichnungen und Formen")
        self.color_btn.setPopupMode(QToolButton.InstantPopup)
        self.color_btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.color_menu = QMenu(self)
        self.color_menu.aboutToShow.connect(self._fill_color_menu)
        self.color_btn.setMenu(self.color_menu)
        tt.addWidget(self.color_btn)
        self.width_spin = QSpinBox()
        self.width_spin.setRange(1, 40)
        self.width_spin.setValue(int(self.pen_width))
        self.width_spin.setSuffix(" pt")
        self.width_spin.setFixedWidth(62)
        self.width_spin.setToolTip("Linienstärke für Freihand und Formen bzw. Breite des Leuchtstifts")
        self.width_spin.valueChanged.connect(self._width_changed)
        tt.addWidget(self.width_spin)
        tt.addSeparator()
        # Einfügen (Dropdown)
        self.insert_btn = QToolButton()
        self.insert_btn.setText("➕ Einfügen")
        self.insert_btn.setPopupMode(QToolButton.InstantPopup)
        self.insert_menu = QMenu(self)
        self._fill_insert_menu(self.insert_menu)
        self.insert_btn.setMenu(self.insert_menu)
        tt.addWidget(self.insert_btn)
        # Schwärzen: Text / Bereich (Dropdown)
        self.redact_btn = QToolButton()
        self.redact_btn.setPopupMode(QToolButton.MenuButtonPopup)
        m = QMenu(self)
        for t in REDACT_TOOLS:
            m.addAction(ta[t])
        self.redact_btn.setMenu(m)
        self.redact_btn.setDefaultAction(ta[T_REDACT_TEXT])
        tt.addWidget(self.redact_btn)
        tt.addSeparator()
        tt.addAction(ta[T_ERASE])

        for a in (self.a_blank_after, self.a_append_pdf, self.a_page_up, self.a_page_down,
                  self.a_rot_left, self.a_rot_right):
            self.page_bar.addAction(a)
        for a in (self.a_bm_add, self.a_bm_ren, self.a_bm_del):
            self.bm_bar.addAction(a)

    def _fill_insert_menu(self, m):
        m.addAction("🖼 Bild…").triggered.connect(self.prepare_image)
        m.addAction("📋 Bild aus Zwischenablage (Strg+V)").triggered.connect(self.paste_clipboard)
        m.addAction("✍ Unterschrift…").triggered.connect(self.prepare_signature)
        sm = m.addMenu("🔖 Stempel")
        for text, col in STAMPS:
            sm.addAction(swatch_icon(col), text).triggered.connect(
                lambda _=False, t=text, c=col: self.prepare_stamp(t, c))
        sm.addSeparator()
        sm.addAction("Eigener Text…").triggered.connect(self.prepare_custom_stamp)
        a = sm.addAction("Mit Datum")
        a.setCheckable(True)
        a.setChecked(self.stamp_with_date)
        a.toggled.connect(lambda v: setattr(self, "stamp_with_date", v))
        a = sm.addAction("Mit Windows-Benutzername")
        a.setCheckable(True)
        a.setChecked(self.stamp_with_name)
        a.toggled.connect(lambda v: setattr(self, "stamp_with_name", v))
        m.addAction(self.tool_actions[T_FORM])
        m.addSeparator()
        m.addAction(self.tool_actions[T_ADD])
        m.addAction(self.tool_actions[T_TEXTBOX])
        m.addAction(self.tool_actions[T_FORMULA])
        m.addAction(self.tool_actions[T_NOTE])
        m.addSeparator()
        m.addAction(self.a_watermark)
        m.addAction(self.a_pagenums)

    def _build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu("&Datei")
        for a in (self.a_new, self.a_open, self.a_open_new):
            m.addAction(a)
        self.recent_menu = m.addMenu("Zuletzt geöffnet")
        self.recent_menu.aboutToShow.connect(self._fill_recent_menu)
        m.addSeparator()
        for a in (self.a_save, self.a_saveas, self.a_compress):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_protect)
        m.addAction(self.a_unprotect)
        m.addSeparator()
        m.addAction(self.a_export_img)
        m.addAction(self.a_print)
        m.addSeparator()
        m.addAction(self.a_sanitize)
        m.addAction(self.a_privacy)
        m.addSeparator()
        m.addAction(self._act("Beenden", self.close, "Ctrl+Q"))

        m = mb.addMenu("&Bearbeiten")
        for a in (self.a_undo, self.a_redo):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_copy)
        m.addAction(self.a_paste)
        m.addAction(self.a_delete)
        am = m.addMenu("Anordnen (vor / hinter)")
        for a in (self.a_front, self.a_forward, self.a_backward, self.a_back):
            am.addAction(a)
        m.addSeparator()
        m.addAction(self.a_find)
        m.addAction(self.a_mark_hits)
        m.addAction(self.a_redact_hits)
        m.addAction(self.a_apply_marks)
        m.addAction(self.a_clear_marks)
        m.addSeparator()
        m.addAction(self._act("Alle Markierungen der Seite entfernen", self.clear_page_marks))

        m = mb.addMenu("&Einfügen")
        self._fill_insert_menu(m)

        m = mb.addMenu("&Seiten")
        for a in (self.a_blank_after, self.a_blank_before):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_insert_pdf, self.a_append_pdf, self.a_images_pages):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_page_up, self.a_page_down, self.a_rot_left, self.a_rot_right, self.a_dup):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_watermark)
        m.addAction(self.a_pagenums)
        m.addSeparator()
        m.addAction(self.a_extract)

        m = mb.addMenu("&Werkzeuge")
        for t in (T_VIEW, T_SELECT, None, T_EDIT, T_ADD, T_TEXTBOX, T_FORMULA, None, T_HIGHLIGHT, T_UNDERLINE,
                  T_STRIKE, T_HLPEN, T_NOTE, None, T_INK, T_RECT, T_ELLIPSE, T_LINE, T_ARROW, None, T_IMAGE,
                  T_SIGN, T_STAMP, None, T_REDACT_TEXT, T_REDACT, T_FORM, None, T_ERASE):
            m.addSeparator() if t is None else m.addAction(self.tool_actions[t])

        m = mb.addMenu("&Ansicht")
        for a in (self.a_zin, self.a_zout, self.a_fit, self.a_fitpage):
            m.addAction(a)
        m.addAction(self._act("Originalgrösse (100 %)", lambda: self.view.set_zoom(1.0), "Ctrl+1"))
        m.addSeparator()
        tm = m.addMenu("Design")
        for a in self.theme_actions.values():
            tm.addAction(a)
        m.addAction(self.a_night)
        m.addSeparator()
        sa = self._act("Seitenleiste anzeigen", lambda v: self.sidebar.setVisible(v), "F4", checkable=True)
        sa.setChecked(True)
        m.addAction(sa)
        m.addAction(self._act("Lesezeichen", lambda: (self.sidebar.show(), self.sidebar.setCurrentIndex(1))))
        m.addAction(self._act("Kommentarliste", lambda: (self.sidebar.show(), self.sidebar.setCurrentIndex(2))))

        m = mb.addMenu("&Hilfe")
        m.addAction(self._act("Tastenkürzel…", self.show_shortcuts))
        m.addAction(self._act("Über…", self.about))

    # ======================================================================
    # Design
    # ======================================================================
    def apply_theme(self, mode):
        self.theme_mode = mode if mode in ("system", "light", "dark") else "system"
        if self.settings.value("theme") != self.theme_mode:
            self.settings.setValue("theme", self.theme_mode)
        self.theme_actions[self.theme_mode].setChecked(True)
        self.colors = apply_theme(QApplication.instance(), self.theme_mode)
        self.view.setBackgroundBrush(QColor(self.colors["view_bg"]))
        self.thumbs.number_color = QColor(self.colors["muted"])
        if self.doc:
            self._build_thumbs()
        self._update_color_btn()

    def toggle_night(self, on):
        self.night_pages = on
        self.settings.setValue("night_pages", "true" if on else "false")
        if self.doc:
            self.view.rebuild()

    # ======================================================================
    # Status / Titel
    # ======================================================================
    def _update_title(self):
        name = os.path.basename(self.path) if self.path else ("Unbenannt" if self.doc else "Kein Dokument")
        lock = " 🔒" if self.open_password else ""
        self.setWindowTitle("%s%s%s – %s" % ("● " if self.modified else "", name, lock, APP_NAME))

    def _update_enabled(self):
        has = self.doc is not None
        acts = [self.a_save, self.a_saveas, self.a_compress, self.a_protect, self.a_export_img,
                self.a_print, self.a_zin, self.a_zout, self.a_fit, self.a_fitpage, self.a_snext,
                self.a_sprev, self.a_mark_hits, self.a_redact_hits, self.a_watermark, self.a_pagenums,
                self.a_bm_add, self.a_bm_ren, self.a_bm_del] + list(self.tool_actions.values()) + self.page_actions
        for a in acts:
            a.setEnabled(has)
        self.a_unprotect.setEnabled(has and bool(self.open_password))
        for w in (self.search_edit, self.page_spin, self.color_btn, self.width_spin, self.insert_btn,
                  self.shape_btn, self.mark_btn, self.redact_btn):
            w.setEnabled(has)
        self.a_undo.setEnabled(bool(self.undo_stack))
        self.a_redo.setEnabled(bool(self.redo_stack))
        n = self.mark_count() if has else 0
        self.a_apply_marks.setEnabled(n > 0)
        self.a_clear_marks.setEnabled(n > 0)
        self.a_apply_marks.setIconText("⬛ Anwenden (%d)" % n if n else "⬛ Anwenden")
        if hasattr(self, "mark_banner"):
            self.mark_banner.setVisible(n > 0)
            self.mark_banner_label.setText(
                "⬛  %d Bereich(e) zur Schwärzung markiert – noch NICHT geschwärzt. "
                "Der markierte Inhalt ist noch vollständig im Dokument." % n)

    def on_zoom_changed(self):
        self.zoom_label.setText("%d %%" % round(self.view.zoom * 100))

    def on_view_scrolled(self, pno):
        self.page_spin.blockSignals(True)
        self.page_spin.setValue(pno + 1)
        self.page_spin.blockSignals(False)
        if 0 <= pno < self.thumbs.count():
            self.thumbs.blockSignals(True)
            if len(self.thumbs.selectedItems()) <= 1:
                self.thumbs.setCurrentRow(pno, QItemSelectionModel.ClearAndSelect)
            else:
                self.thumbs.setCurrentRow(pno, QItemSelectionModel.NoUpdate)
            self.thumbs.scrollToItem(self.thumbs.item(pno))
            self.thumbs.blockSignals(False)

    # ---------- Werkzeugwahl / Farben ----------
    def choose_tool(self, tool):
        """Werkzeug über Menü/Taste gewählt (Bild/Unterschrift/Stempel brauchen Vorbereitung)."""
        if tool == T_IMAGE and not self.pending_image:
            return self.prepare_image()
        if tool == T_SIGN and not self.pending_signature:
            return self.prepare_signature()
        if tool == T_STAMP and not self.pending_stamp:
            return self.prepare_stamp(*STAMPS[0])
        self.set_tool(tool)

    def set_tool(self, tool):
        if not self.doc:
            return
        self.tool_actions[tool].setChecked(True)
        if tool in SHAPE_TOOLS:
            self.shape_btn.setDefaultAction(self.tool_actions[tool])
        if tool in MARK_TOOLS or tool == T_HLPEN:
            self.mark_btn.setDefaultAction(self.tool_actions[tool])
        if tool in REDACT_TOOLS:
            self.redact_btn.setDefaultAction(self.tool_actions[tool])
        self.view.set_tool(tool)
        self.width_spin.blockSignals(True)
        self.width_spin.setValue(int(round(self.hl_width if tool == T_HLPEN else self.pen_width)))
        self.width_spin.blockSignals(False)
        self.statusBar().showMessage(TOOL_HINTS[tool])
        self._update_color_btn()

    def _color_target(self):
        return "mark" if (self.view.tool in MARK_TOOLS or self.view.tool == T_HLPEN) else "pen"

    def _update_color_btn(self):
        if not hasattr(self, "color_btn"):
            return
        c = self.mark_color if self._color_target() == "mark" else self.pen_color
        self.color_btn.setIcon(color_icon(c, 18))

    def _fill_color_menu(self):
        m = self.color_menu
        m.clear()
        target = self._color_target()
        m.addSection("Markierungsfarbe" if target == "mark" else "Stiftfarbe")
        for name, hexc in (MARK_COLORS if target == "mark" else PEN_COLORS):
            m.addAction(color_icon(hexc), name).triggered.connect(lambda _=False, c=hexc: self._set_color(c))
        m.addSeparator()
        m.addAction("Eigene Farbe…").triggered.connect(self._custom_color)

    def _set_color(self, hexc):
        if self._color_target() == "mark":
            self.mark_color = hexc
            self.settings.setValue("mark_color", hexc)
        else:
            self.pen_color = hexc
            self.settings.setValue("pen_color", hexc)
        self._update_color_btn()

    def _custom_color(self):
        from PySide6.QtWidgets import QColorDialog
        cur = self.mark_color if self._color_target() == "mark" else self.pen_color
        c = QColorDialog.getColor(QColor(cur), self, "Farbe")
        if c.isValid():
            self._set_color(c.name())

    def _width_changed(self, v):
        if self.view.tool == T_HLPEN:
            self.hl_width = float(v)
            self.settings.setValue("hl_width", self.hl_width)
        else:
            self.pen_width = float(v)
            self.settings.setValue("pen_width", self.pen_width)

    # ======================================================================
    # Datei
    # ======================================================================
    def new_document(self):
        if not self.maybe_save():
            return
        doc = fz.open()
        doc.new_page(width=595, height=842)
        self._load_doc(doc, None)
        self.statusBar().showMessage("Neues Dokument (A4). Speichern mit Strg+S.", 5000)

    def open_dialog(self):
        start = os.path.dirname(self.path) if self.path else os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, "PDF öffnen", start, "PDF-Dateien (*.pdf);;Alle Dateien (*)")
        if path:
            self.open_path(path)

    def ask_open_target(self, path):
        """Ist schon ein PDF offen: «In diesem Fenster» / «In neuem Fenster» / Abbrechen -> 'here'|'new'|None."""
        if not self.doc:
            return "here"
        box = QMessageBox(self)
        box.setWindowTitle("PDF öffnen")
        box.setIcon(QMessageBox.Question)
        box.setText("«%s» öffnen – wo?" % os.path.basename(path))
        box.setInformativeText("In diesem Fenster: «%s» wird geschlossen%s.\n"
                               "In neuem Fenster: beide PDFs bleiben offen."
                               % (os.path.basename(self.path or "Unbenannt"),
                                  " (vorher Frage zum Speichern der Änderungen)" if self.modified else ""))
        b_here = box.addButton("In diesem Fenster", QMessageBox.AcceptRole)
        b_new = box.addButton("In neuem Fenster", QMessageBox.ActionRole)
        box.addButton("Abbrechen", QMessageBox.RejectRole)
        box.setDefaultButton(b_new)
        box.exec()
        return {b_here: "here", b_new: "new"}.get(box.clickedButton())

    def open_path(self, path):
        """PDF öffnen – fragt bei offenem Dokument nach dem Fenster und bei Änderungen nach dem Speichern."""
        target = self.ask_open_target(path)
        if target == "new":
            return self.open_in_new_window(path) is not None
        if target == "here" and self.maybe_save():
            return self.open_file(path)
        return False

    def _safe_open(self, path):
        """Öffnet eine PDF mit allen Prüfungen. Gibt (doc, passwort, repariert, fingerabdruck) zurück oder wirft SecurityError."""
        data = sec.read_pdf_bytes(path)          # Grösse + Format prüfen, Datei danach nicht gesperrt
        fp = sec.file_fingerprint(path, data)
        # Die fremde PDF wird NUR im Prüfprozess (eigener Prozess mit bestätigter Zeit-/Speichergrenze)
        # interpretiert: dort jede Seite dargestellt, geprüft und neu geschrieben. Der Hauptprozess öffnet
        # ausschliesslich diese neu geschriebene Fassung – auch bei passwortgeschützten PDFs (entsperrt
        # wird im Prüfprozess).
        password = None
        info, clean = self._probe(data)
        while info.get("encrypted") and not info.get("auth"):
            pw, ok = QInputDialog.getText(self, "Passwort", "«%s» ist geschützt. Passwort:"
                                          % os.path.basename(path), QLineEdit.Password)
            if not ok:
                return None, None, False, fp
            info, clean = self._probe(data, pw)
            if info.get("auth"):
                password = pw
        del data
        doc = sec.open_pdf_bytes(clean)
        sec.check_limits(doc)
        self._last_probe = info
        return doc, password, bool(info.get("repaired")), fp

    def _probe(self, data, password=None):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return sec.probe_document(data, password)
        finally:
            QApplication.restoreOverrideCursor()

    def open_file(self, path):
        try:
            doc, password, repaired, fp = self._safe_open(path)
        except sec.SecurityError as ex:
            QMessageBox.warning(self, APP_NAME, "«%s» kann nicht geöffnet werden.\n\n%s" % (os.path.basename(path), ex))
            return False
        except Exception:
            QMessageBox.warning(self, APP_NAME, "«%s» kann nicht geöffnet werden.\n\nDie Datei ist beschädigt "
                                "oder ungültig." % os.path.basename(path))
            return False
        if doc is None:
            return False
        keep = ("doc", "path", "open_password", "disk_fp", "modified", "undo_stack", "redo_stack",
                "redacted", "redacted_terms", "redacted_full_terms", "redaction_regions", "pending_terms",
                "redacted_image_digests", "source_path", "needs_subset")
        prev = {k: getattr(self, k, None) for k in keep}
        try:
            self._load_doc(doc, path, password)
        except Exception:
            for k, v in prev.items():          # vorheriges Dokument unverändert wiederherstellen
                setattr(self, k, v)
            self._invalidate_caches()
            self.view.rebuild(keep_position=False)
            self._build_thumbs()
            self._update_title()
            self._update_enabled()
            QMessageBox.warning(self, APP_NAME, "«%s» kann nicht angezeigt werden (beschädigter Inhalt)."
                                % os.path.basename(path))
            return False
        self.disk_fp = fp
        self._add_recent(path)
        sec.cleanup_stale_temp(os.path.dirname(os.path.abspath(path)))
        self.active_info = dict((getattr(self, "_last_probe", None) or {}).get("active") or {})
        self._show_active_info()
        if repaired:
            self.statusBar().showMessage("Hinweis: Die Datei war beschädigt und wurde beim Öffnen repariert. "
                                         "Inhalt bitte prüfen.", 10000)
        return True

    def _load_doc(self, doc, path, password=None):
        self.doc = doc
        self.path = path
        self.open_password = password
        self.modified = False
        self.needs_subset = False
        self.redacted = False
        self._sanitized = False
        self.redacted_terms = set()
        self.redacted_full_terms = set()
        self.redaction_regions = []
        self.pending_terms = set()
        self.redacted_image_digests = set()
        self.source_path = path
        self.disk_fp = None
        self.undo_stack, self.redo_stack = [], []
        self._invalidate_caches()
        self.search_hits, self.search_idx = [], -1
        self.selected_text = ""
        self.page_spin.setMaximum(doc.page_count)
        self.page_count.setText(" / %d " % doc.page_count)
        self.view.zoom = 1.0
        self.view.rebuild(keep_position=False)
        QTimer.singleShot(0, self.view.fit_width)
        self.view.goto_page(0)
        self._build_thumbs()
        self.refresh_bookmarks()
        self._comments_dirty = True
        self.refresh_comments()
        self._update_title()
        self._update_enabled()
        self.set_tool(T_VIEW)
        if self.search_edit.text():
            self.run_search()

    def _show_active_info(self):
        """Sicherheitshinweis, wenn die PDF aktive Inhalte enthält (werden nie ausgeführt)."""
        risky = {k: v for k, v in self.active_info.items() if k != "Webadresse (Link)"}
        if not risky:
            return
        self.statusBar().showMessage(
            "Sicherheitshinweis: Diese PDF enthält %s. Der PDF Editor führt nichts davon aus. "
            "Entfernen: Datei → Dokument bereinigen…" % ", ".join("%s (%d)" % kv for kv in sorted(risky.items())),
            20000)

    def _recent_list(self):
        rec = self.settings.value("recent") or []
        rec = [rec] if isinstance(rec, str) else list(rec) if isinstance(rec, (list, tuple)) else []
        # nur plausible PDF-Pfade (Einstellungen könnten manipuliert sein; sie werden nie ausgeführt)
        return [p for p in rec if isinstance(p, str) and 0 < len(p) < 4096 and p.lower().endswith(".pdf")][:10]

    def _add_recent(self, path):
        if not path or self.settings.value("remember_recent", "true") != "true":
            return
        rec = [p for p in self._recent_list() if p != path]
        rec.insert(0, path)
        self.settings.setValue("recent", rec[:10])

    def _fill_recent_menu(self):
        self.recent_menu.clear()
        # Netzwerkpfade nicht prüfen: das Öffnen des Menüs soll keinen Netzwerkzugriff auslösen
        rec = [p for p in self._recent_list() if sec.is_network_path(p) or os.path.isfile(p)]
        if not rec:
            self.recent_menu.addAction("(keine)").setEnabled(False)
            return
        for i, p in enumerate(rec):
            a = self.recent_menu.addAction("&%d  %s" % (i + 1, os.path.basename(p)))
            a.setToolTip(p)
            a.triggered.connect(lambda _=False, p=p: self.open_path(p))
        self.recent_menu.addSeparator()
        self.recent_menu.addAction("Liste leeren").triggered.connect(lambda: self.settings.setValue("recent", []))

    def _prepared_copy(self):
        """
        Dokument für das Speichern – immer eine Kopie: Das Aufräumen beim Speichern (garbage) nummeriert
        Objekte um; direkt am offenen Dokument kann das die Anzeige stören.
        """
        try:
            out = sec.reopen(self.doc.tobytes())
        except Exception:
            return self.doc
        if self.needs_subset:
            # Schriften reduzieren NUR im begrenzten Prüfprozess (MuPDF-Subsetter verarbeitet auch fremde
            # Schriften; siehe CVE-2026-7233). Scheitert das, wird ohne Reduktion gespeichert.
            try:
                data, _notes = sec.probe_optimize(out.tobytes(), subset=True)
                opt = sec.reopen(data)
                if opt.page_count == out.page_count:
                    out = opt
            except Exception:
                pass
        return out

    def _save_kwargs(self):
        """Immer vollständig neu schreiben (nie inkrementell). Nach Schwärzen: alte Objekte restlos entfernen."""
        if self.redacted:
            return dict(garbage=4, deflate=True, clean=True)
        return dict(garbage=3, deflate=True)

    def _write(self, path, doc=None, **extra):
        kw = self._save_kwargs()
        password = None
        if self.open_password and "encryption" not in extra:
            kw.update(encryption=fz.PDF_ENCRYPT_AES_256, user_pw=self.open_password,
                      owner_pw=self.open_password)
            password = self.open_password
        if "encryption" in extra:
            password = extra.get("user_pw") or extra.get("owner_pw")
        kw.update(extra)
        sec.cleanup_stale_temp(os.path.dirname(os.path.abspath(path)))
        verify = self._redaction_verifier() if self.secret_redacted else None
        sec.atomic_save(doc if doc is not None else self._prepared_copy(), path, password=password,
                        verify=verify, **kw)

    def _regions_now(self):
        """
        Geschwärzte Flächen [(seite, rect)] mit aktueller Seitennummer (Seiten können verschoben/gelöscht
        worden sein). JEDE Fläche wird geprüft – nachträglich gesetzte eigene Textfelder sind nur innerhalb
        der Fläche ausgenommen, die sie tatsächlich überlappen (siehe security.region_words).
        """
        idx = {self.doc[i].xref: i for i in range(self.doc.page_count)}
        return [(idx[pxref], fz.Rect(r)) for pxref, r in self.redaction_regions if pxref in idx]

    @staticmethod
    def _merge_residues(found, residues, place):
        for t, n in residues.items():
            found.setdefault(t, {})[place] = found.get(t, {}).get(place, 0) + n

    def _full_check(self, doc, regions, path=None):
        """
        Gesamtprüfung (vor dem Speichern am Dokument, danach an der gespeicherten Datei):
        Flächen, Begriffe in allen bekannten Bereichen, Anhang-Inhalte (im Prüfprozess) und alle weiteren
        PDF-Objekte/Datenströme – für «Alle Treffer»-Begriffe UND für Wörter aus geschwärzten Flächen.
        Rückgabe (funde, nicht_geprüft).
        """
        full, hidden = sorted(self.redacted_full_terms), sorted(self.redacted_terms)
        found, unchecked = sec.redaction_audit(doc, regions, full, hidden)
        res, unc = sec.pdf_residues(doc, full, True, path)
        self._merge_residues(found, res, "PDF-Objekte/Rohdaten")
        unchecked += unc
        res, unc = sec.pdf_residues(doc, [t for t in hidden if t not in full], False)
        self._merge_residues(found, res, "Weitere PDF-Objekte")
        unchecked += unc
        return found, sorted(set(unchecked))

    def _audit(self, doc=None):
        doc = doc or self.doc
        return self._full_check(doc, self._regions_now())

    def _confirm_unchecked(self, items, saving=True):
        """Ausdrückliche Ausnahme für NICHT prüfbare Inhalte (Vorgabe: Nein). Rückgabe True = akzeptiert."""
        r = QMessageBox.question(
            self, "Prüfung unvollständig",
            "Folgende Inhalte konnten NICHT geprüft werden – ob sie geschwärzte Informationen enthalten, ist "
            "unbekannt:\n\n%s\n\nEmpfohlen: «Nein» und die Inhalte mit «Datei → Dokument bereinigen…» "
            "entfernen.\n\nTrotzdem %s?" % ("\n".join("• " + u for u in items[:12]),
                                              "speichern" if saving else "fortfahren"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r == QMessageBox.Yes:
            self._accepted_unchecked = set(getattr(self, "_accepted_unchecked", set())) | set(items)
            return True
        return False

    def _redaction_verifier(self, regions=None):
        """
        Prüfung der gespeicherten Zwischendatei, bevor sie die Zieldatei ersetzt. Reste, die nicht
        ausdrücklich akzeptiert wurden, brechen ab; nicht prüfbare Inhalte brechen ab, ausser der Benutzer
        akzeptiert sie ausdrücklich (getrennt von den Resten gespeichert).
        """
        accepted = set(getattr(self, "_accepted_residue", set()))
        regions = self._regions_now() if regions is None else regions
        digests = set(self.redacted_image_digests)

        def verify(chk):
            found, unchecked = self._full_check(chk, regions, chk.name)
            problems = self._file_problems(chk, regions, digests)
            new = {k: v for k, v in found.items() if k not in accepted}
            new.update(problems)
            if new:
                raise sec.RedactionError(
                    "Die gespeicherte Datei enthält noch geschwärzte Inhalte (%s). Sie wurde NICHT gespeichert; "
                    "die vorhandene Datei ist unverändert." % ", ".join(sorted(new)[:5]))
            open_items = [u for u in unchecked if u not in getattr(self, "_accepted_unchecked", set())]
            if open_items and not self._confirm_unchecked(open_items):
                raise sec.RedactionError(
                    "Die gespeicherte Datei konnte nicht vollständig geprüft werden (%s). Sie wurde NICHT "
                    "gespeichert; die vorhandene Datei ist unverändert." % "; ".join(open_items[:3]))
            self._final_check = ({k: v for k, v in found.items() if k in accepted}, list(unchecked))
        return verify

    @staticmethod
    def _file_problems(chk, regions, digests):
        """
        Prüfungen an der gespeicherten Datei selbst, die NICHT als Ausnahme akzeptiert werden können:
        genau eine Fassung (keine alten Revisionen), keine nicht referenzierten Objekte, keine Originalbilder
        mehr in den geschwärzten Flächen.
        """
        out = {}
        for pr in sec.file_structure_problems(chk.name, chk):
            out["Dateistruktur: %s" % pr] = {"Datei": 1}
        if digests:
            for pno, r in regions:
                if pno < chk.page_count and sec._image_digests(chk[pno], [r]) & digests:
                    out["Originalbild in der Fläche auf Seite %d" % (pno + 1)] = {"Bild": 1}
        return out

    def _format_found(self, found):
        lines = ["• «%s»: %s" % (t, ", ".join("%s (%d)" % kv for kv in p.items()))
                 for t, p in list(sorted(found.items()))[:12]]
        if len(found) > 12:
            lines.append("… und %d weitere" % (len(found) - 12))
        return "\n".join(lines)

    def _offer_sanitize(self):
        """
        Vor dem Speichern eines geschwärzten Dokuments:
        1. Gesamtprüfung (Flächen, Begriffe, Metadaten, Lesezeichen, Kommentare, Felder, Links, Textfeld-Daten,
           Anhänge) und Angebot, Reste zu entfernen,
        2. Angebot, versteckte Daten/aktive Inhalte zu entfernen,
        3. ist die Schwärzung danach nicht vollständig bestätigt: ausdrückliche Rückfrage.
        Rückgabe False = nicht speichern.
        """
        self._accepted_residue = set()
        self._accepted_unchecked = set()
        self._final_check = None
        if not self.secret_redacted:
            return True
        try:
            found, unchecked = self._audit()
        except Exception as ex:
            found, unchecked = {}, ["Gesamtprüfung (%s)" % type(ex).__name__]
        purgeable = {t: p for t, p in found.items() if not t.startswith("Geschwärzte Fläche")}
        if purgeable:
            r = QMessageBox.question(
                self, "Geschwärzte Inhalte", "Geschwärzte Begriffe kommen noch vor:\n\n%s\n\n"
                "Dort ebenfalls entfernen? (empfohlen)" % self._format_found(purgeable),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if r == QMessageBox.Yes:
                self._snapshot()
                try:
                    for t in purgeable:
                        sec.purge_term(self.doc, t)
                        if any(pl == "Seitentext" for pl in purgeable[t]):
                            for page in self.doc:
                                hits = page.search_for(t)
                                if hits:
                                    sec.redact_rects(page, hits)
                except Exception as ex:
                    self.doc = sec.reopen(self.undo_stack.pop())
                    QMessageBox.warning(self, APP_NAME, "Die Begriffe konnten nicht überall entfernt werden "
                                        "(%s). Es wurde nichts geändert." % type(ex).__name__)
                self._structure_changed()
                try:
                    found, unchecked = self._audit()
                except Exception as ex:
                    found, unchecked = {}, ["Gesamtprüfung (%s)" % type(ex).__name__]
        if not getattr(self, "_sanitized", False):
            dlg = SanitizeDialog(self, intro="Das Dokument enthält Schwärzungen. Vor der Weitergabe sollten "
                                 "auch versteckte Daten entfernt werden:",
                                 found={k: v for k, v in sec.active_content(self.doc).items()})
            if dlg.exec() == QDialog.Accepted:
                self._run_sanitize(dlg.options())
                try:
                    found, unchecked = self._audit()
                except Exception as ex:
                    found, unchecked = {}, ["Gesamtprüfung (%s)" % type(ex).__name__]
        if found:
            r = QMessageBox.question(
                self, "Schwärzung unvollständig",
                "Die Schwärzung ist NICHT vollständig: geschwärzte Inhalte sind noch vorhanden:\n\n%s\n\n"
                "Trotzdem mit diesen Resten speichern?" % self._format_found(found),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                self.statusBar().showMessage("Nicht gespeichert – die Schwärzung ist unvollständig.", 8000)
                return False
            self._accepted_residue = set(found)          # Ausnahme 1: bekannte Reste
        if unchecked and not self._confirm_unchecked(unchecked):   # Ausnahme 2: nicht prüfbare Inhalte
            self.statusBar().showMessage("Nicht gespeichert – nicht alle Inhalte konnten geprüft werden.", 8000)
            return False
        return True

    def _run_sanitize(self, options):
        self._snapshot()
        try:
            report = sec.sanitize(self.doc, options)
            self._sanitized = True
        except Exception as ex:
            self.doc = sec.reopen(self.undo_stack.pop())
            self._structure_changed()
            QMessageBox.warning(self, APP_NAME, "Das Dokument konnte nicht bereinigt werden (%s). "
                                "Es wurde nichts geändert." % type(ex).__name__)
            return None
        self.redacted = True              # gründlich neu schreiben (alte Objekte entfernen)
        self.active_info = {}
        self._structure_changed()
        return report

    def sanitize_dialog(self):
        """Datei → Dokument bereinigen…: versteckte Daten und aktive Inhalte entfernen (jederzeit)."""
        if not self.doc:
            return
        found = sec.active_content(self.doc)
        dlg = SanitizeDialog(self, intro="Entfernt versteckte Informationen und aktive Inhalte aus dem "
                             "Dokument (wirksam nach dem Speichern, Strg+Z macht es bis dahin rückgängig).",
                             found=found)
        if dlg.exec() != QDialog.Accepted:
            return
        report = self._run_sanitize(dlg.options())
        if report is None:
            return
        msg = "Entfernt:\n" + "\n".join("✓ " + x for x in report["entfernt"])
        if report["rest"]:
            msg += "\n\nNICHT bestätigt:\n" + "\n".join("⚠ " + x for x in report["rest"])
        QMessageBox.information(self, "Dokument bereinigen", msg)

    def _after_redacted_save(self, path):
        """Bericht nach dem Speichern eines geschwärzten Dokuments; Rückgängig-Daten mit Originalinhalt löschen."""
        if not self.secret_redacted:
            return
        found, unchecked = getattr(self, "_final_check", None) or ({}, ["Abschlussprüfung (Ergebnis fehlt)"])
        n_regions = len(self.redaction_regions)
        lines = ["✓ Datei vollständig neu geschrieben: genau eine Fassung, keine früheren Revisionen, "
                 "keine nicht referenzierten Objekte (geprüft)"]
        if unchecked:
            lines.append("⚠ Prüfung der gespeicherten Datei UNVOLLSTÄNDIG – einzelne Inhalte konnten nicht "
                         "geprüft werden (siehe unten). Für diese Inhalte gibt es keine Aussage.")
        else:
            lines.append("✓ Gespeicherte Datei vor dem Ersetzen geprüft (Text, Bilder, Anmerkungen, Felder, "
                         "Metadaten, Alternativtexte, Anhänge, weitere PDF-Objekte)")
        if self.redacted_image_digests:
            lines.append("✓ Originalbilder in den geschwärzten Flächen nicht mehr in der Datei")
        if n_regions:
            lines.append("✓ %d geschwärzte Fläche(n): kein Text mehr vorhanden" % n_regions)
        if self.redacted_full_terms:
            lines.append("✓ Begriff(e) %s: nicht mehr im Seitentext, in Metadaten, Lesezeichen, Kommentaren, "
                         "Feldern, Links oder Textfeld-Daten" % ", ".join("«%s»" % t for t in
                                                                          sorted(self.redacted_full_terms)[:5]))
            if not any(t in found for t in self.redacted_full_terms):
                lines.append("✓ Rohdaten und durchsuchbare Datenströme: Begriff(e) nicht gefunden")
        if found:
            lines.append("")
            lines.append("GEFUNDENE RESTE (bewusst so gespeichert):")
            lines += ["⚠ %s: %s" % (k, ", ".join(sorted(v))) for k, v in sorted(found.items())]
        if unchecked:
            lines.append("")
            lines.append("NICHT GEPRÜFT (bewusst akzeptiert):")
            lines += ["⚠ %s" % u for u in unchecked]
        lines.append("ℹ Inhalte in Bildern (z. B. eingescannter Text) werden nur in den geschwärzten Flächen "
                     "entfernt – nicht per Textsuche gefunden.")
        if self.undo_stack or self.redo_stack:
            self.undo_stack.clear()
            self.redo_stack.clear()
            self._update_enabled()
            lines.append("✓ Rückgängig-Verlauf gelöscht (enthielt den ungeschwärzten Inhalt)")
        QMessageBox.information(self, "Schwärzungsbericht", "Gespeichert: %s\n\n%s"
                                % (os.path.basename(path), "\n".join(lines)))

    def save(self):
        if not self.doc:
            return False
        if not self.path:
            return self.save_as()
        # Wurde die Datei inzwischen von einem anderen Programm geändert?
        if self.disk_fp and os.path.exists(self.path) and sec.fingerprint_changed(self.disk_fp, self.path):
            r = QMessageBox.question(
                self, APP_NAME, "«%s» wurde seit dem Öffnen ausserhalb des PDF Editors geändert.\n\n"
                "Trotzdem überschreiben? (Mit «Nein» kannst du unter einem anderen Namen speichern.)"
                % os.path.basename(self.path), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return self.save_as()
        if not self._resolve_pending_marks():
            return False
        if self.secret_redacted and self.source_path and not getattr(self, "_overwrite_confirmed", False) \
                and os.path.abspath(self.path) == os.path.abspath(self.source_path):
            r = QMessageBox.question(
                self, "Geschwärztes Dokument speichern",
                "Das Dokument enthält Schwärzungen.\n\nEmpfohlen: als NEUE Datei speichern – das Original "
                "«%s» bleibt unverändert.\n\nJa = als neue Datei speichern…\nNein = Original überschreiben\n"
                "Abbrechen = nicht speichern" % os.path.basename(self.path),
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Yes)
            if r == QMessageBox.Yes:
                return self.save_as(suffix="_geschwaerzt")
            if r != QMessageBox.No:
                return False
            self._overwrite_confirmed = True
        try:
            if not self._offer_sanitize():
                return False
            if not self._write_reported(self.path):
                return False
        finally:
            self._overwrite_confirmed = False
        self.disk_fp = sec.file_fingerprint(self.path)
        self.modified = False
        self._update_title()
        self._add_recent(self.path)
        self.statusBar().showMessage("Gespeichert: %s" % self.path, 5000)
        self._after_redacted_save(self.path)
        return True

    def _write_reported(self, path, doc=None, **extra):
        """Speichert mit verständlichen Fehlermeldungen. Original bleibt bei Fehlern unverändert."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._write(path, doc=doc, **extra)
            return True
        except PermissionError:
            msg = ("Speichern nicht möglich – keine Schreibrechte oder die Datei ist in einem anderen "
                   "Programm geöffnet.\nBitte «Speichern unter…» verwenden.")
        except sec.SecurityError as ex:
            msg = "Speichern abgebrochen: %s" % ex
        except OSError as ex:
            msg = "Speichern nicht möglich: %s" % (ex.strerror or type(ex).__name__)
        except Exception as ex:
            msg = "Fehler beim Speichern (%s)." % type(ex).__name__
        finally:
            QApplication.restoreOverrideCursor()
        QMessageBox.warning(self, APP_NAME, msg + "\n\nDie vorhandene Datei wurde nicht verändert.")
        return False

    def _ask_save_path(self, title, suffix="", default_name=None):
        base = os.path.splitext(self.path)[0] if self.path else os.path.join(os.path.expanduser("~"), "Dokument")
        suggestion = default_name or (base + suffix + ".pdf")
        path, _ = QFileDialog.getSaveFileName(self, title, suggestion, "PDF-Dateien (*.pdf)")
        if path and not path.lower().endswith(".pdf"):
            path += ".pdf"
        return path

    def save_as(self, suffix=None):
        if not self.doc:
            return False
        if suffix is None:
            suffix = ("_geschwaerzt" if self.secret_redacted or self.mark_count() else "_bearbeitet") \
                if self.path else ""
        path = self._ask_save_path("Speichern unter", suffix)
        if not path:
            return False
        old, old_fp = self.path, self.disk_fp
        self.path, self.disk_fp = path, None
        if not self.save():
            self.path, self.disk_fp = old, old_fp
            return False
        return True

    def save_compressed(self):
        if not self.doc:
            return
        levels = ["Stark (Bilder 96 dpi) – kleinste Datei", "Mittel (Bilder 150 dpi) – empfohlen",
                  "Leicht (Bilder 200 dpi) – beste Qualität"]
        lv, ok = QInputDialog.getItem(self, "Verkleinert speichern", "Komprimierung:", levels, 1, False)
        if not ok:
            return
        dpi, quality = {0: (96, 60), 1: (150, 75), 2: (200, 85)}[levels.index(lv)]
        if not self._resolve_pending_marks():
            return
        path = self._ask_save_path("Verkleinert speichern", "_klein")
        if not path:
            return
        if not self._offer_sanitize():
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            data = self.doc.tobytes()
            before = len(data)
            notes = []
            # Bilder und Schriften (auch aus fremden PDFs) nur im begrenzten Prüfprozess verarbeiten (ab 1.9.3)
            try:
                opt, step_notes = sec.probe_optimize(data, subset=True, images=dict(
                    dpi_threshold=dpi + 20, dpi_target=dpi, quality=quality))
                out = sec.reopen(opt)
                if out.page_count != self.doc.page_count:
                    raise sec.SecurityError("Seitenzahl stimmt nicht")
                if any(n.startswith("images:") for n in step_notes):
                    notes.append("Bilder konnten nicht komprimiert werden.")
                if any(n.startswith("fonts:") for n in step_notes):
                    notes.append("Schriften konnten nicht reduziert werden.")
            except sec.SecurityError as ex:
                out = sec.reopen(data)
                notes.append("Bilder und Schriften wurden nicht verkleinert (Prüfprozess: %s)." % ex)
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, "Fehler beim Vorbereiten: %s" % ex)
            return
        QApplication.restoreOverrideCursor()
        if not self._write_reported(path, doc=out, garbage=4, deflate=True, deflate_images=True,
                                    deflate_fonts=True, clean=True):
            return
        after = os.path.getsize(path)
        QMessageBox.information(self, APP_NAME, "Gespeichert: %s\n\nVorher: %.1f MB\nNachher: %.1f MB (%d %% kleiner)"
                                % (os.path.basename(path), before / 1e6, after / 1e6,
                                   max(0, round(100 - after * 100 / max(before, 1))))
                                + ("\n\n" + "\n".join(notes) if notes else ""))

    def protect_dialog(self):
        if not self.doc:
            return
        dlg = PasswordDialog(self)
        if dlg.exec() != PasswordDialog.Accepted:
            return
        v = dlg.values()
        if not self._resolve_pending_marks():
            return
        path = self._ask_save_path("Geschützte Kopie speichern", "_geschuetzt")
        if not path:
            return
        perm = fz.PDF_PERM_ACCESSIBILITY
        if v["allow_print"]:
            perm |= fz.PDF_PERM_PRINT | fz.PDF_PERM_PRINT_HQ
        if v["allow_copy"]:
            perm |= fz.PDF_PERM_COPY
        if v["allow_edit"]:
            perm |= fz.PDF_PERM_MODIFY | fz.PDF_PERM_ANNOTATE | fz.PDF_PERM_FORM | fz.PDF_PERM_ASSEMBLE
        if not self._offer_sanitize():
            return
        if not self._write_reported(path, encryption=fz.PDF_ENCRYPT_AES_256, user_pw=v["user"],
                                    owner_pw=v["owner"], permissions=perm):
            return
        self.statusBar().showMessage("Geschützte Kopie gespeichert: %s" % path, 6000)

    def remove_protection(self):
        if self.open_password and QMessageBox.question(
                self, APP_NAME, "Passwortschutz beim nächsten Speichern entfernen?") == QMessageBox.Yes:
            self.open_password = None
            self._set_modified()

    def export_images(self):
        if not self.doc:
            return
        sel = self.selected_pages()
        choices = ["Alle Seiten (%d)" % self.doc.page_count, "Ausgewählte Seite(n) (%d)" % len(sel)]
        c, ok = QInputDialog.getItem(self, "Als Bilder exportieren", "Seiten:", choices, 0, False)
        if not ok:
            return
        pages = list(range(self.doc.page_count)) if c == choices[0] else sel
        dpi, ok = QInputDialog.getInt(self, "Als Bilder exportieren", "Auflösung (dpi):", 150, 36, 600, 25)
        if not ok:
            return
        folder = QFileDialog.getExistingDirectory(self, "Zielordner wählen",
                                                  os.path.dirname(self.path) if self.path else os.path.expanduser("~"))
        if not folder:
            return
        base = os.path.splitext(os.path.basename(self.path or "Dokument.pdf"))[0]
        targets = [(p, os.path.join(folder, "%s_Seite_%03d.png" % (base, p + 1))) for p in pages]
        existing = [t for _, t in targets if os.path.exists(t)]
        if existing and QMessageBox.question(
                self, APP_NAME, "%d Datei(en) existieren bereits im Zielordner (z. B. «%s»).\n\nÜberschreiben?"
                % (len(existing), os.path.basename(existing[0]))) != QMessageBox.Yes:
            return
        prog = QProgressDialog("Exportiere Seiten…", "Abbrechen", 0, len(pages), self)
        prog.setWindowModality(Qt.WindowModal)
        done, reduced, failed = 0, 0, 0
        for i, (p, target) in enumerate(targets):
            if prog.wasCanceled():
                break
            prog.setValue(i)
            try:
                page = self.doc[p]
                scale = sec.safe_scale(page.rect, dpi / 72)
                if scale < dpi / 72 - 1e-6:
                    reduced += 1
                page.get_pixmap(matrix=fz.Matrix(scale, scale), annots=True).save(target)
                done += 1
            except Exception:
                failed += 1
        prog.setValue(len(pages))
        msg = "%d Bild(er) gespeichert in %s" % (done, folder)
        if reduced:
            msg += " – %d sehr grosse Seite(n) mit reduzierter Auflösung" % reduced
        if failed:
            msg += " – %d Seite(n) fehlerhaft, übersprungen" % failed
        self.statusBar().showMessage(msg, 8000)

    def print_dialog(self):
        if not self.doc:
            return
        from PySide6.QtPrintSupport import QAbstractPrintDialog, QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(os.path.basename(self.path or "Dokument"))
        n = self.doc.page_count
        dlg = QPrintDialog(printer, self)
        dlg.setMinMax(1, n)
        dlg.setFromTo(1, n)
        dlg.setOption(QAbstractPrintDialog.PrintCurrentPage, True)
        dlg.setOption(QAbstractPrintDialog.PrintPageRange, True)
        if dlg.exec() != QPrintDialog.Accepted:
            return
        rng = printer.printRange()
        if rng == QPrinter.PageRange:
            pages = list(range(max(1, printer.fromPage()) - 1, min(n, printer.toPage())))
        elif rng == QPrinter.CurrentPage:
            pages = [self.view.current_page()]
        else:
            pages = list(range(n))
        self.render_to_printer(printer, pages)

    def render_to_printer(self, printer, pages):
        painter = QPainter()
        if not painter.begin(printer):
            QMessageBox.warning(self, APP_NAME, "Drucker konnte nicht gestartet werden.")
            return
        dpi = min(printer.resolution(), 300)
        prog = QProgressDialog("Drucke…", "Abbrechen", 0, len(pages), self)
        prog.setWindowModality(Qt.WindowModal)
        try:
            for i, p in enumerate(pages):
                if prog.wasCanceled():
                    break
                prog.setValue(i)
                if i:
                    printer.newPage()
                page = self.doc[p]
                scale = sec.safe_scale(page.rect, dpi / 72)
                if scale <= 0:
                    continue
                pix = page.get_pixmap(matrix=fz.Matrix(scale, scale), annots=True, alpha=False)
                img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
                area = painter.viewport()
                if (img.width() > img.height()) != (area.width() > area.height()):
                    img = img.transformed(QTransform().rotate(90))
                s = img.size().scaled(area.size(), Qt.KeepAspectRatio)
                x = area.x() + (area.width() - s.width()) // 2
                y = area.y() + (area.height() - s.height()) // 2
                painter.drawImage(QRectF(x, y, s.width(), s.height()), img)
        finally:
            painter.end()
            prog.setValue(len(pages))
        self.statusBar().showMessage("%d Seite(n) an den Drucker gesendet." % len(pages), 5000)

    def maybe_save(self):
        """Vor dem Schliessen/Ersetzen: bei ungespeicherten Änderungen Speichern/Verwerfen/Abbrechen fragen."""
        if not self.doc or not self.modified:
            return True
        self.raise_()
        self.activateWindow()
        r = QMessageBox.question(
            self, APP_NAME, "«%s» enthält ungespeicherte Änderungen.\n\nVorher speichern?\n\n"
            "Speichern = Änderungen sichern · Verwerfen = Änderungen gehen verloren · Abbrechen = zurück"
            % os.path.basename(self.path or "Unbenannt"),
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Save:
            return self.save()
        if r == QMessageBox.Discard:
            self.modified = False          # nicht ein zweites Mal fragen
            self._update_title()
            return True
        return False

    def closeEvent(self, e):
        if self.maybe_save():
            e.accept()
            if self in OPEN_WINDOWS:
                OPEN_WINDOWS.remove(self)
        else:
            e.ignore()

    def open_in_new_window(self, path=None):
        """PDF in einem weiteren Fenster öffnen; das aktuelle Dokument bleibt unverändert offen."""
        if not path:
            start = os.path.dirname(self.path) if self.path else os.path.expanduser("~")
            path, _ = QFileDialog.getOpenFileName(self, "In neuem Fenster öffnen", start,
                                                  "PDF-Dateien (*.pdf);;Alle Dateien (*)")
            if not path:
                return None
        w = MainWindow()
        OPEN_WINDOWS.append(w)
        w.resize(self.size())
        w.move(self.pos() + QPoint(32, 32))
        w.show()
        if not w.open_file(path):
            w.close()
            return None
        return w

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(".pdf") for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(".pdf")]
        if not paths:
            return
        if self.doc:
            box = QMessageBox(self)
            box.setWindowTitle(APP_NAME)
            box.setIcon(QMessageBox.Question)
            box.setText("Was soll mit %s geschehen?" % (
                "«%s»" % os.path.basename(paths[0]) if len(paths) == 1 else "den %d PDFs" % len(paths)))
            b_app = box.addButton("Am Ende anhängen", QMessageBox.AcceptRole)
            b_open = box.addButton("In diesem Fenster öffnen", QMessageBox.ActionRole)
            b_new = box.addButton("In neuem Fenster öffnen", QMessageBox.ActionRole)
            box.addButton("Abbrechen", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is b_app:
                self.insert_pdfs(paths, self.doc.page_count)
                return
            if box.clickedButton() is b_new:
                w = self.open_in_new_window(paths[0])
                if w is not None and len(paths) > 1:
                    w.insert_pdfs(paths[1:], w.doc.page_count)
                return
            if box.clickedButton() is not b_open:
                return
        if self.maybe_save():
            if self.open_file(paths[0]) and len(paths) > 1:
                self.insert_pdfs(paths[1:], self.doc.page_count)

    # ======================================================================
    # Miniaturen
    # ======================================================================
    def _build_thumbs(self):
        self.thumbs.clear()
        if not self.doc:
            return
        for i in range(self.doc.page_count):
            it = QListWidgetItem(self.thumbs.make_icon(None, i + 1), "")
            it.setData(Qt.UserRole, i)
            it.setToolTip("Seite %d" % (i + 1))
            self.thumbs.addItem(it)
        self._thumb_queue = list(range(self.doc.page_count))
        self._thumb_timer.start(5)

    def _render_next_thumb(self):
        if not self._thumb_queue or not self.doc:
            self._thumb_timer.stop()
            return
        self._render_thumb(self._thumb_queue.pop(0))

    def _render_thumb(self, pno):
        if not self.doc or pno >= self.thumbs.count():
            return
        try:
            page = self.doc[pno]
            if page.rect.width < 1 or page.rect.height < 1:
                return
            z = 2 * min(ThumbList.THUMB_W / page.rect.width, ThumbList.THUMB_H / page.rect.height)
            z = sec.safe_scale(page.rect, z, max_pixels=1_000_000)
            pix = page.get_pixmap(matrix=fz.Matrix(z, z), alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
            self.thumbs.item(pno).setIcon(self.thumbs.make_icon(img, pno + 1))
        except Exception:
            pass   # fehlerhafte Seite: Platzhalter bleibt

    # ======================================================================
    # Undo / Redo / Änderungen
    # ======================================================================
    def _redaction_state(self):
        return (list(self.redaction_regions), set(self.redacted_full_terms), set(self.redacted_terms),
                set(self.pending_terms), set(self.redacted_image_digests))

    def _set_redaction_state(self, meta):
        if meta is not None:
            self.redaction_regions, self.redacted_full_terms, self.redacted_terms = \
                list(meta[0]), set(meta[1]), set(meta[2])
            if len(meta) >= 5:
                self.pending_terms, self.redacted_image_digests = set(meta[3]), set(meta[4])

    def _snap(self):
        sn = Snap(self.doc.tobytes())
        sn.meta = self._redaction_state()
        return sn

    @property
    def secret_redacted(self):
        """Wurde im Dokument (noch gültig) geschwärzt?"""
        return bool(self.redaction_regions or self.redacted_full_terms)

    def _snapshot(self):
        self.undo_stack.append(self._snap())
        self.redo_stack.clear()
        self._trim_undo()

    def _trim_undo(self):
        """Begrenzt Anzahl und Speicherverbrauch von Rückgängig/Wiederholen."""
        while len(self.undo_stack) > self.MAX_UNDO:
            self.undo_stack.pop(0)
        total = sum(map(len, self.undo_stack)) + sum(map(len, self.redo_stack))
        while total > sec.UNDO_BUDGET_BYTES and len(self.undo_stack) > 1:
            total -= len(self.undo_stack.pop(0))
            if not self.undo_note_shown:
                self.undo_note_shown = True
                self.statusBar().showMessage("Grosses Dokument: Es werden weniger Rückgängig-Schritte "
                                             "gespeichert, um Arbeitsspeicher zu sparen.", 8000)

    def _restore(self, data):
        self.doc = sec.reopen(data)
        self._structure_changed()

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self._snap())
            sn = self.undo_stack.pop()
            self._restore(sn)
            self._set_redaction_state(getattr(sn, "meta", None))

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self._snap())
            sn = self.redo_stack.pop()
            self._restore(sn)
            self._set_redaction_state(getattr(sn, "meta", None))

    def _set_modified(self):
        self.modified = True
        self._update_title()
        self._update_enabled()

    def _page_changed(self, pno):
        self.marks_cache.pop(pno, None)
        self.words_cache.pop(pno, None)
        self.chars_cache.pop(pno, None)
        self.spans_cache.pop(pno, None)
        self.boxes_cache.pop(pno, None)
        self.objs_cache.pop(pno, None)
        self.view.refresh_page(pno)
        self.view.draw_obj_selection()
        self._render_thumb(pno)
        self._set_modified()
        self._comments_dirty = True
        if self.sidebar.currentIndex() == 2:
            self.refresh_comments()

    def _invalidate_caches(self):
        self.words_cache, self.spans_cache, self.boxes_cache, self.objs_cache = {}, {}, {}, {}
        self.chars_cache = {}
        self.marks_cache = {}

    def _modify(self, pno, func):
        """Änderung an einer Seite mit Undo-Punkt und Fehlerbehandlung."""
        if not self.doc:
            return False
        self._snapshot()
        try:
            func(self.doc[pno])
        except Exception as ex:
            self.doc = sec.reopen(self.undo_stack.pop())
            self._structure_changed()
            QMessageBox.critical(self, APP_NAME, "Die Änderung konnte nicht ausgeführt werden:\n%s" % ex)
            return False
        self._page_changed(pno)
        return True

    def _modify_pages(self, pages, func, msg=None):
        """Änderung an mehreren Seiten (ein Undo-Schritt)."""
        if not self.doc:
            return False
        self._snapshot()
        try:
            for p in pages:
                func(self.doc[p], p)
        except Exception as ex:
            self.doc = sec.reopen(self.undo_stack.pop())
            self._structure_changed()
            QMessageBox.critical(self, APP_NAME, "Die Änderung konnte nicht ausgeführt werden:\n%s" % ex)
            return False
        for p in pages:
            self._page_changed(p)
        if msg:
            self.statusBar().showMessage(msg, 5000)
        return True

    # ======================================================================
    # Seiten verwalten
    # ======================================================================
    def _structure_changed(self, select=None):
        self._invalidate_caches()
        self.search_hits, self.search_idx = [], -1
        self.search_label.setText("")
        n = self.doc.page_count
        self.page_spin.setMaximum(n)
        self.page_count.setText(" / %d " % n)
        self.view.rebuild(keep_position=True)
        self._build_thumbs()
        self.refresh_bookmarks()
        self._comments_dirty = True
        if self.sidebar.currentIndex() == 2:
            self.refresh_comments()
        self._set_modified()
        if select:
            select = [p for p in select if 0 <= p < n] or [n - 1]
            self.thumbs.clearSelection()
            for p in select:
                self.thumbs.item(p).setSelected(True)
            self.thumbs.setCurrentRow(select[0], QItemSelectionModel.NoUpdate)
            self.view.goto_page(select[0])

    def _doc_op(self, func, msg=None):
        if not self.doc:
            return False
        self._snapshot()
        try:
            select = func()
        except Exception as ex:
            self.doc = sec.reopen(self.undo_stack.pop())
            self._structure_changed()
            QMessageBox.critical(self, APP_NAME, "Die Aktion konnte nicht ausgeführt werden:\n%s" % ex)
            return False
        if select is None:
            self.undo_stack.pop()
            return False
        self._structure_changed(select)
        if msg:
            self.statusBar().showMessage(msg, 4000)
        return True

    def selected_pages(self):
        rows = sorted(self.thumbs.row(it) for it in self.thumbs.selectedItems())
        return rows or [self.view.current_page()]

    def insert_blank(self, after=True):
        def op():
            ref = self.selected_pages()[-1 if after else 0]
            r = self.doc[ref].rect
            at = ref + 1 if after else ref
            self.doc.new_page(pno=at, width=r.width, height=r.height)
            return [at]
        self._doc_op(op, "Leere Seite eingefügt.")

    def _open_source(self, path):
        src, _pw, _rep, _fp = self._safe_open(path)
        if src is not None and src.page_count + self.doc.page_count > sec.MAX_PAGES:
            raise sec.SecurityError("Zusammen wären es mehr als %d Seiten." % sec.MAX_PAGES)
        return src

    def insert_pdfs(self, paths, at):
        if not self.doc:
            if paths and self.open_file(paths[0]) and len(paths) > 1:
                self.insert_pdfs(paths[1:], self.doc.page_count)
            return
        sources = []
        for p in paths:
            try:
                src = self._open_source(p)
            except sec.SecurityError as ex:
                QMessageBox.warning(self, APP_NAME, "«%s» wird nicht eingefügt:\n%s" % (os.path.basename(p), ex))
                continue
            except Exception:
                QMessageBox.warning(self, APP_NAME, "«%s» ist beschädigt und wird nicht eingefügt." % os.path.basename(p))
                continue
            if src is not None and src.page_count:
                sources.append(src)
        if not sources:
            return

        def op():
            pos = max(0, min(at, self.doc.page_count))
            first = pos
            for src in sources:
                self.doc.insert_pdf(src, start_at=pos if pos < self.doc.page_count else -1)
                pos += src.page_count
            return list(range(first, pos))
        self._doc_op(op, "%d Seite(n) eingefügt." % sum(s.page_count for s in sources))

    def insert_pdf_dialog(self, at_end=False):
        start = os.path.dirname(self.path) if self.path else os.path.expanduser("~")
        paths, _ = QFileDialog.getOpenFileNames(self, "PDF anhängen" if at_end else "PDF einfügen",
                                                start, "PDF-Dateien (*.pdf)")
        if not paths:
            return
        if not self.doc:
            self.insert_pdfs(paths, 0)
            return
        self.insert_pdfs(paths, self.doc.page_count if at_end else self.selected_pages()[-1] + 1)

    def insert_images_as_pages(self):
        if not self.doc:
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "Bilder als Seiten einfügen", "",
                                                "Bilder (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
        if not paths:
            return
        sizes = {}
        for p in paths:
            try:
                sizes[p] = sec.check_image_file(p)
            except sec.SecurityError as ex:
                QMessageBox.warning(self, APP_NAME, "«%s» wird nicht eingefügt:\n%s" % (os.path.basename(p), ex))
        paths = [p for p in paths if p in sizes]
        if not paths:
            return
        at = self.selected_pages()[-1] + 1

        def op():
            pos = at
            for p in paths:
                iw, ih = sizes[p]
                w, h = (842, 595) if iw > ih else (595, 842)
                page = self.doc.new_page(pno=pos, width=w, height=h)
                page.insert_image(page.rect + (20, 20, -20, -20), filename=p, keep_proportion=True)
                pos += 1
            return list(range(at, pos))
        self._doc_op(op, "%d Bild(er) als Seiten eingefügt." % len(paths))

    def _apply_order(self, order, select):
        self.doc.select(order)
        return select

    def _thumbs_reordered(self):
        order = [self.thumbs.item(i).data(Qt.UserRole) for i in range(self.thumbs.count())]
        if order == list(range(len(order))) or sorted(order) != list(range(self.doc.page_count)):
            self._build_thumbs()
            return
        moved = [i for i in range(self.thumbs.count()) if self.thumbs.item(i).isSelected()]
        self._doc_op(lambda: self._apply_order(order, moved or [0]), "Seitenreihenfolge geändert.")

    def move_pages(self, delta):
        rows = self.selected_pages()
        n = self.doc.page_count
        if (delta < 0 and rows[0] == 0) or (delta > 0 and rows[-1] == n - 1):
            return
        order = list(range(n))
        for r in (rows if delta < 0 else reversed(rows)):
            order[r], order[r + delta] = order[r + delta], order[r]
        self._doc_op(lambda: self._apply_order(order, [r + delta for r in rows]))

    def rotate_pages(self, angle):
        rows = self.selected_pages()

        def op():
            for r in rows:
                page = self.doc[r]
                page.set_rotation((page.rotation + angle) % 360)
            return rows
        self._doc_op(op, "%d Seite(n) gedreht." % len(rows))

    def duplicate_pages(self):
        rows = self.selected_pages()

        def op():
            for r in reversed(rows):
                self.doc.fullcopy_page(r, r + 1)
            return [r + i + 1 for i, r in enumerate(rows)]
        self._doc_op(op, "%d Seite(n) dupliziert." % len(rows))

    def delete_pages(self):
        rows = self.selected_pages()
        n = self.doc.page_count
        if len(rows) >= n:
            QMessageBox.information(self, APP_NAME, "Es muss mindestens eine Seite übrig bleiben.")
            return
        txt = "Seite %d" % (rows[0] + 1) if len(rows) == 1 else "%d Seiten" % len(rows)
        if QMessageBox.question(self, APP_NAME, "%s löschen?" % txt) != QMessageBox.Yes:
            return
        keep = [i for i in range(n) if i not in set(rows)]
        self._doc_op(lambda: self._apply_order(keep, [min(rows[0], len(keep) - 1)]), "%s gelöscht." % txt)

    def extract_pages(self):
        if not self.doc:
            return
        if not self._resolve_pending_marks():
            return
        rows = self.selected_pages()
        base = os.path.splitext(os.path.basename(self.path or "Dokument.pdf"))[0]
        folder = os.path.dirname(self.path) if self.path else os.path.expanduser("~")
        path = self._ask_save_path("Seiten als PDF speichern", default_name=os.path.join(
            folder, "%s_Seiten_%s.pdf" % (base, "-".join(str(r + 1) for r in rows[:6]))))
        if not path:
            return
        try:
            out = fz.open()
            for r in rows:
                out.insert_pdf(self.doc, from_page=r, to_page=r)
            self._accepted_residue, self._accepted_unchecked = set(), set()   # Export: keine Reste akzeptiert
            sec.atomic_save(out, path, garbage=4 if self.redacted else 3, deflate=True, clean=self.redacted,
                            verify=self._redaction_verifier_for_pages(rows) if self.secret_redacted else None)
        except Exception as ex:
            QMessageBox.critical(self, APP_NAME, "Fehler beim Speichern – die Datei wurde nicht geschrieben.\n%s"
                                 % (ex if isinstance(ex, sec.SecurityError) else type(ex).__name__))
            return
        self.statusBar().showMessage("%d Seite(n) gespeichert: %s" % (len(rows), path), 5000)

    def _redaction_verifier_for_pages(self, rows):
        """Prüfung für «Seiten als neue PDF»: Flächen-Seiten auf die neue Nummerierung umrechnen."""
        pos = {p: i for i, p in enumerate(rows)}
        regions = [(pos[pno], r) for pno, r in self._regions_now() if pno in pos]     # jede Fläche
        return self._redaction_verifier(regions)

    def _thumb_context_menu(self, pos):
        if not self.doc:
            return
        it = self.thumbs.itemAt(pos)
        if it is not None and not it.isSelected():
            self.thumbs.clearSelection()
            it.setSelected(True)
        n_sel = len(self.selected_pages())
        m = QMenu(self)
        m.addAction(self.a_blank_before)
        m.addAction(self.a_blank_after)
        m.addAction("PDF hier einfügen…").triggered.connect(self.insert_pdf_dialog)
        m.addAction(self.a_images_pages)
        m.addSeparator()
        for a in (self.a_page_up, self.a_page_down, self.a_rot_left, self.a_rot_right, self.a_dup):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_extract)
        m.addAction("🗑 %s löschen" % ("Seite" if n_sel == 1 else "%d Seiten" % n_sel)).triggered.connect(self.delete_pages)
        m.exec(self.thumbs.viewport().mapToGlobal(pos))

    # ======================================================================
    # Lesezeichen
    # ======================================================================
    def refresh_bookmarks(self):
        self.bookmarks.clear()
        if not self.doc:
            return
        toc = self.doc.get_toc(simple=True)
        stack = [(0, self.bookmarks.invisibleRootItem())]
        for i, (lvl, title, page) in enumerate(toc):
            while stack and stack[-1][0] >= lvl:
                stack.pop()
            parent = stack[-1][1] if stack else self.bookmarks.invisibleRootItem()
            it = QTreeWidgetItem(parent, ["%s" % title])
            it.setData(0, Qt.UserRole, i)
            it.setToolTip(0, "%s – Seite %d" % (title, page))
            stack.append((lvl, it))
        self.bookmarks.expandAll()

    def _bookmark_clicked(self, item):
        toc = self.doc.get_toc(simple=True)
        i = item.data(0, Qt.UserRole)
        if i is not None and i < len(toc) and toc[i][2] > 0:
            self.view.goto_page(toc[i][2] - 1)

    def _toc_op(self, toc, msg):
        self._snapshot()
        try:
            self.doc.set_toc(toc)
        except Exception as ex:
            self.doc = sec.reopen(self.undo_stack.pop())
            self._structure_changed()
            QMessageBox.critical(self, APP_NAME, "Lesezeichen konnten nicht gespeichert werden:\n%s" % ex)
            return
        self.refresh_bookmarks()
        self._set_modified()
        self.statusBar().showMessage(msg, 4000)

    def add_bookmark(self):
        if not self.doc:
            return
        pno = self.view.current_page()
        first = next((l.strip() for l in self.doc[pno].get_text().splitlines() if l.strip()), "")
        title, ok = QInputDialog.getText(self, "Lesezeichen", "Titel für Seite %d:" % (pno + 1),
                                         text=first[:60] or "Seite %d" % (pno + 1))
        if not ok or not title.strip():
            return
        toc = self.doc.get_toc(simple=True)
        idx = next((i for i, e in enumerate(toc) if e[0] == 1 and e[2] > pno + 1), len(toc))
        toc.insert(idx, [1, title.strip(), pno + 1])
        self._toc_op(toc, "Lesezeichen hinzugefügt.")
        self.sidebar.setCurrentIndex(1)

    def _current_bookmark(self):
        it = self.bookmarks.currentItem()
        return None if it is None else it.data(0, Qt.UserRole)

    def rename_bookmark(self):
        i = self._current_bookmark()
        if i is None:
            return
        toc = self.doc.get_toc(simple=True)
        title, ok = QInputDialog.getText(self, "Lesezeichen", "Neuer Titel:", text=toc[i][1])
        if ok and title.strip():
            toc[i][1] = title.strip()
            self._toc_op(toc, "Lesezeichen umbenannt.")

    def delete_bookmark(self):
        i = self._current_bookmark()
        if i is None:
            return
        toc = self.doc.get_toc(simple=True)
        lvl = toc[i][0]
        j = i + 1
        while j < len(toc) and toc[j][0] > lvl:
            j += 1
        del toc[i:j]
        self._toc_op(toc, "Lesezeichen gelöscht.")

    # ======================================================================
    # Kommentarliste
    # ======================================================================
    def refresh_comments(self):
        if not self._comments_dirty and self.comments.count():
            return
        self._comments_dirty = False
        self.comments.clear()
        if not self.doc:
            return
        count = 0
        for pno in range(self.doc.page_count):
            page = self.doc[pno]
            for a in page.annots():
                if a.type[0] in (fz.PDF_ANNOT_POPUP, fz.PDF_ANNOT_REDACT):
                    continue
                kind = ANNOT_NAMES.get(a.type[0], a.type[1])
                content = (a.info.get("content") or "").strip()
                if a.type[0] in (fz.PDF_ANNOT_HIGHLIGHT, fz.PDF_ANNOT_UNDERLINE, fz.PDF_ANNOT_STRIKE_OUT,
                                 fz.PDF_ANNOT_SQUIGGLY):
                    content = page.get_textbox(a.rect).strip().replace("\n", " ")
                if content == "Image Stamp":
                    content = ""
                who = a.info.get("title") or ""
                text = "S. %d · %s%s" % (pno + 1, kind, (" · " + who) if who else "")
                if content:
                    text += "\n" + (content[:160] + ("…" if len(content) > 160 else ""))
                it = QListWidgetItem(text)
                it.setData(Qt.UserRole, (pno, a.xref, tuple(a.rect)))
                self.comments.addItem(it)
                count += 1
                if count >= 3000:
                    return
        if not count:
            it = QListWidgetItem("Keine Kommentare oder Markierungen.")
            it.setFlags(Qt.NoItemFlags)
            self.comments.addItem(it)

    def _comment_clicked(self, item):
        d = item.data(Qt.UserRole)
        if d:
            self.view.goto_page(d[0], fz.Rect(d[2]))

    def _comment_double_clicked(self, item):
        d = item.data(Qt.UserRole)
        if d:
            self.edit_note(d[0], d[1])

    # ======================================================================
    # Textanalyse
    # ======================================================================
    def words(self, pno):
        if pno not in self.words_cache:
            w = self.doc[pno].get_text("words")
            w.sort(key=lambda x: (x[5], x[6], x[7]))
            self.words_cache[pno] = w
        return self.words_cache[pno]

    def chars(self, pno):
        """Alle Zeichen der Seite in Lesereihenfolge (für «Text schwärzen» auf Buchstabenebene)."""
        if pno not in self.chars_cache:
            try:
                self.chars_cache[pno] = sec.page_chars(self.doc[pno])
            except Exception:
                self.chars_cache[pno] = []
        return self.chars_cache[pno]

    def select_chars(self, pno, start, end):
        """
        Zeichen zwischen Start- und Endpunkt in Lesereihenfolge (wie Textauswahl in PDF-Programmen,
        aber zeichengenau). Start/Ende = Zeichen unter dem Punkt bzw. das nächstgelegene. Liegt keiner
        der beiden Punkte auf (oder unmittelbar an) einem ausgewählten Zeichen, ist die Auswahl leer.
        """
        chars = [c for c in self.chars(pno)]
        if not chars:
            return []

        def nearest(p):
            best, bd = 0, None
            for i, c in enumerate(chars):
                r = c[2]
                if r.contains(p):
                    return i
                dx = max(r.x0 - p.x, 0, p.x - r.x1)
                dy = max(r.y0 - p.y, 0, p.y - r.y1)
                d = dx * dx + 4 * dy * dy
                if bd is None or d < bd:
                    best, bd = i, d
            return best

        a, b = nearest(start), nearest(end)
        if a > b:
            a, b = b, a
        sel = chars[a:b + 1]
        near = [c[2] + (-3, -3, 3, 3) for c in (chars[a], chars[b])]
        if not any(r.contains(start) or r.contains(end) for r in near):
            return []
        return sel

    def select_char_lines(self, pno, start, end):
        """Vorschau-Rechtecke je Zeile für die zeichengenaue Auswahl (ohne Leerzeichen am Rand)."""
        lines, order = {}, []
        for c in self.select_chars(pno, start, end):
            if not c[1].strip():
                continue
            k = c[0][:2]
            if k not in lines:
                lines[k] = fz.Rect(c[2])
                order.append(k)
            else:
                lines[k] |= c[2]
        return [lines[k] for k in order]

    def blocks(self, pno):
        """Textblöcke (Absätze) der Seite – ohne den Inhalt eigener Textfelder."""
        if pno not in self.spans_cache:
            try:
                d = self.doc[pno].get_text("dict", flags=fz.TEXTFLAGS_DICT & ~fz.TEXT_PRESERVE_IMAGES)
                blocks = group_blocks(d)
            except Exception:
                blocks = []
            boxes = [b.rect for b in self.boxes(pno) if b.data["kind"] != "image"]
            if boxes:   # Text in eigenen Textfeldern wird über das Feld bearbeitet
                blocks = [b for b in blocks if not any(r.contains(fz.Point((b["rect"].x0 + b["rect"].x1) / 2,
                                                                         (b["rect"].y0 + b["rect"].y1) / 2))
                                                       for r in boxes)]
            self.spans_cache[pno] = blocks
        return self.spans_cache[pno]

    def block_at(self, pno, pt):
        best = None
        for b in self.blocks(pno):
            r = b["rect"] + (-1, -1, 1, 1)
            if r.contains(pt) and (best is None or b["rect"].get_area() < best["rect"].get_area()):
                best = b
        return best

    def boxes(self, pno):
        if pno not in self.boxes_cache:
            try:
                self.boxes_cache[pno] = bx.list_boxes(self.doc, pno)
            except Exception:
                self.boxes_cache[pno] = []
        return self.boxes_cache[pno]

    def objects(self, pno):
        """Auswählbare Objekte der Seite: Textfelder/Formeln und Bilder/Stempel/Unterschriften."""
        if pno not in self.objs_cache:
            out = [Obj("box", b.name, b.rect, b) for b in self.boxes(pno)]
            try:
                for a in self.doc[pno].annots(types=[fz.PDF_ANNOT_STAMP]):
                    out.append(Obj("img", a.xref, a.rect))
            except Exception:
                pass
            self.objs_cache[pno] = out
        return self.objs_cache[pno]

    def on_obj_selection(self):
        pass

    def _select_after(self, pno, kind, key):
        """Nach einer Änderung das (neue) Objekt wieder auswählen."""
        self.objs_cache.pop(pno, None)
        obj = next((o for o in self.objects(pno) if o.kind == kind and o.key == key), None)
        self.view.select_obj(pno, obj) if obj is not None else self.view.select_obj(None)

    def delete_pressed(self):
        """Entf: löscht nur das ausgewählte Textfeld/Bild. Seiten werden nur per Rechtsklick gelöscht."""
        sel = self.view.selected_obj()
        if sel is not None:
            self.delete_object(*sel)
        elif self.doc:
            self.statusBar().showMessage("Nichts ausgewählt. Seiten löschen: Rechtsklick auf die Seite im "
                                         "Reiter «Seiten» → löschen.", 5000)

    def obj_at(self, pno, pt):
        """Oberstes Objekt am Punkt (Bild-Anmerkungen liegen immer oben)."""
        return next((o for o in reversed(self.objects(pno)) if o.rect.contains(pt)), None)

    def restack_selected(self, where):
        sel = self.view.selected_obj()
        if sel is None:
            self.statusBar().showMessage("Zuerst ein Bild oder Textfeld anklicken.", 4000)
            return
        self.restack_object(sel[0], sel[1], where)

    def restack_object(self, pno, obj, where):
        """Bild/Textfeld vor oder hinter andere Objekte bzw. hinter den Seitentext legen."""
        out = []
        texts = {"front": "ganz nach vorne gelegt", "forward": "eine Ebene nach vorne gelegt",
                 "backward": "eine Ebene nach hinten gelegt", "back": "hinter den Text gelegt"}

        def apply(page):
            name = obj.key
            if obj.kind == "img":        # Bild-Anmerkung (ältere Version) -> Bild im Seiteninhalt
                name = bx.annot_to_image(self.doc, pno, obj.key)
                if not name:
                    raise RuntimeError("Dieses Bild kann nicht umgeordnet werden (Stempel liegen immer oben).")
            bx.restack(self.doc, pno, name, where)
            out.append(name)
        if self._modify(pno, apply):
            self._select_after(pno, "box", out[0])
            self.statusBar().showMessage("%s %s." % (obj.label, texts[where]), 4000)

    def delete_object(self, pno, obj):
        def apply(page):
            if obj.kind == "box":
                bx.remove(self.doc, pno, obj.key)
            else:
                a = next((x for x in page.annots() if x.xref == obj.key), None)
                if a is not None:
                    page.delete_annot(a)
        self.view.select_obj(None)
        if self._modify(pno, apply):
            self.statusBar().showMessage("%s gelöscht (Strg+Z = rückgängig)." % obj.label, 4000)

    def edit_object(self, pno, obj):
        if obj.editable:
            self.edit_box(pno, obj.box)
        else:
            self.statusBar().showMessage("Bild: ziehen = verschieben, Rand/Ecke = Grösse ändern, "
                                         "Entf = löschen.", 5000)

    def move_object(self, pno, obj, dx, dy):
        if obj.kind == "box":
            return self.move_box(pno, obj.box, dx, dy)
        key = obj.key

        def apply(page):
            a = next((x for x in page.annots() if x.xref == key), None)
            if a is None:
                raise RuntimeError("Das Bild wurde nicht gefunden.")
            m = page.derotation_matrix
            d = fz.Point(dx, dy) * fz.Matrix(m.a, m.b, m.c, m.d, 0, 0)
            a.set_rect(fz.Rect(a.rect) + (d.x, d.y, d.x, d.y))
        if self._modify(pno, apply):
            self._select_after(pno, "img", key)
            self.statusBar().showMessage("Bild verschoben.", 2500)

    def resize_object(self, pno, obj, vrect, handle):
        if obj.kind == "box" and obj.box.data["kind"] == "image":
            out = []

            def apply_img(page):
                n = bx.resize_image(self.doc, pno, obj.key, vrect)
                if not n:
                    raise RuntimeError("Das Bild wurde nicht gefunden.")
                out.append(n)
            if self._modify(pno, apply_img):
                self._select_after(pno, "box", out[0])
                self.statusBar().showMessage("Bildgrösse: %.0f × %.0f pt" % (vrect.width, vrect.height), 4000)
            return
        if obj.kind == "box":
            return self.resize_box(pno, obj.box, vrect, handle)
        key = obj.key

        def apply(page):
            a = next((x for x in page.annots() if x.xref == key), None)
            if a is None:
                raise RuntimeError("Das Bild wurde nicht gefunden.")
            a.set_rect(te.view_rect_to_page(page, vrect))
        if self._modify(pno, apply):
            self._select_after(pno, "img", key)
            self.statusBar().showMessage("Bildgrösse: %.0f × %.0f pt" % (vrect.width, vrect.height), 4000)

    def scale_object(self, pno, obj, direction):
        """+ / −: Textfeld = Schrift ±1 pt (Feld wächst/schrumpft mit), Formel/Bild = ±10 %."""
        if obj.editable:
            d = obj.box.data
            step = 1.0 if d["size"] < 24 else 2.0
            new = max(2.0, min(400.0, d["size"] + direction * step))
            return self.set_box_font_size(pno, obj.box, new)
        page = self.doc[pno]
        r = te.page_rect_to_view(page, obj.rect)
        f = 1.1 if direction > 0 else 1 / 1.1
        c = fz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        w, h = r.width * f, r.height * f
        self.resize_object(pno, obj, fz.Rect(c.x - w / 2, c.y - h / 2, c.x + w / 2, c.y + h / 2), "br")

    def set_box_font_size(self, pno, box, new_size):
        """Schriftgrösse eines Textfelds ändern – das Feld wird automatisch grösser bzw. kleiner."""
        d = dict(box.data)
        old = d["size"]
        if abs(new_size - old) < 0.01:
            return
        d = scaled_box_data(d, new_size)
        name = box.name
        out = []

        def apply(page):
            tl = te.page_rect_to_view(page, box.rect).tl
            bx.remove(self.doc, pno, name)
            out.append(self._create_box(pno, tl, d))
        if self._modify(pno, apply):
            self._select_after(pno, "box", out[0])
            self.statusBar().showMessage("Schriftgrösse %.1f pt – Feld angepasst." % new_size, 3000)

    def box_at(self, pno, pt):
        if not self.doc:
            return None
        hit = None
        for b in self.boxes(pno):
            if b.rect.contains(pt):
                hit = b
        return hit

    def select_words(self, pno, start, end):
        words = self.words(pno)
        if not words:
            return []

        def nearest(p):
            best, bd = 0, None
            for i, w in enumerate(words):
                r = fz.Rect(w[:4])
                if r.contains(p):
                    return i
                dx = max(r.x0 - p.x, 0, p.x - r.x1)
                dy = max(r.y0 - p.y, 0, p.y - r.y1)
                d = dx * dx + 4 * dy * dy
                if bd is None or d < bd:
                    best, bd = i, d
            return best

        a, b = nearest(start), nearest(end)
        if a > b:
            a, b = b, a
        if a == b and fz.Rect(start, end).normalize().get_area() < 1 and not fz.Rect(words[a][:4]).contains(start):
            return []
        return words[a:b + 1]

    def select_lines(self, pno, start, end):
        lines = {}
        for w in self.select_words(pno, start, end):
            key = (w[5], w[6])
            r = fz.Rect(w[:4])
            lines[key] = lines[key] | r if key in lines else r
        return list(lines.values())

    def select_text(self, pno, start, end):
        words = self.select_words(pno, start, end)
        self.view.clear_selection()
        if not words:
            self.selected_text = ""
            return
        lines, order = {}, []
        for w in words:
            key = (w[5], w[6])
            if key not in lines:
                lines[key] = []
                order.append(key)
            lines[key].append(w[4])
        self.selected_text = "\n".join(" ".join(lines[k]) for k in order)
        c = QColor("#4a90e2")
        c.setAlpha(80)
        for r in self.select_lines(pno, start, end):
            self.view.add_overlay_rect(self.view.to_scene(pno, r), QPen(Qt.NoPen), c, persist=True)
        self.statusBar().showMessage("%d Zeichen ausgewählt – Strg+C zum Kopieren (Rechtsklick für mehr)."
                                     % len(self.selected_text), 6000)

    def copy_selection(self):
        if self.selected_text:
            QGuiApplication.clipboard().setText(self.selected_text)
            self.statusBar().showMessage("Text kopiert (%d Zeichen)." % len(self.selected_text), 3000)

    def erasable_at(self, pno, pt):
        """Anmerkung oder Formularfeld am Punkt -> ('annot'|'widget', rect, xref) oder None."""
        page = self.doc[pno]
        hit = None
        for a in page.annots():
            if a.rect.contains(pt):
                hit = ("annot", fz.Rect(a.rect), a.xref)
        if hit is None:
            for w in page.widgets():
                if w.rect.contains(pt):
                    hit = ("widget", fz.Rect(w.rect), w.xref)
        if hit is None:
            b = self.box_at(pno, pt)
            if b is not None:
                hit = ("box", fz.Rect(b.rect), b.name)
        return hit

    def annot_at(self, pno, pt, types=None):
        page = self.doc[pno]
        hit = None
        for a in page.annots():
            if a.rect.contains(pt) and (types is None or a.type[0] in types):
                hit = (a.xref, fz.Rect(a.rect))
        return hit

    def tooltip_at(self, pno, pt):
        page = self.doc[pno]
        if any(r.contains(pt) for r in self.marks(pno)):
            return ("<b>⬛ Zur Schwärzung markiert – noch NICHT geschwärzt</b><br>Der Inhalt ist noch vorhanden. "
                    "Endgültig: Bearbeiten → Markierte Bereiche endgültig schwärzen (Strg+Shift+Q).<br>"
                    "Markierung entfernen: Radierer oder Rechtsklick.")
        for a in page.annots(types=[fz.PDF_ANNOT_TEXT, fz.PDF_ANNOT_FREE_TEXT]):
            if a.rect.contains(pt):
                c = a.info.get("content") or ""
                who = a.info.get("title") or ""
                return ("<b>%s</b><br>" % who if who else "") + c.replace("\n", "<br>")
        for w in page.widgets():
            if w.rect.contains(pt):
                return "Formularfeld «%s» – klicken zum Ausfüllen" % w.field_name
        return None

    # ======================================================================
    # Klick im Lesemodus: Formulare ausfüllen, Notizen öffnen
    # ======================================================================
    def click_in_view(self, pno, pt):
        page = self.doc[pno]
        for w in page.widgets():
            if w.rect.contains(pt):
                self.fill_widget(pno, w.xref)
                return True
        hit = self.annot_at(pno, pt, [fz.PDF_ANNOT_TEXT, fz.PDF_ANNOT_FREE_TEXT])
        if hit:
            self.edit_note(pno, hit[0])
            return True
        return False

    def fill_widget(self, pno, xref):
        page = self.doc[pno]
        w = next((x for x in page.widgets() if x.xref == xref), None)
        if w is None:
            return
        t = w.field_type
        name = w.field_label or w.field_name
        if t == fz.PDF_WIDGET_TYPE_CHECKBOX:
            new = not (w.field_value not in (False, "Off", "", None))
            val = w.on_state() if new else "Off"
        elif t == fz.PDF_WIDGET_TYPE_RADIOBUTTON:
            val = w.on_state()
        elif t in (fz.PDF_WIDGET_TYPE_COMBOBOX, fz.PDF_WIDGET_TYPE_LISTBOX):
            items = [c if isinstance(c, str) else c[0] for c in (w.choice_values or [])]
            if not items:
                return
            cur = items.index(w.field_value) if w.field_value in items else 0
            val, ok = QInputDialog.getItem(self, "Formular", name, items, cur, False)
            if not ok:
                return
        elif t == fz.PDF_WIDGET_TYPE_TEXT:
            if w.field_flags & fz.PDF_TX_FIELD_IS_MULTILINE:
                val, ok = QInputDialog.getMultiLineText(self, "Formular", name, w.field_value or "")
            else:
                val, ok = QInputDialog.getText(self, "Formular", name, text=w.field_value or "")
            if not ok:
                return
        else:
            self.statusBar().showMessage("Dieser Feldtyp kann hier nicht ausgefüllt werden.", 3000)
            return

        def apply(page):
            for x in page.widgets():
                if x.xref == xref:
                    x.field_value = val
                    x.update()
                    break
        self._modify(pno, apply)

    def edit_note(self, pno, xref):
        page = self.doc[pno]
        a = next((x for x in page.annots() if x.xref == xref), None)
        if a is None:
            return
        if a.type[0] not in (fz.PDF_ANNOT_TEXT, fz.PDF_ANNOT_FREE_TEXT, fz.PDF_ANNOT_SQUARE,
                             fz.PDF_ANNOT_CIRCLE, fz.PDF_ANNOT_HIGHLIGHT, fz.PDF_ANNOT_UNDERLINE,
                             fz.PDF_ANNOT_STRIKE_OUT, fz.PDF_ANNOT_INK, fz.PDF_ANNOT_LINE):
            return
        dlg = NoteDialog(self, a.info.get("content") or "", allow_delete=True,
                         title="%s – Kommentar" % ANNOT_NAMES.get(a.type[0], "Anmerkung"))
        if dlg.exec() != NoteDialog.Accepted:
            return
        text, deleted = dlg.text(), dlg.deleted

        def apply(page):
            for x in page.annots():
                if x.xref == xref:
                    if deleted:
                        page.delete_annot(x)
                    else:
                        x.set_info(content=text)
                        x.update()
                    break
        self._modify(pno, apply)

    # ======================================================================
    # Bearbeitungen
    # ======================================================================
    def _style_annot(self, a, stroke=None, width=None, fill=None, content=None):
        if stroke is not None or fill is not None:
            a.set_colors(stroke=stroke, fill=fill)
        if width is not None:
            a.set_border(width=width)
        # Datenschutz: kein Windows-Benutzername in Anmerkungen
        if content is not None:
            a.set_info(content=content)
        a.set_flags(fz.PDF_ANNOT_IS_PRINT)
        a.update()

    def _text_dialog(self, title, mode, **kw):
        kw.setdefault("font_spec", self.last_font)
        dlg = TextDialog(self, title, mode=mode, **kw)
        if dlg.exec() != TextDialog.Accepted:
            return None
        v = dlg.values()
        if not dlg.deleted:
            self.last_font = v["font"]
        v["deleted"] = dlg.deleted
        return v

    def _box_data(self, v, wrap=False, w=0, h=0):
        return {"v": 1, "kind": "text", "segs": v["segs"], "font": v["font"], "size": v["size"],
                "color": list(v["color"]), "align": v["align"], "wrap": wrap,
                "autofit": bool(v.get("autofit")) if wrap else False,
                "border": list(v["border"]) if v.get("border") else None,
                "border_width": v.get("border_width", 1), "fill": list(v["fill"]) if v.get("fill") else None,
                "w": w or 100, "h": h or 1}

    def _create_box(self, pno, top_left_view, data):
        name = bx.create(self.doc, pno, top_left_view, data)
        self.needs_subset = True
        return name

    def edit_text_at(self, pno, pt):
        blk = self.block_at(pno, pt)
        if not blk:
            self.statusBar().showMessage("An dieser Stelle wurde kein bearbeitbarer Text gefunden. "
                                         "(Gescannte PDFs enthalten Bilder statt Text.)", 5000)
            return
        info = extract_block(blk)
        v = self._text_dialog("Textblock bearbeiten", "edit", segs=info["segs"], size=info["size"],
                              font_spec={"family": guess_family(info["font"])},
                              color=pdf_to_hex(fz.sRGB_to_pdf(info["color"])), allow_delete=True)
        if v is None:
            return
        rect = fz.Rect(blk["rect"])
        span_rects = [fz.Rect(s["bbox"]) for s in blk["spans"]]

        def apply(page):
            vrect = te.page_rect_to_view(page, rect)
            marks = sec.suspend_marks(page)          # Schwärzungs-Markierungen hier NICHT anwenden
            for r in span_rects:
                h = r.height
                page.add_redact_annot(fz.Rect(r.x0 + 0.2, r.y0 + h * 0.2, r.x1 - 0.2, r.y1 - h * 0.2), fill=False)
            page.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE, graphics=fz.PDF_REDACT_LINE_ART_NONE)
            # Bruchstriche / Wurzelstriche des Blocks entfernen (nur Linien, die ganz im Block liegen)
            page.add_redact_annot(rect + (-0.5, -0.5, 0.5, 0.5), fill=False)
            page.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE,
                                  graphics=fz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                                  text=fz.PDF_REDACT_TEXT_NONE)
            sec.restore_marks(self.doc[pno], marks)
            self.redacted = True
            if v["text"].strip():
                data = self._box_data(v, wrap=True, w=vrect.width * 1.05 + 2 * bx.PAD + 2)
                data["line_gap"] = info["line_gap"]
                self._create_box(pno, vrect.tl - (bx.PAD, bx.PAD), data)

        if self._modify(pno, apply):
            self.statusBar().showMessage(
                "Textblock gelöscht." if not v["text"].strip() else
                "Textblock geändert – er ist jetzt ein Textfeld und lässt sich verschieben.", 5000)

    def add_text_at(self, pno, pt):
        v = self._text_dialog("Text hinzufügen", "add")
        if v is None or not v["text"].strip():
            return

        def apply(page):
            self._create_box(pno, fz.Point(pt) * page.rotation_matrix, self._box_data(v))
        if self._modify(pno, apply):
            self.statusBar().showMessage("Text hinzugefügt – zum Verschieben einfach ziehen.", 4000)

    def add_textbox(self, pno, rect, click_pt):
        page = self.doc[pno]
        if rect is None or rect.width < 10 or rect.height < 8:
            vp = fz.Point(click_pt) * page.rotation_matrix
            vrect = fz.Rect(vp.x, vp.y, vp.x + 220, vp.y + 80) & page.rect
        else:
            vrect = te.page_rect_to_view(page, rect)
        v = self._text_dialog("Textfeld", "box", box=self.last_box)
        if v is None or not v["text"].strip():
            return
        self.last_box = dict(align=v["align"], border=v["border_hex"], border_width=v["border_width"],
                             fill=v["fill_hex"], autofit=v["autofit"])
        data = self._box_data(v, wrap=True, w=vrect.width, h=vrect.height)
        _, h, size, _ = bx.box_size(bx.clean_data(dict(data, prect=[0, 0, 0, 0])))

        def apply(page):
            self._create_box(pno, vrect.tl, data)
        if self._modify(pno, apply):
            msg = "Textfeld eingefügt (Schriftgrösse %.1f pt)." % size
            if h > vrect.height + 0.5:
                msg = "Hinweis: Der Text ist länger als das Feld – das Feld wurde nach unten vergrössert."
            self.statusBar().showMessage(msg, 6000)

    def add_formula_at(self, pno, pt):
        if not self.doc:
            return
        dlg = FormulaDialog(self, tex=self.last_formula, size=self.last_formula_size, font_spec=self.last_font)
        if dlg.exec() != FormulaDialog.Accepted:
            return
        v = dlg.values()
        if not v["tex"].strip():
            return
        self.last_formula, self.last_formula_size = v["tex"], v["size"]
        data = {"v": 1, "kind": "formula", "tex": v["tex"], "font": v["font"], "size": v["size"],
                "color": list(v["color"]), "w": 100, "h": 1}

        def apply(page):
            self._create_box(pno, fz.Point(pt) * page.rotation_matrix, data)
        if self._modify(pno, apply):
            self.statusBar().showMessage("Formel eingefügt – ziehen = verschieben, Doppelklick = bearbeiten.", 5000)

    def edit_box(self, pno, box):
        """Vorhandenes Textfeld / Formel bearbeiten (Inhalt, Schrift, Farbe …)."""
        d = box.data
        if d["kind"] == "formula":
            dlg = FormulaDialog(self, tex=d["tex"], size=d["size"], font_spec=d["font"],
                                color=pdf_to_hex(d["color"]))
            if dlg.exec() != FormulaDialog.Accepted:
                return
            v = dlg.values()
            new = None
            if v["tex"].strip():
                new = dict(d, tex=v["tex"], font=v["font"], size=v["size"], color=list(v["color"]))
        else:
            framed = bool(d["border"] or d["fill"])
            mode = "box" if framed else ("edit" if d["wrap"] else "add")
            boxcfg = dict(align=d["align"], border=pdf_to_hex(d["border"]) if d["border"] else None,
                          border_width=d["border_width"], fill=pdf_to_hex(d["fill"]) if d["fill"] else None,
                          autofit=d["autofit"])
            v = self._text_dialog("Textfeld bearbeiten", mode, segs=d["segs"], size=d["size"],
                                  font_spec=d["font"], color=pdf_to_hex(d["color"]), allow_delete=True,
                                  box=boxcfg)
            if v is None:
                return
            new = None
            if v["text"].strip():
                v.setdefault("border", d["border"] if mode != "box" else None)
                v.setdefault("fill", d["fill"] if mode != "box" else None)
                v.setdefault("border_width", d["border_width"])
                v.setdefault("autofit", d["autofit"])
                # Schrift grösser/kleiner -> Feld wächst/schrumpft im gleichen Verhältnis
                base = scaled_box_data(d, v["size"]) if abs(v["size"] - d["size"]) > 0.01 else d
                new = self._box_data(v, wrap=d["wrap"], w=base["w"], h=base["h"] if d["wrap"] else 1)
                new["line_gap"] = d["line_gap"]
        name = box.name
        out = []

        def apply(page):
            tl = te.page_rect_to_view(page, box.rect).tl
            bx.remove(self.doc, pno, name)
            if new is not None:
                out.append(self._create_box(pno, tl, new))
        if self._modify(pno, apply):
            if out:
                self._select_after(pno, "box", out[0])
            self.statusBar().showMessage("Textfeld gelöscht." if new is None else "Textfeld geändert.", 4000)

    def resize_box(self, pno, box, vrect, handle):
        """
        Grösse eines Textfelds ändern (vrect in Ansichtskoordinaten).
        Text: Breite = Umbruchbreite, Höhe = Feldhöhe (mit «automatisch verkleinern» passt sich die Schrift
        an). Formel: wird proportional vergrössert/verkleinert.
        """
        d = dict(box.data)
        page = self.doc[pno]
        old = te.page_rect_to_view(page, box.rect)
        if d["kind"] == "formula":
            ratios = []
            if any(c in handle for c in "lr"):
                ratios.append(vrect.width / max(old.width, 1))
            if any(c in handle for c in "tb"):
                ratios.append(vrect.height / max(old.height, 1))
            d["size"] = round(min(max(d["size"] * min(ratios), 2), 400), 1)
        else:
            d["wrap"] = True
            d["w"] = vrect.width
            d["h"] = vrect.height
        clean = bx.clean_data(d)
        if clean is None:
            return
        w, h, size, _ = bx.box_size(clean)
        # gegenüberliegende Kante bleibt stehen
        x = vrect.x1 - w if "l" in handle else vrect.x0
        y = vrect.y1 - h if "t" in handle else vrect.y0
        name = box.name
        out = []

        def apply(page):
            bx.remove(self.doc, pno, name)
            out.append(self._create_box(pno, fz.Point(x, y), d))
        if self._modify(pno, apply):
            self._select_after(pno, "box", out[0])
            if d["kind"] == "formula":
                msg = "Formel skaliert (Schriftgrösse %.1f pt)." % size
            elif h > vrect.height + 0.5:
                msg = "Feld angepasst – der Text braucht %.0f pt Höhe, das Feld wurde entsprechend verlängert." % h
            else:
                msg = "Feldgrösse geändert (%.0f × %.0f pt%s)." % (w, h, ", Schrift %.1f pt" % size
                                                                    if size != d["size"] else "")
            self.statusBar().showMessage(msg, 5000)

    def move_box(self, pno, box, dx, dy):
        out = []

        def apply(page):
            new = bx.move(self.doc, pno, box.name, dx, dy)
            if not new:
                raise RuntimeError("Das Textfeld wurde nicht gefunden.")
            out.append(new)
        if self._modify(pno, apply):
            self._select_after(pno, "box", out[0])
            self.statusBar().showMessage("Textfeld verschoben.", 2500)

    def add_mark(self, pno, start, end, tool):
        rects = self.select_lines(pno, start, end)
        if not rects:
            return
        color = qcolor_to_pdf(self.mark_color)

        def apply(page):
            if tool == T_HIGHLIGHT:
                a = page.add_highlight_annot(quads=rects)
            elif tool == T_UNDERLINE:
                a = page.add_underline_annot(quads=rects)
            else:
                a = page.add_strikeout_annot(quads=rects)
            self._style_annot(a, stroke=color)
        self._modify(pno, apply)

    def add_note_at(self, pno, pt):
        dlg = NoteDialog(self)
        if dlg.exec() != NoteDialog.Accepted or not dlg.text().strip():
            return
        text = dlg.text()

        def apply(page):
            a = page.add_text_annot(pt, text, icon="Comment")
            self._style_annot(a, stroke=(1.0, 0.8, 0.1), content=text)
        if self._modify(pno, apply):
            self.statusBar().showMessage("Notiz hinzugefügt – im Lesemodus anklicken zum Öffnen.", 4000)

    def add_ink(self, pno, pts, highlighter=False):
        simp = [pts[0]]
        for p in pts[1:]:
            if abs(p.x - simp[-1].x) + abs(p.y - simp[-1].y) >= 0.8:
                simp.append(p)
        if len(simp) < 2:
            return
        color = qcolor_to_pdf(self.mark_color if highlighter else self.pen_color)

        def apply(page):
            a = page.add_ink_annot([[(p.x, p.y) for p in simp]])
            if highlighter:      # Leuchtstift: breit, durchscheinend, Text bleibt darunter lesbar
                a.set_opacity(0.4)
                try:
                    a.set_blendmode(fz.PDF_BM_Multiply)
                except Exception:
                    pass
                a.set_info(subject="Leuchtstift")
            self._style_annot(a, stroke=color, width=self.hl_width if highlighter else self.pen_width)
        self._modify(pno, apply)

    def add_line(self, pno, a_pt, b_pt, arrow=False):
        color = qcolor_to_pdf(self.pen_color)

        def apply(page):
            a = page.add_line_annot(a_pt, b_pt)
            if arrow:
                a.set_line_ends(fz.PDF_ANNOT_LE_NONE, fz.PDF_ANNOT_LE_CLOSED_ARROW)
            self._style_annot(a, stroke=color, width=self.pen_width, fill=color if arrow else None)
        self._modify(pno, apply)

    def finish_rect(self, tool, pno, rect, click_pt):
        page = self.doc[pno]
        if tool == T_TEXTBOX:
            return self.add_textbox(pno, rect, click_pt)
        if tool in (T_RECT, T_ELLIPSE):
            if rect is None or rect.is_empty:
                return
            color = qcolor_to_pdf(self.pen_color)

            def apply(page):
                a = page.add_rect_annot(rect) if tool == T_RECT else page.add_circle_annot(rect)
                self._style_annot(a, stroke=color, width=self.pen_width)
            return self._modify(pno, apply)
        if tool == T_REDACT:
            return self.mark_redaction(pno, rect)
        if tool == T_FORM:
            return self.add_form_field(pno, rect, click_pt)
        if tool in (T_IMAGE, T_SIGN, T_STAMP):
            data = {T_IMAGE: self.pending_image, T_SIGN: self.pending_signature, T_STAMP: self.pending_stamp}[tool]
            if not data:
                return
            png, aspect = data
            if rect is None or rect.width < 8 or rect.height < 8:
                vp = fz.Point(click_pt) * page.rotation_matrix
                w = {T_IMAGE: 200, T_SIGN: 170, T_STAMP: 150}[tool]
                h = w / aspect
                vr = fz.Rect(vp.x, vp.y, vp.x + w, vp.y + h)
                if tool == T_SIGN:     # Unterschrift: Klickpunkt = Mitte links
                    vr = vr - (0, h / 2, 0, h / 2)
                rect = te.view_rect_to_page(page, vr) & unrotated_rect(page)
            self.place_image(pno, rect, png, tool)

    def place_image(self, pno, rect, png, tool):
        """Bild/Unterschrift: als Objekt im Seiteninhalt (vor/hinter Text anordenbar). Stempel: als Anmerkung."""
        out = []

        def apply(page):
            if tool in (T_IMAGE, T_SIGN):
                vrect = te.page_rect_to_view(page, rect)
                out.append(bx.create_image(self.doc, pno, vrect, png=png,
                                           label="Unterschrift" if tool == T_SIGN else "Bild"))
                return
            data = png
            if page.rotation:
                img = QImage.fromData(png)
                data = png_bytes(img.transformed(QTransform().rotate(-page.rotation)))
            a = page.add_stamp_annot(rect, stamp=data)
            self._style_annot(a, content="Stempel")
        if self._modify(pno, apply):
            if tool in (T_IMAGE, T_SIGN):
                self.set_tool(T_VIEW)
                self._select_after(pno, "box", out[0])
            self.statusBar().showMessage({T_IMAGE: "Bild eingefügt – ziehen = verschieben, Ecke = Grösse, "
                                                   "Entf = löschen.",
                                          T_SIGN: "Unterschrift eingefügt – ziehen = verschieben, Ecke = Grösse.",
                                          T_STAMP: "Stempel gesetzt – weiter klicken für mehr."}[tool], 6000)

    def paste_clipboard(self):
        """Strg+V: Bild aus der Zwischenablage (Screenshot, kopiertes Bild oder kopierte Bilddatei) einfügen."""
        if not self.doc:
            return
        md = QGuiApplication.clipboard().mimeData()
        img = None
        try:
            if md is not None and md.hasImage():
                img = QImage(md.imageData())
            elif md is not None and md.hasUrls():
                for u in md.urls():
                    f = u.toLocalFile()
                    if f.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff")):
                        img = sec.read_image_file(f)
                        break
        except sec.SecurityError as ex:
            QMessageBox.warning(self, APP_NAME, str(ex))
            return
        if img is None or img.isNull():
            self.statusBar().showMessage("Die Zwischenablage enthält kein Bild.", 4000)
            return
        if img.width() * img.height() > sec.MAX_IMAGE_PIXELS:
            QMessageBox.warning(self, APP_NAME, "Das Bild in der Zwischenablage ist zu gross "
                                                "(%d × %d Pixel)." % (img.width(), img.height()))
            return
        png = png_bytes(img)
        if len(png) > sec.MAX_IMAGE_BYTES:
            QMessageBox.warning(self, APP_NAME, "Das Bild in der Zwischenablage ist zu gross.")
            return
        pno = self.view.current_page()
        page = self.doc[pno]
        pr = page.rect
        # sichtbare Mitte der Seite (Ansichtskoordinaten)
        vis = self.view.mapToScene(self.view.viewport().rect()).boundingRect() & self.view.rects[pno]
        o, z = self.view.rects[pno], self.view.zoom
        if vis.isEmpty():
            c = fz.Point(pr.width / 2, pr.height / 2)
        else:
            c = fz.Point((vis.center().x() - o.x()) / z, (vis.center().y() - o.y()) / z)
        w, h = img.width() * 0.75, img.height() * 0.75          # 96 dpi -> pt
        f = min(1.0, pr.width * 0.6 / max(w, 1), pr.height * 0.6 / max(h, 1))
        w, h = max(w * f, 8), max(h * f, 8)
        vr = fz.Rect(c.x - w / 2, c.y - h / 2, c.x + w / 2, c.y + h / 2)
        vr = vr + (max(0, -vr.x0), max(0, -vr.y0), max(0, -vr.x0), max(0, -vr.y0))
        rect = te.view_rect_to_page(page, vr) & unrotated_rect(page)
        self.place_image(pno, rect, png, T_IMAGE)

    def prepare_image(self):
        if not self.doc:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Bild einfügen", "",
                                              "Bilder (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
        if not path:
            self.set_tool(self.view.tool)
            return
        try:
            img = sec.read_image_file(path)
        except sec.SecurityError as ex:
            QMessageBox.warning(self, APP_NAME, str(ex))
            self.set_tool(self.view.tool)
            return
        if img.isNull():
            QMessageBox.warning(self, APP_NAME, "Das Bild konnte nicht gelesen werden.")
            return
        with open(path, "rb") as f:
            data = f.read()
        if not path.lower().endswith((".png", ".jpg", ".jpeg")):
            data = png_bytes(img)
        self.pending_image = (data, img.width() / max(1, img.height()))
        self.set_tool(T_IMAGE)

    def prepare_signature(self):
        if not self.doc:
            return
        dlg = SignatureDialog(self)
        if dlg.exec() != SignatureDialog.Accepted or not dlg.result_png:
            self.set_tool(self.view.tool)
            return
        img = QImage.fromData(dlg.result_png)
        self.pending_signature = (dlg.result_png, img.width() / max(1, img.height()))
        self.set_tool(T_SIGN)

    def prepare_stamp(self, text, color):
        if not self.doc:
            return
        png, aspect = make_stamp_png(text, color, self.stamp_with_date,
                                     author_name() if self.stamp_with_name else "")
        self.pending_stamp = (png, aspect)
        self.set_tool(T_STAMP)
        self.statusBar().showMessage("Stempel «%s»: An die gewünschte Stelle klicken." % text)

    def prepare_custom_stamp(self):
        text, ok = QInputDialog.getText(self, "Eigener Stempel", "Stempeltext:")
        if ok and text.strip():
            self.prepare_stamp(text.strip().upper(), "#1a4fd6")

    # ---------- Schwärzen: markieren (Vorschau) -> ausdrücklich anwenden ----------
    def _scan_marks(self, pno):
        """Anzahl Schwärzungs-Markierungen einer Seite – schnell über die Objektliste (ohne Seite zu laden)."""
        doc = self.doc
        try:
            pxref = doc.page_xref(pno)
            t, v = doc.xref_get_key(pxref, "Annots")
            if t == "xref":
                v = doc.xref_object(int(v.split()[0]))
            elif t != "array":
                return 0
            return sum(1 for m in re.finditer(r"(\d+) 0 R", v or "")
                       if doc.xref_get_key(int(m.group(1)), "Subtype")[1] == "/Redact")
        except Exception:
            return 0

    def mark_count(self, pno=None):
        if not self.doc:
            return 0
        pages = range(self.doc.page_count) if pno is None else [pno]
        n = 0
        for i in pages:
            if i not in self.marks_cache:
                self.marks_cache[i] = None if self._scan_marks(i) else []
            if self.marks_cache[i] is None:
                self.marks_cache[i] = sec.redaction_marks(self.doc[i])
            n += len(self.marks_cache[i])
        return n

    def marks(self, pno):
        self.mark_count(pno)
        return list(self.marks_cache.get(pno) or [])

    def all_marks(self):
        self.mark_count()
        return {p: list(r) for p, r in self.marks_cache.items() if r}

    def _redaction_hint(self):
        if not self.redact_hint_shown:
            self.redact_hint_shown = True
            QMessageBox.information(
                self, "Schwärzen",
                "Schwärzen geht in zwei Schritten:\n\n"
                "1. MARKIEREN – entweder «Text schwärzen» (über den Text ziehen wie beim Markieren) oder "
                "«Bereich schwärzen» (Rechteck aufziehen). Markiertes erscheint dunkel schraffiert mit rotem "
                "Rahmen – das ist nur eine Vorschau, der Inhalt ist noch vollständig vorhanden.\n\n"
                "2. «⬛ Anwenden» (Strg+Shift+Q) = endgültig schwärzen. Erst nach deiner Bestätigung wird der "
                "Inhalt tatsächlich entfernt – nicht nur überdeckt: Text (auch unsichtbarer), Bildpixel, "
                "Grafiken, Anmerkungen, Formularfelder und Links im Bereich.\n\n"
                "Markierungen entfernen: Radierer oder Rechtsklick.")

    def _marked_status(self):
        n = self.mark_count()
        self._update_enabled()
        self.statusBar().showMessage("Zur Schwärzung markiert – noch NICHT geschwärzt (%d Markierung(en)). "
                                     "Endgültig: «⬛ Anwenden» / Strg+Shift+Q." % n, 8000)

    def mark_redaction(self, pno, rect):
        """Bereich zur Schwärzung markieren (Vorschau). Der Inhalt bleibt, bis ausdrücklich angewendet wird."""
        if rect is None or rect.width < 2 or rect.height < 2:
            return
        self._redaction_hint()
        if self._modify(pno, lambda page: sec.add_mark(page, rect)):
            self._marked_status()

    def text_redaction_rects(self, pno, start, end):
        """Flächen für «Text schwärzen»: je ausgewählter Textzeile ein Rechteck um genau die ausgewählten
        ZEICHEN – auch Teile eines Wortes (vorher an einer Kopie der Seite geprüft, siehe
        security.text_redaction_rects)."""
        sel = self.select_chars(pno, start, end)
        keys = {c[0] for c in sel if c[1].strip()}
        if not keys:
            return []
        return sec.text_redaction_rects(self.doc[pno], keys)

    def mark_text_redaction(self, pno, start, end):
        """Ausgewählten Text (wie beim Markieren) zur Schwärzung markieren – nur Vorschau."""
        try:
            rects = self.text_redaction_rects(pno, start, end)
        except sec.SecurityError as ex:
            QMessageBox.warning(self, "Text schwärzen", "Nicht markiert.\n\n%s" % ex)
            return
        if not rects:
            self.statusBar().showMessage("Kein Text ausgewählt – über den Text ziehen. Für Bilder, Grafiken oder "
                                         "Scans «Bereich schwärzen» (Q) verwenden.", 6000)
            return
        self._redaction_hint()

        def apply(page):
            for r in rects:
                sec.add_mark(page, r)
        if self._modify(pno, apply):
            self._marked_status()

    def remove_mark_at(self, pno, pt):
        def apply(page):
            for a in page.annots(types=[fz.PDF_ANNOT_REDACT]):
                if a.rect.contains(pt):
                    page.delete_annot(a)
                    break
        if self._modify(pno, apply):
            if not self.mark_count():
                self.pending_terms = set()
            self._update_enabled()
            self.statusBar().showMessage("Schwärzungs-Markierung entfernt.", 3000)

    def clear_redaction_marks(self):
        marks = self.all_marks()
        if not marks:
            return
        if QMessageBox.question(self, "Schwärzen", "Alle %d Schwärzungs-Markierungen entfernen? "
                                "(Es wurde noch nichts geschwärzt.)" % sum(map(len, marks.values()))) \
                != QMessageBox.Yes:
            return

        def apply(page, pno):
            sec.suspend_marks(page)
        if self._modify_pages(sorted(marks), apply, "Schwärzungs-Markierungen entfernt."):
            self.pending_terms = set()
            self._update_enabled()

    def apply_redaction_marks(self, confirm=True):
        """
        Alle markierten Bereiche endgültig schwärzen (nach ausdrücklicher Bestätigung). Pro Seite wird
        geschwärzt und geprüft; schlägt eine Seite fehl, wird ALLES zurückgenommen. Rückgabe True = erfolgreich.
        """
        marks = self.all_marks()
        if not marks:
            self.statusBar().showMessage("Keine Schwärzungs-Markierungen vorhanden. Zuerst mit dem Werkzeug "
                                         "«Text schwärzen» oder «Bereich schwärzen» markieren.", 5000)
            return False
        n = sum(map(len, marks.values()))
        if confirm and QMessageBox.question(
                self, "Endgültig schwärzen",
                "%d markierte(n) Bereich(e) auf %d Seite(n) endgültig schwärzen?\n\n"
                "Der Inhalt wird aus dem Dokument ENTFERNT – nicht nur überdeckt:\n"
                "• Text, auch unsichtbarer Text und Texterkennungs-Schichten\n"
                "• Bildpixel im Bereich\n"
                "• Vektorgrafiken im Bereich (ragen sie hinaus: ganz)\n"
                "• Kommentare, Anmerkungen, Formularfelder und Links, die den Bereich berühren\n"
                "• Alternativtexte, Vorschaubild und private Daten der betroffenen Seiten%s\n\n"
                "Danach wird jede Seite geprüft. In der Datei wird es beim Speichern endgültig (die Datei wird "
                "vollständig neu geschrieben und nochmals geprüft); bis dahin ist Strg+Z möglich."
                % (n, len(marks), "\n• Begriff(e) %s auch in Metadaten, Lesezeichen, Kommentaren, Feldern, "
                   "Links und Anhängen" % ", ".join("«%s»" % t for t in sorted(self.pending_terms)[:5])
                   if self.pending_terms else ""),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            self.statusBar().showMessage("Nicht geschwärzt – die Markierungen bleiben bestehen.", 5000)
            return False
        words, digests, results, stats = set(), set(), [], {}
        terms = sorted(self.pending_terms)
        last = max(marks)

        def apply(page, pno):
            rects = marks[pno]
            for r in rects:
                words.update(sec.words_in_rect(page, r))
            digests.update(sec._image_digests(page, rects))
            results.append(sec.redact_rects(self.doc[pno], rects))   # prüft selbst; Fehler -> alles zurück
            if pno == last:
                for t in terms:                 # Suchbegriffe auch ausserhalb des Seiteninhalts entfernen
                    for k, v in sec.purge_term(self.doc, t).items():
                        stats[k] = stats.get(k, 0) + v
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok = self._modify_pages(sorted(marks), apply)
        finally:
            QApplication.restoreOverrideCursor()
        if not ok:
            self._update_enabled()
            return False
        self.redacted = True
        self.redacted_terms |= words
        self.redacted_full_terms |= set(terms)
        self.pending_terms = set()
        self.redacted_image_digests |= digests
        for pno, rects in marks.items():
            for r in rects:
                self.redaction_regions.append((self.doc[pno].xref, fz.Rect(r)))
        if stats or terms:
            self._structure_changed()
        self._update_enabled()
        rest = sum(len(p.search_for(t)) for t in terms for p in self.doc)
        lines = ["✓ %d Bereich(e) auf %d Seite(n) geschwärzt – Inhalt entfernt, nicht nur überdeckt" % (n, len(marks)),
                 "✓ Geprüft: kein Text (auch kein unsichtbarer), keine Originalbildpixel, keine Grafiken, "
                 "Anmerkungen, Felder oder Links mehr in den Flächen"]
        extra = sum(int(x) for x in results)
        if extra:
            lines.append("✓ %d Anmerkung(en)/Formularfeld(er)/Link(s) entfernt" % extra)
        n_img = sum(x.images for x in results)
        if n_img:
            lines.append("✓ %d Bild(er): Pixel im Bereich entfernt" % n_img)
        n_cx = sum(x.complex_removed for x in results)
        if n_cx:
            lines.append("✓ %d Vektorgrafik(en) ragten über die Fläche hinaus und wurden ganz entfernt" % n_cx)
        n_alt = sum(x.alternatives for x in results)
        if n_alt:
            lines.append("✓ %d Alternativtext(e)/versteckte Daten der Seiten entfernt" % n_alt)
        if stats:
            lines.append("✓ Ausserhalb des Seiteninhalts entfernt: %s"
                         % ", ".join("%d in %s" % (v, k) for k, v in stats.items()))
        if rest:
            lines.append("⚠ %d Fundstelle(n) der Suchbegriffe sind noch im Seitentext – bitte prüfen!" % rest)
        lines.append("")
        lines.append("Wichtig: Endgültig in der Datei wird die Schwärzung beim Speichern. Dabei wird die Datei "
                     "vollständig neu geschrieben (ohne frühere Fassungen) und nochmals geprüft. "
                     "Empfohlen: als neue Datei speichern – das Original bleibt unverändert.")
        QMessageBox.information(self, "Schwärzung angewendet", "\n".join(lines))
        self.statusBar().showMessage("%d Bereich(e) geschwärzt und geprüft – noch nicht gespeichert." % n, 8000)
        return True

    def _resolve_pending_marks(self):
        """Vor dem Speichern: offene (nicht angewendete) Markierungen klären. Rückgabe False = abbrechen."""
        n = self.mark_count()
        if not n:
            return True
        r = QMessageBox.question(
            self, "Nicht angewendete Schwärzungen",
            "Es gibt %d markierte, noch NICHT angewendete Schwärzung(en).\n"
            "Der markierte Inhalt ist noch vollständig im Dokument!\n\n"
            "Ja = jetzt endgültig schwärzen und dann speichern\n"
            "Nein = speichern, die Markierungen bleiben nur Markierungen (Inhalt lesbar)\n"
            "Abbrechen = nicht speichern" % n,
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Cancel)
        if r == QMessageBox.Yes:
            return self.apply_redaction_marks(confirm=False)
        return r == QMessageBox.No

    def redact_rect(self, pno, rect):
        """Einen Bereich sofort schwärzen (intern/Tests; die Oberfläche markiert zuerst, siehe mark_redaction)."""
        if rect is None or rect.width < 2 or rect.height < 2:
            return
        removed, words, digests = [], set(), set()

        def apply(page):
            words.update(sec.words_in_rect(page, rect))
            digests.update(sec._image_digests(page, [rect]))
            removed.append(sec.redact_rects(page, [rect]))      # prüft selbst; Fehler -> nichts geändert
        if self._modify(pno, apply):
            self.redacted = True
            self.redacted_terms |= words
            self.redacted_image_digests |= digests
            self.redaction_regions.append((self.doc[pno].xref, fz.Rect(rect)))
            extra = " (inkl. %d Anmerkung(en)/Feld(er))" % removed[0] if removed and removed[0] else ""
            self.statusBar().showMessage("Bereich geschwärzt und geprüft%s." % extra, 5000)

    def redact_all_hits(self):
        """Alle Suchtreffer zur Schwärzung markieren (Vorschau) und danach ausdrücklich bestätigen lassen."""
        if not self.search_hits:
            self.run_search()
        if not self.search_hits:
            self.statusBar().showMessage("Keine Suchtreffer zum Schwärzen.", 3000)
            return
        term = self.search_edit.text().strip()
        by_page = {}
        for pno, r in self.search_hits:
            by_page.setdefault(pno, []).append(fz.Rect(r))
        n = len(self.search_hits)

        def mark(page, pno):
            for r in by_page[pno]:
                sec.add_mark(page, r)
        if not self._modify_pages(sorted(by_page), mark):
            return
        if term:
            self.pending_terms.add(term)
        self.search_hits, self.search_idx = [], -1
        self.redraw_search_hits()
        self._update_enabled()
        total = self.mark_count()
        if QMessageBox.question(
                self, "Schwärzen", "%d Treffer für «%s» sind jetzt zur Schwärzung markiert (Vorschau, dunkel "
                "schraffiert).\n\nJetzt alle %d markierten Bereiche endgültig schwärzen? Der Inhalt wird "
                "entfernt – auch aus Metadaten, Lesezeichen, Kommentaren, Formularfeldern, Links und Anhängen."
                "\n\nNein = Markierungen zuerst prüfen (später: «⬛ Anwenden»)." % (n, term, total),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.apply_redaction_marks(confirm=False)
        else:
            self.statusBar().showMessage("%d Treffer markiert – noch NICHT geschwärzt. Endgültig: «⬛ Anwenden» "
                                         "/ Strg+Shift+Q." % n, 8000)

    def _unique_field_name(self, base):
        names = set()
        for page in self.doc:
            for w in page.widgets():
                names.add(w.field_name)
        if base not in names:
            return base
        i = 2
        while "%s_%d" % (base, i) in names:
            i += 1
        return "%s_%d" % (base, i)

    def add_form_field(self, pno, rect, click_pt):
        page = self.doc[pno]
        if rect is None or rect.width < 6 or rect.height < 6:
            vp = fz.Point(click_pt) * page.rotation_matrix
            rect = te.view_rect_to_page(page, fz.Rect(vp.x, vp.y, vp.x + 180, vp.y + 22))
        dlg = FormFieldDialog(self, self._unique_field_name("Feld"))
        if dlg.exec() != FormFieldDialog.Accepted:
            return
        v = dlg.values()
        name = self._unique_field_name(v["name"])

        def apply(page):
            w = fz.Widget()
            w.rect = rect
            w.field_name = name
            w.border_color = (0.25, 0.4, 0.75)
            w.border_width = 1
            w.fill_color = (0.94, 0.96, 1.0)
            w.text_font = "Helv"
            w.text_fontsize = v["size"]
            if v["kind"] in (0, 1):
                w.field_type = fz.PDF_WIDGET_TYPE_TEXT
                w.field_value = v["value"]
                if v["kind"] == 1:
                    w.field_flags |= fz.PDF_TX_FIELD_IS_MULTILINE
            elif v["kind"] == 2:
                w.field_type = fz.PDF_WIDGET_TYPE_CHECKBOX
                w.field_value = False
            else:
                w.field_type = fz.PDF_WIDGET_TYPE_COMBOBOX
                w.choice_values = v["choices"] or ["Option 1", "Option 2"]
                w.field_value = v["value"] if v["value"] in w.choice_values else w.choice_values[0]
            page.add_widget(w)
        if self._modify(pno, apply):
            self.statusBar().showMessage("Formularfeld «%s» erstellt – im Lesemodus anklicken zum Ausfüllen." % name, 5000)

    def erase_at(self, pno, pt):
        hit = self.erasable_at(pno, pt)
        if hit is None:
            self.statusBar().showMessage("Hier gibt es nichts zu entfernen.", 3000)
            return
        kind, _, xref = hit

        def apply(page):
            if kind == "box":
                bx.remove(self.doc, pno, xref)
            elif kind == "annot":
                for an in page.annots():
                    if an.xref == xref:
                        page.delete_annot(an)
                        break
            else:
                for w in page.widgets():
                    if w.xref == xref:
                        page.delete_widget(w)
                        break
        if self._modify(pno, apply):
            self.statusBar().showMessage("Entfernt.", 3000)

    def clear_page_marks(self):
        if not self.doc:
            return
        pno = self.view.current_page()
        kinds = (fz.PDF_ANNOT_HIGHLIGHT, fz.PDF_ANNOT_UNDERLINE, fz.PDF_ANNOT_STRIKE_OUT, fz.PDF_ANNOT_SQUIGGLY)
        page = self.doc[pno]
        if not any(a.type[0] in kinds for a in page.annots()):
            self.statusBar().showMessage("Seite %d hat keine Markierungen." % (pno + 1), 3000)
            return

        def apply(page):
            for a in [a for a in page.annots() if a.type[0] in kinds]:
                page.delete_annot(a)
        self._modify(pno, apply)

    # ---------- Wasserzeichen / Seitenzahlen ----------
    def add_watermark(self):
        if not self.doc:
            return
        dlg = WatermarkDialog(self)
        if dlg.exec() != WatermarkDialog.Accepted:
            return
        v = dlg.values()
        if not v["text"].strip():
            return
        pages = list(range(self.doc.page_count)) if v["all_pages"] else self.selected_pages()
        fs = te.FontSet.from_spec(v["font"])

        def apply(page, pno):
            r = page.rect
            c = fz.Point(r.width / 2, r.height / 2)
            lines = v["text"].split("\n")
            w, h = te.block_size(lines, fs, v["size"])
            te.write_block(page, c - (w / 2, h / 2), lines, fs, v["size"], v["color"], align=1, box_width=w,
                           opacity=v["opacity"], angle=v["angle"], pivot_view=c, overlay=not v["behind"])
        self.needs_subset = True
        self._modify_pages(pages, apply, "Wasserzeichen auf %d Seite(n) eingefügt." % len(pages))

    def add_page_numbers(self):
        if not self.doc:
            return
        dlg = PageNumberDialog(self)
        if dlg.exec() != PageNumberDialog.Accepted:
            return
        v = dlg.values()
        pages = list(range(self.doc.page_count)) if v["all_pages"] else self.selected_pages()
        if v["skip_first"]:
            pages = [p for p in pages if p != 0]
        fs = te.FontSet("sans")
        total = len(pages)
        datum = datetime.date.today().strftime("%d.%m.%Y")
        datei = os.path.basename(self.path or "Unbenannt.pdf")
        numbers = {p: v["start"] + i for i, p in enumerate(pages)}

        def apply(page, pno):
            text = v["fmt"].replace("{n}", str(numbers[pno])).replace("{total}", str(total + v["start"] - 1)) \
                .replace("{datum}", datum).replace("{datei}", datei)
            r, m, size = page.rect, v["margin"], v["size"]
            w, h = te.block_size([text], fs, size)
            pos = v["pos"]
            x = {0: (r.width - w) / 2, 1: r.width - m - w, 2: m}[pos % 3]
            y = r.height - m - h if pos < 3 else m
            te.write_block(page, fz.Point(x, y), [text], fs, size, v["color"])
        self.needs_subset = True
        self._modify_pages(pages, apply, "Seitenzahlen auf %d Seite(n) eingefügt." % len(pages))

    # ---------- Kontextmenü ----------
    def context_menu(self, pno, pt, gpos):
        m = QMenu(self)
        if self.selected_text:
            m.addAction("Kopieren").triggered.connect(self.copy_selection)
            m.addSeparator()
        if any(r.contains(pt) for r in self.marks(pno)):
            m.addAction("⬛ Markierte Bereiche endgültig schwärzen… (%d)" % self.mark_count()) \
                .triggered.connect(self.apply_redaction_marks)
            m.addAction("Diese Schwärzungs-Markierung entfernen").triggered.connect(
                lambda: self.remove_mark_at(pno, pt))
            m.addSeparator()
        hit = self.erasable_at(pno, pt)
        note = self.annot_at(pno, pt, [fz.PDF_ANNOT_TEXT, fz.PDF_ANNOT_FREE_TEXT, fz.PDF_ANNOT_SQUARE,
                                       fz.PDF_ANNOT_CIRCLE, fz.PDF_ANNOT_HIGHLIGHT, fz.PDF_ANNOT_INK,
                                       fz.PDF_ANNOT_LINE, fz.PDF_ANNOT_UNDERLINE, fz.PDF_ANNOT_STRIKE_OUT])
        if note:
            m.addAction("Kommentar bearbeiten…").triggered.connect(lambda: self.edit_note(pno, note[0]))
        obj = self.obj_at(pno, pt)
        box = obj.box if obj is not None and obj.editable else None
        if obj is not None:
            self.view.select_obj(pno, obj)
        if box is not None:
            m.addAction("✎ Textfeld bearbeiten…" if box.data["kind"] == "text" else "✎ Formel bearbeiten…") \
                .triggered.connect(lambda: self.edit_box(pno, box))
            m.addAction("Schrift grösser (+)").triggered.connect(lambda: self.scale_object(pno, obj, 1))
            m.addAction("Schrift kleiner (−)").triggered.connect(lambda: self.scale_object(pno, obj, -1))
        elif obj is not None:
            m.addAction("Grösser (+)").triggered.connect(lambda: self.scale_object(pno, obj, 1))
            m.addAction("Kleiner (−)").triggered.connect(lambda: self.scale_object(pno, obj, -1))
        if obj is not None:
            am = m.addMenu("Anordnen (vor / hinter)")
            for where, label in (("front", "⤒ Ganz nach vorne (vor Text und Textfelder)\tStrg+Pos1"),
                                 ("forward", "↑ Eine Ebene nach vorne\tStrg+Bild↑"),
                                 ("backward", "↓ Eine Ebene nach hinten\tStrg+Bild↓"),
                                 ("back", "⤓ Hinter den Text (ganz nach hinten)\tStrg+Ende")):
                am.addAction(label).triggered.connect(lambda _=False, w=where: self.restack_object(pno, obj, w))
            m.addAction("🗑 Löschen (Entf)").triggered.connect(lambda: self.delete_object(pno, obj))
            m.addSeparator()
        elif hit:
            m.addAction("Entfernen").triggered.connect(lambda: self.erase_at(pno, pt))
        # Zwischenablage wird erst beim Klick gelesen (nicht schon beim Öffnen des Menüs)
        m.addAction("📋 Bild aus Zwischenablage einfügen").triggered.connect(self.paste_clipboard)
        if box is None and self.block_at(pno, pt):
            m.addAction("Diesen Textblock bearbeiten…").triggered.connect(lambda: self.edit_text_at(pno, pt))
        m.addAction("Text hier hinzufügen…").triggered.connect(lambda: self.add_text_at(pno, pt))
        m.addAction("Formel hier einfügen…").triggered.connect(lambda: self.add_formula_at(pno, pt))
        m.addAction("Notiz hier hinzufügen…").triggered.connect(lambda: self.add_note_at(pno, pt))
        m.addSeparator()
        m.addAction(self.a_bm_add)
        m.exec(gpos)

    # ======================================================================
    # Suche
    # ======================================================================
    def _search_text_changed(self, _):
        self.search_hits, self.search_idx = [], -1
        self.search_label.setText("")
        self.redraw_search_hits()

    def run_search(self):
        term = self.search_edit.text().strip()
        self.search_hits, self.search_idx = [], -1
        if term and self.doc:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                for i, page in enumerate(self.doc):
                    for r in page.search_for(term):
                        self.search_hits.append((i, r))
            finally:
                QApplication.restoreOverrideCursor()
        self.redraw_search_hits()

    def search_next(self, step=1):
        if not self.doc:
            return
        if not self.search_hits:
            self.run_search()
            if not self.search_hits:
                self.search_label.setText(" 0 Treffer" if self.search_edit.text().strip() else "")
                return
            cur = self.view.current_page()
            self.search_idx = next((k for k, (p, _) in enumerate(self.search_hits) if p >= cur), 0) - step
        self.search_idx = (self.search_idx + step) % len(self.search_hits)
        pno, r = self.search_hits[self.search_idx]
        self.view.goto_page(pno, r)
        self.search_label.setText(" %d / %d" % (self.search_idx + 1, len(self.search_hits)))
        self.redraw_search_hits()

    def redraw_search_hits(self):
        v = self.view
        for it in v.search_items:
            if it.scene() is v.scene():
                v.scene().removeItem(it)
        v.search_items = []
        if not self.doc or not v.rects:
            return
        for k, (pno, r) in enumerate(self.search_hits):
            active = k == self.search_idx
            it = v.scene().addRect(v.to_scene(pno, r), QPen(QColor("#e8710a"), 2 if active else 1),
                                   QBrush(QColor(255, 140, 0, 110 if active else 55)))
            it.setZValue(5)
            v.search_items.append(it)

    def mark_all_hits(self):
        if not self.search_hits:
            self.run_search()
        if not self.search_hits:
            self.statusBar().showMessage("Keine Treffer zum Markieren.", 3000)
            return
        color = qcolor_to_pdf(self.mark_color)
        by_page = {}
        for pno, r in self.search_hits:
            by_page.setdefault(pno, []).append(r)

        def apply(page, pno):
            for r in by_page[pno]:
                self._style_annot(page.add_highlight_annot(r), stroke=color)
        self._modify_pages(sorted(by_page), apply, "%d Treffer markiert." % len(self.search_hits))

    # ======================================================================
    # Hilfe
    # ======================================================================
    def privacy_dialog(self):
        dlg = PrivacyDialog(self, self.settings)
        dlg.exec()
        if dlg.cleared_all:
            self.mark_color, self.pen_color, self.pen_width = MARK_COLORS[0][1], PEN_COLORS[0][1], 2.0
            self.width_spin.setValue(2)
            self.night_pages = False
            self.a_night.setChecked(False)
            self.apply_theme("system")
            self.settings.clear()       # apply_theme hat evtl. wieder geschrieben
            self.statusBar().showMessage("Alle gespeicherten Daten wurden gelöscht.", 6000)

    def show_shortcuts(self):
        rows = [("Werkzeuge", k, t) for _, t, _, k, _ in TOOLS]
        rows += [("Datei", "Strg+O", "Öffnen"), ("Datei", "Strg+Shift+O", "In neuem Fenster öffnen"),
                 ("Datei", "Strg+S", "Speichern"), ("Datei", "Strg+Shift+S", "Speichern unter"),
                 ("Datei", "Strg+P", "Drucken"), ("Datei", "Strg+N", "Neues Dokument"),
                 ("Bearbeiten", "Strg+Z / Strg+Y", "Rückgängig / Wiederholen"),
                 ("Bearbeiten", "Strg+C", "Ausgewählten Text kopieren"),
                 ("Bearbeiten", "Strg+V", "Bild aus der Zwischenablage einfügen"),
                 ("Bearbeiten", "Strg+F, F3, Shift+F3", "Suchen, nächster/vorheriger Treffer"),
                 ("Textfeld/Bild", "Klick", "Auswählen"),
                 ("Textfeld/Bild", "Doppelklick, Enter", "Bearbeiten (Textfeld/Formel)"),
                 ("Textfeld/Bild", "Entf", "Ausgewähltes Objekt löschen"),
                 ("Textfeld/Bild", "Ziehen", "Verschieben"),
                 ("Textfeld/Bild", "Rand/Ecke ziehen", "Grösse ändern"),
                 ("Textfeld/Bild", "Pfeiltasten (Shift = 10 pt)", "Fein verschieben"),
                 ("Textfeld/Bild", "+ / −", "Schrift bzw. Bild grösser/kleiner"),
                 ("Textfeld/Bild", "Esc", "Auswahl aufheben"),
                 ("Textfeld/Bild", "Strg+Pos1 / Strg+Ende", "Ganz nach vorne / hinter den Text"),
                 ("Textfeld/Bild", "Strg+Bild↑ / Strg+Bild↓", "Eine Ebene nach vorne / hinten"),
                 ("Text-Dialog", "Strg+B / Strg+I", "Fett / Kursiv"),
                 ("Text-Dialog", "Strg+Shift+↑ / ↓", "Hoch- / Tiefstellen"),
                 ("Text-Dialog", "x^y  a_n  x^{…}  a_{…}", "Hoch-/Tiefstellen beim Tippen"),
                 ("Seiten", "Strg+L / Strg+R", "Seite drehen"),
                 ("Schwärzen", "J, über Text ziehen", "Buchstaben zur Schwärzung markieren (zeichengenau, Vorschau)"),
                 ("Schwärzen", "Q, Bereich aufziehen", "Bereich zur Schwärzung markieren (Vorschau)"),
                 ("Schwärzen", "Strg+Shift+Q", "Markierte Bereiche endgültig schwärzen"),
                 ("Seiten", "Strg+Shift+N", "Leere Seite einfügen"), ("Seiten", "Strg+Shift+A", "PDF anhängen"),
                 ("Seiten", "Strg+Shift+↑ / ↓", "Seite nach oben / unten"),
                 ("Seiten", "Rechtsklick auf Seite (Reiter «Seiten»)", "Seite(n) löschen"),
                 ("Ansicht", "Strg+Mausrad, Strg++ / Strg+−", "Zoomen"), ("Ansicht", "Strg+0 / Strg+9", "Breite / ganze Seite"),
                 ("Ansicht", "F4", "Seitenleiste ein/aus"), ("Lesezeichen", "Strg+B", "Lesezeichen hinzufügen")]
        ShortcutsDialog(self, rows).exec()

    def about(self):
        QMessageBox.about(self, APP_NAME,
                          "<b>%s %s</b><br><br>PDFs lesen, bearbeiten, kommentieren, unterschreiben "
                          "und Seiten verwalten.<br><br>PDF-Engine: PyMuPDF %s" % (APP_NAME, APP_VERSION, fz.VersionBind))


# --------------------------------------------------------------------------
def _create_mutex():
    if sys.platform == "win32":
        try:
            import ctypes
            return ctypes.windll.kernel32.CreateMutexW(None, False, APP_MUTEX)
        except Exception:
            return None
    return None


def _install_excepthook():
    """Unerwartete Fehler anzeigen statt das Programm abstürzen zu lassen (ohne Daten zu senden)."""
    def hook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            return sys.__excepthook__(exc_type, exc, tb)
        try:
            if sys.stderr:
                import traceback
                traceback.print_exception(exc_type, exc, tb)
        except Exception:
            pass
        try:
            # nur die Fehlerart anzeigen – Fehlertexte könnten Dokumentinhalte enthalten
            QMessageBox.warning(QApplication.activeWindow(), APP_NAME,
                                "Ein unerwarteter Fehler ist aufgetreten (%s).\n\nDas Programm läuft weiter. "
                                "Bitte speichere deine Arbeit unter einem neuen Namen." % exc_type.__name__)
        except Exception:
            pass
    sys.excepthook = hook


def main():
    net_failures = sec.block_network()      # keinerlei Netzwerkverbindungen aus dem Programm (+ Selbsttest)
    sec.harden_qt_environment()             # fertiges Programm: keine Qt-Diagnose-/Plugin-Variablen von aussen
    _install_excepthook()
    try:
        fz.TOOLS.mupdf_display_errors(False)  # Meldungen der PDF-Engine nicht auf die Konsole
        fz.TOOLS.mupdf_display_warnings(False)
    except Exception:
        pass
    if sys.platform == "win32":
        try:   # eigenes Taskleisten-Symbol statt Python-Symbol
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Timo.PDFEditor")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.instance_mutex = _create_mutex()   # Handle muss bis Programmende leben
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    QImageReader.setAllocationLimit(512)    # MB – Schutz vor Bild-«Bomben»
    translator = QTranslator(app)
    if translator.load(QLocale(QLocale.German), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    if "--selftest" in sys.argv:
        print("selftest ok, version=%s, de=%s" % (APP_VERSION, not translator.isEmpty()))
        return
    win = MainWindow()
    OPEN_WINDOWS.append(win)
    win.show()
    if net_failures:
        QMessageBox.warning(win, APP_NAME, "Sicherheitswarnung: Die interne Netzwerksperre wirkt nicht vollständig "
                            "(%s).\n\nDer PDF Editor sendet keine Daten; für eine garantierte Sperre bitte die "
                            "Windows-Firewall-Regel aus der Dokumentation einrichten." % ", ".join(net_failures))
    args = [a for a in sys.argv[1:] if a.lower().endswith(".pdf")]
    if args and (sec.is_network_path(args[0]) or os.path.isfile(args[0])):
        win.open_file(args[0])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
