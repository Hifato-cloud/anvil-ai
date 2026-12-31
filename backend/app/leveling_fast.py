"""The fast leveling routes: fixed sets of skills and gear, stage by stage, next to each class's own setup.

"Walk and burn" comes from the guides linked below. The Blood Mage and Concussed Titan sets are the maker's own leveling builds.
scripts/make_leveling.py fills every skill to five supports and measures what Path of Building can count.
"""
from __future__ import annotations

from typing import Any

EZG = {"name": "EZG, Radiant Grief leveling", "url": "https://www.ezg.com/blog/path-of-exile-2-radiant-grief-leveling-build", "date": "22 Dec 2026"}
NINTH = {"name": "9SKY, Radiant Grief", "url": "https://ninthskygames.com/en/poe2/guides/radiant-grief-ritualist", "date": "Dec 2026"}
ALLIE = {"name": "Allie, all class leveling guide", "url": "https://mobalytics.gg/poe-2/builds/allie-s-all-class-radiant-grief-leveling-guide", "date": "Dec 2026"}

# The supports a guide or the maker's build puts in a skill. They go in first; the rest of the five are tested.
KIT: dict[str, list[str]] = {
    "Radiance": ["Ignite III", "Searing Flame III", "Swift Affliction II", "Fire Attunement"],
    "Candlemaker's Incinerate": ["Ignite III", "Searing Flame III"], "Incinerate": ["Ignite III", "Searing Flame III"],
    "Flameblast": ["Ignite III", "Searing Flame III", "Swift Affliction II"],
    "Frost Bomb": ["Potent Exposure", "Prolonged Duration II"], "Elemental Weakness": ["Cursed Ground"], "Withering Presence": ["Prolonged Duration II"],
    "Exsanguinate": ["Deep Cuts II", "Swift Affliction II", "Pure Brutality", "Heft"], "Life Remnants": ["Abundant Remnants II", "Harmonic Remnants II", "Remnant Resonance"],
    "Temporal Chains": ["Slow Potency", "Ritualistic Curse", "Magnified Area II", "Wasting Hex"], "Unleash": ["Rapid Casting II", "Reprieve"],
    "Bloodied Blade": ["Rapid Attacks I", "Brutality I"], "Charged Slash": ["Lightning Attunement", "Close Combat I"],
    "Guillotine": ["Brutality II", "Fist of War III", "Deep Cuts II"],
    "Forge Hammer": ["Fist of War III", "Elemental Penetration", "Elemental Armament II", "Close Combat II", "Efficiency II"],
    "Earthshatter": ["Close Combat II", "Rapid Attacks II", "Aftershock II", "Elemental Penetration", "Efficiency II"],
    "Viper Strike": ["Escalating Poison"], "Blade of Night": ["Find Weakness", "Lightning Attunement"], "Shadow Assault": ["Close Combat I", "Rapid Attacks I"],
    "Ethereal Knives": ["Brutality I"], "Shroud": ["Conceal", "Resilient Shades I"], "Ghost Dance": ["Cooldown Recovery II"],
    "Eviscerate": ["Close Combat II", "Heightened Charges", "Chaos Attunement"], "Earthrend": ["Frenzied Riposte", "Charge Profusion II"],
    "Herald of Ice": ["Magnified Area II", "Culling Strike II"], "Into The Shadows": ["Cooldown Recovery II", "Resilient Shades II"],
}
ROLES = {"main": "Main", "clear": "Packs", "boss": "Bosses", "shout": "Shout", "curse": "Curse and mark", "on": "Always on", "move": "Move", "safe": "Stay alive"}

