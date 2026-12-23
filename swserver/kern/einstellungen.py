"""Alle Einstellungen an einem Ort: Name, Vorgabe und erlaubte Werte."""
from __future__ import annotations

import re
from zoneinfo import ZoneInfo, available_timezones

from .speicher import Speicher

UHRZEIT = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_bool = lambda v: isinstance(v, bool)  # noqa: E731

FELDER = {
    "kanal": ("beta", lambda v: v in ("beta", "stabil")),          # Stabil gibt es erst nach der Beta
    "suchen": (True, _bool),
    "korrekturen_auto": (True, _bool),
    "neues_auto": (False, _bool),
    "update_zeit": ("03:00", lambda v: isinstance(v, str) and bool(UHRZEIT.match(v))),
    "sicherung_zeit": ("02:45", lambda v: isinstance(v, str) and bool(UHRZEIT.match(v))),
    "melden": (False, _bool),                                       # Version und Abstürze, nur mit Zustimmung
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
