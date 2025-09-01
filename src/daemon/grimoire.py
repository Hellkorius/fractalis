from __future__ import annotations

import random
from typing import Dict, Any, List, Optional


RITUALS = [
    {"id": "myth_fact", "name": "Myth vs Fact", "beats": 8, "interrupt_max": 1.2},
    {"id": "three_takeaways", "name": "Three Takeaways", "beats": 9, "interrupt_max": 1.1},
    {"id": "timeline", "name": "Timeline", "beats": 10, "interrupt_max": 1.0},
    {"id": "versus", "name": "Versus", "beats": 8, "interrupt_max": 1.2},
    {"id": "price_change", "name": "Price Change", "beats": 8, "interrupt_max": 1.2},
    {"id": "chart_explainer", "name": "Chart Explainer", "beats": 9, "interrupt_max": 1.1},
    {"id": "leaderboard", "name": "Leaderboard", "beats": 8, "interrupt_max": 1.2},
    {"id": "did_you_know", "name": "Did You Know?", "beats": 8, "interrupt_max": 1.2},
]


OPEN_LOOP_PROMISES = [
    "the twist comes at the end",
    "the third point will flip it",
    "the catch is not what you think",
    "the last one is a trap",
]


def make_beats(seed: str, ritual_id: str, platform: str = "shorts", llm: Optional[str] = None, model: Optional[str] = None, voice_pack: Optional[str] = None) -> Dict[str, Any]:
    if llm == "claude":
        try:
            from .llm import gen_beats_with_claude
            return gen_beats_with_claude(seed, ritual_id, platform=platform, model=model, voice_pack=voice_pack)
        except Exception:
            # Fallback to deterministic beats
            pass
    random.seed(hash((seed, ritual_id)) & 0xFFFFFFFF)
    ritual = next((r for r in RITUALS if r["id"] == ritual_id), RITUALS[0])
    beats: List[Dict[str, Any]] = []
    # Hook (≤2.3s)
    hook = {
        "t": f"{seed}: {random.choice(['here\'s the real story', 'what they don\'t say', 'three things to know'])}",
        "len": 2.3,
        "interrupt": True,
    }
    beats.append(hook)
    # Promise
    beats.append({"t": random.choice(OPEN_LOOP_PROMISES), "len": 1.5, "interrupt": True})
    # Tiles
    for i in range(ritual["beats"] - 4):
        beats.append({
            "t": f"{i+1}. {seed} {random.choice(['number', 'name', 'move'])}",
            "len": 1.1,
            "interrupt": True,
        })
    # Payoff
    beats.append({"t": f"Payoff: {seed} {random.choice(['wins', 'fails', 'changes price'])}", "len": 2.0, "interrupt": True})
    # Loop line
    beats.append({"t": f"So, {seed}…", "len": 0.7, "interrupt": False, "loop_hint": True})

    return {
        "seed": seed,
        "ritual": ritual,
        "beats": beats,
        "constraints": {
            "interrupt_max": ritual["interrupt_max"],
            "min_numbers_per_10s": 1,
            "min_nouns_per_10s": 1,
            "reading_grade_max": 6,
        },
    }
