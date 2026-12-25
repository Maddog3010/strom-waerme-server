"""Was ist das für ein Gerät, welche Sensoren braucht der Server davon, und zu welchen Modulen passt es?

Eine Entität kommt hier als dict an: {"e" (fester Schlüssel), "id" (entity_id), "name", "bereich", "klasse", "zustand", "einheit", "rubrik"}.
"""
from __future__ import annotations

import re

GEBAUT = {"Wetter", "Energie", "Markise", "Rollläden"}
ZAHL = {"km/h": ("km/h", 1), "m/s": ("km/h", 3.6), "mph": ("km/h", 1.609344), "kn": ("km/h", 1.852), "ft/s": ("km/h", 1.09728),
        "W": ("W", 1), "kW": ("W", 1000), "MW": ("W", 1e6), "Wh": ("kWh", .001), "kWh": ("kWh", 1), "MWh": ("kWh", 1000),
        "°C": ("°C", 1), "°F": ("°C", None), "K": ("°C", None), "mm": ("mm", 1), "cm": ("mm", 10), "in": ("mm", 25.4), "mm/h": ("mm/h", 1), "in/h": ("mm/h", 25.4), "l/m²": ("mm", 1),
        "hPa": ("hPa", 1), "mbar": ("hPa", 1), "Pa": ("hPa", .01), "kPa": ("hPa", 10), "inHg": ("hPa", 33.8639), "%": ("%", 1), "°": ("°", 1),
        "€/kWh": ("ct/kWh", 100), "EUR/kWh": ("ct/kWh", 100), "ct/kWh": ("ct/kWh", 1), "Ct/kWh": ("ct/kWh", 1), "Cent/kWh": ("ct/kWh", 1), "cent/kWh": ("ct/kWh", 1), "€/MWh": ("ct/kWh", .1), "EUR/MWh": ("ct/kWh", .1)}
PREIS = {a for a, (b, _) in ZAHL.items() if b == "ct/kWh"}
LEER = {"unavailable", "unknown", "none", ""}


def r(titel: str, klassen: str, muster: str = "", nicht: str = "", bereich: str = "sensor", pflicht: bool = False, einheit: set | None = None) -> dict:
    return {"einheit": einheit, "titel": titel, "klassen": set(klassen.split()), "muster": re.compile(muster, re.I) if muster else None, "nicht": re.compile(nicht, re.I) if nicht else None, "bereich": set(bereich.split()), "pflicht": pflicht}


INNEN = r"innen|indoor|inside|wohn|batter|akku|cpu|chip|gerät|board|taupunkt|dew|gefühlt|feels|wind ?chill"
TEMP, FEUCHTE = r("Temperatur", "temperature", r"außen|aussen|outdoor|outside", INNEN), r("Luftfeuchte", "humidity moisture", r"außen|aussen|outdoor|outside", r"innen|indoor|inside|boden|soil|wohn")
PREISROLLE = r("Strompreis", "", r"preis|price|tarif|kosten je|cost per", r"max|min|mittel|durchschnitt|average|avg|median|tag|heute|day|monat|month|einspeis|feed|export|vergüt|gestern|morgen|tomorrow|next|nächst|gas|netto|steuer|tax", "sensor input_number number", einheit=PREIS)
# Was ein großer Verbraucher melden kann, egal was das Gerät sonst ist
VERBRAUCHER = {"leistung": r("Leistung jetzt", "power", r"total|gesamt|aktuell|current|leistung$|power$", r"blind|schein|reactive|apparent|phase|\bl[123]\b|max|min\b|limit|grenz|soll|tag|heute|average|durchschnitt|nenn|rated|\bpv\b|solar|akku|batter|grid|netz"),
               "energie": r("Zählerstand", "energy", r"total|gesamt|energie$|energy$|verbrauch$|zähler|bezug", r"tag|heute|day|today|monat|month|jahr|year|woche|week|gestern|session|sitzung|letzte|last|vorgang|cycle|kosten|cost|einspeis|export|return|limit|grenz")}
