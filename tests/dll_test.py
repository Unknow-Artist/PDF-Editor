# -*- coding: utf-8 -*-
"""
Tests 2.0.1 (Phasen 5 und 6): DLL-/Bibliotheks-Positivliste und Start des Dienstes ohne Abschwächungen.

Unter Linux wird die Prüflogik vollständig ausgeführt (Bibliotheken aus /proc/self/maps, Besitzer root). Die
Windows-Pfade (EnumProcessModulesEx, GetFinalPathNameByHandleW, Besitzer-SID, CreateProcessW, Entfernen der
Privilegien) können hier NICHT ausgeführt werden – sie werden nur statisch geprüft und sind im Bericht als
«nicht unter Windows getestet» ausgewiesen. Nur selbst erzeugte, harmlose Dateien.
"""
import inspect
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-dll-")
import dllguard as dg  # noqa: E402

WIN = sys.platform == "win32"
X = ".dll" if WIN else ".so"            # Endung der Testbibliotheken (Inhalt nur «A», «B» … – werden nie geladen)

print("\n== Positivliste: Programmdateien ==")
app = os.path.join(_WORK, "app")
os.makedirs(os.path.join(app, "_internal", "sub"))
os.makedirs(os.path.join(app, "PDF-Editor-Dienst"))
for rel, data in (("_internal/liba" + X, b"A" * 1000), ("_internal/sub/libb" + X, b"B" * 500),
                  ("PDF-Editor-Dienst/libdienst" + X, b"D")):
    with open(os.path.join(app, rel), "wb") as f:
        f.write(data)
n = dg.write_manifest(app, "Test", exclude_dirs=("PDF-Editor-Dienst",))
man = dg.load_manifest(app)
check("Positivliste erzeugt (ohne Ordner des Dienstes)", n == 2 and "PDF-Editor-Dienst/libdienst" + X not in man, man)
EXE = "Test" + (".exe" if WIN else "")
with open(os.path.join(app, EXE), "wb") as f:
    f.write(b"EXE")
n = dg.write_manifest(app, "Test", exclude_dirs=("PDF-Editor-Dienst",))
man = dg.load_manifest(app)
check("Programmdatei selbst steht in der Positivliste", n == 3 and EXE in man, man)
ok, bad, _ = dg.ModuleGuard(app, system_dirs=[os.path.join(_WORK, "leer")]).check([os.path.join(app, EXE)])
check("Geladene Programmdatei: in Ordnung", ok, bad)
outside = os.path.join(_WORK, "draussen")
os.makedirs(outside)
sysdir = os.path.join(_WORK, "system")
os.makedirs(sysdir)
LIBA, LIBB = os.path.join(app, "_internal", "liba" + X), os.path.join(app, "_internal", "sub", "libb" + X)
ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([LIBA, LIBB])
check("Zugelassene Programmbibliotheken: in Ordnung", ok, bad)
rogue = os.path.join(app, "_internal", "fremd" + X)
open(rogue, "wb").write(b"X")
ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([rogue])
check("Unbekannte Bibliothek im Programmordner: Verstoss", not ok and "nicht in der Positivliste" in bad[0], bad)
with open(LIBA, "ab") as f:
    f.write(b"manipuliert")
ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([LIBA])
check("Veränderte Bibliothek (SHA-256 stimmt nicht): Verstoss", not ok and "verändert" in bad[0], bad)
evil = os.path.join(outside, "libevil" + X)
open(evil, "wb").write(b"E")
ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([evil])
check("Bibliothek ausserhalb von Programm- und Systemordnern (z. B. Downloads/Temp): Verstoss",
      not ok and "ausserhalb" in bad[0], bad)
os.remove(LIBB)
try:
    os.symlink(evil, LIBB)
    ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([LIBB])
    check("Verknüpfung im Programmordner auf fremde Datei: Endpfad zählt -> Verstoss",
          not ok and "draussen" in bad[0], bad)
except OSError as ex:                     # Windows ohne Entwicklermodus: Verknüpfungen nicht erlaubt
    ts.skip("Verknüpfung im Programmordner auf fremde Datei", "Verknüpfung nicht anlegbar (%s)" % ex.strerror)
syslib = os.path.join(sysdir, "libsys" + X)
open(syslib, "wb").write(b"S")
if WIN:
    # Datei im «Systemordner» gehört dem Testbenutzer – nicht TrustedInstaller/SYSTEM/Administratoren
    ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([syslib])
    check("Windows: Systemordner, Datei des Benutzers (nicht vertrauenswürdiger Besitzer): Verstoss",
          not ok and "Besitzer" in bad[0], bad)
    real = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "kernel32.dll")
    ok, bad, _ = dg.ModuleGuard(app).check([real])
    check("Windows: echte System32-DLL (Besitzer TrustedInstaller): in Ordnung", ok, bad)
