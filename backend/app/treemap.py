"""The passive tree map: every class and ascendancy, the player's own points, and plans to change them.

Nothing from the game is shipped with this app. Places, lines and pictures are read from the Path of
Building installed on this PC, and the pictures are kept in data/tree_art after the first time.
"""
from __future__ import annotations

import ctypes
import io
import json
import math
import struct
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image

from app.passive_respec import passive_respec
from app.passive_tree import get_passive_tree
from app.pob_data import _newest_tree
from app.pob_engine import PobEngine, find_pob2_install

ART = Path(__file__).resolve().parent.parent / "data" / "tree_art"
_LOCK = threading.Lock()
_ICONS = {"small": ("skills_64_64_BC1.dds.zst", 64), "large": ("skills_128_128_BC1.dds.zst", 128), "reward": ("skills_168_168_BC7.dds.zst", 168)}
_FRAMES = {
    "small": ("PSSkillFrame", "PSSkillFrameActive"), "notable": ("NotableFrameUnallocated", "NotableFrameAllocated"),
    "keystone": ("KeystoneFrameUnallocated", "KeystoneFrameAllocated"), "jewel": ("JewelFrameUnallocated", "JewelFrameAllocated"),
}
_CELL = 176


class NoTree(Exception):
    """Path of Building, or a part of its tree data, is missing."""


def _folder() -> Path:
    install = find_pob2_install()
    found = _newest_tree(install) if install else None
    if not found or found[1].suffix != ".json":
        raise NoTree("The tree map needs a newer Path of Building for PoE 2. Install or update it first.")
    return found[1].parent


@lru_cache(maxsize=2)
def _raw(folder: Path, _stamp: int) -> dict[str, Any]:
    return json.loads((folder / "tree.json").read_text(encoding="utf-8"))


def _tree() -> tuple[Path, dict[str, Any], str]:
    folder = _folder()
    stamp = (folder / "tree.json").stat().st_mtime_ns
    return folder, _raw(folder, stamp), f"{folder.name}-{stamp}"


# ---------------------------------------------------------------- pictures
def _unpack(path: Path) -> bytes:
    """A .zst file, opened with the zstd.dll that comes with Path of Building."""
    library = (find_pob2_install() or Path()) / "zstd.dll"
    if not library.is_file() or not path.is_file():
        raise NoTree("Path of Building's tree pictures were not found.")
    zstd = ctypes.CDLL(str(library))
    zstd.ZSTD_getFrameContentSize.restype = ctypes.c_ulonglong
    zstd.ZSTD_getFrameContentSize.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    zstd.ZSTD_decompress.restype = ctypes.c_size_t
    zstd.ZSTD_decompress.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
    data = path.read_bytes()
    size = zstd.ZSTD_getFrameContentSize(data, len(data))
    if not 148 < size < 400_000_000:
        raise NoTree("Path of Building's tree pictures could not be opened.")
    out = ctypes.create_string_buffer(size)
    if zstd.ZSTD_decompress(out, size, data, len(data)) != size:
        raise NoTree("Path of Building's tree pictures could not be opened.")
    return out.raw


