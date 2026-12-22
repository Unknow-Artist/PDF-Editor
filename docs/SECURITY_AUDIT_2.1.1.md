# Sicherheitsprüfung PDF Editor 2.1.1

Stand: 22.12.2026 · Grundlage: Repository 2.1.0 (Stand nach dem Windows-VM-Test vom 22.12.2026) · Bearbeitung: KI-gestützt (Claude) · **Der Inhaber muss die Ergebnisse bestätigen; unter Windows 11 und auf NixOS ist 2.1.1 noch nicht getestet.**

Statusbegriffe: **BEHOBEN UND GETESTET** (unter Linux, automatische Tests) · **BEHOBEN, NICHT UNTER WINDOWS/NIXOS GETESTET** · **TEILWEISE MITIGIERT** · **OFFEN** · **NICHT VERIFIZIERBAR**

---

## 1. Zusammenfassung

Untersucht wurden alle Module des Repositorys (21.143 Zeilen Python ohne Tests), die Bau- und Paketdateien (`build.py`, `build_linux.py`, `flake.nix`, `nix/`, `packaging/`), `engine-build.lock.json` und `cve_review.json`. Schwerpunkte laut Auftrag: W^X unter Linux, CVE-2026-82035, aktive Inhalte, Laufzeitgrenzen, Fehlerbehandlung, Doppelungen.

**Wichtigste Befunde (alle behoben und unter Linux getestet):**

| # | Befund | Priorität |
|---|---|---|
| A1 | **W^X unter Linux ohne MDWE unvollständig:** die seccomp-Regel sperrte nur gleichzeitiges `PROT_WRITE|PROT_EXEC`. Der Weg «RW anlegen → schreiben → `mprotect` auf RX» war offen (im Test nachgebaut und bestätigt). Zusätzlich meldete der Dienst «W^X … nur seccomp-Regel» als **bestanden**, obwohl der Schutz unvollständig war. | **hoch** |
| A2 | **Aktions-Ketten unerkannt und beim Bereinigen nicht entfernt:** `/A << /S /GoTo /Next << /S /JavaScript … >> >>`, `/Next` als Array und eine harmlose `/OpenAction` mit angehängtem JavaScript wurden weder gemeldet noch entfernt. Der PDF Editor führt Aktionen nie aus – aber eine «bereinigte» Datei konnte in anderen Programmen weiterhin JavaScript/Launch auslösen. | **hoch** |
| A3 | **CVE-2026-82035** (PyMuPDF ≤ 1.28.2, Pfadüberschreitung in `extract_objects()` der Kommandozeile): Engine 1.28.2 ist betroffen; der Code war im Programm enthalten, aber nie aufgerufen und über ein PDF nicht erreichbar (Abschnitt 4). | mittel (im Programm nicht erreichbar) |
| A4 | **`group_blocks()` quadratisch:** 5'000 Textteile = 5,8 s, 50'000 ≈ 10 min (Dienst blockiert, Oberfläche wartet bis zur Zeitgrenze). Unsinnige Masse (∞, NaN) konnten nach der Umstellung auf ein Raster den Speicher sprengen. | mittel (DoS, durch Zeit-/Speichergrenzen eingedämmt) |
| A5 | **Seiteninformation scheiterte ganz** bei einem Block mit über 50'000 Teilen (Antwortgrenze des Protokolls) – die Seite war dann gar nicht mehr bedienbar. | niedrig |
| A6 | **KI-Bewertungen in `cve_review.json` galten ohne Bestätigung:** 52 Ausnahmen/«nicht erreichbar»-Einträge waren nicht als KI-Bewertung markiert und hatten kein `owner_confirmed`; Ausnahmen für Python-Pakete (`pypi_exceptions`) brauchten nie eine Bestätigung. | **hoch** (Prozess; blockiert jetzt den Release) |
| A7 | Seitentext direkt unter einem eigenen Textfeld nicht bearbeitbar (Windows-VM 22.12.) | niedrig (Funktion) |

