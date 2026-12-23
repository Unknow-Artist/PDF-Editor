# TODO – PDF Editor 2.1.2 bis zur Freigabe

Stand: 23.12.2026 · Quellstand: Commit `e3a83b5` (nach der Historienbereinigung neu nummeriert; frühere Angaben `1b01c98` u. a. sind ungültig) · Gesamtstatus: **NOT RELEASE READY**

Legende: ☑ erledigt und nachgewiesen · ◐ Code fertig, Nachweis fehlt · ☐ offen
Wer: **Du** = braucht dich (Zertifikat, Hardware, Entscheidung) · **Claude** = kann ich erledigen

---

## Erledigt

- ☑ **Phase A:** Quellstand gesichert, N-1 bis N-4 im Code vorhanden, Windows-Gesamtlauf 1121/1121 bestanden (13 übersprungen)
  Nachweis: `docs/nachweise/2.1.2/run_all-windows11-phaseA-2026-12-23.log`
- ☑ Repository bereinigt: keine privaten Pfade, `CLAUDE.md` und lokale Dateien ignoriert

## Braucht eine Linux-Umgebung (Du: VM oder Rechner mit root bereitstellen)

- ◐ **Phase E – Installer** (`packaging/linux/install.sh`, `uninstall.sh`, `pfadpruefung.sh`)
  - [ ] `sudo python3 tests/installer_test.py` auf Linux ausführen (Teil C: Marker, fremdes Verzeichnis, Symlinks, Rechte) – Du
  - [ ] Teil D implementieren und in Wegwerf-VM ausführen: Installation, Rollback bei Fehler, Deinstallation, Manipulation von `PDFEDITOR_ZIEL` – Claude
  - [ ] Signaturpfad mit echtem `ssh-keygen`-Schlüsselpaar testen (gültig, ungültig, fehlend) – Claude, Schlüssel erzeugst Du
  - [ ] AppArmor- und systemd-Integration prüfen (Ubuntu 24.04) – Claude
- ☐ **Phase B – Linux-Sandbox:** `/usr/lib`-Mount scheitert unter WSL2 (nicht rekursiver Bind-Mount)
  - [ ] Ursache in `sandbox.py` (`_setup_filesystem`) analysieren, rekursiven Mount mit Flags (ro, nosuid, nodev, noexec) lösen – Claude
  - [ ] Landlock-Regeln und Pfadprüfung auf neue Mount-Struktur abstimmen; alte Root nach `pivot_root` unerreichbar – Claude
  - [ ] Tests: WSL2 (Ubuntu 24.04, Kernel 6.18) **und** natives Linux x86_64 mit cgroup v2 – Du
  - [ ] cgroup-v2-Grenzen am echten Dienst, W^X mit/ohne MDWE, `/proc/self/mem`, `/dev/zero`, Escape-Tests – Du/Claude
- ☐ **Phase C – Linux-Engine (CVE-2026-82035):**
  - [ ] Linux-Engine mit allen Patches neu bauen, PDFED-003 enthalten – Du (Build-Umgebung)
  - [ ] Fertiges `tar.gz` (und NixOS-Paket) prüfen: keine `.py/.pyc/.pyo/__pycache__/fitz/__main__`, kein Modul-Archiv – Claude
- ☐ **Phase G (Linux):** `run_all.py` nativ auf Linux; `linux_sandbox_test`, `nixos_vm_test`, `wx_test` dürfen nicht mehr übersprungen sein
  - [ ] NixOS-Tests, falls NixOS weiter angeboten wird (sonst Plattform aus der Doku streichen) – Du entscheiden
  - [ ] aarch64: testen oder ausdrücklich als nicht unterstützt dokumentieren – Du entscheiden

## Braucht Dich (Zertifikat, Entscheidung, Windows-VM)

- ☐ **Phase D – CVE-Prüfung**
  - [ ] 16 KI-Bewertungen in `cve_review.json` einzeln gegen Originalquellen prüfen (Version, Code enthalten, erreichbar, Patches) – Claude bereitet vor
  - [ ] Bestätigung als Inhaber (`owner_confirmed`) – **nur Du**
  - [ ] Online-Prüfung mit PyPI und OSV, SBOM aktualisieren, `python cve_check.py --release` ohne offene kritische/hohe/unbekannte Risiken – Claude (mit Internet)
