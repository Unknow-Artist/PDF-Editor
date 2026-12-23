# WSL2-Linux-Testbericht – PDF Editor 2.1.2

Stand: 23.12.2026. Aufgabe: isolierte Linux-Testumgebung unter Windows 11 mit WSL2 einrichten und die vorhandenen Linux-Tests ausführen. Am Produktcode (auch an den Sicherheitsimplementierungen) wurde nichts geändert. Status der Version: **NICHT FREIGEGEBEN**.

**Kurzfassung:** Die Umgebung ist korrekt eingerichtet, Python 3.13 läuft isoliert, cgroup v2 ist verfügbar und seine Grenzen greifen. **Der PDF-Dienst startet unter WSL2 aber nicht**, weil seine Sandbox ein Verzeichnis nicht einbinden kann, unter dem WSL2 eigene Mounts hat. Damit sind alle Tests, die den echten Dienst brauchen, hier **nicht durchführbar**. Das ist eine Einschränkung dieser Umgebung und ein Robustheitsmangel des Produkts, kein Sicherheitsloch (der Dienst bricht ab, statt ohne Sandbox zu arbeiten).

## 1. Umgebung (gemessen)

| | |
|---|---|
| Windows | Windows 11 Pro, Version 10.0.26300.10075 |
| WSL | 3.0.5.0 (vorher 2.2.4.0, aktualisiert mit `wsl --update` nach deiner Freigabe), WSLg 1.0.79 |
| Kernel | 6.18.58.1-microsoft-standard-WSL2 (vorher 5.15.153.1) |
| Distribution | Ubuntu 24.04.5 LTS, WSL2, PID 1 = systemd, Benutzer `devcontainers` (uid 1000, kein root) |
| cgroup | `cgroup2fs` an `/sys/fs/cgroup` (`rw,nosuid,nodev,noexec,relatime,nsdelegate`); Controller der Wurzel: cpuset cpu io memory hugetlb pids rdma; an die Benutzersitzung delegiert: **cpu memory pids** |
| `.wslconfig` | **nicht vorhanden und nicht angelegt.** Mit dem neuen Kernel ist cgroup v2 ohne Konfiguration aktiv |
| Python | 3.13.18 aus python-build-standalone (Veröffentlichung 20261215), `~/pdfed-test/python/bin/python3.13`; Build «Clang 23.1.3». Das System-Python bleibt 3.12.3 unverändert |
| Venv | `~/pdfed-test/venv` (Python 3.13.18, pip 26.3.1) |
| Projektkopie | `~/pdfed-test/project` (144 MB, ohne `.venv`, `.git`, `build`, `dist`, `output`); das Original wurde nicht verändert |
| Ordner | `python/`, `venv/`, `project/`, `logs/`, `test-results/`, außerdem `wheels/`, `wheels2/`, `dl/`, `diag/` (Hilfsordner) |

**Integrität der Python-Datei:** SHA-256 `f047c0214cc4e037b2189b0d48be9e499bb51d8342fe981d4584b2e1414f9740` stimmt mit dem GitHub-Eintrag und der `SHA256SUMS`-Datei derselben Veröffentlichung überein. Beide stammen aus derselben Quelle; eine **unabhängige Signatur gab es nicht**.

**Installierte Abhängigkeiten** (alle mit `--require-hashes` gegen die festgelegten SHA-256-Werte):

| Paket | Version | Quelle |
|---|---|---|
| PySide6_Essentials, shiboken6 | 6.11.3 | `requirements-linux.txt` |
| fonttools | 4.68.0 | `requirements-linux.txt` |
| packaging | 26.4 | `requirements-build.txt` (nachträglich; ohne es scheiterten vier Testdateien schon beim Import) |
| pymupdf / MuPDF | 1.28.2 / 1.28.7 | Linux-Wheel aus `engine-dist/`, SHA-256 `11b20399…0cee` laut `engine-build.lock.json` |

**Hinweis zur Engine:** Dieses Linux-Wheel wurde vor 2.1.2 gebaut und enthält die Korrektur PDFED-003 (lineares Wachstum langer Textabschnitte) **nicht**. Für die Linux-Pakete steht ein Neubau der Engine aus.

**WSL-Besonderheiten bei der Einrichtung:**
- Nach dem Update war **DNS in WSL ausgefallen** (`Could not resolve host`). Ich habe die Netzwerkkonfiguration nicht verändert. Python, Metadaten und alle Pakete habe ich unter Windows heruntergeladen (mit Prüfsummen) und nach WSL kopiert.
- `gdb` ist nicht installiert und ohne `sudo` (Passwort nötig) nicht installierbar. Ich habe kein Passwort verlangt oder umgangen.

