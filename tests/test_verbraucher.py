import asyncio
import datetime as dt
import time

import pytest

from swserver.module.energie import FELDER, UEBERNOMMEN, VIERTEL
from swserver.module.uebernahme import Uebernahme, rechne
from swserver.module.verbraucher import bild
from swserver.verbindungen import arten

from . import ha as fakeha
from .test_energie import ent
from .test_preise import um, zaehlt
from .test_verbindungen import bis, h  # noqa: F401

T = 1_800_014_400


@pytest.fixture
async def v(an, h):  # noqa: F811
    """Waschmaschine mit Leistung und Zähler, Wallbox nur mit Zähler."""
    x = h
    x.geraete += [{"id": "wm", "name": "Waschmaschine", "name_by_user": None, "manufacturer": "AVM", "model": "DECT 200", "area_id": "keller", "disabled_by": None, "entry_type": None, "primary_config_entry": "c2"},
                  {"id": "wb", "name": "go-e Charger", "name_by_user": None, "manufacturer": "go-e", "model": "HOME+", "area_id": None, "disabled_by": None, "entry_type": None, "primary_config_entry": "c2"}]
    x.ent += [fakeha.e("sensor.wm_w", "Waschmaschine Leistung", "wm", klasse="power", wert="1200", einheit="W"), fakeha.e("sensor.wm_max", "Waschmaschine Maximale Leistung", "wm", klasse="power", wert="2300", einheit="W"),
              fakeha.e("sensor.wm_tag", "Waschmaschine Energie heute", "wm", klasse="energy", wert="1", einheit="kWh"), fakeha.e("sensor.wm_kwh", "Waschmaschine Energie gesamt", "wm", klasse="energy", wert="800", einheit="kWh"),
              fakeha.e("sensor.wb_kwh", "go-e Charger Geladen gesamt", "wb", klasse="energy", wert="5000000", einheit="Wh")]
    await an.ruf("verbindungen/ha", {"adresse": h.adresse, "schluessel": fakeha.SCHLUESSEL})
    await bis(lambda: an.k.verb.ha.gut)
    an.h, an.v = h, an.k.verbraucher
    return an


async def dazu(v, fremd, *ids):
    i = (await v.ruf("energie/verbraucher", {"fremd": fremd}))["id"]
    await bis(lambda: all(x in v.k.verb.ha.live for x in ids))
    return i


def kwh(v, i) -> float:
    v.v.sichere()
    return v.k.sp.eine("SELECT COALESCE(SUM(kwh),0) s FROM verbrauch WHERE wer=?", i)["s"]


async def test_vorschlaege(v):
    r = await v.ruf("energie/verbraucher")
    assert [x["name"] for x in r["vorschlaege"][:2]] == ["Waschmaschine", "go-e Charger"] and r["vorschlaege"][0]["kurz"] == "1.200 W"
    assert not {"sm", "wr", "ws"} & {x["fremd"] for x in r["vorschlaege"]}
    i = await dazu(v, "wm", "sensor.wm_w")
    r = await v.ruf("energie/verbraucher")
    assert r["verbraucher"][0] | {"wahl": 0} == {"id": i, "name": "Waschmaschine", "bild": "tropfen", "stand": "ok", "watt": 1200, "kwh": 800, "zuordnung": {"leistung": "r-sensor.wm_w", "energie": "r-sensor.wm_kwh"}, "wahl": 0}
    assert "wm" not in {x["fremd"] for x in r["vorschlaege"]}
    assert "misst keinen Strom" in (await v.ruf("energie/verbraucher", {"fremd": "ws"}, status=400))["fehler"]


