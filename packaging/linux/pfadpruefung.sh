# PDF Editor – gemeinsame Pfadprüfung für install.sh und uninstall.sh (wird eingebunden, nicht einzeln gestartet).
# Grundsatz: Das Installationsziel wird NIE gelöscht oder ersetzt, wenn nicht zweifelsfrei feststeht, dass es ein
# früheres PDF-Editor-Verzeichnis (Markerdatei) oder leer ist. Jede Unsicherheit führt zum Abbruch (fail-closed).

PDF_MARKER=".pdf-editor-install"

pdf_fehler() { echo "FEHLER: $*" >&2; }

# Verzeichnis: root-eigen, kein Symlink, für Gruppe/Andere nicht beschreibbar
pdf_dir_sicher() {
  [ -d "$1" ] && [ ! -L "$1" ] || { pdf_fehler "$1 ist kein echtes Verzeichnis."; return 1; }
  [ "$(stat -c %u "$1")" = "0" ] || { pdf_fehler "$1 gehört nicht root."; return 1; }
  [ -z "$(find "$1" -maxdepth 0 \( -perm -g+w -o -perm -o+w \) -print)" ] \
    || { pdf_fehler "$1 ist für Gruppe/Andere beschreibbar."; return 1; }
}

# pdf_ziel_pruefen PFAD – prüft das Installationsziel; Rückgabe 0 nur bei einem zulässigen Pfad.
pdf_ziel_pruefen() {
  _z=$1
  [ -n "$_z" ] || { pdf_fehler "Installationsziel ist leer."; return 1; }
  case $_z in /*) ;; *) pdf_fehler "Installationsziel muss ein absoluter Pfad sein: $_z"; return 1;; esac
  case $_z in *[!A-Za-z0-9._/-]*) pdf_fehler "Installationsziel enthält unzulässige Zeichen (erlaubt: A-Z a-z 0-9 . _ - /)."; return 1;; esac
  case $_z in */) pdf_fehler "Installationsziel darf nicht auf / enden."; return 1;; esac
  # Bestandteile: keine leeren, keine «.» und «..»
  _n=0; _par=""; _old_ifs=$IFS; IFS=/; set -f
  for _c in ${_z#/}; do
    case $_c in ""|.|..) IFS=$_old_ifs; set +f; pdf_fehler "Installationsziel enthält leere Teile, «.» oder «..»: $_z"; return 1;; esac
    _n=$((_n + 1)); _last=$_c
  done
  IFS=$_old_ifs; set +f
  [ "$_n" -ge 2 ] || { pdf_fehler "Installationsziel zu flach (mindestens zwei Ebenen, z. B. /opt/pdf-editor): $_z"; return 1; }
  # Der letzte Ordnername muss «pdf-editor» sein (oder damit beginnen): schützt /opt, /usr, /home/<name> usw.
  case $_last in pdf-editor|pdf-editor-*|pdf-editor.*|pdf-editor_*) ;;
    *) pdf_fehler "Der letzte Ordnername muss «pdf-editor» sein (oder damit beginnen): $_last"; return 1;; esac
  # Systemverzeichnisse und deren Unterbäume, die nie Ziel sein dürfen
  case $_z in
    /proc/*|/sys/*|/dev/*|/boot/*|/etc/*|/run/*|/tmp/*|/var/tmp/*|/root/*|/bin/*|/sbin/*|/lib/*|/lib64/*|/usr/bin/*|/usr/sbin/*|/usr/lib/*|/nix/*|/snap/*)
      pdf_fehler "Installationsziel liegt in einem Systembereich: $_z"; return 1;;
  esac
  # Kein Symlink in irgendeinem Teil des Pfades: kanonischer Pfad muss dem angegebenen entsprechen
  _rp=$(realpath -m -- "$_z") || { pdf_fehler "Pfad nicht auflösbar: $_z"; return 1; }
  [ "$_rp" = "$_z" ] || { pdf_fehler "Installationsziel enthält einen Symlink ($_z -> $_rp)."; return 1; }
  # Elternordner: vorhanden, root-eigen, nicht beschreibbar durch andere – und ebenso alle darüber
  PDF_PARENT=${_z%/*}
  [ -n "$PDF_PARENT" ] || PDF_PARENT=/
  _d=$PDF_PARENT
  while :; do
    pdf_dir_sicher "$_d" || return 1
    [ "$_d" = "/" ] && break
    _d=${_d%/*}; [ -n "$_d" ] || _d=/
  done
  # Vorhandenes Ziel: nur ein früheres PDF-Editor-Verzeichnis (Markerdatei) oder ein leeres Verzeichnis
  if [ -e "$_z" ] || [ -L "$_z" ]; then
    [ -d "$_z" ] && [ ! -L "$_z" ] || { pdf_fehler "$_z existiert und ist kein Verzeichnis (oder ein Symlink)."; return 1; }
    if [ ! -f "$_z/$PDF_MARKER" ] || [ -L "$_z/$PDF_MARKER" ]; then
      [ -z "$(find "$_z" -mindepth 1 -maxdepth 1 -print -quit)" ] \
        || { pdf_fehler "$_z existiert, ist nicht leer und stammt nicht von dieser Installation (Markerdatei $PDF_MARKER fehlt). Es wird nichts verändert."; return 1; }
    fi
  fi
  PDF_ZIEL=$_z
  return 0
}
