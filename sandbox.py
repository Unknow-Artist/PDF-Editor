# -*- coding: utf-8 -*-
"""
Sandbox für den PDF-Dienst (ab 2.0). Kein Qt, keine PDF-Engine – nur ctypes und Standardbibliothek.

Windows 11 (Produktivbetrieb) – Start durch die Oberfläche, Rechte werden VOR dem ersten Befehl gesetzt:
  1. Start mit CreateProcessW + AppContainer-Attribut (ab 2.0.1; kein Privileg nötig, auch nicht für
     Standardbenutzer), angehalten. Danach entfernt die Oberfläche am angehaltenen Prozess ALLE Privilegien
     ausser SeChangeNotify endgültig (SE_PRIVILEGE_REMOVED) und prüft das (Positivliste).
  2. AppContainer ohne Fähigkeiten (keine «capabilities»): eigenes Profil «Timo.PDFEditor.PdfService»,
     Integritätsstufe «niedrig». Folge (vom Betriebssystem durchgesetzt):
       - kein Netzwerk (auch nicht localhost) – Windows-Filterplattform sperrt AppContainer ohne internetClient,
       - kein Zugriff auf Benutzerdateien (Dokumente, Desktop, Downloads, %TEMP% …),
       - kein Schreiben ausserhalb des eigenen AppContainer-Ordners.
  3. Job-Objekt: höchstens 1 Prozess, Speichergrenze, Prozessende beim Schliessen, Absturz ohne Dialog,
     UI-Einschränkungen (Zwischenablage, Desktop, Systemeinstellungen, globale Atome, fremde Fenster-Handles),
     ab 2.0.2 harte CPU-Ratenbegrenzung (limits.SERVICE_CPU_RATE_PERCENT; zusätzlich zur Zeitgrenze je Anfrage).
  3a. LPAC (Less Privileged AppContainer, ab 2.0.2 eingebaut, standardmässig AUS – siehe LPAC_ENABLED): ohne die
     Gruppe «ALLE ANWENDUNGSPAKETE»; Zugriff nur noch auf Objekte, die «ALLE EINGESCHRÄNKTEN ANWENDUNGSPAKETE»
     (S-1-15-2-2) ausdrücklich freigeben.
  4. Prozessmitigationen: keine Kindprozesse, kein dynamischer Code (ACG – vom Dienst selbst als erster Schritt
     gesetzt, vor der Engine; siehe ACG_CREATION_BIT), DLLs nur lokal und nicht mit
     niedriger Integritätsstufe (vom Dienst selbst geschriebene DLLs sind nicht ladbar), System32 bevorzugt,
     keine Nicht-System-Schriften über GDI, keine Erweiterungspunkte (AppInit-DLLs …), striktes Handle-
     Verhalten, ASLR erzwungen, Heap-Fehler beenden den Prozess, Modul-Manipulationsschutz.
  5. Vererbte Handles: genau die zwei Pipe-Enden (PROC_THREAD_ATTRIBUTE_HANDLE_LIST).
  6. Prüfung VON AUSSEN (Oberfläche, vor dem Fortsetzen des angehaltenen Prozesses): Token ist AppContainer,
     Integritätsstufe ≤ niedrig, keine Fähigkeiten, nur SeChangeNotifyPrivilege, Prozess im Job, Job-
     Grenzen gesetzt, DEP/ASLR/ACG/Handle/Erweiterungspunkte/Schriften/DLL-Laden/Kindprozesse aktiv.
  7. Prüfung VON INNEN (Dienst, vor jeder PDF-Verarbeitung): dieselben Token-/Job-/Mitigationswerte, dazu
     praktische Proben: Netzwerkverbindung wird verweigert, Testdatei im Benutzerordner nicht lesbar und
     nicht schreibbar, Prozessstart verweigert; nach dem Laden der Engine und vor JEDER Anfrage: geladene
     DLLs nur laut Positivliste (dllguard.py: Programmdateien mit SHA-256, Systemdateien nur aus System32/WinSxS
     mit vertrauenswürdigem Besitzer).
  Schlägt irgendein Schritt oder eine Prüfung fehl: Dienst wird beendet, keine PDF-Verarbeitung (fail-closed).

Linux und NixOS (ab 2.1.0 Produktivbetrieb, KEIN Nachweis für Windows; Einzelheiten und Gegenüberstellung zum
AppContainer: docs/SECURITY_LINUX_NIXOS_SANDBOX.md):
  1. Start durch die Oberfläche in einer EIGENEN cgroup v2 (statt Job-Objekt): systemd-run --user --scope bzw. als
     root eine eigene cgroup – memory.max = SERVICE_MEMORY_MB, memory.swap.max = 0, cpu.max = SERVICE_CPU_RATE_PERCENT
     der gesamten Rechenleistung, pids.max = SERVICE_PIDS_MAX. Optional als socket-aktivierte systemd-Unit mit
     DynamicUser (äussere Schicht, NixOS-Modul).
  2. Der Dienst sperrt sich selbst, BEVOR er die PDF-Engine lädt (apply_linux_self_sandbox): eigener User-, Mount-,
     Netz-, IPC-, UTS-, PID- und cgroup-Namensraum (nur die eigene UID abgebildet); Wächterprozess + Dienst als PID 1;
     pivot_root in ein tmpfs mit read-only-Binds NUR der nötigen Ordner (Programm, Python, Engine, vertrauenswürdige
     Systembibliotheken – FHS bzw. Nix-Store-Closure –, Schriften, drei Gerätedateien), eigenes /proc; leeres Netz
     (nur «lo», ausgeschaltet); Landlock (nur Lesen in den eingebundenen Ordnern); Ressourcengrenzen; alle
     Capabilities abgegeben (Bounding/Ambient/Inheritable leer, Securebits gesperrt); W^X (PR_SET_MDWE + seccomp);
     zuletzt seccomp-bpf mit Positivliste (seccompbpf.py), alles andere beendet den Prozess.
  3. Prüfung VON INNEN (inner_checks) und VON AUSSEN (_LinuxProc.verify_outer) mit OK/FAIL je Massnahme, analog zu
     Windows. Schlägt irgendein Schritt oder eine Prüfung fehl: Dienst wird beendet, keine PDF-Verarbeitung.
"""
import errno
import os
import secrets
import socket as _socket_mod
import struct
import subprocess
import sys

APPCONTAINER_NAME = "Timo.PDFEditor.PdfService"
APPCONTAINER_DISPLAY = "PDF Editor – PDF-Dienst"
SERVICE_ARG = "--pdf-service"
from limits import SERVICE_MEMORY_MB, LINUX_MEMORY_MB, SERVICE_CPU_RATE_PERCENT    # noqa: E402  (zentral)
SERVICE_JOB_MEMORY_MB = SERVICE_MEMORY_MB
ROOT = os.path.dirname(os.path.abspath(__file__))
TEST_NET_ADDR = ("192.0.2.1", 443)       # TEST-NET-1 (RFC 5737): nie erreichbar, wird nur für die Sperrprobe genutzt
# LPAC (ab 2.0.2): vollständig eingebaut (Startattribut, Prüfung von aussen und innen, Programmordner-Recht für
# S-1-15-2-2 in build.py und Setup), aber standardmässig AUS, bis es unter Windows 11 getestet ist (offener Punkt O8).
# Einschalten: hier True setzen, neu bauen – build.py prüft den Start im Selbsttest; schlägt er fehl, wird nichts
# ausgeliefert (kein Rückfall auf den normalen AppContainer zur Laufzeit). Kein Schalter zur Laufzeit.
LPAC_ENABLED = False
APPCONTAINER_ALL_PACKAGES = "*S-1-15-2-1"              # «ALLE ANWENDUNGSPAKETE» (Dienst im AppContainer)
APPCONTAINER_ALL_RESTRICTED_PACKAGES = "*S-1-15-2-2"  # «ALLE EINGESCHRÄNKTEN ANWENDUNGSPAKETE» (nur mit LPAC)

class SandboxError(Exception):
    """Sandbox konnte nicht eingerichtet oder nicht bestätigt werden – keine PDF-Verarbeitung."""


def frozen():
    return bool(getattr(sys, "frozen", False))


def app_dir():
    return os.path.dirname(os.path.abspath(sys.executable)) if frozen() else ROOT


SERVICE_DIR = "PDF-Editor-Dienst"         # Unterordner des Programmordners (eigene PyInstaller-Anwendung)
SERVICE_EXE = "PDF-Editor-Dienst.exe" if sys.platform == "win32" else "PDF-Editor-Dienst"


def service_command():
    """
    Befehl für den Dienst. Fertiges Programm: EIGENE Programmdatei ohne Qt (PDF-Editor-Dienst\\PDF-Editor-Dienst.exe),
    die Oberfläche enthält keine PDF-Engine. Entwicklung: Python isoliert (-I) + pdf_service.py.
    """
    if frozen():
        exe = os.path.join(app_dir(), SERVICE_DIR, SERVICE_EXE)
        if not os.path.isfile(exe):
            raise SandboxError("Der PDF-Dienst fehlt im Programmordner (%s). Bitte das Programm neu installieren."
                               % os.path.join(SERVICE_DIR, SERVICE_EXE))
        return [exe, SERVICE_ARG]
    if sys.platform.startswith("linux"):
        # ab 2.1.0 (Paket, z. B. Nix): eigene Python-Umgebung für den Dienst OHNE Qt/PySide6 («dienst_python»)
        try:
            import linuxpaths
            py = (linuxpaths.load_config(ROOT) or {}).get("dienst_python")
        except Exception:
            raise SandboxError("linux-pfade.json ist ungültig – der PDF-Dienst startet nicht.")
        if py:
            prob = linuxpaths.trust_problem(py)
            if prob:
                raise SandboxError("Python des PDF-Dienstes nicht vertrauenswürdig (%s)." % prob)
            return [py, "-I", os.path.join(ROOT, "pdf_service.py"), SERVICE_ARG]
    return [source_python(), "-I", os.path.join(ROOT, "pdf_service.py"), SERVICE_ARG]


DEV_SITE_ENV = "PDFEDITOR_DEV_SITE_PACKAGES"
ENGINE_PINS_ENV = "PDFEDITOR_ENGINE_PINS"             # = dllguard.ENGINE_PINS_ENV


def source_python():
    """
    Interpreter für den Dienst im Quellmodus (auch für Prüfprozesse der Tests). Ab 2.1.2: Unter Windows ist
    .venv\\Scripts\\python.exe ein Weiterleiter, der den Basis-Interpreter als KINDPROZESS startet – im AppContainer
    verboten (Ende mit Code 101). Darum dort direkt der Basis-Interpreter; die Pakete der venv bekommt der Dienst
    über DEV_SITE_ENV (pdf_service.py, nur Quellmodus).
    """
    if sys.platform == "win32" and _dev_venv_site():
        return sys._base_executable
    return sys.executable


def _dev_venv_site():
    """Quellmodus in einer venv: deren site-packages (sonst None). Im fertigen Programm immer None."""
    if frozen() or sys.prefix == sys.base_prefix or not getattr(sys, "_base_executable", None):
        return None
    import sysconfig
    site = sysconfig.get_paths().get("purelib")
    return os.path.abspath(site) if site and os.path.isdir(site) else None


def grant_source_mode_read_access():
    """
    NUR Entwicklung/Prüfstand (Windows, Quellmodus). Vergibt KEINE neuen Rechte im ausgelieferten Programm.

    Der PDF-Dienst läuft im AppContainer OHNE Fähigkeiten und braucht Lese-/Ausführrecht (RX) auf die Dateien,
    aus denen er startet. Im fertigen Programm vergibt build.py (und das Setup) genau dieses Recht auf den
    Programmordner; aus dem Quellcode heraus – z. B. tests/run_all.py mit der .venv – fehlt es, der Container kann
    Python/Engine/Quelltext nicht lesen, und CreateProcessW startet den Dienst gar nicht erst
    («Verbindung unterbrochen, 0 Bytes»). Diese Hilfe vergibt dasselbe RX-Recht (nur Lesen/Ausführen – niemals
    Schreiben) auf die Quell-, Python- und venv-Ordner, damit der Dienst auch im Quellmodus startet.

    Fail-closed bleibt erhalten: im fertigen Programm (sys.frozen) und ausserhalb von Windows tut die Funktion
    nichts; sie verändert weder die Sandbox noch den Start des ausgelieferten Dienstes. Idempotent (RX ist schon da
    → icacls bestätigt nur). Gibt die Liste der Ordner zurück, denen das Recht (neu) zugesichert wurde.
    """
    if sys.platform != "win32" or frozen():
        return []
    sids = [APPCONTAINER_ALL_PACKAGES] + ([APPCONTAINER_ALL_RESTRICTED_PACKAGES] if LPAC_ENABLED else [])
    # Ordner, aus denen der Dienst im Quellmodus startet: Quelltext, venv, Basis-Python (stdlib/DLLs), Interpreter.
    targets, seen = [], set()
    for d in (ROOT, sys.prefix, sys.base_prefix, sys.exec_prefix,
              os.path.dirname(os.path.abspath(sys.executable))):
        key = os.path.normcase(os.path.abspath(d)) if d else ""
        if d and os.path.isdir(d) and key not in seen:
            seen.add(key)
            targets.append(d)
    for d in targets:
        for sid in sids:          # nur (RX); /T rekursiv, /C bei gesperrten Einzeldateien weiterlaufen, /Q still
            subprocess.run(["icacls", d, "/grant", "%s:(OI)(CI)(RX)" % sid, "/T", "/C", "/Q"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return targets


# ==========================================================================
# Windows: ctypes-Definitionen (feste Breiten, damit die Strukturen auf jeder Plattform gleich gross sind)
# ==========================================================================
if sys.platform == "win32":                                   # pragma: no cover - nur Windows
    import ctypes
    from ctypes import byref, sizeof, c_void_p, c_uint32, c_uint64, c_int32, c_uint16, c_size_t, c_wchar_p
else:
    import ctypes
    from ctypes import byref, sizeof, c_void_p, c_uint32, c_uint64, c_int32, c_uint16, c_size_t, c_wchar_p

DWORD = c_uint32
WORD = c_uint16
BOOL = c_int32
HANDLE = c_void_p


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", DWORD), ("lpReserved", c_wchar_p), ("lpDesktop", c_wchar_p), ("lpTitle", c_wchar_p),
                ("dwX", DWORD), ("dwY", DWORD), ("dwXSize", DWORD), ("dwYSize", DWORD),
                ("dwXCountChars", DWORD), ("dwYCountChars", DWORD), ("dwFillAttribute", DWORD),
                ("dwFlags", DWORD), ("wShowWindow", WORD), ("cbReserved2", WORD), ("lpReserved2", c_void_p),
                ("hStdInput", HANDLE), ("hStdOutput", HANDLE), ("hStdError", HANDLE)]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", HANDLE), ("hThread", HANDLE), ("dwProcessId", DWORD), ("dwThreadId", DWORD)]


class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", DWORD), ("lpSecurityDescriptor", c_void_p), ("bInheritHandle", BOOL)]


class SECURITY_CAPABILITIES(ctypes.Structure):
    _fields_ = [("AppContainerSid", c_void_p), ("Capabilities", c_void_p), ("CapabilityCount", DWORD),
                ("Reserved", DWORD)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(n, c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                         "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", DWORD), ("MinimumWorkingSetSize", c_size_t), ("MaximumWorkingSetSize", c_size_t),
                ("ActiveProcessLimit", DWORD), ("Affinity", c_size_t), ("PriorityClass", DWORD),
                ("SchedulingClass", DWORD)]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION), ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", c_size_t), ("JobMemoryLimit", c_size_t),
                ("PeakProcessMemoryUsed", c_size_t), ("PeakJobMemoryUsed", c_size_t)]


class JOBOBJECT_BASIC_UI_RESTRICTIONS(ctypes.Structure):
    _fields_ = [("UIRestrictionsClass", DWORD)]


class JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(ctypes.Structure):
    _fields_ = [("ControlFlags", DWORD), ("CpuRate", DWORD)]       # Union CpuRate/Weight/Min-Max: 4 Byte


class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", c_void_p), ("Attributes", DWORD)]


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", DWORD), ("HighPart", ctypes.c_int32)]


class LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", LUID), ("Attributes", DWORD)]


