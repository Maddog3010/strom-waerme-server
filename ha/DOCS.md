# Strom & Wärme als App in Home Assistant

## Einrichten

1. Tippe auf „Starten“ und warte etwa eine Minute.
2. Öffne den Reiter „Protokoll“. Dort steht der **Einrichtungs-Code**.
3. Tippe auf „Benutzeroberfläche öffnen“ und lege dich als Admin an. Dieses Konto gehört nur zu Strom & Wärme.
4. Wähle deinen Ort. Danach arbeitet das Wetter.
5. Verbinde Home Assistant unter „Einstellen“, „Verbindungen“. Ein Tipp genügt, ein Zugriffsschlüssel ist nicht nötig.

## Energie

Tippe in der Leiste auf „Energie“ und wähle deinen Stromzähler. Ein Fronius mit Smart Meter lässt sich im Heimnetz suchen, alles andere nimmst du aus Home Assistant. Solaranlage, Speicher und Reserve sind freiwillig. Beim Fronius GEN24 muss am Wechselrichter unter „Kommunikation“ die Solar API eingeschaltet sein.

Den Strompreis nimmst du unter „Quellen“ direkt von Tibber, aus Home Assistant oder als festen Preis. Dann rechnet die Seite auch in Euro.

Unter „Quellen“ wählst du auch große Verbraucher und übernimmst die alten Stundenwerte aus Home Assistant. Unter „Einstellen“, „Meldungen“ sagst du, was der Server zum Strom melden soll.

## Rollläden

Tippe in der Leiste auf „Beschattung“ und wähle deine Rollläden aus Home Assistant. Bei der Fahrprobe fährt der Server jeden kurz an, und du tippst an, was falsch herum lief. Wähle danach bei jedem die Seite des Hauses. Unter „Fassade“ siehst du dann, wann die Sonne hereinscheint.

Von selbst fährt der Server Rollläden morgens und abends, bei Hitze und Kälte und bei Sturm, alles erst, wenn du es einschaltest. Türen und Fenster mit Kontakt bleiben offen, solange sie offen stehen.

Bist du verreist, wähle unter „Automatik“, „Urlaub“ den ersten und den letzten Tag. Dann fährt jeder Rollladen jeden Tag zu einer etwas anderen Zeit. Unter „Meldungen“ wählst du je Handy, ob sich Rollläden melden, wenn etwas hakt.

## Markise

Tippe in der Leiste auf „Beschattung“, dann auf „Markise“, und wähle den Antrieb aus Home Assistant. Danach folgt die Fahrprobe: Der Server fährt kurz, und du sagst, ob sie herauskam oder hineinfuhr. Stelle dann die Windklasse ein und schalte „Schützen“ ein.

Der Server fährt die Markise bei Böen über der Grenze sofort ein, bei angekündigtem Wind, Gewitter und Regen vorher und abends bei Sonnenuntergang. Ein eigener Windmesser macht den Schutz besser. Mit ihm kann der Server sie nach einem Probelauf bei Sonne auch ausfahren. Für den Fall, dass der Server ausfällt, schreibt er dir auf der Seite eine Automation für Home Assistant. Einen Windwächter am Motor ersetzt der Server nicht, denn ohne Strom, WLAN oder Home Assistant fährt er nichts.

## Handys

Unter „Einstellen“, „Meldungen“ wählst du Handys mit der Home-Assistant-App aus. Der Server startet leise: Er schreibt erst nur auf, was er gemeldet hätte. Passt es, schaltest du ihn dort laut.

Nutzt du die Integration „Strom & Wärme“, dann stelle dort die Meldungen von Modul 9 ab. Sonst kommt alles doppelt.

## Wandtablet

Lege unter „Benutzer“ ein Tablet an. Öffne am Tablet `http://homeassistant.local:8099`, wähle „Als Tablet verbinden“ und gib den Code ein.

## Updates

Sie kommen über Home Assistant wie bei jeder App. Mit „Automatische Updates“ geht es von selbst. Startet eine neue Version nicht, läuft von selbst die alte weiter.

## Sicherung

Die Sicherung von Home Assistant enthält alles. Für einen sauberen Stand hält die App dabei kurz an.

## Was die App in Home Assistant darf

Der Zugang über Home Assistant kennt keine Abstufung. Der Server begrenzt sich deshalb selbst: Er liest Geräte und Werte, schickt Meldungen an die Handys, die du auswählst, und fährt nur die Rollläden und die Markise, die du unter „Beschattung“ auswählst. Jeden anderen Befehl lehnt er ab, bevor er hinausgeht.

## Von unterwegs

Die App öffnet sich nur im Heimnetz. Öffne keinen Port ins Internet, nimm ein VPN.

## Beta und Stabil

Beide Apps haben getrennte Daten und nutzen denselben Port. Installiere nur eine davon.

## Hilfe

In der Oberfläche steht auf jeder Seite „Stimmt etwas nicht?“. Der Fehler-Check sucht die Ursache, danach kannst du anonym ein Ticket senden. Lässt sich die App gar nicht öffnen, melde es bei [GitHub](https://github.com/Maddog3010/strom-waerme-server/issues).
