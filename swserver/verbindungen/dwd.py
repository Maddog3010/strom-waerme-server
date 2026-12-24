"""Deutscher Wetterdienst, direkt: Messwerte, Vorhersage (MOSMIX) und amtliche Warnungen für einen Ort."""
from __future__ import annotations

import asyncio
import datetime as dt
import gzip
import io
import os
import re
import time
import zipfile
from xml.etree import ElementTree

from . import orte, radar
from .dienst import Aufgabe, Dienst, Stoerung, hole

UTC = dt.timezone.utc
NS = "{https://opendata.dwd.de/weather/lib/pointforecast_dwd_extension_V1_0.xsd}"
MESSUNG = {"temp": "dry_bulb_temperature_at_2_meter_above_ground", "feuchte": "relative_humidity", "wind": "mean_wind_speed_during last_10_min_at_10_meters_above_ground",
           "boeen": "maximum_wind_speed_last_hour", "richtung": "mean_wind_direction_during_last_10 min_at_10_meters_above_ground", "regen": "precipitation_amount_last_hour",
           "druck": "pressure_reduced_to_mean_sea_level"}
STUFEN = {"minor": 1, "moderate": 2, "severe": 3, "extreme": 4}


def zahl(s: str | None) -> float | None:
    try:
        v = float((s or "").strip().replace(",", "."))
    except ValueError:
        return None
    return v if v == v and abs(v) < 1e7 else None


def lies_messung(roh: bytes) -> dict | None:
    """Neueste Zeile, in der eine Temperatur steht. Kopfzeilen mit Einheiten fallen heraus, weil dort kein Datum steht."""
    zeilen = [z.split(";") for z in roh.decode("latin-1").splitlines() if z]
    if not zeilen:
        return None
    kopf = [x.strip() for x in zeilen[0]]
    best = None
    for z in zeilen[1:]:
        if len(z) < 3 or not re.fullmatch(r"\d\d\.\d\d\.\d\d", z[0].strip()) or not re.fullmatch(r"\d\d:\d\d", z[1].strip()):
            continue
        t = dt.datetime.strptime(f"{z[0].strip()} {z[1].strip()}", "%d.%m.%y %H:%M").replace(tzinfo=UTC).timestamp()
        d = dict(zip(kopf, z))
        w = {n: v for n, s in MESSUNG.items() if (v := zahl(d.get(s))) is not None}
        if "temp" in w and (not best or t > best["zeit"]):
            best = {"zeit": int(t), **w}
    return best


def lies_vorhersage(roh: bytes) -> list[dict]:
    """MOSMIX: Stunde für Stunde, umgerechnet in °C, km/h und mm."""
    try:
        with zipfile.ZipFile(io.BytesIO(roh)) as z:
            i = z.infolist()[0]
            if i.file_size > 20_000_000:
                raise Stoerung("Die Vorhersage des DWD ist zu groß.")
            xml = z.read(i)
        if b"<!ENTITY" in xml[:4000]:
            raise ValueError
        baum = ElementTree.fromstring(xml)
    except (zipfile.BadZipFile, ElementTree.ParseError, IndexError, ValueError) as err:
        raise Stoerung("Die Vorhersage des DWD ist nicht lesbar.") from err
    zeiten = [dt.datetime.fromisoformat(t.text.strip()).timestamp() for t in baum.iter(NS + "TimeStep") if t.text]
    reihe = {f.get(NS + "elementName"): [zahl(x) for x in (f.findtext(NS + "value") or "").split()] for f in baum.iter(NS + "Forecast")}

    def w(name, i, mal=1.0, plus=0.0, stellen=1):
        r = reihe.get(name) or []
        return round(r[i] * mal + plus, stellen) if i < len(r) and r[i] is not None else None
    r = []
    for i, t in enumerate(zeiten):
        code = w("ww", i, stellen=0)
        r.append({"zeit": int(t), "temp": w("TTT", i, plus=-273.15), "wind": w("FF", i, 3.6, stellen=0), "boeen": w("FX1", i, 3.6, stellen=0), "richtung": w("DD", i, stellen=0),
                  "regen": w("RR1c", i), "druck": w("PPPP", i, 0.01, stellen=0), "wolken": w("N", i, stellen=0), "hell": (w("Rad1h", i) or 0) > 0, "code": int(code) if code is not None else None})
    if not any(x["temp"] is not None for x in r):
        raise Stoerung("In der Vorhersage des DWD fehlen die Temperaturen.")
    return r


