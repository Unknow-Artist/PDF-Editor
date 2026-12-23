import sys, re, binascii
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))   # Projektordner
sys.path.insert(0, ROOT); sys.path.insert(0, ROOT + r"\tests")
import testsupport as ts
ts.allow_dev_engine(); fz = ts.engine()
import engine
S = "TOPSECRET4711"

def build():
    d = fz.open()
    p = d.new_page(width=612, height=792)
    p.insert_text((72, 100), "Vertraulich: " + S + " Ende", fontsize=12)            # sichtbarer Text
    p.insert_text((72, 140), "Unsichtbar " + S + " unten", fontsize=12, render_mode=3)  # Tr 3, ausserhalb der Schwärzfläche
    p.insert_text((72, 180), "Zweite Stelle " + S, fontsize=12)                      # zweite sichtbare Stelle, NICHT markiert
    p.add_text_annot((300, 300), "Kommentar mit " + S)                               # Anmerkung
    p.add_freetext_annot(fz.Rect(300, 400, 500, 440), "Freitext " + S)
    w = fz.Widget(); w.field_type = fz.PDF_WIDGET_TYPE_TEXT; w.field_name = "f1"; w.field_value = S; w.rect = fz.Rect(72, 500, 250, 520)
    p.add_widget(w)
    p.insert_link({"kind": fz.LINK_URI, "from": fz.Rect(72, 90, 200, 105), "uri": "http://x/?q=" + S})
    d.set_metadata({"title": "Titel " + S, "author": S, "subject": "s", "keywords": S, "creator": "", "producer": "", "creationDate": "", "modDate": ""})
    d.set_xml_metadata("<x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'><rdf:Description><dc:title xmlns:dc='http://purl.org/dc/elements/1.1/'>%s</dc:title></rdf:Description></rdf:RDF></x:xmpmeta>" % S)
    d.set_toc([[1, "Kapitel " + S, 1]])
    d.embfile_add("anlage-%s.txt" % S, ("Inhalt " + S).encode(), desc="Beschreibung " + S)
    return d

def forms_of(raw_doc_bytes):
    d = fz.open("pdf", raw_doc_bytes)
    blobs = {"Rohdatei": raw_doc_bytes}
    for x in range(1, d.xref_length()):
        try:
            if d.xref_is_stream(x): blobs["Stream %d" % x] = d.xref_stream(x) or b""
            blobs["Objekt %d" % x] = (d.xref_object(x, compressed=False) or "").encode("latin-1", "replace")
        except Exception: pass
    return blobs

def leaks(data):
    pats = {"Klartext": S.encode(), "UTF-16BE": S.encode("utf-16-be"), "UTF-16LE": S.encode("utf-16-le"), "Hex": binascii.hexlify(S.encode()), "HexUTF16": binascii.hexlify(S.encode("utf-16-be")), "Hex(klein)": binascii.hexlify(S.encode()).lower()}
    out = []
    for n, b in forms_of(data).items():
        for k, p in pats.items():
            if p in b or p.lower() in b.lower(): out.append((n, k))
    return out

for scenario in ("A: nur Fläche der ersten Stelle", "B: Fläche + purge_term (Alle Treffer)"):
    d = build(); p = d[0]
    hit = p.search_for(S)[0]
    rect = fz.Rect(hit) + (-2, -2, 2, 2)
    res = engine.redact_rects(p, [rect])
    if scenario.startswith("B"):
        print("  purge_term:", engine.purge_term(d, S))
        try: print("  sanitize :", engine.sanitize(d, dict(engine.SANITIZE_DEFAULTS)))
        except Exception as ex:
            print("  sanitize FEHLER:", type(ex).__name__, ex)
    data = d.tobytes(garbage=3, deflate=1, clean=1)
    L = leaks(data)
    ordered = {}
    for n, k in L: ordered.setdefault(re.sub(r"\d+", "#", n), set()).add(k)
    print(scenario, "-> Fundstellen:", {k: sorted(v) for k, v in ordered.items()} or "keine")
    d2 = fz.open("pdf", data)
    print("   Seitentext enthält Geheimnis:", S in d2[0].get_text(), "| Anzahl search_for:", len(d2[0].search_for(S)))
    try:
        print("   redaction_audit:", engine.redaction_audit(d2, [(0, rect)], [S] if scenario.startswith("B") else [], [S] if scenario.startswith("B") else []))
    except Exception as ex: print("   redaction_audit Fehler", ex)

print("\nC: Alle Treffer (jede Fundstelle der Seite markiert) + purge_term")
d = build(); p = d[0]
rects = [fz.Rect(h) + (-1, -1, 1, 1) for h in p.search_for(S)]
print("  Fundstellen auf der Seite:", len(rects))
res = engine.redact_rects(p, rects)
print("  purge_term:", engine.purge_term(d, S))
data = d.tobytes(garbage=3, deflate=1, clean=1)
ordered = {}
for n, k in leaks(data): ordered.setdefault(re.sub(r"\d+", "#", n), set()).add(k)
print("  Fundstellen im gespeicherten Dateiinhalt:", {k: sorted(v) for k, v in ordered.items()} or "keine")
d2 = fz.open("pdf", data)
print("  Seitentext:", repr(d2[0].get_text().strip()[:200]))
print("  redaction_audit:", engine.redaction_audit(d2, [(0, r) for r in rects], [S], [S]))
for k in ("Titel", "author"): print("  Metadaten", k, "=", repr(d2.metadata.get(k.lower())))
print("  XMP:", repr((d2.get_xml_metadata() or "")[:80]), "| TOC:", d2.get_toc(), "| Anhänge:", d2.embfile_count(), "| Annots:", [(a.type[1], a.info.get("content")) for a in d2[0].annots()], "| Felder:", [(w.field_name, w.field_value) for w in d2[0].widgets()], "| Links:", d2[0].get_links())
