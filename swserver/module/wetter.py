"""Modul Wetter: das Wetter jetzt und die amtlichen Meldungen. Eigene Messwerte gehen vor."""
from __future__ import annotations

import time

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


def lage(k) -> dict:
    v = k.verb
    platz = k.module.belegt("wetter")
    dwd = v.laufend.get("dwd") if platz.get("vorhersage") else None
    nina = v.laufend.get("nina") if platz.get("schutz") else None
    if not dwd:
        return {"bereit": False}
    jetzt, werte = time.time(), {}

    def nimm(n: str, w, von: str, art: str, zeit: float) -> None:
        if w is not None and n not in werte:
            werte[n] = {"wert": w, "von": von, "art": art, "zeit": int(zeit)}
    for p, rollen in (("station", ("temp", "feuchte", "wind", "boeen", "richtung", "druck", "regenrate", "regensumme")), ("regen", ("nass", "regenrate", "regensumme"))):
        if i := (platz.get(p) or {}).get("geraet"):
            g = v.geraet(i)
            for n, x in v.werte(g).items():
                if n in rollen:
                    nimm(n, x["wert"], g["name"], "eigen", x["zeit"])
    if (m := dwd.messung) and jetzt - m["zeit"] < 3 * 3600:
        for n in ("temp", "feuchte", "wind", "boeen", "richtung", "druck", "regen"):
            nimm(n, m.get(n), dwd.mess_ort["name"], "messung", m["zeit"])
    s = dwd.stunde(jetzt)
    if s:
        for n in ("temp", "wind", "boeen", "richtung", "druck"):
            nimm(n, s.get(n), "Vorhersage", "vorhersage", s["zeit"])
    text, bild = himmel(s["code"], s["wolken"], s["hell"]) if s else ("", "wolke")
    trocken = [werte[n]["wert"] for n in ("nass", "regenrate") if n in werte and werte[n]["art"] == "eigen"]
    if trocken and not any(trocken) and bild == "regen":          # der eigene Melder weiß es besser als die Vorhersage
        text, bild = himmel(None, s["wolken"], s["hell"])
    if any(trocken) and bild not in ("regen", "schnee", "blitz"):
        text, bild = "Regen", "regen"
    kommt = [x for x in dwd.stunden if jetzt <= x["zeit"] <= jetzt + 12 * 3600]
    t = [x["temp"] for x in kommt if x["temp"] is not None]
    naechste = {"min": min(t), "max": max(t), "regen": round(sum(x["regen"] or 0 for x in kommt), 1), "boeen": max((x["boeen"] or 0 for x in kommt), default=0)} if len(t) >= 6 else None

    meldungen = [{**w, "hier": True} for w in dwd.warnungen]
    if nina:
        meldungen += [m for m in nina.meldungen if m["von"] != "DWD"]       # die kommen schon direkt vom DWD
    meldungen = [m for m in meldungen if not m["bis"] or m["bis"] > jetzt]
    meldungen.sort(key=lambda m: (m["hier"] is False, m["ab"] > jetzt, -m["stufe"], m["ab"]))
    quellen = [{"name": "DWD", "zeit": int(dwd.a_warn.gut), "frisch": dwd.a_warn.frisch, "fehler": dwd.a_warn.fehler}]
    if nina:
        a = nina.aufgaben[0]
        quellen.append({"name": "NINA", "zeit": int(a.gut), "frisch": a.frisch, "fehler": a.fehler})
    return {"bereit": True, "ort": v.ort["name"], "text": text, "bild": bild, "hell": bool(s and s["hell"]), "werte": werte, "naechste": naechste, "meldungen": meldungen, "quellen": quellen,
            "station": {"name": dwd.mess_ort["name"], "km": dwd.mess_ort["km"], "zeit": dwd.messung["zeit"]} if dwd.messung else None, "laedt": not werte and not dwd.a_vor.fehler}
