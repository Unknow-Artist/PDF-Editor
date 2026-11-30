# -*- coding: utf-8 -*-
"""
CVE-Prüfung beim Bauen (nur Build – ist NICHT Teil des fertigen Programms).

    python cve_check.py               -> Prüfung wie beim normalen Build (Warnungen, kein Abbruch)
    python cve_check.py --release     -> wie beim Release-Build: kritische/hohe/unbekannte Lücken ohne
                                         gültige Ausnahme brechen ab (Exit-Code 2)
    python cve_check.py --offline     -> ohne Abfrage bei pypi.org (beim Release-Build nicht erlaubt)

Quellen:
1. cve_review.json – geprüfte Liste bekannter Lücken der C-Bibliotheken (MuPDF, Qt) mit Versionsbereichen,
   Schweregrad und begründeten Ausnahmen (Grund, Prüfer, Datum, Ablaufdatum).
2. pypi.org (nur beim Bauen, gleiche Quelle wie pip): für JEDES installierte Paket der Build-Umgebung
   (Programm- und Build-Pakete, auch pip/setuptools) das Feld «vulnerabilities» der PyPI-JSON-Schnittstelle
   (Daten aus der OSV-Datenbank). PyPI liefert keinen Schweregrad -> gilt als «unbekannt» und blockiert
   den Release, solange keine begründete Ausnahme vorliegt.

Regeln:
- kritisch (CVSS >= 9), hoch (>= 7) oder unbekannt: Release blockiert, ausser gültige Ausnahme
- mittel/niedrig: Warnung, im Bericht aufgeführt
- Ausnahme gültig nur mit reason, reviewed_by, date und noch nicht abgelaufenem expires
- Release ohne erfolgreiche Online-Abfrage: blockiert (fail-closed)

Ergebnis: Bericht (dict), der auch in die SBOM übernommen wird.
"""
import datetime
import json
import platform
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_FILE = ROOT / "cve_review.json"
PYPI_URL = "https://pypi.org/pypi/%s/%s/json"
BLOCKING = ("critical", "high", "unknown")
SEVERITY_ORDER = {"critical": 4, "high": 3, "unknown": 3, "medium": 2, "low": 1, "none": 0}


class CveCheckError(Exception):
    pass


# --------------------------------------------------------------------------
# Versionen
# --------------------------------------------------------------------------
def _v(s):
    from packaging.version import Version, InvalidVersion
    try:
        return Version(str(s))
    except InvalidVersion:
        raise CveCheckError("Ungültige Versionsangabe: %r" % s)


def _in_one_range(v, r):
    if "introduced" in r and v < _v(r["introduced"]):
        return False
    if "last_affected" in r and v > _v(r["last_affected"]):
        return False
    if "fixed" in r and v >= _v(r["fixed"]):
        return False
    return True                                       # ohne Obergrenze: alle Versionen ab introduced


