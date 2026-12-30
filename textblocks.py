# -*- coding: utf-8 -*-
"""
Textblöcke (Absätze) einer Seite erkennen – für das Werkzeug «Text bearbeiten».
Läuft nur im PDF-Dienst (verwendet die Textauswertung der PDF-Engine). Aus pdf_editor.py (bis 1.9.4) übernommen.
"""
import bisect
import math
import re
import time

import pymupdf as fz

# --------------------------------------------------------------------------
# Textblöcke erkennen (Absätze statt Einzelteile)
# --------------------------------------------------------------------------
LIST_MARK = re.compile(r"^\s*(\(?[a-zA-Z0-9]{1,3}[\).]|[•·▪◦‣\-–—*])\s")


def _span_bold(s):
    f = s["font"].lower()
    return bool(s["flags"] & 16) or "bold" in f or "black" in f or "heavy" in f


def _span_italic(s):
    f = s["font"].lower()
    return bool(s["flags"] & 2) or "italic" in f or "oblique" in f


MAX_SPANS = 100_000      # ab 2.1.1: mehr Textteile auf einer Seite -> Seitentext dort nicht bearbeitbar (Schutz vor
                         # absichtlich zerstückeltem Text; normale Seiten haben wenige tausend)
MAX_BLOCK_SPANS = 10_000 # ab 2.1.1: Blöcke aus mehr Teilen bietet der Dienst nicht zum Bearbeiten an
_BUCKET = 8.0            # Raster (pt) für die Suche nach Nachbarzeilen
MAX_SPAN_HEIGHT = 5000.0 # höhere Textteile (manipuliert) werden übergangen
MAX_COORD = 1e6          # Koordinaten ausserhalb ±MAX_COORD (manipuliert) -> Textteil übergangen
# ab 2.1.2: harte Grenzen für Laufzeit und Speicher. 2.1.1 begrenzte nur die Zahl der Textteile; 2'000 Teile mit
# knapp 5'000 pt Höhe (je 625 Rasterzellen, alle in denselben Zellen) brauchten trotzdem 101 s, ein einziges Teil mit
# Schriftgrösse 1e30 blockierte die Suche nach Symbol-Nachbarn unbegrenzt. Jetzt zählt jede Rasterzelle und jeder
# Vergleich gegen ein festes Budget; wird eine Grenze erreicht, gibt es auf dieser Seite keine bearbeitbaren Blöcke
# (Status «limit» – nie ein Teilergebnis, das wie ein vollständiges aussieht).
MAX_FONT_SIZE = MAX_SPAN_HEIGHT          # grössere/negative/NaN-Schriftgrössen -> Textteil übergangen
MAX_CELLS_PER_ENTRY = 2500               # Rasterzellen je Zeile/Abfrage (~20'000 pt; ein Textteil hat höchstens 626)
MAX_GRID_ENTRIES = 1_000_000             # Rastereinträge insgesamt (Speicher)
MAX_CANDIDATES = 4096                    # Kandidaten je Vergleich (normale Seiten: unter 100)
WORK_BUDGET = 3_000_000                  # Arbeitsschritte insgesamt (Zellen + Kandidaten + Blockvergleiche);
                                         # legitime Extremseite mit 50'000 Teilen: 0.57 Mio. (2.1.2: 6 -> 3 Mio.)
TIME_BUDGET = 15.0                       # Sekunden (zusätzliche Sicherung; die Anfrage selbst hat 60 s)

STATUS_OK = "ok"              # alle Textteile ausgewertet
STATUS_PARTIAL = "partial"    # Textteile mit unsinnigen Massen übergangen – der Rest ist vollständig ausgewertet
STATUS_LIMIT = "limit"        # Schutzgrenze erreicht – keine bearbeitbaren Blöcke auf dieser Seite


class TextLimit(Exception):
    """Schutzgrenze der Textgruppierung erreicht (manipulierte oder extrem zerstückelte Seite)."""


