"""Measure every unique for every class and level step in Path of Building; writes data/leveling.json.

Run from backend/ after a big game update: python -m scripts.make_leveling
"""
from __future__ import annotations

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from xml.sax.saxutils import escape

from app import anvil, know, treemap
from app.bases import base_of, bases, level_needed
from app.leveling import DATA_FILE, RARES_FROM, SETUPS, STEPS, beside, gem_level, tested_skill, unlock, weapons_at
from app.leveling_fast import KIT, STAGES
from app.pob_engine import PobEngine, installed_pob2_stamp
from app.pob_gems import can_support, load_gems
from app.support_advice import _dps, _families, _is_conditional, usable_supports

KIND = {"Helmet": "Helmet", "Body Armour": "Body", "Gloves": "Gloves", "Boots": "Boots", "Amulet": "Amulet", "Ring": "Ring", "Belt": "Belt",
        "Focus": "Off hand", "Quiver": "Off hand", "Buckler": "Off hand", "Targe": "Off hand", "Crest Shield": "Off hand", "Tower Shield": "Off hand"}
WHERE = {"Weapon": "Weapon 1", "Off hand": "Weapon 2", "Body": "Body Armour", "Ring": "Ring 1"}
SUB = {"str": "Armour", "dex": "Evasion", "int": "Energy Shield"}
WORD = {"str": "Strength", "dex": "Dexterity", "int": "Intelligence"}
CLASS_ID = {c["name"]: c["integerId"] for c in treemap._tree()[1]["classes"]}
CASTER = ("Wand", "Staff", "Sceptre")
SOCKETS = 5  # a Perfect Jeweller's Orb
# More damage on paper, worse in play: they cost energy shield or a lot of Spirit, need a strong minion to spend, or halve the hit
AVOID = {"Derange", "Hulking Minions", "Minion Pact I", "Minion Pact II", "Streamlined Rounds",
         "Fiery Death"}  # Fiery Death: Path of Building counts the explosion of a dead enemy as damage you always do
# When nothing adds damage any more: supports that help in another way, the most useful first
USEFUL = {
    "Raging Cry": "gives Rage", "Heightened Curse": "stronger curse", "Hex Bloom": "spreads the curse", "Focused Curse": "lands faster", "Danse Macabre": "stronger, if you have two skeletons or more",
    "Eternal Mark": "the first use does not spend the mark", "Charged Mark": "leaves shocked ground", "Rearm II": "35% chance the trap resets itself", "Minion Mastery": "+1 minion level", "Fire Mastery": "+1 skill level", "Cold Mastery": "+1 skill level", "Lightning Mastery": "+1 skill level", "Chaos Mastery": "+1 skill level",
    "Rapid Attacks II": "faster", "Rapid Casting II": "faster", "Cooldown Recovery II": "ready again sooner", "Skitterbots": "the trap runs at enemies", "Magnified Area II": "bigger area",
    "Chain III": "hits 2 more enemies", "Fork": "hits more enemies", "Efficiency II": "costs less mana", "Mobility": "walk faster while using it", "Prolonged Duration II": "lasts longer", "Loyalty": "your beast takes some of your damage",
}
# Slower in play: a long cooldown, slower feet or a smaller area
SLOW = re.compile(r"have a Cooldown of|more Movement Speed penalty|less (Magnitude of )?Area of Effect", re.I)


def plain(kind: str, sub: str | None, level: int, grants: str = "", mods: tuple[str, ...] = ()) -> str:
    """An ordinary item: the newest base of its kind for this level."""
    fits = [b for b in bases().values() if b["type"] == kind and not b["hidden"] and b["level"] <= level and (sub is None or b["sub"] == sub)
            and (not grants or grants in b["text"])]
    if not fits:
        return ""
    best = max(fits, key=lambda b: b["level"])
    implicit = re.search(r'\n\timplicit = "([^"]+)"', best["text"])
    own = implicit[1].split("\\n") if implicit else []
    return "\n".join([f"Rarity: {'RARE' if mods else 'NORMAL'}", *(["Ordinary Item"] if mods else []), best["name"], f"Implicits: {len(own)}", *own, *mods])


