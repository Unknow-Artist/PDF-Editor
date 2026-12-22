# -*- coding: utf-8 -*-
"""
Erzeugt «linux-pfade.json» im Nix-Build (flake.nix, installPhase) – ab 2.1.0.

Inhalt (siehe linuxpaths.py): die EXAKTE Laufzeit-Closure als vertrauenswürdige Systemordner, getrennt für die
Oberfläche (system_lib_dirs) und den PDF-Dienst (dienst_lib_dirs, ohne Qt/PySide6), die Python-Umgebung des
Dienstes (dienst_python), die SHA-256 der Engine-Bibliotheken NACH autoPatchelf (engine_native_files; das Wheel
selbst wurde vorher gegen engine-build.lock.json geprüft) und optional den systemd-Socket (dienst_socket).
«paket»: «nix» macht das Programm zum fertigen Programm (sandbox.packaged(): keine Entwicklungsschalter).

Aufruf: python linux-pfade.py --closure-ui F --closure-dienst F --engine STOREPFAD --dienst-python PFAD
                              [--dienst-socket PFAD]
"""
import argparse
import hashlib
import json
import os
import sys


def store_paths(path):
    """Ordner der Closure. Ab 2.1.0 (VM-Test NixOS): Eine Closure enthält auch einzelne Dateien (z. B.
    «…-wildmidi.cfg»); die sind keine Bibliotheksordner und gehören nicht in die Liste – sonst lehnt linuxpaths
    die ganze Datei ab (fail-closed) und kein Systemordner gilt mehr."""
    with open(path, encoding="utf-8") as f:
        paths = {ln.strip() for ln in f if ln.strip().startswith("/nix/store/")}
    return sorted(p for p in paths if os.path.isdir(p) and not os.path.islink(p))


def engine_files(store):
    out = {}
    for dp, _dn, fns in os.walk(store):
        if os.path.basename(dp) != "pymupdf":
            continue
        for fn in sorted(fns):
            if fn.endswith(".so") or ".so." in fn:
                p = os.path.join(dp, fn)
                with open(p, "rb") as f:
                    out[p] = hashlib.sha256(f.read()).hexdigest()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--closure-ui", required=True)
    ap.add_argument("--closure-dienst", required=True)
    ap.add_argument("--engine", required=True)
    ap.add_argument("--dienst-python", required=True)
    ap.add_argument("--dienst-socket", default=None)
    ap.add_argument("--nur-engine", action="store_true",
                    help="nur {engine_native_files} ausgeben (devShell: PDFEDITOR_ENGINE_PINS)")
    if "--nur-engine" in sys.argv:
        files = engine_files(sys.argv[sys.argv.index("--engine") + 1])
        if len(files) < 4:
            sys.exit("Engine-Bibliotheken nicht gefunden (%d)" % len(files))
        json.dump({"engine_native_files": files}, sys.stdout, indent=1)
        sys.stdout.write("\n")
        return
    a = ap.parse_args()
    files = engine_files(a.engine)
    if len(files) < 4:
        sys.exit("Engine-Bibliotheken nicht gefunden (%d) – Paketbau abgebrochen" % len(files))
    ui, svc = store_paths(a.closure_ui), store_paths(a.closure_dienst)
    if any("pyside6" in p.lower() or "-qtbase-" in p for p in svc):
        sys.exit("Die Closure des PDF-Dienstes enthält Qt/PySide6 – Paketbau abgebrochen (Trennung UI/Dienst)")
    data = {"schema": 1, "paket": "nix",
            "system_lib_dirs": sorted(set(ui) | set(svc)),
            "dienst_lib_dirs": svc,
            "optional_lib_dirs": ["/run/opengl-driver/lib"],
            "dienst_python": a.dienst_python,
            "engine_native_files": files}
    if a.dienst_socket:
        data["dienst_socket"] = a.dienst_socket
    json.dump(data, sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
