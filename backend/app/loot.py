"""Loot filters for the game: leveling, mid game and end game, for each class.

Written from scratch from the game's own filter rules. Common money makes one short coin sound. Anything rare says
its name. Prices are the ones on this PC when the file is made, so a new save follows the market.
"""
from __future__ import annotations

import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from app import prices
from app.bases import bases
from app.leveling import SETUPS, gear_bases
from app.pob_gems import load_gems
from app.tools import trade

MARK = "# Made by Anvil AI"
KINDS = {"leveling": "Leveling", "mid": "Mid Game", "end": "End Game"}
VOICES = Path(__file__).resolve().parent.parent / "data" / "voices"

# In divines
BIG = 50  # the loudest voice and a red star
SAY = 0.4  # from here a drop says its name
COIN = 0.01  # from here a drop makes the coin sound
CHEAP = {"mid": 0.002, "end": COIN}  # below this, currency and runes are hidden
UNIQUE_SAY, UNIQUE_GOOD, UNIQUE_CHEAP = 5, 0.5, 0.1

ALWAYS_SAY = ("Mirror of Kalandra", "Hinekora's Lock", "Divine Orb")
ALWAYS_COIN = ("Chaos Orb",)
OWN_FILE = {"Mirror of Kalandra": "mirror", "Hinekora's Lock": "lock", "Divine Orb": "divine"}
LEVELING_CURRENCY = ("Exalted Orb", "Regal Orb", "Orb of Alchemy", "Artificer's Orb", "Lesser Jeweller's Orb", "Greater Jeweller's Orb", "Perfect Jeweller's Orb", "Greater Orb of Augmentation", "Greater Orb of Transmutation")
SCRAPS = ("Scroll of Wisdom", "Transmutation Shard", "Alchemy Shard", "Regal Shard", "Artificer's Shard", "Chance Shard")

CLASS_WORDS = {
    "Two Hand Mace": "Two Hand Maces", "One Hand Mace": "One Hand Maces", "Two Hand Sword": "Two Hand Swords", "Crossbow": "Crossbows", "Bow": "Bows",
    "Spear": "Spears", "Wand": "Wands", "Staff": "Staves", "Sceptre": "Sceptres", "Trap": "Traps", "Dagger": "Daggers", "One Hand Sword": "One Hand Swords",
}
TWO_HANDS = ("Bows", "Crossbows", "Quarterstaves", "Staves", "Talismans", "Traps", "Two Hand Maces", "Two Hand Swords")
ONE_HAND = ("Daggers", "One Hand Maces", "One Hand Swords", "Sceptres", "Spears", "Wands")
SHIELDS = ("Bucklers", "Crest Shields", "Targes", "Tower Shields", "Foci")
ARMOUR = ("Body Armours", "Boots", "Gloves", "Helmets")
GEAR = TWO_HANDS + ONE_HAND + SHIELDS + ("Quivers",) + ARMOUR
OFF_FOR = {"Warrior": ("Tower Shields",), "Duelist": (), "Mercenary": (), "Ranger": ("Quivers",), "Monk": ("Quivers",), "Huntress": ("Bucklers",),
           "Witch": ("Foci",), "Sorceress": (), "Shadow": (), "Druid": ("Foci",)}
BASE_STAT = {"str": "BaseArmour", "dex": "BaseEvasion", "int": "BaseEnergyShield"}
JEWELLERY = 'Class == "Rings" "Amulets" "Belts"'
# The areas where each flask size is still worth picking up
FLASKS = {"Medium": 9, "Greater": 15, "Grand": 22, "Giant": 29, "Colossal": 39, "Gargantuan": 49, "Transcendent": 59}
WHITE, BLACK, RED, YELLOW = "255 255 255 255", "0 0 0 255", "210 0 0 255", "255 255 90 255"


def _q(names: Any) -> str:
    return " ".join(f'"{n}"' for n in names)


def _block(verb: str, why: str, *lines: str) -> str:
    return "\n".join([f"# {why}", verb, *("\t" + x for x in lines if x), ""])


