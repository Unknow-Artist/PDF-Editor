# -*- coding: utf-8 -*-
"""Helles und dunkles Design mit festen Farben (gut lesbar in beiden Modi)."""
import re
from string import Template

from PySide6.QtCore import Qt
from PySide6.QtCore import QRect, QSize
from PySide6.QtGui import QColor, QFont, QPainter, QPalette
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

import titlebar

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
    ("classic", "Klassisch (bisherige Oberfläche)", "Die bisherige Oberfläche: Menü, Werkzeugleisten, Seitenleiste."),
    ("twobar", "Zwei Werkzeugleisten oben (Seitenleiste links)", "Zwei Werkzeugleisten oben, Seitenleiste links."),
    ("ribbon", "Büro-Leiste mit Reitern", "Reiter Lesen · Bearbeiten · Kommentieren · Seiten · Schützen, grosse Knöpfe."),
    ("sidebar", "Werkzeugleiste links + Eigenschaften", "Senkrechte Werkzeugleiste und rechts ein Eigenschaften-Bereich."),
    ("palette", "Kompakt mit Befehlssuche", "Kompakte Leiste mit Tastenbuchstaben, Befehlssuche mit Strg+K."),
    ("lime", "Pillen – Limette", "Runde, schwebende Leisten in Limette; Betriebsarten unten."),
    ("pink", "Pillen – Rosa", "Runde, schwebende Leisten in Rosa und Lila."),
]
DESIGN_KEYS = tuple(d[0] for d in DESIGNS)
# Gespeicherte Namen (Text, kein Index): Registry-Wert «oberflaeche»
DESIGN_NAMES = {"classic": "klassisch", "twobar": "zwei_werkzeugleisten", "ribbon": "buero",
                "sidebar": "werkzeugleiste_links", "palette": "kompakt", "lime": "limette", "pink": "rosa"}
_OLD_NAMES = {"bueroleiste": "ribbon", "werkzeugleiste": "sidebar"}       # frühere Schreibweisen


def design_from_setting(settings):
    """Zuletzt gespeicherte Oberfläche (Wert «oberflaeche»); älterer Wert «design» wird übernommen.
    Unbekannt oder fehlend -> klassisch."""
    by_name = {v: k for k, v in DESIGN_NAMES.items()}
    by_name.update(_OLD_NAMES)
    val = str(settings.value("oberflaeche", "") or "").strip().lower()
    if val in by_name:
        return by_name[val]
    old = str(settings.value("design", "") or "").strip()
    if old == "lime_dark":
        return "lime"
    return old if old in DESIGN_KEYS else "classic"
PILL_DESIGNS = ("lime", "pink")
PILL_H = 36                        # Höhe aller Pillen-Elemente der Kopfzeile (Limette, Rosa); Radius = PILL_H / 2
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
QToolButton#colorBtn { padding: 0 15px 0 5px; }
QToolButton#colorBtn::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; right: 5px; width: 8px; }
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
QLineEdit#topSearch, QSpinBox#topSpin, QFrame#cmdField { background: $input_bg; border: 1px solid $text;
    border-radius: 17px; }
QLineEdit#topSearch { padding: 0 14px; }
QSpinBox#topSpin { padding: 0; }
QSpinBox#topSpin::up-button, QSpinBox#topSpin::down-button { width: 0; height: 0; border: none; }
QLineEdit#topSearch:focus, QSpinBox#topSpin:focus { border-color: $accent; }
QFrame#cmdField QLineEdit { border: none; background: transparent; padding: 0; }
QFrame#cmdField QLabel { background: transparent; color: $muted; }
QFrame#lightPill QFrame#cmdField { border: none; background: transparent; }
QFrame#cmdResults { background: $hover; border: 1px solid $border; border-radius: 18px; }
QListWidget#suggest { background: transparent; border: none; }
QListWidget#suggest QScrollBar:vertical { width: 8px; background: transparent; }
QFrame#pillTop, QFrame#pillBottom { background: transparent; border: none; }
QFrame#lightPill { background: $panel; border-radius: $pill_radius; border: none; }
QFrame#lightPill QLabel { background: transparent; }
QFrame#lightPill[head="true"] { border-radius: $pill_r; border: 1px solid $pill_border; }
QFrame#lightPill[head="true"] QToolButton#iconBtn { min-width: $pill_h; max-width: $pill_h; min-height: $pill_h;
    max-height: $pill_h; border-radius: $pill_r; padding: 0; border: none; }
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
QToolButton#pillSave { background: $pill_bg; color: $pill_text; border: none; border-radius: $pill_r;
    padding: 0 24px; min-height: $pill_h; max-height: $pill_h; font-weight: 600; }
QToolButton#pillSave:disabled { background: $hover; color: $disabled; }
QLabel#dot { border-radius: 7px; background: $accent; border: 2px solid $text; }
QPushButton#pageTile { border: none; border-radius: 14px; background: $hover;
    font-size: 22px; font-weight: 700; color: $text; padding: 0; }
QPushButton#pageTile[picked="true"] { border: 2px solid $text; }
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


COLORS = {}


def _rel_lum(c):
    def ch(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c.redF()) + 0.7152 * ch(c.greenF()) + 0.0722 * ch(c.blueF())


def contrast_ratio(a, b):
    """Kontrastverhältnis nach WCAG (1 bis 21) zwischen zwei Farben (Name oder QColor)."""
    la, lb = _rel_lum(QColor(a)), _rel_lum(QColor(b))
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def readable_color(color, background, minimum=4.6):
    """Gibt «color» zurück, bei Bedarf heller (dunkler Untergrund) bzw. dunkler (heller Untergrund) gemacht, bis das
    Kontrastverhältnis zum Untergrund mindestens «minimum» beträgt (Sicherheitsabstand zu den geforderten 4,5:1).
    Der Farbton bleibt erhalten."""
    c = QColor(color)
    if contrast_ratio(c, background) >= minimum:
        return c.name()
    h, sat, l, _a = c.getHslF()
    to_light = _rel_lum(QColor(background)) < 0.4
    for _ in range(60):
        l = min(1.0, l + 0.02) if to_light else max(0.0, l - 0.02)
        c2 = QColor.fromHslF(max(h, 0.0), sat, l)
        if contrast_ratio(c2, background) >= minimum:
            return c2.name()
    return "#ffffff" if to_light else "#000000"


def apply_theme(app, mode, design="classic"):
    """mode: 'system' | 'light' | 'dark'; design: Schlüssel aus DESIGNS. Gibt das Farbschema (dict) zurück."""
    dark = system_is_dark(app) if mode == "system" else mode == "dark"
    if design in PILL_DESIGNS:
        colors = dict(PILL_COLORS[design + ("_dark" if dark else "")])
    else:
        colors = dict(DARK if dark else LIGHT)
        colors["is_dark"] = dark
    colors["pill_border"] = "transparent"              # Rahmen der Kopfzeilen-Pillen: nur ein heller Ton aus der Palette
    if design in PILL_DESIGNS and QColor(colors["border"]).lightnessF() >= 0.6:
        colors["pill_border"] = colors["border"]
    colors["pill_h"] = str(PILL_H) + "px"
    colors["pill_r"] = str(PILL_H // 2) + "px"
    app.setPalette(_palette(colors))
    css = _STYLE.substitute({k: v for k, v in colors.items() if isinstance(v, str)})
    app.setStyleSheet(css.replace("CHECKMARK", _checkmark_file(colors["accent_text"])))
    COLORS.clear()
    COLORS.update(colors)
    titlebar.update(app, colors)                       # Titelleiste (nur Windows 11)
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


# --------------------------------------------------------------------------
# Sprache (ab 2.3): Deutsch (Quelltext) oder Englisch (Übersetzungstabelle EN)
# --------------------------------------------------------------------------
LANGUAGES = (("de", "Deutsch"), ("en", "English"))
LANG = "de"
_CACHE = {}
_PATTERNS = None
_TOKEN = re.compile(r"%%|%[-+ #0-9.]*[sdifr]|\{[a-z]+\}")
_KEYNAMES = ((re.compile(r"\bStrg\b"), "Ctrl"), (re.compile(r"\bUmschalt\b"), "Shift"),
             (re.compile(r"\bEntf\b"), "Del"), (re.compile(r"\bPos1\b"), "Home"),
             (re.compile(r"\bBild(?=[\u2191\u2193])"), "Pg"))


def set_language(lang):
    global LANG
    LANG = lang if lang in dict(LANGUAGES) else "de"
    _CACHE.clear()


def _patterns():
    """Übersetzungen mit Platzhaltern (%s, %d, {n}) als Muster; spezifischere zuerst."""
    global _PATTERNS
    if _PATTERNS is None:
        pats = []
        for de, en in EN.items():
            if _TOKEN.search(de):
                rx, pos = "", 0
                for m in _TOKEN.finditer(de):
                    rx += re.escape(de[pos:m.start()])
                    t = m.group(0)
                    rx += "%" if t == "%%" else (r"(-?\d+)" if t[-1] in "di" else (r"(-?[\d.]+)" if t[-1] == "f" else "(.*)"))
                    pos = m.end()
                rx += re.escape(de[pos:])
                pats.append((len(de), re.compile(rx + r"\Z", re.S), en))
        pats.sort(key=lambda p: -p[0])
        _PATTERNS = pats
    return _PATTERNS


def _fill(en, groups):
    it = iter(groups)

    def sub(m):
        t = m.group(0)
        if t == "%%":
            return "%"
        g = next(it, "")
        return tr(g) if t[-1] == "s" else g
    return _TOKEN.sub(sub, en)


def _lookup(s):
    if s in EN:
        return EN[s]
    for _, rx, en in _patterns():
        m = rx.match(s)
        if m:
            return _fill(en, m.groups())
    return None


_SUFFIX = None
_KEYTAIL = re.compile(r"^(.*\S)( \((?:Strg|Ctrl|Shift|Alt|F\d+|[A-Z]|Entf|Del)[^()]*\))$", re.S)


def _suffixes():
    """«Lesen: Ziehen verschiebt …» -> auch der Teil nach dem Doppelpunkt allein (Statusleisten-Hinweise)."""
    global _SUFFIX
    if _SUFFIX is None:
        _SUFFIX = {}
        for de, en in EN.items():
            if ": " in de and ": " in en and "%" not in de and len(de) > 40:
                _SUFFIX.setdefault(de.split(": ", 1)[1], en.split(": ", 1)[1])
    return _SUFFIX


def _translate(s):
    r = _lookup(s)
    if r is not None:
        return r
    if s in _suffixes():
        return _suffixes()[s]
    m = _KEYTAIL.match(s)                       # «Speichern (Strg+S)»: Kurzbefehl am Ende bleibt
    if m:
        r = _lookup(m.group(1))
        if r is not None:
            return r + m.group(2)
    core = s.strip()
    if core and core != s:                       # Leerraum aussen beibehalten
        r = _lookup(core)
        if r is not None:
            i = s.index(core)
            return s[:i] + r + s[i + len(core):]
    for pre in ("• ", "🛡 "):                    # Aufzählungspunkt / Schild vor einem Text
        if s.startswith(pre) and len(s) > len(pre):
            return pre + tr(s[len(pre):])
    if s.startswith("<b>") and s.endswith("</b>"):
        return "<b>" + tr(s[3:-4]) + "</b>"
    if "\t" in s:
        a, _, b = s.partition("\t")
        return tr(a) + "\t" + tr(b)
    if "\n" in s:
        return "\n".join(tr(x) for x in s.split("\n"))
    for sep in (" · ", " – ", ": "):
        if sep in s:
            return sep.join(tr(x) for x in s.split(sep))
    return s


# Wörter der Prüf- und Bereinigungsberichte, die im Rest der Oberfläche etwas anderes bedeuten (z. B. «Links» = Verknüpfungen,
# sonst «Left») oder nur dort vorkommen: gelten nur in tr_report().
_REPORT_WORDS = {"Links": "Links", "Ton": "Sound", "Film": "Movie", "Medienwiedergabe": "Media playback",
                 "Programmstart (Launch)": "Program launch (Launch)", "Formular-Übermittlung": "Form submission",
                 "Daten-Import": "Data import", "Sprung in andere Datei": "Jump to another file",
                 "Sprung in eingebettete Datei": "Jump to embedded file",
                 "Unbekannte Aktion (nicht vollständig überprüfbar)": "Unknown action (cannot be fully checked)",
                 "XFA-Formular (Skripte möglich, nicht unterstützt)": "XFA form (scripts possible, not supported)"}
_REPORT_COUNT = re.compile(r"^(.*) \((\d+)\)$")


def tr_report(s):
    """Eine Zeile oder ein Fundort eines Prüf-/Bereinigungsberichts übersetzen (Englisch). «✓ »/«⚠ » vorn bleiben,
    «Aktive Inhalte: A (2), B (1)» wird je Eintrag übersetzt, «Links» bleibt «Links». Deutsch: unverändert."""
    if LANG == "de" or not isinstance(s, str) or not s:
        return s
    if s in _REPORT_WORDS:
        return _REPORT_WORDS[s]
    for pre in ("✓ ", "⚠ "):
        if s.startswith(pre):
            return pre + tr_report(s[len(pre):])
    if s.startswith("Aktive Inhalte: "):
        out = []
        for part in s[len("Aktive Inhalte: "):].split(", "):
            m = _REPORT_COUNT.match(part)
            out.append("%s (%s)" % (tr_report(m.group(1)), m.group(2)) if m else tr_report(part))
        return "Active content: " + ", ".join(out)
    return tr(s)


def tr_letter(letter):
    """Kurzbeschriftung eines Knopfes: Fett = F (de) / B (en), Kursiv = K (de) / I (en); andere Buchstaben unverändert."""
    return {"F": "B", "K": "I"}.get(letter, letter) if LANG != "de" else letter


def tr(s):
    """Übersetzt einen sichtbaren Text, wenn die Sprache Englisch ist (sonst unverändert)."""
    if LANG == "de" or not isinstance(s, str) or not s:
        return s
    r = _CACHE.get(s)
    if r is None:
        r = _translate(s) if len(s) < 4000 else s
        for rx, rep in _KEYNAMES:
            r = rx.sub(rep, r)
        if len(_CACHE) < 5000:
            _CACHE[s] = r
    return r


_HOOKED = False


def install_language_hooks(app):
    """Englisch: übersetzt Texte beim Setzen (Beschriftungen, Hinweise, Statuszeile, Dateidialoge) und beim Anzeigen
    jedes Fensters/Dialogs/Menüs. Rein lokale Textersetzung, keine Netzwerk- oder Dateizugriffe."""
    global _HOOKED
    if _HOOKED or LANG == "de":
        return
    _HOOKED = True
    from PySide6.QtCore import QObject, QEvent
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QDoubleSpinBox, QFileDialog, QGroupBox, QLabel,
                                   QLineEdit, QPlainTextEdit, QSpinBox, QStatusBar, QTextEdit, QWidget)

    def wrap(cls, name, idx=0):
        orig = getattr(cls, name)

        def f(self, *a, **k):
            a = list(a)
            if len(a) > idx and isinstance(a[idx], str):
                a[idx] = tr(a[idx])
            return orig(self, *a, **k)
        setattr(cls, name, f)

    for cls, names in ((QLabel, ("setText",)), (QAbstractButton, ("setText",)), (QAction, ("setText", "setToolTip",
                        "setStatusTip")), (QWidget, ("setToolTip", "setWindowTitle")), (QGroupBox, ("setTitle",)),
                       (QLineEdit, ("setPlaceholderText",)), (QTextEdit, ("setPlaceholderText",)),
                       (QPlainTextEdit, ("setPlaceholderText",)), (QSpinBox, ("setSuffix",)),
                       (QDoubleSpinBox, ("setSuffix",)), (QAbstractSpinBox, ("setSpecialValueText",))):
        for n in names:
            wrap(cls, n)
    wrap(QStatusBar, "showMessage")
    for n in ("getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory"):
        orig = getattr(QFileDialog, n)

        def g(parent=None, caption="", directory="", *a, __o=orig, **k):
            if "filter" in k:
                k["filter"] = tr(k["filter"])
            elif a and isinstance(a[0], str):
                a = (tr(a[0]),) + a[1:]
            return __o(parent, tr(caption), directory, *a, **k)
        setattr(QFileDialog, n, staticmethod(g))

    class _Watcher(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow():
                retranslate(obj)
            return False
    app._lang_watcher = _Watcher(app)
    app.installEventFilter(app._lang_watcher)


def retranslate(root):
    """Übersetzt alle sichtbaren Texte unterhalb von root (Fenster, Dialog oder Menü)."""
    if LANG == "de" or root is None:
        return
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit, QListWidget, QMenu,
                                   QPlainTextEdit, QTabBar, QTableWidget, QTextEdit, QToolBar, QWidget)

    def setw(w, getter, setter):
        old = getter()
        if old:
            new = tr(old)
            if new != old:
                setter(new)
    widgets = [root] + root.findChildren(QWidget)
    for w in widgets:
        if w.isWindow() or isinstance(w, QToolBar):
            setw(w, w.windowTitle, w.setWindowTitle)
        setw(w, w.toolTip, w.setToolTip)
        if isinstance(w, QLabel):
            setw(w, w.text, w.setText)
        elif isinstance(w, QAbstractButton):
            setw(w, w.text, w.setText)
        elif isinstance(w, QGroupBox):
            setw(w, w.title, w.setTitle)
        elif isinstance(w, (QLineEdit, QTextEdit, QPlainTextEdit)):
            setw(w, w.placeholderText, w.setPlaceholderText)
        elif isinstance(w, QTabBar):
            for i in range(w.count()):
                setw(w, lambda i=i: w.tabText(i), lambda t, i=i: w.setTabText(i, t))
                setw(w, lambda i=i: w.tabToolTip(i), lambda t, i=i: w.setTabToolTip(i, t))
        elif isinstance(w, QComboBox):
            for i in range(w.count()):
                setw(w, lambda i=i: w.itemText(i), lambda t, i=i: w.setItemText(i, t))
        elif isinstance(w, QTableWidget):
            for r in range(w.rowCount()):
                for c in range(w.columnCount()):
                    it = w.item(r, c)
                    if it is not None:
                        setw(it, it.text, it.setText)
            for c in range(w.columnCount()):
                it = w.horizontalHeaderItem(c)
                if it is not None:
                    setw(it, it.text, it.setText)
        elif isinstance(w, QListWidget):
            for i in range(w.count()):
                it = w.item(i)
                setw(it, it.text, it.setText)
    for a in root.findChildren(QAction):
        setw(a, a.text, a.setText)
        setw(a, a.toolTip, a.setToolTip)
        setw(a, a.statusTip, a.setStatusTip)
    for m in ([root] if isinstance(root, QMenu) else []) + root.findChildren(QMenu):
        setw(m, m.title, m.setTitle)


