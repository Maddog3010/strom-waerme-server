"""Regenradar des DWD (Produkt RV): Regen je km² in Schritten von fünf Minuten, zwei Stunden voraus.

Der DWD liefert ein tar mit 25 HDF5-Dateien. Jede enthält genau ein zlib-gepacktes Gitter aus 1200 × 1100 Zahlen.
Dafür braucht es keine HDF5-Bibliothek. Passt etwas nicht genau zu diesem Aufbau, gibt es eine Störung und nie ein falsches Bild.
"""
from __future__ import annotations

import datetime as dt
import gzip
import io
import json
import math
import re
import struct
import sys
import tarfile
import zlib
from bisect import bisect_right
from functools import lru_cache

from .dienst import Stoerung
from .orte import DATEN

BREITE, HOEHE, KANTE = 1100, 1200, 240            # KANTE: Ausschnitt um den Ort in km
ROH = BREITE * HOEHE * 4
GAIN = struct.pack("<d", 0.0009999999317806213)
KLASSEN = (.1, .5, 1, 2, 5, 10, 20, 40, 80)       # mm/h, für die Farben
LEER = 255

_E2 = 1 - (6356752.3142451802 / 6378137) ** 2
_E = math.sqrt(_E2)


def _t(p: float) -> float:
    return math.tan(math.pi / 4 - p / 2) / ((1 - _E * math.sin(p)) / (1 + _E * math.sin(p))) ** (_E / 2)


_K = 6378137 * math.cos(math.pi / 3) / math.sqrt(1 - _E2 * math.sin(math.pi / 3) ** 2) / _t(math.pi / 3)


def punkt(lat: float, lon: float) -> tuple[float, float]:
    """Spalte und Zeile im Gitter des DWD (polarstereografisch, 1 km)."""
    r, w = _K * _t(math.radians(lat)), math.radians(lon - 10)
    return (r * math.sin(w) + 543196.83521776402) / 1000, (r * math.cos(w) - 3622588.8619310018) / 1000


def _gitter(roh: bytes) -> memoryview:
    """Das gepackte Gitter finden: Nur der richtige zlib-Strom ergibt genau 1200 × 1100 Zahlen."""
    if roh[:8] != b"\x89HDF\r\n\x1a\n" or GAIN not in roh:
        raise Stoerung("Das Radar des DWD hat ein neues Format.")
    for m in re.finditer(rb"\x78[\x01\x5e\x9c\xda]", roh):
        d = zlib.decompressobj()
        try:
            x = d.decompress(roh[m.start():], ROH + 1)
        except zlib.error:
            continue
        if len(x) == ROH and d.eof:
            g = memoryview(x)
            if sys.byteorder != "little":
                import array
                a = array.array("I", x)
                a.byteswap()
                g = memoryview(a.tobytes())
            return g.cast("I")
    raise Stoerung("Das Radar des DWD hat ein neues Format.")


def mmh(v: int) -> float | None:
    """Rohwert zu mm je Stunde. Der DWD zählt Tausendstel mm in fünf Minuten."""
    return None if v == 0xFFFFFFFF else max(0.0, (v - 1) * .001 * 12)


@lru_cache(20000)
def _klasse(v: int) -> int:
    w = mmh(v)
    return LEER if w is None else bisect_right(KLASSEN, w)


