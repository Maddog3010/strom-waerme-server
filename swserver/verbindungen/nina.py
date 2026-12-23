"""NINA, direkt: Meldungen des Bevölkerungsschutzes für den Landkreis, auf den Ort genau geprüft."""
from __future__ import annotations

import os
import re

from . import orte
from .dienst import Aufgabe, Dienst, Stoerung, hole
from .dwd import STUFEN, sauber, zeit

VON = {"MOWAS": "Bevölkerungsschutz", "KATWARN": "KATWARN", "BIWAPP": "BIWAPP", "LHP": "Hochwasserzentrale", "POLICE": "Polizei", "DWD": "DWD"}


def ars(kreisnr: str) -> str:
    """NINA antwortet nur für ganze Kreise: fünf Stellen, dann Nullen. Berlin und Hamburg sind ein Gebiet."""
    return (kreisnr[:2] if kreisnr[:2] in ("02", "11") else kreisnr).ljust(12, "0")


class NINA(Dienst):
    name = "NINA"

    def __init__(self, k) -> None:
        super().__init__(k)
        self.url = os.environ.get("SW_NINA_URL", "https://warnung.bund.de/api31").rstrip("/")
        self.ort = k.verb.ort
        self.meldungen: list[dict] = []
        self.genau: dict[str, dict] = {}
        self.aufgaben = [Aufgabe("Meldungen", 300, self._meldungen)]

    async def _meldungen(self) -> None:
        liste = await hole(self.k.http, f"{self.url}/dashboard/{ars(self.ort['kreisnr'])}.json", wer="NINA")
        if not isinstance(liste, list):
            raise Stoerung("NINA kennt diesen Landkreis nicht." if liste is None else "NINA hat ein unerwartetes Format geschickt.")
        r, genau = [], {}
        for x in liste[:60]:
            p = x.get("payload") or {}
            d, i = p.get("data") or {}, str(p.get("id") or x.get("id") or "")
            if not re.fullmatch(r"[\w.\-]{3,120}", i) or str(d.get("msgType", "")).lower() == "cancel" or not d.get("headline"):
                continue
            stand = f"{p.get('hash')}{p.get('version')}"
            g = self.genau.get(i)
            if not g or g["stand"] != stand or not g["ganz"]:
                g = {"stand": stand, **await self._genau(i)}
            genau[i] = g
            r.append({"id": i, "von": VON.get(str(d.get("provider", "")).upper(), "NINA"), "titel": sauber((x.get("i18nTitle") or {}).get("de") or d["headline"]), "text": g["text"], "rat": g["rat"],
                      "stufe": STUFEN.get(str(d.get("severity", "")).lower(), 1), "ab": zeit(x.get("effective") or x.get("onset") or x.get("sent")), "bis": zeit(x.get("expires")), "hier": g["hier"]})
        self.meldungen, self.genau = r, genau

    async def _genau(self, i: str) -> dict:
        """Text und Gebiet. Fehlt beides, bleibt die Meldung trotzdem stehen, dann ohne Einzelheiten."""
        r = {"text": "", "rat": "", "hier": None, "ganz": True}
        try:
            d = await hole(self.k.http, f"{self.url}/warnings/{i}.json", wer="NINA")
            info = [x for x in (d or {}).get("info") or [] if isinstance(x, dict)]
            info = next((x for x in info if str(x.get("language", "")).upper().startswith("DE")), info[0] if info else {})
            r["text"], r["rat"] = sauber(info.get("description")), sauber(info.get("instruction"))
            r["hier"] = orte.liegt_in(await hole(self.k.http, f"{self.url}/warnings/{i}.geojson", wer="NINA"), self.ort["lat"], self.ort["lon"])
        except (Stoerung, AttributeError):
            r["ganz"] = False
        return r
