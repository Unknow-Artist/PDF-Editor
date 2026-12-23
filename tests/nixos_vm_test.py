# -*- coding: utf-8 -*-
"""
Tests ab 2.1.0 – Befunde vom ersten Start des Nix-Pakets auf einer NixOS-VM (KDE/Wayland, 16.12.2026).

Die Oberfläche startete nicht («nicht zugelassene oder veränderte Programmbibliothek»). Drei Ursachen:
  N1  linux-pfade.json enthielt einzelne Dateien der Closure (z. B. «…-wildmidi.cfg») als Systemordner – linuxpaths
      verwarf die ganze Datei (fail-closed), danach galt kein Systemordner mehr (libdbus, libcap, libffi «ausserhalb»).
  N2  «/memfd:wayland-cursor (deleted)» (nur lesbar eingeblendeter gemeinsamer Speicher) galt als «gelöschte Datei
      geladen». Ausführbar eingeblendeter memfd-/gelöschter Code muss weiterhin ein Verstoss bleiben.
  N3  Qt-Plugin-Pfade der Desktop-Sitzung (KDE-Themes) und Grafiktreiber unter /run/opengl-driver (Symlinks in den
      Store) lagen ausserhalb der Closure.
Nur Standardbibliothek; braucht Linux (unter Windows übersprungen).
"""
import ctypes
import json
import mmap
import shutil
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check, skip  # noqa: E402
_WORK = ts.workdir("pdfeditor-nixvm-")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if not sys.platform.startswith("linux"):
    skip("NixOS-Befunde N1–N3", "nur unter Linux prüfbar")
    sys.exit(ts.finish(_WORK))

import dllguard as dg  # noqa: E402
import linuxpaths  # noqa: E402
import security as sec  # noqa: E402

# =========================================================================
print("\n== N1: linux-pfade.json enthält nur Ordner der Closure ==")
sys.path.insert(0, os.path.join(ROOT, "nix"))
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("linux_pfade", os.path.join(ROOT, "nix", "linux-pfade.py"))
lp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lp)
store = "/nix/store"
store_dirs = store_files = []
if os.path.isdir(store):
    ents = sorted(e for e in os.listdir(store) if not e.startswith("."))[:4000]
    store_dirs = [os.path.join(store, e) for e in ents if os.path.isdir(os.path.join(store, e))
                  and not os.path.islink(os.path.join(store, e))][:3]
    store_files = [os.path.join(store, e) for e in ents if os.path.isfile(os.path.join(store, e))][:3]
if store_dirs and store_files:
    clo = os.path.join(_WORK, "store-paths")
    with open(clo, "w") as f:
        f.write("\n".join(store_dirs + store_files) + "\n")
    got = lp.store_paths(clo)
    check("Closure-Liste: Ordner übernommen, einzelne Dateien weggelassen",
          got == sorted(store_dirs) and not set(got) & set(store_files), got)
    # Gegenprobe: mit einer Datei darin verwirft linuxpaths die Konfiguration weiterhin (fail-closed bleibt)
    app = os.path.join(_WORK, "app-n1")
    os.makedirs(app)
    with open(os.path.join(app, linuxpaths.CONFIG_NAME), "w") as f:
        json.dump({"schema": 1, "system_lib_dirs": store_dirs + store_files[:1]}, f)
    try:
        linuxpaths.trusted_system_dirs(app, refresh=True)
        bad_rejected = False
    except linuxpaths.LinuxPathError:
        bad_rejected = True
    check("Gegenprobe: Datei in system_lib_dirs -> Konfiguration abgelehnt (unverändert streng)", bad_rejected)
    with open(os.path.join(app, linuxpaths.CONFIG_NAME), "w") as f:
        json.dump({"schema": 1, "system_lib_dirs": got}, f)
    dirs = linuxpaths.trusted_system_dirs(app, refresh=True)
    check("Mit der korrigierten Liste: Konfiguration gültig", sorted(dirs) == sorted(os.path.realpath(d) for d in got),
          dirs)
else:
    skip("N1 mit echtem /nix/store", "kein /nix/store mit Ordnern und Dateien vorhanden")

