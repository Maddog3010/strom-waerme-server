"""Notseite: erscheint, wenn das Programm mehrmals hintereinander nicht startet. Braucht nur die Standardbibliothek."""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import secrets
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CSS = """*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:20px;font:500 16px/1.45 system-ui,sans-serif;color:#fbf8f4;
background:radial-gradient(circle at 80% 10%,#6b5344,#2c2529 62%)}main{width:min(560px,100%);padding:26px;border-radius:24px;background:rgba(28,24,28,.62);border:1px solid rgba(255,255,255,.2)}
h1{font-size:24px;margin:0 0 6px}p{color:#dcd5cd;margin:0 0 14px}ul{list-style:none;padding:0;margin:0 0 16px}li{padding:10px 0;border-top:1px solid rgba(255,255,255,.13)}li b{display:block}li span{color:#c4bcb3;font-size:14px}
input{width:100%;padding:12px 14px;border-radius:13px;border:1px solid rgba(255,255,255,.3);background:rgba(255,255,255,.09);color:inherit;font:inherit;margin:6px 0 14px}
button{font:600 16px system-ui;padding:12px 18px;border-radius:13px;border:1px solid rgba(255,255,255,.25);background:rgba(255,255,255,.14);color:inherit;margin:0 8px 8px 0;cursor:pointer}button.h{background:#0f7566;border-color:#0c665a}
button:focus-visible,input:focus-visible{outline:3px solid #2dd4bf;outline-offset:2px}.f{color:#fca5a5}pre{white-space:pre-wrap;word-break:break-word;font-size:12.5px;max-height:220px;overflow:auto;background:rgba(0,0,0,.35);padding:12px;border-radius:12px}"""


def _admin_ok(db, passwort: str) -> bool:
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            zeilen = c.execute("SELECT passwort FROM benutzer WHERE rolle='admin'").fetchall()
        finally:
            c.close()
        for (p,) in zeilen:
            salz, h = (base64.b64decode(x) for x in p.split("$"))
            if hmac.compare_digest(hashlib.scrypt(passwort.encode()[:800], salt=salz, n=2**14, r=8, p=1, maxmem=1 << 26), h):
                return True
    except (sqlite3.Error, ValueError):
        pass
    return False


def bericht(st) -> dict:
    a = (json.loads((st.ordner / "abstuerze.json").read_text("utf-8")) or [{}])[0]
    return {"form": 1, "punkt": "server.startet_nicht", "ergebnis": "programm", "version": st.z["aktuell"],
            "zeilen": [z.replace(str(st.daten), "<daten>") for z in a.get("zeilen", [])], "vorige": (st.vorige() or {}).get("version", "")}


def sende(st) -> bool:
    """Eigene Zufallsnummer: Die Antwort kann hier niemand abholen, der Bericht kommt trotzdem an."""
    url = os.environ.get("SW_WORKER_URL", "https://stats.stromwaerme.dev").rstrip("/") + "/v1/server/tickets/new"
    b = bericht(st)
    daten = json.dumps({"inst": secrets.token_hex(8), "secret": secrets.token_urlsafe(24), "subject": "Strom & Wärme startet nicht", "cat": "fehler",
                        "text": "Gesendet von der Notseite. Eine Antwort ist nicht möglich.", "version": st.z["aktuell"], "bericht": b}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, daten, {"content-type": "application/json", "user-agent": "strom-waerme-server"}), timeout=15) as r:
            return bool(json.load(r).get("ok"))
    except (OSError, ValueError):
        return False


