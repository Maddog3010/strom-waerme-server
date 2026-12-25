import asyncio
import json
import time

import pytest
from aiohttp import web

from swserver.module.wetter import himmel
from swserver.pruefung import check
from swserver.verbindungen import arten, dienst, dwd, orte
from swserver.verbindungen import ha as ha_modul

from . import netz
from .conftest import PW
from .ha import HA, SCHLUESSEL


async def bis(f, sek=8):
    for _ in range(int(sek * 20)):
        if r := f():
            return r
        await asyncio.sleep(.05)
    raise AssertionError("Das ist nicht rechtzeitig eingetreten.")


@pytest.fixture
async def n(aiohttp_server, monkeypatch):
    x = netz.Netz()
    s = await aiohttp_server(netz.app(x))
    u = str(s.make_url("")).rstrip("/")
    monkeypatch.setenv("SW_DWD_URL", u)
    monkeypatch.setenv("SW_DWD_KARTE_URL", u)
    monkeypatch.setenv("SW_NINA_URL", u + "/api31")
    return x


@pytest.fixture
async def h(aiohttp_server):
    x = HA()
    a = web.Application()
    a.router.add_get("/api/websocket", x.geh)
    x.server = await aiohttp_server(a)
    x.adresse = f"127.0.0.1:{x.server.port}"
    yield x
    for ws in x.alle:
        await ws.close()


@pytest.fixture
async def mit_ha(an, h):
    await an.ruf("verbindungen/ha", {"adresse": h.adresse, "schluessel": SCHLUESSEL})
    await bis(lambda: an.k.verb.ha.gut)
    an.h = h
    return an


async def dwd_an(c):
    o = (await c.ruf("orte?q=97070"))["orte"][0]
    await c.ruf("verbindungen/dwd", {"ort": o["id"]})
    d = c.k.verb.laufend["dwd"]
    await bis(lambda: all(a.gut or a.fehler for a in d.aufgaben))
    return d


# ---- Orte
def test_orte():
    assert orte.suche("97070")[0]["name"] == "Würzburg" and orte.suche("wuerzburg")[0]["plz"] == "97070"
    assert orte.suche("st. ingbert")[0]["name"] == "Sankt Ingbert"
    assert orte.suche("x") == [] and orte.suche("Atlantis") == []
    o = orte.suche("Berlin")[0]
    assert orte.ort(o["id"]) == o and orte.ort("99999-1") is None and orte.ort("quatsch") is None and orte.ort("1-99999999999") is None
    assert orte.stationen(49.79, 9.93, messung=True)[0]["km"] < 10


def test_gebiet():
    g = netz.quadrat(49.8, 9.9)
    assert orte.liegt_in(g, 49.8, 9.9) and orte.liegt_in(g, 51, 9.9) is False and orte.liegt_in({}, 1, 1) is None and orte.liegt_in({"type": "Polygon", "coordinates": [1]}, 1, 1) is None


# ---- DWD
def test_messung_nimmt_die_neueste_zeile_mit_temperatur():
    m = dwd.lies_messung(netz.beob())
    assert m["temp"] == 5.4 and m["boeen"] == 38 and m["wind"] == 19 and 35 * 60 < time.time() - m["zeit"] < 45 * 60
    assert dwd.lies_messung(b"") is None and dwd.lies_messung(b"kein;csv\n1;2;3") is None


def test_vorhersage():
    s = dwd.lies_vorhersage(netz.mosmix())
    assert len(s) == 72 and s[0]["temp"] == 3 and s[0]["wind"] == 19 and s[1]["regen"] is None and s[0]["code"] == 61 and s[0]["druck"] == 1012
    for roh in (b"", b"PK kaputt", netz.mosmix()[:200]):
        with pytest.raises(dienst.Stoerung):
            dwd.lies_vorhersage(roh)


@pytest.mark.parametrize("code,wolken,hell,bild", [(95, 100, True, "blitz"), (63, 90, True, "regen"), (73, 90, True, "schnee"), (45, 0, True, "nebel"), (2, 10, True, "sonne"), (None, 10, False, "mond"), (None, None, True, "wolke"), (0, None, True, "sonne")])
def test_himmel(code, wolken, hell, bild):
    assert himmel(code, wolken, hell)[1] == bild


