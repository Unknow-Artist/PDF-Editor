# PDF Editor 1.9.0 – Echte, dauerhafte Schwärzung

> **Version 1.9.0** · 30.11.2026
> Diese Datei beschreibt nur die Änderungen dieser Version. Bedienung: [README.md](../README.md) · Technische Gesamtdokumentation: [DOKUMENTATION.md](../DOKUMENTATION.md), Abschnitt 3.5.

## Kurzfassung

Schwärzen entfernt Inhalte jetzt nachweisbar aus der PDF, statt sie nur schwarz zu überdecken. Die Schwärzung läuft in drei Schritten:

1. **Markieren** – eine Vorschau; der Inhalt ist noch vorhanden.
2. **Ausdrücklich anwenden** – der Inhalt wird entfernt.
3. **Speichern** – als neue Datei, vollständig neu geschrieben und geprüft.

Jede Schwärzung wird geprüft, bevor das Programm sie als erfolgreich meldet. Das gilt auch für die gespeicherte Datei: Sie wird auf frühere Fassungen, nicht mehr benutzte Objekte und Reste in den Rohdaten untersucht. Andere Funktionen und das Design sind unverändert.

---

## 1. Was ist neu für Benutzer

| Vorher (1.8.0) | Jetzt (1.9.0) |
|---|---|
| Bereich aufziehen = sofort geschwärzt | Bereich aufziehen = **markiert** (dunkel schraffiert, roter Rahmen). Über der Seite erscheint eine rote Leiste: *«… zur Schwärzung markiert – noch NICHT geschwärzt»* |
| – | **Jetzt endgültig schwärzen…** (Leiste, `Strg+Shift+Q`, Rechtsklick, Menü *Bearbeiten*) mit Bestätigung; danach eine Sicherheitsmeldung, was entfernt wurde |
| *Alle Suchtreffer schwärzen* = sofort | Treffer werden zuerst markiert; danach Frage «jetzt schwärzen?» oder später anwenden |
| – | Markierung entfernen: `Strg+Z`, Radierer, Rechtsklick → *Diese Schwärzungs-Markierung entfernen*, oder *Markierungen entfernen* in der Leiste |
| `Strg+S` überschreibt das Original | Bei geschwärzten Dokumenten wird eine **neue Datei** `…_geschwaerzt.pdf` vorgeschlagen; das Original wird nur nach ausdrücklicher Wahl überschrieben |
| – | Speichern, Verkleinert speichern, Passwortschutz und Seiten-Export fragen nach, wenn noch Markierungen offen sind (Vorgabe: Abbrechen) |

![Markierte Bereiche vor dem Anwenden](screenshots/schwaerzen.png)

---

## 2. Verwendete Bibliothek und Verfahren

- **Bibliothek:** PyMuPDF 1.28.2 (PDF-Engine MuPDF 1.28.2) mit ihrer eigenen Redaction-Funktion `Page.apply_redactions`. Es gibt keine neuen Abhängigkeiten.
- **Verfahren** pro Seite (`security.redact_rects`):
  1. Textfeld-Daten des PDF Editors, Anmerkungen, Kommentare, Formularfelder und Links, die eine Fläche berühren, werden gelöscht.
  2. Erster MuPDF-Durchgang mit `PDF_REDACT_TEXT_REMOVE`, `PDF_REDACT_IMAGE_PIXELS` und `PDF_REDACT_LINE_ART_REMOVE_IF_COVERED`. Er entfernt jedes Zeichen in der Fläche (auch unsichtbar, OCR-Schicht, ausgeblendete Ebenen, verschachtelte Objekte), ersetzt die Bildpixel in den Bilddaten (auch in der Transparenzmaske) und löscht ganz überdeckte Vektorgrafiken.
  3. Zweiter Durchgang, nur falls nötig, mit `PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED`. Komplexe Vektorgrafiken (Kurven, Linienzüge), die über die Fläche hinausragen, werden ganz entfernt, weil ihr Verlauf sonst unter der schwarzen Fläche in der Datei bliebe. Einfache Formen (Rechtecke, waagrechte/senkrechte Linien) werden danach neu gezeichnet.
  4. Versteckte und alternative Darstellungen der Seite werden entfernt: `/ActualText`, `/Alt` und `/E` (Inhaltsströme und Strukturbaum), `/PieceInfo`, `/Thumb`, seiteneigene XMP-Daten sowie `/Alternates` und `/OPI` von Bildern.
  5. Erst danach zeichnet MuPDF die schwarze Fläche als festen Seiteninhalt.
  6. `verify_redaction` prüft die Seite. Bei jedem Problem wird die **gesamte** Schwärzung (alle Seiten) zurückgenommen und gewarnt.
- **Speichern:** Die Datei wird vollständig neu geschrieben (`garbage=4`, `clean`, `deflate`, nie inkrementell) und als Zwischendatei geprüft. Die Prüfung umfasst genau eine Revision, keine nicht referenzierten Objekte, die Rohdaten und alle entpackten Datenströme (auch UTF-16), die Bild-Prüfsummen und die Gesamtprüfung aller versteckten Bereiche. Erst dann ersetzt sie die Zieldatei.

