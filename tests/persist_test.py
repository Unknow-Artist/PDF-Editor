# -*- coding: utf-8 -*-
"""Merken der Oberfläche und der Seitenleiste (offscreen, isolierte Einstellungen – nie die echte Registry):
Standard Klassisch, Auswahl wird sofort gespeichert und beim nächsten Start geladen, unbekannter Wert -> Klassisch,
Seitenleiste (F4) wird wiederhergestellt, Menü und Einstellungen-Dialog zeigen dieselbe Liste, Haken = aktive Oberfläche."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import pdf_editor as pe  # noqa: E402
import theme  # noqa: E402
import dialogs  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

RESULTS = []
def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), name.ljust(58), info)

app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
st = QSettings(pe.ORG, pe.APP_NAME)
st.clear(); st.sync()


def start():
    win = pe.MainWindow(); win.resize(1400, 800); win.show(); QTest.qWait(150)
    return win


def stop(win):
    win.close(); win.deleteLater(); QTest.qWait(50)


w = start()
check("Erster Start (nichts gespeichert): Klassisch", w.design == "classic" and w.design_actions["classic"].isChecked())
check("Erster Start: Seitenleiste sichtbar", w.sidebar.isVisible() and w.a_sidebar.isChecked())
w.design_actions["palette"].trigger(); QTest.qWait(100)
check("Auswahl Kompakt wird sofort gespeichert (Text)", QSettings(pe.ORG, pe.APP_NAME).value("oberflaeche") == "kompakt")
stop(w)
w = start()
check("Neustart: Kompakt ist aktiv", w.design == "palette" and w.design_actions["palette"].isChecked())
check("Neustart: Haken nur bei der aktiven Oberfläche",
      [k for k, a in w.design_actions.items() if a.isChecked()] == ["palette"])
w.design_actions["classic"].trigger(); QTest.qWait(100)
stop(w)
w = start()
check("Neustart: Klassisch ist aktiv", w.design == "classic" and w.design_actions["classic"].isChecked())
for key in theme.DESIGN_KEYS:
    w.design_actions[key].trigger(); QTest.qWait(60)
    check("Oberfläche %s: Haken, Speicherwert, Design stimmen" % key,
          w.design == key and w.design_actions[key].isChecked() and w.settings.value("oberflaeche") == theme.DESIGN_NAMES[key])
stop(w)
for bad in ("gibt_es_nicht", "", "3"):
    st = QSettings(pe.ORG, pe.APP_NAME); st.setValue("oberflaeche", bad); st.sync()
    w = start()
    check("Unbekannter Wert %r -> Klassisch, kein Absturz" % bad, w.design == "classic")
    stop(w)
st = QSettings(pe.ORG, pe.APP_NAME); st.remove("oberflaeche"); st.remove("design"); st.sync()
w = start()
check("Wert fehlt -> Klassisch", w.design == "classic")
stop(w)
check("gespeicherte Namen sind Text", theme.DESIGN_NAMES == {"classic": "klassisch", "twobar": "zwei_werkzeugleisten",
      "ribbon": "buero", "sidebar": "werkzeugleiste_links", "palette": "kompakt", "lime": "limette", "pink": "rosa"})
check("sieben Oberflächen in Menü-Reihenfolge", [d[1] for d in theme.DESIGNS] == [
    "Klassisch (bisherige Oberfläche)", "Zwei Werkzeugleisten oben (Seitenleiste links)", "Büro-Leiste mit Reitern",
    "Werkzeugleiste links + Eigenschaften", "Kompakt mit Befehlssuche", "Pillen – Limette", "Pillen – Rosa"])
st = QSettings(pe.ORG, pe.APP_NAME); st.setValue("design", "palette"); st.sync()
w = start()
check("älterer Wert «design» wird übernommen (Migration)", w.design == "palette")
w.design_actions["rosa" and "pink"].trigger(); QTest.qWait(60)
st = QSettings(pe.ORG, pe.APP_NAME)
check("nach Auswahl: Wert «oberflaeche» = rosa, alter Wert entfernt", st.value("oberflaeche") == "rosa" and not st.contains("design"))
stop(w)
st = QSettings(pe.ORG, pe.APP_NAME); st.remove("oberflaeche"); st.sync()
w = start()
# Seitenleiste F4
w.a_sidebar.trigger(); QTest.qWait(80)
check("F4: Seitenleiste ausgeblendet und gespeichert",
      not w.sidebar.isVisible() and QSettings(pe.ORG, pe.APP_NAME).value("sidebar_visible") == "false")
stop(w)
w = start()
check("Neustart: Seitenleiste bleibt ausgeblendet, Haken aus, Streifen da",
      not w.sidebar.isVisible() and not w.a_sidebar.isChecked() and not w.sidebar_strip.isHidden())
w.design_actions["palette"].trigger(); QTest.qWait(80)
check("Oberflächenwechsel behält den Zustand der Seitenleiste", not w.sidebar.isVisible())
w.a_sidebar.trigger(); QTest.qWait(80)
stop(w)
w = start()
check("Neustart: Seitenleiste wieder sichtbar", w.sidebar.isVisible() and w.a_sidebar.isChecked())
# Menü und Einstellungen-Dialog zeigen dieselbe Liste
menu_labels = []
def walk(m):
    for a in m.actions():
        if a.menu():
            if a.menu().title().replace("&", "") == "Oberfläche":
                menu_labels.extend(x.text() for x in a.menu().actions())
            walk(a.menu())
walk(w.menuBar())
dlg = dialogs.SettingsDialog(w, theme.DESIGNS, w.design, w.theme_mode, "de")
dlg_keys = [dlg.list.item(i).data(0x0100) for i in range(dlg.list.count())]
check("Menü Oberfläche = Dialog: gleiche Liste (%d)" % len(menu_labels),
      menu_labels == [d[1] for d in theme.DESIGNS] and dlg_keys == [d[0] for d in theme.DESIGNS],
      "%s | %s" % (menu_labels, dlg_keys))
stop(w)
bad = [n for n, ok in RESULTS if not ok]
print("\n%d/%d Tests bestanden" % (len(RESULTS) - len(bad), len(RESULTS)))
sys.exit(1 if bad else 0)
