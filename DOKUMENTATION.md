# PDF Editor – Dokumentation

> **Version 2.0.1** · Stand 07.12.2026 · Sicherheitsprüfung und Korrekturen: [docs/SECURITY_AUDIT_2.0.1.md](docs/SECURITY_AUDIT_2.0.1.md), [docs/SECURITY_FIXES_2.0.1.md](docs/SECURITY_FIXES_2.0.1.md) · Vorgänger: [docs/AENDERUNGEN_2.0.0.md](docs/AENDERUNGEN_2.0.0.md)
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
| Plattform | Windows 10 / 11, 64 Bit (Sandbox für Windows 11 ausgelegt) |
| Programmiersprache | Python 3.14 für Releases (3.11 – 3.14 baubar) |
| Bibliotheken | Oberfläche: PySide6 6.11.3 (Qt 6.11.3). PDF-Dienst: gehärtete PDF-Engine PyMuPDF 1.28.2 + MuPDF 1.28.7 (selbst gebaut, ohne PDF-JavaScript, FreeType 2.15.0, Korrektur PDFED-001), fontTools 4.68.0 |
| Architektur | Zwei Programme: Oberfläche `PDF-Editor.exe` (ohne PDF-Engine) und PDF-Dienst `PDF-Editor-Dienst.exe` (ohne Qt) in einer Windows-Sandbox (AppContainer, eingeschränktes Token, Job-Objekt, Mitigationen); Verbindung nur über eine geprüfte Pipe-Schnittstelle |
| Installer | Inno Setup 6 |
| Netzwerk | keines – das Programm arbeitet vollständig offline; der PDF-Dienst ist vom Betriebssystem vom Netzwerk getrennt (AppContainer) |

### Projektdateien

| Datei | Zweck |
|---|---|
| `pdf_editor.py` | Oberfläche: Fenster, Werkzeuge, Seitenverwaltung, Speichern, Drucken – **ohne PDF-Engine** (Importsperre). Versionsnummer oben (`APP_VERSION`) |
| `pdf_service.py` | Einstieg des PDF-Dienstes (eigene Programmdatei, ohne Qt) |
| `service.py` | PDF-Dienst: alle PDF-Operationen (65 Operationen, transaktional), Prüfungen beim Öffnen und der gespeicherten Datei |
| `engine.py` | PDF-Logik im Dienst: Grenzen, JavaScript aus, Signier-Sperre, Schwärzen und Prüfen, Bereinigen, Restsuche (blockweise), Anhänge |
| `sandbox.py` | Sandbox: Windows (AppContainer, Token, Job, Mitigationen, Prüfungen von innen und aussen), Linux-Entwicklungs-Sandbox |
| `client.py`, `ipc.py`, `protocol.py` | Schnittstelle Oberfläche ↔ Dienst: Rahmenformat, strenges JSON, Schemas jeder Operation, Grenzen, Zeitlimits |
| `geom.py`, `fonts.py`, `formats.py` | Geometrie ohne Engine (Oberfläche), Schriftenverzeichnis, Bildformat-Erkennung am Inhalt (Dienst) |
| `security.py` | Oberflächenseitige Sicherheit: Importsperre, Dateigrenzen, atomares Speichern, Netzwerksperre, verschlüsselte Unterschrift |
| `boxes.py`, `textengine.py`, `textblocks.py`, `formula.py` | Textfelder/Formeln/Bilder, Textsatz, Textblöcke, Formelsatz – nur im PDF-Dienst |
| `dialogs.py`, `theme.py` | Dialoge, helles/dunkles Design |
| `build.bat`, `build.py` | Engine, Programm und Setup bauen und prüfen |
| `tools/build_pymupdf.py`, `engine-build.lock.json`, `patches/` | Reproduzierbarer Bau der gehärteten PDF-Engine, Ergebnis-Lock (Commits, SHA-256), lokale Korrektur PDFED-001 |
| `installer/setup.iss` | Installer-Definition: Installation, Rechte für den Dienst, Update, Deinstallation |
| `requirements*.txt` | Python-Pakete (Programm, Build, pip, Engine-Werkzeuge) mit festen Versionen und SHA-256-Hashes |
| `cve_check.py`, `cve_review.json` | CVE-Prüfung beim Bauen (alle nativen Bestandteile, PyPI, OSV) und die geprüfte Liste (4.6) |
| `tests/` | Automatische Tests (`run_all.py` startet alle) |
| `docs/AENDERUNGEN_2.0.0.md` | Bericht zur Sicherheitsüberarbeitung 2.0.0 (Architektur, Sandbox, IPC, CVEs, SBOM, Tests, Risiken) |
| `docs/SECURITY_AUDIT_2.0.1.md`, `docs/SECURITY_FIXES_2.0.1.md` | Sicherheitsprüfung 2.0.1 (Befunde, Status, Tests, offene Punkte) und Beschreibung der Korrekturen |
| `limits.py`, `pdfstreams.py`, `dllguard.py`, `clipimg.py`, `secstate.py` | ab 2.0.1: zentrale Grenzen, begrenztes Entpacken, DLL-Positivliste, Zwischenablage ohne Dekodierung, Sicherheitszustände |
| `docs/AUFRUFSTELLEN_2.0.0.md`, `docs/nachweise/` | Migrierte Engine-Aufrufstellen; Testprotokolle, CVE-Bericht, SBOM und Dateiliste des Linux-Testbuilds |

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