# =========================================================================
print("\n== N2: memfd / gelöschte Einblendungen ==")
if hasattr(os, "memfd_create"):
    fd = os.memfd_create("pdfeditor-testdaten")
    os.write(fd, b"\0" * 4096)
    data = mmap.mmap(fd, 4096, prot=mmap.PROT_READ | mmap.PROT_WRITE)      # wie /memfd:wayland-cursor
    mods = dg.loaded_modules()
    check("Nur lesbar/schreibbar eingeblendeter memfd ist KEIN Verstoss",
          not any("pdfeditor-testdaten" in m for m in mods), [m for m in mods if "memfd" in m])
    try:
        code = mmap.mmap(fd, 4096, prot=mmap.PROT_READ | mmap.PROT_EXEC)    # nachgeladener Code (Muster)
    except (OSError, PermissionError) as ex:
        code = None
        skip("Ausführbarer memfd", "PROT_EXEC hier nicht erlaubt (%s)" % ex)
    if code is not None:
        mods = dg.loaded_modules()
        hit = [m for m in mods if "pdfeditor-testdaten" in m]
        g = dg.ModuleGuard(_WORK, manifest={}, system_dirs=["/usr/lib"])
        ok, bad, _n = g.check(hit)
        check("Ausführbar eingeblendeter memfd bleibt ein Verstoss", hit and not ok
              and any("gelöschte Datei geladen" in b for b in bad), bad)
        code.close()
    data.close()
    os.close(fd)
else:
    skip("N2", "os.memfd_create fehlt")

# =========================================================================
print("\n== N3a: Qt-Plugin-Pfade nur innerhalb der Closure ==")
trusted = os.path.join(_WORK, "closure")
os.makedirs(os.path.join(trusted, "qtwayland", "lib", "qt-6", "plugins"))
fremd = os.path.join(_WORK, "sitzung", "lib", "qt-6", "plugins")
os.makedirs(fremd)
link = os.path.join(_WORK, "link-in-closure")
os.symlink(os.path.join(trusted, "qtwayland", "lib", "qt-6", "plugins"), link)
gut = os.path.join(trusted, "qtwayland", "lib", "qt-6", "plugins")
env = {"QT_PLUGIN_PATH": os.pathsep.join([gut, fremd, link, ""]),
       "QML2_IMPORT_PATH": fremd, "XDG_CURRENT_DESKTOP": "KDE"}
removed = sec.restrict_qt_paths([trusted], env)
check("Fremde Plugin-Ordner entfernt, Closure-Ordner (auch über Symlink) behalten",
      env["QT_PLUGIN_PATH"] == os.pathsep.join([gut, link]) and "QML2_IMPORT_PATH" not in env
      and removed == [fremd, fremd] and env["XDG_CURRENT_DESKTOP"] == "KDE", (env, removed))
env2 = {"QT_PLUGIN_PATH": fremd}
sec.restrict_qt_paths([], env2)
check("Ohne vertrauenswürdige Ordner: keine Plugin-Pfade von aussen", "QT_PLUGIN_PATH" not in env2, env2)
env3 = {"QT_QPA_PLATFORMTHEME": "kde", "QT_STYLE_OVERRIDE": "breeze", "QT_QPA_PLATFORM": "wayland;xcb"}
sec.harden_qt_environment(frozen=True, env=env3)
check("Linux-Paket: Theme-/Stil-Variablen der Sitzung entfernt, Plattformwahl bleibt",
      env3 == {"QT_QPA_PLATFORM": "wayland;xcb"}, env3)
src = open(os.path.join(ROOT, "pdf_editor.py"), encoding="utf-8").read()
check("Oberfläche härtet die Qt-Umgebung auch im Linux-Paket (nicht nur «frozen»)",
      "harden_qt_environment(frozen=bool(getattr(sys, \"frozen\", False)) or svcmod.sandbox.packaged())" in src
      and "sec.restrict_qt_paths(linuxpaths.trusted_system_dirs(" in src)

