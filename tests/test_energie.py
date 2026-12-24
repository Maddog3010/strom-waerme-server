import datetime as dt
import json
import time

import pytest

from swserver.module.energie import FELDER, NACHGEHOLT, OHNE_SPEICHER, Energie, sonnenhoehe, teile
from swserver.verbindungen import arten, fronius
from swserver.verbindungen.dienst import Stoerung

from . import fron
from .test_verbindungen import bis, h, mit_ha  # noqa: F401

T = 1_800_014_400                       # 15. Januar 2027, 12 Uhr UTC, 13 Uhr in Deutschland


@pytest.fixture
async def f(aiohttp_server, monkeypatch):
    monkeypatch.setattr(fronius, "ABSTAND", 0)
    x = fron.Fronius()
    x.server = await aiohttp_server(fron.app(x))
    x.adresse = f"127.0.0.1:{x.server.port}"
    return x


@pytest.fixture
async def m(an, f):
    r = await an.ruf("verbindungen/fronius", {"adresse": f.adresse})
    assert r["zaehler"]
    fr = an.k.verb.laufend["fronius"]
    await bis(lambda: fr.a_geraet.gut)
    an.f, an.fr, an.e = f, fr, an.k.energie
    return an


# ---- Aufteilen
@pytest.mark.parametrize("x,soll", [
    (dict(netz=500, solar=0), dict(last=500, netz=500, bezug=500)),
    (dict(netz=-1720, solar=3828, aus=493, module=493), dict(last=2601, direkt=2601, ein=1720, erz=4321, akku_s=0)),
    (dict(netz=0, solar=3000, ein=1000), dict(last=2000, direkt=2000, lade_s=1000, lade_n=0)),
    (dict(netz=1500, solar=0, ein=1000), dict(last=500, netz=500, bezug=1500, lade_n=1000, lade_s=0)),
    (dict(netz=0, solar=0, aus=400), dict(last=400, akku_s=400, netz=0)),
    (dict(netz=0, solar=0, aus=400, sonne=.25), dict(last=400, akku_s=100, akku_n=300)),
    (dict(netz=-1400, solar=0, aus=2400), dict(last=1000, akku_s=1000, ein=1400)),          # der Speicher speist ein, das ist kein Verbrauch
    (dict(netz=0, solar=0, aus=200, module=500), dict(last=200, direkt=200, akku_s=0, lade_s=300, erz=500)),
    (dict(netz=-500, solar=0), dict(last=0, ein=500, direkt=0))])
def test_teile(x, soll):
    t = teile(**x)
    assert {a: round(t[a]) for a in soll} == soll
    assert t["direkt"] + t["akku_s"] + t["akku_n"] + t["netz"] == pytest.approx(t["last"])


def test_bilanz_geht_immer_auf():
    import random
    z = random.Random(3)
    for _ in range(3000):
        haus, solar, module = z.uniform(0, 8000), z.uniform(0, 9000), z.uniform(0, 900)
        aus, ein = (z.uniform(0, 1200), 0) if z.random() < .5 else (0, z.uniform(0, 1200))
        t = teile(haus - solar - aus + ein, solar, aus, ein, module, z.random())
        assert t["last"] == pytest.approx(haus) and min(t.values()) >= -1e-6
        assert t["direkt"] + t["akku_s"] + t["akku_n"] + t["netz"] == pytest.approx(haus)
        assert t["bezug"] == pytest.approx(t["netz"] + t["lade_n"]) or t["ein"] > 0


def test_sonne():
    juni = dt.datetime(2026, 6, 21, 11, 25, tzinfo=dt.timezone.utc).timestamp()
    assert sonnenhoehe(49.8, 9.9, juni) == pytest.approx(63.6, abs=1)
    assert sonnenhoehe(49.8, 9.9, T) > 10 and sonnenhoehe(49.8, 9.9, T + 6 * 3600) < -10
    dez = dt.datetime(2026, 12, 24, 7, 15, tzinfo=dt.timezone.utc).timestamp()      # Sonnenaufgang in Würzburg gegen 8:15 Uhr
    assert abs(sonnenhoehe(49.8, 9.9, dez)) < 2


