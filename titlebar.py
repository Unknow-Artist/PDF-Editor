# -*- coding: utf-8 -*-
"""
Titelleiste in den Farben des gewählten Designs (nur Windows 11, keine eigene Titelleiste).

Gesetzt werden über DwmSetWindowAttribute nur Farben und Hell/Dunkel. Verschieben, Andocken, Doppelklick und die drei
Knöpfe bleiben die von Windows. Bei Kontrastdesign, Windows 10 oder einem Fehler bleibt die normale Titelleiste.
"""
import ctypes
import os
import sys

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QWidget

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
DWMWA_COLOR_DEFAULT = 0xFFFFFFFF        # «wieder die Farbe von Windows»
WINDOWS_11_BUILD = 22000                # Farben der Titelleiste gibt es erst ab hier


def colorref(color):
    """Farbe (#RRGGBB) als Windows-COLORREF 0x00BBGGRR."""
    c = QColor(color)
    return (c.blue() << 16) | (c.green() << 8) | c.red()


def attributes(colors):
    """(Attribut, Wert) zum Farbschema aus theme.apply_theme(); Schrift mit mindestens 4.5:1 zum Hintergrund."""
    import theme
    return [(DWMWA_USE_IMMERSIVE_DARK_MODE, 1 if colors["is_dark"] else 0),
            (DWMWA_CAPTION_COLOR, colorref(colors["bg"])),
            (DWMWA_TEXT_COLOR, colorref(theme.readable_color(colors["text"], colors["bg"]))),
            (DWMWA_BORDER_COLOR, colorref(colors["bg"]))]


DEFAULTS = [(DWMWA_USE_IMMERSIVE_DARK_MODE, 0), (DWMWA_CAPTION_COLOR, DWMWA_COLOR_DEFAULT),
            (DWMWA_TEXT_COLOR, DWMWA_COLOR_DEFAULT), (DWMWA_BORDER_COLOR, DWMWA_COLOR_DEFAULT)]


def _system_dll(name):
    """Lädt eine Windows-Bibliothek nur mit vollem Pfad aus System32."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    buf = ctypes.create_unicode_buffer(32768)
    if not k32.GetSystemDirectoryW(buf, 32768):
        raise OSError("System32 nicht ermittelbar")
    return ctypes.WinDLL(os.path.join(buf.value, name))


class _Windows:
    """Die echten Windows-Aufrufe (in den Tests ersetzt)."""

    def __init__(self):
        self._dwm = _system_dll("dwmapi.dll")
        self._dwm.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                                    ctypes.c_uint32]
        self._dwm.DwmSetWindowAttribute.restype = ctypes.c_long
        self._user = _system_dll("user32.dll")

    def build(self):
        return sys.getwindowsversion().build

    def high_contrast(self):
        class HIGHCONTRAST(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwFlags", ctypes.c_uint32), ("scheme", ctypes.c_void_p)]
        hc = HIGHCONTRAST(ctypes.sizeof(HIGHCONTRAST), 0, None)
        if not self._user.SystemParametersInfoW(0x42, hc.cbSize, ctypes.byref(hc), 0):   # SPI_GETHIGHCONTRAST
            raise OSError("Kontrastdesign nicht abfragbar")
        return bool(hc.dwFlags & 1)

    def set(self, hwnd, attribute, value):
        v = ctypes.c_uint32(value)
        return self._dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(v), ctypes.sizeof(v))


def apply(hwnd, colors, api):
    """Färbt ein Fenster. True: Farben gesetzt. False: normale Windows-Titelleiste (nie eine Ausnahme)."""
    try:
        if api.build() < WINDOWS_11_BUILD:
            return False
        if not api.high_contrast():
            # Liste statt Generator-Abbruch: alle Aufrufe ausführen, dann gemeinsam prüfen
            if all([api.set(hwnd, a, v) == 0 for a, v in attributes(colors)]):
                return True
        for a, v in DEFAULTS:                   # Kontrastdesign oder Teilfehler: nichts halb gefärbt lassen
            api.set(hwnd, a, v)
    except Exception:
        pass
    return False


def _has_title_bar(w):
    return (w.isWindow() and w.windowType() in (Qt.Window, Qt.Dialog, Qt.Tool)
            and not w.windowFlags() & Qt.FramelessWindowHint and w.testAttribute(Qt.WA_WState_Created))


class _Painter(QObject):
    """Färbt jedes eigene Fenster beim Anzeigen (Hauptfenster, weitere Fenster, Dialoge, Meldungen)."""

    def __init__(self, app, api):
        super().__init__(app)
        self.api, self.colors = api, None

    def paint(self, w):
        if self.colors and _has_title_bar(w):
            apply(int(w.winId()), self.colors, self.api)

    def eventFilter(self, obj, ev):
        # ThemeChange: z. B. Kontrastdesign während der Laufzeit ein- oder ausgeschaltet
        if ev.type() in (QEvent.Show, QEvent.ThemeChange) and isinstance(obj, QWidget):
            try:
                self.paint(obj)
            except Exception:
                pass
        return False


_painter = None


def update(app, colors):
    """Neues Farbschema: alle offenen Fenster sofort färben, spätere beim Anzeigen."""
    global _painter
    try:
        if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
            return
        if _painter is None or _painter.parent() is not app:
            _painter = _Painter(app, _Windows())
            app.installEventFilter(_painter)
        _painter.colors = dict(colors)
        for w in app.topLevelWidgets():
            _painter.paint(w)
    except Exception:
        pass
