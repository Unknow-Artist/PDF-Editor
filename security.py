# -*- coding: utf-8 -*-
"""
Sicherheit und Datenschutz der OBERFLÄCHE des PDF Editors (ab 2.0) – ohne PDF-Engine.

Ab 2.0 verarbeitet die Oberfläche keine PDF-Daten mehr selbst. Alles, was PDFs öffnet, darstellt, prüft,
schwärzt oder schreibt, läuft im isolierten PDF-Dienst (service.py + engine.py in der Sandbox, sandbox.py).
Dieses Modul enthält nur, was die Oberfläche selbst braucht und keine fremden Daten interpretiert:
- Grenzen (gemeinsam mit dem Dienst), Fehlerklassen
- Dateien begrenzt lesen (Bytes, ohne sie zu interpretieren) und atomar schreiben (mit Prüfung vor dem Ersetzen)
- Änderungsnachweis (Fingerabdruck), Aufräumen eigener Zwischendateien nach Absturz/Stromausfall
- Netzwerksperre im Programm (zusätzlich zur Sperre des Betriebssystems für den Dienst)
- Importsperre: die Oberfläche darf die PDF-Engine nicht laden (install_gui_import_guard)
- Qt-Umgebung härten, verschlüsselte Ablage der Unterschrift (Windows DPAPI)
"""
import errno
import hashlib
import os
import re
import sys
import tempfile
import time

# --------------------------------------------------------------------------
# Grenzen (bewusst grosszügig für normale Dokumente, schützen vor Missbrauch)
# --------------------------------------------------------------------------
# ab 2.0.1 zentral in limits.py (eine Quelle für Oberfläche, Dienst und Protokoll); hier nur weitergereicht
from limits import (MAX_FILE_BYTES, MAX_PAGES, MAX_OBJECTS, MAX_RENDER_PIXELS, MAX_IMAGE_BYTES,  # noqa: E402,F401
                    MAX_IMAGE_PIXELS, MAX_FONT_BYTES, UNDO_BUDGET_BYTES, MAX_EMBEDDED_FILES, MAX_EMBEDDED_BYTES,
                    MAX_ANNOTS_PER_PAGE, MAX_ANNOTS_TOTAL, MAX_WIDGETS, MAX_TOC, MAX_FIELD_VALUE)
TEMP_PREFIX = ".~pdfeditor-"
STALE_TEMP_SECONDS = 15 * 60              # ältere eigene Zwischendateien gelten als Reste
_READ_CHUNK = 1 << 20


class SecurityError(Exception):
    """Fehler mit verständlicher Meldung für den Benutzer."""


class RedactionError(SecurityError):
    """Die Schwärzung konnte nicht vollständig durchgeführt oder nicht bestätigt werden."""


def fmt_mb(n):
    return "%.0f MB" % (n / 1024 / 1024)


# --------------------------------------------------------------------------
# Importsperre: keine PDF-Engine in der Oberfläche
# --------------------------------------------------------------------------
ENGINE_MODULES = ("pymupdf", "fitz", "mupdf", "_mupdf", "_extra", "engine", "service", "boxes", "textengine",
                  "formula")


class _EngineImportBlocker:
    """Meta-Path-Finder: verhindert, dass die Oberfläche die PDF-Engine (oder Module, die sie laden) importiert."""

    def find_spec(self, name, path=None, target=None):
        root = name.split(".")[0]
        if root in ENGINE_MODULES:
            raise ImportError("Die Oberfläche darf die PDF-Engine nicht laden (%s). PDF-Verarbeitung nur im "
                              "isolierten PDF-Dienst." % name)
        return None

    find_module = None


def install_gui_import_guard():
    """In der Oberfläche vor allem anderen aufrufen. Prüft auch, dass noch nichts geladen ist."""
    loaded = sorted(m for m in sys.modules if m.split(".")[0] in ENGINE_MODULES)
    if loaded:
        raise SecurityError("PDF-Engine bereits in der Oberfläche geladen: %s" % ", ".join(loaded))
    if not any(isinstance(f, _EngineImportBlocker) for f in sys.meta_path):
        sys.meta_path.insert(0, _EngineImportBlocker())


def engine_loaded():
    return sorted(m for m in sys.modules if m.split(".")[0] in ENGINE_MODULES)


# --------------------------------------------------------------------------
# Dateien lesen (begrenzt, ohne Interpretation)
# --------------------------------------------------------------------------
def read_file_bounded(path, max_bytes, what="Die Datei"):
    """Liest höchstens max_bytes (+1 zur Erkennung) – blockweise, mit Grössenprüfung vorher und nachher."""
    try:
        size = os.path.getsize(path)
    except OSError as ex:
        raise SecurityError("%s ist nicht lesbar: %s" % (what, ex.strerror or type(ex).__name__))
    if size == 0:
        raise SecurityError("%s ist leer." % what)
    if size > max_bytes:
        raise SecurityError("%s ist zu gross (%s). Erlaubt sind höchstens %s." % (what, fmt_mb(size), fmt_mb(max_bytes)))
    out = bytearray()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(min(_READ_CHUNK * 8, max_bytes + 1 - len(out)))
            if not chunk:
                break
            out += chunk
            if len(out) > max_bytes:
                raise SecurityError("%s ist zu gross." % what)
    return bytes(out)


