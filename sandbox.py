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

Linux (nur Entwicklung und Tests, KEIN Nachweis für Windows): der Dienst sperrt sich selbst beim Start,
bevor er die PDF-Engine lädt: no_new_privs, eigener User- und Netzwerk-Namensraum (kein Netzwerk), Landlock
(nur Lesen in Programm-/Python-/Systembibliotheksordnern, kein Schreiben, kein Programmstart, kein TCP),
Ressourcengrenzen (Adressraum, keine Dateien schreiben, keine Core-Dumps).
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
    return [sys.executable, "-I", os.path.join(ROOT, "pdf_service.py"), SERVICE_ARG]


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
CREATE_NO_WINDOW = 0x08000000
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
            flags = EXTENDED_STARTUPINFO_PRESENT | CREATE_SUSPENDED | CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT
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
# Linux (nur Entwicklung/Tests)
# ==========================================================================
class _LinuxProc:
    def __init__(self, cmd):
        self.outer = []
        try:
            self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      close_fds=True, env=_service_env(), cwd=app_dir(), start_new_session=True)
        except OSError as ex:
            raise SandboxError("Der PDF-Dienst konnte nicht gestartet werden (%s)" % type(ex).__name__)
        self.pid = self.p.pid
        self.wfd = self.p.stdin.fileno()
        self.rfd = self.p.stdout.fileno()

    def verify_outer(self):
        """Nach der Begrüssung (Dienst hat sich bereits selbst eingeschränkt) von aussen prüfen."""
        out = []
        try:
            status = open("/proc/%d/status" % self.pid).read()
            out.append(("no_new_privs gesetzt", "NoNewPrivs:\t1" in status, ""))
        except OSError as ex:
            out.append(("no_new_privs gesetzt", False, str(ex)))
        for ns in ("net", "user"):
            try:
                mine, theirs = os.readlink("/proc/self/ns/" + ns), os.readlink("/proc/%d/ns/%s" % (self.pid, ns))
                out.append(("Eigener %s-Namensraum" % ns, mine != theirs, theirs))
            except OSError as ex:
                out.append(("Eigener %s-Namensraum" % ns, False, str(ex)))
        self.outer = out
        return out

    def alive(self):
        return self.p.poll() is None

    def kill(self):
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
    # Benutzerprofil der Oberfläche: der Dienst prüft, dass er es NICHT auflisten kann
    env["PDFEDITOR_PROFILE"] = os.path.abspath(os.path.expanduser("~"))
    env["PDFEDITOR_SERVICE"] = "1"
    return env


def start_service(cmd=None):
    """Startet den Dienst in der Sandbox (Oberflächenseite) – immer mit ALLEN Schutzmassnahmen (ab 2.0.1 gibt es
    keine Parameter mehr, um einzelne wegzulassen). Fail-closed: SandboxError."""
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
# Dienstseite: Linux selbst einschränken
# ==========================================================================
_LL_FS = {"EXECUTE": 1 << 0, "WRITE_FILE": 1 << 1, "READ_FILE": 1 << 2, "READ_DIR": 1 << 3,
          "REMOVE_DIR": 1 << 4, "REMOVE_FILE": 1 << 5, "MAKE_CHAR": 1 << 6, "MAKE_DIR": 1 << 7,
          "MAKE_REG": 1 << 8, "MAKE_SOCK": 1 << 9, "MAKE_FIFO": 1 << 10, "MAKE_BLOCK": 1 << 11,
          "MAKE_SYM": 1 << 12, "REFER": 1 << 13, "TRUNCATE": 1 << 14, "IOCTL_DEV": 1 << 15}
_LL_ABI_FS = {1: (1 << 13) - 1, 2: (1 << 14) - 1, 3: (1 << 15) - 1, 4: (1 << 15) - 1, 5: (1 << 16) - 1}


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
        if libc.prctl(38, 1, 0, 0, 0) != 0:                      # PR_SET_NO_NEW_PRIVS
            raise SandboxError("no_new_privs: %s" % os.strerror(ctypes.get_errno()))
        if libc.syscall(446, ctypes.c_int(rfd), ctypes.c_uint32(0)) != 0:
            raise SandboxError("Landlock aktivieren: %s" % os.strerror(ctypes.get_errno()))
    finally:
        os.close(rfd)
    return abi


def apply_linux_self_sandbox():
    """Im Dienst ganz am Anfang (einziger Thread, vor dem Laden der PDF-Engine) aufrufen."""
    import resource
    # 1) eigener User- und Netzwerk-Namensraum: kein Netzwerkgerät ausser lo (aus)
    try:
        os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET)
    except (OSError, AttributeError) as ex:
        raise SandboxError("Netzwerk-Namensraum nicht verfügbar (%s)" % ex)
    # 2) Landlock: nur Lesen in Programm-, Python- und Systembibliotheksordnern
    paths = {app_dir(), ROOT, sys.prefix, sys.base_prefix, sys.exec_prefix, "/usr/lib", "/usr/lib64", "/lib",
             "/usr/local/lib",          # 2.0.1: Systembibliotheken dort müssen für die DLL-Positivliste lesbar sein
             "/lib64", "/usr/share/fonts", "/usr/local/share/fonts", "/etc/ld.so.cache", "/dev/null",
             "/dev/urandom", "/proc/self"}
    paths |= {p for p in sys.path if p and os.path.isdir(p)}
    abi = _landlock(sorted(paths))
    # 3) Ressourcen
    mem = LINUX_MEMORY_MB * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return abi


# ==========================================================================
# Dienstseite: Prüfungen von innen
# ==========================================================================
def _probe_network():
    """Verbindungsversuch muss vom Betriebssystem verweigert werden (nicht nur fehlschlagen)."""
    s = _socket_mod.socket(_socket_mod.AF_INET, _socket_mod.SOCK_STREAM)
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


def _probe_file_read(path):
    try:
        with open(path, "rb") as f:
            f.read(1)
        return False, "Testdatei lesbar!"
    except PermissionError:
        return True, "Zugriff verweigert"
    except OSError as ex:
        return ex.errno in (errno.EACCES, errno.EPERM), "Fehler %s" % ex.errno


def _probe_file_write(folder):
    target = os.path.join(folder, "pdfeditor-sandbox-write-%s.tmp" % secrets.token_hex(6))
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except PermissionError:
        return True, "Zugriff verweigert"
    except OSError as ex:
        return ex.errno in (errno.EACCES, errno.EPERM, errno.EROFS), "Fehler %s" % ex.errno
    os.close(fd)
    try:
        os.remove(target)
    except OSError:
        pass
    return False, "Schreiben möglich!"


def _probe_spawn():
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
    else:
        status = open("/proc/self/status").read()
        out.append(("no_new_privs gesetzt", "NoNewPrivs:\t1" in status, ""))
        import resource
        out.append(("Schreiben in Dateien gesperrt (RLIMIT_FSIZE=0)",
                    resource.getrlimit(resource.RLIMIT_FSIZE)[0] == 0, ""))
    ok, d = _probe_network()
    out.append(("Netzwerk vom Betriebssystem gesperrt", ok, d))
    ok, d = _probe_file_read(canary)
    out.append(("Benutzerdatei nicht lesbar", ok, d))
    ok, d = _probe_file_write(os.path.dirname(canary))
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
