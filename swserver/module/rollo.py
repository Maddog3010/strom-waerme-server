"""Rollläden: auswählen, prüfen, fahren und bei Sturm schützen. Dazu die Seiten des Hauses und wann dort die Sonne scheint.

Die Stellung zählt wie am Fenster: 0 ist ganz offen, 100 ganz zu. Home Assistant zählt andersherum.
Von selbst fährt der Server hier bei Sturm, morgens und abends und bei Sonne, alles nur, wenn ein Admin es eingeschaltet hat. Im Zweifel bleibt eine Tür offen.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import re
import time

from ..verbindungen import arten
from ..verbindungen.dienst import Stoerung
from . import gefahren as gf
from .hitze import KUEHL, Hitze
from .markise import HALT, KLAR, NOCHMAL, OHNE_MELDUNG, OHNE_WINDMESSER, PLAETZE, PRUEFEN, SPAETESTENS, STELLUNG, VORLAUF
from .zeiten import Zeiten

LOG = logging.getLogger("stromwaerme.rollo")
VORGABE = {"seite": -1, "etage": 0, "tuer": False, "art": "rollladen", "grenze": 0, "schatten": 70, "kontakt": None, "auf": "", "um": False, "morgens": "", "morgens_frei": "", "abends": "", "hitze": True, "waerme": True, "raum_t": None}
SEITEN = (90, 180, 270, 0)                                                    # Ost, Süd, West, Nord
GRENZEN = {"rollladen": 0, "jalousie": 45, "stoff": 38}                       # nur was im Wind hängt, bekommt eine eigene Grenze in km/h
STURM_AB, HALB = 62, (6, 94)                                                  # Windstärke 8. Zwischen diesen Stellungen hängt ein Rollladen halb
KALT, NASS = 4, 86400                                                         # so kalt und so lange nach dem letzten Regen kann er angefroren sein
PROBE_DAUER, VERSATZ = 2.5, .7
TAG, NOCH_OFFEN = (7, 22), 1800                                               # nur tagsüber aufs Handy, und so lange darf die Tür abends noch offen sein
RUHE_TUER = 120                                                               # so lange muss die Tür zu sein, bevor er abends schließt
KONTAKTE = {"window", "door", "opening", "garage_door"}
ANGEKOMMEN = "stand NOT IN ('fehlt','gestoppt','abgebrochen')"


def _kurz(n: str) -> str:
    """„Rollladen Küche“ heißt auf der Seite der Rollläden nur „Küche“."""
    return re.sub(r"^(rolll?[aä]den|rollo|jalousie|raffstore)\s+(?=\w{2})", "", n, flags=re.I)


class Rollos:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.auftrag: dict[int, dict] = {}
        self.fertig: dict[int, float] = {}
        self.sperre: dict[int, float] = {}
        self.zu_seit: dict[int, float] = {}
        self.neu: list[tuple] = []                                            # Fahrten des Servers, die noch keiner gemeldet hat
        self.neu_seit = 0.0
        self.zeiten, self.hitze = Zeiten(k), Hitze(k)
        self.reihe = 0                                                        # steigt mit jedem Befehl an alle, damit ein neuer den alten ablöst

    @staticmethod
    def jetzt() -> float:
        return time.time()

    # ---- Welche es gibt
    def alle(self) -> list[dict]:
        r = self.sp.alle("SELECT r.id, r.geraet, r.e, r.name, r.angaben, g.fremd, g.name gname, g.raum, g.fehlt FROM rollo r JOIN geraet g ON g.id=r.geraet ORDER BY r.id")
        return [{**{a: x[a] for a in ("id", "geraet", "e", "fremd", "raum", "fehlt")}, **VORGABE, **json.loads(x["angaben"]), "name": x["name"] or _kurz(x["gname"])} for x in r]

    def einer(self, i: int) -> dict:
        if not (r := next((x for x in self.alle() if x["id"] == i), None)):
            raise Stoerung("Diesen Rollladen gibt es nicht mehr.")
        return r

    def _merke(self, i: int, **neu) -> None:
        a = json.loads(self.sp.eine("SELECT angaben FROM rollo WHERE id=?", i)["angaben"])
        self.sp.tu("UPDATE rollo SET angaben=? WHERE id=?", json.dumps({**a, **neu}), i)

    def _auf_markise(self) -> set[tuple[int, str]]:
        b = self.k.module.belegt("markise")
        return {(g["id"], g["zuordnung"].get("behang", "")) for p in PLAETZE if (i := (b.get(p) or {}).get("geraet")) for g in [self.k.verb.geraet(i)]}

    def _antriebe(self, b: dict) -> list[dict]:
        """Alles an einem Gerät, was ein Rollladen sein kann. Tore und Markisen gehören nicht dazu."""
        return [e for e in b["ent"] if e["bereich"] == "cover" and e["klasse"] != "awning" and not arten.MARKISE.search(f"{b['name']} {e['name']}") and not arten.ist_tor({**e, "name": f"{b['name']} {e['name']}"})]

    def _ha(self):
        ha = self.k.verb.ha
        if not ha or not ha.geladen:
            raise Stoerung("Home Assistant ist gerade nicht verbunden.")
        return ha

    def wahl(self) -> dict:
        ha, da = self._ha(), {(x["fremd"], x["e"]) for x in self.alle()}
        belegt, ids = self._auf_markise(), {g["fremd"]: g["id"] for g in self.k.verb.gewaehlt()}
        r = []
        for b in ha.alles():
            l = self._antriebe(b)
            for e in l:
                if (ids.get(b["fremd"]), e["e"]) not in belegt:
                    r.append({"fremd": b["fremd"], "e": e["e"], "name": (e["name"] if e["name"].startswith(b["name"]) else f"{b['name']} {e['name']}") if len(l) > 1 else b["name"], "raum": b["raum"], "kurz": arten.behang(e), "da": (b["fremd"], e["e"]) in da})
        return {"liste": sorted(r, key=lambda x: (x["raum"] == "", x["raum"].lower(), x["name"].lower()))}

    def waehle(self, liste: list, wer: str) -> None:
        ha = self._ha()
        moeglich = {(x["fremd"], x["e"]): x for x in self.wahl()["liste"]}
        soll = {(x[0], x[1]) for x in liste}
        if soll - moeglich.keys():
            raise Stoerung("Diesen Antrieb kann der Server nicht als Rollladen fahren.")
        ist = {(x["fremd"], x["e"]): x for x in self.alle()}
        for n in [n for n in moeglich if n in soll and n not in ist]:
            g = self.k.verb.nimm(n[0], wer)
            einzeln = len(self._antriebe(ha.beschreibe(n[0]))) < 2
            tuer = bool(re.search(r"tür|tuer|door|terrass|balkon", moeglich[n]["name"], re.I))
            self.sp.tu("INSERT INTO rollo(geraet, e, name, angaben, angelegt) VALUES(?,?,?,?,?)", g, n[1], "" if einzeln else _kurz(moeglich[n]["name"])[:60], json.dumps({"tuer": True} if tuer else {}), int(time.time()))
        for n in ist.keys() - soll:
            if n in moeglich:                                                  # was gerade nicht zu sehen ist, geht nicht verloren
                self.entferne(ist[n]["id"], wer)
        self.k.melde("verbindungen")
        self.k.melde("rollo")

    def entferne(self, i: int, wer: str) -> None:
        r = self.einer(i)
        self.auftrag.pop(i, None)
        self.sp.tu("DELETE FROM rollo WHERE id=?", i)
        self.sp.tu("DELETE FROM fahrt WHERE platz=?", f"r{i}")
        self.sp.tu("DELETE FROM probelauf WHERE platz=?", f"r{i}")
        for n in ("stand", "trotz", "probe", "hand", "plan", "wartet", "schatten", "lauf", "gewarnt", "offen"):
            self.sp.tu("DELETE FROM einstellung WHERE name=?", f"rollo.{n}.{i}")
        self.k.p.schreib(wer, "rollo", "Rollladen abgewählt", r["name"])
        gebraucht = self.sp.eine("SELECT 1 FROM platz WHERE geraet=? UNION SELECT 1 FROM rollo WHERE geraet=? UNION SELECT 1 FROM verbraucher WHERE geraet=?", r["geraet"], r["geraet"], r["geraet"])
        if not gebraucht and not any((x[n] or {}).get("fremd") == r["fremd"] for x in self.alle() for n in ("kontakt", "raum_t")):
            self.k.verb.lass(r["geraet"], wer)

    def kontakte(self) -> list[dict]:
        r = []
        for b in self._ha().alles():
            l = [e for e in b["ent"] if e["bereich"] == "binary_sensor" and e["klasse"] in KONTAKTE]
            r += [{"fremd": b["fremd"], "e": e["e"], "name": b["name"] if len(l) < 2 else e["name"], "raum": b["raum"]} for e in l]
        return sorted(r, key=lambda x: x["name"].lower())

    # ---- Einstellungen
    def setze(self, i: int, d: dict, wer: str) -> None:
        r, neu = self.einer(i), {}
        for n, werte in (("seite", (*SEITEN, -1)), ("etage", (0, 1)), ("art", tuple(GRENZEN)), ("schatten", range(40, 96, 5)), ("tuer", (True, False)), ("hitze", (True, False)), ("waerme", (True, False))):
            if n in d:
                if type(d[n]) is not type(werte[0]) or d[n] not in werte:
                    raise Stoerung("Diese Einstellung geht nicht.")
                neu[n] = d[n]
        if "art" in neu:
            neu["grenze"] = GRENZEN[neu["art"]]
        if "grenze" in d:
            if type(d["grenze"]) is not int or not 20 <= d["grenze"] <= 80 or neu.get("art", r["art"]) == "rollladen":
                raise Stoerung("Die Grenze muss zwischen 20 und 80 km/h liegen.")
            neu["grenze"] = d["grenze"]
        if "kontakt" in d:
            x = d["kontakt"]
            if x is not None:
                if not isinstance(x, dict) or not any((y["fremd"], y["e"]) == (x.get("fremd"), x.get("e")) for y in self.kontakte()):
                    raise Stoerung("Diesen Kontakt gibt es in Home Assistant nicht.")
                self.k.verb.nimm(x["fremd"], wer)
                x = {"fremd": x["fremd"], "e": x["e"]}
            neu["kontakt"] = x
        if "raum_t" in d:
            x = d["raum_t"]
            if x is not None:
                if not isinstance(x, dict) or not any((y["fremd"], y["e"]) == (x.get("fremd"), x.get("e")) for y in self.hitze.fuehler()):
                    raise Stoerung("Diesen Fühler gibt es in Home Assistant nicht.")
                self.k.verb.nimm(x["fremd"], wer)
                x = {"fremd": x["fremd"], "e": x["e"]}
            neu["raum_t"] = x
        for n in ("morgens", "morgens_frei", "abends"):
            if n in d:
                if not Zeiten.pruefe(d[n]):
                    raise Stoerung("Diese Zeit geht nicht.")
                neu[n] = d[n]
        if "name" in d:
            if not isinstance(d["name"], str) or len(d["name"]) > 40:
                raise Stoerung("Der Name darf höchstens 40 Zeichen haben.")
            self.sp.tu("UPDATE rollo SET name=? WHERE id=?", d["name"].strip(), i)
        self._merke(i, **neu)
        if neu.keys() & {"morgens", "morgens_frei", "abends", "tuer", "kontakt"}:
            self.zeiten.vergangenes_zaehlt_nicht(i)
        self.k.p.schreib(wer, "rollo", "Rollladen eingestellt", r["name"])
        self.k.melde("rollo")

    def haus(self) -> dict:
        x, s = self.sp.wert("haus") or {}, self.sp.wert("rollo.sturm") or {}
        return {"dreh": x.get("dreh", 0), "weg": {str(n): (x.get("weg") or {}).get(str(n), 5) for n in SEITEN}, "sturm": bool(s.get("an")), "ab": s.get("ab", STURM_AB), "gefragt": bool(s)}

    def setze_haus(self, d: dict, wer: str) -> None:
        h = self.haus()
        if "dreh" in d:
            if type(d["dreh"]) is not int or d["dreh"] not in range(-45, 46, 15):
                raise Stoerung("Diese Einstellung geht nicht.")
            h["dreh"] = d["dreh"]
        if "weg" in d:
            if not isinstance(d["weg"], dict) or any(a not in h["weg"] or type(b) is not int or b not in (5, 15, 25, 35) for a, b in d["weg"].items()):
                raise Stoerung("Diese Einstellung geht nicht.")
            h["weg"] |= d["weg"]
        if d.keys() & {"dreh", "weg"}:
            self.sp.setze("haus", {"dreh": h["dreh"], "weg": h["weg"]})
        if d.keys() & {"sturm", "ab"}:
            if not isinstance(an := d.get("sturm", h["sturm"]), bool) or (ab := d.get("ab", h["ab"])) not in (50, 62, 75, 89) or type(ab) is not int:
                raise Stoerung("Diese Einstellung geht nicht.")
            self.sp.setze("rollo.sturm", {"an": an, "ab": ab})
            if an != h["sturm"]:
                self.k.p.schreib(wer, "rollo", "Der Server schützt die Rollläden bei Sturm" if an else "Kein Schutz bei Sturm mehr", "")
        self.k.melde("rollo")

    # ---- Der Antrieb
    def _antrieb(self, r: dict) -> dict | None:
        ha = self.k.verb.ha
        return next((x for x in ha.entitaeten(r["fremd"]) if x["e"] == r["e"] and x["bereich"] == "cover" and not arten.ist_tor(x)), None) if ha else None

    def fahrbar(self, eid: str) -> bool:
        return any((a := self._antrieb(r)) and a["id"] == eid for r in self.alle())

    def stand(self, r: dict) -> dict:
        """pos: 0 offen, 100 zu. None heißt: Der Antrieb nennt keine Zahl. zu ist None, wenn es niemand weiß."""
        a, ha = self._antrieb(r), self.k.verb.ha
        alt = self.sp.wert(f"rollo.stand.{r['id']}") or {}
        s = {"zu": alt.get("zu"), "pos": alt.get("pos"), "faehrt": "", "sicher": False, "da": False, "halt": False, "stellung": False}
        if not a or not ha.leitung or a["id"] not in ha.live or str(a["zustand"]).lower() in arten.LEER:
            return s
        x, z, kann = a["attr"], a["zustand"], a["attr"].get("supported_features") or 0
        auf = r["auf"] != "close"
        s |= {"da": True, "halt": bool(kann & HALT), "stellung": bool(kann & STELLUNG), "sicher": not x.get("assumed_state")}
        if z in ("opening", "closing"):
            s["faehrt"] = "hoch" if (z == "opening") == auf else "runter"
        w = x.get("current_position")
        if isinstance(w, (int, float)) and not isinstance(w, bool):
            s["pos"] = round(w if r["um"] else 100 - w)
            s["zu"] = s["pos"] >= 98
        elif s["sicher"] and z in ("open", "closed"):
            s["zu"], s["pos"] = (z == "closed") == auf, None
        elif not s["sicher"]:
            f = self.sp.eine("SELECT ziel FROM fahrt WHERE platz=? AND " + ANGEKOMMEN + " ORDER BY id DESC LIMIT 1", f"r{r['id']}")
            s["zu"], s["pos"] = (f["ziel"] == 100 if f else None), None
        return s

    def offen(self, r: dict) -> bool | None:
        """Steht das Fenster offen? None: Es gibt keinen Kontakt, oder er meldet gerade nichts."""
        x, ha = r["kontakt"], self.k.verb.ha
        if not x or not ha or not ha.leitung:
            return None
        e = next((e for e in ha.entitaeten(x["fremd"]) if e["e"] == x["e"] and e["id"] in ha.live), None)
        return arten.wert(e)[0] if e else None

    async def _befehl(self, r: dict, was: str, stellung: int | None = None) -> None:
        a, ha = self._antrieb(r), self.k.verb.ha
        if not a or not ha or not ha.leitung:
            raise Stoerung("Home Assistant ist gerade nicht verbunden. Nimm bitte den Schalter am Fenster.")
        await ha.fahre(a["id"], was, stellung)

    # ---- Was dagegen spricht
    def sturm(self, u: dict, jetzt: float, ab: int | None = None) -> str:
        """Weht es gerade oder gleich stärker als die Grenze? Dann steht hier, warum."""
        ab = ab or self.haus()["ab"]
        w = u["wind"]
        if w and w["wert"] >= ab and w.get("frisch", True):
            return f"Böe {w['wert']} km/h{'' if w['eigen'] else ' an der Station ' + w['von']}"
        vor = VORLAUF if w and w["eigen"] else OHNE_WINDMESSER
        l = [(x["zeit"] - 3600, f"Böen bis {x['boeen']:.0f} km/h") for x in u["stunden"] if (x["boeen"] or 0) >= ab]
        l += [(x["ab"], "Sturm laut Warnung des DWD") for x in u["warnungen"] if x["stufe"] >= (2 if ab >= 50 else 1) and gf.amtliche_art(x["titel"]) == "sturm"]      # Stufe 1 heißt nur „Windböen“
        x = min((x for x in l if x[0] - vor <= jetzt), default=None)
        return (f"{x[1]} ab {self.k.markise._uhr(x[0], jetzt)}" if x[0] > jetzt else x[1]) if x else ""

    def temp(self, u: dict) -> float | None:
        """Die eigene Wetterstation geht vor. Sonst gilt die Vorhersage."""
        if i := self.k.markise._quelle("wind").get("geraet"):
            w = self.k.verb.werte(self.k.verb.geraet(i)).get("temp")
            if w and isinstance(w["wert"], (int, float)):
                return w["wert"]
        return u["temp"]

    def frost(self, u: dict, jetzt: float) -> str:
        t = self.temp(u)
        return f"Es sind nur {arten.schreib(t, '°C')} und es war nass. Rollläden können angefroren sein" if t is not None and t < KALT and jetzt - (self.sp.wert("rollo.nass") or 0) < NASS else ""

    def _tuer(self, r: dict) -> str:
        o = self.offen(r)
        return ("Die Tür ist offen" if r["tuer"] else "Das Fenster ist offen") if o else "Der Kontakt an der Tür meldet nichts" if o is None and r["tuer"] and r["kontakt"] else ""

    def bedenken(self, r: dict, s: dict, ziel: int, u: dict, jetzt: float) -> list[dict]:
        l, runter = [], ziel > (s["pos"] if s["pos"] is not None else 100 if s["zu"] else 0)
        if runter and r["art"] != "rollladen" and (g := self.sturm(u, jetzt, r["grenze"])):
            l.append({"art": "wind", "hart": True, "text": g})
        if runter and (g := self._tuer(r)):
            l.append({"art": "tuer", "hart": False, "text": g})
        if g := self.frost(u, jetzt):
            l.append({"art": "frost", "hart": False, "text": g})
        if 0 < ziel < 100 and r["art"] == "rollladen" and (g := self.sturm(u, jetzt)):
            l.append({"art": "sturm", "hart": False, "text": g + ". Auf halber Höhe kann er Schaden nehmen"})
        return l

    # ---- Fahrprobe
    async def probe(self, i: int, wer: str, trotz: bool = False) -> dict:
        r, jetzt = self.einer(i), time.time()
        s, u = self.stand(r), self.k.markise.umwelt(jetzt)
        if not s["da"]:
            raise Stoerung("Der Antrieb antwortet gerade nicht.")
        if s["faehrt"] or i in self.auftrag:
            raise Stoerung("Er fährt gerade. Warte einen Moment.")
        if (g := self.frost(u, jetzt)) and not trotz:
            raise Stoerung(f"{g}.")
        if g := self.sturm(u, jetzt):
            raise Stoerung(f"Gerade nicht: {g}.")
        a = self._antrieb(r)
        roh = lambda: (self._antrieb(r) or {"attr": {}})["attr"].get("current_position")  # noqa: E731
        vor = roh()
        was = "open" if (vor is not None and vor <= 10) or (vor is None and a["zustand"] == "closed") else "close"
        if was == "close" and self.offen(r):
            raise Stoerung(f"{self._tuer(r)}. Mach sie für die Probe zu.")
        self.fertig[i] = time.time() + 90                                      # die Probe zählt nicht als Fahrt von Hand
        await self._befehl(r, was)
        nach = None
        if s["halt"]:
            await asyncio.sleep(PROBE_DAUER)
            await self._befehl(r, "stop")
            await asyncio.sleep(1)
            nach = roh()
            if s["stellung"] and vor is not None:                              # danach steht er wieder wie vorher
                await self._befehl(r, "stellung", round(vor))
        self.sp.setze(f"rollo.probe.{i}", {"was": was, "plus": None if vor is None or nach is None or vor == nach else nach > vor})
        self.k.p.schreib(wer, "rollo", "Fahrprobe", r["name"])
        return {"soll": "hoch" if was == "open" else "runter", "angehalten": s["halt"]}

    def antworten(self, d: dict, wer: str) -> None:
        """Was du gesehen hast, entscheidet. Die Prozentzahl hilft nur, ihre Richtung zu erkennen."""
        for i, sah in d.items():
            r = self.einer(int(i))
            x = self.sp.wert(f"rollo.probe.{r['id']}")
            if not x or sah not in ("richtig", "falsch", "nichts"):
                raise Stoerung("Starte die Fahrprobe noch einmal.")
            self.sp.setze(f"rollo.probe.{r['id']}", None)
            if sah == "nichts":
                continue
            auf = "open" if sah == "richtig" else "close"
            runter = (x["was"] == "close") == (sah == "richtig")
            self._merke(r["id"], auf=auf, um=auf == "close" if x["plus"] is None else x["plus"] == runter)
            self.sp.setze(f"rollo.stand.{r['id']}", None)
            self.k.p.schreib(wer, "rollo", "Fahrprobe bestanden", r["name"] + (", Richtung umgedreht" if auf == "close" else ""))
            self.zeiten.vergangenes_zaehlt_nicht(r["id"])
        self.k.melde("rollo")

    # ---- Fahren
    async def fahre(self, i: int, ziel: int, wer: str, grund: str = "", trotz: bool = False, art: str = "") -> None:
        r, jetzt = self.einer(i), time.time()
        s = self.stand(r)
        if not r["auf"]:
            raise Stoerung("Mach zuerst die Fahrprobe. Sonst weiß der Server nicht, wo oben ist.")
        if not 0 <= ziel <= 100:
            raise Stoerung("Diese Stellung gibt es nicht.")
        if 0 < ziel < 100 and not s["stellung"]:
            raise Stoerung("Dieser Antrieb kennt nur ganz auf und ganz zu.")
        l = self.bedenken(r, s, ziel, self.k.markise.umwelt(jetzt), jetzt)
        if h := next((x for x in l if x["hart"] or not (trotz or art)), None):
            raise Stoerung(f"Gerade nicht: {h['text']}." if h["hart"] else f"{h['text']}.")
        self._beende(i, "abgebrochen")
        if art in ("", "alle"):
            self._von_hand(i, jetzt)
        if not art:
            self.sp.setze(f"rollo.trotz.{i}", int(jetzt) + 12 * 3600 if any(x["art"] == "sturm" for x in l) else None)
        f = self.sp.tu("INSERT INTO fahrt(zeit, platz, ziel, wer, grund, stand, art) VALUES(?,?,?,?,?,'laeuft',?)", int(jetzt), f"r{i}", ziel, wer, grund, art).lastrowid
        runter = ziel > (s["pos"] if s["pos"] is not None else 100 if s["zu"] else 0)
        self.auftrag[i] = {"ziel": ziel, "zeit": jetzt, "versuch": 1, "fahrt": f, "runter": runter, "wer": wer, "grund": grund, "tuer": any(x["art"] == "tuer" for x in l)}
        if wer == "Server":
            self.neu.append((r["name"], ziel, art, grund))
            self.neu_seit = jetzt
        self.k.p.schreib(wer, "rollo", {0: "Rollladen fährt hoch", 100: "Rollladen fährt runter"}.get(ziel, f"Rollladen fährt auf {ziel} %"), r["name"] + (f", {grund}" if grund else ""))
        self.k.melde("rollo")
        try:
            await self._schick(r, ziel)
        except Stoerung as err:
            if not getattr(err, "offen", False):
                self._beende(i, "fehlt", str(err))
                raise

    async def _schick(self, r: dict, ziel: int) -> None:
        if ziel in (0, 100):
            await self._befehl(r, r["auf"] if ziel == 0 else ("close" if r["auf"] == "open" else "open"))
        else:
            await self._befehl(r, "stellung", ziel if r["um"] else 100 - ziel)

    async def halt(self, i: int, wer: str) -> None:
        r = self.einer(i)
        if not self.stand(r)["halt"]:
            raise Stoerung("Dieser Antrieb lässt sich nicht anhalten.")
        await self._befehl(r, "stop")
        self._von_hand(i, time.time())
        self._beende(i, "gestoppt")
        self.k.p.schreib(wer, "rollo", "Rollladen angehalten", r["name"])
        self.k.melde("rollo")

    def _von_hand(self, i: int, jetzt: float) -> None:
        """Wer selbst fährt, hat bis zum nächsten Morgen um fünf das Sagen. Der Schutz bei Sturm läuft weiter."""
        self.sp.setze(f"rollo.hand.{i}", int(self.k.markise._morgen(jetzt)))
        self.sp.setze(f"rollo.wartet.{i}", None)

    def hand_bis(self, i: int, jetzt: float) -> int:
        b = self.sp.wert(f"rollo.hand.{i}") or 0
        return b if b > jetzt else 0

    def weiter(self, i: int | None, wer: str) -> None:
        """Gibt einen Rollladen oder alle wieder an den Server zurück. Verpasstes holt er nicht nach."""
        for r in [self.einer(i)] if i else self.alle():
            self.sp.setze(f"rollo.hand.{r['id']}", None)
            self.zeiten.vergangenes_zaehlt_nicht(r["id"])
        self.k.p.schreib(wer, "rollo", "Der Server darf wieder fahren", self.einer(i)["name"] if i else "alle Rollläden")
        self.k.melde("rollo")

    async def gemeinsam(self, was: str, wer: str, trotz: bool = False, seite: int | None = None) -> dict:
        """Alle hoch, alle runter oder Stopp. Versetzt, das schont Sicherung und Funk. Offene Türen bleiben offen."""
        self.reihe += 1
        nr, l, aus = self.reihe, [], []
        jetzt = time.time()
        u = self.k.markise.umwelt(jetzt)
        liste = [r for r in self.alle() if seite is None or r["seite"] == seite]
        if was == "halt":                                                      # nur wer fährt: Ein stehender Somfy-Antrieb nähme „Stopp“ als Lieblingsstellung
            for r in liste:
                if self.zeiten.faellig(r, jetzt):                              # wer noch in der Reihe steht, fährt auch nicht mehr los
                    self._von_hand(r["id"], jetzt)
            l = [r for r in liste if (r["id"] in self.auftrag or self.stand(r)["faehrt"]) and self.stand(r)["halt"]]
            e = await asyncio.gather(*(self.halt(r["id"], wer) for r in l), return_exceptions=True)
            if f := next((x for x in e if isinstance(x, Exception)), None):
                raise f
            return {"zahl": len(l), "ohne": []}
        if was not in ("hoch", "runter"):
            raise Stoerung("Diesen Befehl gibt es nicht.")
        if (g := self.frost(u, jetzt)) and not trotz:
            raise Stoerung(f"{g}.")
        ziel = 0 if was == "hoch" else 100
        for r in liste:
            s = self.stand(r)
            if s["da"] and s["sicher"] and not s["faehrt"] and r["id"] not in self.auftrag and (s["pos"] == ziel if s["pos"] is not None else s["zu"] == bool(ziel)):
                continue
            b = next((x["text"] for x in self.bedenken(r, s, ziel, u, jetzt) if x["art"] != "frost"), "")
            grund = "Es fehlt die Fahrprobe" if not r["auf"] else "Keine Verbindung" if not s["da"] else b or ("Tür ohne Kontakt" if ziel and r["tuer"] and not r["kontakt"] else "")
            aus.append({"name": r["name"], "grund": grund}) if grund else l.append(r["id"])

        self.k.starte(self._nacheinander([(i, ziel, "", "alle", None) for i in l], wer, nr))
        return {"zahl": len(l), "ohne": aus}

    async def _nacheinander(self, l: list[tuple], wer: str, nr: int) -> None:
        for n, (i, ziel, grund, art, x) in enumerate(l):
            if n:
                await asyncio.sleep(VERSATZ)
            if nr != self.reihe:
                return
            self.k.starte(self._leise(i, ziel, wer, grund, art, x))

    async def _leise(self, i: int, ziel: int, wer: str, grund: str = "", art: str = "alle", x: dict | None = None) -> None:
        try:
            await self.fahre(i, ziel, wer, grund, art=art)
            if x:
                self.zeiten.getan(i, x)
        except Stoerung as err:
            self.sperre[i] = time.time() + NOCHMAL
            LOG.warning("Rollladen: %s", err)

    def _beende(self, i: int, stand: str, text: str = "") -> None:
        if a := self.auftrag.pop(i, None):
            self.sp.tu("UPDATE fahrt SET stand=?, text=? WHERE id=?", stand, text, a["fahrt"])
            self.fertig[i] = time.time()
            self.k.melde("rollo")

    # ---- Der Takt: alle fünf Sekunden
    def schritt(self, jetzt: float | None = None) -> None:
        l = self.alle()
        if not l:
            return
        jetzt = jetzt or time.time()
        u, h = self.k.markise.umwelt(jetzt), self.haus()
        ra = u["radar"]
        if (u["nass"] or (ra and ra["art"] == "jetzt") or any((x["regen"] or 0) >= .1 for x in u["stunden"] if x["zeit"] - 3600 <= jetzt)) and jetzt - (self.sp.wert("rollo.nass") or 0) > 600:
            self.sp.setze("rollo.nass", int(jetzt))
        hz = self.hitze.lies()
        t = self.temp(u)
        self.zeiten.kalt = hz["daemmerung"] and t is not None and t <= KUEHL + (1 if self.zeiten.kalt else 0)
        frost, sturm, zeiten, dran = self.frost(u, jetzt), self.sturm(u, jetzt, h["ab"]), self.zeiten.lies()["an"], []
        for r in l:
            if not r["auf"]:
                continue
            s = self.stand(r)
            self._tuer_ging_auf(r, s)
            self._pruefe(r, s, jetzt)
            self._hand(r, s, sturm, jetzt)
            if h["sturm"] and not frost:
                self._schuetze(r, s, sturm, u, jetzt)
            x = self._zur_zeit(r, s, frost, sturm, u, jetzt, hz, h) if zeiten else None
            if x := x or self._zur_sonne(r, s, frost, sturm, u, jetzt, hz, h):
                dran.append(x)
        if self.neu and jetzt - self.neu_seit >= 5:
            self._melde_fahrten(jetzt)
        if dran:                                                              # ein Befehl von Hand löst die Reihe ab, eine zweite Regel nicht
            self.k.starte(self._nacheinander(dran, "Server", self.reihe))

    # ---- Aufs Handy. Nur, wer es eingeschaltet hat, und nie nachts.
    def _melde(self, art: str, titel: str, text: str, weil: str, jetzt: float) -> None:
        if TAG[0] <= dt.datetime.fromtimestamp(jetzt, self.k.e.zone).hour < TAG[1] and not self.k.meldestelle.still(jetzt):
            self.k.meldestelle._sende(art, 1, titel, text, weil, jetzt)

    def _melde_fahrten(self, jetzt: float) -> None:
        """Fahren mehrere aus demselben Grund, kommt eine Meldung für alle."""
        gruppen: dict[tuple, list] = {}
        for name, ziel, art, grund in self.neu:
            gruppen.setdefault((ziel, art, grund), []).append(name)
        self.neu = []
        for (ziel, _, grund), n in gruppen.items():
            wer, viele = n[0] if len(n) == 1 else f"{len(n)} Rollläden", len(n) > 1
            if grund in ("Morgens öffnen", "Abends schließen"):
                grund = "So steht es in deinem Plan"
            tut = ("öffnen" if viele else "öffnet") if ziel == 0 else ("schließen" if viele else "schließt") if ziel == 100 else f"{'fahren' if viele else 'fährt'} auf {ziel} %"
            self._melde("rollofahrt", f"{wer} {tut}", f"{', '.join(n)}. {grund}." if viele else f"{grund}.", grund, jetzt)

    def _zur_sonne(self, r: dict, s: dict, frost: str, sturm: str, u: dict, jetzt: float, hz: dict, haus: dict) -> tuple | None:
        """Bei Hitze herunter, wo die Sonne scheint, und danach wieder hoch. Bei Kälte auf, damit sie wärmt."""
        i = r["id"]
        if not hz["an"]:
            self.hitze.schreibe(r, s, u, jetzt, hz, haus, sturm)
        w = self.sp.wert(f"rollo.schatten.{i}")
        if not s["da"] or s["faehrt"] or i in self.auftrag or jetzt < self.sperre.get(i, 0):
            return None
        if w and (self.hand_bis(i, jetzt) or not hz["an"] or (s["pos"] is not None and abs(s["pos"] - w["ziel"]) > 8)):
            self.sp.setze(f"rollo.schatten.{i}", None)                         # jemand anderes hat ihn bewegt, dann gehört er ihm
            w = None
        if self.hand_bis(i, jetzt):
            return None
        pos = s["pos"] if s["pos"] is not None else 100 if s["zu"] else 0
        if hz["an"] and (w or pos < r["schatten"] - 5):
            ziel, warum = self.hitze.wunsch(r, s, u, jetzt, hz, haus, sturm, bool(w), False)
            if w and ziel == 0:
                self.sp.setze(f"rollo.schatten.{i}", None)
                if any(x["art"] == "abends" and x["zeit"] - jetzt < 2700 for x in self.zeiten.kommt(r, jetzt)):
                    return None                                                # gleich geht er ohnehin zu
                ziel = w["vorher"]
            if ziel is not None:
                self.sperre[i] = jetzt + 60
                if not w:
                    self.sp.setze(f"rollo.schatten.{i}", {"ziel": ziel, "vorher": pos, "seit": int(jetzt)})
                return i, ziel, warum, "hitze", None
        if hz["waerme"] and pos > 5 and not w and (g := self.hitze.waermt(r, s, u, jetzt, hz, haus, frost)):
            self.sperre[i] = jetzt + 60
            return i, 0, g, "waerme", None
        return None

    def _zur_zeit(self, r: dict, s: dict, frost: str, sturm: str, u: dict, jetzt: float, hz: dict, haus: dict) -> tuple | None:
        """Ist es morgens oder abends so weit? Steht etwas im Weg, wartet er und sagt, worauf."""
        i = r["id"]
        if self.offen(r):
            self.zu_seit.pop(i, None)
        else:
            self.zu_seit.setdefault(i, jetzt)
        x = self.zeiten.faellig(r, jetzt)
        if not x or i in self.auftrag or s["faehrt"] or jetzt < self.sperre.get(i, 0):
            return None
        zu = x["ziel"] == 100
        if self.hand_bis(i, jetzt) or (s["da"] and s["sicher"] and (abs(s["pos"] - x["ziel"]) <= 2 if s["pos"] is not None else s["zu"] == zu)):
            self.zeiten.getan(i, x)
            return None
        wind = next((b["text"] for b in self.bedenken(r, s, x["ziel"], u, jetzt) if b["hart"]), "")
        war = (self.sp.wert(f"rollo.wartet.{i}") or {}).get("grund", "")
        tuer = zu and r["kontakt"] and "offen" in war and jetzt - self.zu_seit.get(i, jetzt) < RUHE_TUER
        if g := "Keine Verbindung" if not s["da"] else frost or wind or (zu and self._tuer(r)) or (war if tuer else ""):
            if zu and "offen" in g and jetzt - x["zeit"] >= NOCH_OFFEN and self.sp.wert(f"rollo.offen.{i}") != x["tag"]:
                self.sp.setze(f"rollo.offen.{i}", x["tag"])
                self._melde("rollo", f"{r['name']} ist noch offen", "Der Rollladen wartet. Er schließt, wenn sie zwei Minuten zu ist." if r["tuer"] else "Der Rollladen wartet. Er schließt, wenn das Fenster zwei Minuten zu ist.", g, jetzt)
            if self.zeiten.warte(i, x, g):
                self.k.p.schreib("Server", "rollo", "Rollladen wartet", f"{r['name']}, {g}")
                self.k.melde("rollo")
            return None
        self.sperre[i] = jetzt + 60                                            # bis er an der Reihe war
        if x["art"] == "morgens" and hz["an"] and not self.hitze.hindernis(r, s, u, jetzt, hz, haus, sturm, False):
            self.sp.setze(f"rollo.schatten.{i}", {"ziel": r["schatten"], "vorher": 0, "seit": int(jetzt)})      # die Sonne steht schon davor, dann öffnet er gleich nur so weit
            return i, r["schatten"], f"Morgens öffnen, Hitzeschutz, heute bis {self.hitze.hoechst(u, jetzt):.0f} °C", "morgens", x
        return i, x["ziel"], {"morgens": "Morgens öffnen", "abends": "Abends schließen"}[x["art"]], x["art"], x

    def _tuer_ging_auf(self, r: dict, s: dict) -> None:
        """Geht unterwegs die Tür auf, hält er an. Kann er das nicht, fährt er wieder hoch."""
        a = self.auftrag.get(r["id"])
        if not a or not a["runter"] or a["tuer"] or not self.offen(r):
            return
        a["tuer"] = True
        self._beende(r["id"], "gestoppt", self._tuer(r))
        self.k.p.schreib("Server", "rollo", "Rollladen angehalten", f"{r['name']}, {self._tuer(r)}")

        async def los() -> None:
            try:
                await (self._befehl(r, "stop") if s["halt"] else self._schick(r, 0))
            except Stoerung as err:
                LOG.warning("Rollladen: %s", err)
        self.k.starte(los())

    def _pruefe(self, r: dict, s: dict, jetzt: float) -> None:
        i = r["id"]
        a = self.auftrag.get(i)
        if not a or jetzt - a["zeit"] < 3:
            return
        alt, ziel = jetzt - a["zeit"], a["ziel"]
        if s["da"] and s["sicher"] and not s["faehrt"] and (abs(s["pos"] - ziel) <= (5 if ziel in (0, 100) else 6) if s["pos"] is not None else s["zu"] == (ziel == 100)):
            return self._beende(i, "ok")
        if s["da"] and not s["sicher"]:
            return self._beende(i, "offen") if alt >= OHNE_MELDUNG else None
        if alt < PRUEFEN or (s["faehrt"] and alt < SPAETESTENS):
            return None
        if a["versuch"] == 1 and s["da"]:
            a.update(versuch=2, zeit=jetzt)

            async def los() -> None:
                try:
                    await self._schick(r, ziel)
                except Stoerung as err:
                    LOG.warning("Rollladen, zweiter Versuch: %s", err)
            self.k.starte(los())
            return None
        self._beende(i, "fehlt", "" if s["da"] else "Der Antrieb antwortet nicht.")
        self.sperre[i] = jetzt + NOCHMAL
        self.k.p.schreib("Server", "rollo", "Der Rollladen ist nicht angekommen", r["name"])
        if a["wer"] == "Server" and jetzt - (self.sp.wert(f"rollo.gewarnt.{i}") or 0) > 6 * 3600:
            self.sp.setze(f"rollo.gewarnt.{i}", int(jetzt))
            self._melde("rollo", f"{r['name']}: nicht angekommen", f"{a['grund']}. Er hat sich nach zwei Versuchen nicht wie gewünscht bewegt, bitte sieh nach.", "zwei Versuche ohne Erfolg", jetzt)
        return None

    def _hand(self, r: dict, s: dict, sturm: str, jetzt: float) -> None:
        """Hat jemand am Schalter gefahren? Dann steht es im Verlauf."""
        i = r["id"]
        if not s["da"] or s["faehrt"] or not s["sicher"] or i in self.auftrag:
            return
        neu, alt = {"zu": s["zu"], "pos": s["pos"]}, self.sp.wert(f"rollo.stand.{i}")
        bewegt = alt and (alt["zu"] != s["zu"] or abs((alt["pos"] or 0) - (s["pos"] or 0)) > 5)
        if alt and not bewegt:
            return
        self.sp.setze(f"rollo.stand.{i}", neu)
        if bewegt and jetzt - self.fertig.get(i, 0) > 20:
            self._von_hand(i, jetzt)
            ziel = s["pos"] if s["pos"] is not None else 100 if s["zu"] else 0
            self.sp.tu("INSERT INTO fahrt(zeit, platz, ziel, wer, grund, stand) VALUES(?,?,?,'Hand','','ok')", int(jetzt), f"r{i}", ziel)
            if sturm and HALB[0] <= ziel <= HALB[1]:                           # wer ihn im Sturm bewusst halb stellt, behält recht
                self.sp.setze(f"rollo.trotz.{i}", int(jetzt) + 12 * 3600)
        self.k.melde("rollo")

    def _schuetze(self, r: dict, s: dict, sturm: str, u: dict, jetzt: float) -> None:
        i = r["id"]
        if not s["da"] or s["faehrt"] or i in self.auftrag or jetzt < self.sperre.get(i, 0) or (self.sp.wert(f"rollo.trotz.{i}") or 0) > jetzt:
            return
        if r["art"] == "rollladen":
            if not sturm or s["pos"] is None or not HALB[0] <= s["pos"] <= HALB[1]:
                return
            zu = s["pos"] >= 50 and not self._tuer(r) and not (r["tuer"] and not r["kontakt"])
            ziel, grund = 100 if zu else 0, sturm
        else:
            grund, ziel = self.sturm(u, jetzt, r["grenze"]), 0
            if not grund or (s["pos"] <= 2 if s["pos"] is not None else s["zu"] is not True):
                return
        self.sperre[i] = jetzt + 10
        self.k.starte(self._leise(i, ziel, "Server", grund, "sturm"))

    # ---- Für die Seite
    def seite_von(self, richtung: int) -> int:
        """Die Hausseite, die einer Himmelsrichtung am nächsten liegt."""
        d = self.haus()["dreh"]
        return min(SEITEN, key=lambda x: abs((richtung - x - d + 180) % 360 - 180))

    def _tagesspur(self, i: int, s: dict, von: float, jetzt: float) -> list[list]:
        """Wie weit er heute zu war: Beginn, Ende, Prozent. Was niemand weiß, fehlt."""
        vor = self.sp.eine("SELECT ziel FROM fahrt WHERE platz=? AND zeit<? AND " + ANGEKOMMEN + " ORDER BY zeit DESC, id DESC LIMIT 1", f"r{i}", int(von))
        l = self.sp.alle("SELECT zeit, ziel FROM fahrt WHERE platz=? AND zeit>=? AND zeit<=? AND " + ANGEKOMMEN + " ORDER BY zeit, id", f"r{i}", int(von), int(jetzt))
        jetzig = s["pos"] if s["pos"] is not None else None if s["zu"] is None else 100 if s["zu"] else 0
        p, ab, r = vor["ziel"] if vor else None if l else jetzig, int(von), []
        for f in l:
            if p is not None and f["zeit"] > ab:
                r.append([ab, f["zeit"], p])
            p, ab = f["ziel"], f["zeit"]
        return r + ([[ab, int(jetzt), jetzig if jetzig is not None else p]] if p is not None else [])

    def lage(self) -> dict:
        jetzt, h, l, o_ = time.time(), self.haus(), [], self.k.verb.ort
        u = self.k.markise.umwelt(jetzt)
        von = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).replace(hour=0, minute=0, second=0, microsecond=0)
        bis = von + dt.timedelta(days=1)
        sonne = {str(x): self.k.markise.terrasse({"richtung": (x + h["dreh"]) % 360, "hoehe": h["weg"][str(x)]}, von.timestamp(), bis.timestamp()) for x in SEITEN}
        hz, sturm, tag = self.hitze.lies(), self.sturm(u, jetzt, h["ab"]), self.k.markise._heute(jetzt)
        hoch = self.hitze.hoechst(u, jetzt)
        for r in self.alle():
            s, a = self.stand(r), self.auftrag.get(r["id"])
            w, plan = self.sp.wert(f"rollo.schatten.{r['id']}"), self.zeiten.kommt(r, jetzt)
            if hz["an"] and hoch is not None and hoch >= hz["ab"] and r["auf"] and not self.hand_bis(r["id"], jetzt) and not self.hitze.immer(r, s):
                gleich = self.hitze.klar.get((r["id"], False), 0)
                for n, m in self.hitze.sonne(r, *tag, h):                      # angesagt ist nur, wann die Sonne kommt, Wolken können es ändern
                    n = max(n, int(gleich)) + KLAR if n + KLAR <= jetzt and gleich else n + KLAR
                    if m > jetzt and (w or n > jetzt):
                        plan += [{"zeit": z, "art": "hitze", "ziel": y, "tag": ""} for z, y in ((n, r["schatten"]), (m, 0)) if not (y and w)]
                plan.sort(key=lambda x: x["zeit"])
            if a and not s["faehrt"]:
                s["faehrt"] = "runter" if a["runter"] else "hoch"
            t = {n: self.bedenken(r, s, z, u, jetzt) for n, z in (("hoch", 0), ("halb", r["schatten"]), ("zu", 100))}
            l.append({**{n: r[n] for n in ("id", "name", "raum", "seite", "etage", "tuer", "art", "grenze", "schatten", "kontakt", "morgens", "morgens_frei", "abends")}, "hand": self.hand_bis(r["id"], jetzt), "wartet": self.zeiten.wartet(r["id"], jetzt), "plan": plan, "hitze": r["hitze"], "waerme": r["waerme"], "raum_t": r["raum_t"], "innen": self.hitze.raum(r), "schattet": (w or {}).get("seit", 0), "sonne_bis": self.hitze.sonne_bis(r, jetzt, h) if o_ else 0, "warum": self.hitze.hindernis(r, s, u, jetzt, hz, h, sturm, not hz["an"]) if r["auf"] else "", "tag": self._tagesspur(r["id"], s, von.timestamp(), jetzt), "probe": bool(r["auf"]), "stand": s, "offen": self.offen(r), "fehlt": bool(r["fehlt"]),
                      "frage": {n: next((y["text"] for y in x if not y["hart"]), "") for n, x in t.items()}, "gesperrt": next((y["text"] for x in t.values() for y in x if y["hart"]), ""),
                      "verlauf": self.sp.alle("SELECT zeit, ziel, wer, grund, stand, text, art FROM fahrt WHERE platz=? ORDER BY id DESC LIMIT 8", f"r{r['id']}")})
        reihe = {x: n for n, x in enumerate((*SEITEN, -1))}
        mk = []
        for p in self.k.markise.besetzt():
            e, s = self.k.markise.e(p), self.k.markise.stand(p)
            mk.append({"platz": p, "name": self.k.markise._geraet(p)["name"], "seite": self.seite_von(e["richtung"]) if e["richtung"] >= 0 else -1, "pos": s["pos"] if s["pos"] is not None else 100 if s["drin"] is False else 0, "da": s["da"], "probe": bool(e["raus"])})
        o, t = self.k.verb.ort, self.zeiten.tag(jetzt)
        z = {**self.zeiten.lies(), "frei": self.zeiten.frei(t), "licht": {n: int(x) for n in ("hell", "auf", "unter", "dunkel") if (x := self.zeiten.licht(t, n))}}
        ur = self.zeiten.urlaub()
        return {"urlaub": {**{n: ur[n] for n in ("an", "von", "bis", "streu")}, "jetzt": self.zeiten.verreist(t, ur), "vorbei": bool(ur["bis"]) and ur["bis"] < t.isoformat()}, "hitze": {**hz, "hoechst": hoch, "rueckblick": self.hitze.rueckblick(jetzt, hz["an"]), "sommertag": self.hitze.sommertag(jetzt, h) if o else []}, "zeiten": z, "liste": sorted(l, key=lambda x: (reihe.get(x["seite"], 9), x["etage"], x["name"].lower())), "haus": h, "sonne": sonne, "markisen": mk, "sturm": sturm, "frost": self.frost(u, jetzt), "temp": self.temp(u), "wolken": u.get("wolken"), "wind": u["wind"],
                "wetter": u["vorhersage"], "ort": {"lat": o["lat"], "lon": o["lon"]} if o else None, "von": int(von.timestamp()), "bis": int(bis.timestamp()), "solar": bool(self.k.module.belegt("energie").get("solar"))}