def rares(caster: bool, level: int) -> dict[str, tuple[str, ...]]:
    """Example rares for level 60 and up: decent, not perfect. They are examples, not real items."""
    life = "+80 to maximum Life" if level >= 70 else "+65 to maximum Life"
    res = ("+30% to Fire Resistance", "+30% to Lightning Resistance")
    return {
        "Weapon": ("80% increased Spell Damage", "+2 to Level of all Spell Skills", "15% increased Cast Speed") if caster
        else ("110% increased Physical Damage", "Adds 15 to 25 Physical Damage", "13% increased Attack Speed"),
        "Helmet": (life, *res, "50% increased Armour, Evasion and Energy Shield"), "Body": (life, *res, "80% increased Armour, Evasion and Energy Shield"),
        "Gloves": (life, *res, *(() if caster else ("10% increased Attack Speed",))), "Boots": (life, *res, "30% increased Movement Speed"),
        "Amulet": (life, res[0], "+2 to Level of all Spell Skills" if caster else "+2 to Level of all Melee Skills", "25% increased Damage"),
        "Ring": (life, *res, *(() if caster else ("Adds 8 to 14 Physical Damage to Attacks",))), "Belt": (life, *res),
    }


def build(name: str, setup: dict[str, Any], level: int, supports: list[str], worn: dict[str, str], skill: str = "") -> str:
    """A plain character of this class: no passives picked, the attributes and damage a usual tree has given by then."""
    main = 2.0 if len(setup["stats"]) == 1 else 1.2
    mods = [f"+{round(level * (main if k in setup['stats'] else 0.2))} to {w}" for k, w in WORD.items()] + [f"{level * 2}% increased Damage"]
    # A skill that comes from an item (Firebolt) is only found by its id: by name alone Path of Building tests a bare-handed hit
    ids = {g["name"]: g["id"] for g in reversed(load_gems())}
    gems = "".join(f'<Gem nameSpec="{escape(n)}" gemId="{escape(ids.get(n, ""))}" level="{lv}" quality="0" enabled="true" enableGlobal1="true" enableGlobal2="true" count="1"/>'
                   for n, lv in [(skill or tested_skill(setup, level), gem_level(level)), *((s, 1) for s in supports)])
    worn = {k: v for k, v in worn.items() if v}
    items = "".join(f'<Item id="{i}">{escape(t)}</Item>' for i, t in enumerate(worn.values(), 1))
    slots = "".join(f'<Slot name="{WHERE.get(k, k)}" itemId="{i}"/>' for i, k in enumerate(worn, 1))
    return (f'<?xml version="1.0" encoding="UTF-8"?><PathOfBuilding2><Build level="{level}" targetVersion="0_1" className="{name}" ascendClassName="None" mainSocketGroup="1" viewMode="ITEMS"/>'
            f'<Tree activeSpec="1"><Spec title="x" treeVersion="1_0" classInternalId="{CLASS_ID[name]}" ascendClassId="0" nodes=""/></Tree><Skills activeSkillSet="1"><SkillSet id="1"><Skill enabled="true" mainActiveSkill="1">{gems}</Skill></SkillSet></Skills>'
            f'<Items activeItemSet="1">{items}<ItemSet id="1" useSecondWeaponSet="false">{slots}</ItemSet></Items>'
            f'<Config activeConfigSet="1"><ConfigSet id="1" title="Default"><Input name="enemyIsBoss" string="None"/><Input name="customMods" string="{chr(10).join(mods)}"/></ConfigSet></Config></PathOfBuilding2>')