EN = {
    'Im Dokument suchen …': 'Search in document …',
    'Befehl eingeben …': 'Type a command …',
    'Befehl suchen': 'Find command',
    'Suchen / Befehl': 'Search / command',
    'Suchen oder Befehl eingeben …': 'Search or type a command …',
    'Im Dokument suchen und Befehle': 'Search document and commands',
    'Befehle': 'Commands',
    'Im Dokument': 'In document',
    'Treffer': 'Match',
    'Keine Treffer': 'No matches',
    'Suche läuft …': 'Searching …',
    'Design der Oberfläche': 'Interface design',
    'Sprache / Language:': 'Language:',
    'Text auswählen': 'Select text',
    'Stempel / Bild': 'Stamp / image',
    'Einfügemarke': 'Insertion point',
    'Lesen / Verschieben': 'Read / pan',
    '✋ Lesen': '✋ Read',
    'Lesen: Ziehen verschiebt die Seite, Strg+Mausrad zoomt. Textfelder/Bilder: Klick = auswählen, ziehen = verschieben, Doppelklick = bearbeiten, Entf = löschen.': 'Read: drag to pan the page, Ctrl+mouse wheel zooms. Text boxes/images: click = select, drag = move, double-click = edit, Del = delete.',
    'Text auswählen & kopieren': 'Select & copy text',
    'Text auswählen && kopieren': 'Select && copy text',
    'Nichts geändert.': 'Nothing changed.',
    'Dieser Text ist im PDF gedreht gespeichert und kann nicht bearbeitet werden.': 'This text is stored rotated in the PDF and cannot be edited.',
    'Dieser Text ist gedreht und kann nicht genau bearbeitet werden.': 'This text is rotated and cannot be edited precisely.',
    'Dieser Absatz ist im Blocksatz und kann nicht genau bearbeitet werden.': 'This paragraph is justified and cannot be edited precisely.',
    'Die Änderung betrifft mehr als eine Zeile und kann noch nicht genau bearbeitet werden.': 'The change affects more than one line and cannot be edited precisely yet.',
    'Die Schrift dieser Zeile lässt sich nicht wiederverwenden.': 'The font of this line cannot be reused.',
    'Diese Zeichen fehlen in der Schrift des PDFs:': 'These characters are missing in the font of the PDF:',
    'Der neue Text hat in dieser Zeile keinen Platz.': 'The new text does not fit into this line.',
    'Diese Stelle kann nicht genau bearbeitet werden.': 'This place cannot be edited precisely.',
    'Text geändert.': 'Text changed.',
    'Ersatzschrift:': 'Substitute font:',
    'So übernehmen?': 'Apply like this?',
    'Der Text wird ab dieser Stelle umbrochen.': 'The text is rewrapped from here.',
    'Der neue Text passt an dieser Stelle nicht, ohne andere Inhalte zu überdecken. Bitte kürzen.': 'The new text does not fit here without covering other content. Please shorten it.',
    'Der neue Text passt nicht, auch nicht mit Umbruch.': 'The new text does not fit, not even when rewrapped.',
    'Die Schrift dieser Zeile verkleinern auf:': 'Shrink the font of this line to:',
    'Vorschau nur, wenn allein der Text geändert wird.': 'Preview only when nothing but the text is changed.',
    'Die Schrift dieses Textes ist ungewöhnlich kodiert. Er kann nicht genau bearbeitet werden.': 'The font of this text is encoded in an unusual way. It cannot be edited precisely.',
    'Trotzdem mit dem bisherigen Verfahren bearbeiten? Dabei können sich Schrift, Grösse, Farbe und Abstände des ganzen Absatzes ändern.': 'Edit it with the previous method anyway? Font, size, color and spacing of the whole paragraph may change.',
    '⌶ Auswahl': '⌶ Select',
    'Text auswählen: Über den Text ziehen, dann Strg+C zum Kopieren.': 'Select text: drag over the text, then Ctrl+C to copy.',
    'Text bearbeiten': 'Edit text',
    '✎ Bearbeiten': '✎ Edit',
    'Text bearbeiten: Auf einen Textblock klicken, um ihn zu ändern. Textfelder: Klick = auswählen, ziehen = verschieben, Rand/Ecke = Grösse, Doppelklick = bearbeiten.': 'Edit text: click a text block to change it. Text boxes: click = select, drag = move, edge/corner = resize, double-click = edit.',
    'Text hinzufügen': 'Add text',
    'T+ Text': 'T+ Text',
    'Text hinzufügen: An die gewünschte Stelle klicken und direkt tippen (Enter = neue Zeile, Klick daneben oder Esc = fertig, Strg+B/I = fett/kursiv). Vorhandene Felder: Klick = auswählen, ziehen = verschieben, Doppelklick = Schrift/Grösse/Farbe, Strg+C/Strg+V = kopieren/einfügen.': 'Add text: click where you want it and just type (Enter = new line, click elsewhere or Esc = done, Ctrl+B/I = bold/italic). Existing boxes: click = select, drag = move, double-click = font/size/color, Ctrl+C/Ctrl+V = copy/paste.',
    'Textfeld (mit Umbruch, Rahmen)': 'Text box (with wrapping, frame)',
    '▭ Textfeld': '▭ Text box',
    'Textfeld: Rechteck aufziehen (oder klicken) – Text wird umgebrochen. Vorhandene Felder: ziehen = verschieben, Rand/Ecke (ausgewählt) = Grösse, Doppelklick = bearbeiten.': 'Text box: drag a rectangle (or click) – text wraps. Existing boxes: drag = move, edge/corner (when selected) = resize, double-click = edit.',
    '∑ Formel': '∑ Formula',
    'Formel: An die gewünschte Stelle klicken (Brüche, Wurzeln, Hoch-/Tiefzahlen, Symbole). Vorhandene Formeln: ziehen = verschieben, Ecke = grösser/kleiner, Doppelklick = bearbeiten.': 'Formula: click where you want it (fractions, roots, superscripts/subscripts, symbols). Existing formulas: drag = move, corner = larger/smaller, double-click = edit.',
    '🖍 Markieren': '🖍 Highlight',
    'Markieren: Mit gedrückter Maustaste über den Text ziehen.': 'Highlight: drag over the text while holding the mouse button.',
    'U̲ Unterstreichen': 'U̲ Underline',
    'Unterstreichen: Über den Text ziehen.': 'Underline: drag over the text.',
    'S̶ Durchstreichen': 'S̶ Strike out',
    'Durchstreichen: Über den Text ziehen.': 'Strike out: drag over the text.',
    'Notiz / Kommentar': 'Note / comment',
    '💬 Notiz': '💬 Note',
    'Notiz: An die gewünschte Stelle klicken.': 'Note: click where you want it.',
    'Freihand zeichnen': 'Draw freehand',
    '✒ Freihand': '✒ Freehand',
    'Freihand: Mit gedrückter Maustaste zeichnen.': 'Freehand: draw while holding the mouse button.',
    'Leuchtstift (Freihand)': 'Highlighter (freehand)',
    '🖍 Leuchtstift': '🖍 Highlighter',
    'Leuchtstift: Mit gedrückter Maustaste frei markieren (durchscheinend; Farbe und Breite oben wählbar).': 'Highlighter: mark freely while holding the mouse button (translucent; color and width selectable above).',
    '▢ Rechteck': '▢ Rectangle',
    'Rechteck: Aufziehen.': 'Rectangle: drag it out.',
    'Ellipse / Kreis': 'Ellipse / circle',
    '◯ Ellipse': '◯ Ellipse',
    'Ellipse: Aufziehen.': 'Ellipse: drag it out.',
    '╱ Linie': '╱ Line',
    'Linie: Von Start- zu Endpunkt ziehen.': 'Line: drag from start to end point.',
    '➜ Pfeil': '➜ Arrow',
    'Pfeil: Von Start- zu Endpunkt ziehen.': 'Arrow: drag from start to end point.',
    'Bild einfügen': 'Insert image',
    '🖼 Bild': '🖼 Image',
    'Bild: Klicken oder Rechteck aufziehen, um das Bild zu platzieren.': 'Image: click or drag a rectangle to place the image.',
    '✍ Unterschrift': '✍ Signature',
    'Unterschrift: Klicken oder Rechteck aufziehen, um die Unterschrift zu platzieren.': 'Signature: click or drag a rectangle to place the signature.',
    '🔖 Stempel': '🔖 Stamp',
    'Stempel: An die gewünschte Stelle klicken.': 'Stamp: click where you want it.',
    'Text schwärzen': 'Redact text',
    '⬛ Text schwärzen': '⬛ Redact text',
    'Text schwärzen: Über den Text ziehen = genau diese Buchstaben zur Schwärzung MARKIEREN (auch Teile eines Wortes) (Vorschau, Inhalt noch unverändert). Endgültig entfernen: «⬛ Anwenden» bzw. Strg+Shift+Q.': 'Redact text: drag over the text = MARK exactly these letters for redaction (even parts of a word) (preview, content still unchanged). Remove permanently: «⬛ Apply» or Ctrl+Shift+Q.',
    'Bereich schwärzen': 'Redact area',
    '⬛ Bereich schwärzen': '⬛ Redact area',
    'Bereich schwärzen: Bereich aufziehen = zur Schwärzung MARKIEREN (Vorschau, Inhalt noch unverändert). Endgültig entfernen: «⬛ Anwenden» bzw. Strg+Shift+Q.': 'Redact area: drag an area = MARK it for redaction (preview, content still unchanged). Remove permanently: «⬛ Apply» or Ctrl+Shift+Q.',
    'Formularfeld erstellen': 'Create form field',
    '☐ Formularfeld': '☐ Form field',
    'Formularfeld: Rechteck für das Feld aufziehen.': 'Form field: drag a rectangle for the field.',
    'Radierer (Anmerkung entfernen)': 'Eraser (remove annotation)',
    '⌫ Radierer': '⌫ Eraser',
    'Radierer: Auf eine Markierung, Notiz, Zeichnung, Stempel oder ein Formularfeld klicken.': 'Eraser: click a highlight, note, drawing, stamp or form field.',
    'Grün': 'Green',
    '⚠ X11: Eingaben/Bildschirm nicht geschützt': '⚠ X11: input/screen not protected',
    'Direkt tippen · Enter = neue Zeile · Klick daneben oder Esc = fertig · Strg+B/I = fett/kursiv · x^2, a_n = hoch/tief · Doppelklick auf das Feld = Schrift, Grösse, Farbe': 'Just type · Enter = new line · click elsewhere or Esc = done · Ctrl+B/I = bold/italic · x^2, a_n = super/subscript · double-click the box = font, size, color',
    'Befehl eingeben …': 'Type a command …',
    'Seitenleiste ausklappen (F4)': 'Expand sidebar (F4)',
    'PDF öffnen: Strg+O oder Datei ins Fenster ziehen.': 'Open PDF: Ctrl+O or drag a file into the window.',
    'Bearbeitung aktivieren': 'Enable editing',
    'Bearbeiten erlauben. Aktive Inhalte werden trotzdem nie ausgeführt, die PDF bleibt im isolierten PDF-Dienst.': 'Allow editing. Active content is still never executed; the PDF stays in the isolated PDF service.',
    'Geschützte Ansicht: Bearbeiten ist gesperrt. Zum Bearbeiten in der gelben Leiste «Bearbeitung aktivieren» wählen.': 'Protected view: editing is locked. To edit, choose «Enable editing» in the yellow bar.',
    'Bearbeitung aktiviert. Die PDF wird weiterhin nur im isolierten PDF-Dienst verarbeitet; aktive Inhalte werden nie ausgeführt.': 'Editing enabled. The PDF is still processed only in the isolated PDF service; active content is never executed.',
    'Endgültig schwärzen…': 'Redact permanently…',
    'Den markierten Inhalt nach Bestätigung dauerhaft aus dem Dokument entfernen (Strg+Shift+Q)': 'Permanently remove the marked content from the document after confirmation (Ctrl+Shift+Q)',
    'Markierungen entfernen': 'Remove marks',
    'Seitenleiste einklappen (F4)': 'Collapse sidebar (F4)',
    'Neues leeres Dokument': 'New empty document',
    'Öffnen…': 'Open…',
    'PDF öffnen': 'Open PDF',
    'In neuem Fenster öffnen…': 'Open in new window…',
    'PDF in einem weiteren Fenster öffnen – das aktuelle bleibt offen': 'Open a PDF in another window – the current one stays open',
    'Speichern unter…': 'Save as…',
    'Verkleinert speichern…': 'Save reduced size…',
    'Mit Passwort schützen…': 'Protect with password…',
    'Passwortschutz entfernen': 'Remove password protection',
    'Seiten als Bilder exportieren…': 'Export pages as images…',
    'Datenschutz && gespeicherte Daten…': 'Privacy && stored data…',
    'Dokument bereinigen (versteckte Daten && aktive Inhalte)…': 'Sanitize document (hidden data && active content)…',
    'Drucken…': 'Print…',
    'Rückgängig': 'Undo',
    'Kopieren (Text oder ausgewähltes Textfeld)': 'Copy (text or selected text box)',
    'Einfügen (Textfeld oder Bild)': 'Paste (text box or image)',
    'Kopiertes Textfeld bzw. Bild aus der Zwischenablage einfügen': 'Paste the copied text box or image from the clipboard',
    'Auswahl löschen': 'Delete selection',
    'Ausgewähltes Textfeld/Bild löschen': 'Delete the selected text box/image',
    'Ganz nach vorne': 'Bring to front',
    'Ausgewähltes Objekt vor alles andere legen': 'Move the selected object in front of everything else',
    'Eine Ebene nach vorne': 'Bring forward one layer',
    'Eine Ebene nach hinten': 'Send backward one layer',
    'Hinter den Text (ganz nach hinten)': 'Behind the text (send to back)',
    'Ausgewähltes Objekt hinter den Seitentext legen': 'Move the selected object behind the page text',
    'Vergrössern': 'Zoom in',
    'An Breite anpassen': 'Fit width',
    'Ganze Seite': 'Whole page',
    'Alle Suchtreffer markieren': 'Mark all search results',
    'Alle Suchtreffer schwärzen…': 'Redact all search results…',
    'Markierte Bereiche endgültig schwärzen…': 'Permanently redact marked areas…',
    'Markierte Bereiche endgültig schwärzen (Inhalt wird entfernt)': 'Permanently redact marked areas (content is removed)',
    'Alle Schwärzungs-Markierungen entfernen': 'Remove all redaction marks',
    'Wasserzeichen hinzufügen…': 'Add watermark…',
    'Seitenzahlen / Kopf- und Fusszeile…': 'Page numbers / header and footer…',
    'PDF-Seiten im dunklen Modus abdunkeln': 'Darken PDF pages in dark mode',
    'Leere Seite danach einfügen': 'Insert blank page after',
    'Leere Seite davor einfügen': 'Insert blank page before',
    'PDF nach aktueller Seite einfügen…': 'Insert PDF after current page…',
    'PDF anhängen…': 'Append PDF…',
    'Bilder als Seiten einfügen…': 'Insert images as pages…',
    'Seite nach oben': 'Move page up',
    'Seite nach unten': 'Move page down',
    'Links drehen': 'Rotate left',
    'Rechts drehen': 'Rotate right',
    'Seite duplizieren': 'Duplicate page',
    'Seite löschen': 'Delete page',
    'Ausgewählte Seiten als neue PDF speichern…': 'Save selected pages as new PDF…',
    'Lesezeichen hinzufügen': 'Add bookmark',
    'Lesezeichen umbenennen': 'Rename bookmark',
    'Lesezeichen löschen': 'Delete bookmark',
    'Einstellungen…': 'Settings…',
    'Einstellungen (Design der Oberfläche)': 'Settings (interface design, language)',
    'Befehl suchen…': 'Find command…',
    'Alle Befehle durchsuchen': 'Search all commands',
    '🔍 Im Dokument suchen…': '🔍 Search in document…',
    'Vorheriger Treffer': 'Previous result',
    'Nächster Treffer': 'Next result',
    'Farbe für Markierungen, Zeichnungen und Formen': 'Color for highlights, drawings and shapes',
    'Linienstärke für Freihand und Formen bzw. Breite des Leuchtstifts': 'Line width for freehand and shapes, or width of the highlighter',
    '➕ Einfügen': '➕ Insert',
    'Schützen': 'Protect',
    'Farbe …': 'Color …',
    ' Befehl suchen   Strg+K': ' Find command   Ctrl+K',
    'Einfügen': 'Insert',
    'Schwärzen': 'Redact',
    'Mit Datum': 'With date',
    'Mit Windows-Benutzername': 'With Windows user name',
    'Zuletzt geöffnet': 'Recently opened',
    'Anordnen (vor / hinter)': 'Arrange (front / back)',
    '&Einfügen': '&Insert',
    'Oberfläche': 'Interface',
    'Alle PDFs in geschützter Ansicht öffnen': 'Open all PDFs in protected view',
    'Seitenleiste anzeigen': 'Show sidebar',
    'Das Bild': 'The image',
    'Neues Dokument (A4). Speichern mit Strg+S.': 'New document (A4). Save with Ctrl+S.',
    'PDF-Dateien (*.pdf);;Alle Dateien (*)': 'PDF files (*.pdf);;All files (*)',
    'In diesem Fenster': 'In this window',
    'In neuem Fenster': 'In new window',
    'Sehr grosse PDF': 'Very large PDF',
    'Prüfung unvollständig': 'Check incomplete',
    'Entfernt:\n': 'Removed:\n',
    'Dokument bereinigen': 'Sanitize document',
    'JavaScript und automatische/riskante Aktionen (%d Einträge)': 'JavaScript and automatic/risky actions (%d item(s))',
    '%d eingebettete Datei(en), %d Dateianhang/-anhänge': '%d embedded file(s), %d attachment(s)',
    'unsichtbarer Text': 'invisible text',
    'unsichtbarer Text (%s)': 'invisible text (%s)',
    'Metadaten (%s)': 'Metadata (%s)',
    'Eingebettete Dateien/Anhänge': 'Embedded files/attachments',
    'Objekt %d': 'Object %d',
    'PDF-Objekte/Rohdaten': 'PDF objects/raw data',
    'Weitere PDF-Objekte': 'Other PDF objects',
    'Originalbild aus geschwärzter Fläche': 'Original image from redacted area',
    'Schwärzungsbericht': 'Redaction report',
    'PDF-Dateien (*.pdf)': 'PDF files (*.pdf)',
    'Speichern unter': 'Save as',
    'Stark (Bilder 96 dpi) – kleinste Datei': 'Strong (images 96 dpi) – smallest file',
    'Mittel (Bilder 150 dpi) – empfohlen': 'Medium (images 150 dpi) – recommended',
    'Leicht (Bilder 200 dpi) – beste Qualität': 'Light (images 200 dpi) – best quality',
    'Verkleinert speichern': 'Save reduced size',
    'Geschützte Kopie speichern': 'Save protected copy',
    'Als Bilder exportieren': 'Export as images',
    'Auflösung (dpi):': 'Resolution (dpi):',
    'Zielordner wählen': 'Choose target folder',
    'Exportiere Seiten…': 'Exporting pages…',
    '%d Bild(er) gespeichert in %s': '%d image(s) saved in %s',
    'Drucke…': 'Printing…',
    'Bilder als Seiten einfügen': 'Insert images as pages',
    'Bilder (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)': 'Images (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)',
    'Seiten als PDF speichern': 'Save pages as PDF',
    'Lesezeichen hinzugefügt.': 'Bookmark added.',
    'Neuer Titel:': 'New title:',
    'Lesezeichen gelöscht.': 'Bookmark deleted.',
    'ganz nach vorne gelegt': 'moved to front',
    'eine Ebene nach vorne gelegt': 'moved forward one layer',
    'eine Ebene nach hinten gelegt': 'moved backward one layer',
    'hinter den Text gelegt': 'moved behind the text',
    'Leeres Textfeld entfernt (Strg+Z = rückgängig).': 'Empty text box removed (Ctrl+Z = undo).',
    'Textblock bearbeiten': 'Edit text block',
    'Direkt tippen – Enter = neue Zeile, Klick daneben oder Esc = fertig. Schrift/Grösse/Farbe: danach Doppelklick auf das Feld.': 'Just type – Enter = new line, click elsewhere or Esc = done. Font/size/color: double-click the box afterwards.',
    'Eigener Stempel': 'Custom stamp',
    '✓ Geprüft: kein Text (auch kein unsichtbarer), keine Originalbildpixel, keine Grafiken, Anmerkungen, Felder oder Links mehr in den Flächen': '✓ Checked: no text (not even invisible), no original image pixels, no graphics, annotations, fields or links left in the areas',
    'Wichtig: Endgültig in der Datei wird die Schwärzung beim Speichern. Dabei wird die Datei vollständig neu geschrieben (ohne frühere Fassungen) und nochmals geprüft. Empfohlen: als neue Datei speichern – das Original bleibt unverändert.': 'Important: the redaction becomes final in the file when saving. The file is rewritten completely (without earlier revisions) and checked again. Recommended: save as a new file – the original stays unchanged.',
    'Schwärzung angewendet': 'Redaction applied',
    'Nicht angewendete Schwärzungen': 'Unapplied redactions',
    'PDF-Dienst noch nicht gestartet (startet beim ersten Öffnen eines Dokuments).': 'PDF service not started yet (starts when the first document is opened).',
    'Doppelklick = bearbeiten · ': 'Double-click = edit · ',
    '📂 Öffnen': '📂 Open',
    '💾 Speichern': '💾 Save',
    '🖨 Drucken': '🖨 Print',
    '⬛ Anwenden': '⬛ Apply',
    'Seite löschen (Rechtsklick auf die Seite im Reiter «Seiten»)': 'Delete page (right-click the page in the «Pages» tab)',
    'Wie Windows (automatisch)': 'Like Windows (automatic)',
    ' Seite ': ' Page ',
    'Arial (Standard)': 'Arial (default)',
    'Serif (Times)': 'Serif (Times)',
    'Mono (Courier)': 'Mono (Courier)',
    'Stärke': 'Strength',
    'Seite %d von %d': 'Page %d of %d',
    'Kein Dokument': 'No document',
    'Weitere Werkzeuge': 'More tools',
    'Eigenschaften ausklappen': 'Expand properties',
    'Eigenschaften einklappen': 'Collapse properties',
    'Von Start- zu Endpunkt ziehen.': 'Drag from the start to the end point.',
    'Über den Text ziehen.': 'Drag over the text.',
    'Geprüft': 'Verified',
    'GEPRÜFT': 'VERIFIED',
    'gespeichert': 'saved',
    'Radierer': 'Eraser',
    'Radierer (E)': 'Eraser (E)',
    '(keine)': '(none)',
    'Aktiv': 'Active',
    'Sicherheitszustand des Dokuments:': 'Security state of the document:',
    'Nicht vollständig überprüft': 'Not fully checked',
    'Aktive Inhalte erkannt (nicht ausgeführt)': 'Active content detected (not executed)',
    'Eingebettete Dateien enthalten': 'Embedded files present',
    'Erhöhte Ressourcenbelastung (erweiterte Grenzen)': 'Increased resource load (extended limits)',
    'Abgelehnt': 'Rejected',
    'PDF-Dienst beendet': 'PDF service stopped',
    'Schwärzung verifiziert': 'Redaction verified',
    'Schwärzung nicht verifizierbar': 'Redaction cannot be verified',
    'Schwärzung mit bekannten Resten gespeichert': 'Redaction saved with known remnants',
    'Bereinigung nicht bestätigt': 'Cleaning not confirmed',
    'Geschützte Ansicht (nur lesen)': 'Protected view (read only)',
    'Vorherige Seite': 'Previous page',
    'Nächste Seite': 'Next page',
    'Neues Dokument mit leerer Seite': 'New document with a blank page',
    'Alle Markierungen der Seite entfernen': 'Remove all marks on the page',
    'Originalgrösse (100 %)': 'Actual size (100 %)',
    'Tastenkürzel…': 'Keyboard shortcuts…',
    'Über…': 'About…',
    'Der geschützte PDF-Dienst konnte nicht sicher gestartet werden.\n\n%s\n\nAus Sicherheitsgründen werden keine PDFs verarbeitet. Bitte das Programm neu starten; tritt der Fehler weiter auf, das Setup erneut ausführen (Dokumentation: «Sandbox-Diagnose»).': 'The protected PDF service could not be started safely.\n\n%s\n\nFor security reasons no PDFs are processed. Please restart the program; if the error persists, run the setup again (documentation: «Sandbox diagnosis»).',
    '%s\n\nDer PDF-Dienst wurde neu gestartet. Die letzte Aktion wurde nicht ausgeführt; der vorherige Stand ist wiederhergestellt.': '%s\n\nThe PDF service was restarted. The last action was not performed; the previous state has been restored.',
    'Die Vorschau ist nicht verfügbar.': 'The preview is not available.',
    '«%s» öffnen – wo?': 'Open «%s» – where?',
    'In diesem Fenster: «%s» wird geschlossen%s.\nIn neuem Fenster: beide PDFs bleiben offen.': 'In this window: «%s» will be closed%s.\nIn new window: both PDFs stay open.',
    '«%s» überschreitet die Standardgrenzen:\n\n%s\n\nPrüfen und Bearbeiten brauchen deutlich mehr Zeit und Arbeitsspeicher. Die festen Höchstgrenzen, die Sandbox und alle Prüfungen bleiben unverändert aktiv.\n\nMit erweiterten Grenzen öffnen?': '«%s» exceeds the default limits:\n\n%s\n\nChecking and editing need considerably more time and memory. The fixed maximum limits, the sandbox and all checks remain active.\n\nOpen with extended limits?',
    'Hinweis: Die Datei war beschädigt und wurde beim Öffnen repariert. Inhalt bitte prüfen.': 'Note: the file was damaged and was repaired when opened. Please check the content.',
    'Sicherheitszustand des Dokuments:\n': 'Security state of the document:\n',
    'Sicherheitshinweis: Diese PDF enthält %s. Der PDF Editor führt nichts davon aus. Entfernen: Datei → Dokument bereinigen…': 'Security note: this PDF contains %s. PDF Editor executes none of it. Remove: File → Sanitize document…',
    'Folgende Inhalte konnten NICHT geprüft werden – ob sie geschwärzte Informationen enthalten, ist unbekannt:\n\n%s\n\nEmpfohlen: «Nein» und die Inhalte mit «Datei → Dokument bereinigen…» entfernen.\n\nTrotzdem %s?': 'The following content could NOT be checked – it is unknown whether it contains redacted information:\n\n%s\n\nRecommended: «No», and remove the content with «File → Sanitize document…».\n\nSave anyway %s?',
    'Geschwärzte Inhalte': 'Redacted content',
    'Schwärzung unvollständig': 'Redaction incomplete',
    'Nicht gespeichert – nicht alle Inhalte konnten geprüft werden.': 'Not saved – not all content could be checked.',
    'Das Dokument konnte nicht bereinigt werden. Es wurde nichts geändert.': 'The document could not be sanitized. Nothing was changed.',
    'Entfernt versteckte Informationen und aktive Inhalte aus dem Dokument (wirksam nach dem Speichern, Strg+Z macht es bis dahin rückgängig).': 'Removes hidden information and active content from the document (effective after saving; Ctrl+Z undoes it until then).',
    '\n\nNICHT bestätigt:\n': '\n\nNOT confirmed:\n',
    '✓ Rückgängig-Verlauf gelöscht (enthielt den ungeschwärzten Inhalt)': '✓ Undo history cleared (it contained the unredacted content)',
    'Geschwärztes Dokument speichern': 'Save redacted document',
    'Gespeichert: %s': 'Saved: %s',
    'Speichern nicht möglich – keine Schreibrechte oder die Datei ist in einem anderen Programm geöffnet.\nBitte «Speichern unter…» verwenden.': 'Cannot save – no write permission, or the file is open in another program.\nPlease use «Save as…».',
    'Speichern abgebrochen: Der PDF-Dienst wurde beendet.': 'Saving cancelled: the PDF service was terminated.',
    '\n\nDie vorhandene Datei wurde nicht verändert.': '\n\nThe existing file was not changed.',
    'Bilder konnten nicht komprimiert werden.': 'Images could not be compressed.',
    'Schriften konnten nicht reduziert werden.': 'Fonts could not be reduced.',
    'Geschützte Kopie gespeichert: %s': 'Protected copy saved: %s',
    'Alle Seiten (%d)': 'All pages (%d)',
    'Ausgewählte Seite(n) (%d)': 'Selected page(s) (%d)',
    ' – %d sehr grosse Seite(n) mit reduzierter Auflösung': ' – %d very large page(s) at reduced resolution',
    ' – %d Seite(n) fehlerhaft, übersprungen': ' – %d page(s) faulty, skipped',
    'Drucker konnte nicht gestartet werden.': 'The printer could not be started.',
    '%d Seite(n) an den Drucker gesendet.': '%d page(s) sent to the printer.',
    '«%s» enthält ungespeicherte Änderungen.\n\nVorher speichern?\n\nSpeichern = Änderungen sichern · Verwerfen = Änderungen gehen verloren · Abbrechen = zurück': '«%s» has unsaved changes.\n\nSave first?\n\nSave = keep changes · Discard = changes are lost · Cancel = go back',
    'In neuem Fenster öffnen': 'Open in new window',
    'Am Ende anhängen': 'Append at the end',
    'In diesem Fenster öffnen': 'Open in this window',
    'Leere Seite eingefügt.': 'Blank page inserted.',
    'PDF anhängen': 'Append PDF',
    'PDF einfügen': 'Insert PDF',
    'Die Bilder sind zusammen zu gross.': 'The images together are too large.',
    'Seitenreihenfolge geändert.': 'Page order changed.',
    'Es muss mindestens eine Seite übrig bleiben.': 'At least one page must remain.',
    'Seite %d': 'Page %d',
    '%d Seiten': '%d pages',
    '%d Seite(n) gespeichert: %s': '%d page(s) saved: %s',
    'Titel für Seite %d:': 'Title for page %d:',
    'Lesezeichen umbenannt.': 'Bookmark renamed.',
    'Keine Kommentare oder Markierungen.': 'No comments or marks.',
    'Zuerst ein Bild oder Textfeld anklicken.': 'Click an image or text box first.',
    'Bild: ziehen = verschieben, Rand/Ecke = Grösse ändern, Entf = löschen.': 'Image: drag = move, edge/corner = resize, Del = delete.',
    'Bild verschoben.': 'Image moved.',
    '%d Zeichen ausgewählt – Strg+C zum Kopieren (Rechtsklick für mehr).': '%d characters selected – Ctrl+C to copy (right-click for more).',
    'Text hinzugefügt – zum Verschieben einfach ziehen.': 'Text added – just drag to move it.',
    'Text hinzugefügt – ziehen = verschieben, Doppelklick = Schrift/Grösse/Farbe.': 'Text added – drag = move, double-click = font/size/color.',
    'Textfeld eingefügt (Schriftgrösse %.1f pt).': 'Text box inserted (font size %.1f pt).',
    'Hinweis: Der Text ist länger als das Feld – das Feld wurde nach unten vergrössert.': 'Note: the text is longer than the box – the box was enlarged downwards.',
    'Formel eingefügt – ziehen = verschieben, Doppelklick = bearbeiten.': 'Formula inserted – drag = move, double-click = edit.',
    'Textfeld bearbeiten': 'Edit text box',
    'Textfeld verschoben.': 'Text box moved.',
    'Notiz hinzugefügt – im Lesemodus anklicken zum Öffnen.': 'Note added – click it in reading mode to open.',
    'Die Zwischenablage enthält kein Bild (oder nur in einem Format, das nicht sicher übernommen werden kann).': 'The clipboard contains no image (or only in a format that cannot be accepted safely).',
    'Eingefügt – ziehen = verschieben, Strg+V = noch einmal.': 'Pasted – drag = move, Ctrl+V = once more.',
    'Stempel «%s»: An die gewünschte Stelle klicken.': 'Stamp «%s»: click where you want it.',
    'Schwärzen geht in zwei Schritten:\n\n1. MARKIEREN – entweder «Text schwärzen» (über den Text ziehen wie beim Markieren) oder «Bereich schwärzen» (Rechteck aufziehen). Markiertes erscheint dunkel schraffiert mit rotem Rahmen – das ist nur eine Vorschau, der Inhalt ist noch vollständig vorhanden.\n\n2. «⬛ Anwenden» (Strg+Shift+Q) = endgültig schwärzen. Erst nach deiner Bestätigung wird der Inhalt tatsächlich entfernt – nicht nur überdeckt: Text (auch unsichtbarer), Bildpixel, Grafiken, Anmerkungen, Formularfelder und Links im Bereich.\n\nMarkierungen entfernen: Radierer oder Rechtsklick.': 'Redaction works in two steps:\n\n1. MARK – either «Redact text» (drag over the text like when highlighting) or «Redact area» (drag a rectangle). Marked content appears dark hatched with a red frame – this is only a preview, the content is still fully present.\n\n2. «⬛ Apply» (Ctrl+Shift+Q) = redact permanently. Only after your confirmation is the content actually removed – not just covered: text (even invisible), image pixels, graphics, annotations, form fields and links in the area.\n\nRemove marks: eraser or right-click.',
    'Zur Schwärzung markiert – noch NICHT geschwärzt (%d Markierung(en)). Endgültig: «⬛ Anwenden» / Strg+Shift+Q.': 'Marked for redaction – NOT redacted yet (%d mark(s)). Permanently: «⬛ Apply» / Ctrl+Shift+Q.',
    'Kein Text ausgewählt – über den Text ziehen. Für Bilder, Grafiken oder Scans «Bereich schwärzen» (Q) verwenden.': 'No text selected – drag over the text. For images, graphics or scans use «Redact area» (Q).',
    'Schwärzungs-Markierung entfernt.': 'Redaction mark removed.',
    'Keine Schwärzungs-Markierungen vorhanden. Zuerst mit dem Werkzeug «Text schwärzen» oder «Bereich schwärzen» markieren.': 'No redaction marks present. First mark with the «Redact text» or «Redact area» tool.',
    'Nicht geschwärzt – die Markierungen bleiben bestehen.': 'Not redacted – the marks remain.',
    '✓ %d Bereich(e) auf %d Seite(n) geschwärzt – Inhalt entfernt, nicht nur überdeckt': '✓ %d area(s) on %d page(s) redacted – content removed, not just covered',
    '%d Bereich(e) geschwärzt und geprüft – noch nicht gespeichert.': '%d area(s) redacted and checked – not saved yet.',
    'Es gibt %d markierte, noch NICHT angewendete Schwärzung(en).\nDer markierte Inhalt ist noch vollständig im Dokument!\n\nJa = jetzt endgültig schwärzen und dann speichern\nNein = speichern, die Markierungen bleiben nur Markierungen (Inhalt lesbar)\nAbbrechen = nicht speichern': 'There are %d marked, NOT yet applied redaction(s).\nThe marked content is still completely in the document!\n\nYes = redact permanently now and then save\nNo = save, the marks remain only marks (content readable)\nCancel = do not save',
    'Keine Suchtreffer zum Schwärzen.': 'No search results to redact.',
    'Hier gibt es nichts zu entfernen.': 'There is nothing to remove here.',
    'Keine Treffer zum Markieren.': 'No results to mark.',
    '%d Treffer markiert.': '%d results marked.',
    'Alle gespeicherten Daten wurden gelöscht.': 'All stored data has been deleted.',
    'Neues Dokument': 'New document',
    'Strg+Z / Strg+Y': 'Ctrl+Z / Ctrl+Y',
    'Rückgängig / Wiederholen': 'Undo / Redo',
    'Ausgewähltes Textfeld/Formel bzw. ausgewählten Text kopieren': 'Copy the selected text box/formula or selected text',
    'Kopiertes Textfeld/Formel bzw. Bild aus der Zwischenablage einfügen': 'Paste the copied text box/formula or image from the clipboard',
    'Klick, dann tippen': 'Click, then type',
    'Direkt auf der Seite schreiben (Esc/Klick daneben = fertig)': 'Write directly on the page (Esc/click elsewhere = done)',
    'Strg+F, F3, Shift+F3': 'Ctrl+F, F3, Shift+F3',
    'Suchen, nächster/vorheriger Treffer': 'Search, next/previous result',
    'Auswählen': 'Select',
    'Doppelklick, Enter': 'Double-click, Enter',
    'Bearbeiten (Textfeld/Formel)': 'Edit (text box/formula)',
    'Ausgewähltes Objekt löschen': 'Delete the selected object',
    'Rand/Ecke ziehen': 'Drag edge/corner',
    'Grösse ändern': 'Resize',
    'Pfeiltasten (Shift = 10 pt)': 'Arrow keys (Shift = 10 pt)',
    'Fein verschieben': 'Move precisely',
    'Schrift bzw. Bild grösser/kleiner': 'Larger/smaller font or image',
    'Auswahl aufheben': 'Clear selection',
    'Strg+Pos1 / Strg+Ende': 'Ctrl+Home / Ctrl+End',
    'Ganz nach vorne / hinter den Text': 'Bring to front / behind the text',
    'Strg+Bild↑ / Strg+Bild↓': 'Ctrl+PgUp / Ctrl+PgDn',
    'Eine Ebene nach vorne / hinten': 'Forward / backward one layer',
    'Strg+B / Strg+I': 'Ctrl+B / Ctrl+I',
    'Fett / Kursiv': 'Bold / italic',
    'Strg+Shift+↑ / ↓': 'Ctrl+Shift+↑ / ↓',
    'Hoch- / Tiefstellen': 'Superscript / subscript',
    'Hoch-/Tiefstellen beim Tippen': 'Superscript/subscript while typing',
    'Strg+L / Strg+R': 'Ctrl+L / Ctrl+R',
    'Seite drehen': 'Rotate page',
    'J, über Text ziehen': 'J, drag over text',
    'Buchstaben zur Schwärzung markieren (zeichengenau, Vorschau)': 'Mark letters for redaction (character-exact, preview)',
    'Q, Bereich aufziehen': 'Q, drag an area',
    'Bereich zur Schwärzung markieren (Vorschau)': 'Mark area for redaction (preview)',
    'Markierte Bereiche endgültig schwärzen': 'Permanently redact marked areas',
    'Leere Seite einfügen': 'Insert blank page',
    'Seite nach oben / unten': 'Move page up / down',
    'Rechtsklick auf Seite (Reiter «Seiten»)': 'Right-click a page («Pages» tab)',
    'Seite(n) löschen': 'Delete page(s)',
    'Entf (in der Seitenübersicht)': 'Del (in the page overview)',
    'Gewählte Seite(n) löschen (mit Rückfrage)': 'Delete selected page(s) (with confirmation)',
    'Strg+Mausrad, Strg++ / Strg+−': 'Ctrl+mouse wheel, Ctrl++ / Ctrl+−',
    'Strg+0 / Strg+9': 'Ctrl+0 / Ctrl+9',
    'Breite / ganze Seite': 'Width / whole page',
    'Seitenleiste ein/aus': 'Sidebar on/off',
    'PyMuPDF %s / MuPDF %s (im isolierten PDF-Dienst%s)': 'PyMuPDF %s / MuPDF %s (in the isolated PDF service%s)',
    'PDF Editor nicht gestartet – Verstösse der Positivliste:\n  ': 'PDF Editor not started – allow-list violations:\n  ',
    'Der PDF Editor wurde nicht gestartet: Es ist eine nicht zugelassene oder veränderte Programmbibliothek geladen.\n\n%s\n\nBitte das Setup erneut ausführen. Ist die Datei Teil eines Sicherheitsprodukts, kann ein Administrator sie ausdrücklich zulassen (Dokumentation: «DLL-Positivliste»).': 'PDF Editor was not started: an unapproved or modified program library is loaded.\n\n%s\n\nPlease run the setup again. If the file is part of a security product, an administrator can explicitly allow it (documentation: «DLL allow-list»).',
    'Hinweis (Entwicklung): DLL-Positivliste: %s': 'Hint (development): DLL allow-list: %s',
    'Sicherheitswarnung: Die interne Netzwerksperre wirkt nicht vollständig (%s).\n\nDer PDF Editor sendet keine Daten; für eine garantierte Sperre bitte die Windows-Firewall-Regel aus der Dokumentation einrichten.': 'Security warning: the internal network block is not fully effective (%s).\n\nPDF Editor sends no data; for a guaranteed block please set up the Windows firewall rule from the documentation.',
    'FEHLER: %s': 'ERROR: %s',
    'Seite %d konnte nicht angezeigt werden (beschädigter Inhalt).': 'Page %d could not be displayed (damaged content).',
    'Ziehen = Grösse ändern': 'Drag = resize',
    '🛡 GESCHÜTZTE ANSICHT – nur lesen. Bearbeiten ist gesperrt, bis du es ausdrücklich aktivierst. Aktive Inhalte, Links und Anhänge werden nie ausgeführt oder geöffnet.\nGrund: ': '🛡 PROTECTED VIEW – read only. Editing is locked until you explicitly enable it. Active content, links and attachments are never executed or opened.\nReason: ',
    'Suchen (Strg+F)': 'Search (Ctrl+F)',
    '↔ Breite': '↔ Width',
    '⤢ Seite': '⤢ Page',
    'Aktiv: ': 'Active: ',
    'geändert': 'modified',
    '⬛ Anwenden (%d)': '⬛ Apply (%d)',
    '⬛  %d Bereich(e) zur Schwärzung markiert – noch NICHT geschwärzt. Der markierte Inhalt ist noch vollständig im Dokument.': '⬛  %d area(s) marked for redaction – NOT redacted yet. The marked content is still completely in the document.',
    '%s\n\nDer PDF-Dienst wurde beendet.': '%s\n\nThe PDF service was terminated.',
    'Das Bild konnte nicht verarbeitet werden.': 'The image could not be processed.',
    'Der PDF-Dienst ist nicht verfügbar.': 'The PDF service is not available.',
    '«%s» ist geschützt. Passwort:': '«%s» is protected. Password:',
    'Webadresse (Link)': 'Web address (link)',
    'Gesamtprüfung (PDF-Dienst nicht verfügbar)': 'Final check (PDF service not available)',
    'Bereinigung nicht bestätigt': 'Sanitizing not confirmed',
    '… und %d weitere': '… and %d more',
    'Geschwärzte Begriffe kommen noch vor:\n\n%s\n\nDort ebenfalls entfernen? (empfohlen)': 'Redacted terms still occur:\n\n%s\n\nRemove them there too? (recommended)',
    'Das Dokument enthält Schwärzungen. Vor der Weitergabe sollten auch versteckte Daten entfernt werden:': 'The document contains redactions. Before sharing, hidden data should also be removed:',
    'Die Schwärzung ist NICHT vollständig: geschwärzte Inhalte sind noch vorhanden:\n\n%s\n\nTrotzdem mit diesen Resten speichern?': 'The redaction is NOT complete: redacted content is still present:\n\n%s\n\nSave with these remnants anyway?',
    'Nicht gespeichert – die Schwärzung ist unvollständig.': 'Not saved – the redaction is incomplete.',
    'Abschlussprüfung (Ergebnis fehlt)': 'Final check (result missing)',
    'Gespeichert: %s\n\n%s': 'Saved: %s\n\n%s',
    '«%s» wurde seit dem Öffnen ausserhalb des PDF Editors geändert.\n\nTrotzdem überschreiben? (Mit «Nein» kannst du unter einem anderen Namen speichern.)': '«%s» was changed outside PDF Editor since it was opened.\n\nOverwrite anyway? (With «No» you can save under a different name.)',
    'Das Dokument enthält Schwärzungen.\n\nEmpfohlen: als NEUE Datei speichern – das Original «%s» bleibt unverändert.\n\nJa = als neue Datei speichern…\nNein = Original überschreiben\nAbbrechen = nicht speichern': 'The document contains redactions.\n\nRecommended: save as a NEW file – the original «%s» stays unchanged.\n\nYes = save as new file…\nNo = overwrite original\nCancel = do not save',
    'Speichern abgebrochen: %s': 'Saving cancelled: %s',
    'Speichern abgebrochen: Der geschützte PDF-Dienst ist nicht verfügbar (%s).': 'Saving cancelled: the protected PDF service is not available (%s).',
    'Speichern nicht möglich: %s': 'Cannot save: %s',
    'Fehler beim Speichern (%s).': 'Error while saving (%s).',
    'Passwortschutz beim nächsten Speichern entfernen?': 'Remove password protection on next save?',
    'Was soll mit %s geschehen?': 'What should happen with %s?',
    'Grosses Dokument: Es werden weniger Rückgängig-Schritte gespeichert, um Arbeitsspeicher zu sparen.': 'Large document: fewer undo steps are stored to save memory.',
    '%d Seite(n) eingefügt.': '%d page(s) inserted.',
    '%d Bild(er) als Seiten eingefügt.': '%d image(s) inserted as pages.',
    '%d Seite(n) gedreht.': '%d page(s) rotated.',
    '%d Seite(n) dupliziert.': '%d page(s) duplicated.',
    '%s löschen?': 'Delete %s?',
    '%s gelöscht.': '%s deleted.',
    'Nichts ausgewählt. Seiten löschen: Rechtsklick auf die Seite im Reiter «Seiten» → löschen.': 'Nothing selected. Delete pages: right-click the page in the «Pages» tab → delete.',
    '%s gelöscht (Strg+Z = rückgängig).': '%s deleted (Ctrl+Z = undo).',
    'Bildgrösse: %.0f × %.0f pt': 'Image size: %.0f × %.0f pt',
    'Schriftgrösse %.1f pt – Feld angepasst.': 'Font size %.1f pt – box adjusted.',
    'Bilder lassen sich noch nicht mit Strg+C kopieren – nur Textfelder und Formeln.': 'Images cannot be copied with Ctrl+C yet – only text boxes and formulas.',
    'Text kopiert (%d Zeichen).': 'Text copied (%d characters).',
    'Formularfeld «%s» – klicken zum Ausfüllen': 'Form field «%s» – click to fill in',
    'Dieser Feldtyp kann hier nicht ausgefüllt werden.': 'This field type cannot be filled in here.',
    '%s – Kommentar': '%s – comment',
    'Der Text dieser Seite überschreitet die Schutzgrenzen (extrem zerstückelt oder manipuliert) – Textblöcke sind hier nicht bearbeitbar. Textfelder können weiterhin hinzugefügt werden.': 'The text of this page exceeds the protection limits (extremely fragmented or manipulated) – text blocks cannot be edited here. Text boxes can still be added.',
    'Textblock gelöscht.': 'Text block deleted.',
    'Textblock geändert – er ist jetzt ein Textfeld und lässt sich verschieben.': 'Text block changed – it is now a text box and can be moved.',
    'Textfeld gelöscht.': 'Text box deleted.',
    'Textfeld geändert.': 'Text box changed.',
    'Formel skaliert (Schriftgrösse %.1f pt).': 'Formula scaled (font size %.1f pt).',
    'Bild eingefügt – ziehen = verschieben, Ecke = Grösse, Entf = löschen.': 'Image inserted – drag = move, corner = size, Del = delete.',
    'Unterschrift eingefügt – ziehen = verschieben, Ecke = Grösse.': 'Signature inserted – drag = move, corner = size.',
    'Stempel gesetzt – weiter klicken für mehr.': 'Stamp placed – keep clicking for more.',
    'Alle %d Schwärzungs-Markierungen entfernen? (Es wurde noch nichts geschwärzt.)': 'Remove all %d redaction marks? (Nothing has been redacted yet.)',
    'Schwärzungs-Markierungen entfernt.': 'Redaction marks removed.',
    'Endgültig schwärzen': 'Redact permanently',
    '✓ %d Anmerkung(en)/Formularfeld(er)/Link(s) entfernt': '✓ %d annotation(s)/form field(s)/link(s) removed',
    '✓ %d Bild(er): Pixel im Bereich entfernt': '✓ %d image(s): pixels in the area removed',
    '✓ %d Vektorgrafik(en) ragten über die Fläche hinaus und wurden ganz entfernt': '✓ %d vector graphic(s) extended beyond the area and were removed entirely',
    '✓ %d Alternativtext(e)/versteckte Daten der Seiten entfernt': '✓ %d alternative text(s)/hidden page data removed',
    '✓ Ausserhalb des Seiteninhalts entfernt: %s': '✓ Removed outside the page content: %s',
    '⚠ %d Fundstelle(n) der Suchbegriffe sind noch im Seitentext – bitte prüfen!': '⚠ %d occurrence(s) of the search terms are still in the page text – please check!',
    ' (inkl. %d Anmerkung(en)/Feld(er))': ' (incl. %d annotation(s)/field(s))',
    'Bereich geschwärzt und geprüft%s.': 'Area redacted and checked%s.',
    '%d Treffer für «%s» sind jetzt zur Schwärzung markiert (Vorschau, dunkel schraffiert).\n\nJetzt alle %d markierten Bereiche endgültig schwärzen? Der Inhalt wird entfernt – auch aus Metadaten, Lesezeichen, Kommentaren, Formularfeldern, Links und Anhängen.\n\nNein = Markierungen zuerst prüfen (später: «⬛ Anwenden»).': '%d results for «%s» are now marked for redaction (preview, dark hatched).\n\nRedact all %d marked areas permanently now? The content is removed – also from metadata, bookmarks, comments, form fields, links and attachments.\n\nNo = check the marks first (later: «⬛ Apply»).',
    '%d Treffer markiert – noch NICHT geschwärzt. Endgültig: «⬛ Anwenden» / Strg+Shift+Q.': '%d results marked – NOT redacted yet. Permanently: «⬛ Apply» / Ctrl+Shift+Q.',
    'Formularfeld «%s» erstellt – im Lesemodus anklicken zum Ausfüllen.': 'Form field «%s» created – click it in reading mode to fill it in.',
    'Seite %d hat keine Markierungen.': 'Page %d has no marks.',
    'Wasserzeichen auf %d Seite(n) eingefügt.': 'Watermark added to %d page(s).',
    'Seitenzahlen auf %d Seite(n) eingefügt.': 'Page numbers added to %d page(s).',
    '⤒ Ganz nach vorne (vor Text und Textfelder)\tStrg+Pos1': '⤒ Bring to front (above text and text boxes)\tCtrl+Home',
    '↑ Eine Ebene nach vorne\tStrg+Bild↑': '↑ Forward one layer\tCtrl+PgUp',
    '↓ Eine Ebene nach hinten\tStrg+Bild↓': '↓ Backward one layer\tCtrl+PgDn',
    '⤓ Hinter den Text (ganz nach hinten)\tStrg+Ende': '⤓ Behind the text (send to back)\tCtrl+End',
    'Ein unerwarteter Fehler ist aufgetreten (%s).\n\nDas Programm läuft weiter. Bitte speichere deine Arbeit unter einem neuen Namen.': 'An unexpected error occurred (%s).\n\nThe program keeps running. Please save your work under a new name.',
    'Sicherheitswarnung: Der Programmordner des PDF Editors ist nicht schreibgeschützt (%s). Andere Programme dieses Benutzers könnten Programmdateien verändern. Bitte mit packaging/linux/install.sh nach /opt/pdf-editor installieren (root-eigen).': 'Security warning: the PDF Editor program folder is not write-protected (%s). Other programs of this user could modify program files. Please install with packaging/linux/install.sh to /opt/pdf-editor (root-owned).',
    '⚠ Programmordner beschreibbar': '⚠ Program folder writable',
    'Grösse: %.0f × %.0f pt': 'Size: %.0f × %.0f pt',
    '%s: Klick = auswählen (Entf = löschen) · %sziehen = verschieben%s': '%s: click = select (Del = delete) · %sdrag = move%s',
    '%s ausgewählt – Entf = löschen · %sziehen = verschieben · Rand/Ecke = Grösse · + / − = %s · Pfeiltasten = fein verschieben': '%s selected – Del = delete · %sdrag = move · edge/corner = size · + / − = %s · arrow keys = move precisely',
    'Text einfügen': 'Insert text',
    'Leere Seite': 'Blank page',
    'Markierungen weg': 'Remove marks',
    'Seite %d / %d': 'Page %d / %d',
    '🖼 Bild…': '🖼 Image…',
    '📋 Bild aus Zwischenablage (Strg+V)': '📋 Image from clipboard (Ctrl+V)',
    '✍ Unterschrift…': '✍ Signature…',
    'Eigener Text…': 'Custom text…',
    'Eigene Farbe…': 'Custom color…',
    '%s\n\nDer PDF-Dienst konnte nicht neu gestartet werden (%s). Das Dokument wurde geschlossen; die Datei auf der Festplatte ist unverändert.': '%s\n\nThe PDF service could not be restarted (%s). The document was closed; the file on disk is unchanged.',
    ' (vorher Frage zum Speichern der Änderungen)': ' (asks first whether to save the changes)',
    '«%s» kann nicht geöffnet werden.\n\n%s': '«%s» cannot be opened.\n\n%s',
    'Liste leeren': 'Clear list',
    'Prüfung der gespeicherten Datei: %s': 'Check of the saved file: %s',
    'Die Prüfung der gespeicherten Datei ist nicht möglich (Sandbox: %s).': 'The check of the saved file is not possible (sandbox: %s).',
    'Die gespeicherte Datei enthält noch Inhalte, die beim Bereinigen entfernt werden sollten:\n\n%s\n\nTrotzdem speichern? (Die Datei gilt dann NICHT als bereinigt.)': 'The saved file still contains content that should have been removed when sanitizing:\n\n%s\n\nSave anyway? (The file will then NOT count as sanitized.)',
    'Die Bereinigung der gespeicherten Datei ist nicht bestätigt. Sie wurde NICHT gespeichert; die vorhandene Datei ist unverändert.': 'Sanitizing of the saved file is not confirmed. It was NOT saved; the existing file is unchanged.',
    'Die gespeicherte Datei enthält noch geschwärzte Inhalte (%s). Sie wurde NICHT gespeichert; die vorhandene Datei ist unverändert.': 'The saved file still contains redacted content (%s). It was NOT saved; the existing file is unchanged.',
    'Die gespeicherte Datei konnte nicht vollständig geprüft werden (%s). Sie wurde NICHT gespeichert; die vorhandene Datei ist unverändert.': 'The saved file could not be checked completely (%s). It was NOT saved; the existing file is unchanged.',
    'Die Begriffe konnten nicht überall entfernt werden. Es wurde nichts geändert.': 'The terms could not be removed everywhere. Nothing was changed.',
    'Speichern abgebrochen: %s\n\nDie vorhandene Datei wurde nicht verändert.': 'Saving cancelled: %s\n\nThe existing file was not changed.',
    'Gespeichert: %s\n\nVorher: %.1f MB\nNachher: %.1f MB (%d %% kleiner)': 'Saved: %s\n\nBefore: %.1f MB\nAfter: %.1f MB (%d %% smaller)',
    '%d Datei(en) existieren bereits im Zielordner (z. B. «%s»).\n\nÜberschreiben?': '%d file(s) already exist in the target folder (e.g. «%s»).\n\nOverwrite?',
    'PDF hier einfügen…': 'Insert PDF here…',
    '%s – Seite %d': '%s – page %d',
    'Das ausgewählte %s ist nicht sichtbar (Seite %d) – nichts gelöscht.': 'The selected %s is not visible (page %d) – nothing deleted.',
    '%s kopiert – Strg+V fügt es ein.': '%s copied – Ctrl+V pastes it.',
    'Der Text dieser Seite konnte nicht ausgewertet werden – Textblöcke sind hier nicht bearbeitbar.': 'The text of this page could not be analyzed – text blocks cannot be edited here.',
    'An dieser Stelle wurde kein bearbeitbarer Text gefunden. (Gescannte PDFs enthalten Bilder statt Text.)': 'No editable text was found here. (Scanned PDFs contain images instead of text.)',
    'Hinweis: Die Schrift enthält nicht alle Zeichen (%s) – Doppelklick auf das Feld, um eine andere Schrift zu wählen.': 'Note: the font does not contain all characters (%s) – double-click the box to choose another font.',
    'Feld angepasst – der Text braucht %.0f pt Höhe, das Feld wurde entsprechend verlängert.': 'Box adjusted – the text needs %.0f pt of height, the box was extended accordingly.',
    'Feldgrösse geändert (%.0f × %.0f pt%s).': 'Box size changed (%.0f × %.0f pt%s).',
    'Nicht markiert.\n\n%s': 'Not marked.\n\n%s',
    '%d markierte(n) Bereich(e) auf %d Seite(n) endgültig schwärzen?\n\nDer Inhalt wird aus dem Dokument ENTFERNT – nicht nur überdeckt:\n• Text, auch unsichtbarer Text und Texterkennungs-Schichten\n• Bildpixel im Bereich\n• Vektorgrafiken im Bereich (ragen sie hinaus: ganz)\n• Kommentare, Anmerkungen, Formularfelder und Links, die den Bereich berühren\n• Alternativtexte, Vorschaubild und private Daten der betroffenen Seiten%s\n\nDanach wird jede Seite geprüft. In der Datei wird es beim Speichern endgültig (die Datei wird vollständig neu geschrieben und nochmals geprüft); bis dahin ist Strg+Z möglich.': 'Permanently redact %d marked area(s) on %d page(s)?\n\nThe content is REMOVED from the document – not just covered:\n• Text, including invisible text and OCR layers\n• Image pixels in the area\n• Vector graphics in the area (if they extend beyond: entirely)\n• Comments, annotations, form fields and links touching the area\n• Alternative texts, thumbnail and private data of the affected pages%s\n\nThen every page is checked. In the file it becomes final when saving (the file is rewritten completely and checked again); until then Ctrl+Z is possible.',
    '📋 Bild aus Zwischenablage einfügen': '📋 Paste image from clipboard',
    'Text hier hinzufügen…': 'Add text here…',
    'Formel hier einfügen…': 'Insert formula here…',
    'Notiz hier hinzufügen…': 'Add note here…',
    ' 0 Treffer': ' 0 results',
    ', ohne PDF-JavaScript': ', without PDF JavaScript',
    ', MIT PDF-JavaScript – nur Entwicklung': ', WITH PDF JavaScript – development only',
    'Geschwärzte Fläche': 'Redacted area',
    'den %d PDFs': 'the %d PDFs',
    '«%s» wird nicht eingefügt:\n%s': '«%s» is not inserted:\n%s',
    '🗑 %s löschen': '🗑 Delete %s',
    'Diese Schwärzungs-Markierung entfernen': 'Remove this redaction mark',
    'Kommentar bearbeiten…': 'Edit comment…',
    'Schrift grösser (+)': 'Larger font (+)',
    'Schrift kleiner (−)': 'Smaller font (−)',
    '🗑 Löschen (Entf)': '🗑 Delete (Del)',
    'Diesen Textblock bearbeiten…': 'Edit this text block…',
    'Sehr viele Treffer – nur die ersten %d werden angezeigt.': 'Very many results – only the first %d are shown.',
    ' · Rand/Ecke = Grösse': ' · edge/corner = size',
    'Schrift grösser/kleiner': 'Larger/smaller font',
    'grösser/kleiner': 'larger/smaller',
    '⬛ Markierte Bereiche endgültig schwärzen… (%d)': '⬛ Permanently redact marked areas… (%d)',
    '✎ Textfeld bearbeiten…': '✎ Edit text box…',
    '✎ Formel bearbeiten…': '✎ Edit formula…',
    'Grösser (+)': 'Larger (+)',
    'Kleiner (−)': 'Smaller (−)',
    ', Schrift %.1f pt': ', font %.1f pt',
    '\n• Begriff(e) %s auch in Metadaten, Lesezeichen, Kommentaren, Feldern, Links und Anhängen': '\n• Term(s) %s also in metadata, bookmarks, comments, fields, links and attachments',
    'Hochzahl – beliebig: x^y, x^{n+1}, e^{-x}': 'Superscript – any: x^y, x^{n+1}, e^{-x}',
    'Tiefzahl – beliebig: a_n, a_{ij}, x_{i+1}': 'Subscript – any: a_n, a_{ij}, x_{i+1}',
    'Tief- und Hochzahl: x_i^2, x_{n}^{k}': 'Subscript and superscript: x_i^2, x_{n}^{k}',
    'n-te Wurzel': 'nth root',
    'kleiner gleich': 'less than or equal',
    'grösser gleich': 'greater than or equal',
    'ungefähr': 'approximately',
    'Element von': 'element of',
    'partielle Ableitung': 'partial derivative',
    'normaler Text in der Formel': 'normal text in the formula',
    'Matrix / Vektor (auch bmatrix, vmatrix, cases)': 'Matrix / vector (also bmatrix, vmatrix, cases)',
    'Dach (auch \\bar, \\vec, \\tilde, \\dot)': 'Hat (also \\bar, \\vec, \\tilde, \\dot)',
    'ZUR INFO': 'FOR INFORMATION',
    'Alle Seiten': 'All pages',
    'Aktuelle / ausgewählte Seite(n)': 'Current / selected page(s)',
    'Unten mittig': 'Bottom center',
    'Unten rechts': 'Bottom right',
    'Unten links': 'Bottom left',
    'Oben mittig': 'Top center',
    'Oben rechts': 'Top right',
    'Oben links': 'Top left',
    'Mehrzeiliges Textfeld': 'Multi-line text box',
    'Kontrollkästchen': 'Checkbox',
    'Auswahlliste (Dropdown)': 'Selection list (dropdown)',
    'Farbe wählen': 'Choose color',
    'Fett (Strg+B)': 'Bold (Ctrl+B)',
    'Kursiv (Strg+I)': 'Italic (Ctrl+I)',
    'Hochgestellt – beliebiger Text (Strg+Shift+↑)\nText markieren + Knopf, oder Knopf + weiterschreiben': 'Superscript – any text (Ctrl+Shift+↑)\nSelect text + button, or button + keep typing',
    'Tiefgestellt – beliebiger Text (Strg+Shift+↓)\nText markieren + Knopf, oder Knopf + weiterschreiben': 'Subscript – any text (Ctrl+Shift+↓)\nSelect text + button, or button + keep typing',
    'Schnelleingabe mit ^ und _': 'Quick input with ^ and _',
    'Direkt im Text tippen:\n  x^y   x^12   e^-x   →  hochgestellt bis zum Leerzeichen\n  a_n   a_i2         →  tiefgestellt bis zum Leerzeichen\n  x^{a + b}   a_{n+1}  →  bis zur Klammer } (auch mit Leerzeichen)\n  ^^ bzw. __         →  das Zeichen selbst\nGilt auch beim Einfügen von Text wie x^{2} oder a_{ij}.': 'Direct typing in the text:\n  x^y   x^12   e^-x   →  superscript up to the space\n  a_n   a_i2         →  subscript up to the space\n  x^{a + b}   a_{n+1}  →  up to the closing brace } (spaces allowed)\n  ^^ or __         →  the character itself\nAlso applies when pasting text like x^{2} or a_{ij}.',
    'Beliebiger Text – alle Sprachen und Sonderzeichen möglich (z. B. € ✓ → 中文 العربية Ελληνικά 😀).\nHoch-/Tiefstellen beliebig: x^y  x^{n+1}  a_n  a_{i,j}  e^-x  (Leerzeichen beendet)': 'Any text – all languages and special characters possible (e.g. € ✓ → 中文 العربية Ελληνικά 😀).\nAny superscript/subscript: x^y  x^{n+1}  a_n  a_{i,j}  e^-x  (a space ends it)',
    'Grösse:': 'Size:',
    'Danach mit der Maus: Klick = auswählen, ziehen = verschieben, Rand/Ecke = breiter/länger, Doppelklick = wieder bearbeiten, Entf = löschen.': 'Afterwards with the mouse: click = select, drag = move, edge/corner = wider/longer, double-click = edit again, Del = delete.',
    'Beispiel:  s = \\frac{4.08 - 2.24}{4.08} \\approx 0.45     oder     \\mu_1 = (3, 0)     oder     a^2 + b^2 = c^2': 'Example:  s = \\frac{4.08 - 2.24}{4.08} \\approx 0.45     or     \\mu_1 = (3, 0)     or     a^2 + b^2 = c^2',
    'Hochzahl  x^y  x^{n+1}   ·   Tiefzahl  a_n  a_{ij}   ·   Bruch  \\frac{a}{b}   ·   Wurzel  \\sqrt{x}   ·   Klammern  \\left( … \\right)   ·   Text  \\text{…}   ·   neue Zeile  \\\\   ·   Abstand  \\,  \\quad  (Leerzeichen setzt die Formel selbst)': 'Superscript  x^y  x^{n+1}   ·   Subscript  a_n  a_{ij}   ·   Fraction  \\frac{a}{b}   ·   Root  \\sqrt{x}   ·   Brackets  \\left( … \\right)   ·   Text  \\text{…}   ·   new line  \\\\   ·   Spacing  \\,  \\quad  (the formula sets spaces itself)',
    'Kommentar eingeben…': 'Enter comment…',
    'Hier unterschreiben (mit Maus, Stift oder Touch)': 'Sign here (with mouse, pen or touch)',
    'Löschen': 'Clear',
    'Bild laden…': 'Load image…',
    'Für später speichern (verschlüsselt)': 'Save for later (encrypted)',
    'Unterschrift als Bild': 'Signature as image',
    'Bilder (*.png *.jpg *.jpeg *.bmp *.gif)': 'Images (*.png *.jpg *.jpeg *.bmp *.gif)',
    'Wasserzeichen hinzufügen': 'Add watermark',
    ' % Deckkraft': ' % opacity',
    'Hinter dem Seiteninhalt (Text bleibt gut lesbar)': 'Behind the page content (text stays readable)',
    'Hinzufügen': 'Add',
    'Seitenzahlen / Kopf- und Fusszeile': 'Page numbers / header and footer',
    'Seite {n} von {total}': 'Page {n} of {total}',
    '{n} = Seitenzahl, {total} = Gesamtzahl, {datum} = heutiges Datum, {datei} = Dateiname': "{n} = page number, {total} = total count, {date} = today's date, {file} = file name",
    ' pt Rand': ' pt margin',
    'Erste Seite auslassen (z. B. Deckblatt)': 'Skip first page (e.g. cover page)',
    'Zählung:': 'Numbering:',
    'Mit Passwort schützen': 'Protect with password',
    'Passwort zum Öffnen:': 'Password to open:',
    'optional – nötig, damit Einschränkungen wirken': 'optional – required for restrictions to take effect',
    'Drucken erlauben': 'Allow printing',
    'Text kopieren erlauben': 'Allow copying text',
    'Bearbeiten und Kommentieren erlauben': 'Allow editing and commenting',
    'Geschützte Kopie speichern…': 'Save protected copy…',
    'Formularfeld hinzufügen': 'Add form field',
    'Optionen mit ; trennen, z. B. Ja;Nein;Vielleicht': 'Separate options with ;, e.g. Yes;No;Maybe',
    'Schriftgrösse:': 'Font size:',
    'Datenschutz & gespeicherte Daten': 'Privacy & stored data',
    'Der PDF Editor arbeitet vollständig offline: Er sendet keine Daten, hat keine Telemetrie und prüft nicht automatisch auf Updates.\n\nLokal gespeichert wird nur Folgendes:': 'PDF Editor works completely offline: it sends no data, has no telemetry and does not check for updates automatically.\n\nOnly the following is stored locally:',
    'Verlauf löschen': 'Clear history',
    'Zuletzt geöffnete Dateien:': 'Recently opened files:',
    'Verlauf führen': 'Keep history',
    'Unterschrift löschen': 'Delete signature',
    'Alles löschen und zurücksetzen': 'Delete everything and reset',
    '0 Einträge': '0 entries',
    'Tastenkürzel': 'Keyboard shortcuts',
    '🔍 Suchen, z. B. «Seite» oder «Strg+S»…': '🔍 Search, e.g. «Page» or «Ctrl+S»…',
    'Dokumenteigenschaften und XMP-Metadaten': 'Document properties and XMP metadata',
    'Titel, Autor, Stichwörter, Programm, Erstellungsdaten …': 'Title, author, keywords, program, creation dates …',
    'JavaScript und automatische Aktionen': 'JavaScript and automatic actions',
    'Aktionen beim Öffnen, Programmstart, Formular-Übermittlung, Sprünge in andere Dateien': 'Actions on open, program start, form submission, jumps to other files',
    'Eingebettete Dateien und Dateianhänge': 'Embedded files and attachments',
    'Angehängte Dateien werden vom PDF Editor nie geöffnet; ihr Inhalt kann nicht geprüft werden': 'Attached files are never opened by PDF Editor; their content cannot be checked',
    'Gespeicherte Miniaturansichten der Seiten (können alten Inhalt zeigen)': 'Stored page thumbnails (may show old content)',
    'Alle Links': 'All links',
    'Webadressen und Sprünge – nur wählen, wenn Links nicht gebraucht werden': 'Web addresses and jumps – only choose if links are not needed',
    'Unsichtbarer Text': 'Invisible text',
    'z. B. Texterkennung (OCR) bei gescannten Seiten – danach ist der Scan nicht mehr durchsuchbar': 'e.g. text recognition (OCR) on scanned pages – afterwards the scan is no longer searchable',
    'Nicht bereinigen': 'Do not sanitize',
    '  Farbe:': '  Color:',
    'Schrift automatisch verkleinern, wenn der Text nicht ins Feld passt': 'Shrink text automatically if it does not fit in the box',
    'Text löschen': 'Delete text',
    'Der Text ist zu lang (höchstens %d Zeichen).': 'The text is too long (at most %d characters).',
    'Vorschau erscheint hier': 'Preview appears here',
    '(keine Vorschau)': '(no preview)',
    'Gespeicherte Unterschrift verwenden': 'Use saved signature',
    'Für später speichern (im Schlüsselbund)': 'Save for later (in the keychain)',
    'Wird im Schlüsselbund deines Benutzerkontos gespeichert (KWallet, GNOME-Schlüsselbund …) und kann unter Datei → Datenschutz gelöscht werden.': 'Stored in the keychain of your user account (KWallet, GNOME Keyring …) and can be deleted under File → Privacy.',
    'Bitte zuerst unterschreiben oder ein Bild laden.': 'Please sign first or load an image.',
    'Platzhalter: {n}  {total}  {datum}  {datei}': 'Placeholders: {n}  {total}  {date}  {file}',
    'Beginnen mit:': 'Start with:',
    'Verschlüsselung: AES-256. Das Passwort kann nicht wiederhergestellt werden!': 'Encryption: AES-256. The password cannot be recovered!',
    'Bitte ein Passwort eingeben.': 'Please enter a password.',
    'Die Passwörter stimmen nicht überein.': 'The passwords do not match.',
    '%d Einträge': '%d entries',
    'Design, Farben, Linienstärke': 'Design, colors, line width',
    'Verlauf, gespeicherte Unterschrift und alle Einstellungen löschen?': 'Delete history, saved signature and all settings?',
    '   Hintergrund:': '   Background:',
    'Die Formel kann nicht gesetzt werden.': 'The formula cannot be set.',
    '…oder neu unterschreiben:': '…or sign anew:',
    'Nicht verfügbar: Unter Linux braucht das Speichern einen Schlüsselbund (Secret Service) und das Programm «secret-tool» (Paket libsecret-tools bzw. libsecret). Ohne Schlüsselbund wird nichts gespeichert.': 'Not available: on Linux, saving needs a keychain (Secret Service) and the program «secret-tool» (package libsecret-tools or libsecret). Without a keychain nothing is saved.',
    'Wird verschlüsselt nur für dein Windows-Konto gespeichert und kann unter Datei → Datenschutz gelöscht werden.': 'Stored encrypted for your Windows account only and can be deleted under File → Privacy.',
    'gespeichert (Schlüsselbund)': 'saved (keychain)',
    'gespeichert (verschlüsselt)': 'saved (encrypted)',
    'Speicherorte:\n• Einstellungen: Registry HKEY_CURRENT_USER\\Software\\Timo\\PDF Editor\n• Dateien: %s': 'Storage locations:\n• Settings: registry HKEY_CURRENT_USER\\Software\\Timo\\PDF Editor\n• Files: %s',
    'Speicherorte:\n• Einstellungen: %s\n• Dateien: %s\n• Unterschrift: Schlüsselbund (Secret Service), sofern verfügbar': 'Storage locations:\n• Settings: %s\n• Files: %s\n• Signature: keychain (Secret Service), if available',
    'Gefunden: ': 'Found: ',
    'Weitere Farben…': 'More colors…',
    'Diese Zeichen kann keine installierte Schrift darstellen: ': 'No installed font can display these characters: ',
    'Die Unterschrift konnte nicht verschlüsselt gespeichert werden und wird deshalb nicht gespeichert.': 'The signature could not be stored encrypted and is therefore not saved.',
    'Notiz löschen': 'Delete note',
    '\n\nUnter Linux: Ist der Schlüsselbund gesperrt oder nicht vorhanden? (KWallet, GNOME-Schlüsselbund)': '\n\nOn Linux: is the keychain locked or missing? (KWallet, GNOME Keyring)',
    'Eine Klammer «{» wird nicht geschlossen.': 'A bracket «{» is not closed.',
    'Die Formel ist zu tief verschachtelt.': 'The formula is nested too deeply.',
    'Nach \\text wird «{» erwartet.': '«{» is expected after \\text.',
    'Nach \\left bzw. \\right fehlt die Klammer.': 'The bracket after \\left or \\right is missing.',
    '\\end ohne passendes \\begin.': '\\end without matching \\begin.',
    '\\right ohne passendes \\left.': '\\right without matching \\left.',
    'Unbekannter Befehl «\\%s».': 'Unknown command «\\%s».',
    'Unerwartetes Zeichen «%s» (Position %d).': 'Unexpected character «%s» (position %d).',
    'Die Formel ist zu lang (höchstens %d Zeichen).': 'The formula is too long (at most %d characters).',
    'Hier wird «{» erwartet (Position %d).': '«{» is expected here (position %d).',
    'Unbekannte Umgebung «%s» (erlaubt: %s).': 'Unknown environment «%s» (allowed: %s).',
    'Zu viele schliessende Klammern «}» (Position %d).': 'Too many closing braces «}» (position %d).',
    'Nach «%s» fehlt etwas.': 'Something is missing after «%s».',
    'Die Matrix ist zu gross (höchstens %d Zeilen, %d Spalten).': 'The matrix is too large (at most %d rows, %d columns).',
    '«[» bei \\sqrt wird nicht geschlossen.': '«[» after \\sqrt is not closed.',
    'Nach \\%s fehlt das Zeichen.': 'The character after \\%s is missing.',
    'Nach \\%s fehlt der Inhalt.': 'The content after \\%s is missing.',
    'Zu \\left fehlt das passende \\right.': 'The matching \\right for \\left is missing.',
    'Nach «%s» fehlt etwas (Position %d).': 'Something is missing after «%s» (position %d).',
    'Doppelte Hochzahl – mit {…} gruppieren, z. B. x^{ab}.': 'Double superscript – group with {…}, e.g. x^{ab}.',
    'Doppelte Tiefzahl – mit {…} gruppieren, z. B. x_{ab}.': 'Double subscript – group with {…}, e.g. x_{ab}.',
    'Zu \\begin{%s} fehlt das \\end{%s}.': 'The \\end{%s} for \\begin{%s} is missing.',
    '\\begin{%s} wird nicht mit \\end{%s} geschlossen.': '\\begin{%s} is not closed with \\end{%s}.',
    'Klassisch (bisherige Oberfläche)': 'Classic (previous interface)',
    'Zwei Werkzeugleisten oben, Seitenleiste links.': 'Two toolbars at the top, sidebar on the left.',
    'Zwei Werkzeugleisten oben (Seitenleiste links)': 'Two toolbars at the top (sidebar on the left)',
    'Die bisherige Oberfläche: Menü, Werkzeugleisten, Seitenleiste.': 'The previous interface: menu, toolbars, sidebar.',
    'Büro-Leiste mit Reitern': 'Office ribbon with tabs',
    'Reiter Lesen · Bearbeiten · Kommentieren · Seiten · Schützen, grosse Knöpfe.': 'Tabs Read · Edit · Comment · Pages · Protect, large buttons.',
    'Werkzeugleiste links + Eigenschaften': 'Toolbar on the left + properties',
    'Senkrechte Werkzeugleiste und rechts ein Eigenschaften-Bereich.': 'Vertical toolbar and a properties panel on the right.',
    'Kompakt mit Befehlssuche': 'Compact with command search',
    'Kompakte Leiste mit Tastenbuchstaben, Befehlssuche mit Strg+K.': 'Compact bar with key letters, command search with Ctrl+K.',
    'Pillen – Limette': 'Pills – Lime',
    'Runde, schwebende Leisten in Limette; Betriebsarten unten.': 'Round, floating bars in lime; modes at the bottom.',
    'Pillen – Rosa': 'Pills – Pink',
    'Runde, schwebende Leisten in Rosa und Lila.': 'Round, floating bars in pink and purple.',
    'Markierung': 'Highlight',
    'Unterstrichen': 'Underlined',
    'Durchgestrichen': 'Struck out',
    'Wellenlinie': 'Squiggly',
    'Notiz': 'Note',
    'Textkommentar': 'Text comment',
    'Freihand': 'Freehand',
    'Rechteck': 'Rectangle',
    'Ellipse': 'Ellipse',
    'Linie': 'Line',
    'Polygon': 'Polygon',
    'Polylinie': 'Polyline',
    'Dateianhang': 'File attachment',
    'Formel': 'Formula',
    'Markieren': 'Highlight',
    'Unterstreichen': 'Underline',
    'Durchstreichen': 'Strike out',
    'Pfeil': 'Arrow',
    'Unterschrift': 'Signature',
    'Stempel': 'Stamp',
    'Gelb': 'Yellow',
    'Blau': 'Blue',
    'Orange': 'Orange',
    'Rot': 'Red',
    'Schwarz': 'Black',
    'Violett': 'Purple',
    'Bild': 'Image',
    'Textfeld': 'Text box',
    'Seiten': 'Pages',
    'Lesezeichen': 'Bookmarks',
    'Kommentare': 'Comments',
    'Neu': 'New',
    'Speichern': 'Save',
    'Wiederholen': 'Redo',
    'Verkleinern': 'Zoom out',
    'Suchen': 'Search',
    'Datei': 'File',
    'Werkzeuge': 'Tools',
    'Lesen': 'Read',
    'Bearbeiten': 'Edit',
    'Kommentieren': 'Comment',
    'Text': 'Text',
    'Auswahl': 'Select',
    'Textfarbe': 'Text color',
    'Zeichnen': 'Draw',
    '&Datei': '&File',
    '&Bearbeiten': '&Edit',
    '&Seiten': '&Pages',
    '&Werkzeuge': '&Tools',
    '&Ansicht': '&View',
    'Design': 'Design',
    '&Hilfe': '&Help',
    'Farbe': 'Color',
    'Abbrechen': 'Cancel',
    'Komprimierung:': 'Compression:',
    'Seiten:': 'Pages:',
    'Stempeltext:': 'Stamp text:',
    'Feld': 'Field',
    'Hell': 'Light',
    'Dunkel': 'Dark',
    'PDF-Seiten dunkel – nur Anzeige': 'PDF pages dark – display only',
    'Schrift': 'Font',
    'Unbenannt': 'Untitled',
    'Beenden': 'Exit',
    # Meldungen aus PDF-Dienst, Speichern, Zwischenablage und geschützter Ansicht
    '<b>⬛ Zur Schwärzung markiert – noch NICHT geschwärzt</b><br>Der Inhalt ist noch vorhanden. Endgültig: Bearbeiten → Markierte Bereiche endgültig schwärzen (Strg+Shift+Q).<br>Markierung entfernen: Radierer oder Rechtsklick.': '<b>⬛ Marked for redaction – NOT yet redacted</b><br>The content is still there. To make it permanent: Edit → Permanently redact marked areas (Ctrl+Shift+Q).<br>Remove the mark: eraser or right-click.',
    'Textfeld/Bild': 'Text box/image',
    '<br>Sandbox: %s, %d Prüfungen bestanden': '<br>Sandbox: %s, %d checks passed',
    '<b>%s %s</b><br><br>PDFs lesen, bearbeiten, kommentieren, unterschreiben und Seiten verwalten.<br><br>PDF-Engine: %s': '<b>%s %s</b><br><br>Read, edit, comment and sign PDFs and manage pages.<br><br>PDF engine: %s',
    'Die Sprache wird nach einem Neustart des Programms geändert.': 'The language changes after restarting the program.',
    'keine': 'none',
    'Einstellung «Alle PDFs in geschützter Ansicht öffnen»': 'Setting «Open all PDFs in protected view»',
    'Datei stammt aus dem Internet oder einer nicht vertrauenswürdigen Quelle (%s)': 'The file comes from the internet or an untrusted source (%s)',
    'Datei liegt auf einem Netzwerkpfad': 'The file is on a network path',
    'Datei liegt in einem Ordner für temporäre Dateien oder E-Mail-Anhänge': 'The file is in a folder for temporary files or email attachments',
    'Aktive Inhalte erkannt (werden nicht ausgeführt): %s': 'Active content detected (will not be executed): %s',
    'Herkunftsmarkierung der Datei': 'origin mark of the file',
    'Datei liegt im Download-Ordner (Herkunft unbekannt)': 'The file is in the download folder (origin unknown)',
    'Der PDF-Dienst ist beschäftigt.': 'The PDF service is busy.',
    'Der PDF-Dienst läuft nicht.': 'The PDF service is not running.',
    'Die Daten sind zu gross für diese Aktion.': 'The data is too large for this action.',
    'Unerwartete Antwort des PDF-Dienstes (Begrüssung).': 'Unexpected answer from the PDF service (greeting).',
    'Die PDF-Engine enthält PDF-JavaScript (nicht die gehärtete Engine).': 'The PDF engine contains PDF JavaScript (not the hardened engine).',
    'Prüfungen vorhanden': 'checks present',
    'Sandbox nicht bestätigt: %s': 'Sandbox not confirmed: %s',
    'Ungültige Eingabe (%s).': 'Invalid input (%s).',
    'Der PDF-Dienst wurde unerwartet beendet oder hat ungültig geantwortet (%s). Die Datei hat die PDF-Engine möglicherweise zum Absturz gebracht.': 'The PDF service stopped unexpectedly or answered incorrectly (%s). The file may have crashed the PDF engine.',
    'Antwort passt nicht zur Anfrage': 'Answer does not match the request',
    'Fehlermeldung mit Binärteil': 'Error message with binary part',
    'Der PDF-Dienst hat die Sandbox-Prüfung nicht bestanden (%s).': 'The PDF service did not pass the sandbox check (%s).',
    'Verbindung zum PDF-Dienst unterbrochen (%s).': 'Connection to the PDF service lost (%s).',
    'Binärteil zu gross': 'Binary part too large',
    'Ungültige Antwort des PDF-Dienstes (%s) – Dienst beendet.': 'Invalid answer from the PDF service (%s) – service stopped.',
    'Der PDF-Dienst ist beim Start ausgefallen (%s).': 'The PDF service failed while starting (%s).',
    'Der PDF-Dienst hat nicht rechtzeitig geantwortet (über %d s) und wurde beendet. Die Datei ist möglicherweise manipuliert oder zu umfangreich.': 'The PDF service did not answer in time (over %d s) and was stopped. The file may be tampered with or too large.',
    'Netzwerkzugriff ist im PDF Editor deaktiviert.': 'Network access is disabled in PDF Editor.',
    'PDF Editor – gespeicherte Unterschrift': 'PDF Editor – saved signature',
    'Die Datei': 'The file',
    '_socket.connect (C-Ebene)': '_socket.connect (C level)',
    'Die Datei ist keine PDF (PDF-Kennung fehlt).': 'The file is not a PDF (PDF marker missing).',
    'Die Zwischendatei hat eine unerwartete Grösse.': 'The temporary file has an unexpected size.',
    'Die Zwischendatei wurde während der Prüfung verändert – Speichern abgebrochen. Die vorhandene Datei wurde nicht verändert.': 'The temporary file was changed during the check – saving cancelled. The existing file was not changed.',
    'Zieldatei schreibgeschützt': 'Target file is read-only',
    'Die Zwischendatei kann im Zielordner nicht angelegt werden.': 'The temporary file cannot be created in the target folder.',
    'PDF-Engine bereits in der Oberfläche geladen: %s': 'PDF engine already loaded in the user interface: %s',
    '%s ist leer.': '%s is empty.',
    '%s ist zu gross (%s). Erlaubt sind höchstens %s.': '%s is too large (%s). The maximum is %s.',
    'Die geschriebene Datei weicht von den erzeugten Daten ab.': 'The written file differs from the generated data.',
    'Die Zwischendatei wurde vor dem Ersetzen ausgetauscht – Speichern abgebrochen. Die vorhandene Datei wurde nicht verändert.': 'The temporary file was swapped before replacing – saving cancelled. The existing file was not changed.',
    'Die gespeicherte Datei wurde während des Speicherns von aussen verändert. Sie entspricht NICHT der geprüften Fassung – bitte erneut speichern.': 'The saved file was changed from outside while saving. It does NOT match the checked version – please save again.',
    'Die gespeicherte Datei konnte nach dem Ersetzen nicht bestätigt werden. Bitte erneut speichern und die Datei prüfen.': 'The saved file could not be confirmed after replacing. Please save again and check the file.',
    'Die Unterschrift': 'The signature',
    'Die Oberfläche darf die PDF-Engine nicht laden (%s). PDF-Verarbeitung nur im isolierten PDF-Dienst.': 'The user interface must not load the PDF engine (%s). PDF processing only in the isolated PDF service.',
    '%s ist nicht lesbar: %s': '%s cannot be read: %s',
    'Die Zieldatei kann nicht ersetzt werden (Windows-Fehler %d). Die vorhandene Datei wurde nicht verändert.': 'The target file cannot be replaced (Windows error %d). The existing file was not changed.',
    'Die Zwischendatei kann im Zielordner nicht angelegt werden (Windows-Fehler %d).': 'The temporary file cannot be created in the target folder (Windows error %d).',
    '%s ist zu gross.': '%s is too large.',
    'Zieldatei gesperrt oder schreibgeschützt (Windows-Fehler %d)': 'Target file locked or read-only (Windows error %d)',
    '%s (anderer Fehler: %s)': '%s (other error: %s)',
    '%s (Programmsperre nicht installiert)': '%s (program lock not installed)',
    'Zwischenablage: Bitmap-Kopf zu kurz.': 'Clipboard: bitmap header too short.',
    'Zwischenablage: Bild zu gross.': 'Clipboard: image too large.',
    'Zwischenablage: Bitmap-Farbtiefe wird nicht unterstützt.': 'Clipboard: bitmap colour depth is not supported.',
    'Zwischenablage: Bitmap-Farbtabelle ungültig.': 'Clipboard: invalid bitmap colour table.',
    'Zwischenablage: Bitmap-Kopf ungültig.': 'Clipboard: invalid bitmap header.',
    'Die Zwischenablage ist gerade nicht verfügbar.': 'The clipboard is not available right now.',
    'Zwischenablage: Bitmap-Variante wird nicht unterstützt.': 'Clipboard: bitmap variant is not supported.',
    'Das Bild in der Zwischenablage ist zu gross oder leer.': 'The image in the clipboard is too large or empty.',
    'Das Bild in der Zwischenablage ist zu gross.': 'The image in the clipboard is too large.',
    'Fläche auf Seite': 'Area on page',
    'Datenströme': 'data streams',
    'Zu wenig Arbeitsspeicher für diese Aktion (Speichergrenze des PDF-Dienstes).': 'Not enough memory for this action (memory limit of the PDF service).',
    'Interner Fehler im PDF-Dienst (%s).': 'Internal error in the PDF service (%s).',
    'Netzwerksperre im Programm': 'Network lock in the program',
    'Kein Qt im PDF-Dienst': 'No Qt in the PDF service',
    'Kein Dokument geöffnet.': 'No document open.',
    'Das Dokument ist zu gross geworden.': 'The document has become too large.',
    'Ungültige Seitenzahl.': 'Invalid page number.',
    'Die Datei würde zu gross.': 'The file would become too large.',
    'Prüfung fehlgeschlagen: gespeicherte Datei lässt sich nicht entsperren.': 'Check failed: the saved file cannot be unlocked.',
    'Seite hat keine Fläche.': 'The page has no area.',
    'Ungültige Textfeld-Daten.': 'Invalid text box data.',
    'Bilddaten unvollständig.': 'Image data incomplete.',
    'Ungültige Seitenauswahl.': 'Invalid page selection.',
    'Zu viele Seiten.': 'Too many pages.',
    'Leere Fläche.': 'Empty area.',
    'Die Anmerkung wurde nicht gefunden.': 'The annotation was not found.',
    'Das Formularfeld wurde nicht gefunden.': 'The form field was not found.',
    'Das Textfeld wurde nicht gefunden.': 'The text box was not found.',
    'Das Objekt wurde nicht gefunden.': 'The object was not found.',
    'Das Bild wurde nicht gefunden.': 'The image was not found.',
    'Keine Schwärzungs-Markierungen vorhanden.': 'There are no redaction marks.',
    'Daten zu gross.': 'Data too large.',
    'Engine-Kommandozeile nicht im Programm (CVE-2026-82035)': 'Engine command line not included in the program (CVE-2026-82035)',
    'nicht geladen': 'not loaded',
    'Seite %d gibt es nicht.': 'Page %d does not exist.',
    'Zu viele Seiten (höchstens %d).': 'Too many pages (at most %d).',
    'Die Schriftdatei ist ungültig.': 'The font file is invalid.',
    'Der gespeicherte Bearbeitungsstand ist ungültig.': 'The saved editing state is invalid.',
    'Prüfung fehlgeschlagen: gespeicherte Datei lässt sich nicht öffnen.': 'Check failed: the saved file cannot be opened.',
    'Prüfung fehlgeschlagen: Seitenzahl stimmt nicht (%d statt %d).': 'Check failed: wrong page count (%d instead of %d).',
    'Zusammen wären es mehr als %d Seiten.': 'Together there would be more than %d pages.',
    'Dieses Bild kann nicht umgeordnet werden (Stempel liegen immer oben).': 'This image cannot be reordered (stamps are always on top).',
    'nicht vorhanden': 'not present',
    'Formel zu gross.': 'Formula too large.',
    'Prüfung fehlgeschlagen: geschwärzte Fläche auf fehlender Seite %d.': 'Check failed: redacted area on missing page %d.',
    'Ergebnis zu gross.': 'Result too large.',
    '%s.__main__ (nicht prüfbar: %s)': '%s.__main__ (cannot be checked: %s)',
    'Gesamtprüfung (%s)': 'Overall check (%s)',
    'Ungültiger Wert für das Auswahlfeld.': 'Invalid value for the selection field.',
    'Dieser Feldtyp kann nicht ausgefüllt werden.': 'This field type cannot be filled in.',
    'Digitale Signaturfunktionen der PDF-Engine sind im PDF Editor gesperrt (CVE-2026-112036).': 'Digital signature functions of the PDF engine are locked in PDF Editor (CVE-2026-112036).',
    'Bildinhalte: %d Bildobjekt(e) in der Datei – Begriffe IN Bildern (z. B. eingescannter Text) sind ohne Texterkennung (OCR) nicht prüfbar': 'Image content: %d image object(s) in the file – terms INSIDE images (e.g. scanned text) cannot be checked without text recognition (OCR)',
    'Unbekannte Aktion (nicht vollständig überprüfbar)': 'Unknown action (cannot be fully checked)',
    'XFA-Formular (Skripte möglich, nicht unterstützt)': 'XFA form (scripts possible, not supported)',
    'Formular-Übermittlung': 'Form submission',
    'Sprung in andere Datei': 'Jump to another file',
    'Sprung in eingebettete Datei': 'Jump to embedded file',
    'Übermittlung': 'submission',
    'andere Datei': 'another file',
    'eingebettete Datei': 'embedded file',
    'Diese Textstelle lässt sich nicht genau schwärzen, ohne benachbarten Text mit zu entfernen (z. B. sehr enger Zeilenabstand oder überlappende Zeichen). Bitte «Bereich schwärzen» verwenden.': 'This text cannot be redacted precisely without also removing neighbouring text (e.g. very tight line spacing or overlapping characters). Please use «Redact area».',
    'Sicherheitsprüfung fehlgeschlagen: JavaScript der PDF-Engine ist noch aktiv. Die PDF wird nicht geöffnet.': 'Security check failed: JavaScript of the PDF engine is still active. The PDF will not be opened.',
    'Die Datei ist keine gültige PDF.': 'The file is not a valid PDF.',
    'Die PDF enthält keine Seiten.': 'The PDF contains no pages.',
    'Das Bild ist widersprüchlich aufgebaut (Grösse) und wird nicht verwendet.': 'The image is inconsistent (size) and will not be used.',
    'Das Bild hat eine zu hohe Auflösung.': 'The resolution of the image is too high.',
    'Bild konnte nicht umgewandelt werden.': 'The image could not be converted.',
    'Ungültige Bilddaten.': 'Invalid image data.',
    'Zur Schwärzung markiert – noch nicht angewendet': 'Marked for redaction – not yet applied',
    'Die Textauswahl konnte nicht eindeutig bestimmt werden.': 'The text selection could not be determined unambiguously.',
    'Alternativtexte/Anhänge': 'Alternative texts/attachments',
    'Die PDF wird beim Bereinigen zu gross.': 'The PDF becomes too large while cleaning.',
    'Die PDF lässt sich nicht verlustfrei neu schreiben.': 'The PDF cannot be rewritten without loss.',
    'Seitenzahl stimmt nach dem Optimieren nicht.': 'The page count is wrong after optimising.',
    'Die PDF ist beschädigt oder ungültig und kann nicht geöffnet werden.': 'The PDF is damaged or invalid and cannot be opened.',
    'Die PDF-Struktur ist beschädigt.': 'The PDF structure is damaged.',
    'Die PDF hat zu viele Seiten (%d, erlaubt: %d).': 'The PDF has too many pages (%d, allowed: %d).',
    'Die PDF ist zu komplex (%d Objekte, erlaubt: %d).': 'The PDF is too complex (%d objects, allowed: %d).',
    'Die eingebetteten Dateien der PDF sind beschädigt.': 'The embedded files of the PDF are damaged.',
    'Die PDF enthält zu viele eingebettete Dateien (%d, erlaubt: %d).': 'The PDF contains too many embedded files (%d, allowed: %d).',
    'Die eingebetteten Dateien der PDF sind zu gross (%s).': 'The embedded files of the PDF are too large (%s).',
    'Das Bild ist beschädigt und kann nicht gelesen werden.': 'The image is damaged and cannot be read.',
    'Die Schwärzung konnte nicht bestätigt werden: %s. Es wurde nichts geschwärzt.': 'The redaction could not be confirmed: %s. Nothing was redacted.',
    'anhänge': 'attachments',
    'Dateigrösse %s (Standard bis %s)': 'File size %s (default up to %s)',
    'Die Datei ist leer oder zu gross (höchstens %s).': 'The file is empty or too large (at most %s).',
    'Die PDF hat zu viele Lesezeichen (%d).': 'The PDF has too many bookmarks (%d).',
    'Sicherheitsprüfung fehlgeschlagen: JavaScript der PDF-Engine konnte nicht sicher abgeschaltet werden (%s). Die PDF wird nicht geöffnet.': 'Security check failed: JavaScript of the PDF engine could not be switched off safely (%s). The PDF will not be opened.',
    'Seite %d hat ungültige Abmessungen.': 'Page %d has invalid dimensions.',
    'Seite %d hat zu viele Anmerkungen (%d, erlaubt: %d).': 'Page %d has too many annotations (%d, allowed: %d).',
    'Die PDF hat zu viele Anmerkungen (über %d).': 'The PDF has too many annotations (over %d).',
    'Die gespeicherten Daten eines Textfelds im Bereich konnten nicht entfernt werden (%s). Es wurde nichts geschwärzt.': 'The stored data of a text box in the area could not be removed (%s). Nothing was redacted.',
    'Ein Datenstrom der PDF ist entpackt zu gross (über %s).': 'A data stream of the PDF is too large when unpacked (over %s).',
    'Ein Datenstrom der PDF kann nicht sicher gelesen werden (%s).': 'A data stream of the PDF cannot be read safely (%s).',
    'Multimedia-Anmerkungen konnten nicht entfernt werden (%s).': 'Multimedia annotations could not be removed (%s).',
    'Bereinigung nicht vollständig möglich (Objekt %d ist leer).': 'Complete cleaning is not possible (object %d is empty).',
    'Die PDF enthält zu viele Anhänge (über %d).': 'The PDF contains too many attachments (over %d).',
    'Seite %d hat zu viele Anmerkungen.': 'Page %d has too many annotations.',
    'Die PDF hat zu viele Formularfelder.': 'The PDF has too many form fields.',
    'Ein Formularfeld enthält einen zu langen Wert.': 'A form field contains a value that is too long.',
    'Seite %d ist beschädigt – die PDF kann nicht sicher angezeigt werden.': 'Page %d is damaged – the PDF cannot be displayed safely.',
    'Multimedia-Anmerkungen konnten nicht geprüft werden (Objekt %d: %s).': 'Multimedia annotations could not be checked (object %d: %s).',
    'Aktive Inhalte konnten nicht vollständig entfernt werden (Objekt %d: %s).': 'Active content could not be removed completely (object %d: %s).',
    'Bereinigung nicht vollständig möglich (Objekt %d: Datenstrom ginge verloren).': 'Complete cleaning is not possible (object %d: a data stream would be lost).',
    'Bereinigung nicht vollständig möglich (Objekt %d: %s).': 'Complete cleaning is not possible (object %d: %s).',
    'nicht prüfbar': 'cannot be checked',
    'ZIP-Inhalt entpackt grösser als %s': 'ZIP content unpacked larger than %s',
    'Ein Inhaltsstrom der Seite ist entpackt zu gross (über %d MB).': 'A content stream of the page is too large when unpacked (over %d MB).',
    'Ein Inhaltsstrom der Seite kann nicht sicher gelesen werden (%s).': 'A content stream of the page cannot be read safely (%s).',
    'Rastereinträge': 'grid entries',
    'grosse Textfeld-Rechtecke': 'large text box rectangles',
    'Textfeld-Rechtecke je Zelle': 'text box rectangles per cell',
    'Zeichenkette unvollständig': 'incomplete string',
    'Prädiktor-Daten abgeschnitten': 'predictor data cut off',
    'Objekt zu tief verschachtelt': 'object nested too deeply',
    'Objekt zu gross': 'object too large',
    'Objekt unvollständig': 'object incomplete',
    '%d Byte Restdaten nach dem Ende der komprimierten Daten': '%d bytes of remaining data after the end of the compressed data',
    'DecodeParms /%s ungültig': 'DecodeParms /%s invalid',
    'Prädiktor %d': 'Predictor %d',
    'zu viele Filter (%d)': 'too many filters (%d)',
    'grösser als %d Bytes': 'larger than %d bytes',
    'Filterangabe ungültig': 'invalid filter specification',
    'TIFF-Prädiktor mit %d Bit je Komponente': 'TIFF predictor with %d bits per component',
    'Schlüssel ist kein Name': 'key is not a name',
    'Ungültige Hex-Zeichenkette': 'invalid hex string',
    'PNG-Prädiktor: unbekannter Zeilentyp %d': 'PNG predictor: unknown row type %d',
    'JPEG ohne gültigen Bildkopf.': 'JPEG without a valid image header.',
    'Das Bildformat wird nicht unterstützt. Erlaubt sind PNG, JPEG, BMP, GIF und TIFF.': 'This image format is not supported. PNG, JPEG, BMP, GIF and TIFF are allowed.',
    'PNG-Kopf ungültig.': 'Invalid PNG header.',
    'GIF-Kopf ungültig.': 'Invalid GIF header.',
    'BMP-Kopf ungültig.': 'Invalid BMP header.',
    'TIFF-Variante wird nicht unterstützt (BigTIFF).': 'This TIFF variant is not supported (BigTIFF).',
    'TIFF-Struktur ungültig.': 'Invalid TIFF structure.',
    'TIFF ohne Bildgrösse.': 'TIFF without image size.',
    'Das Bild ist leer.': 'The image is empty.',
    'Das Bild hat ungültige Abmessungen (%d × %d).': 'The image has invalid dimensions (%d × %d).',
    'Das Bild hat eine zu hohe Auflösung (%d × %d Pixel).': 'The resolution of the image is too high (%d × %d pixels).',
    'JPEG-Struktur ungültig.': 'Invalid JPEG structure.',
    'BMP-Variante wird nicht unterstützt.': 'This BMP variant is not supported.',
    'Das Bild ist zu gross (höchstens %d MB).': 'The image is too large (at most %d MB).',
    'JSON zu gross': 'JSON too large',
    'JSON-Länge ungültig': 'invalid JSON length',
    'Nachricht ist kein Objekt': 'message is not an object',
    'JSON zu gross (%d Bytes)': 'JSON too large (%d bytes)',
    'Binärteil zu gross (%d Bytes)': 'binary part too large (%d bytes)',
    'ungültiges Unicode (Surrogat)': 'invalid Unicode (surrogate)',
    'Steuerzeichen im Text': 'control characters in text',
    'Text im falschen Format': 'text in the wrong format',
    'nicht erlaubter Wert': 'value not allowed',
    'zu viele Einträge': 'too many entries',
    'Doppelter Schlüssel im JSON: %r': 'Duplicate key in JSON: %r',
    'Ungültiges JSON (%s)': 'Invalid JSON (%s)',
    'Verbindung unterbrochen (%d von %d Bytes)': 'Connection lost (%d of %d bytes)',
    'Textlänge %d ausserhalb %d..%d': 'Text length %d outside %d..%d',
    'Listenlänge %d ausserhalb %d..%d': 'List length %d outside %d..%d',
    'Liste mit %d Werten erwartet': 'List with %d values expected',
    'unbekannte Schlüssel %s': 'unknown keys %s',
    'Schlüssel %r fehlt': 'Key %r is missing',
    'Ungültige Anfrage-Hülle': 'Invalid request envelope',
    'args ist kein Objekt': 'args is not an object',
    'Ungültige Antwort-Hülle': 'Invalid answer envelope',
    'ok/result passen nicht zusammen': 'ok/result do not match',
    'result ist kein Objekt': 'result is not an object',
    'Datei liegt auf einem Netzwerkpfad (%s)': 'The file is on a network path (%s)',
    'Entpacken ohne Fortschritt': 'Unpacking makes no progress',
    'Liste erwartet': 'list expected',
    'S. %d': 'p. %d',
    '_geschwaerzt': '_redacted',
    '_bearbeitet': '_edited',
    '_klein': '_small',
    '_geschuetzt': '_protected',
    '%s_Seite_%03d.png': '%s_page_%03d.png',
    '%s_Seiten_%s.pdf': '%s_pages_%s.pdf',
    'GENEHMIGT': 'APPROVED',
    'ERLEDIGT': 'DONE',
    'BEZAHLT': 'PAID',
    'ABGELEHNT': 'REJECTED',
    'VERTRAULICH': 'CONFIDENTIAL',
    'DRINGEND': 'URGENT',
    'ENTWURF': 'DRAFT',
    'KOPIE': 'COPY',
    'Windows-Markierung': 'Windows mark',
    'Dateistruktur: %s': 'File structure: %s',
    'Keine Bilddaten.': 'No image data.',
    'Kommentare/Formularfelder/Links': 'Comments/form fields/links',
    'Eingebettete Dateien': 'Embedded files',
    'Aktive Inhalte: ': 'Active content: ',
    'automatisch': 'automatic',
    'unendlich': 'infinity',
    'speichern': 'save',
    'fortfahren': 'continue',
    'metadaten': 'metadata',
    'lesezeichen': 'bookmarks',
    'anmerkungen': 'annotations',
    'formularfelder': 'form fields',
    'textfeld-daten': 'text box data',
    'alternativtexte': 'alternative texts',
    'private daten': 'private data',
    'weitere objekte': 'other objects',
    'Unbekannte Operation.': 'Unknown operation.',
    'Sandbox-Stufe': 'Sandbox level',
    'Schreiben fehlgeschlagen': 'Writing failed',
    'Zugriff verweigert (Zielordner)': 'Access denied (target folder)',
    'Unbekannte Aktion': 'Unknown action',
    'Unbekannte Schrift.': 'Unknown font.',
    'Leuchtstift': 'Highlighter',
    'Nur zugelassene Bibliotheken geladen (Positivliste)': 'Only allowed libraries loaded (allow list)',
    'Positivliste fehlt': 'Allow list is missing',
    '%d Module': '%d modules',
    '%d PDF-Objekte (Standard bis %d)': '%d PDF objects (standard up to %d)',
    'Die Schriftdatei': 'The font file',
    'Arbeitsbudget': 'work budget',
    'Zeitgrenze': 'time limit',
    'Rasterzellen je Eintrag': 'grid cells per entry',
    'Textteile': 'text parts',
    'Kandidaten je Vergleich': 'candidates per comparison',
    'Text-Dialog': 'Text dialog',
    'RunLength-Endekennung fehlt': 'RunLength end marker is missing',
    'Unbekanntes Objekt': 'Unknown object',
    'LZW-Endekennung fehlt': 'LZW end marker is missing',
    'ASCIIHex-Endekennung fehlt': 'ASCIIHex end marker is missing',
    'ASCIIHex-Daten fehlerhaft': 'ASCIIHex data is damaged',
    'ASCII85-Endekennung fehlt': 'ASCII85 end marker is missing',
    'komprimierte Daten abgeschnitten (Ende fehlt)': 'compressed data is truncated (end is missing)',
    'ASCII85-Daten fehlerhaft': 'ASCII85 data is damaged',
    'komprimierte Daten fehlerhaft (%s)': 'compressed data is damaged (%s)',
    'RunLength-Daten abgeschnitten': 'RunLength data is truncated',
    'Verweis in Filterangaben': 'reference in filter settings',
    'LZW-Daten fehlerhaft': 'LZW data is damaged',
    'Crypt-Filter %s': 'Crypt filter %s',
    'Nicht erlaubter JSON-Wert: %s': 'JSON value not allowed: %s',
    'Falsche Kennung': 'Wrong identifier',
    'kein passender Typ': 'no matching type',
    'Falsche Protokollversion %d': 'Wrong protocol version %d',
    'Unerwartete Nachrichtenart %d': 'Unexpected message type %d',
    'Ganzzahl erwartet': 'integer expected',
    'Zahl erwartet': 'number expected',
    'Wahrheitswert erwartet': 'true/false expected',
    'Text erwartet': 'text expected',
    'null erwartet': 'null expected',
    'Objekt erwartet': 'object expected',
    'Zahl ausserhalb %s..%s': 'number outside %s..%s',
    'doppelte Operation': 'duplicate operation',
    ' vorhanden!': ' present!',
    '%s gehört schon zu «%s».': '%s already belongs to “%s”.',
    'Alle Suchtreffer schwärzen': 'Redact all search hits',
    'Alle Tastenkürzel auf den Standard zurücksetzen?': 'Reset all keyboard shortcuts to the defaults?',
    'Alt+F4 schliesst das Fenster und ist reserviert.': 'Alt+F4 closes the window and is reserved.',
    'Auf Standard zurücksetzen': 'Reset to default',
    'Ausgewählte Seiten als neue PDF speichern': 'Save selected pages as a new PDF',
    'Bereich aufziehen': 'Drag an area',
    'Bild aus Datei': 'Image from file',
    'Diese Alt-Kombination öffnet ein Menü.': 'This Alt combination opens a menu.',
    'Diese Taste ist nicht möglich.': 'This key cannot be used.',
    'Esc, Enter, Tab und die Leertaste sind für die Bedienung reserviert.': 'Esc, Enter, Tab and the space bar are reserved for operating the program.',
    'Kombinationen mit AltGr (Strg+Alt) tippen Zeichen und sind deshalb nicht möglich.': 'Combinations with AltGr (Ctrl+Alt) type characters and therefore cannot be used.',
    'Klick oder Enter: neues Kürzel · Rücktaste: entfernen': 'Click or Enter: new shortcut · Backspace: remove',
    'Lesezeichen anzeigen': 'Show bookmarks',
    'Neue Tastenkombination drücken. Esc = abbrechen, Rücktaste = Kürzel entfernen.': 'Press the new key combination. Esc = cancel, Backspace = remove the shortcut.',
    'PDF nach aktueller Seite einfügen': 'Insert PDF after current page',
    'Pfeiltasten, Plus und Minus bewegen und vergrössern ausgewählte Objekte.': 'Arrow keys, plus and minus move and resize selected objects.',
    'Rechtsklick auf die Seitenvorschau': 'Right-click the page preview',
    'Seiten als Bilder exportieren': 'Export pages as images',
    'Standard: %s': 'Default: %s',
    'Stempel mit eigenem Text': 'Stamp with custom text',
    'Tasten drücken…': 'Press keys…',
    'Tastenkürzel anzeigen und ändern': 'Show and change keyboard shortcuts',
    'Unterschrift erstellen': 'Create signature',
    'Zurücksetzen': 'Reset',
    'nicht belegt': 'not assigned',
    'Über Text ziehen': 'Drag across text',
    'Über das Programm': 'About the program',
    'Hilfe': 'Help',
    'Rücktaste': 'Backspace',
    'Einfg': 'Ins',
    '📋 Bild aus Zwischenablage': '📋 Image from clipboard',
    'Kommentarliste': 'Comment list',
    'Markierungsfarbe': 'Highlight color',
    'Stiftfarbe': 'Pen color',
    'Passwort': 'Password',
    'Dokument': 'Document',
    'Serifenlos (Arial)': 'Sans serif (Arial)',
    'Formular': 'Form',
    'Entfernt.': 'Removed.',
    'Öffnen': 'Open',
    'Drucken': 'Print',
    'Klick': 'Click',
    'Entf': 'Del',
    'Ziehen': 'Drag',
    'Verschieben': 'Move',
    'Ansicht': 'View',
    'Zoomen': 'Zoom',
    'Seite': 'Page',
    'Formen': 'Shapes',
    'Drehen': 'Rotate',
    'Wasserzeichen': 'Watermark',
    'Seitenzahlen': 'Page numbers',
    'Anwenden': 'Apply',
    'Bereinigen': 'Sanitize',
    'Anmerkung': 'Annotation',
    'Originalbild': 'Original image',
    'Kopieren': 'Copy',
    'Entfernen': 'Remove',
    'Seitentext': 'Page text',
    'Bruch': 'Fraction',
    'Wurzel': 'Root',
    'Summe': 'Sum',
    'Integral': 'Integral',
    'Produkt': 'Product',
    'Grenzwert': 'Limit',
    'Malpunkt': 'Multiplication dot',
    'Grad': 'Degree',
    'Dunkelgrau': 'Dark gray',
    'Weiss': 'White',
    'Hellblau': 'Light blue',
    'Hellgelb': 'Light yellow',
    'Schrift:': 'Font:',
    'Ausrichtung:': 'Alignment:',
    'Übernehmen': 'Apply',
    'Platzieren': 'Place',
    'Text:': 'Text:',
    'Aussehen:': 'Appearance:',
    'Position:': 'Position:',
    'Wiederholen:': 'Repeat:',
    'Berechtigungs-Passwort:': 'Permissions password:',
    'Typ:': 'Type:',
    'Feldname:': 'Field name:',
    'Vorgabewert:': 'Default value:',
    'Optionen:': 'Options:',
    'Unterschrift:': 'Signature:',
    'Einstellungen:': 'Settings:',
    'Schliessen': 'Close',
    'Vorschaubilder': 'Thumbnails',
    'Einstellungen': 'Settings',
    'Keine': 'None',
    'Links': 'Left',
    'Zentriert': 'Centered',
    'Rechts': 'Right',
    'Feld:': 'Field:',
    'Farbe:': 'Color:',
    'Winkel:': 'Angle:',
    'Bereich': 'Area',
    'Taste': 'Key',
    'Funktion': 'Function',
    'Farbmodus:': 'Color mode:',
    'Rahmen:': 'Frame:',
    'Klassisch': 'Classic',
    'Reiter': 'Tabs',
    'Seitenleiste': 'Sidebar',
    'Befehlssuche': 'Command search',
    'Pillen': 'Pills',
    'Hell und dunkel': 'Light and dark',
    'Sprache': 'Language',
    'Deutsch': 'German',
    'English': 'English',
    # --- ab 2.2.0: Schwärzungsbericht und Prüfmeldungen des PDF-Dienstes ---
    '✓ SCHWÄRZUNG VERIFIZIERT: Alle Prüfungen der gespeicherten Datei vollständig ohne Fund.': '✓ REDACTION VERIFIED: All checks of the saved file completed with no findings.',
    '⚠ SCHWÄRZUNG NICHT VERIFIZIERBAR: Einzelne Inhalte konnten nicht geprüft werden (siehe unten). Für diese Inhalte gibt es keine Aussage.': '⚠ REDACTION NOT VERIFIABLE: Some content could not be checked (see below). There is no statement about this content.',
    '⚠ SCHWÄRZUNG MIT BEKANNTEN RESTEN GESPEICHERT (siehe unten).': '⚠ REDACTION SAVED WITH KNOWN REMNANTS (see below).',
    '✓ Prüfung unabhängig in einem frischen, isolierten PDF-Dienst an der zurückgelesenen Datei': '✓ Check done independently in a fresh, isolated PDF service on the file read back',
    '✓ Datei vollständig neu geschrieben: eine Fassung, keine früheren Revisionen, keine nicht referenzierten Objekte (geprüft)': '✓ File completely rewritten: one version, no earlier revisions, no unreferenced objects (checked)',
    '⚠ %d geschwärzte Fläche(n): nicht alle bestätigt (siehe unten)': '⚠ %d redacted area(s): not all confirmed (see below)',
    '✓ %d geschwärzte Fläche(n): kein Text mehr vorhanden': '✓ %d redacted area(s): no text left',
    '⚠ Begriff(e) noch vorhanden: %s': '⚠ Term(s) still present: %s',
    '⚠ Begriff(e) %s: in allen geprüften Bereichen nicht gefunden – einzelne Datenströme/Anhänge/Bildinhalte waren NICHT prüfbar': '⚠ Term(s) %s: not found in any checked area – some data streams/attachments/image contents could NOT be checked',
    '✓ Begriff(e) %s: nicht mehr im Seitentext, in Metadaten, Lesezeichen, Kommentaren, Feldern, Links, Textfeld-Daten, Anhängen, Datenströmen und Rohdaten': '✓ Term(s) %s: no longer in the page text, metadata, bookmarks, comments, fields, links, text box data, attachments, data streams and raw data',
    '⚠ Originalbild(er) aus geschwärzten Flächen noch in der Datei (bewusst so gespeichert)': '⚠ Original image(s) from redacted areas still in the file (saved this way on purpose)',
    '⚠ Originalbilder: nicht alle Bildobjekte konnten abgeglichen werden': '⚠ Original images: not all image objects could be compared',
    '✓ Originalbilder aus den geschwärzten Flächen in keinem Bildobjekt der Datei mehr vorhanden': '✓ Original images from the redacted areas are no longer in any image object of the file',
    'ℹ Nicht per Textsuche prüfbar: Inhalte IN Bildern (z. B. eingescannter Text) und Schriftprogramme. Bilder werden nur in den geschwärzten Flächen verändert.': 'ℹ Cannot be checked by text search: content IN images (e.g. scanned text) and font programs. Images are only changed inside the redacted areas.',
    'GEFUNDENE RESTE (bewusst so gespeichert):': 'REMNANTS FOUND (saved this way on purpose):',
    'NICHT GEPRÜFT (bewusst akzeptiert):': 'NOT CHECKED (accepted on purpose):',
    'Alternativtexte (Strukturbaum)': 'Alt texts (structure tree)',
    'Alternativtexte (Seite %d)': 'Alt texts (page %d)',
    'Alternativtexte Seite %d (%s)': 'Alt texts page %d (%s)',
    'Automatische Aktion (/%s)': 'Automatic action (/%s)',
    'Dateianhang (Anmerkung)': 'File attachment (annotation)',
    'Dokument-JavaScript': 'Document JavaScript',
    'Dokumenteigenschaften': 'Document properties',
    'Eingebettete Datei': 'Embedded file',
    'Eingebettete Datei (Objekt %d)': 'Embedded file (object %d)',
    'Eingebettete Datei «%s»': 'Embedded file «%s»',
    'Eingebettete Datei «%s» (Objekt %d)': 'Embedded file «%s» (object %d)',
    'Eingebettete Datei «%s» (verknüpfte Dateien /RF – nicht durchsucht)': 'Embedded file «%s» (linked files /RF – not searched)',
    'Eingebettete Dateien (Name/Beschreibung)': 'Embedded files (name/description)',
    'Formularfelder': 'Form fields',
    'Kommentare/Notizen': 'Comments/notes',
    'Multimedia/3D-Inhalt': 'Multimedia/3D content',
    'Private Anwendungsdaten (Seite %d)': 'Private application data (page %d)',
    'Textfeld-Daten': 'Text box data',
    'Unlesbares Objekt': 'Unreadable object',
    'XMP-Metadaten': 'XMP metadata',
    'Anhang': 'Attachment',
    'Geschwärzte Fläche auf Seite %d': 'Redacted area on page %d',
    'Fläche auf Seite %d (%s)': 'Area on page %d (%s)',
    'Fläche auf Seite %d (Seite fehlt)': 'Area on page %d (page missing)',
    'Seitentext für «%s» (%s)': 'Page text for «%s» (%s)',
    'Strukturbaum (%s)': 'Structure tree (%s)',
    'Bildobjekt %d (%s)': 'Image object %d (%s)',
    'Bildobjekt %d (nicht dekodierbar: %s)': 'Image object %d (cannot be decoded: %s)',
    'Bildobjekt %d (zu gross für den Abgleich mit den Originalbildern)': 'Image object %d (too large to compare with the original images)',
    'Originalbild noch in der Datei (Objekt %d)': 'Original image still in the file (object %d)',
    'Originalbild im Bereich unverändert': 'Original image unchanged in the area',
    'Text in der geschwärzten Fläche gefunden': 'Text found in the redacted area',
    'Anmerkung im Bereich': 'Annotation in the area',
    'Formularfeld im Bereich': 'Form field in the area',
    'Link im Bereich': 'Link in the area',
    'Textfeld-Daten im Bereich': 'Text box data in the area',
    'Vektorgrafik im Bereich': 'Vector graphic in the area',
    'Alternativtext auf der Seite': 'Alt text on the page',
    'Vorschaubild/private Daten der Seite': 'Thumbnail/private data of the page',
    'Prüfung nicht möglich (%s)': 'Check not possible (%s)',
    'Datei enthält %d Revisionen (frühere Fassungen)': 'File contains %d revisions (earlier versions)',
    'Datei verweist auf frühere Fassungen (/Prev)': 'File refers to earlier versions (/Prev)',
    'PDF-Engine zählt %d Fassungen': 'PDF engine counts %d versions',
    'Anzahl Fassungen nicht prüfbar': 'Number of versions cannot be checked',
    '%d nicht referenzierte Objekt(e)': '%d unreferenced object(s)',
    'Verzeichnis der eingebetteten Dateien (fehlerhaft oder zu tief verschachtelt)': 'Directory of embedded files (faulty or nested too deeply)',
    'Verzeichnis der eingebetteten Dateien (%s)': 'Directory of embedded files (%s)',
    'Dateianhang auf Seite %d (%s)': 'File attachment on page %d (%s)',
    'Dateianhang «%s» (Seite %d)': 'File attachment «%s» (page %d)',
    'Dateispezifikation in Objekt %d (%s)': 'File specification in object %d (%s)',
    'Objekt %d nicht lesbar (%s) – nicht auf Anhänge durchsucht': 'Object %d unreadable (%s) – not searched for attachments',
    '%s (verknüpfte Dateien /RF – nicht durchsucht)': '%s (linked files /RF – not searched)',
    'Datenströme nicht (vollständig) durchsuchbar: %s – %d Objekt(e), z. B. %s': 'Data streams not (fully) searchable: %s – %d object(s), e.g. %s',
    'Objekt nicht lesbar': 'Object unreadable',
    'Gesamtgrenze %s erreicht': 'Total limit %s reached',
    'entpackt grösser als %s': 'unpacked larger than %s',
    'Filter nicht unterstützt (%s)': 'Filter not supported (%s)',
    'Speichergrenze': 'Memory limit',
    'fehlerhaft (%s)': 'faulty (%s)',
    '%s (%d Einträge in nicht durchsuchbarem Format)': '%s (%d entries in a format that cannot be searched)',
    '%s (%s – nicht durchsucht)': '%s (%s – not searched)',
    '%s (%s – nur teilweise durchsucht)': '%s (%s – only partly searched)',
    '%s (Binärformat, Inhalt nicht durchsuchbar – beim Bereinigen entfernen)': '%s (binary format, content not searchable – remove when sanitising)',
    '%s (Format nicht durchsuchbar)': '%s (format not searchable)',
    '%s (Gesamtgrenze %s für Anhänge erreicht – nicht durchsucht)': '%s (total limit %s for attachments reached – not searched)',
    '%s (Komprimierung nicht unterstützt: %s – nicht durchsucht)': '%s (compression not supported: %s – not searched)',
    '%s (Speichergrenze – nicht durchsucht)': '%s (memory limit – not searched)',
    '%s (eingebettete PDF beschädigt – nicht durchsucht)': '%s (embedded PDF damaged – not searched)',
    '%s (eingebettete PDF passwortgeschützt – nicht durchsucht)': '%s (embedded PDF password-protected – not searched)',
    '%s (entpackt grösser als %s – nicht durchsucht)': '%s (unpacked larger than %s – not searched)',
    '%s (nicht durchsuchbar: %s)': '%s (not searchable: %s)',
    '%s (nicht lesbar: %s)': '%s (unreadable: %s)',
    '%s (nur teilweise durchsucht – Textgrenze)': '%s (only partly searched – text limit)',
    '%s (zu viele Anhänge – nicht durchsucht)': '%s (too many attachments – not searched)',
    '%s (zu viele Einträge – nicht durchsucht)': '%s (too many entries – not searched)',
    '%s (zu viele eingebettete PDFs – nicht durchsucht)': '%s (too many embedded PDFs – not searched)',
    'Anhänge in eingebetteten PDFs ab Tiefe %d (%d Anhang/Anhänge – nicht durchsucht)': 'Attachments in embedded PDFs from depth %d (%d attachment(s) – not searched)',
    'Inhalt der Anhänge (Prüfung nicht möglich: %s)': 'Content of the attachments (check not possible: %s)',
    'Inhalt der Anhänge (zu gross – Speichergrenze)': 'Content of the attachments (too large – memory limit)',
}


