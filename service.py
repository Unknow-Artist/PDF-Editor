# -*- coding: utf-8 -*-
"""
Isolierter PDF-Dienst des PDF Editors (ab 2.0).

Läuft als eigener Prozess in der Sandbox (sandbox.py) und ist der EINZIGE Ort, an dem PDF-Daten, Bilder,
Schriften und Anhänge mit nativen Bibliotheken verarbeitet werden. Die Oberfläche sendet Anfragen mit festen
Formaten (protocol.py) und erhält nur Daten zurück: Seitengeometrie, Texte, Rechtecke, Bildpunkte, PDF-Bytes.

Ablauf:
  1. (Linux) Sandbox selbst einrichten (ab 2.1.0: Namensräume, pivot_root, Landlock, ohne Capabilities, W^X,
     seccomp; cgroup v2 setzt die Oberfläche) – Windows: schon beim Start durch die Oberfläche gesetzt
  2. Begrüssung lesen, Sandbox von innen prüfen (sandbox.inner_checks) – bei Fehler: Ende, keine Verarbeitung
  3. Netzwerksperre im Programm zusätzlich aktivieren, PDF-Engine laden, Signierfunktionen sperren
  4. Anfragen nacheinander bearbeiten. Ändernde Operationen sind transaktional: bei einem Fehler wird der
     letzte bestätigte Stand wiederhergestellt; nach Erfolg wird der neue Stand als Wiederherstellungspunkt
     zurückgegeben (die Oberfläche hält ihn, ein Absturz verliert nichts).
Der Dienst liest und schreibt keine Benutzerdateien und kennt keine Pfade (ausser Schriftdateien).
"""
import math
import os
import re
import sys

import ipc
import protocol
import sandbox

ERR_TEXT_MAX = 3000
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]")


class OpError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def T(s, n=2000):
    """Text für die Oberfläche: nur gültiges Unicode, keine Steuerzeichen, begrenzte Länge."""
    if s is None:
        return ""
    s = str(s)
    s = _CTRL.sub("�", s)
    return s[:n]


def R(r):
    """Rechteck als Liste – None, wenn nicht endlich oder ausserhalb des erlaubten Bereichs."""
    try:
        v = [float(x) for x in tuple(r)[:4]]
    except (TypeError, ValueError):
        return None
    if len(v) != 4 or not all(math.isfinite(x) and abs(x) <= 1e6 for x in v):
        return None
    return v


def P(p):
    try:
        v = [float(p[0]), float(p[1])]
    except (TypeError, ValueError, IndexError):
        return None
    return v if all(math.isfinite(x) and abs(x) <= 1e6 for x in v) else None


