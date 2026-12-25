# Anleitung

Der Server ist in der Beta. Er kann bisher das Wetter: Vorhersage, Radar, Warnungen, Meldungen und Wandtablet. Dazu kommt Energie: Strom jetzt, nach Tag, Woche, Monat und Jahr, mit Kosten. Und er fährt Rollläden und schützt und beschattet mit deiner Markise. Die Wetterdaten gelten für Deutschland.

- [Installieren](#installieren): [Home Assistant](#home-assistant), [Proxmox](#proxmox), [Docker](#docker), [Debian](#debian)
- [Einrichten](#einrichten)
- [Energie](#energie)
- [Handys](#handys)
- [Wandtablet](#wandtablet)
- [Updates](#updates)
- [Hilfe](#hilfe)
- [Entfernen](#entfernen)

## Installieren

Welcher Weg passt zu dir?

| Du hast | Nimm |
|---|---|
| Home Assistant OS, sonst keinen Server | [Home Assistant](#home-assistant) |
| Proxmox | [Proxmox](#proxmox) |
| Synology, Unraid, Raspberry Pi 4 oder 5 mit 64 Bit | [Docker](#docker) |
| Einen eigenen Debian-Rechner | [Debian](#debian) |

### Home Assistant

Das geht mit Home Assistant OS. In Home Assistant Container gibt es keine Apps, nimm dort [Docker](#docker).

1. [![Repository in Home Assistant hinzufügen](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FMaddog3010%2Fstrom-waerme-server%23kanal)

   Oder von Hand: **Einstellungen**, **Apps** (früher Add-ons), **App-Store**, oben rechts die drei Punkte, **Repositories**. Füge diese Adresse hinzu, mit dem `#kanal` am Ende:

   ```
   https://github.com/Maddog3010/strom-waerme-server#kanal
   ```
2. Öffne im App-Store **Strom & Wärme (Beta)** und tippe auf **Installieren**. Fehlt sie, lade die Seite neu.
3. Tippe auf **Starten** und warte etwa eine Minute.
4. Im Reiter **Protokoll** steht der **Einrichtungs-Code**.
5. Tippe auf **Benutzeroberfläche öffnen**. Weiter geht es bei [Einrichten](#einrichten).

### Proxmox

In der Konsole des Hosts (Proxmox VE 8.4 oder neuer, 4 GB freier Platz):

```
bash -c "$(curl -fsSL https://raw.githubusercontent.com/Maddog3010/strom-waerme-server/main/install/proxmox.sh)"
```

Das Skript legt einen eigenen Container an. Am Ende stehen Adresse und Einrichtungs-Code da. Nimm den Container in deine Proxmox-Sicherung auf.

### Docker

1. Lege einen Ordner an und lade [`docker-compose.yml`](../install/docker-compose.yml) hinein.
2. Starte ihn dort: `docker compose up -d`
3. Den Einrichtungs-Code zeigt `docker compose logs`.
4. Öffne `http://<adresse-des-servers>:8099`.

Es braucht ein 64-Bit-System. Willst du statt des Docker-Speichers einen eigenen Ordner nutzen, schreibe zum Beispiel `./daten:/daten`. Der Server richtet die Rechte darin selbst ein.

### Debian

Auf Debian 13 als root:

```
curl -fsSL https://raw.githubusercontent.com/Maddog3010/strom-waerme-server/main/install/installiere.sh | bash
```

## Einrichten

![Willkommen, Ort wählen, Home Assistant verbinden](bilder/einrichten.jpg)

1. Gib den Einrichtungs-Code ein und lege dich als Admin an. Das Konto gehört nur zu diesem Server.
2. Tippe auf **Wetter einrichten** und wähle deinen Ort.
3. Verbinde Home Assistant, wenn du eines hast. Du brauchst es für Meldungen aufs Handy und für eigene Sensoren.
   - Läuft der Server dort als App, genügt ein Tipp.
   - Sonst brauchst du Adresse und Zugriffsschlüssel. Die Schritte dazu stehen auf der Seite.
4. Auf **Heute** steht unter **Erste Schritte**, was noch fehlt.
5. Suchst du etwas, tippe oben auf die Lupe oder drücke Strg K. Den Farbton wählst du unter **Einstellen**, **Aussehen auf diesem Gerät**.

Der Server liest in Home Assistant nur. Zwei Ausnahmen gibt es: Meldungen an die Handys, die du auswählst, und Fahrbefehle für die Rollläden und die Markise, die du unter „Beschattung“ auswählst. Alle anderen Antriebe, Schalter und Tore bleiben gesperrt.

## Energie

1. Tippe in der Leiste auf **Energie**.
2. Wähle deinen Stromzähler. Er ist Pflicht, alles Weitere ist freiwillig.
   - **Fronius mit Smart Meter:** Tippe auf „Im Heimnetz suchen“. Findet der Server nichts, gib die Adresse aus deinem Router ein.
   - **Anderer Zähler:** Nimm ihn aus Home Assistant, zum Beispiel einen Tibber Pulse.
3. Wähle Solaranlage, Speicher und einen Zähler als Reserve, oder überspringe sie.

Bei einem Fronius GEN24 ist die Schnittstelle ab Werk aus. Öffne die Weboberfläche des Wechselrichters und schalte dort unter „Kommunikation“ die **Solar API** ein.

Fragt die Seite, ob du gerade Strom kaufst oder einspeist, dann antworte einmal. Danach stimmt die Richtung.

Gezählt wird ab dem Einrichten. Frühere Werte holst du unter „Alte Werte“ dazu.

### Verbraucher

Öffne **Quellen** und dort **Verbraucher**. Der Server zeigt alle Geräte aus Home Assistant, die Strom messen. Tippe bei Wallbox, Waschmaschine oder Trockner auf „Dazu“. Ein Gerät mit Zählerstand ist am besten, denn dann gehen auch bei einer Pause des Servers keine Werte verloren.

„Sonne“ heißt: So groß war der Anteil deiner Anlage am Strom des ganzen Hauses, während das Gerät lief.

### Alte Werte

1. Wähle zuerst deine Verbraucher. Dann sind auch deren alte Werte dabei.
2. Öffne **Quellen** und dort **Alte Werte**. Die Sensoren kommen aus deinem Energie-Dashboard in Home Assistant. Gibt es keines, wählst du sie selbst.
3. Tippe auf „Ausrechnen und ansehen“ und vergleiche die Jahre mit deiner Abrechnung.
4. Passt es, tippe auf „Übernehmen“. Passt es nicht, ändere die Sensoren.

Was der Server selbst gezählt hat, bleibt. Übernommene Werte kannst du dort wieder entfernen. In Home Assistant ändert sich nichts.

Jahre, die Home Assistant nicht kennt, trägst du unter „Jahre davor“ als Summe ein. Im ersten Jahr mit Stundenwerten gehört dort nur die Zeit davor hinein.

### Meldungen zum Strom

Unter **Einstellen**, **Meldungen** steht der Abschnitt **Strom**. Zwei Meldungen sind ab Werk an, zwei schaltest du bei Bedarf ein:

- **Anlage liefert nichts** (an): Es ist seit zwei Stunden hell genug, aber vom Dach kommt nichts. Dafür braucht der Server deinen Ort aus dem Wetter.
- **Eine Quelle schweigt** (an): Zähler, Solaranlage oder Speicher liefern seit einer Stunde keine Werte.
- **Strom übrig** (aus): Zehn Minuten lang geht im Schnitt mehr ins Netz als deine Grenze. Den Text schreibst du selbst.
- **Ungewöhnlicher Verbrauch** (aus): Das Haus braucht drei Stunden lang mehr als sonst um diese Zeit. Der Server braucht dafür sieben Tage zum Lernen. Hast du alte Werte übernommen, geht es sofort.

Alle vier halten sich an die Ruhezeit und an „Heute stumm“. Solange der Server leise ist, schreibt er nur auf, was er gemeldet hätte.

### Strompreis und Geld

Öffne auf der Seite Energie **Quellen** und dort **Strompreis**. Du hast drei Wege:

- **Tibber direkt:** Lege unter [developer.tibber.com](https://developer.tibber.com/settings/access-token) einen Zugriffsschlüssel an und füge ihn ein. Du bekommst die Preise für heute und morgen. Die letzten sieben Tage holt der Server gleich mit.
- **Aus Home Assistant:** Nimm einen Sensor mit der Einheit €/kWh oder ct/kWh. Damit kennt der Server nur den Preis von jetzt, nicht den von morgen.
- **Fester Preis:** Trage ihn unter „Dein Tarif“ ein. Er springt auch ein, wenn der Preis von Tibber oder Home Assistant fehlt.

Trage dort auch die Vergütung für die Einspeisung und den Grundpreis ein. Dann passt die Summe zu deiner Rechnung. Ändert sich der Tarif, wähle „ab heute“. Die Zeit davor bleibt dann, wie sie war.

Der Schlüssel von Tibber gilt für dein ganzes Tibber-Konto. Er bleibt auf deinem Server und auch in dessen Sicherungen. Gib deshalb keine Sicherung weiter.

## Rollläden

![Fassade mit Sonnenbahn](bilder/beschattung.jpg)

Du brauchst Rollläden, die sich in Home Assistant fahren lassen.

1. Tippe in der Leiste auf **Beschattung** und auf **Rollläden auswählen**. Am Handy heißt der Knopf in der Leiste **Schatten**. Tore zeigt der Server dort nicht.
2. Mach die **Fahrprobe**. Der Server fährt jeden Rollladen kurz an und stellt ihn zurück. Tippe danach an, was falsch herum lief.
3. Tippe einen Rollladen an und wähle seine **Seite des Hauses**. Erst dann erscheint er in der Fassade.
4. Hat die Tür oder das Fenster einen Kontakt, wähle ihn dort aus.

Der Server zählt wie am Fenster: 0 % ist offen, 100 % ist zu. Home Assistant zählt andersherum.

**Fassade:** Das gelbe Band zeigt, wann die Sonne auf die gewählte Seite scheint. Steht dein Haus schräg oder ist ein Baum im Weg, stellst du das daneben ein. Das Haus ist ein Muster, die Sonnenbahn gilt für deinen Ort.

**Morgens und abends:** Schalte zuerst die Zeiten in Home Assistant oder in der Integration ab. Öffne dann **Automatik**, **Morgens und abends**, stell die Grenzen ein und schalte es an. An Wochenenden und Feiertagen gilt die zweite Zeit. Ausnahmen stellst du beim einzelnen Rollladen ein. Der **Tagesplan** zeigt, was war und was noch kommt.

Fährst du selbst, lässt der Server diesen Rollladen bis 5 Uhr am nächsten Morgen in Ruhe, auch abends. **Wieder nach Plan fahren** gibt ihn früher zurück. Eine Tür ohne Kontakt schließt er abends nicht.

**Hitze und Wärme:** Schalte zuerst den Hitzeschutz in Home Assistant oder in der Integration ab. Unter **Automatik**, **Hitze draußen halten** siehst du, wie ein klarer Julitag liefe, und an heißen Tagen, was der Server getan hätte. Passt es, schaltest du es ein. Er schließt ab 25 °C Tageshöchstwert nur die Sonnenseite, ohne eigene Wahl bis 70 %. Dafür muss der Antrieb Zwischenstellungen kennen und die Hausseite gewählt sein. **Sonnenwärme hereinlassen** öffnet an kalten, sonnigen Tagen, was auf der Sonnenseite noch unten ist.

**Urlaub:** Schalte zuerst „Morgens und abends“ ein. Unter **Automatik**, **Urlaub** wählst du den ersten und den letzten Tag. Dazwischen fährt jeder Rollladen jeden Tag zu einer etwas anderen Zeit: morgens etwas später, abends etwas früher oder später. Danach gelten von selbst wieder deine Zeiten. Ausnahmen, Sturm, Frost und Hitzeschutz gelten weiter. Schließe vor der Abreise Türen und Fenster, denn bei offener Tür bleibt der Rollladen oben.

**Aufs Handy:** Unter **Meldungen** tippst du dein Handy an und wählst bei „Rollläden“ zwischen „nichts“, „wenn etwas hakt“ und „auch jede Fahrt“. Es hakt, wenn einer nach zwei Versuchen nicht ankommt oder abends eine Tür nach einer halben Stunde noch offen steht. Solche Meldungen kommen nur zwischen 7 und 22 Uhr und nicht in deiner Ruhezeit.

**Automatik bei Sturm:** Sie wirkt nur, wenn „Bei Sturm nie halb“ an ist. Er fährt dann ganz auf oder ganz zu, was näher liegt. Bei offenem Fenster fährt er immer auf. Unter 4 °C nach Regen oder Schnee bewegt er nichts von selbst.

Offene Türen und Fenster mit Kontakt lässt „Alle runter“ aus, Türen ohne Kontakt auch. Einzeln kannst du sie trotzdem fahren.

Fällt der Server aus, bleiben die Rollläden stehen. Schalter und Home Assistant gehen weiter. Schließt die Integration deine Rollläden schon bei Sturm oder Hitze, schalte das dort ab, damit nicht zwei fahren.

## Markise

![Seite Markise](bilder/markise.jpg)

Du brauchst eine Markise, die sich in Home Assistant aus- und einfahren lässt.

1. Tippe in der Leiste auf **Beschattung**, dann auf **Markise**, und wähle den Antrieb. Vorhersage, Windmesser und Regenmelder übernimmt der Server aus dem Modul Wetter, wenn sie dort schon sitzen.
2. Mach die **Fahrprobe**. Stell dich so hin, dass du die Markise siehst, und halte den Platz darunter frei. Der Server fährt zwei Sekunden lang und fragt dann, was passiert ist. Ohne Probe fährt nichts.
3. Wähle die **Windklasse**. Sie steht auf dem Typenschild oder in der Anleitung.

   | Klasse | Sie fährt ein ab |
   |---|---|
   | 0 | 20 km/h |
   | 1 | 28 km/h |
   | 2 | 38 km/h |
   | 3 | 49 km/h |
   | weiß ich nicht | 28 km/h |

4. Schalte **Schützen** ein. Mit **Nur Knöpfe** fährt der Server nichts von selbst.

Der Server fährt die Markise ein:

- sofort, wenn eine Böe die Grenze erreicht
- eine halbe Stunde vor angekündigtem Wind, ohne eigenen Windmesser eine Stunde vorher
- eine Stunde vor einem Gewitter
- bei Regen und bei Sonnenuntergang
- wenn eine halbe Stunde lang jeder Wetterwert fehlt

Fährst du sie im Regen oder am Abend bewusst aus, lässt der Server sie aus diesem Grund bis zum nächsten Morgen in Ruhe. Vor Wind und Gewitter schützt er weiter. Kommt sie nicht an, versucht er es noch einmal und meldet sich dann.

### Beschatten

Mit einem eigenen Windmesser kann der Server die Markise bei Sonne auch ausfahren.

1. Tippe bei „Wie viel darf der Server?“ auf **Probelauf einrichten**.
2. Wähle, wohin deine Terrasse zeigt, und ob ein Haus oder Bäume im Weg stehen.
3. Starte den **Probelauf**. Der Server schaut mindestens 14 Tage zu, davon drei mit Sonne. Er schreibt auf, wann er gefahren wäre, und bewegt nichts.
4. Schalte jede Regel ab, die deine Markise bisher ausfährt, und wähle **Schützen und beschatten**.

Er fährt nur aus, wenn die Sonne zehn Minuten lang auf die Terrasse scheint, es warm genug ist, die Böen mindestens ein Viertel unter deiner Grenze bleiben und kein Regen in Sicht ist. Ist die Sonne weg, fährt er sie ein. Nach starkem Wind wartet er eine halbe Stunde. Mehr als sechs Fahrten am Tag macht er für den Schatten nicht.

Fährst du selbst, lässt er sie bis zum nächsten Morgen um 5 Uhr in Ruhe. Schützen darf er sie weiter.

### Wenn der Server ausfällt

Ist der Server aus, kann er nichts mehr schützen. Dafür schreibt er dir eine Automation, die in Home Assistant läuft. Antwortet der Server zehn Minuten lang nicht, fährt sie die Markise ein.

1. Tippe auf der Seite Markise auf **Und wenn der Server ausfällt?** und auf **Datei erstellen**.
2. Lege die Datei `strom_waerme_notfall.yaml` neben deine `configuration.yaml` und trage dort ein:

   ```yaml
   homeassistant:
     packages:
       strom_waerme: !include strom_waerme_notfall.yaml
   ```

   Gibt es `homeassistant:` schon, ergänze nur die Zeilen darunter.
3. Prüfe die Konfiguration und starte Home Assistant neu. Danach steht auf der Seite **Sie wacht**.
4. Probiere es einmal aus: Fahre die Markise aus und führe die Automation „Markise Notfall“ in Home Assistant von Hand aus.

Der Server ersetzt keinen Windwächter am Motor. Ohne Strom, WLAN oder Home Assistant fährt er nichts. Am Wandtablet gehen nur Einfahren und Anhalten.

## Handys

<img src="bilder/meldungen.jpg" alt="Seite Meldungen" width="300">

1. Installiere die Home-Assistant-App auf dem Handy und erlaube Mitteilungen.
2. Tippe im Server auf **Einstellen**, **Meldungen**, **Handy hinzufügen**.
3. Öffne das Handy in der Liste und tippe auf **Test senden**.
4. Der Server ist am Anfang leise und schreibt nur auf, was er gemeldet hätte. Passt es nach ein paar Tagen, tippe auf **Laut schalten**.

Nutzt du die Integration „Strom & Wärme“ in Home Assistant, stelle dort die Meldungen von Modul 9 ab. Sonst kommt alles doppelt.

## Wandtablet

![Ansicht am Wandtablet](bilder/wandtablet.jpg)

1. Lege unter **Einstellen**, **Benutzer** ein Tablet an. Du bekommst einen Code.
2. Öffne am Tablet die Adresse des Servers und tippe auf **Als Tablet verbinden**.
3. Stelle den Bildschirm auf „immer an“.

Ab Stufe 3 füllt eine Warnung den ganzen Bildschirm, bis jemand „Verstanden“ tippt. Einen Ton gibt es nicht.

## Updates

- **Home Assistant:** Sie erscheinen dort wie bei jeder App.
- **Sonst:** Der Server sucht selbst. Korrekturen spielt er nachts ein, neue Funktionen erst nach deinem Tipp. Beides lässt sich im Update-Center ändern.

Vorher legt der Server eine Sicherung an. Startet die neue Version nicht, läuft von selbst die alte weiter.

## Hilfe

**Der Server läuft, aber etwas stimmt nicht:** Tippe unten auf **Stimmt etwas nicht?**. Der Fehler-Check sucht die Ursache. Danach kannst du anonym ein Ticket senden, die Antwort kommt in den Server.

**Der Server lässt sich nicht installieren oder öffnen:** Melde es unter [Issues](https://github.com/Maddog3010/strom-waerme-server/issues/new/choose). Das ist öffentlich, schreib keine Passwörter hinein.

| Problem | Lösung |
|---|---|
| Kein Einrichtungs-Code im Protokoll | Scrolle zum Anfang oder starte neu. Der Code bleibt derselbe, bis du dich angelegt hast. |
| App startet nicht, „Port 8099 belegt“ | Ein anderes Programm nutzt den Port. Ändere ihn in Home Assistant bei der App unter Konfiguration oder in der `docker-compose.yml`. |
| Die Seite öffnet sich unterwegs nicht | Der Server ist nur im Heimnetz erreichbar. Nimm ein VPN und öffne keinen Port ins Internet. |

## Entfernen

- **Home Assistant:** App deinstallieren. Hake dabei an, dass auch die Daten gelöscht werden.
- **Proxmox:** Container stoppen und löschen.
- **Docker:** `docker compose down -v` löscht den Server **mit allen Daten**.
- **Debian:** `systemctl disable --now strom-waerme`, dann `/opt/strom-waerme`, `/var/lib/strom-waerme` und `/etc/systemd/system/strom-waerme.service` löschen.
