"""How far a build can go: the best gear for every slot, worn together and measured together in Path of Building."""
from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from app import advice, learn, prices
from app.pob_engine import PobEngine

Row = dict[str, Any]
SLOTS = ("Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Belt", "Amulet", "Ring 1", "Ring 2", "Ring 3")
PER_SLOT = 4  # uniques tried for each slot


def rare(worn: str, mods: list[str]) -> str | None:
    """The worn item as a rare with these mods: its base, quality, runes and implicits stay."""
    lines = [x.strip() for x in worn.strip().splitlines() if x.strip()]
    at = next((i for i, x in enumerate(lines) if x.startswith("Implicits:")), None)
    if at is None or not mods or not lines[0].startswith("Rarity:"):
        return None
    head = [x for x in lines[1:at] if not x.startswith(("Variant", "Selected Variant", "Prefix:", "Suffix:", "Crafted:", "Unique ID", "League", "Source"))]
    if "MAGIC" in lines[0] or "NORMAL" in lines[0]:
        return None  # its base has no line of its own
    inside = lines[at:at + 1 + int(re.findall(r"\d+", lines[at])[0])]
    return "\n".join(["Rarity: RARE", *head, *inside, *("{range:0.5}" + m for m in mods)])


def anointed(worn: str, name: str) -> str | None:
    lines = [x for x in worn.strip().splitlines() if x.strip()]
    had = any("Allocates " in x for x in lines)
    lines = [x for x in lines if "Allocates " not in x]
    at = next((i for i, x in enumerate(lines) if x.strip().startswith("Implicits:")), None)
    if at is None:
        return None
    count = int(re.findall(r"\d+", lines[at])[0]) - (1 if had else 0)
    return "\n".join([*lines[:at], f"Implicits: {max(0, count) + 1}", "{enchant}Allocates " + name, *lines[at + 1:]])


def _try(engine: PobEngine, xml: str, text: str, slot: str) -> Row | None:
    got = engine.compare_item(xml, text)
    return next((s["stats"] for s in (got or {}).get("slots") or [] if s.get("slot") == slot and s.get("stats") and not s.get("points")), None)


