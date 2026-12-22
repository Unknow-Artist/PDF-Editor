# PDF Editor 2.1.0 – Linux und NixOS, gehärtete Dienst-Sandbox (14.12.2026)

2.1.0 portiert den PDF Editor auf Linux und NixOS und härtet dabei den PDF-Dienst unter Linux **stärker**, als es
der Windows-AppContainer erlaubt: seccomp-Positivliste, leere Dateisicht per `pivot_root`, sieben Namensräume,
cgroup v2, keine Capabilities, W^X. Der Aufbau und die Gegenüberstellung zu Windows stehen in
`docs/SECURITY_LINUX_NIXOS_SANDBOX.md`.

**Windows:** Keine Windows-Schutzmassnahme wurde abgeschwächt. `build.bat`, `installer/setup.iss` und
`requirements*.txt` (Windows) sind unverändert. Abschnitt 8 zählt jede Änderung an gemeinsam genutzten Dateien
einzeln auf. **Nachtrag nach dem Windows-Test (Abschnitt 10):** Der Test auf der VM `vpc-pdfTest-01` hat vier
Fehler gefunden. Drei davon steckten schon in 2.0.2 und betreffen auch Windows. Alle vier sind behoben. Die
Windows-Engine muss mit der Korrektur PDFED-002 neu gebaut werden; `build.bat` erkennt das und baut sie
automatisch neu.

Versionen: PyMuPDF 1.28.2, MuPDF 1.28.7 (gehärtet, ohne PDF-JavaScript), HarfBuzz 13.1.1, FreeType 2.15.0,
Qt/PySide6 6.11.3 (Linux-Wheels; NixOS: nixpkgs). Prüfumgebung: Ubuntu 24.04.5, Kernel 6.18 (Landlock-ABI 7),
glibc 2.39, Python 3.13.18, gcc 13.3, als root, cgroup-v1-Hybrid (Einschränkungen siehe Abschnitt 9).

Nachweise: `docs/nachweise/2.1.0/`.

---

## Schritt 1 – «Läuft aus dem Quellcode» auf normalem Linux (A)

| Datei | Änderung | Warum |
|---|---|---|
| `tools/build_pymupdf.py` | Linux-Zweig vervollständigt: **Lock je Plattform**. Der Windows-Stand bleibt auf oberster Ebene, Linux steht unter `platforms."linux-x86_64"`. Neu im Linux-Eintrag: `toolchain` (cc/c++/make/ld/nm/glibc/Distribution/Kernel; fehlt ein Pflichtwerkzeug → Abbruch) und `native_files` (SHA-256 jeder `.so` im Wheel = **.so-Positivliste der Engine**). | Ein Lock für beide Plattformen, ohne dass Windows etwas merkt. |
| `tools/build_pymupdf.py` | **Fehlerbehebung (vorbestehend):** `build_wheel` löschte ganz `engine-dist/`, unter Linux also auch das Windows-Wheel; danach hätte ein Windows-Bau «zwei Wheels gefunden» gemeldet. Jetzt wird für jede Plattform in einen Unterordner gebaut, und nur das Wheel **derselben** Plattform wird ersetzt. `--reuse-wheel` filtert nach Plattform, und Windows übernimmt beim Schreiben den Linux-Eintrag. | Beide Wheels können nebeneinander liegen; der Windows-Bau bleibt baubar (gegen eine Kopie des Locks geprüft). |
| `engine-dist/` | Neu: `pymupdf-1.28.2-cp313-abi3-linux_x86_64.whl`, SHA-256 `1a67ecc6…4062c`. | Gebaut am 14.12.2026 mit `tools/build_pymupdf.py`, alle Commits und Korrekturen geprüft. |
| `engine-build.lock.json` | `platforms."linux-x86_64"` mit Wheel, Toolchain, `native_files`, `check`. | Wheel-Prüfung: MuPDF 1.28.7, `js_supported_after_enable: 0` (**kein eingebautes JavaScript, auch unter Linux**), andere Dokumentarten abgelehnt, PDFED-001 wirksam. Die Gelinkt-Prüfung über Symbole (`nm`) bestätigt: MuJS, zint und zxing nicht gelinkt. |
| `enginelock.py` (neu) | `select()`: Unter Windows bleibt das Objekt unverändert; unter Linux liefert es den Plattformeintrag. Eingebaut in `build.py`, `cve_check.py`, `update_check.py` und `tests/harfbuzz_test.py`. | Alle Leser sehen den Lock der eigenen Plattform. |
| `requirements-linux.txt`, `requirements-build-linux.txt` (neu) | Gleiche Versionen wie unter Windows, aber Linux-Wheels mit SHA-256 (mit der PyPI-JSON-Schnittstelle abgeglichen). | `--require-hashes` auch unter Linux. |

Ergebnis: Der Stand vor dem Umbau der Sandbox (alte Entwicklungs-Sandbox) lief mit Engine und Linux-Paketen in allen
Tests grün – Ausgangspunkt für Schritt 2.

## Schritt 2 – Dienst-Sandbox gehärtet (B)

Alles fail-closed, jede Massnahme innen **und** aussen geprüft (Liste: Sicherheitsdokument, Abschnitt 4).

