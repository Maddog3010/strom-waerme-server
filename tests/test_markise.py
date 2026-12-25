import asyncio
import datetime as dt
import json
from types import SimpleNamespace

import pytest
import yaml

from swserver.module import markise as mk
from swserver.module import notfall
from swserver.verbindungen import ha as haus
from swserver.verbindungen.dienst import Stoerung

from .ha import SCHLUESSEL, e
from .test_verbindungen import bis, h  # noqa: F401

ORT = {"id": "x", "plz": "97070", "name": "Würzburg", "lat": 49.79, "lon": 9.93}


class Zeit:
    """Ein Sommertag im Zeitraffer. Das Wetter kommt aus diesem Test, gefahren wird über das nachgestellte Home Assistant."""

    def __init__(self, c, h):  # noqa: F811
        self.c, self.k, self.h, self.m = c, c.k, h, c.k.markise
        self.t = self.um(2027, 6, 15, 12)
        self.u = {"wind": {"wert": 10, "von": "Station Garten", "eigen": True}, "nass": False, "melder": True, "radar": None, "stunden": [], "warnungen": [], "temp": 22, "vorhersage": True}

    def um(self, *a):
        return dt.datetime(*a, tzinfo=self.k.e.zone).timestamp()

    def wind(self, w, eigen=True):
        self.u["wind"] = {"wert": w, "von": "Station Garten", "eigen": eigen} if w is not None else None

    def stunden(self, *boeen, **x):
        self.u["stunden"] = [{"zeit": self.t + (i + 1) * 3600, "boeen": b, "regen": 0, "temp": 20, "code": 1, **x} for i, b in enumerate(boeen)]

    async def lauf(self, sek=30):
        """Der Server schaut alle fünf Sekunden hin."""
        for _ in range(max(1, sek // 5)):
            self.t += 5
            self.m.schritt(self.t)
            await asyncio.sleep(.01)

    async def raus(self, **x):
        await self.c.ruf("markise/antrieb/fahren", {"ziel": 100, **x})
        await bis(lambda: self.m.stand("antrieb")["drin"] is False)
        await self.lauf(10)
        self.h.fahrten.clear()

    def meldungen(self):
        return [(m["titel"], m["text"]) for m in self.k.sp.alle("SELECT * FROM meldung ORDER BY id")]


@pytest.fixture
async def ohne(h, an, monkeypatch):  # noqa: F811
    """Markise ausgewählt, aber noch ohne Fahrprobe."""
    async def baue(wert="closed", **attr):
        h.markise(wert, **attr)
        await an.ruf("verbindungen/ha", {"adresse": h.adresse, "schluessel": SCHLUESSEL})
        await bis(lambda: an.k.verb.ha.geladen)
        await an.ruf("module/markise/plaetze/antrieb", {"fremd": "mk"}, "PUT")
        await bis(lambda: "cover.markise" in an.k.verb.ha.live)
        monkeypatch.setattr(type(an.k.verb), "ort", property(lambda s: ORT))
        monkeypatch.setattr(mk, "PROBE_DAUER", .01)
        z = Zeit(an, h)
        monkeypatch.setattr(an.k.markise, "umwelt", lambda t: z.u)
        monkeypatch.setattr(mk, "time", SimpleNamespace(time=lambda: z.t))
        return z
    return baue


@pytest.fixture
async def z(ohne):
    x = await ohne()
    await x.c.ruf("markise/antrieb/probe", {"was": "open"})
    assert (await x.c.ruf("markise/antrieb/probe", {"sah": "raus"}))["fertig"]
    await x.h.stelle("close_cover")
    await bis(lambda: x.m.stand("antrieb")["drin"])
    await x.c.ruf("markise/antrieb", {"klasse": "1", "stufe": "schuetzen"}, "PUT")
    await x.c.ruf("melden/empfaenger", {"dienst": "mobile_app_pixel_9", "adresse": "http://sw.local:8099"})
    await x.c.ruf("einstellungen", {"m_leise": False, "m_ruhe_an": False}, "PUT")
    x.t += 60
    await x.lauf(5)
    x.h.fahrten.clear()
    return x


# ---- Was gefahren werden darf
async def test_nur_die_markise_auf_dem_platz_faehrt(z):
    l = z.k.verb.ha.leitung
    gut = {"domain": "cover", "service": "close_cover", "target": {"entity_id": "cover.markise"}}
    assert l._darf("call_service", gut)
    for x in ({"target": {"entity_id": "cover.garage"}}, {"target": {"entity_id": ["cover.markise", "cover.garage"]}}, {"target": {"entity_id": "all"}}, {"target": {"area_id": "keller"}}, {"service": "toggle"}, {"service": "open_cover_tilt"},
              {"domain": "lock"}, {"domain": "light", "service": "turn_on"}, {"service_data": {"entity_id": "cover.garage"}}, {"service": "set_cover_position"}, {"service": "set_cover_position", "service_data": {"position": 101}},
              {"service": "set_cover_position", "service_data": {"position": 50, "entity_id": "cover.garage"}}, {"extra": 1, "domain": "script"}):
        assert not l._darf("call_service", {**gut, **x}), x
    with pytest.raises(PermissionError):
        await l.frage("call_service", domain="cover", service="open_cover", target={"entity_id": "cover.garage"})
    await z.c.ruf("module/markise/plaetze/antrieb", {}, "PUT")
    assert not l._darf("call_service", gut)                                  # vom Platz genommen heißt gesperrt


async def test_garagentor_steht_nicht_zur_wahl(ohne):
    x = await ohne()
    v = (await x.c.ruf("module/markise/plaetze/antrieb2"))["vorschlaege"]
    assert [g["name"] for g in v] == ["Markise Terrasse"]
    await x.c.ruf("module/markise/plaetze/antrieb2", {"geraet": v[0]["id"]}, "PUT", status=400)       # eine Markise, ein Platz


# ---- Fahrprobe
async def test_ohne_fahrprobe_faehrt_nichts(ohne):
    x = await ohne()
    await x.c.ruf("markise/antrieb/fahren", {"ziel": 100}, status=400)
    await x.c.ruf("markise/antrieb", {"stufe": "schuetzen"}, "PUT", status=400)
    x.wind(60)
    await x.lauf(60)
    assert x.h.fahrten == []


async def test_fahrprobe_haelt_an_und_merkt_sich_die_richtung(ohne):
    x = await ohne()
    assert (await x.c.ruf("markise/antrieb/probe", {"was": "open"}))["angehalten"]
    assert x.h.fahrten == [("open_cover", None), ("stop_cover", None)]
    await x.c.ruf("markise/antrieb/probe", {"sah": "raus"})
    e = x.m.e("antrieb")
    assert (e["raus"], e["um"]) == ("open", False)


async def test_antrieb_der_andersherum_zaehlt(ohne):
    """Home Assistant sagt „zu“ und meint draußen. Bei Sturm muss trotzdem „ein“ herauskommen."""
    x = await ohne("open", current_position=100)
    await x.c.ruf("markise/antrieb/probe", {"was": "open"})
    assert (await x.c.ruf("markise/antrieb/probe", {"sah": "nichts"})) == {"ok": True, "fertig": False, "naechste": "close"}
    await x.c.ruf("markise/antrieb/probe", {"was": "close"})
    await x.c.ruf("markise/antrieb/probe", {"sah": "raus"})
    s = x.m.stand("antrieb")
    assert (s["drin"], s["pos"]) == (False, 100)
    await x.c.ruf("markise/antrieb", {"stufe": "schuetzen"}, "PUT")
    x.h.fahrten.clear()
    x.t += 60
    x.wind(40)
    await x.lauf(10)
    assert x.h.fahrten == [("open_cover", None)] and x.m.stand("antrieb")["drin"]


async def test_nur_die_prozente_sind_verkehrt(ohne):
    """Manche Antriebe fahren richtig herum, zählen die Prozente aber rückwärts."""
    x = await ohne("closed", current_position=100)
    x.h.folgt = False
    x.k.verb.ha.live["cover.markise"]["a"]["current_position"] = 100
    t = asyncio.create_task(x.c.ruf("markise/antrieb/probe", {"was": "open"}))
    await bis(lambda: x.h.fahrten)
    x.k.verb.ha.live["cover.markise"]["a"]["current_position"] = 90
    await t
    await x.c.ruf("markise/antrieb/probe", {"sah": "raus"})
    e = x.m.e("antrieb")
    assert (e["raus"], e["um"]) == ("open", True) and x.m.stand("antrieb")["pos"] == 10


async def test_keine_probe_bei_wind(ohne):
    x = await ohne()
    x.wind(35)
    assert "Böe 35 km/h" in (await x.c.ruf("markise/antrieb/probe", {"was": "open"}, status=400))["fehler"]


async def test_neuer_antrieb_braucht_neue_probe(z):
    g = z.k.sp.eine("SELECT * FROM geraet WHERE fremd='mk'")
    z.k.sp.tu("UPDATE geraet SET zuordnung='{\"behang\": \"r-anderer\"}' WHERE id=?", g["id"])
    assert z.m.e("antrieb")["raus"] == "" and z.m.e("antrieb")["stufe"] == "knoepfe"


# ---- Schützen
async def test_boee_faehrt_sofort_ein(z):
    await z.raus()
    z.wind(27)
    await z.lauf(60)
    assert z.h.fahrten == []
    z.wind(28)
    await z.lauf(10)
    assert z.h.fahrten == [("close_cover", None)]
    await z.lauf(60)
    v = z.m._verlauf("antrieb", z.t)
    assert (v[0]["ziel"], v[0]["wer"], v[0]["grund"], v[0]["stand"]) == (0, "Server", "Böe 28 km/h, Grenze 28", "ok") and z.h.fahrten == [("close_cover", None)]
    assert z.meldungen() == [("Die Markise fährt ein", "Böe 28 km/h, Grenze 28.")]
    await bis(lambda: z.h.post)
    assert z.h.post[0][1]["data"]["url"] == "http://sw.local:8099/markise"


async def test_vorhersage_dreissig_minuten_vorher(z):
    z.stunden(15, 15, 41)                                                     # die dritte Stunde beginnt in zwei Stunden
    await z.raus()
    await z.lauf(88 * 60)
    assert z.h.fahrten == []
    z.u["stunden"] = z.u["stunden"][1:]
    await z.lauf(4 * 60)
    assert z.h.fahrten == [("close_cover", None)] and "Böen bis 41 km/h ab 14" in z.m._verlauf("antrieb", z.t)[0]["grund"]


async def test_ohne_eigenen_windmesser_eine_stunde_vorher(z):
    z.wind(10, eigen=False)
    z.stunden(15, 15, 41)
    await z.raus()
    await z.lauf(58 * 60)
    assert z.h.fahrten == []
    await z.lauf(4 * 60)
    assert z.h.fahrten == [("close_cover", None)]


async def test_gewitter_und_warnung(z):
    z.stunden(15, 15, 15, 15)
    z.u["stunden"][2]["code"] = 95
    assert z.m.gruende("antrieb", z.t) == [] and z.m.naechste("antrieb", z.t, z.u)["art"] == "gewitter"
    assert z.m.gruende("antrieb", z.t + 3700)[0]["art"] == "gewitter"
    await z.c.ruf("markise/antrieb", {"gewitter": False}, "PUT")
    assert z.m.gruende("antrieb", z.t + 3700) == []
    z.u["warnungen"] = [{"titel": "Amtliche WARNUNG vor STURMBÖEN", "ab": z.t + 1000, "bis": 0}]
    assert z.m.gruende("antrieb", z.t)[0]["hart"]


async def test_regen_und_wer_trotzdem_ausfaehrt(z):
    await z.raus()
    z.u["nass"] = True
    await z.lauf(10)
    assert z.h.fahrten == [("close_cover", None)]
    await z.lauf(30)
    assert "Es regnet" in (await z.c.ruf("markise/antrieb/fahren", {"ziel": 100}, status=400))["fehler"]
    await z.raus(trotz=True)
    await z.lauf(600)
    assert z.h.fahrten == []                                                  # bewusst im Regen: Der Server lässt sie
    z.wind(50)
    await z.lauf(10)
    assert z.h.fahrten == [("close_cover", None)]                             # der Wind geht vor


async def test_regen_abschaltbar(z):
    await z.raus()
    await z.c.ruf("markise/antrieb", {"regen": False}, "PUT")
    z.u["nass"] = True
    await z.lauf(60)
    assert z.h.fahrten == []


async def test_abends_faehrt_sie_ein(z):
    await z.raus()
    z.t = z.um(2027, 6, 15, 21, 0)
    await z.lauf(30)
    assert z.h.fahrten == []
    z.t = z.um(2027, 6, 15, 21, 45)
    await z.lauf(10)
    assert z.h.fahrten == [("close_cover", None)] and z.m._verlauf("antrieb", z.t)[0]["grund"] == "Die Sonne ist untergegangen"


async def test_ohne_jeden_wetterwert_nach_einer_halben_stunde(z):
    await z.raus()
    z.wind(None)
    z.u["vorhersage"] = False
    await z.lauf(29 * 60)
    assert z.h.fahrten == []
    await z.lauf(2 * 60)
    assert z.h.fahrten == [("close_cover", None)]


async def test_nur_knoepfe_faehrt_nichts_von_selbst(z):
    await z.c.ruf("markise/antrieb", {"stufe": "knoepfe"}, "PUT")
    await z.raus()
    z.wind(50)
    await z.lauf(120)
    assert z.h.fahrten == [] and z.m.lage()["liste"][0]["not"] and z.m.lage()["liste"][0]["titel"] == "Fahre sie bitte ein"


# ---- Rückmeldung
async def test_zweiter_versuch_dann_meldung(z):
    await z.raus()
    z.h.folgt = False
    z.wind(40)
    await z.lauf(100)
    assert z.h.fahrten == [("close_cover", None)]
    await z.lauf(40)
    assert z.h.fahrten == [("close_cover", None)] * 2
    await z.lauf(130)
    assert ("Die Markise ist noch draußen", "Böe 40 km/h, Grenze 28. Sie ist nicht eingefahren, bitte sieh nach.") in z.meldungen()
    assert z.m._verlauf("antrieb", z.t)[0]["stand"] == "fehlt"
    await z.lauf(11 * 60)
    assert len(z.h.fahrten) > 2 and sum(t == "Die Markise ist noch draußen" for t, _ in z.meldungen()) == 1       # er versucht es weiter, meldet aber nicht jedes Mal


async def test_antrieb_ohne_rueckmeldung_bekommt_den_befehl_zweimal(ohne):
    x = await ohne("open", current_position=None, assumed_state=True)
    x.h.folgt = False
    await x.c.ruf("markise/antrieb/probe", {"was": "open"})
    await x.c.ruf("markise/antrieb/probe", {"sah": "raus"})
    await x.c.ruf("markise/antrieb", {"stufe": "schuetzen"}, "PUT")
    await x.c.ruf("markise/antrieb/fahren", {"ziel": 100})
    await x.lauf(70)
    assert x.m._verlauf("antrieb", x.t)[0]["stand"] == "offen" and x.m.stand("antrieb")["drin"] is False
    x.h.fahrten.clear()
    x.wind(40)
    await x.lauf(300)
    assert x.h.fahrten == [("close_cover", None)] * 2 and x.m.stand("antrieb")["drin"] is True
    await x.lauf(300)
    assert len(x.h.fahrten) == 2


async def test_unbekannte_stellung_genau_ein_befehl_je_anlass(ohne):
    x = await ohne("unknown", current_position=None, assumed_state=True)
    x.k.verb.ha.live["cover.markise"]["s"] = "open"
    x.h.folgt = False
    await x.c.ruf("markise/antrieb/probe", {"was": "open"})
    await x.c.ruf("markise/antrieb/probe", {"sah": "raus"})
    await x.c.ruf("markise/antrieb", {"stufe": "schuetzen"}, "PUT")
    x.h.fahrten.clear()
    x.wind(40)
    await x.lauf(300)
    assert x.h.fahrten == [("close_cover", None)] * 2


async def test_ha_lehnt_ab(z):
    z.h.dienst_fehler = "Unauthorized"
    f = (await z.c.ruf("markise/antrieb/fahren", {"ziel": 100}, status=400))["fehler"]
    assert "abgelehnt" in f and z.m._verlauf("antrieb", z.t)[0]["stand"] == "fehlt" and not z.m.auftrag


async def test_ohne_home_assistant_steht_es_auf_der_seite(z):
    await z.raus()
    z.wind(40)
    z.k.verb.ha.leitung = None
    l = z.m.lage()["liste"][0]
    assert l["not"] and "von Hand" in l["satz"] and l["stand"]["drin"] is False


# ---- Von Hand
async def test_von_hand_am_schalter(z):
    await z.h.stelle("open_cover")
    await bis(lambda: z.m.stand("antrieb")["drin"] is False)
    await z.lauf(10)
    v = z.m._verlauf("antrieb", z.t)
    assert (v[0]["wer"], v[0]["ziel"]) == ("Hand", 100) and z.h.fahrten == []
    z.wind(40)
    await z.lauf(10)
    assert z.h.fahrten == [("close_cover", None)]                             # vor Wind schützt er immer


async def test_ausfahren_gesperrt_bei_wind(z):
    z.wind(33)
    assert (await z.c.ruf("markise/antrieb/fahren", {"ziel": 100, "trotz": True}, status=400))["fehler"] == "Gerade nicht: Böe 33 km/h, Grenze 28."
    await z.c.ruf("markise/antrieb/fahren", {"ziel": 0})                      # einfahren geht immer


async def test_frost_fragt_nach(z):
    z.u["temp"] = 1
    assert "vereist" in (await z.c.ruf("markise/antrieb/fahren", {"ziel": 100}, status=400))["fehler"]
    await z.c.ruf("markise/antrieb/fahren", {"ziel": 100, "trotz": True})


async def test_stellung_und_halt(z):
    await z.c.ruf("markise/antrieb/fahren", {"ziel": 60})
    await bis(lambda: z.m.stand("antrieb")["pos"] == 60)
    await z.lauf(10)
    await z.c.ruf("markise/antrieb/fahren", {"ziel": "halt"})
    assert z.h.fahrten == [("set_cover_position", 60), ("stop_cover", None)]
    for falsch in (101, -1):
        await z.c.ruf("markise/antrieb/fahren", {"ziel": falsch}, status=400)
    for falsch in (True, "raus", None, 50.5):
        await z.c.ruf("markise/antrieb/fahren", {"ziel": falsch}, status=400)


async def test_unterwegs_angehalten_gilt_als_draussen(z):
    await z.raus()
    z.h.folgt = False
    await z.c.ruf("markise/antrieb/fahren", {"ziel": 0})
    await z.c.ruf("markise/antrieb/fahren", {"ziel": "halt"})
    z.t += 60
    assert z.m._draussen("antrieb", z.um(2027, 6, 15, 0), z.t)[-1][1] == int(z.t)


# ---- Rechte und Einstellungen
async def test_tablet_faehrt_nur_ein(z):
    i = (await z.c.ruf("benutzer", {"name": "Flur", "rolle": "tablet", "passwort": ""}))["id"]
    code = (await z.c.ruf(f"benutzer/{i}/code", {}))["code"]
    await z.raus()
    await z.c.ruf("abmelden", {})
    await z.c.ruf("koppeln", {"code": code})
    await z.c.ruf("markise/antrieb/fahren", {"ziel": 100}, status=403)
    await z.c.ruf("markise/antrieb/fahren", {"ziel": 40}, status=403)
    await z.c.ruf("markise/antrieb", {"stufe": "knoepfe"}, "PUT", status=403)
    await z.c.ruf("markise/antrieb/probe", {"was": "open"}, status=403)
    await z.c.ruf("markise/antrieb/fahren", {"ziel": 0})
    assert z.h.fahrten == [("close_cover", None)]


async def test_grenze_nach_klasse_und_erinnerung(z):
    await z.c.ruf("melden/erinnerungen", {"text": "Markise einfahren", "art": "sturm", "grenze": 40})
    await z.c.ruf("melden/erinnerungen", {"text": "Gartenmöbel reinholen", "art": "sturm", "grenze": 60})
    await z.c.ruf("markise/antrieb", {"klasse": "2"}, "PUT")
    assert z.m.e("antrieb")["grenze"] == 38 and [x["grenze"] for x in z.k.meldestelle.erinnerungen()] == [38, 60]
    await z.c.ruf("markise/antrieb", {"grenze": 33}, "PUT")
    assert z.m.e("antrieb")["klasse"] == "eigen"
    for d in ({"klasse": "9"}, {"grenze": 5}, {"grenze": True}, {"regen": 1}, {"stufe": "beschatten"}, {"richtung": 90.5}, {"richtung": 10}, {"warm": 1}, {"weit": 0}, {"probelauf": True}):
        await z.c.ruf("markise/antrieb", d, "PUT", status=400)
    assert mk.KLASSEN["0"] < mk.KLASSEN["1"] == mk.KLASSEN["?"]
    await z.c.ruf("markise/antrieb9", {"klasse": "1"}, "PUT", status=404)


async def test_antrieb_ohne_geraet_steht_zur_wahl(ohne, h):  # noqa: F811
    x = e("cover.balkon", "Markise Balkon", "", "cover", "awning", "unknown")
    x["device_id"] = None
    h.ent += [x, e("cover.rollo", "Rollo", "ws", "cover", "shutter", "open")]
    y = await ohne()
    v = (await y.c.ruf("module/markise/plaetze/antrieb2"))["vorschlaege"]
    assert [g["name"] for g in v] == ["Markise Terrasse", "Markise Balkon"]                 # schon ausgewählte zuerst


async def test_plaetze_erben_vom_wetter(z):
    p = {x["id"]: x for x in (await z.c.ruf("module/markise"))["plaetze"]}
    assert not p["wind"]["inhalt"]
    i = z.k.verb.nimm("ws", "Test")
    await z.c.ruf("module/wetter/plaetze/station", {"geraet": i}, "PUT")
    p = {x["id"]: x for x in (await z.c.ruf("module/markise"))["plaetze"]}
    assert p["wind"]["geerbt"] and p["wind"]["inhalt"]["name"] == "Station Garten"
    await bis(lambda: "sensor.ws_boe" in z.k.verb.ha.live)
    p = {x["id"]: x for x in (await z.c.ruf("module/markise"))["plaetze"]}
    assert p["wind"]["inhalt"]["haupt"] == "36 km/h"


async def test_eigener_windmesser_aus_ha(ohne, monkeypatch):
    x = await ohne()
    monkeypatch.undo()
    i = x.k.verb.nimm("ws", "Test")
    await x.c.ruf("module/markise/plaetze/wind", {"geraet": i}, "PUT")
    await bis(lambda: "sensor.ws_boe" in x.k.verb.ha.live)
    u = x.m.umwelt(mk.time.time())
    assert u["wind"] == {"wert": 36, "von": "Station Garten", "eigen": True, "frisch": u["wind"]["frisch"]} and not u["vorhersage"]


async def test_seite_im_sommer(z):
    z.stunden(15, 15, 15, 41)
    await z.raus()
    l = z.m.lage()["liste"][0]
    assert l["titel"].startswith("Draußen bis 14:3") and "Böen bis 41 km/h" in l["satz"] and not l["not"]
    assert l["draussen"] and l["naechste"]["art"] == "wind"


def test_vier_befehle():
    assert set(haus.FAHREN.values()) == {"open_cover", "close_cover", "stop_cover", "set_cover_position"}
    assert not haus.Leitung(None, "")._darf("call_service", {"domain": "cover", "service": "close_cover", "target": {"entity_id": "cover.markise"}})       # ohne Erlaubnis fährt nichts
    assert Stoerung


async def test_tor_kommt_nicht_auf_den_platz(ohne, h):  # noqa: F811
    for i, name, klasse in (("tor", "Antrieb", "garage"), ("hof", "Hoftor Süd", "")):
        h.geraete.append({"id": i, "name": name, "name_by_user": None, "manufacturer": "Hörmann", "model": "", "area_id": None, "disabled_by": None, "entry_type": None, "primary_config_entry": "c1"})
        h.ent.append(e(f"cover.{i}_x", "Motor", i, "cover", klasse, "closed"))
    x = await ohne()
    for g in ("tor", "hof", "ws"):
        f = await x.c.ruf("module/markise/plaetze/antrieb2", {"fremd": g}, "PUT", status=400)
        assert "Tor" in f["fehler"] or "keinen Antrieb" in f["fehler"]
    assert x.m.besetzt() == ["antrieb"]


def test_tore_am_namen():
    from swserver.verbindungen.arten import ist_tor
    def e(i, n, k=""):
        return {"id": i, "name": n, "klasse": k}
    assert ist_tor(e("cover.a", "Garagentor")) and ist_tor(e("cover.hof_tor", "Antrieb")) and ist_tor(e("cover.b", "B", "gate"))
    assert not ist_tor(e("cover.markise", "Motor Markise", "awning")) and not ist_tor(e("cover.terrasse", "Terrasse"))


# ---- Beschatten
@pytest.fixture
async def b(z):
    """Südterrasse, klarer Himmel, der Probelauf läuft."""
    z.u |= {"wolken": 10, "sonne": None}
    z.k.sp.tu("INSERT INTO platz(modul, platz, geraet) SELECT 'markise', 'wind', id FROM geraet LIMIT 1")
    await z.c.ruf("markise/antrieb", {"richtung": 180, "probelauf": True}, "PUT")

    def tage(n=14, mit=3):
        """Tut so, als wäre der Probelauf schon n Tage alt."""
        l = z.k.sp.wert("markise.lauf.antrieb")
        z.k.sp.setze("markise.lauf.antrieb", {**l, "seit": int(z.t - n * 86400), "raus": False})
        z.k.sp.tu("DELETE FROM probelauf")
        for i in range(mit):
            for h, ziel in ((-1, 100), (1, 0)):
                z.k.sp.tu("INSERT INTO probelauf(zeit, platz, ziel, grund, art) VALUES(?,?,?,'x','schatten')", int(z.t - (i + 1) * 86400 + h * 3600), "antrieb", ziel)
    z.tage = tage

    async def scharf():
        tage()
        await z.c.ruf("markise/antrieb", {"stufe": "beschatten", "allein": True}, "PUT")
        z.h.fahrten.clear()
    z.scharf = scharf
    return z


def test_sonnenstand():
    from swserver.module.energie import sonnenstand
    t = dt.datetime(2027, 6, 21, 11, 22, tzinfo=dt.timezone.utc).timestamp()       # wahrer Mittag in Würzburg
    h, a = sonnenstand(49.79, 9.93, t)
    assert abs(h - 63.6) < 1 and abs(a - 180) < 2
    assert 80 < sonnenstand(49.79, 9.93, t - 4.5 * 3600)[1] < 110 and 250 < sonnenstand(49.79, 9.93, t + 4.5 * 3600)[1] < 280


async def test_wann_die_sonne_auf_der_terrasse_ist(b):
    stunde = lambda s: dt.datetime.fromtimestamp(s, b.k.e.zone).hour  # noqa: E731
    r = b.m.lage()["liste"][0]["sonne"]
    assert len(r) == 1 and 9 <= stunde(r[0][0]) <= 11 and 16 <= stunde(r[0][1]) <= 18
    await b.c.ruf("markise/antrieb", {"richtung": 270}, "PUT")
    w = b.m.lage()["liste"][0]["sonne"]
    assert stunde(w[0][0]) >= 13 and stunde(w[-1][1]) >= 20
    await b.c.ruf("markise/antrieb", {"hoehe": 35}, "PUT")
    assert b.m.lage()["liste"][0]["sonne"][-1][1] < w[-1][1] - 7200


async def test_probelauf_schreibt_nur_auf(b):
    await b.lauf(9 * 60)
    assert not b.k.sp.alle("SELECT * FROM probelauf")
    await b.lauf(2 * 60)
    x = b.k.sp.alle("SELECT * FROM probelauf")
    assert [y["ziel"] for y in x] == [100] and "Sonne auf der Terrasse" in x[0]["grund"]
    b.wind(30)
    await b.lauf(10)
    assert [y["art"] for y in b.k.sp.alle("SELECT * FROM probelauf ORDER BY id")] == ["schatten", "boe"] and b.h.fahrten == []
    l = b.m.lage()["liste"][0]["probelauf"]
    assert l["an"] and not l["fertig"] and len(l["liste"][0]["er"]) == 1 and l["liste"][0]["er"][0][2].startswith("Böe 30")


async def test_erst_nach_dem_probelauf(b):
    f = await b.c.ruf("markise/antrieb", {"stufe": "beschatten", "allein": True}, "PUT", status=400)
    assert "Probelauf" in f["fehler"]
    b.tage(14, 2)
    await b.c.ruf("markise/antrieb", {"stufe": "beschatten", "allein": True}, "PUT", status=400)
    b.tage(13, 3)
    await b.c.ruf("markise/antrieb", {"stufe": "beschatten", "allein": True}, "PUT", status=400)
    b.tage()
    assert "Regel" in (await b.c.ruf("markise/antrieb", {"stufe": "beschatten"}, "PUT", status=400))["fehler"]
    await b.c.ruf("markise/antrieb", {"stufe": "beschatten", "allein": True}, "PUT")


async def test_faehrt_bei_sonne_aus_und_danach_ein(b):
    await b.scharf()
    await b.lauf(9 * 60)
    assert b.h.fahrten == []
    await b.lauf(2 * 60)
    assert b.h.fahrten == [("open_cover", None)] and b.m.stand("antrieb")["drin"] is False
    l = b.m.lage()["liste"][0]
    assert l["naechste"]["art"] == "sonne" and "Sonne weg" in l["satz"] and not l["hand"]
    b.u["wolken"] = 70                                                         # ein paar Wolken holen sie nicht herein
    await b.lauf(40 * 60)
    b.u["wolken"] = 95
    await b.lauf(29 * 60)
    assert len(b.h.fahrten) == 1
    await b.lauf(2 * 60)
    assert b.h.fahrten[1:] == [("close_cover", None)] and "scheint die Sonne nicht mehr" in b.m._verlauf("antrieb", b.t)[0]["grund"]
    assert b.meldungen() == []                                                 # Schatten ist keine Meldung wert


async def test_sonne_wandert_weg(b):
    await b.scharf()
    await b.lauf(11 * 60)
    b.t = b.m._sonne_bis(b.m.e("antrieb"), b.t) + 5
    await b.lauf(10)
    assert b.h.fahrten[-1] == ("close_cover", None) and "weg von der Terrasse" in b.m._verlauf("antrieb", b.t)[0]["grund"]


@pytest.mark.parametrize("was,wort", [({"wolken": 60}, "Wolken"), ({"temp": 12}, "kühler"), ({"wind": {"wert": 22, "von": "S", "eigen": True}}, "nur bis 21"), ({"wind": {"wert": 5, "von": "S", "eigen": False}}, "Windmesser"),
    ({"wind": {"wert": 5, "von": "S", "eigen": True, "frisch": False}}, "gerührt"), ({"nass": True}, "regnet"), ({"vorhersage": False}, "Vorhersage"), ({"radar": {"art": "kommt", "ab": 9e9}}, "Regen"), ({"wolken": None}, "unbekannt"), ({"sonne": 200}, "schwach")])
async def test_was_das_ausfahren_verhindert(b, was, wort):
    await b.scharf()
    b.u |= was
    await b.lauf(15 * 60)
    assert b.h.fahrten == [] and wort in b.m.hindernis("antrieb", b.m.e("antrieb"), b.u, b.t, False)


async def test_boeen_in_der_naechsten_stunde(b):
    await b.scharf()
    b.stunden(15, 24, 15)
    assert "Gleich kommen Böen bis 24" in b.m.hindernis("antrieb", b.m.e("antrieb"), b.u, b.t + 60, False)


async def test_eigener_sonnensensor_geht_vor(b):
    await b.scharf()
    b.u |= {"wolken": 100, "sonne": 700}
    await b.lauf(11 * 60)
    assert b.h.fahrten == [("open_cover", None)]


async def test_nach_wind_eine_halbe_stunde_drin(b):
    await b.scharf()
    await b.lauf(11 * 60)
    b.wind(30)
    await b.lauf(10)
    b.wind(5)
    b.h.fahrten.clear()
    await b.lauf(29 * 60)
    assert b.h.fahrten == [] and "Nach dem Wind" in b.m.hindernis("antrieb", b.m.e("antrieb"), b.u, b.t, False)
    await b.lauf(12 * 60)
    assert b.h.fahrten == [("open_cover", None)]


async def test_hoechstens_sechs_fahrten(b):
    await b.scharf()
    for i in range(6):
        b.k.sp.tu("INSERT INTO fahrt(zeit, platz, ziel, wer, grund, stand, art) VALUES(?,'antrieb',?,'Server','','ok','schatten')", int(b.t) - 7200 + i, 100 if i % 2 == 0 else 0)
    await b.lauf(15 * 60)
    assert b.h.fahrten == []
    b.wind(40)
    await b.h.stelle("open_cover")
    await b.lauf(30)
    assert b.h.fahrten == [("close_cover", None)]                             # schützen darf er immer


async def test_deine_hand_geht_vor(b):
    await b.scharf()
    await b.lauf(11 * 60)
    await b.c.ruf("markise/antrieb/fahren", {"ziel": 0})
    await b.lauf(30)
    b.h.fahrten.clear()
    await b.lauf(60 * 60)
    l = b.m.lage()["liste"][0]
    assert b.h.fahrten == [] and l["hand"] == b.um(2027, 6, 16, 5) and "selbst gefahren" in l["satz"]
    await b.c.ruf("markise/antrieb", {"weiter": True}, "PUT")
    await b.lauf(11 * 60)
    assert b.h.fahrten == [("open_cover", None)]


async def test_am_schalter_eingefahren_bleibt_drin(b):
    await b.scharf()
    await b.lauf(11 * 60)
    await b.h.stelle("close_cover")
    await bis(lambda: b.m.stand("antrieb")["drin"])
    b.h.fahrten.clear()
    await b.lauf(60 * 60)
    assert b.h.fahrten == [] and b.m._verlauf("antrieb", b.t)[0]["wer"] == "Hand"


async def test_wie_weit(b):
    await b.scharf()
    await b.c.ruf("markise/antrieb", {"weit": 70}, "PUT")
    await b.lauf(11 * 60)
    assert b.h.fahrten == [("set_cover_position", 70)]


def test_sonnenstaerke():
    from swserver.verbindungen.arten import sonnenstaerke
    x = {"e": "a", "id": "sensor.solar", "name": "Solarstrahlung", "bereich": "sensor", "klasse": "irradiance", "zustand": "512.4", "einheit": "W/m²", "rubrik": "", "zeit": 0}
    assert sonnenstaerke([x]) == 512 and sonnenstaerke([{**x, "klasse": "illuminance", "zustand": "60000", "einheit": "lx"}]) == 500
    assert sonnenstaerke([{**x, "zustand": "unavailable"}]) is None and sonnenstaerke([]) is None


# ---- Fehler-Check und Notfall
async def pruefe(z, p):
    return (await z.c.ruf("pruefung", {"punkt": "markise." + p}))["ergebnis"]


async def test_check_ohne_markise(an):
    for p in ("faehrt", "oft", "draussen"):
        r = (await an.ruf("pruefung", {"punkt": "markise." + p}))["ergebnis"]
        assert r["ergebnis"] == "einstellung" and r["aktion"]["ziel"] == "markise"
    alles = (await an.ruf("pruefung", {"punkt": "alles"}))["ergebnis"]
    assert not [g for g in alles["kette"] if "arkise" in g["name"] or "Sie " in g["name"]]        # wer keine hat, dem fehlt nichts


async def test_check_faehrt_nicht(ohne):
    x = await ohne()
    r = await pruefe(x, "faehrt")
    assert "Fahrprobe" in r["text"] and r["aktion"]["ziel"] == "markise/probe/antrieb"
    await x.c.ruf("markise/antrieb/probe", {"was": "open"})
    await x.c.ruf("markise/antrieb/probe", {"sah": "raus"})
    assert (await pruefe(x, "faehrt"))["ergebnis"] == "nichts"
    x.k.sp.tu("INSERT INTO fahrt(zeit, platz, ziel, wer, grund, stand) VALUES(?,'antrieb',0,'Server','x','fehlt')", int(mk.time.time()))
    r = await pruefe(x, "faehrt")
    assert r["ergebnis"] == "geraet" and "liegt es am Antrieb" in r["text"]


async def test_check_faehrt_zu_oft(z, monkeypatch):
    import time
    assert (await pruefe(z, "oft"))["ergebnis"] == "nichts"
    t = int(time.time()) - 3600
    for i in range(3):
        for d, ziel, wer, art in ((0, 0, "Server", "boe"), (60, 100, "Hand", "")):
            z.k.sp.tu("INSERT INTO fahrt(zeit, platz, ziel, wer, grund, stand, art) VALUES(?,'antrieb',?,?,'','ok',?)", t + i * 600 + d, ziel, wer, art)
    r = await pruefe(z, "oft")
    assert r["ergebnis"] == "einstellung" and "Schalte die Regel dort ab" in r["text"]
    z.k.sp.tu("DELETE FROM fahrt WHERE wer='Hand'")
    assert (await pruefe(z, "oft"))["ergebnis"] == "nichts"
    await z.c.ruf("markise/antrieb", {"klasse": "?"}, "PUT")
    for i in range(3):
        z.k.sp.tu("INSERT INTO fahrt(zeit, platz, ziel, wer, grund, stand, art) VALUES(?,'antrieb',0,'Server','','ok','wind')", t + i)
    assert "Typenschild" in (await pruefe(z, "oft"))["text"]


async def test_check_blieb_draussen(z):
    r = await pruefe(z, "draussen")
    assert r["ergebnis"] == "nichts" and [g for g in r["kette"] if g["name"] == "Notfall-Automation"][0]["ok"] is None
    await z.c.ruf("einstellungen", {"m_leise": True}, "PUT")
    assert "leise" in (await pruefe(z, "draussen"))["text"]
    await z.c.ruf("markise/antrieb", {"stufe": "knoepfe"}, "PUT")
    r = await pruefe(z, "draussen")
    assert "Nur Knöpfe" in r["text"]
    b = json.dumps((await z.c.ruf("pruefung", {"punkt": "markise.draussen"}))["bericht"], ensure_ascii=False)
    assert "Markise Terrasse" not in b and "Station Garten" not in b


async def test_notfall_datei(z):
    d = await z.c.ruf("markise/notfall", {"adresse": "192.168.1.20:8099/irgendwas"})
    y = yaml.safe_load(d["inhalt"])
    assert y["rest"][0]["resource"] == "http://192.168.1.20:8099/api/gesund" and d["datei"].endswith(".yaml")
    a = y["automation"][0]
    assert a["actions"][0]["then"][0] | {"continue_on_error": 1} == {"action": "cover.close_cover", "continue_on_error": 1, "target": {"entity_id": "cover.markise"}}
    assert "current_position" in a["actions"][0]["if"][0]["value_template"]
    for falsch in ("", "http://", "ftp://x", "a b", 'x"\n  - evil: 1', "http://x:99999", "http://nutzer:wort@{{x}}"):
        await z.c.ruf("markise/notfall", {"adresse": falsch}, status=400)
    assert "@" not in (await z.c.ruf("markise/notfall", {"adresse": "http://ich:geheim@haus:80"}))["inhalt"]


async def test_notfall_umgedreht(z):
    z.m._merke("antrieb", raus="close", um=True)
    i = (await z.c.ruf("markise/notfall", {"adresse": "haus"}))["inhalt"]
    assert "cover.open_cover" in i and "(p - 100)" in i and "s != 'open'" in i


async def test_notfall_stand(z):
    n = lambda: notfall.stand(z.k)["art"]  # noqa: E731
    assert n() == "fehlt"
    await z.c.ruf("markise/notfall", {"adresse": "haus"})
    ha = z.k.verb.ha
    ha.zustaende |= {notfall.AUTOMATION: {"s": "on", "a": {}}, notfall.WAECHTER: {"s": "on", "a": {}}}
    assert n() == "laeuft"
    ha.zustaende[notfall.WAECHTER] = {"s": "unavailable", "a": {}}
    assert n() == "blind"
    ha.zustaende[notfall.AUTOMATION] = {"s": "off", "a": {}}
    assert n() == "aus"
    ha.zustaende |= {notfall.AUTOMATION: {"s": "on", "a": {}}, notfall.WAECHTER: {"s": "on", "a": {}}}
    z.m._merke("antrieb", raus="close")
    assert n() == "alt"
    await z.c.ruf("markise/antrieb", {"stufe": "knoepfe"}, "PUT")
    await z.c.ruf("markise/notfall", {"adresse": "haus"}, status=400)
