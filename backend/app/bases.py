"""Every item base of the game, from Path of Building: its type, its level and what it needs."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.pob_engine import find_pob2_install

BLOCK = re.compile(r'\n\tname = "([^"]+)",\n\ttype = "([^"]+)"(.*?)\n\}', re.S)


@lru_cache(maxsize=1)
def bases() -> dict[str, dict[str, Any]]:
    root = find_pob2_install()
    out: dict[str, dict[str, Any]] = {}
    for file in sorted((Path(root) / "Data" / "Bases").glob("*.lua")) if root else ():
        for name, kind, rest in BLOCK.findall("\n" + file.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")):
            need = re.search(r"\n\treq = \{([^}]*)", rest)
            sub = re.search(r'\n\tsubType = "([^"]+)"', rest)
            own = {k: int(v) for k, v in re.findall(r"(\w+) = (\d+)", need[1] if need else "")}
            out[name] = {"name": name, "type": kind, "sub": sub[1] if sub else "", "hidden": "\n\thidden = true" in rest, "text": rest,
                         "level": own.get("level", 1), "str": own.get("str", 0), "dex": own.get("dex", 0), "int": own.get("int", 0)}
    return out


def base_of(text: str) -> str:
    """The base an item text is made on. A unique whose base was changed lists the newest one last."""
    lines = [re.sub(r"\{[^}]*\}", "", x).strip() for x in text.strip().splitlines()[:8]]
    return next((x for x in reversed(lines[1:]) if x in bases()), "")


def level_needed(text: str) -> int:
    """The level an item needs: its own if it has one, and never less than its base's."""
    own = re.findall(r"^(?:\{[^}]*\})*(?:LevelReq: |Requires Level:? )(\d+)", text, re.M)
    base = base_of(text)
    return max(int(own[-1]) if own else 0, bases()[base]["level"] if base else 0)