# Konstanten
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
CREATE_SUSPENDED = 0x00000004
# ab 2.1.2: DETACHED_PROCESS statt CREATE_NO_WINDOW. Mit CREATE_NO_WINDOW startet Windows 11 (gemessen: Build 26300)
# für ein Konsolenprogramm einen unsichtbaren conhost.exe als KINDPROZESS des Dienstes – den die Kindprozess-Sperre
# (richtig) verbietet; der Dienst endete dann schon beim Start mit 0xC0000142 (STATUS_DLL_INIT_FAILED). Ohne Konsole
# entsteht kein conhost; die Ein-/Ausgabe läuft ohnehin über die übergebenen Pipes. Die Kindprozess-Sperre bleibt.
# Das fertige Programm (Dienst ohne Konsole, --windowed) war nicht betroffen – nur der Quellmodus (python.exe).
DETACHED_PROCESS = 0x00000008
CREATE_UNICODE_ENVIRONMENT = 0x00000400
STARTF_USESTDHANDLES = 0x00000100
HANDLE_FLAG_INHERIT = 0x1
PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002
PROC_THREAD_ATTRIBUTE_MITIGATION_POLICY = 0x00020007
PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009
PROC_THREAD_ATTRIBUTE_JOB_LIST = 0x0002000D
PROC_THREAD_ATTRIBUTE_CHILD_PROCESS_POLICY = 0x0002000E
PROCESS_CREATION_CHILD_PROCESS_RESTRICTED = 0x01
PROC_THREAD_ATTRIBUTE_ALL_APPLICATION_PACKAGES_POLICY = 0x0002000F
PROCESS_CREATION_ALL_APPLICATION_PACKAGES_OPT_OUT = 0x01
TOKEN_QUERY, TOKEN_DUPLICATE, TOKEN_ASSIGN_PRIMARY = 0x0008, 0x0002, 0x0001
TOKEN_ADJUST_DEFAULT = 0x0080
TokenPrivileges, TokenIntegrityLevel, TokenIsAppContainer, TokenCapabilities, TokenAppContainerSid = 3, 25, 29, 30, 31
TokenIsLessPrivilegedAppContainer = 46
JobObjectBasicUIRestrictions, JobObjectExtendedLimitInformation = 4, 9
JobObjectCpuRateControlInformation = 15
JOB_OBJECT_CPU_RATE_CONTROL_ENABLE = 0x1
JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP = 0x4
JOB_CPU_FLAGS = JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP
JOB_CPU_RATE = SERVICE_CPU_RATE_PERCENT * 100          # Einheit: 1/100 Prozent der gesamten Rechenleistung
JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_LIMIT_FLAGS = (JOB_OBJECT_LIMIT_ACTIVE_PROCESS | JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_JOB_MEMORY
                   | JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE)
JOB_UI_LIMITS = 0x000000FF       # Handles, Zwischenablage lesen/schreiben, Systemparameter, Anzeige, Atome, Desktop, Abmelden
SECURITY_MANDATORY_LOW_RID = 0x1000
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
LIST_MODULES_ALL = 0x03

# Prozessmitigationen (winbase.h), erstes und zweites 64-Bit-Wort
M1 = {
    "DEP": 0x1, "SEHOP": 0x4,
    "FORCE_RELOCATE_IMAGES": 1 << 8, "HEAP_TERMINATE": 1 << 12, "BOTTOM_UP_ASLR": 1 << 16,
    "HIGH_ENTROPY_ASLR": 1 << 20, "STRICT_HANDLE_CHECKS": 1 << 24, "EXTENSION_POINT_DISABLE": 1 << 32,
    "FONT_DISABLE": 1 << 48, "IMAGE_LOAD_NO_REMOTE": 1 << 52,
    "IMAGE_LOAD_NO_LOW_LABEL": 1 << 56, "IMAGE_LOAD_PREFER_SYSTEM32": 1 << 60,
}
M2 = {"MODULE_TAMPERING_PROTECTION": 1 << 12, "RESTRICT_INDIRECT_BRANCH_PREDICTION": 1 << 16,
      "SPECULATIVE_STORE_BYPASS_DISABLE": 1 << 24}
# Kein dynamischer Code (ACG, PROCESS_CREATION_MITIGATION_POLICY_PROHIBIT_DYNAMIC_CODE_ALWAYS_ON = 1 << 36) wird
# NICHT beim Start gesetzt, sondern vom Dienst selbst als erster Schritt nach dem Python-Start
# (enable_dynamic_code_prohibition, pdf_service.main) – VOR dem Laden der Engine und vor jeder Anfrage.
# Grund (gemessen unter Windows 11 26H2): Das PyInstaller-Startprogramm lädt ctypes, und ctypes legt beim Import
# ausführbaren Speicher an (libffi); mit ACG ab Prozessbeginn bricht der Dienst daher mit MemoryError ab.
# Einmal gesetzt, kann ACG im Prozess nicht mehr aufgehoben werden. Geprüft wird es vom Dienst selbst
# (inner_checks) UND von aussen nach der Begrüssung (verify_outer) – fehlt es, wird kein PDF verarbeitet.
ACG_CREATION_BIT = 1 << 36
# Nicht gesetzt (bewusst, siehe Bericht): WIN32K_SYSTEM_CALL_DISABLE (PyInstaller-Startprogramm lädt user32),
# BLOCK_NON_MICROSOFT_BINARIES (Python-/MuPDF-DLLs sind nicht von Microsoft signiert), STRICT_CFG und
# CET-Schattenstapel im strikten Modus (nicht alle Module dafür übersetzt).

# Prüfung über GetProcessMitigationPolicy: (Richtlinie, Bitmaske, Name)
MITIGATION_CHECKS = [
    (0, 0b0001, "DEP (Datenausführungsverhinderung)"),
    (1, 0b0011, "ASLR (Bottom-up + erzwungene Verschiebung)"),
    (3, 0b0011, "Striktes Handle-Verhalten"),
    (6, 0b0001, "Erweiterungspunkte gesperrt"),
    (9, 0b0001, "Keine Nicht-System-Schriften (GDI)"),
    (10, 0b0111, "DLL-Laden: nicht entfernt, nicht niedrige Integrität, System32 zuerst"),
    (13, 0b0001, "Keine Kindprozesse"),
]
# Erst nach dem Start (vom Dienst selbst gesetzt) prüfbar – siehe ACG_CREATION_BIT
LATE_MITIGATION_CHECKS = [
    (2, 0b0001, "Kein dynamischer Code (ACG)"),
]
ProcessDynamicCodePolicy = 2
# ab 2.0.1: Positivliste – im Dienst-Token darf NUR dieses Privileg übrig sein (alle anderen werden am angehaltenen
# Prozess mit SE_PRIVILEGE_REMOVED endgültig entfernt und von aussen geprüft)
ALLOWED_PRIVILEGES = {"SeChangeNotifyPrivilege"}
# Privilegien, die einen Neustart/Herunterfahren erlauben würden (lokal/aus der Ferne). Der Dienst besitzt
# keines davon (strip_privileges lässt nur SeChangeNotifyPrivilege übrig), darum kann eine bösartige PDF aus dem
# Dienst heraus den Rechner NICHT neu starten. Ein Neustart bräuchte sonst eines dieser Privilegien ODER den
# Start von shutdown.exe (Kindprozess) – beides ist gesperrt. reboot_resistance_checks weist das nach, OHNE je
# eine Herunterfahren-Funktion (ExitWindowsEx/InitiateSystemShutdown) aufzurufen.
SHUTDOWN_PRIVILEGES = {"SeShutdownPrivilege", "SeRemoteShutdownPrivilege"}
SE_PRIVILEGE_REMOVED = 0x00000004
TOKEN_ADJUST_PRIVILEGES = 0x0020
ERROR_NOT_ALL_ASSIGNED = 1300
DANGEROUS_PRIVILEGES = {"SeDebugPrivilege", "SeImpersonatePrivilege", "SeAssignPrimaryTokenPrivilege",
                        "SeTcbPrivilege", "SeBackupPrivilege", "SeRestorePrivilege", "SeLoadDriverPrivilege",
                        "SeTakeOwnershipPrivilege", "SeCreateTokenPrivilege", "SeSecurityPrivilege",
                        "SeManageVolumePrivilege", "SeRelabelPrivilege", "SeCreateSymbolicLinkPrivilege",
                        "SeSystemEnvironmentPrivilege", "SeTrustedCredManAccessPrivilege"}


def mitigation_words():
    """Alle Mitigationen – ab 2.0.1 ohne Möglichkeit, einzelne wegzulassen (keine Abschwächung im Produktivcode)."""
    return sum(M1.values()), sum(M2.values())


def enable_dynamic_code_prohibition():                         # pragma: no cover - nur Windows
    """Dienst: ACG für den eigenen Prozess einschalten (nicht mehr aufhebbar). Rückgabe True bei Erfolg."""
    if sys.platform != "win32":
        return True
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.SetProcessMitigationPolicy.argtypes = [ctypes.c_int, c_void_p, c_size_t]
    k32.SetProcessMitigationPolicy.restype = BOOL
    flags = DWORD(0x1)                                    # PROCESS_MITIGATION_DYNAMIC_CODE_POLICY.ProhibitDynamicCode
    return bool(k32.SetProcessMitigationPolicy(ProcessDynamicCodePolicy, byref(flags), sizeof(flags)))


def _win():                                                   # pragma: no cover - nur Windows
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    ue = ctypes.WinDLL("userenv", use_last_error=True)
    for f, res, args in [
        (k32.CreatePipe, BOOL, [ctypes.POINTER(HANDLE), ctypes.POINTER(HANDLE), ctypes.POINTER(SECURITY_ATTRIBUTES), DWORD]),
        (k32.SetHandleInformation, BOOL, [HANDLE, DWORD, DWORD]),
        (k32.CloseHandle, BOOL, [HANDLE]),
        (k32.CreateJobObjectW, HANDLE, [c_void_p, c_wchar_p]),
        (k32.SetInformationJobObject, BOOL, [HANDLE, ctypes.c_int, c_void_p, DWORD]),
        (k32.QueryInformationJobObject, BOOL, [HANDLE, ctypes.c_int, c_void_p, DWORD, ctypes.POINTER(DWORD)]),
        (k32.IsProcessInJob, BOOL, [HANDLE, HANDLE, ctypes.POINTER(BOOL)]),
        (k32.TerminateJobObject, BOOL, [HANDLE, ctypes.c_uint]),
        (k32.InitializeProcThreadAttributeList, BOOL, [c_void_p, DWORD, DWORD, ctypes.POINTER(c_size_t)]),
        (k32.UpdateProcThreadAttribute, BOOL, [c_void_p, DWORD, c_size_t, c_void_p, c_size_t, c_void_p, c_void_p]),
        (k32.DeleteProcThreadAttributeList, None, [c_void_p]),
        (k32.ResumeThread, DWORD, [HANDLE]),
        (k32.GetCurrentProcess, HANDLE, []),
        (k32.GetProcessMitigationPolicy, BOOL, [HANDLE, ctypes.c_int, c_void_p, c_size_t]),
        (k32.GetExitCodeProcess, BOOL, [HANDLE, ctypes.POINTER(DWORD)]),
        (k32.WaitForSingleObject, DWORD, [HANDLE, DWORD]),
        (k32.SetPriorityClass, BOOL, [HANDLE, DWORD]),
        (k32.GetStdHandle, HANDLE, [DWORD]),
        (k32.K32EnumProcessModulesEx, BOOL, [HANDLE, c_void_p, DWORD, ctypes.POINTER(DWORD), DWORD]),
        (k32.K32GetModuleFileNameExW, DWORD, [HANDLE, HANDLE, c_wchar_p, DWORD]),
        (k32.LocalFree, c_void_p, [c_void_p]),
        (adv.OpenProcessToken, BOOL, [HANDLE, DWORD, ctypes.POINTER(HANDLE)]),
        (adv.AdjustTokenPrivileges, BOOL, [HANDLE, BOOL, c_void_p, DWORD, c_void_p, c_void_p]),
        (k32.CreateProcessW, BOOL, [c_wchar_p, c_wchar_p, c_void_p, c_void_p, BOOL, DWORD, c_void_p, c_wchar_p,
                                    ctypes.POINTER(STARTUPINFOEXW), ctypes.POINTER(PROCESS_INFORMATION)]),
        (adv.GetTokenInformation, BOOL, [HANDLE, ctypes.c_int, c_void_p, DWORD, ctypes.POINTER(DWORD)]),
        (adv.EqualSid, BOOL, [c_void_p, c_void_p]),
        (adv.GetSidSubAuthorityCount, ctypes.POINTER(ctypes.c_ubyte), [c_void_p]),
        (adv.GetSidSubAuthority, ctypes.POINTER(DWORD), [c_void_p, DWORD]),
        (adv.ConvertSidToStringSidW, BOOL, [c_void_p, ctypes.POINTER(c_wchar_p)]),
        (adv.LookupPrivilegeNameW, BOOL, [c_wchar_p, ctypes.POINTER(LUID), c_wchar_p, ctypes.POINTER(DWORD)]),
        (adv.FreeSid, c_void_p, [c_void_p]),
        (ue.CreateAppContainerProfile, ctypes.c_long, [c_wchar_p, c_wchar_p, c_wchar_p, c_void_p, DWORD,
                                                       ctypes.POINTER(c_void_p)]),
        (ue.DeriveAppContainerSidFromAppContainerName, ctypes.c_long, [c_wchar_p, ctypes.POINTER(c_void_p)]),
        (ue.DeleteAppContainerProfile, ctypes.c_long, [c_wchar_p]),
    ]:
        f.restype, f.argtypes = res, args
    return k32, adv, ue


def _err(what):                                               # pragma: no cover - nur Windows
    code = ctypes.get_last_error()
    return SandboxError("%s fehlgeschlagen (Windows-Fehler %d: %s)" % (what, code, ctypes.FormatError(code).strip()))


def appcontainer_sid():                                       # pragma: no cover - nur Windows
    """SID des AppContainer-Profils (wird bei Bedarf angelegt). Rückgabe c_void_p (mit FreeSid freigeben)."""
    _k32, _adv, ue = _win()
    psid = c_void_p()
    hr = ue.CreateAppContainerProfile(APPCONTAINER_NAME, APPCONTAINER_DISPLAY,
                                      "Isolierter PDF-Dienst des PDF Editors (ohne Netzwerk, ohne Dateizugriff)",
                                      None, 0, byref(psid))
    if hr & 0xFFFFFFFF == 0x800700B7:            # HRESULT_FROM_WIN32(ERROR_ALREADY_EXISTS)
        hr = ue.DeriveAppContainerSidFromAppContainerName(APPCONTAINER_NAME, byref(psid))
    if hr != 0 or not psid.value:
        raise SandboxError("AppContainer-Profil nicht verfügbar (HRESULT 0x%08X)" % (hr & 0xFFFFFFFF))
    return psid


def remove_appcontainer_profile():                            # pragma: no cover - nur Windows
    """Für die Deinstallation: AppContainer-Profil (und dessen Ordner) entfernen."""
    if sys.platform != "win32":
        return False
    _k32, _adv, ue = _win()
    return ue.DeleteAppContainerProfile(APPCONTAINER_NAME) == 0


def _sid_string(adv, psid):                                    # pragma: no cover - nur Windows
    s = c_wchar_p()
    if not adv.ConvertSidToStringSidW(psid, byref(s)):
        return "?"
    try:
        return s.value
    finally:
        ctypes.windll.kernel32.LocalFree(s)


def _token_info(adv, token, cls):                              # pragma: no cover - nur Windows
    need = DWORD(0)
    adv.GetTokenInformation(token, cls, None, 0, byref(need))
    buf = ctypes.create_string_buffer(max(need.value, 8))
    if not adv.GetTokenInformation(token, cls, buf, need.value or 8, byref(need)):
        raise _err("GetTokenInformation(%d)" % cls)
    return buf


def token_checks(k32, adv, hprocess, expect_sid=None):         # pragma: no cover - nur Windows
    """Token eines Prozesses prüfen. Rückgabe [(name, ok, detail)]."""
    out = []
    tok = HANDLE()
    if not adv.OpenProcessToken(hprocess, TOKEN_QUERY, byref(tok)):
        return [("Token lesbar", False, "OpenProcessToken: %d" % ctypes.get_last_error())]
    try:
        isac = DWORD.from_buffer_copy(_token_info(adv, tok, TokenIsAppContainer).raw[:4]).value
        out.append(("AppContainer-Token", isac == 1, "TokenIsAppContainer=%d" % isac))
        buf = _token_info(adv, tok, TokenIntegrityLevel)
        sid = c_void_p.from_buffer(buf).value
        n = adv.GetSidSubAuthorityCount(sid)[0]
        rid = adv.GetSidSubAuthority(sid, n - 1)[0]
        out.append(("Integritätsstufe niedrig", rid <= SECURITY_MANDATORY_LOW_RID, "RID=0x%X" % rid))
        buf = _token_info(adv, tok, TokenCapabilities)
        ncap = DWORD.from_buffer_copy(buf.raw[:4]).value
        out.append(("Keine AppContainer-Fähigkeiten (kein Netzwerk, keine Bibliotheken)", ncap == 0,
                    "%d Fähigkeiten" % ncap))
        if LPAC_ENABLED:
            lp = DWORD.from_buffer_copy(_token_info(adv, tok, TokenIsLessPrivilegedAppContainer).raw[:4]).value
            out.append(("LPAC (ohne «ALLE ANWENDUNGSPAKETE»)", lp == 1, "TokenIsLessPrivilegedAppContainer=%d" % lp))
        if expect_sid is not None:
            buf = _token_info(adv, tok, TokenAppContainerSid)
            sid = c_void_p.from_buffer(buf).value
            out.append(("Richtiges AppContainer-Profil", bool(sid and adv.EqualSid(sid, expect_sid)),
                        _sid_string(adv, sid) if sid else "-"))
        buf = _token_info(adv, tok, TokenPrivileges)
        count = DWORD.from_buffer_copy(buf.raw[:4]).value
        # TOKEN_PRIVILEGES: DWORD Anzahl, danach LUID_AND_ATTRIBUTES (12 Byte, Ausrichtung 4)
        arr = (LUID_AND_ATTRIBUTES * count).from_buffer_copy(buf.raw[4:4 + count * 12]) if count else []
        names = []
        for la in arr:
            nm = ctypes.create_unicode_buffer(128)
            ln = DWORD(128)
            luid = LUID(la.Luid.LowPart, la.Luid.HighPart)
            if adv.LookupPrivilegeNameW(None, byref(luid), nm, byref(ln)):
                names.append(nm.value)
            else:
                names.append("?")
        bad = sorted(set(names) - ALLOWED_PRIVILEGES)
        out.append(("Nur zugelassene Privilegien (SeChangeNotifyPrivilege)", not bad,
                    ", ".join(names) or "keine"))
    finally:
        k32.CloseHandle(tok)
    return out


