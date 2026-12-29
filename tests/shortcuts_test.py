# -*- coding: utf-8 -*-
"""
Tastenkürzel ändern: Standard wie bisher, setzen/entfernen, Konflikt, zurücksetzen, Neustart, beschädigte
Einstellungen, reservierte Tasten, Schweizer Tastatur, Tippen in Feldern, alle Oberflächen, nur mit der Tastatur.
Aufruf: python tests/shortcuts_test.py
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import theme  # noqa: E402
import keymap  # noqa: E402
import dialogs as dg  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox  # noqa: E402

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(62), info)

pe.MainWindow.CAP_TO_SCREEN = False
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
app = QApplication(sys.argv)
app.setStyle("Fusion")

# die Kürzel, wie sie vor dieser Änderung fest im Programm standen
TODAY = {"tool.view": "V", "tool.select": "A", "tool.edit": "T", "tool.add": "N", "tool.textbox": "X",
         "tool.formula": "Z", "tool.highlight": "M", "tool.underline": "U", "tool.strike": "D", "tool.note": "K",
         "tool.ink": "P", "tool.hlpen": "H", "tool.rect": "R", "tool.ellipse": "O", "tool.line": "L",
         "tool.arrow": "W", "tool.image": "B", "tool.sign": "S", "tool.stamp": "G", "tool.redact_text": "J",
         "tool.redact": "Q", "tool.form": "F", "tool.erase": "E", "file.new": "Ctrl+N", "file.open": "Ctrl+O",
         "file.open_new": "Ctrl+Shift+O", "file.save": "Ctrl+S", "file.save_as": "Ctrl+Shift+S",
         "file.print": "Ctrl+P", "file.quit": "Ctrl+Q", "edit.undo": "Ctrl+Z", "edit.redo": "Ctrl+Y",
         "edit.copy": "Ctrl+C", "edit.paste": "Ctrl+V", "edit.delete": "Del", "edit.find": "Ctrl+F",
         "edit.find_next": "F3", "edit.find_prev": "Shift+F3", "obj.front": "Ctrl+Home", "obj.forward": "Ctrl+PgUp",
         "obj.backward": "Ctrl+PgDown", "obj.back": "Ctrl+End", "redact.apply": "Ctrl+Shift+Q",
         "view.zoom_in": "Ctrl++", "view.zoom_out": "Ctrl+-", "view.fit_width": "Ctrl+0", "view.fit_page": "Ctrl+9",
         "view.actual": "Ctrl+1", "view.sidebar": "F4", "page.blank_after": "Ctrl+Shift+N",
         "page.insert_pdf": "Ctrl+Shift+I", "page.append_pdf": "Ctrl+Shift+A", "page.up": "Ctrl+Shift+Up",
         "page.down": "Ctrl+Shift+Down", "page.rotate_left": "Ctrl+L", "page.rotate_right": "Ctrl+R",
         "page.duplicate": "Ctrl+Shift+D", "bookmark.add": "Ctrl+B", "app.settings": "Ctrl+,",
         "app.command": "Ctrl+K"}

d = fz.open()
for i in range(3):
    d.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
path = os.path.join(_WORK, "keys_in.pdf")
d.save(path)

w = pe.MainWindow()
w.resize(1400, 900)
w.show()
assert w.open_file(path)
w.activateWindow()
QTest.qWait(300)


def shortcut(win, cid):
    return win.commands[cid].shortcut().toString()


def press(win, key, mods=Qt.NoModifier):
    win.activateWindow()
    QApplication.setActiveWindow(win)          # offscreen kehrt die Aktivierung nach einem 2. Fenster nicht zurück
    win.view.setFocus()
    QTest.keyClick(win.view, key, mods)
    QTest.qWait(30)


def defaults():
    w.set_shortcuts(dict(keymap.DEFAULTS))
    w.choose_tool(pe.T_VIEW)


print("\n== Standard ==")
check("Jeder Befehl der Liste hat eine Aktion", sorted(w.commands) == sorted(keymap.IDS),
      sorted(set(keymap.IDS) ^ set(w.commands)))
wrong = [(c, shortcut(w, c), TODAY.get(c, "")) for c in keymap.IDS if shortcut(w, c) != TODAY.get(c, "")]
check("Standardkürzel genau wie bisher", not wrong, wrong[:6])
check("IDs eindeutig, Standardkürzel eindeutig", len(set(keymap.IDS)) == len(keymap.IDS)
      and len([s for s in keymap.DEFAULTS.values() if s]) == len({s for s in keymap.DEFAULTS.values() if s}))
check("Werkzeuge in der Liste passen zu TOOLS",
      all(keymap.LABELS[pe.TOOL_IDS[t[0]]] == t[1] and keymap.DEFAULTS[pe.TOOL_IDS[t[0]]] == t[3] for t in pe.TOOLS))
check("Ohne Änderung wird nichts gespeichert", not w.settings.contains("shortcuts"))

print("\n== Fenster: erfassen ==")
dl = dg.ShortcutsDialog(w)
dl.show()
dl.activateWindow()
QTest.qWait(100)
answers = []
asked = []
dl.ask = lambda q, yes: (asked.append(q), answers.pop(0))[1]
table = dl.table


def cell(cid):
    return table.item(dl.row_of(cid), 1).text()


def capture(cid, key, mods=Qt.NoModifier):
    dl.start_capture(dl.row_of(cid))
    QTest.keyClick(table, key, mods)
    QTest.qWait(20)


rows = [table.item(i, 2).text() for i in range(table.rowCount())]
check("Pro Befehl eine Zeile, feste Zeilen dazu", table.rowCount() == len(keymap.COMMANDS) + len(keymap.FIXED))
check("Keine zusammengefassten Kürzel bei Befehlen",
      not any(" / " in table.item(i, 1).text() for i in range(table.rowCount()) if dl.command_at(i)))
check("Befehle ohne Kürzel: «nicht belegt»", cell("file.compress") == "nicht belegt")
fixed = [i for i in range(table.rowCount()) if dl.command_at(i) is None]
check("Feste Zeilen nicht anklickbar", all(table.item(i, 1).flags() == Qt.NoItemFlags for i in fixed))
table.cellClicked.emit(dl.row_of("file.save"), 1)
check("Klick auf die Taste: «Tasten drücken…»", dl.capture == "file.save" and cell("file.save") == "Tasten drücken…")
for k in (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt):
    QTest.keyClick(table, k)
check("Strg, Shift, Alt allein zählen nicht", dl.capture == "file.save")
QTest.keyClick(table, Qt.Key_Escape)
check("Esc bricht ab, Fenster bleibt offen", dl.capture is None and dl.isVisible() and cell("file.save") == "Strg+S")
dl.filter.setText("")
table.setCurrentCell(dl.row_of("file.save"), 2)
table.setFocus()
QTest.keyClick(table, Qt.Key_Return)
check("Enter auf der Zeile startet die Aufnahme", dl.capture == "file.save")
QTest.keyClick(table, Qt.Key_U, Qt.ControlModifier)
check("Neue Kombination übernommen", keymap.current("file.save") == "Ctrl+U" and cell("file.save") == "Strg+U"
      and shortcut(w, "file.save") == "Ctrl+U", shortcut(w, "file.save"))
it = table.item(dl.row_of("file.save"), 1)
check("Geändert: Akzentfarbe und Standard im Tooltip", it.background().color().name() == w.colors["accent"]
      and "Strg+S" in it.toolTip(), it.toolTip())
check("Gespeichert nur die Abweichung", json.loads(w.settings.value("shortcuts")) == {"file.save": "Ctrl+U"})
check("Menü-Tooltip nachgeführt", "U" in w.a_save.toolTip() and "+S)" not in w.a_save.toolTip(), w.a_save.toolTip())
capture("file.save", Qt.Key_Backspace)
check("Rücktaste entfernt das Kürzel", keymap.current("file.save") == "" and cell("file.save") == "nicht belegt"
      and shortcut(w, "file.save") == "")

print("\n== Konflikt und Zurücksetzen ==")
defaults(); dl.refresh()
answers[:] = [False]; del asked[:]
capture("file.compress", Qt.Key_S, Qt.ControlModifier)
check("Vergeben: Frage nennt den Befehl", asked == ["Strg+S gehört schon zu «Speichern»."], asked)
check("Abgelehnt: alles bleibt", keymap.current("file.compress") == "" and keymap.current("file.save") == "Ctrl+S")
answers[:] = [True]
capture("file.compress", Qt.Key_S, Qt.ControlModifier)
check("Übernommen: nur ein Befehl hat das Kürzel", keymap.current("file.compress") == "Ctrl+S"
      and keymap.current("file.save") == "" and shortcut(w, "file.save") == "")
answers[:] = [True]; del asked[:]
dl.reset_one("file.save")
check("Einzeln zurücksetzen fragt, wenn vergeben", len(asked) == 1 and keymap.current("file.save") == "Ctrl+S"
      and keymap.current("file.compress") == "")
capture("tool.view", Qt.Key_Y)
dl.reset_one("tool.view")
check("Einzeln zurücksetzen", keymap.current("tool.view") == "V")
capture("tool.view", Qt.Key_Y)
answers[:] = [False]
dl.reset_all()
check("Alle zurücksetzen: Nein ändert nichts", keymap.current("tool.view") == "Y")
answers[:] = [True]
dl.reset_all()
check("Alle zurücksetzen: genau die bisherigen Kürzel",
      {c: keymap.current(c) for c in keymap.IDS} == keymap.DEFAULTS and not w.settings.contains("shortcuts"))

print("\n== Abgelehnte Tasten ==")
for name, key, mods in (("Enter", Qt.Key_Return, Qt.NoModifier), ("Tab", Qt.Key_Tab, Qt.NoModifier),
                        ("Leertaste", Qt.Key_Space, Qt.NoModifier), ("Alt+F4", Qt.Key_F4, Qt.AltModifier),
                        ("Alt+D (Menü Datei)", Qt.Key_D, Qt.AltModifier),
                        ("AltGr+2", Qt.Key_At, Qt.ControlModifier | Qt.AltModifier),
                        ("Pfeiltaste", Qt.Key_Left, Qt.NoModifier)):
    capture("file.compress", key, mods)
    check("Abgelehnt mit Meldung: %s" % name, keymap.current("file.compress") == "" and dl.message.text()
          and dl.capture == "file.compress", dl.message.text()[:60])
    dl.stop_capture()

print("\n== Schweizer Tastatur ==")
for name, key, mods, want in (("Strg+Plus", Qt.Key_Plus, Qt.ControlModifier | Qt.ShiftModifier, "Ctrl++"),
                              ("Strg+Komma", Qt.Key_Comma, Qt.ControlModifier, "Ctrl+,"),
                              ("Shift+7 = /", Qt.Key_Slash, Qt.ShiftModifier, "/"),
                              ("Umlaut Ä", Qt.Key_Adiaeresis, Qt.NoModifier, "Ä")):
    defaults(); dl.refresh()
    answers[:] = [True]
    capture("tool.hlpen", key, mods)
    got = keymap.current("tool.hlpen")
    # Nachgestellte Tasten kennen die Windows-Belegung nicht: bei Sonderzeichen ohne Shift druecken (echt: am Geraet)
    press(w, key, mods ^ Qt.ShiftModifier if name in ("Strg+Plus", "Shift+7 = /") else mods)
    check("%s erfasst und wirkt" % name, got == want and w.view.tool == pe.T_HLPEN, (got, w.view.tool))
defaults(); dl.refresh()
asked = []
dl.ask = lambda question, yes: asked.append(question) or False
capture("tool.hlpen", Qt.Key_Plus, Qt.ControlModifier | Qt.ShiftModifier)     # dieselben Tasten wie «Vergrössern»
check("Schweizer Strg+Plus: Nachfrage wegen «Vergrössern», Ablehnen ändert nichts",
      len(asked) == 1 and keymap.current("tool.hlpen") == keymap.DEFAULTS["tool.hlpen"]
      and keymap.current("view.zoom_in") == "Ctrl++", (asked, keymap.current("tool.hlpen")))
del dl.ask
defaults()
dl.close()

print("\n== Wirkung ==")
press(w, Qt.Key_U)
check("Standard U: Unterstreichen", w.view.tool == pe.T_UNDERLINE)
m = dict(keymap.DEFAULTS, **{"tool.underline": "Y"})
w.set_shortcuts(m); w.choose_tool(pe.T_VIEW)
press(w, Qt.Key_U)
check("Altes Kürzel wirkt nicht mehr", w.view.tool == pe.T_VIEW)
press(w, Qt.Key_Y)
check("Neues Kürzel wirkt", w.view.tool == pe.T_UNDERLINE)
m = dict(keymap.DEFAULTS, **{"file.compress": "Ctrl+Alt+K"})
check("Strg+Alt auch aus Einstellungen nicht", keymap.effective(m)["file.compress"] == "")
w.set_shortcuts(dict(keymap.DEFAULTS, **{"file.save": "Ctrl+U"}))
w.statusBar().showMessage("Neues Dokument (A4). Speichern mit Strg+S.")
check("Hinweistext nennt das neue Kürzel", "Strg+U" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
check("Fett im Textfeld bleibt Strg+B", keymap.fix("Strg+B/I = fett/kursiv") == "Strg+B/I = fett/kursiv")
w.set_shortcuts(dict(keymap.DEFAULTS, **{"app.command": "Ctrl+J"}))
check("Befehlsfeld zeigt das neue Kürzel", w.cmd_field.hint.text() == "Strg+J", w.cmd_field.hint.text())

print("\n== Stempel ==")
import theme
from dialogs import STAMPS
ids = [c for c in keymap.IDS if c.startswith("stamp.")]
check("Jeder fertige Stempel hat eine eigene Zeile", [keymap.LABELS[c] for c in ids] == ["Stempel: " + t for t, _ in STAMPS],
      ids[:3])
check("Stempel: ab Werk nicht belegt", ids and not any(keymap.DEFAULTS[c] for c in ids))
seen, orig_png = [], pe.make_stamp_png
pe.make_stamp_png = lambda text, *a: seen.append(text) or orig_png(text, *a)
w.set_shortcuts(dict(keymap.DEFAULTS, **{"stamp.paid": "Y"}))
w.choose_tool(pe.T_VIEW)
press(w, Qt.Key_Y)
check("Eigenes Kürzel wählt genau diesen Stempel", seen == ["BEZAHLT"] and w.view.tool == pe.T_STAMP, seen)
theme.set_language("en")
seen.clear()
w.commands.get("stamp.approved") and w.commands["stamp.approved"].trigger()
check("Englisch: Stempel aus Menü/Kürzel ist englisch", seen == ["APPROVED"], seen)
theme.set_language("de")
pe.make_stamp_png = orig_png
w.set_shortcuts(dict(keymap.DEFAULTS))

print("\n== «&» im Menü ==")
shown = w.tool_actions[pe.T_SELECT].text()
check("Menü zeigt «& kopieren» (nicht «_kopieren»)", "&& kopieren" in shown, shown)
names = [n for n, a in w.palette_popup()._collect() if a is w.tool_actions[pe.T_SELECT]]
check("Befehlssuche zeigt «& kopieren»", names and names[0].endswith("Text auswählen & kopieren"), names)
check("Englisch dafür übersetzt", theme.EN.get(shown) == "Select && copy text", shown)

print("\n== Beim Tippen ==")
defaults()
w.search_edit.setFocus()
field = QLineEdit(w); field.show(); field.setFocus()
QTest.keyClick(field, Qt.Key_U)
check("Buchstabe im Feld schaltet kein Werkzeug", field.text() == "u" and w.view.tool == pe.T_VIEW, field.text())
field.setParent(None)

print("\n== Zweites Fenster und Neustart ==")
w2 = pe.MainWindow(); w2.show(); QTest.qWait(150)
w.set_shortcuts(dict(keymap.DEFAULTS, **{"tool.underline": "Y"}))
check("Gilt sofort im zweiten Fenster", shortcut(w2, "tool.underline") == "Y")
w2.close()
w3 = pe.MainWindow(); w3.show(); QTest.qWait(150)
check("Neustart: Kürzel bleibt", shortcut(w3, "tool.underline") == "Y")
w3.close()
for name, raw, want in (("kein JSON", "{kaputt", {}), ("Liste statt Objekt", "[1,2]", {}),
                        ("unbekannt, ungültig, falscher Typ", json.dumps({"x.y": "Ctrl+U", "tool.view": "Quatsch+Q+",
                                                                          "tool.edit": 7}), {}),
                        ("zweimal dasselbe", json.dumps({"tool.view": "Y", "tool.edit": "Y"}), {}),
                        ("belegt schon ein Standard", json.dumps({"tool.view": "Ctrl+S"}), {}),
                        ("gültiger Rest bleibt", json.dumps({"tool.view": "Y", "bad": 1}), {"tool.view": "Y"})):
    w.settings.setValue("shortcuts", raw)
    got = keymap.load(w.settings)
    check("Beschädigte Einstellungen: %s" % name, got == dict(keymap.DEFAULTS, **want),
          [(k, v) for k, v in got.items() if v != keymap.DEFAULTS[k]])
defaults()

print("\n== Alle Oberflächen ==")
for design in theme.DESIGN_KEYS:
    for mode in ("light", "dark"):
        w.set_design(design); w.apply_theme(mode); w.resize(1100, 700); QTest.qWait(200)
        w.set_shortcuts(dict(keymap.DEFAULTS, **{"tool.underline": "Y"}))
        w.choose_tool(pe.T_VIEW)
        press(w, Qt.Key_Y)
        ok = w.view.tool == pe.T_UNDERLINE
        dl = dg.ShortcutsDialog(w)
        dl.show(); QTest.qWait(60)
        ok2 = dl.isVisible() and dl.table.item(dl.row_of("tool.underline"), 1).background().color().name() == w.colors["accent"]
        dl.close()
        check("%s/%s: Kürzel wirkt, Fenster zeigt es" % (design, mode), ok and ok2, (ok, ok2))
w.set_design("palette"); QTest.qWait(200)
badges = {b._a.text().replace("&&", "&"): b._key for b in w.findChildren(pe.ActionButton) if b._key is not None and b.isVisible()}
w.set_shortcuts(dict(keymap.DEFAULTS, **{"tool.view": "Y", "tool.select": "Ctrl+U"}))
keys = {b._a.text().replace("&&", "&"): b._key for b in w.findChildren(pe.ActionButton) if b._key is not None and b.isVisible()}
check("Kompakt: Buchstabe nachgeführt, lange Kürzel nur im Tooltip",
      keys.get("Lesen / Verschieben") == "Y" and keys.get("Text auswählen & kopieren") == "", (badges, keys))
defaults()
w.set_design("classic"); w.apply_theme("light")

print("\n== Nur mit der Tastatur, kleines Fenster, Schrift 16 pt ==")
app.setFont(QFont(app.font().family(), 16))
w.resize(900, 600); QTest.qWait(200)
dl = dg.ShortcutsDialog(w)
dl.show(); dl.activateWindow(); QTest.qWait(150)
dl.filter.setText("formel")
QTest.keyClick(dl.filter, Qt.Key_Return)
check("Enter in der Suche schliesst das Fenster nicht", dl.isVisible())
dl.filter.setFocus()
for _ in range(3):
    QTest.keyClick(QApplication.focusWidget() or dl, Qt.Key_Tab)
    if dl.table.hasFocus():
        break
check("Mit Tab in die Tabelle", dl.table.hasFocus())
dl.table.setCurrentCell(dl.row_of("tool.formula"), 0)
QTest.keyClick(dl.table, Qt.Key_Return)
QTest.keyClick(dl.table, Qt.Key_Y)
check("Kürzel nur mit Tastatur geändert", keymap.current("tool.formula") == "Y")
QTest.keyClick(dl.table, Qt.Key_Tab)
check("Tab verlässt die Tabelle", not dl.table.hasFocus())
check("Knöpfe im Fenster sichtbar", dl.reset_button.isVisible()
      and dl.reset_button.geometry().bottom() <= dl.height(), (dl.width(), dl.height()))
dl.close()
sd = dg.SettingsDialog(w, theme.DESIGNS, w.design, w.theme_mode, "de")
opened = []
w.show_shortcuts = lambda: opened.append(1)
sd.keys_button.click()
check("Einstellungen: Knopf «Tastenkürzel…»", opened == [1])
defaults()
w.modified = False
w.close()

bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
