"""Die Meldestelle: Nur hier entscheidet sich, wer wann eine Meldung bekommt.

Aus jeder Gefahr wird ein Vorgang. Er meldet sich höchstens einmal je Stufe. Ab Stufe 3 erinnert er alle 15 Minuten,
höchstens dreimal, bis jemand „Verstanden“ tippt. Im leisen Betrieb steht alles nur in der Liste.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import time

from ..verbindungen.dienst import Stoerung

LOG = logging.getLogger("stromwaerme.melden")
VORLAUF = 12 * 3600          # so früh gibt es eine Vorwarnung
NACHSICHT = 2 * 3600         # so lange gehört eine verschobene Vorhersage noch zum selben Vorgang
WIEDER, WIEDER_MAX = 900, 3
VERSUCHE_BIS = 1800          # so lange wird eine nicht zugestellte Meldung erneut versucht
AUSFALL = 2 * 3600
WETTER = {  # Titel, Vorgabe, kleinster, größter Wert, Schritt, Einheit, Satz
    "sturm": ("Böen", 40, 20, 120, 5, "km/h", "werden Böen ab {} km/h erwartet"), "regen": ("Regen", None, 0, 0, 1, "", "wird Regen erwartet"),
    "frost": ("Frost", 0, -10, 5, 1, "°C", "werden {} °C oder weniger erwartet"), "hitze": ("Hitze", 28, 20, 40, 1, "°C", "werden {} °C oder mehr erwartet")}


def in_ruhe(von: str, bis: str, x: dt.datetime) -> bool:
    j = x.strftime("%H:%M")
    return von <= j < bis if von <= bis else j >= von or j < bis


class Meldestelle:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.probe: dict | None = None
        self.sendet: set[tuple[int, int]] = set()

    # ---- Zustand
    @property
    def vorgaenge(self) -> list[dict]:
        return self.sp.wert("melden.vorgaenge") or []

    def _merke(self, v: list[dict]) -> None:
        self.sp.setze("melden.vorgaenge", v)

    def empfaenger(self) -> list[dict]:
        return self.sp.alle("SELECT * FROM empfaenger ORDER BY name COLLATE NOCASE")

    def erinnerungen(self) -> list[dict]:
        return self.sp.alle("SELECT * FROM erinnerung ORDER BY id")

    @property
    def stumm_bis(self) -> int:
        b = self.sp.wert("melden.stumm") or 0
        return b if b > time.time() else 0

    def still(self, jetzt: float) -> str:
        """Warum gerade nur Unwetter gemeldet werden. Leer heißt: Es darf gemeldet werden."""
        if (self.sp.wert("melden.stumm") or 0) > jetzt:
            return "stumm"
        e = self.k.e
        return "ruhe" if e["m_ruhe_an"] and in_ruhe(e["m_ruhe_von"], e["m_ruhe_bis"], dt.datetime.fromtimestamp(jetzt, e.zone)) else ""

    def _uhr(self, t: float, jetzt: float) -> str:
        from .wetter import _uhr
        return _uhr(self.k, t, jetzt)

    # ---- Der Takt: kommt alle 20 Sekunden vom Wächter
    def schritt(self, lage: dict, jetzt: float) -> None:
        v, still = self.vorgaenge, self.still(jetzt)
        vorher, leise = json.dumps(v), bool(self.k.e["m_leise"])
        if self.sp.wert("melden.war_leise") and not leise:              # frisch laut geschaltet: Was jetzt gilt, kommt gleich noch einmal
            for x in v:
                x.update(gemeldet=0, wieder=0)
            self.sp.tu("UPDATE erinnerung SET gemeldet=0")
        if bool(self.sp.wert("melden.war_leise")) != leise:
            self.sp.setze("melden.war_leise", leise)
        self._gefahren(v, lage, jetzt, still)
        if (neu := json.dumps(v)) != vorher:
            self._merke(v)
        self._regen(lage, jetzt, still)
        self._erinnere(lage, jetzt, still)
        self._ausfall(lage, jetzt, still)
        self._nachversuch(jetzt)
        if self.probe and self.probe["bis"] < jetzt:
            self.probe = None
            self.k.melde("melden")
        if neu != vorher:
            self.k.melde("melden")

    def _punkte(self, lage: dict) -> list[dict]:
        r = [{"schl": g["art"] or "a:" + g["titel"], "genau": False, "titel": g["spaeter"]["titel"] if g.get("spaeter") else g["titel"], "ab": g["ab"], "bis": g["bis"], "voll": g["spaeter"]["ab"] if g.get("spaeter") else g["ab"], "stufe": g["stufe"], "jetzt": g["jetzt"], "laeuft": g["laeuft"], "weil": g["gruende"][0] if g["gruende"] else "",
              "rat": next((a["rat"] for a in g["amtlich"] if a["rat"]), ""), "nina": False} for g in lage["gefahren"]]
        t = time.time()
        return r + [{"schl": "n:" + m["id"], "genau": True, "titel": m["titel"], "ab": m["ab"], "bis": m["bis"], "voll": m["ab"], "stufe": m["stufe"], "jetzt": m["stufe"] if m["ab"] <= t else 0, "laeuft": m["ab"] <= t, "weil": m["text"][:240], "rat": m["rat"], "nina": True} for m in lage["meldungen"] if m["hier"] is not False]

    def _gefahren(self, v: list[dict], lage: dict, jetzt: float, still: str) -> None:
        gesehen, vorher = set(), [dict(x) for x in v]
        passt = lambda x, g, ende: x["schl"] == g["schl"] and (g["genau"] or (g["ab"] <= (x["bis"] or x["zuletzt"]) + NACHSICHT and ende >= x["ab"] - NACHSICHT))  # noqa: E731
        for g in self._punkte(lage):
            if not g["laeuft"] and g["ab"] > jetzt + VORLAUF:
                continue
            ende = g["bis"] or max(jetzt, g["ab"]) + 1800
            x = next((x for x in v if x["nr"] not in gesehen and passt(x, g, ende)), None)
            if not x:
                teil = next((x for x in vorher if passt(x, g, ende)), {})   # zerfällt eine Gefahr in zwei, gilt das Gemeldete für beide
                x = {"nr": int(self.sp.wert("melden.nr") or 0) + 1, "schl": g["schl"], "gemeldet": teil.get("gemeldet", 0), "ok": teil.get("ok", 0), "wieder": 0, "wann": 0, "nina": g["nina"], "da": False}
                self.sp.setze("melden.nr", x["nr"])
                v.append(x)
            gesehen.add(x["nr"])
            if x.pop("vorbei", None) and x.pop("entwarnt", None):
                x["gemeldet"] = 0                                       # nach einer Entwarnung zählt es wieder als neu
            x.update(titel=g["titel"], ab=g["ab"], bis=g["bis"], voll=g["voll"], stufe=g["stufe"], jetzt=g["jetzt"], da=True, wartet="")
            if jetzt - x.get("zuletzt", 0) >= 300:                       # nicht alle 20 Sekunden auf die Platte schreiben
                x["zuletzt"] = int(jetzt)
            if still and g["stufe"] < 3:
                if g["stufe"] > x["gemeldet"]:
                    x["wartet"] = still                                 # kommt danach, falls die Gefahr dann noch besteht
                continue
            if g["stufe"] > x["gemeldet"]:
                x.update(gemeldet=g["stufe"], wann=int(jetzt), wieder=0)
                self._sende("nina" if g["nina"] else "gefahr", g["stufe"], g["titel"] + ("" if g["nina"] else f", Stufe {g['stufe']}"), self._text(g, jetzt), g["weil"], jetzt, x["nr"])
            elif not self.k.e["m_leise"] and g["stufe"] >= 3 and x["ok"] < g["stufe"] and x["wieder"] < WIEDER_MAX and jetzt - x["wann"] >= WIEDER and g["voll"] - jetzt < 3600:
                x.update(wieder=x["wieder"] + 1, wann=int(jetzt))
                self._sende("wieder", g["stufe"], f"{g['titel']}, Stufe {g['stufe']}", self._text(g, jetzt), "noch niemand hat „Verstanden“ getippt", jetzt, x["nr"])
        for x in list(v):
            if x["nr"] in gesehen:
                continue
            x.update(da=False, jetzt=0, wartet="")
            if x["gemeldet"] and not x["nina"] and not x.get("vorbei") and jetzt - x["zuletzt"] >= 1800:
                x["vorbei"] = True
                if not still:
                    x["entwarnt"] = bool(self._sende("ende", 1, f"Vorbei: {x['titel']}", "Es gilt keine Warnung mehr dafür." if x["ab"] <= x["zuletzt"] else "Die Warnung wurde zurückgenommen.", "seit 30 Minuten ruhig", jetzt, x["nr"]))
            if jetzt - x["zuletzt"] > NACHSICHT and (x["bis"] or 0) + NACHSICHT < jetzt or jetzt - x["zuletzt"] > 86400:
                v.remove(x)

    def _text(self, g: dict, jetzt: float) -> str:
        bis = f"bis {self._uhr(g['bis'], jetzt)}" if g["bis"] else ""
        zeit = (f"Ab {self._uhr(g['voll'], jetzt)}{', ' + bis if bis else ''}." if g["voll"] > jetzt else f"Jetzt{', ' + bis if bis else ''}." if g["laeuft"] else f"Ab {self._uhr(g['ab'], jetzt)}{', ' + bis if bis else ''}.") if not g["nina"] else ""
        return " ".join(x for x in (zeit, g["weil"] + ("" if g["weil"].endswith((".", "!", "?")) else ".") if g["weil"] else "", " ".join(g["rat"].split())[:200] if g["stufe"] >= 3 or g["nina"] else "") if x)

    def _regen(self, lage: dict, jetzt: float, still: str) -> None:
        r, eigen = lage["regen"], [x["wert"] for n in ("nass", "regenrate") if (x := lage["werte"].get(n)) and x["art"] == "eigen"]
        m = self.sp.wert("melden.regen") or {"nass": 0, "gemeldet": False, "trocken": 0}
        alt = dict(m)
        radar = bool(r) and (r["art"] == "jetzt" or (r["art"] == "kommt" and r["ab"] - jetzt <= 600))
        # Nasser Melder ohne Regen im Radar ist oft nur Tau. Ein trockener Melder vor Ort hat gegenüber dem Radar recht.
        regnet = any(eigen) if r is None else radar and (any(eigen) or r["art"] == "kommt") if eigen else radar
        if regnet:
            m["nass"], m["trocken"] = m["nass"] or int(jetzt), 0
            if not m["gemeldet"] and jetzt - m["nass"] >= 120 and not still:
                m["gemeldet"] = True
                dauer = "" if not r or r["offen"] else f", etwa {max(5, round((r['bis'] - max(jetzt, r['ab'])) / 300) * 5)} Minuten lang"
                self._sende("regen", 1, "Regen", ("Dein Melder ist nass." if not r else f"Es fängt an zu regnen, {r['staerke']}{dauer}." if r["art"] == "jetzt" else f"Regen ab {self._uhr(r['ab'], jetzt)}, {r['staerke']}{dauer}."), "Melder" if not r else "Melder und Radar" if any(eigen) else "Radar", jetzt)
        else:
            m["nass"], m["trocken"] = 0, m["trocken"] or int(jetzt)
            if jetzt - m["trocken"] >= 3600:
                m["gemeldet"] = False
        if m != alt:
            self.sp.setze("melden.regen", m)

    # ---- Erinnerungen
    def faellig(self, e: dict, lage: dict, jetzt: float) -> float | None:
        """Wann die Bedingung eintritt, oder None. Kurz vor der Ruhezeit schaut der Server bis zu ihrem Ende voraus."""
        weit = e["vorlauf"] * 60
        k = self.k.e
        if k["m_ruhe_an"]:
            x = dt.datetime.fromtimestamp(jetzt, k.zone)
            if in_ruhe(k["m_ruhe_von"], k["m_ruhe_bis"], x + dt.timedelta(minutes=e["vorlauf"])) and not in_ruhe(k["m_ruhe_von"], k["m_ruhe_bis"], x):
                h, m = map(int, k["m_ruhe_bis"].split(":"))
                ende = x.replace(hour=h, minute=m, second=0)
                weit = max(weit, ((ende if ende > x else ende + dt.timedelta(days=1)) - x).total_seconds() + e["vorlauf"] * 60)
        g = e["grenze"]
        w = lage["werte"]
        jetzt_wert = {"sturm": "boeen", "frost": "temp", "hitze": "temp"}.get(e["art"])
        if e["art"] == "regen":
            if (r := lage["regen"]) and r["art"] in ("jetzt", "kommt") and r["ab"] - jetzt <= weit:
                return max(jetzt, r["ab"])
        elif jetzt_wert in w and w[jetzt_wert]["art"] == "eigen" and (w[jetzt_wert]["wert"] <= g if e["art"] == "frost" else w[jetzt_wert]["wert"] >= g):
            return jetzt
        for s in lage["stunden"]:
            ab = s["zeit"] - (3600 if e["art"] in ("sturm", "regen") else 0)
            if s["zeit"] <= jetzt or ab > jetzt + weit:
                continue
            if e["art"] == "regen" and lage["regen"] and s["zeit"] <= jetzt + 7200:
                continue                                                # die ersten zwei Stunden weiß das Radar besser
            v = {"sturm": s["boeen"], "regen": s["regen"], "frost": s["temp"], "hitze": s["temp"]}[e["art"]]
            if v is not None and (v >= .3 if e["art"] == "regen" else v <= g if e["art"] == "frost" else v >= g):
                return max(jetzt, ab)
        return None

    def _erinnere(self, lage: dict, jetzt: float, still: str) -> None:
        for e in self.erinnerungen():
            if not e["an"]:
                continue
            wann = self.faellig(e, lage, jetzt)
            if wann is None:
                if e["gemeldet"] and jetzt - e["zuletzt"] > 3 * 3600:
                    self.sp.tu("UPDATE erinnerung SET gemeldet=0 WHERE id=?", e["id"])
                continue
            if e["gemeldet"]:
                if jetzt - e["zuletzt"] > 600:
                    self.sp.tu("UPDATE erinnerung SET zuletzt=? WHERE id=?", int(jetzt), e["id"])
                continue
            if still:
                continue
            self.sp.tu("UPDATE erinnerung SET gemeldet=1, zuletzt=? WHERE id=?", int(jetzt), e["id"])
            satz = WETTER[e["art"]][6].format(str(e["grenze"]).replace("-", "−"))
            text = f"Am besten gleich. Es {satz}." if wann - jetzt < 600 else f"Bitte bis {self._uhr(wann, jetzt)}. Danach {satz}."
            self._sende("erinnerung", 1, e["text"], text, satz, jetzt)

    def _ausfall(self, lage: dict, jetzt: float, still: str) -> None:
        q = lage["quellen"][0]
        weg = bool(q["fehler"]) and q["zeit"] and jetzt - q["zeit"] > AUSFALL
        war = self.sp.wert("melden.ausfall")
        if weg and not war and not still:
            self.sp.setze("melden.ausfall", True)
            self._sende("ausfall", 1, "Warnungen können fehlen", "Der DWD antwortet seit zwei Stunden nicht. Schau solange auf dwd.de nach.", "keine Antwort vom DWD", jetzt)
        elif war and q["frisch"]:
            self.sp.setze("melden.ausfall", False)

    # ---- Senden
    def _will(self, e: dict, art: str, stufe: int) -> bool:
        if not e["an"]:
            return False
        return {"gefahr": stufe >= e["ab"], "wieder": stufe >= e["ab"], "nina": bool(e["nina"]), "regen": bool(e["regen"]), "ende": bool(e["ende"]), "erinnerung": bool(e["erinnern"]), "strom": bool(e["strom"]), "markise": bool(e["markise"]), "rollo": e["rollo"] >= 1, "rollofahrt": e["rollo"] == 2}.get(art, True)

    def _sende(self, art: str, stufe: int, titel: str, text: str, weil: str, jetzt: float, nr: int = 0) -> int:
        wer = [e for e in self.empfaenger() if self._will(e, art, stufe)]
        if art == "ende":                                             # nur, wer die Warnung auch bekommen hat
            da = {int(i) for m in self.sp.alle("SELECT an FROM meldung WHERE vorgang=? AND art IN ('gefahr','wieder')", nr) for i in json.loads(m["an"])}
            wer = [e for e in wer if e["id"] in da]
        if not wer and art == "rollofahrt":
            return 0
        if not wer and art in ("regen", "ende", "erinnerung", "ausfall", "strom", "markise", "rollo") and self.empfaenger():
            return 0
        leise = bool(self.k.e["m_leise"])
        an = {str(e["id"]): {"name": e["name"], "stand": "leise" if leise else "offen", "text": ""} for e in wer}
        i = self.sp.tu("INSERT INTO meldung(zeit, art, stufe, titel, text, weil, an, vorgang, leise) VALUES(?,?,?,?,?,?,?,?,?)", int(jetzt), art, stufe, titel, text, weil, json.dumps(an), nr, int(leise)).lastrowid
        self.sp.tu("DELETE FROM meldung WHERE zeit<?", int(jetzt) - 90 * 86400)
        self.k.p.schreib("Server", "meldung", f"{'Hätte gemeldet' if leise else 'Gemeldet'}: {'Erinnerung' if art == 'erinnerung' else 'Rollläden' if art.startswith('rollo') else titel}", titel if art == "erinnerung" or art.startswith("rollo") else weil)
        if not leise:
            self._los(i)
        self.k.melde("melden")
        return i

    def _los(self, i: int) -> None:
        m = self.sp.eine("SELECT * FROM meldung WHERE id=?", i)
        for e, x in json.loads(m["an"]).items():
            if x["stand"] == "offen" and (i, int(e)) not in self.sendet:
                self.sendet.add((i, int(e)))
                self.k.starte(self._schick(i, int(e)))

    async def _schick(self, i: int, eid: int) -> None:
        stand, text = "ok", ""
        try:
            e, m = self.sp.eine("SELECT * FROM empfaenger WHERE id=?", eid), self.sp.eine("SELECT * FROM meldung WHERE id=?", i)
            if not e or not m:
                return
            await self._an_handy(e, m["titel"], m["text"], m["stufe"], m["art"], m["vorgang"], f"sw-m{i}" if m["art"] in ("erinnerung", "strom", "markise", "rollo") else "")
        except Stoerung as err:
            stand, text = "offen", str(err)
        except Exception:  # noqa: BLE001 – ein Handy darf die anderen nicht aufhalten
            LOG.exception("Meldung nicht zugestellt")
            stand, text = "offen", "unerwarteter Fehler"
        finally:
            self.sendet.discard((i, eid))
        m = self.sp.eine("SELECT an FROM meldung WHERE id=?", i)
        if m:
            an = json.loads(m["an"])
            an[str(eid)].update(stand=stand, text=text)
            self.sp.tu("UPDATE meldung SET an=? WHERE id=?", json.dumps(an), i)
            self.k.melde("melden")

    def _nachversuch(self, jetzt: float) -> None:
        for m in self.sp.alle("SELECT id, zeit, an FROM meldung WHERE leise=0 AND zeit>? AND an LIKE '%\"offen\"%'", int(jetzt) - 86400):
            if jetzt - m["zeit"] > VERSUCHE_BIS:
                an = {e: {**x, "stand": "fehlt" if x["stand"] == "offen" else x["stand"]} for e, x in json.loads(m["an"]).items()}
                self.sp.tu("UPDATE meldung SET an=? WHERE id=?", json.dumps(an), m["id"])
            elif jetzt - m["zeit"] > 15:
                self._los(m["id"])

    async def _an_handy(self, e: dict, titel: str, text: str, stufe: int, art: str, nr: int, marke: str = "") -> None:
        ha = self.k.verb.ha
        if not ha or not ha.leitung:
            raise Stoerung("Home Assistant ist gerade nicht verbunden.")
        ernst = stufe >= 3 and art in ("gefahr", "wieder", "nina", "probe")
        d: dict = {"tag": marke or f"sw-{nr}" if marke or nr else f"sw-{art}", "group": "strom-waerme", "channel": "Unwetter" if ernst else "Strom und Wärme"}
        push: dict = {"interruption-level": "time-sensitive" if stufe >= 2 or ernst else "active"}
        if ernst:
            d.update(ttl=0, priority="high", importance="high")
            if e["kritisch"]:
                push = {"sound": {"name": "default", "critical": 1, "volume": 1.0}, "interruption-level": "critical"}
        d["push"] = push
        if a := self.sp.wert("melden.adresse"):
            ziel = a + {"strom": "/energie", "markise": "/markise", "rollo": "/beschattung", "rollofahrt": "/beschattung"}.get(art, "/wetter")
            d.update(url=ziel, clickAction=ziel)
        if nr and art in ("gefahr", "wieder", "nina") and ha.knoepfe:
            d["actions"] = [{"action": f"SW_OK_{nr}", "title": "Verstanden"}, {"action": "SW_STUMM", "title": "Heute stumm"}]
        await ha.sende(e["dienst"], {"title": titel, "message": text, "data": d})

    # ---- Bedienen
    def antwort(self, aktion: str) -> None:
        """Ein Knopf in der Handy-Meldung."""
        if m := re.fullmatch(r"SW_OK_(\d{1,9})", aktion):
            self.verstanden(int(m[1]), "Handy")
        elif aktion == "SW_STUMM":
            self.stumm(True, "Handy")

    def verstanden(self, nr: int, wer: str) -> None:
        if self.probe and nr == 0:
            self.probe = None
            self.k.melde("melden")
            return
        v = self.vorgaenge
        x = next((x for x in v if x["nr"] == nr), None)
        if not x or x["ok"] >= x["stufe"]:
            return
        x["ok"] = x["stufe"]
        self._merke(v)
        self.k.p.schreib(wer, "meldung", f"Verstanden: {x['titel']}")
        self.k.melde("melden")

    def stumm(self, an: bool, wer: str) -> None:
        x = dt.datetime.now(self.k.e.zone)
        morgen = (x + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        self.sp.setze("melden.stumm", int(morgen.timestamp()) if an else 0)
        self.k.p.schreib(wer, "meldung", "Heute stumm. Ab Stufe 3 meldet der Server trotzdem." if an else "Meldungen wieder an")
        self.k.melde("melden")

    def _aktuell(self, jetzt: float) -> list[dict]:
        return [x for x in self.vorgaenge if x.get("da") and jetzt - x["zuletzt"] < 900]

    def unruhig(self) -> str:
        """Eine Warnung, wegen der ein Update besser wartet: ab Stufe 2, jetzt oder in den nächsten zwei Stunden."""
        jetzt = time.time()
        return next((x["titel"] for x in self._aktuell(jetzt) if x["stufe"] >= 2 and x["voll"] - jetzt < 7200), "")

    def alarm(self) -> dict | None:
        """Was am Wandtablet den ganzen Bildschirm füllt."""
        if self.probe:
            return self.probe
        jetzt, ab = time.time(), self.k.e["m_tablet"]
        if not ab or self.k.e["m_leise"]:
            return None
        still = bool(self.still(jetzt))
        l = [x for x in self._aktuell(jetzt) if x["ok"] < x["stufe"] and (x["jetzt"] >= ab or (x["stufe"] >= ab and x["voll"] - jetzt < 3600)) and (x["stufe"] >= 3 or not still)]
        x = max(l, key=lambda x: (x["jetzt"], x["stufe"]), default=None)
        return {a: x[a] for a in ("nr", "titel", "stufe", "jetzt", "ab", "bis", "nina")} if x else None

    def kurz(self) -> dict:
        """Für Wetter und Wandtablet: was auf „Verstanden“ wartet."""
        return {"stumm": self.stumm_bis, "offen": [] if self.k.e["m_leise"] else [{"nr": x["nr"], "titel": x["titel"]} for x in self._aktuell(time.time()) if x["stufe"] >= 3 and x["gemeldet"] and x["ok"] < x["stufe"]]}

    async def test(self, eid: int) -> None:
        e = self.sp.eine("SELECT * FROM empfaenger WHERE id=?", eid)
        if not e:
            raise Stoerung("Dieses Handy gibt es nicht mehr.")
        await self._an_handy(e, "Strom & Wärme", "Das ist ein Test. Hier kommen deine Meldungen an.", 1, "test", 0)

    async def probealarm(self, stufe: int, wer: str) -> dict:
        self.probe = {"nr": 0, "titel": "Probealarm", "stufe": stufe, "jetzt": stufe, "ab": int(time.time()), "bis": 0, "nina": False, "probe": True} if self.k.e["m_tablet"] and stufe >= self.k.e["m_tablet"] else None
        if self.probe:
            self.probe["bis"] = int(time.time()) + 120
        self.k.p.schreib(wer, "meldung", f"Probealarm mit Stufe {stufe}")
        self.k.melde("melden")
        r = []
        for e in self.empfaenger():
            if e["an"] and stufe >= e["ab"]:
                try:
                    await self._an_handy(e, f"Probealarm, Stufe {stufe}", "Nur eine Probe. Es besteht keine Gefahr.", stufe, "probe", 0)
                    r.append({"name": e["name"], "ok": True, "text": ""})
                except Stoerung as err:
                    r.append({"name": e["name"], "ok": False, "text": str(err)})
            elif e["an"]:
                r.append({"name": e["name"], "ok": None, "text": f"will erst ab Stufe {e['ab']}"})
        return {"handys": r, "tablet": bool(self.probe)}

    # ---- Einrichten
    async def handys(self) -> list[dict]:
        ha = self.k.verb.ha
        if not ha:
            return []
        da = {e["dienst"] for e in self.empfaenger()}
        return [{**x, "da": x["dienst"] in da} for x in await ha.handys()]

    async def nimm(self, dienst: str, adresse: str, wer: str) -> int:
        x = next((x for x in await self.handys() if x["dienst"] == dienst), None)
        if not x:
            raise Stoerung("Dieses Handy gibt es in Home Assistant nicht.")
        if re.fullmatch(r"https?://[\w.\-\[\]:]{1,120}", adresse):
            self.sp.setze("melden.adresse", adresse)                   # so öffnet ein Tipp auf die Meldung den Server
        i = self.sp.tu("INSERT INTO empfaenger(dienst, name, angelegt) VALUES(?,?,?) ON CONFLICT(dienst) DO UPDATE SET name=excluded.name", dienst, x["name"], int(time.time())).lastrowid
        self.k.p.schreib(wer, "meldung", "Ein Handy bekommt jetzt Meldungen", x["name"])
        self.k.melde("melden")
        return self.sp.eine("SELECT id FROM empfaenger WHERE dienst=?", dienst)["id"] or i

    FELDER = {"ab": (1, 2, 3, 4), "nina": (0, 1), "regen": (0, 1), "ende": (0, 1), "erinnern": (0, 1), "strom": (0, 1), "markise": (0, 1), "rollo": (0, 1, 2), "kritisch": (0, 1), "an": (0, 1)}

    def aendere(self, eid: int, d: dict) -> None:
        if not self.sp.eine("SELECT 1 FROM empfaenger WHERE id=?", eid):
            raise Stoerung("Dieses Handy gibt es nicht mehr.")
        for n, v in d.items():
            if n not in self.FELDER or not isinstance(v, int) or int(v) not in self.FELDER[n]:
                raise Stoerung("Diese Einstellung geht nicht.")
        for n, v in d.items():
            self.sp.tu(f"UPDATE empfaenger SET {n}=? WHERE id=?", int(v), eid)      # n steht in FELDER
        self.k.melde("melden")

    def entferne(self, eid: int, wer: str) -> None:
        self.sp.tu("DELETE FROM empfaenger WHERE id=?", eid)
        self.k.p.schreib(wer, "meldung", "Ein Handy bekommt keine Meldungen mehr")
        self.k.melde("melden")

    def erinnerung(self, i: int, d: dict) -> None:
        """Anlegen (i = 0) oder ändern."""
        alt = self.sp.eine("SELECT * FROM erinnerung WHERE id=?", i) if i else {"text": "", "art": "sturm", "grenze": 40, "vorlauf": 60, "an": 1}
        if not alt:
            raise Stoerung("Diese Erinnerung gibt es nicht mehr.")
        x = {**alt, **{n: d[n] for n in ("text", "art", "grenze", "vorlauf", "an") if n in d}}
        if not isinstance(x["text"], str) or not 2 <= len(t := " ".join(x["text"].split())) <= 60:
            raise Stoerung("Der Text braucht zwischen 2 und 60 Zeichen.")
        if x["art"] not in WETTER or x["vorlauf"] not in (30, 60, 120, 180) or not isinstance(x["an"], int):
            raise Stoerung("Diese Einstellung geht nicht.")
        _, sonst, lo, hi, *_ = WETTER[x["art"]]
        if "art" in d and d["art"] != alt["art"] and "grenze" not in d:
            x["grenze"] = sonst or 0
        if not isinstance(x["grenze"], int) or isinstance(x["grenze"], bool) or (x["art"] != "regen" and not lo <= x["grenze"] <= hi):
            raise Stoerung("Diese Grenze geht nicht.")
        if i:
            self.sp.tu("UPDATE erinnerung SET text=?, art=?, grenze=?, vorlauf=?, an=?, gemeldet=0 WHERE id=?", t, x["art"], x["grenze"], x["vorlauf"], int(x["an"]), i)
        else:
            if len(self.erinnerungen()) >= 20:
                raise Stoerung("Mehr als 20 Erinnerungen gehen nicht.")
            self.sp.tu("INSERT INTO erinnerung(text, art, grenze, vorlauf) VALUES(?,?,?,?)", t, x["art"], x["grenze"], x["vorlauf"])
        self.k.melde("melden")

    def zeige(self) -> dict:
        ha, e, jetzt = self.k.verb.ha, self.k.e, time.time()
        l = self.sp.alle("SELECT * FROM meldung ORDER BY id DESC LIMIT 40")
        for m in l:
            m["an"] = list(json.loads(m["an"]).values())
        from . import wetter
        lage = wetter.lage(self.k)
        er = [{**x, "wann": (int(w) if (w := self.faellig(x, lage, jetzt)) else 0) if lage["bereit"] and x["an"] else 0} for x in self.erinnerungen()]
        return {"strom": self.k.stromwaechter.zeige(), "leise": e["m_leise"], "stumm": self.stumm_bis, "still": self.still(jetzt), "ruhe": {"an": e["m_ruhe_an"], "von": e["m_ruhe_von"], "bis": e["m_ruhe_bis"]}, "ab_tablet": e["m_tablet"], "empfaenger": self.empfaenger(), "erinnerungen": er, "wetter": WETTER,
                "letzte": l, "ha": {"da": bool(ha), "stand": ha.stand() if ha else None, "knoepfe": bool(ha and ha.knoepfe)}, "alarm": self.alarm(), "wartet": [{"titel": x["titel"], "warum": x["wartet"]} for x in self.vorgaenge if x.get("wartet")],
                "tablets": [{"name": b["name"], "offen": sum(1 for w in self.k.hoerer.values() if w == b["id"]), "zuletzt": b["zuletzt"], "verbunden": bool(b["sitzungen"])} for b in self.k.benutzer.liste() if b["rolle"] == "tablet"]}