# ---- Fronius
async def test_fronius_verbinden(m):
    s = (await m.ruf("module/energie"))
    p = {x["id"]: x["inhalt"] for x in s["plaetze"]}
    assert p["zaehler"]["name"] == p["solar"]["name"] == "Fronius" and p["speicher"] is None and s["bereit"]
    assert m.fr.zaehler["name"] == "Smart Meter TS 65A-3" and m.fr.geraet == "Symo Dach" and m.fr.jetzt["netz"] == -1720
    m.e.schritt()
    j = (await m.ruf("module/energie"))["lage"]
    assert j["jetzt"]["last"] == 2108 and j["satz"] == "Die Sonne deckt alles und schickt 1,7 kW ins Netz."


async def test_fronius_haelt_abstand(an, f, monkeypatch):
    monkeypatch.setattr(fronius, "ABSTAND", .3)
    await an.ruf("verbindungen/fronius", {"adresse": f.adresse})
    await bis(lambda: an.k.verb.laufend["fronius"].a_geraet.gut)
    z = f.zeiten[1:]                                     # die erste ist die Prüfung vor dem Verbinden
    assert len(z) >= 3 and all(b - a > .28 for a, b in zip(z, z[1:]))


async def test_fronius_fehler(an, f, aiohttp_server):
    for d in ("", "a b", "http://x:y", "user:pw@host"):
        await an.ruf("verbindungen/fronius", {"adresse": d}, status=400)
    f.aus = True
    assert "Solar API" in (await an.ruf("verbindungen/fronius", {"adresse": f.adresse}, status=400))["fehler"]
    f.aus, f.fehler = False, True
    assert "Device is busy" in (await an.ruf("verbindungen/fronius", {"adresse": f.adresse}, status=400))["fehler"]
    from aiohttp import web
    a = web.Application()

    async def anders(_):
        return web.json_response({"hallo": 1})
    a.router.add_get("/{x:.*}", anders)
    s = await aiohttp_server(a)
    assert "etwas anderes" in (await an.ruf("verbindungen/fronius", {"adresse": f"127.0.0.1:{s.port}"}, status=400))["fehler"]
    assert not an.k.sp.alle("SELECT * FROM verbindung")


async def test_fronius_ohne_zaehler(an, f):
    f.ohne_zaehler = True
    assert not (await an.ruf("verbindungen/fronius", {"adresse": f.adresse}))["zaehler"]
    p = {x["id"]: x["inhalt"] for x in (await an.ruf("module/energie"))["plaetze"]}
    assert p["zaehler"] is None and p["solar"]


async def test_suche(an, f, monkeypatch):
    monkeypatch.setattr(fronius, "_netze", lambda h: [])
    assert (await an.ruf("fronius/suche", {}))["gefunden"] == []
    assert await fronius.suche(an.k.http, [f"http://{f.adresse}"], []) == [{"adresse": f.adresse}]


def test_suche_nur_im_heimnetz():
    n = [str(x) for x in fronius._netze(["8.8.8.8", "192.168.7.20", "127.0.0.1", "quatsch", "169.254.1.1"])]
    assert "192.168.7.0/24" in n and not any(x.startswith(("8.", "127.", "169.")) for x in n)


# ---- Zählen
def stelle(m, netz, solar):
    m.fr.fluss, m.fr.fluss_zeit = {"netz": netz, "solar": solar, "akku": None, "ladung": None, "ertrag": m.f.ertrag}, time.time()


