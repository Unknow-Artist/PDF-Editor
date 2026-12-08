# -*- coding: utf-8 -*-
"""
Begrenztes Entpacken von PDF-Datenströmen (ab 2.0.1) – eigene Decoderkette, läuft im PDF-Dienst.

Warum eigene Decoder: Die PDF-Engine entpackt Datenströme (doc.xref_stream, embfile_get, get_file) ohne
Obergrenze vollständig in den Speicher. Eine kleine Datei mit einem «Dekompressionsbomben»-Datenstrom kann so
Gigabytes belegen, BEVOR eine Grössenprüfung greift. Hier wird jede Stufe mit laufender Zählung entpackt und
abgebrochen, sobald die Grenze überschritten würde.

Unterstützt (auch hintereinander, höchstens limits.MAX_FILTER_CHAIN Stufen):
  FlateDecode (/Fl) – mit Prüfung auf Ende des Datenstroms, Restdaten danach und abgeschnittene Daten
  LZWDecode (/LZW) – mit EarlyChange
  ASCIIHexDecode (/AHx), ASCII85Decode (/A85), RunLengthDecode (/RL)
  Prädiktoren (DecodeParms /Predictor): TIFF 2 (8 Bit je Komponente) und PNG 10–15
  Crypt nur mit /Name /Identity (die Engine liefert die Rohdaten bereits entschlüsselt)
Alles andere (DCTDecode, JPXDecode, JBIG2Decode, CCITTFaxDecode, unbekannte Filter, Prädiktoren mit anderen
Bittiefen) gilt als NICHT entpackbar -> Unsupported. Aufrufer melden das als «nicht geprüft» (unchecked).

Rückgabe von decode(): (daten, probleme). probleme = Liste von Texten; nicht leer bedeutet: die Daten sind
unvollständig oder fehlerhaft (z. B. abgeschnitten) und dürfen NICHT als vollständig geprüft gelten.
"""
import re
import zlib

import limits


class StreamError(Exception):
    """Basis: Datenstrom kann nicht (vollständig) entpackt werden."""


class LimitExceeded(StreamError):
    pass


class Unsupported(StreamError):
    pass


# --------------------------------------------------------------------------
# Kleiner Parser für PDF-Objekt-Text (wie ihn die Engine mit xref_object/xref_get_key liefert)
# --------------------------------------------------------------------------
class Name(str):
    pass


class Ref(int):
    pass


_WS = b" \t\r\n\f\x00"
_DELIM = b"()<>[]{}/%"
_NUM = re.compile(rb"[+-]?(?:\d+\.?\d*|\.\d+)")
_REF = re.compile(rb"(\d+)\s+(\d+)\s+R(?![^\s()<>\[\]{}/%])")
MAX_PARSE_DEPTH = 64
MAX_PARSE_ITEMS = 200_000


