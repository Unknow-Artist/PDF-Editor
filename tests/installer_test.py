# -*- coding: utf-8 -*-
"""
Installer-Tests (ab 2.1.2): packaging/linux/install.sh, uninstall.sh, pfadpruefung.sh.
Teil A: statische Eigenschaften (überall).  Teil B: Ablehnung gefährlicher Installationsziele (überall, braucht sh).
Teil C: Dateisystemfälle (Marker, fremdes Verzeichnis, Symlinks, Rechte) – nur als root unter Linux; sonst ausdrücklich
ÜBERSPRUNGEN, nie «bestanden».  Teil D: vollständige Installation/Rollback/Deinstallation mit einem Testpaket – nur als
root unter Linux UND mit PDFEDITOR_INSTALLER_TEST_SYSTEM=1 (schreibt nach /usr/local/bin und /usr/share; nur in einer
Wegwerf-VM/CI ausführen).  Aufruf: python tests/installer_test.py
"""
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
ROOT = ts.ROOT
PK = os.path.join(ROOT, "packaging", "linux")
INSTALL, UNINSTALL, LIB = (os.path.join(PK, n) for n in ("install.sh", "uninstall.sh", "pfadpruefung.sh"))


def rd(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


# ---------------- Teil A: statisch ----------------
inst, uninst, lib = rd(INSTALL), rd(UNINSTALL), rd(LIB)
bl = rd(os.path.join(ROOT, "build_linux.py"))
ts.check("A1 Kein ungeschütztes «rm -rf \"$DEST\"» in install.sh", 'rm -rf "$DEST"' not in inst)
ts.check("A2 Signatur ist Pflicht (fehlende .sig / allowed_signers führen zum Abbruch)",
         "SHA256SUMS.sig fehlt" in inst and "PDFEDITOR_SIGN_ALLOWED" in inst and "ssh-keygen -Y verify" in inst
         and "nicht geprüft" not in inst.replace("nicht prüfbar", ""))
ts.check("A3 Unsignierter Testbau nur mit Option und nie für das Standardziel",
         "--unsigniert-test" in inst and "nicht erlaubt" in inst)
ts.check("A4 Staging + Rollback + Markerdatei", all(s in inst for s in ("STAGE=$(mktemp -d", "rollback", "trap rollback EXIT", "PDF_MARKER")))
ts.check("A5 Dateiliste des Pakets wird gegen SHA256SUMS geprüft", "FOUND=" in inst and "LISTED=" in inst)
ts.check("A6 setuid/setgid-Dateien werden abgelehnt", "-perm -4000" in inst)
ts.check("A7 Deinstallation prüft Pfad + Marker, läuft aus einer Funktion (löscht sich selbst sicher)",
         "pdf_ziel_pruefen" in uninst and "PDF_MARKER" in uninst and "main()" in uninst and 'main "$@"' in uninst)
ts.check("A8 build_linux.py liefert uninstall.sh und pfadpruefung.sh mit",
         "uninstall.sh" in bl and "pfadpruefung.sh" in bl)
ts.check("A9 Menüeintrag/Symbol/Startbefehl weiterhin installiert (nixos_vm_test)",
         'ln -sf "$DEST/PDF-Editor" /usr/local/bin/pdf-editor' in inst
         and "/usr/share/applications/pdf-editor.desktop" in inst)

# ---------------- Teil B: gefährliche Ziele ----------------
SH = shutil.which("sh") or shutil.which("bash")
if not SH:
    ts.skip("B Ablehnung gefährlicher Installationsziele", "keine POSIX-Shell (sh/bash) gefunden – UMGEBUNGSEINSCHRÄNKUNG")
else:
    def pruefe(ziel):
        r = subprocess.run([SH, "-c", '. "$1"; pdf_ziel_pruefen "$PDF_TEST_ZIEL"', "sh", LIB],   # Pfad per Umgebung: Zeilenumbrüche überleben
                           env=dict(os.environ, PDF_TEST_ZIEL=ziel), capture_output=True, text=True, encoding="utf-8", timeout=30)
        return r.returncode, (r.stderr or "")
    schlecht = {
        "": "leer", "/": "enden", "/opt": "zu flach|Ordnername", "/usr": "zu flach|Ordnername",
        "/home": "zu flach|Ordnername", "/home/benutzer": "Ordnername", "/opt/andere-app": "Ordnername",
        "relativ/pdf-editor": "absolut", "/opt/pdf-editor/": "enden", "/opt/../etc/pdf-editor": "«..»",
        "/opt//pdf-editor": "leere Teile", "/opt/./pdf-editor": "«.»", "/opt/pdf-editor/..": "«..»",
        "/opt/pdf editor": "Zeichen", "/opt/pdf-editor;rm -rf /": "Zeichen", "/opt/$(id)/pdf-editor": "Zeichen",
        "/opt/pdf-editor\n/x": "Zeichen", "/etc/pdf-editor": "Systembereich", "/tmp/pdf-editor": "Systembereich",
        "/usr/lib/pdf-editor": "Systembereich", "/proc/1/pdf-editor": "Systembereich", "/pdf-editor": "zu flach",
    }
    import re
    for z, grund in schlecht.items():
        rc, err = pruefe(z)
        ts.check("B abgelehnt: %r" % z, rc != 0 and re.search(grund, err) is not None, err.strip().splitlines()[-1] if err.strip() else "kein Fehlertext")

# ---------------- Teil C/D: nur root unter Linux ----------------
ist_root_linux = sys.platform.startswith("linux") and hasattr(os, "geteuid") and os.geteuid() == 0
if not ist_root_linux:
    ts.skip("C Dateisystemfälle (Marker, fremdes Verzeichnis, Symlink, Rechte)", "nur als root unter Linux – UMGEBUNGSEINSCHRÄNKUNG (nicht geprüft)")
    ts.skip("D Installation/Rollback/Deinstallation mit Testpaket", "nur als root unter Linux in einer Wegwerf-VM – NICHT DURCHGEFÜHRT")
else:
    base = "/var/lib/pdfed-installtest-%d" % os.getpid()
    os.makedirs(base, mode=0o755)
    try:
        ok = lambda z: pruefe(z)[0] == 0
        ts.check("C1 neues Ziel unter root-eigenem Elternordner zulässig", ok(base + "/pdf-editor"))
        os.mkdir(base + "/pdf-editor")
        ts.check("C2 vorhandenes leeres Ziel zulässig", ok(base + "/pdf-editor"))
        open(base + "/pdf-editor/.pdf-editor-install", "w").close()
        open(base + "/pdf-editor/x", "w").close()
        ts.check("C3 vorhandenes Ziel mit Markerdatei zulässig", ok(base + "/pdf-editor"))
        os.mkdir(base + "/pdf-editor-fremd")
        open(base + "/pdf-editor-fremd/wichtig.txt", "w").write("nicht löschen")
        rc, err = pruefe(base + "/pdf-editor-fremd")
        ts.check("C4 fremdes, nicht leeres Verzeichnis ohne Marker abgelehnt, Inhalt unberührt",
                 rc != 0 and os.path.exists(base + "/pdf-editor-fremd/wichtig.txt"), err.strip()[-120:])
        os.symlink(base + "/pdf-editor-fremd", base + "/pdf-editor-link")
        rc, err = pruefe(base + "/pdf-editor-link")
        ts.check("C5 Symlink als Ziel abgelehnt", rc != 0 and "Symlink" in err, err.strip()[-120:])
        os.symlink(base, base + "/ordner-link")
        rc, err = pruefe(base + "/ordner-link/pdf-editor")
        ts.check("C6 Symlink im Pfad abgelehnt", rc != 0 and "Symlink" in err, err.strip()[-120:])
        os.mkdir(base + "/offen", 0o777); os.chmod(base + "/offen", 0o777)
        rc, err = pruefe(base + "/offen/pdf-editor")
        ts.check("C7 für andere beschreibbarer Elternordner abgelehnt", rc != 0 and "beschreibbar" in err, err.strip()[-120:])
        open(base + "/pdf-editor-datei", "w").close()
        ts.check("C8 Ziel ist eine Datei: abgelehnt", pruefe(base + "/pdf-editor-datei")[0] != 0)
        # install.sh –-nur-pruefen: Paket ohne Signatur wird abgelehnt
        pkg = base + "/paket-ohne-sig"
        os.makedirs(pkg + "/paket"); os.makedirs(pkg + "/PDF-Editor"); shutil.copy(LIB, pkg + "/paket/")
        shutil.copy(INSTALL, pkg + "/paket/"); open(pkg + "/PDF-Editor/PDF-Editor", "w").write("x")
        import hashlib
        with open(pkg + "/SHA256SUMS", "w") as f:
            f.write("%s  PDF-Editor/PDF-Editor\n" % hashlib.sha256(b"x").hexdigest())
        env = dict(os.environ, PDFEDITOR_ZIEL=base + "/ziel/pdf-editor")
        os.makedirs(base + "/ziel")
        r = subprocess.run([SH, pkg + "/paket/install.sh", "--nur-pruefen"], env=env, capture_output=True, text=True)
        ts.check("C9 Paket ohne Signatur: Abbruch, Ziel nicht angelegt",
                 r.returncode != 0 and "Signatur" in r.stderr and not os.path.exists(base + "/ziel/pdf-editor"), r.stderr.strip()[-120:])
        r = subprocess.run([SH, pkg + "/paket/install.sh", "--unsigniert-test", "--nur-pruefen"],
                           env=dict(os.environ, PDFEDITOR_ZIEL="/opt/pdf-editor"), capture_output=True, text=True)
        ts.check("C10 --unsigniert-test mit Standardziel abgelehnt", r.returncode != 0 and "nicht erlaubt" in r.stderr, r.stderr.strip()[-120:])
        r = subprocess.run([SH, pkg + "/paket/install.sh", "--unsigniert-test", "--nur-pruefen"], env=env, capture_output=True, text=True)
        ts.check("C11 Testbau ohne Signatur, eigenes Ziel: Prüfungen bestanden, nichts verändert",
                 r.returncode == 0 and not os.path.exists(base + "/ziel/pdf-editor"), (r.stdout + r.stderr).strip()[-160:])
    finally:
        shutil.rmtree(base, ignore_errors=True)
    if os.environ.get("PDFEDITOR_INSTALLER_TEST_SYSTEM") != "1":
        ts.skip("D Installation/Rollback/Deinstallation mit Testpaket", "PDFEDITOR_INSTALLER_TEST_SYSTEM=1 nicht gesetzt – NICHT DURCHGEFÜHRT")
    else:
        ts.skip("D Installation/Rollback/Deinstallation mit Testpaket", "noch nicht implementiert – NICHT DURCHGEFÜHRT")

sys.exit(ts.finish())
