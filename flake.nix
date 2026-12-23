# PDF Editor – Nix-Flake (ab 2.1.0)
#
#   nix run .#engine-bauen            EINMAL ZUERST: gehärtete Engine bauen (Wheel ist nicht im Repository)
#   nix build .#pdf-editor            Programm (Oberfläche startet den PDF-Dienst selbst: Namensräume, pivot_root,
#                                     Landlock, seccomp, cgroup v2 über systemd-run --user --scope)
#   nix build .#pdf-editor-systemd    dasselbe, Dienst aber über den systemd-Socket (NixOS-Modul unten)
#   nix run .#pdf-editor
#   nix build .#pdf-editor-py314      bisheriger Name, seit nixpkgs 26.11 = pdf-editor (Python 3.14 wie Windows)
#   nix develop                       Entwicklung/Tests: python3 tests/run_all.py (Engine wie im Paket geprüft)
#   nix profile install .             ins eigene Profil: «PDF Editor» in der Suche des Startmenüs
#   NixOS: imports = [ pdf-editor.nixosModules.default ];  programs.pdf-editor.enable = true;
#
# Sicherheit (fail-closed, siehe docs/SECURITY_LINUX_NIXOS_SANDBOX.md):
# - Engine: GENAU das gehärtete Wheel aus engine-dist/ (MuPDF 1.28.7, ohne PDF-JavaScript); der Bau bricht ab, wenn
#   sein SHA-256 nicht dem Eintrag platforms."linux-x86_64" in engine-build.lock.json entspricht, und prüft danach,
#   dass die Engine kein JavaScript enthält. autoPatchelfHook verdrahtet die Abhängigkeiten auf die Nix-Store-Pfade;
#   die Prüfsummen NACH dem Anpassen stehen in linux-pfade.json (engine_native_files) und werden zur Laufzeit geprüft.
# - linux-pfade.json: die exakte Laufzeit-Closure als vertrauenswürdige Systemordner (kein FHS, keine Pauschalfreigabe
#   von /nix/store), getrennt für Oberfläche und PDF-Dienst (Dienst-Closure ohne Qt/PySide6 – sonst Abbruch).
# - Die Oberfläche lädt die Engine nie: ihre Python-Umgebung enthält pymupdf gar nicht.
# - Versionen von Python/PySide6/Qt kommen aus nixpkgs (flake.lock), nicht aus requirements-linux.txt.
{
  description = "PDF Editor – PDF-Bearbeitung mit isoliertem PDF-Dienst (gehärtete MuPDF 1.28.7 ohne PDF-JavaScript)";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs = { self, nixpkgs }:
    let
      lib = nixpkgs.lib;
      systems = [ "x86_64-linux" ];
      lockKey = { "x86_64-linux" = "linux-x86_64"; };
      forAllSystems = f: lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
      lock = builtins.fromJSON (builtins.readFile ./engine-build.lock.json);
      appVersion =
        let
          lines = lib.splitString "\n" (builtins.readFile ./pdf_editor.py);
          hit = builtins.filter (l: builtins.match "APP_VERSION = \"[0-9.]+\".*" l != null) lines;
        in builtins.head (builtins.match "APP_VERSION = \"([0-9.]+)\".*" (builtins.head hit));
      # Nur, was das Programm zur Laufzeit braucht (keine Tests, keine Windows-Bauteile, keine Wheels)
      appSrc = lib.fileset.toSource {
        root = ./.;
        fileset = lib.fileset.unions [
          (lib.fileset.fileFilter (f: f.hasExt "py") ./.)
          ./engine-build.lock.json
          ./cve_review.json
          ./docs
        ];
      };

      # pyAttr: «python314» (Standard ab 2.1.2: wie der Windows-Release, in nixpkgs 26.11 vorgebaut)
      mkPackages = pkgs: pyAttr:
        let
          py = pkgs.${pyAttr};
          eng = lock.platforms.${lockKey.${pkgs.stdenv.hostPlatform.system}};

          pymupdf-gehaertet = py.pkgs.buildPythonPackage {
            pname = "pymupdf";
            version = eng.pymupdf.version;
            format = "wheel";
            src = ./engine-dist + "/${eng.wheel}";
            nativeBuildInputs = [ pkgs.autoPatchelfHook ];
            buildInputs = [ pkgs.stdenv.cc.cc.lib ];
            dontStrip = true;
            # fail-closed: nur genau das geprüfte Wheel
            preInstall = ''
              echo "${eng.wheel_sha256}  $src" | sha256sum -c - \
                || { echo "Engine-Wheel weicht von engine-build.lock.json ab – Abbruch" >&2; exit 1; }
            '';
            # ab 2.1.1: Kommandozeile der Engine entfernen (extract_objects, CVE-2026-82035; nie gebraucht)
            # ab 2.1.2: auch fitz/ und alle übersetzten Fassungen (__pycache__/__main__.cpython-*.pyc, .opt-N.pyc, .pyo)
            postInstall = ''
              for pkg in pymupdf fitz; do
                d="$out/${py.sitePackages}/$pkg"
                [ -d "$d" ] || continue
                rm -f "$d"/__main__.py "$d"/__main__.pyc "$d"/__main__.pyo
                find "$d" -path "*/__pycache__/__main__.*" -delete
              done
            '';
            doInstallCheck = true;
            installCheckPhase = ''
              runHook preInstallCheck
              test ! -e "$out/${py.sitePackages}/pymupdf/__main__.py" \
                || { echo "pymupdf/__main__.py (CVE-2026-82035) noch vorhanden – Abbruch" >&2; exit 1; }
              rest=$(find "$out/${py.sitePackages}" \( -path "*/pymupdf/__main__*" -o -path "*/fitz/__main__*" \
                       -o -path "*/pymupdf/__pycache__/__main__*" -o -path "*/fitz/__pycache__/__main__*" \) -print)
              [ -z "$rest" ] || { echo "Engine-Kommandozeile (CVE-2026-82035) noch vorhanden: $rest" >&2; exit 1; }
              ${py.withPackages (_: [ ])}/bin/python3 -I - "$out/${py.sitePackages}" <<'EOF'
              import sys
              sys.path.insert(0, sys.argv[1])
              import pymupdf as fz
              d = fz.open(); d.new_page()
              p = fz._as_pdf_document(d)
              fz.mupdf.pdf_enable_js(p)
              assert fz.VersionFitz == "${eng.mupdf.version}", fz.VersionFitz
              assert not fz.mupdf.pdf_js_supported(p), "PDF-JavaScript ist eingebaut"
              print("Engine geprüft: MuPDF", fz.VersionFitz, "ohne PDF-JavaScript")
              EOF
              runHook postInstallCheck
            '';
            meta = {
              description = "Gehärtete PDF-Engine (MuPDF ${eng.mupdf.version}, ohne PDF-JavaScript) für den PDF Editor";
              license = lib.licenses.agpl3Plus;
              platforms = [ "x86_64-linux" ];
            };
          };

          pythonUi = py.withPackages (ps: [ ps.pyside6 ps.fonttools ]);          # OHNE Engine
          pythonDienst = py.withPackages (ps: [ ps.fonttools pymupdf-gehaertet ]); # OHNE Qt
          closureUi = pkgs.closureInfo { rootPaths = [ pythonUi pkgs.qt6.qtbase pkgs.qt6.qtwayland pkgs.fontconfig ]; };
          closureDienst = pkgs.closureInfo { rootPaths = [ pythonDienst ]; };

          mkApp = { pname, dienstSocket ? null }:
            py.pkgs.buildPythonApplication {
              inherit pname;
              version = appVersion;
              pyproject = false;
              src = appSrc;
              nativeBuildInputs = [ pkgs.makeWrapper pkgs.qt6.wrapQtAppsHook ];
              buildInputs = [ pkgs.qt6.qtbase pkgs.qt6.qtwayland ];
              dontBuild = true;
              dontWrapQtApps = true;
              dontWrapPythonPrograms = true;
              installPhase = ''
                runHook preInstall
                app=$out/share/pdf-editor
                mkdir -p $app $out/bin
                cp *.py engine-build.lock.json cve_review.json $app/
                # ab 2.1.0: Bau- und Prüfwerkzeuge gehören nicht ins Paket (Updates/CVE: flake.lock, vulnix)
                rm -f $app/build.py $app/build_linux.py $app/cve_check.py $app/update_check.py
                cp -r docs $app/docs
                ${pythonDienst}/bin/python3 -I ${./nix/linux-pfade.py} \
                  --closure-ui ${closureUi}/store-paths \
                  --closure-dienst ${closureDienst}/store-paths \
                  --engine ${pymupdf-gehaertet} \
                  --dienst-python ${pythonDienst}/bin/python3 \
                  ${lib.optionalString (dienstSocket != null) "--dienst-socket ${dienstSocket}"} \
                  > $app/linux-pfade.json
                # ab 2.1.0: Menüeintrag (Suche im Startmenü, «Öffnen mit» für PDFs) und Symbol
                install -Dm644 ${./packaging/linux/pdf-editor.desktop} $out/share/applications/pdf-editor.desktop
                install -Dm644 ${./packaging/linux/pdf-editor.png} \
                  $out/share/icons/hicolor/256x256/apps/pdf-editor.png
                runHook postInstall
              '';
              # Wrapper erst nach wrapQtAppsHook (qtWrapperArgs: Qt-Plugins inkl. Wayland)
              postFixup = ''
                makeWrapper ${pythonUi}/bin/python3 $out/bin/pdf-editor \
                  --add-flags "-I $out/share/pdf-editor/pdf_editor.py" \
                  --prefix PATH : ${lib.makeBinPath [ pkgs.fontconfig.bin (lib.getBin pkgs.libsecret) ]} \
                  "''${qtWrapperArgs[@]}"
              '';
              passthru = { inherit pymupdf-gehaertet pythonUi pythonDienst; };
              meta = {
                description = "PDF Editor mit isoliertem PDF-Dienst (Linux-Sandbox: Namensräume, seccomp, Landlock, cgroup v2)";
                license = lib.licenses.agpl3Plus;
                mainProgram = "pdf-editor";
                platforms = [ "x86_64-linux" ];
              };
            };
          # ab 2.1.0 (devShell): Prüfsummen der Engine-.so NACH autoPatchelf (PDFEDITOR_ENGINE_PINS, dllguard.py)
          enginePins = pkgs.runCommand "pdf-editor-engine-pins.json" { } ''
            ${pythonDienst}/bin/python3 -I ${./nix/linux-pfade.py} --nur-engine --engine ${pymupdf-gehaertet} > $out
          '';
        in {
          packages = {
            inherit pymupdf-gehaertet;
            pdf-editor = mkApp { pname = "pdf-editor"; };
            pdf-editor-systemd = mkApp { pname = "pdf-editor-systemd"; dienstSocket = "/run/pdf-editor/dienst.sock"; };
            default = mkApp { pname = "pdf-editor"; };
          };
          dev = { inherit py pymupdf-gehaertet enginePins; };
        };
    in {
      packages = forAllSystems (pkgs:
        (mkPackages pkgs "python314").packages
        // {
          # bisheriger Name der Variante mit Python 3.14 – seit nixpkgs 26.11 dasselbe wie der Standard
          pdf-editor-py314 = (mkPackages pkgs "python314").packages.pdf-editor;
        });

      # ab 2.1.0: «nix develop» – Quellmodus und Tests (python3 tests/run_all.py) mit derselben geprüften Engine
      devShells = forAllSystems (pkgs:
        let
          d = (mkPackages pkgs "python314").dev;
          plug = pkgs.qt6.qtbase.qtPluginPrefix;
        in {
          default = pkgs.mkShell {
            packages = [
              (d.py.withPackages (ps: [ ps.pyside6 ps.fonttools ps.packaging d.pymupdf-gehaertet ]))
              pkgs.qt6.qtwayland pkgs.libsecret pkgs.qpdf pkgs.git pkgs.unzip pkgs.fontconfig
              pkgs.gdb   # harfbuzz_test (Messung)
            ];
            PDFEDITOR_ENGINE_PINS = "${d.enginePins}";
            QT_PLUGIN_PATH = "${pkgs.qt6.qtwayland}/${plug}:${pkgs.qt6.qtbase}/${plug}";
            shellHook = ''
              echo "PDF Editor – Entwicklung (Python ${d.py.version}, Engine aus engine-build.lock.json)"
              echo "  Starten: python3 -I pdf_editor.py     Tests: python3 tests/run_all.py"
            '';
          };
        });

      apps = forAllSystems (pkgs: {
        default = {
          type = "app";
          program = "${self.packages.${pkgs.stdenv.hostPlatform.system}.pdf-editor}/bin/pdf-editor";
          meta.description = "PDF Editor starten";
        };
        # ab 2.1.2: gehärtete Engine bauen (vor dem ersten «nix build»; das Wheel liegt nicht im Repository)
        engine-bauen = {
          type = "app";
          program = "${import ./nix/engine-bau.nix { inherit pkgs; }}/bin/engine-bauen";
          meta.description = "Gehärtete PDF-Engine bauen (engine-dist/, engine-build.lock.json)";
        };
      });

      nixosModules.default = import ./nix/module.nix self;

      checks = forAllSystems (pkgs: {
        inherit (self.packages.${pkgs.stdenv.hostPlatform.system}) pymupdf-gehaertet pdf-editor;
      });
    };
}
