# Changelog PDF Editor

Ältere Versionen: `docs/AENDERUNGEN_*.md`.


## 2.2.0 – Vorabversion, Stand 24.12.2026 (NICHT FREIGEGEBEN)

**Vorabversion:** Setup nicht signiert, Sicherheitsfreigabe offen (siehe `docs/RELEASE_NOTES_2.2.0.md` und `RELEASE_CHECKLIST.md`). Neue Funktionen auf dem Stand von 2.1.2; die Sicherheitsnachweise von 2.1.2 gelten für diese Version nicht automatisch.

### Oberfläche
- **Sieben Oberflächen** (Ansicht → Oberfläche, oder Einstellungen mit Strg+,): Klassisch (bisher), Zwei Werkzeugleisten oben, Büro-Leiste mit Reitern, Werkzeugleiste links + Eigenschaften, Kompakt mit Befehlssuche (Strg+K), Pillen – Limette, Pillen – Rosa. Jede gibt es hell und dunkel (Farbmodus: Wie Windows / Hell / Dunkel). Die Wahl wird gespeichert; «Alle Daten löschen» setzt auf Klassisch zurück.
- **Suche in der Leiste:** Das Suchfeld öffnet an Ort und Stelle (es deckt das geschlossene Feld ab, Elemente darunter werden ausgeblendet); die Trefferliste hat die Breite des Feldes. Nach Klick, Enter oder Esc auf einen Treffer geht der Fokus ins Dokument, nicht in das Feld «Linienstärke».
- **Verkleinern des Fensters:** Die Pillen-Designs weichen aus (Zoom und Farbe rücken zusammen hoch, die Seiten-Leiste liegt nicht über dem Dokument, der Dateiname wird mit «…» gekürzt). Die Werkzeugleisten von Klassisch, Zwei Werkzeugleisten und den Pillen legen Werkzeuge, die nicht mehr passen, in ein gut sichtbares Menü «⋯» am rechten Ende; das aktive Werkzeug bleibt sichtbar. Mindestbreite und Mindesthöhe werden aus dem Inhalt berechnet.
- **Werkzeugleiste links + Eigenschaften:** Das Dokument ist immer mindestens 400 px breit. Reicht der Platz nicht, klappen zuerst die Eigenschaften (rechts), dann die Seitenleiste automatisch ein; ein sichtbarer Pfeil holt sie zurück, und bei genug Platz kommen sie von selbst wieder. Vom Benutzer ausgeblendete Bereiche bleiben aus; das automatische Einklappen wird nicht gespeichert.
- Strichsymbole der Designs werden mit QPainter gezeichnet (kein SVG-Leser, Qt SVG bleibt ausgeschlossen). Das Fenster wird beim Start auf den nutzbaren Bildschirm begrenzt.
- Seitenleiste: Mindestbreite 270 px, nicht auf 0 px ziehbar, Tabs mit Überlauf-Pfeilen, Anzeigen/F4 stellt die Breite wieder her; die Auswahl umrahmt nur die Seite. Ein «+» in der Seiten-Pille ohne Dokument legt eine leere Seite an. Die Statusleiste kürzt lange Hinweise immer mit «…».
- **Neues Programm-Logo** (Fenster, `icon.ico`, Linux-Symbol); als PNG eingebettet, gelesen mit dem eingebauten PNG-Leser von Qt (keine Bildformat-Plugins).
- Programm startet maximiert.

### Tastenkürzel
- **Selber festlegen** (Hilfe → Tastenkürzel, oder Einstellungen → «Tastenkürzel…»): auf die Taste klicken (oder Enter auf der Zeile) und die neue Kombination drücken; Rücktaste entfernt sie, Esc bricht ab. Ist sie vergeben, wird nachgefragt. Einzeln (Rechtsklick) oder alle zurücksetzen. Gilt sofort in allen Fenstern und wird gespeichert.
- Die Tabelle zeigt jetzt jeden Befehl in einer eigenen Zeile, auch Befehle ohne Kürzel. Die Standardkürzel sind unverändert.
- Reserviert bleiben Esc, Enter, Tab, Leertaste, Alt+F4, die Alt-Buchstaben der Menüs, Strg+Alt (AltGr) sowie Pfeiltasten, Plus und Minus ohne Strg (sie bewegen ausgewählte Objekte).
- Jeder fertige Stempel hat eine eigene Zeile und kann ein Kürzel bekommen (ab Werk keines).
- Korrigiert: Auf Englisch kam aus dem Menü trotzdem ein deutscher Stempel ins PDF.

