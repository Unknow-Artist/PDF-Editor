# Abschließendes Sicherheits- und Release-Audit – PDF Editor 2.1.2 (Phase 7)

Stand: 23.12.2026. Prüfstand: Commit `b90f521cc81a77468f0ffc3534df567d3fb258e8` (Produktdateien unverändert, nur Tests und Dokumente uncommitted) auf Windows 11 Pro (Build 26300), plus die WSL2-Ergebnisse aus `WSL2_LINUX_TEST_REPORT_2.1.2.md`.

## 13. Release-Entscheidung (vorweg)

# NOT RELEASE READY

Gründe (Einzelheiten in den Abschnitten 2 bis 12):
1. Es gibt keinen Nachweis, dass sich der Release-Kandidat auf einem sauberen Windows installieren, aktualisieren und entfernen lässt. Installer und Programme sind nicht signiert, und der Installer wurde im einzigen Sandbox-Lauf von der Anwendungssteuerung blockiert.
2. Die Linux-Sandbox des echten Dienstes wurde nirgends erfolgreich ausgeführt (unter WSL2 startet der Dienst nicht). Linux-Pakete, NixOS und aarch64 sind ungetestet. Damit fehlen die verpflichtenden Plattformtests.
3. LPAC lässt sich auf diesem Windows nicht einschalten und ist nicht nachgewiesen (bleibt aus).
4. 16 KI-Bewertungen im CVE-Bericht sind nicht vom Eigentümer bestätigt.
5. Die unabhängige Prüfung fand **neue Fehler**, die frühere Berichte nicht erkannt haben (Abschnitt 2.2), darunter eine Bereinigung, die Multimedia-Anmerkungen nicht entfernt und trotzdem Erfolg meldet.

Für Windows allein gilt: Die Funktionen und Schutzmaßnahmen, die sich ohne Installation prüfen lassen, bestehen alle ausgeführten Tests. Das reicht nicht für eine Freigabe.

Nach der Behebung der neuen Befunde (Nachtrag B) bleibt die Entscheidung unverändert, weil die Gründe 1 bis 4 nicht davon abhängen.

## 1. Zusammenfassung

| | |
|---|---|
| Windows-Gesamtlauf vor den Korrekturen (`tests/run_all.py`, 23.12.2026) | 1103/1103 bestanden, 0 fehlgeschlagen, 13 übersprungen; **nach den Korrekturen 1123/1123 bestanden, 0 fehlgeschlagen, 13 übersprungen**; 3 Dateien ganz übersprungen (`linux_sandbox_test`, `nixos_vm_test`, `wx_test`: nur Linux/NixOS) |
| Windows-Sandbox im echten Dienst (Direktlauf) | alle 28 Prüfungen im Dienst und die Prüfungen von außen bestanden (AppContainer, niedrige Integrität, 0 Fähigkeiten, Job 1 Prozess, 4096 MB, CPU 50 %, ACG, Kindprozess-Sperre, Netz gesperrt, Benutzerdatei nicht lesbar), PDF öffnen im Dienst: ok |
| Linux (WSL2, einzeln je Datei) | 218 bestanden, 31 fehlgeschlagen, 3 übersprungen in 28 Dateien; 20 Dateien abgebrochen (Dienst startet nicht) |
| Neue Befunde dieser Prüfung | N-1 mittel, N-2 mittel-niedrig, N-3 und N-4 niedrig, N-5 Information (Abschnitt 2.2); N-1 bis N-4 behoben und nachgetestet (Nachtrag B) |
| Release | **NOT RELEASE READY** |

## 2. Gesamte Sicherheitsbewertung

### 2.1 Erneuter Test aller früheren Befunde (Stand 23.12.2026)