Inhalt des Programmordners: `PDF-Editor.exe` (Oberfläche), Ordner `_internal\` (Bibliotheken der Oberfläche), Ordner `PDF-Editor-Dienst\` (PDF-Dienst mit eigener `_internal\`), `DATEIEN-SHA256.txt` (Prüfliste aller Programmdateien), `unins000.exe` und `unins000.dat` (Deinstallation). Das Setup gibt «ALLE ANWENDUNGSPAKETE» (`S-1-15-2-1`) Lese-/Ausführrecht auf den Programmordner, damit der Dienst im AppContainer starten kann (unter «Programme» ist das ohnehin Windows-Standard).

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
| `%APPDATA%\Timo\PDF Editor\check_*.png` | Häkchen-Grafiken für Kontrollkästchen der Oberfläche |
| `%LOCALAPPDATA%\Packages\timo.pdfeditor.pdfservice\` | Von Windows angelegtes AppContainer-Profil des PDF-Dienstes (leer; der Dienst schreibt keine Dateien). Wird bei der Deinstallation entfernt (`PDF-Editor.exe --remove-sandbox-profile`) |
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
  "$env:APPDATA\Timo\PDF Editor",
  "$env:LOCALAPPDATA\Packages\timo.pdfeditor.pdfservice"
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
- **Isolierter PDF-Dienst:** Fremde PDF-Daten verarbeitet ausschliesslich der PDF-Dienst in der Sandbox (3.3). Die Oberfläche enthält keine PDF-Engine (Importsperre und getrennte Programmdateien) und erhält nur geprüfte Ergebnisse (Seitengeometrie, Texte, Rechtecke, Bildpunkte, PDF-Bytes zum Speichern).
- **Vollständig offline:** keine Netzwerkverbindungen, keine Telemetrie, kein Tracking, keine Lizenzabfrage, keine automatischen Updates oder Uploads, keine Konten. Netzwerkzugriffe sind im Programm zusätzlich gesperrt (Anwendungsschutz, siehe 3.8 – **keine** Garantie des Betriebssystems). Qt-Netzwerkmodul, TLS-Plugins und Python-HTTP/SSL-Module sind nicht im Programm enthalten.
- **Nichts wird ausgeführt:** JavaScript und PDF-Aktionen in PDFs werden nie ausgeführt, Links nie geöffnet, Anhänge und Programme nie gestartet.
- **Keine Hintergrundprozesse:** keine Dienste, keine Autostart-Einträge, keine geplanten Aufgaben, keine Logdateien. Zugriffe nur auf die Dateien, die du öffnest/speicherst, die Einstellungen (`HKCU\Software\Timo\PDF Editor`), den Ordner `%APPDATA%\Timo\PDF Editor` und die installierten Schriften (nur lesen).
- **Keine persönlichen Daten in PDFs:** Anmerkungen enthalten keinen Windows-Benutzernamen. Stempel enthalten den Namen nur, wenn «Mit Windows-Benutzername» angehakt ist.
- **Keine Adminrechte im Betrieb:** Adminrechte braucht nur die Installation «für alle Benutzer».

### 3.2 Grenzen (Schutz vor überlangen oder manipulierten Dateien)

| Grenze | Wert | Wirkung |
|---|---|---|
| Dateigrösse PDF | Standard 200 MB, höchstens 512 MB | über 512 MB: Ablehnung, **bevor** gelesen wird; 200–512 MB: Warnung und ausdrückliche Bestätigung («erweiterte Grenzen») |
| Seiten | Standard 3'000, höchstens 10'000 | wie oben (Bestätigung bzw. Ablehnung) |
| PDF-Objekte | Standard 1'000'000, höchstens 5'000'000 | wie oben |
| Eingebettete Dateien | 1'000 Stück / 512 MB (angegebene **und** tatsächliche Rohgrösse, alle Fundorte) | darüber: Ablehnung |
| Anmerkungen pro Seite / im Dokument | 2'000 / 50'000 | darüber: Ablehnung (lineare Zählung; die Engine-Funktion `annots()` braucht quadratische Zeit) |
| Formularfelder / Wertlänge | 10'000 / 1 Mio. Zeichen | darüber: Ablehnung |
| Lesezeichen | 100'000 | darüber: Ablehnung |
| Pixel pro gerenderter Seite | 40 Mio. | riesige Seiten werden mit reduzierter Auflösung angezeigt/exportiert/gedruckt |
| Bilddatei zum Einfügen | 100 MB / 100 Megapixel; nur PNG, JPEG, BMP, GIF, TIFF (am **Inhalt** erkannt, nicht an der Endung) | Bild-«Bomben» und andere Bildformate (SVG, TGA, WebP, ICO, XPM …) werden vor dem Laden abgewiesen |
| Rückgängig-Speicher | 768 MB | bei sehr grossen PDFs automatisch weniger Rückgängig-Schritte |
| Textfeld-Daten | 200 KB, 50'000 Zeichen, 5'000 Teile | ungültige Daten werden ignoriert |
| Formeln | 2'000 Zeichen, 24 Ebenen | Fehlermeldung |
| **PDF-Dienst: Zeit** | je Operation fest (`protocol.py`, z. B. Öffnen 300 s, Darstellen 30 s, Speichern 600 s, Prüfung der gespeicherten Datei 900 s) | danach wird der Dienst beendet, Meldung, Dokument unverändert |
| **PDF-Dienst: Arbeitsspeicher** | 4 GB (Windows-Job-Objekt; Linux-Entwicklung: 6 GB Adressraum) | darüber: Dienst beendet, Meldung |
| PDF-Dienst: Prozesse | höchstens 1 (Job), Prozessstart zusätzlich per Mitigation verboten | – |
| Schnittstelle | JSON höchstens 16 MB je Nachricht, Binärteil je Operation begrenzt (z. B. PDF 512 MB, Dokumentstand 1 GB) | Verbindung wird verworfen |
| Prüfung beim Öffnen: Darstellung jeder Seite | 500'000 Pixel | Probedarstellung verkleinert |
| Anhänge durchsuchen | 50 MB je Anhang (beim Entpacken gezählt – Abbruch, bevor mehr im Speicher liegt), 200 MB zusammen, 20 eingebettete PDFs, Tiefe 3, 2'000 Anhänge, 5'000 ZIP-Einträge | darüber: «nicht geprüft» mit Dateiname und Grund |
| Datenströme durchsuchen (Schwärzungsprüfung) | 20 MB je Strom, 300 MB zusammen, höchstens 8 Filter hintereinander | darüber: «nicht durchsuchbar» mit Grund und Objektnummern |
| Inhalts-/Formular-Datenströme lesen und bearbeiten | 64 MB je Strom (entpackt) | darüber: Fehlermeldung, nichts geändert |
| Bildabgleich der Endprüfung | 100 Megapixel je Bild, 2 Mrd. Pixel zusammen | darüber: «nicht geprüft» |

Ab 2.0.1 stehen **alle** Werte zentral in `limits.py` (eine Quelle für Oberfläche, Dienst und Schnittstelle; `limits.consistency_problems()` prüft im Selbsttest, dass sie sich nicht widersprechen). Die Oberfläche prüft vor dem Einlesen nur die Dateigrösse; alle anderen Grenzen prüft der PDF-Dienst (3.3). **Erweiterte Grenzen** gelten nur für die eine Datei, nach Warnung und Bestätigung (Vorgabe «Nein»); die harten Höchstgrenzen, die Speichergrenze des Dienstes, die Sandbox und alle Prüfungen bleiben unverändert. Die Zustandsanzeige meldet dann «Erhöhte Ressourcenbelastung».

**Entpacken (ab 2.0.1):** Datenströme und Anhänge entpackt der Dienst mit einer eigenen, begrenzten Decoderkette (`pdfstreams.py`: FlateDecode mit Prüfung auf Ende, Restdaten und abgeschnittene Daten, LZW, ASCIIHex, ASCII85, RunLength, Prädiktoren TIFF 2/PNG 10–15, auch hintereinander). Andere Filter (z. B. Bildkomprimierungen) gelten als «nicht prüfbar» – nie stillschweigend als geprüft.

### 3.3 PDF-Dienst und Sandbox
**Aufteilung:** Die Oberfläche (`PDF-Editor.exe`) liest eine Datei nur als Bytes (Grössengrenze vor dem Lesen) und reicht sie an den **PDF-Dienst** (`PDF-Editor-Dienst\PDF-Editor-Dienst.exe`) weiter. Öffnen, Entsperren, Prüfen, Darstellen, Text lesen, Bearbeiten, Schwärzen, Bereinigen, Bilder dekodieren (PNG/JPEG/BMP/GIF/TIFF, am Inhalt erkannt), Anhänge durchsuchen, Exportieren und die Prüfung der gespeicherten Datei geschehen **nur im Dienst**. Die Oberfläche kann die PDF-Engine nicht laden (Importsperre; im fertigen Programm ist sie gar nicht enthalten), der Dienst enthält kein Qt.

**Sandbox (Windows 11):** Der Dienst wird angehalten erzeugt (ab 2.0.1 `CreateProcessW` mit AppContainer-Attribut, `CREATE_SUSPENDED` – braucht kein Privileg, funktioniert auch für Standardbenutzer) mit
- **Privilegien:** am angehaltenen Prozess werden alle Privilegien ausser SeChangeNotify endgültig entfernt (`SE_PRIVILEGE_REMOVED`); geprüft wird gegen eine Positivliste (nur SeChangeNotify erlaubt),
- **AppContainer** «Timo.PDFEditor.PdfService» **ohne Fähigkeiten** (Integritätsstufe niedrig): kein Netzwerk (auch nicht localhost), kein Zugriff auf Benutzerdateien, kein Schreiben ausserhalb des eigenen Profils,
- **Job-Objekt:** höchstens 1 Prozess, 4 GB, Ende beim Schliessen, Absturz ohne Dialog, UI-Einschränkungen (Zwischenablage, Desktop, Systemeinstellungen, globale Atome, fremde Fenster), ab 2.0.2 **harte CPU-Obergrenze 50 %** der gesamten Rechenleistung (zusätzlich zur Zeitgrenze je Anfrage),
- **LPAC** (ab 2.0.2 eingebaut, **standardmässig aus**): `sandbox.LPAC_ENABLED = True` + neu bauen schaltet den Dienst auf «Less Privileged AppContainer» (ohne «ALLE ANWENDUNGSPAKETE»); build.py und Setup geben dann den Programmordner zusätzlich für S-1-15-2-2 frei. Erst nach dem Windows-11-Test einschalten (SECURITY_TESTPLAN_WINDOWS.md, W-LPAC).
- **Mitigationen:** keine Kindprozesse, kein dynamischer Code, DLLs nur lokal/nicht mit niedriger Integrität/System32 bevorzugt, keine Nicht-System-Schriften über GDI, keine Erweiterungspunkte, strikte Handles, ASLR, Heap-Abbruch, Modul-Manipulationsschutz, Spectre-Schutz,
- nur den zwei **Pipe-Enden** als vererbte Handles.

Vor dem Fortsetzen prüft die Oberfläche **von aussen** (Token, Integritätsstufe, Fähigkeiten, Privilegien, Job, Grenzen, DEP und weitere Mitigationen); der Dienst prüft **von innen** dieselben Werte und macht praktische Proben (Netzwerk verweigert, Testdatei im Benutzerordner nicht lesbar und nicht schreibbar, Programmordner nicht schreibbar, Profil nicht auflistbar, Prozessstart verweigert, kein Qt geladen). Es gibt im Programm **keine** Startvariante mit weniger Schutz (auch nicht für die Diagnose).

**DLL-Positivliste (ab 2.0.1, `dllguard.py`):** Oberfläche und Dienst setzen als ersten Schritt die sichere DLL-Suchreihenfolge (`SetDefaultDllDirectories`: Programmordner, System32 – nicht `PATH`, nicht der aktuelle Ordner). Beim Bauen entsteht je Anwendung `dll-positivliste.json` (relativer Pfad + SHA-256 jeder DLL/PYD). Geprüft werden alle geladenen Bibliotheken: Programmdateien müssen in der Liste stehen und unverändert sein; Systemdateien müssen aus System32/WinSxS stammen und TrustedInstaller/SYSTEM/Administratoren gehören; der Pfad wird über den geöffneten Dateihandle aufgelöst (Verknüpfungen zählen nicht). Alles andere (Benutzer-, Download-, Temp-, Netzwerkordner) ist ein Verstoss: Die Oberfläche startet nicht, der Dienst meldet die Prüfung als nicht bestanden (keine Verarbeitung). Der Dienst prüft nach dem Laden der Engine und **vor jeder Anfrage** erneut und beendet sich bei einem Verstoss. **Ausnahme für Sicherheitsprodukte:** Lädt z. B. ein Virenschutz eine eigene DLL in die Prozesse, kann ein Administrator genau diese Datei in `dll-ausnahmen.json` im Programmordner zulassen: `{"files": {"C:\\Program Files\\Hersteller\\x.dll": "<SHA-256>"}}` – nur exakter Pfad mit exaktem Inhalt, keine Ordner, keine Platzhalter.

**Zustandsanzeige (ab 2.0.1):** Rechts in der Statusleiste steht ständig der Sicherheitszustand des Dokuments: «Geprüft», «Nicht vollständig überprüft», «Aktive Inhalte erkannt (nicht ausgeführt)», «Eingebettete Dateien enthalten», «Erhöhte Ressourcenbelastung», «PDF-Dienst beendet», «Schwärzung verifiziert», «Schwärzung nicht verifizierbar», «Schwärzung mit bekannten Resten gespeichert», «Bereinigung nicht bestätigt». Grün erscheint nur, wenn **alle** zugehörigen Prüfungen vollständig liefen. **Schlägt ein Schritt oder eine Prüfung fehl, wird nichts geöffnet** – es gibt keinen Rückfall auf eine Verarbeitung ohne Sandbox. Unter Linux (nur Entwicklung/Tests) gibt es eine Entwicklungs-Sandbox (Namensräume, Landlock, no_new_privs, Ressourcengrenzen); sie ist **kein** Nachweis für Windows.

**Ablauf beim Öffnen** (im Dienst): Grenzen prüfen → bei Passwortschutz entsperren → JavaScript abschalten und die Abschaltung prüfen → Anmerkungen, Formularfelder, Anhänge, Lesezeichen, Seiten (verkleinerte Probedarstellung jeder Seite, Text der ersten 20 Seiten) → aktive Inhalte erkennen → **vollständig neu schreiben** und die neue Fassung öffnen. Die Oberfläche erhält davon nur die Seitengeometrie und den Dokumentstand als Wiederherstellungspunkt.

**Absturz, Hänger, ungültige Antwort:** Der Dienst wird beendet, die Oberfläche bleibt bedienbar und meldet es verständlich; beim nächsten Bedarf startet ein neuer Dienst und lädt den letzten bestätigten Stand. Antwortet ein (kompromittierter) Dienst nicht schemagerecht, wird er ebenfalls beendet – die Oberfläche führt aus seinen Antworten nie etwas aus (keine Pfade, Befehle oder Objekte, nur geprüfte Zahlen, Texte und Bildpunkte).

**Aktive Inhalte** (JavaScript, automatische Aktionen, Programmstart-Links, Formular-Übermittlung, Anhänge, Multimedia, ab 2.0.2 auch XFA-Formulare und **unbekannte Aktionsarten**) werden beim Öffnen erkannt und als **Sicherheitshinweis** gemeldet – ausgeführt wird davon nichts; die Engine enthält gar kein PDF-JavaScript mehr. Unbekannte Aktionsarten, XFA und unlesbare Objekte machen den Zustand «Nicht vollständig überprüft»; «Dokument bereinigen» entfernt sie.

**Geschützte Ansicht (ab 2.0.2, `protectedview.py`):** PDFs werden nur zum Lesen geöffnet (gelbe Leiste oben), wenn sie aus dem Internet stammen (Windows-Markierung «Zone.Identifier», Zone 3/4), auf einem Netzwerkpfad oder in einem Temp-/Anhang-Ordner liegen, aktive Inhalte enthalten oder «Ansicht → Alle PDFs in geschützter Ansicht öffnen» eingeschaltet ist. Lesen, Suchen, Text kopieren, Drucken und «Speichern unter» gehen; **jede ändernde Aktion ist gesperrt** (zentral: alle ändernden Dienst-Operationen), bis «Bearbeitung aktivieren» geklickt wird. Die Freigabe gilt nur für dieses Dokument. Die Sandbox bleibt immer aktiv – die geschützte Ansicht ist eine zusätzliche Stufe, kein Ersatz.

### 3.4 Speichern
1. Schreiben in eine Zwischendatei `.~pdfeditor-*.tmp` im Zielordner (immer vollständig neu, nie «inkrementell» – keine alten Fassungen in der Datei). **Ab 2.0.2** wird sie unter Windows **ohne Schreib- und Löschfreigabe** geöffnet: Kein anderes Programm kann sie bis zum Ersetzen verändern, umbenennen oder austauschen; Rücklesen, Prüfen und Ersetzen geschehen über **denselben Handle** (Umbenennen per `SetFileInformationByHandle`). Unter Linux/macOS liegt sie in einem eigenen Unterordner mit Rechten 0700,
2. auf die Festplatte zwingen (fsync),
3. **Zwischendatei zurücklesen und in einem frischen PDF-Dienst prüfen**, der das bearbeitete Dokument nie gesehen hat (lesbar, Passwort korrekt, Seitenzahl stimmt, SHA-256 der gelesenen Bytes = geschriebene Bytes; bei geschwärzten Dokumenten zusätzlich die vollständige Schwärzungsprüfung der gespeicherten Datei),
4. erst dann das Original **atomar** ersetzen (vorher erneuter Abgleich über den Handle; danach Nachweis, dass genau die geprüfte Datei am Ziel liegt).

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

**So bestimmt «Text schwärzen» die Flächen** (`engine.page_chars`, `engine.text_redaction_rects`, im PDF-Dienst):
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
   - **im Inhalt von Anhängen** – entpackt und durchsucht **im PDF-Dienst**: Text-Dateien, Office-Dateien (XML-Teile) und eingebettete PDFs (Seitentext, Metadaten, XMP, Kommentare, Formularwerte, Lesezeichen, auch verschachtelt). Passwortgeschützte, beschädigte, zu grosse und binäre Anhänge werden als «nicht geprüft» gemeldet;
   - in **allen weiteren PDF-Objekten und entpackten Datenströmen** (auch Hex-Zeichenketten, UTF-8/Latin-1/UTF-16): «Alle Treffer»-Begriffe überall; Wörter aus Flächen überall dort, wo kein sichtbarer Text steht (nicht in Seiteninhalten, Formular-Objekten, Schriften, Bildern, PDF-Namen – dort wäre dasselbe Wort an anderer Stelle legitim). Datenströme mit anderen Filtern als FlateDecode oder über den Grenzen werden als «nicht durchsuchbar» gemeldet.
2. Angebot, gefundene Reste zu entfernen (auch in weiteren Objekten: dort wird der Begriff durch `XXXXX` ersetzt), und Angebot «Dokument bereinigen» (3.6).
3. **Zwei getrennte Rückfragen** (Vorgabe jeweils **Nein**): eine für gefundene Reste, eine für nicht prüfbare Inhalte. Ohne ausdrückliches Ja wird nicht gespeichert (**fail-closed**). Beide Ausnahmen werden getrennt gemerkt.
4. Die Datei wird **vollständig neu geschrieben** (nie inkrementell, nicht mehr benutzte Objekte entfernt, Datenströme bereinigt).
5. **Prüfung der gespeicherten Zwischendatei**, bevor sie die Zieldatei ersetzt:
   - genau **eine Revision** (keine früheren Fassungen) und **keine nicht referenzierten Objekte**;
   - Suchbegriffe weder in den Rohdaten noch in irgendeinem entpackten Datenstrom (auch UTF-16); die Rohdaten werden **blockweise** (4 MB) mit Überlappung durchsucht, Treffer genau auf einer Blockgrenze werden gefunden und nur einmal gezählt;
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
- **Zwischenablage** wird nur bei `Strg+V` bzw. «Bild aus Zwischenablage einfügen» gelesen. Ab 2.0.2 kopiert `Strg+C` ein ausgewähltes Textfeld bzw. eine Formel: Im Programm werden nur die geprüften Felddaten gemerkt, in die Windows-Zwischenablage kommt nur der reine Text. `Strg+V` fügt das Feld wieder über den PDF-Dienst ein, solange die Zwischenablage noch diesen Text enthält – sonst gilt der neuere Inhalt (z. B. ein Bild).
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
  Prüfen: `Get-NetFirewallRule -DisplayName "PDF Editor*"` · Entfernen: `Remove-NetFirewallRule -DisplayName "PDF Editor – kein Netzwerk"`.
- **PDF-Dienst:** Als AppContainer ohne Netzwerkfähigkeit ist er **vom Betriebssystem** vom Netzwerk getrennt (Windows-Filterplattform); der Dienst prüft das bei jedem Start mit einem Verbindungsversuch (muss scheitern).
- **Netzwerk gibt es nur beim Bauen** (Abschnitt 4): pip lädt die festgelegten Pakete von pypi.org; optional winget (Inno Setup, nur nach Zustimmung); optional der Zeitstempeldienst beim Signieren.

### 3.9 Abhängigkeiten und bekannte Sicherheitslücken (Stand 07.12.2026)

> **Ab 2.0.1:** In der PDF-Engine ist **HarfBuzz 13.1.1** eingebaut (statt 13.0.1; AIKIDO-2026-10356/-10381 behoben, Korrekturen beim Bau nachgewiesen, Erreichbarkeit gemessen), und die Leser für HTML/EPUB/FB2/MOBI/TXT/Markdown/Office sind nicht mehr übersetzt. Neu bewertet: CVE-2026-92413 (MuPDF, nicht im Stand), CVE-2026-118968 (Qt Multimedia, nicht im Programm), CVE-2026-105925 (nicht betroffen). Einzelheiten: `docs/SECURITY_AUDIT_2.0.1.md`, Abschnitt 8.

| Bestandteil | Version | Bewertung |
|---|---|---|
| PDF-Engine (nur im Dienst) | PyMuPDF 1.28.2 + **MuPDF 1.28.7**, selbst gebaut (`tools/build_pymupdf.py`, `engine-build.lock.json`) | **CVE-2026-112036 behoben** (Backport 4d1565c1d = Upstream 3984925b, im Build als Vorfahr und im Quelltext geprüft). Mit 1.28.7 auch **CVE-2026-111497** (Brotli-Decoder, Schreiben ausserhalb des Puffers, über BrotliDecode in PDFs erreichbar – in 1.9.4 enthalten!) behoben. FreeType auf **2.15.0** angehoben (CVE-2026-95512, CVE-2026-50811). jbig2dec mit Korrektur für CVE-2026-38076 (Commit geprüft). Ohne PDF-JavaScript (MuJS nicht eingebaut), ohne Barcodes/Texterkennung. Lokale Korrektur **PDFED-001** (MuPDF 1.28.5–1.28.7 verschob beim Schwärzen nachfolgenden Text). Offene, nicht erreichbare Befunde mit begründeter Ausnahme: HarfBuzz (WebAssembly-Shaper nicht übersetzt; AIKIDO-2026-10356 nur mit präparierter Schrift, HarfBuzz sieht nur eingebaute Schriften), OpenJPEG-Encoder, zlib gz*-Funktionen (nicht übersetzt) – Details `cve_review.json` und Bericht 2.0.0 |
| PySide6-Essentials / shiboken6 (Qt, nur Oberfläche) | **6.11.3** | Wie 1.9.4 (Begründung `docs/AENDERUNGEN_1.9.4.md`). Neu: Qt SVG und **alle** Bildformat-Plugins entfernt – die Oberfläche dekodiert keine fremden Bilder mehr. Offen in 6.11.3: CVE-2026-15037 (Qt XML) und CVE-2026-116337 (Qt Network) – Module nicht im Programm. PySide6 6.12.1 ist auf PyPI weiterhin nicht verfügbar (geprüft 01.12.2026). |
| Fremdbibliotheken in Qt 6.11.3 | libpng 1.6.59, FreeType 2.15.0, HarfBuzz 14.6.0, PCRE2 10.49, zlib 1.3.2, md4c 0.6.0, double-conversion 3.4.0, TinyCBOR 7.0 | Aktuelle Stände (libpng CVE-2026-46675, PCRE2 CVE-2026-103111 behoben); HarfBuzz-WebAssembly-Shaper nicht übersetzt; gz*-Funktionen von zlib von Qt nicht genutzt |
| fonttools (nur Dienst) | 4.68.0 | Keine bekannte Lücke (pypi.org/OSV) |
| Python-Laufzeit | Release: **3.14 ≥ 3.14.10** | 3.11/3.12 erhalten keine Windows-Installationsprogramme mehr; 3.13 für 2.0.0 nicht geprüft → CVE-Prüfung meldet «nicht geprüft» |
| Build-Werkzeuge | pip 26.3, PyInstaller 6.22.3, hooks-contrib 2026.10, altgraph 0.17.5, packaging 26.4, pefile 2024.8.26, pywin32-ctypes 0.2.3, setuptools 84.2.1; Engine: swig 4.4.1, pipcl 13, libclang 18.1.1 | Keine bekannte Lücke (pypi.org/OSV, 01.12.2026) |
| Inno Setup | 6 | Nur beim Bauen; nicht automatisch geprüft |

Alle Pakete mit fester Version und SHA-256-Hash; die Engine wird nur als genau das geprüfte Wheel installiert (SHA-256 aus dem Lock). Welche Bestandteile und Dateien tatsächlich im Programm stecken, zeigen SBOM und Dateiliste (4.1). Bei jedem Build läuft die CVE-Prüfung (4.6).

### 3.10 Was ist umgesetzt, was getestet, was braucht zusätzliche Massnahmen?

| Massnahme | Umgesetzt | Durch Tests bestätigt | Offen / zusätzlich nötig |
|---|:-:|:-:|---|
| Oberfläche ohne PDF-Engine, alle PDF-Operationen im Dienst, keine Rückkehr in den Hauptprozess | ✅ | ✅ (statisch per AST, zur Laufzeit in eigenem Prozess, getrennte Programmdateien im Linux-Build) | – |
| Windows-Sandbox (AppContainer, Token, Job, Mitigationen, Prüfungen innen/aussen), fail-closed | ✅ | **UNGETESTET unter Windows** (fail-closed-Logik mit gefälschtem Dienst unter Linux getestet) | **Windows-11-Test zwingend** vor einem Release |
| Linux-Entwicklungs-Sandbox | ✅ | ✅ | nur Entwicklung |
| Geprüfte Schnittstelle (Rahmen, strenges JSON, Schemas, Grenzen, Nummern, Zeitlimits), kompromittierter Dienst | ✅ | ✅ (Fuzzing, 7 Arten ungültiger Antworten, Replay, Hänger) | – |
| Gehärtete Engine (MuPDF 1.28.7, kein JS), reproduzierbarer Bau, Lock | ✅ | ✅ (Linux-Build zweimal: Inhalt aller Dateien im Wheel identisch) | Windows-Build der Engine **UNGETESTET** |
| CVE-Prüfung aller nativen Bestandteile, Ausnahmeregeln, fail-closed | ✅ | ✅ (`deps_test.py`) | OSV-Abfrage hier ohne Netz → «unvollständig»; Liste alle 90 Tage pflegen |
| SBOM inkl. nativer Bestandteile, Dateiliste, unbekannte Dateien blockieren den Release | ✅ | ✅ (Linux-Testbuild) | Windows-SBOM entsteht erst beim Windows-Build |
| Schwärzung der gespeicherten Datei unabhängig geprüft (frischer Dienst) | ✅ | ✅ | – |
| Kein Netzwerk | ✅ | ✅ (Oberfläche: Sperre; Dienst: Linux-Netzwerk-Namensraum) | Windows-AppContainer **UNGETESTET**; Firewall-Regel für die Oberfläche empfohlen |
| Atomares Speichern, Änderungserkennung | ✅ | ✅ | – |
| Keine Autostart-Einträge, Dienste, Aufgaben | ✅ | ✅ (statisch) | Installer **UNGETESTET** |
| Signierte EXE/Setups | ✅ (Pflicht im Release-Modus) | – | Code-Signing-Zertifikat |

### 3.11 Bekannte Grenzen
- **Windows-Sandbox und Windows-Build sind in 2.0.0 nicht auf Windows 11 getestet** (siehe Bericht). Ohne bestandenen Windows-Test ist kein uneingeschränkt sicherer Release freigegeben.
- Die **Oberfläche** verarbeitet weiterhin Daten, die nicht aus PDFs stammen: Zwischenablage (Qt liest Bilder aus der Zwischenablage mit den eingebauten Lesern PNG/BMP/PPM/XBM/XPM), Schriften der Oberfläche, Dateinamen/Pfade, eigene Einstellungen.
- `WIN32K_SYSTEM_CALL_DISABLE` ist nicht gesetzt (das PyInstaller-Startprogramm braucht user32); Code von Nicht-Microsoft-DLLs ist nicht gesperrt (Python/MuPDF sind nicht von Microsoft signiert).
- Virenschutzprogramme können DLLs in den Dienst laden; die Prüfung meldet solche DLLs, blockiert aber nur DLLs aus Benutzer-/Temp-Ordnern.
- Die Korrektur **PDFED-001** ist lokal (noch nicht an Artifex gemeldet/übernommen).
- Es gibt keine vollständige Sicherheit und keine absolute Schwärzungsgarantie.
- Bis zum Speichern bzw. Schliessen hält der Rückgängig-Verlauf den Originalinhalt im Arbeitsspeicher der Oberfläche (als PDF-Bytes, die dort nie interpretiert werden).
- «Hinter den Text» legt ein Bild hinter **alles** auf der Seite – bei Seiten mit deckendem Hintergrund ist es dann nicht mehr sichtbar.
- Ausgeblendete Ebenen (optionale Inhalte) werden nicht gesondert angezeigt.

---

## 4. Bauen, Signieren, Testen

### 4.1 Setup bauen
Voraussetzungen: **Python 3.14** (≥ 3.14.10, `winget install -e --id Python.Python.3.14`), **git**, **Visual Studio 2022/2019** mit «Desktopentwicklung mit C++» (für die Engine). Im Projektordner **`build.bat` doppelklicken**:
1. Virtuelle Umgebung `.venv\` anlegen (einmalig); pip aus `requirements-pip.txt`, dann `requirements.txt` und `requirements-build.txt` – nur exakt diese Versionen, jede Datei per SHA-256 geprüft (`--require-hashes --only-binary=:all: --no-deps`).
2. **Gehärtete PDF-Engine** (`build.py --engine-status`): Fehlt ein passendes, geprüftes Wheel für diese Plattform, wird sie in einer eigenen Umgebung `.venv-engine\` gebaut (`tools/build_pymupdf.py`): PyMuPDF-Quellpaket (SHA-256), MuPDF per git (Tag-Commit geprüft, Korrektur-Commits als Vorfahren geprüft, Korrektur im Quelltext geprüft), nur benötigte Fremdbibliotheken mit festen Commits (FreeType 2.15.0 als geprüfte Abweichung, Korrekturen in jbig2dec/Brotli als Vorfahren geprüft), Härtung (kein JS, keine Barcodes), Korrektur PDFED-001, Werkzeuge mit Hash (`requirements-engine-build.txt`), Prüfung des Wheels (Version, JS aus, Schwärzung ohne Textverschiebung, eingebaute Bibliotheken per Symbol) und `engine-build.lock.json`. Danach `build.py --install-engine`: genau dieses Wheel installieren (SHA-256 geprüft, ohne Index).
3. **Engine-Prüfung**: installierte Engine-Bibliotheken byte-gleich mit dem Wheel aus dem Lock, MuPDF 1.28.7, JS nicht eingebaut, PDFED-001 wirksam; Release: kein `--reuse-wheel`.
4. **CVE-Prüfung** (4.6). Release: Abbruch bei offenen hohen/kritischen/unbekannten Lücken ohne gültige Ausnahme, ungültigen Ausnahmen, fehlenden Prüfvermerken oder unvollständiger Online-Prüfung.
5. **Zwei Programme** mit PyInstaller: Oberfläche `PDF-Editor.exe` (Engine ausgeschlossen) und PDF-Dienst `PDF-Editor-Dienst\PDF-Editor-Dienst.exe` (Qt ausgeschlossen). Danach **Prüfung des fertigen Programms**: keine Netzwerk-/TLS-/WebEngine-/SVG-/XML-Bestandteile, keine Schlüsseldateien, Qt-Plugins nur `qwindows` (keine Bildformat-Plugins), **keine Engine in der Oberfläche, kein Qt im Dienst**, Engine-Bibliotheken im Dienst byte-gleich mit dem geprüften Wheel und nur einmal vorhanden, Rechte für «ALLE ANWENDUNGSPAKETE» setzen, dann **Selbsttest** (`PDF-Editor.exe --selftest-security`): Netzwerksperre, keine Engine in der Oberfläche, nur eingebaute Qt-Bildleser, nur Qt Core/Gui/Widgets, **PDF-Dienst startet in der Sandbox** (Stufe `windows-appcontainer`, alle inneren und äusseren Prüfungen bestanden), MuPDF-Version laut Lock, JS nicht eingebaut, Signier-Funktionen gesperrt, PDFED-001 wirksam. Jede Abweichung bricht ab.
6. **Bibliotheken prüfen:** alle Qt-DLLs mit der Qt-Version der Build-Umgebung, PySide6-Dateien byte-gleich, keine fehlende Qt-Abhängigkeit (pefile), **jede native Datei einem Bestandteil zugeordnet** (Release: unbekannte Dateien = Abbruch).
7. SBOM, Dateiliste, Setup mit Inno Setup (fehlt es, wird die Installation über winget angeboten – nur mit Zustimmung), Prüfsumme.

Ergebnis in `output\`: `PDF-Editor-Setup-X.Y.Z.exe` (+ `.sha256`), `PDF-Editor-X.Y.Z-sbom.cdx.json` (CycloneDX 1.5: Python-Pakete mit Hash und Herkunft im Programm; **MuPDF mit Commit, Härtung, Korrekturen und jede eingebaute Fremdbibliothek** mit Version/Commit/Lizenz/eingebaut ja/nein/geprüften Korrekturen; Qt mit seinen Fremdbibliotheken; Python-Laufzeit; jede Programmdatei mit SHA-256, Dateiversion und Zuordnung; die CVE-Befunde als «vulnerabilities»), `PDF-Editor-X.Y.Z-dateien.txt` (alle ausgelieferten Dateien mit Grösse und SHA-256, auch im Programmordner als `DATEIEN-SHA256.txt`) und `cve-report.json`. Nur das Programm ohne Setup: `.venv\Scripts\python.exe build.py --no-installer` → `dist\PDF-Editor\`.

Beim Bauen entstehen: `.venv\`, `.venv-engine\`, `build-engine\` (Engine-Arbeitsordner), `engine-dist\`, `build\`, `dist\`, `output\` sowie die Caches `%LOCALAPPDATA%\pip\Cache\` und `%LOCALAPPDATA%\pyinstaller\` – alles ausser `engine-dist\` + `engine-build.lock.json` (sonst wird die Engine neu gebaut) gefahrlos löschbar.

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
.venv\Scripts\python.exe -I pdf_editor.py [datei.pdf]
```
Der PDF-Dienst startet dann als `python -I pdf_service.py --pdf-service` – unter Windows im AppContainer. Dafür braucht «ALLE ANWENDUNGSPAKETE» Lese-/Ausführrecht auf den Projektordner, die Python-Installation und `.venv` (einmalig, PowerShell):
```powershell
foreach ($d in (Get-Location).Path, (Split-Path (Get-Command python).Source), "$((Get-Location).Path)\.venv") {
    icacls $d /grant '*S-1-15-2-1:(OI)(CI)(RX)' /T /Q }
```
Ohne diese Rechte startet der Dienst nicht (Meldung «Sandbox nicht bestätigt») – gewollt, kein Rückfall. Entwicklung mit der PyPI-Standard-Engine (mit PDF-JavaScript) nur mit `set PDFEDITOR_ALLOW_JS_ENGINE=1` (nie im fertigen Programm).

