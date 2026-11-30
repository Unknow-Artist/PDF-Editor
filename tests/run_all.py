# -*- coding: utf-8 -*-
"""Führt alle Tests aus.  Aufruf (im Projektordner):  .venv\\Scripts\\python.exe tests\\run_all.py"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = ["security_test.py", "function_test.py", "pages_test.py", "boxes_test.py", "objects_test.py", "hardening_test.py",
         "redaction_test.py", "review_test.py", "textredact_test.py", "deps_test.py",
         "qt_test.py"]
failed = []
for t in TESTS:
    print("\n" + "=" * 70 + "\n" + t + "\n" + "=" * 70, flush=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, t)])
    if r.returncode != 0:
        failed.append(t)
print("\nERGEBNIS:", "alle Tests bestanden" if not failed else "fehlgeschlagen: " + ", ".join(failed))
sys.exit(1 if failed else 0)
