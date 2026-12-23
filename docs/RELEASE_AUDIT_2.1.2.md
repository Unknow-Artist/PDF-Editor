# Release-Audit – PDF Editor 2.1.2 (Phase 6)

Stand: 23.12.2026. **Status: NICHT FREIGEGEBEN.** Es wurde nichts veröffentlicht. Der Release-Kandidat liegt lokal in `output/`.

## 1. Zusammenfassung

Der Release-Kandidat lässt sich bauen und enthält keine Entwicklungsbestandteile. Es fehlt aber der Nachweis, dass er auf einem sauberen System installiert, aktualisiert und entfernt werden kann. Er ist **nicht signiert**, und genau das hat im einzigen Sandbox-Lauf die Installation verhindert. Linux-, NixOS- und aarch64-Pakete wurden nicht gebaut oder installiert. Die Builds sind nicht bitweise reproduzierbar.

## 2. Was wirklich ausgeführt wurde und was nicht

| Bereich | Status |
|---|---|
| Build-Konfiguration prüfen (Windows) | **durchgeführt** |
| Release-Kandidat Windows bauen (`python build.py`, Exit 0) | **durchgeführt**, zweimal (22.12. und 23.12.) |
| Inhalt von `dist/PDF-Editor` auf Bytecode/Debug/Tests/Werkzeuge prüfen | **durchgeführt** |
| Quelltext des Kandidaten mit getestetem Quelltext vergleichen | **durchgeführt** (Abschnitt 5) |
| Reproduzierbarkeit (Vergleich der zwei Builds) | **durchgeführt** |
| Signaturen prüfen | **durchgeführt**: keine vorhanden |
| Windows: Neuinstallation, Start, Sandbox nach Installation, Öffnen/Bearbeiten/Speichern, Upgrade, Deinstallation, Rückstände | **nicht durchgeführt** (Abschnitt 7) |
| Windows: Selbsttest des gebauten Programms (`--selftest-security`) | durchgeführt am Build-Ordner, nicht am installierten Programm |
| Linux: Paket bauen, installieren, starten, aktualisieren, deinstallieren | **nicht durchgeführt** (Abschnitt 8) |
| Update-System: manipulierte Updates, abgebrochene Downloads, Rollback | **nicht durchgeführt**, weil es keine Update-Funktion im Programm gibt (Abschnitt 9) |
| Mehrere Distributionen, NixOS, aarch64 | **nicht durchgeführt** |

## 3. Build-System (Windows)

- Quelltext: Commit `b90f521cc81a77468f0ffc3534df567d3fb258e8`. Die Produktdateien im Arbeitsverzeichnis sind mit diesem Commit identisch (`git diff b90f521` ohne `tests` und `docs` ist leer). Uncommitted sind nur Tests und Dokumentation.
- `python build.py`: Exit 0. Ablauf: Engine-Prüfung, CVE-Prüfung, Update-Hinweis, Bündelprüfung (`verify_bundle`), Selbsttest der Sandbox, Installer. Das Programm wird mit 149 Dateien ausgeliefert.
- **Nicht im Paket** (geprüft per Namensmuster): `.py`, `.pyc`, `.pyo`, `__pycache__`, `.pdb`, `tests`, `docs`, `include`, `update_check`, `cve_check`. Der einzige Namenstreffer (`api-ms-win-core-namedpipe…` auf «pip») war ein Fehlalarm.
- **PyMuPDF-Kommandozeile (CVE-2026-82035):** nicht enthalten (`cve_82035_test` und `verify_bundle`).
- SBOM: 195 Komponenten, in beiden Builds identisch.
- CVE-Bericht: Prüfung lief durch; **16 KI-Bewertungen sind noch nicht vom Eigentümer bestätigt** (`cve_check.py --release` würde deshalb blockieren).
- Hinweise des Builds: «Setup ist nicht signiert (kein Zertifikat konfiguriert)»; Inno Setup 6.7.3 (6.7.4 verfügbar).

## 4. Signaturen und Prüfsummen