---

## 3. Geänderte Dateien und Funktionen

| Datei | Funktionen |
|---|---|
| `security.py` | **Neu:** `redaction_marks`, `add_mark`, `suspend_marks`, `restore_marks` (Markierungen), `RedactionResult`, `_complex_paths`, `_simple_drawing`, `_redraw_simple` (Vektorgrafiken), `_image_digests` (Bildnachweis), `_page_xobjects`, `alt_texts_in_page`, `_struct_elems`, `strip_hidden_alternatives` (versteckte Darstellungen), `_chars_inside` (Zeichenprüfung), `file_structure_problems` (Revisionen, nicht referenzierte Objekte), `raw_occurrences` (Rohdaten/Datenströme), `_attachment_texts`, `searchable_extras` (Anhänge, Alternativtexte). **Erweitert:** `redact_rects` (zweiter Durchgang, versteckte Darstellungen), `verify_redaction` (Zeichen, Vektorgrafiken, Bilder, Alternativtexte, Vorschaubild), `hidden_occurrences` und `redaction_audit` (Alternativtexte, Strukturbaum, Anhang-Inhalte), `purge_term` (Alternativtexte, private Daten, Anhänge), `sanitize` (wendet Markierungen nie an; Anhang-Anmerkungen ganz entfernen) |
| `pdf_editor.py` | **Neu:** `mark_redaction`, `apply_redaction_marks`, `remove_mark_at`, `clear_redaction_marks`, `_resolve_pending_marks`, `mark_count`/`marks`/`all_marks`, `_build_mark_banner` (Hinweisleiste), `PdfView.draw_marks` (Vorschau), `_file_problems`. **Geändert:** `redact_all_hits` (zuerst markieren), `save`/`save_as` (neue Datei vorschlagen), `save_compressed`, `protect_dialog`, `extract_pages` (offene Markierungen), `edit_text_at` (wendet Markierungen nicht mit an), `_redaction_verifier`, `_after_redacted_save` (Bericht), Rückgängig-Zustand, Tooltip, Rechtsklick-Menü, Tastenkürzel-Liste. `APP_VERSION = "1.9.0"` |
| `boxes.py` | `data_text`: durchsucht nur den Inhalt der Textfeld-Daten, nicht die Namen der Einstellungen (vorher war z. B. das Wort «Text» immer ein Fund) |
| `tests/redaction_test.py` | **neu**, 65 Prüfungen |
| `tests/hardening_test.py`, `tests/function_test.py`, `tests/run_all.py` | an den neuen Ablauf angepasst |
| `README.md`, `DOKUMENTATION.md`, `docs/screenshots/schwaerzen.png` | Dokumentation |

---

## 4. Durchgeführte Sicherheitstests

`tests/redaction_test.py` erzeugt eine Test-PDF, in der jeder Bereich ein eigenes Geheimnis enthält:

| Inhalt | Umsetzung in der Test-PDF |
|---|---|
| Normaler Text | Text im Seiteninhalt |
| Text in Bildern | Bild mit gerendertem Text (nur Pixel), ragt teilweise aus der Fläche |
| OCR-Textebene | gescanntes Bild + unsichtbarer Text darüber |
| Unsichtbarer Text | Text mit Darstellungsmodus 3 und weisser Text |
| Vektorgrafiken | Kurve («Unterschrift»), die über die Fläche hinausragt, + gefülltes Rechteck |
| Kommentare und Anmerkungen | Notiz und Freitext-Kommentar |
| Formularfelder | Textfeld mit Wert, dazu ein Link mit Geheimnis in der Adresse |
| Metadaten | Titel und Lesezeichen mit dem Geheimnis aus dem Text |
| Mehrere überlagerte Ebenen | Text **unter** einem deckenden Bild; Text in einer **ausgeblendeten** Ebene |
| Alternative Darstellungen | `/ActualText` im Inhaltsstrom, `/Alt` im Strukturbaum, `/PieceInfo`, Seiten-Vorschaubild |
| Transparenzmaske | Geheimnis steckt in der Maske eines Bildes |
| Geteiltes Bild | dasselbe Bild auf Seite 2 (dort nicht geschwärzt) |
| Frühere Revision | Geheimnis nur noch in einer alten Dateifassung (inkrementelle Speicherung) |

Danach wird die **gespeicherte** Datei wie von einem Angreifer untersucht:
- Text kopieren (ganzer Seitentext) und mit der Suche suchen
- Text mit **pdftotext** auslesen (ein anderes PDF-Programm)
- alle Objekte und alle entpackten Datenströme durchsuchen, roh und als UTF-16
- Bilder mit **pdfimages** extrahieren und mit den Bilddaten vergleichen
- Anmerkungen und Formularfelder untersuchen
- Metadaten und Lesezeichen prüfen
- Revisionen und nicht referenzierte Objekte suchen; Strukturprüfung mit **qpdf --check**

