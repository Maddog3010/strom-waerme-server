import gzip
import time

import pytest

from swserver.module import gefahren as gf
from swserver.module import wetter
from swserver.verbindungen import radar
from swserver.verbindungen.dienst import Stoerung

from . import netz
from .test_verbindungen import bis, dwd_an, h, mit_ha, n  # noqa: F401

T = 1_800_000_000
G = {"sturm": 50, "gewitter": None, "regen": 10, "glaette": 0, "hitze": 30}


def std(i, **x):
    return {"zeit": T + i * 3600, "temp": 8.0, "wind": 10, "boeen": 20, "richtung": 200, "regen": 0.0, "druck": 1010, "wolken": 80, "hell": True, "code": 3, **x}


# ---- Stufen
@pytest.mark.parametrize("art,x,g,st", [
    ("sturm", {"boeen": 49}, 50, 0), ("sturm", {"boeen": 50}, 50, 1), ("sturm", {"boeen": 65}, 50, 2), ("sturm", {"boeen": 104}, 50, 2), ("sturm", {"boeen": 105}, 50, 3), ("sturm", {"boeen": 140}, 50, 4), ("sturm", {"boeen": 70}, 80, 0), ("sturm", {"boeen": 40}, 40, 1),
    ("regen", {"regen": 10}, 10, 1), ("regen", {"regen": 25}, 10, 3), ("regen", {"regen": 40}, 10, 4), ("regen", {"regen": None}, 10, 0),
    ("glaette", {"temp": 0}, 0, 1), ("glaette", {"temp": 1, "regen": .3}, 0, 1), ("glaette", {"temp": 1}, 0, 0), ("glaette", {"temp": -11}, 0, 2), ("glaette", {"temp": 2, "code": 67}, 0, 3), ("glaette", {"temp": .5, "code": 73}, -5, 1), ("glaette", {"temp": -2}, -5, 0),
    ("hitze", {"temp": 30}, 30, 1), ("hitze", {"temp": 35}, 30, 2), ("hitze", {"temp": 38}, 30, 3), ("gewitter", {"code": 95}, None, 1), ("gewitter", {"code": 96}, None, 2), ("gewitter", {"code": 63}, None, 0)])
def test_stufen(art, x, g, st):
    assert gf.stufe(art, x, g) == st


def test_vorhersage_wird_zu_zeitraeumen():
    l = [std(i) for i in range(1, 48)]
    for i, b in ((5, 55), (6, 72), (8, 60), (20, 52)):         # die Pause bei 7 gehört dazu, die 20 ist ein neuer Zeitraum
        l[i - 1]["boeen"] = b
    r = gf.aus_vorhersage(l, G, T)
    assert [(x["ab"] - T, x["bis"] - T, x["stufe"], x["wert"], x["titel"]) for x in r] == [(4 * 3600, 8 * 3600, 2, 72, "Sturmböen"), (19 * 3600, 20 * 3600, 1, 52, "Windböen")]
    assert gf.aus_vorhersage(l, {"hitze": 30}, T) == [] and gf.aus_vorhersage([std(60, boeen=200)], G, T) == []


def test_frost_nimmt_den_kaeltesten_wert():
    r = gf.aus_vorhersage([std(1, temp=-1), std(2, temp=-4), std(3, temp=-2)], G, T)
    assert len(r) == 1 and r[0]["wert"] == -4 and r[0]["um"] == T + 7200


