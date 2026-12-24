"""Fragt DWD und NINA wirklich ab, mit einem Beispielort. Läuft bei GitHub vor jeder Veröffentlichung.

  python -m werkzeuge.livetest
"""
from __future__ import annotations

import asyncio
import sys
import time
from types import SimpleNamespace

import aiohttp

from swserver.verbindungen import orte
from swserver.verbindungen.dwd import DWD
from swserver.verbindungen.nina import NINA


async def einmal(ort: str) -> list[str]:
    fehler = []
    async with aiohttp.ClientSession(headers={"User-Agent": "strom-waerme-server/livetest"}) as http:
        k = SimpleNamespace(http=http, verb=SimpleNamespace(ort=orte.suche(ort)[0]))
        d, n = DWD(k), NINA(k)
        for a in (*d.aufgaben, *n.aufgaben):
            await a.los()
            print(f"  {a.titel}: {a.fehler or 'ok'}")
            if a.fehler:
                fehler.append(f"{a.titel}: {a.fehler}")
        print(f"  gemessen: {d.messung}\n  jetzt laut Vorhersage: {d.stunde()}\n  Warngebiet: {d.zelle}, {len(d.warnungen)} Warnungen, {len(n.meldungen)} Meldungen")
        if d.radar:
            print(f"  Radar: {len(d.radar['bilder'])} Bilder, Stand vor {(time.time() - d.radar['stand']) / 60:.0f} Minuten, am Ort {[b['hier'] for b in d.radar['bilder']][::6]} mm/h, Regen in der Nähe: {d.radar['regen_in_der_naehe']}")
        if not d.radar or len(d.radar["bilder"]) < 20:
            fehler.append("Das Radar ist unvollständig.")
        if not d.messung:
            fehler.append("Keine Station liefert Messwerte.")
        elif not {"temp", "wind", "boeen", "druck"} <= d.messung.keys():
            fehler.append(f"In den Messwerten fehlt etwas: {sorted(d.messung)}")
        if not (s := d.stunde()) or not -40 < s["temp"] < 45:
            fehler.append("Die Vorhersage deckt die Gegenwart nicht ab.")
    return fehler


async def haupt() -> int:
    for ort in ("Würzburg", "Hamburg"):
        for n in range(3):
            print(ort)
            if not (f := await einmal(ort)):
                break
            await asyncio.sleep(20 if n < 2 else 0)
        else:
            print("\n".join(f))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(haupt()))
