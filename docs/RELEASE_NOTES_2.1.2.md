# PDF Editor 2.1.2 – Release Notes (ENTWURF, nicht veröffentlicht)

> **Status: NICHT FREIGEGEBEN.** Dieser Text ist ein Entwurf für den Fall einer späteren Freigabe. Er darf erst veröffentlicht werden, wenn die offenen Punkte unten erledigt sind. Alles, was hier steht, ist durch Tests belegt oder ausdrücklich als offen gekennzeichnet.

## Was neu ist

**Sicherheit**
- **Textgruppierung:** Manipulierte PDFs mit sehr vielen oder extrem hohen Textfragmenten können Laufzeit und Speicher nicht mehr unbegrenzt belasten. Es gibt Grenzen für Arbeitsschritte, Speicher, Kandidaten und Zeit; ungültige Koordinaten (NaN, unendlich) werden übergangen. Bei Überschreitung meldet die Seiteninformation den Grund, statt still keine Textblöcke zu liefern. Getestet mit 50 000 und 100 000 Fragmenten.
- **PyMuPDF-Kommandozeile (CVE-2026-82035):** Die Erkennung beim Bau erfasst jetzt auch `.pyc`, `.pyo`, `__pycache__`, `fitz` und die Modul-Archive. Im Windows-Bau nachgewiesen.
- **PDF-Aktionen:** `/Next`-Ketten (Wörterbuch, Array, Verweis, verschachtelt), `/S` als Verweis und unbekannte Aktionsarten werden erkannt. Eine nicht vollständig prüfbare Datei gilt als «nicht überprüft», nicht als sicher. Beim Bereinigen werden zusätzlich **Multimedia-Anmerkungen** (RichMedia, 3D, Screen, Movie, Sound) und ein `/OpenAction`-Array mit Aktionsverweis entfernt.
- **Bereinigen nach «Alle Treffer schwärzen»** bricht nicht mehr ab.
- **Linux:** strengere Dateisystem-Einbindung (`noexec`) und zusätzliche W^X-Proben (siehe Einschränkungen).
- **MuPDF (eigene Engine):** Korrektur gegen lineares Wachstum langer Textabschnitte (PDFED-003, Windows).

**Funktionen**
- Geschriebener Text zeigt beim Suchen und Kopieren die eingegebenen Zeichen (Leerzeichen und Bindestriche wurden vorher vertauscht).
- Der PDF-Dienst startet unter Windows zuverlässig auch aus dem Quellcode.

## Geprüft (Windows 11, Quellcode-Stand mit den Korrekturen)

- Gesamte Testsuite: **1123 Prüfungen bestanden, 0 fehlgeschlagen, 13 übersprungen** (übersprungene zählen nicht als bestanden).
- Windows-Sandbox im echten Dienst: AppContainer, niedrige Integrität, keine Fähigkeiten, Job (1 Prozess, 4096 MB, CPU 50 %), Mitigationen, Netz gesperrt, Benutzerdateien nicht lesbar – alle Prüfungen bestanden.
- Unabhängiger Test von 25 Aktionsvarianten (auch verschleierte Namen, Objektströme) und der Schwärzung (Geheimnis nach «Alle Treffer» in keiner Kodierung mehr in der Datei).

## Einschränkungen und offene Punkte (vor einer Veröffentlichung zu klären)

- **Installation, Upgrade und Deinstallation sind nicht getestet.** Setup und Programme sind **nicht signiert**; ein unsigniertes Setup wurde im Test von der Windows-Anwendungssteuerung blockiert.
- **Linux:** Die Sandbox des echten Dienstes ist nicht nachgewiesen (unter WSL2 startet der Dienst nicht). Linux-Paket, NixOS und aarch64 sind nicht gebaut oder getestet. Das Linux-Engine-Wheel enthält PDFED-003 noch nicht.
- **LPAC** ist eingebaut, bleibt aber aus und ist auf Windows 11 Build 26300 nicht nachgewiesen.
- 16 KI-Bewertungen im CVE-Bericht sind noch nicht bestätigt; eine vollständige CVE-Freiheit wird nicht behauptet.
- Der Build ist nicht bitgleich reproduzierbar. Das Programm hat keine Update-Funktion; Updates sind manuell (Prüfsumme, keine Signatur).
- Nicht getestet: Drucken, Langzeitbetrieb, sehr große Dateien, bedienbare Oberfläche von Hand.
- `install.sh` (Linux): Signaturprüfung ist optional, kein Deinstallationsskript.

## Prüfsummen

Werden erst nach dem endgültigen Bau eingetragen (der bisherige Kandidat ist veraltet, siehe `RELEASE_AUDIT_2.1.2.md`, Abschnitt 15).
