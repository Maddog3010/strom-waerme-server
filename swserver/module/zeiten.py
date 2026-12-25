"""Morgens öffnen, abends schließen: wann heute für welchen Rollladen, und was schon erledigt ist.

Hier wird nur gerechnet und gemerkt. Ob gefahren wird, entscheidet der Takt in rollo.py: Hand, Frost, Tür und Wind gehen vor.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import secrets

from ..verbindungen.dienst import Stoerung
from .energie import sonnenhoehe

VORGABE = {"an": False, "morgens": True, "morgens_art": "hell", "morgens_ab": "06:45", "morgens_frei": "08:30", "abends": True, "abends_art": "dunkel", "abends_ab": "16:00", "abends_bis": "22:00"}
URLAUB = {"an": False, "von": "", "bis": "", "streu": 30}
LICHT = {"hell": -3, "auf": -.8, "dunkel": -4, "unter": -.8}                  # Höhe der Sonne in Grad
FENSTER, GEDULD = 3600, 5 * 3600                                              # so lange holt er Verpasstes nach, und so lange wartet er auf eine offene Tür
UHR = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
LAND = {"01": "SH", "02": "HH", "03": "NI", "04": "HB", "05": "NW", "06": "HE", "07": "RP", "08": "BW", "09": "BY", "10": "SL", "11": "BE", "12": "BB", "13": "MV", "14": "SN", "15": "ST", "16": "TH"}
NORD = {"SH", "HH", "NI", "HB", "BB", "MV", "SN", "ST", "TH"}


def ostern(j: int) -> dt.date:
    a, b, c = j % 19, j // 100, j % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return dt.date(j, f // 31, f % 31 + 1)


def feiertag(t: dt.date, land: str = "") -> str:
    """Gesetzliche Feiertage. Was nur in einzelnen Gemeinden gilt, zählt nicht."""
    fest = {(1, 1): "Neujahr", (5, 1): "Tag der Arbeit", (10, 3): "Tag der Deutschen Einheit", (12, 25): "1. Weihnachtsfeiertag", (12, 26): "2. Weihnachtsfeiertag"}
    fest |= {(1, 6): "Heilige Drei Könige"} if land in ("BW", "BY", "ST") else {}
    fest |= {(3, 8): "Frauentag"} if land in ("BE", "MV") else {}
    fest |= {(8, 15): "Mariä Himmelfahrt"} if land == "SL" else {}
    fest |= {(9, 20): "Weltkindertag"} if land == "TH" else {}
    fest |= {(10, 31): "Reformationstag"} if land in NORD else {}
    fest |= {(11, 1): "Allerheiligen"} if land in ("BW", "BY", "NW", "RP", "SL") else {}
    beweglich = {-2: "Karfreitag", 1: "Ostermontag", 39: "Christi Himmelfahrt", 50: "Pfingstmontag"} | ({0: "Ostersonntag", 49: "Pfingstsonntag"} if land == "BB" else {}) | ({60: "Fronleichnam"} if land in ("BW", "BY", "HE", "NW", "RP", "SL") else {})
    if land == "SN" and t.month == 11 and t == dt.date(t.year, 11, 23) - dt.timedelta(days=(dt.date(t.year, 11, 23).weekday() - 2) % 7 or 7):
        return "Buß- und Bettag"
    return fest.get((t.month, t.day)) or beweglich.get((t - ostern(t.year)).days, "")


class Zeiten:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.kalt = False                                                      # setzt der Takt: Heute Abend lohnt es, früher zu schließen
        self._licht: dict[tuple, float | None] = {}

    # ---- Einstellungen
    def lies(self) -> dict:
        return {**VORGABE, **(self.sp.wert("rollo.zeiten") or {})}

    def setze(self, d: dict, wer: str) -> None:
        z = self.lies()
        neu = {n: d[n] for n in VORGABE if n in d}
        for n, v in neu.items():
            gut = isinstance(v, bool) if n in ("an", "morgens", "abends") else v in {"morgens_art": ("hell", "auf", "uhr"), "abends_art": ("dunkel", "unter", "uhr")}[n] if n.endswith("_art") else isinstance(v, str) and bool(UHR.fullmatch(v))
            if not gut:
                raise Stoerung("Diese Einstellung geht nicht.")
        x = {**z, **neu}
        if x["abends_art"] != "uhr" and x["abends_ab"] > x["abends_bis"]:
            raise Stoerung("„Nicht vor“ muss abends früher sein als „spätestens“.")
        if x["an"] and not z["an"] and d.get("allein") is not True:
            raise Stoerung("Schalte zuerst die Zeiten ab, nach denen deine Rollläden bisher fahren.")
        self.sp.setze("rollo.zeiten", x)
        self.vergangenes_zaehlt_nicht()
        if x["an"] != z["an"]:
            self.k.p.schreib(wer, "rollo", "Der Server fährt die Rollläden morgens und abends" if x["an"] else "Keine Zeiten für die Rollläden mehr", "")

    # ---- Urlaub
    def urlaub(self) -> dict:
        return {**URLAUB, **(self.sp.wert("rollo.urlaub") or {})}

    def verreist(self, t: dt.date, u: dict | None = None) -> bool:
        u = u or self.urlaub()
        return bool(u["an"] and u["von"] <= t.isoformat() <= u["bis"])

    def setze_urlaub(self, d: dict, wer: str) -> None:
        u = self.urlaub()
        x = {**u, **{n: d[n] for n in URLAUB if n in d}}
        try:
            von, bis = dt.date.fromisoformat(x["von"]), dt.date.fromisoformat(x["bis"])
        except (TypeError, ValueError) as err:
            raise Stoerung("Wähle den ersten und den letzten Tag.") from err
        if not isinstance(x["an"], bool) or type(x["streu"]) is not int or x["streu"] not in (15, 30, 45, 60):
            raise Stoerung("Diese Einstellung geht nicht.")
        if bis < von or (bis - von).days > 180:
            raise Stoerung("Der letzte Tag muss nach dem ersten liegen, höchstens ein halbes Jahr später.")
        if x["an"] and bis < self.tag(self.k.rollos.jetzt()):
            raise Stoerung("Der letzte Tag ist schon vorbei.")
        if x["an"] and not self.lies()["an"]:
            raise Stoerung("Schalte zuerst „Morgens und abends“ ein. Im Urlaub fährt der Server nach diesen Zeiten, nur unregelmäßig.")
        self.sp.setze("rollo.urlaub", {**x, "von": von.isoformat(), "bis": bis.isoformat(), "salz": u.get("salz") or secrets.token_hex(8)})
        self.vergangenes_zaehlt_nicht()
        if x["an"] != u["an"]:
            self.k.p.schreib(wer, "rollo", "Urlaub: Die Rollläden fahren unregelmäßig" if x["an"] else "Urlaub beendet", "")

    def _streue(self, i: int, x: dict, u: dict) -> dict:
        """Jeder Rollladen, jeder Tag anders, aber den ganzen Tag gleich: sonst spränge der Plan bei jedem Blick."""
        z = int.from_bytes(hashlib.sha256(f"{u.get('salz')}|{i}|{x['tag']}|{x['art']}".encode()).digest()[:4]) / 2 ** 32
        return {**x, "zeit": x["zeit"] + int((z if x["art"] == "morgens" else z - .5) * u["streu"] * 60)}      # morgens nie früher als sonst

    @staticmethod
    def pruefe(v: object) -> bool:
        return isinstance(v, str) and (v in ("", "nie") or bool(UHR.fullmatch(v)))

    # ---- Rechnen
    def frei(self, t: dt.date) -> str:
        """Warum heute ausgeschlafen wird: Wochenende oder Feiertag."""
        o = self.k.verb.ort or {}
        return feiertag(t, LAND.get(str(o.get("kreisnr", ""))[:2], "")) or ("Wochenende" if t.weekday() > 4 else "")

    def _um(self, t: dt.date, uhr: str) -> float:
        return dt.datetime.combine(t, dt.time.fromisoformat(uhr), self.k.e.zone).timestamp()

    def licht(self, t: dt.date, art: str) -> float | None:
        """Wann die Sonne an diesem Tag durch die Höhe geht: morgens nach oben, abends nach unten."""
        o = self.k.verb.ort
        if not o:
            return None
        n = (t, art, o["lat"], o["lon"])
        if n not in self._licht:
            von, hoch, morgens = self._um(t, "00:00"), LICHT[art], art in ("hell", "auf")
            r = None
            for m in range(0, 720) if morgens else range(1439, 719, -1):
                if sonnenhoehe(o["lat"], o["lon"], von + m * 60) >= hoch:
                    r = von + (m if morgens else m + 1) * 60
                    break
            if len(self._licht) > 40:
                self._licht.clear()
            self._licht[n] = r
        return self._licht[n]

    def ereignisse(self, r: dict, t: dt.date) -> list[dict]:
        z = self.lies()
        if not z["an"] or not r["auf"]:
            return []
        l, frei = [], self.frei(t)
        eigen = r["morgens_frei"] if frei else r["morgens"]
        if eigen != "nie" and (eigen or z["morgens"]):
            grenze = self._um(t, z["morgens_frei"] if frei else z["morgens_ab"])
            hell = self.licht(t, z["morgens_art"]) if z["morgens_art"] != "uhr" else None
            l.append({"zeit": int(self._um(t, eigen) if eigen else max(grenze, hell or 0)), "art": "morgens", "ziel": 0, "tag": t.isoformat()})
        if r["abends"] != "nie" and (r["abends"] or z["abends"]) and not (r["tuer"] and not r["kontakt"]):
            bis = self._um(t, z["abends_bis"])
            dunkel = self.licht(t, "unter" if self.kalt and z["abends_art"] == "dunkel" and t == self.tag(self.k.rollos.jetzt()) else z["abends_art"]) if z["abends_art"] != "uhr" else None
            zeit = self._um(t, r["abends"]) if r["abends"] else bis if dunkel is None else min(bis, max(dunkel, self._um(t, z["abends_ab"])))
            l.append({"zeit": int(zeit), "art": "abends", "ziel": 100, "tag": t.isoformat()})
        u = self.urlaub()
        return [self._streue(r["id"], x, u) for x in l] if self.verreist(t, u) else l

    # ---- Merken
    def getan(self, i: int, x: dict) -> None:
        self.sp.setze(f"rollo.plan.{i}", {**(self.sp.wert(f"rollo.plan.{i}") or {}), x["art"]: x["tag"]})
        if self.sp.wert(f"rollo.wartet.{i}"):
            self.sp.setze(f"rollo.wartet.{i}", None)

    def warte(self, i: int, x: dict, grund: str) -> bool:
        neu = {"art": x["art"], "tag": x["tag"], "grund": grund}
        if self.sp.wert(f"rollo.wartet.{i}") == neu:
            return False
        self.sp.setze(f"rollo.wartet.{i}", neu)
        return True

    def wartet(self, i: int, jetzt: float) -> str:
        w = self.sp.wert(f"rollo.wartet.{i}")
        return w["grund"] if w and jetzt - self._um(dt.date.fromisoformat(w["tag"]), "00:00") < 86400 + GEDULD else ""

    def tag(self, jetzt: float) -> dt.date:
        return dt.datetime.fromtimestamp(jetzt, self.k.e.zone).date()

    def faellig(self, r: dict, jetzt: float) -> dict | None:
        t, da, w = self.tag(jetzt), self.sp.wert(f"rollo.plan.{r['id']}") or {}, self.sp.wert(f"rollo.wartet.{r['id']}") or {}
        l = [x for d in (t - dt.timedelta(days=1), t) for x in self.ereignisse(r, d) if x["zeit"] <= jetzt]
        x = max(l, key=lambda x: x["zeit"], default=None)                      # nur das letzte zählt, sonst führe er morgens noch vom Abend
        if not x or da.get(x["art"]) == x["tag"]:
            return None
        return x if jetzt < x["zeit"] + (GEDULD if (w.get("art"), w.get("tag")) == (x["art"], x["tag"]) else FENSTER) else None

    def vergangenes_zaehlt_nicht(self, nur: int = 0) -> None:
        """Nach jeder Änderung: Was heute schon vorbei wäre, holt er nicht nach."""
        jetzt = self.k.rollos.jetzt()
        for r in self.k.rollos.alle():
            if not nur or r["id"] == nur:
                for d in (self.tag(jetzt) - dt.timedelta(days=1), self.tag(jetzt)):
                    for x in self.ereignisse(r, d):
                        if x["zeit"] <= jetzt:
                            self.getan(r["id"], x)

    def kommt(self, r: dict, jetzt: float) -> list[dict]:
        """Was heute und morgen noch ansteht."""
        t, hand = self.tag(jetzt), self.sp.wert(f"rollo.hand.{r['id']}") or 0
        return [x for d in (t, t + dt.timedelta(days=1)) for x in self.ereignisse(r, d) if x["zeit"] > max(jetzt, hand)]
