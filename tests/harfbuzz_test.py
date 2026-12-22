# -*- coding: utf-8 -*-
"""
Tests 2.0.1 (Phase 4): HarfBuzz-Version, Schriftpfade und gemessene Erreichbarkeit von HarfBuzz im PDF-Dienst.

- Lock-Datei der gehärteten Engine: HarfBuzz 13.1.1 mit den geforderten Korrekturen (per git merge-base beim Bau
  geprüft), andere Dokumentarten als PDF nicht übersetzt.
- Messung mit gdb (Haltepunkte auf den HarfBuzz-Einstiegen der Engine): Eingebettete, viele, beschädigte, grosse
  und Benutzerschriften dürfen HarfBuzz NICHT erreichen; nur der HTML-Satz für neu erzeugte Rich-Text-Anmerkungen
  (eingebaute Schriften) tut das. Ohne gdb wird die Messung ausdrücklich als «nicht gemessen» gemeldet (FEHLER).
Nur selbst erzeugte Testdaten. Aufruf: python tests/harfbuzz_test.py
"""
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-hb-")
ts.allow_dev_engine()

LOCK = os.path.join(ts.ROOT, "engine-build.lock.json")
print("\n== Gebaute Engine (Lock) ==")
import enginelock  # noqa: E402  (ab 2.1.0: Eintrag der laufenden Plattform; Windows unverändert)
lock = (enginelock.select(json.load(open(LOCK, encoding="utf-8"))) or {}) if os.path.exists(LOCK) else {}
hb = next((t for t in lock.get("thirdparty", []) if t.get("name") == "HarfBuzz"), {})
check("HarfBuzz in der gebauten Engine: 13.1.1", hb.get("version") == "13.1.1", hb.get("version"))
fixes = (lock.get("thirdparty_required_fixes") or {}).get("thirdparty/harfbuzz", {})
check("HarfBuzz-Korrekturen (AIKIDO-2026-10356/-10381) im Bau verlangt und geprüft",
      {"7b7d54e33b8b74a2a146971c3449bd9e6b76cfa6", "708bf4a0c80b9f323c9a1c8ec00ff9c2cb429b1f",
       "2c99665d859dfa18046380622e6bf0f3958cf01e", "91085cd9904aaba9b529f3e3ffaa6da4bcb7f89f"} <= set(fixes),
      sorted(fixes))
ov = (lock.get("submodule_overrides") or {}).get("thirdparty/harfbuzz", {})
check("Artifex-Umbenennung als geprüfter Patch angewendet", ov.get("patch", "").endswith("HB-ARTIFEX-001-symbol-rename.patch")
      and len(ov.get("patch_sha256", "")) == 64, ov.get("patch"))
other = (lock.get("check") or {}).get("other_types", {})
check("Andere Dokumentarten als PDF in der Engine abgelehnt", other and all(v == "abgelehnt" for v in other.values()),
      other)

print("\n== Gemessene Erreichbarkeit (gdb) ==")
gdb = shutil.which("gdb")
probe = os.path.join(ts.HERE, "hb_reach_probe.py")
if sys.platform == "win32":
    ts.skip("Messung der HarfBuzz-Erreichbarkeit (gdb)", "nur unter Linux messbar – Ergebnis siehe "
            "docs/nachweise/2.0.1/harfbuzz-erreichbarkeit.txt (gleiche Quellen); unter Windows NICHT gemessen")
elif not gdb:
    check("Messung mit gdb durchgeführt", False, "gdb nicht vorhanden – Erreichbarkeit NICHT gemessen")
else:
    script = os.path.join(_WORK, "hb.gdb")
    with open(script, "w") as f:
        f.write("set pagination off\nset breakpoint pending on\nset print thread-events off\n"
                "break fzhb_shape_plan_execute\ncommands\nsilent\nprintf \"HBHIT shape\\n\"\ncontinue\nend\n"
                "break fzhb_face_create\ncommands\nsilent\nprintf \"HBHIT face\\n\"\ncontinue\nend\nrun\nquit\n")
    r = subprocess.run([gdb, "-q", "-batch", "-x", script, "--args", sys.executable, "-I", probe, ts.ROOT],
                       capture_output=True, text=True, timeout=900)
    cur, hits, ends = None, {}, {}
    for ln in r.stdout.splitlines():
        m = re.match(r"@@ BEGIN (.*)$", ln)
        if m:
            cur = m.group(1)
            hits[cur] = 0
            continue
        m = re.match(r"@@ END (.*?) (ok|Ausnahme .*)$", ln)
        if m:
            ends[m.group(1)] = m.group(2)
            cur = None
            continue
        if ln.startswith("HBHIT") and cur:
            hits[cur] += 1
    with open(os.path.join(ts.ROOT, "docs", "nachweise", "2.0.1", "harfbuzz-erreichbarkeit.txt"), "w", encoding="utf-8") as f:
        f.write("Messung HarfBuzz-Erreichbarkeit (gdb, Haltepunkte fzhb_shape_plan_execute/fzhb_face_create)\n")
        for k in hits:
            f.write("%-62s Treffer: %3d   Ergebnis: %s\n" % (k, hits[k], ends.get(k, "?")))
    check("Messung vollständig (alle Szenarien beendet)", "@@ FERTIG" in r.stdout and len(ends) == len(hits) >= 8,
          ends)
    for k in hits:
        if k == "Rich-Text-Anmerkung neu erzeugt":
            check("Gemessen: HarfBuzz nur im HTML-Satz neuer Rich-Text-Anmerkungen (eingebaute Schriften)",
                  hits[k] > 0, hits[k])
        else:
            check("Gemessen: kein HarfBuzz – %s" % k, hits[k] == 0, "%d Treffer, %s" % (hits[k], ends.get(k)))
    check("Beschädigte Schriften: kontrolliert abgewiesen oder dargestellt (kein Absturz)",
          r.returncode == 0 and "SIGSEGV" not in r.stdout + r.stderr, r.returncode)

print("\n== Quelltext: keine Story/HTML-Ausgabe im Programm ==")
srcs = "".join(open(os.path.join(ts.ROOT, f), encoding="utf-8").read() for f in
               ("engine.py", "service.py", "textengine.py", "boxes.py", "formula.py"))
check("Programm erzeugt keine Rich-Text-Anmerkungen und keinen HTML-Satz",
      not re.search(r"richtext\s*=\s*True|Story\(|insert_htmlbox|add_freetext_annot\([^)]*rich", srcs))

sys.exit(ts.finish(_WORK))
