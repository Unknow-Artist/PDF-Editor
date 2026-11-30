# PDF Editor 1.9.1 – Sicherheitsüberarbeitung von 1.9.0

Stand 30.11.2026. Diese Datei beschreibt nur die Änderungen von 1.9.0 auf 1.9.1. Die vollständige Beschreibung des Programms steht in `DOKUMENTATION.md`.

## Kurzfassung

Version 1.9.1 überarbeitet die Sicherheitsfunktionen von 1.9.0 defensiv. Neue Funktionen kommen nicht dazu, und die Bedienung bleibt gleich. Die Änderungen betreffen fünf Bereiche:

- **Schwärzungsprüfung:** Jede geschwärzte Fläche wird geprüft, auch wenn auf derselben Seite ein eigenes Textfeld steht. Was nicht geprüft werden kann, gilt nie still als geprüft. Wörter aus geschwärzten Flächen werden zusätzlich in allen weiteren PDF-Objekten und Datenströmen gesucht.
- **Eingebettete Dateien:** Sie werden im begrenzten Prüfprozess entpackt und durchsucht, nicht mehr im Hauptprogramm. Eingebettete PDFs werden vollständig durchsucht: Seitentext, Metadaten, Kommentare und Lesezeichen.
- **Isolation:** Das Hauptprogramm öffnet nur noch die Fassung, die der Prüfprozess neu geschrieben hat. Passwörter werden im Prüfprozess entsperrt.
- **Ressourcengrenzen fail-closed:** Kann der Prüfprozess seine Grenzen nicht aktivieren und bestätigen, wird die PDF nicht verarbeitet. Dasselbe gilt für den Build.
- **Build und Dateien:** Es gibt eine Stückliste (SBOM), einen Netzwerk-Selbsttest des fertigen Programms und eine Signaturprüfung auch der EXE. Änderungen an Dateien werden über den Inhalt erkannt (SHA-256). Das Aufräumen von Zwischendateien ist sicherer.

> Diese Version garantiert **keine** vollständige Sicherheit und keine absolute Schwärzung. Was geprüft wurde und was nicht, steht unten (Abschnitt 6 bis 9).

## 1. Was ändert sich für Benutzer

| Situation | 1.9.0 | 1.9.1 |
|---|---|---|
| Speichern eines geschwärzten Dokuments, bei dem ein Teil **nicht geprüft** werden konnte (z. B. ein Anhang in einem Binärformat) | Hinweis im Bericht, gespeichert wurde trotzdem | **eigene Rückfrage** «… konnte NICHT geprüft werden – trotzdem speichern?», Vorgabe **Nein**. Ohne Ja wird nicht gespeichert. |
| Gefundene Reste **und** nicht prüfbare Inhalte | eine gemeinsame Rückfrage | **zwei getrennte Rückfragen**; beide Ausnahmen werden getrennt gespeichert und bei der Endprüfung der Datei berücksichtigt |
| Schwärzungsbericht | «vollständig geprüft», auch wenn etwas fehlte | Abschnitte **«GEFUNDENE RESTE»** und **«NICHT GEPRÜFT»**; ist etwas nicht geprüft, steht «Prüfung … UNVOLLSTÄNDIG» |
| Passwortgeschützte PDF öffnen | Passwort im Hauptprogramm | Passwort wird im Prüfprozess eingegeben und geprüft; die Abfrage sieht gleich aus |
| «Dort ebenfalls entfernen?» beim Speichern | Metadaten, Lesezeichen, Kommentare usw. | zusätzlich in **weiteren PDF-Objekten** (z. B. private Einträge, unbekannte Datenströme) |

## 2. Geänderte Dateien

