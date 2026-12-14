# Offene Sicherheitspunkte PDF Editor 2.0.2 (Stand 08.12.2026)

Fortschreibung von `docs/nachweise/2.0.1/offene-punkte.md`. Details: `SECURITY_AUDIT.md`.

| # | Punkt | Was ist zu tun | Status 2.0.2 |
|---|---|---|---|
| O1 | Windows-11-Validierung | `SECURITY_TESTPLAN_WINDOWS.md` vollständig (Konten A/B, Virenschutz) | WEITERHIN OFFEN (2.0.2 nicht unter Windows getestet) |
| O3 | Vollständige Online-CVE-Prüfung | `build.py --release` (pypi.org + api.osv.dev), Python ≥ 3.14.10 | WEITERHIN OFFEN |
| O4 | Text in Bildern/Schriftprogrammen | jetzt ehrlich «nicht verifizierbar» (S2-09); OCR wäre künftige Erweiterung | TEILWEISE MITIGIERT |
| O5 | `boxes.py` unbegrenzt | – | ERLEDIGT (S2-01, getestet) |
| O6 | Speichern nicht prüfbarer Schwärzung nach Bestätigung | bestehende Funktion, ehrlich angezeigt | TEILWEISE MITIGIERT |
| O7 | Nicht abfragbare Mitigationen | im Windows-Test mit `Get-ProcessMitigation` sichtbar machen (W-MIT) | WEITERHIN OFFEN |
| O8 | LPAC | eingebaut, aus; W-LPAC, danach `LPAC_ENABLED = True` | TEILWEISE MITIGIERT |
| O9 | CPU-Zeit | Job-CPU-Obergrenze (S2-03); W-JOB-CPU | BEHOBEN, ABER NICHT GETESTET |
| O10 | Engine-Leser XPS/SVG/CBZ/Bilder | Engine-Bau ohne diese Leser (Windows) | WEITERHIN OFFEN |
| O11 | Linux-Entwicklungs-Sandbox | nur Entwicklung | dokumentiert |
| O12 | Austausch der Zwischendatei | verhindert (S2-02); W-SAVE | POSIX getestet, Windows NICHT GETESTET |
| O13 | KI-Ausnahmen bestätigen | Sperre eingebaut (S2-10); Inhaber setzt `owner_confirmed` | Sperre ERLEDIGT; Bestätigung WEITERHIN OFFEN |
| O14 | OSV-2026-962 | bewertet: nicht erreichbar (S2-11) | TEILWEISE MITIGIERT (Bestätigung offen) |
| O15 | ACG erst nach Python-Start | unverändert | dokumentiert |
| O16 (neu) | Stille Deinstallation | Vorgabe «Nein» (S2-05); W-INST-3 | BEHOBEN, ABER NICHT GETESTET |
| O17 (neu) | Geschützte Ansicht unter Windows (Zone.Identifier) | W-PV | NICHT GETESTET |
| O18 (neu) | DLL-Laderichtlinie Oberfläche | W-DLL-1 | BEHOBEN, ABER NICHT GETESTET |
| O19 (neu) | Sandbox-Profil bei Deinstallation durch Admin (S2-12), «Nur für mich» (S2-13) | dokumentiert | WEITERHIN OFFEN |
| O20 (neu) | PySide6 6.12.1 verfügbar (S2-14) | Update + Windows-Test | WEITERHIN OFFEN |
| O21 (neu) | Binärdateien im ZIP (`dist/`, `output/`) sind 2.0.1 | vor Weitergabe neu bauen | WEITERHIN OFFEN |
