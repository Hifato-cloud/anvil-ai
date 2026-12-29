"""One best pick for an advice question: what to do, before and after, the price and the steps. Every number comes from the tests, not from the AI."""
from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from app import know, prices

Row = dict[str, Any]
ASK = "What do you want most: more damage, more EHP (harder to kill), or both?"
ASK_BUDGET = "What's your budget? Type a number of divines, like 20. Or say \"no limit\", or \"skip\" to see cheap ideas first."
USUAL = 5.0  # divines: the first pick when the player names no budget. Bigger budgets are always shown under it
LEVELS = (5.0, 50.0, 200.0, 800.0, float("inf"))
NO_LIMIT = re.compile(r"\b(unlimited|no (?:budget )?limit|any price|money is no|price (?:does not|doesn't) matter|best in slot|bis)\b", re.I)
MONEY = re.compile(r"(\d+(?:[.,]\d+)?)\s*(divines?|divs?|exalted|exalts?|ex|chaos)\b", re.I)
BUY = re.compile(r"\b(buy|budget|spend|afford|purchase)\b", re.I)
WANT = re.compile(r"\b(upgrades?|better|improve|stronger|fix|cheap\w*|best pick|need more|want more|help me)\b", re.I)
# Text that changes how a build plays. Path of Building may count the gain and miss the cost
TWIST = re.compile(r"\b(cannot|can't|instead of|before Life|have no|converts? \d+%|Converted to|is 0|lose \d+%)\b", re.I)
CEILING = re.compile(r"\b(ceiling|most (?:dps|damage|ehp)|max(?:imum)? (?:dps|damage|ehp)|highest (?:dps|damage|ehp)|how far can|full potential|best possible)\b", re.I)
FACT = re.compile(r"^\s*(what does|what is|what's|whats|how much|does|do i|is|are|why|how does|what do)\b", re.I)
ODD = re.compile(r"\b(contrarian|off.?meta|unusual|weird|underrated|overlooked|nobody (?:else )?(?:uses|plays)|something different)\b", re.I)


def budget(text: str, earlier: list[str]) -> float | None:
    """The budget in divines, from this question or the last one that named one."""
    for said in (text, *reversed(earlier)):
        said = re.sub(r"^\s*(\d+(?:[.,]\d+)?)\s*$", r"\1 divines", said)  # a number alone answers ASK_BUDGET
        if NO_LIMIT.search(said):
            return float("inf")
        found = MONEY.search(said)
        if found:
            amount, unit, rates = float(re.sub(r",(?=\d{3}$)", "", found[1]).replace(",", ".")), found[2].lower(), prices.rates()
            if unit.startswith("div"):
                return amount
            per = rates.get("chaos" if unit == "chaos" else "exalted")
            return amount / per if per else None
    return None


def wants(text: str, last: str) -> bool:
    """Whether the player asks what to change, not what something is."""
    if last.strip() in (ASK, ASK_BUDGET) or ODD.search(text) or BUY.search(text) or NO_LIMIT.search(text):
        return True
    return not FACT.search(text) and bool(WANT.search(text) or know.SURVIVE.search(text) or know.DAMAGE.search(text))


def ask_budget(text: str, history: list[dict[str, str]]) -> bool:
    """Ask once in a chat, when the player wants more damage or EHP or wants to buy, and never named a budget."""
    mine = [str(m.get("content", "")) for m in history if m.get("role") == "user"]
    asked = any(str(m.get("content", "")).strip() == ASK_BUDGET for m in history)
    last = next((str(m.get("content", "")).strip() for m in reversed(history) if m.get("role") == "assistant"), "")
    goal = know.SURVIVE.search(text) or know.DAMAGE.search(text) or BUY.search(text) or last == ASK
    return bool(goal) and not asked and not ODD.search(text) and budget(text, mine) is None


def unclear(text: str, last: str) -> bool:
    """A short "make it better" with no goal, budget or name in it: ask once, do not guess."""
    return (last.strip() not in (ASK, ASK_BUDGET) and len(text.split()) <= 8 and bool(re.search(r"\b(better|improve|upgrade|help|stronger)\b", text, re.I))
            and not (know.SURVIVE.search(text) or know.DAMAGE.search(text) or MONEY.search(text) or NO_LIMIT.search(text) or BUY.search(text) or ODD.search(text)
                     or re.search(r"\b(strength|dexterity|intelligence|spirit|resist\w*|cheap\w*|mana|life|speed)\b", text, re.I) or FACT.search(text)))


def _twist(row: Row, uniques: dict[str, str]) -> bool:
    return min(row["dps"], row["ehp"]) < -15 or row["kind"] == "Unique" and (
        str(row.get("slot")).startswith("Weapon") or bool(TWIST.search(uniques.get(row.get("name", ""), ""))))


