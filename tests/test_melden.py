import datetime as dt
import json
import time

import pytest

from swserver.module import melden
from swserver.verbindungen.dienst import Stoerung

from .conftest import PW
from .test_verbindungen import bis, dwd_an, h, mit_ha, n  # noqa: F401

T = 1_800_000_000 + 9 * 3600 + 600                      # 15. Januar 2027, 18:10 Uhr in Deutschland


def g(stufe=2, ab=4, bis_=8, art="sturm", titel="Sturmböen", laeuft=False, spaeter=None, von=T):
    return {"art": art, "titel": titel, "ab": von + ab * 3600, "bis": von + bis_ * 3600, "stufe": stufe, "jetzt": stufe if laeuft and not spaeter else spaeter["vor"] if spaeter else 0, "laeuft": laeuft, "gruende": ["Vorhersage: Böen bis 85 km/h gegen 23 Uhr"], "amtlich": [], "eigen": True,
            **({"spaeter": {"ab": von + spaeter["ab"] * 3600, "titel": spaeter["titel"], "stufe": stufe}} if spaeter else {})}


def lage(*gef, regen=None, werte=None, stunden=(), meldungen=(), zeit=T, fehler=""):
    return {"bereit": True, "gefahren": list(gef), "regen": regen, "werte": werte or {}, "stunden": list(stunden), "meldungen": list(meldungen), "quellen": [{"name": "DWD", "zeit": zeit, "frisch": not fehler, "fehler": fehler}]}


@pytest.fixture
async def m(mit_ha, monkeypatch):  # noqa: F811
    """Ein Handy ist eingerichtet, der Server ist laut, die Ruhezeit aus."""
    await mit_ha.ruf("melden/empfaenger", {"dienst": "mobile_app_pixel_9", "adresse": "http://sw.local:8099"})
    await mit_ha.ruf("einstellungen", {"m_leise": False, "m_ruhe_an": False}, "PUT")
    x = mit_ha.k.meldestelle
    x.h, x.c = mit_ha.h, mit_ha
    x.texte = lambda: [(r["art"], r["titel"], r["text"]) for r in x.sp.alle("SELECT * FROM meldung ORDER BY id")]
    return x


# ---- Eine Gefahr meldet sich einmal je Stufe
async def test_einmal_je_stufe(m):
    m.schritt(lage(g()), T)
    for i in range(1, 200):
        m.schritt(lage(g()), T + i * 20)
    assert m.texte() == [("gefahr", "Sturmböen, Stufe 2", "Ab 22:10 Uhr, bis morgen 02:10 Uhr. Vorhersage: Böen bis 85 km/h gegen 23 Uhr.")]
    m.schritt(lage(g(1)), T + 4100)                                  # Stufe sinkt: still
    m.schritt(lage(g(2)), T + 4200)                                  # und wieder hoch: auch still
    m.schritt(lage(g(3)), T + 4300)
    assert [t[1] for t in m.texte()] == ["Sturmböen, Stufe 2", "Sturmböen, Stufe 3"]
    await bis(lambda: len(m.h.post) == 2)
    d = m.h.post[1][1]
    assert m.h.post[1][0] == "mobile_app_pixel_9" and d["data"]["tag"] == m.h.post[0][1]["data"]["tag"] and d["data"]["actions"][0]["title"] == "Verstanden" and d["data"]["ttl"] == 0 and d["data"]["url"] == "http://sw.local:8099/wetter"
    assert "critical" not in json.dumps(d)                           # nur auf Wunsch


async def test_verschobene_vorhersage_ist_dieselbe_gefahr(m):
    m.schritt(lage(g(ab=6, bis_=7)), T)
    m.schritt(lage(g(ab=4, bis_=5)), T + 60)
    m.schritt(lage(), T + 120)
    m.schritt(lage(g(ab=6.5, bis_=7.5)), T + 3000)                    # kurz weg, verschoben wieder da
    assert len(m.texte()) == 1
    m.schritt(lage(g(ab=6.5, bis_=7.5), g(ab=11.9, bis_=12)), T + 3020)   # deutlich später: eine eigene Gefahr
    assert len(m.texte()) == 2


