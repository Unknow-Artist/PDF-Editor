# Windows-11-Testplan PDF Editor 2.0.2

**Nur in einer isolierten Testumgebung** (Hyper-V-VM wie beim Build 2.0.1, Windows 11 Pro 26H2, Snapshot vor Beginn). Nie auf dem Alltagsrechner, nie mit vertraulichen Dokumenten, nur mit selbst erzeugten Test-PDFs (`tools/make_test_pdfs.py`, `tests/v202_test.py` erzeugt eigene). Für jeden Test im Ergebnisprotokoll festhalten: Test-ID, Zweck, Testdaten, Schritte, erwartetes und tatsächliches Ergebnis, bestanden/fehlgeschlagen, Fehlerprotokoll, Nebenwirkungen (Vorlage am Ende).

Konten: **A** = Standardbenutzer (ohne Adminrechte), **B** = Administrator. Virenschutz: Microsoft Defender aktiv (Standard).

## 0. Vorbereitung
| ID | Schritte | Erwartet |
|---|---|---|
| W-0.1 | Snapshot erstellen. Repository 2.0.2 in die VM kopieren (z. B. `C:\Build\pdf-editor`). | – |
| W-0.2 | `tools\vm\2_BAUEN.bat` (bzw. `build.bat`) unter Konto B. | Build läuft durch; Selbsttest meldet Sandbox `windows-appcontainer`, **inkl. neuer Prüfungen** «Job: CPU-Grenze (harte Obergrenze 50 %)» (aussen und innen) und `image_load` ok. Bei Abbruch: Meldung notieren – **nichts abschwächen**. |
| W-0.3 | `python -I tests\run_all.py` mit der **gehärteten** Windows-Engine. | alle Testdateien «ok»; `v202_test`: Windows-Tests B8 und D1 **ausgeführt** (nicht übersprungen) |

## 1. Sandbox und Job
| ID | Schritte | Erwartet |
|---|---|---|
| W-SBX-1 | `dist\PDF-Editor\PDF-Editor.exe --sandbox-diagnose` (A und B) | JSON: `service[0].ok = true`, alle `inner`/`outer` true |
| W-JOB-CPU | Process Explorer → Dienst-Prozess → Job-Reiter | CPU-Rate-Control: Hard Cap 50 %; Speicher 4096 MB; Active Processes 1 |
| W-JOB-LAST | Test-PDF mit sehr vielen Vektorpfaden (selbst erzeugt) öffnen, CPU im Task-Manager beobachten | Dienst nie über 50 % der Gesamtleistung; Zeitgrenze beendet den Dienst bei Hängern mit Meldung |
| W-MIT | `Get-ProcessMitigation -Id <PID des Dienstes>` (PowerShell als Admin) | DEP, ASLR (BottomUp, ForceRelocate, HighEntropy), StrictHandle, ExtensionPoint, FontDisable, ImageLoad (NoRemote, NoLowLabel, PreferSystem32), ChildProcess, DynamicCode, SEHOP, HeapTerminate, Spectre-Schutz aktiv (O7: hier sichtbar machen und dokumentieren) |
| W-NET | Dienst läuft; `Get-NetTCPConnection -OwningProcess <PID>` und Resource Monitor «Netzwerk» während Öffnen/Bearbeiten/Speichern einer PDF mit Links | keine Verbindungen von Oberfläche oder Dienst |