def in_range(version, entry):
    """
    Liegt version im betroffenen Bereich des Eintrags?
    - Einfacher Bereich: introduced <= v <= last_affected bzw. v < fixed (Felder direkt im Eintrag).
    - Mehrere Bereiche (ab 1.9.4, nötig für Qt mit parallelen Zweigen 6.8 LTS / 6.11 / 6.12): Liste «affected»
      mit solchen Bereichen. Betroffen, wenn die Version in IRGENDEINEM Bereich liegt. Beispiel CVE-2026-105924:
      6.11.3 ist behoben, 6.12.0 (höhere Nummer, aber früher erschienen) ist betroffen.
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
    if isinstance(cvss, (int, float)):
        return "critical" if cvss >= 9 else "high" if cvss >= 7 else "medium" if cvss >= 4 else "low"
    return "unknown"


def exception_status(exc, today):
    """(gültig, Grund-Text)"""
    if not exc:
        return False, "keine Ausnahme"
    missing = [k for k in ("reason", "reviewed_by", "date", "expires") if not str(exc.get(k) or "").strip()]
    if missing:
        return False, "Ausnahme unvollständig (%s)" % ", ".join(missing)
    try:
        expires = datetime.date.fromisoformat(exc["expires"])
        datetime.date.fromisoformat(exc["date"])
    except ValueError:
        return False, "Ausnahme mit ungültigem Datum"
    if expires < today:
        return False, "Ausnahme abgelaufen am %s" % exc["expires"]
    return True, exc["reason"]


# --------------------------------------------------------------------------
# Komponenten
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


def native_components():
    """Versionen der C-Bibliotheken im Programm (MuPDF, Qt) und von Python."""
    comps = {"python": platform.python_version()}
    try:
        import pymupdf
        comps["mupdf"] = pymupdf.VersionFitz
        comps["pymupdf"] = pymupdf.VersionBind
    except Exception:
        pass
    try:
        from PySide6 import QtCore
        comps["qt"] = QtCore.qVersion()
    except Exception:
        pass
    return comps


# --------------------------------------------------------------------------
# Online: pypi.org
# --------------------------------------------------------------------------
def fetch_pypi(name, version, timeout=20):
    """Lädt die Lücken-Liste eines Pakets von pypi.org (nur beim Bauen)."""
    req = urllib.request.Request(PYPI_URL % (name, version), headers={"Accept": "application/json",
                                                                     "User-Agent": "pdf-editor-cve-check"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.status != 200:
            raise CveCheckError("pypi.org antwortet mit %s" % r.status)
        data = json.loads(r.read(5 * 1024 * 1024).decode("utf-8"))
    vulns = data.get("vulnerabilities")
    if not isinstance(vulns, list):
        raise CveCheckError("Antwort von pypi.org ohne Lücken-Liste für %s %s" % (name, version))
    return vulns


# --------------------------------------------------------------------------
# Auswertung
# --------------------------------------------------------------------------
def evaluate(db, comps, packages, pypi_results, today=None, release=False, online_ok=True):
    """
    db: Inhalt von cve_review.json; comps: native_components(); packages: [(name, version)];
    pypi_results: {name: [vulns]} oder {name: Exception}. Rückgabe: Bericht (dict).
    """
    today = today or datetime.date.today()
    findings, problems = [], []
    for e in db.get("entries", []):
        comp = e.get("component")
        if comp not in comps:
            continue
        version = comps[comp]
        if not in_range(version, e):
            if e.get("unclear_for") and _v(e["unclear_for"]) == _v(version):
                findings.append(dict(id=e["id"], component=comp, version=version, severity=severity_of(e),
                                     status="unklar", blocking=False, note=e.get("summary", "")))
            continue
        sev = severity_of(e)
        ok_exc, why = exception_status(e.get("exception"), today)
        blocking = sev in BLOCKING and not ok_exc
        findings.append(dict(id=e["id"], component=comp, version=version, severity=sev,
                             status="Ausnahme" if ok_exc else "offen", blocking=blocking,
                             reachable=e.get("reachable"), note=why if (ok_exc or e.get("exception")) else
                             e.get("reachability", e.get("summary", ""))))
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
            ok_exc, why = exception_status(exc, today)
            cve = next((i for i in ids if i and i.startswith("CVE-")), vul.get("id"))
            if (name, cve) in seen:                   # gleiche Lücke unter GHSA- und PYSEC-Kennung
                continue
            seen.add((name, cve))
            findings.append(dict(id=cve, aliases=ids, component=name, version=version, severity="unknown",
                                 status="Ausnahme" if ok_exc else "offen", blocking=not ok_exc,
                                 fixed_in=vul.get("fixed_in") or [], note=why if exc else
                                 "PyPI/OSV meldet eine Lücke (Schweregrad nicht angegeben)"))
    blocking = [f for f in findings if f["blocking"]]
    if release and not online_ok:
        problems.append("Release ohne Online-Prüfung bei pypi.org – nicht erlaubt (fail-closed)")
    report = {"date": today.isoformat(), "release": release, "online": online_ok, "components": comps,
              "packages": [{"name": n, "version": v} for n, v in packages], "findings": findings,
              "problems": problems, "db_reviewed": db.get("reviewed")}
    report["blocked"] = bool(release and (blocking or problems))
    return report


def run(release=False, online=True, fetch=fetch_pypi, db_file=DB_FILE, today=None, packages=None, comps=None,
        log=print):
    try:
        db = json.loads(Path(db_file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        raise CveCheckError("cve_review.json nicht lesbar: %s" % ex)
    packages = installed_packages() if packages is None else packages
    comps = native_components() if comps is None else comps
    results, online_ok = {}, online
    if online:
        log("CVE-Prüfung: Abfrage bei pypi.org für %d Pakete (nur beim Bauen)" % len(packages))
        for name, version in packages:
            try:
                results[name] = fetch(name, version)
            except Exception as ex:                       # pragma: no cover - je nach Netz
                results[name] = ex
        if any(isinstance(r, Exception) for r in results.values()):
            online_ok = all(not isinstance(r, Exception) for r in results.values())
    report = evaluate(db, comps, packages, results, today=today, release=release, online_ok=online_ok)
    if not online:
        report["problems"].append("Online-Prüfung bei pypi.org ausgelassen (--offline)")
        report["online"] = False
        if release:
            report["blocked"] = True
    return report


def format_report(rep):
    lines = ["CVE-Prüfung %s (Liste geprüft: %s, online: %s)" % (rep["date"], rep.get("db_reviewed"),
                                                                    "ja" if rep["online"] else "NEIN")]
    lines.append("Komponenten: " + ", ".join("%s %s" % kv for kv in sorted(rep["components"].items())))
    for f in sorted(rep["findings"], key=lambda f: (-SEVERITY_ORDER.get(f["severity"], 0), f["id"])):
        lines.append("  [%s] %s %s %s – %s%s: %s" % (
            "BLOCKIERT" if f["blocking"] else f["status"], f["id"], f["component"], f["version"], f["severity"],
            " (behoben in %s)" % ", ".join(f["fixed_in"]) if f.get("fixed_in") else "", f.get("note", "")))
    for p in rep["problems"]:
        lines.append("  [PROBLEM] " + p)
    if not rep["findings"]:
        lines.append("  keine bekannten Lücken gefunden")
    lines.append("Ergebnis: %s" % ("RELEASE BLOCKIERT" if rep["blocked"] else "ok"))
    return "\n".join(lines)


def main(argv):
    release = "--release" in argv
    online = "--offline" not in argv
    rep = run(release=release, online=online)
    print(format_report(rep))
    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    (out / "cve-report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str),
                                          encoding="utf-8")
    return 2 if rep["blocked"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
