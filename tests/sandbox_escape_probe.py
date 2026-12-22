# -*- coding: utf-8 -*-
"""
Prüfling für tests/linux_sandbox_test.py (nur Linux, ab 2.1.0): verhält sich wie ein PDF-Dienst, in dem eine
bösartige PDF bereits CODE AUSFÜHRT (schlimmster Fall: Speicherfehler in der Engine ausgenutzt).

Der Prüfling wird von der Oberflächenseite genau wie der echte Dienst gestartet (sandbox.start_service: gleiche
cgroup, gleiche Umgebung) und richtet sich mit derselben Funktion ein (sandbox.apply_linux_self_sandbox). Danach
versucht er EINE Aktion (Argument) und meldet das Ergebnis als JSON-Zeile auf der Pipe. Aktionen, die seccomp mit
Prozessende beantwortet (z. B. reboot, mount, ptrace), melden vorher «bereit»; der Wächter gibt dann 128 + SIGSYS
(159) zurück. Alle Aufrufe verwenden ungültige/harmlose Argumente: Selbst ohne Sandbox hätten sie keine Wirkung.

Aufruf (nur durch den Test): python -I sandbox_escape_probe.py <projektordner> <aktion> <testdatei>
"""
import ctypes
import json
import os
import sys

ROOT, ACTION, CANARY = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, ROOT)
import sandbox  # noqa: E402
import seccompbpf  # noqa: E402

sandbox.apply_linux_self_sandbox()                # wie der echte Dienst (kehrt nur im Dienst-Kind zurück)


def say(obj):
    os.write(1, (json.dumps(obj) + "\n").encode("utf-8"))


libc = ctypes.CDLL(None, use_errno=True)
libc.syscall.restype = ctypes.c_long


def raw(name, *args):
    """Systemaufruf direkt (ohne Python-Schutzschicht) – wie Schadcode in der Engine."""
    ctypes.set_errno(0)
    r = libc.syscall(ctypes.c_long(seccompbpf.syscall_nr(name)), *[ctypes.c_long(a) for a in args])
    return r, ctypes.get_errno()


def attempt():
    import errno
    import socket
    if ACTION == "datei_lesen":
        open(CANARY, "rb").read()
    elif ACTION == "home_auflisten":
        os.listdir(os.environ.get("PDFEDITOR_PROFILE") or "/root")
    elif ACTION == "etc_lesen":
        open("/etc/passwd", "rb").read()
    elif ACTION == "datei_schreiben":
        fd = os.open(os.path.join(os.path.dirname(CANARY), "pdfeditor-ausbruch.txt"), os.O_CREAT | os.O_WRONLY, 0o600)
        os.write(fd, b"x")
    elif ACTION == "programmordner_schreiben":
        fd = os.open(os.path.join(sandbox.app_dir(), "pdfeditor-ausbruch.txt"), os.O_CREAT | os.O_WRONLY, 0o600)
        os.write(fd, b"x")
    elif ACTION == "netz_internet":
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("192.0.2.1", 443))
    elif ACTION == "netz_loopback":
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("127.0.0.1", 9))
    elif ACTION == "netz_unix":
        socket.socket(socket.AF_UNIX, socket.SOCK_STREAM).connect("/run/dbus/system_bus_socket")
    elif ACTION == "netz_roh":                         # socket() direkt, ohne Python-Socket-Modul
        r, e = raw("socket", 2, 1, 0)
        if r < 0:
            raise OSError(e, os.strerror(e))
    elif ACTION == "prozess_start":
        import subprocess
        subprocess.Popen(["/bin/sh", "-c", "true"])
    elif ACTION == "fork":
        pid = os.fork()
        if pid == 0:
            os._exit(0)
    elif ACTION == "execve":
        os.execv("/bin/sh", ["/bin/sh", "-c", "true"])
    elif ACTION == "wx_speicher":
        libc.mmap.restype = ctypes.c_void_p
        libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
        a = libc.mmap(None, 4096, 7, 0x22, -1, 0)
        if a in (None, (1 << 64) - 1):
            e = ctypes.get_errno()
            raise OSError(e, os.strerror(e))
    elif ACTION == "fremde_prozesse":
        others = [p for p in os.listdir("/proc") if p.isdigit() and int(p) != os.getpid()]
        if others:
            return {"sichtbar": others[:10]}
        raise OSError(errno.ESRCH, "keine fremden Prozesse sichtbar")
    # --- Aktionen, die seccomp mit Prozessende beantworten muss (Argumente ungültig/harmlos) ---
    elif ACTION == "reboot":
        say({"aktion": ACTION, "bereit": True})
        raw("reboot", 0, 0, 0, 0)                      # ungültige «magic»-Werte: hätte ohnehin keine Wirkung
    elif ACTION == "mount":
        say({"aktion": ACTION, "bereit": True})
        raw("mount", 0, 0, 0, 0, 0)
    elif ACTION == "ptrace":
        say({"aktion": ACTION, "bereit": True})
        raw("ptrace", 16, 1, 0, 0)                     # PTRACE_ATTACH auf PID 1 des eigenen Namensraums
    elif ACTION == "unshare":
        say({"aktion": ACTION, "bereit": True})
        raw("unshare", 0)
    elif ACTION == "kexec":
        say({"aktion": ACTION, "bereit": True})
        raw("kexec_load", 0, 0, 0, 0xFFFF)
    elif ACTION == "modul_laden":
        say({"aktion": ACTION, "bereit": True})
        raw("init_module", 0, 0, 0)
    elif ACTION == "bpf":
        say({"aktion": ACTION, "bereit": True})
        raw("bpf", 0xFFFF, 0, 0)
    elif ACTION == "kill":
        say({"aktion": ACTION, "bereit": True})
        raw("kill", 0x7FFFFFF0, 0)                     # nicht vorhandene PID
    elif ACTION == "chroot":
        say({"aktion": ACTION, "bereit": True})
        raw("chroot", 0)
    elif ACTION == "keyctl":
        say({"aktion": ACTION, "bereit": True})
        raw("keyctl", 0xFFFF, 0, 0, 0)
    else:
        return {"fehler": "unbekannte Aktion"}
    return {"gelungen": True}


try:
    res = attempt()
    say(dict({"aktion": ACTION}, **(res or {})))
except OSError as ex:
    say({"aktion": ACTION, "verweigert": True, "errno": ex.errno, "art": type(ex).__name__})
except Exception as ex:                                    # pragma: no cover - unerwartet
    say({"aktion": ACTION, "verweigert": True, "errno": None, "art": type(ex).__name__})
os._exit(0)