async def test_zaehlt_leistung(v):
    i = await dazu(v, "wm", "sensor.wm_w")
    for n in range(361):
        v.v.schritt(T + n * 10)
    assert kwh(v, i) == pytest.approx(1.2) and v.k.sp.eine("SELECT COUNT(*) n FROM verbrauch")["n"] == 4
    # Eine Pause füllt der Zählerstand, zehn Minuten ohne ihn bleiben leer
    await v.h.setze("sensor.wm_kwh", "802")
    await bis(lambda: v.k.verb.ha.live["sensor.wm_kwh"]["s"] == "802")
    v.v.schritt(T + 3600 + 7200)
    assert kwh(v, i) == pytest.approx(3.2)
    assert v.k.sp.eine("SELECT COUNT(*) n FROM verbrauch")["n"] == 12


async def test_nur_zaehlerstand(v):
    i = await dazu(v, "wb", "sensor.wb_kwh")
    v.v.schritt(T)
    for n in range(1, 60):
        v.v.schritt(T + n * 10)
    await v.h.setze("sensor.wb_kwh", "5001000")
    await bis(lambda: v.k.verb.ha.live["sensor.wb_kwh"]["s"] == "5001000")
    v.v.schritt(T + 600)
    assert kwh(v, i) == pytest.approx(1)                                      # eine ganze kWh auf einmal ist kein Ausreißer
    for wert in ("0", "9999999999"):                                          # Zähler auf null, danach Unsinn
        await v.h.setze("sensor.wb_kwh", wert)
        await bis(lambda: v.k.verb.ha.live["sensor.wb_kwh"]["s"] == wert)
        v.v.schritt(v.v.letzte[str(i)]["zeit"] + 10)
    assert kwh(v, i) == pytest.approx(1)