| Artefakt | Signatur | Prüfsumme |
|---|---|---|
| `PDF-Editor.exe` | **keine** (`NotSigned`) | in `PDF-Editor-2.1.2-dateien.txt` |
| `PDF-Editor-Dienst.exe` | **keine** | dito |
| `PDF-Editor-Setup-2.1.2.exe` (38 890 261 Bytes) | **keine** | SHA-256 `54b821ff9933ef23e62a341b70fb07b10f27e689ac728667af903fcfc2f59221`, stimmt mit der `.sha256`-Datei überein |
| `PDF-Editor-Setup-2.0.2.exe` (Vorgänger, zum Upgrade-Test) | **keine** | Prüfsumme in der Sandbox bestätigt |

- `build.py` signiert nur, wenn `PDFEDITOR_SIGN_THUMBPRINT` gesetzt ist; `--release` bricht ohne Zertifikat ab. **Ein Zertifikat existiert nicht.** Die Signierung ist implementiert, aber nie ausgeführt worden.
- Die Prüfsummendatei liegt neben dem Installer und schützt vor Übertragungsfehlern, **nicht vor Manipulation**: wer den Installer ersetzt, kann auch die Prüfsumme ersetzen.
- Die 149 Dateien des ersten Builds stimmen mit der Dateiliste des ersten Builds überein. Das beweist nur, dass nach dem Bau nichts verändert wurde, nicht die Herkunft.

## 5. Gleicher Quelltext wie getestet

- Getestet wurde der Quelltext mit Stand Commit `b90f521`. Die Produktdateien sind seit diesem Commit unverändert, der Build vom 23.12. entstand aus diesem Stand.
- Die Tests der Phasen 1–5 liefen gegen den Quelltext, **nicht gegen die installierte exe**. Der Selbsttest des Bündels (`--selftest-security`) lief gegen die gebaute Anwendung: `network_failures: []`, `importable: []`, Netzsperre aktiv, Dienst im AppContainer mit blockiertem Netz (Fehler 10013).
- **Nicht durchgeführt:** Funktions- und Regressionstests gegen die gebaute exe.

## 6. Reproduzierbarkeit

Zwei aufeinanderfolgende Builds desselben Quelltexts: **143 von 149 Dateien bitgleich.** Verschieden sind `PDF-Editor.exe`, `PDF-Editor-Dienst/PDF-Editor-Dienst.exe`, beide `base_library.zip` und beide `dll-positivliste.json`. Ursache nicht untersucht (typisch: Zeitstempel in PyInstaller-Archiven). **Der Build ist nicht reproduzierbar**, also kann niemand unabhängig nachbauen und die Hashes vergleichen. SBOM-Komponenten sind identisch.

## 7. Windows-Installation (Sandbox-Test)

Eine saubere Windows-11-Umgebung stand nur als Windows Sandbox zur Verfügung (kein Netzwerk, Wegwerf-Benutzer).

**Lauf 1 (einziger, der Ausgaben lieferte):** Windows 11 Enterprise 26100, Benutzer `WDAGUtilityAccount`, kein aktiver Netzwerkadapter. Die Prüfsummen beider Installer stimmten, beide `NotSigned`. **Beim Start von `PDF-Editor-Setup-2.0.2.exe` meldete Windows: «Eine Anwendungssteuerungsrichtlinie hat diese Datei blockiert».** Welche Richtlinie das war (Smart App Control oder eine WDAC-Richtlinie), wurde nicht festgestellt.

**Läufe 2–4** (mit Diagnose und ein minimaler Test) erzeugten gar keine Ausgabe; Ursache unbekannt (möglicherweise Verbindung des Sandbox-Clients zu meiner nicht interaktiven Sitzung). Alle von mir gestarteten Sandbox-Prozesse sind beendet.

