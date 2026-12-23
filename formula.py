# -*- coding: utf-8 -*-
"""
Formelsatz für den PDF Editor (LaTeX-ähnliche Schreibweise, ohne Zusatzprogramme).

Unterstützt:
  x^y   x^{n+1}   a_n   a_{ij}   x_i^k          Hoch-/Tiefzahlen (beliebiger Inhalt)
  \\frac{a}{b}                                    Bruch
  \\sqrt{x}   \\sqrt[3]{x}                         Wurzel
  \\alpha … \\omega, \\Gamma … \\Omega              griechische Buchstaben
  \\pm \\times \\cdot \\div \\le \\ge \\neq \\approx \\infty \\to \\in \\sum \\int …   Symbole
  \\sin \\cos \\log \\ln \\lim …                     Funktionsnamen (aufrecht)
  \\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}   Matrix (auch bmatrix, vmatrix, Bmatrix, matrix, cases)
  \\hat{y}  \\bar{x}  \\vec{v}  \\tilde{a}  \\dot{x}  Akzente über dem Zeichen
  \\mathbf{1.14}  \\boldsymbol{x}                  fett
  \\text{Wort}                                     normaler Text
  \\\\                                              neue Zeile
Buchstaben werden wie in der Mathematik kursiv gesetzt, Zahlen und Zeichen aufrecht.
Abstände um =, +, − usw. werden automatisch gesetzt; eigene Abstände: \\,  \\;  \\quad.

Ergebnis von layout(): (items, breite, höhe) im Format von textengine.render_items.
"""
import textengine as te

MAX_LEN = 2000
MAX_DEPTH = 24
MAX_ROWS, MAX_COLS, MAX_CELLS = 30, 20, 300
ENVS = {"matrix": ("", ""), "pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "Bmatrix": ("{", "}"),
        "vmatrix": ("|", "|"), "Vmatrix": ("∥", "∥"), "cases": ("{", "")}
ACCENTS = {"hat": "hat", "widehat": "hat", "bar": "bar", "overline": "bar", "vec": "vec", "tilde": "tilde",
           "widetilde": "tilde", "dot": "dot"}
BOLD_CMDS = {"mathbf", "boldsymbol", "bm", "textbf"}
BLACKBOARD = {"N": "ℕ", "Z": "ℤ", "Q": "ℚ", "R": "ℝ", "C": "ℂ", "P": "ℙ", "H": "ℍ"}


class FormulaError(Exception):
    pass


GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ",
    "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "varpi": "ϖ", "rho": "ρ",
    "sigma": "σ", "varsigma": "ς", "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π",
    "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}
SYMBOLS = {
    "pm": "±", "mp": "∓", "times": "×", "cdot": "·", "div": "÷", "ast": "∗",
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "neq": "≠", "ne": "≠", "approx": "≈",
    "equiv": "≡", "sim": "∼", "simeq": "≃", "propto": "∝", "ll": "≪", "gg": "≫",
    "infty": "∞", "to": "→", "rightarrow": "→", "leftarrow": "←", "Rightarrow": "⇒",
    "Leftarrow": "⇐", "leftrightarrow": "↔", "Leftrightarrow": "⇔", "mapsto": "↦",
    "in": "∈", "notin": "∉", "ni": "∋", "subset": "⊂", "supset": "⊃", "subseteq": "⊆",
    "supseteq": "⊇", "cup": "∪", "cap": "∩", "emptyset": "∅", "varnothing": "∅",
    "forall": "∀", "exists": "∃", "neg": "¬", "land": "∧", "lor": "∨", "oplus": "⊕",
    "otimes": "⊗", "partial": "∂", "nabla": "∇", "angle": "∠", "perp": "⊥",
    "parallel": "∥", "mid": "∣", "circ": "∘", "bullet": "•", "degree": "°",
    "prime": "′", "ldots": "…", "cdots": "⋯", "dots": "…", "hbar": "ℏ", "ell": "ℓ",
    "Re": "ℜ", "Im": "ℑ", "aleph": "ℵ", "langle": "⟨", "rangle": "⟩",
    "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉", "therefore": "∴",
    "because": "∵", "percent": "%", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "R": "ℝ", "C": "ℂ",
    "{": "{", "}": "}", "%": "%", "$": "$", "&": "&", "#": "#", "_": "_", "^": "^",
}
BIG_OPS = {"sum": "∑", "prod": "∏", "int": "∫", "iint": "∬", "oint": "∮", "coprod": "∐",
           "bigcup": "⋃", "bigcap": "⋂"}
