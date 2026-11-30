# PDF Editor – Dokumentation

> **Version 1.9.4** · Stand 30.11.2026
> Bedienung und Installation: siehe [README.md](README.md). Diese Dokumentation beschreibt die technischen Details der aktuellen Version: wo das Programm Daten ablegt, wie es Sicherheit und Datenschutz umsetzt und wie man es selbst baut.

## Inhalt

1. [Überblick](#1-überblick)
2. [Wo liegt was? / Manuell entfernen](#2-wo-liegt-was--manuell-entfernen)
3. [Sicherheit & Datenschutz](#3-sicherheit--datenschutz)
4. [Bauen, Signieren, Testen](#4-bauen-signieren-testen)

---

## 1. Überblick

| | |
|---|---|
| Plattform | Windows 10 / 11, 64 Bit |
| Programmiersprache | Python 3.11 – 3.14 |
| Bibliotheken | PyMuPDF 1.28.2 (PDF-Engine MuPDF), PySide6 6.11.3 (Qt-Oberfläche, Qt 6.11.3), fontTools 4.68.0 |
| Installer | Inno Setup 6 |
| Netzwerk | keines – das Programm arbeitet vollständig offline |

### Projektdateien

| Datei | Zweck |
|---|---|
| `pdf_editor.py` | Hauptprogramm: Fenster, Werkzeuge, Seitenverwaltung, Speichern, Drucken. Versionsnummer oben (`APP_VERSION`) |
| `security.py` | Sicherheit & Datenschutz: Grenzen, Prüfprozess, sicheres Öffnen/Speichern, Schwärzen, Bereinigen, Netzwerksperre, verschlüsselte Unterschrift |
| `boxes.py` | Verschiebbare Textfelder, Formeln und Bilder (als PDF-Objekte im Seiteninhalt) |
| `textengine.py` | Text mit beliebigen Zeichen: Ersatzschriften pro Zeichen, Zeilenumbruch, gedrehte Seiten, fett/kursiv/hoch/tief |
| `formula.py` | Formelsatz (LaTeX-ähnlich) |
| `dialogs.py` | Alle Dialoge |
| `theme.py` | Helles/dunkles Design |
| `build.bat`, `build.py` | Programm und Setup bauen |
| `installer/setup.iss` | Installer-Definition: Installation, Update, Deinstallation |
| `requirements.txt`, `requirements-build.txt`, `requirements-pip.txt` | Python-Pakete (Programm, Build, pip selbst) mit festen Versionen und SHA-256-Hashes |
| `cve_check.py`, `cve_review.json` | CVE-Prüfung beim Bauen und die geprüfte Liste bekannter Lücken mit begründeten Ausnahmen (4.6) |
| `tests/` | Automatische Tests (`run_all.py` startet alle) |
| `docs/screenshots/` | Bilder für das README |
| `docs/AENDERUNGEN_1.9.3.md` | Was sich in dieser Version geändert hat (inkl. Prüfbericht und Testergebnissen) |

---

## 2. Wo liegt was? / Manuell entfernen

> **Normalfall:** *Einstellungen → Apps → PDF Editor → Deinstallieren* und bei der Frage nach den persönlichen Daten **«Ja»** wählen – dann bleibt nichts zurück. Diese Liste dient der Kontrolle.
>
> **Deine PDF-Dateien** liegen immer dort, wo du sie gespeichert hast – das Programm legt keine Kopien an.

### 2.1 Programm und Verknüpfungen

| Installationsart | Programmordner | Startmenü | Desktop (optional) |
|---|---|---|---|
| **Für alle Benutzer** (mit Adminrechten) | `C:\Program Files\PDF Editor\` | `C:\ProgramData\Microsoft\Windows\Start Menu\Programs\PDF Editor.lnk` | `C:\Users\Public\Desktop\PDF Editor.lnk` |
| **Nur für mich** (ohne Adminrechte) | `%LOCALAPPDATA%\Programs\PDF Editor\` | `%APPDATA%\Microsoft\Windows\Start Menu\Programs\PDF Editor.lnk` | `%USERPROFILE%\Desktop\PDF Editor.lnk` |

Inhalt des Programmordners: `PDF-Editor.exe`, Ordner `_internal\` (Bibliotheken), `unins000.exe` und `unins000.dat` (Deinstallation).

### 2.2 Registry (Win+R → `regedit`)

`HKA` = `HKEY_LOCAL_MACHINE` bei Installation für alle Benutzer, `HKEY_CURRENT_USER` bei «Nur für mich».

| Schlüssel | Zweck |
|---|---|
| `HKA\Software\Microsoft\Windows\CurrentVersion\Uninstall\{BE1E55CD-40AB-433A-A70E-B37E59649488}_is1` | Eintrag unter «Apps» (Deinstallation, Version) |
| `HKA\Software\Microsoft\Windows\CurrentVersion\App Paths\PDF-Editor.exe` | Start per Win+R «PDF-Editor» |
| `HKA\Software\Classes\Applications\PDF-Editor.exe` | Programmname für «Öffnen mit» |
| `HKA\Software\Classes\PDFEditor.Document` | Dateityp «PDF-Dokument» des Programms |
| `HKA\Software\Classes\.pdf\OpenWithProgids` → **Wert** `PDFEditor.Document` | Eintrag in «Öffnen mit» (nur den Wert löschen, nicht den Schlüssel!) |
| `HKEY_CURRENT_USER\Software\Timo\PDF Editor` | **Einstellungen:** Design (`theme`), Farben, Linienstärke, Leuchtstift-Breite (`hl_width`), Nachtmodus, zuletzt geöffnete Dateien (`recent`), Verlauf an/aus (`remember_recent`), Schnelleingabe ^/_ (`quick_scripts`) |
| `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf\OpenWithProgids` → Wert `PDFEditor.Document` | Von Windows angelegt, wenn das Programm über «Öffnen mit» gewählt wurde |

### 2.3 Persönliche Daten und Zwischendateien

| Ort | Inhalt |
|---|---|
| `%APPDATA%\Timo\PDF Editor\unterschrift.dat` | Gespeicherte Unterschrift – **nur** wenn «Für später speichern» angehakt wurde, **verschlüsselt** mit Windows DPAPI (nur dein Windows-Konto kann sie lesen) |
| `%APPDATA%\Timo\PDF Editor\check_*.svg` | Häkchen-Grafiken für Kontrollkästchen der Oberfläche |
| `.~pdfeditor-*.tmp` im Ordner einer gespeicherten PDF | Zwischendatei während des Speicherns. Bleibt nur nach Absturz/Stromausfall liegen und wird beim nächsten Öffnen/Speichern in diesem Ordner automatisch entfernt (nur eigene Dateien dieses Musters, älter als 15 Minuten) |

Verlauf, Unterschrift und Einstellungen lassen sich im Programm löschen: **Datei → Datenschutz & gespeicherte Daten…** (dort ist auch «Verlauf führen» abschaltbar).

> ⚠️ Wurde bei der Admin-Abfrage während der Deinstallation ein **anderes Benutzerkonto** eingegeben, werden die persönlichen Daten in *dessen* Profil gelöscht. Dann `%APPDATA%\Timo\PDF Editor` und `HKCU\Software\Timo` im eigenen Profil manuell prüfen. Jeder Windows-Benutzer hat eigene Einstellungen.

Windows selbst legt wie bei jedem Programm Spuren an (Prefetch, Sprunglisten «Zuletzt verwendet», Symbol-Cache). Diese verwaltet Windows; Löschen ist nicht nötig.

### 2.4 Alles auf einmal entfernen (PowerShell)

PowerShell **als Administrator** öffnen und einfügen. Das Skript deinstalliert zuerst regulär und räumt danach alle oben genannten Orte auf. **PDF-Dateien werden nicht angetastet.**

```powershell
# PDF Editor vollständig entfernen
$guid = '{BE1E55CD-40AB-433A-A70E-B37E59649488}_is1'
Get-Process 'PDF-Editor' -ErrorAction SilentlyContinue | Stop-Process -Force

# 1) Reguläre Deinstallation (für alle Benutzer und "nur für mich")
foreach ($root in 'HKLM:', 'HKCU:') {
    $k = "$root\Software\Microsoft\Windows\CurrentVersion\Uninstall\$guid"
    if (Test-Path $k) {
        $u = (Get-ItemProperty $k).UninstallString.Trim('"')
        if (Test-Path $u) { Start-Process $u -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART' -Wait }
    }
}

# 2) Reste: Programmordner, Verknüpfungen, persönliche Daten
$paths = @(
  "$env:ProgramFiles\PDF Editor",
  "$env:LOCALAPPDATA\Programs\PDF Editor",
  "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\PDF Editor.lnk",
  "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\PDF Editor.lnk",
  "$env:PUBLIC\Desktop\PDF Editor.lnk",
  "$([Environment]::GetFolderPath('Desktop'))\PDF Editor.lnk",
  "$env:APPDATA\Timo\PDF Editor"
)
foreach ($p in $paths) { if (Test-Path $p) { Remove-Item $p -Recurse -Force; "entfernt: $p" } }
if ((Test-Path "$env:APPDATA\Timo") -and -not (Get-ChildItem "$env:APPDATA\Timo" -Force)) { Remove-Item "$env:APPDATA\Timo" }

# 3) Registry
foreach ($root in 'HKLM:', 'HKCU:') {
    foreach ($k in "Software\Microsoft\Windows\CurrentVersion\Uninstall\$guid",
                   "Software\Microsoft\Windows\CurrentVersion\App Paths\PDF-Editor.exe",
                   "Software\Classes\Applications\PDF-Editor.exe",
                   "Software\Classes\PDFEditor.Document") {
        if (Test-Path "$root\$k") { Remove-Item "$root\$k" -Recurse -Force; "entfernt: $root\$k" }
    }
    Remove-ItemProperty "$root\Software\Classes\.pdf\OpenWithProgids" -Name 'PDFEditor.Document' -ErrorAction SilentlyContinue
}
Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf\OpenWithProgids' `
    -Name 'PDFEditor.Document' -ErrorAction SilentlyContinue
if (Test-Path 'HKCU:\Software\Timo\PDF Editor') { Remove-Item 'HKCU:\Software\Timo\PDF Editor' -Recurse -Force; 'entfernt: Einstellungen' }
if (Test-Path 'HKCU:\Software\Timo') {
    $t = Get-Item 'HKCU:\Software\Timo'
    if ($t.SubKeyCount -eq 0 -and $t.ValueCount -eq 0) { Remove-Item 'HKCU:\Software\Timo' }   # nur wenn leer
}
'Fertig.'
```

> Das Skript läuft im Profil des Kontos, mit dem PowerShell geöffnet wurde. Für einen anderen Windows-Benutzer dort erneut ausführen.

---

## 3. Sicherheit & Datenschutz

### 3.1 Grundsätze
- **Vollständig offline:** keine Netzwerkverbindungen, keine Telemetrie, kein Tracking, keine Lizenzabfrage, keine automatischen Updates oder Uploads, keine Konten. Netzwerkzugriffe sind im Programm zusätzlich gesperrt (Anwendungsschutz, siehe 3.8 – **keine** Garantie des Betriebssystems). Qt-Netzwerkmodul, TLS-Plugins und Python-HTTP/SSL-Module sind nicht im Programm enthalten.
- **Nichts wird ausgeführt:** JavaScript und PDF-Aktionen in PDFs werden nie ausgeführt, Links nie geöffnet, Anhänge und Programme nie gestartet.
- **Keine Hintergrundprozesse:** keine Dienste, keine Autostart-Einträge, keine geplanten Aufgaben, keine Logdateien. Zugriffe nur auf die Dateien, die du öffnest/speicherst, die Einstellungen (`HKCU\Software\Timo\PDF Editor`), den Ordner `%APPDATA%\Timo\PDF Editor` und die installierten Schriften (nur lesen).
- **Keine persönlichen Daten in PDFs:** Anmerkungen enthalten keinen Windows-Benutzernamen. Stempel enthalten den Namen nur, wenn «Mit Windows-Benutzername» angehakt ist.
- **Keine Adminrechte im Betrieb:** Adminrechte braucht nur die Installation «für alle Benutzer».

### 3.2 Grenzen (Schutz vor überlangen oder manipulierten Dateien)

| Grenze | Wert | Wirkung |
|---|---|---|
| Dateigrösse PDF | 512 MB | grössere Dateien werden abgelehnt, **bevor** sie gelesen werden |
| Seiten | 10'000 | darüber: Ablehnung |
| PDF-Objekte | 5'000'000 | darüber: Ablehnung («zu komplex») |
| Eingebettete Dateien | 1'000 Stück / 512 MB | darüber: Ablehnung |
| Anmerkungen pro Seite | 20'000 | darüber: Ablehnung |
| Formularfelder / Wertlänge | 50'000 / 1 Mio. Zeichen | darüber: Ablehnung |
| Lesezeichen | 100'000 | darüber: Ablehnung |
| Pixel pro gerenderter Seite | 40 Mio. | riesige Seiten werden mit reduzierter Auflösung angezeigt/exportiert/gedruckt |
| Bilddatei zum Einfügen | 100 MB / 100 Megapixel; nur PNG, JPEG, BMP, GIF, TIFF (am **Inhalt** erkannt, nicht an der Endung) | Bild-«Bomben» und andere Bildformate (SVG, TGA, WebP, ICO, XPM …) werden vor dem Laden abgewiesen |
| Rückgängig-Speicher | 768 MB | bei sehr grossen PDFs automatisch weniger Rückgängig-Schritte |
| Textfeld-Daten | 200 KB, 50'000 Zeichen, 5'000 Teile | ungültige Daten werden ignoriert |
| Formeln | 2'000 Zeichen, 24 Ebenen | Fehlermeldung |
| **Prüfprozess: Zeit** | 120 s (auch CPU-Zeit) | danach abgebrochen, PDF abgelehnt |
| **Prüfprozess: Arbeitsspeicher** | 3 GB | darüber: Abbruch, PDF abgelehnt |
| Prüfprozess: Darstellung jeder Seite | 500'000 Pixel | Probedarstellung verkleinert |
| Anhänge durchsuchen | 50 MB je Anhang, 200 MB zusammen, 20 eingebettete PDFs, 5'000 ZIP-Einträge | darüber: «nicht geprüft» |
| Datenströme durchsuchen (Schwärzungsprüfung) | 20 MB je Strom, 300 MB zusammen | darüber: «nicht durchsuchbar» |

Die Werte stehen oben in `security.py`. Vor dem Einlesen wird nur die Dateigrösse geprüft; alle anderen Grenzen prüft zuerst der Prüfprozess (3.3).

### 3.3 Öffnen und Prüfprozess
Ablauf: Grösse prüfen → Datei einlesen und Inhalts-Fingerabdruck (SHA-256) bilden → **Prüfprozess** (bei Passwortschutz: Passwort abfragen, im Prüfprozess entsperren und prüfen) → die **vom Prüfprozess neu geschriebene Fassung** aus dem Speicher öffnen (Original wird nicht gesperrt) → JavaScript abschalten **und die Abschaltung prüfen** → Seiten-/Objektgrenzen prüfen. Automatisch reparierte Dateien werden gemeldet.

**Prüfprozess:** Jede fremde PDF (Öffnen, Einfügen, Anhängen, Zuletzt geöffnet, Hineinziehen) wird zuerst in einem **eigenen Prozess** verarbeitet – dieselbe EXE mit `--pdf-probe`, ohne Fenster, Daten nur über eine Pipe (es entstehen keine Dateien).
- **Grenzen (fail-closed):** Windows-Job-Objekt mit 3 GB Speicher, CPU-Zeitgrenze, **keine weiteren Prozesse**, niedrigere Priorität, Netzwerksperre; unter Linux/macOS (Entwicklung) `setrlimit`. Der Prüfprozess **liest die Grenzen zurück** (Windows: `IsProcessInJob`/`QueryInformationJobObject`, sonst `getrlimit`). Sind sie nicht bestätigt, verarbeitet er nichts; das Hauptprogramm verlangt die Bestätigung (`limited`) und lehnt sonst ab. Der Hauptprozess bricht nach 120 Sekunden ab.
- **Im Prüfprozess geschieht:** Öffnen, Entsperren, JavaScript-Abschaltung, Seiten-/Objektgrenzen, Anmerkungen, Formularfelder und Feldwerte, eingebettete Dateien, Lesezeichen, **jede Seite verkleinert darstellen**, Text der ersten 20 Seiten vollständig lesen, aktive Inhalte erkennen, die PDF **vollständig neu schreiben** und die neue Fassung zur Kontrolle öffnen. Das Hauptprogramm erhält nur diese neue Fassung.
- **Anhänge** werden ebenfalls nur im Prüfprozess entpackt und durchsucht (siehe 3.5).
- **Verhalten:** Stürzt die PDF-Engine im Prüfprozess ab, hängt sie oder überschreitet sie eine Grenze, wird die PDF **nicht geöffnet** und verständlich gemeldet; das bisher offene Dokument bleibt unverändert. Lässt sich der Prüfprozess nicht starten, wird ebenfalls nichts geöffnet.
- **Was das nicht leistet:** Darstellung, Bearbeitung und Speichern der neu geschriebenen Fassung laufen im Hauptprogramm mit derselben PDF-Engine. Der Prüfprozess ist keine Sandbox (gleiche Benutzerrechte).

**Aktive Inhalte** (JavaScript, automatische Aktionen, Programmstart-Links, Formular-Übermittlung, Anhänge, Multimedia) werden beim Öffnen erkannt und als **Sicherheitshinweis** in der Statusleiste gemeldet – ausgeführt wird davon nichts.

### 3.4 Speichern
1. Schreiben in eine Zwischendatei `.~pdfeditor-*.tmp` im Zielordner (immer vollständig neu, nie «inkrementell» – keine alten Fassungen in der Datei),
2. auf die Festplatte zwingen (fsync),
3. **Zwischendatei neu öffnen und prüfen** (lesbar, Passwort korrekt, Seitenzahl stimmt; bei geschwärzten Dokumenten zusätzlich die Schwärzungsprüfung),
4. erst dann das Original **atomar** ersetzen.

Bei jedem Fehler (Festplatte voll, keine Rechte, Datei gesperrt, defekte Ausgabe, Schwärzungsreste) bleibt das Original **unverändert** und die Zwischendatei wird gelöscht. Das gilt für alle Speicherwege (Speichern, Speichern unter, verkleinert, geschützt, Seiten als neue PDF). Wurde die Datei seit dem Öffnen von einem anderen Programm geändert (erkannt über Grösse **und SHA-256 des Inhalts**), fragt der Editor vor dem Überschreiben.

Liegen gebliebene Zwischendateien (z. B. nach Absturz oder Stromausfall) werden später nur gelöscht, wenn sie genau dem eigenen Namensmuster `.~pdfeditor-XXXXXXXX.tmp` entsprechen, normale Dateien (keine Links), alt genug, unter Linux/macOS vom eigenen Benutzer und leer oder eine PDF sind. Die Zwischendatei erbt die Rechte des Zielordners; unter Windows werden sie bewusst nicht eingeschränkt, weil die Zwischendatei zur fertigen Datei wird und sonst deren Rechte ändern würde. Der Bilder-Export überschreibt keine Dateien ohne Rückfrage.

### 3.5 Schwärzen (echte, dauerhafte Schwärzung)

Der PDF Editor schwärzt **nicht** durch Überdecken. Der Inhalt wird aus der Datei entfernt, erst danach wird die schwarze Fläche als fester Seiteninhalt gezeichnet. Die Bibliothek dafür ist PyMuPDF/MuPDF mit ihrer eigenen Redaction-Funktion (`apply_redactions`).

**Ablauf in zwei Schritten**

| Schritt | Was passiert | Inhalt im Dokument |
|---|---|---|
| 1. **Markieren** (Werkzeug **Text schwärzen** `J` oder **Bereich schwärzen** `Q`, oder *Alle Suchtreffer schwärzen*) | Die Fläche wird als Schwärzungs-Markierung (PDF-Anmerkung «Redact») angelegt und dunkel schraffiert mit rotem Rahmen angezeigt. Über der Seite erscheint eine rote Hinweisleiste «noch NICHT geschwärzt». Strg+Z, Radierer oder Rechtsklick entfernen eine Markierung. | **unverändert vorhanden** |
| 2. **Anwenden** («Jetzt endgültig schwärzen…», `Strg+Shift+Q`, Rechtsklick) | Nach einer ausdrücklichen Bestätigung wird pro Seite geschwärzt und geprüft. Am Ende kommt eine Sicherheitsmeldung, was entfernt wurde. | **entfernt** (bis zum Speichern mit Strg+Z umkehrbar) |
| 3. **Speichern** | Vorschlag: als **neue Datei** `…_geschwaerzt.pdf`; das Original wird nur nach ausdrücklicher Wahl überschrieben. Die Datei wird vollständig neu geschrieben und vor dem Ersetzen geprüft. | **endgültig** |

**Zwei Werkzeuge zum Markieren:**

| Werkzeug | Bedienung | Geeignet für |
|---|---|---|
| **Text schwärzen** (`J`, Standard im Knopf ⬛) | Über den Text ziehen (auch mehrzeilig). **Zeichengenau:** markiert werden genau die überstrichenen Buchstaben – auch nur ein Teil eines Wortes (z. B. «nummer» in «Kontonummer») oder ein einzelnes Zeichen. Je Zeile entsteht eine Fläche. | Wörter, Teile von Wörtern, Namen, Nummern, Textstellen |
| **Bereich schwärzen** (`Q`, im Dropdown des Knopfs) | Rechteck aufziehen. | Bilder, Unterschriften, Grafiken, Scans, ganze Abschnitte |

**So bestimmt «Text schwärzen» die Flächen** (`security.page_chars`, `security.text_redaction_rects`):
- Grundlage sind die einzelnen **Zeichen** der Seite (nicht die Wörter). Anfang und Ende der Auswahl sind das Zeichen unter dem Mauszeiger beim Drücken bzw. Loslassen; dazwischen gilt die Lesereihenfolge. Leerzeichen werden nicht geschwärzt.
- Die Zeichenrechtecke der PDF-Engine sind oft höher als der Zeilenabstand. Darum werden kompakte Glyph-Höhen verwendet.
- Vor dem Markieren wird an einer **Kopie der Seite** probeweise geschwärzt. Die Fläche wird nur übernommen, wenn dabei **genau** die ausgewählten Zeichen entfernt werden (verglichen über Zeichen und Position der Grundlinie): keine Nachbarzeichen, nichts aus der Zeile darüber oder darunter. Dafür werden bis zu zwölf Varianten der Flächengrösse probiert (Einzug oben/unten und links/rechts).
- Gelingt keine Variante (z. B. sehr enger Zeilenabstand, überlappende Zeichen), wird **nichts** markiert, und ein Hinweis empfiehlt «Bereich schwärzen».
- Ziehen im leeren Bereich markiert nichts (anders als beim Markieren werden keine nahegelegenen Wörter gewählt).
- Danach gilt derselbe Ablauf wie beim Bereich: Vorschau, ausdrücklich anwenden, Prüfung, Speichern mit Prüfung der Datei.
- Text in Bildern und Scans erkennt «Text schwärzen» nicht – dafür «Bereich schwärzen» verwenden.

Andere Aktionen (Text bearbeiten, Bereinigen) wenden Markierungen nie still mit an. Speichern mit offenen Markierungen fragt nach: «jetzt schwärzen», «nur Markierungen speichern (Inhalt lesbar)» oder «Abbrechen» (Vorgabe).

**Was beim Anwenden entfernt wird** (in jeder markierten Fläche):
- **Text:** jedes Zeichen, das die Fläche berührt – auch unsichtbarer Text (OCR-Schicht von Scans), weisser Text, Text in ausgeblendeten Ebenen, Text unter Bildern und Text in eingebetteten Objekten.
- **Bilder:** Die Pixel im Bereich werden in den Bilddaten selbst ersetzt, auch in der Transparenzmaske. Liegt ein Bild ganz in der Fläche, wird es entfernt. Ein Bild, das auch auf einer anderen Seite vorkommt, bleibt dort unverändert.
- **Vektorgrafiken:** Grafiken, die ganz in der Fläche liegen, werden entfernt. **Komplexe Grafiken** (Kurven, Linienzüge – z. B. Unterschriften, Text als Umriss, Diagramme), die über die Fläche hinausragen, werden **ganz** entfernt, weil ihr Verlauf sonst unter der schwarzen Fläche in der Datei bliebe. Einfache Formen (Rechtecke, waagrechte/senkrechte Linien) werden danach hinter dem Inhalt neu gezeichnet.
- **Anmerkungen, Kommentare, Formularfelder (mit Werten), Links** und Textfeld-Daten des PDF Editors, die die Fläche berühren.
- **Versteckte und alternative Darstellungen der betroffenen Seite:** Alternativtexte (`/ActualText`, `/Alt`, `/E`) in den Inhaltsströmen und im Strukturbaum, private Anwendungsdaten (`/PieceInfo`), das Seiten-Vorschaubild (`/Thumb`), seiteneigene XMP-Metadaten, Bild-Alternativen (`/Alternates`, `/OPI`).
- Bei **Alle Suchtreffer schwärzen** zusätzlich der Begriff (Gross-/Kleinschreibung egal) auf allen Seiten in Dokumenteigenschaften, XMP, Lesezeichen, Kommentaren, Formularfeldern, Links, Textfeld-Daten, Alternativtexten und privaten Daten. Anhänge, deren Inhalt den Begriff enthält, werden entfernt.

**Prüfung direkt nach dem Anwenden** (pro Seite): kein Zeichen mehr in der Fläche (auch unsichtbar), keine Anmerkung, kein Feld, kein Link und keine Textfeld-Daten mehr, die sie berühren, keine komplexe Vektorgrafik mehr, kein Originalbild mehr (gleiche Prüfsumme des Bildinhalts) und keine Alternativtexte, privaten Daten oder Vorschaubilder auf der Seite. Schlägt eine Prüfung fehl, wird **alles zurückgenommen** und eine deutliche Warnung angezeigt («nicht bestätigt»). Es gibt dann keine Erfolgsmeldung.

**Prüfung beim Speichern:**
1. **Gesamtprüfung** des Dokuments:
   - **jede geschwärzte Fläche einzeln** – eigene Textfelder sind nur ausgenommen, wenn sie diese Fläche überlappen, und nur mit ihrem eigenen Inhalt;
   - Suchbegriffe im Seitentext und die geschwärzten Wörter in Metadaten, XMP, Lesezeichen, Kommentaren, Formularwerten, Links, Textfeld-Daten, Alternativtexten (Inhalt und Strukturbaum) und privaten Daten;
   - **im Inhalt von Anhängen** – entpackt und durchsucht **im Prüfprozess**: Text-Dateien, Office-Dateien (XML-Teile) und eingebettete PDFs (Seitentext, Metadaten, XMP, Kommentare, Formularwerte, Lesezeichen, auch verschachtelt). Passwortgeschützte, beschädigte, zu grosse und binäre Anhänge werden als «nicht geprüft» gemeldet;
   - in **allen weiteren PDF-Objekten und entpackten Datenströmen** (auch Hex-Zeichenketten, UTF-8/Latin-1/UTF-16): «Alle Treffer»-Begriffe überall; Wörter aus Flächen überall dort, wo kein sichtbarer Text steht (nicht in Seiteninhalten, Formular-Objekten, Schriften, Bildern, PDF-Namen – dort wäre dasselbe Wort an anderer Stelle legitim). Datenströme mit anderen Filtern als FlateDecode oder über den Grenzen werden als «nicht durchsuchbar» gemeldet.
2. Angebot, gefundene Reste zu entfernen (auch in weiteren Objekten: dort wird der Begriff durch `XXXXX` ersetzt), und Angebot «Dokument bereinigen» (3.6).
3. **Zwei getrennte Rückfragen** (Vorgabe jeweils **Nein**): eine für gefundene Reste, eine für nicht prüfbare Inhalte. Ohne ausdrückliches Ja wird nicht gespeichert (**fail-closed**). Beide Ausnahmen werden getrennt gemerkt.
4. Die Datei wird **vollständig neu geschrieben** (nie inkrementell, nicht mehr benutzte Objekte entfernt, Datenströme bereinigt).
5. **Prüfung der gespeicherten Zwischendatei**, bevor sie die Zieldatei ersetzt:
   - genau **eine Revision** (keine früheren Fassungen) und **keine nicht referenzierten Objekte**;
   - Suchbegriffe weder in den Rohdaten noch in irgendeinem entpackten Datenstrom (auch UTF-16);
   - keine Originalbilder mehr in den geschwärzten Flächen;
   - dazu die Gesamtprüfung wie oben.

   Findet sich ein nicht ausdrücklich akzeptierter Rest, wird **nicht** gespeichert. Taucht erst hier ein neuer nicht prüfbarer Inhalt auf, wird nochmals gefragt. «Seiten als neue PDF» prüft genauso, ohne Ausnahmen.
6. **Schwärzungsbericht** über das, was bestätigt entfernt wurde, mit getrennten Abschnitten **«GEFUNDENE RESTE»** (bewusst gespeichert) und **«NICHT GEPRÜFT»**; fehlt etwas, steht «Prüfung … UNVOLLSTÄNDIG» statt einer Vollständigkeitsmeldung. Danach wird der Rückgängig-Verlauf gelöscht, weil er den ungeschwärzten Inhalt enthielt.

**Grenzen:**
- Nur die markierte Fläche wird geschwärzt. Steht derselbe Inhalt anderswo, muss er ebenfalls markiert werden (oder *Alle Suchtreffer schwärzen* verwenden).
- Text, der nur als **Bild** vorliegt (Scans), wird in der Fläche pixelgenau entfernt. *Alle Suchtreffer schwärzen* und die Restprüfung finden ihn aber nicht (keine Texterkennung).
- Komplexe Grafiken, die über die Fläche hinausragen, verschwinden ganz – auch ausserhalb der Fläche. Neu gezeichnete einfache Formen liegen danach hinter dem Text.
- Alternativtexte und der Strukturbaum-Text der betroffenen Seiten werden entfernt; die Barrierefreiheit dieser Seiten nimmt damit ab.
- Anmerkungen, Formularfelder und Links, die die Fläche berühren, werden ganz entfernt.
- Eingebettete Schriften werden nicht neu aufgebaut. Aus einer Schrift-Teilmenge lässt sich höchstens ablesen, *welche Buchstaben* im Dokument vorkamen – nicht der Text.
- Anhänge in Binärformaten (z. B. Bilder, ZIP ohne XML) und passwortgeschützte Anhänge lassen sich nicht durchsuchen → «nicht geprüft» (Rückfrage); vor der Weitergabe mit «Dokument bereinigen» entfernen.
- Datenströme mit anderen Filtern als FlateDecode (z. B. LZW, ASCII85 ohne Flate) werden nicht entpackt → «nicht durchsuchbar».
- Wörter mit weniger als 4 Zeichen werden in der Restprüfung ausserhalb der Fläche nicht einzeln gesucht (in der Fläche selbst wird jedes Zeichen geprüft).
- Bei sehr vertraulichen Dokumenten das Ergebnis zusätzlich in einem anderen PDF-Programm kontrollieren.

### 3.6 Dokument bereinigen
**Datei → Dokument bereinigen (versteckte Daten & aktive Inhalte)…** – jederzeit, und beim Speichern eines geschwärzten Dokuments automatisch angeboten:

| Option | Vorgabe |
|---|---|
| Dokumenteigenschaften und XMP-Metadaten | an |
| JavaScript und automatische/riskante Aktionen (Aktion beim Öffnen, Auslöser, Programmstart, Formular-Übermittlung, Daten-Import, Sprünge in andere Dateien, Dokument-JavaScript) | an |
| Eingebettete Dateien und Dateianhänge | an |
| Vorschaubilder | an |
| Alle Links | aus |
| Unsichtbarer Text (z. B. Texterkennungs-Schicht von Scans) | aus – sonst ist ein Scan nicht mehr durchsuchbar |

Danach wird **geprüft**, ob wirklich nichts mehr vorhanden ist; was nicht bestätigt werden konnte, wird als «NICHT bestätigt» angezeigt. Die Bereinigung ist für die **Weitergabe** gedacht, damit andere PDF-Programme nichts ausführen.

### 3.7 Lokale Daten
- **Unterschrift:** wird standardmässig **nicht** gespeichert. Mit «Für später speichern (verschlüsselt)» wird sie mit Windows DPAPI für dein Windows-Konto verschlüsselt. Ist keine Verschlüsselung möglich, wird nichts gespeichert.
- **Verlauf:** abschaltbar; Netzwerkpfade werden beim Öffnen des Verlaufsmenüs nicht angesprochen.
- **Passwörter** geschützter PDFs werden nie gespeichert, nur während der Sitzung im Arbeitsspeicher gehalten.
- **Einstellungen** aus der Registry werden beim Lesen geprüft (Zahlenbereiche, Farbformat, nur PDF-Pfade); manipulierte Werte führen nicht zum Absturz.
- **Fehlermeldungen** zeigen nur die Fehlerart, keine Fehlertexte (die Dokumentinhalte enthalten könnten).
- **Zwischenablage** wird nur bei `Strg+V` bzw. «Bild aus Zwischenablage einfügen» gelesen.
- **Textfelder, Formeln und Bilder** sind normale PDF-Objekte. Damit sie später wieder bearbeitbar sind, stehen Text, Formatierung und Schrift zusätzlich als Daten im Objekt (`/PDFEditorBox`) – nur was im Feld sichtbar ist, **kein** Benutzername, keine Zeit, kein Dateipfad. Daten aus fremden PDFs werden streng geprüft; als Schrift wird nur eine installierte Schrift akzeptiert.

### 3.8 Netzwerk und Windows-Firewall
- **Im Programm:** Python-Socket-Funktionen sind ersetzt; zusätzlich blockiert ein **Audit-Hook** Socket-Verbindungen und DNS auch auf der C-Ebene, HTTP/FTP/Mail/Browser-Aufrufe und das Laden der Windows-Netzwerk-DLLs (`ws2_32`, `wininet`, `winhttp` …). Beim Start prüft sich die Sperre selbst; wirkt sie nicht vollständig, erscheint eine Sicherheitswarnung.
- **Was das nicht garantiert:** Es ist ein Schutz *innerhalb* des Programms. Eine native Bibliothek könnte Windows-Netzwerkfunktionen direkt aufrufen. Eine echte Sperre auf Betriebssystemebene gibt nur die **Windows-Firewall**:
  ```powershell
  New-NetFirewallRule -DisplayName "PDF Editor – kein Netzwerk" -Direction Outbound -Action Block `
      -Program "$env:ProgramFiles\PDF Editor\PDF-Editor.exe"
  # bei «Nur für mich»-Installation:
  # -Program "$env:LOCALAPPDATA\Programs\PDF Editor\PDF-Editor.exe"
  ```
  Prüfen: `Get-NetFirewallRule -DisplayName "PDF Editor*"` · Entfernen: `Remove-NetFirewallRule -DisplayName "PDF Editor – kein Netzwerk"`. Die Regel gilt auch für den Prüfprozess (dieselbe EXE).
- **Netzwerk gibt es nur beim Bauen** (Abschnitt 4): pip lädt die festgelegten Pakete von pypi.org; optional winget (Inno Setup, nur nach Zustimmung); optional der Zeitstempeldienst beim Signieren.

### 3.9 Abhängigkeiten und bekannte Sicherheitslücken (Stand 30.11.2026)

| Paket | Version | Bewertung |
|---|---|---|
| PyMuPDF / MuPDF | 1.28.2 | Nicht betroffen von CVE-2026-3308, -25556, -7233 (behoben bis 1.28.0). **Offen: CVE-2026-112036** (Double Free in der Signatur-Sperre, MuPDF 1.28.0–1.28.5, mittel, CVSS 4.3–5.3). Nur über die Signier-Funktionen erreichbar, die das Programm nicht nutzt; diese sind beim Laden gesperrt (`security.disable_signing_api`, geprüft im Build-Selbsttest). Keine PyMuPDF-Version mit Korrektur: PyMuPDF 2.2 enthält MuPDF 1.28.6 (laut Versionshinweis nur ein Brotli-Update) und schwärzt fehlerhaft (nachfolgender Text verschiebt sich, die Schwärzungsprüfung schlägt fehl) – deshalb **nicht** übernommen. |
| PySide6-Essentials / shiboken6 (Qt) | **6.11.3** | Gewählt statt 6.12.0 (Begründung und Prüfbericht: `docs/AENDERUNGEN_1.9.4.md`). Qt 6.11.3 erschien **nach** 6.12.0 und enthält die Korrektur für **CVE-2026-105924** (Qt Core; im Qt-Quelltext und mit präparierten Daten geprüft – Qt 6.12.0 stürzt ab, 6.11.3 nicht) sowie neuere Fremdbibliotheken (libpng 1.6.59, FreeType 2.15.0, HarfBuzz 14.6.0, PCRE2 10.49). **Offen in 6.11.3:** CVE-2026-15037 (Qt XML, niedrig) und CVE-2026-116337 (Qt Network, niedrig) – beide Module sind **nicht** im Programm (Build bricht sonst ab). Nur in 6.12.0, nicht in 6.11.3: TGA-Härtung (TGA-Leser entfernt) und kleinere Korrekturen ohne erreichbaren Pfad. PySide6 6.12.1 (behebt alles) ist auf PyPI noch nicht verfügbar. |
| fonttools | 4.68.0 | Keine bekannte Lücke (pypi.org/OSV). Verlangt Python ≥ 3.11. |
| pip (nur Build) | 26.3 | Neu festgelegt: Die mit Python gelieferte pip-Version kann bekannte Lücken haben (CVE-2025-8869, CVE-2026-1703, -3219, -6357, -8643, -13346). |
| PyInstaller, hooks-contrib, altgraph, packaging, pefile, pywin32-ctypes, setuptools (nur Build) | 6.22.3, 2026.10, 0.17.5, 26.4, 2024.8.26, 0.2.3, 84.2.1 | Keine bekannte Lücke (pypi.org/OSV). |
| Inno Setup | 6 | Nur beim Bauen; nicht automatisch geprüft. |

Alle Pakete mit fester Version und SHA-256-Hash (gegen pypi.org abgeglichen); zur Laufzeit wird nichts nachgeladen. Welche Pakete und Dateien tatsächlich im Programm stecken, zeigt die Stückliste (SBOM, 4.1). Bei jedem Build läuft die CVE-Prüfung (4.6).

### 3.10 Was ist umgesetzt, was getestet, was braucht zusätzliche Massnahmen?

| Massnahme | Umgesetzt | Durch Tests bestätigt | Zusätzlich nötig / empfohlen |
|---|:-:|:-:|---|
| Kein Netzwerk im Betrieb | ✅ | ✅ (kein einziger Netzwerkversuch beim Öffnen/Bearbeiten/Schwärzen/Speichern) | Garantie auf Betriebssystemebene nur mit **Firewall-Regel** (3.8) |
| JavaScript aus, Abschaltung geprüft | ✅ | ✅ | – |
| Keine Ausführung von Aktionen, Links, Anhängen | ✅ | ✅ | – |
| Prüfprozess mit Zeit-/Speichergrenze, fail-closed (Grenzen werden zurückgelesen) | ✅ | ✅ (Linux, inkl. simuliertem Fehler); Windows-Job-Objekt: **nicht getestet**, Build-Prüfung bricht ab, wenn nicht bestätigt | Sandbox / niedrigere Integritätsstufe: nicht umgesetzt |
| Hauptprogramm öffnet nur die im Prüfprozess neu geschriebene Fassung; Anhänge nur im Prüfprozess | ✅ | ✅ | Darstellung/Bearbeitung weiterhin im Hauptprozess |
| Schwärzung: jede Fläche, nicht prüfbare Inhalte fail-closed, Suche in allen Objekten/Datenströmen | ✅ | ✅ (`review_test.py`) | – |
| Änderungserkennung über SHA-256, sicheres Aufräumen | ✅ | ✅ | Windows-Testlauf empfohlen |
| SBOM, Netzwerk-Selbsttest des fertigen Programms | ✅ | ✅ (Linux-Build) | Windows-Build prüfen |
| Grenzen gegen Speicher-/CPU-Erschöpfung | ✅ | ✅ | – |
| Echte Schwärzung: Markieren → Bestätigen → Entfernen, Prüfung im Dokument und in der gespeicherten Datei, kein falscher Erfolg | ✅ | ✅ (65 gezielte Tests, auch mit pdftotext, pdfimages, qpdf; Nachweis ohne schwarze Flächen) | bei sehr vertraulichen Dokumenten zusätzlich mit einem anderen PDF-Programm prüfen |
| Bereinigung versteckter Daten | ✅ | ✅ | – |
| Atomares Speichern | ✅ | ✅ | – |
| Keine Autostart-Einträge, Dienste, Aufgaben | ✅ | ✅ | Nachkontrolle mit Autoruns (Sysinternals) |
| Unterschrift DPAPI-verschlüsselt | ✅ | teilweise (ohne DPAPI wird nachweislich nichts gespeichert) | Windows-Testlauf empfohlen |
| Minimales Qt im Programm: nur Qt Core/Gui/Widgets/PrintSupport/Svg, Plugins nur qwindows, qjpeg, qgif, qtiff, qsvg (Positivliste); keine Versionsmischung (Dateiversion **und** SHA-256 jeder Qt-Datei, fehlende Abhängigkeiten per pefile) | ✅ | ✅ (Linux-Build, Windows-DLLs aus dem Wheel mit pefile) | Windows-Build prüfen |
| Fremde Bilder nur als PNG/JPEG/BMP/GIF/TIFF, am Inhalt erkannt | ✅ | ✅ (`qt_test.py`) | – |
| Feste Abhängigkeiten mit Hash, automatische CVE-Prüfung beim Bauen (Release blockiert bei hohen/kritischen Lücken ohne begründete Ausnahme) | ✅ | ✅ (`deps_test.py`, Online-Prüfung gegen pypi.org ausgeführt) | `cve_review.json` regelmässig pflegen; **CVE-2026-112036 offen** (eingedämmt) |
| Signierte Setups und EXE, Signatur geprüft | ✅ (Pflicht im Release-Modus) | – (nicht getestet) | Code-Signing-Zertifikat |

### 3.11 Bekannte Grenzen
- **Qt im Hauptprogramm** verarbeitet weiterhin fremde Daten, unabhängig vom Prüfprozess: eingefügte Bilder (PNG/JPEG/BMP/GIF/TIFF-Leser von Qt), die Zwischenablage, Schriften der Oberfläche und Dateinamen/Pfade. «Bilder als Seiten einfügen» übergibt die Bilddatei der PDF-Engine im Hauptprogramm.
- Der Prüfprozess läuft mit den Rechten des angemeldeten Benutzers (keine Sandbox). Er stellt jede Seite verkleinert dar, liest den Text aber nur auf den ersten 20 Seiten vollständig; das Hauptprogramm verarbeitet danach die neu geschriebene Fassung selbst.
- Auf Systemen, auf denen die Ressourcengrenzen nicht aktiviert und bestätigt werden können, öffnet das Programm keine PDFs (gewollt).
- Es gibt keine vollständige Sicherheit und keine absolute Schwärzungsgarantie.
- Bis zum Speichern bzw. Schliessen hält der Rückgängig-Verlauf den Originalinhalt im Arbeitsspeicher.
- «Hinter den Text» legt ein Bild hinter **alles** auf der Seite – bei Seiten mit deckendem Hintergrund (z. B. exportierte Folien) ist es dann nicht mehr sichtbar.
- Ausgeblendete Ebenen (optionale Inhalte) werden nicht gesondert angezeigt.

---

## 4. Bauen, Signieren, Testen

### 4.1 Setup bauen
Voraussetzung: Python 3.11 – 3.14 (`winget install -e --id Python.Python.3.14`; PySide6 6.11.3 unterstützt 3.15 nicht). Im Projektordner **`build.bat` doppelklicken**:
1. Virtuelle Umgebung `.venv\` anlegen (einmalig).
2. Zuerst pip selbst aus `requirements-pip.txt`, dann die Pakete aus `requirements.txt` und `requirements-build.txt` installieren – nur exakt diese Versionen, jede Datei per SHA-256 geprüft (`--require-hashes --only-binary=:all: --no-deps`).
3. **CVE-Prüfung** (4.6). Im Release-Modus bricht der Build bei offenen hohen/kritischen/unbekannten Lücken ohne gültige Ausnahme ab.
4. Programm mit PyInstaller bauen und **prüfen**: Der Build bricht ab, wenn Qt-Netzwerk-/TLS-/WebEngine-Bestandteile oder Schlüsseldateien (`.pfx`, `.p12`, `.pem`, `.key`) enthalten sind, der Prüfprozess des fertigen Programms nicht funktioniert oder seine Ressourcengrenzen nicht bestätigt, der Selbsttest (`--selftest-security`) einen Netzwerkversuch zulässt oder Netzwerkmodule lädt, oder `QtNetwork`, `http.client`, `urllib.request`, `ftplib`, `smtplib` im Programm importierbar sind. Ausserdem: Qt-Module mit bekannten Lücken (Qt XML, HTTP Server, WebSockets, Qt3D, Qt5Compat, CoAP, QML/Quick) sowie Qt PDF, Qt SQL, Designer, VirtualKeyboard, Lottie, `opengl32sw.dll` und OpenSSL werden entfernt bzw. dürfen nicht enthalten sein; Qt-Plugins nur laut Positivliste (`build.PLUGIN_ALLOW`: qwindows, qjpeg, qgif, qtiff, qsvg); der Selbsttest meldet die Bildleser und Qt-Module des fertigen Programms (Abbruch bei Abweichung); die Signier-Funktionen der PDF-Engine müssen gesperrt sein; **alle** Qt-DLLs und -Plugins müssen die Qt-Version der Build-Umgebung haben (Windows: Dateiversion), jede Datei aus PySide6/shiboken6 byte-gleich mit der installierten (SHA-256), und keine importierte Qt-Bibliothek darf fehlen (Windows: pefile).
5. Setup mit Inno Setup erstellen (fehlt es, wird die Installation über winget angeboten – nur mit Zustimmung).

Ergebnis: `output\PDF-Editor-Setup-X.Y.Z.exe`, `output\PDF-Editor-Setup-X.Y.Z.exe.sha256` und die Stückliste `output\PDF-Editor-X.Y.Z-sbom.cdx.json` (CycloneDX: Pakete mit Version/Lizenz/Hash und ob sie im Programm stecken, MuPDF-/Qt-Version, jede Programmdatei mit SHA-256 und – unter Windows – Dateiversion, dazu die Ergebnisse der CVE-Prüfung als «vulnerabilities») sowie `output\cve-report.json`. Nur das Programm ohne Setup: `.venv\Scripts\python.exe build.py --no-installer` → `dist\PDF-Editor\`.

Beim Bauen entstehen: `.venv\` (~500 MB), `build\`, `dist\`, `output\` sowie die Caches `%LOCALAPPDATA%\pip\Cache\` und `%LOCALAPPDATA%\pyinstaller\` – alles gefahrlos löschbar (Setups in `output\` vorher sichern).

### 4.2 Signieren
Mit einem Code-Signing-Zertifikat im Windows-Zertifikatspeicher und signtool (Windows SDK):

```bat
set PDFEDITOR_SIGN_THUMBPRINT=<SHA1-Fingerabdruck>
set PDFEDITOR_SIGN_TIMESTAMP=<URL>     & rem optional, nur dann Netzwerkzugriff beim Signieren
set PDFEDITOR_RELEASE=1                & rem Release-Modus: Signatur ist Pflicht
build.bat
```

Programm, Setup und Deinstallationsprogramm werden signiert; Programm und Setup werden danach mit `signtool verify /pa` geprüft. Ohne Zertifikat oder ohne signtool bricht der Release-Modus ab.

**Echtheit prüfen:** `(Get-FileHash .\PDF-Editor-Setup-X.Y.Z.exe -Algorithm SHA256).Hash` muss mit dem Wert in der `.sha256`-Datei übereinstimmen; bei signierten Setups zusätzlich Rechtsklick → *Eigenschaften → Digitale Signaturen*.

### 4.3 Ohne Setup starten
```powershell
.venv\Scripts\python.exe pdf_editor.py [datei.pdf]
```

### 4.4 Tests
```powershell
.venv\Scripts\python.exe tests\run_all.py
```
Erwartet: **«ERGEBNIS: alle Tests bestanden»** (466 Prüfungen; in `qt_test.py` werden 2 optionale Prüfungen ohne Zusatzangaben übersprungen). Die Tests laufen ohne Bildschirm und ohne Netzwerk und verwenden nur selbst erzeugte Testdateien in einem temporären Ordner.

| Datei | Prüfungen | Inhalt |
|---|--:|---|
| `security_test.py` | 39 | defekte/manipulierte PDFs (inkl. Fuzzing mit 80 veränderten PDFs), Grenzen, Speicherfehler, externe Änderungen, Schwärzen, Datenschutz, Netzwerksperre |
| `hardening_test.py` | 60 | Netzwerk (auch C-Ebene/DNS/DLLs), Prüfprozess (Absturz, Hänger, Speichergrenze), JavaScript und aktive Inhalte, Schwärzungs-Fehlerfälle, Bereinigung, Dateien/Windows, Stabilität |
| `function_test.py` | 28 | alle Werkzeuge und Funktionen |
| `pages_test.py` | 19 | Seitenverwaltung |
| `boxes_test.py` | 38 | Textblöcke, Textfelder, Formeln, Hoch-/Tiefzahlen, Schnelleingabe |
| `objects_test.py` | 55 | Auswählen/Verschieben, Zwischenablage, Leuchtstift, Anordnen, Fenster-Fragen |
| `redaction_test.py` | 65 | Schwärzung mit gezielten Test-PDFs: normaler Text, Text in Bildern, OCR-Schicht, unsichtbarer/weisser Text, Vektorgrafiken, Kommentare, Formularfelder, Links, Metadaten, überlagerte und ausgeblendete Ebenen, Alternativtexte, Strukturbaum, private Daten, Vorschaubild, Transparenzmaske, geteiltes Bild, frühere Revision. Prüft wie ein Angreifer (Kopieren, Suchen, pdftotext, Objekte/Datenströme, Bilder extrahieren, Revisionen, nicht referenzierte Objekte) und weist nach, dass ohne die schwarzen Flächen nichts mehr lesbar ist |
| `review_test.py` | 36 | Regressionstests zur Sicherheitsüberprüfung von 1.9.0, je Befund: jede Fläche trotz eigener Textfelder (auch Seiten-Export), nicht prüfbare Inhalte fail-closed und getrennt im Bericht, eingebettete PDFs (Text, Metadaten, Kommentar, Lesezeichen, Passwort, beschädigt, zu gross, Entpack-Bombe), Reste in weiteren Objekten/Datenströmen und Entfernen, nur neu geschriebene Fassung im Hauptprozess, fail-closed Ressourcengrenzen, Schwärzung ohne Textverschiebung, Änderungserkennung |
| `textredact_test.py` | 42 | «Text schwärzen» (zeichengenau): Werkzeug und Taste J, ein Wort / Teil eines Wortes / einzelner Buchstabe / Ziffern über Leerzeichen / mehrzeilig mit Start und Ende mitten im Wort / gedrehte Seite genau markiert, Vorschau zeichengenau, leerer Bereich markiert nichts, enger Zeilenabstand (14/11/9 pt, drei Schriften) ohne Nachbartext, überlappende Zeichen abgelehnt, «Bereich schwärzen» unverändert, Anwenden und Speichern: Wörter entfernt, Nachbartext an gleicher Position, nichts in Objekten/Datenströmen/Rohdaten |
| `deps_test.py` | 40 | Abhängigkeitssicherheit: feste Versionen, Hashes, nur PyPI, Python-Mindest- und -Höchstversion, getestete = festgelegte Versionen; CVE-Prüfung (Versionsbereiche, Schweregrade, Ausnahmen, Release-Blockade, fail-closed ohne Netz); CVE-2026-112036: Signier-Funktionen gesperrt, PDF mit Signaturfeld und Sperre sicher verarbeitet; Qt-Lücken nicht erreichbar; ungewöhnlich grosse PDFs (3000 Seiten, 14'400-pt-Seite, 20'000 Objekte, Objekt-Grenze) |
| `qt_test.py` | 44 (+2 optional) | Qt/PySide6: Qt-Laufzeit = PySide6 = shiboken6 = festgelegt; CVE-2026-105924 mit präparierten Daten (eigener Aufruf und präparierte Plugin-Datei mit `QT_DEBUG_PLUGINS`, ohne eigenen Aufruf); CVE-Liste mit Versionsbereichen je Qt-Zweig; Plugin-Positivliste, verbotene Module, Versionsmischung, Byte-Vergleich; Bildformate am Inhalt erkannt; Oberfläche (Start, Menüs, Werkzeugleisten, 10 Dialoge, Dateiauswahl, gerenderte Seiten, Themes mit SVG); Prüfprozess lädt kein Qt, Absturz/Abbruch/unsinnige Antwort des Prüfprozesses; Qt-Umgebungsvariablen. Optional: `PDFEDITOR_QT_WHEEL_DIR` (echte Windows-DLLs) und `PDFEDITOR_QT_GEGENPROBE_PY` (Gegenprobe mit Qt 6.12.0) |

### 4.5 Neue Version
1. In `pdf_editor.py` die Version erhöhen (`APP_VERSION = "X.Y.Z"`).
2. Tests laufen lassen (`tests\run_all.py`), CVE-Prüfung (`cve_check.py --release`), dann `build.bat`.
3. Das neue Setup ersetzt die installierte Version automatisch (gleicher Ordner, Einstellungen bleiben). Eine ältere Version über eine neuere zu installieren, wird abgefangen. Stille Installation: `/VERYSILENT /SUPPRESSMSGBOXES`.
4. **Nie ändern:** `MyAppGuid` in `installer/setup.iss` und `APP_MUTEX` in `pdf_editor.py` – sonst funktionieren Updates nicht mehr.

### 4.6 CVE-Prüfung (`cve_check.py`)
Läuft bei jedem Build vor dem Bauen und lässt sich auch einzeln starten: `.venv\Scripts\python.exe cve_check.py [--release] [--offline]`.

| Quelle | Was |
|---|---|
| `cve_review.json` | Geprüfte Liste bekannter Lücken der C-Bibliotheken im Programm (MuPDF in PyMuPDF, Qt in PySide6) mit Versionsbereich (für Qt mehrere Bereiche je Zweig 6.8/6.11/6.12 im Feld `affected` – eine höhere Versionsnummer ist nicht automatisch korrigiert), Schweregrad, Erreichbarkeit, Quellen und begründeten Ausnahmen (Grund, Prüfer, Datum, Ablaufdatum – höchstens ein Jahr) |
| pypi.org (nur beim Bauen, dieselbe Quelle wie pip) | Für jedes installierte Paket der Build-Umgebung (auch pip, setuptools, PyInstaller) die bekannten Lücken laut PyPI/OSV |

| Fund | Normaler Build | Release-Build (`--release` bzw. `PDFEDITOR_RELEASE=1`) |
|---|---|---|
| kritisch / hoch / Schweregrad unbekannt, ohne gültige Ausnahme | Warnung | **Abbruch** |
| mit gültiger, begründeter Ausnahme | im Bericht | im Bericht |
| mittel / niedrig | im Bericht | im Bericht |
| Abfrage bei pypi.org fehlgeschlagen oder `--cve-offline` | Warnung | **Abbruch** (fail-closed) |

PyPI liefert keinen Schweregrad; solche Funde gelten als «unbekannt» und blockieren den Release, bis sie behoben oder begründet sind. Ergebnis: `output\cve-report.json` und Abschnitt «vulnerabilities» der SBOM.

**Grenzen:** Die Liste der C-Bibliotheken (`cve_review.json`) wird von Hand gepflegt – Stand siehe Feld `reviewed`. Die in MuPDF enthaltenen Fremdbibliotheken (z. B. FreeType, HarfBuzz, OpenJPEG, Brotli), die Python-Laufzeit selbst und Inno Setup werden nicht automatisch geprüft. Bei jedem Abhängigkeits-Update und mindestens monatlich mit NVD, OSV und den Herstellerhinweisen abgleichen.