def zeit(s: object) -> int:
    try:
        t = dt.datetime.fromisoformat(str(s))
        return int((t if t.tzinfo else t.replace(tzinfo=UTC)).timestamp())
    except ValueError:
        return 0


def lies_warnungen(d: object) -> list[dict]:
    if not isinstance(d, dict) or not isinstance(d.get("features"), list):
        raise Stoerung("Die Warnungen des DWD haben ein unerwartetes Format.")
    r = []
    for f in d["features"]:
        p = {str(a).lower(): b for a, b in (f.get("properties") or {}).items()}
        if str(p.get("status", "")).lower() == "test" or str(p.get("msgtype", "")).lower() == "cancel" or not (p.get("headline") or p.get("event")):
            continue
        r.append({"id": "dwd-" + str(p.get("identifier") or f"{p.get('ec_ii')}-{p.get('onset')}"), "von": "DWD", "titel": sauber(p.get("headline") or p.get("event")), "text": sauber(p.get("description")),
                  "rat": sauber(p.get("instruction")), "stufe": STUFEN.get(str(p.get("severity", "")).lower(), 1), "ab": zeit(p.get("onset")), "bis": zeit(p.get("expires"))})
    return r


def sauber(s: object) -> str:
    """Text ohne HTML. Eine Warnung bleibt immer vollständig."""
    import html
    t = re.sub(r"<br\s*/?>|</p>", "\n", str(s or ""), flags=re.I)
    return re.sub(r"[ \t]*\n\s*", "\n", html.unescape(re.sub(r"<[^>]+>", "", t))).strip()[:8000]


