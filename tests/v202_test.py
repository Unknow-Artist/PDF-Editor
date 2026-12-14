# -*- coding: utf-8 -*-
"""
Regressionstests der Sicherheitsüberarbeitung 2.0.2.

  A  F05/O5   boxes.py liest Inhaltsströme nur begrenzt (Dekompressionsbombe im Seiteninhalt)
  B  F18/O12  Speichern: Austausch der Zwischendatei verhindert/erkannt VOR dem Ersetzen, Original bleibt
  C  O9/O8    Dienst-Job: CPU-Obergrenze, LPAC (eingebaut, standardmässig aus) – Windows-Teile nur statisch
  D  neu      Oberfläche: DLL-Laderichtlinie (Windows)
  E  neu      Unbekannte Aktionsarten und XFA: gemeldet, «nicht vollständig überprüft», beim Bereinigen entfernt
  F  §10      Geschützte Ansicht (Herkunft, aktive Inhalte, Sperre aller ändernden Operationen, Freigabe)
  G  neu      Deinstallation: persönliche Daten nur nach ausdrücklicher Zustimmung (still = nichts löschen)
  H  O13/O14  CVE-Prüfung: KI-Bewertungen blockieren den Release bis zur Bestätigung; OSV-2026-962 bewertet

Nur selbst erzeugte, harmlose Testdaten. Windows-spezifische Eigenschaften werden unter Linux NICHT als bestätigt
gezählt (ts.skip). Aufruf: python tests/v202_test.py
"""
import datetime
import json
import os
import re
import stat
import struct
import subprocess
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-v202-")
ts.allow_dev_engine()
import security as sec  # noqa: E402
sec.block_network()
from PySide6.QtWidgets import QApplication  # noqa: E402
import pdf_editor as pe  # noqa: E402
import protectedview as pv  # noqa: E402
import protocol  # noqa: E402
import limits  # noqa: E402
import sandbox  # noqa: E402
import secstate  # noqa: E402
import dllguard  # noqa: E402
import cve_check  # noqa: E402
fz = ts.engine()                                          # Prüfstand
import boxes as bx  # noqa: E402
import engine as eng  # noqa: E402

MB = 1024 * 1024
ROOT = ts.ROOT
WIN = sys.platform == "win32"


def bomb(size):
    """Inhaltsstrom aus Leerzeichen mit eingestreuten Zufallsbytes: Verhältnis ca. 80:1. Bewusst UNTER der
    eingebauten Bomben-Erkennung von MuPDF (Verhältnis > 200:1 wird dort schon abgelehnt) – genau solche Ströme
    hat die Engine bis 2.0.1 in boxes.py vollständig entpackt."""
    c = zlib.compressobj(6)
    out, done = [], 0
    while done < size:
        piece = b"".join(os.urandom(150) + b" " * 14850 for _ in range(64))          # 960'000 Byte
        out.append(c.compress(piece))
        done += len(piece)
    out.append(c.flush())
    return b"".join(out)


def src(name):
    with open(os.path.join(ROOT, name), encoding="utf-8-sig") as f:
        return f.read()


# ==========================================================================================================
print("\n== A: boxes.py – begrenztes Lesen der Inhaltsströme (F05/O5) ==")
d = fz.open()
pg = d.new_page()
pg.insert_text((72, 100), "Seite mit Bombe", fontsize=12)
x = d.get_new_xref()
d.update_object(x, "<<>>")
d.update_stream(x, bomb(256 * MB), compress=False)
d.xref_set_key(x, "Filter", "/FlateDecode")
conts = pg.get_contents()
d.xref_set_key(pg.xref, "Contents", "[%s]" % " ".join("%d 0 R" % k for k in conts + [x]))
bomb_pdf = os.path.join(_WORK, "inhalt-bombe.pdf")
d.save(bomb_pdf)
check("Test-PDF mit 256-MB-Inhaltsstrom ist klein (Verhältnis ~80:1)", os.path.getsize(bomb_pdf) < 6 * MB,
      "%d Byte" % os.path.getsize(bomb_pdf))

