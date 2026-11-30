# PDF Editor 1.9.3 – Abhängigkeitssicherheit und zeichengenaues «Text schwärzen»

Stand 30.11.2026. Diese Datei beschreibt nur die Änderungen von 1.9.2 auf 1.9.3, mit dem vollständigen Prüfbericht. Die Gesamtbeschreibung steht in `DOKUMENTATION.md`.

> Es gibt keine vollständige Sicherheit und keine Garantie für Fehlerfreiheit. Was geprüft wurde und was nicht, steht unten.

## 1. Kurzfassung

- **Abhängigkeiten geprüft:** Alle direkten und indirekten Pakete und die eingebauten C-Bibliotheken (MuPDF, Qt) wurden gegen PyPI/OSV, NVD, Debian/Ubuntu und die Hersteller geprüft. Alle Hashes wurden gegen pypi.org abgeglichen.
- **Keine Paketversion geändert.** Für keine gefundene Lücke gibt es eine verfügbare, nachweislich korrigierte Version, die das Programm nicht beschädigt. Für alle übrigen Pakete ist keine Lücke bekannt.
- **CVE-2026-112036 (MuPDF) bleibt offen**, ist aber eingedämmt: Die Signier-Funktionen der PDF-Engine, über die allein die Lücke erreichbar ist, sind im Programm gesperrt.
- **pip** wird beim Bauen zuerst auf 26.3 (mit Hash) gebracht. Die mit Python gelieferte pip-Version kann bekannte Lücken haben.
- **Python-Mindestversion für den Build ist jetzt 3.11:** fonttools 4.68.0 verlangt 3.11; mit 3.10 wäre die Installation fehlgeschlagen.
- **Automatische CVE-Prüfung beim Bauen** (`cve_check.py`): Ein Release mit kritischer, hoher oder unbekannter Lücke ohne begründete Ausnahme wird blockiert.
- **Bundle-Prüfung erweitert:** Bibliotheksversionen werden abgeglichen, die SBOM enthält die CVE-Ergebnisse.
- **«Text schwärzen» ist zeichengenau:** genau die überstrichenen Buchstaben, auch Teile eines Wortes.

## 2. Gefundene Sicherheitslücken

### 2.1 MuPDF (in PyMuPDF 1.28.2)

| CVE | Betroffen | Schweregrad | Auswirkung | Stand für 1.28.2 |
|---|---|---|---|---|
| **CVE-2026-112036** | MuPDF 1.28.0–1.28.5 | mittel (CVSS 4.3–5.3) | Double Free in `free_char_list` (Signatur-Sperre), Absturz | **betroffen, offen** – nur über Signier-Funktionen erreichbar, diese sind gesperrt |
| CVE-2026-7233 | bis 1.28.0 | mittel | Lesen ausserhalb des Speichers (CFF) | nicht betroffen |
| CVE-2026-3308 | bis 1.27.0 | hoch | Ganzzahlüberlauf beim Bildladen, Heap-Überlauf | nicht betroffen (seit 1.8.0) |
| CVE-2026-25556 | 1.23.0–1.27.0 | hoch (CVSS 7.5) | Double Free (Barcode) | nicht betroffen |
| CVE-2026-40505 | vor 1.27 | niedrig | ANSI-Injektion in `mutool` | nicht betroffen (mutool nicht enthalten) |

Quellen:
- CVE-2026-112036: VulDB, OSV (UBUNTU-CVE-2026-112036), Debian Security Tracker
- CVE-2026-3308: CERT/CC VU#951662
- CVE-2026-25556: OSV
- CVE-2026-7233 und CVE-2026-40505: Debian Security Tracker
- Erreichbarkeit von CVE-2026-112036: Hinweis zum öffentlichen Beispiel-Angriff (Ghostscript-Fehler 709768), zitiert in zotero-mupdf-compress Issue #34. Erreichbar nur über `pdf_sign_signature_with_appearance()` → `enact_sig_locking()`, nicht über Öffnen oder Darstellen.

