"""Makes the loot filter's sounds in data/voices: one coin for common money, and each rare drop saying its name.

Needs a Kokoro folder (kokoro_onnx with its model and voice file) and ffmpeg. Run with that folder's Python:
    python make_voices.py <kokoro folder>
"""
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "data" / "voices"
RATE = 44100
# Every drop worth a quarter of a divine or more on 31 Dec 2026, so a price can move and still have a voice
ITEMS = """Aldur's Legacy|Raven-Touched Shard|Omen of Chaotic Rarity|Jiquani's Thesis|Guatelitzi's Thesis|Omen of the Hunt|Omen of Chaotic Quantity|Omen of Chaotic Monsters
Omen of Chaotic Effectiveness|Omen of Secret Compartments|Omen of Light|Jiquani's Soul Core of Severing|Emergent Protection|Emergent Vigour|Quipolatl's Thesis|Omen of Chance|Emergent Possibility
Jiquani's Soul Core of Quaking|Omen of Sinistral Annulment|Omen of Sinistral Erasure|Omen of Dextral Annulment|Omen of Dextral Erasure|Omen of Whittling|Opiloti's Soul Core of Assault
Tzamoto's Soul Core of Ferocity|Greater Rune of Alacrity|Potent Liquid Ferocity|Perfect Chaos Orb|Fracturing Orb|Concentrated Liquid Isolation|Orb of Extraction|Perfect Exalted Orb|Omen of Abyssal Echoes
Jiquani's Soul Core of Malediction|Perfect Adept Rune|Ancient Potent Liquid Contempt|Perfect Stone Rune|Architect's Orb|Vaal Catalysing Infuser|Perfect Resolve Rune|Soul Core of Azcapa|Perfect Body Rune
Perfect Rebirth Rune|Perfect Robust Rune|Perfect Desert Rune|Perfect Glacial Rune|Perfect Iron Rune|Perfect Inspiration Rune|Perfect Ward Rune|Perfect Storm Rune|Perfect Charging Rune|Perfect Mind Rune
Soul Core of Jiquani|Quipolatl's Soul Core of Flow|Atziri's Soul Core of Vitality|Vaal Cultivation Orb|Astrid's Creativity|Essence of Horror|Vaal Blacksmith's Infuser|Greater Rune of Leadership
Concentrated Liquid Suffering|Core Destabiliser|Lesser Charging Rune|Bloodbound Essence|Serle's Triumph|Atziri's Soul Core of Devotion|Olroth's Saga|Omen of Reinforcements|Omen of Sanctification
Cadigan's Epiphany|Essence of Hysteria|Masterwork Rune|Uhtred's Sidereus|Uhtred's Saga|Kolr's Hunt|Orb of Annulment|Medved's Saga|Katla's Gloom|Crystallised Corruption|Concentrated Liquid Fear
Xopec's Soul Core of Power|Kamasa's Orb of Sacrifice|Omen of Dextral Crystallisation|Perfect Jeweller's Orb|Citaqualotl's Thesis|Omen of Answered Prayers|Soul Core of Quipolatl|Omen of Dextral Necromancy
Omen of Sinistral Necromancy|Soul Core of Tacati"""
FULL = ("Omen of Light", "Omen of Chance", "Omen of the Hunt")
SOUNDS_LIKE = {"Catalysing": "Catalyzing", "Destabiliser": "Destabilizer", "Crystallised": "Crystallized", "Crystallisation": "Crystallization", "Vigour": "Vigor", "Jeweller's Orb": "Jewelers",
               "Quipolatl": "Keepolahtle", "Citaqualotl": "Seetahkwalotle", "Guatelitzi": "Gwahtelitsy", "Jiquani": "Jeekwahnee", "Azcapa": "Azcahpa", "Tacati": "Tahcahtee"}


def short(item: str) -> str:
    """What the voice says: long names lose the part that is the same on every item of that kind."""
    words = item if item in FULL else re.sub(r"^Omen of ", "", item)
    words = re.sub(r"^\w+'s Soul Core of ", "Core of ", words)
    words = re.sub(r"^(Ancient |Potent |Concentrated )+", "", words)
    for a, b in SOUNDS_LIKE.items():
        words = words.replace(a, b)
    return words


def save(name: str, sound: np.ndarray, rate: int) -> float:
    """Trim the silence, fade both ends, same loudness for all, save as mp3."""
    loud = np.flatnonzero(np.abs(sound) > 0.02 * np.abs(sound).max())
    sound = sound[max(0, loud[0] - rate // 100): loud[-1] + rate // 25].astype(np.float64)
    fade = rate // 100
    sound[:fade // 4] *= np.linspace(0, 1, fade // 4)
    sound[-fade:] *= np.linspace(1, 0, fade)
    heard = sound[np.abs(sound) > 0.05 * np.abs(sound).max()]
    sound = np.clip(sound * 0.16 / np.sqrt((heard ** 2).mean()), -0.7, 0.7)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", "-ar", str(RATE), "-b:a", "96k", "-map_metadata", "-1", str(OUT / f"anvil_{name}.mp3")],
                   input=sound.astype(np.float32).tobytes(), check=True)
    return len(sound) / rate


def coin() -> np.ndarray:
    """Two quick bell notes that die away in a quarter of a second."""
    t = np.arange(int(RATE * 0.24)) / RATE
    out = np.zeros_like(t)
    for start, note in ((0.0, 1318.5), (0.055, 1975.5)):
        x = np.clip(t - start, 0, None)
        out += (t >= start) * np.exp(-x * 24) * (np.sin(2 * np.pi * note * x) + 0.25 * np.sin(4 * np.pi * note * x))
    return out


if __name__ == "__main__":
    from kokoro_onnx import Kokoro

    home, only = Path(sys.argv[1]), sys.argv[2:]
    k = Kokoro(str(home / "kokoro-v1.0.onnx"), str(home / "voices-v1.0.bin"))
    save("coin", coin(), RATE)
    jobs = {"unique": "Good unique"}
    for item in re.split(r"[|\n]", ITEMS):
        jobs["say_" + re.sub(r"[^a-z0-9]+", "_", item.lower().replace("'", "")).strip("_")] = short(item)
    for name, words in jobs.items():
        if only and name not in only:
            continue
        for speed in (1.15, 1.3, 1.45):  # faster only when the name is long
            sound, rate = k.create(words + ".", voice="af_heart", speed=speed, lang="en-us")
            long = save(name, sound, rate)
            if long <= 1.15:
                break
        print(f"{long:.2f}  {name}  {words}", flush=True)
