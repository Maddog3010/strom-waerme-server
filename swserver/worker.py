"""Verbindung zum Statistik-Worker: anonyme Tickets und, nur mit Zustimmung, Version und Abstürze.

Tickets tragen eine Zufallsnummer mit Geheimnis. Sie entsteht erst beim ersten Ticket.
Version und Abstürze nutzen eine andere Nummer, damit sich beides nicht verbinden lässt.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import time

import aiohttp

from starter.paket import lies_json

ARTEN = {"fehler": "Fehler", "frage": "Frage", "wunsch": "Wunsch"}
MAX_TEXT, MAX_BETREFF, MAX_BILD = 2000, 80, 1_500_000


class TicketFehler(Exception):
    pass


WORTE = {"too_many": "Du hast gerade viel gesendet. Es geht in einer Stunde weiter.", "zu_viele_offen": "Es sind schon zehn Tickets offen.",
         "voll": "Gerade kommen zu viele Tickets an. Der Server versucht es später noch einmal.", "gesperrt": "Von diesem Server werden keine Tickets mehr angenommen."}


class Worker:
    def __init__(self, k) -> None:
        self.k = k
        self.url = os.environ.get("SW_WORKER_URL", "https://stats.stromwaerme.dev").rstrip("/")
        self.schloss = asyncio.Lock()
        self.letzter_abruf = 0.0

    async def _ruf(self, pfad: str, d: dict) -> tuple[int, dict]:
        try:
            async with self.k.http.post(self.url + "/v1/server" + pfad, json=d, timeout=aiohttp.ClientTimeout(total=30)) as r:
                roh = await r.content.read(4_000_000)
                try:
                    a = json.loads(roh)
                except ValueError:
                    a = {}
                return r.status, a if isinstance(a, dict) else {}
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            return 0, {}

    def _ausweis(self, anlegen: bool = False) -> dict | None:
        a = self.k.sp.wert("ticket.ausweis")
        if not a and anlegen:
            a = {"inst": secrets.token_hex(8), "secret": secrets.token_urlsafe(24)}
            self.k.sp.setze("ticket.ausweis", a)
        return a

    # ---- Tickets
    def liste(self) -> list[dict]:
        return self.k.sp.alle("SELECT nr, id, art, betreff, status, behoben, angelegt, geaendert, neu, fehler FROM ticket ORDER BY geaendert DESC, nr DESC")

    def ungelesen(self) -> int:
        return self.k.sp.eine("SELECT COUNT(*) n FROM ticket WHERE neu=1")["n"]

    def eines(self, nr: int) -> dict:
        t = self.k.sp.eine("SELECT * FROM ticket WHERE nr=?", nr)
        if not t:
            raise TicketFehler("Dieses Ticket gibt es nicht.")
        t["nachrichten"] = self.k.sp.alle("SELECT n, wer, text, zeit, bild, bericht!='' hat_bericht, offen FROM nachricht WHERE ticket=? ORDER BY n", nr)
        return t

    def gelesen(self, nr: int) -> None:
        if self.k.sp.tu("UPDATE ticket SET neu=0 WHERE nr=? AND neu=1", nr).rowcount:
            self.k.melde("tickets")

    @staticmethod
    def _pruefe(text: str, bild: str) -> tuple[str, str]:
        text = str(text or "").strip()
        if len(text) > MAX_TEXT:
            raise TicketFehler(f"Der Text ist zu lang. Erlaubt sind {MAX_TEXT} Zeichen.")
        bild = str(bild or "")
        bild = bild.split(",", 1)[1] if bild.startswith("data:image/jpeg;base64,") else bild
        if bild and (len(bild) > MAX_BILD or not bild.startswith("/9j/") or not re.fullmatch(r"[A-Za-z0-9+/=]+", bild)):
            raise TicketFehler("Das Bild lässt sich nicht verwenden.")
        return text, bild

    async def neu(self, art: str, betreff: str, text: str, bild: str = "", bericht: str = "") -> int:
        betreff = " ".join(str(betreff or "").split())
        text, bild = self._pruefe(text, bild)
        if art not in ARTEN:
            raise TicketFehler("Wähle Fehler, Frage oder Wunsch.")
        if not 3 <= len(betreff) <= MAX_BETREFF:
            raise TicketFehler("Der Betreff braucht 3 bis 80 Zeichen.")
        inhalt = ""
        if bericht:
            b = self.k.sp.eine("SELECT inhalt FROM bericht WHERE nummer=?", bericht)
            if not b:
                raise TicketFehler("Diesen Bericht gibt es nicht mehr.")
            inhalt = b["inhalt"]
        if not (text or bild or inhalt):
            raise TicketFehler("Schreib kurz dazu, worum es geht.")
        jetzt = int(time.time())
        nr = self.k.sp.tu("INSERT INTO ticket(art, betreff, angelegt, geaendert) VALUES(?,?,?,?)", art, betreff, jetzt, jetzt).lastrowid
        self.k.sp.tu("INSERT INTO nachricht(ticket, n, wer, text, zeit, bild, bericht, offen) VALUES(?,1,'ich',?,?,?,?,1)", nr, text, jetzt, bild, inhalt)
        await self.sende_offene()
        return nr

    async def antworte(self, nr: int, text: str, bild: str = "") -> None:
        t = self.eines(nr)
        text, bild = self._pruefe(text, bild)
        if not (text or bild):
            raise TicketFehler("Die Antwort ist leer.")
        n, jetzt = max(x["n"] for x in t["nachrichten"]) + 1, int(time.time())
        self.k.sp.tu("INSERT INTO nachricht(ticket, n, wer, text, zeit, bild, offen) VALUES(?,?,'ich',?,?,?,1)", nr, n, text, jetzt, bild)
        self.k.sp.tu("UPDATE ticket SET geaendert=? WHERE nr=?", jetzt, nr)
        await self.sende_offene()

    async def sende_offene(self) -> None:
        """Was noch nicht angekommen ist. Ohne Verbindung bleibt es liegen und geht später raus."""
        async with self.schloss:
            for m in self.k.sp.alle("SELECT m.*, t.id tid, t.art, t.betreff FROM nachricht m JOIN ticket t ON t.nr=m.ticket WHERE m.offen=1 ORDER BY m.zeit, m.ticket, m.n"):
                a = self._ausweis(True)
                d = {**a, "text": m["text"], "image": m["bild"], "nonce": f"{m['ticket']}-{m['n']}-{m['zeit']}"}
                if m["tid"]:
                    code, r = await self._ruf("/tickets/reply", {**d, "id": m["tid"]})
                elif m["n"] == 1:
                    code, r = await self._ruf("/tickets/new", {**d, "subject": m["betreff"], "cat": m["art"], "version": self.k.version, "laeuft": self.k.laeuft_auf,
                                                               "bericht": json.loads(m["bericht"]) if m["bericht"] else None})
                else:
                    continue
                if code == 200 and r.get("ok"):
                    self.k.sp.tu("UPDATE nachricht SET offen=0 WHERE ticket=? AND n=?", m["ticket"], m["n"])
                    self.k.sp.tu("UPDATE ticket SET fehler='', status=CASE WHEN status IN ('wartet_versand','geloest','wartet') THEN 'offen' ELSE status END, id=CASE WHEN id='' THEN ? ELSE id END WHERE nr=?", str(r.get("id", ""))[:20], m["ticket"])
                else:
                    self.k.sp.tu("UPDATE ticket SET fehler=? WHERE nr=?", WORTE.get(str(r.get("error")), "Noch nicht gesendet. Der Server versucht es von selbst weiter."), m["ticket"])
                    if code in (0, 404, 429) or code >= 500:
                        break
        self.k.melde("tickets")

    async def abholen(self, sofort: bool = False) -> None:
        a = self._ausweis()
        if not a or not self.k.sp.eine("SELECT 1 x FROM ticket WHERE id!=''") or (time.monotonic() - self.letzter_abruf < (20 if sofort else 890) and self.letzter_abruf):
            return
        self.letzter_abruf = time.monotonic()
        code, r = await self._ruf("/tickets/poll", {**a, "since": self.k.sp.wert("ticket.seit", 0)})
        if code != 200 or not isinstance(r.get("tickets"), list):
            return
        neu = False
        for t in r["tickets"][:50]:
            hier = self.k.sp.eine("SELECT * FROM ticket WHERE id=?", str(t.get("id", "")))
            if not hier:
                continue
            for m in t.get("msgs", [])[:200]:
                if m.get("who") != "dev" or self.k.sp.eine("SELECT 1 x FROM nachricht WHERE ticket=? AND wer=?", hier["nr"], f"dev:{int(m['n'])}"):
                    continue
                n = self.k.sp.eine("SELECT MAX(n) n FROM nachricht WHERE ticket=?", hier["nr"])["n"] + 1
                self.k.sp.tu("INSERT INTO nachricht(ticket, n, wer, text, zeit) VALUES(?,?,?,?,?)", hier["nr"], n, f"dev:{int(m['n'])}", str(m.get("text", ""))[:4000], int(m.get("ts", time.time())))
                self.k.sp.tu("UPDATE ticket SET neu=1, geaendert=? WHERE nr=?", int(m.get("ts", time.time())), hier["nr"])
                neu = True
            status = t.get("status") if t.get("status") in ("offen", "arbeit", "wartet", "geloest") else hier["status"]
            behoben = str(t.get("fixed") or "")[:16]
            if status != hier["status"] or behoben != hier["behoben"]:
                self.k.sp.tu("UPDATE ticket SET status=?, behoben=?, neu=MAX(neu, ?) WHERE nr=?", status, behoben, int(bool(behoben) and behoben != hier["behoben"]), hier["nr"])
                neu = True
        if isinstance(r.get("now"), int):
            self.k.sp.setze("ticket.seit", r["now"])
        self.k.sp.setze("ticket.abwesend", str(r.get("away") or "")[:200])
        if neu:
            self.k.melde("tickets")

    async def schliesse(self, nr: int) -> None:
        t = self.eines(nr)
        if t["id"]:
            code, r = await self._ruf("/tickets/close", {**self._ausweis(True), "id": t["id"]})
            if code != 200 and r.get("error") != "unbekannt":
                raise TicketFehler("Das hat gerade nicht geklappt. Versuch es später noch einmal.")
        self.k.sp.tu("UPDATE ticket SET status='geloest', neu=0 WHERE nr=?", nr)
        self.k.sp.tu("UPDATE nachricht SET offen=0 WHERE ticket=?", nr)
        self.k.melde("tickets")

    async def vergiss(self) -> None:
        """Alle Tickets löschen, erst beim Entwickler, dann hier. Danach gibt es auch eine neue Nummer."""
        if (a := self._ausweis()) and self.k.sp.eine("SELECT 1 x FROM ticket WHERE id!=''"):
            code, _ = await self._ruf("/tickets/forget", a)
            if code != 200:
                raise TicketFehler("Der Worker ist nicht erreichbar. Es wurde noch nichts gelöscht.")
        self.k.sp.tu("DELETE FROM ticket")
        for n in ("ticket.ausweis", "ticket.seit"):
            self.k.sp.tu("DELETE FROM einstellung WHERE name=?", n)
        self.k.melde("tickets")

    # ---- Version und Abstürze, nur mit Zustimmung
    async def melde_stand(self) -> None:
        sp = self.k.sp
        if not self.k.e["melden"]:
            return
        nummer = sp.wert("melde.nummer")
        if not nummer:
            nummer = secrets.token_hex(8)
            sp.setze("melde.nummer", nummer)
        tag = time.strftime("%Y-%m-%d", time.gmtime())
        if sp.wert("melde.tag") != tag:
            code, _ = await self._ruf("/stand", {"nr": nummer, "version": self.k.version, "kanal": self.k.e["kanal"], "laeuft": self.k.laeuft_auf})
            if code != 200:
                return
            sp.setze("melde.tag", tag)
        bis = sp.wert("melde.absturz", 0)
        for a in reversed(lies_json(self.k.daten / "starter" / "abstuerze.json", []) or []):
            if a["zeit"] <= bis:
                continue
            code, _ = await self._ruf("/absturz", {"nr": nummer, "version": a["version"], "laeuft": self.k.laeuft_auf, "zeilen": [z.replace(str(self.k.daten), "<daten>")[:300] for z in a["zeilen"]][-20:]})
            if code != 200:
                return
            sp.setze("melde.absturz", a["zeit"])

    async def melden_aus(self) -> None:
        """Zustimmung zurückgenommen: auch beim Entwickler löschen."""
        if n := self.k.sp.wert("melde.nummer"):
            await self._ruf("/vergiss", {"nr": n})
            for x in ("melde.nummer", "melde.tag"):
                self.k.sp.tu("DELETE FROM einstellung WHERE name=?", x)

    async def takt(self) -> None:
        if self.k.sp.eine("SELECT 1 x FROM nachricht WHERE offen=1"):
            letzte = getattr(self, "_versuch", 0.0)
            if time.monotonic() - letzte > 600 or not letzte:
                self._versuch = time.monotonic()
                await self.sende_offene()
        await self.abholen()
        await self.melde_stand()
