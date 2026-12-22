# -*- coding: utf-8 -*-
"""
CVE-Prüfung beim Bauen (nur Build – ist NICHT Teil des fertigen Programms).

    python cve_check.py               -> Prüfung wie beim normalen Build
    python cve_check.py --release     -> wie beim Release-Build (blockierende Befunde -> Exit-Code 2)
    python cve_check.py --offline     -> ohne Online-Abfragen (gilt als UNVOLLSTÄNDIG; Release: blockiert)
    python cve_check.py --lock DATEI  -> andere engine-build.lock.json verwenden

Exit-Codes: 0 = vollständig geprüft, nichts offen; 1 = unvollständig oder offene (nicht blockierende) Punkte;
            2 = Release blockiert; 3 = Prüfung nicht durchführbar (z. B. cve_review.json defekt).
Eine fehlgeschlagene oder unvollständige Prüfung gilt nie als Erfolg.

Geprüfte Bestandteile (alle, die im Programm landen):
- PDF-Engine: PyMuPDF und MuPDF (Version, Commit, nachweislich enthaltene Korrektur-Commits) sowie JEDE in MuPDF
  eingebaute Fremdbibliothek (FreeType, HarfBuzz, OpenJPEG, jbig2dec, lcms2mt, libjpeg, zlib, Brotli, Gumbo,
  cmark-gfm, extract; nicht eingebaut: MuJS, zint, zxing-cpp) – alles aus engine-build.lock.json.
- Qt (aus PySide6) und die in Qt 6.11.3 enthaltenen Fremdbibliotheken (qtbase src/3rdparty/*/qt_attribution.json).
- Python-Laufzeit (CPython, zlib, expat) der Build-Umgebung.
- Alle installierten Python-Pakete (direkt und indirekt, Programm und Build).

Quellen:
1. cve_review.json: geprüfte Liste bekannter Lücken (NVD, OSV, GHSA, Herstellerhinweise) mit Versionsbereichen
   (mehrere Bereiche für parallele Zweige), Korrektur-Commits (Backports), Schweregrad, Erreichbarkeit und
   begründeten Ausnahmen; dazu je Bestandteil ein Prüfvermerk (geprüfte Version/Commit, Datum, Quellen).
2. pypi.org (Feld «vulnerabilities», Daten aus OSV) für jedes installierte Python-Paket.
3. api.osv.dev: Abfrage per Commit für jeden eingebauten nativen Bestandteil mit bekanntem Commit
   (OSV kennt Git-Bereiche u. a. aus OSS-Fuzz). Treffer ohne Eintrag in cve_review.json = ungeprüft -> blockiert.

Regeln (fail-closed):
- kritisch (CVSS >= 9), hoch (>= 7) oder unbekannt, erreichbar oder Erreichbarkeit unklar: Release blockiert,
  ausser gültige Ausnahme. Nachweislich nicht enthaltener Code (Bibliothek nicht eingebaut) blockiert nicht.
- Ausnahme gültig nur mit: reason, owner, reviewed_by, date, expires, justification (CycloneDX-Kategorie),
  evidence (technischer Nachweis). date nicht in der Zukunft, expires nicht abgelaufen, höchstens 365 Tage
  nach date. Ungültige Ausnahmen sind ein Problem (Release blockiert), nicht nur «keine Ausnahme».
- Jeder eingebaute Bestandteil braucht einen Prüfvermerk für genau seine Version (bzw. seinen Commit), nicht
  älter als MAX_REVIEW_AGE_DAYS. Fehlt er, ist die Version unbekannt oder weicht sie ab: ungelöstes Risiko.
- Release ohne vollständige Online-Abfrage: blockiert.
"""
import datetime
import json
import platform
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_FILE = ROOT / "cve_review.json"
LOCK_FILE = ROOT / "engine-build.lock.json"
PYPI_URL = "https://pypi.org/pypi/%s/%s/json"
OSV_QUERY_URL = "https://api.osv.dev/v1/query"
BLOCKING = ("critical", "high", "unknown")
SEVERITY_ORDER = {"critical": 4, "high": 3, "unknown": 3, "medium": 2, "low": 1, "none": 0}
MAX_EXCEPTION_DAYS = 365
MAX_REVIEW_AGE_DAYS = 90
JUSTIFICATIONS = ("code_not_present", "code_not_reachable", "requires_configuration", "requires_dependency",
                  "requires_environment", "protected_by_compiler", "protected_at_runtime", "protected_at_perimeter",
                  "protected_by_mitigating_control")
