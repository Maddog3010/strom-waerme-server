import datetime as dt

import pytest

from .test_rollo import kontakt, ohne, z  # noqa: F401
from .test_verbindungen import bis, h  # noqa: F401
from .test_zeiten import m, springe, uhr, um, wege  # noqa: F401


@pytest.fixture
async def p(m):  # noqa: F811
    """Mit einem Handy, das alles über Rollläden wissen will."""
    await m.c.ruf("melden/empfaenger", {"dienst": "mobile_app_pixel_9", "adresse": "http://sw.local:8099"})
    await m.c.ruf("einstellungen", {"m_leise": False, "m_ruhe_an": False}, "PUT")
    m.eid = m.k.meldestelle.empfaenger()[0]["id"]
    m.texte = lambda: [(x["titel"], x["text"]) for x in m.k.sp.alle("SELECT * FROM meldung ORDER BY id")]
    return m


async def urlaub(m, **x):  # noqa: F811
    return await m.c.ruf("beschattung/urlaub", {"an": True, "von": "2027-07-14", "bis": "2027-07-20", "streu": 60, **x}, "PUT")


async def test_im_urlaub_faehrt_jeder_anders(m):  # noqa: F811
    r = m.r.einer(m.id("Bad"))
    f = lambda r, t: [x["zeit"] for x in m.r.zeiten.ereignisse(r, dt.date(2027, 7, t))]  # noqa: E731
    sonst = {t: f(r, t) for t in range(14, 23)}
    await urlaub(m)
    neu = {t: f(r, t) for t in range(14, 23)}
    assert neu[21] == sonst[21] and neu == {t: f(r, t) for t in range(14, 23)}          # danach wie immer, und nichts springt
    d = [(neu[t][0] - sonst[t][0], neu[t][1] - sonst[t][1]) for t in range(14, 21)]
    assert all(0 <= a <= 3600 and -1800 <= b <= 1800 for a, b in d) and len({a for a, _ in d}) > 4
    assert f(r, 15) != f(m.r.einer(m.id("Küche")), 15)
    assert (await m.lage())["urlaub"] == {"an": True, "von": "2027-07-14", "bis": "2027-07-20", "streu": 60, "jetzt": True, "vorbei": False}


async def test_urlaub_faehrt_wirklich(m):  # noqa: F811
    await urlaub(m)
    x = m.r.zeiten.ereignisse(m.r.einer(m.id("Bad")), dt.date(2027, 7, 14))[1]["zeit"]
    m.t = x - 60
    m.h.wege.clear()
    await m.lauf(30)
    assert ("bad", "close") not in wege(m)
    await m.lauf(60)
    assert ("bad", "close") in wege(m)


async def test_urlaub_angaben(m):  # noqa: F811
    for d in ({"bis": "2027-07-13"}, {"von": ""}, {"von": "2027-07-01", "bis": "2027-07-10"}, {"streu": 7}, {"bis": "2028-07-14"}, {"an": 1}):
        await m.c.ruf("beschattung/urlaub", {"an": True, "von": "2027-07-14", "bis": "2027-07-20", **d}, "PUT", status=400)
    await m.c.ruf("beschattung/zeiten", {"an": False}, "PUT")
    await m.c.ruf("beschattung/urlaub", {"an": True, "von": "2027-07-14", "bis": "2027-07-20"}, "PUT", status=400)


async def test_ohne_wunsch_keine_meldung(p):
    await springe(p, 2027, 7, 14, 21, 58)
    p.h.folgt = False
    await springe(p, 2027, 7, 14, 21, 59, sek=300)
    assert not p.texte()


async def test_eine_meldung_fuer_alle(p):
    await p.c.ruf(f"melden/empfaenger/{p.eid}", {"rollo": 2}, "PUT")
    await p.c.ruf("beschattung/zeiten", {"abends_art": "uhr", "abends_bis": "20:00"}, "PUT")
    await springe(p, 2027, 7, 14, 20, 1)
    assert p.texte() == [("2 Rollläden schließen", "Bad, Küche. So steht es in deinem Plan.")] or p.texte() == [("2 Rollläden schließen", "Küche, Bad. So steht es in deinem Plan.")]
    await bis(lambda: p.h.post)
    assert p.h.post[0][1]["data"]["url"].endswith("/beschattung")


async def test_nie_nachts(p):
    await p.c.ruf(f"melden/empfaenger/{p.eid}", {"rollo": 2}, "PUT")
    await springe(p, 2027, 7, 14, 22, 1)
    assert ("bad", "close") in wege(p) and not p.texte()


async def test_nicht_angekommen(p):
    await p.c.ruf(f"melden/empfaenger/{p.eid}", {"rollo": 1}, "PUT")
    await p.c.ruf("beschattung/zeiten", {"abends_art": "uhr", "abends_bis": "20:00"}, "PUT")
    p.h.folgt = False
    await springe(p, 2027, 7, 14, 20, 1, sek=300)
    t = p.texte()
    assert len(t) == 2 and {x[0] for x in t} == {"Bad: nicht angekommen", "Küche: nicht angekommen"}
    await p.lauf(1500)
    assert len(p.texte()) == 2                                                # nicht alle zehn Minuten wieder


async def test_tuer_noch_offen(p):
    await p.c.ruf(f"melden/empfaenger/{p.eid}", {"rollo": 1}, "PUT")
    await p.c.ruf("beschattung/zeiten", {"abends_art": "uhr", "abends_bis": "20:00"}, "PUT")
    await kontakt(p)
    await p.h.setze("binary_sensor.tuer", "on")
    await bis(lambda: p.r.offen(p.r.einer(p.id("Terrassentür"))))
    await springe(p, 2027, 7, 14, 20, 1, sek=60)
    assert not p.texte()
    await springe(p, 2027, 7, 14, 20, 31, sek=60)
    assert [x[0] for x in p.texte()] == ["Terrassentür ist noch offen"]


async def test_ohne_probleme_schweigt_er(p):
    await p.c.ruf(f"melden/empfaenger/{p.eid}", {"rollo": 1}, "PUT")
    await p.c.ruf(f"melden/empfaenger/{p.eid}", {"rollo": 3}, "PUT", status=400)
    await p.c.ruf("beschattung/zeiten", {"abends_art": "uhr", "abends_bis": "20:00"}, "PUT")
    await springe(p, 2027, 7, 14, 20, 1)
    assert not p.texte()


async def test_urlaub_steht_in_keinem_ticket(p):
    from swserver.pruefung import check
    await p.c.ruf(f"melden/empfaenger/{p.eid}", {"rollo": 2}, "PUT")
    await urlaub(p)
    p.r._melde("rollo", "Bad: nicht angekommen", "x", "x", p.t)
    d = await check.pruefe(p.k, "rollo.zeit", {})
    d["kette"].append({"name": "Urlaub", "text": "ist an", "ok": None})
    b = str(check.bericht(p.k, d, {}))
    assert "Urlaub" not in b and "Bad" not in b