### 4.4 Tests
```powershell
.venv\Scripts\python.exe tests\run_all.py
```
Erwartet: **«ERGEBNIS: alle Tests bestanden»**. **Stand 07.12.2026 (2.0.1): 645 Prüfungen bestanden, 0 fehlgeschlagen, 2 übersprungen** (Protokoll `docs/nachweise/2.0.1/tests-linux.log`; neu: `streams_test`, `dll_test`, `harfbuzz_test` – letzterer braucht `gdb` für die Messung, sonst schlägt er ausdrücklich fehl). Unter Windows 11 wurden auch die Tests für 2.0.1 **nicht** ausgeführt. Frühere Angabe: Stand 01.12.2026 (Linux, gehärtete Engine, Linux-Entwicklungs-Sandbox): **525 Prüfungen bestanden, 0 fehlgeschlagen, 2 optionale übersprungen** (Protokoll `docs/nachweise/tests-linux-2026-12-01.log`). **Unter Windows 11 wurden die Tests für 2.0.0 nicht ausgeführt.** Die Tests verwenden nur selbst erzeugte Testdateien in einem temporären Ordner, ohne Netzwerk.

| Datei | Prüfungen | Inhalt |
|---|--:|---|
| `architecture_test.py` | 28 | Trennung Oberfläche/Engine (AST, Laufzeit im eigenen Prozess, Importsperre, getrennte Programmdateien), keine unsichere Deserialisierung, Rahmenformat inkl. Fuzzing, strenges JSON, Schemas aller 65 Operationen, Replay, kompromittierter Dienst (7 Arten), Zeitlimit, blockweise Rohdatensuche über Blockgrenzen, unabhängige Prüfung beim Speichern |
| `security_test.py` | 40 | defekte/manipulierte PDFs (inkl. Fuzzing), Grenzen, Speicherfehler, externe Änderungen, Schwärzen, Datenschutz, Netzwerksperre |
| `hardening_test.py` | 65 | Netzwerk, Dienst (Absturz, Hänger, Grenzen), JavaScript und aktive Inhalte, Schwärzungs-Fehlerfälle, Bereinigung, Dateien/Windows, Installer-Regeln |
| `function_test.py` | 29 | alle Werkzeuge und Funktionen |
| `pages_test.py` | 21 | Seitenverwaltung |
| `boxes_test.py` | 38 | Textblöcke, Textfelder, Formeln, Hoch-/Tiefzahlen, Schnelleingabe |
| `objects_test.py` | 55 | Auswählen/Verschieben, Zwischenablage, Leuchtstift, Anordnen, Fenster-Fragen |
| `redaction_test.py` | 67 | Schwärzung mit gezielten Test-PDFs, Prüfung wie ein Angreifer |
| `review_test.py` | 38 | Regressionstests der Sicherheitsüberprüfungen 1.9.x und 2.0 (u. a. Sandbox fail-closed mit gefälschtem Dienst, PDFED-001) |
| `textredact_test.py` | 42 | «Text schwärzen» (zeichengenau) |
| `deps_test.py` | 56 | Abhängigkeiten, Engine = geprüftes Wheel, CVE-Prüfung (Ausnahmeregeln, Backports, Prüfvermerke, OSV, Exit-Codes), CVE-2026-112036, Qt-Module, grosse PDFs im Dienst |
| `qt_test.py` | 46 (+2 optional) | Qt-Versionen, CVE-2026-105924, Bundle-Regeln und Selbsttest-Auswertung, Bildformate im Dienst, Oberfläche, Dienst-Absturz/-Abbruch/unsinnige Antwort, Qt-Umgebungsvariablen |