class Service:
    def __init__(self):
        import pymupdf as fz
        import boxes as bx
        import engine
        import formula as fm
        import textblocks
        import textline
        import textengine as te
        self.fz, self.bx, self.engine, self.fm, self.te, self.tb = fz, bx, engine, fm, te, textblocks
        self.tl = textline
        self.doc = None
        self.checkpoint = b""
        self.needs_subset = False
        self.font_catalog = set()

    # ------------------------------------------------------------------
    # Hilfen
    # ------------------------------------------------------------------
    def need_doc(self):
        if self.doc is None:
            raise OpError("invalid", "Kein Dokument geöffnet.")
        return self.doc

    def page(self, pno):
        d = self.need_doc()
        if not (0 <= pno < d.page_count):
            raise OpError("invalid", "Seite %d gibt es nicht." % (pno + 1))
        return d[pno]

    def page_geom(self, page):
        return {"rect": R(page.rect) or [0, 0, 1, 1], "rotation": page.rotation % 360,
                "rot": [float(v) for v in page.rotation_matrix], "derot": [float(v) for v in page.derotation_matrix],
                "xref": page.xref}

    def state(self, changed=(), structure=False):
        d = self.need_doc()
        out = {"page_count": d.page_count, "changed": sorted(set(p for p in changed if 0 <= p < d.page_count)),
               "structure": bool(structure)}
        if structure:
            out["pages"] = [self.page_geom(d[i]) for i in range(d.page_count)]
        return out

    def commit(self):
        """Neuer bestätigter Stand (Wiederherstellungspunkt)."""
        d = self.need_doc()
        if d.page_count > protocol.MAX_PAGES:
            raise OpError("limit", "Zu viele Seiten (höchstens %d)." % protocol.MAX_PAGES)
        data = d.tobytes()
        if len(data) > protocol.MAX_DOC_BYTES:
            raise OpError("limit", "Das Dokument ist zu gross geworden.")
        self.checkpoint = data
        return data

    def rollback(self):
        if self.checkpoint:
            self.doc = self.engine.reopen(self.checkpoint)

    def style_annot(self, a, stroke=None, width=None, fill=None, content=None):
        fz = self.fz
        if stroke is not None or fill is not None:
            a.set_colors(stroke=stroke, fill=fill)
        if width is not None:
            a.set_border(width=width)
        if content is not None:                    # Datenschutz: kein Windows-Benutzername in Anmerkungen
            a.set_info(content=content)
        a.set_flags(fz.PDF_ANNOT_IS_PRINT)
        a.update()

    # ------------------------------------------------------------------
    # Verbindung, Schriften
    # ------------------------------------------------------------------
    def op_font_catalog(self, a, _p):
        self.font_catalog = set(a["paths"])
        self.bx.set_known_fonts(self.font_catalog)
        return {}, b""

    def op_font_register(self, a, payload):
        if a["path"] not in self.font_catalog:
            raise OpError("invalid", "Unbekannte Schrift.")
        try:
            self.te.register_font(a["path"], payload)
        except Exception:
            raise OpError("security", "Die Schriftdatei ist ungültig.")
        return {}, b""

    def op_font_missing(self, a, _p):
        miss = self.te.FontSet.from_spec(a["spec"]).missing(a["text"])
        return {"missing": [T(c, 8) for c in miss[:5000]]}, b""

    def op_formula_render(self, a, _p):
        fz, fm, te = self.fz, self.fm, self.te
        try:
            items, w, h = fm.layout(a["tex"], a["spec"], a["size"])
        except fm.FormulaError as ex:
            return {"ok": False, "error": T(str(ex), 2000), "w": 0, "h": 0, "stride": 0}, b""
        d = fz.open()
        try:
            p = d.new_page(width=max(w, 1) + 8, height=max(h, 1) + 8)
            te.render_items(p, (4, 4), items, a["spec"], tuple(a["color"]))
            zoom = self.engine.safe_scale(p.rect, a["zoom"], max_pixels=8_000_000)
            if zoom <= 0:
                return {"ok": False, "error": "Formel zu gross.", "w": 0, "h": 0, "stride": 0}, b""
            pix = p.get_pixmap(matrix=fz.Matrix(zoom, zoom), alpha=False)
            return {"ok": True, "error": "", "w": pix.width, "h": pix.height, "stride": pix.stride}, bytes(pix.samples)
        finally:
            d.close()

    # ------------------------------------------------------------------
    # Bilder
    # ------------------------------------------------------------------
    def op_image_import(self, _a, payload):
        fmt, w, h, data = self.engine.import_image(payload)
        return {"format": fmt, "w": w, "h": h}, data

    def op_image_from_raw(self, a, payload):
        return {"w": a["w"], "h": a["h"]}, self.engine.image_from_raw(a["w"], a["h"], payload)

    def op_image_preview(self, a, payload):
        w, h, rgba = self.engine.image_preview(payload, a["max_w"], a["max_h"])
        return {"w": w, "h": h}, rgba

    # ------------------------------------------------------------------
    # Dokument
    # ------------------------------------------------------------------
    def op_new_document(self, a, _p):
        d = self.fz.open()
        d.new_page(width=a["width"], height=a["height"])
        self.doc, self.needs_subset = d, False
        return {}, None, ("structure",)

    def op_open(self, a, payload):
        doc, info = self.engine.inspect_document(payload, a["password"], extended=bool(a.get("extended")))
        if doc is None:
            return {"status": info["status"], "reason": T(info.get("reason", ""), 1000)}, b""
        self.doc, self.needs_subset = doc, False
        data = self.commit()
        active = sorted(info.get("active", {}).items())
        return {"status": "ok", "doc": self.state(structure=True), "repaired": bool(info.get("repaired")),
                "active": [[T(k, 500), int(v)] for k, v in active][:1000],
                "pages_checked": int(info.get("pages_checked", 0)), "embedded": int(info.get("embedded", 0))}, data

    def op_load_state(self, _a, payload):
        try:
            d = self.engine.reopen(payload)
        except Exception:
            raise OpError("security", "Der gespeicherte Bearbeitungsstand ist ungültig.")
        if d.page_count > protocol.MAX_PAGES or d.page_count < 1:
            raise OpError("limit", "Ungültige Seitenzahl.")
        self.doc, self.checkpoint = d, bytes(payload)
        return {"doc": self.state(structure=True)}, b""

    def op_get_state(self, _a, _p):
        self.need_doc()
        return {}, self.checkpoint

    def op_export(self, a, _p):
        fz, engine = self.fz, self.engine
        doc = self.need_doc()
        if a.get("pages"):
            for p in a["pages"]:
                self.page(p)
            out = fz.open()
            for p in a["pages"]:
                out.insert_pdf(doc, from_page=p, to_page=p)
        else:
            out = engine.reopen(doc.tobytes())
        notes = []
        subset = a.get("subset", self.needs_subset)
        if subset or a.get("images"):
            out, notes = engine.optimize_document(out, subset=subset, images=a.get("images"))
        kw = dict(garbage=a["garbage"], deflate=a["deflate"], clean=a["clean"])
        for k in ("deflate_images", "deflate_fonts"):
            if a.get(k):
                kw[k] = True
        enc = a.get("encryption")
        if enc:
            kw.update(encryption=fz.PDF_ENCRYPT_AES_256, user_pw=enc["user_pw"], owner_pw=enc["owner_pw"])
            if any(k in enc for k in ("allow_print", "allow_copy", "allow_edit")):
                perm = fz.PDF_PERM_ACCESSIBILITY
                if enc.get("allow_print"):
                    perm |= fz.PDF_PERM_PRINT | fz.PDF_PERM_PRINT_HQ
                if enc.get("allow_copy"):
                    perm |= fz.PDF_PERM_COPY
                if enc.get("allow_edit"):
                    perm |= fz.PDF_PERM_MODIFY | fz.PDF_PERM_ANNOTATE | fz.PDF_PERM_FORM | fz.PDF_PERM_ASSEMBLE
                kw["permissions"] = perm
        data = out.tobytes(**kw)
        if len(data) > protocol.MAX_DOC_BYTES:
            raise OpError("limit", "Die Datei würde zu gross.")
        return {"page_count": out.page_count, "notes": [T(n, 500) for n in notes][:20], "size": len(data)}, data

    def op_verify_saved(self, a, payload):
        """Unabhängige Prüfung der GESPEICHERTEN Datei – läuft in einem frischen Dienst-Prozess, der das
        bearbeitete Dokument nie gesehen hat (nur die Bytes von der Festplatte und die Prüfliste)."""
        fz, engine = self.fz, self.engine
        try:
            chk = fz.open(stream=payload, filetype="pdf")
        except Exception:
            raise OpError("security", "Prüfung fehlgeschlagen: gespeicherte Datei lässt sich nicht öffnen.")
        engine.disable_javascript(chk)
        if chk.needs_pass and not chk.authenticate(a["password"] or ""):
            raise OpError("security", "Prüfung fehlgeschlagen: gespeicherte Datei lässt sich nicht entsperren.")
        engine.check_limits(chk)                  # ab 2.0.1: dieselben Grenzen wie beim Öffnen
        if chk.page_count != a["expected_pages"]:
            raise OpError("security", "Prüfung fehlgeschlagen: Seitenzahl stimmt nicht (%d statt %d)."
                          % (chk.page_count, a["expected_pages"]))
        clean_left = engine.verify_clean(chk, a["clean"]) if a.get("clean") else []
        if not a["redaction"]:
            return {"pages": chk.page_count, "found": [], "unchecked": [], "problems": [],
                    "clean_left": [T(c, 2000) for c in clean_left][:100]}, b""
        regions = [(p, fz.Rect(r)) for p, r in a["regions"]]
        for pno, _r in regions:
            if pno >= chk.page_count:
                raise OpError("security", "Prüfung fehlgeschlagen: geschwärzte Fläche auf fehlender Seite %d."
                              % (pno + 1))
        found, unchecked = self.full_check(chk, regions, a["full_terms"], a["hidden_terms"], raw=payload,
                                           digests=a["digests"])
        # ab 2.0.2 (F09/O4): Wurden BEGRIFFE geschwärzt, kann ihr Vorkommen IN Bildern nicht per Text geprüft
        # werden (keine OCR). Enthält die gespeicherte Datei Bilder, gilt die Schwärzung darum als «nicht
        # verifizierbar» statt «verifiziert» – ehrlich statt grün. (Flächen-Schwärzung: Bildpunkte werden in der
        # Fläche ersetzt und geprüft; davon unberührt.)
        if a["full_terms"]:
            n_img = engine.image_object_count(chk)
            if n_img:
                unchecked = sorted(set(unchecked) | {engine.IMAGES_NOT_SEARCHABLE % n_img})
        problems = []
        for pr in engine.file_structure_problems(payload, chk):
            problems.append("Dateistruktur: %s" % pr)
        return {"pages": chk.page_count, "found": self.found_list(found), "unchecked": [T(u, 4000) for u in unchecked],
                "problems": [T(p, 2000) for p in problems],
                "clean_left": [T(c, 2000) for c in clean_left][:100]}, b""

    # ------------------------------------------------------------------
    # Lesen
    # ------------------------------------------------------------------
    def op_render(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        sc = self.engine.safe_scale(page.rect, a["scale"], min(a["max_pixels"], protocol.MAX_RENDER_PIXELS))
        if sc <= 0:
            return {"w": 0, "h": 0, "stride": 0, "scale": 0.0}, b""
        pix = page.get_pixmap(matrix=fz.Matrix(sc, sc), alpha=False, annots=a["annots"])
        if pix.n != 3 or pix.stride != pix.width * 3:
            pix = fz.Pixmap(fz.csRGB, pix, 0)
        if a["invert"]:                                     # dunkle Darstellung (nur Anzeige)
            pix = self.engine.dark_view(page, pix, sc)
        return {"w": pix.width, "h": pix.height, "stride": pix.stride, "scale": float(sc)}, bytes(pix.samples)

    def op_export_png(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        want = a["dpi"] / 72
        sc = self.engine.safe_scale(page.rect, want)
        if sc <= 0:
            raise OpError("invalid", "Seite hat keine Fläche.")
        pix = page.get_pixmap(matrix=fz.Matrix(sc, sc), annots=True)
        return {"reduced": sc < want - 1e-6}, pix.tobytes("png")

    def boxes(self, pno):
        try:
            return self.bx.list_boxes(self.need_doc(), pno)
        except Exception:
            return []

    def op_page_info(self, a, _p):
        fz, tb = self.fz, self.tb
        pno = a["pno"]
        page = self.page(pno)
        words = []
        try:
            ws = page.get_text("words")
            ws.sort(key=lambda x: (x[5], x[6], x[7]))
            for w in ws[:500_000]:
                r = R(w[:4])
                if r:
                    words.append(r + [T(w[4], 2000), int(w[5]), int(w[6]), int(w[7])])
        except Exception:
            pass
        bxs = self.boxes(pno)
        blocks, tilted = [], []
        try:
            d = page.get_text("dict", flags=fz.TEXTFLAGS_DICT & ~fz.TEXT_PRESERVE_IMAGES)
            own = [b.rect for b in bxs if b.data["kind"] != "image"]
            # Text eigener Textfelder nicht mit Seitentext mischen; ab 2.1.2 mit Status statt stiller leerer Liste
            grouped, text_status = tb.editable_blocks(d, own)
            tilted = [r for r in map(R, tb.tilted_rects(d)) if r]
            by_height = tb.word_index(words)
            for b in grouped:
                info = tb.extract_block(b)
                rr = R(b["rect"])
                if rr is None:
                    continue
                hint = tb.edit_hint(b, page.rotation_matrix, by_height)
                col = fz.sRGB_to_pdf(info["color"]) if isinstance(info["color"], int) else (0, 0, 0)
                blocks.append({"rect": rr, "span_rects": [x for x in (R(s["bbox"]) for s in b["spans"]) if x],
                               "n_lines": len(b["lines"]),
                               "info": {"segs": [[T(s[0], 50_000), bool(s[1]), bool(s[2]), int(s[3])]
                                                 for s in info["segs"]][:10_000],
                                        "size": min(max(float(info["size"]), 0.0), 1000.0),
                                        "font": T(info["font"], 300),
                                        "color": [min(max(float(x), 0.0), 1.0) for x in col],
                                        "line_gap": min(max(float(info["line_gap"]), 0.0), 10.0),
                                        "tabs": [min(max(float(t), 0.0), 1e4) for t in info.get("tabs", ())][:64]}})
                if hint:
                    blocks[-1]["info"]["hint"] = hint
        except Exception:                       # Seite bleibt anzeigbar; die Oberfläche meldet den Grund
            blocks, text_status = [], tb.STATUS_ERROR
        objects = []
        for b in bxs:
            r = R(b.rect)
            data = self.clean_box_data(b.data)
            if r and data is not None and re.fullmatch(r"[\x21-\x7e]{1,127}", b.name):
                objects.append({"kind": "box", "key": b.name, "rect": r, "data": data})
        annots, marks = [], []
        try:
            for an in page.annots():
                r = R(an.rect)
                if not r:
                    continue
                info = an.info or {}
                t = an.type
                annots.append({"xref": an.xref, "type": int(t[0]), "type_name": T(t[1], 500), "rect": r,
                               "content": T(info.get("content"), 100_000), "title": T(info.get("title"), 500),
                               "subject": T(info.get("subject"), 500)})
                if t[0] == fz.PDF_ANNOT_STAMP:
                    objects.append({"kind": "img", "key": an.xref, "rect": r})
                if t[0] == fz.PDF_ANNOT_REDACT:
                    marks.append(r)
        except Exception:
            pass
        widgets = []
        try:
            for w in page.widgets():
                r = R(w.rect)
                if not r:
                    continue
                v = w.field_value
                widgets.append({"xref": w.xref, "rect": r, "name": T(w.field_name, 2000), "label": T(w.field_label, 2000),
                                "type": int(w.field_type), "value": T(v if isinstance(v, str) else "", 1_000_000),
                                "checked": v not in (False, "Off", "", None),
                                "multiline": bool((w.field_flags or 0) & fz.PDF_TX_FIELD_IS_MULTILINE),
                                "choices": [T(c if isinstance(c, str) else (c[0] if c else ""), 2000)
                                            for c in (w.choice_values or [])][:5000]})
        except Exception:
            pass
        head = ""
        try:
            head = next((ln.strip() for ln in page.get_text().splitlines() if ln.strip()), "")
        except Exception:
            pass
        return {"words": words, "blocks": blocks, "objects": objects, "annots": annots, "widgets": widgets,
                "marks": marks, "text_head": T(head, 200), "text_status": text_status, "tilted": tilted}, b""

    def clean_box_data(self, d):
        """Textfeld-Daten für die Oberfläche (nur die im Protokoll erlaubten Schlüssel, Werte begrenzt)."""
        if not isinstance(d, dict):
            return None
        out = {"v": 1, "kind": d.get("kind")}
        if out["kind"] not in ("text", "formula", "image"):
            return None
        for k in ("size", "w", "h", "line_gap", "border_width"):
            if isinstance(d.get(k), (int, float)) and math.isfinite(d[k]):
                out[k] = float(min(max(d[k], 0), {"size": 1000, "line_gap": 10, "border_width": 100}.get(k, 1e6)))
        for k in ("wrap", "autofit"):
            if k in d:
                out[k] = bool(d[k])
        if "align" in d:
            out["align"] = int(min(max(d["align"], 0), 2))
        for k in ("color", "border", "fill"):
            if k in d:
                v = d[k]
                out[k] = None if v is None and k != "color" else [min(max(float(x), 0.0), 1.0) for x in (v or (0, 0, 0))]
        if "segs" in d:
            out["segs"] = [[T(s[0], 50_000), bool(s[1]), bool(s[2]), int(s[3])] for s in d["segs"]][:5000]
        if "tex" in d:
            out["tex"] = T(d["tex"], 2000)
        if isinstance(d.get("tabs"), list):
            out["tabs"] = [float(min(max(t, 0), 1e4)) for t in d["tabs"][:64]
                           if isinstance(t, (int, float)) and math.isfinite(t)]
        if isinstance(d.get("font"), dict):
            f = d["font"]
            fo = {}
            if f.get("family") in ("sans", "serif", "mono"):
                fo["family"] = f["family"]
            if isinstance(f.get("path"), str) and 0 < len(f["path"]) <= 1000:
                fo["path"] = T(f["path"], 1000)
            if isinstance(f.get("name"), str):
                fo["name"] = T(f["name"], 200)
            if "path" in fo and isinstance(f.get("variants"), dict):
                va = {k: T(f["variants"][k], 1000) for k in ("b", "i", "bi")
                      if isinstance(f["variants"].get(k), str) and 0 < len(f["variants"][k]) <= 1000}
                if va:
                    fo["variants"] = va
            out["font"] = fo
        if "prect" in d and R(d["prect"]):
            out["prect"] = R(d["prect"])
        if d.get("label") in ("Bild", "Unterschrift"):
            out["label"] = d["label"]
        if d.get("irot") in (0, 90, 180, 270):
            out["irot"] = d["irot"]
        return out

    def op_chars(self, a, _p):
        page = self.page(a["pno"])
        out = []
        for key, c, rect, origin in self.engine.page_chars(page)[:1_000_000]:
            r, o = R(rect), P(origin)
            if r and o and all(0 <= k <= 10_000_000 for k in key):
                out.append([list(key), T(c, 8) or "?", r, o])
        return {"chars": out}, b""

    def mark_rects(self, pno):
        doc = self.need_doc()
        try:
            pxref = doc.page_xref(pno)
            t, v = doc.xref_get_key(pxref, "Annots")
            if t == "xref":
                v = doc.xref_object(int(v.split()[0]))
            elif t != "array":
                return []
            if not any(doc.xref_get_key(int(m.group(1)), "Subtype")[1] == "/Redact"
                       for m in re.finditer(r"(\d+) 0 R", v or "")):
                return []
        except Exception:
            return []
        return [r for r in (R(x) for x in self.engine.redaction_marks(doc[pno])) if r]

    def op_marks(self, a, _p):
        doc = self.need_doc()
        out = []
        for pno in a["pages"]:
            if 0 <= pno < doc.page_count:
                rects = self.mark_rects(pno)
                if rects:
                    out.append([pno, rects])
        return {"marks": out}, b""

    def op_search(self, a, _p):
        hits, truncated = [], False
        for i, page in enumerate(self.need_doc()):
            for r in page.search_for(a["term"]):
                rr = R(r)
                if rr:
                    hits.append([i, rr])
                if len(hits) >= 200_000:
                    truncated = True
                    break
            if truncated:
                break
        return {"hits": hits, "truncated": truncated}, b""

    def op_toc(self, _a, _p):
        toc = []
        for lvl, title, page in self.need_doc().get_toc(simple=True)[:100_000]:
            toc.append([int(min(max(lvl, 1), 1000)), T(title, 4000), int(min(max(page, -1), 1_000_000))])
        return {"toc": toc}, b""

    def op_comments(self, _a, _p):
        fz = self.fz
        out = []
        doc = self.need_doc()
        markup = (fz.PDF_ANNOT_HIGHLIGHT, fz.PDF_ANNOT_UNDERLINE, fz.PDF_ANNOT_STRIKE_OUT, fz.PDF_ANNOT_SQUIGGLY)
        for pno in range(doc.page_count):
            page = doc[pno]
            for an in page.annots():
                t = an.type
                if t[0] in (fz.PDF_ANNOT_POPUP, fz.PDF_ANNOT_REDACT):
                    continue
                r = R(an.rect)
                if not r:
                    continue
                info = an.info or {}
                content = (info.get("content") or "").strip()
                if t[0] in markup:
                    try:
                        content = page.get_textbox(an.rect).strip().replace("\n", " ")
                    except Exception:
                        content = ""
                if content == "Image Stamp":
                    content = ""
                out.append({"pno": pno, "xref": an.xref, "rect": r, "type": int(t[0]), "type_name": T(t[1], 500),
                            "who": T(info.get("title"), 500), "content": T(content, 2000)})
                if len(out) >= 3000:
                    return {"items": out}, b""
        return {"items": out}, b""

    def op_field_names(self, _a, _p):
        names = []
        for page in self.need_doc():
            for w in page.widgets():
                names.append(T(w.field_name, 2000))
        return {"names": names[:200_000]}, b""

    def op_active_content(self, _a, _p):
        act = self.engine.active_content(self.need_doc())
        return {"active": [[T(k, 500), int(v)] for k, v in sorted(act.items())][:1000]}, b""

    def op_text_redaction_rects(self, a, _p):
        page = self.page(a["pno"])
        rects = self.engine.text_redaction_rects(page, {tuple(k) for k in a["keys"]})
        return {"rects": [r for r in (R(x) for x in rects) if r]}, b""

    def op_box_info(self, a, _p):
        clean = self.bx.clean_data(dict(a["data"], prect=[0, 0, 0, 0]))
        if clean is None:
            raise OpError("invalid", "Ungültige Textfeld-Daten.")
        w, h, size, _ = self.bx.box_size(clean)
        return {"w": float(w), "h": float(h), "size": float(size)}, b""

    def found_list(self, found):
        return [[T(t, 4000), [[T(pl, 500), int(n)] for pl, n in sorted(places.items())][:1000]]
                for t, places in sorted(found.items())][:100_000]

    IMAGE_KEY = "Originalbild aus geschwärzter Fläche"

    def full_check(self, doc, regions, full_terms, hidden_terms, raw=None, digests=(), image_doc=None):
        """Gesamtprüfung wie bis 1.9.4 (_full_check): Flächen, Begriffe in allen bekannten Bereichen,
        Anhänge, alle PDF-Objekte/Datenströme und – bei der gespeicherten Datei – die Rohdaten. Ab 2.0.1 zusätzlich:
        Originalbilder aus geschwärzten Flächen dürfen NIRGENDS mehr in der Datei vorkommen (alle Bildobjekte)."""
        engine = self.engine
        full, hidden = sorted(set(full_terms)), sorted(set(hidden_terms))
        found, unchecked = engine.redaction_audit(doc, regions, full, hidden)
        if digests:
            left, unc = engine.original_images_left(image_doc if image_doc is not None else doc, digests)
            for msg in left:
                found.setdefault(self.IMAGE_KEY, {})[msg.split("(")[-1].rstrip(")")] = 1
            unchecked += unc
        res, unc = engine.pdf_residues(doc, full, True, raw)
        for t, n in res.items():
            found.setdefault(t, {})["PDF-Objekte/Rohdaten"] = found.get(t, {}).get("PDF-Objekte/Rohdaten", 0) + n
        unchecked += unc
        res, unc = engine.pdf_residues(doc, [t for t in hidden if t not in full], False)
        for t, n in res.items():
            found.setdefault(t, {})["Weitere PDF-Objekte"] = found.get(t, {}).get("Weitere PDF-Objekte", 0) + n
        unchecked += unc
        return found, sorted(set(unchecked))

    def regions_now(self, regions_xref):
        doc = self.need_doc()
        idx = {doc[i].xref: i for i in range(doc.page_count)}
        return [(idx[x], self.fz.Rect(r)) for x, r in regions_xref if x in idx]

    def _as_saved(self, doc):
        """Kopie des Dokuments so, wie sie beim Speichern entsteht (alle Objekte neu geschrieben, nicht mehr
        verwendete Objekte entfernt – wie nach einer Schwärzung, garbage=4). None bei einem Fehler."""
        try:
            copy = self.engine.reopen(doc.tobytes())          # wie op_export: erst eine Kopie, das Arbeitsdokument bleibt
            return self.engine.reopen(copy.tobytes(garbage=4, deflate=False, clean=True))
        except Exception:
            return None

    def op_audit(self, a, _p):
        try:
            doc = self.need_doc()
            digests = a.get("digests") or ()
            # ab 2.2.0: Die Originalbild-Prüfung gilt dem, was GESPEICHERT wird. Im Arbeitsstand liegt das Originalbild nach
            # dem Schwärzen oft noch als unbenutztes Objekt (z. B. auf der gelöschten Hilfsseite) – das fällt beim Speichern
            # weg und war ein Fehlalarm. Wird es noch irgendwo verwendet, bleibt es auch in der Kopie und wird gemeldet.
            # Die Endprüfung der gespeicherten Datei (op_verify_saved) bleibt unverändert.
            image_doc = self._as_saved(doc) if digests else None
            found, unchecked = self.full_check(doc, self.regions_now(a["regions"]), a["full_terms"],
                                               a["hidden_terms"], digests=digests, image_doc=image_doc)
        except Exception as ex:
            found, unchecked = {}, ["Gesamtprüfung (%s)" % type(ex).__name__]
        return {"found": self.found_list(found), "unchecked": [T(u, 4000) for u in unchecked]}, b""

    # ------------------------------------------------------------------
    # Ändern: Seiten
    # ------------------------------------------------------------------
    def op_insert_blank(self, a, _p):
        doc = self.need_doc()
        at = min(a["at"], doc.page_count)
        doc.new_page(pno=at, width=a["width"], height=a["height"])
        return {"select": [at]}, None, ("structure",)

    def op_insert_pdf(self, a, payload):
        doc = self.need_doc()
        src, info = self.engine.inspect_document(payload, a["password"], extended=bool(a.get("extended")))
        if src is None:
            return {"status": info["status"], "reason": T(info.get("reason", ""), 1000), "select": [],
                    "inserted": 0}, None, ("nochange",)
        if src.page_count + doc.page_count > protocol.MAX_PAGES:
            raise OpError("limit", "Zusammen wären es mehr als %d Seiten." % protocol.MAX_PAGES)
        pos = max(0, min(a["at"], doc.page_count))
        doc.insert_pdf(src, start_at=pos if pos < doc.page_count else -1)
        n = src.page_count
        src.close()
        return {"status": "ok", "select": list(range(pos, pos + n)), "inserted": n}, None, ("structure",)

    def op_insert_images(self, a, payload):
        doc = self.need_doc()
        if sum(a["sizes"]) != len(payload):
            raise OpError("invalid", "Bilddaten unvollständig.")
        pos = at = min(a["at"], doc.page_count)
        off = 0
        for n in a["sizes"]:
            data = bytes(payload[off:off + n])
            off += n
            _fmt, iw, ih = self.engine.check_insert_image(data)
            w, h = (842, 595) if iw > ih else (595, 842)
            page = doc.new_page(pno=pos, width=w, height=h)
            page.insert_image(page.rect + (20, 20, -20, -20), stream=data, keep_proportion=True)
            pos += 1
        return {"select": list(range(at, pos))}, None, ("structure",)

    def op_select_pages(self, a, _p):
        doc = self.need_doc()
        order = a["order"]
        if len(set(order)) != len(order) or any(not (0 <= p < doc.page_count) for p in order):
            raise OpError("invalid", "Ungültige Seitenauswahl.")
        doc.select(order)
        sel = [p for p in a["select"] if 0 <= p < doc.page_count] or [max(0, doc.page_count - 1)]
        return {"select": sel}, None, ("structure",)

    def op_rotate_pages(self, a, _p):
        for r in a["pages"]:
            page = self.page(r)
            page.set_rotation((page.rotation + a["angle"]) % 360)
        return {"select": list(a["pages"])}, None, ("structure",)

    def op_duplicate_pages(self, a, _p):
        doc = self.need_doc()
        rows = sorted(set(a["pages"]))
        for r in rows:
            self.page(r)
        if doc.page_count + len(rows) > protocol.MAX_PAGES:
            raise OpError("limit", "Zu viele Seiten.")
        for r in reversed(rows):
            doc.fullcopy_page(r, r + 1)
        return {"select": [r + i + 1 for i, r in enumerate(rows)]}, None, ("structure",)

    def op_set_toc(self, a, _p):
        self.need_doc().set_toc([list(e) for e in a["toc"]])
        return {}, None, ()

    # ------------------------------------------------------------------
    # Ändern: Anmerkungen, Formulare
    # ------------------------------------------------------------------
    def op_add_markup(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        quads = [fz.Rect(q) for q in a["quads"]]
        kind = a["kind"]
        groups = [[q] for q in quads] if a.get("separate") else [quads]
        for g in groups:
            page = self.page(a["pno"])
            fn = {"highlight": page.add_highlight_annot, "underline": page.add_underline_annot,
                  "strikeout": page.add_strikeout_annot}[kind]
            self.style_annot(fn(quads=g), stroke=tuple(a["color"]))
        return {}, [a["pno"]], ()

    def op_add_note(self, a, _p):
        page = self.page(a["pno"])
        an = page.add_text_annot(self.fz.Point(a["point"]), a["text"], icon="Comment")
        self.style_annot(an, stroke=(1.0, 0.8, 0.1), content=a["text"])
        return {}, [a["pno"]], ()

    def op_add_ink(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        an = page.add_ink_annot([[(x, y) for x, y in a["points"]]])
        if a["highlighter"]:
            an.set_opacity(0.4)
            try:
                an.set_blendmode(fz.PDF_BM_Multiply)
            except Exception:
                pass
            an.set_info(subject="Leuchtstift")
        self.style_annot(an, stroke=tuple(a["color"]), width=a["width"])
        return {}, [a["pno"]], ()

    def op_add_line(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        an = page.add_line_annot(fz.Point(a["a"]), fz.Point(a["b"]))
        if a["arrow"]:
            an.set_line_ends(fz.PDF_ANNOT_LE_NONE, fz.PDF_ANNOT_LE_CLOSED_ARROW)
        self.style_annot(an, stroke=tuple(a["color"]), width=a["width"], fill=tuple(a["color"]) if a["arrow"] else None)
        return {}, [a["pno"]], ()

    def op_add_shape(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        r = fz.Rect(a["rect"]).normalize()
        if r.is_empty:
            raise OpError("invalid", "Leere Fläche.")
        an = page.add_rect_annot(r) if a["shape"] == "rect" else page.add_circle_annot(r)
        self.style_annot(an, stroke=tuple(a["color"]), width=a["width"])
        return {}, [a["pno"]], ()

    def _annot(self, page, xref):
        an = next((x for x in page.annots() if x.xref == xref), None)
        if an is None:
            raise OpError("notfound", "Die Anmerkung wurde nicht gefunden.")
        return an

    def op_edit_annot(self, a, _p):
        page = self.page(a["pno"])
        an = self._annot(page, a["xref"])
        if a["delete"]:
            page.delete_annot(an)
        else:
            an.set_info(content=a["content"])
            an.update()
        return {}, [a["pno"]], ()

    def op_fill_widget(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        w = next((x for x in page.widgets() if x.xref == a["xref"]), None)
        if w is None:
            raise OpError("notfound", "Das Formularfeld wurde nicht gefunden.")
        t = w.field_type
        if t == fz.PDF_WIDGET_TYPE_CHECKBOX:
            new = not (w.field_value not in (False, "Off", "", None))
            val = w.on_state() if new else "Off"
        elif t == fz.PDF_WIDGET_TYPE_RADIOBUTTON:
            val = w.on_state()
        elif t in (fz.PDF_WIDGET_TYPE_COMBOBOX, fz.PDF_WIDGET_TYPE_LISTBOX):
            items = [c if isinstance(c, str) else c[0] for c in (w.choice_values or [])]
            if a["value"] not in items:
                raise OpError("invalid", "Ungültiger Wert für das Auswahlfeld.")
            val = a["value"]
        elif t == fz.PDF_WIDGET_TYPE_TEXT:
            val = a["value"]
        else:
            raise OpError("invalid", "Dieser Feldtyp kann nicht ausgefüllt werden.")
        w.field_value = val
        w.update()
        return {}, [a["pno"]], ()

    def op_add_widget(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        names = {w.field_name for p in self.need_doc() for w in p.widgets()}
        name = a["name"]
        if name in names:
            i = 2
            while "%s_%d" % (name, i) in names:
                i += 1
            name = "%s_%d" % (name, i)
        w = fz.Widget()
        w.rect = fz.Rect(a["rect"])
        w.field_name = name
        w.border_color = (0.25, 0.4, 0.75)
        w.border_width = 1
        w.fill_color = (0.94, 0.96, 1.0)
        w.text_font = "Helv"
        w.text_fontsize = a["size"]
        if a["kind"] in (0, 1):
            w.field_type = fz.PDF_WIDGET_TYPE_TEXT
            w.field_value = a["value"]
            if a["kind"] == 1:
                w.field_flags |= fz.PDF_TX_FIELD_IS_MULTILINE
        elif a["kind"] == 2:
            w.field_type = fz.PDF_WIDGET_TYPE_CHECKBOX
            w.field_value = False
        else:
            w.field_type = fz.PDF_WIDGET_TYPE_COMBOBOX
            w.choice_values = a["choices"] or ["Option 1", "Option 2"]
            w.field_value = a["value"] if a["value"] in w.choice_values else w.choice_values[0]
        page.add_widget(w)
        return {}, [a["pno"]], ()

    def op_erase(self, a, _p):
        pno, kind, key = a["pno"], a["kind"], a["key"]
        page = self.page(pno)
        if kind == "box":
            if not isinstance(key, str) or not self.bx.remove(self.need_doc(), pno, key):
                raise OpError("notfound", "Das Objekt wurde nicht gefunden.")
        elif kind == "annot":
            page.delete_annot(self._annot(page, key))
        else:
            w = next((x for x in page.widgets() if x.xref == key), None)
            if w is None:
                raise OpError("notfound", "Das Formularfeld wurde nicht gefunden.")
            page.delete_widget(w)
        return {}, [pno], ()

    def op_clear_markups(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        kinds = (fz.PDF_ANNOT_HIGHLIGHT, fz.PDF_ANNOT_UNDERLINE, fz.PDF_ANNOT_STRIKE_OUT, fz.PDF_ANNOT_SQUIGGLY)
        for an in [x for x in page.annots() if x.type[0] in kinds]:
            page.delete_annot(an)
        return {}, [a["pno"]], ()

    def op_watermark(self, a, _p):
        fz, te = self.fz, self.te
        fs = te.FontSet.from_spec(a["font"])
        for pno in a["pages"]:
            page = self.page(pno)
            r = page.rect
            c = fz.Point(r.width / 2, r.height / 2)
            lines = a["text"].split("\n")
            w, h = te.block_size(lines, fs, a["size"])
            te.write_block(page, c - (w / 2, h / 2), lines, fs, a["size"], tuple(a["color"]), align=1, box_width=w,
                           opacity=a["opacity"], angle=a["angle"], pivot_view=c, overlay=not a["behind"])
        self.needs_subset = True
        return {}, list(a["pages"]), ()

    def op_page_numbers(self, a, _p):
        fz, te = self.fz, self.te
        fs = te.FontSet("sans")
        for pno, text in a["items"]:
            page = self.page(pno)
            r, m, size = page.rect, a["margin"], a["size"]
            w, h = te.block_size([text], fs, size)
            pos = a["pos"]
            x = {0: (r.width - w) / 2, 1: r.width - m - w, 2: m}[pos % 3]
            y = r.height - m - h if pos < 3 else m
            te.write_block(page, fz.Point(x, y), [text], fs, size, tuple(a["color"]))
        self.needs_subset = True
        return {}, [p for p, _ in a["items"]], ()

    # ------------------------------------------------------------------
    # Ändern: Textfelder, Formeln, Bilder
    # ------------------------------------------------------------------
    def _box(self, pno, name):
        b = next((b for b in self.boxes(pno) if b.name == name), None)
        if b is None:
            raise OpError("notfound", "Das Textfeld wurde nicht gefunden.")
        return b

    def op_box_create(self, a, _p):
        bx = self.bx
        data = a["data"]
        if a.get("grow"):
            data = self._limit_unwrapped(self.page(a["pno"]), self.fz.Point(a["tl"]), data)
        name = bx.create(self.need_doc(), a["pno"], self.fz.Point(a["tl"]), data)
        clean = bx.clean_data(dict(data, prect=[0, 0, 0, 0]))
        w, h, size, _ = bx.box_size(clean)
        self.needs_subset = True
        return {"name": name, "w": float(w), "h": float(h), "size": float(size)}, [a["pno"]], ()

    # ------------------------------------------------------------------
    # Einzeiliger Text wächst nach rechts (ab 2.2.0)
    # ------------------------------------------------------------------
    EDGE_MARGIN = 6.0          # Abstand zum Seitenrand (pt)
    NEXT_GAP = 4.0             # Abstand zum nächsten Inhalt (pt)

    def _natural_width(self, data):
        """Breite des Feldes, wenn der Text ohne Umbruch (nur auf eigenen Zeilen) steht; None bei ungültigen Daten."""
        if data.get("kind") != "text":
            return None
        clean = self.bx.clean_data(dict(data, wrap=False, prect=[0, 0, 0, 0]))
        if clean is None:
            return None
        return float(self.bx.box_size(clean)[0])

    def _free_right(self, page, vrect):
        """Rechte Grenze (Ansichtskoordinate), bis zu der ein Feld in der Zeilenhöhe von `vrect` wachsen darf: Seitenrand
        oder linke Kante des nächsten Inhalts (Text, Bild, Anmerkung) rechts davon in derselben Zeile."""
        fz, te = self.fz, self.te
        limit = float(page.rect.width) - self.EDGE_MARGIN
        try:
            band = fz.Rect(vrect.x1, vrect.y0, page.rect.width, vrect.y1)
            if band.is_empty:
                return max(limit, vrect.x1)

            def consider(r):
                nonlocal limit
                if r.x0 >= vrect.x1 - 0.5 and r.y0 < vrect.y1 - 1 and r.y1 > vrect.y0 + 1:
                    limit = min(limit, r.x0 - self.NEXT_GAP)
            for w in page.get_text("words", clip=te.view_rect_to_page(page, band))[:5000]:
                consider(te.page_rect_to_view(page, fz.Rect(w[:4])))
            for im in page.get_image_info()[:500]:
                consider(te.page_rect_to_view(page, fz.Rect(im["bbox"])))
            for n, an in enumerate(page.annots() or []):
                if n >= 500:
                    break
                consider(te.page_rect_to_view(page, an.rect))
        except Exception:                      # im Zweifel: nur der Seitenrand
            pass
        return max(limit, vrect.x1)

    def _grown_width(self, page, vrect, data, left, cur_w):
        """Neue Feldbreite für einzeiligen Text: so breit wie der Text, höchstens bis zum Seitenrand oder zum nächsten
        Inhalt; mindestens die bisherige Breite. `left` = linke Kante des Feldes (Ansicht), `vrect` = Zeile (Ansicht)."""
        nat = self._natural_width(data)
        if nat is None or nat <= cur_w:
            return cur_w
        avail = self._free_right(page, vrect) - left
        return max(cur_w, min(nat + 2.0, avail))

    def _limit_unwrapped(self, page, tl, data):
        """Text ohne Umbruch (ab 2.2.0 korrigiert): Ist er breiter als der Platz bis zum Seitenrand oder zum nächsten
        Inhalt rechts davon (Text, Bild, Anmerkung), wird das Feld so breit wie der freie Platz und bricht dort um.
        Selbst gesetzte Zeilenumbrüche bleiben. Passt der Text, bleibt alles unverändert."""
        if data.get("kind") != "text" or data.get("wrap"):
            return data
        clean = self.bx.clean_data(dict(data, prect=[0, 0, 0, 0]))
        if clean is None:
            return data
        w, h = (float(v) for v in self.bx.box_size(clean)[:2])
        band = self.fz.Rect(tl.x, tl.y, tl.x + 1, tl.y + h)
        avail = self._free_right(page, band) - tl.x
        # kleinster Platz: ein paar Zeichen breit (nie schmaler als die Seite hergibt)
        avail = max(avail, min(6 * float(clean["size"]) + 2 * self.bx.PAD, float(page.rect.width) - tl.x))
        if w <= avail + 0.5 or avail < 8:
            return data
        return dict(data, wrap=True, w=avail, h=1, autofit=False)

    def op_box_replace(self, a, _p):
        fz, te = self.fz, self.te
        pno = a["pno"]
        page = self.page(pno)
        box = self._box(pno, a["name"])
        old_view = te.page_rect_to_view(page, box.rect)
        tl = fz.Point(a["tl"]) if a["tl"] is not None else old_view.tl
        data = a["data"]
        grow = False
        if a.get("grow") and data is not None and a["tl"] is None and data.get("wrap") and data.get("kind") == "text":
            od = box.data if isinstance(getattr(box, "data", None), dict) else {}
            old_nat = self._natural_width(od) if od.get("kind") == "text" and od.get("wrap") else None
            old_text = "".join(sg[0] for sg in od.get("segs", []))
            # nur ein bisher einzeiliger Text (kein Zeilenumbruch, passte in die Breite) wächst mit
            grow = old_nat is not None and "\n" not in old_text and old_nat <= float(od.get("w", 0)) + 0.5
        self.bx.remove(self.need_doc(), pno, a["name"])
        new = None
        if data is not None:
            if grow:
                data = dict(data)
                band = fz.Rect(old_view.x0, old_view.y0, old_view.x1, old_view.y1)
                data["w"] = self._grown_width(page, band, data, tl.x, float(data["w"]))
            elif a.get("grow") and a["tl"] is None:
                data = self._limit_unwrapped(page, tl, data)
            new = self.bx.create(self.need_doc(), pno, tl, data)
            self.needs_subset = True
        return {"name": new}, [pno], ()

    def op_box_move(self, a, _p):
        new = self.bx.move(self.need_doc(), a["pno"], a["name"], a["dx"], a["dy"])
        if not new:
            raise OpError("notfound", "Das Textfeld wurde nicht gefunden.")
        return {"name": new}, [a["pno"]], ()

    def op_restack(self, a, _p):
        pno, key = a["pno"], a["key"]
        self.page(pno)
        name = key
        if a["kind"] == "img":
            name = self.bx.annot_to_image(self.need_doc(), pno, key)
            if not name:
                raise OpError("invalid", "Dieses Bild kann nicht umgeordnet werden (Stempel liegen immer oben).")
        if not self.bx.restack(self.need_doc(), pno, name, a["where"]):
            raise OpError("notfound", "Das Objekt wurde nicht gefunden.")
        return {"name": name}, [pno], ()

    @staticmethod
    def _one_line(span_rects, block_rect):
        """War der Textblock eine einzige Zeile? (alle Stücke auf gleicher Höhe, Block nicht höher als etwa eine Zeile)"""
        if not span_rects:
            return False
        h = max(r.height for r in span_rects)
        top = min(r.y0 for r in span_rects)
        return max(r.y0 for r in span_rects) - top < 0.5 * h and block_rect.height <= 1.5 * h

    def _try_line(self, a):
        """edit_line ausführen -> (ergebnis, ok). Ohne ok ist wieder der letzte bestätigte Stand geladen."""
        fz, engine, tl, te = self.fz, self.engine, self.tl, self.te
        pno = a["pno"]
        page = self.page(pno)
        own = [b.rect for b in self.boxes(pno) if b.data["kind"] != "image"]
        marks = engine.suspend_marks(page)             # Schwärzungs-Markierungen hier NICHT anwenden
        spec = a.get("sub")
        sub = None if spec is None else lambda bold, italic: te.fontset(spec, bold, italic).primary
        res = {"done": True, "reason": "", "chars": "", "font": "", "bold": False, "italic": False,
               "wrapped": False, "size": 0.0}
        try:
            done = tl.edit_line(self.need_doc(), pno, fz.Rect(a["rect"]), a["old"], a["new"], own=own, substitute=sub,
                                shrink=bool(a.get("shrink")))
            res.update(wrapped=done["wrapped"], size=min(max(done["size"], 0.0), 1000.0))
        except Exception as ex:                        # auch Unerwartetes: nichts ändern, Grund melden
            self.rollback()
            reason = ex.reason if isinstance(ex, tl.NotExact) else "layout"
            res.update(done=False, reason=reason, chars=T(getattr(ex, "chars", ""), 200))
            like = getattr(ex, "like", None)
            if like:
                res.update(font=T(like[0], 300), bold=bool(like[1]), italic=bool(like[2]))
            return res, False
        engine.restore_marks(self.need_doc()[pno], marks)
        return res, True

    def op_edit_line(self, a, _p):
        """Nur das Geänderte einer Zeile ersetzen. Geht das nicht sicher, bleibt das Dokument unverändert."""
        res, ok = self._try_line(a)
        if not ok:
            return res, None, ("nochange",)
        self.needs_subset = self.needs_subset or a.get("sub") is not None
        return res, [a["pno"]], ()

    def op_preview_line(self, a, _p):
        """Vorschau: ändern, Seite darstellen, wieder zurück (das Dokument bleibt, wie es war)."""
        data, ok = b"", True
        try:
            res, ok = self._try_line(a)
            res.update(w=0, h=0, stride=0, scale=0.0)
            if ok:
                head, data = self.op_render(dict(pno=a["pno"], scale=a["scale"], annots=True, invert=a["invert"],
                                                 max_pixels=a["max_pixels"]), b"")
                res.update(head)
        finally:
            if ok:                      # sonst hat _try_line schon zurückgesetzt
                self.rollback()
        return res, data

    def op_edit_block(self, a, _p):
        fz, te, engine = self.fz, self.te, self.engine
        pno = a["pno"]
        page = self.page(pno)
        rect = fz.Rect(a["rect"])
        vrect = te.page_rect_to_view(page, rect)
        marks = engine.suspend_marks(page)             # Schwärzungs-Markierungen hier NICHT anwenden
        for sr in a["span_rects"]:
            r = fz.Rect(sr)
            h = r.height
            page.add_redact_annot(fz.Rect(r.x0 + 0.2, r.y0 + h * 0.2, r.x1 - 0.2, r.y1 - h * 0.2), fill=False)
        page.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE, graphics=fz.PDF_REDACT_LINE_ART_NONE)
        page.add_redact_annot(rect + (-0.5, -0.5, 0.5, 0.5), fill=False)
        page.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE, graphics=fz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                              text=fz.PDF_REDACT_TEXT_NONE)
        engine.restore_marks(self.need_doc()[pno], marks)
        if a["data"] is not None:
            data = dict(a["data"])
            pad = self.bx.PAD
            data["w"] = vrect.width * 1.05 + 2 * pad + 2
            if self._one_line([fz.Rect(r) for r in a["span_rects"]], vrect):
                # ab 2.2.0: einzeiliger Text wird länger -> Feld wächst nach rechts (bis Seitenrand/nächster Inhalt),
                # erst danach Umbruch. Mehrzeilige Absätze behalten ihre Breite.
                data["w"] = self._grown_width(page, vrect, data, vrect.x0 - pad, data["w"])
            self.bx.create(self.need_doc(), pno, vrect.tl - (pad, pad), data)
            self.needs_subset = True
        return {}, [pno], ()

    def op_image_create(self, a, payload):
        self.engine.check_insert_image(payload)
        name = self.bx.create_image(self.need_doc(), a["pno"], self.fz.Rect(a["vrect"]), png=bytes(payload),
                                    label=a["label"])
        return {"name": name}, [a["pno"]], ()

    def op_image_resize(self, a, _p):
        self.page(a["pno"])
        n = self.bx.resize_image(self.need_doc(), a["pno"], a["name"], self.fz.Rect(a["vrect"]))
        if not n:
            raise OpError("notfound", "Das Bild wurde nicht gefunden.")
        return {"name": n}, [a["pno"]], ()

    def op_stamp_add(self, a, payload):
        self.engine.check_insert_image(payload)
        page = self.page(a["pno"])
        an = page.add_stamp_annot(self.fz.Rect(a["rect"]), stamp=bytes(payload))
        self.style_annot(an, content="Stempel")
        return {}, [a["pno"]], ()

    def op_annot_move(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        an = self._annot(page, a["xref"])
        m = page.derotation_matrix
        d = fz.Point(a["dx"], a["dy"]) * fz.Matrix(m.a, m.b, m.c, m.d, 0, 0)
        an.set_rect(fz.Rect(an.rect) + (d.x, d.y, d.x, d.y))
        return {}, [a["pno"]], ()

    def op_annot_set_rect(self, a, _p):
        page = self.page(a["pno"])
        an = self._annot(page, a["xref"])
        an.set_rect(self.te.view_rect_to_page(page, self.fz.Rect(a["vrect"])))
        return {}, [a["pno"]], ()

    # ------------------------------------------------------------------
    # Schwärzen / Bereinigen
    # ------------------------------------------------------------------
    def op_add_marks(self, a, _p):
        page = self.page(a["pno"])
        for r in a["rects"]:
            self.engine.add_mark(page, self.fz.Rect(r))
        return {}, [a["pno"]], ()

    def op_add_marks_multi(self, a, _p):
        by = {}
        for pno, r in a["items"]:
            by.setdefault(pno, []).append(r)
        for pno, rects in by.items():
            page = self.page(pno)
            for r in rects:
                self.engine.add_mark(page, self.fz.Rect(r))
        return {}, sorted(by), ()

    def op_remove_mark_at(self, a, _p):
        fz = self.fz
        page = self.page(a["pno"])
        pt = fz.Point(a["point"])
        for an in page.annots(types=[fz.PDF_ANNOT_REDACT]):
            if an.rect.contains(pt):
                page.delete_annot(an)
                break
        return {}, [a["pno"]], ()

    def op_clear_marks(self, a, _p):
        for pno in a["pages"]:
            self.engine.suspend_marks(self.page(pno))
        return {}, list(a["pages"]), ()

    def op_apply_redactions(self, a, _p):
        """Alle Markierungen endgültig schwärzen (pro Seite schwärzen + prüfen; ein Fehler -> alles zurück)."""
        doc = self.need_doc()
        engine = self.engine
        marks = {}
        for pno in range(doc.page_count):
            rects = self.mark_rects(pno)
            if rects:
                marks[pno] = [self.fz.Rect(r) for r in rects]
        if not marks:
            raise OpError("notfound", "Keine Schwärzungs-Markierungen vorhanden.")
        words, digests, results, stats = set(), set(), [], {}
        terms = sorted(set(a["terms"]))
        last = max(marks)
        for pno in sorted(marks):
            page = doc[pno]
            rects = marks[pno]
            for r in rects:
                words.update(engine.words_in_rect(page, r))
            digests.update(engine._image_digests(page, rects))
            results.append(engine.redact_rects(doc[pno], rects))       # prüft selbst; Fehler -> RedactionError
            if pno == last:
                for t in terms:
                    for k, v in engine.purge_term(doc, t).items():
                        stats[k] = stats.get(k, 0) + v
        regions = [[doc[pno].xref, R(r)] for pno, rects in sorted(marks.items()) for r in rects if R(r)]
        rest = sum(len(p.search_for(t)) for t in terms for p in doc)
        res = {"words": sorted(w[:protocol.MAX_TERM] for w in words if w.strip())[:100_000],
               "digests": sorted(digests), "regions": regions,
               "n_regions": sum(len(v) for v in marks.values()), "n_pages": len(marks),
               "removed": sum(int(x) for x in results), "images": sum(x.images for x in results),
               "complex": sum(x.complex_removed for x in results), "alternatives": sum(x.alternatives for x in results),
               "stats": [[T(k, 200), int(v)] for k, v in sorted(stats.items())], "rest": rest}
        return res, list(marks), ("structure",) if (stats or terms) else ()

    def op_redact_rect(self, a, _p):
        engine = self.engine
        pno = a["pno"]
        page = self.page(pno)
        rect = self.fz.Rect(a["rect"])
        words = engine.words_in_rect(page, rect)
        digests = engine._image_digests(page, [rect])
        removed = engine.redact_rects(page, [rect])
        return ({"words": sorted(w[:protocol.MAX_TERM] for w in words if w.strip()), "digests": sorted(digests),
                 "region": [self.need_doc()[pno].xref, R(rect)], "removed": int(removed)}, [pno], ())

    def op_purge_terms(self, a, _p):
        doc = self.need_doc()
        engine = self.engine
        stats = {}
        page_terms = set(a["page_text_terms"])
        for t in a["terms"]:
            for k, v in engine.purge_term(doc, t).items():
                stats[k] = stats.get(k, 0) + v
            if t in page_terms:
                for page in doc:
                    hits = page.search_for(t)
                    if hits:
                        engine.redact_rects(page, hits)
        return {"stats": [[T(k, 200), int(v)] for k, v in sorted(stats.items())]}, None, ("structure",)

    def op_sanitize(self, a, _p):
        rep = self.engine.sanitize(self.need_doc(), dict(a))
        return {"entfernt": [T(x, 2000) for x in rep["entfernt"]][:100],
                "rest": [T(x, 2000) for x in rep["rest"]][:100]}, None, ("structure",)


# ==========================================================================
# Hauptschleife
# ==========================================================================
def _error_message(ex):
    """Meldung für die Oberfläche: Sicherheits-/Schwärzungsfehler im Wortlaut, sonst nur die Fehlerart
    (Fehlertexte der Engine könnten Dokumentinhalte enthalten)."""
    import security as sec
    if isinstance(ex, OpError):
        return ex.code, ex.message
    if isinstance(ex, sec.RedactionError):
        return "redaction", str(ex)
    if isinstance(ex, sec.SecurityError):
        return "security", str(ex)
    if isinstance(ex, MemoryError):
        return "limit", "Zu wenig Arbeitsspeicher für diese Aktion (Speichergrenze des PDF-Dienstes)."
    if isinstance(ex, (ValueError, IndexError, KeyError)):
        return "invalid", "Ungültige Eingabe (%s)." % type(ex).__name__
    return "internal", "Interner Fehler im PDF-Dienst (%s)." % type(ex).__name__


def handle(svc, obj, payload):
    """
    Eine (Umschlag-geprüfte) Anfrage ausführen. Ändernde Operationen sind transaktional: bei jedem Fehler
    gilt wieder der letzte bestätigte Stand. Die eigene Antwort wird nach demselben Schema geprüft wie in der
    Oberfläche. Rückgabe (antwort, binärteil, beenden).
    """
    rid, name = obj["id"], obj["op"]
    op = protocol.OPS.get(name)
    resp = {"id": rid, "op": name}
    out_payload = b""
    try:
        if op is None or name == "hello":
            raise OpError("invalid", "Unbekannte Operation.")
        if len(payload) > op.pin:
            raise OpError("limit", "Daten zu gross.")
        a = op.req(obj["args"], "$.args")
        if name == "shutdown":
            return dict(resp, ok=True, result={}), b"", True
        fn = getattr(svc, "op_" + name)
        if op.mutating:
            if name != "new_document":
                svc.need_doc()
            prev_doc, prev_cp = svc.doc, svc.checkpoint
            try:
                res, changed, flags = fn(a, payload)
                if "nochange" in flags:
                    res["doc"] = svc.state()
                else:
                    out_payload = svc.commit()
                    res["doc"] = svc.state(changed=changed or [], structure="structure" in flags or changed is None)
                res = op.resp(res, "$.result")         # eigene Antwort prüfen (gleiche Regeln wie die Oberfläche)
                if len(out_payload or b"") > op.pout:
                    raise OpError("limit", "Ergebnis zu gross.")
            except BaseException:
                svc.checkpoint = prev_cp                # transaktional: letzter bestätigter Stand
                if prev_cp:
                    svc.rollback()
                else:
                    svc.doc = prev_doc
                raise
        else:
            prev_doc, prev_cp = svc.doc, svc.checkpoint          # open/load_state ersetzen das Dokument
            try:
                res, out_payload = fn(a, payload)
                res = op.resp(res, "$.result")
                if len(out_payload or b"") > op.pout:
                    raise OpError("limit", "Ergebnis zu gross.")
            except BaseException:
                svc.doc, svc.checkpoint = prev_doc, prev_cp
                raise
        resp.update(ok=True, result=res)
    except ipc.ProtocolError as ex:
        resp.update(ok=False, error={"code": "invalid", "message": T(str(ex), ERR_TEXT_MAX)})
        out_payload = b""
    except BaseException as ex:                        # noqa: B902 – jede Ausnahme wird gemeldet
        if isinstance(ex, (KeyboardInterrupt, SystemExit)):
            raise
        code, msg = _error_message(ex)
        resp.update(ok=False, error={"code": code, "message": T(msg, ERR_TEXT_MAX)})
        out_payload = b""
    return resp, out_payload or b"", False


def engine_cli_modules():
    """
    Ab 2.1.2: vorhandene Module der Engine-Kommandozeile (CVE-2026-82035) – pymupdf.__main__ und fitz.__main__.
    2.1.1 prüfte nur pymupdf. fitz wird nur geprüft, wenn das Paket überhaupt im Programm ist (find_spec("fitz")
    lädt nichts; erst dann wird nach dem Untermodul gesucht). Eine Suche, die selbst scheitert, gilt als Fund.
    Das Untermodul wird über dieselben Sucher (sys.meta_path) gesucht, OHNE das Paket zu laden:
    importlib.util.find_spec("fitz.__main__") führte fitz/__init__.py aus, dessen Warnung auf der Standardausgabe
    landete – dem Antwortkanal zur Oberfläche («Falsche Kennung», Dienst startete im Nix-Paket nicht).
    """
    import importlib.util

    def submodule(pkg_spec, name):
        for finder in sys.meta_path:
            find = getattr(finder, "find_spec", None)
            spec = find(name, pkg_spec.submodule_search_locations) if find else None
            if spec is not None:
                return spec
        return None
    found = []
    for pkg in ("pymupdf", "fitz"):
        try:
            spec = importlib.util.find_spec(pkg)
            if spec is None:
                continue
            if submodule(spec, pkg + ".__main__") is not None:
                found.append(pkg + ".__main__")
        except ModuleNotFoundError:
            continue
        except Exception as ex:
            found.append("%s.__main__ (nicht prüfbar: %s)" % (pkg, type(ex).__name__))
    return found


def serve(read, write):
    # 1) Begrüssung: Sandbox von innen prüfen, BEVOR irgendetwas Fremdes verarbeitet wird
    obj, payload = ipc.read_frame(read, ipc.KIND_REQUEST, max_payload=0)
    protocol.check_request_envelope(obj)
    if obj["op"] != "hello":
        return 3
    op = protocol.OPS["hello"]
    args = op.req(obj["args"], "$.args")
    if args["version"] != ipc.PROTO_VERSION:
        return 3
    checks = sandbox.inner_checks(args["canary"])
    level = sandbox.expected_level()          # Windows: «windows-appcontainer»; Linux ab 2.1.0: sandbox.linux_level()
    import security as sec
    fail = sec.block_network()                         # zusätzlich: Netzwerksperre im Programm
    checks.append(("Netzwerksperre im Programm", not fail, ", ".join(fail) or "aktiv"))
    import pymupdf as fz
    fz.TOOLS.mupdf_display_errors(False)
    fz.TOOLS.mupdf_display_warnings(False)
    import engine
    blocked = engine.SIGNING_FUNCTIONS_BLOCKED
    probe = fz.open()
    probe.new_page()
    pd = fz._as_pdf_document(probe)
    fz.mupdf.pdf_enable_js(pd)
    js_compiled = bool(fz.mupdf.pdf_js_supported(pd))
    probe.close()
    try:
        pos_ok = engine.redaction_position_selftest()
    except Exception:
        pos_ok = False
    try:
        rot_ok = engine.rotated_text_selftest()             # ab 2.1.0: Korrektur PDFED-002
    except Exception:
        rot_ok = False
    if getattr(sys, "frozen", False) or sandbox.packaged():
        # ab 2.1.1: CVE-2026-82035 (PyMuPDF <= 1.28.2, Pfadüberschreitung in extract_objects() der Kommandozeile
        # pymupdf/__main__.py). Das Programm ruft sie nie auf; im fertigen Programm darf sie gar nicht vorhanden sein.
        cli = engine_cli_modules()
        checks.append(("Engine-Kommandozeile nicht im Programm (CVE-2026-82035)", not cli,
                       "nicht vorhanden" if not cli else ", ".join(cli) + " vorhanden!"))
    qt = sorted(m for m in sys.modules if m.startswith("PySide6"))
    checks.append(("Kein Qt im PDF-Dienst", not qt, ", ".join(qt[:3]) or "nicht geladen"))
    # ab 2.0.1: DLL-Positivliste NACH dem Laden der Engine (alle nativen Bibliotheken sind jetzt geladen)
    import dllguard
    guard = dllguard.default_guard()
    g_ok, g_bad, g_n = guard.check()
    if getattr(sys, "frozen", False) and guard.manifest is None:
        g_ok, g_bad = False, ["Positivliste fehlt"] + g_bad
    checks.append(("Nur zugelassene Bibliotheken geladen (Positivliste)", g_ok,
                   ("%d Module" % g_n) if g_ok else "; ".join(g_bad[:5])[:480]))
    report = {"platform": sys.platform[:40], "level": level, "pid": os.getpid(),
              "checks": [[n, bool(o), d] for n, o, d in checks]}
    result = {"nonce": args["nonce"], "version": ipc.PROTO_VERSION, "sandbox": report,
              "engine": {"pymupdf": fz.VersionBind[:500], "mupdf": fz.VersionFitz[:500],
                         "js_compiled": js_compiled, "signing_blocked": int(blocked),
                         "redaction_position_ok": bool(pos_ok), "rotated_text_ok": bool(rot_ok)}}
    ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": obj["id"], "op": "hello", "ok": True, "result": result})
    if not all(c[1] for c in checks):
        return 4                                       # Oberfläche beendet den Dienst ohnehin; nichts verarbeiten
    svc = Service()
    last_id = obj["id"]
    while True:
        try:
            obj, payload = ipc.read_frame(read, ipc.KIND_REQUEST, max_payload=protocol.MAX_DOC_BYTES)
            protocol.check_request_envelope(obj)
        except ipc.ProtocolError:
            return 5                                   # Verbindung nicht mehr vertrauenswürdig
        rid = obj["id"]
        if rid <= last_id:
            return 5                                   # Wiederholung/Verwechslung: Nummern steigen streng
        last_id = rid
        if not guard.recheck()[0]:                     # ab 2.0.1: neu geladene Bibliothek nicht zugelassen
            return 6                                   # sofort beenden – nichts mehr verarbeiten (fail-closed)
        resp, out_payload, stop = handle(svc, obj, payload)
        if stop:
            ipc.write_frame(write, ipc.KIND_RESPONSE, resp)
            return 0
        ipc.write_frame(write, ipc.KIND_RESPONSE, resp, out_payload or b"")


def main():
    """Einstieg des Dienstes (pdf_service.py --pdf-service). Fail-closed bei jedem Sandbox-Fehler."""
    if sys.platform.startswith("linux"):
        try:
            sandbox.apply_linux_self_sandbox()
        except Exception:
            return 2
    elif sys.platform != "win32":
        return 2
    try:
        read, write = sandbox.service_stdio()
    except Exception:
        return 2
    try:
        return serve(read, write)
    except ipc.ProtocolError:
        return 5
