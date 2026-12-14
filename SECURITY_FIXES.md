# Sicherheitskorrekturen PDF Editor 2.0.2

Stand 08.12.2026 · KI-gestützt (Claude) · Statusbegriffe wie in `SECURITY_AUDIT.md`. «Getestet» = unter Linux.
Testverweise: `tests/v202_test.py` (Abschnitte A–H) und die genannten bestehenden Tests; Ergebnisse in
`SECURITY_TEST_RESULTS.md`.

---

## S2-01 – Unbegrenztes Entpacken in `boxes.py` (F05/O5)
- **Schweregrad:** Mittel
- **Datei / Funktionen:** `boxes.py` – `list_boxes`, `_drop_resource`, `create`, `create_image`, `_cut`, `_insert_near`, `_replace_invocation`, `move`, `_rename_invocation`, `remove`
- **Ursprüngliches Problem:** Diese Funktionen lasen Inhaltsströme mit `page.read_contents()` bzw. `doc.xref_stream()`. Die Engine entpackt dabei vollständig in den Speicher. MuPDF bricht nur ab, wenn das Ergebnis das 200-Fache der bekannten Stromlänge übersteigt; ein Strom mit Verhältnis 80:1 (256 MB entpackt, 3,3 MB in der Datei) wurde vollständig entpackt (gemessen: +517 MB). `list_boxes` läuft bei jeder Seiteninformation (`page_info`), also schon beim Ansehen einer fremden Seite.
- **Konkrete Änderung:** Neue Funktionen `boxes.stream(doc, xref, budget)` und `boxes.page_content(doc, page)`: Entpacken über die eigene, begrenzte Decoderkette `pdfstreams.decode_xref` (höchstens `limits.MAX_STREAM_DECODE` = 64 MB, für alle Ströme einer Seite zusammen). Alle 11 Lesestellen umgestellt. Zu gross oder nicht sicher entpackbar → `SecurityError`.
- **Technische Begründung:** Eine Quelle für Grenzen (`limits.py`), dieselbe geprüfte Decoderkette wie die Schwärzungsprüfung; `pdfstreams` hat keine Abhängigkeit zu `engine.py` (die frühere Hürde «Umbau der Modulabhängigkeit» entfällt).
- **Mögliche Nebenwirkungen:** Seiten mit Inhaltsströmen über 64 MB oder mit Filtern, die die eigene Decoderkette nicht kennt (z. B. Crypt ≠ Identity), zeigen keine verschiebbaren Textfelder; Textfeld-Operationen auf solchen Seiten werden mit Meldung abgelehnt und vollständig zurückgenommen (transaktional). Ströme werden mit Zeilenumbruch getrennt aneinandergehängt (nur für Suche/Reihenfolge verwendet).
- **Durchgeführte Tests:** `v202_test` A1–A6 (Bombe 256 MB, Speichermessung im eigenen Prozess, Gegenprobe mit der alten Methode, Quelltextprüfung, normales Feld anlegen/verschieben); `boxes_test` (38), `objects_test` (56), `function_test`.
- **Tatsächliches Ergebnis:** bestanden. `SecurityError` nach 0,07 s, +35 MB statt +517 MB.
- **Status:** BEHOBEN UND GETESTET (Linux; Code plattformunabhängig).
- **Verbleibende Einschränkungen:** Die Darstellung einer Seite (MuPDF) liest den Inhaltsstrom weiterhin selbst – dort streamend (ohne Gesamtpuffer) und durch die Speichergrenze des Dienst-Jobs begrenzt.

