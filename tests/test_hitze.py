import datetime as dt

import pytest

from .ha import e
from .test_rollo import kontakt, ohne, z  # noqa: F401
from .test_verbindungen import bis, h  # noqa: F401
from .test_zeiten import springe, uhr, um, wege


@pytest.fixture
async def m(z):  # noqa: F811
    """14. Juli 2027. Küche und Terrasse nach Süden, Bad nach Westen, alle offen. Es werden 31 Grad."""
    for n, s in (("Bad", 270), ("Küche", 180), ("Terrassentür", 180)):
        await z.c.ruf(f"beschattung/{z.id(n)}", {"seite": s}, "PUT")
    await z.h.stelle("open_cover", None, "cover.kueche")
    await bis(lambda: z.r.stand(z.r.einer(z.id("Küche")))["pos"] == 0)
    await z.lauf()
    z.k.sp.setze(f"rollo.hand.{z.id('Küche')}", None)
    z.t = um(z, 2027, 7, 14, 9, 0)
    z.u["stunden"] = [{"zeit": um(z, 2027, 7, 14, 15), "boeen": 10, "regen": 0, "temp": 31, "code": 1}]
    z.h.wege.clear()
    return z


async def an(m, **x):
    await m.c.ruf("beschattung/hitze", {"an": True, "allein": True, **x}, "PUT")


async def test_erst_aufschreiben(m):
    await m.c.ruf("beschattung/hitze", {"an": True}, "PUT", status=400)
    await springe(m, 2027, 7, 14, 9, 36, sek=700)
    assert not m.h.wege
    await springe(m, 2027, 7, 14, 17, 21)
    r = (await m.lage())["hitze"]["rueckblick"]
    assert r[0]["tag"] == "2027-07-14" and [x["name"] for x in r[0]["liste"]] == ["Küche"]      # die Tür ohne Kontakt bleibt offen
    assert [uhr(m, x) for x in r[0]["liste"][0]["zeiten"][0]] == ["09:46", "17:21"] and "31 °C" in r[0]["liste"][0]["grund"]


async def test_nur_die_sonnenseite(m):
    await an(m)
    await springe(m, 2027, 7, 14, 9, 30, sek=280)
    assert not m.h.wege
    await springe(m, 2027, 7, 14, 9, 36, sek=700)
    assert m.h.wege == [("kueche", "set_cover_position", 30)]
    x = await m.einer("Küche")
    assert x["schattet"] and uhr(m, x["sonne_bis"]) == "17:20" and x["verlauf"][0]["art"] == "hitze" and not x["hand"]
    await springe(m, 2027, 7, 14, 13, 51, sek=700)
    assert m.h.wege == [("bad", "set_cover_position", 30)]                    # jetzt der Westen
    await springe(m, 2027, 7, 14, 17, 21)
    assert m.h.wege == [("kueche", "open", None)] and not (await m.einer("Küche"))["schattet"]


async def test_kuehler_tag(m):
    m.u["stunden"][0]["temp"] = 23
    await an(m)
    await springe(m, 2027, 7, 14, 11, 0, sek=700)
    assert not m.h.wege and "höchstens 23,0 °C" in (await m.einer("Küche"))["warum"]


async def test_wolken_zaehlen_erst_nach_einer_halben_stunde(m):
    await an(m)
    await springe(m, 2027, 7, 14, 11, 0, sek=700)
    assert len(m.h.wege) == 1
    m.h.wege.clear()
    m.u["wolken"] = 100
    await m.lauf(1200)
    m.u["wolken"] = 0
    await m.lauf(60)
    m.u["wolken"] = 100
    await m.lauf(1500)
    assert not m.h.wege
    await m.lauf(400)
    assert m.h.wege == [("kueche", "open", None)]


async def test_hand_geht_vor(m):
    await an(m)
    await springe(m, 2027, 7, 14, 11, 0, sek=700)
    await m.fahre("Küche", 0)
    m.h.wege.clear()
    await m.lauf(900)
    assert not m.h.wege


async def test_sturm_geht_vor(m):
    await an(m)
    await m.c.ruf("beschattung/haus", {"sturm": True}, "PUT")
    m.u["wind"]["wert"] = 70
    await springe(m, 2027, 7, 14, 11, 0, sek=700)
    assert not m.h.wege


async def test_offene_tuer_bleibt_offen(m):
    await kontakt(m)
    await an(m)
    await m.h.setze("binary_sensor.tuer", "on")
    await bis(lambda: m.r.offen(m.r.einer(m.id("Terrassentür"))))
    await springe(m, 2027, 7, 14, 11, 0, sek=700)
    assert wege(m) == [("kueche", "set_cover_position")]
    await m.h.setze("binary_sensor.tuer", "off")
    await bis(lambda: m.r.offen(m.r.einer(m.id("Terrassentür"))) is False)
    m.h.wege.clear()
    await m.lauf(700)
    assert wege(m) == [("terrasse", "set_cover_position")]


async def test_raumtemperatur(m):
    m.h.geraete.append({"id": "rt", "name": "Klima Küche", "name_by_user": None, "manufacturer": "Aqara", "model": "T1", "area_id": None, "disabled_by": None, "entry_type": None, "primary_config_entry": "c1"})
    m.h.ent.append(e("sensor.kueche_t", "Klima Küche Temperatur", "rt", klasse="temperature", wert="20.5", einheit="°C"))
    await m.h.geaendert()
    await bis(lambda: m.k.verb.ha.je.get("rt"))
    f = (await m.c.ruf("beschattung/kontakte"))["fuehler"]
    x = next(q for q in f if q["name"] == "Klima Küche")
    await m.c.ruf(f"beschattung/{m.id('Küche')}", {"raum_t": {"fremd": x["fremd"], "e": x["e"]}}, "PUT")
    await bis(lambda: m.r.hitze.raum(m.r.einer(m.id("Küche"))) == 20.5)
    await an(m)
    await springe(m, 2027, 7, 14, 11, 0, sek=700)
    assert not m.h.wege and "erst 20,5 °C" in (await m.einer("Küche"))["warum"]
    await m.h.setze("sensor.kueche_t", "22.4")
    await bis(lambda: m.r.hitze.raum(m.r.einer(m.id("Küche"))) == 22.4)
    await m.lauf(700)
    assert wege(m) == [("kueche", "set_cover_position")]