def more(result: Row, first: Row, most: float | None, worth: Callable[[Row], float], uniques: dict[str, str]) -> str:
    """The best single buy at each bigger budget, only where it beats everything cheaper."""
    start = USUAL if most is None else most
    best, lines = worth(first), []
    for top in LEVELS:
        if top <= start:
            continue
        rows = [r for r in result.get("value", []) if start < r["price"]["div"] <= top and worth(r) > best * 1.1 and not _twist(r, uniques)]
        if rows:
            row = max(rows, key=worth)
            best = worth(row)
            lines.append(("No limit" if top == float("inf") else f"Up to {top:.0f} divines") + f": {row['do']}. DPS {row['dps']:+}%, EHP {row['ehp']:+}%. {row['price']['words']}.")
        start = top
    if lines:
        return "With more to spend:\n" + "\n".join(lines) + "\nAsk \"what is my ceiling?\" to see how far this build can go."
    return "" if most == float("inf") else "With more to spend: I found no single item with a known price that beats this one."


def pick(result: Row, text: str, most: float | None, worth: Callable[[Row], float], uniques: dict[str, str]) -> Row | None:
    """The one change to do first. With a budget, only changes that are free or have a price inside it, if there are any.
    A unique that changes how the build plays, or a big loss on the other side, comes first only when nothing else helps."""
    named, most = most is not None, USUAL if most is None else most
    twist = lambda r: _twist(r, uniques)
    free = [] if BUY.search(text) else [r for r in result["free"] if "other skill" not in r["kind"]]
    paid = [r for r in [*result.get("value", []), *result["cheap"], *result["big"]] if "other skill" not in r["kind"]]
    if ODD.search(text):  # little asked for, but it tested well: the cheapest gain among uniques
        odd = [r for r in result.get("value", []) if r["kind"] == "Unique" and worth(r) >= 10 and r["price"]["div"] <= most]
        if odd:
            return max(odd, key=lambda r: (not twist(r), r["price"]["per"]))
    inside = [r for r in paid if r.get("price") and r["price"]["div"] <= most]
    unknown = [r for r in paid if not r.get("price")]
    paid = [*inside, *unknown] if not named or not any(worth(r) >= 1 and not twist(r) for r in inside) else inside
    rows = [r for r in [*free, *paid] if worth(r) >= 1]
    return max(rows, key=lambda r: (not twist(r), worth(r)), default=None)


def rest(text: str) -> str:
    """The question without its goal and budget, to see whether anything else was asked."""
    return know.DAMAGE.sub(" ", know.SURVIVE.sub(" ", MONEY.sub(" ", text)))


def plain(do: str) -> str:
    """"Amulet: A instead of B" -> "Take out B and put in A"."""
    if found := re.search(r"^(?:[^:]+: )?(.+?) instead of (.+)$", do):
        new, old = found[1], found[2]
        return f"Put in {new}" if old in ("nothing", "an empty socket") else f"Take out {old} and put in {new}" if not new.startswith("Anoint ") else f"{new}. It replaces {old}"
    if found := re.search(r"^(?:([^:]+): )?swap (.+) for (.+)$", do):
        return f"Take out {found[2]} and put in {found[3]}" + (f" ({found[1]})" if found[1] else "")
    return do


def words(row: Row, you: Row, most: float | None, odd: bool, about: str = "") -> tuple[str, str]:
    """(the pick with its numbers, the steps)."""
    def change(now: float, by: float) -> str:
        return f"{now:,.0f} to about {now * (1 + by / 100):,.0f} ({by:+}%)"
    rare, free = row["kind"] in ("Rare gear", "Jewel"), not row.get("price") and row["kind"] not in ("Rare gear", "Jewel", "Unique", "Anoint")
    price = row["price"]["words"] + (", only a few for sale" if row["price"].get("few") else "") + (f" (it was {row['price']['was']})" if row["price"].get("was") else "") if row.get("price") else (
        "free or nearly free" if free else "no list price for rare items, so look at what is for sale" if rare else "no price found")
    if most is not None and not row.get("price") and rare:
        price += ". Nothing with a known price inside your budget tested better"
    top = [("An odd one that tested well for its price: " if odd else "My pick: ") + row["do"] + ".",
           f"DPS: {change(you['dps'], row['dps'])}", f"EHP: {change(you['ehp'], row['ehp'])}", f"Price: {price}.",
           "Tested on your build in Path of Building, not a guess."]
    if most is None and not free:
        top.append("You named no budget, so this is the cheap way first." if row.get("price") else "You named no budget. Tell me yours to see picks with a known price.")
    if row.get("loses"):
        top.insert(3, "You lose: " + ", ".join(row["loses"]) + ".")
    if max(row["dps"], row["ehp"]) >= 50:
        top.append("That is a very big number, so try it in Path of Building before you pay.")
    if about:
        top.append("\n" + about)
    steps = []
    if row["kind"] == "Anoint":
        steps.append("Get " + ", ".join(row.get("recipe") or []) + ".")
    elif not free:
        steps.append("Press Find on trade on the card below and check the price." if row.get("spec") else "Find it on the trade site and check the price.")
    steps += [plain(row["do"]) + ".", "Copy your new build code, then press Update my build to see the real result."]
    return "\n".join(top), "What to do:\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