FUNCS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh",
         "tanh", "log", "ln", "lg", "exp", "lim", "max", "min", "sup", "inf", "det", "dim",
         "ker", "deg", "gcd", "arg", "mod"}
RELATIONS = set("=<>≤≥≠≈≡∼≃∝≪≫→←⇒⇐↔⇔↦∈∉∋⊂⊃⊆⊇∣∥⊥:")
BINARY = set("+−×·÷±∓∗∘⊕⊗∪∩∧∨")
OPENING = set("([{⟨⌊⌈")
LIMIT_OPS = set("∑∏∐⋃⋂")               # Grenzen darüber/darunter (Integrale: daneben)
SPACES = {",": 0.17, ":": 0.22, ";": 0.28, " ": 0.25, "quad": 1.0, "qquad": 2.0, "!": -0.17}


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------
# Knoten: ("t", text, kursiv, aufrecht_erzwungen) | ("big", zeichen) | ("grp", [knoten])
#         ("frac", a, b) | ("sqrt", index|None, körper) | ("scr", basis, hoch|None, tief|None)
#         ("sp", em) | ("nl",) | ("delim", links, [knoten], rechts)

class _Parser:
    def __init__(self, src):
        if len(src) > MAX_LEN:
            raise FormulaError("Die Formel ist zu lang (höchstens %d Zeichen)." % MAX_LEN)
        self.s = src
        self.i = 0
        self.depth = 0
        self.env = 0             # >0: innerhalb \\begin … \\end (dort trennen & und \\\\ die Zellen)

    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else ""

    def parse(self, until=None):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError("Die Formel ist zu tief verschachtelt.")
        nodes = []
        while self.i < len(self.s):
            c = self.peek()
            if until and c == until:
                break
            if self.env and (c == "&" or self.s.startswith("\\\\", self.i)
                             or (self.s.startswith("\\end", self.i) and not self.s[self.i + 4:self.i + 5].isalpha())):
                break
            if c == "}":
                raise FormulaError("Zu viele schliessende Klammern «}» (Position %d)." % (self.i + 1))
            if c in "^_":
                self.i += 1
                arg = self.script_arg()
                if arg is None:
                    raise FormulaError("Nach «%s» fehlt etwas (Position %d)." % (c, self.i))
                base = nodes.pop() if nodes else ("t", "", False, False)
                if base[0] != "scr":
                    base = ("scr", base, None, None)
                _, b, sup, sub = base
                if c == "^":
                    if sup is not None:
                        raise FormulaError("Doppelte Hochzahl – mit {…} gruppieren, z. B. x^{ab}.")
                    sup = arg
                else:
                    if sub is not None:
                        raise FormulaError("Doppelte Tiefzahl – mit {…} gruppieren, z. B. x_{ab}.")
                    sub = arg
                nodes.append(("scr", b, sup, sub))
                continue
            a = self.atom()
            if a is not None:
                nodes.append(a)
        self.depth -= 1
        return nodes

    def parse_one(self):
        """Ein Element samt Hoch-/Tiefzahlen (für \\left … \\right)."""
        nodes = []
        a = self.atom()
        if a is not None:
            nodes.append(a)
        while self.peek() in ("^", "_") and self.peek():
            c = self.peek()
            self.i += 1
            arg = self.script_arg()
            if arg is None:
                raise FormulaError("Nach «%s» fehlt etwas." % c)
            base = nodes.pop() if nodes else ("t", "", False, False)
            if base[0] != "scr":
                base = ("scr", base, None, None)
            _, b, sup, sub = base
            nodes.append(("scr", b, arg if c == "^" else sup, arg if c == "_" else sub))
        return nodes

    def script_arg(self):
        """Inhalt einer Hoch-/Tiefzahl: {…}, eine ganze Zahl (x^12 = x hoch 12) oder ein Zeichen/Befehl."""
        while self.peek() == " ":
            self.i += 1
        j = self.i
        while j < len(self.s) and self.s[j].isdigit():
            j += 1
        if j - self.i > 1:
            num = self.s[self.i:j]
            self.i = j
            return ("t", num, False, True)
        return self.atom()

    def group(self):
        if self.peek() != "{":
            raise FormulaError("Hier wird «{» erwartet (Position %d)." % (self.i + 1))
        self.i += 1
        env, self.env = self.env, 0
        nodes = self.parse(until="}")
        self.env = env
        if self.peek() != "}":
            raise FormulaError("Eine Klammer «{» wird nicht geschlossen.")
        self.i += 1
        return ("grp", nodes)

    def raw_group(self):
        """Inhalt von {…} als Text (für \\text)."""
        if self.peek() != "{":
            raise FormulaError("Nach \\text wird «{» erwartet.")
        level, start = 0, self.i
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == "{":
                level += 1
            elif c == "}":
                level -= 1
                if level == 0:
                    self.i += 1
                    return self.s[start + 1:self.i - 1]
            self.i += 1
        raise FormulaError("Eine Klammer «{» wird nicht geschlossen.")

    def atom(self):
        c = self.peek()
        if not c:
            return None
        if c == "{":
            return self.group()
        if c == "\\":
            return self.command()
        self.i += 1
        if c == "\n":
            return ("sp", 0.0) if self.env else ("nl",)
        if c in " \t\r":
            return ("sp", 0.0)                       # Leerzeichen setzt der Formelsatz selbst (wie LaTeX)
        if c == "-":
            return ("t", "−", False, True)          # echtes Minuszeichen
        return ("t", c, c.isalpha() and c.isascii(), False)

    def delimiter(self):
        """Zeichen nach \\left / \\right: ( ) [ ] | . \\{ \\} \\langle …"""
        c = self.peek()
        if not c:
            raise FormulaError("Nach \\left bzw. \\right fehlt die Klammer.")
        if c == "\\":
            self.i += 1
            start = self.i
            while self.i < len(self.s) and self.s[self.i].isalpha():
                self.i += 1
            name = self.s[start:self.i]
            if not name and self.i < len(self.s):
                name = self.s[self.i]
                self.i += 1
            return SYMBOLS.get(name, "")
        self.i += 1
        return "" if c == "." else c

    def environment(self, env):
        """\\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix} usw. -> Klammer um ein Zellenraster."""
        if env not in ENVS:
            raise FormulaError("Unbekannte Umgebung «%s» (erlaubt: %s)." % (env, ", ".join(sorted(ENVS))))
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError("Die Formel ist zu tief verschachtelt.")
        self.env += 1
        rows, cells = [[]], 0
        while True:
            rows[-1].append(self.parse())
            cells += 1
            if len(rows) > MAX_ROWS or len(rows[-1]) > MAX_COLS or cells > MAX_CELLS:
                raise FormulaError("Die Matrix ist zu gross (höchstens %d Zeilen, %d Spalten)." % (MAX_ROWS, MAX_COLS))
            if self.peek() == "&":
                self.i += 1
            elif self.s.startswith("\\\\", self.i):
                self.i += 2
                rows.append([])
            elif self.s.startswith("\\end", self.i):
                self.i += 4
                if self.raw_group().strip() != env:
                    raise FormulaError("\\begin{%s} wird nicht mit \\end{%s} geschlossen." % (env, env))
                break
            else:
                raise FormulaError("Zu \\begin{%s} fehlt das \\end{%s}." % (env, env))
        self.env -= 1
        self.depth -= 1
        if len(rows) > 1 and rows[-1] == [[]]:       # \\ vor \\end: keine leere Schlusszeile
            rows.pop()
        left, right = ENVS[env]
        grid = ("grid", rows, "l" if env == "cases" else "c")
        return ("delim", left, [grid], right) if (left or right) else grid

    def command(self):
        self.i += 1
        if self.i >= len(self.s):
            return ("t", "\\", False, True)
        c = self.s[self.i]
        if not c.isalpha():
            self.i += 1
            if c == "\\":
                return ("nl",)
            if c in SPACES:
                return ("sp", SPACES[c])
            return ("t", SYMBOLS.get(c, c), False, True)
        start = self.i
        while self.i < len(self.s) and self.s[self.i].isalpha():
            self.i += 1
        name = self.s[start:self.i]
        if name == "frac":
            return ("frac", self.group(), self.group())
        if name == "sqrt":
            idx = None
            if self.peek() == "[":
                self.i += 1
                idx = ("grp", self.parse(until="]"))
                if self.peek() != "]":
                    raise FormulaError("«[» bei \\sqrt wird nicht geschlossen.")
                self.i += 1
            return ("sqrt", idx, self.group())
        if name == "begin":
            return self.environment(self.raw_group().strip())
        if name == "end":
            raise FormulaError("\\end ohne passendes \\begin.")
        if name in ACCENTS:
            arg = self.script_arg()
            if arg is None:
                raise FormulaError("Nach \\%s fehlt das Zeichen." % name)
            return ("acc", ACCENTS[name], arg)
        if name in BOLD_CMDS:
            arg = self.script_arg()
            if arg is None:
                raise FormulaError("Nach \\%s fehlt der Inhalt." % name)
            return ("bf", arg)
        if name == "mathbb":
            arg = self.script_arg()
            if arg is not None and arg[0] == "grp" and len(arg[1]) == 1:
                arg = arg[1][0]
            if arg is not None and arg[0] == "t" and arg[1] in BLACKBOARD:
                return ("t", BLACKBOARD[arg[1]], False, True)
            return arg or ("t", "", False, True)
        if name in ("mathit", "mathcal", "mathsf", "operatorname"):
            return self.script_arg() or ("t", "", False, True)
        if name in ("text", "mathrm", "textrm"):
            return ("t", self.raw_group(), False, True)
        if name in GREEK:
            return ("t", GREEK[name], name[0].islower(), False)
        if name in BIG_OPS:
            return ("big", BIG_OPS[name])
        if name in SYMBOLS:
            return ("t", SYMBOLS[name], False, True)
        if name in FUNCS:
            return ("t", name, False, True)
        if name in SPACES:
            return ("sp", SPACES[name])
        if name == "left":
            left = self.delimiter()
            self.depth += 1
            if self.depth > MAX_DEPTH:
                raise FormulaError("Die Formel ist zu tief verschachtelt.")
            inner = []
            while True:
                if self.i >= len(self.s):
                    raise FormulaError("Zu \\left fehlt das passende \\right.")
                if self.s.startswith("\\right", self.i) and not self.s[self.i + 6:self.i + 7].isalpha():
                    self.i += 6
                    right = self.delimiter()
                    break
                inner += self.parse_one()
            self.depth -= 1
            return ("delim", left, inner, right)
        if name == "right":
            raise FormulaError("\\right ohne passendes \\left.")
        if name in ("big", "Big", "displaystyle"):
            return ("sp", 0)
        raise FormulaError("Unbekannter Befehl «\\%s»." % name)


