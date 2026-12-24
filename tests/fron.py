"""Spielt einen Fronius Symo mit Smart Meter. Aufbau der Antworten wie in der Anleitung zur Solar API."""
import time

from aiohttp import web


class Fronius:
    def __init__(self):
        self.netz, self.solar, self.akku, self.soc = -1720.0, 3828.0, None, None
        self.bezug, self.ein, self.ertrag = 12_547_045.0, 31_329_961.0, 41_230_500.0
        self.aus = self.schlaeft = self.fehler = self.ohne_zaehler = False
        self.anfragen, self.zeiten = [], []

    async def geh(self, req):
        p = req.path
        self.anfragen.append(p)
        if self.schlaeft:
            req.transport.close()
            raise web.HTTPServiceUnavailable
        if p == "/solar_api/GetAPIVersion.cgi":
            return web.json_response({"APIVersion": 1, "BaseURL": "/solar_api/v1/", "CompatibilityRange": "1.8-1"})
        assert req.method == "GET"
        if self.aus:
            return web.Response(status=404, text="Solar API disabled by customer config")
        self.zeiten.append(time.monotonic())
        kopf = {"RequestArguments": {}, "Status": {"Code": 0, "Reason": "", "UserMessage": ""}, "Timestamp": "2026-12-24T08:00:00+01:00"}
        if self.fehler:
            return web.json_response({"Body": {}, "Head": {**kopf, "Status": {"Code": 12, "Reason": "Device is busy", "UserMessage": ""}}})
        if p.endswith("GetPowerFlowRealtimeData.fcgi"):
            n = None if self.ohne_zaehler else self.netz
            d = {"Inverters": {"1": {"DT": 123, "E_Day": 5384.2, "E_Total": self.ertrag, "P": self.solar, **({"SOC": self.soc} if self.soc is not None else {})}},
                 "Site": {"E_Day": 5384.2, "E_Total": self.ertrag, "E_Year": 5e6, "Meter_Location": "grid", "Mode": "meter", "P_Akku": self.akku, "P_Grid": n, "P_Load": None if n is None else -(n + (self.solar or 0)), "P_PV": self.solar, "rel_Autonomy": 100, "rel_SelfConsumption": 55}, "Version": "12"}
        elif p.endswith("GetMeterRealtimeData.cgi"):
            d = {} if self.ohne_zaehler else {"1": {"Details": {"Model": "Ohmpilot"}, "Meter_Location_Current": 256, "EnergyReal_WAC_Plus_Absolute": 5}, "0": {"Details": {"Manufacturer": "Fronius", "Model": "Smart Meter TS 65A-3", "Serial": "12345678"}, "Enable": 1, "Visible": 1, "Meter_Location_Current": 0,
                 "PowerReal_P_Sum": self.netz, "EnergyReal_WAC_Plus_Absolute": self.bezug, "EnergyReal_WAC_Minus_Absolute": self.ein, "TimeStamp": 1}}
        elif p.endswith("GetInverterInfo.cgi"):
            d = {"1": {"CustomName": "&#83;&#121;&#109;&#111; Dach", "DT": 123, "PVPower": 6000, "Show": 1, "StatusCode": 7, "UniqueID": "987654"}}
        else:
            raise web.HTTPNotFound
        return web.json_response({"Body": {"Data": d}, "Head": kopf})


def app(f: Fronius) -> web.Application:
    a = web.Application()
    a.router.add_route("*", "/{x:.*}", f.geh)
    return a


if __name__ == "__main__":                       # für den Durchlauf im Browser
    import sys
    web.run_app(app(Fronius()), host="127.0.0.1", port=int(sys.argv[1]), print=None)
