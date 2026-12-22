# -*- coding: utf-8 -*-
"""
Baut den PDF Editor und das Windows-Setup.

    python build.py                 -> Programm + Setup
    python build.py --no-installer  -> nur Programm (dist\\PDF-Editor\\)
    python build.py --engine-status -> 0, wenn ein passendes, geprüftes Engine-Wheel vorhanden ist (build.bat)
    python build.py --install-engine-> genau das Wheel aus engine-build.lock.json installieren (build.bat)
    python build.py --cve-offline   -> CVE-Prüfung ohne Abfrage bei pypi.org (gilt als UNVOLLSTÄNDIG)
    python build.py --no-update-check -> ohne Update-Prüfung (sonst: Hinweis auf neuere Versionen, update_check.py)
    python build.py --release       -> Release: Code-Signatur PFLICHT, gehärtete Engine aus einem echten
                                       Neubau (tools/build_pymupdf.py), CVE-Prüfung online und ohne offene
                                       kritische/hohe Lücken, keine unbekannten Bibliotheken im Programm;
                                       gleichwertig: set PDFEDITOR_RELEASE=1 vor build.bat

Die Versionsnummer wird aus APP_VERSION in pdf_editor.py gelesen.

Architektur ab 2.0 (siehe docs/AENDERUNGEN_2.0.0.md): Die Oberfläche verarbeitet keine PDF-Daten; ein isolierter
PDF-Dienst (gleiche EXE mit --pdf-service) läuft in einer Windows-Sandbox (AppContainer ohne Fähigkeiten,
eingeschränktes Token, Job-Objekt, Prozessmitigationen). Die PDF-Engine ist eine selbst gebaute, gehärtete
PyMuPDF/MuPDF-Version (engine-build.lock.json): MuPDF 1.28.7 mit Fix für CVE-2026-112036, ohne PDF-JavaScript,
mit Korrektur PDFED-001 und FreeType 2.15.0.

Sicherheit beim Bauen:
- Downloads nur über pip mit festen Versionen + SHA-256 (requirements*.txt), die Engine als lokales Wheel mit
  SHA-256 aus engine-build.lock.json; optional (nur nach Rückfrage) Inno Setup über winget.
- Vor dem Bauen: Engine-Prüfung (installierte Engine == gebautes Wheel, JavaScript aus, PDFED-001 wirksam)
  und CVE-Prüfung (cve_check.py: cve_review.json mit allen nativen Bestandteilen + pypi.org/OSV).
- Nach dem Bauen: keine Netzwerk-/TLS-Bestandteile, keine nicht benötigten Qt-Plugins/Module, keine Schlüssel,
  Engine-Bibliotheken byte-gleich mit dem geprüften Wheel, keine zweite MuPDF-Kopie, Qt/Python-Versionen
  einheitlich; Selbsttest des fertigen Programms startet den PDF-Dienst in der Sandbox (Abbruch, wenn die
  Sandbox nicht bestätigt wird – kein Rückfall).
- SBOM (CycloneDX) des tatsächlichen Programms inkl. nativer Bestandteile (MuPDF und eingebaute
  Fremdbibliotheken, Qt und dessen Fremdbibliotheken, Python-Laufzeit, MSVC-Laufzeit) und Dateiliste mit SHA-256.
  Native Dateien ohne Zuordnung = ungelöstes Risiko (Release: Abbruch).
- Netzwerk beim Bauen: nur pip (pypi.org), die CVE-Abfrage, die Update-Prüfung (pypi.org, Versions-Tags auf
  github.com – nur lesen, ändert nichts), optional winget und der Zeitstempeldienst beim Signieren. Das fertige
  Programm braucht kein Netzwerk und fragt nie nach Updates.
- Optionale Code-Signatur: PDFEDITOR_SIGN_THUMBPRINT (SHA1-Fingerabdruck eines Code-Signing-Zertifikats im
  Windows-Zertifikatspeicher, signtool aus dem Windows SDK), optional PDFEDITOR_SIGN_TIMESTAMP.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "pdf_editor.py"
ICON = ROOT / "icon.ico"
ISS = ROOT / "installer" / "setup.iss"
BUILD = ROOT / "build"
DIST = ROOT / "dist"
OUTPUT = ROOT / "output"
NAME = "PDF-Editor"
ENGINE_LOCK = ROOT / "engine-build.lock.json"
ENGINE_DIST = ROOT / "engine-dist"
APPCONTAINER_ALL_PACKAGES = "*S-1-15-2-1"          # «ALLE ANWENDUNGSPAKETE» (für den Dienst im AppContainer)
APPCONTAINER_ALL_RESTRICTED = "*S-1-15-2-2"        # «ALLE EINGESCHRÄNKTEN ANWENDUNGSPAKETE» (nur mit LPAC, ab 2.0.2)


def lpac_enabled():
    """sandbox.LPAC_ENABLED aus dem Quelltext (ohne Import): True nur bei genau «LPAC_ENABLED = True»."""
    m = re.search(r"^LPAC_ENABLED = (True|False)\s*$", (ROOT / "sandbox.py").read_text(encoding="utf-8"), re.M)
    if not m:
        sys.exit("[FEHLER] sandbox.py: LPAC_ENABLED nicht eindeutig gesetzt.")
    return m.group(1) == "True"
RELEASE = "--release" in sys.argv or os.environ.get("PDFEDITOR_RELEASE", "").strip() == "1"
CVE_REPORT = None
ENGINE = None                                       # geprüfte Angaben zur Engine (verify_engine)


def step(msg):
    print("\n=== %s ===" % msg, flush=True)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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


# ==========================================================================================================
# PDF-Engine (gehärtetes Wheel aus tools/build_pymupdf.py)
# ==========================================================================================================
ENGINE_NATIVE = re.compile(r"(\.pyd|\.dll|\.so(\.[\d.]+)?)$", re.I)
ENGINE_CHECK = r"""
import json, sys
import pymupdf as fz
m = fz.mupdf
d = fz.open(); d.new_page()
pd = m.pdf_specifics(d.this)
m.pdf_enable_js(pd)
t = fz.open(); pg = t.new_page()
pg.insert_text((72, 100), "AAAA X BBBB", fontsize=12, fontname="helv")
def xs(page):
    return [round(c["origin"][0], 2) for b in page.get_text("rawdict")["blocks"] for l in b.get("lines", [])
            for s in l["spans"] for c in s["chars"] if c["c"] == "B"]
before = xs(pg)
pg.add_redact_annot(pg.search_for("X")[0])
pg.apply_redactions(images=0, graphics=0, text=0)
# ab 2.1.0 (PDFED-002): gedrehter Text muss gedreht und in richtiger Grösse gerastert werden
def ink(ang):
    r = fz.open(); rp = r.new_page(width=595, height=842)
    tw = fz.TextWriter(rp.rect)
    tw.append((150, 421), "VERTRAULICH", font=fz.Font("helv"), fontsize=40)
    tw.write_text(rp, color=(0, 0, 0), morph=(fz.Point(297, 421), fz.Matrix(ang)))
    pm = rp.get_pixmap(dpi=40, alpha=False, colorspace=fz.csGRAY)
    return sum(1 for v in pm.samples if v < 128) / float(pm.width * pm.height)
i0, i45 = ink(0), ink(45)
print(json.dumps({"mupdf": fz.VersionFitz, "pymupdf": fz.VersionBind, "js": int(m.pdf_js_supported(pd)),
                  "pos_ok": before == xs(pg) and len(before) == 4, "rot_ok": i0 > 0 and i45 < 2 * i0,
                  "dir": fz.__path__[0]}))
