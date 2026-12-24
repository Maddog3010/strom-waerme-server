"""Orte in Deutschland, ohne Abruf im Internet: Suche, Landkreis und nächste DWD-Stationen."""
from __future__ import annotations

import gzip
import json
import math
from functools import lru_cache
from pathlib import Path

DATEN = Path(__file__).resolve().parent.parent / "daten"


def _platt(s: str) -> str:
    s = s.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("-", " "), (".", " "), ("/", " ")):
        s = s.replace(a, b)
    return " ".join(s.split()).replace("sankt ", "st ")


@lru_cache(1)
def _orte() -> tuple[dict[str, str], list[tuple]]:
    kreise, orte = gzip.decompress((DATEN / "orte.gz").read_bytes()).decode().split("\n\n")
    k = dict(z.split("\t") for z in kreise.split("\n"))
    return k, [(p, n, kr, float(la), float(lo), _platt(n)) for p, n, kr, la, lo in (z.split("\t") for z in orte.split("\n"))]


@lru_cache(1)
def _stationen() -> dict[str, list]:
    return json.loads((DATEN / "stationen.json").read_text("utf-8"))


def _als_ort(i: int) -> dict:
    k, o = _orte()
    p, n, kr, la, lo, _ = o[i]
    return {"id": f"{p}-{i}", "plz": p, "name": n, "kreis": k[kr], "kreisnr": kr, "lat": la, "lon": lo}


def suche(q: str, zahl: int = 12) -> list[dict]:
    """„97070“, „würzburg“ oder „97070 würz“. Genaue Treffer zuerst, jeder Ort eines Kreises nur einmal."""
    teile = _platt(q[:60]).split()
    plz = next((t for t in teile if t.isdigit()), "")
    name = " ".join(t for t in teile if not t.isdigit())
    if len(plz) < 3 and len(name) < 2:
        return []
    treffer, da = [], set()
    for i, (p, n, kr, _, _, flach) in enumerate(_orte()[1]):
        if plz and not p.startswith(plz):
            continue
        rang = 0
        if name:
            rang = 0 if flach == name else 1 if flach.startswith(name) else 2 if (" " + name) in flach else 9
            if rang == 9:
                continue
        treffer.append((rang, len(flach) if name else 0, p, i, (n, kr, p if plz else "")))
    r = []
    for *_, i, k in sorted(treffer):
        if k not in da:
            da.add(k)
            r.append(_als_ort(i))
            if len(r) == zahl:
                break
    return r


def ort(i: str) -> dict | None:
    p, _, n = str(i).partition("-")
    try:
        o = _als_ort(int(n[:7])) if n.isdigit() else None
    except IndexError:
        return None
    return o if o and o["plz"] == p else None


@lru_cache(1)
def _umlaute() -> dict[str, str]:
    return {flach: n for _, n, _, _, _, flach in reversed(_orte()[1])}


def km(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    a, b, c = math.radians(a_lat), math.radians(b_lat), math.radians(b_lon - a_lon)
    return 6371 * 2 * math.asin(math.sqrt(math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(c / 2) ** 2))


def stationen(lat: float, lon: float, messung: bool = False, zahl: int = 4) -> list[dict]:
    """Die nächsten Stationen. Mit `messung` nur solche, die gemessene Werte melden. Bergstationen weit über ihrer Umgebung zählen nach hinten."""
    alle = [{"id": i, "name": _umlaute().get(_platt(s[0]), s[0]), "km": round(km(lat, lon, s[1], s[2]), 1), "hoehe": s[3]} for i, s in _stationen().items() if (s[4] or not messung) and abs(s[1] - lat) < 1.5]
    nah = sorted(alle, key=lambda s: s["km"])[:12]
    if not nah:
        return []
    mitte = sorted(s["hoehe"] for s in nah)[len(nah) // 2]
    return sorted(nah, key=lambda s: s["km"] + (40 if s["hoehe"] - mitte > 400 else 0))[:zahl]


def _im_ring(x: float, y: float, ring: list) -> bool:
    drin = False
    for (x1, y1, *_), (x2, y2, *_) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            drin = not drin
    return drin


def liegt_in(geo: object, lat: float, lon: float) -> bool | None:
    """Liegt der Ort in einem GeoJSON-Gebiet? None, wenn kein Gebiet dabei ist."""
    flaechen: list = []

    def sammle(g):
        if not isinstance(g, dict):
            return
        for x in [*(g.get("features") or []), *(g.get("geometries") or []), g.get("geometry")]:
            sammle(x)
        c = g.get("coordinates")
        if g.get("type") == "Polygon" and c:
            flaechen.append(c)
        elif g.get("type") == "MultiPolygon" and c:
            flaechen.extend(c)
    try:
        sammle(geo)
        return any(_im_ring(lon, lat, f[0]) and not any(_im_ring(lon, lat, loch) for loch in f[1:]) for f in flaechen) if flaechen else None
    except (TypeError, ValueError, IndexError):
        return None