def speed(text: str, level: int) -> tuple[float, float]:
    """(movement speed, experience) an item always gives, in percent."""
    move = xp = 0.0
    for line in know._unique(text).split(";") if text.startswith("Rarity: UNIQUE") else text.splitlines():
        got = re.search(r"\(?(-?\d+)(?:-(\d+))?\)?% (increased|reduced) (Movement Speed|Experience gain)\s*$", line.strip())
        if got:
            value = (int(got[1]) + int(got[2] or got[1])) / 2 * (1 if got[3] == "increased" else -1)
            move, xp = (move + value, xp) if got[4] == "Movement Speed" else (move, xp + value)
        if "1% reduced Experience gained per 5 Player levels" in line:
            xp -= level // 5
    return move, xp


def _damage(stats: dict[str, Any] | None) -> float:
    """Damage a second. Skills that only burn, like Incinerate, have it in another number."""
    return _dps(stats) or float((stats or {}).get("TotalDotDPS") or 0)


def score(base: dict[str, Any], new: dict[str, Any], text: str, level: int) -> dict[str, float]:
    dps = (_dps(new) / _dps(base) - 1) * 100 if _dps(base) else 0.0
    ehp = (new.get("TotalEHP", 0) / base["TotalEHP"] - 1) * 100 if base.get("TotalEHP") else 0.0
    move, xp = speed(text, level)
    return {"dps": round(dps), "ehp": round(ehp), "move": round(move), "xp": round(xp),
            "score": round(min(dps, 400) + 0.35 * max(-60, min(ehp, 80)) + 1.5 * (move + xp), 1)}


def fits(stats: dict[str, Any], base: dict[str, Any]) -> bool:
    """Whoever can wear the ordinary gear can wear this too: the test character has no passives, so it can be a few points short."""
    return all(stats.get("Req" + k, 0) <= max(stats.get(k, 0), base.get("Req" + k, 0)) for k in ("Str", "Dex", "Int")) and stats.get("SpiritUnreserved", 0) >= 0


# Path of Building has no number for these, so their supports are picked from the gem texts
BY_TEXT = {
    "Herald of Ash": {"Searing Flame III": "much stronger burn", "Magnified Area II": "bigger explosion", "Fire Mastery": "+1 skill level", "Eternal Flame II": "burns twice as long", "Ignite III": "burns faster"},
    "Herald of Thunder": {"Lightning Attunement": "more lightning damage", "Elemental Armament II": "more lightning damage", "Lightning Mastery": "+1 skill level", "Chaos Attunement": "adds chaos damage", "Magnified Area II": "bigger bolts"},
    "Herald of Ice": {"Cold Attunement": "more cold damage", "Elemental Armament II": "more cold damage", "Cold Mastery": "+1 skill level", "Chaos Attunement": "adds chaos damage"},
    "Herald of Blood": {"Magnified Area II": "bigger explosion", "Brutality II": "more physical damage", "Execute III": "more damage to enemies on low life", "Culling Strike II": "kills enemies that are nearly dead", "Close Combat II": "more damage up close"},
    "Rolling Slam": {"Brutality II": "more physical damage", "Fist of War III": "a much stronger hit every 10 seconds", "Rapid Attacks II": "faster", "Magnified Area II": "bigger area", "Heft": "higher top damage"},
    "Shockwave Totem": {"Urgent Totems II": "placed much faster", "Hardy Totems II": "the totem lives longer", "Heavy Swing": "hits harder", "Prolonged Duration II": "lasts longer", "Efficiency II": "costs less mana"},
}


def allowed(support: dict[str, Any], skill: dict[str, Any]) -> bool:
    """Fits the skill and is worth having. Pure Brutality removes the fire, cold, lightning and poison a good weapon adds, so only physical spells get it."""
    effects = " ".join(support.get("effects") or [])
    if not can_support(support, skill) or SLOW.search(effects) or support["name"] in AVOID or re.search(r"Additional Reservation|Reservation Multiplier", effects):
        return False
    return support["name"] != "Pure Brutality" or ("Spell" in skill["types"] and "Physical" in skill["tags"])


def newest(guide: str, gems: dict[str, dict[str, Any]], skill: dict[str, Any]) -> str:
    """The strongest version of a support the guide names: Magnified Area I becomes II."""
    same = [g for g in usable_supports(list(gems.values()), 5) if re.sub(r" [IV]+$", "", g["name"]) == re.sub(r" [IV]+$", "", guide) and allowed(g, skill)]
    return max(same, key=lambda g: g.get("tier") or 0)["name"] if same else guide