# Kennungen: CVE, GitHub (GHSA), OSV, PyPI (PYSEC), Hersteller-/Datenbank-Kennungen ohne CVE (Mend «WS-»,
# Aikido «AIKIDO-»), eigene Befunde (PDFED-)
ID_RX = re.compile(r"^(CVE-\d{4}-\d{4,}|GHSA(-[23456789cfghjmpqrvwx]{4}){3}|OSV-\d{4}-\d+|PYSEC-\d{4}-\d+|"
                   r"WS-\d{4}-\d{4}|AIKIDO-\d{4}-\d+|PDFED-\d{3})$")
SHA_RX = re.compile(r"^[0-9a-f]{40}$")

# Name im Lock (thirdparty[].path) -> Schlüssel in cve_review.json
LOCK_KEYS = {"thirdparty/freetype": "freetype", "thirdparty/harfbuzz": "harfbuzz",
             "thirdparty/openjpeg": "openjpeg", "thirdparty/jbig2dec": "jbig2dec", "thirdparty/lcms2": "lcms2mt",
             "thirdparty/libjpeg": "libjpeg", "thirdparty/zlib": "zlib", "thirdparty/brotli": "brotli",
             "thirdparty/gumbo-parser": "gumbo", "thirdparty/cmark-gfm": "cmark-gfm", "thirdparty/extract": "extract",
             "thirdparty/mujs": "mujs", "thirdparty/zint": "zint", "thirdparty/zxing-cpp": "zxing-cpp"}

# Fremdbibliotheken in Qt (qtbase src/3rdparty/*/qt_attribution.json, Tag v6.11.3 geprüft 2026-12-01).
# (Schlüssel, Anzeigename, Version, Lizenz, im Programm enthalten?, Ort)
QT_THIRDPARTY = {
    "6.11.3": [
        ("qt-pcre2", "PCRE2 (Qt)", "10.49", "BSD-3-Clause", True, "Qt6Core"),
        ("qt-zlib", "zlib (Qt)", "1.3.2", "Zlib", True, "Qt6Core"),
        ("qt-double-conversion", "double-conversion (Qt)", "3.4.0", "BSD-3-Clause", True, "Qt6Core"),
        ("qt-tinycbor", "TinyCBOR (Qt)", "7.0", "MIT", True, "Qt6Core (QCbor*, im Programm nicht verwendet)"),
        ("qt-libpng", "libpng (Qt)", "1.6.59", "libpng-2.0", True, "Qt6Gui"),
        ("qt-freetype", "FreeType (Qt)", "2.15.0", "FTL", True, "Qt6Gui"),
        ("qt-harfbuzz", "HarfBuzz (Qt)", "14.6.0", "MIT", True, "Qt6Gui"),
        ("qt-md4c", "md4c (Qt)", "0.6.0", "MIT", True, "Qt6Gui (Markdown, im Programm nicht verwendet)"),
        ("qt-emoji-segmenter", "Emoji Segmenter (Qt)", "0.4.0", "Apache-2.0", True, "Qt6Gui"),
        ("qt-libjpeg-turbo", "libjpeg-turbo (Qt)", "3.2.0", "BSD-3-Clause", False, "nur qjpeg-Plugin (entfernt)"),
        ("qt-sqlite", "SQLite (Qt)", "3.54.0", "blessing", False, "nur QtSql (nicht im Programm)"),
    ],
}


class CveCheckError(Exception):
    pass


# --------------------------------------------------------------------------
# Versionen
# --------------------------------------------------------------------------
def _v(s):
    from packaging.version import Version, InvalidVersion
    s = re.sub(r"\.gfm\.", ".", str(s))                     # cmark-gfm: 0.29.0.gfm.13 -> 0.29.0.13
    try:
        return Version(s)
    except InvalidVersion:
        m = re.match(r"^\s*v?(\d+(?:\.\d+)*)", str(s))      # z. B. libjpeg «10  25-Jan-2026» -> 10
        if m:
            return Version(m.group(1))
        raise CveCheckError("Ungültige Versionsangabe: %r" % s)


def version_known(v):
    return bool(v) and not str(v).startswith("unbekannt")


def _in_one_range(v, r):
    if not isinstance(r, dict):
        raise CveCheckError("Versionsbereich muss ein Objekt sein: %r" % (r,))
    if r.get("introduced") is not None and v < _v(r["introduced"]):
        return False
    if r.get("last_affected") is not None and v > _v(r["last_affected"]):
        return False
    if r.get("fixed") is not None and v >= _v(r["fixed"]):
        return False
    return True                                       # ohne Obergrenze: alle Versionen ab introduced


