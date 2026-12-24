"""Tibber: Strompreise direkt über die offizielle Schnittstelle. Der Server fragt nur Preise ab.

Der Schlüssel gilt für das ganze Tibber-Konto. Er bleibt in der Datenbank und steht in keiner Antwort und keinem Bericht.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import random
import re
import time

import aiohttp

from .dienst import Aufgabe, Dienst, Stoerung

FALSCH = "Tibber nimmt den Schlüssel nicht an. Lege bei Tibber einen neuen an und verbinde noch einmal."
VIERTEL = 900
HAEUSER = "{viewer{homes{id appNickname address{address1 city} currentSubscription{status priceInfo{current{currency}}}}}}"
PREISE = "query($h:ID!){viewer{home(id:$h){currentSubscription{status priceInfo(resolution:QUARTER_HOURLY){today{total startsAt currency}tomorrow{total startsAt currency}}%s}}}}"
FRUEHER = " priceInfoRange(resolution:QUARTER_HOURLY,last:672){nodes{total startsAt currency}}"         # sieben Tage, mehr gibt Tibber nicht auf einmal


async def frage(http: aiohttp.ClientSession, schluessel: str, q: str, **werte) -> dict:
    """Fehler kommen als Text für den Benutzer. Der Schlüssel steht nie darin."""
    url = os.environ.get("SW_TIBBER_URL", "https://api.tibber.com") + "/v1-beta/gql"
    try:
        async with http.post(url, json={"query": q, "variables": werte}, headers={"Authorization": "Bearer " + schluessel}, timeout=aiohttp.ClientTimeout(total=20), allow_redirects=False) as a:
            roh = await a.content.read(2_000_000)
            if a.status == 429:
                raise Stoerung("Tibber bittet um eine Pause. Der Server versucht es später wieder.")
            if a.status in (401, 403):
                raise Stoerung(FALSCH)
            while not a.content.at_eof():
                roh += await a.content.read(65536)
                if len(roh) > 2_000_000:
                    raise Stoerung("Die Antwort von Tibber ist zu groß.")
            status = a.status
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
        raise Stoerung("Tibber ist nicht erreichbar.") from err
    try:
        d = json.loads(roh)
        fehler = d.get("errors") or []
    except (ValueError, AttributeError) as err:
        raise Stoerung(f"Tibber antwortet mit Fehler {status}." if status != 200 else "Tibber hat eine unlesbare Antwort geschickt.") from err
    if any((f.get("extensions") or {}).get("code") == "UNAUTHENTICATED" for f in fehler if isinstance(f, dict)):
        raise Stoerung(FALSCH)
    if status != 200 or fehler or not isinstance((d.get("data") or {}).get("viewer"), dict):
        raise Stoerung("Tibber konnte die Anfrage nicht beantworten.")
    return d["data"]["viewer"]


def pruefe_form(schluessel: str) -> str:
    s = "".join(schluessel.split())
    if not re.fullmatch(r"[\w.\-]{20,400}", s, re.ASCII):
        raise Stoerung("Das ist kein Schlüssel von Tibber. Kopiere ihn vollständig.")
    return s


async def haeuser(http: aiohttp.ClientSession, schluessel: str) -> list[dict]:
    """Alle Häuser mit laufendem Vertrag. Ohne Vertrag gibt es keine Preise."""
    r = []
    for h in (await frage(http, schluessel, HAEUSER)).get("homes") or []:
        v = (h or {}).get("currentSubscription") or {}
        a = h.get("address") or {}
        if isinstance(h.get("id"), str) and v.get("status") == "running":
            waehrung = ((v.get("priceInfo") or {}).get("current") or {}).get("currency")
            if waehrung not in (None, "EUR"):
                continue
            r.append({"id": h["id"], "name": " ".join(str(h.get("appNickname") or a.get("address1") or "Zuhause").split())[:60], "ort": str(a.get("city") or "")[:60]})
    if not r:
        raise Stoerung("In diesem Konto gibt es keinen laufenden Stromvertrag mit Preisen in Euro.")
    return r


def lies(l: list[dict]) -> dict[int, float]:
    """Preise in Cent je Viertelstunde. Ältere Stundenpreise gelten für alle vier Viertel."""
    p = {}
    for x in l:
        try:
            if x.get("currency") in (None, "EUR") and isinstance(x["total"], (int, float)):
                p[int(dt.datetime.fromisoformat(x["startsAt"]).timestamp())] = float(x["total"]) * 100
        except (KeyError, TypeError, ValueError):
            continue
    r, z = {}, sorted(p)
    for i, t in enumerate(z):
        weit = z[i + 1] - t if i + 1 < len(z) else t - z[i - 1] if i else VIERTEL
        weit = 3600 if weit == 3600 else VIERTEL
        if t % VIERTEL == 0:
            r.update({t + n: round(p[t], 4) for n in range(0, weit, VIERTEL)})
    return r


class Tibber(Dienst):
    name = "Tibber"

    def __init__(self, k, haus: str, schluessel: str) -> None:
        super().__init__(k)
        self.haus, self._s = haus, schluessel
        self.preise: dict[int, float] = {}
        self.nummer = 0                                   # zählt hoch, wenn neue Preise da sind
        self._frueher = 0.0
        self.a = Aufgabe("Preise", 3600, self._hole, pause=300)
        self.aufgaben = [self.a]

    async def _hole(self) -> None:
        weit = time.time() - self._frueher > 86400
        v = ((await frage(self.k.http, self._s, PREISE % (FRUEHER if weit else ""), h=self.haus)).get("home") or {}).get("currentSubscription") or {}
        pi = v.get("priceInfo") or {}
        neu = lies([*((v.get("priceInfoRange") or {}).get("nodes") or []), *(pi.get("today") or []), *(pi.get("tomorrow") or [])])
        if not neu:
            raise Stoerung("Tibber liefert gerade keine Preise." if v.get("status") == "running" else "Der Stromvertrag bei Tibber läuft nicht mehr.")
        if weit:
            self._frueher = time.time()
        alt, ab = self.preise, time.time() - 8 * 86400
        self.preise = {t: c for t, c in {**alt, **neu}.items() if t > ab}
        if self.preise != alt:
            self.nummer += 1
        # Die Preise für morgen kommen am frühen Nachmittag. Bis sie da sind, fragt der Server öfter, jeder zu einer anderen Zeit.
        jetzt = dt.datetime.now(self.k.e.zone)
        self.a.alle = (600 if jetzt.hour >= 13 and not pi.get("tomorrow") else 3600) + random.randrange(300)
