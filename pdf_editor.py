# -*- coding: utf-8 -*-
"""
PDF Editor – PDFs lesen, bearbeiten, kommentieren, unterschreiben und verwalten.

Architektur ab 2.0: Diese Oberfläche verarbeitet KEINE PDF-Daten selbst. Öffnen, Darstellen, Text lesen,
Bearbeiten, Schwärzen, Prüfen und Speichern übernimmt ein isolierter PDF-Dienst (service.py) in einer
Windows-Sandbox (sandbox.py: AppContainer ohne Fähigkeiten, eingeschränktes Token, Job-Objekt,
Prozessmitigationen). Die Oberfläche erhält nur geprüfte Daten (protocol.py): Seitengeometrie, Texte,
Rechtecke, Bildpunkte und PDF-Bytes, die sie sicher speichert (security.atomic_write) – nach einer
unabhängigen Prüfung der gespeicherten Datei in einem frischen Dienst-Prozess.

Abhängigkeiten:  pip install -r requirements.txt  (PDF-Engine: tools/build_pymupdf.py)
Start:           python pdf_editor.py [datei.pdf]
"""
import datetime
import math
import difflib
import os
import re
import sys

if not getattr(sys, "frozen", False):
    # Entwicklung: Start mit «python -I» (isoliert, ohne Skriptordner im Suchpfad) – den eigenen, bekannten
    # Programmordner ausdrücklich voranstellen (kein aktueller Ordner, keine Umgebungsvariablen).
    _HERE = os.path.dirname(os.path.abspath(__file__))
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)

import dllguard as _dg_guard                              # noqa: E402  (ohne Qt, ohne PDF-Engine)
# ab 2.0.1: ERSTE Massnahme – sichere DLL-Suchreihenfolge (Programmordner, System32, ausdrücklich hinzugefügte
# Ordner; NICHT PATH und nicht das aktuelle Verzeichnis, z. B. «Downloads» beim Doppelklick auf eine PDF)
_DLL_SEARCH = _dg_guard.harden_dll_search()
# ab 2.0.2: keine DLLs von Netzwerkpfaden / mit niedriger Integritätsstufe in der Oberfläche (Windows)
_IMG_LOAD = _dg_guard.harden_image_loading()

if __name__ == "__main__" and len(sys.argv) >= 2 and sys.argv[1] == "--pdf-service":
    # Ab 2.0 ist der PDF-Dienst eine eigene Programmdatei (pdf_service.py / PDF-Editor-Dienst.exe). Die Oberfläche
    # enthält keine PDF-Engine und übernimmt diese Rolle nie (kein Rückfall).
    sys.exit(2)

if __name__ == "__main__" and len(sys.argv) >= 2 and sys.argv[1] == "--remove-sandbox-profile":
    # Deinstallation: AppContainer-Profil des PDF-Dienstes entfernen
    import sandbox as _sb
    sys.exit(0 if _sb.remove_appcontainer_profile() or sys.platform != "win32" else 1)

import security as sec                                    # noqa: E402  (ohne PDF-Engine)
sec.install_gui_import_guard()                            # ab hier kann die Oberfläche die PDF-Engine nicht laden

if __name__ == "__main__" and len(sys.argv) >= 2 and sys.argv[1] in ("--selftest-security", "--sandbox-diagnose"):
    # Selbsttest des fertigen Programms (build.py) bzw. Diagnose der Sandbox (Windows-Test, siehe Dokumentation).
    # Ohne Fenster. Ausgabe: eine JSON-Zeile.
    import json as _json
    import importlib.util as _ilu
    import client as _cl
    import sandbox as _sb
    _fail = sec.block_network()
    import PySide6.QtWidgets as _qtw                     # noqa: F401 – wie im echten Programm laden
    import PySide6.QtCore as _qtc
    import dialogs as _dg                                # noqa: F401
    import theme as _th                                  # noqa: F401
    import fonts as _fo
    _gui_modules = (_qtw, _dg, _th)                      # wie im echten Programm geladen

    def _spec(m):
        try:
            return _ilu.find_spec(m) is not None
        except (ImportError, ValueError):
            return False
    _bad_loaded = sorted(m for m in sys.modules if m in ("ssl", "_ssl", "http.client", "urllib.request",
                                                          "ftplib", "smtplib", "PySide6.QtNetwork"))
    _out = {"network_failures": _fail, "forbidden_loaded": _bad_loaded, "engine_in_gui": sec.engine_loaded(),
            "qt_modules": sorted(m for m in sys.modules if m.startswith("PySide6.Qt")),
            "importable": sorted(m for m in ("PySide6.QtNetwork", "http.client", "urllib.request", "ftplib",
                                             "smtplib", "ssl", "_ssl", "PySide6.QtSvg", "PySide6.QtXml")
                                 if m not in sys.builtin_module_names and _spec(m)),
            # fest in den Python-Interpreter übersetzt (nicht entfernbar); unter Windows (python.org) leer
            "builtin_network": sorted(m for m in ("_ssl", "_socket") if m in sys.builtin_module_names),
            "frozen": bool(getattr(sys, "frozen", False)), "qt": _qtc.qVersion()}
    try:
        from PySide6.QtGui import QImageReader as _qir
        _out["image_formats"] = sorted(bytes(x).decode("ascii", "replace") for x in _qir.supportedImageFormats())
    except Exception as _ex:
        _out["image_formats"] = ["FEHLER: %s" % _ex]
    # ab 2.0.1: Die Diagnose startet den Dienst NUR mit allen Schutzmassnahmen (keine abgeschwächten Varianten
    # mehr im Programm); sie zeigt die Einzelergebnisse der Prüfungen von aussen und innen.
    _out["dll_search"] = list(_DLL_SEARCH)
    _out["image_load"] = list(_IMG_LOAD)
    _g_ok, _g_bad, _g_n = _dg_guard.default_guard().check()
    _out["dll_gui"] = {"ok": _g_ok, "violations": _g_bad[:50], "modules": _g_n,
                       "manifest": _dg_guard.load_manifest(_dg_guard.default_guard().app_root) is not None}
    import limits as _limits
    _out["limits_problems"] = _limits.consistency_problems()
    _out["service"] = []
    _ok = False
    _c = _cl.ServiceClient(font_catalog=_fo.catalog()[:50])
    try:
        _c.start()
        _ok = True
        _out["service"].append({"variant": "voll", "ok": True, "engine": _c.engine,
                                "level": _c.sandbox_report["level"],
                                "inner": _c.sandbox_report["checks"], "outer": _c.outer_report})
    except Exception as _ex:
        _out["service"].append({"variant": "voll", "ok": False, "error": "%s: %s" % (type(_ex).__name__, _ex)})
    finally:
        _c.shutdown()
    _out["engine_in_gui_after"] = sec.engine_loaded()
    os.write(1, (_json.dumps(_out, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.exit(0 if (not _fail and not _bad_loaded and not _out["engine_in_gui"] and not _out["engine_in_gui_after"]
                   and _ok and _DLL_SEARCH[0] and _IMG_LOAD[0] and _g_ok and not _out["limits_problems"]) else 4)

import html                                                # noqa: E402
from PySide6.QtCore import (Qt, QItemSelectionModel, QLibraryInfo, QLocale, QPoint, QPointF, QRect, QRectF,  # noqa: E402
                            QEvent, QMimeData, QObject, QSettings, QSize, QTimer, QTranslator, Signal)
from PySide6.QtGui import (QAction, QActionGroup, QBrush, QColor, QDrag, QFont, QIcon, QImage,  # noqa: E402
                           QImageReader, QKeySequence, QPainter, QPainterPath, QPen, QPixmap,
                           QTextCharFormat, QTransform, QGuiApplication)
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QGraphicsPixmapItem, QGraphicsScene,  # noqa: E402
                               QGraphicsView, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QSpinBox,
                               QSplitter, QTabWidget, QToolBar, QToolButton, QToolTip,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, QProgressDialog,
                               QFrame, QHBoxLayout, QPushButton, QStyle, QStyledItemDelegate, QButtonGroup, QStackedWidget, QComboBox, QSizePolicy, QScrollBar, QAbstractSpinBox, QStatusBar, QGraphicsOpacityEffect, QLayout)

import client as svcmod                                    # noqa: E402
import fonts                                               # noqa: E402
import protectedview as pv                                 # noqa: E402  (ab 2.0.2: geschützte Ansicht)
import protocol                                            # noqa: E402
import geom                                                # noqa: E402
import keymap                                              # noqa: E402
import sandbox                                             # noqa: E402
import secstate                                            # noqa: E402
import clipimg                                             # noqa: E402
from dialogs import (STAMPS, FormFieldDialog, FormulaDialog, NoteDialog, SanitizeDialog, ShortcutsDialog,  # noqa: E402
                     PageNumberDialog,
                     PasswordDialog, PrivacyDialog, SettingsDialog, SignatureDialog, TextDialog, WatermarkDialog,
                     RichEdit, document_to_segs, make_stamp_png, png_bytes, swatch_icon)
import theme                                           # noqa: E402
from theme import APP_LOGO_PNG_B64, DESIGN_KEYS, DESIGNS, PILL_DESIGNS, apply_theme, svg_icon   # noqa: E402

APP_NAME = "PDF Editor"
APP_VERSION = "2.2.0"   # <- bei jeder neuen Version erhöhen (wird vom Setup übernommen)
# Muss mit AppMutex in installer/setup.iss übereinstimmen: so erkennt das Setup,
# dass das Programm noch läuft, und bittet beim Update ums Schliessen.
APP_MUTEX = "PDFEditor_BE1E55CD-40AB-433A-A70E-B37E59649488"
ORG = "Timo"
OPEN_WINDOWS = []        # alle offenen Fenster (mehrere PDFs gleichzeitig)
BOX_PAD = 3.0            # Innenabstand der Textfelder (wie boxes.PAD im Dienst)

# Anmerkungs- und Feldtypen (Zahlenwerte der PDF-Engine; die Oberfläche lädt die Engine nicht)
A_TEXT, A_FREE_TEXT, A_LINE, A_SQUARE, A_CIRCLE, A_POLYGON, A_POLY_LINE = 0, 2, 3, 4, 5, 6, 7
A_HIGHLIGHT, A_UNDERLINE, A_SQUIGGLY, A_STRIKE_OUT, A_REDACT, A_STAMP = 8, 9, 10, 11, 12, 13
A_CARET, A_INK, A_POPUP, A_FILE_ATTACHMENT = 14, 15, 16, 17
W_CHECKBOX, W_COMBOBOX, W_LISTBOX, W_RADIOBUTTON, W_TEXT = 2, 3, 4, 5, 7


def plain(s):
    """Fremden Text gefahrlos in Qt-Beschriftungen zeigen: keine Rich-Text-Auswertung (Qt erkennt Rich Text
    automatisch an «<…>»; damit könnten z. B. Kommentare aus einer PDF Bilder/Ressourcen nachladen)."""
    return str(s).replace("<", "‹").replace(">", "›")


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


def dark_page_color(c):
    """Farbe, wie sie auf der dunkel dargestellten Seite erscheint (Helligkeit umgekehrt, Farbton bleibt)."""
    c = QColor(c)
    h, s, l, _a = c.getHslF()
    return QColor.fromHslF(max(h, 0.0), s, (0x1b + (1.0 - l) * (0xe6 - 0x1b)) / 255.0)


def qcolor_to_pdf(c):
    c = QColor(c)
    return (c.redF(), c.greenF(), c.blueF())


def pdf_to_hex(rgb):
    return QColor.fromRgbF(*rgb).name()


def color_icon(color, size=16):
    return swatch_icon(color, size)


def app_icon():
    """Programm-Logo (ab 2.2): eingebettetes PNG, gelesen mit dem in Qt Gui eingebauten PNG-Leser."""
    import base64
    img = QImage()
    try:
        ok = img.loadFromData(base64.b64decode(APP_LOGO_PNG_B64), "PNG")
    except Exception:
        ok = False
    if ok and not img.isNull():
        return QIcon(QPixmap.fromImage(img))
    return _fallback_icon()


def _fallback_icon():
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




class BoxRef:
    """Textfeld/Formel/Bild-Objekt einer Seite – Daten vom PDF-Dienst (geprüft nach protocol.BOXDATA)."""
    __slots__ = ("name", "rect", "data")

    def __init__(self, name, rect, data):
        self.name, self.rect, self.data = name, geom.Rect(rect), data


class Obj:
    """Auswählbares Objekt auf einer Seite: Textfeld/Formel ('box') oder Bild/Stempel/Unterschrift ('img')."""
    __slots__ = ("kind", "key", "rect", "box")

    def __init__(self, kind, key, rect, box=None):
        self.kind, self.key, self.rect, self.box = kind, key, geom.Rect(rect), box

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


# Ab 2.0.2: kopierte Textfelder/Formeln (Strg+C / Strg+V), gemeinsam für alle Fenster. Gespeichert werden nur
# die geprüften Felddaten (protocol.BOXDATA) – eingefügt wird über den PDF-Dienst wie beim Neuanlegen. In die
# System-Zwischenablage kommt zusätzlich der reine Text (zum Einfügen in andere Programme); ändert sich die
# Zwischenablage danach, fügt Strg+V wieder Bilder aus der Zwischenablage ein.
BOX_CLIPBOARD = {"data": None, "text": None, "vrect": None, "pno": None, "win": None, "n": 0, "target": None}
PASTE_OFFSET = 12.0          # Versatz (pt) je weiterem Einfügen auf derselben Seite

STD_QT_FAMILIES = {"sans": "Arial", "serif": "Times New Roman", "mono": "Courier New"}


class InlineTextEdit(RichEdit):
    """
    Ab 2.0.2: Direkteingabe für «T+ Text» – wie in Adobe Acrobat wird direkt auf der Seite geschrieben, ohne
    Dialog. Liegt als Kind des Ansichtsfensters über der Seite (die Szene wird beim Zoomen neu aufgebaut) und
    folgt Bildlauf und Zoom. Enter = neue Zeile; Klick daneben, Esc oder Strg+Enter = übernehmen; leer = nichts.
    Strg+B / Strg+I = fett/kursiv, ^ und _ = hoch/tief (Schnelleingabe wie im Textdialog). Die Vorschau ist eine
    Annäherung – das Feld selbst setzt danach der PDF-Dienst mit der gewählten Schrift.
    """

    def __init__(self, win, pno, pt, font_spec, size, color):
        super().__init__(win.view.viewport())
        self.win, self.pno, self.pt = win, pno, geom.Point(pt)
        self.font_spec, self.size, self.color = dict(font_spec or {"family": "sans"}), float(size), tuple(color)
        self.setFrameShape(QFrame.NoFrame)
        self.setLineWrapMode(RichEdit.LineWrapMode.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAcceptRichText(False)
        self.document().setDocumentMargin(self.MARGIN)
        self._own_tabs = True                  # Tabstopps folgen Schriftgrösse und Zoom (reposition)
        # ab 2.1.0: Rahmen selbst gezeichnet (paintEvent) – gleichmässige Punkte, eckig, pixelgenau; der
        # Stylesheet-Rahmen «dashed» wurde unter Windows unsauber und mit runden Ecken gezeichnet
        self.apply_colors()
        self.setToolTip("Direkt tippen · Enter = neue Zeile · Klick daneben oder Esc = fertig · "
                        "Strg+B/I = fett/kursiv · x^2, a_n = hoch/tief · Doppelklick auf das Feld = Schrift, "
                        "Grösse, Farbe")
        self.document().contentsChanged.connect(self._fit)
        self.reposition()

    def apply_colors(self):
        """Schreibfeld passend zur Seite: auf dunkel dargestellter Seite dunkler Grund und umgerechnete Schrift.
        Gespeichert wird immer die gewählte Farbe (self.color)."""
        color = QColor(*(int(round(c * 255)) for c in self.color[:3]))
        back = "rgba(255,255,255,140)"
        if self.win.night_pages:
            color, back = dark_page_color(color), "rgba(30,30,30,230)"
        self.setStyleSheet("QTextEdit { background: %s; color: %s; border: none; padding: 0px; margin: 0px; }"
                           % (back, color.name()))

    def qfont(self):
        fam = STD_QT_FAMILIES.get(self.font_spec.get("family"), self.font_spec.get("name") or "Arial")
        f = QFont(fam)
        f.setPixelSize(max(1, int(round(self.size * self.win.view.zoom))))
        return f

    MARGIN = 3              # Abstand Rahmen–Klickstelle (Pixel)
    FRAME = QColor("#1a73e8")

    def _fit(self):
        """
        Ab 2.1.0: Feld immer so breit wie der ganze Text (+ Platz für die Schreibmarke und das nächste Zeichen) –
        vorher war es knapp zu schmal; Qt verschob den Inhalt dann nach links und die erste Ziffer verschwand
        («1000» erschien als «000»).
        """
        doc = self.document()
        doc.adjustSize()
        fm = self.fontMetrics()
        fm_h = fm.height()
        # Rahmen/Abstände des Stils (je nach Windows-/Linux-Stil verschieden) zusätzlich einrechnen
        fx = max(0, self.width() - self.viewport().width())
        fy = max(0, self.height() - self.viewport().height())
        w = math.ceil(max(doc.idealWidth(), doc.size().width(), fm_h * 0.6)) + fm.horizontalAdvance("M") + 2
        h = math.ceil(max(doc.size().height(), fm_h + 2 * self.MARGIN)) + 2
        w, h = int(w), int(h)
        w += (1 - w) % self.DOT_STEP              # Länge so, dass die Punkte genau in den Ecken enden
        h += (1 - h) % self.DOT_STEP
        self.resize(w + fx, h + fy)
        self.horizontalScrollBar().setValue(0)
        self.verticalScrollBar().setValue(0)

    DOT_STEP = 3            # gepunkteter Rahmen: 1 Bildpunkt Punkt, 2 Bildpunkte Lücke

    @classmethod
    def frame_points(cls, w, h):
        """Punkte des Rahmens: gleichmässig, an allen vier Ecken ein Punkt (Ränder symmetrisch verteilt)."""
        def along(n):
            if n <= 1:
                return [0]
            k = max(1, round((n - 1) / cls.DOT_STEP))
            return sorted({round(i * (n - 1) / k) for i in range(k + 1)})
        pts = set()
        for x in along(w):
            pts.add((x, 0))
            pts.add((x, h - 1))
        for y in along(h):
            pts.add((0, y))
            pts.add((w - 1, y))
        return sorted(pts)

    def paintEvent(self, e):
        super().paintEvent(e)
        vp = self.viewport()
        p = QPainter(vp)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setPen(QPen(self.FRAME, 0))           # 0 = immer genau 1 Bildpunkt
        # in echten Bildschirmpunkten zeichnen: bei Windows-Skalierung (125 %, 150 %) sonst ungleiche Abstände
        dpr = max(vp.devicePixelRatioF(), 1.0)
        p.scale(1 / dpr, 1 / dpr)
        pts = self.frame_points(int(round(vp.width() * dpr)), int(round(vp.height() * dpr)))
        p.drawPoints([QPoint(x, y) for x, y in pts])
        p.end()

    def reposition(self):
        """Lage/Schriftgrösse aus Seite, Punkt und aktuellem Zoom (nach Bildlauf/Zoom aufrufen)."""
        v = self.win.view
        if not v.doc or not (0 <= self.pno < len(v.rects)):
            return
        self.setFont(self.qfont())
        self.document().setDefaultFont(self.qfont())
        self.document().setDocumentMargin(self.MARGIN + BOX_PAD * v.zoom)
        self.sync_tab_stops(self.size * v.zoom)          # gleiche Tabstopps wie im PDF (fonts.TAB_EM)
        p = v.mapFromScene(v.pt_to_scene(self.pno, self.pt))
        self.move(p.x() - self.MARGIN, p.y() - self.MARGIN)
        self._fit()

    def segs(self):
        return document_to_segs(self.document())

    # Tasten, die während der Direkteingabe dem Eingabefeld gehören und KEINE Programm-Kurzbefehle auslösen
    # dürfen (z. B. Strg+B = sonst «Lesezeichen hinzufügen», Esc = sonst «Auswahl aufheben», Entf = «löschen»)
    _OWN_KEYS = {Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Delete, Qt.Key_Backspace, Qt.Key_Home,
                 Qt.Key_End, Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Tab}
    _OWN_CTRL = {Qt.Key_B, Qt.Key_I, Qt.Key_A, Qt.Key_C, Qt.Key_V, Qt.Key_X, Qt.Key_Z, Qt.Key_Y,
                 Qt.Key_Return, Qt.Key_Enter, Qt.Key_Home, Qt.Key_End, Qt.Key_Left, Qt.Key_Right}

    def event(self, e):
        if e.type() == QEvent.ShortcutOverride:
            k, m = e.key(), e.modifiers()
            if (m & Qt.ControlModifier and k in self._OWN_CTRL) or (not m & Qt.ControlModifier and (
                    k in self._OWN_KEYS or e.text())):
                e.accept()
                return True
        return super().event(e)

    def keyPressEvent(self, e):
        k, m = e.key(), e.modifiers()
        if k == Qt.Key_Escape or (k in (Qt.Key_Return, Qt.Key_Enter) and m & Qt.ControlModifier):
            QTimer.singleShot(0, self.win.finish_inline_text)
            return
        if m & Qt.ControlModifier and k in (Qt.Key_B, Qt.Key_I):
            f = QTextCharFormat()
            cur = self.currentCharFormat()
            if k == Qt.Key_B:
                f.setFontWeight(QFont.Normal if cur.fontWeight() > QFont.Normal else QFont.Bold)
            else:
                f.setFontItalic(not cur.fontItalic())
            self.mergeCurrentCharFormat(f)
            return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        # Klick daneben / Tab = übernehmen; Fensterwechsel, Menüs, Rückfragen = weiter bearbeiten
        if e.reason() in (Qt.MouseFocusReason, Qt.TabFocusReason, Qt.BacktabFocusReason):
            QTimer.singleShot(0, self.win.finish_inline_text)


class DocModel:
    """Was die Oberfläche über das offene Dokument weiss: nur die Seitengeometrie (vom PDF-Dienst)."""

    def __init__(self, pages):
        self.pages = [geom.PageGeom(p) for p in pages]

    @property
    def page_count(self):
        return len(self.pages)

    def __getitem__(self, i):
        return self.pages[i]

    def __iter__(self):
        return iter(self.pages)

    def __len__(self):
        return len(self.pages)

    def __bool__(self):
        return True


class PageInfo:
    """Gelesene Inhalte einer Seite (Wörter, Textblöcke, Objekte, Anmerkungen, Felder, Markierungen)."""
    __slots__ = ("words", "blocks", "objects", "annots", "widgets", "marks", "text_head", "text_status", "tilted")

    def __init__(self, r):
        self.words = r["words"]
        self.text_status = r.get("text_status", "ok")
        self.tilted = [geom.Rect(x) for x in r.get("tilted", [])]
        self.blocks = [{"rect": geom.Rect(b["rect"]), "span_rects": [geom.Rect(x) for x in b["span_rects"]],
                        "n_lines": b["n_lines"], "info": b["info"]} for b in r["blocks"]]
        self.objects = []
        for o in r["objects"]:
            if o["kind"] == "box" and isinstance(o["key"], str) and o.get("data"):
                self.objects.append(Obj("box", o["key"], o["rect"], BoxRef(o["key"], o["rect"], o["data"])))
            elif o["kind"] == "img" and isinstance(o["key"], int):
                self.objects.append(Obj("img", o["key"], o["rect"]))
        self.annots = [dict(a, rect=geom.Rect(a["rect"])) for a in r["annots"]]
        self.widgets = [dict(w, rect=geom.Rect(w["rect"])) for w in r["widgets"]]
        self.marks = [geom.Rect(m) for m in r["marks"]]
        self.text_head = r["text_head"]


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


def scaled_box_data(d, new_size):
    """Textfeld-Daten für eine neue Schriftgrösse: Breite/Höhe wachsen bzw. schrumpfen im gleichen Verhältnis."""
    d = dict(d)
    old = float(d.get("size") or 12)
    f = new_size / max(old, 0.1)
    d["size"] = new_size
    if d.get("tabs"):
        d["tabs"] = [t * f for t in d["tabs"]]          # ab 2.1.0: Tabstopps wachsen/schrumpfen mit
    if d.get("kind") == "text" and d.get("wrap"):
        pad = BOX_PAD + (d.get("border_width", 1) if d.get("border") else 0)
        d["w"] = max(12.0, (float(d.get("w", 100)) - 2 * pad) * f + 2 * pad)
        if d.get("h", 1) > 1:
            d["h"] = max(8.0, (float(d["h"]) - 2 * pad) * f + 2 * pad)
    return d


def box_data_for_service(d):
    """Textfeld-Daten ohne Lage (die setzt der Dienst) – nur Schlüssel des Protokolls."""
    keep = ("v", "kind", "segs", "tex", "font", "size", "color", "align", "wrap", "autofit", "border",
            "border_width", "fill", "w", "h", "line_gap", "tabs", "label", "irot")
    return {k: d[k] for k in keep if k in d}


class Snap(bytes):
    """Rückgängig-Schritt: PDF-Daten (vom PDF-Dienst, für die Oberfläche nur Bytes) + Schwärzungs-Zustand."""
    meta = None


def rgb_image(res, data):
    """QImage aus RGB-Bildpunkten des Dienstes (Grösse geprüft) – kein Bild-Parser in der Oberfläche."""
    w, h, stride = res["w"], res["h"], res["stride"]
    if w <= 0 or h <= 0 or stride < 3 * w or len(data) < stride * h or w * h > sec.MAX_RENDER_PIXELS:
        return None
    return QImage(data, w, h, stride, QImage.Format_RGB888).copy()


def rgba_image(w, h, data):
    if w <= 0 or h <= 0 or len(data) != 4 * w * h:
        return None
    return QImage(data, w, h, 4 * w, QImage.Format_RGBA8888).copy()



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
     "Text hinzufügen: An die gewünschte Stelle klicken und direkt tippen (Enter = neue Zeile, Klick daneben "
     "oder Esc = fertig, Strg+B/I = fett/kursiv). Vorhandene Felder: Klick = auswählen, ziehen = verschieben, "
     "Doppelklick = Schrift/Grösse/Farbe, Strg+C/Strg+V = kopieren/einfügen."),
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
# «Text bearbeiten»: Gründe, warum ein Absatz nicht genau bearbeitet werden kann (Kennung vom PDF-Dienst)
EDIT_HINTS = {"rotated": "Dieser Text ist gedreht und kann nicht genau bearbeitet werden.",
              "justified": "Dieser Absatz ist im Blocksatz und kann nicht genau bearbeitet werden.",
              "encoding": "Die Schrift dieses Textes ist ungewöhnlich kodiert. Er kann nicht genau bearbeitet werden."}
LINE_REASONS = {"lines": "Die Änderung betrifft mehr als eine Zeile und kann noch nicht genau bearbeitet werden.",
                "font": "Die Schrift dieser Zeile lässt sich nicht wiederverwenden.",
                "chars": "Diese Zeichen fehlen in der Schrift des PDFs:",
                "space": "Der neue Text hat in dieser Zeile keinen Platz.",
                "layout": "Diese Stelle kann nicht genau bearbeitet werden."}


def only_text_changed(v):
    """Wurde im Dialog nur Text geändert (keine Grösse, Schrift, Farbe, Ausrichtung oder Auszeichnung)?"""
    a = v.get("before")
    if not a or v["deleted"] or not v["text"].strip() or a["text"] == v["text"] \
            or any(v[k] != a[k] for k in ("size", "font", "color", "align")):
        return False
    old, new = ([tuple(s[1:4]) for s in segs for _ch in s[0]] for segs in (a["segs"], v["segs"]))
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a["text"], v["text"], autojunk=False).get_opcodes():
        if tag == "equal":
            if old[i1:i2] != new[j1:j2]:
                return False
        elif any(f not in old[max(i1 - 1, 0):i2 + 1] for f in new[j1:j2]):     # Format der Einfügestelle
            return False
    return True


TOOL_IDS = {t[0]: cid for t, cid in zip(TOOLS, keymap.IDS)}      # keymap führt die Werkzeuge in derselben Reihenfolge

MARK_COLORS = [("Gelb", "#ffeb3b"), ("Grün", "#7ee07e"), ("Blau", "#7cc4ff"),
               ("Pink", "#ff8ad8"), ("Orange", "#ffb74d"), ("Rot", "#ff6b6b")]
PEN_COLORS = [("Rot", "#d32f2f"), ("Blau", "#1a4fd6"), ("Schwarz", "#000000"),
              ("Grün", "#2e7d32"), ("Orange", "#ef6c00"), ("Violett", "#7b1fa2")]

def _tr_reason(reason):
    """Grund der geschützten Ansicht übersetzen; bei «Aktive Inhalte erkannt: a, b» auch die einzelnen Arten."""
    head, sep, kinds = reason.partition("(werden nicht ausgeführt): ")
    if not sep or theme.LANG == "de":
        return theme.tr(reason)
    return theme.tr(head + sep + "%s").replace("%s", "") + ", ".join(theme.tr_report(k) for k in kinds.split(", "))


ANNOT_NAMES = {
    A_HIGHLIGHT: "Markierung", A_UNDERLINE: "Unterstrichen", A_STRIKE_OUT: "Durchgestrichen",
    A_SQUIGGLY: "Wellenlinie", A_TEXT: "Notiz", A_FREE_TEXT: "Textkommentar", A_INK: "Freihand",
    A_SQUARE: "Rechteck", A_CIRCLE: "Ellipse", A_LINE: "Linie", A_STAMP: "Stempel / Bild",
    A_POLYGON: "Polygon", A_POLY_LINE: "Polylinie", A_FILE_ATTACHMENT: "Dateianhang", A_CARET: "Einfügemarke",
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
        self.horizontalScrollBar().valueChanged.connect(lambda _: (self.schedule_render(), self._follow_inline()))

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
            bk = sc.addRect(r, QPen(Qt.NoPen), QBrush(QColor("#1e1e1e") if self.win.night_pages else Qt.white))
            bk.setZValue(-1)
            if self.win.night_pages:            # Seitenrand: hebt die dunkle Seite vom Hintergrund ab
                edge = sc.addRect(r, QPen(QColor("#6b6f75"), 0), QBrush(Qt.NoBrush))
                edge.setZValue(1)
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
        self._follow_inline()
        self.schedule_render()

    def schedule_render(self):
        self._render_timer.start(15)

    def _scrolled(self, _):
        self.schedule_render()
        self._follow_inline()
        self.win.on_view_scrolled(self.current_page())

    def _follow_inline(self):
        ed = getattr(self.win, "inline_edit", None)
        if ed is not None:
            ed.reposition()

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
        """Seite im PDF-Dienst darstellen lassen (Bildpunkte, Grösse dort begrenzt) und anzeigen."""
        self.rendered[pno] = self.zoom        # auch bei Fehler nicht endlos neu versuchen
        if not self.doc or not (0 <= pno < len(self.items)):
            return
        dpr = self.devicePixelRatioF()
        want = self.zoom * dpr
        img, scale = self.win.render_image(pno, want, invert=self.win.night_pages)
        if pno >= len(self.items):                   # Dienst wurde während der Darstellung neu gestartet
            return
        if img is None or scale <= 0:
            self.items[pno].setPixmap(QPixmap())
            self.win.statusBar().showMessage("Seite %d konnte nicht angezeigt werden (beschädigter Inhalt)."
                                             % (pno + 1), 6000)
            return
        self.show_image(pno, img, scale, want)

    def show_image(self, pno, img, scale, want):
        qp = QPixmap.fromImage(img)
        qp.setDevicePixelRatio(self.devicePixelRatioF() * scale / want)  # gleiche Grösse, ggf. geringere Schärfe
        self.items[pno].setPixmap(qp)
        self.draw_marks(pno)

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
        p = geom.Point((scene_pt.x() - r.x()) / self.zoom, (scene_pt.y() - r.y()) / self.zoom)
        return p * self.doc[pno].derotation_matrix

    def to_scene(self, pno, rect):
        rr = (geom.Rect(rect) * self.doc[pno].rotation_matrix).normalize()
        o, z = self.rects[pno], self.zoom
        return QRectF(o.x() + rr.x0 * z, o.y() + rr.y0 * z, rr.width * z, rr.height * z)

    def pt_to_scene(self, pno, pt):
        p = geom.Point(pt) * self.doc[pno].rotation_matrix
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
        if getattr(self.win, "night_overlay", None) is not None:
            self.win._update_night_hint()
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
        prev = self.obj_sel
        self.obj_sel = None if pno is None or obj is None else (pno, obj.kind, obj.key)
        if prev is not None and prev != self.obj_sel and prev[1] == "box":
            # ab 2.1.0: leeres Textfeld (nur Leerraum) verschwindet, sobald daneben geklickt wird
            QTimer.singleShot(0, lambda p=prev: self.win.drop_empty_box(p[0], p[2]))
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
        return geom.Rect((r.left() - o.x()) / z, (r.top() - o.y()) / z,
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
        if getattr(self.win, "inline_edit", None) is not None:      # 2.0.2: Klick daneben = Text übernehmen
            self.win.finish_inline_text()
            return
        sp = self.mapToScene(e.position().toPoint())
        pno = self.page_at(sp)
        if e.button() == Qt.RightButton and pno is not None:
            self.win.context_menu(pno, self.to_pdf(pno, sp), e.globalPosition().toPoint())
            return
        if e.button() != Qt.LeftButton or pno is None:
            return super().mousePressEvent(e)
        pt = self.to_pdf(pno, sp)
        t = self.tool
        if t not in OBJ_TOOLS:                 # Schwärzen/Markieren/Zeichnen: nie ein Objekt verschieben
            self.obj_drag = None
            if self.obj_sel is not None:
                self.select_obj(None)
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
            self.win.start_inline_text(pno, pt)        # 2.0.2: direkt auf der Seite schreiben (kein Dialog)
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
            self.setToolTip(keymap.fix(theme.tr("%s: Klick = auswählen (Entf = löschen) · %sziehen = verschieben%s"
                            % (obj.label, edit, " · Rand/Ecke = Grösse" if sel else "")))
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
        if self.obj_drag is not None and self.tool not in OBJ_TOOLS:
            self.obj_drag = None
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
            r = geom.Rect(start, end).normalize() & self.doc[pno].unrotated_rect()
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
THUMB_MIN, THUMB_MAX = 60, 400        # Breite der Seitenvorschau in Bildschirmpunkten
THUMB_H_ROLE = Qt.UserRole + 1
THUMB_CACHE = 120                     # höchstens so viele Vorschaubilder im Speicher
PILL_TW = 60                          # Standardbreite der Vorschau in den Pillen-Kacheln (Kachel 76 px)
SIDEBAR_W = 280                       # Standardbreite der Seitenleiste


def thumb_clamp(w):
    return int(max(THUMB_MIN, min(THUMB_MAX, w)))


def thumb_height(w, aspect):
    """Vorschauhöhe zum Seitenverhältnis (Höhe/Breite); extreme Formate begrenzt."""
    return max(8, int(round(w * min(2.5, max(0.05, aspect)))))


class PageTile(QPushButton):
    """Kachel der schwebenden Seiten-Leiste (Limette, Rosa): Seitenbild mit kleiner Seitenzahl darunter."""
    PAD = 8

    def __init__(self, number, parent=None):
        super().__init__(parent)
        self.number, self.image, self.aspect, self.night, self.tw = number, None, 1.414, False, PILL_TW
        self.setObjectName("pageTile")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAccessibleName(str(number))

    def mousePressEvent(self, e):
        self._press = e.position().toPoint() if e.button() == Qt.LeftButton else None
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        start = getattr(self, "_press", None)
        if start is not None and e.buttons() & Qt.LeftButton and \
                (e.position().toPoint() - start).manhattanLength() >= QApplication.startDragDistance():
            self._press = None
            self.setDown(False)                     # gezogen ist nicht geklickt
            self.window()._drag_tiles(self.number - 1)
            return
        super().mouseMoveEvent(e)

    def contextMenuEvent(self, e):
        self.window()._page_menu(self.number - 1, e.globalPos())

    def set_geometry_for(self, tw, aspect):
        self.tw, self.aspect = tw, aspect
        self.setFixedSize(tw + 2 * self.PAD, thumb_height(tw, aspect) + 2 * self.PAD + 16)
        self.update()

    def set_image(self, img, night):
        self.image, self.night = img, night
        self.update()

    def image_rect(self):
        h = thumb_height(self.tw, self.aspect)
        r = QRect(self.PAD, self.PAD, self.tw, h)
        if self.image is not None and not self.image.isNull():
            s = self.image.size().scaled(self.tw, h, Qt.KeepAspectRatio)
            r = QRect(self.PAD + (self.tw - s.width()) // 2, self.PAD + (h - s.height()) // 2, s.width(), s.height())
        return r

    def paintEvent(self, e):
        super().paintEvent(e)                          # Grund und Rahmen aus dem Stylesheet (aktiv: Akzentfarbe)
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = self.image_rect()
        if self.image is not None and not self.image.isNull():
            p.drawImage(r, self.image)
        else:
            p.fillRect(r, QColor("#1e1e1e" if self.night else "#ffffff"))
        p.setPen(QPen(QColor("#9aa0a6"), 1))
        p.drawRect(r.adjusted(0, 0, -1, -1))
        f = p.font()
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        cur = bool(self.property("current"))
        p.setPen(QColor(theme.COLORS.get("accent_text" if cur else "text", "#000000")))
        p.drawText(QRect(0, self.height() - self.PAD - 14, self.width(), 16), Qt.AlignCenter, str(self.number))
        p.end()


class PillGrip(QWidget):
    """Griff am rechten Rand der schwebenden Seiten-Leiste: ziehen = Breite, Doppelklick = Standard."""

    def __init__(self, parent, win):
        super().__init__(parent)
        self.win, self._start = win, None
        self.setCursor(Qt.SizeHorCursor)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, e):
        if self.underMouse() or self._start is not None:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.COLORS.get("muted", "#808080")))
            p.drawRoundedRect(QRect(self.width() // 2 - 2, self.height() // 2 - 24, 4, 48), 2, 2)
            p.end()

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._start = (e.globalPosition().x(), self.win.pill_width_shown())

    def mouseMoveEvent(self, e):
        if self._start is not None:
            self.win.set_pill_width(self._start[1] + int(e.globalPosition().x() - self._start[0]), save=False)

    def mouseReleaseEvent(self, e):
        if self._start is not None:
            self._start = None
            self.win.set_pill_width(self.win.pill_tw)
            self.update()

    def mouseDoubleClickEvent(self, e):
        self._start = None
        self.win.set_pill_width(PILL_TW)


TILE_MIME = "application/x-pdfeditor-seite"


class PillBox(QFrame):
    """Schwebende Seiten-Box (Limette, Rosa): nimmt gezogene Kacheln und PDF-Dateien an."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setAcceptDrops(True)

    def _own_tile(self, e):
        src = e.source()
        return isinstance(src, PageTile) and src.window() is self.win

    def dragEnterEvent(self, e):
        if self._own_tile(e) or ThumbList._pdf_paths(e):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        self.dragEnterEvent(e)
        bar = self.win.cw["pagescroll"].verticalScrollBar()     # am Rand weiterrollen
        y = e.position().y()
        if y < 36:
            bar.setValue(bar.value() - 24)
        elif y > self.height() - 72:
            bar.setValue(bar.value() + 24)

    def dropEvent(self, e):
        row = self.win._pill_row(self.mapToGlobal(e.position().toPoint()))
        if self._own_tile(e):
            e.acceptProposedAction()
            self.win._drop_pages(row)
            return
        paths = ThumbList._pdf_paths(e)
        if paths:
            e.acceptProposedAction()
            self.win.thumbs.filesDropped.emit(paths, row)

    def contextMenuEvent(self, e):
        self.win._page_menu(None, e.globalPos())


class FlyoutWatch(QObject):
    """Schliesst das Feld «Lesezeichen/Kommentare» bei Esc und Klick daneben; Enter springt zum Eintrag."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t not in (QEvent.MouseButtonPress, QEvent.ShortcutOverride, QEvent.KeyPress):
            return False
        win = self.win
        if not isinstance(obj, QWidget) or obj.window() is not win:     # Menüs und Dialoge bleiben unberührt
            return False
        fly = win.cw.get("fly")
        if fly is None:
            return False
        if t == QEvent.MouseButtonPress:
            if not (obj is fly or fly.isAncestorOf(obj) or obj in win.cw["flybtns"].values()):
                win._close_flyout()
            return False
        if ev.key() == Qt.Key_Escape:
            if t == QEvent.ShortcutOverride:
                ev.accept()                          # Esc gehört jetzt dem Feld, nicht «Auswahl aufheben»
                return True
            win._close_flyout()
            return True
        if t == QEvent.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter):
            if obj is win.bookmarks and win.bookmarks.currentItem() is not None:
                win._bookmark_clicked(win.bookmarks.currentItem())
                return True
            if obj is win.comments and win.comments.currentItem() is not None:
                win._comment_clicked(win.comments.currentItem())
                return True
        return False


class FlyButton(QToolButton):
    """Knopf unten in der Seiten-Box: Lesezeichen (1) bzw. Sprechblase (2), in der Textfarbe gezeichnet."""

    def __init__(self, kind):
        super().__init__()
        self.kind = kind

    def paintEvent(self, e):
        super().paintEvent(e)                       # Grund und «gedrückt» aus dem Stylesheet
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = theme.COLORS.get("checked_text" if self.isChecked() else "text", "#202020")
        p.setPen(QPen(QColor(color), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.translate(self.width() / 2, self.height() / 2)
        path = QPainterPath()
        if self.kind == 1:
            path.moveTo(-5, -8)
            path.lineTo(5, -8)
            path.lineTo(5, 8)
            path.lineTo(0, 3.5)
            path.lineTo(-5, 8)
            path.closeSubpath()
        else:
            path.addRoundedRect(QRectF(-8, -7, 16, 11), 3, 3)
            path.moveTo(-3.5, 4)
            path.lineTo(-5, 8)
            path.lineTo(1, 4)
        p.drawPath(path)


class PillScroll(QScrollBar):
    """Schmaler Rollbalken über dem rechten Rand der Seiten-Box: er nimmt den Kacheln keinen Platz weg."""

    def __init__(self, parent, area):
        super().__init__(Qt.Vertical, parent)
        self.src = area.verticalScrollBar()
        area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollBar:vertical { background: transparent; width: 5px; margin: 0; }"
                           "QScrollBar::handle { border-radius: 2px; }")
        self.src.rangeChanged.connect(self.follow)
        self.src.valueChanged.connect(self.setValue)
        self.valueChanged.connect(self.src.setValue)
        self.follow()

    def follow(self, *_):
        self.setRange(self.src.minimum(), self.src.maximum())
        self.setPageStep(self.src.pageStep())
        self.setSingleStep(self.src.singleStep())
        self.setValue(self.src.value())
        self.setVisible(self.src.maximum() > self.src.minimum())


class ThumbDelegate(QStyledItemDelegate):
    """Zeichnet die Seiten-Miniatur; die Auswahl umrahmt nur die Seite, nicht die ganze Zeile."""
    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def paint(self, p, opt, index):
        icon = index.data(Qt.DecorationRole)
        r = opt.rect
        w, h = self.view.tw, (index.data(THUMB_H_ROLE) or self.view.tw) + 20
        x = r.x() + (r.width() - w) // 2
        box = QRect(x - 6, r.y() + 2, w + 12, h + 10)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if opt.state & QStyle.State_Selected:
            p.setBrush(self.view.sel_color)
            p.setPen(QPen(self.view.sel_border, 1))
            p.drawRoundedRect(box.adjusted(0, 0, -1, -1), 6, 6)
        elif opt.state & QStyle.State_MouseOver:
            p.setBrush(self.view.hover_color)
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(box, 6, 6)
        if isinstance(icon, QIcon):
            icon.paint(p, QRect(x, r.y() + 7, w, h))
        p.restore()


class ThumbList(QListWidget):
    orderChanged = Signal()
    filesDropped = Signal(list, int)
    MARGIN = 18                        # Rand links und rechts neben der Vorschau
    night = False                      # Seiten dunkel: auch der Platzhalter ist dunkel (kein weisses Aufblitzen)
    widthChanged = Signal()

    def __init__(self):
        super().__init__()
        self.tw = 118                  # aktuelle Vorschaubreite (aus der Breite der Leiste berechnet)
        self.setViewMode(QListWidget.ListMode)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setSpacing(3)
        self.setSelectionMode(QListWidget.ExtendedSelection)
        self.setDragDropMode(QListWidget.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.number_color = QColor("#444")
        self.sel_color = QColor("#cfe0ff")
        self.sel_border = QColor("#4a7cdc")
        self.hover_color = QColor("#e8eefc")
        self.setItemDelegate(ThumbDelegate(self))

    def scrollContentsBy(self, dx, dy):
        """Beim Scrollen die ganze Fläche neu zeichnen: sonst bleibt der Auswahlrahmen einer Kachel unten abgeschnitten
        (Qt verschiebt nur das alte Bild und zeichnet bloss den neu sichtbaren Streifen)."""
        super().scrollContentsBy(dx, dy)
        self.viewport().update()

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        self.viewport().update()       # ganze Kachel neu zeichnen: kein Rest der Markierung zwischen zwei Seiten

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.viewport().update()

    def selectionChanged(self, selected, deselected):
        super().selectionChanged(selected, deselected)
        self.viewport().update()

    def width_for_list(self):
        sb = self.style().pixelMetric(QStyle.PM_ScrollBarExtent)
        return thumb_clamp(self.width() - sb - 2 * self.MARGIN)     # unabhängig davon, ob der Rollbalken da ist

    def size_item(self, it, aspect):
        h = thumb_height(self.tw, aspect)
        it.setData(THUMB_H_ROLE, h)
        it.setSizeHint(QSize(self.tw + 14, h + 36))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.width_for_list() != self.tw:
            self.tw = self.width_for_list()
            self.widthChanged.emit()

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

    def make_icon(self, img, number, aspect=1.414):
        W, H = self.tw, thumb_height(self.tw, aspect)
        dpr = max(1.0, self.devicePixelRatioF())
        pm = QPixmap(int(W * dpr), int((H + 20) * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if img is not None:
            s = img.size().scaled(W - 4, max(4, H - 4), Qt.KeepAspectRatio)
            x, y = (W - s.width()) // 2, (H - s.height()) // 2
            p.fillRect(x + 2, y + 2, s.width(), s.height(), QColor(0, 0, 0, 60))
            p.drawImage(QRect(x, y, s.width(), s.height()), img)
            p.setPen(QPen(QColor("#9aa0a6"), 1))
            p.drawRect(x, y, s.width() - 1, s.height() - 1)
        else:
            p.fillRect(2, 2, W - 4, max(4, H - 4), QColor("#1e1e1e" if self.night else "#f7f7f7"))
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
# Oberflächen-Designs (ab 2.2): Hilfsklassen
# --------------------------------------------------------------------------
def split_icon_text(text):
    """«✋ Lesen» -> ('✋', 'Lesen'); «＋» -> ('＋', ''); «Verkleinern» -> ('V', 'Verkleinern')."""
    text = (text or "").replace("&&", "&").strip()
    head, _, rest = text.partition(" ")
    if rest and len(head) <= 2:
        return head, rest.strip()
    if len(text) <= 2:
        return text, ""
    return text[:1].upper(), text


def glyph_icon(glyph, color, size=24, key=None, key_color=None):
    """Zeichnet ein Zeichen (und optional einen kleinen Tastenbuchstaben) als Symbol – ohne Bilddatei."""
    pm = QPixmap(size + (6 if key else 0), size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.TextAntialiasing)
    f = QFont()
    f.setPixelSize(int(size * 0.72))
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(0, 0, size, size, Qt.AlignCenter, glyph)
    if key:
        f2 = QFont()
        f2.setPixelSize(9)
        p.setFont(f2)
        p.setPen(QColor(key_color or color))
        p.drawText(size - 2, 2, 10, size, Qt.AlignRight | Qt.AlignBottom, key)
    p.end()
    return QIcon(pm)


class ActionButton(QToolButton):
    """Schaltfläche, die einer QAction folgt (Text, Zustand, Häkchen) und sie beim Klick auslöst.
    mode: 'under' = Symbol über Text, 'text' = nur Text, 'icon' = nur Symbol. icon: Name aus theme.ICONS.
    menu: Werkzeuge zur Auswahl (Pfeil rechts); die zuletzt gewählte ersetzt die Schaltfläche."""

    def __init__(self, action, mode, color, label=None, key=None, size=24, name=None, icon=None, menu=None,
                 checked_color=None, parent=None):
        super().__init__(parent)
        self._a, self._mode, self._label, self._color = action, mode, label, color
        self._ccolor = checked_color or color
        self._key, self._size, self._icon, self._menu = key, size, icon, menu
        if name:
            self.setObjectName(name)
        self.setCheckable(action.isCheckable())
        self.setToolButtonStyle({"under": Qt.ToolButtonTextUnderIcon, "text": Qt.ToolButtonTextOnly,
                                 "icon": Qt.ToolButtonIconOnly}[mode])
        self.setIconSize(QSize(size, size))
        self.setFocusPolicy(Qt.NoFocus)
        self.clicked.connect(lambda _=False: self._a.trigger())
        if menu is not None:
            self.setMenu(menu)
            self.setPopupMode(QToolButton.MenuButtonPopup)
            for m in menu.actions():
                m.changed.connect(self._sync)
        action.changed.connect(self._sync)
        self._sync()

    def _make_icon(self, glyph):
        ic = QIcon()
        for col, state in ((self._color, QIcon.Off), (self._ccolor, QIcon.On)):
            if self._icon:
                pm = svg_icon(self._icon, col, self._size).pixmap(self._size, self._size)
            else:
                pm = glyph_icon(glyph, col, self._size).pixmap(self._size, self._size)
            ic.addPixmap(pm, QIcon.Normal, state)
        return ic

    def _sync(self):
        a = self._a
        if self._menu is not None:                  # die zuletzt gewählte Auswahl zeigen
            for m in self._menu.actions():
                if m.isChecked():
                    a = m
                    break
        glyph, label = split_icon_text(a.iconText())
        if self._key is not None:                   # Knopf mit Tastenbuchstabe: nur einzelne Tasten anzeigen
            seq = self._a.shortcut().toString()
            self._key = seq if len(seq) == 1 else ""
            self.update()
        self.setEnabled(self._a.isEnabled())
        self.setToolTip(a.toolTip())
        if self._a.isCheckable():
            self.setChecked(a.isChecked())
        if self._mode == "text":
            self.setText(a.iconText() if self._label is None else self._label)
        else:
            self.setText(self._label if self._label is not None else label)
            self.setIcon(self._make_icon(glyph))
        if a is not self._a:
            self.clicked.disconnect()
            self.clicked.connect(lambda _=False, x=a: x.trigger())
        elif self._menu is not None:
            self.clicked.disconnect()
            self.clicked.connect(lambda _=False: self._a.trigger())

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self._key:
            p = QPainter(self)
            f = QFont(self.font())
            f.setPixelSize(11)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(self._ccolor if self.isChecked() else self._color))
            p.drawText(self.rect().adjusted(0, 0, -5, -3), Qt.AlignRight | Qt.AlignBottom, self._key)
            p.end()


tr_text = theme.tr
CMD_COMPACT_BELOW = 1000


class MoreButton(QToolButton):
    """Knopf «⋯» mit drei deutlichen, dunklen Punkten (die Schrift-Auslassungspunkte sind zu klein und blass)."""

    def __init__(self, color, height=30):
        super().__init__()
        self._dot = QColor(color)
        self.setText("")
        self.setFixedSize(46, height)
        self.setFocusPolicy(Qt.NoFocus)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setMenu(QMenu(self))
        self.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0px; }")

    def paintEvent(self, ev):
        super().paintEvent(ev)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self._dot)
        r, gap = 2.6, 5.0
        cx, cy = self.width() / 2.0, self.height() / 2.0
        for k in (-1, 0, 1):
            p.drawEllipse(QPointF(cx + k * (2 * r + gap), cy), r, r)


class ToolStrip(QWidget):
    """Werkzeugzeile der Designs «Klassisch» / «Zwei Werkzeugleisten oben»: füllt die Werkzeugleiste; was nicht mehr hineinpasst,
    wandert (von hinten) in das gut sichtbare Menü «⋯» am rechten Ende. Das aktive (angehakte) Werkzeug bleibt immer sichtbar."""

    def __init__(self, text_color, line_color):
        super().__init__()
        self._line = line_color
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMinimumWidth(60)                                   # die Leiste darf schmal werden, nichts ist festgeklemmt
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(3)
        self.items = []                                            # (Widget, Art: «btn» | «menu» | «sep»)
        self.more = MoreButton(text_color, 27)                     # die Leiste wird durch «⋯» nicht höher
        self.more.setObjectName("moreBtn")
        self.more.setToolTip("Weitere Werkzeuge")
        self.more.hide()
        self._busy = False

    def _finish(self):
        self.lay.addStretch(1)
        self.lay.addWidget(self.more)

    def add(self, widget, kind="btn"):
        self.lay.addWidget(widget)
        self.items.append((widget, kind))
        return widget

    def sep(self):
        s = QWidget()                                              # wie die Trennlinie der Werkzeugleiste: 1 px, 4 px Rand
        s.setFixedWidth(9)
        sl = QHBoxLayout(s)
        sl.setContentsMargins(4, 4, 4, 4)
        line = QFrame()
        line.setFixedWidth(1)
        line.setStyleSheet("background: %s; border: none;" % self._line)
        sl.addWidget(line)
        return self.add(s, "sep")

    @staticmethod
    def _label(w):
        return (w.text() or "").replace("&", "") or (w.defaultAction().text().replace("&", "") if w.defaultAction() else "")

    def fit(self):
        if self._busy:
            return
        self._busy = True
        try:
            for w, _ in self.items:
                w.setVisible(True)
            self.more.setVisible(False)
            sp = self.lay.spacing()

            def need():
                ws = [w.sizeHint().width() for w, _ in self.items if not w.isHidden()]
                if not self.more.isHidden():
                    ws.append(self.more.sizeHint().width())
                return sum(ws) + sp * max(0, len(ws) - 1)
            if need() <= self.width() or self.width() <= 0:
                self._tidy()
                return
            self.more.setVisible(True)
            hidden = []
            for w, kind in reversed(self.items):
                if need() <= self.width():
                    break
                if kind == "sep" or (isinstance(w, ActionButton) and w.isChecked()):
                    continue
                w.setVisible(False)
                hidden.append((w, kind))
            self._tidy()
            menu = self.more.menu()
            menu.clear()
            order = {id(w): n for n, (w, _) in enumerate(self.items)}
            for w, kind in sorted(hidden, key=lambda x: order[id(x[0])]):
                if isinstance(w, ActionButton):
                    menu.addAction(w._a)
                elif w.menu() is not None:
                    menu.addMenu(w.menu()).setText(self._label(w))
                else:
                    menu.addAction(self._label(w)).triggered.connect(w.click)
            if not hidden:
                self.more.setVisible(False)
        finally:
            self._busy = False

    def _tidy(self):
        """Keine Trennlinie am Anfang, am Ende oder doppelt."""
        prev_sep = True
        vis = [(w, k) for w, k in self.items if not w.isHidden()]
        for i, (w, k) in enumerate(vis):
            if k == "sep":
                last = all(kk == "sep" for _, kk in vis[i:])
                if prev_sep or last:
                    w.setVisible(False)
                    continue
            prev_sep = k == "sep"

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()


class ElidedLabel(QLabel):
    """Beschriftung, die zu langen Text mit «…» kürzt (nie ohne Zeichen abgeschnitten); der volle Text steht im Tooltip."""

    def __init__(self, text=""):
        super().__init__("")
        self._full = ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text):
        super().setText(text)
        self._full = super().text()
        self._elide()

    def fullText(self):
        return self._full

    def _elide(self):
        w = max(0, self.width() - 1)
        shown = self.fontMetrics().elidedText(self._full, Qt.ElideRight, w) if w else self._full
        if shown != super().text():
            super().setText(shown)
        self.setToolTip(self._full if shown != self._full else "")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()


class ElidedStatusBar(QStatusBar):
    """Statusleiste, deren Hinweistext links gekürzt («…») wird, statt unter die Anzeigen rechts (Modus, Datei, Seite,
    Zoom) zu laufen. Die ständigen Anzeigen rechts behalten immer ihren Platz."""

    def __init__(self):
        super().__init__()
        self._full = ""
        self._msg = ElidedLabel("")                      # kürzt immer selbst, auch wenn sich die Breite ohne Fensteränderung ändert
        self._msg.setMinimumWidth(0)
        self.addWidget(self._msg, 1)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.clearMessage)

    def showMessage(self, text, timeout=0):
        self._full = keymap.fix(theme.tr(text))
        self._timer.stop()
        if timeout > 0:
            self._timer.start(timeout)
        self._show_elided()

    def clearMessage(self):
        self._full = ""
        self._show_elided()

    def currentMessage(self):
        return self._full

    def _show_elided(self):
        self._msg.setText(self._full)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._show_elided()


class CmdOpen(QFrame):
    """Aufgeklapptes Befehls-/Suchfeld: liegt als Kindwidget (kein Fenster) über der Kopfzeile am Platz des Feldes,
    rechtsbündig mit ihm; die Fensterbreite ändert sich dadurch nie. Rahmen rundum geschlossen, «Esc» mit 14 px Rand."""
    W_OPEN = 360

    def __init__(self, win):
        super().__init__(win)
        self.setObjectName("cmdField")
        self.setFixedHeight(34)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(11, 0, 14, 0)
        lay.setSpacing(8)
        self.icon = QLabel()
        self.icon.setFixedWidth(18)
        self.icon.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.icon)
        self.edit = QLineEdit()
        self.edit.setClearButtonEnabled(False)
        lay.addWidget(self.edit, 1)
        self.hint = QLabel("Esc")
        lay.addWidget(self.hint)
        self.hide()


class CmdField(QFrame):
    """Such-/Befehlsfeld in der Kopfzeile (Pille): Lupe · «Suchen / Befehl» · «Strg+K». Stufe 1 volle Breite, Stufe 2
    schmaler, Stufe 3 nur die runde Lupe. Klick, Strg+F oder Strg+K klappt es als Überlagerung auf (CmdOpen); die
    Vorschläge erscheinen direkt darunter (kein eigenes Fenster)."""
    W_FULL, W_MERGED, W_COMPACT = 360, 260, 34
    W_NORMAL = W_FULL                                       # (frühere Bezeichnung)

    def __init__(self, win):
        super().__init__()
        self.setObjectName("cmdField")
        self.win = win
        self.compact = False                  # Stufe 3: nur die Lupe
        self.wc = 34                          # Höhe = Breite der Lupe (Pillen-Designs: 36)
        self._hidden = []                     # unter dem offenen Feld ausgeblendete Elemente
        self.combined = True                  # Dokumentsuche und Befehle immer im selben Feld
        self.stage = 1
        self.mode = "cmd"                     # «cmd» (Strg+K) oder «doc» (Strg+F)
        self.active = False
        self.setFixedHeight(34)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(11, 0, 14, 0)
        lay.setSpacing(8)
        self.icon = QLabel()
        self.icon.setFixedWidth(18)
        self.icon.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.icon)
        self.ph = QLabel("Suchen / Befehl")
        lay.addWidget(self.ph, 1)
        self.hint = QLabel(keymap.text("app.command"))
        lay.addWidget(self.hint)
        self.ov = CmdOpen(win)
        self.edit = self.ov.edit
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(self._text_changed)
        self.restyle()
        self._apply()

    def restyle(self):
        col = theme.COLORS.get("muted", "#666666")
        self.icon.setPixmap(svg_icon("search", col, 18).pixmap(18, 18))
        self.ov.icon.setPixmap(svg_icon("search", col, 18).pixmap(18, 18))

    def set_height(self, hh):
        """Höhe aller Teile des Feldes (Lupe = hh × hh); Standard 34, Pillen-Designs 36."""
        if hh != self.wc:
            self.wc = hh
            self.setFixedHeight(hh)
            self.ov.setFixedHeight(hh)
            self._apply()

    def set_stage(self, stage):
        """Stufe 1 (voll) · 2 (mittel, mindestens 260 px) · 3 (runde Lupe)."""
        if (stage, stage == 3) != (self.stage, self.compact):
            self.stage, self.compact = stage, stage == 3
            self._apply()

    def _apply(self):
        self.setFixedWidth(self.wc if self.compact else (self.W_MERGED if self.stage == 2 else self.W_FULL))
        small = self.compact
        self.ph.setVisible(not small)
        self.hint.setVisible(not small)
        lay = self.layout()
        lay.setContentsMargins(0 if small else 11, 0, 0 if small else 14, 0)
        lay.setSpacing(0 if small else 8)
        self.icon.setFixedWidth(self.wc - 2 if small else 18)       # Lupe genau mittig im runden Knopf (Höhe − 2 × 1 px Rand)
        self.ph.setText(tr_text("Suchen / Befehl"))
        self.relabel()
        self.ov.hint.setText(tr_text("Esc"))
        self.edit.setPlaceholderText(tr_text("Im Dokument suchen …" if self.mode == "doc" else "Befehl eingeben …"))

    def relabel(self):
        self.hint.setText(keymap.text("app.command"))
        keys = " / ".join(k for k in (keymap.text("edit.find"), keymap.text("app.command")) if k)
        self.setToolTip(tr_text("Im Dokument suchen und Befehle") + (" (%s)" % keys if keys else ""))

    def _text_changed(self, text):
        if self.active:
            self.win.palette_popup().fill(text)

    def _cover(self):
        """Das Element, das das offene Feld verdeckt: in den Pillen-Designs die Pille (mit Rand) um das Feld."""
        c = self.parentWidget()
        while c is not None and c is not self.win:
            if c.property("head") == "true":
                return c
            c = c.parentWidget()
        return self

    def reposition(self):
        """Offenes Feld an Ort und Stelle: gleiche Zeile, gleiche Höhe, gleiche rechte Kante wie das geschlossene
        Feld bzw. die Lupe (in den Pillen-Designs deckt es die ganze Pille ab), 360 px breit, wächst nach links."""
        w = self.win
        cov = self._cover()
        pos = cov.mapTo(w, QPoint(0, 0))
        width = min(max(CmdOpen.W_OPEN, cov.width()), max(200, w.width() - 16))
        right = min(pos.x() + cov.width(), w.width() - 8)
        self.ov.setFixedHeight(cov.height())
        self.ov.setFixedWidth(width)
        self.ov.move(max(8, right - width), pos.y())
        self.ov.raise_()
        self._hide_under(cov)

    def _restore_hidden(self):
        for wd, retain in self._hidden:
            try:
                if retain is None:                       # unsichtbar gemacht über Deckkraft 0 (Werkzeugleisten)
                    wd.setGraphicsEffect(None)
                else:
                    sp = wd.sizePolicy(); sp.setRetainSizeWhenHidden(retain); wd.setSizePolicy(sp)
                    wd.setVisible(True)
            except RuntimeError:                         # Element wurde beim Oberflächenwechsel gelöscht
                pass
        self._hidden = []

    def _hide_under(self, cov):
        """Elemente der Kopfzeile unter dem offenen Feld ausblenden (ihr Platz bleibt reserviert)."""
        self._restore_hidden()
        w = self.win
        r = self.ov.geometry()
        kinds = (QToolButton, QSpinBox, QLabel, QLineEdit)
        found = []
        for wd in w.findChildren(QWidget):
            if wd is self.ov or not wd.isVisible() or wd.isWindow():
                continue
            if wd is cov or wd is self or cov.isAncestorOf(wd) or self.ov.isAncestorOf(wd) or wd.isAncestorOf(self.ov):
                continue
            if wd.objectName() in ("cmdResults", "suggest") or w._palette.isAncestorOf(wd) or wd is w._palette:
                continue
            if not (isinstance(wd, kinds) or wd.objectName() == "lightPill"):
                continue
            g = QRect(wd.mapTo(w, QPoint(0, 0)), wd.size())
            if g.intersects(r) and g.top() < r.bottom() and g.bottom() > r.top() and wd.height() < 80:
                found.append(wd)
        for wd in found:                                 # Kinder eines schon ausgeblendeten Elements nicht doppelt
            if any(o is not wd and o.isAncestorOf(wd) for o in found):
                continue
            if wd.graphicsEffect() is None:              # layout-neutral (auch in Werkzeugleisten, die Knöpfe selbst zeigen)
                fx = QGraphicsOpacityEffect(wd)
                fx.setOpacity(0.0)
                wd.setGraphicsEffect(fx)
                self._hidden.append((wd, None))
            else:                                        # Pillen mit Schatten: ausblenden, Platz bleibt reserviert
                sp = wd.sizePolicy()
                self._hidden.append((wd, sp.retainSizeWhenHidden()))
                sp.setRetainSizeWhenHidden(True)
                wd.setSizePolicy(sp)
                wd.setVisible(False)

    def activate(self, mode="cmd"):
        self.mode = mode
        self._apply()
        pal = self.win.palette_popup()
        if not self.active:
            self.active = True
            pal.refresh()
            self.ov.show()
        self.reposition()
        self.edit.setFocus()
        pal.fill(self.edit.text())

    def deactivate(self, to_view=True):
        """Suche schliessen. Der Fokus geht zur Dokumentansicht (nicht ins nächste Feld, z. B. die Linienstärke) –
        ausser der Benutzer hat selbst in ein anderes Feld geklickt (to_view=False)."""
        if not self.active:
            return
        had_focus = self.edit.hasFocus()
        self.active = False
        self._restore_hidden()
        self.win.palette_popup().hide()
        self.ov.hide()
        self.edit.clear()
        self.edit.clearFocus()
        self._apply()
        if to_view and had_focus:
            self.win.view.setFocus()

    def mousePressEvent(self, e):
        self.activate(self.mode if self.mode == "doc" else "cmd")

    def eventFilter(self, obj, ev):
        if obj is self.edit:
            t = ev.type()
            if t == QEvent.FocusOut and self.active:
                self.deactivate(to_view=False)             # der Fokus ist schon woanders (Klick, Tab)
            elif t == QEvent.KeyPress and self.active:
                k = ev.key()
                pal = self.win.palette_popup()
                if k == Qt.Key_Escape:
                    self.deactivate()
                    self.win.view.setFocus()
                    return True
                if k in (Qt.Key_Down, Qt.Key_Up):
                    pal.step(1 if k == Qt.Key_Down else -1)
                    return True
                if k in (Qt.Key_Return, Qt.Key_Enter):
                    pal.run()
                    return True
        return super().eventFilter(obj, ev)


