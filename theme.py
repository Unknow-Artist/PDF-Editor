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
    tooltip_text="#1f2328",
)
DARK = dict(
    bg="#1f2023", panel="#2a2b2e", text="#e8eaed", muted="#a8adb3", border="#45484d",
    hover="#36383c", checked_bg="#24446e", checked_border="#8ab4f8", checked_text="#e1ecff",
    input_bg="#2f3034", view_bg="#141517", sel_bg="#2c4c7a", sidebar="#26272a",
    disabled="#6b6f75", accent="#8ab4f8", accent_text="#0b1a33", tooltip_bg="#3a3c40",
    tooltip_text="#e8eaed",
)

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


def apply_theme(app, mode):
    """mode: 'system' | 'light' | 'dark'. Gibt das Farbschema (dict) zurück."""
    dark = system_is_dark(app) if mode == "system" else mode == "dark"
    colors = dict(DARK if dark else LIGHT)
    colors["is_dark"] = dark
    app.setPalette(_palette(colors))
    css = _STYLE.substitute({k: v for k, v in colors.items() if isinstance(v, str)})
    app.setStyleSheet(css.replace("CHECKMARK", _checkmark_file(colors["accent_text"])))
    return colors
