# PDF Editor 1.9.2 – Zwei Arten von Schwärzung

Stand 30.11.2026. Diese Datei beschreibt nur die Änderungen von 1.9.1 auf 1.9.2. Die vollständige Beschreibung steht in `DOKUMENTATION.md`.

## Kurzfassung

Schwärzen geht jetzt auf zwei Arten:

| Werkzeug | Taste | Bedienung | Geeignet für |
|---|---|---|---|
| **Text schwärzen** (neu) | `J` | Wie beim Markieren über den Text ziehen, auch über mehrere Zeilen. Genau der ausgewählte Text wird zur Schwärzung markiert. | Wörter, Namen, Nummern, Textstellen |
| **Bereich schwärzen** (bisher «Schwärzen») | `Q` | Rechteck aufziehen | Bilder, Unterschriften, Grafiken, Scans, ganze Abschnitte |

Beide Werkzeuge markieren nur, der Inhalt bleibt also zunächst lesbar. Danach gilt für beide derselbe Ablauf wie bisher:
1. Vorschau (dunkel schraffiert, roter Rahmen)
2. ausdrücklich anwenden («Jetzt endgültig schwärzen…», `Strg+Shift+Q`)
3. Prüfung jeder Seite
4. Speichern mit Prüfung der Datei

Die eigentliche Schwärzung und alle Prüfungen aus 1.9.1 sind unverändert.

## Bedienung

- **Werkzeugleiste:** Der Knopf ⬛ zeigt standardmässig «Text schwärzen». Mit dem Pfeil daneben wechselst du zu «Bereich schwärzen»; der Knopf merkt sich die zuletzt gewählte Variante.
- **Menü:** *Werkzeuge* enthält beide Varianten.
- **Vorschau beim Ziehen:** Bei «Text schwärzen» wird der ausgewählte Text beim Ziehen gleich dargestellt wie eine Schwärzungs-Markierung (dunkel, roter Rahmen).
- **Leerer Bereich:** Ziehen über eine Stelle ohne Text markiert nichts; die Statusleiste empfiehlt dann «Bereich schwärzen».
- **Markierung entfernen:** wie bisher mit `Strg+Z`, dem Radierer oder per Rechtsklick.

## So funktioniert «Text schwärzen»

1. Die Textauswahl entspricht dem Markieren-Werkzeug. Je ausgewählter Zeile entsteht eine Fläche um genau die ausgewählten Wörter.
2. Die Wortrechtecke der PDF-Engine sind oft höher als der Zeilenabstand. Eine Fläche in dieser Höhe würde auch Zeichen der Zeile darüber oder darunter entfernen. Darum werden kompakte Glyph-Höhen verwendet.
3. Vor dem Markieren wird an einer **Kopie der Seite** probeweise geschwärzt. Die Flächen werden nur übernommen, wenn dabei **genau** die ausgewählten Wörter verschwinden: keine Nachbarwörter, nichts aus Nachbarzeilen. Es werden bis zu vier Flächengrössen probiert.
4. Klappt keine davon (sehr enger Zeilenabstand, überlappende Zeichen), wird **nichts** markiert. Eine Meldung empfiehlt dann «Bereich schwärzen».

**Grenze:** Text in Bildern und Scans ist kein Text für die PDF-Engine und wird von «Text schwärzen» nicht erfasst. Dafür «Bereich schwärzen» verwenden.

## Geänderte Dateien

| Datei | Änderung |
|---|---|
| `pdf_editor.py` | Version 1.9.2; neues Werkzeug `T_REDACT_TEXT` (Taste J); bisheriges Werkzeug heisst «Bereich schwärzen»; Schwärzen-Knopf mit Dropdown; Vorschau beim Ziehen; `text_redaction_rects`, `mark_text_redaction`; Hinweistexte und Tastenkürzel-Liste ergänzt |
| `security.py` | neu: `text_redaction_rects` (Flächen bestimmen und an einer Seitenkopie prüfen), `_dry_run_removed`, `_word_key`. Bestehende Funktionen sind unverändert. |
| `tests/textredact_test.py` | neu, 34 Prüfungen |
| `tests/run_all.py`, `make_docs.py` | neuer Test eingetragen |
| `README.md`, `docs/DOKU_AKTUELL.md`, `docs/DOKU_VORLAGE.md`, `DOKUMENTATION.md`, `docs/AENDERUNGEN_1.9.2.md` (neu) | Dokumentation |

Nicht geändert: `boxes.py`, `dialogs.py`, `textengine.py`, `formula.py`, `theme.py`, `build.py`, `installer/setup.iss`, `requirements*.txt`.

## Tests

Neue Datei `tests/textredact_test.py` (34 Prüfungen, nur selbst erzeugte Test-PDFs):

| Bereich | Was geprüft wird |
|---|---|
| Werkzeug | Taste J, Knopf und Dropdown mit beiden Varianten; Taste Q unverändert |
| Ein Wort | Genau eine Markierung über die ganze Wortbreite. Die Probe-Schwärzung entfernt nur dieses Wort. Die Vorschau lässt den Inhalt unverändert. Rückgängig funktioniert. |
| Mehrere Zeilen | Je Zeile eine Markierung, genau die ausgewählten Wörter |
| Leerer Bereich | Keine Markierung, Hinweis auf «Bereich schwärzen» |
| Gedrehte Seite | Genau das Wort markiert |
| Enger Zeilenabstand | 14, 11 und 9 pt mit drei Schriften: nur das Wort entfernt |
| Überlappende Zeichen | Abgelehnt mit Warnung, nichts markiert |
| «Bereich schwärzen» | Funktioniert wie bisher |
| Anwenden und Speichern | Wörter entfernt; Nachbarwörter und Nachbarzeilen bleiben an unveränderter Position; in der gespeicherten Datei steht der Begriff weder im Text noch in Objekten, Datenströmen oder Rohdaten; Schwärzungsbericht erscheint |

**Ergebnis** (Linux, Python 3.13, PyMuPDF 1.28.2, offscreen): `run_all.py` meldet **374/374 bestanden**:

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
| textredact | 34 |

**Nicht ausgeführt:** Tests unter Windows 11 (Bedienung mit Maus/Touch, Build, Setup, Signatur). Die offenen Punkte aus `AENDERUNGEN_1.9.1.md` (z. B. CVE-2026-112036 in MuPDF) bestehen weiter.

## Update

1. Geänderte Dateien übernehmen.
2. `.venv\Scripts\python.exe tests\run_all.py` muss «alle Tests bestanden» melden.
3. `build.bat` ausführen und `output\PDF-Editor-Setup-1.9.2.exe` installieren; das Setup ersetzt 1.9.1.
