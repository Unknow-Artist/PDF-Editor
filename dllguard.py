# -*- coding: utf-8 -*-
"""
DLL-/Bibliotheks-Positivliste (ab 2.0.1) – für Oberfläche UND PDF-Dienst, ohne Qt und ohne PDF-Engine.

Bis 2.0.0 hat die Modulprüfung unbekannte DLL-Pfade akzeptiert (nur Benutzer-/Temp-Ordner galten als Fehler) und
den Inhalt nicht geprüft. Ab 2.0.1 gilt eine Positivliste:

1. Programmdateien (alle .dll/.pyd bzw. .so im Programmordner der jeweiligen Anwendung): relativer Pfad und
   SHA-256 müssen in der beim Bauen erzeugten Liste «dll-positivliste.json» stehen. Unbekannte oder veränderte
   Dateien -> Verstoss.
2. Betriebssystem-Bibliotheken: nur aus den Systemordnern (Windows: System32 und WinSxS, über die Windows-API
   ermittelt; Linux ab 2.1.0: aus der tatsächlichen Umgebung ermittelt – linuxpaths.trusted_system_dirs(): FHS-Ordner
   wie /usr/lib*, /lib* bzw. unter NixOS die Nix-Store-Pfade der Laufzeit-Closure, konfigurierbar über
   «linux-pfade.json» oder PDFEDITOR_SYSTEM_LIB_DIRS), und nur wenn die Datei einem vertrauenswürdigen Besitzer
   gehört (Windows: TrustedInstaller, SYSTEM, Administratoren; Linux: root, nicht für Gruppe/alle beschreibbar).
3. Alles andere (Benutzerordner, Downloads, Temp, Netzlaufwerke, unbekannte Ordner) -> Verstoss. Es gibt keine
   Pauschalausnahmen.

Der Pfad jeder Datei wird über einen geöffneten Handle aufgelöst (Windows: GetFinalPathNameByHandleW, geöffnet
ohne Schreib-/Löschfreigabe; Linux: realpath + fstat) – Verknüpfungen/Junctions führen nicht an der Liste vorbei.
Geprüfte Module werden mit (Grösse, Änderungszeit, Datei-ID) gemerkt; neu geladene Module werden bei jeder
weiteren Prüfung nachgeprüft (ModuleGuard.recheck). Geladene Images sind unter Windows gegen Überschreiben
geschützt.

Zusätzlich setzt harden_dll_search() als ERSTEN Schritt die sichere DLL-Suchreihenfolge
(SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)): Programmordner, System32 und ausdrücklich
hinzugefügte Ordner – NICHT mehr PATH und nicht das aktuelle Verzeichnis (z. B. «Downloads» beim Doppelklick).
"""
import hashlib
import json
import os
import stat
import sys

MANIFEST_NAME = "dll-positivliste.json"
EXCEPTIONS_NAME = "dll-ausnahmen.json"     # optional, nur im (für Benutzer schreibgeschützten) Programmordner
LOAD_LIBRARY_SEARCH_DEFAULT_DIRS = 0x00001000
TRUSTED_OWNER_SIDS = {
    "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464",    # NT SERVICE\TrustedInstaller
    "S-1-5-18",                                                          # SYSTEM
    "S-1-5-32-544",                                                      # Administratoren
}
# Bis 2.0.2 fest verdrahtet; ab 2.1.0 nur noch die FHS-Kandidaten – massgeblich ist linux_system_dirs()
# (linuxpaths.trusted_system_dirs: Konfiguration -> Umgebung -> Ableitung, jeweils mit Vertrauensprüfung).
LINUX_SYSTEM_DIRS = ("/usr/lib", "/usr/lib64", "/lib", "/lib64", "/usr/local/lib")
EXTENSIONS_WIN = (".dll", ".pyd")
EXTENSIONS_POSIX = (".so",)


class GuardError(Exception):
    pass


def _is_lib(name):
    n = name.lower()
    if sys.platform == "win32":
        return n.endswith(EXTENSIONS_WIN)
    return n.endswith(EXTENSIONS_POSIX) or ".so." in n


