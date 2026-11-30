# PDF Editor 1.9.4 – Qt/PySide6: Sicherheitsprüfung und Versionsentscheidung

Stand 30.11.2026. Diese Datei beschreibt die Änderungen von 1.9.3 auf 1.9.4 mit dem vollständigen Prüfbericht. Die Gesamtbeschreibung steht in `DOKUMENTATION.md`.

> Es gibt keine vollständige Sicherheit. Die Windows-11-Tests (Abschnitt 8) sind **nicht** durchgeführt; bis dahin gilt dieser Stand als unter Linux geprüft, nicht als freigegeben.

## 1. Gewählte Version

| Paket | Alt | Neu |
|---|---|---|
| PySide6-Essentials | 6.12.0 | **6.11.3** |
| shiboken6 | 6.12.0 | **6.11.3** |
| Qt (in PySide6) | 6.12.0 | **6.11.3** |
| Python für den Build | 3.11–3.15 | **3.11–3.14** (PySide6 6.11.3 verlangt Python < 3.15) |

PySide6 6.12.1 ist auf PyPI nicht verfügbar (geprüft am 30.11.2026 über die PyPI-JSON-Schnittstelle). Qt 6.12.1 selbst ist seit dem 23.11.2026 als Quelltext getaggt (`qtbase` v6.12.1). Ein zugehöriger PySide6-Tag existiert noch nicht.

## 2. Begründung

### 2.1 Was die Versionsnummern verschweigen

6.11.3 ist **kein Downgrade**, obwohl die Nummer kleiner ist:

| | Qt-Tag (qtbase) | PyPI-Wheel |
|---|---|---|
| 6.12.0 | 30.09.2026 | 08.10.2026 |
| **6.11.3** | **26.10.2026** | **26.10.2026** |
| 6.12.1 | 23.11.2026 | – (nicht verfügbar) |

6.11.3 ist der neuere Stand. Er enthält die Sicherheitskorrekturen, die bis Ende Oktober in den 6.11-Zweig übernommen wurden.

### 2.2 Vergleich anhand des Quelltexts

Geprüft wurde direkt im Qt-Quelltext (GitHub-Spiegel `qt/qtbase`, `qt/qtsvg`, `qt/qtimageformats`, `qtproject/pyside-pyside-setup`). Verglichen wurden Commit-Titel ab Dezember 2025 sowie Dateiinhalte an den Tags. Das ist ein Abgleich über Titel; Commits, deren Titel beim Übernehmen geändert wurde, können fehlen.

**Nur in 6.11.3, nicht in 6.12.0** (sicherheitsrelevant):

- JSON/CBOR: Absturz beim Umwandeln eines leeren URL-Tags nach JSON. Das ist die Korrektur für **CVE-2026-105924**. Die Null-Prüfung in `qjsoncbor.cpp` wurde an den Tags verglichen: vorhanden in v6.11.3 und v6.12.1, fehlt in v6.12.0.
- Mitgelieferte Fremdbibliotheken neuer:

  | Bibliothek | 6.11.3 | 6.12.0 |
  |---|---|---|
  | libpng | 1.6.59 | 1.6.58 |
  | FreeType | 2.15.0 | 2.14.3 |
  | HarfBuzz | 14.6.0 | 14.5.0 |
  | PCRE2 | 10.49 | 10.48 |
  | md4c | 0.6.0 | 0.5.3 |
  | SQLite | 3.54.0 | 3.53.4 |

- Qt SVG: «Fix QSvgFeGaussianBlur buffer allocation overflowing», also ein Überlauf bei der Puffergrösse des SVG-Weichzeichners. Relevant, weil der SVG-Leser im Programm bleibt (Häkchen-Grafiken des Stylesheets).
- QByteArray: undefiniertes Verhalten (Vorzeichenüberlauf) in `fromBase64Encoding()`.

**Nur in 6.12.0, nicht in 6.11.3:**