PROBE = r"""
import sys, json, resource, time
sys.path.insert(0, %(root)r)
import pymupdf as fz
import boxes as bx, security as sec
d = fz.open(%(pdf)r)
p = d[0]
r0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
t0 = time.time()
mode = %(mode)r
if mode == "neu":
    try:
        bx.page_content(d, p)
        err = None
    except sec.SecurityError as ex:
        err = str(ex)
    boxes = bx.list_boxes(d, 0)
    out = {"err": err, "boxes": len(boxes)}
else:
    out = {"len": len(p.read_contents())}                       # Gegenprobe: Engine entpackt unbegrenzt
r1 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
out.update(rss_kb=r1 - r0, sec=round(time.time() - t0, 2))
print("ERG=" + json.dumps(out))
"""
res = {}
for mode in ("neu", "alt"):
    if os.name != "posix":
        break
    r = subprocess.run([sys.executable, "-I", "-c", PROBE % {"root": ROOT, "pdf": bomb_pdf, "mode": mode}],
                       capture_output=True, text=True, timeout=300)
    m = re.search(r"ERG=(\{.*\})", r.stdout)
    res[mode] = json.loads(m.group(1)) if m else {"fehler": r.stderr[-400:]}
if os.name == "posix":
    neu, alt = res["neu"], res["alt"]
    check("boxes.page_content: Inhaltsstrom über der Grenze -> SecurityError (kein vollständiges Entpacken)",
          neu.get("err") and "zu gross" in neu["err"], neu)
    check("boxes.list_boxes auf der Bomben-Seite: keine Felder, kein Absturz (fail-safe)", neu.get("boxes") == 0, neu)
    check("Spitzenspeicher begrenzt (< 150 MB zusätzlich, Grenze %d MB je Seite)" % (limits.MAX_STREAM_DECODE // MB),
          0 <= neu.get("rss_kb", 1 << 40) < 150 * 1024, "+%s KB in %s s" % (neu.get("rss_kb"), neu.get("sec")))
    check("Gegenprobe: page.read_contents() (bis 2.0.1 in boxes.py) entpackt die 256 MB vollständig",
          alt.get("len", 0) >= 256 * MB and alt.get("rss_kb", 0) > 200 * 1024, alt)
else:
    ts.skip("Speichermessung Inhaltsstrom-Bombe", "ru_maxrss nur unter POSIX")
code = src("boxes.py")
check("boxes.py: kein page.read_contents()/doc.xref_stream() mehr im Code (nur noch begrenztes Lesen)",
      not re.search(r"^(?!\s*#).*\b(read_contents\(\)|xref_stream\()", "\n".join(
          ln for ln in code.splitlines() if not ln.strip().startswith(("\"", "'", "#", "limits.", "Obergrenze"))),
          re.M) and code.count("stream(doc, c)") >= 5, "")
# Normale Felder funktionieren weiter (Umfang: tests/boxes_test.py)
nd = fz.open()
nd.new_page()
name = bx.create(nd, 0, (72, 72), {"v": 1, "kind": "text", "segs": [["Feldtext", False, False, 0]], "font": {"family": "sans"}, "size": 12})
check("Normales Textfeld: anlegen, finden, verschieben (begrenztes Lesen bricht nichts)",
      [b.name for b in bx.list_boxes(nd, 0)] == [name] and bx.move(nd, 0, name, 10, 10))

# ==========================================================================================================
print("\n== B: Speichern – Austausch der Zwischendatei (F18/O12) ==")
buf, size = sec.rename_info_buffer("\\\\?\\C:\\Daten\\Bericht.pdf")
name_b = "\\\\?\\C:\\Daten\\Bericht.pdf".encode("utf-16-le")
check("FILE_RENAME_INFO (x64): ReplaceIfExists=1, Länge bei 16, Name ab 20, 0-terminiert, Grösse >= 24",
      buf[0] == 1 and struct.unpack_from("<I", buf, 16)[0] == len(name_b) and buf[20:20 + len(name_b)] == name_b
      and buf[20 + len(name_b):22 + len(name_b)] == b"\0\0" and size == max(24, 22 + len(name_b))
      and struct.unpack_from("<Q", buf, 8)[0] == 0, size)
check("Wörtliche Windows-Pfade (\\\\?\\ bzw. \\\\?\\UNC\\) für Anlegen und Umbenennen",
      sec.verbatim_path("C:\\a\\b.pdf") == "\\\\?\\C:\\a\\b.pdf"
      and sec.verbatim_path("\\\\srv\\f\\b.pdf") == "\\\\?\\UNC\\srv\\f\\b.pdf"
      and sec.verbatim_path("\\\\?\\C:\\x") == "\\\\?\\C:\\x")
tgt = os.path.join(_WORK, "ziel.pdf")
open(tgt, "wb").write(b"%PDF-1.7 Original")
seen = {}


def look(_back):
    for fn in os.listdir(_WORK):
        p = os.path.join(_WORK, fn)
        if fn.startswith(sec.TEMP_PREFIX):
            seen["name"], seen["dir"] = fn, os.path.isdir(p)
            seen["mode"] = stat.S_IMODE(os.stat(p).st_mode)
    raise sec.RedactionError("Prüfung im frischen Dienst fehlgeschlagen (simuliert)")


try:
    sec.atomic_write(tgt, b"%PDF-1.7 Neu", verify=look)
    ok = False
except sec.RedactionError:
    ok = True
if not WIN:
    check("POSIX: Zwischendatei in eigenem Unterordner 0700 (andere Benutzer können den Eintrag nicht tauschen)",
          seen.get("dir") and seen.get("mode") == 0o700, seen)
check("Fehlgeschlagene Prüfung: Original unverändert, keine Reste", ok and open(tgt, "rb").read() ==
      b"%PDF-1.7 Original" and not [f for f in os.listdir(_WORK) if f.startswith(sec.TEMP_PREFIX)])
sec.atomic_write(tgt, b"%PDF-1.7 Neu", verify=lambda b: None)
check("Normales Speichern: Ziel = geprüfte Bytes, keine Reste", open(tgt, "rb").read() == b"%PDF-1.7 Neu"
      and not [f for f in os.listdir(_WORK) if f.startswith(sec.TEMP_PREFIX)])
if not WIN:
    link_target = os.path.join(_WORK, "fremd.txt")
    open(link_target, "wb").write(b"fremde Datei")
    link = os.path.join(_WORK, "verknuepfung.pdf")
    os.symlink(link_target, link)
    sec.atomic_write(link, b"%PDF-1.7 Neu", verify=lambda b: None)
    check("Ziel ist eine Verknüpfung: nur der Eintrag wird ersetzt, die verknüpfte fremde Datei bleibt",
          open(link_target, "rb").read() == b"fremde Datei" and not os.path.islink(link))
    # Aufräumen alter Reste: nur eigene, alte, passende Ordner
    old = os.path.join(_WORK, sec.TEMP_PREFIX + "abcdefgh.d")
    os.mkdir(old, 0o700)
    open(os.path.join(old, "daten.tmp"), "wb").write(b"%PDF-1.7 Rest")
    foreign = os.path.join(_WORK, sec.TEMP_PREFIX + "zzzzzzzz.d")
    os.mkdir(foreign, 0o700)
    open(os.path.join(foreign, "anderes.txt"), "wb").write(b"nicht loeschen")
    past = time.time() - 3600
    for p in (old, foreign, os.path.join(old, "daten.tmp")):
        os.utime(p, (past, past))
    n = sec.cleanup_stale_temp(_WORK)
    check("Aufräumen: alter eigener Zwischenordner entfernt, fremder Inhalt nicht angetastet",
          n == 1 and not os.path.exists(old) and os.path.exists(os.path.join(foreign, "anderes.txt")), n)
if WIN:                                                                     # pragma: no cover - nur Windows
    held = {}

    def try_tamper(_back):
        for fn in os.listdir(_WORK):
            if fn.startswith(sec.TEMP_PREFIX) and fn.endswith(".tmp"):
                p = os.path.join(_WORK, fn)
                for what, fn2 in (("schreiben", lambda: open(p, "r+b").write(b"X")),
                                  ("löschen", lambda: os.remove(p)),
                                  ("umbenennen", lambda: os.replace(p, p + ".x"))):
                    try:
                        fn2()
                        held[what] = False
                    except OSError:
                        held[what] = True
    sec.atomic_write(tgt, b"%PDF-1.7 Windows", verify=try_tamper)
    check("Windows: Zwischendatei während der Prüfung weder schreib-, lösch- noch umbenennbar (Handle exklusiv)",
          held and all(held.values()) and open(tgt, "rb").read() == b"%PDF-1.7 Windows", held)
else:
    ts.skip("Windows: exklusiver Handle + Umbenennen über den Handle", "nur unter Windows 11 prüfbar")

# ==========================================================================================================
print("\n== C: Dienst-Job: CPU-Obergrenze (O9), LPAC (O8) ==")
check("CPU-Grenze zentral in limits.py (50 %%) und widerspruchsfrei", limits.SERVICE_CPU_RATE_PERCENT == 50
      and not limits.consistency_problems())
check("JOBOBJECT_CPU_RATE_CONTROL_INFORMATION: 8 Byte; Flags ENABLE|HARD_CAP; Rate in 1/100 %",
      sandbox.struct_sizes()["JOBOBJECT_CPU_RATE_CONTROL_INFORMATION"] == 8 and sandbox.JOB_CPU_FLAGS == 0x5
      and sandbox.JOB_CPU_RATE == 5000 and sandbox.JobObjectCpuRateControlInformation == 15)
sb = src("sandbox.py")
check("CPU-Grenze wird beim Start gesetzt (Fehler -> kein Start) und von aussen UND innen geprüft",
      'raise _err("Job-CPU-Grenze")' in sb and "Job: CPU-Grenze" in sb and "job_checks(k32, None, me)" in sb)
check("LPAC eingebaut, aber standardmässig AUS (erst nach Windows-Test einschalten; kein Laufzeitschalter)",
      sandbox.LPAC_ENABLED is False and sandbox.PROC_THREAD_ATTRIBUTE_ALL_APPLICATION_PACKAGES_POLICY == 0x2000F
      and sandbox.TokenIsLessPrivilegedAppContainer == 46 and "os.environ" not in sb.split("LPAC_ENABLED = ")[1][:200])
import build  # noqa: E402
check("build.py liest LPAC_ENABLED aus dem Quelltext; Setup-Recht für S-1-15-2-2 nur mit LPAC",
      build.lpac_enabled() is False and "#ifdef LPAC" in src("installer/setup.iss")
      and src("installer/setup.iss").count("S-1-15-2-2:(OI)(CI)(RX)") == 1)
if WIN:                                                                     # pragma: no cover
    ts.skip("Windows: CPU-Grenze im laufenden Dienst", "wird von architecture_test/Selbsttest geprüft (äussere Prüfung)")
else:
    ts.skip("Windows: CPU-Grenze, LPAC im laufenden Dienst", "nur unter Windows 11 prüfbar")

# ==========================================================================================================
print("\n== D: Oberfläche – DLL-Laderichtlinie ==")
ok, detail = dllguard.harden_image_loading()
if WIN:                                                                     # pragma: no cover
    check("Windows: keine DLLs von Netzwerkpfaden / niedriger Integrität in der Oberfläche", ok, detail)
else:
    check("Linux: nichts zu tun (kein Fehler)", ok and detail == "nicht Windows", detail)
    ts.skip("Windows: ProcessImageLoadPolicy der Oberfläche", "nur unter Windows 11 prüfbar")
check("Oberfläche bricht im fertigen Programm ab, wenn die Richtlinie fehlt; Selbsttest meldet sie",
      "not _IMG_LOAD[0]" in src("pdf_editor.py") and '_out["image_load"]' in src("pdf_editor.py")
      and "DLL-Laderichtlinie der Oberfläche" in src("build.py"))

# ==========================================================================================================
print("\n== E: Unbekannte Aktionen, XFA ==")


def doc_with(fn):
    dd = fz.open()
    p = dd.new_page()
    p.insert_text((72, 72), "Aktionen")
    fn(dd, p)
    return fz.open(stream=dd.tobytes())


def add_link_action(dd, p, action):
    a = dd.get_new_xref()
    dd.update_object(a, "<< /Type /Annot /Subtype /Link /Rect [72 400 200 420] /A %s >>" % action)
    dd.xref_set_key(p.xref, "Annots", "[%d 0 R]" % a)


u1 = doc_with(lambda dd, p: add_link_action(dd, p, "<< /S /SpezialAktion >>"))
act = eng.active_content(u1)
check("Unbekannte Aktionsart (Wörterbuch) -> «Unbekannte Aktion»", act.get(eng.UNKNOWN_ACTION) == 1, act)


def ref_action(dd, p):
    r = dd.get_new_xref()
    dd.update_object(r, "<< /Type /Action /S /HerstellerErweiterung >>")
    add_link_action(dd, p, "%d 0 R" % r)


u2 = doc_with(ref_action)
check("Unbekannte Aktionsart (eigenes Objekt) -> «Unbekannte Aktion»",
      eng.active_content(u2).get(eng.UNKNOWN_ACTION) == 1, eng.active_content(u2))
g = doc_with(lambda dd, p: add_link_action(dd, p, "<< /S /GoTo /D [%d 0 R /Fit] >>" % p.xref))
check("Bekannte harmlose Aktion (/GoTo): keine Meldung", eng.UNKNOWN_ACTION not in eng.active_content(g),
      eng.active_content(g))


def struct_elem(dd, p):
    r = dd.get_new_xref()
    dd.update_object(r, "<< /Type /StructElem /S /P >>")
    dd.xref_set_key(dd.pdf_catalog(), "Test", "%d 0 R" % r)


se = doc_with(struct_elem)
check("Kein Fehlalarm: Strukturelement mit /S /P ist keine Aktion", not eng.active_content(se), eng.active_content(se))


def xfa(dd, p):
    r = dd.get_new_xref()
    dd.update_object(r, "<<>>")
    dd.update_stream(r, b"<xdp:xdp xmlns:xdp='http://ns.adobe.com/xdp/'><script>app.alert(1)</script></xdp:xdp>")
    dd.xref_set_key(dd.pdf_catalog(), "AcroForm", "<< /Fields [] /XFA %d 0 R >>" % r)


xf = doc_with(xfa)
check("XFA-Formular erkannt (Skripte möglich; werden nie ausgeführt)", eng.active_content(xf).get(eng.XFA_FORM) == 1,
      eng.active_content(xf))
st = secstate.document_states({"pages": 1, "pages_checked": 1, "active": eng.active_content(u1)})
check("Sicherheitszustand: unbekannte Aktion -> «Nicht vollständig überprüft», nie «Geprüft»",
      secstate.INCOMPLETE in st and secstate.CHECKED not in st, st)
st = secstate.document_states({"pages": 1, "pages_checked": 1, "active": {}})
check("Gegenprobe: ohne Funde «Geprüft»", st == [secstate.CHECKED], st)
for label, dd in (("unbekannte Aktion", u1), ("XFA", xf)):
    n = eng.remove_active_content(dd)
    left = eng.verify_clean(fz.open(stream=dd.tobytes()), {"javascript": True})
    check("Bereinigen entfernt %s; Endprüfung findet nichts mehr" % label, n >= 1 and not left, (n, left))

# ==========================================================================================================
print("\n== E2: Begriff-Schwärzung und Bilder (F09/O4) ==")
import client  # noqa: E402
png = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 40, 20), False)
png.set_rect(png.irect, (200, 200, 200))
with_img = fz.open()
pg = with_img.new_page()
pg.insert_text((72, 72), "Bericht ohne den Begriff")
pg.insert_image(fz.Rect(72, 100, 272, 200), stream=png.tobytes("png"))
no_img = fz.open()
no_img.new_page().insert_text((72, 72), "Bericht ohne den Begriff")
svc = client.ServiceClient()
try:
    out = {}
    for label, dd in (("mit Bild", with_img), ("ohne Bild", no_img)):
        res, _ = svc.call("verify_saved", payload=dd.tobytes(), password=None, expected_pages=1, redaction=True,
                          regions=[], full_terms=["GEHEIMWORT"], hidden_terms=[], digests=[])
        out[label] = (res["unchecked"], secstate.redaction_verdict(res["found"], res["unchecked"]))
    check("Endprüfung (frischer Dienst): Begriff geschwärzt + Bilder in der Datei -> «nicht verifizierbar» "
          "(Bildinhalte ohne OCR nicht prüfbar; 2.0.1: «verifiziert»)",
          out["mit Bild"][1] == "unverified" and any("Bildinhalte" in u for u in out["mit Bild"][0]), out["mit Bild"])
    check("Gegenprobe ohne Bilder: «verifiziert»", out["ohne Bild"][1] == "ok" and not out["ohne Bild"][0],
          out["ohne Bild"])
    _v, lines = secstate.redaction_report_lines({}, out["mit Bild"][0], 0, {"GEHEIMWORT"}, 0, "x")
    check("Bericht: kein ✓ für den Begriff, ausdrücklicher Hinweis «Bildinhalte … NICHT prüfbar»",
          lines[0].startswith("⚠ SCHWÄRZUNG NICHT VERIFIZIERBAR")
          and any(ln.startswith("⚠ Begriff(e)") and "Bildinhalte" in ln for ln in lines)
          and not any(ln.startswith("✓ Begriff(e)") for ln in lines), lines[:4])
