"""What the Ask page can look up: gems, uniques and passives from Path of Building, and prices from poe.ninja."""
from __future__ import annotations

import difflib
import functools
import re
from typing import Any, Callable

from app import prices, treemap
from app.pob_gems import load_gems

# Everyday words that are also the name of something in the game
PLAIN = frozenset("""block damage armour armor evasion energy shield life mana critical chance speed attack attacks spell spells fire cold lightning
chaos physical accuracy strength dexterity intelligence minion minions melee projectile projectiles projectile area effect duration stun rage
power force resistance resistances build builds skill skills passive passives gear item items weapon weapons best good better more less focus
flow haste hold catalyst reach impact precision momentum balance guard heavy light quick fast strong death blood stone steel iron wind storm
pain hunger mercy patience swift sight sacrifice refuge vitality endurance ring belt amulet boots gloves helmet charm charms flask""".split())
WORDS = {
    "ehp": "EHP (effective hit points): how much damage you can take before you die, counting life, energy shield, armour, evasion, block and resistances. Higher is safer.",
    "dps": "DPS: damage per second, how much damage your skill does every second.",
    "resistance": "Resistances cut elemental and chaos damage. The normal cap is 75%. Get fire, cold and lightning to the cap first.",
    "armour": "Armour: lowers physical damage from hits. It works best against many small hits and less against one huge hit.",
    "evasion": "Evasion: a chance to avoid a hit completely. It does nothing for a hit that lands.",
    "energy shield": "Energy shield: a second pool over your life that is hit first. It fills back up after a short time without taking damage.",
    "block": "Block: a chance to stop a hit, usually with a shield.",
    "spirit": "Spirit: a pool that persistent skills, such as auras and permanent minions, take from. If you run out, you must turn one off.",
    "anoint": "Anoint: use three liquid emotions on an amulet to get one notable passive for free, without walking to it on the tree.",
    "keystone": "Keystone: a big passive that changes how a build works, usually with a drawback.",
    "notable": "Notable: a bigger passive with a name, usually at the end of a small group.",
    "ascendancy": "Ascendancy: the special class you pick in the campaign, with its own small passive tree.",
    "support": "Support gem: goes into a skill gem's sockets and changes that skill.",
    "path of building": "Path of Building: the free program that does all the maths in this app.",
}
ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv", "5": "v"}  # "brutality 2" is Brutality II
PRICE = re.compile(r"\b(worth|sell|price|prices|cost|costs|expensive|cheap|how much)\b", re.I)


HEAD = re.compile(r"(Rarity|Version|Variant|Selected [A-Z][\w ]*|Has Alt [\w ]*|Allow Duplicate Variants|Source|League|Implicits|Requires[\w ]*|LevelReq|"
                  r"Limited to|Sockets|Rune|Base Type Id|Crafted):", re.I)


def _unique(text: str) -> str:
    """A unique's lines in its newest version. Lines it only sometimes has are listed apart."""
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    kinds = {k: [x.split(":", 1)[1].strip() for x in lines if x.startswith(k.capitalize() + ":")] for k in ("version", "variant")}
    always, some = [], []
    for line in lines[4 if len(lines) > 3 and lines[2].startswith("{version") else 3:]:
        if HEAD.match(line):
            continue
        tags = {k: v.split(",") for k, v in re.findall(r"\{(version|variant):([\d,]+)\}", line)}
        words = re.sub(r"\{[^}]*\}", "", line).strip()
        # "Current" is the version you can find now; other variant names are random choices
        if any(k in tags and names and names[-1].startswith("Current") and str(len(names)) not in tags[k] for k, names in kinds.items()):
            continue
        choice = "variant" in tags and not (kinds["variant"] or [""])[-1].startswith("Current") and len(tags["variant"]) < len(kinds["variant"])
        if words and words not in always + some:
            (some if choice else always).append(words)
    return "; ".join(always)[:800] + (f". It also has some of these, not all: {'; '.join(some)}"[:600] if some else "")


@functools.lru_cache(maxsize=2)
def _book(_stamp: str, uniques: Callable[[], list[tuple[str, str]]]) -> dict[str, tuple[str, list[str]]]:
    """{lower case name: (name, [facts])}"""
    book: dict[str, tuple[str, list[str]]] = {}

    def put(name: str, fact: str) -> None:
        if len(name) > 2:
            facts = book.setdefault(name.lower(), (name, []))[1]
            if fact not in facts and len(facts) < 3:
                facts.append(fact)

    for g in load_gems() or []:
        if g.get("hidden") or g.get("legacy"):
            continue
        kind = "support gem" if g.get("support") else "skill gem"
        needs = " and ".join(w for k, w in (("str", "Strength"), ("dex", "Dexterity"), ("int", "Intelligence")) if g.get(k))
        put(g["name"], f"{kind}{f', needs {needs}' if needs else ''}. {g.get('description') or ''} Effects: {'; '.join(g.get('effects_max') or g.get('effects') or [])}"[:1000])
    for name, text in uniques():
        lines = text.splitlines()
        base = next((re.sub(r"\{[^}]*\}", "", x).strip() for x in reversed(lines[2:4]) if x is lines[2] or lines[2].startswith("{version")), "item")
        put(name, f"unique {base}. {_unique(text)}")
    for n in treemap._tree()[1]["nodes"].values():
        if n.get("name") and (n.get("isNotable") or n.get("isKeystone")):
            put(n["name"], f"{'keystone' if n.get('isKeystone') else 'notable'} passive. {'; '.join(n.get('stats') or [])}"
                + (f". Can be anointed with {', '.join(map(str, n['recipe']))}" if n.get("recipe") else ""))
    for name in (prices._load().get("items") or {}):
        book.setdefault(name.lower(), (name, []))
    return book