def _layer(data: bytes, index: int, level: int = 0) -> Image.Image:
    """One picture out of a DDS texture array (BC1 or BC7), at one of its smaller sizes."""
    height, width = struct.unpack("<2I", data[12:20])
    levels = max(1, struct.unpack("<I", data[28:32])[0])
    kind, _dim, _misc, count, _misc2 = struct.unpack("<5I", data[128:148])
    block = {70: 8, 71: 8, 72: 8, 97: 16, 98: 16, 99: 16}.get(kind)
    if data[84:88] != b"DX10" or not block or index >= count or level >= levels:
        raise NoTree("Path of Building's tree pictures have a new format.")
    size = lambda n: ((max(1, width >> n) + 3) // 4) * ((max(1, height >> n) + 3) // 4) * block  # noqa: E731
    start = 148 + index * sum(size(n) for n in range(levels)) + sum(size(n) for n in range(level))
    w, h, length = max(1, width >> level), max(1, height >> level), size(level)
    fourcc = b"DXT1" if block == 8 else b"DX10"
    head = b"DDS " + struct.pack("<7I", 124, 0x81007, h, w, length, 0, 1) + bytes(44)
    head += struct.pack("<2I4s5I", 32, 4, fourcc, 0, 0, 0, 0, 0) + struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    if block == 16:
        head += struct.pack("<5I", 98, 3, 0, 1, 0)
    return Image.open(io.BytesIO(head + data[start:start + length])).convert("RGBA")


def _frame_names(raw: dict[str, Any]) -> list[str]:
    names = [n for pair in _FRAMES.values() for n in pair]
    for node in raw["nodes"].values():
        overlay = node.get("nodeOverlay") if node.get("ascendancyName") else None
        for state in ("unalloc", "alloc"):
            if overlay and overlay.get(state) and overlay[state] not in names:
                names.append(overlay[state])
    return names


def _where(raw: dict[str, Any], name: str) -> tuple[str, Any] | None:
    """The file a picture is in and its place there; the number in the file counts from 1."""
    for file, names in raw["ddsCoords"].items():
        if name in names and "disabled" not in file:
            return file, names[name]
    return None


def _number(place: Any) -> int:
    """The place of a picture in its file, from 0. Some are written as [left, top, right, bottom, place]."""
    return int(place[4] if isinstance(place, list) else place) - 1


def _cut(image: Image.Image, place: Any, level: int = 0) -> Image.Image:
    """Without the empty edge that fills a picture up to its file's size."""
    return image.crop((0, 0, (place[2] + 1) >> level, (place[3] + 1) >> level)) if isinstance(place, list) else image


def picture(name: str) -> Path:
    """The .webp for 'small', 'large', 'frames', 'ring' or the background of a class or ascendancy."""
    folder, raw, stamp = _tree()
    backs = {b["name"]: b["background"]["image"] for c in raw["classes"] for b in [c, *c["ascendancies"]] if b.get("background")}
    if name not in ("small", "large", "reward", "frames", "ring") and name not in backs:
        raise NoTree("No such picture.")
    out = ART / stamp / f"{name.replace(' ', '_')}.webp"
    with _LOCK:
        if out.is_file():
            return out
        if name in _ICONS:
            file, side = _ICONS[name]
            names, data = raw["ddsCoords"][file], _unpack(folder / file)
            rows = math.ceil(len(names) / 24)
            sheet = Image.new("RGBA", (24 * side, rows * side))
            for number in names.values():
                n = _number(number)
                sheet.paste(_layer(data, n), (n % 24 * side, n // 24 * side))
        elif name == "frames":
            names = _frame_names(raw)
            sheet, files = Image.new("RGBA", (12 * _CELL, math.ceil(len(names) / 12) * _CELL)), {}
            for i, frame in enumerate(names):
                spot = _where(raw, frame)
                if spot:
                    if spot[0] not in files:
                        files[spot[0]] = _unpack(folder / spot[0])
                    sheet.paste(_cut(_layer(files[spot[0]], _number(spot[1])), spot[1]).resize((_CELL, _CELL)), (i % 12 * _CELL, i // 12 * _CELL))
        else:
            spot = _where(raw, "BGTree" if name == "ring" else backs[name])
            if not spot:
                raise NoTree("No such picture.")
            level = 1 if name == "ring" else 0
            sheet = _cut(_layer(_unpack(folder / spot[0]), _number(spot[1]), level), spot[1], level)
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_suffix(".part")
        sheet.save(part, "WEBP", quality=88, method=2)
        part.replace(out)
        return out


# ---------------------------------------------------------------- places and lines
def _kind(node: dict[str, Any]) -> str:
    if node.get("isAscendancyStart"):
        return "begin"
    if node.get("isKeystone"):
        return "keystone"
    if node.get("isJewelSocket"):
        return "jewel"
    return "notable" if node.get("isNotable") else "small"


def _line(a: dict[str, Any], b: dict[str, Any], orbit: int, radii: list[float]) -> list[float] | None:
    """[centre x, centre y, radius, from, to] of a curved line, None for a straight one (PoB's BuildConnector)."""
    if orbit and abs(orbit) < len(radii):
        r, dx, dy = radii[abs(orbit)], b["x"] - a["x"], b["y"] - a["y"]
        dist = math.hypot(dx, dy)
        if not 0 < dist < r * 2:
            return None
        side = math.sqrt(r * r - dist * dist / 4) * (1 if orbit > 0 else -1)
        cx, cy = a["x"] + dx / 2 + side * dy / dist, a["y"] + dy / 2 - side * dx / dist
    elif not orbit and a["group"] == b["group"] and a["orbit"] == b["orbit"] and a["orbit"]:
        r, cx, cy = radii[a["orbit"]], a["cx"], a["cy"]
    else:
        return None
    one, two = math.atan2(a["y"] - cy, a["x"] - cx), math.atan2(b["y"] - cy, b["x"] - cx)
    if one > two:
        one, two = two, one
    if two - one > math.pi:
        one, two = two, one + 2 * math.pi
    return [round(cx, 1), round(cy, 1), r, round(one, 4), round(two, 4)]


@lru_cache(maxsize=4)
def _layout(stamp: str) -> dict[str, Any]:
    _folder_, raw, _s = _tree()
    radii, angles = raw["constants"]["orbitRadii"], raw["constants"]["orbitAnglesByOrbit"]
    middle = {a["name"]: (a["background"]["x"], a["background"]["y"]) for c in raw["classes"] for a in c["ascendancies"] if a.get("background")}
    frames = {n: i for i, n in enumerate(_frame_names(raw))}
    icons = {sheet: raw["ddsCoords"].get(file) or {} for sheet, (file, _side) in _ICONS.items()}
    placed: dict[str, dict[str, Any]] = {}
    nodes = []
    for nid, n in raw["nodes"].items():
        if n.get("isOnlyImage") or n.get("classesStart"):
            continue
        group, orbit = raw["groups"][int(n["group"]) - 1], int(n.get("orbit") or 0)
        # The game opens the ascendancy in the middle of the tree
        ox, oy = middle.get(n.get("ascendancyName") or "", (0, 0))
        cx, cy, angle = group["x"] - ox, group["y"] - oy, angles[orbit][int(n.get("orbitIndex") or 0)]
        x, y = cx + math.sin(angle) * radii[orbit], cy - math.cos(angle) * radii[orbit]
        placed[nid] = {"x": x, "y": y, "cx": cx, "cy": cy, "group": n["group"], "orbit": orbit, "asc": n.get("ascendancyName")}
        kind, icon = _kind(n), n.get("icon") or ""
        sheet = next((s for s in ("large", "small", "reward") if icon in icons[s]), None)
        overlay = n.get("nodeOverlay") if n.get("ascendancyName") else None
        pair = (overlay.get("unalloc"), overlay.get("alloc")) if overlay else _FRAMES.get(kind, _FRAMES["small"])
        nodes.append({
            "id": nid, "x": round(x, 1), "y": round(y, 1), "k": kind, "a": n.get("ascendancyName") or "",
            "f": [frames.get(p, -1) for p in pair], "i": [sheet, _number(icons[sheet][icon])] if sheet else None,
        })
    lines, seen = [], set()
    for nid, n in raw["nodes"].items():
        for link in n.get("connections") or []:
            other = str(link["id"])
            pair = (min(nid, other), max(nid, other))
            if nid == other or pair in seen or nid not in placed or other not in placed or placed[nid]["asc"] != placed[other]["asc"]:
                continue
            seen.add(pair)
            if n.get("isHideConnection") or raw["nodes"][other].get("isHideConnection"):
                continue
            lines.append([nid, other, _line(placed[nid], placed[other], int(link.get("orbit") or 0), radii)])
    return {
        "nodes": nodes, "lines": lines, "stamp": stamp,
        # Abyssal Lich has the Lich's points, some with other words
        "same_as": {a["name"]: a["replace"] for c in raw["classes"] for a in c["ascendancies"] if a.get("replace")},
        "classes": [{"name": c["name"], "ascendancies": [a["name"] for a in c["ascendancies"]]} for c in raw["classes"]],
    }


@lru_cache(maxsize=2)
def _choices(_stamp: str) -> dict[str, Any]:
    """Points that let the player pick what they give. ``each``: the number Path of Building uses, name, words, and
    the points that unlock it. Every attribute point has the same list, so it is given once."""
    attribute, picks = [], {}
    for nid, n in _tree()[1]["nodes"].items():
        options = n.get("options") or []
        options = list(options.values()) if isinstance(options, dict) else options
        if n.get("isAttribute"):
            attribute = attribute or [[i, o["name"], o.get("stats") or [], [str(u) for u in o.get("unlockedBy") or []]] for i, o in enumerate(options, 1)]
            picks[nid] = 0
        elif n.get("isMultipleChoiceVariant"):
            picks[nid] = [[o["effectId"], o["name"], o.get("stats") or [], []] for o in options if o.get("effectId")]
    return {"attribute": attribute, "points": picks}


def layout(class_name: str, ascendancy: str) -> dict[str, Any]:
    """The whole tree, with the names and words this class and ascendancy see."""
    base = _layout(_tree()[2])
    words = get_passive_tree().for_character(class_name, ascendancy).nodes
    return {**base, "choices": _choices(_tree()[2]), "text": {
        n["id"]: [words[n["id"]].get("name") or "", *(words[n["id"]].get("stats") or [])] for n in base["nodes"] if n["id"] in words}}


# ---------------------------------------------------------------- the player's own tree
def mine(xml: str) -> dict[str, Any]:
    engine = PobEngine()
    state = engine.tree_state(xml, 1)
    if not state:
        raise NoTree(engine.last_error or "Path of Building could not read this tree.")
    taken = [n for n in state["nodes"] if n.get("alloc") and not n.get("start")]
    return {"active_set": state["active_weapon_set"],
            "taken": {str(n["id"]): {"set": n.get("mode") or 0, "text": [n["name"], *(n.get("stats") or [])]} for n in taken}}


def plan(xml: str, mode: str, goal: str, points: int) -> dict[str, Any]:
    """New points to take ('next'), or points to take off and spend again ('respec')."""
    found = passive_respec(xml, PobEngine(), mode=mode, goal=goal, points=points, seconds=15.0 if mode == "next" else 25.0)
    return shape(found)


def shape(found: dict[str, Any]) -> dict[str, Any]:
    """The part of a plan the page needs."""
    if not found.get("ok"):
        return {"ok": False, "message": found.get("message") or "This could not be calculated."}
    keep = ("add", "remove", "before", "after", "dps_pct", "ehp_pct", "points_left", "message", "seconds", "sets_not_checked", "search_complete")
    return {"ok": True, **{k: found.get(k) for k in keep}, "changes": found.get("changes") or []}


def anointable() -> list[dict[str, Any]]:
    """Every notable that has an anoint recipe: its name, words and the three liquid emotions."""
    return [{"name": n["name"], "stats": n.get("stats") or [], "recipe": n["recipe"]}
            for n in _tree()[1]["nodes"].values() if n.get("recipe") and n.get("isNotable") and n.get("name")]


def taken_names(xml: str) -> set[str]:
    return {node["text"][0] for node in mine(xml)["taken"].values()}
