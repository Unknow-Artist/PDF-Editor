# -*- coding: utf-8 -*-
"""
Englische Oberfläche, vollständig: (1) jeder deutsche Text im Programmcode muss eine Übersetzung haben, auch Meldungen
des PDF-Dienstes, die nur im Fehlerfall erscheinen; (2) zusammengesetzte Texte zur Laufzeit: Warnbalken der geschützten
Ansicht, Kommentarliste, alle eigenen Fenster und Meldungen. Aufruf: python tests/english_texts_test.py
"""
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

import ast  # noqa: E402
from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QDialog, QListWidget, QTableWidget, QInputDialog, QFileDialog  # noqa: E402

pe.MainWindow.CAP_TO_SCREEN = False
theme.set_language("en")
# deutsche Wörter (Stämme), die im Englischen nicht vorkommen; Umlaute und ß zählen immer
WORDS = ("Datei|Seite|Seiten|Lesezeichen|Kommentar|Werkzeug|Speicher|Öffnen|Drucken|Hinweis|Linien|Stärke|Farbe|Markier|"
         "Notiz|Freihand|Formen|Schwärz|Radierer|Einfüg|Bearbeit|Auswahl|Formel|Textfeld|geprüft|gespeichert|geändert|"
         "Aktiv|keine|Breite|Rechteck|Zeichnen|Kein|Dokument|Unbenannt|Suchen|Befehl|Treffer|Eigenschaft|Lesen|Ziehen|"
         "Klick|ziehen|auswählen|Doppelklick|löschen|Wiederholen|Rückgängig|Ansicht|Hilfe|Bild|Unterschrift|Stempel|"
         "Schutz|Passwort|Bereinigen|Anwenden|Weitere|Vorherige|Nächste|Leere|anhängen|Wasserzeichen|Seitenzahl|"
         "Zurück|Weiter|Abbrechen|Deckkraft|Rand|automatisch|unendlich|Endekennung|erwartet|fehlerhaft|Unbekannt|Zahl|"
         "speichern|fortfahren|metadaten|lesezeichen|anmerkungen|formularfelder|anhänge|Fehler|Warnung|Wirklich|Zoom aus|vergrössern|verkleinern|Ebene|Wörter|und|oder|nicht|"
         "für|mit|der|die|das|auf|von|nach")
# kurze Wörter nur als ganze Wörter (sonst zählt «undo»/«under» als «und»)
SHORT = ("und", "oder", "nicht", "für", "mit", "der", "die", "das", "auf", "von", "nach")
GER = re.compile(r"[äöüÄÖÜß]|\b(%s)\w*|\b(%s)\b" % ("|".join(x for x in WORDS.split("|") if x not in SHORT), "|".join(SHORT)))
OK_TEXT = re.compile(r"^(fuenf|en_in)")                   # Dateiname der Testkopie



ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Nicht dabei: Entwickler-Werkzeuge (update_check, Bauskripte), Selbsttests beim Bauen (limits), intern abgefangene
# Meldungen (titlebar). Darunter: Suchmuster, LaTeX-Befehle und das englische Wort «hat», keine sichtbaren Texte.
FILES = ("pdf_editor.py", "dialogs.py", "protectedview.py", "client.py", "security.py", "formula.py", "clipimg.py",
         "secstate.py", "service.py", "engine.py", "boxes.py", "textblocks.py", "textengine.py", "pdfstreams.py",
         "formats.py", "fonts.py", "ipc.py", "protocol.py", "keymap.py")
# «Bildinhalte», «Bildobjekt»: Suchwörter in den deutschen Rohmeldungen (secstate), nie angezeigt
NOT_TEXT = {"hat", "dienst", "Bildinhalte", "Bildobjekt", "(werden nicht ausgeführt): ", "\\hat{x}", " «.*?»| \\(Seite \\d+\\)", "(?![0-9A-Za-zÀ-ÖØ-öø-ÿ])", "(?<![0-9A-Za-zÀ-ÖØ-öø-ÿ])"}