_FROST = ("Frost Bomb", "boss", "Drop it on bosses and big packs first: enemies take more fire damage")
_WEAK = ("Elemental Weakness", "curse", "Curse bosses, then burn them")
_WITHER = ("Withering Presence", "on", "Withers everything near you by itself")
_ORB = ("Solar Orb", "boss", "Comes from the staff. Put it on a boss: it keeps setting it on fire")
_BEAM = ("Candlemaker's Incinerate", "boss", "Comes from the gloves. Hold it on bosses until it is at full power")
_BLAST = ("Flameblast", "boss", "Aim it at your Solar Orb for a big hit")
_WALK_HOW = ["Walk through packs. The helmet sets everything near you on fire, so keep moving and do not stop to fight.",
             "Bosses: curse, Frost Bomb, Solar Orb next to it, then hold Incinerate."]
_WALK_GEAR = [("Weapon", "The Searing Touch", "Much stronger burn, and Solar Orb"), ("Helmet", "Radiant Grief", "This is the build: it gives you Radiance"), ("Body", "Tabula Rasa", "Optional, for its six jewel sockets. Any body armour with life works"),
              ("Gloves", "Candlemaker", "Gives you Incinerate for bosses"), ("Boots", "Wanderlust", "Speed, and nothing slows you"), ("Amulet", "Surefooted Sigil", "Longer dodge rolls, Dexterity and life"),
              ("Ring", "Cracklecreep", "Your fire jumps to the next enemy"), ("Ring", "", "A ring with cold and lightning resistance")]