def find(question: str, book: dict[str, tuple[str, list[str]]], most: int = 5) -> list[str]:
    """The keys of what the question names, longest names first. Small spelling mistakes are fine."""
    words = [ROMAN.get(w, w) if i else w for i, w in enumerate(re.findall(r"[a-z0-9'-]+", question.lower().replace("’", "'")))]
    used, found = [False] * len(words), []
    singles = {w for w in re.findall(r"\b[A-Z][a-z']+", question[1:])}
    for size in range(min(7, len(words)), 0, -1):
        for i in range(len(words) - size + 1):
            if any(used[i:i + size]):
                continue
            said = " ".join(words[i:i + size])
            hit = next((k for k in (said, said.rstrip("s"), said.replace("'", "")) if k in book), None)
            if hit and size == 1 and hit in PLAIN and hit.capitalize() not in singles:
                hit = None
            if hit:
                used[i:i + size] = [True] * size
                found.append(hit)
    if not found:
        for size in (4, 3, 2, 1):
            for i in range(len(words) - size + 1):
                said = " ".join(words[i:i + size])
                near = difflib.get_close_matches(said, book, 1, 0.86) if len(said) >= 7 and said not in PLAIN else []
                if near and near[0] not in found and near[0] not in PLAIN:
                    found.append(near[0])
            if found:
                break
    return found[:most]


SURVIVE = re.compile(r"\b(surviv\w*|dying|die|dies|died|tank\w*|defen[cs]\w*|ehp|toughness|squishy|safer|live longer)\b", re.I)
DAMAGE = re.compile(r"\b(damage|dps|dmg|kill (?:faster|quicker)|hit harder|clear faster)\b", re.I)


def goal(question: str, now: str) -> str:
    """What the player asks for in this question, or what the page is set to."""
    a, b = bool(SURVIVE.search(question)), bool(DAMAGE.search(question))
    return "both" if a and b else "survive" if a else "damage" if b else now


def named(question: str, answer: str, stamp: str, uniques: Callable[[], list[tuple[str, str]]]) -> tuple[list[str], list[str]]:
    """(support gems, uniques) the question names. "What do I take out for it?" looks at the last answer."""
    try:
        book = _book(stamp, uniques)
    except Exception:
        return [], []
    keys = find(question, book)
    if not any(f.startswith(("support gem", "unique")) for k in keys for f in book[k][1]) and re.search(r"\b(take out|remove|replace|swap|instead)\b", question, re.I):
        keys = find(answer, book, 8)
    pick = lambda kind: [book[k][0] for k in keys if any(f.startswith(kind) for f in book[k][1])]  # noqa: E731
    return pick("support gem")[:3], pick("unique")[:2]


def look_up(question: str, before: str, stamp: str, uniques: Callable[[], list[tuple[str, str]]]) -> str:
    """The facts for one question. ``before`` is the question before it, for "and what does that cost?"."""
    try:
        book = _book(stamp, uniques)
    except Exception:  # without Path of Building there is no game data; prices and words still work
        book = {name.lower(): (name, []) for name in (prices._load().get("items") or {})}
    names = find(question, book) or (find(before, book) if re.search(r"\b(it|its|that|this|them|one)\b", question, re.I) else [])
    out = []
    for key in names:
        name, facts = book[key]
        cost = prices.find(name)
        out.append(f"- {name}: " + " ALSO: ".join(facts or ["an item with a price"]) + (f" PRICE NOW: about {cost['words']}." if cost and name != "Divine Orb" else ""))
    low = question.lower()
    out += [f"- {text}" for word, text in WORDS.items() if re.search(rf"\b{word}(?:s|ies|ing|ed)?\b", low)]
    if PRICE.search(question) or "divine" in low or "exalt" in low:
        top = prices.top()
        if top.get("ready"):
            out.append(f"- PRICE NOW, {top['minutes']} minutes ago on poe.ninja: one divine (Divine Orb) is worth {top['divine_in_exalted']} exalted (Exalted Orbs), or {top['divine_in_chaos']} chaos (Chaos Orbs).")
        out.append("- Rare items have no list price. To price one: open In game, turn on the window, point at the item in the game and press the key.")
    return "\n".join(out)
