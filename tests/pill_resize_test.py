# -*- coding: utf-8 -*-
"""Pillen-Designs (Limette, Rosa) beim Verkleinern des Fensters: Zoom/Farbe weichen aus, die Werkzeug-Leiste passt sich an
(kleinere Abstände, Menü «⋯»), Mindestbreite und -höhe, gekürzter Dateiname, Verkleinern in einem Zug, offene Suche.
Deutsch und Englisch, ohne Dokument und mit einem 12-seitigen Dokument (Testkopie). Offscreen."""
import os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
_WORK = ts.workdir()
ts.allow_dev_engine()
import security as _sec  # noqa: E402
_sec.block_network()
import theme  # noqa: E402
import pdf_editor as pe  # noqa: E402
fz = ts.engine()
from PySide6.QtWidgets import QApplication, QMessageBox, QFrame, QToolButton  # noqa: E402
from PySide6.QtCore import QPoint, QRect  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

RESULTS = []
FAILS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    if not cond:
        FAILS.append(name)
    print(("OK  " if cond else "FAIL"), name.ljust(66), info if not cond else "")


app = QApplication(sys.argv)
app.setStyle("Fusion")
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
d = fz.open()
for i in range(12):
    d.new_page().insert_text((72, 100), "Seite %d Testwort" % (i + 1), fontsize=14)
SHORT = os.path.join(_WORK, "pr_in.pdf")
LONG = os.path.join(_WORK, "ein_sehr_langer_dateiname_fuer_den_test_der_kuerzung_im_kopf.pdf")
d.save(SHORT)                                           # Testkopien
shutil.copy(SHORT, LONG)

pe.MainWindow.CAP_TO_SCREEN = False                     # der Offscreen-Bildschirm ist nur 800 px breit


def settle(w, wd, ht, n=1):
    for _ in range(n):
        w.resize(wd, ht)
        QTest.qWait(170)


def rect_in(w, x):
    return QRect(x.mapTo(w, QPoint(0, 0)), x.size())


def gap(a, b):
    dx = max(b.left() - a.right() - 1, a.left() - b.right() - 1)
    dy = max(b.top() - a.bottom() - 1, a.top() - b.bottom() - 1)
    return max(dx, dy)


def floats(w):
    cw = w.cw
    return {"Seiten": cw["pagepill"], "Werkzeuge": cw["f_sub"], "Betriebsarten": cw["f_modes"], "Zoom": cw["f_zoom"],
            "Farbe": cw["f_color"]}


def head(w):
    top = w._top_bar
    els = [f for f in top.findChildren(QFrame) if f.objectName() == "lightPill" and f.property("head") == "true"
           and f.isVisible()]
    els += [b for b in top.findChildren(QToolButton) if b.objectName() == "pillSave"] + [w.width_spin]
    return els


def layout_problems(w):
    """Liste der Verstösse: Überlappung (< 8 px Abstand), Teile ausserhalb des Fensters, Kopfzeile überlappt."""
    bad = []
    fl = {k: rect_in(w, v) for k, v in floats(w).items()}
    for k, r in fl.items():
        if not w.rect().contains(r):
            bad.append("%s ausserhalb %s" % (k, r.getRect()))
    ks = list(fl)
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            g = gap(fl[ks[i]], fl[ks[j]])
            if g < 8:
                bad.append("%s/%s Abstand %d" % (ks[i], ks[j], g))
    sub = fl["Werkzeuge"]
    if sub.left() < 12 or w.rect().right() - sub.right() < 12:
        bad.append("Werkzeuge ohne 12 px Rand %s" % (sub.getRect(),))
    for b in w.cw["f_sub"].findChildren(QToolButton):
        if b.isVisible() and not w.cw["f_sub"].rect().contains(QRect(b.mapTo(w.cw["f_sub"], QPoint(0, 0)), b.size())):
            bad.append("Werkzeug %s ragt aus der Leiste" % b.text())
    hs = head(w)
    rs = [rect_in(w, h) for h in hs]
    for r in rs:
        if not w.rect().contains(r):
            bad.append("Kopfzeile ausserhalb %s" % (r.getRect(),))
    for i in range(len(rs)):
        for j in range(i + 1, len(rs)):
            if rs[i].intersects(rs[j]):
                bad.append("Kopfzeile überlappt %s %s" % (rs[i].getRect(), rs[j].getRect()))
    return bad


