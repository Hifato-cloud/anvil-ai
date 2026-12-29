"""Prices from poe.ninja's public economy pages, in divines. Kept for an hour, and only fetched while the app is used.

Only the economy pages: poe.ninja does not allow other tools to read its characters or builds.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx

from app import store
from app.tools.trade import cached_league

FILE = Path(__file__).resolve().parent.parent / "data" / "anvil_prices.json"
SITE = "https://poe.ninja/poe2/api/economy"
EXCHANGE = ("Currency", "Delirium", "Runes", "SoulCores", "Essences", "Ritual")
UNIQUES = ("UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueJewels", "UniqueFlasks")
KEEP = 3600
RETRY = 300
_lock = asyncio.Lock()
_now: dict[str, Any] = {}
_failed = 0.0


def _load() -> dict[str, Any]:
    global _now
    if not _now:
        try:
            _now = json.loads(FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _now = {}
    return _now if _now.get("league") == cached_league() else {}


def read_page(kind: str, page: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """``{name: {div, trend, few}}`` of one page. An item listed several times counts at its cheapest clean version."""
    names = {i.get("id"): i.get("name") for i in [*((page.get("core") or {}).get("items") or []), *(page.get("items") or [])]}
    out: dict[str, dict[str, Any]] = {}
    for line in page.get("lines") or []:
        name, value = line.get("name") or names.get(line.get("id")), line.get("primaryValue")
        if not name or not isinstance(value, (int, float)) or value <= 0 or line.get("corrupted"):
            continue
        count = line.get("listingCount")
        trend = (line.get("sparkline") or line.get("sparkLine") or {}).get("totalChange")
        row = {"div": value, "trend": trend, "few": isinstance(count, int) and count < 5}
        old = out.get(name)
        if not old or (row["few"], row["div"]) < (old["few"], old["div"]):
            out[name] = row
    return out


async def refresh(older_than: float | None = None) -> dict[str, Any]:
    """The saved prices, fetched again when they are over an hour old. Never raises: old prices beat none."""
    global _now, _failed
    async with _lock:
        have = _load()
        if have and time.time() - have.get("at", 0) < (KEEP if older_than is None else older_than) or time.time() - _failed < RETRY:
            return have
        league = cached_league()
        try:
            async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "anvil-ai"}) as client:
                async def get(path: str, kind: str) -> dict[str, Any]:
                    answer = await client.get(f"{SITE}/{path}/overview", params={"league": league, "type": kind})
                    answer.raise_for_status()
                    return answer.json()
                pages = await asyncio.gather(*(get("exchange/current", k) for k in EXCHANGE), *(get("stash/current/item", k) for k in UNIQUES),
                                             return_exceptions=True)
        except httpx.HTTPError:
            pages = []
        good = {k: p for k, p in zip((*EXCHANGE, *UNIQUES), pages) if isinstance(p, dict)}
        rates = ((good.get("Currency") or {}).get("core") or {}).get("rates") or {}
        if not rates.get("exalted") or not rates.get("chaos"):
            _failed = time.time()
            return have
        items: dict[str, dict[str, Any]] = dict(have.get("items") or {})
        for kind, page in good.items():
            items.update(read_page(kind, page))
        _now = {"at": time.time(), "league": league, "rates": {"exalted": rates["exalted"], "chaos": rates["chaos"]}, "items": items}
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_now, ensure_ascii=False), encoding="utf-8")
        tmp.replace(FILE)
        await asyncio.to_thread(store.save_prices, league, items)
        return _now


def rates() -> dict[str, float]:
    """How much exalted and chaos one divine is worth."""
    return _load().get("rates") or {}


def words(div: float) -> str:
    """0.004 -> '1.5 exalted', 12.34 -> '12 divine'."""
    rates = _load().get("rates") or {}
    if div < 1 and rates.get("exalted"):
        amount, unit = div * rates["exalted"], "exalted"
    else:
        amount, unit = div, "divine"
    return f"{amount:,.0f} {unit}" if amount >= 10 else f"{max(amount, 0.1):.1f} {unit}".replace(".0 ", " ")


def find(name: str) -> dict[str, Any] | None:
    row = (_load().get("items") or {}).get(name)
    if not row:
        return None
    before = store.price_before(cached_league(), name)
    moved = before and before[1] and abs(row["div"] / before[1] - 1) >= 0.05
    return {**row, "words": words(row["div"]), **({"was": f"{words(before[1])} {before[0]} day{'s' if before[0] > 1 else ''} ago"} if moved else {})}


def in_divines(amount: float, currency: str) -> float:
    rates = _load().get("rates") or {}
    return amount / rates[currency] if rates.get(currency) else amount


_WORD = re.compile(r"^(?:Diluted |Concentrated |Potent )?Liquid (\w+)$")


def emotion(word: str) -> dict[str, Any] | None:
    """The liquid emotion a recipe word stands for: 'Ire' is Diluted Liquid Ire."""
    for name in _load().get("items") or {}:
        found = _WORD.match(name)
        if found and found[1] == word:
            return {"name": name, **find(name)}
    return None


def top() -> dict[str, Any]:
    have = _load()
    if not have:
        return {"ready": False, "league": cached_league()}
    rates = have["rates"]
    return {"ready": True, "league": have["league"], "minutes": round((time.time() - have["at"]) / 60),
            "divine_in_exalted": round(rates["exalted"], 1), "divine_in_chaos": round(rates["chaos"], 1),
            "divine_trend": -((have["items"].get("Exalted Orb") or {}).get("trend") or 0)}
