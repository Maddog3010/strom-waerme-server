# Veröffentlichen

## Einmal einrichten

1. Öffentliches, leeres Repository `strom-waerme-server` anlegen.
2. Auf dem Mac im Projektordner die Schlüssel anlegen:

   ```
   python3 -m venv .venv && .venv/bin/pip install cryptography
   .venv/bin/python -m werkzeuge.paket schluessel
   ```

   Die öffentlichen Teile landen in `starter/schluessel.json` und gehören ins Repository.
   Die geheimen liegen in `~/strom-waerme-schluessel`. Bewahre davon eine Kopie an einem sicheren Ort auf:
   Ohne sie bekommt kein bestehender Server mehr ein Update.
3. Bei GitHub unter *Settings → Environments* zwei Umgebungen anlegen, beide nur für den Zweig `main`:

   | Umgebung | Geheimnis | Zusätzlich |
   |---|---|---|
   | `beta` | `SCHLUESSEL_BETA` = Inhalt von `beta.txt` | |
   | `stabil` | `SCHLUESSEL_STABIL` = Inhalt von `stabil.txt` | *Required reviewers*: du selbst |

4. Nach der ersten Veröffentlichung das Paket `strom-waerme-server` unter *Packages* auf öffentlich stellen. Sonst können Docker und Home Assistant das Abbild nicht laden.

## Neue Version

1. In `AENDERUNGEN.md` einen Abschnitt schreiben, die Nummer in `VERSION` erhöhen, auf `main` hochladen.
2. Nach grünen Tests erscheint sie von selbst im Kanal Beta.
3. Für Stabil in GitHub den wartenden Lauf öffnen und auf *Approve* tippen. Es wird genau das Paket freigegeben, das als Beta gelaufen ist.

`0.1.1` nach `0.1.0` ist eine Korrektur und wird nachts von selbst eingespielt. `0.2.0` ist eine neue Funktion und wartet auf einen Tipp.

## App für Home Assistant

Sie liegt fertig auf dem Zweig `kanal` und entsteht bei jeder Veröffentlichung aus dem Ordner `ha/` und `werkzeuge/ha_app.py`. Erst ist das Abbild da, dann wird die App umgestellt.
Vorher startet der Ablauf das Abbild einmal wie bei Docker und einmal wie in Home Assistant (`werkzeuge/abbildtest.sh`).

## Wenn sich Python, eine Bibliothek oder der Starter ändert

Update-Pakete enthalten nur das Programm. Ändert sich `requirements.txt` oder der Starter, muss `BASIS` in `starter/paket.py` um eins steigen.
Bestehende Server zeigen dann den Hinweis, das Installations-Skript noch einmal auszuführen. Einstellungen bleiben dabei erhalten.