| Massnahme | Umsetzung (`sandbox.py`, `seccompbpf.py`) |
|---|---|
| Namensräume | `unshare(USER\|NS\|NET\|IPC\|UTS\|PID\|CGROUP)`; nur die eigene UID/GID abgebildet, `setgroups deny`, Rechnername `pdf-dienst`. Danach `fork`: Wächterprozess (wartet nur) + Dienst als PID 1. |
| pivot_root | Zwischenwurzel (tmpfs), neue Wurzel (tmpfs), read-only-Binds nur von Programm, Python (`sys.path`), Engine, vertrauenswürdigen Systemordnern, Schriftordnern, `ld.so.cache` (falls vorhanden) und `/dev/null|zero|urandom`; eigenes `/proc`; Wurzel read-only. Verbotene Wurzelordner und das Benutzerprofil führen zum Abbruch. |
| Netz | Leerer Netz-Namensraum (nur `lo`, aus), Probe vor seccomp über das eigene `/proc` (ohne Sockets), danach seccomp: `socket()` → EACCES. |
| cgroup v2 | `systemd-run --user --scope` (Desktop) bzw. eigene cgroup (root ohne systemd); `memory.max`, `memory.swap.max=0`, `cpu.max` (50 % aller Kerne), `pids.max` (neu: `limits.SERVICE_PIDS_MAX = 16`). Prüfung «nicht höher als verlangt». |
| Capabilities | Securebits gesperrt, Bounding/Ambient leer, `capset(0)`; bestätigt über `capget`/`PR_CAPBSET_READ` (nicht über `/proc` – siehe Fehler B3). |
| W^X | `PR_SET_MDWE(REFUSE_EXEC_GAIN)` + seccomp: `mmap`/`mprotect` mit W+X → EACCES. |
| seccomp-bpf | Eigener BPF-Assembler ohne libseccomp: Architekturprüfung, x32-Sperre, Positivliste (gemessen + begründete Reserve), Argumentprüfung für `clone`/`mmap`/`mprotect`/`ioctl`/`prctl`, Fehlercodes für Proben, sonst `KILL_PROCESS`. Der Wächter hat einen eigenen Filter mit 9 Aufrufen. |
| Grenzen | `RLIMIT_AS` (6144 MB), `FSIZE=0`, `CORE=0`, neu `NOFILE` (`limits.SERVICE_NOFILE = 256`); der Wächter hat dieselben Grenzen. |

**Ermittlung der seccomp-Liste:** `tools/seccomp_trace.py` (neu) misst die ganze Testreihe unter `strace -f`. Dabei
wurden 84 Dienst-Starts ausgewertet, und nach dem letzten Einrichtungsschritt kamen nur 27 Aufrufe vor. Die
Gegenprobe mit aktivem Filter: 85 Starts, **0 × SIGSYS**, alle Aufrufe in der Richtlinie. Unter `strace` fällt
allein `harfbuzz_test` aus, weil dessen `gdb`-Messung nicht unter einem zweiten Tracer läuft; ausserhalb von
`strace` besteht er.

Bei der Härtung gefundene und behobene Fehler:

| # | Befund | Korrektur |
|---|---|---|
| B1 | **Vorbestehend:** Die Linux-Probe «Programmstart gesperrt» bestand aus dem falschen Grund. `Popen(stdin=DEVNULL)` scheiterte schon beim Öffnen von `/dev/null` zum Schreiben (Landlock), es wurde nie ein Prozessstart versucht. | Echte Probe: `fork()` muss EPERM liefern, `execve(NULL,…)` als direkter Systemaufruf ebenfalls EPERM. Ohne Filter käme EFAULT, es wird also nie etwas ausgeführt. Windows-Probe unverändert. |
| B2 | Netzsperre im Programm (`security.verify_network_block`): Der Selbsttest braucht einen Socket, seccomp verweigert aber schon dessen Anlegen. | Nur unter Linux: Wird das Anlegen vom OS verweigert, gilt das als gesperrt, **wenn** beide Programmebenen nachweislich installiert sind (ersetzte Funktionen + Audit-Hook); sonst Fehler. Windows unverändert. |
| B3 | Wettlaufsituation: Der Wächter hätte nach `pivot_root` des Dienstes ein fremdes `/proc` gesehen. | Prüfungen im Wächter ohne `/proc` (`capget`, `PR_CAPBSET_READ`). |
| B4 | Im eigenen PID-Namensraum zeigt `NSpid` nur eine Ebene. | Innen: PID 1 und neue PID-Namensraum-Kennung; aussen: `NSpid` endet auf 1. |
| B5 | `hardening_test` las die Grenzen am Wächter. | Prüfung am eigentlichen Dienst (`service_pid()`); zusätzlich hat der Wächter dieselben Grenzen. |
| B6 | Quelltextprüfung «keine dynamische Codeausführung» schlug zu Recht bei `__import__(…)` an. | Normaler Import; die neuen Module sind in die Prüfung aufgenommen. |
| B7 | Unter systemd (`ProcSubset=pid`, `RestrictAddressFamilies=AF_UNIX`) wären `cap_last_cap` und die Netzprobe gescheitert. | `cap_last` per `PR_CAPBSET_READ`; Netzprobe über `/proc/self/net`, EAFNOSUPPORT gilt als «vom OS verweigert». |

## Schritt 3 – NixOS-Pfade (C) und Flake (D)

