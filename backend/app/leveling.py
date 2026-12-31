"""Leveling to 80: the ways to level each class, with every skill set up, and the best uniques at each step.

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
from app.bases import base_of, level_needed
from app.leveling_fast import ALLIE, EZG, HANDOVER, MAKER, NINTH, ROLES, STAGES, walk
from app.pob_gems import load_gems

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "leveling.json"
# What gives a skill its support sockets: every skill here is set up with five
ORBS = (("Perfect Jeweller's Orb", 5), ("Greater Jeweller's Orb", 4))
STEPS = (1, 6, 14, 22, 31, 41, 52, 60, 70, 80)  # where new skills open up
RARES_FROM = 60  # from here a good rare is measured next to the uniques
# The lowest character level of each skill gem level, from Path of Building
GEM_LEVELS = (1, 3, 6, 10, 14, 18, 22, 26, 31, 36, 41, 46, 52, 58, 64, 66, 72, 78, 84, 90)
RELAY = {"name": "Raid Relay, leveling builds", "url": "https://raidrelay.com/poe-2-leveling-builds", "date": "30 Dec 2026"}
LAGO = {"name": "LagoFast, best leveling uniques", "url": "https://www.lagofast.com/en/blog/path-of-exile-2-best-leveling-uniques/", "date": "25 Dec 2026"}
MAXROLL = {"name": "Maxroll, spellcaster leveling with uniques", "url": "https://maxroll.gg/poe2/build-guides/spellcaster-twink-leveling-build-guide", "date": "28 Dec 2026"}

# main: [first level, the skill that does the damage]. also: (skill, its job, how to use it). helps: supports the guide names.
SETUPS: dict[str, dict[str, Any]] = {
    "Warrior": {"stats": ("str",), "weapons": ("Two Hand Mace", "One Hand Mace"), "title": "Rolling Slam, then Sunder", "guides": [RELAY, LAGO],
                "main": [(1, "Rolling Slam"), (31, "Sunder")], "helps": [], "measured_with": {"Rolling Slam": "Boneshatter"},
                "how": "Leap in, shout, then slam. Hit stunned enemies with Boneshatter to blow up the pack.",
                "also": [("Earthquake", "clear", "Leaves cracked ground that blows up a moment later"), ("Boneshatter", "clear", "Finish enemies that are ready to be stunned: the pack around them takes a big hit"),
                         ("Armour Breaker", "boss", "Use it first: it breaks the armour of bosses"), ("Shockwave Totem", "boss", "Put it down on bosses: it keeps slamming for you"), ("Perfect Strike", "boss", "Your big hit when a boss stands still"),
                         ("Infernal Cry", "shout", "Shout before a big hit"), ("Herald of Ash", "on", "Leave it on"), ("Leap Slam", "move", "Jump between packs")]},
    "Duelist": {"stats": ("str", "dex"), "weapons": ("Two Hand Sword",), "title": "Bloodied Blade, then Eviscerate", "guides": [RELAY],
                "main": [(1, "Bloodied Blade"), (41, "Eviscerate")], "helps": [],
                "how": "Charged Slash into packs, then your main skill. On bosses: Intimidate, Earthrend, Haemorrhage. Rending Dash finishes enemies that are low.",
                "also": [("Charged Slash", "clear", "Clears packs with lightning"), ("Haemorrhage", "boss", "Three cuts that make a boss bleed fast"), ("Earthrend", "boss", "Builds the Frenzy Charges Eviscerate uses, with Frenzied Riposte in it"),
                         ("Intimidate", "shout", "Shout before a big hit"), ("Herald of Blood", "on", "Bleeding enemies blow up when they die"), ("War Banner", "boss", "Put it down on bosses: more attack damage and speed"),
                         ("Rending Dash", "move", "Dash through enemies. It finishes the ones that are low")]},
    "Mercenary": {"stats": ("str", "dex"), "weapons": ("Crossbow",), "title": "Fragmentation Rounds, then Galvanic Rounds", "guides": [RELAY],
                  "main": [(1, "Fragmentation Rounds"), (14, "Galvanic Rounds")], "helps": [],
                  "how": "Freeze the pack, then shoot it. On bosses throw the grenade first, then empty your clip.",
                  "also": [("Permafrost Bolts", "clear", "Freeze first, then hit with your main skill"), ("Explosive Shot", "clear", "Area damage for big packs"), ("Explosive Grenade", "boss", "Throw it at a boss, then keep shooting"),
                           ("Stormblast Bolts", "boss", "Set these on bosses, then set them off with Galvanic Rounds"), ("Herald of Ash", "on", "Leave it on")]},
    "Ranger": {"stats": ("dex",), "weapons": ("Bow",), "title": "Lightning Arrow, then Ice Shot", "guides": [LAGO, RELAY],
               "main": [(1, "Lightning Arrow"), (14, "Ice Shot")], "helps": [],
               "how": "Shoot while you move. On bosses: rods down first, Barrage, then your main skill. Snipe a frozen boss.",
               "also": [("Lightning Arrow", "clear", "Keep it for big packs"), ("Lightning Rod", "boss", "Put rods down first: Lightning Arrow chains to them"), ("Snipe", "boss", "One big shot at a frozen enemy"), ("Barrage", "boss", "Your next bow skill fires again and again"),
                        ("Voltaic Mark", "curse", "Mark the boss"), ("Herald of Ice", "on", "Frozen enemies blow up when you kill them"), ("Escape Shot", "move", "Jump back and freeze what was next to you")]},
    "Huntress": {"stats": ("dex",), "weapons": ("Spear",), "title": "Twister, then Lightning Spear", "guides": [RELAY, LAGO],
                 "main": [(1, "Twister"), (6, "Lightning Spear")], "helps": [],
                 "how": "Whirling Slash, then Twister into it for packs. On bosses: Spearfield under them, then Lightning Spear.",
                 "also": [("Whirling Slash", "clear", "Make a whirlwind, then throw Twister into it"), ("Twister", "clear", "Throw it into the whirlwind for big packs"), ("Spearfield", "boss", "Fill the ground under a boss with spears"), ("Voltaic Mark", "curse", "Mark the boss"),
                          ("Herald of Thunder", "on", "Leave it on"), ("Tame Beast", "on", "Catch a beast to fight for you"), ("Disengage", "move", "Jump back out of trouble")],
                 "note": "Path of Building cannot count what a whirlwind adds to Twister, so Twister can be better in the game than my numbers say."},
    "Witch": {"stats": ("int",), "weapons": ("Wand", "Staff", "Sceptre"), "title": "Contagion and Essence Drain, with minions in front", "guides": [RELAY],
              "main": [(1, "Unearth"), (6, "Essence Drain")], "helps": ["Swift Affliction I"], "how": "Contagion on the pack, Essence Drain on the same enemy, then walk on. Your minions stand in front.",
              "also": [("Contagion", "clear", "Cast it first: Essence Drain spreads it through the pack"), ("Skeletal Sniper", "boss", "Minions that shoot for you"), ("Ravenous Swarm", "on", "Leave it on"), ("Pain Offering", "boss", "Makes your minions faster and stronger"),
                       ("Elemental Weakness", "curse", "Curse for bosses")]},
    "Sorceress": {"stats": ("int",), "weapons": ("Staff",), "grants": "Firebolt", "title": "Firebolt from a fire staff", "guides": [MAXROLL, LAGO],
                  "main": [(1, "Firebolt")], "helps": [], "how": "Flame Wall between you and the pack, then shoot through it. On bosses: Frost Bomb, Orb of Storms, then Firebolt.",
                  "also": [("Flame Wall", "clear", "Shoot through it for extra fire damage"), ("Ember Fusillade", "boss", "Dusk Vigil casts it for you; or use the gem"), ("Frost Bomb", "boss", "Drop it first: enemies take more fire damage"), ("Orb of Storms", "boss", "Put it down and it keeps shooting"),
                           ("Elemental Weakness", "curse", "Curse for bosses"), ("Spirits of Solerai", "on", "Fire spirits help when you cast fire spells"), ("Blink", "move", "Jump out of trouble")],
                  "note": "Firebolt comes from the staff itself, so any staff you use must say \"Grants Skill: Firebolt\". The guide says this is comfortable to about level 60; after that, move to the skill you want for the end game."},
    "Shadow": {"stats": ("dex", "int"), "weapons": ("Dagger",), "weapons_from": (41, ("Two Hand Sword", "One Hand Sword")), "title": "Daggers to 40, then swords and Eviscerate", "guides": [],
               "main": [(1, "Viper Strike"), (6, "Blade of Night"), (14, "Shadow Assault"), (41, "Eviscerate")], "helps": [],
               "how": "To 40: Shroud in, stab from stealth, move on. From 41: hit with Earthrend to fill your Frenzy Charges, then Eviscerate the pack.",
               "also": [("Ethereal Knives", "clear", "Jump back and throw a fan of knives"), ("Blade of Night", "clear", "From stealth it cuts a whole pack"), ("Viper Strike", "boss", "Poison for bosses"), ("Earthrend", "boss", "Fills the Frenzy Charges Eviscerate uses"), ("Fangs of Agnar", "boss", "Comes from the sword Agnar"),
                        ("Herald of Ice", "on", "Frozen enemies blow up when you kill them"), ("Ghost Dance", "safe", "Leave it on: it gives your energy shield back"), ("Into The Shadows", "safe", "From your ascendancy: you go into stealth when you are hit"), ("Shroud", "move", "Dash into stealth. Your next stab is an ambush")],
               "until": {"Ethereal Knives": 40, "Blade of Night": 40, "Viper Strike": 40, "Shroud": 40}, "from": {"Earthrend": 41, "Fangs of Agnar": 41, "Herald of Ice": 41, "Into The Shadows": 41},
               "note": "This is the maker's own Shadow leveling build. Eviscerate needs about 46 Strength, 46 Dexterity and 78 Intelligence. No money for the sword yet? Stay on daggers a little longer."},
    "Druid": {"stats": ("str", "int"), "weapons": ("Wand", "Staff", "Sceptre"), "title": "Entangle, then Thrashing Vines", "guides": [RELAY],
              "main": [(1, "Entangle"), (31, "Thrashing Vines")], "helps": ["Brutality I", "Magnified Area I"], "how": "Thunderstorm first, then plants on top: the rain makes them stronger. Volcano on bosses.",
              "also": [("Entangle", "clear", "Holds enemies in place"), ("Contagion", "clear", "Spreads through packs"), ("Volcano", "boss", "Put it down on bosses"), ("Thunderstorm", "boss", "The rain makes your plants stronger"), ("Elemental Weakness", "curse", "Curse for bosses, for Volcano and Thunderstorm")]},
    "Monk": {"stats": ("dex", "int"), "weapons": ("Bow",), "title": "Poisonburst Arrow with a bow", "guides": [RELAY],
             "main": [(1, "Poisonburst Arrow")], "helps": ["Escalating Poison"], "how": "Vine Arrow to hold the pack, then poison it and walk on. On bosses: Toxic Growth, then shoot.",
             "also": [("Vine Arrow", "clear", "Holds enemies in place"), ("Gas Arrow", "clear", "Big poison cloud"), ("Toxic Growth", "boss", "Drop it on bosses: poison sets it off faster"), ("Plague Bearer", "boss", "Stores your poison, then lets it all out"),
                      ("Herald of Plague", "on", "Leave it on"), ("Ghost Dance", "safe", "Leave it on: it gives your energy shield back"), ("Escape Shot", "move", "Jump back and freeze what was next to you")],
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


def weapons_at(setup: dict[str, Any], level: int) -> tuple[str, ...]:
    """The weapon types this class levels with: the Shadow goes from daggers to swords."""
    first, later = setup.get("weapons_from") or (99, ())
    return later if level >= first else setup["weapons"]


def beside(setup: dict[str, Any], level: int, until: int) -> list[tuple[str, str, str]]:
    """The other skills in use between these levels."""
    return [(n, role, why) for n, role, why in setup["also"] if n != main_skill(setup, level)
            and max(unlock(n), setup.get("from", {}).get(n, 1)) <= until and level <= setup.get("until", {}).get(n, 99)]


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


def _own_steps(name: str, texts: dict[str, str]) -> list[dict[str, Any]]:
    """The class's own skills, with the best uniques measured at every step."""
    setup, steps = SETUPS[name], []
    rows = (measured().get("classes") or {}).get(name) or {}
    for i, level in enumerate(STEPS):
        step, slots = rows.get(str(level)) or {}, []
        until = STEPS[i + 1] - 1 if i + 1 < len(STEPS) else 80
        for slot in SLOTS:
            picks = [{**p, **_unique(p["name"], texts)} for p in (step.get("slots") or {}).get(slot, []) if p["name"] in texts]
            clean = [p for p in picks if not p["catch"]]
            best = clean[0] if clean else None
            strong = picks[0] if picks and picks[0]["catch"] else None
            cheap = next((p for p in clean if p["div"] is not None and p["div"] <= CHEAP), None)
            if cheap is best or (best and best["div"] is not None and best["div"] <= CHEAP):
                cheap = None
            rare = (step.get("rares") or {}).get(slot)
            slots.append({"slot": slot, "best": best, "cheap": cheap, "strong": strong, "look": LOOK_FOR[slot],
                          "rare_wins": bool(level >= RARES_FROM and rare is not None and (not best or rare >= best["score"]))})
        main = main_skill(setup, level)
        skills = [{"name": main, "role": "main", "why": "Your damage. Put your best supports here", "from": level, "supports": step.get("supports") or []}]
        skills += [{"name": n, "role": role, "why": why, "from": max(unlock(n), setup.get("from", {}).get(n, 1)), "supports": (step.get("others") or {}).get(n) or []} for n, role, why in beside(setup, level, until)]
        steps.append({"level": level, "until": until, "gem_level": gem_level(level), "name": main, "how": [setup["how"]], "tested": tested_skill(setup, level), "skills": skills, "slots": slots})
    return steps


