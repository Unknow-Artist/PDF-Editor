# PDF Editor unter Linux und NixOS – Unterschiede zu Windows

Stand: 2.1.0 (16.12.2026). Diese Seite beschreibt, was unter Linux **anders** ist als unter Windows, was **fehlt**
und **warum**. Den Sicherheitsaufbau im Detail beschreibt `docs/SECURITY_LINUX_NIXOS_SANDBOX.md`, die Installation
`README.md` (Abschnitte Linux und NixOS).

Grundsatz: Linux bekommt keine schwächere Sicherheit als Windows. Wo es unter Linux keine gleichwertige
Schutzmassnahme gibt, fehlt die Funktion lieber, statt mit geringerem Schutz zu laufen. Kann eine Schutzmassnahme
nicht eingerichtet oder bestätigt werden, öffnet der PDF Editor keine PDFs (fail-closed).

---

## 1. Überblick

| Funktion | Windows | Linux / NixOS | Grund |
|---|---|---|---|
| Isolierter PDF-Dienst | AppContainer (LPAC), eingeschränktes Token, Job-Objekt | Namensräume, pivot_root, seccomp, Landlock, cgroup v2, keine Capabilities, W^X | Andere Betriebssystem-Mittel, insgesamt mindestens gleich streng (Abschnitt 2) |
| Kein Netzwerk im Dienst | AppContainer ohne Netzwerk-Berechtigung, optional Firewall-Regel | leerer Netz-Namensraum | Unter Linux ist keine Firewall-Regel nötig |
| Unterschrift speichern | verschlüsselt mit DPAPI | im Schlüsselbund (Secret Service) über `secret-tool` | Abschnitt 3 |
| Geschützte Ansicht: Herkunft | Windows-Markierung «Mark of the Web» | Dateiattribut `user.xdg.origin.url`, Download-Ordner, Netzwerk-Einbindungen | Abschnitt 4 |
| Aussehen | Windows-Design | eigener Qt-Stil «Fusion», kein KDE-/GNOME-Design | Abschnitt 5 |
| Dateidialoge | Windows-Dialoge | Qt-eigene Dialoge | Abschnitt 5 |
| X11 | – | Warnleiste, Wayland empfohlen | Abschnitt 5 |
| Einstellungen | Registry `HKCU\Software\Timo\PDF Editor` | `~/.config/Timo/PDF Editor.conf` | Qt-Standard unter Linux |
| Installation | Setup (Inno Setup), Startmenü, «Öffnen mit» | Nix (Profil, NixOS-Modul) oder Archiv mit `install.sh`; Menüeintrag und «Öffnen mit» über `.desktop`-Datei | Abschnitt 6 |
| AppImage / Flatpak / Snap | – | **nicht angeboten** | Abschnitt 6 |
| Programmsignatur | Authenticode (signtool) | `SHA256SUMS`, optional SSH-Signatur (`ssh-keygen -Y`); unter Nix: Inhalts-Hashes in `flake.lock` | Unter Linux gibt es kein Authenticode |
| Updates und CVE-Prüfung | `updates.bat`, Berichte beim Bau | Archiv: Berichte beim Bau (`build_linux.py`). Nix: `nix flake update`, CVE-Prüfung z. B. mit `vulnix`. Die Prüfwerkzeuge sind nicht im Nix-Paket | Abschnitt 6 |
| Python | 3.14 (Release-Pflicht) | Nix: 3.13 aus nixpkgs (Standard), 3.14 als Variante `pdf-editor-py314` | Abschnitt 7 |

---

## 2. Sandbox: was anders ist und was es unter Linux nicht gibt