Folgen:
- **Nicht getestet:** Neuinstallation, Start nach Installation, Sandbox-Aktivierung nach Installation, Öffnen/Bearbeiten/Speichern im installierten Programm, Upgrade von 2.0.2, Erhalt der Sicherheitskonfiguration, Deinstallation, Rückstände in Dateien und Registry.
- **Befund (hoch für die Veröffentlichung, kein Programmfehler):** Ein unsigniertes Setup wird auf Systemen mit Anwendungssteuerung blockiert, also von Benutzern nicht installierbar sein. Ohne Zertifikat ist das kein veröffentlichungsfähiges Windows-Produkt.
- Dein installiertes PDF Editor 2.0.2 (pro Benutzer, `%LOCALAPPDATA%\Programs\PDF Editor`) wurde **nicht angefasst**. Ein Installer 2.1.2 auf dem Host würde es überschreiben (gleiche AppId); das habe ich nicht getan.
- Aus der Quelle gelesen (nicht ausgeführt): `setup.iss` hat `PrivilegesRequired=admin` mit Auswahldialog, `UsePreviousAppDir=yes`, Rechte `S-1-15-2-1` (nur lesen/ausführen) auf dem Programmordner, `--remove-sandbox-profile` bei der Deinstallation, Rückfrage bei Downgrade und die Frage nach dem Löschen von Benutzerdaten.

## 8. Linux-Pakete

- `build_linux.py` erzeugt `PDF-Editor-<v>-linux-<arch>.tar.gz` mit `SHA256SUMS` und optionaler `ssh-keygen`-Signatur. **Es wurde kein Paket gebaut oder installiert**: Der Selbsttest des Linux-Builds braucht die vollständige Sandbox, die unter WSL2 nicht startet (`WSL2_LINUX_TEST_REPORT_2.1.2.md`, Abschnitt 4). Zudem enthält das Linux-Engine-Wheel PDFED-003 nicht und müsste neu gebaut werden.
- **Aus `packaging/linux/install.sh` gelesen (nicht ausgeführt), Schwächen:**
  1. `SHA256SUMS` liegt im selben Archiv wie die Dateien: Schutz vor Beschädigung, nicht vor Manipulation.
  2. Die Signatur wird nur geprüft, wenn `SHA256SUMS.sig` vorhanden **und** `PDFEDITOR_SIGN_ALLOWED` gesetzt ist. Ist die Datei da, die Variable nicht, kommt nur der Hinweis «Signatur NICHT geprüft». Fehlt die Signatur, gibt es keine Warnung.
  3. `DEST=${PDFEDITOR_ZIEL:-/opt/pdf-editor}`, danach ungeschütztes `rm -rf "$DEST"`: eine falsch gesetzte Variable löscht einen beliebigen Ordner.
  4. Kein Deinstallationsskript, kein Rollback.
- Das AppArmor-Profil wird installiert, wenn `/etc/apparmor.d` existiert (nötig ab Ubuntu 23.10). Unterstützt laut README: Linux x86_64 (cgroup v2, Wayland empfohlen) und NixOS (Flake). Eine Liste «offiziell unterstützter Distributionen» gibt es nicht. **Nicht getestet:** irgendeine Distribution ausser Ubuntu 24.04 unter WSL2; NixOS; aarch64.
- Diese Schwächen wurden **nicht behoben** (Phase 6 fordert Prüfung, und Änderungen an Installation und Sicherheitslogik brauchen deine Freigabe).

## 9. Update-System

- Das Programm hat **keine Update-Funktion** und verbindet sich nie mit dem Netz. Updates sind manuell: neuen Installer laden und ausführen. Die einzigen Netzwerkzugriffe liegen im Bauwerkzeug (`update_check.py`: pypi.org, github.com; `cve_check.py`: pypi.org, api.osv.dev) und sind abschaltbar.
- Damit gilt: ein heruntergeladener Installer ist **nur durch die SHA-256-Datei** geschützt (siehe Abschnitt 4), nicht durch Signatur. «Erfolgreicher Download» bedeutet hier nicht «vertrauenswürdig», und es gibt keine technische Prüfung, die das erzwingt.
- **Rollback:** nicht vorhanden. Der Installer fragt bei einer älteren Version nach (Downgrade-Rückfrage), mehr nicht.
- Tests mit manipulierten oder unterbrochenen Updates sind **nicht anwendbar** (keine Funktion) beziehungsweise **nicht durchgeführt** (Installer-Verhalten bei abgebrochenem Setup).

