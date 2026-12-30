# -*- coding: utf-8 -*-
"""Dialoge des PDF Editors.

Ab 2.0 ohne PDF-Engine: Formel-Vorschau, Prüfung fehlender Zeichen und das Laden von Bildern laufen im
isolierten PDF-Dienst (Rückruffunktionen des Hauptfensters: render_fn, missing_fn, load_fn). Fremde Texte
werden nur als reiner Text angezeigt (kein Rich-Text)."""
import datetime
import sys
import re

from PySide6.QtCore import (QBuffer, QByteArray, QEvent, QIODevice, QKeyCombination, QPointF, QRectF, QSettings, Qt,
                            QTimer)
from PySide6.QtGui import (QAction, QColor, QFont, QFontInfo, QIcon, QImage, QKeySequence, QPainter, QPainterPath,
                           QPen, QPixmap, QTextCharFormat, QTextCursor)
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QCompleter, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
                               QPlainTextEdit, QPushButton, QSpinBox, QTextEdit, QToolButton,
                               QVBoxLayout, QWidget, QButtonGroup, QRadioButton, QGridLayout,
                               QListWidget, QListWidgetItem)

import theme
import keymap
import fonts
import security as sec


# --------------------------------------------------------------------------
# Hilfs-Widgets
# --------------------------------------------------------------------------
def swatch_icon(color, size=16):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    if color is None:
        p.setPen(QPen(QColor("#888"), 1))
        p.setBrush(QColor("white"))
        p.drawRoundedRect(1, 1, size - 2, size - 2, 3, 3)
        p.setPen(QPen(QColor("#d93025"), 2))
        p.drawLine(3, size - 3, size - 3, 3)
    else:
        p.setBrush(QColor(color))
        p.setPen(QPen(QColor("#666"), 1))
        p.drawRoundedRect(1, 1, size - 2, size - 2, 3, 3)
    p.end()
    return QIcon(pm)


class ColorButton(QToolButton):
    """Farbauswahl mit Schnellfarben und optional «Keine»."""
    PRESETS = [("Schwarz", "#000000"), ("Dunkelgrau", "#444444"), ("Blau", "#1a4fd6"),
               ("Rot", "#d32f2f"), ("Grün", "#2e7d32"), ("Orange", "#ef6c00"),
               ("Violett", "#7b1fa2"), ("Weiss", "#ffffff"), ("Gelb", "#ffeb3b"),
               ("Hellblau", "#e3f0ff"), ("Hellgelb", "#fff8d6")]

    def __init__(self, color="#000000", allow_none=False, parent=None):
        super().__init__(parent)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self._color = color
        m = QMenu(self)
        if allow_none:
            m.addAction(swatch_icon(None), "Keine").triggered.connect(lambda: self.set_color(None))
        for name, c in self.PRESETS:
            m.addAction(swatch_icon(c), name).triggered.connect(lambda _=False, c=c: self.set_color(c))
        m.addSeparator()
        m.addAction("Weitere Farben…").triggered.connect(self._pick)
        self.setMenu(m)
        self.set_color(color)

    def _pick(self):
        c = QColorDialog.getColor(QColor(self._color or "#000000"), self, "Farbe wählen")
        if c.isValid():
            self.set_color(c.name())

    def set_color(self, c):
        self._color = c
        self.setIcon(swatch_icon(c))
        self.setText("Keine" if c is None else "")

    def color(self):
        return self._color

    def pdf_color(self):
        if self._color is None:
            return None
        q = QColor(self._color)
        return (q.redF(), q.greenF(), q.blueF())


class FontPicker(QComboBox):
    """Standardfamilien + alle installierten Schriften, mit Suche."""
    _system = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setMaxVisibleItems(20)
        self.setMinimumWidth(260)
        for key, label in fonts.STD_FAMILIES:
            self.addItem(theme.tr(label), {"family": key})        # nur die Anzeige wird übersetzt, gespeichert wird «family»
        self.insertSeparator(self.count())
        if FontPicker._system is None:
            FontPicker._system = fonts.system_fonts()
        for name, path in FontPicker._system:
            self.addItem(name, {"path": path, "name": name})
        comp = self.completer()
        comp.setFilterMode(Qt.MatchContains)
        comp.setCompletionMode(QCompleter.PopupCompletion)

    def set_spec(self, spec):
        spec = spec or {}
        for i in range(self.count()):
            d = self.itemData(i)
            if not d:
                continue
            if spec.get("path") and d.get("path") == spec.get("path"):
                self.setCurrentIndex(i)
                return
            if not spec.get("path") and d.get("family") == spec.get("family", "sans"):
                self.setCurrentIndex(i)
                return
        self.setCurrentIndex(0)

    def current_data(self):
        i = self.findText(self.currentText())
        d = self.itemData(i) if i >= 0 else None
        return d or self.itemData(self.currentIndex()) or {"family": "sans"}

    def is_standard(self):
        return "family" in self.current_data()


def png_bytes(img):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


# --------------------------------------------------------------------------
# Text / Textfeld
# --------------------------------------------------------------------------
_PASTE_SCRIPT = re.compile(r"([\^_])\{([^{}\n]{1,200})\}|\^([0-9A-Za-zÀ-ž+\-−*′]+)")


class RichEdit(QTextEdit):
    """
    Texteingabe mit fett/kursiv/hoch/tief pro Zeichen. Einfügen nur als reiner Text (sicher).

    Schnelleingabe (abschaltbar):  ^ = hochstellen, _ = tiefstellen – gilt für alles, was danach
    getippt wird, bis Leerzeichen/Enter.  ^{…} bzw. _{…} = bis zur schliessenden Klammer (auch mit
    Leerzeichen).  Zweimal ^ bzw. _ = das Zeichen selbst.
    Beispiele: x^y  x^12  e^-x  a_n  a_{n+1}  x^{a b}
    """
    quick = True

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = 0          # 0 aus, 1 hoch, -1 tief
        self._brace = False
        self._fresh = False     # direkt nach ^/_ (für ^^ = Zeichen selbst, ^{ = Klammermodus)
        self.sync_tab_stops()

    def sync_tab_stops(self, em_px=None):
        """Ab 2.1.0: Tabstopps wie im PDF (alle fonts.TAB_EM Geviert) statt Qts fester 80 Pixel."""
        if em_px is None:
            em_px = QFontInfo(self.font()).pixelSize() or 13
        self.setTabStopDistance(max(4.0, fonts.TAB_EM * float(em_px)))
        self.document().setIndentWidth(self.tabStopDistance())

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.FontChange and not getattr(self, "_own_tabs", False):
            self.sync_tab_stops()

    def _set_script(self, script):
        f = QTextCharFormat()
        f.setVerticalAlignment(QTextCharFormat.AlignSuperScript if script == 1 else
                               QTextCharFormat.AlignSubScript if script == -1 else
                               QTextCharFormat.AlignNormal)
        self.mergeCurrentCharFormat(f)

    def _end_mode(self):
        self._mode, self._brace, self._fresh = 0, False, False
        self._set_script(0)

    def focusOutEvent(self, e):
        self._mode, self._brace, self._fresh = 0, False, False
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        t = e.text()
        if not self.quick or e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            return super().keyPressEvent(e)
        if t in ("^", "_"):
            want = 1 if t == "^" else -1
            if self._fresh and self._mode == want:          # ^^ -> «^» selbst
                self._end_mode()
                self.textCursor().insertText(t)
                return
            self._mode, self._brace, self._fresh = want, False, True
            self._set_script(want)
            return
        if self._mode:
            if self._fresh and t == "{":
                self._brace, self._fresh = True, False
                return
            self._fresh = False
            if self._brace and t == "}":
                self._end_mode()
                return
            if not self._brace and (t in (" ", "\t") or e.key() in (Qt.Key_Return, Qt.Key_Enter)):
                self._end_mode()
                return super().keyPressEvent(e)
            if e.key() in (Qt.Key_Escape, Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down,
                           Qt.Key_Home, Qt.Key_End):
                self._end_mode()
        return super().keyPressEvent(e)

    def insertFromMimeData(self, source):
        if not source.hasText():
            return
        text = source.text()[:te_max_text()]
        if not self.quick:
            return self.insertPlainText(text)
        # Eingefügter Text: x^{…}, x_{…} und x^123 werden direkt hoch-/tiefgestellt
        cur = self.textCursor()
        base = cur.charFormat()
        pos = 0
        for m in _PASTE_SCRIPT.finditer(text):
            cur.insertText(text[pos:m.start()], base)
            f = QTextCharFormat(base)
            if m.group(3) is not None:
                part, sc = m.group(3), 1
            else:
                part, sc = m.group(2), (1 if m.group(1) == "^" else -1)
            f.setVerticalAlignment(QTextCharFormat.AlignSuperScript if sc == 1 else QTextCharFormat.AlignSubScript)
            cur.insertText(part, f)
            pos = m.end()
        cur.insertText(text[pos:], base)
        self.setTextCursor(cur)


