"""The in-game window's side of the app: read a copied item, test it on the player's build, look up its price.

One key press copies one item and runs one check. Nothing is sent to the trade site until the player has
turned live prices on, and the request limits in ``trade_price`` always hold.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import anvil, prices
from app.item_ratings import match_mods
from app.item_parser import looks_like_item_copy, parse_single_item
from app.item_value import _loosened, price_spec
from app.pob_engine import PobEngine
from app.tools import trade_price
from app.tools.trade import load_trade_data

router = APIRouter(prefix="/api/anvil/ingame", dependencies=[Depends(anvil._local_only)])
STATE_FILE = anvil.DATA / "anvil_ingame.json"
WINDOW = Path(__file__).resolve().parent.parent / "ingame_window.py"
KEYS = ("Ctrl+D", "Ctrl+Z", "F4", "F7")
_ENGINE = PobEngine()  # kept open, so that an item is tested at once
_LOCK = threading.Lock()
_window: subprocess.Popen | None = None
_seen: dict[str, Any] = {"at": 0.0, "key": "", "note": ""}


def settings() -> dict[str, Any]:
    try:
        saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    key = saved.get("key")
    return {"on": saved.get("on") is True, "key": key if key in KEYS else KEYS[0], "build": str(saved.get("build") or "")}


def save(**change: Any) -> dict[str, Any]:
    with _LOCK:
        new = {**settings(), **change}
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(new), encoding="utf-8")
        tmp.replace(STATE_FILE)
    return new


def use_build(build_id: str) -> None:
    """The build that copied items are tested on: the last one checked. Also gets the engine ready."""
    save(build=build_id)
    threading.Thread(target=warm_up, daemon=True).start()


def warm_up() -> None:
    build = settings()["build"]
    if build:
        try:
            _ENGINE.compare_item(anvil._xml(build), "Rarity: RARE\nWarm Up\nGold Ring\nImplicits: 0\n+1 to maximum Life")
        except Exception:  # noqa: BLE001 - only a head start: the first real item reports problems
            pass


# ---------------------------------------------------------------- one item
@lru_cache(maxsize=1)
def _trade_types(_hour: int) -> tuple[str, ...]:
    """Every item name the trade site can search by, longest first."""
    data = trade_price._memory_trade_data() or {}
    return tuple(sorted({e["type"] for g in data.get("items") or [] for e in g.get("entries") or [] if e.get("type") and not e.get("name")},
                        key=len, reverse=True))


def trade_type(*names: str) -> str:
    """'Teeming Breach Tablet of Hoards' -> 'Breach Tablet'."""
    types = _trade_types(int(time.time() // 3600))
    if not types:
        _trade_types.cache_clear()
    for name in names:
        for known in types:
            if known == name or re.search(rf"(?<!\w){re.escape(known)}(?!\w)", name or ""):
                return known
    return ""


def by_name(text: str, name: str, base: str, rarity: str, kind: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Items that are searched by what they are: gems, waystones, tablets and plain bases."""
    known = trade_type(base, name)
    if not known:
        return None, []
    rows = []

    def number(pattern: str) -> int:
        found = re.search(pattern, text, re.M)
        return int(found[1]) if found else 0

    if rarity == "gem":
        for key, label, value, on in (("min_gem_level", "Gem level", number(r"^Level: (\d+)"), True),
                                      ("min_quality", "Quality", number(r"^Quality: \+?(\d+)"), number(r"^Quality: \+?(\d+)") >= 10),
                                      ("min_gem_sockets", "Sockets", len(re.findall(r"\bG\b", (re.search(r"^Sockets: (.+)$", text, re.M) or ["", ""])[1])), True)):
            if value:
                rows.append({"key": key, "text": label, "min": float(value), "on": on, "tier": ""})
    elif rarity == "normal" and number(r"^Item Level: (\d+)") and not re.search("Waystone|Tablet", kind):
        rows.append({"key": "min_item_level", "text": "Item level", "min": float(number(r"^Item Level: (\d+)")), "on": number(r"^Item Level: (\d+)") >= 75, "tier": ""})
    return {"base_type": known, **({"rarity": "normal"} if rarity == "normal" else {})}, rows