| Nr. | Ursprünglicher Fehler | Datei | Korrektur | Test | Ergebnis heute | Rest |
|---|---|---|---|---|---|---|
| B1 hoch | Textgruppierung: Laufzeit/Speicher bei manipulierten Textmengen | `textblocks.py`, `service.py` | Arbeits-, Speicher-, Kandidaten- und Zeitbudget, NaN/∞ übergangen | `textblocks_perf_test`, `v212_test` D | 21/21 und 23/23 bestanden (50 000 und 100 000 Fragmente) | Seite ohne Gruppierung bei Überschreitung (gemeldet, kein stilles Leer) |
| B2 hoch | PyMuPDF-Kommandozeile (CVE-2026-82035) unvollständig erkannt | `build.py`, `build_linux.py`, `flake.nix` | Erkennung inkl. `__pycache__`, `.pyc`, `fitz`, Archive | `cve_82035_test`, `verify_bundle` im Bau | 27/27 bestanden; Windows-Bau 23.12.: ohne Fund | Linux-Paket und NixOS-Bau nicht gebaut |
| B3 mittel | Linux: Geräte-Binds/Wurzel nicht `noexec`, W^X-Proben | `sandbox.py` | `noexec`, Pflichtproben | `linux_sandbox_test`, `wx_test` | W^X-Proben in WSL2 (mprotect/pkey_mprotect/MDWE) bestanden; Dienststart-Anteil **nicht ausführbar** | Linux-Dienst unbewiesen |
| B4 hoch | Aktionsketten: `/Next`, Verweise, Restprüfung | `engine.py` | Ketten, Verweise, unbekannt statt sicher | `v212_test` A, `malicious_pdf_test` | 23/23 und 43/43 bestanden; **eigener Test: 25 Strukturen erkannt und entfernt, aber Lücken bei Multimedia-Anmerkungen (N-1) und `/OpenAction`-Array (N-3)** | siehe N-1, N-3 |
| B5 hoch | Windows-Dienststart | `sandbox.py`, `pdf_service.py` | `DETACHED_PROCESS` | alle Tests mit Dienst | bestanden | – |
| B6 mittel | MuPDF PDFED-003 (Textwachstum) | `tools/build_pymupdf.py`, Patch | Grenze, Messung | `malicious_pdf_test`, `deps_test` | 43/43 und 65/65 bestanden | Linux-Wheel ohne PDFED-003 |
| B7 mittel | ToUnicode geschriebener Texte | `textengine.py` | korrigiert | `v212_test` B, `editing_regression_test`, `textinline_test` | bestanden | – |
| B8 mittel | Anhangsuche meldete unlesbare Objekte nicht | `engine.py` | als nicht durchsucht gemeldet | `v212_test` A | bestanden | – |
| B9 niedrig | Seiteninfo meldete Grenze nicht | `service.py` u. a. | Meldung | `v212_test` D | bestanden | – |
| P-1 (Phase 4) | `architecture_test` schrieb in die echte «Zuletzt geöffnet»-Liste | `tests/architecture_test.py` | Einstellungen umgeleitet | `architecture_test` | 29/29 bestanden | 8 alte Einträge des Tests in der Benutzerliste (nicht angefasst) |
| T-1 bis T-3 (Phase 5) | Testfehler (Passwort, Endlosschleife, Secret-Scan) | `tests/functional_audit_test.py` | Test angepasst, Prüfung nicht gelockert | `functional_audit_test` | 160/160 bestanden | einmaliger, nicht erklärter Fehlschlag unter Last (nicht reproduziert) |

### 2.2 Neue Befunde dieser unabhängigen Prüfung

Gefunden mit eigenen Tests, die nicht aus den früheren Phasen stammen (`evasion.py`: 25 Aktions-/Struktur-Varianten, je einmal im Klartext und einmal in Objektströmen; `redact_bb.py`: Schwärzung mit Suche in Rohdatei und allen Streams; Quelle: Scratchpad der Sitzung). Bis zur Dokumentation dieser Befunde wurde kein Code geändert; die Behebung steht in Nachtrag B.

