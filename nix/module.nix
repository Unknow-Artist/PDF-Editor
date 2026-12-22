# PDF Editor – NixOS-Modul (ab 2.1.0)
#
#   imports = [ pdf-editor.nixosModules.default ];
#   programs.pdf-editor.enable = true;               # Programm; Dienst über systemd-run --user --scope (cgroup v2)
#   programs.pdf-editor.systemdDienst = true;        # optional: Dienst als socket-aktivierte System-Unit
#   users.users.<name>.extraGroups = [ "pdf-editor" ];   # nur mit systemdDienst: Zugriff auf den Socket
#
# systemdDienst: je Verbindung eine eigene Unit pdf-editor-dienst@<nr>-<pid>-<uid>.service mit DynamicUser,
# ProtectSystem=strict, PrivateNetwork, RestrictAddressFamilies=AF_UNIX, MemoryDenyWriteExecute, NoNewPrivileges,
# PrivateTmp, leeren Capabilities und einer Systemaufruf-Positivliste – die ÄUSSERE Schicht. Im Dienst richtet
# sandbox.apply_linux_self_sandbox zusätzlich die innere Sandbox ein (gleich wie ohne systemd). Die Oberfläche prüft
# die Unit-Eigenschaften von aussen (systemctl show); fehlt eine, wird kein PDF verarbeitet (fail-closed).
self:
{ config, lib, pkgs, ... }:
let
  cfg = config.programs.pdf-editor;
  pkgsFlake = self.packages.${pkgs.stdenv.hostPlatform.system};
  app = if cfg.systemdDienst then pkgsFlake.pdf-editor-systemd else pkgsFlake.pdf-editor;
in
{
  options.programs.pdf-editor = {
    enable = lib.mkEnableOption "PDF Editor (mit isoliertem PDF-Dienst)";
    systemdDienst = lib.mkEnableOption ''
      den PDF-Dienst als socket-aktivierte systemd-System-Unit (DynamicUser, zusätzliche äussere Sandbox).
      Benutzer brauchen die Gruppe «pdf-editor»'';
    cpuQuota = lib.mkOption {
      type = lib.types.str;
      default = "100%";
      description = ''
        CPUQuota der Dienst-Unit (100% = ein Kern). Die Oberfläche verlangt höchstens 50 % der GESAMTEN
        Rechenleistung (limits.SERVICE_CPU_RATE_PERCENT) – auf Rechnern mit einem Kern «50%» setzen.'';
    };
  };

  config = lib.mkIf cfg.enable (lib.mkMerge [
    {
      environment.systemPackages = [ app ];
      # Fonts für die Schriftauswahl (fontconfig); Wayland wird bevorzugt (linuxgui.py)
      fonts.fontconfig.enable = lib.mkDefault true;
    }
    (lib.mkIf cfg.systemdDienst {
      users.groups.pdf-editor = { };

      systemd.sockets.pdf-editor-dienst = {
        description = "PDF Editor – Socket des isolierten PDF-Dienstes";
        wantedBy = [ "sockets.target" ];
        socketConfig = {
          ListenStream = "/run/pdf-editor/dienst.sock";
          Accept = true;
          SocketUser = "root";
          SocketGroup = "pdf-editor";
          SocketMode = "0660";
          DirectoryMode = "0755";
          MaxConnections = 64;
          MaxConnectionsPerSource = 8;
        };
      };

      systemd.services."pdf-editor-dienst@" = {
        description = "PDF Editor – isolierter PDF-Dienst (Verbindung %i)";
        unitConfig.CollectMode = "inactive-or-failed";
        environment = { PDFEDITOR_SERVICE = "1"; LANG = "C.UTF-8"; };
        serviceConfig = {
          Type = "simple";
          ExecStart = "${app.pythonDienst}/bin/python3 -I ${app}/share/pdf-editor/pdf_service.py --pdf-service";
          StandardInput = "socket";
          StandardOutput = "socket";
          StandardError = "null";
          DynamicUser = true;
          UMask = "0077";
          # Ressourcen (limits.py)
          MemoryMax = "4294967296";
          MemorySwapMax = "0";
          TasksMax = 16;
          CPUQuota = cfg.cpuQuota;
          # Dateisystem
          ProtectSystem = "strict";
          ProtectHome = true;
          PrivateTmp = true;
          PrivateDevices = true;
          ProtectProc = "invisible";
          ProtectKernelTunables = true;
          ProtectKernelModules = true;
          ProtectKernelLogs = true;
          ProtectControlGroups = true;
          ProtectClock = true;
          ProtectHostname = true;
          # Netz
          PrivateNetwork = true;
          RestrictAddressFamilies = [ "AF_UNIX" ];
          IPAddressDeny = "any";
          # Rechte
          NoNewPrivileges = true;
          CapabilityBoundingSet = [ "" ];
          AmbientCapabilities = [ "" ];
          RestrictSUIDSGID = true;
          LockPersonality = true;
          RestrictRealtime = true;
          MemoryDenyWriteExecute = true;
          RemoveIPC = true;
          KeyringMode = "private";
          RestrictNamespaces = "user mnt net ipc uts pid cgroup";
          # Systemaufrufe (Begründung: packaging/systemd/pdf-editor-dienst@.service)
          SystemCallArchitectures = "native";
          SystemCallFilter = [
            "@system-service"
            "~@privileged @resources @obsolete @debug @cpu-emulation @raw-io @reboot @swap @module @clock @setuid @chown @keyring"
            "unshare mount umount2 pivot_root sethostname capset prlimit64 setrlimit landlock_create_ruleset landlock_add_rule landlock_restrict_self"
          ];
        };
      };
    })
  ]);
}