"""

# Engine-Korrekturen, die ein vorhandenes Wheel laut Lock enthalten muss (sonst baut build.bat die Engine neu)
# ab 2.1.2: PDFED-003 (Textabschnitte wachsen geometrisch) ist für die WINDOWS-Engine Pflicht: dort machte das
# lineare Wachstum eine Seite mit 2 Mio. Zeichen zum DoS (über 80 s für Darstellung bzw. Textauswertung). Unter
# Linux gemessen 1,6 s (glibc kopiert beim Vergrössern nicht) – dort beim nächsten Engine-Bau mit aufgenommen.
ENGINE_REQUIRED_PATCHES = ("PDFED-001", "PDFED-002") + (("PDFED-003",) if sys.platform == "win32" else ())


def load_engine_lock():
    if not ENGINE_LOCK.exists():
        return None
    try:
        data = json.loads(ENGINE_LOCK.read_text(encoding="utf-8"))
    except ValueError as ex:
        sys.exit("[FEHLER] engine-build.lock.json nicht lesbar: %s" % ex)
    # build.bat ruft build.py mit -I auf (isoliert): dann liegt der Projektordner NICHT im Importpfad
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import enginelock                       # ab 2.1.0: Windows unverändert (oberste Ebene), Linux: platforms[...]
    return enginelock.select(data)


def wheel_natives(wheel):
    """{dateiname_klein: sha256} aller nativen Dateien im Wheel (pymupdf/*.pyd|dll|so)."""
    out = {}
    with zipfile.ZipFile(wheel) as z:
        for info in z.infolist():
            n = info.filename.rsplit("/", 1)[-1]
            if ENGINE_NATIVE.search(n):
                out[n.lower()] = hashlib.sha256(z.read(info)).hexdigest()
    return out


def verify_engine():
    """
    Die installierte PDF-Engine muss das geprüfte, gehärtete Wheel sein (engine-build.lock.json): gleiche nativen
    Dateien (SHA-256), MuPDF-Version laut Lock, JavaScript nicht eingebaut, Korrekturen PDFED-001 und (ab 2.1.0)
    PDFED-002 wirksam und im Lock vermerkt.
    Release zusätzlich: Wheel aus einem echten Neubau (nicht --reuse-wheel), Plattform passend.
    """
    step("PDF-Engine prüfen (gehärtetes Wheel)")
    lock = load_engine_lock()
    if lock is None:
        msg = "engine-build.lock.json fehlt – zuerst tools/build_pymupdf.py ausführen (build.bat macht das)."
        if RELEASE:
            sys.exit("[ABBRUCH] " + msg)
        print("WARNUNG: " + msg + " Ohne gehärtete Engine startet das fertige Programm den PDF-Dienst nicht.")
        return None
    if RELEASE and lock.get("reused_wheel"):
        sys.exit("[ABBRUCH] Release: Das Engine-Wheel stammt nicht aus einem Neubau (--reuse-wheel).")
    wheel = ENGINE_DIST / lock["wheel"]
    if not wheel.exists() or sha256_file(wheel) != lock["wheel_sha256"]:
        sys.exit("[FEHLER] Engine-Wheel fehlt oder SHA-256 stimmt nicht mit engine-build.lock.json überein: %s" % wheel)
    plat = lock.get("platform", "")
    here = "win_amd64" if sys.platform == "win32" else "linux_x86_64" if sys.platform.startswith("linux") else sys.platform
    if here not in lock["wheel"]:
        msg = "Engine-Wheel %s passt nicht zu dieser Plattform (%s)." % (lock["wheel"], here)
        if RELEASE or sys.platform == "win32":
            sys.exit("[FEHLER] " + msg)
        print("WARNUNG: " + msg)
    try:
        r = subprocess.run([sys.executable, "-I", "-c", ENGINE_CHECK], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=300)
        info = json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])
    except Exception as ex:
        sys.exit("[FEHLER] Installierte PDF-Engine nicht prüfbar: %s" % ex)
    want = lock["mupdf"]["version"]
    problems = []
    if info["mupdf"] != want or info["pymupdf"] != lock["pymupdf"]["version"]:
        problems.append("Versionen %s/%s statt %s/%s" % (info["pymupdf"], info["mupdf"], lock["pymupdf"]["version"],
                                                         want))
    if info["js"]:
        problems.append("PDF-JavaScript ist eingebaut")
    if not info["pos_ok"]:
        problems.append("Schwärzen verschiebt Text (Korrektur PDFED-001 fehlt)")
    if not info.get("rot_ok"):
        problems.append("Gedrehter Text wird falsch gezeichnet (Korrektur PDFED-002 fehlt)")
    missing = [x for x in ENGINE_REQUIRED_PATCHES if x not in (lock["mupdf"].get("patches") or {})]
    if missing:
        problems.append("Engine-Korrekturen fehlen im Lock: %s" % ", ".join(missing))
    ref = wheel_natives(wheel)
    inst = {}
    for f in Path(info["dir"]).rglob("*"):
        if f.is_file() and ENGINE_NATIVE.search(f.name):
            inst[f.name.lower()] = sha256_file(f)
    for n, h in ref.items():
        if inst.get(n) != h:
            problems.append("%s weicht vom geprüften Wheel ab" % n)
    extra = sorted(set(inst) - set(ref))
    if extra:
        problems.append("zusätzliche Engine-Bibliotheken: %s" % ", ".join(extra))
    if problems:
        sys.exit("[FEHLER] Installierte PDF-Engine ist nicht das geprüfte, gehärtete Wheel:\n  "
                 + "\n  ".join(problems) + "\nAbhilfe: build.bat erneut ausführen (installiert das Wheel).")
    print("Engine OK: PyMuPDF %s / MuPDF %s (%s), JavaScript nicht eingebaut, PDFED-001/-002 wirksam, %d native "
          "Dateien byte-gleich mit %s." % (info["pymupdf"], info["mupdf"], plat or "?", len(ref), lock["wheel"]))
    return {"lock": lock, "natives": ref}


# ==========================================================================================================
# Programm bauen
# ==========================================================================================================
SERVICE_SCRIPT = ROOT / "pdf_service.py"
SERVICE_DIRNAME = "PDF-Editor-Dienst"                  # = sandbox.SERVICE_DIR
SERVICE_MODULES = ("service", "engine", "boxes", "textengine", "formula", "textblocks", "formats", "protocol",
                   "ipc", "geom", "sandbox", "security", "fonts", "fontTools.subset", "pymupdf")
GUI_HIDDEN = ("client", "ipc", "protocol", "geom", "sandbox", "fonts", "dialogs", "theme", "security",
              "protectedview")              # ab 2.0.2: geschützte Ansicht
GUI_EXCLUDE_ENGINE = ("pymupdf", "fitz", "mupdf", "engine", "service", "boxes", "textengine", "formula", "textblocks",
                      "formats", "fontTools")
GUI_EXCLUDE_QT = ("PySide6.QtNetwork", "PySide6.QtWebEngineCore", "PySide6.QtSvg", "PySide6.QtSvgWidgets",
                  "PySide6.QtXml", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtSql")
SERVICE_EXCLUDE_GUI = ("PySide6", "shiboken6", "dialogs", "theme", "pdf_editor", "client")
# ab 2.1.1: Kommandozeile der Engine (pymupdf/__main__.py: extract_objects, embedded_get) – nie gebraucht, CVE-2026-82035
ENGINE_CLI_EXCLUDE = ("pymupdf.__main__", "fitz.__main__")
_ENGINE_CLI_PKGS = ("pymupdf", "fitz")
# __main__.py, __main__.pyc/.pyo, __main__.cpython-314.pyc, __main__.cpython-314.opt-1.pyc …
_ENGINE_CLI_NAME = re.compile(r"^__main__(\.[a-z0-9_-]+)*\.py[cow]?$", re.I)


def is_engine_cli_path(rel):
    """
    Ab 2.1.2: Gehört die Datei (relativer Pfad, / oder \\) zur Engine-Kommandozeile (CVE-2026-82035)?
    Erkennt pymupdf/__main__.py, fitz/__main__.py und ihre übersetzten Fassungen – auch in __pycache__
    (2.1.1 übersah pymupdf/__pycache__/__main__.cpython-314.pyc: der reguläre Ausdruck verlangte __main__ direkt im
    Paketordner).
    """
    parts = [x for x in re.split(r"[/\\]+", str(rel)) if x]
    if len(parts) < 2 or not _ENGINE_CLI_NAME.match(parts[-1]):
        return False
    if parts[-2].lower() == "__pycache__":
        return len(parts) >= 3 and parts[-3].lower() in _ENGINE_CLI_PKGS
    return parts[-2].lower() in _ENGINE_CLI_PKGS


def archive_cli_modules(exe):
    """
    Ab 2.1.2: Module der Engine-Kommandozeile im PyInstaller-Archiv einer Programmdatei (PYZ, nicht als Datei
    sichtbar). Rückgabe: Liste der gefundenen Modulnamen. Nicht lesbares Archiv -> RuntimeError (fail-closed: der
    Aufrufer bricht den Bau ab, statt «nicht gefunden» anzunehmen).
    """
    from PyInstaller.archive.readers import pkg_archive_contents
    try:
        names = pkg_archive_contents(str(exe), recursive=True)
    except Exception as ex:
        raise RuntimeError("PyInstaller-Archiv von %s nicht lesbar (%s)" % (exe, type(ex).__name__))
    return sorted({n for n in names if n in ENGINE_CLI_EXCLUDE or is_engine_cli_path(n.replace(".", "/") + ".py")})


def release_cli_problems(names):
    """Ab 2.1.2: Fundstellen der Engine-Kommandozeile in einer Liste von Paketpfaden (Programmordner, Linux-Paket)."""
    return ["Engine-Kommandozeile im Paket (CVE-2026-82035): " + n for n in names if is_engine_cli_path(n)]
NETWORK_EXCLUDES = ("tkinter", "urllib.request", "http.client", "ftplib", "smtplib", "ssl", "_ssl")


def _pyinstaller(script, name, distpath, workpath, version, hidden=(), exclude=()):
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
           "--name", name, "--icon", str(ICON), "--noupx",
           "--distpath", str(distpath), "--workpath", str(workpath), "--specpath", str(BUILD)]
    for m in hidden:
        cmd += ["--hidden-import", m]
    for m in exclude:
        cmd += ["--exclude-module", m]
    if sys.platform == "win32":
        cmd += ["--version-file", str(write_version_file(version))]
    cmd.append(str(script))
    subprocess.run(cmd, check=True, cwd=ROOT)


def service_dir(appdir):
    return appdir / SERVICE_DIRNAME


def build_app(version):
    """
    Zwei getrennte Programmdateien (ab 2.0):
      dist\\PDF-Editor\\PDF-Editor.exe                                 Oberfläche: Qt, KEINE PDF-Engine
      dist\\PDF-Editor\\PDF-Editor-Dienst\\PDF-Editor-Dienst.exe       PDF-Dienst: PDF-Engine, KEIN Qt (Sandbox)
    So lädt der Dienst nie Qt (die PyInstaller-Laufzeithooks für PySide6 laden Qt in JEDEM Prozess einer EXE, die
    PySide6 enthält) und die Oberfläche kann die Engine nicht einmal versehentlich laden.
    """
    step("Programm bauen (Version %s): Oberfläche" % version)
    shutil.rmtree(DIST / NAME, ignore_errors=True)
    _pyinstaller(APP, NAME, DIST, BUILD / "pyi", version, hidden=GUI_HIDDEN,
                 exclude=GUI_EXCLUDE_ENGINE + GUI_EXCLUDE_QT + NETWORK_EXCLUDES)
    appdir = DIST / NAME
    step("Programm bauen (Version %s): PDF-Dienst" % version)
    _pyinstaller(SERVICE_SCRIPT, SERVICE_DIRNAME, appdir, BUILD / "pyi-dienst", version,
                 hidden=SERVICE_MODULES, exclude=SERVICE_EXCLUDE_GUI + NETWORK_EXCLUDES + ENGINE_CLI_EXCLUDE)
    prune(appdir)
    service_msvc_runtime(service_dir(appdir))
    exe = appdir / (NAME + (".exe" if sys.platform == "win32" else ""))
    sexe = service_dir(appdir) / (SERVICE_DIRNAME + (".exe" if sys.platform == "win32" else ""))
    for f in (exe, sexe):
        if not f.exists():
            sys.exit("[FEHLER] %s wurde nicht erzeugt." % f)
    if sys.platform == "win32":
        for f in (exe, sexe):
            sign_file(f)
    # ab 2.0.1: DLL-Positivlisten (relativer Pfad + SHA-256) je Anwendung – NACH allen Änderungen an Dateien
    import dllguard
    n_gui = dllguard.write_manifest(str(appdir), NAME, exclude_dirs=(SERVICE_DIRNAME,))
    n_svc = dllguard.write_manifest(str(service_dir(appdir)), SERVICE_DIRNAME)
    print("DLL-Positivlisten: Oberfläche %d, PDF-Dienst %d Bibliotheken" % (n_gui, n_svc))
    verify_bundle(appdir)
    inventory = binary_inventory(appdir)
    write_sbom(appdir, version, inventory=inventory, cve_report=CVE_REPORT)
    write_file_inventory(appdir, version)
    print("OK:", exe)
    print("OK:", sexe)


def _vs_install_for_engine():
    """Visual-Studio-Installation, mit der die Engine gebaut wurde (Lock: toolchain.devenv), sonst VS 2022."""
    tc = ((ENGINE or {}).get("lock") or {}).get("toolchain") or {}
    if tc.get("devenv"):
        return Path(tc["devenv"]).parents[2]           # ...\Common7\IDE\devenv.com -> Installationsordner
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / \
        "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if vswhere.is_file():
        r = subprocess.run([str(vswhere), "-products", "*", "-version", "[17.0,18.0)", "-requires",
                            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                           capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if line.strip() and Path(line.strip()).is_dir():
                return Path(line.strip())
    return None


def _ms_signed(paths):
    """Authenticode-Signatur gültig und von Microsoft (PowerShell Get-AuthenticodeSignature)."""
    quoted = ",".join("'%s'" % str(p).replace("'", "''") for p in paths)
    ps = ("$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
          "foreach ($f in @(%s)) { $s = Get-AuthenticodeSignature -LiteralPath $f; "
          "$subj = if ($s.SignerCertificate) { $s.SignerCertificate.Subject } else { '' }; "
          "'{0}|{1}|{2}' -f $s.Status, $subj, $f }" % quoted)
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out, err = (r.stdout or ""), (r.stderr or "")
    lines = [l for l in out.splitlines() if "|" in l]
    if r.returncode != 0 or len(lines) != len(paths):
        return ["Signaturprüfung nicht möglich (Exitcode %s): %s" % (r.returncode, (err.strip() or out.strip())[:400])]
    bad = []
    for line in lines:
        status, subj, f = line.split("|", 2)
        if status.strip() != "Valid" or "O=Microsoft Corporation" not in subj:
            bad.append("%s: %s / %s" % (f, status, subj or "(nicht signiert)"))
    return bad


def service_msvc_runtime(sdir):
    r"""
    Windows, PDF-Dienst: Microsoft-C++-Laufzeit definiert bereitstellen.
    PyInstaller findet für die Engine (msvcp140.dll) die Kopie im PySide6-Paket der Build-Umgebung und legt sie
    samt vcruntime140*.dll unter _internal\PySide6\ ab – Qt-Ordner im Dienst sind verboten, und diese Kopien
    liegen nicht im DLL-Suchpfad. Stattdessen: die Laufzeit aus dem Redist-Ordner GENAU der Visual-Studio-
    Installation, mit der die Engine gebaut wurde (mindestens so neu wie deren Compiler, wie von Microsoft
    für App-lokale Bereitstellung verlangt), Microsoft-Signatur geprüft, direkt in _internal\. Der Ordner
    PySide6\ wird nur entfernt, wenn er ausschliesslich Laufzeit-DLLs enthält (sonst Abbruch).
    """
    if sys.platform != "win32":
        return
    internal = sdir / "_internal"
    needed = {n.lower() for n in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")}
    for qd in ("PySide6", "shiboken6"):
        d = internal / qd
        if not d.exists():
            continue
        files = [f for f in d.rglob("*") if f.is_file()]
        other = [str(f.relative_to(sdir)) for f in files if not MSVC_RUNTIME.match(f.name)]
        if other:
            sys.exit("[FEHLER] Qt-Bestandteile im PDF-Dienst: %s" % ", ".join(other[:10]))
        needed |= {f.name.lower() for f in files}
        shutil.rmtree(d)
    needed |= {f.name.lower() for f in internal.iterdir() if f.is_file() and MSVC_RUNTIME.match(f.name)
               and not f.name.lower().startswith(("api-ms-win-", "ucrtbase"))}
    vs = _vs_install_for_engine()
    crts = sorted((vs / "VC" / "Redist" / "MSVC").glob("*/x64/Microsoft.VC14*.CRT") if vs else [],
                  key=lambda p: [int(x) if x.isdigit() else 0 for x in p.parents[1].name.split(".")])
    if not crts:
        sys.exit("[FEHLER] C++-Laufzeit (VC\\Redist\\MSVC\\...\\x64\\Microsoft.VC14x.CRT) in %s nicht gefunden." % vs)
    crt = crts[-1]
    have = {f.name.lower(): f for f in crt.iterdir() if f.is_file()}
    missing = sorted(needed - set(have))
    if missing:
        sys.exit("[FEHLER] Im Redist-Ordner %s fehlen: %s" % (crt, ", ".join(missing)))
    src = [have[n] for n in sorted(needed)]
    bad = _ms_signed(src)
    if bad:
        sys.exit("[FEHLER] C++-Laufzeit nicht gültig von Microsoft signiert:\n  " + "\n  ".join(bad))
    for f in src:
        for old in internal.iterdir():
            if old.is_file() and old.name.lower() == f.name.lower():
                old.unlink()
        shutil.copy2(f, internal / f.name)
    print("PDF-Dienst: C++-Laufzeit aus %s (%s), Microsoft-Signatur geprüft" % (crt, ", ".join(p.name for p in src)))


