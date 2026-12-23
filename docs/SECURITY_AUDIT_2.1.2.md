# Sicherheitsprüfung PDF Editor 2.1.2

Stand 22.12.2026 · Grundlage: Quellstand 2.1.1 · Korrekturen: `docs/SECURITY_FIXES_2.1.2.md` · Testergebnisse: `docs/SECURITY_TEST_RESULTS_2.1.2.md`

**Status: NICHT FREIGEGEBEN.** Die Gründe stehen in `docs/SECURITY_TEST_RESULTS_2.1.2.md`, Abschnitt «Release-Kriterien».

Prüfumgebung: Windows 11 Pro Build 26300 (x86_64, Python 3.14.10, Visual Studio 2026). Linux: WSL2 Ubuntu 24.04 mit Kernel 5.15.153.1 (ohne MDWE) war vorhanden. Die Laufzeittests unter Linux wurden aber **nicht ausgeführt**, weil dort kein Python ≥ 3.13 vorhanden ist (siehe Testergebnisse). NixOS und aarch64 standen nicht zur Verfügung.

Prioritäten: **kritisch** = Ausbruch aus der Sandbox oder Codeausführung ausserhalb · **hoch** = Schutz unwirksam, falsche Erfolgsmeldung bei einer Sicherheitsfunktion oder Ausfall des Programms · **mittel** = DoS durch eine manipulierte PDF oder eine Lücke in der Tiefenverteidigung · **niedrig** = irreführende Meldung oder Wartbarkeit.

Kritische Befunde wurden keine gefunden. Die Sandbox hält auch dann, wenn einer der Befunde unten ausgenutzt würde: Alle betroffenen Stellen laufen im isolierten PDF-Dienst.

---

## B1 – Textgruppierung: verbliebene DoS-Pfade (hoch)

- **Datei / Funktion:** `textblocks.py` – `_group()` (vorher `group_blocks()`), `_buckets()`, `register()`, `candidates()`, Ausschluss eigener Textfelder; `service.py` – `op_page_info()`
- **Ursache:** 2.1.1 hatte das quadratische Verhalten der Zeilensuche durch ein Höhenraster ersetzt, aber ohne Obergrenze für Arbeit, Speicher oder Zeit. Folgende Pfade waren offen:
  1. Textteile knapp unter 5000 pt Höhe belegen je 625 Rasterzellen, und jede neue Zeile vergleicht mit allen Einträgen dieser Zellen. Gemessen mit 2.1.1: 1000 Teile 29.6 s, 2000 Teile 101.5 s / 86 MB, 4000 Teile über 4 min (die Anfrage brach an der Zeitgrenze ab).
  2. Schriftgrösse 1e30 (Symbolzuordnung `0.6 × max_size` über alle Zellen): Hänger.
  3. NaN/∞ als Schriftgrösse: `ValueError`. Die Seiteninformation schlug fehl und wurde still als «keine Blöcke» gemeldet.
  4. Ausschluss eigener Textfelder: jeder Textteil × jedes Rechteck, und danach jeder Block × jedes Rechteck in `service.py`. 20'000 Rechtecke ergaben 12.5 s je Seitenabfrage.