def _look(size: int, text: str, back: str = "", border: str = "", icon: str = "", beam: str = "") -> list[str]:
    return [f"SetFontSize {size}", f"SetTextColor {text}", back and f"SetBackgroundColor {back}", border and f"SetBorderColor {border}",
            icon and f"MinimapIcon {icon}", beam and f"PlayEffect {beam}"]


QUIET = "DisableDropSound"


def voice_of(item: str) -> str:
    """The name of an item's own sound file, without anvil_ and .mp3."""
    return OWN_FILE.get(item) or "say_" + re.sub(r"[^a-z0-9]+", "_", item.lower().replace("'", "")).strip("_")


def _has(voice: str) -> bool:
    return (VOICES / f"anvil_{voice}.mp3").is_file()


def _sound(voice: str, volume: int, spare: int) -> list[str]:
    """One sound for one drop: ours, or the game's own when we have no file. Never both."""
    return [f'CustomAlertSoundOptional "anvil_{voice}.mp3" {volume}' if _has(voice) else f"PlayAlertSound {spare} {volume}", QUIET]


def _drop_groups() -> list[dict[str, Any]]:
    kinds = trade._read_disk_cache(trade.DATA_CACHE_PATH)[0].get("items")
    return kinds[1] if kinds else []


@lru_cache(maxsize=1)
def _drop_names() -> frozenset[str]:
    """Every item type the trade site knows: a filter must only name things that exist."""
    return frozenset(e["type"] for group in _drop_groups() for e in group.get("entries") or [] if e.get("type"))


def _known(names: Any) -> list[str]:
    known = _drop_names()
    return [n for n in names if not known or n in known]


def _price_list() -> dict[str, dict[str, Any]]:
    return prices._load().get("items") or {}


def _money() -> list[tuple[str, float]]:
    """Currency, runes, omens and the like that have a price today, dearest first."""
    rows = _price_list()
    names = _known(n for n in rows if n not in bases())
    return sorted(((n, rows[n]["div"]) for n in names), key=lambda x: (-x[1], x[0]))


def _unique_bases() -> dict[str, list[str]]:
    """Bases by the dearest unique made on them. "cheap" only holds bases where every unique has a price and all are low."""
    rows, on, jewels = _price_list(), {}, set()
    for group in _drop_groups():
        for e in group.get("entries") or []:
            if group.get("id") == "jewel":
                jewels.add(e.get("type"))
            if e.get("name") and e.get("type"):
                on.setdefault(e["type"], []).append((rows.get(e["name"]) or {}).get("div"))
    out: dict[str, list[str]] = {"say": [], "good": [], "cheap": []}
    for base, costs in sorted(on.items()):
        top = max((c for c in costs if c is not None), default=None)
        if top is not None and top >= UNIQUE_SAY:
            out["say"].append(base)
        elif top is not None and top >= UNIQUE_GOOD:
            out["good"].append(base)
        elif None not in costs and top < UNIQUE_CHEAP and base not in jewels:
            out["cheap"].append(base)
    return out


def _spoken(money: list[tuple[str, float]]) -> tuple[list[str], set[str]]:
    """The rare drops, each with its own name, and the few that have no voice file yet."""
    cost = dict(money)
    names = [n for n in ALWAYS_SAY if n not in cost] + [n for n, div in money if div >= SAY or n in ALWAYS_SAY]
    names = [n for n in names if n not in ALWAYS_COIN]
    out, none = [], {"big": [], "good": []}
    for item in names:
        div = cost.get(item, BIG if item != "Divine Orb" else 1)
        if not _has(voice_of(item)):
            none["big" if div >= BIG else "good"].append(item)
            continue
        look = (_look(45, RED, WHITE, RED, "0 Red Star", "Red") if div >= BIG or item == "Divine Orb" else
                _look(45, WHITE, "200 40 40 255", WHITE, "0 Red Circle", "Red") if div >= 1 else _look(45, BLACK, "255 130 90 255", BLACK, "0 Orange Circle", "Orange"))
        out.append(_block("Show", f"{item}: says its name", f'BaseType == "{item}"', *look, *_sound(voice_of(item), 230 if div >= BIG else 150, 6)))
    if none["big"]:
        out.append(_block("Show", f"Worth {BIG} divines or more, no voice of its own yet", f"BaseType == {_q(none['big'])}", *_look(45, RED, WHITE, RED, "0 Red Star", "Red"), *_sound("big", 230, 6)))
    if none["good"]:
        out.append(_block("Show", "Rare, no voice of its own yet: the game's own sound", f"BaseType == {_q(none['good'])}", *_look(45, WHITE, "200 40 40 255", WHITE, "0 Red Circle", "Red"), "PlayAlertSound 1 150", QUIET))
    return out, set(names)


