# -*- coding: utf-8 -*-
"""
Linux-Build des PDF Editors (ab 2.1.0) – neben build.py (der Windows-Build bleibt unverändert: build.bat/build.py).

  python build_linux.py --install-deps   Laufzeit- und Build-Pakete mit Hash-Prüfung installieren
                                          (requirements-linux.txt, requirements-build-linux.txt) und GENAU das
                                          gehärtete Engine-Wheel aus engine-build.lock.json (platforms."linux-x86_64")
  python build_linux.py                  Programm bauen und prüfen, Paket erzeugen
  python build_linux.py --release        zusätzlich: Signatur Pflicht, Engine aus echtem Neubau, CVE-Prüfung ohne offene
                                          Punkte (wie build.py --release)

Ablauf (fail-closed, jede Abweichung bricht ab):
 1. Engine prüfen (build.verify_engine): Wheel-SHA-256 laut Lock, MuPDF 1.28.7, KEIN PDF-JavaScript, PDFED-001.
 2. CVE- und Update-Prüfung (build.run_cve_check, build.run_update_check).
 3. Programm bauen (build.build_app, PyInstaller onedir): Oberfläche «PDF-Editor» OHNE Engine, Dienst
    «PDF-Editor-Dienst/PDF-Editor-Dienst» OHNE Qt; .so-Positivliste dll-positivliste.json je Anwendung (relativer
    Pfad + SHA-256 jeder .so); Sicherheits-Selbsttest des fertigen Programms: startet den Dienst in der VOLLEN
    Linux-Sandbox (Namensräume, pivot_root, Landlock, seccomp, cgroup v2) und verlangt alle Prüfungen innen und aussen
    – ohne cgroup v2 (z. B. cgroup-v1-Hybrid) bricht der Build ab; einen Schalter dagegen gibt es nicht.
 4. Paket: output/PDF-Editor-<version>-linux-<arch>.tar.gz mit SHA256SUMS (jede Datei), linux-x86_64-Lock-Eintrag,
    AppArmor-Profil, systemd-Units und Installationsskript.
 5. Signatur (sinngemäss zu Authenticode): ssh-keygen -Y sign (Namensraum «pdf-editor») über SHA256SUMS mit dem
    Schlüssel aus PDFEDITOR_SIGN_SSH_KEY; danach Prüfung gegen PDFEDITOR_SIGN_ALLOWED (allowed_signers).
    Release ohne Schlüssel: Abbruch.
 6. Besitzprüfung (sinngemäss zu «Program Files»): packaging/linux/install.sh installiert als root nach
    /opt/pdf-editor (root-eigen, nicht beschreibbar), prüft vorher SHA256SUMS (und die Signatur, falls vorhanden) und
    danach, dass keine Datei für Gruppe/alle beschreibbar ist. Zur Laufzeit warnt die Oberfläche sichtbar, wenn ihr
    Programmordner nicht root-eigen bzw. beschreibbar ist (linuxpaths.trust_problem).
"""
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output"
SIGN_NAMESPACE = "pdf-editor"


def fail(msg):
    sys.exit("[FEHLER] " + msg)


def step(msg):
    print("\n=== %s ===" % msg, flush=True)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def install_deps():
    if sys.prefix == sys.base_prefix:
        fail("Bitte in einer virtuellen Umgebung ausführen (python3 -m venv .venv).")
    for req in ("requirements-linux.txt", "requirements-build-linux.txt"):
        step("Pakete mit Hash-Prüfung installieren (%s)" % req)
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
                        "--require-hashes", "--only-binary=:all:", "--no-deps", "-r", str(ROOT / req)], check=True)
    import build
    build.install_engine()


def write_sums(appdir, out):
    """SHA256SUMS über JEDE Datei des Programmordners (sortiert, relative Pfade, Format von sha256sum)."""
    lines = []
    for f in sorted(p for p in appdir.rglob("*") if p.is_file() and not p.is_symlink()):
        lines.append("%s  %s" % (sha256_file(f), f.relative_to(appdir.parent).as_posix()))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def sign(sums, release):
    key = os.environ.get("PDFEDITOR_SIGN_SSH_KEY", "")
    if not key:
        if release:
            fail("Release ohne Signatur: PDFEDITOR_SIGN_SSH_KEY (privater SSH-Schlüssel) ist nicht gesetzt.")
        print("Hinweis: nicht signiert (PDFEDITOR_SIGN_SSH_KEY nicht gesetzt) – nur für Testbauten.")
        return None
    if not shutil.which("ssh-keygen"):
        fail("ssh-keygen fehlt – Signatur nicht möglich.")
    sig = sums.with_suffix(sums.suffix + ".sig")
    if sig.exists():
        sig.unlink()
    subprocess.run(["ssh-keygen", "-Y", "sign", "-f", key, "-n", SIGN_NAMESPACE, str(sums)], check=True)
    allowed = os.environ.get("PDFEDITOR_SIGN_ALLOWED", "")
    ident = os.environ.get("PDFEDITOR_SIGN_IDENTITY", "pdf-editor")
    if allowed:
        with open(sums, "rb") as f:
            r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", allowed, "-I", ident, "-n", SIGN_NAMESPACE,
                                "-s", str(sig)], stdin=f)
        if r.returncode != 0:
            fail("Signatur von SHA256SUMS lässt sich nicht bestätigen.")
        print("Signatur bestätigt (%s)." % ident)
    elif release:
        fail("Release: PDFEDITOR_SIGN_ALLOWED (allowed_signers) fehlt – Signatur nicht prüfbar.")
    return sig