## 1b. Neustart/Herunterfahren aus dem Dienst ausgeschlossen (bösartige PDF)
Ziel: nachweisen, dass eine PDF den Rechner nicht neu starten kann. **Es wird keine Schadsoftware ausgeführt** – geprüft wird, dass dem Dienst die nötigen Rechte fehlen. Der Rechner wird dabei nie neu gestartet.
| ID | Schritte | Erwartet |
|---|---|---|
| W-REBOOT-1 | `PDF-Editor.exe --sandbox-diagnose` (Konto A und B) | In der Liste der inneren Prüfungen: **«Kein Shutdown-Privileg im Dienst-Token (kein Neustart möglich)» = bestanden** und **«shutdown.exe nicht startbar (Kindprozess-Sperre)» = bestanden** |
| W-REBOOT-2 | `python tests\reboot_resistance_test.py` mit der gehärteten Engine | alle Prüfungen bestanden; der Windows-Block zeigt beide Prüfungen am Prozess-Token |
| W-REBOOT-3 | Im laufenden Dienst (Process Explorer → Dienst-Prozess → Security-Reiter) die Privilegien ansehen | nur `SeChangeNotifyPrivilege` (Standard, oft deaktiviert); **kein** `SeShutdownPrivilege`, **kein** `SeRemoteShutdownPrivilege` |
| W-REBOOT-4 | Test-PDF mit aktiven Inhalten / Launch-Aktion «shutdown /r» öffnen (selbst erzeugt, harmlos) | Aktion wird erkannt und **nicht ausgeführt** (kein Neustart); Dokument gilt als «aktive Inhalte»/«nicht vollständig überprüft» |

**Wichtig:** Es wird KEIN Programm gebaut oder ausgeführt, das den PC neu startet. Der Nachweis besteht ausschliesslich darin, dass die Rechte fehlen (Privileg weg, Kindprozess gesperrt) und dass PDF-Aktionen nie ausgeführt werden.

## 2. LPAC (erst nach bestandenem Abschnitt 1)
| ID | Schritte | Erwartet |
|---|---|---|
| W-LPAC | In `sandbox.py` `LPAC_ENABLED = True`, neu bauen (W-0.2), Setup installieren, Programm starten, PDF öffnen/bearbeiten/speichern/schwärzen | Build-Selbsttest bestanden inkl. «LPAC (ohne ALLE ANWENDUNGSPAKETE)»; Funktionen wie ohne LPAC. **Schlägt etwas fehl: `LPAC_ENABLED = False` lassen**, Fehlermeldung in O8 dokumentieren |

## 3. Speichern (S2-02)
| ID | Schritte | Erwartet |
|---|---|---|
| W-SAVE-1 | `v202_test` B8 | bestanden: Zwischendatei während der Prüfung nicht schreib-, lösch-, umbenennbar |
| W-SAVE-2 | PDF in `C:\Test\a.pdf` bearbeiten, speichern; währenddessen (Haltepunkt nicht nötig) mit zweitem Konto Schreibrecht auf den Ordner testen | Speichern erfolgreich, keine `.~pdfeditor-*.tmp` übrig |
| W-SAVE-3 | Ziel in einem anderen Programm exklusiv geöffnet (z. B. Word «Öffnen mit» oder `[System.IO.File]::Open(..., 'Open','Read','None')` in PowerShell) → speichern | Meldung «keine Schreibrechte oder in einem anderen Programm geöffnet», Original unverändert, keine Reste |
| W-SAVE-4 | Speichern auf ein Netzlaufwerk (Freigabe in der VM) und in einen Pfad > 260 Zeichen | erfolgreich bzw. verständliche Meldung; Original bleibt |
| W-SAVE-5 | Schreibgeschützter Ordner | Meldung «keine Schreibrechte», Original unverändert |

## 4. Geschützte Ansicht (S2-07)
| ID | Schritte | Erwartet |
|---|---|---|
| W-PV-1 | Test-PDF per Edge aus einer lokalen Webseite/Datei-Freigabe herunterladen (erhält Zone.Identifier ZoneId=3; prüfen mit `Get-Content x.pdf -Stream Zone.Identifier`) und öffnen | gelbe Leiste «GESCHÜTZTE ANSICHT … Datei stammt aus dem Internet»; Bearbeiten gesperrt; Lesen/Suchen/Drucken gehen |
| W-PV-2 | «Bearbeitung aktivieren» | Leiste verschwindet, Bearbeiten möglich |
| W-PV-3 | Dieselbe Datei nach `Unblock-File` öffnen (ohne aktive Inhalte, in «Dokumente») | normal (nicht geschützt) |
| W-PV-4 | PDF aus `%TEMP%` und von `\\server\freigabe` öffnen | geschützt mit passendem Grund |
| W-PV-5 | «Ansicht → Alle PDFs in geschützter Ansicht öffnen» | jede PDF geschützt; Einstellung bleibt nach Neustart |

