# PDF Editor 2.1.0 – Sandbox des PDF-Dienstes unter Linux und NixOS

Stand 14.12.2026. Gilt für Linux (gängige Distributionen mit cgroup v2) und NixOS. Unter Windows ändert sich nichts:
dort gilt unverändert der AppContainer (`sandbox.py`, Windows-Teil; `SECURITY_TESTPLAN_WINDOWS.md`).

Grundsätze wie unter Windows:

- **Trennung:** Die Oberfläche lädt nie die PDF-Engine. Alles Parsen findet im isolierten PDF-Dienst statt.
- **Fail-closed:** Lässt sich eine Schutzmassnahme nicht einrichten oder nicht bestätigen, startet der Dienst nicht
  (`SandboxError`), und es wird kein PDF verarbeitet. Abgeschwächte Varianten gibt es im Programm nicht.
- **Doppelt geprüft:** Jede Massnahme wird vom Dienst selbst (von innen) und von der Oberfläche (von aussen)
  geprüft, mit OK/FAIL je Punkt. Zu sehen mit `PDF-Editor --sandbox-diagnose`.

Ausgangslage bis 2.0.2 war unter Linux nur eine Entwicklungs-Sandbox: eigener User- und Netz-Namensraum, Landlock
und Ressourcengrenzen. Diese ist jetzt durch die unten beschriebene Produktiv-Sandbox ersetzt.

---

## 1. Schichten im Überblick

```
Oberfläche (Qt, KEINE Engine)
  │  startet den Dienst in einer EIGENEN cgroup v2  ─────────────  memory.max, memory.swap.max=0, cpu.max, pids.max
  │     (systemd-run --user --scope │ root: eigene cgroup │ optional: systemd-Socket-Unit mit DynamicUser)
  ▼
Wächterprozess  ── wartet nur; seccomp (9 Aufrufe), Landlock ohne Regeln, keine Capabilities, rlimits
  └─ PDF-Dienst = PID 1 im eigenen PID-Namensraum
       Namensräume: user (nur eigene UID), mnt, net, ipc, uts, pid, cgroup
       Dateisystem: pivot_root in ein leeres tmpfs, nur read-only-Binds des Nötigen, eigenes /proc
       Netz: leer (nur «lo», ausgeschaltet, keine Adresse, keine Route)
       Landlock: nur Lesen in den eingebundenen Ordnern; kein Schreiben, kein Ausführen, kein TCP, keine Signale
       Rechte: no_new_privs, alle Capabilities abgegeben (auch Bounding/Ambient), Securebits gesperrt
       Speicher: W^X (PR_SET_MDWE + seccomp-Regel), RLIMIT_AS/FSIZE=0/CORE=0/NOFILE
       seccomp-bpf: Positivliste (57 Aufrufe), alles andere -> Prozessende (SIGSYS)
       danach: Engine laden, .so-Positivliste (SHA-256) prüfen, Anfragen bearbeiten
```

## 2. Gegenüberstellung Windows-AppContainer ↔ Linux