| Datei | Änderung |
|---|---|
| `linuxpaths.py` (neu) | Vertrauenswürdige Systembibliotheksordner, in dieser Reihenfolge: `linux-pfade.json` → `PDFEDITOR_SYSTEM_LIB_DIRS` → Ableitung (FHS-Ordner, `/etc/ld.so.conf` mit `include`, unter Nix Store-Pfade der geladenen Bibliotheken + transitive ELF-RUNPATH/NEEDED-Closure; eigener ELF-Leser). Vertrauensmodell unverändert (root-eigen, nicht gruppen-/weltbeschreibbar), dazu Elternordner root-eigen und nicht fremd beschreibbar oder Sticky-Bit (`/nix/store`). Ausdrückliche Angaben mit Fehler → `LinuxPathError` → kein Systemordner (fail-closed). Schriftordner: Konfiguration → `PDFEDITOR_FONT_DIRS` → fontconfig (`fc-list`, reale Ordner) → FHS. Ergebnis gemerkt, im Dienst **vor** der Sandbox ermittelt. |
| `dllguard.py` | `LINUX_SYSTEM_DIRS` nur noch FHS-Kandidaten; massgeblich ist `linux_system_dirs()`. Neu: `pinned` – Engine-`.so` auch im Quellmodus gegen die SHA-256 aus dem Lock geprüft (Nix: Prüfsummen nach `autoPatchelf` aus `linux-pfade.json`). Ungültige Konfiguration → jede Bibliothek abgelehnt. |
| `fonts.py`, `textengine.py` | Unter Linux Schriftordner aus `linuxpaths` statt fest verdrahteter FHS-Ordner. Unter Windows nur noch die Windows-Ordner (die drei `/usr/share/fonts/…`-Einträge waren unter Windows ohnehin wirkungslos). |
| `flake.nix`, `nix/module.nix`, `nix/linux-pfade.py` (neu) | `pymupdf-gehaertet` (Wheel aus `engine-dist/`, SHA-256 gegen den Lock, sonst Abbruch; `autoPatchelfHook`; Installationsprüfung: MuPDF 1.28.7, kein JavaScript). `pdf-editor` und `pdf-editor-systemd` (`buildPythonApplication`): getrennte Python-Umgebungen (Oberfläche ohne Engine, Dienst ohne Qt), `linux-pfade.json` mit exakter Closure (`closureInfo`) je Rolle, `qtwayland` über `wrapQtAppsHook`. NixOS-Modul `programs.pdf-editor` mit optionaler socket-aktivierter Dienst-Unit. |
| `sandbox.py` | `packaged()`: Ein Nix-Paket gilt wie das gefrorene Programm (keine Entwicklungsschalter, Positivliste der Oberfläche wird durchgesetzt). `service_command()` nutzt `dienst_python` aus `linux-pfade.json`. |

## Schritt 4 – Build, systemd, AppArmor (D) und Oberfläche (E)

| Datei | Änderung |
|---|---|
| `build_linux.py` (neu) | Linux-Build neben `build.py`, nutzt dessen Funktionen weiter: Engine-Prüfung, CVE-/Update-Prüfung, PyInstaller onedir, `.so`-Positivliste je Anwendung, Sicherheits-Selbsttest des fertigen Programms in der **vollen** Sandbox (ohne cgroup v2 Abbruch, kein Schalter). Dazu Paket `.tar.gz` mit `SHA256SUMS` über jede Datei und Signatur `ssh-keygen -Y sign` (`PDFEDITOR_SIGN_SSH_KEY`, Prüfung gegen `PDFEDITOR_SIGN_ALLOWED`; Release ohne Signatur → Abbruch). |
| `packaging/linux/install.sh` (neu) | Installation als root nach `/opt/pdf-editor`: prüft vorher `SHA256SUMS` und die Signatur, setzt root-eigene Rechte 0755/0644 und prüft sie danach (sinngemäss «Program Files»). Optional AppArmor-Profil und systemd-Units. |
| `packaging/systemd/pdf-editor-dienst.socket`, `pdf-editor-dienst@.service` (neu) | Socket-Aktivierung (`Accept=yes`), `DynamicUser`, `ProtectSystem=strict`, `PrivateNetwork`, `RestrictAddressFamilies=AF_UNIX`, `MemoryDenyWriteExecute`, `NoNewPrivileges`, `PrivateTmp`, leere Capabilities und `SystemCallFilter` passend zur Einrichtung der inneren Sandbox. `systemd-analyze verify`: ohne Meldung; `systemd-analyze security`: **1.5 OK**. |
| `sandbox.py` | `_LinuxSocketProc`: Verbindung zum systemd-Socket (root-eigen) mit Prüfung von aussen (Unit-Eigenschaften über `systemctl show`, dynamischer Benutzer, seccomp/Capabilities, cgroup). Dienst: Benutzerprofil über `SO_PEERCRED`. |
| `packaging/apparmor/pdf-editor-dienst` (neu) | Ubuntu ab 23.10: erlaubt dem Dienst einen User-Namensraum (sonst startet er nicht – mit Hinweis). |
| `linuxgui.py` (neu), `pdf_editor.py` | Wayland wird bevorzugt (`QT_QPA_PLATFORM=wayland;xcb`, wenn nicht gesetzt). Unter X11/XWayland gibt es eine rote, ständige Warnung + Hinweis beim Start. Fertiges Programm/Paket: Warnung, wenn der Programmordner nicht root-eigen oder beschreibbar ist. Die Positivliste der Oberfläche wird auch im Nix-Paket durchgesetzt. |
| `clipimg.py` | Linux (Wayland und X11): nur kodierte MIME-Daten über Qt, ohne Qt-Decoder; zusätzlich `image/x-bmp`/`image/x-ms-bmp`. |
| `pdf_editor.py` | `APP_VERSION = "2.1.0"`. |

## Tests (F)

