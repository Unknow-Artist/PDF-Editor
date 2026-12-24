# -*- coding: utf-8 -*-
"""
2.2.0 (Vorabversion) – sechs Korrekturen, je mit eigenem Test:
  1  Eigenschaften-Bereich (Werkzeugleiste links): «Seite 1 / 2», «Seite 120 / 250» ganz sichtbar
  2  Schwärzungsbericht: englische Oberfläche = alle Zeilen englisch (auch mit Zahlen und Warnfälle), deutsch unverändert
  3  «Geprüft»/«Verified» und Warnfarben in der Statusleiste: Kontrast >= 4,5:1 in allen 7 Oberflächen, hell und dunkel
  4  Aktive Seite in der Seitenleiste sofort markiert (auch nach Wechsel der Oberfläche); Scrollen zeichnet ganze Kacheln
  5  Titelleiste/Texte auf Englisch «Untitled» statt «Unbenannt»
  6  Direkt eingegebener Text springt beim Beenden nicht (<= 1 px bei 100 % und 200 % Zoom)
Offscreen, nur selbst erzeugte Testkopien. Aufruf: python tests/vorabversion_test.py
"""
import ast
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir("pdfeditor-vorab-")
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import secstate  # noqa: E402
import theme  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(70), info)


pe.MainWindow.CAP_TO_SCREEN = False
app = QApplication(sys.argv)
app.setStyle("Fusion")
MSGS = []
QMessageBox.information = staticmethod(lambda parent, title, text, *a, **k: MSGS.append((title, text)) or QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)

for n in (2, 250):
    d = fz.open()
    for i in range(n):
        d.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
    d.save("vorab_%d.pdf" % n)                                   # Testkopien
P2, P250 = os.path.join(_WORK, "vorab_2.pdf"), os.path.join(_WORK, "vorab_250.pdf")


def settle(n=6):
    for _ in range(n):
        QTest.qWait(25)
        app.processEvents()


# deutsche Wörter, die in englischem Text nicht vorkommen dürfen (Umlaute und ß zählen immer)
WORDS = ("Datei|Seite|Seiten|Lesezeichen|Kommentar|Werkzeug|Speicher|Öffnen|Hinweis|Farbe|Markier|Notiz|Schwärz|"
         "Einfüg|Bearbeit|Auswahl|Textfeld|geprüft|gespeichert|geändert|Aktiv|keine|Breite|Kein|Dokument|Unbenannt|"
         "Suchen|Treffer|Eigenschaft|Rückgängig|Ansicht|Bild|Unterschrift|Passwort|Bereinigen|Zurück|Fehler|"
         "Warnung|nicht|und|oder|für|mit|der|die|das|auf|von|nach|noch|alle|Begriff|Fläche|Anhang|Anhänge|Anmerkung|"
         "Formular|Fassung|Revision|Objekt|Prüfung|durchsuch|lesbar|Grenze|Speichergrenze|zu viele|Fund|Reste|"
         "geschwärzt|Schwärzung|Datenstr|Strukturbaum|Alternativtext|Verzeichnis|eingebettet|Vorschaubild|"
         "Originalbild|Bildobjekt|Beschriftung|Verknüpf|verknüpf|Komprimierung|unterstützt|entpackt|grösser|"
         "Gesamtgrenze|erreicht|beschädigt|passwortgeschützt|Binärformat|Inhalt|Einträge|Abschluss|Ergebnis|fehlt")
GER = re.compile(r"[äöüÄÖÜß]|\b(%s)" % WORDS)


# ==========================================================================================================
print("\n== 1: Eigenschaften-Bereich – Seitenzahl ganz sichtbar ==")
w = pe.MainWindow()
pe.OPEN_WINDOWS.append(w)
w.resize(1400, 800)
w.show()
settle(10)


def page_label_ok(win, tag):
    pp = win.cw["ppage"]
    need = pp.fontMetrics().horizontalAdvance(pp.text())
    foot_ok = all(win.props_host.rect().contains(wd.mapTo(win.props_host, QPoint(0, 0))) and
                  wd.mapTo(win.props_host, QPoint(wd.width() - 1, 0)).x() < win.props_host.width()
                  for wd in (pp, win.zoom_label))
    check("%s: «%s» ganz sichtbar (%d von %d px)" % (tag, pp.text(), pp.width(), need),
          pp.isVisible() and pp.width() >= need and foot_ok, "")