class _Budget:
    """Zählt Arbeitsschritte und Rastereinträge; wirft TextLimit, sobald eine Grenze überschritten ist."""

    def __init__(self, work=None, entries=None, seconds=None):
        self.work_left = WORK_BUDGET if work is None else work
        self.entries_left = MAX_GRID_ENTRIES if entries is None else entries
        self.deadline = time.monotonic() + (TIME_BUDGET if seconds is None else seconds)
        self._tick = 0

    def spend(self, n=1):
        self.work_left -= n
        if self.work_left < 0:
            raise TextLimit("Arbeitsbudget")
        self._tick += n
        if self._tick >= 4096:
            self._tick = 0
            if time.monotonic() > self.deadline:
                raise TextLimit("Zeitgrenze")

    def entries(self, n):
        self.entries_left -= n
        if self.entries_left < 0:
            raise TextLimit("Rastereinträge")


def _buckets(y0, y1, budget=None):
    lo, hi = int(y0 // _BUCKET), int(y1 // _BUCKET)
    if hi - lo + 1 > MAX_CELLS_PER_ENTRY:
        raise TextLimit("Rasterzellen je Eintrag")
    if budget is not None:
        budget.spend(hi - lo + 1)
    return range(lo, hi + 1)


def _finite(*vals):
    return all(isinstance(v, (int, float)) and math.isfinite(v) for v in vals)


def _valid_span(s):
    """Textteil mit sinnvollen Massen? (endlich, nicht riesig; manipulierte PDFs liefern NaN/∞/1e30)"""
    bb, size, org = s["bbox"], s.get("size"), s.get("origin") or (0.0, 0.0)
    return (_finite(*bb) and all(abs(v) < MAX_COORD for v in bb) and 0 <= bb.height <= MAX_SPAN_HEIGHT
            and _finite(size) and 0 <= size <= MAX_FONT_SIZE and len(org) == 2 and _finite(*org)
            and all(abs(v) < MAX_COORD for v in org))


def analyze_blocks(page_dict, exclude=(), budget=None):
    """
    Wie group_blocks, aber mit Auskunft, ob die Auswertung vollständig war (ab 2.1.2).
    Rückgabe (blöcke, status, übergangen): status STATUS_OK | STATUS_PARTIAL (Textteile mit unsinnigen Massen
    übergangen) | STATUS_LIMIT (Schutzgrenze erreicht, blöcke = []).
    """
    try:
        blocks, skipped = _group(page_dict, exclude, budget or _Budget())
    except TextLimit:
        return [], STATUS_LIMIT, 0
    return blocks, STATUS_PARTIAL if skipped else STATUS_OK, skipped


STATUS_ERROR = "error"        # technischer Fehler bei der Auswertung (nur vom Dienst gemeldet)


def editable_blocks(page_dict, exclude=()):
    """
    Blöcke, die der Dienst zum Bearbeiten anbietet (ab 2.1.2), und der Status der Auswertung.
    Ohne Blöcke aus mehr als MAX_BLOCK_SPANS Teilen (-> STATUS_PARTIAL) und ohne Blöcke, deren Mitte in einem eigenen
    Textfeld liegt. Beide Prüfungen laufen im selben Arbeitsbudget (2.1.1: Blöcke × Textfelder ohne Grenze).
    """
    budget = _Budget()
    blocks, status, _skipped = analyze_blocks(page_dict, exclude, budget)
    if status == STATUS_LIMIT:
        return [], status
    try:
        own = _Exclusions(exclude, budget)
        out = []
        for b in blocks:
            if len(b["spans"]) > MAX_BLOCK_SPANS:
                status = STATUS_PARTIAL     # zerstückelter Riesenblock -> nicht bearbeitbar
                continue
            r = b["rect"]
            if own.contains(fz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2), budget):
                continue
            out.append(b)
    except TextLimit:
        return [], STATUS_LIMIT
    return out, status


def group_blocks(page_dict, exclude=()):
    """
    Fasst die Textteile einer Seite zu Absätzen zusammen. PDF-Programme zerlegen Text oft in viele
    Einzelteile (z. B. bei Formeln, Hoch-/Tiefzahlen, Schriftwechseln) – hier werden sie wieder zu
    Zeilen und die Zeilen zu Blöcken verbunden.
    exclude: Rechtecke eigener Textfelder – deren Text wird vorher weggelassen (ab 2.1.0). Sonst konnte er mit
    Seitentext direkt darunter zu einem Block verschmelzen, und dieser Seitentext war nicht mehr bearbeitbar.
    Ab 2.1.1: Nachbarn über ein Höhenraster statt über alle Zeilen. Ab 2.1.2: feste Grenzen für Arbeit, Speicher und
    Zeit (analyze_blocks); bei Erreichen einer Grenze keine Blöcke.
    """
    return analyze_blocks(page_dict, exclude)[0]