| ID | Priorität | Befund | Datei / Funktion | Ursache | Auswirkung | Status |
|---|---|---|---|---|---|---|
| N-1 | **mittel** | Multimedia-Anmerkungen (`/RichMedia`, `/3D`, `/Screen`, `/Movie`, `/Sound`) werden zwar als «Multimedia/3D-Inhalt» erkannt, aber **weder entfernt noch von der Restprüfung beanstandet**. `sanitize()` und `verify_clean()` melden «sauber», die Anmerkungen bleiben in der Datei | `engine.py` `active_content` (Zeile 1656), `remove_active_content`, `_ACTIVE_LEFT` (Zeile 1768) | Der Schlüssel «Multimedia/3D-Inhalt» steht nicht in `_ACTIVE_LEFT`; das Entfernen behandelt nur Aktionen, keine Anmerkungs-Untertypen | Eine als «bereinigt» weitergegebene Datei kann RichMedia/3D/Film/Ton enthalten, die ein anderer Betrachter abspielt. Der PDF Editor selbst spielt nichts ab. Früherer Bericht (B4, Phase 3) sagte «RichMedia entfernt»: **für Anmerkungen falsch** | **behoben** (Nachtrag B), getestet |
| N-2 | mittel-niedrig | `purge_term` (Schwärzen «Alle Treffer») gefolgt von `sanitize()` bricht mit `RuntimeError: cannot find object in xref (16 0 R)` ab, wenn der Begriff im Namen eines Anhangs vorkam | `engine.py` `purge_term` / `sanitize` (`doc.scrub`) | `purge_term` entfernt das Anhangsobjekt, lässt aber den Verweis im Namensbaum stehen; `scrub` stolpert über das gelöschte Objekt | Bereinigen nach dem Schwärzen schlägt fehl (fail-closed, keine Datei, kein Leck); Verfügbarkeit | **behoben** (Nachtrag B), getestet |
| N-3 | niedrig | `/OpenAction [5 0 R]` (Array mit Verweis auf eine Aktion, nicht spezifikationskonform) wird erkannt, aber nicht entfernt; `sanitize()` meldet es korrekt unter «rest», die Datei lässt sich also nicht als «bereinigt» bestätigen | `engine.py` `remove_active_content` | Array-Form von `/OpenAction` nicht behandelt | Verfügbarkeit (fail-safe: wird gemeldet, nicht verschwiegen) | **behoben** (Nachtrag B), getestet |
| N-4 | niedrig (Testqualität) | `redaction_test` lässt die Prüfung «Anderes Programm (pdftotext)» ohne `skip` aus, wenn `pdftotext` nicht im PATH ist: nur eine Textzeile, die Anzahl fällt von 65 auf 64 | `tests/redaction_test.py` Zeilen 351-357 | `check` nur im else-Zweig, kein `ts.skip` | Eine ausgefallene Prüfung ist im Gesamtbericht nicht als «übersprungen» erkennbar | **behoben** (Nachtrag B), getestet |
| N-5 | information | OSV-Abfrage heute (api.osv.dev, erreichbar): `pymupdf 1.28.2`, `PySide6-Essentials 6.11.3`, `shiboken6 6.11.3`, `fonttools 4.68.0`, `packaging 26.4`: keine Treffer. Das deckt nur die PyPI-Pakete ab, **nicht** das selbst gebaute MuPDF, FreeType usw. | – | – | – | zur Kenntnis |

**Positiv bestätigt (unabhängig):**
- Alle 25 Aktionsvarianten werden erkannt, auch mit verschleierten Namen (`/Java#53cript`, `/Open#41ction`, `/J#53`), in Objektströmen, mit tiefen `/Next`-Ketten (Wörterbuch, Array, Verweis), unbekannten Aktionsarten (`/S /Foo`, als «nicht vollständig überprüfbar» gezählt) und im Namensbaum. Nach `remove_active_content` und Speichern ist keine Aktion mehr erkennbar, mit Ausnahme von N-1 und N-3.
- Schwärzung: Mit allen Fundstellen markiert plus `purge_term` fehlt das Geheimnis in der gespeicherten Datei in **allen** geprüften Kodierungen (Klartext, UTF-16BE/LE, Hex) in Rohdatei, jedem dekomprimierten Stream und jedem Objekt. Entfernt sind: sichtbarer und unsichtbarer Text (Render-Modus 3), Anmerkungen, Freitext, Formularfeld, Link, Anhang samt Namen. Metadaten werden mit Blockzeichen überschrieben, XMP geleert. `redaction_audit` meldet nichts. Nur mit einer einzelnen markierten Fläche bleiben die übrigen Fundstellen bewusst stehen und `redaction_audit` **meldet sie** (3 Fundstellen im Seitentext).
- `pdftotext` (Poppler, Git for Windows) als zweites Programm bestätigt im `redaction_test`, dass keine Geheimnisse mehr lesbar sind.

## 3. Windows-Sandbox-Bewertung

