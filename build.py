# -*- coding: utf-8 -*-
"""
Baut den PDF Editor und das Windows-Setup.

    python build.py                 -> Programm + Setup
    python build.py --no-installer  -> nur Programm (dist\\PDF-Editor\\)
    python build.py --release       -> wie oben, aber Code-Signatur ist PFLICHT (Abbruch ohne Zertifikat);
                                       gleichwertig: set PDFEDITOR_RELEASE=1 vor build.bat

Die Versionsnummer wird aus APP_VERSION in pdf_editor.py gelesen.

Sicherheit:
- Downloads nur über pip mit festen Versionen + SHA-256 (requirements*.txt) und – nur nach
  Rückfrage – Inno Setup über winget (winget prüft den SHA-256 des Installers).
- Qt-Netzwerkmodul und TLS-Plugins werden nicht ins Programm aufgenommen.
- Zu jedem Setup entsteht eine Prüfsumme (.sha256).
- Vor dem Bauen: CVE-Prüfung (cve_check.py, cve_review.json + pypi.org/OSV). Release: kritische/hohe/unbekannte
  Lücken ohne begründete, gültige Ausnahme oder fehlgeschlagene Online-Prüfung brechen ab
  (--cve-offline: ohne Abfrage; im Release nicht erlaubt). Bericht: output\\cve-report.json, auch in der SBOM.
- Nach dem Bauen wird geprüft: keine Qt-Netzwerk-/TLS-Bestandteile, keine privaten Schlüssel/Zertifikate
  im Programm, Prüfprozess (--pdf-probe) des fertigen Programms funktioniert (sonst Abbruch).
- Netzwerk beim Bauen: nur pip (pypi.org), optional winget (Inno Setup) und optional der Zeitstempeldienst
  beim Signieren. Das fertige Programm braucht kein Netzwerk.
- Optionale Code-Signatur: Umgebungsvariable PDFEDITOR_SIGN_THUMBPRINT = SHA1-Fingerabdruck
  eines Code-Signing-Zertifikats im Windows-Zertifikatspeicher (signtool aus dem Windows SDK).
  Optional PDFEDITOR_SIGN_TIMESTAMP = URL eines Zeitstempeldienstes (sonst ohne Zeitstempel,
  d. h. ohne Netzwerkzugriff beim Signieren).
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "pdf_editor.py"
ICON = ROOT / "icon.ico"
ISS = ROOT / "installer" / "setup.iss"
BUILD = ROOT / "build"
DIST = ROOT / "dist"
OUTPUT = ROOT / "output"
NAME = "PDF-Editor"


def step(msg):
    print("\n=== %s ===" % msg, flush=True)


def read_version():
    m = re.search(r'^APP_VERSION\s*=\s*"(\d+)\.(\d+)\.(\d+)"', APP.read_text(encoding="utf-8"), re.M)
    if not m:
        sys.exit('[FEHLER] APP_VERSION = "X.Y.Z" nicht in pdf_editor.py gefunden.')
    return "%s.%s.%s" % m.groups()


def write_version_file(version):
    """Windows-Dateiinfos (Rechtsklick > Eigenschaften > Details)."""
    a, b, c = (int(x) for x in version.split("."))
    path = BUILD / "version_info.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({a}, {b}, {c}, 0), prodvers=({a}, {b}, {c}, 0),
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040704B0', [
      StringStruct('CompanyName', 'Timo'),
      StringStruct('FileDescription', 'PDF Editor'),
      StringStruct('FileVersion', '{v}'),
      StringStruct('InternalName', '{n}'),
      StringStruct('OriginalFilename', '{n}.exe'),
      StringStruct('ProductName', 'PDF Editor'),
      StringStruct('ProductVersion', '{v}')])]),
    VarFileInfo([VarStruct('Translation', [0x0407, 1200])])
  ]
)
""".format(a=a, b=b, c=c, v=version, n=NAME), encoding="utf-8")
    return path


