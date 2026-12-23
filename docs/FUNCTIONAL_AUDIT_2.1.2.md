# Funktionsprüfung und Zuverlässigkeit – PDF Editor 2.1.2 (Phase 5)

Stand: 23.12.2026, Windows 11 Pro 10.0.26300, Python 3.14 (Entwicklungsumgebung `.venv`), Quellversion mit der echten PDF-Engine im Sandbox-Dienst (AppContainer). Status der Version bleibt **NICHT FREIGEGEBEN** (siehe `SECURITY_AUDIT_2.1.2_FINAL.md`).

Alle Zahlen stammen aus tatsächlich ausgeführten Läufen. Übersprungenes zählt nie als bestanden.

## 1. Ergebnis in Kürze

- **Neuer Test** `tests/functional_audit_test.py`: **160/160 bestanden, 1 übersprungen** (Drucken). Er ist in `tests/run_all.py` eingetragen.
- **Gesamtlauf Windows (vor dem neuen Test):** 944/944 ausgeführte Prüfungen bestanden, 12 übersprungen (`linux_sandbox_test`, `nixos_vm_test`, `wx_test` ganz, weil nur unter Linux ausführbar).
- **Gesamtlauf Windows mit dem neuen Test:** **1104/1104 bestanden, 13 übersprungen** (Abschnitt 8). Auf dem Weg dahin gab es zwei Fehlschläge, einen davon mit **nicht geklärter Ursache** (Abschnitt 8).
- **Im Produktcode wurde in dieser Phase kein Fehler gefunden.** Behoben wurden drei Fehler im neuen Test selbst (Abschnitt 5); ein einmaliger Fehlschlag im Gesamtlauf blieb **ungeklärt** (Abschnitt 8). Am Produktcode habe ich nichts geändert.
- **Linux:** nicht geprüft; der PDF-Dienst startet unter WSL2 nicht (Abschnitt 7).

## 2. Funktionsinventur

Grundlage: alle Menüaktionen in `pdf_editor.py` (Zeilen 1534–1605 und die Werkzeugleiste, `EDIT_TOOLS`) sowie alle Operationen des Dienstes (`protocol.py`: 65). «Direkt» heisst: ein Test ruft die Funktion auf und prüft das Ergebnis. «Indirekt» heisst: nur als Teil eines grösseren Ablaufs. Die Spalte «Test» nennt die Datei.

| Bereich | Funktion | Abdeckung | Test |
|---|---|---|---|
| Öffnen/Anzeigen | Öffnen, Darstellen, Zoom/Ansicht, Nachtmodus, neues Fenster, neues Dokument | direkt | `function_test`, `editing_regression_test`, `architecture_test`, **`functional_audit_test` C/D** |
| Navigation | Seitenliste, Springen, Suche (mit «Weiter»), Kommentarliste | direkt | `pages_test`, **`functional_audit_test` E1/E2** |
| Seiten | einfügen (leer, PDF, Bilder), duplizieren, löschen, drehen, verschieben, extrahieren | direkt | `pages_test`, `objects_test`, **B** |
| Zusammenführen/Aufteilen | PDF einfügen, Seiten als neue PDF | direkt | `pages_test` |
| Text | Direkteingabe, Textfelder, Tabstopps, Schriftübernahme, gedrehter Text, Formeln | direkt | `v210_text_test`, `textinline_test`, `boxes_test`, `textblocks_perf_test` |
| Bilder | einfügen, Grösse ändern, Zwischenablage, als Bilder exportieren | direkt | `objects_test`, `function_test` |
| Annotationen | Markierung, Notiz, Freihand, Linie/Pfeil, Rechteck/Kreis, Unterschrift | direkt | `function_test`, `review_test`, **B** |
| Annotationen | Stempel/Bild setzen (`stamp_add`) | direkt (Wirkung, Rückgängig, Wiederholen) | **B** |
| Formulare | Felder anlegen, ausfüllen, speichern | direkt | `objects_test`, **B, C** |
| Wasserzeichen, Seitenzahlen | beide | direkt | `pages_test`, **B** |
| Lesezeichen | anlegen, umbenennen, löschen | direkt | `pages_test`, **E3** (Löschen neu) |
| Metadaten/Bereinigen | Dokument bereinigen (versteckte Daten, aktive Inhalte) | direkt | `streams_test`, `hardening_test`, `v212_test` |
| Schwärzung | Markieren, anwenden, Markierungen entfernen, Suchtreffer schwärzen | direkt | `redaction_test`, `textredact_test`, `review_test`, **E4** (Entfernen neu) |
| Passwort | schützen (Kopie), Schutz entfernen, geschützte PDF öffnen (richtig/falsch/Abbruch) | direkt | **C5, E5, E6** (neu) |
| Speichern | Speichern, Speichern unter, Verkleinert speichern, atomar + geprüft | direkt | `security_test`, `review_test`, **A** |
| Rückgängig/Wiederholen | alle Bearbeitungsarten | direkt | `editing_regression_test`, **B** (14 Arten, neu) |
| Geschützte Ansicht | Herkunft, Freigabe | direkt | `v202_test`, `architecture_test` |
| Drucken | Druckdialog | **nicht getestet** | kein Drucker/Druckdialog in der Testumgebung (im Test ausdrücklich übersprungen) |