- **Mögliche Auswirkung:** Eine manipulierte PDF blockiert den Dienst (Anfragezeitgrenze 60 s). Der Dienst wird neu gestartet, die Seite ist nicht bearbeitbar. Es gibt keinen Ausbruch, aber Ressourcen werden verbraucht und das Programm bleibt hängen.
- **Korrektur:** feste Grenzen, alle in einem gemeinsamen Budget (`_Budget`):
  - höchstens 2500 Rasterzellen je Eintrag
  - höchstens 1 Mio. Rastereinträge
  - höchstens 4096 Kandidaten je Vergleich
  - höchstens 3 Mio. Arbeitsschritte (eine legitime Extremseite mit 50'000 Teilen braucht 0.57 Mio.)
  - höchstens 15 s

  Weitere Änderungen:
  - Textteile mit NaN/∞, Koordinaten über ±1e6, Höhe über 5000 pt oder Grösse über 5000 werden übergangen (Status `partial`).
  - Die Ausschluss-Rechtecke liegen in einem eigenen Raster (`_Exclusions`); die eigentliche Prüfung bleibt `Rect.contains`, das Ergebnis ist also unverändert.
  - Der Dienst meldet jetzt `text_status` (`ok`/`partial`/`limit`/`error`), und die Oberfläche nennt den Grund.
  - Die innere Schleife ist ohne die langsame `Rect.height`-Eigenschaft geschrieben.
- **Test:** `tests/textblocks_perf_test.py` Abschnitt 5 (7 Angriffsformen mit 50'000–100'000 Teilen, 4 Ausschluss-Angriffe, Gleichheit des Rasters mit `Rect.contains` auf 40'000 Punkten, echte PDF-Seite mit 50'000 Teilen) und `tests/v212_test.py` D (echter Dienst, 20'000 gestreckte Zeichen von 4988 pt Höhe).
- **Ergebnis:** bestanden. Die langsamste Angriffsform braucht 3.1 s (vorher über 4 min), die Prozessspitze liegt bei 257 MB inkl. Eingabedaten. Legitime Seiten ergeben weiterhin dieselben Blöcke wie 2.1.0 (300 Zufallsseiten und eine echte Seite).

## B2 – CVE-2026-82035: unvollständige Erkennung der Engine-Kommandozeile (hoch)

- **Datei / Funktion:** `build.py` – `ENGINE_CLI_FILE` (ersetzt), `prune()`, `verify_bundle()`; `build_linux.py` – `package()`; `flake.nix` – `postInstall`/`installCheckPhase`; `service.py` – Selbsttest
- **Ursache:** Der reguläre Ausdruck verlangte `__main__` direkt im Paketordner. Damit fehlten in der Erkennung:
  - `pymupdf/__pycache__/__main__.cpython-314.pyc` und `.opt-N.pyc`
  - `.pyo`
  - das Paket `fitz/`
  - das PyInstaller-PYZ-Archiv des Dienstes (dort liegen Module nicht als Dateien)

  Ausserdem wurde das fertige Linux-Paket (tar.gz) nicht geprüft, und der Selbsttest prüfte nur `pymupdf.__main__`.
- **Mögliche Auswirkung:** Die betroffene Komponente hätte unbemerkt ausgeliefert werden können. Die CVE hätte dann als «behoben» gegolten, obwohl sie es nicht war. Aufgerufen wird die Kommandozeile vom Programm nicht.
- **Korrektur:**
  - `is_engine_cli_path()` erkennt alle Fassungen, auch in `__pycache__` und auch für `fitz`.
  - `archive_cli_modules()` liest das PYZ-Archiv; ist es unlesbar, bricht der Bau ab (fail-closed).
  - `release_cli_problems()` prüft das fertige tar.gz in `build_linux.py`.
  - `flake.nix` entfernt `.py`/`.pyc`/`.pyo` und `__pycache__/__main__.*` für beide Pakete und prüft das in `installCheck`.
  - Der Dienst-Selbsttest prüft `pymupdf` und `fitz`.
- **Test:** `tests/cve_82035_test.py` (27 Prüfungen).
- **Ergebnis:** bestanden, 1 übersprungen (NixOS-Paket nicht gebaut: kein `nix` verfügbar). Die Prüfung des fertigen Windows-Programms steht in den Testergebnissen.
- **Ergebnis:** `cve_82035_test` bestanden, 1 übersprungen (NixOS-Paket nicht gebaut: kein `nix` verfügbar). Fertiges Windows-Programm (`build.py --no-installer`, 22.12.2026): `verify_bundle` ohne Fund; Nachprüfung der 158 Dateien und beider Modul-Archive ohne Fund; Positivkontrolle: 13 pymupdf-Module im Dienst-Archiv, also wurde das richtige Archiv gelesen (`docs/nachweise/2.1.2/cve-2026-82035-windows-artefakt.txt`). **Nicht geprüft:** Linux-tar.gz und NixOS-Paket (nicht gebaut). Für Windows gilt die CVE damit als behoben, für Linux und NixOS ist sie nur im Code abgesichert, aber nicht im Artefakt nachgewiesen.
## B3 – W^X ohne MDWE: Umwege über `/proc/self/mem` und Geräte (mittel)

- **Datei / Funktion:** `sandbox.py` – `_setup_filesystem()`, `_wx_probes()`, neue `_wx_bypass_probes()`, `_linux_inner_checks()`
- **Ursache:** Auf Kerneln ohne `PR_SET_MDWE` beruht W^X auf seccomp: kein `PROT_EXEC` bei `mprotect`/`pkey_mprotect`, kein anonymes ausführbares `mmap`. Zwei Umwege deckt das nicht ab:
  - Schreiben über `/proc/self/mem`: Der Kernel schreibt damit auch in nur lesbare oder ausführbare Seiten. MDWE verhindert das ebenfalls nicht.
  - Ausführbares `mmap` einer Gerätedatei: `/dev/zero` mit `PROT_EXEC` ergibt anonymen ausführbaren Speicher. Die Geräte-Binds waren nicht `noexec`.

  `/proc` war bereits read-only eingehängt, und Landlock gibt `/proc/self` nur zum Lesen frei. Der erste Umweg war also vermutlich schon gesperrt, aber ohne Nachweis.
- **Mögliche Auswirkung:** Nach einer Speicherlücke im Parser könnte eingeschleuster Code ausführbar werden (Tiefenverteidigung). Die übrige Sandbox (Namensräume, Landlock, seccomp, kein Netz, kein Prozessstart) bliebe bestehen.
- **Korrektur:**
  - Geräte-Binds sowie die tmpfs-Wurzel (Einhängen und Remount) werden zusätzlich mit `MS_NOEXEC` eingehängt.
  - Zwei neue Pflichtproben im fertigen Dienst: `/proc/self/mem` darf sich nicht zum Schreiben öffnen lassen, `/dev/zero` darf nicht ausführbar einblendbar sein.
  - Neue Prüfung «Wurzel und Geräte noexec».
  - Schlägt eine Probe fehl, verarbeitet der Dienst wie bisher keine PDF (fail-closed).
- **Test:** Proben im Dienst (`linux_sandbox_test`, `wx_test`).
- **Ergebnis:** **nicht ausgeführt.** Die Änderung ist umgesetzt, aber unter Linux nicht laufzeitgetestet (siehe Testergebnisse). Sie gilt deshalb nicht als nachgewiesen.

## B4 – Aktionsketten: Fehlalarm, nicht erkannte Arten, falsche Erfolgsmeldung (hoch)

- **Datei / Funktion:** `engine.py` – `_action_chain()`, neu `_is_action()` und `_action_type()`, `active_content()`, `remove_active_content()`, `_ACTIVE_LEFT` (in `sanitize()`/`verify_clean()`); Angriffsfläche über `drop_null_keys()` geprüft
- **Ursache:**
  1. `/Next` wurde bei jedem Objekt als Aktionskette gewertet, auch bei Lesezeichen (Outline-Einträge: `/Next` = nächstes Lesezeichen). Jede PDF mit mindestens zwei Lesezeichen galt als «nicht vollständig überprüft». Das ist eine Regression aus 2.1.1.
  2. Ein `/S`, das auf ein Namensobjekt verweist (`/S 12 0 R`, mit `12 0 obj /JavaScript`), wurde weder erkannt noch entfernt.
  3. `/A` als Text oder Zahl wurde stillschweigend übergangen.
  4. Riesige `/Next`-Arrays wurden erst vollständig auf den Stapel gelegt und dann begrenzt.
  5. `_ACTIVE_LEFT` (Restprüfung nach dem Bereinigen) kannte nicht alle Arten: Medienwiedergabe, Ton, Film, RichMedia und «Unlesbares Objekt» fehlten. Die Bereinigung meldete deshalb Erfolg, obwohl solche Aktionen übrig waren.
  6. `active_content(max_objects=…)` schnitt die Prüfung still ab.
- **Mögliche Auswirkung:**
  - Punkte 2 und 5: falsche Erfolgsmeldung «aktive Inhalte entfernt» bei einer weitergegebenen Datei. Ausgeführt wird im PDF Editor keine Aktion, JavaScript ist in der Engine abgeschaltet. Ein anderes Programm des Empfängers würde die Aktion aber ausführen.
  - Punkt 1: Warnmüdigkeit durch einen ständigen Fehlalarm.
  - Punkte 3, 4 und 6: eine unvollständige Analyse wäre als vollständig gewertet worden.
- **Korrektur:**
  - `/Next` wird nur bei Aktionen ausgewertet (Objekte mit `/S` oder `/Type /Action`).
  - `_action_type()` löst ein indirektes `/S` auf.
  - Nicht auswertbare Werte gelten als `UNKNOWN_ACTION`.
  - Arrays über `MAX_ACTION_CHAIN` (256) sind sofort eine Grenzüberschreitung.
  - `_ACTIVE_LEFT` enthält alle Arten, die das Bereinigen entfernt.
  - Eine abgeschnittene Prüfung gilt als «nicht vollständig überprüft».
  - «Unbekannt» und «unlesbar» bewertet `secstate` weiterhin als nicht geprüft.
- **Test:** `tests/v212_test.py` A (9 Prüfungen) und `tests/malicious_pdf_test.py` A/B.
- **Ergebnis:** `v212_test` A bestanden. `malicious_pdf_test`: siehe Testergebnisse.

## B5 – Windows 11: Dienst startet nicht (hoch, Verfügbarkeit)

- **Datei / Funktion:** `sandbox.py` – Prozessstart (`CreateProcessW`-Flags), neu `source_python()` und `_dev_venv_site()`, `_service_env()`; `pdf_service.py` (nur Quellmodus)
- **Ursache:**
  - Mit `CREATE_NO_WINDOW` startet Windows 11 (gemessen: Build 26300) für den Dienst einen Konsolen-Kindprozess (conhost). Die Kindprozess-Sperre des Job-Objekts verbietet das, und der Dienst endet mit `0xC0000142`. Das gilt für jeden Prozess in der Sandbox, auch für `cmd.exe`.
  - Im Quellmodus startet zusätzlich `.venv\Scripts\python.exe` den Basis-Interpreter als Kindprozess (Ende mit Code 101).
- **Mögliche Auswirkung:** Das Programm ist unbenutzbar, weil keine PDF geöffnet werden kann. Die Sandbox wurde dabei **nicht** geschwächt, sie hat den Start korrekt verweigert.
- **Korrektur:**
  - `DETACHED_PROCESS` statt `CREATE_NO_WINDOW`. Es gibt keine Konsole und keinen Kindprozess; die Kindprozess-Sperre bleibt unverändert.
  - Quellmodus: direkt der Basis-Interpreter. Die Pakete der venv werden als Pfad übergeben (`PDFEDITOR_DEV_SITE_PACKAGES`). `pdf_service.py` nimmt ihn nur unter Windows, nur im Quellmodus und nur als absoluten, vorhandenen Ordner namens `site-packages` an; es werden keine `.pth`-Dateien ausgeführt.
- **Test:** alle Tests mit echtem Dienst unter Windows (u. a. `architecture_test`, `hardening_test`, `malicious_pdf_test`, `v212_test` C).
- **Ergebnis:** bestanden (siehe Testergebnisse).

## B6 – MuPDF: quadratisches Wachstum langer Textabschnitte (mittel)

- **Datei / Funktion:** MuPDF 1.28.7 `source/fitz/text.c` (`fz_add_text_span`-Pfad, Puffer wächst um je 36 Einträge); `tools/build_pymupdf.py` (Korrektur PDFED-003)
- **Ursache:** Ein Textabschnitt wächst linear um 36 Glyphen; jedes Wachstum kopiert den ganzen Puffer. Unter Windows (kein `mremap` im `realloc`) gemessen: 200'000 Zeichen 0.8–1.1 s, 2 Mio. Zeichen über 180 s.
- **Mögliche Auswirkung:** DoS des Dienstes durch eine einzige lange `Tj`-Zeichenkette. 2.1.1 brach im eigenen Angriffstest («überlange Inhalte», 2 MB) an der Zeitgrenze ab (254.7 s).
- **Korrektur:** PDFED-003 – geometrisches Wachstum (× 1.5) mit Obergrenze (`FZ_ERROR_LIMIT` über 2^30 Einträge). Der Engine-Bau misst 400'000 Zeichen und bricht ab, wenn das über 1.5 s dauert. Die Windows-Engine wurde neu gebaut (Lock: `long_span_seconds` 0.14).
- **Test:** Prüfschritt im Engine-Bau, `malicious_pdf_test` («überlange Inhalte»), `function_test`, `deps_test`.
- **Ergebnis:** Windows-Engine gebaut und geprüft (0.14 s für 400'000 Zeichen). Die Linux-Engine wurde **nicht** neu gebaut (kein Linux-Bausystem). Dort fehlt PDFED-003; `build.py` verlangt PDFED-003 deshalb vorerst nur unter Windows. Offener Punkt.

## B7 – Geschriebener Text: falsche Zeichenzuordnung (mittel)

- **Datei / Funktion:** `textengine.py` – `write_block()`, `render_items()`, neu `fix_written_tounicode()` und `remap_tounicode()`
- **Ursache:** MuPDFs `TextWriter` schreibt eine ToUnicode-Tabelle, die für manche Glyphen ein anderes Zeichen angibt (Leerzeichen → U+00A0, «-» → U+00AD).
- **Mögliche Auswirkung:** Suchen, Kopieren und die Restprüfung beim Schwärzen fanden selbst geschriebenen Text nicht mehr zuverlässig, weil der Text in der Datei andere Zeichen hatte als eingegeben.
- **Korrektur:** Nach dem Schreiben wird die ToUnicode-Tabelle der verwendeten Schriften auf die tatsächlich eingegebenen Zeichen korrigiert. Nur einfache Einträge werden umgeschrieben; jede andere Form bleibt unverändert, sodass nie eine halb geänderte Tabelle entsteht.
- **Test:** `tests/v212_test.py` B (Sans/Serif, auch nach Schrift-Teilmenge und erneutem Öffnen), `editing_regression_test`, `textinline_test`.
- **Ergebnis:** bestanden.

## B8 – Anhangsuche übersprang unlesbare Objekte still (mittel)

- **Datei / Funktion:** `engine.py` – `_attachment_streams()`
- **Ursache:** `except Exception: continue` beim Lesen eines Objekts. Ein unlesbares Objekt, möglicherweise ein Anhang, galt damit als durchsucht.
- **Mögliche Auswirkung:** Die Prüfung beim Speichern oder Schwärzen hätte einen Anhang als «geprüft» melden können, obwohl er nicht gelesen wurde.
- **Korrektur:** Das Objekt wird jetzt als «nicht auf Anhänge durchsucht» gemeldet und erscheint so in der Liste der nicht geprüften Stellen.
- **Test:** `v212_test` A: Lesefehler eines Objekts mit /EF wird erzwungen; `_attachment_streams` und `_search_attachments` müssen «Objekt 5 nicht lesbar» melden. Gegenprobe ohne Fehler findet den Anhang. Zusätzlich die Restprüfungen in `redaction_test` und `hardening_test`.
- **Ergebnis:** Windows: bestanden (2/2).

## B9 – Seiteninformation: Grenzen und Fehler still verschluckt (niedrig)

- **Datei / Funktion:** `service.py` – `op_page_info()`; `protocol.py` – Antwort `page_info`; `pdf_editor.py` – `PageInfo`, `edit_text_at()`
- **Ursache:** `except Exception: blocks = []`. Eine Schutzgrenze, ein technischer Fehler und «kein Text» sahen gleich aus.
- **Korrektur:** optionales Antwortfeld `text_status` (`ok`/`partial`/`limit`/`error`, im Protokoll als Enum geprüft) und eine eigene Meldung in der Oberfläche.
- **Test:** `tests/v212_test.py` D, `architecture_test` (Protokoll).
- **Ergebnis:** bestanden.

## Weitere Prüfungen ohne Befund

- **Breite `except`-Blöcke:** In allen Produktdateien durchgesehen (engine 51, service 21, build 13, pdf_editor 11, sandbox 8, boxes 6, cve_check 5, security 4, client 2 und weitere). Sicherheitsrelevante Stellen enden fail-closed: Abbruch, Prozess beenden, als «nicht prüfbar» melden oder Netzzugriff sperren (`security.py` Audit-Hook). Geändert wurden B8 und B9. Die übrigen stillen Stellen betreffen Anzeige (Anmerkungen/Felder in `page_info`), Optionales (Mischmodus des Leuchtstifts) oder Schritte, auf die eine unabhängige Restprüfung folgt (Bereinigung beim Schwärzen → `redaction_audit`).
- **Windows-Sandbox:** AppContainer, eingeschränktes Token, Job-Objekt mit Kindprozess-Sperre, Speicher-/CPU-Grenzen, Mitigations, ACG (der Dienst setzt sie selbst), DLL-Positivliste, Named Pipe und Netzwerksperre wurden live geprüft (`hardening_test`, `architecture_test`, `security_test`, `dll_test`). Abgesehen von B5 wurde nichts geändert. Der Prüfdienst der Tests (`tests/fake_service.py`) schaltet ACG jetzt wie der echte Dienst ein; vorher fehlte das dort, und der Test meldete es zu Recht.
- **PDF-Verarbeitung (Abschnitt 2 des Auftrags):** Öffnen, Parsen, Rendern, Text, Bilder, Schriften, Formulare, Anmerkungen, Anhänge, Bearbeiten, Schwärzen, Speichern und Nachprüfung über die bestehenden Tests mit echtem Dienst geprüft (`malicious_pdf_test`: 15 manipulierte Dateien, `streams_test`: Filterketten/Bomben, `redaction_test`, `hardening_test`, `function_test`). Die Aktionsarten JavaScript, OpenAction, AA, Launch, URI, SubmitForm, ImportData, GoToR, Embedded Files, XFA und RichMedia werden erkannt und beim Bereinigen entfernt (B4). **Berichtigung 23.12.2026 (Phase 7, N-1):** Für RichMedia/3D/Screen/Movie/Sound-*Anmerkungen* stimmte das nicht – sie wurden erkannt, aber weder entfernt noch von der Restprüfung beanstandet. Behoben in Phase 7 (siehe `FINAL_SECURITY_AND_RELEASE_AUDIT_2.1.2.md`).
- **Abhängigkeiten:** siehe `docs/CVE_UEBERSICHT_2.1.2.md` und `docs/ABHAENGIGKEITEN_2.1.2.md`.

## Testumgebung (nur Prüfstand, kein Produktcode)

Diese Korrekturen betreffen nur die Tests. Sie haben keine Prüfung abgeschwächt, sondern Tests, die unter Windows gar nicht oder falsch liefen, lauffähig und aussagekräftig gemacht:

- Die Tests lasen und schrieben die echten Einstellungen des Benutzers (Registry). Jetzt verwenden sie eine eigene INI-Datei (`tests/testsupport.py`).
- `run_all.py` zählte «nur übersprungen» nicht getrennt. Jetzt gilt das ausdrücklich als nicht bestanden.
- Die Testprozesse hielten PDFs offen (Windows-Dateisperre). Sie öffnen jetzt aus dem Speicher.
- Die Zwischenablage-Tests lasen die echte Windows-Zwischenablage statt der Qt-Testzwischenablage.
- `streams_test`: Unter Windows verweigert schon das System den Austausch der Zwischendatei, weil sie nur mit `FILE_SHARE_READ` geöffnet ist. Der Test akzeptiert jetzt «erkannt» oder «verweigert», aber nie untergeschobene Daten.
- `update_check_test` hing davon ab, ob Inno Setup auf dem Prüfrechner installiert ist.
- `resource` gibt es unter Windows nicht (`peak_rss_kb()`), und UTF-8-Ausgaben scheiterten an der Windows-Konsole.