def read_pdf_bytes(path, max_bytes=None):
    """PDF-Datei als Bytes (Grösse + PDF-Kennung geprüft, NICHT interpretiert – das macht der Dienst)."""
    max_bytes = MAX_FILE_BYTES if max_bytes is None else max_bytes
    data = read_file_bounded(path, max_bytes)
    if b"%PDF-" not in data[:1024]:
        raise SecurityError("Die Datei ist keine PDF (PDF-Kennung fehlt).")
    return data


# --------------------------------------------------------------------------
# Speichern (die PDF-Bytes erzeugt und prüft der Dienst; hier nur das sichere Schreiben)
# --------------------------------------------------------------------------
def file_fingerprint(path, data=None):
    """
    Änderungsnachweis einer Datei: (Grösse, Änderungszeit, SHA-256 des Inhalts). Der Inhalts-Hash erkennt
    auch Änderungen, bei denen ein anderes Programm Grösse und Änderungszeit beibehält. data = bereits
    gelesener Inhalt (spart ein zweites Lesen beim Öffnen). None, wenn die Datei nicht lesbar ist.
    """
    import hashlib
    try:
        st = os.stat(path)
        h = hashlib.sha256()
        if data is not None:
            h.update(data)
        else:
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
        return (st.st_size, st.st_mtime_ns, h.hexdigest())
    except OSError:
        return None


def fingerprint_changed(old, path):
    """True, wenn sich die Datei seit `old` geändert hat (oder nicht mehr lesbar ist)."""
    if not old:
        return False
    now = file_fingerprint(path)
    if now is None:
        return True
    return now[0] != old[0] or now[2] != old[-1]


def cleanup_stale_temp(folder, max_age=STALE_TEMP_SECONDS):
    """
    Entfernt eigene Zwischendateien (.~pdfeditor-*.tmp), die nach einem Absturz/Stromausfall im Ordner
    liegen geblieben sind. Nur Dateien mit genau diesem Muster und älter als max_age – nie andere Dateien.
    Zusätzliche Schutzregeln, damit nie eine fremde Datei gelöscht wird: genauer Namensaufbau von
    tempfile.mkstemp, reguläre Datei (keine Verknüpfung), unter POSIX dem eigenen Benutzer gehörend und
    Inhalt leer oder mit PDF-Kennung beginnend.
    """
    n = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    now = time.time()
    pat = re.compile(r"^" + re.escape(TEMP_PREFIX) + r"[A-Za-z0-9_]{8}\.tmp$")
    dpat = re.compile(r"^" + re.escape(TEMP_PREFIX) + r"[A-Za-z0-9_]{8}\.d$")      # ab 2.0.2 (POSIX)
    for fn in names:
        if dpat.match(fn):
            n += _cleanup_private_dir(os.path.join(folder, fn), now, max_age)
            continue
        if not pat.match(fn):
            continue
        p = os.path.join(folder, fn)
        try:
            st = os.lstat(p)
            import stat as _stat
            if not _stat.S_ISREG(st.st_mode) or now - st.st_mtime <= max_age:
                continue
            if hasattr(os, "getuid") and st.st_uid != os.getuid():
                continue
            with open(p, "rb") as f:
                head = f.read(8)
            if head and not head.startswith(b"%PDF-"):
                continue
            os.remove(p)
            n += 1
        except OSError:
            pass
    return n

def _cleanup_private_dir(d, now, max_age):
    """Rest eines privaten Zwischenordners (POSIX, ab 2.0.2): nur eigener, echter Ordner (keine Verknüpfung),
    älter als max_age, mit höchstens der Datei «daten.tmp» (leer oder mit PDF-Kennung). Sonst: nichts tun."""
    import stat as _stat
    try:
        st = os.lstat(d)
        if not _stat.S_ISDIR(st.st_mode) or now - st.st_mtime <= max_age:
            return 0
        if hasattr(os, "getuid") and st.st_uid != os.getuid():
            return 0
        inner = os.listdir(d)
        if any(x != "daten.tmp" for x in inner):
            return 0
        if inner:
            p = os.path.join(d, "daten.tmp")
            sf = os.lstat(p)
            if not _stat.S_ISREG(sf.st_mode):
                return 0
            with open(p, "rb") as f:
                head = f.read(8)
            if head and not head.startswith(b"%PDF-"):
                return 0
            os.remove(p)
        os.rmdir(d)
        return 1
    except OSError:
        return 0