## 2. cgroup v2: Wirkung der Grenzen (tatsächlich gemessen)

Messung mit `systemd-run --user --scope` als normaler Benutzer:

| Grenze | Versuch | Ergebnis |
|---|---|---|
| Speicher | `MemoryMax=100M`, 400 MB angefordert | Prozess vom Kernel beendet (Exitcode 137) |
| Prozesse | `TasksMax=8`, 40 Forks | Fork nach 7 Prozessen verweigert (`EAGAIN`) |
| CPU | `CPUQuota=20%` | gemessen 20 %; Gegenprobe ohne Grenze: 100 % |

Zusätzlich im Produkttest `linux_sandbox_test` (Abschnitt E): «Speichergrenze greift: Prozess über memory.max wird vom Kernel beendet (systemd-scope)» bestanden, sowie 7 Prüflogik-Tests der cgroup-Prüfung (fail-closed bei fehlender, zu hoher, fremd belegter oder Wurzel-cgroup) bestanden.

Aussagekraft: Das zeigt, dass cgroup v2 für einen normalen Benutzer unter WSL2 funktioniert und die Grenzen durchgesetzt werden. Der Test «cgroup v2 am echten Dienst» (`linux_sandbox_test`) scheitert, weil der Dienst nicht startet (Abschnitt 4). **Die Grenzen am echten Dienst (4 GB, 16 Prozesse, 400 % CPU) wurden nicht gemessen.**

## 3. Testergebnisse

Jede Testdatei lief einzeln mit 120 s Zeitlimit (`~/pdfed-test/run_each.sh`), vollständige Protokolle: `docs/nachweise/2.1.2/wsl2/` und `~/pdfed-test/logs/einzeln2/`. Der erste Gesamtlauf von `run_all.py` hing in `function_test` und wurde nach 35 Minuten abgebrochen, ohne verwertbares Ergebnis.

**Dateien, die mit Zähler endeten** (28 Dateien insgesamt):

| Datei | bestanden | fehlgeschlagen | übersprungen | Bemerkung |
|---|---|---|---|---|
| `cve_82035_test` | 27 | 0 | 1 | PyMuPDF-Kommandozeile im Linux-Wheel geprüft |
| `textblocks_perf_test` | 21 | 0 | 0 | 50 000/100 000 Fragmente, 7 Angriffsformen |
| `update_check_test` | 28 | 0 | 0 | |
| `wx_test` | 20 | 1 | 0 | W^X, siehe Abschnitt 5 |
| `deps_test` | 60 | 4 | 0 | 4 Fehler = Dienst startet nicht |
| `linux_sandbox_test` | 49 | 24 | 2 | Details unten |
| `reboot_resistance_test` | 8 | 1 | 0 | 1 Fehler = Dienst startet nicht |
| `harfbuzz_test` | 5 | 1 | 0 | `gdb` fehlt: **nicht möglich** |
| **Summe** | **218** | **31** | **3** | |

**20 Dateien brachen vor dem Ende ab** (kein Zähler; sie zählen **nicht als bestanden**): `architecture_test`, `boxes_test`, `dll_test`, `editing_regression_test`, `function_test`, `hardening_test`, `malicious_pdf_test`, `nixos_vm_test`, `objects_test`, `pages_test`, `qt_test`, `redaction_test`, `review_test`, `security_test`, `streams_test`, `textinline_test`, `textredact_test`, `v202_test`, `v210_text_test`, `v212_test`. Bis zum Abbruch liefen darin 194 Einzelprüfungen mit OK, 22 mit FAIL und 9 übersprungene. Diese Zahlen sind kein Ergebnis der Dateien.

Ursachen der Abbrüche:
- **Dienst startet nicht, direkt belegt (`SandboxError … Verbindung unterbrochen (0 von 18 Bytes)`):** `architecture_test`, `malicious_pdf_test`, `streams_test`, `v202_test`, `v212_test`.
- **Folge des fehlenden Dienstes, aber nicht einzeln bewiesen** (Seite nach dem Öffnen nicht vorhanden, `AssertionError` nach `open_file`, 4 davon mit Zeitüberschreitung): `qt_test`, `security_test`, `hardening_test`, `redaction_test`, `review_test`, `textredact_test`, `editing_regression_test`, `textinline_test`, `v210_text_test`, `boxes_test`, `function_test`, `objects_test`, `pages_test`.
- **Andere Ursachen:** `dll_test` (`PermissionError` beim Anlegen eines Testobjekts: Test setzt root-Rechte voraus, hier als normaler Benutzer nicht möglich); `nixos_vm_test` (braucht NixOS).

### linux_sandbox_test (49/75, 2 übersprungen)

