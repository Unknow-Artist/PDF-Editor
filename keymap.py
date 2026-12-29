# -*- coding: utf-8 -*-
"""
Tastenkürzel: eine Liste aller Befehle mit fester ID, Bereich, Funktion und Standardkürzel, dazu Speichern, Laden und
Anzeige. Gespeichert werden nur Abweichungen vom Standard (QSettings «shortcuts», JSON {ID: Kürzel}; "" = entfernt).
Die IDs hängen nicht am sichtbaren Text, damit ein Sprachwechsel nichts verstellt.
"""
import json
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence

import theme

SETTING = "shortcuts"

# (ID, Bereich, Funktion, Standardkürzel) – Reihenfolge = Reihenfolge in der Tabelle
COMMANDS = [
    ("tool.view", "Werkzeuge", "Lesen / Verschieben", "V"),
    ("tool.select", "Werkzeuge", "Text auswählen & kopieren", "A"),
    ("tool.edit", "Werkzeuge", "Text bearbeiten", "T"),
    ("tool.add", "Werkzeuge", "Text hinzufügen", "N"),
    ("tool.textbox", "Werkzeuge", "Textfeld (mit Umbruch, Rahmen)", "X"),
    ("tool.formula", "Werkzeuge", "Formel", "Z"),
    ("tool.highlight", "Werkzeuge", "Markieren", "M"),
    ("tool.underline", "Werkzeuge", "Unterstreichen", "U"),
    ("tool.strike", "Werkzeuge", "Durchstreichen", "D"),
    ("tool.note", "Werkzeuge", "Notiz / Kommentar", "K"),
    ("tool.ink", "Werkzeuge", "Freihand zeichnen", "P"),
    ("tool.hlpen", "Werkzeuge", "Leuchtstift (Freihand)", "H"),
    ("tool.rect", "Werkzeuge", "Rechteck", "R"),
    ("tool.ellipse", "Werkzeuge", "Ellipse / Kreis", "O"),
    ("tool.line", "Werkzeuge", "Linie", "L"),
    ("tool.arrow", "Werkzeuge", "Pfeil", "W"),
    ("tool.image", "Werkzeuge", "Bild einfügen", "B"),
    ("tool.sign", "Werkzeuge", "Unterschrift", "S"),
    ("tool.stamp", "Werkzeuge", "Stempel", "G"),
    ("tool.redact_text", "Werkzeuge", "Text schwärzen", "J"),
    ("tool.redact", "Werkzeuge", "Bereich schwärzen", "Q"),
    ("tool.form", "Werkzeuge", "Formularfeld erstellen", "F"),
    ("tool.erase", "Werkzeuge", "Radierer (Anmerkung entfernen)", "E"),
    ("file.new", "Datei", "Neues Dokument", "Ctrl+N"),
    ("file.open", "Datei", "Öffnen", "Ctrl+O"),
    ("file.open_new", "Datei", "In neuem Fenster öffnen", "Ctrl+Shift+O"),
    ("file.save", "Datei", "Speichern", "Ctrl+S"),
    ("file.save_as", "Datei", "Speichern unter", "Ctrl+Shift+S"),
    ("file.compress", "Datei", "Verkleinert speichern", ""),
    ("file.protect", "Datei", "Mit Passwort schützen", ""),
    ("file.unprotect", "Datei", "Passwortschutz entfernen", ""),
    ("file.export_images", "Datei", "Seiten als Bilder exportieren", ""),
    ("file.print", "Datei", "Drucken", "Ctrl+P"),
    ("file.sanitize", "Datei", "Dokument bereinigen", ""),
    ("file.privacy", "Datei", "Datenschutz & gespeicherte Daten", ""),
    ("file.quit", "Datei", "Beenden", "Ctrl+Q"),
    ("edit.undo", "Bearbeiten", "Rückgängig", "Ctrl+Z"),
    ("edit.redo", "Bearbeiten", "Wiederholen", "Ctrl+Y"),
    ("edit.copy", "Bearbeiten", "Ausgewähltes Textfeld/Formel bzw. ausgewählten Text kopieren", "Ctrl+C"),
    ("edit.paste", "Bearbeiten", "Kopiertes Textfeld/Formel bzw. Bild aus der Zwischenablage einfügen", "Ctrl+V"),
    ("edit.delete", "Bearbeiten", "Auswahl löschen", "Del"),
    ("edit.find", "Bearbeiten", "Suchen", "Ctrl+F"),
    ("edit.find_next", "Bearbeiten", "Nächster Treffer", "F3"),
    ("edit.find_prev", "Bearbeiten", "Vorheriger Treffer", "Shift+F3"),
    ("edit.mark_hits", "Bearbeiten", "Alle Suchtreffer markieren", ""),
    ("edit.clear_page_marks", "Bearbeiten", "Alle Markierungen der Seite entfernen", ""),
    ("obj.front", "Textfeld/Bild", "Ganz nach vorne", "Ctrl+Home"),
    ("obj.forward", "Textfeld/Bild", "Eine Ebene nach vorne", "Ctrl+PgUp"),
    ("obj.backward", "Textfeld/Bild", "Eine Ebene nach hinten", "Ctrl+PgDown"),
    ("obj.back", "Textfeld/Bild", "Hinter den Text (ganz nach hinten)", "Ctrl+End"),
    ("redact.hits", "Schwärzen", "Alle Suchtreffer schwärzen", ""),
    ("redact.apply", "Schwärzen", "Markierte Bereiche endgültig schwärzen", "Ctrl+Shift+Q"),
    ("redact.clear", "Schwärzen", "Alle Schwärzungs-Markierungen entfernen", ""),
    ("insert.image", "Einfügen", "Bild aus Datei", ""),
    ("insert.signature", "Einfügen", "Unterschrift erstellen", ""),
    ("insert.stamp_text", "Einfügen", "Stempel mit eigenem Text", ""),
]
# fertige Stempel, gleiche Reihenfolge wie dialogs.STAMPS (feste ID, nicht vom übersetzten Text abgeleitet)
STAMP_IDS = ["stamp." + k for k in ("approved", "checked", "done", "paid", "rejected", "confidential", "urgent",
                                    "draft", "copy", "info")]
