# -*- coding: utf-8 -*-
"""
Linux-Pfade aus der tatsächlichen Umgebung (ab 2.1.0) – für gängiges Linux (FHS) UND NixOS (kein FHS).
Ohne Qt, ohne PDF-Engine, nur Standardbibliothek. Wird von dllguard.py (Positivliste), sandbox.py (Bind-Liste und
Landlock des PDF-Dienstes), fonts.py und textengine.py (Schriftordner) verwendet.

Bis 2.0.2 waren die Systemordner fest verdrahtet («/usr/lib», «/lib», …, «/usr/share/fonts/truetype/…»). Unter NixOS
gibt es diese Ordner nicht: Bibliotheken und Schriften liegen in Nix-Store-Pfaden (/nix/store/<hash>-<name>), die
das Programm über RUNPATH bzw. fontconfig findet. Darum werden die Ordner jetzt ermittelt:

Vertrauenswürdige Systembibliotheksordner (trusted_system_dirs), Quellen in dieser Reihenfolge:
  1. «linux-pfade.json» im Programmordner (fertiges Programm; das Nix-Flake schreibt dort die exakte Laufzeit-
     Closure hinein: {"schema": 1, "system_lib_dirs": [...], "font_dirs": [...]}),
  2. Umgebungsvariable PDFEDITOR_SYSTEM_LIB_DIRS (durch «:» getrennt; Entwicklung, eigene Pakete),
  3. sonst abgeleitet: FHS-Ordner, die es gibt (/usr/lib, /usr/lib64, /lib, /lib64, /usr/local/lib), die Ordner aus
     /etc/ld.so.conf (+ include), und – wenn /nix/store existiert – die Store-Pfade der bereits geladenen
     Bibliotheken (/proc/self/maps), des Python-Interpreters und alle über RUNPATH/RPATH erreichbaren Ordner
     der Python-Erweiterungen und der PDF-Engine (ELF-Abhängigkeiten, transitiv).
Vertrauensmodell (unverändert, für JEDE Quelle geprüft): Ordner gehört root und ist weder für die Gruppe noch für
alle beschreibbar; jeder übergeordnete Ordner gehört root und ist nicht fremd beschreibbar ODER hat das Sticky-Bit
(so /nix/store: root:nixbld 1775 – dort kann niemand ausser root einen fremden Eintrag ersetzen). Ausdrücklich
angegebene Ordner (1, 2), die das nicht erfüllen, führen zu LinuxPathError (fail-closed); abgeleitete (3) werden
übersprungen – Bibliotheken von dort lehnt die Positivliste danach ab (ebenfalls fail-closed).
Die Prüfung findet im ursprünglichen Benutzer-Namensraum statt (vor der Sandbox); das Ergebnis wird gemerkt, damit
der Dienst es nach dem Einrichten der Namensräume unverändert weiterverwendet.

Schriftordner (font_dirs): «linux-pfade.json» -> PDFEDITOR_FONT_DIRS -> fontconfig («fc-list», nur in der
Oberfläche, discover=True) -> FHS-Standardordner. Es zählen die Ordner, in denen die Schriftdateien TATSÄCHLICH
liegen (realpath – unter NixOS also die Store-Pfade, nicht die Verknüpfungsordner). Ebenfalls nur root-eigene,
nicht beschreibbare Ordner (Benutzerschriften liest die Oberfläche selbst und übergibt die Bytes).
"""
import glob
import json
import os
import stat
import struct
import sys

CONFIG_NAME = "linux-pfade.json"
ENV_SYSTEM_DIRS = "PDFEDITOR_SYSTEM_LIB_DIRS"
ENV_FONT_DIRS = "PDFEDITOR_FONT_DIRS"
FHS_LIB_DIRS = ("/usr/lib", "/usr/lib64", "/lib", "/lib64", "/usr/local/lib")
FHS_FONT_DIRS = ("/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/liberation2",
                 "/usr/share/fonts/truetype/dejavu")
NIX_STORE = "/nix/store"
FONT_SUFFIXES = (".ttf", ".otf", ".ttc")
MAX_ELF_FILES = 2000                  # Obergrenze der ELF-Abhängigkeitssuche (Schutz vor Endlosschleifen)
MAX_ELF_BYTES = 512 * 1024 * 1024


class LinuxPathError(Exception):
    """Ein ausdrücklich angegebener Pfad erfüllt das Vertrauensmodell nicht – fail-closed."""


_CACHE = {}


def reset_cache():
    """Nur Tests: ermittelte Ordner vergessen."""
    _CACHE.clear()