class _Parser:
    def __init__(self, data):
        self.s = data if isinstance(data, bytes) else data.encode("latin-1", "replace")
        self.i = 0
        self.items = 0

    def ws(self):
        s, n = self.s, len(self.s)
        while self.i < n:
            c = s[self.i:self.i + 1]
            if c in (b"",):
                break
            if c in (b" ", b"\t", b"\r", b"\n", b"\f", b"\x00"):
                self.i += 1
            elif c == b"%":
                while self.i < n and s[self.i:self.i + 1] not in (b"\r", b"\n"):
                    self.i += 1
            else:
                break

    def value(self, depth=0):
        if depth > MAX_PARSE_DEPTH:
            raise StreamError("Objekt zu tief verschachtelt")
        self.items += 1
        if self.items > MAX_PARSE_ITEMS:
            raise StreamError("Objekt zu gross")
        self.ws()
        s = self.s
        if self.i >= len(s):
            raise StreamError("Objekt unvollständig")
        c = s[self.i:self.i + 1]
        if s.startswith(b"<<", self.i):
            self.i += 2
            out = {}
            while True:
                self.ws()
                if s.startswith(b">>", self.i):
                    self.i += 2
                    return out
                k = self.value(depth + 1)
                if not isinstance(k, Name):
                    raise StreamError("Schlüssel ist kein Name")
                out[str(k)] = self.value(depth + 1)
        if c == b"[":
            self.i += 1
            out = []
            while True:
                self.ws()
                if s.startswith(b"]", self.i):
                    self.i += 1
                    return out
                out.append(self.value(depth + 1))
        if c == b"/":
            j = self.i + 1
            while j < len(s) and s[j:j + 1] not in _WS and s[j:j + 1] not in _DELIM:
                j += 1
            raw = s[self.i + 1:j]
            self.i = j
            raw = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
            return Name(raw.decode("latin-1"))
        if c == b"(":
            return self.lit()
        if c == b"<":
            j = s.find(b">", self.i)
            if j < 0:
                raise StreamError("Zeichenkette unvollständig")
            h = re.sub(rb"\s", b"", s[self.i + 1:j])
            self.i = j + 1
            if len(h) % 2:
                h += b"0"
            try:
                return bytes.fromhex(h.decode("ascii"))
            except ValueError:
                raise StreamError("Ungültige Hex-Zeichenkette")
        m = _REF.match(s, self.i)
        if m:
            self.i = m.end()
            return Ref(int(m.group(1)))
        m = _NUM.match(s, self.i)
        if m:
            self.i = m.end()
            t = m.group(0)
            return float(t) if b"." in t else int(t)
        for word, val in ((b"true", True), (b"false", False), (b"null", None)):
            if s.startswith(word, self.i):
                self.i += len(word)
                return val
        raise StreamError("Unbekanntes Objekt")

    def lit(self):
        s, n = self.s, len(self.s)
        self.i += 1
        depth, out = 1, bytearray()
        esc = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}
        while self.i < n:
            c = s[self.i:self.i + 1]
            self.i += 1
            if c == b"\\":
                d = s[self.i:self.i + 1]
                self.i += 1
                if d in esc:
                    out += esc[d]
                elif d in b"01234567" and d:
                    j = self.i
                    while j < n and j < self.i + 2 and s[j:j + 1] in b"01234567":
                        j += 1
                    out.append(int(s[self.i - 1:j], 8) & 0xFF)
                    self.i = j
                elif d in (b"\r", b"\n"):
                    if d == b"\r" and s[self.i:self.i + 1] == b"\n":
                        self.i += 1
                else:
                    out += d
            elif c == b"(":
                depth += 1
                out += c
            elif c == b")":
                depth -= 1
                if depth == 0:
                    return bytes(out)
                out += c
            else:
                out += c
        raise StreamError("Zeichenkette unvollständig")


def parse(text):
    """PDF-Objekt-Text -> Python-Werte (dict, list, Name, Ref, bytes, int/float, bool, None)."""
    return _Parser(text).value()


# --------------------------------------------------------------------------
# Decoder
# --------------------------------------------------------------------------
_ALIASES = {"Fl": "FlateDecode", "LZW": "LZWDecode", "AHx": "ASCIIHexDecode", "A85": "ASCII85Decode",
            "RL": "RunLengthDecode", "CCF": "CCITTFaxDecode", "DCT": "DCTDecode"}
_CHUNK = 1 << 16


def _flate(data, limit, problems):
    d = zlib.decompressobj()
    out = bytearray()
    mv = memoryview(data)
    pos = 0
    try:
        while pos < len(mv) and not d.eof:
            chunk = bytes(mv[pos:pos + _CHUNK])
            pos += len(chunk)
            buf = chunk
            while buf and not d.eof:
                part = d.decompress(buf, limit + 1 - len(out))
                out += part
                if len(out) > limit:
                    raise LimitExceeded("entpackt grösser als %d Bytes" % limit)
                buf = d.unconsumed_tail
                if not part and buf:          # kein Fortschritt (darf nicht vorkommen) -> Abbruch statt Schleife
                    raise StreamError("Entpacken ohne Fortschritt")
        if not d.eof:
            # Restliche Ausgabe im Puffer (ohne neue Eingabe)
            part = d.flush(limit + 1 - len(out)) if hasattr(d, "flush") else b""
            out += part
            if len(out) > limit:
                raise LimitExceeded("entpackt grösser als %d Bytes" % limit)
            problems.append("komprimierte Daten abgeschnitten (Ende fehlt)")
    except zlib.error as ex:
        problems.append("komprimierte Daten fehlerhaft (%s)" % str(ex)[:80])
    rest = bytes(d.unused_data) + bytes(mv[pos:]) if d.eof else b""
    if rest.strip(_WS):
        problems.append("%d Byte Restdaten nach dem Ende der komprimierten Daten" % len(rest))
    return bytes(out)