# =========================================================================
print("\n== N3b: Grafiktreiber über Symlinks in den Store ==")
if store_dirs:
    drv = os.path.join(_WORK, "opengl-driver", "lib")
    os.makedirs(os.path.join(drv, "dri"))
    os.symlink(store_dirs[0], os.path.join(drv, "dri", "treiber"))
    os.symlink(store_dirs[1] if len(store_dirs) > 1 else store_dirs[0], os.path.join(drv, "libEGL_test.so"))
    roots = linuxpaths.link_target_store_roots([drv])
    want = sorted(set(store_dirs[:2]))
    check("Symlink-Ziele im Store werden als Wurzeln erkannt (auch in Unterordnern)", sorted(roots) == want, roots)
    app = os.path.join(_WORK, "app-n3")
    os.makedirs(app)
    with open(os.path.join(app, linuxpaths.CONFIG_NAME), "w") as f:
        json.dump({"schema": 1, "system_lib_dirs": [store_dirs[0]], "optional_lib_dirs": [drv]}, f)
    old = os.environ.pop("PDFEDITOR_SERVICE", None)
    try:
        dirs = linuxpaths.trusted_system_dirs(app, refresh=True)
    except linuxpaths.LinuxPathError as ex:
        dirs = ["FEHLER: %s" % ex]
    os.environ["PDFEDITOR_SERVICE"] = "1"
    try:
        sdirs = linuxpaths.trusted_system_dirs(app, refresh=True)
    except linuxpaths.LinuxPathError as ex:
        sdirs = ["FEHLER: %s" % ex]
    finally:
        os.environ.pop("PDFEDITOR_SERVICE", None)
        if old is not None:
            os.environ["PDFEDITOR_SERVICE"] = old
    # _WORK liegt unter /tmp (nicht root-eigen): der Ordner selbst wird abgelehnt, die Store-Ziele nicht
    if os.geteuid() == 0:
        check("Oberfläche: Store-Ziele der Treiber vertrauenswürdig",
              all(os.path.realpath(r) in dirs for r in want), dirs)
    else:
        check("Treiberordner des Benutzers (nicht root-eigen) wird abgelehnt",
              any("gehört nicht root" in str(x) for x in dirs), dirs)
        skip("Oberfläche: Store-Ziele der Treiber vertrauenswürdig", "braucht root (root-eigener Treiberordner)")
    extra = [r for r in want if r != os.path.realpath(store_dirs[0])]
    check("PDF-Dienst: bekommt die Treiberordner NICHT (keine Grafik im Dienst)",
          extra and not any(r in sdirs for r in extra), sdirs)
else:
    skip("N3b", "kein /nix/store")

# =========================================================================
print("\n== N4: Menüeintrag (Suche im Startmenü) und Symbol ==")
import configparser  # noqa: E402
import struct  # noqa: E402
dpath = os.path.join(ROOT, "packaging", "linux", "pdf-editor.desktop")
cp = configparser.ConfigParser(interpolation=None)
cp.optionxform = str
cp.read(dpath, encoding="utf-8")
de = cp["Desktop Entry"] if cp.has_section("Desktop Entry") else {}
main_cats = {"AudioVideo", "Audio", "Video", "Development", "Education", "Game", "Graphics", "Network", "Office",
             "Science", "Settings", "System", "Utility"}
cats = [c for c in de.get("Categories", "").split(";") if c]
check("Desktop-Datei: Pflichtfelder, Exec mit Datei, PDF-MIME, genau eine Hauptkategorie",
      de.get("Type") == "Application" and de.get("Name") == "PDF Editor" and de.get("Exec") == "pdf-editor %f"
      and de.get("Icon") == "pdf-editor" and de.get("Terminal") == "false"
      and "application/pdf" in de.get("MimeType", "").split(";") and de.get("MimeType", "").endswith(";")
      and len([c for c in cats if c in main_cats]) == 1 and de.get("Categories", "").endswith(";"), dict(de))
with open(os.path.join(ROOT, "packaging", "linux", "pdf-editor.png"), "rb") as f:
    png = f.read(64)
