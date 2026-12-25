import asyncio
import json
import re
import shutil
import time

import pytest

from starter import sicherung
from swserver.kern.speicher import SCHRITTE, Speicher
from swserver.pruefung import check
from werkzeuge import paket as wz

from .conftest import PW


# ---- Anmeldung und Rechte
async def test_ohne_anmeldung_kommt_niemand_an_daten(c):
    frei = {"/api/gesund", "/api/stand", "/api/einrichten", "/api/anmelden", "/api/koppeln", "/api/abmelden"}
    n = 0
    for r in c.app.router.routes():
        p = r.resource.canonical
        if not p.startswith("/api/") or p in frei or r.method == "HEAD":
            continue
        weg = p.replace("{i}", "1").replace("{tat}", "x").replace("{art}", "ha").replace("{modul}", "wetter").replace("{platz}", "regen").replace("{p}", "antrieb")
        for tat in (["pruefen", "installieren", "ueberspringen", "zurueck", "gesehen"] if "updates/{tat" in p else ["antworten", "schliessen"] if "tickets/{i}/{tat" in p else [""]):
            a = await c.request(r.method, re.sub(r"/x$", "/" + tat, weg) if tat else weg, json={})
            assert a.status == 401, (r.method, weg, tat, a.status)
            n += 1
    assert n >= 70


async def test_einrichten_nur_mit_code_und_nur_einmal(c):
    code = c.k.benutzer.einrichtungs_code()
    falsch = f"{(int(code) + 1) % 10**6:06d}"
    await c.ruf("einrichten", {"code": falsch, "name": "Chef", "passwort": PW}, status=400)
    await c.ruf("einrichten", {"code": code, "name": "Chef", "passwort": "kurz"}, status=400)
    await c.ruf("einrichten", {"code": f"{code[:3]} {code[3:]}", "name": "Chef", "passwort": PW})
    assert (await c.ruf("stand"))["wer"]["rolle"] == "admin"
    assert c.k.sp.wert("einrichtungs_code") is None
    await c.ruf("einrichten", {"code": code, "name": "Zwei", "passwort": PW}, status=400)


async def test_code_raten_wird_gebremst(c):
    code = c.k.benutzer.einrichtungs_code()
    for i in range(5):
        await c.ruf("einrichten", {"code": f"{(int(code) + 1 + i) % 10**6:06d}", "name": "Chef", "passwort": PW}, status=400)
    j = await c.ruf("einrichten", {"code": code, "name": "Chef", "passwort": PW}, status=400)
    assert "15 Minuten" in j["fehler"]


async def test_passwort_raten_wird_gebremst(an):
    await an.ruf("abmelden", {})
    for _ in range(5):
        await an.ruf("anmelden", {"name": "chef test", "passwort": "falsch"}, status=400)
    assert "15 Minuten" in (await an.ruf("anmelden", {"name": "Chef Test", "passwort": PW}, status=400))["fehler"]


async def test_rollen(an, aiohttp_client):
    await an.ruf("benutzer", {"name": "Mia", "rolle": "familie", "passwort": PW})
    t = (await an.ruf("benutzer", {"name": "Flur", "rolle": "tablet"}))["id"]
    code = (await an.ruf(f"benutzer/{t}/code", {}))["code"]
    await an.ruf("abmelden", {})
    await an.ruf("anmelden", {"name": "mia", "passwort": PW})
    await an.ruf("updates")
    for weg, art in (("benutzer", "GET"), ("sicherungen", "GET"), ("einstellungen", "PUT"), ("updates/installieren", "POST"), ("updates/zurueck", "POST"), ("tickets", "DELETE")):
        await an.ruf(weg, {} if art != "GET" else None, art, status=403)
    await an.ruf("abmelden", {})
    await an.ruf("koppeln", {"code": code})
    await an.ruf("uebersicht")
    for weg in ("updates", "tickets", "protokoll", "einstellungen", "pruefung"):
        await an.ruf(weg, status=403)
    await an.ruf("abmelden", {})
    await an.ruf("koppeln", {"code": code}, status=400)      # jeder Code gilt nur einmal


