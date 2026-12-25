"""Modul Energie: Woher kommt der Strom, wohin geht er?

Alle zehn Sekunden ein Schritt: Leistungen lesen, aufteilen, zur Viertelstunde addieren. Jede Anzeige liest diese Viertelstunden,
damit überall dieselben Zahlen stehen. Der Server rechnet den Hausverbrauch selbst, weil ein Wechselrichter fremde Speicher nicht kennt.
"""
from __future__ import annotations

import datetime as dt
import math
import time

from .preise import Preise
from .verbraucher import bild

FELDER = ("erz", "direkt", "akku_s", "akku_n", "netz", "ein", "last", "lade_s", "lade_n", "bezug")
SCHRITT = 10
LUECKE = 120             # so lange darf ein Schritt dauern, längere Pausen gelten als Lücke
NACHHOLEN = 3 * 86400
VIERTEL = 900
NACHGEHOLT, OHNE_SPEICHER, UEBERNOMMEN = 1, 2, 4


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


def sonnenstand(lat: float, lon: float, t: float) -> tuple[float, float]:
    """Höhe und Himmelsrichtung der Sonne in Grad, auf etwa ein Grad genau. Richtung: 0 Nord, 90 Ost, 180 Süd."""
    n = t / 86400 - 10957.5                              # Tage seit 1.1.2000, 12 Uhr
    g, l = math.radians((357.528 + .9856003 * n) % 360), (280.46 + .9856474 * n) % 360
    e = math.radians(l + 1.915 * math.sin(g) + .02 * math.sin(2 * g))
    dekl, ra = math.asin(.39778 * math.sin(e)), math.atan2(.91748 * math.sin(e), math.cos(e))
    std = math.radians((280.46062 + 360.98564737 * n + lon) % 360) - ra
    b = math.radians(lat)
    hoch = math.asin(math.sin(b) * math.sin(dekl) + math.cos(b) * math.cos(dekl) * math.cos(std))
    return math.degrees(hoch), (math.degrees(math.atan2(math.sin(std), math.cos(std) * math.sin(b) - math.tan(dekl) * math.cos(b))) + 180) % 360


def sonnenhoehe(lat: float, lon: float, t: float) -> float:
    return sonnenstand(lat, lon, t)[0]