def _lzw(data, limit, problems, early=1):
    out = bytearray()
    table = [bytes([i]) for i in range(256)] + [b"", b""]
    width, bitbuf, nbits, prev = 9, 0, 0, None
    ended = False
    for byte in data:
        bitbuf = (bitbuf << 8) | byte
        nbits += 8
        while nbits >= width:
            nbits -= width
            code = (bitbuf >> nbits) & ((1 << width) - 1)
            bitbuf &= (1 << nbits) - 1
            if code == 256:
                table = table[:258]
                width, prev = 9, None
                continue
            if code == 257:
                ended = True
                break
            if code < len(table):
                entry = table[code]
                if prev is not None:
                    table.append(prev + entry[:1])
            elif code == len(table) and prev is not None:
                entry = prev + prev[:1]
                table.append(entry)
            else:
                problems.append("LZW-Daten fehlerhaft")
                return bytes(out)
            out += entry
            if len(out) > limit:
                raise LimitExceeded("entpackt grösser als %d Bytes" % limit)
            prev = entry
            if len(table) + early >= (1 << width) and width < 12:
                width += 1
        if ended:
            break
    if not ended:
        problems.append("LZW-Endekennung fehlt")
    return bytes(out)


def _ahx(data, limit, problems):
    end = data.find(b">")
    if end < 0:
        problems.append("ASCIIHex-Endekennung fehlt")
        end = len(data)
    h = re.sub(rb"[\s\x00]", b"", data[:end])
    if re.search(rb"[^0-9A-Fa-f]", h):
        raise StreamError("ASCIIHex-Daten fehlerhaft")
    if len(h) % 2:
        h += b"0"
    if len(h) // 2 > limit:
        raise LimitExceeded("entpackt grösser als %d Bytes" % limit)
    return bytes.fromhex(h.decode("ascii"))


def _a85(data, limit, problems):
    end = data.find(b"~>")
    if end < 0:
        problems.append("ASCII85-Endekennung fehlt")
        end = len(data)
    body = re.sub(rb"[\s\x00]", b"", data[:end])
    if body.startswith(b"<~"):
        body = body[2:]
    out = bytearray()
    group = []
    for c in body:
        if c == 0x7A and not group:           # 'z'
            out += b"\0\0\0\0"
        elif 0x21 <= c <= 0x75:
            group.append(c - 33)
            if len(group) == 5:
                v = 0
                for g in group:
                    v = v * 85 + g
                if v > 0xFFFFFFFF:
                    raise StreamError("ASCII85-Daten fehlerhaft")
                out += v.to_bytes(4, "big")
                group = []
        else:
            raise StreamError("ASCII85-Daten fehlerhaft")
        if len(out) > limit:
            raise LimitExceeded("entpackt grösser als %d Bytes" % limit)
    if group:
        if len(group) == 1:
            raise StreamError("ASCII85-Daten fehlerhaft")
        n = len(group)
        v = 0
        for g in group + [84] * (5 - n):
            v = v * 85 + g
        out += (v & 0xFFFFFFFF).to_bytes(4, "big")[:n - 1]
    return bytes(out)


def _rl(data, limit, problems):
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        b = data[i]
        i += 1
        if b == 128:
            return bytes(out)
        if b < 128:
            seg = data[i:i + b + 1]
            if len(seg) < b + 1:
                problems.append("RunLength-Daten abgeschnitten")
            out += seg
            i += b + 1
        else:
            if i >= n:
                problems.append("RunLength-Daten abgeschnitten")
                break
            out += data[i:i + 1] * (257 - b)
            i += 1
        if len(out) > limit:
            raise LimitExceeded("entpackt grösser als %d Bytes" % limit)
    problems.append("RunLength-Endekennung fehlt")
    return bytes(out)


def _num(parms, key, default, lo, hi):
    v = parms.get(key, default) if isinstance(parms, dict) else default
    if v is None:
        v = default
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise Unsupported("DecodeParms /%s ungültig" % key)
    return v


