import datetime as dt
import time

import pytest

from swserver.module.energie import FELDER, VIERTEL
from swserver.verbindungen import arten, tibber
from swserver.verbindungen.dienst import Stoerung

from . import tib
from .test_energie import ent
from .test_verbindungen import bis, h, mit_ha  # noqa: F401


@pytest.fixture
async def t(aiohttp_server, monkeypatch):
    x = tib.Tibber()
    x.server = await aiohttp_server(tib.app(x))
    monkeypatch.setenv("SW_TIBBER_URL", str(x.server.make_url("")).rstrip("/"))
    return x


def zaehlt(k, tag: dt.date, von: float = 0, bis_: float = 24, **w):
    """Schreibt gleichmäßige Viertelstunden, Angaben in kWh je Viertelstunde."""
    v = int(k.energie._grenze(tag) + von * 3600)
    e = int(k.energie._grenze(tag) + bis_ * 3600)
    for z in range(v, e, VIERTEL):
        k.sp.tu(f"INSERT OR REPLACE INTO energie(zeit,{','.join(FELDER)},sek,art) VALUES({','.join('?' * (len(FELDER) + 3))})", z, *(w.get(f, 0) for f in FELDER), 900, 0)


def um(k, *a) -> float:
    return dt.datetime(*a, tzinfo=k.e.zone).timestamp()


async def tibber_an(an):
    r = await an.ruf("verbindungen/tibber", {"schluessel": tib.GUT})
    await bis(lambda: an.k.verb.laufend["tibber"].preise)
    return r


