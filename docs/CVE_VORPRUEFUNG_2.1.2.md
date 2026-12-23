# CVE-Vorprüfung 2.1.2 – die 16 KI-gestützten Bewertungen (Entscheidungsgrundlage für den Inhaber)

Stand: 23.12.2026 · Grundlage: Quellstand 2.1.2 (Testbau), `cve_review.json` (Liste geprüft 22.12.2026)

> **Wichtig:** Diese Prüfung ist KI-gestützt. Sie ist eine **Entscheidungsgrundlage**, keine Bestätigung. Kein Eintrag in
> `cve_review.json` wurde verändert, **kein `owner_confirmed` wurde gesetzt**. Bis der Inhaber jeden Eintrag einzeln
> durchgesehen und bestätigt hat, bleibt `cve_check.py --release` bewusst auf **RELEASE BLOCKIERT**.
> Das ist Absicht und darf nicht umgangen werden.

## 1 Ergebnis in Kürze

| Ergebnis | Anzahl | Einträge |
|---|---|---|
| Belegt, Bestätigung empfohlen | 11 | 1, 2, 3, 4, 7, 8, 10, 12, 14, 15, 16 |
| Belegt mit Einschränkung (Auflage nötig) | 3 | 5, 6, 9 |
| ~~Korrektur nötig~~ **erledigt** (Commit 5282dd8) | 2 | 11, 13 (CVE-2026-76844) – Einträge entfernt; zlib-Befund läuft nur noch unter CVE-2026-85091 (Einträge 10 und 12) |

Die Online-Abfrage (pypi.org, api.osv.dev) war beim Testbau **vollständig** («vollständig: ja»). Im Einzelaufruf von
`cve_check.py --release` steht «vollständig: NEIN» allein deshalb, weil die 16 Inhaber-Bestätigungen fehlen.
Weitere offene Release-Blocker außerhalb dieser Liste: siehe Release-Checkliste.

## 2 Methode und Grenzen

