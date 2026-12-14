# Changelog PDF Editor

Ältere Versionen: `docs/AENDERUNGEN_*.md`.

## 2.0.2 – 08.12.2026 (Sicherheitsüberarbeitung, **nicht** als Release freigegeben)

Details: `SECURITY_AUDIT.md`, `SECURITY_FIXES.md`. Keine Abhängigkeit geändert.

### Bedienung
- **«T+ Text» schreibt direkt auf der Seite** – wie in Adobe Acrobat, ohne Dialog: klicken, tippen; Enter = neue Zeile, Klick daneben oder Esc = fertig, Strg+B/Strg+I = fett/kursiv. Das Eingabefeld folgt Zoom und Bildlauf. Schrift, Grösse und Farbe weiterhin per Doppelklick auf das Feld. Leer gelassen = kein Feld. Rückgängig entfernt es in einem Schritt.
- **Textfelder und Formeln kopieren und einfügen** mit Strg+C / Strg+V: gleiche Seite um 12 pt versetzt, andere Seite an gleicher Stelle, auch zwischen Fenstern. Ein neu angelegtes Feld ist gleich ausgewählt, Strg+C wirkt also sofort.
- Während der Direkteingabe gehören die Tasten dem Eingabefeld (Strg+B löst nicht mehr «Lesezeichen hinzufügen» aus, Buchstaben schalten kein Werkzeug um).

### Sicherheit
- **Geschützte Ansicht** für PDFs unbekannter Herkunft (Internet-Markierung von Windows, Netzwerk-/Temp-/Anhang-Ordner, aktive Inhalte, Einstellung «Alle PDFs in geschützter Ansicht öffnen»): nur lesen, bis «Bearbeitung aktivieren» geklickt wird. (S2-07)
- **Speichern:** Die geprüfte Zwischendatei kann nicht mehr ausgetauscht werden – Windows: exklusiver Handle, Ersetzen über den Handle; Linux/macOS: privater Unterordner. Das Original bleibt bei jedem Fehler unverändert. (S2-02)
- **Textfelder (`boxes.py`):** Inhaltsströme nur noch begrenzt entpackt (höchstens 64 MB je Seite). (S2-01)
- **Aktive Inhalte:** unbekannte Aktionsarten und XFA-Formulare werden gemeldet, als «Nicht vollständig überprüft» angezeigt und beim Bereinigen entfernt. (S2-06)
- **Schwärzungsbericht:** Begriff-Schwärzung in Dateien mit Bildern heisst jetzt «nicht verifizierbar» (Text in Bildern ist ohne OCR nicht prüfbar) statt «verifiziert». (S2-09)
- **PDF-Dienst:** harte CPU-Obergrenze (50 %) im Job-Objekt, aussen und innen geprüft; LPAC eingebaut, standardmässig aus. (S2-03, S2-04)
- **Neustart-/Herunterfahren-Schutz nachgewiesen:** Eine bösartige PDF kann den Rechner aus dem isolierten Dienst nicht neu starten – das Dienst-Token hat kein Shutdown-Privileg und Kindprozesse (`shutdown.exe`) sind gesperrt. Neue inneren Prüfungen im Selbsttest/`--sandbox-diagnose` und Test `tests/reboot_resistance_test.py` (ohne je eine Herunterfahren-Funktion aufzurufen).
- **Oberfläche:** keine DLLs von Netzwerkpfaden oder mit niedriger Integritätsstufe. (S2-08)
- **Deinstallation:** Persönliche Daten nur nach ausdrücklicher Zustimmung; stille Deinstallation löscht sie nicht mehr. (S2-05)
- **CVE-Prüfung:** KI-gestützte Bewertungen blockieren `--release`, bis der Inhaber sie mit `owner_confirmed` bestätigt; OSV-2026-962 (HarfBuzz) bewertet. (S2-10, S2-11)

### Tests
- Neu: `tests/v202_test.py` (60 Prüfungen, 3 nur unter Windows), `tests/textinline_test.py` (28 Prüfungen: Direkteingabe, Kopieren/Einfügen), `tests/reboot_resistance_test.py` (6 Prüfungen: kein Neustart aus dem Dienst).
- Neu: `tests/editing_regression_test.py` (16 Prüfungen: eigene PDFs bleiben nach allen Sicherheitsänderungen voll bearbeitbar – die geschützte Ansicht springt bei lokalen Dokumenten nicht an).
- Linux-Gesamtlauf 789/791 bestanden, 5 übersprungen (die 2 Fehlschläge betreffen nur die nicht installierte gehärtete Engine in der Prüfumgebung). Die unveränderte 2.0.1 läuft in derselben Umgebung mit 654/656. Angepasst (nie abgeschwächt): `streams_test`, `security_test`, `architecture_test`, `qt_test`, `deps_test`, `testsupport`.

### Bekannt / offen
- Windows-11-Validierung von 2.0.2 (Testplan `SECURITY_TESTPLAN_WINDOWS.md`), vollständige Online-CVE-Prüfung, Bestätigung der KI-Bewertungen durch den Inhaber, PySide6 6.12.1, Engine ohne XPS/SVG/CBZ-Leser, OCR.
