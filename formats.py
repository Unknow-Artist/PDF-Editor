# -*- coding: utf-8 -*-
"""
Bildformate am Inhalt erkennen – ohne Bild-Parser (nur begrenztes Lesen der Kopfdaten in reinem Python).

Wird im PDF-Dienst VOR dem eigentlichen Dekodieren aufgerufen: unerlaubte Formate, ungültige Kopfdaten und zu
grosse Bilder werden abgelehnt, bevor ein nativer Decoder die Daten sieht. Erlaubt sind PNG, JPEG, BMP, GIF,
TIFF (Positivliste wie bis 1.9.4). Rückgabe immer (format, breite, höhe).
"""
import struct

ALLOWED_IMAGE_FORMATS = ("png", "jpeg", "bmp", "gif", "tiff")
from limits import MAX_IMAGE_BYTES, MAX_IMAGE_PIXELS       # zentral (ab 2.0.1)
MAX_SIDE = 65_535
_JPEG_SCAN_LIMIT = 16 * 1024 * 1024          # so weit werden JPEG-Segmente bis zum SOF-Kopf gesucht


class ImageFormatError(Exception):
    pass


def _dims(fmt, w, h):
    if not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE):
        raise ImageFormatError("Das Bild hat ungültige Abmessungen (%d × %d)." % (w, h))
    if w * h > MAX_IMAGE_PIXELS:
        raise ImageFormatError("Das Bild hat eine zu hohe Auflösung (%d × %d Pixel)." % (w, h))
    return fmt, w, h


def _png(b):
    if len(b) < 33 or b[12:16] != b"IHDR" or struct.unpack(">I", b[8:12])[0] != 13:
        raise ImageFormatError("PNG-Kopf ungültig.")
    w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", b[16:29])
    if depth not in (1, 2, 4, 8, 16) or ctype not in (0, 2, 3, 4, 6) or comp or filt or inter > 1:
        raise ImageFormatError("PNG-Kopf ungültig.")
    return _dims("png", w, h)


def _jpeg(b):
    i, n = 2, min(len(b), _JPEG_SCAN_LIMIT)
    while i + 4 <= n:
        if b[i] != 0xFF:
            raise ImageFormatError("JPEG-Struktur ungültig.")
        marker = b[i + 1]
        if marker == 0xFF:                       # Füllbytes
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if marker == 0xD9 or marker == 0xDA:     # Ende / Bilddaten vor dem Kopf -> ungültig
            break
        seg = struct.unpack(">H", b[i + 2:i + 4])[0]
        if seg < 2:
            raise ImageFormatError("JPEG-Struktur ungültig.")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if i + 9 > n:
                break
            _prec, h, w = struct.unpack(">BHH", b[i + 4:i + 9])
            return _dims("jpeg", w, h)
        i += 2 + seg
    raise ImageFormatError("JPEG ohne gültigen Bildkopf.")


def _gif(b):
    if len(b) < 13:
        raise ImageFormatError("GIF-Kopf ungültig.")
    w, h = struct.unpack("<HH", b[6:10])
    return _dims("gif", w, h)


def _bmp(b):
    if len(b) < 26:
        raise ImageFormatError("BMP-Kopf ungültig.")
    hsize = struct.unpack("<I", b[14:18])[0]
    if hsize == 12:
        w, h = struct.unpack("<HH", b[18:22])
    elif hsize in (40, 52, 56, 64, 108, 124) and len(b) >= 26:
        w, h = struct.unpack("<ii", b[18:26])
        h = abs(h)
        if w <= 0:
            raise ImageFormatError("BMP-Kopf ungültig.")
    else:
        raise ImageFormatError("BMP-Variante wird nicht unterstützt.")
    return _dims("bmp", w, h)


def _tiff(b):
    le = b[:2] == b"II"
    e = "<" if le else ">"
    if struct.unpack(e + "H", b[2:4])[0] != 42:
        raise ImageFormatError("TIFF-Variante wird nicht unterstützt (BigTIFF).")
    off = struct.unpack(e + "I", b[4:8])[0]
    if off < 8 or off + 2 > len(b):
        raise ImageFormatError("TIFF-Struktur ungültig.")
    cnt = struct.unpack(e + "H", b[off:off + 2])[0]
    if cnt == 0 or cnt > 4096 or off + 2 + 12 * cnt > len(b):
        raise ImageFormatError("TIFF-Struktur ungültig.")
    w = h = None
    for k in range(cnt):
        p = off + 2 + 12 * k
        tag, typ, count = struct.unpack(e + "HHI", b[p:p + 8])
        if tag in (256, 257) and count == 1:
            if typ == 3:
                val = struct.unpack(e + "H", b[p + 8:p + 10])[0]
            elif typ == 4:
                val = struct.unpack(e + "I", b[p + 8:p + 12])[0]
            else:
                raise ImageFormatError("TIFF-Struktur ungültig.")
            if tag == 256:
                w = val
            else:
                h = val
    if w is None or h is None:
        raise ImageFormatError("TIFF ohne Bildgrösse.")
    return _dims("tiff", w, h)


def sniff_image(data):
    """(format, breite, höhe) aus den Kopfdaten – oder ImageFormatError (unerlaubt, beschädigt, zu gross)."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ImageFormatError("Keine Bilddaten.")
    b = bytes(data[:_JPEG_SCAN_LIMIT])
    if len(data) == 0:
        raise ImageFormatError("Das Bild ist leer.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageFormatError("Das Bild ist zu gross (höchstens %d MB)." % (MAX_IMAGE_BYTES // (1024 * 1024)))
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return _png(b)
    if b[:3] == b"\xff\xd8\xff":
        return _jpeg(b)
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return _gif(b)
    if b[:2] == b"BM":
        return _bmp(b)
    if b[:4] in (b"II*\x00", b"MM\x00*"):
        return _tiff(b)
    raise ImageFormatError("Das Bildformat wird nicht unterstützt. Erlaubt sind PNG, JPEG, BMP, GIF und TIFF.")