FORBIDDEN_BUNDLE = ("qt6network", "qtnetwork.", "qopensslbackend", "qschannelbackend", "qcertonlybackend",
                    "qtwebengine", "qt6webengine",
                    # Qt-Module mit bekannten Lücken, die das Programm nicht braucht (cve_review.json)
                    "qt6xml", "qtxml.",
                    "qt6httpserver", "qt6websockets", "qt63d", "qt6core5compat", "qt6coap", "qt6qml", "qt6quick",
                    "qt6pdf", "qtpdf.", "qt6sql", "qt6designer", "qt6virtualkeyboard", "qt6lottie", "opengl32sw",
                    "qt6multimedia", "qtmultimedia.",                       # ab 2.0.1 (CVE-2026-118968)
                    # 2.0: Die Oberfläche dekodiert keine fremden Bilder/SVG mehr (macht der PDF-Dienst) –
                    # SVG- und Bildformat-Plugins werden nicht gebraucht
                    "qt6svg", "qtsvg.", "qsvg", "qjpeg", "qgif", "qtiff", "qwebp", "qico", "qicns", "qtga",
                    "qwbmp", "qpdf.",
                    # OpenSSL darf nicht im Programm sein (kein Netzwerk/TLS)
                    "libssl", "libcrypto")
# Qt-Plugins: nur diese dürfen ins Programm (alles andere entfernt prune(), verify_bundle() bricht sonst ab).
# Stil: Fusion ist in Qt6Widgets eingebaut. Bildformate: nur die in Qt6Gui eingebauten (für selbst erzeugte
# PNG-Grafiken und die Zwischenablage). Nicht-Windows-Builds (nur Tests): Plattform-Plugins bleiben erlaubt.
PLUGIN_ALLOW = {"platforms": {"qwindows"}}
PLUGIN_ALLOW_NONWIN_DIRS = {"platforms", "platformthemes", "platforminputcontexts", "xcbglintegrations",
                            "egldeviceintegrations", "wayland-decoration-client", "wayland-graphics-integration-client",
                            "wayland-shell-integration"}
