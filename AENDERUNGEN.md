# Änderungen

## 0.1.16

- Neu: Urlaub. Zwischen zwei Tagen fährt jeder Rollladen jeden Tag zu einer etwas anderen Zeit. Danach gelten von selbst wieder deine Zeiten.
- Neu: Rollläden melden sich auf dem Handy. Etwa wenn einer nicht ankommt oder abends eine Tür noch offen steht, auf Wunsch auch bei jeder Fahrt. Du wählst es je Handy, und es kommt nur zwischen 7 und 22 Uhr.
- Geändert: „Heute noch“ zeigt höchstens fünf Zeilen, der Rest steht im Tagesplan.
- Geändert: Ein Ticket verrät weder deinen Urlaub noch die Namen deiner Rollläden aus Meldungen.

## 0.1.15

- Neu: Hitze draußen halten. An heißen Tagen geht nur die Hausseite herunter, auf die gerade die Sonne scheint, und nur so weit, dass Licht hereinkommt. Ist die Sonne weg, öffnet der Server wieder.
- Neu: Rückblick vor dem Einschalten. Der Server schreibt an heißen Tagen auf, was er getan hätte, ohne etwas zu bewegen. Ein berechneter Julitag zeigt dir schon im Winter, wann welche Seite dran wäre.
- Neu: Sonnenwärme nutzen. An kalten, sonnigen Tagen öffnet er auf der Sonnenseite, was noch unten ist. Auf Wunsch schließt er bei Kälte abends früher.
- Neu: Raumtemperatur je Rollladen. Ist der Raum noch kühl, bleibt er trotz Sonne offen.
- Neu: Der Punkt „Bei Hitze schließt er nicht“ im Fehler-Check.

## 0.1.14

- Neu: Morgens und abends. Der Server öffnet deine Rollläden, wenn es hell wird, und schließt sie, wenn es dunkel wird, oder zu festen Uhrzeiten. Du setzt Grenzen, für Wochenende und Feiertage eigene. Du schaltest es selbst ein.
- Neu: Ausnahmen je Rollladen. Das Schlafzimmer öffnet zum Beispiel nie von selbst, das Kinderzimmer schließt früher.
- Neu: Tagesplan. Er zeigt für jeden Rollladen, was heute war und was noch kommt.
- Neu: Fährst du selbst, lässt der Server diesen Rollladen bis zum nächsten Morgen in Ruhe. Mit einem Tipp gibst du ihn früher zurück.
- Neu: Steht abends die Tür offen, wartet er und schließt, wenn sie zwei Minuten zu ist. Bei Frost und Nässe wartet er ebenso.
- Neu: Rollläden auf der Startseite am Wandtablet, mit Hoch, Stopp und Runter für alle.
- Neu: Der Punkt „Morgens oder abends fährt er nicht“ im Fehler-Check.

## 0.1.13

- Neu: Beschattung. Rollläden und Markise stehen jetzt auf einer Seite. Du wählst deine Rollläden aus Home Assistant alle auf einmal aus und fährst sie einzeln oder gemeinsam, auch vom Wandtablet.
- Neu: Fassade mit Sonnenbahn. Ein Haus in 3D zeigt, wo die Sonne steht, welche Fenster sie trifft und wohin sie heute noch wandert. Der Regler zieht sie durch den Tag.
- Neu: Fahrprobe für alle Rollläden nacheinander. Du tippst nur die an, die falsch herum liefen.
- Neu: Offene Türen und Fenster mit Kontakt bleiben bei „Alle runter“ oben. Geht die Tür unterwegs auf, hält der Rollladen an. Türen ohne Kontakt fährt er nie von selbst herunter.
- Neu: Bei Sturm bleibt kein Rollladen auf halber Höhe, wenn du das einschaltest. Bei Frost nach Regen oder Schnee fragt der Server, bevor er fährt.
- Neu: Der Punkt „Ein Rollladen fährt nicht“ im Fehler-Check.
- Geändert: In der Leiste steht „Beschattung“ statt „Markise“. Deine Markise findest du dort, alle Einstellungen bleiben.
- Behoben: Ein Ticket enthält den Namen deiner Markise nicht mehr.

## 0.1.12

- Neu: Notfall. Der Server schreibt dir eine Automation für Home Assistant. Antwortet er zehn Minuten lang nicht, fährt sie deine Markise ein. Auf der Seite Markise siehst du, ob sie wacht.
- Neu: Drei Punkte im Fehler-Check: „Die Markise fährt nicht“, „Sie fährt zu oft“ und „Sie blieb draußen“.

## 0.1.11

