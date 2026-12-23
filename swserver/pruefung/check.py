"""Fehler-Check: Punkte, Prüfkette und Bericht.

Jeder Punkt ist eine Funktion. Einen Punkt ohne Prüfung kann es so nicht geben.
Eine Prüfung liest nur und gibt Glieder zurück. Das erste Glied, das nicht stimmt, ist das Ergebnis.
"""
from __future__ import annotations

import asyncio
import email.utils
import json
import re
import secrets
import shutil
import time
from dataclasses import dataclass

import aiohttp

from starter.paket import lade_schluessel, lies_json
from starter.sicherung import liste as sicherungen
from starter.sicherung import pruefe_datei

FORM = 1
MAX_ZEICHEN = 40_000
GRUPPEN = {"anzeige": "Anzeige und Bedienung", "server": "Server und Updates"}


@dataclass
class Glied:
    name: str
    text: str
    ok: bool | None = True          # None: ließ sich nicht prüfen
    schuld: str = "programm"        # einstellung | geraet | programm
    loesung: str = ""
    aktion: dict | None = None      # {"titel", "ziel"} oder {"titel", "geraet": {…}}


PUNKTE: dict[str, dict] = {}


def punkt(i: str, titel: str, was: str, messung: str = ""):
    def w(f):
        PUNKTE[i] = {"id": i, "gruppe": i.split(".")[0], "titel": titel, "was": was, "messung": messung, "f": f}
        return f
    return w


def zahl(m: dict, k: str, sonst: float = -1) -> float:
    v = m.get(k)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else sonst


def _wege(m: dict) -> Glied:
    p = zahl(m, "ping")
    if p < 0:
        return Glied("Verbindung", "nicht gemessen", None)
    return Glied("Verbindung", f"Antwort nach {p:.0f} ms", p < 1500, "geraet", "Die Verbindung zum Server ist langsam. Prüfe das WLAN an dieser Stelle.")


def _browserfehler(m: dict) -> Glied:
    f = [str(x)[:200] for x in m.get("fehler", []) if x][:5] if isinstance(m.get("fehler"), list) else []
    return Glied("Seite", f"Fehler im Browser: {f[0]}" if f else "keine Fehler im Browser", not f, "programm")


def _abstuerze(k, stunden: int = 24) -> list[dict]:
    a = lies_json(k.daten / "starter" / "abstuerze.json", []) or []
    return [x for x in a if time.time() - x["zeit"] < stunden * 3600]


def _platz(k) -> Glied:
    d = shutil.disk_usage(k.daten)
    frei = d.free / 1e9
    return Glied("Speicherplatz", f"{frei:.1f} von {d.total / 1e9:.0f} GB frei", d.free > 300e6, "geraet", "Der Speicher ist fast voll. Vergrößere den Container oder lösche alte Dateien darin.")


def _laeuft(k) -> Glied:
    a = _abstuerze(k)
    return Glied("Programm", f"{len(a)} Abstürze in 24 Stunden" if a else f"läuft seit {dauer(time.time() - k.seit)}", not a, "programm")


def dauer(s: float) -> str:
    s = int(s)
    for teil, ein, mehr in ((86400, "Tag", "Tagen"), (3600, "Stunde", "Stunden"), (60, "Minute", "Minuten")):
        if s >= teil:
            n = s // teil
            return f"{n} {ein if n == 1 else mehr}"
    return "weniger als einer Minute"


# ---------------------------------------------------------------- Anzeige und Bedienung
@punkt("anzeige.laedt", "Seite lädt nicht", "Antwortzeit, Fehler im Browser", "seite")
async def _(k, m):
    t = zahl(m, "laden")
    return [_wege(m), Glied("Server", "Datenbank ist lesbar", k.sp.pruefe()), _browserfehler(m),
            Glied("Aufbau", f"erste Anzeige nach {t / 1000:.1f} s".replace(".", ",") if t >= 0 else "nicht gemessen", None if t < 0 else t < 6000, "programm")]


