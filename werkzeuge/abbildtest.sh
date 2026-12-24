#!/usr/bin/env bash
# Startet das fertige Abbild einmal wie bei Docker und einmal wie in Home Assistant. Erst danach wird veröffentlicht.
set -euo pipefail
A="$1"; V="$(cat VERSION)"
probe() {   # Name, Datenordner im Abbild, weitere Angaben
  local n="$1" d="$2"; shift 2
  docker run -d --name "$n" --init -p 127.0.0.1:18099:8099 "$@" "$A" >/dev/null
  for _ in $(seq 60); do curl -fsS http://127.0.0.1:18099/api/gesund >/dev/null 2>&1 && break; sleep 1; done
  local s p l
  s="$(curl -fsS http://127.0.0.1:18099/api/stand || true)"; p="$(curl -fsS http://127.0.0.1:18099/ || true)"; l="$(docker logs "$n" 2>&1)"
  if [[ "$s" != *"\"version\": \"$V\""* || "$p" != *"<sw-app>"* || "$l" != *"Einrichtungs-Code: "* ]]; then echo "$n startet nicht richtig: $s"; echo "$l"; exit 1; fi
  # Kein Prozess des Programms läuft als root, und die Datenbank gehört dem richtigen Benutzer
  docker exec "$n" python -c "
import os,sys
from pathlib import Path
u=[Path(f'/proc/{p}').stat().st_uid for p in os.listdir('/proc') if p.isdigit() and b'swserver' in Path(f'/proc/{p}/cmdline').read_bytes().split(b'\0')]
sys.exit(not (u and set(u)=={10099} and Path('$d/strom-waerme.db').stat().st_uid==10099))"
  local t; t="$(date +%s)"; docker stop -t 40 "$n" >/dev/null; [ $(( $(date +%s) - t )) -lt 20 ] || { echo "Beenden dauert zu lange"; exit 1; }
  docker rm "$n" >/dev/null
  echo "$n: in Ordnung"
}
probe wie-docker /daten
probe ohne-root /daten --user 10099
D="$(mktemp -d)"; sudo chown root:root "$D"; sudo sh -c "echo '{}' > '$D/options.json'"      # so legt der Supervisor /data an
probe wie-ha /data -v "$D:/data" -e SW_DATEN=/data -e SW_LAEUFT_AUF=ha -e SW_KANAL=beta -e TZ=Europe/Berlin -e SUPERVISOR_TOKEN=probe
probe wie-ha-nochmal /data -v "$D:/data" -e SW_DATEN=/data -e SW_LAEUFT_AUF=ha -e SW_KANAL=beta -e SUPERVISOR_TOKEN=probe