check("Symbol: PNG 256x256", png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", png[16:24]) == (256, 256))
flake = open(os.path.join(ROOT, "flake.nix"), encoding="utf-8").read()
inst = open(os.path.join(ROOT, "packaging", "linux", "install.sh"), encoding="utf-8").read()
bl = open(os.path.join(ROOT, "build_linux.py"), encoding="utf-8").read()
check("Nix-Paket, install.sh und Linux-Archiv installieren Menüeintrag und Symbol",
      "$out/share/applications/pdf-editor.desktop" in flake
      and "share/icons/hicolor/256x256/apps/pdf-editor.png" in flake
      and "/usr/share/applications/pdf-editor.desktop" in inst
      and 'ln -sf "$DEST/PDF-Editor" /usr/local/bin/pdf-editor' in inst
      and "packaging/linux/pdf-editor.desktop" in bl and "packaging/linux/pdf-editor.png" in bl)
check("Oberfläche meldet sich unter Wayland als «pdf-editor» (Symbol in der Taskleiste)",
      'app.setDesktopFileName("pdf-editor")' in src)

# =========================================================================
print("\n== N8: Dienst startet ohne vorübersetzte Dateien (seccomp: kein mkdir für __pycache__) ==")
import sandbox  # noqa: E402
with open(os.path.join(ROOT, "pdf_service.py"), encoding="utf-8") as f:
    svc_src = f.read()
check("pdf_service.py schaltet das Schreiben von .pyc vor allen eigenen Modulen ab",
      "sys.dont_write_bytecode = True" in svc_src
      and svc_src.index("sys.dont_write_bytecode = True") < svc_src.index("import dllguard"))
check("Variable der Prüfsummendatei in sandbox und dllguard gleich", sandbox.ENGINE_PINS_ENV == dg.ENGINE_PINS_ENV)
_old_pins, _old_packaged = os.environ.get(dg.ENGINE_PINS_ENV), sandbox.packaged
try:
    os.environ[dg.ENGINE_PINS_ENV] = "/nix/store/x-pins.json"
    sandbox.packaged = lambda: False
    dev_env = sandbox._service_env()
    sandbox.packaged = lambda: True
    paket_env = sandbox._service_env()
    check("Prüfsummendatei nur im Quellmodus an den Dienst weitergereicht, nie im fertigen Paket",
          dg.ENGINE_PINS_ENV in dev_env and dg.ENGINE_PINS_ENV not in paket_env)
    fremd = os.path.join(_WORK, "fremde-pins.json")
    with open(fremd, "w") as f:
        json.dump({"engine_native_files": {sys.executable: "0" * 64}}, f)
    os.environ[dg.ENGINE_PINS_ENV] = fremd
    dg.preload_dev_engine_pins()
    check("Vorab gelesene Prüfsummendatei ausserhalb des Nix-Store wird verworfen", dg._DEV_PINS == {}, dg._DEV_PINS)
finally:
    sandbox.packaged = _old_packaged
    dg._DEV_PINS = None
    os.environ.pop(dg.ENGINE_PINS_ENV, None)
    if _old_pins is not None:
        os.environ[dg.ENGINE_PINS_ENV] = _old_pins

# =========================================================================
print("\n== N5: Unterschrift im Schlüsselbund (Secret Service über secret-tool) ==")
fake_dir = tempfile.mkdtemp(prefix="secret-tool-", dir=_WORK)
os.chmod(fake_dir, 0o755)
fake = os.path.join(fake_dir, "secret-tool")
with open(fake, "w") as f:
    # nur Shell-Bausteine: secret-tool bekommt PATH=/nonexistent
    f.write("""#!/bin/sh
k="$HOME/fake-keyring"
printf '%s' "${LD_PRELOAD:-leer}|${PYTHONPATH:-leer}|$PATH" > "$HOME/fake-env"
case "$1" in
  store) v=""; while IFS= read -r l || [ -n "$l" ]; do v="$v$l"; done; printf '%s' "$v" > "$k"; printf '%s' "$2" > "$HOME/fake-label";;
  lookup) [ -s "$k" ] || exit 1; while IFS= read -r l || [ -n "$l" ]; do printf '%s' "$l"; done < "$k";;
  clear) : > "$k";;
  *) exit 2;;
esac
""")
os.chmod(fake, 0o755)
_old_env = {k: os.environ.get(k) for k in ("PATH", "HOME", "LD_PRELOAD", "PYTHONPATH")}
os.environ.update({"PATH": fake_dir + os.pathsep + (_old_env["PATH"] or ""), "HOME": fake_dir,
                   "LD_PRELOAD": "/tmp/boese.so", "PYTHONPATH": "/tmp/boese"})
_real_trust = linuxpaths.trust_problem
try:
    png = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 40
    if os.geteuid() != 0:
        # Der Nachbau gehört dem Testbenutzer. Zuerst: genau so wird er abgelehnt. Danach gilt NUR dieser eine Pfad als
        # vertrauenswürdig, damit Ablage, Umgebung und Rücklesen auch ohne root geprüft werden.
        check("secret-tool des Benutzers (nicht root-eigen): nicht verwendet",
              sec.secret_tool_path() is None and sec.signature_storage() is None and sec.save_signature(png) is False)
        linuxpaths.trust_problem = lambda p, *a, **k: (
            None if os.path.realpath(p) == os.path.realpath(fake) else _real_trust(p, *a, **k))
    check("Ablageort unter Linux: Schlüsselbund", sec.signature_storage() == "linux-secret-service"
          and sec.secret_tool_path() == os.path.realpath(fake), sec.signature_storage())
    check("Speichern im Schlüsselbund (mit Rücklese-Prüfung)", sec.save_signature(png) is True)
    check("Laden aus dem Schlüsselbund = gespeicherte Unterschrift", sec.load_signature() == png)
    check("Datenschutz-Dialog sieht die gespeicherte Unterschrift", sec.has_saved_signature() is True)
    envtxt = open(os.path.join(fake_dir, "fake-env")).read()
    check("secret-tool bekommt keine fremden Variablen (LD_PRELOAD, PYTHONPATH) und kein PATH",
          envtxt == "leer|leer|/nonexistent", envtxt)
    check("Bezeichnung im Schlüsselbund verständlich",
          open(os.path.join(fake_dir, "fake-label")).read() == "--label=" + sec.SECRET_LABEL)
    check("Keine Unterschrift-Datei im Programmdaten-Ordner (nur im Schlüsselbund)",
          not os.path.isfile(os.path.join(fake_dir, "unterschrift.dat")))
    check("Zu gross bzw. kein PNG: nicht gespeichert",
          sec.save_signature(b"\x89PNG\r\n\x1a\n" + b"x" * (sec.SECRET_MAX_PNG + 1)) is False
          and sec.save_signature(b"GIF89a....") is False and sec.load_signature() == png)
    sec.delete_signature()
    check("Löschen entfernt die Unterschrift aus dem Schlüsselbund",
          sec.load_signature() is None and sec.has_saved_signature() is False)
    with open(os.path.join(fake_dir, "fake-keyring"), "w") as f:
        f.write("kein-base64-!!!")
    check("Beschädigter Eintrag im Schlüsselbund: wird nicht verwendet", sec.load_signature() is None)
    if os.geteuid() == 0:
        os.chmod(fake_dir, 0o777)
        check("secret-tool in fremd beschreibbarem Ordner: nicht verwendet (keine Ablage)",
              sec.secret_tool_path() is None and sec.signature_storage() is None and sec.save_signature(png) is False)
        os.chmod(fake_dir, 0o755)
    else:
        skip("secret-tool in fremd beschreibbarem Ordner", "braucht root (sonst greift schon der Besitzer)")
finally:
    linuxpaths.trust_problem = _real_trust
    for k, v in _old_env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v

# =========================================================================
print("\n== N6: flake.lock, devShell, CI ==")
import re  # noqa: E402
lockf = os.path.join(ROOT, "flake.lock")
try:
    fl = json.load(open(lockf, encoding="utf-8"))
    nx = fl["nodes"]["nixpkgs"]
except (OSError, ValueError, KeyError):
    fl, nx = None, {}
flake_src = open(os.path.join(ROOT, "flake.nix"), encoding="utf-8").read()
ref = re.search(r'inputs\.nixpkgs\.url = "github:NixOS/nixpkgs/([^"]+)"', flake_src)
check("flake.lock vorhanden: nixpkgs auf Commit und Inhalts-Hash festgelegt, passend zu flake.nix",
      nx.get("locked", {}).get("type") == "github" and re.fullmatch(r"[0-9a-f]{40}", nx["locked"].get("rev", ""))
      and nx["locked"].get("narHash", "").startswith("sha256-") and ref
      and nx.get("original", {}).get("ref") == ref.group(1), nx.get("locked"))
check("devShell: gleiche geprüfte Engine (Prüfsummen nach autoPatchelf), Python-3.14-Variante, secret-tool im Paket",
      "devShells = forAllSystems" in flake_src and "PDFEDITOR_ENGINE_PINS" in flake_src
      and "pdf-editor-py314" in flake_src and "pkgs.libsecret" in flake_src
      and "rm -f $app/build.py $app/build_linux.py $app/cve_check.py $app/update_check.py" in flake_src)
wf = open(os.path.join(ROOT, ".github", "workflows", "linux-nix.yml"), encoding="utf-8").read()
uses = re.findall(r"uses:\s*(\S+)", wf)
check("CI: alle Actions auf Commit-SHA festgelegt, nur Leserechte, flake check + build + Tests",
      uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u) for u in uses)
      and "contents: read" in wf and "nix flake check" in wf and "tests/run_all.py" in wf, uses)