## S2-02 – Austausch der Zwischendatei beim Speichern (F18/O12)
- **Schweregrad:** Mittel (2.0.1: «niedrig» – hochgestuft, weil das Original in diesem Fall verloren ging)
- **Datei / Funktion:** `security.py` – `atomic_write` (neu: `_atomic_write_windows`, `_atomic_write_posix`, `_windows_commit`, `_posix_commit`, `rename_info_buffer`, `verbatim_path`, `_read_back_fd`, `_recheck_fd`, `_cleanup_private_dir`)
- **Ursprüngliches Problem:** Die Zwischendatei wurde per **Name** zurückgelesen, geprüft und per **Name** umbenannt. Ein anderes Programm mit Schreibrecht im Zielordner (z. B. gemeinsamer Netzwerkordner) konnte sie zwischen Prüfung und Umbenennen austauschen. 2.0.1 erkannte das erst **nach** dem Ersetzen – die geprüfte Fassung war dann nicht gespeichert und das Original bereits überschrieben.
- **Konkrete Änderung:**
  - **Windows:** Zwischendatei mit `CreateFileW(CREATE_NEW, GENERIC_READ|GENERIC_WRITE|DELETE, FILE_SHARE_READ)` – andere Prozesse können sie weder ändern noch löschen noch umbenennen, solange der Handle offen ist. Schreiben, `FlushFileBuffers`, Rücklesen, Prüfung im frischen Dienst und erneuter Abgleich laufen über **denselben Handle**; ersetzt wird mit `SetFileInformationByHandle(FileRenameInfo, ReplaceIfExists)` **über diesen Handle**. Danach Nachweis: Endpfad des Handles = Ziel, Inhalt = geprüfter SHA-256. Bei Fehler vor dem Ersetzen wird nur die eigene Zwischendatei über den Handle gelöscht (`FileDispositionInfo`). Gesperrtes Ziel: bis 5 Versuche (Virenscanner), dann `PermissionError` (bekannte Meldung «keine Schreibrechte oder geöffnet»). Wörtliche Pfade `\\?\…` (lange Pfade, UNC).
  - **POSIX:** Zwischendatei in eigenem Unterordner (`mkdtemp`, 0700, `O_NOFOLLOW|O_EXCL`), Rücklesen über den Dateideskriptor, vor dem Umbenennen erneuter Inhaltsabgleich und Vergleich der Datei-ID (Eintrag ↔ geöffnete Datei), danach Datei-ID des Ziels geprüft. Aufräumen erkennt die neuen Unterordner (nur eigene, alte, mit genau `daten.tmp`).
  - Vor dem Ersetzen in beiden Wegen erneuter SHA-256-Abgleich über den Handle (Änderung während der Prüfung im Dienst).
- **Technische Begründung:** Nur das Ersetzen über den geöffneten Handle garantiert, dass die geprüfte Datei auch die gespeicherte ist; Freigabemodi werden vom Betriebssystem unabhängig von Dateirechten durchgesetzt.
- **Mögliche Nebenwirkungen:** Programme, die die Zwischendatei während des Speicherns öffnen wollen (Virenscanner, Sicherungssoftware), erhalten nur Lesezugriff. Ist das Ziel in einem anderen Programm ohne Löschfreigabe geöffnet, schlägt das Speichern wie bisher fehl (Original bleibt). Unbekannt ohne Windows-Test: Verhalten auf Netzlaufwerken mit eigenen Freigabe-Regeln.
- **Durchgeführte Tests:** `streams_test` (Inhalt während der Prüfung verändert; Eintrag ersetzt – beide **vor** dem Ersetzen erkannt, Original bleibt), `v202_test` B1–B7 (Struktur `FILE_RENAME_INFO`, wörtliche Pfade, 0700-Ordner, Original nach fehlgeschlagener Prüfung, Verknüpfung als Ziel, Aufräumen), `security_test` (Schreibschutz auf beiden Speicherwegen nachgebildet: Original bleibt, keine Reste), alle Speichertests der Oberfläche.
- **Tatsächliches Ergebnis:** bestanden (Linux). Windows-Test B8 übersprungen.
- **Status:** POSIX **BEHOBEN UND GETESTET**; Windows **BEHOBEN, ABER NICHT GETESTET**.
- **Verbleibende Einschränkungen:** Prozesse mit dem **gleichen** Benutzerkonto können unter POSIX in den 0700-Ordner schreiben (gleiches Konto = gleiche Rechte); unter Windows verhindert der Freigabemodus auch das. Nach dem Schliessen des Handles kann ein anderes Programm die gespeicherte Datei normal ändern (ausserhalb des Speichervorgangs).

