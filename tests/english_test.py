# -*- coding: utf-8 -*-
"""Englische Oberfläche: in allen sieben Oberflächen (ohne Dokument, mit Dokument, geändert/gespeichert, jedes Werkzeug
aktiv) darf kein deutsches Wort mehr stehen – in Beschriftungen, Tooltips, Menüs, Statusleiste und Seitenleisten.
Offscreen, Testkopie eines PDFs."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import theme  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget, QLabel  # noqa: E402
from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(62), info)

pe.MainWindow.CAP_TO_SCREEN = False
theme.set_language("en")
app = QApplication(sys.argv)
app.setStyle("Fusion")
theme.install_language_hooks(app)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
d = fz.open()
for i in range(4):
    d.new_page().insert_text((72, 100), "Page %d testword" % (i + 1), fontsize=14)
d.save("en_in.pdf")                                      # Testkopie

# deutsche Wörter (Stämme), die im Englischen nicht vorkommen; Umlaute und ß zählen immer
WORDS = ("Datei|Seite|Seiten|Lesezeichen|Kommentar|Werkzeug|Speicher|Öffnen|Drucken|Hinweis|Linien|Stärke|Farbe|Markier|"
         "Notiz|Freihand|Formen|Schwärz|Radierer|Einfüg|Bearbeit|Auswahl|Formel|Textfeld|geprüft|gespeichert|geändert|"
         "Aktiv|keine|Breite|Rechteck|Zeichnen|Kein|Dokument|Unbenannt|Suchen|Befehl|Treffer|Eigenschaft|Lesen|Ziehen|"
         "Klick|ziehen|auswählen|Doppelklick|löschen|Wiederholen|Rückgängig|Ansicht|Hilfe|Bild|Unterschrift|Stempel|"
         "Schutz|Passwort|Bereinigen|Anwenden|Weitere|Vorherige|Nächste|Leere|anhängen|Wasserzeichen|Seitenzahl|"
         "Zurück|Weiter|Abbrechen|Fehler|Warnung|Wirklich|Zoom aus|vergrössern|verkleinern|Ebene|Wörter|und|oder|nicht|"
         "für|mit|der|die|das|auf|von|nach")
GER = re.compile(r"[äöüÄÖÜß]|\b(%s)\w*" % WORDS)
OK_TEXT = re.compile(r"^(fuenf|en_in)")                   # Dateiname der Testkopie


def german(root, only=None):
    found = set()
    for x in (only if only is not None else root.findChildren(QWidget) + [root]):
        for fn in ("text", "toolTip", "title", "placeholderText", "windowTitle"):
            f = getattr(x, fn, None)
            if callable(f):
                try:
                    v = f()
                except Exception:
                    continue
                if isinstance(v, str) and v and not OK_TEXT.match(v) and GER.search(v):
                    found.add("%s: %s" % (type(x).__name__, v))
    for a in (root.findChildren(QAction) if only is None else []):
        for v in (a.text(), a.toolTip()):
            if v and GER.search(v):
                found.add("Aktion: %s" % v)
    sb = root.statusBar().currentMessage()
    if sb and GER.search(sb):
        found.add("Statusleiste: %s" % sb)
    return found


w = pe.MainWindow(); w.resize(1389, 800); w.show(); QTest.qWait(300)
for key, _, _ in theme.DESIGNS:
    w.set_design(key); w.resize(1389, 800); QTest.qWait(250)
    left = german(w)
    check("en/%s: ohne Dokument keine deutschen Wörter" % key, not left, "; ".join(sorted(left))[:1500])
assert w.open_file(os.path.join(_WORK, "en_in.pdf")); QTest.qWait(400)
for key, _, _ in theme.DESIGNS:
    w.set_design(key); w.resize(1389, 800); QTest.qWait(250)
    for state in ("gespeichert", "geändert"):
        w.modified = state == "geändert"
        w._chrome_refresh()
        QTest.qWait(50)
        left = german(w)
        check("en/%s: mit Dokument (%s) keine deutschen Wörter" % (key, state), not left, "; ".join(sorted(left))[:1500])
    tools = sorted({x for m in w.PILL_MODES for x in m[1]} | {pe.T_ERASE, pe.T_NOTE})     # ohne Werkzeuge, die einen Dateidialog öffnen
    bad = set()
    for t in tools:
        w.choose_tool(t); QTest.qWait(10)
        part = [w.statusBar(), w.props_host] + [x for x in w.cw.values() if isinstance(x, QWidget)]
        part = part + [c for x in part for c in x.findChildren(QWidget)]
        bad |= german(w, part)
    check("en/%s: jedes Werkzeug aktiv: keine deutschen Wörter" % key, not bad, "; ".join(sorted(bad))[:1500])
    w.choose_tool(pe.T_VIEW)
# alle Werkzeugnamen und -hinweise (auch die, die einen Dateidialog öffnen würden)
names = [x[1] for x in pe.TOOLS] + list(pe.TOOL_HINTS.values()) + ["Aktiv: " + x[1] for x in pe.TOOLS]
left = sorted({theme.tr(n) for n in names if GER.search(theme.tr(n))})
check("en: alle Werkzeugnamen und Hinweise übersetzt", not left, "; ".join(left)[:1500])
# die vom Auftrag genannten Texte
tr = theme.tr
for de, en in (("Geprüft", "Verified"), ("gespeichert", "saved"), ("geändert", "modified"), ("Radierer", "Eraser"),
               ("Aktiv: Lesen", "Active: Read"), ("(keine)", "(none)"), ("Markierungen weg", "Remove marks")):
    check("en: «%s» -> «%s»" % (de, en), tr(de).lower().startswith(en.lower()), tr(de))
w.modified = False
w.close()
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