# Prüfsummendatei der devShell: nur aus dem Nix-Store, root-eigen; im Paket ignoriert; ungültig -> Lock-Werte
pins_dir = tempfile.mkdtemp(prefix="pins-", dir=_WORK)
os.chmod(pins_dir, 0o755)
so = os.path.join(pins_dir, "_mupdf.so")
with open(so, "wb") as f:
    f.write(b"ELF-Test")
pf = os.path.join(pins_dir, "pins.json")
with open(pf, "w") as f:
    json.dump({"engine_native_files": {so: "a" * 64}}, f)
os.environ[dg.ENGINE_PINS_ENV] = pf
try:
    check("devShell-Prüfsummen ausserhalb des Nix-Stores: nicht verwendet", dg._dev_engine_pins({}) == {})
    store_pin = None
    for cand in store_dirs:
        for dp, _dn, fns in os.walk(cand):
            js = [x for x in fns if x.endswith(".json")]
            if js:
                store_pin = os.path.join(dp, js[0])
                break
        if store_pin:
            break
    if store_pin:
        os.environ[dg.ENGINE_PINS_ENV] = store_pin
        check("Datei im Store ohne gültige engine_native_files: nicht verwendet (dann gelten die Lock-Werte)",
              dg._dev_engine_pins({}) == {})
    real_so = None
    for cand in store_dirs + [os.path.join("/nix/store", e) for e in sorted(os.listdir("/nix/store"))[:400]
                              if os.path.isdir("/nix/store")]:
        for dp, _dn, fns in os.walk(cand):
            sos = [x for x in fns if x.endswith(".so") and os.path.isfile(os.path.join(dp, x))]
            if sos:
                real_so = os.path.join(dp, sos[0])
                break
        if real_so:
            break
    if real_so and shutil.which("nix-store"):
        import hashlib  # noqa: E402
        good = os.path.join(_WORK, "engine-pins.json")
        with open(good, "w") as f:
            json.dump({"engine_native_files": {real_so: hashlib.sha256(open(real_so, "rb").read()).hexdigest()}}, f)
        added = subprocess.run(["nix-store", "--add", good], capture_output=True, text=True).stdout.strip()
        if added.startswith("/nix/store/"):
            os.environ[dg.ENGINE_PINS_ENV] = added
            got = dg._dev_engine_pins({})
            check("Gültige Prüfsummendatei im Store (wie aus dem Nix-Bau): wird verwendet", list(got) == [real_so], got)
        else:
            skip("Gültige Prüfsummendatei im Store", "nix-store --add nicht möglich")
    else:
        skip("Gültige Prüfsummendatei im Store", "keine .so im Store oder kein nix-store")
    check("Im fertigen Paket («paket» in linux-pfade.json) wird PDFEDITOR_ENGINE_PINS ignoriert",
          dg._dev_engine_pins({"paket": "nix"}) == {})
