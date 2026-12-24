"""Alte Werte: Der Server holt die Langzeitstatistik aus Home Assistant und rechnet sie wie eigene Werte.

Erst rechnen und zeigen, dann übernehmen. Eigene Messungen überschreibt er nie. Alles Übernommene ist markiert und lässt sich wieder entfernen.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import re
import time
from collections import deque

from ..verbindungen import arten
from ..verbindungen.dienst import LOG, Stoerung

VIERTEL, STUNDE = 900, 3600
ALT = 4                                                   # Kennzeichen in energie.art
ROLLEN = {"bezug": "Vom Netz", "einspeisung": "Ins Netz", "solar": "Solaranlage", "aus": "Aus dem Speicher", "ein": "In den Speicher"}
RATEN = {"bezug": (r"bezug|bezogen|import|consumption.*grid|grid.*consumption|zählerstand verbrauch|meter consumption", r"tag|heute|day|today|monat|month|jahr|year|kumul|accumul|einspeis|kosten|cost"),
         "einspeisung": (r"einspeis|eingespeist|export|meter production", r"tag|heute|day|today|monat|month|jahr|year|kumul|accumul|kosten|cost|bezug"),
         "solar": (r"(solar|pv|photovolt|wechselrichter|inverter|symo).*(total|gesamt|energie|energy|ertrag)|ertrag gesamt", r"tag|heute|day|today|monat|month|jahr|year|prognose|forecast")}


class Uebernahme:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.lauf: dict = {"art": "", "anteil": 0, "text": ""}
        self.aufgabe: asyncio.Task | None = None
        self._fertig: dict | None = None

    # ---- Welche Sensoren?
    def _leitung(self):
        ha = self.k.verb.ha
        if not ha or not ha.leitung or not ha.geladen:
            raise Stoerung("Home Assistant ist gerade nicht verbunden.")
        return ha, ha.leitung

    async def _statistiken(self) -> dict[str, dict]:
        ha, l = self._leitung()
        r = {}
        for x in await l.frage("recorder/list_statistic_ids"):
            i = x["statistic_id"]
            r[i] = {"id": i, "name": (x.get("name") or (ha._entitaet(i)["name"] if i in ha.zustaende or i in ha.register else i))[:80], "summe": bool(x.get("has_sum")), "klasse": x.get("unit_class") or "", "einheit": x.get("statistics_unit_of_measurement") or x.get("unit_of_measurement") or ""}
        return r

    async def quellen(self) -> dict:
        ha, l = self._leitung()
        s = await self._statistiken()
        wahl: dict[str, list[str]] = {n: [] for n in ROLLEN}
        preis, dashboard = "", False
        try:
            p = await l.frage("energy/get_prefs")
        except Stoerung:
            p = {}                                            # dort ist noch kein Energie-Dashboard eingerichtet
        dazu = lambda n, i: i in s and i not in wahl[n] and wahl[n].append(i)  # noqa: E731
        for q in p.get("energy_sources") or []:
            if q.get("type") == "grid":
                for f in [*(q.get("flow_from") or []), q]:            # neuere Versionen führen das Netz ohne Unterlisten
                    dazu("bezug", f.get("stat_energy_from"))
                for f in [*(q.get("flow_to") or []), q]:
                    dazu("einspeisung", f.get("stat_energy_to"))
                for f in [*(q.get("flow_from") or []), q]:
                    preis = preis or (f.get("entity_energy_price") if f.get("entity_energy_price") in s else "")
            elif q.get("type") == "solar":
                dazu("solar", q.get("stat_energy_from"))
            elif q.get("type") == "battery":
                dazu("aus", q.get("stat_energy_from"))
                dazu("ein", q.get("stat_energy_to"))
        dashboard = bool(wahl["bezug"])
        kwh = [x for x in s.values() if x["summe"] and x["klasse"] == "energy"]
        if not dashboard:                                     # raten, aber nur einen Sensor je Rolle
            for n, (ja, nein) in RATEN.items():
                t = [x["id"] for x in kwh if re.search(ja, f"{x['name']} {x['id']}", re.I) and not re.search(nein, x["name"], re.I)]
                wahl[n] = t[:1]
        preise = [x for x in s.values() if x["einheit"] in arten.PREIS and not x["summe"]]
        if not preis:
            preis = next((x["id"] for x in preise if arten._punkte(arten.PREISROLLE, {"name": x["name"], "id": x["id"], "bereich": "sensor", "einheit": x["einheit"], "zustand": "1"}) >= 10), "")
        return {"dashboard": dashboard, "wahl": wahl, "preis": preis, "rollen": ROLLEN, "sensoren": sorted(({"id": x["id"], "name": x["name"]} for x in kwh), key=lambda x: x["name"].lower()), "preise": [{"id": x["id"], "name": x["name"]} for x in preise],
                "verbraucher": [{"id": v["id"], "name": v["name"], "da": bool(self._statistik_von(v, s))} for v in self.k.verbraucher.liste()]}

    def _statistik_von(self, v: dict, s: dict) -> tuple[str, str] | None:
        """Zählerstand vor Leistung, denn der ist genauer."""
        ha = self.k.verb.ha
        ent = {e["e"]: e["id"] for e in ha.entitaeten(v["fremd"])}
        i, w = ent.get(v["zuordnung"].get("energie", "")), ent.get(v["zuordnung"].get("leistung", ""))
        return (i, "change") if i in s and s[i]["summe"] else (w, "mean") if w in s and not s[w]["summe"] else None

    def grenze(self) -> int:
        """Ab hier hat der Server selbst gezählt."""
        return (self.sp.eine(f"SELECT MIN(zeit) z FROM energie WHERE art&{ALT}=0") or {}).get("z") or int(time.time() // VIERTEL * VIERTEL)

    def stand(self) -> dict:
        x = self.sp.eine(f"SELECT MIN(zeit) von, MAX(zeit) bis, COUNT(*) n FROM energie WHERE art&{ALT}!=0")
        return {"lauf": self.lauf, "da": {"von": x["von"], "bis": x["bis"] + VIERTEL} if x["n"] else None, "grenze": self.grenze()}

    # ---- Rechnen
    def pruefe(self, wahl: dict, preis: str) -> None:
        if self.aufgabe and not self.aufgabe.done():
            raise Stoerung("Der Server liest schon. Warte, bis er fertig ist.")
        self._leitung()
        w = {n: [str(i) for i in (wahl.get(n) or [])][:12] for n in ROLLEN} if isinstance(wahl, dict) and all(isinstance(x, list) for x in wahl.values()) else {}
        if not w.get("bezug"):
            raise Stoerung("Wähle mindestens den Sensor für den Strom vom Netz.")
        alle = [i for l in w.values() for i in l]
        if len(alle) != len(set(alle)):
            raise Stoerung("Ein Sensor steht an zwei Stellen. Jeder darf nur einmal vorkommen.")
        self._fertig, self.lauf = None, {"art": "liest", "anteil": 0, "text": "Home Assistant wird gefragt"}
        self.aufgabe = asyncio.create_task(self._los(self._rechne(w, preis)))

    async def _los(self, f) -> None:
        try:
            await f
        except Stoerung as err:
            self.lauf = {"art": "fehler", "anteil": 0, "text": str(err)}
        except Exception:  # noqa: BLE001 – der Fehler gehört auf die Seite, nicht in einen stillen Task
            LOG.exception("Alte Werte: fehlgeschlagen")
            self.lauf = {"art": "fehler", "anteil": 0, "text": "Die Statistik aus Home Assistant hat ein unerwartetes Format."}

    async def _lies(self, ids: list[str], arten_: list[str], bis: int) -> dict[str, list[tuple[int, float]]]:
        """Stundenwerte in Abschnitten von zwei Monaten, damit keine Antwort zu groß wird."""
        _, l = self._leitung()
        zeit = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()  # noqa: E731
        feld, r = arten_[0], {i: [] for i in ids}
        m = await l.frage("recorder/statistics_during_period", start_time="2000-01-01T00:00:00+00:00", statistic_ids=ids, period="month", types=arten_)
        anfang = min((x["start"] / 1000 for v in m.values() for x in v), default=None)
        if anfang is None:
            return r
        t = int(anfang)
        while t < bis:
            e = min(bis, t + 61 * 86400)
            d = await l.frage("recorder/statistics_during_period", start_time=zeit(t), end_time=zeit(e), statistic_ids=ids, period="hour", types=arten_, units={"energy": "kWh", "power": "W"})
            for i, v in d.items():
                if i in r:
                    r[i] += [(int(x["start"] / 1000), float(x[feld])) for x in v if isinstance(x.get(feld), (int, float))]
            self.lauf = {**self.lauf, "anteil": round(min(1.0, (e - anfang) / max(1, bis - anfang)), 2)}
            t = e
        return r

    @staticmethod
    def stunden(zeilen: list[tuple[int, float]], weit: int = 72) -> tuple[dict[int, float], int]:
        """Zuwachs je Stunde. Fehlen Stunden, steckt ihr Verbrauch im nächsten Wert und wird auf sie verteilt."""
        r, vor, schlecht = {}, None, 0
        for t, c in sorted(dict(zeilen).items()):
            n = (t - vor) // STUNDE if vor is not None else 1
            n, vor = n if 1 <= n <= weit else 1, t
            if c < -.001 or c > 100 * n:                      # Zählertausch oder ein Sprung, den es nicht geben kann
                schlecht += 1
                continue
            for j in range(n):
                r[t - j * STUNDE] = r.get(t - j * STUNDE, 0.0) + max(c, 0.0) / n
        return r, schlecht

    async def _rechne(self, wahl: dict[str, list[str]], preis: str) -> None:
        s = await self._statistiken()
        if fremd := [i for l in wahl.values() for i in l if i not in s or not s[i]["summe"]]:
            raise Stoerung(f"Zu {fremd[0][:80]} gibt es in Home Assistant keine Statistik.")
        jetzt = int(time.time() // STUNDE * STUNDE)
        grenze = min(self.grenze(), jetzt)
        self.lauf = {**self.lauf, "text": "Netz, Sonne und Speicher werden gelesen"}
        roh = await self._lies([i for l in wahl.values() for i in l], ["change"], grenze + STUNDE)
        summe: dict[str, dict[int, float]] = {}
        schlecht = 0
        for n, l in wahl.items():
            summe[n] = {}
            for i in l:
                w, x = self.stunden(roh[i], 3 if n == "solar" else 72)      # ein Wechselrichter schläft nachts, sein erster Wert gehört in den Morgen
                schlecht += x
                for t, c in w.items():
                    summe[n][t] = summe[n].get(t, 0.0) + c
            await asyncio.sleep(0)
        zeilen, unpassend = rechne(summe, grenze)
        if not zeilen:
            raise Stoerung("Vor dem ersten eigenen Wert gibt es in Home Assistant keine Statistik zu diesem Sensor.")
        self.lauf = {"art": "liest", "anteil": 0, "text": "Verbraucher werden gelesen"}
        wer: dict[int, dict[int, float]] = {}
        for v in self.k.verbraucher.liste():
            if x := self._statistik_von(v, s):
                eigen = (self.sp.eine("SELECT MIN(zeit) z FROM verbrauch WHERE wer=? AND art=0", v["id"]) or {}).get("z") or jetzt
                d = (await self._lies([x[0]], [x[1]], min(eigen + STUNDE, jetzt)))[x[0]]
                w = self.stunden(d)[0] if x[1] == "change" else {t: max(0.0, c) / 1000 for t, c in d}
                wer[v["id"]] = {q: c / 4 for t, c in w.items() if c > 1e-5 for q in range(t, t + STUNDE, VIERTEL) if q < eigen}
        ct: dict[int, float] = {}
        if preis and preis in s and s[preis]["einheit"] in arten.PREIS:
            self.lauf = {"art": "liest", "anteil": 0, "text": "Strompreise werden gelesen"}
            f = arten.ZAHL[s[preis]["einheit"]][1]
            ct = {q: round(c * f, 4) for t, c in (await self._lies([preis], ["mean"], jetzt))[preis] if -100 < c * f < 500 for q in range(t, t + STUNDE, VIERTEL)}
        zone, jahre = self.k.e.zone, {}
        for t, z in zeilen:
            j = jahre.setdefault(dt.datetime.fromtimestamp(t, zone).year, dict.fromkeys(("erz", "last", "bezug", "ein"), 0.0))
            for a in j:
                j[a] += z[a]
        hinweise = []
        if unpassend > .05 * len(zeilen) / 4:
            hinweise.append("Die Sensoren passen nicht gut zusammen. Prüfe, ob „Vom Netz“ und „Ins Netz“ vertauscht sind oder der Speicher fehlt.")
        if schlecht:
            hinweise.append(f"{schlecht} Stunden mit unmöglichen Sprüngen bleiben draußen." if schlecht > 1 else "Eine Stunde mit einem unmöglichen Sprung bleibt draußen.")
        luecke = 1 - len(zeilen) * VIERTEL / max(VIERTEL, grenze - zeilen[0][0])
        if luecke > .02:
            hinweise.append(f"In {round(luecke * 100)} % der Zeit fehlen Werte in Home Assistant.")
        if not ct and self.k.energie.preise.tarif()["fest"] is None:
            hinweise.append("Ohne Preis-Statistik bleiben die Kosten offen. Ein fester Preis unter „Dein Tarif“ füllt sie.")
        self._fertig = {"zeilen": zeilen, "wer": wer, "ct": ct}
        namen = {v["id"]: v["name"] for v in self.k.verbraucher.liste()}
        self.lauf = {"art": "gerechnet", "anteil": 1, "text": "", "von": zeilen[0][0], "bis": zeilen[-1][0] + VIERTEL, "jahre": [{"jahr": j, **{a: round(v, 1) for a, v in x.items()}} for j, x in sorted(jahre.items())], "preise": len(ct) > 0, "hinweise": hinweise,
                     "verbraucher": [{"name": namen[i], "kwh": round(sum(w.values()), 1)} for i, w in wer.items() if w and i in namen]}

    # ---- Übernehmen
    def uebernimm(self, wer: str) -> None:
        if not self._fertig or self.lauf["art"] != "gerechnet":
            raise Stoerung("Lass den Server zuerst rechnen.")
        f, self._fertig = self._fertig, None
        self.lauf = {"art": "schreibt", "anteil": 0, "text": "Werte werden übernommen"}
        self.aufgabe = asyncio.create_task(self._los(self._schreibe(f, wer)))

    def _loesche(self) -> None:
        self.sp.tu(f"DELETE FROM energie WHERE art&{ALT}!=0")
        self.sp.tu("DELETE FROM verbrauch WHERE art=1")
        self.sp.tu("DELETE FROM preis WHERE art=1")
        self.k.energie.vergiss()

    async def _schreibe(self, f: dict, wer: str) -> None:
        from .energie import FELDER
        self._loesche()
        da = {x["id"] for x in self.k.verbraucher.liste()}
        teile = [(f"INSERT OR IGNORE INTO energie(zeit,{','.join(FELDER)},sek,art) VALUES({','.join('?' * (len(FELDER) + 3))})", [(t, *(round(z[a], 7) for a in FELDER), VIERTEL, ALT) for t, z in f["zeilen"]]),
                 ("INSERT OR IGNORE INTO preis(zeit, ct, art) VALUES(?,?,1)", list(f["ct"].items())),
                 ("INSERT OR IGNORE INTO verbrauch(zeit, wer, kwh, art) VALUES(?,?,?,1)", [(q, i, round(c, 7)) for i, w in f["wer"].items() if i in da for q, c in w.items()])]
        ganz, fertig = sum(len(z) for _, z in teile) or 1, 0
        for sql, z in teile:
            for i in range(0, len(z), 4000):                  # in kleinen Schritten, damit der Server dabei weiter antwortet
                with self.sp.db:
                    self.sp.db.execute("BEGIN")
                    self.sp.db.executemany(sql, z[i:i + 4000])
                fertig += len(z[i:i + 4000])
                self.lauf = {**self.lauf, "anteil": round(fertig / ganz, 2)}
                await asyncio.sleep(.01)
        self.k.energie.vergiss()
        self.k.p.schreib(wer, "einstellung", "Alte Werte aus Home Assistant übernommen")
        self.lauf = {"art": "fertig", "anteil": 1, "text": ""}
        self.k.melde("verbindungen")

    def entferne(self, wer: str) -> None:
        if self.aufgabe and not self.aufgabe.done():
            raise Stoerung("Der Server arbeitet noch daran. Warte, bis er fertig ist.")
        self._loesche()
        self.lauf = {"art": "", "anteil": 0, "text": ""}
        self.k.p.schreib(wer, "einstellung", "Übernommene Werte wieder entfernt")
        self.k.melde("verbindungen")

    # ---- Jahre davor, nur als Summe
    def jahre(self) -> dict[int, dict]:
        return {x["jahr"]: x for x in self.sp.alle("SELECT * FROM energie_jahr ORDER BY jahr")}

    def setze_jahr(self, d: dict, wer: str) -> None:
        j, erster = d.get("jahr"), self.k.energie._erster()
        start = dt.datetime.fromtimestamp(erster or time.time(), self.k.e.zone).date()
        if not isinstance(j, int) or isinstance(j, bool) or not 2000 <= j <= start.year:
            raise Stoerung(f"Das Jahr liegt zwischen 2000 und {start.year}.")
        if j == start.year and (start.month, start.day) == (1, 1):
            raise Stoerung(f"{j} zählt der Server schon vom ersten Tag an.")
        w = [d.get(n) for n in ("erz", "bezug", "ein")]
        if all(v is None for v in w):
            self.sp.tu("DELETE FROM energie_jahr WHERE jahr=?", j)
        else:
            w = [0 if v is None else v for v in w]
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1e6 for v in w):
                raise Stoerung("Bitte gib Zahlen in kWh ein.")
            if w[2] > w[0]:
                raise Stoerung("Es kann nicht mehr ins Netz gehen, als die Anlage erzeugt hat.")
            self.sp.tu("INSERT OR REPLACE INTO energie_jahr(jahr, erz, bezug, ein) VALUES(?,?,?,?)", j, *(float(v) for v in w))
        self.k.p.schreib(wer, "einstellung", "Jahreswerte eingetragen", str(j))
        self.k.energie.vergiss()
        self.k.melde("verbindungen")


def rechne(s: dict[str, dict[int, float]], grenze: int) -> tuple[list[tuple[int, dict]], int]:
    """Stundensummen → Viertelstunden mit derselben Aufteilung wie live. Eine Stunde kann Bezug und Einspeisung zugleich haben."""
    r, unpassend, sonne, netzstrom, tag = [], 0, 0.0, 0.0, deque(maxlen=24)
    hole = lambda n, t: s.get(n, {}).get(t, 0.0)  # noqa: E731
    for t in sorted(s["bezug"]):
        if t >= grenze:
            break
        b, e, pv, aus, ein = (hole(n, t) for n in ("bezug", "einspeisung", "solar", "aus", "ein"))
        last = b + pv + aus - e - ein
        if last < -.1:
            unpassend += 1
        last = max(0.0, last)
        e_pv = min(e, pv)                                     # was ins Netz ging, kam zuerst von der Sonne
        lade_s = min(ein, pv - e_pv)
        direkt = min(pv - e_pv - lade_s, last)
        akku = min(max(0.0, aus - (e - e_pv)), last - direkt)
        lade_n = ein - lade_s
        ganz = sonne + netzstrom
        a = sonne / ganz if ganz > .001 else 1.0
        tag.append(ein)
        sonne, netzstrom = max(0.0, sonne + lade_s - aus * a), max(0.0, netzstrom + lade_n - aus * (1 - a))
        if (ganz := sonne + netzstrom) > (platz := max(.5, sum(tag))):       # Verluste im Speicher sollen sich nicht über Monate ansammeln
            sonne, netzstrom = sonne * platz / ganz, netzstrom * platz / ganz
        z = {"erz": pv, "direkt": direkt, "akku_s": akku * a, "akku_n": akku * (1 - a), "netz": max(0.0, last - direkt - akku), "ein": e, "last": last, "lade_s": lade_s, "lade_n": lade_n, "bezug": b}
        z = {n: v / 4 for n, v in z.items()}
        r += [(q, z) for q in range(t, t + STUNDE, VIERTEL) if q < grenze]
    return r, unpassend