def te_max_text():
    return 50_000


def segs_to_document(edit, segs, family_hint):
    """Füllt eine RichEdit mit Segmenten [text, fett, kursiv, script]."""
    edit.clear()
    cur = edit.textCursor()
    for text, b, i, s in segs:
        f = QTextCharFormat()
        f.setFontWeight(QFont.Bold if b else QFont.Normal)
        f.setFontItalic(bool(i))
        f.setVerticalAlignment(QTextCharFormat.AlignSuperScript if s == 1 else
                               QTextCharFormat.AlignSubScript if s == -1 else QTextCharFormat.AlignNormal)
        cur.insertText(text, f)
    edit.moveCursor(QTextCursor.End)
    reset = QTextCharFormat()
    reset.setVerticalAlignment(QTextCharFormat.AlignNormal)
    edit.mergeCurrentCharFormat(reset)


def document_to_segs(doc):
    """Liest Segmente aus einem QTextDocument (Absätze → Zeilenumbruch)."""
    segs = []
    block = doc.begin()
    first = True
    while block.isValid():
        if not first:
            segs.append(["\n", False, False, 0])
        first = False
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid():
                f = frag.charFormat()
                va = f.verticalAlignment()
                script = 1 if va == QTextCharFormat.AlignSuperScript else (
                    -1 if va == QTextCharFormat.AlignSubScript else 0)
                text = frag.text().replace("\u2028", "\n").replace("\u2029", "\n").replace("\ufffc", "")
                if text:
                    seg = [text, f.fontWeight() >= QFont.DemiBold, f.fontItalic(), script]
                    if segs and segs[-1][1:] == seg[1:] and segs[-1][0] != "\n":
                        segs[-1][0] += text
                    else:
                        segs.append(seg)
            it += 1
        block = block.next()
    return segs