COMMANDS += [(cid, "Einfügen", "Stempel: " + text, "") for cid, text in zip(STAMP_IDS, (
    "GENEHMIGT", "GEPRÜFT", "ERLEDIGT", "BEZAHLT", "ABGELEHNT", "VERTRAULICH", "DRINGEND", "ENTWURF", "KOPIE",
    "ZUR INFO"))]
COMMANDS += [
    ("insert.watermark", "Einfügen", "Wasserzeichen hinzufügen", ""),
    ("insert.page_numbers", "Einfügen", "Seitenzahlen / Kopf- und Fusszeile", ""),
    ("page.blank_after", "Seiten", "Leere Seite danach einfügen", "Ctrl+Shift+N"),
    ("page.blank_before", "Seiten", "Leere Seite davor einfügen", ""),
    ("page.insert_pdf", "Seiten", "PDF nach aktueller Seite einfügen", "Ctrl+Shift+I"),
    ("page.append_pdf", "Seiten", "PDF anhängen", "Ctrl+Shift+A"),
    ("page.images", "Seiten", "Bilder als Seiten einfügen", ""),
    ("page.up", "Seiten", "Seite nach oben", "Ctrl+Shift+Up"),
    ("page.down", "Seiten", "Seite nach unten", "Ctrl+Shift+Down"),
    ("page.rotate_left", "Seiten", "Links drehen", "Ctrl+L"),
    ("page.rotate_right", "Seiten", "Rechts drehen", "Ctrl+R"),
    ("page.duplicate", "Seiten", "Seite duplizieren", "Ctrl+Shift+D"),
    ("page.delete", "Seiten", "Seite löschen", ""),
    ("page.extract", "Seiten", "Ausgewählte Seiten als neue PDF speichern", ""),
    ("bookmark.add", "Lesezeichen", "Lesezeichen hinzufügen", "Ctrl+B"),
    ("bookmark.rename", "Lesezeichen", "Lesezeichen umbenennen", ""),
    ("bookmark.delete", "Lesezeichen", "Lesezeichen löschen", ""),
    ("view.zoom_in", "Ansicht", "Vergrössern", "Ctrl++"),
    ("view.zoom_out", "Ansicht", "Verkleinern", "Ctrl+-"),
    ("view.fit_width", "Ansicht", "An Breite anpassen", "Ctrl+0"),
    ("view.fit_page", "Ansicht", "Ganze Seite", "Ctrl+9"),
    ("view.actual", "Ansicht", "Originalgrösse (100 %)", "Ctrl+1"),
    ("view.dark_pages", "Ansicht", "PDF-Seiten im dunklen Modus abdunkeln", ""),
    ("view.sidebar", "Ansicht", "Seitenleiste ein/aus", "F4"),
    ("view.bookmarks", "Ansicht", "Lesezeichen anzeigen", ""),
    ("view.comments", "Ansicht", "Kommentarliste", ""),
    ("view.protect_always", "Ansicht", "Alle PDFs in geschützter Ansicht öffnen", ""),
    ("theme.system", "Design", "Farbmodus: Wie Windows (automatisch)", ""),
    ("theme.light", "Design", "Farbmodus: Hell", ""),
    ("theme.dark", "Design", "Farbmodus: Dunkel", ""),
] + [("design." + key, "Design", "Oberfläche: " + label, "") for key, label, _ in theme.DESIGNS] + [
    ("app.settings", "Hilfe", "Einstellungen", "Ctrl+,"),
    ("app.command", "Hilfe", "Befehl suchen", "Ctrl+K"),
    ("help.shortcuts", "Hilfe", "Tastenkürzel anzeigen und ändern", ""),
    ("help.about", "Hilfe", "Über das Programm", ""),
]
IDS = [c[0] for c in COMMANDS]
DEFAULTS = {c[0]: c[3] for c in COMMANDS}
LABELS = {c[0]: c[2] for c in COMMANDS}

