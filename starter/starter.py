"""Der Starter wacht über das Programm: starten, prüfen, umschalten, zurückgehen.

Er ist bewusst klein und kennt weder Geräte noch Module. Zustand und Aufträge liegen als Dateien
unter <daten>/starter. Jede Datei wird in einem Zug ersetzt, damit ein Stromausfall nichts zerreißt.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from collections import deque
from pathlib import Path
from threading import Thread

from . import paket
from .paket import PaketFehler, lies_json, schreibe_json

PRUEFZEIT = float(os.environ.get("SW_PRUEFZEIT", 90))
BEHALTE = 3            # so viele Versionen bleiben liegen
MAX_ABSTURZ = 3        # so oft in fünf Minuten, dann kommt die Notseite


def sag(text: str) -> None:
    print(f"[starter] {text}", flush=True)


class Starter:
    def __init__(self, daten: Path, port: int, erst: Path | None, bind: str = "0.0.0.0") -> None:
        self.daten, self.port, self.erst, self.bind = daten.resolve(), port, erst, bind
        self.ordner = self.daten / "starter"
        self.programme = self.daten / "programm"
        self.db = self.daten / "strom-waerme.db"
        self.kind: subprocess.Popen | None = None
        self.lauf = ""
        self.zeilen: deque[str] = deque(maxlen=60)
        self.ende = False
        z = lies_json(self.ordner / "zustand.json", {}) or {}
        self.z = {"aktuell": "", "probe": None, "uebersprungen": [], "verlauf": [], "ergebnis": None, **z}

    # ---- Zustand
    def merke(self) -> None:
        self.z["verlauf"] = self.z["verlauf"][:20]
        schreibe_json(self.ordner / "zustand.json", self.z)

    def fortschritt(self, stufe: str, version: str = "") -> None:
        schreibe_json(self.ordner / "fortschritt.json", {"stufe": stufe, "version": version, "zeit": int(time.time())})

    def pfad(self, version: str) -> Path:
        paket.version_key(version)  # nur echte Versionsnummern werden zu Pfaden
        return self.programme / version

    def da(self, version: str) -> bool:
        return bool(version) and (self.pfad(version) / "swserver" / "__main__.py").is_file()

    # ---- Erste Version und erneuerte Installation
    def bereite_vor(self) -> None:
        self.programme.mkdir(parents=True, exist_ok=True)
        p = self.z["probe"]
        if p:
            sag(f"Update auf {p['version']} wurde unterbrochen, zurück auf {p['von']}")
            self.zurueck_nach_probe("Das Update wurde unterbrochen, zum Beispiel durch einen Stromausfall.", ueberspringen=False)
        if not self.erst:
            return
        v = (self.erst / "VERSION").read_text("utf-8").strip()
        if self.da(self.z["aktuell"]) and (not paket.neuer(v, self.z["aktuell"]) or v in self.z["uebersprungen"]):
            return
        if not self.da(v):
            neben = self.programme / f".{v}.neu"
            shutil.rmtree(neben, ignore_errors=True)
            shutil.copytree(self.erst, neben)
            os.replace(neben, self.pfad(v))
        if self.da(self.z["aktuell"]):
            self.schalte_um(v)       # neues Abbild: gleicher Weg wie ein Update
        else:
            self.z["aktuell"] = v
            self.z["verlauf"].insert(0, {"version": v, "zeit": int(time.time()), "art": "erst", "sicherung": ""})
            self.merke()

    # ---- Programm
    def starte(self, version: str) -> None:
        self.lauf = secrets.token_hex(8)
        umgebung = {**os.environ, "SW_LAUF": self.lauf, "SW_DATEN": str(self.daten), "SW_PORT": str(self.port), "SW_BIND": self.bind,
                    "PYTHONPATH": str(self.pfad(version)), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"}
        self.zeilen.clear()
        self.kind = subprocess.Popen([sys.executable, "-m", "swserver"], cwd=self.pfad(version), env=umgebung,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        Thread(target=self._lies, args=(self.kind,), daemon=True).start()
        sag(f"{version} gestartet")

    def _lies(self, kind: subprocess.Popen) -> None:
        for zeile in kind.stdout:  # type: ignore[union-attr]
            self.zeilen.append(zeile.rstrip()[:400])
            print(zeile, end="", flush=True)

    def halte_an(self) -> None:
        if self.kind and self.kind.poll() is None:
            self.kind.terminate()
            try:
                self.kind.wait(15)
            except subprocess.TimeoutExpired:
                self.kind.kill()
                self.kind.wait()
        self.kind = None

    def gesund(self, bis: float) -> bool:
        """Erst gut, wenn genau dieser Lauf antwortet und die Datenbank lesbar ist."""
        while time.monotonic() < bis and not self.ende:
            if self.kind is None or self.kind.poll() is not None:
                return False
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/gesund", timeout=3) as r:
                    d = json.load(r)
                if d.get("ok") is True and d.get("lauf") == self.lauf:
                    return True
            except (OSError, ValueError):
                pass
            time.sleep(0.3)
        return False

    # ---- Update
    def sichere_db(self, art: str = "update") -> str:
        if not self.db.exists():
            return ""
        from .sicherung import sichere
        return sichere(self.db, self.daten / "sicherungen", art, self.z["aktuell"]).name

    def spiele_ein(self, name: str) -> None:
        """Sicherung zurückspielen. Die Datenbank wird dabei nie nur halb ersetzt."""
        if not re.fullmatch(r"[\w.-]+\.db", name):
            raise PaketFehler("Diese Sicherung gibt es nicht.")
        from .sicherung import pruefe_datei
        quelle = self.daten / "sicherungen" / name
        if not quelle.is_file() or not pruefe_datei(quelle):
            raise PaketFehler("Die Sicherung ist nicht lesbar.")
        neben = self.db.with_suffix(".zurueck")
        shutil.copyfile(quelle, neben)
        neben.chmod(0o600)
        for x in ("-wal", "-shm"):
            Path(str(self.db) + x).unlink(missing_ok=True)
        os.replace(neben, self.db)

    def schalte_um(self, version: str) -> bool:
        von = self.z["aktuell"]
        self.fortschritt("sichern", version)
        self.halte_an()
        try:
            sicherung = self.sichere_db()
        except Exception as err:  # noqa: BLE001 – ohne Sicherung kein Update
            sag(f"Sicherung fehlgeschlagen: {err}")
            self.z["ergebnis"] = {"ok": False, "version": version, "zurueck": von, "grund": "Die Sicherung ist fehlgeschlagen. Es wurde nichts geändert.", "zeit": int(time.time())}
            self.merke()
            return False
        self.z["probe"] = {"version": version, "von": von, "sicherung": sicherung, "zeit": int(time.time())}
        self.merke()
        self.fortschritt("starten", version)
        self.starte(version)
        self.fortschritt("pruefen", version)
        if self.gesund(time.monotonic() + PRUEFZEIT):
            self.z.update(aktuell=version, probe=None, ergebnis={"ok": True, "version": version, "von": von, "zeit": int(time.time())})
            self.z["verlauf"].insert(0, {"version": version, "zeit": int(time.time()), "art": "update", "von": von, "sicherung": sicherung})
            self.merke()
            self.fortschritt("fertig", version)
            self.raeume_auf()
            sag(f"{version} läuft")
            return True
        if self.ende:       # der Server wird gerade heruntergefahren: beim nächsten Start geht es geordnet zurück
            self.halte_an()
            return False
        letzte = list(self.zeilen)[-25:]
        self.halte_an()
        self.zurueck_nach_probe("Die neue Version hat sich nicht gemeldet.", ueberspringen=True, zeilen=letzte)
        return False

    def zurueck_nach_probe(self, grund: str, ueberspringen: bool, zeilen: list[str] | None = None) -> None:
        p = self.z["probe"]
        self.fortschritt("zurueck", p["von"])
        if p["sicherung"]:
            self.spiele_ein(p["sicherung"])
        if ueberspringen and p["version"] not in self.z["uebersprungen"]:
            self.z["uebersprungen"].append(p["version"])
        jetzt = int(time.time())
        self.z.update(aktuell=p["von"], probe=None, ergebnis={"ok": False, "version": p["version"], "zurueck": p["von"], "grund": grund, "zeilen": zeilen or [], "zeit": jetzt})
        self.z["verlauf"].insert(0, {"version": p["version"], "zeit": jetzt, "art": "fehlgeschlagen", "von": p["von"], "sicherung": ""})
        self.merke()
        sag(f"Zurück auf {p['von']}: {grund}")

    def raeume_auf(self) -> None:
        behalten = {self.z["aktuell"]}
        for x in self.z["verlauf"]:
            if x["art"] != "fehlgeschlagen" and len(behalten) < BEHALTE:
                behalten.add(x["version"])
        for p in self.programme.iterdir():
            if p.name not in behalten:
                shutil.rmtree(p, ignore_errors=True)
        for p in (self.daten / "pakete").glob("*"):
            p.unlink(missing_ok=True)

    # ---- Aufträge aus dem Programm
    def auftrag(self) -> None:
        datei = self.ordner / "auftrag.json"
        a = lies_json(datei)
        if not a:
            return
        datei.unlink(missing_ok=True)
        try:
            if a.get("art") == "installieren":
                d = paket.pruefe_kanal(a["kanal_datei"], paket.lade_schluessel())   # hier zählt nur die eigene Prüfung
                v = d["version"]
                if not paket.neuer(v, self.z["aktuell"]):
                    raise PaketFehler("Diese Version ist nicht neuer.")
                paket.passt(d, self.z["aktuell"])
                self.fortschritt("pruefe_paket", v)
                p = self.daten / "pakete" / f"{v}.tar.gz"
                paket.pruefe_paket(p, d)
                paket.entpacke(p, self.pfad(v), v)
                if not self.schalte_um(v):
                    self.weiter()
            elif a.get("art") == "zurueck":
                v = a["version"]
                e = next((x for x in self.z["verlauf"] if x["art"] == "update" and x.get("von") == v), None)
                if not self.da(v) or not e:
                    raise PaketFehler("Diese Version ist nicht mehr da.")
                self.halte_an()
                self.geh_zurueck(v, e["sicherung"])
                self.weiter()
            elif a.get("art") == "einspielen":
                self.halte_an()
                self.sichere_db("hand")
                self.spiele_ein(a["name"])
                self.z["ergebnis"] = {"ok": True, "sicherung": a["name"], "zeit": int(time.time())}
                self.merke()
                self.weiter()
            elif a.get("art") == "neustart":
                self.halte_an()
                self.weiter()
        except (PaketFehler, KeyError, TypeError, OSError) as err:
            grund = str(err) if isinstance(err, PaketFehler) else "Der Auftrag ist unvollständig oder die Platte ist voll."
            sag(f"Auftrag abgelehnt: {grund} ({type(err).__name__})")
            self.z["ergebnis"] = {"ok": False, "version": str(a.get("version", "")), "grund": grund, "zeit": int(time.time())}
            self.merke()
            self.fortschritt("abgelehnt")
            if self.kind is None or self.kind.poll() is not None:
                self.weiter()

    def geh_zurueck(self, version: str, sicherung: str) -> None:
        alt = self.z["aktuell"]
        try:
            self.sichere_db("hand")
        except Exception as err:  # noqa: BLE001 – eine kaputte Datenbank darf den Rückweg nicht versperren
            sag(f"Stand vor dem Zurückgehen nicht gesichert: {err}")
        if sicherung:
            self.spiele_ein(sicherung)
        if alt not in self.z["uebersprungen"]:
            self.z["uebersprungen"].append(alt)
        self.z.update(aktuell=version, ergebnis={"ok": True, "version": version, "von": alt, "zurueck": version, "zeit": int(time.time())})
        self.z["verlauf"].insert(0, {"version": version, "zeit": int(time.time()), "art": "zurueck", "von": alt, "sicherung": ""})
        self.merke()

    def vorige(self) -> dict | None:
        """Die Version, auf die man von der jetzigen aus zurückgehen kann."""
        e = next((x for x in self.z["verlauf"] if x["art"] == "update" and x["version"] == self.z["aktuell"]), None)
        return {"version": e["von"], "sicherung": e["sicherung"]} if e and self.da(e.get("von", "")) else None

    # ---- Dauerbetrieb
    def weiter(self) -> bool:
        if self.ende:
            return False
        self.starte(self.z["aktuell"])
        return self.gesund(time.monotonic() + PRUEFZEIT)

    def absturz(self) -> None:
        code = self.kind.poll() if self.kind else None
        d = lies_json(self.ordner / "abstuerze.json", []) or []
        d.insert(0, {"zeit": int(time.time()), "version": self.z["aktuell"], "code": code, "zeilen": list(self.zeilen)[-25:]})
        schreibe_json(self.ordner / "abstuerze.json", d[:10])

    def lauf_schleife(self) -> None:
        signal.signal(signal.SIGTERM, lambda *_: setattr(self, "ende", True))
        signal.signal(signal.SIGINT, lambda *_: setattr(self, "ende", True))
        (self.ordner / "auftrag.json").unlink(missing_ok=True)
        self.bereite_vor()
        if not self.z["aktuell"]:
            raise SystemExit("Es ist keine Version installiert.")
        gut = self.kind is not None or self.weiter()
        abstuerze: list[float] = []
        while not self.ende:
            if not gut or self.kind is None or self.kind.poll() is not None:
                self.halte_an() if self.kind and self.kind.poll() is None else None
                self.absturz()
                jetzt = time.monotonic()
                abstuerze = [x for x in abstuerze if jetzt - x < 300] + [jetzt]
                if len(abstuerze) >= MAX_ABSTURZ:
                    from .notseite import zeige
                    sag("Startet nicht, Notseite ist offen")
                    zeige(self)
                    abstuerze = []
                    if self.ende:
                        break
                else:
                    time.sleep(1)
                gut = self.weiter()
                continue
            self.auftrag()
            gut = self.kind is not None and self.kind.poll() is None
            time.sleep(0.5)
        self.halte_an()


def haupt() -> None:
    p = argparse.ArgumentParser(description="Strom & Wärme Server")
    p.add_argument("--daten", default=os.environ.get("SW_DATEN", "/daten"))
    p.add_argument("--port", type=int, default=int(os.environ.get("SW_PORT", 8099)))
    p.add_argument("--bind", default=os.environ.get("SW_BIND", "0.0.0.0"))
    p.add_argument("--erst", default=os.environ.get("SW_ERST"), help="Ordner mit der mitgelieferten Version")
    a = p.parse_args()
    Starter(Path(a.daten), a.port, Path(a.erst) if a.erst else None, a.bind).lauf_schleife()