def test_eine_gefahr_steht_genau_einmal_da():
    amt = {**gf.eintrag("sturm", 1, T - 3600, T + 7200, "dwd", None, T), "titel": "Amtliche WARNUNG vor WINDBÖEN", "amtlich": {"von": "DWD"}}
    r = gf.fuege_zusammen([amt, gf.eintrag("sturm", 2, T + 3600, T + 4 * 3600, "vorhersage", 72, T + 7200), gf.eintrag("sturm", 1, T + 40 * 3600, T + 41 * 3600, "vorhersage", 55, T), gf.eintrag("glaette", 1, T, T + 10, "vorhersage", 0, T)], T)
    s = [x for x in r if x["art"] == "sturm"]
    assert len(s) == 2 and s[0]["laeuft"] and (s[0]["jetzt"], s[0]["stufe"], s[0]["titel"], s[0]["spaeter"]["titel"], s[0]["spaeter"]["ab"]) == (1, 2, "Amtliche WARNUNG vor WINDBÖEN", "Sturmböen", T + 3600) and s[0]["bis"] == T + 4 * 3600 and s[1]["laeuft"] is False
    zwei = gf.fuege_zusammen([{**amt, "art": "", "titel": "A"}, {**amt, "art": "", "titel": "B"}], T)
    assert len(zwei) == 2                                    # Unbekanntes wird nie zusammengeworfen


def test_amtliche_arten():
    for t, a in (("Amtliche UNWETTERWARNUNG vor SCHWEREM GEWITTER mit ORKANBÖEN", "gewitter"), ("Amtliche WARNUNG vor STURMBÖEN", "sturm"), ("Amtliche WARNUNG vor GLÄTTE", "glaette"), ("Amtliche WARNUNG vor NEBEL", ""), ("Amtliche WARNUNG vor ERGIEBIGEM DAUERREGEN", "regen"), ("Amtliche WARNUNG vor SCHNEEVERWEHUNG", "glaette")):
        assert gf.amtliche_art(t) == a


# ---- Messwerte
def test_einzelne_boee_zaehlt_nicht():
    m = gf.Messung()
    m.nimm("sturm", {"boeen": 80}, 50, T, T, "station")
    assert m.liste(T) == []
    m.nimm("sturm", {"boeen": 20}, 50, T + 20, T + 20, "station")
    m.nimm("sturm", {"boeen": 80}, 50, T + 40, T + 40, "station")
    assert m.liste(T + 40) == []
    m.nimm("sturm", {"boeen": 90}, 50, T + 60, T + 60, "station")
    assert m.liste(T + 60)[0]["wert"] == 90


def test_gefahr_endet_nach_dreissig_ruhigen_minuten():
    m = gf.Messung()
    for i in range(3):
        m.nimm("sturm", {"boeen": 60}, 50, T + i, T + i, "station")
    m.nimm("sturm", {"boeen": 47}, 50, T + 1500, T + 1500, "station")      # knapp darunter
    m.nimm("sturm", {"boeen": 10}, 50, T + 3000, T + 3000, "station")
    assert m.liste(T + 3200) and not m.liste(T + 1500 + 1801)


def test_dwd_station_braucht_keine_bestaetigung():
    m = gf.Messung()
    m.nimm("sturm", {"boeen": 60}, 50, T, T, "messung", sicher=True)
    assert m.liste(T)


# ---- Radar
def test_projektion_trifft_die_ecken_des_dwd():
    for lat, lon, x, y in ((55.862087108249824, 1.463301510256666, -.5, -.5), (45.68460578137082, 16.580869348598274, 1099.5, 1199.5)):
        assert radar.punkt(lat, lon) == pytest.approx((x, y), abs=.001)


def test_radar_lesen():
    x, y = radar.punkt(49.7939, 9.9512)
    r = radar.lies(netz.radar_tar(T, lambda m: [(x - 60 + m, y, 20, 12)]), 49.7939, 9.9512)        # zieht mit 60 km/h nach Osten
    assert len(r["bilder"]) == 25 and r["regen_in_der_naehe"] and all(len(b["bild"]) == 240 * 240 for b in r["bilder"])
    e = radar.regen(r["bilder"], T)
    assert e["art"] == "kommt" and 40 * 60 <= e["ab"] - T <= 50 * 60 and 25 * 60 <= e["bis"] - e["ab"] <= 40 * 60 and e["staerke"] == "stark" and not e["offen"]
    mitte = r["bilder"][12]["bild"][120 * 240 + 120]
    assert mitte == 6                                                       # 10 bis 20 mm/h


