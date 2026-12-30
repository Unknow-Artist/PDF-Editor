# -*- coding: utf-8 -*-
"""
Architektur- und IPC-Tests (ab 2.0):
  A  Trennung statisch: Oberflächen-Module importieren die PDF-Engine nicht (AST), einzige Ausnahme ist der
     Dienst-Einstieg «--pdf-service»; keine unsichere Deserialisierung (pickle/marshal/eval/exec/shelve)
  B  Trennung zur Laufzeit: eigener Prozess OHNE Prüfstand-Hilfe – kompletter Ablauf (öffnen, darstellen,
     bearbeiten, speichern, unabhängig prüfen) lädt nie pymupdf/engine/service; Import wird abgewiesen
  C  Rahmenformat: feste Kopfgrösse, falsche Kennung/Version/Art/Längen, Fuzzing nur ProtocolError
  D  Strenges JSON und Schemas: doppelte Schlüssel, NaN/Infinity, ungültiges UTF-8, tiefe Verschachtelung,
     unbekannte/falsch typisierte Felder, Grenzen
  E  Wiederholung (Replay): Anfrage mit alter Nummer -> Dienst beendet die Verbindung
  F  Kompromittierter Dienst: falsche Nummer/Operation, Zusatzfelder, falsche Typen, zu grosser Binärteil,
     doppelte Antwort, unbekannter Fehlercode -> Oberfläche bricht ab, beendet den Dienst, führt nichts aus
  G  Zeitlimit: hängender Dienst wird nach Ablauf beendet
  H  Blockweise Rohdatensuche: Treffer genau über Blockgrenzen werden genau einmal gezählt
  I  Unabhängige Prüfung beim Speichern: eigener, frischer Dienst
Nur selbst erzeugte, harmlose Testdaten. Aufruf: python tests/architecture_test.py
"""
import ast
import json
import os
import random
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts                                  # noqa: E402
ts.allow_dev_engine()
import security as sec                                    # noqa: E402
sec.block_network()
import pdf_editor as pe                                   # noqa: E402
import client                                             # noqa: E402
import ipc                                                # noqa: E402
import protocol                                           # noqa: E402
import sandbox                                            # noqa: E402

ROOT = ts.ROOT
WORK = ts.workdir("pdfeditor-arch-")
check = ts.check
FAKE = os.path.join(ts.HERE, "fake_service.py")


def path(n):
    return os.path.join(WORK, n)


# =========================================================================
print("\n== A: Trennung statisch (AST) ==")
GUI_FILES = ("pdf_editor.py", "dialogs.py", "theme.py", "keymap.py", "titlebar.py", "client.py", "ipc.py", "protocol.py", "geom.py", "fonts.py",
             "sandbox.py", "security.py")
ENGINE_MODS = {"pymupdf", "fitz", "mupdf", "_mupdf", "engine", "service", "boxes", "textengine", "formula",
               "textblocks", "textline"}


def engine_imports(fn):
    tree = ast.parse(open(os.path.join(ROOT, fn), encoding="utf-8").read(), fn)
    bad = []
    guarded = set()
    for node in ast.walk(tree):                            # Dienst-Einstieg: if ... sys.argv[1] == "--pdf-service"
        if isinstance(node, ast.If) and "--pdf-service" in ast.unparse(node.test):
            for sub in ast.walk(node):
                guarded.add(id(sub))
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module.split(".")[0]]
        elif isinstance(node, ast.Call) and ast.unparse(node.func) in ("__import__", "importlib.import_module"):
            names = [ast.unparse(a).strip("'\"").split(".")[0] for a in node.args[:1]]
        hit = [n for n in names if n in ENGINE_MODS]
        if hit and id(node) not in guarded:
            bad.append("%s:%d %s" % (fn, node.lineno, ",".join(hit)))
    return bad


bad = [b for fn in GUI_FILES for b in engine_imports(fn)]
check("Oberflächen-Module importieren keine Engine-Module (ausser Dienst-Einstieg)", not bad, bad)
svc_tree = ast.parse(open(os.path.join(ROOT, "pdf_service.py"), encoding="utf-8").read())
svc_imp = sorted({(a.name if isinstance(n, ast.Import) else n.module).split(".")[0]
                  for n in ast.walk(svc_tree) if isinstance(n, (ast.Import, ast.ImportFrom))
                  for a in (n.names if isinstance(n, ast.Import) else [n])})
check("Dienst-Einstieg (eigene Programmdatei) importiert kein Qt und keine Oberflächen-Module",
      not {"PySide6", "shiboken6", "pdf_editor", "dialogs", "theme", "client"} & set(svc_imp), svc_imp)