# Maus- und Kontextbedienung: feste Zeilen (Bereich, Bedienung, Funktion)
FIXED = [
    ("T+ Text", "Klick, dann tippen", "Direkt auf der Seite schreiben (Esc/Klick daneben = fertig)"),
    ("Textfeld/Bild", "Klick", "Auswählen"),
    ("Textfeld/Bild", "Doppelklick, Enter", "Bearbeiten (Textfeld/Formel)"),
    ("Textfeld/Bild", "Ziehen", "Verschieben"),
    ("Textfeld/Bild", "Rand/Ecke ziehen", "Grösse ändern"),
    ("Textfeld/Bild", "Pfeiltasten (Shift = 10 pt)", "Fein verschieben"),
    ("Textfeld/Bild", "+ / −", "Schrift bzw. Bild grösser/kleiner"),
    ("Textfeld/Bild", "Esc", "Auswahl aufheben"),
    ("Text-Dialog", "Strg+B / Strg+I", "Fett / Kursiv"),
    ("Text-Dialog", "Strg+Shift+↑ / ↓", "Hoch- / Tiefstellen"),
    ("Text-Dialog", "x^y  a_n  x^{…}  a_{…}", "Hoch-/Tiefstellen beim Tippen"),
    ("Schwärzen", "Über Text ziehen", "Buchstaben zur Schwärzung markieren (zeichengenau, Vorschau)"),
    ("Schwärzen", "Bereich aufziehen", "Bereich zur Schwärzung markieren (Vorschau)"),
    ("Seiten", "Rechtsklick auf die Seitenvorschau", "Seite(n) löschen"),
    ("Ansicht", "Strg+Mausrad", "Zoomen"),
]

_DE = {"Ctrl": "Strg", "Del": "Entf", "Home": "Pos1", "End": "Ende", "PgUp": "Bild↑", "PgDown": "Bild↓",
       "Up": "↑", "Down": "↓", "Left": "←", "Right": "→", "Backspace": "Rücktaste", "Ins": "Einfg"}
_EN = {"PgUp": "PgUp", "Up": "↑", "Down": "↓", "Left": "←", "Right": "→"}
_current = dict(DEFAULTS)


def _parts(seq):
    """«Ctrl+Shift++» -> ['Ctrl', 'Shift', '+']"""
    if seq.endswith("++") or seq == "+":
        return [p for p in seq[:-1].split("+") if p] + ["+"]
    return seq.split("+")


def display(seq, lang=None):
    if not seq:
        return ""
    names = _DE if (lang or theme.LANG) == "de" else _EN
    return "+".join(names.get(p, p) for p in _parts(seq))