| Schutzziel | Windows 11 (AppContainer, seit 2.0.1) | Linux/NixOS (ab 2.1.0) | Bewertung |
|---|---|---|---|
| **Kein Netzwerk** | AppContainer ohne Fähigkeit `internetClient`; die Windows-Filterplattform sperrt (auch localhost). Socket anlegbar, `connect` → WSAEACCES. | Leerer Netz-Namensraum: nur `lo`, ausgeschaltet, keine Adresse, keine Route. Zusätzlich verweigert **seccomp schon `socket()`** (EACCES), Landlock sperrt TCP-Bind/-Connect. systemd-Variante: zusätzlich `PrivateNetwork`, `RestrictAddressFamilies=AF_UNIX`, `IPAddressDeny=any`. | **strenger** (kein Socket überhaupt, auch kein Unix-/Netlink-Socket) |
| **Keine Benutzerdateien** | ACL-Prüfung: Container hat keinen Zugriff auf das Profil, auf `%TEMP%` usw. | Der Dienst **sieht** Benutzerdateien gar nicht (eigene Wurzel per `pivot_root`, nur eingebundene Programm-/Bibliotheksordner). Landlock erlaubt darin nur Lesen. | **strenger** (Benutzerdateien existieren im Dienst nicht) |
| **Nicht schreiben** | Nur der eigene Container-Ordner ist beschreibbar. | Gar nichts beschreibbar: alle Einhängungen read-only, Landlock ohne Schreibrechte, `RLIMIT_FSIZE=0`. | **strenger** |
| **Kein Programmstart** | `PROCESS_CREATION_CHILD_PROCESS_RESTRICTED` + Job (höchstens 1 Prozess). | seccomp: `fork`/`vfork`/`clone` ohne `CLONE_THREAD` → EPERM, `execve`/`execveat` → EPERM, `clone3` → ENOSYS. Landlock: kein Ausführen. Dazu `pids.max`, eigener PID-Namensraum. | gleichwertig, mehrfach |
| **Keine Privilegien** | Alle Privilegien ausser `SeChangeNotify` endgültig entfernt; Integritätsstufe «niedrig». | Alle Capabilities abgegeben (Effective/Permitted/Inheritable/Bounding/Ambient leer), Securebits gesperrt, `no_new_privs`. Im User-Namensraum ist nur die eigene UID abgebildet (kein root). | gleichwertig |
| **Kein Neustart/Herunterfahren** | Kein `SeShutdownPrivilege`, kein Kindprozess (`shutdown.exe`). | Kein `CAP_SYS_BOOT`. `reboot`/`kexec_*` stehen nicht in der Positivliste: Der Aufruf **beendet den Dienst** (nachgewiesen, Abschnitt 9). Kein Programmstart. | gleichwertig |
| **Ressourcen** | Job-Objekt: 4096 MB Speicher, harte CPU-Obergrenze 50 %, 1 Prozess. | cgroup v2: `memory.max` = 4096 MB, `memory.swap.max` = 0, `cpu.max` = 50 % der gesamten Rechenleistung, `pids.max` = 16. Dazu `RLIMIT_AS` 6144 MB. | gleichwertig |
| **Kein dynamischer Code** | ACG (`PROHIBIT_DYNAMIC_CODE`), vom Dienst selbst gesetzt, innen und aussen geprüft. | `PR_SET_MDWE(REFUSE_EXEC_GAIN)`: kein Speicher wird nachträglich ausführbar. Dazu eine seccomp-Regel: `mmap`/`mprotect` mit Schreiben UND Ausführen → EACCES. systemd: `MemoryDenyWriteExecute`. | gleichwertig |
| **Systemaufrufe einschränken** | keine Entsprechung (Win32k-Sperre bewusst nicht gesetzt) | **seccomp-bpf-Positivliste**, Abschnitt 5: Kernel-Angriffsfläche auf rund 60 Aufrufe reduziert. | **strenger** |
| **Keine fremden Prozesse sehen/beeinflussen** | Job-UI-Einschränkungen, Integritätsstufe | Eigener PID-Namensraum (der Dienst ist PID 1 und allein), eigenes `/proc`, `kill`/`ptrace`/`process_vm_*` verboten, Landlock-Scoping für Signale. | **strenger** |
| **Keine Oberfläche/Zwischenablage** | Job: kein Zugriff auf Zwischenablage, Desktop, fremde Fenster-Handles, globale Atome. | Kein Weg zum Anzeige-Server: Wayland-/X11-Sockets liegen ausserhalb der Wurzel, und `socket()` ist verboten. Kein D-Bus. Eigener IPC-Namensraum (kein gemeinsamer SysV-Speicher). | gleichwertig |
| **Geladene Bibliotheken** | DLL-Positivliste (SHA-256), System-DLLs nur aus System32/WinSxS mit vertrauenswürdigem Besitzer. | `.so`-Positivliste (SHA-256) im fertigen Programm. Systembibliotheken nur aus vertrauenswürdigen Systemordnern (root-eigen, nicht beschreibbar): FHS bzw. die **exakte Nix-Closure**. Engine-`.so` auch im Quellmodus gegen den Lock geprüft. | gleichwertig |
| **Prüfung von aussen** | Token, Job, Mitigationen per Windows-API am angehaltenen und am laufenden Prozess. | `/proc/<pid>/{status,ns,uid_map,mountinfo,net,limits,cgroup,root}` an Wächter und Dienst, cgroup-Dateien. systemd-Variante: zusätzlich `systemctl show`. | gleichwertig |
| **Was Windows bietet, Linux nicht** | Integritätsstufen, AppContainer-SID-ACLs, LPAC. | Entsprechung über die leere Dateisicht. Eigenheit: Ein eigener User-Namensraum ist Kernel-Angriffsfläche (Einrichtung); danach verbietet seccomp `unshare`/`setns`/`mount`. | siehe Abschnitt 11 |

## 3. Ablauf beim Start (`sandbox.apply_linux_self_sandbox`)

Alles läuft im Dienst als erster Schritt: einziger Thread, **vor** dem Laden der Engine.