def _write_all_fd(fd, data):
    mv = memoryview(data)
    while mv:
        n = os.write(fd, mv[:_READ_CHUNK * 8])
        if n <= 0:
            raise OSError("Schreiben fehlgeschlagen")
        mv = mv[n:]


def _read_back_fd(fd, size):
    """Liest die soeben geschriebene Datei über DENSELBEN Handle zurück (nicht über den Namen)."""
    os.lseek(fd, 0, os.SEEK_SET)
    out = bytearray()
    while len(out) <= size:
        chunk = os.read(fd, min(_READ_CHUNK * 8, size + 1 - len(out)))
        if not chunk:
            break
        out += chunk
    if len(out) != size:
        raise SecurityError("Die Zwischendatei hat eine unerwartete Grösse.")
    return bytes(out)


def _recheck_fd(fd, size, want):
    """Vor dem Ersetzen: Inhalt über den Handle erneut mit dem geprüften SHA-256 vergleichen."""
    if hashlib.sha256(_read_back_fd(fd, size)).hexdigest() != want:
        raise SecurityError("Die Zwischendatei wurde während der Prüfung verändert – Speichern abgebrochen. Die "
                            "vorhandene Datei wurde nicht verändert.")


def _temp_name():
    """Name wie tempfile.mkstemp (8 Zeichen [a-z0-9_]) – damit cleanup_stale_temp Reste wiedererkennt."""
    import secrets
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789_"
    return TEMP_PREFIX + "".join(secrets.choice(alphabet) for _ in range(8)) + ".tmp"


def atomic_write(path, data, verify=None):
    """
    Schreibt sicher (ab 2.0.2 gegen Austausch der Zwischendatei GESCHÜTZT, nicht nur erkannt – Befund F18/O12):
    1. neue Zwischendatei im Zielordner, exklusiv angelegt, zufälliger Name;
       Windows: geöffnet OHNE Schreib- und Löschfreigabe für andere Prozesse (niemand kann sie verändern,
       umbenennen, löschen oder ersetzen, solange der Handle offen ist);
       POSIX: in einem eigenen Unterordner mit Rechten 0700 (andere Benutzer können den Eintrag nicht tauschen),
    2. Daten schreiben und auf die Festplatte bringen (fsync / FlushFileBuffers),
    3. Rücklesen über DENSELBEN Handle, SHA-256-Vergleich mit den erzeugten Daten,
    4. optional verify(zurückgelesene_bytes) – unabhängige Prüfung in einem frischen PDF-Dienst
       (wirft SecurityError/RedactionError -> Abbruch),
    5. erst dann atomar ersetzen – Windows: Umbenennen ÜBER DEN OFFENEN HANDLE (SetFileInformationByHandle,
       FileRenameInfo), es wird also genau die geprüfte Datei zum Ziel; POSIX: rename, vorher Datei-ID geprüft,
    6. Nachweis: Windows: Endpfad des Handles = Ziel; POSIX: Datei-ID des Ziels = geprüfte Datei; zusätzlich
       SHA-256 des Inhalts über den Handle.
    Bei jedem Fehler VOR Schritt 5 bleibt die Originaldatei unverändert und die Zwischendatei wird entfernt.
    """
    folder = os.path.dirname(os.path.abspath(path))
    want = hashlib.sha256(data).hexdigest()
    if sys.platform == "win32":                                    # pragma: no cover - nur Windows
        return _atomic_write_windows(os.path.abspath(path), folder, data, want, verify)
    return _atomic_write_posix(os.path.abspath(path), folder, data, want, verify)


def _posix_commit(tmp, path):
    """Ersetzen (POSIX): atomares rename. Eigene Funktion, damit Tests eine Verweigerung nachbilden können."""
    os.replace(tmp, path)


def _posix_require_writable(path):
    """
    ab 2.1.2: vorhandene, für den Benutzer schreibgeschützte Zieldatei nicht ersetzen (wie Windows). rename braucht nur
    Schreibrecht auf den ORDNER und überging deshalb den Schreibschutz der Datei. Symlinks sind ausgenommen: Ersetzt
    wird der Eintrag selbst, die Datei dahinter bleibt unberührt.
    """
    import errno
    if os.path.lexists(path) and not os.path.islink(path) and not os.access(path, os.W_OK):
        raise PermissionError(errno.EACCES, "Zieldatei schreibgeschützt")