| Windows-Massnahme | Unter Linux | Begründung |
|---|---|---|
| AppContainer / LPAC, Integritätsstufe «niedrig» | Gibt es nicht. Ersatz: eigener Datei-Namensraum mit **leerer Sicht** (pivot_root in ein leeres tmpfs, nur schreibgeschützte Bibliotheksordner) plus Landlock | Linux kennt keine Integritätsstufen. Eine leere Dateisicht ist strenger als Zugriffsrechte auf einzelne Ordner |
| Job-Objekt (Speicher, Prozesse, CPU) | cgroup v2 über `systemd-run --user --scope` (oder direkt als root) plus rlimits | Braucht eine **systemd-Benutzersitzung**. Ohne sie (manche Fenstermanager, Container, WSL) verweigert der Dienst den Start |
| Win32k-Sperre | nicht nötig | Der Dienst hat unter Linux keine Grafikschnittstelle; seccomp erlaubt nur rund 60 Systemaufrufe |
| Sichere DLL-Suchreihenfolge, `ProcessImageLoadPolicy` | Nicht vorhanden. Ersatz: `.so`-Positivliste (nur root-eigene, schreibgeschützte Ordner bzw. die Nix-Closure), Dienst ohne `LD_PRELOAD`/`LD_LIBRARY_PATH` | Linux lädt Bibliotheken anders; geprüft wird das Ergebnis (was geladen ist) |
| Firewall-Regel als zweite Ebene | entfällt | Der leere Netz-Namensraum hat gar keine Netzwerkschnittstelle |
| `--remove-sandbox-profile` (Deinstallation) | entfällt | Unter Linux legt die Sandbox kein dauerhaftes Profil an |
| Exklusiver Handle beim Speichern (Umbenennen über den Handle) | Zwischendatei in eigenem Unterordner mit Rechten 0700, Prüfung der Datei-ID vor und nach `rename` | Linux kennt keine Freigabemodi für offene Dateien; der private Ordner verhindert das Austauschen |

**Voraussetzungen:** Kernel ≥ 5.13 (Landlock), cgroup v2, systemd-Benutzersitzung. `PR_SET_MDWE` braucht
Kernel ≥ 6.3; ältere Kernel melden «nicht unterstützt», dann bleibt die W^X-Regel in seccomp. **Ubuntu ab 23.10**
sperrt unprivilegierte User-Namensräume über AppArmor. Dort braucht es das Profil
`packaging/apparmor/pdf-editor-dienst`; `install.sh` richtet es ein.

**Tests, die nur unter Windows laufen** und unter Linux als «übersprungen» erscheinen: exklusiver Handle beim
Speichern, CPU-Grenze und LPAC im laufenden Dienst, `ProcessImageLoadPolicy` der Oberfläche, echte Windows-DLLs.
Unter Linux laufen dafür die Linux-Prüfungen (`tests/linux_sandbox_test.py`, `tests/nixos_vm_test.py`).

---

## 3. Gespeicherte Unterschrift

| | Windows | Linux |
|---|---|---|
| Ablage | Datei `unterschrift.dat`, verschlüsselt mit DPAPI (an das Windows-Konto gebunden) | Eintrag im **Schlüsselbund** des Benutzers (KWallet, GNOME-Schlüsselbund, KeePassXC …), Bezeichnung «PDF Editor – gespeicherte Unterschrift» |
| Voraussetzung | – | Laufender Secret-Service-Dienst und das Programm `secret-tool`. Im Nix-Paket ist es enthalten; sonst Paket `libsecret-tools` (Debian/Ubuntu) bzw. `libsecret` (Fedora, Arch) |
| Ohne Voraussetzung | – | Das Kästchen «Für später speichern» ist gesperrt; es wird **nichts** gespeichert (keine unverschlüsselte Ersatzdatei) |
| Grösse | bis zur Bildgrenze | höchstens 2 MB (Schlüsselbunde sind für kleine Geheimnisse gedacht) |
| Löschen | Datei → Datenschutz | Datei → Datenschutz (entfernt den Schlüsselbund-Eintrag) |