async def test_geteilte_gefahr_meldet_nicht_doppelt(m):
    m.schritt(lage(g(2, 0, 11, laeuft=True)), T)
    m.schritt(lage(g(3, 0.5, 5, titel="Orkanböen"), g(2, 9, 11)), T + 20)
    assert [t[1] for t in m.texte()] == ["Sturmböen, Stufe 2", "Orkanböen, Stufe 3"]


async def test_zwei_erinnerungen_verdraengen_sich_nicht(m):
    for t in ("Markise einfahren", "Fenster schließen"):
        await m.c.ruf("melden/erinnerungen", {"text": t, "art": "sturm", "grenze": 40})
    m.schritt(lage(werte={"boeen": {"wert": 44, "art": "eigen"}}), T)
    await bis(lambda: len(m.h.post) == 2)
    assert len({p[1]["data"]["tag"] for p in m.h.post}) == 2


async def test_weit_weg_meldet_noch_nicht(m):
    m.schritt(lage(g(ab=13, bis_=14)), T)
    assert not m.texte()
    m.schritt(lage(g(ab=13, bis_=14)), T + 3700)
    assert len(m.texte()) == 1


async def test_nach_neustart_nicht_doppelt(m):
    m.schritt(lage(g()), T)
    neu = melden.Meldestelle(m.k)
    neu.schritt(lage(g()), T + 60)
    assert len(m.texte()) == 1


async def test_stufe_unter_der_schwelle(m):
    m.schritt(lage(g(1)), T)
    assert m.texte()[0][1] == "Sturmböen, Stufe 1" and json.loads(m.sp.eine("SELECT an FROM meldung")["an"]) == {}
    m.schritt(lage(g(2)), T + 20)
    await bis(lambda: len(m.h.post) == 1)


# ---- Verstanden, stumm, Ruhezeit, leise
async def test_wiederholt_bis_verstanden(m):
    l = lage(g(3, 0, 4, laeuft=True))
    for i in range(0, 5 * 180):
        m.schritt(l, T + i * 20)
    assert [t[0] for t in m.texte()] == ["gefahr", "wieder", "wieder", "wieder"]
    m.schritt(lage(g(3, 0, 4, art="hitze", laeuft=True)), T + 20000)
    nr = m.vorgaenge[-1]["nr"]
    await m.h.knopf(f"SW_OK_{nr}")                                    # der Knopf in der Handy-Meldung
    await bis(lambda: m.vorgaenge[-1]["ok"] == 3)
    m.schritt(lage(g(3, 0, 4, art="hitze", laeuft=True)), T + 22000)
    assert len(m.texte()) == 5
    m.schritt(lage(g(4, 0, 4, art="hitze", laeuft=True)), T + 22020)
    assert m.texte()[-1][1].endswith("Stufe 4")                       # schlimmer geworden: meldet sich trotzdem


async def test_ruhezeit_haelt_kleine_zurueck(m):
    await m.c.ruf("einstellungen", {"m_ruhe_an": True, "m_ruhe_von": "18:00", "m_ruhe_bis": "07:00"}, "PUT")
    m.schritt(lage(g(2)), T)
    assert not m.texte() and m.vorgaenge[0]["wartet"] == "ruhe"
    m.schritt(lage(g(2), g(3, 1, 2, art="gewitter", titel="Schweres Gewitter")), T + 20)
    assert [t[1] for t in m.texte()] == ["Schweres Gewitter, Stufe 3"]
    m.schritt(lage(g(2, 0, 20, laeuft=True)), T + 14 * 3600)           # nach der Ruhezeit, die Gefahr gilt noch
    assert m.texte()[-1][1] == "Sturmböen, Stufe 2"


