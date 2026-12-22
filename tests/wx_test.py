# -*- coding: utf-8 -*-
"""
2.1.1 – W^X unter Linux: gleichzeitiges RWX UND der nachträgliche Wechsel RW -> RX (Auftrag Phase 2.1).

Jeder Fall läuft in einem eigenen Kindprozess (die Sperren lassen sich nicht zurücknehmen):
  A  Gegenprobe ohne Schutz: RW -> RX gelingt (die Proben erkennen den Angriff überhaupt)
  B  NUR die 2.1.0-Regel «kein W+X zugleich»: RW -> RX gelingt -> genau die Lücke aus dem Auftrag
  C  NUR seccomp 2.1.1 (= Kernel ohne MDWE): alle vier Proben verweigert
  D  NUR MDWE (Kernel ab 6.3): RW -> RX verweigert (falls der Kernel MDWE kann, sonst übersprungen)
  E  echter Dienst: alle W^X-Proben von innen bestanden, Engine lädt trotz der strengeren Regel
  F  Kernel ohne MDWE (EINVAL simuliert): ehrliche Meldung, kein «erzwungen», aktiv = False
  G  fail-closed: eine fehlgeschlagene W^X-Probe verhindert die PDF-Verarbeitung
Aufruf: python tests/wx_test.py  (unter Windows: übersprungen)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testsupport as ts  # noqa: E402
from testsupport import check  # noqa: E402
_WORK = ts.workdir("pdfeditor-wx-")
if sys.platform != "linux":
    ts.skip("W^X-Tests", "nur Linux")
    sys.exit(ts.finish(_WORK))
ts.allow_dev_engine()
import seccompbpf  # noqa: E402
import sandbox  # noqa: E402


def in_child(fn):
    """fn() im Kindprozess; Ergebnis (JSON) über eine Pipe. Rückgabe (ergebnis | None, exitstatus)."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        try:
            data = json.dumps(fn()).encode()
        except BaseException as ex:                      # noqa: BLE001 – im Kind alles melden
            data = json.dumps({"error": repr(ex)}).encode()
        os.write(w, data)
        os._exit(0)
    os.close(w)
    chunks = []
    while True:
        b = os.read(r, 65536)
        if not b:
            break
        chunks.append(b)
    os.close(r)
    _p, status = os.waitpid(pid, 0)
    try:
        return json.loads(b"".join(chunks) or b"null"), status
    except ValueError:
        return None, status


def probes():
    return {n: [o, d] for n, o, d in sandbox._wx_probes()}


RWRX = "W^X: RW -> RX mit mprotect verweigert (nachträglich ausführbar)"
PKEY = "W^X: RW -> RX mit pkey_mprotect verweigert (nachträglich ausführbar)"
RWX = "W^X: beschreibbarer UND ausführbarer Speicher verweigert"
ANONX = "W^X: anonymer ausführbarer Speicher verweigert"

# ----------------------------------------------------------------------------------------------------------
print("\n== A: Gegenprobe ohne Schutz ==")
res, st = in_child(probes)
check("A: Proben laufen", isinstance(res, dict) and RWRX in res, res)
check("A: ohne Schutz wird RW -> RX erkannt (Probe meldet «ausführbar geworden»)",
      res and res[RWRX][0] is False and "ausführbar" in res[RWRX][1], res and res[RWRX])

# ----------------------------------------------------------------------------------------------------------
print("\n== B: nur die alte Regel (2.1.0: kein W+X zugleich) ==")


