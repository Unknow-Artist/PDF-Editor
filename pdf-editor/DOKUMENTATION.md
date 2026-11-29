# PDF Editor – Dokumentation

> **Version 1.8.0** · Stand 29.11.2026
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
| Programmiersprache | Python 3.10 – 3.15 |
| Bibliotheken | PyMuPDF 1.28.2 (PDF-Engine MuPDF), PySide6 6.12.0 (Qt-Oberfläche), fontTools 4.68.0 |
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
| `requirements.txt`, `requirements-build.txt` | Python-Pakete mit festen Versionen und SHA-256-Hashes |
| `tests/` | Automatische Tests (`run_all.py` startet alle) |
| `docs/screenshots/` | Bilder für das README |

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
| Bilddatei zum Einfügen | 100 MB / 100 Megapixel | Bild-«Bomben» werden vor dem Laden erkannt |
| Rückgängig-Speicher | 768 MB | bei sehr grossen PDFs automatisch weniger Rückgängig-Schritte |
| Textfeld-Daten | 200 KB, 50'000 Zeichen, 5'000 Teile | ungültige Daten werden ignoriert |
| Formeln | 2'000 Zeichen, 24 Ebenen | Fehlermeldung |
| **Prüfprozess: Zeit** | 90 s | danach abgebrochen, PDF abgelehnt |
| **Prüfprozess: Arbeitsspeicher** | 3 GB | darüber: Abbruch, PDF abgelehnt |

Die Werte stehen oben in `security.py`. Vor dem Einlesen wird nur die Dateigrösse geprüft; alle anderen Grenzen prüft zuerst der Prüfprozess (3.3).

### 3.3 Öffnen und Prüfprozess
Ablauf: Grösse prüfen → PDF-Kennung prüfen → **Prüfprozess** → aus dem Speicher öffnen (Original wird nicht gesperrt) → JavaScript abschalten **und die Abschaltung prüfen** (sonst wird die PDF nicht geöffnet) → bei Passwortschutz entsperren, nur im Arbeitsspeicher entschlüsselt halten und den entschlüsselten Inhalt erneut im Prüfprozess prüfen → Seiten-/Objektgrenzen prüfen → jede Seite probeweise laden. Automatisch reparierte Dateien werden gemeldet.

**Prüfprozess:** Jede fremde PDF (Öffnen, Einfügen, Anhängen, Zuletzt geöffnet, Hineinziehen) wird zuerst in einem **eigenen Prozess** geöffnet – dieselbe EXE mit `--pdf-probe`, ohne Fenster, Daten nur über eine Pipe (es entstehen keine Dateien).
- **Grenzen:** Windows-Job-Objekt mit 3 GB Speicher, CPU-Zeitgrenze, **keine weiteren Prozesse**, niedrigere Priorität, Netzwerksperre; der Hauptprozess bricht nach 90 Sekunden ab.
- **Geprüft wird:** Öffnen, JavaScript-Abschaltung, Seiten-/Objektgrenzen, jede Seite laden, Anmerkungen, Formularfelder und Feldwerte, eingebettete Dateien, Lesezeichen, die ersten 20 Seiten probehalber darstellen und Text lesen, aktive Inhalte.
- **Verhalten:** Stürzt die PDF-Engine im Prüfprozess ab, hängt sie oder überschreitet sie eine Grenze, wird die PDF **nicht geöffnet** und verständlich gemeldet; das bisher offene Dokument bleibt unverändert. Lässt sich der Prüfprozess nicht starten, wird ebenfalls nichts geöffnet.

**Aktive Inhalte** (JavaScript, automatische Aktionen, Programmstart-Links, Formular-Übermittlung, Anhänge, Multimedia) werden beim Öffnen erkannt und als **Sicherheitshinweis** in der Statusleiste gemeldet – ausgeführt wird davon nichts.

### 3.4 Speichern
1. Schreiben in eine Zwischendatei `.~pdfeditor-*.tmp` im Zielordner (immer vollständig neu, nie «inkrementell» – keine alten Fassungen in der Datei),
2. auf die Festplatte zwingen (fsync),
3. **Zwischendatei neu öffnen und prüfen** (lesbar, Passwort korrekt, Seitenzahl stimmt; bei geschwärzten Dokumenten zusätzlich die Schwärzungsprüfung),
4. erst dann das Original **atomar** ersetzen.