## S2-03 – CPU-Obergrenze im Dienst-Job (O9)
- **Schweregrad:** Niedrig
- **Datei / Funktion:** `sandbox.py` – `_WinProc.__init__`, `job_checks`, neue Struktur `JOBOBJECT_CPU_RATE_CONTROL_INFORMATION`; `limits.py` – `SERVICE_CPU_RATE_PERCENT`
- **Ursprüngliches Problem:** Rechenzeit war nur über die Zeitgrenze je Anfrage begrenzt (Dienst wird dann beendet). Bis dahin konnte eine präparierte PDF beliebig viel Rechenleistung belegen.
- **Konkrete Änderung:** Job erhält `JobObjectCpuRateControlInformation` mit `ENABLE|HARD_CAP` und 50 % der gesamten Rechenleistung. Fehler beim Setzen → `SandboxError`, kein Start. Prüfung von aussen (Oberfläche, vor dem Fortsetzen und nach der Begrüssung) und von innen (Dienst, vor jeder Verarbeitung).
- **Technische Begründung:** Harte Obergrenze wird vom Betriebssystem durchgesetzt; 50 % lässt einfädige Verarbeitung auf Rechnern mit ≥ 2 Kernen ungebremst. Bewusst **keine** Gesamt-CPU-Zeit je Prozess: der Dienst lebt so lange wie das Fenster, eine solche Grenze würde lange Sitzungen abbrechen.
- **Mögliche Nebenwirkungen:** Auf Rechnern/VMs mit **einem** Kern läuft der Dienst mit halber Geschwindigkeit. Ist die Oberfläche selbst Teil eines Jobs mit eigener CPU-Steuerung, könnte das Setzen fehlschlagen → Dienst startet nicht (fail-closed, Meldung «Job-CPU-Grenze fehlgeschlagen»).
- **Tests:** `v202_test` C1–C3 (Konstanten, Strukturgrösse, Quelltext: Setzen, Abbruch bei Fehler, Aussen- und Innenprüfung). Windows: übersprungen.
- **Ergebnis:** bestanden (statisch).
- **Status:** BEHOBEN, ABER NICHT GETESTET.
- **Einschränkungen:** Wirkung nur unter Windows; Testplan W-JOB-CPU.

## S2-04 – LPAC (O8)
- **Schweregrad:** Niedrig (zusätzliche Härtung)
- **Datei / Funktion:** `sandbox.py` (`LPAC_ENABLED`, Attribut `PROC_THREAD_ATTRIBUTE_ALL_APPLICATION_PACKAGES_POLICY`, Prüfung `TokenIsLessPrivilegedAppContainer` in `token_checks`), `build.py` (`lpac_enabled`, Recht für S-1-15-2-2, `/DLPAC` an Inno Setup), `installer/setup.iss` (`#ifdef LPAC`)
- **Ursprüngliches Problem:** Der Dienst war Mitglied von «ALLE ANWENDUNGSPAKETE» und damit Zugriffen ausgesetzt, die Windows allen AppContainern gewährt.
- **Konkrete Änderung:** Vollständiger LPAC-Weg (Startattribut, Prüfung aussen/innen, Programmordner-Recht nur Lesen/Ausführen für S-1-15-2-2 in Build und Setup). **Standardmässig aus** (`LPAC_ENABLED = False`); Einschalten nur im Quelltext + neuer Build (kein Laufzeitschalter, kein Rückfall).
- **Technische Begründung:** Ohne Windows-Test ist nicht belegt, dass Python-Laufzeit, Engine und Systembibliotheken unter LPAC funktionieren. Ein ungetestet eingeschaltetes LPAC könnte den Dienst am Start hindern. Der Build-Selbsttest fängt das ab (nichts wird ausgeliefert).
- **Nebenwirkungen:** keine, solange aus.
- **Tests:** `v202_test` C4–C5 (Standard aus, Konstanten, Build liest den Schalter, Setup-Recht nur unter `#ifdef LPAC`).
- **Status:** TEILWEISE MITIGIERT (eingebaut, nicht aktiv). Aktivierung: Testplan W-LPAC.