async def test_zaehlt_in_viertelstunden(m, monkeypatch):
    m.e.letzter = 0
    stelle(m, -1000.0, 3000.0)
    for i in range(0, 361):
        m.e.schritt(T + i * 10)
    m.e.sichere(T)
    l = m.k.sp.alle("SELECT * FROM energie WHERE zeit>=? ORDER BY zeit", T)
    assert [x["zeit"] - T for x in l] == [0, 900, 1800, 2700] and all(x["sek"] == 900 for x in l)
    assert sum(x["last"] for x in l) == pytest.approx(2) and sum(x["ein"] for x in l) == pytest.approx(1) and sum(x["erz"] for x in l) == pytest.approx(3)
    d = m.e.tag("2027-01-15", T + 3600)
    assert d["summe"]["last"] == pytest.approx(2, abs=.01) and d["deckung"] == 1 and len(d["viertel"]) == 4 and d["viertel"][0]["erz"] == pytest.approx(3)
    assert Energie(m.k).letzter == m.e.letzter                       # überlebt einen Neustart


async def test_nacht_und_reserve(m, monkeypatch):
    m.k.sp.setze("ort", {"id": "x", "name": "Würzburg", "lat": 49.8, "lon": 9.9, "kreis": "", "plz": ""})
    m.fr.fluss_zeit = 0                                              # der Wechselrichter schläft
    nacht, tag = T + 8 * 3600, T
    assert m.e.lies(nacht)["solar"] == 0 and m.e.lies(tag)["solar"] is None
    assert m.e.lies(nacht)["netz"] is None
    monkeypatch.setattr(m.k.module, "belegt", lambda _: {"zaehler": {"dienst": "fronius", "geraet": None}, "solar": {"dienst": "fronius", "geraet": None}, "reserve": {"dienst": None, "geraet": 1}})
    monkeypatch.setattr(m.e, "_werte", lambda x: {"leistung": 431.0, "leistung_ein": 0.0} if x["geraet"] else {})
    m.e.letzter = nacht
    m.e.schritt(nacht + 10)
    assert m.e.jetzt["reserve"] and m.e.jetzt["teil"]["last"] == 431


async def test_luecke_aus_dem_zaehler(m):
    m.e.letzter = 0
    stelle(m, 400.0, 0.0)
    m.fr.zaehler, m.fr.zaehler_zeit = {"name": "", "bezug": 1000_000.0, "einspeisung": 5000_000.0}, T
    m.e.schritt(T)
    # Zwei Stunden aus. Zuerst kommt nur die Leistung, der Zählerstand folgt eine Minute später.
    m.e.schritt(T + 7200)
    assert m.e.letzter == T
    m.f.ertrag += 3000
    stelle(m, 400.0, 0.0)
    m.fr.zaehler, m.fr.zaehler_zeit = {"name": "", "bezug": 1001_000.0, "einspeisung": 5001_500.0}, T + 7200
    m.e.schritt(T + 7220)
    m.e.sichere(T)
    s = m.e.summe(T, T + 7220)
    assert s["bezug"] == pytest.approx(1, rel=.01) and s["ein"] == pytest.approx(1.5, rel=.01) and s["last"] == pytest.approx(2.5, rel=.01) and s["sek"] == 0
    d = m.e.tag("2027-01-15", T + 7220)
    assert d["nachgeholt"] and d["viertel"]


async def test_luecke_ohne_zaehler_bleibt_sichtbar(m):
    m.e.letzter, m.e.zaehler = 0, None
    m.fr.zaehler = None
    stelle(m, 400.0, 0.0)
    for t in (*range(T, T + 3601, 10), *range(T + 7200, T + 10801, 10)):
        m.e.schritt(t)
    m.e.sichere(T)
    d = m.e.tag("2027-01-15", T + 10800)
    assert d["deckung"] == pytest.approx(2 / 3, abs=.02) and not d["nachgeholt"] and d["summe"]["last"] == pytest.approx(.8, abs=.01)


