#!/bin/sh
# PDF Editor – Installation unter Linux (ab 2.1.2 gehärtet), als root:   sudo ./paket/install.sh
#
# Besitzprüfung (sinngemäss zu «Program Files» unter Windows): Das Programm liegt danach root-eigen und für niemanden
# ausser root beschreibbar in /opt/pdf-editor. Nur so gelten seine Bibliotheken für die .so-Positivliste als
# unveränderlich; die Oberfläche warnt sichtbar, wenn ihr Programmordner beschreibbar ist.
#
# Ablauf (bricht bei jeder Abweichung ab, ohne eine vorhandene Installation zu verändern):
#   1. Installationsziel streng prüfen (paket/pfadpruefung.sh): absolut, keine Symlinks, letzter Ordner «pdf-editor…»,
#      keine Systemverzeichnisse, nur sichere Zeichen; ein vorhandenes Ziel wird nur ersetzt, wenn es die Markerdatei
#      dieser Installation trägt (oder leer ist) – ein fremdes Verzeichnis wird nie angefasst.
#   2. Signatur PFLICHT: SHA256SUMS.sig und PDFEDITOR_SIGN_ALLOWED (root-eigene allowed_signers-Datei) müssen vorhanden
#      sein und stimmen; danach jede Datei gegen SHA256SUMS, und das Paket darf keine Datei enthalten, die nicht
#      in SHA256SUMS steht.
#   3. Vorbereitung in einem Staging-Ordner neben dem Ziel (gleiches Dateisystem), Rechte setzen, Nachprüfung.
#   4. Aktivierung durch Umbenennen (alter Stand wird als «.alt» beiseitegestellt); bei jedem späteren Fehler
#      Rollback auf den alten Stand. Erst nach vollständigem Erfolg wird der alte Stand gelöscht.
#   5. Optional: AppArmor-Profil und systemd-Units (Teil des Rollbacks).
# Nur für Testbauten ohne Signatur:  --unsigniert-test  (nur mit PDFEDITOR_ZIEL ausserhalb von /opt/pdf-editor;
#   nie für Release-Pakete) – Prüfsummen werden trotzdem verlangt.
# Nur prüfen, nichts ändern (auch ohne root nutzbar):  --nur-pruefen
set -eu
umask 022
HERE=$(cd "$(dirname "$0")/.." && pwd)
UNSIGNIERT=0
NUR_PRUEFEN=0
for a in "$@"; do
  case $a in
    --unsigniert-test) UNSIGNIERT=1;;
    --nur-pruefen) NUR_PRUEFEN=1;;
    *) echo "Unbekannte Option: $a" >&2; exit 2;;
  esac
done
STANDARD_ZIEL=/opt/pdf-editor
DEST=${PDFEDITOR_ZIEL:-$STANDARD_ZIEL}

# shellcheck source=pfadpruefung.sh
. "$HERE/paket/pfadpruefung.sh"

fail() { echo "ABGEBROCHEN: $*" >&2; exit 1; }

[ "$NUR_PRUEFEN" = "1" ] || [ "$(id -u)" = "0" ] || { echo "Bitte als root ausführen (sudo)." >&2; exit 1; }

echo "== Installationsziel prüfen =="
pdf_ziel_pruefen "$DEST" || fail "Installationsziel unzulässig – nichts wurde verändert."
DEST=$PDF_ZIEL
PARENT=$PDF_PARENT
echo "Ziel: $DEST"

cd "$HERE"
echo "== Signatur und Prüfsummen =="
[ -f SHA256SUMS ] && [ ! -L SHA256SUMS ] || fail "SHA256SUMS fehlt."
if [ "$UNSIGNIERT" = "1" ]; then
  [ "$DEST" != "$STANDARD_ZIEL" ] || fail "--unsigniert-test ist für das Standardziel $STANDARD_ZIEL nicht erlaubt."
  echo "WARNUNG: Testbau ohne Signaturprüfung. Nicht für Release-Pakete verwenden." >&2
