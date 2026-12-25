# PDF Editor 2.2.0 – Release Notes (VORABVERSION, nicht freigegeben)

> **Status: VORABVERSION – NICHT FREIGEGEBEN.** Diese Version ist zum Ausprobieren der neuen Oberfläche gedacht, nicht für den produktiven Einsatz mit vertraulichen Dokumenten. Das Setup ist **nicht signiert**, die **Sicherheitsfreigabe ist offen**. Alles, was hier steht, ist durch Tests belegt oder ausdrücklich als offen gekennzeichnet.

## Was neu ist

**Oberfläche**
- **Sieben Oberflächen** zur Auswahl (Ansicht → Oberfläche, Einstellungen mit Strg+,): Klassisch, Zwei Werkzeugleisten oben, Büro-Leiste, Werkzeugleiste links + Eigenschaften, Kompakt, Pillen – Limette, Pillen – Rosa. Jede hell und dunkel. Die Wahl wird gespeichert.
- **Suche in der Leiste:** Das Suchfeld öffnet an Ort und Stelle; nach einem Treffer steht der Cursor wieder im Dokument.
- **Verkleinern:** Passen nicht mehr alle Werkzeuge in die Leiste, erscheint am rechten Ende das Menü «⋯» (das aktive Werkzeug bleibt sichtbar). In den Pillen-Designs weichen Zoom und Farbe aus, der Dateiname wird mit «…» gekürzt. Mindestbreite und -höhe des Fensters richten sich nach dem Inhalt.
- **Werkzeugleiste links + Eigenschaften:** Das Dokument bleibt mindestens 400 px breit; Eigenschaften und Seitenleiste klappen bei Platzmangel selbst ein (Pfeil holt sie zurück) und kommen bei genug Platz wieder. Was du selbst ausgeblendet hast, bleibt aus.
- **Englisch** als zweite Sprache (Einstellungen → Sprache, gilt nach Neustart), auch im Schwärzungsbericht und in der Sicherheitsanzeige.
- Neues Programm-Logo, Formeln mit Matrizen, Akzenten, Fett und `\mathbb`.

**Korrekturen in dieser Vorabversion**
- Werkzeugleiste links: Im Eigenschaften-Bereich ist «Seite 1 / 2» bzw. «Seite 120 / 250» immer ganz sichtbar.
- Schwärzungsbericht: in der englischen Oberfläche sind alle Zeilen englisch (auch die mit Zahlen und die Warnfälle); der deutsche Text ist unverändert.
- Statusleiste «Geprüft» / «Verified» und die Warnfarben haben in allen sieben Oberflächen, hell und dunkel, mindestens 4,5:1 Kontrast.
- Seitenleiste: Die aktive Seite ist nach dem Wechsel der Oberfläche sofort markiert und wird beim Scrollen nicht mehr abgeschnitten gezeichnet.
- Englisch: «Untitled» statt «Unbenannt» in der Titelleiste und in den Meldungen.
- Direkt eingegebener Text springt beim Beenden der Eingabe nicht mehr (Abweichung höchstens 1 px bei 100 % und 200 % Zoom; vorher 3 pt mal Zoom).
- Englische Oberfläche: Schriftliste «Sans serif (Arial)», Knöpfe B/I, Dateivorschlag «Document.pdf». Deutsch und die gespeicherten Schriftnamen sind unverändert.
- Text bearbeiten: Ein einzeiliger Text, der länger wird, wächst nach rechts mit (bis zum Seitenrand oder 4 pt vor dem nächsten Text, Bild oder der nächsten Anmerkung in derselben Zeile) und bricht erst dann um. Mehrzeilige Absätze behalten ihre Breite. Linien und Rahmen werden dabei nicht als Hindernis erkannt.
- **Datenverlust behoben:** Wurde ein eingefügtes Bild teilweise geschwärzt und danach «Dokument bereinigen» (Standardoptionen) ausgeführt, verschwand das ganze Bild, auch in der gespeicherten Datei. Ursache war das Entfernen leerer («null») Schlüssel in `engine.py`, das bei Objekten mit Datenstrom den Datenstrom verwarf (an MuPDF 1.28.7 nachgewiesen). Der Datenstrom bleibt jetzt erhalten; geht er doch verloren, bricht die Bereinigung ab. Geprüft mit eingefügtem Bild, normalem PDF-Bild, Scan mit Texterkennungs-Schicht und Bild mit Transparenz (Pixel ausserhalb der Fläche unverändert, in der Fläche entfernt, nach Speichern und erneutem Öffnen).
- **Fehlalarm behoben:** Die Prüfung vor dem Speichern meldete das Originalbild einer geschwärzten Fläche als Rest, obwohl es beim Speichern wegfällt. Sie prüft jetzt eine so geschriebene Kopie; ein noch verwendetes Original wird weiter gemeldet. Die Endprüfung der gespeicherten Datei ist unverändert.
- Englisch: Die Rückfragen vor dem Speichern («Text box data», «Original image from redacted area», «Object 7») und die Meldung nach «Dokument bereinigen» sind vollständig übersetzt; Deutsch unverändert.
- «Text einfügen» (N): Neuer Text (Dialog und direktes Tippen) und im Dialog bearbeiteter Text läuft nicht mehr über Bilder oder den rechten Seitenrand hinaus, sondern wächst bis dorthin und bricht dann um; selbst gesetzte Zeilenumbrüche bleiben, auch auf gedrehten Seiten. Beim Tippen zeigt die Vorschau weiter eine Zeile, umbrochen wird beim Beenden der Eingabe.

