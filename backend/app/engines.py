"""Which AI answers: the free one on this PC, Claude, or any other AI the player has a key for.

The local AI is the start choice. Nothing here runs until the player picks something else, and a failed
answer never moves on to another AI by itself. Keys are locked with Windows' own data protection.
"""
from __future__ import annotations

import asyncio
import base64
import ctypes
import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

STATE_FILE = Path(__file__).resolve().parent.parent / "data" / "anvil_ai.json"
CLAUDE = "https://api.anthropic.com"
# US dollars for a million tokens in and out, from Anthropic's price list on Dec 31, 2026
CLAUDE_MODELS = {"claude-opus-5-6": (4.0, 20.0), "claude-sonnet-5-6": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}
CLAUDE_NAMES = {"claude-opus-5-6": "Claude Opus 5.6", "claude-sonnet-5-6": "Claude Sonnet 5.6", "claude-haiku-5-5": "Claude Haiku 5.5"}
HERE = ("127.0.0.1", "localhost", "::1")
ROOM = 8000  # the thinking of newer models counts too, so a short answer still needs room
CALLS = 6  # the most tests one question may start
ROUNDS = 4
LIMIT = 100  # questions a day, until the player changes it
_lock = threading.Lock()
RunTool = Callable[[str, dict[str, Any]], Awaitable[str]]


class EngineFailed(Exception):
    """Says in plain words why the picked AI did not answer."""


# ---------------------------------------------------------------- the key, locked to this Windows user
class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char))]


