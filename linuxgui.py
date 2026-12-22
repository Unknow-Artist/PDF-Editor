# -*- coding: utf-8 -*-
"""
Anzeige-Server unter Linux (ab 2.1.0) – ohne Qt-Import, damit es VOR QApplication aufgerufen werden kann.

Wayland trennt die Fenster der Programme: Ein Programm kann weder die Eingaben noch den Bildschirminhalt eines
anderen Programms lesen, und die Zwischenablage gibt der Compositor nur an das Fenster mit dem Fokus. Unter X11 ist das
nicht so: Jedes Programm derselben Sitzung kann Tastatureingaben mitlesen, Bildschirmfotos aller Fenster machen und die
Zwischenablage jederzeit lesen. Der PDF Editor bevorzugt darum Wayland und zeigt unter X11 eine deutlich sichtbare
Sicherheitswarnung (die Sandbox des PDF-Dienstes ist davon nicht betroffen – das betrifft die Oberfläche).

- prefer_wayland(): vor QApplication – in einer Wayland-Sitzung Qt auf «wayland» stellen (Rückfall auf xcb nur, wenn
  das Wayland-Plugin fehlt; dann warnt warning_text()). Eine ausdrückliche Wahl (QT_QPA_PLATFORM) bleibt bestehen.
- warning_text(platform_name): Warnung für die Statusleiste/den Hinweis beim Start, oder None.
"""
import os
import sys

X11_PLATFORMS = ("xcb",)


def prefer_wayland(environ=None):
    """Qt-Plattform vor QApplication festlegen. Rückgabe: wirksamer Wert von QT_QPA_PLATFORM (oder None)."""
    env = os.environ if environ is None else environ
    if not sys.platform.startswith("linux"):
        return env.get("QT_QPA_PLATFORM")
    if env.get("QT_QPA_PLATFORM"):
        return env["QT_QPA_PLATFORM"]                     # ausdrücklich gewählt (z. B. offscreen in Tests)
    if env.get("WAYLAND_DISPLAY") or env.get("XDG_SESSION_TYPE", "").lower() == "wayland":
        env["QT_QPA_PLATFORM"] = "wayland;xcb"
    return env.get("QT_QPA_PLATFORM")


def session_kind(platform_name, environ=None):
    """«wayland», «xwayland» (X11-Programm in einer Wayland-Sitzung), «x11» oder «andere»."""
    env = os.environ if environ is None else environ
    name = (platform_name or "").lower()
    if name.startswith("wayland"):
        return "wayland"
    if name in X11_PLATFORMS:
        return "xwayland" if env.get("WAYLAND_DISPLAY") else "x11"
    return "andere"


def warning_text(platform_name, environ=None):
    """Sichtbare Sicherheitswarnung unter X11 (None unter Wayland, offscreen, Windows)."""
    if not sys.platform.startswith("linux"):
        return None
    kind = session_kind(platform_name, environ)
    if kind == "x11":
        return ("Sicherheitswarnung: Der PDF Editor läuft unter X11. Unter X11 können andere Programme dieser "
                "Sitzung Tastatureingaben mitlesen, Bildschirmfotos dieses Fensters machen und die Zwischenablage "
                "lesen. Für vertrauliche Dokumente bitte eine Wayland-Sitzung verwenden.")
    if kind == "xwayland":
        return ("Sicherheitswarnung: Der PDF Editor läuft über XWayland (X11), obwohl eine Wayland-Sitzung aktiv ist "
                "(Qt-Wayland-Plugin fehlt oder QT_QPA_PLATFORM=xcb). Andere X11-Programme können Eingaben und "
                "Fensterinhalte mitlesen. Bitte das Qt-Wayland-Plugin installieren.")
    return None
