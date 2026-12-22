# -*- coding: utf-8 -*-
"""
Linux-/NixOS-Sandbox des PDF-Dienstes (ab 2.1.0). Unter Windows: alles übersprungen (dort gelten die
AppContainer-Tests; dieser Test ändert nichts an Windows).

A  seccomp-Programm: beide Architekturen übersetzbar, keine gefährlichen Aufrufe in der Positivliste
B  seccomp aktiv: verbotener Systemaufruf beendet den Prozess (SIGSYS), Sperren mit Fehlercode, Threads erlaubt
C  Echter Dienst: Mount-/PID-/Netz-/IPC-/UTS-/User-/cgroup-Namensraum wirksam – kein fremdes Dateisystem, keine
   fremden Prozesse, kein Netz; Prüfungen innen UND aussen
D  Nachweis: Schadcode IM Dienst (bösartige PDF mit Codeausführung) kann nichts – kein Dateizugriff ausserhalb,
   kein Netz, kein Reboot/Shutdown, kein Prozessstart, kein mount/ptrace/Kernelmodul (analog reboot_resistance_test)
E  cgroup v2: Prüflogik gegen ein nachgebautes cgroup-Dateisystem; echte Grenzen (Speicher greift) wenn verfügbar
F  dllguard/linuxpaths: Nix-Store-Pfade werden akzeptiert, Benutzer-/beschreibbare Pfade abgelehnt, ungültige
   ausdrückliche Angaben schliessen fail-closed
G  Oberfläche: Wayland bevorzugt, sichtbare Warnung unter X11
Aufruf: python tests/linux_sandbox_test.py   (ohne cgroup v2 nur mit PDFEDITOR_DEV_OHNE_CGROUP=1 – dann SKIP für E)
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check, skip  # noqa: E402
_WORK = ts.workdir("pdfeditor-linux-")
ROOT = ts.ROOT
LINUX = sys.platform.startswith("linux")

if not LINUX:
    skip("Linux-Sandbox (A–G)", "nur unter Linux – Windows: AppContainer-Tests")
    sys.exit(ts.finish(_WORK))

import client  # noqa: E402
import dllguard  # noqa: E402
import linuxgui  # noqa: E402
import linuxpaths  # noqa: E402
import sandbox  # noqa: E402
import seccompbpf  # noqa: E402

# =========================================================================
print("\n== A: seccomp-Programm ==")
DANGEROUS = {"mount", "umount2", "pivot_root", "unshare", "setns", "ptrace", "process_vm_readv", "process_vm_writev",
             "bpf", "perf_event_open", "init_module", "finit_module", "delete_module", "kexec_load",
             "kexec_file_load", "reboot", "swapon", "swapoff", "keyctl", "add_key", "request_key", "io_uring_setup",
             "io_uring_enter", "userfaultfd", "connect", "bind", "listen", "accept", "accept4", "sendto", "sendmsg",
             "kill", "tkill", "tgkill", "chroot", "mknod", "mknodat", "chmod", "fchmod", "fchmodat", "chown",
             "fchown", "fchownat", "setuid", "setgid", "setreuid", "setresuid", "setgroups", "execve", "execveat",
             "fork", "vfork", "clone3", "socket", "socketpair", "open_by_handle_at", "name_to_handle_at",
             "fanotify_init", "acct", "settimeofday", "clock_settime", "sethostname", "setdomainname",
             "quotactl", "syslog", "vhangup", "iopl", "ioperm", "modify_ldt", "lookup_dcookie", "move_pages",
             "migrate_pages", "mbind", "seccomp", "personality", "memfd_create", "pidfd_open", "pidfd_getfd",
             "unlink", "unlinkat", "rename", "renameat", "renameat2", "mkdir", "mkdirat", "rmdir", "link",
             "linkat", "symlink", "symlinkat", "truncate", "ftruncate"}
allowed = set(seccompbpf.SERVICE_POLICY["allow"])
check("Positivliste enthält keinen gefährlichen Systemaufruf", not (allowed & DANGEROUS), sorted(allowed & DANGEROUS))
check("Gemessene Liste ist Teil der Positivliste (Reserve getrennt dokumentiert)",
      set(seccompbpf.SERVICE_MEASURED) <= allowed and not (set(seccompbpf.SERVICE_MEASURED) & set(seccompbpf.SERVICE_RESERVE)))
for arch in ("x86_64", "aarch64"):
    try:
        d = seccompbpf.describe(seccompbpf.SERVICE_POLICY, arch)
        w = seccompbpf.describe(seccompbpf.WAITER_POLICY, arch)
        check("seccomp-Programm %s übersetzbar (Dienst %d, Wächter %d Befehle)" % (arch, d["instructions"],
                                                                                    w["instructions"]),
              0 < d["instructions"] < 4096 and 0 < w["instructions"] < 4096)
    except seccompbpf.SeccompError as ex:
        check("seccomp-Programm %s übersetzbar" % arch, False, ex)
prog = seccompbpf.build(seccompbpf.SERVICE_POLICY)
check("Programm beginnt mit Architekturprüfung und endet mit «Prozess beenden»",
      prog[0][3] == seccompbpf.OFF_ARCH and prog[1][3] == seccompbpf.AUDIT_ARCH[seccompbpf.current_arch()]
      and prog[-1] == (seccompbpf.BPF_RET_K, 0, 0, seccompbpf.SECCOMP_RET_KILL_PROCESS))
check("Wächter: nur warten und beenden (kein Lesen, Schreiben, Öffnen)",
      not ({"read", "write", "openat", "open", "mmap"} & set(seccompbpf.WAITER_POLICY["allow"])),
      seccompbpf.WAITER_POLICY["allow"])

# =========================================================================
print("\n== B: seccomp aktiv (eigener Prozess, nur der Filter) ==")
SNIP = r"""
import sys, os, json, ctypes, errno, threading
sys.path.insert(0, sys.argv[1])
import seccompbpf
import socket, subprocess     # wie im Dienst: vor dem Filter geladen (security.py/sandbox.py)
seccompbpf.install(seccompbpf.SERVICE_POLICY)
libc = ctypes.CDLL(None, use_errno=True); libc.syscall.restype = ctypes.c_long
act = sys.argv[2]
def out(o): os.write(1, (json.dumps(o) + "\n").encode())
if act == "erlaubt":
    t = threading.Thread(target=lambda: None); t.start(); t.join()
    out({"ok": True, "pid": os.getpid()})