def build_app(version):
    step("Programm bauen (Version %s)" % version)
    shutil.rmtree(DIST / NAME, ignore_errors=True)
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--onedir", "--windowed", "--name", NAME,
           "--icon", str(ICON),
           "--hidden-import", "fontTools.subset",
           "--noupx",
           # Keine Netzwerk-/Web-Bestandteile ins Programm aufnehmen
           "--exclude-module", "PySide6.QtNetwork", "--exclude-module", "PySide6.QtWebEngineCore",
           "--exclude-module", "tkinter", "--exclude-module", "urllib.request",
           "--exclude-module", "http.client", "--exclude-module", "ftplib", "--exclude-module", "smtplib",
           "--exclude-module", "ssl", "--exclude-module", "_ssl",
           "--distpath", str(DIST), "--workpath", str(BUILD / "pyi"), "--specpath", str(BUILD)]
    if sys.platform == "win32":
        cmd += ["--version-file", str(write_version_file(version))]
    cmd.append(str(APP))
    subprocess.run(cmd, check=True, cwd=ROOT)
    prune(DIST / NAME)
    verify_bundle(DIST / NAME)
    exe = DIST / NAME / (NAME + (".exe" if sys.platform == "win32" else ""))
    if not exe.exists():
        sys.exit("[FEHLER] %s wurde nicht erzeugt." % exe)
    if sys.platform == "win32":
        sign_file(exe)
        if sign_cmd():
            verify_signature(exe)
    inventory = binary_inventory(DIST / NAME)
    write_sbom(DIST / NAME, version, inventory=inventory, cve_report=CVE_REPORT)
    print("OK:", exe)


FORBIDDEN_BUNDLE = ("qt6network", "qtnetwork.", "qopensslbackend", "qschannelbackend", "qcertonlybackend",
                    "qtwebengine", "qt6webengine",
                    # Qt-Module mit bekannten Lücken, die das Programm nicht braucht (cve_review.json):
                    # Qt6Xml: CVE-2026-15037 (in Qt 6.11.3 offen); die übrigen: Lücken in Qt 6.12.0
                    "qt6xml", "qtxml.",
                    "qt6httpserver", "qt6websockets", "qt63d", "qt6core5compat", "qt6coap", "qt6qml", "qt6quick",
                    # Weitere Qt-Teile, die fremde Daten lesen könnten und nicht gebraucht werden (1.9.4)
                    "qt6pdf", "qtpdf.", "qt6sql", "qt6designer", "qt6virtualkeyboard", "qt6lottie", "opengl32sw",
                    # OpenSSL darf nicht im Programm sein (kein Netzwerk/TLS)
                    "libssl", "libcrypto")
# Qt-Plugins: nur diese dürfen ins Programm (alles andere entfernt prune(), verify_bundle() bricht sonst ab).
# Bildformate: PNG/BMP sind in Qt6Gui eingebaut; JPEG/GIF/TIFF für «Bild einfügen», SVG nur für die
# selbst erzeugten Häkchen-Grafiken des Stylesheets (theme.py). Stil: Fusion ist in Qt6Widgets eingebaut.
# Nicht-Windows-Builds (nur Tests): Plattform-Plugins des Systems bleiben erlaubt.
PLUGIN_ALLOW = {"imageformats": {"qjpeg", "qgif", "qtiff", "qsvg"},
                "platforms": {"qwindows"}}
PLUGIN_ALLOW_NONWIN_DIRS = {"platforms", "platformthemes", "platforminputcontexts", "xcbglintegrations",
                            "egldeviceintegrations", "wayland-decoration-client", "wayland-graphics-integration-client",
                            "wayland-shell-integration"}
# Bildleser, die Qt im fertigen Programm anbieten darf: in Qt6Gui eingebaut (bmp, png, pbm, pgm, ppm, xbm, xpm –
# nicht entfernbar, fremde Bilder lässt security.ALLOWED_IMAGE_FORMATS trotzdem nur als PNG/JPEG/BMP/GIF/TIFF zu)
# und die erlaubten Plugins.
QT_IMAGE_FORMATS_ALLOWED = {"bmp", "png", "pbm", "pgm", "ppm", "xbm", "xpm", "jpeg", "jpg", "jfif", "gif", "tif",
                            "tiff", "svg", "svgz"}
# Qt-Module (Python), die das Programm laden darf
QT_MODULES_ALLOWED = {"QtCore", "QtGui", "QtWidgets", "QtPrintSupport"}
SECRET_SUFFIXES = (".pfx", ".p12", ".pem", ".key", ".snk", ".jks")


