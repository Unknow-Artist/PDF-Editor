# -*- coding: utf-8 -*-
"""
Gemeinsame Hilfen für die Tests (ab 2.0).

Architektur: Die Oberfläche (pdf_editor.py) lädt die PDF-Engine nicht; alles läuft im isolierten PDF-Dienst.
Die Tests sind aber ein PRÜFSTAND ausserhalb des Programms: Sie erzeugen eigene, harmlose Test-PDFs und prüfen
die Ergebnisse (gespeicherte Dateien, Dokumentstand des Dienstes) mit PyMuPDF. Dazu wird – NUR im Testprozess
und NACHDEM die Oberfläche geladen ist – die Importsperre der Oberfläche wieder entfernt (engine()).

Dass die Oberfläche selbst die Engine nie lädt, prüft tests/architecture_test.py in einem eigenen Prozess
ohne diese Hilfe (dort bleibt die Sperre aktiv, und sys.modules wird nach einem vollständigen Ablauf geprüft).
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Unter Windows findet das unsichtbare Testfenster sonst nicht immer Schriften: Jeder Buchstabe wird dann ein breites
# Kästchen und die Prüfungen zur Anordnung messen falsche Breiten.
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
# ab 2.1.2: Ausgabe immer UTF-8 – unter Windows (Konsole cp1252) brachen Tests sonst an «✓», «⚠», «→» mit
# UnicodeEncodeError ab, bevor ihr Ergebnis gezählt war.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

RESULTS = []


def peak_rss_kb():
    """Höchster Speicherbedarf dieses Prozesses in KiB (Linux: ru_maxrss; Windows: PeakWorkingSetSize)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(pmc)
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi = ctypes.WinDLL("psapi")
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            raise OSError("GetProcessMemoryInfo")
        return pmc.PeakWorkingSetSize // 1024
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
SKIPPED = []


def _editable_test_documents():
    """
    Prüfstand (ab 2.0.2): Die Test-PDFs liegen im Temp-Ordner und enthalten teils ABSICHTLICH aktive Inhalte –
    die geschützte Ansicht würde darum jede Bearbeitung sperren. Für die Funktions- und Sicherheitstests der
    Bearbeitung gilt sie hier als ausdrücklich freigegeben (wie nach «Bearbeitung aktivieren»). Die Regeln der
    geschützten Ansicht selbst prüft tests/v202_test.py mit den ECHTEN Funktionen (protectedview._real_reasons),
    tests/architecture_test.py prüft sie in einem eigenen Prozess ohne diese Hilfe.
    """
    import protectedview
    if not hasattr(protectedview, "_real_reasons"):
        protectedview._real_reasons = protectedview.reasons
        protectedview.reasons = lambda *a, **k: []


_editable_test_documents()


def _offscreen_windows_clipboard():
    """
    Prüfstand unter Windows (ab 2.1.2): Mit QT_QPA_PLATFORM=offscreen schreiben die Tests in Qts INTERNE
    Zwischenablage; das Programm liest unter Windows aber die echte Win32-Zwischenablage (clipimg._windows_clipboard)
    – die Tests prüften dort also gar nicht das Einfügen, sondern was zufällig in der Zwischenablage des Benutzers
    lag. Hier liefert die Win32-Lesefunktion deshalb die kodierten Bytes der Test-Zwischenablage (wie Windows das
    Format «PNG»). Den echten Win32-Weg prüft tests/v212_test.py (nur mit PDFEDITOR_TEST_WIN_CLIPBOARD=1, weil er die
    Zwischenablage des Benutzers überschreibt; sonst ausdrücklich ÜBERSPRUNGEN).
    """
    if sys.platform != "win32" or os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        return
    import clipimg

    def from_test_clipboard():
        from PySide6.QtGui import QGuiApplication
        return clipimg.mime_image(QGuiApplication.clipboard().mimeData())
    clipimg._windows_clipboard = from_test_clipboard


_offscreen_windows_clipboard()


