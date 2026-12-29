"""Web search for the Ask page, through Tavily. Off until the player turns it on.

It works without a key (Tavily's free keyless access). A player's own free key only raises the limit.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

SEARCH = "https://api.tavily.com/search"
STATE_FILE = Path(__file__).resolve().parent.parent / "data" / "anvil_web.json"
SITES = ("maxroll.gg", "mobalytics.gg", "reddit.com", "youtube.com", "poe2wiki.net", "poe2db.tw")
KEEP = 1800
_lock = threading.Lock()
_seen: dict[str, tuple[float, list[dict[str, str]]]] = {}


class SearchFailed(Exception):
    """Says in plain words why there are no web results."""


def _load() -> dict[str, Any]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def state() -> dict[str, Any]:
    """What the page may know. The key itself never leaves this file."""
    data = _load()
    return {"on": data.get("on") is True, "has_key": bool(data.get("key"))}


def change(on: bool | None, key: str | None) -> dict[str, Any]:
    with _lock:
        data = _load()
        if on is not None:
            data["on"] = on
        if key is not None:
            data["key"] = key
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        new = STATE_FILE.with_suffix(".tmp")
        new.write_text(json.dumps(data), encoding="utf-8")
        os.replace(new, STATE_FILE)
    return state()


def _allowed(url: str) -> bool:
    try:
        parts = urlparse(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    # These two only forward to other websites
    if host == "out.reddit.com" or host.endswith("youtube.com") and parts.path.startswith("/redirect"):
        return False
    return parts.scheme == "https" and any(host == s or host.endswith("." + s) for s in SITES)


_ADDRESS = re.compile(r"(?:https?://|www\.)\S+|\b(?:[a-z0-9-]+\.)+(?:com|net|org|io|gg|tw|ru|xyz|app|dev|co|cc|me|info|link|site|top|exe|zip)\b(?:/\S*)?", re.I)


def no_strange_links(answer: str) -> str:
    """The AI may repeat an address a web page planted. Only the approved sites stay in its answer."""
    def keep(m: re.Match[str]) -> str:
        found = m.group(0)
        return found if _allowed(found if "://" in found else "https://" + found) else "[address removed]"
    return _ADDRESS.sub(keep, answer)


async def ask(query: str, key: str) -> list[dict[str, str]]:
    headers = {"Authorization": f"Bearer {key}"} if key else {"X-Tavily-Access-Mode": "keyless"}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            answer = await client.post(SEARCH, headers=headers, json={
                "query": query, "search_depth": "basic", "max_results": 6, "include_domains": list(SITES)})
    except httpx.HTTPError as exc:
        raise SearchFailed("The web search could not be reached.") from exc
    if answer.status_code == 401:
        raise SearchFailed("The search key was not accepted. Check it under Web search." if key else "The free search is not available right now.")
    if answer.status_code in (429, 432, 433):
        try:
            wait = int(answer.headers.get("retry-after") or 0)
        except ValueError:
            wait = 0
        if 0 < wait <= 600:
            raise SearchFailed(f"The web search needs a short break. Ask again in {wait} seconds." + ("" if key else " Your own free key gives you more searches."))
        raise SearchFailed("Your search key is out of free searches for now." if key
                           else "The free searches are used up for now. Wait a while, or add your own free key under Web search.")
    if answer.status_code != 200:
        raise SearchFailed("The web search did not work this time.")
    try:
        rows = answer.json().get("results") or []
        return [{"title": str(r.get("title") or "")[:140], "url": str(r["url"]), "text": " ".join(str(r.get("content") or "").split())[:900]}
                for r in rows if _allowed(str(r.get("url") or ""))][:6]
    except (ValueError, AttributeError, TypeError, KeyError) as exc:
        raise SearchFailed("The web search did not work this time.") from exc


async def search(question: str, about: str) -> list[dict[str, str]]:
    query = f"Path of Exile 2 {about} {question}".strip()[:380]
    old = _seen.get(query)
    if old and time.time() - old[0] < KEEP:
        return old[1]
    rows = await ask(query, str(_load().get("key") or ""))
    if len(_seen) > 50:
        _seen.clear()
    _seen[query] = (time.time(), rows)
    return rows