def best_supports(engine: PobEngine, name: str, setup: dict[str, Any], level: int, worn: dict[str, str], use: str = "") -> tuple[list[dict[str, Any]], float]:
    """Five supports for one skill, any support level: the orb and the gems can be bought, and the game data names no character level for them."""
    gems = {g["name"]: g for g in reversed(load_gems())}
    use = use or tested_skill(setup, level)
    skill = gems[use]
    named = KIT.get(use) or (setup["helps"] if use == tested_skill(setup, level) else [])
    chosen = [newest(n, gems, skill) for n in named if can_support(gems[n], skill)][:SOCKETS]
    guide, dps, why = set(chosen), 0.0, {}
    good = [g for g in usable_supports(load_gems(), 5) if allowed(g, skill)]
    useful = BY_TEXT.get(use, USEFUL)
    order = list(useful)
    while len(chosen) < SOCKETS:
        taken = set().union(*(_families(gems[c]) for c in chosen)) if chosen else set()
        left = [g for g in good if g["name"] not in chosen and not _families(g) & taken and (not _is_conditional(g) or g["name"] in useful)]
        answer = engine.try_supports(build(name, setup, level, chosen, worn, use), 1, [[{"index": len(chosen) + 2, "gem": g["id"]}] for g in left], 60) if left else None
        dps = _damage((answer or {}).get("base"))
        gains = [(_damage(r), g["name"]) for r, g in zip((answer or {}).get("results") or [], left) if r and not _is_conditional(g)]
        if dps and gains and max(gains)[0] > dps * 1.001:
            dps, pick = max(gains)
        else:
            after = dict(zip((g["name"] for g in left), (answer or {}).get("results") or [None] * len(left)))
            helps = [n for n in after if n in useful and (not dps or _damage(after[n]) >= dps * 0.99)]
            if not helps:
                break
            pick = min(helps, key=order.index)
            why[pick] = useful[pick]
        chosen.append(pick)
    return [{"name": n, "level": gems[n].get("tier") or 1, "guide": n in guide, "why": why.get(n, "")} for n in chosen], dps


