# -*- coding: utf-8 -*-
"""
Bilder aus der Zwischenablage OHNE Dekodierung in der Oberfläche (ab 2.0.1).

Bis 2.0.0 hat die Oberfläche Zwischenablage-Bilder mit Qt dekodiert (QImage(mimeData.imageData()) – PNG- bzw.
BMP-Decoder von Qt im GUI-Prozess, ausserhalb der Sandbox). Ab 2.0.1 liest die Oberfläche nur die ROHEN BYTES
eines kodierten Formats und übergibt sie dem isolierten PDF-Dienst (image_import: Format am Inhalt erkennen,
Grenzen prüfen, dort dekodieren).

Windows: direkt über die Win32-Zwischenablage (ctypes, kein Qt-Konverter): zuerst das registrierte Format «PNG»,
sonst CF_DIBV5 bzw. CF_DIB – ein DIB ist eine BMP-Datei ohne die 14 Byte Dateikopf; der Kopf wird hier nur
berechnet und vorangestellt (keine Pixelverarbeitung).
Linux (ab 2.1.0, Wayland und X11 gleichermassen): kodierte MIME-Daten (image/png, image/jpeg, image/bmp bzw.
image/x-bmp/x-ms-bmp, image/gif, image/tiff) über Qt (QClipboard.mimeData) – OHNE imageData(), also ohne
Qt-Bilddecoder. Unter Wayland liefert der Compositor die Zwischenablage nur dem Fenster mit dem Fokus; unter X11 kann
jedes Programm der Sitzung die Zwischenablage lesen (darum die X11-Warnung, linuxgui.py).
"""
import struct
import sys

from limits import MAX_IMAGE_BYTES

ENCODED_MIME = ("image/png", "image/jpeg", "image/bmp", "image/x-bmp", "image/x-ms-bmp", "image/gif", "image/tiff")
CF_DIB, CF_DIBV5 = 8, 17


class ClipboardImageError(Exception):
    pass


def dib_to_bmp(dib):
    """BITMAPINFO + Pixeldaten (DIB aus der Zwischenablage) -> BMP-Datei (14-Byte-Kopf vorangestellt).
    Es werden nur Kopfwerte gelesen und plausibilisiert; dekodiert wird im PDF-Dienst."""
    if len(dib) < 16:
        raise ClipboardImageError("Zwischenablage: Bitmap-Kopf zu kurz.")
    if len(dib) > MAX_IMAGE_BYTES:
        raise ClipboardImageError("Zwischenablage: Bild zu gross.")
    hsize = struct.unpack("<I", dib[:4])[0]
    if hsize == 12:
        bits = struct.unpack("<H", dib[10:12])[0]
        compression, clr_used = 0, 0
    elif hsize in (40, 52, 56, 64, 108, 124) and len(dib) >= 40:
        bits, compression = struct.unpack("<HI", dib[14:20])
        clr_used = struct.unpack("<I", dib[32:36])[0]
    else:
        raise ClipboardImageError("Zwischenablage: Bitmap-Variante wird nicht unterstützt.")
    if bits not in (1, 4, 8, 16, 24, 32):
        raise ClipboardImageError("Zwischenablage: Bitmap-Farbtiefe wird nicht unterstützt.")
    entry = 3 if hsize == 12 else 4
    colors = clr_used if clr_used else ((1 << bits) if bits <= 8 else 0)
    if colors > 256:
        raise ClipboardImageError("Zwischenablage: Bitmap-Farbtabelle ungültig.")
    masks = 12 if hsize == 40 and compression in (3, 6) else 0      # BI_BITFIELDS / BI_ALPHABITFIELDS
    offset = 14 + hsize + masks + colors * entry
    if offset - 14 > len(dib):
        raise ClipboardImageError("Zwischenablage: Bitmap-Kopf ungültig.")
    return b"BM" + struct.pack("<IHHI", 14 + len(dib), 0, 0, offset) + bytes(dib)


def _windows_clipboard():                                  # pragma: no cover - nur Windows
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    u32.OpenClipboard.argtypes, u32.OpenClipboard.restype = [wintypes.HWND], wintypes.BOOL
    u32.CloseClipboard.restype = wintypes.BOOL
    u32.IsClipboardFormatAvailable.argtypes, u32.IsClipboardFormatAvailable.restype = [wintypes.UINT], wintypes.BOOL
    u32.GetClipboardData.argtypes, u32.GetClipboardData.restype = [wintypes.UINT], wintypes.HANDLE
    u32.RegisterClipboardFormatW.argtypes, u32.RegisterClipboardFormatW.restype = [wintypes.LPCWSTR], wintypes.UINT
    k32.GlobalLock.argtypes, k32.GlobalLock.restype = [wintypes.HGLOBAL], ctypes.c_void_p
    k32.GlobalUnlock.argtypes, k32.GlobalUnlock.restype = [wintypes.HGLOBAL], wintypes.BOOL
    k32.GlobalSize.argtypes, k32.GlobalSize.restype = [wintypes.HGLOBAL], ctypes.c_size_t
    png_fmt = u32.RegisterClipboardFormatW("PNG")
    if not u32.OpenClipboard(None):
        raise ClipboardImageError("Die Zwischenablage ist gerade nicht verfügbar.")
    try:
        for fmt, kind in ((png_fmt, "png"), (CF_DIBV5, "dib"), (CF_DIB, "dib")):
            if not fmt or not u32.IsClipboardFormatAvailable(fmt):
                continue
            h = u32.GetClipboardData(fmt)
            if not h:
                continue
            size = k32.GlobalSize(h)
            if size == 0 or size > MAX_IMAGE_BYTES:
                raise ClipboardImageError("Das Bild in der Zwischenablage ist zu gross oder leer.")
            p = k32.GlobalLock(h)
            if not p:
                continue
            try:
                data = ctypes.string_at(p, size)
            finally:
                k32.GlobalUnlock(h)
            return data if kind == "png" else dib_to_bmp(data)
        return None
    finally:
        u32.CloseClipboard()


def raw_image(mime_data=None):
    """Kodierte Bildbytes aus der Zwischenablage oder None. Dekodiert NICHTS (das macht der PDF-Dienst)."""
    if sys.platform == "win32":                               # pragma: no cover - nur Windows
        return _windows_clipboard()
    return mime_image(mime_data)


def mime_image(mime_data):
    """Kodierte Bildbytes aus Qt-MIME-Daten (Linux; unter Windows nur im Prüfstand) – ohne imageData()."""
    if mime_data is None:
        return None
    for fmt in ENCODED_MIME:
        if mime_data.hasFormat(fmt):
            data = bytes(mime_data.data(fmt))
            if len(data) > MAX_IMAGE_BYTES:
                raise ClipboardImageError("Das Bild in der Zwischenablage ist zu gross.")
            if data:
                return data
    return None
