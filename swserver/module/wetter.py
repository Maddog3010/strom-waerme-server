"""Modul Wetter: das Wetter jetzt, die Vorhersage und alle Gefahren. Eigene Messwerte gehen vor."""
from __future__ import annotations

import datetime as dt
import time

from ..verbindungen import radar
from . import gefahren as gf

TEXTE = [((95, 99), "Gewitter", "blitz"), ((85, 88), "Schneeschauer", "schnee"), ((83, 84), "Schneeregen", "schnee"), ((80, 82), "Regenschauer", "regen"), ((70, 79), "Schnee", "schnee"), ((68, 69), "Schneeregen", "schnee"),
         ((66, 67), "Gefrierender Regen", "regen"), ((60, 65), "Regen", "regen"), ((56, 57), "Gefrierender Sprühregen", "regen"), ((50, 55), "Sprühregen", "regen"), ((40, 49), "Nebel", "nebel")]


def himmel(code: int | None, wolken: float | None, hell: bool) -> tuple[str, str]:
    for (a, b), t, bild in TEXTE:
        if code is not None and a <= code <= b:
            return t, bild
    if wolken is None and code is not None and code <= 3:
        wolken = (0, 25, 60, 95)[code]
    if wolken is None:
        return "", "wolke"
    if wolken < 20:
        return ("Sonnig" if hell else "Klar"), ("sonne" if hell else "mond")
    if wolken < 70:
        return "Leicht bewölkt", ("sonnewolke" if hell else "mond")
    return ("Bewölkt" if wolken < 90 else "Bedeckt"), "wolke"


def grenzen(k) -> dict[str, float | None]:
    """Die eingeschalteten eigenen Warnungen mit ihrer Grenze."""
    return {a: None if a == "gewitter" else k.e["w_" + a] for a in gf.ARTEN if k.e[f"w_{a}_an"]}


def _dienste(k):
    platz = k.module.belegt("wetter")
    return platz, k.verb.laufend.get("dwd") if platz.get("vorhersage") else None, k.verb.laufend.get("nina") if platz.get("schutz") else None


def unglaubwuerdig(n: str, w, dwd, s: dict | None) -> bool:
    """200 km/h bei Windstille ringsum: Dann ist der Sensor kaputt, nicht das Wetter."""
    ringsum = [x for x in ((dwd.messung or {}).get(n), (s or {}).get(n)) if x is not None]
    if not ringsum or isinstance(w, bool) or w is None:
        return False
    if n in ("wind", "boeen"):
        return w < 0 or (w > 100 and w > 3 * max(ringsum) + 20)
    return n == "temp" and all(abs(w - x) > 20 for x in ringsum)


def messwerte(k, platz: dict, dwd, jetzt: float) -> tuple[dict, list[str]]:
    """Je Wert die beste Quelle: eigenes Gerät, DWD-Station, Radar, Vorhersage."""
    werte: dict[str, dict] = {}
    seltsam: list[str] = []
    s = dwd.stunde(jetzt)

    def nimm(n: str, w, von: str, art: str, zeit: float) -> None:
        if w is not None and n not in werte:
            werte[n] = {"wert": w, "von": von, "art": art, "zeit": int(zeit)}
    for p, rollen in (("station", ("temp", "feuchte", "wind", "boeen", "richtung", "druck", "regenrate", "regensumme")), ("regen", ("nass", "regenrate", "regensumme"))):
        if i := (platz.get(p) or {}).get("geraet"):
            g = k.verb.geraet(i)
            for n, x in k.verb.werte(g).items():
                if n in rollen and unglaubwuerdig(n, x["wert"], dwd, s):
                    seltsam.append(x["titel"])
                elif n in rollen:
                    nimm(n, x["wert"], g["name"], "eigen", x["zeit"])
    if (m := dwd.messung) and jetzt - m["zeit"] < 3 * 3600:
        for n in ("temp", "feuchte", "wind", "boeen", "richtung", "druck", "regen"):
            nimm(n, m.get(n), dwd.mess_ort["name"], "messung", m["zeit"])
    if dwd.radar and (b := min(dwd.radar["bilder"], key=lambda b: abs(b["zeit"] - jetzt))) and abs(b["zeit"] - jetzt) < 600 and jetzt - dwd.radar["stand"] < 2700:
        nimm("regenrate", b["hier"], "Radar", "radar", b["zeit"])
    if s:
        for n in ("temp", "wind", "boeen", "richtung", "druck"):
            nimm(n, s.get(n), "Vorhersage", "vorhersage", s["zeit"])
    return werte, seltsam