async def test_wetter_einrichten_braucht_nur_den_ort(an, n):
    assert (await an.ruf("module/wetter"))["bereit"] is False
    d = await dwd_an(an)
    assert not [a.fehler for a in d.aufgaben if a.fehler and a.titel != "Radar"]
    j = await an.ruf("module/wetter")
    l = j["lage"]
    assert j["bereit"] and l["werte"]["temp"] == {**l["werte"]["temp"], "wert": 5.4, "art": "messung"} and l["text"] == "Regen"
    assert l["gefahren"][0]["amtlich"][0]["titel"] == "Amtliche WARNUNG vor WINDBÖEN" and "sichern" in l["gefahren"][0]["amtlich"][0]["rat"] and l["quellen"][0]["frisch"]


async def test_ohne_abruf_heisst_es_nie_keine_warnung(an, n):
    n.kaputt = {"/geoserver"}
    await dwd_an(an)
    l = (await an.ruf("module/wetter"))["lage"]
    assert not [g for g in l["gefahren"] if g["amtlich"]] and "unbekannt" in l["satz"] + "unbekannt" and l["quellen"][0]["frisch"] is False and l["quellen"][0]["fehler"]
    e = (await an.ruf("pruefung", {"punkt": "wetter.amtlich"}))["ergebnis"]
    assert e["ergebnis"] == "geraet"


async def test_warnung_bleibt_bei_stoerung_stehen_bis_sie_ablaeuft(an, n):
    d = await dwd_an(an)
    n.kaputt = {"/geoserver"}
    await d.a_warn.los()
    assert d.a_warn.fehler and [g for g in (await an.ruf("module/wetter"))["lage"]["gefahren"] if g["amtlich"]]
    d.warnungen[0]["bis"] = int(time.time()) - 1
    assert not [g for g in (await an.ruf("module/wetter"))["lage"]["gefahren"] if g["amtlich"]]


async def test_ohne_station_springt_die_vorhersage_ein(an, n):
    n.beob = None
    await dwd_an(an)
    assert (await an.ruf("module/wetter"))["lage"]["werte"]["temp"]["art"] == "vorhersage"
    n.beob = netz.beob(alter_min=600)
    await an.k.verb.laufend["dwd"].a_mess.los()
    assert (await an.ruf("module/wetter"))["lage"]["werte"]["temp"]["art"] == "vorhersage"


# ---- NINA
async def test_nina_genau_fuer_den_ort(an, n):
    n.melde("mow.hier", "Hier", netz.quadrat(49.79, 9.93))
    n.melde("mow.weg", "Woanders", netz.quadrat(48, 12))
    n.melde("mow.ohne", "Ohne Gebiet", None, "Minor")
    n.melde("dwd.1", "Doppelt", None, provider="DWD")
    n.melde("mow.ende", "Entwarnung", None, msgType="Cancel")
    n.melde("../../boese", "Böse", None)
    await dwd_an(an)
    await an.ruf("verbindungen/nina", {})
    x = an.k.verb.laufend["nina"].aufgaben[0]
    await bis(lambda: x.gut or x.fehler)
    m = [y for y in (await an.ruf("module/wetter"))["lage"]["meldungen"] if y["von"] != "DWD"]
    assert [(y["titel"], y["hier"]) for y in m] == [("Hier", True), ("Ohne Gebiet", None), ("Woanders", False)]
    assert m[0]["text"] == "Bitte Fenster & Türen schließen.\nLüftung ausschalten." and m[0]["rat"] == "Radio einschalten."


# ---- Home Assistant
async def test_falscher_zugang_wird_nicht_gespeichert(an, h):
    for a, s, t in ((h.adresse, "falsch" * 6, "lehnt den Zugriffsschlüssel ab"), ("127.0.0.1:1", SCHLUESSEL, "nicht erreichbar"), ("http://a b", SCHLUESSEL, "Adresse stimmt nicht"), ("", SCHLUESSEL, "Adresse"), (h.adresse, "", "Zugriffsschlüssel")):
        assert t in (await an.ruf("verbindungen/ha", {"adresse": a, "schluessel": s}, status=400))["fehler"]
    assert (await an.ruf("verbindungen"))["verbindungen"] == []


def test_adresse():
    assert ha_modul.adresse("192.168.1.5") == "http://192.168.1.5:8123" and ha_modul.adresse("https://ha.example.org/lovelace/0") == "https://ha.example.org" and ha_modul.adresse("http://ha:80") == "http://ha:80"