**Im Lauf geprüft und bestanden (dieser Rechner, Quellmodus):**
- AppContainer-Token, niedrige Integrität, 0 Fähigkeiten, nur `SeChangeNotifyPrivilege`, kein Shutdown-Recht.
- Job-Objekt: höchstens 1 Prozess, 4096 MB, Ende beim Schließen, UI-Einschränkungen, CPU hart 50 %.
- Mitigationen: DEP, ASLR, striktes Handle-Verhalten, Erweiterungspunkte gesperrt, keine Nicht-System-Schriften, DLL-Laden, keine Kindprozesse, kein dynamischer Code (ACG).
- Netz vom Betriebssystem gesperrt (Fehler 10013), Benutzerdatei nicht lesbar, Benutzer-/Programmordner nicht schreibbar, Programmstart gesperrt (Fehler 367), Qt nicht geladen, 44 Module aus der Positivliste.
- Jede Prüfung zusätzlich von außen durch den Hauptprozess gemessen.
- Die Tests mit echtem Dienst (u. a. `v202_test`, `security_test`, `hardening_test`, `malicious_pdf_test`) bestehen.

**Nicht bewiesen:**
- **LPAC:** eingebaut, aber aus (`LPAC_ENABLED = False`). Laufzeittest (`RELEASE_AUDIT_2.1.2.md`, Abschnitt 14): Die Prüfung `TokenIsLessPrivilegedAppContainer` ist auf diesem Windows nicht abfragbar, und Python stirbt im LPAC-Container mit `0xC0000022`. Wirkung nicht nachgewiesen.
- Das **installierte** Programm (Programmordner mit Setup-Rechten), Upgrade, Deinstallation: nicht getestet (Anwendungssteuerung blockierte den unsignierten Installer).
- Registry- und Dateizugriffe der installierten Fassung: nicht getestet.
- Eine echte Windows-VM mit Anwendungssteuerung (WDAC/Smart App Control) steht nicht zur Verfügung.

Bewertung: **Die Sandbox ist im Quellmodus wirksam und fail-closed; für das installierte Produkt ist sie unbewiesen.**

## 4. Linux-Sandbox-Bewertung

**Ausgeführt (WSL2, Ubuntu 24.04, Kernel 6.18, kein root):**
- seccomp: Programm gebaut (x86_64 und aarch64) und im Prozess angewendet: 14 verbotene Aufrufe beenden den Prozess mit SIGSYS, erlaubte laufen (22/22).
- W^X: Wechsel RW→RX über `mprotect` und `pkey_mprotect`, RWX und anonyme ausführbare Speicher werden verweigert; MDWE aktiv gemeldet; ohne MDWE wird nichts als «erzwungen» ausgegeben (19 von 20, der eine Fehlschlag ist der Dienststart).
- cgroup v2: Speicher-, Prozess- und CPU-Grenzen wirken in Einzelproben (Speicher beendet, Prozesse verweigert, CPU 20 % gemessen).

**Nicht ausführbar / nicht geprüft:**
- **Der Dienst startet unter WSL2 nicht** (`sandbox.py:1645`, nicht rekursives Einbinden von `/usr/lib` mit WSL-Untermounts; Fail-closed). Damit sind Namensräume, `pivot_root`, Landlock, Dateisystem- und Netzisolation des echten Dienstes, die Schadcode-Probe (25 Prüfungen) und die Grenzen am echten Dienst **nicht belegt**.
- Linux-Paket nie gebaut oder installiert, NixOS, aarch64, weitere Distributionen: nicht getestet.
- Linux-Engine-Wheel ohne PDFED-003.

Bewertung: **Teilprüfungen bestanden; die Isolation des echten Dienstes ist unter Linux unbewiesen.**

## 5. PDF-Verarbeitung

- Parser/Rendering/Streams: `malicious_pdf_test` 43/43 (defekte Verweise, rekursive Strukturen, Dekompressionsbomben, Ressourcenerschöpfung), `streams_test` 71/71, `textblocks_perf_test` 21/21, jeweils gegen den echten Windows-Dienst.
- Aktive Inhalte: Abschnitt 2.2 (25 Varianten, N-1/N-3 offen).
- Schwärzung: Abschnitt 2.2 (unabhängig bestätigt).
- Speichern und Wiederöffnen: `functional_audit_test` 160/160 (u. a. kein Erfolg bei Fehlern, Original bleibt unverändert).
- Nicht untersucht: Fuzzing der nativen Bibliotheken, Bilder/Farbprofile mit eigenen Angriffsdateien über die vorhandenen Tests hinaus, PDFs aus echten Quellen (außer fünf eigenen Dokumenten in Phase 5).

## 6. Datenschutz

