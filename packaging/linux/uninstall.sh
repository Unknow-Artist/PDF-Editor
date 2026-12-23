#!/bin/sh
# PDF Editor – Deinstallation unter Linux, als root:   sudo /opt/pdf-editor/uninstall.sh
# Entfernt nur, was install.sh angelegt hat: das Programmverzeichnis (nur mit Markerdatei), den Startbefehl
# (nur wenn er auf dieses Verzeichnis zeigt), Menüeintrag/Symbol, AppArmor-Profil und systemd-Units (nur wenn sie auf
# dieses Verzeichnis verweisen). Persönliche Einstellungen der Benutzer (~/.config) und die Gruppe «pdf-editor» bleiben.
set -eu
main() {
  HERE=$(cd "$(dirname "$0")" && pwd)
  . "$HERE/pfadpruefung.sh"
  [ "$(id -u)" = "0" ] || { echo "Bitte als root ausführen (sudo)." >&2; return 1; }
  DEST=$HERE
  pdf_ziel_pruefen "$DEST" || { echo "ABGEBROCHEN: Verzeichnis nicht zulässig – nichts entfernt." >&2; return 1; }
  [ -f "$DEST/$PDF_MARKER" ] && [ ! -L "$DEST/$PDF_MARKER" ] \
    || { echo "ABGEBROCHEN: Markerdatei $PDF_MARKER fehlt – das ist keine PDF-Editor-Installation." >&2; return 1; }
  cd /

  if command -v systemctl >/dev/null 2>&1 && [ -f /etc/systemd/system/pdf-editor-dienst@.service ] \
     && grep -q -F "$DEST/" /etc/systemd/system/pdf-editor-dienst@.service; then
    echo "systemd-Units entfernen"
    systemctl disable --now pdf-editor-dienst.socket >/dev/null 2>&1 || true
    rm -f /etc/systemd/system/pdf-editor-dienst@.service /etc/systemd/system/pdf-editor-dienst.socket
    systemctl daemon-reload >/dev/null 2>&1 || true
  fi
  if [ -f /etc/apparmor.d/pdf-editor-dienst ] && grep -q -F "$DEST/" /etc/apparmor.d/pdf-editor-dienst; then
    echo "AppArmor-Profil entfernen"
    command -v apparmor_parser >/dev/null 2>&1 && apparmor_parser -R /etc/apparmor.d/pdf-editor-dienst >/dev/null 2>&1 || true
    rm -f /etc/apparmor.d/pdf-editor-dienst
  fi
  if [ -L /usr/local/bin/pdf-editor ] && [ "$(readlink /usr/local/bin/pdf-editor)" = "$DEST/PDF-Editor" ]; then
    rm -f /usr/local/bin/pdf-editor
  fi
  if [ -f /usr/share/applications/pdf-editor.desktop ]; then
    rm -f /usr/share/applications/pdf-editor.desktop /usr/share/icons/hicolor/256x256/apps/pdf-editor.png
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
  fi
  # Zuletzt das Programmverzeichnis (Pfad und Marker wurden oben geprüft)
  rm -rf -- "$DEST"
  echo "PDF Editor wurde entfernt: $DEST"
}
main "$@"
exit $?
