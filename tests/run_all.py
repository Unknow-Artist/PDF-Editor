# -*- coding: utf-8 -*-
"""Führt alle Tests aus.  Aufruf (im Projektordner):  .venv\\Scripts\\python.exe tests\\run_all.py

Ab 2.0 laufen alle PDF-Operationen im isolierten PDF-Dienst (Sandbox). Ohne gehärtete Engine
(engine-build.lock.json + installiertes Wheel) melden die Tests das ausdrücklich (nur Entwicklungsnachweis).
Unter Windows prüft architecture_test/review_test die echte AppContainer-Sandbox; unter Linux die
Entwicklungs-Sandbox (Namensräume, Landlock). Windows-spezifische Nachweise: siehe docs/AENDERUNGEN_2.0.0.md.
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# Quellmodus unter Windows: Der PDF-Dienst läuft im AppContainer und braucht Leserecht (RX) auf Python/Quelltext.
# Im fertigen Programm vergibt build.py dieses Recht auf den Programmordner; aus dem Quelltext heraus fehlt es,
# und der Dienst startet nicht. Einmalig vor allen Tests nachholen (nur Lesen/Ausführen; im fertigen Programm und
# ausserhalb von Windows wirkungslos). Siehe sandbox.grant_source_mode_read_access.
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
try:
    import sandbox
    _granted = sandbox.grant_source_mode_read_access()
    if _granted:
        print("AppContainer-Leserecht (RX) für Quellmodus gesetzt auf: " + ", ".join(_granted), flush=True)
except Exception as _ex:                                         # Prüfstand darf hieran nicht scheitern
    print("Hinweis: AppContainer-Leserecht konnte nicht gesetzt werden (%s)" % _ex, flush=True)

TESTS = ["architecture_test.py", "security_test.py", "function_test.py", "pages_test.py", "boxes_test.py",
         "objects_test.py", "hardening_test.py", "redaction_test.py", "review_test.py", "textredact_test.py",
         "deps_test.py", "qt_test.py", "streams_test.py", "dll_test.py", "harfbuzz_test.py", "update_check_test.py",
         "v202_test.py", "textinline_test.py", "reboot_resistance_test.py", "editing_regression_test.py"]
failed, summary = [], []
for t in TESTS:
    print("\n" + "=" * 70 + "\n" + t + "\n" + "=" * 70, flush=True)
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.join(HERE, t)])
    summary.append("%-22s %s (%.0f s)" % (t, "ok" if r.returncode == 0 else "FEHLGESCHLAGEN", time.time() - t0))
    if r.returncode != 0:
        failed.append(t)
print("\n" + "\n".join(summary))
print("\nERGEBNIS:", "alle Tests bestanden" if not failed else "fehlgeschlagen: " + ", ".join(failed))
sys.exit(1 if failed else 0)