async def test_tibber_verbinden(an, t):
    assert (await tibber_an(an))["haeuser"] == []
    k = an.k
    k.energie.schritt()
    p = k.energie.preise
    heute = dt.datetime.now(tib.ZONE)
    assert p.ct(time.time()) == pytest.approx(tib.preis(heute.replace(minute=heute.minute // 15 * 15)) * 100, abs=.01)
    # sieben Tage zurück, heute und morgen
    n = k.sp.eine("SELECT COUNT(*) n FROM preis")["n"]
    assert 9 * 96 - 8 <= n <= 9 * 96 + 8
    x = next(x for x in (await an.ruf("module/energie"))["plaetze"] if x["id"] == "preis")
    assert x["inhalt"]["dienst"] == "tibber" and x["inhalt"]["stand"]["art"] == "ok"
    # Der Schlüssel verlässt den Server nie
    for pfad in ("verbindungen", "module/energie", "module/energie/plaetze/preis", "stand"):
        assert tib.GUT not in str(await an.ruf(pfad)) and "h-1" not in str(await an.ruf(pfad))
    tag = await an.ruf("energie/tag")
    assert len(tag["preise"]) in (92, 96, 100) and len(tag["morgen"]) in (92, 96, 100)
    # Trennen: Der Preis von früher bleibt, der von morgen geht
    await an.ruf("verbindungen/tibber", art="DELETE")
    assert not k.sp.eine("SELECT 1 FROM preis WHERE zeit>?", int(time.time())) and k.sp.eine("SELECT COUNT(*) n FROM preis")["n"] > 600


async def test_tibber_fehler(an, t):
    f = lambda **d: an.ruf("verbindungen/tibber", d, status=400)  # noqa: E731
    assert "kein Schlüssel" in (await f(schluessel="kurz"))["fehler"]
    assert "kein Schlüssel" in (await f(schluessel="abc\r\nX-Kopf: böse " + "a" * 30))["fehler"]
    assert not t.anfragen
    assert "nimmt den Schlüssel nicht an" in (await f(schluessel="a" * 40))["fehler"]
    t.waehrung = "NOK"
    assert "Euro" in (await f(schluessel=tib.GUT))["fehler"]
    t.waehrung, t.status = "EUR", "ended"
    assert "laufenden Stromvertrag" in (await f(schluessel=tib.GUT))["fehler"]
    t.pause = True
    assert "Pause" in (await f(schluessel=tib.GUT))["fehler"]
    t.pause, t.kaputt = False, True
    assert "Fehler 502" in (await f(schluessel=tib.GUT))["fehler"]
    await t.server.close()
    assert "nicht erreichbar" in (await f(schluessel=tib.GUT))["fehler"]
    assert not an.k.sp.eine("SELECT 1 FROM verbindung")


async def test_mehrere_haeuser(an, t):
    t.haeuser.append(("h-2", "Garten", "Kitzingen"))
    r = await an.ruf("verbindungen/tibber", {"schluessel": tib.GUT})
    assert [x["name"] for x in r["haeuser"]] == ["Zuhause", "Garten"] and not an.k.sp.eine("SELECT 1 FROM verbindung")
    assert "gibt es im Konto nicht" in (await an.ruf("verbindungen/tibber", {"schluessel": tib.GUT, "haus": "fremd"}, status=400))["fehler"]
    assert (await an.ruf("verbindungen/tibber", {"schluessel": tib.GUT, "haus": "h-2"}))["haeuser"] == []
    assert an.k.sp.eine("SELECT adresse FROM verbindung")["adresse"] == "h-2"


async def test_tibber_faellt_aus(an, t):
    await tibber_an(an)
    x = an.k.verb.laufend["tibber"]
    vorher = dict(x.preise)
    t.kaputt = True
    assert not await x.a.los() and x.preise == vorher and x.stand()["art"] == "gestoert"
    t.kaputt, n = False, len(t.anfragen)
    assert await x.a.los() and "priceInfoRange" not in t.anfragen[n]["query"]       # die Woche zurück nur einmal am Tag


def test_preise_lesen():
    s = lambda z, c, w="EUR": {"startsAt": z, "total": c, "currency": w}  # noqa: E731
    a = int(dt.datetime(2026, 12, 24, 0, 0, tzinfo=tib.ZONE).timestamp())
    assert tibber.lies([s("2026-12-24T00:00:00.000+01:00", .3), s("2026-12-24T01:00:00.000+01:00", .2)]) == {**{a + 900 * i: 30.0 for i in range(4)}, **{a + 3600 + 900 * i: 20.0 for i in range(4)}}
    assert tibber.lies([s("2026-12-24T00:00:00.000+01:00", .3), s("2026-12-24T00:15:00.000+01:00", -.01)]) == {a: 30.0, a + 900: -1.0}
    assert tibber.lies([s("quatsch", 1), s("2026-12-24T00:00:00+01:00", None), {}, s("2026-12-24T00:00:00+01:00", 3, "SEK")]) == {}
    x = tib.Tibber()
    for tag, n in ((dt.date(2026, 10, 25), 100), (dt.date(2026, 3, 29), 92), (dt.date(2026, 7, 1), 96)):       # Zeitumstellung
        assert len(tibber.lies(x._tag(tag))) == n
        x.stunden = True
        assert len(tibber.lies(x._tag(tag))) == n
        x.stunden = False


# ---- Geld
async def test_geld_mit_dem_preis_von_damals(an):
    k, d = an.k, dt.date(2026, 11, 10)
    zaehlt(k, d, 0, 1, last=.5, netz=.5, bezug=.5)                            # vier Viertel, 2 kWh
    zaehlt(k, d, 12, 13, erz=1, direkt=.25, ein=.75, last=.25)                # 1 kWh Haus, 3 kWh ins Netz
    a = int(k.energie._grenze(d))
    for i, c in enumerate((20, 30, 40, 50)):
        k.sp.tu("INSERT INTO preis(zeit, ct) VALUES(?,?)", a + i * 900, c)
    k.sp.tu("INSERT INTO preis(zeit, ct) VALUES(?,?)", a + 12 * 3600, 10)
    assert (await an.ruf("energie/tarif", {"fest": None, "verg": 8, "grund": 15}, "PUT"))["preis"]["quelle"] == ""
    g = k.energie.zeitraum("monat", "2026-11-20", um(k, 2026, 11, 20, 12))["geld"]
    assert g["kosten"] == .70 and g["ct"] == 35 and g["verg"] == .24 and g["grund"] == .5       # 15 € durch 30 Tage
    assert g["offen"] == .8                                                   # drei Viertel mittags ohne Preis, offen gezeigt
    # Mit festem Preis ist nichts mehr offen, und die Vergangenheit rechnet sofort neu
    await an.ruf("energie/tarif", {"fest": 40, "verg": 8, "grund": 15}, "PUT")
    g = k.energie.zeitraum("monat", "2026-11-20", um(k, 2026, 11, 20, 12))["geld"]
    assert g["offen"] == 0 and g["ohne"] == pytest.approx(.7 + (.25 * 10 + .75 * 40) / 100, abs=.006) and g["vorteil"] == pytest.approx(g["ohne"] - g["kosten"] + .24, abs=.011)


async def test_tarif_ab_heute(an, monkeypatch):
    k = an.k
    for x in ({"fest": "30"}, {"fest": True}, {"fest": 201}, {"verg": -1}, {"grund": 1e9}):
        await an.ruf("energie/tarif", x, "PUT", status=400)
    await an.ruf("energie/tarif", {"fest": 30, "verg": 8.1, "grund": 12}, "PUT")
    await an.ruf("energie/tarif", {"fest": 35, "verg": 8.1, "grund": 12, "ab": "heute"}, "PUT")
    await an.ruf("energie/tarif", {"fest": 36, "verg": 8.1, "grund": 12, "ab": "heute"}, "PUT")      # vertippt: am selben Tag ersetzt
    p, heute = k.energie.preise, dt.datetime.now(k.e.zone).date()
    assert len(p.tarife) == 2 and p.tarif(heute)["fest"] == 36 and p.tarif(heute - dt.timedelta(days=1))["fest"] == 30
    x = next(x for x in (await an.ruf("module/energie"))["plaetze"] if x["id"] == "preis")
    assert x["inhalt"] == {"art": "fest", "name": "Fester Preis", "haupt": "36,0 ct", "stand": "ok"}


async def test_ohne_preis_kein_geld(an):
    zaehlt(an.k, dt.date(2026, 11, 10), last=.1, bezug=.1, netz=.1)
    assert an.k.energie.zeitraum("monat", "2026-11-10", um(an.k, 2026, 12, 1))["geld"] is None


# ---- Zeiträume
async def test_woche_monat_jahr(an):
    k = an.k
    for i in range(80):                                                       # ab 1. Oktober, der Tag bekommt seine Nummer als Verbrauch
        zaehlt(k, dt.date(2026, 10, 1) + dt.timedelta(days=i), last=.1, netz=.1, bezug=.1)
    jetzt = um(k, 2026, 12, 10, 12)
    k.sp.tu("DELETE FROM energie WHERE zeit>=?", int(jetzt))
    w = k.energie.zeitraum("woche", None, jetzt)
    assert (w["ab"], w["letzter"], w["aktuell"], len(w["balken"])) == ("2026-12-07", "2026-12-13", True, 7)
    assert [b["da"] for b in w["balken"]] == [True] * 4 + [False] * 3
    assert w["summe"]["last"] == pytest.approx(9.6 * 3.5) and w["vorher"]["last"] == pytest.approx(9.6 * 3.5) and w["deckung"] == 1
    m = k.energie.zeitraum("monat", None, jetzt)
    assert len(m["balken"]) == 31 and m["summe"]["last"] == pytest.approx(9.6 * 9.5) and m["vorher"]["last"] == pytest.approx(9.6 * 9.5)
    m = k.energie.zeitraum("monat", "2026-10-15", jetzt)
    assert m["summe"]["last"] == pytest.approx(31 * 9.6) and not m["zurueck"] and m["vorher"] is None and not m["aktuell"]
    j = k.energie.zeitraum("jahr", None, jetzt)
    assert len(j["balken"]) == 12 and [b["da"] for b in j["balken"]] == [False] * 9 + [True] * 3 and j["seit"] == int(um(k, 2026, 10, 1)) and j["deckung"] > .998
    assert j["summe"]["last"] == pytest.approx(sum(b["last"] for b in j["balken"]), abs=.02)
    # Der Vormonat ist länger als der laufende: Verglichen wird höchstens der ganze
    assert k.energie.zeitraum("monat", "2026-11-05", jetzt)["vorher"]["last"] == pytest.approx(31 * 9.6)


async def test_neuer_zaehlwert_ist_sofort_dabei(an):
    k = an.k
    d = dt.datetime.now(k.e.zone).date()
    v = int(time.time() // VIERTEL * VIERTEL)
    k.sp.tu("INSERT INTO preis(zeit, ct) VALUES(?,30)", v)
    k.energie.offen = {v: {**dict.fromkeys(FELDER, 0.0), "last": 1.0, "bezug": 1.0, "netz": 1.0, "sek": 300, "art": 0}}
    x = k.energie.zeitraum("monat")
    assert x["summe"]["last"] == 1 and x["geld"]["kosten"] == .3 and k.energie.tag(d.isoformat())["geld"]["kosten"] == .3


async def test_jahr_ist_schnell(an):
    k = an.k
    with k.sp.db:
        k.sp.db.execute("BEGIN")
        a = int(um(k, 2025, 1, 1))
        k.sp.db.executemany(f"INSERT INTO energie VALUES({','.join('?' * 13)})", [(a + i * 900, *[.1] * 10, 900, 0) for i in range(365 * 96)])
        k.sp.db.executemany("INSERT INTO preis(zeit, ct) VALUES(?,?)", [(a + i * 900, 30) for i in range(365 * 96)])
    t0 = time.perf_counter()
    k.energie.zeitraum("jahr", "2025-06-01")
    erst = time.perf_counter() - t0
    t0 = time.perf_counter()
    k.energie.zeitraum("jahr", "2025-06-01")
    assert erst < 1.5 and time.perf_counter() - t0 < .1


async def test_schnittstelle_grenzen(an):
    for x in ("tag", "woche?tag=quatsch", "jahr?tag=0001-01-01", "jahr?tag=9999-12-31", "monat?tag=2026-13-01"):
        r = await an.get("/api/energie/zeitraum/" + x)
        assert r.status == 400, x
    await an.ruf("energie/zeitraum/jahr?tag=2100-12-31")


# ---- Preis aus Home Assistant
def test_preis_erkennen():
    l = ent(("Strompreis", None, "0.2874", "EUR/kWh"), ("Durchschnittspreis", None, "0.25", "EUR/kWh"), ("Gaspreis", None, "0.11", "EUR/kWh"))
    assert arten.ordne("strompreis", l) == {"preis": "Strompreis"} and arten.erkenne("Zuhause", l) == "strompreis"
    assert arten.wert(l[0]) == (28.74, "ct/kWh")
    assert arten.ordne("strompreis", ent(("Preis", None, "3.1", "NOK/kWh"), ("Leistung", "power", "3", "W"))) == {}
    # Der Pulse ist Zähler und kennt den Preis
    z = arten.ordne("zaehler", ent(("Leistung", "power", "300", "W"), ("Strompreis", None, "0.31", "EUR/kWh")))
    assert z == {"leistung": "Leistung", "preis": "Strompreis"}


async def test_preis_aus_ha(mit_ha):  # noqa: F811
    k = mit_ha.k
    k.verb.werte = lambda g: {"preis": {"titel": "Strompreis", "wert": 31.5, "einheit": "ct/kWh", "zeit": 0}}
    i = (await mit_ha.ruf("ha/geraete", {"dazu": ["sm"]}, "PUT"))["ids"]["sm"]
    assert "kennt keinen Strompreis" in (await mit_ha.ruf("module/energie/plaetze/preis", {"geraet": i}, "PUT", status=400))["fehler"]
    k.sp.tu("INSERT INTO platz(modul, platz, geraet) VALUES('energie','preis',?)", i)
    k.energie.schritt()
    assert k.energie.preise.ct(time.time()) == 31.5 and k.energie.preise.lage()["quelle"] == "geraet"


async def test_rechte_und_check(an, t):
    await an.ruf("benutzer", {"name": "Eva", "rolle": "familie", "passwort": "noch ein Passwort"})
    await an.ruf("anmelden", {"name": "Eva", "passwort": "noch ein Passwort"})
    await an.ruf("energie/tarif", {"fest": 1}, "PUT", status=403)
    await an.ruf("verbindungen/tibber", {"schluessel": tib.GUT}, status=403)
    await an.ruf("energie/zeitraum/monat")
    assert not t.anfragen


def test_schluessel_form():
    assert tibber.pruefe_form(" " + tib.GUT + "\n") == tib.GUT
    with pytest.raises(Stoerung):
        tibber.pruefe_form("ä" * 30)
