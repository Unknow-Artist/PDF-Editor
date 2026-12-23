# Sicherheitsprüfung PDF Editor 2.1.2 – Phase 3: PDF-Verarbeitung

Stand 22.12.2026 · Status: **NICHT FREIGEGEBEN** · Nichts veröffentlicht.

Phase 3 prüft alle Pfade, über die manipulierte PDFs wirken können. Der größte Teil der Abdeckung stammt aus den Tests von 2.1.0 bis 2.1.2; in dieser Phase wurde die Lücke bei Ressourcenerschöpfung durch Seiteninhalt geschlossen (neue Tests). Es wurden **keine neuen Sicherheitslücken im Produktcode gefunden und keine Produktcode-Änderungen vorgenommen**. Der Auftrag von Phase 3 ist am Ende abgeschnitten («Neue Tests»); der Bericht deckt die Punkte 1–7 ab.

Alle PDF-Tests laufen mit selbst erzeugten Dateien gegen den **echten, sandboxed PDF-Dienst** (Windows-AppContainer). Es wurde keine fremde oder verdächtige Datei geöffnet. Eine Windows-VM wurde nicht verwendet (siehe Einschränkungen).

## 1. Geprüfte Komponenten und Ergebnis

| Bereich | Wie geprüft | Ergebnis |
|---|---|---|
| Fehlerhafte Struktur, defekte Objektverweise, falsche Seitenzahl, Seitenbaum im Kreis, 2000 Ebenen | `malicious_pdf_test`, `hardening_test` (echter Dienst) | abgelehnt mit Meldung, kein Absturz, kein Hänger |
| Abgeschnittene Datei, Zufallsbytes mit PDF-Kopf | `malicious_pdf_test` | kein Absturz; abgeschnittene Datei wird repariert und geöffnet (MuPDF), Zufallsbytes abgelehnt |
| Manipulierte Filterketten (500 Stufen), doppelte Schlüssel | `malicious_pdf_test`, `streams_test` (`MAX_FILTER_CHAIN = 8`) | abgelehnt |
| Dekompressionsbombe (200 MB aus 199 KB), Grenzen für Datenströme | `malicious_pdf_test`, `streams_test` | Öffnen in 2.9 s; Grenzen `MAX_STREAM_DECODE`, `MAX_SCAN_STREAM` wirken |
| Manipulierte Schriften (Zufallsbytes, Pfad im Namen, riesige Masse) | `malicious_pdf_test` | kein Absturz, kein Hänger (ob der Pfad im Namen ausgewertet wird, prüft dieser Test nicht) |
| Bilder mit 10 Mrd. angegebenen Pixeln, kaputtes JPEG | `malicious_pdf_test`, `streams_test` (`MAX_IMAGE_PIXELS`) | kein Absturz |
| Aktive Inhalte: JavaScript, OpenAction, AA, Launch, URI, SubmitForm, ImportData, GoToR, RichMedia, XFA, `/Next`-Ketten, verschachtelte Aktionen | `malicious_pdf_test` A, `v212_test` A, `v202_test` | werden erkannt und beim Bereinigen entfernt (**Berichtigung Phase 7:** RichMedia/3D/Screen/Movie/Sound-Anmerkungen blieben bis dahin stehen, N-1, inzwischen behoben); nicht auswertbare Fälle gelten als «Unbekannte Aktion» (nicht vollständig überprüft) |
| Eingebettete Dateien (Pfad im Namen, verschachtelte PDF mit JavaScript) | `malicious_pdf_test`, `redaction_test`, `v212_test` A (B8) | durchsucht mit Grenzen; nicht lesbare oder nicht durchsuchbare Stellen werden gemeldet |
| Extrem viele Textfragmente (60 000) | `malicious_pdf_test`, `textblocks_perf_test` | 2.3 s |
| Formulare mit Selbstverweisen, riesigen Werten, Skripten | `malicious_pdf_test` | abgelehnt mit Meldung |
| JavaScript-Engine | `deps_test`, Selbsttest | im Programm nicht eingebaut |
| Netzwerk, Dateizugriff, Prozessstart aus dem Dienst | `architecture_test`, `security_test` F, `hardening_test` | gesperrt (Windows: AppContainer, Job-Objekt, Audit-Hook) |