def _isolated_settings():
    """
    Ab 2.1.2: Einstellungen des Prüfstands in einer eigenen INI-Datei im Temp-Ordner statt in den echten
    Einstellungen des Benutzers (Windows: Registry HKCU\\Software\\Timo\\PDF Editor). Vorher lasen die Tests die
    Einstellungen des Benutzers mit (z. B. «Alle PDFs in geschützter Ansicht öffnen» -> v202_test scheiterte) und
    schrieben hinein (zuletzt geöffnete Dateien, Schalter). Muss vor dem Import von pdf_editor laufen.
    """
    try:
        import PySide6.QtCore as qc
    except ImportError:
        return
    if getattr(qc.QSettings, "_pdfeditor_test", False):
        return
    folder = tempfile.mkdtemp(prefix="pdfeditor-settings-")
    real = qc.QSettings

    class TestSettings(real):
        _pdfeditor_test = True

        def __init__(self, *args, **kw):
            if len(args) == 2 and not kw and all(isinstance(a, str) for a in args):
                super().__init__(os.path.join(folder, "%s-%s.ini" % args), real.Format.IniFormat)
            else:
                super().__init__(*args, **kw)
    qc.QSettings = TestSettings


_isolated_settings()


def skip(name, why):
    """Ausdrücklich NICHT ausgeführt (z. B. nur unter Linux/Windows möglich) – zählt nie als bestanden."""
    SKIPPED.append(name)
    print("SKIP", str(name).ljust(58), why, flush=True)


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("OK  " if cond else "FAIL"), str(name).ljust(58), str(info)[:300], flush=True)
    return bool(cond)


def finish(work=None):
    ok = sum(1 for _, r in RESULTS if r)
    print("\n%d/%d Tests bestanden%s" % (ok, len(RESULTS), (", %d übersprungen" % len(SKIPPED)) if SKIPPED else ""))
    if work:
        import shutil
        shutil.rmtree(work, ignore_errors=True)
    if not RESULTS and SKIPPED:
        return 3                  # ab 2.1.2: nichts ausgeführt, nur übersprungen – weder bestanden noch fehlgeschlagen
    return 0 if RESULTS and all(r for _, r in RESULTS) else 1


def workdir(prefix="pdfeditor-test-"):
    d = tempfile.mkdtemp(prefix=prefix)
    os.chdir(d)
    return d


def engine_info():
    """Welche PDF-Engine ist installiert? (in einem eigenen Prozess gelesen – lädt hier nichts)"""
    import subprocess
    r = subprocess.run([sys.executable, "-I", "-c",
                        "import pymupdf,json;print(json.dumps([pymupdf.VersionBind,pymupdf.VersionFitz]))"],
                       capture_output=True, text=True, timeout=60)
    import json
    try:
        bind, fitz = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return None, None
    return bind, fitz


def allow_dev_engine():
    """
    Entwicklung: Läuft die Test-Umgebung mit der Standard-Engine von PyPI (mit PDF-JavaScript, ohne den
    MuPDF-1.28.7-Fix), muss das ausdrücklich erlaubt werden (sonst startet der Dienst – richtig – nicht).
    Mit der gehärteten Engine (tools/build_pymupdf.py) wird nichts erlaubt.
    """
    bind, fitz = engine_info()
    if fitz != "1.28.7":
        os.environ["PDFEDITOR_ALLOW_JS_ENGINE"] = "1"
        print("WARNUNG: Tests laufen mit NICHT gehärteter PDF-Engine (MuPDF %s) – nur Entwicklungsnachweis. "
              "Für den Freigabenachweis die gehärtete Engine installieren (tools/build_pymupdf.py)." % fitz,
              flush=True)
    return fitz


def engine():
    """NUR Prüfstand: Importsperre der Oberfläche im Testprozess aufheben und PyMuPDF laden."""
    import security as sec
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, sec._EngineImportBlocker)]
    import pymupdf
    try:
        pymupdf.TOOLS.mupdf_display_errors(False)
        pymupdf.TOOLS.mupdf_display_warnings(False)
    except Exception:
        pass
    _open_pdfs_in_memory(pymupdf)
    return pymupdf


