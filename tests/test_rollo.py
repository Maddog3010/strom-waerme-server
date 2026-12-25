import asyncio
import datetime as dt
import json
from types import SimpleNamespace

import pytest

from swserver.module import rollo as ro

from .ha import SCHLUESSEL, e
from .test_markise import ORT
from .test_verbindungen import bis, h  # noqa: F401


class Zeit:
    def __init__(self, c, h):  # noqa: F811
        self.c, self.k, self.h, self.r = c, c.k, h, c.k.rollos
        self.t = dt.datetime(2027, 7, 14, 13, 24, tzinfo=self.k.e.zone).timestamp()
        self.u = {"wind": {"wert": 10, "von": "Station Garten", "eigen": True, "frisch": True}, "nass": False, "melder": True, "radar": None, "stunden": [], "warnungen": [], "temp": 22, "vorhersage": True, "wolken": 0}

    async def lauf(self, sek=10):
        for _ in range(max(1, sek // 5)):
            self.t += 5
            self.r.schritt(self.t)
            await asyncio.sleep(.02)

    def id(self, name):
        return next(x["id"] for x in self.r.alle() if x["name"] == name.removeprefix("Rollladen "))

    async def lage(self):
        return (await self.c.ruf("beschattung"))["lage"]

    async def einer(self, name):
        return next(x for x in (await self.lage())["liste"] if x["name"] == name.removeprefix("Rollladen "))

    async def fahre(self, name, ziel, status=200, **x):
        return await self.c.ruf(f"beschattung/{self.id(name)}/fahren", {"ziel": ziel, **x}, status=status)


@pytest.fixture
async def ohne(h, an, monkeypatch):  # noqa: F811
    async def baue():
        h.markise()
        h.rollo("bad", "Rollladen Bad", 100)
        h.rollo("kueche", "Rollladen Küche", 40)
        h.rollo("terrasse", "Rollladen Terrassentür", 100)
        h.rollo("rolltor", "Hoftor")
        h.ent.append(e("binary_sensor.tuer", "Terrassentür offen", "wr", "binary_sensor", "door", "off"))
        await an.ruf("verbindungen/ha", {"adresse": h.adresse, "schluessel": SCHLUESSEL})
        await bis(lambda: an.k.verb.ha.geladen)
        monkeypatch.setattr(type(an.k.verb), "ort", property(lambda s: ORT))
        monkeypatch.setattr(ro, "PROBE_DAUER", .01)
        monkeypatch.setattr(ro, "VERSATZ", .01)
        z = Zeit(an, h)
        monkeypatch.setattr(an.k.markise, "umwelt", lambda t: z.u)
        monkeypatch.setattr(ro, "time", SimpleNamespace(time=lambda: z.t))
        return z
    return baue


async def waehle(z, *namen):
    l = (await z.c.ruf("beschattung/wahl"))["liste"]
    await z.c.ruf("beschattung/wahl", {"liste": [[x["fremd"], x["e"]] for x in l if x["name"] in namen]}, "PUT")
    await bis(lambda: all(z.r.stand(r)["da"] for r in z.r.alle()))


@pytest.fixture
async def z(ohne):
    x = await ohne()
    await waehle(x, "Rollladen Bad", "Rollladen Küche", "Rollladen Terrassentür")
    for r in x.r.alle():
        await x.c.ruf(f"beschattung/{r['id']}/probe", {})
    await x.c.ruf("beschattung/antwort", {"antworten": {str(r["id"]): "richtig" for r in x.r.alle()}})
    await bis(lambda: x.r.stand(x.r.einer(x.id("Rollladen Küche")))["pos"] == 60)
    x.t += 100
    await x.lauf()
    x.h.wege.clear()
    return x


# ---- Auswählen
async def test_zur_wahl_stehen_nur_rolllaeden(ohne):
    z = await ohne()
    l = (await z.c.ruf("beschattung/wahl"))["liste"]
    assert [x["name"] for x in l] == ["Rollladen Bad", "Rollladen Küche", "Rollladen Terrassentür"]      # weder Markise noch Garage noch Hoftor
    tor = next(x for x in z.h.ent if x["entity_id"] == "cover.rolltor")
    await z.c.ruf("beschattung/wahl", {"liste": [["rolltor", tor["id"]]]}, "PUT", status=400)
    assert not z.k.fahrbar("cover.bad")
    await waehle(z, "Rollladen Bad")
    assert z.k.fahrbar("cover.bad") and not z.k.fahrbar("cover.kueche") and not z.k.fahrbar("cover.rolltor") and not z.k.fahrbar("cover.garage")
    await waehle(z, "Rollladen Küche")
    assert not z.k.fahrbar("cover.bad") and [g["name"] for g in z.k.verb.gewaehlt()] == ["Rollladen Küche"]      # abgewählt heißt gesperrt und aufgeräumt


async def test_ein_antrieb_ist_rollladen_oder_markise(z):
    v = (await z.c.ruf("module/markise/plaetze/antrieb"))["vorschlaege"]
    assert [x["name"] for x in v] == ["Markise Terrasse"]
    await z.c.ruf("module/markise/plaetze/antrieb", {"fremd": "bad"}, "PUT", status=400)


async def test_rollladen_tuer_ist_kein_tor():
    f = lambda n, k="shutter": ro.arten.ist_tor({"name": n, "id": "cover.x", "klasse": k})  # noqa: E731
    assert not f("Rollladen Tür Küche") and not f("Rolladen Haustür") and f("Haustür", "") and f("Garagentor") and f("Rollladen Garage") and f("Rollladen Bad", "garage")


async def test_mehrere_antriebe_an_einem_geraet(ohne):
    z = await ohne()
    x = e("cover.bad2", "Rollladen Bad klein", "bad", "cover", "shutter", "open")
    x["_z"]["attributes"] |= {"supported_features": 15, "current_position": 100}
    z.h.ent.append(x)
    z.h.rollos.add("cover.bad2")
    await z.h.geaendert()
    await bis(lambda: len(z.k.verb.ha.je.get("bad", [])) == 2)
    await waehle(z, "Rollladen Bad", "Rollladen Bad klein")
    assert sorted(r["name"] for r in z.r.alle()) == ["Bad", "Bad klein"] and len(z.k.verb.gewaehlt()) == 1


# ---- Fahrprobe
async def test_ohne_probe_faehrt_nichts(ohne):
    z = await ohne()
    await waehle(z, "Rollladen Bad")
    await z.fahre("Rollladen Bad", 100, status=400)
    r = await z.c.ruf("beschattung/alle", {"was": "runter"})
    assert r["zahl"] == 0 and r["ohne"] == [{"name": "Bad", "grund": "Es fehlt die Fahrprobe"}] and not z.h.wege


async def test_probe_faehrt_kurz_und_wieder_zurueck(ohne):
    z = await ohne()
    await waehle(z, "Rollladen Bad")
    r = await z.c.ruf(f"beschattung/{z.id('Rollladen Bad')}/probe", {})
    assert r["soll"] == "runter" and r["angehalten"] and z.h.wege == [("bad", "close", None), ("bad", "stop", None), ("bad", "set_cover_position".removesuffix("_cover"), 100)]


async def test_falsch_herum_wird_gemerkt(ohne):
    z = await ohne()
    await waehle(z, "Rollladen Bad")
    i = z.id("Rollladen Bad")
    await z.c.ruf(f"beschattung/{i}/probe", {})                               # „close“, die Zahl fällt, gesehen: Er fuhr hoch
    await z.c.ruf("beschattung/antwort", {"antworten": {str(i): "falsch"}})
    r = z.r.einer(i)
    assert r["auf"] == "close" and r["um"] is True
    await bis(lambda: z.r.stand(r)["pos"] == 100)                             # 100 % in Home Assistant heißt hier: zu
    z.h.wege.clear()
    await z.fahre("Rollladen Bad", 0)
    assert z.h.wege == [("bad", "close", None)]


async def test_nichts_gesehen_heisst_keine_probe(ohne):
    z = await ohne()
    await waehle(z, "Rollladen Bad")
    i = z.id("Rollladen Bad")
    await z.c.ruf("beschattung/antwort", {"antworten": {str(i): "richtig"}}, status=400)
    await z.c.ruf(f"beschattung/{i}/probe", {})
    await z.c.ruf("beschattung/antwort", {"antworten": {str(i): "nichts"}})
    assert not z.r.einer(i)["auf"]


# ---- Fahren
async def test_stellung_zaehlt_wie_am_fenster(z):
    assert (await z.einer("Rollladen Küche"))["stand"]["pos"] == 60           # in Home Assistant 40 % offen
    await z.fahre("Rollladen Küche", 70)
    assert z.h.wege == [("kueche", "set_cover_position", 30)]
    await z.lauf()
    f = (await z.einer("Rollladen Küche"))["verlauf"][0]
    assert (f["ziel"], f["stand"], f["wer"]) == (70, "ok", "Chef Test")


async def test_alle_runter_laesst_tueren_offen(z):
    r = await z.c.ruf("beschattung/alle", {"was": "runter"})
    assert r["zahl"] == 2 and r["ohne"] == [{"name": "Terrassentür", "grund": "Tür ohne Kontakt"}]
    await bis(lambda: len(z.h.wege) == 2)
    assert {x[:2] for x in z.h.wege} == {("bad", "close"), ("kueche", "close")}


async def kontakt(z):
    k = (await z.c.ruf("beschattung/kontakte"))["liste"][0]
    await z.c.ruf(f"beschattung/{z.id('Rollladen Terrassentür')}", {"kontakt": {"fremd": k["fremd"], "e": k["e"]}}, "PUT")
    await bis(lambda: z.r.offen(z.r.einer(z.id("Rollladen Terrassentür"))) is False)


async def test_offene_tuer(z):
    await kontakt(z)
    assert (await z.c.ruf("beschattung/alle", {"was": "runter"}))["zahl"] == 3
    await bis(lambda: len(z.h.wege) == 3)
    await z.lauf()
    await z.c.ruf("beschattung/alle", {"was": "hoch"})
    await bis(lambda: len(z.h.wege) == 6)
    await z.lauf()
    await z.h.setze("binary_sensor.tuer", "on")
    await bis(lambda: z.r.offen(z.r.einer(z.id("Rollladen Terrassentür"))))
    assert (await z.c.ruf("beschattung/alle", {"was": "runter"}))["ohne"] == [{"name": "Terrassentür", "grund": "Die Tür ist offen"}]
    assert (await z.einer("Rollladen Terrassentür"))["frage"] == {"hoch": "", "halb": "Die Tür ist offen", "zu": "Die Tür ist offen"}
    assert "Tür ist offen" in (await z.fahre("Rollladen Terrassentür", 100, status=400))["fehler"]
    await z.fahre("Rollladen Terrassentür", 100, trotz=True)                  # wer es bewusst will, darf
    await z.h.setze("binary_sensor.tuer", "unavailable")
    await bis(lambda: z.r.offen(z.r.einer(z.id("Rollladen Terrassentür"))) is None)
    await z.fahre("Rollladen Terrassentür", 0)
    await z.lauf()
    assert (await z.c.ruf("beschattung/alle", {"was": "runter"}))["ohne"][0]["grund"] == "Der Kontakt an der Tür meldet nichts"


async def test_tuer_geht_unterwegs_auf(z):
    await kontakt(z)
    z.h.folgt = False
    await z.fahre("Rollladen Terrassentür", 100)
    await z.lauf(5)
    z.h.wege.clear()
    await z.h.setze("binary_sensor.tuer", "on")
    await bis(lambda: z.r.offen(z.r.einer(z.id("Rollladen Terrassentür"))))
    await z.lauf(5)
    assert z.h.wege == [("terrasse", "stop", None)]
    f = (await z.einer("Rollladen Terrassentür"))["verlauf"][0]
    assert f["stand"] == "gestoppt" and f["text"] == "Die Tür ist offen"


async def test_stopp_nur_fuer_die_die_fahren(z):
    z.h.folgt = False
    await z.fahre("Rollladen Bad", 100)
    z.h.wege.clear()
    assert (await z.c.ruf("beschattung/alle", {"was": "halt"}))["zahl"] == 1 and z.h.wege == [("bad", "stop", None)]


async def test_nicht_angekommen(z):
    z.h.folgt = False
    await z.fahre("Rollladen Bad", 100)
    await z.lauf(130)
    assert [x[:2] for x in z.h.wege] == [("bad", "close")] * 2
    await z.lauf(130)
    assert (await z.einer("Rollladen Bad"))["verlauf"][0]["stand"] == "fehlt"


async def test_fahrt_am_schalter_steht_im_verlauf(z):
    await z.h.stelle("close_cover", None, "cover.bad")
    await bis(lambda: z.r.stand(z.r.einer(z.id("Rollladen Bad")))["zu"])
    await z.lauf(30)
    f = (await z.einer("Rollladen Bad"))["verlauf"][0]
    assert (f["wer"], f["ziel"]) == ("Hand", 100)


# ---- Frost und Sturm
async def test_frost_nach_regen(z):
    z.u |= {"temp": 1, "nass": True}
    await z.lauf(5)
    z.u |= {"nass": False}
    assert "angefroren" in (await z.fahre("Rollladen Bad", 100, status=400))["fehler"]
    await z.c.ruf("beschattung/alle", {"was": "runter"}, status=400)
    await z.fahre("Rollladen Bad", 100, trotz=True)
    z.t += 25 * 3600                                                          # seit einem Tag trocken
    assert not (await z.lage())["frost"]


async def sturm_an(z):
    await z.c.ruf("beschattung/haus", {"sturm": True}, "PUT")


async def test_sturm_nie_halb(z):
    z.u["wind"]["wert"] = 70
    await z.lauf(30)
    assert not z.h.wege                                                       # ohne Zustimmung bewegt sich nichts
    await sturm_an(z)
    await z.lauf(30)
    assert z.h.wege == [("kueche", "close", None)]                            # stand auf 60 %, also ganz zu
    f = (await z.einer("Rollladen Küche"))["verlauf"][0]
    assert f["wer"] == "Server" and "Böe 70" in f["grund"]


async def test_sturm_bei_offenem_fenster_auf(z):
    await kontakt(z)
    await z.fahre("Rollladen Terrassentür", 70)
    await z.lauf()
    await z.h.setze("binary_sensor.tuer", "on")
    await bis(lambda: z.r.offen(z.r.einer(z.id("Rollladen Terrassentür"))))
    await z.fahre("Rollladen Küche", 0)
    await z.lauf()
    z.h.wege.clear()
    await sturm_an(z)
    z.u["wind"]["wert"] = 70
    await z.lauf(30)
    assert z.h.wege == [("terrasse", "open", None)]


async def test_sturm_und_wille(z):
    await sturm_an(z)
    await z.fahre("Rollladen Küche", 0)
    await z.lauf()
    z.u["wind"]["wert"] = 70
    assert "halber Höhe" in (await z.fahre("Rollladen Küche", 70, status=400))["fehler"]
    await z.fahre("Rollladen Küche", 70, trotz=True)
    z.h.wege.clear()
    await z.lauf(60)
    assert not z.h.wege
    z.u |= {"temp": 1, "nass": True}
    z.k.sp.setze(f"rollo.trotz.{z.id('Rollladen Küche')}", None)
    await z.lauf(60)
    assert not z.h.wege                                                       # Frost geht vor


async def test_nur_echte_sturmwarnungen_zaehlen(z):
    z.u["warnungen"] = [{"titel": "Amtliche WARNUNG vor WINDBÖEN", "stufe": 1, "ab": z.t - 60, "bis": z.t + 9999}]
    assert not z.r.sturm(z.u, z.t)
    z.u["warnungen"][0] |= {"titel": "Amtliche WARNUNG vor STURMBÖEN", "stufe": 2}
    assert z.r.sturm(z.u, z.t)


async def test_jalousie_hat_eine_eigene_grenze(z):
    i = z.id("Rollladen Bad")
    await z.c.ruf(f"beschattung/{i}", {"art": "jalousie"}, "PUT")
    await sturm_an(z)
    await z.fahre("Rollladen Bad", 100)
    await z.lauf()
    z.h.wege.clear()
    z.u["wind"]["wert"] = 46
    await z.lauf(30)
    assert z.h.wege == [("bad", "open", None)]
    assert (await z.fahre("Rollladen Bad", 100, trotz=True, status=400))["fehler"].startswith("Gerade nicht")


# ---- Haus und Sonne
async def test_sonne_je_seite(z):
    s = (await z.lage())["sonne"]
    uhr = lambda t: dt.datetime.fromtimestamp(t, z.k.e.zone).strftime("%H:%M")  # noqa: E731
    assert [uhr(x) for x in s["180"][0]] == ["09:35", "17:20"] and uhr(s["270"][0][0]) == "13:50" and uhr(s["90"][-1][1]) == "13:10"
    await z.c.ruf("beschattung/haus", {"weg": {"180": 35}, "dreh": 45}, "PUT")
    n = (await z.lage())["sonne"]
    assert n["180"][0][0] > s["180"][0][0] and n["0"] != s["0"]


async def test_markise_haengt_an_ihrer_seite(z):
    await z.c.ruf("module/markise/plaetze/antrieb", {"fremd": "mk"}, "PUT")
    await bis(lambda: "cover.markise" in z.k.verb.ha.live)
    z.k.markise._merke("antrieb", richtung=225)
    assert (await z.lage())["markisen"][0]["seite"] in (180, 270)
    z.k.sp.setze("haus", {"dreh": 45, "weg": {}})
    assert (await z.lage())["markisen"][0]["seite"] == 180


async def test_falsche_angaben(z):
    i = z.id("Rollladen Bad")
    for d in ({"seite": 45}, {"tuer": 1}, {"schatten": 7}, {"art": "tor"}, {"grenze": 40}, {"kontakt": {"fremd": "x", "e": "y"}}, {"name": "x" * 41}, {"etage": True}):
        await z.c.ruf(f"beschattung/{i}", d, "PUT", status=400)
    for d in ({"dreh": 10}, {"weg": {"1": 5}}, {"weg": {"0": 7}}, {"sturm": 1}, {"ab": 10}):
        await z.c.ruf("beschattung/haus", d, "PUT", status=400)
    await z.fahre("Rollladen Bad", True, status=400)
    await z.fahre("Rollladen Bad", 101, status=400)
    await z.c.ruf("beschattung/999/fahren", {"ziel": 0}, status=400)
    await z.c.ruf("beschattung/alle", {"was": "tanzen"}, status=400)


async def test_rollen(z):
    i = (await z.c.ruf("benutzer", {"name": "Flur", "rolle": "tablet", "passwort": ""}))["id"]
    z.k.sp.tu("UPDATE sitzung SET benutzer=?", i)
    await z.fahre("Rollladen Bad", 100)                                       # am Wandtablet gehen beide Richtungen
    await z.c.ruf("beschattung/alle", {"was": "hoch"})
    for p, d, art in (("beschattung/haus", {"sturm": True}, "PUT"), ("beschattung/wahl", {"liste": []}, "PUT"), (f"beschattung/{z.id('Rollladen Bad')}", {"seite": 0}, "PUT"), (f"beschattung/{z.id('Rollladen Bad')}/probe", {}, "POST")):
        await z.c.ruf(p, d, art, status=403)


async def test_check(z):
    r = (await z.c.ruf("pruefung", {"punkt": "rollo.faehrt"}))
    t = json.dumps(r, ensure_ascii=False)
    assert "Rollladen 1: " in t and "Terrassentür" not in t and "hat keinen Kontakt" in t, t


async def test_geraet_weg_heisst_rollladen_weg(z):
    g = next(g for g in z.k.verb.gewaehlt() if g["name"] == "Rollladen Bad")
    assert z.k.verb.zeige(g)["genutzt"] == ["Beschattung, Rollladen"]
    await z.c.ruf(f"geraete/{g['id']}", None, "DELETE")
    assert len((await z.lage())["liste"]) == 2 and not z.k.fahrbar("cover.bad")
