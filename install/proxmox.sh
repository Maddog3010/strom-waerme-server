#!/usr/bin/env bash
# In der Proxmox-Konsole: legt einen Container mit dem Strom & Wärme Server an.
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/Maddog3010/strom-waerme-server/main/install/proxmox.sh)"
# Anpassen, falls nötig: CTID=120 SPEICHER=local-lvm BRUECKE=vmbr0 bash -c "..."
set -euo pipefail
ROH="${SW_ROH:-https://raw.githubusercontent.com/Maddog3010/strom-waerme-server}"
sag() { printf '\n\033[1;36m%s\033[0m\n' "$*"; }
ende() { printf '\n\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }
if ! command -v pct >/dev/null || ! command -v pveam >/dev/null; then ende "Das ist keine Proxmox-Konsole."; fi
[ "$(id -u)" = 0 ] || ende "Bitte als root ausführen."

CTID="${CTID:-$(pvesh get /cluster/nextid)}"
[[ "$CTID" =~ ^[0-9]{3,9}$ ]] || ende "CTID muss eine Zahl ab 100 sein."
if pct status "$CTID" >/dev/null 2>&1 || qm status "$CTID" >/dev/null 2>&1; then ende "Die Nummer $CTID ist schon vergeben."; fi
BRUECKE="${BRUECKE:-vmbr0}"
SPEICHER="${SPEICHER:-$(pvesm status -content rootdir | awk 'NR>1 && $3=="active"{print $1; exit}')}"
VORLAGEN="${VORLAGEN:-$(pvesm status -content vztmpl | awk 'NR>1 && $3=="active"{print $1; exit}')}"
[ -n "$SPEICHER" ] || ende "Kein Speicher für Container gefunden. Gib ihn an: SPEICHER=local-lvm"
FREI="$(pvesm status -storage "$SPEICHER" | awk 'NR>1{print int($6/1048576)}')"
[ "${FREI:-0}" -ge 4 ] || ende "Auf $SPEICHER sind nur ${FREI:-0} GB frei. Es braucht mindestens 4 GB."
[ "$FREI" -ge 10 ] || printf '\nHinweis: Auf %s sind nur noch %s GB frei. Räume dort bald auf.\n' "$SPEICHER" "$FREI"
[ -n "$VORLAGEN" ] || ende "Kein Speicher für Vorlagen gefunden. Gib ihn an: VORLAGEN=local"

sag "Vorlage Debian 13 wird bereitgestellt"
pveam update >/dev/null || true
# Proxmox bietet Vorlagen für mehrere Prozessorarten an. Nur die eigene lässt sich starten.
BAUART="$(dpkg --print-architecture)"
VORLAGE="$(pveam available --section system | awk -v a="_$BAUART.tar" '$2 ~ /^debian-13-standard/ && index($2, a) {print $2}' | sort -V | tail -1)"
[ -n "$VORLAGE" ] || ende "Die Vorlage für Debian 13 ($BAUART) wurde nicht gefunden. Es braucht Proxmox VE 8.4 oder neuer."
DA="$(pveam list "$VORLAGEN")"
[[ "$DA" == *"$VORLAGE"* ]] || pveam download "$VORLAGEN" "$VORLAGE"

sag "Container $CTID wird angelegt: 2 Kerne, 1 GB RAM, 8 GB Platte auf $SPEICHER"
pct create "$CTID" "$VORLAGEN:vztmpl/$VORLAGE" --hostname strom-waerme --cores 2 --memory 1024 --swap 512 --rootfs "$SPEICHER:8" \
  --net0 "name=eth0,bridge=$BRUECKE,ip=dhcp" --unprivileged 1 --features nesting=1 --onboot 1 --timezone host --description "Strom & Wärme Server"
pct start "$CTID" || ende "Der Container $CTID startet nicht. Grund anzeigen: pct start $CTID --debug 1 | Entfernen: pct destroy $CTID"
for _ in $(seq 40); do pct exec "$CTID" -- getent hosts raw.githubusercontent.com >/dev/null 2>&1 && break; sleep 1; done
pct exec "$CTID" -- getent hosts raw.githubusercontent.com >/dev/null 2>&1 || ende "Der Container $CTID hat kein Internet. Prüfe Brücke und DHCP. Entfernen: pct stop $CTID; pct destroy $CTID"

SKRIPT="$(mktemp)"
trap 'rm -f "$SKRIPT"' EXIT
curl -fsSL "$ROH/main/install/installiere.sh" -o "$SKRIPT"
pct push "$CTID" "$SKRIPT" /root/installiere.sh
pct exec "$CTID" -- env SW_LAEUFT_AUF=proxmox SW_KANAL="${SW_KANAL:-beta}" bash /root/installiere.sh
sag "Tipp: Nimm den Container $CTID in deine Proxmox-Sicherung auf."