@punkt("anzeige.langsam", "Seite ist langsam oder ruckelt", "Messung, 15 Sekunden lang", "ruckeln")
async def _(k, m):
    b, glas = zahl(m, "bilder"), m.get("glas")
    g = Glied("Darstellung", f"{b:.0f} Bilder pro Sekunde" if b >= 0 else "nicht gemessen", None if b < 0 else b >= 40)
    if g.ok is False and glas != "dicht":
        g.schuld, g.loesung = "einstellung", "Das Gerät schafft die durchsichtigen Karten nicht flüssig. Mit dichten Karten läuft es ruhiger."
        g.aktion = {"titel": "Dichte Karten einschalten", "geraet": {"glas": "dicht"}}
    elif g.ok is False:
        g.schuld, g.loesung = "geraet", "Auch mit dichten Karten ruckelt es. Vermutlich ist das Gerät ausgelastet."
    return [_wege(m), _browserfehler(m), g]


@punkt("anzeige.text", "Text ist abgeschnitten", "Messung auf der Seite", "text")
async def _(k, m):
    a = m.get("abgeschnitten") if isinstance(m.get("abgeschnitten"), list) else None
    breite, schrift = zahl(m, "breite"), zahl(m, "schrift", 16)
    return [Glied("Gerät", f"{breite:.0f} Punkte breit, Schrift {schrift:.0f}", breite < 0 or breite >= 320, "geraet", "Das Fenster ist sehr schmal. Ab 320 Punkten passt alles."),
            Glied("Seite", "nicht gemessen" if a is None else f"{len(a)} Stellen zu lang, zuerst {str(a[0])[:80]}" if a else "keine abgeschnittene Stelle gefunden", None if a is None else not a, "programm")]


@punkt("anzeige.knopf", "Knopf ohne Wirkung", "Ein Tipp wird aufgezeichnet", "tipp")
async def _(k, m):
    t = m.get("tipp") if isinstance(m.get("tipp"), dict) else None
    if not t:
        return [Glied("Tipp", "Es wurde kein Tipp aufgezeichnet.", None)]
    return [Glied("Tipp", f"angekommen auf: {str(t.get('ziel', ''))[:80]}", bool(t.get("knopf")), "geraet", "Der Tipp ging neben den Knopf. Versuche es etwas weiter in der Mitte."),
            Glied("Knopf", "ist gesperrt" if t.get("gesperrt") else "ist bereit", not t.get("gesperrt"), "einstellung", "Der Knopf ist gerade gesperrt. Meist fehlt eine Angabe, oder deine Rolle darf das nicht."),
            Glied("Server", f"Antwort {int(zahl(t, 'antwort', 0))}" if zahl(t, "antwort", 0) else "keine Anfrage gesendet", zahl(t, "antwort", 0) < 400), _browserfehler(m),
            Glied("Wirkung", "Seite hat sich geändert" if t.get("wirkung") else "nichts hat sich geändert", bool(t.get("wirkung")), "programm")]


@punkt("anzeige.alt", "Werte sind veraltet", "Verbindung zum Server", "seite")
async def _(k, m):
    ab = abs(zahl(m, "uhr", 0) / 1000 - time.time()) if zahl(m, "uhr", 0) else 0
    v = str(m.get("version") or "")
    return [_wege(m), Glied("Live-Verbindung", "steht" if m.get("live") else "ist unterbrochen", bool(m.get("live")), "geraet", "Die Live-Verbindung fehlt. Oft hilft es, die Seite neu zu laden.", {"titel": "Seite neu laden", "ziel": "neu"}),
            Glied("Oberfläche", f"Stand {v or 'unbekannt'}, Server {k.version}", not v or v == k.version, "geraet", "Im Browser liegt noch die alte Oberfläche.", {"titel": "Seite neu laden", "ziel": "neu"}),
            Glied("Uhrzeit", "stimmt überein" if ab < 90 else f"weicht um {dauer(ab)} ab", ab < 90, "geraet", "Die Uhren von Gerät und Server gehen auseinander. Stelle beide auf automatisch.")]


@punkt("anzeige.lesbar", "Schlecht zu lesen", "Schrift, Farben, Bildschirmfoto", "seite")
async def _(k, m):
    s = zahl(m, "schrift", 16)
    g = Glied("Karten", "dicht" if m.get("glas") == "dicht" else "durchsichtig", m.get("glas") == "dicht", "einstellung", "Dichte Karten sind besser zu lesen, weil kein Bild durchscheint.", {"titel": "Dichte Karten einschalten", "geraet": {"glas": "dicht"}})
    return [Glied("Schrift", f"Größe {s:.0f}", s >= 14, "einstellung", "Im Browser ist eine kleine Schrift eingestellt."), g,
            Glied("Anzeige", "Das sieht nur dein Auge. Häng bitte ein Bildschirmfoto an ein Ticket.", None)]