finally:
    svc.shutdown()

# ==========================================================================================================
print("\n== F: Geschützte Ansicht (§10) ==")
real = pv._real_reasons                                    # echte Regeln (testsupport hat sie für Alt-Tests ersetzt)
check("Zone.Identifier: ZoneId=3 erkannt (auch mit BOM/Leerzeichen/Kleinschreibung)",
      pv.parse_zone_identifier("\ufeff[ZoneTransfer]\r\nZoneId = 3\r\nReferrerUrl=https://x") == 3
      and pv.parse_zone_identifier("[zonetransfer]\nzoneid=4") == 4)
check("Zone.Identifier: ungültig/ohne Abschnitt -> unbekannt (None)",
      pv.parse_zone_identifier("ZoneId=3") is None and pv.parse_zone_identifier("[ZoneTransfer]\nZoneId=x") is None
      and pv.parse_zone_identifier("[ZoneTransfer]\nZoneId=99") is None and pv.parse_zone_identifier(None) is None)
env = {"TEMP": os.path.join(os.sep, "benutzer", "temp"), "LOCALAPPDATA": os.path.join(os.sep, "benutzer", "lad")}
local = os.path.join(os.sep, "benutzer", "dokumente", "a.pdf")
check("Lokale Datei ohne Markierung, ohne aktive Inhalte: normal (keine Gründe)",
      real(local, {}, zone=0, env=env) == [] and real(local, {"Webadresse (Link)": 3}, zone=0, env=env) == [])