def in_range(version, entry):
    """
    Liegt version im betroffenen Bereich des Eintrags?
    - Einfacher Bereich: introduced <= v <= last_affected bzw. v < fixed (Felder direkt im Eintrag).
    - Mehrere Bereiche (parallele Zweige, z. B. Qt 6.8 LTS / 6.11 / 6.12): Liste «affected». Betroffen, wenn die
      Version in IRGENDEINEM Bereich liegt (6.11.3 behoben, 6.12.0 – höhere Nummer, früher erschienen – betroffen).
    """
    v = _v(version)
    ranges = entry.get("affected")
    if ranges is not None:
        if not isinstance(ranges, list) or not ranges:
            raise CveCheckError("Eintrag %s: «affected» muss eine nicht leere Liste sein" % entry.get("id"))
        return any(_in_one_range(v, r) for r in ranges)
    return _in_one_range(v, entry)


def severity_of(entry):
    sev = str(entry.get("severity") or "").lower()
    if sev in SEVERITY_ORDER:
        return sev
    cvss = entry.get("cvss")
    if isinstance(cvss, (int, float)) and not isinstance(cvss, bool):
        return "critical" if cvss >= 9 else "high" if cvss >= 7 else "medium" if cvss >= 4 else "low"
    return "unknown"


def _date(s):
    return datetime.date.fromisoformat(str(s))


def exception_status(exc, today):
    """(gültig, Text). Gültig nur, wenn vollständig, technisch begründet, nicht in der Zukunft datiert, nicht
    abgelaufen und höchstens MAX_EXCEPTION_DAYS lang."""
    if not exc:
        return False, "keine Ausnahme"
    if not isinstance(exc, dict):
        return False, "Ausnahme hat ein ungültiges Format"
    missing = [k for k in ("reason", "owner", "reviewed_by", "date", "expires", "justification", "evidence")
               if not str(exc.get(k) or "").strip()]
    if missing:
        return False, "Ausnahme unvollständig (%s)" % ", ".join(missing)
    try:
        expires, date = _date(exc["expires"]), _date(exc["date"])
    except ValueError:
        return False, "Ausnahme mit ungültigem Datum"
    if date > today:
        return False, "Ausnahme mit Prüfdatum in der Zukunft (%s)" % exc["date"]
    if expires < today:
        return False, "Ausnahme abgelaufen am %s" % exc["expires"]
    if expires < date:
        return False, "Ausnahme läuft vor dem Prüfdatum ab"
    if (expires - date).days > MAX_EXCEPTION_DAYS:
        return False, "Ausnahme länger als %d Tage gültig (%s bis %s)" % (MAX_EXCEPTION_DAYS, exc["date"],
                                                                        exc["expires"])
    if exc["justification"] not in JUSTIFICATIONS:
        return False, "Ausnahme ohne gültige technische Begründung (justification=%r)" % exc["justification"]
    if len(str(exc["evidence"]).strip()) < 30:
        return False, "Ausnahme ohne ausreichenden technischen Nachweis (evidence)"
    return True, "%s (%s, %s bis %s)" % (exc["reason"], exc["justification"], exc["owner"], exc["expires"])


def needs_owner_confirmation(entry, today):
    """
    Ab 2.0.2 (Befund O13): Eine KI-gestützte Bewertung («nicht erreichbar» bzw. Ausnahme, erkennbar an
    ai_assessed=true oder «KI» in exception.reviewed_by) ersetzt keine menschliche Entscheidung. Sie gilt für einen
    Release erst, wenn der Inhaber sie durchgesehen und mit «owner_confirmed»: "JJJJ-MM-TT" (am Eintrag oder an
    der Ausnahme; nicht in der Zukunft) bestätigt hat. Rückgabe True = Bestätigung fehlt.
    """
    exc = entry.get("exception") if isinstance(entry.get("exception"), dict) else {}
    ai = bool(entry.get("ai_assessed")) or "KI" in str(exc.get("reviewed_by", ""))
    if not ai:
        return False
    conf = entry.get("owner_confirmed") or exc.get("owner_confirmed")
    if not conf:
        return True
    try:
        return _date(conf) > today
    except ValueError:
        return True