class TextDialog(QDialog):
    """
    mode: 'edit' (vorhandenen Textblock bearbeiten), 'add' (Text), 'box' (Textfeld mit Umbruch/Rahmen).
    Text kann pro Zeichen fett, kursiv, hochgestellt und tiefgestellt sein.
    """

    def __init__(self, parent, title, mode="add", text="", size=12.0, font_spec=None,
                 bold=False, italic=False, color="#000000", allow_delete=False, box=None, segs=None,
                 missing_fn=None, preview=None):
        super().__init__(parent)
        self.preview = preview              # (werte) -> Hinweis; zeigt die Änderung direkt auf der Seite
        self.missing_fn = missing_fn        # (font_spec, text) -> fehlende Zeichen (prüft der PDF-Dienst)
        self.setWindowTitle(title)
        self.setMinimumWidth(600)
        self.deleted = False
        self.mode = mode
        box = box or {}
        lay = QVBoxLayout(self)

        # Formatierungsleiste
        bar = QHBoxLayout()
        self.bold = self._fmt_button(theme.tr_letter("F"), "Fett (Strg+B)", "Ctrl+B", lambda: self._toggle("bold"))
        self.bold.setStyleSheet("font-weight:bold;")
        self.italic = self._fmt_button(theme.tr_letter("K"), "Kursiv (Strg+I)", "Ctrl+I", lambda: self._toggle("italic"))
        self.italic.setStyleSheet("font-style:italic;")
        self.sup = self._fmt_button("xʸ", "Hochgestellt – beliebiger Text (Strg+Shift+↑)\n"
                                          "Text markieren + Knopf, oder Knopf + weiterschreiben",
                                    "Ctrl+Shift+Up", lambda: self._toggle("sup"))
        self.sub = self._fmt_button("xₙ", "Tiefgestellt – beliebiger Text (Strg+Shift+↓)\n"
                                          "Text markieren + Knopf, oder Knopf + weiterschreiben",
                                    "Ctrl+Shift+Down", lambda: self._toggle("sub"))
        for b in (self.bold, self.italic, self.sup, self.sub):
            bar.addWidget(b)
        self.quick = QCheckBox("Schnelleingabe mit ^ und _")
        self.quick.setToolTip("Direkt im Text tippen:\n"
                              "  x^y   x^12   e^-x   →  hochgestellt bis zum Leerzeichen\n"
                              "  a_n   a_i2         →  tiefgestellt bis zum Leerzeichen\n"
                              "  x^{a + b}   a_{n+1}  →  bis zur Klammer } (auch mit Leerzeichen)\n"
                              "  ^^ bzw. __         →  das Zeichen selbst\n"
                              "Gilt auch beim Einfügen von Text wie x^{2} oder a_{ij}.")
        _qs = QSettings("Timo", "PDF Editor")
        self.quick.setChecked(_qs.value("quick_scripts", "true") == "true")
        RichEdit.quick = self.quick.isChecked()

        def _quick_changed(v):
            RichEdit.quick = v
            if _qs.value("quick_scripts", "true") != ("true" if v else "false"):
                _qs.setValue("quick_scripts", "true" if v else "false")
            self.edit.setFocus()
        self.quick.toggled.connect(_quick_changed)
        bar.addStretch()
        bar.addWidget(self.quick)
        lay.addLayout(bar)

        self.edit = RichEdit()
        self.edit.setMinimumHeight(140 if mode != "edit" else 120)
        self.edit.setPlaceholderText("Beliebiger Text – alle Sprachen und Sonderzeichen möglich "
                                     "(z. B. € ✓ → 中文 العربية Ελληνικά 😀).\nHoch-/Tiefstellen beliebig: x^y  x^{n+1}  "
                                     "a_n  a_{i,j}  e^-x  (Leerzeichen beendet)")
        if segs:
            segs_to_document(self.edit, segs, None)
        elif text:
            segs_to_document(self.edit, [[text, bold, italic, 0]], None)
        self.edit.currentCharFormatChanged.connect(self._sync_buttons)
        lay.addWidget(self.edit)

        form = QFormLayout()
        lay.addLayout(form)
        self.font = FontPicker()
        self.font.set_spec(font_spec)
        form.addRow("Schrift:", self.font)

        row = QHBoxLayout()
        self.size = QDoubleSpinBox()
        self.size.setRange(2, 400)
        self.size.setDecimals(1)
        self.size.setValue(round(size, 1))
        self.size.setSuffix(" pt")
        self.color = ColorButton(color)
        for w in (self.size, QLabel("  Farbe:"), self.color):
            row.addWidget(w)
        row.addStretch()
        form.addRow("Grösse:", row)

        self.align = QComboBox()
        self.align.addItems(["Links", "Zentriert", "Rechts"])
        self.align.setCurrentIndex(box.get("align", 0))
        form.addRow("Ausrichtung:", self.align)

        if mode == "box":
            row2 = QHBoxLayout()
            self.border = ColorButton(box.get("border", "#444444"), allow_none=True)
            self.border_w = QDoubleSpinBox()
            self.border_w.setRange(0.25, 10)
            self.border_w.setSingleStep(0.25)
            self.border_w.setValue(box.get("border_width", 1.0))
            self.border_w.setSuffix(" pt")
            self.fill = ColorButton(box.get("fill"), allow_none=True)
            for w in (QLabel("Rahmen:"), self.border, self.border_w, QLabel("   Hintergrund:"), self.fill):
                row2.addWidget(w)
            row2.addStretch()
            form.addRow("Feld:", row2)
            self.autofit = QCheckBox("Schrift automatisch verkleinern, wenn der Text nicht ins Feld passt")
            self.autofit.setChecked(box.get("autofit", True))
            form.addRow("", self.autofit)

        info = QLabel("Danach mit der Maus: Klick = auswählen, ziehen = verschieben, Rand/Ecke = breiter/länger, "
                      "Doppelklick = wieder bearbeiten, Entf = löschen.")
        info.setWordWrap(True)
        info.setStyleSheet("color:gray;")
        lay.addWidget(info)
        if preview is not None:              # niedriger: die Seite mit der Vorschau soll sichtbar bleiben
            info.hide()
            self.edit.setMinimumHeight(60)
        self.warn = QLabel()
        self.warn.setTextFormat(Qt.PlainText)          # zeigt Zeichen aus dem Text des Benutzers
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color:#d93025;")
        lay.addWidget(self.warn)

        self.note = QLabel()                                   # Hinweis zur Vorschau (Ersatzschrift, …)
        self.note.setTextFormat(Qt.PlainText)
        self.note.setWordWrap(True)
        self.note.setVisible(preview is not None)
        lay.addWidget(self.note)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Übernehmen")
        buttons.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        if allow_delete:
            b = buttons.addButton("Text löschen", QDialogButtonBox.DestructiveRole)
            b.clicked.connect(self._delete)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        self._check_timer = QTimer(self)
        self._check_timer.setSingleShot(True)
        self._check_timer.timeout.connect(self._update)
        for sig in (self.font.currentIndexChanged, self.font.editTextChanged, self.edit.textChanged):
            sig.connect(lambda *_: self._check_timer.start(250))
        if preview is not None:
            self._preview_timer = QTimer(self)
            self._preview_timer.setSingleShot(True)
            self._preview_timer.timeout.connect(lambda: self.note.setText(self.preview(self.values())))
            for sig in (self.font.currentIndexChanged, self.font.editTextChanged, self.edit.textChanged,
                        self.size.valueChanged, self.align.currentIndexChanged):
                sig.connect(lambda *_: self._preview_timer.start(350))
            self.finished.connect(lambda *_: self._preview_timer.stop())
        self._update()
        self.edit.setFocus()

    def _fmt_button(self, text, tip, key, slot):
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setCheckable(True)
        b.setMinimumWidth(34)
        b.clicked.connect(slot)
        a = QAction(self)
        a.setShortcut(QKeySequence(key))
        a.triggered.connect(lambda: (b.toggle(), slot()))
        self.addAction(a)
        return b

    def _toggle(self, what):
        f = QTextCharFormat()
        if what == "bold":
            f.setFontWeight(QFont.Bold if self.bold.isChecked() else QFont.Normal)
        elif what == "italic":
            f.setFontItalic(self.italic.isChecked())
        elif what == "sup":
            self.sub.setChecked(False)
            f.setVerticalAlignment(QTextCharFormat.AlignSuperScript if self.sup.isChecked()
                                   else QTextCharFormat.AlignNormal)
        elif what == "sub":
            self.sup.setChecked(False)
            f.setVerticalAlignment(QTextCharFormat.AlignSubScript if self.sub.isChecked()
                                   else QTextCharFormat.AlignNormal)
        self.edit.mergeCurrentCharFormat(f)
        self.edit.setFocus()

    def _sync_buttons(self, f):
        self.bold.setChecked(f.fontWeight() >= QFont.DemiBold)
        self.italic.setChecked(f.fontItalic())
        self.sup.setChecked(f.verticalAlignment() == QTextCharFormat.AlignSuperScript)
        self.sub.setChecked(f.verticalAlignment() == QTextCharFormat.AlignSubScript)

    def segs(self):
        return document_to_segs(self.edit.document())

    def text(self):
        return fonts.segs_text(self.segs())

    def font_spec(self):
        return dict(self.font.current_data())

    def _update(self, *_):
        t = self.text()
        msg = ""
        if len(t) > te_max_text():
            msg = "Der Text ist zu lang (höchstens %d Zeichen)." % te_max_text()
        elif self.missing_fn is not None and t.strip():
            miss = self.missing_fn(self.font_spec(), t)
            if miss:
                msg = "Diese Zeichen kann keine installierte Schrift darstellen: " + " ".join(miss[:20])
        self.warn.setText(msg)

    def _delete(self):
        self.deleted = True
        self.accept()

    def accept(self):
        if not self.deleted and len(self.text()) > te_max_text():
            return
        super().accept()

    def values(self):
        segs = [] if self.deleted else self.segs()
        v = dict(segs=segs, text=fonts.segs_text(segs), size=self.size.value(), font=self.font_spec(),
                 color=self.color.pdf_color() or (0, 0, 0), color_hex=self.color.color(),
                 align=self.align.currentIndex())
        if self.mode == "box":
            v.update(border=self.border.pdf_color(), border_hex=self.border.color(),
                     border_width=self.border_w.value(), fill=self.fill.pdf_color(),
                     fill_hex=self.fill.color(), autofit=self.autofit.isChecked())
        return v


# Schnellwahl für den Formel-Dialog: (Beschriftung, einzufügender Text, Tooltip) – aus formula.py übernommen
FORMULA_PALETTE = [
    ("xʸ", "^{}", "Hochzahl – beliebig: x^y, x^{n+1}, e^{-x}"),
    ("xₙ", "_{}", "Tiefzahl – beliebig: a_n, a_{ij}, x_{i+1}"),
    ("xₙʸ", "_{}^{}", "Tief- und Hochzahl: x_i^2, x_{n}^{k}"),
    ("a⁄b", "\\frac{a}{b}", "Bruch"), ("√", "\\sqrt{x}", "Wurzel"), ("ⁿ√", "\\sqrt[n]{x}", "n-te Wurzel"),
    ("∑", "\\sum_{i=1}^{n} ", "Summe"), ("∫", "\\int_{a}^{b} ", "Integral"), ("∏", "\\prod_{i=1}^{n} ", "Produkt"),
    ("lim", "\\lim_{x \\to \\infty} ", "Grenzwert"), ("±", "\\pm ", "plus/minus"), ("×", "\\times ", "mal"),
    ("·", "\\cdot ", "Malpunkt"), ("÷", "\\div ", "geteilt"), ("≤", "\\le ", "kleiner gleich"),
    ("≥", "\\ge ", "grösser gleich"), ("≠", "\\neq ", "ungleich"), ("≈", "\\approx ", "ungefähr"),
    ("∞", "\\infty ", "unendlich"), ("→", "\\to ", "Pfeil"), ("⇒", "\\Rightarrow ", "folgt"),
    ("∈", "\\in ", "Element von"), ("∂", "\\partial ", "partielle Ableitung"), ("∇", "\\nabla ", "Nabla"),
    ("°", "\\degree ", "Grad"), ("α", "\\alpha ", "alpha"), ("β", "\\beta ", "beta"), ("γ", "\\gamma ", "gamma"),
    ("δ", "\\delta ", "delta"), ("ε", "\\varepsilon ", "epsilon"), ("θ", "\\theta ", "theta"),
    ("λ", "\\lambda ", "lambda"), ("μ", "\\mu ", "mu"), ("π", "\\pi ", "pi"), ("σ", "\\sigma ", "sigma"),
    ("φ", "\\varphi ", "phi"), ("ω", "\\omega ", "omega"), ("Δ", "\\Delta ", "Delta"), ("Σ", "\\Sigma ", "Sigma"),
    ("Ω", "\\Omega ", "Omega"), ("Text", "\\text{ }", "normaler Text in der Formel"),
    ("▦", "\\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}", "Matrix / Vektor (auch bmatrix, vmatrix, cases)"),
    ("x̂", "\\hat{x}", "Dach (auch \\bar, \\vec, \\tilde, \\dot)"), ("𝐱", "\\mathbf{x}", "fett"),
]


