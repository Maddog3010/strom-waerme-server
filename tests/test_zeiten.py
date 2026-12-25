import datetime as dt

import pytest

from swserver.module.zeiten import feiertag, ostern

from .test_markise import ORT
from .test_rollo import kontakt, ohne, z  # noqa: F401
from .test_verbindungen import bis, h  # noqa: F401


def um(z, *a):  # noqa: F811
    return dt.datetime(*a, tzinfo=z.k.e.zone).timestamp()


def uhr(z, t):  # noqa: F811
    return dt.datetime.fromtimestamp(t, z.k.e.zone).strftime("%H:%M")


@pytest.fixture
async def m(z, monkeypatch):  # noqa: F811
    """Mittwoch, 14. Juli 2027, mittags. Die Zeiten sind an."""
    monkeypatch.setattr(type(z.k.verb), "ort", property(lambda s: {**ORT, "kreisnr": "09663"}))
    await z.c.ruf("beschattung/zeiten", {"an": True}, "PUT", status=400)              # erst die alten Zeiten abschalten
    await z.c.ruf("beschattung/zeiten", {"an": True, "allein": True}, "PUT")
    return z


async def springe(m, *a, sek=30):
    m.t = um(m, *a)
    m.h.wege.clear()
    await m.lauf(sek)


def wege(m):
    return sorted(x[:2] for x in m.h.wege)


def test_feiertage():
    assert ostern(2027) == dt.date(2027, 3, 28) and feiertag(dt.date(2027, 3, 29)) == "Ostermontag"
    assert feiertag(dt.date(2027, 5, 27), "BY") == "Fronleichnam" and not feiertag(dt.date(2027, 5, 27), "BE")
    assert feiertag(dt.date(2027, 1, 6), "BY") and not feiertag(dt.date(2027, 1, 6), "NW") and feiertag(dt.date(2026, 11, 18), "SN") == "Buß- und Bettag" and feiertag(dt.date(2022, 11, 16), "SN")


async def test_zeiten_im_sommer_und_winter(m):
    r = next(x for x in m.r.alle() if x["name"] == "Bad")
    f = lambda *t: [uhr(m, x["zeit"]) for x in m.r.zeiten.ereignisse(r, dt.date(*t))]  # noqa: E731
    assert f(2027, 7, 14)[0] == "06:45" and "21:45" <= f(2027, 7, 14)[1] <= "22:00"      # im Sommer bremst die Uhr
    assert "07:45" <= f(2027, 12, 15)[0] <= "08:00" and "16:40" <= f(2027, 12, 15)[1] <= "16:55"      # im Winter das Licht
    assert f(2027, 7, 17)[0] == "08:30" and f(2027, 11, 1)[0] == "08:30"                # Samstag und Allerheiligen
    await m.c.ruf("beschattung/zeiten", {"morgens_art": "uhr", "abends_art": "uhr"}, "PUT")
    assert f(2027, 12, 15) == ["06:45", "22:00"]


async def test_ohne_ort_gelten_die_uhrzeiten(m, monkeypatch):
    monkeypatch.setattr(type(m.k.verb), "ort", property(lambda s: None))
    assert [uhr(m, x["zeit"]) for x in m.r.zeiten.ereignisse(m.r.einer(m.id('Rollladen Bad')), dt.date(2027, 7, 14))] == ["06:45", "22:00"]


async def test_abends_zu_und_morgens_auf(m):
    await m.lauf(30)
    assert not m.h.wege                                                       # was heute früh war, holt er nicht nach
    await springe(m, 2027, 7, 14, 22, 1)
    assert wege(m) == [("bad", "close"), ("kueche", "close")]                 # die Tür ohne Kontakt bleibt offen
    f = (await m.einer("Bad"))["verlauf"][0]
    assert (f["wer"], f["grund"], f["art"]) == ("Server", "Abends schließen", "abends")
    m.h.wege.clear()
    await m.lauf(120)
    assert not m.h.wege
    await springe(m, 2027, 7, 15, 6, 44, sek=30)
    assert not m.h.wege
    await springe(m, 2027, 7, 15, 6, 46)
    assert wege(m) == [("bad", "open"), ("kueche", "open")]


async def test_nach_langem_ausfall_holt_er_nichts_nach(m):
    await springe(m, 2027, 7, 15, 0, 30)
    assert not m.h.wege
    await springe(m, 2027, 7, 15, 7, 30)                                      # 45 Minuten zu spät geht noch
    assert ("kueche", "open") in wege(m)