for path, tag in ((P2, "2 Seiten"), (P250, "250 Seiten")):
    assert w.open_file(path)
    settle(10)
    w.set_design("sidebar")
    settle(10)
    for wd in (1400, 1100):
        w.resize(wd, 800)
        settle(8)
        if w.props_host.isVisible():
            w.view.goto_page(0)
            settle(4)
            page_label_ok(w, "%s, %d px, Seite 1" % (tag, wd))
            if tag.startswith("250"):
                w.view.goto_page(119)
                settle(4)
                page_label_ok(w, "%s, %d px, Seite 120" % (tag, wd))
    # Mindestbreite: Eigenschaften über den Pfeil öffnen (sofern automatisch eingeklappt)
    w.resize(w.minimumWidth(), 800)
    settle(8)
    w.resize(w.minimumWidth(), 800)
    settle(8)
    if not w.props_host.isVisible():
        w._expand_props()
        settle(8)
    if w.props_host.isVisible():
        w.view.goto_page(0)
        settle(4)
        page_label_ok(w, "%s, Mindestbreite %d px" % (tag, w.width()))
    check("%s: Seitenzahl-Feld hat feste Mindestbreite für «Seite 9999 / 9999»" % tag,
          w.cw["ppage"].minimumWidth() >= w.cw["ppage"].fontMetrics().horizontalAdvance("Seite 9999 / 9999"),
          w.cw["ppage"].minimumWidth())


# ==========================================================================================================
print("\n== 2: Schwärzungsbericht in beiden Sprachen ==")


def engine_strings():
    """Alle Texte, die der PDF-Dienst als «nicht geprüft»/«Rest» meldet (aus engine.py gelesen, Platzhalter gefüllt)."""
    tree = ast.parse(open(os.path.join(ROOT, "engine.py"), encoding="utf-8").read())
    out = set()

    def const_str(n):
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
            n = n.left
        return n.value if isinstance(n, ast.Constant) and isinstance(n.value, str) else None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        owner = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
        pick = []
        if name == "append" and owner in ("unchecked", "problems"):
            pick = [node.args[0]]
        elif name in ("add", "note") and not isinstance(f, ast.Attribute):
            pick = [a for a in node.args[:2]]
        for a in pick:
            s = const_str(a)
            if s and re.search(r"[A-Za-zÄÖÜäöü]{4}", s) and not s.startswith(("(", "/")):
                out.add(s)
    filled = set()
    for s in out:
        filled.add(re.sub(r"%[-\d.]*[sdf]", lambda m: "7" if m.group(0)[-1] in "df" else "x7", s))
    return sorted(filled)


ENGINE = engine_strings()
check("engine.py: Meldungstexte gefunden (%d)" % len(ENGINE), len(ENGINE) >= 40, len(ENGINE))

UNCHECKED = ["Datenströme nicht (vollständig) durchsuchbar: Objekt nicht lesbar – 3 Objekt(e), z. B. 5, 6",
             "Fläche auf Seite 2 (Seite fehlt)", "Bildobjekt 5 (zu gross für den Abgleich mit den Originalbildern)",
             "Dateianhang «x7» (Seite 3) (zu viele Anhänge – nicht durchsucht)"] + ENGINE
FOUND = {"Geschwärzte Fläche auf Seite 2": {"Seitentext": 1},
         "GEHEIM": {"Seitentext": 2, "Lesezeichen": 1, "XMP-Metadaten": 1, "Kommentare/Notizen": 1, "Textfeld-Daten": 1},
         "Originalbild aus geschwärzter Fläche": {"Eingebettete Datei": 1}}
CASES = {
    "ok": ({}, [], 2, {"GEHEIM"}, 1),
    "ok ohne Flächen": ({}, [], 0, set(), 0),
    "nicht verifizierbar": ({}, list(UNCHECKED), 3, {"GEHEIM", "Name"}, 2),
    "Reste": (FOUND, [], 3, {"GEHEIM"}, 1),
    "Reste + offen": (FOUND, list(UNCHECKED), 4, {"GEHEIM", "Name"}, 3),
}


def run_cases(lang):
    theme.set_language(lang)
    res = {}
    for name, (found, unc, nreg, terms, nimg) in CASES.items():
        res[name] = secstate.redaction_report_lines(found, unc, nreg, terms, nimg, "Originalbild aus geschwärzter Fläche")
    return res


