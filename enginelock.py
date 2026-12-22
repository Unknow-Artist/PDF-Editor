# -*- coding: utf-8 -*-
"""
Plattformauswahl in engine-build.lock.json (ab 2.1.0) – ohne Abhängigkeiten.

Aufbau der Lock-Datei:
- Oberste Ebene: der Windows-Stand (unverändert seit 2.0.x; build.py unter Windows liest genau diesen).
- platforms["linux-<arch>"]: vollständiger Lock-Eintrag des Linux-Wheels (gleiche Schlüssel wie oben, dazu
  «native_files» = SHA-256 jeder .so im Wheel, die .so-Positivliste der Engine). Geschrieben von
  tools/build_pymupdf.py unter Linux, ohne den Windows-Stand zu verändern.

select() liefert unter Windows das unveränderte Objekt (keine Verhaltensänderung), unter Linux den Eintrag der
eigenen Plattform oder None (fehlt -> «Engine nicht gebaut», wie bisher bei fehlender Datei).
"""
import platform
import sys


def platform_key():
    """Schlüssel der laufenden Plattform, wie ihn build_pymupdf.py schreibt (z. B. «linux-x86_64»)."""
    return "%s-%s" % (sys.platform, platform.machine().lower())


def select(data):
    """Lock-Inhalt (dict aus der Datei) -> Eintrag der laufenden Plattform (oder None)."""
    if data is None or sys.platform == "win32":
        return data
    if not isinstance(data, dict):
        return None
    entry = (data.get("platforms") or {}).get(platform_key())
    return entry if isinstance(entry, dict) else None