### 4.5 Neue Version
1. In `pdf_editor.py` die Version erhöhen (`APP_VERSION = "X.Y.Z"`).
2. Tests laufen lassen (`tests\run_all.py`), CVE-Prüfung (`cve_check.py --release`), dann `build.bat`.
3. Das neue Setup ersetzt die installierte Version automatisch (gleicher Ordner, Einstellungen bleiben). Eine ältere Version über eine neuere zu installieren, wird abgefangen. Stille Installation: `/VERYSILENT /SUPPRESSMSGBOXES`.
4. **Nie ändern:** `MyAppGuid` in `installer/setup.iss` und `APP_MUTEX` in `pdf_editor.py` – sonst funktionieren Updates nicht mehr.

### 4.6 CVE-Prüfung (`cve_check.py`)
Läuft bei jedem Build vor dem Bauen und lässt sich auch einzeln starten: `.venv\Scripts\python.exe cve_check.py [--release] [--offline]`. Exit-Code 0 = vollständig und ohne offene Punkte, 1 = unvollständig oder offene Punkte, 2 = Release blockiert, 3 = nicht durchführbar. **Eine unvollständige Prüfung gilt nie als Erfolg.**

| Quelle | Was |
|---|---|
| `cve_review.json` | Geprüfte Liste bekannter Lücken **aller** nativen Bestandteile (MuPDF und jede eingebaute Fremdbibliothek, Qt und seine Fremdbibliotheken, Python) mit Versionsbereichen (mehrere Bereiche je Zweig), **Korrektur-Commits** (gelten nur, wenn der Build sie als Vorfahren nachgewiesen hat), Schweregrad, Erreichbarkeit, Quellen, Ausnahmen; dazu je Bestandteil ein **Prüfvermerk** (geprüfte Version/Commit, Datum, Quellen) |
| `engine-build.lock.json` | Tatsächlich gebaute Versionen und Commits der Engine-Bestandteile, nachgewiesene Korrekturen |
| pypi.org | Für jedes installierte Python-Paket der Build-Umgebung die bekannten Lücken laut PyPI/OSV |
| api.osv.dev | Abfrage **per Commit** für jeden eingebauten nativen Bestandteil; Treffer ohne Bewertung in `cve_review.json` blockieren |

| Fund / Zustand | Normaler Build | Release-Build |
|---|---|---|
| kritisch / hoch / unbekannt ohne gültige Ausnahme (auch wenn als nicht erreichbar eingeschätzt) | Warnung | **Abbruch** |
| Ausnahme ungültig (unvollständig, ohne `owner`, ohne technische Begründung `justification` + Nachweis `evidence`, abgelaufen, länger als 365 Tage, Prüfdatum in der Zukunft) | Warnung | **Abbruch** |
| Bestandteil ohne Prüfvermerk, mit anderer Version/anderem Commit, unbekannter Version oder Vermerk älter als 90 Tage | Warnung | **Abbruch** |
| Bibliothek nicht eingebaut (z. B. MuJS) | «nicht enthalten» | «nicht enthalten» |
| Online-Abfrage fehlgeschlagen oder `--offline` | Warnung, «unvollständig» | **Abbruch** |

Ergebnis: `output\cve-report.json` und Abschnitt «vulnerabilities» der SBOM. **Pflege:** bei jedem Abhängigkeits-Update und mindestens alle 90 Tage mit NVD, OSV, GHSA und den Herstellerhinweisen abgleichen und die Prüfvermerke erneuern.
