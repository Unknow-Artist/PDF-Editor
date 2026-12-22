# -*- coding: utf-8 -*-
"""
Nachweis: Eine bösartige PDF kann aus dem isolierten PDF-Dienst heraus den Rechner NICHT neu starten oder
herunterfahren.

Statt echter Schadsoftware zu schreiben (die den PC neu startet), prüft dieser Test – wie es für Sandboxes
üblich und sicher ist – dass dem Dienst GENAU DIE RECHTE FEHLEN, die ein Neustart bräuchte. Es wird KEINE
Herunterfahren-Funktion aufgerufen (kein ExitWindowsEx, kein InitiateSystemShutdown, kein shutdown.exe) und der
Rechner wird nie neu gestartet.

Ein Neustart/Herunterfahren unter Windows braucht eines von beidem:
  (a) ein Shutdown-Privileg im Prozess-Token (SeShutdownPrivilege lokal, SeRemoteShutdownPrivilege aus der Ferne)
      und einen Aufruf von ExitWindowsEx/InitiateSystemShutdown, ODER
  (b) den Start von shutdown.exe (ein Kindprozess).
Der Dienst entfernt beim Start alle Privilegien ausser SeChangeNotify (strip_privileges) und sperrt Kindprozesse
(CHILD_PROCESS_POLICY). Beide Wege sind damit zu. Ein Privileg, das nicht im Token ist, lässt sich auch nicht
aktivieren (AdjustTokenPrivileges aktiviert nur bereits vorhandene Privilegien).

Diese Schutzrechte sind in 2.0.1 und 2.0.2 identisch (gleiche Werte in sandbox.py), der Nachweis gilt für beide.

Unter Linux wird die bauliche Vorgabe geprüft (Konfiguration) sowie die Entwicklungs-Sandbox (no_new_privs,
Kindprozess-Sperre). Der echte Windows-Nachweis am laufenden Dienst steht in SECURITY_TESTPLAN_WINDOWS.md (W-REBOOT)
und ist Teil des Selbsttests (`PDF-Editor.exe --sandbox-diagnose`, Prüfungen «Kein Shutdown-Privileg …» und
«shutdown.exe nicht startbar …»).

Aufruf: python tests/reboot_resistance_test.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-reboot-")
import sandbox  # noqa: E402
ROOT = ts.ROOT

WIN = sys.platform == "win32"

print("\n== Bauliche Vorgabe (plattformunabhängig, gilt für 2.0.1 und 2.0.2) ==")
cfg = sandbox.reboot_vector_config()
check("Dienst-Token erlaubt NUR SeChangeNotifyPrivilege (kein Shutdown-Privileg)",
      cfg["allowed_privileges"] == ["SeChangeNotifyPrivilege"] and not cfg["shutdown_privilege_allowed"], cfg)
check("Shutdown-Privilegien sind als solche erfasst und NICHT in der Positivliste",
      sandbox.SHUTDOWN_PRIVILEGES == {"SeShutdownPrivilege", "SeRemoteShutdownPrivilege"}
      and not (sandbox.ALLOWED_PRIVILEGES & sandbox.SHUTDOWN_PRIVILEGES))
check("Kindprozess-Sperre aktiv (shutdown.exe wäre ein Kindprozess)",
      cfg["child_process_blocked"] and cfg["child_policy_attr"], cfg)

import re  # noqa: E402

print("\n== Quelltext: kein Herunterfahren-AUFRUF im PROGRAMM ==")
# Das Programm (Oberfläche + Dienst + Engine-Hülle) darf keine Windows-Herunterfahren-Funktion AUFRUFEN und
# shutdown.exe nicht starten. Geprüft wird auf echte Aufrufe (Name gefolgt von «(»), Kommentarzeilen werden
# ausgeklammert – sandbox.py NENNT diese Namen bewusst in Kommentaren, um zu erklären, was NICHT getan wird.
BAD = ("ExitWindowsEx", "InitiateSystemShutdownW", "InitiateSystemShutdownExW", "InitiateSystemShutdown",
       "NtShutdownSystem", "LockWorkStation", "SetSuspendState")
SKIP_DIRS = {"tests", ".git", ".venv", ".venv-engine", "dist", "build", "output", "__pycache__",
             "engine-dist", "docs"}


def code_lines(path):
    """Zeilen ohne reine Kommentarzeilen (## … bzw. # …), damit erklärende Kommentare nicht als Aufruf zählen."""
    out = []
    for ln in open(path, encoding="utf-8").read().splitlines():
        if ln.lstrip().startswith("#"):
            continue
        out.append(ln)
    return "\n".join(out)


def scan(predicate):
    hits = []
    for dp, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f.endswith(".py"):
                rel = os.path.relpath(os.path.join(dp, f), ROOT)
                for bad in predicate(code_lines(os.path.join(dp, f))):
                    hits.append("%s: %s" % (rel, bad))
    return hits


api_hits = scan(lambda t: [b for b in BAD if re.search(r"\b%s\s*\(" % b, t)])
check("Keine Herunterfahren-/Abmelde-Funktion im Programmcode AUFGERUFEN", not api_hits, api_hits)
SPAWN = r"(Popen|subprocess\.(run|call|check_output|check_call)|os\.system|os\.startfile|CreateProcess|ShellExecute|WinExec)"


def _shutdown_launch(t):
    # echte Startzeile: eine Start-Funktion UND «shutdown» in derselben Zeile (nicht bloss das Wort im Text)
    for ln in t.splitlines():
        if re.search(SPAWN, ln) and re.search(r"shutdown|logoff|/r\b|-r\b", ln, re.I):
            return ["%s" % ln.strip()[:60]]
    return []


sd_hits = scan(_shutdown_launch)
check("shutdown.exe wird im Programmcode nicht gestartet", not sd_hits, sd_hits)

if WIN:                                                         # pragma: no cover - nur Windows
    print("\n== Laufender Prozess (Windows) ==")
    import ctypes
    k32, adv, _ = sandbox._win()
    me = k32.GetCurrentProcess()
    # Hinweis: Dieser Test läuft NICHT im Dienst-Token, sondern im Testprozess. Er zeigt die Prüf-Logik; der
    # verbindliche Nachweis am echten Dienst-Token kommt aus dem Selbsttest / --sandbox-diagnose (W-REBOOT).
    res = sandbox.reboot_resistance_checks(k32, adv, me)
    for name, ok, detail in res:
        print("   [%s] %s (%s)" % ("OK" if ok else "??", name, detail))
    check("reboot_resistance_checks läuft und liefert beide Prüfungen", len(res) == 2)
else:
    print("\n== Linux-Sandbox (ab 2.1.0) ==")
    import json as _json  # noqa: E402
    import signal as _signal  # noqa: E402
    import seccompbpf  # noqa: E402
    allow = set(seccompbpf.SERVICE_POLICY["allow"])
    check("seccomp: reboot/kexec_load/kexec_file_load NICHT in der Positivliste (Aufruf beendet den Dienst)",
          not ({"reboot", "kexec_load", "kexec_file_load"} & allow))
    check("seccomp: Prozessstart gesperrt (fork/vfork/execve -> Fehler, clone nur Threads)",
          {"fork", "vfork", "execve", "execveat"} <= set(seccompbpf.SERVICE_POLICY["errno"])
          and seccompbpf.SERVICE_POLICY["clone_threads_only"])
    # Nachweis am laufenden, vollständig eingerichteten Dienst-Prüfling: reboot (mit ungültigen Werten – hätte selbst
    # ohne Sandbox keine Wirkung) wird von seccomp mit Prozessende beantwortet.
    _probe = os.path.join(ROOT, "tests", "sandbox_escape_probe.py")
    _canary = sandbox.make_canary()
    _p = sandbox.start_service([sandbox.source_python(), "-I", _probe, ROOT, "reboot", _canary])
    _data = b""
    while True:
        _b = os.read(_p.rfd, 65536)
        if not _b:
            break
        _data += _b
    _p.p.wait(30)
    _code = _p.p.returncode
    _p.kill()
    os.remove(_canary)
    _msgs = [_json.loads(x) for x in _data.decode().splitlines() if x.startswith("{")]
    check("Dienst-Prüfling in der echten Sandbox: reboot -> von seccomp beendet (kein Neustart)",
          _code == 128 + _signal.SIGSYS and _msgs == [{"aktion": "reboot", "bereit": True}], (_code, _msgs))
    # Im laufenden Dienst gelten zusätzlich no_new_privs und die Kindprozess-Sperre (siehe sandbox.inner_checks,
    # geprüft in architecture_test/security_test). Ein Neustart bräuchte CAP_SYS_BOOT bzw. den Start von
    # systemctl/reboot – beides ist mit no_new_privs + gesperrtem Programmstart nicht erreichbar.
    # Verlässlich und ohne Nebenwirkung prüfbar ist hier die bauliche Vorgabe (oben) – sie schliesst den
    # Neustart für beide Plattformen baulich aus; der verbindliche Windows-Nachweis am echten Dienst-Token
    # steht in SECURITY_TESTPLAN_WINDOWS.md (W-REBOOT) und im Selbsttest.
    check("Linux-Sandbox: Neustart baulich ausgeschlossen (kein Shutdown-Recht, Programmstart "
          "gesperrt); Windows-Nachweis am Dienst: Testplan W-REBOOT",
          not cfg["shutdown_privilege_allowed"] and cfg["child_process_blocked"])


sys.exit(ts.finish(_WORK))