class FormulaDialog(QDialog):
    """Formel eingeben (LaTeX-ähnlich) mit Symbolpalette und Live-Vorschau (gesetzt im PDF-Dienst)."""

    def __init__(self, parent, tex="", size=16.0, font_spec=None, color="#000000", render_fn=None):
        super().__init__(parent)
        self.render_fn = render_fn          # (tex, spec, size, color) -> (QImage|None, fehlertext)
        self.setWindowTitle("Formel")
        self.setMinimumWidth(680)
        lay = QVBoxLayout(self)
        grid = QGridLayout()
        grid.setSpacing(3)
        for k, (label, ins, tip) in enumerate(FORMULA_PALETTE):
            b = QToolButton()
            b.setText(label)
            b.setToolTip("%s\n%s" % (tip, ins.strip()))
            b.setMinimumWidth(38)
            b.clicked.connect(lambda _=False, t=ins: self._insert(t))
            grid.addWidget(b, k // 14, k % 14)
        lay.addLayout(grid)
        self.edit = QPlainTextEdit(tex)
        self.edit.setPlaceholderText("Beispiel:  s = \\frac{4.08 - 2.24}{4.08} \\approx 0.45     oder     "
                                     "\\mu_1 = (3, 0)     oder     a^2 + b^2 = c^2")
        self.edit.setMaximumHeight(90)
        f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        self.edit.setFont(f)
        lay.addWidget(self.edit)
        help_ = QLabel("Hochzahl  x^y  x^{n+1}   ·   Tiefzahl  a_n  a_{ij}   ·   Bruch  \\frac{a}{b}   ·   "
                       "Wurzel  \\sqrt{x}   ·   Klammern  \\left( … \\right)   ·   Text  \\text{…}   ·   "
                       "neue Zeile  \\\\   ·   Abstand  \\,  \\quad  (Leerzeichen setzt die Formel selbst)")
        help_.setWordWrap(True)
        help_.setStyleSheet("color:gray;")
        lay.addWidget(help_)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(130)
        self.preview.setStyleSheet("background:white; border:1px solid #bbb; border-radius:4px;")
        lay.addWidget(self.preview)
        self.err = QLabel()
        self.err.setTextFormat(Qt.PlainText)           # Fehlermeldung des PDF-Dienstes: nie als Rich Text
        self.err.setStyleSheet("color:#d93025;")
        self.err.setWordWrap(True)
        lay.addWidget(self.err)
        form = QFormLayout()
        row = QHBoxLayout()
        self.font = FontPicker()
        self.font.set_spec(font_spec or {"family": "serif"})
        self.size = QDoubleSpinBox()
        self.size.setRange(4, 200)
        self.size.setValue(size)
        self.size.setSuffix(" pt")
        self.color = ColorButton(color)
        for w in (self.font, self.size, QLabel("Farbe:"), self.color):
            row.addWidget(w)
        form.addRow("Schrift:", row)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Einfügen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        self.ok_btn = bb.button(QDialogButtonBox.Ok)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render_preview)
        self.edit.textChanged.connect(lambda: self.timer.start(150))
        self.size.valueChanged.connect(lambda *_: self.timer.start(150))
        self.font.currentIndexChanged.connect(lambda *_: self.timer.start(150))
        self.render_preview()
        self.edit.setFocus()

    def _insert(self, t):
        c = self.edit.textCursor()
        sel = c.selectedText()
        if sel and "{" in t:      # markierten Text in die erste Klammer setzen
            i = t.index("{")
            j = t.index("}", i)
            t = t[:i + 1] + sel + t[j:]
        c.insertText(t)
        k = t.find("{}")
        if k >= 0:              # Cursor in die leere Klammer setzen, z. B. x^{|}
            c.movePosition(c.MoveOperation.Left, n=len(t) - k - 1)
            self.edit.setTextCursor(c)
        self.edit.setFocus()

    def tex(self):
        return self.edit.toPlainText().strip()

    def render_preview(self):
        tex = self.tex()
        if not tex:
            self.preview.setText("Vorschau erscheint hier")
            self.err.setText("")
            self.ok_btn.setEnabled(False)
            return
        if self.render_fn is None:
            self.preview.setText("(keine Vorschau)")
            self.ok_btn.setEnabled(True)
            return
        img, error = self.render_fn(tex, self.font.current_data(), self.size.value(),
                                    self.color.pdf_color() or (0, 0, 0))
        if img is None:
            self.err.setText(error or "Die Formel kann nicht gesetzt werden.")
            self.ok_btn.setEnabled(False)
            return
        pm = QPixmap.fromImage(img)
        if pm.width() > 640 or pm.height() > 300:
            pm = pm.scaled(640, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.preview.setPixmap(pm)
        self.err.setText("")
        self.ok_btn.setEnabled(True)

    def values(self):
        return dict(tex=self.tex(), font=self.font.current_data(), size=self.size.value(),
                    color=self.color.pdf_color() or (0, 0, 0), color_hex=self.color.color())


class NoteDialog(QDialog):
    def __init__(self, parent, text="", allow_delete=False, title="Notiz"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumSize(420, 260)
        self.deleted = False
        lay = QVBoxLayout(self)
        self.edit = QPlainTextEdit(text)
        self.edit.setPlaceholderText("Kommentar eingeben…")
        lay.addWidget(self.edit)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Speichern")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        if allow_delete:
            bb.addButton("Notiz löschen", QDialogButtonBox.DestructiveRole).clicked.connect(self._delete)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.edit.setFocus()

    def _delete(self):
        self.deleted = True
        self.accept()

    def text(self):
        return self.edit.toPlainText()


# --------------------------------------------------------------------------
# Unterschrift
# --------------------------------------------------------------------------
class SignatureCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(560, 200)
        self.strokes = []
        self.pen_color = QColor("#0a2a8a")
        self.pen_width = 2.6
        self.image = None           # geladenes Bild statt Zeichnung
        self.setCursor(Qt.CrossCursor)

    def clear(self):
        self.strokes, self.image = [], None
        self.update()

    def mousePressEvent(self, e):
        self.image = None
        self.strokes.append([e.position()])
        self.update()

    def mouseMoveEvent(self, e):
        if self.strokes and e.buttons() & Qt.LeftButton:
            self.strokes[-1].append(e.position())
            self.update()

    def _paint_strokes(self, p, scale=1.0, offset=QPointF(0, 0)):
        pen = QPen(self.pen_color, self.pen_width * scale, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        for s in self.strokes:
            if len(s) == 1:
                p.drawPoint((s[0] - offset) * scale)
                continue
            path = QPainterPath((s[0] - offset) * scale)
            for pt in s[1:]:
                path.lineTo((pt - offset) * scale)
            p.drawPath(path)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        p.setPen(QPen(QColor("#c8ccd2"), 1, Qt.DashLine))
        y = int(self.height() * 0.75)
        p.drawLine(20, y, self.width() - 20, y)
        p.setPen(QColor("#9aa0a6"))
        p.drawText(22, y + 18, "Hier unterschreiben (mit Maus, Stift oder Touch)")
        if self.image is not None:
            img = self.image.scaled(self.width() - 20, self.height() - 20, Qt.KeepAspectRatio,
                                    Qt.SmoothTransformation)
            p.drawImage((self.width() - img.width()) // 2, (self.height() - img.height()) // 2, img)
        else:
            self._paint_strokes(p)
        p.end()

    def is_empty(self):
        return self.image is None and not self.strokes

    def to_png(self):
        if self.image is not None:
            return png_bytes(self.image)
        pts = [pt for s in self.strokes for pt in s]
        xs, ys = [p.x() for p in pts], [p.y() for p in pts]
        m = self.pen_width * 2
        r = QRectF(min(xs) - m, min(ys) - m, max(xs) - min(xs) + 2 * m, max(ys) - min(ys) + 2 * m)
        scale = 4.0
        img = QImage(int(r.width() * scale) + 1, int(r.height() * scale) + 1, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        self._paint_strokes(p, scale, r.topLeft())
        p.end()
        return png_bytes(img)


class SignatureDialog(QDialog):
    def __init__(self, parent, load_fn=None):
        super().__init__(parent)
        self.load_fn = load_fn              # (pfad) -> QImage aus Bildpunkten des PDF-Dienstes
        self.setWindowTitle("Unterschrift")
        self.result_png = None
        lay = QVBoxLayout(self)
        self.saved = sec.load_signature()          # entschlüsselt, nur im Speicher
        if self.saved:
            row = QHBoxLayout()
            prev = QLabel()
            pm = QPixmap()
            pm.loadFromData(self.saved)
            prev.setPixmap(pm.scaled(240, 70, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            prev.setStyleSheet("background:white; border:1px solid #ccc; padding:4px;")
            use = QPushButton("Gespeicherte Unterschrift verwenden")
            use.setDefault(True)
            use.clicked.connect(self._use_saved)
            row.addWidget(prev)
            row.addWidget(use)
            row.addStretch()
            lay.addLayout(row)
            lay.addWidget(QLabel("…oder neu unterschreiben:"))
        self.canvas = SignatureCanvas()
        lay.addWidget(self.canvas)
        row = QHBoxLayout()
        clr = QPushButton("Löschen")
        clr.clicked.connect(self.canvas.clear)
        load = QPushButton("Bild laden…")
        load.clicked.connect(self._load)
        self.col = QComboBox()
        self.col.addItems(["Blau", "Schwarz"])
        self.col.currentIndexChanged.connect(self._color)
        self.remember = QCheckBox("Für später speichern (verschlüsselt)")
        self.remember.setChecked(False)
        store = sec.signature_storage()
        if store == "linux-secret-service":          # ab 2.1.0
            self.remember.setText("Für später speichern (im Schlüsselbund)")
            self.remember.setToolTip("Wird im Schlüsselbund deines Benutzerkontos gespeichert (KWallet, "
                                     "GNOME-Schlüsselbund …) und kann unter Datei → Datenschutz gelöscht werden.")
        elif store is None:
            self.remember.setEnabled(False)
            self.remember.setToolTip("Nicht verfügbar: Unter Linux braucht das Speichern einen Schlüsselbund "
                                     "(Secret Service) und das Programm «secret-tool» (Paket libsecret-tools bzw. "
                                     "libsecret). Ohne Schlüsselbund wird nichts gespeichert.")
        else:
            self.remember.setToolTip("Wird verschlüsselt nur für dein Windows-Konto gespeichert "
                                     "und kann unter Datei → Datenschutz gelöscht werden.")
        for w in (clr, load, QLabel("Farbe:"), self.col, self.remember):
            row.addWidget(w)
        row.addStretch()
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Platzieren")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _color(self, i):
        self.canvas.pen_color = QColor("#0a2a8a" if i == 0 else "#111111")
        self.canvas.update()

    def _load(self):
        path, _ = QFileDialog.getOpenFileName(self, "Unterschrift als Bild", "",
                                              "Bilder (*.png *.jpg *.jpeg *.bmp *.gif)")
        if path and self.load_fn is not None:
            try:
                img = self.load_fn(path)
            except sec.SecurityError as ex:
                QMessageBox.warning(self, "Unterschrift", str(ex).replace("<", "‹").replace(">", "›"))
                return
            if img is not None and not img.isNull():
                self.canvas.strokes = []
                self.canvas.image = img
                self.canvas.update()

    def _use_saved(self):
        self.result_png = self.saved
        self.accept()

    def _ok(self):
        if self.canvas.is_empty():
            QMessageBox.information(self, "Unterschrift", "Bitte zuerst unterschreiben oder ein Bild laden.")
            return
        self.result_png = self.canvas.to_png()
        if self.remember.isChecked():
            try:
                ok = sec.save_signature(self.result_png)
            except OSError:
                ok = False
            if not ok:
                QMessageBox.information(self, "Unterschrift", "Die Unterschrift konnte nicht verschlüsselt "
                                        "gespeichert werden und wird deshalb nicht gespeichert."
                                        + ("\n\nUnter Linux: Ist der Schlüsselbund gesperrt oder nicht "
                                           "vorhanden? (KWallet, GNOME-Schlüsselbund)"
                                           if sys.platform.startswith("linux") else ""))
        self.accept()


# --------------------------------------------------------------------------
# Stempel
# --------------------------------------------------------------------------
STAMPS = [("GENEHMIGT", "#2e7d32"), ("GEPRÜFT", "#2e7d32"), ("ERLEDIGT", "#2e7d32"),
          ("BEZAHLT", "#2e7d32"), ("ABGELEHNT", "#c62828"), ("VERTRAULICH", "#c62828"),
          ("DRINGEND", "#c62828"), ("ENTWURF", "#1a4fd6"), ("KOPIE", "#1a4fd6"),
          ("ZUR INFO", "#1a4fd6")]


def make_stamp_png(text, color_hex, with_date=True, author=""):
    """Rendert einen Stempel (Rahmen + Text + Datum) als PNG."""
    color = QColor(color_hex)
    f1 = QFont("Arial", 64)
    f1.setBold(True)
    f2 = QFont("Arial", 26)
    from PySide6.QtGui import QFontMetrics
    m1, m2 = QFontMetrics(f1), QFontMetrics(f2)
    sub = ""
    if with_date:
        sub = datetime.date.today().strftime("%d.%m.%Y") + (" · " + author if author else "")
    w = max(m1.horizontalAdvance(text), m2.horizontalAdvance(sub) if sub else 0) + 70
    h = m1.height() + (m2.height() + 6 if sub else 0) + 40
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    fill = QColor(color)
    fill.setAlpha(18)
    p.setBrush(fill)
    p.setPen(QPen(color, 7))
    p.drawRoundedRect(QRectF(5, 5, w - 10, h - 10), 16, 16)
    p.setPen(color)
    p.setFont(f1)
    p.drawText(QRectF(0, 18, w, m1.height()), Qt.AlignHCenter | Qt.AlignVCenter, text)
    if sub:
        p.setFont(f2)
        p.drawText(QRectF(0, 18 + m1.height(), w, m2.height() + 6), Qt.AlignHCenter | Qt.AlignVCenter, sub)
    p.end()
    return png_bytes(img), w / h


# --------------------------------------------------------------------------
# Wasserzeichen / Seitenzahlen / Passwort / Formularfeld
# --------------------------------------------------------------------------
def _pages_choice(parent_layout, form, has_selection):
    grp = QButtonGroup(form)
    r_all = QRadioButton("Alle Seiten")
    r_cur = QRadioButton("Aktuelle / ausgewählte Seite(n)")
    r_all.setChecked(True)
    grp.addButton(r_all, 0)
    grp.addButton(r_cur, 1)
    box = QHBoxLayout()
    box.addWidget(r_all)
    box.addWidget(r_cur)
    box.addStretch()
    form.addRow("Seiten:", box)
    return grp


class WatermarkDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Wasserzeichen hinzufügen")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        lay.addLayout(form)
        self.text = QLineEdit(theme.tr("VERTRAULICH"))
        form.addRow("Text:", self.text)
        self.font = FontPicker()
        self.font.set_spec({"family": "sans"})
        form.addRow("Schrift:", self.font)
        row = QHBoxLayout()
        self.size = QSpinBox()
        self.size.setRange(8, 300)
        self.size.setValue(72)
        self.size.setSuffix(" pt")
        self.color = ColorButton("#d32f2f")
        self.opacity = QSpinBox()
        self.opacity.setRange(5, 100)
        self.opacity.setValue(25)
        self.opacity.setSuffix(" % Deckkraft")
        self.angle = QSpinBox()
        self.angle.setRange(-90, 90)
        self.angle.setValue(45)
        self.angle.setSuffix(" °")
        for w in (self.size, self.color, self.opacity, QLabel("Winkel:"), self.angle):
            row.addWidget(w)
        row.addStretch()
        form.addRow("Aussehen:", row)
        self.behind = QCheckBox("Hinter dem Seiteninhalt (Text bleibt gut lesbar)")
        self.behind.setChecked(False)
        form.addRow("", self.behind)
        self.pages = _pages_choice(lay, form, True)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Hinzufügen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self):
        return dict(text=self.text.text(), font=self.font.current_data(), size=self.size.value(),
                    color=self.color.pdf_color() or (1, 0, 0), opacity=self.opacity.value() / 100,
                    angle=self.angle.value(), behind=self.behind.isChecked(),
                    all_pages=self.pages.checkedId() == 0)


class PageNumberDialog(QDialog):
    POSITIONS = ["Unten mittig", "Unten rechts", "Unten links", "Oben mittig", "Oben rechts", "Oben links"]

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Seitenzahlen / Kopf- und Fusszeile")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        lay.addLayout(form)
        self.fmt = QLineEdit(theme.tr("Seite {n} von {total}"))
        self.fmt.setToolTip("{n} = Seitenzahl, {total} = Gesamtzahl, {datum} = heutiges Datum, "
                            "{datei} = Dateiname")
        form.addRow("Text:", self.fmt)
        form.addRow("", QLabel("Platzhalter: {n}  {total}  {datum}  {datei}"))
        self.pos = QComboBox()
        self.pos.addItems(self.POSITIONS)
        form.addRow("Position:", self.pos)
        row = QHBoxLayout()
        self.size = QDoubleSpinBox()
        self.size.setRange(5, 40)
        self.size.setValue(9)
        self.size.setSuffix(" pt")
        self.color = ColorButton("#444444")
        self.margin = QSpinBox()
        self.margin.setRange(5, 150)
        self.margin.setValue(28)
        self.margin.setSuffix(" pt Rand")
        for w in (self.size, self.color, self.margin):
            row.addWidget(w)
        row.addStretch()
        form.addRow("Aussehen:", row)
        row2 = QHBoxLayout()
        self.start = QSpinBox()
        self.start.setRange(0, 99999)
        self.start.setValue(1)
        self.skip_first = QCheckBox("Erste Seite auslassen (z. B. Deckblatt)")
        row2.addWidget(QLabel("Beginnen mit:"))
        row2.addWidget(self.start)
        row2.addWidget(self.skip_first)
        row2.addStretch()
        form.addRow("Zählung:", row2)
        self.pages = _pages_choice(lay, form, True)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Hinzufügen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self):
        return dict(fmt=self.fmt.text(), pos=self.pos.currentIndex(), size=self.size.value(),
                    color=self.color.pdf_color() or (0, 0, 0), margin=self.margin.value(),
                    start=self.start.value(), skip_first=self.skip_first.isChecked(),
                    all_pages=self.pages.checkedId() == 0)


class PasswordDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Mit Passwort schützen")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        lay.addLayout(form)
        self.pw1 = QLineEdit()
        self.pw1.setEchoMode(QLineEdit.Password)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        form.addRow("Passwort zum Öffnen:", self.pw1)
        form.addRow("Wiederholen:", self.pw2)
        self.owner = QLineEdit()
        self.owner.setEchoMode(QLineEdit.Password)
        self.owner.setPlaceholderText("optional – nötig, damit Einschränkungen wirken")
        form.addRow("Berechtigungs-Passwort:", self.owner)
        self.p_print = QCheckBox("Drucken erlauben")
        self.p_print.setChecked(True)
        self.p_copy = QCheckBox("Text kopieren erlauben")
        self.p_copy.setChecked(True)
        self.p_edit = QCheckBox("Bearbeiten und Kommentieren erlauben")
        self.p_edit.setChecked(True)
        for cb in (self.p_print, self.p_copy, self.p_edit):
            form.addRow("", cb)
        form.addRow("", QLabel("Verschlüsselung: AES-256. Das Passwort kann nicht wiederhergestellt werden!"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Geschützte Kopie speichern…")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        if not self.pw1.text() and not self.owner.text():
            QMessageBox.warning(self, self.windowTitle(), "Bitte ein Passwort eingeben.")
            return
        if self.pw1.text() != self.pw2.text():
            QMessageBox.warning(self, self.windowTitle(), "Die Passwörter stimmen nicht überein.")
            return
        self.accept()

    def values(self):
        return dict(user=self.pw1.text(), owner=self.owner.text() or self.pw1.text(),
                    allow_print=self.p_print.isChecked(), allow_copy=self.p_copy.isChecked(),
                    allow_edit=self.p_edit.isChecked())


class FormFieldDialog(QDialog):
    TYPES = ["Textfeld", "Mehrzeiliges Textfeld", "Kontrollkästchen", "Auswahlliste (Dropdown)"]

    def __init__(self, parent, default_name):
        super().__init__(parent)
        self.setWindowTitle("Formularfeld hinzufügen")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        lay.addLayout(form)
        self.kind = QComboBox()
        self.kind.addItems(self.TYPES)
        form.addRow("Typ:", self.kind)
        self.name = QLineEdit(default_name)
        form.addRow("Feldname:", self.name)
        self.value = QLineEdit()
        self.value.setPlaceholderText("optional")
        form.addRow("Vorgabewert:", self.value)
        self.choices = QLineEdit()
        self.choices.setPlaceholderText("Optionen mit ; trennen, z. B. Ja;Nein;Vielleicht")
        form.addRow("Optionen:", self.choices)
        self.size = QSpinBox()
        self.size.setRange(0, 72)
        self.size.setValue(0)
        self.size.setSpecialValueText("automatisch")
        form.addRow("Schriftgrösse:", self.size)
        self.kind.currentIndexChanged.connect(self._upd)
        self._upd()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Hinzufügen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _upd(self, *_):
        k = self.kind.currentIndex()
        self.choices.setEnabled(k == 3)
        self.value.setEnabled(k != 2)

    def values(self):
        return dict(kind=self.kind.currentIndex(), name=self.name.text().strip() or "Feld",
                    value=self.value.text(), size=self.size.value(),
                    choices=[c.strip() for c in self.choices.text().split(";") if c.strip()])


# --------------------------------------------------------------------------
# Datenschutz: gespeicherte Daten anzeigen und löschen
# --------------------------------------------------------------------------
class PrivacyDialog(QDialog):
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Datenschutz & gespeicherte Daten")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        intro = QLabel("Der PDF Editor arbeitet vollständig offline: Er sendet keine Daten, hat keine "
                       "Telemetrie und prüft nicht automatisch auf Updates.\n\n"
                       "Lokal gespeichert wird nur Folgendes:")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        lay.addLayout(form)
        rec = settings.value("recent") or []
        if isinstance(rec, str):
            rec = [rec]
        self.lbl_recent = QLabel("%d Einträge" % len(rec))
        b1 = QPushButton("Verlauf löschen")
        b1.clicked.connect(self._clear_recent)
        row = QHBoxLayout()
        row.addWidget(self.lbl_recent)
        row.addStretch()
        row.addWidget(b1)
        form.addRow("Zuletzt geöffnete Dateien:", row)
        self.remember_recent = QCheckBox("Verlauf führen")
        self.remember_recent.setChecked(settings.value("remember_recent", "true") == "true")
        self.remember_recent.toggled.connect(
            lambda v: settings.setValue("remember_recent", "true" if v else "false"))
        form.addRow("", self.remember_recent)
        has_sig = sec.has_saved_signature()          # ab 2.1.0: unter Linux im Schlüsselbund
        self.lbl_sig = QLabel(("gespeichert (Schlüsselbund)" if sys.platform.startswith("linux")
                               else "gespeichert (verschlüsselt)") if has_sig else "keine")
        b2 = QPushButton("Unterschrift löschen")
        b2.setEnabled(has_sig)
        b2.clicked.connect(self._clear_sig)
        self.b_sig = b2
        row = QHBoxLayout()
        row.addWidget(self.lbl_sig)
        row.addStretch()
        row.addWidget(b2)
        form.addRow("Unterschrift:", row)
        b3 = QPushButton("Alles löschen und zurücksetzen")
        b3.clicked.connect(self._clear_all)
        form.addRow("Einstellungen:", QLabel("Design, Farben, Linienstärke"))
        if sys.platform == "win32":
            where = QLabel("Speicherorte:\n• Einstellungen: Registry HKEY_CURRENT_USER\\Software\\Timo\\PDF Editor\n"
                           "• Dateien: %s" % (sec.app_data_dir() or "-"))
        else:                                        # ab 2.1.0: Linux
            where = QLabel("Speicherorte:\n• Einstellungen: %s\n• Dateien: %s\n• Unterschrift: Schlüsselbund "
                           "(Secret Service), sofern verfügbar" % (settings.fileName() or "-",
                                                                     sec.app_data_dir() or "-"))
        where.setWordWrap(True)
        where.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(where)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Schliessen")
        bb.addButton(b3, QDialogButtonBox.DestructiveRole)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.cleared_all = False

    def _clear_recent(self):
        self.settings.setValue("recent", [])
        self.lbl_recent.setText("0 Einträge")

    def _clear_sig(self):
        sec.delete_signature()
        self.lbl_sig.setText("keine")
        self.b_sig.setEnabled(False)

    def _clear_all(self):
        if QMessageBox.question(self, self.windowTitle(),
                                "Verlauf, gespeicherte Unterschrift und alle Einstellungen löschen?") \
                != QMessageBox.Yes:
            return
        sec.delete_signature()
        sec.delete_app_data_files()
        self.settings.clear()
        self.settings.sync()
        self.cleared_all = True
        self.accept()


# --------------------------------------------------------------------------
# Tastenkürzel (grössenveränderbar, mit Suche – passt auf jeden Bildschirm)
# --------------------------------------------------------------------------
class ShortcutsDialog(QDialog):
    """Alle Befehle mit ihren Tastenkürzeln: ansehen, suchen und ändern (Klick auf die Taste oder Enter)."""
    MODIFIERS = (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr, Qt.Key_CapsLock,
                 Qt.Key_NumLock, Qt.Key_ScrollLock)

    def __init__(self, parent, fixed=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem
        self.setWindowTitle("Tastenkürzel")
        self.setSizeGripEnabled(True)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.capture = None                                     # ID des Befehls, dessen Taste gerade erfasst wird
        commands = keymap.COMMANDS if fixed is None else []
        fixed = keymap.FIXED if fixed is None else fixed
        lay = QVBoxLayout(self)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("🔍 Suchen, z. B. «Seite» oder «Strg+S»…")
        self.filter.setClearButtonEnabled(True)
        lay.addWidget(self.filter)
        self.table = QTableWidget(len(commands) + len(fixed), 3)
        self.table.setHorizontalHeaderLabels([theme.tr(x) for x in ("Bereich", "Taste", "Funktion")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setTabKeyNavigation(False)                   # Tab verlässt die Tabelle
        self.table.setWordWrap(True)
        rows = [(cid, area, "", label) for cid, area, label, _ in commands]
        rows += [(None, area, keymap.fix(theme.tr(key)), text) for area, key, text in fixed]
        for i, (cid, area, key, text) in enumerate(rows):
            for j, val in enumerate((theme.tr(area), key, theme.tr(text))):
                it = QTableWidgetItem(val)
                if j == 0:
                    it.setData(Qt.UserRole, cid)
                if j == 1:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                if cid is None:
                    it.setFlags(Qt.NoItemFlags)                 # feste Bedienung: grau, nicht anklickbar
                self.table.setItem(i, j, it)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        lay.addWidget(self.table)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        self.message.hide()
        lay.addWidget(self.message)
        bottom = QHBoxLayout()
        self.reset_button = QPushButton("Auf Standard zurücksetzen")
        self.reset_button.clicked.connect(lambda _=False: self.reset_all())
        self.reset_button.setVisible(bool(commands))
        close = QPushButton("Schliessen")
        close.clicked.connect(self.reject)
        for btn in (self.reset_button, close):
            btn.setAutoDefault(False)
        bottom.addWidget(self.reset_button)
        bottom.addStretch(1)
        bottom.addWidget(close)
        lay.addLayout(bottom)
        self.filter.textChanged.connect(self._filter)
        self.table.cellClicked.connect(lambda row, col: self.start_capture(row) if col == 1 else None)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.installEventFilter(self)
        self.refresh()
        # Grösse an den Bildschirm anpassen (höchstens 80 % der verfügbaren Fläche)
        scr = (parent.screen() if parent is not None else None) or self.screen()
        avail = scr.availableGeometry() if scr is not None else None
        w, h = 640, 620
        if avail is not None:
            w, h = min(w, int(avail.width() * 0.8)), min(h, int(avail.height() * 0.8))
        self.resize(w, h)
        self.setMinimumSize(320, 240)
        self.filter.setFocus()

    # ---------- Anzeige ----------
    def command_at(self, row):
        it = self.table.item(row, 0)
        return it.data(Qt.UserRole) if it else None

    def row_of(self, cid):
        return next(i for i in range(self.table.rowCount()) if self.command_at(i) == cid)

    def refresh(self):
        colors = getattr(self.parent(), "colors", None) or {}
        for i in range(self.table.rowCount()):
            cid = self.command_at(i)
            if cid is None:
                continue
            it = self.table.item(i, 1)
            changed = keymap.current(cid) != keymap.DEFAULTS[cid]
            if cid == self.capture:
                it.setText(theme.tr("Tasten drücken…"))
            else:
                it.setText(keymap.text(cid) or theme.tr("nicht belegt"))
            default = keymap.display(keymap.DEFAULTS[cid]) or theme.tr("nicht belegt")
            it.setToolTip(theme.tr("Standard: %s") % default if changed
                          else theme.tr("Klick oder Enter: neues Kürzel · Rücktaste: entfernen"))
            if changed and colors:                              # Akzentfarbe als Fläche: in jedem Design lesbar
                it.setBackground(QColor(colors["accent"]))
                it.setForeground(QColor(colors["accent_text"]))
            else:
                it.setData(Qt.BackgroundRole, None)
                it.setData(Qt.ForegroundRole, None)

    def _say(self, text):
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _filter(self, text):
        t = text.strip().lower()
        for i in range(self.table.rowCount()):
            row = " ".join(self.table.item(i, j).text().lower() for j in range(3))
            self.table.setRowHidden(i, bool(t) and t not in row)

    # ---------- Taste erfassen ----------
    def start_capture(self, row):
        cid = self.command_at(row)
        if cid is None:
            return
        self.stop_capture()
        self.capture = cid
        self._say(theme.tr("Neue Tastenkombination drücken. Esc = abbrechen, Rücktaste = Kürzel entfernen."))
        self.table.selectRow(row)
        self.table.setFocus()
        self.table.grabKeyboard()
        self.refresh()

    def stop_capture(self):
        if self.capture is None:
            return
        self.capture = None
        self.table.releaseKeyboard()
        self._say("")
        self.refresh()

    def eventFilter(self, obj, e):
        t = e.type()
        if self.capture is not None:
            if t == QEvent.ShortcutOverride:                    # während der Aufnahme löst nichts einen Befehl aus
                e.accept()
                return True
            if t == QEvent.KeyPress:
                self._pressed(e)
                return True
            if t == QEvent.FocusOut:
                self.stop_capture()
        elif t == QEvent.KeyPress and e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.start_capture(self.table.currentRow())
            return True
        return super().eventFilter(obj, e)

    def _pressed(self, e):
        key, mods = e.key(), e.modifiers() & ~Qt.KeypadModifier
        if key in self.MODIFIERS or key in (0, Qt.Key_unknown):
            return                                              # Strg, Shift, Alt allein zählen nicht
        if mods == Qt.NoModifier and key == Qt.Key_Escape:
            return self.stop_capture()
        cid = self.capture
        if mods == Qt.NoModifier and key == Qt.Key_Backspace:
            self.stop_capture()
            return self.assign(cid, "")
        if mods & Qt.ShiftModifier and 0x20 < key < 0x100 and not chr(key).isalnum():
            mods ^= Qt.ShiftModifier                # Sonderzeichen: Shift gehört zum Tippen (CH: Strg+Plus = Strg+Shift+1)
        seq = QKeySequence(QKeyCombination(mods, Qt.Key(key))).toString(QKeySequence.PortableText)
        if mods & Qt.GroupSwitchModifier:
            seq = "Ctrl+Alt+" + seq
        reason = keymap.rejection(seq, self._alt_menu()) if keymap.normal(seq) else "Diese Taste ist nicht möglich."
        if reason:
            self._say(theme.tr(reason))                         # Aufnahme läuft weiter
            return
        self.stop_capture()
        self.assign(cid, keymap.normal(seq))

    def _alt_menu(self):
        bar = self.parent().menuBar() if hasattr(self.parent(), "menuBar") else None
        found = [re.search(r"&(\w)", theme.tr(a.text())) for a in (bar.actions() if bar else [])]
        return {m.group(1).upper() for m in found if m}

    # ---------- Ändern und zurücksetzen ----------
    def ask(self, question, yes):
        box = QMessageBox(QMessageBox.Question, theme.tr("Tastenkürzel"), question, parent=self)
        ok = box.addButton(theme.tr(yes), QMessageBox.AcceptRole)
        box.setDefaultButton(box.addButton(theme.tr("Abbrechen"), QMessageBox.RejectRole))
        box.exec()
        return box.clickedButton() is ok

    def assign(self, cid, seq):
        mapping = {c: keymap.current(c) for c in keymap.IDS}
        other = keymap.owner(mapping, seq, but=cid)
        if other:
            question = theme.tr("%s gehört schon zu «%s».") % (keymap.display(seq), theme.tr(keymap.LABELS[other]))
            if not self.ask(question, "Übernehmen"):
                return False
            mapping[other] = ""
        mapping[cid] = seq
        self.parent().set_shortcuts(mapping)
        self.refresh()
        return True

    def reset_one(self, cid):
        return self.assign(cid, keymap.DEFAULTS[cid])

    def reset_all(self):
        if not self.ask(theme.tr("Alle Tastenkürzel auf den Standard zurücksetzen?"), "Zurücksetzen"):
            return
        self.parent().set_shortcuts(dict(keymap.DEFAULTS))
        self.refresh()

    def _context_menu(self, pos):
        row = self.table.rowAt(pos.y())
        cid = self.command_at(row) if row >= 0 else None
        if cid is None:
            return
        self.table.selectRow(row)
        m = QMenu(self)
        a = m.addAction(theme.tr("Auf Standard zurücksetzen"))
        a.setEnabled(keymap.current(cid) != keymap.DEFAULTS[cid])
        a.triggered.connect(lambda _=False: self.reset_one(cid))
        m.exec(self.table.viewport().mapToGlobal(pos))


# --------------------------------------------------------------------------
# Dokument bereinigen (versteckte Daten und aktive Inhalte)
# --------------------------------------------------------------------------
class SanitizeDialog(QDialog):
    """Auswahl, was vor der Weitergabe entfernt werden soll. options() -> dict für security.sanitize()."""
    ITEMS = [("metadata", "Dokumenteigenschaften und XMP-Metadaten",
              "Titel, Autor, Stichwörter, Programm, Erstellungsdaten …"),
             ("javascript", "JavaScript und automatische Aktionen",
              "Aktionen beim Öffnen, Programmstart, Formular-Übermittlung, Sprünge in andere Dateien"),
             ("embedded", "Eingebettete Dateien und Dateianhänge",
              "Angehängte Dateien werden vom PDF Editor nie geöffnet; ihr Inhalt kann nicht geprüft werden"),
             ("thumbnails", "Vorschaubilder", "Gespeicherte Miniaturansichten der Seiten (können alten Inhalt zeigen)"),
             ("links", "Alle Links", "Webadressen und Sprünge – nur wählen, wenn Links nicht gebraucht werden"),
             ("hidden_text", "Unsichtbarer Text",
              "z. B. Texterkennung (OCR) bei gescannten Seiten – danach ist der Scan nicht mehr durchsuchbar")]

    def __init__(self, parent, intro="", defaults=None, found=None):
        super().__init__(parent)
        self.setWindowTitle("Dokument bereinigen")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        if intro:
            lb = QLabel(intro)
            lb.setTextFormat(Qt.PlainText)
            lb.setWordWrap(True)
            lay.addWidget(lb)
        if found:
            fl = QLabel(theme.tr("Gefunden: ") + ", ".join("%s (%d)" % (theme.tr_report(k), n) for k, n in sorted(found.items())))
            fl.setTextFormat(Qt.PlainText)             # Bezeichnungen aus der Prüfung im PDF-Dienst
            fl.setWordWrap(True)
            fl.setStyleSheet("color:#b06000;")
            lay.addWidget(fl)
        d = dict(sec.SANITIZE_DEFAULTS, **(defaults or {}))
        self.boxes = {}
        for key, title, hint in self.ITEMS:
            cb = QCheckBox(title)
            cb.setChecked(bool(d.get(key)))
            cb.setToolTip(hint)
            lay.addWidget(cb)
            h = QLabel("      " + hint)
            h.setWordWrap(True)
            h.setStyleSheet("color:gray;")
            lay.addWidget(h)
            self.boxes[key] = cb
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Bereinigen")
        bb.button(QDialogButtonBox.Cancel).setText("Nicht bereinigen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def options(self):
        return {k: cb.isChecked() for k, cb in self.boxes.items()}


class SettingsDialog(QDialog):
    """Einstellungen (ab 2.2): Design der Oberfläche wählen. Ergebnis: .design und .mode."""

    def __init__(self, parent, designs, current, mode, language="de"):
        super().__init__(parent)
        self.setWindowTitle("Einstellungen")
        self.language = language
        self.resize(500, 520)
        self.design, self.mode = current, mode
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("<b>Design der Oberfläche</b>"))
        self.list = QListWidget()
        self.list.setObjectName("suggest")
        self.list.setItemDelegate(theme.SuggestDelegate(self.list, two_line=True))
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for key, label, tip in designs:
            it = QListWidgetItem(label + chr(10) + tip)
            it.setData(Qt.UserRole, key)
            it.setData(Qt.UserRole + 1, theme.tr(label))
            it.setData(Qt.UserRole + 2, theme.tr(tip))
            self.list.addItem(it)
            if key == current:
                self.list.setCurrentItem(it)
        self.list.currentItemChanged.connect(lambda *_: self._changed())
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("Farbmodus:"))
        self.mode_box = QComboBox()
        for key, label in (("system", "Wie Windows (automatisch)"), ("light", "Hell"), ("dark", "Dunkel")):
            self.mode_box.addItem(label, key)
        self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(mode)))
        row.addWidget(self.mode_box, 1)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Sprache / Language:"))
        self.lang_box = QComboBox()
        for key, label in (("de", "Deutsch"), ("en", "English")):
            self.lang_box.addItem(label, key)
        self.lang_box.setCurrentIndex(max(0, self.lang_box.findData(language)))
        row2.addWidget(self.lang_box, 1)
        lay.addLayout(row2)
        self.keys_button = QPushButton("Tastenkürzel…")
        self.keys_button.setAutoDefault(False)
        self.keys_button.clicked.connect(lambda: self.parent().show_shortcuts())
        lay.addWidget(self.keys_button, 0, Qt.AlignLeft)
        self.note = QLabel("")
        self.note.setStyleSheet("color:gray;")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._changed()

    def _key(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else self.design

    def _changed(self):
        self.note.setText("")

    def _accept(self):
        self.design = self._key()
        self.mode = self.mode_box.currentData()
        self.language = self.lang_box.currentData()
        self.accept()