def _open_pdfs_in_memory(pymupdf):
    """
    Prüfstand unter Windows (ab 2.1.2): fz.open("datei.pdf") behält die Datei offen (ohne FILE_SHARE_DELETE). Öffnet
    ein Test eine Datei zum Nachprüfen und speichert das Programm danach erneut darüber, verweigert Windows das
    Ersetzen – richtig, das Programm meldet «in einem anderen Programm geöffnet» –, und die Tests scheiterten bzw.
    blieben am Hinweisfenster hängen. Darum liest der Prüfstand PDF-Dateien in den Speicher. Nur im Testprozess.
    """
    if sys.platform != "win32" or getattr(pymupdf, "_pdfeditor_mem_open", False):
        return
    orig = pymupdf.open

    def mem_open(*args, **kw):
        if len(args) == 1 and not kw and isinstance(args[0], (str, os.PathLike)) \
                and str(args[0]).lower().endswith(".pdf") and os.path.isfile(args[0]):
            with open(args[0], "rb") as f:
                return orig(stream=f.read(), filetype="pdf")
        return orig(*args, **kw)
    pymupdf.open = mem_open
    pymupdf._pdfeditor_mem_open = True
    pymupdf._pdfeditor_file_open = orig


def open_file(path):
    """PDF vom Datenträger öffnen (nicht in den Speicher) – nötig für inkrementelles Speichern (ab 2.1.2)."""
    import pymupdf
    return getattr(pymupdf, "_pdfeditor_file_open", pymupdf.open)(path)


def snap(win):
    """Aktueller Dokumentstand des Dienstes (letzter bestätigter Stand) als PyMuPDF-Dokument (Prüfstand)."""
    import pymupdf
    if not win.checkpoint:
        return None
    return pymupdf.open(stream=bytes(win.checkpoint), filetype="pdf")


def quiet_messageboxes(log=None):
    """QMessageBox-Aufrufe protokollieren statt anzeigen (Antwort auf Fragen: Ja)."""
    from PySide6.QtWidgets import QMessageBox
    log = [] if log is None else log
    for n in ("warning", "critical", "information"):
        setattr(QMessageBox, n, staticmethod(
            lambda *a, _n=n, **k: log.append((_n, a[2] if len(a) > 2 else "")) or QMessageBox.Ok))
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    return log


def pill_gaps(w):
    """Pillen-Designs: (Abstand oben, Abstand unten) in Pixeln. Oben: Unterkante der Menüschrift (Grundlinie) bis Oberkante der
    Dokument-Pille; unten: Unterkante der Dokument-Pille bis zur Trennlinie (Oberkante des Arbeitsbereichs).
    Gemessen an einem Bild des Fensters, bis zur sichtbaren Schrift. Ab 2.2.0 skalierungsfest: Bei Windows-Skalierung
    (z. B. 150 %) hat das Bild mehr Bildpunkte als das Fenster logische Punkte; gemessen wird in Bildpunkten, das
    Ergebnis in logischen Punkten (vorher wurden beide Einheiten vermischt – der Test schlug nur dort fehl)."""
    from PySide6.QtCore import QPoint
    img = w.grab().toImage()
    k = img.devicePixelRatio() or 1.0
    mb = w.menuBar()
    acts = [a for a in mb.actions() if a.isVisible()]
    g = mb.actionGeometry(acts[0])
    org = mb.mapTo(w, QPoint(0, 0))
    x0, x1 = org.x() + g.x() + int(g.width() * 0.45), org.x() + g.right() - 3        # ohne den unterstrichenen Anfangsbuchstaben
    px = lambda v: int(round(v * k))                                                 # noqa: E731
    bg = img.pixelColor(px(org.x() + g.x() + 1), px(org.y() + 1))
    last = None
    for y in range(px(org.y()), px(org.y() + mb.height())):
        for x in range(px(x0), px(x1)):
            c = img.pixelColor(x, y)
            if abs(c.red() - bg.red()) + abs(c.green() - bg.green()) + abs(c.blue() - bg.blue()) > 120:
                last = y
                break
    pill = w.cw["name"].parentWidget()
    top = pill.mapTo(w, QPoint(0, 0)).y()
    bottom = top + pill.height()
    sep = w.main_split.mapTo(w, QPoint(0, 0)).y()
    return int(round(top - (last + 1) / k)), sep - bottom
