# Sicherheitskorrekturen PDF Editor 2.1.2

Stand 22.12.2026 · Begründungen: `docs/SECURITY_AUDIT_2.1.2.md` · Tests: `docs/SECURITY_TEST_RESULTS_2.1.2.md`

| # | Prio | Korrektur | Dateien / Funktionen | Plattform | Test | Tatsächliches Ergebnis |
|---|---|---|---|---|---|---|
| B1 | hoch | Textgruppierung mit Arbeits-, Speicher-, Kandidaten- und Zeitbudget; NaN/∞/riesige Masse übergangen; Ausschluss eigener Textfelder über ein Raster; `text_status` statt stiller leerer Liste | `textblocks.py` (`_Budget`, `_buckets`, `_valid_span`, `_Exclusions`, `analyze_blocks`, `editable_blocks`, `_group`), `service.py` `op_page_info`, `protocol.py`, `pdf_editor.py` `edit_text_at` | alle | `textblocks_perf_test` §5, `v212_test` D | Windows: bestanden (21/21 bzw. 2/2) |
| B2 | hoch | Erkennung der Engine-Kommandozeile vollständig (`__pycache__`, `.pyc/.pyo`, `fitz`, PYZ-Archiv, Linux-tar.gz, Nix) | `build.py` (`is_engine_cli_path`, `archive_cli_modules`, `release_cli_problems`, `prune`, `verify_bundle`), `build_linux.py`, `flake.nix`, `service.py` `engine_cli_modules` | alle | `cve_82035_test`, Windows-Bau (`verify_bundle` + Nachprüfung im Artefakt) | Windows: bestanden – 158 Dateien und beide Modul-Archive ohne Fund, Positivkontrolle 13 pymupdf-Module (`docs/nachweise/2.1.2/cve-2026-82035-windows-artefakt.txt`); Linux-Paket und NixOS-Bau **nicht ausgeführt** |
| B3 | mittel | Geräte-Binds und tmpfs-Wurzel `noexec`; Pflichtproben `/proc/self/mem` und `/dev/zero` mit `PROT_EXEC`; Prüfung «Wurzel und Geräte noexec» | `sandbox.py` (`_setup_filesystem`, `_wx_bypass_probes`, `_linux_inner_checks`) | Linux | `linux_sandbox_test`, `wx_test` | **nicht ausgeführt** (kein Python ≥ 3.13 in WSL) |
| B4 | hoch | Aktionsketten: `/Next` nur bei Aktionen (kein Fehlalarm bei Lesezeichen), `/S` als Verweis, `/A` als Text → unbekannt, `/Next`-Arrays sofort begrenzt, Restprüfung kennt alle Arten, abgeschnittene Prüfung → unbekannt | `engine.py` (`_action_chain`, `_is_action`, `_action_type`, `active_content`, `remove_active_content`, `_ACTIVE_LEFT`) | alle | `v212_test` A, `malicious_pdf_test` | Windows: bestanden |
| B5 | hoch | Windows-Dienststart: `DETACHED_PROCESS` statt `CREATE_NO_WINDOW`; Quellmodus ohne venv-Weiterleiter | `sandbox.py`, `pdf_service.py` | Windows | alle Tests mit echtem Dienst, `v212_test` C | bestanden |
| B6 | mittel | MuPDF PDFED-003: lineares Wachstum langer Textabschnitte, Grenze `FZ_ERROR_LIMIT`; Messung beim Engine-Bau | `tools/build_pymupdf.py`, `patches/PDFED-003-text-span-growth.patch`, `build.py` | Windows (Linux-Wheel offen) | Engine-Bau, `malicious_pdf_test`, `deps_test` | Windows: bestanden (0.14 s für 400'000 Zeichen); Linux: nicht gebaut |
| B7 | mittel | ToUnicode geschriebener Texte auf die eingegebenen Zeichen korrigiert | `textengine.py` (`fix_written_tounicode`, `remap_tounicode`, `write_block`, `render_items`) | alle | `v212_test` B, `editing_regression_test`, `textinline_test` | Windows: bestanden |
| B8 | mittel | Anhangsuche meldet unlesbare Objekte als nicht durchsucht | `engine.py` `_attachment_streams` | alle | `v212_test` A (nicht lesbares Objekt + Gegenprobe), `redaction_test`, `hardening_test` | Windows: bestanden (2/2) |
| B9 | niedrig | Seiteninformation meldet Grenze bzw. Fehler; eigene Meldung in der Oberfläche | `service.py`, `protocol.py`, `pdf_editor.py` | alle | `v212_test` D, `architecture_test` | bestanden |

Keine bestehende Prüfung wurde entfernt oder gelockert. Wo Tests geändert wurden, war die neue Bedingung gleich streng oder strenger:
- `deps_test` verlangt unter Windows zusätzlich PDFED-003.
- `streams_test` verlangt weiterhin, dass nie untergeschobene Daten gespeichert werden, und akzeptiert zusätzlich «vom System verweigert».
- `update_check_test` stellt «Inno Setup fehlt» nach, statt sich auf den Prüfrechner zu verlassen.
