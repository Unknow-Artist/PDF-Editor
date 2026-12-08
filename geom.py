# -*- coding: utf-8 -*-
"""
Reine Geometrie (Punkt, Rechteck, Matrix) für die Oberfläche – ohne PDF-Engine.

Die Oberfläche darf keine PDF-Bibliothek laden (Architektur ab 2.0: alle PDF-Verarbeitung im isolierten
PDF-Dienst). Für Koordinaten-Umrechnungen braucht sie aber dieselben Rechenregeln wie PyMuPDF
(fz.Point, fz.Rect, fz.Matrix). Dieses Modul bildet genau den benötigten Teil nach; Gleichheit mit PyMuPDF
prüft tests/architecture_test.py.

Alle Werte sind endliche float-Zahlen; nicht endliche Eingaben -> ValueError (fail-closed).
"""
import math

_LIMIT = 1e7          # Koordinaten ausserhalb gelten als ungültig (PDF-Punkte)


def _f(v):
    v = float(v)
    if not math.isfinite(v) or abs(v) > _LIMIT:
        raise ValueError("Ungültige Koordinate")
    return v


class Matrix:
    __slots__ = ("a", "b", "c", "d", "e", "f")

    def __init__(self, *args):
        if not args:
            vals = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        elif len(args) == 1 and isinstance(args[0], (int, float)):
            # Drehung um Winkel (Grad) wie fz.Matrix(grad)
            t = math.radians(float(args[0]))
            c, s = math.cos(t), math.sin(t)
            if abs(float(args[0]) % 90) < 1e-9:      # exakte Werte für Vielfache von 90°
                c, s = round(c), round(s)
            vals = (c, s, -s, c, 0.0, 0.0)
        elif len(args) == 1:
            vals = tuple(args[0])
        else:
            vals = args
        if len(vals) != 6:
            raise ValueError("Matrix braucht 6 Werte")
        self.a, self.b, self.c, self.d, self.e, self.f = (_f(v) for v in vals)

    def __iter__(self):
        return iter((self.a, self.b, self.c, self.d, self.e, self.f))

    def __mul__(self, m):
        """self * m  (zuerst self, dann m) – wie fz.Matrix.__mul__."""
        m = Matrix(m) if not isinstance(m, Matrix) else m
        return Matrix(self.a * m.a + self.b * m.c, self.a * m.b + self.b * m.d,
                      self.c * m.a + self.d * m.c, self.c * m.b + self.d * m.d,
                      self.e * m.a + self.f * m.c + m.e, self.e * m.b + self.f * m.d + m.f)

    def __repr__(self):
        return "Matrix(%g, %g, %g, %g, %g, %g)" % tuple(self)


class Point:
    __slots__ = ("x", "y")

    def __init__(self, *args):
        if len(args) == 1:
            args = tuple(args[0])
        if len(args) != 2:
            raise ValueError("Punkt braucht 2 Werte")
        self.x, self.y = _f(args[0]), _f(args[1])

    def __iter__(self):
        return iter((self.x, self.y))

    def __getitem__(self, i):
        return (self.x, self.y)[i]

    def __len__(self):
        return 2

    def __add__(self, o):
        o = Point(o)
        return Point(self.x + o.x, self.y + o.y)

    def __sub__(self, o):
        o = Point(o)
        return Point(self.x - o.x, self.y - o.y)

    def __mul__(self, m):
        if isinstance(m, (int, float)):
            return Point(self.x * m, self.y * m)
        m = m if isinstance(m, Matrix) else Matrix(m)
        return Point(self.x * m.a + self.y * m.c + m.e, self.x * m.b + self.y * m.d + m.f)

    def __eq__(self, o):
        try:
            o = Point(o)
        except (TypeError, ValueError):
            return False
        return self.x == o.x and self.y == o.y

    def __hash__(self):
        return hash((self.x, self.y))

    def __repr__(self):
        return "Point(%g, %g)" % (self.x, self.y)