check("Internet-Markierung (Zone 3/4) -> geschützt", real(local, {}, zone=3, env=env) and real(local, {}, zone=4, env=env))
check("Netzwerkpfad -> geschützt", real("\\\\server\\freigabe\\a.pdf", {}, zone=0, env=env)
      and pv.is_network_path("//server/f/a.pdf") and not pv.is_network_path("\\\\?\\C:\\a.pdf"))
check("Temp-/Anhang-Ordner -> geschützt", real(os.path.join(env["TEMP"], "x", "a.pdf"), {}, zone=0, env=env)
      and real(os.path.join(env["LOCALAPPDATA"], "Microsoft", "Windows", "INetCache", "a.pdf"), {}, zone=0, env=env))
check("Aktive Inhalte -> geschützt (Links allein nicht)",
      real(local, {"JavaScript": 1}, zone=0, env=env) and not real(local, {"Webadresse (Link)": 1}, zone=0, env=env))
check("Einstellung «immer geschützt» -> geschützt", real(local, {}, always=True, zone=0, env=env))
muts = sorted(n for n, o in protocol.OPS.items() if o.mutating)
reads = sorted(n for n, o in protocol.OPS.items() if not o.mutating)
check("Sperre: JEDE ändernde Dienst-Operation gesperrt (%d), lesende erlaubt (%d)" % (len(muts), len(reads)),
      all(pv.blocked(n, protocol.OPS) for n in muts) and not any(pv.blocked(n, protocol.OPS) for n in reads)
      and pv.blocked("gibt_es_nicht", protocol.OPS))

