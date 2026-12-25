"""Home Assistant als Quelle: Geräteliste wie unter „Geräte & Dienste“ und laufende Werte der ausgewählten Geräte.

Der Server liest. Jeder Befehl, der nicht in ERLAUBT steht, wird abgewiesen, bevor er das Haus verlässt.
Zwei Ausnahmen gibt es: Meldungen an Handys mit der Home-Assistant-App (notify.mobile_app_…) und vier Fahrbefehle für genau
die Antriebe, die auf einem Platz im Modul Markise sitzen.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from urllib.parse import urlsplit, urlunsplit

import aiohttp

from . import arten
from .dienst import LOG, Stoerung

ERLAUBT = {"config_entries/get", "manifest/list", "config/device_registry/list", "config/entity_registry/list", "config/area_registry/list", "get_states", "subscribe_entities", "subscribe_events", "unsubscribe_events", "get_services",
           "energy/get_prefs", "recorder/list_statistic_ids", "recorder/statistics_during_period"}
FAHREN = {"open": "open_cover", "close": "close_cover", "stop": "stop_cover", "stellung": "set_cover_position"}
HANDY = re.compile(r"mobile_app_[a-z0-9_]{1,80}")
UNGEEIGNET = {"automation", "script", "scene", "update", "button", "event", "zone", "conversation", "tts", "stt", "todo", "persistent_notification", "tag", "image", "ai_task"}
MAX_NACHRICHT = 64 * 1024 * 1024


SUPERVISOR = os.environ.get("SW_SUPERVISOR_URL", "http://supervisor/core")        # so erreicht eine HA-App ihr Home Assistant, ohne Adresse und ohne Schlüssel


def schluessel_von_ha() -> str:
    """Der Schlüssel des Supervisors. Er wechselt bei jedem Start und wird deshalb nie gespeichert."""
    return os.environ.get("SUPERVISOR_TOKEN", "")


def adresse(s: str) -> str:
    """„192.168.1.5“ wird zu „http://192.168.1.5:8123“. Pfade fallen weg."""
    s = s.strip()
    if not s:
        raise Stoerung("Bitte gib die Adresse von Home Assistant ein.")
    u = urlsplit(s if re.match(r"https?://", s, re.I) else "http://" + s)
    try:
        port = u.port
    except ValueError as err:
        raise Stoerung("Die Adresse stimmt nicht. Richtig wäre zum Beispiel 192.168.1.5:8123.") from err
    if not u.hostname or not re.fullmatch(r"[\w.\-:]+", u.hostname) or u.username:
        raise Stoerung("Die Adresse stimmt nicht. Richtig wäre zum Beispiel 192.168.1.5:8123.")
    host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
    if not port and u.scheme.lower() == "http":
        port = 8123
    return urlunsplit((u.scheme.lower(), f"{host}:{port}" if port else host, "", "", ""))