def sha256_path(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------
# Beim Bauen: Positivliste erzeugen
# --------------------------------------------------------------------------
def write_manifest(app_root, app_name, exclude_dirs=()):
    """Alle Bibliotheken unter app_root mit relativem Pfad und SHA-256 erfassen (build.py). exclude_dirs:
    Unterordner (relativ), die NICHT zu dieser Anwendung gehören (z. B. der Ordner des PDF-Dienstes)."""
    files = {}
    # Die Programmdatei selbst ist ebenfalls ein geladenes Modul (Windows: EnumProcessModules liefert sie mit)
    exe = app_name + (".exe" if sys.platform == "win32" else "")
    p = os.path.join(app_root, exe)
    if os.path.isfile(p) and not os.path.islink(p):
        files[exe] = sha256_path(p)
    for dirpath, dirs, names in os.walk(app_root):
        if dirpath == app_root:
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
        for n in names:
            p = os.path.join(dirpath, n)
            if _is_lib(n) and not os.path.islink(p):
                rel = os.path.relpath(p, app_root).replace(os.sep, "/")
                files[rel] = sha256_path(p)
    data = {"schema": 1, "app": app_name, "files": dict(sorted(files.items()))}
    with open(os.path.join(app_root, MANIFEST_NAME), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")
    return len(files)


def load_manifest(app_root):
    p = os.path.join(app_root, MANIFEST_NAME)
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("files"), dict):
        return None
    files = {}
    for k, v in data["files"].items():
        if isinstance(k, str) and isinstance(v, str) and len(v) == 64 and ".." not in k.split("/"):
            files[k] = v
    return files


def load_exceptions(app_root):
    """
    Optionale, vom Administrator gepflegte Ausnahmen für Fremd-DLLs, die ein Sicherheitsprodukt (z. B.
    Virenschutz) in die Prozesse lädt: «dll-ausnahmen.json» im Programmordner (nur für Administratoren
    beschreibbar), Inhalt {"files": {"<vollständiger Pfad>": "<sha256>"}}. Nur exakt diese Datei mit genau
    diesem Inhalt wird zugelassen – keine Ordner, keine Platzhalter.
    """
    try:
        with open(os.path.join(app_root, EXCEPTIONS_NAME), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    files = data.get("files") if isinstance(data, dict) else None
    for k, v in (files.items() if isinstance(files, dict) else ()):
        if isinstance(k, str) and os.path.isabs(k) and isinstance(v, str) and len(v) == 64 and "*" not in k:
            out[_norm(k)] = v.lower()
    return out


# --------------------------------------------------------------------------
# Sichere Suchreihenfolge (Windows)
# --------------------------------------------------------------------------
def harden_dll_search():
    """Als ERSTER Schritt von Oberfläche und Dienst. Rückgabe (ok, detail). Unter Linux nichts zu tun."""
    if sys.platform != "win32":
        return True, "nicht Windows"
    import ctypes                                              # pragma: no cover - nur Windows
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.SetDefaultDllDirectories.argtypes = [ctypes.c_uint32]
    k32.SetDefaultDllDirectories.restype = ctypes.c_int
    if not k32.SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS):
        return False, "SetDefaultDllDirectories: Fehler %d" % ctypes.get_last_error()
    k32.SetDllDirectoryW.argtypes = [ctypes.c_wchar_p]
    return True, "LOAD_LIBRARY_SEARCH_DEFAULT_DIRS"


ProcessImageLoadPolicy = 10
IMAGE_LOAD_NO_REMOTE = 0x1              # keine DLLs von Netzlaufwerken/UNC-Pfaden
IMAGE_LOAD_NO_LOW_LABEL = 0x2           # keine DLLs mit niedriger Integritätsstufe (z. B. aus «Downloads»-Sandboxen)


def harden_image_loading():
    """
    Ab 2.0.2 für die OBERFLÄCHE (der Dienst erhält diese und weitere Mitigationen schon beim Start, sandbox.py):
    Windows lädt ab hier keine DLLs mehr von Netzwerkpfaden und keine mit niedriger Integritätsstufe
    (SetProcessMitigationPolicy, ProcessImageLoadPolicy; nicht wieder aufhebbar). Bewusst NICHT gesetzt:
    «System32 bevorzugen» (ältere System-C++-Laufzeit statt der mitgelieferten würde Qt zum Absturz bringen) und
    «Erweiterungspunkte sperren» (würde Bedienungshilfen/Eingabemethoden mit globalen Hooks ausschliessen).
    Rückgabe (ok, detail). Unter Linux nichts zu tun.
    """
    if sys.platform != "win32":
        return True, "nicht Windows"
    import ctypes                                              # pragma: no cover - nur Windows
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.SetProcessMitigationPolicy.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t]
    k32.SetProcessMitigationPolicy.restype = ctypes.c_int
    k32.GetProcessMitigationPolicy.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t]
    k32.GetProcessMitigationPolicy.restype = ctypes.c_int
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    want = IMAGE_LOAD_NO_REMOTE | IMAGE_LOAD_NO_LOW_LABEL
    flags = ctypes.c_uint32(want)
    if not k32.SetProcessMitigationPolicy(ProcessImageLoadPolicy, ctypes.byref(flags), 4):
        return False, "SetProcessMitigationPolicy(ImageLoad): Fehler %d" % ctypes.get_last_error()
    got = ctypes.c_uint32(0)
    if not k32.GetProcessMitigationPolicy(k32.GetCurrentProcess(), ProcessImageLoadPolicy, ctypes.byref(got), 4):
        return False, "GetProcessMitigationPolicy(ImageLoad): Fehler %d" % ctypes.get_last_error()
    if got.value & want != want:
        return False, "ImageLoad-Richtlinie nicht aktiv (0x%X)" % got.value
    return True, "ImageLoad 0x%X (keine Netzwerk-DLLs, keine DLLs niedriger Integrität)" % got.value