Bei jedem Fehler (Festplatte voll, keine Rechte, Datei gesperrt, defekte Ausgabe, Schwärzungsreste) bleibt das Original **unverändert** und die Zwischendatei wird gelöscht. Das gilt für alle Speicherwege (Speichern, Speichern unter, verkleinert, geschützt, Seiten als neue PDF). Wurde die Datei seit dem Öffnen von einem anderen Programm geändert, fragt der Editor vor dem Überschreiben. Der Bilder-Export überschreibt keine Dateien ohne Rückfrage.

### 3.5 Schwärzen
- Entfernt im Bereich **dauerhaft**: Text (auch in eingebetteten Objekten und teilweise überdeckte Zeichen), Bildpixel, überdeckte Grafiken sowie Notizen, Kommentare, Formularfelder, Links und Textfeld-Daten, die den Bereich berühren.
- **Alle Suchtreffer schwärzen** entfernt den Begriff zusätzlich (Gross-/Kleinschreibung egal) aus Lesezeichen, Dokumenteigenschaften, XMP-Metadaten, Kommentaren, Formularfeldern, Link-Adressen und Textfeld-Daten auf allen Seiten.
- **Prüfung direkt nach jedem Schwärzen:** kein Text mehr in der Fläche, keine Anmerkung, kein Feld, kein Link und keine Textfeld-Daten, die sie berühren. Schlägt die Prüfung fehl, wird die **ganze Schwärzung zurückgenommen** und gemeldet. Es gibt keine Erfolgsmeldung für eine unbestätigte Schwärzung.
- **Beim Speichern** eines geschwärzten Dokuments:
  1. **Gesamtprüfung:** geschwärzte Flächen, «Alle Treffer»-Begriffe im Seitentext, geschwärzte Wörter in Dokumenteigenschaften, XMP, Lesezeichen, Kommentaren, Formularwerten, Links, Textfeld-Daten und Namen/Beschreibungen eingebetteter Dateien. Was nicht geprüft werden konnte, wird als **«nicht geprüft»** gemeldet.
  2. Angebot, gefundene Reste ebenfalls zu entfernen.
  3. Angebot **«Dokument bereinigen»** (3.6).
  4. Ist die Schwärzung danach nicht vollständig bestätigt, wird ausdrücklich gefragt («trotzdem speichern?», Vorgabe: Nein).
  5. Gründliches Neuschreiben und **Prüfung der gespeicherten Zwischendatei**: Findet sich dort ein nicht ausdrücklich akzeptierter Rest, wird die Zieldatei **nicht** ersetzt.
  6. **Schwärzungsbericht:** was bestätigt entfernt wurde, was bewusst gespeichert wurde und was nicht geprüft werden konnte. Der **Rückgängig-Verlauf wird gelöscht**, weil er den ungeschwärzten Inhalt enthielt.
- Bis zum Speichern kann alles mit Strg+Z rückgängig gemacht werden (nur im Arbeitsspeicher).
- **Grenzen:**
  - Text, der nur als **Bild** existiert (Scans), wird in den geschwärzten Flächen pixelgenau entfernt, aber von «Alle Suchtreffer schwärzen» und der Restprüfung nicht gefunden (keine Texterkennung).
  - Der **Inhalt eingebetteter Dateien/Anhänge** wird nicht durchsucht – er wird als «nicht geprüft» gemeldet; vor der Weitergabe mit «Dokument bereinigen» entfernen.
  - Notizen, Formularfelder und Links, die eine Fläche berühren, werden ganz entfernt (nicht nur der berührte Teil).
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

### 3.9 Abhängigkeiten und bekannte Sicherheitslücken (Stand 27.11.2026)