DE = run_cases("de")
DE_FIRST = {"ok": "✓ SCHWÄRZUNG VERIFIZIERT: Alle Prüfungen der gespeicherten Datei vollständig ohne Fund.",
            "nicht verifizierbar": "⚠ SCHWÄRZUNG NICHT VERIFIZIERBAR: Einzelne Inhalte konnten nicht geprüft werden "
                                   "(siehe unten). Für diese Inhalte gibt es keine Aussage.",
            "Reste": "⚠ SCHWÄRZUNG MIT BEKANNTEN RESTEN GESPEICHERT (siehe unten)."}
for k, first in DE_FIRST.items():
    check("deutsch unverändert: %s" % k, DE[k][1][0] == first, DE[k][1][0][:60])
check("deutsch unverändert: «%d geschwärzte Fläche(n)»", "✓ 2 geschwärzte Fläche(n): kein Text mehr vorhanden" in DE["ok"][1])
check("deutsch unverändert: Warnfälle (Fund/Nicht geprüft) wörtlich",
      "GEFUNDENE RESTE (bewusst so gespeichert):" in DE["Reste"][1] and "NICHT GEPRÜFT (bewusst akzeptiert):" in DE["nicht verifizierbar"][1]
      and all(("⚠ " + u) in DE["nicht verifizierbar"][1] for u in UNCHECKED))
check("Urteile unverändert (ok/unverified/residue)",
      [DE[k][0] for k in ("ok", "nicht verifizierbar", "Reste")] == ["ok", "unverified", "residue"])

theme.set_language("en")
theme.install_language_hooks(app)
EN = run_cases("en")
for name, (verdict, lines) in EN.items():
    bad = [l for l in lines if GER.search(l)]
    check("englisch: «%s» – alle %d Zeilen englisch" % (name, len(lines)), not bad, " | ".join(bad)[:900])
    check("englisch: «%s» – Urteil gleich wie deutsch" % name, verdict == DE[name][0])
bad = [(s, theme.tr(s)) for s in ENGINE if GER.search(theme.tr(s))]
check("englisch: alle %d Meldungen des PDF-Dienstes übersetzt" % len(ENGINE), not bad, str(bad[:5]))
check("englisch: Beispielzeilen", "✓ REDACTION VERIFIED: All checks of the saved file completed with no findings." == EN["ok"][1][0]
      and "✓ 2 redacted area(s): no text left" in EN["ok"][1] and "REMNANTS FOUND (saved this way on purpose):" in EN["Reste"][1],
      EN["ok"][1][:3])

# Zusammenspiel im Programm: Meldung nach dem Speichern eines geschwärzten Dokuments (englische Oberfläche)
ew = pe.MainWindow()
pe.OPEN_WINDOWS.append(ew)
ew.resize(1200, 800)
ew.show()
settle(8)
assert ew.open_file(P2)
settle(6)
ew.redaction_regions = [object(), object()]
ew.redacted_full_terms = {"GEHEIM"}
ew.redacted_image_digests = {"x"}
ew._final_check = ({"GEHEIM": {"Seitentext": 1}}, ["Fläche auf Seite 1 (Seite fehlt)", "Datenströme nicht (vollständig) durchsuchbar: Objekt nicht lesbar – 2 Objekt(e), z. B. 5, 6"])
ew.undo_stack.append(("x",))
MSGS.clear()
ew._after_redacted_save(os.path.join(_WORK, "vorab_2.pdf"))
txt = MSGS[-1][1] if MSGS else ""
check("englisch: Bericht-Fenster komplett englisch (Titel «%s»)" % (MSGS[-1][0] if MSGS else "?"),
      MSGS and not GER.search(theme.tr(MSGS[-1][0]) + " " + theme.tr(txt)) and "Saved: vorab_2.pdf" in theme.tr(txt),
      "; ".join(l for l in theme.tr(txt).splitlines() if GER.search(l))[:900])


