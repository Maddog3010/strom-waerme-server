"""Baut und unterschreibt ein Update-Paket.

  python -m werkzeuge.paket schluessel                     zwei neue Schlüsselpaare anlegen (nur einmal, auf deinem Mac)
  python -m werkzeuge.paket bau --aus DIST                 Paket aus dem Arbeitsordner bauen
  python -m werkzeuge.paket kanal --kanal beta --aus DIST  Kanal-Datei schreiben und unterschreiben (Schlüssel aus SW_SCHLUESSEL_PRIVAT)
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import gzip
import io
import json
import os
import re
import tarfile
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from starter import paket

WURZEL = Path(__file__).resolve().parent.parent
INHALT = ["VERSION", "LICENSE", "requirements.txt", "swserver", "starter", "oberflaeche/fertig"]
URL = "https://github.com/Maddog3010/strom-waerme-server/releases/download"
ARTEN = {"Neu": "neu", "Geändert": "geaendert", "Behoben": "behoben", "Sicherheit": "sicherheit"}


def baue(aus: Path, wurzel: Path = WURZEL) -> Path:
    """Gleicher Inhalt ergibt immer dieselbe Prüfsumme: feste Zeiten, Rechte und Reihenfolge."""
    version = (wurzel / "VERSION").read_text("utf-8").strip()
    paket.version_key(version)
    if not (wurzel / "oberflaeche/fertig/index.html").is_file():
        raise SystemExit("Zuerst die Oberfläche bauen: cd oberflaeche && npm run bau")
    dateien = sorted(f for i in INHALT for f in ([wurzel / i] if (wurzel / i).is_file() else (wurzel / i).rglob("*")) if f.is_file() and "__pycache__" not in f.parts)
    puffer = io.BytesIO()
    with tarfile.open(fileobj=puffer, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for f in dateien:
            i = tarfile.TarInfo(str(f.relative_to(wurzel)))
            i.size, i.mode, i.mtime = f.stat().st_size, 0o644, 0
            t.addfile(i, f.open("rb"))
    aus.mkdir(parents=True, exist_ok=True)
    ziel = aus / f"strom-waerme-{version}.tar.gz"
    ziel.write_bytes(gzip.compress(puffer.getvalue(), 9, mtime=0))
    return ziel


def neuerungen(version: str, datei: Path = WURZEL / "AENDERUNGEN.md") -> list[dict]:
    """Abschnitt „## 0.1.0“ mit Zeilen „- Neu: Titel. Erklärung“."""
    m = re.search(rf"^## {re.escape(version)}\b.*?\n(.*?)(?=^## |\Z)", datei.read_text("utf-8"), re.S | re.M)
    if not m:
        raise SystemExit(f"In AENDERUNGEN.md fehlt der Abschnitt {version}.")
    r = []
    for z in re.findall(r"^- (.+)$", m[1], re.M):
        art, _, rest = z.partition(": ")
        titel, _, text = rest.partition(". ")
        if art not in ARTEN:
            raise SystemExit(f"Unbekannte Art in AENDERUNGEN.md: {z}")
        r.append({"art": ARTEN[art], "titel": titel.rstrip("."), "text": text})
    return r


def kanal(name: str, pkt: Path, privat: str, neu: list[dict], url: str = URL, mindestens: str = "0.0.0", basis: int = paket.BASIS) -> dict:
    version = pkt.name.removeprefix("strom-waerme-").removesuffix(".tar.gz")
    d = {"kanal": name, "version": version, "art": "sicherheit" if any(x["art"] == "sicherheit" for x in neu) else "", "mindestens": mindestens, "basis": basis,
         "datum": dt.date.today().isoformat(), "neu": neu, "paket": {"datei": f"{url}/v{version}/{pkt.name}", "pruefsumme": paket.summe(pkt), "groesse": pkt.stat().st_size}}
    text = json.dumps(d, ensure_ascii=False)
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(privat))
    return {"daten": text, "unterschrift": base64.b64encode(key.sign(text.encode())).decode()}


