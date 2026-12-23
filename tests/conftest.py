import json
from pathlib import Path

import pytest
from aiohttp import web

from swserver import app as sw
from swserver.app import Kern, baue
from werkzeuge import paket as wz

PW = "ein langes Passwort"


@pytest.fixture
def schluessel(tmp_path, monkeypatch):
    b, s = wz.neues_paar(), wz.neues_paar()
    f = tmp_path / "schluessel.json"
    f.write_text(json.dumps({"beta": b[1], "stabil": s[1]}))
    monkeypatch.setenv("SW_SCHLUESSEL", str(f))
    return {"beta": b[0], "stabil": s[0]}


class Gegenstelle:
    """Spielt GitHub und den Worker."""

    def __init__(self):
        self.dateien, self.anfragen, self.antwort = {}, [], {}

    async def geh(self, req):
        if req.method == "GET":
            if req.path in self.dateien:
                return web.Response(body=self.dateien[req.path])
            raise web.HTTPNotFound
        d = await req.json()
        self.anfragen.append((req.path, d))
        s, a = self.antwort.get(req.path, (200, {"ok": True, "id": "a1b2c3d4e5"}))
        return web.json_response(a, status=s)


@pytest.fixture
async def gegen(aiohttp_server):
    g = Gegenstelle()
    a = web.Application(client_max_size=10**8)
    a.router.add_route("*", "/{x:.*}", g.geh)
    s = await aiohttp_server(a)
    g.url = str(s.make_url("")).rstrip("/")
    return g


@pytest.fixture
async def c(aiohttp_client, tmp_path, monkeypatch, gegen, schluessel):
    monkeypatch.setenv("SW_KANAL_URL", gegen.url + "/kanal")
    monkeypatch.setenv("SW_WORKER_URL", gegen.url)
    k = Kern(tmp_path / "daten")
    k.version = "0.1.0"                     # die Tests rund um Updates zählen von hier aus
    cl = await aiohttp_client(baue(k, mit_takt=False))
    cl.k = k

    async def ruf(pfad, d=None, art=None, status=200):
        r = await cl.request(art or ("POST" if d is not None else "GET"), "/api/" + pfad, **({"json": d} if d is not None else {}))
        j = await r.json()
        assert r.status == status, j
        return j
    cl.ruf = ruf
    return cl


@pytest.fixture
async def an(c):
    await c.ruf("einrichten", {"code": c.k.benutzer.einrichtungs_code(), "name": "Chef Test", "passwort": PW})
    return c
