"""Sicherungen der Datenbank. Jede wird gleich nach dem Schreiben geprüft."""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

NAME = re.compile(r"^(\d{8}-\d{6})_(nacht|hand|update)_(\d+\.\d+\.\d+)\.db$")
BEHALTE = {"nacht": 14, "hand": 10, "update": 3}


def pruefe_datei(pfad: Path) -> bool:
    try:
        db = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        try:
            return db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            db.close()
    except sqlite3.Error:
        return False


def sichere(quelle: Path, ordner: Path, art: str, version: str) -> Path:
    ordner.mkdir(parents=True, exist_ok=True)
    jetzt = time.time()
    while (ziel := ordner / f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(jetzt))}_{art}_{version}.db").exists():
        jetzt += 1      # zwei Sicherungen in derselben Sekunde dürfen sich nicht überschreiben
    neben = ziel.with_suffix(".neu")
    a, b = sqlite3.connect(quelle), sqlite3.connect(neben)
    try:
        a.backup(b)
        b.execute("PRAGMA journal_mode=DELETE")
    finally:
        a.close()
        b.close()
    if not pruefe_datei(neben):
        neben.unlink(missing_ok=True)
        raise RuntimeError("Die Sicherung ließ sich nicht prüfen.")
    neben.chmod(0o600)
    neben.replace(ziel)
    raeume_auf(ordner)
    return ziel


def liste(ordner: Path) -> list[dict]:
    r = []
    for p in ordner.glob("*.db") if ordner.is_dir() else []:
        if m := NAME.match(p.name):
            r.append({"name": p.name, "zeit": int(time.mktime(time.strptime(m[1], "%Y%m%d-%H%M%S"))), "art": m[2], "version": m[3], "groesse": p.stat().st_size})
    return sorted(r, key=lambda x: x["name"], reverse=True)


def raeume_auf(ordner: Path) -> None:
    for art, zahl in BEHALTE.items():
        for s in [x for x in liste(ordner) if x["art"] == art][zahl:]:
            (ordner / s["name"]).unlink(missing_ok=True)