def verify_bundle(appdir):
    """Sicherheitsprüfung des gebauten Programms (Abbruch bei Fund)."""
    step("Programm prüfen (Netzwerk-Bestandteile, Schlüssel, Prüfprozess)")
    bad = []
    for f in appdir.rglob("*"):
        n = f.name.lower()
        if f.is_file() and (any(x in n for x in FORBIDDEN_BUNDLE) or n.endswith(SECRET_SUFFIXES)):
            bad.append(str(f.relative_to(appdir)))
    bad += ["Qt-Plugin ausserhalb der Positivliste: " + p for p in unexpected_plugins(appdir)]
    if bad:
        sys.exit("[FEHLER] Unerwartete Bestandteile im Programm:\n  " + "\n  ".join(bad[:20]))
    exe = appdir / (NAME + (".exe" if sys.platform == "win32" else ""))
    if not exe.exists():
        sys.exit("[FEHLER] Programmdatei fehlt: %s" % exe)
    import json
    import pymupdf
    flags = 0x08000000 if sys.platform == "win32" else 0
    # 1) Prüfprozess des fertigen Programms: muss funktionieren UND die Ressourcengrenze bestätigen
    d = pymupdf.open()
    d.new_page().insert_text((72, 72), "Probe")
    try:
        proc = subprocess.run([str(exe), "--pdf-probe"], input=b'{"mode": "open"}\n' + d.tobytes(),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180, creationflags=flags)
    except Exception as ex:
        sys.exit("[FEHLER] Prüfprozess des fertigen Programms nicht startbar: %s" % ex)
    out = proc.stdout
    k = out.find(b"PDFEPROBE2\n")
    try:
        n = int(out[k + 11:k + 23])
        res = json.loads(out[k + 23:k + 23 + n].decode("utf-8"))
    except Exception:
        res = {}
    info = res.get("info") or {}
    if k < 0 or not res.get("ok") or info.get("pages") != 1:
        sys.exit("[FEHLER] Prüfprozess des fertigen Programms funktioniert nicht (Code %s): %s"
                 % (proc.returncode, (res.get("error") or out[-500:])))
    if info.get("limited") is not True:
        sys.exit("[FEHLER] Prüfprozess des fertigen Programms ohne bestätigte Ressourcenbegrenzung – "
                 "Build abgebrochen.")
    print("Prüfprozess OK – Ressourcengrenzen aktiv und bestätigt: %s" % info.get("limits"))
    # 2) Selbsttest im fertigen Programm: Netzwerksperre wirksam, keine Netzwerk-/TLS-Module geladen
    try:
        proc = subprocess.run([str(exe), "--selftest-security"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=180, creationflags=flags)
        st = json.loads(proc.stdout.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception as ex:
        sys.exit("[FEHLER] Sicherheits-Selbsttest des fertigen Programms nicht möglich: %s" % ex)
    if st.get("network_failures") or st.get("forbidden_loaded"):
        sys.exit("[FEHLER] Sicherheits-Selbsttest fehlgeschlagen: Netzwerksperre %s, geladene Module %s"
                 % (st.get("network_failures") or "ok", st.get("forbidden_loaded") or "keine"))
    if st.get("signing_blocked") is not True:
        sys.exit("[FEHLER] Signier-Funktionen der PDF-Engine im fertigen Programm nicht gesperrt (CVE-2026-112036).")
    print("Signier-Funktionen gesperrt (CVE-2026-112036); MuPDF %s, Qt %s im Programm." % (st.get("mupdf"), st.get("qt")))
    fmts = st.get("image_formats")
    extra = sorted(set(fmts or ["?"]) - QT_IMAGE_FORMATS_ALLOWED)
    if extra:
        sys.exit("[FEHLER] Unerwartete Qt-Bildleser im fertigen Programm: %s" % ", ".join(extra))
    mods = st.get("qt_modules") or []
    bad_mods = [m for m in mods if m.split(".")[1] not in QT_MODULES_ALLOWED]
    if bad_mods:
        sys.exit("[FEHLER] Unerwartete Qt-Module im fertigen Programm geladen: %s" % ", ".join(bad_mods))
    print("Qt %s: Bildleser %s; Module %s." % (st.get("qt"), ", ".join(fmts), ", ".join(mods)))
    hard = [m for m in st.get("importable") or [] if m in ("PySide6.QtNetwork", "http.client", "urllib.request",
                                                          "ftplib", "smtplib")]
    if hard:
        sys.exit("[FEHLER] Netzwerk-Module im fertigen Programm enthalten: %s" % ", ".join(hard))
    if st.get("importable"):
        print("Hinweis: im Programm vorhanden, aber nicht geladen: %s" % ", ".join(st["importable"]))
    print("Netzwerksperre im fertigen Programm wirksam (Selbsttest), keine Netzwerk-/TLS-Module geladen.")
    print("Keine Netzwerk-/TLS-Bestandteile, keine Schlüsseldateien gefunden.")


def _plugin_stem(f):
    """'libqjpeg.so' / 'qjpeg.dll' -> 'qjpeg'"""
    n = f.name.lower()
    n = n.split(".")[0]
    return n[3:] if n.startswith("lib") else n


def plugin_allowed(sub, f, windows=None):
    """Darf das Qt-Plugin f (im Unterordner sub von plugins) ins Programm?"""
    windows = (sys.platform == "win32") if windows is None else windows
    if not windows and sub in PLUGIN_ALLOW_NONWIN_DIRS:
        return True
    return _plugin_stem(f) in PLUGIN_ALLOW.get(sub, ())


def qt_plugin_dirs(appdir):
    return [p for p in appdir.rglob("plugins") if p.is_dir() and "PySide6" in p.parts]


def unexpected_plugins(appdir, windows=None):
    """Alle Qt-Plugins im Programm, die nicht in der Positivliste stehen."""
    bad = []
    for plug in qt_plugin_dirs(appdir):
        for f in plug.rglob("*"):
            if f.is_file() and f.suffix.lower() in (".dll", ".so", ".dylib") or (f.is_file() and ".so." in f.name):
                sub = f.relative_to(plug).parts[0]
                if not plugin_allowed(sub, f, windows):
                    bad.append(str(f.relative_to(appdir)))
    return sorted(bad)


def prune(appdir, windows=None):
    """Nicht benötigte Teile entfernen: fremde Übersetzungen, alle Qt-Plugins ausserhalb der Positivliste,
    Qt-Module, die das Programm nicht braucht (FORBIDDEN_BUNDLE). Gibt die entfernten Dateien zurück."""
    removed = []
    for tr in appdir.rglob("translations"):
        if tr.is_dir() and "PySide6" in tr.parts:
            for f in tr.iterdir():
                if not f.name.startswith("qtbase_de"):
                    f.unlink() if f.is_file() else shutil.rmtree(f)
    for rel in unexpected_plugins(appdir, windows):
        (appdir / rel).unlink()
        removed.append(rel)
    for plug in qt_plugin_dirs(appdir):                     # leere Plugin-Ordner entfernen
        for d in sorted((p for p in plug.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
            if not any(d.iterdir()):
                d.rmdir()
    for f in list(appdir.rglob("*")):
        n = f.name.lower()
        if f.is_file() and any(x in n for x in FORBIDDEN_BUNDLE) and n.endswith((".dll", ".pyd", ".so", ".pyi")) \
                or (f.is_file() and ".so." in n and any(x in n for x in FORBIDDEN_BUNDLE)):
            f.unlink()
            removed.append(str(f.relative_to(appdir)))
    if removed:
        print("Entfernt (nicht benötigt): %d Dateien, z. B. %s" % (len(removed), ", ".join(removed[:8])))
    return removed


RELEASE = "--release" in sys.argv or os.environ.get("PDFEDITOR_RELEASE", "").strip() == "1"


def sign_cmd():
    """signtool-Befehl, falls ein Zertifikat konfiguriert ist (sonst None; bei --release: Abbruch)."""
    thumb = os.environ.get("PDFEDITOR_SIGN_THUMBPRINT", "").strip()
    if not thumb:
        if RELEASE:
            sys.exit("[ABBRUCH] --release: Code-Signatur ist Pflicht. Bitte PDFEDITOR_SIGN_THUMBPRINT setzen "
                     "(siehe DOKUMENTATION, Abschnitt 3.7).")
        return None
    tool = shutil.which("signtool")
    if not tool:
        sys.exit("[FEHLER] PDFEDITOR_SIGN_THUMBPRINT ist gesetzt, aber signtool.exe (Windows SDK) fehlt im PATH.")
    cmd = [tool, "sign", "/fd", "SHA256", "/sha1", thumb]
    ts = os.environ.get("PDFEDITOR_SIGN_TIMESTAMP", "").strip()
    if ts:
        cmd += ["/tr", ts, "/td", "SHA256"]
    return cmd


def sign_file(path):
    cmd = sign_cmd()
    if cmd:
        subprocess.run(cmd + [str(path)], check=True)
        verify_signature(path)
        print("Signiert:", path)


def verify_signature(path):
    """Signatur prüfen (signtool verify /pa). Ohne signtool: Abbruch, wenn signiert werden sollte."""
    tool = shutil.which("signtool")
    if not tool:
        sys.exit("[FEHLER] signtool.exe fehlt – die Signatur von %s kann nicht geprüft werden." % path)
    subprocess.run([tool, "verify", "/pa", str(path)], check=True)
    print("Signatur geprüft:", path)


QT_LIB = re.compile(r"^(lib)?qt6core(\.so\.6|\.dll)$", re.I)
PY_LIB = re.compile(r"^(lib)?python3\.?\d+(\.dll|\.so(\.[\d.]+)?)$", re.I)


def _pe_version(path):
    """Dateiversion einer Windows-DLL/EXE (über pefile, nur Windows-Build)."""
    try:
        import pefile
        pe = pefile.PE(str(path), fast_load=True)
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        fi = pe.VS_FIXEDFILEINFO[0] if getattr(pe, "VS_FIXEDFILEINFO", None) else None
        pe.close()
        if fi is None:
            return None
        return "%d.%d.%d.%d" % (fi.FileVersionMS >> 16, fi.FileVersionMS & 0xFFFF,
                                fi.FileVersionLS >> 16, fi.FileVersionLS & 0xFFFF)
    except Exception:
        return None


QT_ANY_DLL = re.compile(r"^qt6\w*\.dll$", re.I)


def _pe_qt_imports(path):
    """Qt-/PySide-Bibliotheken, die eine Windows-DLL/PYD importiert (pefile)."""
    import pefile
    pe = pefile.PE(str(path), fast_load=True)
    try:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        return sorted({e.dll.decode("ascii", "replace") for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])
                       if e.dll.decode("ascii", "replace").lower().startswith(("qt6", "pyside6", "shiboken6"))})
    finally:
        pe.close()


def missing_qt_dependencies(appdir):
    """
    Windows-Bundle: Jede DLL/PYD, die eine Qt-/PySide-Bibliothek importiert, muss sie im Programm finden.
    Schützt davor, dass prune() etwas entfernt, das noch gebraucht wird (sonst Absturz erst beim Anwender).
    """
    files = [f for f in appdir.rglob("*") if f.is_file() and f.suffix.lower() in (".dll", ".pyd")]
    present = {f.name.lower() for f in files}
    missing = []
    for f in files:
        try:
            imps = _pe_qt_imports(f)
        except Exception:
            continue
        for d in imps:
            if d.lower() not in present:
                missing.append("%s braucht %s" % (f.relative_to(appdir), d))
    return sorted(missing)


def inventory_problems(inv, qt, py):
    """Versionsmischungen erkennen: alle Qt-DLLs (Module und Plugins) müssen genau die Qt-Version der
    Build-Umgebung haben, die Python-DLL die Python-Version."""
    bad = []
    for item in inv:
        n = item["file"].rsplit("/", 1)[-1].lower()
        ver = item.get("file_version")
        is_qt = QT_LIB.match(n) or QT_ANY_DLL.match(n) or ("/plugins/" in item["file"].lower() and n.endswith(".dll"))
        if is_qt and qt and ver and ver.startswith("6.") and not ver.startswith(qt + "."):
            bad.append("%s hat Version %s statt Qt %s" % (item["file"], ver, qt))
        if PY_LIB.match(n) and ver and not ver.startswith(py + ".") and not ver.startswith(py.rsplit(".", 1)[0]):
            bad.append("%s hat Version %s statt Python %s" % (item["file"], ver, py))
    return bad


def reference_hashes():
    """SHA-256 aller Bibliotheken der installierten Pakete PySide6/shiboken6 (Build-Umgebung), Schlüssel =
    Pfad ab dem Paketordner in Kleinbuchstaben, z. B. 'pyside6/qt6core.dll'."""
    import importlib.util
    ref = {}
    for pkg in ("PySide6", "shiboken6"):
        spec = importlib.util.find_spec(pkg)
        if not spec or not spec.submodule_search_locations:
            continue
        base = Path(list(spec.submodule_search_locations)[0])
        for f in base.rglob("*"):
            n = f.name.lower()
            if f.is_file() and (n.endswith((".dll", ".pyd")) or ".so" in n):
                ref[(pkg + "/" + str(f.relative_to(base))).replace("\\", "/").lower()] = \
                    hashlib.sha256(f.read_bytes()).hexdigest()
    return ref


def hash_mismatches(inv, ref):
    """Bibliotheken aus PySide6/shiboken6 im Programm, die nicht byte-gleich mit der Build-Umgebung sind
    (erkennt Versionsmischungen auch bei Dateien ohne Versionsangabe, z. B. pyside6.abi3.dll, *.pyd)."""
    bad = []
    for item in inv:
        low = item["file"].lower()
        for pkg in ("pyside6/", "shiboken6/"):
            k = low.find(pkg)
            if k >= 0:
                key = low[k:]
                if key in ref and ref[key] != item["sha256"]:
                    bad.append("%s weicht von der installierten Version ab (SHA-256)" % item["file"])
                break
    return bad


def binary_inventory(appdir):
    """
    Alle Bibliotheken (DLL/so/pyd) im Programm mit SHA-256 und – unter Windows – Dateiversion.
    Prüft, dass alle Qt-Bibliotheken und -Plugins sowie die Python-Bibliothek genau die Versionen der
    Build-Umgebung haben (keine Versionsmischung) und dass keine benötigte Qt-Bibliothek fehlt. Abbruch bei Abweichung.
    """
    import platform
    step("Bibliotheken im Programm prüfen (Versionen, Abhängigkeiten)")
    try:
        from PySide6 import QtCore
        qt = QtCore.qVersion()
    except Exception:
        qt = None
    py = platform.python_version()
    inv = []
    for f in sorted(appdir.rglob("*")):
        n = f.name.lower()
        if not f.is_file() or not (n.endswith((".dll", ".pyd", ".exe")) or ".so" in n):
            continue
        item = {"file": str(f.relative_to(appdir)).replace("\\", "/"),
                "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
        if sys.platform == "win32":
            item["file_version"] = _pe_version(f)
        inv.append(item)
    bad = inventory_problems(inv, qt, py) + hash_mismatches(inv, reference_hashes())
    if sys.platform == "win32":
        bad += missing_qt_dependencies(appdir)
    if bad:
        sys.exit("[FEHLER] Unerwartete Bibliotheksversionen oder fehlende Bibliotheken im Programm:\n  "
                 + "\n  ".join(bad))
    qt_files = [i["file"] for i in inv if "pyside6/" in i["file"].lower()]
    print("%d Bibliotheken erfasst, davon %d aus PySide6/Qt (Qt %s, Python %s)." % (len(inv), len(qt_files), qt, py))
    return inv


def run_cve_check():
    """CVE-Prüfung vor dem Bauen (cve_check.py). Release: blockiert bei kritischen/hohen/unbekannten Lücken
    ohne gültige Ausnahme und ohne erfolgreiche Online-Prüfung."""
    import json
    import cve_check
    step("CVE-Prüfung der Abhängigkeiten")
    offline = "--cve-offline" in sys.argv
    if offline:
        print("Hinweis: --cve-offline – keine Abfrage bei pypi.org.")
    try:
        rep = cve_check.run(release=RELEASE, online=not offline)
    except cve_check.CveCheckError as ex:
        sys.exit("[FEHLER] CVE-Prüfung nicht möglich: %s" % ex)
    print(cve_check.format_report(rep))
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "cve-report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str),
                                           encoding="utf-8")
    if rep["blocked"]:
        sys.exit("[ABBRUCH] Release blockiert: offene kritische/hohe/unbekannte Sicherheitslücken ohne gültige "
                 "Ausnahme oder Online-Prüfung fehlgeschlagen (Details oben, output\\cve-report.json, "
                 "Ausnahmen in cve_review.json).")
    if any(f["blocking"] for f in rep["findings"]) or rep["problems"]:
        print("WARNUNG: Für einen Release-Build müssten diese Punkte erst behoben oder begründet werden.")
    return rep


CVE_REPORT = None


def write_sbom(appdir, version, inventory=None, cve_report=None):
    """
    Stückliste (SBOM, CycloneDX-JSON) des fertigen Programms: Python-Pakete (Version, Lizenz, Hash aus
    requirements*.txt), PDF-Engine und Qt-Version sowie JEDE Programmdatei im Bundle mit SHA-256.
    Ob ein Paket tatsächlich im Programm steckt, wird anhand der PyInstaller-Listen (PYZ/COLLECT) geprüft:
    nur dort gefundene Pakete erhalten scope «required», reine Build-Werkzeuge scope «excluded».
    Liegt neben dem Setup im Ordner «output».
    """
    import json
    import uuid
    from importlib import metadata
    hashes = {}
    for req in ("requirements.txt", "requirements-build.txt", "requirements-pip.txt"):
        cur = None
        for line in (ROOT / req).read_text(encoding="utf-8").splitlines():
            m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s\\]+)", line.strip())
            if m:
                cur = m.group(1).lower().replace("_", "-")
            h = re.search(r"--hash=sha256:([0-9a-f]{64})", line)
            if h and cur:
                hashes.setdefault(cur, []).append(h.group(1))
    tocs = ""
    for toc in ("PYZ-00.toc", "COLLECT-00.toc"):
        f = BUILD / "pyi" / NAME / toc
        if f.exists():
            tocs += f.read_text(encoding="utf-8", errors="replace")
    tocs = tocs.replace("\\\\", "/").replace("\\", "/")

    def bundled(dist):
        for rel in dist.files or []:
            if rel.suffix in (".py", ".pyd", ".so", ".dll", ".pyc") or "Qt" in rel.parts:
                try:
                    loc = Path(dist.locate_file(rel))
                    cands = {str(loc), os.path.abspath(str(loc)), str(loc.resolve())}
                except Exception:
                    continue
                if any("'" + c.replace("\\", "/") + "'" in tocs for c in cands):
                    return True
        return False
    comps = []
    for dist in sorted(metadata.distributions(), key=lambda d: (d.metadata["Name"] or "").lower()):
        name = dist.metadata["Name"] or "?"
        key = name.lower().replace("_", "-")
        inside = bundled(dist) if tocs else None
        c = {"type": "library", "name": name, "version": dist.version,
             "purl": "pkg:pypi/%s@%s" % (key, dist.version)}
        if inside is not None:
            c["scope"] = "required" if inside else "excluded"
            if not inside:
                c["description"] = "nur in der Build-Umgebung, nicht im Programm enthalten"
        lic = dist.metadata.get("License-Expression") or dist.metadata.get("License")
        if lic and len(lic) < 200:
            c["licenses"] = [{"license": {"name": lic}}]
        if key in hashes:
            c["hashes"] = [{"alg": "SHA-256", "content": h} for h in hashes[key]]
        comps.append(c)
    try:
        import pymupdf
        comps.append({"type": "library", "name": "MuPDF", "version": pymupdf.VersionFitz,
                      "description": "PDF-Engine (in PyMuPDF enthalten)"})
    except Exception:
        pass
    try:
        from PySide6 import QtCore
        comps.append({"type": "library", "name": "Qt", "version": QtCore.qVersion(),
                      "description": "Oberfläche (in PySide6-Essentials enthalten)"})
    except Exception:
        pass
    for f in sorted(appdir.rglob("*")):
        if f.is_file():
            comps.append({"type": "file", "name": str(f.relative_to(appdir)).replace("\\", "/"),
                          "hashes": [{"alg": "SHA-256", "content": hashlib.sha256(f.read_bytes()).hexdigest()}]})
    if inventory:
        versions = {i["file"]: i.get("file_version") for i in inventory}
        for c in comps:
            if c.get("type") == "file" and versions.get(c["name"]):
                c["version"] = versions[c["name"]]
    bom = {"bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": "urn:uuid:%s" % uuid.uuid4(),
           "version": 1, "metadata": {"component": {"type": "application", "name": "PDF Editor", "version": version}},
           "components": comps}
    if cve_report:
        bom["vulnerabilities"] = [
            {"id": f["id"], "source": {"name": "cve_review.json / pypi.org (OSV)"},
             "ratings": [{"severity": f["severity"] if f["severity"] != "unknown" else "unknown"}],
             "affects": [{"ref": "%s@%s" % (f["component"], f["version"])}],
             "analysis": {"state": "exploitable" if f["status"] == "offen" and f.get("reachable") is not False
                          else "not_affected" if f.get("reachable") is False else "in_triage",
                          "detail": f.get("note", "")[:500],
                          **({"justification": "code_not_reachable"} if f.get("reachable") is False else {})}}
            for f in cve_report["findings"]]
        bom["metadata"]["properties"] = [{"name": "cve-check:date", "value": cve_report["date"]},
                                         {"name": "cve-check:online", "value": str(cve_report["online"])},
                                         {"name": "cve-check:db-reviewed", "value": str(cve_report.get("db_reviewed"))}]
    OUTPUT.mkdir(exist_ok=True)
    out = OUTPUT / ("PDF-Editor-%s-sbom.cdx.json" % version)
    out.write_text(json.dumps(bom, indent=1, ensure_ascii=False), encoding="utf-8")
    print("SBOM:", out, "(%d Einträge)" % len(comps))


