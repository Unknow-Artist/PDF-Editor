# -*- coding: utf-8 -*-
"""
Oberflächenseite der Verbindung zum isolierten PDF-Dienst (ab 2.0). Kein Qt-Zwang, keine PDF-Engine.

- startet den Dienst über sandbox.start_service() (Windows: AppContainer + eingeschränktes Token + Job +
  Mitigationen; von aussen geprüft), begrüsst ihn mit Zufallswert (Nonce) und lässt die Sandbox von innen
  prüfen; jede fehlgeschlagene Prüfung -> SandboxError, Dienst beendet, keine PDF-Verarbeitung (fail-closed)
- sendet Anfragen nur für bekannte Operationen (protocol.OPS), prüft Argumente schon vor dem Senden
- prüft jede Antwort: Hülle, Nummer und Operation passend zur offenen Anfrage, Ergebnis-Schema, Grösse des
  Binärteils (schon beim Lesen des Kopfes, bevor Speicher belegt wird)
- Zeitlimit je Operation: danach wird der Dienst beendet (Job-Objekt) -> ServiceCrashed
- Antworten sind reine Daten; die Oberfläche führt nichts davon aus und öffnet keine Pfade daraus
"""
import os
import queue
import secrets
import threading

import ipc
import protocol
import sandbox


