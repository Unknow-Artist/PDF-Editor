# -*- coding: utf-8 -*-
"""
Update-Prüfung beim Bauen (nur Hinweis, ab 2.0.1) – NICHT Teil des Programms.

Prüft, ob es von den Bestandteilen, mit denen der PDF Editor gebaut wird, neuere Versionen gibt:
  - Python-Pakete aus requirements*.txt (pypi.org, JSON-Schnittstelle),
  - PyMuPDF, MuPDF und die in die Engine übersetzten Fremdbibliotheken (Versions-Tags der Quell-Repositories
    auf github.com, dieselben Quellen wie tools/build_pymupdf.py, per «git ls-remote»),
  - Python selbst und Inno Setup (Versions-Tags auf github.com).

Grundsätze
  - Es wird NICHTS automatisch geändert oder installiert. Versionen und SHA-256 bleiben fest; ein Update ist
    eine bewusste Änderung von Hand (requirements*.txt mit neuen Hashes, tools/build_pymupdf.py mit geprüften
    Commits, cve_review.json, Tests) – die Ausgabe sagt bei jedem Treffer, wo.
  - Nur beim Bauen (build.py) oder von Hand (updates.bat / «python update_check.py»). Das fertige Programm
    enthält dieses Modul nicht und fragt nie nach Updates (kein Netzwerk im Programm).
  - Eine nicht mögliche Abfrage heisst «nicht prüfbar» – nie «aktuell».
  - Das Ergebnis bricht den Build nicht ab (Sicherheitslücken prüft cve_check.py, das abbricht).
"""
import json
import os
import platform
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
REQ_FILES = ("requirements-pip.txt", "requirements.txt", "requirements-build.txt", "requirements-engine-build.txt")
PYPI_JSON = "https://pypi.org/pypi/%s/json"
MAX_JSON = 20 * 1024 * 1024
TIMEOUT = 30

GITHUB = "https://github.com/"
# Quelle (Versions-Tags) je nativem Bestandteil. Die Artifex-Spiegel sind dieselben Quellen, aus denen
# tools/build_pymupdf.py baut; sie tragen die Release-Tags der Originalprojekte.
# (Schlüssel, Anzeigename, Repository, Tag-Muster, Name im Engine-Lock, Hinweis bei Treffer)
ENGINE_SOURCES = [
    ("mupdf", "MuPDF", "ArtifexSoftware/mupdf", r"^(\d+)\.(\d+)\.(\d+)$", None,
     "tools/build_pymupdf.py: MUPDF_VERSION/MUPDF_TAG/MUPDF_COMMIT, Submodule, Härtungen und PDFED-001 prüfen"),
    ("freetype", "FreeType", "ArtifexSoftware/thirdparty-freetype2", r"^VER-(\d+)-(\d+)-(\d+)$", "FreeType",
     "tools/build_pymupdf.py: SUBMODULE_OVERRIDES[thirdparty/freetype]"),
    ("harfbuzz", "HarfBuzz", "ArtifexSoftware/thirdparty-harfbuzz", r"^(\d+)\.(\d+)\.(\d+)$", "HarfBuzz",
     "tools/build_pymupdf.py: SUBMODULE_OVERRIDES[thirdparty/harfbuzz] + Patch HB-ARTIFEX-001"),
    ("openjpeg", "OpenJPEG", "ArtifexSoftware/thirdparty-openjpeg", r"^v(\d+)\.(\d+)\.(\d+)$", "OpenJPEG",
     "über ein MuPDF-Update oder SUBMODULE_OVERRIDES"),
    ("brotli", "Brotli", "ArtifexSoftware/thirdparty-brotli", r"^v(\d+)\.(\d+)\.(\d+)$", "Brotli",
     "über ein MuPDF-Update oder SUBMODULE_OVERRIDES"),
    ("zlib", "zlib", "ArtifexSoftware/thirdparty-zlib", r"^v(\d+)\.(\d+)(?:\.(\d+))?$", "zlib",
     "über ein MuPDF-Update oder SUBMODULE_OVERRIDES"),
    ("jbig2dec", "jbig2dec", "ArtifexSoftware/jbig2dec", r"^(\d+)\.(\d+)$", "jbig2dec",
     "über ein MuPDF-Update oder SUBMODULE_OVERRIDES"),
]
# Ohne eigene, mit dem Original vergleichbare Release-Tags (Artifex-Fork bzw. nur über MuPDF aktualisiert)
ENGINE_NOT_CHECKABLE = ("lcms2mt (Little CMS, Artifex-Fork)", "libjpeg (IJG)", "Gumbo", "extract", "cmark-gfm",
                        "zxing-cpp", "zint")