def old_rule_only():
    # Nachbau der 2.1.0-Regel: mmap/mprotect nur bei gleichzeitigem W+X verweigert, sonst alles erlaubt
    import ctypes
    import struct
    J = seccompbpf
    arch = J.current_arch()
    t = J.TABLES[arch]
    p = [J._i(J.BPF_LD_W_ABS, 0, 0, J.OFF_NR)]
    for name in ("mmap", "mprotect", "pkey_mprotect"):
        p += [J._i(J.BPF_JEQ_K, 0, 5, t[name]), J._i(J.BPF_LD_W_ABS, 0, 0, J.OFF_ARG(2)),
              J._i(J.BPF_AND_K, 0, 0, J.PROT_WRITE | J.PROT_EXEC), J._i(J.BPF_JEQ_K, 0, 1, J.PROT_WRITE | J.PROT_EXEC),
              J._i(J.BPF_RET_K, 0, 0, J.SECCOMP_RET_ERRNO | 13), J._i(J.BPF_RET_K, 0, 0, J.SECCOMP_RET_ALLOW)]
    p.append(J._i(J.BPF_RET_K, 0, 0, J.SECCOMP_RET_ALLOW))
    raw = b"".join(struct.pack("=HBBI", *ins) for ins in p)
    buf = ctypes.create_string_buffer(raw, len(raw))
    prog = J._SockFprog(len(p), ctypes.cast(buf, ctypes.c_void_p))
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl(J.PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
    if libc.prctl(J.PR_SET_SECCOMP, J.SECCOMP_MODE_FILTER, ctypes.byref(prog), 0, 0) != 0:
        return {"error": "seccomp nicht gesetzt"}
    return probes()


res, st = in_child(old_rule_only)
check("B: alte Regel verweigert RWX", res and res.get(RWX, [False])[0], res)
check("B: alte Regel lässt RW -> RX DURCH (die Lücke, die 2.1.1 schliesst)",
      res and res.get(RWRX, [True])[0] is False, res and res.get(RWRX))

# ----------------------------------------------------------------------------------------------------------
print("\n== C: nur seccomp 2.1.1 (wie ein Kernel ohne MDWE) ==")


def new_seccomp_only():
    seccompbpf.install(seccompbpf.SERVICE_POLICY, mdwe_active=False)
    return probes()


res, st = in_child(new_seccomp_only)
check("C: Kindprozess nicht durch seccomp beendet (Proben brauchen nur erlaubte Aufrufe)",
      os.WIFEXITED(st) and isinstance(res, dict) and "error" not in res, (st, res))
for k in (RWX, RWRX, PKEY, ANONX):
    check("C: %s" % k, res and res.get(k, [False])[0], res and res.get(k))

# ----------------------------------------------------------------------------------------------------------
print("\n== D: nur MDWE (Kernel ab 6.3) ==")


def mdwe_only():
    libc = sandbox._libc()
    m = sandbox._enable_mdwe(libc)
    return {"mdwe": list(m), "probes": probes()}


res, st = in_child(mdwe_only)
if res and res.get("mdwe") and res["mdwe"][3]:
    check("D: MDWE aktiv gemeldet", res["mdwe"][1] is True, res["mdwe"])
    check("D: MDWE allein verweigert RW -> RX", res["probes"][RWRX][0], res["probes"][RWRX])
    check("D: MDWE allein verweigert RWX", res["probes"][RWX][0], res["probes"][RWX])
else:
    ts.skip("D: MDWE", "Kernel ohne PR_SET_MDWE (%s)" % (res and res.get("mdwe")))

# ----------------------------------------------------------------------------------------------------------
print("\n== E: echter Dienst ==")
import client  # noqa: E402
svc = client.ServiceClient()
try:
    svc.start()
    started = True
except sandbox.SandboxError as ex:
    started = False
    print("   Dienst nicht gestartet:", ex)
check("E: Dienst startet (Engine lädt trotz «kein PROT_EXEC bei mprotect»)", started)
if started:
    inner = {n: (o, d) for n, o, d in svc.sandbox_report["checks"]}
    for k in (RWX, RWRX, PKEY, ANONX):
        check("E: von innen: %s" % k, inner.get(k, (False,))[0], inner.get(k))
    mdwe = [n for n in inner if n.startswith("W^X erzwungen") or n.startswith("W^X: Kernel ohne MDWE")]
    check("E: MDWE-Zustand ehrlich gemeldet", len(mdwe) == 1, mdwe)
    pdf = ts.engine().open()
    pdf.new_page().insert_text((72, 72), "W^X-Test")
    data = pdf.tobytes()
    try:
        r = svc.call("open", payload=data, password="")
        check("E: PDF lässt sich im Dienst öffnen", isinstance(r, tuple) or r is not None, type(r).__name__)
    except Exception as ex:                                  # noqa: BLE001
        check("E: PDF lässt sich im Dienst öffnen", False, repr(ex)[:200])
    svc.shutdown()

# ----------------------------------------------------------------------------------------------------------
print("\n== F: Kernel ohne MDWE (EINVAL simuliert) ==")


class FakeLibc:
    def prctl(self, *a):
        import ctypes
        ctypes.set_errno(22)
        return -1


m = sandbox._enable_mdwe(FakeLibc())
check("F: kein «erzwungen» ohne MDWE", "erzwungen" not in m[0] and "ohne MDWE" in m[0], m)
check("F: aktiv = False (aarch64-BTI-Ausnahme bleibt dann gesperrt)", m[3] is False, m)
prog_plain = seccompbpf.build(seccompbpf.SERVICE_POLICY, "aarch64")
prog_bti = seccompbpf.build(dict(seccompbpf.SERVICE_POLICY, bti_exec_ok=True), "aarch64")
BTI = seccompbpf.PROT_READ | seccompbpf.PROT_EXEC | seccompbpf.PROT_BTI


def bti_rules(prog):                           # die Ausnahme ist der Sprung «JEQ R|X|BTI -> erlauben» (jt=2)
    return [i for i in prog if i[0] == seccompbpf.BPF_JEQ_K and i[1] == 2 and i[3] == BTI]


check("F: aarch64 ohne MDWE: kein BTI-Sonderfall im Filter", not bti_rules(prog_plain))
check("F: aarch64 mit MDWE: BTI-Sonderfall genau R|X|BTI (mprotect, pkey_mprotect)", len(bti_rules(prog_bti)) == 2)
check("F: x86_64: nie ein BTI-Sonderfall", not bti_rules(seccompbpf.build(seccompbpf.SERVICE_POLICY, "x86_64")))


class FakeLibcErr:
    def prctl(self, *a):
        import ctypes
        ctypes.set_errno(1)
        return -1


try:
    sandbox._enable_mdwe(FakeLibcErr())
    check("F: anderer Fehler als EINVAL -> Abbruch (fail-closed)", False)
except sandbox.SandboxError:
    check("F: anderer Fehler als EINVAL -> Abbruch (fail-closed)", True)

# ----------------------------------------------------------------------------------------------------------
print("\n== G: fail-closed ==")
src = open(os.path.join(ts.ROOT, "service.py"), encoding="utf-8").read()
check("G: Dienst prüft vor jeder PDF-Verarbeitung alle Prüfungen von innen (inner_checks)",
      "sandbox.inner_checks(" in src)
orig = sandbox._wx_probes
sandbox._wx_probes = lambda: [(RWRX, False, "ausführbar geworden!")]
try:
    got = sandbox._probe_wx()
finally:
    sandbox._wx_probes = orig
check("G: fehlgeschlagene Probe wird als NICHT bestanden gemeldet", got == [(RWRX, False, "ausführbar geworden!")])
sys.exit(ts.finish(_WORK))