0. **Vorab im ursprünglichen Namensraum:**
   - Architektur bestimmen (seccomp-Tabelle für x86_64/aarch64, sonst Abbruch).
   - Vertrauenswürdige System- und Schriftordner ermitteln und prüfen (`linuxpaths`, Abschnitt 8). Die
     Prüfung geschieht hier, weil root-Dateien im eigenen User-Namensraum als «nobody» erscheinen. Das Ergebnis
     wird gemerkt.
   - Bind-Liste berechnen. Verbotene Ordner führen zum Abbruch: `/`, `/home`, `/root`, `/tmp`, `/run`, `/etc`,
     `/var`, `/nix/store` als Ganzes und das Benutzerprofil selbst bzw. dessen Elternordner.
   - cgroup prüfen (Abschnitt 6).
1. **`unshare`** für user, mnt, net, ipc, uts, pid und cgroup:
   - `setgroups` wird auf `deny` gesetzt.
   - `uid_map`/`gid_map` bilden nur die eigene Kennung ab (`<uid> <uid> 1`).
   - Rechnername `pdf-dienst`.
2. **`fork`:** Der Elternprozess wird zum **Wächter**. Er schliesst stdin/stdout, gibt alle Capabilities ab,
   aktiviert Landlock ohne Regeln, setzt seinen eigenen seccomp-Filter und wartet. Das Kind ist PID 1 im neuen
   PID-Namensraum (`PR_SET_PDEATHSIG`).
3. **Dateisystem:**
   - `/` wird privat eingehängt.
   - Ein tmpfs dient als Zwischenwurzel; `pivot_root` dorthin, die alte Wurzel liegt dann unter `/oldroot`.
   - Die neue Wurzel ist ein weiteres tmpfs. Die Binds werden einzeln eingehängt und read-only/`nosuid`/`nodev`
     neu eingehängt; gesperrte Optionen der Quelle bleiben dabei erhalten.
   - Verknüpfungen der obersten Ebene werden übernommen (merged-/usr: `/lib -> usr/lib`).
   - Ein eigenes `/proc` wird eingehängt (read-only, `nosuid`, `nodev`, `noexec`).
   - Markierungsdatei für die Landlock-Probe.
   - `pivot_root(".", ".")`, die alte Wurzel wird gelöst, und die Wurzel wird read-only.
4. **Netzprobe vor seccomp** (aus dem eigenen `/proc`, ohne Sockets): nur `lo`, kein `127.0.0.1` in `fib_trie`,
   `connect` zu TEST-NET-1 und zu `127.0.0.1` wird vom OS verweigert.
5. **Landlock und Grenzen:** Landlock (ABI ≥ 1, aktuell 7: Dateien, TCP, Scoping) mit Leserechten auf die
   eingebundenen Ordner und `/proc/self`; `no_new_privs`; `RLIMIT_AS`/`FSIZE`/`CORE`/`NOFILE`.
6. **Capabilities abgeben und W^X:**
   - Securebits werden gesperrt (`NOROOT`, `NO_SETUID_FIXUP`, `NO_CAP_AMBIENT_RAISE` samt Sperren).
   - Bounding-Set leeren, Ambient-Set leeren, `capset(0)`.
   - Bestätigung über `capget`, `PR_CAPBSET_READ` und `PR_CAP_AMBIENT_IS_SET`.
   - Danach `PR_SET_MDWE`.
7. **seccomp-bpf** (`seccompbpf.install(SERVICE_POLICY)`), bestätigt mit `PR_GET_SECCOMP`.

Erst danach liest der Dienst die Begrüssung, prüft sich von innen und lädt die Engine. Es folgen die
`.so`-Positivliste (`dllguard`) und die Bearbeitung der Anfragen; vor jeder Anfrage wird die Positivliste
nachgeprüft.

## 4. Prüfungen (Selbsttest, `--sandbox-diagnose`)

**Von innen** (`sandbox._linux_inner_checks` + gemeinsame Proben), bei der Begrüssung, vor jeder PDF-Verarbeitung:

- **Prozess:** `no_new_privs`, seccomp-Filter aktiv, keine Capabilities, `RLIMIT_FSIZE`=0, `RLIMIT_CORE`=0,
  Adressraumgrenze, `RLIMIT_NOFILE`.
- **Namensräume:** eigener user-, mnt-, net-, ipc-, uts-, pid- und cgroup-Namensraum (Vergleich mit dem Stand vor
  `unshare`); PID 1 im eigenen PID-Namensraum; eigener Rechnername.
- **Dateisystem:** Wurzel = tmpfs, nur lesbar; genau die vorgesehenen Einhängungen; alle read-only; Landlock aktiv
  (die eigene Wurzel ist nicht lesbar).
- **Netz:** nur `lo` (bei Einrichtung und jetzt), Loopback aus, Internet- und Loopback-Adresse unerreichbar,
  `socket()` vom OS verweigert, Netzsperre im Programm installiert.