def _protect(data: bytes, place: str, lock: bool) -> bytes:
    if sys.platform != "win32":
        raise EngineFailed("Saving a key needs Windows.")

    def blob(raw: bytes) -> _Blob:
        return _Blob(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)))
    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    # The address is mixed in, so a key can only be opened for the place it was saved for
    source, salt, out = blob(data), blob(b"anvil-ai|" + place.encode()), _Blob()
    work = crypt.CryptProtectData if lock else crypt.CryptUnprotectData
    if not work(ctypes.byref(source), None, ctypes.byref(salt), None, None, 1, ctypes.byref(out)):
        raise EngineFailed("Your saved key can't be opened on this PC. Paste it again.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


def _lock_key(key: str, place: str) -> str:
    return base64.b64encode(_protect(key.encode(), place, True)).decode()


def _open_key(saved: str, place: str) -> str:
    try:
        return _protect(base64.b64decode(saved), place, False).decode()
    except ValueError as exc:
        raise EngineFailed("Your saved key can't be opened on this PC. Paste it again.") from exc


# ---------------------------------------------------------------- what is saved
def _load() -> dict[str, Any]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    new = STATE_FILE.with_suffix(".tmp")
    new.write_text(json.dumps(data), encoding="utf-8")
    os.replace(new, STATE_FILE)


def picked() -> str:
    name = _load().get("engine")
    return name if name in ("claude", "other") else "local"


def _claude_model(data: dict[str, Any]) -> str:
    name = data.get("claude_model")
    return name if name in CLAUDE_MODELS else "claude-opus-5-6"


def _today(data: dict[str, Any]) -> dict[str, Any]:
    used = data.get("used")
    day = time.strftime("%Y-%m-%d")
    return used if isinstance(used, dict) and used.get("day") == day else {"day": day, "asks": 0, "tokens": 0, "dollars": 0.0}


def _limit(data: dict[str, Any]) -> int:
    most = data.get("limit")
    return most if isinstance(most, int) and most > 0 else LIMIT


def name(local: str) -> str:
    """What to call the AI that answers now."""
    data, now = _load(), picked()
    return local if now == "local" else CLAUDE_NAMES[_claude_model(data)] if now == "claude" else str(data.get("other_model") or "your own AI")


def host() -> str:
    """Where questions go, or nothing when they stay on this PC."""
    now = picked()
    place = urlparse(CLAUDE).hostname if now == "claude" else urlparse(str(_load().get("other_address") or "")).hostname if now == "other" else ""
    return "" if place in HERE else place or ""


def has_claude() -> bool:
    try:
        return importlib.util.find_spec("anthropic") is not None
    except (ImportError, ValueError, AttributeError):
        return False


def state() -> dict[str, Any]:
    """What the page may know. The keys themselves never leave this file."""
    data = _load()
    used = _today(data)
    return {
        "engine": picked(), "host": host(), "claude_key": bool(data.get("claude_key")), "claude_ready": has_claude(), "claude_model": _claude_model(data),
        "claude_models": [{"id": m, "name": CLAUDE_NAMES[m], "in": p[0], "out": p[1]} for m, p in CLAUDE_MODELS.items()],
        "other_key": bool(data.get("other_key")), "other_address": data.get("other_address") or "", "other_model": data.get("other_model") or "",
        "limit": _limit(data), "used": {"asks": used["asks"], "tokens": used["tokens"], "dollars": round(used["dollars"], 4)},
    }


# ---------------------------------------------------------------- changing it
def clean_key(key: str) -> str:
    key = key.strip()
    if key and not re.fullmatch(r"[\x21-\x7e]{8,500}", key):
        raise EngineFailed("That does not look like a key. Copy the whole key and paste it again.")
    return key


def clean_address(address: str) -> str:
    """The part every OpenAI-style service shares, such as https://api.example.com/v1"""
    address = re.sub(r"/(chat/completions|models)/?$", "", address.strip()).rstrip("/")
    try:
        parts = urlparse(address)
        place, _ = parts.hostname, parts.port
    except ValueError:
        place = None
    if not place or parts.scheme not in ("http", "https") or parts.username or parts.password or parts.query or parts.fragment or re.search(r"\s", address):
        raise EngineFailed("That is not a web address I can use. It looks like https://api.example.com/v1")
    if parts.scheme == "http" and place not in HERE:
        raise EngineFailed("The address must start with https, or your key could be read on the way.")
    return address


def pick(engine: str) -> dict[str, Any]:
    data = _load()
    if engine == "claude" and not data.get("claude_key"):
        raise EngineFailed("Paste your Claude key first.")
    if engine == "other" and not (data.get("other_address") and data.get("other_model")):
        raise EngineFailed("Fill in the address and the model first.")
    return _change(engine=engine)


def _change(**new: Any) -> dict[str, Any]:
    with _lock:
        _save({**_load(), **new})
    return state()


def set_limit(most: int) -> dict[str, Any]:
    return _change(limit=most)


def drop(engine: str) -> dict[str, Any]:
    """Forget one key. If that AI was in use, the free one on this PC is back."""
    with _lock:
        data = {k: v for k, v in _load().items() if not k.startswith(f"{engine}_")}
        if data.get("engine") == engine:
            data["engine"] = "local"
        _save(data)
    return state()


async def use_claude(key: str, model: str) -> dict[str, Any]:
    """Checks the key with Anthropic, then saves it. The check itself is free."""
    if model not in CLAUDE_MODELS:
        raise EngineFailed("Pick one of the Claude models in the list.")
    data = _load()
    key = clean_key(key) or (_open_key(data["claude_key"], CLAUDE) if data.get("claude_key") else "")
    if not key:
        raise EngineFailed("Paste your Claude key first.")
    sdk = _sdk()
    try:
        async with sdk.AsyncAnthropic(api_key=key, base_url=CLAUDE, timeout=20.0, max_retries=1) as client:
            await client.models.retrieve(model)
    except sdk.APIError as exc:
        raise _claude_failed(sdk, exc) from None
    return _change(engine="claude", claude_key=_lock_key(key, CLAUDE), claude_model=model)


def _other_key(address: str, key: str) -> str:
    """The key just typed, or the saved one, but only for the address it was saved for."""
    data = _load()
    if key:
        return key
    if data.get("other_key") and data.get("other_address") == address:
        return _open_key(data["other_key"], address)
    if urlparse(address).hostname not in HERE:
        raise EngineFailed("Paste your key for this address first.")
    return ""


async def use_other(address: str, key: str, model: str) -> dict[str, Any]:
    """Asks the AI for one word, and saves it all only if that works."""
    address, model = clean_address(address), model.strip()
    if not re.fullmatch(r"[\w.:/@+ -]{1,150}", model):
        raise EngineFailed("Type the model's name, just as its maker writes it.")
    key = _other_key(address, clean_key(key))
    await _wait(_ask_other(address, key, model, [{"role": "user", "content": "Reply with the word ok."}], None, None, _Bill()), 60)
    return _change(engine="other", other_address=address, other_model=model, other_key=_lock_key(key, address) if key else "")


async def models(address: str, key: str) -> list[str]:
    address = clean_address(address)
    key = _other_key(address, clean_key(key))
    got = await _wait(_call("GET", f"{address}/models", key), 20)
    rows = got.get("data") if isinstance(got, dict) else None
    names = {str(r["id"]).removeprefix("models/") for r in rows or [] if isinstance(r, dict) and r.get("id")}
    if not names:
        raise EngineFailed("This service does not share a list. Type the model's name yourself.")
    return sorted(names)[:500]


def add_claude() -> None:
    """Gets Anthropic's own add-on into this app's folder. Only runs when the player presses the button."""
    wants = Path(__file__).resolve().parent.parent / "requirements-claude.txt"
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        done = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--quiet", "-r", str(wants)],
                              capture_output=True, timeout=300, stdin=subprocess.DEVNULL, **flags)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EngineFailed("The add-on could not be downloaded. Check your internet and try again.") from exc
    importlib.invalidate_caches()
    if done.returncode or not has_claude():
        raise EngineFailed("The add-on could not be downloaded. Check your internet and try again.")
    _sdk()


