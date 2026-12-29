"""Learn from another player's build: where their damage comes from, and what of it helps yours.

Path of Building tests every piece on the player's own build, one at a time, then the best ones together.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from app import treemap
from app.pob_engine import PobEngine
from app.pob_gems import can_support, load_gems, makes_minions, needs_minion
from app.support_advice import _dps, _families, _wearable

MAX_POINTS = 6
Row = dict[str, Any]


def _name(text: str) -> str:
    lines = [x.strip() for x in text.strip().splitlines() if x.strip()]
    return lines[1] if len(lines) > 1 else lines[0] if lines else "Unknown item"


def _level_needed(text: str) -> int:
    found = re.search(r"^LevelReq: (\d+)", text, re.M)
    return int(found[1]) if found else 0


def worn_items(xml: str) -> tuple[dict[str, str], list[str]]:
    """({slot: item text}, [text of each jewel in the active tree])."""
    root = ET.fromstring(xml)
    items = {i.get("id"): (i.text or "").strip() for i in root.iter("Item")}
    holder = root.find("Items")
    sets = holder.findall("ItemSet") if holder is not None else []
    active = next((s for s in sets if s.get("id") == holder.get("activeItemSet")), sets[0] if sets else holder)
    worn = {str(s.get("name")): items[s.get("itemId")] for s in (active.findall("Slot") if active is not None else [])
            if items.get(s.get("itemId")) and not str(s.get("name")).startswith("Jewel")}
    tree = root.find("Tree")
    specs = tree.findall("Spec") if tree is not None else []
    at = int(tree.get("activeSpec") or 1) - 1 if specs else 0
    sockets = specs[at if 0 <= at < len(specs) else 0].iter("Socket") if specs else []
    return worn, [items[s.get("itemId")] for s in sockets if items.get(s.get("itemId"))]


def _need(base: Row, new: Row) -> list[str]:
    spirit = new.get("SpiritUnreserved", 0)
    short = [f"You would be {round(-spirit)} Spirit short"] if spirit < 0 and spirit < base.get("SpiritUnreserved", 0) else []
    return short + [f"You need {round(new.get('Req' + k, 0))} {word} and would have {round(new.get(k, 0))}"
            for k, word in (("Str", "Strength"), ("Dex", "Dexterity"), ("Int", "Intelligence"))
            if new.get("Req" + k, 0) > new.get(k, 0) and new.get("Req" + k, 0) - new.get(k, 0) > base.get("Req" + k, 0) - base.get(k, 0)]


def _tested(measure: Callable[..., Row], base: Row, stats: Row, stat: str, level: int, text: str = "") -> Row:
    row = measure(base, stats, stat)
    needs = _need(base, stats)
    if _level_needed(text) > level:
        needs.append(f"It needs level {_level_needed(text)}, and you are {level}")
    return {**row, "loses": row["loses"] + [x for x in needs if x not in row["loses"]], "blocked": bool(needs)}


def _gear(mine: str, items: list[tuple[str, str]], level: int, measure: Callable[..., Row]) -> list[Row]:
    engine, rows = PobEngine(), []
    try:
        for kind, text in items:
            result = engine.compare_item(mine, text)
            if not result or not result.get("ok"):
                continue
            tries = []
            for s in result.get("slots") or []:
                if s.get("stats") and not s.get("points") and not s.get("worn"):
                    name, out = _name(text), s.get("equipped") or ""
                    tries.append({"kind": kind, "title": name, "where": s["slot"], "slot": s["slot"], "out": out or "an empty slot",
                                  "text": text, **_tested(measure, result["base"], s["stats"], str(result.get("dps_stat") or "CombinedDPS"), level, text)})
            if tries:
                rows.append(max(tries, key=lambda r: r["dps"] + r["ehp"] - 1000 * r["blocked"]))
        return rows
    finally:
        engine.shutdown()


def _anoint(text: str) -> str:
    found = re.search(r"Allocates (.+)$", text, re.M)
    return found[1].strip() if found else ""


def with_anoint(amulet: str, name: str) -> str | None:
    """The same amulet with another anoint."""
    lines = [x for x in amulet.splitlines() if x.strip()]
    had = any("Allocates " in x for x in lines)
    lines = [x for x in lines if "Allocates " not in x]
    at = next((i for i, x in enumerate(lines) if x.startswith("Implicits:")), None)
    if at is None:
        return None
    count = int(re.findall(r"\d+", lines[at])[0]) - (1 if had else 0)
    return "\n".join([*lines[:at], f"Implicits: {max(0, count) + 1}", "{enchant}Allocates " + name, *lines[at + 1:]])


def _entry(details: list[Row], skill: str) -> tuple[Row, str] | None:
    """The skill group whose own skill is ``skill`` (or the main one), and the skill's name."""
    found = []
    for e in details:
        active = next((g["name"] for g in e.get("gems") or [] if not g.get("support") and g.get("enabled", True)), "")
        if e.get("enabled") and active and (active == skill or not skill and e.get("main")):
            found.append((e, active))
    return max(found, key=lambda f: (bool(f[0].get("main")), len(f[0]["gems"])), default=None)


