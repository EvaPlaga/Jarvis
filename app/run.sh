#!/bin/sh
# Startet Jarvis als App in Home Assistant. Daten liegen in /data, jarvis.yaml in /config.
set -e
export PYTHONUNBUFFERED=1 JARVIS_DATA=/data JARVIS_CONFIG=/config/jarvis.yaml
[ -f "$JARVIS_CONFIG" ] || cp /app/jarvis.pi.yaml "$JARVIS_CONFIG"

option() {
  python3 -c 'import json,sys; v=json.load(open("/data/options.json")).get(sys.argv[1]); print("" if v in (None, False) else v)' "$1"
}
ANTHROPIC_API_KEY=$(option claude_schluessel)
GOOGLE_TTS_KEY=$(option google_schluessel)
export ANTHROPIC_API_KEY GOOGLE_TTS_KEY

secure_access() {
  tailscaled --tun=userspace-networking --statedir=/data/tailscale --socket=/tmp/tailscaled.sock \
    >/tmp/tailscaled.log 2>&1 &
  daemon=$!
  while [ ! -S /tmp/tailscaled.sock ] && kill -0 $daemon 2>/dev/null; do sleep 1; done
  echo "Sicherer Zugang: Falls gleich ein Link erscheint, öffne ihn einmal zum Anmelden."
  # Beide Befehle warten auf die Freigabe im Browser und schreiben den Link ins Protokoll.
  tailscale --socket=/tmp/tailscaled.sock up --hostname=jarvis &&
    tailscale --socket=/tmp/tailscaled.sock serve --bg --https=443 http://127.0.0.1:8080 || true
  wait $daemon
}

if [ -n "$(option sicherer_zugang)" ]; then
  while true; do
    secure_access || true
    echo "Sicherer Zugang wurde beendet, neuer Versuch in 30 Sekunden."
    tail -n 5 /tmp/tailscaled.log || true
    sleep 30
  done &
fi

exec python3 /app --netzwerk