| Test | Inhalt |
|---|---|
| `tests/linux_sandbox_test.py` (neu, 104 Prüfungen) | **A** seccomp-Programm (beide Architekturen, keiner von 92 gefährlichen Aufrufen erlaubt) · **B** seccomp aktiv: 12 verbotene Aufrufe → SIGSYS, `socket`/`fork`/W+X → Fehlercode, Threads erlaubt · **C** echter Dienst: alle Namensräume innen+aussen, PID-Namensraum enthält nur den Dienst, Wurzel nur mit Eingebundenem, `/etc/passwd`, `/root`, `/tmp` … nicht vorhanden, alles ro, kein Netz · **D** Nachweis «Schadcode im Dienst» (24 Ausbruchsversuche) · **E** cgroup-Prüflogik gegen nachgebautes cgroupfs (auch «höher als verlangt» → FAIL); echte Grenzen und OOM-Kill, wenn cgroup v2 vorhanden ist · **F** dllguard: Nix-Store-Pfad akzeptiert, Store-Bibliothek ausserhalb der Closure abgelehnt, nachgebauter Store (Sticky, root), für alle beschreibbare oder benutzereigene Bibliothek abgelehnt, Benutzerordner abgelehnt, ungültige `PDFEDITOR_SYSTEM_LIB_DIRS`/`linux-pfade.json` → fail-closed · **G** Wayland/X11 |
| `tests/sandbox_escape_probe.py` (neu) | Prüfling «bösartige PDF mit Codeausführung» für D. |
| `tests/reboot_resistance_test.py` | Linux: `reboot`/`kexec` nicht in der Liste, Prozessstart gesperrt, **am eingerichteten Prüfling: `reboot` → Prozessende durch seccomp**. Windows-Teil unverändert. |
| angepasst (nie abgeschwächt) | `function_test`, `review_test` (Stufe = `sandbox.expected_level()`), `hardening_test` (Grenzen am Dienst statt am Wächter; neue Module in der Quelltextprüfung), `qt_test` (Stufe im fertigen Programm), `fake_service`. |

**Gesamtlauf Linux (14.12.2026):** `tests/run_all.py` mit 21 Testdateien, **837/837 bestanden, 6 übersprungen**: 5 nur
unter Windows, 1 cgroup am echten Dienst, weil die Prüfumgebung kein cgroup v2 hat
(`docs/nachweise/2.1.0/tests-linux-2026-12-14.log`).

**Fertiges Programm (PyInstaller, Linux):** gebaut mit `build_linux.py`. Oberflächen-Prüfungen und `.so`-Positivliste
(149 bzw. 11 Bibliotheken) bestanden; der Selbsttest bricht korrekt ab, nur weil cgroup v2 fehlt. Zur Kontrolle
der übrigen Sandbox im gefrorenen Programm wurde einmalig **lokal** (nicht im Quelltext) der cgroup-Schalter
zugelassen: Der Dienst startete, **37 innere + 27 äussere Prüfungen bestanden**, und die seccomp-Liste passt zum
PyInstaller-Startprogramm (`docs/nachweise/2.1.0/sandbox-diagnose-pyinstaller-linux-2026-12-14.json`).

## Dokumentation (G)

`docs/SECURITY_LINUX_NIXOS_SANDBOX.md` (neu), dieses Dokument, `CHANGELOG.md`, `README.md` (Abschnitte Linux/NixOS),
Kopfdokumentation von `sandbox.py`, `seccompbpf.py`, `linuxpaths.py` und `dllguard.py`.

## 8. Windows: gemeinsam genutzte Dateien – warum sich nichts ändert

| Datei | Änderung | Windows |
|---|---|---|
| `sandbox.py` | neuer Linux-Code; `start_service` mit Socket-Zweig nur unter Linux; `service_command` mit Linux-Zweig | `_WinProc`, Mitigationen, Token-/Job-Prüfungen, `_probe_*`-Windows-Zweige **unverändert** |
| `security.py` | «Socket vom OS verweigert» | nur `sys.platform != "win32"` |
| `client.py` | erwartete Stufe über `sandbox.expected_level()`, JavaScript-Freigabe über `packaged()` | liefert `windows-appcontainer`, `packaged() == frozen()` |
| `service.py` | Stufe über `expected_level()` | `windows-appcontainer` |
| `protocol.py` | zwei neue Stufen im Enum | Windows-Stufe unverändert gültig |
| `pdf_editor.py` | `linuxgui` (unter Windows ohne Wirkung), Positivliste «frozen oder packaged» | `packaged() == frozen()` |
| `dllguard.py` | Linux-Systemordner, `pinned` | Windows-Zweig unverändert, `pinned` leer |
| `build.py` | Lock über `enginelock`, erwartete Linux-Stufe | `select()` gibt unter Windows das unveränderte Objekt zurück |
| `cve_check.py`, `update_check.py` | Lock über `enginelock` | wie `build.py` |
| `fonts.py`, `textengine.py` | Linux-Schriftordner aus der Umgebung | Windows-Ordner wie bisher (FHS-Einträge entfernt, waren unter Windows wirkungslos) |
| `limits.py` | `SERVICE_PIDS_MAX`, `SERVICE_NOFILE`, zusätzliche Widerspruchsprüfungen | Werte widerspruchsfrei, Job-Grenzen unverändert |
| `tools/build_pymupdf.py` | Wheel je Plattform, Lock-Zusammenführung | Windows-Lock wie bisher auf oberster Ebene; Unterschied: Das Linux-Wheel und der Linux-Eintrag bleiben erhalten (vorher hätte ein vorhandenes Linux-Wheel den Windows-Bau abbrechen lassen) |

Ein Windows-Build konnte in dieser Prüfumgebung nicht ausgeführt werden. Vor einer Freigabe gilt darum der
bestehende Windows-Testplan (`SECURITY_TESTPLAN_WINDOWS.md`) unverändert.

## 9. Offene Punkte (ehrlich)