def _has_minion(details: list[Row], book: list[Row]) -> bool:
    names = {g["name"] for e in details if e.get("enabled", True) for g in e["gems"] if g.get("enabled", True) and not g.get("support")}
    return makes_minions([g for g in book if g["name"] in names and not g.get("support")])


def _supports(mine: str, theirs: str) -> Row:
    engine = PobEngine()
    try:
        my_details, their_details = engine.skill_details(mine) or [], engine.skill_details(theirs) or []
        main = _entry(my_details, "")
        if not main:
            return {"rows": [], "why": "Path of Building could not read your main skill."}
        entry, skill = main
        other = _entry(their_details, skill)
        if not other:
            return {"rows": [], "skill": skill, "why": f"They don't use {skill}, so their support gems were not tried."}
        # What each of their supports gives them
        places = [i for i, g in enumerate(other[0]["gems"], 1) if g.get("support") and g.get("enabled", True)]
        without = engine.try_supports(theirs, other[0]["index"], [[{"index": p}] for p in places], 12.0)
        gives = []
        for p, stats in zip(places, (without or {}).get("results") or []):
            if stats and _dps(stats) and _dps(without["base"]):
                gives.append({"name": other[0]["gems"][p - 1]["name"], "kind": "Support gem", "dps": round((_dps(without["base"]) / _dps(stats) - 1) * 100, 1)})
        gems = load_gems() or []
        by_name = {g["name"]: g for g in gems if g.get("support")}
        active = next((g for g in gems if g["name"] == skill and not g.get("support")), None)
        have = {i: g["name"] for i, g in enumerate(entry["gems"], 1) if g.get("support")}
        new = [by_name[g["name"]] for g in other[0]["gems"] if g.get("support") and g["name"] in by_name and g["name"] not in have.values()]
        tries = []
        for gem in new:
            if not active or not can_support(gem, active) or needs_minion(gem) and not _has_minion(my_details, gems):
                continue
            for place, now in have.items():
                rest = [by_name.get(n) for p, n in have.items() if p != place]
                if not any(_families(r) & _families(gem) for r in rest):
                    tries.append((gem, place, now))
        answer = engine.try_supports(mine, entry["index"], [[{"index": p, "gem": g["id"]}] for g, p, _ in tries], 20.0) if tries else None
        best: dict[str, Row] = {}
        for (gem, place, now), stats in zip(tries, (answer or {}).get("results") or []):
            before = _dps((answer or {}).get("base"))
            if not stats or not before:
                continue
            row = {"kind": "Support gem", "title": gem["name"], "where": skill, "out": now, "place": place, "group": entry["index"], "gem": gem["id"],
                   "dps": round((_dps(stats) / before - 1) * 100, 1), "ehp": 0, "loses": [], "blocked": not _wearable(stats, answer["base"]),
                   "note": " / ".join(gem.get("effects") or [])}
            if row["blocked"]:
                row["loses"] = ["You don't have the attributes or Spirit for this gem"]
            if gem["name"] not in best or row["dps"] - 1000 * row["blocked"] > best[gem["name"]]["dps"] - 1000 * best[gem["name"]]["blocked"]:
                best[gem["name"]] = row
        return {"rows": list(best.values()), "skill": skill, "gives": gives}
    finally:
        engine.shutdown()


