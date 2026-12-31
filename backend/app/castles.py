"""The league's castle war, from the game maker's own public feed. Only read while the Castles page is open.

The feed has the state right now and no history: https://pathofexile2.com/news/13210
"""
from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx

from app.tools.trade import cached_league

FEED = "https://web.poecdn.com/api/endgame-castles/"
_BASE = "Conquerors of Wraeclast"
LEAGUES = (_BASE, f"HC {_BASE}", f"SSF {_BASE}", f"HC SSF {_BASE}")
FACTIONS = ("Ezomyte", "Maraketh", "Karui")
KEEP = 150  # the feed itself changes about this often
RETRY = 45
_locks: dict[str, asyncio.Lock] = {}
_kept: dict[str, tuple[float, dict[str, Any]]] = {}
_failed: dict[str, float] = {}


def my_league() -> str:
    """The league the app is set to, when it has a castle war."""
    now = cached_league()
    return now if now in LEAGUES else LEAGUES[0]


def _seconds(text: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _flags(raw: Any) -> list[str]:
    """{"UnderAttack": true} -> ["under attack"]. A flag I have never seen still shows, in its own words."""
    on = [k for k, v in raw.items() if v] if isinstance(raw, dict) else []
    return [re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", str(k)).lower() for k in on]


def read(page: dict[str, Any]) -> dict[str, Any]:
    """The feed as the page shows it. Raises ValueError when it no longer looks like a castle list."""
    rows = page.get("data") if isinstance(page, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("no castles in the feed")
    castles: dict[int, dict[str, Any]] = {}
    try:
        for r in rows:
            strength = r.get("relative_strength")
            castles[int(r["index"])] = {
                "id": int(r["index"]), "x": int(r["block_x"]), "y": int(r["block_y"]), "faction": str(r.get("faction") or ""),
                "owner": str(r.get("account") or ""), "commanders": int(r.get("commanders") or 0),
                "strength": round(float(strength) * 100, 1) if strength is not None else None,
                "taken": _seconds(r.get("captured")), "flags": _flags(r.get("flags")),
                "near": [int(i) for i in r.get("adjacent_castle_indices") or []]}
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError("the castle feed changed its shape") from exc
    for c in castles.values():
        c["ruin"] = "destroyed" in c["flags"]
        c["near"] = [i for i in c["near"] if i in castles]
    for c in castles.values():
        c["enemies"] = [] if c["ruin"] else [i for i in c["near"] if castles[i]["faction"] != c["faction"] and not castles[i]["ruin"]]
    factions = [*FACTIONS, *sorted({c["faction"] for c in castles.values()} - {*FACTIONS, ""})]
    return {"castles": [castles[i] for i in sorted(castles)], "standings": [_standing(f, castles) for f in factions],
            "updated": _seconds((page.get("meta") or {}).get("last_update"))}


def _standing(faction: str, castles: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """One faction's numbers. A ruin still counts as its castle, as in the feed, but it is no target and needs no defence."""
    mine = [c for c in castles.values() if c["faction"] == faction]
    alive = [c for c in mine if not c["ruin"]]
    known = [c["strength"] for c in alive if c["strength"] is not None]
    weakest = lambda c: (c["strength"] if c["strength"] is not None else 100, c["commanders"])  # noqa: E731
    reach = {i for c in alive for i in c["enemies"]}
    return {"faction": faction, "castles": len(mine), "ruins": len(mine) - len(alive), "players": len({c["owner"] for c in alive if c["owner"]}),
            "commanders": sum(c["commanders"] for c in alive), "strength": round(sum(known) / len(known), 1) if known else None,
            "front": sum(bool(c["enemies"]) for c in alive), "attacked": [c["id"] for c in alive if "under attack" in c["flags"]],
            "take": [c["id"] for c in sorted((castles[i] for i in reach), key=weakest)],
            "hold": [c["id"] for c in sorted((c for c in alive if c["enemies"]), key=lambda c: ("under attack" not in c["flags"], *weakest(c)))]}


async def war(league: str = "") -> dict[str, Any]:
    """One league's castles. When the feed is down it gives the last good copy, marked ``old``, or raises LookupError."""
    league = league or my_league()
    if league not in LEAGUES:
        raise KeyError(league)
    async with _locks.setdefault(league, asyncio.Lock()):
        at, have = _kept.get(league, (0.0, None))
        now = time.monotonic()
        if not have or now - at >= KEEP:
            if now - _failed.get(league, -RETRY) >= RETRY:
                try:
                    async with httpx.AsyncClient(timeout=15, headers={"User-Agent": "anvil-ai"}) as client:
                        answer = await client.get(FEED + quote(league))
                        answer.raise_for_status()
                        have = read(answer.json())
                    _kept[league] = (now, have)
                    _failed.pop(league, None)
                except (httpx.HTTPError, ValueError):
                    _failed[league] = now
            if not have:
                raise LookupError(league)
        return {**have, "league": league, "leagues": list(LEAGUES), "old": league in _failed}
