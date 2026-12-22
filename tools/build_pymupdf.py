# -*- coding: utf-8 -*-
"""
Reproduzierbarer Build der gehärteten PDF-Engine (PyMuPDF 1.28.2 + MuPDF 1.28.7) für den PDF Editor.

Warum (Stand 30.11.2026, Details: docs/AENDERUNGEN_2.0.0.md, Abschnitt «PDF-Engine»):
- CVE-2026-112036 (MuPDF Bug 709768, Double Free beim Signieren) ist im Upstream-Commit
  3984925b660afb8a781ddf504021e91be1bc671e behoben. Derselbe Fix ist als Backport
  4d1565c1d07bb4c26f2b8a9bd1350817ca35c9d2 im MuPDF-Release 1.28.7 (Tag vom 17.11.2026) enthalten.
- Keine PyMuPDF-Version auf PyPI enthält MuPDF 1.28.7 (PyMuPDF 1.28.2 -> MuPDF 1.28.2, PyMuPDF 2.2 -> 1.28.6).
- PyMuPDF bleibt bei 1.28.2 (keine neue Hauptversion: Schwärzung und Textposition sind darauf geprüft),
  die native Engine wird gegen MuPDF 1.28.7 gebaut. 1.28.3–1.28.7 enthalten zusätzlich zahlreiche
  Speicherfehler-Korrekturen (u. a. OOB-Schreibzugriffe beim JPEG-Laden und Font-Subsetting).
- Härtung der Engine: PDF-JavaScript (MuJS) wird zur Übersetzungszeit abgeschaltet (FZ_ENABLE_JS 0),
  keine Texterkennung (Tesseract/Leptonica), keine Barcodes (zxing/zint).

Ablauf (fail-closed: jede Abweichung bricht ab):
 1. PyMuPDF-Quellpaket laden und SHA-256 prüfen.
 2. MuPDF per git holen, exakten Commit prüfen, Fix-Commit prüfen, Fix im Quelltext prüfen.
 3. Nur benötigte Fremdbibliotheken (Submodule) holen, Commits gegen die Liste prüfen.
 4. Härtung in include/mupdf/fitz/config.h setzen (genau eine Ersetzung).
 5. Build-Werkzeuge mit Hash-Prüfung installieren (requirements-engine-build.txt), Wheel bauen.
 6. Wheel prüfen (MuPDF-Version, JavaScript abgeschaltet) und engine-build.lock.json schreiben
    (SHA-256 des Wheels, aller Quellen und Werkzeuge). build.py installiert nur genau dieses Wheel.

Voraussetzungen: git, Python 3.11–3.14 in einer virtuellen Umgebung.
  Windows: Visual Studio 2019/2022 mit «Desktopentwicklung mit C++» (devenv.com).
  Linux:   gcc/g++ bzw. clang, make.
Aufruf:  python tools/build_pymupdf.py [--workdir build-engine] [--keep]
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PYMUPDF_VERSION = "1.28.2"
PYMUPDF_SDIST_URL = ("https://files.pythonhosted.org/packages/source/p/pymupdf/pymupdf-%s.tar.gz"
                     % PYMUPDF_VERSION)
PYMUPDF_SDIST_SHA256 = "5e0be7908a715aa20333caddd73f1d6f01e4cd0c26e869fa2dd0b7f344da2249"

MUPDF_GIT = "https://github.com/ArtifexSoftware/mupdf.git"
MUPDF_TAG = "1.28.7"
MUPDF_COMMIT = "7f219ad862f17bb33eb1f4f716a8c03c1b588d9e"
MUPDF_VERSION = "1.28.7"
# Sicherheitskorrekturen, die im gebauten Stand enthalten sein MÜSSEN (Vorfahren von MUPDF_COMMIT)
REQUIRED_FIXES = {
    "4d1565c1d07bb4c26f2b8a9bd1350817ca35c9d2":
        "CVE-2026-112036 / Bug 709768 (Backport von 3984925b660afb8a781ddf504021e91be1bc671e)",
}
UPSTREAM_FIX = "3984925b660afb8a781ddf504021e91be1bc671e"
# Fix im Quelltext: free_char_list setzt den Listenzeiger zurück
FIX_FILE = "source/pdf/pdf-xref.c"
FIX_PATTERN = re.compile(r"free_char_list\(fz_context \*ctx, char_list \*c\)\s*\{[^}]*?fz_free\(ctx, c->list\);\s*"
                         r"c->list = NULL;", re.S)

# Benötigte Submodule mit erwartetem Commit (aus dem MuPDF-Tag 1.28.7). Nicht geholt werden: tesseract,
# leptonica (keine Texterkennung), curl, freeglut (nur MuPDF-Viewer).
SUBMODULES = {
    "thirdparty/brotli": "05d2263409056fde56805e9cdabd2d31a1f1d427",
    "thirdparty/cmark-gfm": "74e0f5b6b62bbdd1e262c92f4bb2c6c871c6307e",
    "thirdparty/extract": "8750ac39c30a0d65119b426b5a491c5b8e8bf674",
    "thirdparty/freetype": "0a0221a1347e2f1e07c395263540026e9a0aa7c7",
    "thirdparty/gumbo-parser": "61bd4e736c3b342e592f65be0d65ec6a0acd8dcb",
    "thirdparty/harfbuzz": "c28ba35a1e6dc4b6b32e2b1d11fd2a408f6c86bb",
    "thirdparty/jbig2dec": "dc15c39bbbddc90f79c14563d2eb5a794106be8f",
    "thirdparty/lcms2": "d69c64417c4a33a4629957fc0e08f4f4c5abcc3d",
    "thirdparty/libjpeg": "627faae398468d5d11e3d694dc325432f734b5c4",
    "thirdparty/mujs": "2c61a7bed7e7625c03c6e82e644a711ac4471c1e",
    "thirdparty/openjpeg": "957029eb875eee1118743f200cb86da9d8289de2",
    "thirdparty/zlib": "da607da739fa6047df13e66a2af6b8bec7c2a498",
    # nur für die Windows-Projektdateien nötig (dort eigene Projekte); Barcodes sind per FZ_ENABLE_BARCODE 0 aus
    "thirdparty/zint": "7a9fdd6cd00cd5bfd0082705d934c13ef84f25e1",
    "thirdparty/zxing-cpp": "742aef959e12a41eda494df78fd567c2e715ff57",
}

# Abweichungen vom MuPDF-1.28.7-Stand (bewusst, geprüft, je mit Begründung). Quelle: dieselben Artifex-Spiegel,
# Commit über das Release-Tag bestätigt. Alle von MuPDF übersetzten Quelldateien (Makelists bzw.
# platform/win32/libthirdparty.vcxproj) existieren in der neuen Version.
SUBMODULE_OVERRIDES = {
    "thirdparty/freetype": {
        "commit": "37515cf56ba3349656049edbed89ffc6f6466f2d",
        "tag": "VER-2-15-0",
        "version": "2.15.0",
        "replaces": "0a0221a1347e2f1e07c395263540026e9a0aa7c7 (2.14.3)",
        "reason": "FreeType 2.14.3 enthält CVE-2026-95512 (CID-Schriftlader, über eingebettete PDF-Schriften "
                  "erreichbar, Korrektur f3ca71c) sowie weitere in 2.15.0 behobene Speicherfehler in Modulen, die "
                  "MuPDF übersetzt (psaux 968af86/1f705ff/df2fb11/79d80ca, type1 adf5284/aa1a10a/2516798, base "
                  "a98c7c2/f01dec5). MuPDF selbst (auch Master, Stand 2026-11-25) verwendet noch 2.14.3.",
    },
    # ab 2.0.1: HarfBuzz 13.0.1 enthält AIKIDO-2026-10356 (Überlauf beim «stch»-Shaping, präparierte Schrift;
    # behoben in 13.1.0) und AIKIDO-2026-10381 (weitere Härtungen gegen fehlerhafte Schriften, 13.1.1).
    # 13.1.1 ist die kleinste korrigierte Version und übersetzt mit denselben Quelldateien wie 13.0.1 (MuPDF
    # Makelists HARFBUZZ_SRC und platform/win32/libharfbuzz.vcxproj); ab 14.x wäre hb-ot-fetch.cc nötig, das
    # MuPDF 1.28.7 nicht übersetzt. Der Artifex-Stand c28ba35a = 13.0.1 + Symbol-Umbenennung (hb-rename.h,
    # damit HarfBuzz nicht mit einer System-HarfBuzz kollidiert); diese Umbenennung wird als Patch
    # HB-ARTIFEX-001 (git diff 13.0.1..c28ba35a, nur src/) auf 13.1.1 angewendet. Neue, nicht umbenannte
    # öffentliche Funktionen in 13.1.1: nur hb_raster_* (von MuPDF nicht übersetzt).
    "thirdparty/harfbuzz": {
        "commit": "70b812d8d2fb4a2b6386c04bfd8565a0fcc05f9b",
        "tag": "13.1.1",
        "version": "13.1.1",
        "replaces": "c28ba35a1e6dc4b6b32e2b1d11fd2a408f6c86bb (13.0.1 + Artifex-Umbenennung)",
        "patch": "patches/HB-ARTIFEX-001-symbol-rename.patch",
        "patch_sha256": "c414bc5e34b38ae0678cfa0d07f6908e2fc9bd9d5d7c6689e6e9974c18e5e65b",
        "reason": "AIKIDO-2026-10356 (stch-Überlauf, Korrekturen 7b7d54e3/708bf4a0) und AIKIDO-2026-10381 "
                  "(CFF/CFF2 2c99665d/07a9ad2e, VarData 91085cd9) in 13.0.1 offen.",
    },
}

# Sicherheitskorrekturen in Fremdbibliotheken, die im gebauten Stand enthalten sein MÜSSEN (Vorfahr des
# Submodul-Commits, per git merge-base geprüft; dafür wird die Historie des Submoduls vollständig geholt).
# cve_check.py wertet «verified_fixes» im Lock aus (Einträge mit fixed_commits in cve_review.json).
THIRDPARTY_REQUIRED_FIXES = {
    "thirdparty/jbig2dec": {
        "cc37d0931aa71582f7128736a068c92cd8712d9b": "CVE-2026-38076 (Bug 709176, SBSYMCODELEN prüfen)",
    },
    "thirdparty/brotli": {
        "b418fa81c48262a86a95332b0bc6d62c30aa78b6": "CVE-2026-111497 (Decoder: ungültigen Datenstrom früher "
                                                    "erkennen)",
    },
    "thirdparty/harfbuzz": {
        "7b7d54e33b8b74a2a146971c3449bd9e6b76cfa6": "AIKIDO-2026-10356 ([arabic] stch-Messung, #5808)",
        "708bf4a0c80b9f323c9a1c8ec00ff9c2cb429b1f": "AIKIDO-2026-10356 ([arabic] stch-Ausdehnung begrenzen, #5823)",
        "2c99665d859dfa18046380622e6bf0f3958cf01e": "AIKIDO-2026-10381 (CFF/CFF2 Pufferüberschreibung, #5825)",
        "07a9ad2ed1521972e94bc8b4811cda3d83fbdd61": "AIKIDO-2026-10381 (CFF-Überlauf, #5826)",
        "91085cd9904aaba9b529f3e3ffaa6da4bcb7f89f": "AIKIDO-2026-10381 (VarData itemCount-Überlauf, #5836)",
    },
}

# Nicht benötigte Dokumentarten der Engine abschalten (ab 2.0.1): Der PDF Editor öffnet ausschliesslich PDF
# (filetype="pdf"). Die Leser für HTML/XHTML, Markdown, EPUB, FB2, MOBI, Text und Office würden fremde Inhalte
# mit dem HTML-Satz (und damit HarfBuzz mit Schriften aus dem Dokument) verarbeiten, falls die Inhaltserkennung
# der Engine eine Datei einer dieser Arten zuordnet. Der HTML-Satz selbst (FZ_ENABLE_HTML_ENGINE) bleibt für
# Rich-Text-Anmerkungen nötig – er verwendet dort nur die in MuPDF eingebauten Schriften.
DISABLED_HANDLERS = ("HTML", "MD", "EPUB", "FB2", "MOBI", "TXT", "OFFICE")

CONFIG_H = "include/mupdf/fitz/config.h"
OP_FILTER_C = "source/pdf/pdf-op-filter.c"
HARDEN = [
    (CONFIG_H, "#ifndef FZ_ENABLE_JS\n#define FZ_ENABLE_JS 1\n",
     "#ifndef FZ_ENABLE_JS\n#define FZ_ENABLE_JS 0 /* PDF Editor: kein PDF-JavaScript (MuJS) */\n"),
    (CONFIG_H, "#if !defined(FZ_ENABLE_BARCODE)\n#define FZ_ENABLE_BARCODE 1\n",
     "#if !defined(FZ_ENABLE_BARCODE)\n#define FZ_ENABLE_BARCODE 0 /* PDF Editor: keine Barcodes */\n"),
    # Linux/macOS: Das Build-Skript von MuPDF gibt «barcode=yes» fest an die make-Befehlszeile
    ("scripts/wrap/__main__.py", "HAVE_PTHREAD=yes verbose=yes barcode=yes'",
     "HAVE_PTHREAD=yes verbose=yes barcode=no'"),
] + [
    # HTML-Satz ausdrücklich behalten (sonst schaltet config.h ihn mit den Dokumentarten ab; Story/Rich-Text-
    # Anmerkungen der PyMuPDF-Schnittstelle brauchen ihn – gemessen nur mit eingebauten Schriften)
    (CONFIG_H, "#ifdef FZ_ENABLE_HTML_ENGINE\n#if FZ_ENABLE_HTML_ENGINE == 0\n",
     "#ifndef FZ_ENABLE_HTML_ENGINE\n#define FZ_ENABLE_HTML_ENGINE 1 /* PDF Editor: HTML-Satz bleibt, "
     "Dokumentarten aus */\n#endif\n#ifdef FZ_ENABLE_HTML_ENGINE\n#if FZ_ENABLE_HTML_ENGINE == 0\n"),
] + [
    (CONFIG_H, "#ifndef FZ_ENABLE_%s\n#define FZ_ENABLE_%s 1\n" % (h, h),
     "#ifndef FZ_ENABLE_%s\n#define FZ_ENABLE_%s 0 /* PDF Editor: nur PDF */\n" % (h, h))
    for h in DISABLED_HANDLERS
] + [
    # ------------------------------------------------------------------------------------------------------
    # Korrektur PDFED-001 (patches/PDFED-001-redaction-text-position.patch): Seit MuPDF 1.28.5 (Commit
    # 5962a9346, «Bug 709556: Fix PDF content stream clean filter») verschiebt das Schwärzen von Text den
    # Rest der Zeile: Nach einem entfernten Zeichen wird die «gesendete» Textposition auf die Position NACH
    # dem entfernten Zeichen gesetzt, obwohl nur der Teil davor ausgegeben wurde. Folge: nachfolgender Text
    # rückt um die Breite des (ersten) entfernten Zeichens nach links. In 1.28.2 korrekt, in 1.28.5–1.28.7
    # und im MuPDF-Master (Stand 2026-11-25) fehlerhaft. Behebung: Position vor dem entfernten Zeichen merken
    # und als gesendete Position verwenden. Nachweis: tests/engine_test.py «Textposition nach Schwärzen».
    (OP_FILTER_C, "\tpdf_filter_options *global_options;\n\tfz_path *path;\n} pdf_sanitize_processor;\n",
     "\tpdf_filter_options *global_options;\n\tfz_path *path;\n"
     "\t/* PDF Editor PDFED-001: Textposition vor einem entfernten Zeichen */\n"
     "\tfz_matrix seg_end_tm;\n\tint seg_end_set;\n} pdf_sanitize_processor;\n"),
    (OP_FILTER_C, "\twhile (buf < end)\n\t{\n\t\tint uni;\n\n\t\t*inc = pdf_decode_cmap(fontdesc->encoding, buf, end, &cpt);",
     "\twhile (buf < end)\n\t{\n\t\tint uni;\n\t\tfz_matrix tm_before = p->tos.tm; /* PDF Editor PDFED-001 */\n\n"
     "\t\t*inc = pdf_decode_cmap(fontdesc->encoding, buf, end, &cpt);"),
    (OP_FILTER_C, "\t\tmcid_char(ctx, p, uni, remove);\n\t\tif (remove)\n\t\t\treturn;\n",
     "\t\tmcid_char(ctx, p, uni, remove);\n\t\tif (remove)\n\t\t{\n"
     "\t\t\t/* PDF Editor PDFED-001: ausgegeben wurde nur bis VOR dieses Zeichen */\n"
     "\t\t\tp->seg_end_tm = tm_before;\n\t\t\tp->seg_end_set = 1;\n\t\t\treturn;\n\t\t}\n"),
    (OP_FILTER_C, "\t\tfz_matrix initial_tm = p->tos.tm;\n\t\tfilter_string_to_segment(ctx, p, buf, len, &j, &inc);",
     "\t\tfz_matrix initial_tm = p->tos.tm;\n\t\tp->seg_end_set = 0; /* PDF Editor PDFED-001 */\n"
     "\t\tfilter_string_to_segment(ctx, p, buf, len, &j, &inc);"),
    (OP_FILTER_C, "\t\t\tp->tos.tm = new_tm;\n\t\t\tp->sent_tm = p->tos.tm;\n\t\t}\n\t\tj += inc;",
     "\t\t\tp->tos.tm = new_tm;\n"
     "\t\t\t/* PDF Editor PDFED-001: gesendet ist das Ende des Abschnitts, nicht die Position nach dem\n"
     "\t\t\t * entfernten Zeichen (sonst rückt der Rest der Zeile nach links). */\n"
     "\t\t\tp->sent_tm = p->seg_end_set ? p->seg_end_tm : p->tos.tm;\n\t\t}\n\t\tj += inc;"),
]

# Windows (platform/win32, Visual-Studio-Projekte): Dort ist Texterkennung fest eingeschaltet
# (HAVE_TESSERACT/HAVE_LEPTONICA in libmupdf.vcxproj, Projektverweis auf libtesseract). Die Umgebungsvariable
# PYMUPDF_SETUP_MUPDF_TESSERACT=0 ändert unter Windows nur den Namen des Build-Ordners. Damit auch die
# Windows-Engine ohne Tesseract/Leptonica gebaut wird (deren Quellen werden gar nicht geholt), werden die
# Definitionen entfernt (alle Vorkommen, danach muss keines mehr übrig sein) und der Projektverweis gelöscht
# (genau eine Ersetzung). Unter Linux sind die Dateien unbenutzt; die Änderung ist dort wirkungslos.
WIN_LIBMUPDF = "platform/win32/libmupdf.vcxproj"
HARDEN += [
    (WIN_LIBMUPDF,
     '    <ProjectReference Include="libtesseract.vcxproj">\n'
     '      <Project>{ac0bda38-89b9-4703-a77d-8049ac3a0d04}</Project>\n'
     '      <ReferenceOutputAssembly>false</ReferenceOutputAssembly>\n'
     '    </ProjectReference>\n', ""),
]
# ab 2.1.0: Korrektur PDFED-002 (patches/PDFED-002-freetype-ulabs.patch): FreeType 2.15.0 (SUBMODULE_OVERRIDES)
# klammert das Argument des Makros ULABS nicht. FT_Matrix_Check berechnet damit |xx*yy - xy*yx| falsch
# (0UL - (FT_ULong)xx * yy - xy * yx), lehnt jede gedrehte Matrix mit negativer Determinante ab, und
# FT_Set_Transform (neu in 2.15.0) ersetzt sie still durch die Einheitsmatrix. MuPDF übergibt wegen der
# gespiegelten y-Achse immer eine negative Determinante: Jeder nicht achsenparallele Text (gedrehte
# Wasserzeichen, Stempel, gedrehte Seiteninhalte) wurde als riesige ungedrehte Glyphen (1024 pt) gezeichnet.
# Upstream behoben (FreeType-Master, Commit 3e8df65, 2026-10-26: identische Zeile), noch in keinem Release.
FT_CALC_H = "thirdparty/freetype/include/freetype/internal/ftcalc.h"
HARDEN += [
    (FT_CALC_H,
     "#define ULABS( a )  ( a >= 0 ? (FT_ULong)a : 0UL - (FT_ULong)a )\n"
     "#define  UABS( a )  ( a >= 0 ?  (FT_UInt)a : 0U  -  (FT_UInt)a )\n",
     "/* PDF Editor PDFED-002: Argumente geklammert (wie FreeType-Master 3e8df65) */\n"
     "#define ULABS( a )  ( (a) >= 0 ? (FT_ULong)(a) : 0UL - (FT_ULong)(a) )\n"
     "#define  UABS( a )  ( (a) >= 0 ?  (FT_UInt)(a) : 0U  -  (FT_UInt)(a) )\n"),
]
# ab 2.1.2: Korrektur PDFED-003 (patches/PDFED-003-text-span-growth.patch): fz_grow_text_span vergrössert die
# Glyph-Liste eines Textabschnitts um je 36 Einträge (lineares Wachstum -> jedes realloc kopiert alles). Unter
# Windows (HeapReAlloc kopiert) wird das quadratisch: eine Seite mit 2 Mio. Zeichen in einem Abschnitt brauchte
# zum Darstellen und für die Textauswertung jeweils über 80 s (Linux/glibc: 1,6 s, mremap kopiert nicht) – eine
# manipulierte PDF blockierte damit den Dienst bis zur Zeitgrenze. Jetzt geometrisch (×1,5) mit Obergrenze.
TEXT_C = "source/fitz/text.c"
HARDEN += [
    (TEXT_C,
     "\twhile (span->len + n > new_cap)\n\t\tnew_cap = new_cap + 36;\n",
     "\t/* PDF Editor PDFED-003: geometrisch wachsen (vorher +36: quadratische Laufzeit, unter Windows Minuten) */\n"
     "\twhile (span->len + n > new_cap)\n\t{\n"
     "\t\tif (new_cap > 0x3fffffff)\n\t\t\tfz_throw(ctx, FZ_ERROR_LIMIT, \"text span too long\");\n"
     "\t\tnew_cap = new_cap < 36 ? 36 : new_cap + new_cap / 2;\n\t}\n"),
]
HARDEN_ALL = [
    (WIN_LIBMUPDF, "HAVE_TESSERACT;", ""),
    (WIN_LIBMUPDF, "HAVE_LEPTONICA;", ""),
]

LOCK_FILE = ROOT / "engine-build.lock.json"


def log(msg):
    print("[engine] %s" % msg, flush=True)


def fail(msg):
    print("[engine] FEHLER: %s" % msg, file=sys.stderr, flush=True)
    sys.exit(1)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, cwd=None, env=None, capture=False):
    log("$ %s" % " ".join(str(c) for c in cmd))
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, check=False,
                       stdout=subprocess.PIPE if capture else None, stderr=subprocess.STDOUT if capture else None,
                       text=True if capture else None)
    if r.returncode != 0:
        if capture and r.stdout:
            print(r.stdout[-4000:])
        fail("Befehl fehlgeschlagen (%d): %s" % (r.returncode, cmd[0]))
    return r.stdout if capture else ""


# core.longpaths: Git für Windows darf Pfade über 260 Zeichen anlegen. Nötig, sobald der Projektordner tiefer liegt
# (z. B. C:\Users\<Name>\Documents\…): HarfBuzz enthält Testdateien mit sehr langen Namen, sonst bricht der
# Checkout mit «Filename too long» ab. Gilt auch für die von git gestarteten Unterbefehle (Submodule).
GIT_BASE = ["git", "-c", "advice.detachedHead=false", "-c", "protocol.file.allow=never", "-c", "core.longpaths=true"]


def git(args, cwd, capture=True):
    """git-Befehl. Wegen des Teil-Klons (--filter=blob:none) können auch lesende Befehle (show, checkout, …)
    Daten nachladen – bei einem Fehler wird daher wie bei git_net mehrfach versucht (Netz-Aussetzer)."""
    import time
    cmd = GIT_BASE + list(args)
    for attempt in range(1, NET_TRIES + 1):
        log("$ %s" % " ".join(str(c) for c in cmd))
        r = subprocess.run([str(c) for c in cmd], cwd=cwd, check=False,
                           stdout=subprocess.PIPE if capture else None,
                           stderr=subprocess.PIPE if capture else None, text=True if capture else None)
        if r.returncode == 0:
            return (r.stdout or "").strip() if capture else ""
        err = (r.stderr or "") if capture else ""
        if capture and err:
            print(err[-2000:], end="" if err.endswith("\n") else "\n")
        net = any(m in err for m in ("Could not resolve host", "unable to access", "promisor remote",
                                     "Connection", "timed out", "early EOF", "RPC failed"))
        if attempt == NET_TRIES or (capture and not net):     # sicher kein Netzfehler: nicht wiederholen
            fail("Befehl fehlgeschlagen (%d): git %s%s" % (r.returncode, args[0],
                 " – " + NO_NET_HELP % "github.com" if net else ""))
        log("git %s fehlgeschlagen (%d) – neuer Versuch in %d s (%d/%d)"
            % (args[0], r.returncode, NET_WAIT, attempt, NET_TRIES - 1))
        time.sleep(NET_WAIT)


NET_HOSTS = ("github.com", "files.pythonhosted.org")
NET_TRIES = 4                 # Versuche je Netzwerkschritt (kurze Aussetzer, z. B. Hyper-V «Default Switch»)
NET_WAIT = 15                 # Sekunden zwischen den Versuchen
NO_NET_HELP = ("Keine Internetverbindung – %s kann nicht erreicht werden. Der Engine-Bau lädt die Quellen von "
               "github.com und pypi.org. Bitte die Verbindung prüfen (PowerShell: Resolve-DnsName github.com; "
               "Hyper-V-VM: Netzwerkkarte am «Default Switch») und build.bat erneut starten. Bereits Geladenes "
               "bleibt erhalten.")


def check_network():
    """Vor dem ersten Download: Namen auflösen (mit Wiederholung). Ohne Netz klare Meldung statt git-Fehler."""
    import socket
    import time
    for host in NET_HOSTS:
        for attempt in range(1, NET_TRIES + 1):
            try:
                socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
                break
            except OSError as ex:
                if attempt == NET_TRIES:
                    fail(NO_NET_HELP % host)
                log("%s nicht erreichbar (%s) – neuer Versuch in %d s (%d/%d)"
                    % (host, ex.__class__.__name__, NET_WAIT, attempt, NET_TRIES - 1))
                time.sleep(NET_WAIT)
    log("Internetverbindung vorhanden (%s)" % ", ".join(NET_HOSTS))


def git_net(args, cwd, before_retry=None):
    """git-Befehl mit Netzwerkzugriff: bei Fehler bis zu NET_TRIES Versuche (gleicher Befehl, gleiche
    Prüfungen danach). before_retry: Aufräumen vor dem nächsten Versuch (z. B. halbfertiger Klon)."""
    import time
    cmd = GIT_BASE + list(args)
    for attempt in range(1, NET_TRIES + 1):
        log("$ %s" % " ".join(str(c) for c in cmd))
        r = subprocess.run([str(c) for c in cmd], cwd=cwd, check=False)
        if r.returncode == 0:
            return
        if attempt == NET_TRIES:
            fail("Befehl fehlgeschlagen (%d): git %s – %s" % (r.returncode, args[0], NO_NET_HELP % "github.com"))
        log("git %s fehlgeschlagen (%d) – neuer Versuch in %d s (%d/%d)"
            % (args[0], r.returncode, NET_WAIT, attempt, NET_TRIES - 1))
        time.sleep(NET_WAIT)
        if before_retry:
            before_retry()


def fetch_sdist(work):
    dst = work / ("pymupdf-%s.tar.gz" % PYMUPDF_VERSION)
    if not dst.exists() or sha256_file(dst) != PYMUPDF_SDIST_SHA256:
        log("Lade %s" % PYMUPDF_SDIST_URL)
        tmp = dst.with_suffix(".part")
        import time
        for attempt in range(1, NET_TRIES + 1):
            try:
                with urllib.request.urlopen(PYMUPDF_SDIST_URL, timeout=120) as r, open(tmp, "wb") as f:
                    shutil.copyfileobj(r, f)
                break
            except OSError as ex:
                if attempt == NET_TRIES:
                    fail("Download fehlgeschlagen (%s) – %s" % (ex.__class__.__name__,
                                                               NO_NET_HELP % "files.pythonhosted.org"))
                log("Download fehlgeschlagen (%s) – neuer Versuch in %d s" % (ex.__class__.__name__, NET_WAIT))
                time.sleep(NET_WAIT)
        tmp.replace(dst)                  # geprüft wird unten (SHA-256), unabhängig vom Versuch
    got = sha256_file(dst)
    if got != PYMUPDF_SDIST_SHA256:
        fail("SHA-256 des PyMuPDF-Quellpakets stimmt nicht: %s" % got)
    log("PyMuPDF-Quellpaket geprüft (SHA-256 %s…)" % got[:16])
    out = work / ("pymupdf-%s" % PYMUPDF_VERSION)
    if out.exists():
        shutil.rmtree(out)
    with tarfile.open(dst, "r:gz") as tf:
        for m in tf.getmembers():          # keine absoluten Pfade, kein «..», keine Links
            p = Path(m.name)
            if p.is_absolute() or ".." in p.parts or m.issym() or m.islnk():
                fail("Unsicherer Eintrag im Quellpaket: %s" % m.name)
        tf.extractall(work, filter="data") if hasattr(tarfile, "data_filter") else tf.extractall(work)
    return out


def fetch_mupdf(work):
    src = work / "mupdf"
    if not (src / ".git").exists():
        if src.exists():
            shutil.rmtree(src)                                  # Rest eines abgebrochenen Klons
        git_net(["clone", "--filter=blob:none", "--no-checkout", MUPDF_GIT, str(src)], cwd=work,
                before_retry=lambda: shutil.rmtree(src, ignore_errors=True))
    git_net(["fetch", "--tags", "origin"], cwd=src)
    tag_commit = git(["rev-parse", "refs/tags/%s^{commit}" % MUPDF_TAG], cwd=src)
    if tag_commit != MUPDF_COMMIT:
        fail("Tag %s zeigt auf %s statt %s" % (MUPDF_TAG, tag_commit, MUPDF_COMMIT))
    git(["checkout", "--force", MUPDF_COMMIT], cwd=src, capture=False)
    git(["clean", "-ffdx"], cwd=src, capture=False)              # sauberer Build (keine alten Objekte)
    head = git(["rev-parse", "HEAD"], cwd=src)
    if head != MUPDF_COMMIT:
        fail("MuPDF-Checkout ist %s statt %s" % (head, MUPDF_COMMIT))
    for fix, what in REQUIRED_FIXES.items():
        r = subprocess.run(["git", "merge-base", "--is-ancestor", fix, MUPDF_COMMIT], cwd=src)
        if r.returncode != 0:
            fail("Sicherheitskorrektur fehlt: %s (%s)" % (fix, what))
        log("Korrektur enthalten: %s – %s" % (fix[:12], what))
    # Backport und Upstream-Fix ändern dieselbe Zeile identisch
    a = git(["show", "--format=", list(REQUIRED_FIXES)[0], "--", FIX_FILE], cwd=src)
    b = git(["show", "--format=", UPSTREAM_FIX, "--", FIX_FILE], cwd=src)
    pick = lambda t: [l for l in t.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    if pick(a) != pick(b) or pick(a) != ["+\tc->list = NULL;"]:
        fail("Backport entspricht nicht dem Upstream-Fix %s" % UPSTREAM_FIX)
    text = (src / FIX_FILE).read_text(encoding="utf-8", errors="replace")
    if not FIX_PATTERN.search(text):
        fail("Fix für CVE-2026-112036 im Quelltext nicht gefunden (%s)" % FIX_FILE)
    log("Fix für CVE-2026-112036 im Quelltext bestätigt (%s)" % FIX_FILE)
    # Submodule: nur die benötigten, Commits müssen exakt stimmen
    git(["submodule", "sync"], cwd=src, capture=False)
    for path, want in sorted(SUBMODULES.items()):
        tree = git(["ls-tree", MUPDF_COMMIT, path], cwd=src).split()
        if len(tree) < 3 or tree[2] != want:
            fail("Submodul %s: erwartet %s, im MuPDF-Commit %s" % (path, want, tree[2] if len(tree) > 2 else "?"))
        if (src / path / ".git").exists():          # erneuter Bau: Änderungen eines früheren Laufs verwerfen
            git(["reset", "--hard", "--quiet"], cwd=src / path, capture=False)       # (z. B. angewendete Patches)
            git(["clean", "-ffdx", "--quiet"], cwd=src / path, capture=False)
        git_net(["submodule", "update", "--init", "--force", "--depth", "1", "--", path], cwd=src)
        got = git(["rev-parse", "HEAD"], cwd=src / path)
        if got != want:
            fail("Submodul %s ist %s statt %s" % (path, got, want))
    for path, ov in sorted(SUBMODULE_OVERRIDES.items()):
        sub = src / path
        git_net(["fetch", "--depth", "1", "origin", "refs/tags/%s:refs/tags/%s" % (ov["tag"], ov["tag"])],
                cwd=sub)
        tagc = git(["rev-parse", "refs/tags/%s^{commit}" % ov["tag"]], cwd=sub)
        if tagc != ov["commit"]:
            fail("Submodul %s: Tag %s zeigt auf %s statt %s" % (path, ov["tag"], tagc, ov["commit"]))
        git(["checkout", "--force", "--detach", ov["commit"]], cwd=sub, capture=False)
        got = git(["rev-parse", "HEAD"], cwd=sub)
        if got != ov["commit"]:
            fail("Submodul %s ist %s statt %s" % (path, got, ov["commit"]))
        log("Abweichung: %s auf %s (%s) – %s" % (path, ov["version"], ov["commit"][:12], ov["reason"][:80]))
    for path, fixes in sorted(THIRDPARTY_REQUIRED_FIXES.items()):
        sub = src / path
        if git(["rev-parse", "--is-shallow-repository"], cwd=sub) == "true":
            git_net(["fetch", "--unshallow", "origin"], cwd=sub)
        head = git(["rev-parse", "HEAD"], cwd=sub)
        for fix, what in fixes.items():
            r = subprocess.run(["git", "merge-base", "--is-ancestor", fix, head], cwd=sub)
            if r.returncode != 0:
                fail("Sicherheitskorrektur fehlt in %s: %s (%s)" % (path, fix, what))
            log("Korrektur enthalten: %s %s – %s" % (path, fix[:12], what))
    for path in sorted(SUBMODULES):
        git(["clean", "-ffdx"], cwd=src / path, capture=False)       # keine alten Objekte in Fremdbibliotheken
    for path, ov in sorted(SUBMODULE_OVERRIDES.items()):
        if not ov.get("patch"):
            continue
        patch = ROOT / ov["patch"]
        if sha256_file(patch) != ov["patch_sha256"]:
            fail("Patch %s hat nicht die erwartete Prüfsumme" % ov["patch"])
        git(["apply", "--whitespace=nowarn", str(patch)], cwd=src / path, capture=False)
        log("Patch angewendet: %s auf %s" % (ov["patch"], path))
    log("%d Fremdbibliotheken mit geprüftem Commit geholt" % len(SUBMODULES))
    return src


def harden(src):
    """Härtungen setzen (je genau eine Ersetzung). Rückgabe {datei: sha256}."""
    out = {}
    for rel, old, new in HARDEN:
        p = src / rel
        raw = p.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")
        if not new or new not in text:
            n = text.count(old)
            if n != 1:
                fail("Härtung nicht eindeutig anwendbar in %s: %r" % (rel, old[:40]))
            text = text.replace(old, new)
        p.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
        out[rel] = sha256_file(p)
    for rel, old, new in HARDEN_ALL:
        p = src / rel
        raw = p.read_bytes().decode("utf-8")
        if old not in raw:
            fail("Härtung nicht anwendbar in %s (nicht gefunden): %r" % (rel, old))
        text = raw.replace(old, new)
        if old in text:
            fail("Härtung unvollständig in %s: %r" % (rel, old))
        p.write_bytes(text.encode("utf-8"))
        out[rel] = sha256_file(p)
    for rel, old, _new in HARDEN:
        if not _new and old in (src / rel).read_bytes().decode("utf-8").replace("\r\n", "\n"):
            fail("Härtung nicht wirksam in %s: %r" % (rel, old[:40]))
    log("Härtung gesetzt: FZ_ENABLE_JS 0, FZ_ENABLE_BARCODE 0, barcode=no, nur PDF (%s aus); Korrektur PDFED-001 "
        "(Textposition beim Schwärzen); Korrektur PDFED-002 (FreeType ULABS, gedrehter Text); Korrektur PDFED-003 (Textabschnitte linear); Windows-Projekte ohne Tesseract/Leptonica" % "/".join(DISABLED_HANDLERS))
    return out


def install_tools():
    if sys.prefix == sys.base_prefix:
        fail("Bitte in einer virtuellen Umgebung ausführen (python -m venv .venv-engine).")
    req = ROOT / "requirements-engine-build.txt"
    run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--require-hashes",
         "--only-binary=:all:", "--no-deps", "-r", str(req)])
    return sha256_file(req)


TOOLCHAIN = {}


def _vswhere():
    p = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / \
        "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    return p if p.is_file() else None


def _vs_installs(rng):
    """Installationsordner von Visual Studio im Versionsbereich rng mit C++-Werkzeugen und devenv.com."""
    vswhere = _vswhere()
    if not vswhere:
        return []
    r = subprocess.run([str(vswhere), "-products", "*", "-version", rng, "-requires",
                        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                       capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines():
        p = Path(line.strip())
        if line.strip() and (p / "Common7" / "IDE" / "devenv.com").is_file():
            out.append(p)
    return out


def _has_v142(vs):
    """VS 2022 mit Toolset v142 (VS-2019-Buildtools, von MuPDF 1.28.7 in den Projekten festgelegt)."""
    return (vs / "MSBuild" / "Microsoft" / "VC" / "v160" / "Platforms" / "x64" / "PlatformToolsets" / "v142").is_dir()


VS_RANGES = {"2022": "[17.0,18.0)", "2026": "[18.0,19.0)"}


def windows_toolchain(check_only=False):
    """Windows: Visual-Studio-Version wählen (Rückgabe: zusätzliche Umgebungsvariablen für den Wheel-Bau).
      - PDFED_VS_YEAR=2022|2026: genau diese Version.
      - ohne Angabe (Standard): Visual Studio 2026, falls installiert (so am 08.12.2026 unter Windows 11 26H2
        gebaut und geprüft), sonst VS 2022 mit Toolset v142 (Projekte unverändert) – Meldung und Eintrag im Lock.
    VS 2026: devenv.com dieser Installation (PYMUPDF_SETUP_DEVENV) und der von PyMuPDF/MuPDF vorgesehene Weg für
    neuere Versionen (PYMUPDF_SETUP_MUPDF_VS_UPGRADE=1: MuPDF kopiert die – bereits gehärteten – Projektdateien
    nach platform/win32-vs-upgrade und lässt sie von devenv /upgrade auf das eigene Toolset umstellen).
    Quellen, Versionen und Härtungen bleiben in jedem Fall unverändert."""
    if sys.platform != "win32":
        return {}
    year = os.environ.get("PDFED_VS_YEAR", "").strip()
    if year and year not in VS_RANGES:
        fail("PDFED_VS_YEAR=%s wird nicht unterstützt (erlaubt: %s)" % (year, ", ".join(VS_RANGES)))
    if not _vswhere():
        fail("Visual Studio wurde nicht gefunden (vswhere.exe fehlt). Benötigt: Visual Studio 2022 mit "
             "«Desktopentwicklung mit C++» und der Einzelkomponente «MSVC v142 – VS 2019 C++-x64/x86-Buildtools» "
             "oder Visual Studio 2026 mit «Desktopentwicklung mit C++».")
    vs22, vs26 = _vs_installs(VS_RANGES["2022"]), _vs_installs(VS_RANGES["2026"])
    auto = False
    if not year:
        if vs26:                                    # Standard: Visual Studio 2026 (so am 08.12.2026 geprüft)
            year, auto = "2026", True
        elif any(_has_v142(v) for v in vs22):
            if not check_only:
                log("Visual Studio 2022 mit Toolset v142 (kein Visual Studio 2026 gefunden)")
                TOOLCHAIN.update({"visual_studio": "2022 (Toolset v142, Projekte unverändert)", "vs_upgrade": False})
            return {}
        elif vs22:
            fail("Visual Studio 2022 ist vorhanden, aber ohne «MSVC v142 – VS 2019 C++-x64/x86-Buildtools» "
                 "(von MuPDF 1.28.7 verlangt). Bitte im Visual Studio Installer unter «Ändern» → «Einzelne "
                 "Komponenten» nachinstallieren – oder Visual Studio 2026 mit «Desktopentwicklung mit C++» verwenden.")
        else:
            fail("Kein Visual Studio mit «Desktopentwicklung mit C++» gefunden (2022 oder 2026).")
    found = vs26 if year == "2026" else [v for v in vs22 if _has_v142(v)]
    if year == "2022" and vs22 and not found:
        fail("Visual Studio 2022 ohne «MSVC v142 – VS 2019 C++-x64/x86-Buildtools» (von MuPDF 1.28.7 verlangt) – "
             "bitte nachinstallieren oder PDFED_VS_YEAR weglassen bzw. auf 2026 setzen.")
    if not found:
        fail("Visual Studio %s mit «Desktopentwicklung mit C++» wurde nicht gefunden." % year)
    if check_only:
        return {}
    devenv = str(found[0] / "Common7" / "IDE" / "devenv.com")
    log("Visual Studio %s%s: %s%s" % (year, " (Standard)" if auto else "",
                                     devenv, " – Projekte werden per devenv /upgrade umgestellt" if year != "2022" else ""))
    TOOLCHAIN.update({"visual_studio": year, "devenv": devenv, "vs_upgrade": year != "2022", "automatic": auto})
    env = {"PYMUPDF_SETUP_DEVENV": devenv, "WDEV_VS_YEAR": year}
    if year != "2022":
        env["PYMUPDF_SETUP_MUPDF_VS_UPGRADE"] = "1"
    return env


def build_wheel(sdist_dir, mupdf_dir, out_dir, src_epoch):
    env = dict(os.environ)
    env.update({
        "PYMUPDF_SETUP_MUPDF_BUILD": str(mupdf_dir),
        "PYMUPDF_SETUP_MUPDF_TESSERACT": "0",
        "PYMUPDF_SETUP_MUPDF_TGZ": "",
        "SOURCE_DATE_EPOCH": str(src_epoch),
        "PIPCL_SHOW_ENV": "0",
        "mujs": "no",          # GNU make (Linux): MuJS gar nicht erst übersetzen
        "tesseract": "no",
        "PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""),
    })
    env.update(windows_toolchain())
    # ab 2.1.0: engine-dist enthält Wheels MEHRERER Plattformen (Windows: win_amd64, Linux: linux_x86_64). Gebaut wird
    # in einen leeren Unterordner; danach ersetzt das neue Wheel nur das Wheel derselben Plattform – das Wheel der
    # anderen Plattform bleibt unberührt (bis 2.0.2 wurde engine-dist ganz gelöscht).
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / (".neu-%s-%s" % (sys.platform, platform.machine().lower()))
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir()
    run([sys.executable, "-m", "pip", "wheel", "--disable-pip-version-check", "--no-input", "--no-build-isolation",
         "--no-deps", "--wheel-dir", str(tmp_dir), str(sdist_dir)], env=env)
    built = sorted(tmp_dir.glob("pymupdf-%s-*.whl" % PYMUPDF_VERSION))
    if len(built) != 1:
        fail("Erwartet genau ein Wheel, gefunden: %s" % [w.name for w in built])
    tag = built[0].name.rsplit("-", 1)[-1]                        # z. B. win_amd64.whl / linux_x86_64.whl
    for old in out_dir.glob("pymupdf-*-%s" % tag):
        old.unlink()
    built[0].replace(out_dir / built[0].name)
    shutil.rmtree(tmp_dir)
    return out_dir / built[0].name


CHECK = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import pymupdf as fz
m = fz.mupdf
doc = fz.open()
doc.new_page()
pdoc = fz._as_pdf_document(doc)
m.pdf_enable_js(pdoc)
# PDFED-001: Nach dem Schwärzen eines Zeichens bleibt der Rest der Zeile an seiner Position
t = fz.open()
pg = t.new_page()
pg.insert_text((72, 100), "AAAA X BBBB", fontsize=12, fontname="helv")
def xs(page):
    return [(c["c"], round(c["origin"][0], 2)) for b in page.get_text("rawdict")["blocks"] for l in b.get("lines", [])
            for s in l["spans"] for c in s["chars"] if c["c"] == "B"]
before = xs(pg)
x = pg.search_for("X")[0]
pg.add_redact_annot(x)
pg.apply_redactions(images=0, graphics=0, text=0)
# PDFED-002: gedrehter Text wird gedreht und in richtiger Grösse gerastert (FreeType ULABS / FT_Set_Transform).
# Vergleich mit den Konturen (fz_outline_glyph, unabhängig vom Rasterpfad): Fläche des Textes in Pixeln.
def ink(page):
    pm = page.get_pixmap(dpi=40, alpha=False, colorspace=fz.csGRAY)
    return sum(1 for v in pm.samples if v < 128) / float(pm.width * pm.height)
rot = {}
for ang in (0, 45):
    r = fz.open()
    rp = r.new_page(width=595, height=842)
    tw = fz.TextWriter(rp.rect)
    tw.append((150, 421), "VERTRAULICH", font=fz.Font("helv"), fontsize=40)
    tw.write_text(rp, color=(0, 0, 0), morph=(fz.Point(297, 421), fz.Matrix(ang)))
    rot[ang] = ink(rp)
# PDFED-003: lange Textabschnitte in linearer Zeit (2.1.2). 400'000 Zeichen in einem Tj: vorher unter Windows ~3 s
# (quadratisch, 2 Mio. ~80 s), danach deutlich unter 1 s auf jeder Plattform.
import time
_body = b"BT /F1 12 Tf 72 720 Td (" + b"A" * 400000 + b") Tj ET"
_g = fz.open(); _gp = _g.new_page(); _gx = _g.get_new_xref(); _g.update_object(_gx, "<< >>"); _g.update_stream(_gx, _body)
_g.xref_set_key(_gp.xref, "Contents", "%d 0 R" % _gx)
_g.xref_set_key(_gp.xref, "Resources", "<< /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >>")
_t0 = time.time(); _gp.get_textpage(); _gp.get_pixmap(dpi=36); _span_s = time.time() - _t0
# ab 2.0.1: andere Dokumentarten als PDF sind nicht übersetzt (nur PDF wird geöffnet)
other_types = {}
for ft, data in (("html", b"<html><body><p>x</p></body></html>"), ("epub", b"PK\x03\x04"),
                 ("txt", b"text"), ("md", b"# x"), ("fb2", b"<FictionBook/>")):
    try:
        fz.open(stream=data, filetype=ft)
        other_types[ft] = "geöffnet"
    except Exception:
        other_types[ft] = "abgelehnt"
print(json.dumps({"mupdf": fz.VersionFitz, "pymupdf": fz.VersionBind, "other_types": other_types,
                  "js_supported_after_enable": int(m.pdf_js_supported(pdoc)),
                  "redaction_keeps_position": before == xs(pg) and "X" not in pg.get_text() and len(before) == 4,
                  "rotated_text_ok": rot[0] > 0 and rot[45] < 2 * rot[0], "rotated_ink": [rot[0], rot[45]],
                  "long_span_seconds": _span_s,
                  "file": fz.__file__}))
"""