async def test_netzstrom_im_speicher_ist_keine_sonne(m, monkeypatch):
    monkeypatch.setattr(m.k.module, "belegt", lambda _: {"zaehler": {"dienst": "fronius", "geraet": None}, "speicher": {"dienst": None, "geraet": 1}})
    w = {}
    monkeypatch.setattr(m.e, "_werte", lambda x: w if x and x["geraet"] else {})
    m.e.letzter = m.e.sonne = m.e.netzstrom = 0
    stelle(m, 2000.0, 0.0)
    w.update(aus_haus=1000.0, ins_haus=0.0, ladung=50.0)
    for t in range(T, T + 3601, 10):
        m.e.schritt(t)
    stelle(m, 0.0, 0.0)
    w.update(aus_haus=0.0, ins_haus=1000.0)
    for t in range(T + 3610, T + 7201, 10):
        m.e.schritt(t)
    m.e.sichere(T)
    s = m.e.summe(T, T + 7200)
    assert s["akku_n"] == pytest.approx(1, abs=.02) and s["akku_s"] == pytest.approx(0, abs=.01) and s["last"] == pytest.approx(2, abs=.02)
    monkeypatch.setattr(m.e, "fragen", list)
    w.clear()                                                        # Home Assistant weg: weiterzählen, aber markieren
    stelle(m, 500.0, 0.0)
    m.e.schritt(T + 7210)
    assert m.e.lage()["fehlt"] == ["Speicher"]
    m.e.sichere(T)
    assert m.k.sp.eine("SELECT art FROM energie WHERE zeit=?", T + 7200)["art"] & OHNE_SPEICHER


async def test_vergleich_bis_zur_gleichen_uhrzeit(m):
    g = m.e._tag("2027-01-14")[1]
    for i in range(96):
        m.k.sp.tu(f"INSERT INTO energie(zeit,{','.join(FELDER)},sek,art) VALUES(?{',.1' * len(FELDER)},900,0)", int(g + i * 900))
    d = m.e.tag("2027-01-15", g + 86400 + 12 * 3600)
    assert d["gestern"]["last"] == pytest.approx(4.8) and d["erster"] == "2027-01-14"
    assert m.e.tag("2027-01-14", g + 90000)["gestern"] is None and NACHGEHOLT == 1


async def test_tag_grenzen(m):
    for q in ("quatsch", "2027-13-01", "0001-01-01"):
        await m.ruf("energie/tag?tag=" + q, status=400)
    d = await m.ruf("energie/tag?tag=2027-03-28")                    # Umstellung auf Sommerzeit: 23 Stunden
    assert d["bis"] - d["von"] == 23 * 3600


# ---- Geräte aus Home Assistant
def ent(*l):
    return [{"e": n, "id": "sensor." + arten.platt(n).replace(" ", "_").replace("-", "_"), "name": n, "bereich": "sensor", "klasse": k, "zustand": z, "einheit": e, "rubrik": None} for n, k, z, e in l]


@pytest.mark.parametrize("namen", [("Batterieladezustand (SoC)", "Haus-Ausgangsleistung", "Netz-Eingangsleistung", "Solarleistung", "PV1 Solarleistung", "Batterieladeleistung", "Batterieentladeleistung", "Maximale Leistung"),
                                   ("Battery (SoC)", "Output Home Power", "Grid Input Power", "Solar Input Power", "PV1 Solar Power", "Battery Charge Power", "Battery Discharge Power", "Maximum Inverter Power")])
def test_zendure(namen):
    l = ent((namen[0], "battery", "80", "%"), *((x, "power", "100", "W") for x in namen[1:]))
    assert arten.erkenne("Hyper 2000", l) == "speicher"
    assert arten.ordne("speicher", l) == {"ladung": namen[0], "ins_haus": namen[1], "aus_haus": namen[2], "module": namen[3]}


def test_speicher_mit_einem_wert():
    l = ent(("Hausbatterie Ladung", "battery", "80", "%"), ("Hausbatterie Leistung", "power", "-300", "W"))
    assert arten.ordne("speicher", l) == {"ladung": l[0]["e"], "leistung": l[1]["e"]}