# Reihenfolge zählt: Die erste Art, die passt, gewinnt.
ARTEN: dict[str, dict] = {
    "wetterstation": {"titel": "Wetterstation", "bild": "wind", "module": ["Wetter", "Rollläden", "Garten"], "rollen": {
        "temp": TEMP, "feuchte": FEUCHTE, "wind": r("Wind", "wind_speed", r"mittel|average|avg|wind ?speed|windgeschw", r"böe|boee|gust|max|spitze"),
        "boeen": r("Böen", "wind_speed", r"böe|boee|gust|spitze", pflicht=True), "richtung": r("Windrichtung", "wind_direction"),
        "regenrate": r("Regen jetzt", "precipitation_intensity"), "regensumme": r("Regen heute", "precipitation", r"tag|heute|day|daily|today", r"monat|month|jahr|year|woche|week|total|gesamt"),
        "druck": r("Luftdruck", "atmospheric_pressure pressure", r"rel|sea|meeres", r"abs"),
        "sonne": r("Sonnenstärke", "irradiance illuminance", r"solar|sonne|strahlung|außen|aussen|outdoor", r"innen|indoor|inside|wohn|tag|max|\buv\b")}},
    "regenmelder": {"titel": "Regenmelder", "bild": "tropfen", "module": ["Wetter", "Rollläden", "Garten"], "rollen": {
        "nass": r("Es regnet", "moisture", r"regen|rain", bereich="binary_sensor"), "regenrate": r("Regen jetzt", "precipitation_intensity"),
        "regensumme": r("Regen heute", "precipitation", r"tag|heute|day|daily|today", r"monat|month|jahr|year|woche|week|total|gesamt")}},
    "wallbox": {"titel": "Wallbox", "bild": "auto", "module": ["E-Auto"], "rollen": {"leistung": r("Leistung jetzt", "power"), "energie": r("Geladen gesamt", "energy", r"total|gesamt")}},
    "speicher": {"titel": "Batteriespeicher", "bild": "akku", "module": ["Batteriespeicher", "Energie"], "rollen": {
        "ladung": r("Ladung", "battery", r"soc|ladung|charge|state|lade", r"global"),
        "ins_haus": r("Gibt ins Haus ab", "power", r"output home|home output|haus-?ausgang|ac.?(output|ausgang)", r"pack|batter|max|grenz|limit"),
        "aus_haus": r("Lädt aus dem Haus", "power", r"grid input|netz-?eingang|ac.?(input|eingang)", r"pack|batter|max|grenz|limit"),
        "module": r("Solarmodule am Speicher", "power", r"solar ?(input|power|leistung)|pv ?(input|power|leistung)", r"pv ?\d|power ?\d|max|grenz|limit"),
        "entladen": r("Entlädt", "power", r"entlad|discharg", r"max|grenz|limit"), "laden": r("Lädt", "power", r"(?<!ent)lade|(?<!dis)charg", r"entlad|discharg|max|grenz|limit"),
        "leistung": r("Leistung jetzt", "power", r"batter|speicher|storage|akku", r"lade|entlad|charg|input|output|eingang|ausgang|solar|pv|off|max|grenz|limit")}},
    "zaehler": {"titel": "Stromzähler", "bild": "blitz", "module": ["Energie", "E-Auto", "Batteriespeicher"], "rollen": {
        "leistung": r("Leistung jetzt", "power", r"wirkleistung(?!.*(phase|l[123]))|netz|grid|saldo|total|gesamt|leistung$|power$", r"blind|schein|reactive|apparent|phase|l[123]\b|tag|heute|day|solar|pv|einspeis|produ|export|durchschnitt|average|\bmax|\bmin", pflicht=True),
        "leistung_ein": r("Einspeisung jetzt", "power", r"einspeis|export|power.?production", r"blind|schein|reactive|apparent|phase|l[123]\b|max|min|average|durchschnitt"),
        "bezug": r("Bezug vom Netz", "energy", r"bezug|bezogen|import|purchas|consumed|verbrauch.*(gesamt|total)|stand verbrauch|meter consumption", r"einspeis|eingespeist|export|return|blind|react|tag|heute|day|today|monat|month|jahr|stunde|hour|kumul|accumul"),
        "einspeisung": r("Einspeisung", "energy", r"einspeis|eingespeist|export|return|feed|produced|geliefert|meter production", r"blind|react|tag|heute|day|today|monat|month|jahr|stunde|hour|kumul|accumul"),
        "preis": PREISROLLE}},
    "strompreis": {"titel": "Strompreis", "bild": "euro", "module": ["Energie"], "rollen": {"preis": PREISROLLE}},
    "solar": {"titel": "Solaranlage", "bild": "sonne", "module": ["Energie", "Solar-Prognose"], "rollen": {
        "leistung": r("Leistung jetzt", "power", r"ac|pv|solar|leistung|power", r"blind|schein|reactive|apparent|batter"), "ertrag": r("Ertrag gesamt", "energy", r"total|gesamt", r"tag|day|heute|jahr|year|monat")}},
    "heizung": {"titel": "Heizung", "bild": "flamme", "module": ["Fenster & Heizung"], "rollen": {"klima": r("Regler", "", bereich="climate")}},
    "markise": {"titel": "Markise", "bild": "markise", "module": ["Markise"], "rollen": {"behang": r("Antrieb", "", bereich="cover")}},
    "beschattung": {"titel": "Rollladen", "bild": "rollo", "module": ["Rollläden", "Markise"], "rollen": {"behang": r("Antrieb", "", bereich="cover")}},
    "tor": {"titel": "Tor", "bild": "tor", "module": ["Sicherheit"], "rollen": {"tor": r("Antrieb", "", bereich="cover")}},
    "fenster": {"titel": "Fensterkontakt", "bild": "fenster", "module": ["Fenster & Heizung", "Wetter"], "rollen": {"offen": r("Offen", "window door opening garage_door", bereich="binary_sensor")}},
    "steckdose": {"titel": "Steckdose mit Messung", "bild": "stecker", "module": ["Gerätestrom"], "rollen": {"leistung": r("Leistung jetzt", "power"), "schalter": r("Schalter", "", bereich="switch"), "energie": r("Verbrauch gesamt", "energy")}},
    "licht": {"titel": "Licht", "bild": "lampe", "module": ["Licht"], "rollen": {"licht": r("Licht", "", bereich="light")}},
    "luft": {"titel": "Lüftung", "bild": "wind", "module": ["Lüftung"], "rollen": {"luefter": r("Lüfter", "", bereich="fan")}},
    "sauger": {"titel": "Saugroboter", "bild": "kreis", "module": ["Saugroboter"], "rollen": {"sauger": r("Roboter", "", bereich="vacuum")}},
    "musik": {"titel": "Lautsprecher oder TV", "bild": "ton", "module": ["Musik"], "rollen": {"spieler": r("Wiedergabe", "", bereich="media_player")}},
    "handy": {"titel": "Handy", "bild": "handy", "module": [], "rollen": {"ort": r("Standort", "", bereich="device_tracker")}},
    "wasser": {"titel": "Wassermelder", "bild": "tropfen", "module": ["Sicherheit"], "rollen": {"nass": r("Wasser erkannt", "moisture", bereich="binary_sensor")}},
    "raumklima": {"titel": "Temperaturfühler", "bild": "thermo", "module": ["Fenster & Heizung", "Wetter"], "rollen": {"temp": r("Temperatur", "temperature"), "feuchte": r("Luftfeuchte", "humidity")}},
    "strom": {"titel": "Strommessung", "bild": "blitz", "module": ["Gerätestrom"], "rollen": {"leistung": r("Leistung jetzt", "power"), "energie": r("Verbrauch gesamt", "energy")}},
    "sonst": {"titel": "Gerät", "bild": "link", "module": [], "rollen": {}},
}
NAMEN = {"wallbox": r"wallbox|ladestation|go-?e ?charger|\bkeba\b|easee|openwb|evcc|charge ?point", "speicher": r"speicher|battery storage|hausbatterie|\bbyd\b|powerwall|zendure|hyper ?2000|solarflow|solarbank|akku ?pack|batterie(?!stand)",
         "solar": r"wechselrichter|inverter|photovolta|\bpv\b|solar(?!net)|symo|\bgen24\b", "zaehler": r"zähler|zaehler|smart ?meter|\bmeter\b|tibber|pulse|\b3em\b|\bp1\b", "regenmelder": r"regen|rain|niederschlag"}