def test_radar_lehnt_fremdes_format_ab():
    for roh in (b"", b"kein tar", netz.hdf5([])):
        with pytest.raises(Stoerung):
            radar.lies(roh, 49.8, 9.9)
    with pytest.raises(Stoerung):
        radar._gitter(netz.hdf5([])[:-3000])
    with pytest.raises(Stoerung):
        radar._gitter(b"\x89HDF\r\n\x1a\n" + b"ohne Gain")


def test_starkregen_aus_dem_radar():
    b = [{"zeit": T + i * 300, "hier": 24.0 if 3 <= i < 12 else 0.0} for i in range(25)]
    r = gf.aus_radar(b, 10, T)
    assert r[0]["wert"] == 18 and r[0]["stufe"] == 2 and gf.aus_radar(b, 20, T) == [] and gf.aus_radar(b, None, T) == []


def test_karte_zeigt_nachbarstaedte():
    x, y = radar.punkt(49.7939, 9.9512)
    k = radar.karte(round(x) - 120, round(y) - 120)
    assert {"Frankfurt", "Nürnberg"} <= {o[0] for o in k["orte"]} and k["laender"] and k["kreise"]


# ---- Zusammenspiel
async def test_regen_kommt_steht_im_satz(an, n):  # noqa: F811
    x, y = radar.punkt(49.7939, 9.9512)
    n.radar = lambda m: [(x - 60 + m, y, 20, 12)]
    n.warnungen = []
    await dwd_an(an)
    l = (await an.ruf("module/wetter"))["lage"]
    assert l["satz"].startswith("Regen ab ") and "stark" in l["satz"] and l["regen"]["art"] == "kommt"
    assert l["text"] == "Bewölkt" and l["werte"]["regenrate"]["art"] == "radar"          # die Vorhersage sagt Regen, das Radar noch nicht
    r = await an.ruf("wetter/radar")
    assert r["da"] and len(r["zeiten"]) == 25 and r["karte"]["orte"]
    b = await an.get("/api/wetter/radar/bilder")
    assert b.status == 200 and len(await b.read()) == 25 * 240 * 240
    assert (await an.ruf("pruefung", {"punkt": "wetter.radar"}))["ergebnis"]["ergebnis"] == "nichts"


async def test_ohne_radar_laeuft_alles_andere(an, n):  # noqa: F811
    await dwd_an(an)
    l = (await an.ruf("module/wetter"))["lage"]
    assert l["regen"] is None and l["werte"]["temp"] and (await an.ruf("wetter/radar"))["da"] is False
    assert (await an.get("/api/wetter/radar/bilder")).status == 404
    assert (await an.ruf("pruefung", {"punkt": "wetter.radar"}))["ergebnis"]["ergebnis"] == "geraet"


async def test_tage_und_stunden(an, n):  # noqa: F811
    n.mosmix = netz.mosmix(240)
    await dwd_an(an)
    l = (await an.ruf("module/wetter"))["lage"]
    assert len(l["tage"]) == 7 and all(t["min"] <= t["max"] for t in l["tage"]) and l["tage"][1]["min"] == 3 and l["tage"][1]["max"] == 8.5 and 47 <= len(l["stunden"]) <= 49


