# -*- coding: utf-8 -*-
# Referenz: textblocks.py aus 2.1.0 (unverändert) – nur für tests/textblocks_perf_test.py (Vergleich der Ergebnisse)
"""
Textblöcke (Absätze) einer Seite erkennen – für das Werkzeug «Text bearbeiten».
Läuft nur im PDF-Dienst (verwendet die Textauswertung der PDF-Engine). Aus pdf_editor.py (bis 1.9.4) übernommen.
"""
import re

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


def group_blocks(page_dict, exclude=()):
    """
    Fasst die Textteile einer Seite zu Absätzen zusammen. PDF-Programme zerlegen Text oft in viele
    Einzelteile (z. B. bei Formeln, Hoch-/Tiefzahlen, Schriftwechseln) – hier werden sie wieder zu
    Zeilen und die Zeilen zu Blöcken verbunden.
    exclude: Rechtecke eigener Textfelder – deren Text wird vorher weggelassen (ab 2.1.0). Sonst konnte er mit
    Seitentext direkt darunter zu einem Block verschmelzen, und dieser Seitentext war nicht mehr bearbeitbar.
    """
    exclude = [fz.Rect(r) for r in exclude]
    spans = []
    for b in page_dict.get("blocks", []):
        for line in b.get("lines", []):
            if abs(line.get("dir", (1, 0))[1]) > 0.01:
                continue            # gedrehten Text nicht bearbeiten
            for s in line["spans"]:
                if s["text"].strip():
                    s = dict(s)
                    s["bbox"] = fz.Rect(s["bbox"])
                    c = fz.Point((s["bbox"].x0 + s["bbox"].x1) / 2, (s["bbox"].y0 + s["bbox"].y1) / 2)
                    if any(r.contains(c) for r in exclude):
                        continue
                    spans.append(s)
    if not spans:
        return []
    # 1) Zeilen: Teile mit gemeinsamer Höhe und kleinem Abstand
    spans.sort(key=lambda s: (s["bbox"].x0))
    lines = []
    for s in spans:
        r, best = s["bbox"], None
        for ln in lines:
            lr = ln["rect"]
            ov = min(r.y1, lr.y1) - max(r.y0, lr.y0)
            gap = max(r.x0 - lr.x1, lr.x0 - r.x1)       # negativ = liegt horizontal innerhalb der Zeile
            if ov >= 0.5 * min(r.height, lr.height) and gap < 2.5 * max(s["size"], ln["size"]):
                if best is None or abs(gap) < abs(best[1]):
                    best = (ln, gap)
        if best:
            ln = best[0]
            ln["spans"].append(s)
            ln["rect"] = ln["rect"] | r
            ln["size"] = max(ln["size"], s["size"])
        else:
            lines.append({"spans": [s], "rect": fz.Rect(r), "size": s["size"]})
    # Einzelne Symbole (z. B. Wurzelzeichen, grosse Klammern) der passenden Textzeile zuordnen
    for ln in [x for x in lines if len(x["spans"]) == 1 and len(x["spans"][0]["text"].strip()) <= 2
               and not x["spans"][0]["text"].strip().isalnum()]:
        r, best = ln["rect"], None
        for o in lines:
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
            o["spans"].append(ln["spans"][0])
            o["rect"] = o["rect"] | r
            ln["merged"] = True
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
    blocks = []
    for ln in lines:
        r, best = ln["rect"], None
        for b in blocks:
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
    for b in blocks:
        b["spans"] = [s for ln in b["lines"] for s in ln["spans"]]
    return blocks


TAB_GAP = 1.0     # Abstand zwischen Textstücken einer Zeile (× Schriftgrösse), ab dem ein Tabulator entsteht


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
