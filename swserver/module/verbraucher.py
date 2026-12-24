"""Große Verbraucher: Wallbox, Waschmaschine, Trockner. Jeder zählt für sich, je Viertelstunde.

Gezählt wird aus der Leistung. Gibt es nur einen Zähler, oder war der Server aus, hilft der Zählerstand des Geräts.
Ein Verbraucher behält seine Vergangenheit, auch wenn das Gerät in Home Assistant verschwindet.
"""
from __future__ import annotations

import json
import re
import time

from ..verbindungen import arten
from ..verbindungen.dienst import Stoerung

VIERTEL = 900
LUECKE = 120
NACHHOLEN = 3 * 86400
UEBERNOMMEN = 1
BILDER = (("auto", r"wallbox|charger|ladestation|e-?auto|\bev\b|go-?e\b"), ("tropfen", r"wasch|spül|spuel|dishwash|washing|pumpe|pool"), ("schnee", r"kühl|kuehl|gefrier|fridge|freezer|klima|air ?con"),
          ("thermo", r"wärmepumpe|waermepumpe|heat ?pump|boiler|warmwasser|heiz"), ("flamme", r"herd|ofen|kochfeld|oven|stove|sauna"), ("wind", r"trockner|dryer|lüft|lueft"), ("lampe", r"licht|lampe|light"), ("bild", r"\btv\b|fernseh|monitor"))
BILDER = tuple((b, re.compile(m, re.I)) for b, m in BILDER)
KEINE = {"zaehler", "speicher", "solar", "strompreis", "handy"}


def bild(name: str) -> str:
    return next((b for b, m in BILDER if m.search(name)), "stecker")


