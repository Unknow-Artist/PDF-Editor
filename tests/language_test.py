# -*- coding: utf-8 -*-
"""Sprach-Test (offscreen): Deutsch bleibt unverändert; Englisch übersetzt Menüs, Leisten, Hinweise und Dialoge
in allen Oberflächen-Designs, ohne dass Dokumentinhalte oder Funktionen verändert werden.
Aufruf: python tests/language_test.py"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import theme  # noqa: E402

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(52), info)

# Deutsch: tr() verändert nichts
check("de: tr ist die Identität", theme.tr("Seite 3 von 12") == "Seite 3 von 12")
theme.set_language("en")
check("en: feste Texte", theme.tr("Speichern unter…") == "Save as…")
check("en: Platzhalter %d", theme.tr("Seite 3 von 12") == "Page 3 of 12")
check("en: Platzhalter %s und Zeilen", theme.tr("Gespeichert: a.pdf\n\nVorher: 2.0 MB").startswith("Saved: a.pdf"))
check("en: Kurzbefehl-Anhang bleibt", theme.tr("Speichern unter… (Strg+Shift+S)") == "Save as… (Ctrl+Shift+S)")
check("en: unbekannter Text bleibt", theme.tr("Mein Dokument.pdf") == "Mein Dokument.pdf")
check("en: Tastennamen", theme.tr("Strg+Z / Strg+Y") == "Ctrl+Z / Ctrl+Y")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402
from PySide6.QtGui import QAction  # noqa: E402
app = QApplication(sys.argv)
app.setStyle("Fusion")
theme.install_language_hooks(app)
import pdf_editor as pe  # noqa: E402
import dialogs as dl  # noqa: E402
w = pe.MainWindow()
w.resize(1400, 800)
w.show(); app.processEvents()
GER = re.compile(r"[äöüÄÖÜß]|\b(und|der|die|das|nicht|Datei|Seite|Seiten|Ansicht|Suchen|Einfügen|Bearbeiten|Hilfe|"
                 r"Werkzeuge|Speichern|Öffnen|Hinzufügen|Löschen|Farbe|Schrift|mit|für|auf)\b")

def german_left(root):
    found = set()
    for x in root.findChildren(QWidget) + [root]:
        for fn in ("text", "toolTip", "title", "placeholderText"):
            f = getattr(x, fn, None)
            if callable(f):
                try:
                    v = f()
                except Exception:
                    continue
                if isinstance(v, str) and GER.search(v):
                    found.add(v)
    for a in root.findChildren(QAction):
        for v in (a.text(), a.toolTip()):
            if GER.search(v) and "GEPRÜFT" not in v:
                found.add(v)
    return found

for key, _, _ in theme.DESIGNS:
    w.set_design(key); app.processEvents()
    left = german_left(w)
    check("en: %s ohne deutsche Reste" % key, not left, "; ".join(sorted(left))[:100])
check("en: Menü Datei -> File", any(a.text().replace("&", "") == "File" for a in w.menuBar().actions()))
w.settings.setValue("language", "en")
d = dl.SettingsDialog(w, pe.DESIGNS, "classic", "system", "en")
check("en: Einstellungs-Dialog hat Sprachwahl", d.lang_box.currentData() == "en" and d.lang_box.count() == 2)
d.show(); app.processEvents()
check("en: Einstellungs-Dialog ohne deutsche Reste", not german_left(d), "; ".join(sorted(german_left(d)))[:100])
d.close()
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