def _atomic_write_posix(path, folder, data, want, verify):
    import stat as _stat
    _posix_require_writable(path)                                 # vor jeder Zwischendatei
    priv = tempfile.mkdtemp(prefix=TEMP_PREFIX, suffix=".d", dir=folder)     # 0700
    tmp = os.path.join(priv, "daten.tmp")
    fd = -1
    try:
        fd = os.open(tmp, os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                     | getattr(os, "O_CLOEXEC", 0), 0o600)
        _write_all_fd(fd, data)
        os.fsync(fd)
        back = _read_back_fd(fd, len(data))
        if hashlib.sha256(back).hexdigest() != want:
            raise SecurityError("Die geschriebene Datei weicht von den erzeugten Daten ab.")
        if verify is not None:
            verify(back)
        del back
        _recheck_fd(fd, len(data), want)              # während der Prüfung im Dienst unverändert geblieben?
        st_fd = os.fstat(fd)
        st_tmp = os.lstat(tmp)
        if not _stat.S_ISREG(st_tmp.st_mode) or (st_tmp.st_dev, st_tmp.st_ino) != (st_fd.st_dev, st_fd.st_ino):
            raise SecurityError("Die Zwischendatei wurde vor dem Ersetzen ausgetauscht – Speichern abgebrochen. "
                                "Die vorhandene Datei wurde nicht verändert.")
        _posix_require_writable(path)                             # Schreibschutz während des Speicherns gesetzt?
        _posix_commit(tmp, path)
        st_dst = os.lstat(path)
        if (st_dst.st_dev, st_dst.st_ino) != (st_fd.st_dev, st_fd.st_ino) \
                or hashlib.sha256(_read_back_fd(fd, len(data))).hexdigest() != want:
            raise SecurityError("Die gespeicherte Datei wurde während des Speicherns von aussen verändert. Sie "
                                "entspricht NICHT der geprüften Fassung – bitte erneut speichern.")
        try:                                                      # Ordnereintrag dauerhaft schreiben
            dfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except (OSError, AttributeError):
            pass
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            if os.path.lexists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        try:
            os.rmdir(priv)
        except OSError:
            pass


# Windows-Konstanten für das Schreiben über einen exklusiven Handle (ab 2.0.2)
_GENERIC_READ, _GENERIC_WRITE, _DELETE = 0x80000000, 0x40000000, 0x00010000
_FILE_SHARE_READ, _CREATE_NEW = 0x1, 1
_FILE_ATTRIBUTE_NORMAL, _FILE_FLAG_OPEN_REPARSE_POINT = 0x80, 0x00200000
_FileRenameInfo, _FileDispositionInfo = 3, 4
_ERROR_SHARING_VIOLATION, _ERROR_ACCESS_DENIED = 32, 5


def rename_info_buffer(target):
    """
    FILE_RENAME_INFO für SetFileInformationByHandle (x64-Layout, auch unter Linux für den Test berechenbar):
      BOOLEAN ReplaceIfExists (Offset 0, auf 8 ausgerichtet) · HANDLE RootDirectory (8) ·
      DWORD FileNameLength in Bytes (16) · WCHAR FileName[] (20, mit abschliessender 0).
    Rückgabe (bytes, grösse). target: absoluter Pfad (lange Pfade mit \\\\?\\-Präfix).
    """
    import struct
    name = target.encode("utf-16-le")
    head = struct.pack("<B7xQI", 1, 0, len(name))
    buf = head + name + b"\x00\x00"
    size = max(len(buf), 24)
    return buf + b"\x00" * (size - len(buf)), size


def verbatim_path(p):
    """Absoluter Windows-Pfad in der wörtlichen Form «\\\\?\\C:\\…» bzw. «\\\\?\\UNC\\server\\…» (keine erneute
    Auswertung, keine Längengrenze; so erwartet auch FILE_RENAME_INFO einen vollständigen Pfad)."""
    if p.startswith("\\\\?\\"):
        return p
    if p.startswith("\\\\"):
        return "\\\\?\\UNC\\" + p[2:]
    return "\\\\?\\" + p


def _windows_commit(k32, h, path):                             # pragma: no cover - nur Windows
    """Ersetzen (Windows): Umbenennen ÜBER DEN OFFENEN HANDLE der geprüften Zwischendatei (FileRenameInfo,
    ReplaceIfExists). Kurze Wiederholung, falls z. B. ein Virenscanner das Ziel gerade liest. Verweigert ->
    PermissionError (Original unverändert). Eigene Funktion, damit Tests eine Verweigerung nachbilden können."""
    import ctypes
    import time as _time
    buf, size = rename_info_buffer(verbatim_path(path))
    cbuf = ctypes.create_string_buffer(buf, size)
    for attempt in range(5):
        if k32.SetFileInformationByHandle(h, _FileRenameInfo, cbuf, size):
            return
        err = ctypes.get_last_error()
        if err not in (_ERROR_SHARING_VIOLATION, _ERROR_ACCESS_DENIED) or attempt == 4:
            if err in (_ERROR_SHARING_VIOLATION, _ERROR_ACCESS_DENIED):
                raise PermissionError(13, "Zieldatei gesperrt oder schreibgeschützt (Windows-Fehler %d)" % err)
            raise SecurityError("Die Zieldatei kann nicht ersetzt werden (Windows-Fehler %d). Die vorhandene Datei "
                                "wurde nicht verändert." % err)
        _time.sleep(0.2)