class CommandPalette(QFrame):
    """Vorschlagsliste der Befehlssuche (Strg+K): ein Kindwidget des Hauptfensters direkt unter dem Befehlsfeld,
    kein eigenes Fenster. Durchsucht alle Menübefehle und Werkzeuge."""

    def __init__(self, win):
        super().__init__(win)
        self.setObjectName("cmdResults")
        self.win = win
        self.field = win.cmd_field
        self.edit = self.field.edit
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.list = QListWidget()
        self.list.setObjectName("suggest")
        self.list.setFocusPolicy(Qt.NoFocus)             # Eingabe bleibt im Befehlsfeld
        self.list.setItemDelegate(theme.SuggestDelegate(self.list, sync=lambda: (self.edit.font(), self.field.ov.height())))
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.itemClicked.connect(lambda *_: self.run())
        lay.addWidget(self.list)
        self.cmds = []
        self._hits, self._hits_term = [], None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._load_hits)
        self.hide()

    def refresh(self):
        self._hits, self._hits_term = [], None
        self.cmds = self._collect()

    def _collect(self):
        out, seen = [], set()

        def walk(menu, path):
            for a in menu.actions():
                if a.isSeparator():
                    continue
                name = a.text().replace("&&", "\0").replace("&", "").replace("\0", "&")
                if a.menu():
                    walk(a.menu(), path + [name])
                elif id(a) not in seen and name:
                    seen.add(id(a))
                    out.append((("%s › %s" % (path[-1], name)) if path else name, a))
        walk(self.win.menuBar(), [])
        for a in self.win.tool_actions.values():
            if id(a) not in seen:
                seen.add(id(a))
                out.append((a.text().replace("&&", "&"), a))
        return out

    def fill(self, text):
        if not self.cmds:
            self.refresh()
        terms = text.lower().split()
        combined = self.field.combined and bool(text.strip())
        self.list.clear()
        cmd_rows = []
        for name, a in sorted(self.cmds, key=lambda c: not c[1].isEnabled()):   # aktivierbare zuerst
            if all(t in name.lower() for t in terms):
                if combined and len(cmd_rows) >= 5:
                    break
                sc = a.shortcut().toString(QKeySequence.NativeText)
                cat, sep, title = name.partition(" › ")
                if not sep:
                    cat, title = tr_text("Werkzeuge"), name
                it = QListWidgetItem("%s%s" % (name, ("      " + sc) if sc else ""))
                it.setData(Qt.UserRole, id(a))
                it.setData(Qt.UserRole + 1, title)
                it.setData(Qt.UserRole + 2, cat)
                it.setData(Qt.UserRole + 3, sc)
                it.setToolTip(("%s  ·  %s" % (title, cat)) + (("   " + sc) if sc else ""))
                it.setFlags(it.flags() if a.isEnabled() else it.flags() & ~Qt.ItemIsEnabled)
                cmd_rows.append(it)
        doc_rows = []
        if combined:
            term = text.strip()
            if not self.win.doc:
                doc_rows.append(self._note_item(tr_text("Kein Dokument")))
            elif self._hits_term == term:
                if self._hits:
                    for k, (pno, rect) in enumerate(self._hits):
                        it = QListWidgetItem("%s %d" % (tr_text("Seite"), pno + 1))
                        it.setData(Qt.UserRole + 1, "%s %d" % (tr_text("Seite"), pno + 1))
                        it.setData(Qt.UserRole + 2, "%s %d" % (tr_text("Treffer"), k + 1))
                        it.setData(Qt.UserRole + 5, (pno, rect))
                        doc_rows.append(it)
                else:
                    doc_rows.append(self._note_item(tr_text("Keine Treffer")))
            else:
                doc_rows.append(self._note_item(tr_text("Suche läuft …")))
                self._timer.start(250)
        groups = [(tr_text("Befehle"), cmd_rows), (tr_text("Im Dokument"), doc_rows)]
        if self.field.mode == "doc":                    # Strg+F: Textfunde zuerst
            groups.reverse()
        for label, rows in groups:
            if combined and rows:
                self._header(label)
            for it in rows:
                self.list.addItem(it)
        self._select(0, 1)
        self.place()

    def _note_item(self, label):
        it = QListWidgetItem(label)
        it.setData(Qt.UserRole + 1, label)
        it.setData(Qt.UserRole + 2, "")
        it.setFlags(Qt.NoItemFlags)
        return it

    def _header(self, label):
        it = QListWidgetItem(label)
        it.setData(Qt.UserRole + 4, "h")
        it.setData(Qt.UserRole + 1, label)
        it.setFlags(Qt.NoItemFlags)
        self.list.addItem(it)

    def _note(self, label):
        it = QListWidgetItem(label)
        it.setData(Qt.UserRole + 1, label)
        it.setData(Qt.UserRole + 2, "")
        it.setFlags(Qt.NoItemFlags)
        self.list.addItem(it)

    def _load_hits(self):
        """Textfunde im Dokument (nur im gemeinsamen Feld, leicht verzögert; nutzt die normale Dokumentsuche)."""
        term = self.edit.text().strip()
        if not self.field.active or not term or not self.win.doc:
            return
        self.win.search_edit.setText(term)
        self.win.run_search()
        self._hits = list(self.win.search_hits[:8])
        self._hits_term = term
        self.fill(self.edit.text())

    def place(self):
        """Direkt unter dem Befehlsfeld, rechtsbündig; verdeckt nur die Arbeitsfläche, nie die Werkzeugleisten."""
        n = self.list.count()
        if not n or not self.field.active:
            self.hide()
            return
        hh, rows = 0, 0                               # bis zu 8 Zeilen (plus Gruppenköpfe) ohne angeschnittene Zeile
        for i in range(n):
            head = self.list.item(i).data(Qt.UserRole + 4) == "h"
            if not head and rows >= 8:
                break
            hh += self.list.sizeHintForRow(i)
            rows += 0 if head else 1
        hh += 4
        w = self.win
        ov = self.field.ov
        f = self.field
        top = ov.y() + ov.height() + 4                # direkt aus dem Feld ausgeklappt (darf den Kopfzeilenrand überdecken)
        width = ov.width()
        x = ov.x()
        self.list.setFixedHeight(hh)
        self.setGeometry(x, top, width, hh + 12)
        self.show()
        self.raise_()

    def _select(self, row, step):
        """Wählt die nächste aktivierbare Zeile ab row (in Richtung step); deaktivierte Befehle werden übersprungen."""
        n = self.list.count()
        while 0 <= row < n:
            it = self.list.item(row)
            if it.flags() & Qt.ItemIsEnabled:
                self.list.setCurrentRow(row, QItemSelectionModel.ClearAndSelect)
                it.setSelected(True)
                self.list.scrollToItem(it)
                return
            row += step

    def step(self, d):
        self._select(self.list.currentRow() + d, d)

    def run(self):
        it = self.list.currentItem()
        if it is None:
            return
        hit = it.data(Qt.UserRole + 5)
        aid = it.data(Qt.UserRole)
        a = next((x for _, x in self.cmds if id(x) == aid), None)
        self.close()
        if hit is not None:
            self.win.search_idx = next((k for k, h in enumerate(self.win.search_hits)
                                        if h[0] == hit[0] and h[1] == hit[1]), 0)
            self.win.view.goto_page(hit[0], hit[1])
            self.win.redraw_search_hits()
        elif a is not None and a.isEnabled():
            QTimer.singleShot(0, a.trigger)

    def close(self):
        self.field.deactivate()
        self.hide()
        return True