# --------------------------------------------------------------------------
# Datenbank prüfen
# --------------------------------------------------------------------------
def validate_db(db, today):
    """Formale Prüfung von cve_review.json. Rückgabe: Liste von Problemen (leer = in Ordnung)."""
    p = []
    if not isinstance(db, dict) or not isinstance(db.get("entries"), list):
        raise CveCheckError("cve_review.json: «entries» fehlt oder ist keine Liste")
    try:
        if _date(db.get("reviewed")) > today:
            p.append("cve_review.json: Prüfdatum «reviewed» liegt in der Zukunft (%s)" % db.get("reviewed"))
    except (TypeError, ValueError):
        p.append("cve_review.json: Prüfdatum «reviewed» fehlt oder ist ungültig")
    seen = set()
    for e in db["entries"]:
        eid = e.get("id") if isinstance(e, dict) else None
        if not eid or not ID_RX.match(str(eid)):
            p.append("Eintrag mit ungültiger Kennung: %r" % (eid,))
            continue
        key = (eid, e.get("component"))
        if key in seen:
            p.append("Eintrag %s/%s doppelt" % key)
        seen.add(key)
        if not e.get("component"):
            p.append("Eintrag %s ohne «component»" % eid)
        if severity_of(e) == "unknown" and str(e.get("severity") or "").lower() != "unknown":
            p.append("Eintrag %s ohne Schweregrad (severity/cvss)" % eid)
        if not e.get("sources"):
            p.append("Eintrag %s ohne Quelle" % eid)
        for c in e.get("fixed_commits") or []:
            if not SHA_RX.match(str(c)):
                p.append("Eintrag %s: ungültiger Korrektur-Commit %r" % (eid, c))
        try:
            rngs = e.get("affected") if e.get("affected") is not None else [e]
            if not isinstance(rngs, list) or not rngs:
                raise CveCheckError("«affected» muss eine nicht leere Liste sein")
            for r in rngs:
                for k in ("introduced", "last_affected", "fixed"):
                    if isinstance(r, dict) and r.get(k) is not None:
                        _v(r[k])
        except CveCheckError as ex:
            p.append("Eintrag %s: %s" % (eid, ex))
    for cname, rev in (db.get("components") or {}).items():
        try:
            if _date(rev.get("checked")) > today:
                p.append("Prüfvermerk %s: Datum in der Zukunft (%s)" % (cname, rev.get("checked")))
        except (TypeError, ValueError):
            p.append("Prüfvermerk %s: Datum fehlt oder ist ungültig" % cname)
        if not rev.get("sources"):
            p.append("Prüfvermerk %s ohne Quellen" % cname)
    return p


# --------------------------------------------------------------------------
# Bestandteile
# --------------------------------------------------------------------------
def installed_packages():
    """Alle installierten Python-Pakete der Build-Umgebung: [(name, version)]."""
    from importlib import metadata
    out = {}
    for d in metadata.distributions():
        name = (d.metadata["Name"] or "").strip()
        if name:
            out[name.lower().replace("_", "-")] = (name, d.version)
    return sorted(out.values(), key=lambda x: x[0].lower())


def load_engine_lock(path=LOCK_FILE):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as ex:
        raise CveCheckError("engine-build.lock.json nicht lesbar: %s" % ex)
    # build.bat ruft build.py mit -I auf (isoliert): dann liegt der Projektordner NICHT im Importpfad
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import enginelock                       # ab 2.1.0: Windows unverändert (oberste Ebene), Linux: platforms[...]
    return enginelock.select(data)