# Python: PySide6 6.11 unterstützt höchstens 3.14 – massgebend ist die neueste 3.14.x
PYTHON_SOURCE = ("python", "Python", "python/cpython", r"^v(\d+)\.(\d+)\.(\d+)$")
# Inno Setup: installer/setup.iss ist für Version 6 geschrieben – massgebend ist die neueste 6.x
INNO_SOURCE = ("innosetup", "Inno Setup", "jrsoftware/issrc", r"^is-(\d+)_(\d+)_(\d+)$")

# Bewusst festgelegte Versionen: Grund wird beim Treffer mit ausgegeben (aus den Kommentaren der Projektdateien)
PINNED_NOTES = {
    "swig": "bewusst festgelegt: swig 4.5 erzeugt mit PyMuPDF 1.28.2 nicht übersetzbaren Code "
            "(requirements-engine-build.txt)",
    "libclang": "Werkzeug des Engine-Baus (nicht im Programm)",
    "pipcl": "Werkzeug des Engine-Baus (nicht im Programm)",
}

AKTUELL, PATCH, NEUER, UNBEKANNT = "aktuell", "Fehlerbehebung verfügbar", "neuere Version", "nicht prüfbar"


# --------------------------------------------------------------------------
# Versionen
# --------------------------------------------------------------------------
def vkey(v):
    """Vergleichsschlüssel: PEP 440 (packaging), sonst Zahlenfolge. None, wenn nicht vergleichbar."""
    try:
        from packaging.version import Version, InvalidVersion
        try:
            return (0, Version(str(v)))
        except InvalidVersion:
            pass
    except ImportError:
        pass
    nums = re.findall(r"\d+", str(v))
    return (1, tuple(int(n) for n in nums)) if nums else None


def classify(current, latest):
    """aktuell / Fehlerbehebung verfügbar (gleiche Haupt-+Nebenversion) / neuere Version / nicht prüfbar."""
    a, b = vkey(current), vkey(latest)
    if a is None or b is None or a[0] != b[0]:
        return UNBEKANNT
    if b <= a:
        return AKTUELL
    ca, cb = re.findall(r"\d+", str(current))[:2], re.findall(r"\d+", str(latest))[:2]
    return PATCH if ca == cb else NEUER


def parse_requirements(text):
    """name==version aus einer requirements-Datei (Hash-Zeilen und Kommentare werden übersprungen)."""
    out = {}
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\;]+)", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def tag_versions(refs_text, pattern):
    """Aus «git ls-remote --tags»-Ausgabe alle Versionen, die dem Tag-Muster entsprechen (als «1.2.3»)."""
    rx = re.compile(pattern)
    out = set()
    for line in refs_text.splitlines():
        ref = line.split("\t")[-1].strip()
        if not ref.startswith("refs/tags/"):
            continue
        m = rx.match(ref[len("refs/tags/"):])
        if m:
            out.add(".".join(g for g in m.groups() if g is not None))
    return sorted(out, key=lambda v: tuple(int(x) for x in v.split(".")))


def newest(versions, same_major_minor_as=None, major=None):
    vs = list(versions)
    if same_major_minor_as:
        mm = str(same_major_minor_as).split(".")[:2]
        vs = [v for v in vs if v.split(".")[:2] == mm]
    if major is not None:
        vs = [v for v in vs if v.split(".")[0] == str(major)]
    return vs[-1] if vs else None