def test_ruhezeit_ueber_mitternacht():
    x = lambda s: dt.datetime(2027, 1, 1, *map(int, s.split(":")))  # noqa: E731
    assert [melden.in_ruhe("22:00", "07:00", x(s)) for s in ("21:59", "22:00", "3:00", "6:59", "7:00")] == [False, True, True, True, False]
    assert melden.in_ruhe("13:00", "15:00", x("14:00")) and not melden.in_ruhe("13:00", "15:00", x("15:00")) and not melden.in_ruhe("8:00", "8:00", x("9:00"))


async def test_heute_stumm(m):
    await m.h.knopf("SW_STUMM")
    await bis(lambda: m.stumm_bis)
    j = time.time()
    b = dt.datetime.fromtimestamp(m.stumm_bis, m.k.e.zone)
    assert (b.hour, b.minute) == (0, 0) and 0 < m.stumm_bis - j <= 25 * 3600
    m.schritt(lage(g(2, von=j)), j)
    m.schritt(lage(g(3, 1, 2, art="gewitter", titel="Schweres Gewitter", von=j)), j + 1)
    assert [t[1] for t in m.texte()] == ["Schweres Gewitter, Stufe 3"]
    await m.c.ruf("melden/stumm", {"an": False})
    assert not m.stumm_bis


async def test_leise_schreibt_nur_auf(mit_ha):  # noqa: F811
    m = mit_ha.k.meldestelle
    await mit_ha.ruf("melden/empfaenger", {"dienst": "mobile_app_pixel_9", "adresse": ""})
    j = time.time()
    for i in range(300):
        m.schritt(lage(g(4, 0, 2, laeuft=True, von=j)), j - 6000 + i * 20)
    m.schritt(lage(g(4, 0, 2, laeuft=True, von=j)), j)
    l = (await mit_ha.ruf("melden"))["letzte"]
    assert len(l) == 1 and l[0]["leise"] and l[0]["an"][0]["stand"] == "leise" and not mit_ha.h.post and m.alarm() is None
    await mit_ha.ruf("einstellungen", {"m_leise": False}, "PUT")
    m.schritt(lage(g(4, 0, 2, laeuft=True, von=j)), j + 20)            # laut geschaltet: Was jetzt gilt, kommt sofort
    await bis(lambda: len(mit_ha.h.post) == 1)
    assert m.alarm()["stufe"] == 4


# ---- Texte
async def test_texte(m):
    m.schritt(lage(g(3, 0, 6, laeuft=True, titel="Windböen", spaeter={"ab": 3, "titel": "Orkanböen", "vor": 1})), T)
    a, titel, text = m.texte()[0]
    assert titel == "Orkanböen, Stufe 3" and text.startswith("Ab ") and "bis " in text
    m.schritt(lage(meldungen=[{"id": "x1", "titel": "Stromausfall im Landkreis", "ab": T, "bis": 0, "stufe": 2, "text": "Teile sind ohne Strom", "rat": "Halten Sie sich bereit.", "hier": True}, {"id": "x2", "titel": "Woanders", "ab": T, "bis": 0, "stufe": 2, "text": "", "rat": "", "hier": False}]), T + 20)
    assert m.texte()[1:] == [("nina", "Stromausfall im Landkreis", "Teile sind ohne Strom. Halten Sie sich bereit.")]


async def test_entwarnung_nur_auf_wunsch(m):
    i = m.empfaenger()[0]["id"]
    m.schritt(lage(g(2, 0, 1, laeuft=True)), T)
    m.schritt(lage(), T + 1900)
    assert len(m.texte()) == 1
    await m.c.ruf(f"melden/empfaenger/{i}", {"ende": 1}, "PUT")
    m.schritt(lage(g(2, 0, 1, art="hitze", titel="Hitze", laeuft=True)), T + 1920)
    m.schritt(lage(), T + 4000)
    assert m.texte()[-1][:2] == ("ende", "Vorbei: Hitze")
    m.schritt(lage(g(2, 0, 1, art="hitze", titel="Hitze", laeuft=True)), T + 4020)
    assert m.texte()[-1][0] == "gefahr"                               # nach der Entwarnung zählt es neu


