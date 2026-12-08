# -*- coding: utf-8 -*-
"""
Diagnose (nur Windows, nur Test-VM): Warum startet der PDF-Dienst nicht im AppContainer?

Startet die gebaute PDF-Editor-Dienst.exe mehrfach ANGEHALTEN (CREATE_SUSPENDED) und beendet sie sofort wieder,
ohne dass sie je läuft. Jede Variante lässt genau EINEN Bestandteil des Starts weg, um herauszufinden, welcher
den Fehler auslöst. Das Programm selbst wird dadurch NICHT verändert und nicht abgeschwächt – das hier ist
ein reines Messwerkzeug; die Ergebnisse dienen nur der Fehlersuche.

Aufruf (als normaler Benutzer, im Ordner C:\\Build\\pdf-editor):
    .venv\\Scripts\\python.exe -I tools\\sandbox_probe.py > C:\\Build\\logs\\sandbox_probe.txt 2>&1
"""
import ctypes
import os
import platform
import subprocess
import sys
from ctypes import byref, sizeof, c_size_t, c_uint64, c_void_p

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sandbox as sb  # noqa: E402

if sys.platform != "win32":
    sys.exit("Nur unter Windows.")

EXE = os.path.join(ROOT, "dist", "PDF-Editor", sb.SERVICE_DIR, sb.SERVICE_EXE)
EXTRA_ENV = ("APPDATA", "SystemDrive", "ProgramData", "ALLUSERSPROFILE", "PUBLIC", "HOMEDRIVE", "HOMEPATH",
             "USERNAME", "USERDOMAIN", "COMPUTERNAME", "ProgramFiles", "ProgramFiles(x86)", "CommonProgramFiles",
             "OS", "PATHEXT", "ComSpec", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "PATH")


def env_block(d):
    return ctypes.create_unicode_buffer("".join("%s=%s\0" % kv for kv in sorted(d.items())) + "\0")