## 5. Oberfläche, DLL (S2-08)
| ID | Schritte | Erwartet |
|---|---|---|
| W-DLL-1 | `v202_test` D1; `Get-ProcessMitigation -Name PDF-Editor.exe` | ImageLoad: NoRemoteImages, NoLowMandatoryLabelImages aktiv |
| W-DLL-2 | Fremde DLL (selbst erzeugte, harmlose Kopie einer System-DLL umbenannt, z. B. `version.dll`) in den Ordner der PDF legen, PDF per Doppelklick öffnen | DLL wird nicht geladen (Process Explorer); Programm startet normal |
| W-DLL-3 | Mit Defender und einem weiteren verbreiteten Virenschutz | Positivliste bestanden oder verständliche Meldung; ggf. `dll-ausnahmen.json` (nur Admin) |

## 6. Installer, Update, Deinstallation (S2-05, S2-12)
| ID | Schritte | Erwartet |
|---|---|---|
| W-INST-1 | Setup 2.0.2 unter B «für alle Benutzer» | Installation unter `C:\Program Files\PDF Editor`; `icacls` zeigt `ALLE ANWENDUNGSPAKETE:(OI)(CI)(RX)`; mit LPAC zusätzlich `S-1-15-2-2`; kein Dienst, kein Autostart, keine geplante Aufgabe (`Get-ScheduledTask`, Autoruns) |
| W-INST-2 | Update 2.0.1 → 2.0.2 | ein Eintrag in «Apps», Einstellungen bleiben |
| W-INST-3 | Unterschrift speichern, dann `unins000.exe /VERYSILENT` | **Unterschrift und Einstellungen bleiben erhalten** (neu in 2.0.2); Programmdateien entfernt |
| W-INST-4 | Neu installieren, interaktiv deinstallieren | Frage nach persönlichen Daten, **«Nein» vorausgewählt**; «Ja» löscht `%APPDATA%\Timo\PDF Editor`, HKCU-Schlüssel, AppContainer-Ordner; PDFs nie gelöscht |
| W-INST-5 | «Nur für mich» unter A | funktioniert; Hinweis S2-13 beachten |

## 7. Zwischenablage, Unterschrift (offen aus 2.0.1: O1d/O1e)
| ID | Schritte | Erwartet |
|---|---|---|
| W-CLIP | Screenshot (Win+Shift+S) einfügen; Bild aus Paint kopieren und einfügen | Bild eingefügt; Dekodierung im Dienst (Oberfläche ohne Bildleser für fremde Daten) |
| W-DPAPI | Unterschrift speichern, Programm neu starten, verwenden; Datei `unterschrift.dat` auf ein anderes Konto kopieren | eigenes Konto: funktioniert; anderes Konto: nicht entschlüsselbar |

## Ergebnisvorlage (je Test)
```
Test-ID:            
Zweck:              
Testdaten:          (selbst erzeugt, Dateiname, SHA-256)
Schritte:           
Erwartetes Ergebnis:
Tatsächliches Ergebnis:
Bestanden / fehlgeschlagen:
Fehlerprotokoll:    (Meldung, --sandbox-diagnose-Ausgabe)
Mögliche Nebenwirkungen:
Konto / Virenschutz / Windows-Build:
```
Ergebnisse unter `docs/nachweise/2.0.2/windows-11/` ablegen und `SECURITY_TEST_RESULTS.md` ergänzen. Ein fehlgeschlagener Test wird **nicht** durch Abschwächen einer Prüfung «bestanden».