| Paket | Version | Bewertung |
|---|---|---|
| PyMuPDF / MuPDF | 1.28.2 | Enthält die Korrekturen für **CVE-2026-3308** (mögliche Codeausführung über präparierte Bilder) und **CVE-2026-7233**. **Offen:** CVE-2026-112036 (beim Sperren digitaler Signaturen) – diese Funktion nutzt der PDF Editor nicht; Abstürze der PDF-Engine fängt der Prüfprozess ab. CVE-2026-25556 (Barcode-Erkennung) und CVE-2026-3029 (Kommandozeilenwerkzeug) betreffen nicht verwendete Teile. |
| PySide6-Essentials / shiboken6 | 6.12.0 | Bekannte Qt-Hinweise für 6.12.0 betreffen Module, die der PDF Editor nicht verwendet bzw. die nicht enthalten sind. Aktualisieren, sobald 6.12.1 erscheint. |
| fonttools | 4.68.0 | Keine bekannte offene Lücke. |
| PyInstaller / hooks-contrib | 6.22.3 / 2026.10 | Keine bekannte offene Lücke; nur beim Bauen. |
| Inno Setup | 6 | Nur beim Bauen. |

Alle Pakete mit fester Version und SHA-256-Hash; zur Laufzeit wird nichts nachgeladen. Empfehlung: regelmässig nach neuen Sicherheitslücken dieser Pakete schauen.

### 3.10 Was ist umgesetzt, was getestet, was braucht zusätzliche Massnahmen?

| Massnahme | Umgesetzt | Durch Tests bestätigt | Zusätzlich nötig / empfohlen |
|---|:-:|:-:|---|
| Kein Netzwerk im Betrieb | ✅ | ✅ (kein einziger Netzwerkversuch beim Öffnen/Bearbeiten/Schwärzen/Speichern) | Garantie auf Betriebssystemebene nur mit **Firewall-Regel** (3.8) |
| JavaScript aus, Abschaltung geprüft | ✅ | ✅ | – |
| Keine Ausführung von Aktionen, Links, Anhängen | ✅ | ✅ | – |
| Prüfprozess mit Zeit-/Speichergrenze | ✅ | ✅ (Linux); Windows: Selbsttest beim Bauen | Sandbox / niedrigere Integritätsstufe: nicht umgesetzt |
| Grenzen gegen Speicher-/CPU-Erschöpfung | ✅ | ✅ | – |
| Schwärzung geprüft, kein falscher Erfolg | ✅ | ✅ (auch mit pdftotext) | bei sehr vertraulichen Dokumenten zusätzlich mit einem anderen PDF-Programm prüfen |
| Bereinigung versteckter Daten | ✅ | ✅ | – |
| Atomares Speichern | ✅ | ✅ | – |
| Keine Autostart-Einträge, Dienste, Aufgaben | ✅ | ✅ | Nachkontrolle mit Autoruns (Sysinternals) |
| Unterschrift DPAPI-verschlüsselt | ✅ | teilweise (ohne DPAPI wird nachweislich nichts gespeichert) | Windows-Testlauf empfohlen |
| Feste Abhängigkeiten mit Hash | ✅ | ✅ | regelmässige Kontrolle (3.9) |
| Signierte Setups | ✅ (Pflicht im Release-Modus) | – | Code-Signing-Zertifikat |

### 3.11 Bekannte Grenzen
- Der Prüfprozess läuft mit den Rechten des angemeldeten Benutzers. Er stellt nur die ersten 20 Seiten probehalber dar; Fehler auf späteren Seiten werden im Hauptprogramm abgefangen und gemeldet.
- Bis zum Speichern bzw. Schliessen hält der Rückgängig-Verlauf den Originalinhalt im Arbeitsspeicher.
- «Hinter den Text» legt ein Bild hinter **alles** auf der Seite – bei Seiten mit deckendem Hintergrund (z. B. exportierte Folien) ist es dann nicht mehr sichtbar.
- Ausgeblendete Ebenen (optionale Inhalte) werden nicht gesondert angezeigt.

---

## 4. Bauen, Signieren, Testen