## 10. Plattformkompatibilität

| Plattform | Stand |
|---|---|
| Windows 11 (Quelltext und Bündel) | getestet: 1104/1104 Prüfungen, 0 fehlgeschlagen, 13 übersprungen (`run_all.py`, 23.12.2026) |
| Windows 11 (installiertes Paket, Upgrade, Deinstallation) | **nicht getestet** |
| Windows 10 | im README genannt, **nicht getestet** |
| Linux x86_64 | nur Teilprüfungen unter WSL2; Dienst startet nicht; **kein Paket** |
| Linux aarch64, NixOS | **nicht getestet** |

## 11. Offene Fehler und Risiken

| # | Befund | Priorität |
|---|---|---|
| R-1 | Installer und Programm nicht signiert; im Sandbox-Test von der Anwendungssteuerung blockiert | **hoch** (Release-Blocker) |
| R-2 | Installation, Upgrade, Deinstallation, Rückstände nie praktisch getestet | **hoch** (Release-Blocker, Kriterium 5 der Spezifikation) |
| R-3 | Linux-Dienst startet unter WSL2 nicht (`sandbox.py:1645`, nicht rekursives Einbinden); echte Linux-Isolation unbewiesen | **hoch** (Release-Blocker, Kriterien 6/7) |
| R-4 | Kein Linux-Paket gebaut oder installiert; NixOS und aarch64 ungetestet | **hoch** (Release-Blocker) |
| R-5 | 16 KI-Bewertungen im CVE-Bericht nicht bestätigt | **hoch** (blockiert `--release`) |
| R-6 | LPAC ist eingebaut, aber ausgeschaltet (`LPAC_ENABLED = False`). Laufzeittest 23.12.2026 (Abschnitt 14): LPAC lässt sich auf diesem Windows nicht einschalten, Wirkung nicht nachweisbar | mittel (offen, Schalter bleibt AUS) |
| R-7 | `install.sh`: Signatur optional, kein Schutz für `rm -rf`, kein Deinstallationsskript | mittel |
| R-8 | Builds nicht bitweise reproduzierbar (6 von 149 Dateien) | niedrig bis mittel |
| R-9 | Nicht erklärter einmaliger Fehlschlag von `functional_audit_test` (9 Fehler bei stark ausgelastetem Rechner; zweimal nicht reproduzierbar) | mittel |
| R-10 | Linux-Engine-Wheel ohne PDFED-003 | mittel |
| R-11 | Ein Update ist nur durch eine Prüfsumme geschützt; kein Rollback | mittel |

## 12. Release-Empfehlung

**NICHT FREIGEGEBEN.** Nicht erfüllt sind unter anderem Kriterium 5 (Windows-11-Sandbox praktisch getestet, soweit die Installation betroffen ist), 6 und 7 (Linux mit cgroup v2 am echten Dienst, NixOS), 8 (Abhängigkeitsbewertungen unbestätigt) und 3 (Build-Prüfung für Linux). Wegen R-1 bis R-5 darf keine Freigabe empfohlen werden.

Nächste Schritte in dieser Reihenfolge:
1. Codesignierungs-Zertifikat beschaffen, Installer und Programme signieren, Installation auf einer sauberen Windows-11-VM mit Anwendungssteuerung wiederholen (Installation, Upgrade von 2.0.2, Deinstallation, Rückstände).
2. Das Einbinden der Systemordner in `sandbox.py` so ändern, dass Untermounts keinen Dienststart verhindern, mit Test und Prüfung der Rechte.
3. Auf einem nativen Linux (x86_64) bauen, installieren und alle Dienst-Tests laufen lassen; danach NixOS und aarch64.
4. `install.sh` härten und die 16 CVE-Bewertungen einzeln bestätigen oder widerlegen.

## 13. Belege