else
  [ -f SHA256SUMS.sig ] && [ ! -L SHA256SUMS.sig ] || fail "Signatur SHA256SUMS.sig fehlt – Paket wird nicht installiert."
  [ -n "${PDFEDITOR_SIGN_ALLOWED:-}" ] || fail "PDFEDITOR_SIGN_ALLOWED (allowed_signers-Datei) ist nicht gesetzt – Signatur nicht prüfbar."
  [ -f "$PDFEDITOR_SIGN_ALLOWED" ] && [ ! -L "$PDFEDITOR_SIGN_ALLOWED" ] || fail "allowed_signers-Datei nicht gefunden oder Symlink: $PDFEDITOR_SIGN_ALLOWED"
  [ "$(stat -c %u "$PDFEDITOR_SIGN_ALLOWED")" = "0" ] && [ -z "$(find "$PDFEDITOR_SIGN_ALLOWED" -maxdepth 0 \( -perm -g+w -o -perm -o+w \) -print)" ] \
    || fail "allowed_signers-Datei muss root gehören und darf für andere nicht beschreibbar sein."
  command -v ssh-keygen >/dev/null 2>&1 || fail "ssh-keygen fehlt – Signatur nicht prüfbar."
  ssh-keygen -Y verify -f "$PDFEDITOR_SIGN_ALLOWED" -I "${PDFEDITOR_SIGN_IDENTITY:-pdf-editor}" -n pdf-editor \
    -s SHA256SUMS.sig < SHA256SUMS >/dev/null || fail "Signatur von SHA256SUMS ist ungültig."
  echo "Signatur gültig."
fi
sha256sum --quiet -c SHA256SUMS || fail "Prüfsummen stimmen nicht."
# Das Paket darf nichts enthalten, was nicht in SHA256SUMS steht (reine Dateien; Symlinks werden unten geprüft)
LISTED=$(sed 's/^[0-9a-f]*  //' SHA256SUMS | LC_ALL=C sort)
FOUND=$(cd "$HERE" && find PDF-Editor -type f | LC_ALL=C sort)
[ "$LISTED" = "$FOUND" ] || fail "Das Paket enthält Dateien, die nicht in SHA256SUMS stehen (oder umgekehrt)."
echo "Prüfsummen und Dateiliste stimmen."

[ "$NUR_PRUEFEN" = "1" ] && { echo "Nur-Prüfen: alle Prüfungen bestanden, nichts verändert."; exit 0; }

STAGE=$(mktemp -d "$PARENT/.pdf-editor-staging.XXXXXX") || fail "Staging-Ordner nicht anlegbar."
ALT=""
AKTIV=0
APPARMOR_NEU=0
UNITS_NEU=0
rollback() {
  rc=$?
  trap - EXIT INT TERM HUP
  if [ "$rc" != "0" ]; then
    echo "FEHLER (Code $rc) – Rollback." >&2
    [ "$UNITS_NEU" = "1" ] && { systemctl disable --now pdf-editor-dienst.socket >/dev/null 2>&1 || true
      rm -f /etc/systemd/system/pdf-editor-dienst@.service /etc/systemd/system/pdf-editor-dienst.socket; systemctl daemon-reload >/dev/null 2>&1 || true; }
    [ "$APPARMOR_NEU" = "1" ] && { apparmor_parser -R /etc/apparmor.d/pdf-editor-dienst >/dev/null 2>&1 || true
      rm -f /etc/apparmor.d/pdf-editor-dienst; }
    if [ "$AKTIV" = "1" ]; then
      rm -rf "$DEST.fehler.$$" 2>/dev/null || true
      mv "$DEST" "$DEST.fehler.$$" 2>/dev/null || true
      if [ -n "$ALT" ] && [ -d "$ALT" ]; then mv "$ALT" "$DEST" && echo "Alter Stand wiederhergestellt: $DEST" >&2; fi
      rm -rf "$DEST.fehler.$$" 2>/dev/null || true
    fi
    [ -z "$STAGE" ] || rm -rf -- "$STAGE" 2>/dev/null || true
    exit "$rc"
  fi
  [ -z "$STAGE" ] || rm -rf -- "$STAGE" 2>/dev/null || true
}
trap rollback EXIT
trap 'exit 130' INT TERM HUP