# ---- Regen
R = {"art": "jetzt", "ab": T, "bis": T + 2100, "offen": False, "staerke": "mäßig"}
NASS, TROCKEN = {"nass": {"wert": True, "art": "eigen"}}, {"nass": {"wert": False, "art": "eigen"}}


@pytest.mark.parametrize("r,w,soll", [(R, NASS, 1), (R, {}, 1), (R, TROCKEN, 0), ({"art": "trocken", "bis": T + 7200}, NASS, 0), (None, NASS, 1), (None, {}, 0)])
async def test_regen(m, r, w, soll):
    await m.c.ruf(f"melden/empfaenger/{m.empfaenger()[0]['id']}", {"regen": 1}, "PUT")
    m.schritt(lage(regen=r, werte=w), T)
    assert not m.texte()                                             # erst nach zwei Minuten
    for i in range(1, 60):
        m.schritt(lage(regen=r, werte=w), T + i * 20)
    assert len(m.texte()) == soll
    if soll and r:
        assert m.texte()[0][2] == "Es fängt an zu regnen, mäßig, etwa 35 Minuten lang."


# ---- Erinnerungen
def std(i, boe=20, regen=0.0, temp=8.0):
    return {"zeit": T - 600 + i * 3600, "boeen": boe, "regen": regen, "temp": temp}


async def test_erinnerung(m):
    await m.c.ruf("melden/erinnerungen", {"text": "Markise einfahren", "art": "sturm", "grenze": 40})
    s = [std(1), std(2), std(3), std(4, 45), std(5, 60)]              # die Stunde von 21 bis 22 Uhr erreicht 45
    m.schritt(lage(stunden=s), T)
    assert not m.texte()
    m.schritt(lage(stunden=s), T + 2 * 3600)                          # 20:10 Uhr, eine Stunde vorher
    m.schritt(lage(stunden=s), T + 2 * 3600 + 20)
    assert m.texte() == [("erinnerung", "Markise einfahren", "Bitte bis 21 Uhr. Danach werden Böen ab 40 km/h erwartet.")]
    m.schritt(lage(stunden=[std(i) for i in range(6, 30)]), T + 9 * 3600)
    m.schritt(lage(werte={"boeen": {"wert": 44, "art": "eigen"}}), T + 9 * 3600 + 20)
    assert m.texte()[-1][2] == "Am besten gleich. Es werden Böen ab 40 km/h erwartet." and len(m.texte()) == 2


async def test_erinnerung_kommt_vor_der_ruhezeit(m):
    await m.c.ruf("einstellungen", {"m_ruhe_an": True, "m_ruhe_von": "19:00", "m_ruhe_bis": "07:00"}, "PUT")
    await m.c.ruf("melden/erinnerungen", {"text": "Gartenmöbel reinholen", "art": "sturm", "grenze": 60})
    await m.c.ruf("melden/erinnerungen", {"text": "Pflanzen abdecken", "art": "frost", "grenze": 0})
    s = [std(i, 65 if i == 10 else 20, temp=-1 if i == 30 else 5) for i in range(1, 40)]
    m.schritt(lage(stunden=s), T)                                     # 18:10 Uhr, der Sturm kommt um 3 Uhr nachts
    assert [t[1] for t in m.texte()] == ["Gartenmöbel reinholen"] and "morgen 3 Uhr" in m.texte()[0][2]


