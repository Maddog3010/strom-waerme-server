"""Der Wächter über den Strom. Er schaut alle 20 Sekunden hin und meldet vier Dinge, jedes höchstens einmal, bis es vorbei ist.

anlage: Es ist hell, aber das Dach liefert nichts · uebrig: Strom geht ungenutzt ins Netz
mehr: Das Haus braucht seit Stunden mehr als sonst um diese Zeit · quellen: Ein Zähler, die Solaranlage oder der Speicher schweigt
"""
from __future__ import annotations

import datetime as dt
import statistics
import time
from collections import deque

from .energie import VIERTEL, kw, sonnenhoehe

HELL, LANGE, STILL = 12, 2 * 3600, 3600                   # Grad über dem Horizont, Sekunden ohne Ertrag, Sekunden ohne Wert
FENSTER = 3                                               # so viele Stunden muss der Verbrauch hoch sein
TAGE, MINDESTENS = 28, 7                                  # Vergleich mit so vielen Tagen, darunter kein Urteil
ARTEN = ("anlage", "uebrig", "mehr", "quellen")


class Stromwaechter:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.stand: dict[str, dict] = self.sp.wert("strom.waechter") or {}
        self.netz: deque = deque(maxlen=60)               # (Zeit, Leistung am Netz)
        self._mehr: tuple[float, dict | None] = (0.0, None)

    # ---- Der Takt
    def schritt(self, jetzt: float | None = None) -> None:
        k, jetzt = self.k, jetzt or time.time()
        k.meldestelle._nachversuch(jetzt)                 # auch ohne Wetter sollen Meldungen ankommen
        j = k.energie.jetzt
        if not j or not k.energie._platz("zaehler"):
            if self.stand:
                self.stand = {}
                self.sp.setze("strom.waechter", {})
            return
        if jetzt - j["zeit"] > 90:
            return                                        # das Zählwerk steht, das zeigt der Fehler-Check
        vorher = {a: dict(x) for a, x in self.stand.items()}
        leise = bool(k.e["m_leise"])
        if self.sp.wert("strom.war_leise") and not leise:  # frisch laut geschaltet: Was jetzt gilt, kommt gleich noch einmal
            for x in self.stand.values():
                x["gemeldet"] = 0
        if bool(self.sp.wert("strom.war_leise")) != leise:
            self.sp.setze("strom.war_leise", leise)
        still = k.meldestelle.still(jetzt)
        for a, f in (("anlage", self._anlage), ("uebrig", self._uebrig), ("mehr", self._verbrauch), ("quellen", self._quellen)):
            if k.e["s_" + a]:
                f(j, jetzt, still)
            else:
                self.stand.pop(a, None)
        if self.stand != vorher:
            self.sp.setze("strom.waechter", self.stand)
            k.melde("werte")

    def _seit(self, art: str, trifft: bool, jetzt: float, nachsicht: float = 0) -> dict | None:
        """Merkt sich, seit wann etwas gilt. Kurze Unterbrechungen bis „nachsicht“ zählen nicht als vorbei."""
        x = self.stand.get(art)
        if x and jetzt - x["zuletzt"] > max(nachsicht, 900):
            x = self.stand.pop(art) and None              # der Server war länger aus, die Uhr beginnt neu
        if trifft:
            x = self.stand.setdefault(art, {"seit": int(jetzt), "zuletzt": int(jetzt), "gemeldet": 0, "text": ""})
            if jetzt - x["zuletzt"] >= 60:
                x["zuletzt"] = int(jetzt)
            return x
        if x and jetzt - x["zuletzt"] > nachsicht:
            self.stand.pop(art)
        return None

    def _melde(self, art: str, x: dict, titel: str, text: str, weil: str, jetzt: float, still: str) -> None:
        x["text"] = text
        if x["gemeldet"] or still:
            return                                        # nach der Ruhezeit kommt es, falls es dann noch gilt
        x["gemeldet"] = int(jetzt)
        self.k.meldestelle._sende("strom", 1, titel, text, weil, jetzt)

    # ---- Anlage liefert nichts
    def _hoehe(self, jetzt: float) -> float | None:
        o = self.k.verb.ort
        return sonnenhoehe(o["lat"], o["lon"], jetzt) if o else None

    def _wetter(self, jetzt: float) -> dict:
        d = self.k.verb.laufend.get("dwd")
        return min(d.stunden, key=lambda s: abs(s["zeit"] - jetzt), default={}) if d and d.stunden else {}

    def _anlage(self, j: dict, jetzt: float, still: str) -> None:
        h, w = self._hoehe(jetzt), self._wetter(jetzt)
        if not j["hat_solar"] or h is None or h < HELL or j["solar"] is None:
            self.stand.pop("anlage", None) if j["solar"] is not None or not j["hat_solar"] else None
            return
        wolken = w.get("wolken")
        trueb = h < 25 and (wolken is None or wolken >= 90)          # bei flacher Sonne und dichten Wolken schläft mancher Wechselrichter zu Recht
        x = self._seit("anlage", j["solar"] <= 5 and not trueb, jetzt, 600)
        if x and jetzt - x["seit"] >= LANGE:
            schnee = w.get("temp") is not None and w["temp"] <= 1
            self._melde("anlage", x, "Die Solaranlage liefert nichts", f"Es ist seit {stunden(jetzt - x['seit'])} hell, aber vom Dach kommt nichts. " + ("Vielleicht liegt Schnee auf den Modulen." if schnee else "Sieh nach dem Wechselrichter und den Sicherungen."), "Sonne steht hoch genug, Ertrag ist null", jetzt, still)

    # ---- Strom übrig
    def _uebrig(self, j: dict, jetzt: float, still: str) -> None:
        if j["netz"] is None:
            return
        self.netz.append((jetzt, j["netz"]))
        l = [w for t, w in self.netz if t > jetzt - 600]
        if not l or self.netz[0][0] > jetzt - 570:
            return                                        # erst zehn Minuten zusehen
        rest, grenze = -sum(l) / len(l), self.k.e["s_uebrig_watt"]
        alt = self.stand.get("uebrig")
        x = self._seit("uebrig", rest >= (grenze * .5 if alt else grenze), jetzt, 3600)      # eine Wolke beendet es nicht
        if x and rest < grenze:
            x["text"] = ""
        elif x:
            tag, n = self.sp.wert("strom.uebrig") or ["", 0]
            heute = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).date().isoformat()
            n = n if tag == heute else 0
            if not x["gemeldet"] and not still:
                if n >= 2:
                    x["gemeldet"] = int(jetzt)            # zweimal am Tag genügt
                else:
                    self.sp.setze("strom.uebrig", [heute, n + 1])
            self._melde("uebrig", x, "Strom übrig", f"Gerade sind {kw(rest)} übrig. {self.k.e['s_uebrig_text']}".strip(), f"im Schnitt von zehn Minuten über {kw(grenze)} ins Netz", jetzt, still)

    # ---- Ungewöhnlicher Verbrauch
    def _fenster(self, bis: float) -> list[float] | None:
        """Mittlere Leistung je Stunde in W, ohne die Verbraucher mit eigener Messung. None, wenn Werte fehlen."""
        von, r = bis - FENSTER * 3600, []
        zeilen = {x["zeit"]: x for x in self.sp.alle("SELECT e.zeit, e.last, e.sek, e.art, (SELECT COALESCE(SUM(v.kwh),0) FROM verbrauch v WHERE v.zeit=e.zeit) wer FROM energie e WHERE e.zeit>=? AND e.zeit<?", int(von), int(bis))}
        for i in range(FENSTER):
            l = [x for t, x in zeilen.items() if von + i * 3600 <= t < von + (i + 1) * 3600 and (x["sek"] >= 600 or x["art"] & 1)]
            if len(l) < 3:
                return None
            r.append(sum(max(0.0, x["last"] - x["wer"]) for x in l) / len(l) * 4000)
        return r

    def vergleich(self, jetzt: float) -> dict:
        """Die letzten drei vollen Stunden gegen dieselbe Uhrzeit an den Tagen davor."""
        bis = jetzt // VIERTEL * VIERTEL
        x = dt.datetime.fromtimestamp(bis, self.k.e.zone)
        l = [f for i in range(1, TAGE + 1) if (f := self._fenster((x - dt.timedelta(days=i)).timestamp()))]
        j = self._fenster(bis)
        if j is None or len(l) < MINDESTENS:
            return {"tage": len(l), "plus": None}
        sonst = [statistics.median(f[i] for f in l) for i in range(FENSTER)]
        return {"tage": len(l), "plus": min(a - b for a, b in zip(j, sonst)), "mittel": (sum(j) - sum(sonst)) / FENSTER, "sonst": sum(sonst) / FENSTER, "jetzt": sum(j) / FENSTER}

    def _verbrauch(self, j: dict, jetzt: float, still: str) -> None:
        if jetzt - self._mehr[0] >= VIERTEL or not self._mehr[1]:
            self._mehr = (jetzt, self.vergleich(jetzt))
        v, grenze = self._mehr[1], self.k.e["s_mehr_watt"]
        x = self._seit("mehr", v["plus"] is not None and v["plus"] >= grenze, jetzt, 3600)
        if x and v["plus"] is not None and v["plus"] >= grenze:
            self._melde("mehr", x, "Ungewöhnlich viel Verbrauch", f"Seit drei Stunden braucht das Haus {kw(v['mittel'])} mehr als sonst um diese Zeit. Läuft noch etwas?", f"{kw(v['jetzt'])} statt sonst {kw(v['sonst'])}, ohne Geräte mit eigener Messung", jetzt, still)

    # ---- Quellen antworten nicht
    def _name(self, platz: str) -> str:
        x = self.k.energie._platz(platz) or {}
        return "Fronius" if x.get("dienst") == "fronius" else self.k.verb.geraet(x["geraet"])["name"] if x.get("geraet") else "Speicher"

    def _quellen(self, j: dict, jetzt: float, still: str) -> None:
        hell = (h := self._hoehe(jetzt)) is None or h > 5            # nachts schläft mancher Wechselrichter samt Zähler
        weg = {}
        for p, fehlt, dauer in (("zaehler", j["netz"] is None, STILL), ("reserve", j["reserve"], 3 * STILL), ("solar", j["solar"] is None, STILL), ("speicher", j["speicher"] and not j["speicher_da"], STILL)):
            quelle = self.k.energie._platz("zaehler" if p == "reserve" else p) or {}
            nachts = not hell and (p == "solar" or quelle.get("dienst") == "fronius")
            if nachts and fehlt:
                self.stand.pop("q:" + p, None)
                continue
            x = self._seit("q:" + p, fehlt, jetzt)
            if x and jetzt - x["seit"] >= dauer:
                weg[p] = x
        neu = {p: x for p, x in weg.items() if not x["gemeldet"]}
        if not weg:
            return
        namen = list(dict.fromkeys(self._name("zaehler" if p == "reserve" else p) for p in weg))
        folge = " Solange fehlt der Verbrauch." if "zaehler" in weg else " Solange gilt die Reserve." if "reserve" in weg else " Solange fehlt der Verbrauch." if "solar" in weg else " Der Hausverbrauch ist solange etwas ungenau."
        text = f"Seit {stunden(jetzt - min(x['seit'] for x in weg.values()))} kommen keine Werte von {' und '.join(namen)}.{folge}"
        for x in weg.values():
            x["text"] = text
        if neu and not still:
            for x in neu.values():
                x["gemeldet"] = int(jetzt)
            self.k.meldestelle._sende("strom", 1, f"{namen[0]} antwortet nicht" if len(namen) == 1 else "Mehrere Quellen antworten nicht", text, "keine Werte mehr", jetzt)

    # ---- Für die Seite
    def lage(self) -> list[dict]:
        """Was gerade auffällt, unabhängig davon, ob ein Handy es wissen will."""
        titel = {"anlage": "Die Solaranlage liefert nichts", "uebrig": "Strom übrig", "mehr": "Ungewöhnlich viel Verbrauch"}
        r, da = [], set()
        for a, x in self.stand.items():
            if x["text"] and x["text"] not in da:
                da.add(x["text"])
                r.append({"art": "quellen" if a.startswith("q:") else a, "titel": titel.get(a, "Eine Quelle antwortet nicht"), "text": x["text"], "seit": x["seit"]})
        return r

    def zeige(self) -> dict:
        k = self.k
        b = k.module.belegt("energie")
        v = self._mehr[1] or (self.vergleich(time.time()) if b.get("zaehler") else {"tage": 0})
        return {"bereit": bool(b.get("zaehler")), "solar": bool(b.get("solar")) or bool(b.get("speicher")), "dach": bool(b.get("solar")), "ort": bool(k.verb.ort), "tage": v["tage"], "braucht": MINDESTENS, **{a: k.e["s_" + a] for a in (*ARTEN, "uebrig_watt", "uebrig_text", "mehr_watt")}}


def stunden(s: float) -> str:
    n = int(s // 3600)
    return "einer Stunde" if n <= 1 else f"{ {2: 'zwei', 3: 'drei', 4: 'vier', 5: 'fünf', 6: 'sechs'}.get(n, n) } Stunden" if n < 48 else f"{n // 24} Tagen"