_EXCL_CELL = 64.0           # Raster (pt) für die Rechtecke eigener Textfelder (ab 2.1.2)
MAX_EXCL_CELLS = 4096       # Zellen je Rechteck; grössere Rechtecke werden einzeln geprüft …
MAX_EXCL_LARGE = 64         # … aber höchstens so viele (sonst Schutzgrenze)


class _Exclusions:
    """
    Rechtecke eigener Textfelder, nach Rasterzellen geordnet (ab 2.1.2). 2.1.1 verglich jeden Textteil mit JEDEM
    Rechteck: 20'000 Rechtecke × viele Textteile = 12.5 s je Seitenabfrage. Das Raster liefert nur die Rechtecke
    in der Nähe; die eigentliche Prüfung bleibt Rect.contains() (MuPDF, float32) – das Ergebnis ist unverändert.
    Jedes Rechteck wird mit einer Zelle Rand eingetragen, damit Rundung an Zellgrenzen nichts verliert.
    """

    def __init__(self, rects, budget):
        self.cells, self.large = {}, []
        for r in rects:
            r = fz.Rect(r)
            if any(math.isnan(v) for v in r) or r.is_empty:
                continue                # enthält keinen Punkt (gleiches Ergebnis wie contains())
            x0, y0, x1, y1 = (max(-MAX_COORD, min(MAX_COORD, v)) for v in r)   # Textteile liegen in ±MAX_COORD
            cx0, cy0 = int(x0 // _EXCL_CELL) - 1, int(y0 // _EXCL_CELL) - 1
            cx1, cy1 = int(x1 // _EXCL_CELL) + 1, int(y1 // _EXCL_CELL) + 1
            n = (cx1 - cx0 + 1) * (cy1 - cy0 + 1)
            if n > MAX_EXCL_CELLS:
                if len(self.large) >= MAX_EXCL_LARGE:
                    raise TextLimit("grosse Textfeld-Rechtecke")
                self.large.append(r)
                budget.spend(1)
                continue
            budget.entries(n)
            budget.spend(n)
            for cx in range(cx0, cx1 + 1):
                for cy in range(cy0, cy1 + 1):
                    cell = self.cells.setdefault((cx, cy), [])
                    if len(cell) >= MAX_CANDIDATES:
                        raise TextLimit("Textfeld-Rechtecke je Zelle")
                    cell.append(r)

    def contains(self, point, budget):
        near = self.cells.get((int(point.x // _EXCL_CELL), int(point.y // _EXCL_CELL)), ())
        budget.spend(1 + len(near) + len(self.large))
        return any(r.contains(point) for r in near) or any(r.contains(point) for r in self.large)


def _group(page_dict, exclude, budget):
    exclude = _Exclusions(exclude, budget)
    spans, skipped = [], 0
    for b in page_dict.get("blocks", []):
        for line in b.get("lines", []):
            if abs(line.get("dir", (1, 0))[1]) > 0.01:
                continue            # gedrehten Text nicht bearbeiten
            for s in line["spans"]:
                if s["text"].strip():
                    if len(spans) >= MAX_SPANS:
                        raise TextLimit("Textteile")
                    budget.spend(1)
                    s = dict(s)
                    s["dir"] = line.get("dir", (1, 0))
                    s["bbox"] = fz.Rect(s["bbox"])
                    if not _valid_span(s):
                        skipped += 1        # unsinnige Masse (manipulierte PDF) – würden das Raster sprengen
                        continue
                    bb = s["bbox"]
                    c = fz.Point((bb.x0 + bb.x1) / 2, (bb.y0 + bb.y1) / 2)
                    if exclude.contains(c, budget):
                        continue
                    spans.append(s)
    if not spans:
        return [], skipped
    # 1) Zeilen: Teile mit gemeinsamer Höhe und kleinem Abstand
    spans.sort(key=lambda s: (s["bbox"].x0))
    lines, grid = [], {}

    def register(ln, old=None):
        if old is not None:
            cells = _buckets(old.y0, old.y1, budget)
            for k in cells:
                grid[k].discard(ln["i"])
            budget.entries(-len(cells))
        cells = _buckets(ln["rect"].y0, ln["rect"].y1, budget)
        budget.entries(len(cells))
        for k in cells:
            grid.setdefault(k, set()).add(ln["i"])

    def candidates(y0, y1):
        found = set()
        for k in _buckets(y0, y1, budget):
            g = grid.get(k)
            if g:
                budget.spend(len(g))
                found.update(g)
                if len(found) > MAX_CANDIDATES:
                    raise TextLimit("Kandidaten je Vergleich")
        return sorted(found)                                   # Reihenfolge wie bisher

    for s in spans:
        r, best = s["bbox"], None
        rx0, ry0, rx1, ry1 = r.x0, r.y0, r.x1, r.y1
        rh, rsize = max(0, ry1 - ry0), s["size"]          # = Rect.height (Eigenschaft ist im Vergleich zu langsam)
        for i in candidates(ry0, ry1):
            ln = lines[i]
            lr = ln["rect"]
            ly0, ly1 = lr.y0, lr.y1
            ov = (ry1 if ry1 < ly1 else ly1) - (ry0 if ry0 > ly0 else ly0)
            gap = max(rx0 - lr.x1, lr.x0 - rx1)        # negativ = liegt horizontal innerhalb der Zeile
            if ov >= 0.5 * min(rh, max(0, ly1 - ly0)) and gap < 2.5 * max(rsize, ln["size"]):
                if best is None or abs(gap) < abs(best[1]):
                    best = (ln, gap)
        if best:
            ln = best[0]
            old = fz.Rect(ln["rect"])
            ln["spans"].append(s)
            ln["rect"] = ln["rect"] | r
            ln["size"] = max(ln["size"], s["size"])
            if ln["rect"].y0 != old.y0 or ln["rect"].y1 != old.y1:
                register(ln, old)
        else:
            lines.append({"spans": [s], "rect": fz.Rect(r), "size": s["size"], "i": len(lines)})
            register(lines[-1])
    # Einzelne Symbole (z. B. Wurzelzeichen, grosse Klammern) der passenden Textzeile zuordnen
    max_size = max(ln["size"] for ln in lines)
    for ln in [x for x in lines if len(x["spans"]) == 1 and len(x["spans"][0]["text"].strip()) <= 2
               and not x["spans"][0]["text"].strip().isalnum()]:
        r, best = ln["rect"], None
        m = 0.6 * max_size                               # vgap < 0.6 * o.size <= 0.6 * max_size
        for i in candidates(r.y0 - m, r.y1 + m):
            o = lines[i]
            if o is ln or o.get("merged"):
                continue
            orr = o["rect"]
            hgap = max(r.x0 - orr.x1, orr.x0 - r.x1)
            vgap = max(r.y0 - orr.y1, orr.y0 - r.y1)
            if hgap < o["size"] and vgap < 0.6 * o["size"]:
                score = (vgap, hgap)
                if best is None or score < best[0]:
                    best = (score, o)
        if best:
            o = best[1]
            old = fz.Rect(o["rect"])
            o["spans"].append(ln["spans"][0])
            o["rect"] = o["rect"] | r
            ln["merged"] = True
            register(o, old)
    lines = [x for x in lines if not x.get("merged")]
    for ln in lines:
        main = max(ln["spans"], key=lambda s: (s["size"], len(s["text"])))
        ln["base"] = main["origin"][1]
        ln["text"] = "".join(s["text"] for s in ln["spans"])
        core = [s["bbox"] for s in ln["spans"] if s["size"] >= 0.88 * ln["size"] and len(s["text"].strip()) > 1]
        ln["core"] = fz.Rect(core[0]) if core else fz.Rect(ln["rect"])
        for c in core[1:]:
            ln["core"] |= c
    # 2) Blöcke: untereinanderliegende Zeilen gleicher Schriftgrösse
    lines.sort(key=lambda ln: (round(ln["rect"].y0, 1), ln["rect"].x0))
    blocks, active = [], []
    for ln in lines:
        r, best = ln["rect"], None
        # Blöcke, deren letzte Zeile zu weit oben endet, passen zu keiner weiteren Zeile mehr (Zeilen sind nach
        # y0 sortiert und core.y0 >= rect.y0) – sie fallen aus der Suche (gleiches Ergebnis, lineare Laufzeit)
        budget.spend(1 + 2 * len(active))                # ab 2.1.2: viele gleichzeitig offene Blöcke sind begrenzt
        active = [b for b in active if b["lines"][-1]["core"].y1 + 0.75 * b["size"] + 0.1 > r.y0]
        for b in active:
            last = b["lines"][-1]
            br = b["rect"]
            gap = ln["core"].y0 - last["core"].y1      # ohne Wurzelzeichen, Hoch-/Tiefzahlen
            hov = min(r.x1, br.x1) - max(r.x0, br.x0)
            ratio = ln["size"] / max(b["size"], 0.1)
            if -0.3 * ln["size"] < gap < 0.75 * b["size"] and hov > 0 and 0.75 < ratio < 1.33 \
                    and not LIST_MARK.match(ln["text"]):
                best = b
        if best:
            best["lines"].append(ln)
            best["rect"] = best["rect"] | r
        else:
            blocks.append({"lines": [ln], "rect": fz.Rect(r), "size": ln["size"]})
            active.append(blocks[-1])
    for b in blocks:
        b["spans"] = [s for ln in b["lines"] for s in ln["spans"]]
    return blocks, skipped


TAB_GAP = 1.0     # Abstand zwischen Textstücken einer Zeile (× Schriftgrösse), ab dem ein Tabulator entsteht


MAX_GAP_WORDS = 500             # Wörter je Zeile, die für die Wortabstände angesehen werden


def word_index(words):
    """Wörter (x0, y0, x1, y1, …) nach der Höhe ihrer Mitte geordnet – für line_gap_mean."""
    boxes = sorted(((w[1] + w[3]) / 2, w[0], w[2]) for w in words)
    return [b[0] for b in boxes], boxes


def line_gap_mean(rect, index):
    """Mittlerer Abstand zwischen den Wörtern der Zeile `rect` – None, wenn dort weniger als zwei stehen."""
    ys, boxes = index
    lo = bisect.bisect_left(ys, rect.y0)
    hi = min(bisect.bisect_right(ys, rect.y1), lo + MAX_GAP_WORDS)
    row = sorted((x0, x1) for _y, x0, x1 in boxes[lo:hi] if rect.x0 - 1 <= (x0 + x1) / 2 <= rect.x1 + 1)
    gaps = [b[0] - a[1] for a, b in zip(row, row[1:])]
    return sum(gaps) / len(gaps) if gaps else None


def edit_hint(block, rotation_matrix, words=None):
    """Warum der Block nicht genau bearbeitet werden kann: 'rotated' | 'encoding' | 'justified' | None.
    rotation_matrix: Drehung der Seite (Richtung so beurteilen, wie sie am Bildschirm steht)."""
    m = rotation_matrix
    for s in block["spans"]:
        dx, dy = s.get("dir", (1, 0))
        if dx * m.a + dy * m.c < 0.999:
            return "rotated"
    for s in block["spans"]:
        for ch in s["text"]:            # Ersatzzeichen, privater Bereich, Steuerzeichen: Schrift nennt keine Zeichen
            if ch == "\ufffd" or "\ue000" <= ch <= "\uf8ff" or (ch < " " and ch != "\t"):
                return "encoding"
    body = block["lines"][:-1]          # Blocksatz: alle Zeilen ausser der letzten enden bündig am selben Rand
    counts = [len((" ".join(s["text"] for s in ln["spans"]) if "spans" in ln else ln["text"]).split()) for ln in body]
    if len(body) >= 2 and min(counts) >= 3:          # Wörter aus den Textteilen (einzeln gesetzt -> ohne Leerzeichen)
        right = [ln["rect"].x1 for ln in body]
        left = [ln["rect"].x0 for ln in (body[1:] if len(body) > 2 else body)]     # Erstzeileneinzug erlaubt
        if max(right) - min(right) <= 1.0 and max(left) - min(left) <= 1.0:
            if words is None:
                return "justified"
            # gleich lange Zeilen allein reichen nicht (Zufall): im Blocksatz sind die Wortabstände gedehnt und
            # darum von Zeile zu Zeile verschieden
            gaps = [g for g in (line_gap_mean(ln["rect"], words) for ln in block["lines"]) if g is not None]
            if len(gaps) >= 2 and max(gaps) - min(gaps) > 0.3:
                return "justified"
    return None


def tilted_rects(page_dict, limit=5000):
    """Zeilen mit schräger/hochkanter Richtung (werden nicht zum Bearbeiten angeboten) – nur für den Hinweis."""
    out = []
    for b in page_dict.get("blocks", []):
        for line in b.get("lines", []):
            if abs(line.get("dir", (1, 0))[1]) > 0.01 and any(s["text"].strip() for s in line["spans"]):
                out.append(line["bbox"])
                if len(out) >= limit:
                    return out
    return out


def extract_block(block):
    """Textblock -> (segs, schriftgrösse, schriftart, fett, kursiv, farbe) für den Bearbeiten-Dialog."""
    weight = {}
    for s in block["spans"]:
        weight[round(s["size"], 1)] = weight.get(round(s["size"], 1), 0) + len(s["text"])
    main = max(weight, key=weight.get)
    dom = max(block["spans"], key=lambda s: len(s["text"]) * (abs(s["size"] - main) < 0.2))
    segs = []

    def add(text, b, i, sc):
        if segs and sc == segs[-1][3] and not any(c.isalpha() for c in text) \
                and not segs[-1][0].endswith("\t"):          # neue Spalte: eigenes Format (ab 2.1.0)
            b, i = segs[-1][1], segs[-1][2]     # Satzzeichen/Ziffern übernehmen das Format davor
        if segs and segs[-1][1:] == [b, i, sc]:
            segs[-1][0] += text
        else:
            segs.append([text, b, i, sc])

    width = block["rect"].width
    left = block["rect"].x0
    stops = set()
    for li, ln in enumerate(block["lines"]):
        prev = None
        for s in sorted(ln["spans"], key=lambda s: s["bbox"].x0):
            sc = 0
            if s["size"] < 0.88 * main or s["flags"] & 1:
                oy = s["origin"][1]
                if oy < ln["base"] - 0.15 * main:
                    sc = 1
                elif oy > ln["base"] + 0.05 * main:
                    sc = -1
            text = s["text"]
            gap = s["bbox"].x0 - prev["bbox"].x1 if prev is not None else 0
            if prev is not None and gap > TAB_GAP * main and text.strip():
                # ab 2.1.0: grosser Abstand (Spalten, Tabulator im Original) -> Tabulator mit Tabstopp an der
                # ursprünglichen Stelle statt eines einzelnen Leerzeichens (sonst rückt alles zusammen)
                if segs and segs[-1][0].endswith(" "):
                    segs[-1][0] = segs[-1][0].rstrip(" ")
                add("\t", False, False, 0)
                text = text.lstrip(" ")
                stops.add(round(s["bbox"].x0 - left, 2))
            elif prev is not None and gap > 0.22 * main \
                    and not prev["text"].endswith(" ") and not text.startswith(" "):
                add(" ", False, False, 0)
            add(text, _span_bold(s), _span_italic(s), sc)
            prev = s
        if li + 1 < len(block["lines"]):
            nxt = block["lines"][li + 1]
            cur = segs[-1][0] if segs else ""
            if cur.endswith("-"):
                continue
            if ln["rect"].x1 < block["rect"].x0 + 0.88 * width or LIST_MARK.match(nxt["text"]):
                add("\n", False, False, 0)
            elif not cur.endswith(" "):
                add(" ", False, False, 0)
    # Leerzeichen am Rand entfernen
    if segs:
        segs[0][0] = segs[0][0].lstrip()
        segs[-1][0] = segs[-1][0].rstrip()
    segs = [s for s in segs if s[0]]
    tabs = sorted(t for t in stops if t > 0)[:64]
    # ursprünglicher Zeilenabstand (damit der geänderte Block gleich aussieht)
    bases = [ln["base"] for ln in block["lines"]]
    gap = 1.25
    if len(bases) > 1:
        gap = min(max((bases[-1] - bases[0]) / (len(bases) - 1) / main, 0.9), 2.5)
    return dict(segs=segs, size=main, font=dom["font"], color=dom["color"], line_gap=gap, tabs=tabs)