def read(text: str) -> dict[str, Any]:
    parsed = parse_single_item(text)
    kind, rarity = str(parsed.get("item_class") or ""), str(parsed.get("rarity") or "").lower()
    out: dict[str, Any] = {"name": parsed.get("name") or parsed.get("base_type") or "Item", "base": parsed.get("base_type") or "",
                           "rarity": rarity, "kind": kind, "rows": [], "spec": None, "verdict": None, "worth": None}
    found = prices.find(str(out["name"]))
    if found:
        out["worth"] = found
    hidden = bool(re.search(r"^Unidentified$", text, re.M)) and rarity != "unique"
    if rarity in ("currency", "gem", "normal") or hidden or re.search("Stackable|Waystone|Tablet", kind):
        if not found:
            out["spec"], out["rows"] = by_name(text, str(out["name"]), str(out["base"]), rarity, kind)
        if hidden:
            out["tip"] = "Identify it first. This is only what the plain base goes for."
        if rarity == "gem" or not out["spec"] or hidden or re.search("Waystone|Tablet", kind):
            return out
    item = _ENGINE.item_mods(text) if rarity != "normal" else None
    if item:
        spec = price_spec(item, parsed) or {}
        picked = set(spec.get("stats") or [])
        unique = rarity == "unique"
        out["spec"] = {k: v for k, v in spec.items() if k != "stats"} or (
            {"category": kind, "rarity": "nonunique"} if kind and not unique else None)
        for key, label in (("min_pdps", "Physical DPS"), ("min_edps", "Elemental DPS"), ("min_dps", "Total DPS")):
            if out["spec"] and key in out["spec"]:
                out["rows"].append({"key": key, "text": label, "min": out["spec"].pop(key), "on": True, "tier": ""})
        for mod in match_mods(list(item.get("explicits") or []), list(item.get("mods") or []), 100):
            for line in mod["lines"]:
                loose, number = _loosened(line), re.search(r"\d+(?:\.\d+)?", _loosened(line))
                out["rows"].append({"text": line, "min": float(number[0]) if number else None, "on": loose in picked and not unique,
                                    "tier": f"T{mod['tier']}" if mod.get("tier") else "", "side": mod.get("type") or ""})
        if out["rows"] and not unique and not any(r["on"] for r in out["rows"]):
            for row in out["rows"][:3]:
                row["on"] = True
        if not unique:
            out["adds"] = totals(text, out["rows"])
    build = settings()["build"]
    if build:
        try:
            xml = anvil._xml(build)
        except HTTPException:
            return out
        result = _ENGINE.compare_item(xml, text)
        if result and result.get("ok"):
            base, dps = result.get("base") or {}, str(result.get("dps_stat") or "CombinedDPS")
            rows = [{"slot": s.get("slot"), "replaces": s.get("equipped") or "nothing", **anvil._row(base, s["stats"], dps)}
                    for s in result.get("slots") or [] if s.get("stats") and not s.get("points")]
            if rows:
                best = max(rows, key=lambda r: r["score"])
                out["verdict"] = {**best, "word": "Better" if best["score"] >= 1 else "Worse" if best["score"] <= -1 else "About the same"}
            else:
                out["verdict"] = {"word": "Your build can't wear it"}
    return out


_RES = re.compile(r"^\+(\d+)% to (Fire|Cold|Lightning|all Elemental) Resistances?$")


