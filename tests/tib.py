"""Spielt die Schnittstelle von Tibber. Aufbau und Fehler wie in der offiziellen Beschreibung."""
import datetime as dt
import math
from zoneinfo import ZoneInfo

from aiohttp import web

GUT = "Probe_Schluessel-1234567890.abcdef"
ZONE = ZoneInfo("Europe/Berlin")


def preis(t: dt.datetime) -> float:
    """Morgens und abends teuer, mittags günstig. Werktage kosten etwas mehr."""
    h = t.hour + t.minute / 60
    return round(.285 + .055 * math.exp(-((h - 7.5) / 1.6) ** 2) + .095 * math.exp(-((h - 18.5) / 2) ** 2) - .075 * math.exp(-((h - 13) / 2.6) ** 2) + (.01 if t.weekday() < 5 else -.01), 4)


class Tibber:
    def __init__(self):
        self.anfragen, self.status, self.waehrung, self.pause, self.kaputt, self.stunden = [], "running", "EUR", False, False, False
        self.morgen = True
        self.haeuser = [("h-1", "Zuhause", "Würzburg")]

    def _tag(self, d: dt.date) -> list[dict]:
        a = dt.datetime(d.year, d.month, d.day, tzinfo=ZONE).timestamp()
        e = d + dt.timedelta(days=1)
        b = dt.datetime(e.year, e.month, e.day, tzinfo=ZONE).timestamp()
        s = 3600 if self.stunden else 900
        return [{"total": preis(x), "startsAt": x.isoformat(timespec="milliseconds"), "currency": self.waehrung} for i in range(int((b - a) / s)) if (x := dt.datetime.fromtimestamp(a + i * s, ZONE))]

    async def geh(self, req):
        d = await req.json()
        self.anfragen.append(d)
        if self.pause:
            return web.Response(status=429, text="Too Many Requests")
        if self.kaputt:
            return web.Response(status=502, text="<html>Bad Gateway</html>")
        if req.headers.get("Authorization") != "Bearer " + GUT:
            return web.json_response({"errors": [{"message": "invalid token", "path": ["viewer"], "extensions": {"code": "UNAUTHENTICATED"}}], "data": None})
        if "homes{" in d["query"]:
            return web.json_response({"data": {"viewer": {"homes": [{"id": i, "appNickname": n, "address": {"address1": "Teststraße 1", "city": o}, "currentSubscription": {"status": self.status, "priceInfo": {"current": {"currency": self.waehrung}}}} for i, n, o in self.haeuser] + [{"id": "alt", "appNickname": None, "address": None, "currentSubscription": None}]}}})
        h = dt.datetime.now(ZONE).date()
        v = {"status": self.status, "priceInfo": {"today": self._tag(h), "tomorrow": self._tag(h + dt.timedelta(days=1)) if self.morgen else []}}
        if "priceInfoRange" in d["query"]:
            v["priceInfoRange"] = {"nodes": [x for n in range(7, 0, -1) for x in self._tag(h - dt.timedelta(days=n))]}
        return web.json_response({"data": {"viewer": {"home": {"currentSubscription": v}}}})


def app(t: Tibber) -> web.Application:
    a = web.Application()
    a.router.add_post("/v1-beta/gql", t.geh)
    return a


if __name__ == "__main__":                       # für den Durchlauf im Browser
    import sys
    web.run_app(app(Tibber()), host="127.0.0.1", port=int(sys.argv[1]), print=None)