| Korrektur | Betrifft das Programm? |
|---|---|
| QDom: Standard-`InvalidDataPolicy` geändert = **CVE-2026-15037** (Qt XML) | Nein: Qt XML wird entfernt und verboten (Abschnitt 5) |
| Qt Image Formats: «Harden TGA handler» (abgeschnittene TGA-Dateien) | Nein: TGA-Leser entfernt, fremde Bilder nur PNG/JPEG/BMP/GIF/TIFF (am Inhalt erkannt) |
| QXmlStreamReader: Überlauf der Entity-Grenze | Nur mit einer einzelnen Entity von etwa 2 GiB auslösbar (laut Commit-Text praktisch nicht herstellbar). SVG wird nur aus selbst erzeugten Dateien gelesen |
| QLocalTime: Vorzeichenüberlauf in `utcToLocal()` | Kein Pfad mit fremden Daten bekannt (Datumswerte über Python) |
| rhi: Lesen ausserhalb des Speichers bei beschädigtem Pipeline-Cache | Nein: Widgets mit Raster-Ausgabe, kein RHI-Pipeline-Cache |
| QObject::connect mit Null-Slot, QAuthenticator, HTTP/2-Flusskontrolle | Robustheit bzw. Qt Network (nicht im Programm) |
| PySide6: Null-Zugriff/Speicherleck in `_Pep_TypePrivateMangle` (Fehlerpfade), Absturz bei Sequenzen aus `QAbstractItemModel.data()` | Kein Pfad mit fremden Daten; das Programm nutzt keine eigenen Python-Modelle |
| Dokumentation «Security considerations», Security-Header | Kein Code |

**In keiner der beiden Versionen, erst in 6.12.1:**

- FreeType: Lesen ausserhalb der Umriss-Grenzen; Ganzzahlüberlauf bei der Glyphenzahl
- QImage: Ganzzahlüberläufe bei Transformation und weichem Skalieren
- XPM-Leser: Farbtabelle begrenzt
- zlib 1.4, libjpeg-turbo 3.2.1, HarfBuzz 15.1.0
- QXmlStream: DTD-Daten zwischen Dokumenten

Diese Punkte sind kein Unterschied zwischen 6.11.3 und 6.12.0. Sie bleiben ein Restrisiko bis PySide6 6.12.1 (Abschnitt 9).

### 2.3 Entscheidung

| Kriterium | 6.12.0 | 6.11.3 |
|---|---|---|
| Offene Lücke in Qt Core (immer im Programm) | **CVE-2026-105924 (CVSS 4.3)**, mit präparierten Daten nachgewiesen | keine |
| Offene Lücken in Modulen, die nicht im Programm sind | 5 (Network, HTTP Server, WebSockets, Qt3D, Qt5Compat) | 2 (XML, Network) |
| Fremdbibliotheken in Qt Gui/Core | älter | neuer |
| SVG-Weichzeichner-Überlauf | offen | behoben |
| TGA-Härtung | vorhanden | fehlt → TGA-Leser entfernt |

Eine Lücke in Qt Core lässt sich nicht durch Weglassen eines Moduls eindämmen. Die zwei in 6.11.3 offenen Lücken liegen in Modulen, die vollständig entfernt werden können. Damit ist 6.11.3 die sicherste **verfügbare, kompatible** Version.

### 2.4 Geprüfte und verworfene Alternativen

- **Offizieller Patch für 6.12.0:** Qt stellt `CVE-2026-105924-qtbase-6.12.diff` bereit.
  - Für PySide6 hiesse das: Qt 6.12.0 für Windows (MSVC) selbst bauen und die DLLs im Wheel ersetzen.
  - Das bringt eine Versionsmischung (eigene `Qt6Core.dll` neben offiziellen Qt- und PySide6-Binärdateien) und einen ungeprüften, nicht reproduzierbaren Build.
  - Ausserdem fehlen dann weiterhin die neueren Fremdbibliotheken von 6.11.3.
  - Hier nicht umsetzbar: download.qt.io war aus der Arbeitsumgebung gesperrt, und es gibt keine Windows-Build-Umgebung.
  - Bewertung: Mehr Risiko als Nutzen, solange 6.11.3 verfügbar ist.