app = QApplication.instance() or QApplication(sys.argv)
MSG = ts.quiet_messageboxes()
pv.reasons = real                                          # ab hier: echte Regeln in der Oberfläche
js = fz.open()
js.new_page().insert_text((72, 72), "Mit JavaScript")
jx = js.get_new_xref()
js.update_object(jx, "<< /S /JavaScript /JS (app.alert\\(1\\)) >>")
js.xref_set_key(js.pdf_catalog(), "OpenAction", "%d 0 R" % jx)
outside = os.path.join(ROOT, "tests", "_v202_ausserhalb_temp")
os.makedirs(outside, exist_ok=True)
try:
    p_js = os.path.join(outside, "aktiv.pdf")
    js.save(p_js)
    plain_pdf = fz.open()
    plain_pdf.new_page().insert_text((72, 72), "Normal")
    p_plain = os.path.join(outside, "normal.pdf")
    plain_pdf.save(p_plain)
    p_tmp = os.path.join(_WORK, "aus-dem-temp.pdf")
    plain_pdf.save(p_tmp)

    w = pe.MainWindow()
    pe.OPEN_WINDOWS.append(w)
    check("Normale lokale PDF: nicht geschützt", w.open_file(p_plain) and not w.protected, w.protected)
    w.modified = False
    check("PDF mit JavaScript (OpenAction): geschützte Ansicht", w.open_file(p_js) and w.protected, w.protected)
    before = bytes(w.checkpoint)
    r1 = w.mutate("add_note", pno=0, point=[72.0, 300.0], text="darf nicht")
    r2 = w.call("rotate_pages", pnos=[0], angle=90)
    w.set_tool(pe.T_INK)
    img, _sc = w.render_image(0, 1.0)
    check("Geschützt: Bearbeiten gesperrt (mutate/call), Dokument unverändert, Werkzeug bleibt «Lesen»",
          r1 is None and r2 is None and bytes(w.checkpoint) == before and w.view.tool == pe.T_VIEW)
    check("Geschützt: Darstellen/Lesen funktioniert", img is not None)
    check("Geschützt: Bearbeitungsaktionen deaktiviert, Lesen/Speichern unter aktiv",
          not w.tool_actions[pe.T_INK].isEnabled() and not w.a_rot_left.isEnabled()
          and w.tool_actions[pe.T_VIEW].isEnabled() and w.a_saveas.isEnabled() and w.a_print.isEnabled())
    check("Geschützt: Hinweisleiste sichtbar mit Grund; Zustand «Geschützte Ansicht»",
          not w.protect_banner.isHidden() and "aktive inhalte" in w.protect_label.text().lower()
          and "Geschützte Ansicht" in w.sec_label.text(),
          (w.protect_banner.isHidden(), w.sec_label.text(), w.protect_label.text()[-120:]))
    w.enable_editing()
    r3 = w.mutate("add_note", pno=0, point=[72.0, 300.0], text="nach Freigabe")
    check("Nach ausdrücklicher Freigabe: Bearbeiten möglich (Dienst bleibt isoliert)",
          r3 is not None and w.protect_banner.isHidden() and w.tool_actions[pe.T_INK].isEnabled())
    w.modified = False
    check("PDF aus dem Temp-Ordner: geschützte Ansicht", w.open_file(p_tmp) and w.protected, w.protected)
    w.modified = False
    w.settings.setValue("protected_always", "true")
    check("Einstellung «Alle PDFs geschützt»: auch normale lokale PDF geschützt", w.open_file(p_plain) and w.protected)
    w.settings.setValue("protected_always", "false")
    w.modified = False
    w.new_document()
    check("Neues, eigenes Dokument: nicht geschützt", not w.protected and w.doc is not None)
    w.modified = False
    w.svc.shutdown()
