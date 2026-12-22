# Änderungen PDF Editor 2.1.1 (gegenüber 2.1.0)

Stand 22.12.2026 · Sicherheits-, Funktions- und Aufräum-Überarbeitung · Prüfbericht: `docs/SECURITY_AUDIT_2.1.1.md`

## Sicherheit

1. **W^X unter Linux auch ohne MDWE** (`seccompbpf.py`, `sandbox.py`): Speicher kann im PDF-Dienst nie nachträglich ausführbar werden – auch nicht über den Umweg «beschreibbar anlegen, beschreiben, auf ausführbar umschalten». Vier Proben im fertigen Dienst; ohne MDWE ehrliche Meldung statt «erzwungen»; bei Fehlern startet der Dienst nicht bzw. verarbeitet nichts.
2. **Aktive Inhalte in Aktions-Ketten** (`engine.py`): verkettete Aktionen (`/Next`) werden vollständig erkannt (geschützte Ansicht, Sicherheitsanzeige) und beim Bereinigen vollständig entfernt.
3. **CVE-2026-82035** (`build.py`, `flake.nix`, `service.py`, `cve_review.json`): Kommandozeile der Engine nicht mehr im Programm; Pflichtprüfung im Dienst.
4. **CVE-Liste ehrlich** (`cve_review.json`, `cve_check.py`): KI-gestützte Bewertungen markiert, Release erst nach Bestätigung durch den Inhaber (auch für Python-Pakete).

## Stabilität

5. **Textgruppierung** (`textblocks.py`): lineare statt quadratische Laufzeit bei gleichen Ergebnissen, Obergrenzen, unsinnige Masse werden übergangen.
6. **Seiteninformation** (`service.py`): scheitert nicht mehr an einem zerstückelten Riesenblock.
7. **Seitentext unter eigenem Textfeld** wieder bearbeitbar (Befund Windows-VM 22.12.2026).

## Aufräumen

8. `TAB_EM`/`MAX_TABS` nur noch in `fonts.py` (Vorschau und PDF aus einer Quelle).
9. `dialogs.py`: unbenutzter Import entfernt; Kommentar zur bewusst nicht abbrechenden Bildprüfung in `engine._image_digests`.

## Tests

Neu: `wx_test`, `cve_82035_test`, `textblocks_perf_test` (mit Referenz `tests/data/textblocks_ref_210.py`), `malicious_pdf_test`. `deps_test`/`qt_test`: Prüfdatum auf den neuen Stand der CVE-Liste. Gesamtlauf Linux: 1'032 bestanden, 6 übersprungen (Windows-only, cgroup v2).

## Nicht geändert

Windows-Sandbox und alle bestehenden Prüfungen; Benutzeroberfläche (ausser Versionsnummer).

## Offen bis zum Release

Windows-11-Test, cgroup v2 live, NixOS-Bau und -Start, vollständige Online-CVE-Prüfung, Bestätigung der KI-Bewertungen – siehe `RELEASE_CHECKLIST.md`.