class Leitung:
    """Eine offene WebSocket-Verbindung zu Home Assistant."""

    def __init__(self, ws: aiohttp.ClientWebSocketResponse, version: str) -> None:
        self.ws, self.version = ws, version
        self.nr, self.offen, self.abos = 0, {}, {}
        self.fahrbar = lambda _: False

    @classmethod
    async def auf(cls, http: aiohttp.ClientSession, url: str, schluessel: str) -> "Leitung":
        try:
            ws = await asyncio.wait_for(http.ws_connect(re.sub("^http", "ws", url) + "/api/websocket", heartbeat=30, max_msg_size=MAX_NACHRICHT), 15)
        except aiohttp.ClientConnectorCertificateError as err:
            raise Stoerung("Das Zertifikat von Home Assistant passt nicht zur Adresse. Nimm im Heimnetz http:// und die IP-Adresse.") from err
        except aiohttp.ClientConnectorDNSError as err:
            raise Stoerung("Der Name von Home Assistant wird nicht gefunden. Nimm die IP-Adresse, zum Beispiel 192.168.1.5:8123.") from err
        except aiohttp.WSServerHandshakeError as err:
            if err.status in (502, 503):
                raise Stoerung("Home Assistant startet gerade.") from err
            raise Stoerung("Home Assistant sperrt diesen Server gerade. Prüfe dort die Datei ip_bans.yaml." if err.status == 403 else "Unter dieser Adresse antwortet etwas anderes als Home Assistant.") from err
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as err:
            raise Stoerung("Home Assistant ist unter dieser Adresse nicht erreichbar.") from err
        try:
            await asyncio.wait_for(ws.receive_json(), 15)
            await ws.send_json({"type": "auth", "access_token": schluessel})
            a = await asyncio.wait_for(ws.receive_json(), 15)
        except (TypeError, ValueError, asyncio.TimeoutError, ConnectionError) as err:
            await ws.close()
            raise Stoerung("Home Assistant hat die Verbindung beendet.") from err
        if a.get("type") != "auth_ok":
            await ws.close()
            raise Stoerung("Home Assistant lehnt den Zugriffsschlüssel ab. Erstelle dort einen neuen.", endgueltig=True)
        return cls(ws, str(a.get("ha_version", ""))[:20])

    async def lies(self) -> None:
        """Läuft, bis die Verbindung endet."""
        try:
            async for m in self.ws:
                if m.type != aiohttp.WSMsgType.TEXT:
                    break
                d = json.loads(m.data)
                for x in d if isinstance(d, list) else [d]:
                    if x.get("type") == "result" and (f := self.offen.pop(x.get("id"), None)) and not f.done():
                        f.set_result(x.get("result")) if x.get("success") else f.set_exception(Stoerung("Home Assistant hat eine Anfrage abgelehnt: " + str((x.get("error") or {}).get("message", ""))[:120]))
                    elif x.get("type") == "event" and (g := self.abos.get(x.get("id"))):
                        g(x.get("event") or {})
        finally:
            for f in self.offen.values():
                if not f.done():
                    f.set_exception(Stoerung("Die Verbindung zu Home Assistant ist abgebrochen."))
            self.offen.clear()

    def _darf(self, typ: str, x: dict) -> bool:
        if typ in ERLAUBT:
            return True
        if typ != "call_service":
            return False
        if x.get("domain") == "notify":
            return bool(HANDY.fullmatch(str(x.get("service")))) and set(x) == {"domain", "service", "service_data"}
        if x.get("domain") != "cover" or x.get("service") not in FAHREN.values() or set(x.get("target") or {}) != {"entity_id"}:
            return False
        daten, i = x.get("service_data"), x["target"]["entity_id"]
        passt = isinstance(daten, dict) and set(daten) == {"position"} and type(daten["position"]) is int and 0 <= daten["position"] <= 100 if x["service"] == "set_cover_position" else daten is None
        return passt and isinstance(i, str) and i.startswith("cover.") and self.fahrbar(i)

    async def frage(self, typ: str, abo=None, **x):
        if not self._darf(typ, x):
            raise PermissionError(typ)
        self.nr += 1
        i, f = self.nr, asyncio.get_running_loop().create_future()
        self.offen[i] = f
        if abo:
            self.abos[i] = abo
        try:
            await self.ws.send_json({"id": i, "type": typ, **x})
            r = await asyncio.wait_for(f, 45)
        except (ConnectionError, RuntimeError) as err:
            raise Stoerung("Die Verbindung zu Home Assistant ist abgebrochen.") from err
        except asyncio.TimeoutError as err:
            f = Stoerung("Home Assistant antwortet nicht.")
            f.offen = True                                  # abgeschickt ist der Befehl, nur die Antwort fehlt
            raise f from err
        finally:
            self.offen.pop(i, None)
        return i if abo else r


async def direkt(http: aiohttp.ClientSession) -> Leitung:
    """Der Weg als HA-App: über den Supervisor."""
    if not schluessel_von_ha():
        raise Stoerung("Dieser Weg geht nur, wenn der Server als App in Home Assistant läuft.", endgueltig=True)
    try:
        return await Leitung.auf(http, SUPERVISOR, schluessel_von_ha())
    except Stoerung as err:
        if err.endgueltig:
            raise Stoerung("Home Assistant lässt die App nicht zu. Starte sie dort einmal neu.", endgueltig=True) from err
        raise Stoerung("Home Assistant startet gerade oder antwortet nicht.") from err


