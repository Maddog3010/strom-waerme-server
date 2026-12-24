"""Der Server als App in Home Assistant, das Startskript im Abbild und die ersten Schritte."""
import json
import os
import re
import subprocess
import sys

import pytest
from aiohttp import web

from install import start
from swserver import app as sw
from swserver.verbindungen import ha as ha_modul
from swserver.verbindungen import verwaltung
from werkzeuge import ha_app
from werkzeuge import paket as wz

from .conftest import PW
from .test_server import lege_bereit
from .test_verbindungen import bis, dwd_an, h, n  # noqa: F401


@pytest.fixture
async def ha_c(aiohttp_client, tmp_path, monkeypatch, gegen, schluessel, h):  # noqa: F811
    """Der Server, wie ihn der Supervisor startet. Dessen Schlüssel ist hier der von HA."""
    from .ha import SCHLUESSEL
    for a, b in {"SW_KANAL_URL": gegen.url + "/kanal", "SW_WORKER_URL": gegen.url, "SW_LAEUFT_AUF": "ha", "SW_KANAL": "stabil", "SUPERVISOR_TOKEN": SCHLUESSEL}.items():
        monkeypatch.setenv(a, b)
    monkeypatch.setattr(ha_modul, "SUPERVISOR", f"http://{h.adresse}")
    monkeypatch.setattr(verwaltung, "SUPERVISOR", f"http://{h.adresse}")
    k = sw.Kern(tmp_path / "daten")
    k.version = "0.1.0"
    cl = await aiohttp_client(sw.baue(k, mit_takt=False))
    cl.k, cl.h, cl.gegen, cl.schluessel = k, h, gegen, schluessel

    async def ruf(pfad, d=None, art=None, status=200):
        r = await cl.request(art or ("POST" if d is not None else "GET"), "/api/" + pfad, **({"json": d} if d is not None else {}))
        j = await r.json()
        assert r.status == status, j
        return j
    cl.ruf = ruf
    assert (await ruf("stand"))["laeuft_auf"] == "ha"
    await ruf("einrichten", {"code": k.benutzer.einrichtungs_code(), "name": "Chef Test", "passwort": PW})
    return cl


async def test_verbinden_mit_einem_tipp(ha_c):
    assert (await ha_c.ruf("verbindungen"))["direkt"] is True
    await ha_c.ruf("verbindungen/ha", {"direkt": True})
    await bis(lambda: ha_c.k.verb.ha.gut)
    v = (await ha_c.ruf("verbindungen"))["verbindungen"][0]
    assert v["direkt"] and v["adresse"] == ""
    # Der Schlüssel des Supervisors wechselt bei jedem Start und darf nirgends liegen bleiben
    assert ha_c.k.sp.eine("SELECT geheim FROM verbindung")["geheim"] == ""
    with pytest.raises(PermissionError):
        await ha_c.k.verb.ha.leitung.frage("call_service", domain="light", service="turn_on", service_data={})


async def test_app_darf_nicht(ha_c, monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "x" * 30)
    assert "neu" in (await ha_c.ruf("verbindungen/ha", {"direkt": True}, status=400))["fehler"]
    monkeypatch.delenv("SUPERVISOR_TOKEN")
    assert (await ha_c.ruf("verbindungen"))["direkt"] is False
    await ha_c.ruf("verbindungen/ha", {"direkt": True}, status=400)


async def test_ausserhalb_von_ha_gibt_es_den_weg_nicht(an):
    assert (await an.ruf("verbindungen"))["direkt"] is False
    await an.ruf("verbindungen/ha", {"direkt": True}, status=400)


async def test_home_assistant_startet(aiohttp_server, an, monkeypatch):
    async def weg(_):
        raise web.HTTPBadGateway
    a = web.Application()
    a.router.add_get("/api/websocket", weg)
    s = await aiohttp_server(a)
    r = await an.ruf("verbindungen/ha", {"adresse": f"127.0.0.1:{s.port}", "schluessel": "x" * 40}, status=400)
    assert r["fehler"] == "Home Assistant startet gerade."


