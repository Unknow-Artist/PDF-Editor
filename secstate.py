# -*- coding: utf-8 -*-
"""
Sicherheitszustände für die Anzeige (ab 2.0.1) – ohne Qt und ohne PDF-Engine, damit die Regeln testbar sind.

Grundregel: Eine «grüne»/bestätigende Aussage gibt es nur, wenn die zugehörige Prüfung vollständig gelaufen ist.
Wurde etwas übersprungen, ist der Zustand höchstens «nicht vollständig überprüft» – nie «geprüft».
"""

import sys

# Zustände (Schlüssel, Anzeigetext, Ton). Ton: "ok" (grün), "info", "warn", "bad"
CHECKED = ("geprueft", "Geprüft", "ok")
INCOMPLETE = ("unvollstaendig", "Nicht vollständig überprüft", "warn")
ACTIVE = ("aktiv", "Aktive Inhalte erkannt (nicht ausgeführt)", "warn")
EMBEDDED = ("anhaenge", "Eingebettete Dateien enthalten", "info")
RESOURCES = ("ressourcen", "Erhöhte Ressourcenbelastung (erweiterte Grenzen)", "warn")
REJECTED = ("abgelehnt", "Abgelehnt", "bad")
SERVICE_DOWN = ("dienst", "PDF-Dienst beendet", "bad")
REDACTION_OK = ("schwaerzung_ok", "Schwärzung verifiziert", "ok")
REDACTION_UNVERIFIED = ("schwaerzung_offen", "Schwärzung nicht verifizierbar", "warn")
REDACTION_RESIDUE = ("schwaerzung_reste", "Schwärzung mit bekannten Resten gespeichert", "bad")
CLEAN_UNVERIFIED = ("bereinigung_offen", "Bereinigung nicht bestätigt", "warn")
PROTECTED = ("geschuetzt", "Geschützte Ansicht (nur lesen)", "info")          # ab 2.0.2

_RISKY_EXCLUDE = ("Webadresse (Link)",)
# ab 2.0.2: Fundarten, die bedeuten, dass ein Teil des Dokuments nicht bewertet werden konnte
_UNVERIFIABLE_ACTIVE = ("Unbekannte Aktion", "Unlesbares Objekt", "XFA")


def document_states(info):
    """
    Zustände eines geöffneten Dokuments. info (dict):
      pages, pages_checked, active {art: anzahl}, embedded (anzahl), extended (bool), service_alive (bool),
      open_unchecked [texte], redaction: None | "ok" | "unverified" | "residue", clean_unverified (bool),
      protected (bool, ab 2.0.2: geschützte Ansicht aktiv)
    Rückgabe: Liste von Zuständen (Tupel wie oben). «Geprüft» nur, wenn nichts anderes zutrifft, das die
    Prüfung einschränkt.
    """
    out = []
    if not info.get("service_alive", True):
        out.append(SERVICE_DOWN)
    pages, checked = int(info.get("pages") or 0), int(info.get("pages_checked") or 0)
    incomplete = checked < pages or bool(info.get("open_unchecked")) or any(
        v and any(w in k for w in _UNVERIFIABLE_ACTIVE) for k, v in (info.get("active") or {}).items())
    if incomplete:
        out.append(INCOMPLETE)
    risky = {k: v for k, v in (info.get("active") or {}).items() if k not in _RISKY_EXCLUDE and v}
    if risky:
        out.append(ACTIVE)
    if int(info.get("embedded") or 0) > 0:
        out.append(EMBEDDED)
    if info.get("extended"):
        out.append(RESOURCES)
    red = info.get("redaction")
    if red == "ok":
        out.append(REDACTION_OK)
    elif red == "unverified":
        out.append(REDACTION_UNVERIFIED)
    elif red == "residue":
        out.append(REDACTION_RESIDUE)
    if info.get("clean_unverified"):
        out.append(CLEAN_UNVERIFIED)
    if info.get("protected"):
        out.append(PROTECTED)
    if not out or all(s[2] == "ok" for s in out):
        if not incomplete and info.get("service_alive", True):
            out.insert(0, CHECKED)
    return out


def summary(states):
    """(Text, Ton) für die Statuszeile: schlechtester Ton gewinnt; «ok» nur, wenn alle Zustände «ok» sind."""
    order = {"bad": 3, "warn": 2, "info": 1, "ok": 0}
    if not states:
        return "", "info"
    tone = max((s[2] for s in states), key=lambda t: order[t])
    return " · ".join(s[1] for s in states), tone


def redaction_verdict(found, unchecked, problems=()):
    """Gesamturteil der Endprüfung einer geschwärzten Datei: "ok" | "unverified" | "residue"."""
    if found or problems:
        return "residue"
    if unchecked:
        return "unverified"
    return "ok"