## S2-05 – Stille Deinstallation löscht persönliche Daten
- **Schweregrad:** Mittel (Datenverlust ohne Zustimmung; Auftrag §13)
- **Datei / Funktion:** `installer/setup.iss` – `CurUninstallStepChanged`
- **Ursprüngliches Problem:** `SuppressibleMsgBox(…, MB_YESNO, IDYES)`: bei `/SILENT`/`/VERYSILENT` (Softwareverteilung, Skripte) wird die Vorgabe «Ja» ohne Rückfrage verwendet – Einstellungen und die gespeicherte Unterschrift wurden gelöscht. Interaktiv war «Ja» die voreingestellte Schaltfläche.
- **Konkrete Änderung:** Vorgabe `IDNO`, Schaltfläche «Nein» voreingestellt (`MB_DEFBUTTON2`).
- **Begründung:** Persönliche Daten nur nach ausdrücklicher Zustimmung löschen.
- **Nebenwirkungen:** Nach stiller Deinstallation bleiben `%APPDATA%\Timo\PDF Editor`, die Einstellungen in HKCU und der AppContainer-Ordner bestehen (manuelles Entfernen: DOKUMENTATION 2.4).
- **Tests:** `v202_test` G1–G2 (Skript statisch: Vorgabe, Schaltfläche; keine Lösch-Anweisung für Benutzerordner/PDFs).
- **Status:** BEHOBEN, ABER NICHT GETESTET (Deinstallation nicht ausgeführt; Testplan W-INST).

## S2-06 – Unbekannte Aktionsarten und XFA
- **Schweregrad:** Mittel (Auftrag §7.3: «Unbekannte aktive Strukturen müssen als nicht vollständig überprüfbar gekennzeichnet werden»)
- **Datei / Funktion:** `engine.py` – `active_content`, `remove_active_content`, `_ACTIVE_LEFT`, neu `BENIGN_ACTIONS`, `UNKNOWN_ACTION`, `XFA_FORM`; `secstate.py` – `document_states`
- **Ursprüngliches Problem:** Nur eine feste Liste riskanter Aktionsarten wurde gezählt. Aktionen anderer Art (Herstellererweiterungen, Tippfehler, künftige Arten) und XFA-Formulare (enthalten Skripte) wurden nicht gemeldet; das Dokument konnte «Geprüft» (grün) anzeigen. «Bereinigen» entfernte solche Aktionen nicht.
- **Konkrete Änderung:** Alle Aktionen unter `/A`, `/OpenAction`, `/Next` und `/AA/*` (direkt und als Verweis) werden bewertet; nicht als harmlos bekannte Arten (`/GoTo`, `/GoToDp`, `/Thread`, `/Named`, `/SetOCGState`, `/Hide`, `/ResetForm`, `/Trans`, `/GoTo3DView`, `/NOP`, `/SetState`) und nicht riskant bekannte → «Unbekannte Aktion (nicht vollständig überprüfbar)». XFA → «XFA-Formular». Beides sowie «Unlesbares Objekt» → Zustand «Nicht vollständig überprüft». Bereinigen entfernt jede nicht harmlose `/A`-Aktion (Webadressen nur, wenn gewählt) und `/AcroForm/XFA`.
- **Begründung:** Positivliste statt Negativliste – Unbekanntes ist nie «geprüft».
- **Nebenwirkungen:** Mehr Hinweise bei exotischen, aber harmlosen Aktionen; bereinigte Dokumente verlieren XFA (AcroForm-Felder bleiben).
- **Tests:** `v202_test` E1–E9 (unbekannt als Wörterbuch und Verweis, `/GoTo` ohne Meldung, kein Fehlalarm bei Strukturelement `/S /P`, XFA, Zustand, Gegenprobe, Bereinigen + Endprüfung); `hardening_test` (65) unverändert bestanden.
- **Status:** BEHOBEN UND GETESTET.
- **Einschränkungen:** Aktionen in Arrays unter `/Next` werden nur über ihr eigenes `/S` gezählt, wenn sie eigene Objekte sind.

