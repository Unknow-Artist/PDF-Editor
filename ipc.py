# -*- coding: utf-8 -*-
"""
Abgesicherte Nachrichten zwischen Oberfläche und PDF-Dienst (ab 2.0).

Transport: zwei anonyme Pipes (stdin/stdout des Dienstes). Nur der startende Prozess besitzt die anderen
Enden; unter Windows erbt der Dienst ausschliesslich diese beiden Handles (PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
siehe sandbox.py). Es gibt keinen Namen, über den sich ein anderer Prozess verbinden könnte – das ist die
Authentisierung der Gegenstelle. Zusätzlich: Begrüssung mit Protokollversion und Zufallswert (Nonce), jede
Antwort muss Nummer UND Operation der offenen Anfrage tragen (Schutz vor Verwechslung und Wiederholung).

Rahmen (alle Zahlen Big-Endian):
    4 Byte  Kennung  b"PDFS"
    1 Byte  Protokollversion
    1 Byte  Art (1 = Anfrage, 2 = Antwort)
    4 Byte  Länge JSON-Teil
    8 Byte  Länge Binärteil (PDF-Daten, Bildpunkte …)
    JSON (UTF-8), dann Binärteil

JSON: streng (keine doppelten Schlüssel, kein NaN/Infinity, nur UTF-8), höchstens MAX_JSON Bytes. Danach
prüft das Schema der jeweiligen Operation (protocol.py) jeden Wert: Typ, Wertebereich, Länge, erlaubte Schlüssel.
Keine unsichere Deserialisierung (nur JSON und rohe Bytes, keine Objekt-Rekonstruktion, keine Code-Auswertung),
keine Pfade, keine Befehle.
"""
import json
import math
import re
import struct

MAGIC = b"PDFS"
PROTO_VERSION = 2
KIND_REQUEST = 1
KIND_RESPONSE = 2
HEADER = struct.Struct(">4sBBIQ")
MAX_JSON = 16 * 1024 * 1024                 # JSON-Teil einer Nachricht
MAX_PAYLOAD = 1024 * 1024 * 1024            # Binärteil (Obergrenze; jede Operation hat ihre eigene)
_CHUNK = 1 << 20


class ProtocolError(Exception):
    """Ungültige oder unerwartete Nachricht – die Verbindung gilt danach als nicht vertrauenswürdig."""


