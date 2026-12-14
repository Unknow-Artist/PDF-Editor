# Bedrohungsmodell PDF Editor 2.0.2

Stand 08.12.2026. Ziel: lokal betriebene PDF-Anwendung für Windows 11 mit minimalen Rechten, konsequenter Prozessisolation, kontrollierter PDF-Verarbeitung und echter Schwärzung. Sicherheitsvergleiche mit professionellen Programmen (Adobe Acrobat, PDF-XChange Editor) dienen nur als Entwicklungsziel; eine Gleichwertigkeit wird nicht behauptet.

## 1. Schutzgüter
| Schutzgut | Beispiel |
|---|---|
| Vertrauliche Dokumentinhalte | Text, Bilder, Formularwerte, Anhänge, Metadaten |
| Geschwärzte Inhalte | dürfen in gespeicherten Dateien nicht wiederherstellbar sein |
| Benutzerdateien und -konto | Dokumente, Downloads, Anmeldedaten, andere Programme |
| Integrität gespeicherter Dateien | gespeichert = geprüft; Original bleibt bei Fehlern |
| Gespeicherte Unterschrift | DPAPI-verschlüsselt im Profil |
| Programmdateien | Integrität der EXE/DLL (Positivliste) |

## 2. Angreifer und Annahmen
| Angreifer | Fähigkeit | Im Modell |
|---|---|---|
| A1 Absender einer präparierten PDF | beliebige PDF-Bytes (Parserfehler, Bomben, aktive Inhalte, Schriften, Bilder) | **Hauptgegner** |
| A2 Inhalt der Zwischenablage / Drag & Drop | beliebige Bild-/Textdaten | ja |
| A3 Anderer Benutzer/Prozess mit Schreibrecht im Zielordner | Dateien im Ordner ändern/ersetzen (z. B. Netzwerkfreigabe) | ja (Speichern) |
| A4 Untergeschobene DLL im Suchpfad | DLL im Ordner der PDF, in `PATH`, auf Freigaben | ja |
| A5 Netzwerkbeobachter | erwartet Verbindungen beim Öffnen | ja (es gibt keine) |
| A6 Schadsoftware mit **demselben** Benutzerkonto | volle Benutzerrechte | **nicht** abwehrbar (kann Programm, Einstellungen, Dateien ändern); nur Begrenzung bei Installation unter «Programme» |
| A7 Administrator/Kernel | – | ausserhalb des Modells |
| A8 Lieferkette (Pakete, Quellen) | manipulierte Abhängigkeit | ja: feste Versionen + SHA-256, eigener Engine-Bau mit Lock, CVE-Prüfung |

## 3. Vertrauensgrenzen
```
 [PDF-Datei / Zwischenablage / Drag&Drop]  (nicht vertrauenswürdig)
        │ Bytes, begrenzt gelesen – nicht interpretiert
        ▼
 ┌──────────────────────────────┐   Pipes (zwei anonyme Handles), strenges JSON + Binärteil, Schemas,
 │ Oberfläche PDF-Editor.exe    │◄──────────────────────────────────────────────────────────────┐
 │ Qt, keine PDF-Engine,        │  Antworten = nur Daten (Zahlen, Text, Bildpunkte, PDF-Bytes)   │
 │ Netzwerksperre im Programm,  │                                                               │
 │ DLL-Positivliste, ImageLoad- │   ┌───────────────────────────────────────────────────────────┴─┐
 │ Richtlinie, geschützte Ansicht│   │ PDF-Dienst PDF-Editor-Dienst.exe (AppContainer ohne        │
 └──────────────┬───────────────┘   │ Fähigkeiten [+LPAC optional], Privilegien entfernt, Job:   │
                │ atomic_write      │ 1 Prozess/4 GB/CPU 50 %/UI-Sperren, Mitigationen inkl. ACG,│
                ▼                   │ kein Netzwerk, keine Benutzerdateien, keine Kindprozesse)   │
 [Zielordner / Benutzerdateien]     │ MuPDF/HarfBuzz/FreeType/… verarbeiten fremde Daten NUR hier │
                                    └─────────────────────────────────────────────────────────────┘
```