### 2.2 Qt 6.12.0 (in PySide6-Essentials 6.12.0)

| CVE | Modul | Auswirkung | Im Programm? | Behoben in |
|---|---|---|---|---|
| CVE-2026-105924 | Qt Core (QCborValue → JSON) | NULL-Zeiger, Absturz | Modul ja, Funktion **nicht verwendet** | Qt 6.12.1 |
| CVE-2026-116337 | Qt Network | Speicherverbrauch | nein | 6.12.1 |
| CVE-2026-110944 | Qt HTTP Server | Speicherverbrauch | nein | 6.12.1 |
| CVE-2026-114366 | Qt WebSockets | Informationspreisgabe | nein | 6.12.1 |
| CVE-2026-111487 | Qt3D (assimp) | Schreiben ausserhalb des Speichers | nein | 6.12.1 |
| CVE-2026-100140 | Qt5Compat (XML) | Ganzzahlüberlauf | nein | 6.12.1 |
| CVE-2026-101201 | Qt Core (JSON-Lesen) | Lesen ausserhalb des Speichers | Funktion nicht verwendet | Stand für 6.12.0 in den Quellen unklar |

Quellen: Qt-Wiki «List of known vulnerabilities in Qt products», Qt-Sicherheitshinweise. Den Schweregrad nennen die Qt-Hinweise nicht; er gilt deshalb als «unbekannt».

### 2.3 Python-Pakete (Abfrage pypi.org, Daten aus OSV, 30.11.2026)

**Programm:**

| Paket | Version | Bekannte Lücken |
|---|---|---|
| pymupdf | 1.28.2 | keine |
| PySide6-Essentials | 6.12.0 | keine |
| shiboken6 | 6.12.0 | keine |
| fonttools | 4.68.0 | keine |

**Nur zum Bauen:**

| Paket | Version | Bekannte Lücken |
|---|---|---|
| pyinstaller | 6.22.3 | keine |
| pyinstaller-hooks-contrib | 2026.10 | keine |
| altgraph | 0.17.5 | keine |
| packaging | 26.4 | keine |
| pefile | 2024.8.26 | keine |
| pywin32-ctypes | 0.2.3 | keine |
| setuptools | 84.2.1 | keine |
| pip | mit Python geliefert (z. B. 25.1.1) | **bis zu 6 CVEs**: CVE-2025-8869, CVE-2026-1703, -3219, -6357, -8643, -13346 (behoben bis 26.2) |
| pip | **26.3** (neu festgelegt) | keine |

Indirekte Abhängigkeiten (Requires-Dist laut PyPI):
- PySide6-Essentials → shiboken6.
- PyInstaller → altgraph, packaging, pefile, pywin32-ctypes, setuptools, pyinstaller-hooks-contrib.
- Alle sind festgelegt. pymupdf und fonttools haben keine Pflicht-Abhängigkeiten.

## 3. Versionen alt → neu

| Komponente | Alt | Neu | Grund |
|---|---|---|---|
| PyMuPDF / MuPDF | 1.28.2 / 1.28.2 | **unverändert** | Siehe Abschnitt 4 |
| PySide6-Essentials / shiboken6 (Qt) | 6.12.0 | **unverändert** | 6.12.1 ist auf PyPI nicht verfügbar (6.12.0 ist die neueste Version) |
| fonttools | 4.68.0 | **unverändert** | Keine Lücke bekannt; 4.69.1 hat keinen belegten Sicherheitsgrund, also kein ungeprüftes Update |
| PyInstaller und Build-Pakete | wie 1.9.2 | **unverändert** | Keine Lücke bekannt |
| pip (Build) | nicht festgelegt (Version des installierten Python) | **26.3**, mit Hash | Bekannte Lücken in älteren pip-Versionen |
| Python (Build) | 3.10–3.15 | **3.11–3.15** | fonttools 4.68.0 verlangt ≥ 3.11 |

## 4. Warum PyMuPDF nicht aktualisiert wurde