def _spare(engine: PobEngine, mine: str, state: Row, stat: str, keep: set[int]) -> list[Row]:
    """The points that cost the least to take off, in the order to take them off. Only ends of paths can go."""
    nodes = {n["id"]: n for n in state["nodes"] if n.get("alloc")}
    base, gone = state["base"], []

    def cost(node: int, new: Row) -> float:
        share = sum(new.get(k, 0) / base[k] for k in (stat, "TotalEHP", "MinionLife") if base.get(k))
        return share - (0.03 if nodes[node]["type"] == "Notable" else 0)

    def harmless(new: Row) -> bool:
        """Damage and survival do not show these, so losing any of them rules a point out."""
        return not _need(base, new) and all(new.get(k, 0) >= base.get(k, 0) - 0.001 for k in ("SpiritUnreserved", "Spirit", "MovementSpeedMod")) and all(
            new.get(k, 0) >= min(base.get(k, 0), 75) for k in ("FireResist", "ColdResist", "LightningResist", "ChaosResist"))

    while len(gone) < MAX_POINTS:
        left = {i for i in nodes if i not in {g["id"] for g in gone}}
        ends = [i for i in left if i not in keep and not nodes[i].get("start") and not nodes[i].get("lock") and not nodes[i].get("mode")
                and not nodes[i].get("granted") and nodes[i]["type"] in ("Normal", "Notable", "Keystone")
                and sum(1 for x in nodes[i].get("links") or [] if x in left) == 1]
        tries = engine.try_tree(mine, [{"add": [], "remove": [*(g["id"] for g in gone), i]} for i in ends], 8.0) if ends else None
        best = max(((i, t) for i, t in zip(ends, tries or []) if t and harmless(t)), default=None, key=lambda x: (cost(*x), -x[0]))
        if not best:
            break
        gone.append({"id": best[0], "name": nodes[best[0]]["name"]})
    return gone


def _points(names: list[str]) -> str:
    seen: dict[str, int] = {}
    for name in names:
        seen[name] = seen.get(name, 0) + 1
    return ", ".join(name + (f" x{n}" if n > 1 else "") for name, n in seen.items())


