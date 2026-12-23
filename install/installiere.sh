#!/usr/bin/env bash
# Installiert oder erneuert den Strom & Wärme Server auf Debian 13 (oder neuer) mit systemd.
# Einstellungen und Datenbank unter /var/lib/strom-waerme bleiben dabei immer erhalten.
set -euo pipefail
REPO="Maddog3010/strom-waerme-server"
ROH="${SW_ROH:-https://raw.githubusercontent.com/$REPO}"
KANAL="${SW_KANAL:-beta}"
AUF="${SW_LAEUFT_AUF:-linux}"
ZIEL=/opt/strom-waerme
DATEN=/var/lib/strom-waerme
PORT="${SW_PORT:-8099}"

sag() { printf '\n\033[1;36m%s\033[0m\n' "$*"; }
ende() { printf '\n\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || ende "Bitte als root ausführen."
case "$KANAL" in beta|stabil) ;; *) ende "SW_KANAL muss beta oder stabil sein." ;; esac
case "$AUF" in proxmox|docker|ha|pi|linux) ;; *) AUF=linux ;; esac
[[ "$PORT" =~ ^[0-9]{2,5}$ ]] || ende "SW_PORT muss eine Zahl sein."

sag "Pakete werden installiert"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv ca-certificates curl tzdata >/dev/null
python3 -c 'import sys, tarfile; sys.exit(not (sys.version_info >= (3, 12) and hasattr(tarfile, "data_filter")))' || ende "Es braucht Python 3.12 oder neuer. Nimm Debian 13."

T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
sag "Neueste Version wird geladen und geprüft"
hole() { curl -fsSL --proto '=https,http' --retry 3 -o "$2" "$1" || ende "$1 ließ sich nicht laden."; }
hole "$ROH/kanal/$KANAL.json" "$T/kanal.json"
hole "$ROH/main/requirements.txt" "$T/requirements.txt"
hole "$ROH/main/starter/paket.py" "$T/paket.py"
hole "$ROH/main/starter/schluessel.json" "$T/schluessel.json"

id stromwaerme >/dev/null 2>&1 || useradd --system --home-dir "$DATEN" --shell /usr/sbin/nologin stromwaerme
install -d -m 0755 "$ZIEL"
install -d -m 0700 -o stromwaerme -g stromwaerme "$DATEN"
[ -x "$ZIEL/venv/bin/python" ] || python3 -m venv "$ZIEL/venv"
"$ZIEL/venv/bin/pip" install -q --disable-pip-version-check -r "$T/requirements.txt"

# Unterschrift, Prüfsumme und Inhalt prüfen, dann erst auspacken
"$ZIEL/venv/bin/python" - "$T" "$ZIEL/erst" "$KANAL" <<'PY'
import json, sys, urllib.request
from pathlib import Path
t, ziel, kanal = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(t))
import paket
try:
    d = paket.pruefe_kanal(json.loads((t / "kanal.json").read_text("utf-8")), paket.lade_schluessel(t / "schluessel.json"), kanal)
    urllib.request.urlretrieve(d["paket"]["datei"], t / "p.tar.gz")
    paket.pruefe_paket(t / "p.tar.gz", d)
    paket.entpacke(t / "p.tar.gz", ziel, d["version"])
except paket.PaketFehler as err:
    sys.exit(f"Abgebrochen: {err}")
print("Version", d["version"], "ist geprüft")
PY

cat > /etc/systemd/system/strom-waerme.service <<U
[Unit]
Description=Strom & Wärme Server
After=network-online.target
Wants=network-online.target

[Service]
User=stromwaerme
Environment=SW_DATEN=$DATEN SW_PORT=$PORT SW_ERST=$ZIEL/erst SW_LAEUFT_AUF=$AUF PYTHONPATH=$ZIEL/erst PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ExecStart=$ZIEL/venv/bin/python -m starter
WorkingDirectory=$ZIEL/erst
Restart=always
RestartSec=3
TimeoutStopSec=40
KillMode=mixed
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=$DATEN
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
UMask=0077

[Install]
WantedBy=multi-user.target
U
if [ -n "${SW_OHNE_SYSTEMD:-}" ]; then echo "Ohne systemd: Dienst wird nicht gestartet."; exit 0; fi
systemctl daemon-reload
systemctl enable -q strom-waerme
systemctl restart strom-waerme

sag "Server startet"
for _ in $(seq 60); do curl -fsS "http://127.0.0.1:$PORT/api/gesund" >/dev/null 2>&1 && break; sleep 1; done
curl -fsS "http://127.0.0.1:$PORT/api/gesund" >/dev/null || ende "Der Server antwortet nicht. Sieh nach mit: journalctl -u strom-waerme -n 50"
IP="$(hostname -I | awk '{print $1}')"
CODE="$(journalctl -u strom-waerme -o cat --no-pager | sed -n 's/.*Einrichtungs-Code: *\([0-9 ]*\)$/\1/p' | tail -1)"
sag "Fertig. Öffne  http://$IP:$PORT"
STAND="$(curl -fsS "http://127.0.0.1:$PORT/api/stand" || true)"
if [[ "$STAND" == *'"eingerichtet": false'* ]]; then echo "Einrichtungs-Code: ${CODE:-siehe journalctl -u strom-waerme}"; fi