def native_components(lock=None, qt=None, python=None):
    """
    Alle nativen Bestandteile des Programms: {schlüssel: {"version", "commit", "linked", "fixes", "origin"}}.
    lock: engine-build.lock.json (ohne Lock: MuPDF «unbekannt» -> ungelöstes Risiko).
    """
    comps = {}
    if python is None:
        python = platform.python_version()
    comps["python"] = {"version": python, "linked": True, "origin": "Python-Laufzeit"}
    try:
        import zlib
        comps["python-zlib"] = {"version": zlib.ZLIB_RUNTIME_VERSION, "linked": True, "origin": "Python-Laufzeit",
                                "covered_by": "python"}
    except Exception:
        pass
    try:
        import pyexpat
        comps["python-expat"] = {"version": pyexpat.EXPAT_VERSION.replace("expat_", ""), "linked": True,
                                 "origin": "Python-Laufzeit", "covered_by": "python"}
    except Exception:
        pass
    if lock:
        mu = lock.get("mupdf") or {}
        comps["mupdf"] = {"version": mu.get("version"), "commit": mu.get("commit"), "linked": True,
                          # nur im Build per git merge-base nachgewiesene Vorfahren des Build-Commits
                          "fixes": sorted(mu.get("required_fixes") or {}),
                          "origin": "PDF-Engine (engine-build.lock.json)"}
        comps["pymupdf"] = {"version": (lock.get("pymupdf") or {}).get("version"), "linked": True,
                            "origin": "PDF-Engine (engine-build.lock.json)"}
        for t in lock.get("thirdparty") or []:
            key = LOCK_KEYS.get(t.get("path"), (t.get("path") or "?").rsplit("/", 1)[-1])
            comps[key] = {"version": t.get("version"), "commit": t.get("commit"), "linked": bool(t.get("linked")),
                          "fixes": sorted(t.get("verified_fixes") or {}),
                          "origin": "in MuPDF eingebaut" if t.get("linked") else "Quelle vorhanden, nicht eingebaut"}
    else:
        comps["mupdf"] = {"version": "unbekannt (engine-build.lock.json fehlt)", "linked": True,
                          "origin": "PDF-Engine"}
    if qt is None:
        try:
            from PySide6 import QtCore
            qt = QtCore.qVersion()
        except Exception:
            qt = None
    if qt:
        comps["qt"] = {"version": qt, "linked": True, "origin": "PySide6"}
        table = QT_THIRDPARTY.get(qt)
        if table is None:
            comps["qt-thirdparty"] = {"version": "unbekannt (Qt %s nicht erfasst)" % qt, "linked": True,
                                      "origin": "Qt"}
        for key, _name, ver, _lic, linked, where in table or []:
            comps[key] = {"version": ver, "linked": linked, "origin": where}
    return comps


def flat_versions(comps):
    return {k: c.get("version") for k, c in comps.items()}


# --------------------------------------------------------------------------
# Online-Quellen
# --------------------------------------------------------------------------
def _json_request(url, data=None, timeout=20):
    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json",
                                                          "Content-Type": "application/json",
                                                          "User-Agent": "pdf-editor-cve-check"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.status != 200:
            raise CveCheckError("%s antwortet mit %s" % (url.split("/")[2], r.status))
        raw = r.read(20 * 1024 * 1024 + 1)
        if len(raw) > 20 * 1024 * 1024:
            raise CveCheckError("Antwort von %s zu gross" % url.split("/")[2])
        return json.loads(raw.decode("utf-8"))


def fetch_pypi(name, version, timeout=20):
    """Lücken-Liste eines Pakets von pypi.org (nur beim Bauen)."""
    data = _json_request(PYPI_URL % (name, version), timeout=timeout)
    vulns = data.get("vulnerabilities")
    if not isinstance(vulns, list):
        raise CveCheckError("Antwort von pypi.org ohne Lücken-Liste für %s %s" % (name, version))
    return vulns


def fetch_osv_commit(commit, timeout=30):
    """OSV-Abfrage per Commit (alle Seiten). Rückgabe: Liste von {id, aliases, summary, severity}."""
    out, token = [], None
    for _ in range(20):
        q = {"commit": commit}
        if token:
            q["page_token"] = token
        data = _json_request(OSV_QUERY_URL, q, timeout=timeout)
        if not isinstance(data, dict):
            raise CveCheckError("Antwort von api.osv.dev ungültig")
        for v in data.get("vulns") or []:
            out.append({"id": v.get("id"), "aliases": list(v.get("aliases") or []),
                        "summary": (v.get("summary") or v.get("details") or "")[:200],
                        "withdrawn": bool(v.get("withdrawn"))})
        token = data.get("next_page_token")
        if not token:
            return out
    raise CveCheckError("api.osv.dev: zu viele Ergebnisseiten für %s" % commit)


