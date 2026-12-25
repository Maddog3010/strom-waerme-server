"""Datenbank: eine SQLite-Datei. Änderungen am Aufbau laufen als nummerierte Schritte."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

SCHRITTE = [
    """
    CREATE TABLE einstellung(name TEXT PRIMARY KEY, wert TEXT NOT NULL);
    CREATE TABLE benutzer(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, rolle TEXT NOT NULL,
      passwort TEXT NOT NULL DEFAULT '', angelegt INTEGER NOT NULL, zuletzt INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE sitzung(hash TEXT PRIMARY KEY, benutzer INTEGER NOT NULL REFERENCES benutzer(id) ON DELETE CASCADE,
      angelegt INTEGER NOT NULL, zuletzt INTEGER NOT NULL);
    CREATE TABLE protokoll(id INTEGER PRIMARY KEY, zeit INTEGER NOT NULL, wer TEXT NOT NULL, art TEXT NOT NULL, text TEXT NOT NULL, weil TEXT NOT NULL DEFAULT '');
    CREATE INDEX protokoll_zeit ON protokoll(zeit);
    CREATE TABLE ticket(nr INTEGER PRIMARY KEY, id TEXT NOT NULL DEFAULT '', art TEXT NOT NULL, betreff TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'wartet_versand',
      behoben TEXT NOT NULL DEFAULT '', angelegt INTEGER NOT NULL, geaendert INTEGER NOT NULL, neu INTEGER NOT NULL DEFAULT 0, fehler TEXT NOT NULL DEFAULT '');
    CREATE TABLE nachricht(ticket INTEGER NOT NULL REFERENCES ticket(nr) ON DELETE CASCADE, n INTEGER NOT NULL, wer TEXT NOT NULL, text TEXT NOT NULL DEFAULT '',
      zeit INTEGER NOT NULL, bild TEXT NOT NULL DEFAULT '', bericht TEXT NOT NULL DEFAULT '', offen INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(ticket, n));
    CREATE TABLE bericht(nummer TEXT PRIMARY KEY, zeit INTEGER NOT NULL, punkt TEXT NOT NULL, ergebnis TEXT NOT NULL, inhalt TEXT NOT NULL);
    """,
    """
    CREATE TABLE verbindung(id INTEGER PRIMARY KEY, art TEXT NOT NULL UNIQUE, adresse TEXT NOT NULL DEFAULT '', geheim TEXT NOT NULL DEFAULT '', angelegt INTEGER NOT NULL);
    CREATE TABLE geraet(id INTEGER PRIMARY KEY, verbindung INTEGER NOT NULL REFERENCES verbindung(id) ON DELETE CASCADE, fremd TEXT NOT NULL, name TEXT NOT NULL, integration TEXT NOT NULL DEFAULT '',
      raum TEXT NOT NULL DEFAULT '', art TEXT NOT NULL, zuordnung TEXT NOT NULL DEFAULT '{}', richtung INTEGER NOT NULL DEFAULT 0, fehlt INTEGER NOT NULL DEFAULT 0, angelegt INTEGER NOT NULL, UNIQUE(verbindung, fremd));
    CREATE TABLE platz(modul TEXT NOT NULL, platz TEXT NOT NULL, verbindung INTEGER REFERENCES verbindung(id) ON DELETE CASCADE, geraet INTEGER REFERENCES geraet(id) ON DELETE CASCADE, PRIMARY KEY(modul, platz));
    """,
    """
    CREATE TABLE wetter_tag(tag TEXT PRIMARY KEY, tmin REAL, tmax REAL, boeen REAL, regen REAL, stufe INTEGER NOT NULL DEFAULT 0);
    """,
    """
    CREATE TABLE empfaenger(id INTEGER PRIMARY KEY, dienst TEXT NOT NULL UNIQUE, name TEXT NOT NULL, ab INTEGER NOT NULL DEFAULT 2, nina INTEGER NOT NULL DEFAULT 1, regen INTEGER NOT NULL DEFAULT 0,
      ende INTEGER NOT NULL DEFAULT 0, erinnern INTEGER NOT NULL DEFAULT 1, kritisch INTEGER NOT NULL DEFAULT 0, an INTEGER NOT NULL DEFAULT 1, angelegt INTEGER NOT NULL);
    CREATE TABLE erinnerung(id INTEGER PRIMARY KEY, text TEXT NOT NULL, art TEXT NOT NULL, grenze INTEGER NOT NULL DEFAULT 0, vorlauf INTEGER NOT NULL DEFAULT 60, an INTEGER NOT NULL DEFAULT 1,
      gemeldet INTEGER NOT NULL DEFAULT 0, zuletzt INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE meldung(id INTEGER PRIMARY KEY, zeit INTEGER NOT NULL, art TEXT NOT NULL, stufe INTEGER NOT NULL, titel TEXT NOT NULL, text TEXT NOT NULL, weil TEXT NOT NULL DEFAULT '', an TEXT NOT NULL DEFAULT '{}',
      vorgang INTEGER NOT NULL DEFAULT 0, leise INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX meldung_zeit ON meldung(zeit);
    """,
    """
    CREATE TABLE energie(zeit INTEGER PRIMARY KEY, erz REAL NOT NULL, direkt REAL NOT NULL, akku_s REAL NOT NULL, akku_n REAL NOT NULL, netz REAL NOT NULL, ein REAL NOT NULL, last REAL NOT NULL,
      lade_s REAL NOT NULL, lade_n REAL NOT NULL, bezug REAL NOT NULL, sek REAL NOT NULL, art INTEGER NOT NULL DEFAULT 0);
    """,
    """
    CREATE TABLE preis(zeit INTEGER PRIMARY KEY, ct REAL NOT NULL);
    """,
    """
    ALTER TABLE preis ADD COLUMN art INTEGER NOT NULL DEFAULT 0;
    CREATE TABLE verbraucher(id INTEGER PRIMARY KEY, geraet INTEGER REFERENCES geraet(id) ON DELETE SET NULL, fremd TEXT NOT NULL UNIQUE, name TEXT NOT NULL, zuordnung TEXT NOT NULL DEFAULT '{}', angelegt INTEGER NOT NULL);
    CREATE TABLE verbrauch(zeit INTEGER NOT NULL, wer INTEGER NOT NULL, kwh REAL NOT NULL, art INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(zeit, wer)) WITHOUT ROWID;
    CREATE TABLE energie_jahr(jahr INTEGER PRIMARY KEY, erz REAL NOT NULL, bezug REAL NOT NULL, ein REAL NOT NULL);
    """,
    """
    ALTER TABLE empfaenger ADD COLUMN strom INTEGER NOT NULL DEFAULT 1;
    """,
    """
    ALTER TABLE empfaenger ADD COLUMN markise INTEGER NOT NULL DEFAULT 1;
    CREATE TABLE fahrt(id INTEGER PRIMARY KEY, zeit INTEGER NOT NULL, platz TEXT NOT NULL, ziel INTEGER NOT NULL, wer TEXT NOT NULL, grund TEXT NOT NULL DEFAULT '', stand TEXT NOT NULL, text TEXT NOT NULL DEFAULT '');
    CREATE INDEX fahrt_zeit ON fahrt(platz, zeit);
    """,
    """
    ALTER TABLE fahrt ADD COLUMN art TEXT NOT NULL DEFAULT '';
    CREATE TABLE probelauf(id INTEGER PRIMARY KEY, zeit INTEGER NOT NULL, platz TEXT NOT NULL, ziel INTEGER NOT NULL, grund TEXT NOT NULL DEFAULT '', art TEXT NOT NULL DEFAULT '');
    CREATE INDEX probelauf_zeit ON probelauf(platz, zeit);
    """,
    """
    CREATE TABLE rollo(id INTEGER PRIMARY KEY AUTOINCREMENT, geraet INTEGER NOT NULL REFERENCES geraet(id) ON DELETE CASCADE, e TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', angaben TEXT NOT NULL DEFAULT '{}',
      angelegt INTEGER NOT NULL, UNIQUE(geraet, e));
    """,
    """
    ALTER TABLE empfaenger ADD COLUMN rollo INTEGER NOT NULL DEFAULT 0;
    """,
]


class Speicher:
    def __init__(self, pfad: Path) -> None:
        self.pfad = Path(pfad)
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.pfad, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.pfad.chmod(0o600)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=5000")
        self._aufbau()

    def _aufbau(self) -> None:
        stand = self.db.execute("PRAGMA user_version").fetchone()[0]
        if stand > len(SCHRITTE):
            raise RuntimeError(f"Die Datenbank stammt von einer neueren Version (Aufbau {stand}, bekannt {len(SCHRITTE)}).")
        for n in range(stand, len(SCHRITTE)):
            self.db.executescript(f"BEGIN;{SCHRITTE[n]};PRAGMA user_version={n + 1};COMMIT;")

    def close(self) -> None:
        self.db.close()

    def tu(self, sql: str, *werte) -> sqlite3.Cursor:
        return self.db.execute(sql, werte)

    def alle(self, sql: str, *werte) -> list[dict]:
        return [dict(r) for r in self.db.execute(sql, werte)]

    def eine(self, sql: str, *werte) -> dict | None:
        r = self.db.execute(sql, werte).fetchone()
        return dict(r) if r else None

    def wert(self, name: str, sonst=None):
        r = self.db.execute("SELECT wert FROM einstellung WHERE name=?", (name,)).fetchone()
        return json.loads(r[0]) if r else sonst

    def setze(self, name: str, wert) -> None:
        self.db.execute("INSERT INTO einstellung(name, wert) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET wert=excluded.wert", (name, json.dumps(wert, ensure_ascii=False)))

    def pruefe(self) -> bool:
        try:
            return self.db.execute("SELECT COUNT(*) FROM einstellung").fetchone() is not None
        except sqlite3.Error:
            return False


class Protokoll:
    """Wer hat wann was getan, und warum."""

    TAGE = 90

    def __init__(self, sp: Speicher) -> None:
        self.sp = sp

    def schreib(self, wer: str, art: str, text: str, weil: str = "") -> None:
        self.sp.tu("INSERT INTO protokoll(zeit, wer, art, text, weil) VALUES(?,?,?,?,?)", int(time.time()), wer, art, text, weil)

    def lies(self, vor: int = 0, zahl: int = 50) -> list[dict]:
        return self.sp.alle("SELECT * FROM protokoll WHERE (?=0 OR id<?) ORDER BY id DESC LIMIT ?", vor, vor, min(zahl, 200))

    def raeume_auf(self) -> None:
        self.sp.tu("DELETE FROM protokoll WHERE zeit<?", int(time.time()) - self.TAGE * 86400)