- ☐ **Phase F – Windows**
  - [ ] Code-Signing-Zertifikat beschaffen und bereitstellen – Du
  - [ ] Hauptprogramm, PDF-Dienst, Installer, Deinstaller signieren; `signtool verify`, Zeitstempel, Kette – Du/Claude
  - [ ] Isolierte Windows-11-VM: Neuinstallation, Start, Sandbox-Selbsttest, PDF bearbeiten/speichern, Schwärzung + Restprüfung, Upgrade von 2.0.2, Deinstallation (Reste: Dateien, Prozesse, Dienste, Registry), Windows-Anwendungssteuerung – Du
  - [x] Inno Setup 6 ist installiert (`C:\Program Files (x86)\Inno Setup 6\ISCC.exe`, nicht im PATH) – `build.py` muss ihn dort finden
  - [ ] **Befund Build-Pfad in der Engine:** Testbau 2.1.2 (23.12.2026, lokal, nicht veröffentlicht) durchsucht (149 Dateien + PyInstaller-Archive): eigener Code sauber, aber die selbstgebaute Engine enthält einen absoluten Build-Pfad im Benutzerprofil des Build-Rechners (`C:\Users\<Benutzer>\AppData\Local\PDFEditor-Build\<Hash>\mupdf`) (in `pymupdf/_build.py`, außerdem 3 Treffer in `mupdfcpp64.dll`). Wegen desselben Build-Pfads im Engine-Lock sehr wahrscheinlich auch in den veröffentlichten Setups 2.0.1/2.0.2 (deren Inhalt ist komprimiert und konnte nicht geprüft werden). Beim nächsten Engine-Neubau mit neutralem Pfad bauen (z. B. festes Verzeichnis oder `subst`-Laufwerk; MSVC `/pathmap`) und `_build.py` bereinigen; ändert den Wheel-Hash und den Engine-Lock – Claude/Du
  - [ ] Das Engine-Wheel (`engine-dist/…whl`) liegt in der Git-Historie; der Pfad darin ist im komprimierten Wheel nicht per Textsuche sichtbar (nicht umgeschrieben, Hash muss gleich bleiben) – bei Bedarf Wheel aus der Historie entfernen – Du entscheiden
  - [ ] Veralteten Testbau-Ordner `dist\`, `build\`, `output\` (lokal, ignoriert) vor dem Release-Build löschen (Phase H)
  - [ ] Hash-Abweichung klären: veröffentlichtes `PDF-Editor-Setup-2.0.1.exe` hat SHA-256 `aae8c954…fde880`, in `docs/AENDERUNGEN_2.0.1_WINDOWS.md` steht `d2ff0ff9…810ee7` (anderer Build). Veröffentlichtes `…2.0.2.exe`: `bad63da4…159cce`, keine Gegenstelle in der Doku – Du
  - [ ] LPAC bleibt aus, bis Funktion und Rechte nachgewiesen sind (Testplan W-LPAC)

## Danach (Claude, sobald obige Nachweise vorliegen)

- ☐ **Phase G (Windows, Release-Build):** komplette Testsuite gegen den **fertigen** Build, nicht nur gegen den Quellcode
- ☐ **Phase H – Release-Build:** Neubau ohne alte Artefakte, SBOM, Dateiliste, SHA-256, Signaturen, keine Tests/`.venv`/`.git` im Paket, Reproduzierbarkeit, Installationspakete und Quellarchiv getrennt prüfen
- ☐ **Phase I – Dokumentation:** `RELEASE_CHECKLIST.md`, `SECURITY_AUDIT_2.1.2_FINAL.md`, `FINAL_SECURITY_AND_RELEASE_AUDIT_2.1.2.md`, `RELEASE_AUDIT_2.1.2.md`, `SECURITY_TEST_RESULTS_2.1.2.md`, `CVE_UEBERSICHT_2.1.2.md`, `ABHAENGIGKEITEN_2.1.2.md`, `CHANGELOG.md`, `README.md`, `RELEASE_NOTES_2.1.2.md` auf den tatsächlichen Stand bringen
  - Installer-Änderungen (Signaturpflicht, `uninstall.sh`) dort eintragen; R-7 im Release-Audit als behoben (Code) / nicht nachgewiesen (Linux) führen
  - Unterstützte Plattformen und Architekturen ausdrücklich nennen; nicht getestete nicht als geprüft darstellen
- ☐ **Phase J – unabhängiges Audit** ohne Änderung am Produktcode, Befunde zuerst dokumentieren
- ☐ **Abschluss:** `docs/FINAL_RELEASE_READINESS_2.1.2.md` mit Commit-ID, Hashes, offenen Risiken, übersprungenen Tests und der Entscheidung READY / NOT READY

## Sonstiges

- ☐ Einmaligen Fehler aus `functional_audit_test.py` untersuchen (trat im Lauf vom 23.12. nicht wieder auf, Ursache unbekannt) – Claude
- ☑ Git-Historie bereinigt und per Force-Push veröffentlicht (23.12.2026, inkl. Tags `PDF-Editor`, `PDF-Editor-2.0.2`); frischer Klon von GitHub: 0 Treffer für private Adresse und Benutzerpfade, Patches/Lock/Wheel-Blobs byte-gleich, beide Releases samt Setup-Dateien intakt. **Commit-IDs haben sich geändert** (alte IDs in Berichten sind ungültig).
  - Offen: 1 Fork behält die alte Historie; alte Commit-IDs bleiben zeitweise per Direktlink/Cache abrufbar – vollständig entfernen nur über GitHub Support – Du
  - Backup der alten Historie: nur lokal, in einem Ordner `historie-bereinigen` neben dem Projektordner (nicht im Repo, nicht veröffentlichen)
  - Nach weiteren Änderungen mit privaten Pfaden/Adressen: Verfahren steht in `ANLEITUNG.md` im selben lokalen Ordner
- ☐ GitHub-Workflow `Linux (Nix)` läuft nur noch manuell (`workflow_dispatch`): Linux-Wheel ins Repo legen oder in CI bauen, dann `push`/`pull_request` wieder aktivieren – Du entscheiden
- ☐ Entscheidung: Wheel `engine-dist/…whl` und `engine-build.lock.json` sind nicht mehr im Git (waren trotz `.gitignore` getrackt). Falls ein Build sie aus dem Repo erwartet, rückgängig machen – Du

## Regeln, die bis zum Schluss gelten

- Keine Sicherheitsfunktion entfernen oder abschwächen; ein Sandbox-Fehler darf nie zu PDF-Verarbeitung ohne Sandbox führen
- Übersprungene oder nicht ausgeführte Tests zählen nie als bestanden
- WSL2 ist kein Nachweis für natives Linux; Quellcode-Tests sind kein Nachweis für das fertige Programm
- Keine Veröffentlichung, kein GitHub-Release, kein automatisches Hochladen ohne ausdrückliche Freigabe
