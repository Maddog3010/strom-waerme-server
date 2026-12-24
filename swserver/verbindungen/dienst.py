"""Grundlage aller Verbindungen: läuft dauernd, merkt sich Stand und Fehler, versucht es nach einer Störung von selbst wieder."""
from __future__ import annotations

import asyncio
import logging
import time

import aiohttp

LOG = logging.getLogger("stromwaerme.verbindung")


class Stoerung(Exception):
    """Text für den Benutzer. `endgueltig`: Von selbst wird das nicht wieder gut, etwa bei einem falschen Schlüssel."""

    def __init__(self, text: str, endgueltig: bool = False) -> None:
        super().__init__(text)
        self.endgueltig = endgueltig


async def hole(http: aiohttp.ClientSession, url: str, *, wer: str, params: dict | None = None, json: bool = True, grenze: int = 12_000_000, sek: float = 30):
    """Eine Antwort holen. 404 gibt None zurück, alles andere außer 200 ist eine Störung."""
    try:
        async with http.get(url, params=params, timeout=aiohttp.ClientTimeout(total=sek), allow_redirects=True) as a:
            if a.status == 404:
                return None
            if a.status != 200:
                raise Stoerung(f"{wer} antwortet mit Fehler {a.status}.")
            roh = bytearray()
            async for b in a.content.iter_chunked(1 << 16):
                roh += b
                if len(roh) > grenze:
                    raise Stoerung(f"Die Antwort von {wer} ist zu groß.")
        if not json:
            return bytes(roh)
        import json as j
        return j.loads(roh)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
        raise Stoerung(f"{wer} ist nicht erreichbar.") from err
    except ValueError as err:
        raise Stoerung(f"{wer} hat eine unlesbare Antwort geschickt.") from err


class Aufgabe:
    """Ein regelmäßiger Abruf mit eigenem Stand."""

    def __init__(self, titel: str, alle: int, f, pause: int = 0) -> None:
        self.titel, self.alle, self.f, self.pause = titel, alle, f, pause      # pause: Wartezeit nach einem Fehler, sonst wächst sie
        self.gut, self.dran, self.fehler, self.daneben = 0.0, 0.0, "", 0

    @property
    def frisch(self) -> bool:
        return bool(self.gut) and time.time() - self.gut < self.alle * 3 + 60

    async def los(self) -> bool:
        try:
            await self.f()
            self.gut, self.fehler, self.daneben = time.time(), "", 0
        except Stoerung as err:
            self.fehler = str(err)
        except Exception:  # noqa: BLE001 – ein unerwartetes Format darf die Verbindung nicht beenden
            LOG.exception("%s: Abruf fehlgeschlagen", self.titel)
            self.fehler = "Die Antwort hat ein unerwartetes Format."
        if self.fehler:
            self.daneben += 1
        self.dran = time.time() + ((self.pause or min(self.alle, 30 * 2 ** min(self.daneben, 5))) if self.fehler else self.alle)
        return not self.fehler


class Dienst:
    """Ein Dienst im Internet, der regelmäßig abgefragt wird."""

    name = ""

    def __init__(self, k) -> None:
        self.k = k
        self.aufgaben: list[Aufgabe] = []
        self.weck = asyncio.Event()

    async def lauf(self) -> None:
        while True:
            faellig = [a for a in self.aufgaben if a.dran <= time.time()]
            for a in faellig:
                await a.los()
            if faellig:
                self.k.melde_werte()
            self.weck.clear()
            try:
                await asyncio.wait_for(self.weck.wait(), max(1, min(a.dran for a in self.aufgaben) - time.time()))
            except asyncio.TimeoutError:
                pass

    def stand(self) -> dict:
        f = next((a for a in self.aufgaben if a.fehler), None)
        gut = max((a.gut for a in self.aufgaben), default=0)
        if f:
            return {"art": "gestoert", "text": f.fehler, "zeit": int(f.gut)}
        return {"art": "ok" if gut else "verbindet", "text": "", "zeit": int(gut)}