## Geprüft (Windows 11, Quellcode-Stand dieser Version)

- Gesamte Testsuite `tests\run_all.py` unter Windows 11 mit der **gehärteten Engine** (MuPDF 1.28.7): **6064 Prüfungen bestanden, 0 fehlgeschlagen, 15 übersprungen** (übersprungene zählen nicht als bestanden; ganz übersprungen: `linux_sandbox_test`, `nixos_vm_test`, `wx_test`). Protokoll: `docs/nachweise/2.2.0/run_all-windows11-2026-12-25-nach-bildkorrekturen.log` (frühere Läufe liegen daneben: `run_all-windows11-2026-12-24.log` mit 5974 und `run_all-windows11-2026-12-24-nach-textkorrekturen.log` mit 6029 Prüfungen, jeweils vor den späteren Korrekturen). Die Tests laufen ohne sichtbares Fenster (Qt-Plattform «offscreen»).
- Zu jeder der sechs ersten Korrekturen gibt es einen Test (`tests/vorabversion_test.py`), zu den späteren Korrekturen je einen (`tests/schrift_textfeld_test.py`, `tests/ntext_umbruch_test.py`, `tests/bild_bereinigen_test.py`); alle schlagen ohne die Korrektur fehl. `tests/pill_test.py` wurde zusätzlich mit der echten Windows-Oberfläche bei 150 % Skalierung ausgeführt (221/221).

## Einschränkungen und offene Punkte (vor einer Veröffentlichung zu klären)

- **Nicht signiert:** Setup und Programme tragen keine Code-Signatur; Windows kann das Setup blockieren oder davor warnen. Echtheit nur über die SHA-256-Prüfsumme (`output\PDF-Editor-Setup-2.2.0.exe.sha256`).
- **Sicherheitsfreigabe offen:** Der Status in `RELEASE_CHECKLIST.md` bleibt **NICHT FREIGEGEBEN**. Die Sicherheitsnachweise von 2.1.2 gelten für diese Version nicht automatisch. Die Bestätigungen des Inhabers in `cve_review.json` (`owner_confirmed`) sind nicht gesetzt.
- Nicht erneut ausgeführt für 2.2.0: Linux- und NixOS-Pakete, Linux-Sandbox, W^X-Proben, Testpläne W-SBX/W-JOB/W-MIT/W-DLL/W-NET/W-SAVE/W-INST (Installation, Update, Deinstallation).
- **Nicht von Hand am Bildschirm geprüft** (nur Tests und Bildschirmfotos aus den Tests): Bedienung des installierten Programms, Windows-Skalierung 125 %, Mehrbildschirmbetrieb, Drucken.
- Bekannt, nicht geändert: In Limette und Rosa ist die Statusleiste ausgeblendet, die Sicherheitsanzeige «Geprüft» ist dort nicht sichtbar. Der Dateiname in der Titel-Pille kann in sehr schmalen Fenstern der Pillen-Designs abgeschnitten sein; die untere Pillen-Leiste ist unter etwa 800 px breiter als das Fenster.

## Prüfsummen

Das Setup liegt nach dem Bau in `output\`; die SHA-256-Prüfsumme steht in `output\PDF-Editor-Setup-2.2.0.exe.sha256`.