# gear: (slot, unique name or "", why or what to look for). rare: what Path of Building tests in that slot when it is not a unique.
STAGES: dict[str, dict[str, Any]] = {
    "walk16": {"level": 16, "name": "Walk and burn", "how": _WALK_HOW, "skills": [("Radiance", "main", "Comes from the helmet. It burns everything near you while you walk"), _BEAM, _ORB, _FROST, _WITHER, _WEAK],
               "gear": [*_WALK_GEAR, ("Belt", "Keelhaul", "Fills your flasks by itself")],
               "tips": ["Radiant Grief comes with Radiance at different levels. A level 9 one stops getting better at about level 31; look for level 18 or more and it lasts."]},
    "walk31": {"level": 31, "name": "Walk and burn", "how": _WALK_HOW, "skills": [("Radiance", "main", "Comes from the helmet. It burns everything near you while you walk"), _BEAM, _ORB, _FROST, _WITHER, _WEAK],
               "gear": [*_WALK_GEAR, ("Belt", "Keelhaul", "Fills your flasks by itself")],
               "tips": ["Damage feels low? Look at the level of Radiance on your helmet first. You want level 18 or more."]},
    "walk45": {"level": 45, "name": "Walk and burn", "how": _WALK_HOW, "skills": [("Radiance", "main", "Comes from the helmet. It burns everything near you while you walk"), _BEAM, _ORB, _BLAST, _FROST, _WITHER, _WEAK],
               "gear": [*_WALK_GEAR, ("Belt", "Solerai's Radiance", "Bigger light, so a bigger burn, and it burns faster")], "tips": []},
    "blood1": {"level": 1, "name": "Swords", "how": ["Charged Slash for packs, Bloodied Blade up close.", "Drink a flask when enemies are close: Keelhaul throws out a Geyser."], "uncounted": True,
               "skills": [("Bloodied Blade", "main", "Your hit up close"), ("Charged Slash", "clear", "Lightning for packs")],
               "gear": [("Weapon", "Bluetongue", "Your sword skills keep working with no mana, and hit much harder when mana is low"), ("Off hand", "Bluetongue", "A second one"), ("Helmet", "Horns of Brynden", "Strength and Rage"),
                        ("Body", "Tabula Rasa", "Six jewel sockets: with cheap damage jewels it tested 50% or more stronger"), ("Gloves", "Facebreaker", "Strong punches when both hands are empty"), ("Boots", "Wanderlust", "Speed, and nothing slows you"),
                        ("Amulet", "Surefooted Sigil", "Longer dodge rolls, Dexterity and life"), ("Ring", "Blackheart", "Wear two"), ("Belt", "Keelhaul", "Geyser when you use a flask")],
               "tips": ["The Bluetongue sword also gives you Parry."]},
    "blood49": {"level": 49, "name": "Exsanguinate", "how": ["Point at the pack and cast Exsanguinate. The blood jumps from enemy to enemy and keeps hurting them.", "Pick up Life Remnants to heal: your skills cost life now."], "uncounted": True,
                "skills": [("Exsanguinate", "main", "Your damage from now on. It comes from the Blood Mage ascendancy"), ("Life Remnants", "safe", "Enemies you kill drop life for you"), _WITHER,
                           ("Temporal Chains", "curse", "Put it in Blasphemy, so everything near you is slow")],
                "gear": [("Weapon", "", "A bleed staff: \"Physical Spell Hits inflict Bleeding\", more Spell Damage and + levels to Physical Spell Skills"), ("Helmet", "Crown of the Victor", "+1 to all skills, life and mana for each kill"),
                         ("Body", "The Covenant", "Lots of life, and your spells heal you"), ("Gloves", "Nightscale", ""), ("Boots", "Bushwhack", ""), ("Amulet", "Hinekora's Will", ""), ("Ring", "", "Two rings with life and resistances"), ("Belt", "", "Life and resistances")],
                "rare": {"Weapon": ("Staff", ("Physical Spell Hits inflict Bleeding", "54% more Spell Damage", "+163 to maximum Mana", "41% increased Critical Spell Damage Bonus", "+4 to Level of all Physical Spell Skills"))},
                "tips": ["You need the Blood Mage ascendancy. Not done your trials yet? Stay on walk and burn until you are."]},
    "blood80": {"level": 80, "name": "Exsanguinate", "how": ["Same as before, now with Unleash: use it, then Exsanguinate goes off more than once."], "uncounted": True,
                "skills": [("Exsanguinate", "main", "Same skill. Try Considered Casting in it now"), ("Unleash", "boss", "Use it before Exsanguinate"), ("Life Remnants", "safe", "Enemies you kill drop life for you"), _WITHER,
                           ("Temporal Chains", "curse", "Put it in Blasphemy, so everything near you is slow")],
                "gear": [("Weapon", "", "A better bleed staff, same stats as before with higher numbers"), ("Helmet", "", "Life, resistances and spell critical hits"), ("Body", "Morior Invictus", "Strong all round"),
                         ("Gloves", "", "Life and resistances"), ("Boots", "", "30% movement speed, life and resistances"), ("Amulet", "", "+ levels to Physical Spell Skills"), ("Ring", "", "Two rings with cast speed and resistances"), ("Belt", "", "Life and resistances")],
                "rare": {"Weapon": ("Staff", ("Physical Spell Hits inflict Bleeding", "54% more Spell Damage", "+163 to maximum Mana", "41% increased Critical Spell Damage Bonus", "+4 to Level of all Physical Spell Skills"))}, "tips": []},
    "titan1": {"level": 1, "name": "Punch", "how": ["Keep both hands empty: Facebreaker lets you use mace skills with your fists.", "Rolling Slam into packs, Guillotine on anything big: it finishes enemies that are low."], "uncounted": True,
               "skills": [("Rolling Slam", "main", "Rolls through packs"), ("Guillotine", "boss", "Comes from Apron of Emiran. A huge bleed, and it finishes enemies that are low")],
               "gear": [("Weapon", "", "Nothing. Leave both hands empty"), ("Body", "Apron of Emiran", "Gives you Guillotine"), ("Gloves", "Facebreaker", "Your fists are the weapon. Strength makes them stronger"), ("Boots", "Seven-League Step", "The fastest boots at level 1"),
                        ("Amulet", "Surefooted Sigil", "Longer dodge rolls, Dexterity and life"), ("Ring", "", "Two rings with added damage or life"), ("Belt", "Keelhaul", "Geyser when you use a flask")], "tips": []},
    "titan16": {"level": 16, "name": "Walk and burn", "how": _WALK_HOW[:1] + ["Bosses: curse, Frost Bomb, then hold Incinerate."],
                "skills": [("Radiance", "main", "Comes from the helmet. It burns everything near you while you walk"), ("Incinerate", "boss", "Hold it on bosses"), _FROST, ("Spirits of Solerai", "on", "Fire spirits help when you cast fire spells"), _WITHER, _WEAK],
                "gear": [("Helmet", "Radiant Grief", "This is the build: it gives you Radiance"), ("Body", "The Rat Cage", "Lots of life"), ("Gloves", "", "Life and resistances"), ("Boots", "Seven-League Step", "Speed"), ("Amulet", "Yoke of Suffering", ""),
                         ("Ring", "", "Two Topaz Rings"), ("Belt", "Keelhaul", "Fills your flasks by itself")], "tips": []},
    "titan45": {"level": 45, "name": "Walk and burn", "how": _WALK_HOW[:1] + ["Bosses: curse, Frost Bomb, then Flameblast (from 52) or Incinerate."],
                "skills": [("Radiance", "main", "Comes from the helmet. It burns everything near you while you walk"), ("Flameblast", "boss", "A big fire hit for bosses"), ("Incinerate", "boss", "Hold it on bosses"), _FROST, ("Spirits of Solerai", "on", "Fire spirits help when you cast fire spells"), _WITHER, _WEAK],
                "gear": [("Helmet", "Radiant Grief", "This is the build: it gives you Radiance"), ("Body", "Perfidy", ""), ("Gloves", "", "Life and resistances"), ("Boots", "Seven-League Step", "Speed"), ("Amulet", "Xoph's Blood", ""),
                         ("Ring", "", "Two rings with resistances"), ("Belt", "Solerai's Radiance", "Bigger light, so a bigger burn, and it burns faster")], "tips": []},
    "titan60": {"level": 60, "name": "Concussed Titan", "how": ["Infernal Cry, then Forge Hammer. Use Earthshatter for packs."], "uncounted": True,
                "skills": [("Forge Hammer", "main", "Your big hit"), ("Earthshatter", "clear", "Spikes for packs"), ("Infernal Cry", "shout", "Shout before Forge Hammer"), ("Ancestral Cry", "shout", "Shout to make your slams stronger"), ("War Banner", "boss", "Put it down on bosses"),
                           ("Herald of Thunder", "on", "Leave it on"), ("Temporal Chains", "curse", "Put it in Blasphemy, so everything near you is slow")],
                "gear": [("Weapon", "Marohi Erqi", "A huge, slow hit"), ("Gloves", "Treefingers", ""), ("Boots", "Decree of Flight", ""), ("Amulet", "Surefooted Sigil", "Longer dodge rolls, Dexterity and life"),
                         ("Helmet", "", "Life and resistances"), ("Body", "", "Life and resistances"), ("Ring", "", "Two rings with life and resistances"), ("Belt", "", "Life and resistances")], "tips": []},
}

# The level where the class's own skill does about twice the damage of the walking burn, measured in Path of Building
HANDOVER = {"Ranger": 31, "Sorceress": 31, "Warrior": 41, "Duelist": 41, "Shadow": 41, "Mercenary": 52, "Monk": 52, "Huntress": 60, "Druid": 60}
MAKER = {
    "Witch": ("Blood Mage, start to 80", "The maker's own leveling build, copied as it is: swords, then walk and burn, then Exsanguinate.", [("blood1", 15), ("walk16", 30), ("walk31", 44), ("walk45", 48), ("blood49", 79), ("blood80", 80)]),
    "Warrior": ("Concussed Titan", "The maker's own leveling build, copied as it is: fists, then walk and burn, then Forge Hammer.", [("titan1", 15), ("titan16", 44), ("titan45", 59), ("titan60", 80)]),
}


def walk(last: int) -> list[tuple[str, int]]:
    """The walk and burn stages up to this level."""
    return [(s, min(end, last)) for s, end in (("walk16", 30), ("walk31", 44), ("walk45", 80)) if STAGES[s]["level"] <= last]