# ---------------------------------------------------------------- asking
class _Bill:
    def __init__(self) -> None:
        self.tokens, self.dollars = 0, 0.0

    def add(self, into: int, out: int, price: tuple[float, float] = (0, 0), wrote: int = 0, read: int = 0) -> None:
        self.tokens += into + out + wrote + read
        # Text kept for the next round costs a quarter more to write and a tenth to read again
        self.dollars += ((into + wrote * 1.25 + read * 0.1) * price[0] + out * price[1]) / 1_000_000


def _count(asks: int = 0, bill: _Bill | None = None) -> None:
    with _lock:
        data = _load()
        used = _today(data)
        if asks and used["asks"] >= _limit(data):
            raise EngineFailed(f"You reached your limit of {_limit(data)} AI questions for today. You can change it under Which AI answers.")
        used["asks"] += asks
        if bill:
            used["tokens"] += bill.tokens
            used["dollars"] += bill.dollars
        _save({**data, "used": used})


async def _wait(work: Awaitable[Any], seconds: float) -> Any:
    try:
        async with asyncio.timeout(seconds):
            return await work
    except TimeoutError as exc:
        raise EngineFailed("Your AI took too long to answer. Try again.") from exc


async def ask(messages: list[dict[str, Any]], wait: float, tools: list[dict[str, Any]] | None = None, run: RunTool | None = None) -> tuple[str, dict[str, Any]]:
    """One answer from the picked AI, and what it used. The whole thing, tests included, must fit in the wait."""
    data, engine, bill = _load(), picked(), _Bill()
    if engine == "claude":
        key = _open_key(str(data.get("claude_key") or ""), CLAUDE)
        work = lambda: _ask_claude(key, _claude_model(data), messages, tools, run, bill)
    else:
        address = clean_address(str(data.get("other_address") or ""))
        key = _open_key(data["other_key"], address) if data.get("other_key") else ""
        work = lambda: _ask_other(address, key, str(data.get("other_model") or ""), messages, tools, run, bill)
    _count(asks=1)
    try:
        text = await _wait(work(), wait)
    finally:  # what was used is counted even when no answer came
        _count(bill=bill)
    if not text:
        raise EngineFailed("Your AI sent back an empty answer. Try again, or pick another model.")
    return text, {"tokens": bill.tokens, "dollars": round(bill.dollars, 4)}


