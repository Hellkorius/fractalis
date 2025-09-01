from __future__ import annotations

import random
from typing import Dict, Any, List, Optional

POWER_WORDS = [
    "Secret", "Hidden", "Banned", "New", "Wild", "Real", "True",
    "Surprising", "Fast", "Cheaper", "Bigger", "Risky", "Underrated",
]


def make_title_variants(seed: str, k: int = 10, llm: Optional[str] = None, model: Optional[str] = None, voice_pack: Optional[str] = None) -> List[str]:
    if llm == "claude":
        try:
            from .llm import gen_sigils_with_claude
            specs = gen_sigils_with_claude(seed, k=k, model=model, voice_pack=voice_pack)
            return [s.get("title", "").strip() for s in specs if s.get("title")]
        except Exception:
            pass
    random.seed(hash((seed, "title")) & 0xFFFFFFFF)
    variants = []
    for i in range(k):
        n = random.randint(2, 9)
        pw = random.choice(POWER_WORDS)
        form = random.choice([
            f"{n} {seed} Facts {pw}",
            f"{seed} {pw} {n} Things",
            f"{seed}: {n} Things You Didn\'t Know",
            f"{n} Changes in {seed}",
            f"{seed} vs Time: {n} Swings",
        ])
        variants.append(form)
    return variants


def make_thumb_specs(seed: str, titles: List[str], llm: Optional[str] = None, model: Optional[str] = None, voice_pack: Optional[str] = None) -> List[Dict[str, Any]]:
    if llm == "claude":
        try:
            from .llm import gen_sigils_with_claude
            return gen_sigils_with_claude(seed, k=len(titles), model=model, voice_pack=voice_pack)
        except Exception:
            pass
    # No image generation; return specs a renderer can use
    specs = []
    random.seed(hash((seed, "thumb")) & 0xFFFFFFFF)
    for t in titles:
        specs.append({
            "title": t,
            "warm_cool": random.choice(["warm", "cool"]),
            "words": min(5, len(t.split())),
            "big_number": any(token.isdigit() for token in t.split()),
            "subject": seed,
        })
    return specs