Pro Eintrag wurde geprüft: (a) die Originalquelle (OSV, NVD), (b) das **tatsächlich gebaute Programm** (`dist\`, Testbau
vom 23.12.2026, unsigniert), (c) der **Quelltext** von MuPDF 1.28.7 (Tag-Archiv, nur mit `grep` gelesen), PyMuPDF 1.28.2,
Qt 6.11.3 (CMake-Dateien) und des OpenJPEG-Forkstands `957029eb`.

Grenzen:
- **Testbau, nicht der Release-Build.** Die Programmprüfungen müssen am endgültigen Release-Build wiederholt werden.
- Zeichenketten in Bibliotheken zeigen bei gestrippten DLLs nur **Vorhandensein**, nie **Erreichbarkeit**. Sie sind hier
  nur als schwache Zusatzindizien gezählt.
- Die Quelltexte der Fremdbibliotheken (HarfBuzz, zlib, OpenJPEG als Submodule von MuPDF) wurden nicht vollständig
  gelesen, sondern nur die Build-Listen (Makelists, `.vcxproj`, CMake) und gezielte Stellen.
- Qt-Quelltext wurde nicht auf alle Aufrufstellen durchsucht.

## 3 Die 16 Einträge

Legende: **B** = belegt · **E** = belegt mit Einschränkung · **K** = Korrektur nötig

| # | ID | Komponente / Version | Aussage im Review | Prüfung | Ergebnis |
|---|---|---|---|---|---|
| 1 | CVE-2026-15037 | Qt 6.11.3 | Qt XML nicht im Programm (code_not_present) | NVD: XML-Injektion in QDom, Qt 4.0.0–6.11, behoben 6.12 → 6.11.3 betroffen. Im Programm keine `Qt6Xml*`/`QtXml*`-Datei; `build.py` entfernt und verbietet sie; `qt_test` besteht. | **B** |
| 2 | CVE-2026-116337 | Qt 6.11.3 | Qt Network nicht im Programm | NVD: Ressourcenverbrauch in Qt Network (HTTP). Keine `Qt6Network*`/`QtNetwork*`-Datei im Programm; `FORBIDDEN_BUNDLE` in `build.py`; Programm baut keine Netzverbindung auf (`security_test`). | **B** |
| 3 | CVE-2026-113679 | HarfBuzz 13.1.1 (MuPDF) | WASM-Shaper nicht übersetzt | OSV: betroffen 8.0.0–14.6.0 → 13.1.1 betroffen. MuPDF 1.28.7: weder `Makelists` noch `libharfbuzz.vcxproj` enthalten WASM-Quellen. `mupdfcpp64.dll`: keine `hb_wasm`/`wasm_`-Zeichenfolgen (schwach). | **B** |
| 4 | CVE-2026-113680 | HarfBuzz 13.1.1 (MuPDF) | wie 3 | wie 3 (NULL-Zeiger im selben WASM-Shaper) | **B** |
| 5 | CVE-2026-113679 | HarfBuzz 14.6.0 (Qt) | WASM-Shaper nicht übersetzt | Qt 6.11.3 `harfbuzz-ng/CMakeLists.txt`: keine WASM-/WAMR-Einträge (Treffer 0). `Qt6Gui.dll`: keine `hb_*`-Exporte. | **E** (Qt-Quellen nur als Build-Liste gelesen) |
| 6 | CVE-2026-113680 | HarfBuzz 14.6.0 (Qt) | wie 5 | wie 5 | **E** |
| 7 | CVE-2026-107080 | OpenJPEG 2.5.4 | nur Encoder, JPX wird nie kodiert (code_not_reachable) | OSV: Encoder-Fehler in `opj_dwt_encode_and_deinterleave_v`, betroffen bis 2.5.4. Quelltext: Aufrufe von `opj_encode`/`opj_start_compress` nur in `encode-jpx.c`; `fz_write_pixmap_as_jpx` wird von `encode-jpx.c`, `pdf-image-rewriter.c` und dem Werkzeug `mudraw.c` aufgerufen. Im Rewriter nur bei Methode `FZ_RECOMPRESS_J2K`. **PyMuPDF `rewrite_images` setzt nur FAX und JPEG**, `engine.py` reicht nur `dpi_threshold`, `dpi_target`, `quality` durch (keine `options`). → Encoder aus dem Programm nicht erreichbar. | **B** (hängt an `engine.py`, siehe Auflage A1) |
| 8 | CVE-2026-6192 | OpenJPEG 2.5.4 | wie 7 (Ganzzahlüberlauf `opj_pi_initialise_encode`) | OSV bestätigt Encoder-Funktion, Korrektur `839936aa`. Erreichbarkeit wie 7. | **B** |
| 9 | WS-2026-0126 | OpenJPEG 2.5.4 (Artifex-Fork `957029eb`, 04.06.2026) | Bounds-Check im gebauten Stand vorhanden (code_not_present) | **Nicht in OSV und nicht in NVD** (WhiteSource-Kennung), nur über die eigene Code-Prüfung belegbar. Nachgelesen in `j2k.c` des Forkstands: `opj_j2k_read_sod` und `opj_j2k_add_tlmarker` prüfen `l_current_tile_part < nb_tps` vor jedem Schreiben; `opj_j2k_read_tlm` weist `tile_index >= tw*th` ab; in `opj_j2k_build_tp_index_from_tlm` stehen nur `assert()` (in Release-Builds wirkungslos), die aber durch die Prüfung beim Einlesen und die Zählung im ersten Durchlauf gedeckt sind. **Der Decoder ist erreichbar** (JPXDecode in beliebigen PDFs); hier trägt allein die Code-Durchsicht. | **E** (Auflage A2) |
| 10 | CVE-2026-85091 | zlib 1.3.2 (MuPDF) | gz*-Schnittstelle nicht verwendet (code_not_present) | OSV: Heap-Überlauf in `gzwrite`, betroffen 1.2.11–1.3.2 → betroffen. MuPDF 1.28.7 `ZLIB_SRC` und alle `.vcxproj`: nur `adler32, compress, crc32, deflate, inffast, inflate, inftrees, trees, uncompr, zutil` – **kein** `gzwrite.c`/`gzlib.c`/`gzread.c`. | **B** |
| 11 | CVE-2026-76844 | zlib 1.3.2 (MuPDF) | «Heap-Überlauf in gz_vacate … gleiche Korrektur wie CVE-2026-85091» | **OSV und NVD: CVE-2026-76844 ist ein Fund in *webpack-dev-middleware* (Path Traversal), nicht in zlib.** Die Kennung im Review ist falsch zugeordnet oder vertauscht. Sachlich bleibt das zlib-Thema (gz*-Code nicht eingebaut) harmlos, aber die Kennung muss korrigiert oder der Eintrag entfernt werden. | **K**, erledigt: Eintrag entfernt |
| 12 | CVE-2026-85091 | zlib 1.3.2 (Qt) | gz*-Schnittstelle nicht erreichbar (code_not_reachable) | **Qt kompiliert `gzclose.c`, `gzlib.c`, `gzread.c`, `gzwrite.c` mit** (Qt 6.11.3 `zlib/CMakeLists.txt`) – «nicht vorhanden» wäre hier falsch; der Review verwendet richtig «nicht erreichbar». `Qt6Core.dll`/`Qt6Gui.dll` exportieren keine `gz*`-, `inflate`-, `deflate`-Funktionen, sie sind von außen (PySide6) nicht aufrufbar. | **B** (mit Hinweis; Qt-interne Aufrufe nicht durchsucht) |
| 13 | CVE-2026-76844 | zlib 1.3.2 (Qt) | wie 11 | wie 11 | **K**, erledigt: Eintrag entfernt |
| 14 | CVE-2026-118968 | Qt 6.11.3 | Qt Multimedia nicht im Programm | NVD: DoS im WAV-Decoder von Qt Multimedia. Keine `Qt6Multimedia*`/`QtMultimedia*`-Datei im Programm; `build.py` verbietet das Modul. | **B** |
| 15 | OSV-2026-962 | HarfBuzz 13.1.1 (MuPDF) | Code vorhanden, nicht erreichbar | OSV: betroffen 11.5.0–14.3.1 (13.1.1 darin), behoben ab 14.4.0. `hb-subset*.cc` wird mitgebaut, aber im MuPDF-Quelltext (`source/`, `include/`) **keine einzige** `hb_subset*`-Funktion aufgerufen. PyMuPDFs `subset_fonts()` nutzt MuPDFs eigenen Subsetter (`pdf-subset.c`), nicht HarfBuzz; der FontTools-Fallback ist aus. Qt liefert HarfBuzz 14.6.0, also bereits behoben. | **B** |
| 16 | CVE-2026-82035 | PyMuPDF 1.28.2 | betroffener Code `pymupdf/__main__.py` nicht im Programm | OSV: Pfadumgehung in `extract_objects()`. Die Funktion steht nur in `pymupdf/__main__.py` (Kommandozeile). Im Programm: keine `__main__`-Datei, im PyInstaller-Archiv des Dienstes kein Modul mit `extract_objects`; `cve_82035_test` besteht (25/25 unter Windows). | **B** |

## 4 Auflagen und Korrekturen (vor der Bestätigung zu erledigen)

- **K1 – ERLEDIGT (Commit 5282dd8, gemergt):** Einträge 11 und 13 entfernt, es sind 14 statt 16 Bestätigungen offen. Ursprünglicher Befund: `CVE-2026-76844` im Review korrigieren (richtige Kennung des zlib-`gz_vacate`-Befunds
  recherchieren, oder die beiden Einträge entfernen). **Nicht in der jetzigen Form bestätigen.**
- **A1 (Einträge 7, 8):** Die Aussage «JPX wird nie kodiert» hängt daran, dass `engine.py` `rewrite_images` nur mit
  `dpi_threshold`, `dpi_target`, `quality` aufruft. Ein Regressionstest sollte absichern, dass die Optimierung nie
  `FZ_RECOMPRESS_J2K` auslöst (zum Beispiel `options` ablehnen). Sonst wird der Encoder durch eine spätere Änderung erreichbar.
- **A2 (Eintrag 9):** Der Eintrag stützt sich allein auf eigene Code-Durchsicht des Decoders. Bei **jedem** OpenJPEG-Wechsel
  neu prüfen, oder auf einen OpenJPEG-Stand mit nachgewiesener Korrektur wechseln.
- **A3 (alle):** Nach dem Release-Build die Programmprüfungen (Dateien, DLL-Exporte, `__main__`-Suche) am **fertigen**
  Build wiederholen; der Nachweis gilt bisher nur für den Testbau.
- **A4 (Einträge 5, 6, 12, 13):** Bei der nächsten PySide6-Aktualisierung die Qt-CMake-Dateien erneut lesen
  (WASM-Shaper, `gz*`-Dateien) und PySide6 ≥ 6.12.1 prüfen (dann entfallen die Einträge 1 und 2).

## 5 Weitere Beobachtungen (nicht Teil der 16)

- Ablaufdaten der Ausnahmen: 28.02.2027 (Einträge 1, 2, 14) und 01.03.2027 (übrige). Danach blockiert die Prüfung erneut.
- Das gehärtete Engine-Wheel enthält einen Build-Pfad im Benutzerprofil des Build-Rechners (siehe Release-Audit); das ist
  keine Sicherheitslücke, sollte aber beim nächsten Engine-Bau mit neutralem Pfad entfallen.
- `cve_review.json` führt 54 Einträge mit `ai_assessed`; `cve_check.py --release` blockiert aber nur an den 16 oben.
  Die übrigen KI-bewerteten Einträge wurden hier **nicht** mitgeprüft.

## 6 Was der Inhaber tun muss

1. Dieses Dokument und `cve_review.json` durchsehen; die Korrektur K1 ist umgesetzt.
2. Jeden der 16 Einträge selbst bewerten und mit `"owner_confirmed": "JJJJ-MM-TT"` bestätigen (oder ablehnen).
3. Danach `python cve_check.py --release` erneut ausführen; es muss ohne Befund durchlaufen.