def pruefe_geheim(name: str, privat: str, offen: dict[str, str]) -> None:
    """Sagt verständlich, was im Secret steckt, ohne den geheimen Schlüssel zu zeigen."""
    wo = f"SCHLUESSEL_{name.upper()} in der Umgebung „{name}“"
    privat = privat.strip()
    if not privat:
        raise SystemExit(f"{wo} ist leer oder fehlt.")
    if privat in offen.values():
        raise SystemExit(f"In {wo} steht ein öffentlicher Schlüssel aus schluessel.json. Hinein gehört der Inhalt von {name}.txt.")
    try:
        k = Ed25519PrivateKey.from_private_bytes(base64.b64decode(privat, validate=True))
    except ValueError:
        raise SystemExit(f"In {wo} steht kein Schlüssel ({len(privat)} Zeichen statt 44). Hinein gehört der Inhalt von {name}.txt.") from None
    ist = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    if ist == offen.get(name):
        return
    if ist in offen.values():
        raise SystemExit(f"In {wo} steht der Schlüssel des anderen Kanals. Hinein gehört der Inhalt von {name}.txt.")
    raise SystemExit(f"In {wo} steht ein Schlüssel aus einem anderen Paar. Sein öffentlicher Teil ist {ist}, im Repository steht {offen.get(name)}.")


def update_datei(huelle: dict, pkt: Path, ziel: Path) -> None:
    with zipfile.ZipFile(ziel, "w") as z:
        z.writestr("kanal.json", json.dumps(huelle, ensure_ascii=False))
        z.write(pkt, "paket.tar.gz")


def neues_paar() -> tuple[str, str]:
    k = Ed25519PrivateKey.generate()
    roh = serialization.Encoding.Raw
    return (base64.b64encode(k.private_bytes(roh, serialization.PrivateFormat.Raw, serialization.NoEncryption())).decode(),
            base64.b64encode(k.public_key().public_bytes(roh, serialization.PublicFormat.Raw)).decode())


def haupt() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("tat", choices=["schluessel", "bau", "kanal"])
    p.add_argument("--aus", type=Path, default=WURZEL / "dist")
    p.add_argument("--kanal", choices=paket.KANAELE)
    a = p.parse_args()
    if a.tat == "schluessel":
        datei = WURZEL / "starter/schluessel.json"
        if paket.lade_schluessel(datei):
            raise SystemExit("Es gibt schon Schlüssel. Neue würden alle bestehenden Server von Updates abschneiden.")
        offen = {}
        geheim = Path.home() / "strom-waerme-schluessel"
        geheim.mkdir(mode=0o700, exist_ok=False)
        for k in paket.KANAELE:
            privat, offen[k] = neues_paar()
            f = geheim / f"{k}.txt"
            f.touch(0o600)
            f.write_text(privat, "utf-8")
        paket.schreibe_json(datei, offen)
        print(f"Öffentliche Schlüssel stehen in {datei.relative_to(WURZEL)}.\nDie geheimen liegen in {geheim}. Hinterlege sie bei GitHub (siehe docs/VEROEFFENTLICHEN.md) und bewahre eine Kopie sicher auf.")
    elif a.tat == "bau":
        z = baue(a.aus)
        print(z, paket.summe(z))
    else:
        if not a.kanal:
            raise SystemExit("--kanal fehlt")
        version = (WURZEL / "VERSION").read_text("utf-8").strip()
        pkt = a.aus / f"strom-waerme-{version}.tar.gz"
        privat = os.environ.get("SW_SCHLUESSEL_PRIVAT", "").strip()
        pruefe_geheim(a.kanal, privat, paket.lade_schluessel(WURZEL / "starter/schluessel.json"))
        h = kanal(a.kanal, pkt, privat, neuerungen(version))
        paket.pruefe_kanal(h, paket.lade_schluessel(WURZEL / "starter/schluessel.json"), a.kanal)   # passt der geheime zum öffentlichen Schlüssel?
        paket.schreibe_json(a.aus / f"{a.kanal}.json", h)
        update_datei(h, pkt, a.aus / f"strom-waerme-{version}-{a.kanal}.swupdate")
        print(f"{a.kanal}.json für {version} geschrieben")


if __name__ == "__main__":
    haupt()