import build  # noqa: E402
from pathlib import Path  # noqa: E402
sim = Path(path("sim"))
(sim / "_internal" / "PySide6").mkdir(parents=True)
(sim / "_internal" / "PySide6" / "Qt6Core.dll").write_bytes(b"MZ")
(sim / build.SERVICE_DIRNAME / "_internal" / "pymupdf").mkdir(parents=True)
(sim / build.SERVICE_DIRNAME / "_internal" / "pymupdf" / "mupdfcpp64.dll").write_bytes(b"MZ")
ok_sep = not build.separation_problems(sim)
(sim / build.SERVICE_DIRNAME / "_internal" / "PySide6").mkdir()
(sim / build.SERVICE_DIRNAME / "_internal" / "PySide6" / "Qt6Gui.dll").write_bytes(b"MZ")
(sim / "_internal" / "pymupdf").mkdir()
(sim / "_internal" / "pymupdf" / "_mupdf.pyd").write_bytes(b"MZ")
sep = build.separation_problems(sim)
check("Build-Prüfung: Qt im Dienst-Teil und Engine im Oberflächen-Teil werden erkannt (Abbruch)",
      ok_sep and any("Qt im PDF-Dienst" in x for x in sep) and any("PDF-Engine in der Oberfläche" in x for x in sep),
      sep)
pe_src = open(os.path.join(ROOT, "pdf_editor.py"), encoding="utf-8").read()
check("Oberfläche übernimmt nie die Rolle des Dienstes (--pdf-service -> Ende ohne Engine)",
      re.search(r'sys\.argv\[1\] == "--pdf-service":\s*\n(\s*#.*\n)*\s*sys\.exit\(2\)', pe_src) is not None)
check("Importsperre wird vor allen anderen Programm-Imports gesetzt",
      pe_src.index("sec.install_gui_import_guard()") < pe_src.index("import client"))
UNSAFE = re.compile(r"\b(pickle|marshal|shelve|cPickle|dill)\b|(?<![.\w])(eval|exec|compile)\(|yaml\.load\(|"
                    r"shell\s*=\s*True|os\.system\(|os\.popen\(")
uns = []
for fn in GUI_FILES + ("service.py", "engine.py", "boxes.py", "textengine.py", "formula.py", "textblocks.py", "textline.py",
                       "formats.py"):
    for i, line in enumerate(open(os.path.join(ROOT, fn), encoding="utf-8"), 1):
        code = line.split("#", 1)[0]
        if UNSAFE.search(code) and '"""' not in code:
            uns.append("%s:%d" % (fn, i))
check("Keine unsichere Deserialisierung/Ausführung (pickle, marshal, eval, exec, shell=True)", not uns, uns)
ops_resp_paths = [n for n, o in protocol.OPS.items()
                  if re.search(r"\b(path|file|cmd|command|url|exec)\b", json.dumps(str(o.resp)), re.I)]
check("Keine Dienst-Antwort enthält Pfade/Befehle, die die Oberfläche ausführen könnte", not ops_resp_paths,
      ops_resp_paths)

# =========================================================================
print("\n== B: Trennung zur Laufzeit (eigener Prozess, ohne Prüfstand) ==")
fz = ts.engine()                                          # Prüfstand NUR in diesem Testprozess
d = fz.open()
for i in range(2):
    pg = d.new_page()
    pg.insert_text((72, 100), "Architektur %d" % (i + 1), fontsize=14)
