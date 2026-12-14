# Sicherheitsprüfung PDF Editor 2.0.2

Stand: 08.12.2026 · Grundlage: Repository 2.0.1 (ZIP «PDF-Editor-2_0_1-GitHub», Commit 4c0a3b6 + nicht eingecheckte Änderungen an `build.bat`, `tools/build_pymupdf.py`, `tools/vm/*.bat`, `updates.bat`, die unverändert übernommen wurden) · Bearbeitung: KI-gestützt (Claude) · **Alle Windows-Eigenschaften muss der Inhaber unter Windows 11 bestätigen.**

Statusbegriffe (verbindlich in allen Dokumenten):
**BEHOBEN UND GETESTET** · **BEHOBEN, ABER NICHT GETESTET** · **TEILWEISE MITIGIERT** · **WEITERHIN OFFEN** · **NICHT ÜBERPRÜFBAR (fehlende Umgebung)**

«Getestet» heisst hier immer: **unter Linux** (Python 3.13.18, PyMuPDF 1.28.2 von PyPI statt der gehärteten Engine, PySide6 6.11.3, Qt offscreen). Unter Windows 11 wurde in dieser Überarbeitung **nichts** ausgeführt. Windows-spezifische Eigenschaften gelten nie allein aufgrund von Linux-Tests als bestätigt.

Begleitdokumente: `SECURITY_FIXES.md` (jede Änderung im Detail), `SECURITY_THREAT_MODEL.md`, `SECURITY_DEPENDENCIES.md`, `CVE_REVIEW.md`, `SECURITY_TEST_RESULTS.md`, `SECURITY_TESTPLAN_WINDOWS.md`, `RELEASE_CHECKLIST.md`, `CHANGELOG.md`, SBOM unter `docs/nachweise/2.0.2/`.

---

## 1. Zusammenfassung

- **Bearbeitete Befunde:** 11 – 7 aus früheren Audits am Code bestätigt (F05, F09, F18, O8, O9, O13, O14), 4 neu gefunden (S2-05 bis S2-08) –, dazu 3 neue Hinweise (Info). 0 kritisch, 0 hoch, 8 mittel, 3 niedrig. Behoben bzw. teilweise mitigiert: Status je Befund in Abschnitt 5.
- **Wichtigste Korrekturen:** begrenztes Entpacken auch in `boxes.py` (F05), Speichern ohne Austauschmöglichkeit der geprüften Zwischendatei (F18 – Windows über einen exklusiven Handle), geschützte Ansicht für PDFs unbekannter Herkunft (§10), unbekannte PDF-Aktionen/XFA ehrlich als «nicht vollständig überprüft», Begriff-Schwärzung bei Bildern nicht mehr «verifiziert», CPU-Obergrenze im Dienst-Job, stille Deinstallation löscht keine persönlichen Daten mehr, KI-Bewertungen von CVEs blockieren den Release bis zur Bestätigung durch den Inhaber.
- **Tests (Linux):** 789 von 791 automatischen Prüfungen bestanden, 5 übersprungen (nur unter Windows sinnvoll). Die 2 Fehlschläge betreffen ausschliesslich «gehärtete Engine installiert/byte-gleich» – in der Prüfumgebung war bewusst das PyPI-PyMuPDF installiert. Vorher (2.0.1, gleiche Umgebung): ebenfalls nur diese 2 Fehlschläge.
- **Release-Empfehlung: 2.0.2 NICHT als sicherheitsgeprüften Release freigeben**, bevor die Windows-11-Tests (`SECURITY_TESTPLAN_WINDOWS.md`) bestanden sind, die vollständige Online-CVE-Prüfung durchläuft und der Inhaber die KI-Bewertungen in `cve_review.json` bestätigt hat (Abschnitt 9).

Es wird **keine** Sicherheitsgarantie ausgesprochen. Auch nach der Überarbeitung können unbekannte Schwachstellen bestehen. Eine Gleichwertigkeit mit Adobe Acrobat oder PDF-XChange Editor ist **nicht** nachgewiesen und wird nicht behauptet.