NAMEN = {k: re.compile(v, re.I) for k, v in NAMEN.items()}
MARKISE = re.compile(r"markise|awning|sonnensegel|pergola", re.I)
TOR = re.compile(r"garage|hoftor|einfahrt|\btore?\b|\bgate\b|haustür|\btür\b", re.I)
ROLLO = re.compile(r"rolll?[aä]den|jalousie|raff ?store|\bstore\b|rollo|shutter|blind|behang", re.I)
PERIODE = re.compile(r"\b(tag|heute|day|daily|today|täglich)\b", re.I)
VERBRAUCH = re.compile(r"verbrauch|consum|usage", re.I)


def platt(s: str) -> str:
    """So schreibt Home Assistant Namen in Diensten: ohne Umlaute und klein."""
    import unicodedata
    for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss")):
        s = s.lower().replace(a, b)
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def zahlwert(zustand: object) -> float | None:
    try:
        v = float(str(zustand))
    except ValueError:
        return None
    return v if v == v and abs(v) != float("inf") else None


def wert(e: dict, mal: int = 1) -> tuple[object, str]:
    """Zustand in der Einheit, mit der der Server rechnet. None heißt: gerade kein Wert."""
    z = e.get("zustand")
    if z is None or str(z).lower() in LEER:
        return None, ""
    v = zahlwert(z)
    if e["bereich"] in ("sensor", "number", "input_number") and v is not None:
        ein = e.get("einheit") or ""
        if ein in ("°F", "K"):
            return round((v - 32) / 1.8 if ein == "°F" else v - 273.15, 2), "°C"
        neu, f = ZAHL.get(ein, (ein, 1))
        return round(v * f * mal, 4), neu
    if e["bereich"] in ("binary_sensor", "switch", "light", "fan", "input_boolean"):
        return str(z) == "on", ""
    return (v * mal if v is not None else str(z)[:60]), e.get("einheit") or ""