| Datei | Änderung |
|---|---|
| `security.py` | Prüfprozess (neues Protokoll, Neuschreiben, Anhänge, fail-closed), Flächenprüfung, Reste-Suche in Objekten/Datenströmen, Entfernen aus weiteren Objekten, Dateifingerabdruck, Aufräumen von Zwischendateien |
| `pdf_editor.py` | Version 1.9.1, Öffnen nur über den Prüfprozess, getrennte Ausnahmen, Endprüfung, Bericht, Seiten-Export, Selbsttest `--selftest-security` |
| `build.py` | SSL ausgeschlossen, Bundle-Prüfung (Prüfprozess, Selbsttest, Netzwerkmodule), Signaturprüfung der EXE, SBOM |
| `requirements.txt` | nur Kommentare: Ergebnis der Abhängigkeitsprüfung (Versionen und Hashes unverändert) |
| `tests/review_test.py` | **neu**, 36 Prüfungen, eine Gruppe je Befund |
| `tests/hardening_test.py` | Aufräumtest an die strengeren Regeln angepasst |
| `tests/run_all.py`, `make_docs.py` | neuer Test eingetragen |
| `docs/AENDERUNGEN_1.9.1.md` (neu), `docs/DOKU_AKTUELL.md`, `docs/DOKU_VORLAGE.md`, `DOKUMENTATION.md`, `README.md` | Dokumentation |

Nicht geändert: `boxes.py`, `dialogs.py`, `textengine.py`, `formula.py`, `theme.py`, `installer/setup.iss`, `requirements-build.txt`. Der Versionsvergleich im Setup (`CompareVersionStr`) vergleicht jeden Teil als Zahl und erkennt 1.9.1 > 1.9.0 ohne Änderung.

## 3. Änderungen im Einzelnen (Befund → Code-Stelle → Begründung → Nebenwirkungen)

### Befund 1 – Flächen wurden übersprungen, sobald ein eigenes Textfeld auf der Seite stand

- **Code:**
  - `security.region_words(doc, pno, rect)` (neu, Zeile ca. 695);
  - `security.redaction_audit` (ca. 1060);
  - `pdf_editor.MainWindow._regions_now` (ca. 1972), `_redaction_verifier` (ca. 2021), `_redaction_verifier_for_pages` (ca. 2921).
- **Neu:** Jede Fläche wird einzeln geprüft. Ausgenommen sind nur Wörter, die
  1. in einem eigenen Textfeld liegen, das **diese** Fläche überlappt, **und**
  2. zum Inhalt dieses Textfelds gehören.

  Fremder Text unter einem solchen Textfeld wird also erkannt. Bei Formel-Feldern weicht die Darstellung vom Quelltext ab; dort gilt nur die Feldfläche als ausgenommen. Der Seiten-Export prüft dieselben Flächen mit der neuen Seitennummerierung.
- **Begründung:** In 1.9.0 entfiel die ganze Prüfung einer Seite, sobald dort ein Textfeld stand. Ein Rest in der Fläche wäre unbemerkt geblieben.
- **Nebenwirkungen:** keine für die Bedienung. Ein Wort, das zugleich Teil des eigenen Textfelds in derselben Fläche ist, lässt sich nicht von einem Rest unterscheiden. Es steht dann aber sichtbar im eigenen Feld.

### Befund 2 – «nicht geprüft» wurde bei der Endprüfung ignoriert

- **Code:** `pdf_editor`: `_full_check` (ca. 1986), `_audit` (ca. 2003), `_confirm_unchecked` (ca. 2007), `_redaction_verifier` (ca. 2021), `_offer_sanitize` (ca. 2071), `_after_redacted_save` (ca. 2173), `extract_pages` (ca. 2896).
- **Neu:**
  - **Fail-closed:** Nicht prüfbare Inhalte führen zu einer eigenen Rückfrage (Vorgabe Nein). Ohne ausdrückliche Zustimmung wird nicht gespeichert.
  - **Getrennte Ausnahmen:** Die Zustimmungen werden getrennt gespeichert, in `_accepted_residue` (gefundene Reste) und `_accepted_unchecked` (nicht geprüfte Inhalte).
  - **Endprüfung:** Sie prüft die gespeicherte Zwischendatei erneut. Taucht dort ein **neuer** nicht prüfbarer Inhalt auf, wird nochmals gefragt.
  - **Bericht:** Er zeigt beides getrennt und behauptet bei Lücken keine vollständige Prüfung.
  - **Seiten-Export:** Er setzt beide Ausnahmen zurück und erlaubt keine Reste.
