# -*- coding: utf-8 -*-
"""
Zentrale Ressourcengrenzen des PDF Editors (ab 2.0.1) – EINE Quelle für Oberfläche, PDF-Dienst, Protokoll und
Sandbox. Dieses Modul hat keine Abhängigkeiten (weder Qt noch PDF-Engine) und darf überall geladen werden.

Zwei Stufen:
- Standardgrenzen (STD_*): gelten ohne Rückfrage.
- Harte Höchstgrenzen (MAX_*): werden NIE überschritten. Zwischen Standard- und Höchstgrenze öffnet der
  PDF Editor eine Datei nur nach Warnung und ausdrücklicher Bestätigung des Benutzers («erweiterte Grenzen»).
  Die Sandbox, die Speichergrenze des Dienstes und alle Prüfungen bleiben dabei unverändert aktiv.

Grenzen wirken VOR der Verarbeitung (Grösse, Seiten, Objekte, Anzahl Anhänge) und WÄHREND der Verarbeitung
(begrenztes Entpacken mit laufender Zählung, Pixelgrenzen, Zeitgrenzen je Dienst-Anfrage, Speichergrenze des
Dienst-Prozesses durch das Betriebssystem).
"""

MB = 1024 * 1024

# --------------------------------------------------------------------------
# Dokument (Öffnen)
# --------------------------------------------------------------------------
STD_FILE_BYTES = 200 * MB                 # darüber: Rückfrage
MAX_FILE_BYTES = 512 * MB                 # harte Grenze pro PDF
STD_PAGES = 3_000
MAX_PAGES = 10_000
STD_OBJECTS = 1_000_000
MAX_OBJECTS = 5_000_000
MAX_DOC_BYTES = 2 * MAX_FILE_BYTES        # bearbeitetes Dokument (Wiederherstellungspunkt, Export)
MAX_RENDER_PIXELS = 40_000_000            # Pixel pro gerenderter Seite (~ 6300 x 6300)
PROBE_RENDER_PIXELS = 500_000             # Prüfung beim Öffnen: jede Seite verkleinert darstellen
MAX_ANNOTS_PER_PAGE = 2_000               # Anmerkungen pro Seite (inkl. Formularfelder und Links)
MAX_ANNOTS_TOTAL = 50_000
MAX_WIDGETS = 10_000
MAX_TOC = 100_000
MAX_FIELD_VALUE = 1_000_000               # Zeichen in einem Formularfeld-Wert
MAX_TERM = 200                            # Länge eines Suchbegriffs

# --------------------------------------------------------------------------
# Bilder, Schriften, Rückgängig
# --------------------------------------------------------------------------
MAX_IMAGE_BYTES = 100 * MB                # Bilddatei / Zwischenablage-Rohdaten zum Einfügen
MAX_IMAGE_PIXELS = 100_000_000            # Bildauflösung (100 Megapixel)
MAX_FONT_BYTES = 64 * MB                  # Schriftdatei, die an den Dienst übergeben wird
UNDO_BUDGET_BYTES = 768 * MB              # Speicher für Rückgängig/Wiederholen zusammen

# --------------------------------------------------------------------------
# Eingebettete Dateien / Anhänge
# --------------------------------------------------------------------------
MAX_EMBEDDED_FILES = 1_000                # eingebettete Dateien + Dateianhang-Anmerkungen pro PDF
MAX_EMBEDDED_BYTES = 512 * MB             # angegebene UND rohe Gesamtgrösse
MAX_ATTACHMENT_SEARCH = 50 * MB           # einzelner Anhang: höchstens so viel wird entpackt
MAX_ATTACHMENT_TOTAL = 200 * MB           # alle Anhänge zusammen (entpackt, inkl. verschachtelter)
MAX_ATTACHMENT_TEXT = 10 * MB             # Text pro Anhang, der durchsucht wird
MAX_ATTACHMENT_PDFS = 20                  # so viele eingebettete PDFs werden geöffnet
MAX_ATTACHMENT_DEPTH = 3                  # Verschachtelungstiefe (PDF in PDF in PDF)
MAX_ATTACHMENT_COUNT = 2_000              # Anhänge insgesamt (alle Ebenen)
MAX_ZIP_ENTRIES = 5_000                   # Einträge in einem ZIP/Office-Anhang

# --------------------------------------------------------------------------
# Datenströme entpacken (eigene, begrenzte Decoderkette im Dienst)
# --------------------------------------------------------------------------
MAX_STREAM_DECODE = 64 * MB               # einzelner Inhalts-/Formular-Datenstrom beim Lesen/Bearbeiten
MAX_SCAN_STREAM = 20 * MB                 # Schwärzungsprüfung: je Datenstrom
MAX_SCAN_TOTAL = 300 * MB                 # Schwärzungsprüfung: alle Datenströme zusammen
MAX_FILTER_CHAIN = 8                      # Filter hintereinander in einem Datenstrom
MAX_VERIFY_IMAGE_PIXELS = MAX_IMAGE_PIXELS     # Bildabgleich in der Endprüfung: je Bild
MAX_VERIFY_IMAGES_PIXELS = 2_000_000_000       # Bildabgleich: alle Bilder zusammen (Rechenzeit)

