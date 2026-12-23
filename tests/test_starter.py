"""Echter Starter, echtes Programm, echte Pakete."""
import http.cookiejar
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from werkzeuge import paket as wz

from .conftest import PW
from .test_server import lege_bereit

HAENGT = "import time\nprint('hänge fest', flush=True)\ntime.sleep(999)\n"
KAPUTT = "raise RuntimeError('absichtlich kaputt')\n"


def frei() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Still(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Lauf:
    def __init__(self, tmp, schluessel):
        self.tmp, self.privat, self.port, self.daten = tmp, schluessel["beta"], frei(), tmp / "daten"
        self.netz = tmp / "netz"
        self.netz.mkdir()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Still, directory=str(self.netz)))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        self.dateien = self
        self.p = None
        self.log = tmp / "log.txt"
        self.o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.erst = tmp / "erst"
        _, p = lege_bereit(self, tmp, self.privat, "0.1.0")
        wz.paket.entpacke(p, self.erst, "0.1.0")
        (self.netz / "kanal/beta.json").unlink()

    def __setitem__(self, weg, b):      # lege_bereit schreibt hierhin
        f = self.netz / weg.lstrip("/")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)

    def start(self):
        u = {**os.environ, "SW_KANAL_URL": self.url + "/kanal", "SW_WORKER_URL": self.url, "SW_PRUEFZEIT": "8", "PYTHONPATH": str(wz.WURZEL)}
        self.p = subprocess.Popen([sys.executable, "-m", "starter", "--daten", str(self.daten), "--port", str(self.port), "--bind", "127.0.0.1", "--erst", str(self.erst)],
                                  env=u, stdout=self.log.open("a"), stderr=subprocess.STDOUT, start_new_session=True)

    def aus(self, sig=signal.SIGTERM):
        if self.p and self.p.poll() is None:
            os.killpg(self.p.pid, sig) if sig == signal.SIGKILL else self.p.send_signal(sig)
            self.p.wait(20)

    def ruf(self, weg, d=None, art=None, roh=False):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/{weg}", json.dumps(d).encode() if d is not None else None, {"content-type": "application/json"}, method=art)
        with self.o.open(r, timeout=20) as a:
            return a.read().decode() if roh else json.load(a)

    def warte(self, f, sek=40):
        ende = time.time() + sek
        while time.time() < ende:
            try:
                if x := f():
                    return x
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(0.15)
        raise AssertionError("Zeit abgelaufen\n" + self.log.read_text()[-3000:])

    def version(self, v):
        return self.warte(lambda: self.ruf("api/gesund").get("version") == v and self.ruf("api/gesund")["ok"])

    def zustand(self):
        return json.loads((self.daten / "starter/zustand.json").read_text())

    def richte_ein(self):
        self.start()
        self.version("0.1.0")
        code = re.search(r"Einrichtungs-Code: (\d{3} \d{3})", self.log.read_text())[1]
        self.ruf("api/einrichten", {"code": code, "name": "Chef", "passwort": PW})

    def biete(self, version, main=None):
        """Ein unterschriebenes Paket bereitlegen, auf Wunsch mit kaputtem Programm."""
        f = wz.WURZEL / "swserver/__main__.py"
        alt = f.read_text()
        try:
            if main:
                f.write_text(main)
            lege_bereit(self, self.tmp, self.privat, version)
        finally:
            f.write_text(alt)
        assert self.ruf("api/updates/pruefen", {})["neu"]["version"] == version

    def nimm(self, version):
        self.ruf("api/updates/installieren", {"version": version})


@pytest.fixture
def lauf(tmp_path, schluessel):
    l = Lauf(tmp_path, schluessel)
    yield l
    l.aus(signal.SIGKILL)
    l.srv.shutdown()


def test_gutes_update_und_von_hand_zurueck(lauf):
    lauf.richte_ein()
    lauf.ruf("api/einstellungen", {"update_zeit": "05:05"}, "PUT")
    lauf.biete("0.1.1")
    lauf.nimm("0.1.1")
    lauf.version("0.1.1")
    lauf.warte(lambda: lauf.zustand()["aktuell"] == "0.1.1" and lauf.zustand()["probe"] is None)
    assert lauf.ruf("api/einstellungen")["einstellungen"]["update_zeit"] == "05:05"      # Anmeldung und Einstellungen bleiben
    lauf.ruf("api/einstellungen", {"update_zeit": "06:06"}, "PUT")
    lauf.ruf("api/updates/zurueck", {})
    lauf.version("0.1.0")
    assert lauf.ruf("api/einstellungen")["einstellungen"]["update_zeit"] == "05:05"      # Stand von vor dem Update
    s = lauf.warte(lambda: lauf.ruf("api/updates/pruefen", {}))
    assert s["neu"]["uebersprungen"]                                                      # kommt nachts nicht gleich wieder
    lauf.aus()
    lauf.start()
    lauf.version("0.1.0")


