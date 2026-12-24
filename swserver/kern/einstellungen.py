"""Alle Einstellungen an einem Ort: Name, Vorgabe und erlaubte Werte."""
from __future__ import annotations

import re
from zoneinfo import ZoneInfo, available_timezones

from .speicher import Speicher

UHRZEIT = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_bool = lambda v: isinstance(v, bool)  # noqa: E731
_uhr = lambda v: isinstance(v, str) and bool(UHRZEIT.match(v))  # noqa: E731
_zahl = lambda a, b: lambda v: isinstance(v, int) and not isinstance(v, bool) and a <= v <= b  # noqa: E731

FELDER = {
    "kanal": ("beta", lambda v: v in ("beta", "stabil")),          # Stabil gibt es erst nach der Beta
    "suchen": (True, _bool),
    "korrekturen_auto": (True, _bool),
    "neues_auto": (False, _bool),
    "update_zeit": ("03:00", lambda v: isinstance(v, str) and bool(UHRZEIT.match(v))),
    "sicherung_zeit": ("02:45", lambda v: isinstance(v, str) and bool(UHRZEIT.match(v))),
    "melden": (False, _bool),                                       # Version und Abstürze, nur mit Zustimmung
    "w_sturm_an": (True, _bool), "w_gewitter_an": (True, _bool), "w_regen_an": (True, _bool), "w_glaette_an": (True, _bool), "w_hitze_an": (True, _bool),
    "w_sturm": (50, _zahl(30, 120)), "w_regen": (10, _zahl(3, 40)), "w_glaette": (0, _zahl(-10, 5)), "w_hitze": (30, _zahl(25, 40)),      # eigene Warnungen im Modul Wetter
    "m_leise": (True, _bool),                                       # erst nur zeigen, was gemeldet würde
    "m_ruhe_an": (True, _bool), "m_ruhe_von": ("22:00", _uhr), "m_ruhe_bis": ("07:00", _uhr),
    "m_tablet": (3, lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 4),      # Vollbild am Wandtablet ab Stufe, 0 heißt nie
    "s_anlage": (True, _bool), "s_quellen": (True, _bool), "s_uebrig": (False, _bool), "s_mehr": (False, _bool),                          # Meldungen aus dem Modul Energie
    "s_uebrig_watt": (2000, _zahl(300, 10000)), "s_mehr_watt": (500, _zahl(200, 3000)),
    "s_uebrig_text": ("Gute Zeit für die Waschmaschine.", lambda v: isinstance(v, str) and len(v) <= 80 and v == " ".join(v.split())),
    "zeitzone": ("Europe/Berlin", lambda v: isinstance(v, str) and v in available_timezones()),
}


class Einstellungen:
    def __init__(self, sp: Speicher) -> None:
        self.sp = sp

    def __getitem__(self, name: str):
        return self.sp.wert("e." + name, FELDER[name][0])

    def alle(self) -> dict:
        return {k: self[k] for k in FELDER}

    def setze(self, neu: dict) -> dict:
        """Gibt zurück, was sich geändert hat: {name: (alt, neu)}. Ein falscher Wert verwirft alles."""
        for k, v in neu.items():
            if k not in FELDER or not FELDER[k][1](v):
                raise ValueError(k)
        geaendert = {}
        for k, v in neu.items():
            if (alt := self[k]) != v:
                self.sp.setze("e." + k, v)
                geaendert[k] = (alt, v)
        return geaendert

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self["zeitzone"])