**Welche aktiven Inhalte werden wie behandelt:** blockiert wird jede Ausführung, weil die Engine ohne JavaScript gebaut ist und der Dienst weder Netzwerk noch Prozessstart hat. Erkannt wird alles in `engine.active_content()`. Bereinigt wird auf Wunsch mit `remove_active_content()`; danach prüft eine Restprüfung unabhängig nach, und was übrig bleibt, wird als «nicht bestätigt» gemeldet. Das Verhalten beim Anklicken von Links (URI) wurde in dieser Phase nicht neu geprüft.

## 2. Neu in dieser Phase: Ressourcenerschöpfung durch Seiteninhalt

Bisher nicht getestet (Lücke im Prüfstand, nicht im Produkt):

| Neuer Test (`tests/malicious_pdf_test.py`) | Ergebnis (echter Dienst, Windows 11) |
|---|---|
| 500 000 Pfadsegmente in einem Strich (komplexe Vektorgrafik) | geöffnet, gerendert, exportiert in 4.7 s |
| 3000 verschachtelte Form-XObjects im Kreis | abgelehnt (`FzErrorLimit`) in 0.0 s |
| 5000 Schriften im Ressourcenwörterbuch | geöffnet und gerendert |
| 20 000 Bildverwendungen | in 0.4 s |
| 1 Mio. `q` ohne `Q` und 200 000 verschachtelte Arrays | abgelehnt (`FzErrorLimit`) in 0.0 s |

Für alle: kein Absturz, kein Hänger, Dienst danach weiter benutzbar, alle inneren Sandbox-Prüfungen weiter bestanden. `malicious_pdf_test`: **43/43 bestanden** (vorher 35; die acht neuen Prüfungen gehören zu diesen fünf Fällen).

**Beobachtung (niedrig, Bedienung, kein Sicherheitsmangel):** Die abgelehnten Fälle zeigen «Interner Fehler im PDF-Dienst (FzErrorLimit)» statt einer verständlichen Meldung wie «PDF zu komplex». Die Datei wird sicher abgelehnt, nur der Text ist unschön. Nicht geändert (offen).

## 3. Grenzen (vorhanden, `limits.py`)

Dateigrösse 512 MB (Rückfrage ab 200 MB), Seiten 10 000 (Rückfrage ab 3000), Objekte 5 Mio., Renderfläche 40 Mio. Pixel, Bildauflösung 100 Megapixel, Anmerkungen 2000 pro Seite, eingebettete Dateien 1000, Filterkette 8, Datenstrom beim Bearbeiten 64 MB, Zeitlimit je Anfrage, Windows-Dienst 4096 MB Speicher und 50 % CPU hart, Linux zusätzlich cgroup v2 und RLIMITs. Tests: `streams_test` (u. a. `MAX_PAGES`, `MAX_OBJECTS`, Seitenzahl-Grenze mit Rückfrage), `malicious_pdf_test`, `hardening_test`.

Nicht einzeln belastet: 10 000 Seiten und 5 Mio. Objekte jeweils an der Obergrenze (Prüfung der Grenzlogik mit herabgesetzten Werten in `streams_test`, nicht mit realen Maximalgrössen).

## 4. Schwärzung

Vorhanden und getestet (`redaction_test` 65/65, `textredact_test` 42/42, `review_test` 42/42, `hardening_test`, `security_test`):

- Text wird aus dem Inhalt **entfernt**, nicht nur überdeckt; Text in Bildern, OCR-Schicht, unsichtbarer Text (Rendermodus 3), weisser Text, Text unter einem Bild, Text in ausgeblendeter Ebene, Vektorgrafiken.
- Kommentare, Anmerkungen, Formularfelder, Links, Lesezeichen, Metadaten und XMP, Alternativtexte, Strukturbaum, Anhänge (auch verschachtelte PDFs) werden bereinigt und in einer unabhängigen Endprüfung erneut gesucht (Text, Notizen, Metadaten, Lesezeichen, Anhang, gross/klein).
- Der Rückgängig-Verlauf wird nach dem Speichern gelöscht (er enthielte den Originalinhalt). Der Rückgängig-Speicher ist begrenzt (768 MB).
- Fehler beim Schreiben hinterlassen keine temporären Dateien (`security_test`).
- Was nicht entfernt werden kann oder nicht prüfbar ist (Binärformat-Anhänge, nicht lesbare Objekte), wird als «nicht geprüft» gemeldet, nie als erfolgreich.

