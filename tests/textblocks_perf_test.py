# -*- coding: utf-8 -*-
"""
2.1.1 – textblocks.group_blocks(): gleiche Ergebnisse wie 2.1.0, aber ohne quadratische Laufzeit; Obergrenze.
  1. Vergleich mit der 2.1.0-Fassung (tests/data/textblocks_ref_210.py) auf echten Seiten (Testpaket, Spalten,
     Formeln, Hoch-/Tiefzahlen) und 300 zufälligen Seiten
  2. Laufzeit: 20 000 Einzelteile (jedes eine eigene Zeile, Treppe) – vorher quadratisch
  3. Mehr als MAX_SPANS Teile -> keine bearbeitbaren Blöcke (kein Hängen)
  4. Unsinnige Masse (unendlich, riesig) sprengen das Raster nicht
Aufruf: python tests/textblocks_perf_test.py
"""
import importlib.util
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-tbperf-")
ts.allow_dev_engine()
fz = ts.engine()
import textblocks as tb  # noqa: E402
spec = importlib.util.spec_from_file_location("tb_ref", os.path.join(ts.HERE, "data", "textblocks_ref_210.py"))
ref = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref)


def sig(blocks):
    return [(tuple(round(v, 3) for v in b["rect"]), tuple(s["text"] for s in b["spans"])) for b in blocks]


def flags():
    return fz.TEXTFLAGS_DICT & ~fz.TEXT_PRESERVE_IMAGES


print("\n== 1: gleiche Ergebnisse wie 2.1.0 ==")
d = fz.open()
p = d.new_page()
y = 60
for size in (8, 10, 11, 12, 14, 18, 24):
    p.insert_text((72, y), "Absatz in %s pt mit etwas Text" % size, fontsize=size)
    p.insert_text((72, y + size * 1.2), "zweite Zeile desselben Absatzes", fontsize=size)
    y += size * 3.5
for k, t in enumerate(["34'000'001", "23", "500", "39", "R", "47"]):
    p.insert_text((72 + [0, 88, 118, 153, 178, 203][k], 520), t, fontsize=12)
p.insert_text((72, 600), "a", fontsize=12)
p.insert_text((80, 595), "2", fontsize=7)
p.insert_text((90, 600), "+ b", fontsize=12)
p.insert_text((112, 603), "n", fontsize=7)
p.insert_text((72, 650), "√", fontsize=16)
p.insert_text((84, 650), "x + 1", fontsize=12)
p.insert_text((72, 700), "1. Listenpunkt", fontsize=11)
p.insert_text((72, 714), "2. Listenpunkt", fontsize=11)
pages = [d[0]]
tp = os.path.join(ts.ROOT, "tests", "data")
for name in sorted(os.listdir(tp)) if os.path.isdir(tp) else []:
    if name.endswith(".pdf"):
        try:
            pages += list(fz.open(os.path.join(tp, name)))
        except Exception:
            pass
same = all(sig(tb.group_blocks(pg.get_text("dict", flags=flags()))) == sig(ref.group_blocks(pg.get_text("dict", flags=flags())))
           for pg in pages)
check("Echte Seiten (%d): Blöcke identisch" % len(pages), same)


def rnd_page(rng, n):
    blocks = []
    for _ in range(n):
        size = rng.choice([6, 8, 10, 11, 12, 12, 12, 14, 20])
        x, yy = rng.uniform(0, 500), rng.choice([rng.uniform(0, 800), 100 + 14 * rng.randint(0, 40)])
        w = rng.uniform(3, 120)
        txt = rng.choice(["Wort", "a", "2", "√", "(", "Text mit Leerzeichen", "1.", "•", "x"])
        span = {"text": txt, "bbox": (x, yy, x + w, yy + size * 1.2), "size": size, "origin": (x, yy + size),
                "font": "Helvetica", "flags": 0, "color": 0}
        blocks.append({"lines": [{"dir": (1, 0), "spans": [span]}]})
    return {"blocks": blocks}


rng = random.Random(2112)
diff = 0
for i in range(300):
    pd_ = rnd_page(rng, rng.randint(1, 120))
    if sig(tb.group_blocks(pd_)) != sig(ref.group_blocks(pd_)):
        diff += 1
check("300 Zufallsseiten: Blöcke identisch", diff == 0, diff)

print("\n== 2: Laufzeit ==")
def stair(n):     # schlimmster Fall für 2.1.0: jedes Teil eine eigene Zeile, kein Teil passt zu einem anderen
    return {"blocks": [{"lines": [{"dir": (1, 0), "spans": [
        {"text": "w", "bbox": ((i % 2) * 300, i * 7.0, (i % 2) * 300 + 5, i * 7.0 + 6), "size": 5, "origin": (0, i),
         "font": "Helvetica", "flags": 0, "color": 0}]}]} for i in range(n)]}