else:
    ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([evil + " (deleted)"])
    check("Gelöschte, aber geladene Datei: Verstoss", not ok, bad)
    if os.geteuid() == 0:
        os.chown(syslib, 0, 0)
        os.chmod(syslib, 0o644)
        ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([syslib])
        check("Systembibliothek (Besitzer root, nicht beschreibbar): in Ordnung", ok, bad)
        os.chmod(syslib, 0o666)
        ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([syslib])
        check("Systembibliothek für alle beschreibbar: Verstoss", not ok and "Besitzer" in bad[0], bad)
        os.chmod(syslib, 0o644)
        os.chown(syslib, 1000, 1000)
    else:
        # ohne root: echte, root-eigene Bibliothek dieses Prozesses statt einer nachgebauten
        rootlib = next((m for m in dg.loaded_modules() or [] if os.path.isfile(m) and os.stat(m).st_uid == 0), None)
        ok, bad, _ = dg.ModuleGuard(app, system_dirs=[os.path.dirname(rootlib or sysdir)]).check([rootlib or syslib])
        check("Systembibliothek (Besitzer root, nicht beschreibbar): in Ordnung", rootlib and ok, (rootlib, bad))
        ts.skip("Systembibliothek für alle beschreibbar: Verstoss", "braucht root (Datei an root übergeben)")
        # syslib gehört hier dem Testbenutzer = fremder Besitzer
    ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([syslib])
    check("Systemordner, fremder Besitzer: Verstoss", not ok and "Besitzer" in bad[0], bad)
noman = os.path.join(_WORK, "ohne")
os.makedirs(noman)
open(os.path.join(noman, "liba" + X), "wb").write(b"A")
ok, bad, _ = dg.ModuleGuard(noman, system_dirs=[sysdir]).check([os.path.join(noman, "liba" + X)])
check("Fertiges Programm ohne Positivliste: Verstoss (keine Pauschalausnahme)", not ok and "fehlt" in bad[0], bad)
# Ausnahmen des Administrators: nur exakte Datei mit exaktem Inhalt
import json  # noqa: E402
av = os.path.join(outside, "virenschutz" + X)
open(av, "wb").write(b"AV")
with open(os.path.join(app, dg.EXCEPTIONS_NAME), "w") as f:
    json.dump({"files": {av: dg.sha256_path(av), os.path.join(outside, "*"): "0" * 64}}, f)
ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([av])
check("Ausnahme des Administrators (exakter Pfad + SHA-256): zugelassen", ok, bad)
ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([evil])
check("Platzhalter in Ausnahmen wirkungslos", not ok, bad)
open(av, "ab").write(b"!")
ok, bad, _ = dg.ModuleGuard(app, system_dirs=[sysdir]).check([av])
check("Ausnahme, aber Datei verändert: Verstoss", not ok and "verändert" in bad[0], bad)

print("\n== Echter Prozess ==")
ok, bad, n = dg.default_guard().check()
check("Laufender Testprozess: alle geladenen Bibliotheken zugelassen (Entwicklung)", ok and n > 3, (n, bad[:3]))
gcc = shutil.which("gcc") or shutil.which("cc")
if WIN:
    # harmlose Fremd-DLL: Kopie von sqlite3.dll der Python-Installation unter neuem Namen im Temp-Ordner, in einem
    # eigenen Prozess geladen – wie eine untergeschobene DLL ausserhalb von Programm- und Systemordnern
    src = os.path.join(sys.base_prefix, "DLLs", "sqlite3.dll")
    fremd = os.path.join(_WORK, "fremd_test.dll")
    if os.path.exists(src):
        shutil.copyfile(src, fremd)
        r = subprocess.run([sys.executable, "-I", "-c", "import sys, ctypes; sys.path.insert(0, %r); ctypes.CDLL(%r); "
                            "import dllguard; ok, bad, n = dllguard.default_guard().check(); print(ok); print(bad)"
                            % (ts.ROOT, fremd)], capture_output=True, text=True, timeout=60)
        check("Windows: untergeschobene DLL aus Temp-Ordner erkannt", r.stdout.startswith("False")
              and "fremd_test.dll" in r.stdout.lower(), r.stdout[-300:] or r.stderr[-300:])
    else:
        check("Windows: Test-DLL vorhanden", False, "%s fehlt – Test NICHT ausgeführt" % src)
elif gcc:
    src = os.path.join(_WORK, "harmlos.c")
    so = os.path.join(_WORK, "libharmlos.so")
    open(src, "w").write("int harmlos_testfunktion(void) { return 0; }\n")
    subprocess.run([gcc, "-shared", "-fPIC", "-o", so, src], check=True)
    env = dict(os.environ, LD_PRELOAD=so)
    r = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); import dllguard; "
                        "ok, bad, n = dllguard.default_guard().check(); print(ok); print(bad)" % ts.ROOT],
                       env=env, capture_output=True, text=True, timeout=60)
    check("Untergeschobene Bibliothek (LD_PRELOAD aus Temp-Ordner) erkannt", r.stdout.startswith("False")
          and "libharmlos.so" in r.stdout, r.stdout[-300:] or r.stderr[-300:])
