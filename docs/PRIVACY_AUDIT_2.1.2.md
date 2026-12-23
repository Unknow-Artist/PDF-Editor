# Datenschutz-, Netzwerk- und Systemzugriffs-Prüfung – PDF Editor 2.1.2 (Phase 4)

Stand: 22.12.2026, Windows 11 Pro 10.0.26300. Status der Version bleibt **NICHT FREIGEGEBEN** (siehe `SECURITY_AUDIT_2.1.2_FINAL.md`).

Jede Aussage trägt eine von drei Kennzeichnungen:

- **[Quelltext]** im Quellcode gefunden oder ausgeschlossen (gelesen, nicht ausgeführt)
- **[beobachtet]** tatsächlich gemessen (mit Datum, Werkzeug, Dauer)
- **[nicht getestet]** weder gelesen noch gemessen

**Das Programm ist nicht als «vollständig offline» bewiesen.** Beobachtet wurden Programmstart und das Öffnen einer PDF über 24 Sekunden (siehe 7). Speichern, Export, Schwärzung, Deinstallation und Linux wurden nicht beobachtet.

## 1. Netzwerkverbindungen

### 1.1 Fertiges Programm (PDF-Editor.exe und PDF-Dienst)

| Frage | Befund |
|---|---|
| Update-Prüfung, Lizenzprüfung, Telemetrie, Fehlerberichte, Online-APIs, Plugins | **[Quelltext]** Keine. `update_check.py` und `cve_check.py` sind Werkzeuge für den Bau und stehen nicht im Programm (`update_check.py`, Kopf: «NICHT Teil des Programms»). Die Dateiliste des Windows-Baus enthält beide nicht (`docs/nachweise/2.1.2/PDF-Editor-2.1.2-dateien.txt`, 0 Treffer für `update_check`, `cve_check`, `urllib`, `ssl`, `QtNetwork`, `http`). |
| Netzwerkmodule im gebauten Programm | **[beobachtet]** `dist\PDF-Editor\PDF-Editor.exe --selftest-security` (22.12.2026): `network_failures: []`, `forbidden_loaded: []`, `importable: []` (ssl, http.client, urllib.request, ftplib, smtplib, QtNetwork nicht importierbar), `builtin_network: []`. |
| Netzwerksperre im Programm | **[Quelltext + beobachtet]** `security.py` sperrt Python- und C-Ebene (`socket.connect`, `getaddrinfo`, `urllib` usw.); der Selbsttest bestätigt «Netzwerksperre im Programm: aktiv». |
| PDF-Dienst | **[beobachtet]** AppContainer ohne Fähigkeiten; «Netzwerk vom Betriebssystem gesperrt (Fehler 10013)» im Selbsttest des gebauten Programms. |
| Verbindungen beim Start, DNS, Hintergrundverbindungen | **[beobachtet]** 24 s lang alle 2 s: Prozessbaum der App (4 Prozesse, davon der PDF-Dienst als Kind) hatte **0 TCP- und 0 UDP-Endpunkte**; **keine neuen DNS-Cache-Einträge**. Einschränkung: Stichproben alle 2 s, keine Paketaufzeichnung; sehr kurze Verbindungen wären nicht aufgefallen. |
| Öffnet das Programm Links oder Programme? | **[Quelltext]** Kein `openUrl`, `webbrowser`, `startfile`, `shell=True`, `os.system`, `ShellExecute` (geprüft von `hardening_test`). |

### 1.2 Nur beim Bauen oder von Hand (Entwicklungswerkzeuge, nicht im Programm)

