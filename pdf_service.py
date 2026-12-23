# -*- coding: utf-8 -*-
"""
Einstieg des isolierten PDF-Dienstes (ab 2.0).

Im fertigen Programm ist das eine EIGENE Programmdatei («PDF-Editor-Dienst\\PDF-Editor-Dienst.exe») ohne Qt und
ohne Oberfläche; die Oberfläche («PDF-Editor.exe») enthält umgekehrt keine PDF-Engine. Die Oberfläche startet den
Dienst ausschliesslich selbst, in der Sandbox (sandbox.py: AppContainer ohne Fähigkeiten, eingeschränktes Token,
Job-Objekt, Prozessmitigationen; unter Linux Entwicklungs-Sandbox), und spricht mit ihm nur über die geprüfte
Schnittstelle (ipc.py, protocol.py) auf den Standard-Ein-/Ausgabekanälen.

Entwicklung: python -I pdf_service.py --pdf-service (startet die Oberfläche selbst; siehe sandbox.service_command).
"""
import os
import sys

# ab 2.1.2: nie .pyc schreiben. Fehlt __pycache__ (Nix-Paket, frischer Quellordner), legte Python den Ordner beim
# Laden eines Moduls NACH dem Einrichten der Sandbox an – seccomp beendet den Dienst bei mkdir (SIGSYS). Per
# Umgebungsvariable geht das nicht: Der Dienst startet mit -I.
sys.dont_write_bytecode = True

if not getattr(sys, "frozen", False):
    _HERE = os.path.dirname(os.path.abspath(__file__))
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    # ab 2.1.2, nur Quellmodus unter Windows: Pakete der venv (Basis-Interpreter direkt gestartet, siehe
    # sandbox.service_command). Nur ein vorhandener Ordner namens site-packages; .pth-Dateien werden NICHT ausgeführt
    # (sys.path statt site.addsitedir). Im fertigen Programm (frozen) wird die Variable nie gelesen.
    _SITE = os.environ.get("PDFEDITOR_DEV_SITE_PACKAGES", "")
    if sys.platform == "win32" and _SITE and os.path.basename(_SITE).lower() == "site-packages" \
            and os.path.isabs(_SITE) and os.path.isdir(_SITE) and _SITE not in sys.path:
        sys.path.append(_SITE)


def main():
    import dllguard
    ok, _detail = dllguard.harden_dll_search()       # ab 2.0.1: ERSTER Schritt – sichere DLL-Suchreihenfolge
    if not ok:
        return 3
    import sandbox
    if sys.argv[1:] != [sandbox.SERVICE_ARG]:
        # Nur für den Start durch die Oberfläche gedacht – kein Fenster, keine Meldung, keine Verarbeitung.
        return 2
    # Windows: kein dynamischer Code (ACG) ab hier – vor dem Laden der Engine und vor jeder Anfrage.
    # Nicht schon beim Start, weil das Startprogramm (ctypes/libffi) dabei ausführbaren Speicher anlegt.
    if not sandbox.enable_dynamic_code_prohibition():
        return 3
    import service
    return service.main()


if __name__ == "__main__":
    sys.exit(main())