@pytest.mark.parametrize("main", [KAPUTT, HAENGT], ids=["stuerzt_ab", "haengt"])
def test_kaputte_version_geht_von_selbst_zurueck(lauf, main):
    lauf.richte_ein()
    lauf.ruf("api/einstellungen", {"update_zeit": "05:05"}, "PUT")
    lauf.biete("0.1.1", main)
    lauf.nimm("0.1.1")
    lauf.warte(lambda: "0.1.1" in lauf.zustand()["uebersprungen"])
    lauf.version("0.1.0")
    assert lauf.ruf("api/einstellungen")["einstellungen"]["update_zeit"] == "05:05"
    j = lauf.ruf("api/pruefung", {"punkt": "server.update"})
    assert j["ergebnis"]["ergebnis"] == "programm" and ("absichtlich kaputt" in json.dumps(j["bericht"]) or "hänge fest" in json.dumps(j["bericht"], ensure_ascii=False))
    lauf.biete("0.1.2")                                                                   # die nächste gute Version geht wieder
    lauf.nimm("0.1.2")
    lauf.version("0.1.2")


def test_stromausfall_mitten_im_update(lauf):
    lauf.richte_ein()
    lauf.ruf("api/einstellungen", {"update_zeit": "05:05"}, "PUT")
    lauf.biete("0.1.1", HAENGT)
    lauf.nimm("0.1.1")
    lauf.warte(lambda: lauf.zustand()["probe"])
    lauf.aus(signal.SIGKILL)
    lauf.start()
    lauf.version("0.1.0")
    z = lauf.zustand()
    assert z["probe"] is None and "unterbrochen" in z["ergebnis"]["grund"] and "0.1.1" not in z["uebersprungen"]
    assert lauf.ruf("api/einstellungen")["einstellungen"]["update_zeit"] == "05:05"


def test_herunterfahren_mitten_im_update(lauf):
    lauf.richte_ein()
    lauf.biete("0.1.1", HAENGT)
    lauf.nimm("0.1.1")
    lauf.warte(lambda: "hänge fest" in lauf.log.read_text())
    lauf.aus()                                                                            # systemctl stop
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", lauf.port))                                                  # nichts läuft verwaist weiter
    assert not subprocess.run(["pgrep", "-f", str(lauf.daten)], capture_output=True).stdout
    lauf.start()
    lauf.version("0.1.0")
    assert lauf.zustand()["probe"] is None


def test_untergeschobener_auftrag_wird_abgelehnt(lauf):
    lauf.richte_ein()
    h, p = lege_bereit(lauf, lauf.tmp, wz.neues_paar()[0], "0.1.1")
    (lauf.daten / "pakete").mkdir(exist_ok=True)
    (lauf.daten / "pakete/0.1.1.tar.gz").write_bytes(p.read_bytes())
    (lauf.daten / "starter/auftrag.json").write_text(json.dumps({"art": "installieren", "version": "0.1.1", "kanal_datei": h}))
    lauf.warte(lambda: "Unterschrift" in (lauf.zustand()["ergebnis"] or {}).get("grund", ""))
    lauf.version("0.1.0")
    assert not (lauf.daten / "programm/0.1.1").exists()


def test_abgestuerztes_programm_startet_neu(lauf):
    lauf.richte_ein()
    pid = int(subprocess.check_output(["pgrep", "-P", str(lauf.p.pid)]).split()[0])
    os.kill(pid, signal.SIGKILL)
    lauf.warte(lambda: (lauf.daten / "starter/abstuerze.json").exists())
    lauf.version("0.1.0")
    assert lauf.ruf("api/uebersicht")["abstuerze"] == 1


def test_sicherung_einspielen(lauf):
    lauf.richte_ein()
    lauf.ruf("api/einstellungen", {"update_zeit": "05:05"}, "PUT")
    n = lauf.ruf("api/sicherungen", {})["name"]
    lauf.ruf("api/einstellungen", {"update_zeit": "06:06"}, "PUT")
    lauf.ruf("api/sicherungen/einspielen", {"name": n})
    lauf.warte(lambda: (lauf.zustand()["ergebnis"] or {}).get("sicherung") == n)
    lauf.version("0.1.0")
    assert lauf.ruf("api/einstellungen")["einstellungen"]["update_zeit"] == "05:05"
    assert len([s for s in lauf.ruf("api/sicherungen")["sicherungen"] if s["art"] == "hand"]) >= 1                           # der Stand von vorher ist auch gesichert


def test_notseite(lauf):
    lauf.richte_ein()
    lauf.biete("0.1.1")
    lauf.nimm("0.1.1")
    lauf.version("0.1.1")
    lauf.warte(lambda: lauf.zustand()["aktuell"] == "0.1.1")
    (lauf.daten / "programm/0.1.1/swserver/__main__.py").write_text(KAPUTT)               # geht erst später kaputt
    lauf.aus()
    lauf.start()
    s = lauf.warte(lambda: "startet nicht" in (x := lauf.ruf("", roh=True)) and x)
    assert "Zurück auf 0.1.0" in s and "absichtlich kaputt" in s and str(lauf.daten) not in s
    def tu(pw, tat):
        d = urllib.parse.urlencode({"pw": pw, "tat": tat}).encode()
        return lauf.o.open(f"http://127.0.0.1:{lauf.port}/", d, timeout=20).read().decode()
    assert "stimmt nicht" in tu("falsch", "zurueck")
    assert json.loads(tu(PW, "datei"))["punkt"] == "server.startet_nicht"
    assert "Startet neu" in tu(PW, "zurueck")
    lauf.version("0.1.0")