- **Warten auf PySide6 6.12.1:** Ist das Ziel, aber nicht verfügbar. Die Umstellung ist vorbereitet (Abschnitt 9).
- **Bei 6.12.0 bleiben:** Verworfen. CVE-2026-105924 ist erreichbar, auch ohne dass das Programm die betroffene Funktion aufruft (Abschnitt 3.2).

## 3. Untersuchte CVEs

Quellen:
- Qt-Wiki «List of known vulnerabilities in Qt products»
- Qt-Sicherheitshinweise (qt.io/blog)
- NVD bzw. Datensatz des CNA (TQtC)
- Red Hat
- Debian Security Tracker
- OSV/PyPI

PyPI/OSV meldet für PySide6-Essentials und shiboken6 6.11.3 und 6.12.0 **keine** Lücken. Die Qt-Lücken sind dort nicht erfasst und stehen deshalb in `cve_review.json`.

### 3.1 Die beiden ausdrücklich genannten CVEs

| | CVE-2026-105924 | CVE-2026-15037 |
|---|---|---|
| Komponente | Qt Core, Umwandlung QCborValue → JSON (`qjsoncbor.cpp`) | Qt XML, QDom-Serialisierung von Kommentaren, CDATA und Processing Instructions |
| Betroffen | 5.12.0–6.8.9, 6.9.0–6.11.2, 6.12.0 | 4.0.0 bis vor 6.12.0 (also auch 6.11.3) |
| Behoben | 6.8.10, **6.11.3**, 6.12.1 | **6.12.0** (keine 6.11-Korrektur) |
| Schweregrad | mittel, CVSS 4.3 | niedrig, CVSS 4.0: 2.9 |
| Auswirkung | NULL-Zeiger → Absturz (Verfügbarkeit) | Eingeschleustes XML-Markup, wenn eine Anwendung fremden Text per QDom in solche Knoten schreibt |
| Status mit 6.11.3 | **behoben** (Quelltext und Test) | **offen in Qt**, Modul nicht im Programm |

### 3.2 Erreichbarkeit von CVE-2026-105924, praktisch geprüft

Der Quelltext des Programms ruft weder QCbor noch QJson auf. Das allein beweist nichts. Darum wurde geprüft, wo Qt **selbst** CBOR nach JSON umwandelt:

- `QPluginParsedMetaData::toJson()`. Die Metadaten jeder Datei in einem Qt-Plugin-Ordner werden als CBOR gelesen, **ohne** die DLL zu laden.
- Aufgerufen in `QLibrary` (nur bei aktivierter Plugin-Diagnose `QT_DEBUG_PLUGINS` bzw. `QT_LOGGING_RULES`) und in `QPluginLoader::metaData()`.
- Ausserdem über die `QMetaType`/`QVariant`-Umwandlung `QCborValue` → `QJsonValue`. Im Programm entstehen keine `QCborValue`-Werte.

Versuche, je mit Qt 6.12.0 und 6.11.3 (Linux, offizielle Wheels):

| Versuch | Qt 6.12.0 | Qt 6.11.3 |
|---|---|---|
| 3 Byte CBOR `d8 20 60` (URL-Tag mit leerem Text) → `toJsonValue()` | **Absturz (SIGSEGV)** | kein Absturz |
| Präparierte Plugin-Datei (ELF-Note mit diesem CBOR) im Plugin-Pfad, `QT_DEBUG_PLUGINS=1`, Programm ruft nur `QImageReader.supportedImageFormats()` auf | **Absturz (SIGSEGV)** | kein Absturz |
| dieselbe Datei ohne `QT_DEBUG_PLUGINS` | kein Absturz | kein Absturz |

Ergebnis:
- CVE-2026-105924 ist in 6.12.0 **ohne eigenen API-Aufruf erreichbar**.
- Voraussetzung ist eine präparierte Datei in einem Plugin-Ordner und eine gesetzte Umgebungsvariable.
- Folge ist ein Absturz, also Verfügbarkeit; kein Codeausführungs-Pfad bekannt.
- Im neuen Architekturmodell (Abschnitt 4) wäre die Lücke damit nicht durch die PDF-Sandbox abgedeckt. Sie läge im GUI-Prozess.
- Mit 6.11.3 ist sie behoben. Zusätzlich entfernt das fertige Programm diese Diagnose-Variablen vor dem Qt-Start (`security.harden_qt_environment`). Gegenprobe im Linux-Build: 0 statt 52 Diagnosezeilen.

