# -*- coding: utf-8 -*-
"""
Empirische Ermittlung der seccomp-Positivliste des PDF-Dienstes (ab 2.1.0, nur Linux, nur Entwicklung).

Führt die Testreihe (Standard: tests/run_all.py) unter «strace -f -ff» aus und wertet NUR die Dienst-Prozesse aus:
  - Wächter: der Prozess, der pdf_service.py (bzw. PDF-Editor-Dienst) startet, ab seinem letzten Einrichtungsschritt
    (prctl PR_SET_SECCOMP bzw. landlock_restrict_self),
  - Dienst: dessen per fork erzeugtes Kind (PID 1 im eigenen PID-Namensraum) und alle seine Threads, ab dem letzten
    Einrichtungsschritt vor seccomp (prctl PR_SET_SECCOMP, ohne Filter PR_SET_MDWE).
Ergebnis: JSON mit den Systemaufrufen (und Häufigkeiten) je Rolle sowie allen Abbrüchen durch SIGSYS (= Aufruf,
der in der Positivliste fehlt; mit dem auslösenden Aufruf). Mit gesetztem Filter dient das Werkzeug als Nachweis
(keine SIGSYS, alle beobachteten Aufrufe in der Liste); ohne Filter (nur lokal, Quelltext angepasst) zur Ermittlung.

Aufruf:  PDFEDITOR_DEV_OHNE_CGROUP=1 python tools/seccomp_trace.py [--out datei.json] [-- tests/x.py ...]
Voraussetzung: strace.
"""
import argparse
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYSCALL = re.compile(r"^(?:\d+\s+)?([a-z_0-9]+)\(")
CLONE_RET = re.compile(r"^(?:\d+\s+)?(clone3?|fork|vfork)\((.*)\)\s+=\s+(\d+)")
SERVICE_EXEC = re.compile(r'execve\("[^"]*",\s*\[[^\]]*(pdf_service\.py|PDF-Editor-Dienst)')
MARK_SERVICE = re.compile(r"prctl\((PR_SET_SECCOMP|PR_SET_MDWE|0x41)\b")
MARK_WAITER = re.compile(r"prctl\(PR_SET_SECCOMP\b|landlock_restrict_self\(")


def lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def after_last(ls, rx):
    idx = [i for i, ln in enumerate(ls) if rx.search(ln)]
    return ls[idx[-1] + 1:] if idx else None


def analyse(tdir):
    files = {int(n.rsplit(".", 1)[1]): os.path.join(tdir, n) for n in os.listdir(tdir) if n.startswith("t.")}
    content = {pid: lines(p) for pid, p in files.items()}
    roles = collections.defaultdict(collections.Counter)
    sigsys, services = [], 0

    def children(ls, threads):
        out = []
        for ln in ls:
            m = CLONE_RET.match(ln)
            if m and (("CLONE_THREAD" in m.group(2)) == threads):
                out.append(int(m.group(3)))
        return out

    def count(role, ls):
        for ln in ls:
            m = SYSCALL.match(ln)
            if m:
                roles[role][m.group(1)] += 1
            if "killed by SIGSYS" in ln:
                prev = [x for x in ls[:ls.index(ln)] if SYSCALL.match(x)][-1:]
                sigsys.append({"rolle": role, "aufruf": prev[0][:200] if prev else "?"})

    for pid, ls in content.items():
        if not any(SERVICE_EXEC.search(ln) for ln in ls[:400]):
            continue
        services += 1
        kids = children(ls, threads=False)
        tail = after_last(ls, MARK_WAITER)
        if tail is not None:
            count("waechter", tail)
        for kid in kids[:1]:
            kls = content.get(kid, [])
            ktail = after_last(kls, MARK_SERVICE)
            if ktail is None:
                continue
            count("dienst", ktail)
            for tid in children(ktail, threads=True):
                count("dienst", content.get(tid, []))
    return {"dienst_starts": services,
            "dienst": dict(sorted(roles["dienst"].items())),
            "waechter": dict(sorted(roles["waechter"].items())),
            "sigsys": sigsys}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--out", default=None, help="Ergebnis als JSON speichern")
    ap.add_argument("--keep", action="store_true", help="strace-Dateien behalten")
    ap.add_argument("tests", nargs="*", help="Testskripte (Standard: tests/run_all.py)")
    a = ap.parse_args()
    if not sys.platform.startswith("linux") or not shutil.which("strace"):
        sys.exit("Nur unter Linux mit strace.")
    tdir = tempfile.mkdtemp(prefix="pdfeditor-strace-")
    tests = a.tests or [os.path.join(ROOT, "tests", "run_all.py")]
    for t in tests:
        subprocess.run(["strace", "-f", "-ff", "-qq", "-s", "64", "-o", os.path.join(tdir, "t"),
                        sys.executable, t], cwd=ROOT)
    res = analyse(tdir)
    res["tests"] = [os.path.relpath(t, ROOT) for t in tests]
    txt = json.dumps(res, indent=1, ensure_ascii=False)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(txt + "\n")
    print(txt)
    if not a.keep:
        shutil.rmtree(tdir, ignore_errors=True)
    else:
        print("strace-Dateien: %s" % tdir, file=sys.stderr)
    sys.exit(1 if res["sigsys"] else 0)


if __name__ == "__main__":
    main()
