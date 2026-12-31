"""The tree editor behind the Passive tree page: Path of Building takes every click and works out the numbers."""
from __future__ import annotations

import base64
import threading
import zlib
from typing import Any
from xml.sax.saxutils import quoteattr

from app import treemap
from app.passive_respec import dps_stat
from app.pob_engine import PobEngine

# The editor's Path of Building keeps the changed tree loaded, so nothing else may use this one
_ENGINE = PobEngine()
_LOCK = threading.Lock()
# What the page always shows: key, name, unit
_MAIN = (("Life", "Life", ""), ("EnergyShield", "Energy shield", ""), ("Mana", "Mana", ""), ("SpiritUnreserved", "Spirit free", ""),
         ("FireResist", "Fire resistance", "%"), ("ColdResist", "Cold resistance", "%"), ("LightningResist", "Lightning resistance", "%"),
         ("ChaosResist", "Chaos resistance", "%"), ("Str", "Strength", ""), ("Dex", "Dexterity", ""), ("Int", "Intelligence", ""),
         ("MovementSpeedMod", "Movement speed", "%"))
_SAID = {"Str", "Dex", "Int", "TotalEHP", "CombinedDPS", "FullDPS", "Life", "Mana", "EnergyShield", "SpiritUnreserved", "MovementSpeedMod",
         "EffectiveMovementSpeedMod", "FireResist", "ColdResist", "LightningResist", "ChaosResist"}


def starter(class_name: str, ascendancy: str) -> str:
    """A build with only a class: no gear, no gems, no points. Its level follows the points."""
    cls = next((c for c in treemap._tree()[1]["classes"] if c["name"] == class_name), None)
    asc = next((a for a in cls["ascendancies"] if a["name"] == ascendancy), None) if cls and ascendancy else None
    if not cls or (ascendancy and not asc):
        raise treemap.NoTree("Pick a class first.")
    return (
        '<?xml version="1.0"?><PathOfBuilding2>'
        f'<Build level="1" characterLevelAutoMode="true" className={quoteattr(class_name)} ascendClassName={quoteattr(ascendancy or "None")} '
        'targetVersion="0_1" viewMode="TREE" mainSocketGroup="1"/>'
        f'<Tree activeSpec="1"><Spec title="Default" treeVersion="{treemap._tree()[0].name}" classInternalId="{cls["integerId"]}" '
        f'ascendancyInternalId={quoteattr(asc["internalId"] if asc else "")} nodes=""/></Tree></PathOfBuilding2>')


def _shown(stats: dict[str, Any], key: str) -> float:
    value = float(stats.get(key) or 0)
    return round((value - 1) * 100, 1) if key == "MovementSpeedMod" and value else round(value, 1)


def _pct(old: float, new: float) -> float:
    return round((new / old - 1) * 100, 1) if old else 0.0


def _compare(old: dict[str, Any], new: dict[str, Any], dps: str) -> dict[str, Any]:
    pair = {"dps": [float(s.get(dps) or 0) for s in (old, new)], "ehp": [float(s.get("TotalEHP") or 0) for s in (old, new)]}
    return {
        **{k: {"was": round(a), "now": round(b), "pct": _pct(a, b)} for k, (a, b) in pair.items()},
        "main": [{"name": name, "unit": unit, "was": _shown(old, key), "now": _shown(new, key)}
                 for key, name, unit in _MAIN if old.get(key) or new.get(key)],
    }


def _others(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every other number of Path of Building's side bar that the changed points moved."""
    before = {(r["stat"], r["label"]): r for r in old}
    out, seen = [], set()
    for row in new:
        key, was = (row["stat"], row["label"]), before.get((row["stat"], row["label"]))
        if key in seen or row["stat"] in _SAID or not was or (row.get("hidden") and was.get("hidden")):
            continue
        seen.add(key)
        a, b = float(was["value"]), float(row["value"])
        if abs(b - a) <= max(abs(a) * 0.0005, 0.005):
            continue
        out.append({"name": row["label"], "unit": "%" if row.get("percent") else "", "was": round(a, 2), "now": round(b, 2),
                    "good": (b > a) != (row.get("better") == "lower")})
    return out


def edit(xml: str, request: dict[str, Any]) -> dict[str, Any]:
    """One click, one look at a point, or the tree as it is. ``nodes`` names every point, so a lost answer costs nothing."""
    with _LOCK:
        found = _ENGINE.edit_tree(xml, request)
        error = _ENGINE.last_error
    if not found or not found.get("ok"):
        raise treemap.NoTree((found or {}).get("error") or error or "Path of Building could not work this out.")
    if "look" in found:
        dps = "FullDPS" if found["now"].get("FullDPS") else dps_stat({"base": found["now"]})
        answer = _compare(found["now"], found["look"], dps)
        return {**answer, "gone": list(found["gone"])} if "gone" in found else answer
    now, own = found["now"], found["own"]
    if own.get("same") or "stats" not in own:
        own = now
    dps = dps_stat({"base": now["stats"], "full_dps": now.get("full_dps") or own.get("full_dps")})
    answer = {
        "nodes": found["nodes"], "own": found["own_nodes"], "refused": bool(found.get("refused")), "count": now["count"],
        "reach": found["reach"], "lost": found["lost"] or {}, "others": _others(own["rows"], now["rows"]),
        **_compare(own["stats"], now["stats"], dps),
    }
    if found.get("xml"):
        answer["code"] = base64.urlsafe_b64encode(zlib.compress(found["xml"].encode("utf-8"), 9)).decode()
    return answer