async def test_eigene_station_loest_warnung_aus(mit_ha, n):  # noqa: F811
    n.warnungen = []
    n.mosmix = netz.mosmix(code="3.00")
    d = await dwd_an(mit_ha)
    d.stunden = [{**s, "boeen": 20} for s in d.stunden]
    await mit_ha.ruf("module/wetter/plaetze/station", {"fremd": "ws"}, "PUT")
    k = mit_ha.k

    async def boe(v):
        await mit_ha.h.setze("sensor.ws_boe", v)
        await bis(lambda: k.verb.werte(k.verb.gewaehlt()[0])["boeen"]["wert"] == round(float(v) * 3.6, 4))
    await boe("20")                                             # 72 km/h
    k.waechter.schritt()
    assert not (await mit_ha.ruf("module/wetter"))["lage"]["gefahren"]
    k.waechter.schritt(time.time() + 130)
    g = (await mit_ha.ruf("module/wetter"))["lage"]["gefahren"]
    assert [(x["titel"], x["laeuft"], x["jetzt"], x["eigen"]) for x in g] == [("Sturmböen", True, 2, True)] and g[0]["gruende"][0].startswith("Deine Station: Böen bis 72 km/h")
    p = (await mit_ha.ruf("protokoll"))["eintraege"]
    assert [x["text"] for x in p if x["art"] == "wetter"] == ["Sturmböen, Stufe 2"]
    await mit_ha.ruf("einstellungen", {"w_sturm": 80}, "PUT")
    assert k.e["w_sturm"] == 80
    r = await mit_ha.ruf("wetter/rueckblick")
    assert r["tage"][0]["boeen"] == 72 and r["treffer"]["sturm"] == 0 and r["tage"][0]["stufe"] == 2
    await mit_ha.ruf("einstellungen", {"w_sturm_an": False}, "PUT")
    assert not (await mit_ha.ruf("module/wetter"))["lage"]["gefahren"]
    assert "Vorbei: Sturmböen" in [x["text"] for x in (await mit_ha.ruf("protokoll"))["eintraege"]]
    assert (await mit_ha.ruf("pruefung", {"punkt": "wetter.eigen"}))["ergebnis"]["ergebnis"] == "einstellung"


async def test_unsinn_vom_sensor_zaehlt_nicht(mit_ha, n):  # noqa: F811
    await dwd_an(mit_ha)
    await mit_ha.ruf("module/wetter/plaetze/station", {"fremd": "ws"}, "PUT")
    await bis(lambda: mit_ha.k.verb.werte(mit_ha.k.verb.gewaehlt()[0]).get("boeen", {}).get("wert"))
    await mit_ha.h.setze("sensor.ws_boe", "60")                 # 216 km/h, der DWD misst 38
    await bis(lambda: mit_ha.k.verb.werte(mit_ha.k.verb.gewaehlt()[0])["boeen"]["wert"] == 216)
    l = (await mit_ha.ruf("module/wetter"))["lage"]
    assert l["werte"]["boeen"]["wert"] == 38 and l["seltsam"] == ["Böen"]
    assert (await mit_ha.ruf("pruefung", {"punkt": "wetter.eigen"}))["ergebnis"]["ergebnis"] == "geraet"


async def test_grenzen_werden_geprueft(an):
    for x in ({"w_sturm": 5}, {"w_sturm": True}, {"w_sturm": "50"}, {"w_glaette": 9}, {"w_hitze": 30.5}):
        await an.ruf("einstellungen", x, "PUT", status=400)
    await an.ruf("einstellungen", {"w_glaette": 1}, "PUT")
    assert (await an.ruf("protokoll"))["eintraege"][0]["text"] == "Frost ab °C: 1"


def test_satz():
    class K:
        class e:
            zone = __import__("zoneinfo").ZoneInfo("Europe/Berlin")
    q = [{"frisch": True, "fehler": ""}]
    l = {"regen": None, "gefahren": [], "werte": {}, "quellen": q, "stunden": [1]}
    assert "nichts Gefährliches" in wetter.satz(K, l, T)
    assert "unbekannt" in wetter.satz(K, {**l, "quellen": [{"frisch": False, "fehler": "x"}]}, T)
    assert wetter.amtlich_kurz("Amtliche WARNUNG vor SCHWEREM GEWITTER mit ORKANBÖEN") == "Warnung vor Schwerem Gewitter mit Orkanböen"
    g = {"titel": "Warnung vor Sturmböen", "eigen": False, "laeuft": True, "ab": T - 9, "bis": T + 7200}
    assert wetter.satz(K, {**l, "gefahren": [g]}, T) == "Warnung vor Sturmböen bis 11 Uhr."
    assert "Es tropft" in wetter.satz(K, {**l, "regen": {"art": "trocken"}, "werte": {"nass": {"wert": True, "art": "eigen"}}}, T)


def test_paket_bleibt_klein():
    from swserver.verbindungen.orte import DATEN
    assert len(gzip.decompress((DATEN / "karte.gz").read_bytes())) > 100_000 and sum(p.stat().st_size for p in DATEN.iterdir()) < 700_000