- **Begründung:** Der Bericht konnte «geprüft» melden, obwohl Teile nicht prüfbar waren.
- **Nebenwirkungen:** Dokumente mit Anhängen in Binärformaten (z. B. Bilder) lösen beim Speichern nach dem Schwärzen eine zusätzliche Rückfrage aus. «Dokument bereinigen» entfernt solche Anhänge.

### Befund 3 – Anhang-Prüfung im Hauptprozess, `probe_pdf()` falsch ausgewertet

- **Code:** `security`: `_probe_attachments` (ca. 1768), `_attachment_items`, `_pdf_texts`, `probe_attachments` (ca. 2003), `attachment_texts` (ca. 2016), `searchable_extras` (ca. 969), `purge_term` (ca. 1173). Entfernt wurden die alten Funktionen `_attachment_texts` und `_bytes_text`.
- **Neu:**
  - **Im Prüfprozess:** Eingebettete Dateien und Dateianhang-Kommentare werden nur noch im begrenzten Prüfprozess entpackt und durchsucht.
  - **Eingebettete PDFs:** Durchsucht werden Seitentext, Metadaten, XMP, Kommentare, Formularwerte und Lesezeichen, auch verschachtelt (bis zu 20 PDFs).
  - **Office-Dateien:** Nur die XML-Teile werden gelesen, über einen begrenzten ZIP-Lesevorgang (höchstens 5'000 Einträge).
  - **Grenzen:**

    | Grenze | Wert |
    |---|---|
    | Einzelner Anhang (entpackt) | 50 MB |
    | Alle Anhänge zusammen | 200 MB |
    | Zurückgegebener Text pro Anhang | 10 MB |

  - **Als «nicht geprüft» gemeldet** (mit Begründung): passwortgeschützte, beschädigte, zu grosse und nicht lesbare Anhänge sowie Binärformate.
  - **Rückgabe:** Der Prüfprozess liefert je Anhang eine Kennung; «entfernen» löscht genau diesen Anhang.
- **Begründung:** Der alte Code entpackte Anhänge im Hauptprozess und wertete das Ergebnis von `probe_pdf()` als Tupel aus, obwohl es ein Wörterbuch ist. Eingebettete PDFs wurden dadurch praktisch nicht durchsucht.
- **Nebenwirkungen:** Das Speichern eines geschwärzten Dokuments mit Anhängen braucht einen zusätzlichen Prüfprozess-Aufruf (wenige Sekunden).

### Befund 4 – Wörter aus geschwärzten Flächen wurden nicht in Rohdaten und Objekten gesucht

- **Code:** `security`: `_HEX_STR`, `_strings_in_object`, `_bounded_stream` (ca. 833), `pdf_residues` (ca. 874), `raw_occurrences`, `_purge_other_objects` (neu, ca. 1098), `purge_term`; `pdf_editor._full_check`.
- **Neu:** `pdf_residues` arbeitet in zwei Stufen.
  - **Streng** («Alle Treffer»-Begriffe): überall gesucht, auch in Inhaltsströmen und in den Rohdaten der Datei, in UTF-8, Latin-1 und UTF-16.
  - **Nicht streng** (Wörter aus geschwärzten Flächen): gesucht in allen Objekten und entpackten Datenströmen, die nicht sichtbar dargestellt werden, auch in Hex-Zeichenketten und UTF-16. Als ganze Wörter gelten Treffer in Seiteninhalten, Formular-Objekten, Schriften, Bildern, PDF-Namen (`/Name`) und Textfeld-Daten **nicht** als Fund. Dort ist dasselbe Wort an anderer Stelle legitim sichtbar; die Flächen selbst prüft Befund 1.
  - **Entpackgrenzen:** höchstens 20 MB je Datenstrom und 300 MB insgesamt. Datenströme mit anderen Filtern als FlateDecode, zu grosse und fehlerhafte Datenströme werden als «nicht durchsuchbar» gemeldet.
  - **Entfernen:** «Dort ebenfalls entfernen» ersetzt den Begriff zusätzlich in solchen Objekten und Datenströmen durch `XXXXX` (`_purge_other_objects`).
- **Während der Tests gefunden und behoben:** Der Ausdruck für Hex-Zeichenketten (`_HEX_STR`) übersah Zeichenketten, die direkt vor `>>` standen, z. B. `<FEFF…>>>` in kompakt geschriebenen Objekten. Er ist jetzt korrigiert.
- **Nebenwirkungen:**
  - Längere Prüfzeit bei sehr grossen Dateien (begrenzt durch die Entpackgrenzen).
  - `XXXXX` ersetzt den Begriff nur in nicht dargestellten Objekten; Seiteninhalte werden dort nicht verändert.
  - Bei Datenströmen mit Prädiktor wird `/DecodeParms` entfernt, weil der Datenstrom neu und ohne Prädiktor gespeichert wird.

### Befund 5 – Der Hauptprozess las die fremde PDF selbst noch einmal ein

- **Code:** `security`: `_probe_open`, `_probe_inspect` (ca. 1668), `probe_main` (ca. 1900), `_run_probe` (ca. 1956), `probe_document` (ca. 1983); `pdf_editor._safe_open` (ca. 1793).
- **Neu:** Der Prüfprozess erledigt alles, was mit der fremden Datei geschieht:
  - jede Seite darstellen (verkleinert auf höchstens 500'000 Pixel) und den Text lesen;
  - die PDF mit MuPDF vollständig **neu schreiben** (`garbage=1`, `deflate`) und diese Fassung zur Kontrolle selbst nochmals öffnen;
  - passwortgeschützte PDFs entsperren (das Passwort geht nur über die Pipe).

  Das Hauptprogramm öffnet ausschliesslich diese neu geschriebene Fassung. Protokoll: Kopfzeile (JSON) und Daten über stdin; Antwort über stdout mit Kennung, Längenangaben und den neu geschriebenen Bytes. Es entstehen keine Dateien.
- **Begründung:** In 1.9.0 parste der Hauptprozess die Originalbytes nach dem Prüfprozess erneut. Eine Datei, die nur beim zweiten Einlesen ein Problem auslöst, hätte das Hauptprogramm getroffen.
- **Nebenwirkungen:**
  - Das Öffnen dauert etwas länger, weil jede Seite einmal dargestellt wird.
  - Die geöffnete Fassung ist in Aufbau und Objektnummern neu geschrieben. Der Inhalt ist gleich, doch Speichern ergibt immer eine neu geschriebene Datei. Das war schon vorher die Regel, weil nie inkrementell gespeichert wird.
  - **Das Hauptprogramm stellt die neu geschriebene Fassung weiterhin selbst dar, bearbeitet und speichert sie.** Eine Lücke in der PDF-Engine, die auch die neu geschriebene Fassung auslöst, ist damit nicht ausgeschlossen.

### Befund 6 – Ressourcengrenzen nicht fail-closed

- **Code:** `security._limit_own_process` (ca. 1580), `probe_main`, `_run_probe`; `build.verify_bundle` (ca. 115).
- **Neu:** Der Prüfprozess setzt seine Grenzen und **liest sie danach zurück**.
  - **Windows:** Job-Objekt; geprüft mit `IsProcessInJob` und `QueryInformationJobObject` (Speicher, CPU-Zeit, keine weiteren Prozesse).
  - **Linux/macOS (Entwicklung):** `setrlimit`, geprüft mit `getrlimit`.

  Lassen sich die Grenzen nicht bestätigen, endet der Prüfprozess mit Code 3 und `limited: false`. Das Hauptprogramm verlangt `limited is True` und lehnt sonst mit verständlicher Meldung ab, auch wenn der Prüfprozess «erfolgreich» meldet. Der Build bricht ab, wenn der Prüfprozess im fertigen Programm die Grenzen nicht bestätigt.
- **Grenzen:** 3 GB Speicher, 120 s CPU-/Wartezeit; auf Windows zusätzlich keine weiteren Prozesse und eine niedrigere Priorität.
- **Nebenwirkungen:** Auf Systemen, auf denen Job-Objekte nicht verfügbar sind, öffnet das Programm keine PDFs mehr. Das ist gewollt.

### Befund 7 – Abhängigkeiten

| Paket | Version | Ergebnis der Prüfung |
|---|---|---|
| PyMuPDF / MuPDF | 1.28.2 / 1.28.2 | **CVE-2026-112036** (Double Free in `free_char_list`, Signatur-Sperre, MuPDF bis 1.28.5, CVSS 4.3–5.3) **betrifft diese Version.** Nach öffentlichen Angaben fehlt die Korrektur auch in MuPDF 1.28.6. PyMuPDF 2.x (MuPDF 1.28.6) wurde getestet: Beim Schwärzen verschiebt sich der Text **nach** der geschwärzten Stelle nach links. Das verfälscht Dokumente und gefährdet die Prüfung; der Test `review_test.py` B7 sichert dies ab. Es wurde **nicht** aktualisiert. |
| PySide6-Essentials / shiboken6 | 6.12.0 | keine geprüfte neuere Version verfügbar; unverändert |
| fonttools | 4.68.0 | unverändert |
| PyInstaller / hooks-contrib | 6.22.3 / 2026.10 | unverändert (nur Build) |
| Python | 3.10–3.15 | unverändert |

Versionen und SHA-256-Hashes sind unverändert. `requirements.txt` hat dazu nur Kommentare bekommen. Eindämmung der offenen Lücke: Jede fremde PDF durchläuft zuerst den begrenzten Prüfprozess und wird neu geschrieben (Befund 5). Das schliesst die Lücke **nicht**.

### Befund 8 – Dateisicherheit

- **Code:** `security`: `file_fingerprint` (ca. 215), `fingerprint_changed` (ca. 236), `cleanup_stale_temp` (ca. 246), `atomic_save` (ca. 283); `pdf_editor.save`.
- **Neu:**
  - **Änderungserkennung:** Externe Änderungen werden über **Grösse und SHA-256 des Inhalts** erkannt statt über Grösse und Änderungszeit.
  - **Aufräumen:** Es werden nur Dateien gelöscht, die alle Bedingungen erfüllen:
    - genau das eigene Namensmuster `.~pdfeditor-XXXXXXXX.tmp`;
    - eine normale Datei (kein Link);
    - älter als die Frist;
    - unter Linux/macOS dem eigenen Benutzer gehörend;
    - leer oder mit `%PDF-` beginnend.
  - **Absturzsicherheit:** Unter Linux/macOS wird nach dem Ersetzen zusätzlich der Ordner auf die Platte geschrieben (fsync).
- **Bewusst nicht geändert: Rechte der Zwischendatei unter Windows.** Die Zwischendatei liegt im Zielordner und erbt dessen Rechte. Nach dem Ersetzen wird sie zur Zieldatei. Eingeschränkte Rechte würden also die Rechte der fertigen Datei ändern, z. B. auf einem geteilten Laufwerk.
- **Verhalten bei Problemen** (bestehende Tests in `security_test.py`):

  | Problem | Verhalten |
  |---|---|
  | Absturz oder Stromausfall | Das Original bleibt unverändert oder ist vollständig ersetzt (Ersetzen in einem Schritt). Eine liegen gebliebene Zwischendatei wird später nach den obigen Regeln aufgeräumt. |
  | Keine Schreibrechte, Datei gesperrt | Fehlermeldung, das Original bleibt unverändert, die Zwischendatei wird gelöscht. |

- **Nebenwirkungen:** Beim Speichern wird die Zieldatei einmal gelesen, um den Hash zu bilden (bei sehr grossen Dateien messbar, aber kurz).

### Befund 9 – Build

- **Code:** `build.py`: PyInstaller-Aufruf (`--exclude-module ssl/_ssl`, ca. Zeile 91), `verify_bundle` (ca. 115), `verify_signature` (ca. 220), `write_sbom` (ca. 229); `pdf_editor.py` Selbsttest `--selftest-security` (ca. Zeile 18).
- **Neu:**
  - **Bundle-Prüfung:** Der Build bricht ab, wenn
    - der Prüfprozess im fertigen Programm nicht funktioniert oder die Grenzen nicht bestätigt;
    - der Selbsttest des fertigen Programms einen Netzwerkversuch zulässt oder Netzwerkmodule geladen hat;
    - `QtNetwork`, `http.client`, `urllib.request`, `ftplib` oder `smtplib` importierbar sind.
  - **Signatur:** Im Release-Modus wird die EXE nach dem Signieren mit `signtool verify /pa` geprüft; fehlt signtool, bricht der Build ab.
  - **SBOM:** Es entsteht eine Stückliste `output\PDF-Editor-<Version>-sbom.cdx.json` (CycloneDX 1.5):
    - Pakete mit Version, Lizenz und Hash;
    - ob ein Paket tatsächlich im Programm steckt (`required`, anhand der PyInstaller-Listen) oder nur beim Bauen gebraucht wird (`excluded`);
    - MuPDF- und Qt-Version;
    - jede Programmdatei mit SHA-256.
  - **Unverändert:** lokale Installation «nur für mich»; kein Autostart, keine Dienste, keine Telemetrie, keine Updates.
- **Nebenwirkungen:** keine für Benutzer; der Build dauert wenige Sekunden länger.

## 4. Neue Tests: `tests/review_test.py` (36 Prüfungen)

Nur selbst erzeugte Test-PDFs, ein eigener temporärer Ordner (wird gelöscht), Netzwerk gesperrt, Bildschirm «offscreen».

| Gruppe | Prüft |
|---|---|
| B1 (7) | Geheimnis geschwärzt, eigenes Textfeld weit ausserhalb → ein Rest in der Fläche wird in der **gespeicherten Datei** erkannt, gespeichert wird nicht; Textfeld «GESCHWÄRZT» in der Fläche ist erlaubt, fremder Text in derselben Fläche wird trotzdem erkannt; Seiten-Export mit und ohne Rest |
| B2 (6) | simulierter Fehler bei der Anhang-Prüfung → «nicht geprüft»; Nein = nicht gespeichert; Ja = gespeichert, Bericht mit «NICHT GEPRÜFT»/«UNVOLLSTÄNDIG» und ohne Vollständigkeits-Satz; Ausnahmen getrennt; ein **erst in der gespeicherten Datei** auftretender Prüffehler → Rückfrage, Nein = nicht gespeichert |
| B3 (9) | eingebettete PDF mit Geheimnis im Seitentext, nur in Metadaten, in einem Kommentar, in einem Lesezeichen → gefunden; passwortgeschützt, beschädigt, über der Grössengrenze → «nicht geprüft»; Entpack-Bombe (2 GB Nullen) → im Prüfprozess abgefangen, Hauptprozess-Speicher nicht gestiegen |
| B4 (5) | Geheimnis in privatem Katalog-Eintrag, komprimiertem Datenstrom und UTF-16-Hex-Zeichenkette → gefunden, Speichern blockiert; «entfernen» → gespeicherte Datei enthält den Begriff nirgends mehr (Objekte, Ströme, Rohdaten); kein Fehlalarm bei sichtbarem gleichem Wort oder PDF-Namen |
| B5 (3) | Hauptprozess öffnet nur die neu geschriebene Fassung (Markierung aus dem Original fehlt); manipulierte PDF (zu viele Anmerkungen) im Prüfprozess abgelehnt, Programm läuft, bisheriges Dokument bleibt; Passwort: falsch abgelehnt, richtig im Prüfprozess entsperrt, Hauptprozess erhält keine verschlüsselte Fassung |
| B6 (4) | simulierter Fehler beim Aktivieren der Grenzen (wie ein Job-Objekt-Fehler) → abgelehnt, auch über die Oberfläche; Erfolgsmeldung ohne `limited` → abgelehnt; Normalfall nennt die aktiven Grenzen |
| B7 (1) | Text nach einer geschwärzten Stelle bleibt an seiner Position (Schutz gegen das fehlerhafte Update) |
| B8 (2) | Inhalt bei gleicher Grösse und Änderungszeit geändert → erkannt; unverändert → kein Fehlalarm |

## 5. Ausgeführte Tests und Ergebnisse

Umgebung: Linux, Python 3.13, PyMuPDF 1.28.2 / MuPDF 1.28.2, PySide6 6.12.0, offscreen, isolierter temporärer Ordner, Netzwerk gesperrt.

| Test | Ergebnis |
|---|---|
| `security_test.py` | 39/39 bestanden |
| `hardening_test.py` | 60/60 bestanden |
| `function_test.py` | 28/28 bestanden |
| `pages_test.py` | 19/19 bestanden |
| `boxes_test.py` | 38/38 bestanden |
| `objects_test.py` | 55/55 bestanden |
| `redaction_test.py` | 65/65 bestanden |
| `review_test.py` (neu) | 36/36 bestanden |
| **Gesamt** `run_all.py` | **340/340**, «ERGEBNIS: alle Tests bestanden» |
| PyInstaller-Build (Linux, `build.py --no-installer`) | erfolgreich. Prüfprozess im fertigen Programm: «Ressourcengrenzen aktiv und bestätigt (rlimit)»; Selbsttest: Netzwerksperre wirksam, keine Netzwerk-/TLS-Module geladen; SBOM mit 206 Einträgen |
| Statische Prüfung (pyflakes) | keine Meldungen für die geänderten Dateien |

Beim ersten Lauf von `review_test.py` schlugen 5 Prüfungen fehl:

| Fehlschlag | Ursache | Lösung |
|---|---|---|
| 1 | Programmfehler: Textfeld-Ausnahme zu breit | `region_words` behoben |
| 1 | Programmfehler: Hex-Zeichenkette vor `>>` nicht gefunden | `_HEX_STR` behoben |
| 1 | Fehlende Funktion: Entfernen aus weiteren Objekten | `_purge_other_objects` ergänzt |
| 2 | Testablauf (Reihenfolge der Rückfragen, Testdatei enthielt das Geheimnis zusätzlich im Anhang) | Tests korrigiert |

Danach liefen alle Tests erneut vollständig durch.

## 6. Nicht ausgeführte Tests

Mangels Windows-11-Testumgebung wurden folgende Tests **nicht** ausgeführt. Es gibt dafür **keine** Ergebnisse:

| Bereich | Nötiger Test |
|---|---|
| Job-Objekt | `pdf_editor.py --pdf-probe` unter Windows 11: Grenzen aktiv und per `QueryInformationJobObject` bestätigt; Absturz bei mehr als 3 GB; kein Kindprozess möglich |
| Build unter Windows | `build.bat` mit Inno Setup: Bundle-Prüfung, Selbsttest, SBOM, `.sha256` |
| Signatur | Release-Modus mit Zertifikat: EXE, Setup und Deinstallationsprogramm signiert, `signtool verify /pa` erfolgreich; ohne signtool bricht der Build ab |
| Setup | Installation für alle Benutzer / nur für mich, Update 1.9.0 → 1.9.1, Abbruch bei Downgrade, Deinstallation ohne Reste, keine Autostart-Einträge/Dienste/Aufgaben (Autoruns) |
| Dateien unter Windows | Speichern auf gesperrte Datei, Netzlaufwerk, Ordner ohne Schreibrecht; Rechte der gespeicherten Datei (`icacls`) unverändert |
| DPAPI | Unterschrift speichern/laden unter Windows |
| Netzwerk | Firewall-Regel und Resource Monitor während Öffnen/Speichern |

## 7. Status je Befund (nach erneuter Code-Prüfung)

| # | Befund | Status |
|---|---|---|
| 1 | Flächen bei eigenem Textfeld übersprungen | **behoben und durch Test bestätigt** (B1, auch für den Seiten-Export) |
| 2 | «nicht geprüft» in der Endprüfung ignoriert | **behoben und durch Test bestätigt** (B2) |
| 3 | `probe_pdf()` falsch ausgewertet, eingebettete PDFs unzureichend geprüft, Entpacken im Hauptprozess | **behoben und durch Test bestätigt** (B3) |
| 4 | Wörter aus Flächen nicht in Objekten/Datenströmen gesucht | **behoben und durch Test bestätigt** (B4). Datenströme mit anderen Filtern als FlateDecode bleiben nicht durchsuchbar und werden so gemeldet. |
| 5 | Hauptprozess parst die fremde PDF erneut | **nicht abschliessend beurteilbar.** Verbessert und getestet (B5): Der Hauptprozess öffnet nur noch die neu geschriebene Fassung. Darstellung, Bearbeitung und Speichern laufen aber weiterhin im Hauptprozess mit derselben PDF-Engine. |
| 6 | Ressourcengrenzen nicht fail-closed | **behoben und durch Test bestätigt** für Linux/macOS (B6, Build). Für **Windows** (Job-Objekt-Prüfung): **geändert, aber noch nicht ausreichend getestet** |
| 7 | Abhängigkeiten / CVE-2026-112036 | **weiterhin vorhanden.** Kein Update ohne Funktionsfehler verfügbar (geprüft, B7). Eingedämmt durch den Prüfprozess, nicht behoben. |
| 8 | Dateisicherheit | **geändert, aber noch nicht ausreichend getestet.** Fingerabdruck und Aufräumen sind durch Tests bestätigt (B8, `hardening_test.py`). Windows-Rechte bewusst unverändert (Begründung oben); Windows-Verhalten nicht getestet. |
| 9 | Build: SBOM, Netzwerk, Signatur | **geändert, aber noch nicht ausreichend getestet.** Unter Linux gebaut und geprüft; Windows-Build und Signatur nicht getestet. |
| 10 | Tests nur mit eigenen Dateien, isoliert | umgesetzt: alle Tests erzeugen ihre Dateien selbst, arbeiten in einem temporären Ordner und löschen ihn danach. Nicht ausgeführte Tests: Abschnitt 6. |

## 8. Neue Risiken durch die Änderungen

- **Strengere Rückfragen:** Wer bisher geschwärzte Dokumente mit Binär-Anhängen gespeichert hat, wird jetzt zusätzlich gefragt. Mit «Nein» wird nicht gespeichert.
- **Neu geschriebene Fassung:** Sehr ungewöhnliche, aber gültige PDFs könnten nach dem Neuschreiben anders aussehen; MuPDF repariert dabei auch. Das wird beim Öffnen wie bisher als «repariert» gemeldet.
- **`_purge_other_objects`:** Das Ersetzen von Zeichenketten in privaten Objekten kann Daten anderer Programme (z. B. private Anwendungsdaten) unbrauchbar machen. Das geschieht nur nach der ausdrücklichen Zustimmung «Dort ebenfalls entfernen».
- **Plattformen ohne Job-Objekt:** PDFs lassen sich dort nicht mehr öffnen (fail-closed).
- **Mehr Rechenzeit:** Öffnen (alle Seiten werden einmal dargestellt) und Speichern nach dem Schwärzen (Datenstrom-Suche) dauern länger.

## 9. Verbleibende Risiken

- **CVE-2026-112036** in MuPDF ist offen (Befund 7).
- **Isolation:** Der Hauptprozess verarbeitet die neu geschriebene PDF weiterhin selbst (Befund 5). Der Prüfprozess läuft mit den Rechten des Benutzers; es gibt keine Sandbox und keine niedrigere Integritätsstufe.
- **Nicht durchsuchbar:** Datenströme mit anderen Filtern als FlateDecode, Bilder (keine Texterkennung), Schriften, Binär-Anhänge und passwortgeschützte Anhänge. Diese werden als «nicht geprüft» gemeldet, nicht verschwiegen.
- **Kurze Wörter:** Wörter mit weniger als 4 Zeichen werden ausserhalb der Fläche nicht einzeln gesucht.
- **Netzwerksperre:** Sie wirkt nur im Programm, nicht im Betriebssystem; dafür ist eine Firewall-Regel nötig.
- **Windows-spezifisches Verhalten** (Job-Objekt, Signatur, Setup, Rechte) ist ungetestet (Abschnitt 6).
- **Keine Garantie:** Es gibt keine vollständige Sicherheit und keine absolute Schwärzungsgarantie. Bei vertraulichen Dokumenten das Ergebnis zusätzlich mit einem anderen PDF-Programm kontrollieren.

## 10. Update

1. Geänderte Dateien in den Projektordner kopieren (siehe Abschnitt 2).
2. `.venv\Scripts\python.exe tests\run_all.py` muss «alle Tests bestanden» melden (340 Prüfungen).
3. `build.bat` ausführen. Ergebnis: `output\PDF-Editor-Setup-1.9.1.exe`, `.sha256` und `PDF-Editor-1.9.1-sbom.cdx.json`.
4. Setup ausführen; es ersetzt 1.9.0, die Einstellungen bleiben.
