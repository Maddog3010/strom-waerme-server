"""Hitze draußen halten und Sonnenwärme nutzen.

An heißen Tagen geht nur die Seite herunter, auf die gerade die Sonne scheint, und nur bis zur Stellung „Schatten“. An kalten, sonnigen Tagen
öffnet er, was auf der Sonnenseite noch unten ist. Solange das nicht eingeschaltet ist, schreibt er nur auf, was er getan hätte.
"""
from __future__ import annotations

import datetime as dt

from ..verbindungen import arten
from ..verbindungen.dienst import Stoerung
from .markise import FAHRTEN, KLAR, LOHNT, TRUEB

VORGABE = {"an": False, "ab": 25, "innen": 22, "waerme": False, "kalt": 12, "daemmerung": False}
WERTE = {"ab": (20, 22, 24, 25, 26, 28, 30), "innen": (20, 21, 22, 23, 24, 25), "kalt": (5, 8, 10, 12, 15)}
KUEHL = 3                                                                     # ab dieser Kälte zählt abends schon der Sonnenuntergang
SOMMERTAG = (7, 15)
KEIN_RAUM = arten.re.compile(r"cpu|chip|batter|akku|gerät|device|board|prozessor|taupunkt|dew|vorlauf|rücklauf|flow|boiler|speicher|kühl|gefrier|fridge|freezer|außen|aussen|outdoor|soll|target", arten.re.I)


