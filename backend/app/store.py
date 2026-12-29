"""The app's own small database: one file on this PC, never sent anywhere.

It keeps finished tests (so a build opens at once the next time), each day's prices, and what helped on the player's
builds. The app works the same without it: if the file cannot be used, every function here quietly does nothing.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import sqlite3
import threading
import time
import zlib
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Any

FILE = Path(__file__).resolve().parent.parent / "data" / "anvil.db"
KEEP_TESTS = 200
KEEP_DAYS = 120
TABLES = """
CREATE TABLE IF NOT EXISTS tests (key TEXT PRIMARY KEY, at REAL, body BLOB);
CREATE TABLE IF NOT EXISTS prices (league TEXT, name TEXT, day TEXT, div REAL, PRIMARY KEY (league, name, day)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS helped (build TEXT, what TEXT, class TEXT, skill TEXT, kind TEXT, dps REAL, ehp REAL, day TEXT, PRIMARY KEY (build, what)) WITHOUT ROWID;
"""
_lock = threading.Lock()
_old: dict[str, tuple[str, dict[str, tuple[str, float]]]] = {}


@contextlib.contextmanager
def _open() -> Iterator[sqlite3.Connection | None]:
    """The database, or None when it cannot be used. A broken file is set aside, not deleted."""
    with _lock:
        con = None
        try:
            for again in (False, True):
                try:
                    con = sqlite3.connect(FILE, timeout=1)
                    con.executescript(TABLES)
                    break
                except sqlite3.DatabaseError as exc:
                    if con:
                        con.close()
                    con = None
                    if again or isinstance(exc, sqlite3.OperationalError) or not FILE.is_file():
                        break
                    FILE.replace(FILE.with_name(f"anvil.unreadable-{int(time.time())}.db"))
        except OSError:
            con = None
        if con is None:
            yield None
            return
        try:
            yield con
            con.commit()
        finally:
            con.close()


def version() -> str:
    """The app's code and the Path of Building it uses: an update of either one makes every saved test old."""
    from app.pob_engine import find_pob2_install

    try:
        pob = (find_pob2_install() / "manifest.xml").stat().st_mtime_ns
    except (OSError, TypeError):
        pob = 0
    return f"{_code()}-{pob}"


@cache
def _code() -> str:
    """Changes with every update of the app, so results of older code are never shown as new."""
    made = hashlib.sha256()
    for path in sorted(Path(__file__).parent.rglob("*")):
        if path.suffix in (".py", ".lua"):
            made.update(path.read_bytes())
    return made.hexdigest()[:16]


def get(key: str) -> Any:
    try:
        with _open() as con:
            row = con.execute("SELECT body FROM tests WHERE key = ?", (f"{version()}:{key}",)).fetchone() if con else None
        return json.loads(zlib.decompress(row[0])) if row else None
    except (sqlite3.Error, zlib.error, ValueError, OSError):
        return None


def put(key: str, body: Any) -> None:
    with contextlib.suppress(sqlite3.Error, TypeError, ValueError, OSError), _open() as con:
        if con:
            con.execute("INSERT OR REPLACE INTO tests VALUES (?, ?, ?)", (f"{version()}:{key}", time.time(), zlib.compress(json.dumps(body).encode())))
            con.execute("DELETE FROM tests WHERE key NOT IN (SELECT key FROM tests ORDER BY at DESC LIMIT ?)", (KEEP_TESTS,))


def _day(ago: int = 0) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(time.time() - ago * 86400))


def save_prices(league: str, items: dict[str, dict[str, Any]]) -> None:
    with contextlib.suppress(sqlite3.Error, OSError), _open() as con:
        if con:
            con.executemany("INSERT OR REPLACE INTO prices VALUES (?, ?, ?, ?)", [(league, n, _day(), i["div"]) for n, i in items.items() if i.get("div")])
            con.execute("DELETE FROM prices WHERE day < ?", (_day(KEEP_DAYS),))


def price_before(league: str, name: str) -> tuple[int, float] | None:
    """(days ago, price in divines): the oldest price saved in the last week, not counting today."""
    today = _day()
    if _old.get(league, ("",))[0] != today:
        found: dict[str, tuple[str, float]] = {}
        with contextlib.suppress(sqlite3.Error, OSError), _open() as con:
            if con:
                for n, day, div in con.execute("SELECT name, day, div FROM prices WHERE league = ? AND day >= ? AND day < ? ORDER BY day DESC", (league, _day(7), today)):
                    found[n] = (day, div)
        _old[league] = (today, found)
    row = _old[league][1].get(name)
    if not row:
        return None
    days = round((time.mktime(time.strptime(today, "%Y-%m-%d")) - time.mktime(time.strptime(row[0], "%Y-%m-%d"))) / 86400)
    return days, row[1]


def save_helped(build: str, cls: str, skill: str, rows: list[dict[str, Any]]) -> None:
    with contextlib.suppress(sqlite3.Error, OSError), _open() as con:
        if con:
            con.execute("DELETE FROM helped WHERE build = ?", (build,))
            con.executemany("INSERT OR REPLACE INTO helped VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
                (build, r["name"], cls, skill, r["kind"], r["dps"], r["ehp"], _day()) for r in rows if r.get("name") and r["kind"] in ("Unique", "Anoint")])


def summary() -> dict[str, Any]:
    out: dict[str, Any] = {"builds": 0, "days": 0, "mb": 0, "helped": []}
    with contextlib.suppress(sqlite3.Error, OSError), _open() as con:
        if con:
            out["builds"] = con.execute("SELECT COUNT(DISTINCT build) FROM helped").fetchone()[0]
            out["days"] = con.execute("SELECT COUNT(DISTINCT day) FROM prices").fetchone()[0]
            out["mb"] = round(FILE.stat().st_size / 1e6, 1)
            out["helped"] = [{"name": n, "kind": k, "builds": c, "dps": round(d, 1), "ehp": round(e, 1)} for n, k, c, d, e in con.execute(
                "SELECT what, kind, COUNT(*), AVG(dps), AVG(ehp) FROM helped GROUP BY what, kind HAVING COUNT(*) >= 2 ORDER BY COUNT(*) DESC, AVG(dps) + AVG(ehp) DESC LIMIT 8")]
    return out


def forget() -> int:
    """Deletes the database and any set-aside copy."""
    gone = 0
    with _lock:
        _old.clear()
        for path in (FILE, *FILE.parent.glob(FILE.stem + ".unreadable-*.db")):
            with contextlib.suppress(OSError):
                if path.is_file():
                    path.unlink()
                    gone += 1
    return gone
