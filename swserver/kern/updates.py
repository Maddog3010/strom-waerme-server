"""Update-Center: suchen, laden, prüfen und den Starter beauftragen. Umschalten darf nur der Starter."""
from __future__ import annotations

import asyncio
import datetime as dt
import io
import json
import os
import time
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp

from starter import paket
from starter.paket import PaketFehler, lies_json, schreibe_json

KANAL_URL = "https://raw.githubusercontent.com/Maddog3010/strom-waerme-server/kanal"
ERLAUBT = ("https://github.com/Maddog3010/strom-waerme-server/releases/download/",)
ALLE = 6 * 3600


class Updates:
    def __init__(self, k) -> None:
        self.k = k
        self.basis = os.environ.get("SW_KANAL_URL", KANAL_URL).rstrip("/")
        self.erlaubt = ERLAUBT if self.basis == KANAL_URL else (self.basis + "/",)
        self.ordner: Path = k.daten / "starter"
        self.schloss = asyncio.Lock()

    # ---- Stand
    def zustand(self) -> dict:
        return lies_json(self.ordner / "zustand.json", {}) or {}

    def stand(self) -> dict:
        z, sp = self.zustand(), self.k.sp
        neu = sp.wert("update.neu")
        if neu and (neu["kanal"] != self.k.e["kanal"] or not paket.neuer(neu["version"], self.k.version)):
            neu = None
        spring = set(z.get("uebersprungen", [])) | set(sp.wert("update.uebersprungen", []))
        verlauf = z.get("verlauf", [])
        zurueck = next((x for x in verlauf if x["art"] == "update" and x["version"] == self.k.version), None)
        kann = bool(zurueck and (self.k.daten / "programm" / zurueck["von"]).is_dir())
        return {"version": self.k.version, "kanal": self.k.e["kanal"], "geprueft": sp.wert("update.geprueft", 0), "fehler": sp.wert("update.fehler", ""),
                "neu": {**neu, "uebersprungen": neu["version"] in spring} if neu else None, "verlauf": verlauf[:10],
                "ergebnis": z.get("ergebnis"), "gesehen": sp.wert("update.gesehen", 0), "zurueck": {"version": zurueck["von"], "zeit": zurueck["zeit"]} if kann else None,
                "ueber_ha": self.k.als_ha_app, "schluessel": bool(paket.lade_schluessel().get(self.k.e["kanal"]))}

    # ---- Suchen und laden
    async def pruefen(self, wer: str = "Server") -> dict:
        async with self.schloss:
            sp, kanal = self.k.sp, self.k.e["kanal"]
            fehler = ""
            try:
                async with self.k.http.get(f"{self.basis}/{kanal}.json", timeout=aiohttp.ClientTimeout(total=30)) as r:
                    if r.status == 404:
                        raise PaketFehler("In diesem Kanal gibt es noch keine Version.")
                    if r.status != 200:
                        raise PaketFehler(f"GitHub antwortet mit Fehler {r.status}.")
                    roh = await r.content.read(200_000)
                huelle = json.loads(roh)
                d = paket.pruefe_kanal(huelle, paket.lade_schluessel(), kanal)
                if paket.neuer(d["version"], self.k.version):
                    if not self.k.als_ha_app:            # dort lädt Home Assistant selbst
                        await self._lade(d)
                    self._merke(huelle, d, wer)
                else:
                    sp.setze("update.neu", None)
            except PaketFehler as err:
                fehler = str(err)
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                fehler = "GitHub ist gerade nicht erreichbar."
            except ValueError:
                fehler = "Die Angaben zum Update sind nicht lesbar."
            sp.setze("update.geprueft", int(time.time()))
            sp.setze("update.fehler", fehler)
        self.k.melde("updates")
        return self.stand()

    def _merke(self, huelle: dict, d: dict, wer: str) -> None:
        alt = self.k.sp.wert("update.neu") or {}
        neu = [{"art": str(x.get("art", ""))[:12], "titel": str(x.get("titel", ""))[:120], "text": str(x.get("text", ""))[:400]} for x in d.get("neu", []) if isinstance(x, dict)][:20]
        art = "sicherheit" if d.get("art") == "sicherheit" else "korrektur" if paket.version_key(d["version"])[:2] == paket.version_key(self.k.version)[:2] else "neu"
        hinweis = ""
        try:
            paket.passt(d, self.k.version)
        except PaketFehler as err:
            hinweis = str(err)
        self.k.sp.setze("update.huelle", huelle)
        self.k.sp.setze("update.neu", {"version": d["version"], "kanal": d["kanal"], "datum": str(d.get("datum", ""))[:10], "art": art, "groesse": 0 if self.k.als_ha_app else self._pfad(d["version"]).stat().st_size, "neu": neu, "hinweis": hinweis})
        if alt.get("version") != d["version"]:
            self.k.p.schreib(wer, "update", f"Version {d['version']} gefunden und geprüft")

    def _pfad(self, version: str) -> Path:
        paket.version_key(version)
        return self.k.daten / "pakete" / f"{version}.tar.gz"

    async def _lade(self, d: dict) -> None:
        ziel = self._pfad(d["version"])
        try:
            await asyncio.to_thread(paket.pruefe_paket, ziel, d)
            return  # schon da
        except PaketFehler:
            pass
        url = d["paket"]["datei"]
        if not url.startswith(self.erlaubt) or ".." in urlsplit(url).path:
            raise PaketFehler("Das Paket liegt an einer unerwarteten Stelle.")
        ziel.parent.mkdir(exist_ok=True)
        neben, zahl = ziel.with_suffix(".teil"), 0
        try:
            async with self.k.http.get(url, timeout=aiohttp.ClientTimeout(total=900, sock_read=60)) as r:
                if r.status != 200:
                    raise PaketFehler("Das Paket ließ sich nicht laden.")
                with open(neben, "wb") as f:
                    async for b in r.content.iter_chunked(1 << 16):
                        zahl += len(b)
                        if zahl > paket.MAX_PAKET:
                            raise PaketFehler("Das Paket ist zu groß.")
                        f.write(b)
            await asyncio.to_thread(paket.pruefe_paket, neben, d)
            neben.replace(ziel)
        finally:
            neben.unlink(missing_ok=True)

    async def aus_datei(self, roh: bytes, wer: str) -> dict:
        """Update-Datei von Hand, für Server ohne Internet. Dieselben Prüfungen wie beim Laden."""
        self._nicht_in_ha()
        try:
            with zipfile.ZipFile(io.BytesIO(roh)) as z:
                namen = {i.filename: i for i in z.infolist()}
                if set(namen) != {"kanal.json", "paket.tar.gz"} or namen["paket.tar.gz"].file_size > paket.MAX_PAKET or namen["kanal.json"].file_size > 200_000:
                    raise PaketFehler("Das ist keine Update-Datei von Strom & Wärme.")
                huelle, inhalt = json.loads(z.read("kanal.json")), z.read("paket.tar.gz")
        except (zipfile.BadZipFile, ValueError) as err:
            raise PaketFehler("Das ist keine Update-Datei von Strom & Wärme.") from err
        d = paket.pruefe_kanal(huelle, paket.lade_schluessel(), self.k.e["kanal"])
        if not paket.neuer(d["version"], self.k.version):
            raise PaketFehler("Diese Version ist nicht neuer als die installierte.")
        ziel = self._pfad(d["version"])
        ziel.parent.mkdir(exist_ok=True)
        neben = ziel.with_suffix(".teil")
        neben.write_bytes(inhalt)
        try:
            paket.pruefe_paket(neben, d)
            neben.replace(ziel)
        finally:
            neben.unlink(missing_ok=True)
        self._merke(huelle, d, wer)
        self.k.melde("updates")
        return self.stand()

    # ---- Aufträge an den Starter
    def _auftrag(self, a: dict) -> None:
        if not os.environ.get("SW_LAUF"):
            raise PaketFehler("Das geht nur, wenn der Starter läuft.")
        (self.ordner / "fortschritt.json").unlink(missing_ok=True)
        schreibe_json(self.ordner / "auftrag.json", a)

    def _nicht_in_ha(self) -> None:
        if self.k.als_ha_app:
            raise PaketFehler("Updates installierst du in Home Assistant unter Einstellungen, Apps.")

    def installieren(self, version: str, wer: str, weil: str = "") -> None:
        self._nicht_in_ha()
        neu, huelle = self.k.sp.wert("update.neu"), self.k.sp.wert("update.huelle")
        if not neu or neu["version"] != version or not huelle:
            raise PaketFehler("Diese Version liegt nicht bereit.")
        if neu["hinweis"]:
            raise PaketFehler(neu["hinweis"])
        self.k.p.schreib(wer, "update", f"Update auf {version} gestartet", weil)
        self._auftrag({"art": "installieren", "version": version, "kanal_datei": huelle})

    def zurueck(self, wer: str) -> None:
        z = self.stand()["zurueck"]
        if not z:
            raise PaketFehler("Es gibt keine frühere Version zum Zurückgehen.")
        self.k.p.schreib(wer, "update", f"Zurück auf {z['version']}")
        self._auftrag({"art": "zurueck", "version": z["version"]})

    def ueberspringen(self, version: str, wer: str) -> None:
        paket.version_key(version)
        x = self.k.sp.wert("update.uebersprungen", [])
        self.k.sp.setze("update.uebersprungen", [*x[-20:], version] if version not in x else x)
        self.k.p.schreib(wer, "update", f"Version {version} übersprungen")

    def einspielen(self, name: str, wer: str) -> None:
        self.k.p.schreib(wer, "sicherung", f"Sicherung {name} wird eingespielt")
        self._auftrag({"art": "einspielen", "name": name})

    # ---- Von selbst
    def darf_von_selbst(self) -> str:
        """Leer oder die Version, die jetzt von selbst installiert werden darf."""
        s, e = self.stand(), self.k.e
        n = s["neu"]
        if self.k.als_ha_app or not n or n["uebersprungen"] or n["hinweis"]:
            return ""
        if n["art"] == "sicherheit" or (n["art"] == "korrektur" and e["korrekturen_auto"]) or (n["art"] == "neu" and e["neues_auto"]):
            return n["version"]
        return ""

    async def takt(self, jetzt: dt.datetime) -> None:
        """Einmal je Minute."""
        e, sp = self.k.e, self.k.sp
        if e["suchen"] and time.time() - sp.wert("update.geprueft", 0) >= ALLE:
            await self.pruefen()
        if jetzt.strftime("%H:%M") == e["update_zeit"] and sp.wert("update.nacht") != jetzt.date().isoformat():
            sp.setze("update.nacht", jetzt.date().isoformat())
            if e["suchen"]:
                await self.pruefen()
                if v := self.darf_von_selbst():
                    if warum := self.k.meldestelle.unruhig():
                        sp.setze("update.wartet", int(time.time()) + 4 * 3600)
                        self.k.p.schreib("Server", "update", f"{v} wartet, bis es ruhig ist", warum)
                    else:
                        self.installieren(v, "Server", "nachts von selbst, so eingestellt")
        elif (bis := sp.wert("update.wartet", 0)) and not self.k.meldestelle.unruhig():
            sp.setze("update.wartet", 0)
            if time.time() < bis and (v := self.darf_von_selbst()):
                self.installieren(v, "Server", "nachts von selbst, nach einer Warnung")
