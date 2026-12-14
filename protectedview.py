# -*- coding: utf-8 -*-
"""
Geschützte Ansicht für PDFs unbekannter Herkunft (ab 2.0.2) – ohne Qt und ohne PDF-Engine, damit die Regeln
testbar sind. Orientiert am Konzept «Protected View» professioneller PDF-Programme, OHNE die Sandbox zu ersetzen:
Auch in der geschützten Ansicht und nach der Freigabe läuft jede PDF-Verarbeitung im isolierten PDF-Dienst.

Geschützte Ansicht = das Dokument wird nur dargestellt (lesen, suchen, Text kopieren, drucken, als Kopie
speichern). Alle Operationen, die das Dokument verändern (protocol.OPS[...].mutating), sind gesperrt, bis der
Benutzer ausdrücklich «Bearbeitung aktivieren» wählt. Aktive Inhalte werden ohnehin NIE ausgeführt (keine
JavaScript-Engine, keine Programmstarts, keine Links, keine Anhänge, keine Formularübermittlung, kein Netzwerk).

Ein Dokument wird geschützt geöffnet, wenn mindestens einer dieser Gründe zutrifft:
- Windows-Herkunftsmarkierung («Mark of the Web», Datenstrom Zone.Identifier) mit Zone Internet (3) oder
  Nicht vertrauenswürdig (4) – so markieren Browser, E-Mail-Programme und Entpacker heruntergeladene Dateien,
- Netzwerkpfad (\\\\server\\freigabe\\…),
- Ablage in einem Ordner für temporäre Dateien bzw. Anhänge (%TEMP%, Outlook-/Internet-Zwischenspeicher),
- die PDF enthält aktive Inhalte (JavaScript, Programmstart, automatische Aktionen, unbekannte Aktionen …),
- der Benutzer hat «Alle PDFs in geschützter Ansicht öffnen» eingeschaltet.
"""
import os
import sys

ZONE_INTERNET = 3
ZONE_UNTRUSTED = 4
MAX_ZONE_BYTES = 64 * 1024              # Zone.Identifier ist wenige hundert Bytes gross
_LINK_ONLY = ("Webadresse (Link)",)     # Links allein führen nicht zur geschützten Ansicht (werden nie geöffnet)


def parse_zone_identifier(text):
    """ZoneId aus dem Inhalt eines Zone.Identifier-Datenstroms (INI-Format) oder None."""
    if not isinstance(text, str):
        return None
    section = None
    for line in text.splitlines()[:200]:
        line = line.strip().lstrip("﻿")
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if section == "zonetransfer" and "=" in line:
            k, v = line.split("=", 1)
            if k.strip().lower() == "zoneid":
                try:
                    z = int(v.strip())
                except ValueError:
                    return None
                return z if 0 <= z <= 4 else None
    return None


def zone_id(path):
    """Herkunftszone einer Datei (nur Windows/NTFS; sonst None). Liest höchstens MAX_ZONE_BYTES, interpretiert
    nur Text. Fehlt der Datenstrom, ist die Herkunft unbekannt (None) – das allein führt NICHT zur geschützten
    Ansicht (lokal erstellte Dateien haben keine Markierung)."""
    if sys.platform != "win32" or not path:
        return None
    try:                                                      # pragma: no cover - nur Windows
        with open(path + ":Zone.Identifier", "rb") as f:
            raw = f.read(MAX_ZONE_BYTES + 1)
    except OSError:
        return None
    if len(raw) > MAX_ZONE_BYTES:                             # pragma: no cover - nur Windows
        return None
    for enc in ("utf-8-sig", "utf-16", "latin-1"):            # pragma: no cover - nur Windows
        try:
            return parse_zone_identifier(raw.decode(enc))
        except UnicodeDecodeError:
            continue
    return None                                               # pragma: no cover


def _norm(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def _under(path, base):
    if not base:
        return False
    p, b = _norm(path), _norm(base)
    return p == b or p.startswith(b.rstrip("\\/") + os.sep)


def temp_folders(env=None):
    """Ordner für temporäre Dateien und Anhänge (E-Mail, Browser-Zwischenspeicher)."""
    env = os.environ if env is None else env
    out = [env.get("TEMP"), env.get("TMP")]
    local = env.get("LOCALAPPDATA")
    if local:
        out += [os.path.join(local, "Temp"),
                os.path.join(local, "Microsoft", "Windows", "INetCache"),
                os.path.join(local, "Microsoft", "Windows", "Temporary Internet Files"),
                os.path.join(local, "Packages", "Microsoft.Office.Desktop_8wekyb3d8bbwe", "AC", "INetCache"),
                os.path.join(local, "Microsoft", "Olk", "Attachments")]
    if sys.platform != "win32":
        out += ["/tmp", "/var/tmp"]
    return [p for p in out if p]


def is_network_path(path):
    p = (path or "").replace("/", "\\")
    return p.startswith("\\\\") and not p.startswith("\\\\?\\") or p.lower().startswith("\\\\?\\unc\\")


def reasons(path, active=None, always=False, zone=None, env=None):
    """
    Gründe für die geschützte Ansicht (leere Liste = normal öffnen). zone: bereits ermittelte Herkunftszone
    (Tests); sonst zone_id(path). active: {art: anzahl} aus der Prüfung im PDF-Dienst.
    """
    out = []
    if always:
        out.append("Einstellung «Alle PDFs in geschützter Ansicht öffnen»")
    z = zone_id(path) if zone is None else zone
    if z in (ZONE_INTERNET, ZONE_UNTRUSTED):
        out.append("Datei stammt aus dem Internet oder einer nicht vertrauenswürdigen Quelle (Windows-Markierung)")
    if path and is_network_path(path):
        out.append("Datei liegt auf einem Netzwerkpfad")
    elif path and any(_under(path, t) for t in temp_folders(env)):
        out.append("Datei liegt in einem Ordner für temporäre Dateien oder E-Mail-Anhänge")
    risky = sorted(k for k, v in (active or {}).items() if v and k not in _LINK_ONLY)
    if risky:
        out.append("Aktive Inhalte erkannt (werden nicht ausgeführt): %s" % ", ".join(risky[:6]))
    return out


def blocked(op_name, ops):
    """Ist die Dienst-Operation in der geschützten Ansicht gesperrt? (alle ändernden Operationen)"""
    op = ops.get(op_name)
    return op is None or bool(op.mutating)