# --------------------------------------------------------------------------
# Geladene Module ermitteln
# --------------------------------------------------------------------------
def loaded_modules():
    """Pfade aller geladenen Bibliotheken des eigenen Prozesses (None = nicht ermittelbar)."""
    if sys.platform == "win32":                                # pragma: no cover - nur Windows
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.K32EnumProcessModulesEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                                ctypes.POINTER(wintypes.DWORD), wintypes.DWORD]
        k32.K32GetModuleFileNameExW.argtypes = [wintypes.HANDLE, wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD]
        hp = k32.GetCurrentProcess()
        need = wintypes.DWORD(0)
        arr = (wintypes.HANDLE * 4096)()
        if not k32.K32EnumProcessModulesEx(hp, arr, ctypes.sizeof(arr), ctypes.byref(need), 0x03):
            return None
        out = []
        for i in range(min(need.value // ctypes.sizeof(wintypes.HANDLE), 4096)):
            buf = ctypes.create_unicode_buffer(32768)
            if k32.K32GetModuleFileNameExW(hp, arr[i], buf, 32768):
                out.append(buf.value)
        return out
    try:
        out = []
        with open("/proc/self/maps") as f:
            for ln in f:
                parts = ln.split(None, 5)
                if len(parts) == 6 and parts[5].startswith("/"):
                    p = parts[5].rstrip("\n")
                    if p.endswith(" (deleted)"):
                        # Gelöschte Datei bzw. memfd («/memfd:NAME (deleted)»): AUSFÜHRBAR eingeblendet ist das
                        # nachgeladener Code -> Verstoss. Ab 2.1.0 (VM-Test NixOS/Wayland): nur lesbar/schreibbar
                        # eingeblendet sind es Daten (z. B. «/memfd:wayland-cursor», gemeinsamer Speicher mit dem
                        # Compositor) – kein Programmcode, keine Bibliothek.
                        if "x" in parts[1]:
                            out.append(p)
                    elif _is_lib(os.path.basename(p)):
                        out.append(p)
        return sorted(set(out))
    except OSError:
        return None


# --------------------------------------------------------------------------
# Datei öffnen, Endpfad und Besitzer bestimmen
# --------------------------------------------------------------------------
def _win_final_path_and_owner(path):                          # pragma: no cover - nur Windows
    """Öffnet die Datei OHNE Schreib-/Löschfreigabe, liefert (Endpfad, Besitzer-SID, handle-schliessen)."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                wintypes.DWORD, wintypes.HANDLE]
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    adv.GetSecurityInfo.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p),
                                    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    adv.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING = 0x80000000, 0x1, 3
    READ_CONTROL = 0x00020000
    h = k32.CreateFileW(path, GENERIC_READ | READ_CONTROL, FILE_SHARE_READ, None, OPEN_EXISTING, 0x80, None)
    if h in (None, wintypes.HANDLE(-1).value, ctypes.c_void_p(-1).value):
        raise GuardError("nicht ohne Schreibfreigabe zu öffnen (Fehler %d)" % ctypes.get_last_error())
    buf = ctypes.create_unicode_buffer(32768)
    n = k32.GetFinalPathNameByHandleW(h, buf, 32768, 0)
    if not n or n >= 32768:
        k32.CloseHandle(h)
        raise GuardError("Endpfad nicht ermittelbar")
    final = buf.value
    if final.startswith("\\\\?\\UNC\\"):
        final = "\\\\" + final[8:]
    elif final.startswith("\\\\?\\"):
        final = final[4:]
    owner, sd = ctypes.c_void_p(), ctypes.c_void_p()
    rc = adv.GetSecurityInfo(h, 1, 0x1, ctypes.byref(owner), None, None, None, ctypes.byref(sd))   # SE_FILE_OBJECT
    sid = None
    if rc == 0 and owner.value:
        s = wintypes.LPWSTR()
        if adv.ConvertSidToStringSidW(owner, ctypes.byref(s)):
            sid = s.value
            k32.LocalFree(s)
    if sd.value:
        k32.LocalFree(sd)
    return final, sid, (lambda: k32.CloseHandle(h))


def _win_system_dirs():                                       # pragma: no cover - nur Windows
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    buf = ctypes.create_unicode_buffer(32768)
    k32.GetSystemDirectoryW(buf, 32768)
    sysdir = buf.value
    k32.GetWindowsDirectoryW(buf, 32768)
    windir = buf.value
    return [sysdir, os.path.join(windir, "WinSxS")]


def linux_system_dirs(app_root=None):
    """(Ordner, Problem) – vertrauenswürdige Linux-Systemordner (ab 2.1.0, NixOS-fähig). Problem ist None oder der
    Grund, warum eine ausdrückliche Angabe abgelehnt wurde; dann gilt KEIN Systemordner (fail-closed)."""
    import linuxpaths
    try:
        return linuxpaths.trusted_system_dirs(app_root), None
    except linuxpaths.LinuxPathError as ex:
        return [], "Systemordner-Konfiguration ungültig: %s" % ex


def _linux_root_uids():
    """root und – NUR in einem eigenen User-Namensraum, in dem root von aussen nicht abgebildet ist – die
    «overflow»-Kennung, als die Dateien von root dort erscheinen (Linux-Entwicklungs-Sandbox des Dienstes).
    Einschränkung (dokumentiert): Dort ist root nicht von anderen nicht abgebildeten Benutzern unterscheidbar."""
    uids = {0}
    try:
        with open("/proc/self/uid_map") as f:
            rows = [tuple(int(x) for x in ln.split()) for ln in f if ln.strip()]
        if not any(outer <= 0 < outer + cnt for _inner, outer, cnt in rows):
            with open("/proc/sys/kernel/overflowuid") as f:
                uids.add(int(f.read().strip() or 65534))
    except (OSError, ValueError):
        uids.add(65534) if os.path.exists("/proc/self/ns/user") and _in_userns() else None
    return uids


def _in_userns():
    try:
        with open("/proc/self/uid_map") as f:
            return f.read().split() != ["0", "0", "4294967295"]
    except OSError:
        return False


def _norm(p):
    return os.path.normcase(os.path.normpath(p))


def _under(path, base):
    path, base = _norm(path), _norm(base)
    return path == base or path.startswith(base.rstrip("\\/") + os.sep)


# --------------------------------------------------------------------------
# Prüfung
# --------------------------------------------------------------------------
class ModuleGuard:
    """
    app_root: Programmordner der Anwendung (enthält dll-positivliste.json).
    dev_roots: NUR Entwicklung (nicht gefroren): Ordner der Python-Installation/venv, deren Bibliotheken ohne
               Liste zugelassen sind. Im fertigen Programm ist dev_roots leer – dort gilt nur die Positivliste.
    """

    def __init__(self, app_root, manifest=None, dev_roots=(), system_dirs=None, pinned=None):
        self.app_root = os.path.realpath(app_root)
        # ab 2.1.0 (Linux, Entwicklung): einzelne Dateien mit fester Prüfsumme (Engine-.so laut Lock), die VOR den
        # Entwicklungsordnern geprüft werden – auch im Quellmodus lädt der Dienst nur das geprüfte Engine-Wheel.
        self.pinned = {os.path.realpath(k): v for k, v in (pinned or {}).items()}
        self.manifest = manifest if manifest is not None else load_manifest(self.app_root)
        self.exceptions = load_exceptions(self.app_root)
        self.dev_roots = [os.path.realpath(d) for d in dev_roots if d]
        self.config_problem = None
        if system_dirs is None:
            if sys.platform == "win32":
                system_dirs = _win_system_dirs()
            else:                                              # ab 2.1.0: aus der Umgebung (NixOS-fähig)
                system_dirs, self.config_problem = linux_system_dirs(self.app_root if getattr(sys, "frozen", False)
                                                                     else None)
        self.system_dirs = [os.path.realpath(d) if sys.platform != "win32" else d for d in system_dirs]
        self.ok_cache = {}

    def _check_one(self, path):
        """Rückgabe None (in Ordnung) oder Text des Verstosses."""
        if path.endswith(" (deleted)"):
            return "gelöschte Datei geladen: %s" % path
        if sys.platform == "win32":                            # pragma: no cover - nur Windows
            try:
                final, owner, close = _win_final_path_and_owner(path)
            except GuardError as ex:
                return "%s: %s" % (path, ex)
            try:
                return self._classify(path, final, owner, lambda: sha256_path(final))
            finally:
                close()
        try:
            fd = os.open(path, os.O_RDONLY)
        except OSError as ex:
            return "%s: nicht lesbar (%s)" % (path, ex.strerror)
        try:
            st = os.fstat(fd)
            final = os.path.realpath(path)
            st2 = os.stat(final)
            if (st.st_dev, st.st_ino) != (st2.st_dev, st2.st_ino):
                return "%s: Datei während der Prüfung ersetzt" % path
            trusted = st.st_uid in _linux_root_uids() and not (st.st_mode & (stat.S_IWGRP | stat.S_IWOTH))

            def digest():
                h = hashlib.sha256()
                os.lseek(fd, 0, 0)
                while True:
                    b = os.read(fd, 1 << 20)
                    if not b:
                        break
                    h.update(b)
                return h.hexdigest()
            return self._classify(path, final, "root" if trusted else "andere", digest)
        finally:
            os.close(fd)

    def _classify(self, path, final, owner, digest):
        want_pin = self.pinned.get(final)
        if want_pin is not None:
            return None if digest() == want_pin else "%s: Inhalt verändert (SHA-256 laut Engine-Lock)" % final
        if _under(final, self.app_root):
            if self.manifest is None:
                if any(_under(final, d) for d in self.dev_roots):
                    return None
                return "%s: Positivliste fehlt" % final
            rel = os.path.relpath(_norm(final), _norm(self.app_root)).replace(os.sep, "/")
            want = {k.lower() if sys.platform == "win32" else k: v for k, v in self.manifest.items()}
            key = rel.lower() if sys.platform == "win32" else rel
            if key not in want:
                return "%s: nicht in der Positivliste" % final
            if digest() != want[key]:
                return "%s: Inhalt verändert (SHA-256 stimmt nicht)" % final
            return None
        if any(_under(final, d) for d in self.system_dirs):
            trusted = owner in TRUSTED_OWNER_SIDS if sys.platform == "win32" else owner == "root"
            if not trusted:
                return "%s: Systemordner, aber nicht vertrauenswürdiger Besitzer (%s)" % (final, owner)
            return None
        if any(_under(final, d) for d in self.dev_roots):
            return None
        want = self.exceptions.get(_norm(final))
        if want is not None:                   # vom Administrator ausdrücklich zugelassen: genau diese Datei
            return None if digest() == want else "%s: Ausnahme vorhanden, aber Inhalt verändert" % final
        return "%s: ausserhalb von Programm- und Systemordnern" % final

    def check(self, modules=None):
        """Alle (bzw. die übergebenen) Module prüfen. Rückgabe (ok, verstösse, anzahl)."""
        mods = loaded_modules() if modules is None else modules
        if mods is None:
            return False, ["Liste der geladenen Bibliotheken nicht ermittelbar"], 0
        bad = [self.config_problem] if self.config_problem else []
        for m in mods:
            try:
                st = os.stat(m.replace(" (deleted)", ""))
                key = (m, st.st_size, st.st_mtime_ns, getattr(st, "st_ino", 0))
            except OSError:
                key = None
            if key is not None and self.ok_cache.get(m) == key:
                continue
            problem = self._check_one(m)
            if problem:
                bad.append(problem)
            elif key is not None:
                self.ok_cache[m] = key
        return not bad, bad, len(mods)

    recheck = check


def default_guard():
    """Wächter für den laufenden Prozess: gefroren -> Programmordner + Positivliste (ohne Ausnahmen);
    Entwicklung -> zusätzlich die Ordner der Python-Installation (Ergebnis nur als Entwicklungsnachweis)."""
    if getattr(sys, "frozen", False):
        root = os.path.dirname(os.path.abspath(sys.executable))
        return ModuleGuard(root)
    here = os.path.dirname(os.path.abspath(__file__))
    return ModuleGuard(here, manifest=load_manifest(here),
                       dev_roots=[sys.prefix, sys.base_prefix, sys.exec_prefix, here],
                       pinned=engine_pins_from_lock(here) if sys.platform.startswith("linux") else None)


ENGINE_PINS_ENV = "PDFEDITOR_ENGINE_PINS"


_DEV_PINS = None                                 # im Dienst vor der Sandbox gelesen (preload_dev_engine_pins)


def preload_dev_engine_pins():
    """ab 2.1.2, nur Quellmodus: Prüfsummendatei im Dienst lesen und prüfen, solange der echte Besitzer sichtbar ist
    (im User-Namensraum erscheint root als «nobody», und die Datei ist nicht eingebunden)."""
    global _DEV_PINS
    _DEV_PINS = _dev_engine_pins({})


def _dev_engine_pins(cfg):
    """
    ab 2.1.0, nur Quellmodus unter Nix (devShell im flake.nix): Die Engine stammt aus dem gegen engine-build.lock.json
    geprüften Wheel, autoPatchelf hat die .so aber angepasst – deren Prüfsummen erzeugt der Nix-Bau in eine eigene,
    root-eigene Datei im Store; PDFEDITOR_ENGINE_PINS zeigt darauf. Im Paket («paket» in linux-pfade.json) ignoriert.
    Ungültig oder nicht vertrauenswürdig -> {} (dann gelten die strengeren Werte aus dem Lock: fail-closed).
    """
    path = os.environ.get(ENGINE_PINS_ENV)
    if not path or cfg.get("paket"):
        return {}
    if _DEV_PINS is not None:
        return dict(_DEV_PINS)
    try:
        import linuxpaths
        if not os.path.realpath(path).startswith(linuxpaths.NIX_STORE + "/") \
                or linuxpaths.trust_problem(path) is not None:
            return {}
        with open(path, encoding="utf-8") as f:
            files = json.load(f).get("engine_native_files", {})
    except (OSError, ValueError, AttributeError, ImportError):
        return {}
    if not isinstance(files, dict):
        return {}
    out = {p: d for p, d in files.items() if isinstance(p, str) and os.path.isabs(p) and isinstance(d, str)
           and len(d) == 64 and os.path.exists(p)}
    return out if len(out) == len(files) else {}


def engine_pins_from_lock(root):
    """
    ab 2.1.0 (Linux, Quellmodus): {Pfad der installierten Engine-.so: SHA-256 laut engine-build.lock.json
    (platforms[...]["native_files"])}. Ohne Lock oder ohne installierte Engine: leer (Entwicklungsnachweis wie bisher).
    Die Engine wird dabei NICHT importiert (Ordner über importlib.util.find_spec).
    """
    try:
        import linuxpaths
        cfg = linuxpaths.load_config(root) or {}
    except Exception:
        cfg = {}
    if cfg.get("engine_native_files"):
        # Paket (Nix): Prüfsummen NACH autoPatchelf, im Paketbau aus dem geprüften Wheel (SHA-256 laut Lock) erzeugt
        return {p: d for p, d in cfg["engine_native_files"].items() if os.path.exists(p)}
    pins = _dev_engine_pins(cfg)
    if pins:
        return pins
    try:
        import enginelock
        with open(os.path.join(root, "engine-build.lock.json"), encoding="utf-8") as f:
            lock = enginelock.select(json.load(f))
    except (OSError, ValueError, ImportError):
        return {}
    files = (lock or {}).get("native_files") or {}
    out = {}
    for d in linuxpaths.engine_dirs():
        for rel, digest in files.items():
            p = os.path.join(d, rel.split("/", 1)[1] if rel.startswith("pymupdf/") else rel)
            if os.path.exists(p) and isinstance(digest, str) and len(digest) == 64:
                out[p] = digest
    return out