# --------------------------------------------------------------------------
# Vertrauensmodell
# --------------------------------------------------------------------------
def trust_problem(path, root_uids=(0,)):
    """None, wenn path (realpath) ein vertrauenswürdiger Ordner bzw. eine Datei ist, sonst der Grund (Text)."""
    if not isinstance(path, str) or not os.path.isabs(path):
        return "kein absoluter Pfad: %r" % (path,)
    real = os.path.realpath(path)
    try:
        st = os.stat(real)
    except OSError as ex:
        return "%s: nicht vorhanden (%s)" % (real, ex.strerror)
    if st.st_uid not in root_uids:
        return "%s: gehört nicht root (UID %d)" % (real, st.st_uid)
    if st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return "%s: für Gruppe/alle beschreibbar (%o)" % (real, stat.S_IMODE(st.st_mode))
    parent = os.path.dirname(real)
    while True:
        try:
            pst = os.stat(parent)
        except OSError as ex:
            return "%s: übergeordneter Ordner nicht prüfbar (%s)" % (parent, ex.strerror)
        if pst.st_uid not in root_uids:
            return "%s: übergeordneter Ordner gehört nicht root" % parent
        if pst.st_mode & (stat.S_IWGRP | stat.S_IWOTH) and not pst.st_mode & stat.S_ISVTX:
            return "%s: übergeordneter Ordner fremd beschreibbar (ohne Sticky-Bit)" % parent
        if parent == "/":
            return None
        parent = os.path.dirname(parent)


def _dedupe_real(paths):
    out, seen = [], set()
    for p in paths:
        r = os.path.realpath(p)
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


def _validated(paths, explicit, source):
    """Explizit: jeder Eintrag muss passen (sonst LinuxPathError). Abgeleitet: unpassende überspringen."""
    out = []
    for p in _dedupe_real(paths):
        prob = trust_problem(p)
        if prob is None and os.path.isdir(p):
            out.append(p)
        elif explicit:
            raise LinuxPathError("%s: %s" % (source, prob or "%s: kein Ordner" % p))
    return out


# --------------------------------------------------------------------------
# Konfiguration
# --------------------------------------------------------------------------
def _frozen():
    return bool(getattr(sys, "frozen", False))


def default_app_root():
    if _frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def load_config(app_root=None):
    """«linux-pfade.json» im Programmordner (oder None). Ungültiger Inhalt -> LinuxPathError."""
    p = os.path.join(app_root or default_app_root(), CONFIG_NAME)
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as ex:
        raise LinuxPathError("%s nicht lesbar: %s" % (CONFIG_NAME, ex))
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise LinuxPathError("%s: unbekanntes Format" % CONFIG_NAME)
    for key in ("system_lib_dirs", "dienst_lib_dirs", "optional_lib_dirs", "font_dirs"):
        val = data.get(key, [])
        if not isinstance(val, list) or not all(isinstance(x, str) and os.path.isabs(x) for x in val):
            raise LinuxPathError("%s: «%s» muss eine Liste absoluter Pfade sein" % (CONFIG_NAME, key))
    for key in ("dienst_python", "dienst_socket"):
        if key in data and not (isinstance(data[key], str) and os.path.isabs(data[key])):
            raise LinuxPathError("%s: «%s» muss ein absoluter Pfad sein" % (CONFIG_NAME, key))
    files = data.get("engine_native_files", {})
    if not isinstance(files, dict) or not all(isinstance(k, str) and os.path.isabs(k) and isinstance(v, str)
                                              and len(v) == 64 for k, v in files.items()):
        raise LinuxPathError("%s: «engine_native_files» muss {absoluter Pfad: SHA-256} sein" % CONFIG_NAME)
    return data


def _env_list(name):
    raw = os.environ.get(name, "")
    return [p for p in raw.split(":") if p] if raw else None