def _t(text):
    """Übersetzt einen Berichtstext, wenn die Oberfläche Englisch ist. Nur im Programm mit Oberfläche (dort ist
    «theme» schon geladen); im PDF-Dienst und in Tests ohne Oberfläche bleibt der deutsche Text unverändert."""
    th = sys.modules.get("theme")
    return th.tr(text) if th is not None else text


def redaction_report_lines(found, unchecked, n_regions, full_terms, n_image_digests, image_key):
    """
    Zeilen des Schwärzungsberichts nach dem Speichern. Bestätigungen (✓) nur für vollständig geprüfte Teile:
    - Flächen: ✓ nur ohne offene Punkte zu Flächen/Seiten und ohne Fund «Geschwärzte Fläche …»
    - Begriffe/Rohdaten: ✓ nur, wenn kein Begriff gefunden UND keine Datenströme/Anhänge ungeprüft sind
    - Originalbilder: ✓ nur, wenn kein Bildobjekt der Datei übrig ist und kein Bildobjekt ungeprüft blieb
    """
    lines = []
    verdict = redaction_verdict(found, unchecked)
    unc_text = " ".join(unchecked)
    if verdict == "ok":
        lines.append(_t("✓ SCHWÄRZUNG VERIFIZIERT: Alle Prüfungen der gespeicherten Datei vollständig ohne Fund."))
    elif verdict == "unverified":
        lines.append(_t("⚠ SCHWÄRZUNG NICHT VERIFIZIERBAR: Einzelne Inhalte konnten nicht geprüft werden (siehe unten). "
                        "Für diese Inhalte gibt es keine Aussage."))
    else:
        lines.append(_t("⚠ SCHWÄRZUNG MIT BEKANNTEN RESTEN GESPEICHERT (siehe unten)."))
    lines.append(_t("✓ Prüfung unabhängig in einem frischen, isolierten PDF-Dienst an der zurückgelesenen Datei"))
    lines.append(_t("✓ Datei vollständig neu geschrieben: eine Fassung, keine früheren Revisionen, keine nicht "
                    "referenzierten Objekte (geprüft)"))
    if n_regions:
        area_open = any(k.startswith("Geschwärzte Fläche") for k in found) or "Fläche auf Seite" in unc_text
        if area_open:
            lines.append(_t("⚠ %d geschwärzte Fläche(n): nicht alle bestätigt (siehe unten)") % n_regions)
        else:
            lines.append(_t("✓ %d geschwärzte Fläche(n): kein Text mehr vorhanden") % n_regions)
    if full_terms:
        hit = [t for t in full_terms if t in found]
        streams_open = "Datenströme" in unc_text or "Anhang" in unc_text or "Eingebettete" in unc_text \
            or "Dateianhang" in unc_text or "Bildinhalte" in unc_text            # 2.0.2: Bilder ohne OCR
        if hit:
            lines.append(_t("⚠ Begriff(e) noch vorhanden: %s") % ", ".join("«%s»" % t for t in hit[:5]))
        elif streams_open:
            lines.append(_t("⚠ Begriff(e) %s: in allen geprüften Bereichen nicht gefunden – einzelne Datenströme/"
                            "Anhänge/Bildinhalte waren NICHT prüfbar")
                         % ", ".join("«%s»" % t for t in sorted(full_terms)[:5]))
        else:
            lines.append(_t("✓ Begriff(e) %s: nicht mehr im Seitentext, in Metadaten, Lesezeichen, Kommentaren, Feldern, "
                            "Links, Textfeld-Daten, Anhängen, Datenströmen und Rohdaten")
                         % ", ".join("«%s»" % t for t in sorted(full_terms)[:5]))
    if n_image_digests:
        if image_key in found:
            lines.append(_t("⚠ Originalbild(er) aus geschwärzten Flächen noch in der Datei (bewusst so gespeichert)"))
        elif "Bildobjekt" in unc_text:
            lines.append(_t("⚠ Originalbilder: nicht alle Bildobjekte konnten abgeglichen werden"))
        else:
            lines.append(_t("✓ Originalbilder aus den geschwärzten Flächen in keinem Bildobjekt der Datei mehr vorhanden"))
    lines.append(_t("ℹ Nicht per Textsuche prüfbar: Inhalte IN Bildern (z. B. eingescannter Text) und Schriftprogramme. "
                    "Bilder werden nur in den geschwärzten Flächen verändert."))
    if found:
        lines.append("")
        lines.append(_t("GEFUNDENE RESTE (bewusst so gespeichert):"))
        lines += ["⚠ %s: %s" % (_t(k), ", ".join(_t(x) for x in sorted(v))) for k, v in sorted(found.items())]
    if unchecked:
        lines.append("")
        lines.append(_t("NICHT GEPRÜFT (bewusst akzeptiert):"))
        lines += ["⚠ %s" % _t(u) for u in unchecked]
    return verdict, lines