def _unique(name: str, texts: dict[str, str]) -> dict[str, Any]:
    text = know._unique(texts[name])
    return {"name": name, **_cost(name), "base": base_of(texts[name]), "need": level_needed(texts[name]), "text": text, "catch": catches(text)}


def _stage(key: str, until: int, texts: dict[str, str]) -> dict[str, Any]:
    """One fixed stage of a fast route: the same gear for every class."""
    stage, got = STAGES[key], (measured().get("stages") or {}).get(key) or {}
    return {"level": stage["level"], "until": until, "gem_level": gem_level(stage["level"]), "name": stage["name"], "how": stage["how"], "tips": stage["tips"],
            "skills": [{"name": n, "role": role, "why": why, "from": max(unlock(n), stage["level"]), "supports": (got.get("skills") or {}).get(n) or []} for n, role, why in stage["skills"] if unlock(n) <= until],
            "gear": [{"slot": slot, "why": why, "item": _unique(n, texts) if n in texts else None} for slot, n, why in stage["gear"]],
            "needs": got.get("needs") or {}, "dps": None if stage.get("uncounted") else got.get("dps")}


def routes(name: str, texts: dict[str, str]) -> list[dict[str, Any]]:
    """Every way to level this class, the one to pick first at the front."""
    setup, own = SETUPS[name], _own_steps(name, texts)
    out = [{"id": "own", "title": setup["title"], "text": "The class's own skills from level 1.", "guides": setup["guides"], "note": setup.get("note", ""), "steps": own}]
    if name in HANDOVER:
        last = HANDOVER[name] - 1
        start = [{**s, "until": 15 if s["level"] == 6 else s["until"]} for s in own if s["level"] < 14]
        end = [s for s in own if s["level"] > last]
        out.insert(0, {"id": "fast", "title": f"Walk and burn, then {main_skill(setup, last + 1)}", "guides": [EZG, NINTH, ALLIE, *setup["guides"]], "note": setup.get("note", ""),
                       "text": f"Your class's skills to 15, walk and burn from 16 to {last}, then {main_skill(setup, last + 1)} from {last + 1}: by then it does about twice the damage.",
                       "steps": start + [_stage(key, until, texts) for key, until in walk(last)] + end})
    if name in MAKER:
        title, text, stages = MAKER[name]
        out.insert(0 if name not in HANDOVER else 1, {"id": "maker", "title": title, "text": text, "guides": [], "note": "", "steps": [_stage(key, until, texts) for key, until in stages]})
    if name == "Shadow":
        out.reverse()  # the maker's own Shadow build is the class's own route
    return out


def plan(name: str, texts: dict[str, str]) -> dict[str, Any]:
    """Everything the page shows for one class."""
    return {"class": name, "roles": ROLES, "routes": routes(name, texts), "orbs": [{"name": n, "sockets": count, **_cost(n)} for n, count in ORBS],
            "measured": bool((measured().get("classes") or {}).get(name)), "stamp": measured().get("stamp", "")}


def gear_bases(name: str, texts: dict[str, str]) -> set[str]:
    """The item bases of every unique any route of this class asks for."""
    out: set[str] = set()
    for route in routes(name, texts):
        for step in route["steps"]:
            picks = [g["item"] for g in step.get("gear", [])] + [p for slot in step.get("slots", []) for p in (slot["best"], slot["cheap"])]
            out |= {p["base"] for p in picks if p}
    return out