def measure(name: str) -> tuple[str, dict[str, Any]]:
    setup, engine, out = SETUPS[name], PobEngine(), {}
    caster = setup["weapons"][0] in CASTER
    grants = setup.get("grants", "")
    sub = "/".join(SUB[s] for s in setup["stats"])
    uniques = [(n, t, bases()[base_of(t)], level_needed(t)) for n, t in anvil._uniques()]
    try:
        for level in STEPS:
            kinds = weapons_at(setup, level)
            weapon_mods = ("40% increased Spell Damage",) if caster else ("50% increased Physical Damage",)
            worn = {"Weapon": plain(kinds[0], None, level, grants, weapon_mods)}
            for kind in ("Helmet", "Body Armour", "Gloves", "Boots"):
                worn[KIND[kind]] = plain(kind, sub, level) or plain(kind, SUB[setup["stats"][0]], level)
            supports, _ = best_supports(engine, name, setup, level, worn)
            names = [s["name"] for s in supports]
            until = STEPS[STEPS.index(level) + 1] - 1 if level < STEPS[-1] else level
            others = {n: best_supports(engine, name, setup, max(level, unlock(n)), worn, n)[0] for n, _role, _why in beside(setup, level, until)}
            slots: dict[str, list[dict[str, Any]]] = {}

            def trial(slot: str, text: str) -> dict[str, float] | None:
                got = engine.compare_item(xml, text)
                for row in (got or {}).get("slots") or []:
                    if row.get("slot") == WHERE.get(slot, slot) and row.get("stats") and fits(row["stats"], got["base"]):
                        return score(got["base"], row["stats"], text, level)
                return None

            for wave in (("Weapon",), ("Off hand",), ("Helmet", "Body", "Gloves", "Boots", "Amulet", "Ring", "Belt")):
                xml = build(name, setup, level, names, worn)
                for n, text, base, need in uniques:
                    slot = "Weapon" if base["type"] in kinds else KIND.get(base["type"])
                    if slot not in wave or need > level or (slot == "Weapon" and grants and grants not in base["text"] + text):
                        continue
                    row = trial(slot, text)
                    if row and row["score"] > 3 and row["dps"] > -8:
                        slots.setdefault(slot, []).append({"name": n, "need": need, **row})
                for slot in wave:
                    slots[slot] = sorted(slots.get(slot, []), key=lambda r: -r["score"])[:20]
                if wave[0] == "Weapon" and slots["Weapon"] and slots["Weapon"][0]["dps"] > 0:
                    worn["Weapon"] = dict((u[0], u[1]) for u in uniques)[slots["Weapon"][0]["name"]]
            out[str(level)] = {"supports": supports, "others": others, "slots": {k: v for k, v in slots.items() if v}}
            if level >= RARES_FROM:
                found = {}
                plain_weapon = {**worn, "Weapon": plain(kinds[0], None, level, grants, weapon_mods)}
                for slot, mods in rares(caster, level).items():
                    kind = {"Weapon": kinds[0], "Body": "Body Armour"}.get(slot, slot)
                    text = plain(kind, None if slot in ("Weapon", "Amulet", "Ring", "Belt") else sub, level, grants if slot == "Weapon" else "", mods)
                    xml = build(name, setup, level, names, plain_weapon if slot == "Weapon" else worn)
                    row = trial(slot, text) if text else None
                    if row:
                        found[slot] = row["score"]
                out[str(level)]["rares"] = found
        return name, out
    finally:
        engine.shutdown()


def measure_stage(key: str) -> tuple[str, dict[str, Any]]:
    """A fixed stage: five supports for every skill, what the main skill does, and the attributes the set needs."""
    stage, engine, texts, level = STAGES[key], PobEngine(), dict(anvil._uniques()), STAGES[key]["level"]
    name = "Warrior" if key.startswith("titan") else "Witch"
    setup = SETUPS[name]
    worn: dict[str, str] = {}
    for slot, unique, _why in stage["gear"]:
        if unique and level_needed(texts[unique]) <= stage.get("until", level) and slot not in worn:
            worn[slot] = texts[unique]
    for slot, (kind, mods) in stage.get("rare", {}).items():
        worn[slot] = plain(kind, None, level, "", mods)
    try:
        skills, needs, main = {}, {"Str": 0, "Dex": 0, "Int": 0}, 0.0
        for n, role, _why in stage["skills"]:
            at = max(level, unlock(n))
            skills[n], dps = best_supports(engine, name, setup, at, worn, n)
            base = (engine.try_supports(build(name, setup, at, [s["name"] for s in skills[n]], worn, n), 1, [], 60) or {}).get("base") or {}
            needs = {k: max(v, round(base.get("Req" + k, 0))) for k, v in needs.items()}
            main = dps if role == "main" else main
        return key, {"skills": skills, "needs": needs, "dps": round(main)}
    finally:
        engine.shutdown()


def main() -> None:
    """No names: every class and every stage. "stages" alone: only the stages."""
    started, wanted = time.time(), sys.argv[1:] or [*SETUPS, "stages"]
    old = json.loads(DATA_FILE.read_text(encoding="utf-8")) if DATA_FILE.is_file() else {}
    with ThreadPoolExecutor(5) as pool:
        classes = dict(pool.map(measure, [w for w in wanted if w != "stages"]))
        stages = dict(pool.map(measure_stage, STAGES)) if "stages" in wanted else old.get("stages", {})
    done = {"stamp": str(installed_pob2_stamp()).split("|", 1)[-1], "classes": {**old.get("classes", {}), **classes}, "stages": stages}
    DATA_FILE.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(classes)} classes, {len(stages)} stages in {time.time() - started:.0f} seconds")


if __name__ == "__main__":
    main()