def totals(text: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The totals a player can add to the search, with what this item has. Two or more resistances are searched as one total."""
    lines = [re.sub(r"\(\d+-\d+\)", "", re.sub(r" \((?:implicit|rune|enchant|crafted|desecrated|fractured)\)$", "", x.strip())) for x in text.splitlines()]
    found = [m for x in lines if (m := _RES.match(x))]
    res = sum(int(m[1]) * (3 if m[2].startswith("all") else 1) for m in found)
    life = sum(int(m[1]) for x in lines if (m := re.match(r"^\+(\d+) to maximum Life$", x)))
    level = re.search(r"^Item Level: (\d+)", text, re.M)

    def row(label: str, search: str, have: int, usual: int, **more: Any) -> dict[str, Any]:
        return {"text": label, "search": search, "min": float(int(have * 0.9) if have else usual), "on": False, "tier": "", **more}

    adds = [row("Total elemental resistance", "+#% total Elemental Resistance", res, 60, instead="Resistance"),
            row("Total life", "+# total maximum Life", life, 80, instead="maximum Life"),
            row("Total chaos resistance", "+#% total to Chaos Resistance", 0, 10, instead="Chaos Resistance"),
            row("Total attributes", "+# total to Attributes", 0, 30),
            row("Empty stat slots", "# Empty Modifiers", 0, 1)]
    if level:
        adds.append({"text": "Item level", "key": "min_item_level", "min": float(level[1]), "on": False, "tier": ""})
    single = [r for r in rows if r["on"] and _RES.match(r["text"])]
    if len(single) >= 2:
        for r in single:
            r["on"] = False
        rows.insert(0, {**adds.pop(0), "on": True})
    return adds


def usual_price(found: dict[str, Any]) -> dict[str, Any] | None:
    """What most of the cheapest listings ask, with every currency counted in one. The cheapest tenth is left out: bait sits there."""
    values = sorted(v for amount, currency in found.get("amounts") or [] if (v := in_one(amount, currency)))
    if not values:
        return None
    lowest = values[0]
    values = values[len(values) // 10:] if len(values) >= 10 else values
    low, middle, high = (values[min(len(values) - 1, round((len(values) - 1) * share))] for share in (0.25, 0.5, 0.75))
    ends = [prices.words(low), prices.words(high)]
    return {"words": prices.words(middle), "from": ends[0], "to": ends[1], "count": len(values),
            "bait": len(values) >= 5 and lowest < middle * 0.4, "floor": (found.get("total") or 0) >= 10_000, "few": len(values) < 5}


def in_big_money(price: str) -> str:
    """"2000 exalted" -> "5.3 divine (2,000 exalted)". Anything worth less than a divine stays as it was listed."""
    found = re.fullmatch(r"\s*([\d.,]+)\s*x?\s*(exalted|chaos)\b.*", price or "", re.I)
    if not found:
        return price
    amount, unit = float(found[1].replace(",", "")), found[2].lower()
    div = in_one(amount, unit)
    return f"{prices.words(div)} ({amount:,.0f} {unit})" if div and div >= 1 else price


def in_one(amount: float, currency: str) -> float | None:
    rates = prices._load().get("rates") or {}
    if currency == "divine":
        return amount
    return amount / rates[currency] if rates.get(currency) else None


class ItemText(BaseModel):
    text: str = Field(..., min_length=10, max_length=20_000)


class Row(BaseModel):
    text: str = Field(..., max_length=400)
    key: str = Field("", pattern="^(|min_pdps|min_edps|min_dps|min_gem_level|min_quality|min_gem_sockets|min_item_level)$")
    min: float | None = None


class PriceRequest(BaseModel):
    spec: dict[str, Any]
    rows: list[Row] = Field(default_factory=list, max_length=20)


class Change(BaseModel):
    on: bool | None = None
    key: str | None = None
    prices: bool | None = None


class OpenRequest(BaseModel):
    url: str = Field(..., max_length=20_000)


class Hello(BaseModel):
    key: str = Field("", max_length=20)
    note: str = Field("", max_length=200)


@router.post("/read")
async def read_item(req: ItemText) -> dict[str, Any]:
    text = req.text.strip()
    if not looks_like_item_copy(text):
        raise HTTPException(status_code=400, detail="That is not an item. Point at an item first.")
    try:
        await load_trade_data()  # item names, kept on this PC: only fetched when they are old
    except Exception:  # noqa: BLE001 - without them only the search by name is missing
        pass
    return {**await asyncio.to_thread(read, text), "prices_on": trade_price.price_check_enabled()}


@router.post("/price")
async def price(req: PriceRequest) -> dict[str, Any]:
    allowed = {"category", "rarity", "item_name", "base_type"}
    # Instant buyout first: a price you can really buy at. Exiled Exchange 2 starts there too
    spec: dict[str, Any] = {**{k: v for k, v in req.spec.items() if k in allowed}, "status": "securable"}
    stats = []
    for row in req.rows:
        if row.key:
            spec[row.key] = row.min
        else:
            stats.append({"text": row.text, **({"min": row.min} if row.min is not None else {})})
    if stats:
        spec["stats"] = stats
    found = await trade_price.price_check(spec)
    instant = True
    if not found.get("error") and not found.get("total"):
        wider = await trade_price.price_check({**spec, "status": "available"})
        if not wider.get("error"):
            found, instant = wider, False
    await prices.refresh()
    keep = ("error", "message", "total", "cheapest", "cheapest_price", "price", "url", "league", "retry_after_seconds", "cached", "unresolved")
    out = {k: found[k] for k in keep if k in found}
    middle = out.get("price") or {}
    if middle.get("currency") in ("chaos", "exalted"):
        divines = prices.in_divines(float(middle["median"]), middle["currency"])
        if 1 <= divines < float(middle["median"]):
            out["divines"] = round(divines, 1) if divines < 10 else round(divines)
    out["usual"] = usual_price(found)
    out["instant"] = instant
    if out.get("cheapest"):
        out["cheapest"] = [{**row, "price": in_big_money(str(row.get("price") or ""))} for row in out["cheapest"]]
    if out.get("error") == "price_check_disabled":
        out["message"] = "Live prices are off. Turn them on in Anvil AI, under In game."
    return out


@router.post("/open")
async def open_trade(req: OpenRequest) -> dict[str, Any]:
    url = urlparse(req.url)
    if url.scheme != "https" or url.hostname not in ("www.pathofexile.com", "pathofexile.com"):
        raise HTTPException(status_code=400, detail="That link did not look right, so it was not opened.")
    await asyncio.to_thread(webbrowser.open, req.url)
    return {"opened": True}


# ---------------------------------------------------------------- the window itself
def _running() -> bool:
    return _window is not None and _window.poll() is None


def start_window() -> None:
    global _window
    if _running() or sys.platform != "win32":
        return
    folder = WINDOW.parent
    exe = folder / ".venv" / "Scripts" / "pythonw.exe"
    port = os.environ.get("ANVIL_PORT") or ""
    if port.isdigit():
        _window = subprocess.Popen([str(exe if exe.is_file() else sys.executable), str(WINDOW), "--port", port], cwd=str(folder),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop_window() -> None:
    global _window
    if _window is not None and _window.poll() is None:
        _window.terminate()
    _window = None


@router.get("/state")
async def state() -> dict[str, Any]:
    now = settings()
    return {**now, "keys": KEYS, "running": _running(), "prices": trade_price.price_check_enabled(), "has_build": bool(now["build"]),
            "uses": _seen["key"] if _running() and time.time() - _seen["at"] < 15 else "", "note": _seen["note"] if _running() else ""}


@router.post("/state")
async def change(req: Change) -> dict[str, Any]:
    if req.key is not None and req.key not in KEYS:
        raise HTTPException(status_code=400, detail="Pick one of the listed keys.")
    if req.prices is not None:
        path = trade_price.SETTINGS_FILE
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        path.write_text(json.dumps({**saved, trade_price.SETTING_KEY: req.prices}), encoding="utf-8")
    save(**{k: v for k, v in (("on", req.on), ("key", req.key)) if v is not None})
    if req.on is False or req.key is not None:
        await asyncio.to_thread(stop_window)
    if settings()["on"]:
        await asyncio.to_thread(start_window)
    return await state()


@router.post("/hello")
async def hello(req: Hello) -> dict[str, Any]:
    """The window reports, every few seconds, which key it could get."""
    _seen.update(at=time.time(), key=req.key, note=req.note)
    return {"on": settings()["on"]}


def begin() -> None:
    threading.Thread(target=warm_up, daemon=True).start()
    if settings()["on"]:
        start_window()


def end() -> None:
    stop_window()
    _ENGINE.shutdown()
