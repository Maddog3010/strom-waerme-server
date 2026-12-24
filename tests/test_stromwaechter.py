import datetime as dt
import json

import pytest

from swserver.module import stromwaechter as sw
from swserver.module.energie import FELDER
from swserver.verbindungen.dienst import Stoerung

from .test_verbindungen import bis, h, mit_ha  # noqa: F401

ORT = {"id": "x", "plz": "97070", "name": "Würzburg", "lat": 49.79, "lon": 9.93}


class Zeit:
    """Ein Tag im Zeitraffer: Der Wächter schaut jede Minute hin."""

    def __init__(self, c):
        self.c, self.k, self.w = c, c.k, c.k.stromwaechter
        self.j = {"netz": 300.0, "solar": 2000.0, "reserve": False, "speicher": False, "speicher_da": True, "hat_solar": True}
        self.t = self.um(2027, 6, 15, 9)

    def um(self, *a):
        return dt.datetime(*a, tzinfo=self.k.e.zone).timestamp()

    def lauf(self, minuten, **x):
        self.j.update(x)
        for _ in range(minuten):
            self.t += 60
            self.k.energie.jetzt = {**self.j, "zeit": self.t}
            self.w.schritt(self.t)
        return self.texte()

    def texte(self):
        return [(m["titel"], m["text"]) for m in self.k.sp.alle("SELECT * FROM meldung ORDER BY id")]


@pytest.fixture
async def z(mit_ha, monkeypatch):  # noqa: F811
    await mit_ha.ruf("melden/empfaenger", {"dienst": "mobile_app_pixel_9", "adresse": "http://sw.local:8099"})
    await mit_ha.ruf("einstellungen", {"m_leise": False, "m_ruhe_an": False}, "PUT")
    k = mit_ha.k
    monkeypatch.setattr(type(k.verb), "ort", property(lambda s: ORT))
    platz = {"zaehler": {"dienst": "fronius", "geraet": None}, "solar": {"dienst": "fronius", "geraet": None}, "speicher": {"dienst": None, "geraet": None}}
    monkeypatch.setattr(k.energie, "_platz", platz.get)
    x = Zeit(mit_ha)
    x.h, x.platz, x.mp = mit_ha.h, platz, monkeypatch
    return x


# ---- Anlage liefert nichts
async def test_anlage_liefert_nichts(z):
    assert z.lauf(60) == []
    assert z.lauf(115, solar=0.0) == []
    t = z.lauf(10)
    assert t == [("Die Solaranlage liefert nichts", "Es ist seit zwei Stunden hell, aber vom Dach kommt nichts. Sieh nach dem Wechselrichter und den Sicherungen.")]
    assert len(z.lauf(120)) == 1                                            # einmal genügt
    await bis(lambda: z.h.post)
    d = z.h.post[0][1]["data"]
    assert d["url"] == "http://sw.local:8099/energie" and "actions" not in d and d["channel"] == "Strom und Wärme"
    assert z.w.lage()[0]["art"] == "anlage"
    z.lauf(30, solar=900.0)
    assert not z.w.lage()
    assert len(z.lauf(130, solar=0.0)) == 2                                 # am Nachmittag noch einmal: ein neuer Fall


async def test_nachts_und_bei_dichten_wolken_bleibt_es_still(z):
    z.t = z.um(2027, 6, 15, 22)
    assert z.lauf(8 * 60, solar=0.0) == []                                  # bis 6 Uhr
    z.t = z.um(2026, 12, 24, 10)
    assert z.lauf(240) == []                                                # flache Sonne, Wetter unbekannt

    class D:
        stunden = [{"zeit": z.t, "wolken": 20, "temp": -2}]
    z.k.verb.laufend["dwd"] = D()
    z.t = z.um(2026, 12, 25, 10, 30)
    t = z.lauf(180)
    assert len(t) == 1 and "Schnee" in t[0][1]
    del z.k.verb.laufend["dwd"]