# ---------------------------------------------------------------- Server und Updates
@punkt("server.erreichbar", "Server ist zeitweise nicht erreichbar", "Starter, Abstürze, Verbindung", "seite")
async def _(k, m):
    return [_platz(k), _laeuft(k), _wege(m)]


@punkt("server.update", "Update schlägt fehl", "Protokoll des Starters")
async def _(k, m):
    e = (k.updates.zustand().get("ergebnis") or {})
    r = [_platz(k), Glied("Schlüssel", "hinterlegt" if lade_schluessel().get(k.e["kanal"]) else "fehlt für diesen Kanal", bool(lade_schluessel().get(k.e["kanal"])), "programm")]
    if not e:
        return [*r, Glied("Letztes Update", "Es gab noch keines.", None)]
    return [*r, Glied("Letztes Update", "hat geklappt" if e.get("ok") else str(e.get("grund", "fehlgeschlagen")), bool(e.get("ok")), "programm",
                      f"Die alte Version läuft weiter, es ist nichts verloren. {e.get('version', '')} wird übersprungen." if e.get("zeilen") else "")]


@punkt("server.suche", "Update wird nicht gefunden", "Kanal, Abruf, Uhrzeit")
async def _(k, m):
    r = [Glied("Einstellung", "sucht von selbst" if k.e["suchen"] else "Suche ist aus", k.e["suchen"], "einstellung", "Die Suche nach Updates ist ausgeschaltet.", {"titel": "Zum Update-Center", "ziel": "updates"})]
    try:
        async with k.http.get(f"{k.updates.basis}/{k.e['kanal']}.json", timeout=aiohttp.ClientTimeout(total=12)) as a:
            da = email.utils.parsedate_to_datetime(a.headers["Date"]).timestamp() if a.headers.get("Date") else time.time()
            r.append(Glied("GitHub", "erreichbar" if a.status == 200 else f"antwortet mit {a.status}", a.status in (200, 404), "geraet", "GitHub antwortet gerade nicht richtig. Versuche es später noch einmal."))
            ab = abs(da - time.time())
            r.append(Glied("Uhrzeit", "stimmt" if ab < 300 else f"weicht um {dauer(ab)} ab", ab < 300, "geraet", "Die Uhr des Servers geht falsch."))
            r.append(Glied("Kanal", f"{k.e['kanal'].title()} hat eine Version" if a.status == 200 else f"In {k.e['kanal'].title()} gibt es noch keine Version", a.status == 200, "einstellung", "Wähle im Update-Center den anderen Kanal.", {"titel": "Zum Update-Center", "ziel": "updates"}))
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        return [*r, Glied("GitHub", "nicht erreichbar", False, "geraet", "Der Server kommt nicht ins Internet. Prüfe Netzwerk und DNS des Containers.")]
    s = await k.updates.pruefen()
    n = s["neu"]
    r.append(Glied("Prüfung", s["fehler"] or "Unterschrift und Paket stimmen", not s["fehler"], "programm"))
    r.append(Glied("Ergebnis", f"{n['version']} liegt bereit" + (", wurde aber übersprungen" if n["uebersprungen"] else "") if n else f"{k.version} ist die neueste Version", True))
    return r


@punkt("server.anmeldung", "Anmeldung oder Tablet-Code geht nicht", "Sperre, Benutzer, Uhrzeit")
async def _(k, m):
    b = k.benutzer.bremse
    zu = [x for x in list(b.fehl) if not b.frei(x)]
    l = k.benutzer.liste()
    return [Glied("Sperre", "nach fünf falschen Versuchen aktiv" if zu else "keine aktiv", not zu, "einstellung", "Nach 15 Minuten geht es von selbst weiter. Ein Admin kann inzwischen ein neues Passwort setzen.", {"titel": "Zu den Benutzern", "ziel": "benutzer"}),
            Glied("Benutzer", f"{len(l)} angelegt, {sum(x['sitzungen'] for x in l)} Geräte angemeldet", bool(l)),
            Glied("Datenbank", "ist lesbar", k.sp.pruefe())]