def write_checksum(path):
    h = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    out = Path(str(path) + ".sha256")
    out.write_text("%s  %s\n" % (h, Path(path).name), encoding="ascii")
    return h


def find_iscc():
    cands = []
    found = shutil.which("ISCC") or shutil.which("iscc")
    if found:
        cands.append(found)
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands.append(os.path.join(base, "Inno Setup 6", "ISCC.exe"))
            cands.append(os.path.join(base, "Programs", "Inno Setup 6", "ISCC.exe"))
    if sys.platform == "win32":
        import winreg
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                try:
                    k = winreg.OpenKey(root, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1",
                                       0, winreg.KEY_READ | view)
                    loc = winreg.QueryValueEx(k, "InstallLocation")[0]
                    cands.append(os.path.join(loc, "ISCC.exe"))
                except OSError:
                    pass
    return next((c for c in cands if c and os.path.isfile(c)), None)


def ensure_iscc():
    iscc = find_iscc()
    if iscc:
        return iscc
    manual = ("Bitte Inno Setup 6 selbst installieren – z. B. mit\n"
              "    winget install -e --id JRSoftware.InnoSetup\n"
              "oder von https://jrsoftware.org/isdl.php – und build.bat erneut starten.")
    print("\nInno Setup 6 (wird zum Erstellen des Setups benötigt) ist nicht installiert.")
    if not shutil.which("winget") or not sys.stdin or not sys.stdin.isatty():
        sys.exit("[ABBRUCH] " + manual)
    print("Es kann jetzt über winget heruntergeladen und installiert werden (Quelle: offizielles\n"
          "winget-Paket JRSoftware.InnoSetup, winget prüft die Prüfsumme; Windows fragt nach Adminrechten).")
    try:
        answer = input("Jetzt installieren? [j/N]: ").strip().lower()
    except EOFError:
        answer = ""
    if answer not in ("j", "ja", "y", "yes"):
        sys.exit("[ABBRUCH] " + manual)
    step("Inno Setup wird installiert (via winget)")
    subprocess.run(["winget", "install", "--id", "JRSoftware.InnoSetup", "-e",
                    "--source", "winget"], check=False)
    iscc = find_iscc()
    if not iscc:
        sys.exit("[FEHLER] Inno Setup konnte nicht gefunden werden.\n"
                 "Bitte von https://jrsoftware.org/isdl.php installieren und build.bat erneut starten.")
    return iscc