def _punkte(rolle: dict, e: dict) -> int:
    if e["bereich"] not in rolle["bereich"] or (rolle["klassen"] and e.get("klasse") not in rolle["klassen"]) or (rolle["einheit"] and e.get("einheit") not in rolle["einheit"]):
        return 0
    n = f"{e['name']} {e['id'].split('.', 1)[-1].replace('_', ' ')}"
    p = 10 + (6 if rolle["muster"] and rolle["muster"].search(n) else 0) - (20 if rolle["nicht"] and rolle["nicht"].search(n) else 0)
    return p - (4 if e.get("rubrik") else 0) - (1 if wert(e)[0] is None else 0) - (9 if hinweis(e) else 0)


def ordne(art: str, ent: list[dict]) -> dict[str, str]:
    """Für jede Rolle die beste Entität, jede höchstens einmal. Unsichere Treffer bleiben frei."""
    rollen, genommen, r_ = ARTEN[art]["rollen"], set(), {}
    paare = sorted(((_punkte(ro, e), i, e["e"], n) for n, ro in rollen.items() for i, e in enumerate(ent)), key=lambda x: (-x[0], x[1]))
    for p, _, key, n in paare:
        braucht = 14 if (art == "zaehler" and n not in ("leistung", "preis")) or (art == "speicher" and n != "ladung") else 5
        if p >= braucht and n not in r_ and key not in genommen:
            r_[n] = key
            genommen.add(key)
    if art == "speicher" and r_.keys() & {"ins_haus", "aus_haus"}:       # am Hausnetz gemessen ist genauer als an der Batterie
        for n in ("entladen", "laden", "leistung"):
            r_.pop(n, None)
    elif art == "speicher" and "entladen" in r_:
        r_.pop("leistung", None)
    return r_


def verbraucher(ent: list[dict]) -> dict[str, str]:
    """Leistung und Zählerstand eines Verbrauchers. Tageswerte und Grenzen zählen nicht."""
    r_ = {}
    for n, ro in VERBRAUCHER.items():
        p, _, e = max(((_punkte(ro, e), -i, e["e"]) for i, e in enumerate(ent)), default=(0, 0, ""))
        if p >= 5:
            r_[n] = e
    return r_