| Zweck | Auslöser | Ziel | Übertragen | Abschaltbar |
|---|---|---|---|---|
| Neuere Versionen melden | `build.py` bzw. `updates.bat` | `pypi.org` (JSON), `github.com` (`git ls-remote`, nur Tags) | Paketnamen in der URL; Header `User-Agent: pdf-editor-update-check` | `--no-update-check` |
| Sicherheitslücken der Bestandteile | `build.py`, `cve_check.py` | `pypi.org`, `api.osv.dev` | Paketname und Version bzw. Commit-Hash der nativen Bestandteile; `User-Agent: pdf-editor-cve-check` | `--cve-offline` (gilt als UNVOLLSTÄNDIG) |
| Engine bauen | `tools/build_pymupdf.py` | MuPDF-Quellen (sdist, Git) | nur Download | nur beim Engine-Bau |
| Abhängigkeiten, Inno Setup | `build.py` | `pip` / `winget` | siehe Werkzeuge | winget nur nach Rückfrage (`build.py:1207`) |

Weder Dokumentinhalte noch Benutzerdaten werden dabei übertragen **[Quelltext]**. Die Anfragen enthalten Namen und Versionen öffentlicher Bestandteile.

## 2. Dateisystem und Registry

| Ort | Inhalt | Anlass | Kennzeichnung |
|---|---|---|---|
| `HKCU\Software\Timo\PDF Editor` (Windows), `~/.config` (Linux, QSettings) | `theme`, `recent` (bis 10 Pfade), `protected_always`, `hl_width`, `quick_scripts`, Farben | Einstellungen | **[beobachtet]** Werte: theme, recent, protected_always, hl_width, quick_scripts |
| `%APPDATA%\Timo\PDF Editor\check_*.png` | Häkchen-Bild für das Design | `theme.py:133` | **[beobachtet]** 2 Dateien (354 und 591 Byte) |
| Ordner der gespeicherten PDF: `.~pdfeditor-XXXXXXXX.tmp` (POSIX: `.d`) | Zwischendatei beim Speichern | `security.py` (`_temp_name`) | **[Quelltext]**; Reste nach Absturz werden nach 15 Minuten beim nächsten Speichern/Öffnen im selben Ordner gelöscht (`cleanup_stale_temp`, nur genaues Namensmuster) |
| `%LOCALAPPDATA%\Packages\timo.pdfeditor.pdfservice` | privater Speicher des Dienst-AppContainers | Sandbox | **[Quelltext]** (Deinstallation löscht ihn auf Wunsch) |
| Autostart (`HKCU\...\Run`), geplante Aufgaben, Dienste | – | – | **[beobachtet]** keine PDF-Editor-Einträge (Aufgaben: 0, Dienste: 0). Im Run-Schlüssel stehen Opera GX, Spotify, Discord; sie kamen in die Trefferliste nur, weil der Pfad den Benutzernamen enthält. **[Quelltext]** Installer und Programm schreiben nichts in Autostart (`hardening_test`). |
| Registry schreiben | – | – | **[Quelltext]** `winreg` wird nur lesend verwendet (Schriften, Inno-Version); `QSettings` schreibt nur die Einstellungen oben |
| Installer: `PrivilegesRequired=admin` | App Paths, «Öffnen mit»-Einträge | Installation | **[Quelltext]** nur diese Schlüssel, mit `uninsdeletekey` |

Der Dienst hat unter Windows keinen Zugriff auf Benutzerdateien, Benutzerprofil, Programmordner oder Netz **[beobachtet]** (Selbsttest: «Benutzerdatei nicht lesbar», «Benutzerordner nicht schreibbar», «Programmordner nicht schreibbar», «Benutzerprofil nicht auflistbar»: Zugriff verweigert).

## 3. Temporäre Dateien und sensible Daten