async def _tool(run: RunTool, called: str, given: Any, left: int) -> tuple[str, bool]:
    """What one test found, and if it went wrong. The AI only ever gets text back."""
    if left <= 0:
        return "No tests are left for this question. Answer with what you have.", True
    try:
        given = json.loads(given) if isinstance(given, str) else given
        if not isinstance(given, dict):
            raise ValueError
        return (await run(called, given))[:6000], False
    except ValueError:
        return "That test was asked for in the wrong way.", True
    except Exception:
        return "That test did not work.", True


# ---------------------------------------------------------------- Claude, through Anthropic's own package
def _sdk() -> Any:
    try:
        return importlib.import_module("anthropic")
    except ImportError as exc:
        raise EngineFailed("Claude needs a small add-on first. Press Get the Claude add-on.") from exc


def _claude_failed(sdk: Any, exc: Exception) -> EngineFailed:
    code = getattr(exc, "status_code", None)
    said = str(getattr(exc, "message", "")).lower()
    if isinstance(exc, sdk.APITimeoutError):
        return EngineFailed("Claude took too long to answer. Try again.")
    if isinstance(exc, sdk.APIConnectionError):
        return EngineFailed("I could not reach Claude. Check your internet.")
    if code == 402 or "credit balance" in said:
        return EngineFailed("Your Claude account has no credit left. Add some at platform.claude.com, or pick the free AI.")
    return _failed(code, "Claude")


def _image(data: str) -> str:
    """The real kind of picture, from its first bytes."""
    head = base64.b64decode(data[:32] + "=" * (-len(data[:32]) % 4))
    return ("image/png" if head.startswith(b"\x89PNG") else "image/gif" if head.startswith(b"GIF8")
            else "image/webp" if head[:4] == b"RIFF" and head[8:12] == b"WEBP" else "image/jpeg")


def _failed(code: int | None, who: str) -> EngineFailed:
    return EngineFailed({
        401: f"{who} did not accept your key. Paste it again under Which AI answers.",
        402: f"Your account with {who} has no credit left. Add some there, or pick the free AI.",
        403: f"Your key is not allowed to do this with {who}.",
        404: f"{who} does not know that model or address. Check them under Which AI answers.",
        413: f"That was too long for {who}.",
        429: f"{who} says you asked too much too fast, or your credit is used up. Wait a minute and try again.",
    }.get(code or 0, f"{who} is having trouble right now. Try again in a few minutes." if (code or 500) >= 500
          else f"{who} could not use that question. If it was a picture, this model may not read pictures."))


async def _ask_claude(key: str, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None, run: RunTool | None, bill: _Bill) -> str:
    sdk = _sdk()
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    talk: list[dict[str, Any]] = [{"role": m["role"], "content": [
        *({"type": "image", "source": {"type": "base64", "media_type": _image(p), "data": p}} for p in m.get("images") or []),
        {"type": "text", "text": m["content"]}]} for m in messages if m["role"] != "system" and m["content"].strip()]
    while talk and talk[0]["role"] != "user":
        talk.pop(0)
    more: dict[str, Any] = {"system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]} if system else {}
    if tools and run:
        more["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["input"]} for t in tools]
    left = CALLS
    try:
        async with sdk.AsyncAnthropic(api_key=key, base_url=CLAUDE, max_retries=1) as client:
            for turn in range(ROUNDS + 1):
                if "tools" in more and (turn == ROUNDS or left <= 0):
                    more["tool_choice"] = {"type": "none"}
                got = await client.messages.create(model=model, max_tokens=ROOM, output_config={"effort": "low"}, messages=talk, **more)
                use = got.usage
                bill.add(use.input_tokens, use.output_tokens, CLAUDE_MODELS[model], getattr(use, "cache_creation_input_tokens", 0) or 0, getattr(use, "cache_read_input_tokens", 0) or 0)
                if got.stop_reason != "tool_use" or not run:
                    break
                talk.append({"role": "assistant", "content": got.content})
                found = []
                for block in got.content:
                    if block.type == "tool_use":
                        text, bad = await _tool(run, block.name, block.input, left)
                        left -= 1
                        found.append({"type": "tool_result", "tool_use_id": block.id, "content": text, **({"is_error": True} if bad else {})})
                talk.append({"role": "user", "content": found})
    except sdk.APIError as exc:
        raise _claude_failed(sdk, exc) from None
    if got.stop_reason == "refusal":
        raise EngineFailed("Claude did not want to answer that. Ask it another way.")
    text = "\n".join(b.text for b in got.content if b.type == "text").strip()
    return text + ("\n\n(The answer was cut off here.)" if text and got.stop_reason == "max_tokens" else "")


# ---------------------------------------------------------------- any other AI, OpenAI-style
class _Refused(EngineFailed):
    def __init__(self, code: int, said: str, who: str) -> None:
        super().__init__(str(_failed(code, who)))
        self.code, self.said = code, said


async def _call(how: str, url: str, key: str, body: dict[str, Any] | None = None) -> Any:
    place = urlparse(url).hostname or ""
    who = "The AI on this PC" if place in HERE else place
    try:
        # Moved addresses are not followed, so the key only ever goes where the player sent it
        async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=15), follow_redirects=False, trust_env=place not in HERE) as client:
            got = await client.request(how, url, json=body, headers={"Authorization": f"Bearer {key}"} if key else {})
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise EngineFailed(f"I could not reach {who}. " + ("Is it running?" if place in HERE else "Check the address and your internet.")) from exc
    if 300 <= got.status_code < 400:
        raise EngineFailed(f"{who} sent me to another address. To keep your key safe I did not follow it. Check the address.")
    if got.status_code >= 400:
        raise _Refused(got.status_code, got.text[:2000].lower(), who)
    try:
        return got.json()
    except ValueError as exc:
        raise EngineFailed(f"{who} did not answer like an AI. Check the address: it often ends in /v1") from exc