Dazu kommen der Bedienablauf (Markieren, Vorschau, Bestätigung abgelehnt, Speichern mit offenen Markierungen, Rückgängig, Anwenden, neue Datei, Original unverändert), *Alle Suchtreffer schwärzen* (Begriff auch in Notiz, Metadaten, Lesezeichen und Anhang) und Fehlerfälle (fehlgeschlagene Prüfung, beschädigte PDF).

---

## 5. Testergebnisse

| Testdatei | Ergebnis |
|---|---|
| `redaction_test.py` (neu) | **65/65** |
| `hardening_test.py` | 60/60 |
| `security_test.py` | 39/39 |
| `function_test.py` | 28/28 |
| `pages_test.py` | 19/19 |
| `boxes_test.py` | 38/38 |
| `objects_test.py` | 55/55 |
| **Gesamt** | **304/304 – alle bestanden** |

Getestet unter Linux (offscreen) mit PyMuPDF 1.28.2 und PySide6 6.12.0, nur mit erzeugten Testdateien. pdftotext, pdfimages und qpdf sind externe Prüfwerkzeuge (Poppler, qpdf). Fehlen sie, z. B. unter Windows, werden die drei Prüfungen damit übersprungen und gemeldet; alle anderen laufen trotzdem.

**Während der Tests gefundene und behobene Fehler:**
- Die Revisionsprüfung meldete fälschlich «frühere Fassungen», sobald die PDF Lesezeichen hatte (Lesezeichen enthalten ebenfalls `/Prev`). Geprüft wird jetzt nur noch der Trailer bzw. Querverweis-Strom.
- Die Restprüfung fand das Wort «Text» in jedem Textfeld, weil sie die Einstellungsnamen mit durchsuchte. Sie durchsucht jetzt nur noch den Inhalt.

Keine Tests sind fehlgeschlagen.

---

## 6. Nachweis: keine blossen schwarzen Überlagerungen mehr

- Im ganzen Programm wird nicht mehr nur überdeckt. Es gibt keine Schwärzung per Rechteck-Anmerkung, Bild oder Form – jede Fläche läuft durch `security.redact_rects`.
- Nach dem Anwenden ist keine Schwärzungs-Anmerkung mehr vorhanden (getestet).
- **Test «ohne schwarze Flächen»:** Der Test entfernt in der gespeicherten Datei alle schwarzen Schwärzungsflächen aus dem Seiteninhalt. Danach gilt:
  - Im Textbereich ist **kein einziger dunkler Pixel** mehr (keine Glyphen).
  - Im Bildbereich sind die Bilddaten einfarbig.
  - Kein Geheimnis ist lesbar.

  Der Schutz hängt also nicht an der schwarzen Fläche.
- In den extrahierten Bildern kommt kein Originalbild aus einer geschwärzten Fläche mehr vor (Prüfsummenvergleich).
- Die gespeicherte Datei hat genau eine Revision, und es gibt keine nicht referenzierten Objekte.

---

## 7. Noch bestehende Einschränkungen

- **Nur die markierte Fläche** wird geschwärzt. Steht derselbe Inhalt anderswo, muss er ebenfalls markiert werden; dafür gibt es *Alle Suchtreffer schwärzen*.
- **Text in Bildern ausserhalb der Fläche** und Text in Scans wird von *Alle Suchtreffer schwärzen* und der Restprüfung nicht gefunden, weil es keine Texterkennung gibt. In der Fläche selbst werden die Pixel entfernt.
- **Komplexe Grafiken**, die über die Fläche hinausragen, verschwinden ganz, also auch ausserhalb der Fläche. Neu gezeichnete einfache Formen liegen hinter dem Text.
- **Barrierefreiheit:** Alternativtexte und Strukturbaum-Texte der geschwärzten Seiten werden entfernt.
- **Schriften** werden nicht neu aufgebaut. Eine eingebettete Teilschrift kann noch verraten, *welche Buchstaben* vorkamen, aber nicht den Text.
- **Anhänge in Binärformaten** lassen sich nicht durchsuchen und werden als «nicht geprüft» gemeldet; vor der Weitergabe mit *Dokument bereinigen* entfernen.
- **Kurze Wörter** (unter 4 Zeichen) werden ausserhalb der Fläche nicht einzeln gesucht; in der Fläche selbst wird jedes Zeichen geprüft.
- **Bis zum Speichern** hält der Rückgängig-Verlauf den Originalinhalt im Arbeitsspeicher. Nach dem Speichern wird er gelöscht.
- Getestet wurde unter Linux. Ein Testlauf unter Windows (`tests\run_all.py`) wird vor der Weitergabe empfohlen, bei sehr vertraulichen Dokumenten zusätzlich die Kontrolle in einem anderen PDF-Programm.

---

## 8. Update

Programm-Update wie gewohnt: neues Setup erstellen (`build.bat`) und ausführen – die installierte Version wird ersetzt. Es gibt keine neuen Speicherorte, keine Netzwerkzugriffe und keine neuen Abhängigkeiten.