async def test_letzter_admin_bleibt_und_passwort_meldet_andere_ab(an):
    i = (await an.ruf("stand"))["wer"]["id"]
    await an.ruf(f"benutzer/{i}", {}, "DELETE", status=400)
    zweite = an.k.benutzer.melde_an("Chef Test", PW, "x")
    await an.ruf(f"benutzer/{i}/passwort", {"bisher": "falsch", "passwort": "noch ein Passwort"}, status=400)
    await an.ruf(f"benutzer/{i}/passwort", {"bisher": PW, "passwort": "noch ein Passwort"})
    assert an.k.benutzer.wer(zweite) is None
    await an.ruf("uebersicht")


async def test_fremde_seite_wird_abgewiesen(an):
    for kopf in ({"Origin": "http://boese.example"}, {"Sec-Fetch-Site": "cross-site"}):
        r = await an.post("/api/sicherungen", json={}, headers=kopf)
        assert r.status == 403
    r = await an.post("/api/sicherungen", data="{}", headers={"content-type": "text/plain"})
    assert r.status == 400
    assert (await an.get("/api/live", headers={"Origin": "http://boese.example"})).status == 403


async def test_geheimnisse_stehen_nicht_im_klartext(an):
    roh = b"".join(p.read_bytes() for p in an.k.daten.glob("strom-waerme.db*"))
    assert PW.encode() not in roh
    assert an.session.cookie_jar.filter_cookies(an.make_url("/"))["sw_sitzung"].value.encode() not in roh


async def test_check_seite_laesst_sich_neu_laden(c):
    a = await c.get("/check/energie.melden")
    assert a.status == 200 and "text/html" in a.headers["Content-Type"]
    assert (await c.get("/a/gibtsnicht.js")).status == 404


async def test_seite_und_kopfzeilen(c):
    r = await c.get("/tickets/3")
    assert r.status == 200 and "<sw-app>" in await r.text() and "default-src 'none'" in r.headers["Content-Security-Policy"]
    for p in ("/../VERSION", "/%2e%2e/VERSION", "/..%2f..%2fVERSION", "/a/../../../VERSION"):
        assert "0.1.0" != (await (await c.get(p)).text()).strip()
    assert (await c.get("/api/gibtsnicht")).status == 404


# ---- Einstellungen, Sicherungen, Datenbank
async def test_einstellungen(an):
    j = await an.ruf("einstellungen", {"update_zeit": "04:15", "suchen": False}, "PUT")
    assert j["einstellungen"]["update_zeit"] == "04:15"
    for d in ({"update_zeit": "25:00"}, {"suchen": "ja"}, {"gibtsnicht": 1}, {"zeitzone": "Mond"}, {"suchen": True, "kanal": "alpha"}):
        await an.ruf("einstellungen", d, "PUT", status=400)
    assert an.k.e["suchen"] is False
    assert [p for p in (await an.ruf("protokoll"))["eintraege"] if "Uhrzeit für Updates: 04:15" in p["text"]]


async def test_sicherung_ist_lesbar_und_vollstaendig(an):
    n = (await an.ruf("sicherungen", {}))["name"]
    p = an.k.daten / "sicherungen" / n
    assert sicherung.pruefe_datei(p) and p.stat().st_mode & 0o077 == 0
    assert Speicher(shutil.copy(p, p.with_name("kopie.db"))).eine("SELECT COUNT(*) n FROM benutzer")["n"] == 1
    p.write_bytes(b"x" * 5000)
    assert not sicherung.pruefe_datei(p)
    await an.ruf("sicherungen/einspielen", {"name": "../../etc/passwd"}, status=400)