### 4.1 Setup bauen
Voraussetzung: Python 3.10 – 3.15 (`winget install -e --id Python.Python.3.15`). Im Projektordner **`build.bat` doppelklicken**:
1. Virtuelle Umgebung `.venv\` anlegen (einmalig).
2. Pakete aus `requirements.txt` und `requirements-build.txt` installieren – nur exakt diese Versionen, jede Datei per SHA-256 geprüft (`--require-hashes --only-binary=:all: --no-deps`).
3. Programm mit PyInstaller bauen und **prüfen**: Der Build bricht ab, wenn Qt-Netzwerk-/TLS-/WebEngine-Bestandteile oder Schlüsseldateien (`.pfx`, `.p12`, `.pem`, `.key`) enthalten sind oder der Prüfprozess des fertigen Programms nicht funktioniert.
4. Setup mit Inno Setup erstellen (fehlt es, wird die Installation über winget angeboten – nur mit Zustimmung).

Ergebnis: `output\PDF-Editor-Setup-X.Y.Z.exe` und `output\PDF-Editor-Setup-X.Y.Z.exe.sha256`. Nur das Programm ohne Setup: `.venv\Scripts\python.exe build.py --no-installer` → `dist\PDF-Editor\`.

Beim Bauen entstehen: `.venv\` (~500 MB), `build\`, `dist\`, `output\` sowie die Caches `%LOCALAPPDATA%\pip\Cache\` und `%LOCALAPPDATA%\pyinstaller\` – alles gefahrlos löschbar (Setups in `output\` vorher sichern).

### 4.2 Signieren
Mit einem Code-Signing-Zertifikat im Windows-Zertifikatspeicher und signtool (Windows SDK):

```bat
set PDFEDITOR_SIGN_THUMBPRINT=<SHA1-Fingerabdruck>
set PDFEDITOR_SIGN_TIMESTAMP=<URL>     & rem optional, nur dann Netzwerkzugriff beim Signieren
set PDFEDITOR_RELEASE=1                & rem Release-Modus: Signatur ist Pflicht
build.bat
```

Programm, Setup und Deinstallationsprogramm werden signiert und mit `signtool verify /pa` geprüft. Ohne Zertifikat bricht der Release-Modus ab.

**Echtheit prüfen:** `(Get-FileHash .\PDF-Editor-Setup-X.Y.Z.exe -Algorithm SHA256).Hash` muss mit dem Wert in der `.sha256`-Datei übereinstimmen; bei signierten Setups zusätzlich Rechtsklick → *Eigenschaften → Digitale Signaturen*.

### 4.3 Ohne Setup starten
```powershell
.venv\Scripts\python.exe pdf_editor.py [datei.pdf]
```

### 4.4 Tests
```powershell
.venv\Scripts\python.exe tests\run_all.py
```
Erwartet: **«ERGEBNIS: alle Tests bestanden»** (237 Prüfungen). Die Tests laufen ohne Bildschirm und ohne Netzwerk und verwenden nur selbst erzeugte Testdateien in einem temporären Ordner.

| Datei | Prüfungen | Inhalt |
|---|--:|---|
| `security_test.py` | 39 | defekte/manipulierte PDFs (inkl. Fuzzing mit 80 veränderten PDFs), Grenzen, Speicherfehler, externe Änderungen, Schwärzen, Datenschutz, Netzwerksperre |
| `hardening_test.py` | 59 | Netzwerk (auch C-Ebene/DNS/DLLs), Prüfprozess (Absturz, Hänger, Speichergrenze), JavaScript und aktive Inhalte, Schwärzungs-Fehlerfälle, Bereinigung, Dateien/Windows, Stabilität |
| `function_test.py` | 27 | alle Werkzeuge und Funktionen |
| `pages_test.py` | 19 | Seitenverwaltung |
| `boxes_test.py` | 38 | Textblöcke, Textfelder, Formeln, Hoch-/Tiefzahlen, Schnelleingabe |
| `objects_test.py` | 55 | Auswählen/Verschieben, Zwischenablage, Leuchtstift, Anordnen, Fenster-Fragen |

### 4.5 Neue Version
1. In `pdf_editor.py` die Version erhöhen (`APP_VERSION = "X.Y.Z"`).
2. Tests laufen lassen, dann `build.bat`.
3. Das neue Setup ersetzt die installierte Version automatisch (gleicher Ordner, Einstellungen bleiben). Eine ältere Version über eine neuere zu installieren, wird abgefangen. Stille Installation: `/VERYSILENT /SUPPRESSMSGBOXES`.
4. **Nie ändern:** `MyAppGuid` in `installer/setup.iss` und `APP_MUTEX` in `pdf_editor.py` – sonst funktionieren Updates nicht mehr.