## 4. Bedrohungen und Gegenmassnahmen
| # | Bedrohung (STRIDE) | Angreifer | Gegenmassnahme | Restrisiko |
|---|---|---|---|---|
| T1 | Codeausführung durch Parserfehler in MuPDF/HarfBuzz/FreeType (E) | A1 | Verarbeitung nur im Dienst; AppContainer ohne Fähigkeiten, Privilegien entfernt, Job, ACG, keine Kindprozesse, keine Netzwerk-/Benutzerdatei-Zugriffe; gehärtete Engine (kein JS, keine Barcodes, nur benötigte Dokumentarten) | Sandbox-Ausbruch über Kernel-/Windows-Lücke; Leser XPS/SVG/CBZ übersetzt (O10) |
| T2 | Dienstverweigerung (Bomben, Rekursion, Rechenzeit) (D) | A1 | zentrale Grenzen, eigene Decoderkette (auch `boxes.py`, 2.0.2), Zeitgrenze je Anfrage, Job-Speichergrenze, **CPU-Obergrenze (2.0.2)** | Dienst wird beendet, Oberfläche bleibt bedienbar |
| T3 | Aktive Inhalte (JS, Launch, URI, SubmitForm, XFA, unbekannte Aktionen) (E/I) | A1 | nie ausgeführt (Engine ohne JS, keine Link-/Anhangsöffnung, kein Netzwerk); erkannt und angezeigt; **unbekannte Arten → «nicht vollständig überprüft» (2.0.2)**; **geschützte Ansicht (2.0.2)**; Bereinigen entfernt | – |
| T4 | Datenabfluss übers Netzwerk (I) | A1/A5 | Dienst: Betriebssystemsperre; Oberfläche: Programmsperre (Python-Funktionen + Audit-Hook), keine Netzwerkmodule im Build | Oberfläche: native Bibliotheken könnten die Programmsperre umgehen → Firewall-Regel (DOKUMENTATION 3.8) |
| T5 | Unvollständige Schwärzung (I) | Bedienfehler/A1 | echte Entfernung, Endprüfung im frischen Dienst, Neuschreiben ohne Revisionen, Bildabgleich, Rückgängig nach dem Speichern gelöscht; **Bilder bei Begriff-Schwärzung → «nicht verifizierbar» (2.0.2)** | Text in Bildern/Schriftprogrammen (keine OCR) |
| T6 | Manipulation der gespeicherten Datei während des Speicherns (T) | A3 | **exklusiver Handle + Ersetzen über den Handle (Windows), 0700-Unterordner + Datei-ID (POSIX) (2.0.2)** | gleiches Konto unter POSIX |
| T7 | DLL-Hijacking (E) | A4 | `SetDefaultDllDirectories`, Positivliste mit SHA-256, Dienst-Mitigationen, **ImageLoad-Richtlinie der Oberfläche (2.0.2)** | Positivliste wirkt nachträglich; «Nur für mich»-Installation (S2-13) |
| T8 | Manipulierte IPC-Antworten eines kompromittierten Dienstes (T/E) | A1 (nach T1) | strenge Schemas, Grössengrenzen vor Speicherbelegung, Nummer/Operation je Anfrage, keine Pfade/Befehle aus Antworten, Bildpunkte nur als Rohdaten | – |
| T9 | Rich-Text-/Ressourcen-Nachladen in Qt-Beschriftungen (I) | A1 | `plain()`/`PlainText` für fremde Texte | – |
| T10 | Zwischenablage-Bilder (E) | A2 | nur Rohbytes, Dekodierung im Dienst | – |
| T11 | Lieferkette (T) | A8 | feste Versionen + Hashes, eigener Engine-Bau mit Lock, CVE-Prüfung; **KI-Bewertungen blockieren Release bis zur Bestätigung (2.0.2)** | Lücken ohne CVE; OSV nicht immer erreichbar |
| T12 | Ungewollter Datenverlust bei Deinstallation (D/Repudiation) | Verwaltung | **still = keine persönlichen Daten löschen (2.0.2)** | – |
| T13 | Fehlinformation durch grüne Erfolgsmeldungen (R) | – | Zustandsregeln (`secstate.py`), ✓ nur bei vollständiger Prüfung | – |

## 5. Bewusst nicht abgedeckt
- Schadsoftware im selben Benutzerkonto (A6), Administrator/Kernel (A7).
- OCR von Bildinhalten (keine Texterkennung im Programm).
- Digitale Signaturen (Signierfunktionen der Engine gesperrt; der Editor setzt Bild-Unterschriften, keine kryptografischen).