def tage(k, stunden: list[dict], jetzt: float) -> list[dict]:
    """Sieben Tage in der Zeitzone des Hauses. Heute zählt nur, was noch kommt."""
    je: dict[dt.date, list[dict]] = {}
    for s in stunden:
        if s["zeit"] > jetzt - 1800 and s["temp"] is not None:
            je.setdefault(dt.datetime.fromtimestamp(s["zeit"] - 60, k.e.zone).date(), []).append(s)
    heute, r = dt.datetime.fromtimestamp(jetzt, k.e.zone).date(), []
    for tag, l in sorted(je.items()):
        if len(r) == 7 or (tag != heute and len(l) < 18):
            continue
        hell = [s for s in l if 8 <= dt.datetime.fromtimestamp(s["zeit"], k.e.zone).hour <= 19] or l
        arten = [himmel(s["code"], s["wolken"], True)[1] for s in hell]
        regen = round(sum(s["regen"] or 0 for s in l), 1)
        nass = [a for a in arten if a in ("regen", "schnee")]
        wolken = [s["wolken"] for s in hell if s["wolken"] is not None]
        bild = "blitz" if "blitz" in arten else max(set(nass), key=nass.count) if nass and (len(nass) * 3 >= len(hell) or regen >= 2) else himmel(None, sum(wolken) / len(wolken) if wolken else None, True)[1]
        r.append({"tag": tag.isoformat(), "min": min(s["temp"] for s in l), "max": max(s["temp"] for s in l), "boeen": max((s["boeen"] or 0 for s in l), default=0), "regen": regen, "bild": bild})
    return r


def _uhr(k, t: float, jetzt: float) -> str:
    x, h = dt.datetime.fromtimestamp(t, k.e.zone), dt.datetime.fromtimestamp(jetzt, k.e.zone).date()
    u = f"{x.hour} Uhr" if not x.minute else f"{x:%H:%M} Uhr"
    tag = (x.date() - h).days
    return u if tag == 0 else f"morgen {u}" if tag == 1 else f"{('Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag')[x.weekday()]} {u}"


def _grund(k, e: dict, jetzt: float) -> str:
    if e["amtlich"]:
        return f"{e['amtlich']['von']} warnt mit Stufe {e['stufe']}"
    wer = {"vorhersage": "Vorhersage", "radar": "Radar", "station": "Deine Station", "messung": "DWD-Station"}[e["quelle"]]
    if e["wert"] is None:
        return f"{wer}: {e['titel']} gegen {_uhr(k, e['um'], jetzt)}"
    was = {"sturm": "Böen bis {} km/h", "regen": "{} mm in einer Stunde", "glaette": "{} °C", "hitze": "{} °C"}[e["art"]]
    wert = f"{e['wert']:.0f}" if e["art"] == "sturm" else f"{e['wert']:.1f}".replace(".", ",").replace("-", "−")
    return f"{wer}: {was.format(wert)} {'um' if e['quelle'] in ('station', 'messung') else 'gegen'} {_uhr(k, e['um'], jetzt)}"