class Energie:
    def __init__(self, k) -> None:
        self.k, self.sp, self.preise = k, k.sp, Preise(k)
        self._tage: dict[dt.date, dict] = {}              # fertige Tage, damit ein ganzes Jahr sofort da ist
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
        self.preise.schritt(jetzt)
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
        s, w = self.summe(von, bis), self._tagwerte(d, jetzt)
        erster = self._erster()
        _, gv, _ = self._tag((d - dt.timedelta(days=1)).isoformat())
        g = self.summe(gv, gv + (ende - von)) if ende > von else None
        # Vollständig heißt: Fast alles gemessen oder aus den Zählern nachgeholt
        geholt = sum(VIERTEL - x["sek"] for x in l.values() if x["art"] & NACHGEHOLT)
        beginn = max(von, erster or von)
        deckung = min(1.0, (s["sek"] + geholt) / max(1, ende - beginn)) if ende > beginn else 1.0
        g_ok = g and g["sek"] > .9 * (ende - von)
        heute = bis > jetzt
        morgen = self.preise.liste(bis, self._grenze(d + dt.timedelta(days=2))) if heute else []
        return {"tag": d.isoformat(), "heute": heute, "geld": self._geld(w), "wohin": self.k.verbraucher.anteile(w["wer"], w["last"]), "uebernommen": self._uebernommen(von, bis), "preise": self.preise.liste(von, bis), "morgen": morgen, "von": int(von), "bis": int(bis), "ende": int(ende), "summe": {f: round(s[f], 3) for f in FELDER}, "deckung": round(deckung, 3), "nachgeholt": bool(geholt > 60),
                "ohne_speicher": any(x["art"] & OHNE_SPEICHER for x in l.values()), "seit": int(erster) if erster and erster > von else 0,
                "gestern": {f: round(g[f], 3) for f in FELDER} if g_ok else None, "erster": dt.datetime.fromtimestamp(erster, self.k.e.zone).date().isoformat() if erster else None,
                "viertel": [{"zeit": v, **{f: round(x[f] * 3600 / max(60, x["sek"] if not x["art"] & NACHGEHOLT else VIERTEL), 3) for f in ("erz", "direkt", "akku_s", "akku_n", "netz", "last")}} for v, x in sorted(l.items()) if x["sek"] >= 60 or x["art"] & NACHGEHOLT]}

    # ---- Woche, Monat, Jahr
    def vergiss(self) -> None:
        self._tage = {}

    def _uebernommen(self, von: float, bis: float) -> bool:
        return bool(self.sp.eine(f"SELECT 1 FROM energie WHERE zeit>=? AND zeit<? AND art&{UEBERNOMMEN}!=0 LIMIT 1", int(von), int(bis)))

    def _erster(self) -> int | None:
        return (self.sp.eine("SELECT MIN(zeit) z FROM energie") or {}).get("z") or min(self.offen, default=None)

    def _grenze(self, d: dt.date) -> float:
        return dt.datetime(d.year, d.month, d.day, tzinfo=self.k.e.zone).timestamp()

    def _tagwerte(self, d: dt.date, jetzt: float) -> dict:
        """Summen eines Tages samt Geld in Cent. Jede Viertelstunde zählt mit ihrem eigenen Preis."""
        if d in self._tage:
            return self._tage[d]
        von, bis = self._grenze(d), self._grenze(d + dt.timedelta(days=1))
        r = self.sp.eine(f"""SELECT {', '.join(f'COALESCE(SUM(e.{f}),0) {f}' for f in (*FELDER, 'sek'))}, COALESCE(SUM(CASE WHEN e.art&1 THEN {VIERTEL}-e.sek ELSE 0 END),0) geholt,
            COALESCE(SUM(e.bezug*p.ct),0) kosten, COALESCE(SUM(e.last*p.ct),0) ohne, COALESCE(SUM(CASE WHEN p.ct IS NULL THEN e.bezug END),0) b0, COALESCE(SUM(CASE WHEN p.ct IS NULL THEN e.last END),0) l0
            FROM energie e LEFT JOIN preis p ON p.zeit=e.zeit WHERE e.zeit>=? AND e.zeit<?""", int(von), int(bis))
        for v, z in self.offen.items():
            if von <= v < bis:
                x = self.sp.eine("SELECT ct FROM preis WHERE zeit=?", v)
                for f in (*FELDER, "sek"):
                    r[f] += z[f]
                r["geholt"] += VIERTEL - z["sek"] if int(z["art"]) & NACHGEHOLT else 0
                for ziel, rest, f in (("kosten", "b0", "bezug"), ("ohne", "l0", "last")):
                    r[ziel if x else rest] += z[f] * (x["ct"] if x else 1)
        r["wer"] = self.k.verbraucher.tag(von, bis)
        t = self.preise.tarif(d)
        if t["fest"] is not None:
            for x in r["wer"].values():
                x["ct"], x["o"] = x["ct"] + x["o"] * t["fest"], 0.0
            r["kosten"], r["ohne"], r["b0"], r["l0"] = r["kosten"] + r["b0"] * t["fest"], r["ohne"] + r["l0"] * t["fest"], 0.0, 0.0
        r["verg"] = r["ein"] * (t["verg"] or 0)
        monat = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - d.replace(day=1)
        r["grund"] = (t["grund"] or 0) * 100 / monat.days if von <= jetzt and (r["sek"] or r["geholt"]) else 0.0
        r["dauer"] = bis - von
        if jetzt - bis > NACHHOLEN + 86400:               # so lange kann sich ein Tag noch ändern
            self._tage[d] = r
        return r

    @staticmethod
    def _plus(l: list[dict]) -> dict:
        r = {f: sum(x[f] for x in l) for f in (*FELDER, "sek", "geholt", "kosten", "ohne", "b0", "l0", "verg", "grund", "dauer")}
        r["wer"] = {}
        for x in l:
            for i, w in x.get("wer", {}).items():
                a = r["wer"].setdefault(i, dict.fromkeys(w, 0.0))
                for n, v in w.items():
                    a[n] += v
        return r

    def _jahreswerte(self, j: dict) -> dict:
        """Ein eingetragenes Jahr. Nur Summen: Was nicht ins Netz ging, hat das Haus selbst genutzt."""
        t = self.preise.tarif(dt.date(j["jahr"], 7, 1))
        last, fest = j["bezug"] + j["erz"] - j["ein"], t["fest"]
        return {**dict.fromkeys((*FELDER, "sek", "geholt", "grund", "dauer"), 0.0), "erz": j["erz"], "direkt": j["erz"] - j["ein"], "netz": j["bezug"], "ein": j["ein"], "last": last, "bezug": j["bezug"],
                "kosten": j["bezug"] * (fest or 0), "ohne": last * (fest or 0), "b0": j["bezug"] if fest is None else 0.0, "l0": last if fest is None else 0.0, "verg": j["ein"] * (t["verg"] or 0), "wer": {}}

    def _geld(self, s: dict) -> dict | None:
        """Beträge in Euro. „vorteil“: was das Haus ohne Anlage gekostet hätte, minus dem, was es wirklich gekostet hat."""
        bekannt = s["bezug"] - s["b0"]
        if not self.preise.quelle() and s["b0"] + s["l0"] > 0 and not s["kosten"] + s["ohne"]:
            return None
        return {"kosten": round(s["kosten"] / 100, 2), "grund": round(s["grund"] / 100, 2), "verg": round(s["verg"] / 100, 2), "ohne": round(s["ohne"] / 100, 2), "vorteil": round((s["ohne"] - s["kosten"] + s["verg"]) / 100, 2),
                "ct": round(s["kosten"] / bekannt, 1) if bekannt > .05 else None, "offen": round(s["l0"], 1)}

    def zeitraum(self, art: str, tag: str | None = None, jetzt: float | None = None) -> dict:
        """Eine Woche, ein Monat oder ein Jahr. Verglichen wird bis zum gleichen Punkt im Zeitraum davor."""
        jetzt = jetzt or time.time()
        eins = dt.timedelta(days=1)
        heute = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).date()
        d = dt.date.fromisoformat(tag) if tag else heute
        jahre = self.k.uebernahme.jahre()
        if not 2000 <= d.year <= 2100:
            raise ValueError(tag)
        if art == "woche":
            a = d - dt.timedelta(days=d.weekday())
            b, vor = a + dt.timedelta(days=7), a - dt.timedelta(days=7)
        elif art == "monat":
            a = d.replace(day=1)
            b, vor = (a + dt.timedelta(days=32)).replace(day=1), (a - eins).replace(day=1)
        elif art == "jahr":
            a = d.replace(month=1, day=1)
            b, vor = a.replace(year=a.year + 1), a.replace(year=a.year - 1)
        elif art == "alle":
            e = self._erster()
            a = dt.date(min([*jahre, dt.datetime.fromtimestamp(e, self.k.e.zone).year if e else heute.year]), 1, 1)
            b, vor = dt.date(heute.year + 1, 1, 1), a
        else:
            raise ValueError(art)
        erster = self._erster()
        start = dt.datetime.fromtimestamp(erster, self.k.e.zone).date() if erster else heute
        tage = {}
        x = max(a, start)
        while x < b and x <= heute:
            tage[x] = self._tagwerte(x, jetzt)
            x += eins
        alt = {j: self._jahreswerte(x) for j, x in jahre.items() if art in ("jahr", "alle") and a.year <= j < b.year}
        s = self._plus([*tage.values(), *alt.values()])
        zeige = lambda y: {f: round(y[f], 2) for f in ("erz", "direkt", "akku_s", "akku_n", "netz", "ein", "last", "bezug")} | {"kosten": round(y["kosten"] / 100, 2)}  # noqa: E731
        balken = []
        if art == "alle":
            for j in range(a.year, b.year):
                l = [y for t, y in tage.items() if t.year == j] + ([alt[j]] if j in alt else [])
                balken.append({"ab": f"{j}-01-01", "da": any(y["last"] or y["erz"] or y["sek"] for y in l), **zeige(self._plus(l))})
        elif art == "jahr":
            for m in range(1, 13):
                l = [y for t, y in tage.items() if t.month == m]
                balken.append({"ab": a.replace(month=m).isoformat(), "da": any(y["last"] or y["erz"] or y["sek"] for y in l), **zeige(self._plus(l))})
        else:
            x = a
            while x < b:
                y = tage.get(x)
                balken.append({"ab": x.isoformat(), "da": bool(y and (y["sek"] or y["geholt"])), **zeige(y or self._plus([]))})
                x += eins
        von, bis = self._grenze(a), self._grenze(b)
        ende, beginn = min(bis, jetzt), max(von, erster or von)
        deckung = min(1.0, (s["sek"] + s["geholt"]) / (ende - beginn)) if ende - beginn > 60 else 1.0
        # Zum Vergleich gleich viele Tage aus dem Zeitraum davor, der letzte bis zur gleichen Uhrzeit
        v = None
        if art != "alle" and erster and vor >= start and self._grenze(vor) >= erster - 3600 and a <= heute:
            n = (min(b, heute) - a).days if heute < b else (a - vor).days
            grenze = min(a, vor + dt.timedelta(days=n))
            uhr = jetzt - self._grenze(heute) if heute < b and grenze < a else 0
            l, x = [], vor
            while x < grenze:
                l.append(self._tagwerte(x, jetzt))
                x += eins
            p = self._plus(l)
            if uhr:
                t = self.summe(self._grenze(grenze), self._grenze(grenze) + uhr)
                p = {**p, **{f: p[f] + t[f] for f in (*FELDER, "sek")}}
            if p["sek"] + p["geholt"] > .9 * (self._grenze(grenze) + uhr - self._grenze(vor)):
                v = {f: round(p[f], 2) for f in FELDER}
        return {"art": art, "ab": a.isoformat(), "letzter": (b - eins).isoformat(), "heute": heute.isoformat(), "aktuell": a <= heute < b, "vor": vor.isoformat(), "nach": b.isoformat(), "zurueck": art != "alle" and (start < a or any(j < a.year for j in jahre)), "wohin": self.k.verbraucher.anteile(s["wer"], s["last"] - sum(x["last"] for x in alt.values())), "eingetragen": sorted(alt), "uebernommen": self._uebernommen(von, bis), "summe": {f: round(s[f], 3) for f in FELDER}, "geld": self._geld(s), "balken": balken,
                "vorher": v, "deckung": round(deckung, 3), "nachgeholt": s["geholt"] > 60, "seit": int(erster) if erster and von < erster < bis else 0, "ende": int(ende)}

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
            return {"bereit": False, "preis": self.preise.lage()}
        j, jetzt = self.jetzt, time.time()
        if not j or jetzt - j["zeit"] > 60:
            j = {**self.lies(jetzt), "teil": None}
        t = j["teil"]
        fehlt = [n for n, w in (("Zähler", j["netz"]), ("Solaranlage", j["solar"])) if w is None] + ([] if j["speicher_da"] else ["Speicher"])
        w = self._tagwerte(dt.datetime.fromtimestamp(jetzt, self.k.e.zone).date(), jetzt)
        g, v = self._geld(w), self.k.verbraucher
        heute = {**{f: round(w[f], 2) for f in ("erz", "last", "bezug", "ein")}, "selbst": round(100 * min(1, (w["direkt"] + w["akku_s"]) / w["last"])) if w["last"] > .01 else 0, "kosten": g["kosten"] if g and g["offen"] < .1 else None}
        an = sorted(({"id": x["id"], "name": x["name"], "bild": bild(x["name"]), "watt": round(v.jetzt[x["id"]])} for x in v.liste() if (v.jetzt.get(x["id"]) or 0) >= 10), key=lambda x: -x["watt"])
        return {"bereit": True, "auffaellig": self.k.stromwaechter.lage(), "heute": heute, "an": an, "preis": self.preise.lage(), "da": t is not None, "satz": satz(j, t), "fehlt": fehlt, "reserve": j["reserve"], "fragen": self.fragen(), "hat_solar": j["hat_solar"] or j["module"] > 0, "hat_speicher": j["speicher"], "ladung": round(j["ladung"]) if j["ladung"] is not None else None,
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