# --------------------------------------------------------------------------
# Strenges JSON
# --------------------------------------------------------------------------
def _no_dupes(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ProtocolError("Doppelter Schlüssel im JSON: %r" % k[:40])
        out[k] = v
    return out


def _reject_constant(name):
    raise ProtocolError("Nicht erlaubter JSON-Wert: %s" % name)


def strict_loads(raw):
    if len(raw) > MAX_JSON:
        raise ProtocolError("JSON zu gross")
    try:
        text = raw.decode("utf-8", "strict")
        return json.loads(text, object_pairs_hook=_no_dupes, parse_constant=_reject_constant)
    except ProtocolError:
        raise
    except (UnicodeDecodeError, ValueError, RecursionError) as ex:
        raise ProtocolError("Ungültiges JSON (%s)" % type(ex).__name__)


def dumps(obj):
    raw = json.dumps(obj, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")
    if len(raw) > MAX_JSON:
        raise ProtocolError("JSON zu gross (%d Bytes)" % len(raw))
    return raw


# --------------------------------------------------------------------------
# Rahmen lesen / schreiben
# --------------------------------------------------------------------------
def write_frame(write, kind, obj, payload=b""):
    """write(bytes) muss alle Bytes schreiben (siehe write_all)."""
    js = dumps(obj)
    payload = payload or b""
    if len(payload) > MAX_PAYLOAD:
        raise ProtocolError("Binärteil zu gross")
    write(HEADER.pack(MAGIC, PROTO_VERSION, kind, len(js), len(payload)) + js)
    mv = memoryview(payload)
    for i in range(0, len(payload), 16 * _CHUNK):
        write(mv[i:i + 16 * _CHUNK])


def read_exact(read, n):
    """Liest genau n Bytes über read(k) (darf weniger liefern). EOF vorher -> ProtocolError.
    Ab 2.0.1 wächst der Puffer mit den tatsächlich empfangenen Daten: Eine (zulässige) Grössenangabe im Kopf
    reserviert keinen Speicher, bevor die Daten wirklich eintreffen (Schutz vor Speicherspitzen durch einen
    kompromittierten Gegenüber)."""
    if n == 0:
        return b""
    buf = bytearray()
    while len(buf) < n:
        chunk = read(min(_CHUNK * 4, n - len(buf)))
        if not chunk:
            raise ProtocolError("Verbindung unterbrochen (%d von %d Bytes)" % (len(buf), n))
        buf += chunk
    return bytes(buf)


def read_frame(read, expect_kind, max_payload=MAX_PAYLOAD):
    head = read_exact(read, HEADER.size)
    magic, ver, kind, jlen, plen = HEADER.unpack(head)
    if magic != MAGIC:
        raise ProtocolError("Falsche Kennung")
    if ver != PROTO_VERSION:
        raise ProtocolError("Falsche Protokollversion %d" % ver)
    if kind != expect_kind:
        raise ProtocolError("Unerwartete Nachrichtenart %d" % kind)
    if jlen > MAX_JSON or jlen == 0:
        raise ProtocolError("JSON-Länge ungültig")
    if plen > max_payload:
        raise ProtocolError("Binärteil zu gross (%d Bytes)" % plen)
    obj = strict_loads(read_exact(read, jlen))
    if not isinstance(obj, dict):
        raise ProtocolError("Nachricht ist kein Objekt")
    payload = read_exact(read, plen)
    return obj, payload


# --------------------------------------------------------------------------
# Schema-Prüfung
# --------------------------------------------------------------------------
_SURR = re.compile(r"[\ud800-\udfff]")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class V:
    def check(self, v, path):          # pragma: no cover - abstrakt
        raise NotImplementedError

    def __call__(self, v, path="$"):
        return self.check(v, path)


def _bad(path, msg):
    raise ProtocolError("%s: %s" % (path, msg))


class Int(V):
    def __init__(self, lo=-(2 ** 53), hi=2 ** 53):
        self.lo, self.hi = lo, hi

    def check(self, v, path):
        if isinstance(v, bool) or not isinstance(v, int):
            _bad(path, "Ganzzahl erwartet")
        if not (self.lo <= v <= self.hi):
            _bad(path, "ausserhalb %s..%s" % (self.lo, self.hi))
        return v


class Num(V):
    def __init__(self, lo=-1e9, hi=1e9):
        self.lo, self.hi = lo, hi

    def check(self, v, path):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            _bad(path, "Zahl erwartet")
        v = float(v)
        if not math.isfinite(v) or not (self.lo <= v <= self.hi):
            _bad(path, "Zahl ausserhalb %s..%s" % (self.lo, self.hi))
        return v


class Bool(V):
    def check(self, v, path):
        if not isinstance(v, bool):
            _bad(path, "Wahrheitswert erwartet")
        return v


class Str(V):
    def __init__(self, max_len=1000, min_len=0, pattern=None, control=False):
        self.max_len, self.min_len = max_len, min_len
        self.pattern = re.compile(pattern) if pattern else None
        self.control = control           # True: Steuerzeichen \t \n \r erlaubt (immer), weitere nicht

    def check(self, v, path):
        if not isinstance(v, str):
            _bad(path, "Text erwartet")
        if not (self.min_len <= len(v) <= self.max_len):
            _bad(path, "Textlänge %d ausserhalb %d..%d" % (len(v), self.min_len, self.max_len))
        if _SURR.search(v):
            _bad(path, "ungültiges Unicode (Surrogat)")
        if _CTRL.search(v):
            _bad(path, "Steuerzeichen im Text")
        if self.pattern is not None and not self.pattern.fullmatch(v):
            _bad(path, "Text im falschen Format")
        return v


class Enum(V):
    def __init__(self, *values):
        self.values = values

    def check(self, v, path):
        if isinstance(v, bool) or v not in self.values:
            _bad(path, "nicht erlaubter Wert")
        return v


class Null(V):
    def check(self, v, path):
        if v is not None:
            _bad(path, "null erwartet")
        return None


class Opt(V):
    """Wert oder null."""

    def __init__(self, inner):
        self.inner = inner

    def check(self, v, path):
        return None if v is None else self.inner(v, path)


class List(V):
    def __init__(self, item, max_len=100_000, min_len=0):
        self.item, self.max_len, self.min_len = item, max_len, min_len

    def check(self, v, path):
        if not isinstance(v, list):
            _bad(path, "Liste erwartet")
        if not (self.min_len <= len(v) <= self.max_len):
            _bad(path, "Listenlänge %d ausserhalb %d..%d" % (len(v), self.min_len, self.max_len))
        return [self.item(x, "%s[%d]" % (path, i)) for i, x in enumerate(v)]


class Tuple(V):
    def __init__(self, *items):
        self.items = items

    def check(self, v, path):
        if not isinstance(v, list) or len(v) != len(self.items):
            _bad(path, "Liste mit %d Werten erwartet" % len(self.items))
        return [t(x, "%s[%d]" % (path, i)) for i, (t, x) in enumerate(zip(self.items, v))]


class Dict(V):
    def __init__(self, required=None, optional=None):
        self.required = required or {}
        self.optional = optional or {}

    def check(self, v, path):
        if not isinstance(v, dict):
            _bad(path, "Objekt erwartet")
        extra = set(v) - set(self.required) - set(self.optional)
        if extra:
            _bad(path, "unbekannte Schlüssel %s" % sorted(extra)[:5])
        out = {}
        for k, t in self.required.items():
            if k not in v:
                _bad(path, "Schlüssel %r fehlt" % k)
            out[k] = t(v[k], "%s.%s" % (path, k))
        for k, t in self.optional.items():
            if k in v:
                out[k] = t(v[k], "%s.%s" % (path, k))
        return out


class Map(V):
    """Objekt mit beliebigen (geprüften) Schlüsseln, z. B. Seitennummer -> Liste."""

    def __init__(self, key, value, max_len=100_000):
        self.key, self.value, self.max_len = key, value, max_len

    def check(self, v, path):
        if not isinstance(v, dict):
            _bad(path, "Objekt erwartet")
        if len(v) > self.max_len:
            _bad(path, "zu viele Einträge")
        return {self.key(k, path + ".<key>"): self.value(x, "%s.%s" % (path, str(k)[:20])) for k, x in v.items()}


class OneOf(V):
    def __init__(self, *alts):
        self.alts = alts

    def check(self, v, path):
        for a in self.alts:
            try:
                return a(v, path)
            except ProtocolError:
                continue
        _bad(path, "kein passender Typ")


# häufige Typen
COORD = Num(-1e6, 1e6)
RECT = Tuple(COORD, COORD, COORD, COORD)
POINT = Tuple(COORD, COORD)
MATRIX = Tuple(*(Num(-1e7, 1e7) for _ in range(6)))
COLOR = Tuple(Num(0, 1), Num(0, 1), Num(0, 1))
PNO = Int(0, 99_999)
XREF = Int(1, 50_000_000)
TEXT = Str(1_000_000)
SHORT = Str(500)