### Text bearbeiten
- Änderungen innerhalb einer Zeile ersetzen nur die geänderten Zeichen: Schrift, Grösse, Farbe, Fett/Kursiv und Position des Übrigen bleiben, die Schrift des PDFs wird wiederverwendet, der alte Text wird entfernt. Geht das nicht sicher (fehlende Zeichen, kein Platz, mehrere Zeilen), wird der Grund genannt und das bisherige Verfahren angeboten.
- Fehlen Zeichen in der Schrift des PDFs, wird das geänderte Stück in der gleichnamigen (sonst ähnlichsten) installierten Schrift gesetzt; vorher werden die fehlenden Zeichen und die Ersatzschrift genannt.
- Vorschau: Beim Tippen im Bearbeiten-Fenster zeigt die Seite die Änderung an der echten Stelle; «Abbrechen» verwirft sie.
- Längerer Text: Passt er nicht in die Zeile, wird ab der geänderten Stelle im selben Absatz umbrochen, sofern dafür Platz frei ist. Sonst wird gefragt, ob die Schrift dieser Zeile verkleinert werden soll; nichts wird überdeckt oder von selbst verkleinert.
- «Übernehmen» ohne Änderung lässt das PDF unverändert (bisher wurde der Absatz neu gesetzt).
- Gedrehter Text, Blocksatz und ungewöhnlich kodierte Schrift: Hinweis mit Rückfrage, bevor das bisherige Verfahren etwas verändert.
- Korrigiert: «Text auswählen & kopieren» stand im Menü als «_kopieren».

### Sprache
- **Deutsch oder Englisch** (Einstellungen → Sprache, gilt nach Neustart). Übersetzt werden Menüs, Leisten, Hinweise, Dialoge, die Sicherheitsanzeige und der Schwärzungsbericht; Dokumentinhalte bleiben unverändert. Die Übersetzungstabelle liegt in `theme.py`. In allen sieben Oberflächen steht auf Englisch kein deutsches Wort mehr (`tests/english_test.py`).