def _atomic_write_windows(path, folder, data, want, verify):    # pragma: no cover - nur Windows
    import ctypes
    import msvcrt
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.SetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.SetFileInformationByHandle.restype = wintypes.BOOL
    k32.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    k32.GetFinalPathNameByHandleW.restype = wintypes.DWORD
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    invalid = ctypes.c_void_p(-1).value
    # erwarteter Endpfad VOR dem Anlegen bestimmen (Ordner aufgelöst; das Ziel selbst wird nicht geöffnet)
    expected = os.path.join(os.path.realpath(folder), os.path.basename(path))
    h = None
    tmp = None
    for _ in range(20):                                         # zufälliger Name; CREATE_NEW = exklusiv
        tmp = os.path.join(folder, _temp_name())
        h = k32.CreateFileW(verbatim_path(tmp), _GENERIC_READ | _GENERIC_WRITE | _DELETE, _FILE_SHARE_READ, None,
                            _CREATE_NEW, _FILE_ATTRIBUTE_NORMAL | _FILE_FLAG_OPEN_REPARSE_POINT, None)
        if h not in (None, invalid):
            break
        err = ctypes.get_last_error()
        if err == _ERROR_ACCESS_DENIED:                         # keine Schreibrechte im Zielordner
            raise PermissionError(13, "Zugriff verweigert (Zielordner)")
        if err != 80:                                           # ERROR_FILE_EXISTS -> neuer Name
            raise SecurityError("Die Zwischendatei kann im Zielordner nicht angelegt werden (Windows-Fehler %d)."
                                % err)
    else:
        raise SecurityError("Die Zwischendatei kann im Zielordner nicht angelegt werden.")
    fd = msvcrt.open_osfhandle(h, os.O_RDWR | os.O_BINARY)     # fd besitzt ab hier den Handle
    renamed = False
    try:
        _write_all_fd(fd, data)
        os.fsync(fd)                                            # FlushFileBuffers
        back = _read_back_fd(fd, len(data))
        if hashlib.sha256(back).hexdigest() != want:
            raise SecurityError("Die geschriebene Datei weicht von den erzeugten Daten ab.")
        if verify is not None:
            verify(back)
        del back
        _recheck_fd(fd, len(data), want)
        _windows_commit(k32, h, path)
        renamed = True
        # Nachweis: Der (weiterhin exklusiv gehaltene) Handle zeigt jetzt auf das Ziel, Inhalt unverändert
        out = ctypes.create_unicode_buffer(32768)
        n = k32.GetFinalPathNameByHandleW(h, out, 32768, 0)
        final = out.value[:n]
        if final.startswith("\\\\?\\UNC\\"):
            final = "\\\\" + final[8:]
        elif final.startswith("\\\\?\\"):
            final = final[4:]
        same = bool(n) and os.path.normcase(os.path.normpath(final)) == os.path.normcase(
            os.path.normpath(expected))
        if not same or hashlib.sha256(_read_back_fd(fd, len(data))).hexdigest() != want:
            raise SecurityError("Die gespeicherte Datei konnte nach dem Ersetzen nicht bestätigt werden. Bitte "
                                "erneut speichern und die Datei prüfen.")
    except BaseException:
        if not renamed:                                         # nur die EIGENE Zwischendatei löschen (Handle)
            one = ctypes.c_ubyte(1)
            k32.SetFileInformationByHandle(h, _FileDispositionInfo, ctypes.byref(one), 1)
        raise
    finally:
        os.close(fd)                                            # schliesst den Handle


# --------------------------------------------------------------------------
# Netzwerk
# --------------------------------------------------------------------------
NET_BLOCK_MSG = "Netzwerkzugriff ist im PDF Editor deaktiviert."
_NET_EVENTS = {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr",
               "socket.sendto", "socket.sendmsg", "socket.bind", "urllib.Request", "http.client.connect",
               "ftplib.connect", "smtplib.connect", "imaplib.open", "poplib.connect", "nntplib.connect",
               "telnetlib.Telnet.open", "webbrowser.open"}
_NET_LIBS = ("ws2_32", "wininet", "winhttp", "wsock32", "urlmon")
_audit_installed = False


def _audit_hook(event, args):
    if event in _NET_EVENTS:
        if event in ("socket.bind", "socket.connect"):    # lokale Unix-Sockets nicht betroffen
            try:
                import socket as _s
                if args[0].family not in (_s.AF_INET, getattr(_s, "AF_INET6", -1)):
                    return
            except Exception:
                pass
        raise OSError(NET_BLOCK_MSG)
    if event == "ctypes.dlopen" and args and any(lib in str(args[0]).lower() for lib in _NET_LIBS):
        raise OSError(NET_BLOCK_MSG)


