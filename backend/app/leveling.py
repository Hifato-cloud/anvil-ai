"""Leveling to 80: a fast setup for each class, and the best uniques at each step.

The skills come from guides, each with its link. The gear and the other supports were measured in Path of
Building by scripts/make_leveling.py, which writes data/leveling.json. Prices are looked up when the page opens.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app import know, prices
from app.bases import base_of
from app.pob_gems import load_gems

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "leveling.json"
# What gives a skill its support sockets: every skill here is set up with five
ORBS = (("Perfect Jeweller's Orb", 5), ("Greater Jeweller's Orb", 4))
STEPS = (1, 10, 20, 30, 40, 50, 60, 70, 80)
RARES_FROM = 60  # from here a good rare is measured next to the uniques
# The lowest character level of each skill gem level, from Path of Building
GEM_LEVELS = (1, 3, 6, 10, 14, 18, 22, 26, 31, 36, 41, 46, 52, 58, 64, 66, 72, 78, 84, 90)
RELAY = {"name": "Raid Relay, leveling builds", "url": "https://raidrelay.com/poe-2-leveling-builds", "date": "30 Dec 2026"}
LAGO = {"name": "LagoFast, best leveling uniques", "url": "https://www.lagofast.com/en/blog/path-of-exile-2-best-leveling-uniques/", "date": "25 Dec 2026"}
MAXROLL = {"name": "Maxroll, spellcaster leveling with uniques", "url": "https://maxroll.gg/poe2/build-guides/spellcaster-twink-leveling-build-guide", "date": "28 Dec 2026"}

# main: [first level, the skill that does the damage]. also: what goes next to it. helps: supports the guide names.
SETUPS: dict[str, dict[str, Any]] = {
    "Warrior": {"stats": ("str",), "weapons": ("Two Hand Mace", "One Hand Mace"), "title": "Rolling Slam, then Sunder", "guides": [RELAY, LAGO],
                "main": [(1, "Rolling Slam"), (31, "Sunder")], "helps": [], "measured_with": {"Rolling Slam": "Boneshatter"},
                "also": [("Boneshatter", "Finish enemies that are ready to be stunned"), ("Infernal Cry", "Shout before a big hit"), ("Herald of Ash", "Leave it on"), ("Leap Slam", "Jump between packs")]},
    "Duelist": {"stats": ("str", "dex"), "weapons": ("Two Hand Sword",), "title": "Bloodied Blade, then Eviscerate", "guides": [RELAY],
                "main": [(1, "Bloodied Blade"), (41, "Eviscerate")], "helps": [],
                "also": [("Charged Slash", "Clears packs with lightning"), ("Infernal Cry", "Shout before a big hit"), ("Herald of Ash", "Leave it on"), ("Earthrend", "Builds the Frenzy Charges Eviscerate uses, with Frenzied Riposte in it")]},
    "Mercenary": {"stats": ("str", "dex"), "weapons": ("Crossbow",), "title": "Fragmentation Rounds, then Galvanic Rounds", "guides": [RELAY],
                  "main": [(1, "Fragmentation Rounds"), (14, "Galvanic Rounds")], "helps": [],
                  "also": [("Permafrost Bolts", "Freeze first, then hit with Fragmentation Rounds"), ("Explosive Shot", "Area damage for big packs"), ("Stormblast Bolts", "Set these on bosses, then set them off with Galvanic Rounds")]},
    "Ranger": {"stats": ("dex",), "weapons": ("Bow",), "title": "Lightning Arrow, then Ice Shot", "guides": [LAGO, RELAY],
               "main": [(1, "Lightning Arrow"), (14, "Ice Shot")], "helps": [],
               "also": [("Lightning Rod", "Put rods down first: Lightning Arrow chains to them"), ("Lightning Arrow", "Keep it for big packs"), ("Herald of Thunder", "Leave it on")]},
    "Huntress": {"stats": ("dex",), "weapons": ("Spear",), "title": "Twister, then Lightning Spear", "guides": [RELAY, LAGO],
                 "main": [(1, "Twister"), (6, "Lightning Spear")], "helps": [],
                 "also": [("Whirling Slash", "Make a whirlwind, then throw Twister into it"), ("Twister", "Throw it into the whirlwind for big packs"), ("Tame Beast", "Catch a beast to fight for you")],
                 "note": "Path of Building cannot count what a whirlwind adds to Twister, so Twister can be better in the game than my numbers say."},
    "Witch": {"stats": ("int",), "weapons": ("Wand", "Staff", "Sceptre"), "title": "Contagion and Essence Drain, with minions in front", "guides": [RELAY],
              "main": [(1, "Unearth"), (6, "Essence Drain")], "helps": ["Swift Affliction I"],
              "also": [("Contagion", "Cast it first: Essence Drain spreads it through the pack"), ("Skeletal Sniper", "Minions that shoot for you"), ("Ravenous Swarm", "Leave it on"), ("Pain Offering", "Makes your minions faster and stronger"), ("Elemental Weakness", "Curse for bosses")]},
    "Sorceress": {"stats": ("int",), "weapons": ("Staff",), "grants": "Firebolt", "title": "Firebolt from a fire staff", "guides": [MAXROLL, LAGO],
                  "main": [(1, "Firebolt")], "helps": [],
                  "also": [("Flame Wall", "Shoot through it for extra fire damage"), ("Ember Fusillade", "Dusk Vigil casts it for you; or use the gem")],
                  "note": "Firebolt comes from the staff itself, so any staff you use must say \"Grants Skill: Firebolt\". The guide says this is comfortable to about level 60; after that, move to the skill you want for the end game."},
    "Shadow": {"stats": ("dex", "int"), "weapons": ("Trap",), "title": "Freezing Trap, then Fire Trap, then Null Trap", "guides": [RELAY, LAGO],
               "main": [(1, "Freezing Trap"), (14, "Fire Trap"), (41, "Null Trap")], "helps": ["Rearm I", "Magnified Area I"],
               "also": [("Freezing Trap", "Keep it: it freezes enemies so they cannot hit you"), ("Concussive Trap", "Throw it on frozen enemies: the ice explodes"), ("Freezing Mark", "Mark for bosses")],
               "note": "The guides stay on Freezing Trap. Fire Trap and Null Trap are my change: they tested stronger in Path of Building at these levels."},
    "Druid": {"stats": ("str", "int"), "weapons": ("Wand", "Staff", "Sceptre"), "title": "Entangle, then Thrashing Vines", "guides": [RELAY],
              "main": [(1, "Entangle"), (31, "Thrashing Vines")], "helps": ["Brutality I", "Magnified Area I"],
              "also": [("Entangle", "Holds enemies in place"), ("Volcano", "Put it down on bosses"), ("Contagion", "Spreads through packs"), ("Thunderstorm", "The rain makes your plants stronger")]},
    "Monk": {"stats": ("dex", "int"), "weapons": ("Bow",), "title": "Poisonburst Arrow with a bow", "guides": [RELAY],
             "main": [(1, "Poisonburst Arrow")], "helps": ["Escalating Poison"],
             "also": [("Vine Arrow", "Holds enemies in place"), ("Plague Bearer", "Stores your poison, then lets it all out"), ("Toxic Growth", "Drop it on bosses: poison sets it off faster"), ("Gas Arrow", "Big poison cloud"), ("Herald of Plague", "Leave it on")],
             "note": "Yes, a bow on a Monk: this guide rates it the fastest Monk start. It stays the main skill to 80 because it tested stronger than Vine Arrow and Gas Arrow at every level. If you want a quarterstaff, LagoFast levels with Killing Palm and Falling Thunder."},
}
CHEAP = 0.1  # divines: about 30 Exalted Orbs
# Drawbacks the damage and EHP numbers miss, or that spoil a character while leveling
CATCH = re.compile(
    r"^you have no (elemental|lightning|fire|cold|spirit)|^(100|50)% reduced spirit|^cannot (inflict|have energy|use|evade|immobilise)|^deal no |^can't use|^charms cannot"
    r"|^(avatar of fire|blood magic|pain attunement)$|^lose \S+ life (when|per)|^(you )?lose \S+ of maximum \S+( \S+)? per second|less maximum life$|^\S+ reduced maximum life|reduced global armour"
    r"|^-\S+ to (all elemental|fire|cold|lightning) resistances?|^take (\d|physical|\(\d)|\d physical damage taken on minion|life recovery other than|^100% of damage is taken from mana"
    r"|does not affect lightning damage|increased physical damage taken|random curse on you|contributes to magnitude of chill (inflicted )?on you|^life that would be lost|^skills cost divinity|^minions have .*reduced maximum life", re.I)
SLOTS = ("Weapon", "Off hand", "Helmet", "Body", "Gloves", "Boots", "Amulet", "Ring", "Belt")
LOOK_FOR = {
    "Weapon": "the highest damage you can find for its level", "Off hand": "damage first, then life", "Body": "life, armour or evasion or energy shield, resistances",
    "Helmet": "life and resistances", "Gloves": "life, attack or cast speed, resistances", "Boots": "30% movement speed first, then life and resistances",
    "Amulet": "+ levels to your skills, life", "Ring": "added damage, life, resistances", "Belt": "life and resistances",
}


def gem_level(character: int) -> int:
    return sum(1 for need in GEM_LEVELS if need <= character)


@lru_cache(maxsize=1)
def _gems() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for gem in load_gems():
        out.setdefault(gem["name"], gem)
    return out


def unlock(skill: str) -> int:
    """The character level a skill gem can first be used at."""
    tier = int((_gems().get(skill) or {}).get("tier") or 0)
    return GEM_LEVELS[tier - 1] if tier else 1


def main_skill(setup: dict[str, Any], level: int) -> str:
    return [name for first, name in setup["main"] if first <= level][-1]


def tested_skill(setup: dict[str, Any], level: int) -> str:
    """The skill the gear was measured with: Path of Building has no damage for a few skills."""
    skill = main_skill(setup, level)
    return setup.get("measured_with", {}).get(skill, skill)


@lru_cache(maxsize=1)
def measured() -> dict[str, Any]:
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _cost(name: str) -> dict[str, Any]:
    found = prices.find(name)
    return {"div": found["div"], "price": found["words"]} if found else {"div": None, "price": ""}


def catches(text: str) -> list[str]:
    """The lines of a unique that can hurt you while leveling."""
    return [line.strip() for line in text.split(";") if CATCH.search(line.strip())]


def plan(name: str, texts: dict[str, str]) -> dict[str, Any]:
    """Everything the page shows for one class."""
    setup, steps = SETUPS[name], []
    rows = (measured().get("classes") or {}).get(name) or {}
    for i, level in enumerate(STEPS):
        step, slots = rows.get(str(level)) or {}, []
        until = STEPS[i + 1] - 1 if i + 1 < len(STEPS) else 80
        for slot in SLOTS:
            picks = [{**p, **_cost(p["name"]), "base": base_of(texts[p["name"]]), "text": know._unique(texts[p["name"]])}
                     for p in (step.get("slots") or {}).get(slot, []) if p["name"] in texts]
            for pick in picks:
                pick["catch"] = catches(pick["text"])
            clean = [p for p in picks if not p["catch"]]
            best = clean[0] if clean else None
            strong = picks[0] if picks and picks[0]["catch"] else None
            cheap = next((p for p in clean if p["div"] is not None and p["div"] <= CHEAP), None)
            if cheap is best or (best and best["div"] is not None and best["div"] <= CHEAP):
                cheap = None
            rare = (step.get("rares") or {}).get(slot)
            slots.append({"slot": slot, "best": best, "cheap": cheap, "strong": strong, "look": LOOK_FOR[slot],
                          "rare_wins": bool(level >= RARES_FROM and rare is not None and (not best or rare >= best["score"]))})
        steps.append({"level": level, "until": until, "gem_level": gem_level(level), "skill": main_skill(setup, level), "tested": tested_skill(setup, level),
                      "supports": step.get("supports") or [], "slots": slots,
                      "also": [{"name": n, "why": why, "from": unlock(n), "supports": (step.get("others") or {}).get(n) or []}
                               for n, why in setup["also"] if unlock(n) <= until and n != main_skill(setup, level)]})
    switch = [{"name": n, "from": max(first, unlock(n))} for first, n in setup["main"]]
    return {"class": name, "title": setup["title"], "guides": setup["guides"], "note": setup.get("note", ""), "switch": switch,
            "orbs": [{"name": n, "sockets": count, **_cost(n)} for n, count in ORBS], "steps": steps, "measured": bool(rows), "stamp": measured().get("stamp", "")}
