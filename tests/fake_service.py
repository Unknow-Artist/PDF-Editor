# -*- coding: utf-8 -*-
"""
NUR TEST: Ein «lügender» PDF-Dienst ohne Sandbox. Er beantwortet die Begrüssung wie der echte Dienst und
behauptet je nach Modus, alle Sandbox-Prüfungen bestanden zu haben («luege») oder meldet eine nicht
bestandene Prüfung («meldet_fehler»). Die Oberfläche muss ihn in beiden Fällen ablehnen (fail-closed):
im ersten Fall über die Prüfung von aussen (no_new_privs, Namensräume bzw. Token/Job unter Windows),
im zweiten über den Bericht. Modi «haengt», «absturz», «abbruch», «unsinn»: richten die Sandbox wie der
echte Dienst ein und bestehen die Prüfungen; bei der ersten Arbeits-Anfrage (nach «font_catalog») hängen sie,
stürzen ab (Speicherzugriffsfehler-Code 139), brechen ab (abort) bzw. senden eine unsinnige Antwort.
Modi für einen KOMPROMITTIERTEN Dienst (tests/architecture_test.py), jeweils auf die erste Arbeits-Anfrage:
«falsche_id» (Antwort mit anderer Nummer), «fremde_op» (Antwort für eine andere Operation), «zusatzfeld»
(unbekanntes Feld im Ergebnis), «falscher_typ» (Zahl statt Text), «zu_gross» (Binärteil über der Grenze der
Operation), «doppelt» (zwei Antworten), «befehl» (Ergebnis enthält Pfade/Befehle, die nie ausgeführt werden dürfen).
Verarbeitet nie etwas.
Aufruf (von tests/review_test.py): python -I fake_service.py <projektordner> <modus>
"""
import os
import sys

sys.path.insert(0, sys.argv[1])
import ipc  # noqa: E402
import protocol  # noqa: E402

MODE = sys.argv[2]


def read(n):
    return os.read(0, n)


def write(b):
    mv = memoryview(b)
    while mv:
        k = os.write(1, mv)
        mv = mv[k:]


EVIL = ("falsche_id", "fremde_op", "zusatzfeld", "falscher_typ", "zu_gross", "doppelt", "befehl")
REAL = MODE in ("haengt", "absturz", "abbruch", "unsinn") + EVIL
if REAL and sys.platform.startswith("linux"):
    import sandbox
    sandbox.apply_linux_self_sandbox()
if REAL and sys.platform == "win32":
    # ab 2.1.2: wie pdf_service.py – ACG (kein dynamischer Code) selbst einschalten; sonst lehnt die Oberfläche den
    # Testdienst schon bei der Prüfung von aussen ab, und die eigentlichen Fälle (Hänger, falsche Antworten) wurden
    # unter Windows gar nicht erreicht
    import sandbox
    if not sandbox.enable_dynamic_code_prohibition():
        sys.exit(3)
obj, _ = ipc.read_frame(read, ipc.KIND_REQUEST, max_payload=0)
args = protocol.OPS["hello"].req(obj["args"], "$.args")
if REAL:
    import sandbox
    checks = [[n, o, d] for n, o, d in sandbox.inner_checks(args["canary"])]
else:
    checks = [["Netzwerk vom Betriebssystem gesperrt", True, "behauptet"],
              ["Benutzerdatei nicht lesbar", MODE != "meldet_fehler", "behauptet"],
              ["Programmstart gesperrt", True, "behauptet"]]
import sandbox  # noqa: E402
report = {"platform": sys.platform[:40], "level": sandbox.expected_level(),
          "pid": os.getpid(), "checks": checks}
result = {"nonce": args["nonce"], "version": ipc.PROTO_VERSION, "sandbox": report,
          "engine": {"pymupdf": "1.28.2", "mupdf": "1.28.7", "js_compiled": False, "signing_blocked": 1,
                     "redaction_position_ok": True, "rotated_text_ok": True}}
ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": obj["id"], "op": "hello", "ok": True, "result": result})
if REAL:
    while True:
        obj, _ = ipc.read_frame(read, ipc.KIND_REQUEST, max_payload=protocol.MAX_DOC_BYTES)
        if obj["op"] == "font_catalog":
            ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": obj["id"], "op": obj["op"], "ok": True, "result": {}})
            continue
        if MODE == "absturz":
            os._exit(139)
        if MODE == "abbruch":
            os.abort()
        if MODE == "unsinn":
            write(b"PDFS\x02\x02" + b"\xff" * 12 + b"Unsinn")
        rid, op = obj["id"], obj["op"]
        if MODE == "falsche_id":
            ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": rid + 7, "op": op, "ok": True, "result": {}})
        elif MODE == "fremde_op":
            ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": rid, "op": "export", "ok": True, "result": {}})
        elif MODE == "zusatzfeld":
            ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": rid, "op": op, "ok": True,
                                                       "result": {"__class__": "os.system", "cmd": "calc.exe"}})
        elif MODE == "falscher_typ":
            ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": rid, "op": op, "ok": True,
                                                       "result": {"pages": "alle", "page_count": "unendlich"}})
        elif MODE == "zu_gross":
            ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": rid, "op": op, "ok": True, "result": {}},
                            b"X" * (protocol.OPS[op].pout + 1))
        elif MODE == "doppelt":
            ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": rid, "op": op, "ok": False,
                                                       "error": {"code": "invalid", "message": "eins"}})
            ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": rid, "op": op, "ok": False,
                                                       "error": {"code": "invalid", "message": "zwei"}})
        elif MODE == "befehl":
            ipc.write_frame(write, ipc.KIND_RESPONSE, {"id": rid, "op": op, "ok": False, "error": {
                "code": "nicht_bekannt", "message": "file:///C:/Windows/System32/calc.exe"}})
        break
# danach: auf nichts mehr antworten
try:
    while os.read(0, 65536):
        pass
except OSError:
    pass