| # | Punkt |
|---|---|
| L1 | **cgroup v2 live:** Die Prüfumgebung hatte cgroup-v1-Hybrid. Prüflogik, Grenzwerte und Startpfade sind getestet; der Lauf auf einem System mit cgroup v2 (Ubuntu ≥ 22.04, Fedora, NixOS) steht aus. Dort führt `linux_sandbox_test` automatisch auch den echten OOM-Nachweis aus. |
| L2 | **Nix-Paketbau:** `cache.nixos.org` war nicht erreichbar. Flake, alle Pakete und das NixOS-Modul sind **ausgewertet und instanziiert** (`docs/nachweise/2.1.0/nix-auswertung-2026-12-14.txt`), aber nicht gebaut. Erster Bau auf NixOS: `nix build .#pdf-editor`, danach `pdf-editor --sandbox-diagnose`. |
| L3 | **systemd-Socket-Modus:** Units syntaktisch geprüft und bewertet (1.5 OK); Ende-zu-Ende ohne laufendes systemd nicht ausgeführt. |
| L4 | **Ubuntu ≥ 23.10 mit AppArmor-Einschränkung:** Profil erstellt, mangels `apparmor_parser` nicht geladen. |
| L5 | **aarch64:** Syscall-Tabelle aus den Kernel-Headern, übersetzbar; nicht auf Hardware getestet. Kein aarch64-Engine-Wheel gebaut. |
| L6 | **AppImage** nicht umgesetzt; Linux-Weg ist PyInstaller onedir + `.tar.gz` + `install.sh`. |
| L7 | **Tests als normaler Benutzer:** Die Prüfumgebung lief als root (Besitz-Tests deshalb mit echtem `chown`). Ein Lauf als Standardbenutzer prüft zusätzlich die «nobody»-Sicht im User-Namensraum. |
| L8 | Online-CVE-Prüfung (api.osv.dev) war nicht erreichbar → Build-Bericht «UNVOLLSTÄNDIG» (wie bisher kein Release). |

## 10. Windows-Test auf der VM `vpc-pdfTest-01` (14.12.2026)

Ablauf wie beim Benutzer: Archiv entpackt, `build.bat`, Setup (Update 2.0.2 → 2.1.0), danach jede Funktion von
Hand in der installierten Oberfläche bedient. Testdateien in `Documents\PDFTests`; Originale nie überschrieben.

### Gefundene Fehler (alle behoben)

| # | Befund | Seit | Ursache | Behebung | Test |
|---|---|---|---|---|---|
| W1 | `build.bat` hielt die vorhandene Engine für «fehlt» und baute sie unnötig neu | 2.1.0 | `build.py` wird mit `python -I` gestartet; `import enginelock` fand den Projektordner nicht | Projektordner vor dem Import in `sys.path` (`build.py`, `cve_check.py`, `update_check.py`) | `deps_test`: `-I build.py --engine-status` ohne Traceback |
| W2 | **Gedrehter Text wird als riesige, ungedrehte Buchstaben gezeichnet** (Wasserzeichen 45°, schräge Stempel, schräger Text in fremden PDFs). Gespeicherte Datei korrekt, nur die Anzeige im Programm falsch | 2.0.2 (FreeType 2.15.0) | Klammerfehler im FreeType-Makro `ULABS`: `FT_Matrix_Check` lehnt gedrehte Matrizen mit negativer Determinante ab, `FT_Set_Transform` verwirft sie still. MuPDF übergibt wegen der y-Spiegelung immer eine negative Determinante | Engine-Korrektur **PDFED-002** (`patches/PDFED-002-freetype-ulabs.patch`, wortgleich mit FreeType-Master 3e8df65), HARDEN-Liste, SHA-256 im Lock | Wheel-Prüfung `rotated_text_ok`, `build.py` (Engine und fertiges Programm), Dienst-Selbsttest `rotated_text_ok`, `deps_test`, `review_test` B10, `function_test` (Bild des Wasserzeichens) |
| W3 | **«Markierte Bereiche endgültig schwärzen» über Menü, Strg+Umschalt+Q oder Kontextmenü schwärzte OHNE Sicherheitsabfrage** (auf der VM nachgestellt: Strg+Umschalt+Q → sofort geschwärzt) | 2.0.2 | `QAction.triggered(bool)` übergab `checked=False` als `confirm` | `_act` reicht den checked-Wert bei nicht ankreuzbaren Aktionen nicht weiter; Kontextmenüs mit `lambda` | `review_test` B9 (Quelltext-Prüfung aller Verbindungen + Aufruf), `function_test` (Menüaktion: Nein → nichts geschwärzt) |
| W4 | «Speichern unter…» (Menü und Strg+Umschalt+S) brach mit `TypeError` ab | 2.0.2 | wie W3 (`suffix=False`) | wie W3 | `function_test` «Speichern unter (Menü/Tastenkürzel)» |
| W5 | Entf in der Seitenübersicht löschte ein noch ausgewähltes, **nicht sichtbares** Textfeld einer anderen Seite ohne Hinweis (rückgängig machbar) | 2.0.2 | Entf wirkte immer auf das ausgewählte Objekt | Entf in der Seitenübersicht löscht die gewählten Seiten (mit Rückfrage); sonst nur ein sichtbares Objekt | `function_test` 23b |

Die Engine-Prüfung von `build.py --engine-status` verlangt ab jetzt PDFED-001 **und** PDFED-002 im Lock
(`ENGINE_REQUIRED_PATCHES`). Der Windows-Eintrag des Locks stammt noch vom Engine-Bau 2.0.2 (ohne PDFED-002).
Darum baut `build.bat` die Windows-Engine beim nächsten Lauf neu (Dauer wie beim ersten Bau). Das Linux-Wheel
ist mit PDFED-002 neu gebaut (SHA-256 im Lock, Prüfung «gedrehter Text korrekt» bestanden).