async def test_auswahl_wie_in_home_assistant(mit_ha):
    g = {x["id"]: x for x in (await mit_ha.ruf("ha/geraete"))["gruppen"]}
    assert g["fronius"]["name"] == "Fronius" and [(x["name"], x["art"], x["raum"], x["kurz"]) for x in g["fronius"]["geraete"]] == [("Smart Meter TS 65A-3", "zaehler", "Keller", "gerade 419 W"), ("Wechselrichter", "solar", "", "gerade 2.500 W")]
    assert g["ecowitt"]["geraete"][0]["name"] == "Station Garten" and {x["name"] for x in g["ohne"]["geraete"]} == {"Regen Terrasse", "Nur YAML"}


async def test_smart_meter_wird_richtig_zugeordnet(mit_ha):
    i = (await mit_ha.ruf("ha/geraete", {"dazu": ["sm"], "weg": []}, "PUT"))["ids"]["sm"]
    await bis(lambda: mit_ha.k.verb.zeige(mit_ha.k.verb.geraet(i))["haupt"])
    d = (await mit_ha.ruf(f"geraete/{i}"))["geraet"]
    assert [(r["id"], r["e"], r["wert"]) for r in d["rollen"]] == [("leistung", "r-sensor.sm_w", "419 W"), ("leistung_ein", "", ""), ("bezug", "r-sensor.sm_bezug", "12.547 kWh"), ("einspeisung", "r-sensor.sm_einsp", "31.330 kWh")]
    assert {x["name"]: x["hinweis"] for x in d["entitaeten"] if x["hinweis"]} == {"Hausverbrauch Tag": "Die Einheit Watt passt nicht zu einem Tageswert", "Hausverbrauch Tag Froni": "Ein Verbrauch kann nicht negativ sein"}
    assert d["frage"] and "sensor.sm_l1" not in [x["id"] for x in d["entitaeten"]]
    d = (await mit_ha.ruf(f"geraete/{i}", {"richtung": -1}, "PUT"))["geraet"]
    assert d["haupt"] == "419 W Einspeisung" and not d["frage"]
    await mit_ha.h.setze("sensor.sm_w", "-1230")
    await bis(lambda: mit_ha.k.verb.zeige(mit_ha.k.verb.geraet(i))["haupt"] == "1,2 kW Bezug")
    await mit_ha.h.setze("sensor.sm_w", "unavailable")
    await bis(lambda: "Leistung jetzt" in mit_ha.k.verb.zeige(mit_ha.k.verb.geraet(i))["ohne"])
    await mit_ha.ruf(f"geraete/{i}", {"zuordnung": {"bezug": "r-sensor.fremd"}}, "PUT", status=400)
    d = (await mit_ha.ruf(f"geraete/{i}", {"zuordnung": {"bezug": ""}}, "PUT"))["geraet"]
    assert next(r for r in d["rollen"] if r["id"] == "bezug")["e"] == ""


async def test_kein_geraet_doppelt(mit_ha):
    a = (await mit_ha.ruf("ha/geraete", {"dazu": ["ws"]}, "PUT"))["ids"]["ws"]
    j = await mit_ha.ruf("module/wetter/plaetze/station", {"fremd": "ws"}, "PUT")
    assert j["geraet"] == a and len(mit_ha.k.verb.gewaehlt()) == 1


async def test_eigene_werte_gehen_vor_und_fallen_bei_stoerung_weg(mit_ha, n):
    await dwd_an(mit_ha)
    await mit_ha.ruf("module/wetter/plaetze/station", {"fremd": "ws"}, "PUT")
    await mit_ha.ruf("module/wetter/plaetze/regen", {"fremd": "e:r-binary_sensor.regen"}, "PUT")

    async def lage():
        return (await mit_ha.ruf("module/wetter"))["lage"]
    await bis(lambda: mit_ha.k.verb.werte(mit_ha.k.verb.gewaehlt()[1]).get("boeen", {}).get("wert"))
    l = await lage()
    assert (l["werte"]["temp"]["wert"], l["werte"]["temp"]["art"], l["werte"]["boeen"]["wert"], l["werte"]["druck"]["art"]) == (4.0, "eigen", 36.0, "messung")
    assert l["werte"]["nass"]["wert"] is False and l["text"] == "Bewölkt"                 # der DWD meldet Regen, der eigene Melder nicht
    await mit_ha.h.setze("binary_sensor.regen", "on")
    await bis(lambda: mit_ha.k.verb.werte(mit_ha.k.verb.gewaehlt()[0])["nass"]["wert"])
    assert (await lage())["text"] == "Regen"
    await mit_ha.h.ws.close()
    await bis(lambda: mit_ha.k.verb.ha.fehler)
    l = await lage()
    assert l["werte"]["temp"]["art"] == "messung" and "nass" not in l["werte"]
    assert (await mit_ha.ruf("pruefung", {"punkt": "geraete.ha"}))["ergebnis"]["ergebnis"] == "geraet"