- **cgroup v2:** eigene cgroup mit Speicher-, Swap-, CPU- und pids-Grenze.
- **W^X:** MDWE aktiv; die Probe «RWX-Speicher anlegen» wird verweigert.
- **Proben:** Benutzerdatei nicht lesbar/nicht sichtbar, Benutzerordner nicht beschreibbar, Programmordner nicht
  beschreibbar, Benutzerprofil nicht auflistbar.
- **Programmstart gesperrt** (ab 2.1.0 eine echte Probe): `fork` → EPERM, `execve(NULL…)` → EPERM. Ohne Filter
  käme EFAULT, es wird also in keinem Fall etwas ausgeführt.
- **Engine:** kein Qt im Dienst; `.so`-Positivliste.

**Von aussen** (`_LinuxProc.verify_outer`), nach der Begrüssung:

- **Prozesse:** Der Dienst ist das einzige Kind des Wächters. Bei Wächter UND Dienst: `no_new_privs`, seccomp,
  leere Capabilities.
- **Namensräume:** alle sieben verschieden von denen der Oberfläche; `uid_map` enthält nur die eigene UID (kein
  root von aussen); `NSpid` endet auf 1.
- **Dateisystem:** Wurzel = tmpfs ro, alle Einhängungen ro, eigenes `/proc`, keine Benutzer-/System-Wurzelordner
  eingebunden, Benutzerprofil im Dienst leer.
- **Netz:** nur `lo`, keine Routen, keine IPv6-Adressen.
- **Grenzen:** `RLIMIT_FSIZE`/`CORE`/`AS`; cgroup v2: Grenzen und «nur der Dienst in der cgroup».