# --------------------------------------------------------------------------
# Auswertung
# --------------------------------------------------------------------------
def _component_review(db, key, comp, today):
    """Prüfvermerk für genau diese Version/diesen Commit vorhanden und aktuell? -> None oder Problemtext."""
    rev = (db.get("components") or {}).get(key)
    ver = comp.get("version")
    if not rev:
        return "%s %s: kein Prüfvermerk in cve_review.json (ungeprüft)" % (key, ver)
    if key == "python":
        branch = ".".join(str(ver).split(".")[:2])
        mins = rev.get("min_versions") or {}
        if branch not in mins:
            return "python %s: Zweig %s nicht geprüft bzw. ohne aktuelle Windows-Sicherheitsversionen (%s)" % (
                ver, branch, rev.get("note", ""))
        if _v(ver) < _v(mins[branch]):
            return "python %s: älter als der geprüfte Sicherheitsstand %s" % (ver, mins[branch])
    else:
        if not version_known(ver) and not (comp.get("commit") and rev.get("commit") == comp.get("commit")):
            return "%s: Version unbekannt und Commit nicht geprüft – ungelöstes Risiko" % key
        if comp.get("commit") and rev.get("commit") and rev["commit"] != comp["commit"]:
            return "%s: Commit %s weicht vom geprüften %s ab" % (key, comp["commit"][:12], rev["commit"][:12])
        if version_known(ver) and str(rev.get("version")) != str(ver):
            return "%s: Version %s nicht geprüft (Prüfvermerk für %s)" % (key, ver, rev.get("version"))
    try:
        age = (today - _date(rev.get("checked"))).days
    except (TypeError, ValueError):
        return "%s: Prüfvermerk ohne gültiges Datum" % key
    if age > MAX_REVIEW_AGE_DAYS:
        return "%s: Prüfvermerk älter als %d Tage (%s) – erneut gegen NVD/OSV/Hersteller prüfen" % (
            key, MAX_REVIEW_AGE_DAYS, rev.get("checked"))
    return None