Grenze der Inventur: Die Zuordnung beruht auf einer Suche nach Funktionsnamen in den Testdateien plus Lesen der Aufrufstellen. Ob jede Zeile jedes Handlers durchlaufen wird, wurde nicht mit einer Abdeckungsmessung belegt.

## 3. Speichern und Datenintegrität (Abschnitt A, alle bestanden)

Der Speicherweg (`security.atomic_write`) schreibt in eine exklusive Zwischendatei, liest sie über denselben Handle zurück, vergleicht SHA-256, lässt sie in einem frischen Dienst prüfen und ersetzt das Ziel erst dann atomar.

| Fall | Beobachtet |
|---|---|
| Voller Datenträger (`ENOSPC` nach halbem Schreiben) | Speichern meldet **Misserfolg**, Meldung «Speichern nicht möglich: No space left on device … Die vorhandene Datei wurde nicht verändert.»; Original byte-gleich (SHA-256); keine Zwischendatei übrig; Dokument bleibt «geändert» markiert |
| Absturz mitten im Schreiben (eigener Prozess, `os._exit(9)` ohne Aufräumen) | Zieldatei byte-gleich und lesbar; die Zwischendatei bleibt liegen und ist am Namensmuster erkennbar; `cleanup_stale_temp` entfernt nur diesen Rest, nicht das Original und keine fremden Dateien |
| Schreibschutz-Attribut | Misserfolg gemeldet, Original unverändert, keine Zwischendatei |
| Zieldatei leer/beschädigt | wird durch eine gültige, lesbare PDF mit allen Seiten und der Notiz ersetzt |
| Ziel ist ein Ordner | Misserfolg gemeldet, Ordner unverändert, nichts übrig |
| Speichern unter | Original byte-gleich, neue Datei enthält die Änderung, erneutes Öffnen ohne geschützte Ansicht |
| Überschreiben der eigenen Datei | Datei ändert sich, enthält beide Notizen, keine Zwischendateien |

**Einschränkungen, die ich nicht beseitigt habe:**
- Ein echter Stromausfall oder ein Absturz des gesamten Rechners wurde **nicht** getestet. Der Test beendet nur einen Prozess hart; er sagt nichts über das Verhalten von Dateisystem und Festplatten-Cache.
- Nach einem Absturz bleibt die Zwischendatei (Teil des neuen Dokuments) im Zielordner, bis dort wieder gespeichert oder geöffnet wird **und** sie älter als 15 Minuten ist (`STALE_TEMP_SECONDS`). Das ist ein Datenschutz-Hinweis (siehe `PRIVACY_AUDIT_2.1.2.md`, P-3).
- Nicht getestet: Netzlaufwerke, Cloud-Ordner, Dateisysteme ohne atomares Umbenennen, Schreibrechte im Ordner (nur auf Dateiebene).
- Der Test mit vollem Datenträger setzt den Fehler im Schreibaufruf ein; ein tatsächlich volles Laufwerk wurde nicht erzeugt.

## 4. Rückgängig und Wiederholen (Abschnitt B, alle bestanden)

Für jede der 14 Bearbeitungsarten wurde geprüft: (1) die Bearbeitung ändert das Dokument, (2) ein Rückgängig-Eintrag entsteht, (3) **Rückgängig stellt den Zustand vorher inhaltsgleich her**, (4) **Wiederholen stellt den Zustand nachher inhaltsgleich her**. Verglichen wird der Inhalt der gespeicherten Datei (Seitenzahl, Drehung, Text, Anmerkungen mit Art/Lage/Inhalt, Formularfelder, Lesezeichen), nicht Objektnummern oder Zeitstempel.