## S2-07 – Geschützte Ansicht (§10)
- **Schweregrad:** Mittel (fehlende Schutzfunktion)
- **Dateien:** neu `protectedview.py`; `pdf_editor.py` (`_build_protect_banner`, `_update_protect_banner`, `protection_blocks`, `enable_editing`, `toggle_protect_always`, `call`, `mutate`, `_open_bytes`, `open_file`, `set_tool`, `_update_enabled`, Menü «Ansicht»); `secstate.py` (`PROTECTED`); `build.py` (`GUI_HIDDEN`)
- **Ursprüngliches Problem:** Jede PDF war sofort bearbeitbar; es gab keinen Modus, der fremde Dokumente zunächst nur darstellt.
- **Konkrete Änderung:** Geschützte Ansicht, wenn: Windows-Herkunftsmarkierung Zone 3/4 (`Zone.Identifier`, höchstens 64 KB gelesen, nur Text), Netzwerkpfad, Temp-/Anhang-Ordner (%TEMP%, INetCache, Outlook), aktive Inhalte (ausser reinen Webadressen-Links) oder Einstellung «Alle PDFs in geschützter Ansicht öffnen». Dann: gelbe Leiste mit Grund und «Bearbeitung aktivieren»; **zentral gesperrt** sind alle Dienst-Operationen mit `mutating=True` (38 Operationen) in `call`, `mutate` und `_open_bytes`; Bearbeitungswerkzeuge/-aktionen deaktiviert; erlaubt bleiben Lesen, Suchen, Text kopieren, Drucken, «Speichern unter», Seiten als neue PDF. Freigabe gilt nur für das geöffnete Dokument. Neue/eigene Dokumente sind nicht geschützt.
- **Begründung:** Zusätzliche Stufe nach dem Vorbild «Protected View» – verringert die Codepfade, die eine fremde Datei vor einer bewussten Entscheidung erreicht. **Ersetzt die Sandbox nicht**; auch nach der Freigabe bleibt alles im isolierten Dienst, aktive Inhalte werden nie ausgeführt.
- **Nebenwirkungen:** PDFs aus Downloads/E-Mail brauchen einen Klick vor dem Bearbeiten. Tests mussten die Freigabe ausdrücklich setzen (`testsupport`, `architecture_test`).
- **Tests:** `v202_test` F1–F18 (Zone-Parser, alle Gründe, Vollständigkeit der Sperrliste, Oberfläche: lokale PDF frei, PDF mit JavaScript geschützt, Bearbeiten über `mutate` und `call` gesperrt, Dokument unverändert, Werkzeug bleibt «Lesen», Darstellen geht, Aktionen deaktiviert, Leiste/Zustand, Freigabe, Temp-Ordner, Einstellung, neues Dokument); `architecture_test` (eigener Prozess, echte Regeln).
- **Ergebnis:** bestanden (Linux).
- **Status:** BEHOBEN UND GETESTET (Linux); Lesen der Herkunftsmarkierung unter Windows **NICHT GETESTET** (Testplan W-PV).
- **Einschränkungen:** Fehlt die Herkunftsmarkierung (z. B. ältere Entpacker), greift nur der Ordner-/Inhaltsgrund.

## S2-08 – DLL-Laderichtlinie der Oberfläche
- **Schweregrad:** Niedrig
- **Dateien / Funktionen:** `dllguard.py` – neu `harden_image_loading`; `pdf_editor.py` (Start, Selbsttest, Abbruch im fertigen Programm); `build.py` – `selftest_problems`
- **Problem:** Der Dienst lädt keine DLLs von Netzwerkpfaden/mit niedriger Integrität (Startattribut), die Oberfläche schon.
- **Änderung:** `SetProcessMitigationPolicy(ProcessImageLoadPolicy, NoRemoteImages|NoLowMandatoryLabelImages)` direkt nach der sicheren Suchreihenfolge, Abfrage zur Bestätigung; fehlt sie → fertiges Programm startet nicht; Build-Selbsttest verlangt `image_load`.
- **Begründung:** verhindert Nachladen untergeschobener DLLs aus Freigaben oder «Mark-of-the-Web»-Sandboxen. Bewusst **nicht**: «System32 bevorzugen» (ältere System-C++-Laufzeit würde Qt brechen), «Erweiterungspunkte sperren» (Bedienungshilfen/Eingabemethoden).
- **Nebenwirkungen:** Programm aus einem Netzwerkordner zu starten funktioniert nicht mehr vollständig (gewollt).
- **Tests:** `v202_test` D1–D2, `qt_test` (zwei neue Abweichungsfälle im Selbsttest-Bericht).
- **Status:** BEHOBEN, ABER NICHT GETESTET (Testplan W-DLL).