def _tree(mine: str, theirs: str, measure: Callable[..., Row]) -> Row:
    """Which points you share, and what each big passive of theirs would do for you, walking there included."""
    engine = PobEngine()
    try:
        a, b = engine.tree_state(mine, MAX_POINTS), engine.tree_state(theirs, 1)
        if not a or not b:
            return {"rows": [], "why": "Path of Building could not read both trees."}
        # A point an anoint or an item gives is not a point that was spent
        mine_ids = {n["id"] for n in a["nodes"] if n.get("alloc") and not n.get("start")}
        their_nodes = {n["id"]: n for n in b["nodes"] if n.get("alloc") and not n.get("start")}
        near = {n["id"]: n for n in a["nodes"]}
        came: dict[int, int | None] = {n["id"]: None for n in a["nodes"] if n.get("alloc") and not n.get("mode")}
        steps, queue = {i: 0 for i in came}, deque(came)
        while queue:
            here = queue.popleft()
            for nxt in near[here].get("links") or []:
                if nxt in near and nxt not in steps and steps[here] < MAX_POINTS and not near[nxt].get("alloc"):
                    steps[nxt], came[nxt] = steps[here] + 1, here
                    queue.append(nxt)
        goals = [i for i, n in their_nodes.items() if n["type"] in ("Notable", "Keystone") and i not in mine_ids and steps.get(i)]
        paths = []
        for goal in goals:
            path, at = [], goal
            while at is not None and at not in mine_ids:
                path.append(at)
                at = came[at]
            paths.append(path[::-1])
        stat = next((k for k in ("FullDPS", "CombinedDPS", "MinionDPS") if a["base"].get(k)), "CombinedDPS")
        spare = _spare(engine, mine, a, stat, {came[p[0]] for p in paths} | set(their_nodes)) if paths else []
        # Too few to spare: then the plan needs that many unspent points
        off = [spare[:len(p)] if len(p) <= len(spare) else [] for p in paths]
        results = engine.try_tree(mine, [{"add": [{"id": i, "mode": 0} for i in p], "remove": [g["id"] for g in o]} for p, o in zip(paths, off)], 20.0) if paths else []
        rows = []
        for path, gone, stats in zip(paths, off, results or []):
            if stats:
                node, k = near[path[-1]], len(path)
                rows.append({"kind": "Passive tree", "title": node["name"], "where": f"{k} point{'s' if k > 1 else ''}", "add": path,
                             "in": _points([near[i]["name"] for i in path]), "out": _points([g["name"] for g in gone]) or f"nothing. You need {k} unspent point{'s' if k > 1 else ''} for this", "remove": [g["id"] for g in gone],
                             "note": "; ".join(node.get("stats") or []) + (". They don't use the points to take off either. Read them first: the score only counts damage and EHP." if gone else "."),
                             **_tested(measure, a["base"], stats, stat, 999)})
        return {"rows": rows, "spare": spare, "keep": sorted(mine_ids & set(their_nodes)), "drop": sorted(mine_ids - set(their_nodes)), "add": sorted(set(their_nodes) - mine_ids),
                "words": {str(i): [n["name"], *(n.get("stats") or [])] for i, n in their_nodes.items() if i not in mine_ids}}
    finally:
        engine.shutdown()


def _swap_gem(xml: str, row: Row) -> str | None:
    root = ET.fromstring(xml)
    skills = root.find("Skills")
    if skills is None:
        return None
    sets = skills.findall("SkillSet")
    holder = next((s for s in sets if s.get("id") == skills.get("activeSkillSet")), sets[0] if sets else skills)
    groups = holder.findall("Skill")
    if row["group"] > len(groups):
        return None
    gems = groups[row["group"] - 1].findall("Gem")
    if row["place"] > len(gems) or gems[row["place"] - 1].get("nameSpec") != row["out"]:
        return None
    gem = gems[row["place"] - 1]
    for key in ("skillId", "variantId"):
        gem.attrib.pop(key, None)
    gem.attrib.update(nameSpec=row["title"], gemId=row["gem"], level="1", quality="0")
    return ET.tostring(root, encoding="unicode")


def _together(mine: str, rows: list[Row], spare: list[Row], worth: Callable[[Row], float], measure: Callable[..., Row]) -> Row | None:
    """The best changes on top of each other, measured again after each. One that stops helping is left out."""
    engine = PobEngine()
    try:
        start = engine.audit_items(mine)
        if not start:
            return None
        first, stat, xml, now, used, took = start["base"], str(start.get("dps_stat") or "CombinedDPS"), mine, start["base"], set(), []
        points = 0
        for row in sorted((r for r in rows if not r["blocked"] and worth(r) >= 1), key=worth, reverse=True)[:12]:
            place = ("tree", row["title"]) if "add" in row else ("gem", row["place"]) if "gem" in row else ("slot", row["slot"])
            if place in used or len(took) == 6 or "add" in row and points + len(row["add"]) > len(spare):
                continue
            out = row["out"]
            if "add" in row:
                off = spare[points:points + len(row["add"])]
                out = _points([g["name"] for g in off])
                done = engine.apply_tree(xml, [{"id": i, "mode": 0} for i in row["add"]], [g["id"] for g in off], [])
                new = (done or {}).get("xml")
            elif "gem" in row:
                new = _swap_gem(xml, row)
            else:
                new = (engine.equip_item(xml, row["text"], row["slot"]) or {}).get("xml")
            stats = (engine.audit_items(new) or {}).get("base") if new else None
            if not stats or _need(first, stats) or worth(measure(now, stats, stat)) < 1:
                continue
            xml, now = new, stats
            points += len(row.get("add") or [])
            used.add(place)
            took.append({"title": row["title"], "where": "Passive tree" if "add" in row else row["where"], "in": row.get("in"), "out": out})
        return {"steps": took, **measure(first, now, stat)} if len(took) > 1 else None
    finally:
        engine.shutdown()