finally:
    os.environ.pop(dg.ENGINE_PINS_ENV, None)

# =========================================================================
print("\n== N7: Geschützte Ansicht unter Linux (Herkunft, Download-Ordner, Netzwerk) ==")
import protectedview as pv  # noqa: E402
# ausserhalb von /tmp (dort griffe schon «temporäre Dateien»); echte reasons() (testsupport ersetzt sie)
home = tempfile.mkdtemp(prefix=".pdfeditor-test-home-", dir=os.path.expanduser("~"))
real_reasons = getattr(pv, "_real_reasons", pv.reasons)
dl = os.path.join(home, "Herunterladen")
os.makedirs(dl)
os.makedirs(os.path.join(home, ".config"))
with open(os.path.join(home, ".config", "user-dirs.dirs"), "w") as f:
    f.write('XDG_DOCUMENTS_DIR="$HOME/Dokumente"\nXDG_DOWNLOAD_DIR="$HOME/Herunterladen"\n')
env = {"HOME": home}
check("Download-Ordner aus user-dirs.dirs (auch mit anderem Namen)", pv.linux_download_dir(env) == dl,
      pv.linux_download_dir(env))
f_dl = os.path.join(dl, "rechnung.pdf")
f_doc = os.path.join(home, "eigen.pdf")
for fp in (f_dl, f_doc):
    open(fp, "wb").write(b"%PDF-1.4\n")
