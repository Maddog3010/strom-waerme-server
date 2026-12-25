# Strom & Wärme Server

Strom & Wärme als eigenes Programm auf dem eigenen Server. Home Assistant ist dabei ein Gerät von vielen.

![Ansicht am Wandtablet](docs/bilder/wandtablet.jpg)

**Beta.** Der Server kann bisher das Wetter: Vorhersage, Regenradar, amtliche und eigene Warnungen, Meldungen aufs Handy, Erinnerungen und eine Ansicht fürs Wandtablet. Neu ist Energie: was gerade fließt, was Tag, Woche, Monat und Jahr gebracht haben was der Strom kostet und wohin er ging. Weitere Module folgen. Die Wetterdaten gelten für Deutschland.

## Installieren

| Wo | Weg |
|---|---|
| **Home Assistant OS** | als App, [so geht es](docs/ANLEITUNG.md#home-assistant) |
| **Proxmox** | ein Befehl, [so geht es](docs/ANLEITUNG.md#proxmox) |
| **Synology, Unraid, Raspberry Pi** | Docker, [so geht es](docs/ANLEITUNG.md#docker) |
| **Debian 13** | ein Befehl, [so geht es](docs/ANLEITUNG.md#debian) |

Alles Weitere steht in der [Anleitung](docs/ANLEITUNG.md): einrichten, Handys, Wandtablet, Updates und Hilfe.

Der Server ist für das Heimnetz gedacht und spricht kein HTTPS. Öffne keinen Port ins Internet, nimm von unterwegs ein VPN.

## Was den Server verlässt

- **Update-Suche:** ein Abruf bei GitHub alle sechs Stunden, ohne Angaben über das Haus. Abschaltbar.
- **Tickets:** nur nach deinem Tipp, mit einer Zufallsnummer statt eines Namens.
- **Version und Abstürze:** nur, wenn du es einschaltest.
- **Wetter:** Abrufe beim Deutschen Wetterdienst und bei NINA, erst wenn du sie verbindest. Dabei steht dein Ort oder dein Landkreis in der Abfrage.
- **Fronius:** wird nur im eigenen Netz angesprochen und nur gelesen. Nach dem Gerät sucht der Server erst, wenn du es antippst.
- **Tibber:** Abrufe der Strompreise, erst wenn du Tibber verbindest. Der Schlüssel bleibt auf dem Server und geht nur an Tibber.
- **Home Assistant:** wird nur im eigenen Netz angesprochen. Der Server liest dort. Zwei Ausnahmen gibt es: Er fährt die Rollläden und die Markise, die du unter „Beschattung“ auswählst, und sonst keinen Antrieb. Und er schickt Meldungen an die Handys, die du auswählst. Sie laufen über die Home-Assistant-App und damit über deren Push-Dienst bei Apple oder Google.

## Entwickeln

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-test.txt
cd oberflaeche && npm ci && npm run bau && cd ..
.venv/bin/python -m pytest
.venv/bin/python -m starter --daten ./daten --erst .
```

Aufbau: `swserver/` Programm, `starter/` Wächter und Updates, `oberflaeche/` Webseite, `install/` Installation, `werkzeuge/` Paketbau. Veröffentlichen: [docs/VEROEFFENTLICHEN.md](docs/VEROEFFENTLICHEN.md).

Woher Ortsliste und Stationen kommen, steht in [swserver/daten/HERKUNFT.md](swserver/daten/HERKUNFT.md).

Lizenz: MIT. Schrift: Roboto (siehe `oberflaeche/fest/roboto-lizenz.txt`). 3D-Bild: three.js (MIT, siehe `oberflaeche/fest/three-lizenz.txt`).