async def test_erinnerung_grenzen(m):
    for d in ({"text": "x"}, {"text": "Gut", "art": "mond"}, {"text": "Gut", "grenze": 5}, {"text": "Gut", "vorlauf": 7}, {"text": 5}, {"text": "Gut", "grenze": True}):
        await m.c.ruf("melden/erinnerungen", d, status=400)
    await m.c.ruf("melden/erinnerungen", {"text": "Wäsche reinholen", "art": "regen"})
    i = m.erinnerungen()[0]["id"]
    await m.c.ruf(f"melden/erinnerungen/{i}", {"art": "hitze"}, "PUT")
    assert m.erinnerungen()[0]["grenze"] == 28
    await m.c.ruf(f"melden/erinnerungen/{i}", art="DELETE")
    assert not m.erinnerungen()


# ---- Zustellen
async def test_zustellung_wird_wiederholt(m):
    m.h.dienst_fehler = "Push fehlgeschlagen"
    j = time.time()
    m.schritt(lage(g(von=j)), j)
    a = lambda: list(json.loads(m.sp.eine("SELECT an FROM meldung")["an"]).values())[0]  # noqa: E731
    await bis(lambda: a()["text"])
    assert a()["stand"] == "offen"
    m.h.dienst_fehler = ""
    m.schritt(lage(g(von=j)), j + 20)
    await bis(lambda: a()["stand"] == "ok")
    assert len(m.h.post) == 1 and len(m.texte()) == 1


async def test_nicht_zugestellt_nach_dreissig_minuten(m):
    m.h.dienst_fehler = "Push fehlgeschlagen"
    m.schritt(lage(g()), T)
    await bis(lambda: "Push" in m.sp.eine("SELECT an FROM meldung")["an"])
    m.schritt(lage(g()), T + 1900)
    assert '"fehlt"' in m.sp.eine("SELECT an FROM meldung")["an"]


async def test_nur_handys(m):
    with pytest.raises(PermissionError):
        await m.k.verb.ha.leitung.frage("call_service", domain="light", service="turn_on", service_data={})
    for s in ("persistent_notification", "mobile_app_x; light", "alexa"):
        with pytest.raises(PermissionError):
            await m.k.verb.ha.sende(s, {})
    with pytest.raises(PermissionError):
        await m.k.verb.ha.leitung.frage("call_service", domain="notify", service="mobile_app_x", service_data={}, target={"entity_id": "all"})
    assert [x["dienst"] for x in (await m.c.ruf("melden/handys"))["handys"]] == ["mobile_app_iphone_von_joerg", "mobile_app_pixel_9"]
    await m.c.ruf("melden/empfaenger", {"dienst": "persistent_notification", "adresse": ""}, status=400)


async def test_ohne_admin_keine_knoepfe(an, h):  # noqa: F811
    from .ha import SCHLUESSEL
    h.admin = False
    await an.ruf("verbindungen/ha", {"adresse": h.adresse, "schluessel": SCHLUESSEL})
    await bis(lambda: an.k.verb.ha.gut and an.k.verb.ha.leitung)
    assert not an.k.verb.ha.knoepfe
    await an.ruf("melden/empfaenger", {"dienst": "mobile_app_pixel_9", "adresse": ""})
    await an.k.meldestelle._an_handy(an.k.meldestelle.empfaenger()[0], "a", "b", 3, "gefahr", 7)
    assert "actions" not in h.post[0][1]["data"]


async def test_kritisch(m):
    i = m.empfaenger()[0]["id"]
    await m.c.ruf(f"melden/empfaenger/{i}", {"kritisch": 1}, "PUT")
    for st, k in ((2, False), (3, True)):
        await m._an_handy(m.empfaenger()[0], "a", "b", st, "gefahr", 7)
        assert ("critical" in json.dumps(m.h.post[-1][1])) is k
    for d in ({"ab": 5}, {"dienst": 1}, {"an": "ja"}):
        await m.c.ruf(f"melden/empfaenger/{i}", d, "PUT", 400)


async def test_dwd_faellt_aus(m):
    m.schritt(lage(zeit=T, fehler="weg"), T + 3600)
    assert not m.texte()
    m.schritt(lage(zeit=T, fehler="weg"), T + 7300)
    m.schritt(lage(zeit=T, fehler="weg"), T + 7320)
    assert [t[0] for t in m.texte()] == ["ausfall"]


