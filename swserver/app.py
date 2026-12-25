"""Der Server: Webseite, Schnittstelle und Takt."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import os
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp
from aiohttp import WSMsgType, web

from starter import sicherung
from starter.paket import MAX_PAKET, PaketFehler, lies_json

from .kern.benutzer import Abgelehnt, Benutzer
from .kern.einstellungen import FELDER, Einstellungen
from .kern.speicher import Protokoll, Speicher
from .kern.updates import Updates
from .module import gefahren as gf
from .module import notfall, wetter
from .module.energie import SCHRITT, Energie
from .module.markise import PLAETZE as markise_plaetze
from .module.markise import Markise
from .module.rollo import Rollos
from .module.melden import Meldestelle
from .module.plaetze import MODULE, Module
from .module.stromwaechter import Stromwaechter
from .module.uebernahme import Uebernahme
from .module.verbraucher import Verbraucher
from .pruefung import check
from .verbindungen import orte
from .verbindungen.dienst import Stoerung
from .verbindungen.verwaltung import Verwaltung
from .worker import TicketFehler, Worker

WURZEL = Path(__file__).resolve().parent.parent
LOG = logging.getLogger("stromwaerme")
COOKIE = "sw_sitzung"
KOPF = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin",
}
NAMEN = {"kanal": "Update-Kanal", "suchen": "Updates suchen", "korrekturen_auto": "Korrekturen nachts einspielen", "neues_auto": "Neue Funktionen nachts einspielen",
         "update_zeit": "Uhrzeit für Updates", "sicherung_zeit": "Uhrzeit für Sicherungen", "melden": "Version und Abstürze melden", "zeitzone": "Zeitzone",
         "w_sturm_an": "Warnung bei Sturm", "w_gewitter_an": "Warnung bei Gewitter", "w_regen_an": "Warnung bei Starkregen", "w_glaette_an": "Warnung bei Frost und Glätte", "w_hitze_an": "Warnung bei Hitze",
         "w_sturm": "Sturm ab km/h", "w_regen": "Starkregen ab mm", "w_glaette": "Frost ab °C", "w_hitze": "Hitze ab °C",
         "m_leise": "Leiser Betrieb", "m_ruhe_an": "Ruhezeit", "m_ruhe_von": "Ruhezeit von", "m_ruhe_bis": "Ruhezeit bis", "m_tablet": "Vollbild am Wandtablet ab Stufe",
         "s_anlage": "Meldung, wenn die Anlage nichts liefert", "s_quellen": "Meldung, wenn eine Quelle schweigt", "s_uebrig": "Meldung, wenn Strom übrig ist", "s_mehr": "Meldung bei ungewöhnlichem Verbrauch",
         "s_uebrig_watt": "Strom übrig ab Watt", "s_mehr_watt": "Mehrverbrauch ab Watt", "s_uebrig_text": "Text bei übrigem Strom"}


class Kern:
    """Alles, was die Teile voneinander brauchen."""

    def __init__(self, daten: Path) -> None:
        self.daten = Path(daten).resolve()
        self.version = (WURZEL / "VERSION").read_text("utf-8").strip()
        self.seit = time.time()
        self.lauf = os.environ.get("SW_LAUF", "")
        self.laeuft_auf = os.environ.get("SW_LAEUFT_AUF", "unbekannt")[:20]
        self.als_ha_app = self.laeuft_auf == "ha"
        self.sp = Speicher(self.daten / "strom-waerme.db")
        self.p, self.e, self.benutzer = Protokoll(self.sp), Einstellungen(self.sp), Benutzer(self.sp)
        self.http: aiohttp.ClientSession = None  # type: ignore[assignment]
        self.updates, self.worker = Updates(self), Worker(self)
        self.hoerer: dict[web.WebSocketResponse, int] = {}
        self.dienste_fehler: list[str] = []
        if self.als_ha_app and os.environ.get("SW_KANAL") in ("beta", "stabil"):
            self.e.setze({"kanal": os.environ["SW_KANAL"]})             # in Home Assistant entscheidet die gewählte App
        self.verb, self.module = Verwaltung(self), Module(self)
        self.waechter, self.meldestelle = wetter.Waechter(self), Meldestelle(self)
        self.energie = Energie(self)
        self.verbraucher = Verbraucher(self)
        self.uebernahme = Uebernahme(self)
        self.stromwaechter = Stromwaechter(self)
        self.markise = Markise(self)
        self.rollos = Rollos(self)
        self._werte_uhr: asyncio.TimerHandle | None = None

    def fahrbar(self, eid: str) -> bool:
        """Die einzige Erlaubnis zum Fahren. Alles, was kein Modul nutzt, bleibt gesperrt."""
        return self.markise.fahrbar(eid) or self.rollos.fahrbar(eid)

    def melde(self, was: str) -> None:
        """Allen offenen Seiten sagen, dass sich etwas geändert hat."""
        for ws in list(self.hoerer):
            if not ws.closed:
                asyncio.get_running_loop().create_task(self._schick(ws, was))

    def melde_werte(self) -> None:
        """Neue Messwerte. Viele kurz hintereinander ergeben nur eine Meldung alle zwei Sekunden."""
        if not self._werte_uhr and self.hoerer:
            def los():
                self._werte_uhr = None
                self.melde("werte")
            self._werte_uhr = asyncio.get_running_loop().call_later(2, los)

    async def _schick(self, ws: web.WebSocketResponse, was: str) -> None:
        try:
            await asyncio.wait_for(ws.send_json({"neu": was}), 5)
        except (ConnectionError, RuntimeError, asyncio.TimeoutError):
            self.hoerer.pop(ws, None)

    async def sichere(self, art: str, wer: str, weil: str = "") -> str:
        p = await asyncio.to_thread(sicherung.sichere, self.sp.pfad, self.daten / "sicherungen", art, self.version)
        self.p.schreib(wer, "sicherung", "Sicherung angelegt und geprüft", weil)
        self.melde("sicherungen")
        return p.name


laeuft: set[asyncio.Task] = set()
K = web.AppKey("kern", Kern)
r = web.RouteTableDef()


# ---------------------------------------------------------------- Schutz
def fehler(status: int, text: str) -> web.Response:
    return web.json_response({"ok": False, "fehler": text}, status=status)


def gut(**d) -> web.Response:
    return web.json_response({"ok": True, **d})


def darf(*rollen):
    def w(f):
        async def g(req: web.Request):
            b = req.get("wer")
            if not b:
                return fehler(401, "Bitte melde dich an.")
            if rollen and b["rolle"] not in rollen:
                return fehler(403, "Das darf deine Rolle nicht.")
            return await f(req)
        g.__name__ = f.__name__
        return g
    return w


admin = darf("admin")
mensch = darf("admin", "familie")


@web.middleware
async def schutz(req: web.Request, handler):
    k = req.app[K]
    if req.path.startswith("/api/"):
        if req.method not in ("GET", "HEAD") or req.path == "/api/live":
            herkunft = req.headers.get("Origin")
            if (herkunft and urlsplit(herkunft).netloc != req.host) or req.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
                return fehler(403, "Die Anfrage kommt von einer fremden Seite.")
        req["wer"] = k.benutzer.wer(req.cookies.get(COOKIE, ""))
    try:
        a = await handler(req)
    except (Abgelehnt, PaketFehler, TicketFehler, Stoerung) as err:
        a = fehler(400, str(err))
    except web.HTTPException as err:
        if not req.path.startswith("/api/"):
            raise
        a = fehler(err.status, "Das gibt es nicht." if err.status == 404 else "Die Anfrage ist ungültig.")
    except Exception:
        LOG.exception("Fehler bei %s %s", req.method, req.path)
        a = fehler(500, "Im Server ist ein Fehler aufgetreten.")
    if not a.prepared:
        for x, v in KOPF.items():
            a.headers.setdefault(x, v)
        if req.path.startswith("/api/"):
            a.headers["Cache-Control"] = "no-store"
    return a


async def daten(req: web.Request) -> dict:
    if req.content_type != "application/json":
        raise web.HTTPBadRequest
    try:
        d = await req.json()
    except (ValueError, UnicodeDecodeError) as err:
        raise web.HTTPBadRequest from err
    if not isinstance(d, dict):
        raise web.HTTPBadRequest
    return d


def text(d: dict, k: str) -> str:
    v = d.get(k, "")
    if not isinstance(v, str):
        raise web.HTTPBadRequest
    return v


def nummer(req: web.Request) -> int:
    try:
        return int(req.match_info["i"][:12])
    except ValueError as err:
        raise web.HTTPNotFound from err


def mit_sitzung(token: str) -> web.Response:
    a = gut()
    a.set_cookie(COOKIE, token, max_age=3650 * 86400, httponly=True, samesite="Strict", path="/")
    return a


# ---------------------------------------------------------------- Anmeldung
@r.get("/api/gesund")
async def gesund(req):
    k = req.app[K]
    ok = k.sp.pruefe()
    lokal = req.remote in ("127.0.0.1", "::1")
    return web.json_response({"ok": ok, "version": k.version, **({"lauf": k.lauf} if lokal else {})}, status=200 if ok else 503)


@r.get("/api/stand")
async def stand(req):
    k = req.app[K]
    d = {"eingerichtet": k.benutzer.eingerichtet, "wer": req["wer"], "version": k.version, "laeuft_auf": k.laeuft_auf}
    if req["wer"]:
        s = k.updates.stand()
        d.update(kanal=k.e["kanal"], update=bool(s["neu"] and not s["neu"]["uebersprungen"]), antworten=k.worker.ungelesen() if req["wer"]["rolle"] != "tablet" else 0, alarm=k.meldestelle.alarm())
    return gut(**d)


@r.post("/api/einrichten")
async def einrichten(req):
    k, d = req.app[K], await daten(req)
    token = k.benutzer.richte_ein(text(d, "code"), text(d, "name"), text(d, "passwort"))
    k.p.schreib(d["name"].strip(), "anmeldung", "Server eingerichtet")
    return mit_sitzung(token)


@r.post("/api/anmelden")
async def anmelden(req):
    k, d = req.app[K], await daten(req)
    token = k.benutzer.melde_an(text(d, "name"), text(d, "passwort"), req.remote or "")
    k.p.schreib(k.benutzer.wer(token)["name"], "anmeldung", "Angemeldet")
    return mit_sitzung(token)


@r.post("/api/koppeln")
async def koppeln(req):
    k, d = req.app[K], await daten(req)
    token = k.benutzer.kopple(text(d, "code"), req.remote or "")
    k.p.schreib(k.benutzer.wer(token)["name"], "anmeldung", "Tablet verbunden")
    return mit_sitzung(token)


@r.post("/api/abmelden")
async def abmelden(req):
    req.app[K].benutzer.melde_ab(req.cookies.get(COOKIE, ""))
    a = gut()
    a.del_cookie(COOKIE, path="/")
    return a


# ---------------------------------------------------------------- Benutzer
@r.get("/api/benutzer")
@admin
async def benutzer(req):
    return gut(benutzer=req.app[K].benutzer.liste())


@r.post("/api/benutzer")
@admin
async def benutzer_neu(req):
    k, d = req.app[K], await daten(req)
    i = k.benutzer.lege_an(text(d, "name"), text(d, "rolle"), text(d, "passwort"))
    k.p.schreib(req["wer"]["name"], "benutzer", f"{' '.join(d['name'].split())} angelegt")
    return gut(id=i)


@r.delete("/api/benutzer/{i}")
@admin
async def benutzer_weg(req):
    k, i = req.app[K], nummer(req)
    if i == req["wer"]["id"]:
        return fehler(400, "Dich selbst kannst du nicht löschen.")
    b = k.benutzer.loesche(i)
    k.p.schreib(req["wer"]["name"], "benutzer", f"{b['name']} gelöscht")
    return gut()


@r.post("/api/benutzer/{i}/passwort")
@mensch
async def passwort(req):
    k, d, i, wer = req.app[K], await daten(req), nummer(req), req["wer"]
    if i != wer["id"] and wer["rolle"] != "admin":
        return fehler(403, "Das darf deine Rolle nicht.")
    if not k.benutzer.bremse.frei(f"p:{wer['id']}"):
        return fehler(400, "Zu viele Versuche. Warte 15 Minuten.")
    if not k.benutzer.pruefe_passwort_von(wer["id"], text(d, "bisher")[:200]):
        k.benutzer.bremse.daneben(f"p:{wer['id']}")
        return fehler(400, "Dein eigenes Passwort stimmt nicht.")
    b = k.benutzer.neues_passwort(i, text(d, "passwort"), req.cookies.get(COOKIE, "") if i == wer["id"] else "")
    k.p.schreib(wer["name"], "benutzer", f"Neues Passwort für {b['name']}")
    return gut()


@r.post("/api/benutzer/{i}/code")
@admin
async def tablet_code(req):
    return gut(code=req.app[K].benutzer.tablet_code(nummer(req)))


# ---------------------------------------------------------------- Übersicht, Einstellungen, Protokoll
def erste_schritte(k: Kern) -> list[dict]:
    """Was nach der Installation noch fehlt. Leer, wenn alles erledigt oder ausgeblendet ist."""
    if k.sp.wert("schritte.weg"):
        return []
    l = [("wetter", "Wetter einrichten", "Dein Ort genügt", "wetter", wetter.lage(k)["bereit"]),
         ("energie", "Energie einrichten", "Dein Stromzähler genügt", "energie", k.module.zeige("energie")["bereit"]),
         ("ha", "Home Assistant verbinden", "Für Handys und eigene Sensoren", "verbindungen/ha", bool(k.sp.eine("SELECT 1 FROM verbindung WHERE art='ha'"))),
         ("handy", "Handy auswählen", "Damit dich Warnungen erreichen", "melden", bool(k.meldestelle.empfaenger())),
         ("laut", "Laut schalten", "Nach ein paar Tagen Zusehen", "melden", not k.e["m_leise"])]
    return [] if all(x[4] for x in l) else [{"id": i, "titel": t, "text": u, "ziel": z, "fertig": f} for i, t, u, z, f in l]


@r.post("/api/schritte/weg")
@admin
async def schritte_weg(req):
    await daten(req)
    req.app[K].sp.setze("schritte.weg", True)
    return gut()


@r.get("/api/uebersicht")
@darf()
async def uebersicht(req):
    k = req.app[K]
    s, p = sicherung.liste(k.daten / "sicherungen"), shutil.disk_usage(k.daten)
    belegt = sum(f.stat().st_size for o in ("programm", "sicherungen", "pakete") for f in (k.daten / o).rglob("*") if f.is_file()) + k.sp.pfad.stat().st_size
    ab = [a for a in lies_json(k.daten / "starter" / "abstuerze.json", []) or [] if time.time() - a["zeit"] < 86400]
    return gut(schritte=erste_schritte(k) if req["wer"]["rolle"] == "admin" else [], leise=k.e["m_leise"], seit=int(k.seit), version=k.version, laeuft_auf=k.laeuft_auf, abstuerze=len(ab), sicherung=s[0]["zeit"] if s else 0, belegt=belegt, frei=p.free, gesamt=p.total)


@r.get("/api/einstellungen")
@mensch
async def einstellungen(req):
    return gut(einstellungen=req.app[K].e.alle())


@r.put("/api/einstellungen")
@admin
async def einstellungen_setzen(req):
    k, d = req.app[K], await daten(req)
    try:
        neu = k.e.setze(d)
    except ValueError as err:
        return fehler(400, f"„{NAMEN.get(str(err), 'Diese Einstellung')}“ hat einen ungültigen Wert.")
    wort = lambda v: ("an" if v else "aus") if isinstance(v, bool) else {"beta": "Beta", "stabil": "Stabil"}.get(v, v)  # noqa: E731
    for n, (alt, jetzt) in neu.items():
        k.p.schreib(req["wer"]["name"], "einstellung", f"{NAMEN[n]}: {wort(jetzt)}", f"vorher {wort(alt)}")
    if "melden" in neu and not k.e["melden"]:
        k.starte(k.worker.melden_aus())
    if "kanal" in neu:
        k.sp.setze("update.neu", None)
        k.starte(k.updates.pruefen(req["wer"]["name"]))
    k.melde("einstellungen")
    if any(n.startswith(("m_", "s_")) for n in neu):
        k.melde("melden")
    if any(n.startswith("w_") for n in neu):
        k.waechter.schritt()
        k.melde("werte")
    return gut(einstellungen=k.e.alle())


@r.get("/api/protokoll")
@mensch
async def protokoll(req):
    vor = req.query.get("vor", "0")
    return gut(eintraege=req.app[K].p.lies(int(vor) if vor.isdigit() and len(vor) < 15 else 0))


# ---------------------------------------------------------------- Updates
@r.get("/api/updates")
@mensch
async def updates(req):
    return gut(**req.app[K].updates.stand())


@r.post("/api/updates/{tat:pruefen|installieren|ueberspringen|zurueck|gesehen}")
@admin
async def updates_tun(req):
    k, d, wer, tat = req.app[K], await daten(req), req["wer"]["name"], req.match_info["tat"]
    if tat == "pruefen":
        return gut(**await k.updates.pruefen(wer))
    if tat == "installieren":
        k.updates.installieren(text(d, "version"), wer)
    elif tat == "ueberspringen":
        k.updates.ueberspringen(text(d, "version"), wer)
    elif tat == "zurueck":
        k.updates.zurueck(wer)
    else:
        k.sp.setze("update.gesehen", int(time.time()))
    k.melde("updates")
    return gut(**k.updates.stand())


@r.post("/api/updates/datei")
@admin
async def updates_datei(req):
    roh = bytearray()
    async for b in req.content.iter_chunked(1 << 16):
        roh += b
        if len(roh) > MAX_PAKET + 1_000_000:
            return fehler(413, "Die Datei ist zu groß.")
    return gut(**await req.app[K].updates.aus_datei(bytes(roh), req["wer"]["name"]))


@r.get("/api/updates/fortschritt")
@mensch
async def fortschritt(req):
    return gut(fortschritt=lies_json(req.app[K].daten / "starter" / "fortschritt.json"))


# ---------------------------------------------------------------- Sicherungen
@r.get("/api/sicherungen")
@admin
async def sicherungen(req):
    return gut(sicherungen=sicherung.liste(req.app[K].daten / "sicherungen"))


@r.post("/api/sicherungen")
@admin
async def sicherung_neu(req):
    await daten(req)
    return gut(name=await req.app[K].sichere("hand", req["wer"]["name"]))


@r.post("/api/sicherungen/einspielen")
@admin
async def sicherung_einspielen(req):
    k, d = req.app[K], await daten(req)
    if text(d, "name") not in {s["name"] for s in sicherung.liste(k.daten / "sicherungen")}:
        return fehler(400, "Diese Sicherung gibt es nicht.")
    k.updates.einspielen(d["name"], req["wer"]["name"])
    return gut()


# ---------------------------------------------------------------- Verbindungen und Geräte
@r.get("/api/verbindungen")
@mensch
async def verbindungen(req):
    return gut(**req.app[K].verb.uebersicht())


@r.get("/api/orte")
@admin
async def orte_suchen(req):
    return gut(orte=await asyncio.to_thread(orte.suche, req.query.get("q", "")))


@r.put("/api/ort")
@admin
async def ort_setzen(req):
    k, d = req.app[K], await daten(req)
    if not (o := orte.ort(text(d, "ort"))):
        return fehler(400, "Bitte wähle einen Ort aus der Liste.")
    await k.verb.setze_ort(o, req["wer"]["name"])
    k.melde("verbindungen")
    return gut()


@r.post("/api/verbindungen/{art}")
@admin
async def verbinden(req):
    k, d, art, wer = req.app[K], await daten(req), req.match_info["art"], req["wer"]["name"]
    if art == "ha" and d.get("direkt") is True:
        await k.verb.verbinde_direkt(wer)
    elif art == "fronius":
        return gut(zaehler=await k.verb.verbinde_fronius(text(d, "adresse"), wer))
    elif art == "tibber":
        return gut(haeuser=await k.verb.verbinde_tibber(text(d, "schluessel"), text(d, "haus"), wer))
    elif art == "ha":
        await k.verb.verbinde_ha(text(d, "adresse"), text(d, "schluessel"), wer)
    else:
        await k.verb.verbinde_dienst(art, text(d, "ort"), wer)
    return gut()


@r.post("/api/fronius/suche")
@admin
async def fronius_suche(req):
    await daten(req)
    return gut(gefunden=await req.app[K].verb.suche_fronius(urlsplit("//" + req.host).hostname or ""))


@r.delete("/api/verbindungen/{art}")
@admin
async def trennen(req):
    await req.app[K].verb.trenne(req.match_info["art"], req["wer"]["name"])
    return gut()


@r.get("/api/ha/geraete")
@admin
async def ha_geraete(req):
    ha = req.app[K].verb.ha
    if not ha:
        return fehler(400, "Home Assistant ist noch nicht verbunden.")
    await ha.frisch()
    return gut(gruppen=ha.liste())


@r.put("/api/ha/geraete")
@admin
async def ha_waehlen(req):
    k, d, wer = req.app[K], await daten(req), req["wer"]["name"]
    dazu, weg = d.get("dazu", []), d.get("weg", [])
    if not all(isinstance(x, list) and len(x) <= 500 and all(isinstance(y, str) for y in x) for x in (dazu, weg)):
        raise web.HTTPBadRequest
    da = {g["fremd"]: g["id"] for g in k.verb.gewaehlt()}
    for f in weg:
        if f in da:
            k.verb.lass(da[f], wer)
    ids = {f: k.verb.nimm(f, wer) for f in dazu}
    k.melde("verbindungen")
    return gut(ids=ids)


@r.get("/api/geraete/{i}")
@mensch
async def geraet(req):
    return gut(geraet=req.app[K].verb.einzeln(nummer(req)))


@r.put("/api/geraete/{i}")
@admin
async def geraet_aendern(req):
    k, d, i = req.app[K], await daten(req), nummer(req)
    z = d.get("zuordnung", {})
    if not isinstance(z, dict) or not all(isinstance(x, str) for x in [*z, *z.values()]):
        raise web.HTTPBadRequest
    k.verb.aendere(i, d, req["wer"]["name"])
    return gut(geraet=k.verb.einzeln(i))


@r.delete("/api/geraete/{i}")
@admin
async def geraet_weg(req):
    k = req.app[K]
    k.verb.lass(nummer(req), req["wer"]["name"])
    k.melde("verbindungen")
    return gut()


# ---------------------------------------------------------------- Module
def modul_von(req) -> str:
    if req.match_info["modul"] not in MODULE:
        raise web.HTTPNotFound
    return req.match_info["modul"]


@r.get("/api/module/{modul}")
@darf()
async def modul(req):
    k, m = req.app[K], modul_von(req)
    if m == "energie":
        return gut(**k.module.zeige(m), lage=k.energie.lage())
    if m == "markise":
        return gut(**k.module.zeige(m), lage={**k.markise.lage(), "notfall": notfall.stand(k)})
    return gut(**k.module.zeige(m), lage={**wetter.lage(k), "melden": k.meldestelle.kurz()})


def antrieb_von(req) -> str:
    if req.match_info["p"] not in markise_plaetze:
        raise web.HTTPNotFound
    return req.match_info["p"]


@r.post("/api/markise/notfall")
@admin
async def markise_notfall(req):
    return gut(**notfall.hole(req.app[K], text(await daten(req), "adresse")))


@r.put("/api/markise/{p}")
@admin
async def markise_setzen(req):
    k = req.app[K]
    k.markise.setze(antrieb_von(req), await daten(req), req["wer"]["name"])
    return gut()


@r.post("/api/markise/{p}/probe")
@admin
async def markise_probe(req):
    k, d, p = req.app[K], await daten(req), antrieb_von(req)
    if "sah" in d:
        return gut(**k.markise.probe_antwort(p, text(d, "sah"), req["wer"]["name"]))
    return gut(**await k.markise.probe(p, text(d, "was"), req["wer"]["name"]))


@r.post("/api/markise/{p}/fahren")
@darf()
async def markise_fahren(req):
    """Am Wandtablet geht nur, was nichts kaputt machen kann: einfahren und anhalten."""
    k, d, p, wer = req.app[K], await daten(req), antrieb_von(req), req["wer"]
    ziel = d.get("ziel")
    if ziel == "halt":
        await k.markise.halt(p, wer["name"])
        return gut()
    if not isinstance(ziel, int) or isinstance(ziel, bool):
        raise web.HTTPBadRequest
    if ziel and wer["rolle"] == "tablet":
        return fehler(403, "Ausfahren geht am Wandtablet nicht. Nimm dafür das Handy.")
    await _gefahren(k.markise.fahre(p, ziel, wer["name"], trotz=d.get("trotz") is True))
    return gut()


# ---------------------------------------------------------------- Beschattung
async def _gefahren(f) -> None:
    """Manche Antriebe antworten erst, wenn sie angekommen sind. So lange wartet die Seite nicht."""
    t = asyncio.create_task(f)
    laeuft.add(t)
    t.add_done_callback(lambda x: (laeuft.discard(x), x.cancelled() or x.exception()))
    await asyncio.wait({t}, timeout=5)
    if t.done():
        t.result()


@r.get("/api/beschattung")
@darf()
async def beschattung(req):
    return gut(lage=req.app[K].rollos.lage())


@r.get("/api/beschattung/wahl")
@admin
async def beschattung_wahl(req):
    return gut(**req.app[K].rollos.wahl())


@r.put("/api/beschattung/wahl")
@admin
async def beschattung_waehlen(req):
    l = (await daten(req)).get("liste")
    if not isinstance(l, list) or len(l) > 100 or not all(isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x) for x in l):
        raise web.HTTPBadRequest
    k = req.app[K]
    k.rollos.waehle(l, req["wer"]["name"])
    for _ in range(40):                                               # Home Assistant schickt die Werte gleich nach der Auswahl
        if all(k.rollos.stand(x)["da"] for x in k.rollos.alle()):
            break
        await asyncio.sleep(.1)
    return gut()


@r.get("/api/beschattung/kontakte")
@admin
async def beschattung_kontakte(req):
    ro = req.app[K].rollos
    return gut(liste=ro.kontakte(), fuehler=ro.hitze.fuehler())


@r.put("/api/beschattung/haus")
@admin
async def beschattung_haus(req):
    req.app[K].rollos.setze_haus(await daten(req), req["wer"]["name"])
    return gut()


@r.put("/api/beschattung/zeiten")
@admin
async def beschattung_zeiten(req):
    k = req.app[K]
    k.rollos.zeiten.setze(await daten(req), req["wer"]["name"])
    k.melde("rollo")
    return gut()


@r.put("/api/beschattung/urlaub")
@admin
async def beschattung_urlaub(req):
    k = req.app[K]
    k.rollos.zeiten.setze_urlaub(await daten(req), req["wer"]["name"])
    k.melde("rollo")
    return gut()


@r.put("/api/beschattung/hitze")
@admin
async def beschattung_hitze(req):
    k = req.app[K]
    k.rollos.hitze.setze(await daten(req), req["wer"]["name"])
    k.melde("rollo")
    return gut()


@r.post("/api/beschattung/weiter")
@darf()
async def beschattung_weiter(req):
    req.app[K].rollos.weiter(None, req["wer"]["name"])
    return gut()


@r.post("/api/beschattung/antwort")
@admin
async def beschattung_antwort(req):
    d = (await daten(req)).get("antworten")
    if not isinstance(d, dict) or not all(i.isdecimal() and isinstance(x, str) for i, x in d.items()):
        raise web.HTTPBadRequest
    req.app[K].rollos.antworten(d, req["wer"]["name"])
    return gut()


@r.post("/api/beschattung/alle")
@darf()
async def beschattung_alle(req):
    d = await daten(req)
    s = d.get("seite")
    if s is not None and type(s) is not int:
        raise web.HTTPBadRequest
    return gut(**await req.app[K].rollos.gemeinsam(text(d, "was"), req["wer"]["name"], d.get("trotz") is True, s))


@r.put("/api/beschattung/{i}")
@admin
async def rollo_setzen(req):
    req.app[K].rollos.setze(nummer(req), await daten(req), req["wer"]["name"])
    return gut()


@r.delete("/api/beschattung/{i}")
@admin
async def rollo_weg(req):
    k = req.app[K]
    k.rollos.entferne(nummer(req), req["wer"]["name"])
    k.melde("rollo")
    return gut()


@r.post("/api/beschattung/{i}/probe")
@admin
async def rollo_probe(req):
    return gut(**await req.app[K].rollos.probe(nummer(req), req["wer"]["name"], (await daten(req)).get("trotz") is True))


@r.post("/api/beschattung/{i}/fahren")
@darf()
async def rollo_fahren(req):
    k, d, i = req.app[K], await daten(req), nummer(req)
    if d.get("ziel") == "weiter":
        k.rollos.weiter(i, req["wer"]["name"])
        return gut()
    if d.get("ziel") == "halt":
        await k.rollos.halt(i, req["wer"]["name"])
        return gut()
    if type(d.get("ziel")) is not int:
        raise web.HTTPBadRequest
    await _gefahren(k.rollos.fahre(i, d["ziel"], req["wer"]["name"], trotz=d.get("trotz") is True))
    return gut()


@r.get("/api/energie/tag")
@darf()
async def energie_tag(req):
    try:
        return gut(**req.app[K].energie.tag(req.query.get("tag") or None))
    except (ValueError, OverflowError) as err:
        raise web.HTTPBadRequest from err


@r.get("/api/energie/zeitraum/{art}")
@darf()
async def energie_zeitraum(req):
    try:
        return gut(**req.app[K].energie.zeitraum(req.match_info["art"], req.query.get("tag") or None))
    except (ValueError, OverflowError) as err:
        raise web.HTTPBadRequest from err


@r.get("/api/energie/verbraucher")
@admin
async def verbraucher(req):
    k = req.app[K]
    return gut(verbraucher=k.verbraucher.zeige(), vorschlaege=await k.verbraucher.vorschlaege(), ha=k.verb.ha.stand() if k.verb.ha else None)


@r.post("/api/energie/verbraucher")
@admin
async def verbraucher_dazu(req):
    return gut(id=req.app[K].verbraucher.dazu(text(await daten(req), "fremd"), req["wer"]["name"]))


@r.put("/api/energie/verbraucher/{i}")
@admin
async def verbraucher_aendern(req):
    req.app[K].verbraucher.aendere(nummer(req), await daten(req), req["wer"]["name"])
    return gut()


@r.delete("/api/energie/verbraucher/{i}")
@admin
async def verbraucher_weg(req):
    req.app[K].verbraucher.weg(nummer(req), req["wer"]["name"])
    return gut()


@r.get("/api/energie/alt")
@admin
async def alt(req):
    u = req.app[K].uebernahme
    return gut(**u.stand(), jahre=list(u.jahre().values()))


@r.get("/api/energie/alt/quellen")
@admin
async def alt_quellen(req):
    return gut(**await req.app[K].uebernahme.quellen())


@r.post("/api/energie/alt/pruefen")
@admin
async def alt_pruefen(req):
    u, d = req.app[K].uebernahme, await daten(req)
    u.pruefe(d.get("wahl"), text(d, "preis"))
    return gut(**u.stand())


@r.post("/api/energie/alt/uebernehmen")
@admin
async def alt_uebernehmen(req):
    u = req.app[K].uebernahme
    u.uebernimm(req["wer"]["name"])
    return gut(**u.stand())


@r.delete("/api/energie/alt")
@admin
async def alt_weg(req):
    req.app[K].uebernahme.entferne(req["wer"]["name"])
    return gut(**req.app[K].uebernahme.stand())


@r.put("/api/energie/jahre")
@admin
async def jahreswerte(req):
    req.app[K].uebernahme.setze_jahr(await daten(req), req["wer"]["name"])
    return gut(jahre=list(req.app[K].uebernahme.jahre().values()))


@r.put("/api/energie/tarif")
@admin
async def energie_tarif(req):
    k = req.app[K]
    k.energie.preise.setze(await daten(req), req["wer"]["name"])
    return gut(preis=k.energie.preise.lage())


@r.get("/api/wetter/radar")
@darf()
async def radar_karte(req):
    if not (x := wetter.radarbild(req.app[K])):
        return fehler(400, "Das Modul Wetter ist noch nicht eingerichtet.")
    return gut(**x)


@r.get("/api/wetter/radar/bilder")
@darf()
async def radar_bilder(req):
    """Alle Bilder hintereinander, je Feld ein Byte mit der Farbklasse."""
    d = req.app[K].verb.laufend.get("dwd")
    if not d or not d.radar_paket:
        raise web.HTTPNotFound
    return web.Response(body=d.radar_paket, content_type="application/octet-stream", headers={"Content-Encoding": "gzip"})


@r.get("/api/wetter/rueckblick")
@mensch
async def wetter_rueckblick(req):
    k = req.app[K]
    return gut(**wetter.rueckblick(k), grenzen={n: k.e[n] for n in FELDER if n.startswith("w_")}, arten={a: x for a, x in gf.ARTEN.items()}, bereit=k.module.zeige("wetter")["bereit"])


# ---------------------------------------------------------------- Meldungen
@r.get("/api/melden")
@mensch
async def melden(req):
    return gut(**req.app[K].meldestelle.zeige())


@r.get("/api/melden/handys")
@admin
async def melden_handys(req):
    return gut(handys=await req.app[K].meldestelle.handys())


@r.post("/api/melden/empfaenger")
@admin
async def melden_neu(req):
    d = await daten(req)
    return gut(id=await req.app[K].meldestelle.nimm(text(d, "dienst"), text(d, "adresse"), req["wer"]["name"]))


@r.put("/api/melden/empfaenger/{i}")
@admin
async def melden_aendern(req):
    req.app[K].meldestelle.aendere(nummer(req), await daten(req))
    return gut()


@r.delete("/api/melden/empfaenger/{i}")
@admin
async def melden_weg(req):
    req.app[K].meldestelle.entferne(nummer(req), req["wer"]["name"])
    return gut()


@r.post("/api/melden/empfaenger/{i}/test")
@admin
async def melden_test(req):
    await daten(req)
    await req.app[K].meldestelle.test(nummer(req))
    return gut()


@r.post("/api/melden/erinnerungen")
@admin
async def erinnerung_neu(req):
    req.app[K].meldestelle.erinnerung(0, await daten(req))
    return gut()


@r.put("/api/melden/erinnerungen/{i}")
@admin
async def erinnerung_aendern(req):
    req.app[K].meldestelle.erinnerung(nummer(req), await daten(req))
    return gut()


@r.delete("/api/melden/erinnerungen/{i}")
@admin
async def erinnerung_weg(req):
    req.app[K].sp.tu("DELETE FROM erinnerung WHERE id=?", nummer(req))
    req.app[K].melde("melden")
    return gut()


@r.post("/api/melden/verstanden")
@darf()
async def melden_verstanden(req):
    nr = (await daten(req)).get("nr")
    if not isinstance(nr, int):
        raise web.HTTPBadRequest
    req.app[K].meldestelle.verstanden(nr, req["wer"]["name"])
    return gut()


@r.post("/api/melden/stumm")
@darf()
async def melden_stumm(req):
    req.app[K].meldestelle.stumm(bool((await daten(req)).get("an")), req["wer"]["name"])
    return gut()


@r.post("/api/melden/probe")
@admin
async def melden_probe(req):
    st = (await daten(req)).get("stufe")
    if st not in (1, 2, 3, 4):
        raise web.HTTPBadRequest
    return gut(**await req.app[K].meldestelle.probealarm(st, req["wer"]["name"]))


@r.get("/api/module/{modul}/plaetze/{platz}")
@admin
async def platz(req):
    k, m, p = req.app[K], modul_von(req), req.match_info["platz"]
    v = k.module.vorschlaege(m, p)
    return gut(vorschlaege=v, ha=k.verb.ha.stand() if k.verb.ha else None, platz=next(x for x in k.module.zeige(m)["plaetze"] if x["id"] == p))


@r.put("/api/module/{modul}/plaetze/{platz}")
@admin
async def platz_setzen(req):
    k, d, m, p, wer = req.app[K], await daten(req), modul_von(req), req.match_info["platz"], req["wer"]["name"]
    fremd, i = text(d, "fremd"), d.get("geraet", 0)
    if not isinstance(i, int) or isinstance(i, bool):
        raise web.HTTPBadRequest
    if fremd:
        passend = (MODULE[m]["plaetze"].get(p) or {}).get("arten") or [""]
        b = k.verb.ha.beschreibe(fremd) if k.verb.ha else None
        i = k.verb.nimm(fremd, wer, "" if b and b["art"] in passend else passend[0])
    k.module.setze(m, p, text(d, "dienst"), i, wer)
    return gut(geraet=i, **k.module.zeige(m))


@r.post("/api/module/{modul}/gefuehrt")
@admin
async def gefuehrt(req):
    await daten(req)
    req.app[K].sp.setze(f"modul.{modul_von(req)}.gefuehrt", True)
    req.app[K].melde("verbindungen")
    return gut()


# ---------------------------------------------------------------- Fehler-Check
@r.get("/api/pruefung")
@mensch
async def pruefung(req):
    return gut(gruppen=check.katalog())


@r.post("/api/pruefung")
@mensch
async def pruefung_los(req):
    k, d = req.app[K], await daten(req)
    i, mess = text(d, "punkt"), check.sauber(d.get("mess"))
    if i != "alles" and i not in check.PUNKTE:
        raise web.HTTPNotFound
    erg = await (check.pruefe_alles(k, mess) if i == "alles" else check.pruefe(k, i, mess))
    return gut(ergebnis=erg, bericht=check.bericht(k, erg, mess))


# ---------------------------------------------------------------- Tickets
@r.get("/api/tickets")
@mensch
async def tickets(req):
    k = req.app[K]
    k.starte(k.worker.abholen(sofort=True))
    return gut(tickets=k.worker.liste(), abwesend=k.sp.wert("ticket.abwesend", ""))


@r.post("/api/tickets")
@mensch
async def ticket_neu(req):
    k, d = req.app[K], await daten(req)
    nr = await k.worker.neu(text(d, "art"), text(d, "betreff"), text(d, "text"), text(d, "bild"), text(d, "bericht"))
    k.p.schreib(req["wer"]["name"], "ticket", "Ticket geschrieben")
    return gut(nr=nr)


@r.delete("/api/tickets")
@admin
async def tickets_weg(req):
    k = req.app[K]
    await k.worker.vergiss()
    k.p.schreib(req["wer"]["name"], "ticket", "Alle Tickets gelöscht")
    return gut()


@r.get("/api/tickets/{i}")
@mensch
async def ticket(req):
    k = req.app[K]
    t = k.worker.eines(nummer(req))
    k.worker.gelesen(t["nr"])
    k.starte(k.worker.abholen(sofort=True))
    return gut(ticket=t)


@r.post("/api/tickets/{i}/{tat:antworten|schliessen}")
@mensch
async def ticket_tun(req):
    k, d, i = req.app[K], await daten(req), nummer(req)
    if req.match_info["tat"] == "antworten":
        await k.worker.antworte(i, text(d, "text"), text(d, "bild"))
    else:
        await k.worker.schliesse(i)
    return gut(ticket=k.worker.eines(i))


# ---------------------------------------------------------------- Live-Verbindung und Oberfläche
@r.get("/api/live")
@darf()
async def live(req):
    k = req.app[K]
    ws = web.WebSocketResponse(heartbeat=25, max_msg_size=4096)
    await ws.prepare(req)
    k.hoerer[ws] = req["wer"]["id"]
    await ws.send_json({"version": k.version})
    try:
        async for m in ws:
            if m.type == WSMsgType.TEXT and m.data == "ping":
                if not k.benutzer.wer(req.cookies.get(COOKIE, "")):
                    break
                await ws.send_json({"pong": 1})
    finally:
        k.hoerer.pop(ws, None)
    return ws


UI = WURZEL / "oberflaeche" / "fertig"


@r.get("/{pfad:(?!api/).*}")
async def seite(req):
    p = (UI / req.match_info["pfad"]).resolve()
    if req.match_info["pfad"] and p.is_relative_to(UI) and p.is_file():
        fest = p.is_relative_to(UI / "a")
        return web.FileResponse(p, headers={"Cache-Control": "public, max-age=31536000, immutable" if fest else "no-cache"})
    # Punkte im Fehler-Check heißen „energie.melden“: Auch die sind Seiten, keine Dateien.
    if "." in req.match_info["pfad"].rsplit("/", 1)[-1] and not req.match_info["pfad"].startswith("check/"):
        raise web.HTTPNotFound
    return web.FileResponse(UI / "index.html", headers={"Cache-Control": "no-cache"})


# ---------------------------------------------------------------- Takt und Start
async def takt(k: Kern) -> None:
    while True:
        jetzt = dt.datetime.now(k.e.zone)
        for name, f in (("Sicherung", _nacht(k, jetzt)), ("Updates", k.updates.takt(jetzt)), ("Tickets", k.worker.takt())):
            try:
                await f
                if name in k.dienste_fehler:
                    k.dienste_fehler.remove(name)
            except Exception:
                LOG.exception("%s: Takt fehlgeschlagen", name)
                if name not in k.dienste_fehler:
                    k.dienste_fehler.append(name)
        await asyncio.sleep(max(1, 60 - dt.datetime.now().second))


async def zaehlwerk(k: Kern) -> None:
    """Zählt den Strom. Ein Fehler steht im Fehler-Check und hält ihn nicht an."""
    while True:
        await asyncio.sleep(SCHRITT)
        for name, f in (("Energie", k.energie.schritt), ("Verbraucher", k.verbraucher.schritt)):
            try:
                f()
                if name in k.dienste_fehler:
                    k.dienste_fehler.remove(name)
            except Exception:
                LOG.exception("%s: Schritt fehlgeschlagen", name)
                if name not in k.dienste_fehler:
                    k.dienste_fehler.append(name)


async def wache(k: Kern) -> None:
    """Die Wächter über Wetter und Strom. Ein Fehler steht im Fehler-Check und hält ihn nicht an."""
    while True:
        await asyncio.sleep(20)
        for name, f in (("Wetter", k.waechter.schritt), ("Stromwächter", k.stromwaechter.schritt)):
            try:
                f()
                if name in k.dienste_fehler:
                    k.dienste_fehler.remove(name)
            except Exception:
                if name not in k.dienste_fehler:
                    LOG.exception("%s: Prüfung fehlgeschlagen", name)
                    k.dienste_fehler.append(name)


async def fahrwerk(k: Kern) -> None:
    """Prüft jede Fahrt und schützt Markise und Rollläden. Ein Fehler steht im Fehler-Check und hält ihn nicht an."""
    while True:
        await asyncio.sleep(5)
        for name, f in (("Markise", k.markise.schritt), ("Rollläden", k.rollos.schritt)):
            try:
                f()
                if name in k.dienste_fehler:
                    k.dienste_fehler.remove(name)
            except Exception:
                if name not in k.dienste_fehler:
                    LOG.exception("%s: Prüfung fehlgeschlagen", name)
                    k.dienste_fehler.append(name)


async def _nacht(k: Kern, jetzt: dt.datetime) -> None:
    heute = jetzt.date().isoformat()
    if jetzt.strftime("%H:%M") >= k.e["sicherung_zeit"] and k.sp.wert("sicherung.tag") != heute and k.benutzer.eingerichtet:
        k.sp.setze("sicherung.tag", heute)
        await k.sichere("nacht", "Server", "jeden Tag von selbst")
        k.p.raeume_auf()


def baue(kern: Kern, mit_takt: bool = True) -> web.Application:
    app = web.Application(middlewares=[schutz], client_max_size=4 * 1024 * 1024)
    app[K] = kern
    app.add_routes(r)
    laeufer: set[asyncio.Task] = set()

    def starte(coro) -> None:
        t = asyncio.get_running_loop().create_task(coro)
        laeufer.add(t)
        t.add_done_callback(lambda x: (laeufer.discard(x), x.cancelled() or not x.exception() or LOG.error("Nebenaufgabe fehlgeschlagen", exc_info=x.exception())))

    kern.starte = starte  # type: ignore[attr-defined]

    async def leben(_):
        kern.http = aiohttp.ClientSession(headers={"User-Agent": f"strom-waerme-server/{kern.version}"})
        kern.verb.los()
        dauer = [asyncio.create_task(x(kern)) for x in (takt, wache, zaehlwerk, fahrwerk)] if mit_takt else []
        yield
        for ws in list(kern.hoerer):
            await ws.close(code=1001)
        await kern.verb.ende()
        for x in [*laeufer, *dauer]:
            x.cancel()
        await asyncio.gather(*laeufer, *dauer, return_exceptions=True)
        kern.energie.sichere()
        kern.verbraucher.sichere()
        await kern.http.close()
        kern.sp.close()

    app.cleanup_ctx.append(leben)
    return app


def haupt() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    kern = Kern(Path(os.environ.get("SW_DATEN", "/daten")))
    kern.p.schreib("Server", "start", f"Version {kern.version} gestartet")
    if not kern.benutzer.eingerichtet:
        c = kern.benutzer.einrichtungs_code()
        print(f"\n  Einrichtungs-Code: {c[:3]} {c[3:]}\n", flush=True)
    web.run_app(baue(kern), host=os.environ.get("SW_BIND", "0.0.0.0"), port=int(os.environ.get("SW_PORT", 8099)), print=None, shutdown_timeout=5)