- Neu: Beschatten. Scheint die Sonne auf deine Terrasse und ist es ruhig, fährt der Server die Markise aus und danach wieder ein. Dafür braucht er einen eigenen Windmesser.
- Neu: Probelauf. Der Server schreibt mindestens 14 Tage lang auf, was er getan hätte, und stellt daneben, was du getan hast. Erst danach lässt sich das Beschatten einschalten.
- Neu: Sonne auf der Terrasse. Du sagst, wohin sie zeigt, der Server rechnet die Zeiten für jeden Tag aus.
- Neu: Fährst du selbst, hältst du die Markise bis zum nächsten Morgen in der Hand. Der Schutz läuft weiter.
- Neu: Misst deine Wetterstation Sonnenstrahlung oder Helligkeit, zählt dieser Wert statt der Wolken aus der Vorhersage.
- Neu: Die Markise steht auf der Startseite am Wandtablet. Einfahren geht dort mit einem Tipp.

## 0.1.10

- Neu: Modul Markise. Der Server fährt deine Markise aus Home Assistant ein, bevor Böen, Gewitter oder Regen ihr schaden, und abends bei Sonnenuntergang.
- Neu: Fahrprobe. Du siehst einmal zu, danach kennt der Server die richtige Richtung. Ohne Probe fährt nichts.
- Neu: Die Grenze richtet sich nach der Windklasse deiner Markise. Bis zu drei Markisen, jede mit eigener Grenze.
- Neu: Ausfahren, Anhalten und Einfahren vom Handy aus. Am Wandtablet gehen nur Einfahren und Anhalten.
- Neu: Der Tag als Bild, mit Böen, Regen und Fahrten. Jede Fahrt steht mit ihrem Grund im Verlauf.
- Neu: Kommt die Markise bei Gefahr nicht an, versucht der Server es noch einmal und meldet sich dann auf den Handys.
- Geändert: Der Server liest in Home Assistant nicht mehr nur, er fährt auch die Markise, die du auswählst. Alle anderen Antriebe, auch Tore, bleiben gesperrt.

## 0.1.9

- Neu: Der Server sieht jetzt aus wie die Integration. Bunte Symbole, Kopfleiste, Kacheln mit farbigen Zahlen und das Haus, das zum Wetter passt.
- Neu: Die Startseite zeigt deinen Tag auf einen Blick, mit Sonne, Verbrauch, Strompreis und Wetter. Dazu Hinweise nach Dringlichkeit und die Woche.
- Neu: Suche. Oben oder mit Strg K findest du jede Seite und ein paar Befehle, zum Beispiel „Heute stumm“.
- Neu: Die Glocke zeigt auf jeder Seite, was gerade wichtig ist. Daneben steht dein Profil.
- Neu: Fünf Farbtöne unter Einstellen, Aussehen: Warm, Meer, Abend, Polar und Glut.
- Geändert: Netzstrom ist jetzt überall rot, wie in der Integration.

## 0.1.8

- Neu: Meldung, wenn die Solaranlage nichts liefert, obwohl es seit zwei Stunden hell ist.
- Neu: Meldung, wenn Zähler, Solaranlage oder Speicher seit einer Stunde schweigen. Nachts darf der Wechselrichter schlafen.
- Neu: Strom übrig. Auf Wunsch sagt der Server Bescheid, mit deinem eigenen Text und höchstens zweimal am Tag.
- Neu: Ungewöhnlicher Verbrauch. Auf Wunsch meldet der Server, wenn das Haus drei Stunden lang mehr braucht als sonst um diese Zeit.
- Neu: Je Handy wählbar, ob es Strom-Meldungen bekommt. Was auffällt, steht auch auf den Seiten Heute und Energie.
- Neu: Drei weitere Punkte im Fehler-Check, für Speicher, alte Werte und Strom-Meldungen.
- Geändert: „Energie einrichten“ gehört jetzt zu den ersten Schritten.
- Behoben: Wer eine Seite im Fehler-Check neu lud, sah nur „404“.
- Behoben: Am kleinen Wandtablet ragte die Zeile „Heute“ bei den nächsten Tagen heraus.

## 0.1.7

- Neu: Große Verbraucher. Wallbox, Waschmaschine und andere zählen einzeln, mit Anteil Sonne und Kosten. Jedes Gerät aus Home Assistant, das Strom misst, kann mitmachen.
- Neu: Alte Werte. Der Server übernimmt die Stundenwerte aus Home Assistant. Du siehst das Ergebnis, bevor etwas gespeichert wird, und kannst es wieder entfernen.
- Neu: Jahre davor. Trage Summen von deinen Abrechnungen ein. Die neue Ansicht „Alle“ zeigt jedes Jahr nebeneinander.
- Neu: Energie auf der Seite Heute und am Wandtablet.
- Neu: Der Fehler-Check prüft, ob ein Verbraucher zählt.

## 0.1.6

- Neu: Woche, Monat und Jahr. Mit Vergleich bis zum gleichen Tag im Zeitraum davor. Ein Tipp auf einen Balken öffnet den Tag oder Monat.
- Neu: Strompreis. Wahlweise direkt von Tibber, aus Home Assistant oder als fester Preis. Jede Viertelstunde rechnet mit ihrem eigenen Preis.
- Neu: Günstigste Stunden. Mit Tibber stehen die Preise für heute und morgen auf der Seite Energie.
- Neu: Geld. Was der Strom gekostet hat, was die Einspeisung bringt und welchen Vorteil die Anlage hat.
- Neu: Der Fehler-Check prüft, ob der Preis stimmt oder fehlt.