Aus `PRIVACY_AUDIT_2.1.2.md`: Beobachtungslauf (24 s, Quellmodus): 0 TCP/UDP-Verbindungen, keine neuen DNS-Einträge, keine Rückstände in `TEMP`, keine Kindprozesse. Das gebaute Programm: `--selftest-security` ohne Netzwerkfehler. Kein Autostart, keine Dienste, keine geplanten Aufgaben. Netzwerkzugriffe nur im Bauwerkzeug (abschaltbar). «Zuletzt geöffnet» ist standardmäßig an (bis zu 10 Pfade). **Nicht** behauptet: «vollständig offline» (das installierte Programm, Druck, Linux wurden nicht beobachtet).

## 7. Funktionalität

`functional_audit_test` 160/160 (1 übersprungen: Drucken), Undo/Redo für 14 Operationen, Speichern (ENOSPC, schreibgeschützt, Verzeichnis als Ziel, harter Abbruch), Kompatibilität (PDF 1.3 bis 2.0, AES-256, abgeschnittene Dateien, fünf echte PDFs), 300 Seiten. Nicht getestet: Drucken, echter Stromausfall, volle Platte, Netzlaufwerke, OCR, über 100 MB, Langzeitbetrieb, bedienbare Oberfläche von Hand, gebaute exe.

## 8. Abhängigkeiten und CVEs

Siehe `CVE_UEBERSICHT_2.1.2.md` und `ABHAENGIGKEITEN_2.1.2.md`. Heute geprüft (OSV, erreichbar): keine Treffer für die fünf PyPI-Pakete (N-5). Das selbst gebaute MuPDF und andere native Bibliotheken deckt diese Abfrage nicht ab. **16 KI-Bewertungen unbestätigt** (blockieren `cve_check.py --release`). Eine vollständige CVE-Freiheit wird nicht behauptet.

## 9. Testergebnisse

| Plattform | Ergebnis |
|---|---|
| Windows 11, Quellmodus, `run_all.py` vor den Korrekturen | 1103/1103 bestanden, 13 übersprungen, 3 Dateien ganz übersprungen |
| Windows 11, Quellmodus, `run_all.py` nach den Korrekturen (Nachtrag B) | **1123/1123 bestanden, 0 fehlgeschlagen, 13 übersprungen**, dieselben 3 Dateien ganz übersprungen |
| Windows, `functional_audit_test` (allein) | 160/160 |
| Windows, eigene Zusatztests dieser Phase | 25×2 Aktionsvarianten, Schwärzung: Ergebnisse in 2.2 |
| Linux x86_64 (WSL2) | 218 bestanden, 31 fehlgeschlagen (Dienststart), 3 übersprungen; 20 Dateien abgebrochen |
| Linux aarch64, NixOS, native Linux | nicht getestet |
| Windows-Installation, Upgrade, Deinstallation | nicht getestet |

Beim Vergleich der beiden Windows-Gesamtläufe fiel auf: `redaction_test` zählte 65 statt 64 Prüfungen (N-4); sonst identische Ergebnisse je Datei.

## 10. Installations- und Build-Prüfung

Siehe `RELEASE_AUDIT_2.1.2.md`: Build ok (Exit 0), keine Entwicklungsbestandteile im Paket, 143 von 149 Dateien bitgleich zwischen zwei Builds (nicht reproduzierbar), nicht signiert, Installation nicht getestet, Linux-Paket nicht gebaut, `install.sh` mit Schwächen.

## 11. Bekannte Einschränkungen

- LPAC aus.
- Linux-Dienst unter WSL2 nicht startbar.
- Kein Rollback, keine Update-Funktion im Programm.
- Drucken, Langzeitbetrieb, große Dateien nicht getestet.
- Engine unter Linux ohne PDFED-003.

## 12. Verbleibende Risiken

| Priorität | Risiko |
|---|---|
| hoch | Installation/Upgrade/Deinstallation unbewiesen; Programm unsigniert (von Anwendungssteuerung blockiert) |
| hoch | Linux-Isolation des echten Dienstes, Linux-Paket, NixOS, aarch64 unbewiesen |
| hoch | 16 CVE-Bewertungen unbestätigt |
| mittel | N-1 Multimedia-Anmerkungen bleiben bei «Bereinigen» erhalten |
| mittel | LPAC aus und nicht nachgewiesen |
| mittel | `install.sh`: Signatur optional, `rm -rf` ohne Schutz, kein Rollback |
| mittel-niedrig | N-2 Bereinigen nach Schwärzen kann abbrechen |
| niedrig | N-3, N-4, nicht reproduzierbarer Build, einmaliger ungeklärter Testfehler |