**Warum über `secret-tool` und nicht über eine Python-Bibliothek:** Die Oberfläche sperrt in ihrem eigenen Prozess
alle Netzwerk- und Socket-Verbindungen. Eine Bibliothek wie `keyring` bräuchte Sockets für D-Bus im
Oberflächenprozess. `secret-tool` läuft dagegen als eigener, kurzlebiger Prozess. Es wird nur verwendet, wenn es
root-eigen und schreibgeschützt liegt, und bekommt eine minimale Umgebung (kein `PATH`, kein `LD_PRELOAD`).
Gespeichert gilt nur, was danach wieder gelesen werden kann.

---

## 4. Geschützte Ansicht: Herkunft von Dateien

Unter Windows markieren Browser, Mail-Programme und Entpacker heruntergeladene Dateien einheitlich («Mark of the
Web»). **Unter Linux gibt es keine solche einheitliche Markierung.** Der PDF Editor nutzt deshalb:

| Erkennung | Wer markiert so | Ergebnis |
|---|---|---|
| Dateiattribut `user.xdg.origin.url` (bzw. `user.xdg.referrer.url`) mit Webadresse | Chromium-Browser, KDE (Dolphin, KGet, KIO), `wget --xattr`, `curl --xattr` | geschützte Ansicht («Herkunftsmarkierung der Datei») |
| Ablage im **Download-Ordner** (laut `~/.config/user-dirs.dirs`, sonst `~/Downloads`) | – (Ersatz, weil z. B. **Firefox kein Attribut setzt**) | geschützte Ansicht («Download-Ordner (Herkunft unbekannt)») |
| Netzwerk-Einbindung (SMB/CIFS, NFS, SSHFS, GVfs, KIO-FUSE, rclone …) | – | geschützte Ansicht («Netzwerkpfad») |
| `/tmp`, `/var/tmp` | – | geschützte Ansicht («temporäre Dateien») |

**Nicht erkannt** wird eine Datei, die ohne Attribut heruntergeladen und danach aus dem Download-Ordner verschoben
wurde, oder die ein Mail-Programm ohne Markierung in einen anderen Ordner gespeichert hat. Dateisysteme ohne
Benutzerattribute (z. B. manche USB-Sticks mit FAT) speichern das Attribut nicht. Die Einstellung «Alle PDFs in
geschützter Ansicht öffnen» deckt diese Fälle ab. Aktive Inhalte werden ohnehin **nie** ausgeführt, auch nicht nach
«Bearbeitung aktivieren».

---

## 5. Oberfläche

| Punkt | Verhalten unter Linux | Begründung |
|---|---|---|
| **Design** | Eigener Qt-Stil «Fusion» statt KDE-Breeze oder GNOME-Adwaita. Hell/Dunkel über Ansicht → Design | Theme-Plugins der Desktop-Sitzung sind fremde Bibliotheken. Die Oberfläche lädt nur Bibliotheken aus der geprüften Programm-Closure (wie im fertigen Windows-Programm: keine Plugins von aussen) |
| **Dateidialoge** | Qt-eigene Dialoge, nicht die von KDE oder GNOME | Gleicher Grund (Plattform-Plugins). Desktop-Portale würden eine D-Bus-Verbindung aus der Oberfläche brauchen |
| **Eingabemethoden** | IBus und die Standard-Compose-Eingabe funktionieren (in Qt enthalten). **Fcitx5** (z. B. Chinesisch, Japanisch) wird nicht geladen | Das Fcitx5-Plugin ist eine fremde Bibliothek der Sitzung |
| **X11** | Gelbe Warnleiste. Empfohlen ist Wayland, das der PDF Editor bevorzugt | Unter X11 können andere Programme Tastatureingaben mitlesen und Bildschirmfotos des Fensters machen |
| **Zwischenablage** | Bilder nur in kodierter Form (PNG, JPEG …); dekodiert wird im isolierten Dienst | Wie unter Windows dekodiert die Oberfläche keine fremden Bilder. Unter X11 kann jedes Programm die Zwischenablage lesen |
| **Symbol in der Taskleiste** | über den Menüeintrag `pdf-editor.desktop` | Wayland ordnet Fenster und Symbol über diesen Namen zu |
| **Drucken** | Qt-Druckdialog über CUPS | Kein Windows-Druckdialog unter Linux |
| **Schriftwarnungen im Terminal** | Viele «Fontconfig warning»-Zeilen möglich | Die Schriftbibliothek im Nix-Paket ist älter als die Schriftkonfiguration eines neueren Systems. Harmlos |

