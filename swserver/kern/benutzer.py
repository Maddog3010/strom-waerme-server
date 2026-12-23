"""Anmeldung: Admin, Familie, Tablet. Passwörter mit scrypt, Sitzungen nur als Prüfsumme gespeichert."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time

from .speicher import Speicher

ROLLEN = ("admin", "familie", "tablet")
MIN_PASSWORT = 10
SITZUNG_TAGE = {"admin": 60, "familie": 180, "tablet": 3650}
CODE_MINUTEN = 10


class Abgelehnt(Exception):
    pass


def _hash(passwort: str, salz: bytes) -> bytes:
    return hashlib.scrypt(passwort.encode(), salt=salz, n=2**14, r=8, p=1, maxmem=64 * 1024 * 1024)


def mach_hash(passwort: str) -> str:
    salz = os.urandom(16)
    return base64.b64encode(salz).decode() + "$" + base64.b64encode(_hash(passwort, salz)).decode()


def stimmt(passwort: str, gespeichert: str) -> bool:
    try:
        salz, h = (base64.b64decode(x) for x in gespeichert.split("$"))
    except ValueError:
        return False
    return hmac.compare_digest(_hash(passwort, salz), h)


_BLIND = mach_hash(secrets.token_hex(8))
_t = lambda token: hashlib.sha256(token.encode()).hexdigest()  # noqa: E731


class Bremse:
    """Höchstens fünf Fehlversuche in 15 Minuten, danach Pause."""

    def __init__(self, zahl: int = 5, fenster: int = 900) -> None:
        self.zahl, self.fenster, self.fehl = zahl, fenster, {}

    def frei(self, wer: str) -> bool:
        jetzt = time.monotonic()
        self.fehl = {k: w for k, v in self.fehl.items() if (w := [x for x in v if jetzt - x < self.fenster])}
        return len(self.fehl.get(wer, [])) < self.zahl

    def daneben(self, wer: str) -> None:
        self.fehl.setdefault(wer, []).append(time.monotonic())

    def gut(self, wer: str) -> None:
        self.fehl.pop(wer, None)


class Benutzer:
    def __init__(self, sp: Speicher) -> None:
        self.sp = sp
        self.bremse = Bremse()
        self.codes: dict[str, tuple[int, float]] = {}  # Kopplungs-Code → (Tablet, gültig bis)

    # ---- Einrichtung
    @property
    def eingerichtet(self) -> bool:
        return bool(self.sp.eine("SELECT 1 x FROM benutzer WHERE rolle='admin'"))

    def einrichtungs_code(self) -> str:
        code = self.sp.wert("einrichtungs_code")
        if not code:
            code = f"{secrets.randbelow(10**6):06d}"
            self.sp.setze("einrichtungs_code", code)
        return code

    def richte_ein(self, code: str, name: str, passwort: str) -> str:
        if self.eingerichtet:
            raise Abgelehnt("Der Server ist schon eingerichtet.")
        if not self.bremse.frei("einrichten"):
            raise Abgelehnt("Zu viele Versuche. Warte 15 Minuten.")
        if not hmac.compare_digest("".join(filter(str.isdigit, code))[:12], self.einrichtungs_code()):
            self.bremse.daneben("einrichten")
            raise Abgelehnt("Der Einrichtungs-Code stimmt nicht.")
        i = self.lege_an(name, "admin", passwort)
        self.sp.tu("DELETE FROM einstellung WHERE name='einrichtungs_code'")
        return self._sitzung(i)

    # ---- Verwaltung
    def lege_an(self, name: str, rolle: str, passwort: str = "") -> int:
        name = " ".join(str(name).split())[:40]
        if len(name) < 2:
            raise Abgelehnt("Der Name ist zu kurz.")
        if rolle not in ROLLEN:
            raise Abgelehnt("Diese Rolle gibt es nicht.")
        if rolle != "tablet":
            self._pruefe_passwort(passwort)
        if self.sp.eine("SELECT 1 x FROM benutzer WHERE name=?", name):
            raise Abgelehnt("Diesen Namen gibt es schon.")
        h = mach_hash(passwort) if rolle != "tablet" else ""
        return self.sp.tu("INSERT INTO benutzer(name, rolle, passwort, angelegt) VALUES(?,?,?,?)", name, rolle, h, int(time.time())).lastrowid

    @staticmethod
    def _pruefe_passwort(p: str) -> None:
        if not isinstance(p, str) or len(p) < MIN_PASSWORT:
            raise Abgelehnt(f"Das Passwort braucht mindestens {MIN_PASSWORT} Zeichen.")
        if len(p) > 200:
            raise Abgelehnt("Das Passwort ist zu lang.")

    def liste(self) -> list[dict]:
        return self.sp.alle("SELECT b.id, b.name, b.rolle, b.angelegt, b.zuletzt, (SELECT COUNT(*) FROM sitzung s WHERE s.benutzer=b.id) sitzungen FROM benutzer b ORDER BY b.id")

    def loesche(self, i: int) -> dict:
        b = self.sp.eine("SELECT * FROM benutzer WHERE id=?", i)
        if not b:
            raise Abgelehnt("Diesen Benutzer gibt es nicht.")
        if b["rolle"] == "admin" and self.sp.eine("SELECT COUNT(*) n FROM benutzer WHERE rolle='admin'")["n"] < 2:
            raise Abgelehnt("Der letzte Admin kann nicht gelöscht werden.")
        self.sp.tu("DELETE FROM benutzer WHERE id=?", i)
        return b

    def neues_passwort(self, i: int, passwort: str, behalte: str = "") -> dict:
        b = self.sp.eine("SELECT * FROM benutzer WHERE id=? AND rolle!='tablet'", i)
        if not b:
            raise Abgelehnt("Diesen Benutzer gibt es nicht.")
        self._pruefe_passwort(passwort)
        self.sp.tu("UPDATE benutzer SET passwort=? WHERE id=?", mach_hash(passwort), i)
        self.sp.tu("DELETE FROM sitzung WHERE benutzer=? AND hash!=?", i, _t(behalte))
        return b

    def pruefe_passwort_von(self, i: int, passwort: str) -> bool:
        b = self.sp.eine("SELECT passwort FROM benutzer WHERE id=?", i)
        return bool(b) and stimmt(passwort, b["passwort"])

    # ---- Anmelden
    def _sitzung(self, i: int) -> str:
        token, jetzt = secrets.token_urlsafe(32), int(time.time())
        self.sp.tu("INSERT INTO sitzung(hash, benutzer, angelegt, zuletzt) VALUES(?,?,?,?)", _t(token), i, jetzt, jetzt)
        self.sp.tu("UPDATE benutzer SET zuletzt=? WHERE id=?", jetzt, i)
        return token

    def melde_an(self, name: str, passwort: str, von: str) -> str:
        wer = str(name).strip().lower()[:40]
        if not self.bremse.frei("n:" + wer) or not self.bremse.frei("a:" + von):
            raise Abgelehnt("Zu viele Versuche. Warte 15 Minuten.")
        b = self.sp.eine("SELECT * FROM benutzer WHERE name=? AND rolle!='tablet'", wer)
        ok = stimmt(str(passwort)[:200], b["passwort"] if b else _BLIND)  # gleich lange rechnen, ob es den Namen gibt oder nicht
        if not (b and ok):
            self.bremse.daneben("n:" + wer)
            self.bremse.daneben("a:" + von)
            raise Abgelehnt("Name oder Passwort stimmt nicht.")
        self.bremse.gut("n:" + wer)
        self.bremse.gut("a:" + von)
        return self._sitzung(b["id"])

    def tablet_code(self, i: int) -> str:
        if not self.sp.eine("SELECT 1 x FROM benutzer WHERE id=? AND rolle='tablet'", i):
            raise Abgelehnt("Dieses Tablet gibt es nicht.")
        self.codes = {c: (t, z) for c, (t, z) in self.codes.items() if t != i and z > time.monotonic()}
        code = f"{secrets.randbelow(10**8):08d}"
        self.codes[code] = (i, time.monotonic() + CODE_MINUTEN * 60)
        return code

    def kopple(self, code: str, von: str) -> str:
        if not self.bremse.frei("k:" + von) or not self.bremse.frei("koppeln"):
            raise Abgelehnt("Zu viele Versuche. Warte 15 Minuten.")
        t, bis = self.codes.pop("".join(filter(str.isdigit, str(code))), (0, 0.0))
        if not t or bis < time.monotonic():
            self.bremse.daneben("k:" + von)
            self.bremse.daneben("koppeln")
            raise Abgelehnt("Der Code stimmt nicht oder ist abgelaufen.")
        return self._sitzung(t)

    def wer(self, token: str) -> dict | None:
        if not token:
            return None
        r = self.sp.eine("SELECT s.hash, s.zuletzt gesehen, b.id, b.name, b.rolle FROM sitzung s JOIN benutzer b ON b.id=s.benutzer WHERE s.hash=?", _t(token))
        if not r:
            return None
        jetzt = int(time.time())
        if jetzt - r["gesehen"] > SITZUNG_TAGE[r["rolle"]] * 86400:
            self.sp.tu("DELETE FROM sitzung WHERE hash=?", r["hash"])
            return None
        if jetzt - r["gesehen"] > 3600:
            self.sp.tu("UPDATE sitzung SET zuletzt=? WHERE hash=?", jetzt, r["hash"])
            self.sp.tu("UPDATE benutzer SET zuletzt=? WHERE id=?", jetzt, r["id"])
        return {"id": r["id"], "name": r["name"], "rolle": r["rolle"]}

    def melde_ab(self, token: str) -> None:
        self.sp.tu("DELETE FROM sitzung WHERE hash=?", _t(token))