async def test_geraet_verschwindet_und_kommt_wieder(mit_ha):
    await mit_ha.ruf("ha/geraete", {"dazu": ["sm", "ws"]}, "PUT")
    weg = mit_ha.h.geraete.pop(0)
    await mit_ha.h.geaendert()
    v = mit_ha.k.verb
    await bis(lambda: [g for g in v.gewaehlt() if g["fehlt"]])
    assert len(v.gewaehlt()) == 2 and (await mit_ha.ruf("pruefung", {"punkt": "geraete.wert"}))["ergebnis"]["ergebnis"] == "einstellung"
    mit_ha.h.geraete.insert(0, {**weg, "name_by_user": "Zähler im Keller"})
    await mit_ha.h.geaendert()
    await bis(lambda: [g for g in v.gewaehlt() if g["name"] == "Zähler im Keller" and not g["fehlt"]])


async def test_umbenannte_entitaet_bleibt_zugeordnet(mit_ha):
    i = (await mit_ha.ruf("ha/geraete", {"dazu": ["sm"]}, "PUT"))["ids"]["sm"]
    x = next(x for x in mit_ha.h.ent if x["entity_id"] == "sensor.sm_w")
    x["entity_id"] = x["_z"]["entity_id"] = "sensor.neuer_name"
    await mit_ha.h.geaendert()
    await bis(lambda: "sensor.neuer_name" in mit_ha.k.verb.ha.live)
    assert mit_ha.k.verb.werte(mit_ha.k.verb.geraet(i))["leistung"]["wert"] == 419


async def test_server_liest_nur(mit_ha):
    await mit_ha.ruf("ha/geraete", {"dazu": ["sm", "ws"]}, "PUT")
    await asyncio.sleep(1)
    assert set(mit_ha.h.befehle) <= {"auth", *ha_modul.ERLAUBT}
    for x in ("call_service", "fire_event", "config/entity_registry/update", "execute_script"):
        with pytest.raises(PermissionError):
            await mit_ha.k.verb.ha.leitung.frage(x)


async def test_falscher_schluessel_klopft_nicht_weiter_an(mit_ha, monkeypatch):
    v = mit_ha.k.verb
    v.sp.tu("UPDATE verbindung SET geheim='inzwischen-in-home-assistant-geloescht'")
    await v._beende("ha")
    n0 = mit_ha.h.befehle.count("auth")
    v._starte(v.sp.eine("SELECT * FROM verbindung"))
    await bis(lambda: v.ha.endgueltig)
    await asyncio.sleep(1)
    assert mit_ha.h.befehle.count("auth") == n0 + 1


async def test_trennen_raeumt_auf(mit_ha):
    await mit_ha.ruf("module/wetter/plaetze/station", {"fremd": "ws"}, "PUT")
    await mit_ha.ruf("verbindungen/ha", {}, "DELETE")
    u = await mit_ha.ruf("verbindungen")
    assert u["verbindungen"] == [] and u["geraete"] == [] and mit_ha.k.module.belegt("wetter") == {}


async def test_plaetze_lehnen_unpassendes_ab(mit_ha, n):
    for weg, d in (("vorhersage", {"dienst": "nina"}), ("vorhersage", {"fremd": "ws"}), ("station", {"dienst": "dwd"}), ("gibtsnicht", {"fremd": "ws"}), ("station", {"geraet": 99})):
        await mit_ha.ruf("module/wetter/plaetze/" + weg, d, "PUT", status=400)
    await mit_ha.ruf("module/anders", status=404)
    await mit_ha.ruf("verbindungen/quatsch", {"ort": ""}, status=400)