# --------------------------------------------------------------------------
# ELF (nur 64 Bit, Little Endian: x86_64/aarch64) – RUNPATH/RPATH/NEEDED ohne externe Werkzeuge
# --------------------------------------------------------------------------
def elf_dynamic(path):
    """(needed, runpath, rpath) einer ELF-Datei; None, wenn keine 64-Bit-LE-ELF oder ohne dynamischen Teil."""
    try:
        with open(path, "rb") as f:
            hdr = f.read(64)
            if len(hdr) < 64 or hdr[:4] != b"\x7fELF" or hdr[4] != 2 or hdr[5] != 1:
                return None
            e_phoff, = struct.unpack_from("<Q", hdr, 32)
            e_phentsize, e_phnum = struct.unpack_from("<HH", hdr, 54)
            if not (e_phentsize == 56 and 0 < e_phnum <= 256):
                return None
            f.seek(e_phoff)
            ph = f.read(e_phentsize * e_phnum)
            loads, dyn = [], None
            for i in range(e_phnum):
                p_type, _fl, p_off, p_vaddr, _pa, p_filesz, _memsz, _al = struct.unpack_from("<IIQQQQQQ", ph, i * 56)
                if p_type == 1:
                    loads.append((p_vaddr, p_off, p_filesz))
                elif p_type == 2:
                    dyn = (p_off, p_filesz)
            if dyn is None or dyn[1] > 1 << 20:
                return None
            f.seek(dyn[0])
            raw = f.read(dyn[1])
            entries, strtab, strsz = [], None, 0
            for i in range(0, len(raw) - 15, 16):
                tag, val = struct.unpack_from("<qQ", raw, i)
                if tag == 0:
                    break
                if tag == 5:
                    strtab = val
                elif tag == 10:
                    strsz = val
                entries.append((tag, val))
            if strtab is None or not 0 < strsz <= 16 << 20:
                return None
            off = next((o + (strtab - v) for v, o, sz in loads if v <= strtab < v + sz), None)
            if off is None:
                return None
            f.seek(off)
            strs = f.read(strsz)
    except OSError:
        return None

    def s(o):
        end = strs.find(b"\0", o)
        return strs[o:end if end >= 0 else len(strs)].decode("utf-8", "replace")
    needed = [s(v) for t, v in entries if t == 1 and v < len(strs)]
    runpath = [x for t, v in entries if t == 29 and v < len(strs) for x in s(v).split(":") if x]
    rpath = [x for t, v in entries if t == 15 and v < len(strs) for x in s(v).split(":") if x]
    return needed, runpath, rpath


def _expand_origin(entry, origin):
    for tok in ("${ORIGIN}", "$ORIGIN"):
        entry = entry.replace(tok, origin)
    return entry if os.path.isabs(entry) else None


def elf_closure_dirs(seed_files, extra_search=()):
    """
    Alle Ordner, aus denen die Seed-Bibliotheken (und deren Abhängigkeiten) laut RUNPATH/RPATH laden, transitiv.
    Abhängigkeiten ohne RUNPATH-Treffer werden in extra_search gesucht (z. B. die Systemordner). Rückgabe: Ordner
    (realpath) – nur Ordner, die tatsächlich eine benötigte Bibliothek enthalten.
    """
    todo = [os.path.realpath(p) for p in seed_files]
    seen, dirs = set(), set()
    while todo and len(seen) < MAX_ELF_FILES:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        try:
            if os.path.getsize(f) > MAX_ELF_BYTES:
                continue
        except OSError:
            continue
        info = elf_dynamic(f)
        if not info:
            continue
        needed, runpath, rpath = info
        origin = os.path.dirname(f)
        search = [d for d in (_expand_origin(e, origin) for e in (runpath or rpath)) if d] + list(extra_search)
        for lib in needed:
            if "/" in lib:
                continue
            for d in search:
                cand = os.path.join(d, lib)
                if os.path.exists(cand):
                    real = os.path.realpath(cand)
                    dirs.add(os.path.dirname(real))
                    todo.append(real)
                    break
    return sorted(dirs)