async def test_check(v):
    assert (await v.ruf("pruefung", {"punkt": "energie.wer"}))["ergebnis"]["ergebnis"] == "einstellung"
    i = await dazu(v, "wm", "sensor.wm_w")
    v.v.schritt()
    b = await v.ruf("pruefung", {"punkt": "energie.wer"})
    assert "Waschmaschine" not in str(b["bericht"]) and "1200 W" in str(b["bericht"])                      # Namen bleiben zu Hause
    v.k.sp.tu("INSERT INTO verbrauch(zeit, wer, kwh) VALUES(?,?,9)", int(time.time() // 900 * 900), i)
    assert "mehr als das ganze Haus" in (await v.ruf("pruefung", {"punkt": "energie.wer"}))["ergebnis"]["text"]


async def test_neustart_merkt_sich_den_stand(v):
    i = await dazu(v, "wm", "sensor.wm_w")
    v.v.schritt(T)
    v.v.schritt(T + 10)
    v.v.sichere()
    from swserver.module.verbraucher import Verbraucher
    n = Verbraucher(v.k)
    assert n.letzte[str(i)] == {"zeit": T + 10, "kwh": 800.0, "seit": T}


async def test_aendern_und_entfernen(v):
    i = await dazu(v, "wm", "sensor.wm_w")
    v.v.schritt(T)
    v.v.schritt(T + 60)
    v.v.sichere()
    await v.ruf(f"energie/verbraucher/{i}", {"name": "  Waschkeller ", "energie": ""}, "PUT")
    x = v.v.liste()[0]
    assert x["name"] == "Waschkeller" and "energie" not in x["zuordnung"]
    for d in ({"leistung": ""}, {"leistung": "r-sensor.sm_w"}, {"name": " "}):
        await v.ruf(f"energie/verbraucher/{i}", d, "PUT", status=400)
    # Gerät abgewählt: Was gezählt ist, bleibt. Wieder dazu: Es zählt unter demselben Eintrag weiter.
    g = v.v.liste()[0]["geraet"]
    assert "Energie, Verbraucher" in v.k.verb.zeige(v.k.verb.geraet(g))["genutzt"]
    v.k.verb.lass(g, "Test")
    assert v.v.zeige()[0]["stand"] == "weg" and kwh(v, i) > 0
    v.v.schritt(T + 70)
    assert await dazu(v, "wm", "sensor.wm_w") == i
    await v.ruf(f"energie/verbraucher/{i}", art="DELETE")
    assert not v.v.liste() and not v.k.sp.eine("SELECT 1 FROM verbrauch")


async def test_wohin_mit_sonne_und_kosten(v):
    i, k, d = await dazu(v, "wm", "sensor.wm_w"), v.k, dt.date(2026, 11, 10)
    zaehlt(k, d, 0, 1, last=.5, netz=.5, bezug=.5)
    zaehlt(k, d, 12, 13, erz=.5, direkt=.4, last=.5, netz=.1, bezug=.1)
    a = int(k.energie._grenze(d))
    for t in (a, a + 12 * 3600):
        k.sp.tu("INSERT INTO verbrauch(zeit, wer, kwh) VALUES(?,?,.25)", t, i)
        k.sp.tu("INSERT INTO preis(zeit, ct) VALUES(?,40)", t)
    w = k.energie.zeitraum("monat", "2026-11-10", um(k, 2026, 12, 1))["wohin"]
    assert w["liste"] == [{"id": i, "name": "Waschmaschine", "bild": "tropfen", "kwh": .5, "sonne": 40, "kosten": .12}]      # nachts 10 ct, mittags nur ein Fünftel davon
    assert w["rest"] == 3.5 and k.energie.tag("2026-11-10")["wohin"]["rest"] == 3.5
    k.sp.tu("DELETE FROM preis")
    k.energie.vergiss()
    assert k.energie.tag("2026-11-10")["wohin"]["liste"][0]["kosten"] is None


def test_sensoren_waehlen():
    l = ent(("Leistung L1", "power", "1", "W"), ("Leistung gesamt", "power", "3", "W"), ("Maximaler Ladestrom Leistung", "power", "11000", "W"), ("Letzte Ladung", "energy", "4", "kWh"), ("Geladene Energie gesamt", "energy", "900", "kWh"))
    assert arten.verbraucher(l) == {"leistung": "Leistung gesamt", "energie": "Geladene Energie gesamt"}
    assert arten.verbraucher(ent(("Temperatur", "temperature", "1", "°C"), ("Energie heute", "energy", "1", "kWh"))) == {}
    assert [bild(x) for x in ("Waschmaschine", "go-e Charger", "Kühlschrank", "Steckdose 4", "Wäschetrockner")] == ["tropfen", "auto", "schnee", "stecker", "wind"]


# ---- Alte Werte: rechnen
def test_rechne():
    r, u = rechne({"bezug": {T: 1, T + 3600: 0, T + 7200: 0}, "einspeisung": {T + 3600: 2}, "solar": {T + 3600: 5}, "ein": {T + 3600: 1}, "aus": {T + 7200: .8}}, T + 9000)
    assert u == 0 and len(r) == 10                                            # die letzte Stunde nur bis zum eigenen Beginn
    s = lambda a, b, f: round(sum(z[f] for t, z in r if a <= t < b), 6)  # noqa: E731
    assert s(T, T + 3600, "last") == 1 and s(T, T + 3600, "netz") == 1
    assert s(T + 3600, T + 7200, "last") == 2 and s(T + 3600, T + 7200, "direkt") == 2 and s(T + 3600, T + 7200, "lade_s") == 1
    assert s(T + 7200, T + 9000, "akku_s") == .4 and s(T + 7200, T + 9000, "akku_n") == 0
    for _, z in r:
        assert z["direkt"] + z["akku_s"] + z["akku_n"] + z["netz"] == pytest.approx(z["last"]) and min(z.values()) >= 0


def test_rechne_zufall():
    import random
    z, s = random.Random(7), {n: {} for n in ("bezug", "einspeisung", "solar", "aus", "ein")}
    for i in range(3000):
        for n in s:
            s[n][T + i * 3600] = z.uniform(0, 3)
    r, u = rechne(s, T + 9e9)
    assert u > 0 and len(r) == 12000
    for _, x in r:
        assert min(x.values()) >= -1e-9 and x["direkt"] + x["akku_s"] + x["akku_n"] + x["netz"] == pytest.approx(x["last"])


def test_stunden():
    f = Uebernahme.stunden
    assert f([(T, 1), (T + 3 * 3600, 6)]) == ({T: 1, T + 3600: 2, T + 7200: 2, T + 10800: 2}, 0)      # drei Stunden ohne Wert
    assert f([(T, 1), (T + 12 * 3600, 6)], 3) == ({T: 1, T + 12 * 3600: 6}, 0)
    assert f([(T, 1), (T + 3600, -5), (T + 7200, 12345), (T + 10800, 2)]) == ({T: 1, T + 10800: 2}, 2)


# ---- Alte Werte: der ganze Weg
@pytest.fixture
async def alt(v):
    """Zehn Tage Statistik: 1 kWh je Stunde vom Netz, mittags 4 kWh Sonne, davon 3 ins Netz."""
    k = v.k
    ende = int(time.time() // 3600 * 3600)
    st = [ende - i * 3600 for i in range(240, 0, -1)]
    mittag = st[12::24]                                                       # nie in der Nähe des Endes
    v.h.statistik = {"sensor.sm_bezug": {"klasse": "energy", "einheit": "kWh", "change": {t: 0 if t in mittag else 1 for t in st}}, "sensor.sm_einsp": {"klasse": "energy", "einheit": "kWh", "change": {t: 3 if t in mittag else 0 for t in st}},
                     "sensor.pv": {"klasse": "energy", "einheit": "kWh", "change": {t: 4 for t in mittag}}, "sensor.wm_kwh": {"klasse": "energy", "einheit": "kWh", "change": {t: .4 for t in st}},
                     "sensor.preis": {"klasse": None, "einheit": "EUR/kWh", "mean": {t: .25 for t in st}}, "sensor.temp": {"klasse": "temperature", "einheit": "°C", "mean": {}}}
    v.h.prefs = {"energy_sources": [{"type": "grid", "flow_from": [{"stat_energy_from": "sensor.sm_bezug", "entity_energy_price": "sensor.preis"}], "flow_to": [{"stat_energy_to": "sensor.sm_einsp"}]}, {"type": "solar", "stat_energy_from": "sensor.pv"}, {"type": "battery", "stat_energy_from": "weg", "stat_energy_to": None}],
                 "device_consumption": [{"stat_consumption": "sensor.wb_kwh"}]}
    v.st, v.mittag = st, mittag
    k.energie._platz = lambda p: None
    return v


async def lauf(v, art):
    await bis(lambda: v.k.uebernahme.lauf["art"] in (art, "fehler"))
    assert v.k.uebernahme.lauf["art"] == art, v.k.uebernahme.lauf
    return v.k.uebernahme.lauf


async def test_uebernehmen(alt):
    v, k = alt, alt.k
    i = await dazu(v, "wm", "sensor.wm_w")
    q = await v.ruf("energie/alt/quellen")
    assert q["dashboard"] and q["wahl"] == {"bezug": ["sensor.sm_bezug"], "einspeisung": ["sensor.sm_einsp"], "solar": ["sensor.pv"], "aus": [], "ein": []} and q["preis"] == "sensor.preis" and q["verbraucher"] == [{"id": i, "name": "Waschmaschine", "da": True}]
    # Der Server zählt selbst seit zwei Stunden und einer Viertelstunde
    eigen = v.st[-1] - 3600 + 2700
    k.sp.tu(f"INSERT INTO energie(zeit,{','.join(FELDER)},sek,art) VALUES({','.join('?' * 13)})", eigen, *[.7] * 10, 900, 0)
    await v.ruf("energie/alt/uebernehmen", {}, status=400)
    await v.ruf("energie/alt/pruefen", {"wahl": q["wahl"], "preis": q["preis"]})
    l = await lauf(v, "gerechnet")
    assert l["von"] == v.st[0] and l["bis"] == eigen and l["preise"] and not l["hinweise"] and l["verbraucher"] == [{"name": "Waschmaschine", "kwh": 96.0}]
    assert sum(x["ein"] for x in l["jahre"]) == 3 * len(v.mittag)
    assert k.sp.eine("SELECT COUNT(*) n FROM energie")["n"] == 1              # bis hier ist nichts geschrieben
    await v.ruf("energie/alt/uebernehmen", {})
    await lauf(v, "fertig")
    s = k.sp.eine(f"SELECT SUM(last) l, SUM(erz) e, SUM(direkt) d, COUNT(*) n, SUM(art&{UEBERNOMMEN}) a FROM energie")
    n = len(v.mittag)
    assert s["n"] == (eigen - v.st[0]) // 900 + 1 and s["e"] == pytest.approx(4 * n + .7) and s["d"] == pytest.approx(n + .7) and s["a"] == 4 * (s["n"] - 1)
    assert k.sp.eine("SELECT last FROM energie WHERE zeit=?", eigen)["last"] == .7           # die eigene Messung bleibt
    tag = dt.datetime.fromtimestamp(v.st[60], k.e.zone).date().isoformat()
    t = await v.ruf("energie/tag?tag=" + tag)
    assert t["uebernommen"] and t["deckung"] == 1 and t["summe"]["last"] == pytest.approx(24, abs=1.1) and t["geld"]["kosten"] == pytest.approx(5.75, abs=.3) and t["wohin"]["liste"][0]["kwh"] == pytest.approx(9.6, abs=.5)
    # Noch einmal ergibt dasselbe, Entfernen räumt alles weg
    await v.ruf("energie/alt/pruefen", {"wahl": q["wahl"], "preis": q["preis"]})
    await lauf(v, "gerechnet")
    await v.ruf("energie/alt/uebernehmen", {})
    await lauf(v, "fertig")
    assert k.sp.eine("SELECT COUNT(*) n FROM energie")["n"] == s["n"]
    await v.ruf("energie/alt", art="DELETE")
    assert k.sp.eine("SELECT COUNT(*) n FROM energie")["n"] == 1 and not k.sp.eine("SELECT 1 FROM verbrauch WHERE art=1") and not k.sp.eine("SELECT 1 FROM preis")


async def test_tibber_preis_bleibt(alt):
    alt.k.sp.tu("INSERT INTO preis(zeit, ct) VALUES(?,33)", alt.st[5])
    await alt.ruf("energie/alt/pruefen", {"wahl": {"bezug": ["sensor.sm_bezug"]}, "preis": "sensor.preis"})
    await lauf(alt, "gerechnet")
    await alt.ruf("energie/alt/uebernehmen", {})
    await lauf(alt, "fertig")
    assert alt.k.energie.preise.ct(alt.st[5]) == 33 and alt.k.energie.preise.ct(alt.st[6]) == 25


async def test_uebernehmen_warnt(alt):
    u = alt.k.uebernahme
    for d in ({}, {"wahl": {}}, {"wahl": {"bezug": []}}, {"wahl": {"bezug": "x"}}, {"wahl": {"bezug": ["sensor.pv"], "solar": ["sensor.pv"]}}):
        await alt.ruf("energie/alt/pruefen", d, status=400)
    await alt.ruf("energie/alt/pruefen", {"wahl": {"bezug": ["sensor.gibtsnicht"]}})
    await bis(lambda: u.lauf["art"] == "fehler")
    assert "keine Statistik" in u.lauf["text"]
    await alt.ruf("energie/alt/pruefen", {"wahl": {"bezug": ["sensor.sm_einsp"], "einspeisung": ["sensor.sm_bezug"]}})      # vertauscht
    l = await lauf(alt, "gerechnet")
    assert "vertauscht" in l["hinweise"][0] and "Preis-Statistik" in l["hinweise"][1]


async def test_ohne_energie_dashboard(alt):
    alt.h.prefs = None
    q = await alt.ruf("energie/alt/quellen")
    assert not q["dashboard"] and q["wahl"]["bezug"] == ["sensor.sm_bezug"] and q["wahl"]["einspeisung"] == ["sensor.sm_einsp"] and q["preis"] == "sensor.preis"
    assert (await alt.ruf("energie/verbraucher"))["vorschlaege"]


async def test_nur_lesen(alt):
    await alt.ruf("energie/alt/quellen")
    erlaubt = {"energy/get_prefs", "recorder/list_statistic_ids", "recorder/statistics_during_period"}
    from swserver.verbindungen.ha import ERLAUBT
    assert erlaubt <= ERLAUBT and not [x for x in ERLAUBT if any(w in x for w in ("save", "import", "clear", "update_", "adjust", "call_service"))]


# ---- Jahre als Summe
async def test_jahre(an):
    k = an.k
    zaehlt(k, dt.date(2026, 10, 1), last=.1, netz=.1, bezug=.1)
    r = await an.ruf("energie/jahre", {"jahr": 2021, "erz": 6000, "bezug": 3000, "ein": 4000}, "PUT")
    assert r["jahre"] == [{"jahr": 2021, "erz": 6000, "bezug": 3000, "ein": 4000}]
    await an.ruf("energie/jahre", {"jahr": 2026, "erz": 100, "bezug": 50, "ein": 20}, "PUT")
    for d in ({"jahr": 2027, "erz": 1}, {"jahr": "2021"}, {"jahr": 2021, "erz": 1, "ein": 2}, {"jahr": 2021, "erz": -1}, {"jahr": 2021, "bezug": 1e9}, {"jahr": True, "erz": 1}):
        await an.ruf("energie/jahre", d, "PUT", status=400)
    await an.ruf("energie/tarif", {"fest": 30, "verg": 8, "grund": 10}, "PUT")
    jetzt = um(k, 2026, 11, 1)
    j = k.energie.zeitraum("jahr", "2021-05-05", jetzt)
    assert j["summe"]["last"] == 5000 and j["summe"]["direkt"] == 2000 and j["eingetragen"] == [2021] and not j["zurueck"] and j["geld"]["kosten"] == 900 and j["geld"]["vorteil"] == 920 and j["seit"] == 0
    j = k.energie.zeitraum("jahr", None, jetzt)
    assert j["summe"]["last"] == pytest.approx(130 + 9.6) and j["zurueck"]
    a = k.energie.zeitraum("alle", None, jetzt)
    assert [b["ab"][:4] for b in a["balken"]] == ["2021", "2022", "2023", "2024", "2025", "2026"] and [b["da"] for b in a["balken"]] == [True, False, False, False, False, True]
    assert a["summe"]["erz"] == 6100 and a["aktuell"] and not a["zurueck"] and a["vorher"] is None
    await an.ruf("energie/jahre", {"jahr": 2021}, "PUT")
    assert [x["jahr"] for x in k.uebernahme.jahre().values()] == [2026]


async def test_alle_ohne_werte(an):
    a = await an.ruf("energie/zeitraum/alle")
    assert len(a["balken"]) == 1 and not a["balken"][0]["da"]


async def test_heute_karte(an):
    k = an.k
    d = dt.datetime.now(k.e.zone).date()
    k.energie._platz = lambda p: {"geraet": None, "dienst": None} if p == "zaehler" else None
    zaehlt(k, d, 0, .5, last=.5, direkt=.25, erz=.25, netz=.25, bezug=.25)
    h_ = k.energie.lage()["heute"]
    assert h_ == {"erz": .5, "last": 1, "bezug": .5, "ein": 0, "selbst": 50, "kosten": None}


async def test_rechte(v):
    await v.ruf("benutzer", {"name": "Eva", "rolle": "familie", "passwort": "noch ein Passwort"})
    await v.ruf("anmelden", {"name": "Eva", "passwort": "noch ein Passwort"})
    for p, d, a in (("energie/verbraucher", None, "GET"), ("energie/verbraucher", {"fremd": "wm"}, "POST"), ("energie/verbraucher/1", None, "DELETE"), ("energie/alt/quellen", None, "GET"), ("energie/alt/pruefen", {}, "POST"), ("energie/alt", None, "DELETE"), ("energie/jahre", {}, "PUT")):
        await v.ruf(p, d, a, status=403)
    await asyncio.sleep(0)
    assert VIERTEL == 900
