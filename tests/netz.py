"""Spielt DWD und NINA mit den Formaten der echten Dienste. Zeiten liegen immer um jetzt herum."""
import datetime as dt
import io
import zipfile

from aiohttp import web

UTC = dt.timezone.utc
KOPF = ["surface observations", "Parameter description", "cloud_cover_total", "dry_bulb_temperature_at_2_meter_above_ground", "maximum_wind_speed_last_hour", "mean_wind_direction_during_last_10 min_at_10_meters_above_ground",
        "mean_wind_speed_during last_10_min_at_10_meters_above_ground", "precipitation_amount_last_hour", "present_weather", "pressure_reduced_to_mean_sea_level", "relative_humidity"]


def beob(alter_min: int = 30, temp: str = "5,4") -> bytes:
    t = dt.datetime.now(UTC) - dt.timedelta(minutes=alter_min)
    z = lambda x, w: ";".join([x.strftime("%d.%m.%y"), x.strftime("%H:%M"), *w])  # noqa: E731
    return "\n".join([";".join(KOPF), "Date;Time (UTC);%;Grad C;km/h;Grad;km/h;mm;CODE_TABLE;hPa;%", "Datum;Uhrzeit (UTC);Wolkenbedeckung;Temperatur (2m);Windböen (letzte Stunde);Windrichtung;Windgeschwindigkeit;Niederschlag;aktuelles Wetter;Druck;Feuchte",
                      z(t, ["---", "---", "---", "---", "---", "---", "---", "---", "---"]), z(t - dt.timedelta(minutes=10), ["75", temp, "38,0", "240", "19,0", "0,2", "3", "1012,4", "82"]),
                      z(t - dt.timedelta(minutes=70), ["75", "3,0", "30,0", "230", "15,0", "0,0", "3", "1011,0", "85"])]).encode("latin-1")


def mosmix(stunden: int = 72, code: str = "61.00") -> bytes:
    t0 = dt.datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=2)
    steps = "".join(f"<dwd:TimeStep>{(t0 + dt.timedelta(hours=i)).strftime('%Y-%m-%dT%H:%M:%S.000Z')}</dwd:TimeStep>" for i in range(stunden))
    n = lambda f: " ".join(f(i) for i in range(stunden))  # noqa: E731
    r = {"PPPP": n(lambda i: "101240.00"), "TTT": n(lambda i: f"{273.15 + 3 + i % 12 * .5:.2f}"), "DD": n(lambda i: "240.00"), "FF": n(lambda i: "5.14"), "FX1": n(lambda i: "11.32" if i != 6 else "15.43"),
         "N": n(lambda i: "88.00"), "ww": n(lambda i: code), "RR1c": n(lambda i: "0.20" if i % 3 == 0 else "-"), "Rad1h": n(lambda i: "0.00")}
    xml = ('<?xml version="1.0" encoding="ISO-8859-1" standalone="yes"?><kml:kml xmlns:dwd="https://opendata.dwd.de/weather/lib/pointforecast_dwd_extension_V1_0.xsd" xmlns:kml="http://www.opengis.net/kml/2.2"><kml:Document><kml:ExtendedData><dwd:ProductDefinition>'
           f"<dwd:ForecastTimeSteps>{steps}</dwd:ForecastTimeSteps></dwd:ProductDefinition></kml:ExtendedData><kml:Placemark><kml:ExtendedData>"
           + "".join(f'<dwd:Forecast dwd:elementName="{a}"><dwd:value>{b}</dwd:value></dwd:Forecast>' for a, b in r.items()) + "</kml:ExtendedData></kml:Placemark></kml:Document></kml:kml>")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("MOSMIX.kml", xml.encode("latin-1"))
    return b.getvalue()


def iso(h: float) -> str:
    return (dt.datetime.now(UTC) + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")


WARNUNG = {"ONSET": iso(-1), "EXPIRES": iso(9), "EVENT": "WINDBÖEN", "EC_II": "51", "HEADLINE": "Amtliche WARNUNG vor WINDBÖEN", "DESCRIPTION": "Es treten Windböen mit Geschwindigkeiten bis 60 km/h aus südwestlicher Richtung auf.",
           "INSTRUCTION": "Hinweis auf: mögliche Gefahren. \nHandlungsempfehlungen: \nfreistehende Objekte sichern", "URGENCY": "Immediate", "SEVERITY": "Minor", "STATUS": "Actual", "MSGTYPE": "Alert"}


def quadrat(lat: float, lon: float, g: float = .3) -> dict:
    return {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[[lon - g, lat - g], [lon + g, lat - g], [lon + g, lat + g], [lon - g, lat + g], [lon - g, lat - g]]]}}]}


class Netz:
    def __init__(self) -> None:
        self.beob, self.mosmix, self.warnungen, self.meldungen, self.kaputt, self.anfragen = beob(), mosmix(), [WARNUNG], [], set(), []

    def melde(self, i: str, titel: str, geo: dict | None, stufe: str = "Severe", provider: str = "MOWAS", **x) -> None:
        self.meldungen.append({"kopf": {"id": i, "sent": iso(-1), "payload": {"id": i, "version": 1, "hash": i, "data": {"headline": titel, "provider": provider, "severity": stufe, "msgType": "Alert", **x}}, "i18nTitle": {"de": titel}},
                               "voll": {"identifier": i, "info": [{"language": "en", "description": "English"}, {"language": "DE", "description": "Bitte Fenster &amp; Türen schließen.<br/>Lüftung ausschalten.", "instruction": "Radio einschalten."}]}, "geo": geo})

    async def geh(self, req: web.Request):
        p = req.path
        self.anfragen.append(p)
        if any(p.startswith(x) for x in self.kaputt):
            return web.Response(status=503)
        if p.endswith("-BEOB.csv"):
            return web.Response(body=self.beob) if self.beob else web.Response(status=404)
        if p.endswith(".kmz"):
            return web.Response(body=self.mosmix) if self.mosmix else web.Response(status=404)
        if p.startswith("/geoserver"):
            t, f = req.query["typeName"], req.query["CQL_FILTER"]
            if t == "dwd:Warngebiete_Gemeinden":
                assert f.startswith("CONTAINS(SHAPE, Point(")
                return web.json_response({"features": [{"properties": {"WARNCELLID": 809663000, "NAME": "Stadt Würzburg"}}]})
            assert (t, f) == ("dwd:Warnungen_Gemeinden", "WARNCELLID='809663000'")
            return web.json_response({"features": [{"properties": w} for w in self.warnungen]})
        if p.startswith("/api31/dashboard/"):
            return web.json_response([m["kopf"] for m in self.meldungen]) if p == "/api31/dashboard/096630000000.json" else web.Response(status=404)
        for m in self.meldungen:
            if p == f"/api31/warnings/{m['kopf']['id']}.json":
                return web.json_response(m["voll"])
            if p == f"/api31/warnings/{m['kopf']['id']}.geojson" and m["geo"]:
                return web.json_response(m["geo"])
        return web.Response(status=404)


def app(n: Netz) -> web.Application:
    a = web.Application()
    a.router.add_get("/{x:.*}", n.geh)
    return a


if __name__ == "__main__":                       # für den Durchlauf im Browser
    import sys
    n = Netz()
    n.melde("mow.DE-BY-W-1", "Gefahrstoffaustritt in einem Betrieb", quadrat(49.79, 9.93))
    web.run_app(app(n), host="127.0.0.1", port=int(sys.argv[1]), print=None)
