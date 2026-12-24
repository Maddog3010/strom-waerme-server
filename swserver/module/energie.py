"""Modul Energie: Woher kommt der Strom, wohin geht er?

Alle zehn Sekunden ein Schritt: Leistungen lesen, aufteilen, zur Viertelstunde addieren. Jede Anzeige liest diese Viertelstunden,
damit überall dieselben Zahlen stehen. Der Server rechnet den Hausverbrauch selbst, weil ein Wechselrichter fremde Speicher nicht kennt.
"""
from __future__ import annotations

import datetime as dt
import math
import time

FELDER = ("erz", "direkt", "akku_s", "akku_n", "netz", "ein", "last", "lade_s", "lade_n", "bezug")
SCHRITT = 10
LUECKE = 120             # so lange darf ein Schritt dauern, längere Pausen gelten als Lücke
NACHHOLEN = 3 * 86400
VIERTEL = 900
NACHGEHOLT, OHNE_SPEICHER = 1, 2


def teile(netz: float, solar: float, aus: float = 0, ein: float = 0, module: float = 0, sonne: float = 1.0) -> dict[str, float]:
    """Leistungen am Hausnetz in W → Aufteilung in W.

    netz + Bezug, − Einspeisung · aus/ein: Speicher ins Haus / aus dem Haus geladen · module: Solarmodule direkt am Speicher
    sonne: Anteil Sonnenstrom im Speicher, 0 bis 1. Netzstrom im Speicher zählt nie als Sonne.
    """
    solar, aus, ein, module = max(solar, 0), max(aus, 0), max(ein, 0), max(module, 0)
    last = max(0.0, netz + solar + aus - ein)
    direkt = min(solar, last)
    vom = min(aus, last - direkt)                        # Speicher ins Haus. Der Rest von „aus“ geht ins Netz.
    durch = min(module, vom)                             # Module am Speicher, gleich weiter ins Haus
    lade_s = min(ein, max(solar - last, 0))
    return {"erz": solar + module, "direkt": direkt + durch, "akku_s": (vom - durch) * sonne, "akku_n": (vom - durch) * (1 - sonne), "netz": max(last - direkt - vom, 0.0), "ein": max(-netz, 0.0),
            "last": last, "lade_s": lade_s + max(module - aus, 0), "lade_n": ein - lade_s, "bezug": max(netz, 0.0), "entnahme": max(aus - module, 0)}


def sonnenhoehe(lat: float, lon: float, t: float) -> float:
    """Höhe der Sonne in Grad, auf etwa ein Grad genau."""
    n = t / 86400 - 10957.5                              # Tage seit 1.1.2000, 12 Uhr
    g, l = math.radians((357.528 + .9856003 * n) % 360), (280.46 + .9856474 * n) % 360
    e = math.radians(l + 1.915 * math.sin(g) + .02 * math.sin(2 * g))
    dekl, ra = math.asin(.39778 * math.sin(e)), math.atan2(.91748 * math.sin(e), math.cos(e))
    std = math.radians((280.46062 + 360.98564737 * n + lon) % 360) - ra
    return math.degrees(math.asin(math.sin(math.radians(lat)) * math.sin(dekl) + math.cos(math.radians(lat)) * math.cos(dekl) * math.cos(std)))