def package(version, appdir, release):
    step("Paket erzeugen")
    arch = platform.machine().lower()
    OUTPUT.mkdir(exist_ok=True)
    stage = ROOT / "build" / "linux-paket"
    shutil.rmtree(stage, ignore_errors=True)
    top = stage / ("PDF-Editor-%s-linux-%s" % (version, arch))
    shutil.copytree(appdir, top / "PDF-Editor", symlinks=True)
    for rel in ("packaging/linux/install.sh", "packaging/linux/uninstall.sh", "packaging/linux/pfadpruefung.sh",
                "packaging/apparmor/pdf-editor-dienst",
                "packaging/systemd/pdf-editor-dienst.socket", "packaging/systemd/pdf-editor-dienst@.service",
                "docs/SECURITY_LINUX_NIXOS_SANDBOX.md",
                "packaging/linux/pdf-editor.desktop", "packaging/linux/pdf-editor.png"):   # ab 2.1.0: Menüeintrag
        dst = top / "paket" / Path(rel).name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dst)
    os.chmod(top / "paket" / "install.sh", 0o755)
    os.chmod(top / "paket" / "uninstall.sh", 0o755)
    n = write_sums(top / "PDF-Editor", top / "SHA256SUMS")
    print("SHA256SUMS: %d Dateien" % n)
    sign(top / "SHA256SUMS", release)
    tgz = OUTPUT / (top.name + ".tar.gz")
    with tarfile.open(tgz, "w:gz") as tf:
        def clean(ti):                                       # keine Besitzer/Rechte vom Baurechner übernehmen
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = "root"
            ti.mode &= 0o755
            return ti
        tf.add(top, arcname=top.name, filter=clean)
    # ab 2.1.2: das FERTIGE Paket prüfen (nicht nur den Bauordner) – CVE-2026-82035: keine Engine-Kommandozeile,
    # auch keine übersetzte Fassung (__pycache__/__main__.cpython-*.pyc)
    import build
    with tarfile.open(tgz, "r:gz") as tf:
        problems = build.release_cli_problems(tf.getnames())
    if problems:
        tgz.unlink()
        fail("Paket verworfen:\n  " + "\n  ".join(problems[:20]))
    (OUTPUT / (tgz.name + ".sha256")).write_text("%s  %s\n" % (sha256_file(tgz), tgz.name), encoding="utf-8")
    return tgz


def main():
    if not sys.platform.startswith("linux"):
        fail("build_linux.py ist nur für Linux. Windows: build.bat / build.py (unverändert).")
    if "--install-deps" in sys.argv:
        install_deps()
        return
    release = "--release" in sys.argv
    if release:
        os.environ["PDFEDITOR_RELEASE"] = "1"
    for k in ("PDFEDITOR_DEV_OHNE_CGROUP", "PDFEDITOR_ALLOW_JS_ENGINE", "PDFEDITOR_DIENST_SOCKET"):
        if os.environ.pop(k, None) is not None:
            print("Hinweis: %s ist für den Build ohne Wirkung und wurde entfernt." % k)
    import build
    build.RELEASE = release
    version = build.read_version()
    build.update_docs()
    build.ENGINE = build.verify_engine()
    if build.ENGINE is None:
        fail("Ohne geprüfte, gehärtete Engine wird kein Linux-Programm gebaut (tools/build_pymupdf.py).")
    build.CVE_REPORT = build.run_cve_check()
    build.run_update_check()
    build.build_app(version)                        # inkl. .so-Positivlisten und Selbsttest (volle Sandbox)
    tgz = package(version, build.DIST / build.NAME, release)
    print("\n" + "=" * 60)
    print(" FERTIG:  %s" % tgz)
    print("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as ex:
        sys.exit("[FEHLER] Befehl fehlgeschlagen (%s)." % ex.returncode)