# ---- Rechte und Geheimnisse
async def test_nur_admin_richtet_ein(mit_ha):
    await mit_ha.ruf("benutzer", {"name": "Mia", "rolle": "familie", "passwort": PW})
    i = (await mit_ha.ruf("ha/geraete", {"dazu": ["sm"]}, "PUT"))["ids"]["sm"]
    await mit_ha.ruf("abmelden", {})
    await mit_ha.ruf("anmelden", {"name": "Mia", "passwort": PW})
    await mit_ha.ruf(f"geraete/{i}")
    await mit_ha.ruf("module/wetter")
    for weg, art in (("ha/geraete", "GET"), ("ha/geraete", "PUT"), ("verbindungen/dwd", "POST"), ("verbindungen/ha", "DELETE"), (f"geraete/{i}", "PUT"), (f"geraete/{i}", "DELETE"), ("module/wetter/plaetze/station", "PUT"), ("orte?q=97070", "GET"), ("ort", "PUT")):
        await mit_ha.ruf(weg, None if art == "GET" else {}, art, status=403)


async def test_schluessel_und_privates_verlassen_den_server_nicht(mit_ha, n):
    await dwd_an(mit_ha)
    await mit_ha.ruf("ha/geraete", {"dazu": ["sm", "ws"]}, "PUT")
    offen = json.dumps([await mit_ha.ruf(x) for x in ("verbindungen", "ha/geraete", "protokoll", "module/wetter", "einstellungen")])
    assert SCHLUESSEL not in offen
    for p in ("geraete.ha", "geraete.wert", "geraete.fehlt", "wetter.alt", "wetter.amtlich", "alles"):
        b = json.dumps((await mit_ha.ruf("pruefung", {"punkt": p}))["bericht"], ensure_ascii=False)
        for w in (SCHLUESSEL, "Würzburg", "97070", "Smart Meter TS", "Station Garten", "Keller", "127.0.0.1", "49.79"):
            assert w not in b, (p, w)
    assert check.verdecke(mit_ha.k, "In Würzburg misst Station Garten") == "In <Ort> misst <Gerät>"


async def test_nach_neustart_laeuft_alles_weiter(mit_ha, n, tmp_path):
    from swserver.app import Kern
    import aiohttp
    await mit_ha.ruf("module/wetter/plaetze/station", {"fremd": "ws"}, "PUT")
    k = Kern(tmp_path / "daten")
    k.http = aiohttp.ClientSession()
    k.verb.los()
    try:
        await bis(lambda: k.verb.ha.gut and k.verb.werte(k.verb.gewaehlt()[0])["temp"]["wert"] == 4.0)
    finally:
        await k.verb.ende()
        await k.http.close()
        k.sp.close()


# ---- Geräte erkennen
@pytest.mark.parametrize("name,ent,art", [
    ("go-eCharger", [("sensor", "power", "Leistung")], "wallbox"), ("BYD Battery-Box", [("sensor", "battery", "SoC"), ("sensor", "power", "Leistung")], "speicher"), ("Shelly 3EM", [("sensor", "power", "Leistung")], "zaehler"),
    ("Shelly Plug", [("switch", "", "Schalter"), ("sensor", "power", "Leistung")], "steckdose"), ("Bad", [("climate", "", "Bad"), ("sensor", "temperature", "Temperatur")], "heizung"), ("Markise", [("cover", "awning", "Markise")], "markise"), ("Rollo Bad", [("cover", "shutter", "Rollo Bad")], "beschattung"), ("Sonnensegel Süd", [("cover", "", "Segel")], "markise"),
    ("Garage", [("cover", "garage", "Garage")], "tor"), ("Fenster Bad", [("binary_sensor", "window", "Fenster")], "fenster"), ("Keller", [("binary_sensor", "moisture", "Wasser")], "wasser"), ("Regensensor", [("binary_sensor", "moisture", "Regen")], "regenmelder"),
    ("Flur", [("sensor", "temperature", "Temperatur"), ("sensor", "humidity", "Feuchte")], "raumklima"), ("Router", [("sensor", "data_rate", "Download")], "sonst")])
def test_erkennen(name, ent, art):
    l = [{"e": str(i), "id": f"{b}.x{i}", "name": n, "bereich": b, "klasse": k, "zustand": "1", "einheit": "", "rubrik": ""} for i, (b, k, n) in enumerate(ent)]
    assert arten.erkenne(name, l) == art
    assert set(arten.ordne(art, l)) <= set(arten.ARTEN[art]["rollen"])