def test_alte_sicherungen_verschwinden(tmp_path):
    for i in range(20):
        (tmp_path / f"202701{i + 1:02d}-024500_nacht_0.1.0.db").touch()
    (tmp_path / "20260101-000000_update_0.1.0.db").touch()
    sicherung.raeume_auf(tmp_path)
    l = sicherung.liste(tmp_path)
    assert len([x for x in l if x["art"] == "nacht"]) == 14 and l[0]["name"].startswith("20270120") and any(x["art"] == "update" for x in l)


def test_datenbank_von_neuerer_version_wird_nicht_angefasst(tmp_path):
    s = Speicher(tmp_path / "x.db")
    s.tu(f"PRAGMA user_version={len(SCHRITTE) + 1}")
    s.close()
    with pytest.raises(RuntimeError):
        Speicher(tmp_path / "x.db")


# ---- Update-Center
def lege_bereit(gegen, tmp_path, privat, version="0.1.1", kanal="beta", neu=None, **x):
    q = tmp_path / "quelle"
    shutil.rmtree(q, ignore_errors=True)
    for i in ("swserver", "starter", "oberflaeche/fertig"):
        shutil.copytree(wz.WURZEL / i, q / i, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(wz.WURZEL / "LICENSE", q)
    shutil.copy(wz.WURZEL / "requirements.txt", q)
    (q / "VERSION").write_text(version)
    p = wz.baue(tmp_path / "dist", q)
    h = wz.kanal(kanal, p, privat, neu or [{"art": "behoben", "titel": "Etwas", "text": "Geht wieder."}], gegen.url + "/kanal", **x)
    gegen.dateien[f"/kanal/{kanal}.json"] = json.dumps(h).encode()
    gegen.dateien[f"/kanal/v{version}/{p.name}"] = p.read_bytes()
    return h, p


async def test_update_wird_gefunden_und_geladen(an, gegen, tmp_path, schluessel):
    lege_bereit(gegen, tmp_path, schluessel["beta"])
    s = await an.ruf("updates/pruefen", {})
    assert s["neu"]["version"] == "0.1.1" and s["neu"]["art"] == "korrektur" and not s["fehler"]
    assert (an.k.daten / "pakete/0.1.1.tar.gz").is_file()
    await an.ruf("updates/ueberspringen", {"version": "0.1.1"})
    assert (await an.ruf("updates"))["neu"]["uebersprungen"] and not (await an.ruf("stand"))["update"]


async def test_gefaelschte_updates_werden_abgelehnt(an, gegen, tmp_path, schluessel):
    async def grund():
        s = await an.ruf("updates/pruefen", {})
        assert s["neu"] is None and not list((an.k.daten / "pakete").glob("*")) if (an.k.daten / "pakete").exists() else True
        return s["fehler"]
    lege_bereit(gegen, tmp_path, wz.neues_paar()[0])                              # fremder Schlüssel
    assert "Unterschrift" in await grund()
    lege_bereit(gegen, tmp_path, schluessel["stabil"])                            # Schlüssel vom falschen Kanal
    assert "Unterschrift" in await grund()
    h, _ = lege_bereit(gegen, tmp_path, schluessel["beta"])                       # Text nachträglich geändert
    gegen.dateien["/kanal/beta.json"] = json.dumps({**h, "daten": h["daten"].replace("0.1.1", "0.1.2")}).encode()
    assert "Unterschrift" in await grund()
    h, p = lege_bereit(gegen, tmp_path, schluessel["beta"])                       # Paket ausgetauscht
    gegen.dateien[f"/kanal/v0.1.1/{p.name}"] = p.read_bytes()[:-9] + b"123456789"
    assert "beschädigt" in await grund()
    h, p = lege_bereit(gegen, tmp_path, schluessel["stabil"], kanal="stabil")     # Stabil-Datei im Beta-Kanal
    gegen.dateien["/kanal/beta.json"] = gegen.dateien["/kanal/stabil.json"]
    assert "anderen Kanal" in await grund()
    lege_bereit(gegen, tmp_path, schluessel["beta"], "0.0.9")                     # ältere Version
    assert (await an.ruf("updates/pruefen", {}))["neu"] is None


async def test_nur_korrekturen_gehen_von_selbst(an, gegen, tmp_path, schluessel):
    lege_bereit(gegen, tmp_path, schluessel["beta"], "0.1.1")
    await an.ruf("updates/pruefen", {})
    assert an.k.updates.darf_von_selbst() == "0.1.1"
    an.k.e.setze({"korrekturen_auto": False})
    assert an.k.updates.darf_von_selbst() == ""
    lege_bereit(gegen, tmp_path, schluessel["beta"], "0.2.0", neu=[{"art": "neu", "titel": "Großes", "text": ""}])
    await an.ruf("updates/pruefen", {})
    assert an.k.updates.darf_von_selbst() == ""
    lege_bereit(gegen, tmp_path, schluessel["beta"], "0.2.1", neu=[{"art": "sicherheit", "titel": "Lücke", "text": ""}])
    await an.ruf("updates/pruefen", {})
    assert an.k.updates.darf_von_selbst() == "0.2.1"
    lege_bereit(gegen, tmp_path, schluessel["beta"], "0.2.2", neu=[{"art": "sicherheit", "titel": "Lücke", "text": ""}], basis=99)
    s = await an.ruf("updates/pruefen", {})
    assert "Installations-Skript" in s["neu"]["hinweis"] and an.k.updates.darf_von_selbst() == ""


async def test_update_datei_von_hand(an, gegen, tmp_path, schluessel):
    h, p = lege_bereit(gegen, tmp_path, schluessel["beta"])
    f = tmp_path / "x.swupdate"
    wz.update_datei(h, p, f)
    r = await an.post("/api/updates/datei", data=f.read_bytes())
    assert r.status == 200 and (await r.json())["neu"]["version"] == "0.1.1"
    for boese in (b"kein zip", b""):
        assert (await an.post("/api/updates/datei", data=boese)).status == 400


# ---- Fehler-Check
async def test_jeder_punkt_prueft_wirklich(an):
    k = (await an.ruf("pruefung"))["gruppen"]
    ids = [p["id"] for g in k for p in g["punkte"]]
    assert len(ids) == 41 and set(ids) == set(check.PUNKTE)
    for i in [*ids, "alles"]:
        j = await an.ruf("pruefung", {"punkt": i, "mess": {}})
        assert j["ergebnis"]["ergebnis"] in check.ERGEBNIS and (j["ergebnis"]["kette"] or i == "alles")
        assert all("abgebrochen" not in g["text"] for g in j["ergebnis"]["kette"]), j
    await an.ruf("pruefung", {"punkt": "gibts.nicht"}, status=404)


@pytest.mark.parametrize("punkt,mess,erwartet", [
    ("anzeige.langsam", {"bilder": 14, "glas": "klar", "ping": 9}, "einstellung"),
    ("anzeige.langsam", {"bilder": 14, "glas": "dicht", "ping": 9}, "geraet"),
    ("anzeige.langsam", {"bilder": 60, "glas": "klar", "ping": 9}, "nichts"),
    ("anzeige.text", {"abgeschnitten": ["Zu lang"], "breite": 390}, "programm"),
    ("anzeige.text", {"abgeschnitten": [], "breite": 390}, "nichts"),
    ("anzeige.knopf", {"tipp": {"ziel": "Speichern", "knopf": True, "gesperrt": False, "wirkung": False, "antwort": 0}}, "programm"),
    ("anzeige.knopf", {"tipp": {"ziel": "Speichern", "knopf": True, "gesperrt": True, "wirkung": False}}, "einstellung"),
    ("anzeige.knopf", {"tipp": {"ziel": "Rand", "knopf": False}}, "geraet"),
    ("anzeige.alt", {"live": False, "ping": 9}, "geraet"),
    ("anzeige.alt", {"live": True, "ping": 9, "version": "0.0.1"}, "geraet"),
    ("anzeige.laedt", {"ping": 9, "laden": 300, "fehler": ["x is undefined"]}, "programm"),
])
async def test_ergebnis_passt_zur_ursache(an, punkt, mess, erwartet):
    j = await an.ruf("pruefung", {"punkt": punkt, "mess": mess})
    assert j["ergebnis"]["ergebnis"] == erwartet, j["ergebnis"]


async def test_check_findet_echte_stoerungen(an, gegen, tmp_path, schluessel):
    j = await an.ruf("pruefung", {"punkt": "server.suche"})
    assert j["ergebnis"]["ergebnis"] == "einstellung" and "Kanal" in j["ergebnis"]["text"]
    lege_bereit(gegen, tmp_path, schluessel["beta"])
    assert (await an.ruf("pruefung", {"punkt": "server.suche"}))["ergebnis"]["ergebnis"] == "nichts"
    an.k.updates.basis = "http://127.0.0.1:9"
    assert (await an.ruf("pruefung", {"punkt": "server.suche"}))["ergebnis"]["ergebnis"] == "geraet"
    for _ in range(5):
        an.k.benutzer.bremse.daneben("n:mia")
    assert (await an.ruf("pruefung", {"punkt": "server.anmeldung"}))["ergebnis"]["ergebnis"] == "einstellung"


async def test_bericht_ist_anonym_und_kurz_genug(an):
    await an.ruf("benutzer", {"name": "Mia", "rolle": "familie", "passwort": PW})
    for i in range(300):
        an.k.p.schreib("Mia", "update", f"Mia war hier {i} 192.168.1.7 mia@example.org {an.k.daten} " + "x" * 900)
    b = (await an.ruf("pruefung", {"punkt": "anzeige.laedt", "mess": {"fehler": ["Chef Test, 10.0.0.4"], "geheim": "nein"}}))["bericht"]
    t = json.dumps(b, ensure_ascii=False)
    for x in ("Mia", "Chef", "192.168", "10.0.0.4", "example.org", str(an.k.daten), "geheim", PW):
        assert x not in t, x
    assert len(t) <= check.MAX_ZEICHEN and b["nummer"].startswith("FC-")


async def test_check_aendert_nichts(an):
    vorher = an.k.sp.alle("SELECT * FROM einstellung WHERE name LIKE 'e.%'"), an.k.sp.alle("SELECT * FROM benutzer"), an.k.sp.alle("SELECT * FROM protokoll")
    for i in check.PUNKTE:
        await an.ruf("pruefung", {"punkt": i})
    assert vorher == (an.k.sp.alle("SELECT * FROM einstellung WHERE name LIKE 'e.%'"), an.k.sp.alle("SELECT * FROM benutzer"), an.k.sp.alle("SELECT * FROM protokoll"))


# ---- Tickets
async def test_ticket_geht_anonym_raus_und_antwort_kommt(an, gegen):
    b = (await an.ruf("pruefung", {"punkt": "anzeige.laedt"}))["bericht"]
    assert an.k.sp.wert("ticket.ausweis") is None                                  # Nummer erst beim ersten Ticket
    nr = (await an.ruf("tickets", {"art": "fehler", "betreff": "Seite leer", "text": "Seit gestern.", "bericht": b["nummer"]}))["nr"]
    weg, d = gegen.anfragen[-1]
    assert weg == "/v1/server/tickets/new" and d["bericht"]["nummer"] == b["nummer"] and set(d) == {"inst", "secret", "text", "image", "nonce", "subject", "cat", "version", "laeuft", "bericht"}
    assert "Chef" not in json.dumps(d)
    gegen.antwort["/v1/server/tickets/poll"] = (200, {"ok": True, "now": 5, "tickets": [{"id": "a1b2c3d4e5", "status": "geloest", "fixed": "0.1.1", "msgs": [{"n": 2, "who": "dev", "text": "Behoben.", "ts": int(time.time())}]}]})
    await an.k.worker.abholen(True)
    an.k.worker.letzter_abruf = 0
    await an.k.worker.abholen(True)                                                # zweimal geholt, einmal gezeigt
    t = (await an.ruf(f"tickets/{nr}"))["ticket"]
    assert t["behoben"] == "0.1.1" and [m["text"] for m in t["nachrichten"]] == ["Seit gestern.", "Behoben."]


async def test_ohne_worker_geht_nichts_verloren(an, gegen):
    gegen.antwort["/v1/server/tickets/new"] = (404, {"ok": False, "error": "unbekannt"})
    nr = (await an.ruf("tickets", {"art": "frage", "betreff": "Geht das?", "text": "Hallo"}))["nr"]
    t = (await an.ruf(f"tickets/{nr}"))["ticket"]
    assert t["status"] == "wartet_versand" and t["fehler"] and t["nachrichten"][0]["offen"]
    erster = gegen.anfragen[-1][1]["nonce"]
    del gegen.antwort["/v1/server/tickets/new"]
    await an.k.worker.sende_offene()
    assert gegen.anfragen[-1][1]["nonce"] == erster                                # der Worker erkennt eine Wiederholung
    t = (await an.ruf(f"tickets/{nr}"))["ticket"]
    assert t["status"] == "offen" and not t["fehler"] and not t["nachrichten"][0]["offen"]


async def test_loeschen_erst_beim_entwickler(an, gegen):
    await an.ruf("tickets", {"art": "frage", "betreff": "Geht das?", "text": "Hallo"})
    gegen.antwort["/v1/server/tickets/forget"] = (500, {})
    await an.ruf("tickets", None, "DELETE", status=400)
    assert (await an.ruf("tickets"))["tickets"]
    del gegen.antwort["/v1/server/tickets/forget"]
    await an.ruf("tickets", None, "DELETE")
    assert not (await an.ruf("tickets"))["tickets"] and an.k.sp.wert("ticket.ausweis") is None


async def test_ohne_zustimmung_wird_nichts_gemeldet(an, gegen):
    await an.k.worker.takt()
    assert not gegen.anfragen
    await an.ruf("einstellungen", {"melden": True}, "PUT")
    await an.k.worker.takt()
    await an.k.worker.takt()
    assert [w for w, _ in gegen.anfragen] == ["/v1/server/stand"]
    nr = gegen.anfragen[0][1]["nr"]
    await an.ruf("einstellungen", {"melden": False}, "PUT")
    await asyncio.sleep(0.1)
    assert gegen.anfragen[-1] == ("/v1/server/vergiss", {"nr": nr})


async def test_live_verbindung(an):
    ws = await an.ws_connect("/api/live")
    assert (await ws.receive_json())["version"] == "0.1.0"
    await an.ruf("einstellungen", {"suchen": False}, "PUT")
    assert (await ws.receive_json(timeout=2)) == {"neu": "einstellungen"}
    await ws.close()


def test_falsches_secret_wird_verstaendlich_gemeldet():
    b, s, x = wz.neues_paar(), wz.neues_paar(), wz.neues_paar()
    offen = {"beta": b[1], "stabil": s[1]}
    wz.pruefe_geheim("beta", b[0] + "\n", offen)
    for falsch, wort in (("", "leer"), (b[1], "öffentlicher"), (s[0], "anderen Kanals"), ("pbcopy < beta.txt", "kein Schlüssel"), (x[0], x[1])):
        with pytest.raises(SystemExit) as err:
            wz.pruefe_geheim("beta", falsch, offen)
        assert wort in str(err.value) and (not falsch or falsch == b[1] or falsch not in str(err.value))