# Umgebungsvariablen, mit denen Qt fremde Plugin-Ordner durchsucht oder Plugin-Metadaten zusätzlich in JSON
# umwandelt (Diagnose). Beispiel: Mit Qt 6.12.0 und QT_DEBUG_PLUGINS=1 bringt eine präparierte Datei in einem
# Plugin-Ordner das Programm zum Absturz (CVE-2026-105924, ohne dass das Programm CBOR-/JSON-Klassen von Qt aufruft;
# Test qt_test). Im fertigen Programm haben diese Variablen keinen Nutzen und werden vor dem Start von Qt entfernt.
QT_RISKY_ENV = ("QT_DEBUG_PLUGINS", "QT_LOGGING_RULES", "QT_QPA_PLATFORM_PLUGIN_PATH", "QT_QPA_PLATFORMTHEME",
                "QT_STYLE_OVERRIDE", "QT_LOGGING_CONF")


def harden_qt_environment(frozen=None, env=None):
    """Entfernt QT_RISKY_ENV im fertigen Programm (vor QApplication aufrufen). QT_PLUGIN_PATH setzt PyInstaller
    beim Start fest auf den Plugin-Ordner des Programms. Gibt die entfernten Namen zurück."""
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    env = os.environ if env is None else env
    if not frozen:
        return []
    removed = [k for k in QT_RISKY_ENV if k in env]
    for k in removed:
        env.pop(k, None)
    return removed


# ab 2.1.0 (Linux-Paket): Pfadlisten, über die Qt Plugins/QML lädt. Die Desktop-Sitzung (z. B. KDE auf NixOS:
# /run/current-system/sw/lib/qt-6/plugins) setzt sie; Einträge ausserhalb der geprüften Closure werden entfernt.
QT_PATH_ENV = ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QML_IMPORT_PATH", "NIXPKGS_QT6_QML_IMPORT_PATH")


def restrict_qt_paths(trusted_dirs, env=None):
    """
    Linux-Paket (Nix): In QT_PATH_ENV bleiben nur Einträge, deren Endpfad in einem vertrauenswürdigen Ordner liegt
    (Programm-Closure laut linux-pfade.json). Fremde Plugins (Theme-, Stil-, Eingabe-Plugins der Sitzung) würden
    sonst in die Oberfläche geladen und von der Positivliste zu Recht abgelehnt. Folge: Qt nutzt den eigenen Stil
    (Fusion) statt des Desktop-Themes. Rückgabe: entfernte Einträge.
    """
    env = os.environ if env is None else env
    roots = [os.path.realpath(d).rstrip("/") for d in trusted_dirs if d]
    removed = []
    for key in QT_PATH_ENV:
        if key not in env:
            continue
        keep = []
        for p in env[key].split(os.pathsep):
            if not p:
                continue
            r = os.path.realpath(p)
            if any(r == d or r.startswith(d + "/") for d in roots):
                keep.append(p)
            else:
                removed.append(p)
        if keep:
            env[key] = os.pathsep.join(keep)
        else:
            env.pop(key, None)
    return removed


def block_network():
    """
    Anwendungsschutz gegen Netzwerkzugriffe (2 Ebenen):
    1. Python-Socket-Funktionen werden ersetzt.
    2. Ein Python-Audit-Hook blockiert Socket-, DNS-, HTTP-, FTP-, Mail- und Browser-Ereignisse – auch
       auf der C-Ebene des socket-Moduls – sowie das Laden der Windows-Netzwerk-DLLs über ctypes.
       Audit-Hooks lassen sich nicht wieder entfernen.
    WICHTIG: Das ist ein Schutz innerhalb des Programms, keine Betriebssystem-Sperre. Native
    Bibliotheken könnten Windows-Netzwerkfunktionen direkt aufrufen. Eine echte Sperre bietet nur
    eine Windows-Firewall-Regel (siehe DOKUMENTATION, Abschnitt 3.10).
    Rückgabe: Liste der NICHT gesperrten Wege (leer = Sperre wirkt).
    """
    global _audit_installed
    import socket

    def _blocked(*_a, **_k):
        raise OSError(NET_BLOCK_MSG)

    socket.socket.connect = _blocked
    socket.socket.connect_ex = _blocked
    socket.socket.sendto = _blocked
    if hasattr(socket.socket, "sendmsg"):
        socket.socket.sendmsg = _blocked
    socket.create_connection = _blocked
    socket.getaddrinfo = _blocked
    socket.gethostbyname = _blocked
    socket.gethostbyname_ex = _blocked
    socket.gethostbyaddr = _blocked
    if not _audit_installed:
        sys.addaudithook(_audit_hook)
        _audit_installed = True
    return verify_network_block()