### Auf der VM bestandene Funktionen (Stand Engine 2.0.2, also vor W2-W5)

Build mit `build.bat` (Engine-Neubau mit VS 2026, Lock-Eintrag Linux erhalten), Setup als Update, Über-Dialog
(2.1.0, MuPDF 1.28.7, AppContainer 29 Prüfungen). Seitennavigation, Zoom (Breite, ganze Seite, 100 %),
Seitenleiste F4, Design hell/dunkel/automatisch, Nachtmodus. T+ Inline-Text, Textfeld mit ä/ö/ü/€/✓, Strg+C/V von
Textfeldern, vorhandenen Text bearbeiten, Formel a²+b²=c², Markieren, Unterstreichen, Durchstreichen,
Leuchtstift, Notiz (Kommentarliste), Freihand, Rechteck, Ellipse, Linie, Pfeil, Radierer, Stempel mit Datum,
Unterschrift, Bild einfügen, Formularfeld mit Vorgabewert, Anordnen vor/hinter, Auswahl löschen + Rückgängig,
Rückgängig/Wiederholen, Wasserzeichen (Darstellung: W2), Seitenzahlen, Suche (3 Treffer), alle Treffer markieren,
alle Treffer zur Schwärzung markieren + Markierungen entfernen, Seite drehen/verschieben/duplizieren/löschen,
leere Seite, PDF einfügen und anhängen, Bilder als Seiten, ausgewählte Seiten als neue PDF, Lesezeichen,
Verkleinert speichern (8,7 MB → 0,2 MB) und wieder öffnen (alle Inhalte erhalten), Passwortschutz (AES-256,
geprüft: falsches Passwort abgelehnt), Seiten als Bilder exportieren, Drucken (Microsoft Print to PDF),
Dokument bereinigen, Datenschutz-Dialog, zuletzt geöffnete Dateien, Tastenkürzel-Liste mit Suche, zweites Fenster.
**Schwärzen** mit `redact.pdf`: Schwärzungsbericht «verifiziert» (frischer Dienst), danach unabhängig nachgeprüft:
Geheimwort im Original in Objekt 7, in der geschwärzten Datei in keinem Objekt und keinem Datenstrom, eine Fassung.
**Geschützte Ansicht** mit `active.pdf`: OpenAction, eingebettete Datei und JavaScript erkannt und nicht
ausgeführt, Werkzeuge gesperrt bis «Bearbeitung aktivieren».

### Nicht auf der VM geprüft

- **Bild aus der Zwischenablage:** Auf der VM liess sich ohne fremde Programme kein Bild in die Zwischenablage
  legen. Abgedeckt durch die automatischen Tests (`clipimg`).
- **W2–W5 auf Windows nach der Korrektur:** Die korrigierte Fassung braucht einen neuen `build.bat`-Lauf mit
  Engine-Neubau. Unter Linux sind alle Korrekturen getestet: `tests/run_all.py` **853/853 bestanden**, 6 übersprungen
  (`docs/nachweise/2.1.0/tests-linux-2026-12-14-nach-vm-test.log`).

## 11. Erster Start des Nix-Pakets auf einer NixOS-VM (16.12.2026, KDE Plasma / Wayland)

`nix build 'path:.'` lief durch. Beim Start meldete die Oberfläche: «Der PDF Editor wurde nicht gestartet: Es ist eine
nicht zugelassene oder veränderte Programmbibliothek geladen.» Die Positivliste hat damit richtig fail-closed
reagiert, ihre Linux-Grundlagen waren aber fehlerhaft:

| # | Befund | Ursache | Behebung | Test |
|---|---|---|---|---|
| N1 | «Systemordner-Konfiguration ungültig: linux-pfade.json: /nix/store/…-wildmidi.cfg: kein Ordner», danach libdbus, libcap, libffi «ausserhalb von Programm- und Systemordnern» | `nix/linux-pfade.py` übernahm alle Pfade der Laufzeit-Closure, auch einzelne Dateien. linuxpaths verwirft dann die ganze Datei, und kein Systemordner gilt mehr | Nur Ordner der Closure werden übernommen. Die strenge Prüfung (jeder Eintrag muss ein vertrauenswürdiger Ordner sein) bleibt unverändert | `nixos_vm_test` N1, mit Gegenprobe |
| N2 | «gelöschte Datei geladen: /memfd:wayland-cursor (deleted)» | Jede gelöschte bzw. memfd-Einblendung galt als Verstoss, auch reine Daten (gemeinsamer Speicher mit dem Wayland-Compositor) | Verstoss nur, wenn **ausführbar** eingeblendet. Aus memfd nachgeladener Code bleibt gesperrt | `nixos_vm_test` N2 (beide Fälle mit echtem memfd) |
| N3 | absehbar nach N1/N2: Qt-Plugins der Desktop-Sitzung (KDE-Theme über `QT_PLUGIN_PATH`) und Grafiktreiber unter `/run/opengl-driver/lib` (Symlinks in den Store) ausserhalb der Closure | Die Oberfläche übernahm die Qt-Umgebung der Sitzung. Treiber werden unter ihrem Endpfad im Store geladen | Im Linux-Paket wie im fertigen Windows-Programm: `harden_qt_environment` (Theme-/Stil-/Diagnose-Variablen entfernt), dazu `restrict_qt_paths` (Plugin-/QML-Pfade nur innerhalb der geprüften Closure). Die Oberfläche nutzt dadurch den eigenen Stil statt des KDE-Themes. Ziele der Symlinks in `optional_lib_dirs` gelten mit derselben Vertrauensprüfung, nur für die Oberfläche, nicht für den PDF-Dienst | `nixos_vm_test` N3a/N3b |