## Anhang A: Priorisierte Fehlerliste (Behebung folgt nach dieser Dokumentation)

1. N-1 (mittel): Multimedia-Anmerkungen entfernen und in die Restprüfung aufnehmen.
2. N-2 (mittel-niedrig): `purge_term` darf keine hängenden Verweise im Namensbaum zurücklassen.
3. N-3 (niedrig): `/OpenAction`-Array mit Aktionsverweis behandeln.
4. N-4 (niedrig): fehlendes `pdftotext` als «übersprungen» zählen.

## Nachtrag B: Behebung und erneuter Test (23.12.2026)

Geänderte Dateien: `engine.py`, `tests/v212_test.py`, `tests/redaction_test.py` (Dokumente: `AENDERUNGEN_2.1.2.md`, diese Datei, Berichtigungen in `SECURITY_AUDIT_2.1.2.md` und `SECURITY_AUDIT_2.1.2_PHASE3.md`). Keine Sandbox-Datei wurde geändert.

| ID | Änderung | Test | Ergebnis |
|---|---|---|---|
| N-1 | `_remove_media_annotations` entfernt RichMedia/3D/Screen/Movie/Sound aus der Anmerkungsliste und leert Reste; `"Multimedia"` in `_ACTIVE_LEFT`; `MEDIA_ANNOT_SUBTYPES` | `v212_test` E: 5 Untertypen einzeln und zusammen, Seite bleibt, Textanmerkung bleibt, Restprüfung meldet ein vorhandenes Multimedia-Objekt | bestanden |
| N-2 | `_scrub_objects` ersetzt den Objekt-Durchlauf von `scrub()`; gelöschte Objekte werden in `remove_active_content` und `active_content` als nicht mehr vorhanden behandelt (nur dieser eine Fehler, jeder andere bleibt `SecurityError` bzw. «Unlesbares Objekt») | `v212_test` E: Dokument mit Link, Anmerkungen, Lesezeichen, XMP, Anhang; Vorbedingung «gelöschte Objekte» (2) erfüllt; Bereinigen läuft durch, nichts offen, Geheimnis nirgends in Datei; Gegenprobe: ein anderer Fehler bricht ab. **Gegenprobe am alten Stand `b90f521`: derselbe Ablauf bricht mit `cannot find object in xref` ab** | bestanden |
| N-3 | `_open_action_is_destination`: `/OpenAction`-Array muss auf eine Seite zeigen | `v212_test` E: Array mit Launch-Aktion wird entfernt (kein Launch in der Datei); echtes Sprungziel `[Seite /Fit]` bleibt | bestanden |
| N-4 | `ts.skip` statt Auslassen | `redaction_test` ohne `pdftotext` im PATH: «SKIP … 64/64 bestanden, 1 übersprungen»; mit `pdftotext`: 65/65 | bestanden |

Erneute Prüfung:
- `tests/v212_test.py`: 42/42 (vorher 23/23, 19 neue Prüfungen).
- Eigener Evasionstest erneut: Multimedia-Anmerkungen und `/OpenAction`-Array sind nach `sanitize` weg (`rest` leer, `verify_clean` leer, keine Reste in der Datei); Anhänge entfernt weiterhin allein die Option «eingebettete Dateien» (getestet, keine Reste).
- Gesamtlauf nach den Korrekturen: **1123/1123 bestanden, 13 übersprungen**, alle Dateien wie vorher, Beleg: `docs/nachweise/2.1.2/run_all-windows11-phase7-2026-12-23.log`. Die Eigentests liegen als `phase7_evasion_test.py` und `phase7_redaction_blackbox.py` im selben Ordner (Hilfsskripte, nicht Teil von `run_all.py`).
- **Nicht erneut ausgeführt:** Linux (WSL2) und das gebaute Programm. Der Release-Kandidat in `output/` entstand **vor** diesen Änderungen an `engine.py` und entspricht dem neuen Quelltext nicht mehr; er muss vor einer Veröffentlichung neu gebaut und neu geprüft werden.
- Die Änderungen an `engine.py` sind **nicht committed**.