PyMuPDF 2.2 mit MuPDF 1.28.6 ist die neueste Version auf PyPI. Sie wurde erneut getestet:

- **Keine Korrektur für CVE-2026-112036:** Laut Versionshinweis aktualisiert MuPDF 1.28.6 nur die mitgelieferte Brotli-Bibliothek; der Korrektur-Commit ist dort nicht erwähnt. MuPDF 1.28.7 (25.11.2026) gibt es noch in keiner PyMuPDF-Version.
- **Die Schwärzung wird falsch:** Text nach einer geschwärzten Stelle verschiebt sich nach links, z. B. «AG» von x = 200.7 auf x = 190.7.
  - Die eigene Schwärzungsprüfung findet danach Text in der geschwärzten Fläche und bricht ab: «Text in der geschwärzten Fläche gefunden».
  - Mit PyMuPDF 2.2 brechen `tests/review_test.py` und `tests/textredact_test.py` ab, und viele Prüfungen schlagen fehl.

Ein Update würde also die Schwärzung beschädigen, ohne die Lücke zu schliessen. Darum bleibt 1.28.2, und die Lücke wird eingedämmt (Abschnitt 5.1).

## 5. Änderungen im Code

### 5.1 CVE-2026-112036 eingedämmt – `security.py`

- **Neu: `disable_signing_api()`, wird beim Laden ausgeführt.** Ersetzt in der PDF-Engine (`pymupdf.mupdf`) alle Funktionen und Methoden `pdf_sign_signature*`, `pdf_signature_set_value`, `pdf_create_signature_widget` und `pdf_clear_signature` (auch die `ll_`-Varianten) durch eine Sperre (`SecurityError`). Gesperrt werden 15 Einträge.
- **Begründung:** Die Lücke ist nur über diese Funktionen erreichbar. Der PDF Editor signiert nicht digital (die «Unterschrift» ist ein Bild). Die Sperre verhindert, dass künftiger Code sie versehentlich verwendet.
- **Selbsttest:** `pdf_editor.py --selftest-security` prüft die Sperre; der Build bricht ab, wenn sie im fertigen Programm fehlt.
- **Nebenwirkung:** keine, die Funktionen wurden nie verwendet. PDFs mit Signaturfeldern lassen sich weiterhin öffnen, anzeigen, bearbeiten und speichern (getestet).
- **Grenze:** Die Sperre wirkt im Python-Code des Programms. Interne C-Aufrufe der Engine ändert sie nicht; ein solcher Pfad zur Lücke ist nach den Quellen beim Öffnen und Darstellen nicht vorhanden.

### 5.2 CVE-Prüfung beim Bauen – `cve_check.py`, `cve_review.json` (neu), `build.py`

**Quellen der Prüfung:**
- `cve_review.json`: geprüfte Liste für MuPDF und Qt mit Versionsbereich, Schweregrad, Erreichbarkeit, Quellen und Ausnahmen. Eine Ausnahme braucht Grund, Prüfer, Datum und ein Ablaufdatum (höchstens ein Jahr).
- pypi.org: Feld `vulnerabilities` für **jedes** installierte Paket der Build-Umgebung, auch pip und setuptools.

**Regeln:**

| Fall | Normaler Build | Release-Build |
|---|---|---|
| Lücke kritisch, hoch oder unbekannt, ohne gültige Ausnahme | Warnung | Abbruch |
| Online-Prüfung fehlgeschlagen oder `--cve-offline` | Warnung | Abbruch (fail-closed) |
| Lücke mittel oder niedrig | im Bericht | im Bericht |

Gleiche Lücken unter mehreren Kennungen (GHSA/PYSEC) werden einmal gezählt.

**Ergebnisse:** `output\cve-report.json` und der Abschnitt `vulnerabilities` der SBOM. Darin steht `not_affected` mit `code_not_reachable`, wenn eine Lücke nachweislich nicht erreichbar ist.