# --------------------------------------------------------------------------
# Abfragen (nur beim Bauen)
# --------------------------------------------------------------------------
def pypi_latest(name, timeout=TIMEOUT):
    req = urllib.request.Request(PYPI_JSON % name, headers={"Accept": "application/json",
                                                             "User-Agent": "pdf-editor-update-check"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.status != 200:
            raise OSError("pypi.org antwortet mit %s" % r.status)
        raw = r.read(MAX_JSON + 1)
    if len(raw) > MAX_JSON:
        raise OSError("Antwort von pypi.org zu gross")
    info = json.loads(raw.decode("utf-8")).get("info") or {}
    v = info.get("version")
    if not isinstance(v, str) or not v:
        raise OSError("pypi.org ohne Versionsangabe")
    return v


def git_tags(repo, timeout=60):
    """Tags eines GitHub-Repositorys per «git ls-remote» (nur lesen, nichts wird geladen oder ausgeführt)."""
    r = subprocess.run(["git", "-c", "protocol.file.allow=never", "ls-remote", "--tags", "--refs",
                        GITHUB + repo + ".git"], capture_output=True, text=True, timeout=timeout,
                       stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise OSError((r.stderr or "git ls-remote fehlgeschlagen").strip().splitlines()[-1][:200])
    return r.stdout


def _try(fn, *args, tries=2):
    last = None
    for _ in range(tries):
        try:
            return fn(*args), None
        except (OSError, ValueError, subprocess.SubprocessError) as ex:
            last = ex
    return None, "%s: %s" % (last.__class__.__name__, str(last)[:160])


def inno_version():
    """Installierte Inno-Setup-Version (Windows-Registrierung), sonst None."""
    if sys.platform != "win32":
        return None
    import winreg
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                k = winreg.OpenKey(root, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1",
                                   0, winreg.KEY_READ | view)
                return str(winreg.QueryValueEx(k, "DisplayVersion")[0]).strip()
            except OSError:
                pass
    return None


def _engine_constants():
    """Festgelegte Versionen aus tools/build_pymupdf.py (nur Konstanten), falls kein Engine-Lock vorhanden ist."""
    tools = os.path.join(ROOT, "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    try:
        import build_pymupdf as bp
        return {"pymupdf": bp.PYMUPDF_VERSION, "mupdf": bp.MUPDF_VERSION}
    except Exception:
        return {}


def load_engine_lock():
    try:
        with open(os.path.join(ROOT, "engine-build.lock.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    # Aufruf mit -I mit -I auf (isoliert): dann liegt der Projektordner NICHT im Importpfad
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import enginelock                       # ab 2.1.0: Windows unverändert (oberste Ebene), Linux: platforms[...]
    return enginelock.select(data)


# --------------------------------------------------------------------------
# Prüfung
# --------------------------------------------------------------------------
def _entry(group, name, current, latest, status, where, note=""):
    return {"group": group, "name": name, "current": current, "latest": latest, "status": status,
            "where": where, "note": note}


def run(online=True, engine_lock=None, pypi=pypi_latest, tags=git_tags, python_version=None, inno=None):
    """Rückgabe {"entries": [...], "online": bool, "summary": {...}}. pypi/tags sind austauschbar (Tests)."""
    entries = []
    # --- Python-Pakete ---
    pkgs = {}
    for fn in REQ_FILES:
        try:
            with open(os.path.join(ROOT, fn), encoding="utf-8") as f:
                for n, v in parse_requirements(f.read()).items():
                    pkgs.setdefault(n.lower(), (n, v, fn))
        except OSError:
            entries.append(_entry("Python-Paket", fn, None, None, UNBEKANNT, fn, "Datei nicht lesbar"))
    for key in sorted(pkgs):
        n, v, fn = pkgs[key]
        latest, err = _try(pypi, n) if online else (None, "offline")
        st = classify(v, latest) if latest else UNBEKANNT
        note = err or (PINNED_NOTES.get(n.lower(), "") if st in (PATCH, NEUER) else "")
        entries.append(_entry("Python-Paket", n, v, latest, st, "%s (Version + SHA-256)" % fn, note))
    # --- PyMuPDF (Quellpaket, bewusst festgelegt) ---
    lock = engine_lock if engine_lock is not None else load_engine_lock()
    const = _engine_constants()
    pm = ((lock or {}).get("pymupdf") or {}).get("version") or const.get("pymupdf")
    latest, err = _try(pypi, "pymupdf") if online else (None, "offline")
    entries.append(_entry("PDF-Engine", "PyMuPDF", pm, latest, classify(pm, latest) if (pm and latest) else UNBEKANNT,
                          "tools/build_pymupdf.py: PYMUPDF_VERSION/PYMUPDF_SDIST_SHA256",
                          err or "bewusst festgelegt (Schwärzung/Textposition auf 1.28.2 geprüft)"))
    # --- Engine: MuPDF und Fremdbibliotheken ---
    third = {t.get("name"): t.get("version") for t in ((lock or {}).get("thirdparty") or [])}
    mupdf_cur = ((lock or {}).get("mupdf") or {}).get("version") or const.get("mupdf")
    for key, name, repo, pat, lockname, where in ENGINE_SOURCES:
        cur = mupdf_cur if key == "mupdf" else third.get(lockname)
        if online:
            refs, err = _try(tags, repo)
            vs = tag_versions(refs, pat) if refs else []
            if refs is not None and not vs:
                err = "keine Versions-Tags gefunden"
        else:
            vs, err = [], "offline"
        latest = vs[-1] if vs else None
        if cur is None:
            st, note = UNBEKANNT, "Version unbekannt (Engine noch nicht gebaut – engine-build.lock.json fehlt)"
        else:
            st, note = (classify(cur, latest) if latest else UNBEKANNT), (err or "")
            patch = newest(vs, same_major_minor_as=cur)
            if latest and patch and classify(cur, patch) == PATCH and st == NEUER:
                note = "Fehlerbehebung derselben Reihe: %s" % patch
        entries.append(_entry("PDF-Engine", name, cur, latest, st, where, note))
    for name in ENGINE_NOT_CHECKABLE:
        if name in third:
            entries.append(_entry("PDF-Engine", name, third[name], None, UNBEKANNT, "mit MuPDF",
                                  "keine vergleichbaren Release-Tags – wird mit MuPDF aktualisiert"))
    # --- Python ---
    pyv = python_version or platform.python_version()
    key, name, repo, pat = PYTHON_SOURCE
    refs, err = _try(tags, repo) if online else (None, "offline")
    vs = tag_versions(refs, pat) if refs else []
    same = newest(vs, same_major_minor_as=pyv)
    st = classify(pyv, same) if same else UNBEKANNT
    note = err or ("neueste Python-Version insgesamt: %s (PySide6 6.11 unterstützt höchstens 3.14)" % vs[-1]
                   if vs and vs[-1] != same else "")
    entries.append(_entry("Werkzeug", name, pyv, same, st, "Python-Installation (python.org); build.bat", note))
    # --- Inno Setup ---
    iv = inno if inno is not None else inno_version()
    key, name, repo, pat = INNO_SOURCE
    refs, err = _try(tags, repo) if online else (None, "offline")
    vs = tag_versions(refs, pat) if refs else []
    six = newest(vs, major=6)
    if iv is None:
        st, note = UNBEKANNT, err or "Inno Setup 6 nicht installiert/gefunden"
    else:
        st = classify(iv, six) if six else UNBEKANNT
        note = err or ("Inno Setup %s ist erschienen (installer/setup.iss ist für Version 6 geschrieben)" % vs[-1]
                       if vs and vs[-1] != six else "")
    entries.append(_entry("Werkzeug", name, iv, six, st, "Installation (github.com/jrsoftware/issrc)", note))

    summary = {s: sum(1 for e in entries if e["status"] == s) for s in (AKTUELL, PATCH, NEUER, UNBEKANNT)}
    return {"online": online, "entries": entries, "summary": summary}


def format_report(rep):
    lines = []
    order = {PATCH: 0, NEUER: 1, UNBEKANNT: 2, AKTUELL: 3}
    for e in sorted(rep["entries"], key=lambda e: (order[e["status"]], e["group"], e["name"].lower())):
        mark = {AKTUELL: "  ok ", PATCH: "  !! ", NEUER: "  +  ", UNBEKANNT: "  ?  "}[e["status"]]
        if e["status"] == AKTUELL:
            text = "%s %s" % (e["name"], e["current"])
        elif e["status"] == UNBEKANNT:
            text = "%s %s – nicht prüfbar" % (e["name"], e["current"] or "?")
        else:
            text = "%s %s → %s (%s)" % (e["name"], e["current"], e["latest"], e["status"])
        if e["status"] in (PATCH, NEUER):
            text += "  | ändern in: %s" % e["where"]
        if e["note"]:
            text += "  | %s" % e["note"]
        lines.append(mark + "[%s] " % e["group"] + text)
    s = rep["summary"]
    lines.append("Ergebnis: %d aktuell, %d mit Fehlerbehebung (!!), %d mit neuerer Version (+), %d nicht prüfbar (?)"
                 % (s[AKTUELL], s[PATCH], s[NEUER], s[UNBEKANNT]))
    lines.append("Hinweis: Es wurde nichts geändert. Updates bewusst von Hand übernehmen (Version + SHA-256 bzw. "
                 "geprüfte Commits), danach Tests und CVE-Prüfung. Sicherheitslücken meldet die CVE-Prüfung.")
    return "\n".join(lines)


def main():
    offline = "--offline" in sys.argv
    rep = run(online=not offline)
    print(format_report(rep))
    out = os.path.join(ROOT, "output")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "update-report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1, ensure_ascii=False)
    print("Bericht: %s" % os.path.join(out, "update-report.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