d.save(path("arch.pdf"))
code = r'''
import os, sys, json
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, %(root)r)
# ab 2.1.2: eigene Einstellungen des Prüfstands (INI im Temp-Ordner) statt der echten Registry des Benutzers;
# vorher landeten die Test-PDFs in dessen Liste «Zuletzt geöffnet». Muss vor dem Import von pdf_editor laufen.
# Bewusst NICHT testsupport importieren: das schaltet die geschützte Ansicht ab, die dieser Test ohne Hilfe prüft.
import tempfile
import PySide6.QtCore as _qc
_real_qsettings, _sdir = _qc.QSettings, tempfile.mkdtemp(prefix="pdfeditor-settings-")


class _TestSettings(_real_qsettings):
    def __init__(self, *a, **k):
        if len(a) == 2 and not k and all(isinstance(x, str) for x in a):
            super().__init__(os.path.join(_sdir, "{}-{}.ini".format(*a)), _real_qsettings.Format.IniFormat)
        else:
            super().__init__(*a, **k)


_qc.QSettings = _TestSettings
import security as sec
import pdf_editor as pe
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication(sys.argv)
for n in ("warning", "critical", "information"):
    setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
w = pe.MainWindow()
ok = w.open_file(%(pdf)r)
img, sc = w.render_image(0, 1.0)
# ab 2.0.2: Datei liegt im Temp-Ordner -> geschützte Ansicht; Bearbeiten erst nach ausdrücklicher Freigabe
blocked_edit = w.mutate("add_note", pno=0, point=[72.0, 300.0], text="gesperrt") is None if w.protected else None
w.enable_editing()
note = w.mutate("add_note", pno=0, point=[72.0, 300.0], text="Notiz")
w.path = %(out)r
saved = w.save()
try:
    import pymupdf
    blocked = False
except ImportError:
    blocked = True
try:
    import engine
    blocked2 = False
except ImportError:
    blocked2 = True
loaded = sorted(m for m in sys.modules if m.split(".")[0] in %(mods)r)
w.modified = False
w.svc.shutdown()
print("ERG=" + json.dumps({"ok": bool(ok), "img": img is not None, "note": note is not None,
                          "saved": bool(saved) and os.path.exists(%(out)r), "loaded": loaded,
                          "blocked": blocked and blocked2, "protected_blocked_edit": blocked_edit}))
''' % {"root": ROOT, "pdf": path("arch.pdf"), "out": path("arch_out.pdf"), "mods": sorted(ENGINE_MODS)}
env = dict(os.environ)
p = subprocess.run([sys.executable, "-I", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300,
                   env=env)
m = re.search(r"ERG=(\{.*\})", p.stdout.decode("utf-8", "replace"))
erg = json.loads(m.group(1)) if m else {}
check("Kompletter Ablauf ohne Engine in der Oberfläche (öffnen, darstellen, bearbeiten, speichern)",
      erg.get("ok") and erg.get("img") and erg.get("note") and erg.get("saved"),
      erg or p.stderr.decode("utf-8", "replace")[-400:])
check("Danach keine Engine-Module im Oberflächenprozess", erg.get("loaded") == [], erg.get("loaded"))
check("Geschützte Ansicht (2.0.2): Datei aus dem Temp-Ordner -> Bearbeiten bis zur Freigabe gesperrt",
      erg.get("protected_blocked_edit") is True, erg.get("protected_blocked_edit"))
check("Import der Engine in der Oberfläche wird abgewiesen (Importsperre)", erg.get("blocked") is True)
chk = fz.open(path("arch_out.pdf")) if os.path.exists(path("arch_out.pdf")) else None
check("Gespeicherte Datei (vom Prüfstand gelesen) enthält die Bearbeitung",
      chk is not None and any(a.info.get("content") == "Notiz" for a in chk[0].annots()))

# =========================================================================
print("\n== C: Rahmenformat ==")
check("Kopf: >4sBBIQ = 18 Byte, Kennung PDFS, Version 2", ipc.HEADER.size == 18 and ipc.MAGIC == b"PDFS"
      and ipc.PROTO_VERSION == 2)


def frame(magic=b"PDFS", ver=2, kind=ipc.KIND_RESPONSE, js=b'{"a":1}', payload=b"", jlen=None, plen=None):
    return ipc.HEADER.pack(magic, ver, kind, len(js) if jlen is None else jlen,
                           len(payload) if plen is None else plen) + js + payload


def reader(data):
    buf = [memoryview(data)]

    def read(n):
        chunk = bytes(buf[0][:n])
        buf[0] = buf[0][n:]
        return chunk
    return read


cases = {"falsche Kennung": frame(magic=b"XXXX"), "falsche Version": frame(ver=1),
         "falsche Art": frame(kind=ipc.KIND_REQUEST), "JSON-Länge 0": frame(js=b"", jlen=0),
         "JSON zu gross": frame(jlen=ipc.MAX_JSON + 1), "Binärteil über Grenze": frame(payload=b"x" * 11),
         "abgeschnitten": frame()[:-3], "kein Objekt": frame(js=b"[1,2]")}
res = {}
for name, data in cases.items():
    try:
        ipc.read_frame(reader(data), ipc.KIND_RESPONSE, max_payload=10)
        res[name] = "angenommen"
    except ipc.ProtocolError:
        res[name] = "abgewiesen"
    except Exception as ex:
        res[name] = type(ex).__name__
check("Ungültige Rahmen: alle mit ProtocolError abgewiesen", all(v == "abgewiesen" for v in res.values()), res)
rnd = random.Random(4711)
other = []
good = frame(js=b'{"id":1,"op":"x","ok":true,"result":{}}', payload=b"abc")
for i in range(3000):
    b = bytearray(good)
    for _ in range(rnd.randint(1, 6)):
        b[rnd.randrange(len(b))] = rnd.randrange(256)
    if rnd.random() < 0.3:
        b = b[:rnd.randrange(len(b))]
    try:
        ipc.read_frame(reader(bytes(b)), ipc.KIND_RESPONSE, max_payload=1000)
    except ipc.ProtocolError:
        pass
    except Exception as ex:
        other.append(type(ex).__name__)
check("Fuzzing 3000 verfälschte Rahmen: nur ProtocolError, keine anderen Ausnahmen", not other, sorted(set(other)))

# =========================================================================
print("\n== D: Strenges JSON und Schemas ==")
js_cases = {"doppelter Schlüssel": b'{"a":1,"a":2}', "NaN": b'{"a":NaN}', "Infinity": b'{"a":Infinity}',
            "ungültiges UTF-8": b'{"a":"\xff"}', "tiefe Verschachtelung": b"[" * 100000 + b"]" * 100000,
            "abgeschnitten": b'{"a":'}
jr = {}
for name, raw in js_cases.items():
    try:
        ipc.strict_loads(raw)
        jr[name] = "angenommen"
    except ipc.ProtocolError:
        jr[name] = "abgewiesen"
    except Exception as ex:
        jr[name] = type(ex).__name__
check("JSON: doppelte Schlüssel, NaN/Infinity, ungültiges UTF-8, Tiefe -> abgewiesen",
      all(v == "abgewiesen" for v in jr.values()), jr)
try:
    ipc.dumps({"a": float("nan")})
    nan_out = False
except (ValueError, ipc.ProtocolError):
    nan_out = True
check("Senden von NaN unmöglich", nan_out)


def rejects(fn, *a):
    try:
        fn(*a)
        return False
    except ipc.ProtocolError:
        return True


env_ok = protocol.request_envelope(5, "get_state", {})
check("Anfrage-Hülle: zusätzliche Felder, falsche Nummer, falscher Op-Name abgewiesen",
      rejects(protocol.check_request_envelope, dict(env_ok, extra=1))
      and rejects(protocol.check_request_envelope, dict(env_ok, id=0))
      and rejects(protocol.check_request_envelope, dict(env_ok, id=2 ** 60))
      and rejects(protocol.check_request_envelope, dict(env_ok, op="Get-State"))
      and not rejects(protocol.check_request_envelope, env_ok))
check("Antwort-Hülle: ok/result widersprüchlich, unbekannter Fehlercode, zusätzliche Felder abgewiesen",
      rejects(protocol.check_response_envelope, {"id": 1, "op": "x", "ok": False, "result": {}})
      and rejects(protocol.check_response_envelope, {"id": 1, "op": "x", "ok": False,
                                                     "error": {"code": "boese", "message": "m"}})
      and rejects(protocol.check_response_envelope, {"id": 1, "op": "x", "ok": True, "result": {}, "x": 1}))
o = protocol.OPS["open"]
check("Operations-Schema (open): unbekannte Argumente und falsche Typen abgewiesen",
      rejects(o.req, {"password": None, "boese": 1}, "$") and rejects(o.req, {"password": 5}, "$"))
extra_ok = []
for name, op in protocol.OPS.items():
    try:
        op.resp({"__class__": "os.system"}, "$.result")
        extra_ok.append(name)
    except ipc.ProtocolError:
        pass
check("Jedes Antwort-Schema (%d Operationen) weist unbekannte Felder ab" % len(protocol.OPS), not extra_ok, extra_ok)
check("Jede Operation hat Grenzen für Binärteile und ein Zeitlimit",
      all(isinstance(o.pin, int) and isinstance(o.pout, int) and 0 < o.timeout <= 3600 for o in protocol.OPS.values()))

# =========================================================================
print("\n== E: Wiederholung (Replay) ==")
c = client.ServiceClient()
c.start()
try:
    c.call("new_document", width=595.0, height=842.0)
    last = c._id
    ipc.write_frame(c._write, ipc.KIND_REQUEST, protocol.request_envelope(last, "get_state", {}))
    t0 = time.time()
    while c.proc.alive() and time.time() - t0 < 10:
        time.sleep(0.05)
    replay_closed = not c.proc.alive()
finally:
    c.kill()
check("Anfrage mit bereits benutzter Nummer: Dienst beendet die Verbindung", replay_closed)

# =========================================================================
print("\n== F: Kompromittierter Dienst ==")
from PySide6.QtWidgets import QApplication  # noqa: E402
app = QApplication.instance() or QApplication(sys.argv)
real_cmd = sandbox.service_command
results = {}
for mode in ("falsche_id", "fremde_op", "zusatzfeld", "falscher_typ", "zu_gross", "doppelt", "befehl"):
    sandbox.service_command = lambda m=mode: [sandbox.source_python(), "-I", FAKE, ROOT, m]
    c = client.ServiceClient()
    try:
        c.start()
        try:
            if mode == "doppelt":
                # erste (gültige) Antwort wird angenommen; die zweite liegt noch in der Leitung und darf nie als
                # Antwort auf eine spätere Anfrage gelten (Nummern steigen streng) -> nächste Anfrage bricht ab
                try:
                    c.call("get_state")
                except client.ServiceCrashed:
                    raise
                except client.ServiceError:
                    pass
            c.call("get_state")
            outcome = "angenommen"
        except client.ServiceCrashed as ex:
            outcome = "abgebrochen" if c.proc is None else "abgebrochen, Dienst läuft noch"
            if len(ex.message) > 600 or "\n<" in ex.message:
                outcome += " (Meldung auffällig)"
        except client.ServiceError as ex:
            outcome = "Fehler %s" % ex.code
    except sandbox.SandboxError as ex:
        outcome = "Start: %s" % ex
    finally:
        c.kill()
    results[mode] = outcome
sandbox.service_command = real_cmd
check("Ungültige Antworten eines kompromittierten Dienstes: Abbruch, Dienst beendet, nichts übernommen",
      all(v == "abgebrochen" for v in results.values()), results)
sandbox.service_command = lambda: [sandbox.source_python(), "-I", FAKE, ROOT, "befehl"]
w = pe.MainWindow()
MSG = ts.quiet_messageboxes()
before = set(os.listdir(WORK))
ok = w.open_file(path("arch.pdf"))
sandbox.service_command = real_cmd
check("…über die Oberfläche: nicht geöffnet, verständliche Meldung, keine neuen Dateien",
      ok is False and w.doc is None and MSG and set(os.listdir(WORK)) == before, [m[1][:120] for m in MSG[-1:]])
w.svc.kill()

# =========================================================================
print("\n== G: Zeitlimit ==")
sandbox.service_command = lambda: [sandbox.source_python(), "-I", FAKE, ROOT, "haengt"]
c = client.ServiceClient()
try:
    c.start()
    t0 = time.time()
    try:
        c.call("get_state", timeout=2)
        outcome = "angenommen"
    except client.ServiceCrashed:
        outcome = "beendet" if c.proc is None else "läuft noch"
    dt = time.time() - t0
finally:
    c.kill()
    sandbox.service_command = real_cmd
check("Hängender Dienst: nach dem Zeitlimit beendet (2 s)", outcome == "beendet" and 1.9 <= dt < 6,
      "%s nach %.1f s" % (outcome, dt))

# =========================================================================
print("\n== H: Blockweise Rohdatensuche ==")
import engine  # noqa: E402  (Prüfstand)
term = "Musterfirma"
miss = []
for block in (7, 8, 16, 64):
    for off in range(0, 40):
        raw = b"x" * off + term.encode("utf-8") + b"y" * 50 + term.upper().encode("utf-16-be") + b"z" * 9
        got = engine.scan_raw_terms(raw, [term], block=block)
        cnt = engine.count_raw(raw, term.encode(), block=block)
        if got.get(term) != 2 or cnt != 1:
            miss.append((block, off, got.get(term), cnt))
check("Treffer über Blockgrenzen (Blockgrössen 7–64, alle Versätze): genau einmal gezählt", not miss, miss[:5])
big = b"A" * (engine.SCAN_BLOCK - 5) + b"GEHEIM" + b"B" * 100
check("Standard-Blockgrösse (%d MB): Treffer auf der Grenze gefunden" % (engine.SCAN_BLOCK >> 20),
      engine.scan_raw_terms(big, ["geheim"]).get("geheim") == 1)

# =========================================================================
print("\n== I: Unabhängige Prüfung beim Speichern ==")
starts = []
_orig_start = client.ServiceClient.start


def counting_start(self):
    starts.append(id(self))
    return _orig_start(self)


client.ServiceClient.start = counting_start
w = pe.MainWindow()
w.open_file(path("arch.pdf"))
w.mutate("add_note", pno=0, point=[100.0, 400.0], text="zweite Notiz")
w.path = path("arch_out2.pdf")
n_before = len(set(starts))
saved = w.save()
client.ServiceClient.start = _orig_start
check("Speichern: gespeicherte Datei wird in einem eigenen, frischen Dienst geprüft",
      saved and len(set(starts)) == n_before + 1 and id(w.svc) != starts[-1], (saved, len(set(starts)) - n_before))
w.modified = False
w.svc.shutdown()
sys.exit(ts.finish(WORK))