def _predict(data, parms, limit, problems):
    pred = _num(parms, "Predictor", 1, 1, 15)
    if pred == 1:
        return data
    colors = _num(parms, "Colors", 1, 1, 32)
    bpc = _num(parms, "BitsPerComponent", 8, 1, 16)
    cols = _num(parms, "Columns", 1, 1, 1 << 24)
    rowlen = (colors * bpc * cols + 7) // 8
    bpp = max(1, (colors * bpc + 7) // 8)
    if pred == 2:
        if bpc != 8:
            raise Unsupported("TIFF-Prädiktor mit %d Bit je Komponente" % bpc)
        out = bytearray(data)
        for r0 in range(0, len(out), rowlen):
            for i in range(r0 + colors, min(r0 + rowlen, len(out))):
                out[i] = (out[i] + out[i - colors]) & 0xFF
        return bytes(out)
    if pred < 10:
        raise Unsupported("Prädiktor %d" % pred)
    out = bytearray()
    prior = bytearray(rowlen)
    stride = rowlen + 1
    if len(data) % stride:
        problems.append("Prädiktor-Daten abgeschnitten")
    for r0 in range(0, len(data) - len(data) % stride, stride):
        ft = data[r0]
        row = bytearray(data[r0 + 1:r0 + stride])
        if ft == 0:
            pass
        elif ft == 1:
            for i in range(bpp, rowlen):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ft == 2:
            row = bytearray((a + b) & 0xFF for a, b in zip(row, prior))
        elif ft == 3:
            for i in range(rowlen):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prior[i]) >> 1)) & 0xFF
        elif ft == 4:
            for i in range(rowlen):
                a = row[i - bpp] if i >= bpp else 0
                b = prior[i]
                c = prior[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 0xFF
        else:
            raise StreamError("PNG-Prädiktor: unbekannter Zeilentyp %d" % ft)
        out += row
        prior = row
        if len(out) > limit:
            raise LimitExceeded("entpackt grösser als %d Bytes" % limit)
    return bytes(out)


def _as_list(v):
    if v is None:
        return []
    return list(v) if isinstance(v, list) else [v]


def decode(raw, filters, parms=None, limit=limits.MAX_SCAN_STREAM, resolve=None):
    """
    raw: Rohdaten des Datenstroms (bei verschlüsselten Dokumenten bereits entschlüsselt).
    filters: Name, Liste von Namen oder None. parms: DecodeParms (dict, Liste oder None).
    resolve(ref) -> Wert: löst indirekte Verweise in Filter/DecodeParms auf (optional).
    Rückgabe (bytes, probleme). Wirft LimitExceeded, Unsupported, StreamError.
    """
    def res(v, depth=0):
        if isinstance(v, Ref):
            if resolve is None or depth > 8:
                raise Unsupported("Verweis in Filterangaben")
            return res(resolve(v), depth + 1)
        return v
    flist = [res(f) for f in _as_list(res(filters))]
    plist = [res(p) for p in _as_list(res(parms))]
    if len(flist) > limits.MAX_FILTER_CHAIN:
        raise Unsupported("zu viele Filter (%d)" % len(flist))
    problems = []
    data = bytes(raw)
    if not flist and len(data) > limit:
        raise LimitExceeded("grösser als %d Bytes" % limit)
    for k, f in enumerate(flist):
        if not isinstance(f, str):
            raise Unsupported("Filterangabe ungültig")
        name = _ALIASES.get(str(f), str(f))
        p = plist[k] if k < len(plist) else None
        p = p if isinstance(p, dict) else {}
        p = {key: res(val) for key, val in p.items()}
        if name == "FlateDecode":
            data = _predict(_flate(data, limit, problems), p, limit, problems)
        elif name == "LZWDecode":
            data = _predict(_lzw(data, limit, problems, _num(p, "EarlyChange", 1, 0, 1)), p, limit, problems)
        elif name == "ASCIIHexDecode":
            data = _ahx(data, limit, problems)
        elif name == "ASCII85Decode":
            data = _a85(data, limit, problems)
        elif name == "RunLengthDecode":
            data = _rl(data, limit, problems)
        elif name == "Crypt":
            if str(p.get("Name", "Identity")) != "Identity":
                raise Unsupported("Crypt-Filter %s" % p.get("Name"))
        else:
            raise Unsupported("Filter /%s" % name)
    return data, problems


def decode_xref(doc, x, limit=limits.MAX_SCAN_STREAM):
    """Datenstrom eines Objekts begrenzt entpacken (über die Rohdaten der Engine). Rückgabe (bytes, probleme)."""
    def resolve(ref):
        return parse(doc.xref_object(int(ref), compressed=True) or "null")
    t, filt = doc.xref_get_key(x, "Filter")
    ft, parms = doc.xref_get_key(x, "DecodeParms")
    if ft == "null":
        ft, parms = doc.xref_get_key(x, "DP")
    filters = None if t == "null" else parse(filt)
    dparms = None if ft == "null" else parse(parms)
    raw = doc.xref_stream_raw(x) or b""
    return decode(raw, filters, dparms, limit, resolve)


def text_string(b):
    """PDF-Textzeichenkette (bytes) -> str (UTF-16 mit BOM, UTF-8 mit BOM, sonst PDFDocEncoding ~ Latin-1)."""
    if isinstance(b, str):
        return b
    if b[:2] in (b"\xfe\xff", b"\xff\xfe"):
        return b.decode("utf-16", "replace")
    if b[:3] == b"\xef\xbb\xbf":
        return b[3:].decode("utf-8", "replace")
    return b.decode("latin-1")