async def test_morgens_gleich_in_den_schatten(m):
    await m.c.ruf(f"beschattung/{m.id('Bad')}", {"seite": 90, "morgens": "08:00"}, "PUT")
    await m.h.stelle("close_cover", None, "cover.bad")
    await bis(lambda: m.r.stand(m.r.einer(m.id("Bad")))["zu"])
    await m.lauf()
    m.k.sp.setze(f"rollo.hand.{m.id('Bad')}", None)
    await an(m)
    m.t = um(m, 2027, 7, 14, 7, 0)
    await m.c.ruf("beschattung/zeiten", {"an": True, "allein": True}, "PUT")
    await springe(m, 2027, 7, 14, 8, 1)
    assert ("bad", "set_cover_position", 30) in m.h.wege                      # nicht erst ganz auf und dann wieder zu
    await springe(m, 2027, 7, 14, 13, 11)
    assert ("bad", "open", None) in m.h.wege


async def test_kurz_vor_abend_bleibt_er_unten(m):
    await an(m)
    await m.c.ruf("beschattung/zeiten", {"an": True, "allein": True}, "PUT")
    await m.c.ruf(f"beschattung/{m.id('Küche')}", {"abends": "17:45"}, "PUT")
    await springe(m, 2027, 7, 14, 11, 0, sek=700)
    await springe(m, 2027, 7, 14, 17, 21)
    assert not m.h.wege
    await springe(m, 2027, 7, 14, 17, 46)
    assert ("kueche", "close", None) in m.h.wege


async def kalt(m, *a):
    m.k.sp.setze("rollo.warm", None)
    m.u |= {"temp": 2, "stunden": [{"zeit": um(m, 2027, 1, 13, 15), "boeen": 10, "regen": 0, "temp": 5, "code": 1}]}
    await m.h.stelle("close_cover", None, "cover.kueche")
    await bis(lambda: m.r.stand(m.r.einer(m.id("Küche")))["zu"])
    await springe(m, 2027, 1, 13, *a)
    m.k.sp.setze(f"rollo.hand.{m.id('Küche')}", None)


async def test_sonnenwaerme(m):
    await kalt(m, 5, 0)
    await m.c.ruf("beschattung/hitze", {"waerme": True, "allein": True}, "PUT")
    await springe(m, 2027, 1, 13, 10, 30)
    assert m.h.wege == [("kueche", "open", None)] and "Sonnenwärme" in (await m.einer("Küche"))["verlauf"][0]["grund"]


async def test_wer_ausschlaeft_bleibt_im_dunkeln(m):
    await kalt(m, 5, 0)
    await m.c.ruf(f"beschattung/{m.id('Küche')}", {"morgens": "nie"}, "PUT")
    await m.c.ruf("beschattung/hitze", {"waerme": True, "allein": True}, "PUT")
    await springe(m, 2027, 1, 13, 10, 30)
    assert not m.h.wege


async def test_bei_kaelte_frueher_zu(m):
    r = m.r.einer(m.id("Küche"))
    await kalt(m, 12, 0)
    await m.c.ruf("beschattung/zeiten", {"an": True, "allein": True}, "PUT")
    f = lambda: [uhr(m, x["zeit"]) for x in m.r.zeiten.ereignisse(r, dt.date(2027, 1, 13)) if x["art"] == "abends"][0]  # noqa: E731
    spaet = f()
    await m.c.ruf("beschattung/hitze", {"daemmerung": True}, "PUT")
    await m.lauf(5)
    assert f() < spaet


async def test_sommertag_und_plan(m):
    l = (await m.lage())["hitze"]["sommertag"]
    assert [(x["seite"], x["namen"]) for x in l] == [(180, ["Küche"]), (270, ["Bad"])]
    await an(m)
    p = (await m.einer("Küche"))["plan"]
    assert [(uhr(m, x["zeit"]), x["ziel"]) for x in p] == [("09:45", 70), ("17:20", 0)]
    await springe(m, 2027, 7, 14, 11, 0)
    p = (await m.einer("Küche"))["plan"]
    assert [(uhr(m, x["zeit"]), x["ziel"]) for x in p] == [("11:10", 70), ("17:20", 0)]      # er wartet gerade die zehn Minuten ab
    await m.lauf(700)
    assert [(uhr(m, x["zeit"]), x["ziel"]) for x in (await m.einer("Küche"))["plan"]] == [("17:20", 0)]


async def test_angaben(m):
    for d in ({"ab": 23}, {"innen": 5}, {"kalt": "12"}, {"daemmerung": 1}, {"weit": 33}):
        await m.c.ruf("beschattung/hitze", d, "PUT", status=400)
    await m.c.ruf("beschattung/hitze", {"weit": 80}, "PUT")
    assert {x["schatten"] for x in m.r.alle()} == {80}
    await m.c.ruf(f"beschattung/{m.id('Küche')}", {"hitze": False}, "PUT")
    assert "ausgeschaltet" in (await m.einer("Küche"))["warum"]
    t = str((await m.c.ruf("pruefung", {"punkt": "rollo.hitze"}))["ergebnis"])
    assert "Tür ohne Kontakt" in t and "Küche" not in t
