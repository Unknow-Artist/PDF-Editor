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

RESULTS = []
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
    return pymupdf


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