def _spec(root: ET.Element) -> tuple[ET.Element, int] | None:
    """The passive tree a build uses, and its place in <Tree>."""
    tree = root.find("Tree")
    specs = tree.findall("Spec") if tree is not None else []
    if not specs:
        return None
    at = int(tree.get("activeSpec") or 1) - 1
    spec = specs[at if 0 <= at < len(specs) else 0]
    return spec, list(tree).index(spec)


def with_tree(build: str, other: str) -> tuple[str, int] | None:
    """``build`` with the whole passive tree of ``other`` and its own gear and jewels, and how many of its jewels found no socket there."""
    root, their_root = ET.fromstring(build), ET.fromstring(other)
    here, there = _spec(root), _spec(their_root)
    if not here or not there:
        return None
    (old, at), (new, _) = here, there
    taken = set((new.get("nodes") or "").split(","))
    mine = {s.get("nodeId"): s.get("itemId") for s in old.iter("Socket") if s.get("itemId") not in (None, "", "0") and s.get("nodeId") in set((old.get("nodes") or "").split(","))}
    open_nodes = [s.get("nodeId") for s in new.iter("Socket") if s.get("nodeId") in taken]
    open_nodes += [n for n in mine if n in taken and n not in open_nodes]
    placed = {n: i for n, i in mine.items() if n in open_nodes}
    left = [i for n, i in mine.items() if n not in placed]
    for node in open_nodes:
        if node not in placed and left:
            placed[node] = left.pop(0)
    sockets = new.find("Sockets")
    if sockets is None:
        sockets = ET.SubElement(new, "Sockets")
    for s in list(sockets):
        sockets.remove(s)
    for node, item in placed.items():
        ET.SubElement(sockets, "Socket", {"nodeId": node, "itemId": item})
    tree = root.find("Tree")
    tree.remove(old)
    tree.insert(at, new)
    return ET.tostring(root, encoding="unicode"), len(left)


def whole_tree(mine: str, theirs: str, level: int, worth: Callable[[Row], float], measure: Callable[..., Row]) -> Row:
    """Is their lead the tree or the gear? Their whole tree with this player's gear, the other way round, and the one or two items that suit that tree."""
    mixed, turned = with_tree(mine, theirs), with_tree(theirs, mine)
    my_worn, my_jewels = worn_items(mine)
    their_worn, their_jewels = worn_items(theirs)
    items = [("Rare gear" if not t.startswith("Rarity: UNIQUE") else "Unique", t) for s, t in their_worn.items() if _name(t) not in {_name(x) for x in my_worn.values()} and "Flask" not in s and "Charm" not in s]
    items += [("Jewel", t) for t in their_jewels if t not in my_jewels]

    def audit(xml: str) -> Row:
        engine = PobEngine()
        try:
            return engine.audit_items(xml) or {}
        finally:
            engine.shutdown()

    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(audit, x) for x in (mine, theirs, *((mixed[0], turned[0]) if mixed and turned else ()))]
        tree = pool.submit(_tree, mine, theirs, measure)
        gear = pool.submit(_gear, mixed[0], items, level, measure) if mixed else None
        audits = [j.result() for j in jobs]
        out: Row = {"mine": audits[0], "theirs": audits[1], "tree": tree.result(), "whole": None}
        rows = gear.result() if gear else []
    if len(audits) < 4 or not all(a.get("base") for a in audits):
        return out
    stat = str(audits[0].get("dps_stat") or "CombinedDPS")
    base = audits[0]["base"]
    out["whole"] = {**_tested(measure, base, audits[2]["base"], stat, level), "homeless": mixed[1], "items": [], "with_items": None}
    out["theirs_with_mine"] = audits[3]["base"]
    # The best one or two of their items on top of that tree, worn together
    engine, now, used = PobEngine(), mixed[0], set()
    try:
        for row in sorted((r for r in rows if not r["blocked"] and worth(r) >= 3), key=worth, reverse=True):
            if row["slot"] in used or len(used) == 2:
                continue
            done = engine.equip_item(now, row["text"], row["slot"]) or {}
            if done.get("xml") and done.get("stats"):
                now = done["xml"]
                used.add(row["slot"])
                out["whole"]["items"].append({k: row[k] for k in ("kind", "title", "slot", "out")})
        if used:
            end = (engine.audit_items(now) or {}).get("base")
            if end:
                out["whole"]["with_items"] = _tested(measure, base, end, stat, level)
    finally:
        engine.shutdown()
    return out