def _uniques(kind: str, wanted: list[str]) -> list[str]:
    tiers, out = _unique_bases(), []
    if tiers["say"]:
        out.append(_block("Show", f"A unique on this base can be worth {UNIQUE_SAY} divines or more: check it", "Rarity Unique", f"BaseType == {_q(tiers['say'])}",
                          *_look(45, "175 80 20 255", WHITE, "175 80 20 255", "0 Red Star", "Red"), *_sound("unique", 150, 6)))
    if kind == "leveling" and wanted:
        out.append(_block("Show", "Uniques made on a base your leveling list uses: check these first", "Rarity Unique", f"BaseType == {_q(wanted)}",
                          *_look(45, WHITE, "175 80 20 255", WHITE, "0 Orange Star", "Orange"), "PlayAlertSound 3 120", QUIET))
    if tiers["good"]:
        out.append(_block("Show", "A unique on this base can be worth half a divine or more", "Rarity Unique", f"BaseType == {_q(tiers['good'])}",
                          *_look(45, WHITE, "175 80 20 255", WHITE, "0 Orange Star", "Orange"), "PlayAlertSound 3 120", QUIET))
    if kind == "end" and tiers["cheap"]:
        out.append(_block("Hide", "Every unique on these bases is cheap today", "Rarity Unique", f"BaseType == {_q(tiers['cheap'])}"))
    out.append(_block("Show", "Every other unique", "Rarity Unique", *_look(42, "230 140 70 255", "40 20 5 255", "230 140 70 255", "1 Brown Star", "Brown"), QUIET))
    return out


def _coins(kind: str, money: list[tuple[str, float]], spoken: set[str]) -> list[str]:
    """Common money: always the same short coin. Then the cheap things, hidden or quiet."""
    look, out = _look(44, BLACK, "240 180 90 255", BLACK, "1 Yellow Circle"), []
    common = sorted({n for n, div in money if div >= COIN and n not in spoken} | set(ALWAYS_COIN))
    out.append(_block("Show", "Common money: always the same short coin sound", f"BaseType == {_q(common)}", *look, *_sound("coin", 100, 2)))
    if kind == "leveling":
        use = [n for n in _known(LEVELING_CURRENCY) if n not in common and n not in spoken]
        if use:
            out.append(_block("Show", "Currency to use on your gear while leveling: the same coin", f"BaseType == {_q(use)}", "AreaLevel <= 64", *_look(41, "255 240 190 255", "95 70 15 255", "255 240 190 255", "2 Yellow Circle"), *_sound("coin", 70, 2)))
        return out
    cheap = sorted({n for n, div in money if div < CHEAP[kind] and n not in spoken and n not in common} | set(_known(SCRAPS)) - spoken - set(common))
    out.append(_block("Hide", f"Worth less than {CHEAP[kind]} divines today, and scraps", f"BaseType == {_q(cheap)}"))
    return out


def _gold(kind: str) -> list[str]:
    piles = {"leveling": ((16, 100), (34, 250), (64, 400), (0, 650)), "mid": ((0, 300),), "end": ((0, 1000),)}[kind]
    out = [_block("Show", "A good pile of gold" + (f", up to area {area}" if area else ""), 'BaseType == "Gold"', f"AreaLevel <= {area}" if area else "", f"StackSize >= {stack}",
                  *_look(38, "255 225 130 255", "40 32 0 220"), QUIET) for area, stack in piles]
    small = "Small gold: you pick it up by walking over it"
    out.append(_block("Show", small, 'BaseType == "Gold"', *_look(24, "170 160 130 200"), QUIET) if kind == "leveling" else _block("Hide", small, 'BaseType == "Gold"'))
    return out