### 3.3 Alle Qt-CVEs 2026 (Qt Framework), Stand für 6.11.3 und 6.12.0

Bereiche wie im Qt-Wiki. CVSS steht nur, wo eine Quelle ihn nennt; sonst gilt der Schweregrad als «unbekannt».

| CVE | Modul | 6.11.3 | 6.12.0 | Im Programm? |
|---|---|---|---|---|
| CVE-2026-105924 | Qt Core (CBOR→JSON), CVSS 4.3 | behoben | **betroffen** | Qt Core: ja |
| CVE-2026-15037 | Qt XML (QDom), CVSS 2.9 | **betroffen** | behoben | nein (entfernt, verboten) |
| CVE-2026-116337 | Qt Network (HTTP-Antwort), CVSS 0.6 | **betroffen** | **betroffen** | nein (entfernt, verboten) |
| CVE-2026-110944 | Qt HTTP Server | behoben | **betroffen** | nein |
| CVE-2026-114366 | Qt WebSockets | behoben | **betroffen** | nein |
| CVE-2026-111487 | Qt3D (assimp) | behoben | **betroffen** | nein |
| CVE-2026-100140 | Qt5Compat (XML) | behoben | **betroffen** | nein |
| CVE-2026-101201 | Qt Core (JSON-Lesen) | behoben | nicht betroffen | – |
| CVE-2026-82292 | Qt XML (setContent) | behoben | nicht betroffen | – |
| CVE-2026-96432, -95620, -105946, -76151 | Qt Network | behoben | nicht betroffen | – |
| CVE-2026-79680 | Qt VNC Server | behoben | nicht betroffen | – |
| CVE-2026-105923 | Qt Quick VectorImage | behoben | nicht betroffen | – |
| CVE-2026-107479, -107590, -107472, -9499 | QTextCodec (in Qt 6: Qt5Compat) | behoben | nicht betroffen | – |
| CVE-2026-103653 | Qt CoAP | behoben | nicht betroffen | – |
| CVE-2026-107457 | Qt MQTT | behoben | nicht betroffen | – |
| CVE-2026-107157 | Qt Core (`fromCbor`), CVSS 2.0 | behoben | nicht betroffen | – |
| CVE-2026-16762, -78253 | Qt Core (QXmlStreamReader) | behoben | nicht betroffen | – |
| CVE-2026-8168, -6210 | Qt SVG | behoben | nicht betroffen | – |
| CVE-2026-79616 | Qt Quick | behoben | nicht betroffen | – |
| CVE-2026-19248 | Qt XML (QDomNode) | behoben | nicht betroffen | – |
| CVE-2026-13326 | Qt NFC | behoben | nicht betroffen | – |

**Nicht Qt Framework** (Axivion Dashboard, Qt for MCUs): CVE-2026-86350, -12593, -12379, -94370, -95509, -19395. Diese Produkte sind nicht im Programm.

**Uneinheitliche Angaben:**
- CVE-2026-116337: Das Wiki nennt als behoben nur 6.8.10 und 6.12.1. Der CVE-Datensatz nennt «6.9.0 bis vor 6.12.1 betroffen». Es gibt einen 6.11-Patch, aber kein 6.11.4. Darum gilt 6.11.3 als **betroffen**.
- CVE-2026-101201 war in 1.9.3 für 6.12.0 «unklar». Laut aktuellem Wiki ist 6.12.0 nicht betroffen.

Alle Einträge stehen mit Bereichen je Zweig, Quellen und Begründung in `cve_review.json`.

## 4. Neue Architektur (isolierter PDF-Dienst): Was bleibt in Qt