| Abschnitt | Ergebnis |
|---|---|
| A seccomp-Programm (x86_64 und aarch64 übersetzbar, Positivliste ohne gefährliche Aufrufe) | **6/6 bestanden** |
| B seccomp aktiv im Prozess: erlaubte Aufrufe laufen, `socket`/`fork`/W^X werden verweigert, 14 verbotene Aufrufe (`reboot`, `mount`, `ptrace`, `unshare`, `kexec_load`, `init_module`, `bpf`, `kill`, `setns`, `perf_event_open`, `userfaultfd`, `io_uring_setup` …) beenden den Prozess mit SIGSYS | **16/16 bestanden** |
| C Echter Dienst: Namensräume, Dateisystem, Netz | **nicht möglich**: Dienst startet nicht |
| D Schadcode im Dienst kann nichts (25 Prüfungen) | **nicht möglich**: der Prüfling startet nicht; die 24 FAIL sind dieser eine Fehler, nicht 24 gefundene Lücken. 2 Prüfungen bestanden («keine Datei im Benutzerordner», «Programmordner unverändert»), sagen ohne laufenden Dienst aber wenig aus |
| E cgroup v2 (Prüflogik 7×, CPU-Grenze 50 %, Speichergrenze im systemd-Scope) | 9/10 bestanden; «cgroup v2 am echten Dienst» scheitert (Dienst startet nicht) |
| F dllguard/linuxpaths (Vertrauensmodell für Bibliotheken) | 9 bestanden, 2 **übersprungen** (kein `/nix/store`, kein root) |
| G Wayland/X11-Verhalten der Oberfläche | 7/7 bestanden |

Für die seccomp-Aussagen gilt: Der Filter wurde in einem eigenen Prozess tatsächlich angewendet und hat tatsächlich verweigert bzw. beendet (Exitcode −31 = SIGSYS). Das ist ein Laufzeitnachweis des Filters, **nicht** der gesamten Sandbox.

## 4. Befund: Der PDF-Dienst startet unter WSL2 nicht

| | |
|---|---|
| Betroffene Datei/Funktion | `sandbox.py`, Mount-Aufbau der Dienst-Sandbox, Zeile 1645: `_mount(libc, src, dst, None, MS_BIND)` (ohne `MS_REC`) |
| Fehler | `SandboxError: mount /oldroot/usr/lib -> /newroot/usr/lib: Invalid argument` |
| Ursache | Unter `/usr/lib` hängen in WSL2 eigene Mounts (`/usr/lib/wsl/drivers` als 9p, `/usr/lib/wsl/lib` und `/usr/lib/modules/6.18…` als Overlay). Der Kernel verweigert in einem User-Namespace das **nicht rekursive** Einbinden eines Mounts, der Untermounts hat (`EINVAL`). Nachgestellt ohne Projektcode: `unshare -Urm … mount --bind /usr/lib …` schlägt fehl, `mount --rbind` gelingt |
| Auswirkung | Der Dienst beendet sich mit Exitcode 2, die Oberfläche meldet «Sandbox-Prüfung nicht bestanden». **Fail-closed:** Es wird nichts ohne Sandbox verarbeitet. Funktional heisst das: **PDF Editor ist unter WSL2 nicht benutzbar**, und das könnte auch auf nativen Systemen mit Untermounts unter eingebundenen Systemordnern zutreffen (nicht untersucht) |
| Priorität | mittel (Verfügbarkeit/Kompatibilität), keine Sicherheitslücke |
| Korrektur | **nicht durchgeführt.** Der Auftrag verbietet Änderungen an Sicherheitsimplementierungen. Eine Korrektur muss die Untermounts gezielt behandeln (z. B. rekursiv einbinden und die Untermounts danach wieder entfernen oder schreibgeschützt überlagern, und die Prüfung der Rechte nachweisen) und gehört in einen eigenen, getesteten Schritt |
| Test | `linux_sandbox_test` C/D/E, `wx_test` E, `architecture_test`, `v212_test` u. a. (alle am Dienststart gescheitert) |

Zur Diagnose habe ich eine Kopie (`~/pdfed-test/diag`) benutzt, in der nur die Fehlerausgabe des Dienstes sichtbar war. Weder `project/` noch das Original wurden verändert.

## 5. W^X-Schutz (`wx_test`, 20/21)