def alle_gefahren(k, platz: dict, dwd, jetzt: float) -> list[dict]:
    g = grenzen(k)
    l = [{**gf.eintrag(gf.amtliche_art(w["titel"]), w["stufe"], w["ab"], w["bis"], "dwd", None, w["ab"]), "titel": amtlich_kurz(w["titel"]), "amtlich": w} for w in dwd.warnungen if not w["bis"] or w["bis"] > jetzt]
    l += gf.aus_vorhersage(dwd.stunden, g, jetzt)
    if dwd.radar and "regen" in g:
        l += gf.aus_radar(dwd.radar["bilder"], g["regen"], jetzt)
    l += [e for e in k.waechter.messung.liste(jetzt) if e["art"] in g]
    r = gf.fuege_zusammen(l, jetzt)
    for x in r:
        x["amtlich"] = [{a: t["amtlich"][a] for a in ("von", "titel", "text", "rat", "stufe", "ab", "bis")} for t in x["teile"] if t["amtlich"]]
        x["gruende"] = list(dict.fromkeys(_grund(k, t, jetzt) for t in sorted(x.pop("teile"), key=lambda t: (not t["amtlich"], -t["stufe"]))))
        x["eigen"] = not x["amtlich"]
    return r


def satz(k, l: dict, jetzt: float) -> str:
    """Ein Satz, der alles sagt."""
    r, laufend, kommt = l["regen"], [g for g in l["gefahren"] if g["laeuft"]], [g for g in l["gefahren"] if not g["laeuft"] and g["ab"] < jetzt + 24 * 3600]
    s = []
    if laufend:
        g = laufend[0]
        s.append(f"{g['titel']}, ab {_uhr(k, g['spaeter']['ab'], jetzt)} {g['spaeter']['titel']}." if g.get("spaeter") else f"{g['titel']}{' bis ' + _uhr(k, g['bis'], jetzt) if g['bis'] else ''}.")
    eigen = [x["wert"] for n in ("nass", "regenrate") if (x := l["werte"].get(n)) and x.get("art") == "eigen"]
    if r and r["art"] == "jetzt" and eigen and not any(eigen):
        s.append("Das Radar zeigt Regen, dein Melder ist noch trocken.")
    elif r and r["art"] == "jetzt":
        s.append(f"Es regnet {r['staerke']}, " + ("mindestens noch zwei Stunden." if r["offen"] else f"noch etwa {max(5, round((r['bis'] - jetzt) / 300) * 5)} Minuten."))
    elif r and r["art"] == "kommt":
        s.append(f"Regen ab {_uhr(k, r['ab'], jetzt)}, {r['staerke']}" + ("." if r["offen"] else f", etwa {max(5, round((r['bis'] - r['ab']) / 300) * 5 + 5)} Minuten lang."))
    elif any(eigen):
        s.append("Es tropft, das Radar zeigt keinen Regen." if r else "Es regnet.")
    if kommt and len(s) < 2:
        s.append(f"Ab {_uhr(k, kommt[0]['ab'], jetzt)}: {kommt[0]["titel"]}.")
    if s:
        return " ".join(s)
    if not l["quellen"][0]["frisch"]:
        return "Ob eine Warnung gilt, ist gerade unbekannt." if l["quellen"][0]["fehler"] else "Die Warnungen werden geladen."
    return "Für die nächsten 24 Stunden ist nichts Gefährliches in Sicht." if l["stunden"] else ""


def amtlich_kurz(t: str) -> str:
    """„Amtliche WARNUNG vor STURMBÖEN“ wird im Satz zu „Warnung vor Sturmböen“."""
    klein = {"VOR", "MIT", "UND", "IN", "BIS", "DER", "DIE", "VON"}
    t = t.removeprefix("Amtliche ").removeprefix("Amtlicher ")
    return " ".join(w.lower() if w in klein else w.capitalize() if w.isupper() and len(w) > 2 else w for w in t.split())