def evaluate(db, comps, packages, pypi_results, today=None, release=False, online_ok=True, osv_results=None):
    """
    db: Inhalt von cve_review.json; comps: native_components() (oder {name: version}); packages: [(name, version)];
    pypi_results: {name: [vulns] | Exception}; osv_results: {komponente: [vulns] | Exception} oder None.
    Rückgabe: Bericht (dict).
    """
    today = today or datetime.date.today()
    comps = {k: (c if isinstance(c, dict) else {"version": c, "linked": True}) for k, c in comps.items()}
    findings = []
    problems = validate_db(db, today)
    # 1. Prüfvermerke: jeder eingebaute Bestandteil muss für genau diese Version geprüft sein
    for key, comp in sorted(comps.items()):
        if comp.get("linked", True) and not comp.get("covered_by"):
            msg = _component_review(db, key, comp, today)
            if msg:
                problems.append(msg)
    # 2. Einträge der geprüften Liste
    known_ids = {}
    owner_pending = []                                      # ab 2.0.2: KI-Bewertungen ohne Bestätigung
    for e in db.get("entries", []):
        comp_key = e.get("component")
        for i in [e.get("id")] + list(e.get("aliases") or []):
            known_ids.setdefault((comp_key, i), e)
        if comp_key not in comps:
            continue
        comp = comps[comp_key]
        version = comp.get("version")
        if not version_known(version):
            findings.append(dict(id=e["id"], component=comp_key, version=version, severity=severity_of(e),
                                 status="unklar", blocking=severity_of(e) in BLOCKING, reachable=e.get("reachable"),
                                 note="Version unbekannt – Betroffenheit nicht feststellbar", source="cve_review.json"))
            continue
        try:
            affected = in_range(version, e)
        except CveCheckError as ex:
            problems.append("Eintrag %s: %s" % (e.get("id"), ex))
            continue
        fixed_by = sorted(set(e.get("fixed_commits") or []) & set(comp.get("fixes") or []))
        if affected and fixed_by:
            findings.append(dict(id=e["id"], component=comp_key, version=version, severity=severity_of(e),
                                 status="behoben (Korrektur-Commit enthalten)", blocking=False, reachable=None,
                                 note="Korrektur %s im gebauten Stand nachgewiesen (Vorfahr des Build-Commits)"
                                      % ", ".join(c[:12] for c in fixed_by), source="cve_review.json"))
            continue
        if not affected:
            if e.get("unclear_for") and _v(e["unclear_for"]) == _v(version):
                findings.append(dict(id=e["id"], component=comp_key, version=version, severity=severity_of(e),
                                     status="unklar", blocking=False, note=e.get("summary", ""),
                                     source="cve_review.json"))
            continue
        sev = severity_of(e)
        exc = e.get("exception")
        ok_exc, why = exception_status(exc, today)
        if exc and not ok_exc:
            problems.append("Ungültige Ausnahme für %s (%s): %s" % (e["id"], comp_key, why))
        if not comp.get("linked", True):
            findings.append(dict(id=e["id"], component=comp_key, version=version, severity=sev,
                                 status="nicht enthalten", blocking=False, reachable=False,
                                 note="Bibliothek ist im Programm nicht eingebaut (%s)" % comp.get("origin", ""),
                                 source="cve_review.json"))
            continue
        blocking = sev in BLOCKING and not ok_exc              # hoch/kritisch/unbekannt braucht IMMER eine Ausnahme
        status = "Ausnahme" if ok_exc else "nicht erreichbar" if e.get("reachable") is False else "offen"
        if status in ("Ausnahme", "nicht erreichbar") and needs_owner_confirmation(e, today):
            owner_pending.append("%s (%s)" % (e["id"], comp_key))
        findings.append(dict(id=e["id"], component=comp_key, version=version, severity=sev,
                             status=status, blocking=blocking,
                             reachable=e.get("reachable"), source="cve_review.json",
                             note=why if ok_exc else e.get("reachability", e.get("summary", ""))))
    # 3. OSV per Commit (native Bestandteile)
    for key, res in sorted((osv_results or {}).items()):
        comp = comps.get(key, {})
        if isinstance(res, Exception) or res is None:
            problems.append("%s: OSV-Abfrage per Commit fehlgeschlagen (%s)" % (key, type(res).__name__
                                                                                if res else "fehlt"))
            continue
        for vul in res:
            if vul.get("withdrawn"):
                continue
            ids = [vul.get("id")] + list(vul.get("aliases") or [])
            if any((key, i) in known_ids for i in ids):
                continue                                  # in cve_review.json bewertet (siehe oben)
            findings.append(dict(id=next((i for i in ids if i and i.startswith("CVE-")), vul.get("id")),
                                 aliases=ids, component=key, version=comp.get("version"), severity="unknown",
                                 status="offen", blocking=comp.get("linked", True), reachable=None,
                                 source="api.osv.dev (Commit %s)" % str(comp.get("commit"))[:12],
                                 note="OSV meldet eine Lücke für diesen Commit, die in cve_review.json noch nicht "
                                      "bewertet ist: %s" % vul.get("summary", "")))
    # 4. Python-Pakete über pypi.org
    exc_map = {}
    for x in db.get("pypi_exceptions", []):
        for key in [x.get("id")] + list(x.get("aliases") or []):
            if key:
                exc_map[key] = x
    seen = set()
    for name, version in packages:
        res = pypi_results.get(name)
        if isinstance(res, Exception) or res is None:
            if res is not None or online_ok:
                problems.append("%s %s: nicht online geprüft (%s)" % (name, version,
                                                                     type(res).__name__ if res else "fehlt"))
            continue
        for vul in res:
            if vul.get("withdrawn"):
                continue
            ids = [vul.get("id")] + list(vul.get("aliases") or [])
            exc = next((exc_map[i] for i in ids if i in exc_map), None)
            if exc and exc.get("package") and exc["package"].lower() != name.lower():
                exc = None
            ok_exc, why = exception_status(exc, today)
            if exc and not ok_exc:
                problems.append("Ungültige Ausnahme für %s (%s): %s" % (vul.get("id"), name, why))
            # ab 2.1.1: auch Ausnahmen für Python-Pakete brauchen bei KI-Bewertung die Bestätigung des Inhabers
            if exc and ok_exc and needs_owner_confirmation({"exception": exc, "ai_assessed": exc.get("ai_assessed"),
                                                            "owner_confirmed": exc.get("owner_confirmed")}, today):
                owner_pending.append("%s (%s)" % (vul.get("id"), name))
            cve = next((i for i in ids if i and i.startswith("CVE-")), vul.get("id"))
            if (name, cve) in seen:                   # gleiche Lücke unter GHSA- und PYSEC-Kennung
                continue
            seen.add((name, cve))
            findings.append(dict(id=cve, aliases=ids, component=name, version=version, severity="unknown",
                                 status="Ausnahme" if ok_exc else "offen", blocking=not ok_exc, reachable=None,
                                 fixed_in=vul.get("fixed_in") or [], source="pypi.org (OSV)",
                                 note=why if exc else "PyPI/OSV meldet eine Lücke (Schweregrad nicht angegeben)"))
    if release and not online_ok:
        problems.append("Release ohne vollständige Online-Prüfung – nicht erlaubt (fail-closed)")
    if owner_pending and release:
        problems.append("KI-gestützte Bewertungen ohne Bestätigung durch den Inhaber (owner_confirmed fehlt): %s"
                        % ", ".join(owner_pending))
    blocking = [f for f in findings if f["blocking"]]
    report = {"date": today.isoformat(), "release": release, "online": online_ok,
              "components": flat_versions(comps),
              "component_details": comps,
              "packages": [{"name": n, "version": v} for n, v in packages], "findings": findings,
              "problems": problems, "db_reviewed": db.get("reviewed"), "owner_pending": owner_pending}
    report["complete"] = bool(online_ok and not problems)
    report["blocked"] = bool(release and (blocking or problems or not online_ok))
    return report