- **Proben (A):** ohne Schutz wird RW→RX erkannt.
- **Alte Regel (B):** verweigert RWX, lässt RW→RX durch (die 2.1.1 geschlossene Lücke, hier nachgewiesen).
- **Aktueller Filter (C, im Kindprozess):** beschreibbarer **und** ausführbarer Speicher, `mprotect` RW→RX, `pkey_mprotect` RW→RX und anonymer ausführbarer Speicher werden alle verweigert (`Fehler 13`).
- **MDWE (D):** «MDWE aktiv gemeldet»; MDWE allein verweigert RW→RX und RWX. Der Kernel 6.18 unterstützt `PR_SET_MDWE`.
- **Ohne MDWE (F):** kein «erzwungen» ohne MDWE; der Ersatz ist der seccomp-Filter; auf aarch64 ohne MDWE kein BTI-Sonderfall, mit MDWE genau R|X|BTI für `mprotect`/`pkey_mprotect`; ein anderer Fehler als `EINVAL` führt zum Abbruch (fail-closed). (Die aarch64-Zweige sind **Logiktests auf x86_64**, keine Läufe auf aarch64.)
- **Fehlgeschlagen:** E «Dienst startet (Engine lädt trotz ‹kein PROT_EXEC bei mprotect›)», **wegen des Dienststarts** (Abschnitt 4). Ob die Engine unter dem strengen Filter lädt, ist damit **nicht belegt**.

## 6. WSL-spezifische Einschränkungen

- Dienststart (Abschnitt 4).
- Kein root, kein `sudo`: Tests mit Besitzwechsel/root-eigenen Ordnern (dll_test, Teile von linux_sandbox_test F) nicht möglich.
- Kein `gdb`: `harfbuzz_test` («Messung mit gdb durchgeführt») nicht möglich.
- Kein `/nix/store`: NixOS-Pfadtests übersprungen.
- DNS nach `wsl --update` ausgefallen (Behelf: Downloads unter Windows).
- Ein WSL2-Kernel ist ein Microsoft-Kernel, keine Distributions-Kernel: AppArmor-Profil, Landlock-/seccomp-Verhalten unterschiedlicher Distributionen und Kernel-Versionen werden hier nicht abgebildet.

## 7. Gefundene Sicherheitsprobleme und verbleibende Risiken

- **Keine neue Sicherheitslücke gefunden.** Der einzige Befund ist der Dienststart (Verfügbarkeit, fail-closed).
- **Nicht belegt unter Linux:** Dateisystem-, Netz- und Prozessisolation des echten Dienstes (Landlock, `pivot_root`, Namensräume), die Grenzen am echten Dienst, das Verhalten der Engine unter dem Filter, alle PDF-Tests gegen den Linux-Dienst (aktive Inhalte, manipulierte PDFs, Schwärzung, Speichern).
- **Auch nicht ersetzt:** native Linux-Tests (verschiedene Distributionen und Kernel), NixOS-Bau und -Start, aarch64.

## 8. Abschließende Bewertung

| Frage | Antwort |
|---|---|
| Ist die WSL2-Testumgebung korrekt eingerichtet? | **Ja.** WSL 3.0.5.0, Kernel 6.18, Ubuntu 24.04, systemd, alles in `~/pdfed-test`; das System-Python und Windows blieben unverändert |
| Funktioniert Python 3.13 isoliert? | **Ja** (3.13.18 in `~/pdfed-test/python`, venv, Pakete mit Prüfsumme). Die Prüfsumme der Python-Datei ist nicht unabhängig signiert |
| Ist cgroup v2 verfügbar? | **Ja**, mit den Controllern cpu, memory und pids für den normalen Benutzer |
| Werden CPU-, Speicher- und Prozesslimits durchgesetzt? | **Ja, in Einzelproben** (Speicher beendet bei Überschreitung, Prozesse verweigert, CPU auf 20 % begrenzt). **Am echten PDF-Dienst nicht gemessen**, weil er nicht startet |
| Welche Linux-Sicherheitstests liefen erfolgreich? | seccomp-Programm und aktiver Filter (22/22), W^X mit MDWE und `mprotect`/`pkey_mprotect` (19 von 20 im Test, 1 Dienststart), cgroup-Prüflogik, Speichergrenze im Scope, Bibliotheks-Vertrauensmodell (9), Wayland/X11 (7), `cve_82035_test` 27/27, `textblocks_perf_test` 21/21 |
| Was muss auf nativem Linux laufen? | Alles mit dem echten Dienst: Namensräume, `pivot_root`, Landlock, Dateisystem-/Netzisolation, Schadcode-Nachweis (25 Prüfungen), Grenzen am echten Dienst, alle PDF-, Funktions- und Regressionstests gegen den Linux-Dienst, Linux-Paket bauen und installieren; dazu NixOS und aarch64 |
| Ist die Umgebung für weitere Linux-Entwicklungs- und Regressionstests geeignet? | **Nur eingeschränkt.** Für seccomp, W^X, cgroup-Proben, Paketlogik und alles ohne Dienst ja. Für Tests mit dem echten Dienst erst, wenn der Dienststart unter WSL2 behoben ist (Abschnitt 4) oder auf einem nativen Linux getestet wird |
