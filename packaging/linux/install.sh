#!/bin/sh
# PDF Editor – Installation unter Linux (ab 2.1.0), als root:   sudo ./paket/install.sh
#
# Besitzprüfung (sinngemäss zu «Program Files» unter Windows): Das Programm liegt danach root-eigen und für niemanden
# ausser root beschreibbar in /opt/pdf-editor. Nur so gelten seine Bibliotheken für die .so-Positivliste als
# unveränderlich; die Oberfläche warnt sichtbar, wenn ihr Programmordner beschreibbar ist.
# Ablauf (bricht bei jeder Abweichung ab):
#   1. SHA256SUMS prüfen (jede Datei); ist eine Signatur vorhanden und PDFEDITOR_SIGN_ALLOWED gesetzt, auch diese.
#   2. Nach /opt/pdf-editor kopieren (vorher alten Stand entfernen), Besitzer root:root, Ordner 0755, Dateien 0644,
#      Programmdateien 0755.
#   3. Nachprüfung: keine Datei/kein Ordner für Gruppe/alle beschreibbar, alles root-eigen.
#   4. Optional: AppArmor-Profil (Ubuntu ab 23.10, nötig für den Benutzer-Namensraum des Dienstes) und systemd-Units.
set -eu
umask 022
HERE=$(cd "$(dirname "$0")/.." && pwd)
DEST=${PDFEDITOR_ZIEL:-/opt/pdf-editor}

[ "$(id -u)" = "0" ] || { echo "Bitte als root ausführen (sudo)." >&2; exit 1; }
cd "$HERE"
echo "== Prüfsummen =="
sha256sum --quiet -c SHA256SUMS
if [ -f SHA256SUMS.sig ] && [ -n "${PDFEDITOR_SIGN_ALLOWED:-}" ]; then
  ssh-keygen -Y verify -f "$PDFEDITOR_SIGN_ALLOWED" -I "${PDFEDITOR_SIGN_IDENTITY:-pdf-editor}" -n pdf-editor \
    -s SHA256SUMS.sig < SHA256SUMS
elif [ -f SHA256SUMS.sig ]; then
  echo "Hinweis: Signatur vorhanden, aber PDFEDITOR_SIGN_ALLOWED nicht gesetzt – Signatur NICHT geprüft." >&2
fi

echo "== Installation nach $DEST =="
rm -rf "$DEST"
mkdir -p "$DEST"
cp -a PDF-Editor/. "$DEST/"
chown -R root:root "$DEST"
find "$DEST" -type d -exec chmod 0755 {} +
find "$DEST" -type f -exec chmod 0644 {} +
chmod 0755 "$DEST/PDF-Editor" "$DEST/PDF-Editor-Dienst/PDF-Editor-Dienst"
mkdir -p "$DEST/docs" && cp paket/SECURITY_LINUX_NIXOS_SANDBOX.md "$DEST/docs/"

echo "== Besitzprüfung =="
BAD=$(find "$DEST" \( -perm -g+w -o -perm -o+w -o ! -user root \) -print | head -5)
[ -z "$BAD" ] || { echo "Nicht sicher installiert (beschreibbar/fremder Besitzer): $BAD" >&2; exit 1; }
for d in "$DEST" "$(dirname "$DEST")"; do
  [ "$(stat -c %u "$d")" = "0" ] || { echo "$d gehört nicht root" >&2; exit 1; }
done

if [ -d /etc/apparmor.d ] && command -v apparmor_parser >/dev/null 2>&1; then
  echo "== AppArmor-Profil (Benutzer-Namensraum des PDF-Dienstes) =="
  sed "s|/opt/pdf-editor|$DEST|g" paket/pdf-editor-dienst > /etc/apparmor.d/pdf-editor-dienst
  apparmor_parser -r /etc/apparmor.d/pdf-editor-dienst
fi

if [ "${PDFEDITOR_SYSTEMD_DIENST:-0}" = "1" ] && command -v systemctl >/dev/null 2>&1; then
  echo "== systemd-Units (PDF-Dienst als Socket-Instanz mit DynamicUser) =="
  getent group pdf-editor >/dev/null || groupadd --system pdf-editor
  sed "s|/opt/pdf-editor|$DEST|g" paket/pdf-editor-dienst@.service > /etc/systemd/system/pdf-editor-dienst@.service
  cp paket/pdf-editor-dienst.socket /etc/systemd/system/
  printf '{"schema": 1, "dienst_socket": "/run/pdf-editor/dienst.sock"}\n' > "$DEST/linux-pfade.json"
  printf '{"schema": 1, "dienst_socket": "/run/pdf-editor/dienst.sock"}\n' > "$DEST/PDF-Editor-Dienst/linux-pfade.json"
  chmod 0644 "$DEST/linux-pfade.json" "$DEST/PDF-Editor-Dienst/linux-pfade.json"
  systemctl daemon-reload
  systemctl enable --now pdf-editor-dienst.socket
  echo "Benutzer brauchen die Gruppe «pdf-editor»: usermod -aG pdf-editor <name>"
fi
ln -sf "$DEST/PDF-Editor" /usr/local/bin/pdf-editor
# ab 2.1.0: Menüeintrag (Suche im Startmenü, «Öffnen mit» für PDFs) und Symbol
install -Dm644 paket/pdf-editor.desktop /usr/share/applications/pdf-editor.desktop
install -Dm644 paket/pdf-editor.png /usr/share/icons/hicolor/256x256/apps/pdf-editor.png
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
echo "Fertig: $DEST (Start: pdf-editor)"