check("Treppe mit 2 000 Teilen: identisch mit 2.1.0", sig(tb.group_blocks(stair(2000))) == sig(ref.group_blocks(stair(2000))))
t0 = time.time()
res = tb.group_blocks(stair(50_000))
dt = time.time() - t0
check("50 000 Einzelteile (je eigene Zeile): unter 15 s – 2.1.0 brauchte dafür ~10 min (quadratisch)", dt < 15,
      "%.1f s, %d Blöcke" % (dt, len(res)))

print("\n== 3: Obergrenze ==")
many = {"blocks": [{"lines": [{"dir": (1, 0), "spans": [
    {"text": "x", "bbox": (1, 1, 2, 2), "size": 1, "origin": (1, 2), "font": "H", "flags": 0, "color": 0}
] * (tb.MAX_SPANS + 1)}]}]}
t0 = time.time()
check("mehr als MAX_SPANS Teile -> keine Blöcke, sofort", tb.group_blocks(many) == [] and time.time() - t0 < 5)

print("\n== 4: unsinnige Masse ==")
bad = {"blocks": [{"lines": [{"dir": (1, 0), "spans": [
    {"text": "unendlich", "bbox": (0, -1e30, 10, 1e30), "size": 12, "origin": (0, 0), "font": "H", "flags": 0,
     "color": 0},
    {"text": "nan", "bbox": (0, float("nan"), 10, 5), "size": 12, "origin": (0, 0), "font": "H", "flags": 0,
     "color": 0},
    {"text": "normal", "bbox": (0, 0, 30, 12), "size": 12, "origin": (0, 10), "font": "H", "flags": 0, "color": 0}]}]}]}
t0 = time.time()
res = tb.group_blocks(bad)
check("riesige/ungültige Rechtecke werden übergangen (kein Speicher-/Zeitproblem)",
      time.time() - t0 < 2 and [s["text"] for b in res for s in b["spans"]] == ["normal"],
      [s["text"] for b in res for s in b["spans"]])

print("\n== 5: Angriffsformen mit 50 000 – 100 000 Textteilen (ab 2.1.2) ==")
# 2.1.1: 1000 Teile mit 4999 pt Höhe = 29.6 s, 2000 = 101.5 s/86 MB, 4000 > 4 min (Anfrage abgebrochen).
# Zeit ohne tracemalloc gemessen (bremst 4–7×); Speicher als Spitzenwert des ganzen Prozesses (inkl. Eingabedaten).
LIMIT_S, LIMIT_PEAK_MB = 10.0, 1024


def sp(text, bbox, size, origin=None):
    return {"text": text, "bbox": bbox, "size": size, "origin": origin or (bbox[0], bbox[3]), "font": "H",
            "flags": 0, "color": 0}


def page(spans):
    return {"blocks": [{"lines": [{"dir": (1, 0), "spans": spans}]}]}