### Korrekturen (Vorabversion)
- **Werkzeugleiste links, Mindestbreite:** Im Eigenschaften-Bereich stand nur «Page 1 /». Seite und Gesamtzahl («Seite 1 / 2», «Seite 120 / 250») sind jetzt immer ganz sichtbar.
- **Schwärzungsbericht auf Englisch:** Alle Zeilen sind englisch, auch die mit Zahlen und die Warnfälle («Nicht geprüft», gefundene Reste, Meldungen des PDF-Dienstes). Der deutsche Text ist unverändert.
- **Statusleiste «Geprüft» / «Verified» und Warnfarben:** Kontrast mindestens 4,5:1 zum Untergrund, hell und dunkel, in allen sieben Oberflächen (im dunklen Modus ein helleres Grün).
- **Seitenleiste:** Nach dem Wechsel der Oberfläche ist die aktive Seite sofort markiert. Beim Scrollen wird die Fläche ganz neu gezeichnet, die Markierung wird nicht mehr unten abgeschnitten.
- **Englisch «Untitled»:** Die Titelleiste und die Meldungen zum Speichern zeigen «Untitled» statt «Unbenannt».
- **Direkt eingegebener Text** springt beim Beenden der Eingabe nicht mehr (vorher um 3 pt mal Zoom nach rechts unten); Abweichung höchstens 1 px bei 100 % und 200 % Zoom.
- **Englische Oberfläche:** In der Schriftliste steht «Sans serif (Arial)» (deutsch «Serifenlos (Arial)»), die Knöpfe heißen B und I (deutsch F und K), der Dateivorschlag beim Speichern ist «Document.pdf» (deutsch «Dokument.pdf»). Übersetzt wird nur die Anzeige; gespeichert wird weiterhin der gleiche Schriftname (`sans`, `serif`, `mono`). Auch der Name des Druckauftrags ist übersetzt.
- **Text bearbeiten – einzeiliger Text wächst mit:** Wird ein einzeiliger Text (Textblock oder Textfeld) beim Bearbeiten länger, wächst das Feld nach rechts, höchstens bis zum Seitenrand (6 pt Abstand) oder bis 4 pt vor dem nächsten Inhalt in derselben Zeile (Text, Bild, Anmerkung); erst dann wird umbrochen. Mehrzeilige Absätze behalten ihre Breite. Linien und Rahmen zählen nicht als Inhalt.
- **«Text einfügen» (N), Text ohne Umbruch:** Neu geschriebener Text (Dialog und direktes Tippen) und im Dialog bearbeiteter Text läuft nicht mehr über Bilder, anderen Text oder den rechten Seitenrand hinaus. Er wächst nach rechts bis zum nächsten Inhalt oder Seitenrand und bricht dann um (mindestens etwa 6 Zeichen breit). Selbst gesetzte Zeilenumbrüche bleiben erhalten. Passt der Text, bleibt er ein Feld ohne Umbruch. Gilt auch auf gedrehten Seiten. Die Vorschau beim Tippen läuft weiter in einer Zeile; umbrochen wird beim Beenden der Eingabe. Dazu bekommen die Dienstbefehle `box_create` und `box_replace` das optionale Feld `grow`.
- **Datenverlust behoben – Bild schwärzen, dann «Dokument bereinigen»:** Wurde ein eingefügtes Bild teilweise geschwärzt und danach das Dokument bereinigt (Standardoptionen), verschwand das ganze Bild, auch in der gespeicherten Datei. Ursache (an der Engine MuPDF 1.28.7 nachgewiesen): `drop_null_keys()` in `engine.py` schrieb Objekte mit «null»-Schlüssel (das Formular-Objekt des Bildes trägt `/PDFEditorBox null`) mit `update_object()` neu; bei einem Objekt mit Datenstrom, das aus der Datei geladen wurde (so ist jedes Objekt nach dem Zwischenspeichern der Bearbeitung), verwirft MuPDF dabei den Datenstrom – der Zeichenbefehl des Bildes war weg. Jetzt bleibt der Datenstrom erhalten; geht er doch verloren, bricht die Bereinigung ab und der letzte Stand bleibt (kein stiller Verlust). Geprüft für eingefügtes Bild, normales PDF-Bild, Scan mit Texterkennungs-Schicht und Bild mit Transparenz: Pixel ausserhalb der geschwärzten Fläche unverändert, in der Fläche schwarz.
- **Fehlalarm der Vorprüfung vor dem Speichern:** Die Prüfung «Originalbild aus geschwärzter Fläche noch in der Datei» (`op_audit`) meldete das Originalbild als Rest, obwohl das Objekt nicht mehr verwendet wird und beim Speichern wegfällt. Sie prüft jetzt eine so geschriebene Kopie (alle Objekte neu geschrieben, nicht verwendete entfernt, wie beim Speichern eines geschwärzten Dokuments). Wird das Original noch anderswo verwendet (z. B. auf einer anderen Seite), bleibt die Warnung. Die Endprüfung der gespeicherten Datei ist unverändert (nicht abgeschwächt).
- **Englisch – Rückfragen und Bereinigungsmeldung:** In den Rückfragen vor dem Speichern («Textfeld-Daten», «Originalbild aus geschwärzter Fläche», «Objekt 7», «Seitentext») und in der ganzen Meldung nach «Dokument bereinigen» («Entfernt: …», «NICHT bestätigt: …») stand noch Deutsch. Übersetzt wird mit `theme.tr_report()`; die geschwärzten Begriffe selbst (Dokumentinhalt) bleiben unverändert, «Links» (Verknüpfungen) bleibt «Links». Deutsch ist unverändert.
- `pill_test` unter Windows mit 150 % Skalierung: Der Test vermischte logische Punkte und Bildpunkte und schlug nur dort fehl; die Messung ist jetzt skalierungsfest. Am Programm war nichts zu ändern (Abstand oben = unten auch bei Schrift 16 pt).