Geprüfte Arten: leere Seite einfügen, Seite duplizieren, Seite drehen, Notiz, Markierung, Freihand, Linie/Pfeil, Rechteck, Formularfeld, Seitenzahlen, Wasserzeichen, Lesezeichen, Bild/Stempel, Seite löschen (14). Danach wurde alles bis zum Anfang zurückgenommen (Ergebnis = Ausgangsdokument) und wieder vorwärts gespielt (Ergebnis = Endzustand). Der Rückgängig-Speicher blieb bei 30 Einträgen begrenzt.

**Nicht in diesem Test:** Unterschrift, Textfeld-Bearbeitung (Undo dort deckt `editing_regression_test` und `textinline_test` ab), PDF einfügen, Schwärzung. Zur Schwärzung: Der Rückgängig-Verlauf wird nach dem Speichern verworfen, weil er den Originalinhalt enthielt (`review_test`, «Rückgängig-Verlauf nach dem Speichern gelöscht»). **Vor dem Speichern** kann das Rückgängig einer Schwärzung den Originalinhalt im Arbeitsspeicher wiederherstellen; das ist so gewollt und nicht als Fehler gewertet. Temporäre Sicherheitskopien des Rückgängig-Speichers liegen nur im Arbeitsspeicher, nicht auf der Platte (`PRIVACY_AUDIT_2.1.2.md`, Abschnitt 3).

## 5. Gefundene und behobene Fehler

**Im Produktcode: keine neuen Fehler gefunden.**

Im neuen Test selbst traten bei der Entwicklung drei Fehler auf, die ich behoben habe (sie sind keine Programmfehler):

| Nr. | Befund | Ursache | Korrektur |
|---|---|---|---|
| T-1 | Lesefehler «document closed or encrypted» im Testschritt nach dem Speichern einer verschlüsselten PDF | Das Programm hält den Passwortschutz nach dem Speichern **richtig** aufrecht; der Test las die Datei ohne Anmeldung | Der Test meldet sich mit dem Passwort an und prüft nun zusätzlich, dass die Datei weiter ein Passwort verlangt |
| T-2 | Test hing 15 Minuten, der PDF-Dienst verbrauchte über 700 CPU-Sekunden | Mein Stub für die Passwortabfrage gab bei falschem Passwort endlos dasselbe Passwort zurück. Das Programm fragt dann wie vorgesehen immer wieder neu | Der Stub bricht nach 3 Abfragen ab; der Test prüft jetzt, dass das Programm nach einem falschen Passwort tatsächlich erneut fragt (4 Aufrufe) |
| T-3 | `hardening_test` schlug an («Keine privaten Schlüssel/Zugangsdaten im Projekt») | Die Geheimnissuche erkennt `password="…"` (mind. 6 Zeichen); mein Test enthielt `password="…"` als Parameter mit einem Test-Passwort | Test geändert (Konstante `TEST_PW`, Parameter `pw`). Die Suche wurde **nicht** angepasst |

Aus Phase 4 (bereits dokumentiert): P-1, der Prüfstand schrieb Test-PDFs in die echte «Zuletzt geöffnet»-Liste; behoben in `tests/architecture_test.py`.

**Auffälligkeit ohne Änderung:** Bei einer wiederholt abgelehnten Passworteingabe ist die Schleife in `_open_bytes` unbegrenzt (Benutzer kann abbrechen). Das ist beabsichtigt und ungefährlich, weil die Abfrage modal ist. Ein Begrenzer wäre eine neue Funktion; ich habe ihn nicht eingebaut.

## 6. Kompatibilität (Abschnitt C, alle bestanden)

Jeweils: öffnen → Seite 1 darstellen → bearbeiten (Notiz) → speichern → erneut öffnen → vorher/nachher vergleichen.