class Hitze:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.klar: dict[tuple, float] = {}
        self.trueb: dict[tuple, float] = {}

    # ---- Einstellungen
    def lies(self) -> dict:
        return {**VORGABE, **(self.sp.wert("rollo.hitze") or {})}

    def setze(self, d: dict, wer: str) -> None:
        h, neu = self.lies(), {n: d[n] for n in VORGABE if n in d}
        for n, v in neu.items():
            if (n in WERTE and (type(v) is not int or v not in WERTE[n])) or (n not in WERTE and not isinstance(v, bool)):
                raise Stoerung("Diese Einstellung geht nicht.")
        x = {**h, **neu}
        if ((x["an"] and not h["an"]) or (x["waerme"] and not h["waerme"])) and d.get("allein") is not True:
            raise Stoerung("Schalte zuerst die Regel ab, die deine Rollläden bisher bei Sonne fährt.")
        if "weit" in d:
            if type(d["weit"]) is not int or d["weit"] not in range(40, 96, 5):
                raise Stoerung("Diese Einstellung geht nicht.")
            for r in self.k.rollos.alle():
                self.k.rollos._merke(r["id"], schatten=d["weit"])
        self.sp.setze("rollo.hitze", x)
        for n, an, aus in (("an", "Der Server hält Hitze draußen", "Kein Hitzeschutz mehr"), ("waerme", "Der Server nutzt Sonnenwärme", "Sonnenwärme wird nicht mehr genutzt")):
            if x[n] != h[n]:
                self.k.p.schreib(wer, "rollo", an if x[n] else aus, "")

    # ---- Der Tag
    def hoechst(self, u: dict, jetzt: float) -> float | None:
        """Wie warm es heute wird: der höchste Wert aus Vorhersage und Messung, den er heute gesehen hat."""
        t = self.k.rollos.zeiten.tag(jetzt)
        ende = dt.datetime.combine(t + dt.timedelta(days=1), dt.time(), self.k.e.zone).timestamp()
        l = [x["temp"] for x in u["stunden"] if x["zeit"] <= ende and x.get("temp") is not None] + [x for x in (self.k.rollos.temp(u),) if x is not None]
        w = self.sp.wert("rollo.warm") or {}
        if w.get("tag") == t.isoformat():
            l.append(w["max"])
        if not l:
            return None
        neu = {"tag": t.isoformat(), "max": round(max(l), 1)}
        if neu != w:
            self.sp.setze("rollo.warm", neu)
        return neu["max"]

    def sonne(self, r: dict, von: float, bis: float, haus: dict) -> list[list[int]]:
        return self.k.markise.terrasse({"richtung": (r["seite"] + haus["dreh"]) % 360, "hoehe": haus["weg"][str(r["seite"])]}, von, bis) if r["seite"] >= 0 else []

    def sonne_bis(self, r: dict, jetzt: float, haus: dict) -> int:
        return next((b for a, b in self.sonne(r, *self.k.markise._heute(jetzt), haus) if a <= jetzt < b), 0)

    def raum(self, r: dict) -> float | None:
        x, ha = r["raum_t"], self.k.verb.ha
        if not x or not ha or not ha.leitung:
            return None
        e = next((e for e in ha.entitaeten(x["fremd"]) if e["e"] == x["e"] and e["id"] in ha.live), None)
        v = arten.wert(e)[0] if e else None
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def fuehler(self) -> list[dict]:
        r = []
        for b in self.k.rollos._ha().alles():
            l = [e for e in b["ent"] if e["bereich"] == "sensor" and e["klasse"] == "temperature" and e["rubrik"] != "diagnostic" and not KEIN_RAUM.search(f"{b['name']} {e['name']}")]
            r += [{"fremd": b["fremd"], "e": e["e"], "name": b["name"] if len(l) < 2 else f"{b['name']} {e['name']}", "raum": b["raum"]} for e in l]
        return sorted(r, key=lambda x: (x["raum"] == "", x["raum"].lower(), x["name"].lower()))

    # ---- Hitze
    def immer(self, r: dict, s: dict) -> str:
        """Was ihn an diesem Rollladen grundsätzlich hindert, egal wie das Wetter ist."""
        if not r["hitze"]:
            return "Für diesen Rollladen ausgeschaltet"
        if r["seite"] < 0:
            return "Wähle zuerst die Seite des Hauses"
        if r["tuer"] and not r["kontakt"]:
            return "Tür ohne Kontakt"
        return "" if s["stellung"] or not s["da"] else "Der Antrieb kennt nur ganz auf und ganz zu"

    def hindernis(self, r: dict, s: dict, u: dict, jetzt: float, h: dict, haus: dict, sturm: str, probe: bool) -> str:
        """Warum er gerade nicht herunterfährt. Leer heißt: Es passt alles."""
        ro = self.k.rollos
        if g := self.immer(r, s):
            return g
        if not self.k.verb.ort:
            return "Es fehlt dein Ort"
        m = self.hoechst(u, jetzt)
        if m is None or m < h["ab"]:
            return "Die Temperatur fehlt gerade" if m is None else f"Heute werden es höchstens {arten.schreib(m, '°C')}"
        if not (bis := self.sonne_bis(r, jetzt, haus)):
            return "Auf dieser Seite ist gerade keine Sonne"
        if bis - jetzt < LOHNT:
            return "Die Sonne ist gleich weg von dieser Seite"
        if self.k.markise._hell(u, jetzt, False) is False:
            return "Zu viele Wolken"
        if (t := self.raum(r)) is not None and t < h["innen"]:
            return f"Im Raum sind es erst {arten.schreib(t, '°C')}"
        if sturm:
            return sturm
        if g := ro._tuer(r):
            return g
        if r["art"] != "rollladen" and (g := ro.sturm(u, jetzt, r["grenze"])):
            return g
        tab, extra = ("probelauf", "") if probe else ("fahrt", " AND wer='Server'")
        if self.sp.eine(f"SELECT COUNT(*) n FROM {tab} WHERE platz=? AND zeit>=? AND art='hitze'{extra}", f"r{r['id']}", int(self.k.markise._heute(jetzt)[0]))["n"] >= FAHRTEN:
            return f"Er ist heute schon {FAHRTEN}-mal gefahren"
        return ""

    def wunsch(self, r: dict, s: dict, u: dict, jetzt: float, h: dict, haus: dict, sturm: str, zu: bool, probe: bool) -> tuple[int | None, str]:
        """Herunter, hoch oder nichts. zu heißt: Er hält hier gerade Hitze draußen."""
        n = (r["id"], probe)
        if not zu:
            self.trueb.pop(n, None)
            if g := self.hindernis(r, s, u, jetzt, h, haus, sturm, probe):
                self.klar.pop(n, None)
                return None, g
            if jetzt - self.klar.setdefault(n, jetzt) < KLAR:
                return None, "Die Sonne ist da. Er wartet zehn Minuten, ob es so bleibt"
            return r["schatten"], f"Hitzeschutz, heute bis {self.hoechst(u, jetzt):.0f} °C"
        self.klar.pop(n, None)
        if not self.sonne_bis(r, jetzt, haus):
            return 0, "Die Sonne ist weg von dieser Seite"
        if self.k.markise._hell(u, jetzt, True) is False:
            if jetzt - self.trueb.setdefault(n, jetzt) >= TRUEB:
                return 0, "Seit einer halben Stunde scheint die Sonne nicht mehr"
        else:
            self.trueb.pop(n, None)
        return None, ""

    # ---- Sonnenwärme
    def waermt(self, r: dict, s: dict, u: dict, jetzt: float, h: dict, haus: dict, frost: str) -> str:
        """Lohnt es sich, den Rollladen für die Sonne zu öffnen? Dann steht hier, warum."""
        m = self.hoechst(u, jetzt)
        if not r["waerme"] or r["seite"] < 0 or frost or m is None or m > h["kalt"]:
            return ""
        ro, bis = self.k.rollos, self.sonne_bis(r, jetzt, haus)
        t = ro.zeiten.tag(jetzt)
        frei, z = ro.zeiten.frei(t), ro.zeiten.lies()
        eigen = r["morgens_frei"] if frei else r["morgens"]
        if eigen == "nie" or jetzt < ro.zeiten._um(t, eigen or (z["morgens_frei"] if frei else z["morgens_ab"])):
            return ""                                                          # wer ausschlafen will, darf
        return f"Sonnenwärme, heute bis {m:.0f} °C" if bis - jetzt >= LOHNT and self.k.markise._hell(u, jetzt, False) else ""

    # ---- Aufschreiben, ohne zu fahren
    def schreibe(self, r: dict, s: dict, u: dict, jetzt: float, h: dict, haus: dict, sturm: str) -> None:
        zu = bool(self.sp.wert(f"rollo.lauf.{r['id']}"))
        ziel, warum = self.wunsch(r, s, u, jetzt, h, haus, sturm, zu, True)
        if ziel is None:
            return
        self.sp.tu("INSERT INTO probelauf(zeit, platz, ziel, grund, art) VALUES(?,?,?,?,'hitze')", int(jetzt), f"r{r['id']}", ziel, warum)
        self.sp.setze(f"rollo.lauf.{r['id']}", ziel > 0)
        self.k.melde("rollo")

    def rueckblick(self, jetzt: float, an: bool) -> list[dict]:
        """Die letzten Tage, an denen Hitzeschutz nötig war: was er getan hat oder getan hätte."""
        von, tage = int(jetzt) - 14 * 86400, {}
        tab, extra = ("fahrt", "AND wer='Server' AND stand NOT IN ('fehlt','abgebrochen')") if an else ("probelauf", "")
        for r in self.k.rollos.alle():
            for x in self.sp.alle(f"SELECT zeit, ziel, grund FROM {tab} WHERE platz=? AND zeit>=? AND art='hitze' {extra} ORDER BY id", f"r{r['id']}", von):
                l = tage.setdefault(self.k.rollos.zeiten.tag(x["zeit"]).isoformat(), {}).setdefault(r["id"], {"name": r["name"], "seite": r["seite"], "zeiten": [], "grund": x["grund"]})["zeiten"]
                if x["ziel"]:
                    l.append([x["zeit"], 0])
                elif l and not l[-1][1]:
                    l[-1][1] = x["zeit"]
        return [{"tag": t, "liste": [y for y in d.values() if y["zeiten"]]} for t, d in sorted(tage.items(), reverse=True)[:5] if any(y["zeiten"] for y in d.values())]

    def sommertag(self, jetzt: float, haus: dict) -> list[dict]:
        """So liefe ein klarer Tag im Juli. Nur aus dem Sonnenstand gerechnet, deshalb geht es auch im Winter."""
        t = self.k.rollos.zeiten.tag(jetzt)
        t = dt.date(t.year + (t > dt.date(t.year, *SOMMERTAG)), *SOMMERTAG)
        von, r = self.k.rollos.zeiten._um(t, "00:00"), {}
        for x in self.k.rollos.alle():
            if x["auf"] and not self.immer(x, self.k.rollos.stand(x)):
                for a, b in self.sonne(x, von, von + 86400, haus):
                    r.setdefault((x["seite"], a, b), []).append(x["name"])
        return [{"seite": s, "von": a, "bis": b, "namen": n} for (s, a, b), n in sorted(r.items(), key=lambda q: q[0][1])]
