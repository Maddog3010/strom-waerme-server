"""Markise: fahren, prüfen und schützen.

Nur diese Datei darf etwas bewegen, und nur den Antrieb, der auf einem Platz des Moduls sitzt. Im Zweifel fährt sie ein:
Einmal zu viel kostet Schatten, einmal zu wenig die Markise. Von selbst fährt sie nur aus, wenn ein Admin das nach dem Probelauf freigibt.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import math
import time

from ..verbindungen import arten, radar
from ..verbindungen.dienst import Stoerung
from . import gefahren as gf
from . import wetter
from .energie import sonnenhoehe, sonnenstand

LOG = logging.getLogger("stromwaerme.markise")
PLAETZE = ("antrieb", "antrieb2", "antrieb3")
ERBT = {"vorhersage": "vorhersage", "wind": "station", "regen": "regen"}      # ist der Platz frei, gilt der aus dem Modul Wetter
KLASSEN = {"0": 20, "1": 28, "2": 38, "3": 49, "?": 28}                      # Windwiderstandsklasse nach DIN EN 13561, höchste Geschwindigkeit in km/h
VORGABE = {"klasse": "?", "grenze": 28, "stufe": "knoepfe", "regen": True, "gewitter": True, "abend": True, "raus": "", "um": False, "e": "",
           "richtung": -1, "hoehe": 5, "warm": 18, "weit": 100}
HALT, STELLUNG = 8, 4                                                         # Fähigkeiten eines Antriebs in Home Assistant
VORLAUF, OHNE_WINDMESSER, GEWITTER = 1800, 3600, 3600
PRUEFEN, SPAETESTENS, OHNE_MELDUNG = 120, 240, 60                             # Sekunden, bis eine Fahrt angekommen sein muss
BLIND = 1800                                                                  # so lange darf jeder Messwert fehlen
NOCHMAL = 600
FROST = 3
PROBE_DAUER = 2.5
# Beschatten
SEITE = 80                                                                    # so weit seitlich darf die Sonne stehen, in Grad
PROBELAUF, MIT_SONNE = 14, 3                                                  # Tage, bis er selbst ausfahren darf, und wie viele davon Schatten gebraucht hätten
RUHIG = .75                                                                   # Ausfahren nur mit Abstand zur Grenze
KLAR, TRUEB, NACH_WIND, FAHRTEN, LOHNT = 600, 1800, 1800, 6, 2700
STARK, SCHWACH, FREI, DICHT = .55, .35, 50, 80                                # Anteil eines wolkenlosen Himmels, ohne Sensor zählen die Wolken in %
WIND_FRISCH = 10800
ANGEKOMMEN = "NOT (stand='fehlt' OR (ziel=0 AND stand IN ('gestoppt','abgebrochen')))"      # unterwegs angehalten heißt: noch draußen


class Markise:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.auftrag: dict[str, dict] = {}
        self.fertig: dict[str, float] = {}
        self.sperre: dict[str, float] = {}
        self.gesehen: dict[str, float] = {}         # letzter Zeitpunkt mit irgendeinem verlässlichen Wetterwert
        self.klar: dict[tuple, float] = {}          # seit wann die Sonne da ist
        self.trueb: dict[tuple, float] = {}         # seit wann sie weg ist
        self._bogen: dict[tuple, list] = {}

    # ---- Einstellungen je Antrieb
    def _geraet(self, p: str) -> dict | None:
        i = (self.k.module.belegt("markise").get(p) or {}).get("geraet")
        return self.k.verb.geraet(i) if i else None

    def besetzt(self) -> list[str]:
        b = self.k.module.belegt("markise")
        return [p for p in PLAETZE if (b.get(p) or {}).get("geraet")]

    def e(self, p: str) -> dict:
        """Einstellungen gelten nur für den Antrieb, mit dem sie gemacht wurden."""
        g = self._geraet(p)
        w = self.sp.wert("markise." + p) or {}
        return {**VORGABE, **w} if g and w.get("e") == g["zuordnung"].get("behang") else {**VORGABE, "e": g["zuordnung"].get("behang", "") if g else ""}

    def _merke(self, p: str, **neu) -> None:
        self.sp.setze("markise." + p, {**self.e(p), **neu})

    def setze(self, p: str, d: dict, wer: str) -> None:
        self._muss(p)
        e, neu = self.e(p), {}
        if "klasse" in d:
            if d["klasse"] not in KLASSEN:
                raise Stoerung("Diese Windklasse gibt es nicht.")
            neu |= {"klasse": d["klasse"], "grenze": KLASSEN[d["klasse"]]}
        if "grenze" in d:
            if not isinstance(d["grenze"], int) or isinstance(d["grenze"], bool) or not 15 <= d["grenze"] <= 60:
                raise Stoerung("Die Grenze muss zwischen 15 und 60 km/h liegen.")
            neu |= {"klasse": "eigen", "grenze": d["grenze"]}
        for n in ("regen", "gewitter", "abend"):
            if n in d:
                if not isinstance(d[n], bool):
                    raise Stoerung("Diese Einstellung geht nicht.")
                neu[n] = d[n]
        if "stufe" in d:
            if d["stufe"] not in ("knoepfe", "schuetzen", "beschatten"):
                raise Stoerung("Diese Stufe gibt es nicht.")
            if d["stufe"] != "knoepfe" and not e["raus"]:
                raise Stoerung("Mach zuerst die Fahrprobe. Sonst weiß der Server nicht, wo „ein“ ist.")
            if d["stufe"] == "beschatten" and e["stufe"] != "beschatten":
                if e["richtung"] < 0:
                    raise Stoerung("Sag dem Server zuerst, wohin deine Terrasse zeigt.")
                if not self._quelle("wind").get("geraet"):
                    raise Stoerung("Von selbst ausfahren braucht einen eigenen Windmesser.")
                if not self.probelauf(p, time.time())["fertig"]:
                    raise Stoerung("Der Probelauf ist noch nicht zu Ende.")
                if d.get("allein") is not True:
                    raise Stoerung("Schalte zuerst die Regel ab, die deine Markise bisher ausfährt.")
                self.sp.setze("markise.hand." + p, None)
            neu["stufe"] = d["stufe"]
        for n, werte in (("richtung", range(0, 360, 45)), ("hoehe", (5, 15, 25, 35)), ("warm", (5, 10, 15, 18, 20, 22, 25)), ("weit", range(30, 101, 10))):
            if n in d:
                if type(d[n]) is not int or d[n] not in werte:
                    raise Stoerung("Diese Einstellung geht nicht.")
                neu[n] = d[n]
        if "probelauf" in d:
            if d["probelauf"] is not True or not e["raus"] or (neu.get("richtung", e["richtung"]) < 0):
                raise Stoerung("Sag dem Server zuerst, wohin deine Terrasse zeigt.")
            self.sp.tu("DELETE FROM probelauf WHERE platz=?", p)
            self.sp.setze("markise.lauf." + p, {"seit": int(time.time()), "e": e["e"], "raus": False})
            self.k.p.schreib(wer, "markise", "Probelauf gestartet", self._geraet(p)["name"])
        if d.get("weiter") is True:
            self.sp.setze("markise.hand." + p, None)
        self._merke(p, **neu)
        name = self._geraet(p)["name"]
        if "grenze" in neu and neu["grenze"] != e["grenze"]:
            self.k.p.schreib(wer, "markise", f"Windgrenze jetzt {neu['grenze']} km/h", name)
            for x in self.k.meldestelle.erinnerungen():               # eine Erinnerung ab 40 km/h käme sonst zu spät
                if x["art"] == "sturm" and "markise" in x["text"].lower() and x["grenze"] > neu["grenze"]:
                    self.k.meldestelle.erinnerung(x["id"], {"grenze": neu["grenze"]})
                    self.k.p.schreib("Server", "markise", "Erinnerung an die Windgrenze angepasst", x["text"])
        if "stufe" in neu and neu["stufe"] != e["stufe"]:
            self.k.p.schreib(wer, "markise", {"schuetzen": "Der Server schützt die Markise", "beschatten": "Der Server beschattet und schützt"}.get(neu["stufe"], "Der Server fährt nichts mehr von selbst"), name)
        self.k.melde("markise")

    def _muss(self, p: str) -> None:
        if p not in self.besetzt():
            raise Stoerung("Auf diesem Platz ist keine Markise.")

    # ---- Der Antrieb
    def _antrieb(self, p: str) -> dict | None:
        g, ha = self._geraet(p), self.k.verb.ha
        if not g or not ha or not (e := g["zuordnung"].get("behang")):
            return None
        return next((x for x in ha.entitaeten(g["fremd"]) if x["e"] == e and x["bereich"] == "cover" and not arten.ist_tor(x)), None)

    def fahrbar(self, eid: str) -> bool:
        """Die einzige Erlaubnis zum Fahren. Alles, was nicht auf einem Platz sitzt, bleibt gesperrt."""
        return any((a := self._antrieb(p)) and a["id"] == eid for p in self.besetzt())

    def stand(self, p: str) -> dict:
        """Wo ist sie? pos: 0 heißt ganz drin, 100 ganz draußen. drin ist None, wenn es niemand weiß."""
        a, e, ha = self._antrieb(p), self.e(p), self.k.verb.ha
        alt = self.sp.wert("markise.stand." + p) or {}
        r = {"drin": alt.get("drin"), "pos": alt.get("pos"), "faehrt": "", "sicher": False, "da": False, "halt": False, "stellung": False}
        if not a or not ha.leitung or a["id"] not in ha.live or str(a["zustand"]).lower() in arten.LEER:
            return r
        x, z, kann = a["attr"], a["zustand"], a["attr"].get("supported_features") or 0
        auf = e["raus"] != "close"
        r |= {"da": True, "halt": bool(kann & HALT), "stellung": bool(kann & STELLUNG), "sicher": not x.get("assumed_state")}
        if z in ("opening", "closing"):
            r["faehrt"] = "raus" if (z == "opening") == auf else "rein"
        w = x.get("current_position")
        if isinstance(w, (int, float)) and not isinstance(w, bool):
            r["pos"] = round(100 - w if e["um"] else w)
            r["drin"] = r["pos"] <= 2
        elif r["sicher"] and z in ("open", "closed"):
            r["drin"], r["pos"] = (z == "closed") == auf, None
        elif not r["sicher"]:                                          # der Antrieb rät nur, dann zählt der letzte Befehl
            f = self.sp.eine("SELECT ziel FROM fahrt WHERE platz=? AND " + ANGEKOMMEN + " ORDER BY id DESC LIMIT 1", p)
            r["drin"], r["pos"] = (f["ziel"] == 0 if f else None), None
        return r

    async def _befehl(self, p: str, was: str, stellung: int | None = None) -> None:
        a, ha = self._antrieb(p), self.k.verb.ha
        if not a or not ha or not ha.leitung:
            raise Stoerung("Home Assistant ist gerade nicht verbunden. Fahre die Markise bitte von Hand.")
        await ha.fahre(a["id"], was, stellung)

    # ---- Fahrprobe
    async def probe(self, p: str, was: str, wer: str) -> dict:
        self._muss(p)
        if was not in ("open", "close"):
            raise Stoerung("Diese Probe gibt es nicht.")
        if p in self.auftrag:
            raise Stoerung("Sie fährt gerade. Warte einen Moment.")
        if g := next((x for x in self.gruende(p, time.time()) if x["hart"]), None):
            raise Stoerung(f"Gerade nicht: {g['text']}. Mach die Probe bei ruhigem Wetter.")
        s = self.stand(p)
        if not s["da"]:
            raise Stoerung("Der Antrieb antwortet gerade nicht.")
        roh = lambda: (self._antrieb(p) or {"attr": {}})["attr"].get("current_position")  # noqa: E731
        vor = roh()
        self.fertig[p] = time.time() + 30                              # die Probe zählt nicht als Fahrt von Hand
        await self._befehl(p, was)
        if s["halt"]:
            await asyncio.sleep(PROBE_DAUER)
            await self._befehl(p, "stop")
            await asyncio.sleep(1)
        nach = roh()
        self.fertig[p] = time.time()
        self.sp.setze("markise.probe." + p, {"was": was, "plus": None if vor is None or nach is None or vor == nach else nach > vor})
        self.k.p.schreib(wer, "markise", "Fahrprobe", self._geraet(p)["name"])
        return {"angehalten": s["halt"]}

    def probe_antwort(self, p: str, sah: str, wer: str) -> dict:
        """Was du gesehen hast, entscheidet. Die Prozentzahl hilft nur, ihre Richtung zu erkennen."""
        self._muss(p)
        x = self.sp.wert("markise.probe." + p)
        if not x or sah not in ("raus", "rein", "nichts"):
            raise Stoerung("Starte die Fahrprobe noch einmal.")
        if sah == "nichts":
            return {"fertig": False, "naechste": "close" if x["was"] == "open" else ""}
        raus = x["was"] if sah == "raus" else ("close" if x["was"] == "open" else "open")
        um = raus == "close" if x["plus"] is None else x["plus"] == (sah == "rein")
        self._merke(p, raus=raus, um=um)
        self.sp.setze("markise.probe." + p, None)
        self.sp.setze("markise.stand." + p, None)
        self.k.p.schreib(wer, "markise", "Fahrprobe bestanden", self._geraet(p)["name"] + (", Richtung umgedreht" if raus == "close" else ""))
        self.k.melde("markise")
        return {"fertig": True, "naechste": ""}

    # ---- Fahren
    async def fahre(self, p: str, ziel: int, wer: str, grund: str = "", hart: bool = False, trotz: bool = False, art: str = "") -> None:
        """ziel: 0 ist ganz ein, 100 ganz aus."""
        self._muss(p)
        jetzt, e, s = time.time(), self.e(p), self.stand(p)
        if not e["raus"]:
            raise Stoerung("Mach zuerst die Fahrprobe. Sonst weiß der Server nicht, wo „ein“ ist.")
        if not 0 <= ziel <= 100:
            raise Stoerung("Diese Stellung gibt es nicht.")
        if 0 < ziel < 100 and not s["stellung"]:
            raise Stoerung("Dein Antrieb kennt keine Zwischenstellungen.")
        weiter = ziel > (s["pos"] if s["pos"] is not None else 0 if s["drin"] else 100) or (ziel == 100 and not s["drin"] is False)
        if weiter:
            g = self.gruende(p, jetzt)
            if h := next((x for x in g if x["hart"] and (x["art"] == "boe" or e["stufe"] != "knoepfe" or not trotz)), None):
                raise Stoerung(f"Gerade nicht: {h['text']}.")
            if (g or self.frost()) and not trotz:
                raise Stoerung(f"{g[0]['text'] if g else self.frost()}.")
            self._trotz(p, [x["art"] for x in g if not x["hart"]], int(self._morgen(jetzt)))
        if not art:
            self._von_hand(p, jetzt)
        self._beende(p, "abgebrochen")
        i = self.sp.tu("INSERT INTO fahrt(zeit, platz, ziel, wer, grund, stand, art) VALUES(?,?,?,?,?,'laeuft',?)", int(jetzt), p, ziel, wer, grund, art).lastrowid
        self.auftrag[p] = {"ziel": ziel, "zeit": jetzt, "versuch": 1, "hart": hart, "grund": grund, "fahrt": i, "wer": wer, "von": s["pos"]}
        self.k.p.schreib(wer, "markise", {0: "Markise fährt ein", 100: "Markise fährt aus"}.get(ziel, f"Markise fährt auf {ziel} %"), grund or self._geraet(p)["name"])
        self.k.melde("markise")
        try:
            await self._schick(p, ziel)
        except Stoerung as err:
            if not getattr(err, "offen", False):
                self._beende(p, "fehlt", str(err))
                raise

    async def _schick(self, p: str, ziel: int) -> None:
        e = self.e(p)
        if ziel in (0, 100):
            await self._befehl(p, e["raus"] if ziel else ("close" if e["raus"] == "open" else "open"))
        else:
            await self._befehl(p, "stellung", 100 - ziel if e["um"] else ziel)

    async def halt(self, p: str, wer: str) -> None:
        self._muss(p)
        if not self.stand(p)["halt"]:
            raise Stoerung("Dein Antrieb lässt sich nicht anhalten.")
        await self._befehl(p, "stop")
        self._von_hand(p, time.time())
        self._beende(p, "gestoppt")
        self.k.p.schreib(wer, "markise", "Markise angehalten", self._geraet(p)["name"])
        self.k.melde("markise")

    def _beende(self, p: str, stand: str, text: str = "") -> None:
        if a := self.auftrag.pop(p, None):
            self.sp.tu("UPDATE fahrt SET stand=?, text=? WHERE id=?", stand, text, a["fahrt"])
            self.fertig[p] = time.time()
            self.k.melde("markise")

    def _von_hand(self, p: str, jetzt: float) -> None:
        """Wer selbst fährt, hat bis zum nächsten Morgen um fünf das Sagen über den Schatten."""
        self.sp.setze("markise.hand." + p, int(self._morgen(jetzt)))

    def _morgen(self, jetzt: float) -> float:
        m = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).replace(hour=5, minute=0, second=0, microsecond=0)
        return (m if m.timestamp() > jetzt else m + dt.timedelta(days=1)).timestamp()

    def _trotz(self, p: str, was: list[str], bis: int) -> None:
        self.sp.setze("markise.trotz." + p, {"arten": was, "bis": bis} if was else None)

    # ---- Wetter
    def _quelle(self, n: str) -> dict:
        """Der eigene Platz geht vor, sonst gilt der aus dem Modul Wetter."""
        return self.k.module.belegt("markise").get(n) or self.k.module.belegt("wetter").get(ERBT[n]) or {}

    def umwelt(self, jetzt: float) -> dict:
        dwd = self.k.verb.laufend.get("dwd") if self._quelle("vorhersage").get("dienst") == "dwd" else None
        s = dwd.stunde(jetzt) if dwd else None
        wind = nass = rate = sonne = None
        for n in ("wind", "regen"):
            if i := self._quelle(n).get("geraet"):
                g = self.k.verb.geraet(i)
                w = self.k.verb.werte(g)
                if n == "wind":
                    ent = [x for x in self.k.verb.ha.entitaeten(g["fremd"]) if x["id"] in self.k.verb.ha.live] if self.k.verb.ha and self.k.verb.ha.leitung else []
                    sonne = arten.sonnenstaerke(ent)
                    frisch = jetzt - max((x["zeit"] for x in ent), default=0) < WIND_FRISCH      # eine tote Station meldet ewig denselben Wert
                    for x in (w.get("boeen"), w.get("wind")):
                        if x and isinstance(x["wert"], (int, float)) and not (dwd and wetter.unglaubwuerdig("boeen", x["wert"], dwd, s)):
                            wind = {"wert": round(x["wert"]), "von": g["name"], "eigen": True, "frisch": frisch}
                            break
                if (x := w.get("nass")) and isinstance(x["wert"], bool):
                    nass = x["wert"]
                if (x := w.get("regenrate")) and isinstance(x["wert"], (int, float)):
                    rate = x["wert"]
        if not wind and dwd and (m := dwd.messung) and jetzt - m["zeit"] < 5400 and (v := m.get("boeen") if m.get("boeen") is not None else m.get("wind")) is not None:
            wind = {"wert": round(v), "von": dwd.mess_ort["name"], "eigen": False}
        ra = radar.regen(dwd.radar["bilder"], jetzt) if dwd and dwd.radar and jetzt - dwd.radar["stand"] < 2700 else None
        return {"wind": wind, "nass": bool(nass) or bool(rate), "melder": nass is not None or rate is not None, "radar": ra, "stunden": [x for x in dwd.stunden if x["zeit"] > jetzt] if dwd else [],
                "warnungen": [w for w in dwd.warnungen if not w["bis"] or w["bis"] > jetzt] if dwd else [], "temp": s.get("temp") if s else None, "wolken": s.get("wolken") if s else None, "sonne": sonne, "vorhersage": bool(dwd and dwd.stunden and dwd.a_vor.frisch)}

    def frost(self) -> str:
        t = self.umwelt(time.time())["temp"]
        return f"Es sind nur {arten.schreib(t, '°C')}, das Tuch kann vereist sein" if t is not None and t <= FROST else ""

    def _uhr(self, t: float, jetzt: float) -> str:
        return wetter._uhr(self.k, t, jetzt)

    def _kommt(self, e: dict, u: dict, jetzt: float) -> list[dict]:
        """Wann es zu windig wird oder ein Gewitter kommt: Beginn, und wann sie dafür einfährt."""
        r, vor = [], VORLAUF if u["wind"] and u["wind"]["eigen"] else OHNE_WINDMESSER
        if l := [x for x in u["stunden"] if (x["boeen"] or 0) >= e["grenze"]]:
            ab, spitze = l[0]["zeit"] - 3600, max(x["boeen"] for x in l if x["zeit"] - l[0]["zeit"] < 12 * 3600)
            r.append({"art": "wind", "ab": ab, "los": ab - vor, "was": f"Böen bis {spitze:.0f} km/h", "hart": True})
        g = [x["zeit"] - 3600 for x in u["stunden"] if gf.stufe("gewitter", x, None)] if e["gewitter"] else []
        for w in u["warnungen"]:
            a = gf.amtliche_art(w["titel"])
            if a == "gewitter" and e["gewitter"]:
                g.append(w["ab"])
            elif a == "sturm":
                r.append({"art": "wind", "ab": w["ab"], "los": w["ab"] - vor, "was": "Sturm laut Warnung des DWD", "hart": True})
        if g:
            r.append({"art": "gewitter", "ab": min(g), "los": min(g) - GEWITTER, "was": "Gewitter", "hart": True})
        return sorted(r, key=lambda x: x["los"])

    def gruende(self, p: str, jetzt: float, u: dict | None = None) -> list[dict]:
        """Was gerade dafür spricht, dass sie drin ist. Das Dringendste zuerst."""
        e, u, r = self.e(p), u or self.umwelt(jetzt), []
        w = u["wind"]
        if w and w["wert"] >= e["grenze"]:
            r.append({"art": "boe", "hart": True, "text": f"Böe {w['wert']} km/h{'' if w['eigen'] else ' an der Station ' + w['von']}, Grenze {e['grenze']}"})
        for x in self._kommt(e, u, jetzt):
            if x["los"] <= jetzt and x["art"] not in {y["art"] for y in r}:
                r.append({"art": x["art"], "hart": True, "text": f"{x['was']} ab {self._uhr(x['ab'], jetzt)}" if x["ab"] > jetzt else f"{x['was']} erwartet" if x["was"].startswith("Böen") else x["was"]})
        ra = u["radar"]
        if e["regen"] and (u["nass"] or (ra and (ra["art"] == "jetzt" or (ra["art"] == "kommt" and ra["ab"] - jetzt <= 600)))):
            r.append({"art": "regen", "hart": False, "text": "Es regnet" if u["nass"] or ra["art"] == "jetzt" else "Gleich regnet es"})
        if u["vorhersage"] or (w and w["eigen"]):
            self.gesehen[p] = jetzt
        elif jetzt - self.gesehen.setdefault(p, max(jetzt - BLIND + 600, self.k.seit)) >= BLIND:
            r.append({"art": "blind", "hart": False, "text": "Seit einer halben Stunde fehlen alle Wetterwerte"})
        if e["abend"] and (o := self.k.verb.ort) and sonnenhoehe(o["lat"], o["lon"], jetzt) < -.8:
            r.append({"art": "abend", "hart": False, "text": "Die Sonne ist untergegangen"})
        return r

    def _untergang(self, jetzt: float) -> float | None:
        if not (o := self.k.verb.ort):
            return None
        war = sonnenhoehe(o["lat"], o["lon"], jetzt) >= -.8
        for i in range(1, 289):
            ist = sonnenhoehe(o["lat"], o["lon"], jetzt + i * 300) >= -.8
            if war and not ist:
                return jetzt + i * 300
            war = ist
        return None

    def naechste(self, p: str, jetzt: float, u: dict) -> dict | None:
        """Der nächste Anlass zum Einfahren in den kommenden 24 Stunden."""
        e, l = self.e(p), [x for x in self._kommt(self.e(p), u, jetzt) if jetzt < x["los"] < jetzt + 86400]
        if e["regen"] and (ra := u["radar"]) and ra["art"] == "kommt" and ra["ab"] - 600 > jetzt:
            l.append({"art": "regen", "ab": ra["ab"], "los": ra["ab"] - 600, "was": "Regen", "hart": False})
        if e["abend"] and (t := self._untergang(jetzt)):
            l.append({"art": "abend", "ab": t, "los": t, "was": "Sonnenuntergang", "hart": False})
        x = min(l, key=lambda x: x["los"], default=None)
        return {**x, "ab": int(x["ab"]), "los": int(x["los"])} if x else None

    # ---- Der Takt: alle fünf Sekunden
    def schritt(self, jetzt: float | None = None) -> None:
        jetzt = jetzt or time.time()
        l = self.besetzt()
        u = self.umwelt(jetzt) if l else {}
        for p in l:
            e = self.e(p)
            if not e["raus"]:
                continue
            s = self.stand(p)
            self._pruefe(p, s, jetzt)
            self._hand(p, s, u, jetzt)
            if e["stufe"] != "knoepfe":
                self._schuetze(p, s, u, jetzt)
            if e["richtung"] >= 0:
                self._beschatte(p, s, e, u, jetzt)

    def _angekommen(self, s: dict, a: dict) -> bool:
        if not s["da"] or not s["sicher"] or s["faehrt"]:
            return False
        if a["ziel"] == 0:
            return s["drin"] is True
        return (s["pos"] >= 95 if a["ziel"] == 100 else abs(s["pos"] - a["ziel"]) <= 6) if s["pos"] is not None else s["drin"] is False

    def _pruefe(self, p: str, s: dict, jetzt: float) -> None:
        a = self.auftrag.get(p)
        if not a or jetzt - a["zeit"] < 3:
            return
        alt = jetzt - a["zeit"]
        if self._angekommen(s, a):
            return self._beende(p, "ok")
        if s["da"] and not s["sicher"]:
            if alt < OHNE_MELDUNG:
                return None
            if a["ziel"] == 0 and a["versuch"] == 1:                   # dieser Antrieb meldet nichts zurück, also doppelt senden
                return self._noch_einmal(p, a, jetzt)
            return self._beende(p, "offen")
        if alt < PRUEFEN or (s["faehrt"] and alt < SPAETESTENS):
            return None
        if a["versuch"] == 1 and s["da"]:
            return self._noch_einmal(p, a, jetzt)
        self._beende(p, "fehlt", "Der Antrieb antwortet nicht." if not s["da"] else "")
        self.sperre[p] = jetzt + NOCHMAL
        name = self._geraet(p)["name"]
        self.k.p.schreib("Server", "markise", "Die Markise ist nicht angekommen", name)
        if a["ziel"] == 0 and a["wer"] == "Server" and not (a["hart"] is False and self.k.meldestelle.still(jetzt)) and jetzt - (self.sp.wert("markise.gewarnt." + p) or 0) > 3600:
            self.sp.setze("markise.gewarnt." + p, int(jetzt))
            self.k.meldestelle._sende("markise", 2, "Die Markise ist noch draußen", f"{a['grund']}. Sie ist nicht eingefahren, bitte sieh nach.", "zwei Versuche ohne Erfolg", jetzt)
        return None

    def _noch_einmal(self, p: str, a: dict, jetzt: float) -> None:
        a.update(versuch=2, zeit=jetzt)

        async def los() -> None:
            try:
                await self._schick(p, a["ziel"])
            except Stoerung as err:
                LOG.warning("Markise, zweiter Versuch: %s", err)
        self.k.starte(los())

    def _hand(self, p: str, s: dict, u: dict, jetzt: float) -> None:
        """Hat jemand am Schalter gefahren? Dann steht es im Verlauf, und wer sie bewusst im Regen ausfährt, behält recht."""
        if not s["da"] or s["faehrt"] or not s["sicher"] or p in self.auftrag:
            return
        neu, alt = {"drin": s["drin"], "pos": s["pos"]}, self.sp.wert("markise.stand." + p)
        if alt == neu:
            return
        bewegt = alt and (alt["drin"] != s["drin"] or abs((alt["pos"] or 0) - (s["pos"] or 0)) > 5)
        if alt and not bewegt:
            return
        self.sp.setze("markise.stand." + p, neu)
        if bewegt and jetzt - self.fertig.get(p, 0) > 20:
            weiter = (s["pos"] or 0) > (alt["pos"] or 0) if s["pos"] is not None and alt["pos"] is not None else not s["drin"]
            ziel = 0 if s["drin"] else s["pos"] if s["pos"] is not None else 100
            self.sp.tu("INSERT INTO fahrt(zeit, platz, ziel, wer, grund, stand) VALUES(?,?,?,'Hand','','ok')", int(jetzt), p, ziel)
            self._von_hand(p, jetzt)
            if weiter:
                self._trotz(p, [x["art"] for x in self.gruende(p, jetzt, u) if not x["hart"]], int(self._morgen(jetzt)))
        self.k.melde("markise")

    def _schuetze(self, p: str, s: dict, u: dict, jetzt: float) -> None:
        t = self.sp.wert("markise.trotz." + p) or {}
        egal = t.get("arten", []) if t.get("bis", 0) > jetzt else []
        g = next((x for x in self.gruende(p, jetzt, u) if x["hart"] or x["art"] not in egal), None)
        merk = self.sp.wert("markise.anlass." + p) or ""
        if not g:
            if merk:
                self.sp.setze("markise.anlass." + p, "")
            return
        a = self.auftrag.get(p)
        if s["drin"] is True or not s["da"] or (a and a["ziel"] == 0) or jetzt < self.sperre.get(p, 0):
            return
        if s["drin"] is None and merk == g["art"]:
            return                                                    # niemand weiß, wo sie steht: je Anlass genügt ein Befehl
        self.sp.setze("markise.anlass." + p, g["art"])

        async def los() -> None:
            try:
                await self.fahre(p, 0, "Server", g["text"], hart=g["hart"], art=g["art"])
            except Stoerung as err:
                self.sperre[p] = time.time() + 60
                LOG.warning("Markise: %s", err)
                return
            if g["hart"] and not self.k.meldestelle.still(jetzt):
                self.k.meldestelle._sende("markise", 1, "Die Markise fährt ein", g["text"] + ".", g["text"], jetzt)
        self.sperre[p] = jetzt + 10                                    # bis der Befehl draußen ist
        self.k.starte(los())

    # ---- Beschatten
    def terrasse(self, e: dict, von: float, bis: float) -> list[list[int]]:
        """Wann die Sonne auf die Terrasse scheint, wenn keine Wolke im Weg ist."""
        if not (o := self.k.verb.ort) or e["richtung"] < 0:
            return []
        n = (o["lat"], o["lon"], e["richtung"], e["hoehe"], int(von), int(bis))
        if n not in self._bogen:
            r = []
            for t in range(int(von), int(bis), 300):
                if self._trifft(o, e, t):
                    if r and r[-1][1] == t:
                        r[-1][1] = t + 300
                    else:
                        r.append([t, t + 300])
            if len(self._bogen) > 60:
                self._bogen.clear()
            self._bogen[n] = r
        return self._bogen[n]

    def _trifft(self, o: dict, e: dict, t: float) -> bool:
        hoch, az = sonnenstand(o["lat"], o["lon"], t)
        return hoch >= e["hoehe"] and abs((az - e["richtung"] + 180) % 360 - 180) <= SEITE

    def _heute(self, jetzt: float) -> tuple[float, float]:
        von = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).replace(hour=0, minute=0, second=0, microsecond=0)
        return von.timestamp(), (von + dt.timedelta(days=1)).timestamp()

    def _sonne_bis(self, e: dict, jetzt: float) -> int:
        """Bis wann die Sonne noch auf der Terrasse ist. 0 heißt: gerade gar nicht."""
        return next((b for a, b in self.terrasse(e, *self._heute(jetzt)) if a <= jetzt < b), 0)

    def _hell(self, u: dict, jetzt: float, war: bool) -> bool | None:
        """Scheint sie? Zwischen den beiden Schwellen bleibt es, wie es war. None: Niemand weiß es."""
        if u.get("sonne") is not None and (o := self.k.verb.ort) and (hoch := sonnenhoehe(o["lat"], o["lon"], jetzt)) > 4:
            return u["sonne"] >= (SCHWACH if war else STARK) * 990 * math.sin(math.radians(hoch)) ** 1.15      # bei tiefer Sonne kommt auch ohne Wolken wenig an
        return None if u.get("wolken") is None else u["wolken"] <= (DICHT if war else FREI)

    def hindernis(self, p: str, e: dict, u: dict, jetzt: float, probe: bool) -> str:
        """Warum er gerade nicht ausfährt. Leer heißt: Es passt alles."""
        w = u["wind"]
        if not w or not w["eigen"]:
            return "Der eigene Windmesser liefert keinen Wert"
        if not w.get("frisch", True):
            return "Der Windmesser hat sich seit Stunden nicht gerührt"
        if not u["vorhersage"]:
            return "Die Vorhersage fehlt gerade"
        if not (bis := self._sonne_bis(e, jetzt)):
            return "Auf der Terrasse ist gerade keine Sonne"
        if bis - jetzt < LOHNT:
            return "Die Sonne ist gleich weg von der Terrasse"
        if not (h := self._hell(u, jetzt, False)):
            return "Es ist unbekannt, ob die Sonne scheint" if h is None else "Zu viele Wolken" if u.get("sonne") is None else "Die Sonne ist zu schwach"
        if u["temp"] is None or u["temp"] < e["warm"]:
            return f"Es ist kühler als {e['warm']} °C" if u["temp"] is not None else "Die Temperatur fehlt gerade"
        if g := self.gruende(p, jetzt, u):
            return g[0]["text"]
        ruhig = e["grenze"] * RUHIG
        if w["wert"] > ruhig:
            return f"Böe {w['wert']} km/h, er fährt nur bis {ruhig:.0f} km/h aus"
        if (b := max((x["boeen"] or 0 for x in u["stunden"] if x["zeit"] - 3600 < jetzt + 3600), default=0)) > ruhig:
            return f"Gleich kommen Böen bis {b:.0f} km/h"
        ra = u["radar"]
        if any((x["regen"] or 0) >= .1 for x in u["stunden"] if x["zeit"] - 3600 < jetzt + 3600) or (ra and ra["art"] == "kommt"):
            return "Regen ist in Sicht"
        if (x := next(iter(self._kommt(e, u, jetzt)), None)) and x["los"] < jetzt + LOHNT:
            return f"{x['was']} ab {self._uhr(x['ab'], jetzt)}"
        tab, extra = ("probelauf", "") if probe else ("fahrt", " AND wer='Server'")
        if z := self.sp.eine(f"SELECT zeit FROM {tab} WHERE platz=? AND zeit>? AND ziel=0 AND art IN ('boe','wind','gewitter'){extra} ORDER BY id DESC LIMIT 1", p, int(jetzt) - NACH_WIND):
            return f"Nach dem Wind wartet er noch bis {self._uhr(z['zeit'] + NACH_WIND, jetzt)}"
        if self.sp.eine(f"SELECT COUNT(*) n FROM {tab} WHERE platz=? AND zeit>=? AND art='schatten'{extra}", p, int(self._heute(jetzt)[0]))["n"] >= FAHRTEN:
            return f"Er ist heute schon {FAHRTEN}-mal gefahren"
        return ""

    def _wunsch(self, p: str, e: dict, u: dict, jetzt: float, draussen: bool, probe: bool) -> tuple[int | None, str]:
        """Was er für den Schatten tun will: ausfahren, einfahren oder nichts, und warum."""
        n = (p, probe)
        if not draussen:
            self.trueb.pop(n, None)
            if h := self.hindernis(p, e, u, jetzt, probe):
                self.klar.pop(n, None)
                return None, h
            if jetzt - self.klar.setdefault(n, jetzt) < KLAR:
                return None, "Die Sonne ist da. Er wartet zehn Minuten, ob es so bleibt"
            return e["weit"], f"Sonne auf der Terrasse, Böen {u['wind']['wert']} km/h"
        self.klar.pop(n, None)
        if not self._sonne_bis(e, jetzt):
            return 0, "Die Sonne ist weg von der Terrasse"
        if self._hell(u, jetzt, True) is False:
            if jetzt - self.trueb.setdefault(n, jetzt) >= TRUEB:
                return 0, "Seit einer halben Stunde scheint die Sonne nicht mehr"
        else:
            self.trueb.pop(n, None)
        return None, ""

    def _hand_bis(self, p: str, jetzt: float) -> int:
        b = self.sp.wert("markise.hand." + p) or 0
        return b if b > jetzt else 0

    def _beschatte(self, p: str, s: dict, e: dict, u: dict, jetzt: float) -> None:
        if e["stufe"] != "beschatten":
            return self._laufe(p, e, u, jetzt)
        if not s["da"] or s["faehrt"] or s["drin"] is None or p in self.auftrag or self._hand_bis(p, jetzt) or jetzt < self.sperre.get(p, 0):
            self.klar.pop((p, False), None)
            return None
        ziel, warum = self._wunsch(p, e, u, jetzt, not s["drin"], False)
        if ziel is None:
            return None
        self.sperre[p] = jetzt + 10

        async def los() -> None:
            try:
                await self.fahre(p, ziel if s["stellung"] or not ziel else 100, "Server", warum, art="schatten")
            except Stoerung as err:
                self.sperre[p] = time.time() + NOCHMAL
                LOG.warning("Markise: %s", err)
        self.k.starte(los())
        return None

    def _laufe(self, p: str, e: dict, u: dict, jetzt: float) -> None:
        """Der Probelauf: dieselben Regeln, nur schreibt er auf, statt zu fahren."""
        l = self.sp.wert("markise.lauf." + p)
        if not l or l["e"] != e["e"]:
            return
        ziel, warum, art = None, "", "schatten"
        if l["raus"] and (g := next(iter(self.gruende(p, jetzt, u)), None)):
            ziel, warum, art = 0, g["text"], g["art"]
        else:
            ziel, warum = self._wunsch(p, e, u, jetzt, l["raus"], True)
        if ziel is None:
            return
        self.sp.tu("INSERT INTO probelauf(zeit, platz, ziel, grund, art) VALUES(?,?,?,?,?)", int(jetzt), p, ziel, warum, art)
        self.sp.setze("markise.lauf." + p, {**l, "raus": bool(ziel)})
        self.k.melde("markise")

    def probelauf(self, p: str, jetzt: float) -> dict:
        """Wie weit er ist, und je Tag: was der Server getan hätte und was du getan hast."""
        l, e = self.sp.wert("markise.lauf." + p), self.e(p)
        if not l or l["e"] != e["e"]:
            return {"an": False, "fertig": False, "tage": 0, "von": PROBELAUF, "sonne": 0, "braucht": MIT_SONNE, "liste": []}
        tag = lambda t: dt.datetime.fromtimestamp(t, self.k.e.zone).date()  # noqa: E731
        er: dict = {}
        for x in self.sp.alle("SELECT zeit, ziel, grund FROM probelauf WHERE platz=? AND zeit>=? ORDER BY id", p, l["seit"]):
            a = er.setdefault(tag(x["zeit"]), [])
            if x["ziel"]:
                a.append([x["zeit"], 0, ""])
            elif a and not a[-1][1]:
                a[-1][1:] = [x["zeit"], x["grund"]]
        tage = (tag(jetzt) - tag(l["seit"])).days
        liste = []
        for d in sorted((d for d, a in er.items() if a), reverse=True)[:7]:
            von = dt.datetime.combine(d, dt.time(), self.k.e.zone).timestamp()
            liste.append({"tag": d.isoformat(), "er": er[d], "du": self._draussen(p, von, min(jetzt, von + 86400))})
        sonne = sum(1 for a in er.values() if a)
        return {"an": True, "fertig": tage >= PROBELAUF and sonne >= MIT_SONNE, "tage": min(tage, PROBELAUF), "von": PROBELAUF, "sonne": min(sonne, MIT_SONNE), "braucht": MIT_SONNE, "liste": liste}

    # ---- Für die Seite
    def _verlauf(self, p: str, jetzt: float) -> list[dict]:
        return self.sp.alle("SELECT zeit, ziel, wer, grund, stand, text, art FROM fahrt WHERE platz=? AND zeit>? ORDER BY id DESC LIMIT 12", p, int(jetzt) - 30 * 86400)

    def _draussen(self, p: str, von: float, jetzt: float) -> list[list[int]]:
        """Wann sie heute draußen war, für das Bild vom Tag."""
        vor = self.sp.eine("SELECT ziel FROM fahrt WHERE platz=? AND zeit<=? AND " + ANGEKOMMEN + " ORDER BY zeit DESC, id DESC LIMIT 1", p, int(von))
        r, ab = [], von if vor and vor["ziel"] else None
        for f in self.sp.alle("SELECT zeit, ziel FROM fahrt WHERE platz=? AND zeit>? AND zeit<=? AND " + ANGEKOMMEN + " ORDER BY zeit, id", p, int(von), int(jetzt)):
            if f["ziel"] and ab is None:
                ab = f["zeit"]
            elif not f["ziel"] and ab is not None:
                r.append([int(ab), f["zeit"]])
                ab = None
        return r + ([[int(ab), int(jetzt)]] if ab is not None else [])

    def _worte(self, p: str, s: dict, e: dict, g: list[dict], n: dict | None, jetzt: float) -> tuple[str, str]:
        schuetzt, h = e["stufe"] != "knoepfe", next((x for x in g if x["hart"]), None)
        if not s["da"]:
            return "Keine Verbindung zum Antrieb", (f"{h['text']}. Fahre sie bitte von Hand ein." if h and s["drin"] is not True else "Der Server sieht gerade nicht, wo sie steht.")
        if p in self.auftrag or s["faehrt"]:
            ein = s["faehrt"] == "rein" if s["faehrt"] else self.auftrag[p]["ziel"] == 0
            return ("Sie fährt ein" if ein else "Sie fährt aus"), (self.auftrag.get(p) or {}).get("grund", "") + ("." if (self.auftrag.get(p) or {}).get("grund") else "")
        if s["drin"]:
            if h:
                return "Sie bleibt besser drin", h["text"] + "."
            if e["stufe"] == "beschatten":
                if self._hand_bis(p, jetzt):
                    return "Sie ist drin", "Du hast selbst gefahren. Bis morgen früh lässt der Server sie in Ruhe."
                return "Sie ist drin", (self.hindernis(p, e, self.umwelt(jetzt), jetzt, False) or "Die Sonne ist da. Er wartet zehn Minuten, ob es so bleibt") + "."
            if f := self.frost():
                return "Sie ist drin", f + "."
            if g:
                return "Sie ist drin", g[0]["text"] + "."
            if n and n["hart"]:
                return "Sie ist drin", f"Ausfahren geht. Ab {self._uhr(n['ab'], jetzt)} kommen {n['was']}." if n["art"] == "wind" and n["was"].startswith("Böen") else f"Ausfahren geht. Ab {self._uhr(n['ab'], jetzt)}: {n['was']}."
            return "Sie ist drin", "Gerade spricht nichts gegen das Ausfahren."
        if h and not schuetzt:
            return "Fahre sie bitte ein", h["text"] + "."
        if not n:
            return "Sie ist draußen", "Gerade steht nichts an."
        wann = self._uhr(n["los"], jetzt) if schuetzt else self._uhr(n["ab"], jetzt)
        warum = {"abend": "Dann geht die Sonne unter", "regen": "Dann kommt Regen", "sonne": "Dann ist die Sonne weg von der Terrasse"}.get(n["art"]) or f"Ab {self._uhr(n['ab'], jetzt)}: {n['was']}"
        return (f"Draußen bis {wann}", f"{warum}. Der Server fährt sie dann ein.") if schuetzt else ("Sie ist draußen", f"Ab {self._uhr(n['ab'], jetzt)}: {n['was']}. Fahre sie bitte vorher ein.")

    def lage(self) -> dict:
        jetzt = time.time()
        u = self.umwelt(jetzt)
        von = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).replace(hour=0, minute=0, second=0, microsecond=0)
        bis = von + dt.timedelta(days=1)
        l = []
        for p in self.besetzt():
            e, s, g, n = self.e(p), self.stand(p), self.gruende(p, jetzt, u), self.naechste(p, jetzt, u)
            if e["stufe"] == "beschatten" and s["drin"] is False and not self._hand_bis(p, jetzt) and (b := self._sonne_bis(e, jetzt)) and (not n or b < n["los"]):
                n = {"art": "sonne", "ab": b, "los": b, "was": "Sonne ist weg", "hart": False}
            titel, satz = self._worte(p, s, e, g, n, jetzt) if e["raus"] else ("Fast fertig", "Es fehlt nur noch die Fahrprobe.")
            a = self.auftrag.get(p)
            faehrt = s["faehrt"] or (("rein" if a["ziel"] == 0 else "raus") if a else "")
            l.append({"platz": p, "name": self._geraet(p)["name"], "stand": {**s, "faehrt": faehrt}, "stufe": e["stufe"], "probe": bool(e["raus"]), "klasse": e["klasse"], "grenze": e["grenze"], "regeln": {x: e[x] for x in ("regen", "gewitter", "abend")}, "richtung": e["richtung"], "hoehe": e["hoehe"], "warm": e["warm"], "weit": e["weit"],
                      "sonne": self.terrasse(e, von.timestamp(), bis.timestamp()), "hand": self._hand_bis(p, jetzt), "probelauf": self.probelauf(p, jetzt), "warum": self.hindernis(p, e, u, jetzt, e["stufe"] != "beschatten") if e["richtung"] >= 0 else "",
                      "gruende": g, "frost": self.frost() if not s["drin"] is False else "", "naechste": n, "titel": titel, "satz": satz, "verlauf": self._verlauf(p, jetzt), "draussen": self._draussen(p, von.timestamp(), jetzt),
                      "not": bool(e["raus"]) and s["drin"] is not True and any(x["hart"] for x in g) and (not s["da"] or e["stufe"] == "knoepfe" or (self.sp.wert("markise.gewarnt." + p) or 0) > jetzt - 3600)})
        ra = u["radar"]
        regen = "nass" if u["nass"] else "trocken" if not ra or ra["art"] == "trocken" else "Regen" if ra["art"] == "jetzt" else f"ab {self._uhr(ra['ab'], jetzt)}"
        return {"liste": l, "stumm": bool(self.k.e["m_leise"]) or not any(x["an"] and x["markise"] for x in self.k.meldestelle.empfaenger()), "klassen": KLASSEN, "wind": u["wind"], "regen": {"text": regen, "von": "Regenmelder" if u["nass"] or (u["melder"] and not ra) else "Radar" if ra else ""}, "temp": u["temp"], "wolken": u.get("wolken"), "staerke": u.get("sonne"), "eigener_wind": bool(self._quelle("wind").get("geraet")), "von": int(von.timestamp()), "bis": int(bis.timestamp()),
                "stunden": [{"zeit": x["zeit"], "boeen": x["boeen"] or 0, "regen": x["regen"] or 0, "wolken": x.get("wolken")} for x in u["stunden"] if x["zeit"] <= bis.timestamp()], "untergang": int(t) if (t := self._untergang(jetzt)) else 0}

