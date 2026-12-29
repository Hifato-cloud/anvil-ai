"""Pictures of items, runes and gems for the My gear page. They come from a public copy of the game's data, once, and stay on this PC."""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

SITE = "https://repoe-fork.github.io/poe2"
ART = Path(__file__).resolve().parents[1] / "data" / "item_art"
WEEK = 7 * 86400
_PATH = re.compile(r"Art/2DItems/[\w /.'-]+\.dds")
_index: dict[str, dict[str, str]] = {}
_tried = 0.0
_lock, _few = asyncio.Lock(), asyncio.Semaphore(6)


def _small(bases: dict[str, Any], uniques: dict[str, Any]) -> dict[str, dict[str, str]]:
    """{"base": {name: picture}, "unique": {name: picture}}, only pictures of items."""
    out: dict[str, dict[str, str]] = {"base": {}, "unique": {}}
    for kind, rows in (("base", bases), ("unique", uniques)):
        # The real one first, when a name is used twice
        for row in sorted(rows.values(), key=lambda r: (r.get("release_state", "released") != "released", bool(r.get("is_alternate_art")))):
            name, path = str(row.get("name") or ""), str((row.get("visual_identity") or {}).get("dds_file") or "")
            if name and ".." not in path and _PATH.fullmatch(path):
                out[kind].setdefault(name.lower(), path)
    return out


async def index() -> dict[str, dict[str, str]]:
    global _index, _tried
    async with _lock:
        file = ART / "index.json"
        if not _index and file.is_file():
            try:
                _index = json.loads(file.read_text(encoding="utf-8"))
            except ValueError:
                _index = {}
        fresh = file.is_file() and time.time() - file.stat().st_mtime < WEEK
        if (_index and fresh) or time.time() - _tried < 300:
            return _index
        _tried = time.time()
        try:
            async with httpx.AsyncClient(timeout=30, headers={"User-Agent": "anvil-ai"}) as client:
                bases, uniques = await asyncio.gather(*(client.get(f"{SITE}/{n}.min.json") for n in ("base_items", "uniques")))
            bases.raise_for_status()
            uniques.raise_for_status()
            new = _small(bases.json(), uniques.json())
            if len(new["base"]) > 500:
                ART.mkdir(parents=True, exist_ok=True)
                file.write_text(json.dumps(new), encoding="utf-8")
                _index = new
        except (httpx.HTTPError, ValueError, AttributeError):
            pass
        return _index


def find(known: dict[str, dict[str, str]], name: str, base: str) -> str | None:
    """The picture for an item: the unique's own, or its base's. Magic items carry the base inside their name."""
    bases = known.get("base", {})
    hit = known.get("unique", {}).get(name.lower()) or bases.get(base.lower()) or bases.get(name.lower())
    if not hit:
        words = name.lower().split()
        parts = (" ".join(words[i:j]) for size in range(len(words), 1, -1) for i in range(len(words) - size + 1) for j in [i + size])
        hit = next((bases[p] for p in parts if p in bases), None)
    return hit


async def picture(name: str, base: str) -> Path | None:
    path = find(await index(), name, base)
    if not path:
        return None
    out = ART / f"{hashlib.sha256(path.encode()).hexdigest()[:24]}.webp"
    if out.is_file():
        return out
    async with _few:
        try:
            async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "anvil-ai"}) as client:
                answer = await client.get(f"{SITE}/{path[:-4]}.webp")
            if answer.status_code != 200 or len(answer.content) > 2_000_000:
                return None
            # Drawn again here, so only a picture is ever kept
            image = Image.open(io.BytesIO(answer.content), formats=["WEBP"])
            if max(image.size) > 2000:
                return None
            ART.mkdir(parents=True, exist_ok=True)
            part = out.with_suffix(f".{time.time_ns()}")
            image.convert("RGBA").save(part, "WEBP", quality=90)
            part.replace(out)
            return out
        except (httpx.HTTPError, OSError, ValueError, Image.DecompressionBombError):
            return None