# --------------------------------------------------------------------------
# Hauptfenster
# --------------------------------------------------------------------------
class MainWindow(QMainWindow):
    MAX_UNDO = 30
    _PILL_GAP_ADJ = 0                 # Feinabgleich (Pixel) der Kopfzeilen-Abstände in den Pillen-Designs
    CAP_TO_SCREEN = True              # Mindestbreite nie über der Bildschirmbreite (Tests mit kleinem Testbildschirm: False)

    def __init__(self):
        super().__init__()
        self.setStatusBar(ElidedStatusBar())
        self.settings = QSettings(ORG, APP_NAME)
        self.doc = None
        self.path = None
        self.modified = False
        self.checkpoint = b""                 # letzter bestätigter Stand (PDF-Bytes vom Dienst, nur gespeichert)
        self.open_password = None
        self.undo_stack, self.redo_stack = [], []
        self.page_info_cache, self.chars_cache = {}, {}
        self.mark_color = _setting_color(self.settings, "mark_color", MARK_COLORS[0][1])
        self.pen_color = _setting_color(self.settings, "pen_color", PEN_COLORS[0][1])
        self.pen_width = _setting_float(self.settings, "pen_width", 2.0, 1, 40)
        self.hl_width = _setting_float(self.settings, "hl_width", 14.0, 1, 40)      # Leuchtstift-Breite
        self.last_font = None
        self.last_box = {}
        self.last_text_size = 12.0          # 2.0.2: für die Direkteingabe (zuletzt im Textdialog gewählt)
        self.last_text_color = (0.0, 0.0, 0.0)
        self.inline_edit = None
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
        # Dunkle Seiten folgen dem Farbmodus; Schalter «im dunklen Modus abdunkeln» (Standard EIN). Der frühere Wert
        # «night_pages» wird bewusst nicht übernommen.
        self.dark_pages = str(self.settings.value("dark_pages", "true")).lower() != "false"
        self.night_pages = False                    # Wirkung: Schalter UND dunkler Farbmodus (apply_theme)
        self.redact_hint_shown = False
        self._thumb_queue = []
        self._comments_dirty = True
        self.colors = {}
        self._sanitized = False
        self._accepted_unchecked = set()
        self._accepted_residue = set()
        self._overwrite_confirmed = False
        self._final_check = None
        self.svc = self._make_service()       # isolierter PDF-Dienst (startet beim ersten Dokument)

        self.setWindowIcon(app_icon())
        self.resize(1320, 880)
        self._fit_done = False
        self.setAcceptDrops(True)

        self.view = PdfView(self)
        self._build_sidebar()
        split = QSplitter()
        split.addWidget(self.sidebar)
        right = QWidget()
        outer = QHBoxLayout(right)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.sidebar_strip = QToolButton()           # schmaler Streifen zum Wiederausklappen
        self.sidebar_strip.setObjectName("sideStrip")
        self.sidebar_strip.setText("▶")
        self.sidebar_strip.setToolTip(self._kt("Seitenleiste ausklappen (F4)"))
        self.sidebar_strip.setFixedWidth(18)
        self.sidebar_strip.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.sidebar_strip.clicked.connect(lambda: self._toggle_sidebar(True))
        self.sidebar_strip.hide()
        outer.addWidget(self.sidebar_strip)
        col = QWidget()
        self._doc_col = col
        outer.addWidget(col, 1)
        self.props_strip = QToolButton()             # Pfeil zum Ausklappen der Eigenschaften (Design «sidebar»)
        self.props_strip.setObjectName("sideStrip")
        self.props_strip.setText("◀")
        self.props_strip.setToolTip("Eigenschaften ausklappen")
        self.props_strip.setFixedWidth(18)
        self.props_strip.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.props_strip.clicked.connect(self._expand_props)
        self.props_strip.hide()
        outer.addWidget(self.props_strip)
        self._side_user, self._props_user, self._prefer = True, True, None     # Wunsch des Benutzers (nie automatisch geändert)
        rl = QVBoxLayout(col)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        rl.addWidget(self._build_protect_banner())
        rl.addWidget(self._build_mark_banner())
        rl.addWidget(self.view)
        split.addWidget(right)
        self.right_host = right
        right.installEventFilter(self)
        self._floats = []
        self.props_host = QWidget()                  # Eigenschaften-Bereich (nur Design «sidebar»)
        QVBoxLayout(self.props_host).setContentsMargins(0, 0, 0, 0)
        self.props_host.setMinimumWidth(230)
        self.props_host.setMaximumWidth(320)
        split.addWidget(self.props_host)
        self.props_host.hide()
        split.setStretchFactor(1, 1)
        split.setSizes([int(_setting_float(self.settings, "sidebar_width", SIDEBAR_W, 180, 460)), 1100, 260])
        split.setCollapsible(0, False)              # Seitenleiste lässt sich nicht auf 0 px zuziehen
        split.setHandleWidth(6)
        self.main_split = split
        central = QWidget()
        cv = QVBoxLayout(central)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        self.top_lay = QVBoxLayout()                 # Platz für die Leisten der Designs
        self.top_lay.setSpacing(0)
        self.rail_lay = QHBoxLayout()
        self.rail_lay.setSpacing(0)
        self.bottom_lay = QVBoxLayout()
        self.bottom_lay.setSpacing(0)
        mid = QHBoxLayout()
        mid.setSpacing(0)
        mid.addLayout(self.rail_lay)
        mid.addWidget(split, 1)
        cv.addLayout(self.top_lay)
        cv.addLayout(mid, 1)
        cv.addLayout(self.bottom_lay)
        self.setCentralWidget(central)
        self._chrome_tbs, self._chrome_widgets, self._chrome_sb, self.cw = [], [], [], {}
        self.design = theme.design_from_setting(self.settings)
        if str(self.settings.value("design", "")) == "lime_dark":      # frühere Fassung: «Limette dunkel»
            self.settings.setValue("theme", "dark")
        self.theme_mode = "system"

        self._thumb_timer = QTimer(self)
        self._thumb_timer.timeout.connect(self._render_next_thumb)
        self.thumb_imgs = {}                       # Seite -> Vorschaubild (für Liste und Kacheln, nur sichtbare/nahe)
        self._thumb_later = QTimer(self)           # nach Ziehen oder Blättern in der Leiste: passend neu erzeugen
        self._thumb_later.setSingleShot(True)
        self._thumb_later.timeout.connect(self._queue_thumbs)
        self._side_viewports = ()
        self._pill_box = str(self.settings.value("pill_box_visible", "true")).lower() != "false"   # F4 in Limette/Rosa
        self._fly_kind = 0                         # 1 = Lesezeichen, 2 = Kommentare (schwebendes Feld)
        self._fly_watch = FlyoutWatch(self)
        self.pill_tw = thumb_clamp(_setting_float(self.settings, "pill_thumb_width", PILL_TW, 1, 10000))
        self.side_width = int(_setting_float(self.settings, "sidebar_width", SIDEBAR_W, 180, 460))

        keymap.load(self.settings)
        self.commands = {}
        self._build_actions()
        if theme.LANG != "de":                    # Knöpfe mit Standardaktion übernehmen deren «iconText»: auch den übersetzen
            from PySide6.QtGui import QAction
            for a in self.findChildren(QAction):
                a.setIconText(theme.tr(a.iconText()))
        self._make_widgets()
        self._build_menu()
        if str(self.settings.value("sidebar_visible", "true")).lower() == "false":   # Seitenleiste wie in der letzten Sitzung
            self.sidebar.setVisible(False)
            self.sidebar_strip.setVisible(True)
            self.a_sidebar.setChecked(False)
            self._side_user = False
        self.thumbs.widthChanged.connect(self._thumbs_resized)
        self.thumbs.verticalScrollBar().valueChanged.connect(lambda _: self._thumb_later.start(150))
        self.sidebar.currentChanged.connect(lambda _: self._thumb_later.start(150))
        self.comments.setResizeMode(QListWidget.Adjust)           # mehr Breite = mehr Text je Zeile
        self._side_viewports = (self.thumbs.viewport(), self.bookmarks.viewport(), self.comments.viewport())
        for vp in self._side_viewports:
            vp.installEventFilter(self)
        self.main_split.installEventFilter(self)
        self.main_split.handle(1).installEventFilter(self)
        self.main_split.splitterMoved.connect(self._side_dragged)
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
    def _act(self, text, slot, tip=None, checkable=False, short=None, cmd=None):
        a = QAction(text, self)
        a._tip = tip or text
        a.setToolTip(a._tip)
        if cmd:                                       # Befehl aus keymap.COMMANDS: Kurzbefehl von dort
            self.commands[cmd] = a
            self._set_shortcut(cmd, a)
            self.addAction(a)                         # wirkt auch, wenn die Menüzeile ausgeblendet ist
        a.setCheckable(checkable)
        if short:
            a.setIconText(short)
        if slot:
            if checkable:
                a.triggered.connect(slot)
            else:
                # ab 2.1.0: triggered(bool) NICHT an die Methode weiterreichen. PySide6 übergibt sonst «checked»
                # (False) als ersten Parameter: save_as(suffix=False) brach mit TypeError ab,
                # apply_redaction_marks(confirm=False) übersprang die Sicherheitsabfrage vor dem Schwärzen.
                a.triggered.connect(lambda _checked=False, _slot=slot: _slot())
        return a

    def _build_protect_banner(self):
        """Ab 2.0.2: Hinweisleiste der geschützten Ansicht (PDF unbekannter Herkunft oder mit aktiven Inhalten).
        Bearbeiten ist gesperrt, bis der Benutzer es ausdrücklich freigibt; die Sandbox bleibt immer aktiv."""
        bar = QFrame()
        bar.setObjectName("protectBanner")
        bar.setStyleSheet("#protectBanner { background: #fff4ce; border-bottom: 2px solid #9a6700; }"
                          "#protectBanner QLabel { color: #4d3800; }")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(10, 4, 10, 4)
        self.protect_label = QLabel()
        self.protect_label.setWordWrap(True)
        self.protect_label.setTextFormat(Qt.PlainText)          # Gründe enthalten Bezeichnungen aus der PDF-Prüfung
        lay.addWidget(self.protect_label, 1)
        b = QPushButton("Bearbeitung aktivieren")
        b.setToolTip("Bearbeiten erlauben. Aktive Inhalte werden trotzdem nie ausgeführt, die PDF bleibt im "
                     "isolierten PDF-Dienst.")
        b.clicked.connect(self.enable_editing)
        lay.addWidget(b)
        bar.setVisible(False)
        bar.installEventFilter(self)
        self.protect_banner = bar
        return bar

    def _update_protect_banner(self):
        reasons = getattr(self, "protected", None)
        if not hasattr(self, "protect_banner"):
            return
        self.protect_banner.setVisible(bool(reasons) and self.doc is not None)
        if reasons:
            # hier zusammengesetzt, also auch hier übersetzen (Deutsch: unverändert)
            self.protect_label.setText(
                theme.tr("🛡 GESCHÜTZTE ANSICHT – nur lesen. Bearbeiten ist gesperrt, bis du es ausdrücklich aktivierst. "
                         "Aktive Inhalte, Links und Anhänge werden nie ausgeführt oder geöffnet.\nGrund: ")
                + "; ".join(_tr_reason(r) for r in reasons[:4]))

    def protection_blocks(self, op=None):
        """True (mit Hinweis), wenn die geschützte Ansicht diese Aktion sperrt (alle ändernden Dienst-Operationen)."""
        if not getattr(self, "protected", None) or not self.doc:
            return False
        if op is not None and not pv.blocked(op, protocol.OPS):
            return False
        self.statusBar().showMessage("Geschützte Ansicht: Bearbeiten ist gesperrt. Zum Bearbeiten in der gelben "
                                     "Leiste «Bearbeitung aktivieren» wählen.", 8000)
        if hasattr(self, "protect_banner"):
            self.protect_banner.setVisible(True)
        return True

    def enable_editing(self):
        """Ausdrückliche Freigabe der Bearbeitung (gilt nur für dieses geöffnete Dokument)."""
        self.protected = None
        self._update_protect_banner()
        self._update_enabled()
        self._update_security_state()
        self.statusBar().showMessage("Bearbeitung aktiviert. Die PDF wird weiterhin nur im isolierten PDF-Dienst "
                                     "verarbeitet; aktive Inhalte werden nie ausgeführt.", 8000)

    def toggle_protect_always(self, on):
        self.settings.setValue("protected_always", "true" if on else "false")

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
        self.mark_banner_label.setMinimumWidth(120)
        self.mark_banner_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # Text bricht um, Knöpfe bleiben ganz
        lay.addWidget(self.mark_banner_label, 1)
        b_apply = QPushButton("Endgültig schwärzen…")
        b_apply.setToolTip("Den markierten Inhalt nach Bestätigung dauerhaft aus dem Dokument entfernen "
                           "(Strg+Shift+Q)")
        b_apply.clicked.connect(lambda: self.apply_redaction_marks())
        b_clear = QPushButton("Markierungen entfernen")
        b_clear.clicked.connect(self.clear_redaction_marks)
        lay.addWidget(b_apply)
        lay.addWidget(b_clear)
        bar.setVisible(False)
        bar.installEventFilter(self)                    # Seiten-Box unter den Balken neu setzen
        self.mark_banner = bar
        return bar

    def _build_sidebar(self):
        self.sidebar = QTabWidget()
        self.sidebar.setMinimumWidth(270)           # so breit, dass «Seiten · Lesezeichen · Kommentare» passen
        self.sidebar.setMaximumWidth(460)
        tb = self.sidebar.tabBar()
        tb.setExpanding(False)
        tb.setUsesScrollButtons(True)               # zu schmal: Überlauf-Pfeile statt abgeschnittener Namen
        tb.setElideMode(Qt.ElideNone)
        fold = QToolButton()                        # Seitenleiste einklappen
        fold.setText("◀")
        fold.setToolTip(self._kt("Seitenleiste einklappen (F4)"))
        self.fold_button = fold
        fold.setAutoRaise(True)
        fold.clicked.connect(lambda: self._toggle_sidebar(False))
        self.sidebar.setCornerWidget(fold, Qt.TopRightCorner)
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
        self.bm_box = QWidget()                     # wandert in Limette/Rosa in das schwebende Feld
        lay.addWidget(self.bm_box)
        self._bm_page = w
        lay = QVBoxLayout(self.bm_box)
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
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.comments)
        self._cm_page = w
        self.sidebar.addTab(w, "Kommentare")
        self.sidebar.currentChanged.connect(lambda i: self.refresh_comments() if i == 2 else None)

    def _build_actions(self):
        A = self._act
        # Datei
        self.a_new = A("Neu", self.new_document, "Neues leeres Dokument", cmd="file.new")
        self.a_open = A("Öffnen…", self.open_dialog, "PDF öffnen", short="📂 Öffnen", cmd="file.open")
        self.a_open_new = A("In neuem Fenster öffnen…", self.open_in_new_window,
                            "PDF in einem weiteren Fenster öffnen – das aktuelle bleibt offen", cmd="file.open_new")
        self.a_save = A("Speichern", self.save, short="💾 Speichern", cmd="file.save")
        self.a_saveas = A("Speichern unter…", self.save_as, cmd="file.save_as")
        self.a_compress = A("Verkleinert speichern…", self.save_compressed, cmd="file.compress")
        self.a_protect = A("Mit Passwort schützen…", self.protect_dialog, cmd="file.protect")
        self.a_unprotect = A("Passwortschutz entfernen", self.remove_protection, cmd="file.unprotect")
        self.a_export_img = A("Seiten als Bilder exportieren…", self.export_images, cmd="file.export_images")
        self.a_privacy = A("Datenschutz && gespeicherte Daten…", self.privacy_dialog, cmd="file.privacy")
        self.a_sanitize = A("Dokument bereinigen (versteckte Daten && aktive Inhalte)…", self.sanitize_dialog, cmd="file.sanitize")
        self.a_print = A("Drucken…", self.print_dialog, short="🖨 Drucken", cmd="file.print")
        self.a_undo = A("Rückgängig", self.undo, short="↶", cmd="edit.undo")
        self.a_redo = A("Wiederholen", self.redo, short="↷", cmd="edit.redo")
        self.a_copy = A("Kopieren (Text oder ausgewähltes Textfeld)", self.copy_selection, cmd="edit.copy")
        self.a_paste = A("Einfügen (Textfeld oder Bild)", self.paste_clipboard,
                         "Kopiertes Textfeld bzw. Bild aus der Zwischenablage einfügen", cmd="edit.paste")
        self.a_delete = A("Auswahl löschen", self.delete_pressed, "Ausgewähltes Textfeld/Bild löschen", cmd="edit.delete")
        self.a_front = A("Ganz nach vorne", lambda: self.restack_selected("front"),
                         "Ausgewähltes Objekt vor alles andere legen", cmd="obj.front")
        self.a_forward = A("Eine Ebene nach vorne", lambda: self.restack_selected("forward"), cmd="obj.forward")
        self.a_backward = A("Eine Ebene nach hinten", lambda: self.restack_selected("backward"), cmd="obj.backward")
        self.a_back = A("Hinter den Text (ganz nach hinten)", lambda: self.restack_selected("back"),
                        "Ausgewähltes Objekt hinter den Seitentext legen", cmd="obj.back")
        self.a_zin = A("Vergrössern", lambda: self.view.set_zoom(self.view.zoom * 1.2), short="＋", cmd="view.zoom_in")
        self.a_zout = A("Verkleinern", lambda: self.view.set_zoom(self.view.zoom / 1.2), short="－", cmd="view.zoom_out")
        self.a_fit = A("An Breite anpassen", self.view.fit_width, short="↔", cmd="view.fit_width")
        self.a_fitpage = A("Ganze Seite", self.view.fit_page, short="⤢", cmd="view.fit_page")
        self.a_find = A("Suchen", self._focus_search, cmd="edit.find")
        self.a_mark_hits = A("Alle Suchtreffer markieren", self.mark_all_hits, cmd="edit.mark_hits")
        self.a_redact_hits = A("Alle Suchtreffer schwärzen…", self.redact_all_hits, cmd="redact.hits")
        self.a_apply_marks = A("Markierte Bereiche endgültig schwärzen…", self.apply_redaction_marks, "Markierte Bereiche endgültig schwärzen (Inhalt wird entfernt)",
                               short="⬛ Anwenden", cmd="redact.apply")
        self.a_clear_marks = A("Alle Schwärzungs-Markierungen entfernen", self.clear_redaction_marks, cmd="redact.clear")
        self.addAction(self.a_apply_marks)
        self.a_watermark = A("Wasserzeichen hinzufügen…", self.add_watermark, cmd="insert.watermark")
        self.a_pagenums = A("Seitenzahlen / Kopf- und Fusszeile…", self.add_page_numbers, cmd="insert.page_numbers")
        self.a_night = A("PDF-Seiten im dunklen Modus abdunkeln", None, checkable=True, cmd="view.dark_pages")
        self.a_night.setChecked(self.dark_pages)
        for a in (self.a_find, self.a_copy, self.a_paste, self.a_delete, self.a_front, self.a_forward,
                  self.a_backward, self.a_back):
            self.addAction(a)

        # Seiten
        self.a_blank_after = A("Leere Seite danach einfügen", lambda: self.insert_blank(True),
                               short="➕", cmd="page.blank_after")
        self.a_blank_before = A("Leere Seite davor einfügen", lambda: self.insert_blank(False), cmd="page.blank_before")
        self.a_insert_pdf = A("PDF nach aktueller Seite einfügen…", self.insert_pdf_dialog, cmd="page.insert_pdf")
        self.a_append_pdf = A("PDF anhängen…", lambda: self.insert_pdf_dialog(at_end=True),
                              short="📎", cmd="page.append_pdf")
        self.a_images_pages = A("Bilder als Seiten einfügen…", self.insert_images_as_pages, cmd="page.images")
        self.a_page_up = A("Seite nach oben", lambda: self.move_pages(-1), short="▲", cmd="page.up")
        self.a_page_down = A("Seite nach unten", lambda: self.move_pages(1), short="▼", cmd="page.down")
        self.a_rot_left = A("Links drehen", lambda: self.rotate_pages(-90), short="⟲", cmd="page.rotate_left")
        self.a_rot_right = A("Rechts drehen", lambda: self.rotate_pages(90), short="⟳", cmd="page.rotate_right")
        self.a_dup = A("Seite duplizieren", self.duplicate_pages, cmd="page.duplicate")
        # Seiten löschen nur über Rechtsklick auf die Seite in der Seitenleiste (Schutz vor Versehen)
        self.a_del_page = A("Seite löschen", self.delete_pages, short="🗑",
                            tip="Seite löschen (Rechtsklick auf die Seite im Reiter «Seiten»)", cmd="page.delete")
        self.a_extract = A("Ausgewählte Seiten als neue PDF speichern…", self.extract_pages, cmd="page.extract")
        self.page_actions = [self.a_blank_after, self.a_blank_before, self.a_insert_pdf, self.a_append_pdf,
                             self.a_images_pages, self.a_page_up, self.a_page_down, self.a_rot_left,
                             self.a_rot_right, self.a_dup, self.a_del_page, self.a_extract]
        for a in self.page_actions:
            self.addAction(a)

        # Lesezeichen
        self.a_bm_add = A("Lesezeichen hinzufügen", self.add_bookmark, short="➕", cmd="bookmark.add")
        self.a_bm_ren = A("Lesezeichen umbenennen", self.rename_bookmark, short="✎", cmd="bookmark.rename")
        self.a_bm_del = A("Lesezeichen löschen", self.delete_bookmark, short="🗑", cmd="bookmark.delete")
        self.addAction(self.a_bm_add)

        # Werkzeuge
        self.tool_group = QActionGroup(self)
        self.tool_actions = {}
        for tool, text, short, key, hint in TOOLS:
            a = A(text.replace("&", "&&"), None, hint.split(":")[0], checkable=True, short=short, cmd=TOOL_IDS[tool])
            a.triggered.connect(lambda _=False, t=tool: self.choose_tool(t))
            self.tool_group.addAction(a)
            self.tool_actions[tool] = a
        self.tool_actions[T_VIEW].setChecked(True)

        # Oberflächen-Design (ab 2.2)
        self.design_group = QActionGroup(self)
        self.design_actions = {}
        for key, label, tip in DESIGNS:
            a = A(label, None, checkable=True, tip=tip, cmd="design." + key)
            a.triggered.connect(lambda _=False, k=key: self.set_design(k))
            self.design_group.addAction(a)
            self.design_actions[key] = a
        self.a_image = A("🖼 Bild…", self.prepare_image, cmd="insert.image")
        self.a_clip = A("📋 Bild aus Zwischenablage", self.paste_clipboard)
        self.a_clip.setText(self._kt("📋 Bild aus Zwischenablage (Strg+V)"))
        self.a_signature = A("✍ Unterschrift…", self.prepare_signature, cmd="insert.signature")
        self.a_stamp_text = A("Eigener Text…", self.prepare_custom_stamp, cmd="insert.stamp_text")
        self.stamp_actions = []                      # fertige Stempel: je ein Befehl (Menü und Tastenkürzel)
        for cid, (text, col) in zip(keymap.STAMP_IDS, STAMPS):
            a = A(text, lambda t=text, c=col: self.prepare_stamp(theme.tr(t), c), cmd=cid)   # Sprache beim Auslösen
            a.setIcon(swatch_icon(col))
            self.stamp_actions.append(a)
        self.a_settings = A("Einstellungen…", self.open_settings, "Einstellungen (Design der Oberfläche)", cmd="app.settings")
        self.a_cmd = A("Befehl suchen…", self.open_palette, "Alle Befehle durchsuchen", cmd="app.command")
        self.addAction(self.a_settings)
        self.addAction(self.a_cmd)

        # Theme
        self.theme_group = QActionGroup(self)
        self.theme_actions = {}
        for key, label in (("system", "Wie Windows (automatisch)"), ("light", "Hell"), ("dark", "Dunkel")):
            a = A(label, None, checkable=True, cmd="theme." + key)
            a.triggered.connect(lambda _=False, k=key: self.apply_theme(k))
            self.theme_group.addAction(a)
            self.theme_actions[key] = a
        self.a_night.toggled.connect(self.toggle_night)

    def _make_widgets(self):
        """Gemeinsame Bedienelemente (einmal erzeugt; die Designs setzen sie nur um)."""
        ta = self.tool_actions
        self.zoom_label = QLabel("100 %")
        self.zoom_label.setMinimumWidth(52)
        self.zoom_label.setAlignment(Qt.AlignCenter)
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.valueChanged.connect(lambda v: self.view.goto_page(v - 1))
        self.page_count = QLabel("/ 0")
        self.page_count.setContentsMargins(4, 0, 6, 0)
        self.page_count.setMinimumWidth(40)
        self.page_spin.setFixedWidth(64)               # lesbare Seitenzahl: «Seite [ 1 ] / 3»
        self.page_spin.setAlignment(Qt.AlignCenter)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("🔍 Im Dokument suchen…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setObjectName("topSearch")
        self.search_edit.setFixedSize(220, 34)
        self.search_edit.returnPressed.connect(self.search_next)
        self.search_edit.textChanged.connect(self._search_text_changed)
        self.a_sprev = self._act("Vorheriger Treffer", lambda: self.search_next(-1), short="▲", cmd="edit.find_prev")
        self.a_snext = self._act("Nächster Treffer", lambda: self.search_next(1), short="▼", cmd="edit.find_next")
        self.search_label = QLabel("")
        self.search_label.setMinimumWidth(60)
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
        # Formen (Dropdown)
        self.shape_btn = QToolButton()
        self.shape_btn.setPopupMode(QToolButton.MenuButtonPopup)
        m = QMenu(self)
        for t in SHAPE_TOOLS:
            m.addAction(ta[t])
        self.shape_btn.setMenu(m)
        self.shape_btn.setDefaultAction(ta[T_RECT])
        # Farbe + Stärke
        self.color_btn = QToolButton()
        self.color_btn.setToolTip("Farbe für Markierungen, Zeichnungen und Formen")
        self.color_btn.setPopupMode(QToolButton.InstantPopup)
        self.color_btn.setObjectName("colorBtn")
        self.color_btn.setFixedWidth(40)          # Farbfläche 18 px + 2 px Abstand + Pfeil, Pfeil nie über der Fläche
        self.color_btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.color_menu = QMenu(self)
        self.color_menu.aboutToShow.connect(self._fill_color_menu)
        self.color_btn.setMenu(self.color_menu)
        self.width_spin = QSpinBox()
        self.width_spin.setRange(1, 40)
        self.width_spin.setValue(int(self.pen_width))
        self.width_spin.setSuffix(" pt")
        self.width_spin.setObjectName("topSpin")
        self.width_spin.setAlignment(Qt.AlignCenter)
        self.width_spin.setFixedSize(72, 34)
        self.width_spin.setToolTip("Linienstärke für Freihand und Formen bzw. Breite des Leuchtstifts")
        self.width_spin.valueChanged.connect(self._width_changed)
        # Einfügen (Dropdown)
        self.insert_btn = QToolButton()
        self.insert_btn.setText("➕ Einfügen")
        self.insert_btn.setPopupMode(QToolButton.InstantPopup)
        self.insert_menu = QMenu(self)
        self._fill_insert_menu(self.insert_menu)
        self.insert_btn.setMenu(self.insert_menu)
        # Schwärzen: Text / Bereich (Dropdown)
        self.redact_btn = QToolButton()
        self.redact_btn.setPopupMode(QToolButton.MenuButtonPopup)
        m = QMenu(self)
        for t in REDACT_TOOLS:
            m.addAction(ta[t])
        self.redact_btn.setMenu(m)
        self.redact_btn.setDefaultAction(ta[T_REDACT_TEXT])
        self.cmd_field = CmdField(self)
        self._persist = [self.cmd_field, self.zoom_label, self.page_spin, self.page_count, self.search_edit, self.search_label,
                         self.mark_btn, self.shape_btn, self.color_btn, self.width_spin, self.insert_btn,
                         self.redact_btn]
        for a in (self.a_blank_after, self.a_append_pdf, self.a_page_up, self.a_page_down,
                  self.a_rot_left, self.a_rot_right):
            self.page_bar.addAction(a)
        for a in (self.a_bm_add, self.a_bm_ren, self.a_bm_del):
            self.bm_bar.addAction(a)

    # ---------- Aufbau der Oberfläche je nach Design ----------
    def _hold(self, *widgets):
        """Setzt gemeinsame Bedienelemente in einen Halter (so werden sie beim Umbau nie mit gelöscht)."""
        h = QWidget()
        lay = QHBoxLayout(h)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        for w in widgets:
            lay.addWidget(w)
            w.show()
        return h

    def _track(self, w):
        self._chrome_widgets.append(w)
        return w

    def _new_toolbar(self, title, objname):
        tb = QToolBar(title)
        tb.setObjectName(objname)
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)
        self._chrome_tbs.append(tb)
        return tb

    def _clear_chrome(self):
        self._close_flyout()
        self._top_bar = None
        for w in getattr(self, "_persist", []):
            w.setParent(None)
        for tb in self._chrome_tbs:
            self.removeToolBarBreak(tb)
            self.removeToolBar(tb)
            tb.deleteLater()
        self._chrome_tbs = []
        sb = self.statusBar()
        for w in self._chrome_sb:
            sb.removeWidget(w)
            w.deleteLater()
        self._chrome_sb = []
        for w in self._chrome_widgets:
            w.setParent(None)
            w.deleteLater()
        self._chrome_widgets = []
        self.cw = {}
        self._page_tiles = []     # gehören zum abgebauten Design
        self._floats = []
        self._narrow = False
        rl = self.view.parentWidget().layout() if self.view.parentWidget() is not None else None
        if rl is not None:
            rl.setContentsMargins(0, 0, 0, 0)               # Rand links nur in den Pillen-Designs bei schmalem Fenster
        self.statusBar().show()
        self.props_host.hide()
        self.props_strip.hide()
        self._doc_col.setMinimumWidth(0)
        self.sidebar.setVisible(self._side_user)                   # automatisch eingeklappte Seitenleiste zurück
        self.sidebar_strip.setVisible(not self._side_user)
        self._check_sidebar_action(self._side_user)
        self.rail_lay.setContentsMargins(0, 0, 0, 0)

    def _build_chrome(self):
        self.cmd_field.deactivate()                         # offene Suche schliessen, ausgeblendete Elemente zurück
        self.setMinimumHeight(0)                            # Mindesthöhe der Pillen-Designs zurücksetzen
        self._zc_up, self._floats_need, self._sub_pages, self._min_h_key = False, None, [], None
        self._clear_chrome()
        builder = {"ribbon": self._chrome_ribbon, "sidebar": self._chrome_sidebar,
                   "palette": self._chrome_palette}.get(self.design)
        if builder is None:
            builder = self._chrome_pills if self.design in PILL_DESIGNS else self._chrome_classic
        self.page_spin.setButtonSymbols(QAbstractSpinBox.UpDownArrows)
        self.page_spin.setStyleSheet("")
        self.search_edit.setFixedSize(220, 34)           # in allen Oberflächen gleich gross
        self.width_spin.setFixedSize(72, 34)
        self.width_spin.setStyleSheet("")
        self.cmd_field.ov.setStyleSheet("")
        self.cmd_field.ov.setFixedHeight(34)
        self.search_edit.setPlaceholderText(self._kt("Suchen (Strg+F)"))
        builder()
        self._search_wrap = None if self.design not in PILL_DESIGNS else getattr(self, "_search_wrap", None)
        self.cmd_field.restyle()
        self._stage = None
        self._update_cmd_mode()
        self._chrome_refresh()
        self._update_enabled()
        self._update_color_btn()

    def _sb_label(self, key, min_width=0):
        lab = QLabel("")
        lab.setMinimumWidth(min_width)
        self.statusBar().addPermanentWidget(lab)
        self._chrome_sb.append(lab)
        self.cw[key] = lab
        return lab

    def _chrome_classic(self):
        h, ta = self._hold, self.tool_actions
        tb = self._new_toolbar("Datei", "tb_file")
        for a in (self.a_open, self.a_save, self.a_print):
            tb.addAction(a)
        tb.addSeparator()
        tb.addAction(self.a_undo)
        tb.addAction(self.a_redo)
        tb.addSeparator()
        tb.addAction(self.a_zout)
        tb.addWidget(h(self.zoom_label))
        tb.addAction(self.a_zin)
        tb.addAction(self.a_fit)
        tb.addAction(self.a_fitpage)
        tb.addSeparator()
        tb.addWidget(QLabel(" Seite "))
        tb.addWidget(h(self.page_spin))
        tb.addWidget(h(self.page_count))
        tb.addSeparator()
        tb.addWidget(h(self.search_edit))
        tb.addWidget(h(self.cmd_field))
        tb.addSeparator()
        tb.addWidget(h(self.color_btn))
        tb.addWidget(h(self.width_spin))
        tb.addAction(self.a_sprev)
        tb.addAction(self.a_snext)
        tb.addWidget(h(self.search_label))
        tt = self._new_toolbar("Werkzeuge", "tb_tools")
        self.insertToolBarBreak(tt)
        strip = ToolStrip(self.colors["text"], self.colors["border"])
        for tool in (T_VIEW, T_SELECT):
            strip.add(self._abtn(ta[tool], "text"))
        strip.sep()
        for tool in (T_EDIT, T_ADD, T_TEXTBOX, T_FORMULA):
            strip.add(self._abtn(ta[tool], "text"))
        strip.sep()
        strip.add(self.mark_btn, "menu")
        strip.add(self._abtn(ta[T_NOTE], "text"))
        strip.add(self._abtn(ta[T_INK], "text"))
        strip.add(self.shape_btn, "menu")
        strip.sep()
        strip.add(self.insert_btn, "menu")
        strip.add(self.redact_btn, "menu")
        strip.sep()
        strip.add(self._abtn(ta[T_ERASE], "text"))
        strip._finish()
        tt.addWidget(strip)
        self.cw["toolstrip"] = strip

    def _page_of(self, items, spacing=2):
        """Reiterseite: Elemente nebeneinander, mittig."""
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(spacing)
        lay.addStretch(1)
        for it in items:
            lay.addWidget(it)
            it.show()
        lay.addStretch(1)
        return w

    def _icon_name(self, action):
        if not hasattr(self, "_icon_map"):
            ta = self.tool_actions
            m = {self.a_open: "open", self.a_save: "save", self.a_saveas: "save", self.a_undo: "undo",
                 self.a_redo: "redo", self.a_print: "print", self.a_zin: "plus", self.a_zout: "minus",
                 self.a_find: "search", self.a_blank_after: "plus", self.a_append_pdf: "open",
                 self.a_rot_right: "rotate", self.a_rot_left: "rotate", self.a_protect: "lock",
                 self.a_sanitize: "lock", self.a_apply_marks: "redact", self.a_clear_marks: "eraser",
                 self.a_watermark: "stamp", self.a_pagenums: "note", self.a_sprev: None, self.a_snext: None}
            for t, n in ((T_VIEW, "view"), (T_SELECT, "select"), (T_EDIT, "edit"), (T_ADD, "addtext"),
                         (T_TEXTBOX, "textbox"), (T_FORMULA, "formula"), (T_HIGHLIGHT, "highlight"),
                         (T_UNDERLINE, "highlight"), (T_STRIKE, "highlight"), (T_HLPEN, "highlight"),
                         (T_NOTE, "note"), (T_INK, "ink"), (T_RECT, "shapes"), (T_ELLIPSE, "shapes"),
                         (T_LINE, "shapes"), (T_ARROW, "shapes"), (T_IMAGE, "image"), (T_SIGN, "sign"),
                         (T_STAMP, "stamp"), (T_REDACT, "redact"), (T_REDACT_TEXT, "redact"),
                         (T_FORM, "textbox"), (T_ERASE, "eraser")):
                m[ta[t]] = n
            self._icon_map = {id(k): v for k, v in m.items()}
        return self._icon_map.get(id(action))

    def _abtn(self, action, mode="under", name=None, label=None, key=None, size=24, menu=None):
        return ActionButton(action, mode, self.colors["text"], label, key, size, name,
                            icon=self._icon_name(action), menu=menu, checked_color=self.colors["checked_text"])

    def _menu_of(self, tools):
        m = QMenu(self)
        for t in tools:
            m.addAction(self.tool_actions[t])
        self._chrome_widgets.append(m)
        return m

    def _chrome_ribbon(self):
        """Reiter-Design (Vorlage «Aufgaben-Reiter»): Reiter oben, darunter die Werkzeuge des Reiters."""
        ta, h = self.tool_actions, self._hold
        mk = lambda t, **k: self._abtn(ta[t], "under", "bigBtn", size=26, **k)    # noqa: E731
        top = self._track(QFrame())
        top.setObjectName("ribbonTop")
        l = QHBoxLayout(top)
        l.setContentsMargins(16, 0, 16, 0)
        l.setSpacing(4)
        for a in (self.a_open, self.a_undo, self.a_redo):
            l.addWidget(self._abtn(a, "icon", "iconBtn", size=20))
        l.addStretch(1)
        names = ["Lesen", "Bearbeiten", "Kommentieren", "Seiten", "Schützen"]
        group = QButtonGroup(top)
        stack = QStackedWidget()
        for i, n in enumerate(names):
            b = QToolButton()
            b.setObjectName("tabBtn")
            b.setText(n)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.NoFocus)
            group.addButton(b, i)
            l.addWidget(b)
        l.addStretch(1)
        l.addWidget(h(self.width_spin))                 # «2 pt» immer in der Kopfzeile sichtbar
        l.addWidget(h(self.cmd_field))
        l.addWidget(self._abtn(self.a_save, "text", "primary", label="Speichern"))
        tabs = [
            [mk(T_VIEW), mk(T_SELECT), h(self.search_edit), self._abtn(self.a_sprev, "icon", size=18),
             self._abtn(self.a_snext, "icon", size=18), h(self.search_label), self._abtn(self.a_print, "under", "bigBtn", size=26)],
            [mk(T_EDIT), mk(T_ADD, label="Text einfügen"), mk(T_TEXTBOX), mk(T_FORMULA), mk(T_IMAGE, label="Bild"),
             mk(T_ERASE)],
            [self._abtn(ta[T_HIGHLIGHT], "under", "bigBtn", label="Markieren", size=26,
                        menu=self._menu_of(MARK_TOOLS + (T_HLPEN,))), mk(T_NOTE), mk(T_INK),
             self._abtn(ta[T_RECT], "under", "bigBtn", label="Formen", size=26, menu=self._menu_of(SHAPE_TOOLS)),
             mk(T_STAMP), mk(T_ERASE), h(self.color_btn)],
            [self._abtn(self.a_blank_after, "under", "bigBtn", label="Leere Seite", size=26),
             self._abtn(self.a_append_pdf, "under", "bigBtn", label="PDF anhängen", size=26),
             self._abtn(self.a_rot_right, "under", "bigBtn", label="Drehen", size=26),
             self._abtn(self.a_saveas, "under", "bigBtn", label="Speichern unter", size=26),
             self._abtn(self.a_watermark, "under", "bigBtn", label="Wasserzeichen", size=26),
             self._abtn(self.a_pagenums, "under", "bigBtn", label="Seitenzahlen", size=26)],
            [self._abtn(ta[T_REDACT_TEXT], "under", "bigBtn", label="Schwärzen", size=26,
                        menu=self._menu_of(REDACT_TOOLS)),
             self._abtn(self.a_apply_marks, "under", "bigBtn", label="Anwenden", size=26),
             self._abtn(self.a_protect, "under", "bigBtn", label="Passwort", size=26), mk(T_SIGN, label="Unterschrift"),
             self._abtn(self.a_sanitize, "under", "bigBtn", label="Bereinigen", size=26)],
        ]
        for items in tabs:
            stack.addWidget(self._page_of(items, 8))
        bar = self._track(QFrame())
        bar.setObjectName("ribbonBar")
        bl = QVBoxLayout(bar)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(stack)
        idx = max(0, min(len(names) - 1, getattr(self, "_ribbon_tab", 1)))
        group.button(idx).setChecked(True)
        stack.setCurrentIndex(idx)

        def pick(i):
            self._ribbon_tab = i
            stack.setCurrentIndex(i)
        group.idClicked.connect(pick)
        self.top_lay.addWidget(top)
        self._top_bar = top
        self.top_lay.addWidget(bar)
        sb = self.statusBar()
        self._sb_label("sb_tool", 160)
        pg = self._track(self._hold(QLabel("Seite"), self.page_spin, self.page_count))
        sb.addPermanentWidget(pg)
        self._chrome_sb.append(pg)
        for a in (self.a_zout,):
            b = self._abtn(a, "icon", size=16)
            sb.addPermanentWidget(b)
            self._chrome_sb.append(b)
        z = self._hold(self.zoom_label)
        sb.addPermanentWidget(z)
        self._chrome_sb.append(z)
        for a in (self.a_zin, self.a_fit):
            b = self._abtn(a, "icon", size=16)
            sb.addPermanentWidget(b)
            self._chrome_sb.append(b)

    @staticmethod
    def _page_label_width(label):
        """Breite für «Seite 9999 / 9999» in der längeren der beiden Sprachen (Vorrang: nie abgeschnitten)."""
        fm = label.fontMetrics()
        return max(fm.horizontalAdvance(t) for t in ("Seite 9999 / 9999", "Page 9999 / 9999")) + 4

    def _chrome_sidebar(self):
        """Design «Fokus»: Werkzeugleiste links, Seiten, Eigenschaften rechts."""
        ta, h = self.tool_actions, self._hold
        top = self._track(QFrame())
        top.setObjectName("ribbonTop")
        l = QHBoxLayout(top)
        l.setContentsMargins(16, 8, 16, 8)
        l.setSpacing(6)
        for a in (self.a_open, self.a_print, self.a_undo, self.a_redo):
            l.addWidget(self._abtn(a, "icon", "iconBtn", size=20))
        l.addStretch(1)
        name = QLabel("")
        f = name.font()
        f.setBold(True)
        name.setFont(f)
        self.cw["name"] = name
        l.addWidget(name)
        l.addStretch(1)
        l.addWidget(h(self.insert_btn))
        l.addWidget(h(self.width_spin))                 # «2 pt» immer in der Kopfzeile sichtbar
        l.addWidget(h(self.search_edit))
        l.addWidget(h(self.cmd_field))
        l.addWidget(self._abtn(self.a_save, "text", "primary", label="Speichern"))
        self.top_lay.addWidget(top)
        self._top_bar = top
        rail = self._track(QFrame())
        rail.setObjectName("rail")
        from PySide6.QtWidgets import QScrollArea
        rail_in = QWidget()                         # scrollbar, wenn das Fenster niedriger ist als alle Werkzeuge
        rl = QVBoxLayout(rail_in)
        rl.setContentsMargins(8, 8, 8, 8)
        rl.setSpacing(3)
        rs = QScrollArea()
        rs.setWidgetResizable(True)
        rs.setFrameShape(QFrame.NoFrame)
        rs.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rs.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        rs.setWidget(rail_in)
        ro = QVBoxLayout(rail)
        ro.setContentsMargins(0, 0, 0, 0)
        ro.addWidget(rs)
        rail.setFixedWidth(104)
        lab = {T_ADD: "Text", T_SELECT: "Auswahl"}
        for t in (T_VIEW, T_SELECT, T_EDIT, T_ADD, T_TEXTBOX, T_FORMULA):
            rl.addWidget(self._abtn(ta[t], "under", "railBtn", label=lab.get(t), size=20))
        for t, label, tools in ((T_HIGHLIGHT, "Markieren", MARK_TOOLS + (T_HLPEN,)),):
            rl.addWidget(self._abtn(ta[t], "under", "railBtn", label=label, size=20, menu=self._menu_of(tools)))
        rl.addWidget(self._abtn(ta[T_NOTE], "under", "railBtn", size=20))
        rl.addWidget(self._abtn(ta[T_INK], "under", "railBtn", label="Freihand", size=20))
        rl.addWidget(self._abtn(ta[T_RECT], "under", "railBtn", label="Formen", size=20, menu=self._menu_of(SHAPE_TOOLS)))
        rl.addWidget(self._abtn(ta[T_REDACT_TEXT], "under", "railBtn", label="Schwärzen", size=20,
                                menu=self._menu_of(REDACT_TOOLS)))
        rl.addWidget(self._abtn(ta[T_ERASE], "under", "railBtn", size=20))
        rl.addStretch(1)
        self.rail_lay.addWidget(rail)
        panel = self._track(QFrame())
        panel.setObjectName("propsPanel")
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(20, 20, 20, 16)
        pl.setSpacing(12)
        title = QLabel("")
        title.setObjectName("propsTitle")
        self.cw["ptitle"] = title
        trow = QHBoxLayout()
        trow.addWidget(title, 1)
        coll = QToolButton()
        coll.setObjectName("sideStrip")
        coll.setText("▶")
        coll.setToolTip("Eigenschaften einklappen")
        coll.setFixedWidth(18)
        coll.clicked.connect(self._collapse_props)
        trow.addWidget(coll)
        pl.addLayout(trow)
        # Gruppe «Text» (für neuen Text; vorhandenen Text ändert Doppelklick im Textdialog)
        tg = QWidget()
        tl = QVBoxLayout(tg)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(8)
        tl.addWidget(QLabel("Schrift"))
        fcombo = QComboBox()
        for label, spec in (("Arial (Standard)", None), ("Serif (Times)", {"family": "serif"}),
                            ("Mono (Courier)", {"family": "mono"})):
            fcombo.addItem(label, spec)
        cur = (self.last_font or {}).get("family")
        fcombo.setCurrentIndex({"serif": 1, "mono": 2}.get(cur, 0))
        fcombo.currentIndexChanged.connect(lambda i: setattr(self, "last_font", fcombo.itemData(i)))
        tl.addWidget(fcombo)
        row = QHBoxLayout()
        sz = QSpinBox()
        sz.setRange(4, 200)
        sz.setSuffix(" pt")
        sz.setValue(int(round(self.last_text_size)))
        sz.valueChanged.connect(lambda v: setattr(self, "last_text_size", float(v)))
        cb = QPushButton("Farbe …")
        cb.clicked.connect(lambda _=False: self._pick_text_color())
        row.addWidget(sz)
        row.addWidget(cb)
        tl.addLayout(row)
        self.cw["grp_text"] = tg
        pl.addWidget(tg)
        # Gruppe «Zeichnen/Markieren»
        dg = QWidget()
        dl = QHBoxLayout(dg)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(QLabel("Farbe"))
        dl.addWidget(h(self.color_btn))
        dl.addSpacing(10)
        dl.addWidget(QLabel("Stärke"))
        sp2 = QSpinBox()                             # zweites Feld, mit dem «2 pt» der Kopfzeile abgeglichen
        sp2.setRange(self.width_spin.minimum(), self.width_spin.maximum())
        sp2.setSuffix(" pt")
        sp2.setValue(self.width_spin.value())
        sp2.valueChanged.connect(lambda v: self.width_spin.setValue(v) if self.width_spin.value() != v else None)
        self.width_spin.valueChanged.connect(
            lambda v, s=sp2: (s.blockSignals(True), s.setValue(v), s.blockSignals(False)))
        dl.addWidget(sp2)
        dl.addStretch(1)
        self.cw["grp_draw"] = dg
        pl.addWidget(dg)
        rg = QWidget()                              # nur bei Schwärzen-Werkzeugen
        rgl = QVBoxLayout(rg)
        rgl.setContentsMargins(0, 0, 0, 0)
        rgl.addWidget(self._abtn(self.a_apply_marks, "text"))
        self.cw["grp_redact"] = rg
        pl.addWidget(rg)
        hint = QLabel("")
        hint.setObjectName("propsHint")
        hint.setWordWrap(True)
        self.cw["phint"] = hint
        pl.addWidget(hint)
        pl.addStretch(1)
        foot = QHBoxLayout()
        pg = QLabel("")
        pg.setObjectName("propsPage")
        self.cw["ppage"] = pg
        pg.setMinimumWidth(self._page_label_width(pg))          # «Seite 120 / 250» immer ganz sichtbar
        foot.addWidget(pg)
        foot.addStretch(1)
        foot.addWidget(self._abtn(self.a_zout, "icon", size=16))
        foot.addWidget(h(self.zoom_label))
        foot.addWidget(self._abtn(self.a_zin, "icon", size=16))
        pl.addLayout(foot)
        self.props_host.layout().addWidget(panel)
        self._doc_col.setMinimumWidth(self.DOC_MIN)
        self._fit_panels()

    def _pick_text_color(self):
        from PySide6.QtWidgets import QColorDialog
        r, g, b = (int(round(c * 255)) for c in self.last_text_color[:3])
        c = QColorDialog.getColor(QColor(r, g, b), self, "Textfarbe")
        if c.isValid():
            self.last_text_color = (c.redF(), c.greenF(), c.blueF())

    def _chrome_palette(self):
        """Design «Kompakt Dunkel»: eine schmale Leiste mit Tastenbuchstaben und Befehlssuche."""
        ta, h = self.tool_actions, self._hold
        top = self._track(QFrame())
        top.setObjectName("paletteTop")
        l = QHBoxLayout(top)
        l.setContentsMargins(10, 4, 18, 4)
        l.setSpacing(4)
        for a in (self.a_open, self.a_save, self.a_undo, self.a_redo):
            l.addWidget(self._abtn(a, "icon", "iconBtn", size=20))
        l.addSpacing(12)                                  # feste Lücke Dateigruppe | Werkzeuge: 16 px (gemessen)
        for t in (T_VIEW, T_SELECT, T_EDIT, T_ADD, T_TEXTBOX, T_FORMULA, T_HIGHLIGHT, T_NOTE, T_INK, T_RECT,
                  T_REDACT, T_ERASE):
            l.addWidget(self._abtn(ta[t], "icon", "keyBtn", key="", size=20))
        l.addWidget(h(self.color_btn))
        l.addStretch(1)                                   # freier Platz nach rechts, nie in die Lücken
        l.addWidget(h(self.width_spin))
        l.addWidget(h(self.search_edit))
        l.addSpacing(0)                                   # Gruppenabstand Zoom | Suche: 8 px (2 × Spacing)
        l.addWidget(h(self.cmd_field))
        self.top_lay.addWidget(top)
        self._top_bar = top
        self._sb_label("sb_tool", 90)
        self._sb_label("sb_name", 140)
        self._sb_label("sb_page", 80)
        self._sb_label("sb_zoom", 50)

    PILL_MODES = [("Lesen", (T_VIEW, T_SELECT)), ("Bearbeiten", (T_EDIT, T_ADD, T_TEXTBOX, T_FORMULA, T_ERASE)),
                  ("Markieren", (T_HIGHLIGHT, T_UNDERLINE, T_STRIKE, T_HLPEN, T_NOTE)),
                  ("Zeichnen", (T_INK, T_RECT, T_ELLIPSE, T_LINE, T_ARROW)), ("Einfügen", (T_FORM,)),
                  ("Schwärzen", (T_REDACT_TEXT, T_REDACT))]

    def _shadow(self, w, blur=24, dy=8, alpha=30):
        from PySide6.QtWidgets import QGraphicsDropShadowEffect
        e = QGraphicsDropShadowEffect(w)
        e.setBlurRadius(blur)
        e.setOffset(0, dy)
        e.setColor(QColor(0, 0, 0, alpha))
        w.setGraphicsEffect(e)

    def _float(self, w):
        """Schwebendes Element über der Seitenansicht (Kind des Ansichtsbereichs, Lage in _place_floats)."""
        w.setParent(self.right_host)
        self._chrome_widgets.append(w)
        self._floats.append(w)
        self._shadow(w)
        w.show()
        w.raise_()
        return w

    PILL_SIDES = 28               # Rand der Seiten-Box links + rechts (und oben + unten)
    PILL_BUTTONS = 38             # Zeile mit den Knöpfen Lesezeichen/Kommentare samt Abstand
    FLOAT_M = 12                  # Mindestrand der schwebenden Leisten zum Fensterrand
    FLOAT_GAP = 12                # Zoom/Farbe weichen nach oben, wenn der Abstand zur Betriebsarten-Leiste kleiner wird
    FLOAT_HYST = 24               # Hysterese gegen Flackern

    def _fit_sub(self, avail):
        """Werkzeug-Leiste (weiss, über den Betriebsarten): bei genug Platz so breit wie die breiteste Betriebsart; sonst
        höchstens «avail» breit – zuerst durch kleinere Innenabstände, dann wandern die letzten Werkzeuge in das Menü «⋯»
        (das aktive Werkzeug bleibt sichtbar)."""
        sub = self.cw["f_sub"]
        sl = sub.layout()
        pages = getattr(self, "_sub_pages", [])

        def width(page, fm):
            page.layout().invalidate()
            return page.layout().sizeHint().width() + 2 * fm

        def reset(page, items, more, level):
            lay = page.layout()
            lay.setContentsMargins(*((8, 6, 8, 6) if level == 0 else (2, 6, 2, 6)))
            lay.setSpacing(4 if level == 0 else 0)
            for it in items:
                it.setVisible(True)
            more.setVisible(False)
        fm = 10
        for page, items, more in pages:
            reset(page, items, more, 0)
        compact = any(width(p, 10) > avail for p, _, _ in pages)
        fm = 4 if compact else 10
        sl.setContentsMargins(fm, 4, fm, 4)
        for page, items, more in pages:
            reset(page, items, more, 1 if compact else 0)
            if width(page, fm) <= avail:
                continue
            menu = more.menu()
            menu.clear()
            more.setVisible(True)
            hidden = []
            for last in (False, True):                  # zuerst Knöpfe, zuletzt Dropdown «Einfügen» und Seitenfeld
                for it in reversed(items):
                    if width(page, fm) <= avail:
                        break
                    if it in hidden or it.isHidden():
                        continue
                    if (isinstance(it, ActionButton) and not it.isChecked() and not last)                             or (last and getattr(it, "_more", None)):
                        it.setVisible(False)
                        hidden.append(it)
            order = {id(it): n for n, it in enumerate(items)}
            for it in sorted(hidden, key=lambda x: order[id(x)]):
                kind = getattr(it, "_more", None)
                if kind == "insert":
                    menu.addMenu(self.insert_menu).setText(theme.tr("➕ Einfügen"))
                elif kind == "page":
                    menu.addAction(theme.tr("Vorherige Seite")).triggered.connect(lambda _=False: self._step_page(-1))
                    menu.addAction(theme.tr("Nächste Seite")).triggered.connect(lambda _=False: self._step_page(1))
                else:
                    menu.addAction(it._a)
            if not hidden:
                more.setVisible(False)
        sl.invalidate()
        sub.resize(max(width(p, fm) for p, _, _ in pages) if pages else 100, sl.sizeHint().height())

    def _place_floats(self):
        if not getattr(self, "_floats", None) or "pagepill" not in self.cw:
            return
        W, H = self.right_host.width(), self.right_host.height()
        scr = self.screen()
        if scr is not None:                     # nur der sichtbare Teil zählt (Taskleiste nicht überlappen)
            vis = scr.availableGeometry().bottom() + 1 - self.right_host.mapToGlobal(QPoint(0, 0)).y()
            H = max(200, min(H, vis))
        cw = self.cw
        M = self.FLOAT_M
        sub, modes, zoom, colr, pages = cw["f_sub"], cw["f_modes"], cw["f_zoom"], cw["f_color"], cw["pagepill"]
        for w in (modes, zoom, colr):
            w.adjustSize()
        self._fit_sub(max(100, W - 2 * M))
        modes.move(max(M, (W - modes.width()) // 2), H - modes.height() - 24)
        sub.move(max(M, (W - sub.width()) // 2), modes.y() - sub.height() - 10)
        # Zoom links/rechts neben den Betriebsarten; wird der Abstand zu klein, rutschen Zoom UND Farbe gemeinsam nach
        # oben über die Werkzeug-Leiste. Berechnet aus den echten Breiten (nicht aus festen Pixelgrenzen).
        gap = min(modes.x() - (24 + colr.width()), (W - 24 - zoom.width()) - (modes.x() + modes.width()))
        up = getattr(self, "_zc_up", False)
        up = gap < self.FLOAT_GAP + self.FLOAT_HYST if up else gap < self.FLOAT_GAP
        self._zc_up, self._zc_gap = up, gap
        if up:
            zoom.move(W - zoom.width() - 24, sub.y() - 10 - zoom.height())
            colr.move(24, sub.y() - 10 - colr.height())
        else:
            zoom.move(W - zoom.width() - 24, H - zoom.height() - 28)
            colr.move(24, H - colr.height() - 28)
        if pages.width() != self.pill_width_shown() + 2 * PageTile.PAD + self.PILL_SIDES:
            self._size_tiles()                           # Fenster schmaler/breiter geworden
        # die Seiten-Box beginnt unter allen sichtbaren Hinweisbalken
        top = 16
        for bar in (getattr(self, "protect_banner", None), getattr(self, "mark_banner", None)):
            if bar is not None and not bar.isHidden():
                top = max(top, bar.mapTo(self.right_host, QPoint(0, bar.height())).y() + 16)
        add = cw.get("pageadd")
        want = (sum(t.height() + 12 for t in getattr(self, "_page_tiles", []))
                + (add.sizeHint().height() if add is not None else 0) + self.PILL_SIDES + self.PILL_BUTTONS)
        room = (colr.y() - 8 - top) if up else min(H - 174 - top, sub.y() - 8 - top)
        floor = 150 + self.PILL_BUTTONS                  # eine ganze Kachel und die zwei Knöpfe
        pages.setFixedHeight(max(min(floor, max(room, 100)), min(want, room)))
        pages.move(24, top)
        # Schmales Fenster: die Seiten-Leiste liegt nicht mehr über dem Dokument (Hysterese 30 px)
        nar = getattr(self, "_narrow", False)
        nar = W < 1030 if nar else W < 1000
        self._narrow = nar
        want_m = pages.x() + pages.width() + 12 if nar and self._pill_box else 0
        rl = self.view.parentWidget().layout() if self.view.parentWidget() is not None else None
        if rl is not None and rl.contentsMargins().left() != want_m:
            rl.setContentsMargins(want_m, 0, 0, 0)
        fly = cw.get("fly")
        if fly is not None and self._fly_kind:
            x = pages.x() + pages.width() + 10 if self._pill_box else 24
            fly.setFixedSize(max(220, min(300, W - x - 24)), max(180, min(420, sub.y() - 8 - top)))
            fly.move(x, top)
        for w in self._floats:
            w.raise_()
        # Platzbedarf von unten nach oben: Betriebsarten, Werkzeuge, Zoom/Farbe, kleinste Seiten-Leiste
        self._floats_need = (top + floor + 8 + max(zoom.height(), colr.height()) + 10 + sub.height() + 10
                             + modes.height() + 24)
        self._apply_min_height()

    def _apply_min_height(self):
        """Pillen-Designs: Mindesthöhe, damit Menü, Kopfzeile, Seiten-Leiste (kleinste Höhe), Zoom/Farbe, Werkzeug- und
        Betriebsarten-Leiste untereinander ohne Überlappung passen. Nie höher als der Bildschirm."""
        need_f = getattr(self, "_floats_need", None)
        if self.design not in PILL_DESIGNS or need_f is None or "pagepill" not in self.cw:
            return
        need = self.height() - self.right_host.height() + need_f
        scr = self.screen()
        if scr is not None and self.CAP_TO_SCREEN:
            need = min(need, scr.availableGeometry().height())
        if getattr(self, "_min_h_key", None) != need or self.minimumHeight() == 0:
            self._min_h_key = need
            if self.layout() is not None:
                need = max(need, self.layout().totalMinimumSize().height())
            self.setMinimumHeight(need)

    def _fit_sidebar_min(self):
        """Mindestbreite = alle Tabs + Einklappen-Knopf, ohne Lücke."""
        tb = self.sidebar.tabBar()
        tabs = sum(tb.tabRect(i).width() for i in range(tb.count()))
        corner = self.sidebar.cornerWidget(Qt.TopRightCorner)
        cw = corner.sizeHint().width() if corner else 0
        self.sidebar.setMinimumWidth(max(180, tabs + cw + 4))

    def _check_sidebar_action(self, on):
        a = getattr(self, "a_sidebar", None)
        if a is not None:
            a.blockSignals(True)
            a.setChecked(on)
            a.blockSignals(False)

    def _toggle_sidebar(self, show):
        """Seitenleiste ein-/ausblenden; beim Anzeigen mit der zuletzt gewählten Breite."""
        if self.design in PILL_DESIGNS:              # nur die schwebende Box; der Zustand der anderen Designs bleibt
            self._pill_box = bool(show)
            self.settings.setValue("pill_box_visible", "true" if show else "false")
            if "pagepill" in self.cw:
                self.cw["pagepill"].setVisible(self._pill_box)
                self._place_floats()
                self._thumb_later.start(150)
            self._check_sidebar_action(self._pill_box)
            return
        self._side_user = bool(show)                 # Wunsch des Benutzers (gespeichert); Platzmangel klappt nur vorübergehend ein
        self.settings.setValue("sidebar_visible", "true" if show else "false")
        if show:
            self._prefer = "side"
        self.sidebar.setVisible(show)
        self.sidebar_strip.setVisible(not show)
        self._check_sidebar_action(bool(show))
        if show:
            self._fit_side_width()
            self._thumb_later.start(150)
        self._fit_panels()

    def _show_side_tab(self, index):
        if self.design in PILL_DESIGNS:
            if index:
                self._open_flyout(index)
            else:
                self._toggle_sidebar(True)
            return
        self._toggle_sidebar(True)
        self.sidebar.setCurrentIndex(index)

    # ---------- Limette/Rosa: schwebendes Feld für Lesezeichen und Kommentare ----------
    def _open_flyout(self, kind, toggle=False):
        fly = self.cw.get("fly")
        if fly is None:
            return
        content = self.bookmarks if kind == 1 else self.comments
        if self._fly_kind == kind:
            if toggle:
                self._close_flyout()
            else:
                content.setFocus()
            return
        self._close_flyout()
        self._fly_kind = kind
        box = self.bm_box if kind == 1 else self.comments
        fly.layout().addWidget(box)
        box.show()
        self.cw["flytitle"].setText(theme.tr("Lesezeichen" if kind == 1 else "Kommentare"))
        for b in self.bm_bar.findChildren(QToolButton):
            b.setFocusPolicy(Qt.TabFocus)
        if kind == 2:
            self._comments_dirty = True
            self.refresh_comments()
        self.cw["flybtns"][kind].setChecked(True)
        fly.show()
        self._place_floats()
        fly.raise_()
        content.setFocus()
        QApplication.instance().installEventFilter(self._fly_watch)

    def _close_flyout(self):
        kind, fly = self._fly_kind, self.cw.get("fly")
        if not kind or fly is None:
            return
        QApplication.instance().removeEventFilter(self._fly_watch)
        focus = QApplication.focusWidget()
        had_focus = focus is not None and fly.isAncestorOf(focus)
        self._fly_kind = 0
        box = self.bm_box if kind == 1 else self.comments
        (self._bm_page if kind == 1 else self._cm_page).layout().addWidget(box)     # zurück in die Reiter-Leiste
        box.show()
        fly.hide()
        self.cw["flybtns"][kind].setChecked(False)
        if had_focus:
            self.view.setFocus()

    # ---------- Kacheln: Auswahl, Menü, Verschieben (dieselbe Auswahl und dieselben Aktionen wie die Seitenliste) ----------
    def _tile_clicked(self, n, mods=Qt.NoModifier):
        th = self.thumbs
        if not self.doc or not 0 <= n < th.count():
            return
        if mods & Qt.ControlModifier:
            it = th.item(n)
            if not it.isSelected() or len(th.selectedItems()) > 1:
                it.setSelected(not it.isSelected())
        elif mods & Qt.ShiftModifier:
            cur = self.page_spin.value() - 1
            th.clearSelection()
            for p in range(min(cur, n), max(cur, n) + 1):
                th.item(p).setSelected(True)
        else:
            th.setCurrentRow(n, QItemSelectionModel.ClearAndSelect)
            self.view.goto_page(n)
        self._sync_tile_selection()

    def _sync_tile_selection(self):
        tiles = getattr(self, "_page_tiles", [])
        if not tiles:
            return
        chosen = {self.thumbs.row(it) for it in self.thumbs.selectedItems()}
        cur = self.page_spin.value() - 1
        for i, t in enumerate(tiles):
            picked = i in chosen and (len(chosen) > 1 or i != cur)
            if bool(t.property("picked")) != picked:
                t.setProperty("picked", picked)
                t.style().unpolish(t)
                t.style().polish(t)

    def _drag_tiles(self, n):
        if not self.doc or not 0 <= n < len(self._page_tiles):
            return
        if not self.thumbs.item(n).isSelected():
            self.thumbs.setCurrentRow(n, QItemSelectionModel.ClearAndSelect)
        drag = QDrag(self._page_tiles[n])
        mime = QMimeData()
        mime.setData(TILE_MIME, b"1")
        drag.setMimeData(mime)
        drag.setPixmap(self._page_tiles[n].grab().scaledToWidth(60, Qt.SmoothTransformation))
        drag.exec(Qt.MoveAction)

    def _pill_row(self, global_pos):
        """Einfügestelle in der Box: vor der ersten Kachel, deren Mitte unter dem Zeiger liegt."""
        for i, t in enumerate(self._page_tiles):
            if global_pos.y() < t.mapToGlobal(t.rect().center()).y():
                return i
        return len(self._page_tiles)

    def _drop_pages(self, row):
        """Ausgewählte Seiten vor die Stelle «row» setzen (ein Rückgängig-Schritt)."""
        n = self.doc.page_count
        moved = self.selected_pages()
        rest = [i for i in range(n) if i not in set(moved)]
        pos = sum(1 for i in rest if i < row)
        order = rest[:pos] + moved + rest[pos:]
        if order != list(range(n)):
            self.mutate("select_pages", msg="Seitenreihenfolge geändert.", order=order,
                        select=list(range(pos, pos + len(moved))))

    DOC_MIN = 400                 # Design «sidebar»: das Dokument ist immer mindestens so breit
    PANEL_HYST = 24

    def _rail_w(self):
        return self.rail_lay.sizeHint().width() if self.design == "sidebar" else 0

    def _fit_panels(self):
        """Design «sidebar»: bleibt für das Dokument weniger als 400 px, klappt zuerst die Eigenschaften rechts, dann die
        Seitenleiste ein (Pfeil-Streifen bleibt). Bei genug Platz (+24 px Hysterese) kommen sie zurück. Was der Benutzer
        selbst ausgeblendet hat, bleibt aus. Das automatische Einklappen wird nie gespeichert."""
        if not hasattr(self, "props_strip"):
            return
        if self.design != "sidebar":
            self.props_strip.setVisible(False)
            return
        total = self.width() - self._rail_w()
        smin = max(180, self.sidebar.minimumWidth())
        pmin = self.props_host.minimumWidth()
        cur_side = not self.sidebar.isHidden()
        cur_props = not self.props_host.isHidden()

        def room(side, props):
            return total - (smin + 6 if side else 18) - (pmin + 6 if props else 18)

        def fits(side, props):
            back = (side and not cur_side) or (props and not cur_props)
            return room(side, props) >= self.DOC_MIN + (self.PANEL_HYST if back else 0)
        side, props = self._side_user, self._props_user
        order = ("side", "props") if self._prefer == "props" else ("props", "side")
        for name in order:
            if fits(side, props):
                break
            if name == "props":
                props = False
            else:
                side = False
        self._auto_side, self._auto_props = self._side_user and not side, self._props_user and not props
        self.sidebar.setVisible(side)
        self.sidebar_strip.setVisible(not side)
        self.props_host.setVisible(props)
        self.props_strip.setVisible(not props)
        sizes = self.main_split.sizes()
        if len(sizes) == 3 and (side and sizes[0] < smin or props and sizes[2] < pmin):
            sizes[0] = max(sizes[0], smin) if side else 0
            sizes[2] = max(sizes[2], pmin) if props else 0
            sizes[1] = max(100, sum(self.main_split.sizes()) - sizes[0] - sizes[2])
            self.main_split.setSizes(sizes)

    def _expand_props(self):
        self._props_user, self._prefer = True, "props"
        self._fit_panels()

    def _collapse_props(self):
        self._props_user = False
        self._fit_panels()

    def _fit_to_screen(self):
        """Fenster nie grösser als der nutzbare Bildschirm (sonst liegt die untere Leiste unter der Taskleiste)."""
        scr = self.screen() or QGuiApplication.primaryScreen()
        if scr is None:
            return
        av = scr.availableGeometry()
        fr = self.frameGeometry()
        extra_w, extra_h = fr.width() - self.width(), fr.height() - self.height()
        w = min(self.width(), max(640, av.width() - extra_w))
        h = min(self.height(), max(480, av.height() - extra_h))
        if (w, h) != (self.width(), self.height()):
            self.resize(w, h)
        fr = self.frameGeometry()
        x = min(max(fr.x(), av.left()), max(av.left(), av.right() - fr.width() + 1))
        y = min(max(fr.y(), av.top()), max(av.top(), av.bottom() - fr.height() + 1))
        if (x, y) != (fr.x(), fr.y()):
            self.move(x, y)

    def showEvent(self, ev):
        super().showEvent(ev)
        if not self._fit_done:
            self._fit_done = True
            self._fit_to_screen()
            QTimer.singleShot(0, self._place_floats)

    def eventFilter(self, obj, ev):
        t = ev.type()
        cw = getattr(self, "cw", {})
        split = getattr(self, "main_split", None)
        if split is not None and obj is split and t == QEvent.Resize:
            QTimer.singleShot(0, self._fit_side_width)
        elif split is not None and t == QEvent.MouseButtonDblClick and obj is split.handle(1):
            self.set_sidebar_width(SIDEBAR_W)
            return True
        elif t == QEvent.Wheel and ev.modifiers() & Qt.ControlModifier:
            step = 1 if ev.angleDelta().y() > 0 else -1
            sc = cw.get("pagescroll")
            if sc is not None and self.design in PILL_DESIGNS and obj is sc.viewport():
                self.set_pill_width(self.pill_width_shown() + 16 * step)
                return True
            if obj in self._side_viewports:
                self.set_sidebar_width(self.main_split.sizes()[0] + 24 * step)
                return True
        elif t == QEvent.Resize and obj is cw.get("pagepill"):
            # rechter Rand der Box (14 px): Rollbalken (5 px) neben den Kacheln, ganz aussen der Griff (8 px)
            cw["pagebar"].setGeometry(obj.width() - 13, 14, 5, max(0, obj.height() - 28))
            cw["pagebar"].raise_()
            cw["pagegrip"].setGeometry(obj.width() - 8, 0, 8, obj.height())
            cw["pagegrip"].raise_()
        if ev.type() in (QEvent.Show, QEvent.Hide, QEvent.Resize, QEvent.Move) and (
                obj is getattr(self, "protect_banner", None) or obj is getattr(self, "mark_banner", None)):
            QTimer.singleShot(0, self._place_floats)
        if obj is getattr(self, "right_host", None) and ev.type() in (QEvent.Resize, QEvent.Show):
            QTimer.singleShot(0, self._place_floats)
        return super().eventFilter(obj, ev)

    def _chrome_pills(self):
        """Schwebend-Designs (hell / dunkel / pastell): runde Leisten über der Seite, Betriebsarten unten."""
        ta, h = self.tool_actions, self._hold
        self.sidebar.setVisible(False)                  # die Reiter-Leiste gibt es in Limette/Rosa nicht
        self.sidebar_strip.setVisible(False)
        self._check_sidebar_action(self._pill_box)
        top = self._track(QFrame())
        top.setObjectName("pillTop")
        l = QHBoxLayout(top)
        l.setContentsMargins(24, 12, 24, 18)
        self._pill_lay = l
        l.setSpacing(12)
        PH = theme.PILL_H
        pass  # keine losen Pfeil-Punkte neben der Seitenzahl
        self.page_spin.setStyleSheet("QSpinBox { padding: 0; } QSpinBox::up-button, QSpinBox::down-button "
                                     "{ width: 0; height: 0; border: none; }")
        self.width_spin.setFixedSize(72, PH)            # alle Kopfzeilen-Pillen gleich hoch (36 px) und gleich rund
        self.cmd_field.ov.setFixedHeight(PH)
        pb = self.colors.get("pill_border", "transparent")
        edge = "border: 1px solid %s;" % pb
        self.width_spin.setStyleSheet("QSpinBox#topSpin { %s border-radius: %dpx; background: %s; padding: 0; }"
                                      % (edge, PH // 2, self.colors["panel"]))
        self.cmd_field.ov.setStyleSheet("QFrame#cmdField { %s border-radius: %dpx; }" % (edge, PH // 2))
        pill_h = lambda f: (f.setProperty("head", "true"), f.setFixedHeight(PH))      # noqa: E731
        name = QFrame()
        name.setObjectName("lightPill")
        pill_h(name)
        self._shadow(name)
        nl = QHBoxLayout(name)
        nl.setContentsMargins(20, 0, 20, 0)
        nl.setSpacing(12)
        dot = QLabel()
        dot.setObjectName("dot")
        dot.setFixedSize(14, 14)
        nl.addWidget(dot)
        lab = ElidedLabel("")
        f = lab.font()
        f.setBold(True)
        lab.setFont(f)
        st = QLabel("")
        st.setObjectName("muted")
        lab.setMinimumWidth(40)
        nl.addWidget(lab, 1)                            # lange Namen mit «…» kürzen, voller Name im Tooltip
        nl.addWidget(st)
        self.cw["name"], self.cw["name_state"] = lab, st
        name.setMaximumWidth(420)
        l.addWidget(name, 1000)                         # der Name bekommt freien Platz zuerst (bis 420 px), dann die Lücke
        for a in (self.a_open, self.a_undo, self.a_redo):
            pill = QFrame()
            pill.setObjectName("lightPill")
            pill_h(pill)
            pill.setFixedWidth(PH)                      # rund: Breite = Höhe
            self._shadow(pill)
            pl = QHBoxLayout(pill)
            pl.setContentsMargins(0, 0, 0, 0)
            pl.addWidget(self._abtn(a, "icon", "iconBtn", size=20))
            l.addWidget(pill)
        l.addStretch(1)
        sp = QFrame()
        sp.setObjectName("lightPill")
        pill_h(sp)
        self._shadow(sp)
        sl = QHBoxLayout(sp)
        sl.setContentsMargins(20, 0, 12, 0)
        sico = QLabel()
        sico.setPixmap(svg_icon("search", self.colors["text"], 18).pixmap(18, 18))
        sl.addWidget(sico)
        sl.addWidget(h(self.search_edit))
        l.addWidget(sp)
        self._search_wrap = sp
        l.addWidget(h(self.width_spin))                 # «2 pt» immer in der Kopfzeile sichtbar
        cp = QFrame()
        cp.setObjectName("lightPill")
        pill_h(cp)
        self._shadow(cp)
        cpl = QHBoxLayout(cp)
        cpl.setContentsMargins(0, 0, 0, 0)
        cpl.addWidget(h(self.cmd_field))
        l.addWidget(cp)
        l.addWidget(self._abtn(self.a_save, "text", "pillSave", label="Speichern"))
        self.top_lay.addWidget(top)
        self._fit_pill_margins()
        self._top_bar = top

        # Seiten links (schwebend)
        pages = PillBox(self)
        pages.setObjectName("lightPill")
        pv_ = QVBoxLayout(pages)
        pv_.setContentsMargins(10, 10, 10, 10)
        pv_.setSpacing(6)
        from PySide6.QtWidgets import QScrollArea
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        iv = QVBoxLayout(inner)
        iv.setContentsMargins(4, 4, 4, 4)
        iv.setSpacing(12)
        iv.setAlignment(Qt.AlignTop)
        sc.setWidget(inner)
        pv_.addWidget(sc)
        row = QHBoxLayout()                             # unten in der Box: Lesezeichen und Kommentare
        row.setSpacing(4)
        row.addStretch(1)
        buttons = {}
        for kind, tip in ((1, "Lesezeichen"), (2, "Kommentare")):
            b = FlyButton(kind)
            b.setObjectName("iconBtn")
            b.setToolTip(tip)
            b.setAccessibleName(theme.tr(tip))
            b.setCheckable(True)
            b.setFixedSize(32, 32)
            b.setFocusPolicy(Qt.StrongFocus)
            b.clicked.connect(lambda _=False, k=kind: self._open_flyout(k, toggle=True))
            row.addWidget(b)
            buttons[kind] = b
        row.addStretch(1)
        pv_.addLayout(row)
        self.cw["flybtns"] = buttons
        self.cw["pagepill"], self.cw["pagelay"], self.cw["pagescroll"] = pages, iv, sc
        self.cw["pagebar"] = PillScroll(pages, sc)
        self.cw["pagegrip"] = PillGrip(pages, self)
        pages.installEventFilter(self)
        sc.viewport().installEventFilter(self)          # Strg+Mausrad = Breite
        sc.verticalScrollBar().valueChanged.connect(lambda _: self._thumb_later.start(150))
        self._pagepill_n = -1
        self._float(pages)
        pages.setVisible(self._pill_box)
        fly = QFrame()                                  # schwebendes Feld rechts neben der Box
        fly.setObjectName("lightPill")
        fl = QVBoxLayout(fly)
        fl.setContentsMargins(10, 10, 10, 10)
        fl.setSpacing(6)
        title = QLabel()
        f = title.font()
        f.setBold(True)
        title.setFont(f)
        fl.addWidget(title)
        self.cw["fly"], self.cw["flytitle"] = fly, title
        self._float(fly)
        fly.hide()

        # Werkzeuge der Betriebsart (schwebend, unten Mitte)
        subw = QFrame()
        subw.setObjectName("lightPill")
        swl = QHBoxLayout(subw)
        swl.setContentsMargins(10, 4, 10, 4)
        subs = QStackedWidget()
        swl.addWidget(subs)
        pg_holder = h(QLabel("Seite"), self.page_spin, self.page_count)
        pg_holder._more = "page"
        ins_holder = h(self.insert_btn)
        ins_holder._more = "insert"
        lesen = [self._abtn(ta[T_VIEW], "text"), self._abtn(ta[T_SELECT], "text"),
                 pg_holder,
                 self._abtn(self.a_fit, "text", label="↔ Breite"), self._abtn(self.a_fitpage, "text", label="⤢ Seite")]
        extra = {4: [ins_holder, self._abtn(self.a_watermark, "text", label="Wasserzeichen"),
                     self._abtn(self.a_pagenums, "text", label="Seitenzahlen"),
                     self._abtn(self.a_blank_after, "text", label="Leere Seite"),
                     self._abtn(self.a_append_pdf, "text", label="PDF anhängen")],
                 5: [self._abtn(self.a_apply_marks, "text"),
                     self._abtn(self.a_clear_marks, "text", label="Markierungen weg")]}
        self._sub_pages = []
        for i, (mname, tools) in enumerate(self.PILL_MODES):
            items = lesen if i == 0 else [self._abtn(ta[t], "text") for t in tools] + extra.get(i, [])
            page = self._page_of(items, 4)
            more = MoreButton(self.colors["text"], 34)    # «⋯»: Werkzeuge, die in der schmalen Leiste keinen Platz haben
            more.setObjectName("moreBtn")
            more.setToolTip("Weitere Werkzeuge")
            more.setVisible(False)
            page.layout().insertWidget(page.layout().count() - 1, more)
            self._sub_pages.append((page, items, more))
            subs.addWidget(page)
        self.cw["subs"] = subs
        self.cw["f_sub"] = self._float(subw)
        # Betriebsarten
        modes = QFrame()
        modes.setObjectName("pill")
        ml = QHBoxLayout(modes)
        ml.setContentsMargins(8, 8, 8, 8)
        ml.setSpacing(4)
        group = QButtonGroup(modes)
        for i, (mname, tools) in enumerate(self.PILL_MODES):
            b = QToolButton()
            b.setText(mname)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.setMinimumSize(84, 56)
            group.addButton(b, i)
            ml.addWidget(b)
        group.idClicked.connect(self._pill_mode_clicked)
        self.cw["modes"] = group
        self.cw["f_modes"] = self._float(modes)
        zp = QFrame()
        zp.setObjectName("lightPill")
        zl = QHBoxLayout(zp)
        zl.setContentsMargins(4, 0, 4, 0)
        zl.addWidget(self._abtn(self.a_zout, "icon", "iconBtn", size=18))
        zl.addWidget(h(self.zoom_label))
        zl.addWidget(self._abtn(self.a_zin, "icon", "iconBtn", size=18))
        zp.setFixedHeight(52)
        self.cw["f_zoom"] = self._float(zp)
        cpill = QFrame()
        cpill.setObjectName("lightPill")
        cl = QHBoxLayout(cpill)
        cl.setContentsMargins(12, 0, 12, 0)
        cl.addWidget(h(self.color_btn))
        cpill.setFixedHeight(52)
        self.cw["f_color"] = self._float(cpill)
        self.statusBar().hide()
        QTimer.singleShot(0, self._place_floats)

    def _fit_pill_margins(self):
        """Pillen-Designs: Abstand unter der Kopfzeile = Abstand zwischen der Menüschrift (Grundlinie) und der
        Dokument-Pille. Berechnet aus Schrift und Höhe der Menüleiste, gilt also für jede Schriftgrösse und Skalierung."""
        lay = getattr(self, "_pill_lay", None)
        if lay is None or self.design not in PILL_DESIGNS:
            return
        mb = self.menuBar()
        fm = mb.fontMetrics()
        mb_h = mb.height() if mb.isVisible() and mb.height() > 0 else mb.sizeHint().height()
        baseline = (mb_h + fm.ascent() - fm.descent()) / 2.0               # Grundlinie der zentrierten Menüschrift
        below = mb_h - baseline                                            # Rest der Menüleiste unter der Grundlinie
        m = lay.contentsMargins()
        want = int(round(below + m.top() + self._PILL_GAP_ADJ))
        if m.bottom() != want:
            lay.setContentsMargins(m.left(), m.top(), m.right(), want)

    def _rebuild_pagepill(self, total, current):
        lay = self.cw["pagelay"]
        if self._pagepill_n != total:
            while lay.count():
                it = lay.takeAt(0)
                if it.widget():
                    it.widget().deleteLater()
            self._page_tiles = []
            for i in range(total):
                b = PageTile(i + 1)
                b.clicked.connect(lambda _=False, n=i: self._tile_clicked(n, QApplication.keyboardModifiers()))
                lay.addWidget(b, 0, Qt.AlignHCenter)
                self._page_tiles.append(b)
            add = QPushButton("+")
            add.setObjectName("pageAdd")
            add.ensurePolished()
            self.cw["pageadd"] = add
            add.setFocusPolicy(Qt.NoFocus)
            add.setToolTip("Leere Seite danach einfügen" if total else "Neues Dokument mit leerer Seite")
            add.clicked.connect(lambda _=False: self._pill_add_page())
            lay.addWidget(add, 0, Qt.AlignHCenter)
            self._pagepill_n = total
            self._size_tiles()
            for i, t in enumerate(self._page_tiles):
                t.set_image(self.thumb_imgs.get(i), self.night_pages)
            self._thumb_later.start(150)
        for i, b in enumerate(self._page_tiles):
            on = (i == current)
            if b.property("current") != on:
                b.setProperty("current", on)
                b.style().unpolish(b)
                b.style().polish(b)
        self._sync_tile_selection()
        QTimer.singleShot(0, self._place_floats)
        QTimer.singleShot(30, self._scroll_page_tile)       # aktive Seite ins Bild rollen

    def _scroll_page_tile(self):
        cw = getattr(self, "cw", {})
        sc = cw.get("pagescroll")
        tiles = getattr(self, "_page_tiles", [])
        n = self.page_spin.value() - 1
        if sc is not None and 0 <= n < len(tiles):
            inner = sc.widget()                  # neue Kachelgrössen sofort anwenden, sonst ist der Rollbereich alt
            inner.layout().activate()
            inner.resize(inner.width(), max(inner.sizeHint().height(), sc.viewport().height()))
            sc.ensureWidgetVisible(tiles[n], 0, 12)
            self._queue_thumbs()

    def _step_page(self, d):
        if self.doc:
            self.view.goto_page(max(0, min(self.doc.page_count - 1, self.page_spin.value() - 1 + d)))

    def _pill_add_page(self):
        """«+» in der Seiten-Leiste: leere Seite danach einfügen; ohne Dokument ein neues Dokument mit einer leeren Seite."""
        if self.doc is None:
            self.new_document()
        else:
            self.a_blank_after.trigger()

    def _pill_mode_clicked(self, i):
        self.cw["subs"].setCurrentIndex(i)
        tools = self.PILL_MODES[i][1]
        if self.doc and tools and self.view.tool not in tools:
            self.choose_tool(tools[0])

    def _chrome_refresh(self):
        cw = getattr(self, "cw", None)
        if not cw or not hasattr(self, "view"):
            return
        tool = self.view.tool
        tname = next((x[1] for x in TOOLS if x[0] == tool), "")
        has = self.doc is not None
        total = self.doc.page_count if has else 0
        page = "Seite %d von %d" % (self.page_spin.value(), total) if has else ""
        zoom = "%d %%" % round(self.view.zoom * 100)
        base = os.path.basename(self.path) if self.path else (theme.tr("Unbenannt") if has else theme.tr("Kein Dokument"))
        for key, txt in (("sb_tool", "Aktiv: " + tname), ("sb_page", page), ("sb_zoom", zoom),
                         ("sb_name", base), ("ppage", "Seite %d / %d" % (self.page_spin.value(), total) if has else ""),
                         ("name", base),
                         ("name_state", "geändert" if self.modified else ("gespeichert" if has else "")),
                         ("ptitle", tname), ("phint", self._kt(TOOL_HINTS.get(tool, "")).split(": ", 1)[-1])):
            if key in cw:
                cw[key].setText(txt)
        if "toolstrip" in cw:
            QTimer.singleShot(0, cw["toolstrip"].fit)          # aktives Werkzeug bleibt sichtbar
        if "pagepill" in cw:
            self._rebuild_pagepill(total, self.page_spin.value() - 1)
            QTimer.singleShot(0, self._place_floats)          # aktives Werkzeug bleibt in der schmalen Leiste sichtbar
        if "grp_text" in cw:
            cw["grp_text"].setVisible(tool in BOX_TOOLS)
            cw["grp_draw"].setVisible(tool not in BOX_TOOLS + REDACT_TOOLS)      # Farbe/Stärke immer erreichbar
            cw["grp_redact"].setVisible(tool in REDACT_TOOLS)
            self._fit_panels()                                                    # Eigenschaften-Bereich, wenn Platz da ist
        if self.design == "palette" and "sb_tool" in cw:
            cw["sb_tool"].setText(tname)
        if "modes" in cw:
            for i, (_, tools) in enumerate(self.PILL_MODES):
                if tool in tools:
                    cw["modes"].button(i).setChecked(True)
                    cw["subs"].setCurrentIndex(i)
                    break
            else:
                if cw["modes"].checkedId() < 0:
                    cw["modes"].button(0).setChecked(True)

    def _focus_search(self):
        """Strg+F: dasselbe Feld wie Strg+K, aber im Modus «Im Dokument» (Textfunde zuerst)."""
        self.cmd_field.activate("doc")

    def palette_popup(self):
        if getattr(self, "_palette", None) is None:
            self._palette = CommandPalette(self)
        return self._palette

    def open_palette(self):
        """Strg+K / Klick: Befehlsfeld in der Leiste aufklappen, Vorschläge erscheinen darunter."""
        self.cmd_field.activate()
        self.palette_popup()

    def _cmd_stage(self):
        """Stufe 1: Zahlenfeld und volles Such-/Befehlsfeld (340 px) · 2: schmaleres Feld (260 px) · 3: nur die runde
        Lupe (34 px). Die Stufe wird bei jeder Grössenänderung aus dem tatsächlichen Platzbedarf der Leiste neu
        berechnet (Hysterese 24 px). Das Zahlenfeld wird nie gestaucht; die Mindestbreite begrenzt das Fenster."""
        w = self.width()
        cur = getattr(self, "_stage", None)
        h = 24
        top = getattr(self, "_top_bar", None)
        if top is None:                                   # Design «Klassisch»: Werkzeugleisten, feste Schwellen
            t1, t2 = 1500, 1250
        else:
            wc = self.cmd_field.wc
            base = top.minimumSizeHint().width() - (self.cmd_field.width() - wc)
            t1 = base + CmdField.W_FULL - wc + h
            t2 = base + CmdField.W_MERGED - wc + h
        if w >= t1 + (0 if cur == 1 else h):
            return 1
        return 2 if w >= t2 + (h if cur == 3 else 0) else 3

    def _update_cmd_mode(self):
        """Die Stufen wechseln beim Ändern der Fensterbreite automatisch."""
        stage = self._cmd_stage()
        if stage == getattr(self, "_stage", None) and self.cmd_field.compact == (stage == 3):
            return
        self._stage = stage
        self.cmd_field.set_stage(stage)
        for wdg in (self.search_edit, getattr(self, "_search_wrap", None)):     # die eigene Suchzeile entfällt
            if wdg is not None:
                wdg.setVisible(False)
        self.search_label.setVisible(False)
        if self.cmd_field.active:
            self.cmd_field.reposition()
            self.palette_popup().fill(self.cmd_field.edit.text())
        QTimer.singleShot(0, self._apply_min_width)
        QTimer.singleShot(60, self._apply_min_width)

    def _apply_min_width(self):
        """Fenster nie schmaler als die Kopfzeile: Mindestbreite = Breite, die die Leiste in der aktuellen Stufe braucht
        (Zahlenfeld, Suche/Lupe bleiben vollständig sichtbar). Im Design «Klassisch» mindestens 1040 px, sonst
        verschwänden Suche, Befehl und Linienstärke im Überlauf-Menü der Werkzeugleiste."""
        cw = self.centralWidget()
        for tb in getattr(self, "_chrome_tbs", []):          # Werkzeugleisten: Grössen neu berechnen (sonst Überlauf)
            tb.updateGeometry()
            if tb.layout() is not None:
                tb.layout().invalidate()
                tb.layout().activate()
        top = getattr(self, "_top_bar", None)
        if top is not None:                                  # Kopfzeile: Masse nie veraltet (Feldbreite hat sich geändert)
            for wd in reversed(top.findChildren(QWidget)):        # von innen nach aussen (Zwischenspeicher der Layouts leeren)
                wd.updateGeometry()
                if wd.layout() is not None:
                    wd.layout().invalidate()
            top.layout().invalidate()
            top.layout().activate()
        if cw.layout() is not None:
            cw.layout().invalidate()
            cw.layout().activate()
        need = cw.minimumSizeHint().width()
        if top is not None:                                  # immer aus der kleinsten Stufe (Lupe) berechnen, nie aus der aktuellen
            delta = max(0, self.cmd_field.maximumWidth() - self.cmd_field.wc) if self.cmd_field.maximumWidth() < 5000 else 0
            if top.minimumSizeHint().width() >= need:
                need -= delta
        if self.design == "sidebar" and top is not None:    # Mindestbreite unabhängig von den Seitenleisten (die klappen ein)
            need = max(top.minimumSizeHint().width() - delta, self._rail_w() + self.DOC_MIN + 36)
        if self.design in PILL_DESIGNS and "f_modes" in self.cw:       # Betriebsarten-Leiste mit 12 px Rand links und rechts
            extra = self.width() - self.right_host.width()
            need = max(need, self.cw["f_modes"].sizeHint().width() + 2 * self.FLOAT_M + extra)
        if self.design in ("classic", "twobar"):
            need = max(need, 1040)
        scr = self.screen()
        if scr is not None and self.CAP_TO_SCREEN:           # nie breiter als der Bildschirm
            need = min(need, scr.availableGeometry().width())
        if self.minimumWidth() != need:
            self.setMinimumWidth(need)
        self._update_cmd_mode()                              # Stufe mit den neuen Massen erneut prüfen (nie veraltet)
        self._apply_min_height()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "cmd_field"):
            self._fit_panels()
            self._fit_pill_margins()
            self._update_cmd_mode()
            QTimer.singleShot(0, self._apply_min_width)
            if self.cmd_field.active:
                self.cmd_field.reposition()
                self.palette_popup().place()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange and hasattr(self, "cmd_field"):   # Maximieren / Wiederherstellen
            QTimer.singleShot(0, self._update_cmd_mode)
            QTimer.singleShot(80, self._update_cmd_mode)

    def set_design(self, key):
        key = key if key in DESIGN_KEYS else "classic"
        self.design = key
        if self.settings.value("oberflaeche") != theme.DESIGN_NAMES[key]:
            self.settings.setValue("oberflaeche", theme.DESIGN_NAMES[key])      # sofort gespeichert, als Text
        if self.settings.contains("design"):
            self.settings.remove("design")                                       # alter Schlüssel (Migration)
        if key in self.design_actions:
            self.design_actions[key].setChecked(True)
        if hasattr(self, "theme_mode"):
            self.apply_theme(self.theme_mode)

    def open_settings(self):
        dlg = SettingsDialog(self, DESIGNS, self.design, self.theme_mode, theme.LANG)
        if dlg.exec() == QDialog.Accepted:
            self.theme_mode = dlg.mode
            self.set_design(dlg.design)
            if dlg.language != theme.LANG:
                self.settings.setValue("language", dlg.language)
                nl = chr(10) * 2
                QMessageBox.information(self, APP_NAME, "Die Sprache wird nach einem Neustart des Programms geändert."
                                        + ("" if theme.LANG == "de" else nl + "The language will change after "
                                           "restarting the program."))

    def _fill_insert_menu(self, m):
        for a in (self.a_image, self.a_clip, self.a_signature):
            m.addAction(a)
        sm = m.addMenu("🔖 Stempel")
        sm.addActions(self.stamp_actions)
        sm.addSeparator()
        sm.addAction(self.a_stamp_text)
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
        m.addAction(self._act("Beenden", self.close, cmd="file.quit"))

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
        m.addAction(self._act("Alle Markierungen der Seite entfernen", self.clear_page_marks, cmd="edit.clear_page_marks"))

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
        m.addAction(self._act("Originalgrösse (100 %)", lambda: self.view.set_zoom(1.0), cmd="view.actual"))
        m.addSeparator()
        tm = m.addMenu("Design")
        for a in self.theme_actions.values():
            tm.addAction(a)
        tm.addSeparator()
        tm.addAction(self.a_night)                   # derselbe Schalter wie unter «Ansicht»
        dm = m.addMenu("Oberfläche")
        for a in self.design_actions.values():
            dm.addAction(a)
        m.addAction(self.a_settings)
        m.addAction(self.a_cmd)
        m.addAction(self.a_night)
        m.addSeparator()
        pa = self._act("Alle PDFs in geschützter Ansicht öffnen", self.toggle_protect_always, checkable=True,
                       cmd="view.protect_always")
        pa.setChecked(self.settings.value("protected_always", "false") == "true")
        m.addAction(pa)
        m.addSeparator()
        sa = self._act("Seitenleiste anzeigen", self._toggle_sidebar, checkable=True, cmd="view.sidebar")
        sa.setChecked(True)
        self.a_sidebar = sa
        m.addAction(sa)
        m.addAction(self._act("Lesezeichen", lambda: self._show_side_tab(1), cmd="view.bookmarks"))
        m.addAction(self._act("Kommentarliste", lambda: self._show_side_tab(2), cmd="view.comments"))

        m = mb.addMenu("&Hilfe")
        m.addAction(self._act("Tastenkürzel…", self.show_shortcuts, cmd="help.shortcuts"))
        m.addAction(self._act("Über…", self.about, cmd="help.about"))

    # ======================================================================
    # Design
    # ======================================================================
    def apply_theme(self, mode):
        self.theme_mode = mode if mode in ("system", "light", "dark") else "system"
        if self.settings.value("theme") != self.theme_mode:
            self.settings.setValue("theme", self.theme_mode)
        self.theme_actions[self.theme_mode].setChecked(True)
        self.design_actions[self.design].setChecked(True)
        self.colors = apply_theme(QApplication.instance(), self.theme_mode, self.design)
        pages_changed = self._set_page_mode()           # vor den Vorschaubildern: passende Platzhalter
        self._build_chrome()
        self.view.setBackgroundBrush(QColor(self.colors["view_bg"]))
        self.thumbs.number_color = QColor(self.colors["muted"])
        self.thumbs.sel_color = QColor(self.colors["sel_bg"])
        self.thumbs.sel_border = QColor(self.colors["checked_border"])
        self.thumbs.hover_color = QColor(self.colors["hover"])
        self.thumbs.viewport().update()
        self._fit_sidebar_min()
        if self.doc:
            self._build_thumbs()
        self._update_color_btn()
        self._update_security_state()                   # Farben der Anzeige passen zum neuen Untergrund
        if pages_changed:
            self._redraw_pages()
        else:
            self._update_night_hint()
        theme.retranslate(self)

    def toggle_night(self, on):
        """Schalter «PDF-Seiten im dunklen Modus abdunkeln». Nur die Anzeige: Dokument, Speichern, Drucken und Export
        bleiben unberührt."""
        self.dark_pages = on
        self.a_night.setChecked(on)
        self.settings.setValue("dark_pages", "true" if on else "false")
        if self._set_page_mode():
            self._reset_thumbs()
            self._redraw_pages()

    def _set_page_mode(self):
        """Seiten sind dunkel, wenn der Farbmodus dunkel und der Schalter ein ist. True: hat sich geändert."""
        dark_ui = bool(self.colors.get("is_dark"))
        self.a_night.setEnabled(dark_ui)            # im hellen Modus ausgegraut: die Seite bleibt weiss
        want = self.dark_pages and dark_ui
        changed = want != self.night_pages
        self.night_pages = self.thumbs.night = want
        return changed

    def _redraw_pages(self):
        if self.doc:
            self.view.rebuild()                     # alle Seitenbilder verwerfen: keine Mischung hell/dunkel
        if getattr(self, "inline_edit", None) is not None:
            self.inline_edit.apply_colors()
        self._update_night_hint()

    def _update_night_hint(self):
        """Hinweis «nur Anzeige»: in der Statusleiste, in den Pillen-Designs (ohne Statusleiste) über der Seite."""
        text = theme.tr("PDF-Seiten dunkel – nur Anzeige")
        lab = getattr(self, "night_label", None)
        if lab is None:
            lab = self.night_label = QLabel()
            self.statusBar().addPermanentWidget(lab)
            over = self.night_overlay = QLabel(self.view)   # nicht am Viewport: dort wandert es beim Blättern mit
            over.setAttribute(Qt.WA_TransparentForMouseEvents)
            over.setStyleSheet("background: rgba(30,30,30,210); color: #e8eaed; border-radius: 9px; "
                               "padding: 4px 10px;")
        pills = self.design in PILL_DESIGNS
        lab.setText(text)
        lab.setVisible(self.night_pages and not pills)
        over = self.night_overlay
        over.setText(text)
        over.adjustSize()
        over.move(max(0, self.view.viewport().width() - over.width() - 12), 8)
        over.setVisible(self.night_pages and pills)
        over.raise_()

    # ======================================================================
    # Status / Titel
    # ======================================================================
    def _update_title(self):
        name = os.path.basename(self.path) if self.path else (theme.tr("Unbenannt") if self.doc else theme.tr("Kein Dokument"))
        lock = " 🔒" if self.open_password else ""
        self.setWindowTitle("%s%s%s – %s" % ("● " if self.modified else "", name, lock, APP_NAME))
        self._chrome_refresh()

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
        if has and getattr(self, "protected", None):                     # ab 2.0.2: geschützte Ansicht
            edit = [a for t, a in self.tool_actions.items() if t not in (T_VIEW, T_SELECT)]
            edit += [a for a in self.page_actions if a is not self.a_extract]
            edit += [self.a_save, self.a_mark_hits, self.a_redact_hits, self.a_watermark, self.a_pagenums,
                     self.a_bm_add, self.a_bm_ren, self.a_bm_del, self.a_undo, self.a_redo]
            for a in edit:
                a.setEnabled(False)
            for w in (self.color_btn, self.width_spin, self.insert_btn, self.shape_btn, self.mark_btn,
                      self.redact_btn):
                w.setEnabled(False)
        self._update_protect_banner()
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
        self._chrome_refresh()

    def on_view_scrolled(self, pno):
        self.page_spin.blockSignals(True)
        self.page_spin.setValue(pno + 1)
        self.page_spin.blockSignals(False)
        self._chrome_refresh()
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
            return self.prepare_stamp(theme.tr(STAMPS[0][0]), STAMPS[0][1])
        self.set_tool(tool)

    def set_tool(self, tool):
        if getattr(self, "inline_edit", None) is not None:
            self.finish_inline_text()
        if not self.doc:
            return
        if tool not in (T_VIEW, T_SELECT) and self.protection_blocks():   # ab 2.0.2: geschützte Ansicht
            tool = T_VIEW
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
        self._chrome_refresh()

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
    # PDF-Dienst (isoliert, in der Sandbox)
    # ======================================================================
    def _make_service(self):
        return svcmod.ServiceClient(font_catalog=fonts.catalog())

    def _service_failed(self, ex):
        """Sandbox nicht eingerichtet/bestätigt: KEINE PDF-Verarbeitung (fail-closed, kein Rückfall)."""
        QMessageBox.critical(
            self, APP_NAME, "Der geschützte PDF-Dienst konnte nicht sicher gestartet werden.\n\n%s\n\n"
            "Aus Sicherheitsgründen werden keine PDFs verarbeitet. Bitte das Programm neu starten; tritt der Fehler "
            "weiter auf, das Setup erneut ausführen (Dokumentation: «Sandbox-Diagnose»)." % plain(ex))

    def _service_crashed(self, ex):
        """Dienst abgestürzt/hängt/Protokollfehler: neu starten und den letzten bestätigten Stand laden."""
        self.svc.kill()
        self.page_info_cache.clear()
        self._update_security_state()
        if not self.doc or not self.checkpoint:
            QMessageBox.warning(self, APP_NAME, "%s\n\nDer PDF-Dienst wurde beendet." % plain(ex))
            return
        try:
            self.svc.start()
            res, _ = self.svc.call("load_state", payload=self.checkpoint)
        except (svcmod.ServiceError, sandbox.SandboxError) as ex2:
            self._close_document()
            QMessageBox.critical(self, APP_NAME, "%s\n\nDer PDF-Dienst konnte nicht neu gestartet werden (%s). "
                                 "Das Dokument wurde geschlossen; die Datei auf der Festplatte ist unverändert."
                                 % (plain(ex), plain(getattr(ex2, "message", ex2))))
            return
        self.doc = DocModel(res["doc"]["pages"])
        self._structure_changed(modified=self.modified)
        self._update_security_state()
        QMessageBox.warning(self, APP_NAME, "%s\n\nDer PDF-Dienst wurde neu gestartet. Die letzte Aktion wurde nicht "
                            "ausgeführt; der vorherige Stand ist wiederhergestellt." % plain(ex))

    def call(self, op, payload=b"", quiet=False, title=None, **args):
        """Operation im PDF-Dienst. Rückgabe (ergebnis, binärteil) oder None (Meldung wurde angezeigt)."""
        if op != "new_document" and self.protection_blocks(op):      # ab 2.0.2: geschützte Ansicht
            return None
        try:
            return self.svc.call(op, payload, **args)
        except svcmod.ServiceCrashed as ex:
            self._service_crashed(ex.message)
        except svcmod.ServiceError as ex:
            if not quiet:
                QMessageBox.warning(self, title or APP_NAME, plain(ex.message))
        except sandbox.SandboxError as ex:
            self._service_failed(ex)
        return None

    def mutate(self, op, payload=b"", msg=None, quiet=False, title=None, push_undo=True, **args):
        """
        Ändernde Operation: der Dienst arbeitet transaktional. Bei Erfolg: alter Stand -> Rückgängig,
        neuer Stand = Wiederherstellungspunkt (self.checkpoint), betroffene Seiten neu laden.
        Rückgabe: Ergebnis oder None.
        """
        if not self.doc and op not in ("new_document",):
            return None
        if op != "new_document" and self.protection_blocks(op):      # ab 2.0.2: geschützte Ansicht
            return None
        if getattr(self, "inline_edit", None) is not None:   # 2.0.2: offene Direkteingabe zuerst als eigenen Schritt anlegen
            self.finish_inline_text()
        before = Snap(self.checkpoint or b"")
        before.meta = self._redaction_state()
        r = self.call(op, payload, quiet=quiet, title=title, **args)
        if r is None:
            return None
        res, out = r
        if out:
            if push_undo and len(before):
                self.undo_stack.append(before)
                self.redo_stack.clear()
                self._trim_undo()
            self.checkpoint = out
        st = res["doc"]
        if out or st["structure"]:
            if st["structure"] or "pages" in st:
                self.doc = DocModel(st["pages"])
                self._structure_changed(select=res.get("select") or None)
            else:
                for p in st["changed"]:
                    self._page_changed(p)
        if msg:
            self.statusBar().showMessage(msg, 5000)
        return res

    def _missing_chars(self, spec, text):
        self._ensure_font(spec)
        r = self.call("font_missing", quiet=True, spec=spec, text=text[:60_000])
        return r[0]["missing"] if r else []

    def _ensure_font(self, spec):
        try:
            self.svc.ensure()
            self.svc.ensure_font(spec, fonts.read_font)
        except (svcmod.ServiceError, sandbox.SandboxError):
            pass

    def _render_formula(self, tex, spec, size, color):
        self._ensure_font(spec)
        r = self.call("formula_render", quiet=True, tex=tex[:2000], spec=spec, size=float(size),
                      color=list(color), zoom=2.0)
        if r is None:
            return None, "Die Vorschau ist nicht verfügbar."
        res, data = r
        if not res["ok"]:
            return None, res["error"]
        return rgb_image(res, data), ""

    def _import_image_file(self, path):
        """Bilddatei: Bytes lesen (ohne Interpretation), prüfen und dekodieren im Dienst.
        Rückgabe (einzufügende_bytes, breite, höhe)."""
        return self._import_image_bytes(sec.read_file_bounded(path, sec.MAX_IMAGE_BYTES, "Das Bild"))

    def _import_image_bytes(self, data):
        """Kodierte Bildbytes (Datei oder Zwischenablage) im Dienst prüfen und dekodieren."""
        try:
            res, out = self.svc.call("image_import", payload=data)
        except svcmod.ServiceCrashed as ex:
            self._service_crashed(ex.message)
            raise sec.SecurityError("Das Bild konnte nicht verarbeitet werden.")
        except svcmod.ServiceError as ex:
            raise sec.SecurityError(ex.message)
        except sandbox.SandboxError as ex:
            self._service_failed(ex)
            raise sec.SecurityError("Der PDF-Dienst ist nicht verfügbar.")
        return out, res["w"], res["h"]

    def _load_signature_image(self, path):
        """Unterschrift aus Bilddatei: dekodiert im Dienst, zurück nur als Bildpunkte (RGBA)."""
        data = sec.read_file_bounded(path, sec.MAX_IMAGE_BYTES, "Das Bild")
        try:
            res, out = self.svc.call("image_preview", payload=data, max_w=2000, max_h=1000)
        except svcmod.ServiceError as ex:
            raise sec.SecurityError(ex.message)
        except sandbox.SandboxError:
            raise sec.SecurityError("Der PDF-Dienst ist nicht verfügbar.")
        return rgba_image(res["w"], res["h"], out)

    # ======================================================================
    # Datei
    # ======================================================================
    def new_document(self):
        if not self.maybe_save():
            return
        try:
            self.svc.ensure()
        except sandbox.SandboxError as ex:
            return self._service_failed(ex)
        r = self.call("new_document", width=595, height=842)
        if r is None:
            return
        res, out = r
        self._load_doc(DocModel(res["doc"]["pages"]), None, checkpoint=out)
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
        box.setTextFormat(Qt.PlainText)
        box.setText("«%s» öffnen – wo?" % os.path.basename(path))
        box.setInformativeText("In diesem Fenster: «%s» wird geschlossen%s.\n"
                               "In neuem Fenster: beide PDFs bleiben offen."
                               % (plain(os.path.basename(self.path or theme.tr("Unbenannt"))),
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

    def _open_bytes(self, op, data, label, **args):
        """open/insert_pdf mit Passwortabfrage. Rückgabe (ergebnis, binärteil, passwort) oder None."""
        if op != "open" and self.protection_blocks(op):              # ab 2.0.2: geschützte Ansicht
            return None
        password = None
        while True:
            try:
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    res, out = self.svc.call(op, payload=data, password=password, **args)
                finally:
                    QApplication.restoreOverrideCursor()
            except svcmod.ServiceCrashed as ex:
                self._service_crashed(ex.message)
                raise sec.SecurityError(ex.message)
            except svcmod.ServiceError as ex:
                raise sec.SecurityError(ex.message)
            if res["status"] == "confirm":
                # Standardgrenzen überschritten (harte Höchstgrenzen gelten weiter): nur nach ausdrücklicher Bestätigung
                if args.get("extended") or not self._confirm_extended(label, res.get("reason", "")):
                    return None
                args = dict(args, extended=True)
                continue
            if res["status"] != "password":
                self._last_open_extended = bool(args.get("extended"))
                return res, out, password
            pw, ok = QInputDialog.getText(self, "Passwort", "«%s» ist geschützt. Passwort:" % plain(label),
                                          QLineEdit.Password)
            if not ok:
                return None
            password = pw

    def _confirm_extended(self, label, reason):
        """Warnung + ausdrückliche Bestätigung für erweiterte Ressourcengrenzen (Vorgabe: Nein)."""
        r = QMessageBox.warning(
            self, "Sehr grosse PDF",
            "«%s» überschreitet die Standardgrenzen:\n\n%s\n\nPrüfen und Bearbeiten brauchen deutlich mehr Zeit "
            "und Arbeitsspeicher. Die festen Höchstgrenzen, die Sandbox und alle Prüfungen bleiben unverändert "
            "aktiv.\n\nMit erweiterten Grenzen öffnen?" % (plain(label), plain(reason)),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return r == QMessageBox.Yes

    def open_file(self, path):
        """Fremde PDF öffnen: Bytes lesen (Grösse/Kennung), alles Weitere im isolierten Dienst (dort: Grenzen,
        jede Seite darstellen, aktive Inhalte erkennen, neu schreiben)."""
        try:
            data = sec.read_pdf_bytes(path)
            fp = sec.file_fingerprint(path, data)
        except sec.SecurityError as ex:
            QMessageBox.warning(self, APP_NAME, "«%s» kann nicht geöffnet werden.\n\n%s"
                                % (plain(os.path.basename(path)), plain(ex)))
            return False
        try:
            self.svc.ensure()
        except sandbox.SandboxError as ex:
            self._service_failed(ex)
            return False
        try:
            r = self._open_bytes("open", data, os.path.basename(path))
        except sec.SecurityError as ex:
            QMessageBox.warning(self, APP_NAME, "«%s» kann nicht geöffnet werden.\n\n%s"
                                % (plain(os.path.basename(path)), plain(ex)))
            return False
        del data
        if r is None:
            return False
        res, out, password = r
        self._load_doc(DocModel(res["doc"]["pages"]), path, password, checkpoint=out)
        self.disk_fp = fp
        self._add_recent(path)
        sec.cleanup_stale_temp(os.path.dirname(os.path.abspath(path)))
        self.active_info = {k: v for k, v in res.get("active", [])}
        self.open_info = {"pages": res["doc"]["page_count"], "pages_checked": res.get("pages_checked", 0),
                          "embedded": res.get("embedded", 0), "extended": getattr(self, "_last_open_extended", False)}
        self.redaction_state = None
        self.clean_unverified = False
        # ab 2.0.2: geschützte Ansicht für Dateien unbekannter Herkunft bzw. mit aktiven Inhalten
        self.protected = pv.reasons(path, self.active_info,
                                    always=self.settings.value("protected_always", "false") == "true") or None
        if self.protected:
            self.set_tool(T_VIEW)
        self._update_protect_banner()
        self._update_enabled()
        self._update_security_state()
        self._show_active_info()
        if res.get("repaired"):
            self.statusBar().showMessage("Hinweis: Die Datei war beschädigt und wurde beim Öffnen repariert. "
                                         "Inhalt bitte prüfen.", 10000)
        return True

    def _close_document(self):
        if getattr(self, "inline_edit", None) is not None:
            self.finish_inline_text(commit=False)
        self.protected = None
        self.doc = None
        self.open_info, self.redaction_state, self._clean_left = {}, None, []
        self.checkpoint = b""
        self.path = None
        self.modified = False
        self.undo_stack, self.redo_stack = [], []
        self._invalidate_caches()
        self.view.rebuild(keep_position=False)
        self._build_thumbs()
        self.refresh_bookmarks()
        self.comments.clear()
        self._update_title()
        self._update_enabled()
        self._update_security_state()

    def _load_doc(self, doc, path, password=None, checkpoint=b""):
        self.protected = None                  # neu bestimmt in open_file (eigene/neue Dokumente: nicht geschützt)
        self.doc = doc
        self.checkpoint = checkpoint
        self.path = path
        self.open_password = password
        self.modified = False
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
        self.page_count.setText("/ %d" % doc.page_count)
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
        self.open_info, self.redaction_state, self._clean_left = {}, None, []
        self._update_security_state()
        self.set_tool(T_VIEW)
        if self.search_edit.text():
            self.run_search()

    def show_display_warning(self, text, short="⚠ X11: Eingaben/Bildschirm nicht geschützt"):
        """ab 2.1.0 (Linux): ständige, rot hervorgehobene Warnung in der Statusleiste + Hinweis beim Start
        (X11-Sitzung; beschreibbarer Programmordner)."""
        labels = self.__dict__.setdefault("display_warning_labels", {})
        lab = labels.get(short)
        if lab is None:
            lab = labels[short] = QLabel(short)
            lab.setObjectName("DisplayWarning")
            lab.setStyleSheet("QLabel#DisplayWarning { color: white; background: #b00020; padding: 1px 6px; "
                              "font-weight: bold; }")
            self.statusBar().addPermanentWidget(lab)
            QMessageBox.warning(self, APP_NAME, text)
        lab.setToolTip(text)

    def _update_security_state(self):
        """Ständige Anzeige des Sicherheitszustands (Statusleiste). Nie grün, wenn Prüfungen übersprungen wurden."""
        lab = getattr(self, "sec_label", None)
        if lab is None:
            lab = self.sec_label = QLabel()
            lab.setObjectName("SecurityState")
            self.statusBar().addPermanentWidget(lab)
        if not self.doc:
            lab.setText("")
            lab.setToolTip("")
            return
        info = dict(getattr(self, "open_info", {}) or {})
        info.update(active=self.active_info, service_alive=bool(self.svc and self.svc.running),
                    redaction=getattr(self, "redaction_state", None),
                    clean_unverified=bool(getattr(self, "_clean_left", None)),
                    protected=bool(getattr(self, "protected", None)))
        states = secstate.document_states(info)
        text, tone = secstate.summary(states)
        base = {"ok": "#1b7f3b", "info": "#555555", "warn": "#9a6700", "bad": "#b42318"}[tone]
        color = theme.readable_color(base, self.colors["bg"])          # ab 2.2.0: Kontrast >= 4,5:1 zum Untergrund
        lab.setText("🛡 " + text)
        lab.setStyleSheet("color:%s; padding:0 6px;" % color)
        lab.setToolTip("Sicherheitszustand des Dokuments:\n" + "\n".join("• " + st[1] for st in states))

    def _show_active_info(self):
        """Sicherheitshinweis, wenn die PDF aktive Inhalte enthält (werden nie ausgeführt)."""
        risky = {k: v for k, v in self.active_info.items() if k != "Webadresse (Link)"}
        if not risky:
            return
        self.statusBar().showMessage(
            "Sicherheitshinweis: Diese PDF enthält %s. Der PDF Editor führt nichts davon aus. "
            "Entfernen: Datei → Dokument bereinigen…" % ", ".join("%s (%d)" % (theme.tr_report(k), n) for k, n in sorted(risky.items())),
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
            a.setToolTip(html.escape(p))
            a.triggered.connect(lambda _=False, p=p: self.open_path(p))
        self.recent_menu.addSeparator()
        self.recent_menu.addAction("Liste leeren").triggered.connect(lambda: self.settings.setValue("recent", []))

    def _save_options(self, extra=None):
        """Immer vollständig neu schreiben (nie inkrementell). Nach Schwärzen: alte Objekte restlos entfernen."""
        opts = dict(garbage=4, deflate=True, clean=True) if self.redacted else dict(garbage=3, deflate=True,
                                                                                   clean=False)
        if self.open_password and not (extra and "encryption" in extra):
            opts["encryption"] = {"user_pw": self.open_password, "owner_pw": self.open_password}
        opts.update(extra or {})
        return opts

    def _regions_now(self):
        """Geschwärzte Flächen [(seite, rect)] mit aktueller Seitennummer (Seiten können verschoben/gelöscht
        worden sein). Zuordnung über die Seiten-Objektnummer (xref), die der Dienst liefert."""
        idx = {self.doc[i].xref: i for i in range(self.doc.page_count)}
        return [(idx[pxref], geom.Rect(r)) for pxref, r in self.redaction_regions if pxref in idx]

    def _audit(self):
        """Gesamtprüfung des bearbeiteten Dokuments im Dienst (vor dem Speichern)."""
        r = self.call("audit", quiet=True, regions=[[x, list(r)] for x, r in self.redaction_regions],
                      full_terms=sorted(self.redacted_full_terms), hidden_terms=sorted(self.redacted_terms),
                      digests=sorted(self.redacted_image_digests))
        if r is None:
            return {}, ["Gesamtprüfung (PDF-Dienst nicht verfügbar)"]
        res = r[0]
        return {t: dict(pl) for t, pl in res["found"]}, list(res["unchecked"])

    def _confirm_unchecked(self, items, saving=True):
        """Ausdrückliche Ausnahme für NICHT prüfbare Inhalte (Vorgabe: Nein). Rückgabe True = akzeptiert."""
        r = QMessageBox.question(
            self, "Prüfung unvollständig",
            "Folgende Inhalte konnten NICHT geprüft werden – ob sie geschwärzte Informationen enthalten, ist "
            "unbekannt:\n\n%s\n\nEmpfohlen: «Nein» und die Inhalte mit «Datei → Dokument bereinigen…» "
            "entfernen.\n\nTrotzdem %s?" % (plain("\n".join("• " + u for u in items[:12])),
                                              "speichern" if saving else "fortfahren"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r == QMessageBox.Yes:
            self._accepted_unchecked = set(getattr(self, "_accepted_unchecked", set())) | set(items)
            return True
        return False

    def _verify_saved_file(self, raw, password, expected_pages, regions):
        """
        Unabhängige Prüfung der GESPEICHERTEN Datei (zurückgelesen von der Festplatte) in einem FRISCHEN
        PDF-Dienst, der das bearbeitete Dokument nie gesehen hat. Rückgabe dict oder SecurityError.
        """
        redaction = self.secret_redacted
        extra = {"clean": dict(self._sanitize_opts)} if getattr(self, "_sanitized", False) and \
            getattr(self, "_sanitize_opts", None) else {}
        v = self._make_service()
        try:
            res, _ = v.call("verify_saved", payload=raw, password=password, expected_pages=expected_pages,
                            redaction=redaction, regions=[[p, list(r)] for p, r in regions],
                            full_terms=sorted(self.redacted_full_terms), hidden_terms=sorted(self.redacted_terms),
                            digests=sorted(self.redacted_image_digests), **extra)
        except svcmod.ServiceError as ex:
            raise sec.SecurityError("Prüfung der gespeicherten Datei: %s" % ex.message)
        except sandbox.SandboxError as ex:
            raise sec.SecurityError("Die Prüfung der gespeicherten Datei ist nicht möglich (Sandbox: %s)." % ex)
        finally:
            v.shutdown()
        return res

    def _verifier(self, password, expected_pages, regions=None, accepted=None):
        """Prüfung der Zwischendatei, bevor sie die Zieldatei ersetzt. Reste, die nicht ausdrücklich akzeptiert
        wurden, und Strukturprobleme brechen ab; nicht prüfbare Inhalte nur mit ausdrücklicher Bestätigung."""
        regions = self._regions_now() if regions is None else regions
        accepted = set(getattr(self, "_accepted_residue", set())) if accepted is None else accepted

        def verify(raw):
            res = self._verify_saved_file(raw, password, expected_pages, regions)
            self._clean_left = list(res.get("clean_left") or [])
            if self._clean_left:
                r = QMessageBox.question(
                    self, "Bereinigung nicht bestätigt",
                    "Die gespeicherte Datei enthält noch Inhalte, die beim Bereinigen entfernt werden sollten:\n\n%s"
                    "\n\nTrotzdem speichern? (Die Datei gilt dann NICHT als bereinigt.)"
                    % plain("\n".join("• " + c for c in self._clean_left[:12])),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if r != QMessageBox.Yes:
                    raise sec.SecurityError("Die Bereinigung der gespeicherten Datei ist nicht bestätigt. Sie wurde "
                                            "NICHT gespeichert; die vorhandene Datei ist unverändert.")
            if not self.secret_redacted:
                return
            found = {t: dict(pl) for t, pl in res["found"]}
            new = {k: v for k, v in found.items() if k not in accepted}
            for pr in res["problems"]:
                new[pr] = {"Datei": 1}
            if new:
                raise sec.RedactionError(
                    "Die gespeicherte Datei enthält noch geschwärzte Inhalte (%s). Sie wurde NICHT gespeichert; "
                    "die vorhandene Datei ist unverändert." % ", ".join(theme.tr_report(k) for k in sorted(new)[:5]))
            unchecked = list(res["unchecked"])
            open_items = [u for u in unchecked if u not in getattr(self, "_accepted_unchecked", set())]
            if open_items and not self._confirm_unchecked(open_items):
                raise sec.RedactionError(
                    "Die gespeicherte Datei konnte nicht vollständig geprüft werden (%s). Sie wurde NICHT "
                    "gespeichert; die vorhandene Datei ist unverändert." % "; ".join(theme.tr_report(x) for x in open_items[:3]))
            self._final_check = ({k: v for k, v in found.items() if k in accepted}, unchecked)
        return verify

    def _write(self, path, pages=None, regions=None, accepted=None, **extra):
        """PDF im Dienst erzeugen, sicher schreiben und die geschriebene Datei unabhängig prüfen."""
        opts = self._save_options(extra)
        if pages:
            opts["pages"] = pages
        enc = opts.get("encryption")
        password = (enc.get("user_pw") or enc.get("owner_pw")) if enc else None
        res, data = self.svc.call("export", **opts)
        sec.cleanup_stale_temp(os.path.dirname(os.path.abspath(path)))
        sec.atomic_write(path, data, verify=self._verifier(password, res["page_count"], regions, accepted))
        return res

    def _format_found(self, found):
        # Fundorte («Textfeld-Daten», «Objekt 7») und die Bezeichnungen des Programms («Originalbild aus geschwärzter
        # Fläche») werden übersetzt; die geschwärzten Begriffe selbst sind Dokumentinhalt und bleiben unverändert.
        def name(t):
            return theme.tr_report(t) if t.startswith(("Originalbild", "Geschwärzte Fläche")) else t
        lines = ["• «%s»: %s" % (name(t), ", ".join("%s (%d)" % (theme.tr_report(k), n) for k, n in p.items()))
                 for t, p in list(sorted(found.items()))[:12]]
        if len(found) > 12:
            lines.append(theme.tr("… und %d weitere") % (len(found) - 12))
        return plain("\n".join(lines))

    def _active_content(self):
        r = self.call("active_content", quiet=True)
        return dict(r[0]["active"]) if r else {}

    def _offer_sanitize(self):
        """
        Vor dem Speichern eines geschwärzten Dokuments:
        1. Gesamtprüfung (im Dienst) und Angebot, Reste zu entfernen,
        2. Angebot, versteckte Daten/aktive Inhalte zu entfernen,
        3. ist die Schwärzung danach nicht vollständig bestätigt: ausdrückliche Rückfrage.
        Rückgabe False = nicht speichern.
        """
        self._accepted_residue = set()
        self._accepted_unchecked = set()
        self._final_check = None
        if not self.secret_redacted:
            return True
        found, unchecked = self._audit()
        purgeable = {t: p for t, p in found.items() if not t.startswith(("Geschwärzte Fläche", "Originalbild"))}
        if purgeable:
            r = QMessageBox.question(
                self, "Geschwärzte Inhalte", "Geschwärzte Begriffe kommen noch vor:\n\n%s\n\n"
                "Dort ebenfalls entfernen? (empfohlen)" % self._format_found(purgeable),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if r == QMessageBox.Yes:
                terms = [t for t in purgeable if len(t) <= 200]
                self.mutate("purge_terms", quiet=True, terms=terms,
                            page_text_terms=[t for t in terms if "Seitentext" in purgeable[t]]) \
                    or QMessageBox.warning(self, APP_NAME, "Die Begriffe konnten nicht überall entfernt werden. "
                                           "Es wurde nichts geändert.")
                found, unchecked = self._audit()
        if not getattr(self, "_sanitized", False):
            dlg = SanitizeDialog(self, intro="Das Dokument enthält Schwärzungen. Vor der Weitergabe sollten "
                                 "auch versteckte Daten entfernt werden:", found=self._active_content())
            if dlg.exec() == QDialog.Accepted:
                self._run_sanitize(dlg.options())
                found, unchecked = self._audit()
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
        opts = {k: bool(options.get(k)) for k in ("metadata", "javascript", "embedded", "thumbnails", "links",
                                                  "hidden_text")}
        res = self.mutate("sanitize", quiet=True, **opts)
        if res is None:
            QMessageBox.warning(self, APP_NAME, "Das Dokument konnte nicht bereinigt werden. Es wurde nichts geändert.")
            return None
        self._sanitized = True
        self._sanitize_opts = opts        # die gespeicherte Datei wird darauf erneut geprüft (verify_saved)
        self.redacted = True              # gründlich neu schreiben (alte Objekte entfernen)
        self.active_info = {}
        return {"entfernt": res["entfernt"], "rest": res["rest"]}

    def sanitize_dialog(self):
        """Datei → Dokument bereinigen…: versteckte Daten und aktive Inhalte entfernen (jederzeit)."""
        if not self.doc:
            return
        dlg = SanitizeDialog(self, intro="Entfernt versteckte Informationen und aktive Inhalte aus dem "
                             "Dokument (wirksam nach dem Speichern, Strg+Z macht es bis dahin rückgängig).",
                             found=self._active_content())
        if dlg.exec() != QDialog.Accepted:
            return
        report = self._run_sanitize(dlg.options())
        if report is None:
            return
        msg = theme.tr("Entfernt:\n") + "\n".join("✓ " + theme.tr_report(x) for x in report["entfernt"])
        if report["rest"]:
            msg += theme.tr("\n\nNICHT bestätigt:\n") + "\n".join("⚠ " + theme.tr_report(x) for x in report["rest"])
        QMessageBox.information(self, theme.tr("Dokument bereinigen"), plain(msg))

    def _after_redacted_save(self, path):
        """Bericht nach dem Speichern eines geschwärzten Dokuments; Rückgängig-Daten mit Originalinhalt löschen."""
        if not self.secret_redacted:
            return
        found, unchecked = getattr(self, "_final_check", None) or ({}, ["Abschlussprüfung (Ergebnis fehlt)"])
        verdict, lines = secstate.redaction_report_lines(
            found, unchecked, len(self.redaction_regions), set(self.redacted_full_terms),
            len(self.redacted_image_digests), "Originalbild aus geschwärzter Fläche")
        self.redaction_state = {"ok": "ok", "unverified": "unverified", "residue": "residue"}[verdict]
        self._update_security_state()
        if self.undo_stack or self.redo_stack:
            self.undo_stack.clear()
            self.redo_stack.clear()
            self._update_enabled()
            lines.append("✓ Rückgängig-Verlauf gelöscht (enthielt den ungeschwärzten Inhalt)")
        QMessageBox.information(self, "Schwärzungsbericht", plain("Gespeichert: %s\n\n%s"
                                % (os.path.basename(path), "\n".join(lines))))

    def save(self):
        self.finish_inline_text()
        if not self.doc:
            return False
        if not self.path:
            return self.save_as()
        # Wurde die Datei inzwischen von einem anderen Programm geändert?
        if self.disk_fp and os.path.exists(self.path) and sec.fingerprint_changed(self.disk_fp, self.path):
            r = QMessageBox.question(
                self, APP_NAME, "«%s» wurde seit dem Öffnen ausserhalb des PDF Editors geändert.\n\n"
                "Trotzdem überschreiben? (Mit «Nein» kannst du unter einem anderen Namen speichern.)"
                % plain(os.path.basename(self.path)), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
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
                "Abbrechen = nicht speichern" % plain(os.path.basename(self.path)),
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Yes)
            if r == QMessageBox.Yes:
                return self.save_as(suffix=theme.tr("_geschwaerzt"))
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

    def _write_reported(self, path, **kw):
        """Speichert mit verständlichen Fehlermeldungen. Original bleibt bei Fehlern unverändert."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._write(path, **kw)
            return True
        except PermissionError:
            msg = ("Speichern nicht möglich – keine Schreibrechte oder die Datei ist in einem anderen "
                   "Programm geöffnet.\nBitte «Speichern unter…» verwenden.")
        except svcmod.ServiceCrashed as ex:
            QApplication.restoreOverrideCursor()
            self._service_crashed(ex.message)
            QApplication.setOverrideCursor(Qt.WaitCursor)
            msg = "Speichern abgebrochen: Der PDF-Dienst wurde beendet."
        except svcmod.ServiceError as ex:
            msg = "Speichern abgebrochen: %s" % ex.message
        except sandbox.SandboxError as ex:
            msg = "Speichern abgebrochen: Der geschützte PDF-Dienst ist nicht verfügbar (%s)." % ex
        except sec.SecurityError as ex:
            msg = "Speichern abgebrochen: %s" % ex
        except OSError as ex:
            msg = "Speichern nicht möglich: %s" % (ex.strerror or type(ex).__name__)
        except Exception as ex:
            msg = "Fehler beim Speichern (%s)." % type(ex).__name__
        finally:
            QApplication.restoreOverrideCursor()
        QMessageBox.warning(self, APP_NAME, plain(msg) + "\n\nDie vorhandene Datei wurde nicht verändert.")
        return False

    def _ask_save_path(self, title, suffix="", default_name=None):
        base = os.path.splitext(self.path)[0] if self.path else os.path.join(os.path.expanduser("~"), theme.tr("Dokument"))
        suggestion = default_name or (base + suffix + ".pdf")
        path, _ = QFileDialog.getSaveFileName(self, title, suggestion, "PDF-Dateien (*.pdf)")
        if path and not path.lower().endswith(".pdf"):
            path += ".pdf"
        return path

    def save_as(self, suffix=None):
        self.finish_inline_text()
        if not self.doc:
            return False
        if suffix is None:
            suffix = ("_geschwaerzt" if self.secret_redacted or self.mark_count() else "_bearbeitet") \
                if self.path else ""
        path = self._ask_save_path("Speichern unter", theme.tr(suffix))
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
        path = self._ask_save_path("Verkleinert speichern", theme.tr("_klein"))
        if not path:
            return
        if not self._offer_sanitize():
            return
        before = len(self.checkpoint)
        # Bilder und Schriften (auch aus fremden PDFs) werden nur im isolierten Dienst verarbeitet
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            opts = dict(garbage=4, deflate=True, clean=True, deflate_images=True, deflate_fonts=True, subset=True,
                        images=dict(dpi_threshold=dpi + 20, dpi_target=dpi, quality=quality))
            res = self._write(path, **opts)
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            msg = getattr(ex, "message", None) or str(ex) or type(ex).__name__
            if isinstance(ex, svcmod.ServiceCrashed):
                self._service_crashed(ex.message)
            QMessageBox.warning(self, APP_NAME, "Speichern abgebrochen: %s\n\nDie vorhandene Datei wurde nicht "
                                "verändert." % plain(msg))
            return
        QApplication.restoreOverrideCursor()
        notes = []
        if any(n.startswith("images:") for n in res["notes"]):
            notes.append("Bilder konnten nicht komprimiert werden.")
        if any(n.startswith("fonts:") for n in res["notes"]):
            notes.append("Schriften konnten nicht reduziert werden.")
        after = os.path.getsize(path)
        QMessageBox.information(self, APP_NAME, plain("Gespeichert: %s\n\nVorher: %.1f MB\nNachher: %.1f MB "
                                "(%d %% kleiner)" % (os.path.basename(path), before / 1e6, after / 1e6,
                                                     max(0, round(100 - after * 100 / max(before, 1))))
                                + ("\n\n" + "\n".join(notes) if notes else "")))

    def protect_dialog(self):
        if not self.doc:
            return
        dlg = PasswordDialog(self)
        if dlg.exec() != PasswordDialog.Accepted:
            return
        v = dlg.values()
        if not self._resolve_pending_marks():
            return
        path = self._ask_save_path("Geschützte Kopie speichern", theme.tr("_geschuetzt"))
        if not path:
            return
        if not self._offer_sanitize():
            return
        if not self._write_reported(path, encryption={"user_pw": v["user"], "owner_pw": v["owner"],
                                                      "allow_print": bool(v["allow_print"]),
                                                      "allow_copy": bool(v["allow_copy"]),
                                                      "allow_edit": bool(v["allow_edit"])}):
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
        base = os.path.splitext(os.path.basename(self.path or theme.tr("Dokument") + ".pdf"))[0]
        targets = [(p, os.path.join(folder, theme.tr("%s_Seite_%03d.png") % (base, p + 1))) for p in pages]
        existing = [t for _, t in targets if os.path.exists(t)]
        if existing and QMessageBox.question(
                self, APP_NAME, "%d Datei(en) existieren bereits im Zielordner (z. B. «%s»).\n\nÜberschreiben?"
                % (len(existing), plain(os.path.basename(existing[0])))) != QMessageBox.Yes:
            return
        prog = QProgressDialog("Exportiere Seiten…", "Abbrechen", 0, len(pages), self)
        prog.setWindowModality(Qt.WindowModal)
        done, reduced, failed = 0, 0, 0
        for i, (p, target) in enumerate(targets):
            if prog.wasCanceled():
                break
            prog.setValue(i)
            r = self.call("export_png", quiet=True, pno=p, dpi=dpi)       # PNG erzeugt der Dienst
            if r is None:
                failed += 1
                continue
            try:
                sec.atomic_write(target, r[1])
                done += 1
                reduced += 1 if r[0]["reduced"] else 0
            except OSError:
                failed += 1
        prog.setValue(len(pages))
        msg = "%d Bild(er) gespeichert in %s" % (done, folder)
        if reduced:
            msg += " – %d sehr grosse Seite(n) mit reduzierter Auflösung" % reduced
        if failed:
            msg += " – %d Seite(n) fehlerhaft, übersprungen" % failed
        self.statusBar().showMessage(msg, 8000)

    def render_image(self, pno, scale, max_pixels=sec.MAX_RENDER_PIXELS, annots=True, invert=False, quiet=True):
        """Seite im Dienst darstellen lassen -> QImage (oder None)."""
        r = self.call("render", quiet=quiet, pno=pno, scale=max(scale, 0.0001), annots=annots, invert=invert,
                      max_pixels=int(max_pixels))
        if r is None or r[0]["w"] == 0:
            return None, 0.0
        return rgb_image(r[0], r[1]), r[0]["scale"]

    def print_dialog(self):
        if not self.doc:
            return
        from PySide6.QtPrintSupport import QAbstractPrintDialog, QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(os.path.basename(self.path or theme.tr("Dokument")))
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
                img, _sc = self.render_image(p, dpi / 72)
                if img is None:
                    continue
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
        self.finish_inline_text()
        if not self.doc or not self.modified:
            return True
        self.raise_()
        self.activateWindow()
        r = QMessageBox.question(
            self, APP_NAME, "«%s» enthält ungespeicherte Änderungen.\n\nVorher speichern?\n\n"
            "Speichern = Änderungen sichern · Verwerfen = Änderungen gehen verloren · Abbrechen = zurück"
            % plain(os.path.basename(self.path or theme.tr("Unbenannt"))),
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
            self.svc.shutdown()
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
            box.setTextFormat(Qt.PlainText)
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
    def _page_aspect(self, pno):
        r = self.doc[pno].rect
        return r.height / r.width if r.width >= 1 else 1.414

    def _build_thumbs(self):
        """Seitenliste neu aufbauen; alle Vorschaubilder verwerfen (nie ein altes Bild, z. B. nach Schwärzen)."""
        self.thumbs.clear()
        self.thumb_imgs.clear()
        self._thumb_queue = []
        for t in getattr(self, "_page_tiles", []):     # auch die Kacheln sofort leeren
            t.set_image(None, self.night_pages)
        if not self.doc:
            self._thumb_timer.stop()
            return
        for i in range(self.doc.page_count):
            a = self._page_aspect(i)
            it = QListWidgetItem(self.thumbs.make_icon(None, i + 1, a), "")
            it.setData(Qt.UserRole, i)
            it.setToolTip("Seite %d" % (i + 1))
            self.thumbs.size_item(it, a)
            self.thumbs.addItem(it)
        self._size_tiles()
        self._mark_current_thumb()
        self._queue_thumbs()

    def _reset_thumbs(self):
        """Alle Vorschaubilder erneuern (hell/dunkel); Liste und Auswahl bleiben."""
        if not self.doc:
            return
        self.thumb_imgs.clear()
        for i in range(self.thumbs.count()):
            self._show_thumb(i)
        self._queue_thumbs()

    def _show_thumb(self, pno):
        """Zwischengespeichertes Bild (oder leere Seite) in Liste und Kachel zeigen, passend skaliert."""
        if not self.doc or not 0 <= pno < self.doc.page_count:
            return
        img = self.thumb_imgs.get(pno)
        it = self.thumbs.item(pno)
        if it is not None:
            it.setIcon(self.thumbs.make_icon(img, pno + 1, self._page_aspect(pno)))
        tiles = getattr(self, "_page_tiles", [])
        if pno < len(tiles):
            tiles[pno].set_image(img, self.night_pages)

    def _thumb_target(self):
        """Nötige Bildbreite in echten Bildpunkten (scharf auch bei 125 bis 200 % Windows-Skalierung)."""
        w = max(self.thumbs.tw if not self.thumbs.isHidden() else 0,
                self.pill_width_shown() if self.design in PILL_DESIGNS else 0) or self.thumbs.tw
        return int(w * max(1.5, self.devicePixelRatioF()))

    def _needed_thumbs(self):
        """Sichtbare und nahe Seiten (Liste und Kacheln), die aktuelle zuerst."""
        n = self.doc.page_count
        cur = max(0, min(n - 1, self.page_spin.value() - 1))
        rows = set(range(cur - 6, cur + 7))
        if self.thumbs.isVisible() and self.thumbs.count():
            vp = self.thumbs.viewport().rect()
            first = self.thumbs.indexAt(QPoint(vp.center().x(), 8)).row()
            last = self.thumbs.indexAt(QPoint(vp.center().x(), vp.bottom() - 8)).row()
            if first >= 0:
                last = last if last >= 0 else first + 12
                rows.update(range(first - 2, last + 3))
        sc = getattr(self, "cw", {}).get("pagescroll")
        tiles = getattr(self, "_page_tiles", [])
        if self.design in PILL_DESIGNS and sc is not None and tiles:
            top = sc.verticalScrollBar().value()
            bottom = top + sc.viewport().height()
            vis = [i for i, t in enumerate(tiles) if t.y() < bottom and t.y() + t.height() > top]
            if vis and len(vis) < 60:
                rows.update(range(vis[0] - 2, vis[-1] + 3))
        return sorted((p for p in rows if 0 <= p < n), key=lambda p: abs(p - cur))[:THUMB_CACHE]

    def _queue_thumbs(self):
        if not self.doc:
            return
        want = self._thumb_target()
        self._thumb_queue = [p for p in self._needed_thumbs()
                             if p not in self.thumb_imgs or self.thumb_imgs[p].width() < 0.9 * want]
        if self._thumb_queue:
            self._thumb_timer.start(5)

    def _thumbs_resized(self):
        """Während des Ziehens nur skalieren; neu erzeugt wird erst 150 ms nach der letzten Änderung."""
        if not self.doc:
            return
        anchor = self.thumbs.currentItem()
        top = self.thumbs.visualItemRect(anchor).top() if anchor is not None else None
        visible = top is not None and -50 < top < self.thumbs.viewport().height()
        for i in range(self.thumbs.count()):
            self.thumbs.size_item(self.thumbs.item(i), self._page_aspect(i))
        for i in self.thumb_imgs:
            self._show_thumb(i)
        for i in range(self.thumbs.count()):
            if i not in self.thumb_imgs:
                self._show_thumb(i)
        self.thumbs.doItemsLayout()
        if visible:                                   # aktive Seite bleibt an derselben Stelle
            sb = self.thumbs.verticalScrollBar()
            sb.setValue(sb.value() + self.thumbs.visualItemRect(anchor).top() - top)
        self._thumb_later.start(150)

    def _mark_current_thumb(self):
        """Aktive Seite in der Seitenleiste sofort markieren (auch nach Wechsel der Oberfläche/Farbe)."""
        cur = self.page_spin.value() - 1
        if 0 <= cur < self.thumbs.count():
            self.thumbs.blockSignals(True)
            self.thumbs.setCurrentRow(cur, QItemSelectionModel.ClearAndSelect)
            self.thumbs.scrollToItem(self.thumbs.item(cur))
            self.thumbs.blockSignals(False)
            self._sync_tile_selection()

    def _render_next_thumb(self):
        if not self._thumb_queue or not self.doc:
            self._thumb_timer.stop()
            return
        if self.svc.busy:
            return
        self._render_thumb(self._thumb_queue.pop(0))

    def _render_thumb(self, pno):
        if not self.doc or pno >= self.thumbs.count() or not self.svc.running:
            return
        r = self.doc[pno].rect
        if r.width < 1 or r.height < 1:
            return
        want = self._thumb_target()
        z = min(want / r.width, 2.5 * want / r.height)
        img, _sc = self.render_image(pno, z, max_pixels=1_000_000, annots=False, invert=self.night_pages)
        if img is not None and pno < self.thumbs.count():
            self.thumb_imgs.pop(pno, None)
            self.thumb_imgs[pno] = img
            self._show_thumb(pno)
            cur = self.page_spin.value() - 1
            while len(self.thumb_imgs) > THUMB_CACHE:       # am weitesten entferntes Bild freigeben
                far = max(self.thumb_imgs, key=lambda p: abs(p - cur))
                del self.thumb_imgs[far]
                self._show_thumb(far)

    # ---------- Breite der Seiten-Leisten ----------
    def pill_width_shown(self):
        """Gewünschte Kachelbreite, bei schmalem Fenster kleiner (das Dokument behält Platz)."""
        host = getattr(self, "right_host", None)
        room = host.width() - self.DOC_MIN - 80 if host is not None else THUMB_MAX
        return thumb_clamp(min(self.pill_tw, max(PILL_TW, room)))

    def set_pill_width(self, width, save=True):
        self.pill_tw = thumb_clamp(width)
        if save:
            self.settings.setValue("pill_thumb_width", self.pill_tw)
        self._size_tiles()
        self._place_floats()
        self._thumb_later.start(150)
        QTimer.singleShot(30, self._scroll_page_tile)       # aktive Seite bleibt im Bild

    def _size_tiles(self):
        tiles = getattr(self, "_page_tiles", [])
        pages = getattr(self, "cw", {}).get("pagepill")
        if self.design not in PILL_DESIGNS or pages is None:
            return
        tw = self.pill_width_shown()
        pages.setFixedWidth(tw + 2 * PageTile.PAD + self.PILL_SIDES)     # links und rechts gleich viel Rand
        for i, t in enumerate(tiles):
            if self.doc and i < self.doc.page_count:
                t.set_geometry_for(tw, self._page_aspect(i))
        add = self.cw.get("pageadd")
        if add is not None:
            add.setFixedSize(tw + 2 * PageTile.PAD, 48)

    def set_sidebar_width(self, width, save=True):
        sizes = self.main_split.sizes()
        if len(sizes) != 3:
            return
        width = max(self.sidebar.minimumWidth(), min(self.sidebar.maximumWidth(), int(width)))
        if save:
            self.side_width = width
            self.settings.setValue("sidebar_width", width)
        self._fit_side_width()

    def _fit_side_width(self):
        """Gewünschte Breite der Seitenleiste; wird das Fenster kleiner, gibt zuerst die Leiste nach."""
        sizes = self.main_split.sizes()
        if len(sizes) != 3 or self.sidebar.isHidden():
            return
        total = sum(sizes)
        room = total - sizes[2] - self.DOC_MIN
        want = max(self.sidebar.minimumWidth(), min(self.side_width, room))
        if total > 0 and want != sizes[0]:
            self.main_split.setSizes([want, max(100, total - want - sizes[2]), sizes[2]])

    def _side_dragged(self, pos, index):
        if index == 1 and not self.sidebar.isHidden():
            self.side_width = self.main_split.sizes()[0]
            self.settings.setValue("sidebar_width", self.side_width)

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
        sn = Snap(self.checkpoint)
        sn.meta = self._redaction_state()
        return sn

    @property
    def secret_redacted(self):
        """Wurde im Dokument (noch gültig) geschwärzt?"""
        return bool(self.redaction_regions or self.redacted_full_terms)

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
        """Stand aus dem Rückgängig-Speicher in den Dienst laden."""
        r = self.call("load_state", payload=bytes(data))
        if r is None:
            return False
        self.checkpoint = bytes(data)
        self.doc = DocModel(r[0]["doc"]["pages"])
        self._structure_changed()
        return True

    def undo(self):
        if self.undo_stack:
            cur = self._snap()
            sn = self.undo_stack.pop()
            if self._restore(sn):
                self.redo_stack.append(cur)
                self._set_redaction_state(getattr(sn, "meta", None))
            else:
                self.undo_stack.append(sn)
            self._update_enabled()

    def redo(self):
        if self.redo_stack:
            cur = self._snap()
            sn = self.redo_stack.pop()
            if self._restore(sn):
                self.undo_stack.append(cur)
                self._set_redaction_state(getattr(sn, "meta", None))
            else:
                self.redo_stack.append(sn)
            self._update_enabled()

    def _set_modified(self):
        self.modified = True
        self._update_title()
        self._update_enabled()

    def _page_changed(self, pno):
        self.page_info_cache.pop(pno, None)
        self.marks_cache.pop(pno, None)
        self.chars_cache.pop(pno, None)
        self.view.refresh_page(pno)
        self.view.draw_obj_selection()
        self._render_thumb(pno)
        self._set_modified()
        self._comments_dirty = True
        if self._fly_kind == 2 or self.sidebar.currentIndex() == 2:
            self.refresh_comments()

    def _invalidate_caches(self):
        self.page_info_cache, self.chars_cache, self.marks_cache = {}, {}, {}

    # ======================================================================
    # Seiten verwalten
    # ======================================================================
    def _structure_changed(self, select=None, modified=True):
        self._invalidate_caches()
        self.search_hits, self.search_idx = [], -1
        self.search_label.setText("")
        n = self.doc.page_count
        self.page_spin.setMaximum(n)
        self.page_count.setText("/ %d" % n)
        self.view.rebuild(keep_position=True)
        self._build_thumbs()
        self.refresh_bookmarks()
        self._comments_dirty = True
        if self._fly_kind == 2 or self.sidebar.currentIndex() == 2:
            self.refresh_comments()
        if modified:
            self._set_modified()
        else:
            self._update_title()
            self._update_enabled()
        if select:
            select = [p for p in select if 0 <= p < n] or [n - 1]
            self.thumbs.clearSelection()
            for p in select:
                self.thumbs.item(p).setSelected(True)
            self.thumbs.setCurrentRow(select[0], QItemSelectionModel.NoUpdate)
            self.view.goto_page(select[0])

    def selected_pages(self):
        rows = sorted(self.thumbs.row(it) for it in self.thumbs.selectedItems())
        return rows or [self.view.current_page()]

    def insert_blank(self, after=True):
        if not self.doc:
            return
        ref = self.selected_pages()[-1 if after else 0]
        r = self.doc[ref].rect
        self.mutate("insert_blank", msg="Leere Seite eingefügt.", at=ref + 1 if after else ref,
                    width=r.width, height=r.height)

    def insert_pdfs(self, paths, at):
        if not self.doc:
            if paths and self.open_file(paths[0]) and len(paths) > 1:
                self.insert_pdfs(paths[1:], self.doc.page_count)
            return
        pos, total, first, pushed = max(0, min(at, self.doc.page_count)), 0, None, False
        for p in paths:
            try:
                data = sec.read_pdf_bytes(p)
            except sec.SecurityError as ex:
                QMessageBox.warning(self, APP_NAME, "«%s» wird nicht eingefügt:\n%s"
                                    % (plain(os.path.basename(p)), plain(ex)))
                continue
            before = self._snap()
            try:
                r = self._open_bytes("insert_pdf", data, os.path.basename(p), at=pos)
            except sec.SecurityError as ex:
                QMessageBox.warning(self, APP_NAME, "«%s» wird nicht eingefügt:\n%s"
                                    % (plain(os.path.basename(p)), plain(ex)))
                continue
            if r is None:
                continue
            res, out, _pw = r
            if out:
                if not pushed:                    # alle eingefügten PDFs = ein Rückgängig-Schritt
                    self.undo_stack.append(before)
                    self.redo_stack.clear()
                    self._trim_undo()
                    pushed = True
                self.checkpoint = out
            self.doc = DocModel(res["doc"]["pages"])
            first = pos if first is None else first
            pos += res["inserted"]
            total += res["inserted"]
        if total:
            self._structure_changed(list(range(first, first + total)))
            self.statusBar().showMessage("%d Seite(n) eingefügt." % total, 4000)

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
        blobs = []
        for p in paths:
            try:
                data, _w, _h = self._import_image_file(p)     # Format/Grösse geprüft und dekodiert im Dienst
                blobs.append(data)
            except sec.SecurityError as ex:
                QMessageBox.warning(self, APP_NAME, "«%s» wird nicht eingefügt:\n%s"
                                    % (plain(os.path.basename(p)), plain(ex)))
        if not blobs:
            return
        if sum(map(len, blobs)) > sec.MAX_FILE_BYTES:
            QMessageBox.warning(self, APP_NAME, "Die Bilder sind zusammen zu gross.")
            return
        self.mutate("insert_images", payload=b"".join(blobs), msg="%d Bild(er) als Seiten eingefügt." % len(blobs),
                    at=self.selected_pages()[-1] + 1, sizes=[len(b) for b in blobs])

    def _thumbs_reordered(self):
        order = [self.thumbs.item(i).data(Qt.UserRole) for i in range(self.thumbs.count())]
        if order == list(range(len(order))) or sorted(order) != list(range(self.doc.page_count)):
            self._build_thumbs()
            return
        moved = [i for i in range(self.thumbs.count()) if self.thumbs.item(i).isSelected()]
        self.mutate("select_pages", msg="Seitenreihenfolge geändert.", order=order, select=moved or [0])

    def move_pages(self, delta):
        rows = self.selected_pages()
        n = self.doc.page_count
        if (delta < 0 and rows[0] == 0) or (delta > 0 and rows[-1] == n - 1):
            return
        order = list(range(n))
        for r in (rows if delta < 0 else reversed(rows)):
            order[r], order[r + delta] = order[r + delta], order[r]
        self.mutate("select_pages", order=order, select=[r + delta for r in rows])

    def rotate_pages(self, angle):
        rows = self.selected_pages()
        self.mutate("rotate_pages", msg="%d Seite(n) gedreht." % len(rows), pages=rows, angle=angle)

    def duplicate_pages(self):
        rows = self.selected_pages()
        self.mutate("duplicate_pages", msg="%d Seite(n) dupliziert." % len(rows), pages=rows)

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
        self.mutate("select_pages", msg="%s gelöscht." % txt, order=keep, select=[min(rows[0], len(keep) - 1)])

    def extract_pages(self):
        if not self.doc:
            return
        if not self._resolve_pending_marks():
            return
        rows = self.selected_pages()
        base = os.path.splitext(os.path.basename(self.path or theme.tr("Dokument") + ".pdf"))[0]
        folder = os.path.dirname(self.path) if self.path else os.path.expanduser("~")
        path = self._ask_save_path("Seiten als PDF speichern", default_name=os.path.join(
            folder, theme.tr("%s_Seiten_%s.pdf") % (base, "-".join(str(r + 1) for r in rows[:6]))))
        if not path:
            return
        pos = {p: i for i, p in enumerate(rows)}
        regions = [(pos[pno], r) for pno, r in self._regions_now() if pno in pos]    # Flächen neu nummeriert
        self._accepted_residue, self._accepted_unchecked = set(), set()               # Export: keine Ausnahmen
        if not self._write_reported(path, pages=rows, regions=regions, accepted=set()):
            return
        self.statusBar().showMessage("%d Seite(n) gespeichert: %s" % (len(rows), path), 5000)

    def _thumb_context_menu(self, pos):
        it = self.thumbs.itemAt(pos)
        self._page_menu(None if it is None else self.thumbs.row(it), self.thumbs.viewport().mapToGlobal(pos))

    def _page_menu(self, pno, global_pos):
        m = self._build_page_menu(pno)
        if m is not None:
            m.exec(global_pos)

    def _build_page_menu(self, pno):
        if not self.doc:
            return None
        it = None if pno is None else self.thumbs.item(pno)
        if it is not None and not it.isSelected():
            self.thumbs.clearSelection()
            it.setSelected(True)
        n_sel = len(self.selected_pages())
        m = QMenu(self)
        m.addAction(self.a_blank_before)
        m.addAction(self.a_blank_after)
        m.addAction("PDF hier einfügen…").triggered.connect(lambda: self.insert_pdf_dialog())
        m.addAction(self.a_images_pages)
        m.addSeparator()
        for a in (self.a_page_up, self.a_page_down, self.a_rot_left, self.a_rot_right, self.a_dup):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_extract)
        m.addAction("🗑 %s löschen" % ("Seite" if n_sel == 1 else "%d Seiten" % n_sel)).triggered.connect(self.delete_pages)
        return m

    # ======================================================================
    # Lesezeichen
    # ======================================================================
    def _toc(self):
        r = self.call("toc", quiet=True)
        return [list(e) for e in r[0]["toc"]] if r else []

    def refresh_bookmarks(self):
        self.bookmarks.clear()
        if not self.doc:
            return
        toc = self._toc()
        stack = [(0, self.bookmarks.invisibleRootItem())]
        for i, (lvl, title, page) in enumerate(toc):
            while stack and stack[-1][0] >= lvl:
                stack.pop()
            parent = stack[-1][1] if stack else self.bookmarks.invisibleRootItem()
            it = QTreeWidgetItem(parent, ["%s" % title])
            it.setData(0, Qt.UserRole, i)
            it.setToolTip(0, html.escape("%s – Seite %d" % (title, page)))
            stack.append((lvl, it))
        self.bookmarks.expandAll()

    def _bookmark_clicked(self, item):
        toc = self._toc()
        i = item.data(0, Qt.UserRole)
        if i is not None and i < len(toc) and toc[i][2] > 0:
            self.view.goto_page(toc[i][2] - 1)

    def _toc_op(self, toc, msg):
        if self.mutate("set_toc", title="Lesezeichen", toc=toc) is None:
            return
        self.refresh_bookmarks()
        self.statusBar().showMessage(msg, 4000)

    def add_bookmark(self):
        if not self.doc:
            return
        pno = self.view.current_page()
        pi = self.page_info(pno)
        first = pi.text_head if pi else ""
        title, ok = QInputDialog.getText(self, "Lesezeichen", "Titel für Seite %d:" % (pno + 1),
                                         text=first[:60] or theme.tr("Seite %d" % (pno + 1)))
        if not ok or not title.strip():
            return
        toc = self._toc()
        idx = next((i for i, e in enumerate(toc) if e[0] == 1 and e[2] > pno + 1), len(toc))
        toc.insert(idx, [1, title.strip()[:4000], pno + 1])
        self._toc_op(toc, "Lesezeichen hinzugefügt.")
        self.sidebar.setCurrentIndex(1)

    def _current_bookmark(self):
        it = self.bookmarks.currentItem()
        return None if it is None else it.data(0, Qt.UserRole)

    def rename_bookmark(self):
        i = self._current_bookmark()
        if i is None:
            return
        toc = self._toc()
        if i >= len(toc):
            return
        title, ok = QInputDialog.getText(self, "Lesezeichen", "Neuer Titel:", text=toc[i][1])
        if ok and title.strip():
            toc[i][1] = title.strip()[:4000]
            self._toc_op(toc, "Lesezeichen umbenannt.")

    def delete_bookmark(self):
        i = self._current_bookmark()
        if i is None:
            return
        toc = self._toc()
        if i >= len(toc):
            return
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
        r = self.call("comments", quiet=True)
        items = r[0]["items"] if r else []
        for c in items:
            kind = ANNOT_NAMES.get(c["type"], c["type_name"])
            text = "%s · %s%s" % (theme.tr("S. %d" % (c["pno"] + 1)), theme.tr(kind),
                                  (" · " + c["who"]) if c["who"] else "")
            content = c["content"]
            if content:
                text += "\n" + (content[:160] + ("…" if len(content) > 160 else ""))
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, (c["pno"], c["xref"], tuple(c["rect"])))
            self.comments.addItem(it)
        if not items:
            it = QListWidgetItem("Keine Kommentare oder Markierungen.")
            it.setFlags(Qt.NoItemFlags)
            self.comments.addItem(it)

    def _comment_clicked(self, item):
        d = item.data(Qt.UserRole)
        if d:
            self.view.goto_page(d[0], geom.Rect(d[2]))

    def _comment_double_clicked(self, item):
        d = item.data(Qt.UserRole)
        if d:
            self.edit_note(d[0], d[1])

    # ======================================================================
    # Textanalyse (Daten vom PDF-Dienst, zwischengespeichert je Seite)
    # ======================================================================
    def page_info(self, pno):
        if not self.doc or not (0 <= pno < self.doc.page_count):
            return None
        if pno not in self.page_info_cache:
            r = self.call("page_info", quiet=True, pno=pno)
            if r is None:
                return None
            pi = PageInfo(r[0])
            self.page_info_cache[pno] = pi
            self.marks_cache[pno] = list(pi.marks)
        return self.page_info_cache[pno]

    def words(self, pno):
        pi = self.page_info(pno)
        return pi.words if pi else []

    def chars(self, pno):
        """Alle Zeichen der Seite in Lesereihenfolge (für «Text schwärzen» auf Buchstabenebene)."""
        if pno not in self.chars_cache:
            r = self.call("chars", quiet=True, pno=pno)
            self.chars_cache[pno] = [(tuple(k), c, geom.Rect(rr), geom.Point(o)) for k, c, rr, o in r[0]["chars"]] \
                if r else []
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
                lines[k] = geom.Rect(c[2])
                order.append(k)
            else:
                lines[k] = lines[k] | c[2]
        return [lines[k] for k in order]

    def blocks(self, pno):
        """Textblöcke (Absätze) der Seite – ohne den Inhalt eigener Textfelder (erkannt im Dienst)."""
        pi = self.page_info(pno)
        return pi.blocks if pi else []

    def block_at(self, pno, pt):
        best = None
        for b in self.blocks(pno):
            r = b["rect"] + (-1, -1, 1, 1)
            if r.contains(pt) and (best is None or b["rect"].get_area() < best["rect"].get_area()):
                best = b
        return best

    def objects(self, pno):
        """Auswählbare Objekte der Seite: Textfelder/Formeln und Bilder/Stempel/Unterschriften."""
        pi = self.page_info(pno)
        return pi.objects if pi else []

    def boxes(self, pno):
        return [o.box for o in self.objects(pno) if o.kind == "box"]

    def on_obj_selection(self):
        pass

    def _select_after(self, pno, kind, key):
        """Nach einer Änderung das (neue) Objekt wieder auswählen."""
        obj = next((o for o in self.objects(pno) if o.kind == kind and o.key == key), None)
        self.view.select_obj(pno, obj) if obj is not None else self.view.select_obj(None)

    def delete_pressed(self):
        """Entf: löscht das ausgewählte Textfeld/Bild – aber nur, wenn es gerade sichtbar ist.
        Ab 2.1.0: In der Seitenübersicht löscht Entf die gewählten Seiten (mit Rückfrage), nie ein Objekt. Vorher
        löschte Entf dort ein noch ausgewähltes, aber nicht sichtbares Textfeld einer anderen Seite ohne Hinweis."""
        fw = QApplication.focusWidget()
        if self.doc and fw is not None and (fw is self.thumbs or self.thumbs.isAncestorOf(fw)):
            self.delete_pages()
            return
        sel = self.view.selected_obj()
        if sel is not None:
            vis = self.view.mapToScene(self.view.viewport().rect()).boundingRect()
            try:
                shown = self.view.to_scene(sel[0], sel[1].rect).intersects(vis)
            except Exception:
                shown = False
            if not shown:
                self.statusBar().showMessage("Das ausgewählte %s ist nicht sichtbar (Seite %d) – nichts gelöscht."
                                             % (sel[1].label, sel[0] + 1), 6000)
                return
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
        texts = {"front": "ganz nach vorne gelegt", "forward": "eine Ebene nach vorne gelegt",
                 "backward": "eine Ebene nach hinten gelegt", "back": "hinter den Text gelegt"}
        res = self.mutate("restack", pno=pno, kind=obj.kind, key=obj.key, where=where)
        if res is not None:
            self._select_after(pno, "box", res["name"])
            self.statusBar().showMessage("%s %s." % (obj.label, texts[where]), 4000)

    @staticmethod
    def box_is_empty(data):
        """Textfeld/Formel ohne sichtbaren Inhalt (nur Leerzeichen, Tabulatoren, Zeilenumbrüche)."""
        if not data:
            return False
        if data.get("kind") == "text":
            return not fonts.segs_text(data.get("segs") or []).strip()
        if data.get("kind") == "formula":
            return not (data.get("tex") or "").strip()
        return False

    def drop_empty_box(self, pno, key):
        """Ab 2.1.0: ein leeres Textfeld löschen, wenn es nicht mehr ausgewählt ist (Klick daneben)."""
        if not self.doc or pno >= self.doc.page_count or getattr(self, "protected", None):
            return False                      # geschützte Ansicht: nichts still ändern
        sel = self.view.obj_sel
        if sel is not None and sel[0] == pno and sel[2] == key:
            return False
        obj = next((o for o in self.objects(pno) if o.kind == "box" and o.key == key), None)
        if obj is None or not self.box_is_empty(obj.box.data):
            return False
        if self.mutate("erase", pno=pno, kind="box", key=key) is None:
            return False
        self.statusBar().showMessage("Leeres Textfeld entfernt (Strg+Z = rückgängig).", 4000)
        return True

    def delete_object(self, pno, obj):
        self.view.select_obj(None)
        if obj.kind == "box":
            res = self.mutate("erase", pno=pno, kind="box", key=obj.key)
        else:
            res = self.mutate("erase", pno=pno, kind="annot", key=obj.key)
        if res is not None:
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
        if self.mutate("annot_move", pno=pno, xref=obj.key, dx=dx, dy=dy) is not None:
            self._select_after(pno, "img", obj.key)
            self.statusBar().showMessage("Bild verschoben.", 2500)

    def resize_object(self, pno, obj, vrect, handle):
        if obj.kind == "box" and obj.box.data["kind"] == "image":
            res = self.mutate("image_resize", pno=pno, name=obj.key, vrect=list(vrect))
            if res is not None:
                self._select_after(pno, "box", res["name"])
                self.statusBar().showMessage("Bildgrösse: %.0f × %.0f pt" % (vrect.width, vrect.height), 4000)
            return
        if obj.kind == "box":
            return self.resize_box(pno, obj.box, vrect, handle)
        if self.mutate("annot_set_rect", pno=pno, xref=obj.key, vrect=list(vrect)) is not None:
            self._select_after(pno, "img", obj.key)
            self.statusBar().showMessage("Bildgrösse: %.0f × %.0f pt" % (vrect.width, vrect.height), 4000)

    def scale_object(self, pno, obj, direction):
        """+ / −: Textfeld = Schrift ±1 pt (Feld wächst/schrumpft mit), Formel/Bild = ±10 %."""
        if obj.editable:
            d = obj.box.data
            step = 1.0 if d["size"] < 24 else 2.0
            new = max(2.0, min(400.0, d["size"] + direction * step))
            return self.set_box_font_size(pno, obj.box, new)
        r = self.doc[pno].page_rect_to_view(obj.rect)
        f = 1.1 if direction > 0 else 1 / 1.1
        c = geom.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        w, h = r.width * f, r.height * f
        self.resize_object(pno, obj, geom.Rect(c.x - w / 2, c.y - h / 2, c.x + w / 2, c.y + h / 2), "br")

    def set_box_font_size(self, pno, box, new_size):
        """Schriftgrösse eines Textfelds ändern – das Feld wird automatisch grösser bzw. kleiner."""
        d = dict(box.data)
        old = d["size"]
        if abs(new_size - old) < 0.01:
            return
        d = scaled_box_data(d, new_size)
        self._ensure_font(d.get("font"))
        res = self.mutate("box_replace", pno=pno, name=box.name, tl=None, data=box_data_for_service(d))
        if res is not None and res["name"]:
            self._select_after(pno, "box", res["name"])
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
                r = geom.Rect(w[:4])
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
        if a == b and geom.Rect(start, end).normalize().get_area() < 1 and not geom.Rect(words[a][:4]).contains(start):
            return []
        return words[a:b + 1]

    def select_lines(self, pno, start, end):
        lines = {}
        for w in self.select_words(pno, start, end):
            key = (w[5], w[6])
            r = geom.Rect(w[:4])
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
        """Strg+C: ausgewähltes Textfeld/Formel (ab 2.0.2) – sonst ausgewählten Text kopieren."""
        sel = self.view.selected_obj() if self.doc else None
        if sel is not None:
            pno, obj = sel
            if obj.editable:
                d = box_data_for_service(dict(obj.box.data))
                text = fonts.segs_text(d.get("segs", [])) if d["kind"] == "text" else d.get("tex", "")
                BOX_CLIPBOARD.update(data=d, text=text or obj.label, pno=pno, win=id(self), n=0, target=None,
                                     vrect=list(self.doc[pno].page_rect_to_view(obj.rect)))
                QGuiApplication.clipboard().setText(BOX_CLIPBOARD["text"])
                self.statusBar().showMessage("%s kopiert – Strg+V fügt es ein." % obj.label, 4000)
                return
            if obj.is_image and not self.selected_text:
                self.statusBar().showMessage("Bilder lassen sich noch nicht mit Strg+C kopieren – nur Textfelder "
                                             "und Formeln.", 5000)
                return
        if self.selected_text:
            QGuiApplication.clipboard().setText(self.selected_text)
            self.statusBar().showMessage("Text kopiert (%d Zeichen)." % len(self.selected_text), 3000)

    def erasable_at(self, pno, pt):
        """Anmerkung oder Formularfeld am Punkt -> ('annot'|'widget'|'box', rect, schlüssel) oder None."""
        pi = self.page_info(pno)
        if pi is None:
            return None
        hit = None
        for a in pi.annots:
            if a["rect"].contains(pt):
                hit = ("annot", geom.Rect(a["rect"]), a["xref"])
        if hit is None:
            for w in pi.widgets:
                if w["rect"].contains(pt):
                    hit = ("widget", geom.Rect(w["rect"]), w["xref"])
        if hit is None:
            b = self.box_at(pno, pt)
            if b is not None:
                hit = ("box", geom.Rect(b.rect), b.name)
        return hit

    def annot_at(self, pno, pt, types=None):
        pi = self.page_info(pno)
        hit = None
        for a in (pi.annots if pi else []):
            if a["rect"].contains(pt) and (types is None or a["type"] in types):
                hit = (a["xref"], geom.Rect(a["rect"]))
        return hit

    def tooltip_at(self, pno, pt):
        pi = self.page_info(pno)
        if pi is None:
            return None
        if any(r.contains(pt) for r in self.marks(pno)):
            return self._kt("<b>⬛ Zur Schwärzung markiert – noch NICHT geschwärzt</b><br>Der Inhalt ist noch vorhanden. "
                            "Endgültig: Bearbeiten → Markierte Bereiche endgültig schwärzen (Strg+Shift+Q).<br>"
                            "Markierung entfernen: Radierer oder Rechtsklick.")
        for a in pi.annots:
            if a["type"] in (A_TEXT, A_FREE_TEXT) and a["rect"].contains(pt):
                # Inhalte aus der PDF werden escaped – der Tooltip ist Rich Text
                c, who = html.escape(a["content"]), html.escape(a["title"])
                return ("<b>%s</b><br>" % who if who else "") + c.replace("\n", "<br>")
        for w in pi.widgets:
            if w["rect"].contains(pt):
                return "Formularfeld «%s» – klicken zum Ausfüllen" % html.escape(w["name"])
        return None

    # ======================================================================
    # Klick im Lesemodus: Formulare ausfüllen, Notizen öffnen
    # ======================================================================
    def click_in_view(self, pno, pt):
        pi = self.page_info(pno)
        if pi is None:
            return False
        for w in pi.widgets:
            if w["rect"].contains(pt):
                self.fill_widget(pno, w["xref"])
                return True
        hit = self.annot_at(pno, pt, [A_TEXT, A_FREE_TEXT])
        if hit:
            self.edit_note(pno, hit[0])
            return True
        return False

    def fill_widget(self, pno, xref):
        pi = self.page_info(pno)
        w = next((x for x in (pi.widgets if pi else []) if x["xref"] == xref), None)
        if w is None:
            return
        t = w["type"]
        name = plain(w["label"] or w["name"])
        if t in (W_CHECKBOX, W_RADIOBUTTON):
            self.mutate("fill_widget", pno=pno, xref=xref, action="toggle", value="")
            return
        if t in (W_COMBOBOX, W_LISTBOX):
            items = list(w["choices"])
            if not items:
                return
            cur = items.index(w["value"]) if w["value"] in items else 0
            val, ok = QInputDialog.getItem(self, "Formular", name, items, cur, False)
            if not ok:
                return
        elif t == W_TEXT:
            if w["multiline"]:
                val, ok = QInputDialog.getMultiLineText(self, "Formular", name, w["value"] or "")
            else:
                val, ok = QInputDialog.getText(self, "Formular", name, text=w["value"] or "")
            if not ok:
                return
        else:
            self.statusBar().showMessage("Dieser Feldtyp kann hier nicht ausgefüllt werden.", 3000)
            return
        self.mutate("fill_widget", pno=pno, xref=xref, action="set", value=val[:1_000_000])

    def edit_note(self, pno, xref):
        pi = self.page_info(pno)
        a = next((x for x in (pi.annots if pi else []) if x["xref"] == xref), None)
        if a is None:
            return
        if a["type"] not in (A_TEXT, A_FREE_TEXT, A_SQUARE, A_CIRCLE, A_HIGHLIGHT, A_UNDERLINE, A_STRIKE_OUT,
                             A_INK, A_LINE):
            return
        dlg = NoteDialog(self, a["content"] or "", allow_delete=True,
                         title="%s – Kommentar" % ANNOT_NAMES.get(a["type"], "Anmerkung"))
        if dlg.exec() != NoteDialog.Accepted:
            return
        self.mutate("edit_annot", pno=pno, xref=xref, delete=bool(dlg.deleted), content=dlg.text()[:100_000])

    # ======================================================================
    # Bearbeitungen (ausgeführt im PDF-Dienst)
    # ======================================================================
    def _text_dialog(self, title, mode, place=None, **kw):
        kw.setdefault("font_spec", self.last_font)
        dlg = TextDialog(self, title, mode=mode, missing_fn=self._missing_chars, **kw)
        before = dlg.values()
        if place is not None:
            place(dlg, before)
        if dlg.exec() != TextDialog.Accepted:
            return None
        v = dlg.values()
        if not dlg.deleted:
            self.last_font = v["font"]
            self.last_text_size, self.last_text_color = float(v["size"]), tuple(v["color"])
        v["deleted"] = dlg.deleted
        v["before"] = before
        v["unchanged"] = not dlg.deleted and all(v[k] == before[k] for k in before)
        return v

    def _box_data(self, v, wrap=False, w=0, h=0):
        return {"v": 1, "kind": "text", "segs": v["segs"], "font": fonts.with_style_files(v["font"]),
                "size": v["size"],
                "color": list(v["color"]), "align": v["align"], "wrap": wrap,
                "autofit": bool(v.get("autofit")) if wrap else False,
                "border": list(v["border"]) if v.get("border") else None,
                "border_width": v.get("border_width", 1), "fill": list(v["fill"]) if v.get("fill") else None,
                "w": w or 100, "h": h or 1}

    def _create_box(self, pno, top_left_view, data, msg=None, grow=False):
        self._ensure_font(data.get("font"))
        extra = {"grow": True} if grow else {}           # ab 2.2.0: Text ohne Umbruch bricht am Seitenrand/nächsten Inhalt um
        return self.mutate("box_create", msg=msg, pno=pno, tl=list(geom.Point(top_left_view)),
                           data=box_data_for_service(data), **extra)

    def _substitute(self, res):
        """Ersatzschrift für die Stelle: gleichnamige installierte Schrift, sonst die ähnlichste -> (wahl, name)."""
        spec = fonts.with_style_files(fonts.match_pdf_font(res["font"], guess_family(res["font"])))
        self._ensure_font(spec)
        return spec, spec.get("name") or {"sans": "Arial", "serif": "Times New Roman",
                                          "mono": "Courier New"}[spec.get("family", "sans")]

    def _substitute_note(self, res, name):
        return "%s %s. %s" % (theme.tr(LINE_REASONS["chars"]), " ".join(res["chars"]),
                              theme.tr("Ersatzschrift:") + " " + name)

    def _line_preview(self, pno, blk, v, before, shown):
        """Die Änderung direkt auf der Seite zeigen (ohne sie zu übernehmen) -> Hinweis für den Dialog."""
        if not only_text_changed(dict(v, before=before, deleted=False)):
            self.view.refresh_page(pno)
            return "" if v["text"] == before["text"] else theme.tr("Vorschau nur, wenn allein der Text geändert wird.")
        args = dict(pno=pno, rect=list(blk["rect"]), old=before["text"], new=v["text"], invert=self.night_pages,
                    scale=self.view.zoom * self.view.devicePixelRatioF(), max_pixels=int(sec.MAX_RENDER_PIXELS))
        note, r = "", self.call("preview_line", quiet=True, **args)
        if r is not None and r[0]["reason"] == "chars" and r[0]["font"]:
            spec, name = self._substitute(r[0])
            note = self._substitute_note(r[0], name)
            shown.add(v["text"])
            r = self.call("preview_line", quiet=True, sub=spec, **args)
        if r is None or not r[0]["done"] or not r[0]["w"]:
            self.view.refresh_page(pno)
            return "" if r is None else theme.tr(LINE_REASONS[r[0]["reason"] or "layout"])
        self.view.show_image(pno, rgb_image(r[0], r[1]), r[0]["scale"], args["scale"])
        if r[0]["wrapped"]:
            note = (note + " " + theme.tr("Der Text wird ab dieser Stelle umbrochen.")).strip()
        return note

    def _beside(self, pno, rect):
        """Den Dialog so hinstellen, dass er die bearbeitete Stelle (mit der Vorschau) nicht verdeckt."""
        def place(dlg, _values=None):
            box = self.view.mapFromScene(self.view.to_scene(pno, rect)).boundingRect()
            top = self.view.viewport().mapToGlobal(box.topLeft())
            bottom = self.view.viewport().mapToGlobal(box.bottomLeft())
            screen = self.screen().availableGeometry()
            dlg.layout().activate()
            want, need = dlg.sizeHint().expandedTo(dlg.minimumSize()), dlg.minimumSizeHint().height()
            title = dlg.style().pixelMetric(QStyle.PM_TitleBarHeight) + 4
            x = min(max(top.x(), screen.left()), screen.right() - want.width())
            below = screen.bottom() - bottom.y() - 6 - title
            above = top.y() - screen.top() - 6 - title
            if below >= need:
                height = min(want.height(), below)
                dlg.resize(want.width(), height)
                dlg.move(x, bottom.y() + 6)
            elif above >= need:
                height = min(want.height(), above)
                dlg.resize(want.width(), height)
                dlg.move(x, top.y() - height - title - 6)
            else:                            # weder darüber noch darunter Platz: an den rechten Rand
                dlg.move(screen.right() - want.width(), screen.top())
        return place

    def _apply_line(self, pno, blk, v, shown):
        """Nur die geänderten Zeichen ersetzen. True: erledigt (oder abgebrochen), False: ging nicht."""
        args = dict(pno=pno, rect=list(blk["rect"]), old=v["before"]["text"], new=v["text"])
        res = self.mutate("edit_line", **args)
        if res is None:
            return True
        if not res["done"] and res["reason"] == "chars" and res["font"]:
            spec, name = self._substitute(res)
            if v["text"] not in shown and QMessageBox.question(
                    self, "Text bearbeiten", self._substitute_note(res, name) + "\n\n" + theme.tr("So übernehmen?"),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
                return True
            args["sub"] = spec
            res = self.mutate("edit_line", **args)
            if res is None:
                return True
        if not res["done"] and res["reason"] == "space":
            return self._offer_smaller(args)
        if res["done"]:
            self.redacted = True
            self.statusBar().showMessage("Text geändert.", 5000)
            return True
        why = theme.tr(LINE_REASONS[res["reason"]])
        if res.get("chars"):
            why += " " + " ".join(res["chars"])
        v["why"] = why
        return False

    def _offer_smaller(self, args):
        """Kein Platz, auch nicht mit Umbruch: kleinere Schrift anbieten. Nie von selbst, nie etwas überdecken."""
        r = self.call("preview_line", quiet=True, shrink=True, invert=False, scale=0.1,
                      max_pixels=int(sec.MAX_RENDER_PIXELS), **args)
        if r is None or not r[0]["done"]:
            QMessageBox.information(self, "Text bearbeiten", theme.tr(
                "Der neue Text passt an dieser Stelle nicht, ohne andere Inhalte zu überdecken. Bitte kürzen."))
            return True
        question = "%s\n\n%s %.1f pt" % (theme.tr("Der neue Text passt nicht, auch nicht mit Umbruch."), theme.tr(
            "Die Schrift dieser Zeile verkleinern auf:"), r[0]["size"])
        if QMessageBox.question(self, "Text bearbeiten", question, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes:
            res = self.mutate("edit_line", shrink=True, **args)
            if res is not None and res["done"]:
                self.redacted = True
                self.statusBar().showMessage("Text geändert.", 5000)
        return True

    def edit_text_at(self, pno, pt):
        blk = self.block_at(pno, pt)
        if not blk:
            pi = self.page_info(pno)
            status = pi.text_status if pi else "ok"
            if status == "limit":                  # ab 2.1.2: Grund nennen statt «kein Text»
                self.statusBar().showMessage("Der Text dieser Seite überschreitet die Schutzgrenzen (extrem "
                                             "zerstückelt oder manipuliert) – Textblöcke sind hier nicht "
                                             "bearbeitbar. Textfelder können weiterhin hinzugefügt werden.", 8000)
            elif status == "error":
                self.statusBar().showMessage("Der Text dieser Seite konnte nicht ausgewertet werden – Textblöcke "
                                             "sind hier nicht bearbeitbar.", 8000)
            elif pi and any(r.contains(pt) for r in pi.tilted):
                self.statusBar().showMessage("Dieser Text ist im PDF gedreht gespeichert und kann nicht bearbeitet "
                                             "werden.", 8000)
            else:
                self.statusBar().showMessage("An dieser Stelle wurde kein bearbeitbarer Text gefunden. "
                                             "(Gescannte PDFs enthalten Bilder statt Text.)", 5000)
            return
        info = blk["info"]
        if info.get("hint") and QMessageBox.question(
                self, "Text bearbeiten", theme.tr(EDIT_HINTS[info["hint"]]) + "\n\n" + theme.tr(
                    "Trotzdem mit dem bisherigen Verfahren bearbeiten? Dabei können sich Schrift, Grösse, Farbe und "
                    "Abstände des ganzen Absatzes ändern."), QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No) != QMessageBox.Yes:
            return
        # ab 2.1.0: Schrift des Originals übernehmen (gleichnamige installierte Schrift inkl. Fett/Kursiv)
        line, shown = {}, set()
        if not info.get("hint"):                       # Vorschau nur, wenn genau bearbeitet werden kann
            before = {}

            def place(dlg, values):                    # Ausgangswerte merken, Dialog neben die Stelle
                before.update(values)
                r = blk["rect"]                        # darunter Platz lassen: beim Umbruch kommen Zeilen dazu
                self._beside(pno, geom.Rect(r.x0, r.y0, r.x1, r.y1 + 4 * info["size"]))(dlg, values)
            line = dict(place=place,
                        preview=lambda values: self._line_preview(pno, blk, values, before, shown))
        v = self._text_dialog("Textblock bearbeiten", "edit", segs=info["segs"], size=info["size"],
                              font_spec=fonts.match_pdf_font(info["font"], guess_family(info["font"])),
                              color=pdf_to_hex(info["color"]), allow_delete=True, **line)
        if line:
            self.view.refresh_page(pno)                # Vorschau verwerfen
        if v is None:
            return
        if v.get("unchanged"):
            self.statusBar().showMessage("Nichts geändert.", 4000)      # das PDF bleibt, wie es ist
            return
        data = None
        if not info.get("hint") and only_text_changed(v):
            # nur die geänderten Zeichen der Zeile ersetzen; Schrift, Grösse, Farbe und Abstände bleiben
            if self._apply_line(pno, blk, v, shown):
                return
            why = v["why"]
            if QMessageBox.question(
                    self, "Text bearbeiten", why + "\n\n" + theme.tr(
                        "Trotzdem mit dem bisherigen Verfahren bearbeiten? Dabei können sich Schrift, Grösse, Farbe "
                        "und Abstände des ganzen Absatzes ändern."), QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No) != QMessageBox.Yes:
                return
        if v["text"].strip():
            data = self._box_data(v, wrap=True)
            data["line_gap"] = info["line_gap"]
            if info.get("tabs"):
                data["tabs"] = list(info["tabs"])          # Tabstopps an den ursprünglichen Stellen
            self._ensure_font(data.get("font"))
            data = box_data_for_service(data)
        res = self.mutate("edit_block", pno=pno, rect=list(blk["rect"]),
                          span_rects=[list(r) for r in blk["span_rects"]], data=data)
        if res is not None:
            self.redacted = True                   # Originaltext entfernt -> gründlich neu schreiben
            self.statusBar().showMessage(
                "Textblock gelöscht." if not v["text"].strip() else
                "Textblock geändert – er ist jetzt ein Textfeld und lässt sich verschieben.", 5000)

    def add_text_at(self, pno, pt):
        v = self._text_dialog("Text hinzufügen", "add")
        if v is None or not v["text"].strip():
            return
        self._create_box(pno, geom.Point(pt) * self.doc[pno].rotation_matrix, self._box_data(v),
                         msg="Text hinzugefügt – zum Verschieben einfach ziehen.", grow=True)

    def start_inline_text(self, pno, pt):
        """«T+ Text»: Eingabefeld direkt an der Klickstelle (ab 2.0.2, kein Dialog)."""
        if not self.doc or self.protection_blocks("box_create"):
            return
        self.finish_inline_text()
        self.view.select_obj(None)
        ed = InlineTextEdit(self, pno, pt, self.last_font, self.last_text_size, self.last_text_color)
        self.inline_edit = ed
        ed.show()
        ed.setFocus(Qt.OtherFocusReason)
        self.statusBar().showMessage("Direkt tippen – Enter = neue Zeile, Klick daneben oder Esc = fertig. "
                                     "Schrift/Grösse/Farbe: danach Doppelklick auf das Feld.", 8000)

    def finish_inline_text(self, commit=True):
        """Direkteingabe beenden: Text als Textfeld anlegen (leer = nichts). Rückgabe: Ergebnis oder None."""
        ed, self.inline_edit = getattr(self, "inline_edit", None), None
        if ed is None:
            return None
        segs, pno, pt = ed.segs(), ed.pno, ed.pt
        data = {"segs": segs, "font": ed.font_spec, "size": ed.size, "color": ed.color, "align": 0}
        ed.hide()
        ed.deleteLater()
        self.view.setFocus()
        text = fonts.segs_text(segs)
        if not commit or not text.strip() or not self.doc or pno >= self.doc.page_count:
            return None
        res = self._create_box(pno, geom.Point(pt) * self.doc[pno].rotation_matrix, self._box_data(data),
                               msg="Text hinzugefügt – ziehen = verschieben, Doppelklick = Schrift/Grösse/Farbe.",
                               grow=True)
        if res is not None:
            self._select_after(pno, "box", res["name"])      # gleich ausgewählt: Strg+C kopiert es sofort
            missing = self._missing_chars(data["font"], text)
            if missing:
                self.statusBar().showMessage("Hinweis: Die Schrift enthält nicht alle Zeichen (%s) – Doppelklick "
                                             "auf das Feld, um eine andere Schrift zu wählen."
                                             % "".join(missing[:10]), 8000)
        return res

    def add_textbox(self, pno, rect, click_pt):
        page = self.doc[pno]
        if rect is None or rect.width < 10 or rect.height < 8:
            vp = geom.Point(click_pt) * page.rotation_matrix
            vrect = geom.Rect(vp.x, vp.y, vp.x + 220, vp.y + 80) & page.rect
        else:
            vrect = page.page_rect_to_view(rect)
        v = self._text_dialog("Textfeld", "box", box=self.last_box)
        if v is None or not v["text"].strip():
            return
        self.last_box = dict(align=v["align"], border=v["border_hex"], border_width=v["border_width"],
                             fill=v["fill_hex"], autofit=v["autofit"])
        data = self._box_data(v, wrap=True, w=vrect.width, h=vrect.height)
        res = self._create_box(pno, vrect.tl, data)
        if res is not None:
            self._select_after(pno, "box", res["name"])      # 2.0.2: gleich ausgewählt (Strg+C / Strg+V)
            msg = "Textfeld eingefügt (Schriftgrösse %.1f pt)." % res["size"]
            if res["h"] > vrect.height + 0.5:
                msg = "Hinweis: Der Text ist länger als das Feld – das Feld wurde nach unten vergrössert."
            self.statusBar().showMessage(msg, 6000)

    def add_formula_at(self, pno, pt):
        if not self.doc:
            return
        dlg = FormulaDialog(self, tex=self.last_formula, size=self.last_formula_size, font_spec=self.last_font,
                            render_fn=self._render_formula)
        if dlg.exec() != FormulaDialog.Accepted:
            return
        v = dlg.values()
        if not v["tex"].strip():
            return
        self.last_formula, self.last_formula_size = v["tex"], v["size"]
        data = {"v": 1, "kind": "formula", "tex": v["tex"], "font": v["font"], "size": v["size"],
                "color": list(v["color"]), "w": 100, "h": 1}
        self._create_box(pno, geom.Point(pt) * self.doc[pno].rotation_matrix, data,
                         msg="Formel eingefügt – ziehen = verschieben, Doppelklick = bearbeiten.")

    def edit_box(self, pno, box):
        """Vorhandenes Textfeld / Formel bearbeiten (Inhalt, Schrift, Farbe …)."""
        d = box.data
        if d["kind"] == "formula":
            dlg = FormulaDialog(self, tex=d.get("tex", ""), size=d.get("size", 16), font_spec=d.get("font"),
                                color=pdf_to_hex(d.get("color", (0, 0, 0))), render_fn=self._render_formula)
            if dlg.exec() != FormulaDialog.Accepted:
                return
            v = dlg.values()
            new = None
            if v["tex"].strip():
                new = dict(d, tex=v["tex"], font=v["font"], size=v["size"], color=list(v["color"]))
        else:
            framed = bool(d.get("border") or d.get("fill"))
            mode = "box" if framed else ("edit" if d.get("wrap") else "add")
            boxcfg = dict(align=d.get("align", 0), border=pdf_to_hex(d["border"]) if d.get("border") else None,
                          border_width=d.get("border_width", 1), fill=pdf_to_hex(d["fill"]) if d.get("fill") else None,
                          autofit=d.get("autofit", False))
            v = self._text_dialog("Textfeld bearbeiten", mode, segs=d.get("segs", []), size=d.get("size", 12),
                                  font_spec=d.get("font"), color=pdf_to_hex(d.get("color", (0, 0, 0))),
                                  allow_delete=True, box=boxcfg)
            if v is None:
                return
            new = None
            if v["text"].strip():
                v.setdefault("border", d.get("border") if mode != "box" else None)
                v.setdefault("fill", d.get("fill") if mode != "box" else None)
                v.setdefault("border_width", d.get("border_width", 1))
                v.setdefault("autofit", d.get("autofit", False))
                # Schrift grösser/kleiner -> Feld wächst/schrumpft im gleichen Verhältnis
                base = scaled_box_data(d, v["size"]) if abs(v["size"] - d.get("size", 12)) > 0.01 else d
                new = self._box_data(v, wrap=d.get("wrap", False), w=base.get("w", 100),
                                     h=base.get("h", 1) if d.get("wrap") else 1)
                new["line_gap"] = d.get("line_gap", 1.25)
                if d.get("tabs"):
                    f = v["size"] / max(float(d.get("size", 12)), 0.1)      # Tabstopps wachsen mit der Schrift
                    new["tabs"] = [t * f for t in d["tabs"]]
        if new is not None:
            self._ensure_font(new.get("font"))
        extra = {"grow": True} if new is not None and new.get("kind") == "text" else {}
        res = self.mutate("box_replace", pno=pno, name=box.name, tl=None,           # ab 2.2.0: einzeiliger Text wächst mit
                          data=box_data_for_service(new) if new is not None else None, **extra)
        if res is not None:
            if res["name"]:
                self._select_after(pno, "box", res["name"])
            self.statusBar().showMessage("Textfeld gelöscht." if new is None else "Textfeld geändert.", 4000)

    def resize_box(self, pno, box, vrect, handle):
        """
        Grösse eines Textfelds ändern (vrect in Ansichtskoordinaten).
        Text: Breite = Umbruchbreite, Höhe = Feldhöhe (mit «automatisch verkleinern» passt sich die Schrift
        an). Formel: wird proportional vergrössert/verkleinert.
        """
        d = dict(box.data)
        old = self.doc[pno].page_rect_to_view(box.rect)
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
        sd = box_data_for_service(d)
        self._ensure_font(d.get("font"))
        r = self.call("box_info", data=sd)                # Grösse berechnet der Dienst (Schriftmetrik)
        if r is None:
            return
        w, h, size = r[0]["w"], r[0]["h"], r[0]["size"]
        # gegenüberliegende Kante bleibt stehen
        x = vrect.x1 - w if "l" in handle else vrect.x0
        y = vrect.y1 - h if "t" in handle else vrect.y0
        res = self.mutate("box_replace", pno=pno, name=box.name, tl=[x, y], data=sd)
        if res is not None and res["name"]:
            self._select_after(pno, "box", res["name"])
            if d["kind"] == "formula":
                msg = "Formel skaliert (Schriftgrösse %.1f pt)." % size
            elif h > vrect.height + 0.5:
                msg = "Feld angepasst – der Text braucht %.0f pt Höhe, das Feld wurde entsprechend verlängert." % h
            else:
                msg = "Feldgrösse geändert (%.0f × %.0f pt%s)." % (w, h, ", Schrift %.1f pt" % size
                                                                    if size != d["size"] else "")
            self.statusBar().showMessage(msg, 5000)

    def move_box(self, pno, box, dx, dy):
        res = self.mutate("box_move", pno=pno, name=box.name, dx=dx, dy=dy)
        if res is not None:
            self._select_after(pno, "box", res["name"])
            self.statusBar().showMessage("Textfeld verschoben.", 2500)

    def add_mark(self, pno, start, end, tool):
        rects = self.select_lines(pno, start, end)
        if not rects:
            return
        kind = {T_HIGHLIGHT: "highlight", T_UNDERLINE: "underline"}.get(tool, "strikeout")
        self.mutate("add_markup", pno=pno, kind=kind, quads=[list(r) for r in rects],
                    color=list(qcolor_to_pdf(self.mark_color)))

    def add_note_at(self, pno, pt):
        dlg = NoteDialog(self)
        if dlg.exec() != NoteDialog.Accepted or not dlg.text().strip():
            return
        self.mutate("add_note", msg="Notiz hinzugefügt – im Lesemodus anklicken zum Öffnen.", pno=pno,
                    point=list(geom.Point(pt)), text=dlg.text()[:100_000])

    def add_ink(self, pno, pts, highlighter=False):
        simp = [pts[0]]
        for p in pts[1:]:
            if abs(p.x - simp[-1].x) + abs(p.y - simp[-1].y) >= 0.8:
                simp.append(p)
        if len(simp) < 2:
            return
        color = qcolor_to_pdf(self.mark_color if highlighter else self.pen_color)
        self.mutate("add_ink", pno=pno, points=[[p.x, p.y] for p in simp][:200_000], color=list(color),
                    width=self.hl_width if highlighter else self.pen_width, highlighter=bool(highlighter))

    def add_line(self, pno, a_pt, b_pt, arrow=False):
        self.mutate("add_line", pno=pno, a=list(a_pt), b=list(b_pt), arrow=bool(arrow),
                    color=list(qcolor_to_pdf(self.pen_color)), width=self.pen_width)

    def finish_rect(self, tool, pno, rect, click_pt):
        page = self.doc[pno]
        if tool == T_TEXTBOX:
            return self.add_textbox(pno, rect, click_pt)
        if tool in (T_RECT, T_ELLIPSE):
            if rect is None or rect.is_empty:
                return
            return self.mutate("add_shape", pno=pno, shape="rect" if tool == T_RECT else "circle",
                               rect=list(rect), color=list(qcolor_to_pdf(self.pen_color)), width=self.pen_width)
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
                vp = geom.Point(click_pt) * page.rotation_matrix
                w = {T_IMAGE: 200, T_SIGN: 170, T_STAMP: 150}[tool]
                h = w / aspect
                vr = geom.Rect(vp.x, vp.y, vp.x + w, vp.y + h)
                if tool == T_SIGN:     # Unterschrift: Klickpunkt = Mitte links
                    vr = vr - (0, h / 2, 0, h / 2)
                rect = page.view_rect_to_page(vr) & page.unrotated_rect()
            self.place_image(pno, rect, png, tool)

    def place_image(self, pno, rect, png, tool):
        """Bild/Unterschrift: als Objekt im Seiteninhalt (vor/hinter Text anordenbar). Stempel: als Anmerkung."""
        page = self.doc[pno]
        if tool in (T_IMAGE, T_SIGN):
            res = self.mutate("image_create", payload=png, pno=pno, vrect=list(page.page_rect_to_view(rect)),
                              label="Unterschrift" if tool == T_SIGN else "Bild")
            if res is None:
                return
            self.set_tool(T_VIEW)
            self._select_after(pno, "box", res["name"])
        else:
            data = png
            if page.rotation:              # Stempel-PNG selbst erzeugt (make_stamp_png) – keine fremden Daten
                img = QImage.fromData(png)
                data = png_bytes(img.transformed(QTransform().rotate(-page.rotation)))
            if self.mutate("stamp_add", payload=data, pno=pno, rect=list(rect)) is None:
                return
        self.statusBar().showMessage({T_IMAGE: "Bild eingefügt – ziehen = verschieben, Ecke = Grösse, "
                                               "Entf = löschen.",
                                      T_SIGN: "Unterschrift eingefügt – ziehen = verschieben, Ecke = Grösse.",
                                      T_STAMP: "Stempel gesetzt – weiter klicken für mehr."}[tool], 6000)

    def paste_clipboard(self):
        """Strg+V: Bild aus der Zwischenablage (Screenshot, kopiertes Bild oder kopierte Bilddatei) einfügen.
        Ab 2.0.1 dekodiert die Oberfläche KEIN Zwischenablage-Bild mehr: Sie liest nur die kodierten Rohbytes
        (PNG bzw. Bitmap, clipimg.py) und übergibt sie dem PDF-Dienst, der das Format am Inhalt erkennt, die
        Grenzen prüft und dekodiert. Kopierte Bilddateien werden ebenso im Dienst geprüft."""
        if not self.doc:
            return
        if self.paste_box():                 # 2.0.2: kopiertes Textfeld/Formel
            return
        md = QGuiApplication.clipboard().mimeData()
        png = None
        w = h = 0
        try:
            raw = clipimg.raw_image(md)       # ab 2.0.1: nur kodierte Rohbytes, KEINE Dekodierung in der Oberfläche
            if raw:
                png, w, h = self._import_image_bytes(raw)
            elif md is not None and md.hasUrls():
                for u in md.urls():
                    f = u.toLocalFile()
                    if f.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff")):
                        png, w, h = self._import_image_file(f)
                        break
        except (sec.SecurityError, clipimg.ClipboardImageError) as ex:
            QMessageBox.warning(self, APP_NAME, plain(ex))
            return
        if not png:
            self.statusBar().showMessage("Die Zwischenablage enthält kein Bild (oder nur in einem Format, das nicht "
                                         "sicher übernommen werden kann).", 4000)
            return
        pno = self.view.current_page()
        page = self.doc[pno]
        pr = page.rect
        # sichtbare Mitte der Seite (Ansichtskoordinaten)
        vis = self.view.mapToScene(self.view.viewport().rect()).boundingRect() & self.view.rects[pno]
        o, z = self.view.rects[pno], self.view.zoom
        if vis.isEmpty():
            c = geom.Point(pr.width / 2, pr.height / 2)
        else:
            c = geom.Point((vis.center().x() - o.x()) / z, (vis.center().y() - o.y()) / z)
        w, h = w * 0.75, h * 0.75          # 96 dpi -> pt
        f = min(1.0, pr.width * 0.6 / max(w, 1), pr.height * 0.6 / max(h, 1))
        w, h = max(w * f, 8), max(h * f, 8)
        vr = geom.Rect(c.x - w / 2, c.y - h / 2, c.x + w / 2, c.y + h / 2)
        vr = vr + (max(0, -vr.x0), max(0, -vr.y0), max(0, -vr.x0), max(0, -vr.y0))
        rect = page.view_rect_to_page(vr) & page.unrotated_rect()
        self.place_image(pno, rect, png, T_IMAGE)

    def paste_box(self):
        """Kopiertes Textfeld/Formel einfügen – nur, solange die Zwischenablage noch den kopierten Text enthält
        (sonst gilt der neuere Inhalt, z. B. ein Bild). Gleiche Seite: versetzt; andere Seite: gleiche Stelle."""
        c = BOX_CLIPBOARD
        if not c["data"]:
            return False
        cb = QGuiApplication.clipboard()
        md = cb.mimeData()
        if md is None or md.hasImage() or cb.text() != c["text"]:
            return False
        pno = self.view.current_page()
        page = self.doc[pno]
        vr = geom.Rect(c["vrect"])
        same = c["win"] == id(self) and c["pno"] == pno
        if c.get("target") != (id(self), pno):      # Versatz zählt je Zielseite neu
            c["target"], c["n"] = (id(self), pno), 0
        c["n"] += 1
        off = PASTE_OFFSET * (c["n"] if same else c["n"] - 1)
        pw, ph = page.rect.width, page.rect.height
        x = min(max(0.0, vr.x0 + off), max(0.0, pw - min(vr.width, pw)))
        y = min(max(0.0, vr.y0 + off), max(0.0, ph - min(vr.height, ph)))
        res = self._create_box(pno, geom.Point(x, y), dict(c["data"]),
                               msg="Eingefügt – ziehen = verschieben, Strg+V = noch einmal.")
        if res is not None:
            self._select_after(pno, "box", res["name"])
        return True

    def prepare_image(self):
        if not self.doc:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Bild einfügen", "",
                                              "Bilder (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
        if not path:
            self.set_tool(self.view.tool)
            return
        try:
            data, w, h = self._import_image_file(path)
        except sec.SecurityError as ex:
            QMessageBox.warning(self, APP_NAME, plain(ex))
            self.set_tool(self.view.tool)
            return
        self.pending_image = (data, w / max(1, h))
        self.set_tool(T_IMAGE)

    def prepare_signature(self):
        if not self.doc:
            return
        dlg = SignatureDialog(self, load_fn=self._load_signature_image)
        if dlg.exec() != SignatureDialog.Accepted or not dlg.result_png:
            self.set_tool(self.view.tool)
            return
        img = QImage.fromData(dlg.result_png)        # selbst erzeugtes PNG (Zeichnung bzw. Bildpunkte vom Dienst)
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
            self.prepare_stamp(text.strip().upper()[:200], "#1a4fd6")

    # ---------- Schwärzen: markieren (Vorschau) -> ausdrücklich anwenden ----------
    def mark_count(self, pno=None):
        if not self.doc:
            return 0
        pages = range(self.doc.page_count) if pno is None else [pno]
        missing = [i for i in pages if i not in self.marks_cache]
        if missing:
            r = self.call("marks", quiet=True, pages=missing)
            got = {p: [geom.Rect(x) for x in rects] for p, rects in (r[0]["marks"] if r else [])}
            for i in missing:
                self.marks_cache[i] = got.get(i, [])
        return sum(len(self.marks_cache.get(i) or []) for i in pages)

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
        if self.mutate("add_marks", pno=pno, rects=[list(rect)]) is not None:
            self._marked_status()

    def text_redaction_rects(self, pno, start, end):
        """Flächen für «Text schwärzen»: je ausgewählter Textzeile ein Rechteck um genau die ausgewählten
        ZEICHEN – auch Teile eines Wortes (im Dienst an einer Kopie der Seite geprüft). Wirft SecurityError."""
        sel = self.select_chars(pno, start, end)
        keys = sorted({c[0] for c in sel if c[1].strip()})
        if not keys:
            return []
        try:
            res, _ = self.svc.call("text_redaction_rects", pno=pno, keys=[list(k) for k in keys])
        except svcmod.ServiceCrashed as ex:
            self._service_crashed(ex.message)
            return []
        except svcmod.ServiceError as ex:
            raise sec.SecurityError(ex.message)
        return [geom.Rect(r) for r in res["rects"]]

    def mark_text_redaction(self, pno, start, end):
        """Ausgewählten Text (wie beim Markieren) zur Schwärzung markieren – nur Vorschau."""
        try:
            rects = self.text_redaction_rects(pno, start, end)
        except sec.SecurityError as ex:
            QMessageBox.warning(self, "Text schwärzen", "Nicht markiert.\n\n%s" % plain(ex))
            return
        if not rects:
            self.statusBar().showMessage("Kein Text ausgewählt – über den Text ziehen. Für Bilder, Grafiken oder "
                                         "Scans «Bereich schwärzen» (Q) verwenden.", 6000)
            return
        self._redaction_hint()
        if self.mutate("add_marks", pno=pno, rects=[list(r) for r in rects]) is not None:
            self._marked_status()

    def remove_mark_at(self, pno, pt):
        if self.mutate("remove_mark_at", pno=pno, point=list(pt)) is not None:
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
        if self.mutate("clear_marks", msg="Schwärzungs-Markierungen entfernt.", pages=sorted(marks)) is not None:
            self.pending_terms = set()
            self._update_enabled()

    def apply_redaction_marks(self, confirm=True):
        """
        Alle markierten Bereiche endgültig schwärzen (nach ausdrücklicher Bestätigung). Pro Seite wird im
        Dienst geschwärzt und geprüft; schlägt eine Seite fehl, wird ALLES zurückgenommen. True = erfolgreich.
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
                % (n, len(marks), plain("\n• Begriff(e) %s auch in Metadaten, Lesezeichen, Kommentaren, Feldern, "
                                        "Links und Anhängen" % ", ".join("«%s»" % t for t in sorted(self.pending_terms)[:5]))
                   if self.pending_terms else ""),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            self.statusBar().showMessage("Nicht geschwärzt – die Markierungen bleiben bestehen.", 5000)
            return False
        terms = sorted(t for t in self.pending_terms if 0 < len(t) <= 200)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = self.mutate("apply_redactions", title="Schwärzen", terms=terms)
        finally:
            QApplication.restoreOverrideCursor()
        if res is None:
            self._update_enabled()
            return False
        self.redacted = True
        self.redacted_terms |= set(res["words"])
        self.redacted_full_terms |= set(terms)
        self.pending_terms = set()
        self.redacted_image_digests |= set(res["digests"])
        for pxref, r in res["regions"]:
            self.redaction_regions.append((pxref, geom.Rect(r)))
        self._update_enabled()
        lines = ["✓ %d Bereich(e) auf %d Seite(n) geschwärzt – Inhalt entfernt, nicht nur überdeckt"
                 % (res["n_regions"], res["n_pages"]),
                 "✓ Geprüft: kein Text (auch kein unsichtbarer), keine Originalbildpixel, keine Grafiken, "
                 "Anmerkungen, Felder oder Links mehr in den Flächen"]
        if res["removed"]:
            lines.append("✓ %d Anmerkung(en)/Formularfeld(er)/Link(s) entfernt" % res["removed"])
        if res["images"]:
            lines.append("✓ %d Bild(er): Pixel im Bereich entfernt" % res["images"])
        if res["complex"]:
            lines.append("✓ %d Vektorgrafik(en) ragten über die Fläche hinaus und wurden ganz entfernt" % res["complex"])
        if res["alternatives"]:
            lines.append("✓ %d Alternativtext(e)/versteckte Daten der Seiten entfernt" % res["alternatives"])
        if res["stats"]:
            lines.append("✓ Ausserhalb des Seiteninhalts entfernt: %s"
                         % ", ".join("%d in %s" % (v, theme.tr(k)) for k, v in res["stats"]))
        if res["rest"]:
            lines.append("⚠ %d Fundstelle(n) der Suchbegriffe sind noch im Seitentext – bitte prüfen!" % res["rest"])
        lines.append("")
        lines.append("Wichtig: Endgültig in der Datei wird die Schwärzung beim Speichern. Dabei wird die Datei "
                     "vollständig neu geschrieben (ohne frühere Fassungen) und nochmals geprüft. "
                     "Empfohlen: als neue Datei speichern – das Original bleibt unverändert.")
        QMessageBox.information(self, "Schwärzung angewendet", plain("\n".join(lines)))
        self.statusBar().showMessage("%d Bereich(e) geschwärzt und geprüft – noch nicht gespeichert."
                                     % res["n_regions"], 8000)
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
        res = self.mutate("redact_rect", title="Schwärzen", pno=pno, rect=list(rect))
        if res is not None:
            self.redacted = True
            self.redacted_terms |= set(res["words"])
            self.redacted_image_digests |= set(res["digests"])
            self.redaction_regions.append((res["region"][0], geom.Rect(res["region"][1])))
            extra = " (inkl. %d Anmerkung(en)/Feld(er))" % res["removed"] if res["removed"] else ""
            self.statusBar().showMessage("Bereich geschwärzt und geprüft%s." % extra, 5000)

    def redact_all_hits(self):
        """Alle Suchtreffer zur Schwärzung markieren (Vorschau) und danach ausdrücklich bestätigen lassen."""
        if not self.search_hits:
            self.run_search()
        if not self.search_hits:
            self.statusBar().showMessage("Keine Suchtreffer zum Schwärzen.", 3000)
            return
        term = self.search_edit.text().strip()
        n = len(self.search_hits)
        if self.mutate("add_marks_multi", items=[[p, list(r)] for p, r in self.search_hits]) is None:
            return
        if term:
            self.pending_terms.add(term[:200])
        self.search_hits, self.search_idx = [], -1
        self.redraw_search_hits()
        self._update_enabled()
        total = self.mark_count()
        if QMessageBox.question(
                self, "Schwärzen", "%d Treffer für «%s» sind jetzt zur Schwärzung markiert (Vorschau, dunkel "
                "schraffiert).\n\nJetzt alle %d markierten Bereiche endgültig schwärzen? Der Inhalt wird "
                "entfernt – auch aus Metadaten, Lesezeichen, Kommentaren, Formularfeldern, Links und Anhängen."
                "\n\nNein = Markierungen zuerst prüfen (später: «⬛ Anwenden»)." % (n, plain(term), total),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.apply_redaction_marks(confirm=False)
        else:
            self.statusBar().showMessage("%d Treffer markiert – noch NICHT geschwärzt. Endgültig: «⬛ Anwenden» "
                                         "/ Strg+Shift+Q." % n, 8000)

    def _unique_field_name(self, base):
        r = self.call("field_names", quiet=True)
        names = set(r[0]["names"]) if r else set()
        if base not in names:
            return base
        i = 2
        while "%s_%d" % (base, i) in names:
            i += 1
        return "%s_%d" % (base, i)

    def add_form_field(self, pno, rect, click_pt):
        page = self.doc[pno]
        if rect is None or rect.width < 6 or rect.height < 6:
            vp = geom.Point(click_pt) * page.rotation_matrix
            rect = page.view_rect_to_page(geom.Rect(vp.x, vp.y, vp.x + 180, vp.y + 22))
        dlg = FormFieldDialog(self, self._unique_field_name("Feld"))
        if dlg.exec() != FormFieldDialog.Accepted:
            return
        v = dlg.values()
        name = self._unique_field_name(v["name"])[:200] or "Feld"
        if self.mutate("add_widget", pno=pno, rect=list(rect), name=name, kind=int(v["kind"]), size=float(v["size"]),
                       value=str(v["value"] or "")[:100_000],
                       choices=[str(c)[:2000] for c in (v["choices"] or [])][:1000]) is not None:
            self.statusBar().showMessage("Formularfeld «%s» erstellt – im Lesemodus anklicken zum Ausfüllen." % name,
                                         5000)

    def erase_at(self, pno, pt):
        hit = self.erasable_at(pno, pt)
        if hit is None:
            self.statusBar().showMessage("Hier gibt es nichts zu entfernen.", 3000)
            return
        kind, _, key = hit
        if self.mutate("erase", pno=pno, kind=kind, key=key) is not None:
            self.statusBar().showMessage("Entfernt.", 3000)

    def clear_page_marks(self):
        if not self.doc:
            return
        pno = self.view.current_page()
        pi = self.page_info(pno)
        kinds = (A_HIGHLIGHT, A_UNDERLINE, A_STRIKE_OUT, A_SQUIGGLY)
        if not pi or not any(a["type"] in kinds for a in pi.annots):
            self.statusBar().showMessage("Seite %d hat keine Markierungen." % (pno + 1), 3000)
            return
        self.mutate("clear_markups", pno=pno)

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
        self._ensure_font(v["font"])
        self.mutate("watermark", msg="Wasserzeichen auf %d Seite(n) eingefügt." % len(pages), pages=pages,
                    text=v["text"][:10_000], font=dict(v["font"]), size=float(v["size"]), color=list(v["color"]),
                    opacity=float(v["opacity"]), angle=float(v["angle"]), behind=bool(v["behind"]))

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
        if not pages:
            return
        total = len(pages)
        datum = datetime.date.today().strftime("%d.%m.%Y")
        datei = os.path.basename(self.path or theme.tr("Unbenannt") + ".pdf")
        items = []
        for i, p in enumerate(pages):
            text = v["fmt"].replace("{n}", str(v["start"] + i)).replace("{total}", str(total + v["start"] - 1)) \
                .replace("{datum}", datum).replace("{datei}", datei).replace("{date}", datum).replace("{file}", datei)
            items.append([p, text[:2000]])
        self.mutate("page_numbers", msg="Seitenzahlen auf %d Seite(n) eingefügt." % len(pages), items=items,
                    size=float(v["size"]), color=list(v["color"]), margin=float(v["margin"]), pos=int(v["pos"]))

    # ---------- Kontextmenü ----------
    def context_menu(self, pno, pt, gpos):
        m = QMenu(self)
        if self.selected_text:
            m.addAction("Kopieren").triggered.connect(self.copy_selection)
            m.addSeparator()
        if any(r.contains(pt) for r in self.marks(pno)):
            m.addAction("⬛ Markierte Bereiche endgültig schwärzen… (%d)" % self.mark_count()) \
                .triggered.connect(lambda: self.apply_redaction_marks())       # mit Sicherheitsabfrage
            m.addAction("Diese Schwärzungs-Markierung entfernen").triggered.connect(
                lambda: self.remove_mark_at(pno, pt))
            m.addSeparator()
        hit = self.erasable_at(pno, pt)
        note = self.annot_at(pno, pt, [A_TEXT, A_FREE_TEXT, A_SQUARE, A_CIRCLE, A_HIGHLIGHT, A_INK, A_LINE,
                                       A_UNDERLINE, A_STRIKE_OUT])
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
                am.addAction(self._kt(label)).triggered.connect(lambda _=False, w=where: self.restack_object(pno, obj, w))
            m.addAction(self._kt("🗑 Löschen (Entf)")).triggered.connect(lambda: self.delete_object(pno, obj))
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
                r = self.call("search", quiet=True, term=term[:500])
            finally:
                QApplication.restoreOverrideCursor()
            if r:
                self.search_hits = [(p, geom.Rect(rr)) for p, rr in r[0]["hits"]]
                if r[0]["truncated"]:
                    self.statusBar().showMessage("Sehr viele Treffer – nur die ersten %d werden angezeigt."
                                                 % len(self.search_hits), 6000)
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
            if pno >= len(v.rects):
                continue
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
        color = list(qcolor_to_pdf(self.mark_color))
        by_page = {}
        for pno, r in self.search_hits:
            by_page.setdefault(pno, []).append(list(r))
        n = len(self.search_hits)
        first = True
        for pno in sorted(by_page):
            if self.mutate("add_markup", push_undo=first, pno=pno, kind="highlight", quads=by_page[pno],
                           color=color, separate=True) is None:
                break
            first = False
        self.statusBar().showMessage("%d Treffer markiert." % n, 5000)

    # ======================================================================
    # Hilfe
    # ======================================================================
    def privacy_dialog(self):
        dlg = PrivacyDialog(self, self.settings)
        dlg.exec()
        if dlg.cleared_all:
            self.mark_color, self.pen_color, self.pen_width = MARK_COLORS[0][1], PEN_COLORS[0][1], 2.0
            self.width_spin.setValue(2)
            self.a_night.setChecked(True)
            self.set_design("classic")
            self.apply_theme("system")
            self.set_shortcuts(dict(keymap.DEFAULTS))
            self.settings.clear()       # apply_theme hat evtl. wieder geschrieben
            self.statusBar().showMessage("Alle gespeicherten Daten wurden gelöscht.", 6000)

    def show_shortcuts(self):
        ShortcutsDialog(self).exec()

    def set_shortcuts(self, mapping):
        """Neue Belegung speichern und sofort in allen offenen Fenstern anwenden."""
        keymap.save(self.settings, mapping)
        for w in QApplication.topLevelWidgets():
            if isinstance(w, MainWindow):
                w.apply_shortcuts()

    def _set_shortcut(self, cid, a):
        seq = QKeySequence(keymap.current(cid), QKeySequence.PortableText)
        a.setShortcut(seq)
        tip = theme.tr(a._tip)
        a.setToolTip("%s (%s)" % (tip, seq.toString(QKeySequence.NativeText)) if keymap.current(cid) else tip)

    def _kt(self, message):
        """Übersetzter Hinweistext mit den aktuell vergebenen Kurzbefehlen."""
        return keymap.fix(theme.tr(message))

    def apply_shortcuts(self):
        for cid, a in self.commands.items():
            self._set_shortcut(cid, a)
        self.a_clip.setText(self._kt("📋 Bild aus Zwischenablage (Strg+V)"))
        self.sidebar_strip.setToolTip(self._kt("Seitenleiste ausklappen (F4)"))
        self.fold_button.setToolTip(self._kt("Seitenleiste einklappen (F4)"))
        self.search_edit.setPlaceholderText(self._kt("Suchen (Strg+F)"))
        self.cmd_field.relabel()
        self._update_enabled()

    def about(self):
        eng = self.svc.engine if self.svc.running and self.svc.engine else None
        if eng:
            engine = theme.tr("PyMuPDF %s / MuPDF %s (im isolierten PDF-Dienst%s)") % (
                html.escape(eng["pymupdf"]), html.escape(eng["mupdf"]),
                theme.tr(", ohne PDF-JavaScript" if not eng["js_compiled"] else ", MIT PDF-JavaScript – nur Entwicklung"))
            sb = self.svc.sandbox_report or {}
            engine += theme.tr("<br>Sandbox: %s, %d Prüfungen bestanden") % (html.escape(str(sb.get("level", "?"))),
                                                                   len(sb.get("checks", [])))
        else:
            engine = theme.tr("PDF-Dienst noch nicht gestartet (startet beim ersten Öffnen eines Dokuments).")
        QMessageBox.about(self, APP_NAME,
                          theme.tr("<b>%s %s</b><br><br>PDFs lesen, bearbeiten, kommentieren, unterschreiben "
                                   "und Seiten verwalten.<br><br>PDF-Engine: %s") % (APP_NAME, APP_VERSION, engine))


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
    # fertiges Programm: keine Qt-Diagnose-/Plugin-Variablen von aussen (ab 2.1.0 auch im Linux-Paket)
    sec.harden_qt_environment(frozen=bool(getattr(sys, "frozen", False)) or svcmod.sandbox.packaged())
    if sys.platform.startswith("linux") and svcmod.sandbox.packaged():
        import linuxpaths                   # ab 2.1.0: Qt-Plugin-Pfade nur innerhalb der geprüften Closure
        try:
            sec.restrict_qt_paths(linuxpaths.trusted_system_dirs(svcmod.sandbox.app_dir()))
        except linuxpaths.LinuxPathError:
            sec.restrict_qt_paths([])
    _install_excepthook()
    if sys.platform == "win32":
        try:   # eigenes Taskleisten-Symbol statt Python-Symbol
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Timo.PDFEditor")
        except Exception:
            pass
    import linuxgui                         # ab 2.1.0: unter Linux Wayland bevorzugen (vor QApplication)
    linuxgui.prefer_wayland()
    app = QApplication(sys.argv)
    app.instance_mutex = _create_mutex()   # Handle muss bis Programmende leben
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG)
    app.setApplicationVersion(APP_VERSION)
    if sys.platform.startswith("linux"):
        app.setDesktopFileName("pdf-editor")   # ab 2.1.0: Wayland-app_id = Menüeintrag (Symbol in der Taskleiste)
    app.setStyle("Fusion")
    # Die Oberfläche dekodiert keine fremden Bilder (auch keine Zwischenablage-Bilder, ab 2.0.1); Grenze als
    # zusätzliche Absicherung für eigene Grafiken (Stempel, Unterschrift):
    QImageReader.setAllocationLimit(256)    # MB
    # ab 2.0.1: DLL-Positivliste der Oberfläche (fertiges Programm: fail-closed; Entwicklung: nur Hinweis)
    g_ok, g_bad, _n = _dg_guard.default_guard().check()
    # ab 2.1.0: auch installierte Linux-Pakete (Nix) – sandbox.packaged(); unter Windows identisch mit «frozen»
    if (getattr(sys, "frozen", False) or svcmod.sandbox.packaged()) and (not g_ok or not _DLL_SEARCH[0]
                                                                         or not _IMG_LOAD[0]):
        # ab 2.1.0: vollständige Liste im Terminal (das Fenster zeigt nur die ersten fünf)
        print("PDF Editor nicht gestartet – Verstösse der Positivliste:\n  " + "\n  ".join(
            g_bad or [_DLL_SEARCH[1] if not _DLL_SEARCH[0] else _IMG_LOAD[1]]), file=sys.stderr)
        QMessageBox.critical(None, APP_NAME, "Der PDF Editor wurde nicht gestartet: Es ist eine nicht zugelassene "
                             "oder veränderte Programmbibliothek geladen.\n\n%s\n\nBitte das Setup erneut "
                             "ausführen. Ist die Datei Teil eines Sicherheitsprodukts, kann ein Administrator sie "
                             "ausdrücklich zulassen (Dokumentation: «DLL-Positivliste»)."
                             % plain("\n".join((g_bad or [_DLL_SEARCH[1] if not _DLL_SEARCH[0] else _IMG_LOAD[1]])[:5])))
        sys.exit(6)
    if not g_ok:
        print("Hinweis (Entwicklung): DLL-Positivliste: %s" % "; ".join(g_bad[:5]), file=sys.stderr)
    translator = QTranslator(app)
    theme.set_language(str(QSettings(ORG, APP_NAME).value("language", "de")))
    if theme.LANG == "en":                  # Oberfläche auf Englisch: Qt-Texte englisch, eigene Texte per Tabelle
        QLocale.setDefault(QLocale(QLocale.English))
        theme.install_language_hooks(app)
    elif translator.load(QLocale(QLocale.German), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    if "--selftest" in sys.argv:
        print("selftest ok, version=%s, de=%s, engine_in_gui=%s" % (APP_VERSION, not translator.isEmpty(),
                                                                    sec.engine_loaded()))
        return
    win = MainWindow()
    OPEN_WINDOWS.append(win)
    win.showMaximized()          # startet immer im Vollbild (maximiert, Taskleiste bleibt sichtbar)
    x11 = linuxgui.warning_text(QGuiApplication.platformName())
    if x11:                                 # ab 2.1.0: X11 erlaubt Mitlesen/Bildschirmfotos – sichtbar warnen
        win.show_display_warning(x11)
    if sys.platform.startswith("linux") and svcmod.sandbox.packaged():
        import linuxpaths                   # ab 2.1.0: Besitzprüfung des Programmordners (wie «Program Files»)
        prob = linuxpaths.trust_problem(svcmod.sandbox.app_dir())
        if prob:
            win.show_display_warning(
                "Sicherheitswarnung: Der Programmordner des PDF Editors ist nicht schreibgeschützt (%s). Andere "
                "Programme dieses Benutzers könnten Programmdateien verändern. Bitte mit packaging/linux/install.sh "
                "nach /opt/pdf-editor installieren (root-eigen)." % prob,
                short="⚠ Programmordner beschreibbar")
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