# ---- Tablet, Probealarm, Rechte, Updates
async def test_alarm_und_rechte(m, aiohttp_client):
    j = time.time()
    m.schritt(lage(g(3, 0.5, 2, von=j)), j)
    a = (await m.c.ruf("stand"))["alarm"]
    assert a["stufe"] == 3 and a["titel"] == "Sturmböen"
    i = (await m.c.ruf("benutzer", {"name": "Flur", "rolle": "tablet"}))["id"]
    code = (await m.c.ruf(f"benutzer/{i}/code", {}))["code"]
    m.c.session.cookie_jar.clear()
    await m.c.ruf("koppeln", {"code": code})
    await m.c.ruf("melden", status=403)
    await m.c.ruf("melden/probe", {"stufe": 3}, status=403)
    await m.c.ruf("melden/verstanden", {"nr": a["nr"]})
    assert (await m.c.ruf("stand"))["alarm"] is None
    m.schritt(lage(g(4, 0.5, 2, von=j)), j + 20)
    assert m.alarm()["stufe"] == 4


async def test_probealarm(m):
    r = await m.c.ruf("melden/probe", {"stufe": 1})
    assert r["handys"][0]["ok"] is None and not r["tablet"]
    r = await m.c.ruf("melden/probe", {"stufe": 4})
    assert r["handys"][0]["ok"] and r["tablet"] and m.alarm()["probe"] and "Probe" in m.h.post[-1][1]["title"]
    await m.c.ruf("melden/verstanden", {"nr": 0})
    assert m.alarm() is None and not m.texte()
    await m.c.ruf("melden/probe", {"stufe": 9}, status=400)


async def test_update_wartet_bei_warnung(m, monkeypatch):
    los = []
    monkeypatch.setattr(m.k.updates, "darf_von_selbst", lambda: "0.9.9")
    monkeypatch.setattr(m.k.updates, "installieren", lambda v, *a: los.append(v))

    async def nichts(*a):
        return {}
    monkeypatch.setattr(m.k.updates, "pruefen", nichts)
    j = time.time()
    m.schritt(lage(g(2, 1, 2, von=j)), j)
    x = dt.datetime(2027, 1, 1, 3, 0)
    m.sp.setze("update.geprueft", j)
    await m.k.updates.takt(x)
    await m.k.updates.takt(x + dt.timedelta(minutes=1))
    assert not los
    m.schritt(lage(), j + 400)
    await m.k.updates.takt(x + dt.timedelta(minutes=9))
    await m.k.updates.takt(x + dt.timedelta(minutes=10))
    assert los == ["0.9.9"]


async def test_bericht_nennt_kein_handy(m):
    await m.c.ruf("melden/erinnerungen", {"text": "Omas Fenster schließen", "art": "sturm"})
    m.schritt(lage(g(), werte={"boeen": {"wert": 90, "art": "eigen"}}), T)
    for p in ("ankommen", "spaet", "doppelt", "ruhe", "erinnerung", "viele", "tablet", "verstanden"):
        r = await m.c.ruf("pruefung", {"punkt": "melden." + p, "mess": {}})
        t = json.dumps(r, ensure_ascii=False)
        assert "Pixel" not in t and "Omas" not in t and "abgebrochen (" not in t, t


async def test_ganzer_weg(m, n):  # noqa: F811
    await dwd_an(m.c)
    m.k.waechter.schritt()
    r = await m.c.ruf("melden")
    assert r["letzte"] and not r["leise"] and r["ha"]["knoepfe"] and r["empfaenger"][0]["name"] == "Pixel 9"
    m.k.waechter.schritt()
    assert len((await m.c.ruf("melden"))["letzte"]) == len(r["letzte"])
    with pytest.raises(Stoerung):
        await m.test(999)
    assert PW