### Formeln
- Matrizen (`\begin{pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|cases}` mit `&` und `\\`), Akzente (`\hat`, `\bar`, `\vec`, `\tilde`, `\dot`), Fett (`\mathbf`, `\boldsymbol`, `\bm`) und `\mathbb`. Matrizen auf 30 Zeilen und 20 Spalten begrenzt; Matrix-Klammern als dünne gezeichnete Linien.

### Tests
- Neu: `tests/design_test.py`, `tests/design_function_test.py`, `tests/language_test.py`, `tests/english_test.py`, `tests/pill_resize_test.py`, `tests/fuenf_test.py`, `tests/vorabversion_test.py`, `tests/schrift_textfeld_test.py`, `tests/ntext_umbruch_test.py`, `tests/bild_bereinigen_test.py`; erweitert: `tests/boxes_test.py`, `tests/header_test.py`; `tests/testsupport.py` misst Abstände skalierungsfest.

## 2.1.2 – 22.12.2026 (NICHT FREIGEGEBEN)

Details: `docs/AENDERUNGEN_2.1.2.md`, `docs/SECURITY_AUDIT_2.1.2.md`, `docs/SECURITY_TEST_RESULTS_2.1.2.md`.

### Sicherheit
- **Textgruppierung:** feste Grenzen für Arbeit, Speicher, Kandidaten und Zeit; NaN/∞/riesige Masse werden übergangen; eigene Textfelder werden über ein Raster ausgeschlossen. Die langsamste Angriffsform braucht 3.1 s statt über 4 min.
- **Aktive Inhalte:** `/S` als Verweis wird erkannt und entfernt; unbekannte Werte und abgeschnittene Prüfungen gelten als «nicht vollständig überprüft»; die Bereinigung meldet alle übrig gebliebenen Arten.
- **CVE-2026-82035:** Die Erkennung der Engine-Kommandozeile umfasst jetzt `__pycache__`, `.pyc`/`.pyo`, `fitz`, das PyInstaller-Archiv und das Linux-Paket.
- **Linux W^X ohne MDWE:** `noexec` für Geräte und die Wurzel; Pflichtproben für `/proc/self/mem` und `/dev/zero` (unter Linux nicht laufzeitgetestet).
- **PDF-Engine Windows:** PDFED-003. Lange Textabschnitte wachsen linear statt quadratisch.

### Fehlerbehebungen
- Windows 11: Der PDF-Dienst startet wieder (`DETACHED_PROCESS` statt `CREATE_NO_WINDOW`).
- Linux: «Speichern» überschreibt schreibgeschützte PDFs nicht mehr, sondern meldet es und verweist auf «Speichern unter…».
- Kein Fehlalarm «nicht vollständig überprüft» mehr bei PDFs mit Lesezeichen.
- Geschriebener Text lässt sich in der gespeicherten PDF korrekt suchen und kopieren (ToUnicode).
- Die Statusleiste nennt den Grund, wenn Text wegen der Schutzgrenzen nicht bearbeitbar ist.