def zeige(st) -> None:
    code = f"{secrets.randbelow(10**8):08d}"
    print(f"[starter] Notfall-Code: {code}", flush=True)
    fertig = threading.Event()
    schloss = threading.Lock()
    fehl: list[float] = []
    merk = {"text": "", "tat": ""}

    class Seite(BaseHTTPRequestHandler):
        def log_message(self, *a) -> None:
            pass

        def _aus(self, status: int, inhalt: str, typ: str = "text/html; charset=utf-8", kopf: dict | None = None) -> None:
            b = inhalt.encode()
            self.send_response(status)
            for k, v in {"content-type": typ, "content-length": str(len(b)), "cache-control": "no-store", "x-frame-options": "DENY",
                         "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'", **(kopf or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self) -> None:
            if self.path.startswith("/api/"):
                return self._aus(503, '{"ok":false,"notseite":true}', "application/json")
            v = st.vorige()
            db = "Die Datenbank ist da" if st.db.exists() else "Die Datenbank fehlt"
            zk = f'<button class="h" name="tat" value="zurueck">Zurück auf {html.escape(v["version"])}</button>' if v else ""
            zeilen = html.escape("\n".join(bericht(st)["zeilen"])) or "keine Ausgabe"
            self._aus(200, f"""<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Strom &amp; Wärme startet nicht</title><style>{CSS}</style>
<main><h1>Strom &amp; Wärme startet nicht</h1><p>Diese Notseite kommt vom Starter, nicht vom Programm.</p>{f'<p class="f" role="alert">{html.escape(merk["text"])}</p>' if merk["text"] else ""}
<ul><li><b>Version {html.escape(st.z["aktuell"])} bricht beim Start ab</b><span>mehrmals versucht</span></li><li><b>{db}</b><span>Zurückgehen spielt den Stand von vor dem Update ein.</span></li></ul>
<form method="post"><label>Admin-Passwort oder Notfall-Code aus der Konsole<input name="pw" type="password" autocomplete="current-password" required></label>
{zk}<button name="tat" value="neu">Noch einmal versuchen</button><button name="tat" value="datei">Bericht speichern</button><button name="tat" value="senden">Bericht anonym senden</button></form>
<details><summary>Das steht im Bericht</summary><pre>{zeilen}</pre></details></main></html>""")

        def do_POST(self) -> None:
            n = min(int(self.headers.get("content-length") or 0), 4000)
            f = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
            pw, tat = f.get("pw", [""])[0], f.get("tat", [""])[0]
            with schloss:
                fehl[:] = [x for x in fehl if time.monotonic() - x < 900]
                ok = len(fehl) < 5 and (hmac.compare_digest(pw.strip().encode(), code.encode()) or _admin_ok(st.db, pw))
                if not ok:
                    fehl.append(time.monotonic())
            if not ok:
                merk["text"] = "Das Passwort stimmt nicht." if len(fehl) < 5 else "Zu viele Versuche. Warte 15 Minuten."
                return self._aus(303, "", kopf={"location": "/"})
            merk["text"] = ""
            if tat == "datei":
                return self._aus(200, json.dumps(bericht(st), ensure_ascii=False, indent=1), "application/json", {"content-disposition": 'attachment; filename="Bericht_Strom-Waerme.json"'})
            if tat == "senden":
                merk["text"] = "Der Bericht ist angekommen. Danke." if sende(st) else "Senden hat nicht geklappt. Speichere den Bericht als Datei."
                return self._aus(303, "", kopf={"location": "/"})
            if tat in ("zurueck", "neu"):
                merk["tat"] = tat
                self._aus(200, '<!doctype html><html lang="de"><meta charset="utf-8"><meta http-equiv="refresh" content="8;url=/"><title>Startet</title><style>' + CSS + "</style><main><h1>Startet neu</h1><p>Die Seite lädt gleich von selbst.</p></main></html>")
                return fertig.set()
            self._aus(303, "", kopf={"location": "/"})

    srv = ThreadingHTTPServer((st.bind, st.port), Seite)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    while not fertig.wait(0.5) and not st.ende:
        pass
    time.sleep(0.3)
    srv.shutdown()
    srv.server_close()
    if merk["tat"] == "zurueck" and (v := st.vorige()):
        st.geh_zurueck(v["version"], v["sicherung"])