Zusätzlich gibt die Oberfläche bei diesem Abbruch die **vollständige** Liste der Verstösse im Terminal aus. Das
Fenster zeigt nur die ersten fünf.

Harmlos und nicht behoben: Die vielen Zeilen «Fontconfig warning: /etc/fonts/conf.d/…» kommen daher, dass die
Fontconfig aus nixpkgs 25.11 älter ist als die Schriftkonfiguration des Systems (neueres NixOS).

Neu dazu: **Menüeintrag und Symbol** (`packaging/linux/pdf-editor.desktop`, `pdf-editor.png`). Das Nix-Paket
installiert sie nach `share/applications` bzw. `share/icons`, `install.sh` nach `/usr/share/…`. Damit erscheint der
PDF Editor in der Suche des Startmenüs und unter «Öffnen mit» für PDFs. Unter Wayland meldet sich die Oberfläche als
`pdf-editor` und zeigt so das richtige Symbol in der Taskleiste (`nixos_vm_test` N4).

Linux-Gesamtlauf danach (inkl. Abschnitt 12): **893/893 bestanden** und 41/41 Sicherheitstests, 6 übersprungen (`docs/nachweise/2.1.0/tests-linux-2026-12-16-nach-nixos-start.log`).

Noch nicht auf NixOS bestätigt: Start nach diesen Korrekturen, Einrichtung der Sandbox des PDF-Dienstes (cgroup über
`systemd-run --user --scope`) und Funktionen. Die Prüfung erfolgt beim nächsten Start auf der VM.

## 12. Offene Punkte aus den GitHub-Issues «Linux Support» und «Nix flake» (16.12.2026)

| Punkt | Umsetzung | Test |
|---|---|---|
| Unterschrift unter Linux | Schlüsselbund (Secret Service) über `secret-tool`. Nur root-eigen und schreibgeschützt, minimale Umgebung, Rücklese-Prüfung, höchstens 2 MB. Ohne Schlüsselbund: nichts gespeichert, Kästchen gesperrt | `nixos_vm_test` N5 |
| Geschützte Ansicht ohne «Mark of the Web» | `user.xdg.origin.url`, Download-Ordner (`user-dirs.dirs`), Netzwerk-Einbindungen (`/proc/self/mounts`) | `nixos_vm_test` N7 |
| `flake.lock` | nixpkgs `nixos-25.11` auf Commit `b6018f87…` mit Inhalts-Hash festgelegt (aus `git archive` berechnet, von `nix flake check` angenommen) | N6 |
| `devShells.default` | Python, PySide6, geprüfte Engine, `secret-tool`, `qpdf`. Engine-Prüfsummen nach autoPatchelf aus dem Nix-Bau (`PDFEDITOR_ENGINE_PINS`: nur Datei im Store, root-eigen, vollständig gültig; im Paket ignoriert) | N6 |
| Python 3.14 | Variante `pdf-editor-py314`. Standard bleibt 3.13, weil nixpkgs PySide6 nur dafür vorbaut | Auswertung (`nix flake check --no-build`) |
| CI | `.github/workflows/linux-nix.yml`: Actions auf Commit-SHAs, nur Leserechte, `nix flake check`, `nix build`, Selbsttest, alle Tests im devShell | N6 (statisch), läuft erst auf GitHub |
| Nix-Paket ohne Bauwerkzeuge | `build.py`, `build_linux.py`, `cve_check.py`, `update_check.py` nicht im Paket | N6 |
| Doku | `docs/LINUX_UNTERSCHIEDE.md`: was unter Linux anders ist oder fehlt, und warum | – |

Das ganze Flake (alle Pakete, devShell, NixOS-Modul, App) wurde gegen nixpkgs 25.11 ausgewertet:
`nix flake check --no-build` meldet «all checks passed». Gebaut und gestartet wurde es dabei nicht. Das passiert
auf der NixOS-VM.

Bewusst nicht umgesetzt (Begründung in `docs/LINUX_UNTERSCHIEDE.md`, Abschnitt 6): **Flatpak/Snap** (keine eigenen
User-Namensräume in deren Sandbox, der Dienst würde fail-closed nie starten) und **AppImage** (Programmordner vom
Benutzer beschreibbar). Ebenfalls nicht umgesetzt: die Aufteilung in Plattform-Klassen. Das wäre ein grosser Umbau
von geprüftem Windows-Code ohne Nutzen für den Benutzer, vorgemerkt als eigenes Vorhaben.

## 13. Text: Tabulatoren, Schrift übernehmen, Direkteingabe, leere Felder (21.12.2026)

Rückmeldung aus dem Windows-Test (Bildschirmfotos): Tabulatoren wurden zu einfachen Leerzeichen
zusammengeschoben, die Direkteingabe zeigte «1000» als «000» mit unsauberem, rundem Punkterahmen, beim Bearbeiten
ging die Schrift verloren, und leere Textfelder blieben stehen.