### Tests
- Die Tests verwenden eigene Einstellungen statt der Registry; Übersprungenes zählt nie als bestanden; neu ist `v212_test.py`.
- **NixOS-Paket lauffähig (23.12.2026):** Der PDF-Dienst startete im Nix-Paket nicht, es liess sich kein PDF öffnen. Zwei Ursachen behoben: Python wollte nach dem Einrichten der Sandbox `__pycache__` anlegen (seccomp beendete den Dienst), und die Prüfung auf CVE-2026-82035 lud das Paket `fitz`, dessen Warnung den Antwortkanal störte. Die Sandbox ist unverändert streng.
- **Neu:** `nix run 'path:.#engine-bauen'` baut die gehärtete Engine unter NixOS; Linux-Engine jetzt mit PDFED-003. `nix develop` reicht die Engine-Prüfsummen an den Dienst weiter. Installationsanleitung für NixOS in der README.
- **nixpkgs 26.11 statt 25.11:** Python 3.14.10 (wie Windows), Qt 6.12.1, PySide6 6.12.0. Offene Punkte dazu in `docs/ABHAENGIGKEITEN_2.1.2.md`.
- **Nachweis:** Selbsttest des Pakets bestanden (49 innere, 32 äussere Prüfungen, cgroup v2 am echten Dienst). Alle 30 Testdateien unter NixOS mit 26.11 ausgeführt: 23 bestanden, 7 mit Fehlschlägen oder Abbruch (Umgebung ohne root, abweichende Paketversionen, Schreibschutz; `docs/nachweise/2.1.2/tests-nixos-26.11-2026-12-23.log`).
- **Danach korrigiert:** `qt_test`, `dll_test` und `nixos_vm_test` brechen unter NixOS nicht mehr ab; was root braucht, wird mit Grund übersprungen. Erneuter Gesamtlauf: 26 von 30 Dateien bestanden, 1317 Prüfungen bestanden, 10 fehlgeschlagen (abweichende Paketversionen, Nix-Paketaufbau, Start aus dem Quellordner), 17 übersprungen. Unter Windows noch nicht getestet.
- **Workflow `linux-nix.yml`:** baut die Engine zuerst und prüft die tatsächliche Ausgabe des Selbsttests (noch nicht auf GitHub gelaufen).

## 2.1.1 – 22.12.2026 (nicht freigegeben)

### Sicherheit
- **W^X unter Linux ohne MDWE gleichwertig:** seccomp sperrt das nachträgliche Ausführbarmachen von Speicher (RW → RX über `mprotect`/`pkey_mprotect`) und anonymen ausführbaren Speicher; vier Pflichtproben im Dienst; ehrliche Meldung ohne MDWE.
- **Verkettete Aktionen (`/Next`)** werden vollständig erkannt und beim Bereinigen entfernt (vorher blieb z. B. JavaScript hinter einem harmlosen Sprung erhalten).
- **CVE-2026-82035 (PyMuPDF):** Kommandozeile der Engine nicht mehr im Programm, Pflichtprüfung im Dienst.
- **CVE-Liste:** KI-gestützte Bewertungen brauchen die Bestätigung des Inhabers (auch für Python-Pakete); der Release ist bis dahin blockiert.