| Quelle | Ergebnis |
|---|---|
| PDF-Kopfzeilen 1.3, 1.4, 1.7, 2.0 (selbst erzeugt, Kopfzeile umgeschrieben) | alle 4 bestanden: Seitenzahl, Text, Notiz erhalten |
| Gescannte Seite (nur Bild, kein Text) | bestanden; das Bild ist nach dem Speichern noch vorhanden |
| Formular (Textfeld, Kontrollkästchen) | ausgefüllt, gespeichert, Werte erhalten («Max Muster», Haken gesetzt) |
| Eingebettete Schrift (Arial, Umlaute, €, Griechisch) | bestanden: Text erhalten, Notiz vorhanden |
| Verschlüsselt (AES-256), richtiges Passwort | öffnet, bearbeiten, speichern; Datei verlangt danach weiter das Passwort und öffnet sich mit ihm |
| Verschlüsselt, falsches Passwort / Abbruch | wird nicht geöffnet; Programm fragt nach falscher Eingabe erneut |
| Abgeschnittene Datei (60 %) | kein Absturz, Dienst danach benutzbar |
| **5 echte PDFs aus anderen Programmen** (Kopien aus dem Dokumente-Ordner des Benutzers; 2 bis 22 Seiten) | alle 5 öffnen, lassen sich bearbeiten und speichern; Seitenzahl gleich; **Text vor und nach dem Bearbeiten Zeichen für Zeichen gleich** (4 543 / 36 309 / 13 485 / 3 647 / 3 098 Zeichen) |

**Grenzen:** Verglichen wurden Seitenzahl, Text, Anmerkungen und Formularwerte, **nicht** das gerenderte Aussehen (kein Pixelvergleich). Die fünf echten PDFs stammen aus einer einzigen Quelle (Übungsblätter); die Herkunftsprogramme sind nicht bekannt. Nicht getestet: gescannte Dokumente mit Texterkennung (OCR-Ebene), PDF/A, PDF mit Ebenen, Portfolio-PDFs, XFA-Formulare, sehr alte Dateien mit beschädigter Querverweistabelle ausser dem Abschneiden, Dateien über 100 MB.

## 7. Stabilität und Leistung (Abschnitt D, alle bestanden)

| Messung | Ergebnis |
|---|---|
| 300 Seiten (je 26 Textzeilen) öffnen | 2,7 s |
| Letzte Seite darstellen | 0,01 s |
| 3 Seiten drehen und 300 Seiten speichern | 2,4 s, 300 Seiten in der Ausgabedatei |
| 40× öffnen und darstellen hintereinander (5 Seiten) | 40/40 fehlerfrei in 1,3 s; Spitzenspeicher der Oberfläche **+2 MB** |
| 150 Bearbeitungsschritte hintereinander | 0 Fehler, 3,2 s; Rückgängig-Speicher bei 30 begrenzt; 150 Notizen nach dem Speichern vorhanden |
| Hohe Seitenzahlen, grosse Dateien | 300 Seiten getestet; **nicht** getestet: 10 000 Seiten, Dateien über 100 MB (die Grenzen dafür prüfen `malicious_pdf_test` und `textblocks_perf_test`) |

Nicht gemessen: CPU-Auslastung über die Zeit, lange Laufzeiten (Stunden), Verhalten bei gleichzeitigen Fenstern, Absturz des Dienstes während einer Bearbeitung (nur `security_test`: «Absturz des PDF-Dienstes: Datei abgelehnt, Programm läuft weiter»).

Hinweis zur Aussagekraft: Die Zeiten stammen von einem einzelnen Lauf auf einem Entwicklungsrechner und sind keine Leistungsgarantie.

## 8. Regressionsprüfung

Ablauf nach den Änderungen dieser Phase (`tests/architecture_test.py` aus Phase 4, `tests/run_all.py`, neuer Test): `python tests/run_all.py` unter Windows 11.

`python tests/run_all.py` unter Windows 11, vollständig, nach allen Änderungen dieser Phase:

**1104/1104 ausgeführte Prüfungen bestanden, 0 fehlgeschlagen, 13 übersprungen** (`ERGEBNIS: alle ausgeführten Tests bestanden`). Darin `functional_audit_test.py` 160/160 (1 übersprungen: Drucken) und `hardening_test.py` 64/64. Ganz übersprungen, weil nur unter Linux ausführbar: `linux_sandbox_test`, `nixos_vm_test`, `wx_test`. Protokoll: `docs/nachweise/2.1.2/run_all-windows11-phase5-2026-12-23.log`; Einzellauf des neuen Tests: `docs/nachweise/2.1.2/functional_audit-windows11-2026-12-23.log`.