async def test_updates_kommen_ueber_ha(ha_c, tmp_path):
    k = ha_c.k
    assert k.e["kanal"] == "stabil"
    lege_bereit(ha_c.gegen, tmp_path, ha_c.schluessel["stabil"], kanal="stabil")
    s = await ha_c.ruf("updates/pruefen", {})
    assert s["ueber_ha"] and s["neu"]["version"] == "0.1.1" and s["neu"]["neu"]
    assert not list((k.daten / "pakete").glob("*")) and k.updates.darf_von_selbst() == ""
    assert "Home Assistant" in (await ha_c.ruf("updates/installieren", {"version": "0.1.1"}, status=400))["fehler"]
    r = await ha_c.post("/api/updates/datei", data=b"x")
    assert r.status == 400


async def test_erste_schritte(an, n):  # noqa: F811
    s = (await an.ruf("uebersicht"))["schritte"]
    assert [x["id"] for x in s if not x["fertig"]] == ["wetter", "energie", "ha", "handy", "laut"]
    await dwd_an(an)
    assert (await an.ruf("uebersicht"))["schritte"][0]["fertig"]
    await an.ruf("schritte/weg", {})
    assert (await an.ruf("uebersicht"))["schritte"] == []


# ---- Die App für den Store
@pytest.mark.parametrize("kanal", ["beta", "stabil"])
def test_app_dateien(tmp_path, kanal):
    o = ha_app.baue(kanal, tmp_path)
    c = json.loads((o / "config.yaml").read_text())
    v = (wz.WURZEL / "VERSION").read_text().strip()
    assert c["version"] == v and c["environment"]["SW_KANAL"] == kanal and c["homeassistant_api"] and c["slug"] == o.name
    assert not {"hassio_api", "full_access", "privileged", "host_network", "docker_api", "map"} & set(c)       # mehr Rechte braucht sie nicht
    l = re.findall(r"^## (.+)$", (o / "CHANGELOG.md").read_text(), re.M)
    assert l[0] == v and len(l) <= 10 and {f.name for f in o.iterdir()} >= {"DOCS.md", "README.md", "icon.png", "logo.png", "translations"}
    assert json.loads((tmp_path / "repository.yaml").read_text())["name"]


# ---- Startskript
@pytest.mark.skipif(os.geteuid() != 0, reason="braucht root")
def test_start_gibt_rechte_ab(tmp_path):
    d = tmp_path / "data"
    (d / "sicherungen").mkdir(parents=True)
    (d / "options.json").write_text("{}")
    fremd = tmp_path / "fremd"
    fremd.write_text("x")
    (d / "verweis").symlink_to(fremd)
    p = tmp_path / "starter"
    p.mkdir()
    (p / "__init__.py").write_text("")
    (p / "__main__.py").write_text("import os,sys;open(os.environ['SW_DATEN']+'/neu','w').close();print(os.getuid(),os.getgroups());\ntry: os.setuid(0);print('root')\nexcept PermissionError: print('zu')")
    for x in [tmp_path, *list(tmp_path.parents)[:-1]]:
        x.chmod(x.stat().st_mode | 0o055)
    r = subprocess.run([sys.executable, str(wz.WURZEL / "install/start.py")], env={**os.environ, "SW_DATEN": str(d), "SW_BENUTZER": "nobody", "PYTHONPATH": str(tmp_path)}, cwd=tmp_path, capture_output=True, text=True)
    assert "zu" in r.stdout and "[]" in r.stdout and "root" not in r.stdout, r.stderr
    uid = int(r.stdout.split()[0])
    assert {(d / x).stat().st_uid for x in ("", "options.json", "sicherungen", "neu")} == {uid} and (d / "neu").stat().st_mode & 0o077 == 0
    assert fremd.stat().st_uid == 0                                   # ein Verweis zieht nichts außerhalb mit


def test_start_ohne_root(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 10099)
    los = []
    monkeypatch.setattr(os, "execv", lambda *a: los.append(a[1][1:]))
    alt = os.umask(0o022)
    start.haupt()
    os.umask(alt)
    assert los == [["-m", "starter"]]


def test_docker_bekommt_alle_dateien():
    """.dockerignore sperrt alles und erlaubt einzeln. Was das Dockerfile kopiert, muss dort stehen."""
    erlaubt = {z[1:].strip() for z in (wz.WURZEL / ".dockerignore").read_text().splitlines() if z.startswith("!")}
    for z in re.findall(r"^(?:COPY|ADD) (\S+) ", (wz.WURZEL / "Dockerfile").read_text(), re.M):
        assert z in erlaubt, z