**Kritische Befunde:** keine gefunden. **Offen:** Windows-11- und NixOS-Tests von 2.1.1, cgroup v2 am echten Dienst (diese Prüfumgebung hat kein cgroup v2), vollständige Online-CVE-Prüfung (api.osv.dev hier gesperrt), Bestätigung der KI-Bewertungen durch den Inhaber. **Release-Empfehlung: NICHT FREIGEBEN** bis diese Punkte erledigt sind (Abschnitt 9).

---

## 2. Unterschiede 2.0.2 → 2.1.0 (neue Funktionen und Schutzmechanismen)

Ausführlich in `docs/AENDERUNGEN_2.1.0.md` (14 Abschnitte). Kurzfassung:

- **Linux/NixOS-Unterstützung** (neu): Dienst richtet seine Sandbox selbst ein – User-, Mount-, Netz-, IPC-, UTS-, PID- und cgroup-Namensräume, `pivot_root` in ein read-only tmpfs, Landlock (nur Lesen), alle Capabilities abgegeben, `no_new_privs`, `PR_SET_MDWE`, seccomp-BPF-Positivliste (`seccompbpf.py`), Ressourcengrenzen, cgroup v2 über `systemd-run --user --scope` (Grenzen vom Dienst selbst nachgemessen), Bibliotheks-Positivliste (`linuxpaths.py`, `nix/linux-pfade.json`), Nix-Flake mit gepinnter Engine, AppArmor-Profil, optional systemd-Socket-Dienst.
- **Engine:** Korrektur PDFED-002 (FreeType 2.15.0 `ULABS`, gedrehter Text), Selbsttest `rotated_text_ok` als Pflichtprüfung.
- **Windows:** keine Schutzmassnahme geändert; Korrekturen W1–W5 (u. a. Schwärzen ohne Rückfrage per Tastenkürzel, Speichern unter).
- **Text:** Tabstopps, Schriftübernahme beim Bearbeiten (inkl. Fett/Kursiv-Dateien installierter Schriften), Direkteingabe ohne abgeschnittenen Text, leere Felder.
- **Geschützte Ansicht unter Linux:** Herkunftsmarkierung (`user.xdg.origin.url`), Netzwerkdateisysteme, Download-Ordner; Linux-Schlüsselbund (Secret Service) für die gespeicherte Unterschrift.

---

## 3. Befunde im Detail