def _extras(kind: str) -> list[str]:
    """Gems, waystones, omens, runes and keys."""
    teal, purple = ("60 230 210 255", "5 40 40 255", "60 230 210 255"), ("210 170 255 255", "35 15 55 255", "210 170 255 255")
    gems, uncut = 'Class == "Skill Gems" "Support Gems"', 'BaseType "Uncut Skill Gem" "Uncut Spirit Gem"'
    top = _look(45, WHITE, "0 110 120 255", WHITE, "0 Cyan Triangle", "Cyan")
    lineage = _known(sorted(g["name"] for g in load_gems() if g.get("lineage")))
    out = []
    if lineage:
        out.append(_block("Show", "Lineage support gems", f"BaseType == {_q(lineage)}", *top, "PlayAlertSound 3 120", QUIET))
    out.append(_block("Show", "Level 20 gems", 'Class == "Skill Gems" "Support Gems" "Stackable Currency"', "GemLevel >= 20", *top, "PlayAlertSound 1 120", QUIET))
    if kind != "leveling":
        low, support = (15, 4) if kind == "mid" else (19, 5)
        out += [_block("Show", f"Uncut gems, level {low} or more", uncut, f"GemLevel >= {low}", *_look(42, *teal, "1 Cyan Triangle"), QUIET),
                _block("Show", f"Uncut support gems, level {support} or more", 'BaseType "Uncut Support Gem"', f"GemLevel >= {support}", *_look(38, *teal), QUIET),
                _block("Hide", "Lower uncut gems", 'BaseType "Uncut Skill Gem" "Uncut Spirit Gem" "Uncut Support Gem"')]
    out += [_block("Show", "Uncut gems", 'BaseType "Uncut Skill Gem" "Uncut Support Gem" "Uncut Spirit Gem"', *_look(40, *teal, "1 Cyan Triangle"), QUIET),
            _block("Show", "Skill gems and support gems", gems, *_look(40, *teal, "1 Cyan Triangle"), QUIET),
            _block("Show", "All other currency: small and quiet, some of it has no price we can check", 'Class == "Stackable Currency"', *_look(34, "245 225 160 255", "50 42 18 230", "150 135 90 255"), QUIET)]
    if kind != "leveling":
        out.append(_block("Show", "The best waystones", 'Class == "Waystones"', "WaystoneTier >= 15", *_look(44, WHITE, "90 50 140 255", WHITE, "1 Purple Square"), QUIET))
    if kind == "end":
        out += [_block("Show", "Waystones one step lower", 'Class == "Waystones"', "WaystoneTier >= 14", *_look(38, *purple, "2 Purple Square"), QUIET),
                _block("Hide", "Lower waystones", 'Class == "Waystones"'),
                _block("Hide", "Plain charms and magic jewels", "Rarity <= Magic", 'Class == "Charms" "Jewels"')]
    out += [_block("Show", "Tablets and keys to boss fights", 'Class == "Tablet" "Map Fragments" "Pinnacle Keys" "Vault Keys"', *_look(44, WHITE, "90 50 140 255", WHITE, "0 Purple Diamond"), QUIET),
            _block("Show", "Omens, jewels, charms, waystones", 'Class == "Omen" "Jewels" "Charms" "Waystones" "Incubators" "Wombgifts"', *_look(40, *purple, "1 Purple Diamond"), QUIET),
            _block("Show", "Runes and soul cores", 'Class == "Augment"', *_look(36, "210 170 255 255", "35 15 55 230", "120 95 160 255", "2 Purple Diamond"), QUIET)]
    return out


