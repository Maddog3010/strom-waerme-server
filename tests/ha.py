"""Spielt die WebSocket-Schnittstelle von Home Assistant. Befehle, die etwas ändern könnten, lassen den Test scheitern."""
from aiohttp import web

SCHLUESSEL = "gueltiger-schluessel-1234567890"


def e(i, name, geraet, domain="sensor", klasse="", wert="0", einheit="", rubrik=None, disabled=None):
    return {"entity_id": i, "id": "r-" + i, "name": None, "original_name": name, "device_id": geraet, "platform": "fronius" if geraet in ("sm", "wr") else "ecowitt", "entity_category": rubrik, "disabled_by": disabled, "hidden_by": None, "area_id": None,
            "_z": {"entity_id": i, "state": wert, "attributes": {"friendly_name": name, **({"device_class": klasse} if klasse else {}), **({"unit_of_measurement": einheit} if einheit else {})}}}


class HA:
    def __init__(self):
        self.geraete = [{"id": "sm", "name": "Smart Meter TS 65A-3", "name_by_user": None, "manufacturer": "Fronius", "model": "TS 65A-3", "area_id": "keller", "disabled_by": None, "entry_type": None, "config_entry_id": "c1"},
                        {"id": "wr", "name": "Wechselrichter", "name_by_user": None, "manufacturer": "Fronius", "model": "Symo", "area_id": None, "disabled_by": None, "entry_type": None, "primary_config_entry": "c1"},
                        {"id": "ws", "name": "Wetterstation", "name_by_user": "Station Garten", "manufacturer": "Ecowitt", "model": "GW1100", "area_id": None, "disabled_by": None, "entry_type": None, "primary_config_entry": "c2"},
                        {"id": "aus", "name": "Abgeschaltet", "name_by_user": None, "disabled_by": "user", "entry_type": None}]
        self.ent = [e("sensor.sm_bezug", "Smart Meter TS 65A-3 Bezogene Wirkenergie", "sm", klasse="energy", wert="12547045", einheit="Wh"), e("sensor.sm_einsp", "Smart Meter TS 65A-3 Eingespeiste Wirkenergie", "sm", klasse="energy", wert="31329961", einheit="Wh"),
                    e("sensor.sm_haus", "Smart Meter TS 65A-3 Hausverbrauch Tag", "sm", klasse="power", wert="119544", einheit="W"), e("sensor.sm_neg", "Smart Meter TS 65A-3 Hausverbrauch Tag Froni", "sm", klasse="energy", wert="-5099032.46", einheit="Wh"),
                    e("sensor.sm_w", "Smart Meter TS 65A-3 Wirkleistung", "sm", klasse="power", wert="419", einheit="W"), e("sensor.sm_l1", "Smart Meter TS 65A-3 Wirkleistung Phase 1", "sm", klasse="power", wert="1", einheit="W", disabled="integration"),
                    e("sensor.wr_ac", "Wechselrichter AC-Leistung", "wr", klasse="power", wert="2.5", einheit="kW"),
                    e("sensor.ws_innen", "Station Garten Innentemperatur", "ws", klasse="temperature", wert="21", einheit="°C"), e("sensor.ws_aussen", "Station Garten Außentemperatur", "ws", klasse="temperature", wert="39.2", einheit="°F"),
                    e("sensor.ws_wind", "Station Garten Windgeschwindigkeit", "ws", klasse="wind_speed", wert="5", einheit="m/s"), e("sensor.ws_boe", "Station Garten Windböe", "ws", klasse="wind_speed", wert="10", einheit="m/s"), e("sensor.ws_rr", "Station Garten Regenrate", "ws", klasse="precipitation_intensity", wert="0", einheit="mm/h"),
                    e("binary_sensor.regen", "Regen Terrasse", None, "binary_sensor", "moisture", "off"), e("automation.poolpumpe", "Poolpumpe ein", None, "automation")]
        self.alle, self.befehle, self.ws, self.abo, self.ereignis, self.namen = [], [], None, None, [], [("c1", "fronius", "Fronius"), ("c2", "ecowitt", "Ecowitt")]

    async def geh(self, req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        await ws.send_json({"type": "auth_required", "ha_version": "2026.12.1"})
        a = await ws.receive_json()
        self.befehle.append("auth")
        if a["access_token"] != SCHLUESSEL:
            await ws.send_json({"type": "auth_invalid", "message": "Invalid access token"})
            await ws.close()
            return ws
        await ws.send_json({"type": "auth_ok", "ha_version": "2026.12.1"})
        self.ws = ws
        self.alle.append(ws)
        async for m in ws:
            d = m.json()
            t, i = d["type"], d["id"]
            self.befehle.append(t)
            r = None
            if t == "config/device_registry/list":
                r = self.geraete
            elif t == "config/entity_registry/list":
                r = [{k: v for k, v in x.items() if k != "_z"} for x in self.ent]
            elif t == "config/area_registry/list":
                r = [{"area_id": "keller", "name": "Keller"}]
            elif t == "config_entries/get":
                r = [{"entry_id": a, "domain": b, "title": c} for a, b, c in self.namen]
            elif t == "manifest/list":
                r = [{"domain": b, "name": c} for _, b, c in self.namen]
            elif t == "get_states":
                r = [x["_z"] for x in self.ent if not x["disabled_by"]] + [{"entity_id": "sensor.yaml_wert", "state": "7", "attributes": {"friendly_name": "Nur YAML"}}]
            elif t == "subscribe_events":
                self.ereignis.append(i)
            elif t == "subscribe_entities":
                self.abo = i
                await ws.send_json({"id": i, "type": "result", "success": True, "result": None})
                await ws.send_json({"id": i, "type": "event", "event": {"a": {x["entity_id"]: {"s": x["_z"]["state"], "a": x["_z"]["attributes"], "lc": 1.0} for x in self.ent if x["entity_id"] in d["entity_ids"]}}})
                continue
            elif t != "unsubscribe_events":
                raise AssertionError(f"Unerlaubter Befehl: {t}")
            await ws.send_json({"id": i, "type": "result", "success": True, "result": r})
        return ws

    async def setze(self, i, wert):
        next(x for x in self.ent if x["entity_id"] == i)["_z"]["state"] = wert
        await self.ws.send_json({"id": self.abo, "type": "event", "event": {"c": {i: {"+": {"s": wert, "lc": 2.0}}}}})

    async def geaendert(self):
        await self.ws.send_json({"id": self.ereignis[0], "type": "event", "event": {"event_type": "device_registry_updated"}})
