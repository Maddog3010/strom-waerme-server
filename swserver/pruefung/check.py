"""Fehler-Check: Punkte, Prüfkette und Bericht.

Jeder Punkt ist eine Funktion. Einen Punkt ohne Prüfung kann es so nicht geben.
Eine Prüfung liest nur und gibt Glieder zurück. Das erste Glied, das nicht stimmt, ist das Ergebnis.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import email.utils
import json
import re
import secrets
import shutil
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import aiohttp

from starter.paket import lade_schluessel, lies_json
from starter.sicherung import liste as sicherungen
from starter.sicherung import pruefe_datei

from ..module import gefahren as gf
from ..module import notfall, wetter
from ..module.melden import in_ruhe
from ..verbindungen.dienst import Stoerung

FORM = 1
MAX_ZEICHEN = 40_000
GRUPPEN = {"anzeige": "Anzeige und Bedienung", "geraete": "Geräte und Verbindungen", "wetter": "Wetter und Warnungen", "energie": "Energie", "markise": "Markise", "rollo": "Rollläden", "melden": "Meldungen", "server": "Server und Updates"}


@dataclass
class Glied:
    name: str
    text: str
    ok: bool | None = True          # None: ließ sich nicht prüfen
    schuld: str = "programm"        # einstellung | geraet | programm
    loesung: str = ""
    aktion: dict | None = None      # {"titel", "ziel"} oder {"titel", "geraet": {…}}


PUNKTE: dict[str, dict] = {}


def punkt(i: str, titel: str, was: str, messung: str = ""):
    def w(f):
        PUNKTE[i] = {"id": i, "gruppe": i.split(".")[0], "titel": titel, "was": was, "messung": messung, "f": f}
        return f
    return w


def zahl(m: dict, k: str, sonst: float = -1) -> float:
    v = m.get(k)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else sonst


def _wege(m: dict) -> Glied:
    p = zahl(m, "ping")
    if p < 0:
        return Glied("Verbindung", "nicht gemessen", None)
    return Glied("Verbindung", f"Antwort nach {p:.0f} ms", p < 1500, "geraet", "Die Verbindung zum Server ist langsam. Prüfe das WLAN an dieser Stelle.")


def _browserfehler(m: dict) -> Glied:
    f = [str(x)[:200] for x in m.get("fehler", []) if x][:5] if isinstance(m.get("fehler"), list) else []
    return Glied("Seite", f"Fehler im Browser: {f[0]}" if f else "keine Fehler im Browser", not f, "programm")


def _abstuerze(k, stunden: int = 24) -> list[dict]:
    a = lies_json(k.daten / "starter" / "abstuerze.json", []) or []
    return [x for x in a if time.time() - x["zeit"] < stunden * 3600]


def _platz(k) -> Glied:
    d = shutil.disk_usage(k.daten)
    frei = d.free / 1e9
    return Glied("Speicherplatz", f"{frei:.1f} von {d.total / 1e9:.0f} GB frei", d.free > 300e6, "geraet", "Der Speicher ist fast voll. Vergrößere den Container oder lösche alte Dateien darin.")


def _laeuft(k) -> Glied:
    a = _abstuerze(k)
    return Glied("Programm", f"{len(a)} Abstürze in 24 Stunden" if a else f"läuft seit {dauer(time.time() - k.seit)}", not a, "programm")


def dauer(s: float) -> str:
    s = int(s)
    for teil, ein, mehr in ((86400, "Tag", "Tagen"), (3600, "Stunde", "Stunden"), (60, "Minute", "Minuten")):
        if s >= teil:
            n = s // teil
            return f"{n} {ein if n == 1 else mehr}"
    return "weniger als einer Minute"


def anzahl(n: int, eins: str, mehr: str) -> str:
    return f"{n or 'keine'} {eins if n == 1 else mehr}"


# ---------------------------------------------------------------- Anzeige und Bedienung
@punkt("anzeige.laedt", "Seite lädt nicht", "Antwortzeit, Fehler im Browser", "seite")
async def _(k, m):
    t = zahl(m, "laden")
    return [_wege(m), Glied("Server", "Datenbank ist lesbar", k.sp.pruefe()), _browserfehler(m),
            Glied("Aufbau", f"erste Anzeige nach {t / 1000:.1f} s".replace(".", ",") if t >= 0 else "nicht gemessen", None if t < 0 else t < 6000, "programm")]


@punkt("anzeige.langsam", "Seite ist langsam oder ruckelt", "Messung, 15 Sekunden lang", "ruckeln")
async def _(k, m):
    b, glas = zahl(m, "bilder"), m.get("glas")
    g = Glied("Darstellung", f"{b:.0f} Bilder pro Sekunde" if b >= 0 else "nicht gemessen", None if b < 0 else b >= 40)
    if g.ok is False and glas != "dicht":
        g.schuld, g.loesung = "einstellung", "Das Gerät schafft die durchsichtigen Karten nicht flüssig. Mit dichten Karten läuft es ruhiger."
        g.aktion = {"titel": "Dichte Karten einschalten", "geraet": {"glas": "dicht"}}
    elif g.ok is False:
        g.schuld, g.loesung = "geraet", "Auch mit dichten Karten ruckelt es. Vermutlich ist das Gerät ausgelastet."
    return [_wege(m), _browserfehler(m), g]


@punkt("anzeige.text", "Text ist abgeschnitten", "Messung auf der Seite", "text")
async def _(k, m):
    a = m.get("abgeschnitten") if isinstance(m.get("abgeschnitten"), list) else None
    breite, schrift = zahl(m, "breite"), zahl(m, "schrift", 16)
    return [Glied("Gerät", f"{breite:.0f} Punkte breit, Schrift {schrift:.0f}", breite < 0 or breite >= 320, "geraet", "Das Fenster ist sehr schmal. Ab 320 Punkten passt alles."),
            Glied("Seite", "nicht gemessen" if a is None else f"{len(a)} Stellen zu lang, zuerst {str(a[0])[:80]}" if a else "keine abgeschnittene Stelle gefunden", None if a is None else not a, "programm")]


@punkt("anzeige.knopf", "Knopf ohne Wirkung", "Ein Tipp wird aufgezeichnet", "tipp")
async def _(k, m):
    t = m.get("tipp") if isinstance(m.get("tipp"), dict) else None
    if not t:
        return [Glied("Tipp", "Es wurde kein Tipp aufgezeichnet.", None)]
    return [Glied("Tipp", f"angekommen auf: {str(t.get('ziel', ''))[:80]}", bool(t.get("knopf")), "geraet", "Der Tipp ging neben den Knopf. Versuche es etwas weiter in der Mitte."),
            Glied("Knopf", "ist gesperrt" if t.get("gesperrt") else "ist bereit", not t.get("gesperrt"), "einstellung", "Der Knopf ist gerade gesperrt. Meist fehlt eine Angabe, oder deine Rolle darf das nicht."),
            Glied("Server", f"Antwort {int(zahl(t, 'antwort', 0))}" if zahl(t, "antwort", 0) else "keine Anfrage gesendet", zahl(t, "antwort", 0) < 400), _browserfehler(m),
            Glied("Wirkung", "Seite hat sich geändert" if t.get("wirkung") else "nichts hat sich geändert", bool(t.get("wirkung")), "programm")]


@punkt("anzeige.alt", "Werte sind veraltet", "Verbindung zum Server", "seite")
async def _(k, m):
    ab = abs(zahl(m, "uhr", 0) / 1000 - time.time()) if zahl(m, "uhr", 0) else 0
    v = str(m.get("version") or "")
    return [_wege(m), Glied("Live-Verbindung", "steht" if m.get("live") else "ist unterbrochen", bool(m.get("live")), "geraet", "Die Live-Verbindung fehlt. Oft hilft es, die Seite neu zu laden.", {"titel": "Seite neu laden", "ziel": "neu"}),
            Glied("Oberfläche", f"Stand {v or 'unbekannt'}, Server {k.version}", not v or v == k.version, "geraet", "Im Browser liegt noch die alte Oberfläche.", {"titel": "Seite neu laden", "ziel": "neu"}),
            Glied("Uhrzeit", "stimmt überein" if ab < 90 else f"weicht um {dauer(ab)} ab", ab < 90, "geraet", "Die Uhren von Gerät und Server gehen auseinander. Stelle beide auf automatisch.")]


@punkt("anzeige.lesbar", "Schlecht zu lesen", "Schrift, Farben, Bildschirmfoto", "seite")
async def _(k, m):
    s = zahl(m, "schrift", 16)
    g = Glied("Karten", "dicht" if m.get("glas") == "dicht" else "durchsichtig", m.get("glas") == "dicht", "einstellung", "Dichte Karten sind besser zu lesen, weil kein Bild durchscheint.", {"titel": "Dichte Karten einschalten", "geraet": {"glas": "dicht"}})
    return [Glied("Schrift", f"Größe {s:.0f}", s >= 14, "einstellung", "Im Browser ist eine kleine Schrift eingestellt."), g,
            Glied("Anzeige", "Das sieht nur dein Auge. Häng bitte ein Bildschirmfoto an ein Ticket.", None)]


# ---------------------------------------------------------------- Geräte und Dienste. Namen von Geräten und Orten stehen hier nie.
ZU_VERB, ZU_WETTER = {"titel": "Zu den Verbindungen", "ziel": "verbindungen"}, {"titel": "Zum Wetter", "ziel": "wetter/plaetze"}


def _ha(k) -> list[Glied]:
    h = k.verb.ha
    if not h:
        return [Glied("Einrichtung", "Home Assistant ist nicht verbunden", False, "einstellung", "Verbinde Home Assistant mit Adresse und Zugriffsschlüssel.", {"titel": "Home Assistant verbinden", "ziel": "verbindungen/ha"})]
    s = h.stand()
    return [Glied("Einrichtung", "Adresse und Schlüssel sind hinterlegt"),
            Glied("Verbindung", s["text"] or ("steht" if s["art"] == "ok" else "wird gerade aufgebaut"), None if s["art"] == "verbindet" else s["art"] == "ok", "einstellung" if h.endgueltig else "geraet", s["text"], {"titel": "Verbindung ansehen", "ziel": "verbindungen/ha"})]


@punkt("geraete.ha", "Home Assistant ist nicht verbunden", "Adresse, Schlüssel, Geräteliste")
async def _(k, m):
    r, h = _ha(k), k.verb.ha
    return r if not h else [*r, Glied("Geräteliste", f"{len(h.geraete)} Geräte geladen" if h.geladen else "noch nicht geladen", bool(h.geladen) or None), Glied("Version", h.version or "unbekannt", True)]


@punkt("geraete.wert", "Ein Gerät zeigt keinen Wert", "Verbindung, Sensoren, Zuordnung")
async def _(k, m):
    g = [k.verb.zeige(x) for x in k.verb.gewaehlt()]
    if not g:
        return [Glied("Geräte", "Es ist noch keines ausgewählt.", False, "einstellung", "Wähle zuerst in Home Assistant aus, was der Server nutzen soll.", ZU_VERB)]
    n = lambda *s: sum(x["stand"] in s for x in g)  # noqa: E731
    return [*_ha(k), Glied("Vorhanden", f"{n('fehlt')} von {len(g)} gibt es in Home Assistant nicht mehr" if n("fehlt") else f"alle {len(g)} gefunden", not n("fehlt"), "einstellung", "Ein Gerät wurde in Home Assistant entfernt. Wähle es hier ab oder ersetze es.", ZU_VERB),
            Glied("Zuordnung", f"bei {n('leer')} fehlt ein Sensor" if n("leer") else "vollständig", not n("leer"), "einstellung", "Bei einem Gerät ist noch kein Sensor zugeordnet.", ZU_VERB),
            Glied("Messwerte", f"{n('still')} ohne Wert" if n("still") else "kommen an", not n("still"), "geraet", "Home Assistant bekommt von einem Gerät gerade selbst keinen Wert. Prüfe dort Batterie und Funk.", ZU_VERB)]


@punkt("geraete.fehlt", "Ein Gerät fehlt in der Auswahl", "Geräteliste, Filter")
async def _(k, m):
    r, h = _ha(k), k.verb.ha
    if not h or not h.geladen:
        return r
    l = [g for x in h.liste() for g in x["geraete"]]
    ohne = sum(not g["passt"] for g in l)
    return [*r, Glied("Auswahl", f"{len(l)} Geräte und einzelne Entitäten", bool(l), "geraet", "Home Assistant hat keine Geräte gemeldet."),
            Glied("Filter", f"{ohne} davon zeigt erst „Alle“, weil sie zu keinem Modul passen", True), Glied("Ausgeblendet", "Was in Home Assistant deaktiviert ist, erscheint hier nicht", True)]


@punkt("wetter.alt", "Wetter ist alt oder stimmt nicht", "Ort, Messwerte, Vorhersage")
async def _(k, m):
    d = k.verb.laufend.get("dwd")
    if not d:
        return [Glied("Einrichtung", "Der DWD ist nicht verbunden", False, "einstellung", "Auf dem Platz „Vorhersage und Warnungen“ fehlt der DWD.", ZU_WETTER)]
    eigen = [x for x in k.module.zeige("wetter")["plaetze"] if x["inhalt"] and x["inhalt"]["art"] == "geraet"]
    still = [x for x in eigen if x["inhalt"]["stand"] != "ok"]
    alter = (time.time() - d.messung["zeit"]) if d.messung else 0
    return [Glied("Ort", "ist gewählt", bool(k.verb.ort)),
            Glied("Vorhersage", d.a_vor.fehler or ("ist geladen" if d.a_vor.gut else "wird geladen"), None if not d.a_vor.gut and not d.a_vor.fehler else d.a_vor.frisch, "geraet", f"{d.a_vor.fehler} Der Server versucht es weiter."),
            Glied("Messwerte", d.a_mess.fehler or (f"{dauer(alter)} alt, Station {d.mess_ort['km']:.0f} km entfernt" if d.messung else "keine Station in der Nähe meldet, die Vorhersage springt ein"), not d.a_mess.fehler, "geraet", f"{d.a_mess.fehler} Der Server versucht es weiter."),
            Glied("Eigene Geräte", f"{len(still)} ohne Wert, dafür gilt der DWD" if still else f"{len(eigen)} liefern Werte" if eigen else "keine, es gilt der DWD", not still, "geraet", "Ein eigenes Gerät liefert gerade nichts. Solange gilt der DWD.", ZU_WETTER)]


@punkt("wetter.amtlich", "Eine amtliche Warnung fehlt", "Warngebiet, letzter Abruf")
async def _(k, m):
    d, n = k.verb.laufend.get("dwd"), k.verb.laufend.get("nina")
    if not d:
        return [Glied("Einrichtung", "Der DWD ist nicht verbunden", False, "einstellung", "Auf dem Platz „Vorhersage und Warnungen“ fehlt der DWD.", ZU_WETTER)]
    r = [Glied("Warngebiet", "ist gefunden" if d.zelle else d.a_warn.fehler or "wird gesucht", bool(d.zelle) or (False if d.a_warn.fehler else None), "geraet", d.a_warn.fehler),
         Glied("DWD", d.a_warn.fehler or (f"abgerufen vor {dauer(time.time() - d.a_warn.gut)}, {anzahl(len(d.warnungen), 'Warnung', 'Warnungen')}" if d.a_warn.gut else "wird abgerufen"), None if not d.a_warn.gut and not d.a_warn.fehler else d.a_warn.frisch and not d.a_warn.fehler, "geraet", f"{d.a_warn.fehler} Schau solange auf dwd.de nach.")]
    if not n:
        return [*r, Glied("NINA", "ist nicht verbunden. Meldungen des Bevölkerungsschutzes fehlen deshalb.", False, "einstellung", "NINA ist noch nicht verbunden.", ZU_WETTER)]
    a = n.aufgaben[0]
    return [*r, Glied("NINA", a.fehler or (f"abgerufen vor {dauer(time.time() - a.gut)}, {anzahl(len(n.meldungen), 'Meldung', 'Meldungen')}" if a.gut else "wird abgerufen"), None if not a.gut and not a.fehler else a.frisch and not a.fehler, "geraet", f"{a.fehler} Schau solange auf warnung.bund.de nach.")]


@punkt("wetter.eigen", "Eine eigene Warnung fehlt oder stimmt nicht", "Schalter, Grenze, Werte")
async def _(k, m):
    d = k.verb.laufend.get("dwd")
    if not d:
        return [Glied("Einrichtung", "Der DWD ist nicht verbunden", False, "einstellung", "Auf dem Platz „Vorhersage und Warnungen“ fehlt der DWD.", ZU_WETTER)]
    g, l = wetter.grenzen(k), wetter.lage(k)
    zu = {"titel": "Zu den Warnungen", "ziel": "wetter/warnungen"}
    r = [Glied("Schalter", f"{len(g)} von {len(gf.ARTEN)} sind an", len(g) == len(gf.ARTEN), "einstellung", "Nicht alle eigenen Warnungen sind eingeschaltet: " + ", ".join(t[0] for a, t in gf.ARTEN.items() if a not in g) + " fehlt.", zu)]
    zeig = {"sturm": ("boeen", "Böen", "km/h"), "glaette": ("temp", "Temperatur", "°C"), "hitze": ("temp", "Temperatur", "°C"), "regen": ("regenrate", "Regen", "mm/h")}
    for a, (n, wort, ein) in zeig.items():
        if a in g:
            w = l["werte"].get(n)
            r.append(Glied(gf.ARTEN[a][0], f"Grenze {g[a]} {gf.ARTEN[a][4]}, {wort} jetzt {f'{w["wert"]:g} {ein}'.replace('.', ',') if w else 'unbekannt'}", True))
    r.append(Glied("Glaubwürdig", "ein Messwert passt nicht zur Umgebung und zählt nicht" if l["seltsam"] else "alle Messwerte passen zur Umgebung", not l["seltsam"], "geraet", "Dein Gerät liefert einen Wert, der weit neben allen anderen liegt. Prüfe Standort und Batterie.", ZU_WETTER))
    return [*r, Glied("Ergebnis", anzahl(sum(x["eigen"] for x in l["gefahren"]), "eigene Warnung", "eigene Warnungen") + " in den nächsten 48 Stunden", True)]


@punkt("wetter.radar", "Radar ist leer oder alt", "Letztes Bild, Bilder voraus")
async def _(k, m):
    d = k.verb.laufend.get("dwd")
    if not d:
        return [Glied("Einrichtung", "Der DWD ist nicht verbunden", False, "einstellung", "Auf dem Platz „Vorhersage und Warnungen“ fehlt der DWD.", ZU_WETTER)]
    a, x = d.a_radar, d.radar
    return [Glied("Abruf", a.fehler or (f"vor {dauer(time.time() - a.gut)}" if a.gut else "läuft gerade"), None if not a.gut and not a.fehler else not a.fehler, "geraet", f"{a.fehler} Der Server versucht es weiter."),
            Glied("Bilder", f"{len(x['bilder'])}, das erste ist {dauer(time.time() - x['stand'])} alt" if x else "noch keines", bool(x) if a.gut else None, "geraet", "Der DWD hat keine Bilder geschickt."),
            Glied("Regen", "in der Nähe" if x and x["regen_in_der_naehe"] else "keiner im Umkreis von 120 km. Dann ist die Karte leer.", True)]


# ---------------------------------------------------------------- Energie
ZU_ENERGIE = {"titel": "Zu den Quellen", "ziel": "energie/plaetze"}


def _energie(k) -> tuple[list[Glied], dict]:
    x = k.module.zeige("energie")
    z = next(p for p in x["plaetze"] if p["id"] == "zaehler")["inhalt"]
    if not z:
        return [Glied("Einrichtung", "Der Platz am Netzanschluss ist frei", False, "einstellung", "Das Modul braucht einen Zähler am Netzanschluss.", ZU_ENERGIE)], {}
    l = k.energie.lies(time.time())
    fr = k.verb.laufend.get("fronius")
    r = [Glied("Einrichtung", "Ein Zähler ist gewählt")]
    if fr:
        s = fr.stand()
        nacht = s["art"] == "gestoert" and l["nacht"] is not False
        r.append(Glied("Fronius", ("schläft vermutlich, es ist dunkel" if nacht else s["text"]) if s["art"] == "gestoert" else "antwortet" if s["art"] == "ok" else "wird gefragt", None if s["art"] == "verbindet" or nacht else s["art"] == "ok", "geraet",
                       f"{s['text']} Prüfe, ob das Gerät im Netz ist und noch dieselbe Adresse hat.", {"titel": "Verbindung ansehen", "ziel": "verbindungen"}))
    return r, l


@punkt("energie.leer", "Energie zeigt keine Werte", "Zähler, Fronius, Rechenwerk")
async def _(k, m):
    r, l = _energie(k)
    if not l:
        return r
    return [*r, Glied("Netz", "von der Reserve" if l["reserve"] else "kommt an" if l["netz"] is not None else "kein Wert", l["netz"] is not None, "geraet", "Der Zähler liefert nichts. Nachts schläft mancher Wechselrichter samt Zähler. Dann hilft ein zweiter Zähler als Reserve.", ZU_ENERGIE),
            Glied("Solaranlage", "keine gewählt" if not l["hat_solar"] else "kommt an" if l["solar"] is not None else "kein Wert", l["solar"] is not None, "geraet", "Die Solaranlage liefert am Tag keinen Wert.", ZU_ENERGIE),
            Glied("Speicher", "keiner gewählt" if not l["speicher"] else "kommt an" if l["speicher_da"] else "kein Wert", l["speicher_da"], "geraet", "Der Speicher liefert nichts. Meist fehlt Home Assistant oder ein Sensor.", ZU_ENERGIE),
            Glied("Rechenwerk", f"zuletzt vor {dauer(time.time() - k.energie.letzter)}" if k.energie.letzter else "hat noch nichts gezählt", "Energie" not in k.dienste_fehler)]


@punkt("energie.haus", "Der Hausverbrauch stimmt nicht", "Summe, Vorzeichen, Speicher")
async def _(k, m):
    r, l = _energie(k)
    if not l or l["netz"] is None or l["solar"] is None:
        return [*r, *([Glied("Werte", "sind gerade nicht vollständig", None)] if l else [])]
    roh = l["netz"] + l["solar"] + l["aus"] - l["ein"]
    f = k.energie.fragen()
    return [*r, Glied("Richtung", f"bei {anzahl(len(f), 'Gerät', 'Geräten')} noch unklar" if f else "ist bei allen klar", not f, "einstellung", "Der Server weiß noch nicht, ob ein positiver Wert Bezug oder Einspeisung heißt. Beantworte die Frage auf der Seite Energie.", {"titel": "Zu Energie", "ziel": "energie"}),
            Glied("Summe", f"Netz {l['netz']:.0f} + Sonne {l['solar']:.0f} + Speicher {l['aus'] - l['ein']:.0f} = {roh:.0f} W", roh > -150, "einstellung", "Der Verbrauch wäre negativ. Meist ist ein Vorzeichen vertauscht, oder eine zweite Solaranlage fehlt.", ZU_ENERGIE)]


@punkt("energie.zaehler", "Bezug oder Einspeisung weicht ab", "Vergleich mit dem Zählerstand")
async def _(k, m):
    r, l = _energie(k)
    if not l:
        return r
    s = k.sp.wert("energie.vergleich")
    if not s or time.time() - s["zeit"] < 6 * 3600 or not l["stand"].get("bezug"):
        return [*r, Glied("Vergleich", "Dafür braucht der Zähler einen Zählerstand und der Server ein paar Stunden.", None)]
    t = k.energie.summe(s["zeit"], time.time())
    zeilen = []
    for a, b, wort in (("bezug", "bezug", "Bezug"), ("einspeisung", "ein", "Einspeisung")):
        if a in s and a in l["stand"]:
            soll, ist = l["stand"][a] - s[a], t[b]
            zeilen.append(Glied(wort, f"Zähler {soll:.1f} kWh, gezählt {ist:.1f} kWh".replace(".", ","), abs(soll - ist) < max(.5, .1 * soll), "geraet", "Zähler und Server gehen auseinander. Meist war der Server zeitweise aus, oder der Sensor meldet sich zu selten."))
    return [*r, *zeilen]


@punkt("energie.nacht", "Nachts fehlen Werte", "Schlaf des Wechselrichters, Reserve")
async def _(k, m):
    r, l = _energie(k)
    if not l:
        return r
    b = k.module.belegt("energie")
    direkt = (b.get("zaehler") or {}).get("dienst") == "fronius"
    return [*r, Glied("Reserve", "ein zweiter Zähler springt ein" if b.get("reserve") else "keine gewählt" if direkt else "nicht nötig", bool(b.get("reserve")) or not direkt, "einstellung",
                      "Ältere Fronius-Geräte schalten nachts ab, und mit ihnen der Zähler. Wähle einen zweiten Zähler als Reserve, oder ändere am Wechselrichter die Einstellung für die Nacht.", ZU_ENERGIE),
            Glied("Danach", "Fehlende Stunden holt der Server morgens aus dem Zählerstand nach, wenn kein Speicher mitspielt", True)]


@punkt("energie.luecke", "Ein Tag ist unvollständig", "Lücken, Neustarts")
async def _(k, m):
    r, l = _energie(k)
    if not l:
        return r
    t = k.energie.tag()
    return [*r, Glied("Heute", f"{t['deckung'] * 100:.0f} % der Zeit gezählt", t["deckung"] > .97, "geraet", "Heute fehlt ein Stück. Der Server war aus, oder eine Quelle hat nicht geantwortet."), Glied("Nachgeholt", "ja, aus dem Zählerstand" if t["nachgeholt"] else "nichts", True), _laeuft(k)]


@punkt("energie.geld", "Preis oder Kosten stimmen nicht", "Strompreis, Tarif, fehlende Preise")
async def _(k, m):
    r, l = _energie(k)
    if not l:
        return r
    p, zu = k.energie.preise, {"titel": "Zum Strompreis", "ziel": "energie/platz/preis"}
    lage, t = p.lage(), k.verb.laufend.get("tibber")
    q = lage["quelle"]
    r = [Glied("Quelle", {"tibber": "Tibber", "geraet": "ein Sensor aus Home Assistant", "fest": "fester Preis"}.get(q, "keine gewählt"), bool(q), "einstellung", "Es ist noch kein Strompreis eingestellt. Ohne ihn zeigt das Modul keine Kosten.", zu)]
    if q == "tibber" and t:
        s = t.stand()
        r.append(Glied("Tibber", s["text"] or ("antwortet" if s["art"] == "ok" else "wird gefragt"), None if s["art"] == "verbindet" else s["art"] == "ok", "geraet", s["text"], zu))
    if q:
        r.append(Glied("Preis jetzt", f"{lage['ct']:.1f} ct".replace(".", ",") if lage["ct"] is not None else "fehlt", lage["ct"] is not None, "geraet", "Für die laufende Viertelstunde gibt es keinen Preis. Ein fester Preis springt ein, wenn du einen einträgst.", zu))
        w = k.energie.zeitraum("monat")
        ohne = (w["geld"] or {}).get("offen", 0)
        r.append(Glied("Dieser Monat", f"für {ohne:.1f} kWh fehlt der Preis".replace(".", ",") if ohne > .1 else "jede Viertelstunde hat einen Preis", ohne <= .1, "einstellung", "Ein Teil des Monats lief ohne Preis. Trage einen festen Preis ein, dann gilt er für diese Zeit.", zu))
        g = lage["tarif"]
        r.append(Glied("Grundpreis", "eingetragen" if g["grund"] is not None else "fehlt, die Summe ist dann kleiner als auf der Rechnung", True if g["grund"] is not None else None))
    return r


@punkt("energie.speicher", "Der Speicher zählt falsch", "Richtung, Werte, Bilanz der letzten Tage")
async def _(k, m):
    r, l = _energie(k)
    if not l:
        return r
    zu = {"titel": "Zum Speicher", "ziel": "energie/platz/speicher"}
    if not l["speicher"]:
        return [*r, Glied("Speicher", "keiner gewählt", False, "einstellung", "Auf dem Platz „Speicher“ ist noch nichts. Ohne ihn zählt sein Strom als Verbrauch.", zu)]
    offen = any(f["platz"] == "speicher" for f in k.energie.fragen())
    s = k.energie.summe(time.time() - 7 * 86400, time.time())
    rein, raus = s["lade_s"] + s["lade_n"], s["akku_s"] + s["akku_n"]
    zahl = lambda v: f"{v:.1f}".replace(".", ",")  # noqa: E731
    r += [Glied("Speicher", "liefert Werte" if l["speicher_da"] else "ohne Wert", l["speicher_da"], "geraet", "Der Speicher meldet gerade keine Leistung.", zu),
          Glied("Richtung", "noch offen" if offen else "bekannt", not offen, "einstellung", "Auf der Seite Energie steht eine Frage: Lädt der Speicher, oder gibt er ab?", {"titel": "Zur Seite Energie", "ziel": "energie"})]
    if max(rein, raus) < 3:
        return [*r, Glied("Bilanz", "noch zu wenig gezählt", None)]
    return [*r, Glied("Bilanz", f"in sieben Tagen {zahl(rein)} kWh geladen, {zahl(raus)} kWh ins Haus gegeben", raus <= rein * 1.1 + 3, "einstellung", "Der Speicher gibt mehr ab, als er lädt. Wahrscheinlich ist die Richtung vertauscht oder ein falscher Sensor gewählt.", zu),
            Glied("Verluste", "üblich" if raus >= rein * .5 else "hoch, oder der Speicher speist ins Netz ein", True if raus >= rein * .5 else None)]


@punkt("energie.alt", "Alte Werte fehlen", "Statistik in Home Assistant, Übernahme")
async def _(k, m):
    zu, u = {"titel": "Zu den alten Werten", "ziel": "energie/alt"}, k.uebernahme
    s, ha = u.stand(), k.verb.ha
    r = [Glied("Home Assistant", "ist verbunden" if ha and ha.leitung else "ist nicht verbunden", bool(ha and ha.leitung), "geraet", "Die alten Werte liegen in Home Assistant. Verbinde es zuerst.", {"titel": "Zu den Verbindungen", "ziel": "verbindungen"})]
    if ha and ha.leitung:
        try:
            n = sum(x["summe"] and x["klasse"] == "energy" for x in (await u._statistiken()).values())
            r.append(Glied("Statistik", anzahl(n, "Sensor mit Stundenwerten", "Sensoren mit Stundenwerten") if n else "keine Stundenwerte in kWh", n > 0, "geraet", "Home Assistant hebt nur Sensoren auf, die als Zähler gekennzeichnet sind.", zu))
        except Stoerung as err:
            r.append(Glied("Statistik", str(err), False, "geraet", "Home Assistant gibt die Statistik nicht heraus. Ist dort der Recorder abgeschaltet?", zu))
    if s["lauf"]["art"] == "fehler":
        r.append(Glied("Letzter Versuch", s["lauf"]["text"], False, "einstellung", s["lauf"]["text"], zu))
    if not s["da"]:
        return [*r, Glied("Übernommen", "noch nichts", False, "einstellung", "Es sind noch keine alten Werte übernommen.", zu)]
    n = k.sp.eine("SELECT COUNT(*) n FROM energie WHERE art&4!=0")["n"] * 900 / max(900, s["da"]["bis"] - s["da"]["von"])
    return [*r, Glied("Übernommen", f"{(s['da']['bis'] - s['da']['von']) // 86400} Tage", True), Glied("Lücken", f"{n * 100:.0f} % der Zeit sind belegt", n > .95, "geraet", "Home Assistant hat für einen Teil der Zeit keine Werte. Dort lief es nicht, oder der Sensor fehlte.", zu)]


@punkt("energie.melden", "Eine Strom-Meldung bleibt aus", "Schalter, Handys, Grenzen")
async def _(k, m):
    r, l = _energie(k)
    if not l:
        return r
    z, e = k.stromwaechter.zeige(), k.meldestelle.empfaenger()
    namen = {"anlage": "Anlage liefert nichts", "quellen": "Quelle schweigt", "uebrig": "Strom übrig", "mehr": "ungewöhnlicher Verbrauch"}
    an = [t for a, t in namen.items() if z[a]]
    r = [r[0], *_an(k), Glied("Schalter", ", ".join(an) if an else "alle aus", bool(an), "einstellung", "Alle Strom-Meldungen sind ausgeschaltet.", ZU_MELDEN),
         Glied("Empfänger", "mindestens ein Handy will sie" if any(x["an"] and x["strom"] for x in e) else "kein Handy will sie", any(x["an"] and x["strom"] for x in e), "einstellung", "Schalte „Strom“ bei einem Handy ein.", ZU_MELDEN)]
    if z["anlage"] and z["dach"]:
        r.append(Glied("Sonnenstand", "Ort ist bekannt" if z["ort"] else "Ort fehlt", z["ort"], "einstellung", "Ohne deinen Ort weiß der Server nicht, wann es hell ist. Richte dafür das Wetter ein.", {"titel": "Wetter einrichten", "ziel": "wetter"}))
    if z["mehr"]:
        r.append(Glied("Vergleich", f"{z['tage']} von {z['braucht']} nötigen Tagen da", True if z["tage"] >= z["braucht"] else None))
    gilt = [x for x in k.stromwaechter.stand.values() if x["text"]]
    return [*r, Glied("Gerade", ("eine Auffälligkeit" if len(gilt) == 1 else f"{len(gilt)} Auffälligkeiten") if gilt else "nichts auffällig, dann bleibt es still", True)]


@punkt("energie.wer", "Ein Verbraucher zählt nicht", "Leistung, Zählerstand, Gerät")
async def _(k, m):
    l, zu = k.verbraucher.zeige(), {"titel": "Zu den Verbrauchern", "ziel": "energie/verbraucher"}
    if not l:
        return [Glied("Verbraucher", "keine eingerichtet", False, "einstellung", "Es ist noch kein Verbraucher ausgewählt.", zu)]
    was = {"weg": "Das Gerät ist abgewählt oder in Home Assistant verschwunden. Nimm es dort wieder dazu, dann zählt es weiter.", "getrennt": "Home Assistant ist nicht verbunden. Kommt es zurück, hilft der Zählerstand des Geräts.", "still": "Das Gerät meldet gerade weder Leistung noch Zählerstand."}
    r = [Glied(f"Verbraucher {n}", (f"{x['watt']} W" if x["watt"] is not None else f"Zählerstand {x['kwh']} kWh") if x["stand"] == "ok" else "ohne Wert", x["stand"] == "ok", "geraet", was.get(x["stand"], ""), zu) for n, x in enumerate(l[:12], 1)]
    t = k.energie.tag()
    summe = sum(x["kwh"] for x in t["wohin"]["liste"])
    zuviel = summe > t["summe"]["last"] * 1.05 + .1
    return [*r, Glied("Summe heute", f"{summe:.1f} von {t['summe']['last']:.1f} kWh im Haus".replace(".", ","), not zuviel, "einstellung", "Die Verbraucher zählen zusammen mehr als das ganze Haus. Vielleicht misst ein Gerät ein anderes mit, oder ein Sensor ist falsch gewählt.", zu)]


# ---------------------------------------------------------------- Markise. Mehrere heißen hier „Markise 1“ und „Markise 2“, nie nach ihrem Namen.
ZU_MARKISE = {"titel": "Zur Markise", "ziel": "markise"}


def _markisen(k) -> list[tuple[str, str]]:
    l = k.markise.besetzt()
    return [(p, "" if len(l) == 1 else f"Markise {n}: ") for n, p in enumerate(l, 1)]


def _keine() -> list[Glied]:
    return [Glied("Einrichtung", "Es ist noch keine Markise ausgewählt", False, "einstellung", "Wähle zuerst den Antrieb deiner Markise aus.", ZU_MARKISE)]


def _fahrprobe(k, p: str, n: str) -> Glied:
    return Glied(n + "Fahrprobe", "bestanden" if k.markise.e(p)["raus"] else "fehlt noch", bool(k.markise.e(p)["raus"]), "einstellung", "Ohne Fahrprobe fährt der Server nichts.", {"titel": "Zur Fahrprobe", "ziel": "markise/probe/" + p})


def _fahrten(k, p: str, tage: int = 7) -> list[dict]:
    return k.sp.alle("SELECT zeit, ziel, wer, grund, stand, art FROM fahrt WHERE platz=? AND zeit>? ORDER BY zeit, id", p, int(time.time()) - tage * 86400)


@punkt("markise.faehrt", "Die Markise fährt nicht", "Verbindung, Fahrprobe, Antrieb, Wetter")
async def _(k, m):
    if not (l := _markisen(k)):
        return _keine()
    r, jetzt = _ha(k), time.time()
    if r[-1].ok is not True:
        return r
    for p, n in l:
        s, e, f = k.markise.stand(p), k.markise.e(p), _fahrten(k, p)
        r += [Glied(n + "Antrieb", "meldet sich" if s["da"] else "ist nicht erreichbar", s["da"], "geraet", "Home Assistant erreicht den Antrieb gerade nicht. Prüfe dort Strom und Funk des Antriebs.", ZU_MARKISE), _fahrprobe(k, p, n)]
        fehlt = sum(x["stand"] == "fehlt" for x in f)
        r.append(Glied(n + "Fahrten", f"{fehlt} von {len(f)} in sieben Tagen kamen nicht an" if fehlt else f"{len(f)} in sieben Tagen, keine blieb aus", not fehlt, "geraet", "Der Antrieb nimmt Befehle an, kommt aber nicht an. Fahre ihn einmal in Home Assistant. Geht es dort auch nicht, liegt es am Antrieb.", ZU_MARKISE))
        if g := k.markise.gruende(p, jetzt):
            r.append(Glied(n + "Ausfahren", f"gerade gesperrt oder nur mit Rückfrage: {g[0]['text']}", None))
        if e["stufe"] == "beschatten":
            h = "Du hast selbst gefahren, bis morgen früh wartet er" if k.markise._hand_bis(p, jetzt) else k.markise.hindernis(p, e, k.markise.umwelt(jetzt), jetzt, False) if s["drin"] else ""
            r.append(Glied(n + "Beschatten", f"gerade nicht: {h}" if h else "nichts spricht dagegen", None if h else True))
        else:
            r.append(Glied(n + "Von selbst ausfahren", "ist nicht eingeschaltet, das macht erst die Stufe „Schützen und beschatten“", None))
        r.append(Glied(n + "Rückmeldung", "Der Antrieb meldet, wo er steht" if s["sicher"] else "Der Antrieb meldet nicht, wo er steht. Der Server zählt deshalb seine Befehle", True if s["sicher"] else None))
    return r


@punkt("markise.oft", "Sie fährt zu oft", "Fahrten, Gründe, andere Regeln")
async def _(k, m):
    if not (l := _markisen(k)):
        return _keine()
    r = []
    for p, n in l:
        f, e = _fahrten(k, p), k.markise.e(p)
        von_ihm = [x for x in f if x["wer"] == "Server"]
        tage: dict = {}
        for x in von_ihm:
            t = dt.datetime.fromtimestamp(x["zeit"], k.e.zone).date()
            tage[t] = tage.get(t, 0) + 1
        warum: dict = {}
        for x in von_ihm:
            warum[x["art"]] = warum.get(x["art"], 0) + 1
        wort = {"boe": "Böen", "wind": "angesagter Wind", "gewitter": "Gewitter", "regen": "Regen", "abend": "Abend", "blind": "fehlende Werte", "schatten": "Schatten", "": "anderes"}
        # Fährt kurz nach dem Server jemand ohne Namen wieder zurück, arbeitet meist eine zweite Regel dagegen
        gegen = sum(b["wer"] == "Hand" and a["wer"] == "Server" and b["zeit"] - a["zeit"] < 900 and (a["ziel"] == 0) != (b["ziel"] == 0) for a, b in zip(f, f[1:]))
        r += [Glied(n + "Fahrten", f"{len(von_ihm)} vom Server in sieben Tagen, höchstens {max(tage.values(), default=0)} an einem Tag", True),
              Glied(n + "Gründe", ", ".join(f"{wort.get(a, a)} {z}-mal" for a, z in sorted(warum.items(), key=lambda x: -x[1])) or "keine", True),
              Glied(n + "Andere Regeln", f"{gegen}-mal fuhr sie kurz danach wieder zurück" if gegen > 1 else "nichts fährt dagegen", gegen < 2, "einstellung", "Etwas anderes fährt deine Markise auch, zum Beispiel eine Automation oder die Integration in Home Assistant. Schalte die Regel dort ab.", ZU_MARKISE)]
        if e["klasse"] in ("?", "0") and warum.get("boe", 0) + warum.get("wind", 0) > 4:
            r.append(Glied(n + "Grenze", f"{e['grenze']} km/h, vorsichtig gewählt", False, "einstellung", "Sie fährt oft wegen Wind ein. Sieh auf dem Typenschild nach der Windklasse. Verträgt sie mehr, kannst du die Grenze höher stellen.", {"titel": "Zu den Grenzen", "ziel": "markise/grenzen/" + p}))
        else:
            r.append(Glied(n + "Grenze", f"{e['grenze']} km/h", True))
    return r


@punkt("markise.draussen", "Sie blieb draußen", "Stufe, Windmesser, Meldungen, Notfall")
async def _(k, m):
    if not (l := _markisen(k)):
        return _keine()
    jetzt = time.time()
    u, r = k.markise.umwelt(jetzt), [Glied("Wächter", "läuft" if "Markise" not in k.dienste_fehler else "ist gestört", "Markise" not in k.dienste_fehler)]
    r += _ha(k)
    for p, n in l:
        e, f = k.markise.e(p), _fahrten(k, p)
        r += [_fahrprobe(k, p, n), Glied(n + "Stufe", {"knoepfe": "Nur Knöpfe", "schuetzen": "Schützen", "beschatten": "Schützen und beschatten"}[e["stufe"]], e["stufe"] != "knoepfe", "einstellung", "Mit „Nur Knöpfe“ fährt der Server nie von selbst ein. Wähle „Schützen“.", ZU_MARKISE)]
        aus = [t for a, t in (("regen", "Regen"), ("gewitter", "Gewitter"), ("abend", "Abend")) if not e[a]]
        t = k.sp.wert("markise.trotz." + p) or {}
        r += [Glied(n + "Regeln", f"ausgeschaltet: {', '.join(aus)}" if aus else "alle an", None if aus else True),
              Glied(n + "Bewusst ausgefahren", "Beim Ausfahren regnete es schon oder es war Abend. Deshalb fährt er aus diesem Grund bis morgen früh nicht ein." if t.get("bis", 0) > jetzt and t.get("arten") else "nein", None if t.get("bis", 0) > jetzt and t.get("arten") else True),
              Glied(n + "Einfahren", "kam zuletzt nicht an" if (z := next((x for x in reversed(f) if x["ziel"] == 0), None)) and z["stand"] == "fehlt" else "kam zuletzt an" if z else "gab es in sieben Tagen nicht", not z or z["stand"] != "fehlt", "geraet", "Der Antrieb ist nach zwei Versuchen nicht eingefahren. Prüfe Strom, Funk und ob etwas klemmt.", ZU_MARKISE)]
    r += [Glied("Vorhersage", "ist da" if u["vorhersage"] else "fehlt gerade", u["vorhersage"], "geraet", "Ohne Vorhersage sieht der Server Wind nicht kommen.", ZU_WETTER),
          Glied("Windmesser", "keiner. Böen direkt am Haus sieht der Server dann nicht" if not u["wind"] or not u["wind"]["eigen"] else "misst" if u["wind"].get("frisch", True) else "hat sich seit Stunden nicht gerührt", None if not u["wind"] or not u["wind"]["eigen"] else u["wind"].get("frisch", True), "geraet", "Dein Windmesser liefert seit Stunden denselben Wert. Prüfe Batterie und Funk.", {"titel": "Zu den Quellen", "ziel": "markise/plaetze"})]
    laut = not k.e["m_leise"] and any(x["an"] and x["markise"] for x in k.meldestelle.empfaenger())
    nf = notfall.stand(k)["art"]
    return [*r, Glied("Meldung aufs Handy", "kommt, wenn sie draußen bleibt" if laut else "kommt nicht", laut, "einstellung", "Der Server ist leise geschaltet, oder kein Handy will Meldungen zur Markise.", ZU_MELDEN),
            Glied("Notfall-Automation", {"laeuft": "wacht in Home Assistant", "fehlt": "ist nicht eingerichtet. Fällt der Server aus, bleibt sie draußen", "aus": "ist in Home Assistant ausgeschaltet", "blind": "erreicht den Server nicht", "alt": "passt nicht mehr zu deinen Markisen", "unbekannt": "gerade nicht zu sehen"}[nf], True if nf == "laeuft" else None if nf in ("fehlt", "unbekannt") else False, "einstellung", "Hole die Datei neu und ersetze sie in Home Assistant." if nf != "aus" else "Schalte die Automation „Markise Notfall“ in Home Assistant wieder ein.", {"titel": "Zum Notfall", "ziel": "markise/notfall"})]


# ---------------------------------------------------------------- Rollläden. Sie heißen hier „Rollladen 1“, nie nach ihrem Raum.
ZU_SCHATTEN = {"titel": "Zur Beschattung", "ziel": "beschattung"}


@punkt("rollo.faehrt", "Ein Rollladen fährt nicht", "Verbindung, Fahrprobe, Antrieb, Tür, Wetter")
async def _(k, m):
    if not (l := k.rollos.alle()):
        return [Glied("Einrichtung", "Es ist noch kein Rollladen ausgewählt", False, "einstellung", "Wähle zuerst deine Rollläden aus.", ZU_SCHATTEN)]
    r, jetzt = _ha(k), time.time()
    if r[-1].ok is not True:
        return r
    u, h = k.markise.umwelt(jetzt), k.rollos.haus()
    for n, x in enumerate(l, 1):
        s, f, t = k.rollos.stand(x), _fahrten(k, f"r{x['id']}"), f"Rollladen {n}: " if len(l) > 1 else ""
        fehlt = sum(y["stand"] == "fehlt" for y in f)
        r += [Glied(t + "Antrieb", "meldet sich" if s["da"] else "ist nicht erreichbar", s["da"], "geraet", "Home Assistant erreicht den Antrieb gerade nicht. Prüfe dort Strom und Funk des Antriebs.", ZU_SCHATTEN),
              Glied(t + "Fahrprobe", "bestanden" if x["auf"] else "fehlt noch", bool(x["auf"]), "einstellung", "Ohne Fahrprobe fährt der Server nichts.", {"titel": "Zur Fahrprobe", "ziel": "beschattung/probe"})]
        if fehlt:
            r.append(Glied(t + "Fahrten", f"{fehlt} von {len(f)} in sieben Tagen kamen nicht an", False, "geraet", "Der Antrieb nimmt Befehle an, kommt aber nicht an. Fahre ihn einmal in Home Assistant. Geht es dort auch nicht, liegt es am Antrieb.", ZU_SCHATTEN))
        if x["kontakt"] and k.rollos.offen(x) is None:
            r.append(Glied(t + "Kontakt", "meldet nichts", False, "geraet", "Der Fensterkontakt liefert keinen Wert. Prüfe Batterie und Funk.", ZU_SCHATTEN))
        elif k.rollos.offen(x):
            r.append(Glied(t + "Kontakt", "Tür oder Fenster ist offen, dann fährt er bei „Alle runter“ nicht mit", None))
        elif x["tuer"] and not x["kontakt"]:
            r.append(Glied(t + "Tür", "hat keinen Kontakt, deshalb fährt sie bei „Alle runter“ nicht mit", None))
    g = k.rollos.frost(u, jetzt) or k.rollos.sturm(u, jetzt, h["ab"])
    return [*r, Glied("Wetter", f"{g}." if g else "nichts spricht dagegen", None if g else True), Glied("Wächter", "läuft" if "Rollläden" not in k.dienste_fehler else "ist gestört", "Rollläden" not in k.dienste_fehler),
            Glied("Schutz bei Sturm", f"ist an, ab {h['ab']} km/h" if h["sturm"] else "ist aus", True if h["sturm"] else None)]


@punkt("rollo.zeit", "Morgens oder abends fährt er nicht", "Zeiten, Ausnahmen, Hand, Tür, andere Regeln")
async def _(k, m):
    if not (l := k.rollos.alle()):
        return [Glied("Einrichtung", "Es ist noch kein Rollladen ausgewählt", False, "einstellung", "Wähle zuerst deine Rollläden aus.", ZU_SCHATTEN)]
    z, jetzt, zu = k.rollos.zeiten.lies(), time.time(), {"titel": "Zu den Zeiten", "ziel": "beschattung/zeiten"}
    r = [Glied("Zeiten", "sind an" if z["an"] else "sind aus", z["an"], "einstellung", "Der Server fährt morgens und abends erst, wenn du es einschaltest.", zu)]
    if not z["an"]:
        return r
    r += _ha(k)
    if k.rollos.zeiten.verreist(k.rollos.zeiten.tag(jetzt)):
        r.append(Glied("Urlaub", f"ist an, deshalb fährt jeder bis zu {k.rollos.zeiten.urlaub()['streu']} Minuten anders als sonst", None))
    if "uhr" not in (z["morgens_art"], z["abends_art"]) or not k.verb.ort:
        r.append(Glied("Ort", "ist bekannt" if k.verb.ort else "fehlt, er nimmt nur die Uhrzeiten", bool(k.verb.ort), "einstellung", "Ohne deinen Ort weiß der Server nicht, wann es hell wird.", {"titel": "Zum Ort", "ziel": "verbindungen/ort"}))
    for n, x in enumerate(l, 1):
        t = f"Rollladen {n}: " if len(l) > 1 else ""
        if not x["auf"]:
            r.append(Glied(t + "Fahrprobe", "fehlt noch", False, "einstellung", "Ohne Fahrprobe fährt der Server nichts.", {"titel": "Zur Fahrprobe", "ziel": "beschattung/probe"}))
            continue
        if x["tuer"] and not x["kontakt"]:
            r.append(Glied(t + "Tür", "hat keinen Kontakt, deshalb schließt er sie abends nicht", False, "einstellung", "Wähle einen Kontakt aus. Ohne ihn könnte er dich aussperren.", {"titel": "Zum Rollladen", "ziel": f"beschattung/r/{x['id']}"}))
        if k.rollos.hand_bis(x["id"], jetzt):
            r.append(Glied(t + "Von Hand", "Jemand hat selbst gefahren. Bis morgen früh lässt der Server ihn in Ruhe", None))
        if g := k.rollos.zeiten.wartet(x["id"], jetzt):
            r.append(Glied(t + "Wartet", g, None))
        nie = [w for a, w in (("morgens", "Montag bis Freitag"), ("morgens_frei", "am Wochenende"), ("abends", "abends")) if x[a] == "nie"]
        if nie:
            r.append(Glied(t + "Ausnahme", f"fährt nie: {', '.join(nie)}", None))
        f = _fahrten(k, f"r{x['id']}")
        gegen = sum(b["wer"] == "Hand" and a["wer"] == "Server" and b["zeit"] - a["zeit"] < 900 and a["ziel"] != b["ziel"] for a, b in zip(f, f[1:]))
        if gegen > 1:
            r.append(Glied(t + "Andere Regeln", f"{gegen}-mal fuhr er kurz danach wieder zurück", False, "einstellung", "Etwas anderes fährt ihn auch, zum Beispiel eine Automation oder die Integration in Home Assistant. Schalte die Regel dort ab.", ZU_SCHATTEN))
    return r


@punkt("rollo.hitze", "Bei Hitze schließt er nicht", "Temperatur, Sonne, Hausseite, Tür, Hand")
async def _(k, m):
    if not (l := k.rollos.alle()):
        return [Glied("Einrichtung", "Es ist noch kein Rollladen ausgewählt", False, "einstellung", "Wähle zuerst deine Rollläden aus.", ZU_SCHATTEN)]
    ro, jetzt, zu = k.rollos, time.time(), {"titel": "Zu Hitze und Wärme", "ziel": "beschattung/hitze"}
    h, haus, u = ro.hitze.lies(), ro.haus(), k.markise.umwelt(jetzt)
    hoch, sturm = ro.hitze.hoechst(u, jetzt), ro.sturm(u, jetzt, haus["ab"])
    r = [Glied("Hitzeschutz", "ist an" if h["an"] else "ist aus", h["an"], "einstellung", "Er schreibt bisher nur auf, was er tun würde. Schalte ihn ein, wenn es passt.", zu), *_ha(k),
         Glied("Ort", "ist bekannt" if k.verb.ort else "fehlt", bool(k.verb.ort), "einstellung", "Ohne deinen Ort weiß der Server nicht, wo die Sonne steht.", {"titel": "Zum Ort", "ziel": "verbindungen/ort"}),
         Glied("Heute", "Die Temperatur fehlt gerade" if hoch is None else f"höchstens {hoch:.0f} °C, er schließt ab {h['ab']} °C", None if hoch is None or hoch < h["ab"] else True)]
    for n, x in enumerate(l, 1):
        t, s = f"Rollladen {n}: " if len(l) > 1 else "", ro.stand(x)
        if not x["auf"]:
            r.append(Glied(t + "Fahrprobe", "fehlt noch", False, "einstellung", "Ohne Fahrprobe fährt der Server nichts.", {"titel": "Zur Fahrprobe", "ziel": "beschattung/probe"}))
        elif g := ro.hitze.immer(x, s):
            r.append(Glied(t + "Einstellung", g, None if not x["hitze"] else False, "einstellung", "So kann er hier keine Hitze draußen halten.", {"titel": "Zum Rollladen", "ziel": f"beschattung/r/{x['id']}"}))
        elif ro.hand_bis(x["id"], jetzt):
            r.append(Glied(t + "Von Hand", "Jemand hat selbst gefahren. Bis morgen früh lässt der Server ihn in Ruhe", None))
        elif hoch is not None and hoch >= h["ab"]:
            g = ro.hitze.hindernis(x, s, u, jetzt, h, haus, sturm, not h["an"])
            r.append(Glied(t + "Gerade", g or "nichts spricht dagegen", None if g else True))
    return r


# ---------------------------------------------------------------- Meldungen. Namen von Handys stehen hier nie.
ZU_MELDEN = {"titel": "Zu den Meldungen", "ziel": "melden"}


def _an(k) -> list[Glied]:
    m = k.meldestelle
    e = [x for x in m.empfaenger() if x["an"]]
    return [Glied("Betrieb", "leise, es geht nichts hinaus" if k.e["m_leise"] else "laut", not k.e["m_leise"], "einstellung", "Der Server ist noch leise. Er schreibt nur auf, was er gemeldet hätte.", ZU_MELDEN),
            Glied("Handys", anzahl(len(e), "Handy bekommt Meldungen", "Handys bekommen Meldungen"), bool(e), "einstellung", "Es ist noch kein Handy ausgewählt.", ZU_MELDEN)]


def _letzte(k, tage: int = 7) -> list[dict]:
    return [{**x, "an": list(json.loads(x["an"]).values())} for x in k.sp.alle("SELECT * FROM meldung WHERE leise=0 AND zeit>? ORDER BY id DESC", int(time.time()) - tage * 86400)]


@punkt("melden.ankommen", "Meldung kommt nicht an", "Handys, Home Assistant, letzte Zustellung")
async def _(k, m):
    r = [*_an(k), *_ha(k)]
    ha, l = k.verb.ha, [x for y in _letzte(k) for x in y["an"]]
    if ha and ha.leitung:
        da = {x["dienst"] for x in await ha.handys()}
        weg = sum(e["dienst"] not in da for e in k.meldestelle.empfaenger())
        r.append(Glied("App", f"{weg} Handys kennt Home Assistant nicht mehr" if weg else "Home Assistant kennt alle Handys", not weg, "geraet", "Öffne die Home-Assistant-App auf dem Handy einmal. Kommt es nicht zurück, wähle es hier neu aus.", ZU_MELDEN))
    fehlt = [x for x in l if x["stand"] == "fehlt"]
    return [*r, Glied("Zustellung", f"{len(fehlt)} von {len(l)} in sieben Tagen gingen nicht hinaus" if fehlt else f"{len(l)} in sieben Tagen an Home Assistant übergeben", not fehlt, "geraet", "Home Assistant hat Meldungen nicht angenommen. Sieh dort im Protokoll nach „mobile_app“.", ZU_MELDEN),
            Glied("Am Handy", "Ob es wirklich klingelt, sieht der Server nicht. Schick dir einen Test und prüfe die Mitteilungen der Home-Assistant-App.", None)]


@punkt("melden.spaet", "Meldung kommt zu spät", "Vorhersage, Abruf, Stufe")
async def _(k, m):
    d = k.verb.laufend.get("dwd")
    if not d:
        return [Glied("Einrichtung", "Der DWD ist nicht verbunden", False, "einstellung", "Auf dem Platz „Vorhersage und Warnungen“ fehlt der DWD.", ZU_WETTER)]
    ab = [e["ab"] for e in k.meldestelle.empfaenger() if e["an"]]
    s = k.meldestelle.still(time.time())
    return [Glied("Abruf", d.a_warn.fehler or f"Warnungen vor {dauer(time.time() - d.a_warn.gut)} geholt", d.a_warn.frisch and not d.a_warn.fehler, "geraet", d.a_warn.fehler),
            Glied("Zurückgehalten", {"ruhe": "Gerade ist Ruhezeit", "stumm": "Heute ist stumm geschaltet"}.get(s, "nein"), not s, "einstellung", "Bis Stufe 2 wartet der Server das Ende ab. Unwetter kommen immer sofort.", ZU_MELDEN),
            Glied("Stufe", f"Meldungen ab Stufe {min(ab)}" if ab else "kein Handy ausgewählt", bool(ab) and min(ab) < 3, "einstellung", "Dein Handy meldet erst Unwetter. Ab Stufe 2 kommt die Meldung früher.", ZU_MELDEN),
            Glied("Vorlauf", "Vorwarnungen kommen bis zu 12 Stunden vorher, sobald Vorhersage oder DWD sie zeigen", True)]


@punkt("melden.doppelt", "Dieselbe Warnung kommt doppelt", "Verlauf, andere Absender")
async def _(k, m):
    l = [x for x in _letzte(k) if x["art"] == "gefahr" and x["vorgang"]]
    zwei = len(l) - len({(x["vorgang"], x["stufe"]) for x in l})
    w = sum(x["art"] == "wieder" for x in _letzte(k))
    return [Glied("Verlauf", f"{zwei} Warnungen kamen zweimal" if zwei else "jede Warnung kam je Stufe einmal", not zwei, "programm"),
            Glied("Erinnert", f"{w}-mal, weil niemand „Verstanden“ getippt hat" if w else "nie", True),
            Glied("Andere Absender", "Läuft Modul 9 in Home Assistant noch, meldet es zusätzlich. Schalte dort die Meldungen aus. Auch die Apps von DWD und NINA melden selbst.", None)]


@punkt("melden.ruhe", "Meldung kam in der Ruhezeit", "Uhrzeit, Stufe, Zeitzone")
async def _(k, m):
    e = k.e
    l = [x for x in _letzte(k) if x["stufe"] < 3 and x["art"] != "probe" and in_ruhe(e["m_ruhe_von"], e["m_ruhe_bis"], dt.datetime.fromtimestamp(x["zeit"], e.zone))]
    return [Glied("Ruhezeit", f"{e['m_ruhe_von']} bis {e['m_ruhe_bis']} Uhr" if e["m_ruhe_an"] else "ist aus", e["m_ruhe_an"], "einstellung", "Die Ruhezeit ist ausgeschaltet.", ZU_MELDEN),
            Glied("Zeitzone", str(e["zeitzone"]), True), Glied("Verlauf", f"{len(l)} Meldungen unter Stufe 3 in dieser Zeit" if l else "in sieben Tagen keine unter Stufe 3", not l, "einstellung", "Diese Meldungen kamen vermutlich, bevor du die Ruhezeit geändert hast.", ZU_MELDEN),
            Glied("Unwetter", "Ab Stufe 3 meldet der Server auch in der Ruhezeit. Das ist Absicht.", True)]


@punkt("melden.erinnerung", "Erinnerung bleibt aus", "Schalter, Grenze, Vorhersage")
async def _(k, m):
    l = k.meldestelle.erinnerungen()
    g = wetter.lage(k)
    an = [x for x in l if x["an"]]
    r = [*_an(k), Glied("Erinnerungen", f"{len(an)} von {len(l)} sind an" if l else "noch keine angelegt", bool(an), "einstellung", "Es ist keine Erinnerung eingeschaltet.", ZU_MELDEN),
         Glied("Empfänger", "mindestens ein Handy will Erinnerungen" if any(e["an"] and e["erinnern"] for e in k.meldestelle.empfaenger()) else "kein Handy will Erinnerungen", any(e["an"] and e["erinnern"] for e in k.meldestelle.empfaenger()), "einstellung", "Schalte Erinnerungen bei einem Handy ein.", ZU_MELDEN),
         Glied("Vorhersage", "ist da" if g["bereit"] and g["stunden"] else "fehlt gerade", bool(g["bereit"] and g["stunden"]), "geraet", "Ohne Vorhersage weiß der Server nicht, wann er erinnern soll.")]
    n = sum(k.meldestelle.faellig(x, g, time.time()) is not None for x in an) if g["bereit"] else 0
    return [*r, Glied("Grenzen", f"{n} davon trifft gerade zu" if n else "Keine Grenze wird in der nächsten Zeit erreicht. Dann bleibt es still.", True)]


@punkt("melden.viele", "Zu viele Meldungen", "Zählung, Stufe, Grenzen")
async def _(k, m):
    l = [x for x in _letzte(k) if x["an"]]
    art = {"gefahr": "Warnungen", "wieder": "Wiederholungen", "nina": "NINA", "regen": "Regen", "ende": "Entwarnungen", "erinnerung": "Erinnerungen", "strom": "Strom", "ausfall": "Ausfälle"}
    z = {a: sum(x["art"] == a for x in l) for a in art}
    return [Glied("Sieben Tage", ", ".join(f"{n} {art[a]}" for a, n in z.items() if n) or "keine Meldung", len(l) <= 21, "einstellung", "Das sind mehr als drei am Tag. Höhere Stufe, höhere Grenzen oder weniger Arten machen es ruhiger.", ZU_MELDEN),
            Glied("Stufe", ", ".join(f"ab {e['ab']}" for e in k.meldestelle.empfaenger() if e["an"]) or "kein Handy ausgewählt", all(e["ab"] > 1 for e in k.meldestelle.empfaenger() if e["an"]), "einstellung", "Ein Handy meldet schon ab Stufe 1. Ab Stufe 2 wird es ruhiger.", ZU_MELDEN)]


@punkt("melden.tablet", "Tablet zeigt keine Warnung", "Tablets, Stufe, Live-Verbindung")
async def _(k, m):
    t = [b["id"] for b in k.benutzer.liste() if b["rolle"] == "tablet"]
    offen = sum(b in t for b in k.hoerer.values())
    s = k.e["m_tablet"]
    return [Glied("Tablet", anzahl(len(t), "Tablet eingerichtet", "Tablets eingerichtet"), bool(t), "einstellung", "Lege unter Benutzer ein Tablet an und gib dort den Code ein.", {"titel": "Zu den Benutzern", "ziel": "benutzer"}),
            Glied("Betrieb", "leise, es erscheint nichts" if k.e["m_leise"] else "laut", not k.e["m_leise"], "einstellung", "Der Server ist noch leise. Auch das Tablet zeigt dann keine Vollbild-Warnung.", ZU_MELDEN),
            Glied("Vollbild", f"ab Stufe {s}" if s else "ist aus", bool(s), "einstellung", "Die Vollbild-Warnung ist ausgeschaltet.", ZU_MELDEN),
            Glied("Live-Verbindung", f"{offen} offen" if offen else "kein Tablet hat die Seite gerade offen", bool(offen), "geraet", "Am Tablet ist die Seite geschlossen oder das WLAN weg. Öffne sie dort und stelle den Bildschirm auf „immer an“.")]


@punkt("melden.verstanden", "„Verstanden“ wirkt nicht", "Knöpfe, Schlüssel, offene Warnungen")
async def _(k, m):
    h = k.verb.ha
    return [*_ha(k), Glied("Knopf in der Meldung", "Home Assistant leitet ihn weiter" if h and h.knoepfe else "fehlt, weil der Zugriffsschlüssel keinem Admin gehört", bool(h and h.knoepfe), "einstellung", "Home Assistant verrät Knöpfe aus Meldungen nur Admins. Tippe auf die Meldung und dann im Wetter auf „Verstanden“, oder verbinde mit dem Schlüssel eines Admins.", {"titel": "Verbindung ansehen", "ziel": "verbindungen/ha"}),
            Glied("Offen", anzahl(sum(x["ok"] < x["stufe"] and bool(x.get("da")) for x in k.meldestelle.vorgaenge), "Warnung wartet auf „Verstanden“", "Warnungen warten auf „Verstanden“"), True),
            Glied("Steigt die Stufe", "meldet sich dieselbe Gefahr noch einmal. Das ist Absicht.", True)]


# ---------------------------------------------------------------- Server und Updates
@punkt("server.erreichbar", "Server ist zeitweise nicht erreichbar", "Starter, Abstürze, Verbindung", "seite")
async def _(k, m):
    return [_platz(k), _laeuft(k), _wege(m)]


@punkt("server.update", "Update schlägt fehl", "Protokoll des Starters")
async def _(k, m):
    e = (k.updates.zustand().get("ergebnis") or {})
    r = [_platz(k), Glied("Schlüssel", "hinterlegt" if lade_schluessel().get(k.e["kanal"]) else "fehlt für diesen Kanal", bool(lade_schluessel().get(k.e["kanal"])), "programm")]
    if not e:
        return [*r, Glied("Letztes Update", "Es gab noch keines.", None)]
    return [*r, Glied("Letztes Update", "hat geklappt" if e.get("ok") else str(e.get("grund", "fehlgeschlagen")), bool(e.get("ok")), "programm",
                      f"Die alte Version läuft weiter, es ist nichts verloren. {e.get('version', '')} wird übersprungen." if e.get("zeilen") else "")]


@punkt("server.suche", "Update wird nicht gefunden", "Kanal, Abruf, Uhrzeit")
async def _(k, m):
    r = [Glied("Einstellung", "sucht von selbst" if k.e["suchen"] else "Suche ist aus", k.e["suchen"], "einstellung", "Die Suche nach Updates ist ausgeschaltet.", {"titel": "Zum Update-Center", "ziel": "updates"})]
    try:
        async with k.http.get(f"{k.updates.basis}/{k.e['kanal']}.json", timeout=aiohttp.ClientTimeout(total=12)) as a:
            da = email.utils.parsedate_to_datetime(a.headers["Date"]).timestamp() if a.headers.get("Date") else time.time()
            r.append(Glied("GitHub", "erreichbar" if a.status == 200 else f"antwortet mit {a.status}", a.status in (200, 404), "geraet", "GitHub antwortet gerade nicht richtig. Versuche es später noch einmal."))
            ab = abs(da - time.time())
            r.append(Glied("Uhrzeit", "stimmt" if ab < 300 else f"weicht um {dauer(ab)} ab", ab < 300, "geraet", "Die Uhr des Servers geht falsch."))
            r.append(Glied("Kanal", f"{k.e['kanal'].title()} hat eine Version" if a.status == 200 else f"In {k.e['kanal'].title()} gibt es noch keine Version", a.status == 200, "einstellung", "Wähle im Update-Center den anderen Kanal.", {"titel": "Zum Update-Center", "ziel": "updates"}))
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        return [*r, Glied("GitHub", "nicht erreichbar", False, "geraet", "Der Server kommt nicht ins Internet. Prüfe Netzwerk und DNS des Containers.")]
    s = await k.updates.pruefen()
    n = s["neu"]
    r.append(Glied("Prüfung", s["fehler"] or "Unterschrift und Paket stimmen", not s["fehler"], "programm"))
    r.append(Glied("Ergebnis", f"{n['version']} liegt bereit" + (", wurde aber übersprungen" if n["uebersprungen"] else "") if n else f"{k.version} ist die neueste Version", True))
    return r


@punkt("server.anmeldung", "Anmeldung oder Tablet-Code geht nicht", "Sperre, Benutzer, Uhrzeit")
async def _(k, m):
    b = k.benutzer.bremse
    zu = [x for x in list(b.fehl) if not b.frei(x)]
    l = k.benutzer.liste()
    return [Glied("Sperre", "nach fünf falschen Versuchen aktiv" if zu else "keine aktiv", not zu, "einstellung", "Nach 15 Minuten geht es von selbst weiter. Ein Admin kann inzwischen ein neues Passwort setzen.", {"titel": "Zu den Benutzern", "ziel": "benutzer"}),
            Glied("Benutzer", f"{len(l)} angelegt, {sum(x['sitzungen'] for x in l)} Geräte angemeldet", bool(l)),
            Glied("Datenbank", "ist lesbar", k.sp.pruefe())]


@punkt("server.einstellungen", "Einstellungen sind weg", "Verlauf, Sicherungen")
async def _(k, m):
    e = k.updates.zustand().get("ergebnis") or {}
    zurueck = e.get("sicherung") or (e.get("zurueck") and e.get("version"))
    neu = bool(zurueck) and time.time() - e.get("zeit", 0) < 14 * 86400
    s = sicherungen(k.daten / "sicherungen")
    n = k.sp.eine("SELECT COUNT(*) n FROM protokoll WHERE art='einstellung' AND zeit>?", int(time.time()) - 7 * 86400)["n"]
    return [Glied("Datenbank", "ist in Ordnung" if await asyncio.to_thread(pruefe_datei, k.sp.pfad) else "ist beschädigt", await asyncio.to_thread(pruefe_datei, k.sp.pfad), "geraet", "Spiele die letzte Sicherung ein.", {"titel": "Zu den Sicherungen", "ziel": "sicherungen"}),
            Glied("Zurückgegangen", "Ein älterer Stand wurde eingespielt" if neu else "nein", not neu, "einstellung", "Beim Zurückgehen oder Einspielen kommt auch der ältere Stand der Einstellungen zurück.", {"titel": "Zum Protokoll", "ziel": "protokoll"}),
            Glied("Änderungen", f"{n} in den letzten sieben Tagen", True),
            Glied("Sicherungen", f"{len(s)} vorhanden" if s else "noch keine", bool(s) or time.time() - k.seit < 86400, "programm")]


@punkt("server.speicher", "Speicher ist voll", "Platte, Datenbank, Sicherungen")
async def _(k, m):
    groesse = k.sp.pfad.stat().st_size / 1e6
    s = sum(x["groesse"] for x in sicherungen(k.daten / "sicherungen")) / 1e6
    return [_platz(k), Glied("Datenbank", f"{groesse:.1f} MB".replace(".", ","), groesse < 500, "programm"), Glied("Sicherungen", f"{s:.1f} MB".replace(".", ","), s < 5000, "programm")]


@punkt("server.neustart", "Nach dem Neustart fehlt etwas", "Startprotokoll, Datenbank")
async def _(k, m):
    ok = await asyncio.to_thread(pruefe_datei, k.sp.pfad)
    return [Glied("Datenbank", "ist in Ordnung" if ok else "ist beschädigt", ok, "geraet", "Spiele die letzte Sicherung ein.", {"titel": "Zu den Sicherungen", "ziel": "sicherungen"}),
            Glied("Benutzer", "sind da", bool(k.benutzer.liste())), _laeuft(k), Glied("Dienste", ", ".join(k.dienste_fehler) or "alle gestartet", not k.dienste_fehler)]


# ---------------------------------------------------------------- Lauf und Bericht
ERGEBNIS = {"einstellung": "Es liegt an einer Einstellung", "geraet": "Es liegt am Gerät oder am Netz", "programm": "Verdacht auf Programmfehler", "nichts": "Nichts gefunden"}


def katalog() -> list[dict]:
    return [{"id": g, "titel": t, "punkte": [{k: v for k, v in p.items() if k != "f"} for p in PUNKTE.values() if p["gruppe"] == g]} for g, t in GRUPPEN.items()]


async def pruefe(k, i: str, mess: dict) -> dict:
    p = PUNKTE[i]
    try:
        kette = await asyncio.wait_for(p["f"](k, mess), 45)
    except Exception as err:  # noqa: BLE001 – ein Fehler in der Prüfung ist selbst ein Fund
        kette = [Glied("Prüfung", f"abgebrochen ({type(err).__name__})", False)]
    fund = next((g for g in kette if g.ok is False), None)
    art = fund.schuld if fund else "nichts"
    return {"punkt": i, "titel": p["titel"], "ergebnis": art, "ueberschrift": ERGEBNIS[art],
            "text": (fund.loesung or f"{fund.name}: {fund.text}.") if fund else "Alle Prüfungen sind in Ordnung. Tritt es wieder auf, sende bitte ein Ticket.",
            "aktion": fund.aktion if fund else None, "kette": [{"name": g.name, "text": g.text, "ok": g.ok} for g in kette]}


async def pruefe_alles(k, mess: dict) -> dict:
    funde = [r for i in PUNKTE if PUNKTE[i]["messung"] in ("", "seite") and i != "anzeige.lesbar" and (r := await pruefe(k, i, mess))["ergebnis"] != "nichts" and not (i.startswith(("markise.", "rollo.")) and r["ergebnis"] == "einstellung")]      # keine Markise oder „Nur Knöpfe“ ist eine Wahl, kein Fehler
    art = next((a for a in ("programm", "geraet", "einstellung") if any(f["ergebnis"] == a for f in funde)), "nichts")
    return {"punkt": "alles", "titel": "Alles geprüft", "ergebnis": art, "ueberschrift": f"{len(funde)} Auffälligkeiten" if len(funde) > 1 else funde[0]["ueberschrift"] if funde else ERGEBNIS["nichts"],
            "text": funde[0]["text"] if len(funde) == 1 else "" if funde else "Alles, was sich ohne deine Hilfe prüfen lässt, ist in Ordnung.",
            "aktion": funde[0]["aktion"] if len(funde) == 1 else None,
            "kette": [{"name": f["titel"], "text": next(g for g in f["kette"] if g["ok"] is False)["text"], "ok": False} for f in funde]}


IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b|\b(?:[0-9a-f]{0,4}:){3,7}[0-9a-f]{0,4}\b", re.I)
MAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _privates(k) -> list[tuple[str, str]]:
    """Ort, Adresse von Home Assistant, Geräte und Räume. Längere Namen zuerst, damit kein Rest stehen bleibt."""
    o, ha = k.verb.ort or {}, k.verb.ha
    r = [(o.get(n, ""), "<Ort>") for n in ("name", "kreis", "plz")] + [(s["name"], "<Station>") for d in [k.verb.laufend.get("dwd")] if d for s in (d.mess_ort, d.vorher_ort) if s]
    if ha:
        r.append((urlsplit(ha.url).hostname or "", "<Adresse>"))
    if fr := k.verb.laufend.get("fronius"):
        r += [(urlsplit(fr.url).hostname or "", "<Adresse>"), (fr.geraet, "<Gerät>")]
    for g in k.verb.gewaehlt():
        r += [(g["name"], "<Gerät>"), (g["raum"], "<Raum>")]
    r += [(e["name"], "<Handy>") for e in k.meldestelle.empfaenger()]
    return sorted({x for x in r if len(x[0]) > 2}, key=lambda x: (-len(x[0]), x[1] != "<Ort>", x))


def verdecke(k, x):
    """Benutzernamen, Adressen und Pfade aus allem entfernen, was den Server verlassen könnte."""
    namen = [(re.compile(r"(?<!\w)" + re.escape(b["name"]) + r"(?!\w)", re.I), f"Benutzer {chr(65 + n % 26)}") for n, b in enumerate(k.benutzer.liste())]
    namen += [(re.compile(r"(?<!\w)" + re.escape(w) + r"(?!\w)", re.I), ers) for w, ers in _privates(k)]
    def f(v):
        if isinstance(v, str):
            for r, ers in namen:
                v = r.sub(ers, v)
            return MAIL.sub("<E-Mail>", IP.sub("<Adresse>", v)).replace(str(k.daten), "<daten>")
        if isinstance(v, dict):
            return {a: f(b) for a, b in v.items()}
        if isinstance(v, list):
            return [f(a) for a in v]
        return v
    return f(x)


ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
MESS_FELDER = {"ping", "laden", "bilder", "breite", "hoehe", "schrift", "glas", "design", "live", "version", "uhr", "fehler", "abgeschnitten", "tipp", "geraet", "seite"}


def sauber(m: object) -> dict:
    """Vom Browser kommen nur bekannte Felder in begrenzter Länge weiter."""
    def kurz(v, tief=0):
        if isinstance(v, str):
            return v[:300]
        if isinstance(v, (bool, int, float)) or v is None:
            return v
        if isinstance(v, list) and tief < 2:
            return [kurz(x, tief + 1) for x in v[:20]]
        if isinstance(v, dict) and tief < 2:
            return {str(a)[:30]: kurz(b, tief + 1) for a, b in list(v.items())[:12]}
        return None
    return {k: kurz(v) for k, v in m.items() if k in MESS_FELDER} if isinstance(m, dict) else {}


def bericht(k, r: dict, mess: dict) -> dict:
    nummer = "FC-" + "".join(secrets.choice(ALPHABET) for _ in range(4))
    while k.sp.eine("SELECT 1 x FROM bericht WHERE nummer=?", nummer):
        nummer = "FC-" + "".join(secrets.choice(ALPHABET) for _ in range(4))
    namen = {g["name"] for g in k.verb.gewaehlt()}                       # die Markise nennt ihren Namen, wenn es keinen Grund gibt
    prot = [{"zeit": p["zeit"], "art": p["art"], "text": p["text"], "weil": "" if p["art"] in ("verbindung", "geraet", "meldung", "rollo") or any(p["weil"].startswith(n) for n in namen) else p["weil"]} for p in k.p.lies(0, 25) if p["art"] != "anmeldung" and not p["text"].startswith("Urlaub")]      # wann niemand zu Hause ist, geht keinen etwas an
    b = {"form": FORM, "nummer": nummer, "zeit": int(time.time()), "version": k.version, "laeuft": k.laeuft_auf, "punkt": r["punkt"], "titel": r["titel"], "ergebnis": r["ergebnis"],
         "kette": [g for g in r["kette"] if g["name"] != "Urlaub"], "gemessen": mess, "einstellungen": {x: v for x, v in k.e.alle().items() if x != "zeitzone"},
         "verbindungen": [{"art": v["art"], "stand": v["stand"]["art"], "text": v["stand"]["text"]} for v in k.verb.uebersicht()["verbindungen"]], "geraete": [{"art": g["art"], "stand": g["stand"]} for g in k.verb.uebersicht()["geraete"]][:60],
         "update": {x: (k.updates.zustand().get("ergebnis") or {}).get(x) for x in ("ok", "version", "grund", "zeilen")}, "protokoll": prot}
    b = verdecke(k, b)
    while len(json.dumps(b, ensure_ascii=False)) > MAX_ZEICHEN and b["protokoll"]:      # ganze Zeilen weglassen, nie mitten im Text abschneiden
        b["protokoll"].pop()
        b["gekuerzt"] = True
    k.sp.tu("INSERT INTO bericht(nummer, zeit, punkt, ergebnis, inhalt) VALUES(?,?,?,?,?)", nummer, b["zeit"], r["punkt"], r["ergebnis"], json.dumps(b, ensure_ascii=False))
    k.sp.tu("DELETE FROM bericht WHERE zeit<? OR nummer NOT IN (SELECT nummer FROM bericht ORDER BY zeit DESC, rowid DESC LIMIT 50)", int(time.time()) - 30 * 86400)
    return b