## S2-09 – Begriff-Schwärzung und Bilder (F09/O4)
- **Schweregrad:** Mittel (irreführende Erfolgsmeldung, Auftrag §8/§14)
- **Dateien / Funktionen:** `service.py` – `op_verify_saved`; `engine.py` – neu `image_object_count`, `IMAGES_NOT_SEARCHABLE`; `secstate.py` – `redaction_report_lines`
- **Problem:** Wurden **Begriffe** geschwärzt, meldete die Endprüfung «✓ SCHWÄRZUNG VERIFIZIERT», auch wenn die Datei Bilder enthält, in denen derselbe Begriff als Bild-Text (Scan) stehen kann – das wird nicht geprüft (keine OCR).
- **Änderung:** Enthält die gespeicherte Datei Bildobjekte und wurden Begriffe geschwärzt, erhält die Endprüfung den offenen Punkt «Bildinhalte: n Bildobjekt(e) … ohne Texterkennung (OCR) nicht prüfbar» → Urteil «nicht verifizierbar», Begriffszeile mit ⚠ statt ✓. Flächen-Schwärzung (Bildpunkte in der Fläche ersetzt und abgeglichen) ist davon nicht betroffen.
- **Begründung:** «Eine nicht überprüfbare Schwärzung darf niemals als vollständig erfolgreich dargestellt werden.»
- **Nebenwirkungen:** Begriff-Schwärzungen in Dokumenten mit Bildern (auch Logos) werden «nicht verifizierbar» gemeldet; das Speichern verlangt dann – wie bisher bei offenen Punkten – eine ausdrückliche Bestätigung.
- **Tests:** `v202_test` E2-1..3 (frischer Dienst: mit Bild «nicht verifizierbar», ohne Bild «verifiziert», Berichtzeilen); `redaction_test`, `textredact_test`, `review_test` unverändert bestanden.
- **Status:** TEILWEISE MITIGIERT (ehrliche Meldung; Bildinhalte selbst bleiben ungeprüft – OCR im Dienst wäre eine künftige Erweiterung).

## S2-10 – KI-Bewertungen ohne menschliche Bestätigung (O13)
- **Schweregrad:** Mittel (Auftrag §12: «KI-generierte Einschätzungen dürfen keine menschlich zu bestätigenden Sicherheitsausnahmen ersetzen»)
- **Datei / Funktion:** `cve_check.py` – neu `needs_owner_confirmation`, `evaluate`, `format_report`; `cve_review.json` – `_info`
- **Problem:** Ausnahmen mit «KI-gestützt, vom Inhaber zu bestätigen» galten sofort als gültig und liessen `--release` passieren.
- **Änderung:** Einträge mit `ai_assessed: true` oder «KI» in `exception.reviewed_by` brauchen für `--release` zusätzlich `owner_confirmed: "JJJJ-MM-TT"` (nicht in der Zukunft). Fehlt es: Problem «KI-gestützte Bewertungen ohne Bestätigung …» → Release blockiert; ohne `--release` nur Hinweis.
- **Nebenwirkungen:** `build.py --release` blockiert, bis der Inhaber die 12 betroffenen Einträge (Liste in `CVE_REVIEW.md`) durchgesehen hat.
- **Tests:** `v202_test` H2–H5; `deps_test` (echte Liste: Sperre greift), `qt_test`.
- **Status:** BEHOBEN UND GETESTET (Sperre). Die Bestätigung selbst: **WEITERHIN OFFEN** (nur der Inhaber).

## S2-11 – OSV-2026-962 (HarfBuzz, O14)
- **Schweregrad:** Mittel (laut OSV)
- **Datei:** `cve_review.json` (neuer Eintrag, Prüfvermerk harfbuzz 2026-12-08); Nachweis `docs/nachweise/2.0.2/harfbuzz-osv-2026-962.txt`
- **Problem:** Nicht initialisierter Wert in `iup_delta_optimize` (Subsetter beim Instanziieren variabler Schriften). Betroffen 11.5.0–14.3.1, Korrektur ab 14.4.0 (Commit 6c2107ac). Verwendet: HarfBuzz 13.1.1. Die Online-Prüfung des Windows-Builds 2.0.1 meldete den Eintrag als offen/blockierend.
- **Prüfung (statisch, MuPDF 1.28.7, Commit 7f219ad8):** `Makelists` übersetzt `hb-subset*.cc` inkl. `hb-subset-instancer-iup.cc`; MuPDF ruft aber ausschliesslich Shaping-Funktionen auf (`hb_shape`, `hb_buffer_*`, `hb_ft_font_create`, `hb_font_destroy`, `hb_language_from_string`); kein `hb_subset*`. Die Python-Bindung stellt keine `fzhb_*`-Funktion bereit (Test H6). Schriften-Subsetting der Engine ist eigener MuPDF-Code.
- **Änderung:** Eintrag mit `reachable: false`, Begründung, Quellen, `ai_assessed: true` (keine Ausnahme der KI).
- **Warum kein Update:** HarfBuzz ≥ 14 verlangt `hb-ot-fetch.cc`, das MuPDF 1.28.7 nicht übersetzt (`tools/build_pymupdf.py`); ein MuPDF-Wechsel ist ein eigenes Projekt mit Schwärzungs-Regressionstests.
- **Status:** TEILWEISE MITIGIERT – nicht erreichbar (KI-Bewertung), **Bestätigung durch den Inhaber offen**.
- **Möglicher weiterer Schritt:** `hb-subset*.cc` aus dem Engine-Bau entfernen (nur wenn der Windows-Build und alle Tests danach bestehen).

