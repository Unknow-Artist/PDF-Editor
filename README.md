# PDF Editor

Programm für Windows und (ab 2.1.0) Linux/NixOS zum **Lesen, Bearbeiten, Kommentieren, Unterschreiben, Schwärzen und Verwalten** von PDFs – komplett **offline**, ohne Konto, ohne Telemetrie.

![Hauptfenster](docs/screenshots/hauptfenster.png)

| | |
|---|---|
| **Version** | 2.2.0 (**Vorabversion**, Oberflächen-Auswahl mit sieben Designs auf Basis von 2.1.2, **nicht freigegeben**, Setup nicht signiert – siehe `docs/RELEASE_NOTES_2.2.0.md` und `RELEASE_CHECKLIST.md`) |
| **Plattform** | Windows 10 / 11, 64 Bit · Linux x86_64 (cgroup v2, Wayland empfohlen) · NixOS (Flake) |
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
(Get-FileHash .\PDF-Editor-Setup-2.0.1.exe -Algorithm SHA256).Hash
Get-Content .\PDF-Editor-Setup-2.0.1.exe.sha256
```

Beide Werte müssen übereinstimmen. Ist das Setup signiert, zusätzlich: Rechtsklick → *Eigenschaften → Digitale Signaturen*.

### Setup selbst erstellen

Ist noch kein Setup vorhanden, lässt es sich aus diesem Ordner erstellen:

1. **Python 3.14** (≥ 3.14.10) installieren: `winget install -e --id Python.Python.3.14` (nicht die Microsoft-Store-Version). Für einen geprüften Release ist nur 3.14 zugelassen (3.11–3.13 bauen, gelten aber als «nicht geprüft»).
2. **git** und **Visual Studio** mit «Desktopentwicklung mit C++» installieren – nötig, weil die PDF-Engine ab 2.0 aus den Quellen gebaut wird (gehärtete MuPDF 1.28.7, siehe DOKUMENTATION 4.1): `winget install -e --id Git.Git` und Visual Studio Community.
   - **Visual Studio 2022:** zusätzlich die Einzelkomponente «MSVC v142 – VS 2019 C++-x64/x86-Buildtools» (MuPDF legt dieses Toolset fest).
   - **Visual Studio 2026:** genügt ebenfalls. Fehlt VS 2022 mit v142, wählt der Build VS 2026 automatisch (Meldung im Fenster, Eintrag im Lock). Erzwingen lässt sich die Wahl mit der Umgebungsvariable `PDFED_VS_YEAR=2022` bzw. `2026` (so am 08.12.2026 gebaut, siehe `docs/AENDERUNGEN_2.0.1_WINDOWS.md`). Hilfsskripte für eine Test-VM: `tools/vm/`.
   - Während des Engine-Baus braucht der PC **Internet** (github.com, pypi.org). Kurze Aussetzer überbrückt der Build mit bis zu vier Versuchen; ohne Verbindung bricht er mit einer klaren Meldung ab.
3. Den Ordner herunterladen (auf GitHub: **Code → Download ZIP**) und entpacken (Rechtsklick → *Alle extrahieren…*).
4. Im entpackten Ordner **`build.bat` doppelklicken**. Das Fenster zeigt den Fortschritt. Die benötigten Pakete werden geladen und per SHA-256 geprüft, die PDF-Engine wird einmalig gebaut (20–60 Minuten). Fehlt *Inno Setup*, fragt der Vorgang, ob es installiert werden soll.
5. Danach öffnet sich der Ordner **`output\`** mit `PDF-Editor-Setup-2.0.1.exe`, der Prüfsumme `.sha256`, der Stückliste `-sbom.cdx.json`, der Dateiliste `-dateien.txt`, dem Bericht der Sicherheitsprüfung der Bibliotheken `cve-report.json` und dem Bericht der Update-Prüfung `update-report.json`. Dieses Setup wie oben ausführen.

**Neuere Versionen der Bestandteile finden (Update-Prüfung):** Bei jedem `build.bat` prüft der Build, ob es von den verwendeten Bestandteilen neuere Versionen gibt – Python-Pakete (pypi.org), PyMuPDF, MuPDF und die Fremdbibliotheken der Engine (FreeType, HarfBuzz, OpenJPEG, Brotli, zlib, jbig2dec), Python und Inno Setup (Versions-Tags auf github.com). Ohne Build: **`updates.bat`** doppelklicken. Die Liste zeigt je Bestandteil `ok` (aktuell), `!!` (Fehlerbehebung derselben Reihe), `+` (neuere Version) oder `?` (nicht prüfbar – nie als «aktuell» gewertet) und wo im Projekt ein Update einzutragen wäre. **Es wird nichts automatisch geändert oder installiert**: Versionen bleiben mit SHA-256 festgelegt, ein Update ist eine bewusste Änderung mit anschliessenden Tests und CVE-Prüfung. Abschalten: `python build.py --no-update-check`. Das fertige Programm selbst sucht nie nach Updates.

> **Stand 2.0.2 (08.12.2026):** Sicherheitsüberarbeitung im Quelltext (geschützte Ansicht, sicheres Ersetzen beim Speichern, CPU-Grenze des Dienstes u. a. – `CHANGELOG.md`, `SECURITY_AUDIT.md`). **Unter Windows noch nicht gebaut und nicht getestet**; Testplan: `SECURITY_TESTPLAN_WINDOWS.md`, Freigabe: `RELEASE_CHECKLIST.md`. Die Dateinamen unten (`…-2.0.1.exe`) ändern sich mit dem nächsten Build auf 2.0.2.
>
> **Stand 2.0.1:** Am 08.12.2026 unter Windows 11 Pro 26H2 gebaut; Sandbox-Selbsttest (AppContainer, 26 innere + 34 äussere Prüfungen) und DLL-Positivliste bestanden. Noch offen: Tests als Standardbenutzer und mit Virenschutz, manuelle Tests, Setup/Update/Deinstallation (siehe `docs/SECURITY_AUDIT_2.0.1.md`). Bricht der Build beim Sandbox-Selbsttest ab, ist das gewollt (kein unsicherer Rückfall); Diagnose: `dist\PDF-Editor\PDF-Editor.exe --sandbox-diagnose`.

### Linux (ab 2.1.0)

**Was unter Linux anders ist oder fehlt – und warum:** `docs/LINUX_UNTERSCHIEDE.md` (Unterschrift im
Schlüsselbund, geschützte Ansicht ohne «Mark of the Web», Qt-Stil statt Desktop-Design, kein Flatpak/AppImage …).
Sicherheitsaufbau und Gegenüberstellung zu Windows: `docs/SECURITY_LINUX_NIXOS_SANDBOX.md`. Voraussetzungen: cgroup v2 mit systemd-Benutzersitzung (Standard auf aktuellen Distributionen), Landlock (Kernel ≥ 5.13); Ubuntu ab 23.10 braucht das AppArmor-Profil `packaging/apparmor/pdf-editor-dienst` (das Installationsskript richtet es ein).

```sh
python3 -m venv .venv && . .venv/bin/activate
python tools/build_pymupdf.py                # gehärtete Engine einmalig bauen (gcc/g++, make, git; ~10 Minuten)
python build_linux.py --install-deps         # Pakete mit SHA-256-Prüfung + genau das Engine-Wheel laut Lock
python pdf_editor.py                         # aus dem Quellcode starten
python build_linux.py                        # fertiges Programm: output/PDF-Editor-2.1.0-linux-x86_64.tar.gz
tar xzf output/PDF-Editor-2.1.0-linux-x86_64.tar.gz && sudo ./PDF-Editor-2.1.0-linux-x86_64/paket/install.sh
```

Das Installationsskript prüft `SHA256SUMS` (und die Signatur, wenn `PDFEDITOR_SIGN_ALLOWED` gesetzt ist) und installiert root-eigen nach `/opt/pdf-editor`. Unter X11 zeigt das Programm eine rote Sicherheitswarnung (X11 erlaubt Mitlesen und Bildschirmfotos) – Wayland wird bevorzugt.

### NixOS / Nix: Installation (ab 2.1.0)

Voraussetzungen: x86_64, systemd-Benutzersitzung mit cgroup v2 (unter NixOS Standard), Internet und einige GB freier
Platz. Alle Befehle als normaler Benutzer im Projektordner ausführen, nicht mit `sudo`.

**1. Nix-Flakes für dieses Terminal einschalten** (entfällt, wenn sie im System schon aktiv sind):

```bash
cd PDF-Editor
export NIX_CONFIG="experimental-features = nix-command flakes"
```

**2. Gehärtete PDF-Engine bauen** (einmalig, rund 5–10 Minuten; das Wheel liegt nicht im Repository):

```bash
nix run 'path:.#engine-bauen'
```

Der Befehl lädt die Quellen, prüft alle Commits und SHA-256-Werte, baut und testet die Engine. Er legt sie in
`engine-dist/` ab und trägt ihre Prüfsumme in `engine-build.lock.json` ein. Nötig ist er erneut nur, wenn sich
`tools/build_pymupdf.py` oder `patches/` ändern.

**3. Installieren** – entweder a) oder b):

a) **Nur für den eigenen Benutzer** (ohne Systemkonfiguration):

```bash
nix profile add 'path:.'          # ältere Nix-Versionen: nix profile install 'path:.'
```

b) **Systemweit über `/etc/nixos/configuration.nix`** (Pfad anpassen):

```nix
{
  imports = [
    # … vorhandene Einträge …
    (builtins.getFlake "path:/home/<name>/PDF-Editor").nixosModules.default
  ];
  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  programs.pdf-editor.enable = true;
}
```

Danach `sudo nixos-rebuild switch --impure` (`--impure`, weil der Ordner nicht mit einem Hash festgelegt ist). Beim
ersten Mal müssen Flakes schon aktiv sein: `sudo env NIX_CONFIG="$NIX_CONFIG" nixos-rebuild switch --impure`.

Wer sein System selbst als Flake führt, nimmt stattdessen `inputs.pdf-editor.url = "path:/pfad/zu/PDF-Editor";` und
`imports = [ pdf-editor.nixosModules.default ];`. Optional läuft der PDF-Dienst zusätzlich als systemd-Socket-Unit
(DynamicUser, äussere Sandbox): `programs.pdf-editor.systemdDienst = true;` und
`users.users.<name>.extraGroups = [ "pdf-editor" ];`.

**4. Prüfen und starten:**

```bash
pdf-editor --selftest-security >/dev/null 2>&1 && echo "Sandbox in Ordnung" || echo "FEHLER"
pdf-editor
```

«PDF Editor» steht auch im Startmenü und bei PDFs unter «Öffnen mit». Fehlt der Eintrag, einmal ab- und wieder anmelden.

| Aufgabe | Befehl (Installation a) |
|---|---|
| Ohne Installation ausprobieren | `nix run 'path:.'` |
| Neue Version übernehmen | Projektordner aktualisieren, dann `nix profile upgrade PDF-Editor` |
| Entfernen | `nix profile remove PDF-Editor` |
| Namen des Eintrags anzeigen (entspricht dem Ordnernamen) | `nix profile list` |

Bei Installation b) aktualisiert `sudo nixos-rebuild switch --impure`; zum Entfernen die Einträge löschen und neu bauen.

| Meldung | Bedeutung |
|---|---|
| `engine-dist/… does not exist` / `No such file` | Schritt 2 fehlt, oder es wurde `.` statt `path:.` verwendet (`engine-dist/` ist in Git ignoriert, Git-Flakes sehen es nicht) |
| `Engine-Wheel weicht von engine-build.lock.json ab` | Wheel und Lock passen nicht zusammen: Schritt 2 wiederholen |
| `experimental Nix feature … is disabled` | Schritt 1 fehlt in diesem Terminal |

Das Flake verwendet genau das Engine-Wheel aus `engine-dist/` (SHA-256 laut Lock, sonst Abbruch) und hinterlegt die
exakte Laufzeit-Closure als vertrauenswürdige Systemordner. `flake.lock` legt nixpkgs auf einen Commit samt
Inhalts-Hash fest. Entwicklung und Tests: `nix develop 'path:.'`, darin `python3 tests/run_all.py`. Python 3.14 wie
unter Windows.
CI: `.github/workflows/linux-nix.yml` (nur manuell).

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

Die vollständige, durchsuchbare Liste öffnet sich im Programm unter **Hilfe → Tastenkürzel…**. Dort lassen sie sich auch ändern: auf die Taste klicken und die neue Kombination drücken. Die wichtigsten:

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
    Der PDF-Dienst braucht keine Firewall-Regel: Als AppContainer ohne Netzwerkberechtigung sperrt ihn Windows selbst.
- **Isolierter PDF-Dienst (ab 2.0):** Die Oberfläche (`PDF-Editor.exe`) enthält **keine PDF-Engine** mehr. Öffnen, Darstellen, Bearbeiten, Schwärzen, Prüfen und Speichern übernimmt ein eigenes Programm (`PDF-Editor-Dienst\PDF-Editor-Dienst.exe`) in einer **Windows-Sandbox**: AppContainer ohne Berechtigungen (kein Netzwerk, kein Zugriff auf deine Dateien), eingeschränktes Token, Job-Objekt mit Speichergrenze, Prozessmitigationen. Die Sandbox wird bei jedem Start von innen und aussen geprüft; ist sie nicht bestätigt, öffnet das Programm **keine** PDF (kein unsicherer Rückfall). Stürzt die PDF-Engine an einer manipulierten Datei ab, bleibt das Fenster bedienbar.
- **Gehärtete PDF-Engine:** MuPDF 1.28.7 (selbst gebaut, Korrektur für CVE-2026-112036, Brotli 1.2.1, FreeType 2.15.0) **ohne** PDF-JavaScript. JavaScript, PDF-Aktionen, Links und Anhänge werden **nie** ausgeführt.
- **Sicheres Speichern:** Zwischendatei → von einem **frischen** PDF-Dienst unabhängig prüfen (bei Schwärzungen inkl. Restsuche in der gespeicherten Datei) → ersetzen. Bei Fehlern bleibt das Original unverändert.
- **Keine persönlichen Daten in PDFs** (kein Windows-Benutzername in Anmerkungen). Die Unterschrift wird nur auf Wunsch und verschlüsselt (Windows DPAPI) gespeichert.
- **Keine Hintergrunddienste**, keine Autostart-Einträge, keine Logdateien, keine Adminrechte im Betrieb.
- Gespeicherte Daten anzeigen und löschen: **Datei → Datenschutz & gespeicherte Daten…**

Alle Details (Grenzen, Speicherorte, Abhängigkeiten, bekannte Grenzen): **[DOKUMENTATION.md](DOKUMENTATION.md)**.

**Wo speichert das Programm etwas?**

| Was | Ort |
|---|---|
| Einstellungen, Verlauf | Registry `HKEY_CURRENT_USER\Software\Timo\PDF Editor` |
| Unterschrift (nur wenn gewünscht, verschlüsselt) | `%APPDATA%\Timo\PDF Editor\` |
| Programm (Oberfläche + Unterordner `PDF-Editor-Dienst\`) | `C:\Program Files\PDF Editor\` bzw. `%LOCALAPPDATA%\Programs\PDF Editor\` |
| Sandbox-Profil des PDF-Dienstes (von Windows angelegt, wird bei der Deinstallation entfernt) | `%LOCALAPPDATA%\Packages\timo.pdfeditor.pdfservice\` |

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
| «Der PDF-Dienst wurde nicht sicher gestartet» / «Sandbox nicht bestätigt» | Die Schutzumgebung konnte nicht eingerichtet oder bestätigt werden – aus Sicherheitsgründen werden dann keine PDFs geöffnet. Programm neu installieren (setzt die nötigen Leserechte für den Dienst). Diagnose: `PDF-Editor.exe --sandbox-diagnose` in PowerShell im Programmordner |
| Entwicklung: Start mit `python pdf_editor.py` unter Windows meldet «Sandbox nicht bestätigt» | Der Dienst läuft im AppContainer und braucht Leserechte auf den Projekt-, Python- und `.venv`-Ordner: `icacls <Ordner> /grant *S-1-15-2-1:(OI)(CI)(RX) /T` (siehe DOKUMENTATION 4.3) |
| `build.bat` meldet «Es fehlen Dateien» | ZIP zuerst entpacken – nicht aus der ZIP-Vorschau starten |
| «Python nicht gefunden» oder Microsoft Store öffnet sich | Python über `winget install -e --id Python.Python.3.14` installieren, Fenster neu öffnen |
| «Python-Version nicht unterstützt» | Python 3.11 – 3.14 verwenden (fontTools braucht mindestens 3.11, PySide6 6.11.3 unterstützt keine neuere Version als 3.14) |
| Beim Erstellen: «hashes do not match» | Internetverbindung prüfen, den Unterordner `.venv` löschen und `build.bat` erneut starten |
| Inno Setup fehlt | Frage beim Erstellen mit `j` bestätigen oder `winget install -e --id JRSoftware.InnoSetup` |
| Windows SmartScreen warnt beim Setup | Das Setup ist nicht signiert → Prüfsumme kontrollieren (Abschnitt 1) |
| PDF wird nicht geöffnet («… unerwartet beendet» / «nicht rechtzeitig geantwortet») | Die Datei hat die PDF-Engine zum Absturz gebracht oder ist zu komplex – sie wurde im isolierten Dienst abgefangen und absichtlich nicht geöffnet |
| Beim Speichern einer Schwärzung: «… konnte NICHT geprüft werden» | Meist ein Anhang (Bild, passwortgeschützt). Mit «Nein» abbrechen und *Datei → Dokument bereinigen…* (Anhänge entfernen) ausführen, dann erneut speichern |
| Beim Start erscheint eine Netzwerk-Sicherheitswarnung | Die Netzwerksperre konnte sich nicht vollständig bestätigen → Firewall-Regel aus Abschnitt 4 einrichten |
| Gescannte PDF: Text lässt sich nicht markieren/bearbeiten | Scans enthalten Bilder statt Text (keine Texterkennung eingebaut). Notizen, Stempel, Zeichnungen funktionieren |

---

**Weitere Informationen:** [DOKUMENTATION.md](DOKUMENTATION.md) – Speicherorte, Sicherheitskonzept und technische Details.
