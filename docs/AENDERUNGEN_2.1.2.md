# Änderungen PDF Editor 2.1.2

Stand 22.12.2026 · **Status: NICHT FREIGEGEBEN** (Gründe: `docs/SECURITY_TEST_RESULTS_2.1.2.md`)

## Für Anwenderinnen und Anwender

- **Windows 11:** Der PDF-Dienst startet wieder. Auf aktuellen Windows-11-Versionen (gemessen: Build 26300) liess sich mit 2.1.1 keine PDF öffnen.
- **Lesezeichen:** PDFs mit mehreren Lesezeichen werden nicht mehr fälschlich als «nicht vollständig überprüft» gemeldet.
- **Geschriebener Text:** Text, den der PDF Editor schreibt, lässt sich in der gespeicherten Datei wieder genau so suchen und kopieren. Vorher wurden Leerzeichen und Bindestriche als andere Zeichen gespeichert.
- **Textbearbeitung auf manipulierten Seiten:** Ist der Text einer Seite so zerstückelt, dass er die Schutzgrenzen überschreitet, nennt die Statusleiste jetzt diesen Grund statt «kein bearbeitbarer Text». Die Seite bleibt anzeigbar, Textfelder können weiterhin hinzugefügt werden.
- **Bereinigen:** Bleiben Medienwiedergabe, Ton, Film oder RichMedia übrig, meldet die Bereinigung das jetzt als «nicht bestätigt» statt Erfolg.

## Sicherheit

Details: `docs/SECURITY_AUDIT_2.1.2.md` und `docs/SECURITY_FIXES_2.1.2.md`.

- **Textgruppierung:** feste Grenzen für Arbeit, Rastereinträge, Kandidaten und Zeit; ungültige Masse (NaN, ∞, riesig) werden übergangen; eigene Textfelder werden über ein Raster ausgeschlossen. Die langsamste getestete Angriffsform braucht 3.1 s, in 2.1.1 waren es über 4 Minuten.
- **Aktive Inhalte:**
  - indirekt angegebene Aktionsarten (`/S 12 0 R`) werden erkannt und entfernt
  - nicht auswertbare `/A`-Werte und abgeschnittene Prüfungen gelten als «nicht vollständig überprüft»
  - riesige `/Next`-Arrays werden sofort begrenzt
- **CVE-2026-82035:** Die Erkennung der Engine-Kommandozeile findet jetzt auch `__pycache__/__main__.cpython-*.pyc`, `.pyo`, das Paket `fitz`, Module im PyInstaller-Archiv und Dateien im fertigen Linux-Paket.
- **Linux, W^X ohne MDWE:** Geräte und die Wurzel des Dienstes sind `noexec`. Zwei neue Pflichtproben prüfen `/proc/self/mem` (darf nicht beschreibbar sein) und `/dev/zero` (darf nicht ausführbar einblendbar sein). **Unter Linux nicht laufzeitgetestet.**
- **PDF-Engine (Windows):** Korrektur PDFED-003. Lange Textabschnitte wachsen geometrisch statt quadratisch: 400'000 Zeichen brauchen 0.14 s, 2 Mio. Zeichen brauchten vorher über 180 s.
- **Anhangsuche:** Nicht lesbare Objekte werden als «nicht durchsucht» gemeldet statt still übergangen.

## Technisch

- Neue Antwort `text_status` bei `page_info` (optional, im Protokoll geprüft).
- `textblocks.editable_blocks()` bündelt die Auswahl der bearbeitbaren Blöcke, die vorher in `service.py` lag.
- Windows-Quellmodus: Der Dienst läuft mit dem Basis-Interpreter (`sandbox.source_python()`); die venv-Pakete werden als Pfad übergeben, nur im Quellmodus.
- Prüfstand:
  - Die Tests verwenden eigene Einstellungen statt der Registry des Benutzers.
  - `run_all.py` zählt Übersprungenes nie als bestanden und schreibt seine Ausgabe immer als UTF-8 (in eine Datei umgeleitet brach der Lauf sonst unter cp1252 ab).
  - Alle Tests melden «N/M Tests bestanden».
  - Neu: `tests/v212_test.py`; `textblocks_perf_test.py` und `cve_82035_test.py` wurden erweitert.
- Version 2.1.2 (`pdf_editor.py`).

## Nicht geändert

Windows-Sandbox (AppContainer, Token, Job-Objekt, Mitigations, ACG, DLL-Positivliste), Netzwerksperren, Dateizugriff über Handles, die Abfolge der Linux-Sandbox, Abhängigkeitsversionen. Keine bestehende Prüfung wurde abgeschwächt.