r_dl = real_reasons(f_dl, zone=None, env=env)
r_doc = real_reasons(f_doc, zone=None, env=env)
check("Datei im Download-Ordner: geschützte Ansicht; eigene Datei: normal",
      any("Download-Ordner" in x for x in r_dl) and r_doc == [], (r_dl, r_doc))
xattr_ok = True
try:
    os.setxattr(f_doc, "user.xdg.origin.url", b"https://example.com/rechnung.pdf")
except OSError as ex:
    xattr_ok = False
    skip("Herkunft über user.xdg.origin.url", "Dateisystem ohne Benutzerattribute (%s)" % ex.strerror)
if xattr_ok:
    check("user.xdg.origin.url mit Webadresse -> Zone Internet", pv.linux_origin_zone(f_doc) == pv.ZONE_INTERNET)
    r = real_reasons(f_doc, env=env)
    check("… und damit geschützte Ansicht («Herkunftsmarkierung der Datei»)",
          any("Herkunftsmarkierung" in x for x in r), r)
    os.setxattr(f_doc, "user.xdg.origin.url", b"file:///home/x/a.pdf")
    check("Lokale Herkunft (file://) -> keine Internet-Zone", pv.linux_origin_zone(f_doc) is None)
mnt = os.path.join(_WORK, "mounts")
with open(mnt, "w") as f:
    f.write("/dev/sda1 / ext4 rw 0 0\n//nas/daten /mnt/nas\\040daten cifs rw 0 0\n"
            "gvfsd-fuse /run/user/1000/gvfs fuse.gvfsd-fuse rw 0 0\n/dev/sdb1 /mnt/nas\\040daten/usb ext4 rw 0 0\n")
check("Netzwerk-Einbindungen erkannt (SMB mit Leerzeichen, GVfs), lokale Platte darunter nicht",
      pv.linux_network_mount("/mnt/nas daten/a.pdf", mnt) == "cifs"
      and pv.linux_network_mount("/run/user/1000/gvfs/smb-share:server=x/a.pdf", mnt) == "fuse.gvfsd-fuse"
      and pv.linux_network_mount("/mnt/nas daten/usb/a.pdf", mnt) is None
      and pv.linux_network_mount("/home/a.pdf", mnt) is None)
shutil.rmtree(home, ignore_errors=True)

sys.exit(ts.finish(_WORK))