def learn(mine: str, theirs: str, level: int, worth: Callable[[Row], float], measure: Callable[..., Row]) -> Row:
    my_worn, my_jewels = worn_items(mine)
    their_worn, their_jewels = worn_items(theirs)
    gear = [("Rare gear" if not re.match(r"Rarity: UNIQUE", t) else "Unique", t) for s, t in their_worn.items() if t not in my_worn.values() and "Flask" not in s and "Charm" not in s]
    jewels = [("Jewel", t) for t in their_jewels if t not in my_jewels]
    oil, amulet = _anoint(their_worn.get("Amulet", "")), my_worn.get("Amulet", "")
    now = _anoint(amulet)
    oiled = with_anoint(amulet, oil) if oil and amulet and oil != now else None

    def audit(xml: str) -> Row:
        engine = PobEngine()
        try:
            return engine.audit_items(xml) or {}
        finally:
            engine.shutdown()

    with ThreadPoolExecutor(4) as pool:  # each one runs its own Path of Building
        jobs = [pool.submit(audit, mine), pool.submit(audit, theirs), pool.submit(_supports, mine, theirs), pool.submit(_tree, mine, theirs, measure),
                pool.submit(_gear, mine, gear, level, measure), pool.submit(_gear, mine, jewels + ([("Anoint", oiled)] if oiled else []), level, measure)]
        my_audit, their_audit, gems, tree, gear_rows, more_rows = (j.result() for j in jobs)
    for row in more_rows:
        if row["kind"] == "Anoint":
            row.update(title=f"Anoint {oil}", out=f"the anoint {now}" if now else "nothing: your amulet has no anoint")
    rows = gear_rows + more_rows + gems["rows"] + tree["rows"]
    base, stat = their_audit.get("base") or {}, str(their_audit.get("dps_stat") or "CombinedDPS")
    gives = list(gems.get("gives") or [])
    for item in their_audit.get("slots") or []:
        left = (item.get("without") or {}).get(stat)
        if left and base.get(stat):
            gives.append({"name": str(item.get("name") or item.get("slot")), "kind": str(item.get("slot") or "Gear"), "dps": round((base[stat] / left - 1) * 100, 1)})
    return {
        "mine": my_audit, "theirs": their_audit, "rows": rows, "skill": gems.get("skill"), "skill_note": gems.get("why"),
        "gives": sorted((g for g in gives if g["dps"] >= 2), key=lambda g: -g["dps"])[:8],
        "tree": {k: tree.get(k) for k in ("keep", "drop", "add", "words")} if tree.get("add") is not None else None,
        "together": _together(mine, rows, tree.get("spare") or [], worth, measure),
    }