**`build.py`:**
- `run_cve_check()` läuft vor dem Bauen.
- `binary_inventory()` erfasst alle DLL/so/pyd mit SHA-256 und unter Windows mit Dateiversion (pefile). Weichen die Qt- oder Python-Bibliotheken von der Version der Build-Umgebung ab, bricht der Build ab.
- `FORBIDDEN_BUNDLE` sperrt zusätzlich: Qt HTTP Server, WebSockets, Qt3D, Qt5Compat, CoAP, QML/Quick, libssl und libcrypto.

**Netzwerk:** Beim Bauen wird zusätzlich pypi.org abgefragt, dieselbe Quelle wie pip. Im fertigen Programm gibt es keine Netzwerkverbindung, und `cve_check.py` ist nicht im Programm enthalten.

### 5.3 pip und Python-Version – `requirements-pip.txt` (neu), `build.bat`

`build.bat` installiert zuerst pip 26.3 mit `--require-hashes` und danach alle anderen Pakete. Die Python-Prüfung verlangt jetzt 3.11–3.15.

### 5.4 «Text schwärzen» zeichengenau – `security.py`, `pdf_editor.py`

**`security.py`:**
- `page_chars()` liefert alle Zeichen mit Rechteck und Grundlinie.
- `text_redaction_rects()` arbeitet mit Zeichen statt Wörtern: Je zusammenhängender Auswahl pro Zeile entsteht eine Fläche.
- Bis zu 12 Flächenvarianten (Einzug oben/unten und links/rechts) werden an einer Seitenkopie probeweise geschwärzt. Übernommen wird eine Variante nur, wenn **genau** die ausgewählten Zeichen verschwinden, verglichen über Zeichen und Grundlinien-Position.

**`pdf_editor.py`:**
- `chars()` mit Zwischenspeicher, `select_chars()`, `select_char_lines()` für die Vorschau.
- `text_redaction_rects()` nutzt die Zeichenauswahl. Hinweistexte sind angepasst.

**Nebenwirkung:** Die Auswahl beginnt und endet genau am Zeichen unter dem Mauszeiger. Wer ein ganzes Wort schwärzen will, zieht vom ersten bis zum letzten Buchstaben. Liegen die Punkte zwischen Zeichen, gilt das nächstgelegene Zeichen.

## 6. Tests

### 6.1 Neue und erweiterte Tests

- **`tests/deps_test.py` (neu, 39 Prüfungen):**
  - Abhängigkeitsdateien: feste Versionen, Hashes, nur PyPI, pip zuerst, Python-Mindestversion passt zu allen Paketen
  - getestete Versionen = festgelegte Versionen
  - CVE-Prüfung: Versionsbereiche, CVSS → Schweregrad, Ausnahmen (gültig/abgelaufen/unvollständig), Release-Blockade, Duplikate, zurückgezogene Meldungen, fail-closed ohne Netz, beschädigte Liste, echte Liste mit echten Versionen
  - CVE-2026-112036: Funktionen und Methoden gesperrt; ein PDF mit Signaturfeld und Sperr-Wörterbuch wird im Prüfprozess geprüft, geöffnet, dargestellt, bearbeitet und gespeichert
  - Qt-Lücken: kein QCbor/QJson und keine betroffenen Module im Quelltext, Module im Bundle verboten, nicht geladen
  - grosse PDFs: 3000 Seiten, 14'400-pt-Seite (Darstellung auf 40 Mio. Pixel begrenzt), 20'000 zusätzliche Objekte, Objekt-Grenze im Prüfprozess
- **`tests/textredact_test.py` (34 → 42):** Teil eines Wortes, einzelner Buchstabe, Ziffern über ein Leerzeichen, mehrzeilig mit Start und Ende mitten im Wort, zeichengenaue Vorschau, Anwenden mit unveränderter Position aller übrigen Zeichen.
- **Bestehende Tests:** auf die zeichengenaue Prüfung angepasst.

### 6.2 Ausgeführte Tests und Ergebnisse

