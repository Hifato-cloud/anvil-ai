"""Timeless jewels: which seeds of Heroic Tragedy and Undying Hate are best in a build's own sockets.

A timeless jewel turns every notable near its socket into another one. Which one depends on the socket, the
notable and the seed on the jewel, and data/timeless holds that table (see its README for who made it). The
worth of what comes out is not guessed: Path of Building calculates the build with the jewel in.

Not covered: the desecrated lines of Undying Hate, and small passives beyond what Path of Building does itself.
"""
from __future__ import annotations

import json
import math
import struct
import time
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

from app.pob_engine import PobEngine
from app.tools.trade import TRADE_SEARCH_URL

DATA = Path(__file__).resolve().parent.parent / "data" / "timeless"
_STAT = "explicit.stat_3418580811|"
JEWELS: dict[str, dict[str, Any]] = {
    "kalguur": {
        "name": "Heroic Tragedy", "file": "heroic_tragedy.bin",
        "names": {"Vorana": 21, "Medved": 22, "Olroth": 23},
        "lines": "Remembrancing {seed} songworthy deeds by the line of {name}\nPassives in radius are Conquered by the Kalguur",
    },
    "abyss": {
        "name": "Undying Hate", "file": "undying_hate.bin",
        "names": {"Amanamu": 24, "Kulemak": 25, "Kurgal": 26, "Tecrod": 27, "Ulaman": 28},
        "lines": "Glorifying the defilement of {seed} souls in tribute to {name}\nPassives in radius are Conquered by the Abyssals\n"
                 "Desecration makes this item unstable",
    },
}
FILTERS_PER_LINK = 10  # the trade site refuses searches with many more
SHORTLIST = 14  # seeds Path of Building calculates in full, for each goal and socket
SHOWN = 5
BUDGET_S = 150.0
TREE = "1_0"  # the passive tree the tables were made from: on another one the same seed gives other notables


class Table:
    """One jewel's table: for each socket and notable, one byte per seed naming what the notable becomes."""

    def __init__(self, path: Path) -> None:
        raw = zlib.decompress(path.read_bytes())
        if raw[:4] != b"TJL2":
            raise ValueError(f"{path.name} is not a timeless jewel table.")
        self.low, self.high = struct.unpack("<HH", raw[5:9])
        self.pool: list[str] = []
        at = 10
        for _ in range(raw[9]):
            size = raw[at]
            self.pool.append(raw[at + 1:at + 1 + size].decode("ascii"))
            at += 1 + size
        sockets, at = raw[at], at + 1
        self.notables: dict[int, tuple[int, ...]] = {}
        for _ in range(sockets):
            socket, count = struct.unpack("<HB", raw[at:at + 3])
            self.notables[socket] = struct.unpack(f"<{count}H", raw[at + 3:at + 3 + 2 * count])
            at += 3 + 2 * count
        self._rows: dict[tuple[int, int], bytes] = {}
        seeds = self.high - self.low + 1
        for socket, nodes in self.notables.items():
            for node in nodes:
                self._rows[socket, node] = raw[at:at + seeds]
                at += seeds
        if at != len(raw):
            raise ValueError(f"{path.name} is damaged.")

    def row(self, socket: int, notable: int) -> bytes | None:
        return self._rows.get((socket, notable))

    def becomes(self, socket: int, notable: int, seed: int) -> str | None:
        row = self.row(socket, notable)
        index = row[seed - self.low] if row and self.low <= seed <= self.high else 0
        return self.pool[index - 1] if index else None


@lru_cache(maxsize=2)
def table(kind: str) -> Table:
    return Table(DATA / JEWELS[kind]["file"])


def item_text(kind: str, seed: int, name: str) -> str:
    jewel = JEWELS[kind]
    return (f"Rarity: UNIQUE\n{jewel['name']}\nTimeless Jewel\nLimited to: 1 Historic\nRadius: Very Large\nImplicits: 0\n"
            f"{jewel['lines'].format(seed=seed, name=name)}\nHistoric")


def trade_links(league: str, kind: str, wanted: list[tuple[int, list[str]]], most: int = 4) -> list[dict[str, Any]]:
    """Trade searches for any of these (seed, names) jewels, best first; a seed's names stay in one search."""
    groups: list[tuple[list[dict[str, Any]], list[int]]] = []
    for seed, names in wanted:
        filters = [{"id": f"{_STAT}{JEWELS[kind]['names'][n]}", "value": {"min": seed, "max": seed}} for n in names]
        if not groups or len(groups[-1][0]) + len(filters) > FILTERS_PER_LINK:
            if len(groups) == most:
                break
            groups.append(([], []))
        groups[-1][0].extend(filters)
        groups[-1][1].append(seed)
    out = []
    for filters, seeds in groups:
        query = {"query": {"status": {"option": "available"}, "stats": [{"type": "count", "value": {"min": 1}, "filters": filters}]},
                 "sort": {"price": "asc"}}
        out.append({"seeds": seeds, "url": TRADE_SEARCH_URL.format(league=quote(league, safe="")) + "?q="
                    + quote(json.dumps(query, separators=(",", ":")))})
    return out