class ServiceError(Exception):
    """Der Dienst hat die Operation mit einer Meldung abgelehnt (Dokument unverändert)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class ServiceCrashed(ServiceError):
    """Dienst abgestürzt, hängt (Zeitlimit) oder hat das Protokoll verletzt – er wurde beendet."""

    def __init__(self, message):
        super().__init__("crashed", message)


class ServiceBusy(ServiceError):
    def __init__(self):
        super().__init__("busy", "Der PDF-Dienst ist beschäftigt.")


class ServiceClient:
    def __init__(self, font_catalog=None, pump=None):
        self.proc = None
        self.font_catalog = list(font_catalog or [])
        self._catalog_set = set(self.font_catalog)
        self.pump = pump                    # Aufruf während des Wartens (Oberfläche neu zeichnen), optional
        self.sandbox_report = None
        self.outer_report = None
        self.engine = None
        self.fonts_sent = set()
        self.busy = False
        self._id = 0
        self._rq = self._resq = self._thread = None

    # ------------------------------------------------------------------
    @property
    def running(self):
        return self.proc is not None and self.proc.alive()

    def start(self):
        """Dienst starten und Sandbox bestätigen. Wirft sandbox.SandboxError (fail-closed)."""
        self.kill()
        canary = sandbox.make_canary()
        try:
            self.proc = sandbox.start_service()
            self._rq, self._resq = queue.Queue(), queue.Queue()
            self._thread = threading.Thread(target=self._reader, name="pdf-service-reader", daemon=True)
            self._thread.start()
            nonce = secrets.token_hex(32)
            try:
                res, _ = self._call("hello", {"nonce": nonce, "version": ipc.PROTO_VERSION, "canary": canary},
                                    b"", 60)
            except ServiceError as ex:
                raise sandbox.SandboxError("Der PDF-Dienst hat die Sandbox-Prüfung nicht bestanden (%s)."
                                           % ex.message)
            if res["nonce"] != nonce or res["version"] != ipc.PROTO_VERSION:
                raise sandbox.SandboxError("Unerwartete Antwort des PDF-Dienstes (Begrüssung).")
            rep = res["sandbox"]
            expect = sandbox.expected_level()    # Windows unverändert; Linux ab 2.1.0 (Entwicklungsstufe nur im Quellmodus)
            bad = [c for c in rep["checks"] if not c[1]]
            if rep["level"] != expect:
                bad.append(["Sandbox-Stufe", False, rep["level"]])
            outer = self.proc.verify_outer() if hasattr(self.proc, "verify_outer") else list(self.proc.outer)
            bad += [list(c) for c in outer if not c[1]]
            if not rep["checks"] or not outer:
                bad.append(["Prüfungen vorhanden", False, "keine"])
            if bad:
                raise sandbox.SandboxError("Sandbox nicht bestätigt: %s"
                                           % "; ".join("%s (%s)" % (c[0], c[2]) for c in bad[:6]))
            self.sandbox_report = rep
            self.outer_report = [list(c) for c in outer]
            self.engine = res["engine"]
            if self.engine["js_compiled"] and (sandbox.packaged() or os.environ.get("PDFEDITOR_ALLOW_JS_ENGINE") != "1"):
                # Die gehärtete Engine (tools/build_pymupdf.py) hat kein PDF-JavaScript. Ein Programm mit
                # Standard-Engine startet nur mit ausdrücklicher Freigabe (Entwicklung/Tests).
                raise sandbox.SandboxError("Die PDF-Engine enthält PDF-JavaScript (nicht die gehärtete Engine).")
            self.fonts_sent = set()
            if self.font_catalog:
                try:
                    self.call("font_catalog", paths=self.font_catalog)
                except ServiceError as ex:
                    raise sandbox.SandboxError("Der PDF-Dienst ist beim Start ausgefallen (%s)." % ex.message)
        except BaseException:
            self.kill()
            raise
        finally:
            try:
                os.remove(canary)
            except OSError:
                pass
        return self

    def ensure(self):
        if not self.running:
            self.start()
        return self

    def kill(self):
        if self.proc is not None:
            try:
                self.proc.kill()
            finally:
                self.proc = None
        if self._rq is not None:
            self._rq.put(None)
        self._rq = self._resq = self._thread = None
        self.busy = False

    def shutdown(self):
        if self.running:
            try:
                self._call("shutdown", {}, b"", 10)
            except ServiceError:
                pass
        self.kill()

    # ------------------------------------------------------------------
    def _reader(self):
        rq, resq, proc = self._rq, self._resq, self.proc
        read = lambda n: os.read(proc.rfd, n)               # noqa: E731
        while True:
            maxp = rq.get()
            if maxp is None:
                return
            try:
                res = ipc.read_frame(read, ipc.KIND_RESPONSE, max_payload=maxp)
            except BaseException as ex:                      # noqa: B902
                resq.put(ex)
                return
            resq.put(res)

    def _write(self, data):
        mv = memoryview(data)
        while mv:
            k = os.write(self.proc.wfd, mv)
            mv = mv[k:]

    def _call(self, name, args, payload, timeout):
        op = protocol.OPS[name]
        if self.busy:
            raise ServiceBusy()
        if self.proc is None:
            raise ServiceCrashed("Der PDF-Dienst läuft nicht.")
        try:
            args = op.req(args, "$.args")                   # eigene Anfrage prüfen (vor dem Senden)
        except ipc.ProtocolError as ex:
            raise ServiceError("invalid", "Ungültige Eingabe (%s)." % ex)
        if len(payload) > op.pin:
            raise ServiceError("limit", "Die Daten sind zu gross für diese Aktion.")
        self.busy = True
        try:
            self._id += 1
            rid = self._id
            try:
                ipc.write_frame(self._write, ipc.KIND_REQUEST, protocol.request_envelope(rid, name, args), payload)
            except (OSError, ipc.ProtocolError) as ex:
                self.kill()
                raise ServiceCrashed("Verbindung zum PDF-Dienst unterbrochen (%s)." % type(ex).__name__)
            self._rq.put(op.pout)
            got = None
            waited, step = 0.0, 0.05
            while got is None:
                try:
                    got = self._resq.get(timeout=step)
                except queue.Empty:
                    waited += step
                    if waited >= timeout:
                        self.kill()
                        raise ServiceCrashed("Der PDF-Dienst hat nicht rechtzeitig geantwortet (über %d s) und wurde "
                                             "beendet. Die Datei ist möglicherweise manipuliert oder zu umfangreich."
                                             % timeout)
                    if self.pump is not None:
                        self.pump()
            if isinstance(got, BaseException):
                self.kill()
                raise ServiceCrashed("Der PDF-Dienst wurde unerwartet beendet oder hat ungültig geantwortet "
                                     "(%s). Die Datei hat die PDF-Engine möglicherweise zum Absturz gebracht."
                                     % (got if isinstance(got, ipc.ProtocolError) else type(got).__name__))
            obj, out = got
            try:
                protocol.check_response_envelope(obj)
                if obj["id"] != rid or obj["op"] != name:
                    raise ipc.ProtocolError("Antwort passt nicht zur Anfrage")
                if obj["ok"]:
                    res = op.resp(obj["result"], "$.result")
                    if len(out) > op.pout:
                        raise ipc.ProtocolError("Binärteil zu gross")
                    return res, out
                if out:
                    raise ipc.ProtocolError("Fehlermeldung mit Binärteil")
            except ipc.ProtocolError as ex:
                self.kill()
                raise ServiceCrashed("Ungültige Antwort des PDF-Dienstes (%s) – Dienst beendet." % ex)
            err = obj["error"]
            raise ServiceError(err["code"], err["message"])
        finally:
            self.busy = False

    def call(self, op, /, payload=b"", timeout=None, **args):
        """Operation ausführen. Rückgabe (ergebnis, binärteil). Fehler: ServiceError / ServiceCrashed.
        (op ist nur positionell: Argumente der Operation dürfen z. B. «name» heissen.)"""
        if op not in protocol.OPS:
            raise ServiceError("invalid", "Unbekannte Operation.")
        self.ensure()
        return self._call(op, args, payload or b"", timeout or protocol.OPS[op].timeout)

    # ------------------------------------------------------------------
    def ensure_font(self, spec, reader):
        """Schrift einer Schriftwahl an den Dienst übergeben, falls er sie in der Sandbox nicht selbst lesen kann.
        reader(path) -> bytes liest nur Pfade aus dem eigenen Schriftenverzeichnis der Oberfläche."""
        spec = spec or {}
        paths = [spec.get("path")]
        if spec.get("path") and isinstance(spec.get("variants"), dict):      # ab 2.1.0: Fett/Kursiv-Dateien
            paths += [spec["variants"].get(k) for k in ("b", "i", "bi")]
        for path in paths:
            if not isinstance(path, str) or not path or path in self.fonts_sent or path not in self._catalog_set:
                continue
            data = reader(path)
            if data:
                self.call("font_register", payload=data, path=path)
                self.fonts_sent.add(path)