Umgebung: Linux, Python 3.13.18, PyMuPDF 1.28.2, PySide6 6.12.0, offscreen, temporäre Ordner, nur selbst erzeugte PDFs.

| Test | Ergebnis |
|---|---|
| `run_all.py`, normal | **421/421**, «ERGEBNIS: alle Tests bestanden» |
| `run_all.py` **ohne jede Netzwerkverbindung** (eigener Netzwerk-Namensraum, `unshare -rn`, nachweislich kein Netz) | **421/421 bestanden** |

Einzelergebnisse:

| Testdatei | Bestanden |
|---|---|
| security | 39 |
| function | 28 |
| pages | 19 |
| boxes | 38 |
| objects | 55 |
| hardening | 60 |
| redaction | 65 |
| review | 36 |
| textredact | 42 |
| deps | 39 |

Weitere ausgeführte Prüfungen:

| Prüfung | Ergebnis |
|---|---|
| Zeichengenaue Schwärzung, eigener Lauf | 120 Fälle (5 Schriften × 3 Zeilenabstände × 8 Teilwörter): alle genau, keiner abgelehnt |
| `cve_check.py --release` (online gegen pypi.org) | 11 Pakete geprüft, «Ergebnis: ok»: CVE-2026-112036 offen (mittel, nicht erreichbar), Qt-Lücken mit Ausnahme |
| Gegenprobe: Umgebung mit pip 25.1.1 | Release **blockiert**, 6 pip-CVEs mit Version der Korrektur |
| `build.py --release --cve-offline` | Release **blockiert** (fail-closed) |
| Hashes aller 12 Pakete gegen pypi.org | alle stimmen, jeweils Windows-Wheel; pip 26.3 testweise mit `--require-hashes` installiert |
| PyInstaller-Build unter Linux | erfolgreich, siehe unten |
| PyMuPDF 2.2 (Gegenprobe) | `review_test` und `textredact_test` brechen ab (Schwärzung nicht bestätigt) |

Einzelergebnisse des PyInstaller-Builds unter Linux:
- CVE-Prüfung lief zuerst.
- Prüfprozess: «Ressourcengrenzen aktiv und bestätigt».
- Signier-Funktionen im fertigen Programm gesperrt.
- Netzwerksperre wirksam.
- 190 Bibliotheken erfasst, Qt- und Python-Version stimmen.
- SBOM mit CVE-Abschnitt (8 Einträge).

### 6.3 Nicht ausgeführte Tests

Mangels Windows-11-Umgebung gibt es dafür **keine** Ergebnisse:

- Build unter Windows mit Inno Setup:
  - Dateiversionen der DLLs (pefile)
  - Versionsabgleich Qt6Core.dll / python3xx.dll
  - CVE-Prüfung mit dem dort installierten Python
- Installation und Deinstallation unter Windows 11:
  - «für alle» und «nur für mich»
  - Update 1.9.2 → 1.9.3
  - keine Reste, keine Autostart-Einträge
- Job-Objekt-Grenzen unter Windows
- Signatur mit signtool
- Funktion ohne Internet unter Windows: Firewall-Regel und Netzwerk getrennt. Unter Linux ist das mit einem Netzwerk-Namensraum geprüft.
- Bedienung mit Maus, Stift und Touch unter Windows (zeichengenaue Auswahl).

## 7. Erneute Sicherheitsprüfung nach den Änderungen

| Punkt | Ergebnis |
|---|---|
| CVE-2026-112036 | **weiterhin vorhanden** (MuPDF 1.28.2), eingedämmt: Erreichbarkeit gesperrt und getestet |
| CVE-2026-3308, -25556, -7233, -40505 | nicht betroffen (Versionsbereich, automatisch geprüft) |
| Qt-CVEs in 6.12.0 | **weiterhin vorhanden** in Qt; betroffene Module nicht im Programm (Build-Prüfung), QCborValue/JSON nicht verwendet (Quelltextprüfung). Begründete Ausnahmen bis 28.02.2027 |
| pip-CVEs beim Bauen | **behoben**: pip 26.3 festgelegt, online und per Gegenprobe geprüft |
| Python 3.10 | **behoben**: 3.10 hätte fonttools nicht installieren können; Mindestversion jetzt 3.11 |
| Neue Probleme durch die Änderungen | keine gefunden: alle 421 Tests bestanden, auch ohne Netz; das Programm baut weiterhin keine Netzwerkverbindung auf |
| Neues Netzwerk beim Bauen | Abfrage bei pypi.org (gleicher Server wie pip), offen dokumentiert, im Programm nicht vorhanden |