class Energie:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        m = self.sp.wert("energie.stand") or {}
        self.sonne, self.netzstrom = float(m.get("sonne", 0)), float(m.get("netz", 0))     # kWh im Speicher, nach Herkunft
        self.letzter = float(m.get("zeit", 0))           # letzter gezählter Augenblick
        self.zaehler: dict | None = m.get("zaehler")      # Zählerstände dazu
        self.offen: dict[int, dict[str, float]] = {}
        self.jetzt: dict | None = None
        self.gesichert = 0.0
        self._pv = self._warte = 0.0

    # ---- Lesen
    def _platz(self, p: str) -> dict | None:
        return self.k.module.belegt("energie").get(p)

    def _fronius(self):
        return self.k.verb.laufend.get("fronius")

    def _werte(self, x: dict | None) -> dict[str, float]:
        if not x or not x["geraet"]:
            return {}
        return {n: float(w["wert"]) for n, w in self.k.verb.werte(self.k.verb.geraet(x["geraet"])).items() if isinstance(w["wert"], (int, float)) and not isinstance(w["wert"], bool)}

    @staticmethod
    def _netz(w: dict[str, float]) -> float | None:
        if "leistung" not in w and "leistung_ein" not in w:
            return None
        return w.get("leistung", 0) - w.get("leistung_ein", 0)

    def lies(self, jetzt: float) -> dict:
        """Alle Leistungen von jetzt. None heißt: gerade unbekannt."""
        b = self.k.module.belegt("energie")
        fr = self._fronius()
        f = (fr.jetzt if fr else None) or {}
        r = {"netz": None, "solar": None, "aus": 0.0, "ein": 0.0, "module": 0.0, "ladung": None, "reserve": False, "speicher": bool(b.get("speicher")), "speicher_da": True, "hat_solar": bool(b.get("solar")), "nacht": self._nacht(jetzt)}
        stand, stand_zeit = {}, jetzt
        if z := b.get("zaehler"):
            if z["dienst"]:
                r["netz"] = f.get("netz")
                if fr and fr.zaehler and jetzt - fr.zaehler_zeit < 180:
                    stand = {"bezug": fr.zaehler["bezug"], "einspeisung": fr.zaehler["einspeisung"]}
                    stand_zeit = fr.zaehler_zeit
                    stand = {a: v / 1000 for a, v in stand.items() if v is not None}
            else:
                w = self._werte(z)
                r["netz"], stand = self._netz(w), {a: w[a] for a in ("bezug", "einspeisung") if a in w}
        if r["netz"] is None and (z := b.get("reserve")) and (n := self._netz(self._werte(z))) is not None:
            r["netz"], r["reserve"] = n, True
        if s := b.get("solar"):
            if s["dienst"]:
                r["solar"] = (f.get("solar") or 0.0) if f else None
                if f.get("ertrag") is not None:
                    stand["ertrag"] = f["ertrag"] / 1000
            else:
                w = self._werte(s)
                r["solar"] = w.get("leistung")
                if "ertrag" in w:
                    stand["ertrag"] = w["ertrag"]
            if r["solar"] is None and (r["nacht"] or (r["nacht"] is None and self._pv < 30)):
                r["solar"] = 0.0                         # Wechselrichter schlafen nachts
        else:
            r["solar"] = 0.0
        if f.get("akku") is not None and ((b.get("solar") or {}).get("dienst") or (b.get("zaehler") or {}).get("dienst")):      # Speicher am Fronius selbst
            r["aus"], r["ein"], r["ladung"], r["speicher"] = max(f["akku"], 0), max(-f["akku"], 0), f.get("ladung"), True
        if s := b.get("speicher"):
            w = self._werte(s)
            aus, ein = w.get("ins_haus", w.get("entladen")), w.get("aus_haus", w.get("laden"))
            if aus is None and ein is None and "leistung" in w:
                aus, ein = max(w["leistung"], 0), max(-w["leistung"], 0)
            r["speicher_da"] = aus is not None or ein is not None
            r["aus"], r["ein"], r["module"] = r["aus"] + max(aus or 0, 0), r["ein"] + max(ein or 0, 0), max(w.get("module", 0), 0)
            r["ladung"] = w.get("ladung", r["ladung"])
        r["stand"] = {**{a: round(v, 4) for a, v in stand.items()}, "zeit": stand_zeit} if stand else {}
        return r

    def _nacht(self, t: float) -> bool | None:
        o = self.k.verb.ort
        return sonnenhoehe(o["lat"], o["lon"], t) < -1 if o else None

    # ---- Zählen
    @property
    def anteil(self) -> float:
        s = self.sonne + self.netzstrom
        return self.sonne / s if s > .001 else 1.0

    def schritt(self, jetzt: float | None = None) -> None:
        jetzt = jetzt or time.time()
        if not self._platz("zaehler"):
            self.jetzt = None
            return
        l = self.lies(jetzt)
        if l["netz"] is None or l["solar"] is None:
            self.jetzt = {**l, "zeit": jetzt, "teil": None}
            return
        self._pv = l["solar"]
        t = teile(l["netz"], l["solar"], l["aus"], l["ein"], l["module"], self.anteil)
        self.jetzt = {**l, "zeit": jetzt, "teil": t}
        pause = jetzt - self.letzter
        if self.letzter and 0 < pause <= LUECKE:
            self._addiere(self.letzter, jetzt, {f: t[f] / 1000 for f in FELDER}, 0 if l["speicher_da"] else OHNE_SPEICHER, True)
            h = pause / 3.6e6
            raus, a = t["entnahme"] * h, self.anteil
            self.sonne = max(0.0, self.sonne + t["lade_s"] * h - raus * a)
            self.netzstrom = max(0.0, self.netzstrom + t["lade_n"] * h - raus * (1 - a))
            if l["ladung"] is not None and l["ladung"] <= 6:           # leer: Rundungsreste nicht ewig mitschleppen
                self.sonne = self.netzstrom = 0.0
        elif self.letzter and LUECKE < pause <= NACHHOLEN:
            # Der Zählerstand kommt oft etwas später als die Leistung. So lange bleibt die Lücke offen.
            if (self.zaehler or {}).get("bezug") is not None and (l["stand"].get("bezug") is None or l["stand"]["zeit"] <= self.letzter):
                self._warte = self._warte or jetzt
                if jetzt - self._warte < 180:
                    return
            self._hole_nach(self.letzter, jetzt, l)
        self._warte = 0.0
        if not self.letzter or jetzt > self.letzter:
            self.letzter = jetzt
        if l["stand"]:
            self.zaehler = l["stand"]
            v = self.sp.wert("energie.vergleich")
            if "bezug" in l["stand"] and (not v or jetzt - v["zeit"] > 2 * 86400):      # Ausgangspunkt für den Vergleich im Fehler-Check
                self.sp.setze("energie.vergleich", l["stand"])
        if jetzt - self.gesichert >= 60:
            self.sichere(jetzt)

    def _addiere(self, von: float, bis: float, kw: dict[str, float], art: int, gemessen: bool) -> None:
        """Mittlere Leistung über einen Zeitraum auf die Viertelstunden verteilen."""
        while von < bis:
            v = int(von // VIERTEL * VIERTEL)
            e = min(bis, v + VIERTEL)
            z = self.offen.setdefault(v, {**dict.fromkeys(FELDER, 0.0), "sek": 0.0, "art": 0})
            for f in FELDER:
                z[f] += kw[f] * (e - von) / 3600
            z["sek"] += (e - von) if gemessen else 0
            z["art"] = int(z["art"]) | art
            von = e

    def _hole_nach(self, von: float, bis: float, l: dict) -> None:
        """Nach einer Pause aus den Zählerständen. Geht nur, wenn alles bekannt ist, was dafür zählt."""
        alt, neu = self.zaehler or {}, l["stand"]
        if not all(a in alt and a in neu and neu[a] >= alt[a] for a in ("bezug", "einspeisung")) or von - alt["zeit"] > 180 or neu["zeit"] <= alt["zeit"]:
            return
        faktor = (bis - von) / (neu["zeit"] - alt["zeit"])                 # beide Zeiträume sind fast gleich lang
        if l["hat_solar"]:
            if "ertrag" in alt and "ertrag" in neu and neu["ertrag"] >= alt["ertrag"]:
                pv = neu["ertrag"] - alt["ertrag"]
            elif self._nacht(von) and self._nacht(bis) and bis - von < 12 * 3600:
                pv = 0.0
            else:
                return
        else:
            pv = 0.0
        if l["speicher"] and bis - von > 3600:
            return                                        # was der Speicher in der Zeit getan hat, weiß niemand
        h = (bis - von) / 3600
        bez, ein, pv = (neu["bezug"] - alt["bezug"]) * faktor / h, (neu["einspeisung"] - alt["einspeisung"]) * faktor / h, pv * faktor
        last = max(0.0, pv / h + bez - ein)
        if max(bez, ein, pv / h) > 100:
            return                                        # Zählertausch oder Unsinn
        eigen = max(0.0, last - bez)
        self._addiere(von, bis, {**dict.fromkeys(FELDER, 0.0), "erz": pv / h, "direkt": eigen, "netz": min(bez, last), "ein": ein, "last": last, "bezug": bez}, NACHGEHOLT, False)

    def sichere(self, jetzt: float | None = None) -> None:
        self.gesichert = jetzt or time.time()
        for v, z in self.offen.items():
            self.sp.tu(f"INSERT INTO energie(zeit, {', '.join(FELDER)}, sek, art) VALUES({', '.join('?' * (len(FELDER) + 3))}) ON CONFLICT(zeit) DO UPDATE SET {', '.join(f'{f}={f}+excluded.{f}' for f in (*FELDER, 'sek'))}, art=art|excluded.art",
                       v, *(round(z[f], 9) for f in FELDER), round(z["sek"], 1), int(z["art"]))
        self.offen = {}
        if self.letzter:
            self.sp.setze("energie.stand", {"sonne": round(self.sonne, 5), "netz": round(self.netzstrom, 5), "zeit": self.letzter, "zaehler": self.zaehler})

    # ---- Auswerten
    def summe(self, von: float, bis: float) -> dict[str, float]:
        r = self.sp.eine(f"SELECT {', '.join(f'COALESCE(SUM({f}),0) {f}' for f in (*FELDER, 'sek'))}, COUNT(*) n, COALESCE(SUM(art&1),0) geholt FROM energie WHERE zeit>=? AND zeit<?", int(von), int(bis))
        for v, z in self.offen.items():
            if von <= v < bis:
                for f in (*FELDER, "sek"):
                    r[f] += z[f]
        return r

    def _tag(self, tag: str | None) -> tuple[dt.date, float, float]:
        heute = dt.datetime.now(self.k.e.zone).date()
        d = dt.date.fromisoformat(tag) if tag else heute
        t = lambda x: dt.datetime(x.year, x.month, x.day, tzinfo=self.k.e.zone).timestamp()  # noqa: E731
        return d, t(d), t(d + dt.timedelta(days=1))

    def tag(self, tag: str | None = None, jetzt: float | None = None) -> dict:
        jetzt = jetzt or time.time()
        d, von, bis = self._tag(tag)
        ende = min(bis, jetzt)
        l = {x["zeit"]: x for x in self.sp.alle("SELECT * FROM energie WHERE zeit>=? AND zeit<? ORDER BY zeit", int(von), int(bis))}
        for v, z in self.offen.items():
            if von <= v < bis:
                a = l.get(v)
                l[v] = {"zeit": v, **{f: (a[f] if a else 0) + z[f] for f in (*FELDER, "sek")}, "art": (a["art"] if a else 0) | int(z["art"])}
        s = self.summe(von, bis)
        erster = (self.sp.eine("SELECT MIN(zeit) z FROM energie") or {}).get("z")
        _, gv, _ = self._tag((d - dt.timedelta(days=1)).isoformat())
        g = self.summe(gv, gv + (ende - von)) if ende > von else None
        # Vollständig heißt: Fast alles gemessen oder aus den Zählern nachgeholt
        geholt = sum(VIERTEL - x["sek"] for x in l.values() if x["art"] & NACHGEHOLT)
        beginn = max(von, erster or von)
        deckung = min(1.0, (s["sek"] + geholt) / max(1, ende - beginn)) if ende > beginn else 1.0
        g_ok = g and g["sek"] > .9 * (ende - von)
        return {"tag": d.isoformat(), "heute": bis > jetzt, "von": int(von), "bis": int(bis), "ende": int(ende), "summe": {f: round(s[f], 3) for f in FELDER}, "deckung": round(deckung, 3), "nachgeholt": bool(geholt > 60),
                "ohne_speicher": any(x["art"] & OHNE_SPEICHER for x in l.values()), "seit": int(erster) if erster and erster > von else 0,
                "gestern": {f: round(g[f], 3) for f in FELDER} if g_ok else None, "erster": dt.datetime.fromtimestamp(erster, self.k.e.zone).date().isoformat() if erster else None,
                "viertel": [{"zeit": v, **{f: round(x[f] * 3600 / max(60, x["sek"] if not x["art"] & NACHGEHOLT else VIERTEL), 3) for f in ("erz", "direkt", "akku_s", "akku_n", "netz", "last")}} for v, x in sorted(l.items()) if x["sek"] >= 60 or x["art"] & NACHGEHOLT]}

    # ---- Für die Seite
    def fragen(self) -> list[dict]:
        """Was der Server nicht wissen kann: Heißt ein positiver Wert Bezug oder Einspeisung, Laden oder Entladen?"""
        r = []
        for p in ("zaehler", "reserve", "speicher"):
            x = self._platz(p)
            if x and x["geraet"] and (g := self.k.verb.zeige(self.k.verb.geraet(x["geraet"])))["frage"] and g["stand"] == "ok":
                w = self._werte(x).get("leistung")
                r.append({"platz": p, "id": g["id"], "name": g["name"], "watt": w, "geht": w is not None and abs(w) >= 50})
        return r

    def lage(self) -> dict:
        if not self._platz("zaehler"):
            return {"bereit": False}
        j, jetzt = self.jetzt, time.time()
        if not j or jetzt - j["zeit"] > 60:
            j = {**self.lies(jetzt), "teil": None}
        t = j["teil"]
        fehlt = [n for n, w in (("Zähler", j["netz"]), ("Solaranlage", j["solar"])) if w is None] + ([] if j["speicher_da"] else ["Speicher"])
        return {"bereit": True, "da": t is not None, "satz": satz(j, t), "fehlt": fehlt, "reserve": j["reserve"], "fragen": self.fragen(), "hat_solar": j["hat_solar"] or j["module"] > 0, "hat_speicher": j["speicher"], "ladung": round(j["ladung"]) if j["ladung"] is not None else None,
                "jetzt": {"netz": round(j["netz"]) if j["netz"] is not None else None, "erz": round(j["solar"] + j["module"]) if j["solar"] is not None else None, "last": round(t["last"]) if t else None, "aus": round(j["aus"]), "ein": round(j["ein"]), "akku": round(j["aus"] - j["ein"] - j["module"])}}


def kw(w: float) -> str:
    return f"{abs(w) / 1000:.1f} kW".replace(".", ",") if abs(w) >= 950 else f"{round(abs(w) / 10) * 10} Watt"


def satz(j: dict, t: dict | None) -> str:
    """Ein Satz, der sagt, was gerade passiert."""
    if not t:
        return "Der Zähler liefert gerade keinen Wert." if j["netz"] is None else "Die Solaranlage liefert gerade keinen Wert."
    n, last = j["netz"], max(t["last"], 1)
    lade = max(t["lade_s"], 0)
    if n < -50:
        if t["direkt"] >= .8 * last:
            return f"Die Sonne deckt {'fast ' if t['direkt'] < .95 * last else ''}alles{', lädt den Speicher' if lade > 50 else ''} und schickt {kw(n)} ins Netz."
        return f"Der Speicher speist mit ein. {kw(n)} gehen ins Netz."
    if t["lade_n"] > 50 and n > 50:
        return f"Der Speicher lädt gerade mit {kw(t['lade_n'])} aus dem Netz."
    sonne, akku = t["direkt"] / last, (t["akku_s"] + t["akku_n"]) / last
    if t["netz"] < max(50, .05 * last):
        if lade > 50:
            return "Die Sonne deckt das Haus und lädt den Speicher."
        return "Die Sonne deckt gerade alles." if akku < .05 else "Der Speicher versorgt das ganze Haus." if sonne < .05 else "Sonne und Speicher decken gerade alles."
    p = round((sonne + akku) * 100)
    if p < 5:
        return f"Gerade kommt alles vom Netz, {kw(n)}." if j["hat_solar"] or j["speicher"] else f"Das Haus braucht gerade {kw(last)}."
    wer = "Die Sonne deckt" if akku < .05 else "Der Speicher deckt" if sonne < .05 else "Sonne und Speicher decken"
    return f"{wer} {p} Prozent. {kw(n)} kommen vom Netz."