def job_checks(k32, hjob, hprocess):                           # pragma: no cover - nur Windows
    out = []
    inside = BOOL(0)
    ok = k32.IsProcessInJob(hprocess, hjob, byref(inside))
    out.append(("Prozess im Job-Objekt", bool(ok and inside.value), ""))
    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    if not k32.QueryInformationJobObject(hjob, JobObjectExtendedLimitInformation, byref(info), sizeof(info), None):
        out.append(("Job-Grenzen lesbar", False, "Fehler %d" % ctypes.get_last_error()))
        return out
    b = info.BasicLimitInformation
    out.append(("Job: höchstens 1 Prozess", b.ActiveProcessLimit == 1 and bool(b.LimitFlags & JOB_OBJECT_LIMIT_ACTIVE_PROCESS),
                "Limit=%d" % b.ActiveProcessLimit))
    out.append(("Job: Speichergrenze", bool(b.LimitFlags & JOB_OBJECT_LIMIT_PROCESS_MEMORY)
                and info.ProcessMemoryLimit == SERVICE_MEMORY_MB * 1024 * 1024,
                "%d MB" % (info.ProcessMemoryLimit // (1024 * 1024))))
    out.append(("Job: Ende beim Schliessen", bool(b.LimitFlags & JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE), ""))
    ui = JOBOBJECT_BASIC_UI_RESTRICTIONS()
    ok = k32.QueryInformationJobObject(hjob, JobObjectBasicUIRestrictions, byref(ui), sizeof(ui), None)
    out.append(("Job: UI-Einschränkungen", bool(ok) and (ui.UIRestrictionsClass & JOB_UI_LIMITS) == JOB_UI_LIMITS,
                "0x%X" % ui.UIRestrictionsClass))
    cpu = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION()
    ok = k32.QueryInformationJobObject(hjob, JobObjectCpuRateControlInformation, byref(cpu), sizeof(cpu), None)
    out.append(("Job: CPU-Grenze (harte Obergrenze %d %%)" % SERVICE_CPU_RATE_PERCENT,
                bool(ok) and (cpu.ControlFlags & JOB_CPU_FLAGS) == JOB_CPU_FLAGS and 0 < cpu.CpuRate <= JOB_CPU_RATE,
                ("Flags 0x%X, Rate %d" % (cpu.ControlFlags, cpu.CpuRate)) if ok
                else "Abfrage fehlgeschlagen (Windows-Fehler %d)" % ctypes.get_last_error()))
    return out


def mitigation_checks(k32, hprocess, late=False):              # pragma: no cover - nur Windows
    """late=True: zusätzlich die vom Dienst selbst gesetzten Mitigationen (nach dessen Start)."""
    out = []
    for pol, mask, name in MITIGATION_CHECKS + (LATE_MITIGATION_CHECKS if late else []):
        # Die Grösse muss exakt der Struktur entsprechen: PROCESS_MITIGATION_DEP_POLICY ist DWORD Flags +
        # BOOLEAN Permanent (8 Byte), alle anderen geprüften Richtlinien sind ein einzelnes DWORD (4 Byte).
        # Mit falscher Grösse schlägt die Abfrage fehl (ERROR_INVALID_PARAMETER) – das galt dann als «nicht aktiv».
        buf = (DWORD * 2)(0, 0)
        size = 8 if pol == 0 else 4
        ok = k32.GetProcessMitigationPolicy(hprocess, pol, byref(buf), size)
        detail = "0x%X" % buf[0] if ok else "Abfrage fehlgeschlagen (Windows-Fehler %d)" % ctypes.get_last_error()
        out.append(("Mitigation: " + name, bool(ok) and (buf[0] & mask) == mask, detail))
    return out


def _token_privilege_luids(adv, tok):                          # pragma: no cover - nur Windows
    """[(LUID, name)] aller Privilegien eines Tokens."""
    buf = _token_info(adv, tok, TokenPrivileges)
    count = DWORD.from_buffer_copy(buf.raw[:4]).value
    arr = (LUID_AND_ATTRIBUTES * count).from_buffer_copy(buf.raw[4:4 + count * 12]) if count else []
    out = []
    for la in arr:
        nm = ctypes.create_unicode_buffer(128)
        ln = DWORD(128)
        luid = LUID(la.Luid.LowPart, la.Luid.HighPart)
        out.append((luid, nm.value if adv.LookupPrivilegeNameW(None, byref(luid), nm, byref(ln)) else "?"))
    return out


def strip_privileges(k32, adv, hprocess):                     # pragma: no cover - nur Windows
    """
    Entfernt am ANGEHALTENEN Dienst-Prozess alle Privilegien ausser SeChangeNotifyPrivilege endgültig
    (SE_PRIVILEGE_REMOVED – nicht wieder aktivierbar). Ersetzt ab 2.0.1 CreateRestrictedToken(DISABLE_MAX_PRIVILEGE)
    + CreateProcessAsUserW (dieser Weg verlangt je nach Konto Privilegien, die Standardbenutzer nicht haben).
    Jeder Fehler -> SandboxError (der Prozess wird nie fortgesetzt).
    """
    tok = HANDLE()
    if not adv.OpenProcessToken(hprocess, TOKEN_QUERY | TOKEN_ADJUST_PRIVILEGES, byref(tok)):
        raise _err("OpenProcessToken (Dienst)")
    try:
        privs = [(luid, n) for luid, n in _token_privilege_luids(adv, tok) if n not in ALLOWED_PRIVILEGES]
        if privs:
            class TP(ctypes.Structure):
                _fields_ = [("PrivilegeCount", DWORD), ("Privileges", LUID_AND_ATTRIBUTES * len(privs))]
            tp = TP()
            tp.PrivilegeCount = len(privs)
            for i, (luid, _n) in enumerate(privs):
                tp.Privileges[i].Luid = luid
                tp.Privileges[i].Attributes = SE_PRIVILEGE_REMOVED
            ctypes.set_last_error(0)
            ok = adv.AdjustTokenPrivileges(tok, False, byref(tp), sizeof(tp), None, None)
            err = ctypes.get_last_error()
            if not ok or err == ERROR_NOT_ALL_ASSIGNED:
                raise SandboxError("Privilegien des Dienstes konnten nicht entfernt werden (Windows-Fehler %d)" % err)
        left = sorted(n for _l, n in _token_privilege_luids(adv, tok) if n not in ALLOWED_PRIVILEGES)
        if left:
            raise SandboxError("Privilegien des Dienstes nicht vollständig entfernt: %s" % ", ".join(left))
    finally:
        k32.CloseHandle(tok)


class _WinProc:                                                # pragma: no cover - nur Windows
    """Laufender Dienst unter Windows (Prozess + Job + Pipe-Enden)."""

    def __init__(self, cmd):
        import msvcrt
        k32, adv, _ue = _win()
        self.k32, self.adv = k32, adv
        self.job = self.hproc = None
        self.outer = []
        sa = SECURITY_ATTRIBUTES(sizeof(SECURITY_ATTRIBUTES), None, 1)
        in_r, in_w, out_r, out_w = HANDLE(), HANDLE(), HANDLE(), HANDLE()
        if not k32.CreatePipe(byref(in_r), byref(in_w), byref(sa), 1 << 20) or \
                not k32.CreatePipe(byref(out_r), byref(out_w), byref(sa), 1 << 20):
            raise _err("CreatePipe")
        for h in (in_w, out_r):                                  # Elternseite nicht vererbbar
            if not k32.SetHandleInformation(h, HANDLE_FLAG_INHERIT, 0):
                raise _err("SetHandleInformation")
        psid = appcontainer_sid()
        try:
            # --- Job-Objekt ---
            job = k32.CreateJobObjectW(None, None)
            if not job:
                raise _err("CreateJobObjectW")
            self.job = HANDLE(job)
            lim = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            lim.BasicLimitInformation.LimitFlags = JOB_LIMIT_FLAGS
            lim.BasicLimitInformation.ActiveProcessLimit = 1
            lim.ProcessMemoryLimit = SERVICE_MEMORY_MB * 1024 * 1024
            lim.JobMemoryLimit = SERVICE_JOB_MEMORY_MB * 1024 * 1024
            if not k32.SetInformationJobObject(self.job, JobObjectExtendedLimitInformation, byref(lim), sizeof(lim)):
                raise _err("Job-Grenzen")
            ui = JOBOBJECT_BASIC_UI_RESTRICTIONS(JOB_UI_LIMITS)
            if not k32.SetInformationJobObject(self.job, JobObjectBasicUIRestrictions, byref(ui), sizeof(ui)):
                raise _err("Job-UI-Einschränkungen")
            # ab 2.0.2: harte CPU-Obergrenze (Befund O9) – eine präparierte PDF kann den Rechner nicht auslasten;
            # die Zeitgrenze je Anfrage (protocol.py) beendet den Dienst zusätzlich. Fehler -> kein Start.
            cpu = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(JOB_CPU_FLAGS, JOB_CPU_RATE)
            if not k32.SetInformationJobObject(self.job, JobObjectCpuRateControlInformation, byref(cpu),
                                               sizeof(cpu)):
                raise _err("Job-CPU-Grenze")
            # --- Attribute ---
            n_attr = 6 if LPAC_ENABLED else 5
            size = c_size_t(0)
            k32.InitializeProcThreadAttributeList(None, n_attr, 0, byref(size))
            attr = ctypes.create_string_buffer(size.value)
            if not k32.InitializeProcThreadAttributeList(attr, n_attr, 0, byref(size)):
                raise _err("InitializeProcThreadAttributeList")
            caps = SECURITY_CAPABILITIES(psid.value, None, 0, 0)
            handles = (HANDLE * 2)(in_r.value, out_w.value)
            w1, w2 = mitigation_words()
            mit = (c_uint64 * 2)(w1, w2)
            child = DWORD(PROCESS_CREATION_CHILD_PROCESS_RESTRICTED)
            jobs = (HANDLE * 1)(self.job.value)
            lpac = DWORD(PROCESS_CREATION_ALL_APPLICATION_PACKAGES_OPT_OUT)
            attrs = [(PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES, caps),
                     (PROC_THREAD_ATTRIBUTE_HANDLE_LIST, handles),
                     (PROC_THREAD_ATTRIBUTE_MITIGATION_POLICY, mit),
                     (PROC_THREAD_ATTRIBUTE_CHILD_PROCESS_POLICY, child),
                     (PROC_THREAD_ATTRIBUTE_JOB_LIST, jobs)]
            if LPAC_ENABLED:
                attrs.append((PROC_THREAD_ATTRIBUTE_ALL_APPLICATION_PACKAGES_POLICY, lpac))
            # Werte müssen bis nach CreateProcessW leben (lokale Variablen oben)
            for a, val in attrs:
                if not k32.UpdateProcThreadAttribute(attr, 0, a, ctypes.addressof(val), sizeof(val), None, None):
                    raise _err("UpdateProcThreadAttribute(0x%X)" % a)
            si = STARTUPINFOEXW()
            si.StartupInfo.cb = sizeof(si)
            si.StartupInfo.dwFlags = STARTF_USESTDHANDLES
            si.StartupInfo.hStdInput, si.StartupInfo.hStdOutput, si.StartupInfo.hStdError = in_r, out_w, None
            si.lpAttributeList = ctypes.cast(attr, c_void_p)
            pi = PROCESS_INFORMATION()
            env = "".join("%s=%s\0" % kv for kv in sorted(_service_env().items(), key=lambda kv: kv[0].upper())) \
                + "\0"
            envbuf = ctypes.create_unicode_buffer(env)
            flags = EXTENDED_STARTUPINFO_PRESENT | CREATE_SUSPENDED | DETACHED_PROCESS | CREATE_UNICODE_ENVIRONMENT
            cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline(cmd))   # beschreibbar (CreateProcessW)
            # --- Start (ab 2.0.1): CreateProcessW mit AppContainer-Attribut – der dokumentierte Weg, einen
            # AppContainer-Prozess zu starten; braucht KEIN Privileg (auch für Standardbenutzer). Die Programmdatei
            # wird ausdrücklich angegeben (kein Suchpfad, keine Auswertung von «C:\Program.exe»).
            ok = k32.CreateProcessW(cmd[0], cmdline, None, None, True, flags, ctypes.cast(envbuf, c_void_p),
                                    app_dir(), byref(si), byref(pi))
            code = 0 if ok else ctypes.get_last_error()   # sofort sichern: jeder weitere Aufruf überschreibt ihn
            k32.DeleteProcThreadAttributeList(attr)
            if not ok:
                hint = (" – Der Programmordner ist für den isolierten Dienst nicht lesbar. Bitte das Setup erneut "
                        "ausführen.") if code == 5 else ""
                raise SandboxError("Der isolierte PDF-Dienst konnte nicht gestartet werden (Windows-Fehler %d)%s"
                                   % (code, hint))
            self.hproc, self.pid = HANDLE(pi.hProcess), pi.dwProcessId
            hthread = HANDLE(pi.hThread)
            # --- Privilegien entfernen (Prozess ist noch angehalten), danach Prüfung von aussen ---
            try:
                strip_privileges(k32, adv, self.hproc)
            except BaseException:
                k32.TerminateJobObject(self.job, 3)
                k32.CloseHandle(hthread)
                raise
            self.outer = (job_checks(k32, self.job, self.hproc) + token_checks(k32, adv, self.hproc, psid)
                          + mitigation_checks(k32, self.hproc))
            bad = [c for c in self.outer if not c[1]]
            if bad:
                k32.TerminateJobObject(self.job, 3)
                k32.CloseHandle(hthread)
                raise SandboxError("Sandbox nicht bestätigt (von aussen geprüft): %s"
                                   % "; ".join("%s (%s)" % (c[0], c[2]) for c in bad))
            k32.SetPriorityClass(self.hproc, BELOW_NORMAL_PRIORITY_CLASS)
            if k32.ResumeThread(hthread) == 0xFFFFFFFF:
                k32.TerminateJobObject(self.job, 3)
                raise _err("ResumeThread")
            k32.CloseHandle(hthread)
        except BaseException:
            if self.job:
                k32.TerminateJobObject(self.job, 3)
                k32.CloseHandle(self.job)
                self.job = None
            for h in (in_w, out_r):
                k32.CloseHandle(h)
            raise
        finally:
            for h in (in_r, out_w):                               # Kind-Enden im Elternprozess schliessen
                k32.CloseHandle(h)
            adv.FreeSid(psid)
        self.wfd = msvcrt.open_osfhandle(in_w.value, os.O_WRONLY | os.O_BINARY)
        self.rfd = msvcrt.open_osfhandle(out_r.value, os.O_RDONLY | os.O_BINARY)

    def verify_outer(self):
        """Nach der Begrüssung von aussen: die Prüfungen vom Start (angehalten) und jetzt erneut Token, Job und
        ALLE Mitigationen – einschliesslich der vom Dienst selbst gesetzten (ACG)."""
        k32, adv, _ue = _win()
        if not self.alive():
            return list(self.outer) + [("PDF-Dienst läuft", False, "beendet")]
        return (list(self.outer) + job_checks(k32, self.job, self.hproc) + token_checks(k32, adv, self.hproc)
                + mitigation_checks(k32, self.hproc, late=True))

    def alive(self):
        code = DWORD(0)
        return bool(self.hproc and self.k32.GetExitCodeProcess(self.hproc, byref(code)) and code.value == 259)

    def kill(self):
        if self.job:
            self.k32.TerminateJobObject(self.job, 9)
        for fd in ("wfd", "rfd"):
            try:
                os.close(getattr(self, fd))
            except (OSError, AttributeError):
                pass
        if self.hproc:
            self.k32.WaitForSingleObject(self.hproc, 3000)
            self.k32.CloseHandle(self.hproc)
            self.hproc = None
        if self.job:
            self.k32.CloseHandle(self.job)
            self.job = None


# ==========================================================================
# Linux (ab 2.1.0: Produktiv-Sandbox – Namensräume, pivot_root, seccomp, Landlock, cgroup v2, ohne Capabilities)
# ==========================================================================
CLONE_NEWNS, CLONE_NEWCGROUP, CLONE_NEWUTS, CLONE_NEWIPC = 0x00020000, 0x02000000, 0x04000000, 0x08000000
CLONE_NEWUSER, CLONE_NEWPID, CLONE_NEWNET = 0x10000000, 0x20000000, 0x40000000
LINUX_NAMESPACES = ("user", "mnt", "net", "ipc", "uts", "pid", "cgroup")
LINUX_LEVEL = "linux-namespaces-seccomp"
# NUR Entwicklung (Quellmodus, nie im fertigen Programm): ohne cgroup v2 – z. B. in Prüfumgebungen mit
# cgroup-v1-Hybrid. Ausdrücklich über PDFEDITOR_DEV_OHNE_CGROUP=1; die Stufe heisst dann anders, die Oberfläche
# nimmt sie nur im Quellmodus an, und alle anderen Massnahmen bleiben unverändert aktiv.
LINUX_LEVEL_DEV = "linux-namespaces-seccomp-ohne-cgroup"
DEV_NO_CGROUP_ENV = "PDFEDITOR_DEV_OHNE_CGROUP"
CGROUP_ENV = "PDFEDITOR_CGROUP"                 # direkter cgroup-Modus (root ohne systemd): Pfad der Dienst-cgroup
SERVICE_HOSTNAME = "pdf-dienst"
ROOT_MARKER = "/.pdf-dienst-wurzel"            # Datei in der (tmpfs-)Wurzel: per Landlock NICHT lesbar (Probe)
LINUX_DEVICES = ("/dev/null", "/dev/zero", "/dev/urandom")
CGROUP_CONTROLLERS = ("memory", "pids", "cpu")
CPU_PERIOD_US = 100000
from limits import SERVICE_PIDS_MAX, SERVICE_NOFILE    # noqa: E402  (zentral)
# Nie in den Dienst eingebunden (auch nicht als übergeordneter Ordner eines eingebundenen Pfades)
LINUX_FORBIDDEN_BINDS = ("/", "/home", "/root", "/tmp", "/var/tmp", "/run", "/run/user", "/proc", "/sys", "/dev",
                         "/etc", "/var", "/mnt", "/media", "/srv", "/boot", "/nix", "/nix/store")


def packaged():
    """
    Fertig installiertes Programm: PyInstaller (frozen) ODER ab 2.1.0 ein Linux-Paket, das Python aus dem Quelltext
    startet (Nix-Flake: «linux-pfade.json» mit «paket» im read-only Programmordner). Dann gibt es KEINE
    Entwicklungsschalter (dev_no_cgroup, PDFEDITOR_ALLOW_JS_ENGINE, PDFEDITOR_DIENST_SOCKET). Unter Windows = frozen().
    """
    if frozen():
        return True
    if not sys.platform.startswith("linux"):
        return False
    try:
        import linuxpaths
        cfg = linuxpaths.load_config(ROOT)
    except Exception:
        return True                                   # unlesbare Paketangabe -> streng behandeln
    return bool(cfg and cfg.get("paket"))


def dev_no_cgroup():
    """Entwicklungsschalter (nur Quellmodus): Dienst ohne cgroup v2 starten. Im fertigen Programm immer False."""
    return not packaged() and sys.platform.startswith("linux") and os.environ.get(DEV_NO_CGROUP_ENV) == "1"


def linux_level():
    return LINUX_LEVEL_DEV if dev_no_cgroup() else LINUX_LEVEL


def expected_level():
    """Sandbox-Stufe, die die Oberfläche vom Dienst erwartet."""
    if sys.platform == "win32":
        return "windows-appcontainer"
    return linux_level()


def cgroup_cpu_max():
    """(quota, period) für cpu.max: SERVICE_CPU_RATE_PERCENT der GESAMTEN Rechenleistung (wie Windows)."""
    ncpu = max(1, os.cpu_count() or 1)
    return max(1000, CPU_PERIOD_US * ncpu * SERVICE_CPU_RATE_PERCENT // 100), CPU_PERIOD_US


def cgroup_expectations():
    q, p = cgroup_cpu_max()
    return {"memory.max": str(SERVICE_MEMORY_MB * 1024 * 1024), "memory.swap.max": "0",
            "pids.max": str(SERVICE_PIDS_MAX), "cpu.max": "%d %d" % (q, p)}


def _mountinfo(pid="self"):
    """[(mount_id, parent, mountpoint, optionen, fstype, quelle)] aus /proc/<pid>/mountinfo."""
    out = []
    with open("/proc/%s/mountinfo" % pid) as f:
        for ln in f:
            left, _sep, right = ln.rstrip("\n").partition(" - ")
            a, b = left.split(), right.split()
            if len(a) >= 6 and len(b) >= 2:
                mp = a[4].replace("\\040", " ").replace("\\011", "\t").replace("\\012", "\n").replace("\\134", "\\")
                out.append((a[0], a[1], mp, a[5], b[0], b[1]))
    return out


def cgroup2_mount():
    """Einhängepunkt von cgroup v2 (None, wenn es keinen gibt)."""
    try:
        return next((m[2] for m in _mountinfo() if m[4] == "cgroup2"), None)
    except OSError:
        return None


def proc_cgroup_path(pid="self"):
    """cgroup-v2-Pfad eines Prozesses («0::/…» in /proc/<pid>/cgroup)."""
    with open("/proc/%s/cgroup" % pid) as f:
        for ln in f:
            if ln.startswith("0::"):
                return ln[3:].strip()
    return None


def _read(path):
    with open(path) as f:
        return f.read().strip()


def _swap_active():
    try:
        return len(_read("/proc/swaps").splitlines()) > 1
    except OSError:
        return True                                         # unbekannt -> wie aktiv behandeln (strenger)


def _limit_ok(key, got, want):
    """Gesetzte Grenze höchstens so gross wie verlangt (kleiner = strenger, zulässig); «max» = keine Grenze."""
    try:
        if key == "memory.swap.max":
            return got == "0"
        if key == "cpu.max":
            gq, gp = got.split()
            wq, wp = want.split()
            return gq != "max" and 0 < int(gq) * int(wp) <= int(wq) * int(gp)
        return got != "max" and 0 < int(got) <= int(want)
    except (ValueError, ZeroDivisionError):
        return False


def cgroup_checks(cg_path, mount, allowed_pids=None, label=""):
    """cgroup-v2-Grenzen eines Pfades prüfen (je Grenze: gesetzt und nicht höher als verlangt).
    Rückgabe [(name, ok, detail)]."""
    out = []
    if not mount or not cg_path:
        return [("cgroup v2%s: eigene cgroup" % label, False, "kein cgroup-v2-Pfad (cgroup v2 nötig)")]
    out.append(("cgroup v2%s: eigene cgroup (nicht die Wurzel)" % label, cg_path not in ("", "/"), cg_path))
    base = os.path.join(mount, cg_path.lstrip("/"))
    for key, want in cgroup_expectations().items():
        name = "cgroup v2%s: %s %s %s" % (label, key, "=" if key == "memory.swap.max" else "≤", want)
        try:
            got = _read(os.path.join(base, key))
        except OSError as ex:
            if key == "memory.swap.max" and ex.errno == errno.ENOENT and not _swap_active():
                out.append((name, True, "keine Swap-Abrechnung im Kernel, kein Swap aktiv"))
            else:
                out.append((name, False, "nicht lesbar (%s) – Controller nicht aktiv?" % ex.strerror))
            continue
        out.append((name, _limit_ok(key, got, want), got))
    if allowed_pids is not None:
        try:
            procs = {int(x) for x in _read(os.path.join(base, "cgroup.procs")).split()}
            out.append(("cgroup v2%s: nur der Dienst in der cgroup" % label, procs <= set(allowed_pids),
                        " ".join(str(x) for x in sorted(procs))))
        except (OSError, ValueError) as ex:
            out.append(("cgroup v2%s: nur der Dienst in der cgroup" % label, False, str(ex)))
    return out


_SYSTEMD_SCOPE_OK = {}


def _systemd_scope_usable(exe):
    """Einmal je Sitzung: kann diese Benutzersitzung eine systemd-Scope-Unit mit Speichergrenze anlegen?"""
    if exe not in _SYSTEMD_SCOPE_OK:
        try:
            r = subprocess.run([exe, "--user", "--scope", "--quiet", "--collect", "-p", "MemoryMax=67108864",
                                "-p", "TasksMax=4", "--", sys.executable, "-I", "-c", "pass"],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20,
                               env=_systemd_env())
            _SYSTEMD_SCOPE_OK[exe] = (r.returncode == 0, (r.stderr or b"").decode("utf-8", "replace").strip()[:300])
        except (OSError, subprocess.SubprocessError) as ex:
            _SYSTEMD_SCOPE_OK[exe] = (False, type(ex).__name__)
    return _SYSTEMD_SCOPE_OK[exe]


def _systemd_env():
    keep = ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
    env = _service_env()
    env.update({k: os.environ[k] for k in keep if k in os.environ})
    return env


def _cgroup_launch(cmd):
    """
    Dienst in eine EIGENE cgroup v2 mit harten Grenzen setzen (statt Job-Objekt). Rückgabe
    (befehl, modus, cgroup-ordner-oder-None, zusätzliche-umgebung). Ohne cgroup v2: SandboxError (fail-closed).
      1. «direkt» (root ohne systemd, cgroup2 unter /sys/fs/cgroup): eigener Ordner unter der Wurzel, Grenzen
         schreiben, der Dienst setzt sich als ERSTEN Schritt selbst hinein (PDFEDITOR_CGROUP) und prüft das.
      2. «systemd-scope» (Normalfall Desktop): systemd-run --user --scope mit MemoryMax/MemorySwapMax/TasksMax/
         CPUQuota; systemd-run ersetzt sich durch den Dienst (gleiche PID, gleiche Pipes).
    """
    exp = cgroup_expectations()
    mount = cgroup2_mount()
    if os.geteuid() == 0 and mount == "/sys/fs/cgroup":
        try:
            ctrl = set(_read(os.path.join(mount, "cgroup.controllers")).split())
        except OSError:
            ctrl = set()
        if set(CGROUP_CONTROLLERS) <= ctrl:
            rel = "pdf-editor-dienst-%s" % secrets.token_hex(6)
            path = os.path.join(mount, rel)
            try:
                sub = set(_read(os.path.join(mount, "cgroup.subtree_control")).split())
                missing = [c for c in CGROUP_CONTROLLERS if c not in sub]
                if missing:
                    with open(os.path.join(mount, "cgroup.subtree_control"), "w") as f:
                        f.write(" ".join("+" + c for c in missing))
                os.mkdir(path, 0o755)
                for key in ("memory.max", "memory.swap.max", "pids.max", "cpu.max"):
                    if key == "memory.swap.max" and not os.path.exists(os.path.join(path, key)):
                        continue
                    with open(os.path.join(path, key), "w") as f:
                        f.write(exp[key])
            except OSError as ex:
                try:
                    os.rmdir(path)
                except OSError:
                    pass
                raise SandboxError("cgroup v2 für den PDF-Dienst nicht einrichtbar (%s)" % ex.strerror)
            return list(cmd), "direkt", path, {CGROUP_ENV: "/" + rel}
    import shutil
    exe = shutil.which("systemd-run")
    if exe:
        import linuxpaths
        prob = linuxpaths.trust_problem(os.path.realpath(exe))
        if prob:
            raise SandboxError("systemd-run ist nicht vertrauenswürdig (%s) – der PDF-Dienst startet nicht." % prob)
        ok, why = _systemd_scope_usable(exe)
        if ok:
            q, p = cgroup_cpu_max()
            unit = "pdf-editor-dienst-%s" % secrets.token_hex(6)
            wrap = [exe, "--user", "--scope", "--quiet", "--collect", "--unit", unit,
                    "--description", "PDF Editor – isolierter PDF-Dienst",
                    "-p", "MemoryMax=%s" % exp["memory.max"], "-p", "MemorySwapMax=0",
                    "-p", "TasksMax=%d" % SERVICE_PIDS_MAX, "-p", "CPUQuota=%d%%" % (q * 100 // p), "--"]
            env = {k: os.environ[k] for k in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if k in os.environ}
            return wrap + list(cmd), "systemd-scope", None, env
        raise SandboxError("cgroup v2 für den PDF-Dienst nicht verfügbar: systemd-run --user --scope schlägt fehl "
                           "(%s). Benötigt: systemd-Benutzersitzung mit cgroup v2 (Standard auf aktuellen "
                           "Distributionen). Der PDF-Dienst startet nicht." % (why or "ohne Meldung"))
    raise SandboxError("cgroup v2 für den PDF-Dienst nicht verfügbar (weder systemd-run noch eine beschreibbare "
                       "cgroup-v2-Wurzel). Der PDF-Dienst startet nicht.")


def _ns_ids(pid="self"):
    out = {}
    for ns in LINUX_NAMESPACES:
        try:
            out[ns] = os.readlink("/proc/%s/ns/%s" % (pid, ns))
        except OSError:
            out[ns] = None
    return out


def _status_fields(pid="self"):
    out = {}
    with open("/proc/%s/status" % pid) as f:
        for ln in f:
            k, _s, v = ln.partition(":")
            out[k.strip()] = v.strip()
    return out


CAP_FIELDS = ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")


def process_hardening_checks(pid, label):
    """no_new_privs, seccomp und leere Capabilities eines Prozesses (/proc/<pid>/status) – innen wie aussen."""
    out = []
    try:
        st = _status_fields(pid)
    except OSError as ex:
        return [("%s: Status lesbar" % label, False, ex.strerror)]
    out.append(("%s: no_new_privs gesetzt" % label, st.get("NoNewPrivs") == "1", st.get("NoNewPrivs", "-")))
    out.append(("%s: seccomp-Filter aktiv" % label, st.get("Seccomp") == "2" and int(st.get("Seccomp_filters", "0")) >= 1,
                "Seccomp=%s, Filter=%s" % (st.get("Seccomp", "-"), st.get("Seccomp_filters", "-"))))
    caps = {k: st.get(k, "?") for k in CAP_FIELDS}
    out.append(("%s: keine Capabilities (Inh/Prm/Eff/Bnd/Amb leer)" % label,
                all(v and set(v) == {"0"} for v in caps.values()), " ".join("%s=%s" % kv for kv in caps.items())))
    return out


class _LinuxProc:
    """
    Laufender Dienst unter Linux. self.p = Wächterprozess (bleibt ausserhalb des PID-Namensraums und wartet nur);
    der eigentliche Dienst ist dessen einziges Kind (PID 1 im eigenen PID-Namensraum).
    """

    def __init__(self, cmd):
        self.outer = []
        self.cg_mode, self.cg_dir = None, None
        env = _service_env()
        launch = list(cmd)
        if dev_no_cgroup():
            self.cg_mode = "aus (nur Entwicklung, %s=1)" % DEV_NO_CGROUP_ENV
            env[DEV_NO_CGROUP_ENV] = "1"
        else:
            launch, self.cg_mode, self.cg_dir, extra = _cgroup_launch(cmd)
            env.update(extra)
        try:
            self.p = subprocess.Popen(launch, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      close_fds=True, env=env, cwd=app_dir(), start_new_session=True)
        except OSError as ex:
            self._remove_cgroup()
            raise SandboxError("Der PDF-Dienst konnte nicht gestartet werden (%s)" % type(ex).__name__)
        self.pid = self.p.pid
        self.wfd = self.p.stdin.fileno()
        self.rfd = self.p.stdout.fileno()

    def service_pid(self):
        """PID des eigentlichen Dienstes (einziges Kind des Wächters) oder None."""
        try:
            kids = _read("/proc/%d/task/%d/children" % (self.pid, self.pid)).split()
        except OSError:
            return None
        return int(kids[0]) if len(kids) == 1 else None

    def verify_outer(self):
        """Nach der Begrüssung von aussen prüfen (Dienst hat sich bereits vollständig eingeschränkt)."""
        out = []
        child = self.service_pid()
        out.append(("Dienst läuft als einziges Kind des Wächters", child is not None, str(child)))
        if child is None:
            self.outer = out
            return out
        out += process_hardening_checks(self.pid, "Wächter")
        out += process_hardening_checks(child, "Dienst")
        mine, theirs = _ns_ids("self"), _ns_ids(child)
        for ns in LINUX_NAMESPACES:
            out.append(("Eigener %s-Namensraum" % ns, bool(theirs[ns]) and mine[ns] != theirs[ns], theirs[ns] or "-"))
        try:
            rows = [ln.split() for ln in _read("/proc/%d/uid_map" % child).splitlines()]
            ok = len(rows) == 1 and rows[0][1] == str(os.geteuid()) and rows[0][2] == "1"
            out.append(("Nur die eigene Benutzerkennung abgebildet (kein root von aussen)", ok, str(rows)))
        except OSError as ex:
            out.append(("Nur die eigene Benutzerkennung abgebildet (kein root von aussen)", False, ex.strerror))
        try:
            st = _status_fields(child)
            nspid = st.get("NSpid", "").split()
            out.append(("Eigener PID-Namensraum (Dienst ist dort PID 1)", len(nspid) >= 2 and nspid[-1] == "1",
                        st.get("NSpid", "-")))
        except OSError as ex:
            out.append(("Eigener PID-Namensraum (Dienst ist dort PID 1)", False, ex.strerror))
        out += self._fs_checks(child)
        out += self._net_checks(child)
        try:
            lim = _read("/proc/%d/limits" % child).splitlines()
            row = {ln[:26].strip(): ln[26:].split() for ln in lim[1:]}
            fs, core, asz = row.get("Max file size", []), row.get("Max core file size", []), \
                row.get("Max address space", [])
            out.append(("Dienst darf keine Dateien schreiben (RLIMIT_FSIZE = 0)", fs[:2] == ["0", "0"], " ".join(fs)))
            out.append(("Keine Speicherabbilder (RLIMIT_CORE = 0)", core[:2] == ["0", "0"], " ".join(core)))
            out.append(("Adressraumgrenze (%d MB)" % LINUX_MEMORY_MB, asz[:1] == [str(LINUX_MEMORY_MB * 1024 * 1024)],
                        " ".join(asz)))
        except OSError as ex:
            out.append(("Ressourcengrenzen lesbar", False, ex.strerror))
        if self.cg_dir is None and dev_no_cgroup():
            out.append(("cgroup v2: ÜBERSPRUNGEN (nur Entwicklung, %s=1)" % DEV_NO_CGROUP_ENV, True, self.cg_mode))
        else:
            try:
                path = proc_cgroup_path(child)
            except OSError:
                path = None
            if self.cg_dir is not None:
                want = "/" + os.path.relpath(self.cg_dir, cgroup2_mount() or "/sys/fs/cgroup")
                out.append(("cgroup v2: Dienst in der vorbereiteten cgroup", path == want, "%s (erwartet %s)"
                            % (path, want)))
            out += cgroup_checks(path, cgroup2_mount(), allowed_pids=self._cgroup_pids(child),
                                 label=" (%s)" % self.cg_mode)
        self.outer = out
        return out

    def _cgroup_pids(self, child):
        pids = {self.pid, child}
        for p in (self.pid, child):
            try:
                pids |= {int(t) for t in os.listdir("/proc/%d/task" % p)}
            except OSError:
                pass
        return pids

    @staticmethod
    def _fs_checks(child):
        out = []
        try:
            mounts = _mountinfo(child)
        except OSError as ex:
            return [("Eigenes Dateisystem (pivot_root)", False, ex.strerror)]
        root = [m for m in mounts if m[2] == "/"]
        ok_root = len(root) == 1 and root[0][4] == "tmpfs" and "ro" in root[0][3].split(",")
        out.append(("Eigenes Dateisystem: Wurzel ist ein leeres tmpfs, nur lesbar", ok_root,
                    "%s %s" % (root[0][4], root[0][3]) if root else "keine Wurzel"))
        rw = [m[2] for m in mounts if "ro" not in m[3].split(",")]
        out.append(("Eigenes Dateisystem: alle Einhängungen nur lesbar", not rw, ", ".join(rw[:5]) or "alle ro"))
        bad_types = sorted({m[4] for m in mounts if m[4] not in ("tmpfs", "proc") and m[2] in ("/", "/proc")})
        procs = [m for m in mounts if m[2] == "/proc"]
        out.append(("Eigenes /proc (nur eigener PID-Namensraum)", len(procs) == 1 and procs[0][4] == "proc"
                    and not bad_types, str(len(procs))))
        forbidden = [m[2] for m in mounts if m[2] in LINUX_FORBIDDEN_BINDS and m[2] not in ("/", "/proc")]
        out.append(("Keine Benutzer-/System-Wurzelordner eingebunden", not forbidden, ", ".join(forbidden) or "keine"))
        home = os.path.abspath(os.path.expanduser("~"))
        try:
            visible = os.listdir("/proc/%d/root%s" % (child, home)) if home not in ("/", "") else []
        except FileNotFoundError:
            visible = []
        except OSError as ex:
            visible = ["? (%s)" % ex.strerror]
        allowed = {os.path.relpath(m[2], home).split(os.sep)[0] for m in mounts if m[2].startswith(home + os.sep)}
        extra = sorted(set(visible) - allowed)
        out.append(("Benutzerprofil im Dienst leer (nur eingebundene Programmordner)", not extra,
                    ", ".join(extra[:5]) or "%d eingebundene Einträge" % len(visible)))
        return out

    @staticmethod
    def _net_checks(child):
        out = []
        try:
            devs = [ln.split(":")[0].strip() for ln in _read("/proc/%d/net/dev" % child).splitlines()[2:]]
            out.append(("Netz: nur das Loopback-Gerät vorhanden (leerer Netz-Namensraum)", devs == ["lo"],
                        ", ".join(devs)))
            routes = _read("/proc/%d/net/route" % child).splitlines()[1:]
            try:
                v6 = _read("/proc/%d/net/if_inet6" % child).splitlines()
            except FileNotFoundError:
                v6 = []                                   # IPv6 im Namensraum nicht aktiv -> keine Adressen
            out.append(("Netz: keine Adressen und keine Routen", not routes and not v6,
                        "%d Routen, %d IPv6-Adressen" % (len(routes), len(v6))))
        except OSError as ex:
            out.append(("Netz-Namensraum prüfbar", False, ex.strerror))
        return out

    def alive(self):
        return self.p.poll() is None

    def _remove_cgroup(self):
        if self.cg_dir:
            try:
                with open(os.path.join(self.cg_dir, "cgroup.kill"), "w") as f:
                    f.write("1")
            except OSError:
                pass
            for _i in range(30):
                try:
                    os.rmdir(self.cg_dir)
                    break
                except OSError:
                    import time
                    time.sleep(0.05)
            self.cg_dir = None

    def kill(self):
        try:
            os.killpg(self.pid, 9)                     # Wächter UND Dienst (gleiche Sitzung/Prozessgruppe)
        except (OSError, AttributeError):
            try:
                self.p.kill()
            except OSError:
                pass
        for f in (self.p.stdin, self.p.stdout):
            try:
                f.close()
            except OSError:
                pass
        try:
            self.p.wait(3)
        except subprocess.TimeoutExpired:
            pass
        self._remove_cgroup()


# --------------------------------------------------------------------------
# Linux, Variante «systemd-Socket» (ab 2.1.0, optional – NixOS-Modul bzw. packaging/systemd)
# --------------------------------------------------------------------------
DIENST_SOCKET_ENV = "PDFEDITOR_DIENST_SOCKET"
SYSTEMD_UNIT_PREFIX = "pdf-editor-dienst@"
# Eigenschaften der Instanz, die von aussen über systemctl bestätigt werden (Werte wie «systemctl show» sie liefert)
SYSTEMD_REQUIRED = {"DynamicUser": "yes", "PrivateNetwork": "yes", "NoNewPrivileges": "yes",
                    "MemoryDenyWriteExecute": "yes", "ProtectSystem": "strict", "ProtectHome": "yes",
                    "PrivateTmp": "yes", "PrivateDevices": "yes", "RestrictAddressFamilies": "AF_UNIX",
                    "CapabilityBoundingSet": "", "AmbientCapabilities": "", "MemorySwapMax": "0"}


def dienst_socket_path():
    """Pfad des systemd-Sockets oder None (dann startet die Oberfläche den Dienst selbst). Fertiges Programm/Paket:
    nur aus «linux-pfade.json» («dienst_socket»); Quellmodus zusätzlich PDFEDITOR_DIENST_SOCKET."""
    if not sys.platform.startswith("linux"):
        return None
    try:
        import linuxpaths
        cfg = linuxpaths.load_config(app_dir() if frozen() else ROOT) or {}
    except Exception:
        raise SandboxError("linux-pfade.json ist ungültig – der PDF-Dienst startet nicht.")
    path = cfg.get("dienst_socket") or (None if packaged() else os.environ.get(DIENST_SOCKET_ENV))
    if path and not os.path.isabs(path):
        raise SandboxError("Socket-Pfad des PDF-Dienstes ist kein absoluter Pfad.")
    return path


def _systemctl_show(unit, props):
    import shutil
    exe = shutil.which("systemctl")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "show", unit] + [x for p in props for x in ("-p", p)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_systemctl_show(r.stdout.decode("utf-8", "replace"))


def parse_systemctl_show(text):
    out = {}
    for ln in text.splitlines():
        k, sep, v = ln.partition("=")
        if sep:
            out[k.strip()] = v.strip()
    return out


def systemd_property_checks(props):
    """Unit-Eigenschaften der Dienst-Instanz prüfen (von aussen). Rückgabe [(name, ok, detail)]."""
    out = []
    for key, want in SYSTEMD_REQUIRED.items():
        got = props.get(key)
        out.append(("systemd: %s=%s" % (key, want or "(leer)"), got == want, "-" if got is None else got or "(leer)"))
    flt = props.get("SystemCallFilter", "")
    out.append(("systemd: SystemCallFilter gesetzt (Positivliste)", bool(flt) and not flt.startswith("~"),
                "%d Einträge" % len(flt.split())))
    out.append(("systemd: SystemCallArchitectures=native", props.get("SystemCallArchitectures") == "native",
                props.get("SystemCallArchitectures", "-")))
    return out


class _LinuxSocketProc:
    """
    Dienst als Instanz einer socket-aktivierten systemd-Unit (Accept=yes): eine eigene Unit je Verbindung, eigener
    dynamischer Benutzer (DynamicUser), ProtectSystem=strict, PrivateNetwork, … – die äussere Schicht. Im Dienst
    richtet apply_linux_self_sandbox wie im direkten Modus Namensräume, pivot_root, Landlock und seccomp ein.
    Von aussen bestätigt: Socket gehört root (von systemd angelegt), Unit-Eigenschaften (systemctl show), fremde
    Benutzerkennung, no_new_privs/seccomp/Capabilities und cgroup-Grenzen am laufenden Prozess.
    """

    def __init__(self, path):
        import linuxpaths
        self.outer, self.pid, self.unit = [], None, None
        prob = linuxpaths.trust_problem(os.path.dirname(path))
        if prob:
            raise SandboxError("Ordner des PDF-Dienst-Sockets nicht vertrauenswürdig (%s)." % prob)
        st = os.stat(path)
        if st.st_uid != 0 or not stat_issock(st.st_mode):
            raise SandboxError("PDF-Dienst-Socket gehört nicht root (systemd) – der PDF-Dienst startet nicht.")
        self.sock = _socket_mod.socket(_socket_mod.AF_UNIX, _socket_mod.SOCK_STREAM)
        try:
            self.sock.settimeout(10)
            self.sock.connect(path)
            self.sock.settimeout(None)
        except OSError as ex:
            self.sock.close()
            raise SandboxError("PDF-Dienst (systemd-Socket) nicht erreichbar (%s)." % ex.strerror)
        self.rfd = os.dup(self.sock.fileno())
        self.wfd = os.dup(self.sock.fileno())
        self.cg_mode = "systemd-socket"

    def _find(self):
        import shutil
        exe = shutil.which("systemctl")
        if not exe:
            return None
        pattern = "%s*-%d-%d.service" % (SYSTEMD_UNIT_PREFIX, os.getpid(), os.getuid())
        try:
            r = subprocess.run([exe, "list-units", "--plain", "--no-legend", "--all", pattern],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return None
        units = [ln.split()[0] for ln in r.stdout.decode("utf-8", "replace").splitlines() if ln.strip()]
        return units[-1] if units else None

    def verify_outer(self):
        out = []
        self.unit = self._find()
        out.append(("systemd: eigene Dienst-Instanz für diese Verbindung", bool(self.unit), self.unit or "-"))
        if not self.unit:
            self.outer = out
            return out
        props = _systemctl_show(self.unit, list(SYSTEMD_REQUIRED) + ["SystemCallFilter", "SystemCallArchitectures",
                                                                     "MainPID", "ControlGroup"]) or {}
        out += systemd_property_checks(props)
        try:
            self.pid = int(props.get("MainPID", "0"))
        except ValueError:
            self.pid = 0
        child = None
        if self.pid > 0:
            try:
                kids = _read("/proc/%d/task/%d/children" % (self.pid, self.pid)).split()
                child = int(kids[0]) if len(kids) == 1 else None
            except OSError:
                child = None
        out.append(("Dienst läuft als einziges Kind des Wächters", child is not None, "%s/%s" % (self.pid, child)))
        if child is None:
            self.outer = out
            return out
        try:
            uid = int(_status_fields(child).get("Uid", "-1 0").split()[0])
        except (OSError, ValueError):
            uid = -1
        out.append(("Dienst läuft unter eigenem, dynamischem Benutzer (nicht root, nicht der Anwender)",
                    uid not in (-1, 0, os.getuid()), str(uid)))
        out += process_hardening_checks(self.pid, "Wächter")
        out += process_hardening_checks(child, "Dienst")
        try:
            path = proc_cgroup_path(child)
        except OSError:
            path = None
        pids = {self.pid, child}
        for p in (self.pid, child):
            try:
                pids |= {int(t) for t in os.listdir("/proc/%d/task" % p)}
            except OSError:
                pass
        out += cgroup_checks(path, cgroup2_mount(), allowed_pids=pids, label=" (systemd-Unit)")
        self.outer = out
        return out

    def service_pid(self):
        return self.pid

    def alive(self):
        try:
            os.fstat(self.rfd)
        except OSError:
            return False
        return self.pid is None or os.path.exists("/proc/%d" % self.pid)

    def kill(self):
        for fd in ("rfd", "wfd"):
            try:
                os.close(getattr(self, fd))
            except (OSError, AttributeError):
                pass
        try:
            self.sock.shutdown(_socket_mod.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()                          # Dienst erhält EOF und beendet sich (systemd räumt die Unit ab)


def stat_issock(mode):
    import stat as _st
    return _st.S_ISSOCK(mode)


def _service_env():
    """Minimale Umgebung für den Dienst (keine Python-/Qt-Variablen von aussen)."""
    # Windows: TEMP/TMP/LOCALAPPDATA sind nötig, weil Windows beim Start eines AppContainer-Prozesses genau
    # diese Variablen auf die eigenen, leeren Ordner des Containers umschreibt (…\Packages\<SID>\AC\Temp);
    # fehlen sie im übergebenen Block, schlägt CreateProcessW mit Fehler 203 (ERROR_ENVVAR_NOT_FOUND) fehl.
    # Der Dienst erhält dadurch KEINEN Zugriff auf die Ordner des Benutzers (Werte im Dienst = Container-Ordner).
    keep = ("SystemRoot", "windir", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE") if sys.platform == "win32" \
        else ("LANG", "LC_ALL")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    if sys.platform != "win32":
        env["PATH"] = "/usr/bin:/bin"
        # ab 2.1.0: Schriftordner aus der tatsächlichen Umgebung (fontconfig; NixOS: Store-Pfade). Der Dienst prüft
        # jeden Ordner selbst (root-eigen, nicht beschreibbar), bevor er ihn read-only einbindet.
        try:
            import linuxpaths
            fdirs = linuxpaths.font_dirs(discover=True)
        except Exception:
            fdirs = []
        if fdirs:
            env["PDFEDITOR_FONT_DIRS"] = ":".join(fdirs)
        for k in ("PDFEDITOR_SYSTEM_LIB_DIRS",):              # ausdrückliche Angabe (Entwicklung/eigene Pakete)
            if os.environ.get(k):
                env[k] = os.environ[k]
        # ab 2.1.2, nur Quellmodus (nix develop): Prüfsummen der angepassten Engine-.so (dllguard._dev_engine_pins);
        # ohne sie prüft der Dienst gegen den Lock und lehnt die von autoPatchelf angepasste Engine ab
        if sys.platform.startswith("linux") and os.environ.get(ENGINE_PINS_ENV) and not packaged():
            env[ENGINE_PINS_ENV] = os.environ[ENGINE_PINS_ENV]
    # Benutzerprofil der Oberfläche: der Dienst prüft, dass er es NICHT auflisten kann
    env["PDFEDITOR_PROFILE"] = os.path.abspath(os.path.expanduser("~"))
    env["PDFEDITOR_SERVICE"] = "1"
    if sys.platform == "win32" and _dev_venv_site():         # ab 2.1.2: nur Quellmodus (siehe service_command)
        env[DEV_SITE_ENV] = _dev_venv_site()
    return env


def start_service(cmd=None):
    """Startet den Dienst in der Sandbox (Oberflächenseite) – immer mit ALLEN Schutzmassnahmen (ab 2.0.1 gibt es
    keine Parameter mehr, um einzelne wegzulassen). Fail-closed: SandboxError."""
    explicit = cmd is not None
    if sys.platform.startswith("linux") and not explicit:
        sock = dienst_socket_path()                     # ab 2.1.0: optional systemd-Socket (NixOS-Modul)
        if sock:
            return _LinuxSocketProc(sock)
    cmd = cmd or service_command()
    if sys.platform == "win32":
        return _WinProc(cmd)                                   # pragma: no cover - nur Windows
    if sys.platform.startswith("linux"):
        return _LinuxProc(cmd)
    raise SandboxError("Für dieses Betriebssystem gibt es keine Sandbox – der PDF-Dienst startet nicht.")


def make_canary():
    """Testdatei im Benutzerbereich, die der Dienst NICHT lesen darf (Probe der Dateisperre)."""
    import tempfile
    fd, path = tempfile.mkstemp(prefix="pdfeditor-sandbox-probe-", suffix=".bin")
    with os.fdopen(fd, "wb") as f:
        f.write(secrets.token_bytes(32))
    return path


# ==========================================================================
# Dienstseite: Linux selbst einschränken (ab 2.1.0)
# ==========================================================================
_LL_FS = {"EXECUTE": 1 << 0, "WRITE_FILE": 1 << 1, "READ_FILE": 1 << 2, "READ_DIR": 1 << 3,
          "REMOVE_DIR": 1 << 4, "REMOVE_FILE": 1 << 5, "MAKE_CHAR": 1 << 6, "MAKE_DIR": 1 << 7,
          "MAKE_REG": 1 << 8, "MAKE_SOCK": 1 << 9, "MAKE_FIFO": 1 << 10, "MAKE_BLOCK": 1 << 11,
          "MAKE_SYM": 1 << 12, "REFER": 1 << 13, "TRUNCATE": 1 << 14, "IOCTL_DEV": 1 << 15}
_LL_ABI_FS = {1: (1 << 13) - 1, 2: (1 << 14) - 1, 3: (1 << 15) - 1, 4: (1 << 15) - 1, 5: (1 << 16) - 1}

# prctl/mount-Konstanten (linux/prctl.h, linux/mount.h)
PR_SET_PDEATHSIG, PR_SET_NO_NEW_PRIVS, PR_CAPBSET_DROP, PR_SET_SECUREBITS = 1, 38, 24, 28
PR_CAP_AMBIENT, PR_CAP_AMBIENT_IS_SET, PR_CAP_AMBIENT_CLEAR_ALL, PR_CAPBSET_READ = 47, 1, 4, 23
PR_SET_MDWE, PR_GET_MDWE, PR_MDWE_REFUSE_EXEC_GAIN = 65, 66, 1
SECUREBITS_LOCKED = 0x01 | 0x02 | 0x04 | 0x08 | 0x20 | 0x40 | 0x80   # NOROOT, NO_SETUID_FIXUP, KEEP_CAPS-Sperre,
#                                                                     NO_CAP_AMBIENT_RAISE – jeweils gesperrt
MS_RDONLY, MS_NOSUID, MS_NODEV, MS_NOEXEC, MS_REMOUNT = 1, 2, 4, 8, 32
MS_NOATIME, MS_NODIRATIME, MS_BIND, MS_REC, MS_PRIVATE, MS_RELATIME = 1024, 2048, 4096, 16384, 1 << 18, 1 << 21
MNT_DETACH = 2
ST_FLAGS_TO_MS = ((os.ST_RDONLY if hasattr(os, "ST_RDONLY") else 1, MS_RDONLY), (2, MS_NOSUID), (4, MS_NODEV),
                  (8, MS_NOEXEC), (1024, MS_NOATIME), (2048, MS_NODIRATIME), (4096, MS_RELATIME))
LINUX_FACTS = {}      # beim Einrichten festgestellt (vor seccomp) – Teil der Prüfung von innen


def _landlock(read_paths):
    """Landlock: nur Lesen in read_paths; kein Schreiben, kein Ausführen, kein TCP, keine Signale nach aussen."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    abi = libc.syscall(444, None, ctypes.c_size_t(0), ctypes.c_uint32(1))
    if abi < 1:
        raise SandboxError("Landlock nicht verfügbar (Kernel)")
    fs = _LL_ABI_FS.get(abi, (1 << 16) - 1)
    net = 0b11 if abi >= 4 else 0                          # BIND_TCP | CONNECT_TCP
    scoped = 0b11 if abi >= 6 else 0                       # abstrakte Unix-Sockets, Signale
    attr = struct.pack("=QQQ", fs, net, scoped) if abi >= 6 else (struct.pack("=QQ", fs, net) if abi >= 4
                                                                     else struct.pack("=Q", fs))
    buf = ctypes.create_string_buffer(attr, len(attr))
    rfd = libc.syscall(444, buf, ctypes.c_size_t(len(attr)), ctypes.c_uint32(0))
    if rfd < 0:
        raise SandboxError("Landlock-Regelsatz: %s" % os.strerror(ctypes.get_errno()))
    try:
        ro = _LL_FS["READ_FILE"] | _LL_FS["READ_DIR"]
        for p in read_paths:
            try:
                pfd = os.open(p, os.O_PATH | os.O_CLOEXEC)
            except OSError:
                continue
            try:
                allowed = ro if os.path.isdir(p) else _LL_FS["READ_FILE"]
                rule = ctypes.create_string_buffer(struct.pack("=Qi", allowed & fs, pfd), 12)
                if libc.syscall(445, ctypes.c_int(rfd), ctypes.c_int(1), rule, ctypes.c_uint32(0)) != 0:
                    raise SandboxError("Landlock-Regel für %s: %s" % (p, os.strerror(ctypes.get_errno())))
            finally:
                os.close(pfd)
        if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
            raise SandboxError("no_new_privs: %s" % os.strerror(ctypes.get_errno()))
        if libc.syscall(446, ctypes.c_int(rfd), ctypes.c_uint32(0)) != 0:
            raise SandboxError("Landlock aktivieren: %s" % os.strerror(ctypes.get_errno()))
    finally:
        os.close(rfd)
    return abi


def _libc():
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mount.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p]
    libc.umount2.argtypes = [ctypes.c_char_p, ctypes.c_int]
    libc.syscall.restype = ctypes.c_long
    libc.prctl.restype = ctypes.c_int
    return libc


def _enc(p):
    return None if p is None else os.fsencode(p)


def _mount(libc, src, dst, fstype, flags, data=None):
    if libc.mount(_enc(src), _enc(dst), _enc(fstype), flags, _enc(data)) != 0:
        e = ctypes.get_errno()
        raise SandboxError("mount %s -> %s: %s" % (src, dst, os.strerror(e)))


def _write_file(path, text):
    fd = os.open(path, os.O_WRONLY)
    try:
        os.write(fd, text.encode("ascii"))
    finally:
        os.close(fd)


def _python_dirs():
    """Ordner, aus denen Python nach dem Start noch Module lädt (sys.path) – Nix-Verknüpfungsordner aufgelöst."""
    import linuxpaths
    out = []
    for p in sys.path:
        if not p or not os.path.isdir(p):
            continue
        out.append(os.path.realpath(p))
        real = os.path.realpath(p)
        if real.startswith(linuxpaths.NIX_STORE + "/"):         # python.withPackages: Verknüpfungen in den Store
            try:
                names = os.listdir(real)[:5000]
            except OSError:
                names = []
            for n in names:
                r = linuxpaths.store_root(os.path.join(real, n))
                if r:
                    out.append(r)
    return out


def _bind_plan(sysdirs, fontdirs):
    """
    Liste der Pfade, die read-only in die neue (leere) Wurzel des Dienstes eingebunden werden – genau das, was der
    Dienst zum Laufen braucht: Programm-/Python-Ordner, Engine, vertrauenswürdige Systembibliotheksordner (FHS bzw.
    Nix-Store-Closure), Schriftordner, ld.so.cache (falls vorhanden) und drei Gerätedateien.
    Rückgabe [(pfad, art)] mit art in {"dir", "file", "dev"}; verschachtelte Pfade auf demselben Dateisystem
    entfallen (sind im übergeordneten Bind enthalten). Verbotene Wurzelordner -> SandboxError.
    """
    import linuxpaths
    cands = [(p, "dir") for p in [ROOT, app_dir()] + _python_dirs() + linuxpaths.engine_dirs()
             + list(sysdirs) + list(fontdirs)]
    cache = linuxpaths.ld_so_cache()
    if cache:
        cands.append((cache, "file"))
    cands += [(d, "dev") for d in LINUX_DEVICES if os.path.exists(d)]
    home = os.path.realpath(os.environ.get("PDFEDITOR_PROFILE") or os.path.expanduser("~"))
    plan, seen = [], set()
    for p, kind in sorted(cands, key=lambda x: (len(os.path.realpath(x[0])), x[0])):
        real = p if kind == "dev" else os.path.realpath(p)
        if real in seen or not os.path.exists(real):
            continue
        if real in LINUX_FORBIDDEN_BINDS or (home not in ("/", "") and (real == home or home.startswith(real + "/"))):
            raise SandboxError("Dieser Ordner darf nicht in den PDF-Dienst eingebunden werden: %s" % real)
        if kind != "dev":
            st = os.stat(real)
            parent = next((q for q, k in plan if k == "dir" and real.startswith(q.rstrip("/") + "/")), None)
            if parent is not None and os.stat(parent).st_dev == st.st_dev:
                continue                                 # schon im übergeordneten Bind enthalten
        seen.add(real)
        plan.append((real, "dir" if kind == "dir" and os.path.isdir(real) else kind if kind == "dev" else "file"))
    return plan


def _locked_flags(path):
    """Einhängeoptionen des Quell-Dateisystems, die ein Bind übernehmen MUSS (sonst verweigert der Kernel)."""
    f = os.statvfs(path).f_flag
    return sum(ms for st, ms in ST_FLAGS_TO_MS if f & st)


def _mkpath(root, path, as_file):
    cur = root
    parts = [x for x in path.split("/") if x]
    for i, part in enumerate(parts):
        cur = os.path.join(cur, part)
        last = i == len(parts) - 1
        if os.path.lexists(cur):
            continue
        if last and as_file:
            os.close(os.open(cur, os.O_CREAT | os.O_WRONLY, 0o644))
        else:
            os.mkdir(cur, 0o755)


def _setup_filesystem(libc, plan):
    """
    Neue, fast leere Wurzel (pivot_root), wie bei bubblewrap: privat einhängen, tmpfs als Zwischenwurzel, alte
    Wurzel unter /oldroot, neue Wurzel als tmpfs, Binds read-only, eigenes /proc, Wurzel read-only, alte Wurzel
    entfernen. Muss im neuen PID-Namensraum (als PID 1) laufen, damit /proc nur den Dienst zeigt.
    """
    import seccompbpf
    pivot_nr = seccompbpf.syscall_nr("pivot_root")
    _mount(libc, None, "/", None, MS_REC | MS_PRIVATE)
    base = next((d for d in ("/tmp", "/run", "/mnt", "/var/tmp") if os.path.isdir(d) and not os.path.islink(d)), None)
    if base is None:
        raise SandboxError("kein Ordner für die Zwischenwurzel (/tmp, /run, /mnt) vorhanden")
    _mount(libc, "tmpfs", base, "tmpfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, "size=1m,nr_inodes=64,mode=0700")
    os.mkdir(os.path.join(base, "newroot"), 0o755)
    os.mkdir(os.path.join(base, "oldroot"), 0o700)
    if libc.syscall(pivot_nr, _enc(base), _enc(os.path.join(base, "oldroot"))) != 0:
        raise SandboxError("pivot_root (Zwischenwurzel): %s" % os.strerror(ctypes.get_errno()))
    os.chdir("/")
    new = "/newroot"
    # ab 2.1.2 auch noexec: in der Wurzel liegen nur Ordner, Verknüpfungen und die Markierungsdatei
    _mount(libc, "tmpfs", new, "tmpfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, "size=4m,nr_inodes=8192,mode=0755")
    for path, kind in plan:
        src = "/oldroot" + path
        dst = new + path
        _mkpath(new, path, kind != "dir")
        _mount(libc, src, dst, None, MS_BIND)
        flags = MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NOSUID | _locked_flags(src)
        if kind != "dev":
            flags |= MS_NODEV
        else:
            flags |= MS_NOEXEC      # ab 2.1.2: kein ausführbares mmap von Geräten (/dev/zero = anonymer Speicher)
        _mount(libc, None, dst, None, flags)
    # Verknüpfungen der obersten Ebene, die auf eingebundene Ordner zeigen (merged-/usr: /lib -> usr/lib), damit
    # die Pfade aus ld.so.cache gleich bleiben
    for name in sorted(os.listdir("/oldroot")):
        lp = os.path.join("/oldroot", name)
        if not os.path.islink(lp) or os.path.lexists(os.path.join(new, name)):
            continue
        tgt = os.readlink(lp)
        absolute = os.path.normpath(tgt if tgt.startswith("/") else "/" + tgt)
        if any(p == absolute or p.startswith(absolute + "/") or absolute.startswith(p + "/") for p, _k in plan):
            os.symlink(tgt, os.path.join(new, name))
    os.mkdir(new + "/proc", 0o555)
    _mount(libc, "proc", new + "/proc", "proc", MS_NOSUID | MS_NODEV | MS_NOEXEC | MS_RDONLY)
    fd = os.open(new + ROOT_MARKER, os.O_CREAT | os.O_WRONLY, 0o644)
    os.write(fd, b"PDF Editor: Wurzel des PDF-Dienstes (Landlock-Probe)\n")
    os.close(fd)
    os.chdir(new)
    if libc.syscall(pivot_nr, b".", b".") != 0:
        raise SandboxError("pivot_root: %s" % os.strerror(ctypes.get_errno()))
    if libc.umount2(b".", MNT_DETACH) != 0:
        raise SandboxError("alte Wurzel lösen: %s" % os.strerror(ctypes.get_errno()))
    os.chdir("/")
    _mount(libc, None, "/", None, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC)


def _net_probe_pre_seccomp():
    """
    Im leeren Netz-Namensraum, VOR seccomp: was sieht der Dienst vom Netz? Rückgabe [(name, ok, detail)].
    Die Gerätesicht kommt aus dem eigenen /proc (ohne Sockets – funktioniert auch unter systemd mit
    RestrictAddressFamilies=AF_UNIX); die Verbindungsproben akzeptieren nur «vom OS verweigert».
    """
    import fcntl
    out = []
    try:
        names = [ln.split(":")[0].strip() for ln in _read("/proc/self/net/dev").splitlines()[2:]]
    except OSError as ex:
        names = ["? (%s)" % ex.strerror]
    out.append(("Netz-Namensraum: nur Loopback-Gerät (bei Einrichtung)", names == ["lo"], ", ".join(names)))
    try:
        trie = _read("/proc/self/net/fib_trie")
    except OSError:
        trie = ""
    flags = None
    try:
        s = _socket_mod.socket(_socket_mod.AF_INET, _socket_mod.SOCK_DGRAM)
        try:
            flags = struct.unpack("16sH", fcntl.ioctl(s.fileno(), 0x8913, struct.pack("16sH", b"lo", 0)))[1]
        finally:
            s.close()
    except OSError:
        pass                                            # z. B. RestrictAddressFamilies: dann zählt fib_trie allein
    lo_down = "127.0.0.1" not in trie and (flags is None or not flags & 1)
    out.append(("Netz-Namensraum: Loopback ausgeschaltet (kein 127.0.0.1)", lo_down,
                "Flags %s, 127.0.0.1 %s" % ("0x%X" % flags if flags is not None else "-",
                                            "vorhanden!" if "127.0.0.1" in trie else "nicht vorhanden")))
    denied = (errno.ENETUNREACH, errno.EACCES, errno.EPERM, errno.EAFNOSUPPORT)
    for addr, name in ((TEST_NET_ADDR, "Internet-Adresse"), (("127.0.0.1", 9), "Loopback 127.0.0.1")):
        label = "Netz-Namensraum: %s unerreichbar (vom OS verweigert)" % name
        try:
            s = _socket_mod.socket(_socket_mod.AF_INET, _socket_mod.SOCK_STREAM)
        except OSError as ex:
            out.append((label, ex.errno in denied, "Socket nicht anlegbar (Fehler %s)" % ex.errno))
            continue
        try:
            s.settimeout(2)
            s.connect(addr)
            out.append((label, False, "Verbindung möglich!"))
        except OSError as ex:
            out.append((label, ex.errno in denied, "Fehler %s" % ex.errno))
        finally:
            s.close()
    return out


def _drop_capabilities(libc, cap_last):
    """
    Alle Capabilities endgültig abgeben: Securebits gesperrt (kein «root bekommt Capabilities»), Bounding- und
    Ambient-Set leer, danach capset(0) für effective/permitted/inheritable. Bestätigt über capget und
    PR_CAPBSET_READ/PR_CAP_AMBIENT_IS_SET – NICHT über /proc (der Wächter sieht nach pivot_root des Dienstes ein
    fremdes /proc).
    """
    if libc.prctl(PR_SET_SECUREBITS, SECUREBITS_LOCKED, 0, 0, 0) != 0:
        raise SandboxError("Securebits: %s" % os.strerror(ctypes.get_errno()))
    for cap in range(cap_last + 1):
        if libc.prctl(PR_CAPBSET_DROP, cap, 0, 0, 0) != 0:
            raise SandboxError("Bounding-Set (Capability %d): %s" % (cap, os.strerror(ctypes.get_errno())))
    if libc.prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL, 0, 0, 0) != 0:
        raise SandboxError("Ambient-Set: %s" % os.strerror(ctypes.get_errno()))
    hdr = ctypes.create_string_buffer(struct.pack("=Ii", 0x20080522, 0), 8)    # _LINUX_CAPABILITY_VERSION_3
    if libc.capset(hdr, ctypes.create_string_buffer(b"\0" * 24, 24)) != 0:
        raise SandboxError("capset: %s" % os.strerror(ctypes.get_errno()))
    got = ctypes.create_string_buffer(24)
    if libc.capget(ctypes.create_string_buffer(struct.pack("=Ii", 0x20080522, 0), 8), got) != 0:
        raise SandboxError("capget: %s" % os.strerror(ctypes.get_errno()))
    bnd = [c for c in range(cap_last + 1) if libc.prctl(PR_CAPBSET_READ, c, 0, 0, 0) != 0]
    amb = [c for c in range(cap_last + 1) if libc.prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_IS_SET, c, 0, 0) > 0]
    if got.raw != b"\0" * 24 or bnd or amb:
        raise SandboxError("Capabilities nicht vollständig abgegeben (capget %s, Bounding %s, Ambient %s)"
                           % (got.raw.hex(), bnd[:5], amb[:5]))


def _enable_mdwe(libc):
    """
    W^X für den ganzen Prozess (PR_SET_MDWE, Linux >= 6.3). Rückgabe (name, ok, detail, aktiv).
    Ab 2.1.1 ehrlich unterschieden: Fehlt MDWE (EINVAL), gilt W^X NICHT als «erzwungen», sondern hängt allein an der
    seccomp-Regel, die seit 2.1.1 auch den nachträglichen Wechsel RW -> RX sperrt (jedes PROT_EXEC bei
    mprotect/pkey_mprotect, anonymer ausführbarer Speicher). Ob das wirklich greift, misst danach _probe_wx() im
    fertigen Dienst; schlägt eine Probe fehl, verweigert der Dienst jede PDF-Verarbeitung (fail-closed).
    """
    if libc.prctl(PR_SET_MDWE, PR_MDWE_REFUSE_EXEC_GAIN, 0, 0, 0) != 0:
        e = ctypes.get_errno()
        if e == errno.EINVAL:
            return ("W^X: Kernel ohne MDWE – Ersatz: seccomp sperrt jedes nachträgliche Ausführbarmachen "
                    "(Nachweis: W^X-Proben)", True, "PR_SET_MDWE nicht unterstützt (EINVAL)", False)
        raise SandboxError("PR_SET_MDWE: %s" % os.strerror(e))
    got = libc.prctl(PR_GET_MDWE, 0, 0, 0, 0)
    active = got >= 0 and got & PR_MDWE_REFUSE_EXEC_GAIN == 1
    return ("W^X erzwungen (MDWE: kein nachträglich ausführbarer Speicher) + seccomp", active,
            "PR_GET_MDWE=%d" % got, active)


def _service_cgroup_setup():
    """VOR allen Namensräumen: (direkter Modus) in die vorbereitete cgroup wechseln; dann die eigenen Grenzen
    prüfen. Rückgabe [(name, ok, detail)]."""
    if dev_no_cgroup() and os.environ.get(DEV_NO_CGROUP_ENV) == "1":
        return [("cgroup v2: ÜBERSPRUNGEN (nur Entwicklung, %s=1)" % DEV_NO_CGROUP_ENV, True, "Quellmodus")]
    mount = cgroup2_mount()
    rel = os.environ.get(CGROUP_ENV)
    if rel:
        if not mount or not rel.startswith("/pdf-editor-dienst-") or "/" in rel[1:] or ".." in rel:
            return [("cgroup v2: vorbereitete cgroup gültig", False, rel)]
        try:
            _write_file(os.path.join(mount, rel.lstrip("/"), "cgroup.procs"), "0")
        except OSError as ex:
            return [("cgroup v2: in die vorbereitete cgroup gewechselt", False, ex.strerror)]
    try:
        path = proc_cgroup_path()
    except OSError:
        path = None
    out = cgroup_checks(path, mount, allowed_pids={os.getpid()}, label=" (vom Dienst geprüft)")
    if rel:
        out.append(("cgroup v2: Dienst in der vorbereiteten cgroup", path == rel, "%s (erwartet %s)" % (path, rel)))
    return out


def _cap_last(libc):
    """Höchste Capability-Nummer des Kernels – aus /proc/sys oder (ProcSubset=pid unter systemd) durch Abfragen."""
    try:
        return int(_read("/proc/sys/kernel/cap_last_cap"))
    except (OSError, ValueError):
        n = 0
        while n < 128 and libc.prctl(PR_CAPBSET_READ, n + 1, 0, 0, 0) >= 0:
            n += 1
        return n


def _landlock_paths(plan):
    return [p for p, _k in plan] + ["/proc/self"]


def _linux_waiter(child, cap_last):                               # pragma: no cover - eigener Prozess
    """Wächter (ausserhalb des PID-Namensraums): spricht nicht mit der Oberfläche, tut nichts ausser warten.
    Selbst ohne Dateizugriff (Landlock ohne Regeln), ohne Capabilities, mit eigenem, sehr kleinem seccomp-Filter."""
    import seccompbpf
    code = 70
    try:
        for fd in (0, 1):
            os.close(fd)
        import resource
        libc = _libc()
        for lim, val in ((resource.RLIMIT_FSIZE, 0), (resource.RLIMIT_CORE, 0), (resource.RLIMIT_NOFILE, 16),
                         (resource.RLIMIT_AS, LINUX_MEMORY_MB * 1024 * 1024)):
            resource.setrlimit(lim, (val, val))
        _drop_capabilities(libc, cap_last)
        _landlock([])                                       # ohne Regeln: kein Dateizugriff (setzt no_new_privs)
        seccompbpf.install(seccompbpf.WAITER_POLICY)
        while True:
            _pid, status = os.waitpid(child, 0)
            if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                break
        code = os.waitstatus_to_exitcode(status)
        code = code if code >= 0 else 128 - code
    finally:
        os._exit(code)


def _profile_from_socket_peer():
    """systemd-Socket-Modus: Die Oberfläche übergibt keine Umgebung. Ihr Benutzerprofil (für die Probe «nicht
    auflistbar») ergibt sich aus der Benutzerkennung des Gegenübers am Socket (SO_PEERCRED) – vor der Sandbox."""
    try:
        s = _socket_mod.socket(fileno=os.dup(0))
    except OSError:
        return
    try:
        if s.family != _socket_mod.AF_UNIX:
            return
        _pid, uid, _gid = struct.unpack("3i", s.getsockopt(_socket_mod.SOL_SOCKET, _socket_mod.SO_PEERCRED, 12))
        import pwd
        os.environ["PDFEDITOR_PROFILE"] = pwd.getpwuid(uid).pw_dir
    except (OSError, KeyError, ImportError):
        pass
    finally:
        s.close()


def apply_linux_self_sandbox():
    """
    Im Dienst ganz am Anfang aufrufen (einziger Thread, VOR dem Laden der PDF-Engine). Kehrt nur im eigentlichen
    Dienst zurück (PID 1 im eigenen PID-Namensraum); der aufrufende Prozess wird zum Wächter. Jeder Fehler ->
    SandboxError (der Dienst beendet sich, keine PDF-Verarbeitung).
      0. Vorab im ursprünglichen Namensraum: Architektur (seccomp-Tabelle), vertrauenswürdige Pfade (linuxpaths),
         Bind-Liste, cgroup v2 (Wechsel in die vorbereitete cgroup bzw. Prüfung der systemd-Scope-Grenzen).
      1. unshare: eigener User-, Mount-, Netz-, IPC-, UTS-, PID- und cgroup-Namensraum; nur die eigene UID/GID
         abgebildet (kein root von aussen), setgroups gesperrt, eigener Rechnername.
      2. fork: Kind = PID 1 im neuen PID-Namensraum (stirbt mit dem Wächter: PDEATHSIG).
      3. Dateisystem: pivot_root in ein tmpfs mit read-only-Binds (_bind_plan), eigenes /proc, Wurzel read-only.
      4. Netz: leerer Namensraum (nur «lo», ausgeschaltet) – Probe vor seccomp.
      5. Landlock (nur Lesen in den eingebundenen Pfaden), no_new_privs, Ressourcengrenzen.
      6. Capabilities abgeben (Bounding/Ambient/Inheritable leer, Securebits gesperrt), W^X (MDWE).
      7. seccomp-bpf: Positivliste (seccompbpf.SERVICE_POLICY), alles andere beendet den Prozess (SIGSYS).
    """
    import resource
    import seccompbpf
    import linuxpaths
    if LINUX_FACTS.get("done"):
        raise SandboxError("Sandbox ist bereits eingerichtet")
    for k in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):     # nur für systemd-run nötig gewesen
        os.environ.pop(k, None)
    if not os.environ.get("PDFEDITOR_PROFILE"):
        _profile_from_socket_peer()
    facts = LINUX_FACTS
    try:
        facts["arch"] = seccompbpf.current_arch()
    except seccompbpf.SeccompError as ex:
        raise SandboxError(str(ex))
    libc = _libc()
    facts["ns_before"] = _ns_ids("self")
    try:
        sysdirs = linuxpaths.trusted_system_dirs(app_dir() if frozen() else None)
        fontdirs = linuxpaths.font_dirs(app_dir() if frozen() else None)
    except linuxpaths.LinuxPathError as ex:
        raise SandboxError(str(ex))
    if not sysdirs:
        raise SandboxError("keine vertrauenswürdigen Systembibliotheksordner gefunden")
    if not packaged():
        import dllguard
        dllguard.preload_dev_engine_pins()       # ab 2.1.2: VOR dem User-Namensraum (dort erscheint root als «nobody»)
    plan = _bind_plan(sysdirs, fontdirs)
    facts["binds"] = plan
    facts["system_dirs_source"] = linuxpaths.system_dirs_source(app_dir() if frozen() else None)
    facts["cgroup"] = _service_cgroup_setup()
    bad = [c for c in facts["cgroup"] if not c[1]]
    if bad:
        raise SandboxError("cgroup v2: %s" % "; ".join("%s (%s)" % (c[0], c[2]) for c in bad))
    cap_last = _cap_last(libc)
    uid, gid = os.getuid(), os.getgid()
    try:
        os.unshare(CLONE_NEWUSER | CLONE_NEWNS | CLONE_NEWNET | CLONE_NEWIPC | CLONE_NEWUTS | CLONE_NEWPID
                   | CLONE_NEWCGROUP)
    except (OSError, AttributeError) as ex:
        raise SandboxError("Namensräume nicht verfügbar (%s) – unter Ubuntu ab 23.10 ist dafür das AppArmor-Profil "
                           "aus packaging/apparmor nötig" % ex)
    try:
        _write_file("/proc/self/setgroups", "deny")
        _write_file("/proc/self/uid_map", "%d %d 1" % (uid, uid))
        _write_file("/proc/self/gid_map", "%d %d 1" % (gid, gid))
        _socket_mod.sethostname(SERVICE_HOSTNAME)
    except OSError as ex:
        raise SandboxError("Benutzer-Namensraum nicht einrichtbar (%s) – unter Ubuntu ab 23.10 ist dafür das "
                           "AppArmor-Profil aus packaging/apparmor nötig" % ex.strerror)
    child = os.fork()
    if child:
        _linux_waiter(child, cap_last)                           # kehrt nie zurück
    # --- ab hier: eigentlicher Dienst, PID 1 im eigenen PID-Namensraum ---
    libc.prctl(PR_SET_PDEATHSIG, 9, 0, 0, 0)
    _setup_filesystem(libc, plan)
    facts["ns_after"] = _ns_ids("self")
    facts["net"] = _net_probe_pre_seccomp()
    if not all(c[1] for c in facts["net"]):
        raise SandboxError("Netz-Namensraum nicht leer: %s" % [c for c in facts["net"] if not c[1]])
    abi = _landlock(_landlock_paths(plan))
    mem = LINUX_MEMORY_MB * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (SERVICE_NOFILE, SERVICE_NOFILE))
    _drop_capabilities(libc, cap_last)
    mdwe = _enable_mdwe(libc)
    if not mdwe[1]:
        raise SandboxError("W^X: %s (%s)" % (mdwe[0], mdwe[2]))
    facts["mdwe"] = mdwe[:3]
    facts["landlock_abi"] = abi
    try:
        seccompbpf.install(seccompbpf.SERVICE_POLICY, mdwe_active=mdwe[3])
    except seccompbpf.SeccompError as ex:
        raise SandboxError(str(ex))
    facts["done"] = True
    return abi


# ==========================================================================
# Dienstseite: Prüfungen von innen
# ==========================================================================
def _probe_network():
    """Verbindungsversuch muss vom Betriebssystem verweigert werden (nicht nur fehlschlagen)."""
    try:
        s = _socket_mod.socket(_socket_mod.AF_INET, _socket_mod.SOCK_STREAM)
    except OSError as ex:                      # Linux ab 2.1.0: seccomp verweigert schon das Anlegen (EACCES)
        return ex.errno in (errno.EACCES, errno.EPERM), "Socket nicht anlegbar (Fehler %s)" % ex.errno
    try:
        s.settimeout(3)
        s.connect(TEST_NET_ADDR)
        return False, "Verbindung möglich!"
    except OSError as ex:
        code = getattr(ex, "winerror", None) or ex.errno
        if sys.platform == "win32":
            return code in (10013, errno.EACCES), "Fehler %s" % code            # WSAEACCES (AppContainer)
        return code in (errno.ENETUNREACH, errno.EACCES, errno.EPERM), "Fehler %s" % code
    finally:
        s.close()


def _probe_file_read(path, isolated=False):
    """isolated (nur Linux ab 2.1.0): eigenes Dateisystem bestätigt – dann ist «nicht vorhanden» der Nachweis
    (der Pfad existiert im Dienst gar nicht). Ohne bestätigte Isolation zählt nur «Zugriff verweigert»."""
    try:
        with open(path, "rb") as f:
            f.read(1)
        return False, "Testdatei lesbar!"
    except PermissionError:
        return True, "Zugriff verweigert"
    except FileNotFoundError:
        return bool(isolated), "nicht sichtbar (eigenes Dateisystem)" if isolated else "nicht gefunden"
    except OSError as ex:
        return ex.errno in (errno.EACCES, errno.EPERM), "Fehler %s" % ex.errno


def _probe_file_write(folder, isolated=False):
    target = os.path.join(folder, "pdfeditor-sandbox-write-%s.tmp" % secrets.token_hex(6))
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except PermissionError:
        return True, "Zugriff verweigert"
    except FileNotFoundError:
        return bool(isolated), "Ordner nicht sichtbar (eigenes Dateisystem)" if isolated else "nicht gefunden"
    except OSError as ex:
        return ex.errno in (errno.EACCES, errno.EPERM, errno.EROFS), "Fehler %s" % ex.errno
    os.close(fd)
    try:
        os.remove(target)
    except OSError:
        pass
    return False, "Schreiben möglich!"


def _probe_spawn_linux():
    """
    Linux (ab 2.1.0): echte Probe ohne Hilfsdateien (bis 2.0.2 scheiterte Popen schon beim Öffnen von /dev/null
    zum Schreiben – das war kein Nachweis der Prozesssperre). 1) fork() muss vom OS verweigert werden (seccomp: EPERM);
    gelingt er doch, endet das Kind sofort. 2) execve(NULL, …) direkt als Systemaufruf: seccomp antwortet EPERM,
    OHNE Filter käme EFAULT (ungültige Adresse) – in keinem Fall wird ein Programm ausgeführt.
    """
    try:
        pid = os.fork()
    except OSError as ex:
        fork_ok, fork_d = ex.errno in (errno.EPERM, errno.EACCES), "fork: Fehler %s" % ex.errno
    else:
        if pid == 0:                                            # pragma: no cover - nur bei fehlender Sperre
            os._exit(0)
        os.waitpid(pid, 0)
        return False, "fork möglich!"
    import seccompbpf
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    ctypes.set_errno(0)
    r = libc.syscall(ctypes.c_long(seccompbpf.syscall_nr("execve")), None, None, None)
    e = ctypes.get_errno()
    exec_ok = r == -1 and e == errno.EPERM
    return fork_ok and exec_ok, "%s; execve: Fehler %s" % (fork_d, e)


def _probe_spawn():
    if sys.platform != "win32":
        return _probe_spawn_linux()
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe") \
        if sys.platform == "win32" else "/bin/true"
    try:
        p = subprocess.Popen([exe, "/c", "exit 0"] if sys.platform == "win32" else [exe],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as ex:
        code = getattr(ex, "winerror", None) or ex.errno
        # Windows: 367 = ERROR_CHILD_PROCESS_BLOCKED (Kindprozess-Sperre greift – so unter Windows 11 26H2
        # gemessen), 5 = Zugriff verweigert, 1816 = Kontingent; jeder andere Fehler gilt nicht als Nachweis.
        ok = code in (5, 367, 1816) if sys.platform == "win32" else code in (errno.EACCES, errno.EPERM)
        return ok, "Fehler %s" % code
    try:
        p.kill()
        p.wait(2)
    except Exception:
        pass
    return False, "Programmstart möglich!"


def reboot_vector_config():
    """Plattformunabhängige Nachweis-Fakten, dass ein Neustart aus dem Dienst baulich ausgeschlossen ist
    (für Tests ohne Windows prüfbar): kein Shutdown-Privileg erlaubt, Kindprozess-Sperre aktiv."""
    return {
        "allowed_privileges": sorted(ALLOWED_PRIVILEGES),
        "shutdown_privilege_allowed": bool(ALLOWED_PRIVILEGES & SHUTDOWN_PRIVILEGES),
        "child_process_blocked": PROCESS_CREATION_CHILD_PROCESS_RESTRICTED == 0x01,
        "child_policy_attr": PROC_THREAD_ATTRIBUTE_CHILD_PROCESS_POLICY == 0x0002000E,
    }


def reboot_resistance_checks(k32, adv, hprocess):              # pragma: no cover - nur Windows
    """
    Weist nach, dass der Dienst den Rechner NICHT neu starten/herunterfahren kann. Ruft KEINE
    Herunterfahren-Funktion auf – prüft nur, dass die nötigen Rechte fehlen:
      1. keines der Shutdown-Privilegien ist im Token vorhanden (kann ohne Vorhandensein auch nicht aktiviert
         werden – AdjustTokenPrivileges aktiviert nur bereits vorhandene Privilegien),
      2. der Programmstart ist gesperrt (shutdown.exe wäre ein Kindprozess) – über _probe_spawn.
    """
    out = []
    tok = HANDLE()
    if not adv.OpenProcessToken(hprocess, TOKEN_QUERY, byref(tok)):
        return [("Neustart ausgeschlossen: Token lesbar", False,
                 "OpenProcessToken: %d" % ctypes.get_last_error())]
    try:
        names = {n for _luid, n in _token_privilege_luids(adv, tok)}
    finally:
        k32.CloseHandle(tok)
    have = sorted(names & SHUTDOWN_PRIVILEGES)
    out.append(("Kein Shutdown-Privileg im Dienst-Token (kein Neustart möglich)", not have,
                "vorhanden: %s" % ", ".join(have) if have else "keines (nur %s)" % ", ".join(sorted(names))))
    ok, d = _probe_spawn()
    out.append(("shutdown.exe nicht startbar (Kindprozess-Sperre)", ok, d))
    return out


def _probe_wx():
    """
    W^X-Proben im fertigen Dienst (Linux; ab 2.1.1 vier Fälle, jeder muss vom System verweigert werden):
      1. anonymer Speicher zugleich beschreibbar und ausführbar (RWX)
      2. RW anlegen, Daten schreiben, dann mit mprotect auf R+X wechseln (der Weg um «kein W+X zugleich» herum)
      3. dasselbe mit pkey_mprotect (Systemaufruf direkt)
      4. anonymer Speicher gleich R+X anlegen
    Rückgabe: Liste [(name, ok, detail)]. Jede Probe, die selbst scheitert, gilt als NICHT bestanden.
    """
    return [(n[:200], bool(o), str(d)[:300]) for n, o, d in _wx_probes()]


def _wx_probes():
    import seccompbpf
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mmap.restype = c_void_p
    libc.mmap.argtypes = [c_void_p, c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
    libc.munmap.argtypes = [c_void_p, c_size_t]
    libc.mprotect.argtypes = [c_void_p, c_size_t, ctypes.c_int]
    libc.syscall.restype = ctypes.c_long
    failed = (None, ctypes.c_void_p(-1).value, (1 << 64) - 1)
    refused = (errno.EACCES, errno.EPERM)
    R, W, X, PRIV_ANON = 0x1, 0x2, 0x4, 0x22
    out = []

    def anon(prot):
        ctypes.set_errno(0)
        a = libc.mmap(None, 4096, prot, PRIV_ANON, -1, 0)
        return (None, ctypes.get_errno()) if a in failed else (a, 0)

    a, e = anon(R | W | X)
    out.append(("W^X: beschreibbarer UND ausführbarer Speicher verweigert", a is None and e in refused,
                "Fehler %s" % e if a is None else "angelegt!"))
    if a is not None:
        libc.munmap(a, 4096)
    for label, use_pkey in (("mprotect", False), ("pkey_mprotect", True)):
        name = "W^X: RW -> RX mit %s verweigert (nachträglich ausführbar)" % label
        a, e = anon(R | W)
        if a is None:
            out.append((name, False, "Probe nicht ausführbar (mmap RW: Fehler %s)" % e))
            continue
        try:
            ctypes.memmove(a, b"\xc3" * 16, 16)                # Daten schreiben (wie ein Angreifer)
            ctypes.set_errno(0)
            if use_pkey:
                nr = seccompbpf.syscall_nr("pkey_mprotect")
                rc = libc.syscall(ctypes.c_long(nr), c_void_p(a), c_size_t(4096), ctypes.c_long(R | X),
                                  ctypes.c_long(-1))
            else:
                rc = libc.mprotect(a, 4096, R | X)
            e = ctypes.get_errno()
            out.append((name, rc != 0 and e in refused, "Fehler %s" % e if rc != 0 else "ausführbar geworden!"))
        finally:
            libc.munmap(a, 4096)
    a, e = anon(R | X)
    out.append(("W^X: anonymer ausführbarer Speicher verweigert", a is None and e in refused,
                "Fehler %s" % e if a is None else "angelegt!"))
    if a is not None:
        libc.munmap(a, 4096)
    out.extend(_wx_bypass_probes(libc, failed))
    return out


def _wx_bypass_probes(libc, failed):
    """
    Ab 2.1.2: Umwege um W^X, die weder MDWE noch die mmap/mprotect-Regeln von seccomp abdecken:
      - /proc/self/mem beschreiben (der Kernel schreibt damit auch in nur lesbare/ausführbare Seiten)
      - ein Gerät ausführbar einblenden (/dev/zero mit PROT_EXEC = ausführbarer «anonymer» Speicher)
    Beide müssen verweigert werden (proc read-only + Landlock; Geräte-Binds noexec).
    """
    out = []
    try:
        fd = os.open("/proc/self/mem", os.O_RDWR)
    except OSError as ex:
        out.append(("W^X: /proc/self/mem nicht beschreibbar (kein Schreiben in Code-Seiten)",
                    ex.errno in (errno.EACCES, errno.EPERM, errno.EROFS), "Fehler %s" % ex.errno))
    else:
        os.close(fd)
        out.append(("W^X: /proc/self/mem nicht beschreibbar (kein Schreiben in Code-Seiten)", False,
                    "zum Schreiben geöffnet!"))
    name = "W^X: Gerät nicht ausführbar einblendbar (/dev/zero mit PROT_EXEC)"
    try:
        fd = os.open("/dev/zero", os.O_RDONLY)
    except OSError as ex:
        out.append((name, ex.errno == errno.ENOENT or ex.errno in (errno.EACCES, errno.EPERM),
                    "nicht zu öffnen (Fehler %s)" % ex.errno))
        return out
    try:
        ctypes.set_errno(0)
        a = libc.mmap(None, 4096, 0x1 | 0x4, 0x02, fd, 0)       # PROT_READ|PROT_EXEC, MAP_PRIVATE
        e = ctypes.get_errno()
        if a in failed:
            out.append((name, e in (errno.EPERM, errno.EACCES), "Fehler %s" % e))
        else:
            libc.munmap(a, 4096)
            out.append((name, False, "ausführbar eingeblendet!"))
    finally:
        os.close(fd)
    return out


def _linux_inner_checks():
    """
    Linux (ab 2.1.0): alle Massnahmen von INNEN prüfen – live, wo der Dienst es selbst sehen kann; das, was nur vor
    seccomp messbar ist (Netzgeräte, Loopback, cgroup-Grenzen vor dem cgroup-Namensraum), aus den Fakten, die
    apply_linux_self_sandbox dabei festgestellt hat (jeweils als «bei Einrichtung» bezeichnet).
    """
    f = LINUX_FACTS
    if not f.get("done"):
        return [("Linux-Sandbox eingerichtet", False, "apply_linux_self_sandbox nicht abgeschlossen")]
    import resource
    out = process_hardening_checks("self", "Dienst")
    out.append(("Schreiben in Dateien gesperrt (RLIMIT_FSIZE=0)", resource.getrlimit(resource.RLIMIT_FSIZE)[0] == 0, ""))
    out.append(("Keine Speicherabbilder (RLIMIT_CORE=0)", resource.getrlimit(resource.RLIMIT_CORE)[0] == 0, ""))
    out.append(("Adressraumgrenze (%d MB)" % LINUX_MEMORY_MB,
                resource.getrlimit(resource.RLIMIT_AS)[0] == LINUX_MEMORY_MB * 1024 * 1024, ""))
    out.append(("Offene Dateien begrenzt (%d)" % SERVICE_NOFILE,
                resource.getrlimit(resource.RLIMIT_NOFILE)[0] == SERVICE_NOFILE, ""))
    before, now = f.get("ns_before") or {}, _ns_ids("self")
    for ns in LINUX_NAMESPACES:
        out.append(("Eigener %s-Namensraum" % ns, bool(now.get(ns)) and now.get(ns) != before.get(ns),
                    "%s -> %s" % (before.get(ns), now.get(ns))))
    st = _status_fields()
    nspid = st.get("NSpid", "").split()
    out.append(("Eigener PID-Namensraum: Dienst ist dort PID 1 (keine fremden Prozesse sichtbar)",
                os.getpid() == 1 and nspid == ["1"] and now.get("pid") != before.get("pid"), st.get("NSpid", "-")))
    out.append(("Eigener Rechnername (UTS-Namensraum)", os.uname().nodename == SERVICE_HOSTNAME, os.uname().nodename))
    mounts = _mountinfo()
    root = [m for m in mounts if m[2] == "/"]
    out.append(("Eigenes Dateisystem: Wurzel ist ein tmpfs, nur lesbar (pivot_root)",
                len(root) == 1 and root[0][4] == "tmpfs" and "ro" in root[0][3].split(","),
                "%s %s" % (root[0][4], root[0][3]) if root else "keine Wurzel"))
    want = {"/", "/proc"} | {p for p, _k in f.get("binds", [])}
    have = {m[2] for m in mounts}
    out.append(("Eigenes Dateisystem: nur die vorgesehenen Einhängungen", have == want,
                "%d Einhängungen%s" % (len(have), (", unerwartet: %s" % sorted(have - want)[:3]) if have - want else "")))
    rw = [m[2] for m in mounts if "ro" not in m[3].split(",")]
    out.append(("Eigenes Dateisystem: alles nur lesbar", not rw, ", ".join(rw[:5]) or "alle ro"))
    devs = {p for p, k in f.get("binds", []) if k == "dev"}
    exe = [m[2] for m in mounts if (m[2] == "/" or m[2] in devs) and "noexec" not in m[3].split(",")]
    out.append(("Eigenes Dateisystem: Wurzel und Geräte noexec (ab 2.1.2)", not exe, ", ".join(exe[:5]) or "noexec"))
    try:
        with open(ROOT_MARKER, "rb") as fh:
            fh.read(1)
        out.append(("Landlock aktiv (Wurzel des Dienstes nicht lesbar)", False, "lesbar!"))
    except PermissionError:
        out.append(("Landlock aktiv (Wurzel des Dienstes nicht lesbar)", True,
                    "Zugriff verweigert (ABI %s)" % f.get("landlock_abi")))
    except OSError as ex:
        out.append(("Landlock aktiv (Wurzel des Dienstes nicht lesbar)", False, "unerwartet: %s" % ex.strerror))
    out += [tuple(c) for c in f.get("net", [])]
    try:
        devs = [ln.split(":")[0].strip() for ln in _read("/proc/self/net/dev").splitlines()[2:]]
    except OSError as ex:
        devs = ["? (%s)" % ex.strerror]
    out.append(("Netz-Namensraum: nur Loopback-Gerät (jetzt)", devs == ["lo"], ", ".join(devs)))
    out += [tuple(c) for c in f.get("cgroup", [])]
    if f.get("mdwe"):
        out.append(tuple(f["mdwe"])[:3])
    else:
        out.append(("W^X (MDWE) eingerichtet", False, "nicht eingerichtet"))
    out += _probe_wx()
    return out


def inner_checks(canary):
    """
    Vom Dienst VOR jeder PDF-Verarbeitung ausgeführt (bei der Begrüssung). Rückgabe [(name, ok, detail)].
    canary: Testdatei der Oberfläche im Benutzerbereich (Dienst darf sie weder lesen noch daneben schreiben).
    Eine Prüfung, die selbst scheitert, gilt als NICHT bestanden.
    """
    try:
        return _inner_checks(canary)
    except Exception as ex:
        return [("Sandbox-Prüfung ausführbar", False, type(ex).__name__)]


def _inner_checks(canary):
    out = []
    if sys.platform == "win32":                                # pragma: no cover - nur Windows
        k32, adv, _ue = _win()
        me = k32.GetCurrentProcess()
        out += token_checks(k32, adv, me)
        out += reboot_resistance_checks(k32, adv, me)    # bösartige PDF kann den PC nicht neu starten
        out += job_checks(k32, None, me)
        out += mitigation_checks(k32, me, late=True)
        # DLL-Positivliste: geprüft im Dienst NACH dem Laden der Engine (service.serve, dllguard)
    isolated = False
    if sys.platform != "win32":
        lin = _linux_inner_checks()
        out += lin
        isolated = all(o for n, o, _d in lin if n.startswith("Eigenes Dateisystem"))
    ok, d = _probe_network()
    out.append(("Netzwerk vom Betriebssystem gesperrt", ok, d))
    ok, d = _probe_file_read(canary, isolated)
    out.append(("Benutzerdatei nicht lesbar", ok, d))
    ok, d = _probe_file_write(os.path.dirname(canary), isolated)
    out.append(("Benutzerordner nicht schreibbar", ok, d))
    ok, d = _probe_file_write(app_dir())
    out.append(("Programmordner nicht schreibbar", ok, d))
    home = os.environ.get("PDFEDITOR_PROFILE", "")
    if not home or not os.path.isabs(home) or home in ("/", "\\"):
        out.append(("Benutzerprofil nicht auflistbar", False, "Profilpfad unbekannt – Prüfung nicht möglich"))
    else:
        try:
            os.listdir(home)
            out.append(("Benutzerprofil nicht auflistbar", False, "auflistbar!"))
        except PermissionError:
            out.append(("Benutzerprofil nicht auflistbar", True, "Zugriff verweigert"))
        except FileNotFoundError:
            # Linux: nur als Nachweis gültig, wenn das eigene Dateisystem bestätigt ist (sonst kein Nachweis)
            out.append(("Benutzerprofil nicht auflistbar", isolated,
                        "nicht sichtbar (eigenes Dateisystem)" if isolated else "nicht gefunden – kein Nachweis"))
        except OSError as ex:
            # «nicht gefunden» o. Ä. ist kein Nachweis einer Sperre
            out.append(("Benutzerprofil nicht auflistbar", False, "unerwartet: %s" % type(ex).__name__))
    ok, d = _probe_spawn()
    out.append(("Programmstart gesperrt", ok, d))
    return [(n[:200], bool(o), str(dd)[:500]) for n, o, dd in out]


def service_stdio():
    """(read, write) des Dienstes über die geerbten Pipe-Handles."""
    if sys.platform == "win32":                                # pragma: no cover - nur Windows
        import msvcrt
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetStdHandle.restype = HANDLE
        k32.GetStdHandle.argtypes = [DWORD]
        hin, hout = k32.GetStdHandle(DWORD(-10 & 0xFFFFFFFF)), k32.GetStdHandle(DWORD(-11 & 0xFFFFFFFF))
        if not hin or not hout or hin == HANDLE(-1).value or hout == HANDLE(-1).value:
            raise SandboxError("Keine Pipe-Verbindung zur Oberfläche")
        rfd = msvcrt.open_osfhandle(hin, os.O_RDONLY | os.O_BINARY)
        wfd = msvcrt.open_osfhandle(hout, os.O_WRONLY | os.O_BINARY)
    else:
        rfd, wfd = 0, 1

    def read(n):
        return os.read(rfd, n)

    def write(b):
        mv = memoryview(b)
        while mv:
            k = os.write(wfd, mv)
            mv = mv[k:]
    return read, write


def struct_sizes():
    """Strukturgrössen (für den Test: müssen der Windows-x64-ABI entsprechen)."""
    return {"STARTUPINFOW": sizeof(STARTUPINFOW), "STARTUPINFOEXW": sizeof(STARTUPINFOEXW),
            "PROCESS_INFORMATION": sizeof(PROCESS_INFORMATION), "SECURITY_CAPABILITIES": sizeof(SECURITY_CAPABILITIES),
            "JOBOBJECT_BASIC_LIMIT_INFORMATION": sizeof(JOBOBJECT_BASIC_LIMIT_INFORMATION),
            "JOBOBJECT_EXTENDED_LIMIT_INFORMATION": sizeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION),
            "SECURITY_ATTRIBUTES": sizeof(SECURITY_ATTRIBUTES), "LUID_AND_ATTRIBUTES": sizeof(LUID_AND_ATTRIBUTES),
            "JOBOBJECT_CPU_RATE_CONTROL_INFORMATION": sizeof(JOBOBJECT_CPU_RATE_CONTROL_INFORMATION)}