def _rares(name: str, kind: str) -> list[str]:
    """Rares that fit the class. End game keeps only the ones that drop with a high hidden tier."""
    setup = SETUPS[name]
    mine, off = _q(CLASS_WORDS[w] for w in (*setup["weapons"], *setup.get("weapons_from", (0, ()))[1])), OFF_FOR[name]
    fits = [f"{word} == 0" for stat, word in BASE_STAT.items() if stat not in setup["stats"]]
    tier = (lambda n: f"UnidentifiedItemTier >= {n}") if kind == "end" else (lambda n: "")
    say = "High tier rare" if kind == "end" else "Rare"
    out = [_block("Show", f"{say} weapons your setup uses", "Rarity Rare", f"Class == {mine}", tier(5), *_look(44, YELLOW, "90 20 20 255", YELLOW, "1 Yellow Square", "Yellow Temp"), QUIET),
           _block("Show", f"{say} rings, amulets and belts", "Rarity Rare", JEWELLERY, tier(4), *_look(42, YELLOW, "25 45 80 255", YELLOW, "1 Yellow Moon"), QUIET),
           _block("Show", f"{say} armour that fits your class", "Rarity Rare", f"Class == {_q(ARMOUR)}", *fits, tier(5), *_look(42, YELLOW, "50 45 10 255", YELLOW, "2 Yellow Hexagon"), QUIET)]
    if off:
        out.append(_block("Show", f"{say} off-hand items your setup uses", "Rarity Rare", f"Class == {_q(off)}", tier(5), *_look(42, YELLOW, "50 45 10 255", YELLOW, "2 Yellow Hexagon"), QUIET))
    return out


def _exceptional() -> list[str]:
    look = _look(44, WHITE, "20 60 110 255", WHITE, "1 Blue Diamond", "Blue Temp")
    return [_block("Show", why, "Rarity <= Rare", f"Class == {_q(kinds)}", test, *look, QUIET) for why, kinds, test in (
        ("One more rune socket than normal, big items", ("Body Armours",) + TWO_HANDS, "Sockets >= 3"),
        ("One more rune socket than normal, small items", ("Boots", "Gloves", "Helmets") + SHIELDS + ONE_HAND, "Sockets >= 2"),
        ("More than 20 quality", GEAR, "Quality >= 21"))]


def _plain_leveling(name: str, less: bool) -> list[str]:
    """Normal and magic gear while leveling. Nothing is hidden unless you ask: what you do not need is just small."""
    setup = SETUPS[name]
    mine, off = _q(CLASS_WORDS[w] for w in (*setup["weapons"], *setup.get("weapons_from", (0, ()))[1])), OFF_FOR[name]
    fits = [f"{word} == 0" for stat, word in BASE_STAT.items() if stat not in setup["stats"]]
    out = [_block("Show", "Start of the game: everything can help", "AreaLevel <= 6", "SetFontSize 34")]
    # A filter cannot compare an item with your level, so each stretch of areas gets its own rule
    for low in range(7, 65, 8):
        high = low + 7
        when = [f"AreaLevel >= {low}", f"AreaLevel <= {high}", f"DropLevel >= {max(1, low - 9)}"]
        out.append(_block("Show", f"Areas {low} to {high}: new plain weapons of your kind", "Rarity <= Magic", f"Class == {mine}", *when, "SetFontSize 36", "SetBorderColor 120 150 255 220"))
        if low < 55:
            out.append(_block("Show", f"Areas {low} to {high}: new magic armour for you", "Rarity Magic", f"Class == {_q(ARMOUR)}", *fits, *when, "SetFontSize 32"))
            if off:
                out.append(_block("Show", f"Areas {low} to {high}: new magic off-hand items", "Rarity Magic", f"Class == {_q(off)}", *when, "SetFontSize 32"))
    for size, last in FLASKS.items():
        out.append(_block("Show", f"{size} flasks, until area {last}", f'BaseType == "{size} Life Flask" "{size} Mana Flask"', f"AreaLevel <= {last}", *_look(34, "255 160 160 255")))
    out.append(_block("Show", "The last flask size", 'BaseType == "Ultimate Life Flask" "Ultimate Mana Flask"', *_look(36, "255 160 160 255")))
    for why, test in (("quality", "Quality >= 1"), ("a rune socket", "Sockets >= 1")):
        out.append(_block("Show", f"Gear with {why}: break it down for materials", "Rarity <= Magic", f"Class == {_q(GEAR)}", test, "AreaLevel <= 64", *_look(28, "200 200 200 220", "", "170 170 170 200")))
    out.append(_block("Show", "Magic rings, amulets and belts", JEWELLERY, "Rarity Magic", "AreaLevel <= 64", "SetFontSize 34"))
    if less:
        out.append(_block("Hide", "You asked for less: rares other classes use", "Rarity Rare", f"Class == {_q(GEAR)}", "AreaLevel >= 25"))
    out += [_block("Show", "Rares for other classes, small: they still sell for gold", "Rarity Rare", f"Class == {_q(GEAR)}", *_look(28, "200 200 90 190")),
            _block("Show", "Plain gear you will not use: small and quiet", "Rarity <= Magic", f"Class == {_q(GEAR + ('Rings', 'Amulets', 'Belts', 'Life Flasks', 'Mana Flasks'))}", *_look(20, "150 150 150 170"), QUIET)]
    return out