# --------------------------------------------------------------------------
# PDF-Dienst (Sandbox) – vom Betriebssystem durchgesetzt
# --------------------------------------------------------------------------
SERVICE_MEMORY_MB = 4096                  # Windows: Job-Objekt (Prozess- und Jobspeicher)
LINUX_MEMORY_MB = 6144                    # Linux: Adressraum (RLIMIT_AS) – zusätzlich zu memory.max (cgroup v2)
# Rechenzeit: jede Dienst-Anfrage hat eine eigene Zeitgrenze (protocol.py, Op.timeout). Wird sie überschritten,
# beendet die Oberfläche den Dienst (Job-Objekt) und startet bei Bedarf einen neuen.
# Ab 2.0.2 zusätzlich: harte CPU-Obergrenze des Dienst-Jobs (Windows, vom Betriebssystem durchgesetzt) in Prozent
# der GESAMTEN Rechenleistung. 50 % = auf einem Rechner mit 2 Kernen ein voller Kern (die Engine rechnet
# einfädig) – eine präparierte PDF kann den Rechner nicht auslasten, normale Dokumente werden nicht gebremst.
# Bewusst KEINE Grenze der Gesamt-CPU-Zeit je Prozess: der Dienst lebt so lange wie das Fenster, eine solche
# Grenze würde lange Sitzungen ohne Sicherheitsgewinn abbrechen (die Zeitgrenze je Anfrage deckt das ab).
SERVICE_CPU_RATE_PERCENT = 50
# ab 2.1.0 (Linux, cgroup v2 statt Job-Objekt): SERVICE_MEMORY_MB -> memory.max (dazu memory.swap.max = 0),
# SERVICE_CPU_RATE_PERCENT -> cpu.max (Anteil an ALLEN Kernen, gleiche Bedeutung wie unter Windows),
# SERVICE_PIDS_MAX -> pids.max. Der Dienst besteht aus dem Wächterprozess und dem eigentlichen Dienst (PID 1 im
# eigenen PID-Namensraum); neue Prozesse verbietet zusätzlich seccomp, Threads der Engine bleiben möglich.
SERVICE_PIDS_MAX = 16
# Offene Dateien des Dienstes (RLIMIT_NOFILE): Pipes, Engine-Bibliotheken, Python-Module beim Import.
SERVICE_NOFILE = 256


def consistency_problems():
    """Widersprüche zwischen den Grenzen (leer = in Ordnung). Wird vom Selbsttest und den Tests geprüft."""
    p = []
    pairs = [("STD_FILE_BYTES", STD_FILE_BYTES, "MAX_FILE_BYTES", MAX_FILE_BYTES),
             ("STD_PAGES", STD_PAGES, "MAX_PAGES", MAX_PAGES),
             ("STD_OBJECTS", STD_OBJECTS, "MAX_OBJECTS", MAX_OBJECTS),
             ("MAX_SCAN_STREAM", MAX_SCAN_STREAM, "MAX_SCAN_TOTAL", MAX_SCAN_TOTAL),
             ("MAX_ATTACHMENT_SEARCH", MAX_ATTACHMENT_SEARCH, "MAX_ATTACHMENT_TOTAL", MAX_ATTACHMENT_TOTAL),
             ("MAX_ATTACHMENT_TEXT", MAX_ATTACHMENT_TEXT, "MAX_ATTACHMENT_SEARCH", MAX_ATTACHMENT_SEARCH),
             ("MAX_FILE_BYTES", MAX_FILE_BYTES, "MAX_DOC_BYTES", MAX_DOC_BYTES),
             ("PROBE_RENDER_PIXELS", PROBE_RENDER_PIXELS, "MAX_RENDER_PIXELS", MAX_RENDER_PIXELS),
             ("MAX_VERIFY_IMAGE_PIXELS", MAX_VERIFY_IMAGE_PIXELS, "MAX_VERIFY_IMAGES_PIXELS",
              MAX_VERIFY_IMAGES_PIXELS),
             ("MAX_ANNOTS_PER_PAGE", MAX_ANNOTS_PER_PAGE, "MAX_ANNOTS_TOTAL", MAX_ANNOTS_TOTAL)]
    for a, va, b, vb in pairs:
        if not 0 < va <= vb:
            p.append("%s (%d) muss > 0 und <= %s (%d) sein" % (a, va, b, vb))
    # Was der Dienst gleichzeitig im Speicher halten kann, muss unter seiner Speichergrenze bleiben
    peak = MAX_FILE_BYTES + MAX_DOC_BYTES + MAX_ATTACHMENT_SEARCH + MAX_STREAM_DECODE
    if peak >= SERVICE_MEMORY_MB * MB:
        p.append("Gleichzeitiger Speicherbedarf (%d MB) erreicht die Dienst-Speichergrenze" % (peak // MB))
    if MAX_EMBEDDED_FILES > MAX_ATTACHMENT_COUNT:
        p.append("MAX_EMBEDDED_FILES grösser als MAX_ATTACHMENT_COUNT")
    if MAX_STREAM_DECODE < MAX_SCAN_STREAM:
        p.append("MAX_STREAM_DECODE kleiner als MAX_SCAN_STREAM")
    if not 10 <= SERVICE_CPU_RATE_PERCENT <= 100:
        p.append("SERVICE_CPU_RATE_PERCENT (%d) muss zwischen 10 und 100 liegen" % SERVICE_CPU_RATE_PERCENT)
    if not 2 <= SERVICE_PIDS_MAX <= 64:
        p.append("SERVICE_PIDS_MAX (%d) muss zwischen 2 und 64 liegen (Wächter + Dienst + Threads)" % SERVICE_PIDS_MAX)
    if not 64 <= SERVICE_NOFILE <= 4096:
        p.append("SERVICE_NOFILE (%d) muss zwischen 64 und 4096 liegen" % SERVICE_NOFILE)
    if LINUX_MEMORY_MB < SERVICE_MEMORY_MB:
        p.append("LINUX_MEMORY_MB (Adressraum) kleiner als SERVICE_MEMORY_MB (cgroup-Speichergrenze)")
    return p
