"""Baut die App für Home Assistant: python -m werkzeuge.ha_app beta <ziel>

Sie liegt auf dem Zweig „kanal“ und wird erst umgestellt, wenn das Abbild da ist. Sonst böte Home Assistant ein Update an, das es noch nicht gibt.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
SEITE = "https://github.com/Maddog3010/strom-waerme-server"
ORT = {"beta": ("strom_waerme_beta", "Strom & Wärme (Beta)"), "stabil": ("strom_waerme", "Strom & Wärme")}


def angaben(kanal: str, version: str) -> dict:
    kennung, name = ORT[kanal]
    return {
        "name": name, "version": version, "slug": kennung, "description": "Wetter, Warnungen und Meldungen fürs ganze Haus, auch am Wandtablet.", "url": SEITE,
        "arch": ["amd64", "aarch64"], "image": "ghcr.io/maddog3010/strom-waerme-server", "startup": "application", "boot": "auto",
        "ports": {"8099/tcp": 8099}, "webui": "http://[HOST]:[PORT:8099]", "watchdog": "http://[HOST]:[PORT:8099]/api/gesund",
        "homeassistant_api": True, "backup": "cold", "timeout": 40,       # so lange darf das Beenden dauern
        "environment": {"SW_DATEN": "/data", "SW_LAEUFT_AUF": "ha", "SW_KANAL": kanal},
    }


def baue(kanal: str, ziel: Path, wurzel: Path = WURZEL) -> Path:
    version = (wurzel / "VERSION").read_text("utf-8").strip()
    ordner = ziel / ORT[kanal][0]
    shutil.rmtree(ordner, ignore_errors=True)
    shutil.copytree(wurzel / "ha", ordner)
    # JSON ist gültiges YAML, so braucht es keine weitere Bibliothek
    (ordner / "config.yaml").write_text(json.dumps(angaben(kanal, version), ensure_ascii=False, indent=2) + "\n", "utf-8")
    text = (wurzel / "AENDERUNGEN.md").read_text("utf-8")
    kopf, *teile = re.split(r"(?m)^(?=## )", text)
    (ordner / "CHANGELOG.md").write_text(kopf + "".join(teile[:10]), "utf-8")
    (ziel / "repository.yaml").write_text(json.dumps({"name": "Strom & Wärme", "url": SEITE, "maintainer": "Maddog3010"}, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return ordner


if __name__ == "__main__":
    print(baue(sys.argv[1], Path(sys.argv[2])))