Unterscheidung: «Markieren» ist nur eine Vormerkung, erst die bestätigte Schwärzung entfernt die Daten; die Endprüfung belegt das mit Suchbegriffen.

Grenzen der Aussage: Die Prüfung sucht in den **bekannten** Orten und in der Bild- und Textebene. Sie kann nicht beweisen, dass eine Information in keiner denkbaren Struktur steckt; unbekannte Ablageorte wären als «nicht vollständig überprüft» zu melden. Dateisystem-Reste ausserhalb des Programms (Auslagerungsdatei, Dateisystem-Journal, frühere Dateiversionen, Sicherungskopien) liegen ausserhalb der Kontrolle des Programms. Beim Speichern in dieselbe Datei können ältere Fassungen im Dateisystem bestehen bleiben.

## 5. Sicherheitsgrenzen und Fehlerverhalten

- Alle PDF-Operationen laufen im Dienst; die Oberfläche lädt die Engine nicht (Selbsttest: «Oberfläche: PDF-Engine nicht geladen»).
- Fehler → Abbruch: Startfehler, nicht bestätigte Sandbox, ungültige oder doppelte Antworten, Absturz und Hänger des Dienstes führen zu Ablehnung der Datei, Programm läuft weiter, kein Erfolg wird gemeldet (`hardening_test`, `architecture_test`).
- Nicht vollständig prüfbare Dateien: Statuswerte «geprüft», «nicht vollständig überprüfbar», «abgelehnt», «technischer Fehler» sind getrennt; Unbekanntes zählt nie als sicher (B4, B8, B9).

## 6. Tests und Ergebnisse

- Neu: 5 Fälle (8 Prüfungen) in `tests/malicious_pdf_test.py`. Ergebnis **43/43 bestanden**.
- Nicht erneut ausgeführt in dieser Phase: die übrige Suite. Es wurde nur eine Testdatei ergänzt, kein Produktcode geändert. Der letzte vollständige Lauf (936/936, 12 übersprungen) stammt vom Stand vor dieser Ergänzung. Die Datei wurde einzeln ausgeführt.
- Normale PDFs, grosse PDFs, fehlerhafte PDFs, aktive Inhalte, Anhänge, verschachtelte Aktionen, Kreise, viele Textblöcke und manipulierte Schriften/Bilder sind abgedeckt (Abschnitt 1).

## 7. Nicht durchgeführt und offene Risiken

- **Keine isolierte VM:** Die Tests laufen mit selbst erzeugten Dateien im AppContainer-Dienst auf dem Entwicklungsrechner.
- **Kein Fuzzing:** Es wurde nicht systematisch mit Fuzzern (z. B. Mutation realer PDFs, libFuzzer/AFL) gegen MuPDF, FreeType, OpenJPEG, jbig2dec gearbeitet. Die Tests sind gezielt konstruierte Fälle, keine Abdeckungsmessung. Ein unbekannter Speicherfehler in einer nativen Bibliothek bleibt möglich; dagegen schützen Sandbox, Speicher- und CPU-Grenzen, aber nicht die Sandbox-Härtung allein (LPAC ist nicht aktiv, siehe Phase 1).
- **Farbprofile (ICC):** Keine eigenen Tests mit manipulierten ICC-Profilen. Ob und wie MuPDF sie auswertet und ob dabei eine native Bibliothek erreichbar ist, wurde nicht untersucht.
- **Linux, NixOS, aarch64:** Für 2.1.2 nicht ausgeführt (siehe `SECURITY_AUDIT_2.1.2_FINAL.md`).
- **Obergrenzen mit realen Maximalgrössen** (10 000 Seiten, 5 Mio. Objekte, 512 MB) nicht belastet.
- Meldungstext «Interner Fehler … FzErrorLimit» bei zu komplexen Dateien (siehe §2).
- Alle offenen Punkte aus Phase 1 und 2 bestehen weiter (LPAC, Linux-Laufzeittests, 16 CVE-Bestätigungen).

Das ist keine Aussage, dass PDFs im Editor «sicher» sind. Gezielt konstruierte Angriffe auf Windows werden abgewiesen oder begrenzt; unbekannte Fehler in nativen Bibliotheken sind nicht ausgeschlossen.