---

## 6. Installation und Verteilung

| Weg | Status | Hinweis |
|---|---|---|
| Nix-Flake: `nix profile install`, NixOS-Modul, `nix run` | ✅ | Vollständig reproduzierbar über `flake.lock`. Menüeintrag und «Öffnen mit» inklusive |
| Archiv `PDF-Editor-<v>-linux-x86_64.tar.gz` mit `sudo ./paket/install.sh` | ✅ | Prüft `SHA256SUMS`, installiert root-eigen nach `/opt/pdf-editor`, Menüeintrag, AppArmor-Profil |
| **Flatpak** | ❌ nicht angeboten | Flatpak verbietet in seiner Sandbox neue User-Namensräume. Die Sandbox des PDF-Dienstes könnte sich darin nicht einrichten und würde deshalb (fail-closed) keine PDFs öffnen. Ein Flatpak ginge nur mit schwächerem Schutz |
| **AppImage** | ❌ nicht angeboten | Ein AppImage wird bei jedem Start in einen vom Benutzer beschreibbaren, temporären Ordner eingehängt. Die Prüfung «Programmordner nur für root beschreibbar» (Gegenstück zu «Program Files») wäre nie erfüllt |
| **Snap** | ❌ nicht angeboten | Gleiches Problem wie Flatpak (eigene Sandbox, keine eigenen Namensräume) |
| Paket in nixpkgs | später | Zuerst soll das Flake im eigenen Repository stabil laufen |
| Andere Architekturen (arm64) | ❌ | Das Engine-Wheel ist nur für x86_64 gebaut und im Lock fixiert |

**Updates und CVE-Prüfung:** Unter Nix übernehmen `nix flake update` und Werkzeuge wie `vulnix` die Rolle von
`updates.bat` und `cve_check.py`. Deshalb fehlen `build.py`, `build_linux.py`, `cve_check.py` und
`update_check.py` im Nix-Paket. Das Archiv (`build_linux.py`) erzeugt dieselben CVE- und Update-Berichte wie der
Windows-Build.

---

## 7. Python-Version unter Nix

Der Windows-Release verlangt Python 3.14. Das Nix-Paket nutzt standardmässig **Python 3.13** aus nixpkgs 25.11.
nixpkgs baut PySide6 nur für seine Standard-Python vor. Die Variante mit 3.14 gibt es als
`nix build .#pdf-editor-py314`. Der erste Bau übersetzt dabei PySide6 und die Qt-Bindungen selbst und dauert
mehrere Stunden. Die PDF-Engine ist in beiden Fällen dasselbe gegen das Lock geprüfte Wheel.

---

## 8. Entwicklung und CI

- **`nix develop`** liefert Python, PySide6, die geprüfte Engine, `secret-tool` und `qpdf`.
  Tests: `python3 tests/run_all.py`. Die Engine-Bibliotheken werden darin gegen die Prüfsummen **nach** der
  Nix-Anpassung geprüft (`PDFEDITOR_ENGINE_PINS`, im fertigen Paket wirkungslos).
- **CI** (`.github/workflows/linux-nix.yml`): `nix flake check`, `nix build`, alle Tests. Auf dem
  GitHub-Runner gibt es keine systemd-Benutzersitzung. Die cgroup-Prüfung am echten Dienst wird dort übersprungen
  und muss auf einem Desktop-Linux bzw. NixOS laufen. Unprivilegierte User-Namensräume erlaubt der Lauf nur für
  die Testdauer (Ubuntu-AppArmor).