def lage(k) -> dict:
    platz, dwd, nina = _dienste(k)
    if not dwd:
        return {"bereit": False}
    jetzt = time.time()
    werte, seltsam = messwerte(k, platz, dwd, jetzt)
    s = dwd.stunde(jetzt)
    text, bild = himmel(s["code"], s["wolken"], s["hell"]) if s else ("", "wolke")
    regnet = [werte[n]["wert"] for n in ("nass", "regenrate") if n in werte and werte[n]["art"] == "eigen"] or [werte[n]["wert"] for n in ("regenrate",) if n in werte]
    if regnet and not any(regnet) and bild == "regen":            # Melder und Radar wissen es besser als die Vorhersage
        text, bild = himmel(None, s["wolken"], s["hell"])
    if any(regnet) and bild not in ("regen", "schnee", "blitz"):
        text, bild = "Regen", "regen"

    meldungen = [m for m in (nina.meldungen if nina else []) if m["von"] != "DWD" and (not m["bis"] or m["bis"] > jetzt)]
    meldungen.sort(key=lambda m: (m["hier"] is False, m["ab"] > jetzt, -m["stufe"], m["ab"]))
    quellen = [{"name": "DWD", "zeit": int(dwd.a_warn.gut), "frisch": dwd.a_warn.frisch, "fehler": dwd.a_warn.fehler}]
    if nina:
        a = nina.aufgaben[0]
        quellen.append({"name": "NINA", "zeit": int(a.gut), "frisch": a.frisch, "fehler": a.fehler})
    kommt = [x for x in dwd.stunden if jetzt - 1800 < x["zeit"] <= jetzt + 48 * 3600]
    ra = dwd.radar if dwd.radar and jetzt - dwd.radar["stand"] < 5400 else None
    l = {"bereit": True, "ort": k.verb.ort["name"], "text": text, "bild": bild, "hell": bool(s and s["hell"]), "werte": werte, "seltsam": seltsam, "meldungen": meldungen, "quellen": quellen,
         "gefahren": alle_gefahren(k, platz, dwd, jetzt), "regen": radar.regen(ra["bilder"], jetzt) if ra else None,
         "stunden": [{"zeit": x["zeit"], "temp": x["temp"], "boeen": x["boeen"], "regen": x["regen"], "bild": himmel(x["code"], x["wolken"], x["hell"])[1]} for x in kommt] if len(kommt) >= 6 else [],
         "tage": tage(k, dwd.stunden, jetzt), "grenze": k.e["w_sturm"] if k.e["w_sturm_an"] else None,
         "station": {"name": dwd.mess_ort["name"], "km": dwd.mess_ort["km"], "zeit": dwd.messung["zeit"]} if dwd.messung else None, "laedt": not werte and not dwd.a_vor.fehler}
    return {**l, "satz": satz(k, l, jetzt)}


def radarbild(k) -> dict | None:
    """Alles für die Karte außer den Bildern selbst."""
    _, dwd, _ = _dienste(k)
    if not dwd:
        return None
    dwd.schaut_radar()
    if not dwd.radar:
        return {"da": False, "fehler": dwd.a_radar.fehler}
    r = dwd.radar
    return {"da": True, "fehler": dwd.a_radar.fehler, "stand": r["stand"], "zeiten": [b["zeit"] for b in r["bilder"]], "kante": radar.KANTE, "klassen": radar.KLASSEN, "ort": k.verb.ort["name"], "karte": radar.karte(r["links"], r["oben"])}


