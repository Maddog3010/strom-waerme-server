"""Markise: fahren, prüfen und schützen.

Nur diese Datei darf etwas bewegen, und nur den Antrieb, der auf einem Platz des Moduls sitzt. Im Zweifel fährt sie ein:
Einmal zu viel kostet Schatten, einmal zu wenig die Markise. Ausfahren tut in dieser Version nur ein Mensch.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import time

from ..verbindungen import arten, radar
from ..verbindungen.dienst import Stoerung
from . import gefahren as gf
from . import wetter
from .stromwaechter import sonnenhoehe

LOG = logging.getLogger("stromwaerme.markise")
PLAETZE = ("antrieb", "antrieb2", "antrieb3")
ERBT = {"vorhersage": "vorhersage", "wind": "station", "regen": "regen"}      # ist der Platz frei, gilt der aus dem Modul Wetter
KLASSEN = {"0": 20, "1": 28, "2": 38, "3": 49, "?": 28}                      # Windwiderstandsklasse nach DIN EN 13561, höchste Geschwindigkeit in km/h
VORGABE = {"klasse": "?", "grenze": 28, "stufe": "knoepfe", "regen": True, "gewitter": True, "abend": True, "raus": "", "um": False, "e": ""}
HALT, STELLUNG = 8, 4                                                         # Fähigkeiten eines Antriebs in Home Assistant
VORLAUF, OHNE_WINDMESSER, GEWITTER = 1800, 3600, 3600
PRUEFEN, SPAETESTENS, OHNE_MELDUNG = 120, 240, 60                             # Sekunden, bis eine Fahrt angekommen sein muss
BLIND = 1800                                                                  # so lange darf jeder Messwert fehlen
NOCHMAL = 600
FROST = 3
PROBE_DAUER = 2.5
ANGEKOMMEN = "NOT (stand='fehlt' OR (ziel=0 AND stand IN ('gestoppt','abgebrochen')))"      # unterwegs angehalten heißt: noch draußen


class Markise:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.auftrag: dict[str, dict] = {}
        self.fertig: dict[str, float] = {}
        self.sperre: dict[str, float] = {}
        self.gesehen: dict[str, float] = {}         # letzter Zeitpunkt mit irgendeinem verlässlichen Wetterwert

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
            if d["stufe"] not in ("knoepfe", "schuetzen"):
                raise Stoerung("Diese Stufe gibt es noch nicht.")
            if d["stufe"] == "schuetzen" and not e["raus"]:
                raise Stoerung("Mach zuerst die Fahrprobe. Sonst weiß der Server nicht, wo „ein“ ist.")
            neu["stufe"] = d["stufe"]
        self._merke(p, **neu)
        name = self._geraet(p)["name"]
        if "grenze" in neu and neu["grenze"] != e["grenze"]:
            self.k.p.schreib(wer, "markise", f"Windgrenze jetzt {neu['grenze']} km/h", name)
            for x in self.k.meldestelle.erinnerungen():               # eine Erinnerung ab 40 km/h käme sonst zu spät
                if x["art"] == "sturm" and "markise" in x["text"].lower() and x["grenze"] > neu["grenze"]:
                    self.k.meldestelle.erinnerung(x["id"], {"grenze": neu["grenze"]})
                    self.k.p.schreib("Server", "markise", "Erinnerung an die Windgrenze angepasst", x["text"])
        if "stufe" in neu and neu["stufe"] != e["stufe"]:
            self.k.p.schreib(wer, "markise", "Der Server schützt die Markise" if neu["stufe"] == "schuetzen" else "Der Server fährt nichts mehr von selbst", name)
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
    async def fahre(self, p: str, ziel: int, wer: str, grund: str = "", hart: bool = False, trotz: bool = False, versuch: int = 1) -> None:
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
            if h := next((x for x in g if x["hart"] and (x["art"] == "boe" or e["stufe"] == "schuetzen" or not trotz)), None):
                raise Stoerung(f"Gerade nicht: {h['text']}.")
            if (g or self.frost()) and not trotz:
                raise Stoerung(f"{g[0]['text'] if g else self.frost()}.")
            morgen = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).replace(hour=5, minute=0, second=0, microsecond=0)
            if morgen.timestamp() <= jetzt:
                morgen += dt.timedelta(days=1)
            self._trotz(p, [x["art"] for x in g if not x["hart"]], int(morgen.timestamp()))
        self._beende(p, "abgebrochen")
        i = self.sp.tu("INSERT INTO fahrt(zeit, platz, ziel, wer, grund, stand) VALUES(?,?,?,?,?,'laeuft')", int(jetzt), p, ziel, wer, grund).lastrowid
        self.auftrag[p] = {"ziel": ziel, "zeit": jetzt, "versuch": versuch, "hart": hart, "grund": grund, "fahrt": i, "wer": wer, "von": s["pos"]}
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
        self._beende(p, "gestoppt")
        self.k.p.schreib(wer, "markise", "Markise angehalten", self._geraet(p)["name"])
        self.k.melde("markise")

    def _beende(self, p: str, stand: str, text: str = "") -> None:
        if a := self.auftrag.pop(p, None):
            self.sp.tu("UPDATE fahrt SET stand=?, text=? WHERE id=?", stand, text, a["fahrt"])
            self.fertig[p] = time.time()
            self.k.melde("markise")

    def _trotz(self, p: str, was: list[str], bis: int) -> None:
        self.sp.setze("markise.trotz." + p, {"arten": was, "bis": bis} if was else None)

    # ---- Wetter
    def _quelle(self, n: str) -> dict:
        """Der eigene Platz geht vor, sonst gilt der aus dem Modul Wetter."""
        return self.k.module.belegt("markise").get(n) or self.k.module.belegt("wetter").get(ERBT[n]) or {}

    def umwelt(self, jetzt: float) -> dict:
        dwd = self.k.verb.laufend.get("dwd") if self._quelle("vorhersage").get("dienst") == "dwd" else None
        s = dwd.stunde(jetzt) if dwd else None
        wind = nass = rate = None
        for n in ("wind", "regen"):
            if i := self._quelle(n).get("geraet"):
                g = self.k.verb.geraet(i)
                w = self.k.verb.werte(g)
                if n == "wind":
                    for x in (w.get("boeen"), w.get("wind")):
                        if x and isinstance(x["wert"], (int, float)) and not (dwd and wetter.unglaubwuerdig("boeen", x["wert"], dwd, s)):
                            wind = {"wert": round(x["wert"]), "von": g["name"], "eigen": True}
                            break
                if (x := w.get("nass")) and isinstance(x["wert"], bool):
                    nass = x["wert"]
                if (x := w.get("regenrate")) and isinstance(x["wert"], (int, float)):
                    rate = x["wert"]
        if not wind and dwd and (m := dwd.messung) and jetzt - m["zeit"] < 5400 and (v := m.get("boeen") if m.get("boeen") is not None else m.get("wind")) is not None:
            wind = {"wert": round(v), "von": dwd.mess_ort["name"], "eigen": False}
        ra = radar.regen(dwd.radar["bilder"], jetzt) if dwd and dwd.radar and jetzt - dwd.radar["stand"] < 2700 else None
        return {"wind": wind, "nass": bool(nass) or bool(rate), "melder": nass is not None or rate is not None, "radar": ra, "stunden": [x for x in dwd.stunden if x["zeit"] > jetzt] if dwd else [],
                "warnungen": [w for w in dwd.warnungen if not w["bis"] or w["bis"] > jetzt] if dwd else [], "temp": s.get("temp") if s else None, "vorhersage": bool(dwd and dwd.stunden and dwd.a_vor.frisch)}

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
            if e["stufe"] == "schuetzen":
                self._schuetze(p, s, u, jetzt)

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
            if weiter:
                morgen = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).replace(hour=5, minute=0, second=0, microsecond=0)
                self._trotz(p, [x["art"] for x in self.gruende(p, jetzt, u) if not x["hart"]], int((morgen if morgen.timestamp() > jetzt else morgen + dt.timedelta(days=1)).timestamp()))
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
                await self.fahre(p, 0, "Server", g["text"], hart=g["hart"])
            except Stoerung as err:
                self.sperre[p] = time.time() + 60
                LOG.warning("Markise: %s", err)
                return
            if g["hart"] and not self.k.meldestelle.still(jetzt):
                self.k.meldestelle._sende("markise", 1, "Die Markise fährt ein", g["text"] + ".", g["text"], jetzt)
        self.sperre[p] = jetzt + 10                                    # bis der Befehl draußen ist
        self.k.starte(los())

    # ---- Für die Seite
    def _verlauf(self, p: str, jetzt: float) -> list[dict]:
        return self.sp.alle("SELECT zeit, ziel, wer, grund, stand, text FROM fahrt WHERE platz=? AND zeit>? ORDER BY id DESC LIMIT 12", p, int(jetzt) - 30 * 86400)

    def _draussen(self, p: str, von: float, jetzt: float) -> list[list[int]]:
        """Wann sie heute draußen war, für das Bild vom Tag."""
        vor = self.sp.eine("SELECT ziel FROM fahrt WHERE platz=? AND zeit<=? AND " + ANGEKOMMEN + " ORDER BY id DESC LIMIT 1", p, int(von))
        r, ab = [], von if vor and vor["ziel"] else None
        for f in self.sp.alle("SELECT zeit, ziel FROM fahrt WHERE platz=? AND zeit>? AND " + ANGEKOMMEN + " ORDER BY id", p, int(von)):
            if f["ziel"] and ab is None:
                ab = f["zeit"]
            elif not f["ziel"] and ab is not None:
                r.append([int(ab), f["zeit"]])
                ab = None
        return r + ([[int(ab), int(jetzt)]] if ab is not None else [])

    def _worte(self, p: str, s: dict, e: dict, g: list[dict], n: dict | None, jetzt: float) -> tuple[str, str]:
        schuetzt, h = e["stufe"] == "schuetzen", next((x for x in g if x["hart"]), None)
        if not s["da"]:
            return "Keine Verbindung zum Antrieb", (f"{h['text']}. Fahre sie bitte von Hand ein." if h and s["drin"] is not True else "Der Server sieht gerade nicht, wo sie steht.")
        if p in self.auftrag or s["faehrt"]:
            ein = s["faehrt"] == "rein" if s["faehrt"] else self.auftrag[p]["ziel"] == 0
            return ("Sie fährt ein" if ein else "Sie fährt aus"), (self.auftrag.get(p) or {}).get("grund", "") + ("." if (self.auftrag.get(p) or {}).get("grund") else "")
        if s["drin"]:
            if h:
                return "Sie bleibt besser drin", h["text"] + "."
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
        warum = {"abend": "Dann geht die Sonne unter", "regen": "Dann kommt Regen"}.get(n["art"]) or f"Ab {self._uhr(n['ab'], jetzt)}: {n['was']}"
        return (f"Draußen bis {wann}", f"{warum}. Der Server fährt sie dann ein.") if schuetzt else ("Sie ist draußen", f"{warum}. Fahre sie bitte vorher ein.")

    def lage(self) -> dict:
        jetzt = time.time()
        u = self.umwelt(jetzt)
        von = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).replace(hour=0, minute=0, second=0, microsecond=0)
        bis = von + dt.timedelta(days=1)
        l = []
        for p in self.besetzt():
            e, s, g, n = self.e(p), self.stand(p), self.gruende(p, jetzt, u), self.naechste(p, jetzt, u)
            titel, satz = self._worte(p, s, e, g, n, jetzt) if e["raus"] else ("Fast fertig", "Es fehlt nur noch die Fahrprobe.")
            a = self.auftrag.get(p)
            faehrt = s["faehrt"] or (("rein" if a["ziel"] == 0 else "raus") if a else "")
            l.append({"platz": p, "name": self._geraet(p)["name"], "stand": {**s, "faehrt": faehrt}, "stufe": e["stufe"], "probe": bool(e["raus"]), "klasse": e["klasse"], "grenze": e["grenze"], "regeln": {x: e[x] for x in ("regen", "gewitter", "abend")},
                      "gruende": g, "frost": self.frost() if not s["drin"] is False else "", "naechste": n, "titel": titel, "satz": satz, "verlauf": self._verlauf(p, jetzt), "draussen": self._draussen(p, von.timestamp(), jetzt),
                      "not": bool(e["raus"]) and s["drin"] is not True and any(x["hart"] for x in g) and (not s["da"] or e["stufe"] == "knoepfe" or (self.sp.wert("markise.gewarnt." + p) or 0) > jetzt - 3600)})
        ra = u["radar"]
        regen = "nass" if u["nass"] else "trocken" if not ra or ra["art"] == "trocken" else "Regen" if ra["art"] == "jetzt" else f"ab {self._uhr(ra['ab'], jetzt)}"
        return {"liste": l, "stumm": bool(self.k.e["m_leise"]) or not any(x["an"] and x["markise"] for x in self.k.meldestelle.empfaenger()), "klassen": KLASSEN, "wind": u["wind"], "regen": {"text": regen, "von": "Regenmelder" if u["nass"] or (u["melder"] and not ra) else "Radar" if ra else ""}, "temp": u["temp"], "von": int(von.timestamp()), "bis": int(bis.timestamp()),
                "stunden": [{"zeit": x["zeit"], "boeen": x["boeen"] or 0, "regen": x["regen"] or 0} for x in u["stunden"] if x["zeit"] <= bis.timestamp()], "untergang": int(t) if (t := self._untergang(jetzt)) else 0}