class DWD(Dienst):
    name = "DWD"

    def __init__(self, k) -> None:
        super().__init__(k)
        self.offen = os.environ.get("SW_DWD_URL", "https://opendata.dwd.de").rstrip("/")
        self.karte = os.environ.get("SW_DWD_KARTE_URL", "https://maps.dwd.de").rstrip("/")
        self.ort = k.verb.ort
        self.messung: dict | None = None
        self.mess_ort: dict | None = None
        self.stunden: list[dict] = []
        self.vorher_ort: dict | None = None
        self.warnungen: list[dict] = []
        self.zelle: tuple[str, str, str] | None = None
        self.a_warn = Aufgabe("Warnungen", 300, self._warnungen)
        self.a_mess = Aufgabe("Messwerte", 600, self._messung)
        self.a_vor = Aufgabe("Vorhersage", 3600, self._vorhersage)
        self.radar: dict | None = None
        self.radar_paket = b""
        self.radar_gesehen = 0.0
        self.a_radar = Aufgabe("Radar", 300, self._radar)
        self.aufgaben = [self.a_warn, self.a_mess, self.a_vor, self.a_radar]

    async def _messung(self) -> None:
        for s in orte.stationen(self.ort["lat"], self.ort["lon"], messung=True):
            roh = await hole(self.k.http, f"{self.offen}/weather/weather_reports/poi/{s['id']:_<5}-BEOB.csv", wer="Der DWD", json=False)
            m = lies_messung(roh) if roh else None
            if m and time.time() - m["zeit"] < 3 * 3600:
                self.messung, self.mess_ort = m, s
                return
        self.messung = self.mess_ort = None        # die Vorhersage springt ein

    async def _vorhersage(self) -> None:
        for s in orte.stationen(self.ort["lat"], self.ort["lon"]):
            roh = await hole(self.k.http, f"{self.offen}/weather/local_forecasts/mos/MOSMIX_L/single_stations/{s['id']}/kml/MOSMIX_L_LATEST_{s['id']}.kmz", wer="Der DWD", json=False)
            if roh:
                self.stunden, self.vorher_ort = await asyncio.to_thread(lies_vorhersage, roh), s
                return
        raise Stoerung("In der Nähe gibt es keine Vorhersage des DWD.")

    async def _radar(self) -> None:
        """Alle fünf Minuten, solange in der Nähe Regen fällt, bald Regen kommt oder jemand zuschaut. Sonst reicht alle halbe Stunde, denn jedes Bild reicht zwei Stunden voraus."""
        t = int((time.time() - 150) // 300 * 300)
        for i in range(4):
            name = dt.datetime.fromtimestamp(t - i * 300, UTC).strftime("composite_rv_%Y%m%d_%H%M.tar")
            roh = await hole(self.k.http, f"{self.offen}/weather/radar/composite/rv/{name}", wer="Das Radar des DWD", json=False, grenze=30_000_000)
            if roh:
                break
        else:
            raise Stoerung("Das Radar des DWD liefert gerade keine Bilder.")
        r = await asyncio.to_thread(radar.lies, roh, self.ort["lat"], self.ort["lon"])
        self.radar_paket = await asyncio.to_thread(gzip.compress, b"".join(b.pop("bild") for b in r["bilder"]), 6)
        self.radar = {**r, "stand": r["bilder"][0]["zeit"]}
        bald = any((s["regen"] or 0) > 0 for s in self.stunden if 0 <= s["zeit"] - time.time() <= 3 * 3600)
        self.a_radar.alle = 300 if r["regen_in_der_naehe"] or bald or time.time() - self.radar_gesehen < 600 else 1800

    def schaut_radar(self) -> None:
        self.radar_gesehen = time.time()
        if time.time() - self.a_radar.gut > 400 and not self.a_radar.fehler and self.a_radar.gut:
            self.a_radar.dran = 0
            self.weck.set()

    async def _frage(self, typ: str, filter_: str) -> dict:
        d = await hole(self.k.http, f"{self.karte}/geoserver/dwd/ows", wer="Der Warndienst des DWD", params={
            "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeName": "dwd:" + typ, "CQL_FILTER": filter_, "outputFormat": "application/json"})
        if not isinstance(d, dict) or not isinstance(d.get("features"), list):
            raise Stoerung("Die Warnungen des DWD haben ein unerwartetes Format.")
        return d

    async def _warnungen(self) -> None:
        if not self.zelle:
            punkt = f"CONTAINS(SHAPE, Point({self.ort['lat']} {self.ort['lon']}))"
            for gebiet, warnung, feld in (("Warngebiete_Gemeinden", "Warnungen_Gemeinden", "WARNCELLID"), ("Warngebiete_Kreise", "Warnungen_Landkreise", "GC_WARNCELLID")):
                f = (await self._frage(gebiet, punkt))["features"]
                if f and str(i := (f[0].get("properties") or {}).get("WARNCELLID", "")).isdigit():
                    self.zelle = (warnung, f"{feld}='{i}'", str(f[0]["properties"].get("NAME", "")))
                    break
            else:
                raise Stoerung("Der DWD kennt für diesen Ort kein Warngebiet.")
        self.warnungen = lies_warnungen(await self._frage(self.zelle[0], self.zelle[1]))

    def stunde(self, jetzt: float | None = None) -> dict | None:
        """Die Vorhersage für jetzt. Nur, wenn sie die Gegenwart noch abdeckt."""
        t = jetzt or time.time()
        nah = min(self.stunden, key=lambda s: abs(s["zeit"] - t), default=None)
        return nah if nah and abs(nah["zeit"] - t) <= 5400 else None