def reach(xml: str, raw: Row, uniques: dict[str, str], worth: Callable[[Row], float], measure: Callable[..., Row], most: float | None = None, thrifty: bool = False) -> Row | None:
    """Goes through the slots, keeps the best item for each on top of the ones before, then goes round once more.

    ``most`` is a budget in divines: then only things with a known price are used, and never more than it.
    ``thrifty`` starts with the slots that give the most for their price."""
    worn, options = learn.worn_items(xml)[0], {}
    for u in sorted(({**x, "kind": "Unique"} for x in (raw.get("uniques") or {}).get("rows") or []), key=worth, reverse=True):
        mine = options.setdefault(u["slot"], [])
        if worth(u) >= 1 and len(mine) < PER_SLOT and u["name"] in uniques and not advice._twist(u, uniques):
            cost = prices.find(u["name"])
            if most is not None and (not cost or cost["div"] > most):
                continue
            mine.append({"name": u["name"], "text": uniques[u["name"]], "div": cost["div"] if cost else None, "gain": worth(u)})
    for g in (raw.get("gear") or []) if most is None else []:
        text = rare(worn.get(g.get("pob_slot"), ""), [x for m in g.get("mods") or [] for x in m["lines"]])
        if text:
            options.setdefault(g["pob_slot"], []).append({"name": "a strong rare", "text": text, "div": None, "rare": True, "gain": g.get("gain") or 0})
    engine = PobEngine()
    try:
        start = engine.audit_items(xml)
        if not start:
            return None
        first, stat, now, best, took = start["base"], str(start.get("dps_stat") or "CombinedDPS"), xml, 0.0, {}
        order = sorted((s for s in SLOTS if options.get(s)), key=lambda s: -max(o["gain"] / max(o["div"] or 0, 0.05) if thrifty else o["gain"] for o in options[s]))
        spent = lambda but="": sum(o["div"] or 0 for s, o in took.items() if s != but)
        stats = first
        for _round in range(2):
            changed = False
            for slot in order:
                tries = []
                for o in options[slot]:
                    if took.get(slot) is o or most is not None and spent(slot) + (o["div"] or 0) > most:
                        continue
                    tried = _try(engine, now, o["text"], slot)
                    if tried:
                        tries.append((worth(measure(first, tried, stat)), o))
                # The build is only loaded again for the one that won
                top = max(tries, key=lambda t: t[0], default=None)
                done = (engine.equip_item(now, top[1]["text"], slot) or {}) if top and top[0] > best + 0.5 else {}
                if done.get("xml") and done.get("stats"):
                    best, took[slot], now, stats, changed = top[0], top[1], done["xml"], done["stats"], True
            if not changed:
                break
        amulet = learn.worn_items(now)[0].get("Amulet")
        notes = sorted((raw.get("anoints") or {}).get("rows") or [], key=worth, reverse=True)[:4]
        tries = []
        for a in notes if amulet else []:
            parts = [prices.emotion(w) for w in a["recipe"]]
            if most is not None and (not all(parts) or spent() + sum(p["div"] for p in parts) > most):
                continue
            text = anointed(amulet, a["name"])
            tried = _try(engine, now, text, "Amulet") if text else None
            if tried:
                tries.append((worth(measure(first, tried, stat)), a, text))
        top = max(tries, key=lambda t: t[0], default=None)
        done = (engine.equip_item(now, top[2], "Amulet") or {}) if top and top[0] > best + 0.5 else {}
        if done.get("xml") and done.get("stats"):
            parts = [prices.emotion(w) for w in top[1]["recipe"]]
            took["Anoint"] = {"name": top[1]["name"], "div": sum(p["div"] for p in parts) if all(parts) else None}
            now, stats = done["xml"], done["stats"]
        # Measured once more from the finished build, not from the steps
        end = (engine.audit_items(now) or {}).get("base") or stats
        return {**measure(first, end, stat), "took": [{"slot": s, "name": o["name"], "div": o["div"], "rare": bool(o.get("rare"))} for s, o in took.items()]}
    finally:
        engine.shutdown()


def cost(got: Row) -> str:
    """What the whole set costs, in plain words."""
    priced, rares = sum(t["div"] or 0 for t in got["took"]), sum(t["rare"] for t in got["took"])
    unknown = [t["name"] for t in got["took"] if t["div"] is None and not t["rare"]]
    said = [f"about {prices.words(priced)}"] if priced else []
    said += [f"{rares} strong rare item{'s' if rares > 1 else ''} (no list price)"] if rares else []
    said += [f"{', '.join(unknown)} (no price found)"] if unknown else []
    return " plus ".join(said)


def words(name: str, got: Row | None) -> str:
    if not got or not got["took"]:
        return f"{name}: I found no set of gear that beats what you wear."
    lines = [f"{name}", f"DPS: {got['dps_now']:,} to about {got['dps_after']:,} ({got['dps']:+}%)", f"EHP: {got['ehp_now']:,} to about {got['ehp_after']:,} ({got['ehp']:+}%)",
             "Cost: " + cost(got) + "."]
    if got.get("loses"):
        lines.append("You lose: " + ", ".join(got["loses"]) + ".")
    return "\n".join(lines + [f"- {t['slot']}: {t['name']}" + (f", {prices.words(t['div'])}" if t["div"] else "") for t in got["took"]])


NOTE = ("Each set was worn together and measured together in Path of Building, with middle rolls and gear you can use at your level. "
        "Your level, passive tree, gems, runes and jewels stay as they are, so those can still push it higher. My gear shows which stats to look for on the rare items. Try it in Path of Building before you spend a lot.")
