"""Erster Schritt im Docker-Abbild: Der Datenordner gehört danach dem Benutzer stromwaerme, und nur der führt das Programm aus.

Home Assistant legt den Ordner als root an, deshalb startet das Abbild als root und gibt die Rechte sofort ab.
"""
import os
import pwd
import sys
from pathlib import Path


def uebergib(daten: Path, uid: int, gid: int) -> None:
    daten.mkdir(parents=True, exist_ok=True)
    os.chown(daten, uid, gid)
    daten.chmod(0o700)
    for ordner, unter, dateien in os.walk(daten):                  # Verweisen nie folgen
        for n in unter + dateien:
            p = os.path.join(ordner, n)
            if os.lstat(p).st_uid != uid:
                os.chown(p, uid, gid, follow_symlinks=False)


def haupt() -> None:
    if os.geteuid() == 0:
        b = pwd.getpwnam(os.environ.get("SW_BENUTZER", "stromwaerme"))
        try:
            uebergib(Path(os.environ["SW_DATEN"]), b.pw_uid, b.pw_gid)
        except OSError as err:
            sys.exit(f"Der Datenordner lässt sich nicht einrichten: {err}")
        os.setgroups([])
        os.setgid(b.pw_gid)
        os.setuid(b.pw_uid)
        os.environ["HOME"] = os.environ["SW_DATEN"]
    os.umask(0o077)
    os.execv(sys.executable, [sys.executable, "-m", "starter"])


if __name__ == "__main__":
    haupt()
