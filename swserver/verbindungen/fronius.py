"""Fronius, direkt im Heimnetz über die Solar API. Der Server liest nur.

Vorzeichen des Herstellers: P_Grid + Bezug, − Einspeisung · P_Akku + entlädt, − lädt.
Der Hersteller erlaubt höchstens alle vier Sekunden eine Anfrage.
"""
from __future__ import annotations

import asyncio
import html
import ipaddress
import re
import socket
import time
from urllib.parse import urlsplit

import aiohttp

from .dienst import Aufgabe, Dienst, Stoerung, hole

ABSTAND = 4.0
AUS = "Dieses Gerät gibt seine Werte noch nicht frei. Öffne seine Seite im Browser und schalte unter Kommunikation die „Solar API“ ein."


def adresse(s: str) -> str:
    s = s.strip()
    u = urlsplit(s if re.match(r"https?://", s, re.I) else "http://" + s)
    try:
        port = u.port
    except ValueError:
        port = -1
    if not s or port == -1 or not u.hostname or u.username or not re.fullmatch(r"[\w.\-]+", u.hostname):
        raise Stoerung("Die Adresse stimmt nicht. Richtig wäre zum Beispiel 192.168.1.20.")
    return f"{u.scheme.lower()}://{u.hostname}{f':{port}' if port else ''}"


async def frage(http: aiohttp.ClientSession, url: str, was: str):
    d = await hole(http, f"{url}/solar_api/v1/{was}", wer="Fronius", grenze=500_000, sek=8)
    if d is None:
        raise Stoerung(AUS)
    try:
        st = d["Head"]["Status"]
        if st["Code"] != 0:
            raise Stoerung("Fronius meldet: " + (sauber(st.get("UserMessage") or st.get("Reason")) or f"Fehler {st['Code']}")[:120])
        return d["Body"]["Data"]
    except (KeyError, TypeError) as err:
        raise Stoerung("Unter dieser Adresse antwortet etwas anderes als Fronius.") from err


def sauber(x: object) -> str:
    return " ".join(html.unescape(str(x or "")).split())[:60]


def zahl(x: object) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x else None


def lies_fluss(d: dict) -> dict:
    s = d["Site"]
    soc = next((v for i in (d.get("Inverters") or {}).values() if (v := zahl(i.get("SOC"))) is not None), None)
    return {"netz": zahl(s.get("P_Grid")), "solar": zahl(s.get("P_PV")), "akku": zahl(s.get("P_Akku")), "ladung": soc, "ertrag": zahl(s.get("E_Total"))}


def lies_zaehler(d: dict) -> dict | None:
    """Der Zähler am Netzanschluss (Ort 0). Zähler hinter einzelnen Geräten zählen nicht."""
    for z in d.values() if isinstance(d, dict) else []:
        if isinstance(z, dict) and zahl(z.get("Meter_Location_Current")) in (0.0, None) and z.get("Enable", 1):
            return {"name": sauber((z.get("Details") or {}).get("Model")) or "Smart Meter", "bezug": zahl(z.get("EnergyReal_WAC_Plus_Absolute")), "einspeisung": zahl(z.get("EnergyReal_WAC_Minus_Absolute"))}
    return None


async def pruefe(http: aiohttp.ClientSession, url: str) -> dict:
    """Vor dem Verbinden: Ist es ein Fronius, und hat er einen Zähler?"""
    f = lies_fluss(await frage(http, url, "GetPowerFlowRealtimeData.fcgi"))
    return {"zaehler": f["netz"] is not None}


class Fronius(Dienst):
    name = "Fronius"

    def __init__(self, k, url: str) -> None:
        super().__init__(k)
        self.url, self._zuletzt = url, 0.0
        self.fluss: dict | None = None
        self.fluss_zeit = 0.0
        self.zaehler: dict | None = None
        self.zaehler_zeit = 0.0
        self.geraet = ""
        self.a_fluss = Aufgabe("Leistung", 10, self._fluss, pause=60)
        self.a_zaehler = Aufgabe("Zähler", 60, self._zaehler, pause=60)
        self.a_geraet = Aufgabe("Gerät", 6 * 3600, self._geraet, pause=600)
        self.aufgaben = [self.a_fluss, self.a_zaehler, self.a_geraet]

    async def _frage(self, was: str):
        await asyncio.sleep(max(0.0, self._zuletzt + ABSTAND - time.monotonic()))
        try:
            return await frage(self.k.http, self.url, was)
        finally:
            self._zuletzt = time.monotonic()

    async def _fluss(self) -> None:
        self.fluss = lies_fluss(await self._frage("GetPowerFlowRealtimeData.fcgi"))
        self.fluss_zeit = time.time()

    async def _zaehler(self) -> None:
        self.zaehler = lies_zaehler(await self._frage("GetMeterRealtimeData.cgi?Scope=System"))
        self.zaehler_zeit = time.time()

    async def _geraet(self) -> None:
        d = await self._frage("GetInverterInfo.cgi")
        self.geraet = next((n for x in d.values() if (n := sauber(x.get("CustomName")))), "")

    @property
    def jetzt(self) -> dict | None:
        """Werte, die höchstens 45 Sekunden alt sind."""
        return self.fluss if self.fluss and time.time() - self.fluss_zeit < 45 else None

    def stand(self) -> dict:
        a = self.a_fluss                                  # nur die Leistung entscheidet, ob die Verbindung steht
        return {"art": "gestoert" if a.fehler else "ok" if a.gut else "verbindet", "text": a.fehler, "zeit": int(a.gut)}


# ---- Suche
def _netze(hinweise: list[str]) -> list[ipaddress.IPv4Network]:
    """Die privaten /24-Netze rund um bekannte Adressen: der Server selbst, Home Assistant, die Seite im Browser."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))                   # schickt nichts, verrät nur die eigene Adresse
            hinweise = [*hinweise, s.getsockname()[0]]
    except OSError:
        pass
    r = []
    for h in hinweise:
        try:
            a = ipaddress.IPv4Address(h)
        except ValueError:
            continue
        if a.is_private and not a.is_loopback and not a.is_link_local and (n := ipaddress.IPv4Network(f"{a}/24", strict=False)) not in r:
            r.append(n)
    return r[:3]


async def suche(http: aiohttp.ClientSession, bekannt: list[str], hinweise: list[str]) -> list[dict]:
    """Erst Adressen, die Home Assistant kennt. Sonst jede Adresse im Heimnetz einmal fragen."""
    schloss = asyncio.Semaphore(64)

    async def probiere(url: str) -> dict | None:
        async with schloss:
            try:
                async with http.get(url + "/solar_api/GetAPIVersion.cgi", timeout=aiohttp.ClientTimeout(total=2.5), allow_redirects=False) as a:
                    if a.status == 200 and b'"BaseURL"' in await a.content.read(2000):
                        return {"adresse": urlsplit(url).netloc}
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                pass
        return None

    async def alle(urls: list[str]) -> list[dict]:
        return [x for x in await asyncio.gather(*(probiere(u) for u in urls)) if x]
    if bekannt and (r := await alle(bekannt)):
        return r
    return await alle([f"http://{a}" for n in _netze(hinweise) for a in n.hosts()])