def current(cid):
    return _current.get(cid, "")


def text(cid):
    return display(current(cid))


def normal(seq):
    """Gültiges Kürzel in Standardschreibweise (eine Tastenkombination) – sonst None."""
    if not isinstance(seq, str) or not seq or len(seq) > 40:
        return None
    q = QKeySequence(seq, QKeySequence.PortableText)
    if q.count() != 1 or q[0].key() in (Qt.Key_unknown, 0):
        return None
    return q.toString(QKeySequence.PortableText) or None


def rejection(seq, alt_menu=()):
    """Warum ein Kürzel nicht vergeben werden darf (deutscher Text) – sonst None."""
    parts = _parts(seq)
    mods, key = set(parts[:-1]), parts[-1]
    if key in ("Esc", "Return", "Enter", "Tab", "Backtab", "Space"):
        return "Esc, Enter, Tab und die Leertaste sind für die Bedienung reserviert."
    if "Ctrl" in mods and "Alt" in mods:
        return "Kombinationen mit AltGr (Strg+Alt) tippen Zeichen und sind deshalb nicht möglich."
    if mods == {"Alt"} and key == "F4":
        return "Alt+F4 schliesst das Fenster und ist reserviert."
    if mods == {"Alt"} and key.upper() in alt_menu:
        return "Diese Alt-Kombination öffnet ein Menü."
    if not mods - {"Shift"} and key in ("Up", "Down", "Left", "Right", "+", "-"):
        return "Pfeiltasten, Plus und Minus bewegen und vergrössern ausgewählte Objekte."
    return None


def effective(overrides):
    """Gültige Belegung: Standard plus Abweichungen. Unbekannte, ungültige, reservierte und doppelte Einträge gelten
    nicht – dann bleibt der Standard."""
    own = {}
    for cid, seq in (overrides or {}).items():
        if cid not in DEFAULTS:
            continue
        if seq == "":
            own[cid] = ""
        else:
            n = normal(seq)
            if n and (not rejection(n) or n == DEFAULTS[cid]):
                own[cid] = n
    while True:
        eff = {cid: own.get(cid, DEFAULTS[cid]) for cid in IDS}
        used = {}
        for cid, seq in eff.items():
            if seq:
                used.setdefault(seq, []).append(cid)
        bad = [cid for group in used.values() if len(group) > 1 for cid in group if cid in own]
        if not bad:
            return eff
        for cid in bad:
            own.pop(cid, None)


def load(settings):
    global _current
    try:
        data = json.loads(str(settings.value(SETTING, "") or "{}"))
    except (ValueError, TypeError):
        data = {}
    _current = effective(data if isinstance(data, dict) else {})
    return dict(_current)


def save(settings, mapping):
    """Ganze Belegung übernehmen; gespeichert werden nur die Abweichungen."""
    global _current
    own = {cid: mapping[cid] for cid in IDS if mapping.get(cid, DEFAULTS[cid]) != DEFAULTS[cid]}
    if own:
        settings.setValue(SETTING, json.dumps(own, sort_keys=True))
    else:
        settings.remove(SETTING)
    _current = effective(own)


def owner(mapping, seq, but=None):
    return next((cid for cid in IDS if cid != but and seq and mapping.get(cid) == seq), None)


def fix(message):
    """Fest geschriebene Kürzel in Hinweisen durch die aktuellen ersetzen (deutsche und englische Schreibweise).
    «Strg+B/I» im Text-Eingabefeld bedeutet fett/kursiv und bleibt."""
    swaps = {}
    for cid in IDS:
        old, new = DEFAULTS[cid], _current[cid]
        if old == new or not old or (len(_parts(old)) == 1 and old not in ("Del", "F3", "F4")):
            continue
        for lang in ("de", "en"):
            swaps[display(old, lang)] = display(new) or theme.tr("nicht belegt")
    if not swaps or not isinstance(message, str):
        return message
    rx = "|".join(re.escape(k) for k in sorted(swaps, key=len, reverse=True))
    return re.sub(r"(?<![\w+])(?:%s)(?![\w+]|/I\b)" % rx, lambda m: swaps[m.group(0)], message)
