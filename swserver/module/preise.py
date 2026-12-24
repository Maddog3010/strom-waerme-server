"""Was kostet der Strom? Preise je Viertelstunde und der eigene Tarif.

Ein Preis kommt von Tibber oder aus Home Assistant und wird festgehalten. So rechnet jede Viertelstunde mit dem Preis von damals.
Wo keiner da ist, gilt der feste Preis. Gibt es auch den nicht, bleibt der Strom ohne Betrag und die Seite sagt es.
"""
from __future__ import annotations

import datetime as dt
import time

from ..verbindungen.dienst import Stoerung

VIERTEL = 900
GRENZEN = {"fest": (0, 200, "Der Preis"), "verg": (0, 100, "Die Vergütung"), "grund": (0, 200, "Der Grundpreis")}
IMMER = "2000-01-01"


class Preise:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self._gesehen: tuple = ()
        self._zuletzt: tuple = ()

    # ---- Tarif: fester Preis und Vergütung in Cent, Grundpreis in Euro je Monat. Jeder Eintrag gilt ab seinem Tag.
    @property
    def tarife(self) -> list[dict]:
        return self.sp.wert("energie.tarif") or []

    def tarif(self, tag: dt.date | None = None) -> dict:
        tag = (tag or dt.datetime.now(self.k.e.zone).date()).isoformat()
        l = self.tarife
        return next((x for x in reversed(l) if x["ab"] <= tag), l[0] if l else {"ab": IMMER, "fest": None, "verg": None, "grund": None})

    def setze(self, d: dict, wer: str) -> None:
        neu = {}
        for n, (von, bis, wort) in GRENZEN.items():
            v = d.get(n)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not von <= v <= bis):
                raise Stoerung(f"{wort} liegt zwischen {von} und {bis}.")
            neu[n] = round(float(v), 4) if v is not None else None
        heute = dt.datetime.now(self.k.e.zone).date().isoformat()
        if d.get("ab") == "heute" and self.tarife:
            l = [x for x in self.tarife if x["ab"] < heute] + [{"ab": heute, **neu}]
        else:
            l = [{"ab": IMMER, **neu}]
        self.sp.setze("energie.tarif", l)
        self.k.p.schreib(wer, "einstellung", "Stromtarif geändert")
        self.k.energie.vergiss()
        self.k.melde("verbindungen")

    # ---- Preise festhalten
    def quelle(self) -> str:
        x = self.k.module.belegt("energie").get("preis")
        return "tibber" if x and x["dienst"] else "geraet" if x and x["geraet"] else "fest" if self.tarif()["fest"] is not None else ""

    def aus_geraet(self) -> float | None:
        x = self.k.module.belegt("energie").get("preis")
        if not x or not x["geraet"]:
            return None
        w = self.k.verb.werte(self.k.verb.geraet(x["geraet"])).get("preis") or {}
        return float(w["wert"]) if isinstance(w.get("wert"), (int, float)) and w.get("einheit") == "ct/kWh" else None

    def schritt(self, jetzt: float) -> None:
        q = self.quelle()
        if q == "tibber":
            t = self.k.verb.laufend.get("tibber")
            if t and (id(t), t.nummer) != self._gesehen:
                with self.sp.db:
                    self.sp.db.execute("BEGIN")
                    self.sp.db.executemany("INSERT INTO preis(zeit, ct) VALUES(?,?) ON CONFLICT(zeit) DO UPDATE SET ct=excluded.ct, art=0", list(t.preise.items()))
                self._gesehen = (id(t), t.nummer)
                self.k.energie.vergiss()
        elif q == "geraet" and (c := self.aus_geraet()) is not None:
            v = int(jetzt // VIERTEL * VIERTEL)
            if (v, c) != self._zuletzt:                   # der letzte Wert der Viertelstunde zählt, zum Wechsel hinkt er oft kurz nach
                self.sp.tu("INSERT INTO preis(zeit, ct) VALUES(?,?) ON CONFLICT(zeit) DO UPDATE SET ct=excluded.ct, art=0", v, c)
                self._zuletzt = (v, c)

    def quelle_gewechselt(self) -> None:
        """Was die alte Quelle für später gesagt hat, gilt nicht mehr."""
        self.sp.tu("DELETE FROM preis WHERE zeit>?", int(time.time()))
        self._gesehen, self._zuletzt = (), ()
        self.k.energie.vergiss()

    # ---- Ablesen
    def ct(self, zeit: float) -> float | None:
        x = self.sp.eine("SELECT ct FROM preis WHERE zeit=?", int(zeit // VIERTEL * VIERTEL))
        return x["ct"] if x else self.tarif(dt.datetime.fromtimestamp(zeit, self.k.e.zone).date())["fest"]

    def liste(self, von: float, bis: float) -> list[list]:
        return [[x["zeit"], round(x["ct"], 2)] for x in self.sp.alle("SELECT zeit, ct FROM preis WHERE zeit>=? AND zeit<? ORDER BY zeit", int(von), int(bis))]

    def lage(self) -> dict:
        jetzt, q = time.time(), self.quelle()
        c = self.ct(jetzt)
        return {"quelle": q, "ct": round(c, 2) if c is not None else None, "tarif": {n: self.tarif()[n] for n in GRENZEN}}