## 0.1.5

- Neu: Energie. Was gerade fließt, was der Tag gebracht hat und woher der Strom kam. Zum Blättern durch die Tage.
- Neu: Fronius direkt. Der Server findet den Wechselrichter im Heimnetz und liest ihn ohne Umweg. Er schaltet dort nichts.
- Neu: Stromzähler, Solaranlage und Speicher auch aus Home Assistant. Schweigt der Zähler, springt die Reserve ein.
- Neu: Der Hausverbrauch zählt auch nachts richtig, und Netzstrom im Speicher gilt nicht als Sonne.
- Neu: Nach einer Pause holt der Server fehlende Werte aus den Zählerständen nach. Lücken stehen offen da.
- Neu: Fünf Punkte für Energie im Fehler-Check.

## 0.1.4

- Neu: Strom & Wärme als App in Home Assistant. Für alle ohne eigenen Server. Die Verbindung zu Home Assistant ist dort ein Tipp, ohne Zugriffsschlüssel.
- Neu: Erste Schritte. Auf „Heute“ steht, was nach der Installation noch fehlt.
- Neu: Anleitung mit Bildern. Für Home Assistant, Proxmox, Docker und Debian.
- Geändert: Das Docker-Abbild richtet seinen Datenordner selbst ein. Eigene Ordner auf NAS-Geräten machen damit keine Probleme mehr.
- Geändert: Startet Home Assistant gerade neu, steht das jetzt so da.

## 0.1.3

- Neu: Meldungen aufs Handy. Über die Home-Assistant-App, für jedes Handy einzeln einstellbar. Jede Gefahr meldet sich einmal je Stufe.
- Neu: „Verstanden“ und „Heute stumm“. Ab Stufe 3 erinnert der Server bis zu dreimal, bis jemand bestätigt.
- Neu: Erinnerungen. „Markise einfahren“ oder ein eigener Text. Den Zeitpunkt bestimmt das Wetter.
- Neu: Wandtablet. Alles auf einen Blick, und bei Unwetter füllt die Warnung den ganzen Bildschirm.
- Neu: Leiser Start. Der Server schreibt erst nur auf, was er gemeldet hätte, bis du ihn laut schaltest.
- Neu: Probealarm mit Stufe 1 bis 4 und acht neue Punkte im Fehler-Check.
- Geändert: Updates warten nachts, wenn gerade eine Warnung ab Stufe 2 gilt oder bald beginnt.
- Geändert: Für die Meldungen ruft der Server in Home Assistant den Meldedienst deiner Handys auf. Sonst liest er dort weiter nur.

## 0.1.2

- Neu: Eigene Warnungen. Sturm, Gewitter, Starkregen, Frost, Glätte und Hitze aus deinen Messwerten, der Vorhersage und dem Radar. Die Grenzen bestimmst du.
- Neu: Vorhersage. 48 Stunden mit Temperatur, Böen und Regen, dazu sieben Tage.
- Neu: Regenradar. Karte um deinen Ort und der Regen der nächsten zwei Stunden, ohne fremde Kartendienste.
- Neu: Ein Satz sagt alles. Oben steht, was gerade gilt und was kommt. Jede Gefahr steht nur einmal da, mit Grund.
- Neu: Rückblick auf 30 Tage. Du siehst, wie oft eine Warnung gegriffen hätte.
- Neu: Unsinnige Messwerte zählen nicht. Meldet ein Sensor 200 km/h bei Flaute, gilt der DWD.

## 0.1.1

- Neu: Home Assistant. Geräte auswählen wie unter „Geräte & Dienste“: Integration, dann Gerät, dann Haken. Der Server liest nur.
- Neu: DWD und NINA. Beide direkt verbunden, ohne Konto. Du gibst nur deinen Ort an.
- Neu: Wetter. Das Wetter jetzt und die amtlichen Meldungen für deinen Ort. Eigene Messwerte gehen vor.
- Neu: Plätze. Das Modul zeigt, was es braucht, und führt dich beim ersten Mal durch.
- Neu: Fehler-Check für Geräte. Fünf weitere Punkte finden Störungen bei Home Assistant, DWD, NINA und einzelnen Sensoren.

## 0.1.0

- Neu: Eigener Server. Strom & Wärme läuft unabhängig von Home Assistant.
- Neu: Update-Center. Neue Versionen kommen von GitHub, eine kaputte geht von selbst zurück.
- Neu: Fehler-Check. 13 Punkte für Anzeige, Bedienung, Server und Updates.
- Neu: Anonyme Tickets. Fragen, Fehler und Wünsche senden, ohne Konto und Namen.
- Neu: Sicherungen. Jede Nacht von selbst und vor jedem Update.