**Ist-Stand im Code (1.9.4):**
- Der Prüfprozess (`--pdf-probe`) ist der Vorläufer des PDF-Dienstes. Er lädt **kein Qt**. Das wurde geprüft: `sys.modules` am Prozessende enthält kein PySide6.
- Das Hauptprogramm öffnet jedoch weiterhin die neu geschriebene PDF selbst mit PyMuPDF und rendert sie.
- Die vollständige Trennung (GUI ohne PyMuPDF für fremde Daten) ist **nicht** Teil dieser Änderung.

**Welche Qt-Teile werden nur für die GUI gebraucht?** Alle, die im Programm bleiben:

| Teil | Zweck |
|---|---|
| Qt Core, Qt Gui, Qt Widgets | Oberfläche |
| Qt PrintSupport | Drucken |
| Qt Svg | Häkchen-Grafiken des Stylesheets |
| Plugin `platforms/qwindows` | Windows-Anbindung |
| Plugins `imageformats/qjpeg`, `qgif`, `qtiff` | «Bild einfügen» |
| Plugin `imageformats/qsvg` | Stylesheet |

Der PDF-Dienst braucht kein Qt.

**Welche Qt-Komponenten verarbeiten auch mit PDF-Sandbox noch fremde Daten?**

| Komponente | Fremde Daten | Massnahme |
|---|---|---|
| Bildleser (Qt Gui: PNG, BMP; Plugins: JPEG, GIF, TIFF mit libtiff) | Vom Benutzer gewählte Bilder, Zwischenablage | Nur PNG/JPEG/BMP/GIF/TIFF, **am Inhalt** erkannt (neu); Grössen- und Pixelgrenzen; Qt-Allokationsgrenze 512 MB |
| In Qt Gui eingebaute Leser (XPM, XBM, PBM/PGM/PPM) | dito | Lassen sich nicht entfernen; werden durch die Format-Positivliste nicht mehr für fremde Bilder benutzt |
| QPixmap/QImage aus PDF-Seiten | Vom Renderer gelieferte Pixel (Puffer fester Grösse) | Pixelgrenze 40 Mio. Im Dienstmodell kommen die Pixel aus dem Dienst |
| FreeType/HarfBuzz/DirectWrite | Text der Oberfläche, Dateinamen, PDF-Texte in Dialogen und Listen | Kein Schutz über Qt möglich. Restrisiko bis 6.12.1 (FreeType-Korrekturen) |
| Zwischenablage (Bilder, URLs) | Fremde Programme | Nur bei Strg+V; Bilddateien wie oben |
| Plugin-Metadaten (CBOR) | Dateien in Plugin-Ordnern | Ordner unter Programme (Adminrechte) bzw. im Benutzerprofil; Diagnose-Variablen entfernt; CVE-2026-105924 behoben |
| Drag & Drop, Dateidialog | Pfade | Windows-Systemdialog; nur `.pdf` wird verarbeitet |

**Ist CVE-2026-105924 im neuen Modell erreichbar?**
- Mit 6.12.0: ja, im GUI-Prozess über die Plugin-Metadaten (Abschnitt 3.2). Die PDF-Sandbox schützt davor nicht.
- Mit 6.11.3: nein, die Korrektur ist enthalten.

**Risiken unabhängig von der PDF-Sandbox:**
- Bild- und Schriftverarbeitung von Qt im GUI-Prozess
- «Bilder als Seiten einfügen» übergibt Bilddateien heute der PDF-Engine **im Hauptprogramm**. Für das Dienstmodell sollte das in den Dienst wandern.
- Code mit Benutzerrechten: Wer in den Programmordner der «Nur für mich»-Installation schreiben kann, kann ohnehin Code ausführen.

## 5. Geänderte Abhängigkeiten und Dateien