## 8. Verbleibende Risiken

- **MuPDF:**
  - CVE-2026-112036 bleibt offen, bis eine PyMuPDF-Version mit Korrektur **und** funktionierender Schwärzung erscheint.
  - Die in MuPDF enthaltenen Fremdbibliotheken (FreeType, HarfBuzz, OpenJPEG, jbig2dec, libjpeg, lcms2, zlib, Brotli, Gumbo, MuJS) wurden nicht einzeln auf Lücken geprüft. Ihre Versionen sind von aussen nicht sicher bestimmbar.
- **Qt:** Die Lücken in Qt 6.12.0 bestehen, bis PySide6 6.12.1 auf PyPI erscheint. Danach updaten, alle Tests ausführen und die Ausnahmen entfernen.
- **CVE-Prüfung:**
  - `cve_review.json` wird von Hand gepflegt. Ohne regelmässige Pflege veraltet sie; die Ausnahmen laufen am 28.02.2027 ab und blockieren dann den Release.
  - PyPI liefert keinen Schweregrad, deshalb können auch harmlose Funde den Release blockieren (Absicht: fail-closed).
- **Nicht automatisch geprüft:** die Python-Laufzeit selbst (`python3xx.dll`, Version steht in der SBOM) und Inno Setup.
- **Windows:** Das Windows-spezifische Verhalten ist ungetestet (Abschnitt 6.3).
- **Keine Garantie:** Es gibt keine vollständige Sicherheit und keine Garantie für Fehlerfreiheit.

## 9. Geänderte Dateien

| Datei | Änderung |
|---|---|
| `security.py` | `disable_signing_api`, `page_chars`, zeichengenaues `text_redaction_rects`, `_dry_run_removed` auf Zeichenebene |
| `pdf_editor.py` | Version 1.9.3; Zeichenauswahl (`chars`, `select_chars`, `select_char_lines`); Vorschau; Selbsttest prüft die Signatur-Sperre und meldet MuPDF/Qt |
| `build.py` | CVE-Prüfung, Bibliotheks-Inventar, erweiterte verbotene Module, CVE-Ergebnisse in der SBOM |
| `build.bat` | pip zuerst aus `requirements-pip.txt`, Python ≥ 3.11 |
| `cve_check.py`, `cve_review.json`, `requirements-pip.txt` | neu |
| `requirements.txt` | nur Kommentare (Prüfergebnis, Python ≥ 3.11) |
| `tests/deps_test.py` | neu |
| `tests/textredact_test.py`, `tests/run_all.py`, `make_docs.py` | angepasst bzw. ergänzt |
| `README.md`, `docs/DOKU_AKTUELL.md`, `docs/DOKU_VORLAGE.md`, `DOKUMENTATION.md`, `docs/AENDERUNGEN_1.9.3.md` | Dokumentation |

Nicht geändert: `boxes.py`, `dialogs.py`, `textengine.py`, `formula.py`, `theme.py`, `installer/setup.iss`, `requirements-build.txt`.

## 10. Update

1. Geänderte Dateien übernehmen und den Ordner `.venv` löschen. Er wird mit der neuen pip-Version neu aufgebaut.
2. `build.bat` ausführen. Python 3.11 bis 3.15 ist nötig.
3. Für ein Release: `set PDFEDITOR_RELEASE=1`, Zertifikat setzen, `build.bat`. Die CVE-Prüfung braucht dabei Zugriff auf pypi.org.
