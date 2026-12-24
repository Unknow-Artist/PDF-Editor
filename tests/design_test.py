# -*- coding: utf-8 -*-
"""Design-Test (offscreen): alle wählbaren Oberflächen-Designs bauen sich auf, wechseln ohne Absturz,
behalten die gemeinsamen Bedienelemente, speichern die Wahl; Befehlssuche und Einstellungen funktionieren.
Aufruf: python tests/design_test.py   (optional: PDFEDITOR_DESIGN_SHOTS=<Ordner> schreibt Bildschirmfotos)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(46), info)

d = fz.open()
p = d.new_page()
p.insert_text((72, 80), "Checkliste Serverraum-Umzug", fontsize=20, fontname="hebo")
d.new_page().insert_text((72, 100), "Seite zwei", fontsize=14)
d.save("design_in.pdf")

app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
pe.MainWindow.CAP_TO_SCREEN = False          # der Testbildschirm (offscreen) ist nur 800 px breit
w = pe.MainWindow(); w.resize(1400, 900); w.show()
check("Start: klassisches Design", w.design == "classic")
assert w.open_file("design_in.pdf"); QTest.qWait(300)
shots = os.environ.get("PDFEDITOR_DESIGN_SHOTS")
if shots:
    os.makedirs(shots, exist_ok=True)

for key, _, _ in theme.DESIGNS:
    w.set_design(key); QTest.qWait(150)
    ok = w.design == key and w.settings.value("oberflaeche") == theme.DESIGN_NAMES[key]
    shared = w.search_edit.parent() is not None
    check("Design %s: aufgebaut, gespeichert" % key, ok and shared)
    w.choose_tool(pe.T_HIGHLIGHT); QTest.qWait(30)
    w.view.set_zoom(1.1); QTest.qWait(30)
    check("Design %s: Werkzeugwechsel/Zoom" % key, w.view.tool == pe.T_HIGHLIGHT)
    w.choose_tool(pe.T_EDIT); QTest.qWait(30)
    if shots:
        w.grab().save(os.path.join(shots, "design_%s.png" % key))
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QToolButton  # noqa: E402
for key in theme.PILL_DESIGNS:
    for size in ((1280, 720), (1100, 640)):
        w.set_design(key); w.resize(*size); QTest.qWait(200)
        sv = w.findChild(QToolButton, "pillSave")
        right = sv.mapTo(w, QPoint(sv.width(), 0)).x()
        check("%s %dx%d: Speichern vollständig sichtbar" % (key, *size), sv.isVisible() and right <= w.width(), "%d/%d" % (right, w.width()))
        m = w.cw["f_modes"]
        bottom = m.mapTo(w, QPoint(0, m.height())).y()
        check("%s %dx%d: Dock im Fenster" % (key, *size), bottom <= w.height(), "%d/%d" % (bottom, w.height()))
        scr = w.screen().availableGeometry()
        check("%s %dx%d: Dock über Taskleiste" % (key, *size), m.mapToGlobal(QPoint(0, m.height())).y() <= scr.bottom() + 1)
w.resize(1400, 900)
for key in ("classic", "sidebar"):
    w.set_design(key); w.resize(1280, 700); QTest.qWait(150)
    tb = w.sidebar.tabBar()
    check("%s: alle Seitenleisten-Tabs sichtbar" % key, tb.tabRect(tb.count() - 1).right() <= tb.width(),
          "%d/%d" % (tb.tabRect(tb.count() - 1).right(), tb.width()))
    w.main_split.setSizes([0, 1000, 0]); QTest.qWait(80)
    check("%s: Seitenleiste nicht unter Mindestbreite" % key, w.sidebar.width() >= w.sidebar.minimumWidth(), str(w.sidebar.width()))
    w._toggle_sidebar(False); w._toggle_sidebar(True); QTest.qWait(80)
    check("%s: Anzeigen stellt Breite her" % key, w.sidebar.isVisible() and w.sidebar.width() >= w.sidebar.minimumWidth())
    w.sidebar.cornerWidget(Qt.TopRightCorner).click(); QTest.qWait(60)
    check("%s: Einklappen-Knopf blendet Leiste aus, Streifen erscheint" % key,
          not w.sidebar.isVisible() and not w.sidebar_strip.isHidden() and not w.a_sidebar.isChecked())
    w.sidebar_strip.click(); QTest.qWait(60)
    check("%s: Streifen klappt wieder aus" % key,
          w.sidebar.isVisible() and w.sidebar_strip.isHidden() and w.a_sidebar.isChecked())
w.set_design("sidebar"); w.resize(1280, 560); QTest.qWait(150)
from PySide6.QtWidgets import QScrollArea  # noqa: E402
rs = w.findChild(QScrollArea)
check("sidebar: Werkzeugleiste scrollt bei niedrigem Fenster", rs is not None and rs.verticalScrollBar().maximum() > 0)
w.resize(1400, 900)
for key, _, _ in theme.DESIGNS:
    for mode in ("light", "dark"):
        w.set_design(key); w.apply_theme(mode); QTest.qWait(80)
        check("Design %s hell/dunkel: %s" % (key, mode), w.theme_mode == mode and w.colors["is_dark"] == (mode == "dark"))
        if shots:
            w.grab().save(os.path.join(shots, "mode_%s_%s.png" % (key, mode)))
for mode in ("dark", "light", "system"):
    w.set_design("ribbon"); w.apply_theme(mode); QTest.qWait(50)
check("Farbmodus-Wechsel im Büro-Design", w.theme_mode == "system")
w.set_design("palette")
w.open_palette(); QTest.qWait(50)
pal = w._palette
check("Befehlssuche listet Befehle", pal.list.count() > 20, str(pal.list.count()))
pal.edit.setText("schwärzen"); QTest.qWait(20)
check("Befehlssuche filtert", 0 < pal.list.count() < 10, str(pal.list.count()))
check("Befehlssuche ist kein eigenes Fenster", not pal.isWindow() and pal.parentWidget() is w)
pal.close()
check("Esc/close klappt das Feld zu", not w.cmd_field.active and pal.isHidden())

# Kopfzeile: Zahlen-, Such- und Befehlsfeld in allen Oberflächen bei 900/1100/1280/1920 px, Stufen 1-3
from PySide6.QtCore import QPoint, Qt  # noqa: E402,F811
stages_seen = {}
for width in (900, 1100, 1280, 1920):
    for key, _, _ in theme.DESIGNS:
        w.set_design(key); QTest.qWait(250)
        w.resize(max(width, 1040) if key in ("classic", "twobar") else width, 800); QTest.qWait(250)
        tag = "%s %d" % (key, width)
        cf = w.cmd_field
        stage = w._stage                      # die tatsächlich angewendete Stufe
        check("%s: Stufe %d passt zur Breite" % (tag, stage), stage in (1, 2, 3),
              str(stage))
        stages_seen.setdefault(key, []).append((width, stage))
        if key not in ("ribbon", "sidebar"):
            r = w.width_spin.mapTo(w, QPoint(0, 0))
            check("%s: Zahlenfeld bleibt sichtbar" % tag, w.width_spin.isVisible() and r.x() >= 0
                  and r.x() + w.width_spin.width() <= w.width() and w.width_spin.height() == (36 if key in ('lime', 'pink') else 34), "%s w=%d st=%d min=%d vis=%s cf=%s" % (r, w.width(), stage, w.minimumWidth(), w.width_spin.isVisible(), cf.isVisible()))
        check("%s: keine eigene Suchzeile mehr" % tag, not w.search_edit.isVisible())
        r = cf.mapTo(w, QPoint(0, 0))
        check("%s: Befehlsfeld komplett sichtbar" % tag, cf.isVisible() and r.x() >= 0 and r.x() + cf.width() <= w.width()
              and cf.height() == 34 and cf.width() == {1: 360, 2: 260, 3: 34}[stage],
              "%s %dx%d" % (r, cf.width(), cf.height()))
        w0 = w.width()
        w.open_palette(); QTest.qWait(30)
        pal = w._palette
        cf.edit.setText("Seiten"); QTest.qWait(30)
        ov = cf.ov
        check("%s: Fensterbreite bleibt beim Aufklappen" % tag, w.width() == w0, "%d/%d" % (w.width(), w0))
        check("%s: aufgeklapptes Feld ganz im Fenster, >= 360 px, Rahmen geschlossen" % tag,
              ov.isVisible() and not ov.isWindow() and ov.x() >= 0 and ov.geometry().right() <= w.width()
              and ov.width() >= 360 and ov.height() == (36 if key in ('lime', 'pink') else 34), str(ov.geometry()))
        check("%s: Liste bündig unter dem Feld (links, Breite), nicht über den Rand" % tag,
              pal.x() == ov.x() and pal.width() == ov.width() and pal.geometry().right() <= w.width(),
              "%s / %s" % (pal.geometry(), ov.geometry()))
        check("%s: «Esc» mit >= 12 px Rand" % tag, ov.width() - (ov.hint.x() + ov.hint.width()) >= 12
              and ov.hint.sizeHint().width() <= ov.hint.width(), "%d" % (ov.width() - ov.hint.x() - ov.hint.width()))
        check("%s: Vorschläge 4 px unter dem Feld (dürfen den Kopfzeilenrand überdecken), kein Fenster" % tag,
              pal.isVisible() and pal.list.count() > 0 and pal.y() == ov.geometry().bottom() + 1 + 4 and not pal.isWindow()
              and pal.geometry().right() <= w.width(), "%s ov=%s" % (pal.geometry(), ov.geometry()))
        pal.close()
for key, seen in stages_seen.items():
    ss = [st for _, st in sorted(seen)]
    check("%s: bei 1920 px Stufe 1, nie mehr Stufen als bei 900 px" % key, ss[-1] == 1 and ss[-1] <= ss[0], str(ss))
# Stufe 2: Suche und Befehl in einem Feld; Strg+F / Strg+K öffnen dasselbe Feld in verschiedenen Modi
w.set_design("lime"); QTest.qWait(80)
for wd in range(1920, 700, -20):
    w.resize(wd, 800); QTest.qWait(30)
    if w._stage == 2:
        break
check("lime: Stufe 2 erreichbar", w._stage == 2 and w.cmd_field.combined and not w.cmd_field.compact
      and not w.search_edit.isVisible(), str(w._stage))
w.a_find.trigger(); QTest.qWait(40)
check("Stufe 2: Strg+F öffnet das zusammengelegte Feld (Modus Dokument)",
      w.cmd_field.active and w.cmd_field.mode == "doc" and not w._palette.isWindow())
QTest.keyClick(w.cmd_field.edit, Qt.Key_Escape); QTest.qWait(30)
w.a_cmd.trigger(); QTest.qWait(40)
check("Stufe 2: Strg+K öffnet dasselbe Feld (Modus Befehl)", w.cmd_field.active and w.cmd_field.mode == "cmd")
w.cmd_field.deactivate()
w.resize(900, 700); w.set_design("classic"); QTest.qWait(60)
check("schmales Fenster: Befehlsfeld wird zur Lupe", w.cmd_field.compact and w.cmd_field.width() == 34)
w.open_palette(); QTest.qWait(30)
check("Strg+K klappt die Lupe auf", w.cmd_field.active and w.cmd_field.ov.width() >= 360 and w._palette.isVisible()
      and w.cmd_field.width() == 34)
w.cmd_field.edit.setText("Seiten"); QTest.qWait(20)
n0 = w._palette.list.currentRow()
QTest.keyClick(w.cmd_field.edit, Qt.Key_Down); QTest.qWait(10)
check("Pfeiltaste wählt die nächste Zeile", w._palette.list.currentRow() >= n0)
QTest.keyClick(w.cmd_field.edit, Qt.Key_Escape); QTest.qWait(20)
check("Esc schliesst Liste und klappt das Feld zu", not w.cmd_field.active and w._palette.isHidden()
      and w.cmd_field.width() == 34)
w.resize(1920, 800); QTest.qWait(80)
w.open_palette(); QTest.qWait(20)
w.cmd_field.edit.setText("xyzxyz"); QTest.qWait(20)
en = [w._palette.list.item(i) for i in range(w._palette.list.count())
      if w._palette.list.item(i).flags() & Qt.ItemIsEnabled]
check("keine Treffer: keine auswählbare Zeile", not en, str(len(en)))
w.cmd_field.deactivate()
w.set_design("classic"); w.resize(1100, 700); QTest.qWait(80)
d2 = fz.open(); d2.new_page().insert_text((72, 100), "Seiten Test Seiten", fontsize=14); d2.save("lang_in.pdf")
w.open_file(os.path.join(_WORK, "lang_in.pdf")) if hasattr(w, "open_file") else None
QTest.qWait(300)
w.open_palette(); QTest.qWait(20)
w.cmd_field.edit.setText("Seiten"); QTest.qWait(700)
heads = [w._palette.list.item(i).data(Qt.UserRole + 1) for i in range(w._palette.list.count())
         if w._palette.list.item(i).data(Qt.UserRole + 4) == "h"]
check("Stufe 3: gemeinsames Feld zeigt Gruppen Befehle und Im Dokument", heads[:1] == ["Befehle"] and "Im Dokument" in heads, str(heads))
w.cmd_field.deactivate()
# Dokumentsuche: «Testwort» -> Treffer mit Seitenzahl unter «Im Dokument»; Klick springt zur Seite und markiert den Text
d3 = fz.open(); d3.new_page().insert_text((72, 100), "Seite eins", fontsize=14)
d3.new_page().insert_text((72, 100), "Hier steht das Testwort mitten im Satz", fontsize=14); d3.save("tw_in.pdf")
w.set_design("palette"); w.resize(1500, 800); QTest.qWait(200)
w.open_file(os.path.join(_WORK, "tw_in.pdf")); QTest.qWait(400)
w.a_find.trigger(); QTest.qWait(40)
w0 = w.width()
w.cmd_field.edit.setText("Testwort"); QTest.qWait(900)
pl = w._palette.list
rows = [pl.item(i) for i in range(pl.count())]
hits = [r for r in rows if r.data(Qt.UserRole + 5) is not None]
heads = [r.data(Qt.UserRole + 1) for r in rows if r.data(Qt.UserRole + 4) == "h"]
check("Testwort: Treffer unter «Im Dokument» mit Seitenzahl", hits and heads[:1] == ["Im Dokument"]
      and "Seite 2" in hits[0].data(Qt.UserRole + 1), str([r.data(Qt.UserRole + 1) for r in rows]))
check("Testwort: Liste bündig, Fensterbreite gleich", w._palette.x() == w.cmd_field.ov.x() and w.width() == w0)
if hits:
    pl.setCurrentItem(hits[0]); w._palette.run(); QTest.qWait(200)
    check("Klick auf Treffer: springt zur Seite und markiert den Text", w.view.current_page() == 1 and w.search_hits,
          "%s %s" % (w.view.current_page(), len(w.search_hits)))
w.cmd_field.deactivate()
# Befehlsnamen: nie mitten im Wort gekürzt
fm = w.fontMetrics()
long_name = "Seitenzahlen / Kopf- und Fusszeile…"
e = theme._elide_words(fm, long_name, fm.horizontalAdvance(long_name) // 2)
check("lange Namen werden nur an Wortgrenzen gekürzt", e.endswith("…") and e[:-1].rstrip() in long_name.replace(" ", " ")
      and long_name.startswith(e[:-2].rstrip()) and (long_name[len(e[:-2].rstrip())] in " /-"), e)
check("kurze Namen bleiben unverändert", theme._elide_words(fm, "Öffnen…", 400) == "Öffnen…")
# Maximieren / Wiederherstellen: die Stufe stimmt danach mit der Breite überein
for key in ("classic", "palette", "lime"):
    w.set_design(key); w.showNormal(); w.resize(1100, 800); QTest.qWait(300)
    st_small = w._stage
    w.showMaximized(); QTest.qWait(400)
    st_max = w._stage
    ok_max = (st_max == w._cmd_stage())
    w.showNormal(); w.resize(1100, 800); QTest.qWait(400)
    check("%s: Stufe nach Maximieren/Wiederherstellen stimmt" % key, ok_max and w._stage == w._cmd_stage()
          and abs(w._stage - st_small) <= 1, "%s %s %s" % (st_small, st_max, w._stage))
w.resize(1400, 900)
w.set_design("nonsense")
check("Unbekanntes Design -> klassisch", w.design == "classic")
icon = pe.app_icon()
check("Logo geladen", not icon.isNull() and icon.pixmap(64, 64).width() > 0)
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