def _plain_maps(kind: str) -> list[str]:
    out = []
    if kind == "mid":
        out += [_block("Show", "The last flask size", 'BaseType == "Ultimate Life Flask" "Ultimate Mana Flask"', *_look(34, "255 160 160 255"), QUIET),
                _block("Show", "High tier rares for other classes: small, some sell", "Rarity Rare", f"Class == {_q(GEAR)}", "UnidentifiedItemTier >= 5", *_look(32, "200 200 90 220"), QUIET)]
    out.append(_block("Hide", "All other gear and flasks", "Rarity <= Rare", f"Class == {_q(GEAR + ('Rings', 'Amulets', 'Belts', 'Life Flasks', 'Mana Flasks'))}"))
    return out


def filter_text(name: str, texts: dict[str, str], kind: str = "leveling", less: bool = False) -> str:
    money = _money()
    spoken, names = _spoken(money)
    wanted = []
    if kind == "leveling":
        wanted = _known(sorted(gear_bases(name, texts)))
    out = [f"{MARK}: {KINDS[kind]} filter for a {name}.",
           "# Anvil AI writes this file again when you press the button, so change a copy, not this one.",
           {"leveling": "# Shows everything. What you do not need is small.", "mid": "# For your first maps, area level 65 and up.", "end": "# Super strict. For high maps, when you only stop for things that sell."}[kind],
           "# A filter only sees what a unique is made on, not which unique it is.",
           "# Every drop makes one sound or none. Common money is one short coin, rare drops say their name.", ""]
    out += spoken + _uniques(kind, wanted) + _coins(kind, money, names) + _gold(kind) + _extras(kind)
    out += _exceptional() + _rares(name, kind)
    out += _plain_leveling(name, less) if kind == "leveling" else _plain_maps(kind)
    out.append(_block("Show", "Anything this filter does not know stays easy to see", *_look(42, "255 120 255 255", "60 0 60 255", "255 120 255 255", "1 Pink Pentagon")))
    return "\n".join(out)


def game_folder() -> Path | None:
    """The game's own folder in Documents, wherever Windows keeps Documents on this PC."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            documents = os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0])
    except OSError:
        documents = str(Path.home() / "Documents")
    folder = Path(documents) / "My Games" / "Path of Exile 2"
    return folder if folder.is_dir() else None


def save_filter(name: str, texts: dict[str, str], folder: Path, kind: str = "leveling", less: bool = False) -> Path:
    """Write the filter and the sounds it names into the folder. A filter this app did not make is never touched."""
    file = folder / f"Anvil {KINDS[kind]} - {name}.filter"
    if file.exists() and not file.read_text(encoding="utf-8", errors="replace").startswith(MARK):
        raise FileExistsError(file.name)
    text = filter_text(name, texts, kind, less)
    for voice in sorted(set(re.findall(r'"(anvil_\w+\.mp3)"', text))):  # the sounds first: the filter names them
        there, ours = folder / voice, (VOICES / voice).read_bytes()
        if not there.exists() or there.read_bytes() != ours:
            there.write_bytes(ours)
    new = file.with_suffix(".tmp")
    new.write_text(text, encoding="utf-8", newline="\r\n")
    new.replace(file)
    return file


def samples() -> list[dict[str, str]]:
    """The sounds the page can play, commonest first."""
    first = [("coin", "Chaos Orb and other common money"), ("divine", "Divine Orb"), ("mirror", "Mirror of Kalandra"), ("lock", "Hinekora's Lock"), ("unique", "A unique worth checking"), ("big", "A huge drop with no voice yet")]
    return [{"file": f, "words": w} for f, w in first if _has(f)] + [{"file": voice_of(n), "words": n} for n, div in _money() if div >= SAY and n not in OWN_FILE and n not in ALWAYS_COIN and _has(voice_of(n))]