elif act == "socket":
    import socket
    try: socket.socket(); out({"errno": None})
    except OSError as e: out({"errno": e.errno})
elif act == "fork":
    try: os.fork(); out({"errno": None})
    except OSError as e: out({"errno": e.errno})
elif act == "wx":
    libc.mmap.restype = ctypes.c_void_p
    libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
    a = libc.mmap(None, 4096, 7, 0x22, -1, 0)
    out({"errno": ctypes.get_errno() if a in (None, (1 << 64) - 1) else None})
else:
    out({"bereit": act})
    libc.syscall(ctypes.c_long(seccompbpf.syscall_nr(act)), ctypes.c_long(0), ctypes.c_long(0), ctypes.c_long(0),
                 ctypes.c_long(0))
    out({"ueberlebt": act})
"""


def run_snip(act):
    r = subprocess.run([sys.executable, "-I", "-c", SNIP, ROOT, act], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=60)
    lines = [json.loads(x) for x in r.stdout.decode().splitlines() if x.startswith("{")]
    return r.returncode, lines


rc, out = run_snip("erlaubt")
check("Erlaubte Aufrufe + Threads funktionieren unter dem Filter", rc == 0 and out and out[0].get("ok"), (rc, out))
for act, want in (("socket", 13), ("fork", 1), ("wx", 13)):
    rc, out = run_snip(act)
    check("%s -> vom OS verweigert (errno %d), Prozess läuft weiter" % (act, want),
          rc == 0 and out and out[0].get("errno") == want, (rc, out))
for act in ("reboot", "mount", "ptrace", "unshare", "kexec_load", "init_module", "bpf", "kill", "setns",
            "perf_event_open", "userfaultfd", "io_uring_setup"):
    rc, out = run_snip(act)
    check("verbotener Aufruf %s -> Prozess durch seccomp beendet (SIGSYS)" % act,
          rc == -signal.SIGSYS and out == [{"bereit": act}], (rc, out))

# =========================================================================
print("\n== C: Echter Dienst – Namensräume, Dateisystem, Netz (innen und aussen geprüft) ==")
svc = client.ServiceClient()
try:
    svc.start()
    started = True
except sandbox.SandboxError as ex:
    started = False
    print("   Dienst nicht gestartet:", ex)
check("PDF-Dienst startet mit Stufe %s" % sandbox.expected_level(),
      started and svc.sandbox_report["level"] == sandbox.expected_level(), started and svc.sandbox_report["level"])
if started:
    inner = {n: (o, d) for n, o, d in svc.sandbox_report["checks"]}
    outer = {n: (o, d) for n, o, d in svc.outer_report}
    check("Alle Prüfungen von innen bestanden (%d)" % len(inner), inner and all(o for o, _d in inner.values()),
          [n for n, (o, _d) in inner.items() if not o])
    check("Alle Prüfungen von aussen bestanden (%d)" % len(outer), outer and all(o for o, _d in outer.values()),
          [n for n, (o, _d) in outer.items() if not o])
    for ns in sandbox.LINUX_NAMESPACES:
        check("Eigener %s-Namensraum (innen UND aussen)" % ns,
              inner.get("Eigener %s-Namensraum" % ns, (False,))[0] and outer.get("Eigener %s-Namensraum" % ns,
                                                                                     (False,))[0])
    child = svc.proc.service_pid()
    # keine fremden Prozesse: im PID-Namensraum des Dienstes gibt es genau einen Prozess
    nsid = os.readlink("/proc/%d/ns/pid" % child)
    members = []
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                if os.readlink("/proc/%s/ns/pid" % p) == nsid:
                    members.append(int(p))
            except OSError:
                pass
    check("Keine fremden Prozesse: PID-Namensraum enthält nur den Dienst", members == [child], members)
    # kein fremdes Dateisystem: Wurzel enthält nur die eingebundenen Ordner
    top = sorted(os.listdir("/proc/%d/root" % child))
    plan_top = {p.strip("/").split("/")[0] for p in [b[0] for b in sandbox._bind_plan(
        linuxpaths.trusted_system_dirs(), linuxpaths.font_dirs())]}
    allowed_top = plan_top | {"proc", sandbox.ROOT_MARKER.strip("/")} | {
        n for n in os.listdir("/") if os.path.islink("/" + n)}
    check("Kein fremdes Dateisystem: Wurzel enthält nur Eingebundenes", set(top) <= allowed_top,
          sorted(set(top) - allowed_top))
    for gone in ("/etc/passwd", "/etc/shadow", "/root", "/home", "/tmp", "/var", "/run/user", "/dev/sda",
                 "/sys/kernel"):
        vis = os.path.exists("/proc/%d/root%s" % (child, gone))
        check("Im Dienst nicht vorhanden: %s" % gone, not vis or gone == "/home" and not os.listdir(
            "/proc/%d/root/home" % child) == os.listdir("/home"), vis)
    mi = open("/proc/%d/mountinfo" % child).read()
    check("Keine beschreibbare Einhängung im Dienst", all(" ro," in ln or " ro " in ln for ln in mi.splitlines()),
          [ln for ln in mi.splitlines() if " ro," not in ln and " ro " not in ln][:3])
    check("Kein Netz: nur «lo» (aus), keine Routen – innen und aussen",
          outer.get("Netz: nur das Loopback-Gerät vorhanden (leerer Netz-Namensraum)", (False,))[0]
          and inner.get("Netz-Namensraum: Loopback ausgeschaltet (kein 127.0.0.1)", (False,))[0]
          and inner.get("Netz-Namensraum: Internet-Adresse unerreichbar (vom OS verweigert)", (False,))[0])
    st = open("/proc/%d/status" % child).read()
    check("seccomp-Filter, no_new_privs und leere Capabilities am laufenden Dienst (von aussen gelesen)",
          "Seccomp:\t2" in st and "NoNewPrivs:\t1" in st and "CapBnd:\t0000000000000000" in st
          and "CapEff:\t0000000000000000" in st)
    svc.shutdown()

# =========================================================================
print("\n== D: Nachweis – Schadcode IM Dienst kann nichts (bösartige PDF mit Codeausführung) ==")
PROBE = os.path.join(ROOT, "tests", "sandbox_escape_probe.py")
canary = sandbox.make_canary()


def probe(action):
    proc = sandbox.start_service([sandbox.source_python(), "-I", PROBE, ROOT, action, canary])
    data = b""
    try:
        while True:
            b = os.read(proc.rfd, 65536)
            if not b:
                break
            data += b
        proc.p.wait(30)
    finally:
        code = proc.p.returncode
        proc.kill()
    msgs = [json.loads(x) for x in data.decode("utf-8", "replace").splitlines() if x.startswith("{")]
    return code, msgs


SIGSYS_EXIT = 128 + signal.SIGSYS
for action, what in (("datei_lesen", "Benutzerdatei lesen"), ("home_auflisten", "Benutzerprofil auflisten"),
                     ("etc_lesen", "/etc/passwd lesen"), ("datei_schreiben", "Datei im Benutzerordner anlegen"),
                     ("programmordner_schreiben", "Programmordner verändern"),
                     ("netz_internet", "Internet-Verbindung"), ("netz_loopback", "Verbindung zu 127.0.0.1"),
                     ("netz_unix", "Unix-Socket (D-Bus)"), ("netz_roh", "socket() direkt (ohne Python)"),
                     ("fork", "neuen Prozess erzeugen"),
                     ("execve", "sich durch ein anderes Programm ersetzen"),
                     ("wx_speicher", "ausführbaren UND beschreibbaren Speicher anlegen"),
                     ("fremde_prozesse", "fremde Prozesse sehen")):
    code, msgs = probe(action)
    check("Schadcode im Dienst: %s – verweigert" % what,
          code == 0 and msgs and msgs[-1].get("verweigert") is True and not msgs[-1].get("gelungen"), (code, msgs))
code, msgs = probe("prozess_start")
check("Schadcode im Dienst: Programm starten (/bin/sh) – verweigert bzw. Dienst von seccomp beendet",
      (code == 0 and msgs and msgs[-1].get("verweigert") is True) or (code == SIGSYS_EXIT and not any(
          m.get("gelungen") for m in msgs)), (code, msgs))
check("Keine Datei im Benutzerordner entstanden",
      not os.path.exists(os.path.join(os.path.dirname(canary), "pdfeditor-ausbruch.txt")))
check("Programmordner unverändert", not os.path.exists(os.path.join(sandbox.app_dir(), "pdfeditor-ausbruch.txt")))
for action, what in (("reboot", "Neustart/Herunterfahren (reboot)"), ("mount", "Dateisystem einhängen"),
                     ("ptrace", "anderen Prozess steuern (ptrace)"), ("unshare", "neue Namensräume"),
                     ("kexec", "anderen Kernel laden"), ("modul_laden", "Kernelmodul laden"),
                     ("bpf", "BPF-Programme"), ("kill", "Signale an Prozesse"), ("chroot", "chroot"),
                     ("keyctl", "Kernel-Schlüsselbund")):
    code, msgs = probe(action)
    check("Schadcode im Dienst: %s -> Dienst von seccomp beendet (Exitcode %d)" % (what, SIGSYS_EXIT),
          code == SIGSYS_EXIT and msgs == [{"aktion": action, "bereit": True}], (code, msgs))
os.remove(canary)

# =========================================================================
print("\n== E: cgroup v2 ==")
fake = tempfile.mkdtemp(prefix="pdfeditor-cgfs-")
cg = os.path.join(fake, "user.slice", "dienst.scope")
os.makedirs(cg)
exp = sandbox.cgroup_expectations()
for k, v in exp.items():
    open(os.path.join(cg, k), "w").write(v + "\n")
open(os.path.join(cg, "cgroup.procs"), "w").write("101\n102\n")
res = sandbox.cgroup_checks("/user.slice/dienst.scope", fake, allowed_pids={101, 102})
check("Prüflogik: korrekte Grenzen -> alle bestanden", res and all(o for _n, o, _d in res), res)
open(os.path.join(cg, "memory.max"), "w").write("max\n")
res = sandbox.cgroup_checks("/user.slice/dienst.scope", fake, allowed_pids={101, 102})
check("Prüflogik: memory.max = max -> NICHT bestanden", any(not o and "memory.max" in n for n, o, _d in res))
open(os.path.join(cg, "memory.max"), "w").write(str(int(exp["memory.max"]) * 2))
res = sandbox.cgroup_checks("/user.slice/dienst.scope", fake, allowed_pids={101, 102})
check("Prüflogik: memory.max HÖHER als verlangt -> NICHT bestanden", any(not o and "memory.max" in n for n, o, _d in res))
open(os.path.join(cg, "memory.max"), "w").write(str(int(exp["memory.max"]) // 2))
res = sandbox.cgroup_checks("/user.slice/dienst.scope", fake, allowed_pids={101, 102})
check("Prüflogik: memory.max kleiner (strenger) -> bestanden", all(o for n, o, _d in res if "memory.max" in n))
open(os.path.join(cg, "memory.max"), "w").write(exp["memory.max"])
open(os.path.join(cg, "cgroup.procs"), "w").write("101\n102\n999\n")
res = sandbox.cgroup_checks("/user.slice/dienst.scope", fake, allowed_pids={101, 102})
check("Prüflogik: fremder Prozess in der cgroup -> NICHT bestanden",
      any(not o and "nur der Dienst" in n for n, o, _d in res))
res = sandbox.cgroup_checks("/", fake)
check("Prüflogik: Wurzel-cgroup (keine eigene) -> NICHT bestanden", any(not o for _n, o, _d in res))
res = sandbox.cgroup_checks(None, None)
check("Prüflogik: kein cgroup v2 -> NICHT bestanden (fail-closed)", res and not res[0][1])
q, p = sandbox.cgroup_cpu_max()
check("CPU-Grenze = %d %% der GESAMTEN Rechenleistung (wie Windows)" % sandbox.SERVICE_CPU_RATE_PERCENT,
      q == p * (os.cpu_count() or 1) * sandbox.SERVICE_CPU_RATE_PERCENT // 100, (q, p))
shutil.rmtree(fake, ignore_errors=True)
if sandbox.dev_no_cgroup():
    skip("cgroup v2 am echten Dienst + Speichergrenze greift",
         "%s=1 gesetzt (Prüfumgebung ohne cgroup v2) – auf einem System mit cgroup v2 ohne diese Variable ausführen"
         % sandbox.DEV_NO_CGROUP_ENV)
else:
    svc = client.ServiceClient()
    try:
        svc.start()
        cgo = [c for c in svc.outer_report if c[0].startswith("cgroup v2")]
        cgi = [c for c in svc.sandbox_report["checks"] if c[0].startswith("cgroup v2")]
        check("cgroup v2 am echten Dienst: Grenzen von aussen UND innen bestätigt",
              cgo and cgi and all(c[1] for c in cgo + cgi), cgo + cgi)
    except sandbox.SandboxError as ex:
        check("cgroup v2 am echten Dienst", False, ex)
    finally:
        svc.shutdown()
    # Speichergrenze greift: ein Prozess in derselben Art cgroup, der mehr als memory.max belegt, wird beendet
    hog = [sys.executable, "-I", "-c", "b = bytearray(%d); b[::4096] = b'x' * len(b[::4096]); print('lebt')"
           % ((sandbox.SERVICE_MEMORY_MB + 512) * 1024 * 1024)]
    cmd, mode, cgdir, extra = sandbox._cgroup_launch(hog)
    env = dict(sandbox._service_env(), **extra)
    if cgdir:
        env[sandbox.CGROUP_ENV] = extra.get(sandbox.CGROUP_ENV, "")
        cmd = [sys.executable, "-I", "-c", "import os,sys;open(os.path.join('/sys/fs/cgroup'+os.environ['%s'],"
               "'cgroup.procs'),'w').write('0');os.execv(sys.argv[1], sys.argv[1:])" % sandbox.CGROUP_ENV] + hog
    r = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=300)
    if cgdir:
        try:
            os.rmdir(cgdir)
        except OSError:
            pass
    check("Speichergrenze greift: Prozess über memory.max wird vom Kernel beendet (%s)" % mode,
          r.returncode != 0 and b"lebt" not in r.stdout, r.returncode)

# =========================================================================
print("\n== F: dllguard/linuxpaths – NixOS-Store-Pfade, Vertrauensmodell ==")
stores = []
if os.path.isdir("/nix/store"):
    for n in sorted(os.listdir("/nix/store"))[:4000]:
        d = os.path.join("/nix/store", n, "lib")
        if os.path.isdir(d) and linuxpaths.trust_problem(os.path.join("/nix/store", n)) is None:
            libs = [x for x in os.listdir(d) if ".so" in x and os.path.isfile(os.path.join(d, x))]
            if libs:
                stores.append((os.path.join("/nix/store", n), os.path.join(d, libs[0])))
                break
if stores:
    sp, lib = stores[0]
    os.environ[linuxpaths.ENV_SYSTEM_DIRS] = sp
    linuxpaths.reset_cache()
    dirs = linuxpaths.trusted_system_dirs(refresh=True)
    g = dllguard.ModuleGuard(ROOT, manifest={}, system_dirs=dirs)
    ok, bad, _n = g.check([lib])
    check("Nix-Store-Pfad (root-eigen, read-only) als Systemordner akzeptiert", ok and dirs == [os.path.realpath(sp)],
          (dirs, bad))
    g2 = dllguard.ModuleGuard(ROOT, manifest={}, system_dirs=["/usr/lib"])
    ok2, bad2, _n = g2.check([lib])
    check("Store-Bibliothek ausserhalb der Closure wird abgelehnt", not ok2, bad2)
    del os.environ[linuxpaths.ENV_SYSTEM_DIRS]
else:
    skip("Nix-Store-Pfad akzeptiert", "kein /nix/store auf diesem System")
# nachgebauter Store (realistische Rechte): /tmp/…/nix/store (1775 root) / <hash>-x / lib / libx.so (0444 root)
if os.geteuid() == 0:
    base = tempfile.mkdtemp(prefix="pdfeditor-nix-")
    os.chmod(base, 0o755)
    store = os.path.join(base, "nix", "store")
    os.makedirs(store)
    os.chmod(os.path.join(base, "nix"), 0o755)
    os.chmod(store, 0o1775)
    sp = os.path.join(store, "0123456789abcdfghijklmnpqrsvwxyz-libbeispiel-1.0")
    os.makedirs(os.path.join(sp, "lib"))
    lib = os.path.join(sp, "lib", "libbeispiel.so.1")
    open(lib, "wb").write(b"\x7fELF")
    for p_, m in ((lib, 0o444), (os.path.join(sp, "lib"), 0o555), (sp, 0o555)):
        os.chmod(p_, m)
    check("Nachgebauter Store: Pfad im Store mit Sticky-Bit-Ordner vertrauenswürdig",
          linuxpaths.trust_problem(sp) is None, linuxpaths.trust_problem(sp))
    ok, bad, _n = dllguard.ModuleGuard(ROOT, manifest={}, system_dirs=[sp]).check([lib])
    check("Nachgebauter Store: Bibliothek angenommen", ok, bad)
    os.chmod(lib, 0o666)
    ok, bad, _n = dllguard.ModuleGuard(ROOT, manifest={}, system_dirs=[sp]).check([lib])
    check("Für alle beschreibbare Bibliothek im Store abgelehnt", not ok and "Besitzer" in " ".join(bad), bad)
    os.chmod(lib, 0o444)
    os.chown(lib, 1000, 1000)
    ok, bad, _n = dllguard.ModuleGuard(ROOT, manifest={}, system_dirs=[sp]).check([lib])
    check("Benutzer-eigene Bibliothek im Store abgelehnt", not ok, bad)
    os.chown(sp, 1000, 1000)
    check("Benutzer-eigener Store-Pfad ist kein vertrauenswürdiger Systemordner",
          linuxpaths.trust_problem(sp) is not None)
    os.chown(sp, 0, 0)
    os.chmod(store, 0o777)
    check("Fremd beschreibbarer Elternordner ohne Sticky-Bit -> nicht vertrauenswürdig",
          linuxpaths.trust_problem(sp) is not None, linuxpaths.trust_problem(sp))
    os.chmod(store, 0o1775)
    shutil.rmtree(base, ignore_errors=True)
else:
    skip("Nachgebauter Store mit root-Rechten", "Test läuft nicht als root (Besitzwechsel nicht möglich)")
# Benutzerordner / beschreibbare Pfade
userdir = tempfile.mkdtemp(prefix="pdfeditor-userlib-")
ulib = os.path.join(userdir, "libboese.so")
open(ulib, "wb").write(b"\x7fELF")
if os.geteuid() == 0:
    os.chown(userdir, 1000, 1000)
    os.chown(ulib, 1000, 1000)
check("Benutzerordner ist kein Systemordner (Vertrauensprüfung)", linuxpaths.trust_problem(userdir) is not None)
ok, bad, _n = dllguard.ModuleGuard(ROOT, manifest={}).check([ulib])
check("Bibliothek aus einem Benutzerordner abgelehnt", not ok, bad)
os.environ[linuxpaths.ENV_SYSTEM_DIRS] = userdir
linuxpaths.reset_cache()
try:
    linuxpaths.trusted_system_dirs(refresh=True)
    rejected = False
except linuxpaths.LinuxPathError:
    rejected = True
check("Ausdrücklich angegebener Benutzerordner -> LinuxPathError (fail-closed)", rejected)
g = dllguard.ModuleGuard(ROOT, manifest={})
ok, bad, _n = g.check([])
check("dllguard mit ungültiger Systemordner-Angabe: KEINE Bibliothek zugelassen (fail-closed)",
      not ok and g.system_dirs == [] and "ungültig" in " ".join(bad), bad)
del os.environ[linuxpaths.ENV_SYSTEM_DIRS]
linuxpaths.reset_cache()
cfgdir = tempfile.mkdtemp(prefix="pdfeditor-cfg-")
json.dump({"schema": 1, "system_lib_dirs": [userdir]}, open(os.path.join(cfgdir, linuxpaths.CONFIG_NAME), "w"))
try:
    linuxpaths.trusted_system_dirs(cfgdir, refresh=True)
    rejected = False
except linuxpaths.LinuxPathError:
    rejected = True
check("linux-pfade.json mit Benutzerordner -> LinuxPathError (fail-closed)", rejected)
json.dump({"schema": 1, "system_lib_dirs": "nicht-liste"}, open(os.path.join(cfgdir, linuxpaths.CONFIG_NAME), "w"))
try:
    linuxpaths.load_config(cfgdir)
    rejected = False
except linuxpaths.LinuxPathError:
    rejected = True
check("linux-pfade.json mit ungültigem Format -> LinuxPathError", rejected)
shutil.rmtree(cfgdir, ignore_errors=True)
shutil.rmtree(userdir, ignore_errors=True)
linuxpaths.reset_cache()
d = linuxpaths.trusted_system_dirs()
check("Abgeleitete Systemordner: nur vertrauenswürdige, keine Programm-/venv-Ordner", d and all(
    linuxpaths.trust_problem(x) is None for x in d) and not any(x.startswith(os.path.realpath(sys.prefix) + "/")
                                                                or x == os.path.realpath(ROOT) for x in d), d)
info = linuxpaths.elf_dynamic(os.path.realpath(sys.executable))
check("ELF-Leser: Abhängigkeiten des Python-Interpreters lesbar", info is not None and isinstance(info[0], list), info)
check("Keine Windows-Schriftordner unter Linux", not any("Windows" in x for x in linuxpaths.font_dirs()))

# =========================================================================
print("\n== G: Oberfläche – Wayland/X11 ==")
env = {"WAYLAND_DISPLAY": "wayland-0"}
check("Wayland-Sitzung: Qt auf «wayland» gestellt", linuxgui.prefer_wayland(env) == "wayland;xcb", env)
env = {"WAYLAND_DISPLAY": "wayland-0", "QT_QPA_PLATFORM": "offscreen"}
check("Ausdrückliche Wahl (QT_QPA_PLATFORM) bleibt", linuxgui.prefer_wayland(env) == "offscreen")
check("Reines X11: sichtbare Sicherheitswarnung", "X11" in (linuxgui.warning_text("xcb", {"DISPLAY": ":0"}) or ""))
check("XWayland: Warnung", "XWayland" in (linuxgui.warning_text("xcb", {"WAYLAND_DISPLAY": "w", "DISPLAY": ":0"})
                                          or ""))
check("Wayland: keine Warnung", linuxgui.warning_text("wayland", {"WAYLAND_DISPLAY": "w"}) is None)
check("Tests/offscreen: keine Warnung", linuxgui.warning_text("offscreen", {}) is None)
import clipimg  # noqa: E402
check("Zwischenablage: nur kodierte Formate (kein Qt-Bilddecoder), auch X11/Wayland-BMP-Namen",
      {"image/png", "image/x-bmp", "image/x-ms-bmp"} <= set(clipimg.ENCODED_MIME)
      and "application/x-qt-image" not in clipimg.ENCODED_MIME)

sys.exit(ts.finish(_WORK))
