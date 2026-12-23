# -*- coding: utf-8 -*-
"""Helles und dunkles Design mit festen Farben (gut lesbar in beiden Modi)."""
from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

LIGHT = dict(
    bg="#f3f4f6", panel="#ffffff", text="#1f2328", muted="#5f6368", border="#cfd4da",
    hover="#e3e7ec", checked_bg="#d2e3fc", checked_border="#1a73e8", checked_text="#0b57d0",
    input_bg="#ffffff", view_bg="#525659", sel_bg="#c2d7f7", sidebar="#e8eaed",
    disabled="#a0a4a8", accent="#1a73e8", accent_text="#ffffff", tooltip_bg="#ffffe1",
    tooltip_text="#1f2328", pill_bg="#1f2328", pill_text="#ffffff", pill_active="#1a73e8",
    pill_active_text="#ffffff", radius="6px", pill_radius="6px",
)
DARK = dict(
    bg="#1f2023", panel="#2a2b2e", text="#e8eaed", muted="#a8adb3", border="#45484d",
    hover="#36383c", checked_bg="#24446e", checked_border="#8ab4f8", checked_text="#e1ecff",
    input_bg="#2f3034", view_bg="#141517", sel_bg="#2c4c7a", sidebar="#26272a",
    disabled="#6b6f75", accent="#8ab4f8", accent_text="#0b1a33", tooltip_bg="#3a3c40",
    tooltip_text="#e8eaed", pill_bg="#2a2b2e", pill_text="#e8eaed", pill_active="#8ab4f8",
    pill_active_text="#0b1a33", radius="6px", pill_radius="6px",
)

# Ab 2.2: wählbare Oberflächen-Designs (Einstellungen). «classic» = bisherige Oberfläche (Hell/Dunkel/System);
# jedes Design gibt es hell und dunkel (Farbmodus: Wie Windows / Hell / Dunkel).
DESIGNS = [
    ("classic", "Klassisch (bisherige Oberfläche)", "Zwei Werkzeugleisten oben, Seitenleiste links."),
    ("ribbon", "Büro-Leiste mit Reitern", "Reiter Lesen · Bearbeiten · Kommentieren · Seiten · Schützen, grosse Knöpfe."),
    ("sidebar", "Werkzeugleiste links + Eigenschaften", "Senkrechte Werkzeugleiste und rechts ein Eigenschaften-Bereich."),
    ("palette", "Kompakt mit Befehlssuche", "Kompakte Leiste mit Tastenbuchstaben, Befehlssuche mit Strg+K."),
    ("lime", "Pillen – Limette", "Runde, schwebende Leisten in Limette; Betriebsarten unten."),
    ("pink", "Pillen – Rosa", "Runde, schwebende Leisten in Rosa und Lila."),
]
DESIGN_KEYS = tuple(d[0] for d in DESIGNS)
PILL_DESIGNS = ("lime", "pink")
# Farbfamilien der Pillen-Designs (je hell und dunkel; Hell/Dunkel/System wählt die Einstellung)
PILL_COLORS = {
    "lime": dict(
        bg="#dfe6ee", panel="#ffffff", text="#10151c", muted="#566273", border="#c4cfdb",
        hover="#eef2f6", checked_bg="#c6f24e", checked_border="#10151c", checked_text="#10151c",
        input_bg="#ffffff", view_bg="#dfe6ee", sel_bg="#d9f58f", sidebar="#ffffff",
        disabled="#8492a3", accent="#c6f24e", accent_text="#10151c", tooltip_bg="#10151c",
        tooltip_text="#ffffff", pill_bg="#10151c", pill_text="#ffffff", pill_active="#c6f24e",
        pill_active_text="#10151c", radius="14px", pill_radius="22px", is_dark=False),
    "lime_dark": dict(
        bg="#161a21", panel="#262c36", text="#e6ebf2", muted="#98a3b3", border="#3a4656",
        hover="#303845", checked_bg="#c6f24e", checked_border="#e6ebf2", checked_text="#10151c",
        input_bg="#262c36", view_bg="#161a21", sel_bg="#4b5a1f", sidebar="#262c36",
        disabled="#6b7788", accent="#c6f24e", accent_text="#10151c", tooltip_bg="#e6ebf2",
        tooltip_text="#10151c", pill_bg="#e6ebf2", pill_text="#262c36", pill_active="#c6f24e",
        pill_active_text="#10151c", radius="14px", pill_radius="22px", is_dark=True),
    "pink": dict(
        bg="#f3e8ff", panel="#ffffff", text="#2a1f3d", muted="#6b5a85", border="#dcc3f0",
        hover="#f3e8fb", checked_bg="#ffb3d9", checked_border="#2a1f3d", checked_text="#2a1f3d",
        input_bg="#ffffff", view_bg="#f3e8ff", sel_bg="#ffc9e4", sidebar="#ffffff",
        disabled="#b3a2c4", accent="#ffb3d9", accent_text="#2a1f3d", tooltip_bg="#2a1f3d",
        tooltip_text="#ffffff", pill_bg="#2a1f3d", pill_text="#ffffff", pill_active="#ffb3d9",
        pill_active_text="#2a1f3d", radius="14px", pill_radius="22px", is_dark=False),
    "pink_dark": dict(
        bg="#1f1730", panel="#2e2342", text="#f3e8ff", muted="#b9a6d3", border="#43365c",
        hover="#3a2d52", checked_bg="#ffb3d9", checked_border="#f3e8ff", checked_text="#2a1f3d",
        input_bg="#2e2342", view_bg="#1f1730", sel_bg="#6b2f55", sidebar="#2e2342",
        disabled="#7a6a96", accent="#ffb3d9", accent_text="#2a1f3d", tooltip_bg="#f3e8ff",
        tooltip_text="#2a1f3d", pill_bg="#f3e8ff", pill_text="#2a1f3d", pill_active="#ffb3d9",
        pill_active_text="#2a1f3d", radius="14px", pill_radius="22px", is_dark=True),
}

