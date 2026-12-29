"""How far a build can go: the best gear for every slot, worn together and measured together in Path of Building."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from queue import SimpleQueue
from typing import Any

from app import advice, learn, prices
from app.passive_respec import passive_respec
from app.pob_engine import PobEngine
from app.support_advice import support_advice

Row = dict[str, Any]
SLOTS = ("Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Belt", "Amulet", "Ring 1", "Ring 2", "Ring 3")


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


ELEMENTS = ("Fire", "Cold", "Lightning")
BEAM = 6  # sets kept at every slot, so an item that only shines next to another one is not lost


def short_of_cap(stats: Row) -> float:
    """How many points the resistances are under 75%. Chaos counts for a third, and not at all when chaos damage does nothing."""
    chaos = 0 if stats.get("Life") == 1 or "ChaosResist" in (stats.get("IgnoredResists") or ()) else max(0.0, 75 - (stats.get("ChaosResist") or 0)) / 3
    return sum(max(0.0, 75 - (stats.get(e + "Resist") or 0)) for e in ELEMENTS) + chaos


def set_score(row: Row, stats: Row, pull: tuple[float, float], floor: tuple[float, float]) -> float:
    """What a whole set is worth. 75% resistances come first, but a set is never thrown out for them; lost immunities do not count."""
    under = max(0.0, floor[0] - row["dps"]) + max(0.0, floor[1] - row["ehp"])
    return row["dps"] * pull[0] + row["ehp"] * pull[1] - 3 * short_of_cap(stats) - 60 * bool(row.get("blocked")) - 10 * under


def wear(xml: str, text: str, slot: str) -> str | None:
    """The build with this item in this slot, written straight into its file. None when the slot is not there."""
    root = ET.fromstring(xml)
    items = root.find("Items")
    sets = items.findall("ItemSet") if items is not None else []
    active = next((s for s in sets if s.get("id") == items.get("activeItemSet")), sets[0] if sets else items)
    place = next((s for s in active.findall("Slot") if s.get("name") == slot), None) if active is not None else None
    if place is None:
        return None
    number = str(max((int(i.get("id") or 0) for i in items.findall("Item")), default=0) + 1)
    item = ET.Element("Item", {"id": number})
    item.text = "\n" + text.strip() + "\n"
    items.insert(0, item)
    place.set("itemId", number)
    return ET.tostring(root, encoding="unicode")


def _choices(xml: str, raw: Row, uniques: dict[str, str], worth: Callable[[Row], float], most: float | None) -> dict[str, list[Row]]:
    """A short list for every slot: the best alone, the ones that bring resistances, and rares with and without them."""
    worn, out = learn.worn_items(xml)[0], {}

    def add(u: Row) -> bool:
        if u["name"] not in uniques or advice._twist(u, uniques):
            return False
        price = prices.find(u["name"])
        if most is not None and (not price or price["div"] > most):
            return False
        mine = out.setdefault(u["slot"], [])
        if any(o["name"] == u["name"] for o in mine):
            return False
        mine.append({"name": u["name"], "text": uniques[u["name"]], "div": price["div"] if price else None, "gain": max(0.0, worth(u))})
        return True

    by_slot: dict[str, list[Row]] = {}
    for u in (raw.get("uniques") or {}).get("rows") or []:
        if u["slot"] in SLOTS and u["dps"] > -60 and u["ehp"] > -60:
            by_slot.setdefault(u["slot"], []).append({**u, "kind": "Unique"})
    for rows in by_slot.values():
        for key, many in ((lambda u: u["dps"] + u["ehp"] if u["blocked"] else worth(u), 5), (lambda u: worth({**u, "blocked": False, "loses": []}) + u.get("res", 0) / 2, 2)):
            left = many
            for u in sorted(rows, key=key, reverse=True)[:25]:
                left -= add(u) if left else 0
    for g in (raw.get("gear") or []) if most is None else []:
        slot, mods = g["pob_slot"], g.get("mods") or []
        lines, suffixes = [x for m in mods for x in m["lines"]], sum(m.get("type") == "Suffix" for m in mods)
        has = [e for e in ELEMENTS if any(f"to {e} Resistance" in x for x in lines)]
        kinds: list[tuple[str, ...]] = [()]
        if not slot.startswith("Weapon"):
            free = [e for e in ELEMENTS if e not in has]
            kinds += [(e,) for e in free] if suffixes == 2 else [(a, b) for i, a in enumerate(free) for b in free[i + 1:]] if suffixes < 2 else []
        for more in kinds:
            text = rare(worn.get(slot, ""), [*lines, *(f"+(36-40)% to {e} Resistance" for e in more)])
            if text:
                out.setdefault(slot, []).append({"name": "a strong rare" + (f" with {' and '.join(e.lower() for e in more)} resistance" if more else ""), "text": text, "div": None, "rare": True, "gain": g.get("gain") or 0})
    return out


MOVES = 8  # passive points that may move for a set


def polish(engine: PobEngine, now: Row, stat: str, value: Callable[[Row], float], measure: Callable[..., Row], goal: str) -> tuple[Row, list[Row]]:
    """New gear can change which support gem or passive point is best, so both are tested again on the finished set.

    A change stays only when the whole build, calculated again, is worth more with it."""
    steps: list[Row] = []

    def keep(xml: str | None, step: Row) -> bool:
        nonlocal now
        stats = ((engine.audit_items(xml) or {}).get("base") if xml else None) or {}
        if not stats or learn._need(now["stats"], stats) or value(stats) <= value(now["stats"]) + 0.5:
            return False
        gain = measure(now["stats"], stats, stat)
        steps.append({**step, "dps": gain["dps"], "ehp": gain["ehp"]})
        now = {**now, "xml": xml, "stats": stats}
        return True

    main = learn._entry(engine.skill_details(now["xml"]) or [], "")
    found = support_advice(now["xml"], engine, main[1]) if main else {}
    for skill in found.get("skills") or []:
        if skill["group"] != main[0]["index"]:
            continue
        for swap in skill["swaps"][:3]:
            new = learn._swap_gem(now["xml"], {"group": skill["group"], "place": swap["place"], "out": swap["take_out"], "title": swap["put_in"], "gem": swap["gem"]})
            if not keep(new, {"kind": "gem", "skill": skill["skill"], "out": swap["take_out"], "name": swap["put_in"]}):
                break  # the later swaps were worked out on top of this one
    plan = passive_respec(now["xml"], engine, mode="respec", goal="ehp" if goal == "survive" else "no_loss", points=MOVES, seconds=12.0, with_xml=True)
    if plan.get("ok") and plan.get("xml") and plan["remove"]:
        keep(plan["xml"], {"kind": "tree", "count": len(plan["remove"]), "out": learn._points([n["name"] for n in plan["remove"]]), "name": learn._points([n["name"] for n in plan["add"]]),
                           "remove": plan["remove"], "add": plan["add"]})
    return now, steps


def best_set(xml: str, raw: Row, uniques: dict[str, str], pull: tuple[float, float], floor: tuple[float, float], measure: Callable[..., Row], most: float | None = None, goal: str = "both", hands: int = 3) -> Row | None:
    """Builds many whole sets side by side, slot by slot, and keeps the best few each time. Then goes over the winner once more.

    ``pull`` is what 1% DPS and 1% EHP are worth, ``floor`` the most a set may cost of each, ``most`` a budget in divines."""
    mine = learn.worn_items(xml)[0]
    options = _choices(xml, raw, uniques, lambda r: -999.0 if r.get("blocked") else r["dps"] * pull[0] + r["ehp"] * pull[1], most)
    engines, idle = [PobEngine() for _ in range(hands)], SimpleQueue()
    for e in engines:
        idle.put(e)

    def using(work: Callable[[PobEngine], Any]) -> Any:
        engine = idle.get()
        try:
            return work(engine)
        finally:
            idle.put(engine)
    spent = lambda took, but="": sum(o["div"] or 0 for s, o in took.items() if s != but)
    tested = 0
    try:
        with ThreadPoolExecutor(hands) as pool:
            start = using(lambda e: e.audit_items(xml))
            if not start or not start.get("base"):
                return None
            first, stat = start["base"], str(start.get("dps_stat") or "CombinedDPS")
            value = lambda stats: set_score(measure(first, stats, stat), stats, pull, floor)
            zero = value(first)

            def grow(state: Row, slot: str) -> list[Row]:
                def work(engine: PobEngine) -> list[Row]:
                    out = []
                    for o in options[slot]:
                        if state["took"].get(slot) is o or most is not None and spent(state["took"], slot) + (o["div"] or 0) > most:
                            continue
                        stats = _try(engine, state["xml"], o["text"], slot)
                        if stats:
                            out.append({"from": state, "slot": slot, "o": o, "took": {**state["took"], slot: o}, "stats": stats, "score": value(stats)})
                    return out
                return using(work)

            def put(child: Row) -> Row | None:
                if "xml" in child:
                    return child
                parent, slot = child["from"]["xml"], child["slot"]
                # Weapons can push the other hand out, so Path of Building puts those on itself
                new = (using(lambda e: e.equip_item(parent, child["o"]["text"], slot) or {}).get("xml") if slot.startswith("Weapon") else wear(parent, child["o"]["text"], slot))
                return {"xml": new, "took": child["took"], "stats": child["stats"], "score": child["score"]} if new else None

            states = [{"xml": xml, "took": {}, "stats": first, "score": zero}]
            order = sorted((s for s in SLOTS if options.get(s)), key=lambda s: -max(o["gain"] for o in options[s]))
            for slot in order:
                grown = [c for part in pool.map(lambda s: grow(s, slot), states) for c in part]
                tested += len(grown)
                states = [s for s in pool.map(put, sorted([*states, *grown], key=lambda s: -s["score"])[:BEAM]) if s]
            now = states[0]
            for slot in order:  # an early pick may not be the best any more
                here = grow(now, slot)
                tested += len(here)
                top = max(here, key=lambda c: c["score"], default=None)
                now = (put(top) if top and top["score"] > now["score"] + 0.5 else None) or now
            amulet = learn.worn_items(now["xml"])[0].get("Amulet")
            for a in sorted((raw.get("anoints") or {}).get("rows") or [], key=lambda r: r["dps"] * pull[0] + r["ehp"] * pull[1], reverse=True)[:4] if amulet else []:
                parts = [prices.emotion(w) for w in a["recipe"]]
                div = sum(p["div"] for p in parts) if all(parts) else None
                if most is not None and (div is None or spent(now["took"], "Anoint") + div > most):
                    continue
                text = anointed(amulet, a["name"])
                stats = using(lambda e: _try(e, now["xml"], text, "Amulet")) if text else None
                tested += 1
                if stats and value(stats) > now["score"] + 0.5:
                    new = wear(now["xml"], text, "Amulet")
                    now = {"xml": new, "took": {**now["took"], "Anoint": {"name": a["name"], "div": div}}, "stats": stats, "score": value(stats)} if new else now
            alone, steps = now["stats"], []
            if now["took"]:
                now, steps = using(lambda e: polish(e, now, stat, value, measure, goal))
            # Measured once more from the finished build, not from the steps
            last = using(lambda e: e.audit_items(now["xml"])) or {}
            end = last.get("base")
            if not end:
                return None
            row, done = measure(first, end, stat), value(end)
            if done <= zero + 0.5 or row["blocked"] or row["dps"] < floor[0] - 15 or row["ehp"] < floor[1] - 15:
                steps, now, last, end, row, done = [], {"took": {}}, start, first, measure(first, first, stat), zero
            return {**row, "tested": tested, "score": round(done, 1), "res": {e: [round(first.get(e + "Resist") or 0), round(end.get(e + "Resist") or 0)] for e in (*ELEMENTS, "Chaos")},
                    "steps": steps, "gear_only": {k: v for k, v in measure(first, alone, stat).items() if k in ("dps", "ehp")}, "sheets": [start.get("sheet") or {}, last.get("sheet") or {}], "took": [{"slot": s, "name": o["name"], "div": o["div"], "rare": bool(o.get("rare")),
                              "out": learn._name(mine[s]) if s in mine else learn._anoint(mine.get("Amulet", "")) if s == "Anoint" else ""} for s, o in now["took"].items()]}
    finally:
        for e in engines:
            e.shutdown()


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
    if got.get("res"):
        lines.append("Resistances: " + ", ".join(f"{k} {a}% to {b}%" for k, (a, b) in got["res"].items()) + ".")
    if got.get("immune_lost"):
        lines.append("You are no longer immune to " + ", ".join(got["immune_lost"]) + ". A charm or jewel can bring that back.")
    if got.get("loses"):
        lines.append("You lose: " + ", ".join(got["loses"]) + ".")
    lines += [f"- {t['slot']}: {t['name']}" + (f", {prices.words(t['div'])}" if t["div"] else "") for t in got["took"]]
    for t in got.get("steps") or []:
        what = f"{t['skill']}: swap the support gem {t['out']} for {t['name']}" if t["kind"] == "gem" else f"Passive tree: take off {t['out']}, put in {t['name']}"
        lines.append(f"- Then with that gear on, {what} (DPS {t['dps']:+}%, EHP {t['ehp']:+}%)")
    return "\n".join(lines)


NOTE = ("I built many whole sets side by side and measured them in Path of Building, with middle rolls and gear you can use at your level. This is the best I found, not a promise that nothing beats it. "
        "75% resistances come first. After that I tested your main skill's support gems and your passive points again with that gear on. Your level, runes and jewels stay as they are. My gear shows which stats to look for on the rare items. Try it in Path of Building before you spend.")