def test_tibber_pulse():
    l = ent(("Leistung", "power", "0", "W"), ("Einspeiseleistung", "power", "1700", "W"), ("Durchschnittliche Leistung", "power", "300", "W"), ("Maximale Leistung", "power", "5000", "W"), ("Kumulierter Verbrauch", "energy", "3", "kWh"),
            ("Zählerstand Verbrauch", "energy", "12000", "kWh"), ("Zählerstand Einspeisung", "energy", "31000", "kWh"), ("Kumulierte Einspeisung", "energy", "2", "kWh"))
    assert arten.erkenne("Tibber Pulse", l) == "zaehler"
    assert arten.ordne("zaehler", l) == {"leistung": "Leistung", "leistung_ein": "Einspeiseleistung", "bezug": "Zählerstand Verbrauch", "einspeisung": "Zählerstand Einspeisung"}


async def test_zaehler_aus_ha_mit_frage(mit_ha):  # noqa: F811
    r = await mit_ha.ruf("module/energie/plaetze/zaehler", {"fremd": "sm"}, "PUT")
    e = mit_ha.k.energie
    await bis(lambda: e.lies(time.time())["netz"] == 419)
    e.schritt()
    l = (await mit_ha.ruf("module/energie"))["lage"]
    assert l["fragen"][0]["watt"] == 419 and l["jetzt"]["last"] == 419 and l["satz"] == "Das Haus braucht gerade 420 Watt."
    await mit_ha.ruf(f"geraete/{r['geraet']}", {"richtung": -1}, "PUT")
    assert e.lies(time.time())["netz"] == -419 and not (await mit_ha.ruf("module/energie"))["lage"]["fragen"]


async def test_frueher_gewaehltes_geraet_wird_ergaenzt(mit_ha):  # noqa: F811
    i = (await mit_ha.ruf("ha/geraete", {"dazu": ["sm"]}, "PUT"))["ids"]["sm"]
    mit_ha.k.sp.tu("UPDATE geraet SET art='sonst', zuordnung='{}' WHERE id=?", i)
    v = (await mit_ha.ruf("module/energie/plaetze/reserve"))["vorschlaege"]
    assert v[0]["id"] == i
    await mit_ha.ruf("module/energie/plaetze/reserve", {"geraet": i}, "PUT")
    g = mit_ha.k.verb.geraet(i)
    assert g["art"] == "zaehler" and g["zuordnung"]["leistung"] == "r-sensor.sm_w"


# ---- Fehler-Check, Rechte
async def test_fehler_check(m):
    m.e.schritt()
    for p in ("leer", "haus", "zaehler", "nacht", "luecke"):
        b = json.dumps((await m.ruf("pruefung", {"punkt": "energie." + p}))["bericht"], ensure_ascii=False)
        assert "abgebrochen (" not in b and "127.0.0.1" not in b and "Symo Dach" not in b, b
    assert (await m.ruf("pruefung", {"punkt": "energie.nacht"}))["ergebnis"]["ergebnis"] == "einstellung"
    m.fr.fluss["solar"], m.fr.fluss["netz"] = 100.0, -2000.0
    r = (await m.ruf("pruefung", {"punkt": "energie.haus"}))["ergebnis"]
    assert "Vorzeichen" in r["text"]


async def test_nur_admin_sucht(m):
    i = (await m.ruf("benutzer", {"name": "Flur", "rolle": "tablet"}))["id"]
    code = (await m.ruf(f"benutzer/{i}/code", {}))["code"]
    m.session.cookie_jar.clear()
    await m.ruf("koppeln", {"code": code})
    await m.ruf("module/energie")
    await m.ruf("energie/tag")
    await m.ruf("fronius/suche", {}, status=403)
    with pytest.raises(Stoerung):
        fronius.adresse("")