_STYLE = Template("""
QWidget { color: $text; }
QMainWindow, QDialog, QStatusBar { background: $bg; }
QMenuBar { background: $bg; color: $text; }
QMenuBar::item { background: transparent; padding: 4px 9px; }
QMenuBar::item:selected { background: $hover; border-radius: 4px; }
QMenu { background: $panel; color: $text; border: 1px solid $border; padding: 4px; }
QMenu::item { padding: 5px 22px 5px 22px; border-radius: 4px; }
QMenu::item:selected { background: $checked_bg; color: $checked_text; }
QMenu::item:disabled { color: $disabled; }
QMenu::separator { height: 1px; background: $border; margin: 4px 6px; }
QToolBar { background: $bg; border: none; border-bottom: 1px solid $border; spacing: 3px; padding: 3px 6px; }
QToolBar::separator { background: $border; width: 1px; margin: 4px 4px; }
QToolButton { padding: 4px 6px; border-radius: 5px; border: 1px solid transparent; color: $text;
    background: transparent; }
QToolButton:hover { background: $hover; border-color: $border; }
QToolButton:pressed { background: $checked_bg; }
QToolButton:checked { background: $checked_bg; border-color: $checked_border; color: $checked_text;
    font-weight: 600; }
QToolButton:disabled { color: $disabled; }
QToolButton::menu-indicator { subcontrol-position: right center; right: 2px; }
QToolButton[popupMode="1"] { padding-right: 18px; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {
    padding: 3px 6px; border: 1px solid $border; border-radius: 5px;
    background: $input_bg; color: $text; selection-background-color: $accent;
    selection-color: $accent_text; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {
    border-color: $accent; }
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled { color: $disabled; }
QComboBox QAbstractItemView { background: $panel; color: $text; border: 1px solid $border;
    selection-background-color: $checked_bg; selection-color: $checked_text; }
QPushButton { padding: 5px 14px; border-radius: 5px; border: 1px solid $border;
    background: $panel; color: $text; }
QPushButton:hover { background: $hover; }
QPushButton:default { border-color: $accent; }
QPushButton:disabled { color: $disabled; }
QCheckBox, QRadioButton, QLabel, QGroupBox { color: $text; background: transparent; }
QCheckBox::indicator, QRadioButton::indicator { width: 14px; height: 14px;
    border: 1.5px solid $muted; background: $input_bg; }
QCheckBox::indicator { border-radius: 3px; }
QRadioButton::indicator { border-radius: 8px; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent;
    image: url(CHECKMARK); }
QRadioButton::indicator:checked { background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
    stop:0 $accent_text, stop:0.35 $accent_text, stop:0.45 $accent, stop:1 $accent); border-color: $accent; }
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled { border-color: $disabled; background: $bg; }
QCheckBox:disabled, QRadioButton:disabled { color: $disabled; }
QGroupBox { border: 1px solid $border; border-radius: 6px; margin-top: 10px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
QTabWidget::pane { border: none; background: $sidebar; }
QTabBar::tab { background: $bg; color: $muted; padding: 6px 7px; border: 1px solid $border;
    border-bottom: none; border-top-left-radius: 5px; border-top-right-radius: 5px; }
QTabBar::tab:selected { background: $sidebar; color: $text; font-weight: 600; }
QListWidget, QTreeWidget { background: $sidebar; color: $text; border: none;
    border-right: 1px solid $border; }
QListWidget::item, QTreeWidget::item { border-radius: 4px; padding: 3px; }
QListWidget::item:hover, QTreeWidget::item:hover { background: $hover; }
QListWidget::item:selected, QListWidget::item:selected:!active,
QTreeWidget::item:selected, QTreeWidget::item:selected:!active {
    background: $sel_bg; color: $text; border: 1px solid $checked_border; }
QToolButton#sideStrip { background: $bg; color: $muted; border: none; border-right: 1px solid $border; border-radius: 0; }
QToolButton#sideStrip:hover { background: $hover; color: $text; }
QHeaderView::section { background: $bg; color: $text; border: none; padding: 4px; }
QToolTip { background: $tooltip_bg; color: $tooltip_text; border: 1px solid $border; padding: 4px; }
QScrollBar:vertical { background: $bg; width: 12px; margin: 0; }
QScrollBar:horizontal { background: $bg; height: 12px; margin: 0; }
QScrollBar::handle { background: $border; border-radius: 5px; min-height: 24px; min-width: 24px; }
QScrollBar::handle:hover { background: $muted; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QStatusBar QLabel { color: $muted; }
QTabWidget QToolBar { border-bottom: 1px solid $border; padding: 2px; spacing: 1px; }
QTabWidget QToolBar QToolButton { padding: 3px 5px; }
QFrame#ribbonTop { background: $panel; border-bottom: 1px solid $border; }
QFrame#ribbonBar { background: $bg; border-bottom: 1px solid $border; }
QToolButton#tabBtn { border: none; border-bottom: 3px solid transparent; border-radius: 0; padding: 14px 18px;
    font-size: 15px; font-weight: 600; color: $muted; }
QToolButton#tabBtn:hover { background: transparent; color: $text; }
QToolButton#tabBtn:checked { border-bottom-color: $accent; color: $accent; background: transparent; }
QToolButton#iconBtn { padding: 0; min-width: 40px; max-width: 40px; min-height: 40px; max-height: 40px;
    border-radius: 6px; }
QToolButton#bigBtn { padding: 8px 6px; min-width: 104px; min-height: 52px; border-radius: 8px; }
QToolButton#bigBtn:checked { background: $checked_bg; color: $checked_text; font-weight: 600; border-color: transparent; }
QToolButton#railBtn { padding: 4px 0; min-width: 76px; max-width: 76px; min-height: 46px; border-radius: 8px;
    font-size: 12px; }
QToolButton#railBtn:checked { background: $checked_bg; color: $checked_text; border-color: transparent; }
QToolButton#keyBtn { padding: 0; min-width: 46px; max-width: 46px; min-height: 40px; max-height: 40px;
    border-radius: 6px; }
QToolButton#keyBtn:checked { background: $checked_bg; color: $checked_text; border-color: transparent; }
QToolButton::menu-button { border: none; width: 12px; }
QFrame#rail { background: $panel; border-right: 1px solid $border; }
QFrame#propsPanel { background: $panel; border-left: 1px solid $border; }
QLabel#propsTitle { font-size: 16px; font-weight: 700; }
QLabel#propsHint, QLabel#muted { color: $muted; }
QPushButton#primary, QToolButton#primary { background: $accent; color: $accent_text; border: none;
    border-radius: $radius; padding: 8px 18px; font-weight: 600; }
QPushButton#primary:hover, QToolButton#primary:hover { border: 1px solid $text; }
QPushButton#primary:disabled, QToolButton#primary:disabled { background: $hover; color: $disabled; }
QFrame#paletteTop { background: $panel; border-bottom: 1px solid $border; }
QPushButton#cmdBtn { text-align: left; padding: 0 12px; color: $text;
    border-radius: 6px; background: $input_bg; border: 1px solid $muted; }
QFrame#cmdPopup { background: $panel; border: 1px solid $border; border-radius: 10px; }
QFrame#cmdPopup QLineEdit { padding: 0 10px; min-height: 32px; font-size: 13px; border-radius: 6px; }
QFrame#cmdPopup QListWidget { background: transparent; border: none; }
QFrame#cmdPopup QListWidget::item { padding: 8px 10px; border-radius: 6px; border: none; }
QFrame#cmdPopup QListWidget::item:selected { background: $checked_bg; color: $checked_text; border: none; }
QFrame#pillTop, QFrame#pillBottom { background: transparent; border: none; }
QFrame#lightPill { background: $panel; border-radius: $pill_radius; border: none; }
QFrame#lightPill QLabel { background: transparent; }
QFrame#lightPill QLineEdit, QFrame#lightPill QSpinBox { border: none; background: transparent; }
QFrame#lightPill QToolButton { border-radius: 16px; padding: 8px 14px; font-weight: 500; }
QFrame#lightPill QToolButton#iconBtn { padding: 0; }
QFrame#lightPill QToolButton:checked { background: $checked_bg; border-color: $checked_border;
    color: $checked_text; }
QFrame#pill { background: $pill_bg; border-radius: $pill_radius; border: none; }
QFrame#pill QToolButton { color: $pill_text; border: none; border-radius: 26px; padding: 8px 12px;
    background: transparent; font-size: 12px; }
QFrame#pill QToolButton:hover { background: transparent; border: none; }
QFrame#pill QToolButton:checked { background: $pill_active; color: $pill_active_text; font-weight: 700; }
QToolButton#pillSave { background: $pill_bg; color: $pill_text; border: none; border-radius: 26px;
    padding: 0 24px; min-height: 52px; font-weight: 600; }
QToolButton#pillSave:disabled { background: $hover; color: $disabled; }
QLabel#dot { border-radius: 7px; background: $accent; border: 2px solid $text; }
QPushButton#pageTile { width: 76px; height: 104px; border: none; border-radius: 14px; background: $hover;
    font-size: 22px; font-weight: 700; color: $text; padding: 0; }
QPushButton#pageTile[current="true"] { background: $accent; color: $accent_text; border: 3px solid $text; }
QPushButton#pageAdd { border: 2px dashed $muted; border-radius: 14px; background: transparent; font-size: 22px;
    color: $text; padding: 0; }
""")