def run(release=False, online=True, fetch=fetch_pypi, fetch_osv=fetch_osv_commit, db_file=DB_FILE, today=None,
        packages=None, comps=None, engine_lock=None, lock_file=LOCK_FILE, log=print):
    try:
        db = json.loads(Path(db_file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        raise CveCheckError("cve_review.json nicht lesbar: %s" % ex)
    if not isinstance(db, dict):
        raise CveCheckError("cve_review.json hat ein ungültiges Format")
    packages = installed_packages() if packages is None else packages
    if comps is None:
        lock = engine_lock if engine_lock is not None else load_engine_lock(lock_file)
        comps = native_components(lock)
    results, osv, online_ok = {}, {}, online
    if online:
        log("CVE-Prüfung: pypi.org für %d Pakete, api.osv.dev für native Bestandteile (nur beim Bauen)"
            % len(packages))
        for name, version in packages:
            try:
                results[name] = fetch(name, version)
            except Exception as ex:                       # pragma: no cover - je nach Netz
                results[name] = ex
        for key, c in comps.items():
            if isinstance(c, dict) and c.get("linked", True) and c.get("commit") and SHA_RX.match(str(c["commit"])):
                try:
                    osv[key] = fetch_osv(c["commit"])
                except Exception as ex:                   # pragma: no cover - je nach Netz
                    osv[key] = ex
        online_ok = not any(isinstance(r, Exception) for r in list(results.values()) + list(osv.values()))
    report = evaluate(db, comps, packages, results, today=today, release=release, online_ok=online_ok,
                      osv_results=osv if online else None)
    if not online:
        report["problems"].append("Online-Prüfung (pypi.org, api.osv.dev) ausgelassen (--offline) – UNVOLLSTÄNDIG")
        report["online"] = False
        report["complete"] = False
        if release:
            report["blocked"] = True
    return report


def exit_code(rep):
    if rep["blocked"]:
        return 2
    if not rep.get("complete") or rep["problems"] or any(f["blocking"] or f["status"] in ("offen", "unklar")
                                                          for f in rep["findings"]):
        return 1
    return 0


def format_report(rep):
    lines = ["CVE-Prüfung %s (Liste geprüft: %s, online: %s, vollständig: %s)" % (
        rep["date"], rep.get("db_reviewed"), "ja" if rep["online"] else "NEIN",
        "ja" if rep.get("complete") else "NEIN")]
    lines.append("Bestandteile: " + ", ".join("%s %s" % kv for kv in sorted(rep["components"].items())))
    for f in sorted(rep["findings"], key=lambda f: (-SEVERITY_ORDER.get(f["severity"], 0), f["id"])):
        lines.append("  [%s] %s %s %s – %s%s: %s" % (
            "BLOCKIERT" if f["blocking"] else f["status"], f["id"], f["component"], f["version"], f["severity"],
            " (behoben in %s)" % ", ".join(f["fixed_in"]) if f.get("fixed_in") else "", f.get("note", "")))
    for p in rep["problems"]:
        lines.append("  [PROBLEM] " + p)
    if rep.get("owner_pending") and not rep.get("release"):
        lines.append("  [HINWEIS] Vom Inhaber noch zu bestätigen (blockiert --release): "
                     + ", ".join(rep["owner_pending"]))
    if not rep["findings"]:
        lines.append("  keine bekannten Lücken gefunden")
    lines.append("Ergebnis: %s" % ("RELEASE BLOCKIERT" if rep["blocked"] else
                                   "ok" if exit_code(rep) == 0 else "UNVOLLSTÄNDIG bzw. offene Punkte"))
    return "\n".join(lines)


def main(argv):
    release = "--release" in argv
    online = "--offline" not in argv
    lock_file = LOCK_FILE
    if "--lock" in argv:
        lock_file = Path(argv[argv.index("--lock") + 1])
    try:
        rep = run(release=release, online=online, lock_file=lock_file)
    except CveCheckError as ex:
        print("[FEHLER] CVE-Prüfung nicht durchführbar: %s" % ex)
        return 3
    print(format_report(rep))
    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    (out / "cve-report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str),
                                          encoding="utf-8")
    return exit_code(rep)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