def check_wheel(wheel, work):
    tmp = work / "wheel-check"
    if tmp.exists():
        shutil.rmtree(tmp)
    with zipfile.ZipFile(wheel) as z:
        for n in z.namelist():
            p = Path(n)
            if p.is_absolute() or ".." in p.parts:
                fail("Unsicherer Eintrag im Wheel: %s" % n)
        z.extractall(tmp)
    out = subprocess.run([sys.executable, "-I", "-c", CHECK, str(tmp)], cwd=str(work),
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if out.returncode != 0:
        print(out.stderr[-3000:])
        fail("Das gebaute Wheel lässt sich nicht laden")
    info = json.loads(out.stdout.strip().splitlines()[-1])
    if info["mupdf"] != MUPDF_VERSION or info["pymupdf"] != PYMUPDF_VERSION:
        fail("Falsche Versionen im Wheel: %s" % info)
    if info["js_supported_after_enable"] != 0:
        fail("PDF-JavaScript ist in der gebauten Engine NICHT abgeschaltet")
    if not info["redaction_keeps_position"]:
        fail("Korrektur PDFED-001 wirkt nicht: Schwärzen verschiebt nachfolgenden Text")
    if not info.get("rotated_text_ok"):
        fail("Korrektur PDFED-002 wirkt nicht: gedrehter Text wird falsch gerastert (Schwärzung 0°/45°: %s)"
             % info.get("rotated_ink"))
    if info.get("long_span_seconds") is None or info["long_span_seconds"] > 1.5:
        fail("Korrektur PDFED-003 wirkt nicht: 400'000 Zeichen in einem Textabschnitt brauchen %.1f s"
             % (info.get("long_span_seconds") or -1))
    if any(v != "abgelehnt" for v in info["other_types"].values()):
        fail("Andere Dokumentarten als PDF sind in der Engine noch aktiv: %s" % info["other_types"])
    if not str(info["file"]).startswith(str(tmp)):
        fail("Prüfung hat nicht das gebaute Wheel geladen: %s" % info["file"])
    info["_dir"] = str(tmp)                     # für die Symbolprüfung (thirdparty_info), danach gelöscht
    log("Wheel geprüft: MuPDF %s, PyMuPDF %s, JavaScript abgeschaltet, Textposition beim Schwärzen korrekt, "
        "gedrehter Text korrekt, lange Textabschnitte in linearer Zeit (PDFED-003)"
        % (info["mupdf"], info["pymupdf"]))
    return info


# Eingebaute Drittbibliotheken: Version aus den Quellen (Datei, Muster), Lizenz, ob gelinkt.
# «linked» folgt aus der Build-Konfiguration (FZ_ENABLE_JS 0 -> kein MuJS; barcode=no -> kein zint/zxing;
# tesseract=no). Unter Linux wird das zusätzlich an den Symbolen der gebauten Bibliothek bestätigt.
THIRDPARTY = [
    # (name, ordner, [(datei, regex mit gruppen, format)], lizenz, linked, symbol)
    ("FreeType", "thirdparty/freetype", [("include/freetype/freetype.h",
                                          r"FREETYPE_MAJOR\s+(\d+).*?FREETYPE_MINOR\s+(\d+).*?FREETYPE_PATCH\s+(\d+)",
                                          "{0}.{1}.{2}")], "FTL OR GPL-2.0-or-later", True, "FT_Init_FreeType"),
    ("HarfBuzz", "thirdparty/harfbuzz", [("src/hb-version.h", r'#define HB_VERSION_STRING "([^"]+)"', "{0}")],
     "MIT", True, "hb_buffer_create"),
    ("OpenJPEG", "thirdparty/openjpeg", [("NEWS.md", r"## OpenJPEG (\d+\.\d+\.\d+)", "{0}")], "BSD-2-Clause",
     True, None),
    ("jbig2dec", "thirdparty/jbig2dec", [("jbig2.h", r"JBIG2_VERSION_MAJOR \((\d+)\).*?JBIG2_VERSION_MINOR \((\d+)\)",
                                          "{0}.{1}")], "AGPL-3.0-or-later", True, "jbig2_ctx_new_imp"),
    ("lcms2mt (Little CMS, Artifex-Fork)", "thirdparty/lcms2",
     [("include/lcms2mt.h", r"#define LCMS_VERSION\s+\((\d)(\d)(\d)\d", "{0}.{1}{2}")], "MIT", True,
     "cmsCreateContext"),
    ("libjpeg (IJG)", "thirdparty/libjpeg", [("jversion.h", r'#define JVERSION\s+"([^"]+)"', "{0}")], "IJG", True,
     "jpeg_read_header"),
    ("zlib", "thirdparty/zlib", [("zlib.h", r'#define ZLIB_VERSION "([^"]+)"', "{0}")], "Zlib", True, "inflateInit_"),
    ("Brotli", "thirdparty/brotli", [("c/common/version.h",
                                      r"BROTLI_VERSION_MAJOR (\d+).*?BROTLI_VERSION_MINOR (\d+).*?BROTLI_VERSION_PATCH (\d+)",
                                      "{0}.{1}.{2}")], "MIT", True, "BrotliDecoderDecompress"),
    ("Gumbo", "thirdparty/gumbo-parser", [("configure.ac", r"AC_INIT\(\[gumbo\], \[([^\]]+)\]", "{0}")],
     "Apache-2.0", True, "gumbo_parse"),
    ("cmark-gfm", "thirdparty/cmark-gfm", [("CMakeLists.txt",
                                            r"PROJECT_VERSION_MAJOR (\d+)\).*?PROJECT_VERSION_MINOR (\d+)\).*?"
                                            r"PROJECT_VERSION_PATCH (\d+)\).*?PROJECT_VERSION_GFM (\d+)\)",
                                            "{0}.{1}.{2}.gfm.{3}")], "BSD-2-Clause", True,
     "cmark_parse_document"),
    ("extract (Artifex)", "thirdparty/extract", [], "AGPL-3.0-or-later", True, "extract_begin"),
    ("MuJS", "thirdparty/mujs", [("mujs.h", r"JS_VERSION_MAJOR (\d+).*?JS_VERSION_MINOR (\d+).*?JS_VERSION_PATCH (\d+)",
                                  "{0}.{1}.{2}")], "ISC", False, "js_newcfunction"),
    ("zint", "thirdparty/zint", [], "BSD-3-Clause", False, "ZBarcode_Create"),
    ("zxing-cpp", "thirdparty/zxing-cpp", [], "Apache-2.0", False, None),
]


def thirdparty_info(mupdf_dir, wheel_dir=None):
    """Versionen der eingebauten Drittbibliotheken aus den Quellen; unter Linux gelinkt-Prüfung über Symbole."""
    syms = None
    if wheel_dir and sys.platform.startswith("linux") and shutil.which("nm"):
        libs = sorted(Path(wheel_dir).rglob("libmupdf.so*"))
        if libs:
            out = subprocess.run(["nm", "-D", "--defined-only", str(libs[0])], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True).stdout
            syms = out
    res = []
    for name, folder, pats, lic, linked, sym in THIRDPARTY:
        ver = None
        for rel, rx, fmt in pats:
            f = mupdf_dir / folder / rel
            if f.exists():
                m = re.search(rx, f.read_text(encoding="utf-8", errors="replace"), re.S)
                if m:
                    ver = fmt.format(*m.groups())
                    break
        ov = SUBMODULE_OVERRIDES.get(folder)
        item = {"name": name, "path": folder, "version": ver or "unbekannt (keine Versionsangabe in den Quellen)",
                "commit": ov["commit"] if ov else SUBMODULES.get(folder), "license": lic, "linked": linked}
        if ov:
            item["override"] = {"replaces": ov["replaces"], "reason": ov["reason"]}
        if folder in THIRDPARTY_REQUIRED_FIXES:
            item["verified_fixes"] = dict(THIRDPARTY_REQUIRED_FIXES[folder])   # in fetch_mupdf geprüft
        if syms is not None and sym:
            found = re.search(r"\b\w*%s\b" % re.escape(sym), syms) is not None
            item["linked_check"] = "Symbol %s %s" % (sym, "gefunden" if found else "nicht gefunden")
            if found != linked:
                fail("Gelinkt-Prüfung widerspricht der Build-Konfiguration: %s (%s)" % (name, item["linked_check"]))
        res.append(item)
    return res


def linux_toolchain():
    """
    ab 2.1.0 (nur Linux): Werkzeugkette für den Lock festhalten – Compiler, Linker, make, C-Bibliothek, Distribution.
    Fehlt ein Pflichtwerkzeug (cc/c++/make/nm), bricht der Bau ab (fail-closed: ohne nm keine Gelinkt-Prüfung).
    """
    if not sys.platform.startswith("linux"):
        return {}

    def first_line(cmd):
        try:
            r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            return None
        out = (r.stdout or "").strip().splitlines()
        return out[0].strip() if r.returncode == 0 and out else None
    tc = {}
    for key, cmd in (("cc", [os.environ.get("CC", "cc"), "--version"]),
                     ("cxx", [os.environ.get("CXX", "c++"), "--version"]),
                     ("make", ["make", "--version"]), ("ld", ["ld", "--version"]), ("nm", ["nm", "--version"])):
        v = first_line(cmd)
        if v is None and key in ("cc", "cxx", "make", "nm"):
            fail("Werkzeug fehlt für den Linux-Engine-Bau: %s (%s)" % (key, cmd[0]))
        tc[key] = v or "unbekannt"
    libc = platform.libc_ver()
    tc["libc"] = "%s %s" % libc if libc[0] else "unbekannt"
    try:
        rel = dict(ln.rstrip("\n").split("=", 1) for ln in open("/etc/os-release", encoding="utf-8")
                   if "=" in ln)
        tc["distribution"] = rel.get("PRETTY_NAME", "?").strip('"')
    except OSError:
        tc["distribution"] = "unbekannt (kein /etc/os-release)"
    tc["kernel"] = platform.release()
    tc["machine"] = platform.machine()
    tc["automatic"] = True
    return tc


def wheel_native_files(wheel):
    """
    ab 2.1.0: SHA-256 jeder nativen Datei (.so/.pyd/.dll) im Wheel – Grundlage der .so-Positivliste der Engine.
    Der PDF-Dienst prüft im Quellmodus die geladenen Engine-Bibliotheken gegen genau diese Liste
    (dllguard.engine_manifest_from_lock), im fertigen Programm erzeugt build_linux.py die Positivliste des Ordners.
    """
    out = {}
    with zipfile.ZipFile(wheel) as z:
        for n in sorted(z.namelist()):
            base = n.rsplit("/", 1)[-1].lower()
            if base.endswith((".so", ".pyd", ".dll")) or ".so." in base:
                out[n] = hashlib.sha256(z.read(n)).hexdigest()
    if not out:
        fail("Das Wheel enthält keine nativen Bibliotheken – unerwarteter Inhalt")
    return out


def write_lock(lock):
    """
    Lock schreiben. Windows: ganze Datei = Windows-Stand (wie bisher), ein vorhandener «platforms»-Eintrag (Linux)
    bleibt erhalten. Linux (ab 2.1.0): der Windows-Stand auf
    oberster Ebene bleibt UNVERÄNDERT erhalten (build.py unter Windows liest nur diesen); der Linux-Stand steht
    unter platforms["linux-<arch>"]. Fehlt die Datei, wird nur der Plattformeintrag angelegt.
    """
    if sys.platform == "win32":
        # Windows-Stand wie bisher auf oberster Ebene; ein vorhandener Linux-Eintrag (platforms) bleibt erhalten
        try:
            old = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
            if isinstance(old, dict) and isinstance(old.get("platforms"), dict):
                lock = dict(lock, platforms=old["platforms"])
        except (OSError, ValueError):
            pass
        LOCK_FILE.write_text(json.dumps(lock, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return
    try:
        existing = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
        if not isinstance(existing, dict):
            fail("engine-build.lock.json hat kein gültiges Format – wird nicht überschrieben")
    except FileNotFoundError:
        existing = {"schema": 1}
    except ValueError:
        fail("engine-build.lock.json ist kein gültiges JSON – wird nicht überschrieben")
    plats = existing.setdefault("platforms", {})
    plats[lock["platform"]] = lock
    existing["platforms"] = dict(sorted(plats.items()))
    LOCK_FILE.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def default_workdir():
    """build-engine im Projekt. Windows: liegt das Projekt tief (z. B. C:\\Users\\<Name>\\Documents\\…), wird ein
    kurzer Ordner unter %LOCALAPPDATA%\\PDFEditor-Build\\<Kennung> verwendet – MuPDF und HarfBuzz enthalten sehr
    lange Pfade, und Visual Studio/Compiler stossen sonst an die 260-Zeichen-Grenze. Der Ordner gehört dem
    angemeldeten Benutzer (wie das Projekt); die Kennung leitet sich aus dem Projektpfad ab."""
    local = ROOT / "build-engine"
    if sys.platform != "win32" or len(str(local)) <= 40 or not os.environ.get("LOCALAPPDATA"):
        return local
    tag = hashlib.sha256(str(ROOT).lower().encode("utf-8")).hexdigest()[:10]
    return Path(os.environ["LOCALAPPDATA"]) / "PDFEditor-Build" / tag


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--workdir", default=None,
                    help="Arbeitsordner (Standard: build-engine im Projekt; unter Windows bei tiefem Projektordner "
                         "automatisch ein kurzer Ordner unter %%LOCALAPPDATA%%\\PDFEditor-Build)")
    ap.add_argument("--keep", action="store_true", help="Arbeitsordner behalten")
    ap.add_argument("--reuse-wheel", action="store_true",
                    help="Entwicklung: vorhandenes Wheel in engine-dist nur prüfen statt neu bauen "
                         "(im Lock vermerkt; build.py --release lehnt das ab)")
    a = ap.parse_args()
    if not ((3, 11) <= sys.version_info[:2] <= (3, 14)):
        fail("Python 3.11–3.14 benötigt")
    work = Path(a.workdir).resolve() if a.workdir else default_workdir()
    work.mkdir(parents=True, exist_ok=True)
    log("Arbeitsordner: %s" % work)
    tools_hash = install_tools()
    check_network()
    windows_toolchain(check_only=True)    # Visual Studio VOR den Downloads prüfen (klare Meldung, kein Abbruch spät)
    sdist_dir = fetch_sdist(work)
    mupdf_dir = fetch_mupdf(work)
    config_hash = harden(mupdf_dir)
    epoch = int(git(["log", "-1", "--format=%ct", MUPDF_COMMIT], cwd=mupdf_dir))
    existing = sorted((ROOT / "engine-dist").glob("pymupdf-%s-*.whl" % PYMUPDF_VERSION))
    # ab 2.1.0: nur das Wheel DIESER Plattform (engine-dist enthält Windows- und Linux-Wheel)
    own_tag = "-win_amd64.whl" if sys.platform == "win32" else "-linux_%s.whl" % platform.machine().lower()
    existing = [w for w in existing if w.name.endswith(own_tag)]
    if a.reuse_wheel and len(existing) == 1:
        wheel = existing[0]
        log("Vorhandenes Wheel wird nur geprüft (--reuse-wheel): %s" % wheel.name)
    else:
        wheel = build_wheel(sdist_dir, mupdf_dir, ROOT / "engine-dist", epoch)
    info = check_wheel(wheel, work)
    third = thirdparty_info(mupdf_dir, info.pop("_dir", None))
    lock = {
        "schema": 1,
        "created": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "platform": "%s-%s" % (sys.platform, platform.machine().lower()),
        "python": platform.python_version(),
        "wheel": wheel.name,
        "wheel_sha256": sha256_file(wheel),
        "pymupdf": {"version": PYMUPDF_VERSION, "sdist_url": PYMUPDF_SDIST_URL, "sdist_sha256": PYMUPDF_SDIST_SHA256},
        "mupdf": {"version": MUPDF_VERSION, "git": MUPDF_GIT, "tag": MUPDF_TAG, "commit": MUPDF_COMMIT,
                  "required_fixes": REQUIRED_FIXES, "upstream_fix": UPSTREAM_FIX,
                  "submodules": SUBMODULES, "hardened_files_sha256": config_hash,
                  "hardening": ["FZ_ENABLE_JS=0", "FZ_ENABLE_BARCODE=0", "tesseract=no", "mujs=no (make)",
                                "win32: HAVE_TESSERACT/HAVE_LEPTONICA entfernt, kein libtesseract"]
                  + ["FZ_ENABLE_%s=0" % h for h in DISABLED_HANDLERS],
                  "patches": {"PDFED-001": "source/pdf/pdf-op-filter.c – Textposition nach entfernten Zeichen "
                                           "(Regression seit 1.28.5, Commit 5962a9346)",
                              "PDFED-002": "thirdparty/freetype/include/freetype/internal/ftcalc.h – ULABS-Argument "
                                           "geklammert (FreeType 2.15.0, gedrehter Text; upstream 3e8df65)",
                              "PDFED-003": "source/fitz/text.c – fz_grow_text_span wächst geometrisch statt um "
                                           "je 36 Einträge (quadratische Laufzeit unter Windows, DoS)",
                              "HB-ARTIFEX-001": "thirdparty/harfbuzz – Artifex-Symbolumbenennung (hb-rename.h) "
                                                "auf HarfBuzz 13.1.1"}},
        "thirdparty": third,
        "submodule_overrides": SUBMODULE_OVERRIDES,
        "thirdparty_required_fixes": THIRDPARTY_REQUIRED_FIXES,
        "build_tools_requirements_sha256": tools_hash,
        "toolchain": TOOLCHAIN if sys.platform == "win32" else linux_toolchain(),
        "reused_wheel": bool(a.reuse_wheel and len(existing) == 1),
        "check": info,
    }
    if sys.platform != "win32":
        lock["native_files"] = wheel_native_files(wheel)          # .so-Positivliste der Engine (ab 2.1.0)
        lock["mupdf"]["hardening"] = [h for h in lock["mupdf"]["hardening"] if not h.startswith("win32:")]
    write_lock(lock)
    log("Fertig: %s (SHA-256 %s)" % (wheel, lock["wheel_sha256"]))
    log("Lock-Datei: %s" % LOCK_FILE)
    shutil.rmtree(work / "wheel-check", ignore_errors=True)


if __name__ == "__main__":
    main()