def run_path(w, tag, widths, height, doc_open=False):
    """Eine Folge von Breiten abarbeiten; liefert (Zustände Zoom oben, Stufen)."""
    ups, stages, margins = [], [], []
    run_path.margins = margins
    for wd in widths:
        settle(w, wd, height)
        bad = layout_problems(w)
        check("%s %d px: nichts überlappt, alles im Fenster" % (tag, wd), not bad and w.width() == max(wd, w.minimumWidth()),
              "; ".join(bad[:4]) + " Fenster %d" % w.width())
        ups.append(w._zc_up)
        stages.append(w._stage)
        margins.append(w.view.parentWidget().layout().contentsMargins().left())
        if doc_open:
            pr = rect_in(w, w.cw["pagepill"])
            vr = rect_in(w, w.view)
            if w.view.parentWidget().layout().contentsMargins().left():
                check("%s %d px: Dokument nicht unter der Seiten-Leiste" % (tag, wd), vr.left() >= pr.right(), "%s %s" % (vr.left(), pr.right()))
            else:
                check("%s %d px: ohne linken Rand erst ab 1000 px" % (tag, wd), wd >= 1000, wd)
    return ups, stages


def switches(seq):
    return sum(1 for a, b in zip(seq, seq[1:]) if a != b)


def sub_reachable(w, i):
    """Jedes Werkzeug der Betriebsart i ist sichtbar oder im Menü «⋯» erreichbar."""
    page, items, more = w._sub_pages[i]
    bad = []
    for it in items:
        if isinstance(it, pe.ActionButton):
            vis = it.isVisible() or (not it.isHidden() and w.cw["subs"].currentIndex() != i)
            inmenu = more.isVisible() and it._a in more.menu().actions()
            if not (vis or inmenu):
                bad.append(it.text())
        elif getattr(it, "_more", None):
            ents = more.menu().actions() if more.isVisible() else []
            inmenu = (it._more == "insert" and any(a.menu() is w.insert_menu for a in ents))                 or (it._more == "page" and sum(1 for a in ents if a.text() in ("Nächste Seite", "Next page")) == 1)
            if not (it.isVisible() or (not it.isHidden() and w.cw["subs"].currentIndex() != i) or inmenu):
                bad.append("Feld %s" % it._more)
    for t in w.PILL_MODES[i][1]:
        if not any(isinstance(it, pe.ActionButton) and it._a is w.tool_actions[t] for it in items):
            bad.append("Werkzeug %s fehlt" % t)
    return bad