| # | Datei / Funktion | Ursache | Mögliche Auswirkung | Prio | Korrektur | Test | Status |
|---|---|---|---|---|---|---|---|
| A1 | `seccompbpf.py` `build()` (W^X-Block), `sandbox.py` `_enable_mdwe()`, `_probe_wx()` | seccomp prüfte bei `mprotect` nur «W und X zugleich»; ohne MDWE (Kernel < 6.3) konnte Speicher nachträglich ausführbar werden. `_enable_mdwe()` gab bei EINVAL `ok=True` mit «nur seccomp-Regel» zurück; die einzige Probe testete nur RWX. | Nach einer Speicherlücke in der Engine wäre eingeschleuster Code im Dienst ausführbar gewesen (die übrigen Grenzen – Namensräume, Landlock, seccomp – bleiben auch dann bestehen). | hoch | seccomp sperrt **jedes** `PROT_EXEC` bei `mprotect`/`pkey_mprotect` und anonymes ausführbares `mmap` – auch wenn MDWE aktiv ist (zwei Schichten). Ausführbarer Code entsteht nur noch durch `mmap` von Dateien; im Dienst gibt es keine beschreibbare Datei (Wurzel read-only, `RLIMIT_FSIZE` 0, `memfd_create` nicht erlaubt). aarch64: einzige Ausnahme `R|X|BTI` und nur bei bestätigtem MDWE. `_enable_mdwe()` meldet ehrlich «Kernel ohne MDWE – Ersatz: seccomp …», Rückgabe mit `aktiv`. Neue Pflichtproben im fertigen Dienst: RWX, RW→RX per `mprotect`, RW→RX per `pkey_mprotect`, anonymes RX – jede fehlgeschlagene Probe ⇒ keine PDF-Verarbeitung. | `wx_test` A–G (27 Prüfungen: Gegenprobe ohne Schutz, Nachbau der alten Regel zeigt die Lücke, nur seccomp = Kernel ohne MDWE, nur MDWE, echter Dienst, simulierter EINVAL, fail-closed) | BEHOBEN UND GETESTET (Linux x86_64, Kernel 6.18 mit MDWE; Fall «ohne MDWE» im Kindprozess ohne MDWE nachgestellt). aarch64: nicht getestet |
| A2 | `engine.py` `active_content()` (`inline`), `remove_active_content()` (`action_type`) | nur die erste Stufe einer Aktion wurde bewertet; `/Next` als Array gar nicht | «bereinigte» PDF führt in Acrobat & Co. JavaScript/Launch aus; Bericht/geschützte Ansicht unterschätzen die Datei | hoch | `_action_chain()`: ganze Kette (Wörterbuch, Array, Verweis, verschachtelt, Kreise erkannt, höchstens 256 Glieder/Tiefe 64, sonst «unbekannt»). Erkennung und Entfernen bewerten die ganze Kette; `/OpenAction` bleibt nur, wenn **alle** Glieder reine Sprünge sind. | `malicious_pdf_test` A (11 Prüfungen) | BEHOBEN UND GETESTET |
| A3 | `pymupdf/__main__.py` (Engine-Wheel) | PyMuPDF ≤ 1.28.2 | im Programm: keine (nie aufgerufen, nicht erreichbar) | mittel | Kommandozeile aus dem Programm entfernt (Abschnitt 4) | `cve_82035_test` (20) | BEHOBEN UND GETESTET (Linux); Windows-Build: NICHT GETESTET |
| A4 | `textblocks.py` `group_blocks()` | Schleifen über alle Zeilen/Blöcke je Teil (O(n²)) | Dienst blockiert bei zerstückeltem Text (Zeitgrenze greift, Oberfläche wartet) | mittel | Höhenraster für Nachbarzeilen, Liste aktiver Blöcke; **gleiche Ergebnisse** (Vergleich mit der 2.1.0-Fassung auf 300 Zufallsseiten); `MAX_SPANS` 100'000, unsinnige Masse werden übergangen | `textblocks_perf_test` (6): 50'000 Teile 1,1 s statt ~10 min | BEHOBEN UND GETESTET |
| A5 | `service.py` `op_page_info()` | ein Riesenblock überschritt die Antwortgrenze → ganze Seiteninformation abgelehnt | Seite nicht mehr bedienbar | niedrig | Blöcke mit mehr als `MAX_BLOCK_SPANS` (10'000) Teilen werden nicht zum Bearbeiten angeboten | `malicious_pdf_test` («60 000 Textfragmente») | BEHOBEN UND GETESTET |
| A6 | `cve_review.json`, `cve_check.py` (PyPI-Ausnahmen) | KI-Bewertungen ohne Markierung; PyPI-Ausnahmen ohne Bestätigungspflicht | Release mit unbestätigten Annahmen möglich | hoch | alle 52 betroffenen Einträge `ai_assessed: true`; PyPI-Ausnahmen gehen durch `needs_owner_confirmation`. Ergebnis: `--release` blockiert, bis der Inhaber jeden Eintrag mit `"owner_confirmed": "JJJJ-MM-TT"` bestätigt. **Keine Bestätigung wurde automatisch gesetzt.** | `cve_82035_test` 6 | BEHOBEN UND GETESTET – **Bestätigung durch den Inhaber OFFEN** |
| A7 | `textblocks.group_blocks()`, `service.op_page_info()` | Text eigener Felder verschmolz mit Seitentext darunter | Text nicht bearbeitbar | niedrig | eigene Felder vor dem Gruppieren ausgenommen | `v210_text_test` T6 | BEHOBEN UND GETESTET |

### Geprüft und ohne Befund (Auswahl)

- **Prozessisolation Linux:** Inneren Prüfungen (jetzt 40) und äusseren Prüfungen (27) am echten Dienst bestanden (`linux_sandbox_test`): eigene Namensräume, PID 1, read-only-Wurzel, nur vorgesehene Einhängungen, Landlock, nur `lo`, kein Socket, keine Programmstarts, Benutzerdateien unsichtbar. `sandbox_escape_probe` (angenommene vollständige Kompromittierung, Code läuft im Dienst): Ausbruchsversuche scheitern.
- **Manipulierte PDFs gegen den echten Dienst** (`malicious_pdf_test`, 14 Dateien): defekte/rekursive Verweise, 200-MB-Dekompressionsbombe, überlange Inhalte, manipulierte Schrift (Zufallsbytes, Pfad im Namen), eingebettete PDF mit JavaScript und Pfad im Namen, doppelte Schlüssel, 500-stufige/ungültige Filterketten, 10-Mrd.-Pixel-Bild, kaputtes JPEG, alle Aktionsarten, 60'000 Textfragmente, manipulierte Formularfelder, abgeschnittene und zufällige Dateien: kein Absturz, kein Hängen, saubere Ablehnung oder Verarbeitung, Dienst danach benutzbar, alle Sandbox-Prüfungen weiterhin bestanden.
- **Netzwerk:** Abschnitt 6.
- **Windows-Schutzmassnahmen:** keine Änderung an AppContainer/LPAC, Token, Job-Objekt, Mitigations, DLL-Positivliste, Dateizugriff über Handles (Diff gegen 2.1.0: `sandbox.py` nur Linux-Funktionen geändert; `dllguard.py`, `security.py` unverändert).

### Breite Fehlerbehandlung (`except Exception`)

114 Stellen (engine 49, service 20, build 12, pdf_editor 11, sandbox 8, boxes 6, …). Durchgesehen wurden alle mit `pass` im Dienst und in den Sicherheitsmodulen:

| Stelle | Bewertung |
|---|---|
| `engine._image_digests` | unbedenklich: nicht dekodierbare Bilder meldet `original_images_left()` als «nicht geprüft» (Bericht verlangt Bestätigung) – Kommentar ergänzt |
| `engine` Erreichbarkeit unreferenzierter Objekte (≈ Z. 1017) | fail-closed (fehlende Verweise ⇒ mehr «nicht referenziert»-Funde) |
| `engine._strings_in_object` (Escape-Dekodierung) | Restrisiko: nicht dekodierbare Literal-Zeichenkette wird nur roh durchsucht – dokumentiert, Priorität niedrig |
| `engine.pdf_residues` / `_purge_other_objects` (`get_contents`) | Restrisiko niedrig: scheitert das Lesen der Inhaltsliste, werden mehr Ströme durchsucht (streng) bzw. bereinigt (könnte sichtbaren Inhalt verändern) – nur bei bereits defekter Seite; als Verbesserung vorgemerkt |
| `security._audit_hook` | fail-closed (wirft die Sperre) |
| `sandbox._probe_spawn` (kill) | unbedenklich (Ergebnis bereits «nicht bestanden») |
| Dienst-Hauptschleife | Fehlertexte ohne Dokumentinhalt (`_error_message`) – unverändert korrekt |

### Toter Code / Doppelungen

- `pyflakes`/`vulture` (Vertrauen ≥ 80 %): `dialogs.py` `import os` unbenutzt → entfernt. Die «unbenutzten» Grenzwerte in `security.py` sind gewollte Weiterreichungen aus `limits.py` (werden als `sec.MAX_…` verwendet) – nicht entfernt. Drei unbenutzte Parameter in `dialogs.py` gehören zu Schnittstellen und bleiben.
- **TAB_EM** war in `fonts.py` und `textengine.py` getrennt definiert → jetzt nur in `fonts.py` (in Oberfläche und Dienst enthalten, ohne Engine), `textengine` importiert sie.
- Keine weiteren Funktionen gelöscht: Aufrufe über IPC (`op_*` per Name), Qt-Signale und Tests machen eine reine Textsuche unzuverlässig.

### Grosse Module (4.1) – bewusst nicht umgebaut

`pdf_editor.py` (4'910 Zeilen), `sandbox.py` (2'265), `engine.py` (2'265), `build.py`, `service.py`, `security.py`. Eine Aufteilung ist sinnvoll, aber in 2.1.1 **nicht** durchgeführt: sie berührt die Sicherheitsarchitektur (Windows-Sandbox-Start, Prüfkette) und wäre ohne Windows-11-Gegentest nicht verantwortbar. Vorschlag für 2.2 in kleinen Schritten mit jeweils vollem Test unter Windows und Linux: (1) `sandbox.py` → `sandbox_windows.py` / `sandbox_linux.py` / `sandbox_checks.py` (heute schon nach Plattform getrennte Funktionen, gemeinsame Schnittstelle `inner_checks`, `expected_level`); (2) `engine.py` → `engine_redact.py`, `engine_active.py`, `engine_scan.py`; (3) `pdf_editor.py` → Ansicht, Werkzeuge, Dateioperationen.

---

## 4. CVE-2026-82035 (PyMuPDF)

**Lücke:** PyMuPDF bis 1.28.2, Korrektur-Commit `b2c8f3a`: Im Schrift-Zweig von `extract_objects()` in `src/__main__.py` wird der Dateiname aus dem `BaseFont`-Namen der Datei gebildet → Schreiben ausserhalb des Zielordners. CVSS 7.1. Eine korrigierte 1.28.x-Version ist nicht veröffentlicht; auf PyPI ist inzwischen PyMuPDF 2.2.

**Aufrufpfad tatsächlich untersucht:**

1. `extract_objects` (und `embedded_get`, CVE-2026-3029) stehen nur in `pymupdf/__main__.py`, der Kommandozeile (`python -m pymupdf extract …`).
2. Kein Modul des PDF Editors ruft sie auf oder importiert `pymupdf.__main__` (AST-Prüfung aller `.py`, Test).
3. `pymupdf/__init__.py` importiert `__main__` nicht (im Wheel geprüft).
4. Der Dienst kann keine Kommandozeile starten (Linux: `execve` per seccomp gesperrt; Windows: Kindprozess-Sperre im Job/AppContainer) und erhält keine Befehlszeile von aussen.
5. Selbst bei Erreichbarkeit könnte der Dienst nichts schreiben (Windows: AppContainer/LPAC ohne Schreibrechte; Linux: read-only, `RLIMIT_FSIZE` 0).

**Ergebnis:** über ein normales oder manipuliertes PDF **nicht erreichbar**. Trotzdem ab 2.1.1 **entfernt**: `build.py` (PyInstaller `--exclude-module pymupdf.__main__`, `prune()` löscht die Datei, `verify_bundle()` bricht ab, falls sie vorhanden ist), `flake.nix` (löscht die Datei und prüft das beim Bauen), Pflichtprüfung im fertigen Dienst «Engine-Kommandozeile nicht im Programm». Kein Backport nötig, weil der Code nicht mehr ausgeliefert wird. **Empfehlung:** beim nächsten Engine-Bau auf eine korrigierte PyMuPDF-Version wechseln (2.x verlangt eine Anpassung von `engine.py` und neue Selbsttests).

---

## 5. W^X unter Linux – Nachweis

| Fall | 2.1.0 | 2.1.1 |
|---|---|---|
| RWX anonym (`mmap`) | verweigert | verweigert (seccomp + MDWE) |
| RW → RX (`mprotect`) ohne MDWE | **erlaubt** (Lücke, `wx_test` B) | verweigert (seccomp, `wx_test` C) |
| RW → RX (`pkey_mprotect`) ohne MDWE | **erlaubt** | verweigert |
| anonym RX (`mmap`) | erlaubt (harmlos, nullgefüllt) | verweigert |
| Datei-gebunden RX (Bibliotheken laden) | erlaubt | erlaubt (nötig; keine beschreibbare Datei im Dienst) |
| Meldung ohne MDWE | «W^X (MDWE) – … nur seccomp-Regel» als bestanden | «W^X: Kernel ohne MDWE – Ersatz: seccomp …» + vier gemessene Proben |
| Gleichwertigkeit nicht herstellbar | – | Dienst startet nicht (`SandboxError`) bzw. verarbeitet nichts (Probe fehlgeschlagen) |

---

## 6. Netzwerk und externe Kommunikation

| Komponente | Internet | Nachweis |
|---|---|---|
| Oberfläche (`pdf_editor.py`, `dialogs.py`, …) | **nein** – `security.block_network()` beim Start (Audit-Hook sperrt `socket.connect/bind` für IPv4/IPv6, verbotene Module), Selbsttest meldet Netzwerkmodule; Qt Network nicht im Programm | `security_test`, `architecture_test`, `deps_test` |
| PDF-Dienst | **nein** – Windows: AppContainer ohne Netz-Capability; Linux: leerer Netz-Namensraum, seccomp verweigert `socket`; zusätzlich `block_network()`; Probe «Verbindung verweigert» vor jeder PDF-Verarbeitung | `linux_sandbox_test`, `malicious_pdf_test` |
| PDF-Verarbeitung | keine externen Dienste: Links/Anhänge/Aktionen werden nie geöffnet oder ausgeführt, Engine ohne PDF-JavaScript | `security_test`, `hardening_test` |
| Updates/Lizenzen/Telemetrie | **keine** im Programm | Codeprüfung (`urllib`/`http` nur in Bauwerkzeugen) |
| `build.py`, `build_linux.py`, `cve_check.py`, `update_check.py`, `tools/build_pymupdf.py` | **ja**, nur beim Bauen (pypi.org, api.osv.dev, Quellarchive mit SHA-256) | nicht im Programm enthalten (`flake.nix` entfernt sie; Windows: nicht gebündelt) |

---

## 7. Abhängigkeiten / CVE-Stand (22.12.2026)

Siehe `docs/CVE_UEBERSICHT_2.1.1.md`. Die Online-Prüfung war in dieser Umgebung **nicht möglich** (api.osv.dev gesperrt): `cve_check.py` meldet korrekt **«online: NEIN, vollständig: NEIN»**. Bewertet wurden manuell (Web-Recherche) CVE-2026-82035 und der Stand von PyMuPDF auf PyPI.

---

## 8. Ressourcen

Unverändert wirksam: Dateigrösse, Seiten, Objekte, Render-Pixel, Entpackgrenzen (`limits.py`, `pdfstreams.py`), Job-/cgroup-Speicher. Neu: `textblocks.MAX_SPANS` (100'000), `MAX_BLOCK_SPANS` (10'000), `engine.MAX_ACTION_CHAIN` (256, Tiefe 64).

---

## 9. Release-Kriterien 2.1.1

| # | Kriterium | Stand |
|---|---|---|
| 1 | Keine offenen kritischen/hohen Lücken | ☑ im Code; ☐ KI-Bewertungen unbestätigt (A6) |
| 2 | W^X-Rückfall korrekt abgesichert | ☑ Linux x86_64 getestet · ☐ aarch64 |
| 3 | CVE-Prüfung vollständig | ☐ Online-Prüfung nicht möglich (UNVOLLSTÄNDIG) |
| 4 | CVE-2026-82035 bewertet und behandelt | ☑ (Inhaber-Bestätigung ausstehend) |
| 5 | Windows-11-Tests | ☐ für 2.1.1 nicht durchgeführt |
| 6 | Linux-Sandbox und cgroup v2 live | ☑ Sandbox · ☐ cgroup v2 (keine cgroup-v2-Umgebung) |
| 7 | NixOS-Build und installierte Version | ☐ nur Auswertung (`nix flake check --no-build`), kein Bau/Start |
| 8 | Keine Regressionen der neuen Funktionen | ☑ Linux (1'032 Prüfungen) · ☐ Windows |
| 9 | Sicherheitsmechanismen vollständig erhalten | ☑ (Diff; Windows-Teile unverändert) |
| 10 | Dokumentation = getesteter Stand | ☑ |

**Ergebnis: NICHT FREIGEGEBEN.**