finally:
    import shutil
    shutil.rmtree(outside, ignore_errors=True)

# ==========================================================================================================
print("\n== G: Deinstallation ==")
iss = src("installer/setup.iss")
m = re.search(r"CurUninstallStepChanged.*?SuppressibleMsgBox\((.*?)\)\s*=\s*IDYES", iss, re.S)
check("Persönliche Daten: Vorgabe «Nein» (auch still: /SILENT löscht nichts), «Nein» voreingestellt",
      m and "MB_DEFBUTTON2" in m.group(1) and m.group(1).rstrip().endswith("IDNO"), m.group(1)[-80:] if m else iss[:0])
check("Deinstallation löscht nie PDFs/Benutzerordner (nur Programmdaten-Ordner des PDF Editors)",
      "{userdocs}" not in iss and "{userdesktop}" not in iss and "DelTree(ExpandConstant('{app}')" not in iss)

# ==========================================================================================================
print("\n== H: CVE-Prüfung ==")
db = json.load(open(os.path.join(ROOT, "cve_review.json"), encoding="utf-8"))
osv = [e for e in db["entries"] if e["id"] == "OSV-2026-962"]
check("OSV-2026-962 bewertet: HarfBuzz 11.5.0–14.3.1, nicht erreichbar, als KI-Bewertung gekennzeichnet",
      osv and osv[0]["reachable"] is False and osv[0].get("ai_assessed") is True
      and cve_check.in_range("13.1.1", osv[0]) and not cve_check.in_range("14.4.0", osv[0]))