| Datei | Änderung |
|---|---|
| `requirements.txt` | PySide6-Essentials und shiboken6 6.12.0 → **6.11.3**, neue SHA-256 (Windows-Wheels, gegen pypi.org abgeglichen) |
| `build.bat` | Python 3.11–**3.14** |
| `build.py` | Siehe unten |
| `security.py` | `ALLOWED_IMAGE_FORMATS`, `image_format()`, `read_image_file()`; `check_image_file()` erkennt das Format am Inhalt; `harden_qt_environment()` |
| `pdf_editor.py` | Version 1.9.4; Bilder über `sec.read_image_file`; Härtung vor `QApplication`; Selbsttest meldet Bildleser und Qt-Module |
| `dialogs.py` | Unterschrift aus Bild über `sec.read_image_file` |
| `cve_check.py` | Mehrere Versionsbereiche je CVE (`affected`); leere Liste = Fehler |
| `cve_review.json` | 29 Qt-Einträge mit Bereichen je Zweig, Quellen, Erreichbarkeit; Ausnahmen nur für CVE-2026-15037 und -116337 (6.11.3) sowie die nicht enthaltenen Module, gültig bis 28.02.2027 |
| `tests/qt_test.py` | Neu |
| `tests/deps_test.py` | Python-Höchstversion; Qt-Module mit Ausnahme müssen verboten sein |
| `tests/run_all.py` | `qt_test.py` aufgenommen |
| `README.md`, `DOKUMENTATION.md`, `docs/AENDERUNGEN_1.9.4.md` | Dokumentation |

Neu in `build.py`:
- Plugin-Positivliste `PLUGIN_ALLOW`; `prune()` entfernt alles andere.
- `verify_bundle()` bricht bei jedem anderen Plugin ab.
- `FORBIDDEN_BUNDLE` zusätzlich: Qt6Xml, Qt6Pdf, Qt6Sql, Designer, VirtualKeyboard, Lottie, `opengl32sw`.
- Der Selbsttest des fertigen Programms muss genau die erlaubten Bildleser und Qt-Module melden.
- Versionsprüfung für **alle** Qt-DLLs und Plugins.
- SHA-256-Vergleich jeder PySide6-/shiboken6-Datei mit der Build-Umgebung.
- Prüfung auf fehlende Qt-Abhängigkeiten (pefile).

Unverändert: `requirements-build.txt`, `requirements-pip.txt`, `installer/setup.iss`, `boxes.py`, `textengine.py`, `formula.py`, `theme.py`.

**Neue Einschränkung:** «Bild einfügen» lehnt jetzt Bilder ab, deren Inhalt nicht PNG/JPEG/BMP/GIF/TIFF ist (z. B. eine WebP-Datei mit Endung `.png`). Die Dateiauswahl bot diese Formate schon vorher nicht an.

## 6. Tatsächlich geprüfte DLLs und Plugins

**Windows (aus dem offiziellen Wheel `pyside6_essentials-6.11.3-cp310-abi3-win_amd64.whl`, SHA-256 `ea61687d…0cf`, und `shiboken6-6.11.3-…-win_amd64.whl`):**

Geprüft mit pefile unter Linux, **nicht** auf Windows ausgeführt:
- Dateiversionen
- importierte Qt-Bibliotheken
- Bundle-Nachbildung nach `prune()`

Nach `prune()` verbleibende Qt-Dateien:

| Datei | Dateiversion | Importiert |
|---|---|---|
| `Qt6Core.dll` | 6.11.3.0 | – |
| `Qt6Gui.dll` | 6.11.3.0 | Qt6Core |
| `Qt6Widgets.dll` | 6.11.3.0 | Qt6Core, Qt6Gui |
| `Qt6PrintSupport.dll` | 6.11.3.0 | Qt6Core, Qt6Gui, Qt6Widgets |
| `Qt6Svg.dll` | 6.11.3.0 | Qt6Core, Qt6Gui (**nicht** Qt6Xml) |
| `plugins/platforms/qwindows.dll` | 6.11.3.0 | Qt6Core, Qt6Gui |
| `plugins/imageformats/qjpeg.dll`, `qgif.dll`, `qtiff.dll` | 6.11.3.0 | Qt6Core, Qt6Gui |
| `plugins/imageformats/qsvg.dll` | 6.11.3.0 | Qt6Core, Qt6Gui, Qt6Svg |
| `pyside6.abi3.dll`, `shiboken6.abi3.dll`, `QtCore/QtGui/QtWidgets/QtPrintSupport.pyd` | ohne Versionsangabe → SHA-256-Vergleich | Qt6*, shiboken6 |