# ---- Strom übrig
async def test_strom_uebrig(z):
    assert z.lauf(60, netz=-3000.0) == []                                   # ab Werk aus
    await z.c.ruf("einstellungen", {"s_uebrig": True, "s_uebrig_watt": 2000, "s_uebrig_text": "Jetzt waschen."}, "PUT")
    z.lauf(20, netz=200.0)
    assert z.lauf(6, netz=-3000.0) == []                                    # der Schnitt aus zehn Minuten zählt
    assert z.lauf(4) == [("Strom übrig", "Gerade sind 2,0 kW übrig. Jetzt waschen.")]
    z.lauf(20, netz=500.0)                                                  # eine Wolke
    assert len(z.lauf(40, netz=-3000.0)) == 1
    z.lauf(90, netz=500.0)
    assert len(z.lauf(30, netz=-2500.0)) == 2
    z.lauf(90, netz=500.0)
    assert len(z.lauf(30, netz=-2500.0)) == 2                               # zweimal am Tag ist genug
    z.lauf(16 * 60, netz=500.0)
    assert len(z.lauf(30, netz=-2500.0)) == 3


# ---- Ungewöhnlicher Verbrauch
def verlauf(z, tage, w=.1, heute=.1, wer=0.0):
    k, ende = z.k, int(z.t // 900 * 900)
    for d in range(tage + 1):
        for v in range(12):
            t = int((dt.datetime.fromtimestamp(ende, k.e.zone) - dt.timedelta(days=d)).timestamp()) - (v + 1) * 900
            last = heute if d == 0 else w
            k.sp.tu(f"INSERT OR REPLACE INTO energie(zeit,{','.join(FELDER)},sek,art) VALUES({','.join('?' * 13)})", t, *(last if f in ("last", "netz", "bezug") else 0 for f in FELDER), 900, 0)
            if d == 0 and wer:
                k.sp.tu("INSERT OR REPLACE INTO verbrauch(zeit, wer, kwh) VALUES(?,1,?)", t, wer)


async def test_ungewoehnlicher_verbrauch(z):
    await z.c.ruf("einstellungen", {"s_mehr": True}, "PUT")
    verlauf(z, 10, .1, .3)                                                  # 400 W sonst, heute 1200 W
    assert z.lauf(1) == [("Ungewöhnlich viel Verbrauch", "Seit drei Stunden braucht das Haus 800 Watt mehr als sonst um diese Zeit. Läuft noch etwas?")]
    m = z.k.sp.eine("SELECT weil FROM meldung")["weil"]
    assert m == "1,2 kW statt sonst 400 Watt, ohne Geräte mit eigener Messung"
    assert len(z.lauf(10)) == 1


async def test_auto_laden_ist_nicht_ungewoehnlich(z):
    await z.c.ruf("einstellungen", {"s_mehr": True}, "PUT")
    verlauf(z, 10, .1, 2.85, wer=2.75)
    assert z.lauf(1) == [] and z.w.vergleich(z.t)["plus"] == pytest.approx(0, abs=1)


async def test_vergleich_braucht_sieben_tage(z):
    await z.c.ruf("einstellungen", {"s_mehr": True}, "PUT")
    verlauf(z, 6, .1, .9)
    assert z.lauf(1) == [] and z.w.zeige()["tage"] == 6
    verlauf(z, 8, .1, .9)
    z.k.sp.tu("DELETE FROM energie WHERE zeit>=? AND zeit<?", int(z.t) - 7200, int(z.t) - 5400)        # Lücke heute: kein Urteil
    assert z.w.vergleich(z.t)["plus"] is None


async def test_ein_kurzer_ausschlag_zaehlt_nicht(z):
    await z.c.ruf("einstellungen", {"s_mehr": True}, "PUT")
    verlauf(z, 10, .1, .1)
    z.k.sp.tu("UPDATE energie SET last=2 WHERE zeit>=?", int(z.t) - 3600)       # nur die letzte Stunde hoch
    assert z.lauf(1) == []


# ---- Quellen
async def test_zaehler_antwortet_nicht(z):
    assert z.lauf(59, netz=None, solar=None) == []
    assert z.lauf(3) == [("Fronius antwortet nicht", "Seit einer Stunde kommen keine Werte von Fronius. Solange fehlt der Verbrauch.")]
    assert len(z.lauf(300)) == 1
    z.lauf(5, netz=100.0, solar=1500.0)
    assert not z.w.lage() and len(z.lauf(62, netz=None, solar=None)) == 2


async def test_nachts_darf_fronius_schlafen(z):
    z.t = z.um(2026, 12, 24, 17)
    assert z.lauf(15 * 60, netz=None, solar=None) == []                     # bis 8 Uhr
    assert len(z.lauf(130)) == 1                                            # wacht er morgens nicht auf, kommt die Meldung


async def test_reserve_ueberbrueckt(z):
    assert z.lauf(170, reserve=True) == []
    assert z.lauf(15)[0][1] == "Seit drei Stunden kommen keine Werte von Fronius. Solange gilt die Reserve."


async def test_speicher_schweigt(z):
    z.platz["speicher"] = {"dienst": None, "geraet": 7}
    z.mp.setattr(z.k.verb, "geraet", lambda i: {"name": "Hyper 2000"})
    assert z.lauf(62, speicher=True, speicher_da=False) == [("Hyper 2000 antwortet nicht", "Seit einer Stunde kommen keine Werte von Hyper 2000. Der Hausverbrauch ist solange etwas ungenau.")]


# ---- Ruhe, leise, Schalter, Neustart
async def test_ruhezeit_wartet(z):
    await z.c.ruf("einstellungen", {"m_ruhe_an": True, "m_ruhe_von": "09:00", "m_ruhe_bis": "12:00"}, "PUT")
    assert z.lauf(170, solar=0.0) == [] and z.w.lage()                       # die Seite zeigt es schon
    assert len(z.lauf(15)) == 1


async def test_laut_schalten_meldet_was_gilt(z):
    await z.c.ruf("einstellungen", {"m_leise": True}, "PUT")
    z.lauf(125, solar=0.0)
    assert z.k.sp.eine("SELECT leise FROM meldung")["leise"] == 1 and not z.h.post
    await z.c.ruf("einstellungen", {"m_leise": False}, "PUT")
    z.lauf(2)
    await bis(lambda: len(z.h.post) == 1)


async def test_schalter_und_handy(z):
    await z.c.ruf("einstellungen", {"s_anlage": False}, "PUT")
    assert z.lauf(130, solar=0.0) == [] and not z.w.lage()
    await z.c.ruf("einstellungen", {"s_anlage": True}, "PUT")
    i = z.k.meldestelle.empfaenger()[0]["id"]
    await z.c.ruf(f"melden/empfaenger/{i}", {"strom": 0}, "PUT")
    z.lauf(130)
    assert not z.h.post and z.w.lage()
    for d in ({"s_uebrig_watt": 1}, {"s_uebrig_text": "x" * 81}, {"s_uebrig_text": " a  b"}, {"s_mehr_watt": "500"}, {"s_anlage": 1}):
        await z.c.ruf("einstellungen", d, "PUT", status=400)


async def test_neustart_meldet_nicht_doppelt(z):
    z.lauf(130, solar=0.0)
    z.w = sw.Stromwaechter(z.k)
    assert len(z.lauf(60)) == 1
    z.w = sw.Stromwaechter(z.k)
    z.t += 7200                                                             # der Server war zwei Stunden aus
    assert len(z.lauf(30)) == 1 and len(z.lauf(100)) == 2


async def test_ohne_ziel_wird_nachgesendet(z):
    """Auch ohne eingerichtetes Wetter kommt eine Meldung an, die Home Assistant erst nicht annahm."""
    import time
    z.h.dienst_fehler = "weg"
    z.k.meldestelle._sende("strom", 1, "Test", "Text", "", time.time() - 20)
    await bis(lambda: "abgelehnt" in z.k.sp.eine("SELECT an FROM meldung")["an"])
    z.h.dienst_fehler = ""
    z.k.meldestelle._nachversuch(time.time())
    await bis(lambda: z.h.post)


async def test_seite_und_check(z):
    z.lauf(130, solar=0.0)
    s = (await z.c.ruf("melden"))["strom"]
    assert s["anlage"] and not s["uebrig"] and s["uebrig_watt"] == 2000 and s["braucht"] == 7
    for p in ("speicher", "alt", "melden"):
        b = await z.c.ruf("pruefung", {"punkt": "energie." + p})
        assert "abgebrochen (" not in json.dumps(b["bericht"], ensure_ascii=False), b
    assert sw.stunden(3600) == "einer Stunde" and sw.stunden(9 * 3600) == "9 Stunden" and sw.stunden(3 * 86400) == "3 Tagen"
    assert Stoerung