def one(design, lang, doc):
    w = pe.MainWindow()
    w.resize(1400, 900)
    w.show()
    QTest.qWait(200)
    if doc:
        assert w.open_file(doc)
        QTest.qWait(400)
    w.set_design(design)
    settle(w, 1400, 900, 2)
    tag = "%s/%s/%s" % (design, lang, "Dokument" if doc else "leer")
    short = bool(doc) and doc == SHORT

    # Platz genug: Aussehen wie bisher (Zoom/Farbe unten, Werkzeuge schmal wie die breiteste Betriebsart)
    check("%s: 1400 px: Zoom/Farbe unten neben den Betriebsarten" % tag, not w._zc_up, "Abstand %s" % w._zc_gap)
    fl = floats(w)
    check("%s: 1400 px: Zoom/Farbe in den unteren Ecken" % tag,
          rect_in(w, fl["Farbe"]).left() == 24 and rect_in(w, fl["Zoom"]).right() == w.width() - 25
          and rect_in(w, fl["Zoom"]).bottom() > rect_in(w, fl["Betriebsarten"]).top())
    nm = w.cw["name"]
    npill = nm.parentWidget()
    check("%s: 1400 px: Namenspille höchstens 420 px" % tag, npill.width() <= 420, npill.width())
    if doc:
        full = os.path.basename(doc)
        check("%s: voller Dateiname bleibt erhalten" % tag, nm.fullText() == full, nm.fullText())
        if short:
            check("%s: kurzer Name nicht gekürzt" % tag, nm.text() == full and nm.toolTip() == "", nm.text())
        else:
            check("%s: langer Name mit … gekürzt, voller Name im Tooltip" % tag,
                  nm.text().endswith("…") and nm.toolTip() == full, nm.text())
    # 1) Breite von 1400 px bis zur Mindestbreite in 20-px-Schritten und zurück
    widths, wd = [], 1400
    minw0 = None
    settle(w, 1400, 900)
    minw0 = w.minimumWidth()
    while wd > minw0:
        widths.append(wd)
        wd -= 20
    widths.append(minw0)
    down_ups, down_stages = run_path(w, tag + " ↓", widths, 900, bool(doc))
    minw = w.minimumWidth()
    check("%s: Mindestbreite bleibt in allen Stufen gleich (%d)" % (tag, minw), minw == minw0, "%d / %d" % (minw, minw0))
    up_ups, up_stages = run_path(w, tag + " ↑", list(reversed(widths)), 900, bool(doc))
    check("%s: linker Rand der Ansicht springt nicht hin und her (%d Wechsel)" % (tag, switches(run_path.margins)), switches(run_path.margins) <= 1)
    check("%s: kein Hin- und Herspringen von Zoom/Farbe (↓ %d, ↑ %d Wechsel)" % (tag, switches(down_ups), switches(up_ups)),
          switches(down_ups) <= 1 and switches(up_ups) <= 1)
    check("%s: kein Hin- und Herspringen der Suchstufe (↓ %d, ↑ %d Wechsel)" % (tag, switches(down_stages), switches(up_stages)),
          switches(down_stages) <= 2 and switches(up_stages) <= 2
          and down_stages == sorted(down_stages) and up_stages == sorted(up_stages, reverse=True))
    wi = [wd for wd, u in zip(widths, down_ups) if u]
    wj = [wd for wd, u in zip(reversed(widths), up_ups) if not u]
    print("MESS %s: Zoom/Farbe weichen beim Verkleinern bei %s px aus, kehren beim Vergrössern bei %s px zurück; "
          "Mindestbreite %d px" % (tag, (wi[0] if wi else None), (wj[0] if wj else None), minw))
    if wi and wj:
        check("%s: Hysterese (zurück erst ≥ 24 px breiter als beim Ausweichen)" % tag, wj[0] >= wi[0] + 24 - 20,
              "%s / %s" % (wi[0], wj[0]))
    # Zoom/Farbe oben: Farbe links, Zoom rechts, Abstand zu den Werkzeugen 10 px
    settle(w, minw, 900)
    f = {k: rect_in(w, v) for k, v in floats(w).items()}
    check("%s: Mindestbreite: Zoom und Farbe gemeinsam oben" % tag,
          w._zc_up and f["Zoom"].bottom() < f["Werkzeuge"].top() and f["Farbe"].bottom() < f["Werkzeuge"].top()
          and f["Farbe"].left() < f["Zoom"].left() and f["Farbe"].top() == f["Zoom"].top(),
          "%s %s %s" % (f["Zoom"].getRect(), f["Farbe"].getRect(), f["Werkzeuge"].getRect()))
    check("%s: Mindestbreite: Abstand Zoom/Farbe zu den Werkzeugen 10 px" % tag,
          f["Werkzeuge"].top() - f["Zoom"].bottom() - 1 == 10, f["Werkzeuge"].top() - f["Zoom"].bottom() - 1)
    if doc:
        check("%s: Mindestbreite: Dateiname gekürzt oder ganz" % tag,
              nm.text() == nm.fullText() or (nm.text().endswith("…") and nm.toolTip() == nm.fullText()), nm.text())
    # 3) alle sechs Betriebsarten bei der Mindestbreite
    modes = w.cw["modes"]
    for i in range(len(w.PILL_MODES)):
        modes.button(i).click()
        settle(w, minw, 900)
        bad = sub_reachable(w, i) + layout_problems(w)
        check("%s: Mindestbreite, Betriebsart %s: Werkzeuge erreichbar" % (tag, w.PILL_MODES[i][0]), not bad, "; ".join(bad[:4]))
        if doc:
            for t in w.PILL_MODES[i][1]:
                w.choose_tool(t)
                settle(w, minw, 900)
                btn = [it for it in w._sub_pages[i][1] if isinstance(it, pe.ActionButton) and it._a is w.tool_actions[t]]
                check("%s: %s: aktives Werkzeug %s sichtbar" % (tag, w.PILL_MODES[i][0], t),
                      btn and btn[0].isVisible() and not layout_problems(w), "")
    w.choose_tool(w.PILL_MODES[0][1][0])
    modes.button(0).click()
    # Menü «⋯» ohne Pfeil; Dropdown «Einfügen» und Seitenfeld wandern bei sehr wenig Platz ins Menü
    mores = [m for _, _, m in w._sub_pages]
    check("%s: «⋯» ohne Pfeil (Stil, schmal)" % tag, all("menu-indicator" in m.styleSheet() for m in mores))
    for avail in (120, 330, 400, 460):
        w._fit_sub(avail)
        for i in range(len(w.PILL_MODES)):
            w.cw["subs"].setCurrentIndex(i)
            bad = sub_reachable(w, i)
            page, items, more = w._sub_pages[i]
            check("%s: nur %d px Platz, %s: alles sichtbar oder im Menü" % (tag, avail, w.PILL_MODES[i][0]), not bad, "; ".join(bad))
            fixed = sum(it.sizeHint().width() for it in items if it.isVisible() and isinstance(it, pe.ActionButton) and it.isChecked())
            check("%s: nur %d px Platz, %s: Leiste nicht breiter" % (tag, avail, w.PILL_MODES[i][0]),
                  page.layout().sizeHint().width() + 8 <= avail or fixed + 200 > avail, page.layout().sizeHint().width())
    for avail, must in ((120, True), (460, False)):
        w._fit_sub(avail)
        w.cw["subs"].setCurrentIndex(4)
        more4 = w._sub_pages[4][2]
        ents = more4.menu().actions() if not more4.isHidden() else []
        ins = w._sub_pages[4][1][0]
        inm = any(a.menu() is w.insert_menu for a in ents)
        check("%s: %d px: «Einfügen»-Dropdown %s" % (tag, avail, "als Untermenü in «⋯»" if must else "bleibt sichtbar, nicht doppelt im Menü"),
              (inm and ins.isHidden()) if must else (not inm and not ins.isHidden()), [a.text() for a in ents])
    w._fit_sub(400)
    w.cw["subs"].setCurrentIndex(4)
    more4 = w._sub_pages[4][2]
    ents = more4.menu().actions() if not more4.isHidden() else []
    if w._sub_pages[4][2].isVisible():
        check("%s: «⋯» schmal wie ein Textknopf (kein Pfeil)" % tag, w._sub_pages[4][2].width() <= 52, w._sub_pages[4][2].width())
    w._place_floats()
    QTest.qWait(100)
    # 4) direkter Sprung von 1400 px auf die Mindestbreite
    settle(w, 1400, 900, 2)
    w.resize(minw, 900)
    QTest.qWait(300)
    bad = layout_problems(w)
    check("%s: Sprung 1400 → %d px in einem Schritt" % (tag, minw), w.width() == minw and not bad,
          "Fenster %d; %s" % (w.width(), "; ".join(bad[:3])))
    # 6) offene Suche bei der Mindestbreite
    w.open_palette()
    w.cmd_field.edit.setText("a")
    QTest.qWait(200)
    ov, pal = w.cmd_field.ov, w.palette_popup()
    check("%s: Mindestbreite, Suche offen: Feld ganz im Fenster" % tag, w.rect().contains(ov.geometry()), ov.geometry().getRect())
    check("%s: Mindestbreite, Suche offen: Liste ganz im Fenster" % tag,
          pal.isVisible() and w.rect().contains(pal.geometry()), pal.geometry().getRect())
    w.cmd_field.deactivate()
    QTest.qWait(100)
    # 2) Höhe von 900 px bis zur Mindesthöhe (bei 1000 px und bei Mindestbreite)
    for wd in (1000, minw):
        settle(w, wd, 900, 2)
        minh = w.minimumHeight()
        hs, ht = [], 900
        while ht > minh:
            hs.append(ht)
            ht -= 20
        hs.append(minh)
        for ht in hs:
            settle(w, wd, ht)
            bad = layout_problems(w)
            check("%s: %d x %d px: nichts überlappt, alles im Fenster" % (tag, wd, ht),
                  not bad and w.height() == max(ht, w.minimumHeight()), "; ".join(bad[:4]) + " Höhe %d" % w.height())
        print("MESS %s: Mindesthöhe bei %d px Breite: %d px" % (tag, wd, w.minimumHeight()))
        check("%s: Mindesthöhe über der alten (151 px)" % tag, w.minimumHeight() > 300, w.minimumHeight())
    # Oberfläche wechseln: Mindesthöhe zurücksetzen
    w.set_design("classic")
    settle(w, 1400, 900, 2)
    check("%s: nach Wechsel zu Klassisch Mindesthöhe zurückgesetzt (%d)" % (tag, w.minimumHeight()), w.minimumHeight() < 300)
    w.set_design(design)
    settle(w, 1400, 900, 2)
    check("%s: zurück zur Pille: Mindesthöhe wieder berechnet (%d)" % (tag, w.minimumHeight()), w.minimumHeight() > 300)
    # «+» in der Seiten-Leiste
    settle(w, 1400, 900, 2)
    n0 = w.doc.page_count if w.doc else 0
    add = [b for b in w.cw["pagepill"].findChildren(pe.QPushButton) if b.objectName() == "pageAdd"][0]
    add.click()
    QTest.qWait(700)
    check("%s: «+» %s" % (tag, "erzeugt ein Dokument mit einer leeren Seite" if not doc else "fügt eine leere Seite ein"),
          w.doc is not None and w.doc.page_count == (1 if not doc else n0 + 1), "%s -> %s" % (n0, w.doc.page_count if w.doc else None))
    w.modified = False
    w.close()
    w.deleteLater()
    QTest.qWait(100)


def lang_run(lang):
    for design in ("lime", "pink"):
        for doc in (None, SHORT, LONG):
            one(design, lang, doc)


lang_run("de")
theme.set_language("en")
theme.install_language_hooks(app)
lang_run("en")
print("\n%d Verstösse" % len(FAILS))
ok = sum(1 for _, r in RESULTS if r)
print("%d/%d Tests bestanden" % (ok, len(RESULTS)))
sys.exit(0 if RESULTS and all(r for _, r in RESULTS) else 1)