- Fehlende Abhängigkeiten nach `prune()`: keine.
- Versionsmischung: keine. Gegenprobe gegen 6.12.0: 10 Abweichungen erkannt.

Entfernt (falls PyInstaller sie einpackt):

| Ordner | Dateien |
|---|---|
| `generic/` | `qtuiotouchplugin` (braucht Qt Network) |
| `iconengines/` | `qsvgicon` |
| `imageformats/` | `qtga`, `qwebp`, `qico`, `qicns`, `qwbmp`, `qpdf` (braucht Qt6Pdf) |
| `platforms/` | `qdirect2d`, `qminimal`, `qoffscreen` |
| `styles/` | `qmodernwindowsstyle` (das Programm setzt Fusion) |
| `platforminputcontexts/` | `qtvirtualkeyboardplugin` |
| `tls/`, `networkinformation/` | alle |
| Bibliotheken | `Qt6Network.dll`, `Qt6Xml.dll`, `opengl32sw.dll` |

**Linux (PyInstaller-Build mit Qt 6.11.3, ausgeführt):**
- 178 Bibliotheken, davon 55 aus PySide6/Qt.
- Alle byte-gleich mit der Build-Umgebung.
- Bildleser des fertigen Programms laut Selbsttest: bmp, gif, jfif, jpeg, jpg, pbm, pgm, png, ppm, svg, svgz, tif, tiff, xbm, xpm.
- Qt-Module: QtCore, QtGui, QtWidgets.

## 7. Tests

Umgebung:
- Linux, Python 3.13.18
- PyMuPDF 1.28.2, PySide6/shiboken6 **6.11.3** (offizielle manylinux-Wheels)
- offscreen, ohne Netzwerk für die Tests, nur selbst erzeugte Dateien

**Bestanden:**

| Test | Ergebnis |
|---|---|
| Ausgangslage mit 6.12.0, unverändertes 1.9.3 | 421/421 |
| 1.9.3 unverändert mit 6.11.3 | 420/421: nur «getestete = festgelegte Version» (erwartet) |
| **`run_all.py` 1.9.4 mit 6.11.3** | **466/466, «ERGEBNIS: alle Tests bestanden»** |
| `qt_test.py` mit beiden optionalen Prüfungen (Windows-DLLs, Gegenprobe 6.12.0) | 48/48 |
| `build.py --no-installer` (Linux, online CVE-Prüfung) | erfolgreich |
| Fertiges Programm `--selftest` (offscreen) | ok |
| Fertiges Programm `--selftest` mit `QT_DEBUG_PLUGINS=1` | Variable wirkungslos (0 Diagnosezeilen) |
| `pip download --require-hashes` für win_amd64, Python 3.14 | alle 4 Laufzeitpakete, Hashes stimmen |
| dasselbe für Python 3.15 | schlägt fehl (erwartet, deshalb 3.14 als Grenze) |
| PyPI-Schnittstelle «vulnerabilities» für PySide6-Essentials/shiboken6 6.11.3 | leer |

Einzelergebnisse von `run_all.py`:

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
| deps | 40 |
| qt | 44 (+2 optional übersprungen) |

`qt_test.py` prüft unter anderem:
- Start und Fensterdarstellung (Screenshot)
- 7 Menüs
- 4 Werkzeugleisten mit 49 Aktionen
- 10 Dialoge öffnen und schliessen
- Qt-Dateidialog (Filter, Auswahl)
- 3 gerenderte PDF-Seiten mit sichtbarer Farbfläche
- helles und dunkles Theme mit SVG-Häkchen
- «Bild einfügen» mit PNG und mit getarntem SVG
- Prüfprozess: verarbeitet PDF ohne Qt; Absturz, Abbruch und unsinnige Antwort werden abgefangen; danach wieder nutzbar

**Gegenprobe:** `qt_test.py` mit Qt 6.12.0 schlägt wie erwartet fehl (4 Prüfungen), darunter beide Absturz-Nachweise von CVE-2026-105924.

**Fehlgeschlagen:** keine (im Endstand).

## 8. Nicht durchgeführte Windows-Tests