### Stabilität
- Textgruppierung ohne quadratische Laufzeit (50'000 Textteile: 1 s statt ~10 min), Obergrenzen; Seiteninformation robust bei zerstückeltem Text.
- Seitentext direkt unter einem eigenen Textfeld wieder bearbeitbar.

### Sonstiges
- `TAB_EM` zentral in `fonts.py`; neue Tests (`wx_test`, `cve_82035_test`, `textblocks_perf_test`, `malicious_pdf_test`).
- Details: `docs/AENDERUNGEN_2.1.1.md`, `docs/SECURITY_AUDIT_2.1.1.md`.

## 2.1.0 – 14.12.2026 (Linux/NixOS, gehärtete Dienst-Sandbox – **nicht** als Release freigegeben)

Details: `docs/AENDERUNGEN_2.1.0.md`, `docs/SECURITY_LINUX_NIXOS_SANDBOX.md`. Keine Windows-Schutzmassnahme
abgeschwächt. Der Windows-Test auf der VM hat Fehler gefunden (unten unter «Behoben»). Deshalb baut `build.bat`
die Windows-Engine mit der Korrektur PDFED-002 beim nächsten Lauf automatisch neu.

### Linux und NixOS
- **Gehärtete PDF-Engine für Linux:** MuPDF 1.28.7 ohne PDF-JavaScript als `linux_x86_64`-Wheel; Lock je Plattform (`platforms."linux-x86_64"` mit Toolchain und SHA-256 jeder `.so`).
- **PDF-Dienst-Sandbox unter Linux, strenger als der AppContainer:**
  - Eigener User-, Mount-, Netz-, IPC-, UTS-, PID- und cgroup-Namensraum.
  - `pivot_root` in ein leeres tmpfs mit read-only-Binds nur des Nötigen; leeres Netz (kein Loopback).
  - Landlock; alle Capabilities abgegeben; W^X (`PR_SET_MDWE`).
  - cgroup v2 statt Job-Objekt (Speicher, Swap 0, CPU 50 %, pids).
  - **seccomp-bpf-Positivliste**, empirisch mit `strace` ermittelt; alles andere beendet den Dienst.
  - Jede Massnahme wird innen und aussen geprüft; fail-closed.
- **Nachweis:** Selbst Schadcode im Dienst kann keine Benutzerdateien lesen, nichts schreiben, nicht ins Netz, kein Programm starten, nicht neu starten, nichts einhängen und keinen fremden Prozess steuern (`tests/linux_sandbox_test.py`, 104 Prüfungen).
- **NixOS:** System- und Schriftordner aus der tatsächlichen Umgebung statt FHS-Annahmen; im Paket die exakte Laufzeit-Closure. Dazu Nix-Flake (`buildPythonApplication`, `autoPatchelfHook`, Engine-SHA-256 gegen den Lock) und NixOS-Modul, optional mit socket-aktivierter, gehärteter systemd-Unit (`DynamicUser`, `PrivateNetwork`, `SystemCallFilter` …).
- **Linux-Build:** `build_linux.py` (PyInstaller onedir, `.so`-Positivliste, `SHA256SUMS`, Signatur per `ssh-keygen`), `packaging/linux/install.sh` (root-eigen nach `/opt/pdf-editor`, Besitzprüfung), AppArmor-Profil für Ubuntu ≥ 23.10.
- **Oberfläche:** Wayland bevorzugt; unter X11 eine sichtbare Sicherheitswarnung; Zwischenablage-Bilder unter Wayland und X11 ohne Qt-Decoder.

### Neu (Linux/Nix, aus den GitHub-Issues)
- Unterschrift unter Linux im **Schlüsselbund** (Secret Service über `secret-tool`). Ohne Schlüsselbund wird weiterhin nichts gespeichert.
- **Geschützte Ansicht unter Linux:** Herkunftsattribut `user.xdg.origin.url`, Download-Ordner und Netzwerk-Einbindungen.
- **Menüeintrag und Symbol** (`.desktop`, PDF-MIME-Typ), `nix profile install` legt den PDF Editor ins Startmenü.
- Flake: **`flake.lock`**, **`nix develop`**, Variante **Python 3.14**, `secret-tool` im Paket, keine Bauwerkzeuge im Paket.
- **CI:** `.github/workflows/linux-nix.yml` (Actions auf Commit-SHAs).
- **Doku:** `docs/LINUX_UNTERSCHIEDE.md` beschreibt, was unter Linux anders ist oder fehlt, und warum.

### Text (Rückmeldung vom 21.12.2026)
- **Tabulatoren** bleiben erhalten: echte Tabstopps (alle 3 Geviert, wie Word) statt eines Leerzeichens; Dialog und Direkteingabe zeigen dieselben Abstände.
- **Bestehenden Text bearbeiten** übernimmt die Schrift des Originals (gleichnamige installierte Schrift inkl. Fett/Kursiv), Grösse, Farbe und Zeilenabstand; Spalten werden zu Tabulatoren an der ursprünglichen Stelle.
- **Direkteingabe «T+ Text»:** ganzer Text sichtbar (vorher «1000» als «000»), sauberer gleichmässiger Punkterahmen.
- **Leere Textfelder** werden beim Klick daneben gelöscht (Strg+Z = zurück).
- Behoben: Seitentext direkt unter einem eigenen Textfeld liess sich nicht bearbeiten («kein bearbeitbarer Text»). Gefunden auf der Windows-VM am 22.12.
- Details: `docs/AENDERUNGEN_2.1.0.md`, Abschnitt 13.

### Behoben (Nix-Paket, erster Start auf NixOS)
- Die Oberfläche startete auf NixOS nicht («nicht zugelassene oder veränderte Programmbibliothek»). Gründe: `linux-pfade.json` enthielt einzelne Dateien der Closure, `/memfd:wayland-cursor` galt als gelöschte Bibliothek, und Qt-Plugins der Desktop-Sitzung sowie Grafiktreiber über `/run/opengl-driver` lagen ausserhalb der Closure. Behoben, ohne eine Prüfung abzuschwächen: Ausführbarer memfd-Code und fremde Bibliotheken bleiben Verstösse. Siehe `docs/AENDERUNGEN_2.1.0.md`, Abschnitt 11.

### Behoben (auch für Windows relevant)
- **Gedrehter Text wurde als riesige, ungedrehte Buchstaben angezeigt** (z. B. Wasserzeichen 45°). Ursache: ein Klammerfehler im Makro `ULABS` von FreeType 2.15.0. Behoben mit der Engine-Korrektur **PDFED-002**, wortgleich mit FreeType-Master 3e8df65. Sie wird beim Bau, bei jedem Programmbau und im PDF-Dienst geprüft. Die gespeicherten Dateien waren nicht betroffen. Seit 2.0.2.
- **«Markierte Bereiche endgültig schwärzen» über Menü, Strg+Umschalt+Q oder Kontextmenü übersprang die Sicherheitsabfrage.** Ursache: Qt übergab den checked-Wert der Aktion als `confirm=False`. Seit 2.0.2.
- **«Speichern unter…» (Menü, Strg+Umschalt+S) brach mit TypeError ab.** Gleiche Ursache. Seit 2.0.2.
- Entf in der Seitenübersicht löschte ein ausgewähltes, nicht sichtbares Textfeld einer anderen Seite. Jetzt löscht Entf dort die gewählten Seiten (mit Rückfrage); sonst nur ein sichtbares Objekt.
- `build.bat` (`python -I build.py`) fand `enginelock` nicht und baute die Engine unnötig neu.
- `tools/build_pymupdf.py` löschte beim Engine-Bau ganz `engine-dist/`. Jetzt ersetzt jede Plattform nur ihr eigenes Wheel, und der Lock-Eintrag der anderen Plattform bleibt erhalten.
- Linux: Die Probe «Programmstart gesperrt» bestand bisher aus dem falschen Grund. Sie ist jetzt eine echte `fork`/`execve`-Probe.

### Tests
- Windows-VM `vpc-pdfTest-01`: Build, Setup und alle Funktionen von Hand getestet (`docs/AENDERUNGEN_2.1.0.md`, Abschnitt 10).
- Linux-Gesamtlauf nach den Korrekturen: **893/893 bestanden** und 41/41 Sicherheitstests, 6 übersprungen (56 neue Prüfungen, u. a. NixOS-Start für PDFED-002, Sicherheitsabfrage, Speichern unter, Entf). Vorher: 837/837 bestanden, 6 übersprungen. Davon 5 nur unter Windows; 1 cgroup am echten Dienst, weil die Prüfumgebung kein cgroup v2 hat.
- Neu: `tests/linux_sandbox_test.py`, `tests/sandbox_escape_probe.py`, `tools/seccomp_trace.py`.

### Bekannt / offen
- cgroup v2, Nix-Paketbau und systemd-Socket-Modus konnten in der Prüfumgebung nicht live laufen (geprüft: Logik, Auswertung, Unit-Syntax). Ausserdem offen: aarch64, AppImage und ein Windows-Build von 2.1.0 (Testplan unverändert). Siehe `docs/AENDERUNGEN_2.1.0.md`, Abschnitt 9.

## 2.0.2 – 08.12.2026 (Sicherheitsüberarbeitung, **nicht** als Release freigegeben)

Details: `SECURITY_AUDIT.md`, `SECURITY_FIXES.md`. Keine Abhängigkeit geändert.

### Bedienung
- **«T+ Text» schreibt direkt auf der Seite** – wie in Adobe Acrobat, ohne Dialog: klicken, tippen; Enter = neue Zeile, Klick daneben oder Esc = fertig, Strg+B/Strg+I = fett/kursiv. Das Eingabefeld folgt Zoom und Bildlauf. Schrift, Grösse und Farbe weiterhin per Doppelklick auf das Feld. Leer gelassen = kein Feld. Rückgängig entfernt es in einem Schritt.
- **Textfelder und Formeln kopieren und einfügen** mit Strg+C / Strg+V: gleiche Seite um 12 pt versetzt, andere Seite an gleicher Stelle, auch zwischen Fenstern. Ein neu angelegtes Feld ist gleich ausgewählt, Strg+C wirkt also sofort.
- Während der Direkteingabe gehören die Tasten dem Eingabefeld (Strg+B löst nicht mehr «Lesezeichen hinzufügen» aus, Buchstaben schalten kein Werkzeug um).

### Sicherheit
- **Geschützte Ansicht** für PDFs unbekannter Herkunft (Internet-Markierung von Windows, Netzwerk-/Temp-/Anhang-Ordner, aktive Inhalte, Einstellung «Alle PDFs in geschützter Ansicht öffnen»): nur lesen, bis «Bearbeitung aktivieren» geklickt wird. (S2-07)
- **Speichern:** Die geprüfte Zwischendatei kann nicht mehr ausgetauscht werden – Windows: exklusiver Handle, Ersetzen über den Handle; Linux/macOS: privater Unterordner. Das Original bleibt bei jedem Fehler unverändert. (S2-02)
- **Textfelder (`boxes.py`):** Inhaltsströme nur noch begrenzt entpackt (höchstens 64 MB je Seite). (S2-01)
- **Aktive Inhalte:** unbekannte Aktionsarten und XFA-Formulare werden gemeldet, als «Nicht vollständig überprüft» angezeigt und beim Bereinigen entfernt. (S2-06)
- **Schwärzungsbericht:** Begriff-Schwärzung in Dateien mit Bildern heisst jetzt «nicht verifizierbar» (Text in Bildern ist ohne OCR nicht prüfbar) statt «verifiziert». (S2-09)
- **PDF-Dienst:** harte CPU-Obergrenze (50 %) im Job-Objekt, aussen und innen geprüft; LPAC eingebaut, standardmässig aus. (S2-03, S2-04)
- **Neustart-/Herunterfahren-Schutz nachgewiesen:** Eine bösartige PDF kann den Rechner aus dem isolierten Dienst nicht neu starten – das Dienst-Token hat kein Shutdown-Privileg und Kindprozesse (`shutdown.exe`) sind gesperrt. Neue inneren Prüfungen im Selbsttest/`--sandbox-diagnose` und Test `tests/reboot_resistance_test.py` (ohne je eine Herunterfahren-Funktion aufzurufen).
- **Oberfläche:** keine DLLs von Netzwerkpfaden oder mit niedriger Integritätsstufe. (S2-08)
- **Deinstallation:** Persönliche Daten nur nach ausdrücklicher Zustimmung; stille Deinstallation löscht sie nicht mehr. (S2-05)
- **CVE-Prüfung:** KI-gestützte Bewertungen blockieren `--release`, bis der Inhaber sie mit `owner_confirmed` bestätigt; OSV-2026-962 (HarfBuzz) bewertet. (S2-10, S2-11)

### Tests
- Neu: `tests/v202_test.py` (60 Prüfungen, 3 nur unter Windows), `tests/textinline_test.py` (28 Prüfungen: Direkteingabe, Kopieren/Einfügen), `tests/reboot_resistance_test.py` (6 Prüfungen: kein Neustart aus dem Dienst).
- Neu: `tests/editing_regression_test.py` (16 Prüfungen: eigene PDFs bleiben nach allen Sicherheitsänderungen voll bearbeitbar – die geschützte Ansicht springt bei lokalen Dokumenten nicht an).
- Linux-Gesamtlauf 789/791 bestanden, 5 übersprungen (die 2 Fehlschläge betreffen nur die nicht installierte gehärtete Engine in der Prüfumgebung). Die unveränderte 2.0.1 läuft in derselben Umgebung mit 654/656. Angepasst (nie abgeschwächt): `streams_test`, `security_test`, `architecture_test`, `qt_test`, `deps_test`, `testsupport`.

### Bekannt / offen
- Windows-11-Validierung von 2.0.2 (Testplan `SECURITY_TESTPLAN_WINDOWS.md`), vollständige Online-CVE-Prüfung, Bestätigung der KI-Bewertungen durch den Inhaber, PySide6 6.12.1, Engine ohne XPS/SVG/CBZ-Leser, OCR.