def erkenne(name: str, ent: list[dict], integration: str = "") -> str:
    """Die Art eines Geräts aus Namen und Sensoren."""
    klassen = {(e["bereich"], e.get("klasse")) for e in ent if e.get("rubrik") != "diagnostic"}
    bereiche = {b for b, _ in klassen}
    s = {k for b, k in klassen if b == "sensor"}
    text = name + " " + " ".join(e["name"] for e in ent[:60])
    sagt = lambda a, t=name: bool(NAMEN[a].search(t))  # noqa: E731
    if "mobile_app" == integration:
        return "handy"
    if "wind_speed" in s or ("temperature" in s and s & {"precipitation", "precipitation_intensity"}):
        return "wetterstation"
    if s & {"precipitation", "precipitation_intensity"} or (("binary_sensor", "moisture") in klassen and sagt("regenmelder", text)):
        return "regenmelder"
    if s & {"power", "energy"}:
        for a in ("wallbox", "speicher", "zaehler", "solar"):
            if sagt(a) and (a != "speicher" or "battery" in s):
                return a
        z = ordne("zaehler", ent)
        if "bezug" in z and "einspeisung" in z:
            return "zaehler"
    if klassen & {("cover", x) for x in ("garage", "gate", "door")}:
        return "tor"
    if ("cover", "awning") in klassen or ("cover" in bereiche and MARKISE.search(text)):
        return "markise"
    if "preis" in ordne("strompreis", ent) and not s & {"power", "energy"}:
        return "strompreis"
    for b, a in (("climate", "heizung"), ("cover", "beschattung"), ("vacuum", "sauger"), ("media_player", "musik")):
        if b in bereiche:
            return a
    if klassen & {("binary_sensor", x) for x in ("window", "door", "opening", "garage_door")}:
        return "fenster"
    if "switch" in bereiche and "power" in s:
        return "steckdose"
    for b, a in (("light", "licht"), ("fan", "luft")):
        if b in bereiche:
            return a
    if ("binary_sensor", "moisture") in klassen:
        return "wasser"
    if "temperature" in s:
        return "raumklima"
    return "strom" if s & {"power", "energy"} else "sonst"


def hinweis(e: dict) -> str:
    """Werte, die so nicht stimmen können. Der Server schlägt sie nicht vor."""
    v, ein = wert(e)
    if e["bereich"] != "sensor" or not isinstance(v, float):
        return ""
    if PERIODE.search(e["name"]) and VERBRAUCH.search(e["name"]) and ein == "W":
        return "Die Einheit Watt passt nicht zu einem Tageswert"
    if VERBRAUCH.search(e["name"]) and ein == "kWh" and v < 0:
        return "Ein Verbrauch kann nicht negativ sein"
    return ""


def kurz(art: str, zu: dict[str, str], ent: dict[str, dict]) -> str:
    """Eine Zeile zum Wiedererkennen: „gerade 419 W“."""
    for n in ("leistung", "ladung", "temp", "regenrate", "regensumme", "boeen", "wind", "preis"):
        if n in zu and zu[n] in ent:
            v, ein = wert(ent[zu[n]])
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return f"gerade {schreib(v, ein)}"
    if zu.get("behang") in ent and (t := behang(ent[zu["behang"]])):
        return f"gerade {t}"
    if zu.get("nass") in ent and (v := wert(ent[zu["nass"]])[0]) is not None:
        return "gerade nass" if v else "gerade trocken"
    return ""


def sonnenstaerke(ent: list[dict]) -> int | None:
    """Was ein Sensor misst, in W/m². Helligkeit in Lux wird grob umgerechnet, das genügt für „scheint sie oder nicht“."""
    e = next((x for x in ent if x["e"] == ordne("wetterstation", ent).get("sonne")), None)
    v, ein = wert(e) if e else (None, "")
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return None
    return round(v / 120 if ein == "lx" else v * 1000 / 120 if ein == "klx" else v) if ein in ("lx", "klx", "W/m²") else None


def ist_tor(e: dict) -> bool:
    """Tore, Türen, Fenster und Klappen fährt der Server nie, auch nicht, wenn jemand sie auf den Platz einer Markise setzt."""
    n = f"{e['name']} {e['id']}".replace("_", " ")
    return e["klasse"] in ("garage", "gate", "door", "window", "damper") or bool(TOR.search(re.sub(r"(haus)?t(ü|ue|u)r\b", "", n, flags=re.I) if ROLLO.search(n) else n))      # „Rollladen Tür Küche“ ist keine Tür


def behang(e: dict) -> str:
    """„40 %“, „offen“ oder „zu“, so wie Home Assistant es zählt. Ob offen draußen heißt, klärt erst die Fahrprobe."""
    p = (e.get("attr") or {}).get("current_position")
    return schreib(p, "%") if isinstance(p, (int, float)) and not isinstance(p, bool) else {"open": "offen", "closed": "zu", "opening": "in Fahrt", "closing": "in Fahrt"}.get(str(e.get("zustand")), "")


def schreib(v: float, ein: str) -> str:
    stellen = 0 if ein in ("W", "km/h", "%", "hPa", "°") or abs(v) >= 1000 else 1
    return f"{v:,.{stellen}f} {ein}".replace(",", "\u202f").replace(".", ",").replace("\u202f", ".").replace("-", "−").strip()


def passt(art: str) -> list[str]:
    return ARTEN[art]["module"]
