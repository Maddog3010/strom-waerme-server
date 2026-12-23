"""Prüfen und Auspacken von Update-Paketen. Starter und Programm nutzen dieselbe Datei.

Eine Kanal-Datei sieht so aus: {"daten": "<JSON als Text>", "unterschrift": "<Base64>"}
Unterschrieben (Ed25519) wird genau der Text in "daten". Jeder Kanal hat seinen eigenen Schlüssel.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import tarfile
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

BASIS = 1  # Stand von Python, Bibliotheken und Starter. Steigt nur, wenn die Installation selbst erneuert werden muss.
KANAELE = ("beta", "stabil")
MAX_PAKET = 60 * 1024 * 1024
VERSION_RE = re.compile(r"^(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})$")


class PaketFehler(Exception):
    """Paket oder Kanal-Datei ist nicht in Ordnung. Der Text ist für die Oberfläche gedacht."""


def version_key(v: str) -> tuple[int, int, int]:
    m = VERSION_RE.match(v or "")
    if not m:
        raise PaketFehler("Die Versionsnummer ist ungültig.")
    return tuple(int(x) for x in m.groups())  # type: ignore[return-value]


def neuer(a: str, b: str) -> bool:
    return version_key(a) > version_key(b)


def lade_schluessel(pfad: Path | None = None) -> dict[str, str]:
    pfad = Path(os.environ.get("SW_SCHLUESSEL") or pfad or Path(__file__).with_name("schluessel.json"))
    try:
        d = json.loads(pfad.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: d[k] for k in KANAELE if isinstance(d.get(k), str) and d[k]}


def pruefe_kanal(huelle: object, schluessel: dict[str, str], kanal: str | None = None) -> dict:
    """Unterschrift und Aufbau prüfen. Gibt die Angaben zur Version zurück."""
    if not isinstance(huelle, dict) or not isinstance(huelle.get("daten"), str) or not isinstance(huelle.get("unterschrift"), str):
        raise PaketFehler("Die Angaben zum Update sind unvollständig.")
    try:
        d = json.loads(huelle["daten"])
    except ValueError as err:
        raise PaketFehler("Die Angaben zum Update sind nicht lesbar.") from err
    if not isinstance(d, dict) or d.get("kanal") not in KANAELE:
        raise PaketFehler("Der Kanal ist unbekannt.")
    if kanal and d["kanal"] != kanal:
        raise PaketFehler("Das Update gehört zu einem anderen Kanal.")
    key = schluessel.get(d["kanal"])
    if not key:
        raise PaketFehler("Für diesen Kanal ist noch kein Schlüssel hinterlegt.")
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(key)).verify(
            base64.b64decode(huelle["unterschrift"]), huelle["daten"].encode()
        )
    except (InvalidSignature, ValueError) as err:
        raise PaketFehler("Die Unterschrift stimmt nicht.") from err
    version_key(d.get("version", ""))
    version_key(d.get("mindestens", "0.0.0"))
    p = d.get("paket")
    if not isinstance(p, dict) or not isinstance(p.get("datei"), str) or not re.fullmatch(r"[0-9a-f]{64}", str(p.get("pruefsumme"))):
        raise PaketFehler("Die Angaben zum Paket sind unvollständig.")
    if not isinstance(d.get("basis"), int):
        raise PaketFehler("Die Angaben zum Paket sind unvollständig.")
    return d


def summe(pfad: Path) -> str:
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def pruefe_paket(pfad: Path, d: dict) -> None:
    if not pfad.is_file() or pfad.stat().st_size > MAX_PAKET:
        raise PaketFehler("Das Paket fehlt oder ist zu groß.")
    if summe(pfad) != d["paket"]["pruefsumme"]:
        raise PaketFehler("Das Paket ist beschädigt oder wurde verändert.")


def passt(d: dict, aktuell: str, basis: int = BASIS) -> None:
    if neuer(d.get("mindestens", "0.0.0"), aktuell):
        raise PaketFehler(f"Vorher muss mindestens {d['mindestens']} installiert sein.")
    if d["basis"] > basis:
        raise PaketFehler("Für diese Version muss die Installation selbst erneuert werden. Führe das Installations-Skript noch einmal aus.")


def entpacke(pfad: Path, ziel: Path, version: str) -> None:
    """Erst in einen Nebenordner, dann umbenennen. Ein Stromausfall hinterlässt so nie eine halbe Version."""
    neben = ziel.with_name("." + ziel.name + ".neu")
    shutil.rmtree(neben, ignore_errors=True)
    neben.mkdir(parents=True)
    try:
        with tarfile.open(pfad, "r:gz") as t:
            t.extractall(neben, filter="data")
        if (neben / "VERSION").read_text("utf-8").strip() != version or not (neben / "swserver" / "__main__.py").is_file():
            raise PaketFehler("Im Paket steckt eine andere Version.")
    except (tarfile.TarError, OSError) as err:
        shutil.rmtree(neben, ignore_errors=True)
        raise PaketFehler("Das Paket lässt sich nicht entpacken.") from err
    except PaketFehler:
        shutil.rmtree(neben, ignore_errors=True)
        raise
    shutil.rmtree(ziel, ignore_errors=True)
    os.replace(neben, ziel)


def schreibe_json(pfad: Path, d: object) -> None:
    """Datei in einem Zug ersetzen, damit sie nie halb geschrieben ist."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    neben = pfad.with_name(pfad.name + ".neu")
    with open(neben, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(neben, pfad)


def lies_json(pfad: Path, sonst: object = None):
    try:
        return json.loads(pfad.read_text("utf-8"))
    except (OSError, ValueError):
        return sonst
