"""Plätze: Jedes Modul sagt, was es braucht. Auf einen Platz kommt ein Dienst oder ein Gerät.

Genau ein Platz je Modul ist Pflicht. Ohne ihn arbeitet das Modul nicht und sagt, was fehlt.
"""
from __future__ import annotations

from ..verbindungen import arten
from ..verbindungen.dienst import Stoerung

MODULE = {
    "wetter": {"titel": "Wetter", "plaetze": {
        "vorhersage": {"titel": "Vorhersage und Warnungen", "frage": "Woher kommt das Wetter?", "pflicht": True, "dienste": ["dwd"], "arten": []},
        "schutz": {"titel": "Bevölkerungsschutz", "frage": "Auch Meldungen des Bevölkerungsschutzes?", "dienste": ["nina"], "arten": []},
        "station": {"titel": "Eigener Wind und Temperatur", "frage": "Hast du eine Wetterstation?", "dienste": [], "arten": ["wetterstation", "raumklima"]},
        "regen": {"titel": "Regen vor Ort", "frage": "Hast du einen Regenmelder?", "dienste": [], "arten": ["regenmelder", "wetterstation"]},
    }},
    "energie": {"titel": "Energie", "plaetze": {
        "zaehler": {"titel": "Zähler am Netzanschluss", "frage": "Was misst deinen Netzanschluss?", "pflicht": True, "dienste": ["fronius"], "arten": ["zaehler"]},
        "solar": {"titel": "Solaranlage", "frage": "Hast du eine Solaranlage?", "dienste": ["fronius"], "arten": ["solar"]},
        "speicher": {"titel": "Speicher", "frage": "Hast du einen Batteriespeicher?", "dienste": [], "arten": ["speicher"]},
        "reserve": {"titel": "Reserve für den Zähler", "frage": "Gibt es einen zweiten Zähler?", "dienste": [], "arten": ["zaehler"]},
        "preis": {"titel": "Strompreis", "frage": "Was kostet dein Strom?", "dienste": ["tibber"], "arten": ["strompreis", "zaehler"], "rolle": "preis"},
    }},
    "markise": {"titel": "Markise", "plaetze": {
        "antrieb": {"titel": "Antrieb", "frage": "Welche Markise soll der Server schützen?", "pflicht": True, "dienste": [], "arten": ["markise", "beschattung"]},
        "vorhersage": {"titel": "Vorhersage", "frage": "Woher kommt das Wetter?", "pflicht": True, "dienste": ["dwd"], "arten": [], "erbt": "vorhersage"},
        "wind": {"titel": "Windmesser", "frage": "Hast du einen eigenen Windmesser?", "dienste": [], "arten": ["wetterstation"], "erbt": "station"},
        "regen": {"titel": "Regenmelder", "frage": "Hast du einen Regenmelder?", "dienste": [], "arten": ["regenmelder", "wetterstation"], "erbt": "regen"},
        "antrieb2": {"titel": "Zweite Markise", "frage": "Hast du noch eine Markise?", "dienste": [], "arten": ["markise", "beschattung"], "mehr": True},
        "antrieb3": {"titel": "Dritte Markise", "frage": "Hast du noch eine Markise?", "dienste": [], "arten": ["markise", "beschattung"], "mehr": True},
    }},
}


