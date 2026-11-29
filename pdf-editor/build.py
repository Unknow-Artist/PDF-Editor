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
    print("OK:", exe)


FORBIDDEN_BUNDLE = ("qt6network", "qtnetwork.", "qopensslbackend", "qschannelbackend", "qcertonlybackend",
                    "qtwebengine", "qt6webengine")
SECRET_SUFFIXES = (".pfx", ".p12", ".pem", ".key", ".snk", ".jks")


def verify_bundle(appdir):
    """Sicherheitsprüfung des gebauten Programms (Abbruch bei Fund)."""
    step("Programm prüfen (Netzwerk-Bestandteile, Schlüssel, Prüfprozess)")
    bad = []
    for f in appdir.rglob("*"):
        n = f.name.lower()
        if f.is_file() and (any(x in n for x in FORBIDDEN_BUNDLE) or n.endswith(SECRET_SUFFIXES)):
            bad.append(str(f.relative_to(appdir)))
    if bad:
        sys.exit("[FEHLER] Unerwartete Bestandteile im Programm:\n  " + "\n  ".join(bad[:20]))
    exe = appdir / (NAME + (".exe" if sys.platform == "win32" else ""))
    if exe.exists():
        import json
        import pymupdf
        d = pymupdf.open()
        d.new_page().insert_text((72, 72), "Probe")
        flags = 0x08000000 if sys.platform == "win32" else 0
        try:
            proc = subprocess.run([str(exe), "--pdf-probe"], input=d.tobytes(), stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=120, creationflags=flags)
            out = proc.stdout.decode("utf-8", "replace")
            res = json.loads(out[out.rfind('{"ok"'):].strip()) if '{"ok"' in out else {}
        except Exception as ex:
            sys.exit("[FEHLER] Prüfprozess des fertigen Programms nicht startbar: %s" % ex)
        if not res.get("ok") or res.get("info", {}).get("pages") != 1:
            sys.exit("[FEHLER] Prüfprozess des fertigen Programms funktioniert nicht (Code %s): %s"
                     % (proc.returncode, out[-500:]))
        print("Prüfprozess OK (Ressourcengrenzen aktiv: %s)" % res["info"].get("limited"))
    print("Keine Netzwerk-/TLS-Bestandteile, keine Schlüsseldateien gefunden.")


def prune(appdir):
    """Nicht benötigte Teile entfernen: fremde Übersetzungen, Qt-Netzwerk/TLS-Plugins."""
    for tr in appdir.rglob("translations"):
        if tr.is_dir() and "PySide6" in tr.parts:
            for f in tr.iterdir():
                if not f.name.startswith("qtbase_de"):
                    f.unlink() if f.is_file() else shutil.rmtree(f)
    for plug in appdir.rglob("plugins"):
        if plug.is_dir() and "PySide6" in plug.parts:
            for sub in ("tls", "networkinformation"):
                shutil.rmtree(plug / sub, ignore_errors=True)
    for f in list(appdir.rglob("*")):
        n = f.name.lower()
        if f.is_file() and ("qt6network" in n or n.startswith("qtnetwork.")):
            f.unlink()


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
    tool = shutil.which("signtool")
    if tool:
        subprocess.run([tool, "verify", "/pa", str(path)], check=True)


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
    version = read_version()
    update_docs()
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