@punkt("server.einstellungen", "Einstellungen sind weg", "Verlauf, Sicherungen")
async def _(k, m):
    e = k.updates.zustand().get("ergebnis") or {}
    zurueck = e.get("sicherung") or (e.get("zurueck") and e.get("version"))
    neu = bool(zurueck) and time.time() - e.get("zeit", 0) < 14 * 86400
    s = sicherungen(k.daten / "sicherungen")
    n = k.sp.eine("SELECT COUNT(*) n FROM protokoll WHERE art='einstellung' AND zeit>?", int(time.time()) - 7 * 86400)["n"]
    return [Glied("Datenbank", "ist in Ordnung" if await asyncio.to_thread(pruefe_datei, k.sp.pfad) else "ist beschädigt", await asyncio.to_thread(pruefe_datei, k.sp.pfad), "geraet", "Spiele die letzte Sicherung ein.", {"titel": "Zu den Sicherungen", "ziel": "sicherungen"}),
            Glied("Zurückgegangen", "Ein älterer Stand wurde eingespielt" if neu else "nein", not neu, "einstellung", "Beim Zurückgehen oder Einspielen kommt auch der ältere Stand der Einstellungen zurück.", {"titel": "Zum Protokoll", "ziel": "protokoll"}),
            Glied("Änderungen", f"{n} in den letzten sieben Tagen", True),
            Glied("Sicherungen", f"{len(s)} vorhanden" if s else "noch keine", bool(s) or time.time() - k.seit < 86400, "programm")]


@punkt("server.speicher", "Speicher ist voll", "Platte, Datenbank, Sicherungen")
async def _(k, m):
    groesse = k.sp.pfad.stat().st_size / 1e6
    s = sum(x["groesse"] for x in sicherungen(k.daten / "sicherungen")) / 1e6
    return [_platz(k), Glied("Datenbank", f"{groesse:.1f} MB".replace(".", ","), groesse < 500, "programm"), Glied("Sicherungen", f"{s:.1f} MB".replace(".", ","), s < 5000, "programm")]


@punkt("server.neustart", "Nach dem Neustart fehlt etwas", "Startprotokoll, Datenbank")
async def _(k, m):
    ok = await asyncio.to_thread(pruefe_datei, k.sp.pfad)
    return [Glied("Datenbank", "ist in Ordnung" if ok else "ist beschädigt", ok, "geraet", "Spiele die letzte Sicherung ein.", {"titel": "Zu den Sicherungen", "ziel": "sicherungen"}),
            Glied("Benutzer", "sind da", bool(k.benutzer.liste())), _laeuft(k), Glied("Dienste", ", ".join(k.dienste_fehler) or "alle gestartet", not k.dienste_fehler)]


# ---------------------------------------------------------------- Lauf und Bericht
ERGEBNIS = {"einstellung": "Es liegt an einer Einstellung", "geraet": "Es liegt am Gerät oder am Netz", "programm": "Verdacht auf Programmfehler", "nichts": "Nichts gefunden"}


def katalog() -> list[dict]:
    return [{"id": g, "titel": t, "punkte": [{k: v for k, v in p.items() if k != "f"} for p in PUNKTE.values() if p["gruppe"] == g]} for g, t in GRUPPEN.items()]


async def pruefe(k, i: str, mess: dict) -> dict:
    p = PUNKTE[i]
    try:
        kette = await asyncio.wait_for(p["f"](k, mess), 45)
    except Exception as err:  # noqa: BLE001 – ein Fehler in der Prüfung ist selbst ein Fund
        kette = [Glied("Prüfung", f"abgebrochen ({type(err).__name__})", False)]
    fund = next((g for g in kette if g.ok is False), None)
    art = fund.schuld if fund else "nichts"
    return {"punkt": i, "titel": p["titel"], "ergebnis": art, "ueberschrift": ERGEBNIS[art],
            "text": (fund.loesung or f"{fund.name}: {fund.text}.") if fund else "Alle Prüfungen sind in Ordnung. Tritt es wieder auf, sende bitte ein Ticket.",
            "aktion": fund.aktion if fund else None, "kette": [{"name": g.name, "text": g.text, "ok": g.ok} for g in kette]}