def where_to_put(mine: str, gems: list[str]) -> list[str]:
    """For each support gem: the socket of the main skill it is best in, and what comes out. Tested, not guessed."""
    engine, said = PobEngine(), []
    try:
        details = engine.skill_details(mine) or []
        main = _entry(details, "")
        book = load_gems() or []
        by_name = {g["name"]: g for g in book if g.get("support")}
        if not main:
            return []
        entry, skill = main
        active = next((g for g in book if g["name"] == skill and not g.get("support")), None)
        have = {i: g["name"] for i, g in enumerate(entry["gems"], 1) if g.get("support")}
        for name in gems:
            gem = by_name.get(name)
            if not gem or not active:
                continue
            if name in have.values():
                said.append(f"{name} is already in {skill}.")
                continue
            if needs_minion(gem) and not _has_minion(details, book):
                said.append(f"{name} would do nothing: it needs a minion with enough life to drain, and this build has none. Leave it out.")
                continue
            if not can_support(gem, active):
                said.append(f"{name} does not work with {skill}, so there is no place for it there.")
                continue
            # Two gems of one family can't sit in one skill: then only that gem's own place is left
            clash = [p for p, n in have.items() if _families(by_name.get(n)) & _families(gem)]
            places = clash if len(clash) == 1 else [] if clash else list(have)
            answer = engine.try_supports(mine, entry["index"], [[{"index": p, "gem": gem["id"]}] for p in places], 12.0) if places else None
            before = _dps((answer or {}).get("base"))
            tries = [(round((_dps(s) / before - 1) * 100, 1), have[p], _wearable(s, answer["base"])) for p, s in zip(places, (answer or {}).get("results") or []) if s and before]
            can = sorted((t for t in tries if t[2]), reverse=True)
            if not tries:
                said.append(f"{name} could not be tested in {skill}.")
            elif not can:
                said.append(f"{name} in {skill}: you don't have the attributes or Spirit for it.")
            else:
                gain, out, _ = can[0]
                said.append(f"PUT IN {name}, TAKE OUT {out}, in {skill}: damage {gain:+}%."
                            + (" That is worse than now, so it is better to leave it out." if gain < 0 else " That changes no damage." if gain == 0 else "")
                            + ("" if len(can) < 2 else " Worse choices: " + ", ".join(f"take out {o}: {g:+}%" for g, o, _ in can[1:]) + "."))
        return said
    finally:
        engine.shutdown()


def try_uniques(mine: str, uniques: list[tuple[str, str]], measure: Callable[..., Row], level: int) -> list[str]:
    said = []
    for row in _gear(mine, [("Unique", text) for _, text in uniques], level, measure):
        lost = f" You lose: {', '.join(row['loses'])}." if row["loses"] else ""
        said.append(f"PUT IN {row['title']} ({row['where']}), TAKE OUT {row['out']}: damage {row['dps']:+}%, EHP {row['ehp']:+}%, with middle rolls.{lost}")
    return said


def attribute_help(mine: str, name: str) -> list[str]:
    """How much of an attribute the build has and needs, and the nearest points that give more."""
    key = {"strength": "Str", "dexterity": "Dex", "intelligence": "Int"}[name.lower()]
    engine = PobEngine()
    try:
        state = engine.tree_state(mine, 3)
        if not state:
            return []
        have, need = round(state["base"].get(key, 0)), round(state["base"].get("Req" + key, 0))
        near = {n["id"]: n for n in state["nodes"]}
        taken = {i for i, n in near.items() if n.get("alloc") and not n.get("mode")}
        plain = [i for i, n in near.items() if n.get("attribute") and not n.get("alloc") and taken & set(n.get("links") or [])]
        more = []
        said = [f"{name.capitalize()}: the build has {have}, and its gear and gems need {need}." + (f" It is {need - have} short." if need > have else " That is enough to use everything it wears.")]
        if plain:
            more.append(f"take an Attribute passive point next to the tree (there are {len(plain)}) and choose {name.capitalize()}, +5 each")
        big = [f"{n['name']} ({'; '.join(n['stats'])})" for n in near.values() if not n.get("alloc") and n["type"] == "Notable" and any(f"to {name.capitalize()}" in s or f"and {name.capitalize()}" in s for s in n.get("stats") or [])]
        if big:
            more.append("take a notable within 3 points: " + "; ".join(big[:3]))
        more.append(f"wear rare gear with \"+ to {name.capitalize()}\"")
        said.append(f"HOW TO GET MORE {name.upper()} (always tell the player this): " + ". Or ".join(more) + ".")
        return said
    finally:
        engine.shutdown()