# --------------------------------------------------------------------------
# Ableitung aus der Umgebung
# --------------------------------------------------------------------------
def ld_so_conf_dirs(conf="/etc/ld.so.conf", _depth=0):
    """Ordner aus /etc/ld.so.conf (mit include) – leer, wenn es die Datei nicht gibt (NixOS)."""
    out = []
    if _depth > 4:
        return out
    try:
        lines = open(conf, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return out
    for ln in lines:
        ln = ln.split("#", 1)[0].strip()
        if not ln:
            continue
        if ln.startswith("include"):
            pat = ln.split(None, 1)[1] if len(ln.split(None, 1)) == 2 else ""
            pat = pat if os.path.isabs(pat) else os.path.join(os.path.dirname(conf), pat)
            for inc in sorted(glob.glob(pat)):
                out += ld_so_conf_dirs(inc, _depth + 1)
        elif os.path.isabs(ln):
            out.append(ln)
    return out


def store_root(path):
    """/nix/store/<hash>-<name> eines Pfades im Nix-Store (sonst None)."""
    real = os.path.realpath(path)
    if not real.startswith(NIX_STORE + "/"):
        return None
    part = real[len(NIX_STORE) + 1:].split("/", 1)[0]
    return os.path.join(NIX_STORE, part) if part else None


def link_target_store_roots(dirs, limit=5000):
    """
    Ab 2.1.0 (VM-Test NixOS): Nix-Store-Wurzeln, auf die die Einträge eines Laufzeitordners verweisen. Auf NixOS ist
    /run/opengl-driver/lib ein root-eigener Symlink-Wald in den Store (Mesa, libglvnd-Treiber); geladen wird die
    Datei unter ihrem Endpfad (/nix/store/<hash>-mesa-…/lib/…). Diese Wurzeln sind genau so vertrauenswürdig wie der
    Ordner selbst und werden mit derselben Vertrauensprüfung zugelassen – sonst wäre jeder Grafiktreiber ein
    Verstoss «ausserhalb von Programm- und Systemordnern».
    """
    roots, seen = [], 0
    for d in dirs:
        for dp, dns, fns in os.walk(d, followlinks=False):
            for n in list(dns) + list(fns):
                seen += 1
                if seen > limit:
                    return roots
                r = store_root(os.path.join(dp, n))
                if r and r not in roots:
                    roots.append(r)
    return roots


def mapped_files():
    """Dateipfade aller in den eigenen Prozess eingeblendeten Dateien (/proc/self/maps)."""
    out = set()
    try:
        with open("/proc/self/maps") as f:
            for ln in f:
                parts = ln.split(None, 5)
                if len(parts) == 6 and parts[5].startswith("/"):
                    out.add(parts[5].rstrip("\n").replace(" (deleted)", ""))
    except OSError:
        pass
    return sorted(out)


def python_native_seeds():
    """Native Python-Erweiterungen, die später geladen werden können (lib-dynload) + PDF-Engine (ohne Import)."""
    seeds = []
    for d in sys.path:
        if d and os.path.isdir(d) and os.path.basename(d) == "lib-dynload":
            seeds += [os.path.join(d, n) for n in os.listdir(d) if n.endswith(".so")]
    for d in engine_dirs():
        seeds += [os.path.join(d, n) for n in os.listdir(d) if n.endswith(".so") or ".so." in n]
    return seeds


def engine_dirs():
    """Ordner der PDF-Engine (pymupdf), ohne sie zu importieren."""
    try:
        import importlib.util
        spec = importlib.util.find_spec("pymupdf")
    except (ImportError, ValueError):
        return []
    locs = list(spec.submodule_search_locations or []) if spec else []
    return [d for d in locs if os.path.isdir(d)]


def derived_system_dirs():
    """Systemordner aus der Umgebung (Quelle 3), noch NICHT gegen das Vertrauensmodell geprüft."""
    cands = [d for d in FHS_LIB_DIRS if os.path.isdir(d)] + [d for d in ld_so_conf_dirs() if os.path.isdir(d)]
    if os.path.isdir(NIX_STORE):
        roots = {store_root(p) for p in mapped_files()}
        roots |= {store_root(sys.base_prefix), store_root(sys.executable), store_root(os.path.realpath(sys.executable))}
        closure = elf_closure_dirs(python_native_seeds(), extra_search=[d for d in cands if os.path.isdir(d)])
        # nur Store-Pfade kommen dazu (Programm-/venv-Ordner sind keine Systemordner – sie gehören zur Anwendung)
        roots |= {store_root(d) for d in closure}
        cands += sorted(r for r in roots if r)
    return cands


def trusted_system_dirs(app_root=None, refresh=False):
    """
    Vertrauenswürdige Systembibliotheksordner (realpath, geprüft). Ergebnis wird gemerkt (der Dienst ruft das VOR
    dem Einrichten der Namensräume auf und benutzt danach denselben Stand). LinuxPathError bei ungültigen
    ausdrücklichen Angaben.
    """
    app_root = os.path.realpath(app_root or default_app_root())     # ein Schlüssel für «Standard» und ausdrücklich
    key = ("sys", app_root)
    if key in _CACHE and not refresh:
        return list(_CACHE[key])
    cfg = load_config(app_root)
    service = os.environ.get("PDFEDITOR_SERVICE") == "1"
    if cfg is not None and service and cfg.get("dienst_lib_dirs"):
        # Paket (Nix): der PDF-Dienst bekommt nur SEINE Closure (ohne Qt/PySide6)
        dirs = _validated(cfg["dienst_lib_dirs"], True, CONFIG_NAME + " (dienst_lib_dirs)")
        source = CONFIG_NAME + " (Dienst)"
    elif cfg is not None and cfg.get("system_lib_dirs"):
        dirs = _validated(cfg["system_lib_dirs"], True, CONFIG_NAME)
        source = CONFIG_NAME
        # Laufzeitordner des Systems (NixOS: /run/opengl-driver/lib für die Grafiktreiber der Oberfläche) – nur wenn
        # vorhanden, aber dann ebenfalls mit Vertrauensprüfung (root-eigen, nicht beschreibbar)
        if not service:
            opt = [p for p in cfg.get("optional_lib_dirs", []) if os.path.exists(p)]
            dirs += [d for d in _validated(opt, True, CONFIG_NAME + " (optional_lib_dirs)") if d not in dirs]
            # ab 2.1.0: Ziele der Symlinks darin (NixOS-Grafiktreiber im Store), gleiche Vertrauensprüfung
            # (unpassende Ziele werden übersprungen statt die ganze Datei zu verwerfen: Bibliotheken von dort bleiben
            # dann Verstösse – fail-closed für genau diese Dateien)
            dirs += [d for d in _validated(link_target_store_roots(opt), False,
                                           CONFIG_NAME + " (Ziele in optional_lib_dirs)") if d not in dirs]
    elif _env_list(ENV_SYSTEM_DIRS) is not None:
        dirs = _validated(_env_list(ENV_SYSTEM_DIRS), True, ENV_SYSTEM_DIRS)
        source = ENV_SYSTEM_DIRS
    else:
        dirs = _validated(derived_system_dirs(), False, "abgeleitet")
        source = "abgeleitet"
    _CACHE[key] = tuple(dirs)
    _CACHE[("source", app_root)] = source
    return list(dirs)


def system_dirs_source(app_root=None):
    """Woher die Systemordner stammen («linux-pfade.json», Umgebungsvariable oder «abgeleitet»)."""
    app_root = os.path.realpath(app_root or default_app_root())
    if ("source", app_root) not in _CACHE:
        trusted_system_dirs(app_root)
    return _CACHE[("source", app_root)]


def ld_so_cache():
    """/etc/ld.so.cache, wenn vorhanden und vertrauenswürdig (FHS); unter NixOS gibt es keinen."""
    p = "/etc/ld.so.cache"
    return p if os.path.isfile(p) and trust_problem(p) is None else None


# --------------------------------------------------------------------------
# Schriften
# --------------------------------------------------------------------------
def _fontconfig_files():
    """Schriftdateien laut fontconfig («fc-list») – nur in der Oberfläche (startet ein Programm)."""
    import shutil
    import subprocess
    exe = shutil.which("fc-list")
    if not exe:
        return []
    try:
        r = subprocess.run([exe, "--format", "%{file}\\n"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=20, env={k: v for k, v in os.environ.items()
                                            if k in ("PATH", "HOME", "FONTCONFIG_FILE", "FONTCONFIG_PATH",
                                                     "XDG_DATA_DIRS", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")})
    except (OSError, subprocess.SubprocessError):
        return []
    return [ln for ln in r.stdout.decode("utf-8", "replace").splitlines() if ln.lower().endswith(FONT_SUFFIXES)]


def font_dirs(app_root=None, discover=False):
    """
    Ordner mit Schriftdateien (realpath, root-eigen, nicht beschreibbar). discover=True (nur Oberfläche): fontconfig
    befragen, wenn weder Konfiguration noch Umgebungsvariable gesetzt sind.
    """
    app_root = os.path.realpath(app_root or default_app_root())
    key = ("font", app_root)                 # einmal ermittelt (auch im Dienst VOR der Sandbox), danach unverändert
    if key in _CACHE:
        return list(_CACHE[key])
    try:
        cfg = load_config(app_root)
    except LinuxPathError:
        cfg = None
    if cfg is not None and cfg.get("font_dirs"):
        cands = cfg["font_dirs"]
    elif _env_list(ENV_FONT_DIRS) is not None:
        cands = _env_list(ENV_FONT_DIRS)
    else:
        files = _fontconfig_files() if discover else []
        cands = sorted({os.path.dirname(os.path.realpath(f)) for f in files}) or \
            [d for d in FHS_FONT_DIRS if os.path.isdir(d)]
    out = []
    for d in _dedupe_real(cands):
        if os.path.isdir(d) and trust_problem(d) is None:
            out.append(d)
    _CACHE[key] = tuple(out)
    return list(out)