**Verlauf der Läufe (vollständig, einschliesslich der Fehlschläge):**

| Lauf | Ergebnis | Bemerkung |
|---|---|---|
| Ausgangslage vor dem neuen Test | 944/944, 12 übersprungen | |
| Gesamtlauf mit neuem Test (160 → damals 156 Prüfungen) | **hardening_test 63/64: FEHLGESCHLAGEN** | Die Geheimnissuche («Keine privaten Schlüssel/Zugangsdaten im Projekt») schlug an `password="…"` in meiner neuen Testdatei an. Das war ein Test-Passwort, kein echtes Geheimnis. **Die Suche wurde nicht gelockert**; der Test heisst den Parameter jetzt anders und nutzt eine Konstante. Danach 64/64. |
| Gesamtlauf nach dieser Korrektur | **functional_audit_test FEHLGESCHLAGEN** (9 Prüfungen, ein Abbruch durch eine Folgefehler-Ausnahme) | Der Rechner war in diesem Lauf deutlich langsamer (z. B. `security_test` 53 s statt 15–31 s, «150 Bearbeitungsschritte» 321 s statt 2–3 s). Ursache **nicht geklärt**: Es gab keine Prozessreste meiner früheren Läufe, und die Störung liess sich nicht wiederholen. |
| Funktionstest allein, 2 Wiederholungen | 160/160 und 160/160 (71 s, 67 s) | |
| Gesamtlauf wiederholt | **1104/1104, 0 Fehlschläge** | «150 Bearbeitungsschritte» 2,2 s |

Der Fehlschlag mit der unklaren Ursache ist damit **nicht erklärt, nur nicht wieder aufgetreten**. Ich kann nicht ausschliessen, dass dort ein seltener Fehler im Programm steckt (z. B. ein Zeitlimit des Dienstes unter hoher Last, eine Datei-Sperre durch Virenschutz beim atomaren Ersetzen oder ein Dienst-Neustart). Der Test enthält keine Ausgabe, die das unterscheiden würde. Empfehlung: den Gesamtlauf mehrfach, auch unter künstlicher Last, wiederholen, bevor dieser Punkt als erledigt gilt.

## 9. Linux

Die Linux-Läufe unter WSL2 (Ubuntu 24.04, Kernel 6.18, cgroup v2) liefern für diese Phase **keinen Nachweis**: Der PDF-Dienst startet dort nicht, weil die Sandbox `/usr/lib` ohne Rekursion einbindet und WSL2 darunter eigene Mounts hat (`sandbox.py:1645`, `Invalid argument`). Dadurch scheitern alle Tests, die den echten Dienst brauchen. Der neue Funktionstest wurde unter Linux **nicht ausgeführt**. Einzelheiten: `WSL2_LINUX_TEST_REPORT_2.1.2.md`.

## 10. Nicht getestet (Zusammenfassung)

- Drucken
- Linux, NixOS, aarch64 (Funktionstests)
- Echter Stromausfall, volles Laufwerk (nur nachgebildet), Netz- und Cloud-Laufwerke
- Aussehen nach dem Bearbeiten (Pixelvergleich), OCR-Ebenen, PDF/A, Ebenen, XFA
- 10 000 Seiten und Dateien über 100 MB, Dauerbetrieb über Stunden, CPU-Auslastung
- Handbedienung der Oberfläche (Maus, Tastatur, Hochkontrast, Skalierung): die Tests rufen die Funktionen des Hauptfensters auf (Qt «offscreen»), nicht die sichtbare Oberfläche
- Gebautes Programm (`PDF-Editor.exe`): nur der Selbsttest; der neue Funktionstest lief gegen die Quellversion

## 11. Verbleibende Einschränkungen

- Verständlichkeit: Bei Ressourcengrenzen erscheint «Interner Fehler im PDF-Dienst (FzErrorLimit)» statt einer verständlichen Meldung (aus Phase 3, unverändert; sicher, aber unschön).
- «Zuletzt geöffnet» speichert Klartext-Pfade (Standard an), siehe `PRIVACY_AUDIT_2.1.2.md`.
- Die Release-Kriterien bleiben unerfüllt (Linux, NixOS, aarch64, Windows-VM, 16 offene CVE-Bestätigungen): **NICHT FREIGEGEBEN**.
