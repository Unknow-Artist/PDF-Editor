# PDF Editor – gehärtete PDF-Engine unter NixOS/Nix bauen (ab 2.1.2)
#
#   nix run 'path:.#engine-bauen'      (im Projektordner; braucht Internet: github.com, pypi.org)
#
# Ruft unverändert tools/build_pymupdf.py auf (alle Commit-, SHA-256- und Wirksamkeitsprüfungen dort). Ergebnis:
# engine-dist/pymupdf-…-linux_x86_64.whl und der Eintrag platforms."linux-x86_64" in engine-build.lock.json.
#
# Warum eine FHS-Umgebung: swig und libclang kommen mit Hash-Prüfung von PyPI und erwarten /lib64 und /usr/include,
# die es unter NixOS nicht gibt. Der Projektordner erscheint darin als /src, der Arbeitsordner als /pdfed-build –
# so gelangt kein Pfad aus dem Benutzerordner in die Engine (pymupdf/_build.py enthält den Build-Pfad).
{ pkgs }:
let
  bauen = pkgs.writeShellScript "pdfed-engine-bauen-innen" ''
    set -eu
    export HOME=/pdfed-build/home LC_ALL=C.UTF-8
    mkdir -p "$HOME"
    # libclang (PyPI) bringt keine Compiler-Header mit und findet die von gcc unter Nix nicht (stddef.h …)
    CPATH=$(cc -print-file-name=include)
    export CPATH
    cd /pdfed-build
    python3 -m venv venv
    exec venv/bin/python /src/tools/build_pymupdf.py --workdir /pdfed-build/work
  '';
  fhs = pkgs.buildFHSEnv {
    name = "pdfed-engine-fhs";
    targetPkgs = p: with p; [ python313 gcc glibc.dev gnumake git binutils cacert unzip stdenv.cc.cc.lib zlib ];
    extraBwrapArgs = [
      "--bind" "\"$PDFED_PROJEKT\"" "/src"
      "--bind" "\"$PDFED_ARBEIT\"" "/pdfed-build"
    ];
    runScript = "${bauen}";
  };
in
pkgs.writeShellScriptBin "engine-bauen" ''
  set -eu
  if [ ! -f tools/build_pymupdf.py ] || [ ! -f engine-build.lock.json ]; then
    echo "Bitte im Projektordner des PDF Editors ausführen." >&2
    exit 1
  fi
  PDFED_PROJEKT=$(pwd -P)
  # /var/tmp statt /tmp: /tmp kann ein kleines tmpfs sein. Nicht im Projekt, sonst kopierte «path:.» ihn in den Store.
  PDFED_ARBEIT=$(mktemp -d /var/tmp/pdfed-engine.XXXXXXXX)
  export PDFED_PROJEKT PDFED_ARBEIT
  trap 'chmod -R u+w "$PDFED_ARBEIT" 2>/dev/null || true; rm -rf "$PDFED_ARBEIT"' EXIT
  ${fhs}/bin/pdfed-engine-fhs
''