---

## 2. Bestandsaufnahme (Phase 1)

| Bereich | Inhalt | Bewertung |
|---|---|---|
| Programmcode | 26 Python-Module (~13'000 Zeilen): Oberfläche `pdf_editor.py`/`dialogs.py`/`theme.py`, Dienst `pdf_service.py`/`service.py`/`engine.py`/`boxes.py`/`textengine.py`/`formula.py`/`textblocks.py`, Sicherheit `sandbox.py`/`dllguard.py`/`security.py`/`ipc.py`/`protocol.py`/`client.py`/`limits.py`/`pdfstreams.py`/`secstate.py`/`clipimg.py`/`formats.py`/`fonts.py`/`geom.py` | vollständig gelesen bzw. gezielt durchsucht (s. Abschnitt 3) |
| Build/Lieferkette | `build.py`, `build.bat`, `tools/build_pymupdf.py`, `cve_check.py`, `update_check.py`, `requirements*.txt` (alle mit SHA-256), `engine-build.lock.json`, `patches/` | geprüft; Update-/CVE-Werkzeuge laufen nur beim Bauen |
| Installer | `installer/setup.iss` (Inno Setup) | geprüft → Befund S2-05, Hinweise S2-12/S2-13 |
| Mitgelieferte Binärdateien | `dist/` (Windows-Build 2.0.1: 148 DLL/PYD/EXE), `output/PDF-Editor-Setup-2.0.1.exe`, `engine-dist/pymupdf-1.28.2-cp314-abi3-win_amd64.whl`, `.venv/`, `.venv-engine/`, `build/` | **nicht ausgeführt** (Regel 1/3). Abgleich Quelltext ↔ Binärdateien: über die beim Build erzeugten Listen (`dll-positivliste.json`, `PDF-Editor-2.0.1-dateien.txt`, SBOM); eine unabhängige Reproduktion des Windows-Builds war hier nicht möglich → **NICHT ÜBERPRÜFBAR** |
| Netzwerk | Python: Netzwerksperre (Funktionen ersetzt + Audit-Hook) in Oberfläche und Dienst; Windows: AppContainer ohne Fähigkeiten; Build: `urllib.request` nur in `cve_check.py`/`update_check.py` (nicht im Programm, durch build.py ausgeschlossen) | keine Netzwerkfunktion im Programm gefunden, keine Telemetrie, kein Update-Abruf, keine Link-Öffnung (kein `QDesktopServices`/`openUrl`/`webbrowser`) |
| Dynamischer Code | kein `eval`/`exec`/`pickle`/`marshal`; einziges `__import__` in `build.py` (Build-Prüfung); `importlib.util.find_spec` nur im Selbsttest | unkritisch |
| DLL-Ladevorgänge | `ctypes.WinDLL` nur für Systembibliotheken (kernel32, advapi32, userenv, user32, crypt32, shell32); `SetDefaultDllDirectories` als erster Schritt; Positivliste | unkritisch; GUI ohne Lade-Richtlinie → S2-08 |
| Prozessstart | `subprocess` nur in `build.py`, `update_check.py`, `sandbox.py` (Dienststart Linux, Sperrprobe) | unkritisch |
| Temporäre Dateien | `atomic_write` (Zielordner), `make_canary` (Sandbox-Probe), Unterschrift (`mkstemp`) | `atomic_write` → S2-02 |
| Protokolle | keine Protokolldateien; Ausnahmen nur auf stderr, Fehlertexte im Dienst auf Fehlerart reduziert | unkritisch |
| Registry | nur Setup (App Paths, «Öffnen mit»), QSettings `HKCU\Software\Timo\PDF Editor` | unkritisch |

**Frühere Audit-Befunde wurden nicht übernommen, sondern einzeln am Code geprüft** (Abschnitt 4).

---

## 3. Prüfung je Bereich (Phase 1)

| Bereich (Auftrag) | Ergebnis |
|---|---|
| §4 Netzwerk | Keine automatische Übertragung, keine Telemetrie, keine Cloud, keine Update-Prüfung im Programm (`update_check.py` ist ein Build-Werkzeug, vom Programm nicht importiert – Test `update_check_test`). PDF-Links werden nie geöffnet. Native Bibliotheken könnten die Python-Sperre umgehen – darum wirkt im Dienst die **Betriebssystemsperre** (AppContainer ohne `internetClient`, praktisch geprüft); für die Oberfläche gilt nur die Programmsperre (Firewall-Regel in DOKUMENTATION 3.8). |
| §5 Prozessisolation | AppContainer, Privilegien entfernt, Job (1 Prozess, 4 GB, UI-Sperren), Mitigationen, Handle-Liste, Aussen-/Innenprüfung, fail-closed: im Code bestätigt. Lücken: keine CPU-Grenze (S2-03), kein LPAC (S2-04). |
| §6 DLL | Positivliste + SHA-256 + Besitzer + Endpfad, Prüfung vor jeder Dienst-Anfrage: bestätigt. Die Prüfung ist **nachträglich** (eine untergeschobene DLL hat beim Laden bereits Code ausgeführt); vorbeugend wirken Suchreihenfolge, Programmordner unter «Programme» und im Dienst die Lade-Mitigationen. Oberfläche ohne Lade-Mitigationen → S2-08. |
| §7 PDF-Verarbeitung | Grenzen, eigene Decoderkette, Anhänge rekursiv: bestätigt. `boxes.py` entpackt weiterhin unbegrenzt → S2-01. Aktive Inhalte: unbekannte Aktionsarten und XFA nicht gemeldet → S2-06. MuPDF hat zusätzlich eine eigene Bomben-Erkennung (`fz_read_best`: Abbruch über dem 200-Fachen der bekannten Stromlänge); unterhalb davon (gemessen mit 80:1, Test A4) entpackt die Engine vollständig. |
| §8 Schwärzung | echte Entfernung, Endprüfung im frischen Dienst, Rückgängig-Verlauf nach dem Speichern gelöscht, alle Bildobjekte abgeglichen: bestätigt. Begriff-Schwärzung bei Dokumenten mit Bildern wurde als «verifiziert» gemeldet, obwohl Text in Bildern nicht geprüft wird → S2-09. |
| §9 Speichern | atomar, mit Prüfung, Original bleibt bei Fehlern: bestätigt – ausser beim Austausch der Zwischendatei zwischen Prüfung und Ersetzen (Original danach verloren) → S2-02. |
| §10 Geschützte Ansicht | nicht vorhanden → S2-07. |
| §11 Zwischenablage/Interaktion | Bilder: nur Rohbytes, Dekodierung im Dienst (bestätigt). Fremde Texte in Qt-Beschriftungen über `plain()`/`PlainText` (bestätigt). Drag & Drop/Dateiauswahl: nur lokale Pfade, Bytes begrenzt gelesen. Gespeicherte Unterschrift: DPAPI (mit Integritätsschutz), Dekodierung durch Qt nur für die eigene, verschlüsselte Datei. Keine Befunde. |
| §12 Abhängigkeiten | siehe `SECURITY_DEPENDENCIES.md`, `CVE_REVIEW.md`. OSV-2026-962 bewertet (S2-11). KI-Ausnahmen ohne menschliche Bestätigung → S2-10. |
| §13 Installer | keine Dienste, kein Autostart, keine geplanten Aufgaben, keine unnötigen Rechte (Admin nur für «Programme»). Stille Deinstallation löscht persönliche Daten → S2-05. Hinweise S2-12, S2-13. |
| §14 Anzeige | ständige Zustandsanzeige, «grün» nur bei vollständiger Prüfung: bestätigt. Ergänzt um «Geschützte Ansicht» und die Fälle aus S2-06/S2-09. |

---

## 4. Verifikation der bekannten Befunde (Auftrag §15)

| Befund | Am aktuellen Code (2.0.1) bestätigt? | Status 2.0.2 |
|---|---|---|
| **F05** Ressourcenbegrenzung `boxes.py` | **Ja**: 6× `doc.xref_stream`, 5× `page.read_contents()`; Gegenprobe: 256 MB werden vollständig entpackt (+517 MB Speicher) | **BEHOBEN UND GETESTET** (S2-01) |
| **F09/O4** Bild-/Schriftinhalte | **Ja**: Inhalte in Bildern (OCR) und Schriftprogrammen werden nicht per Text geprüft; zusätzlich wurde eine Begriff-Schwärzung trotzdem «verifiziert» gemeldet | **TEILWEISE MITIGIERT** (S2-09): ehrliche Meldung «nicht verifizierbar»; OCR fehlt weiterhin |
| **F14/O14** HarfBuzz, OSV-2026-962 | **Ja**: HarfBuzz 13.1.1 betroffen (11.5.0–14.3.1). Code ist übersetzt, aber nicht erreichbar (MuPDF ruft kein `hb_subset*` auf) | **TEILWEISE MITIGIERT** (S2-11): bewertet, Bestätigung durch Inhaber offen; Korrektur erst ab HarfBuzz 14.4.0 |
| **F18/O12** Race beim Ersetzen | **Ja**: Rücklesen und Ersetzen per Name; Austausch wurde erst nach dem Ersetzen erkannt, Original dann verloren | POSIX: **BEHOBEN UND GETESTET**; Windows: **BEHOBEN, ABER NICHT GETESTET** (S2-02) |
| **O6** Speichern nicht prüfbarer Schwärzung | **Ja** (bestehende Funktion: nach ausdrücklicher Bestätigung, Zustand «nicht verifizierbar») | **TEILWEISE MITIGIERT** – unverändert; Darstellung ist ehrlich (nie «verifiziert»). Eine Sperre würde Funktion entfernen (Regel 10) |
| **O7** Mitigationen ohne Abfrage-API | **Ja** (SEHOP, Heap-Abbruch, Modul-Manipulationsschutz, Seitenkanal) | **WEITERHIN OFFEN** – technisch nicht von aussen abfragbar; nur mit Windows-Werkzeugen (z. B. Process Explorer, `Get-ProcessMitigation`) im Test sichtbar (Testplan W-MIT) |
| **O8** LPAC | **Ja** | **TEILWEISE MITIGIERT** (S2-04): vollständig eingebaut, standardmässig aus; Aktivierung nach Windows-Test |
| **O9** CPU-Zeit | **Ja** (nur Zeitgrenze je Anfrage) | **BEHOBEN, ABER NICHT GETESTET** (S2-03): harte CPU-Obergrenze im Job, aussen und innen geprüft |
| **O10** Nicht benötigte Dokumentleser | **Ja**: XPS/SVG/CBZ/Bild-Leser in der Engine übersetzt; geöffnet wird nur `filetype="pdf"` | **WEITERHIN OFFEN** – Abschalten verlangt einen neuen Engine-Bau unter Windows (nicht möglich hier); Risiko gering, da der Dienst nur PDF öffnet |
| **O13** CVE-Ausnahmen | **Ja**: alle Ausnahmen «KI-gestützt, vom Inhaber zu bestätigen», aber ohne Wirkung auf den Release | **BEHOBEN UND GETESTET** als Sperre (S2-10); die Bestätigung selbst ist **WEITERHIN OFFEN** (nur der Inhaber kann sie geben) |

---

## 5. Befunde 2.0.2 (Phase 2 – priorisiert)

| ID | Schwere | Datei / Funktion | Kurzbeschreibung | Status |
|---|---|---|---|---|
| S2-01 | Mittel | `boxes.py` (`list_boxes`, `_cut`, `_insert_near`, `_replace_invocation`, `move`, `_rename_invocation`, `remove`, `_drop_resource`, `create`, `create_image`) | Unbegrenztes Entpacken von Inhaltsströmen (F05/O5) | BEHOBEN UND GETESTET |
| S2-02 | Mittel | `security.py` `atomic_write` | Austausch der Zwischendatei zwischen Prüfung und Ersetzen; Original danach verloren (F18/O12) | POSIX getestet; Windows BEHOBEN, ABER NICHT GETESTET |
| S2-07 | Mittel | `pdf_editor.py`, neu `protectedview.py` | Kein geschützter Ansichtsmodus (§10) | BEHOBEN UND GETESTET (Linux); Windows-Herkunftsmarkierung NICHT GETESTET |
| S2-06 | Mittel | `engine.py` `active_content`, `remove_active_content`; `secstate.py` | Unbekannte Aktionsarten/XFA nicht gemeldet, nicht als «nicht vollständig überprüft», beim Bereinigen nicht entfernt | BEHOBEN UND GETESTET |
| S2-09 | Mittel | `service.py` `op_verify_saved`, `engine.py`, `secstate.py` | Begriff-Schwärzung mit Bildern in der Datei als «verifiziert» gemeldet (F09/O4) | TEILWEISE MITIGIERT (getestet) |
| S2-05 | Mittel | `installer/setup.iss` `CurUninstallStepChanged` | Stille Deinstallation löscht persönliche Daten ohne Zustimmung (Vorgabe «Ja») | BEHOBEN, ABER NICHT GETESTET (Skript statisch geprüft) |
| S2-10 | Mittel | `cve_check.py` `evaluate` | KI-Bewertungen/Ausnahmen wirken ohne menschliche Bestätigung (O13) | BEHOBEN UND GETESTET (Sperre) |
| S2-11 | Mittel | `cve_review.json` | OSV-2026-962 unbewertet, blockierte `--release` (O14) | TEILWEISE MITIGIERT (bewertet, Bestätigung offen) |
| S2-03 | Niedrig | `sandbox.py` `_WinProc`, `job_checks`; `limits.py` | Keine CPU-Grenze im Dienst-Job (O9) | BEHOBEN, ABER NICHT GETESTET |
| S2-08 | Niedrig | `dllguard.py`, `pdf_editor.py` | Oberfläche lädt DLLs auch von Netzwerkpfaden/mit niedriger Integrität | BEHOBEN, ABER NICHT GETESTET |
| S2-04 | Niedrig | `sandbox.py`, `build.py`, `setup.iss` | Kein LPAC (O8) | TEILWEISE MITIGIERT (eingebaut, aus) |
| S2-12 | Info | `setup.iss` `[UninstallRun]` | `--remove-sandbox-profile` läuft mit den Rechten des Deinstallationsprogramms (Profil des Administrators statt des Benutzers) | WEITERHIN OFFEN (dokumentiert; Restprofil ist leer) |
| S2-13 | Info | `setup.iss` `PrivilegesRequiredOverridesAllowed=dialog` | «Nur für mich» installiert in einen vom Benutzer beschreibbaren Ordner; Positivliste und `dll-ausnahmen.json` sind dann nicht vor Programmen des Benutzers geschützt | WEITERHIN OFFEN (Empfehlung: Installation für alle Benutzer) |
| S2-14 | Info | `requirements.txt` | PySide6 6.12.1 inzwischen auf PyPI (Update-Bericht 08.12.2026); behebt die Qt-Ausnahmen der nicht enthaltenen Module | WEITERHIN OFFEN (Update nur mit Windows-Test) |

Details je Befund (Problem, Änderung, Begründung, Nebenwirkungen, Tests, Ergebnis, Einschränkungen): `SECURITY_FIXES.md`.

**Ohne Befund geprüft:** IPC (strenge Rahmen/Schemata, Fuzzing-Test), Netzwerksperren, Rich-Text-Schutz in Qt, Zwischenablage, DPAPI-Unterschrift, Aufräumen von Zwischendateien, «Zuletzt geöffnet» (nie ausgeführt, kein Netzwerkzugriff beim Menü), Fehlermeldungen (keine Pfade/Dokumentinhalte aus dem Dienst), Rückgängig nach endgültiger Schwärzung (nach dem Speichern gelöscht), Update-Werkzeug (nur Build, installiert nichts).

---

## 6. Vorher / Nachher

| Mechanismus | 2.0.1 | 2.0.2 |
|---|---|---|
| Inhaltsströme in `boxes.py` | Engine entpackt vollständig (256 MB Strom: +517 MB) | eigene Decoderkette, höchstens 64 MB je Seite (+35 MB gemessen), Fehler → Operation zurückgenommen |
| Zwischendatei beim Speichern | per Name zurückgelesen und ersetzt; Austausch erst danach erkannt, Original verloren | Windows: exklusiver Handle (kein Schreiben/Löschen/Umbenennen durch andere), Prüfung und Umbenennen über denselben Handle; POSIX: Unterordner 0700 + Datei-ID-Prüfung; Original bleibt bei jedem Fehler vor dem Ersetzen |
| PDFs unbekannter Herkunft | normal bearbeitbar | geschützte Ansicht (Herkunftsmarkierung, Netzwerk-/Temp-Pfad, aktive Inhalte, Einstellung): nur lesen bis zur ausdrücklichen Freigabe |
| Unbekannte Aktionen / XFA | nicht gemeldet, «Geprüft» möglich | gemeldet, «Nicht vollständig überprüft», beim Bereinigen entfernt |
| Begriff-Schwärzung + Bilder | «Schwärzung verifiziert» | «Schwärzung nicht verifizierbar» mit Hinweis «Bildinhalte ohne OCR nicht prüfbar» |
| CPU im Dienst | nur Zeitgrenze je Anfrage | zusätzlich harte Job-Obergrenze 50 %, aussen und innen geprüft |
| LPAC | nicht vorhanden | eingebaut, standardmässig aus (Schalter nur im Quelltext, kein Laufzeitschalter) |
| DLL-Laden Oberfläche | Suchreihenfolge + Positivliste | zusätzlich keine DLLs von Netzwerkpfaden/niedriger Integrität (fail-closed im fertigen Programm) |
| Stille Deinstallation | löscht Einstellungen und Unterschrift | löscht nichts Persönliches; interaktiv Vorgabe «Nein» |
| CVE-Ausnahmen der KI | wirken sofort | blockieren `--release` bis `owner_confirmed` |
| OSV-2026-962 | unbewertet, blockiert | bewertet (nicht erreichbar), Bestätigung durch Inhaber offen |

---

## 7. Durchgeführte Tests (Kurzfassung)

Vollständig: `SECURITY_TEST_RESULTS.md`, Protokolle `docs/nachweise/2.0.2/tests-linux.log` (nachher) und `tests-linux-vorher-2.0.1.log` (vorher).

| Lauf | Ergebnis |
|---|---|
| Vorher (2.0.1, unverändert) | alle Testdateien bestanden ausser 2 Prüfungen «gehärtete Engine» (Umgebung) |
| Nachher (2.0.2), 20 Testdateien | **789/791 bestanden**, 5 übersprungen (Windows); die 2 Fehlschläge = gehärtete Engine nicht installiert (Umgebung, nicht Programm) |
| Neue Regressionstests `tests/v202_test.py` | 60/60 bestanden, 3 übersprungen (Windows) |
| Angepasste bestehende Tests | `streams_test` (Austausch jetzt **vor** dem Ersetzen erkannt), `security_test` (Verweigerung auf beiden Speicherwegen nachgebildet), `architecture_test` (Freigabe der geschützten Ansicht + neue Prüfung), `qt_test`/`deps_test` (neue Pflichtangabe `image_load`, Prüfdatum 08.12.2026, KI-Sperre separat geprüft), `testsupport` (Testdokumente gelten als freigegeben – die Regeln selbst prüft `v202_test` mit den echten Funktionen). **Keine Anpassung schwächt eine Prüfung ab.** |

**Nicht durchführbar (Begründung: keine Windows-11-Umgebung):** AppContainer-/Job-/CPU-/LPAC-Verhalten, Windows-Speicherpfad über Handle, Herkunftsmarkierung (Zone.Identifier), DLL-Laderichtlinie der Oberfläche, Installer/Update/Deinstallation, Virenschutz-Verträglichkeit, Test mit der gehärteten Engine. → `SECURITY_TESTPLAN_WINDOWS.md`.

---

## 8. Verbleibende Risiken

| # | Risiko | Status |
|---|---|---|
| R1 | Alle Windows-Änderungen (S2-02 Windows-Pfad, S2-03, S2-04, S2-08, S2-05, Herkunftsmarkierung in S2-07) sind ungetestet; ein Fehler kann Speichern oder den Dienststart verhindern (fail-closed, kein Datenverlust erwartet) | WEITERHIN OFFEN |
| R2 | Text in Bildern (Scans) und in Schriftprogrammen wird bei der Schwärzungsprüfung nicht erkannt (keine OCR) – jetzt ehrlich gemeldet | TEILWEISE MITIGIERT |
| R3 | OSV-2026-962 und weitere KI-bewertete Lücken: Bestätigung durch den Inhaber fehlt | WEITERHIN OFFEN |
| R4 | Vollständige Online-CVE-Prüfung (api.osv.dev) aus der Prüfumgebung nicht erreichbar; pypi.org: keine Lücken für die festgelegten Pakete | NICHT ÜBERPRÜFBAR (hier) |
| R5 | DLL-Positivliste wirkt nachträglich; eine untergeschobene DLL im Programmordner würde beim Laden Code ausführen, bevor sie erkannt wird (Schutz: Installation unter «Programme», Administratorrechte nötig) | TEILWEISE MITIGIERT |
| R6 | Oberfläche (Qt, Python) läuft ohne Sandbox; sie verarbeitet keine PDF-Daten, aber Qt-Bildleser für eigene Grafiken und Schriftdarstellung | TEILWEISE MITIGIERT |
| R7 | ACG erst nach dem Python-Start des Dienstes (O15), nicht prüfbare Mitigationen (O7), Engine-Leser XPS/SVG/CBZ übersetzt (O10) | WEITERHIN OFFEN / dokumentiert |
| R8 | «Nur für mich»-Installation (S2-13), Sandbox-Profil bei Deinstallation (S2-12) | WEITERHIN OFFEN (dokumentiert) |
| R9 | Unbekannte Schwachstellen in MuPDF/HarfBuzz/FreeType/Qt/Python | immer vorhanden – Sandbox begrenzt die Folgen |

---

## 9. Release-Bewertung (Phase 8)

Gegen die Release-Kriterien des Auftrags (§19):

| Kriterium | Erfüllt? |
|---|---|
| Keine ungeklärten kritischen/hohen Lücken | Ja (keine kritischen/hohen Befunde offen; hohe CVE-Einträge mit Ausnahme – Bestätigung offen) |
| Funktionierende Windows-Prozessisolation | **Nicht nachgewiesen für 2.0.2** (2.0.1: Selbsttest in der VM bestanden; CPU-Grenze/LPAC neu) |
| Keine unerklärten Netzwerkverbindungen | Linux: ja (Test); Windows: **offen** |
| Kontrollierte DLL-Ladevorgänge | im Code ja; Windows-Test **offen** |
| Vollständig begrenzte PDF-Verarbeitung | ja, bis auf O10 (nicht genutzte Leser) |
| Echte und überprüfbare Schwärzung | ja; Grenzen ehrlich gemeldet (R2) |
| Sichere Speicherung | POSIX getestet; Windows **offen** |
| Korrekte Fehlerbehandlung | ja (Tests) |
| Vollständige Abhängigkeitsprüfung | **nein** (OSV nicht erreichbar, Bestätigungen offen) |
| Erfolgreiche Windows-11-Tests | **nein** (nicht durchgeführt) |
| Installations- und Deinstallationsprüfung | **nein** |

**Empfehlung: 2.0.2 nicht als sicherheitsgeprüften Release bezeichnen.** Nach bestandenem Windows-Testplan, vollständiger Online-CVE-Prüfung (`build.py --release`) und Bestätigung der KI-Bewertungen durch den Inhaber ist 2.0.2 nach unserer Einschätzung gegenüber 2.0.1 sicherheitstechnisch verbessert. Eine Aussage «vollständig sicher» ist damit nicht verbunden.