def verify_network_block():
    """
    Prüft, ob die Netzwerksperre wirkt (ohne echten Verkehr: Ziel 127.0.0.1, Port 9).
    Rückgabe: Liste der Wege, die NICHT gesperrt sind (leer = Sperre wirkt).
    """
    import socket
    import _socket
    failures = []

    class _OsDenied(Exception):
        """ab 2.1.0 (Linux-Dienst): das Betriebssystem (seccomp) verweigert schon das ANLEGEN eines Sockets."""

    def _new_socket(mod):
        try:
            return mod.socket(mod.AF_INET, mod.SOCK_STREAM)
        except OSError as ex:
            if sys.platform != "win32" and ex.errno in (errno.EACCES, errno.EPERM):   # Windows: Verhalten wie bisher
                raise _OsDenied()
            raise

    def _program_layer_installed():
        return getattr(socket.socket.connect, "__name__", "") == "_blocked" and _audit_installed

    def expect_block(label, fn):
        try:
            fn()
        except _OsDenied:
            # Kein Socket anlegbar -> keine Verbindung möglich (strenger als die Programmsperre). Die Programmebene
            # muss trotzdem nachweislich installiert sein (ersetzte Funktionen + Audit-Hook), sonst Fehler.
            if not _program_layer_installed():
                failures.append("%s (Programmsperre nicht installiert)" % label)
            return
        except OSError as ex:
            if NET_BLOCK_MSG in str(ex):
                return
            failures.append("%s (anderer Fehler: %s)" % (label, type(ex).__name__))
            return
        except Exception as ex:
            failures.append("%s (%s)" % (label, type(ex).__name__))
            return
        failures.append(label)

    def raw_connect():
        s = _new_socket(_socket)
        try:
            s.settimeout(0.2)
            s.connect(("127.0.0.1", 9))
        finally:
            s.close()

    def py_connect():
        s = _new_socket(socket)
        try:
            s.settimeout(0.2)
            s.connect(("127.0.0.1", 9))
        finally:
            s.close()
    expect_block("socket.create_connection", lambda: socket.create_connection(("127.0.0.1", 9), 0.2))
    expect_block("socket.connect", py_connect)
    expect_block("_socket.connect (C-Ebene)", raw_connect)
    expect_block("DNS (getaddrinfo)", lambda: _socket.getaddrinfo("localhost", 80))
    return failures



def is_network_path(path):
    p = (path or "").replace("/", "\\")
    return p.startswith("\\\\")



# Optionen von «Dokument bereinigen» (Dialog in der Oberfläche, Ausführung im Dienst)
SANITIZE_DEFAULTS = dict(metadata=True, javascript=True, embedded=True, thumbnails=True,
                         links=False, hidden_text=False)

# --------------------------------------------------------------------------
# Lokale Daten
# --------------------------------------------------------------------------
def app_data_dir(create=False):
    from PySide6.QtCore import QStandardPaths
    d = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    if create and d:
        os.makedirs(d, exist_ok=True)
    return d


_MAGIC = b"PDFE-DPAPI1"