def parse(src):
    p = _Parser(src or "")
    nodes = p.parse()
    if p.i < len(p.s):
        raise FormulaError("Unerwartetes Zeichen «%s» (Position %d)." % (p.peek(), p.i + 1))
    return nodes


# --------------------------------------------------------------------------
# Layout (y-Achse nach unten, Grundlinie bei y = 0)
# --------------------------------------------------------------------------
class _Box:
    __slots__ = ("w", "asc", "desc", "items")

    def __init__(self, w=0.0, asc=0.0, desc=0.0, items=None):
        self.w, self.asc, self.desc, self.items = w, asc, desc, items or []

    def shifted(self, dx, dy):
        out = []
        for it in self.items:
            if it[0] == "t":
                out.append(("t", it[1] + dx, it[2] + dy) + it[3:])
            elif it[0] == "l":
                out.append(("l", it[1] + dx, it[2] + dy, it[3] + dx, it[4] + dy, it[5]))
            else:
                out.append(("p", [(x + dx, y + dy) for x, y in it[1]], it[2]))
        return out


class _Layout:
    def __init__(self, spec, bold=False):
        self.spec = spec
        self.bold = bold
        self.script = 0          # >0: innerhalb von Hoch-/Tiefzahlen (dort enger setzen)

    def small_node(self, n, size):
        self.script += 1
        try:
            return self.node(n, size)
        finally:
            self.script -= 1

    def text(self, s, size, italic):
        fs = te.fontset(self.spec, self.bold, italic)
        w = fs.width(s, size)
        if italic:
            w += 0.04 * size          # etwas Luft nach kursiven Buchstaben
        return _Box(w, 0.72 * size, 0.22 * size, [("t", 0.0, 0.0, s, size, self.bold, italic)])

    def seq(self, nodes, size):
        rows, cur = [], []
        for n in nodes:
            if n[0] == "nl":
                rows.append(cur)
                cur = []
            else:
                cur.append(n)
        rows.append(cur)
        if len(rows) > 1:
            return self.rows([self.line(r, size) for r in rows], size)
        return self.line(cur, size)

    @staticmethod
    def kind(n):
        """Art eines Elements für die Abstände (wie im Formelsatz üblich)."""
        if n[0] == "scr":
            return _Layout.kind(n[1])
        if n[0] == "big":
            return "op"
        if n[0] == "t" and len(n[1]) == 1:
            c = n[1]
            if c in RELATIONS:
                return "rel"
            if c in BINARY:
                return "bin"
            if c in OPENING:
                return "open"
            if c in ",;":
                return "punct"
        if n[0] == "sp":
            return "sp"
        return "ord"

    def line(self, nodes, size):
        box = _Box(0.0, 0.72 * size, 0.22 * size)
        prev = None
        small = self.script > 0                # in Hoch-/Tiefzahlen enger setzen
        for n in nodes:
            k = self.kind(n)
            if k == "bin" and prev in (None, "rel", "bin", "open", "punct", "op"):
                k = "ord"                       # Vorzeichen, z. B. −3
            gap = 0.0
            if k == "rel" and prev is not None:
                gap = 0.0 if small else 0.28
            elif k == "bin":
                gap = 0.0 if small else 0.22
            elif prev in ("rel",) and k not in ("punct",):
                gap = 0.0 if small else 0.28
            elif prev == "bin":
                gap = 0.0 if small else 0.22
            elif prev == "punct":
                gap = 0.0 if small else 0.17
            elif prev == "op" and k in ("ord", "op", "open"):
                gap = 0.12
            box.w += gap * size
            b = self.node(n, size)
            box.items += b.shifted(box.w, 0)
            box.w += b.w
            box.asc = max(box.asc, b.asc)
            box.desc = max(box.desc, b.desc)
            if k != "sp":
                prev = k
        return box

    def rows(self, boxes, size):
        out = _Box(max(b.w for b in boxes))
        y, first = 0.0, True
        for b in boxes:
            if not first:
                y += b.asc
            out.items += b.shifted(0, y)
            if first:
                out.asc = b.asc
                first = False
            y += b.desc + 0.35 * size
        out.desc = y - 0.35 * size
        return out

    def node(self, n, size):
        k = n[0]
        if k == "t":
            return self.text(n[1], size, n[2] and not n[3])
        if k == "sp":
            return _Box(n[1] * size, 0, 0)
        if k == "grp":
            return self.seq(n[1], size)
        if k == "big":
            s = size * 1.35
            b = self.text(n[1], s, False)
            items = b.shifted(0.05 * size, 0.18 * size)
            return _Box(b.w + 0.1 * size, 0.95 * s, 0.3 * s, items)
        if k == "scr":
            return self.scripts(n, size)
        if k == "frac":
            return self.frac(n, size)
        if k == "sqrt":
            return self.sqrt(n, size)
        if k == "delim":
            return self.delim(n, size)
        if k == "grid":
            return self.grid(n, size)
        if k == "acc":
            return self.accent(n, size)
        if k == "bf":
            old, self.bold = self.bold, True
            try:
                return self.node(n[1], size)
            finally:
                self.bold = old
        return _Box()

    def grid(self, n, size):
        """Matrix: Spalten zentriert (cases: linksbündig), Mitte auf der Mathe-Achse."""
        _, rows, align = n
        boxes = [[self.seq(c, size) for c in r] for r in rows]
        ncol = max(len(r) for r in boxes)
        colw = [0.0] * ncol
        for r in boxes:
            for j, b in enumerate(r):
                colw[j] = max(colw[j], b.w)
        asc = [max([b.asc for b in r] + [0.72 * size]) for r in boxes]
        desc = [max([b.desc for b in r] + [0.22 * size]) for r in boxes]
        gapx, gapy, axis = 1.0 * size, 0.3 * size, 0.27 * size
        tops, y = [], 0.0
        for i in range(len(boxes)):
            tops.append(y)
            y += asc[i] + desc[i] + gapy
        total = y - gapy
        out = _Box(sum(colw) + gapx * (ncol - 1), axis + total / 2, total / 2 - axis)
        xs, x = [], 0.0
        for w in colw:
            xs.append(x)
            x += w + gapx
        for i, r in enumerate(boxes):
            yb = tops[i] + asc[i] - axis - total / 2
            for j, b in enumerate(r):
                dx = xs[j] + (0.0 if align == "l" else (colw[j] - b.w) / 2)
                out.items += b.shifted(dx, yb)
        return out

    def accent(self, n, size):
        """\\hat, \\bar, \\vec, \\tilde, \\dot über dem Zeichen."""
        import math
        _, kind, body_n = n
        body = self.node(body_n, size)
        lw = max(0.055 * size, 0.5)
        low = body_n[0] == "t" and len(body_n[1]) == 1 and body_n[1].islower() and body_n[1] not in "bdfhklt"
        top = max(0.5 * size if low else body.asc, 0.45 * size)
        y = -(top + 0.1 * size)
        cx, s = body.w / 2, size
        out = _Box(body.w, max(body.asc, -y + 0.12 * size), body.desc, list(body.items))
        if kind == "hat":
            out.items.append(("p", [(cx - 0.2 * s, y + 0.1 * s), (cx, y - 0.06 * s), (cx + 0.2 * s, y + 0.1 * s)], lw))
        elif kind == "bar":
            out.items.append(("l", 0.0, y, body.w, y, lw))
        elif kind == "vec":
            out.items.append(("l", cx - 0.25 * s, y, cx + 0.25 * s, y, lw))
            out.items.append(("p", [(cx + 0.14 * s, y - 0.08 * s), (cx + 0.25 * s, y), (cx + 0.14 * s, y + 0.08 * s)], lw))
        elif kind == "tilde":
            pts = [(cx - 0.22 * s + 0.44 * s * t / 10, y + 0.05 * s * math.sin(2 * math.pi * t / 10))
                   for t in range(11)]
            out.items.append(("p", pts, lw))
        else:                                              # dot
            out.items.append(("l", cx, y, cx + 0.01 * s, y, max(lw * 2.2, 1.0)))
        return out

    @staticmethod
    def _quad(p0, c, p1, n=8):
        return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p1[0],
                 (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p1[1]) for t in (k / n for k in range(n + 1))]

    def drawn_delim(self, ch, x0, top, h, size, mirror):
        """Dünne gezeichnete Klammer (Matrizen): ( ) [ ] { } | ‖ als Linienzug. Rückgabe: (items, breite)."""
        lw = max(0.05 * size, 0.5)
        ch = {")": "(", "]": "[", "}": "{"}.get(ch, ch)
        w = {"(": 0.26 * size + 0.035 * h, "[": 0.26 * size, "{": 0.34 * size, "|": 0.08 * size,
             "∥": 0.2 * size}.get(ch, 0.3 * size)
        q = self._quad
        if ch == "(":
            pts = [(w * abs(2 * t - 1) ** 2.8, top + t * h) for t in (k / 32 for k in range(33))]
            pts = [(0.9 * px + 0.05 * w, py) for px, py in pts]
        elif ch == "[":
            pts = [(w * 0.9, top), (w * 0.1, top), (w * 0.1, top + h), (w * 0.9, top + h)]
        elif ch == "{":
            m = top + h / 2
            pts = (q((w, top), (w * 0.5, top), (w * 0.5, top + 0.12 * h), 6) + [(w * 0.5, m - 0.12 * h)]
                   + q((w * 0.5, m - 0.12 * h), (w * 0.5, m), (0.0, m), 6) + q((0.0, m), (w * 0.5, m), (w * 0.5, m + 0.12 * h), 6)
                   + [(w * 0.5, top + 0.88 * h)] + q((w * 0.5, top + 0.88 * h), (w * 0.5, top + h), (w, top + h), 6))
        elif ch == "∥":
            items = [("l", x0 + w * 0.2, top, x0 + w * 0.2, top + h, lw), ("l", x0 + w * 0.8, top, x0 + w * 0.8, top + h, lw)]
            return items, w
        else:                                               # |
            return [("l", x0 + w / 2, top, x0 + w / 2, top + h, lw)], w
        if mirror:
            pts = [(w - px, py) for px, py in pts]
        return [("p", [(x0 + px, py) for px, py in pts], lw)], w

    def delim(self, n, size):
        _, left, nodes, right = n
        body = self.seq(nodes, size)
        if any(x[0] == "grid" for x in nodes):
            return self.grid_delim(left, right, body, size)
        h = max(body.asc + body.desc, 0.94 * size)
        dsize = max(size, h * 1.08)                 # Klammergrösse passend zum Inhalt
        out = _Box(0.0, max(body.asc, 0.72 * size), max(body.desc, 0.22 * size))

        def glyph(ch):
            if not ch:
                return _Box()
            g = self.text(ch, dsize, False)
            # Klammer vertikal am Inhalt zentrieren
            center = (body.desc - body.asc) / 2
            baseline = center + 0.32 * dsize
            return _Box(g.w, 0, 0, g.shifted(0, baseline))
        lg, rg = glyph(left), glyph(right)
        pad = 0.14 * size if any(x[0] == "grid" for x in nodes) else 0.0     # Matrix: Luft zur Klammer
        out.items += lg.items
        out.items += body.shifted(lg.w + pad, 0)
        out.items += rg.shifted(lg.w + 2 * pad + body.w, 0)
        out.w = lg.w + 2 * pad + body.w + rg.w
        return out

    def grid_delim(self, left, right, body, size):
        pad = 0.14 * size
        top, h = -(body.asc + 0.08 * size), body.asc + body.desc + 0.16 * size
        li, lw_ = self.drawn_delim(left, 0.0, top, h, size, False) if left else ([], 0.0)
        out = _Box(0.0, body.asc + 0.08 * size, body.desc + 0.08 * size)
        out.items += li
        out.items += body.shifted(lw_ + pad, 0)
        ri, rw = self.drawn_delim(right, lw_ + 2 * pad + body.w, top, h, size, True) if right else ([], 0.0)
        out.items += ri
        out.w = lw_ + 2 * pad + body.w + rw
        return out

    def limits(self, n, size):
        """∑, ∏ …: Grenzen zentriert darüber und darunter."""
        _, base_n, sup_n, sub_n = n
        base = self.node(base_n, size)
        small = max(size * 0.7, 4.0)
        sup = self.small_node(sup_n, small) if sup_n is not None else None
        sub = self.small_node(sub_n, small) if sub_n is not None else None
        w = max(base.w, sup.w if sup else 0, sub.w if sub else 0)
        out = _Box(w, base.asc, base.desc, base.shifted((w - base.w) / 2, 0))
        gap = 0.12 * size
        if sup is not None:
            y = -(base.asc + gap + sup.desc)
            out.items += sup.shifted((w - sup.w) / 2, y)
            out.asc = -y + sup.asc
        if sub is not None:
            y = base.desc + gap + sub.asc
            out.items += sub.shifted((w - sub.w) / 2, y)
            out.desc = y + sub.desc
        return out

    def scripts(self, n, size):
        _, base_n, sup_n, sub_n = n
        if base_n[0] == "big" and base_n[1] in LIMIT_OPS and not self.script:
            return self.limits(n, size)
        base = self.node(base_n, size)
        small = max(size * 0.7, 4.0)
        out = _Box(base.w, base.asc, base.desc, list(base.items))
        extra = 0.0
        if sup_n is not None:
            sup = self.small_node(sup_n, small)
            rise = max(0.42 * size, base.asc - 0.45 * sup.asc)
            out.items += sup.shifted(base.w, -rise)
            out.asc = max(out.asc, rise + sup.asc)
            extra = max(extra, sup.w)
        if sub_n is not None:
            sub = self.small_node(sub_n, small)
            drop = 0.2 * size if sup_n is None else 0.28 * size
            drop = max(drop, base.desc * 0.6)
            out.items += sub.shifted(base.w, drop)
            out.desc = max(out.desc, drop + sub.desc)
            extra = max(extra, sub.w)
        out.w = base.w + extra + 0.03 * size
        return out

    def frac(self, n, size):
        small = max(size * 0.85, 4.0)
        num = self.node(n[1], small)
        den = self.node(n[2], small)
        axis, gap = 0.27 * size, 0.14 * size
        thick = max(0.055 * size, 0.5)
        pad = 0.12 * size
        w = max(num.w, den.w) + 2 * pad
        out = _Box(w)
        ny = -(axis + gap + num.desc)
        dy = -axis + gap + den.asc
        out.items += num.shifted((w - num.w) / 2, ny)
        out.items += den.shifted((w - den.w) / 2, dy)
        out.items.append(("l", pad * 0.5, -axis, w - pad * 0.5, -axis, thick))
        out.asc = axis + gap + num.desc + num.asc
        out.desc = dy + den.desc
        out.w = w + 0.08 * size
        return out

    def sqrt(self, n, size):
        _, idx_n, body_n = n
        body = self.node(body_n, size)
        pad = 0.12 * size
        top = body.asc + pad
        lw = max(0.055 * size, 0.5)
        x0 = 0.0
        idx_items = []
        if idx_n is not None:
            idx = self.small_node(idx_n, max(size * 0.55, 4.0))
            x0 = max(0.0, idx.w - 0.25 * size)
            idx_items = idx.shifted(0, -(0.35 * size + idx.desc))
        rad = [(x0 + 0.02 * size, -0.28 * size), (x0 + 0.14 * size, -0.36 * size),
               (x0 + 0.3 * size, body.desc), (x0 + 0.5 * size, -top),
               (x0 + 0.55 * size + body.w + 0.08 * size, -top)]
        out = _Box(x0 + 0.55 * size + body.w + 0.15 * size, top + lw, max(body.desc, 0.22 * size))
        out.items = idx_items + body.shifted(x0 + 0.55 * size, 0) + [("p", rad, lw)]
        return out


def layout(src, spec=None, size=14.0, bold=False):
    """Formel setzen. Gibt (items, breite, höhe) mit Ursprung oben links zurück."""
    nodes = parse(src)
    lay = _Layout(spec or {"family": "serif"}, bold)
    box = lay.seq(nodes, size)
    pad = 0.06 * size
    items = box.shifted(pad, box.asc + pad)
    return items, box.w + 2 * pad, box.asc + box.desc + 2 * pad


# Schnellwahl für den Formel-Dialog: (Beschriftung, einzufügender Text, Tooltip)
PALETTE = [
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