def build_installer(version):
    if sys.platform != "win32":
        print("\n(Setup wird nur unter Windows gebaut – übersprungen.)")
        return
    iscc = ensure_iscc()
    step("Setup erstellen")
    OUTPUT.mkdir(exist_ok=True)
    args = [iscc, "/Q", "/DMyAppVersion=" + version]
    sc = sign_cmd()
    if sc:   # Setup und Deinstallationsprogramm signieren (Inno ruft signtool selbst auf)
        args += ["/DSIGN", "/Ssigntool=" + subprocess.list2cmdline(sc) + " $f"]
    args.append(str(ISS))
    subprocess.run(args, check=True, cwd=ISS.parent)
    setup = OUTPUT / ("PDF-Editor-Setup-%s.exe" % version)
    if not setup.exists():
        sys.exit("[FEHLER] Setup wurde nicht erzeugt.")
    if sc:
        verify_signature(setup)
    digest = write_checksum(setup)
    print("OK:", setup)
    print("SHA-256:", digest, "(gespeichert in %s.sha256)" % setup.name)
    if not sc:
        print("Hinweis: Setup ist nicht signiert (kein Zertifikat konfiguriert). "
              "Echtheit über die SHA-256-Prüfsumme prüfen.")
    return setup


def update_docs():
    """DOKUMENTATION.md mit dem aktuellen Code neu erzeugen (nur im internen Projektordner vorhanden)."""
    if not (ROOT / "make_docs.py").exists():
        return
    try:
        import make_docs
        make_docs.main()
    except Exception as ex:
        print("(Dokumentation nicht aktualisiert: %s)" % ex)


def main():
    global CVE_REPORT
    version = read_version()
    update_docs()
    CVE_REPORT = run_cve_check()
    build_app(version)
    if "--no-installer" not in sys.argv:
        setup = build_installer(version)
        if setup:
            print("\n" + "=" * 60)
            print(" FERTIG:  %s" % setup)
            print("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as ex:
        sys.exit("[FEHLER] Befehl fehlgeschlagen (%s)." % ex.returncode)
