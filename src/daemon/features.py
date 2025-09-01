from __future__ import annotations

from typing import Dict, Any


def bin_number(x: float, edges=(0, 5, 10, 15, 20, 30, 60)) -> str:
    for i in range(len(edges) - 1):
        if edges[i] <= x < edges[i + 1]:
            return f"{edges[i]}-{edges[i+1]}"
    return f"{edges[-1]}+"


def extract_features(item: Dict[str, Any]) -> Dict[str, float]:
    # item has: template_id, hook_len, beats_per_min, num_density, proper_noun_density,
    # title_has_number, title_len, thumb_warm_cool, thumb_words, post_hour, platform
    f: Dict[str, float] = {}

    def onehot(name: str, val: str):
        f[f"{name}={val}"] = 1.0

    # Categorical
    onehot("template", str(item.get("template_id", "0")))
    onehot("platform", str(item.get("platform", "shorts")))
    onehot("thumb_wc", str(item.get("thumb_warm_cool", "warm")))
    onehot("title_num", "y" if item.get("title_has_number", False) else "n")

    # Binned numeric → onehot bins
    onehot("hook_len", bin_number(float(item.get("hook_len", 1.5)), (0, 0.8, 1.5, 2.5)))
    onehot("beats_min", bin_number(float(item.get("beats_per_min", 40.0)), (0, 30, 45, 60, 90)))
    onehot("title_len", bin_number(float(item.get("title_len", 40)), (0, 20, 35, 55, 80)))
    onehot("words_thumb", bin_number(float(item.get("thumb_words", 4)), (0, 2, 4, 6, 10)))
    onehot("post_hr", str(int(item.get("post_hour", 12))))
    onehot("num_density", bin_number(float(item.get("num_density", 0.1)) * 60, (0, 1, 2, 3, 5)))
    onehot("pn_density", bin_number(float(item.get("proper_noun_density", 0.1)) * 60, (0, 1, 2, 3, 5)))

    return f

