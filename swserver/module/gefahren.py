"""Alles, was beim Wetter gefährlich werden kann, als eine Liste.

Quellen sind amtliche Warnungen, die Vorhersage, das Radar und Messwerte. Einträge zur selben Gefahr im selben Zeitraum
werden einer, die höchste Stufe zählt. Stufen wie beim DWD, von 1 bis 4.
"""
from __future__ import annotations

import time
from bisect import bisect_right

ARTEN = {  # Titel in den Einstellungen, Vorgabe, kleinster und größter Wert, Einheit
    "sturm": ("Sturm", 50, 30, 120, "km/h"), "gewitter": ("Gewitter und Hagel", None, 0, 0, ""), "regen": ("Starkregen", 10, 3, 40, "mm"),
    "glaette": ("Frost und Glätte", 0, -10, 5, "°C"), "hitze": ("Hitze", 30, 25, 40, "°C")}
WORTE = (("gewitter", ("GEWITTER", "HAGEL", "BLITZ")), ("glaette", ("GLÄTTE", "GLATTEIS", "FROST", "SCHNEE", "EISREGEN")), ("sturm", ("STURM", "WIND", "ORKAN", "BÖE")), ("regen", ("REGEN",)), ("hitze", ("HITZE",)))
GEFRIEREND, SCHNEE, HAGEL = {56, 57, 66, 67}, set(range(68, 80)) | {83, 84, 85, 86}, {87, 88, 89, 90, 96, 99}
NACHLAUF, PAUSE = 1800, 7200


def amtliche_art(titel: str) -> str:
    t = titel.upper()
    return next((a for a, w in WORTE if any(x in t for x in w)), "")


def stufe(art: str, x: dict, g: float | None) -> int:
    """x: boeen in km/h, regen in mm je Stunde, temp in °C, code (Wetterlage), nass."""
    t, code = x.get("temp"), x.get("code")
    if art == "sturm":
        v = x.get("boeen")
        return 1 + bisect_right((65, 105, 140), v) if v is not None and v >= g else 0
    if art == "regen":
        v = x.get("regen")
        return 1 + bisect_right((15, 25, 40), v) if v is not None and v >= g else 0
    if art == "gewitter":
        return 0 if code is None else 2 if code in HAGEL or code == 97 else 1 if 91 <= code <= 95 or code == 17 else 0
    if art == "glaette":
        if code in GEFRIEREND:
            return 3 if code in (57, 67) else 2
        nass = (x.get("regen") or 0) >= .1 or x.get("nass") is True or code in SCHNEE
        return 0 if t is None else 2 if t <= -10 and t <= g else 1 if t <= g or (t <= 1 and nass) else 0
    if art == "hitze":
        return 1 + bisect_right((35, 38), t) if t is not None and t >= g else 0
    return 0


def titel(art: str, st: int, w: float | None, code: int | None = None) -> str:
    if art == "sturm":
        return "Windböen" if w is None or w < 65 else "Sturmböen" if w < 90 else "Schwere Sturmböen" if w < 105 else "Orkanartige Böen" if w < 120 else "Orkanböen"
    if art == "regen":
        return "Kräftiger Regen" if w is None or w < 15 else "Starkregen" if w < 25 else "Heftiger Starkregen"
    if art == "gewitter":
        return "Gewitter mit Hagel" if code in HAGEL else "Gewitter"
    if art == "glaette":
        return "Glatteis" if code in GEFRIEREND else "Strenger Frost" if w is not None and w <= -10 else "Frost" if w is not None and w <= 0 else "Glätte"
    return "Starke Hitze" if w is not None and w >= 35 else "Hitze"


WERT = {"sturm": ("boeen", "km/h", max), "regen": ("regen", "mm", max), "glaette": ("temp", "°C", min), "hitze": ("temp", "°C", max), "gewitter": (None, "", max)}


def eintrag(art: str, st: int, ab: float, bis: float | None, quelle: str, w: float | None, um: float, code: int | None = None) -> dict:
    return {"art": art, "stufe": st, "ab": int(ab), "bis": int(bis) if bis else 0, "quelle": quelle, "wert": w, "um": int(um), "titel": titel(art, st, w, code), "amtlich": None}


def aus_vorhersage(stunden: list[dict], grenzen: dict, jetzt: float, weit: int = 48) -> list[dict]:
    """Zusammenhängende Stunden über der Grenze. Pausen bis zwei Stunden gehören dazu."""
    r = []
    for art, g in grenzen.items():
        feld, _, best = WERT[art]
        vor, nach = (1800, 1800) if art in ("glaette", "hitze") else (3600, 0)       # Böen und Regen gelten für die Stunde davor
        lauf: dict | None = None
        for s in stunden:
            if s["zeit"] + nach <= jetzt or s["zeit"] > jetzt + weit * 3600 or not (st := stufe(art, s, g)):
                continue
            w, ab, bis = s.get(feld) if feld else None, s["zeit"] - vor, s["zeit"] + nach
            if lauf and ab - lauf["bis"] <= PAUSE:
                lauf["bis"] = bis
                if st > lauf["stufe"] or (w is not None and lauf["wert"] is not None and best(w, lauf["wert"]) != lauf["wert"]):
                    besser = eintrag(art, max(st, lauf["stufe"]), lauf["ab"], bis, "vorhersage", w, s["zeit"], s.get("code"))
                    if st < lauf["stufe"]:
                        besser["titel"] = lauf["titel"]
                    lauf.update(besser)
            else:
                lauf = eintrag(art, st, ab, bis, "vorhersage", w, s["zeit"], s.get("code"))
                r.append(lauf)
    return r


