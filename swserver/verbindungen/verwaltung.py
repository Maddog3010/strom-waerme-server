"""Alle Verbindungen und die Geräte, die der Server nutzen soll. Jedes Gerät gibt es genau einmal, egal wo es ausgewählt wurde."""
from __future__ import annotations

import asyncio
import json
import time
from urllib.parse import urlsplit

from . import arten, orte
from .dienst import LOG, Stoerung
from .dwd import DWD
from . import fronius, tibber
from .fronius import Fronius
from .ha import HA, SUPERVISOR, Leitung, adresse, direkt, schluessel_von_ha
from .nina import NINA
from .tibber import Tibber

DIENSTE = {"dwd": DWD, "nina": NINA}
NAMEN = {"ha": "Home Assistant", "dwd": "DWD", "nina": "NINA", "fronius": "Fronius", "tibber": "Tibber"}


def watt(w: float) -> str:
    return arten.schreib(abs(w) / 1000, "kW") if abs(w) >= 1000 else arten.schreib(abs(w), "W")


class Verwaltung:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.laufend: dict[str, object] = {}
        self.aufgaben: dict[str, asyncio.Task] = {}

    # ---- Ort: einer für das ganze Haus
    @property
    def ort(self) -> dict | None:
        return self.sp.wert("ort")

    # ---- Starten und beenden
    def los(self) -> None:
        for v in self.sp.alle("SELECT * FROM verbindung"):
            self._starte(v)

    def _starte(self, v: dict) -> None:
        x = HA(self.k, v["adresse"], v["geheim"]) if v["art"] == "ha" else Fronius(self.k, v["adresse"]) if v["art"] == "fronius" else Tibber(self.k, v["adresse"], v["geheim"]) if v["art"] == "tibber" else DIENSTE[v["art"]](self.k)
        self.laufend[v["art"]] = x
        self.aufgaben[v["art"]] = asyncio.get_running_loop().create_task(self._lauf(v["art"], x))

    async def _lauf(self, art: str, x) -> None:
        try:
            await x.lauf()
        except Exception:
            LOG.exception("%s: Verbindung beendet", NAMEN[art])
            raise

    async def _beende(self, art: str) -> None:
        self.laufend.pop(art, None)
        if t := self.aufgaben.pop(art, None):
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)

    async def ende(self) -> None:
        for a in list(self.aufgaben):
            await self._beende(a)

    @property
    def ha(self) -> HA | None:
        return self.laufend.get("ha")  # type: ignore[return-value]

    # ---- Verbinden und trennen
    async def verbinde_ha(self, wo: str, schluessel: str, wer: str) -> None:
        """Erst ausprobieren, dann speichern. Eine falsche Eingabe ersetzt nie eine Verbindung, die läuft."""
        url, schluessel = adresse(wo[:200]), "".join(schluessel.split())
        alt = self.sp.eine("SELECT * FROM verbindung WHERE art='ha'")
        if not schluessel and alt and alt["adresse"] == url:
            schluessel = alt["geheim"]
        if not 20 <= len(schluessel) <= 4000:
            raise Stoerung("Bitte gib den Zugriffsschlüssel aus Home Assistant ein.")
        l = await Leitung.auf(self.k.http, url, schluessel)
        await l.ws.close()
        await self._speichere("ha", url, schluessel, wer)

    async def verbinde_direkt(self, wer: str) -> None:
        """Als HA-App: ein Tipp, ohne Adresse und Schlüssel."""
        l = await direkt(self.k.http)
        await l.ws.close()
        await self._speichere("ha", SUPERVISOR, "", wer)

    async def verbinde_fronius(self, wo: str, wer: str) -> bool:
        """Gibt zurück, ob ein Zähler dranhängt. Ohne ihn bleibt der Platz am Netzanschluss frei."""
        url = fronius.adresse(wo[:200])
        x = await fronius.pruefe(self.k.http, url)
        await self._speichere("fronius", url, "", wer, () if x["zaehler"] else ("zaehler",))
        return x["zaehler"]

    async def suche_fronius(self, seite: str) -> list[dict]:
        ha = self.ha
        bekannt = [fronius.adresse(u) for g in (ha.geraete.values() if ha else []) if "fronius" in str(g.get("manufacturer")).lower() and (u := g.get("configuration_url")) and str(u).startswith("http")]
        return await fronius.suche(self.k.http, list(dict.fromkeys(bekannt)), [seite, urlsplit(ha.url).hostname or ""] if ha else [seite])

    async def verbinde_tibber(self, schluessel: str, haus: str, wer: str) -> list[dict]:
        """Gibt die Häuser zurück, wenn erst eines gewählt werden muss. Sonst ist Tibber danach verbunden."""
        s = tibber.pruefe_form(schluessel)
        l = await tibber.haeuser(self.k.http, s)
        if len(l) > 1 and not haus:
            return l
        if haus and haus not in [x["id"] for x in l]:
            raise Stoerung("Dieses Haus gibt es im Konto nicht.")
        await self._speichere("tibber", haus or l[0]["id"], s, wer)
        return []

    async def verbinde_dienst(self, art: str, ort_id: str, wer: str) -> None:
        if art not in DIENSTE:
            raise Stoerung("Diesen Dienst gibt es noch nicht.")
        if ort_id:
            o = orte.ort(ort_id)
            if not o:
                raise Stoerung("Bitte wähle einen Ort aus der Liste.")
            await self.setze_ort(o, wer, ausser=art)
        if not self.ort:
            raise Stoerung("Bitte wähle zuerst deinen Ort.")
        await self._speichere(art, "", "", wer)

    async def setze_ort(self, o: dict, wer: str, ausser: str = "") -> None:
        alt = self.ort
        if alt == o:
            return
        self.sp.setze("ort", o)
        self.k.p.schreib(wer, "verbindung", "Ort geändert" if alt else "Ort gewählt", o["name"])
        for v in self.sp.alle("SELECT * FROM verbindung WHERE art IN ('dwd','nina') AND art!=?", ausser):
            await self._beende(v["art"])
            self._starte(v)

    async def _speichere(self, art: str, url: str, geheim: str, wer: str, ohne: tuple = ()) -> None:
        neu = not self.sp.eine("SELECT 1 FROM verbindung WHERE art=?", art)
        self.sp.tu("INSERT INTO verbindung(art, adresse, geheim, angelegt) VALUES(?,?,?,?) ON CONFLICT(art) DO UPDATE SET adresse=excluded.adresse, geheim=excluded.geheim", art, url, geheim, int(time.time()))
        await self._beende(art)
        self._starte(self.sp.eine("SELECT * FROM verbindung WHERE art=?", art))
        if neu:
            self.k.p.schreib(wer, "verbindung", f"{NAMEN[art]} verbunden")
        self.k.module.fuelle(art, ohne)
        self.k.melde("verbindungen")

    async def trenne(self, art: str, wer: str) -> None:
        if not self.sp.eine("SELECT 1 FROM verbindung WHERE art=?", art):
            raise Stoerung("Diese Verbindung gibt es nicht.")
        await self._beende(art)
        self.sp.tu("DELETE FROM verbindung WHERE art=?", art)
        if art == "tibber":
            self.k.energie.preise.quelle_gewechselt()
        self.k.p.schreib(wer, "verbindung", f"{NAMEN[art]} getrennt")
        self.k.melde("verbindungen")

    # ---- Geräte
    def gewaehlt(self) -> list[dict]:
        r = self.sp.alle("SELECT * FROM geraet ORDER BY name COLLATE NOCASE")
        for g in r:
            g["zuordnung"] = json.loads(g["zuordnung"])
        return r

    def geraet(self, i: int) -> dict:
        g = next((g for g in self.gewaehlt() if g["id"] == i), None)
        if not g:
            raise Stoerung("Dieses Gerät ist nicht mehr ausgewählt.")
        return g

    def nimm(self, fremd: str, wer: str, art: str = "") -> int:
        """Ein Gerät aus Home Assistant auswählen. Ist es schon da, bleibt es, wie es ist."""
        ha = self.ha
        if not ha or not ha.geladen:
            raise Stoerung("Home Assistant ist gerade nicht verbunden.")
        v = self.sp.eine("SELECT id FROM verbindung WHERE art='ha'")["id"]
        if da := self.sp.eine("SELECT id FROM geraet WHERE verbindung=? AND fremd=?", v, fremd):
            return da["id"]
        b = ha.beschreibe(fremd)
        if not b:
            raise Stoerung("Dieses Gerät gibt es in Home Assistant nicht mehr.")
        a = art or b["art"]
        i = self.sp.tu("INSERT INTO geraet(verbindung, fremd, name, integration, raum, art, zuordnung, angelegt) VALUES(?,?,?,?,?,?,?,?)",
                       v, fremd, b["name"], b["integration"], b["raum"], a, json.dumps(arten.ordne(a, b["ent"])), int(time.time())).lastrowid
        self.k.p.schreib(wer, "geraet", "Gerät ausgewählt", b["name"])
        ha.neu_waehlen.set()
        return i

    def passe_an(self, i: int, erlaubt: list[str], rolle: str = "") -> None:
        """Ein Gerät kommt auf einen Platz: Art prüfen und Sensoren ergänzen, die es bei der Auswahl noch nicht gab."""
        g, ha = self.geraet(i), self.ha
        b = ha.beschreibe(g["fremd"]) if ha and ha.geladen else None
        if not b:
            return
        art = g["art"] if g["art"] in erlaubt else b["art"] if b["art"] in erlaubt else erlaubt[0]
        if rolle and art != g["art"] and self.sp.eine("SELECT 1 FROM platz WHERE geraet=? AND NOT (modul='energie' AND platz='preis')", i):
            raise Stoerung(f"Der Server nutzt dieses Gerät schon als {arten.ARTEN[g['art']]['titel']}. Wähle für den Preis den einzelnen Sensor unter „Ohne Gerät“.")
        alt = g["zuordnung"] if art == g["art"] else {}
        neu = {**{n: e for n, e in arten.ordne(art, b["ent"]).items() if e not in alt.values()}, **alt}
        if rolle and rolle not in neu:
            if not (e := arten.ordne("strompreis", b["ent"]).get(rolle)):
                raise Stoerung("Dieses Gerät kennt keinen Strompreis in Euro oder Cent je kWh.")
            neu[rolle] = e
        if "markise" in erlaubt:
            e = next((x for x in b["ent"] if x["e"] == neu.get("behang")), None)
            if not e:
                raise Stoerung("Dieses Gerät hat keinen Antrieb, den der Server fahren kann.")
            if arten.ist_tor({**e, "name": f"{g['name']} {e['name']}"}):
                raise Stoerung("Das ist ein Tor oder eine Tür. Auf diesen Platz gehört nur eine Markise.")
        if (art, neu) != (g["art"], g["zuordnung"]):
            self.sp.tu("UPDATE geraet SET art=?, zuordnung=?, richtung=? WHERE id=?", art, json.dumps(neu), g["richtung"] if art == g["art"] else 0, i)
            ha.neu_waehlen.set()

    def lass(self, i: int, wer: str) -> None:
        g = self.geraet(i)
        self.sp.tu("DELETE FROM geraet WHERE id=?", i)
        self.k.p.schreib(wer, "geraet", "Gerät abgewählt", g["name"])
        if self.ha:
            self.ha.neu_waehlen.set()

    def aendere(self, i: int, d: dict, wer: str) -> None:
        g = self.geraet(i)
        ent = {e["e"] for e in self.ha.entitaeten(g["fremd"])} if self.ha else set()
        if "art" in d and d["art"] != g["art"]:
            if d["art"] not in arten.ARTEN:
                raise Stoerung("Diese Art gibt es nicht.")
            if not ent:
                raise Stoerung("Home Assistant ist gerade nicht verbunden.")
            g["art"], g["zuordnung"], g["richtung"] = d["art"], arten.ordne(d["art"], self.ha.entitaeten(g["fremd"])), 0
        for n, e in (d.get("zuordnung") or {}).items():
            if n not in arten.ARTEN[g["art"]]["rollen"] or not (e == "" or e in ent):
                raise Stoerung("Diese Zuordnung geht nicht.")
            if n == "leistung" and g["zuordnung"].get(n) != e:
                g["richtung"] = 0
            g["zuordnung"].pop(n, None) if e == "" else g["zuordnung"].update({n: e})
        if d.get("richtung") in (-1, 1):
            g["richtung"] = d["richtung"]
        self.sp.tu("UPDATE geraet SET art=?, zuordnung=?, richtung=? WHERE id=?", g["art"], json.dumps(g["zuordnung"]), g["richtung"], i)
        self.k.p.schreib(wer, "geraet", "Gerät eingestellt", g["name"])
        self.k.melde("verbindungen")

    def abgleich(self, ha: HA) -> None:
        """Nach jedem Laden der Geräteliste: Namen und Räume übernehmen, verschwundene Geräte merken, nie von selbst löschen."""
        for g in self.gewaehlt():
            b = ha.beschreibe(g["fremd"])
            if not b:
                if not g["fehlt"]:
                    self.sp.tu("UPDATE geraet SET fehlt=? WHERE id=?", int(time.time()), g["id"])
                    self.k.p.schreib("Server", "geraet", "Ein Gerät gibt es in Home Assistant nicht mehr", g["name"])
            elif g["fehlt"] or (b["name"], b["raum"]) != (g["name"], g["raum"]):
                self.sp.tu("UPDATE geraet SET fehlt=0, name=?, raum=? WHERE id=?", b["name"], b["raum"], g["id"])

    def werte(self, g: dict) -> dict[str, dict]:
        """Je Rolle der aktuelle Wert. Ohne Verbindung gibt es keinen, nie einen alten."""
        ha = self.ha
        da = {e["e"]: e for e in ha.entitaeten(g["fremd"]) if e["id"] in ha.live} if ha and ha.leitung else {}
        r = {}
        for n, rolle in arten.ARTEN[g["art"]]["rollen"].items():
            if e := g["zuordnung"].get(n):
                v, ein = arten.wert(da[e], -1 if n == "leistung" and g["richtung"] < 0 else 1) if e in da else (None, "")
                r[n] = {"titel": rolle["titel"], "wert": v, "einheit": ein, "zeit": int(da[e]["zeit"]) if e in da else 0}
        return r

    def zeige(self, g: dict) -> dict:
        a, w = arten.ARTEN[g["art"]], self.werte(g)
        haupt = next((f"{arten.schreib(w[n]['wert'], w[n]['einheit'])}" for n in ("leistung", "ladung", "temp", "regenrate", "regensumme", "boeen", "wind", "preis") if n in w and isinstance(w[n]["wert"], (int, float)) and not isinstance(w[n]["wert"], bool)), "")
        if not haupt and "nass" in w and w["nass"]["wert"] is not None:
            haupt = "nass" if w["nass"]["wert"] else "trocken"
        if not haupt and "behang" in w and (e := next((x for x in self.ha.entitaeten(g["fremd"]) if x["e"] == g["zuordnung"]["behang"]), None) if self.ha else None):
            haupt = arten.behang(e) if w["behang"]["wert"] is not None else ""
        if g["art"] == "zaehler" and g["richtung"] and isinstance(l := (w.get("leistung") or {}).get("wert"), float):
            haupt = f"{watt(l)} {'Bezug' if l >= 0 else 'Einspeisung'}"
        if g["art"] == "zaehler" and isinstance(p := (w.get("leistung_ein") or {}).get("wert"), float):      # zwei Sensoren, je Richtung einer
            n = p - ((w.get("leistung") or {}).get("wert") or 0)
            haupt = f"{watt(n)} {'Einspeisung' if n > 0 else 'Bezug'}"
        ohne = [x["titel"] for x in w.values() if x["wert"] is None]
        ha = self.ha
        stand = "fehlt" if g["fehlt"] else "getrennt" if not (ha and ha.leitung) else "leer" if not w and a["rollen"] else "still" if w and len(ohne) == len(w) else "ok"
        return {"id": g["id"], "name": g["name"], "raum": g["raum"], "art": g["art"], "arttitel": a["titel"], "bild": a["bild"], "passt": a["module"], "haupt": haupt, "stand": stand, "ohne": ohne,
                "genutzt": [f"{self.k.module.titel(p['modul'])}, {self.k.module.platz_titel(p['modul'], p['platz'])}" for p in self.sp.alle("SELECT modul, platz FROM platz WHERE geraet=?", g["id"])] + (["Energie, Verbraucher"] if self.sp.eine("SELECT 1 FROM verbraucher WHERE geraet=?", g["id"]) else []) + (["Beschattung, Rollladen"] if self.sp.eine("SELECT 1 FROM rollo WHERE geraet=?", g["id"]) else []) + [t for n, t in (("kontakt", "Beschattung, Kontakt"), ("raum_t", "Beschattung, Raumtemperatur")) if any((r[n] or {}).get("fremd") == g["fremd"] for r in self.k.rollos.alle())],
                "frage": g["art"] in ("zaehler", "speicher") and "leistung" in w and "leistung_ein" not in w and not g["richtung"]}

    def einzeln(self, i: int) -> dict:
        g = self.geraet(i)
        w, ent = self.werte(g), self.ha.entitaeten(g["fremd"]) if self.ha else []
        def aus(e):
            v, ein = arten.wert(e)
            return {"e": e["e"], "name": e["name"], "id": e["id"], "wert": arten.schreib(v, ein) if isinstance(v, (int, float)) and not isinstance(v, bool) else {True: "an", False: "aus", None: "kein Wert"}.get(v, str(v)), "hinweis": arten.hinweis(e)}
        entitaeten = [{**aus(e), "rubrik": e["rubrik"], "bereich": e["bereich"]} for e in ent]
        rollen = []
        for n, ro in arten.ARTEN[g["art"]]["rollen"].items():
            e = g["zuordnung"].get(n, "")
            wahl = [x["e"] for x in ent if x["bereich"] in ro["bereich"] and (not ro["einheit"] or x.get("einheit") in ro["einheit"]) and (not ro["klassen"] or x["klasse"] in ro["klassen"] or not x["klasse"])]
            if ro["einheit"] and not e and not wahl:
                continue                                  # ein Zähler ohne Preissensor braucht dafür keine Zeile
            x = w.get(n) or {}
            v = x.get("wert")
            rollen.append({"id": n, "titel": ro["titel"], "e": e, "wahl": wahl, "wert": arten.schreib(v, x["einheit"]) if isinstance(v, (int, float)) and not isinstance(v, bool) else {True: "ja", False: "nein"}.get(v, str(v)) if v is not None else "", "roh": v})
        return {**self.zeige(g), "fremd": g["fremd"], "integration": self.ha.marken.get(g["integration"], g["integration"]) if self.ha else g["integration"], "rollen": rollen, "entitaeten": entitaeten, "richtung": g["richtung"],
                "arten": [[a, x["titel"]] for a, x in arten.ARTEN.items()]}

    # ---- Übersicht
    def uebersicht(self) -> dict:
        da = {v["art"]: v for v in self.sp.alle("SELECT art, adresse FROM verbindung")}
        ha = self.ha
        return {"direkt": self.k.als_ha_app and bool(schluessel_von_ha()), "ort": self.ort, "verbindungen": [{"art": a, "name": NAMEN[a], "adresse": "" if v["adresse"] == SUPERVISOR or a == "tibber" else v["adresse"], "direkt": v["adresse"] == SUPERVISOR, "stand": self.laufend[a].stand() if a in self.laufend else {"art": "verbindet", "text": "", "zeit": 0}} for a, v in da.items()],
                "ha": {"geraete": len(ha.geraete), "version": ha.version, "geladen": bool(ha.geladen)} if ha else None, "geraete": [self.zeige(g) for g in self.gewaehlt()]}