async def test_deine_hand_bis_zum_morgen(m):
    await m.fahre("Rollladen Bad", 40)
    x = await m.einer("Bad")
    assert uhr(m, x["hand"]) == "05:00" and all(p["zeit"] > x["hand"] for p in x["plan"])
    await springe(m, 2027, 7, 14, 22, 1)
    assert wege(m) == [("kueche", "close")]
    await springe(m, 2027, 7, 15, 6, 46)
    assert ("bad", "open") in wege(m)


async def test_wieder_an_den_server(m):
    await m.fahre("Rollladen Bad", 40)
    await m.lauf()
    await m.fahre("Rollladen Bad", "weiter")
    await springe(m, 2027, 7, 14, 22, 1)
    assert ("bad", "close") in wege(m)
    await m.fahre("Rollladen Küche", 0)
    await m.c.ruf("beschattung/weiter", {})
    assert not (await m.einer("Küche"))["hand"]
    m.h.wege.clear()
    await m.lauf(60)
    assert not m.h.wege                                                       # der Abend war schon


async def test_ausnahmen(m):
    await m.c.ruf(f"beschattung/{m.id('Rollladen Bad')}", {"abends": "19:30", "morgens": "nie", "morgens_frei": "10:00"}, "PUT")
    await springe(m, 2027, 7, 14, 19, 31)
    assert wege(m) == [("bad", "close")]
    await springe(m, 2027, 7, 15, 6, 46)
    assert not wege(m) or ("bad", "open") not in wege(m)
    await springe(m, 2027, 7, 17, 10, 1)
    assert ("bad", "open") in wege(m)
    await m.c.ruf(f"beschattung/{m.id('Rollladen Bad')}", {"abends": "25:00"}, "PUT", status=400)
    await m.c.ruf("beschattung/zeiten", {"abends_ab": "23:00"}, "PUT", status=400)
    await m.c.ruf("beschattung/zeiten", {"morgens_art": "nie"}, "PUT", status=400)


async def test_offene_tuer_wartet(m):
    await kontakt(m)
    await m.h.setze("binary_sensor.tuer", "on")
    r = lambda: m.r.einer(m.id("Rollladen Terrassentür"))  # noqa: E731
    await bis(lambda: m.r.offen(r()))
    await springe(m, 2027, 7, 14, 22, 1)
    assert ("terrasse", "close") not in wege(m) and (await m.einer("Terrassentür"))["wartet"] == "Die Tür ist offen"
    await m.lauf(300)
    m.t += 2 * 3600                                                           # zwei Stunden später geht sie zu
    await m.h.setze("binary_sensor.tuer", "off")
    await bis(lambda: m.r.offen(r()) is False)
    m.h.wege.clear()
    await m.lauf(60)
    assert not m.h.wege                                                       # vielleicht geht noch jemand hinaus
    await m.lauf(90)
    assert wege(m) == [("terrasse", "close")] and not (await m.einer("Terrassentür"))["wartet"]


async def test_frost_wartet(m):
    m.u |= {"temp": 1, "nass": True}
    await springe(m, 2027, 7, 14, 22, 1)
    assert not m.h.wege and "angefroren" in (await m.einer("Bad"))["wartet"]
    m.u |= {"temp": 6, "nass": False}
    await m.lauf(30)
    assert ("bad", "close") in wege(m)


async def test_stopp_gilt_auch_fuer_die_in_der_reihe(m, monkeypatch):
    from swserver.module import rollo as ro
    monkeypatch.setattr(ro, "VERSATZ", 1)
    m.h.folgt = False
    await springe(m, 2027, 7, 14, 22, 1, sek=5)
    assert len(m.h.wege) == 1
    await m.c.ruf("beschattung/alle", {"was": "halt"})
    m.h.wege.clear()
    await m.lauf(200)
    assert not m.h.wege


async def test_tagesplan(m):
    await m.fahre("Rollladen Bad", 100)
    m.t += 3600
    await m.lauf(5)
    x = next(q for q in (await m.lage())["liste"] if q["name"] == "Bad")
    assert [q[2] for q in x["tag"]][-1] == 100 and x["tag"][-1][1] <= m.t + 5
    k = await m.einer("Küche")
    assert k["tag"] == [[int(um(m, 2027, 7, 14)), int(m.t), 60]]
    assert [(p["art"], p["ziel"]) for p in k["plan"]] == [("abends", 100), ("morgens", 0), ("abends", 100)]
    l = (await m.lage())["zeiten"]
    assert l["an"] and not l["frei"] and l["licht"]["hell"] < l["licht"]["auf"]


async def test_check(m):
    t = str((await m.c.ruf("pruefung", {"punkt": "rollo.zeit"}))["ergebnis"])
    assert "hat keinen Kontakt" in t and "Terrassentür" not in t