class Module:
    def __init__(self, k) -> None:
        self.k, self.sp = k, k.sp

    def titel(self, m: str) -> str:
        return MODULE[m]["titel"] if m in MODULE else m

    def platz_titel(self, m: str, p: str) -> str:
        return MODULE[m]["plaetze"][p]["titel"] if m in MODULE and p in MODULE[m]["plaetze"] else p

    def _platz(self, m: str, p: str) -> dict:
        if m not in MODULE or p not in MODULE[m]["plaetze"]:
            raise Stoerung("Diesen Platz gibt es nicht.")
        return MODULE[m]["plaetze"][p]

    def belegt(self, m: str) -> dict[str, dict]:
        return {x["platz"]: x for x in self.sp.alle("SELECT p.platz, p.geraet, v.art dienst FROM platz p LEFT JOIN verbindung v ON v.id=p.verbindung WHERE p.modul=?", m)}

    def fuelle(self, dienst: str, ohne: tuple = ()) -> None:
        """Ein neu verbundener Dienst kommt von selbst auf seinen Platz, wenn der noch frei ist."""
        for m, x in MODULE.items():
            for p, y in x["plaetze"].items():
                if dienst in y["dienste"] and p not in ohne:
                    self.sp.tu("INSERT OR IGNORE INTO platz(modul, platz, verbindung) SELECT ?, ?, id FROM verbindung WHERE art=?", m, p, dienst)

    def setze(self, m: str, p: str, dienst: str = "", geraet: int = 0, wer: str = "") -> None:
        y = self._platz(m, p)
        if p == "preis":
            self.k.energie.preise.quelle_gewechselt()
        if dienst:
            if dienst not in y["dienste"] or not (v := self.sp.eine("SELECT id FROM verbindung WHERE art=?", dienst)):
                raise Stoerung("Dieser Dienst passt nicht auf den Platz oder ist nicht verbunden.")
            self.sp.tu("INSERT OR REPLACE INTO platz(modul, platz, verbindung, geraet) VALUES(?,?,?,NULL)", m, p, v["id"])
        elif geraet:
            if not y["arten"]:
                raise Stoerung("Auf diesen Platz gehört ein Dienst.")
            self.k.verb.geraet(geraet)
            if m == "markise" and any(x["geraet"] == geraet and q != p and q.startswith("antrieb") for q, x in self.belegt(m).items()) and p.startswith("antrieb"):
                raise Stoerung("Diese Markise sitzt schon auf einem anderen Platz.")
            if m == "markise" and p.startswith("antrieb") and self.sp.eine("SELECT 1 FROM rollo WHERE geraet=?", geraet):
                raise Stoerung("Dieser Antrieb ist schon als Rollladen ausgewählt.")
            self.k.verb.passe_an(geraet, y["arten"], y.get("rolle", ""))
            self.sp.tu("INSERT OR REPLACE INTO platz(modul, platz, verbindung, geraet) VALUES(?,?,NULL,?)", m, p, geraet)
        else:
            self.sp.tu("DELETE FROM platz WHERE modul=? AND platz=?", m, p)
        self.k.p.schreib(wer, "geraet", f"{self.titel(m)}: {y['titel']} {'belegt' if dienst or geraet else 'frei'}")
        self.k.melde("verbindungen")

    def zeige(self, m: str) -> dict:
        b, r, wetter = self.belegt(m), [], self.belegt("wetter")
        for p, y in MODULE[m]["plaetze"].items():
            x, inhalt, geerbt = b.get(p), None, False
            if not x and y.get("erbt") and (x := wetter.get(y["erbt"])):
                geerbt = True
            if x and x["dienst"]:
                d = self.k.verb.laufend.get(x["dienst"])
                inhalt = {"art": "dienst", "dienst": x["dienst"], "name": d.name if d else x["dienst"], "stand": d.stand() if d else {"art": "verbindet", "text": "", "zeit": 0}}
            elif x and x["geraet"]:
                inhalt = {"art": "geraet", **{a: v for a, v in self.k.verb.zeige(self.k.verb.geraet(x["geraet"])).items() if a in ("id", "name", "haupt", "stand", "bild", "ohne")}}
            elif p == "preis" and (c := self.k.energie.preise.tarif()["fest"]) is not None:
                inhalt = {"art": "fest", "name": "Fester Preis", "haupt": arten.schreib(c, "ct"), "stand": "ok"}
            if inhalt and p == "wind" and (v := next((w for n in ("boeen", "wind") if (w := self.k.verb.werte(self.k.verb.geraet(x["geraet"])).get(n)) and isinstance(w["wert"], (int, float))), None)):
                inhalt["haupt"] = arten.schreib(v["wert"], v["einheit"])
            if inhalt and p == "preis" and inhalt["art"] == "geraet":
                c = self.k.energie.preise.aus_geraet()
                inhalt |= {"haupt": arten.schreib(c, "ct") if c is not None else "", "bild": "euro", "stand": inhalt["stand"] if c is not None or inhalt["stand"] != "ok" else "still"}
            r.append({"id": p, "titel": y["titel"], "frage": y["frage"], "pflicht": bool(y.get("pflicht")), "dienste": y["dienste"], "geraete": bool(y["arten"]), "mehr": bool(y.get("mehr")), "geerbt": geerbt and bool(inhalt), "inhalt": inhalt})
        return {"plaetze": r, "bereit": all(x["inhalt"] for x in r if x["pflicht"]), "gefuehrt": bool(self.sp.wert(f"modul.{m}.gefuehrt"))}

    def vorschlaege(self, m: str, p: str) -> list[dict]:
        """Geräte, die auf den Platz passen: zuerst schon ausgewählte, dann die übrigen aus Home Assistant."""
        y, ha = self._platz(m, p), self.k.verb.ha
        if y.get("rolle"):
            return self._mit_rolle(y)
        r = [{"id": g["id"], "fremd": g["fremd"], "name": g["name"], "text": arten.ARTEN[g["art"]]["titel"], "bild": arten.ARTEN[g["art"]]["bild"], "kurz": self.k.verb.zeige(g)["haupt"], "rang": y["arten"].index(g["art"])}
             for g in self.k.verb.gewaehlt() if g["art"] in y["arten"] and not g["fehlt"]]
        if ha and ha.geladen:                              # früher ausgewählt, damals aber noch nicht als das erkannt
            for g in self.k.verb.gewaehlt():
                if g["art"] not in y["arten"] and not g["fehlt"] and (b := ha.beschreibe(g["fremd"])) and b["art"] in y["arten"]:
                    r.append({"id": g["id"], "fremd": g["fremd"], "name": g["name"], "text": arten.ARTEN[b["art"]]["titel"], "bild": arten.ARTEN[b["art"]]["bild"], "kurz": "", "rang": y["arten"].index(b["art"])})
        da = {x["fremd"] for x in r}
        if ha and ha.geladen and y["arten"]:
            for gr in ha.liste():
                if gr["id"] == "ohne" and "markise" not in y["arten"]:
                    continue                               # einzelne Sensoren verwirren hier nur, ein Antrieb ohne Gerät ist dagegen üblich
                r += [{"id": 0, "fremd": g["fremd"], "name": g["name"], "text": gr["name"], "bild": g["bild"], "kurz": g["kurz"].removeprefix("gerade "), "rang": y["arten"].index(g["art"])}
                      for g in gr["geraete"] if g["art"] in y["arten"] and g["fremd"] not in da and (g["kurz"] or "markise" in y["arten"])]
        if m == "markise" and p.startswith("antrieb"):
            rollos = {x["fremd"] for x in self.k.rollos.alle()}
            r = [x for x in r if x["fremd"] not in rollos]
        if any(x["rang"] == 0 for x in r) and "markise" in y["arten"]:      # gibt es echte Markisen, bleiben Rollläden unter „Anderes Gerät“
            r = [x for x in r if x["rang"] == 0]
        return sorted(r, key=lambda x: (x["rang"], not x["id"], x["name"].lower()))

    def _mit_rolle(self, y: dict) -> list[dict]:
        """Nur Geräte mit genau diesem Sensor. Ein Tibber Pulse kann Zähler sein und zugleich den Preis kennen."""
        ha, n, r = self.k.verb.ha, y["rolle"], []
        if not ha or not ha.geladen:
            return r
        da = {g["fremd"]: g["id"] for g in self.k.verb.gewaehlt()}
        for b in ha.alles():
            ent = {e["e"]: e for e in b["ent"]}
            if (e := arten.ordne("strompreis", b["ent"]).get(n)) and (v := arten.wert(ent[e])[0]) is not None:
                r.append({"id": da.get(b["fremd"], 0), "fremd": b["fremd"], "name": b["name"], "text": ha.marken.get(b["integration"], b["integration"].replace("_", " ").title()), "bild": "euro", "kurz": arten.schreib(v, "ct"), "rang": 0})
        return sorted(r, key=lambda x: (not x["id"], x["name"].lower()))