def lies(roh: bytes, lat: float, lon: float) -> dict:
    """Alle Bilder: Ausschnitt um den Ort als Farbklassen und der Regen am Ort selbst (Mittel aus 3 × 3 km)."""
    x, y = punkt(lat, lon)
    sx, sy = round(x), round(y)
    if not (0 <= sx < BREITE and 0 <= sy < HOEHE):
        raise Stoerung("Der Ort liegt außerhalb des Radars.")
    links, oben, bilder = sx - KANTE // 2, sy - KANTE // 2, []
    try:
        with tarfile.open(fileobj=io.BytesIO(roh)) as t:
            for m in t:
                n = re.search(r"_(\d{8})_(\d{4})_(\d{3})", m.name)
                if not n or not m.isfile() or m.size > 8_000_000 or len(bilder) >= 40:
                    continue
                g = _gitter(t.extractfile(m).read())
                zeit = dt.datetime.strptime(n[1] + n[2], "%Y%m%d%H%M").replace(tzinfo=dt.timezone.utc).timestamp() + int(n[3]) * 60
                aus = bytearray(b"\xff" * (KANTE * KANTE))
                a, b = max(0, links), min(BREITE, links + KANTE)
                for zeile in range(max(0, oben), min(HOEHE, oben + KANTE)):
                    aus[(zeile - oben) * KANTE + a - links:(zeile - oben) * KANTE + b - links] = bytes(map(_klasse, g[zeile * BREITE + a:zeile * BREITE + b]))
                nah = [w for z in range(max(0, sy - 1), min(HOEHE, sy + 2)) for s in range(max(0, sx - 1), min(BREITE, sx + 2)) if (w := mmh(g[z * BREITE + s])) is not None]
                bilder.append({"zeit": int(zeit), "hier": round(sum(nah) / len(nah), 2) if nah else None, "bild": bytes(aus)})
    except (tarfile.TarError, EOFError, OSError, ValueError) as err:
        raise Stoerung("Das Radar des DWD ist nicht lesbar.") from err
    if not bilder:
        raise Stoerung("Das Radar des DWD enthält keine Bilder.")
    bilder.sort(key=lambda b: b["zeit"])
    nass = any(any(0 < v < LEER for v in b["bild"]) for b in bilder[:1] + bilder[-1:])
    return {"bilder": bilder, "regen_in_der_naehe": nass, "links": links, "oben": oben}


def regen(bilder: list[dict], jetzt: float) -> dict | None:
    """Beginn, Dauer und Stärke am Ort. Pausen bis zehn Minuten zählen mit."""
    l = [b for b in bilder if b["hier"] is not None and b["zeit"] > jetzt - 300]
    if len(l) < 6:
        return None
    nass = [b for b in l if b["hier"] >= .1]
    reihe = [[b["zeit"], b["hier"]] for b in l]
    if not nass:
        return {"art": "trocken", "bis": l[-1]["zeit"], "reihe": reihe}
    ab = bis = nass[0]["zeit"]
    for b in nass[1:]:
        if b["zeit"] - bis > 900:
            break
        bis = b["zeit"]
    spitze = max(b["hier"] for b in nass if b["zeit"] <= bis)
    return {"art": "jetzt" if ab <= jetzt + 60 else "kommt", "ab": ab, "bis": bis, "offen": bis >= l[-1]["zeit"], "spitze": spitze, "menge": round(sum(b["hier"] for b in l if ab <= b["zeit"] <= bis) / 12, 1),
            "staerke": "leicht" if spitze < 2.5 else "mäßig" if spitze < 10 else "stark" if spitze < 50 else "sehr stark", "reihe": reihe}


@lru_cache(1)
def _karte() -> dict:
    return json.loads(gzip.decompress((DATEN / "karte.gz").read_bytes()))


@lru_cache(4)
def karte(links: int, oben: int) -> dict:
    """Grenzen und Städte im Ausschnitt, in km ab der linken oberen Ecke."""
    r: dict = {}
    for n in ("kreise", "laender", "nachbarn"):
        r[n] = []
        for z in _karte()[n]:
            x = y = 0
            p = []
            for i in range(0, len(z), 2):
                x += z[i]
                y += z[i + 1]
                p.append((x / 2 - links, y / 2 - oben))
            teil: list = []
            for a, b in zip(p, p[1:]):                # nur die Stücke, die den Ausschnitt berühren
                if max(a[0], b[0]) < -5 or min(a[0], b[0]) > KANTE + 5 or max(a[1], b[1]) < -5 or min(a[1], b[1]) > KANTE + 5:
                    if len(teil) > 1:
                        r[n].append(teil)
                    teil = []
                    continue
                if not teil:
                    teil = [a]
                teil.append(b)
            if len(teil) > 1:
                r[n].append(teil)
    staedte: list = []
    for name, x, y, _ in _karte()["orte"]:           # die größten zuerst, mit Abstand zueinander und zum eigenen Ort
        x, y = round(x - links, 1), round(y - oben, 1)
        if 12 < x < KANTE - 25 and 12 < y < KANTE - 12 and math.hypot(x - KANTE / 2, y - KANTE / 2) > 24 and all(abs(x - a) > 42 or abs(y - b) > 15 for _, a, b in staedte):
            staedte.append((name, x, y))
        if len(staedte) == 11:
            break
    return {**r, "orte": staedte}