| Punkt | Ursache | Änderung | Test |
|---|---|---|---|
| Tabulatoren | Der Satz (`textengine`) behandelte `\t` wie jedes Leerzeichen: Breite = Breite des Tab-Zeichens | Echte Tabstopps: alle 3 Geviert (bei 12 pt = 36 pt ≈ Word-Standard 1.25 cm), auf Wunsch eigene Stopps (`tabs`, höchstens 64). Tab am Absatzanfang = Einzug, auch mit Umbruch. Gilt für alle Ausrichtungen | `v210_text_test` T1 |
| Gleiche Tabstopps in der Eingabe | Qt setzte Tabs fest alle 80 Pixel | Dialog und Direkteingabe verwenden denselben Abstand (`fonts.TAB_EM` = `textengine.TAB_EM`, geprüft) | T1, T4 |
| Spalten beim Bearbeiten | `textblocks.extract_block` machte aus jedem grösseren Abstand ein Leerzeichen | Abstand ab 1 Geviert -> Tabulator, Tabstopp an der Stelle des Originals. Ziffern nach einem Tab übernehmen nicht mehr das Format der Spalte davor | T2 |
| Schrift beim Bearbeiten | Nur grob «Serifenlos/Serif/Monospace» geraten | `fonts.match_pdf_font`: Name aus der PDF (Subset-Präfix, `MT`/`PS`, `-Bold`/`Italic` entfernt) -> gleichnamige **installierte** Schrift samt Fett-/Kursiv-Dateien; Arial/Helvetica/Times/Courier -> Standardfamilie; sonst wie bisher die ähnliche Familie. Grösse, Farbe, Zeilenabstand, Fett/Kursiv wie bisher | T3 |
| Fett/Kursiv bei installierten Schriften | Wurde bei installierten Schriften ignoriert | Schriftwahl kann `variants` (`b`, `i`, `bi`) tragen; der Dienst nimmt nur Dateien aus dem Schriftenverzeichnis (wie `path`), die Oberfläche übergibt sie wie bisher über `font_register` | T3 |
| «1000» als «000» | Das Eingabefeld war um Rahmen/Innenabstand des Stils zu schmal; Qt schob den Inhalt nach links | Breite = ganzer Text + Platz für die Schreibmarke + Rahmen des Stils; Bildlauf immer auf 0 | T4 (Zoom 100/150/300 %) |
| Punkterahmen | Stylesheet `border: 1px dashed` (unter Windows runde Ecken, ungleiche Striche, Skalierung) | Selbst gezeichnet: 1 Bildschirmpunkt je Punkt, gleiche Abstände, Punkt in jeder Ecke, auch bei 125/150 % Skalierung | T4 |
| Leere Textfelder | Nur die leere Direkteingabe wurde verworfen | Ein Textfeld bzw. eine Formel ohne sichtbaren Inhalt (nur Leerzeichen, Tabs, Zeilenumbrüche) wird gelöscht, sobald daneben geklickt wird (Strg+Z holt es zurück). Nicht in der geschützten Ansicht | T5 |

Sicherheit: Neue Felddaten (`tabs`, `font.variants`) sind im Protokoll beschrieben und werden im Dienst
(`boxes.clean_data`) wie alle anderen geprüft und begrenzt. Schriften werden nur über ihren Namen zugeordnet; aus
der PDF wird nie eine Schrift geladen. Keine bestehende Prüfung geändert.

Linux-Gesamtlauf danach: **941/941 bestanden** (`docs/nachweise/2.1.0/tests-linux-2026-12-21-text.log`). Unter
Windows noch nicht nachgeprüft (Schriftzuordnung mit Windows-Schriftnamen, Rahmen bei 125/150 % Skalierung).

## 14. Windows-VM-Test der Text-Änderungen (22.12.2026, `vpc-pdfTest-01`, installiertes Setup 2.1.0)

Bestätigt auf Windows: Tabulatoren in Direkteingabe und Textfeld (im gespeicherten PDF genau 36 pt Abstand),
«1000» vollständig mit eckigem Punkterahmen, leere Direkteingabe verschwindet beim Klick daneben, Bearbeiten übernimmt
Schrift/Grösse (Helvetica -> «Serifenlos (Arial)», 11 pt). Ausserdem ohne Befund: Markieren, Notiz, Freihand,
Rechteck, Formel, gedrehtes Wasserzeichen (PDFED-002), Bild, Unterschrift, Entf + Strg+Z, Seiten einfügen/
duplizieren/drehen/löschen (mit Rückfrage), Suche, Schwärzen mit Rückfrage (Strg+Umschalt+Q), Speichern unter
(Strg+Umschalt+S), Bereinigen, Schwärzungsbericht, Export als Bilder, Druckdialog, Geschützte Ansicht,
Kommentare, Lesezeichen.

Gefunden und behoben:

| Befund | Ursache | Änderung | Test |
|---|---|---|---|
| Seitentext direkt unter einem eigenen Textfeld war nicht bearbeitbar («kein bearbeitbarer Text») | `group_blocks` verschmolz den Text des Textfeldes mit dem Seitentext darunter zu einem Block; Blöcke mit Mittelpunkt in einem eigenen Feld werden ausgelassen | Text eigener Textfelder wird vor dem Gruppieren weggelassen (`group_blocks(..., exclude)`) | `v210_text_test` T6 |

Beobachtet, nicht geändert (Entscheid offen): Nach dem Schwärzen fragt der PDF Editor, ob geschwärzte Begriffe
«dort ebenfalls entfernen». Unter «Weitere PDF-Objekte» zählen auch sichtbare Textfelder auf anderen Seiten; mit
«Ja» verschwand im Test ein ganzes bearbeitetes Textfeld auf Seite 2, während derselbe Begriff als normaler
Seitentext auf Seite 1 blieb. Die Prüfung ist so gewollt streng; die Meldung sollte aber nennen, dass sichtbare
Textfelder betroffen sind.

Nicht selbst getestet: Passwortschutz (Passwörter gibt Claude nicht ein; am 14.12. vom Test bestätigt).

Linux-Gesamtlauf danach: **944/944 bestanden** (`docs/nachweise/2.1.0/tests-linux-2026-12-22-nach-vm-test.log`).