async def _ask_other(address: str, key: str, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None, run: RunTool | None, bill: _Bill) -> str:
    talk: list[dict[str, Any]] = [{"role": m["role"], "content": [
        {"type": "text", "text": m["content"]}, *({"type": "image_url", "image_url": {"url": f"data:{_image(p)};base64,{p}"}} for p in m["images"])]
        if m.get("images") else m["content"]} for m in messages]
    body: dict[str, Any] = {"model": model, "messages": talk, "max_tokens": ROOM}
    if tools and run:
        body["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input"]}} for t in tools]
    left, turn, said = CALLS, 0, {}
    while True:
        if "tools" in body and (turn == ROUNDS or left <= 0):
            body["tool_choice"] = "none"
        try:
            got = await _call("POST", f"{address}/chat/completions", key, body)
        except _Refused as exc:
            # Services differ in small ways: try once without the part this one does not know
            if exc.code in (400, 422) and "max_tokens" in body and "max_completion_tokens" in exc.said:
                body["max_completion_tokens"] = body.pop("max_tokens")
            elif exc.code in (400, 422) and "max_tokens" in body and "max_tokens" in exc.said:
                body.pop("max_tokens")
            elif exc.code in (400, 404, 422, 500, 501) and "tools" in body and turn == 0:
                body.pop("tools")
            else:
                raise
            continue
        try:
            choice = got["choices"][0]
            said = choice["message"]
            use = got.get("usage") or {}
            bill.add(int(use.get("prompt_tokens") or 0), int(use.get("completion_tokens") or 0))
            calls = said.get("tool_calls") or []
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            raise EngineFailed("That address did not answer like an AI. Check it: it often ends in /v1") from exc
        if not calls or not run or "tools" not in body or turn >= ROUNDS:
            break
        turn += 1
        talk.append(said)
        for call in calls:
            what = call.get("function") or {}
            text, _ = await _tool(run, str(what.get("name")), what.get("arguments"), left)
            left -= 1
            talk.append({"role": "tool", "tool_call_id": call.get("id"), "content": text})
    text = said.get("content") or ""
    if isinstance(text, list):
        text = "\n".join(str(p.get("text") or "") for p in text if isinstance(p, dict))
    text = re.sub(r"<think>.*?(</think>|$)", "", str(text), flags=re.S).strip()
    return text + ("\n\n(The answer was cut off here.)" if text and choice.get("finish_reason") == "length" else "")
