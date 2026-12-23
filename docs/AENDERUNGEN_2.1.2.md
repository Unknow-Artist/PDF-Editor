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

## Phase 4: Datenschutz (nur Prüfstand)

- `tests/architecture_test.py`: Der Unterprozess (Abschnitt B) benutzt eigene Einstellungen (INI im Temp-Ordner) statt der echten Registry des Benutzers; vorher landeten die Test-PDFs in «Zuletzt geöffnet». Nachweis: 29/29, Registry vor/nach identisch. Bericht: `docs/PRIVACY_AUDIT_2.1.2.md`. Am Produktcode keine Änderung.

## Phase 5: Funktionsprüfung (nur Prüfstand)

- Neu: `tests/functional_audit_test.py` (160 Prüfungen: Speichern bei vollem Datenträger/Absturz/Schreibschutz, Rückgängig/Wiederholen für 14 Bearbeitungsarten, Kompatibilität, Stabilität, Suche, Passwortschutz), eingetragen in `tests/run_all.py`. Bericht: `docs/FUNCTIONAL_AUDIT_2.1.2.md`. Am Produktcode keine Änderung.

## Phase 7 – unabhängige Abschlussprüfung (23.12.2026)

Vier Befunde einer unabhängigen Prüfung, behoben und mit Tests abgesichert (`tests/v212_test.py` Teil E, 18 neue Prüfungen). Einzelheiten und Ergebnisse: `FINAL_SECURITY_AND_RELEASE_AUDIT_2.1.2.md`.
- **N-1 (mittel) `engine.py` `remove_active_content`, `_remove_media_annotations`, `_ACTIVE_LEFT`:** Multimedia-Anmerkungen (RichMedia, 3D, Screen, Movie, Sound) werden beim Bereinigen jetzt entfernt, und die Restprüfung kennt «Multimedia/3D-Inhalt». Vorher meldete die Bereinigung Erfolg, obwohl sie in der Datei blieben.
- **N-2 (mittel-niedrig) `engine.py` `sanitize`, `_scrub_objects`, `remove_active_content`, `active_content`:** «Bereinigen» nach «Alle Treffer schwärzen» brach ab (PyMuPDFs `scrub` verträgt keine gelöschten Objekte). Der Objekt-Durchlauf von `scrub` ist jetzt eigener Code, der nur den Fehler eines gelöschten Objekts überspringt; jeder andere Fehler bleibt ein `SecurityError`.
- **N-3 (niedrig) `engine.py` `_open_action_is_destination`:** `/OpenAction` als Array, das auf eine Aktion statt auf eine Seite zeigt, wird entfernt.
- **N-4 (niedrig) `tests/redaction_test.py`:** fehlendes `pdftotext` zählt jetzt als «übersprungen» statt die Prüfung stillschweigend wegzulassen.

