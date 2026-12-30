# -*- coding: utf-8 -*-
"""Führt alle Tests aus.  Aufruf (im Projektordner):  .venv\\Scripts\\python.exe tests\\run_all.py

Ab 2.0 laufen alle PDF-Operationen im isolierten PDF-Dienst (Sandbox). Ohne gehärtete Engine
(engine-build.lock.json + installiertes Wheel) melden die Tests das ausdrücklich (nur Entwicklungsnachweis).
Unter Windows prüft architecture_test/review_test die echte AppContainer-Sandbox; unter Linux ab 2.1.0 die
Linux-Sandbox (Namensräume, pivot_root, seccomp, Landlock, cgroup v2; linux_sandbox_test.py). Ohne cgroup v2 (z. B.
Prüfumgebung mit cgroup-v1-Hybrid) nur mit PDFEDITOR_DEV_OHNE_CGROUP=1 – die cgroup-Prüfungen sind dann
ausdrücklich ÜBERSPRUNGEN, nie «bestanden». Windows-spezifische Nachweise: siehe docs/AENDERUNGEN_2.0.0.md.
"""
import os
import re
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
         "deps_test.py", "qt_test.py", "design_test.py", "header_test.py", "persist_test.py", "pill_test.py", "pill_resize_test.py", "design_function_test.py", "language_test.py", "english_test.py", "english_texts_test.py", "shortcuts_test.py", "textedit_protect_test.py", "textedit_line_test.py", "fuenf_test.py", "vorabversion_test.py", "schrift_textfeld_test.py", "titelleiste_test.py", "dunkle_seiten_test.py", "seitenvorschau_test.py", "kacheln_mitte_test.py", "pillbox_test.py", "ntext_umbruch_test.py", "bild_bereinigen_test.py", "streams_test.py", "dll_test.py", "harfbuzz_test.py", "update_check_test.py",
         "v202_test.py", "textinline_test.py", "reboot_resistance_test.py", "editing_regression_test.py",
         "linux_sandbox_test.py",            # ab 2.1.0: Linux-/NixOS-Sandbox (unter Windows: nur übersprungen)
         "nixos_vm_test.py",                 # ab 2.1.0: Befunde vom ersten Start auf einer NixOS-VM
         "v210_text_test.py",                # ab 2.1.0: Tabulatoren, Schrift übernehmen, Direkteingabe, leere Felder
         "wx_test.py",                       # ab 2.1.1: W^X auch ohne MDWE (RW -> RX gesperrt)
         "cve_82035_test.py",
         "installer_test.py",                # ab 2.1.2: install.sh/uninstall.sh (Zielprüfung, Signaturpflicht, Rollback)                # ab 2.1.1: PyMuPDF-Kommandozeile (CVE-2026-82035)
         "textblocks_perf_test.py",          # ab 2.1.1: Textgruppierung ohne quadratische Laufzeit, Grenzen
         "malicious_pdf_test.py",            # ab 2.1.1: manipulierte PDFs gegen den echten Dienst
         "v212_test.py",                     # ab 2.1.2: Aktionsketten, ToUnicode, Quellmodus, text_status
         "functional_audit_test.py"]         # ab 2.1.2 (Phase 5): Speichern, Rückgängig, Kompatibilität, Stabilität
failed, skipped_only, summary = [], [], []
# ab 2.1.2: eigene Ausgabe ebenfalls UTF-8 (umgeleitet in eine Datei gilt sonst cp1252 -> Abbruch an «–»/«✓»)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_ENV = dict(os.environ, PYTHONIOENCODING="utf-8")    # ab 2.1.2: Windows-Konsole (cp1252) bricht sonst an «✓» ab
_RESULT = re.compile(r"^(\d+)/(\d+) Tests bestanden(?:, (\d+) übersprungen)?")
tot_ok = tot_n = tot_skip = 0
for t in TESTS:
    print("\n" + "=" * 70 + "\n" + t + "\n" + "=" * 70, flush=True)
    t0 = time.time()
    # ab 2.1.2: Ausgabe mitlesen, damit bestandene, fehlgeschlagene und ÜBERSPRUNGENE Prüfungen getrennt gezählt
    # werden (vorher galt eine Datei, die nur übersprang, als «ok»)
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, t)], env=_ENV, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    counts = None
    for line in proc.stdout:
        sys.stdout.write(line)
        m = _RESULT.match(line.strip())
        if m:
            counts = (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))
    rc = proc.wait()
    ok_n, n, sk = counts or (0, 0, 0)
    tot_ok, tot_n, tot_skip = tot_ok + ok_n, tot_n + n, tot_skip + sk
    if rc == 3 and n == 0 and sk:
        state = "ÜBERSPRUNGEN (nichts ausgeführt)"
        skipped_only.append(t)
    elif rc == 0 and counts and n:
        state = "ok"
    else:
        state = "FEHLGESCHLAGEN"
        failed.append(t)
    summary.append("%-28s %-34s %4d/%-4d bestanden, %d übersprungen (%.0f s)" % (t, state, ok_n, n, sk,
                                                                                time.time() - t0))
print("\n" + "\n".join(summary))
print("\nGESAMT: %d/%d Prüfungen bestanden, %d übersprungen (übersprungene zählen nicht als bestanden)"
      % (tot_ok, tot_n, tot_skip))
if skipped_only:
    print("Ganz übersprungen (auf dieser Plattform nicht ausführbar): " + ", ".join(skipped_only))
print("ERGEBNIS:", "alle ausgeführten Tests bestanden" if not failed else "fehlgeschlagen: " + ", ".join(failed))
sys.exit(1 if failed else 0)