class HA:
    name = "Home Assistant"

    def __init__(self, k, url: str, schluessel: str) -> None:
        self.k, self.url, self.schluessel = k, url, schluessel
        self.leitung: Leitung | None = None
        self.fehler, self.endgueltig, self.version = "", False, ""
        self.gut = self.geladen = 0.0
        self.eintraege: dict[str, dict] = {}
        self.marken: dict[str, str] = {}
        self.geraete: dict[str, dict] = {}
        self.register: dict[str, dict] = {}
        self.je: dict[str, list[str]] = {}
        self.raeume: dict[str, str] = {}
        self.zustaende: dict[str, dict] = {}
        self.zustand_zeit = 0.0
        self.live: dict[str, dict] = {}
        self.abo: tuple[int, tuple] | None = None
        self.knoepfe = False                      # Antworten aus Handy-Meldungen gibt es nur mit Admin-Schlüssel
        self.neu_laden = asyncio.Event()
        self.neu_waehlen = asyncio.Event()

    # ---- Dauerlauf
    async def lauf(self) -> None:
        pause = 5
        while True:
            start = time.time()
            try:
                await self._sitzung()
                self.fehler = "Die Verbindung zu Home Assistant ist abgebrochen."
            except Stoerung as err:
                self.fehler, self.endgueltig = str(err), err.endgueltig
            except Exception:  # noqa: BLE001 – die Verbindung muss nach jedem Fehler wiederkommen
                LOG.exception("Home Assistant: Verbindung fehlgeschlagen")
                self.fehler = "Home Assistant hat ein unerwartetes Format geschickt."
            finally:
                self.leitung, self.abo, self.live = None, None, {}
            self.k.melde_werte()
            if self.endgueltig:         # nicht weiter anklopfen, Home Assistant würde den Server sonst aussperren
                await asyncio.Event().wait()
            pause = 5 if time.time() - start > 60 else min(60, pause * 2)
            await asyncio.sleep(pause)

    async def _sitzung(self) -> None:
        self.leitung = l = await (direkt(self.k.http) if self.url == SUPERVISOR else Leitung.auf(self.k.http, self.url, self.schluessel))
        l.fahrbar = self.k.markise.fahrbar
        lesen = asyncio.create_task(l.lies())
        pflege = asyncio.create_task(self._pflege(l))
        try:
            fertig, _ = await asyncio.wait({lesen, pflege}, return_when=asyncio.FIRST_COMPLETED)
            for t in fertig:
                t.result()
        finally:
            for t in (lesen, pflege):
                t.cancel()
            await asyncio.gather(lesen, pflege, return_exceptions=True)
            await l.ws.close()

    async def _pflege(self, l: Leitung) -> None:
        self.version = l.version
        for e in ("device_registry_updated", "entity_registry_updated", "area_registry_updated"):
            await l.frage("subscribe_events", abo=lambda _: self.neu_laden.set(), event_type=e)
        try:
            await l.frage("subscribe_events", abo=lambda e: self.k.meldestelle.antwort(str((e.get("data") or {}).get("action", ""))), event_type="mobile_app_notification_action")
            self.knoepfe = True
        except Stoerung:
            self.knoepfe = False
        self.neu_laden.set()
        while True:
            if self.neu_laden.is_set():
                self.neu_laden.clear()
                await self._register(l)
                self.k.verb.abgleich(self)
                self.neu_waehlen.set()
            if self.neu_waehlen.is_set():
                self.neu_waehlen.clear()
                await self._abonniere(l)
                self.gut, self.fehler, self.endgueltig = time.time(), "", False
                self.k.melde_werte()
            warten = [asyncio.create_task(e.wait()) for e in (self.neu_laden, self.neu_waehlen)]
            try:
                await asyncio.wait(warten, return_when=asyncio.FIRST_COMPLETED)
                await asyncio.sleep(.5 if self.neu_waehlen.is_set() else 3)      # Home Assistant meldet Änderungen oft im Dutzend
            finally:
                for t in warten:
                    t.cancel()

    async def _register(self, l: Leitung) -> None:
        g, e, a, c = await asyncio.gather(l.frage("config/device_registry/list"), l.frage("config/entity_registry/list"), l.frage("config/area_registry/list"), l.frage("config_entries/get"))
        self.raeume = {x["area_id"]: x["name"] for x in a}
        self.eintraege = {x["entry_id"]: x for x in c}
        self.geraete = {x["id"]: x for x in g if not x.get("disabled_by")}
        self.register = {x["entity_id"]: x for x in e}
        self.je = {}
        for x in e:
            if not x.get("disabled_by"):
                self.je.setdefault(x.get("device_id") or "", []).append(x["entity_id"])
        wichtig = sorted({x["domain"] for x in c} | {x["platform"] for x in e})
        try:
            self.marken = {x["domain"]: x["name"] for x in await l.frage("manifest/list", integrations=wichtig)}
        except Stoerung:
            pass                                            # dann zeigt die Auswahl den technischen Namen
        self.geladen = time.time()
        await self._zustand(l)

    async def _zustand(self, l: Leitung) -> None:
        self.zustaende = {s["entity_id"]: {"s": s["state"], "a": s.get("attributes") or {}} for s in await l.frage("get_states")}
        self.zustand_zeit = time.time()

    async def frisch(self) -> None:
        """Für die Auswahl: Zustände, die höchstens zehn Sekunden alt sind."""
        if not self.leitung or not self.geladen:
            raise Stoerung(self.fehler or "Home Assistant wird gerade verbunden. Versuche es gleich noch einmal.")
        if time.time() - self.zustand_zeit > 10:
            await self._zustand(self.leitung)

    # ---- Handys
    async def handys(self) -> list[dict]:
        """Alle Handys mit der Home-Assistant-App, die Meldungen annehmen."""
        if not self.leitung:
            raise Stoerung(self.fehler or "Home Assistant wird gerade verbunden. Versuche es gleich noch einmal.")
        d = (await self.leitung.frage("get_services")).get("notify") or {}
        namen = {re.sub(r"[^a-z0-9]+", "_", arten.platt(self._name(g))).strip("_"): self._name(g) for g in self.geraete.values()}
        return sorted(({"dienst": s, "name": namen.get(s[11:]) or s[11:].replace("_", " ").title()} for s in d if HANDY.fullmatch(s)), key=lambda x: x["name"].lower())

    async def sende(self, dienst: str, daten: dict) -> None:
        if not self.leitung:
            raise Stoerung("Home Assistant ist gerade nicht verbunden.")
        await self.leitung.frage("call_service", domain="notify", service=dienst, service_data=daten)

    async def fahre(self, eid: str, was: str, stellung: int | None = None) -> None:
        """Bewegt einen Antrieb. Ob er bewegt werden darf, prüft die Leitung bei jedem Befehl."""
        if not self.leitung:
            raise Stoerung("Home Assistant ist gerade nicht verbunden.")
        await self.leitung.frage("call_service", domain="cover", service=FAHREN[was], target={"entity_id": eid}, **({"service_data": {"position": stellung}} if was == "stellung" else {}))

    # ---- Laufende Werte
    async def _abonniere(self, l: Leitung) -> None:
        ids = tuple(sorted({e["id"] for g in self.k.verb.gewaehlt() for e in self.entitaeten(g["fremd"])} | ({"automation.markise_notfall", "binary_sensor.markise_notfall_server"} if self.k.sp.wert("markise.notfall") else set())))
        if self.abo and self.abo[1] == ids:
            return
        if self.abo:
            alt, self.abo = self.abo[0], None
            l.abos.pop(alt, None)
            await l.frage("unsubscribe_events", subscription=alt)
        self.live = {i: self.live[i] for i in ids if i in self.live}
        if ids:
            self.abo = (await l.frage("subscribe_entities", abo=self._neue_werte, entity_ids=list(ids)), ids)

    def _neue_werte(self, ev: dict) -> None:
        for i, s in (ev.get("a") or {}).items():
            self.live[i] = {"s": s.get("s"), "a": s.get("a") or {}, "t": s.get("lu") or s.get("lc") or time.time()}
        for i, d in (ev.get("c") or {}).items():
            alt = self.live.setdefault(i, {"s": None, "a": {}, "t": 0})
            plus = d.get("+") or {}
            if "s" in plus:
                alt["s"] = plus["s"]
            alt["a"] = {k: v for k, v in {**alt["a"], **(plus.get("a") or {})}.items() if k not in ((d.get("-") or {}).get("a") or [])}
            alt["t"] = plus.get("lu") or plus.get("lc") or alt["t"]
        for i in ev.get("r") or []:
            self.live.pop(i, None)
        self.gut = time.time()
        self.k.melde_werte()

    # ---- Geräte
    def _name(self, g: dict) -> str:
        return str(g.get("name_by_user") or g.get("name") or g.get("model") or "Gerät")[:80]

    def _entitaet(self, i: str, geraet: str = "") -> dict:
        x, z = self.register.get(i) or {}, self.live.get(i) or self.zustaende.get(i) or {}
        a = z.get("a") or {}
        n = str(a.get("friendly_name") or x.get("name") or x.get("original_name") or i)
        if geraet and n.lower().startswith(geraet.lower() + " "):
            n = n[len(geraet) + 1:]
        return {"e": x.get("id") or i, "id": i, "name": n[:80], "bereich": i.split(".")[0], "klasse": a.get("device_class") or "", "zustand": z.get("s"), "einheit": a.get("unit_of_measurement") or "",
                "rubrik": x.get("entity_category") or "", "attr": a if i.startswith("cover.") else {}, "zeit": z.get("t") or 0}

    def entitaeten(self, fremd: str) -> list[dict]:
        """Alle benutzbaren Entitäten eines Geräts. „e:…“ ist eine einzelne Entität ohne Gerät."""
        if fremd.startswith("e:"):
            i = next((i for i, x in self.register.items() if x["id"] == fremd[2:]), fremd[2:])
            return [self._entitaet(i)] if i in self.register or i in self.zustaende else []
        g = self.geraete.get(fremd)
        if not g:
            return []
        n = self._name(g)
        return [self._entitaet(i, n) for i in self.je.get(fremd, []) if i.split(".")[0] not in UNGEEIGNET]

    def beschreibe(self, fremd: str) -> dict | None:
        ent = self.entitaeten(fremd)
        if fremd.startswith("e:"):
            if not ent:
                return None
            x = self.register.get(ent[0]["id"]) or {}
            d = {"name": ent[0]["name"], "hersteller": "", "modell": ent[0]["id"], "raum": self.raeume.get(x.get("area_id"), ""), "integration": x.get("platform", "")}
        else:
            g = self.geraete.get(fremd)
            if not g:
                return None
            entry = self.eintraege.get(g.get("config_entry_id") or g.get("primary_config_entry") or "")
            platt = [self.register[e["id"]]["platform"] for e in ent]
            d = {"name": self._name(g), "hersteller": str(g.get("manufacturer") or "")[:60], "modell": str(g.get("model") or "")[:60], "raum": self.raeume.get(g.get("area_id"), ""),
                 "integration": (entry or {}).get("domain") or (max(set(platt), key=platt.count) if platt else "")}
        d["art"] = arten.erkenne(d["name"], ent, d["integration"])
        return {**d, "fremd": fremd, "ent": ent}

    def alles(self) -> list[dict]:
        """Jedes Gerät und jede einzelne Entität, auch Dienste wie Strompreise."""
        einzeln = set(self.je.get("", [])) | (self.zustaende.keys() - self.register.keys())
        l = [*self.geraete, *("e:" + (self.register[i]["id"] if i in self.register else i) for i in sorted(einzeln) if i.split(".")[0] not in UNGEEIGNET)]
        return [b for x in l if (b := self.beschreibe(x))]

    def liste(self) -> list[dict]:
        """Gruppen wie in Home Assistant: Integration, darin ihre Geräte."""
        da = {g["fremd"] for g in self.k.verb.gewaehlt()}
        gruppen: dict[str, dict] = {}

        def dazu(b: dict | None, gruppe: str = "") -> None:
            if not b:
                return
            i = gruppe or b["integration"] or "andere"
            zu = arten.ordne(b["art"], b["ent"])
            gruppen.setdefault(i, {"id": i, "name": "Ohne Gerät" if gruppe else self.marken.get(i, i.replace("_", " ").title()), "geraete": []})["geraete"].append({
                "fremd": b["fremd"], "name": b["name"], "hersteller": b["hersteller"], "modell": b["modell"], "raum": b["raum"], "art": b["art"], "arttitel": arten.ARTEN[b["art"]]["titel"], "bild": arten.ARTEN[b["art"]]["bild"],
                "passt": arten.passt(b["art"]), "sensoren": len(b["ent"]), "kurz": arten.kurz(b["art"], zu, {e["e"]: e for e in b["ent"]}), "da": b["fremd"] in da})
        for g in self.geraete.values():
            if g.get("entry_type") != "service" or g["id"] in da:
                dazu(self.beschreibe(g["id"]))
        einzeln = set(self.je.get("", [])) | (self.zustaende.keys() - self.register.keys())
        for i in sorted(einzeln):
            if i.split(".")[0] not in UNGEEIGNET:
                dazu(self.beschreibe("e:" + (self.register[i]["id"] if i in self.register else i)), "ohne")
        for x in gruppen.values():
            x["geraete"].sort(key=lambda g: (not g["passt"], g["name"].lower()))
        return sorted(gruppen.values(), key=lambda x: (x["id"] == "ohne", not any(g["passt"] for g in x["geraete"]), x["name"].lower()))

    def stand(self) -> dict:
        if self.fehler:
            return {"art": "gestoert", "text": self.fehler, "zeit": int(self.gut)}
        return {"art": "ok" if self.gut else "verbindet", "text": "", "zeit": int(self.gut)}