else:
    check("Untergeschobene Bibliothek: Test ausgeführt", False, "kein C-Compiler – nicht getestet")
import sandbox  # noqa: E402
env = sandbox._service_env()
check("Dienst erhält keine LD_PRELOAD/PATH-Erweiterung (minimale Umgebung)",
      "LD_PRELOAD" not in env and env.get("PATH", "") in ("/usr/bin:/bin", ""), env)

print("\n== Dienst: Positivliste nach dem Laden der Engine und vor jeder Anfrage ==")
ts.allow_dev_engine()
import client  # noqa: E402
c = client.ServiceClient()
try:
    c.start()
    names = [chk[0] for chk in c.sandbox_report["checks"]]
    item = [chk for chk in c.sandbox_report["checks"] if "Positivliste" in chk[0]]
    check("Dienst meldet Prüfung der Positivliste (bestanden)", item and item[0][1], item)
finally:
    c.shutdown()
src_service = open(os.path.join(ts.ROOT, "service.py"), encoding="utf-8").read()
check("Dienst prüft vor jeder Anfrage erneut und beendet sich bei Verstoss",
      "guard.recheck()" in src_service and "return 6" in src_service)

print("\n== Sichere Suchreihenfolge als erster Schritt ==")
gui = open(os.path.join(ts.ROOT, "pdf_editor.py"), encoding="utf-8").read()
svc = open(os.path.join(ts.ROOT, "pdf_service.py"), encoding="utf-8").read()
check("Oberfläche: harden_dll_search vor Qt und vor allen anderen Programm-Modulen",
      gui.index("harden_dll_search()") < gui.index("import security as sec") < gui.index("from PySide6"))
check("Dienst: harden_dll_search als erster Schritt in main()",
      svc.index("harden_dll_search()") < svc.index("import sandbox\n"))
check("SetDefaultDllDirectories mit LOAD_LIBRARY_SEARCH_DEFAULT_DIRS (0x1000)",
      dg.LOAD_LIBRARY_SEARCH_DEFAULT_DIRS == 0x1000 and "SetDefaultDllDirectories" in inspect.getsource(dg.harden_dll_search))

print("\n== Windows-Start ohne Abschwächungen (statisch – NICHT unter Windows ausgeführt) ==")
sb_src = open(os.path.join(ts.ROOT, "sandbox.py"), encoding="utf-8").read()
check("Start mit CreateProcessW (kein CreateProcessAsUserW/CreateRestrictedToken mehr aufgerufen)",
      "k32.CreateProcessW(" in sb_src and "adv.CreateProcessAsUserW(" not in sb_src
      and "adv.CreateRestrictedToken(" not in sb_src)
check("Programmdatei ausdrücklich angegeben (lpApplicationName = cmd[0])", "CreateProcessW(cmd[0]," in sb_src)
check("Privilegien am angehaltenen Prozess entfernt, vor der Prüfung von aussen",
      sb_src.index("strip_privileges(k32, adv, self.hproc)") < sb_src.index("self.outer = (job_checks("))
check("Positivliste der Privilegien: nur SeChangeNotifyPrivilege", sandbox.ALLOWED_PRIVILEGES == {"SeChangeNotifyPrivilege"})
check("Keine Parameter zum Weglassen von Schutzmassnahmen",
      list(inspect.signature(sandbox.start_service).parameters) == ["cmd"]
      and not inspect.signature(sandbox.mitigation_words).parameters
      and "start_options" not in inspect.signature(client.ServiceClient.__init__).parameters
      and "restricted_token" not in sb_src and "skip_mitigations" not in sb_src)
check("Diagnose startet nur die vollständige Variante", "_variants" not in gui and '"variant": "voll"' in gui)
check("Alle Mitigationen immer gesetzt", sandbox.mitigation_words() == (sum(sandbox.M1.values()), sum(sandbox.M2.values())))
check("Aussenprüfung umfasst DEP", any(p == 0 for p, _m, _n in sandbox.MITIGATION_CHECKS))
svc_main = open(os.path.join(ts.ROOT, "pdf_service.py"), encoding="utf-8").read()
check("ACG: vom Dienst selbst gesetzt, vor dem Laden der Engine (import service)",
      "enable_dynamic_code_prohibition()" in svc_main
      and svc_main.index("enable_dynamic_code_prohibition()") < svc_main.index("import service"))
check("ACG: von innen UND von aussen nach der Begrüssung geprüft",
      any(p == 2 for p, _m, _n in sandbox.LATE_MITIGATION_CHECKS)
      and "mitigation_checks(k32, me, late=True)" in sb_src
      and "mitigation_checks(k32, self.hproc, late=True)" in sb_src
      and "self.proc.verify_outer()" in open(os.path.join(ts.ROOT, "client.py"), encoding="utf-8").read())
check("Kommandozeile als beschreibbarer Puffer (CreateProcessW darf sie ändern)",
      "create_unicode_buffer(subprocess.list2cmdline(cmd))" in sb_src)

sys.exit(ts.finish(_WORK))