QT_IMAGE_FORMATS_ALLOWED = {"bmp", "png", "pbm", "pgm", "ppm", "xbm", "xpm"}
QT_MODULES_ALLOWED = {"QtCore", "QtGui", "QtWidgets", "QtPrintSupport"}
SECRET_SUFFIXES = (".pfx", ".p12", ".pem", ".key", ".snk", ".jks")


def grant_appcontainer_access(appdir):
    """
    Windows: Der PDF-Dienst läuft im AppContainer und braucht Lese-/Ausführrechte auf den Programmordner
    («ALLE ANWENDUNGSPAKETE», wie Program Files). Das Setup setzt dasselbe Recht im Installationsordner.
    """
    if sys.platform != "win32":
        return
    sids = [APPCONTAINER_ALL_PACKAGES] + ([APPCONTAINER_ALL_RESTRICTED] if lpac_enabled() else [])
    for sid in sids:          # nur Lesen/Ausführen; mit LPAC zusätzlich für eingeschränkte Pakete (sonst nicht)
        subprocess.run(["icacls", str(appdir), "/grant", "%s:(OI)(CI)(RX)" % sid, "/T", "/Q"],
                       check=True, stdout=subprocess.DEVNULL)


def verify_bundle(appdir):
    """Sicherheitsprüfung des gebauten Programms (Abbruch bei Fund)."""
    step("Programm prüfen (Bestandteile, Engine, Sandbox-Selbsttest)")
    bad = []
    for f in appdir.rglob("*"):
        n = f.name.lower()
        if f.is_file() and (any(x in n for x in FORBIDDEN_BUNDLE) or n.endswith(SECRET_SUFFIXES)):
            bad.append(str(f.relative_to(appdir)))
    bad += ["Qt-Plugin ausserhalb der Positivliste: " + p for p in unexpected_plugins(appdir)]
    bad += ["Engine-Kommandozeile im Programm (CVE-2026-82035): " + str(f.relative_to(appdir))
            for f in appdir.rglob("*") if f.is_file() and is_engine_cli_path(f.relative_to(appdir))]
    sexe = service_dir(appdir) / (SERVICE_DIRNAME + (".exe" if sys.platform == "win32" else ""))
    try:                                         # ab 2.1.2: auch im Modul-Archiv der Dienst-Programmdatei
        bad += ["Engine-Kommandozeile im Modul-Archiv des Dienstes (CVE-2026-82035): " + m
                for m in archive_cli_modules(sexe)]
    except RuntimeError as ex:
        bad.append(str(ex))
    bad += engine_bundle_problems(appdir)
    bad += separation_problems(appdir)
    if bad:
        sys.exit("[FEHLER] Unerwartete oder abweichende Bestandteile im Programm:\n  " + "\n  ".join(bad[:30]))
    exe = appdir / (NAME + (".exe" if sys.platform == "win32" else ""))
    if not exe.exists():
        sys.exit("[FEHLER] Programmdatei fehlt: %s" % exe)
    grant_appcontainer_access(appdir)
    flags = 0x08000000 if sys.platform == "win32" else 0
    try:
        proc = subprocess.run([str(exe), "--selftest-security"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=300, creationflags=flags)
        st = json.loads(proc.stdout.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception as ex:
        sys.exit("[FEHLER] Sicherheits-Selbsttest des fertigen Programms nicht möglich: %s" % ex)
    problems = selftest_problems(st, ENGINE)
    if problems:
        sys.exit("[FEHLER] Sicherheits-Selbsttest des fertigen Programms fehlgeschlagen:\n  " + "\n  ".join(problems)
                 + "\n(Details: %s --sandbox-diagnose)" % exe.name)
    svc = st["service"][0]
    print("PDF-Dienst in der Sandbox gestartet: %s, %d innere + %d äussere Prüfungen bestanden; MuPDF %s, "
          "JavaScript nicht eingebaut, Signier-Funktionen gesperrt (%d), PDFED-001/-002 wirksam."
          % (svc["level"], len(svc["inner"]), len(svc["outer"]), svc["engine"]["mupdf"],
             svc["engine"]["signing_blocked"]))
    print("Oberfläche: PDF-Engine nicht geladen; Qt %s, Bildleser %s, Module %s."
          % (st.get("qt"), ", ".join(st.get("image_formats") or []), ", ".join(st.get("qt_modules") or [])))
    if st.get("importable"):
        print("Hinweis: im Programm vorhanden, aber nicht geladen: %s" % ", ".join(st["importable"]))
    if st.get("builtin_network"):
        print("Hinweis: fest im Python-Interpreter übersetzt (nicht entfernbar): %s – Netzwerk ist zur Laufzeit "
              "gesperrt; für Windows-Builds python.org-Python verwenden." % ", ".join(st["builtin_network"]))


def selftest_problems(st, engine, windows=None):
    """Auswertung von --selftest-security (auch in tests/qt_test.py geprüft)."""
    p = []
    if st.get("network_failures"):
        p.append("Netzwerksperre unvollständig: %s" % st["network_failures"])
    if st.get("forbidden_loaded"):
        p.append("Netzwerk-/TLS-Module geladen: %s" % st["forbidden_loaded"])
    if st.get("engine_in_gui") or st.get("engine_in_gui_after"):
        p.append("Die Oberfläche hat die PDF-Engine geladen: %s" % (st.get("engine_in_gui") or st.get("engine_in_gui_after")))
    hard = [m for m in st.get("importable") or [] if m in ("PySide6.QtNetwork", "http.client", "urllib.request",
                                                          "ftplib", "smtplib", "ssl", "_ssl", "PySide6.QtSvg",
                                                          "PySide6.QtXml")]
    if hard:
        p.append("Nicht erlaubte Module im Programm enthalten: %s" % ", ".join(hard))
    if st.get("builtin_network") and "_ssl" in st["builtin_network"] and (windows if windows is not None
                                                                           else sys.platform == "win32"):
        p.append("TLS-Modul fest im Python-Interpreter übersetzt: %s (python.org-Python verwenden)"
                 % ", ".join(st["builtin_network"]))
    extra = sorted(set(st.get("image_formats") or ["?"]) - QT_IMAGE_FORMATS_ALLOWED)
    if extra:
        p.append("Unerwartete Qt-Bildleser: %s" % ", ".join(extra))
    bad_mods = [m for m in st.get("qt_modules") or [] if m.split(".")[1] not in QT_MODULES_ALLOWED]
    if bad_mods:
        p.append("Unerwartete Qt-Module geladen: %s" % ", ".join(bad_mods))
    # ab 2.0.1: sichere DLL-Suchreihenfolge, Positivliste der Oberfläche, widerspruchsfreie Grenzen
    if not (st.get("dll_search") or [False])[0]:
        p.append("Sichere DLL-Suchreihenfolge nicht gesetzt: %s" % (st.get("dll_search") or ["-", "fehlt"])[1])
    if not (st.get("image_load") or [False])[0]:       # ab 2.0.2
        p.append("DLL-Laderichtlinie der Oberfläche nicht gesetzt: %s" % (st.get("image_load") or ["-", "fehlt"])[1])
    dg = st.get("dll_gui") or {}
    if not dg.get("ok") or not dg.get("manifest"):
        p.append("DLL-Positivliste der Oberfläche nicht bestanden: %s" % (dg.get("violations") or "Liste fehlt"))
    if st.get("limits_problems") is None or st.get("limits_problems"):
        p.append("Ressourcengrenzen widersprüchlich: %s" % st.get("limits_problems"))
    svc = (st.get("service") or [{}])[0]
    if not svc.get("ok"):
        p.append("PDF-Dienst startet nicht in der Sandbox: %s" % svc.get("error"))
        return p
    if not any("Positivliste" in c[0] for c in svc.get("inner") or []):
        p.append("PDF-Dienst meldet keine Prüfung der DLL-Positivliste")
    # ab 2.1.0 Linux: das fertige Programm verlangt die volle Stufe (mit cgroup v2) – die Entwicklungsstufe ohne cgroup
    # gibt es im fertigen Programm nicht (sandbox.dev_no_cgroup ist dort immer False)
    want_level = "windows-appcontainer" if (windows if windows is not None else sys.platform == "win32") \
        else "linux-namespaces-seccomp"
    if svc.get("level") != want_level:
        p.append("Sandbox-Stufe %s statt %s" % (svc.get("level"), want_level))
    failed = [c for c in (svc.get("inner") or []) + (svc.get("outer") or []) if not c[1]]
    if failed or not svc.get("inner") or not svc.get("outer"):
        p.append("Sandbox-Prüfungen nicht bestanden: %s" % failed)
    eng = svc.get("engine") or {}
    if eng.get("js_compiled") is not False:
        p.append("PDF-JavaScript in der Engine eingebaut")
    if not eng.get("redaction_position_ok"):
        p.append("Korrektur PDFED-001 im fertigen Programm nicht wirksam")
    if not eng.get("rotated_text_ok"):
        p.append("Korrektur PDFED-002 im fertigen Programm nicht wirksam (gedrehter Text)")
    if not eng.get("signing_blocked"):
        p.append("Signier-Funktionen der Engine nicht gesperrt")
    if engine and eng.get("mupdf") != engine["lock"]["mupdf"]["version"]:
        p.append("MuPDF %s im Programm statt %s (Lock)" % (eng.get("mupdf"), engine["lock"]["mupdf"]["version"]))
    return p


QT_FILE = re.compile(r"(^|[/\\])(pyside6|shiboken6)([/\\]|$)|(^|[/\\])(lib)?qt6\w*\.(dll|so)", re.I)
ENGINE_FILE = re.compile(r"(^|[/\\])(pymupdf|fitz|fonttools)([/\\]|$)|mupdf", re.I)


def separation_problems(appdir):
    """Oberfläche ohne PDF-Engine, Dienst ohne Qt (Dateien im jeweiligen Teil des Programms)."""
    bad = []
    sdir = service_dir(appdir)
    if not sdir.is_dir():
        return ["PDF-Dienst fehlt im Programm (%s)" % SERVICE_DIRNAME]
    for f in appdir.rglob("*"):
        if not f.is_file():
            continue
        rel = str(f.relative_to(appdir)).replace("\\", "/")
        in_service = sdir in f.parents
        if in_service and QT_FILE.search(rel[len(SERVICE_DIRNAME) + 1:]):
            bad.append("Qt im PDF-Dienst: %s" % rel)
        if not in_service and ENGINE_FILE.search(rel):
            bad.append("PDF-Engine in der Oberfläche: %s" % rel)
    return bad[:20]


def engine_bundle_problems(appdir):
    """Engine-Bibliotheken im PDF-Dienst == geprüftes Wheel; keine weitere MuPDF-Kopie."""
    if ENGINE is None:
        return [] if not RELEASE else ["Engine nicht geprüft (engine-build.lock.json fehlt)"]
    ref = ENGINE["natives"]
    found = {}
    bad = []
    root = service_dir(appdir).resolve()
    for f in service_dir(appdir).rglob("*"):
        if not f.is_file():
            continue
        if f.is_symlink():                               # Linux-Build: Verweis auf die Datei im Engine-Ordner
            target = f.resolve()
            if root not in target.parents or not target.is_file():
                bad.append("Verweis zeigt aus dem Programmordner heraus: %s" % f.relative_to(appdir))
            continue
        n = f.name.lower()
        if n in ref:
            found.setdefault(n, []).append(f)
        elif "mupdf" in n and ENGINE_NATIVE.search(n):
            bad.append("Unbekannte MuPDF-Bibliothek im PDF-Dienst: %s" % f.relative_to(service_dir(appdir)))
    for n, h in ref.items():
        if n not in found:
            bad.append("Engine-Bibliothek fehlt im PDF-Dienst: %s" % n)
        for f in found.get(n, []):
            if sha256_file(f) != h:
                bad.append("%s weicht vom geprüften Engine-Wheel ab" % f.relative_to(service_dir(appdir)))
        if len(found.get(n, [])) > 1:
            bad.append("Engine-Bibliothek %s mehrfach im PDF-Dienst" % n)
    return bad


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
        if f.is_file() and is_engine_cli_path(f.relative_to(appdir)):       # ab 2.1.1: CVE-2026-82035 (2.1.2: inkl. .pyc)
            f.unlink()
            removed.append(str(f.relative_to(appdir)))
            continue
        n = f.name.lower()
        if f.is_file() and any(x in n for x in FORBIDDEN_BUNDLE) and n.endswith((".dll", ".pyd", ".so", ".pyi")) \
                or (f.is_file() and ".so." in n and any(x in n for x in FORBIDDEN_BUNDLE)):
            f.unlink()
            removed.append(str(f.relative_to(appdir)))
    if removed:
        print("Entfernt (nicht benötigt): %d Dateien, z. B. %s" % (len(removed), ", ".join(removed[:8])))
    return removed


# ==========================================================================================================
# Signatur
# ==========================================================================================================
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


# ==========================================================================================================
# Bibliotheken: Versionen, Herkunft, Zuordnung
# ==========================================================================================================
QT_LIB = re.compile(r"^(lib)?qt6core(\.so\.6|\.dll)$", re.I)
PY_LIB = re.compile(r"^(lib)?python3\.?\d+(\.dll|\.so(\.[\d.]+)?)$", re.I)
QT_ANY_DLL = re.compile(r"^qt6\w*\.dll$", re.I)
NATIVE = re.compile(r"(\.dll|\.pyd|\.exe|\.so(\.[\d.]+)?)$", re.I)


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
    """Windows-Bundle: Jede DLL/PYD, die eine Qt-/PySide-Bibliothek importiert, muss sie im Programm finden."""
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
    """SHA-256 aller Bibliotheken der installierten Pakete PySide6/shiboken6 (Build-Umgebung)."""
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
                ref[(pkg + "/" + str(f.relative_to(base))).replace("\\", "/").lower()] = sha256_file(f)
    return ref


def hash_mismatches(inv, ref):
    """Bibliotheken aus PySide6/shiboken6 im Programm, die nicht byte-gleich mit der Build-Umgebung sind."""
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


STDLIB_EXT = re.compile(r"^(_[a-z0-9_]+|select|unicodedata|pyexpat|winsound|_overlapped)"
                        r"(\.cp\d+-win_amd64|\.cpython-\d+[\w-]*)?\.(pyd|so)$", re.I)
PY_RUNTIME_LIBS = re.compile(r"^(python3\d*\.dll|python3\.dll|libpython3[\d.]*\.so[\d.]*|libffi[-\w.]*\.(dll|so[\d.]*)|"
                             r"sqlite3\.dll|libz\.so[\d.]*|libexpat\.so[\d.]*|libbz2\.so[\d.]*|liblzma\.so[\d.]*|"
                             r"libmpdec\.so[\d.]*|libuuid\.so[\d.]*|libcrypt\.so[\d.]*|libreadline\.so[\d.]*|"
                             r"libtinfo\.so[\d.]*|libncursesw?\.so[\d.]*|libgdbm[\w.]*\.so[\d.]*)$", re.I)
MSVC_RUNTIME = re.compile(r"^(vcruntime140(_1)?|msvcp140(_\d+|_codecvt_ids|_atomic_wait)?|concrt140|"
                          r"ucrtbase|api-ms-win-[\w-]+)\.dll$", re.I)
LINUX_SYSTEM = re.compile(r"^(libstdc\+\+|libgcc_s|libc|libm|libdl|libpthread|librt|libGL|libEGL|libX\w*|libxcb[\w-]*|"
                          r"libxkbcommon[\w-]*|libfontconfig|libfreetype|libglib-2\.0|libgthread-2\.0|libgobject-2\.0|"
                          r"libdbus-1|libsystemd|libgssapi_krb5|libkrb5\w*|libk5crypto|libcom_err|libkeyutils|libpng\d*|"
                          r"libharfbuzz|libgraphite2|libbrotli\w*|libpcre2[\w-]*|libicu\w+|libzstd|libcap|libgcrypt|"
                          r"liblz4|libgpg-error|libmd|libbsd|libXau|libXdmcp|libuuid|libdouble-conversion|"
                          r"libwayland[\w-]*|libffi|libexpat|libz|libbz2|liblzma)\.so[\d.]*$", re.I)


def classify(rel):
    """Bundle-Datei -> Bestandteil (für SBOM und die Prüfung auf unbekannte native Dateien)."""
    low = rel.replace("\\", "/").lower()
    n = low.rsplit("/", 1)[-1]
    if "/pymupdf/" in "/" + low or "mupdf" in n:
        return "PyMuPDF/MuPDF (gehärtet)"
    if "/pyside6/" in "/" + low or "/shiboken6/" in "/" + low or n.startswith(("qt6", "libqt6", "pyside6", "shiboken6")):
        return "Qt/PySide6"
    if "/fonttools/" in "/" + low:
        return "fontTools"
    if n in (NAME.lower() + ".exe", NAME.lower()):
        return "PDF Editor (PyInstaller-Startprogramm, Oberfläche)"
    if n in (SERVICE_DIRNAME.lower() + ".exe", SERVICE_DIRNAME.lower()):
        return "PDF Editor (PyInstaller-Startprogramm, PDF-Dienst)"
    if MSVC_RUNTIME.match(n):
        return "Microsoft Visual C++ / UCRT-Laufzeit"
    if PY_LIB.match(n) or PY_RUNTIME_LIBS.match(n) or STDLIB_EXT.match(n) or "/lib-dynload/" in low:
        return "Python-Laufzeit"
    if sys.platform != "win32" and (LINUX_SYSTEM.match(n) or re.match(r"^lib[\w+.-]*\.so(\.[\d.]+)?$", n)):
        return "Linux-Systembibliothek (nur Test-Build)"
    return None


def binary_inventory(appdir):
    """Alle nativen Dateien mit SHA-256, Dateiversion (Windows) und Zuordnung. Prüft Versionsmischungen,
    fehlende Qt-Abhängigkeiten und unbekannte native Dateien (Release: Abbruch)."""
    import platform
    step("Bibliotheken im Programm prüfen (Versionen, Abhängigkeiten, Zuordnung)")
    try:
        from PySide6 import QtCore
        qt = QtCore.qVersion()
    except Exception:
        qt = None
    py = platform.python_version()
    inv = []
    for f in sorted(appdir.rglob("*")):
        if not f.is_file() or not NATIVE.search(f.name):
            continue
        rel = str(f.relative_to(appdir)).replace("\\", "/")
        item = {"file": rel, "sha256": sha256_file(f), "component": classify(rel)}
        if sys.platform == "win32":
            item["file_version"] = _pe_version(f)
        inv.append(item)
    bad = inventory_problems(inv, qt, py) + hash_mismatches(inv, reference_hashes())
    if sys.platform == "win32":
        bad += missing_qt_dependencies(appdir)
    if bad:
        sys.exit("[FEHLER] Unerwartete Bibliotheksversionen oder fehlende Bibliotheken im Programm:\n  "
                 + "\n  ".join(bad))
    unknown = [i["file"] for i in inv if not i["component"]]
    if unknown:
        msg = "Native Dateien ohne bekannte Herkunft (ungelöstes Risiko): " + ", ".join(unknown[:15])
        if RELEASE:
            sys.exit("[ABBRUCH] " + msg)
        print("WARNUNG: " + msg)
    print("%d native Dateien erfasst (Qt %s, Python %s), %d ohne Zuordnung." % (len(inv), qt, py, len(unknown)))
    return inv


# ==========================================================================================================
# CVE-Prüfung
# ==========================================================================================================
def run_cve_check():
    """CVE-Prüfung vor dem Bauen (cve_check.py). Ein unvollständiger Scan gilt nie als Erfolg."""
    import cve_check
    step("CVE-Prüfung (native Bestandteile + Python-Pakete)")
    offline = "--cve-offline" in sys.argv
    if offline:
        print("Hinweis: --cve-offline – keine Abfrage bei pypi.org.")
    try:
        rep = cve_check.run(release=RELEASE, online=not offline,
                            engine_lock=ENGINE["lock"] if ENGINE else cve_check.load_engine_lock())
    except cve_check.CveCheckError as ex:
        sys.exit("[FEHLER] CVE-Prüfung nicht möglich: %s" % ex)
    print(cve_check.format_report(rep))
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "cve-report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str),
                                           encoding="utf-8")
    if rep["blocked"]:
        sys.exit("[ABBRUCH] Release blockiert: offene kritische/hohe/unbekannte Lücken ohne gültige Ausnahme, "
                 "ungültige Ausnahmen oder unvollständige Prüfung (Details oben, output\\cve-report.json).")
    if cve_check.exit_code(rep) != 0:
        print("WARNUNG: Prüfung UNVOLLSTÄNDIG bzw. mit offenen Punkten – für einen Release müssten diese erst "
              "behoben oder begründet werden (dieser Build ist KEIN geprüfter Release).")
    return rep


# ==========================================================================================================
# Update-Prüfung (nur Hinweis)
# ==========================================================================================================
def run_update_check():
    """Neuere Versionen der Bestandteile melden (update_check.py). Ändert nichts, bricht den Build nie ab."""
    if "--no-update-check" in sys.argv:
        print("Hinweis: --no-update-check – keine Update-Prüfung.")
        return None
    step("Update-Prüfung (neuere Versionen der Bestandteile – nur Hinweis, es wird nichts geändert)")
    try:
        import update_check
        rep = update_check.run(online="--cve-offline" not in sys.argv,
                               engine_lock=ENGINE["lock"] if ENGINE else None)
        print(update_check.format_report(rep))
        OUTPUT.mkdir(exist_ok=True)
        (OUTPUT / "update-report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False),
                                                  encoding="utf-8")
        return rep
    except Exception as ex:                       # Hinweis-Funktion: nie Grund für einen Abbruch
        print("Update-Prüfung nicht möglich (%s: %s) – Versionen NICHT geprüft." % (type(ex).__name__, ex))
        return None


# ==========================================================================================================
# SBOM und Dateiliste
# ==========================================================================================================
def python_runtime_components():
    """Versionen der in Python eingebauten Bibliotheken (soweit von Python selbst auslesbar)."""
    import platform
    out = [{"name": "CPython", "version": platform.python_version(), "license": "PSF-2.0"}]
    try:
        import zlib
        out.append({"name": "zlib (Python)", "version": zlib.ZLIB_RUNTIME_VERSION, "license": "Zlib"})
    except Exception:
        pass
    try:
        import pyexpat
        out.append({"name": "expat (Python)", "version": pyexpat.EXPAT_VERSION.replace("expat_", ""),
                    "license": "MIT"})
    except Exception:
        pass
    for name, mod in (("libffi (Python)", "_ctypes"), ("bzip2 (Python)", "_bz2"), ("liblzma (Python)", "_lzma"),
                      ("mpdecimal (Python)", "_decimal")):
        try:
            m = __import__(mod)
            ver = getattr(m, "__libmpdec_version__", None) if mod == "_decimal" else None
            out.append({"name": name, "version": ver, "license": None})
        except Exception:
            pass
    return out


def write_sbom(appdir, version, inventory=None, cve_report=None):
    """
    Stückliste (SBOM, CycloneDX 1.5) des fertigen Programms: Python-Pakete, die gehärtete PDF-Engine mit allen
    eingebauten Fremdbibliotheken (aus engine-build.lock.json, Commit/Version/Lizenz/gelinkt), Qt mit den
    mitgebrachten Fremdbibliotheken, Python-Laufzeit, CVE-Befunde und jede Datei mit SHA-256 und Zuordnung.
    """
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
    for work, nm in ((BUILD / "pyi", NAME), (BUILD / "pyi-dienst", SERVICE_DIRNAME)):
        for toc in ("PYZ-00.toc", "COLLECT-00.toc"):
            f = work / nm / toc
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
    lock = ENGINE["lock"] if ENGINE else load_engine_lock()
    for dist in sorted(metadata.distributions(), key=lambda d: (d.metadata["Name"] or "").lower()):
        name = dist.metadata["Name"] or "?"
        key = name.lower().replace("_", "-")
        inside = bundled(dist) if tocs else None
        c = {"type": "library", "name": name, "version": dist.version, "bom-ref": "py:%s" % key,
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
        if key == "pymupdf" and lock:
            c["purl"] = "pkg:pypi/pymupdf@%s" % dist.version
            c["description"] = ("Gehärtet selbst gebaut (tools/build_pymupdf.py) aus sdist SHA-256 %s, Wheel %s "
                                "SHA-256 %s" % (lock["pymupdf"].get("sdist_sha256"), lock["wheel"],
                                                lock["wheel_sha256"]))
        comps.append(c)
    if lock:
        mu = lock["mupdf"]
        comps.append({"type": "library", "name": "MuPDF", "version": mu["version"], "bom-ref": "native:mupdf",
                      "purl": "pkg:github/ArtifexSoftware/mupdf@%s" % mu["commit"],
                      "licenses": [{"license": {"id": "AGPL-3.0-or-later"}}],
                      "description": "PDF-Engine im PDF-Dienst; Härtung: %s; lokale Korrekturen: %s; enthaltene "
                                     "Sicherheitskorrekturen: %s" % (
                                         ", ".join(mu.get("hardening", [])),
                                         ", ".join("%s (%s)" % kv for kv in (mu.get("patches") or {}).items()),
                                         ", ".join("%s %s" % (k[:12], v) for k, v in
                                                   (mu.get("required_fixes") or {}).items()))})
        for t in lock.get("thirdparty", []):
            c = {"type": "library", "name": t["name"], "version": t["version"],
                 "bom-ref": "native:%s" % t["path"].rsplit("/", 1)[-1],
                 "scope": "required" if t["linked"] else "excluded",
                 "description": "in MuPDF eingebaut" if t["linked"] else
                                "Quelle vorhanden, aber NICHT eingebaut (Build-Konfiguration)"}
            if t.get("commit"):
                c["properties"] = [{"name": "source:commit", "value": t["commit"]}]
            if t.get("override"):
                c.setdefault("properties", []).append({"name": "pdf-editor:override", "value": t["override"]["reason"]})
            for fx, what in (t.get("verified_fixes") or {}).items():
                c.setdefault("properties", []).append({"name": "pdf-editor:verified-fix", "value": "%s %s" % (fx, what)})
            if t.get("license"):
                c["licenses"] = [{"expression": t["license"]}]
            comps.append(c)
    try:
        from PySide6 import QtCore
        qt = QtCore.qVersion()
        comps.append({"type": "library", "name": "Qt", "version": qt, "bom-ref": "native:qt",
                      "licenses": [{"expression": "LGPL-3.0-only"}],
                      "description": "Oberfläche (PySide6-Essentials); verarbeitet keine fremden PDF-, Bild- oder "
                                     "Schriftdaten"})
        import cve_check
        for _key, name, ver, lic, linked, where in cve_check.QT_THIRDPARTY.get(qt, []):
            comps.append({"type": "library", "name": name, "version": ver or "unbekannt (ungeprüft)",
                          "scope": "required" if linked else "excluded",
                          "licenses": [{"expression": lic}], "description": "in Qt %s enthalten: %s" % (qt, where)})
        if qt not in cve_check.QT_THIRDPARTY:
            comps.append({"type": "library", "name": "Qt-Fremdbibliotheken", "version": "unbekannt",
                          "description": "Für Qt %s nicht geprüft – ungelöstes Risiko" % qt})
    except Exception:
        pass
    for pc in python_runtime_components():
        comps.append({"type": "library", "name": pc["name"], "version": pc["version"] or "unbekannt",
                      **({"licenses": [{"expression": pc["license"]}]} if pc.get("license") else {}),
                      "description": "Python-Laufzeit im Programm"})
    inv = {i["file"]: i for i in (inventory or [])}
    for f in sorted(appdir.rglob("*")):
        if f.is_file():
            rel = str(f.relative_to(appdir)).replace("\\", "/")
            c = {"type": "file", "name": rel, "hashes": [{"alg": "SHA-256", "content": sha256_file(f)}]}
            if rel in inv:
                if inv[rel].get("file_version"):
                    c["version"] = inv[rel]["file_version"]
                c["properties"] = [{"name": "pdf-editor:component", "value": inv[rel]["component"] or
                                    "UNBEKANNT – ungelöstes Risiko"}]
            comps.append(c)
    bom = {"bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": "urn:uuid:%s" % uuid.uuid4(),
           "version": 1, "metadata": {"component": {"type": "application", "name": "PDF Editor", "version": version}},
           "components": comps}
    if cve_report:
        bom["vulnerabilities"] = [
            {"id": f["id"], "source": {"name": f.get("source") or "cve_review.json / pypi.org (OSV)"},
             "ratings": [{"severity": f["severity"]}],
             "affects": [{"ref": "%s@%s" % (f["component"], f["version"])}],
             "analysis": {"state": "resolved" if f["status"].startswith("behoben")
                          else "not_affected" if f.get("reachable") is False or f["status"] == "nicht enthalten"
                          else "exploitable" if f["status"] == "offen" else "in_triage",
                          "detail": str(f.get("note", ""))[:500],
                          **({"justification": "code_not_reachable"} if f.get("reachable") is False else {})}}
            for f in cve_report["findings"]]
        bom["metadata"]["properties"] = [{"name": "cve-check:date", "value": cve_report["date"]},
                                         {"name": "cve-check:online", "value": str(cve_report["online"])},
                                         {"name": "cve-check:complete", "value": str(cve_report.get("complete"))},
                                         {"name": "cve-check:db-reviewed", "value": str(cve_report.get("db_reviewed"))}]
    OUTPUT.mkdir(exist_ok=True)
    out = OUTPUT / ("PDF-Editor-%s-sbom.cdx.json" % version)
    out.write_text(json.dumps(bom, indent=1, ensure_ascii=False), encoding="utf-8")
    print("SBOM:", out, "(%d Einträge)" % len(comps))
    return out


def write_file_inventory(appdir, version):
    """Liste aller ausgelieferten Dateien (Pfad, Grösse, SHA-256) als Textdatei neben dem Setup."""
    OUTPUT.mkdir(exist_ok=True)
    out = OUTPUT / ("PDF-Editor-%s-dateien.txt" % version)
    lines = ["# Dateien im Programmordner %s (Version %s)" % (NAME, version), "# SHA-256  Grösse  Pfad"]
    for f in sorted(appdir.rglob("*")):
        if f.is_file():
            lines.append("%s  %d  %s" % (sha256_file(f), f.stat().st_size,
                                         str(f.relative_to(appdir)).replace("\\", "/")))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Dateiliste:", out)


def write_checksum(path):
    h = sha256_file(path)
    out = Path(str(path) + ".sha256")
    out.write_text("%s  %s\n" % (h, Path(path).name), encoding="ascii")
    return h


# ==========================================================================================================
# Setup
# ==========================================================================================================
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
    if lpac_enabled():         # Setup: Programmordner zusätzlich für S-1-15-2-2 lesbar (nur mit LPAC)
        args.append("/DLPAC")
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


def engine_status():
    """build.bat: 0 = passendes, geprüftes Engine-Wheel vorhanden (kein Neubau nötig), 1 = Neubau nötig."""
    lock = load_engine_lock()
    if not lock:
        print("Gehärtete PDF-Engine: noch nicht gebaut.")
        return 1
    here = "win_amd64" if sys.platform == "win32" else "linux_x86_64"
    wheel = ENGINE_DIST / lock.get("wheel", "-")
    if here not in lock.get("wheel", "") or not wheel.exists() or sha256_file(wheel) != lock.get("wheel_sha256"):
        print("Gehärtete PDF-Engine: vorhandener Stand passt nicht (Plattform/Wheel/SHA-256) – Neubau nötig.")
        return 1
    if RELEASE and lock.get("reused_wheel"):
        print("Gehärtete PDF-Engine: Release verlangt einen echten Neubau.")
        return 1
    missing = [x for x in ENGINE_REQUIRED_PATCHES if x not in ((lock.get("mupdf") or {}).get("patches") or {})]
    if missing:
        print("Gehärtete PDF-Engine: vorhandener Stand ohne Korrektur %s – Neubau nötig." % ", ".join(missing))
        return 1
    print("Gehärtete PDF-Engine vorhanden: %s (MuPDF %s, gebaut %s)." % (lock["wheel"], lock["mupdf"]["version"],
                                                                         lock.get("created")))
    return 0


def install_engine():
    """Installiert genau das Wheel aus engine-build.lock.json (SHA-256 vorher geprüft, ohne Index/Abhängigkeiten)."""
    lock = load_engine_lock()
    if not lock:
        sys.exit("[FEHLER] engine-build.lock.json fehlt – zuerst tools/build_pymupdf.py ausführen.")
    wheel = ENGINE_DIST / lock["wheel"]
    if not wheel.exists() or sha256_file(wheel) != lock["wheel_sha256"]:
        sys.exit("[FEHLER] Engine-Wheel fehlt oder SHA-256 weicht von engine-build.lock.json ab: %s" % wheel)
    step("Gehärtete PDF-Engine installieren (%s)" % wheel.name)
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
                    "--no-index", "--no-deps", "--force-reinstall", "--only-binary=:all:", str(wheel)], check=True)


def main():
    global CVE_REPORT, ENGINE
    if "--engine-status" in sys.argv:
        sys.exit(engine_status())
    if "--install-engine" in sys.argv:
        install_engine()
        return
    version = read_version()
    update_docs()
    ENGINE = verify_engine()
    CVE_REPORT = run_cve_check()
    run_update_check()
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