async def pruefe_alles(k, mess: dict) -> dict:
    funde = [r for i in PUNKTE if PUNKTE[i]["messung"] in ("", "seite") and i != "anzeige.lesbar" and (r := await pruefe(k, i, mess))["ergebnis"] != "nichts"]
    art = next((a for a in ("programm", "geraet", "einstellung") if any(f["ergebnis"] == a for f in funde)), "nichts")
    return {"punkt": "alles", "titel": "Alles geprüft", "ergebnis": art, "ueberschrift": f"{len(funde)} Auffälligkeiten" if len(funde) > 1 else funde[0]["ueberschrift"] if funde else ERGEBNIS["nichts"],
            "text": funde[0]["text"] if len(funde) == 1 else "" if funde else "Alles, was sich ohne deine Hilfe prüfen lässt, ist in Ordnung.",
            "aktion": funde[0]["aktion"] if len(funde) == 1 else None,
            "kette": [{"name": f["titel"], "text": next(g for g in f["kette"] if g["ok"] is False)["text"], "ok": False} for f in funde]}


IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b|\b(?:[0-9a-f]{0,4}:){3,7}[0-9a-f]{0,4}\b", re.I)
MAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def verdecke(k, x):
    """Benutzernamen, Adressen und Pfade aus allem entfernen, was den Server verlassen könnte."""
    namen = [(re.compile(r"(?<!\w)" + re.escape(b["name"]) + r"(?!\w)", re.I), f"Benutzer {chr(65 + n % 26)}") for n, b in enumerate(k.benutzer.liste())]
    def f(v):
        if isinstance(v, str):
            for r, ers in namen:
                v = r.sub(ers, v)
            return MAIL.sub("<E-Mail>", IP.sub("<Adresse>", v)).replace(str(k.daten), "<daten>")
        if isinstance(v, dict):
            return {a: f(b) for a, b in v.items()}
        if isinstance(v, list):
            return [f(a) for a in v]
        return v
    return f(x)


ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
MESS_FELDER = {"ping", "laden", "bilder", "breite", "hoehe", "schrift", "glas", "design", "live", "version", "uhr", "fehler", "abgeschnitten", "tipp", "geraet", "seite"}


def sauber(m: object) -> dict:
    """Vom Browser kommen nur bekannte Felder in begrenzter Länge weiter."""
    def kurz(v, tief=0):
        if isinstance(v, str):
            return v[:300]
        if isinstance(v, (bool, int, float)) or v is None:
            return v
        if isinstance(v, list) and tief < 2:
            return [kurz(x, tief + 1) for x in v[:20]]
        if isinstance(v, dict) and tief < 2:
            return {str(a)[:30]: kurz(b, tief + 1) for a, b in list(v.items())[:12]}
        return None
    return {k: kurz(v) for k, v in m.items() if k in MESS_FELDER} if isinstance(m, dict) else {}


def bericht(k, r: dict, mess: dict) -> dict:
    nummer = "FC-" + "".join(secrets.choice(ALPHABET) for _ in range(4))
    while k.sp.eine("SELECT 1 x FROM bericht WHERE nummer=?", nummer):
        nummer = "FC-" + "".join(secrets.choice(ALPHABET) for _ in range(4))
    prot = [{"zeit": p["zeit"], "art": p["art"], "text": p["text"], "weil": p["weil"]} for p in k.p.lies(0, 25) if p["art"] != "anmeldung"]
    b = {"form": FORM, "nummer": nummer, "zeit": int(time.time()), "version": k.version, "laeuft": k.laeuft_auf, "punkt": r["punkt"], "titel": r["titel"], "ergebnis": r["ergebnis"],
         "kette": r["kette"], "gemessen": mess, "einstellungen": {x: v for x, v in k.e.alle().items() if x != "zeitzone"},
         "update": {x: (k.updates.zustand().get("ergebnis") or {}).get(x) for x in ("ok", "version", "grund", "zeilen")}, "protokoll": prot}
    b = verdecke(k, b)
    while len(json.dumps(b, ensure_ascii=False)) > MAX_ZEICHEN and b["protokoll"]:      # ganze Zeilen weglassen, nie mitten im Text abschneiden
        b["protokoll"].pop()
        b["gekuerzt"] = True
    k.sp.tu("INSERT INTO bericht(nummer, zeit, punkt, ergebnis, inhalt) VALUES(?,?,?,?,?)", nummer, b["zeit"], r["punkt"], r["ergebnis"], json.dumps(b, ensure_ascii=False))
    k.sp.tu("DELETE FROM bericht WHERE zeit<? OR nummer NOT IN (SELECT nummer FROM bericht ORDER BY zeit DESC, rowid DESC LIMIT 50)", int(time.time()) - 30 * 86400)
    return b