def system_is_dark(app):
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return app.palette().color(QPalette.Window).lightness() < 128


def _palette(c):
    p = QPalette()
    roles = {
        QPalette.Window: c["bg"], QPalette.WindowText: c["text"], QPalette.Base: c["input_bg"],
        QPalette.AlternateBase: c["panel"], QPalette.Text: c["text"], QPalette.Button: c["panel"],
        QPalette.ButtonText: c["text"], QPalette.Highlight: c["accent"],
        QPalette.HighlightedText: c["accent_text"], QPalette.ToolTipBase: c["tooltip_bg"],
        QPalette.ToolTipText: c["tooltip_text"], QPalette.PlaceholderText: c["muted"],
        QPalette.Link: c["accent"], QPalette.BrightText: "#ff6b6b",
        QPalette.Light: c["panel"], QPalette.Midlight: c["hover"], QPalette.Mid: c["border"],
        QPalette.Dark: c["border"], QPalette.Shadow: "#000000",
    }
    for role, col in roles.items():
        p.setColor(QPalette.All, role, QColor(col))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(c["disabled"]))
    return p


def _checkmark_file(color):
    """Schreibt ein Häkchen-PNG in den Programmdaten-Ordner (Stylesheets brauchen eine Datei).
    Ab 2.0 PNG statt SVG: so braucht das Programm Qt SVG (Qt6Svg, qsvg) nicht mehr – weniger Parser im
    Programm. Gezeichnet mit QPainter, gelesen mit dem in Qt Gui eingebauten PNG-Leser.
    Ordner: %APPDATA%\\Timo\\PDF Editor – wird beim Deinstallieren mit entfernt."""
    import os
    import tempfile
    from PySide6.QtCore import QPointF, QStandardPaths, Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
    folder = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation) or tempfile.gettempdir()
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        folder = tempfile.gettempdir()
    path = os.path.join(folder, "check_%s.png" % color.strip("#"))
    if not os.path.isfile(path):
        img = QImage(28, 28, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(color), 4.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        path_ = QPainterPath(QPointF(6, 14.6))
        path_.lineTo(QPointF(11.6, 20))
        path_.lineTo(QPointF(22, 8.4))
        p.drawPath(path_)
        p.end()
        img.save(path, "PNG")
    return path.replace("\\", "/")


def apply_theme(app, mode, design="classic"):
    """mode: 'system' | 'light' | 'dark'; design: Schlüssel aus DESIGNS. Gibt das Farbschema (dict) zurück."""
    dark = system_is_dark(app) if mode == "system" else mode == "dark"
    if design in PILL_DESIGNS:
        colors = dict(PILL_COLORS[design + ("_dark" if dark else "")])
    else:
        colors = dict(DARK if dark else LIGHT)
        colors["is_dark"] = dark
    app.setPalette(_palette(colors))
    css = _STYLE.substitute({k: v for k, v in colors.items() if isinstance(v, str)})
    app.setStyleSheet(css.replace("CHECKMARK", _checkmark_file(colors["accent_text"])))
    return colors


# Programm-Logo (ab 2.2), 128 x 128 PNG, eingebettet: kein zusätzliches Paketfile nötig.
# Gelesen wird es mit dem in Qt Gui eingebauten PNG-Leser (keine Bildformat-Plugins).
APP_LOGO_PNG_B64 = (
    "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"
    "/h8apO9g7ALH/AAAAABJRU5ErkJggg=="
)


# --------------------------------------------------------------------------
# Strichsymbole der Designs (ab 2.2). Die Pfade stammen aus den Design-Vorlagen (24 x 24, Strichstärke 1.8,
# runde Enden). Gezeichnet mit QPainter – kein SVG-Leser im Programm (Qt SVG bleibt ausgeschlossen).
# --------------------------------------------------------------------------
ICONS = {
    "open": "M3 6h6l2 2h10v11H3z",
    "save": "M5 4h12l3 3v13H4V4zM8 4v5h7V4M8 20v-6h8v6",
    "undo": "M4 9h10a5 5 0 0 1 0 10H9M8 5L4 9l4 4",
    "redo": "M20 9H10a5 5 0 0 0 0 10h5M16 5l4 4-4 4",
    "print": "M7 9V4h10v5M7 17H4V9h16v8h-3M7 14h10v6H7z",
    "search": "M11 4a7 7 0 1 0 0 14a7 7 0 0 0 0-14M16 16l5 5",
    "view": "M8 12V5.5a1.5 1.5 0 0 1 3 0V11V4a1.5 1.5 0 0 1 3 0v7V5.5a1.5 1.5 0 0 1 3 0V14a7 7 0 0 1-7 7c-3 0-4.5-1.5-6-4.5L3 13a1.5 1.5 0 0 1 2.6-1.2L8 14.5",
    "select": "M9 4h2a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H9M15 4h-2a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h2",
    "edit": "M4 20l1-5L16 4l4 4L9 19zM13.5 6.5l4 4",
    "addtext": "M5 7V5h14v2M12 5v14M9 19h6",
    "textbox": "M3 6h18v12H3zM7 10h10M7 14h6",
    "formula": "M18 7V5H6l6 7-6 7h12v-2",
    "image": "M4 5h16v14H4zM4 16l5-5 4 4 3-2 4 4M15 9h.01",
    "eraser": "M8 20l-5-5L13 5l7 7-8 8zM8 10l7 7M8 20h12",
    "highlight": "M9 14l-3 3v3h4l2-2M9 14l7-10 5 4-9 10zM3 21h18",
    "note": "M4 5h16v11H10l-4 4v-4H4zM8 9h8M8 12h5",
    "ink": "M3 17c3-9 6-9 6-4s3 5 5 0 3-5 7-3",
    "shapes": "M4 4h10v10H4zM15 9.5a5.5 5.5 0 1 1-5.5 5.5",
    "stamp": "M9 4h6v4l-1 5h5v4H5v-4h5L9 8zM5 21h14",
    "plus": "M12 5v14M5 12h14",
    "minus": "M5 12h14",
    "rotate": "M19 12a7 7 0 1 1-2-5l2 2M19 4v5h-5",
    "redact": "M3 8h18v8H3zM6 8v8M9 8v8M12 8v8M15 8v8M18 8v8",
    "lock": "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3",
    "sign": "M3 18c4-12 8-14 8-9s-5 8-3 8 4-5 5-3 1 2 7 0M3 21h18",
}


def _svg_numbers(s):
    import re
    return [float(x) for x in re.findall(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", s)]


def _arc(path, x0, y0, rx, ry, phi, fa, fs, x, y):
    """SVG-Bogen (Endpunkt-Form) als Bézierkurven an einen QPainterPath anhängen."""
    import math
    if rx == 0 or ry == 0 or (x0 == x and y0 == y):
        path.lineTo(x, y)
        return
    rx, ry, ph = abs(rx), abs(ry), math.radians(phi)
    c, s = math.cos(ph), math.sin(ph)
    dx, dy = (x0 - x) / 2, (y0 - y) / 2
    x1, y1 = c * dx + s * dy, -s * dx + c * dy
    lam = x1 * x1 / (rx * rx) + y1 * y1 / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
    den = rx * rx * y1 * y1 + ry * ry * x1 * x1
    co = math.sqrt(max(0.0, num / den)) * (-1 if fa == fs else 1)
    cx1, cy1 = co * rx * y1 / ry, -co * ry * x1 / rx
    cx, cy = c * cx1 - s * cy1 + (x0 + x) / 2, s * cx1 + c * cy1 + (y0 + y) / 2

    def ang(ux, uy, vx, vy):
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a
    t1 = ang(1, 0, (x1 - cx1) / rx, (y1 - cy1) / ry)
    dt = ang((x1 - cx1) / rx, (y1 - cy1) / ry, (-x1 - cx1) / rx, (-y1 - cy1) / ry)
    if not fs and dt > 0:
        dt -= 2 * math.pi
    elif fs and dt < 0:
        dt += 2 * math.pi
    n = max(1, int(math.ceil(abs(dt) / (math.pi / 2))))
    d = dt / n
    k = 4 / 3 * math.tan(d / 4)
    for i in range(n):
        a1, a2 = t1 + i * d, t1 + (i + 1) * d
        p1 = (math.cos(a1) - k * math.sin(a1), math.sin(a1) + k * math.cos(a1))
        p2 = (math.cos(a2) + k * math.sin(a2), math.sin(a2) - k * math.cos(a2))
        p3 = (math.cos(a2), math.sin(a2))

        def tr(p):
            return (c * rx * p[0] - s * ry * p[1] + cx, s * rx * p[0] + c * ry * p[1] + cy)
        path.cubicTo(*tr(p1), *tr(p2), *tr(p3))


def svg_path(d):
    """Wandelt einen SVG-Pfad (M L H V C A Z, auch klein) in einen QPainterPath."""
    import re
    from PySide6.QtGui import QPainterPath
    path = QPainterPath()
    x = y = sx = sy = 0.0
    for cmd, args in re.findall(r"([MmLlHhVvCcAaZz])([^MmLlHhVvCcAaZz]*)", d):
        rel = cmd.islower()
        c = cmd.upper()
        if c == "A":
            toks = re.findall(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?|[01]", args)
            nums = [float(v) for v in toks]
            for i in range(0, len(nums) - 6, 7):
                rx, ry, phi, fa, fs, ex, ey = nums[i:i + 7]
                if rel:
                    ex, ey = x + ex, y + ey
                _arc(path, x, y, rx, ry, phi, int(fa), int(fs), ex, ey)
                x, y = ex, ey
            continue
        v = _svg_numbers(args)
        if c == "Z":
            path.closeSubpath()
            x, y = sx, sy
        elif c == "M":
            for i in range(0, len(v) - 1, 2):
                x, y = (x + v[i], y + v[i + 1]) if rel else (v[i], v[i + 1])
                if i == 0:
                    path.moveTo(x, y)
                    sx, sy = x, y
                else:
                    path.lineTo(x, y)
        elif c == "L":
            for i in range(0, len(v) - 1, 2):
                x, y = (x + v[i], y + v[i + 1]) if rel else (v[i], v[i + 1])
                path.lineTo(x, y)
        elif c == "H":
            for a in v:
                x = x + a if rel else a
                path.lineTo(x, y)
        elif c == "V":
            for a in v:
                y = y + a if rel else a
                path.lineTo(x, y)
        elif c == "C":
            for i in range(0, len(v) - 5, 6):
                p = v[i:i + 6]
                if rel:
                    p = [p[0] + x, p[1] + y, p[2] + x, p[3] + y, p[4] + x, p[5] + y]
                path.cubicTo(*p)
                x, y = p[4], p[5]
    return path


def svg_icon(name, color, size=20, width=1.8):
    """Strichsymbol aus ICONS in der gewünschten Farbe (QIcon)."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QIcon, QPainter, QPen, QPixmap
    scale = 2                                                  # kräftiger bei hoher Auflösung
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size * scale / 24.0, size * scale / 24.0)
    p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(svg_path(ICONS[name]))
    p.end()
    pm.setDevicePixelRatio(scale)
    return QIcon(pm)