Mangels Windows-11-Umgebung gibt es für Folgendes **keine** Ergebnisse:

- `build.bat` unter Windows 11:
  - PyInstaller-Bundle mit den Windows-DLLs
  - `prune()` und `verify_bundle()` am echten Bundle
  - pefile-Prüfung am echten Bundle
  - Selbsttest der EXE
- Start und Darstellung mit `qwindows.dll`:
  - hohe DPI
  - dunkles Windows-Design
  - ohne `qmodernwindowsstyle.dll` (es wird Fusion gesetzt, Auswirkung erwartet: keine)
- Windows-Dateidialog (nativ), Drag & Drop aus dem Explorer, Zwischenablage
- Drucken (Qt PrintSupport)
- Bilder einfügen (JPEG/GIF/TIFF über die Windows-Plugins)
- Prüfprozess unter Windows: Job-Objekt, Absturz/Hänger
- Installation und Deinstallation (Inno Setup):
  - «für alle» und «nur für mich»
  - Update 1.9.3 → 1.9.4 (alte Qt-6.12.0-Dateien müssen ersetzt werden)
  - keine Reste
- Signatur

**Empfohlen vor der Freigabe:**
1. `build.bat` ausführen.
2. `tests\run_all.py` ausführen.
3. Optional `tests\qt_test.py` mit `PDFEDITOR_QT_WHEEL_DIR` laufen lassen (entpacktes Windows-Wheel von PySide6-Essentials und shiboken6 in einem Ordner).
4. Danach manuell: Start, PDF öffnen, Bild einfügen (JPEG/TIFF), Drucken, Theme wechseln, Update-Installation über 1.9.3, Deinstallation.

## 9. Verbleibende Sicherheitsrisiken

- **Qt 6.11.3 enthält Lücken in nicht enthaltenen Modulen:** CVE-2026-15037 (Qt XML) und CVE-2026-116337 (Qt Network). Kein Teil des Programms; der Build bricht ab, falls sie hineinkommen.
- **Korrekturen erst in Qt 6.12.1** (FreeType-Grenzen, QImage-Überläufe, XPM-Farbtabelle, zlib 1.4, libjpeg-turbo 3.2.1):
  - Für keine dieser Korrekturen ist eine CVE bekannt.
  - FreeType und die QImage-Funktionen verarbeiten im GUI-Prozess auch fremde Daten (Schriften der Oberfläche, eingefügte Bilder).
  - **Auf PySide6 6.12.1 wechseln, sobald es auf PyPI erscheint.** Danach alle Tests ausführen und die Ausnahmen in `cve_review.json` entfernen (sie laufen am 28.02.2027 ab und blockieren dann den Release).
- **Nicht in den Qt-Listen geprüft:**
  - Die in Qt enthaltenen Fremdbibliotheken einzeln: libtiff im TIFF-Plugin, libjpeg-turbo, libpng, FreeType, HarfBuzz, PCRE2
  - Die Windows-Systembibliotheken (DirectWrite, WIC)
- **Vergleich der Versionen:** Er beruht auf Commit-Titeln und Stichproben im Quelltext, nicht auf einem vollständigen Code-Vergleich.
- **Architektur:**
  - Das Hauptprogramm rendert und bearbeitet PDFs weiterhin selbst mit PyMuPDF.
  - «Bilder als Seiten einfügen» nutzt die PDF-Engine im Hauptprogramm.
  - Die Härtung von Qt ersetzt den geplanten isolierten PDF-Dienst nicht.
- **MuPDF:** CVE-2026-112036 bleibt offen (unverändert seit 1.9.3, eingedämmt).
- **Windows:** Alles Windows-spezifische ist ungetestet (Abschnitt 8).

## 10. Update

1. Geänderte Dateien übernehmen und den Ordner `.venv` löschen; er wird mit PySide6 6.11.3 neu aufgebaut.
2. Python 3.11–3.14 verwenden. Mit Python 3.15 lässt sich PySide6 6.11.3 nicht installieren.
3. `build.bat` ausführen.
4. Danach die Tests aus Abschnitt 8.