class Verbraucher:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp
        self.letzte: dict[str, dict] = self.sp.wert("verbraucher.stand") or {}
        self.offen: dict[tuple[int, int], float] = {}
        self.jetzt: dict[int, float | None] = {}
        self.gesichert = 0.0

    def liste(self) -> list[dict]:
        r = self.sp.alle("SELECT v.*, g.fehlt FROM verbraucher v LEFT JOIN geraet g ON g.id=v.geraet ORDER BY v.name COLLATE NOCASE")
        for x in r:
            x["zuordnung"] = json.loads(x["zuordnung"])
        return r

    def _werte(self, x: dict) -> dict[str, float]:
        """Leistung in W und Zählerstand in kWh, nur was gerade wirklich gemeldet wird."""
        ha = self.k.verb.ha
        if not x["geraet"] or not ha or not ha.leitung:
            return {}
        da = {e["e"]: e for e in ha.entitaeten(x["fremd"]) if e["id"] in ha.live}
        r = {}
        for n, e in x["zuordnung"].items():
            if e in da and isinstance(v := arten.wert(da[e])[0], (int, float)) and not isinstance(v, bool):
                r[n] = float(v)
        return r

    # ---- Zählen
    def schritt(self, jetzt: float | None = None) -> None:
        jetzt = jetzt or time.time()
        neu = {}
        for x in self.liste():
            w, a, i = self._werte(x), self.letzte.get(str(x["id"])), x["id"]
            neu[i] = max(0.0, w["leistung"]) if "leistung" in w else None
            if not w:
                continue
            stand = w.get("energie")
            seit = a["seit"] if a and stand is not None and stand == a["kwh"] else jetzt
            if a and a["zeit"] < jetzt:
                pause = jetzt - a["zeit"]
                plus = stand - a["kwh"] if stand is not None and a["kwh"] is not None else None
                if "leistung" in w and pause <= LUECKE:
                    self._addiere(i, a["zeit"], jetzt, neu[i] * pause / 3.6e6)
                elif plus is not None and 0 < plus <= 100 * max(1, pause / 3600) and pause <= NACHHOLEN:
                    # Ein Zähler springt in Stufen. Der Sprung gehört in die Zeit seit dem letzten, höchstens eine Stunde zurück.
                    self._addiere(i, a["zeit"] if pause > LUECKE else max(a["seit"], jetzt - 3600), jetzt, plus)
            self.letzte[str(i)] = {"zeit": jetzt, "kwh": stand, "seit": seit}
        self.jetzt = neu
        if jetzt - self.gesichert >= 60:
            self.sichere(jetzt)

    def _addiere(self, i: int, von: float, bis: float, kwh: float) -> None:
        ganz = bis - von
        while von < bis and kwh > 0:
            v = int(von // VIERTEL * VIERTEL)
            e = min(bis, v + VIERTEL)
            self.offen[(v, i)] = self.offen.get((v, i), 0.0) + kwh * (e - von) / ganz
            von = e

    def sichere(self, jetzt: float | None = None) -> None:
        self.gesichert = jetzt or time.time()
        da = {x["id"] for x in self.sp.alle("SELECT id FROM verbraucher")}
        for (v, i), kwh in self.offen.items():
            if i in da and kwh > 1e-7:
                self.sp.tu("INSERT INTO verbrauch(zeit, wer, kwh) VALUES(?,?,?) ON CONFLICT(zeit, wer) DO UPDATE SET kwh=kwh+excluded.kwh", v, i, round(kwh, 7))
        self.offen = {}
        self.letzte = {i: x for i, x in self.letzte.items() if int(i) in da}
        self.sp.setze("verbraucher.stand", self.letzte)

    # ---- Einrichten
    def dazu(self, fremd: str, wer: str) -> int:
        g = self.k.verb.nimm(fremd, wer)
        b = self.k.verb.ha.beschreibe(fremd)
        zu = arten.verbraucher(b["ent"]) if b else {}
        if not zu:
            raise Stoerung("Dieses Gerät misst keinen Strom. Es braucht einen Sensor in Watt oder kWh.")
        if da := self.sp.eine("SELECT id, geraet FROM verbraucher WHERE fremd=?", fremd):
            self.sp.tu("UPDATE verbraucher SET geraet=?, zuordnung=? WHERE id=?", g, json.dumps(zu), da["id"])
            i = da["id"]
        else:
            if len(self.liste()) >= 40:
                raise Stoerung("Mehr als 40 Verbraucher gehen nicht.")
            i = self.sp.tu("INSERT INTO verbraucher(geraet, fremd, name, zuordnung, angelegt) VALUES(?,?,?,?,?)", g, fremd, b["name"], json.dumps(zu), int(time.time())).lastrowid
        self.k.p.schreib(wer, "geraet", "Verbraucher zählt mit", b["name"])
        self._neu()
        return i

    def _eins(self, i: int) -> dict:
        x = next((x for x in self.liste() if x["id"] == i), None)
        if not x:
            raise Stoerung("Diesen Verbraucher gibt es nicht mehr.")
        return x

    def aendere(self, i: int, d: dict, wer: str) -> None:
        x = self._eins(i)
        name = " ".join(str(d.get("name", x["name"])).split())[:60]
        if not name:
            raise Stoerung("Gib dem Verbraucher einen Namen.")
        zu = dict(x["zuordnung"])
        erlaubt = {n: {e for e, _ in l} for n, l in self._wahl(x).items()}
        for n in ("leistung", "energie"):
            if n in d and d[n] != zu.get(n, ""):
                if d[n] and d[n] not in erlaubt[n]:
                    raise Stoerung("Dieser Sensor passt nicht.")
                zu.pop(n, None)
                if d[n]:
                    zu[n] = d[n]
                self.letzte.pop(str(i), None)                  # ein anderer Zähler fängt woanders an
        if not zu:
            raise Stoerung("Mindestens ein Sensor muss bleiben.")
        self.sp.tu("UPDATE verbraucher SET name=?, zuordnung=? WHERE id=?", name, json.dumps(zu), i)
        self.k.p.schreib(wer, "geraet", "Verbraucher geändert", name)
        self._neu()

    def weg(self, i: int, wer: str) -> None:
        x = self._eins(i)
        self.sp.tu("DELETE FROM verbrauch WHERE wer=?", i)
        self.sp.tu("DELETE FROM verbraucher WHERE id=?", i)
        self.offen = {s: v for s, v in self.offen.items() if s[1] != i}
        self.letzte.pop(str(i), None)
        self.k.p.schreib(wer, "geraet", "Verbraucher entfernt", x["name"])
        self._neu()

    def _neu(self) -> None:
        self.k.energie.vergiss()
        self.k.melde("verbindungen")

    def _wahl(self, x: dict) -> dict[str, list]:
        ha = self.k.verb.ha
        ent = ha.entitaeten(x["fremd"]) if ha else []
        return {n: [[e["e"], e["name"]] for e in ent if e["bereich"] in ro["bereich"] and e["klasse"] in ro["klassen"]] for n, ro in arten.VERBRAUCHER.items()}

    def zeige(self) -> list[dict]:
        ha, r = self.k.verb.ha, []
        for x in self.liste():
            w = self._werte(x)
            stand = "weg" if not x["geraet"] or x["fehlt"] else "getrennt" if not (ha and ha.leitung) else "ok" if w else "still"
            r.append({"id": x["id"], "name": x["name"], "bild": bild(x["name"]), "stand": stand, "watt": round(w["leistung"]) if "leistung" in w else None, "kwh": round(w["energie"], 1) if "energie" in w else None, "zuordnung": x["zuordnung"], "wahl": self._wahl(x)})
        return r

    async def vorschlaege(self) -> list[dict]:
        """Geräte aus Home Assistant, die Strom messen. Was im Energie-Dashboard steht, kommt zuerst."""
        ha = self.k.verb.ha
        if not ha or not ha.geladen:
            return []
        try:
            p = await ha.leitung.frage("energy/get_prefs") if ha.leitung else {}
            vorn = {str(x.get("stat_consumption")) for x in p.get("device_consumption") or []}
        except Stoerung:
            vorn = set()                                      # noch kein Energie-Dashboard eingerichtet
        da = {x["fremd"] for x in self.liste() if x["geraet"]}
        platz = {g["fremd"] for g in self.k.verb.gewaehlt() if g["id"] in {x["geraet"] for x in self.k.module.belegt("energie").values()}}
        r = []
        for b in ha.alles():
            if b["fremd"] in da | platz or b["art"] in KEINE:
                continue
            zu, ent = arten.verbraucher(b["ent"]), {e["e"]: e for e in b["ent"]}
            if not zu:
                continue
            w = arten.wert(ent[zu["leistung"]])[0] if "leistung" in zu else None
            e = arten.wert(ent[zu["energie"]])[0] if "energie" in zu else None
            if w is None and e is None:
                continue
            einzeln = b["fremd"].startswith("e:")
            im = any(ent[x]["id"] in vorn for x in zu.values())
            r.append({"fremd": b["fremd"], "name": b["name"], "text": "einzelner Sensor" if einzeln else ha.marken.get(b["integration"], b["integration"].replace("_", " ").title()), "raum": b["raum"], "bild": bild(b["name"]),
                      "kurz": arten.schreib(w, "W") if isinstance(w, float) else arten.schreib(e, "kWh") if isinstance(e, float) else "", "rang": 0 if im else 1 if b["art"] == "wallbox" or bild(b["name"]) != "stecker" and not einzeln else 3 if einzeln else 2, "w": w if isinstance(w, float) else 0})
        r.sort(key=lambda x: (x["rang"], -x["w"], x["name"].lower()))
        return [{a: v for a, v in x.items() if a != "w"} for x in r]

    # ---- Auswerten
    def tag(self, von: float, bis: float) -> dict[int, dict]:
        """Je Verbraucher kWh, davon Sonne, und Netzkosten in Cent. Der Sonnenanteil ist der des ganzen Hauses in dieser Viertelstunde."""
        s = "CASE WHEN e.last>.00001 THEN MIN(1.0,(e.direkt+e.akku_s)/e.last) ELSE 0 END"
        return {x["wer"]: {a: x[a] for a in ("kwh", "sonne", "ct", "o")} for x in self.sp.alle(f"""SELECT v.wer, SUM(v.kwh) kwh, SUM(v.kwh*{s}) sonne, COALESCE(SUM(v.kwh*(1-{s})*p.ct),0) ct, COALESCE(SUM(CASE WHEN p.ct IS NULL THEN v.kwh*(1-{s}) END),0) o
            FROM verbrauch v LEFT JOIN energie e ON e.zeit=v.zeit LEFT JOIN preis p ON p.zeit=v.zeit WHERE v.zeit>=? AND v.zeit<? GROUP BY v.wer""", int(von), int(bis))}

    def anteile(self, wer: dict[int, dict], last: float) -> dict:
        """Für die Seite: Wohin ging der Strom?"""
        namen = {x["id"]: x["name"] for x in self.liste()}
        l = sorted(({"id": i, "name": namen[i], "bild": bild(namen[i]), "kwh": round(x["kwh"], 3), "sonne": round(100 * min(1, x["sonne"] / x["kwh"])) if x["kwh"] > .001 else 0, "kosten": round(x["ct"] / 100, 2) if x["o"] < .05 else None}
                    for i, x in wer.items() if i in namen and x["kwh"] > .004), key=lambda x: -x["kwh"])
        return {"liste": l, "last": round(last, 3), "rest": round(max(0.0, last - sum(x["kwh"] for x in l)), 3), "eingerichtet": bool(namen)}