## S2-12 / S2-13 / S2-14 – dokumentierte, nicht geänderte Punkte
- **S2-12** (Info, `setup.iss` `[UninstallRun]`): `--remove-sandbox-profile` läuft mit den Rechten des (ggf. erhöhten) Deinstallationsprogramms und entfernt das AppContainer-Profil **dieses** Kontos. Bei Installation «für alle Benutzer» bleibt das Profil der Benutzer bestehen (leerer Ordner unter `%LOCALAPPDATA%\Packages\timo.pdfeditor.pdfservice` – wird bei Zustimmung durch `RemoveUserData` gelöscht). Keine Sicherheitslücke. Status: WEITERHIN OFFEN.
- **S2-13** (Info): «Nur für mich» installiert in einen Ordner, den Programme des Benutzers ändern können; dort schützt die Positivliste nicht vor Schadsoftware **desselben** Kontos (sie kann Liste und DLLs gemeinsam ändern). Empfehlung: Installation für alle Benutzer (Standard). Status: WEITERHIN OFFEN (dokumentiert).
- **S2-14** (Info): PySide6/shiboken6 6.12.1 ist auf PyPI verfügbar (Update-Bericht 08.12.2026). 6.11.3 hat keine offenen Lücken in den enthaltenen Modulen (Ausnahmen betreffen nicht enthaltene Module). Update nur mit vollständigem Windows-Test. Status: WEITERHIN OFFEN.

---

## Geänderte und neue Dateien

| Datei | Art | Bezug |
|---|---|---|
| `boxes.py` | geändert | S2-01 |
| `security.py` | geändert | S2-02 |
| `sandbox.py` | geändert | S2-03, S2-04 |
| `limits.py` | geändert | S2-03 |
| `dllguard.py` | geändert | S2-08 |
| `engine.py` | geändert | S2-06, S2-09 |
| `service.py` | geändert | S2-09 |
| `secstate.py` | geändert | S2-06, S2-07, S2-09 |
| `protectedview.py` | **neu** | S2-07 |
| `pdf_editor.py` | geändert | S2-07, S2-08, Version 2.0.2 |
| `cve_check.py` | geändert | S2-10 |
| `cve_review.json` | geändert | S2-10, S2-11 |
| `build.py` | geändert | S2-04, S2-07, S2-08 |
| `installer/setup.iss` | geändert | S2-04, S2-05 |
| `DOKUMENTATION.md` | geändert | 3.3, 3.4 |
| `tests/v202_test.py` | **neu** | alle |
| `tests/run_all.py`, `tests/testsupport.py`, `tests/architecture_test.py`, `tests/streams_test.py`, `tests/security_test.py`, `tests/qt_test.py`, `tests/deps_test.py` | geändert | Anpassungen (nie abgeschwächt) |
| `SECURITY_*.md`, `CVE_REVIEW.md`, `CHANGELOG.md`, `RELEASE_CHECKLIST.md`, `docs/nachweise/2.0.2/*` | **neu** | Dokumentation, Nachweise |

Nicht von dieser Überarbeitung, aber im ZIP bereits gegenüber dem letzten Commit geändert und unverändert übernommen: `build.bat`, `tools/build_pymupdf.py`, `tools/vm/1_INSTALLIEREN.bat`, `tools/vm/2_BAUEN.bat`, `tools/vm/3_DIAGNOSE.bat`, `updates.bat`.