def attempt(label, use_ac=True, use_handles=True, use_mit=True, use_child=True, use_job=True, env="dienst",
            mit_words=None):
    k32, adv, _ue = sb._win()
    k32.TerminateProcess.argtypes = [sb.HANDLE, ctypes.c_uint]
    sa = sb.SECURITY_ATTRIBUTES(sizeof(sb.SECURITY_ATTRIBUTES), None, 1)
    in_r, in_w, out_r, out_w = sb.HANDLE(), sb.HANDLE(), sb.HANDLE(), sb.HANDLE()
    k32.CreatePipe(byref(in_r), byref(in_w), byref(sa), 4096)
    k32.CreatePipe(byref(out_r), byref(out_w), byref(sa), 4096)
    for h in (in_w, out_r):
        k32.SetHandleInformation(h, sb.HANDLE_FLAG_INHERIT, 0)
    job = sb.HANDLE(k32.CreateJobObjectW(None, None))
    psid = sb.appcontainer_sid()
    attrs = []
    caps = sb.SECURITY_CAPABILITIES(psid.value, None, 0, 0)
    handles = (sb.HANDLE * 2)(in_r.value, out_w.value)
    w1, w2 = mit_words or sb.mitigation_words()
    mit = (c_uint64 * 2)(w1, w2)
    child = sb.DWORD(sb.PROCESS_CREATION_CHILD_PROCESS_RESTRICTED)
    jobs = (sb.HANDLE * 1)(job.value)
    if use_ac:
        attrs.append((sb.PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES, caps))
    if use_handles:
        attrs.append((sb.PROC_THREAD_ATTRIBUTE_HANDLE_LIST, handles))
    if use_mit:
        attrs.append((sb.PROC_THREAD_ATTRIBUTE_MITIGATION_POLICY, mit))
    if use_child:
        attrs.append((sb.PROC_THREAD_ATTRIBUTE_CHILD_PROCESS_POLICY, child))
    if use_job:
        attrs.append((sb.PROC_THREAD_ATTRIBUTE_JOB_LIST, jobs))
    size = c_size_t(0)
    k32.InitializeProcThreadAttributeList(None, max(1, len(attrs)), 0, byref(size))
    attr = ctypes.create_string_buffer(size.value)
    k32.InitializeProcThreadAttributeList(attr, max(1, len(attrs)), 0, byref(size))
    for a, val in attrs:
        if not k32.UpdateProcThreadAttribute(attr, 0, a, ctypes.addressof(val), sizeof(val), None, None):
            print("%-58s UpdateProcThreadAttribute(0x%X) Fehler %d" % (label, a, ctypes.get_last_error()))
            return
    si = sb.STARTUPINFOEXW()
    si.StartupInfo.cb = sizeof(si)
    si.StartupInfo.dwFlags = sb.STARTF_USESTDHANDLES
    si.StartupInfo.hStdInput, si.StartupInfo.hStdOutput, si.StartupInfo.hStdError = in_r, out_w, None
    si.lpAttributeList = ctypes.cast(attr, c_void_p)
    pi = sb.PROCESS_INFORMATION()
    base = sb._service_env()
    if env == "dienst":
        block = env_block(base)
    elif env == "ohne-temp":
        block = env_block({k: v for k, v in base.items() if k.upper() not in ("TEMP", "TMP", "LOCALAPPDATA")})
    elif env == "dienst+":
        d = dict(base)
        d.update({k: os.environ[k] for k in EXTRA_ENV if k in os.environ})
        block = env_block(d)
    else:
        block = None                                   # Umgebung der Oberfläche erben (nur Diagnose)
    flags = sb.EXTENDED_STARTUPINFO_PRESENT | sb.CREATE_SUSPENDED | sb.CREATE_NO_WINDOW | \
        sb.CREATE_UNICODE_ENVIRONMENT
    cmd = [EXE, sb.SERVICE_ARG]
    cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline(cmd))
    ok = k32.CreateProcessW(EXE, cmdline, None, None, bool(use_handles), flags,
                            ctypes.cast(block, c_void_p) if block is not None else None,
                            os.path.dirname(os.path.dirname(EXE)), byref(si), byref(pi))
    code = 0 if ok else ctypes.get_last_error()
    k32.DeleteProcThreadAttributeList(attr)
    if ok:
        k32.TerminateProcess(pi.hProcess, 1)           # läuft nie: angehalten gestartet, sofort beendet
        k32.CloseHandle(pi.hThread)
        k32.CloseHandle(pi.hProcess)
        print("%-58s OK (Start möglich)" % label)
    else:
        print("%-58s FEHLER %d: %s" % (label, code, ctypes.FormatError(code).strip()))
    for h in (in_r, in_w, out_r, out_w, job):
        k32.CloseHandle(h)


def main():
    print("Windows:", platform.platform(), "| Build:", sys.getwindowsversion().build,
          "| Python:", platform.python_version())
    print("Dienst-Programm:", EXE, "(vorhanden)" if os.path.isfile(EXE) else "(FEHLT)")
    print("Variablen der Oberfläche vorhanden:",
          ", ".join("%s=%s" % (k, "ja" if k in os.environ else "NEIN")
                    for k in ("SystemRoot", "windir", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE", "APPDATA")))
    print("An den Dienst übergeben:", ", ".join(sorted(sb._service_env())))
    print()
    attempt("1  wie im Programm (alles)")
    attempt("2  ohne Prozessmitigationen", use_mit=False)
    attempt("3  ohne Kindprozess-Sperre", use_child=False)
    attempt("4  ohne Job-Liste", use_job=False)
    attempt("5  ohne Handle-Liste", use_handles=False)
    attempt("6  ohne AppContainer", use_ac=False)
    attempt("7  Umgebung: Dienst + weitere Standardvariablen", env="dienst+")
    attempt("7b Umgebung: Dienst OHNE TEMP/TMP/LOCALAPPDATA", env="ohne-temp")
    attempt("8  Umgebung: geerbt (vollständig)", env="geerbt")
    attempt("9  ohne AppContainer UND ohne Mitigationen", use_ac=False, use_mit=False)
    w1, w2 = sb.mitigation_words()
    for name, bit in sorted(sb.M1.items()):
        attempt("M1 ohne %s" % name, mit_words=(w1 & ~bit, w2))
    for name, bit in sorted(sb.M2.items()):
        attempt("M2 ohne %s" % name, mit_words=(w1, w2 & ~bit))


if __name__ == "__main__":
    main()