- **Protokolldateien:** **[Quelltext]** Das Programm schreibt keine Logdatei und verwendet kein `logging`. Der Ausnahme-Handler zeigt dem Benutzer nur die Fehlerart («Fehlertexte könnten Dokumentinhalte enthalten», `pdf_editor.py:~4833`); der Traceback geht nur auf stderr, das im fertigen Fenster-Programm nicht sichtbar ist.
- **Zwischendateien beim Speichern** liegen im Zielordner. Sie enthalten das gespeicherte Dokument, nicht mehr als die Zieldatei selbst. Reste nach einem Absturz bleiben bis zum nächsten Speichern oder Öffnen in diesem Ordner liegen (bis zu 15 Minuten Mindestalter) **[Quelltext]**; **[nicht getestet]** wurde ein erzwungener Absturz während des Speicherns.
- **Beobachtet:** Nach 24 s Start und Öffnen entstand **kein neuer Eintrag in `%TEMP%`** und keine neue Datei in `%APPDATA%\Timo`.
- **Vorschaubilder, Passwörter:** **[Quelltext]** Vorschaubilder (`ThumbList`) sind Symbole im Arbeitsspeicher; es gibt keinen Plattencache (Suche nach `cache_dir`, `diskcache`, `.cache` ohne Treffer). Das Öffnungspasswort steht nur im Attribut `open_password` im Arbeitsspeicher; unter den gespeicherten Einstellungen gibt es keinen Passwortschlüssel (siehe 2). **[nicht getestet]:** ob das Passwort nach dem Schliessen des Dokuments aus dem Speicher verschwindet.
- **Undo/Redo:** liegt im Arbeitsspeicher; die Prüfung, dass geschwärzte Inhalte dort nicht überleben, steht in `SECURITY_AUDIT_2.1.2_PHASE3.md`.

## 4. Zwischenablage und Hintergrundprozesse

- **Zwischenablage:** **[Quelltext]** Schreibzugriff nur durch Benutzeraktion (Kopieren: `pdf_editor.py:3750`, `3758`); Lesen nur beim Einfügen (`4197`, `4241`, `clipimg.py`). Keine Überwachung: kein `dataChanged` und keine Verbindung auf Änderungen der Zwischenablage (Suche ohne Treffer).
- **Kindprozesse:** **[beobachtet]** Während des Laufs: Startprogramm der venv, die App, der PDF-Dienst und `conhost.exe` (nur wegen des Startprogramms der Entwicklungsumgebung, nicht im gebauten Programm). Nach dem Beenden der App durch mich: **0 übrig gebliebene Kindprozesse**. Der gebaute Dienst darf keine weiteren Prozesse starten (Selbsttest: «Keine Kindprozesse», Job-Limit 1).
- **Persistenz:** keine (siehe 2).

## 5. Datenschutzfreundliche Konfiguration

- Es gibt im Programm keine Telemetrie und keine Online-Funktion, daher auch nichts abzuschalten oder zu bestätigen.
- «Zuletzt geöffnet» ist **standardmässig an** (`remember_recent`, Standard «true»), speichert bis zu 10 **vollständige Dateipfade** in der Registry und ist ausschaltbar; «Liste leeren» ist vorhanden (`dialogs.py:1126–1175`, `pdf_editor.py:2434`). Das Deinstallationsprogramm entfernt den Schlüssel auf Wunsch (`setup.iss:196`). Das ist ein Datenschutz-Hinweis, kein Fehler. Eine Änderung des Standards habe ich nicht vorgenommen, weil das eine Produktentscheidung ist.

## 6. Gefundene Probleme und Änderungen

| Nr. | Befund | Schwere | Datei / Funktion | Änderung | Test / Ergebnis |
|---|---|---|---|---|---|
| P-1 | **Der Prüfstand schrieb in die echte Registry des Benutzers.** `architecture_test.py` startete `pdf_editor` in einem Unterprozess ohne die Einstellungs-Isolierung; die Test-PDFs (`arch.pdf`, `arch_out.pdf` in `%TEMP%`) landeten in «Zuletzt geöffnet» des Benutzers. **[beobachtet]** In der Registry standen 8 solcher Einträge. | niedrig (nur Prüfstand, kein Produktcode) | `tests/architecture_test.py`, Unterprozess-Code in Abschnitt B | Im Unterprozess wird `QSettings` vor dem Import von `pdf_editor` auf eine INI-Datei im Temp-Ordner umgeleitet. `testsupport` wird bewusst **nicht** importiert, weil es die Geschützte Ansicht abschaltet (ein erster Versuch damit liess `Geschützte Ansicht (2.0.2): Datei aus dem Temp-Ordner` fehlschlagen und wurde verworfen). | **[beobachtet]** `architecture_test` 29/29 bestanden; Registry-Wert `recent` vor und nach dem Lauf identisch. |
| P-2 | «Zuletzt geöffnet» speichert Klartext-Pfade, standardmässig an. | Hinweis | `pdf_editor.py:2410–2420` | keine (Produktentscheidung) | – |
| P-3 | Zwischendatei beim Speichern kann nach Absturz bis zur nächsten Aufräumung im Zielordner liegen. | niedrig | `security.py` | keine | [nicht getestet] |