def aus_radar(bilder: list[dict], g: float | None, jetzt: float) -> list[dict]:
    """Regen in einer Stunde, laut Radar an deinem Ort."""
    if g is None:
        return []
    l, best = [b for b in bilder if b["hier"] is not None], None
    for i in range(len(l) - 11):
        f = l[i:i + 12]
        if f[-1]["zeit"] > jetzt and f[-1]["zeit"] - f[0]["zeit"] == 3300:
            mm = round(sum(b["hier"] for b in f) / 12, 1)
            if mm >= g and (not best or mm > best[0]):
                best = (mm, f)
    if not best:
        return []
    nass = [b["zeit"] for b in best[1] if b["hier"] >= .5]
    return [eintrag("regen", stufe("regen", {"regen": best[0]}, g), nass[0] - 300, nass[-1], "radar", best[0], nass[len(nass) // 2])]


def fuege_zusammen(liste: list[dict], jetzt: float) -> list[dict]:
    """Eine Gefahr steht genau einmal da."""
    r: list[dict] = []
    for e in sorted(liste, key=lambda e: e["ab"]):
        ende = lambda x: x["bis"] or max(jetzt, x["ab"]) + NACHLAUF  # noqa: E731
        alt = next((x for x in r if e["art"] and x["art"] == e["art"] and e["ab"] <= x["_bis"] + (0 if e["amtlich"] else PAUSE)), None)
        laeuft = e["ab"] <= jetzt and ende(e) > jetzt
        if not alt:
            r.append({"art": e["art"], "stufe": e["stufe"], "ab": e["ab"], "bis": e["bis"], "_bis": ende(e), "titel": e["titel"], "_rang": (e["stufe"], bool(e["amtlich"])), "teile": [e], "laeuft": laeuft, "jetzt": e["stufe"] if laeuft else 0})
            continue
        alt["teile"].append(e)
        if ende(e) > alt["_bis"]:
            alt["_bis"], alt["bis"] = ende(e), e["bis"]
        if laeuft:
            alt["laeuft"], alt["jetzt"] = True, max(alt["jetzt"], e["stufe"])
        if (rang := (e["stufe"], bool(e["amtlich"]))) > alt["_rang"]:
            alt["_rang"], alt["titel"], alt["stufe"] = rang, e["titel"], max(alt["stufe"], e["stufe"])
    r = [x for x in r if x["_bis"] > jetzt]
    for x in r:
        # Steigt die Gefahr erst später, sagt die Seite, was jetzt gilt und ab wann es ernster wird.
        t = [y for y in x["teile"] if y["ab"] <= jetzt and (y["bis"] or jetzt + 1) > jetzt]
        hoch = min((y for y in x["teile"] if y["stufe"] == x["stufe"]), key=lambda y: y["ab"])
        x["spaeter"] = {"ab": hoch["ab"], "titel": x["titel"], "stufe": x["stufe"]} if t and x["jetzt"] < x["stufe"] and hoch["ab"] > jetzt else None
        if x["spaeter"]:
            x["titel"] = max(t, key=lambda y: (y["stufe"], bool(y["amtlich"])))["titel"]
        x["id"] = f"{x['art'] or 'amtlich'}-{x['ab']}"
        del x["_bis"], x["_rang"]
    return sorted(r, key=lambda x: (not x["laeuft"], -x["jetzt"], x["ab"], -x["stufe"]))


class Messung:
    """Gefahr aus Messwerten: Sie beginnt nach zwei neuen Werten über der Grenze und endet nach 30 ruhigen Minuten."""

    def __init__(self) -> None:
        self.stand: dict[str, dict] = {}

    def nimm(self, art: str, x: dict, g: float, zeit: float, jetzt: float, quelle: str, sicher: bool = False) -> None:
        """`sicher`: geprüfter Wert einer DWD-Station, der braucht keine Bestätigung."""
        feld, _, best = WERT[art]
        st, a = stufe(art, x, g), self.stand.get(art)
        if not st:
            nah = stufe(art, {**x, "boeen": (x.get("boeen") or 0) + 5, "temp": (x.get("temp") if x.get("temp") is not None else 99) - (1 if art == "glaette" else -1)}, g) if art != "regen" else 0
            if a and a["an"] and nah:
                a["letzte"] = jetzt                                   # knapp darunter: noch nicht vorbei
            elif a and not a["an"]:
                del self.stand[art]                                   # ein einzelner Ausreißer
            return
        w = x.get(feld)
        if not a:
            a = self.stand[art] = {"an": False, "ab": jetzt, "zeit": zeit, "seit": jetzt, "letzte": jetzt, "stufe": st, "wert": w, "um": zeit, "quelle": quelle}
        elif zeit != a["zeit"] or jetzt - a["seit"] >= 120:
            a["an"] = True
        a["an"] = a["an"] or sicher
        a.update(zeit=zeit, letzte=jetzt, quelle=quelle)
        if st > a["stufe"] or (w is not None and best(w, a["wert"]) == w):
            a.update(stufe=max(st, a["stufe"]), wert=w, um=zeit)

    def liste(self, jetzt: float) -> list[dict]:
        for art in [n for n, a in self.stand.items() if jetzt - a["letzte"] > NACHLAUF]:
            del self.stand[art]
        return [eintrag(n, a["stufe"], a["ab"], None, a["quelle"], a["wert"], a["um"]) for n, a in self.stand.items() if a["an"]]


def jetzt() -> float:
    return time.time()