def _worth(answer: dict[str, Any], stat: str) -> tuple[float, float] | None:
    stats = answer.get("stats") or {}
    dps, ehp = stats.get(stat), stats.get("TotalEHP")
    good = all(isinstance(x, (int, float)) and math.isfinite(x) and x >= 0 for x in (dps, ehp))
    return (float(dps), float(ehp)) if good else None


def _log(new: float, old: float) -> float:
    return math.log(new / old) if new > 0 and old > 0 else 0.0


def _percent(new: float, old: float) -> float:
    return round((new / old - 1) * 100, 1) if old > 0 else 0.0


def _outcomes(tab: Table, socket: int, nodes: list[int]) -> dict[tuple[str, ...], list[int]]:
    """Every seed, grouped by what the build's notables become."""
    rows = [tab.row(socket, n) or b"" for n in nodes]
    groups: dict[tuple[int, ...], list[int]] = {}
    for seed, result in enumerate(zip(*rows), start=tab.low):
        if 0 not in result:
            groups.setdefault(result, []).append(seed)
    return {tuple(tab.pool[i - 1] for i in result): seeds for result, seeds in groups.items()}


def find(xml: str, league: str, budget_s: float = BUDGET_S) -> dict[str, Any]:
    """The best timeless jewels for the sockets this build already has. Each is calculated by Path of Building."""
    engine, end = PobEngine(), time.monotonic() + budget_s
    left = lambda: max(1.0, end - time.monotonic())  # noqa: E731
    try:
        state = engine.timeless_state(xml)
        if not state:
            return {"ok": False, "why": engine.last_error or "Path of Building could not open this build."}
        if state.get("tree") != TREE:
            old = tuple(map(int, str(state.get("tree") or "0").split("_"))) < tuple(map(int, TREE.split("_")))
            return {"ok": False, "why": "This build is saved on an older passive tree, and a timeless jewel's seed gives other notables there. Paste a fresh code of your character."
                    if old else "The game's passive tree has changed since the timeless jewel tables were made, so I cannot tell what a seed gives. It needs new tables."}
        pool = state["pool"]
        sockets = [s for s in state["sockets"] if s["notables"] and any(s["socket"] in table(k).notables for k in JEWELS)]
        if not sockets:
            return {"ok": False, "why": "A timeless jewel changes the notables near its socket. Your build has no jewel socket with one of your notables near it."}

        # The build as it is now. Path of Building leaves the notables under a worn timeless jewel unchanged: put them right first
        worn = next((dict(s["worn"], socket=s["socket"], slot=s["slot"], item=s["item"]) for s in state["sockets"] if s.get("worn")), None)
        if worn:
            worn["unread"] = [x for x in worn.get("unread") or [] if not x.startswith("Desecration makes")]
        now: dict[str, Any] = {"notables": {}}
        if worn and worn.get("type") in JEWELS:
            spot = next(s for s in state["sockets"] if s["socket"] == worn["socket"])
            changed = {str(n["id"]): table(worn["type"]).becomes(worn["socket"], n["id"], int(worn["seed"])) for n in spot["notables"]}
            now["notables"] = {k: v for k, v in changed.items() if v}
        first = (engine.try_timeless(xml, [now], left()) or [{}])[0]
        stat = first.get("dps_stat") or "CombinedDPS"
        base = _worth(first, stat)
        if not base:
            return {"ok": False, "why": first.get("error") or engine.last_error or "Path of Building could not calculate this build."}

        found: list[dict[str, Any]] = []
        late = failed = False
        for spot in sorted(sockets, key=lambda s: -len(s["notables"])):
            socket = spot["socket"]
            for kind, jewel in JEWELS.items():
                tab = table(kind)
                known = set(tab.notables.get(socket, ()))
                nodes = [n for n in spot["notables"] if n["id"] in known]
                if not nodes:
                    continue
                if time.monotonic() > end:
                    late = True
                    break
                names = list(jewel["names"])
                ids = [n["id"] for n in nodes]

                # What each possible notable is worth: all of them the same plain one, then one swapped at a time
                def variant(result: tuple[str, ...], seed: int = tab.low, name: str = names[0]) -> dict[str, Any]:
                    return {"socket": socket, "item": item_text(kind, seed, name), "notables": dict(zip(map(str, ids), result))}  # noqa: B023

                plain = (tab.pool[0],) * len(ids)
                # A notable of the weapon set not in use changes nothing, so it can neither be the test spot nor count
                live = [i for i, n in enumerate(nodes) if (n.get("weapon_set") or 0) in (0, state.get("weapon_set") or 1)]
                if not live:
                    continue
                probe = live[0]
                tried = [variant((*plain[:probe], p, *plain[probe + 1:])) for p in tab.pool]
                answers = engine.try_timeless(xml, tried, left())
                worths = [_worth(a, stat) for a in answers or []]
                if not worths or not worths[0]:
                    if time.monotonic() > end or any(a.get("late") for a in answers or []):
                        late = True
                    else:
                        failed = True
                    continue
                gain = {p: (_log(w[0], worths[0][0]), _log(w[1], worths[0][1])) for p, w in zip(tab.pool, worths) if w}
                groups = _outcomes(tab, socket, ids)
                guess = {r: (sum(gain.get(r[i], (0, 0))[0] for i in live), sum(gain.get(r[i], (0, 0))[1] for i in live)) for r in groups}  # noqa: B023
                short: dict[tuple[str, ...], None] = {}
                for goal in (lambda g: g[0], lambda g: g[1], lambda g: g[0] + g[1]):
                    short.update(dict.fromkeys(sorted(groups, key=lambda r: goal(guess[r]), reverse=True)[:SHORTLIST]))  # noqa: B023

                # A name only picks the keystone, so it matters only when the build took a keystone in range
                named = names if spot["keystones"] else [None]
                full = [(r, n) for r in short for n in named]
                answers = engine.try_timeless(xml, [variant(r, groups[r][0], n or names[0]) for r, n in full], left())
                if not answers:
                    late, failed = late or time.monotonic() > end, failed or time.monotonic() <= end
                for (result, name), answer in zip(full, answers or []):
                    worth = _worth(answer, stat)
                    late = late or bool(answer.get("late"))
                    failed = failed or not (worth or answer.get("late"))
                    if worth:
                        found.append({
                            "kind": kind, "jewel": jewel["name"], "socket": socket, "slot": spot["slot"], "seeds": groups[result],
                            "name": name, "out": spot.get("item") or None,
                            "dps_pct": _percent(worth[0], base[0]), "ehp_pct": _percent(worth[1], base[1]),
                            "_sort": (_log(worth[0], base[0]), _log(worth[1], base[1])),
                            "changes": [{"id": n["id"], "from": n["name"], "from_lines": n["lines"], "to": pool[p]["name"],
                                         "to_lines": pool[p]["lines"]} for n, p in zip(nodes, result)],
                        })
    finally:
        engine.shutdown()
    if not found:
        return {"ok": False, "why": "Path of Building ran out of time before it could test a jewel. Try again." if late else "No timeless jewel could be tested on this build."}

    goals = {}
    for goal, key in (("damage", lambda f: f["_sort"][0]), ("survive", lambda f: f["_sort"][1]), ("both", lambda f: sum(f["_sort"]))):
        best = sorted(found, key=key, reverse=True)
        up = [f for f in best if key(f) > 0.0005]
        top = []
        for f in (up or best[:1])[:SHOWN]:
            card = {k: v for k, v in f.items() if not k.startswith("_")}
            card["links"] = trade_links(league, f["kind"], [(s, [f["name"]] if f["name"] else list(JEWELS[f["kind"]]["names"])) for s in f["seeds"]], 1)
            card["count"], card["seeds"] = len(f["seeds"]), f["seeds"][:40]
            top.append(card)
        goals[goal] = {"better": bool(up), "top": top, "more": _wide(up, league)}
    return {"ok": True, "goals": goals, "league": league, "worn": worn, "late": late, "failed": failed, "tested": len(found),
            "sockets": [{"slot": s["slot"], "socket": s["socket"], "notables": len(s["notables"])} for s in sockets]}


def _wide(up: list[dict[str, Any]], league: str) -> dict[str, Any] | None:
    """One exact seed is seldom for sale, so: searches for every better seed of the best jewel and socket."""
    if not up:
        return None
    lead = up[0]
    wanted = [(s, [f["name"]] if f["name"] else list(JEWELS[f["kind"]]["names"]))
              for f in up if (f["kind"], f["socket"]) == (lead["kind"], lead["socket"]) for s in f["seeds"]]
    return {"jewel": lead["jewel"], "slot": lead["slot"], "links": trade_links(league, lead["kind"], wanted, 5)}