class Rect:
    __slots__ = ("x0", "y0", "x1", "y1")

    def __init__(self, *args):
        if len(args) == 1:
            a = args[0]
            if isinstance(a, Rect):
                args = (a.x0, a.y0, a.x1, a.y1)
            else:
                args = tuple(a)
        if len(args) == 2:                     # zwei Punkte
            p, q = Point(args[0]), Point(args[1])
            args = (p.x, p.y, q.x, q.y)
        if len(args) != 4:
            raise ValueError("Rechteck braucht 4 Werte")
        self.x0, self.y0, self.x1, self.y1 = (_f(v) for v in args)

    # --- Eigenschaften wie fz.Rect ---
    @property
    def width(self):
        return abs(self.x1 - self.x0)

    @property
    def height(self):
        return abs(self.y1 - self.y0)

    @property
    def tl(self):
        return Point(self.x0, self.y0)

    @property
    def br(self):
        return Point(self.x1, self.y1)

    @property
    def is_empty(self):
        return self.x0 >= self.x1 or self.y0 >= self.y1

    def get_area(self):
        return 0.0 if self.is_empty else (self.x1 - self.x0) * (self.y1 - self.y0)

    def normalize(self):
        x0, x1 = sorted((self.x0, self.x1))
        y0, y1 = sorted((self.y0, self.y1))
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        return self

    def contains(self, o):
        if isinstance(o, Rect):
            if o.is_empty:
                return True
            return self.x0 <= o.x0 and self.y0 <= o.y0 and o.x1 <= self.x1 and o.y1 <= self.y1
        p = Point(o)
        return self.x0 <= p.x < self.x1 and self.y0 <= p.y < self.y1

    def intersects(self, o):
        return not (self & Rect(o)).is_empty

    def __iter__(self):
        return iter((self.x0, self.y0, self.x1, self.y1))

    def __getitem__(self, i):
        return (self.x0, self.y0, self.x1, self.y1)[i]

    def __len__(self):
        return 4

    def __eq__(self, o):
        try:
            o = Rect(o)
        except (TypeError, ValueError):
            return False
        return tuple(self) == tuple(o)

    def __hash__(self):
        return hash(tuple(self))

    def __and__(self, o):
        o = Rect(o)
        r = Rect(max(self.x0, o.x0), max(self.y0, o.y0), min(self.x1, o.x1), min(self.y1, o.y1))
        if r.is_empty:
            return Rect(0, 0, 0, 0) if (r.x0 > r.x1 or r.y0 > r.y1) else r
        return r

    def __or__(self, o):
        if isinstance(o, Point) or (not isinstance(o, Rect) and len(tuple(o)) == 2):
            p = Point(o)
            return Rect(min(self.x0, p.x), min(self.y0, p.y), max(self.x1, p.x), max(self.y1, p.y))
        o = Rect(o)
        if self.is_empty:
            return Rect(o)
        if o.is_empty:
            return Rect(self)
        return Rect(min(self.x0, o.x0), min(self.y0, o.y0), max(self.x1, o.x1), max(self.y1, o.y1))

    def __add__(self, o):
        if isinstance(o, (int, float)):
            return Rect(self.x0 + o, self.y0 + o, self.x1 + o, self.y1 + o)
        o = tuple(o)
        if len(o) != 4:
            raise ValueError("Rechteck + braucht 4 Werte")
        return Rect(self.x0 + o[0], self.y0 + o[1], self.x1 + o[2], self.y1 + o[3])

    def __sub__(self, o):
        o = tuple(o)
        return Rect(self.x0 - o[0], self.y0 - o[1], self.x1 - o[2], self.y1 - o[3])

    def __mul__(self, m):
        """Transformation: Hülle der vier transformierten Ecken (wie fz.Rect * fz.Matrix)."""
        if isinstance(m, (int, float)):
            return Rect(self.x0 * m, self.y0 * m, self.x1 * m, self.y1 * m)
        m = m if isinstance(m, Matrix) else Matrix(m)
        pts = [Point(x, y) * m for x, y in ((self.x0, self.y0), (self.x1, self.y0),
                                              (self.x0, self.y1), (self.x1, self.y1))]
        xs, ys = [p.x for p in pts], [p.y for p in pts]
        return Rect(min(xs), min(ys), max(xs), max(ys))

    def __repr__(self):
        return "Rect(%g, %g, %g, %g)" % tuple(self)


class PageGeom:
    """Geometrie einer Seite (vom PDF-Dienst geliefert, in der Oberfläche nur gerechnet)."""
    __slots__ = ("rect", "rotation", "rotation_matrix", "derotation_matrix", "xref")

    def __init__(self, info):
        self.rect = Rect(info["rect"])
        self.rotation = int(info["rotation"])
        self.rotation_matrix = Matrix(info["rot"])
        self.derotation_matrix = Matrix(info["derot"])
        self.xref = int(info["xref"])

    def unrotated_rect(self):
        """Seitenfläche in ungedrehten Koordinaten (wie Text-/Anmerkungskoordinaten)."""
        return (Rect(self.rect) * self.derotation_matrix).normalize()

    def view_rect_to_page(self, r):
        return (Rect(r) * self.derotation_matrix).normalize()

    def page_rect_to_view(self, r):
        return (Rect(r) * self.rotation_matrix).normalize()