today = datetime.date(2026, 12, 8)
entry = {"id": "TEST-1", "component": "x", "fixed": "2.0", "severity": "medium", "reachable": False,
         "ai_assessed": True, "summary": "Test"}
db2 = {"entries": [entry], "components": {}}
rep = cve_check.evaluate(db2, {"x": {"version": "1.0", "linked": True}}, [], {}, today=today, release=True)
check("Release: KI-Bewertung ohne Bestätigung des Inhabers -> blockiert",
      rep["blocked"] and any("owner_confirmed" in p for p in rep["problems"]), rep["problems"])
rep = cve_check.evaluate(db2, {"x": {"version": "1.0", "linked": True}}, [], {}, today=today, release=False)
check("Entwicklung: nur Hinweis (nicht blockiert)", not rep["blocked"] and rep["owner_pending"] == ["TEST-1 (x)"])
entry["owner_confirmed"] = "2026-12-08"
rep = cve_check.evaluate(db2, {"x": {"version": "1.0", "linked": True}}, [], {}, today=today, release=True)
check("Nach Bestätigung durch den Inhaber: keine Sperre aus diesem Grund",
      not any("owner_confirmed" in p for p in rep["problems"]), rep["problems"])
entry["owner_confirmed"] = "2027-01-01"
check("Bestätigung mit Datum in der Zukunft zählt nicht", cve_check.needs_owner_confirmation(entry, today))
try:
    import pymupdf.mupdf as _m
    exposed = [n for n in dir(_m) if "hb_subset" in n.lower()]
except Exception as ex:                                     # pragma: no cover
    exposed = ["Fehler: %s" % ex]
check("Python-Bindung der Engine stellt keine HarfBuzz-Subset-Funktion bereit (OSV-2026-962 nicht erreichbar)",
      exposed == [], exposed[:5])

for win in list(pe.OPEN_WINDOWS):
    win.modified = False
    try:
        win.svc.shutdown()
    except Exception:
        pass
sys.exit(ts.finish(_WORK))