Die bereits in der Registry stehenden `arch`-Einträge sind Daten des Benutzers; ich habe sie **nicht** gelöscht. Sie lassen sich im Programm über «Liste leeren» entfernen.

Mein eigener Testlauf hat die Beispiel-PDF vorübergehend in «Zuletzt geöffnet» eingetragen (normales Verhalten). Ich habe den Zustand aus der vorher gesicherten Registry-Datei wiederhergestellt und geprüft: Eintrag weg, 10 Einträge wie vorher.

## 7. Durchgeführte Beobachtungen (Windows 11)

| Test | Werkzeug | Ergebnis |
|---|---|---|
| Programmstart und Öffnen einer lokalen PDF, 24 s | PowerShell: `Get-NetTCPConnection`, `Get-NetUDPEndpoint`, `Get-DnsClientCache`, Prozessbaum, Vergleich von `%TEMP%`, Registry | 0 TCP, 0 UDP, keine neuen DNS-Einträge, keine neuen Temp-Einträge; Registry nur «zuletzt geöffnet» ergänzt |
| Programmende | Beenden des von mir gestarteten Prozesses | 0 übrige Kindprozesse |
| Selbsttest des gebauten Programms | `PDF-Editor.exe --selftest-security` | Netzmodule nicht importierbar, Netzwerksperre aktiv, Dienst im AppContainer, siehe 1.1 |
| Autostart, Aufgaben, Dienste | Registry, `Get-ScheduledTask`, `Get-Service` | keine PDF-Editor-Einträge |

Die Beobachtung lief mit der Quellversion (`.venv`, `QT_QPA_PLATFORM=offscreen`), nicht mit dem installierten Programm; das gebaute Programm wurde nur über seinen Selbsttest geprüft.

## 8. Nicht getestet

- Process Monitor, Sysmon, Windows-Firewall-Protokoll, Wireshark oder eine andere Paketaufzeichnung: **nicht eingesetzt**. Die Aussage «keine Verbindung» stützt sich auf Stichproben (alle 2 s) plus den Quellcode.
- Speichern, Speichern unter, Export, Schwärzen, Update-Prüfung (gibt es im Programm nicht) und erzwungener Absturz: **nicht beobachtet**.
- Installation und **Deinstallation** (kein Installer gebaut, `--no-installer`): nur der Skript-Text gelesen.
- Betrieb ohne Internetverbindung (Netzwerkadapter getrennt): **nicht getestet**; der Test lief mit bestehender Verbindung, das Programm hat dabei keine Verbindung aufgebaut.
- **Linux:** Netzwerk, Dateien und `strace` nicht beobachtet. Der PDF-Dienst startet unter WSL2 nicht (siehe `WSL2_LINUX_TEST_REPORT_2.1.2.md`, sobald vorhanden), daher gibt es keinen Linux-Laufzeitnachweis.
- Passwort-Ablage verschlüsselter PDFs und Verhalten der Zwischenablage unter Linux (Wayland/X11).

## 9. Bewertung

Nach dem Quellcode und den Beobachtungen oben baut das Programm keine Netzwerkverbindung auf und hinterlässt unter Windows keine Persistenz. Als **«vollständig offline bewiesen»** gilt es damit **nicht**, weil Speichern, Export, Schwärzen, Linux und die Deinstallation nicht beobachtet wurden und keine Paketaufzeichnung vorliegt.

Geändert wurde nur der Prüfstand (P-1). Am Produktcode habe ich in dieser Phase nichts geändert.