echo "== Vorbereitung in $STAGE =="
cp -a PDF-Editor/. "$STAGE/"
# Symlinks im Paket: nur relative, die innerhalb des Programmordners bleiben
find "$STAGE" -type l | while IFS= read -r l; do
  t=$(realpath -m -- "$l")
  case $t in "$STAGE"/*) ;; *) echo "Symlink zeigt aus dem Programmordner hinaus: $l -> $t" >&2; exit 1;; esac
done || fail "Unzulässiger Symlink im Paket."
chown -R root:root "$STAGE"
find "$STAGE" -type d -exec chmod 0755 {} +
find "$STAGE" -type f -exec chmod 0644 {} +
chmod 0755 "$STAGE/PDF-Editor" "$STAGE/PDF-Editor-Dienst/PDF-Editor-Dienst"
mkdir -p "$STAGE/docs" && cp paket/SECURITY_LINUX_NIXOS_SANDBOX.md "$STAGE/docs/"
cp paket/uninstall.sh "$STAGE/uninstall.sh" && cp paket/pfadpruefung.sh "$STAGE/pfadpruefung.sh"
chmod 0755 "$STAGE/uninstall.sh"
chmod 0644 "$STAGE/pfadpruefung.sh"
printf 'pdf-editor\n' > "$STAGE/$PDF_MARKER"; chmod 0644 "$STAGE/$PDF_MARKER"

echo "== Besitzprüfung =="
BAD=$(find "$STAGE" \( -perm -g+w -o -perm -o+w -o ! -user root -o ! -group root \) -print | head -5)
[ -z "$BAD" ] || fail "Nicht sicher vorbereitet (beschreibbar/fremder Besitzer): $BAD"
SUID=$(find "$STAGE" \( -perm -4000 -o -perm -2000 \) -print | head -5)
[ -z "$SUID" ] || fail "Datei mit setuid/setgid im Paket: $SUID"

echo "== Aktivieren =="
# Zwischen Prüfung und Umbenennen darf das Ziel nicht ausgetauscht worden sein
pdf_ziel_pruefen "$DEST" || fail "Installationsziel hat sich während der Installation verändert."
if [ -e "$DEST" ]; then
  ALT="$DEST.alt.$$"
  [ ! -e "$ALT" ] || fail "$ALT existiert bereits."
  mv "$DEST" "$ALT"
fi
AKTIV=1
mv "$STAGE" "$DEST"
STAGE=""   # Staging ist verbraucht (jetzt $DEST); das Aufräumen darf es nie löschen

if [ -d /etc/apparmor.d ] && command -v apparmor_parser >/dev/null 2>&1; then
  echo "== AppArmor-Profil (Benutzer-Namensraum des PDF-Dienstes) =="
  APPARMOR_NEU=1
  sed "s|/opt/pdf-editor|$DEST|g" paket/pdf-editor-dienst > /etc/apparmor.d/pdf-editor-dienst
  chmod 0644 /etc/apparmor.d/pdf-editor-dienst
  apparmor_parser -r /etc/apparmor.d/pdf-editor-dienst
fi

if [ "${PDFEDITOR_SYSTEMD_DIENST:-0}" = "1" ] && command -v systemctl >/dev/null 2>&1; then
  echo "== systemd-Units (PDF-Dienst als Socket-Instanz mit DynamicUser) =="
  getent group pdf-editor >/dev/null || groupadd --system pdf-editor
  UNITS_NEU=1
  sed "s|/opt/pdf-editor|$DEST|g" paket/pdf-editor-dienst@.service > /etc/systemd/system/pdf-editor-dienst@.service
  cp paket/pdf-editor-dienst.socket /etc/systemd/system/
  chmod 0644 /etc/systemd/system/pdf-editor-dienst@.service /etc/systemd/system/pdf-editor-dienst.socket
  printf '{"schema": 1, "dienst_socket": "/run/pdf-editor/dienst.sock"}\n' > "$DEST/linux-pfade.json"
  printf '{"schema": 1, "dienst_socket": "/run/pdf-editor/dienst.sock"}\n' > "$DEST/PDF-Editor-Dienst/linux-pfade.json"
  chmod 0644 "$DEST/linux-pfade.json" "$DEST/PDF-Editor-Dienst/linux-pfade.json"
  systemctl daemon-reload
  systemctl enable --now pdf-editor-dienst.socket
  echo "Benutzer brauchen die Gruppe «pdf-editor»: usermod -aG pdf-editor <name>"
fi

# Startbefehl: nur anlegen/ersetzen, wenn dort nichts Fremdes liegt (nichts, oder ein Symlink in ein pdf-editor-Verzeichnis)
if [ -e /usr/local/bin/pdf-editor ] || [ -L /usr/local/bin/pdf-editor ]; then
  [ -L /usr/local/bin/pdf-editor ] && case $(readlink /usr/local/bin/pdf-editor) in */pdf-editor*/PDF-Editor) ;; *) false;; esac \
    || fail "/usr/local/bin/pdf-editor existiert und gehört nicht zu dieser Installation – nicht überschrieben."
fi
ln -sf "$DEST/PDF-Editor" /usr/local/bin/pdf-editor
# ab 2.1.0: Menüeintrag (Suche im Startmenü, «Öffnen mit» für PDFs) und Symbol
install -Dm644 paket/pdf-editor.desktop /usr/share/applications/pdf-editor.desktop
install -Dm644 paket/pdf-editor.png /usr/share/icons/hicolor/256x256/apps/pdf-editor.png
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q /usr/share/icons/hicolor || true

# Erfolg: erst jetzt den alten Stand entfernen (Pfad stammt aus dieser Installation: «<Ziel>.alt.<PID>»)
if [ -n "$ALT" ] && [ -d "$ALT" ] && [ ! -L "$ALT" ]; then
  case $ALT in "$DEST".alt.*) rm -rf -- "$ALT";; esac
fi
AKTIV=0
echo "Fertig: $DEST (Start: pdf-editor; Deinstallation: sudo $DEST/uninstall.sh)"
