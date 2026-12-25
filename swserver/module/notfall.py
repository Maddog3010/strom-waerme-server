"""Die Notfall-Automation für Home Assistant.

Fällt der Server aus, kann er nichts mehr schützen. Diese Datei läuft deshalb in Home Assistant selbst: Antwortet der Server zehn
Minuten lang nicht, fährt sie die Markise ein. Der Server schreibt sie nur, eintragen muss sie der Mensch.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..verbindungen.dienst import Stoerung
from ..verbindungen.ha import SUPERVISOR

DATEI = "strom_waerme_notfall.yaml"
WAECHTER, AUTOMATION = "binary_sensor.markise_notfall_server", "automation.markise_notfall"
AB, BIS = 10, 31                                       # Minuten: danach lässt sie die Markise wieder in Ruhe
ANTRIEB = re.compile(r"cover\.[a-z0-9_]{1,200}")


def adresse(roh: str) -> str:
    """So erreicht Home Assistant den Server. Nur Protokoll, Name und Port, sonst nichts."""
    try:
        u = urlsplit(roh.strip() if "://" in roh else "http://" + roh.strip())
        port = u.port
    except ValueError:
        u = port = None
    if not u or u.scheme not in ("http", "https") or not u.hostname or not re.fullmatch(r"[A-Za-z0-9.\-]{1,200}|[0-9a-fA-F:]{2,45}", u.hostname):
        raise Stoerung("Diese Adresse passt nicht. Sie sieht zum Beispiel so aus: 192.168.1.20:8099")
    name = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
    return f"{u.scheme}://{name}{f':{port}' if port else ''}"


def antriebe(k) -> list[dict]:
    """Nur Markisen, die der Server schützt. Bei „Nur Knöpfe“ fährt auch im Notfall niemand von selbst."""
    r = []
    for p in k.markise.besetzt():
        a, e = k.markise._antrieb(p), k.markise.e(p)
        if a and e["raus"] and e["stufe"] != "knoepfe" and ANTRIEB.fullmatch(a["id"]):
            r.append({"id": a["id"], "raus": e["raus"], "um": e["um"]})
    return r


def _draussen(a: dict) -> str:
    """Bedingung als Vorlage: Sie steht nicht sicher drin. Ein Antrieb, der gerade fehlt, bekommt keinen Befehl."""
    ein = 100 if a["um"] else 0
    zu = "closed" if a["raus"] == "open" else "open"
    return (f"{{% set s = states('{a['id']}') %}}{{% set p = state_attr('{a['id']}', 'current_position') %}}"
            f"{{{{ s != 'unavailable' and ((p - {ein}) | abs > 2 if p is number else s != '{zu}') }}}}")


def schreibe(ziel: str, liste: list[dict]) -> str:
    fahr = "".join(f'''      - if:
          - condition: template
            value_template: "{_draussen(a)}"
        then:
          - action: cover.{'close' if a['raus'] == 'open' else 'open'}_cover
            continue_on_error: true
            target:
              entity_id: {a['id']}
''' for a in liste)
    return f'''# Strom & Wärme Server: Markise im Notfall einfahren
# Antwortet der Server {AB} Minuten lang nicht, fährt Home Assistant die Markise ein.
# Bei einer neuen Markise, neuen Fahrprobe oder neuen Adresse bitte im Server neu holen und ersetzen.

rest:
  - resource: "{ziel}/api/gesund"
    scan_interval: 60
    timeout: 20
    binary_sensor:
      - name: "Markise Notfall Server"
        unique_id: strom_waerme_notfall_server
        device_class: connectivity
        value_template: "{{{{ value_json.ok }}}}"

automation:
  - id: strom_waerme_markise_notfall
    alias: "Markise Notfall"
    description: "Fährt die Markise ein, wenn der Strom & Wärme Server nicht antwortet."
    mode: single
    triggers:
      - trigger: time_pattern
        minutes: "/5"
    conditions:
      - condition: template
        value_template: >-
          {{% set w = states.{WAECHTER} %}}
          {{{{ w is not none and w.state != 'on'
             and {AB} * 60 <= (now() - w.last_changed).total_seconds() < {BIS} * 60 }}}}
    actions:
{fahr}'''


def hole(k, roh: str) -> dict:
    l = antriebe(k)
    if not l:
        raise Stoerung("Schalte zuerst bei deiner Markise „Schützen“ ein.")
    ziel = adresse(roh)
    k.sp.setze("markise.notfall", {"adresse": ziel, "antriebe": l})
    if k.verb.ha:
        k.verb.ha.neu_waehlen.set()                    # ab jetzt mitlesen, ob die Automation da ist
    k.melde("markise")
    return {"datei": DATEI, "inhalt": schreibe(ziel, l), "adresse": ziel}


def stand(k) -> dict:
    """Was der Server von der Automation sieht. art: fehlt | laeuft | aus | blind | alt | unbekannt"""
    x, ha = k.sp.wert("markise.notfall"), k.verb.ha
    r = {"adresse": (x or {}).get("adresse") or ("http://127.0.0.1:8099" if ha and ha.url == SUPERVISOR else k.sp.wert("melden.adresse") or ""), "geholt": bool(x), "moeglich": bool(antriebe(k))}
    if not ha or not ha.leitung or not ha.geladen:
        return {**r, "art": "unbekannt"}
    zu = lambda i: (ha.live.get(i) or ha.zustaende.get(i) or {}).get("s")  # noqa: E731
    a, w = zu(AUTOMATION), zu(WAECHTER)
    if a is None or w is None:
        return {**r, "art": "fehlt"}
    if a != "on":
        return {**r, "art": "aus"}
    if w != "on":
        return {**r, "art": "blind"}
    return {**r, "art": "alt" if x and x["antriebe"] != antriebe(k) else "laeuft"}