def _elide_words(fm, text, width):
    """Text auf die Breite kürzen, aber nur an Wortgrenzen (mit «…»), nie mitten im Wort."""
    if fm.horizontalAdvance(text) <= width:
        return text
    words = text.split(" ")
    while len(words) > 1:
        words.pop()
        s = " ".join(words).rstrip(" /-·,") + " …"
        if fm.horizontalAdvance(s) <= width:
            return s
    return fm.elidedText(text, Qt.ElideRight, width)


class SuggestDelegate(QStyledItemDelegate):
    """Zeile wie ein Suchvorschlag: Titel (markiert fett) · muted Zusatz, optional rechts ein Kurzbefehl.
    Rollen: UserRole+1 Titel, +2 Zusatz, +3 Kurzbefehl.  two_line=True: Zusatz in einer zweiten Zeile."""

    def __init__(self, parent, two_line=False, sync=None):
        super().__init__(parent)
        self.two_line = two_line
        self.sync = sync              # Befehlsliste: () -> (Schrift des Suchfelds, Höhe des Suchfelds); sonst None

    def _row_h(self):
        return (self.sync()[1] + 4) if self.sync else (58 if self.two_line else 44)

    def sizeHint(self, opt, index):
        if index.data(Qt.UserRole + 4) == "h":
            return QSize(opt.rect.width(), 30)
        return QSize(opt.rect.width(), self._row_h())

    def paint(self, p, opt, index):
        c = COLORS or LIGHT
        if index.data(Qt.UserRole + 4) == "h":                 # Gruppenkopf («Befehle», «Im Dokument»)
            p.save()
            f = QFont(opt.font)
            f.setBold(True)
            f.setPointSizeF(f.pointSizeF() * 0.9)
            p.setFont(f)
            p.setPen(QColor(c["muted"]))
            p.drawText(opt.rect.adjusted(18, 6, 0, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       str(index.data(Qt.UserRole + 1)).upper())
            p.restore()
            return
        sel = bool(opt.state & QStyle.State_Selected)
        r = opt.rect.adjusted(2, 2, -2, -2)
        rad = r.height() / 2 if self.sync else 14      # Befehlsliste: so rund wie das Suchfeld
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if sel:
            p.setBrush(QColor(c["checked_bg"]))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, rad, rad)
        elif opt.state & QStyle.State_MouseOver:
            p.setBrush(QColor(c["panel"]))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, rad, rad)
        title, meta, key = (index.data(Qt.UserRole + k) or "" for k in (1, 2, 3))
        on = bool(opt.state & QStyle.State_Enabled)
        fg = QColor(c["checked_text"] if sel else (c["text"] if on else c["disabled"]))
        mu = QColor(c["checked_text"] if sel else c["muted"])
        f = QFont(self.sync()[0] if self.sync else opt.font)      # Befehlsliste: Schrift wie im Suchfeld
        if not self.sync:
            f.setPointSizeF(f.pointSizeF() * 1.1)
        f.setBold(sel)
        x = r.x() + 16
        right = r.right() - 14
        if key:
            kf = QFont(self.sync()[0] if self.sync else opt.font)
            p.setFont(kf)
            kw = p.fontMetrics().horizontalAdvance(key)
            p.setPen(mu)
            p.drawText(QRect(right - kw, r.y(), kw, r.height()), Qt.AlignVCenter | Qt.AlignRight, key)
            right -= kw + 14
        p.setFont(f)
        fm = p.fontMetrics()
        if self.two_line:
            p.setPen(fg)
            p.drawText(QRect(x, r.y() + 6, right - x, 24), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(title, Qt.ElideRight, right - x))
            f.setBold(False)
            f.setPointSizeF(opt.font.pointSizeF())
            p.setFont(f)
            p.setPen(mu)
            p.drawText(QRect(x, r.y() + 28, right - x, 22), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(meta, Qt.ElideRight, right - x))
        else:
            # Der Befehlsname bekommt den Platz (nie mitten im Wort gekürzt); der Menüpfad kommt kleiner dahinter
            room = right - x
            title = _elide_words(fm, title, room)
            tw = min(fm.horizontalAdvance(title), room)
            p.setPen(fg)
            p.drawText(QRect(x, r.y(), tw, r.height()), Qt.AlignVCenter | Qt.AlignLeft, title)
            if meta and room - tw > 40:
                f.setBold(False)
                f.setPointSizeF(max(6.0, f.pointSizeF() * 0.85))
                p.setFont(f)
                p.setPen(mu)
                m = "  ·  " + meta
                p.drawText(QRect(x + tw, r.y(), room - tw, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                           p.fontMetrics().elidedText(m, Qt.ElideRight, room - tw))
        p.restore()
