#!/usr/bin/env bash
# Bringt die Haussteuerung nach Home Assistant oder aktualisiert sie.
# Im Terminal von Home Assistant ausführen, Anleitung: docs/pi-1-home-assistant.md
#
# Überschrieben werden nur packages/jarvis/ und jarvis/. Eigene Heizzeiten und
# gelöschte Simulationen bleiben, wie sie sind.
set -euo pipefail

CONFIG="${JARVIS_CONFIG_DIR:-/config}"
ARCHIVE="${JARVIS_ARCHIV:-https://github.com/EvaPlaga/Jarvis/archive/refs/heads/main.tar.gz}"
LINE="  packages: !include_dir_named packages"

fail() { echo "Abgebrochen: $*" >&2; exit 1; }

find_source() {
  if [ -n "${JARVIS_QUELLE:-}" ]; then
    SOURCE="$JARVIS_QUELLE"
  else
    echo "Lade die Haussteuerung ..."
    curl -fsSL "$ARCHIVE" -o "$WORK/jarvis.tar.gz" || fail "Der Download hat nicht geklappt. Hat der Pi Internet?"
    mkdir "$WORK/quelle"
    tar -xzf "$WORK/jarvis.tar.gz" -C "$WORK/quelle"
    SOURCE="$(echo "$WORK"/quelle/*/homeassistant)"
  fi
  [ -f "$SOURCE/packages/jarvis/rollos.yaml" ] || fail "Im Download fehlt die Haussteuerung."
}

# Trägt die eine nötige Zeile in configuration.yaml ein, alles andere bleibt.
prepare_main_file() {
  local main="$CONFIG/configuration.yaml"
  cp "$main" "$WORK/configuration.yaml"
  if grep -qE '^ +packages: +!include_dir_named +packages/? *$' "$main"; then
    return
  fi
  if grep -qE '^ +packages:' "$main"; then
    fail "In configuration.yaml ist schon ein anderer Eintrag 'packages:'. Bitte zuerst von Hand klären."
  fi
  if grep -qE '^homeassistant:[[:space:]]*(#.*)?$' "$main"; then
    awk -v line="$LINE" '{print} /^homeassistant:/ {print line}' "$main" > "$WORK/configuration.yaml"
  elif grep -qE '^homeassistant:' "$main"; then
    fail "Der Eintrag 'homeassistant:' in configuration.yaml hat eine unerwartete Form."
  else
    printf '\nhomeassistant:\n%s\n' "$LINE" >> "$WORK/configuration.yaml"
  fi
}

restore() {
  rm -rf "$CONFIG/packages/jarvis" "$CONFIG/jarvis"
  [ ! -d "$BACKUP/packages_jarvis" ] || cp -r "$BACKUP/packages_jarvis" "$CONFIG/packages/jarvis"
  [ ! -d "$BACKUP/jarvis" ] || cp -r "$BACKUP/jarvis" "$CONFIG/jarvis"
  if [ "$FIRST" = yes ]; then
    rm -rf "$CONFIG/packages/jarvis_simulation"
    [ "$OWN_IS_NEW" = no ] || rm -rf "$CONFIG/packages/jarvis_eigene"
  fi
  cp "$BACKUP/configuration.yaml" "$CONFIG/configuration.yaml"
}

main() {
  [ -f "$CONFIG/configuration.yaml" ] || fail "$CONFIG/configuration.yaml fehlt. Läuft das im Terminal von Home Assistant?"
  WORK="$(mktemp -d)"
  trap 'rm -rf "$WORK"' EXIT
  find_source
  prepare_main_file

  BACKUP="$CONFIG/jarvis_sicherung/$(date +%Y-%m-%d_%H-%M-%S)"
  mkdir -p "$BACKUP" "$CONFIG/packages"
  cp "$CONFIG/configuration.yaml" "$BACKUP/"
  FIRST=yes; OWN_IS_NEW=yes
  [ ! -d "$CONFIG/packages/jarvis_eigene" ] || OWN_IS_NEW=no
  if [ -d "$CONFIG/packages/jarvis" ]; then
    FIRST=no
    cp -r "$CONFIG/packages/jarvis" "$BACKUP/packages_jarvis"
  fi
  [ ! -d "$CONFIG/jarvis" ] || cp -r "$CONFIG/jarvis" "$BACKUP/jarvis"

  rm -rf "$CONFIG/packages/jarvis" "$CONFIG/jarvis"
  cp -r "$SOURCE/packages/jarvis" "$CONFIG/packages/jarvis"
  cp -r "$SOURCE/jarvis" "$CONFIG/jarvis"
  [ "$OWN_IS_NEW" = no ] || cp -r "$SOURCE/packages/jarvis_eigene" "$CONFIG/packages/"
  if [ "$FIRST" = yes ]; then
    rm -rf "$CONFIG/packages/jarvis_simulation"
    cp -r "$SOURCE/packages/jarvis_simulation" "$CONFIG/packages/"
  fi
  cp "$WORK/configuration.yaml" "$CONFIG/configuration.yaml"

  echo "Prüfe die Konfiguration, das dauert etwa eine Minute ..."
  if ! ha core check; then
    restore
    fail "Home Assistant meldet einen Fehler. Der vorherige Stand ist wiederhergestellt."
  fi
  echo "Starte Home Assistant neu ..."
  ha core restart
  echo "Fertig. Links im Menü steht jetzt „Haus“."
}

main "$@"