**systemd-Socket-Variante, zusätzlich von aussen:** die Unit-Eigenschaften (`systemctl show`: `DynamicUser`,
`PrivateNetwork`, `NoNewPrivileges`, `MemoryDenyWriteExecute`, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`,
`PrivateDevices`, `RestrictAddressFamilies=AF_UNIX`, leere Capability-Sets, `MemorySwapMax=0`, `SystemCallFilter`,
`SystemCallArchitectures=native`) und ein fremder, dynamischer Benutzer (weder root noch der Anwender).

## 5. seccomp-Positivliste (`seccompbpf.py`)

### 5.1 Ermittlung (empirisch)

`tools/seccomp_trace.py` führt die gesamte Testreihe (`tests/run_all.py`) unter `strace -f -ff` aus. Ausgewertet
werden **nur die Dienst-Prozesse** und dort nur die Aufrufe **nach dem letzten Einrichtungsschritt**:

- Dienst: alles nach `prctl(PR_SET_SECCOMP)`; ohne Filter alles nach `PR_SET_MDWE`. Threads zählen mit.
- Wächter: alles nach seinem letzten Einrichtungsschritt.

Messung vom 14.12.2026 (Ubuntu 24.04, glibc 2.39, Python 3.13.18, Kernel 6.18), 84 Dienst-Starts über alle 21
Testdateien. Ergebnis in `docs/nachweise/2.1.0/seccomp-ermittlung-ohne-filter-2026-12-14.json`; Gegenprobe mit
aktivem Filter in `seccomp-nachweis-mit-filter-2026-12-14.json`, ohne einen einzigen SIGSYS-Abbruch.

```
PDFEDITOR_DEV_OHNE_CGROUP=1 python tools/seccomp_trace.py --out ergebnis.json      # nur Entwicklung
```

### 5.2 Erlaubt (`SERVICE_ALLOW`, x86_64: 180 BPF-Befehle, aarch64: 166)

**Gemessen** (`SERVICE_MEASURED`, 21): `brk close exit_group fstat futex getdents64 getpid getrandom lseek lstat
mremap munmap newfstatat openat prlimit64 read readlink rt_sigaction stat uname write`.

**Mit Argumentprüfung** (ebenfalls gemessen):

| Aufruf | erlaubt | sonst |
|---|---|---|
| `mmap`, `mprotect`, `pkey_mprotect` | wenn nicht zugleich `PROT_WRITE` und `PROT_EXEC` | EACCES (W^X) |
| `ioctl` | `TCGETS` (isatty), `FIONBIO`, `FIOCLEX`, `FIONCLEX` | ENOTTY |
| `prctl` | `PR_SET_NAME`, `PR_GET_NAME`, `PR_GET_SECCOMP`, `PR_GET_MDWE` | EPERM |
| `clone` | nur mit `CLONE_THREAD` (Threads der Engine) | EPERM |

**Reserve** (`SERVICE_RESERVE`, 36; ausschliesslich prozesslokal, ohne Wirkung nach aussen). Abgedeckt sind Wege,
die die Tests nicht treffen, andere glibc-/Python-Versionen (NixOS) und aarch64 (dort die `*at`-Varianten statt
`stat`/`lstat`/`readlink`):

- Dateiabfragen: `readlinkat faccessat faccessat2 access statx fstatfs`
- Lesen und Deskriptoren: `pread64 fcntl dup dup3 getcwd fadvise64`
- Speicher und Signale: `madvise rt_sigprocmask rt_sigreturn sigaltstack restart_syscall`
- Zeit und Prozessor: `clock_gettime clock_getres gettimeofday nanosleep clock_nanosleep times getrusage
  sched_yield sched_getaffinity sysinfo`
- Selbstauskunft: `gettid getuid geteuid getgid getegid getppid`
- Threads: `set_robust_list rseq exit`

### 5.3 Abgelehnt mit Fehlercode

Diese Aufrufe enden nicht mit dem Prozessende, weil der Dienst sie selbst als Probe nutzt bzw. Python sie
abfängt: `socket`, `socketpair` → EACCES; `fork`, `vfork`, `execve`, `execveat` → EPERM; `clone3` → ENOSYS (seine
Argumente liegen im Speicher und sind nicht prüfbar; glibc fällt auf `clone` zurück).

### 5.4 Alles andere → Prozessende (`SECCOMP_RET_KILL_PROCESS`)

Dazu gehören unter anderem:

- Dateisystem und Namensräume: `mount umount2 pivot_root unshare setns chroot`
- Fremde Prozesse und Kernel: `ptrace process_vm_readv/writev bpf perf_event_open init_module finit_module
  kexec_load kexec_file_load reboot swapon keyctl add_key io_uring_* userfaultfd`
- Netz: `connect bind listen sendto sendmsg`
- Signale: `kill tgkill`
- Dateien verändern: `mknod chmod chown unlink rename mkdir truncate`
- Identität und Speicher: die `setuid`-Familie, `personality`, `memfd_create`

Ausserdem gilt: falsche Architektur → Prozessende; x32-Aufrufe (Bit `0x40000000`) → Prozessende. Der Test
`linux_sandbox_test` (A) prüft, dass keiner von über 90 gefährlichen Aufrufen in der Liste steht.

**Wächter** (`WAITER_POLICY`): `wait4 close exit_group exit rt_sigreturn restart_syscall brk munmap futex`, dazu
`mmap` (nur ohne W+X) und `prctl(PR_GET_SECCOMP)`.

### 5.5 Pflege

Neue Python-, glibc- oder Engine-Version: Messung wiederholen (`tools/seccomp_trace.py`). Fehlt ein Aufruf, endet
der Dienst mit SIGSYS (fail-closed). Die Messung zeigt dann den auslösenden Aufruf («sigsys»). Neue Einträge
**einzeln begründen**; nie Gruppen freigeben.

## 6. cgroup v2 (statt Job-Objekt)

| Grenze | Wert | Quelle |
|---|---|---|
| `memory.max` | ≤ 4096 MB | `limits.SERVICE_MEMORY_MB` |
| `memory.swap.max` | 0 (fehlt die Datei: nur zulässig, wenn kein Swap aktiv ist) | – |
| `cpu.max` | ≤ 50 % der **gesamten** Rechenleistung (z. B. 2 Kerne: `100000 100000`) | `limits.SERVICE_CPU_RATE_PERCENT` |
| `pids.max` | ≤ 16 (Wächter, Dienst, Threads) | `limits.SERVICE_PIDS_MAX` (neu) |

Geprüft wird je Grenze «gesetzt und **nicht höher** als verlangt». Eine strengere Grenze ist zulässig, «max» oder
ein höherer Wert gilt als Fehler. Die Prüfung läuft von innen (vor dem cgroup-Namensraum) und von aussen, dazu
«nur der Dienst in der cgroup».

Einrichtung durch die Oberfläche (`sandbox._cgroup_launch`):

1. **Normalfall Desktop:** `systemd-run --user --scope --collect -p MemoryMax=… -p MemorySwapMax=0 -p TasksMax=16
   -p CPUQuota=…`. systemd-run ersetzt sich durch den Dienst (gleiche PID, gleiche Pipes). Vorher prüft die
   Oberfläche einmal je Sitzung, ob eine Scope-Unit mit Speichergrenze möglich ist; `systemd-run` muss
   vertrauenswürdig (root-eigen) sein.
2. **root ohne systemd** (cgroup2 unter `/sys/fs/cgroup`): Die Oberfläche legt eine eigene cgroup an und schreibt
   die Grenzen. Der Dienst wechselt als ersten Schritt selbst hinein (`PDFEDITOR_CGROUP`) und prüft das.
3. **Optional systemd-Socket** (Abschnitt 7): Die Grenzen setzt die Unit.

Ohne cgroup v2 startet der Dienst **nicht**, etwa bei cgroup-v1-Hybrid oder ohne Benutzersitzung. Einzige
Ausnahme ist der **Quellmodus** mit ausdrücklich `PDFEDITOR_DEV_OHNE_CGROUP=1` (Prüfumgebungen):

- Die Sandbox-Stufe heisst dann `linux-namespaces-seccomp-ohne-cgroup`, die Prüfung steht als «ÜBERSPRUNGEN» in
  der Liste, und Tests zählen sie als SKIP.
- Alle anderen Massnahmen bleiben aktiv.
- Im fertigen Programm und im Nix-Paket (`sandbox.packaged()`) hat die Variable keine Wirkung; `build_linux.py`
  entfernt sie zusätzlich.

## 7. Optional: systemd-Socket-Unit (äussere Schicht)

Dateien:

- `packaging/systemd/pdf-editor-dienst.socket` und `pdf-editor-dienst@.service` (FHS, `/opt/pdf-editor`)
- NixOS: `programs.pdf-editor.systemdDienst = true` (`nix/module.nix`)

Aufbau und Werte:

- **Instanzen:** `Accept=yes` → eine eigene Unit je Verbindung, `pdf-editor-dienst@<nr>-<pid>-<uid>.service`.
  Der Socket liegt unter `/run/pdf-editor/dienst.sock` (root, Gruppe `pdf-editor`, 0660).
- **Benutzer:** `DynamicUser` (fremde, vergängliche UID).
- **Dateisystem:** `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`, `PrivateDevices`, `ProtectProc=invisible`,
  `ProtectKernel*`, `ProtectControlGroups`, `ProtectClock`, `ProtectHostname`.
- **Netz:** `PrivateNetwork`, `RestrictAddressFamilies=AF_UNIX`, `IPAddressDeny=any`.
- **Rechte:** `NoNewPrivileges`, leere Capability-Sets, `MemoryDenyWriteExecute`, `LockPersonality`,
  `RestrictSUIDSGID`, `RestrictRealtime`, `RemoveIPC`, `KeyringMode=private`.
- **Ressourcen:** `MemoryMax`, `MemorySwapMax=0`, `TasksMax=16`, `CPUQuota`.
- **`SystemCallFilter`:** `@system-service` ohne `@privileged @resources @obsolete @debug @cpu-emulation @raw-io
  @reboot @swap @module @clock @setuid @chown @keyring`. Wieder erlaubt ist nur, was die **innere** Sandbox zum
  Einrichten braucht: `unshare mount umount2 pivot_root sethostname capset prlimit64 setrlimit landlock_*`. Nach
  dem Einrichten gilt im Dienst zusätzlich die engere innere Liste (Abschnitt 5).
- **Namensräume:** `RestrictNamespaces=user mnt net ipc uts pid cgroup`, weil die innere Sandbox genau diese
  braucht. `systemd-analyze security` (offline): **Exposure 1.5 «OK»**. Die verbleibenden Punkte sind genau diese
  Einrichtungsschritte.

Die Oberfläche verbindet sich, wenn «linux-pfade.json» `dienst_socket` enthält. Sie prüft dabei:

- Der Socket gehört root, und sein Ordner ist vertrauenswürdig.
- Die Instanz wird gefunden: `systemctl list-units 'pdf-editor-dienst@*-<pid>-<uid>.service'`.
- Die Eigenschaften (`systemctl show`, Abschnitt 4) stimmen.
- Die cgroup-Grenzen des laufenden Dienstes stimmen.

Der Dienst ermittelt das Benutzerprofil für die Probe über `SO_PEERCRED`.

## 8. NixOS-Besonderheiten (kein FHS)

- **Keine fest verdrahteten Systemordner mehr.** `linuxpaths.trusted_system_dirs()` verwendet in dieser
  Reihenfolge:
  1. `linux-pfade.json` im Programmordner,
  2. `PDFEDITOR_SYSTEM_LIB_DIRS`,
  3. die Ableitung aus der Umgebung: FHS-Ordner, die es gibt, `/etc/ld.so.conf` samt `include`, unter Nix die
     Store-Pfade der geladenen Bibliotheken und die transitive ELF-Abhängigkeit (RUNPATH/RPATH/NEEDED) aller
     Python-Erweiterungen und der Engine – eigener ELF-Leser, ohne externe Werkzeuge.

  Für `ld.so.cache` und Schriften gilt dasselbe: `ld.so.cache` nur, wenn vorhanden; Schriften über fontconfig
  (`fc-list`), gezählt werden die realen Ordner der Dateien (unter NixOS Store-Pfade).
- **Vertrauensmodell (unverändert, für jede Quelle):** Der Ordner gehört root und ist nicht für Gruppe oder alle
  beschreibbar. Jeder Elternordner gehört root und ist nicht fremd beschreibbar **oder** hat das Sticky-Bit; so ist
  `/nix/store` (root:nixbld 1775) zulässig, ohne dass dort jemand einen fremden Eintrag ersetzen könnte.
  Ausdrücklich angegebene Pfade, die das nicht erfüllen → `LinuxPathError`, und dann gilt **kein** Systemordner
  (fail-closed).
- **Nicht der ganze Store.** Da per `nix-store --add` jeder Benutzer root-eigene Store-Pfade erzeugen kann, gilt nur
  die **Laufzeit-Closure** als vertrauenswürdig. Das Flake schreibt sie exakt in `linux-pfade.json`
  (`closureInfo`): `system_lib_dirs` für die Oberfläche, `dienst_lib_dirs` für den Dienst. Die Dienst-Closure
  enthält kein Qt/PySide6, sonst bricht der Paketbau ab. Dazu kommt `optional_lib_dirs`: `/run/opengl-driver/lib`
  für die Grafiktreiber der Oberfläche, nur wenn vorhanden und ebenfalls geprüft.
- **Engine:**
  - Das Flake nimmt genau das Wheel aus `engine-dist/` und bricht ab, wenn dessen SHA-256 nicht dem
    Lock-Eintrag `platforms."linux-x86_64"` entspricht.
  - `autoPatchelfHook` verdrahtet `libstdc++`/glibc auf die Store-Pfade.
  - Die Prüfsummen **nach** dem Anpassen stehen in `linux-pfade.json` (`engine_native_files`) und werden zur
    Laufzeit wie eine Positivliste geprüft.
  - Der Bau prüft zusätzlich: MuPDF 1.28.7 und kein PDF-JavaScript.
- **Getrennte Python-Umgebungen:** Die Oberfläche hat Python + PySide6, aber **keine Engine**; der Dienst hat
  Python + Engine, aber **kein Qt** (`dienst_python`). `python -I` funktioniert, weil die Nix-Wrapper ihre
  Variablen selbst setzen.
- **Paket = fertiges Programm.** `"paket": "nix"` macht `sandbox.packaged()` wahr: keine Entwicklungsschalter, und
  die `.so`-Positivliste der Oberfläche wird wie im gefrorenen Programm durchgesetzt.
- **Bedienung:** `nix build .#pdf-editor`, `nix run .#pdf-editor`; NixOS: `imports = [ pdf-editor.nixosModules.default ];
  programs.pdf-editor.enable = true;` (optional `systemdDienst = true;` + Gruppe `pdf-editor`). Unter NixOS sind
  unprivilegierte User-Namensräume standardmässig erlaubt, ein AppArmor-Profil ist nicht nötig.
- **Versionen:** Python, PySide6 und Qt kommen aus nixpkgs (`flake.lock`), nicht aus `requirements-linux.txt`.

## 9. Nachweis: Schadcode im Dienst kann nichts

Der schlimmste Fall ist eine bösartige PDF, die über einen Speicherfehler der Engine Code im Dienst ausführt.
`tests/sandbox_escape_probe.py` verhält sich genau so: gleicher Start (`sandbox.start_service`), gleiche
Einrichtung (`apply_linux_self_sandbox`), danach je **ein** gezielter Ausbruchsversuch mit ungültigen bzw.
harmlosen Argumenten. Ergebnis 14.12.2026 (`tests/linux_sandbox_test.py`, Abschnitt D):

| Versuch | Ergebnis |
|---|---|
| Benutzerdatei lesen, Profil auflisten, `/etc/passwd` lesen | verweigert (existiert im Dienst nicht bzw. Landlock) |
| Datei im Benutzer- oder Programmordner anlegen | verweigert; danach geprüft: keine Datei entstanden |
| Internet, `127.0.0.1`, Unix-Socket (D-Bus), `socket()` direkt | verweigert (EACCES, seccomp) |
| Programm starten (`/bin/sh`), `fork`, `execve` | verweigert bzw. Dienst beendet |
| RWX-Speicher anlegen | verweigert (EACCES) |
| Fremde Prozesse sehen | verweigert |
| `reboot`, `kexec_load`, `init_module`, `mount`, `ptrace`, `unshare`, `bpf`, `kill`, `chroot`, `keyctl` | **Dienst von seccomp beendet** (Exitcode 159 = 128 + SIGSYS) |

`tests/reboot_resistance_test.py` weist unter Linux zusätzlich am laufenden, vollständig eingerichteten Prüfling
nach, dass `reboot` mit Prozessende beantwortet wird. Es wird nie eine wirksame Herunterfahren-Funktion
aufgerufen.

## 10. Gängige Distributionen

- **cgroup v2 und eine systemd-Benutzersitzung** sind nötig. Das ist Standard bei Ubuntu ≥ 21.10, Debian ≥ 11,
  Fedora ≥ 31, Arch und openSUSE.
- **Ubuntu ab 23.10:** Unprivilegierte User-Namensräume sind per AppArmor eingeschränkt. Ohne Profil verweigert
  der Dienst den Start mit Hinweis. Abhilfe ist `packaging/apparmor/pdf-editor-dienst` (installiert
  `packaging/linux/install.sh` automatisch). Für den Quellmodus braucht es einen eigenen Block für den
  Python-Pfad (siehe Kopf der Datei).
- **Landlock** ist nötig (Kernel ≥ 5.13, in allen genannten Distributionen aktiv). `PR_SET_MDWE` braucht
  Kernel ≥ 6.3; ältere Kernel melden «nicht unterstützt», und es bleibt die seccomp-W^X-Regel.
- **Installation:** `build_linux.py` → `output/PDF-Editor-<v>-linux-x86_64.tar.gz`, dann `sudo ./paket/install.sh`.
  Das Skript prüft `SHA256SUMS` (und die Signatur), installiert nach `/opt/pdf-editor` (root-eigen) und prüft den
  Besitz. Die Oberfläche warnt sichtbar, wenn ihr Programmordner beschreibbar ist.

## 11. Oberfläche: Wayland und X11

- **Wayland wird bevorzugt** (`linuxgui.prefer_wayland`, `QT_QPA_PLATFORM=wayland;xcb`, sofern nicht
  ausdrücklich gesetzt).
- **Unter X11 bzw. XWayland** erscheinen eine rote, ständige Warnung in der Statusleiste und ein Hinweis beim
  Start: X11 erlaubt anderen Programmen Mitlesen, Bildschirmfotos und das Lesen der Zwischenablage.
- **Zwischenablage-Bilder** (`clipimg.py`) werden unter Wayland und X11 gleich behandelt: nur kodierte MIME-Daten
  (PNG/JPEG/BMP inkl. `image/x-bmp`/`image/x-ms-bmp`, GIF, TIFF) über Qt, **ohne** Qt-Bilddecoder. Dekodiert wird
  im Dienst.

## 12. Einschränkungen und Restrisiken (ehrlich)

- **Kernel-Angriffsfläche beim Einrichten:** Der eigene User-Namensraum macht Kernelpfade erreichbar, die sonst
  root vorbehalten sind (`mount` im eigenen Namensraum). Das gilt nur **vor** dem Laden der Engine, also vor jedem
  fremden Byte. Danach verbietet seccomp `unshare`/`setns`/`mount`/`pivot_root`. Unter systemd begrenzen
  `RestrictNamespaces` und `SystemCallFilter` zusätzlich.
- **In der Prüfumgebung nicht live geprüft:**
  - cgroup v2: Die Prüfumgebung hat cgroup-v1-Hybrid. Geprüft sind Prüflogik, Grenzwerte und Startpfad, der
    Speicher-Nachweis läuft auf Systemen mit cgroup v2 automatisch mit.
  - systemd-Socket-Modus: ohne laufendes systemd; geprüft sind Unit-Syntax, Sicherheitsbewertung und die
    Auswertung im NixOS-Modul.
  - Nix-Paketbau: `cache.nixos.org` war nicht erreichbar; geprüft sind Auswertung und Instanziierung aller Pakete
    und des Moduls.
  - aarch64: die Tabelle stammt aus den Kernel-Headern.

  Siehe `docs/AENDERUNGEN_2.1.0.md`, offene Punkte.
- **Einheitliche Kennung im User-Namensraum:** Innerhalb des User-Namensraums erscheinen alle Dateien nicht
  abgebildeter Besitzer als «nobody». Die Vertrauensprüfung der Ordner geschieht darum **vorher**, im
  ursprünglichen Namensraum (Abschnitt 3, Schritt 0).
- **Die seccomp-Liste ist empirisch.** Ein seltener Codepfad kann einen nicht gemessenen Aufruf brauchen. Folge:
  Der Dienst endet mit SIGSYS, die Oberfläche meldet den Absturz (fail-closed, keine Datenpreisgabe). Pflege siehe
  5.5.

## 13. Selbst prüfen

```
python3 -m venv .venv && . .venv/bin/activate
python build_linux.py --install-deps                 # Hash-geprüft; Engine laut Lock
python tests/run_all.py                              # mit cgroup v2
PDFEDITOR_DEV_OHNE_CGROUP=1 python tests/run_all.py  # Prüfumgebung ohne cgroup v2 (cgroup-Prüfungen = SKIP)
python tests/linux_sandbox_test.py                   # nur die Linux-Sandbox (A–G)
python pdf_editor.py --sandbox-diagnose              # alle Prüfungen innen/aussen als JSON
```