- Build-Protokoll: `docs/nachweise/2.1.2/rc-build-windows-2026-12-23.log`
- Sandbox-Lauf 1: `docs/nachweise/2.1.2/sandbox-lauf1-progress.txt`, `sandbox-lauf1-ergebnis.json`
- Gesamtlauf Windows: `docs/nachweise/2.1.2/run_all-windows11-phase5-2026-12-23.log`
- WSL2: `docs/nachweise/2.1.2/wsl2/` und `docs/WSL2_LINUX_TEST_REPORT_2.1.2.md`

## 14. LPAC-Laufzeittest (Windows 11 Build 26300, 23.12.2026, mit deiner Freigabe)

Vorgehen: `LPAC_ENABLED` wurde **nur im Testprozess** auf True gesetzt (Quelldatei unverändert, `git diff` leer). Der eingebaute Helfer vergab «ALLE EINGESCHRÄNKTEN ANWENDUNGSPAKETE» (S-1-15-2-2, nur Lesen/Ausführen) auf Projekt-, venv- und Python-Ordner. Danach habe ich das Recht wieder entfernt und die Testkopien gelöscht (Reste: 0).

| Test | Ergebnis |
|---|---|
| Dienst ohne LPAC (Basislauf), alle 28 Prüfungen innen und aussen, PDF öffnen | **bestanden** |
| Dienst mit LPAC, unverändertes Produkt | **fehlgeschlagen:** `GetTokenInformation(46) … Fehler 87`. `TokenIsLessPrivilegedAppContainer` (Klasse 46) ist auf diesem Windows nicht abfragbar (`STATUS_INVALID_INFO_CLASS`, auch für einen normalen Token; Klassen 45/46 nicht, 29/40/44/47/48 schon). Der Dienst startet nicht (fail-closed) |
| Dienst mit LPAC, Prüfung im Testprozess über die Token-Gruppen ersetzt | Prozess startet, **stirbt aber vor der Begrüssung mit `0xC0000022` (Zugriff verweigert)** |
| Python allein (`python.exe --version`) unter LPAC, aus drei Ordnern (Original, Kopie im Profil, Kopie in `C:\`) | **`0xC0000022`** (ohne LPAC läuft es). Alle 28 beim Start geladenen Module tragen den S-1-15-2-2-Eintrag. Ursache **nicht ermittelt** |
| Systemprogramme unter LPAC (`hostname`, `ipconfig`, `curl`, `where`, `findstr`, `whoami`) | starten und laufen normal bis zum Ende |
| Beweis, dass LPAC wirklich wirkt | **nicht erbracht.** Meine Prüfung über die Token-Gruppen war wertlos: «ALLE ANWENDUNGSPAKETE» steht auch beim normalen AppContainer nicht in `TokenGroups`. Der Test mit nach SID getrennten Dateirechten war nicht aussagekräftig, weil `CreateProcess` die Programmdatei mit dem Token des Aufrufers öffnet |

Bewertung: **LPAC ist auf diesem System weder nutzbar noch nachgewiesen.** Der Schalter bleibt aus (richtig so). Zwei Dinge müssten vor einer Aktivierung geklärt werden: eine Abfrage, die auf Windows 11 Build 26300 funktioniert (die Prüfung mit Klasse 46 ist hier nicht möglich und würde den Dienst sperren), und die Ursache von `0xC0000022` beim Start von Python (z. B. mit Process Monitor oder einem Debugger; solche Werkzeuge standen nicht zur Verfügung). Ob andere Windows-Builds sich anders verhalten, ist nicht getestet.

## 15. Nachtrag Phase 7: Stand des Quelltexts nach dem Build

Nach dem Bau des Release-Kandidaten (23.12.2026, 07:36) wurde `engine.py` geändert (Befunde N-1 bis N-3 aus `FINAL_SECURITY_AND_RELEASE_AUDIT_2.1.2.md`). **Der Kandidat in `output/` (SHA-256 `54b821ff…9221`) entspricht dem aktuellen Quelltext nicht mehr** und ist damit für eine Veröffentlichung ungeeignet. Vor einer Freigabe: neu bauen, Hashes und Dateiliste neu erzeugen, die Windows-Tests gegen den neuen Stand wiederholen. Der Abschnitt 5 («Gleicher Quelltext wie getestet») gilt nur für den Stand vor dieser Änderung.