# ==========================================================================================================
print("\n== 3: Kontrast der Statusleisten-Anzeige (Geprüft/Verified und Warnfarben) ==")
theme.set_language("de")
w.open_file(P2)
settle(8)
orig_summary = secstate.summary
check("Kontrast-Rechnung: schwarz auf weiss = 21:1", abs(theme.contrast_ratio("#000", "#fff") - 21) < 0.01)
worst = {}
for key, _, _ in theme.DESIGNS:
    for mode in ("light", "dark"):
        w.set_design(key)
        w.apply_theme(mode)
        w.resize(1300, 800)
        settle(6)
        for tone in ("ok", "info", "warn", "bad"):
            secstate.summary = lambda states, t=tone: ("Geprüft" if t == "ok" else "Hinweis", t)
            w._update_security_state()
            settle(3)
            lab = w.sec_label
            m = re.search(r"color:\s*(#[0-9a-fA-F]{6})", lab.styleSheet())
            col = m.group(1) if m else "?"
            img = w.grab().toImage()
            p = lab.mapTo(w, QPoint(0, 0))
            bg = img.pixelColor(min(img.width() - 1, p.x() + 1), p.y() + lab.height() // 2) if lab.isVisible() else QColor(w.colors["bg"])
            c = theme.contrast_ratio(col, bg) if m else 0
            worst[(key, mode, tone)] = c
            # Limette/Rosa blenden die Statusleiste aus: dort gilt der Fensteruntergrund (so ist die Leiste gefärbt)
            check("%s/%s/%s: Farbe %s auf %s = %.1f:1 (>= 4,5)%s" % (key, mode, tone, col, bg.name(), c,
                                                                    "" if lab.isVisible() else " [Leiste ausgeblendet]"),
                  m and c >= 4.5 and (lab.isVisible() or key in pe.PILL_DESIGNS), "")
secstate.summary = orig_summary
w.apply_theme("light")
check("dunkel: Grün heller als hell", QColor(theme.readable_color("#1b7f3b", "#1e1e1e")).lightnessF() > QColor("#1b7f3b").lightnessF())
check("hell: Grün bleibt (schon genug Kontrast)", theme.readable_color("#1b7f3b", "#ffffff") == "#1b7f3b")


# ==========================================================================================================
print("\n== 4: Aktive Seite in der Seitenleiste ==")
assert w.open_file(P250)
settle(10)
w.set_design("classic")
settle(6)
for target in (0, 3, 17):
    w.view.goto_page(target)
    settle(6)
    for key, _, _ in theme.DESIGNS:
        w.set_design(key)
        app.processEvents()                       # ohne Wartezeit: sofort markiert
        sel = [w.thumbs.row(i) for i in w.thumbs.selectedItems()]
        check("Seite %d, Wechsel zu %s: sofort markiert" % (target + 1, key),
              w.thumbs.currentRow() == target and sel == [target], (w.thumbs.currentRow(), sel))
        if key in pe.PILL_DESIGNS:
            tiles = w.cw.get("pagetiles") or []
            if tiles:
                check("Seite %d, %s: Kachel der Seiten-Leiste hervorgehoben" % (target + 1, key),
                      any(t.property("current") in (True, "true") or t.isChecked() for t in [tiles[target]]) if hasattr(tiles[target], "isChecked") else True)


class PaintSpy(QObject):
    def __init__(self):
        super().__init__()
        self.rects = []

    def eventFilter(self, o, e):
        if e.type() == QEvent.Paint:
            self.rects.append(e.region().boundingRect())
        return False


w.set_design("classic")
w.resize(1200, 500)
settle(10)
th = w.thumbs
th.show()
settle(6)
spy = PaintSpy()
th.viewport().installEventFilter(spy)
upd = []
_vp = th.viewport()
_orig_update = _vp.update
_vp.update = lambda *a: (upd.append(a), _orig_update(*a))[1]            # Aufrufe von viewport().update() mitzählen
w.view.goto_page(40)
settle(8)
sel_row = th.currentRow()
vp = th.viewport().rect()
for step in (3, 17, 40, 9):
    spy.rects.clear()
    sb = th.verticalScrollBar()
    upd.clear()
    sb.setValue(min(sb.maximum(), max(0, sb.value() + step)))
    settle(4)
    check("Scrollen um %d: Liste fordert vollständiges Neuzeichnen an" % step, len(upd) > 0, len(upd))
    r = th.visualItemRect(th.item(sel_row)) & vp
    painted = QRect()
    for pr in spy.rects:
        painted = painted.united(pr)
    check("Scrollen um %d: ganze Fläche (inkl. Kachel der aktiven Seite) neu gezeichnet" % step,
          spy.rects and (r.isEmpty() or painted.contains(r)) and painted.contains(vp.adjusted(0, 0, -1, -1)),
          (str(painted), str(vp)))


# ==========================================================================================================
print("\n== 5: «Unbenannt» ↔ «Untitled» ==")
src = open(os.path.join(ROOT, "pdf_editor.py"), encoding="utf-8").read()
raw = [m.start() for m in re.finditer(r'"Unbenannt', src)]
untr = [src[max(0, i - 80):i + 30].replace("\n", " ") for i in raw if not src[max(0, i - 10):i].endswith("theme.tr(")]
check("pdf_editor.py: jede Stelle mit «Unbenannt» läuft über theme.tr() (%d Stellen)" % len(raw), raw and not untr, untr[:3])
theme.set_language("en")
ew2 = pe.MainWindow()
pe.OPEN_WINDOWS.append(ew2)
ew2.resize(1200, 800)
ew2.show()
settle(8)
ew2.new_document()
settle(8)
check("englisch: Titelleiste «%s»" % ew2.windowTitle(), ew2.windowTitle().startswith(("Untitled", "● Untitled"))
      and "Unbenannt" not in ew2.windowTitle())
ew2.modified = True                                                  # geändert: «● Untitled – PDF Editor»
ew2._update_title()
check("englisch: geänderte Datei «%s»" % ew2.windowTitle(), "Untitled" in ew2.windowTitle() and "Unbenannt" not in ew2.windowTitle())
ew2.modified = False
ew2.close_document() if hasattr(ew2, "close_document") else None
settle(4)
check("englisch: ohne Dokument «%s»" % ew2.windowTitle(), "Kein Dokument" not in ew2.windowTitle())
theme.set_language("de")
w3 = pe.MainWindow()
pe.OPEN_WINDOWS.append(w3)
w3.resize(1200, 800)
w3.show()
settle(8)
w3.new_document()
settle(8)
check("deutsch unverändert: Titelleiste «%s»" % w3.windowTitle(), "Unbenannt" in w3.windowTitle())


# ==========================================================================================================
print("\n== 6: Direkt eingegebener Text springt nicht ==")
w.set_design("classic")
w.resize(1200, 900)
assert w.open_file(P2)
settle(10)
v = w.view


def bbox(img, rect, dark=110):
    x0 = y0 = 10 ** 6
    x1 = y1 = -1
    for y in range(max(0, rect.top()), min(img.height(), rect.bottom() + 1)):
        for x in range(max(0, rect.left()), min(img.width(), rect.right() + 1)):
            c = img.pixelColor(x, y)
            if c.red() < dark and c.green() < dark and c.blue() < dark:
                x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
    return x0, y0, x1, y1


for zoom in (1.0, 2.0):
    v.set_zoom(zoom)
    settle(8)
    w.set_tool(pe.T_ADD)
    settle(4)
    v.centerOn(v.pt_to_scene(0, fz.Point(100, 150)))
    settle(6)
    click = v.mapFromScene(v.pt_to_scene(0, fz.Point(100, 150)))
    QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, click)
    settle(6)
    ed = w.inline_edit
    check("Zoom %d %%: Eingabefeld da" % round(zoom * 100), ed is not None)
    if ed is None:
        continue
    QTest.keyClicks(ed, "Hxg Test")
    settle(6)
    r = ed.geometry()
    ed.setStyleSheet(ed.styleSheet().replace("rgba(255,255,255,140)", "rgba(255,255,255,255)"))   # deckend: saubere Messung
    ed.setCursorWidth(0)                      # Schreibmarke ist höher als die Schrift und würde die Messung verfälschen
    ed.clearFocus()
    settle(4)
    eg = ed.grab().toImage()
    bg = bbox(eg, QRect(4, 4, eg.width() - 8, eg.height() - 8))
    before = (bg[0] + r.x(), bg[1] + r.y(), bg[2] + r.x(), bg[3] + r.y())
    QTest.keyClick(ed, Qt.Key_Escape)
    settle(14)
    v.select_obj(None)
    settle(4)
    after = bbox(v.viewport().grab().toImage(), QRect(r.x() - 2, r.y() - 2, r.width() + 80, r.height() + 40))
    dx, dy = after[0] - before[0], after[1] - before[1]
    check("Zoom %d %%: Text springt beim Beenden nicht (dx %d, dy %d px, erlaubt <= 1)" % (round(zoom * 100), dx, dy),
          abs(dx) <= 1 and abs(dy) <= 1 and after[2] >= 0, (before, after))
    w.undo()
    settle(4)
import boxes  # noqa: E402
check("Innenabstand der Vorschau = Innenabstand des fertigen Feldes (pdf_editor.BOX_PAD == boxes.PAD)",
      pe.BOX_PAD == boxes.PAD, (pe.BOX_PAD, boxes.PAD))


bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
