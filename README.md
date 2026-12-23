# Strom & Wärme Server

Strom & Wärme als eigenes Programm auf dem eigenen Server. Home Assistant ist dabei ein Gerät von vielen.

**Stand 0.1.0:** das Gerüst mit Anmeldung, Update-Center, Sicherungen, Fehler-Check und anonymen Tickets. Geräte und Wetter folgen.

## Installieren

**Proxmox** (in der Konsole des Hosts):

```
bash -c "$(curl -fsSL https://raw.githubusercontent.com/Maddog3010/strom-waerme-server/main/install/proxmox.sh)"
```

**Docker** (amd64 und arm64): [`install/docker-compose.yml`](install/docker-compose.yml) herunterladen, dann `docker compose up -d`.
Den Einrichtungs-Code zeigt `docker compose logs`.

**Debian 13** ohne Proxmox: [`install/installiere.sh`](install/installiere.sh) als root ausführen.

Der Server ist für das Heimnetz gedacht und spricht kein HTTPS. Öffne keinen Port ins Internet, nimm von unterwegs ein VPN.

## Was den Server verlässt

- **Update-Suche:** ein Abruf bei GitHub alle sechs Stunden, ohne Angaben über das Haus. Abschaltbar.
- **Tickets:** nur nach deinem Tipp, mit einer Zufallsnummer statt eines Namens.
- **Version und Abstürze:** nur, wenn du es einschaltest.

## Entwickeln

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-test.txt
cd oberflaeche && npm ci && npm run bau && cd ..
.venv/bin/python -m pytest
.venv/bin/python -m starter --daten ./daten --erst .
```

Aufbau: `swserver/` Programm, `starter/` Wächter und Updates, `oberflaeche/` Webseite, `install/` Installation, `werkzeuge/` Paketbau. Veröffentlichen: [docs/VEROEFFENTLICHEN.md](docs/VEROEFFENTLICHEN.md).

Lizenz: MIT. Schrift: Roboto (siehe `oberflaeche/fest/roboto-lizenz.txt`).