N = 100_000
shapes = [
    ("hohe Teile knapp unter 5000 pt (625 Rasterzellen je Teil)",
     lambda: page([sp("w", (i * 1.0, 0, i * 1.0 + 0.5, 4999.0), 0.1) for i in range(N)]), None),
    ("hohe Teile, 50 000, versetzt",
     lambda: page([sp("w", (i * 7.0 % 3e4, (i % 97) * 3.0, i * 7.0 % 3e4 + 1, (i % 97) * 3.0 + 4990), 1.0)
                   for i in range(50_000)]), None),
    ("eine Zeile mit 100 000 Kandidaten",
     lambda: page([sp("w", (i * 1.0, 0, i * 1.0 + 0.5, 10.0), 0.1) for i in range(N)]), None),
    ("100 000 offene Blöcke (Zeilenvergleich)",
     lambda: page([sp("ab", (0, i * 10.0, 1000, i * 10.0 + 1), 5000.0) for i in range(N)]), None),
    ("Symbole mit Höchstgrösse",
     lambda: page([sp("(", (i * 20.0 % 1e5, (i // 5000) * 9.0, i * 20.0 % 1e5 + 5, (i // 5000) * 9.0 + 5),
                      5000.0 if i == 0 else 1.0) for i in range(N)]), None),
    ("wachsende Zeile (Treppe)",
     lambda: page([sp("w", (i * 0.01, i * 4.0, i * 0.01 + 1, i * 4.0 + 8), 10.0) for i in range(N)]), None),
    ("NaN/∞/1e30 in Massen und Schriftgrösse",
     lambda: page([sp("w", (0, 0, 5, 5), [float("nan"), float("inf"), 1e30, -1.0][i % 4]) for i in range(N)]
                  + [sp("w", (0, float("nan"), 5, 5), 5), sp("w", (0, 0, float("inf"), 5), 5),
                     sp("w", (0, -2e6, 5, 5), 5), sp("normal", (0, 0, 30, 12), 12)]), "partial"),
]
for name, gen, want in shapes:
    d = gen()
    t0 = time.perf_counter()
    blocks, status = tb.editable_blocks(d)
    dt = time.perf_counter() - t0
    check("%s: %.1f s, Status %s" % (name, dt, status),
          dt < LIMIT_S and (want is None or status == want), "%d Blöcke" % len(blocks))
    del d, blocks
peak = ts.peak_rss_kb() / 1024
check("Speicher: Prozess-Spitze nach allen Angriffsformen %.0f MB (Grenze %d MB, inkl. Eingabedaten)"
      % (peak, LIMIT_PEAK_MB), 0 < peak < LIMIT_PEAK_MB)

legit = page([sp("w", ((i % 2) * 300, i * 7.0, (i % 2) * 300 + 5, i * 7.0 + 6), 5) for i in range(50_000)])
blocks, status = tb.editable_blocks(legit)
check("Legitime Seite mit 50 000 Teilen wird vollständig ausgewertet (keine Fehlauslösung der Grenzen)",
      status == tb.STATUS_OK and len(blocks) > 0, (status, len(blocks)))

grid = page([sp("w", (i % 500, (i // 500) * 10.0, i % 500 + 5, (i // 500) * 10.0 + 8), 8) for i in range(50_000)])
for label, excl in (("20 000 verstreute Textfeld-Rechtecke", [(1000 + i, 1000, 1000.5 + i, 1001) for i in range(20_000)]),
                    ("20 000 Rechtecke in derselben Zelle", [(0, 0, 0.1, 1e5)] * 20_000),
                    ("1 000 riesige Rechtecke", [(-1e9, -1e9, 1e9, 1e9 + i) for i in range(1000)]),
                    ("Rechtecke mit NaN/∞", [(float("nan"), 0, 5, 5), (0, 0, float("inf"), float("inf"))] * 5000)):
    t0 = time.perf_counter()
    blocks, status = tb.editable_blocks(grid, excl)
    dt = time.perf_counter() - t0
    check("Ausschluss: %s + 50 000 Teile: %.1f s, Status %s (2.1.1: Teile × Rechtecke, 12.5 s)" % (label, dt, status),
          dt < LIMIT_S, len(blocks))

# Ausschluss-Raster == lineare Prüfung (Rect.contains), auch an Zellgrenzen und mit ungültigen Rechtecken
rng = random.Random(212)
vals = [lambda: rng.uniform(-100, 900), lambda: rng.randint(0, 20) * 64.0, lambda: rng.randint(0, 20) * 64.0 + 1e-5,
        lambda: float("inf"), lambda: -float("inf"), lambda: float("nan"), lambda: 1e7]
mismatch = 0
for _ in range(200):
    rects = [tuple(rng.choice(vals)() for _ in range(4)) for _ in range(rng.randint(0, 40))]
    rects += [(x, y, x + rng.uniform(0, 300), y + rng.uniform(0, 300))
              for x, y in ((rng.uniform(0, 600), rng.uniform(0, 800)) for _ in range(30))]
    try:
        ex = tb._Exclusions(rects, tb._Budget())
    except tb.TextLimit:
        continue
    R = [fz.Rect(r) for r in rects]
    for _ in range(200):
        pt = fz.Point(rng.choice([rng.uniform(-50, 900), rng.randint(0, 20) * 64.0]),
                      rng.choice([rng.uniform(-50, 900), rng.randint(0, 20) * 64.0, 63.99999999, 64.00000001]))
        if any(r.contains(pt) for r in R) != ex.contains(pt, tb._Budget()):
            mismatch += 1
check("Ausschluss-Raster liefert dasselbe wie Rect.contains (40 000 Punkte, Zellgrenzen, NaN/∞)", mismatch == 0,
      mismatch)

# Echte PDF: 50 000 Textteile auf einer Seite, durch MuPDF ausgelesen und gruppiert (wie im Dienst)
ops = ["BT /F1 1 Tf"]
for i in range(50_000):
    ops.append("1 0 0 1 %d %d Tm (x) Tj" % (i % 590, 10 + (i // 590) * 9))
ops.append("ET")
doc = fz.open()
pg = doc.new_page(width=600, height=800)
pg.insert_text((0, 0), " ", fontname="helv")          # Schriftressource /helv anlegen
font_ref = [f for f in pg.get_fonts()][0][4]
xref = doc.get_new_xref()
doc.update_object(xref, "<<>>")
doc.update_stream(xref, " ".join(ops).replace("/F1", "/" + font_ref).encode())
doc.xref_set_key(pg.xref, "Contents", "%d 0 R" % xref)
t0 = time.perf_counter()
dd = pg.get_text("dict", flags=flags())
blocks, status = tb.editable_blocks(dd)
dt = time.perf_counter() - t0
nspans = sum(len(ln["spans"]) for b in dd["blocks"] for ln in b.get("lines", []))
check("Echte PDF-Seite mit 50 000 Textteilen: Auslesen + Gruppieren %.1f s, Status %s" % (dt, status),
      dt < 30 and status in (tb.STATUS_OK, tb.STATUS_LIMIT), "%d Teile laut MuPDF, %d Blöcke" % (nspans, len(blocks)))
sys.exit(ts.finish(_WORK))
