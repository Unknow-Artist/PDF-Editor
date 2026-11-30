# PDF Editor

Windows-Programm zum **Lesen, Bearbeiten, Kommentieren, Unterschreiben, Schwärzen und Verwalten** von PDFs – komplett **offline**, ohne Konto, ohne Telemetrie.

![Hauptfenster](docs/screenshots/hauptfenster.png)

| | |
|---|---|
| **Version** | 1.9.3 |
| **Plattform** | Windows 10 / 11, 64 Bit |
| **Oberfläche** | Deutsch, helles und dunkles Design |

---

## Inhalt

1. [Installation](#1-installation)
2. [Bedienung](#2-bedienung)
3. [Tastenkürzel](#3-tastenkürzel)
4. [Sicherheit & Datenschutz](#4-sicherheit--datenschutz)
5. [Update](#5-update)
6. [Deinstallieren](#6-deinstallieren)
7. [Häufige Probleme](#7-häufige-probleme)

---

## 1. Installation

### Mit Setup

1. `PDF-Editor-Setup-X.Y.Z.exe` doppelklicken.
2. **«Für alle Benutzer»** (Installation nach `C:\Program Files\PDF Editor`, braucht Adminrechte) oder **«Nur für mich»** (ohne Adminrechte) wählen.
3. Starten über **Startmenü → PDF Editor** oder Rechtsklick auf eine PDF → **Öffnen mit → PDF Editor**.

**Echtheit des Setups prüfen** (empfohlen, PowerShell im Download-Ordner):

```powershell
(Get-FileHash .\PDF-Editor-Setup-1.9.3.exe -Algorithm SHA256).Hash
Get-Content .\PDF-Editor-Setup-1.9.3.exe.sha256
```

Beide Werte müssen übereinstimmen. Ist das Setup signiert, zusätzlich: Rechtsklick → *Eigenschaften → Digitale Signaturen*.

### Setup selbst erstellen

Ist noch kein Setup vorhanden, lässt es sich aus diesem Ordner erstellen:

1. **Python 3.11 – 3.15** installieren: `winget install -e --id Python.Python.3.15` (nicht die Microsoft-Store-Version).
2. Den Ordner herunterladen (auf GitHub: **Code → Download ZIP**) und entpacken (Rechtsklick → *Alle extrahieren…*).
3. Im entpackten Ordner **`build.bat` doppelklicken**. Das Fenster zeigt den Fortschritt. Die benötigten Pakete werden geladen und per SHA-256 geprüft. Fehlt *Inno Setup*, fragt der Vorgang, ob es installiert werden soll.
4. Nach 2–4 Minuten öffnet sich der Ordner **`output\`** mit `PDF-Editor-Setup-1.9.3.exe`, der Prüfsumme `.sha256`, der Stückliste `-sbom.cdx.json` und dem Bericht der Sicherheitsprüfung der Bibliotheken `cve-report.json`. Dieses Setup wie oben ausführen.

---

## 2. Bedienung

### 2.1 PDF öffnen und speichern

| Aktion | So geht's |
|---|---|
| Öffnen | `Strg+O`, Datei ins Fenster ziehen, *Datei → Zuletzt geöffnet* oder «Öffnen mit» im Explorer |
| Mehrere PDFs | Ist schon ein PDF offen, fragt das Programm: **In diesem Fenster** oder **In neuem Fenster**. Direkt: `Strg+Shift+O` |
| Speichern | `Strg+S` (überschreibt sicher: erst Zwischendatei, prüfen, dann ersetzen) |
| Speichern unter | `Strg+Shift+S` |
| Verkleinert speichern | *Datei → Verkleinert speichern…* (Bilder komprimieren, Schriften reduzieren) |
| Passwortschutz | *Datei → Mit Passwort schützen…* (AES-256, Rechte für Drucken/Kopieren/Bearbeiten) |
| Neues leeres PDF | `Strg+N` (A4) |
| Ungespeicherte Änderungen | Vor dem Schliessen/Wechseln: **Speichern / Verwerfen / Abbrechen** |

### 2.2 Werkzeuge

Auswählbar in der Werkzeugleiste, im Menü *Werkzeuge* oder mit einer **einzelnen Taste**:

| Taste | Werkzeug | Bedienung |
|---|---|---|
| `V` | ✋ Lesen | Ziehen verschiebt die Seite. Formularfelder anklicken = ausfüllen, Notizen anklicken = öffnen |
| `A` | ⌶ Text auswählen | Über Text ziehen, `Strg+C` kopiert |
| `T` | ✎ Text bearbeiten | Vorhandenen Text anklicken → **ganzer Absatz als Block** (inkl. Hoch-/Tiefzahlen) ändern, Schrift/Grösse/Farbe anpassen oder löschen |
| `N` | T+ Text hinzufügen | Klicken → beliebiger, mehrzeiliger Text; fett, kursiv, hoch-/tiefgestellt |
| `X` | ▭ Textfeld | Rechteck aufziehen → Text mit Zeilenumbruch, Ausrichtung, Rahmen, Hintergrund; Schrift wird bei Bedarf verkleinert |
| `Z` | ∑ Formel | Klicken → Formel mit Brüchen, Wurzeln, Summen, Hoch-/Tiefzahlen, griechischen Buchstaben (Palette + Live-Vorschau) |
| `M` / `U` / `D` | 🖍 Markieren / Unterstreichen / Durchstreichen | Über Text ziehen (Farbe wählbar) |
| `H` | 🖍 Leuchtstift | Frei markieren – breit und durchscheinend, Text bleibt lesbar |
| `K` | 💬 Notiz | Klicken → Kommentar (Haftnotiz) |
| `P` | ✒ Freihand | Zeichnen (Farbe und Stärke wählbar) |
| `R` `O` `L` `W` | Rechteck, Ellipse, Linie, Pfeil | Aufziehen |
| `B` | 🖼 Bild | Bild wählen, dann klicken oder Rechteck aufziehen (oder `Strg+V` aus der Zwischenablage) |
| `S` | ✍ Unterschrift | Mit Maus/Stift/Touch unterschreiben oder Bild laden; auf Wunsch verschlüsselt gespeichert |
| `G` | 🔖 Stempel | GENEHMIGT, GEPRÜFT, ERLEDIGT, BEZAHLT, ABGELEHNT, VERTRAULICH, ENTWURF, KOPIE … oder eigener Text |
| `J` | ⬛ Text schwärzen | Über den Text ziehen → **genau die überstrichenen Buchstaben** werden zur Schwärzung markiert, auch nur ein Teil eines Wortes (siehe 2.6) |
| `Q` | ⬛ Bereich schwärzen | Bereich aufziehen → zur Schwärzung **markieren** (auch Bilder, Grafiken, Scans); mit «Jetzt endgültig schwärzen…» (`Strg+Shift+Q`) wird der Inhalt **dauerhaft entfernt** (siehe 2.6) |
| `F` | ☐ Formularfeld | Textfeld, mehrzeiliges Textfeld, Kontrollkästchen oder Dropdown erstellen |
| `E` | ⌫ Radierer | Markierung, Notiz, Zeichnung, Stempel, Bild oder Formularfeld anklicken → entfernt |

### 2.3 Textfelder, Formeln und Bilder bearbeiten

Gilt in den Werkzeugen *Lesen*, *Bearbeiten*, *Text*, *Textfeld*, *Formel* und *Bild*:

| Maus / Taste | Wirkung |
|---|---|
| Darüberfahren | Objekt leuchtet auf (sonst passiert nichts) |
| **Klick** | auswählen (grüner Rahmen mit Griffen) |
| **Doppelklick**, `Enter` oder Rechtsklick → *bearbeiten* | Inhalt bearbeiten |
| Ziehen (innen) | verschieben |
| Rand / Ecke ziehen | breiter/schmaler bzw. länger/kürzer (Text wird neu umbrochen, Formeln skaliert, Bilder an den Ecken mit gleichem Seitenverhältnis) |
| Pfeiltasten (`Shift` = 10 pt) | fein verschieben |
| `+` / `−` | Schrift bzw. Bild grösser/kleiner – das Textfeld wächst mit |
| `Entf` | ausgewähltes Objekt löschen |
| `Esc` | Auswahl aufheben |
| `Strg+Pos1` / `Strg+Ende` | ganz nach vorne / **hinter den Text** |
| `Strg+Bild↑` / `Strg+Bild↓` | eine Ebene nach vorne / hinten |

### 2.4 Hoch- und Tiefzahlen im Text

![Text-Dialog](docs/screenshots/text.png)

Direkt im Text tippen («Schnelleingabe», oben rechts im Dialog abschaltbar):

| Eingabe | Ergebnis |
|---|---|
| `x^y`, `x^12`, `e^-x` | hochgestellt bis zum nächsten Leerzeichen |
| `a_n`, `a_i2` | tiefgestellt bis zum nächsten Leerzeichen |
| `x^{a + b}`, `a_{n+1}` | bis zur schliessenden Klammer `}` (auch mit Leerzeichen) |
| `^^` bzw. `__` | das Zeichen `^` bzw. `_` selbst |

Alternativ Text markieren und Knopf **xʸ** / **xₙ** (`Strg+Shift+↑` / `Strg+Shift+↓`) drücken. **F** = fett (`Strg+B`), **K** = kursiv (`Strg+I`).

Alle Sprachen und Sonderzeichen sind möglich (€, ✓, Kyrillisch, Griechisch, Chinesisch/Japanisch/Koreanisch, Emoji …). Fehlt der gewählten Schrift ein Zeichen, wird automatisch eine passende Windows-Schrift verwendet.

### 2.5 Formeln

![Formel-Dialog](docs/screenshots/formel.png)

LaTeX-ähnliche Eingabe mit Symbolpalette und Vorschau:

| Eingabe | Bedeutung |
|---|---|
| `x^y`, `x^{n+1}`, `x^12` | Hochzahl |
| `a_n`, `a_{ij}` | Tiefzahl |
| `\frac{a}{b}` | Bruch |
| `\sqrt{x}`, `\sqrt[3]{x}` | Wurzel |
| `\sum_{i=1}^{k}`, `\int`, `\prod`, `\lim` | Summe, Integral, Produkt, Grenzwert |
| `\left( … \right)` | mitwachsende Klammern |
| `\alpha`, `\mu`, `\Omega` … | griechische Buchstaben |
| `\le`, `\ne`, `\approx`, `\in`, `\to` | Symbole |
| `\text{Wort}` | normaler Text |
| `\\` | neue Zeile |

Beispiel: `\mathrm{WCSS}=\sum_{i=1}^{k}\sum_{x\in C_i}\left(x-\mu_i\right)^2`

### 2.6 Schwärzen und Dokument bereinigen

Schwärzen **entfernt** den Inhalt aus der PDF – es wird nicht nur schwarz übermalt. Es geht in drei Schritten:

**1. Markieren (Vorschau).** Es gibt zwei Werkzeuge (Knopf ⬛ in der Werkzeugleiste, Pfeil daneben zum Umschalten):

| Werkzeug | Bedienung | Geeignet für |
|---|---|---|
| **Text schwärzen** (`J`) | Mit gedrückter Maustaste über den Text ziehen – auch über mehrere Zeilen. Markiert werden **genau die Buchstaben** vom ersten bis zum letzten überstrichenen Zeichen – auch nur ein Teil eines Wortes (z. B. «nummer» in «Kontonummer») oder ein einzelnes Zeichen. | Wörter, Teile von Wörtern, Namen, Nummern, Textstellen |
| **Bereich schwärzen** (`Q`) | Rechteck aufziehen. Alles im Rechteck wird markiert. | Bilder, Unterschriften, Grafiken, Scans, ganze Abschnitte |

Oder suchen (`Strg+F`) und *Bearbeiten → Alle Suchtreffer schwärzen…*. Markierte Bereiche erscheinen dunkel schraffiert mit rotem Rahmen, und oben erscheint eine rote Leiste: **«noch NICHT geschwärzt»**. Der Inhalt ist in diesem Moment noch vollständig vorhanden. Eine Markierung entfernst du mit `Strg+Z`, dem Radierer oder per Rechtsklick.

> «Text schwärzen» prüft vor dem Markieren, dass genau die ausgewählten Buchstaben entfernt würden – keine Nachbarzeichen und nichts aus der Zeile darüber oder darunter. Geht das nicht (z. B. sehr enger Zeilenabstand oder überlappende Zeichen), wird nichts markiert und ein Hinweis empfiehlt «Bereich schwärzen». Text in Bildern und Scans erkennt «Text schwärzen» nicht – dafür «Bereich schwärzen» verwenden.

![Markierte Bereiche vor dem Anwenden](docs/screenshots/schwaerzen.png)

**2. Anwenden.** In der roten Leiste **«Jetzt endgültig schwärzen…»** klicken (oder `Strg+Shift+Q`) und bestätigen. Entfernt werden in den Bereichen:
- Text, auch unsichtbarer Text und die Texterkennungs-Schicht von Scans
- Bildpixel
- Grafiken
- Kommentare, Formularfelder und Links
- Alternativtexte und versteckte Daten der Seite

Jede Seite wird danach geprüft. Eine Meldung zeigt, was entfernt wurde; schlägt die Prüfung fehl, wird nichts geschwärzt und eine Warnung erscheint.

**3. Speichern.** Das Programm schlägt eine **neue Datei** `…_geschwaerzt.pdf` vor – das Original bleibt unverändert, ausser du wählst ausdrücklich «Original überschreiben». Vor dem Speichern wird das ganze Dokument geprüft (jeder geschwärzte Bereich, Metadaten, Lesezeichen, Kommentare, Anhänge und alle weiteren Daten in der PDF), und du kannst gefundene Reste entfernen und das Dokument bereinigen. Konnte etwas **nicht geprüft** werden (z. B. ein Bild- oder passwortgeschützter Anhang), fragt das Programm extra nach – mit «Nein» (Vorgabe) wird nicht gespeichert. Die Datei wird vollständig neu geschrieben, ohne frühere Fassungen, und vor dem Ersetzen nochmals geprüft. Danach erscheint ein **Schwärzungsbericht** – er zeigt getrennt, was bewusst mit Resten gespeichert wurde und was nicht geprüft werden konnte; der Rückgängig-Verlauf wird gelöscht, weil er den ungeschwärzten Inhalt enthielt.

> Speichern mit noch offenen Markierungen fragt nach – nicht angewendete Markierungen sind **keine** Schwärzung.

![Dokument bereinigen](docs/screenshots/bereinigen.png)

**Datei → Dokument bereinigen…** entfernt wählbar: Metadaten, JavaScript und automatische Aktionen, eingebettete Dateien/Anhänge, Vorschaubilder, Links und unsichtbaren Text. Empfohlen vor jeder Weitergabe vertraulicher PDFs.

> **Grenzen:** Text, der nur als Bild vorliegt (Scans), wird in geschwärzten Bereichen entfernt, aber von «Alle Suchtreffer» nicht gefunden (keine Texterkennung). Grafiken wie Unterschriften oder Diagrammlinien, die über einen geschwärzten Bereich hinausragen, werden ganz entfernt. Anhänge in Binärformaten und passwortgeschützte Anhänge lassen sich nicht durchsuchen – Anhänge vor der Weitergabe mit «Dokument bereinigen» entfernen. Eine vollständige Garantie gibt es nicht. Bei sehr vertraulichen Dokumenten das Ergebnis zusätzlich in einem anderen PDF-Programm kontrollieren.

### 2.7 Seiten verwalten

- Miniaturen im Reiter **Seiten** per **Drag & Drop** umsortieren (Mehrfachauswahl mit `Strg` / `Shift`).
- PDFs aus dem Explorer direkt an eine Position in der Seitenleiste ziehen.
- Leere Seite, PDF einfügen/anhängen, Bilder als Seiten, drehen, duplizieren, Seiten als neue PDF speichern: Menü **Seiten** oder Rechtsklick auf eine Miniatur.
- **Seiten löschen nur per Rechtsklick auf die Seite** im Reiter *Seiten* (Schutz vor Versehen).

### 2.8 Weitere Funktionen

- Wasserzeichen; Seitenzahlen, Kopf- und Fusszeile (*Einfügen*)
- Lesezeichen (`Strg+B`, Reiter *Lesezeichen*), Kommentarliste (Reiter *Kommentare*)
- Suchen (`Strg+F`, `F3` / `Shift+F3`), alle Treffer markieren
- Drucken (`Strg+P`), Seiten als PNG exportieren
- Design: *Ansicht → Design* (Wie Windows / Hell / Dunkel), Nachtmodus für die Seiten
- Rückgängig / Wiederholen für alles (`Strg+Z` / `Strg+Y`)

---

## 3. Tastenkürzel

Die vollständige, durchsuchbare Liste öffnet sich im Programm unter **Hilfe → Tastenkürzel…**. Die wichtigsten:

| Taste | Funktion |
|---|---|
| `Strg+O` / `Strg+Shift+O` | Öffnen / in neuem Fenster öffnen |
| `Strg+S` / `Strg+Shift+S` | Speichern / Speichern unter |
| `Strg+Z` / `Strg+Y` | Rückgängig / Wiederholen |
| `Strg+C` / `Strg+V` | Text kopieren / Bild einfügen |
| `Strg+F`, `F3` | Suchen, nächster Treffer |
| `J` bzw. `Q`, dann `Strg+Shift+Q` | Text bzw. Bereich zur Schwärzung markieren, dann endgültig schwärzen |
| `Strg+P` | Drucken |
| `Strg+Mausrad`, `Strg++` / `Strg+−` | Zoomen |
| `Strg+0` / `Strg+9` | an Breite anpassen / ganze Seite |
| `Strg+L` / `Strg+R` | Seite links / rechts drehen |
| `Strg+Shift+N` | leere Seite einfügen |
| `F4` | Seitenleiste ein/aus |

---

## 4. Sicherheit & Datenschutz

- **Offline:** keine Netzwerkverbindungen, keine Telemetrie, kein Tracking, keine automatischen Updates oder Uploads, keine Lizenzabfrage. Netzwerkzugriffe sind im Programm gesperrt (Python- und C-Ebene).
  - Das ist ein **Schutz innerhalb des Programms**, keine Garantie des Betriebssystems. Für eine echte Sperre auf Windows-Ebene die Firewall-Regel einrichten (PowerShell als Administrator):
    ```powershell
    New-NetFirewallRule -DisplayName "PDF Editor – kein Netzwerk" -Direction Outbound -Action Block `
        -Program "$env:ProgramFiles\PDF Editor\PDF-Editor.exe"
    # bei «Nur für mich»: -Program "$env:LOCALAPPDATA\Programs\PDF Editor\PDF-Editor.exe"
    ```
- **Sicheres Öffnen:** Jede PDF wird zuerst in einem eigenen **Prüfprozess** mit Zeit- und Speichergrenze geöffnet und dort neu geschrieben; das Programm öffnet nur diese geprüfte Fassung. Beschädigte oder manipulierte PDFs werden abgelehnt, statt das Programm abstürzen zu lassen. Lassen sich die Grenzen nicht aktivieren, wird die PDF nicht geöffnet. JavaScript, PDF-Aktionen, Links und Anhänge werden **nie** ausgeführt.
- **Sicheres Speichern:** Zwischendatei → prüfen → ersetzen. Bei Fehlern bleibt das Original unverändert.
- **Keine persönlichen Daten in PDFs** (kein Windows-Benutzername in Anmerkungen). Die Unterschrift wird nur auf Wunsch und verschlüsselt (Windows DPAPI) gespeichert.
- **Keine Hintergrunddienste**, keine Autostart-Einträge, keine Logdateien, keine Adminrechte im Betrieb.
- Gespeicherte Daten anzeigen und löschen: **Datei → Datenschutz & gespeicherte Daten…**

Alle Details (Grenzen, Speicherorte, Abhängigkeiten, bekannte Grenzen): **[DOKUMENTATION.md](DOKUMENTATION.md)**.

**Wo speichert das Programm etwas?**

| Was | Ort |
|---|---|
| Einstellungen, Verlauf | Registry `HKEY_CURRENT_USER\Software\Timo\PDF Editor` |
| Unterschrift (nur wenn gewünscht, verschlüsselt) | `%APPDATA%\Timo\PDF Editor\` |
| Programm | `C:\Program Files\PDF Editor\` bzw. `%LOCALAPPDATA%\Programs\PDF Editor\` |

---

## 5. Update

Neues Setup herunterladen bzw. erstellen und ausführen – **die installierte Version wird automatisch ersetzt** (gleicher Ordner, gleiche Verknüpfungen, Einstellungen bleiben erhalten).

- Läuft der PDF Editor noch, bittet das Setup darum, ihn zu schliessen.
- Eine ältere Version über eine neuere zu installieren, wird mit einer Warnung abgefangen.
- Das Programm sucht nie selbst nach Updates und verbindet sich nie mit dem Internet.

---

## 6. Deinstallieren

*Einstellungen → Apps → PDF Editor → Deinstallieren*. Am Ende fragt das Programm, ob auch die **persönlichen Daten** (Einstellungen, gespeicherte Unterschrift) gelöscht werden sollen – mit **«Ja»** bleibt nichts zurück. Deine PDF-Dateien werden nie gelöscht.

Manuelles Aufräumen (mit PowerShell-Skript): [DOKUMENTATION.md](DOKUMENTATION.md), Abschnitt 2.

---

## 7. Häufige Probleme

| Problem | Lösung |
|---|---|
| `build.bat` meldet «Es fehlen Dateien» | ZIP zuerst entpacken – nicht aus der ZIP-Vorschau starten |
| «Python nicht gefunden» oder Microsoft Store öffnet sich | Python über `winget install -e --id Python.Python.3.15` installieren, Fenster neu öffnen |
| «Python-Version nicht unterstützt» | Python 3.11 – 3.15 verwenden (fontTools braucht mindestens 3.11, PyInstaller unterstützt noch keine neuere Version als 3.15) |
| Beim Erstellen: «hashes do not match» | Internetverbindung prüfen, den Unterordner `.venv` löschen und `build.bat` erneut starten |
| Inno Setup fehlt | Frage beim Erstellen mit `j` bestätigen oder `winget install -e --id JRSoftware.InnoSetup` |
| Windows SmartScreen warnt beim Setup | Das Setup ist nicht signiert → Prüfsumme kontrollieren (Abschnitt 1) |
| PDF wird nicht geöffnet («Prüfung fehlgeschlagen») | Die Datei ist beschädigt oder zu komplex – sie wurde absichtlich abgelehnt, um Abstürze zu vermeiden |
| Meldung «Ressourcenbegrenzung … konnte nicht aktiviert werden» | Windows erlaubt dem Programm die Schutzgrenzen nicht – aus Sicherheitsgründen werden dann keine PDFs geöffnet. Programm neu starten; tritt es weiter auf, den PC neu starten |
| Beim Speichern einer Schwärzung: «… konnte NICHT geprüft werden» | Meist ein Anhang (Bild, passwortgeschützt). Mit «Nein» abbrechen und *Datei → Dokument bereinigen…* (Anhänge entfernen) ausführen, dann erneut speichern |
| Beim Start erscheint eine Netzwerk-Sicherheitswarnung | Die Netzwerksperre konnte sich nicht vollständig bestätigen → Firewall-Regel aus Abschnitt 4 einrichten |
| Gescannte PDF: Text lässt sich nicht markieren/bearbeiten | Scans enthalten Bilder statt Text (keine Texterkennung eingebaut). Notizen, Stempel, Zeichnungen funktionieren |

---

**Weitere Informationen:** [DOKUMENTATION.md](DOKUMENTATION.md) – Speicherorte, Sicherheitskonzept und technische Details.