def protect_bytes(data):
    """Verschlüsselt Daten für den aktuellen Windows-Benutzer (DPAPI). None, wenn nicht möglich."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), "PDF Editor", None, None, None,
                                                  0x1, ctypes.byref(out)):
        return None
    try:
        return _MAGIC + ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def unprotect_bytes(blob):
    if sys.platform != "win32" or not blob.startswith(_MAGIC):
        return None
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    raw = blob[len(_MAGIC):]
    buf = ctypes.create_string_buffer(raw, len(raw))
    src = BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None,
                                                    0x1, ctypes.byref(out)):
        return None
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


# --------------------------------------------------------------------------
# Linux (ab 2.1.0): Unterschrift im Schlüsselbund (Secret Service: KWallet, GNOME-Schlüsselbund, KeePassXC …)
# --------------------------------------------------------------------------
# Über das Systemprogramm «secret-tool» (libsecret) – NICHT über eine Python-Bibliothek: Die Oberfläche sperrt im
# eigenen Prozess Netzwerkzugriffe, und D-Bus-Bibliotheken bräuchten Sockets im Oberflächenprozess. secret-tool läuft
# als eigener, kurzlebiger Prozess mit minimaler Umgebung und muss root-eigen und schreibgeschützt liegen
# (wie die Systembibliotheken). Ohne Schlüsselbund wird – wie bisher – nichts gespeichert.
SECRET_ATTRS = ["application", "pdf-editor", "item", "unterschrift"]
SECRET_LABEL = "PDF Editor – gespeicherte Unterschrift"
SECRET_MAX_PNG = 2 * 1024 * 1024          # Schlüsselbunde sind für kleine Geheimnisse gedacht
SECRET_TIMEOUT = 120                       # Sekunden (der Schlüsselbund fragt evtl. nach seinem Passwort)
_SECRET_ENV_KEEP = ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "HOME", "LANG", "LC_ALL", "DISPLAY",
                    "WAYLAND_DISPLAY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE")


def secret_tool_path():
    """Vertrauenswürdiges secret-tool (Endpfad) oder None (nicht Linux, nicht installiert, nicht root-eigen)."""
    if not sys.platform.startswith("linux"):
        return None
    import shutil
    exe = shutil.which("secret-tool")
    if not exe:
        return None
    real = os.path.realpath(exe)
    try:
        import linuxpaths
        if linuxpaths.trust_problem(real) is not None:
            return None
    except Exception:
        return None
    return real


def _secret_run(args, data=None):
    """secret-tool ausführen. Rückgabe (rc, stdout) oder None, wenn nicht verfügbar/Fehler."""
    exe = secret_tool_path()
    if exe is None:
        return None
    import subprocess
    env = {k: os.environ[k] for k in _SECRET_ENV_KEEP if k in os.environ}
    env["PATH"] = "/nonexistent"                       # secret-tool startet keine weiteren Programme
    try:
        if data is None:
            r = subprocess.run([exe] + args, stdin=subprocess.DEVNULL, capture_output=True, env=env,
                               timeout=SECRET_TIMEOUT, close_fds=True, cwd="/")
        else:
            r = subprocess.run([exe] + args, input=data, capture_output=True, env=env,
                               timeout=SECRET_TIMEOUT, close_fds=True, cwd="/")
    except (OSError, subprocess.SubprocessError):
        return None
    return r.returncode, r.stdout


def _secret_load():
    import base64
    r = _secret_run(["lookup"] + SECRET_ATTRS)
    if not r or r[0] != 0 or not r[1]:
        return None
    raw = r[1].strip()
    if len(raw) > (SECRET_MAX_PNG * 4) // 3 + 16:
        return None
    try:
        png = base64.b64decode(raw, validate=True)
    except ValueError:
        return None
    return png if png.startswith(b"\x89PNG\r\n\x1a\n") else None


def _secret_save(png):
    import base64
    if not png or len(png) > SECRET_MAX_PNG or not png.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    r = _secret_run(["store", "--label=" + SECRET_LABEL] + SECRET_ATTRS, base64.b64encode(png))
    if not r or r[0] != 0:
        return False
    return _secret_load() == png                       # nur «gespeichert», wenn wieder lesbar


def _secret_delete():
    r = _secret_run(["clear"] + SECRET_ATTRS)
    return bool(r) and r[0] == 0


def signature_storage():
    """Wo eine Unterschrift gespeichert würde: «windows-dpapi», «linux-secret-service» oder None (keine Ablage)."""
    if sys.platform == "win32":
        return "windows-dpapi"
    if secret_tool_path() is not None:
        return "linux-secret-service"
    return None


def has_saved_signature():
    if sys.platform.startswith("linux"):
        return _secret_load() is not None or os.path.isfile(legacy_signature_path())
    return os.path.isfile(signature_path()) or os.path.isfile(legacy_signature_path())


def signature_path():
    return os.path.join(app_data_dir(), "unterschrift.dat")


def legacy_signature_path():
    return os.path.join(app_data_dir(), "unterschrift.png")


def load_signature():
    """Gespeicherte Unterschrift (entschlüsselt) oder None. Alte, unverschlüsselte Datei wird migriert."""
    legacy = legacy_signature_path()
    if os.path.isfile(legacy):
        try:
            data = read_file_bounded(legacy, MAX_IMAGE_BYTES, "Die Unterschrift")
            if save_signature(data):
                os.remove(legacy)
        except (OSError, SecurityError):
            pass
    if sys.platform.startswith("linux"):              # ab 2.1.0: Schlüsselbund
        return _secret_load()
    p = signature_path()
    if not os.path.isfile(p):
        return None
    try:
        return unprotect_bytes(read_file_bounded(p, MAX_IMAGE_BYTES + 4096, "Die Unterschrift"))
    except (OSError, SecurityError):
        return None


def save_signature(png):
    """Speichert die Unterschrift verschlüsselt. False, wenn keine Verschlüsselung verfügbar ist."""
    if sys.platform.startswith("linux"):              # ab 2.1.0: Schlüsselbund (Secret Service)
        return _secret_save(png)
    blob = protect_bytes(png)
    if blob is None:
        return False
    folder = app_data_dir(create=True)
    # ab 2.0.1: Zwischendatei mit zufälligem Namen, exklusiv angelegt (kein vorhersagbarer Name, keine
    # Verknüpfung wird überschrieben); nur der verschlüsselte Inhalt wird geschrieben
    fd, tmp = tempfile.mkstemp(prefix=".unterschrift-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, signature_path())
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return True


def delete_signature():
    removed = False
    if sys.platform.startswith("linux") and secret_tool_path() is not None:
        removed = _secret_delete()
    for p in (signature_path(), legacy_signature_path()):
        if os.path.isfile(p):
            os.remove(p)
            removed = True
    return removed


def delete_app_data_files():
    """Alle Dateien im Programmdaten-Ordner löschen (Unterschrift, Häkchen-Grafiken)."""
    d = app_data_dir()
    n = 0
    if d and os.path.isdir(d):
        for fn in os.listdir(d):
            p = os.path.join(d, fn)
            if os.path.isfile(p):
                os.remove(p)
                n += 1
        try:
            os.rmdir(d)
        except OSError:
            pass
    return n