def literals(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    skip = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip:
            yield n.lineno, n.value


print("\n== Alle Texte im Programmcode ==")
for f in FILES:
    left = []
    for line, s in literals(os.path.join(ROOT, f)):
        t = re.sub(r"%[sr]", "X", re.sub(r"%[-0-9.]*[dif]", "3", s)).replace("%%", "%")
        if s not in NOT_TEXT and GER.search(t) and GER.search(theme.tr(t)):
            left.append("%d: %s" % (line, s[:60]))
    check("%s: alle deutschen Texte haben eine Übersetzung" % f, not left, "; ".join(left)[:900])

app = QApplication(sys.argv)
app.setStyle("Fusion")
theme.install_language_hooks(app)
SEEN = []                                  # (Ort, deutscher Rest)


def texts(root):
    out = []
    for x in root.findChildren(QWidget) + [root]:
        for fn in ("text", "toolTip", "title", "placeholderText", "windowTitle", "toPlainText"):
            f = getattr(x, fn, None)
            if callable(f) and not (fn == "toPlainText"):
                try:
                    out.append(f())
                except Exception:
                    pass
        if isinstance(x, QAbstractSpinBox):
            out += [x.text(), x.specialValueText()]
        if isinstance(x, QComboBox):
            out += [x.itemText(i) for i in range(x.count())]
        if isinstance(x, QListWidget):
            out += [x.item(i).text() for i in range(x.count())]
        if isinstance(x, QTableWidget):
            out += [x.item(r, c).text() for r in range(x.rowCount()) for c in range(x.columnCount()) if x.item(r, c)]
    return [v for v in out if isinstance(v, str) and v]


def german_in(values):
    return sorted({v[:80] for v in values if GER.search(v) and not v.startswith("en_texts")})


def fake_exec(self):
    self.show()
    QTest.qWait(30)
    SEEN.append((type(self).__name__, german_in(texts(self))))
    self.hide()
    return 0


def fake_box(*a, **k):
    SEEN.append(("Meldung", german_in([theme.tr(v) for v in a[1:] if isinstance(v, str)])))
    return QMessageBox.No


QDialog.exec = fake_exec
for name in ("information", "warning", "question", "critical", "about"):
    setattr(QMessageBox, name, staticmethod(fake_box))
QInputDialog.getText = staticmethod(lambda parent, title, label, *a, **k: (
    SEEN.append(("Eingabe", german_in([theme.tr(title), theme.tr(label)]))), ("", False))[1])
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([], ""))

d = fz.open()
for i in range(3):
    p = d.new_page()
    p.insert_text((72, 100), "Page %d testword" % (i + 1), fontsize=14)
    p.add_text_annot((300, 80), "my own words")
    p.add_highlight_annot(fz.Rect(70, 85, 140, 105))
path = os.path.join(_WORK, "en_texts.pdf")
d.save(path)

print("\n== Zur Laufzeit zusammengesetzte Texte ==")
w = pe.MainWindow()
w.resize(1389, 800)
w.show()
QTest.qWait(300)
assert w.open_file(path)
QTest.qWait(400)
w.protected = ["Datei stammt aus dem Internet oder einer nicht vertrauenswürdigen Quelle (Windows-Markierung)",
               "Datei liegt auf einem Netzwerkpfad",
               "Aktive Inhalte erkannt (werden nicht ausgeführt): JavaScript, Formular-Übermittlung"]
w._update_protect_banner()
QTest.qWait(100)
text = w.protect_label.text()
check("Warnbalken der geschützten Ansicht ganz englisch", "PROTECTED VIEW" in text and not GER.search(text), text[:300])
for reason in ("Einstellung «Alle PDFs in geschützter Ansicht öffnen»",
               "Datei liegt in einem Ordner für temporäre Dateien oder E-Mail-Anhänge",
               "Datei liegt im Download-Ordner (Herkunft unbekannt)"):
    check("Grund übersetzt: %s" % reason[:40], not GER.search(pe._tr_reason(reason)), pe._tr_reason(reason))
w.protection_blocks()
w.enable_editing()
w._comments_dirty = True
w.refresh_comments()
items = [w.comments.item(i).text() for i in range(w.comments.count())]
check("Kommentarliste englisch, eigener Text bleibt", items and not german_in(items) and
      any("my own words" in t for t in items), items[:3])

print("\n== Fenster und Meldungen ==")
for name in ("about", "show_shortcuts", "privacy_dialog", "open_settings", "sanitize_dialog", "protect_dialog",
             "prepare_signature", "add_bookmark", "insert_formula", "add_watermark", "add_page_numbers"):
    fn = getattr(w, name, None)
    if fn is None:
        continue
    SEEN.clear()
    fn()
    QTest.qWait(50)
    left = [x for _, vals in SEEN for x in vals]
    check("%s: englisch" % name, not left, "; ".join(left)[:900])
w.modified = False
w.close()
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