class Waechter:
    """Prüft alle 20 Sekunden die Messwerte, führt das Tagebuch und schreibt Beginn und Ende jeder Gefahr ins Protokoll."""

    def __init__(self, k) -> None:
        self.k, self.messung = k, gf.Messung()

    def schritt(self, jetzt: float | None = None) -> None:
        k, jetzt = self.k, jetzt or time.time()
        platz, dwd, _ = _dienste(k)
        if not dwd:
            self.messung.stand.clear()
            return
        g, (w, _) = grenzen(k), messwerte(k, platz, dwd, jetzt)
        hol = lambda n: w[n] if n in w and w[n]["art"] in ("eigen", "messung") else None  # noqa: E731
        boe, temp, rate = hol("boeen") or hol("wind"), hol("temp"), hol("regenrate")
        if not rate and (m := hol("regen")):
            rate = m
        nass = any(w[n]["wert"] for n in ("nass", "regenrate") if n in w)
        for art, x, feld in (("sturm", boe, "boeen"), ("regen", rate, "regen"), ("glaette", temp, "temp"), ("hitze", temp, "temp")):
            if art not in g:
                self.messung.stand.pop(art, None)
            elif x and (x["art"] == "eigen" or jetzt - x["zeit"] < 5400):
                self.messung.nimm(art, {feld: x["wert"], **({"nass": nass} if art == "glaette" else {})}, g[art], x["zeit"], jetzt, "station" if x["art"] == "eigen" else "messung", sicher=x["art"] == "messung")
        liste = alle_gefahren(k, platz, dwd, jetzt)
        self._tagebuch(jetzt, temp, boe, rate, liste)
        self._protokoll(liste, dwd)
        if dwd.a_warn.gut and dwd.stunden:
            k.meldestelle.schritt(lage(k), jetzt)

    def _tagebuch(self, jetzt: float, temp, boe, rate, liste: list[dict]) -> None:
        tag = dt.datetime.fromtimestamp(jetzt, self.k.e.zone).date().isoformat()
        alt = self.k.sp.eine("SELECT * FROM wetter_tag WHERE tag=?", tag) or {}
        mix = lambda f, a, x: f(y for y in (alt.get(a), x["wert"] if x else None) if y is not None) if alt.get(a) is not None or x else None  # noqa: E731
        neu = {"tmin": mix(min, "tmin", temp), "tmax": mix(max, "tmax", temp), "boeen": mix(max, "boeen", boe), "regen": mix(max, "regen", rate), "stufe": max([alt.get("stufe") or 0] + [x["jetzt"] for x in liste])}
        if any(neu[n] != alt.get(n) for n in neu):
            self.k.sp.tu("INSERT OR REPLACE INTO wetter_tag(tag, tmin, tmax, boeen, regen, stufe) VALUES(?,?,?,?,?,?)", tag, *neu.values())
            self.k.sp.tu("DELETE FROM wetter_tag WHERE tag < ?", (dt.date.fromisoformat(tag) - dt.timedelta(days=400)).isoformat())

    def _protokoll(self, liste: list[dict], dwd) -> None:
        if not dwd.a_warn.gut or not dwd.stunden:
            return                                                    # nach einem Neustart erst urteilen, wenn alles da ist
        alt = self.k.sp.wert("wetter.laufend") or {}
        neu = {}
        for x in liste:
            if x["laeuft"]:
                n = x["art"] or x["titel"]
                if x["jetzt"] > neu.get(n, [0])[0]:
                    neu[n] = [x["jetzt"], x["titel"]]
                    if x["jetzt"] > (alt.get(n) or [0])[0]:
                        self.k.p.schreib("Server", "wetter", f"{x['titel']}, Stufe {x['jetzt']}", x["gruende"][0])
        for n, (_, t) in alt.items():
            if n not in neu:
                self.k.p.schreib("Server", "wetter", f"Vorbei: {t}")
        if neu != alt:
            self.k.sp.setze("wetter.laufend", neu)
            self.k.melde("werte")


def rueckblick(k) -> dict:
    """Die letzten 30 Tage aus dem Tagebuch, und wie oft jede eigene Warnung dabei gegriffen hätte."""
    ab = (dt.datetime.now(k.e.zone).date() - dt.timedelta(days=29)).isoformat()
    t = k.sp.alle("SELECT * FROM wetter_tag WHERE tag>=? ORDER BY tag", ab)
    n = lambda f: sum(1 for x in t if f(x))  # noqa: E731
    e = k.e
    da = lambda x, a: x[a] is not None  # noqa: E731
    return {"tage": t, "treffer": {"sturm": n(lambda x: da(x, "boeen") and x["boeen"] >= e["w_sturm"]), "regen": n(lambda x: da(x, "regen") and x["regen"] >= e["w_regen"]),
                                   "glaette": n(lambda x: da(x, "tmin") and x["tmin"] <= e["w_glaette"]), "hitze": n(lambda x: da(x, "tmax") and x["tmax"] >= e["w_hitze"])}}
