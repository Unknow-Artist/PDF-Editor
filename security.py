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
    for fn in names:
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

def atomic_write(path, data, verify=None):
    """
    Schreibt sicher:
    1. in eine neue temporäre Datei im Zielordner (exklusiv, zufälliger Name),
    2. auf die Festplatte (fsync),
    3. liest die Datei von der Festplatte zurück und vergleicht SHA-256 mit den geschriebenen Daten,
    4. optional verify(zurückgelesene_bytes) – z. B. unabhängige Prüfung in einem frischen PDF-Dienst
       (wirft SecurityError/RedactionError -> Abbruch),
    5. ersetzt erst dann atomar das Ziel und schreibt den Ordnereintrag (POSIX).
    Bei jedem Fehler bleibt die Originaldatei unverändert und die temporäre Datei wird gelöscht.
    """
    folder = os.path.dirname(os.path.abspath(path))
    want = hashlib.sha256(data).hexdigest()
    fd, tmp = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            mv = memoryview(data)
            for i in range(0, len(mv), _READ_CHUNK * 8):
                f.write(mv[i:i + _READ_CHUNK * 8])
            f.flush()
            os.fsync(f.fileno())
        back = read_file_bounded(tmp, max(len(data), 1), "Die Zwischendatei")
        if hashlib.sha256(back).hexdigest() != want:
            raise SecurityError("Die geschriebene Datei weicht von den erzeugten Daten ab.")
        if verify is not None:
            verify(back)
        del back
        os.replace(tmp, path)
        # ab 2.0.1: Die ersetzte Zieldatei muss genau die geprüften Bytes enthalten (Zeitfenster zwischen
        # Prüfung und Umbenennen – z. B. Austausch der Zwischendatei durch ein anderes Programm)
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(_READ_CHUNK), b""):
                h.update(chunk)
        if h.hexdigest() != want:
            raise SecurityError("Die gespeicherte Datei wurde während des Speicherns von aussen verändert. Sie "
                                "entspricht NICHT der geprüften Fassung – bitte erneut speichern.")
        if hasattr(os, "O_DIRECTORY"):            # POSIX: auch den Ordnereintrag dauerhaft schreiben
            try:
                dfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except OSError:
                pass
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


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

    def expect_block(label, fn):
        try:
            fn()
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
        s = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        try:
            s.settimeout(0.2)
            s.connect(("127.0.0.1", 9))
        finally:
            s.close()

    def py_connect():
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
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
    p = signature_path()
    if not os.path.isfile(p):
        return None
    try:
        return unprotect_bytes(read_file_bounded(p, MAX_IMAGE_BYTES + 4096, "Die Unterschrift"))
    except (OSError, SecurityError):
        return None


def save_signature(png):
    """Speichert die Unterschrift verschlüsselt. False, wenn keine Verschlüsselung verfügbar ist."""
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
