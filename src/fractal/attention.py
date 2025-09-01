from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, Any, Tuple


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def reward_from_row(row: Dict[str, Any]) -> float:
    # Accept 'reward' or compute from ctr/completion/rewatch
    if "reward" in row and str(row["reward"]).strip() != "":
        try:
            return float(row["reward"])
        except Exception:
            pass
    ctr = float(row.get("ctr", row.get("clicks", 0)))
    impressions = float(row.get("impressions", 1))
    if ctr > 1 and impressions > 0:
        ctr = ctr / impressions
    elif ctr > 1:
        ctr = 0.0
    completion = float(row.get("completion", row.get("completion_rate", 0.0)))
    if completion > 1:
        completion = completion / 100.0
    rewatch = float(row.get("rewatch", row.get("rewatch_rate", 1.0)))
    if rewatch > 2:
        rewatch = 2.0
    return clamp(0.4 * ctr + 0.4 * completion + 0.2 * (rewatch / 2.0), 0.0, 1.0)


def julia_bins(c_re: float, c_im: float) -> Tuple[str, str]:
    import math
    r = math.hypot(c_re, c_im)
    # radial bins
    if r < 0.2:
        ring = "r0"
    elif r < 0.4:
        ring = "r1"
    elif r < 0.6:
        ring = "r2"
    elif r < 0.8:
        ring = "r3"
    else:
        ring = "r4"
    quad = ("+" if c_re >= 0 else "-") + ("+" if c_im >= 0 else "-")
    return ring, quad


def mandel_bins(cx: float, cy: float) -> Tuple[str, str]:
    # coarse 3x3 bins in interesting region
    def bin1(v: float, edges=(-1.5, -0.5, 0.5)):
        if v < edges[0]:
            return "b0"
        if v < edges[1]:
            return "b1"
        if v < edges[2]:
            return "b2"
        return "b3"
    return bin1(cx), bin1(cy, (-1.0, 0.0, 1.0))


@dataclass
class Priors:
    # simple mean reward per categorical value
    counts: Dict[str, int]
    sums: Dict[str, float]

    @classmethod
    def empty(cls) -> "Priors":
        return cls(counts={}, sums={})

    def to_dict(self) -> Dict[str, Any]:
        return {"counts": self.counts, "sums": self.sums}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Priors":
        return cls(counts={k: int(v) for k, v in d.get("counts", {}).items()}, sums={k: float(v) for k, v in d.get("sums", {}).items()})

    def mu(self, key: str, default: float = 0.5) -> float:
        n = self.counts.get(key, 0)
        if n == 0:
            return default
        return self.sums.get(key, 0.0) / n

    def update_key(self, key: str, r: float) -> None:
        self.counts[key] = self.counts.get(key, 0) + 1
        self.sums[key] = self.sums.get(key, 0.0) + r

    def update_from_meta(self, meta: Dict[str, Any], reward: float) -> None:
        p = meta.get("params", {})
        kind = p.get("kind", "julia")
        palette = p.get("palette", "neon")
        sym = int(p.get("sym", 1))
        self.update_key(f"kind:{kind}", reward)
        self.update_key(f"palette:{palette}", reward)
        self.update_key(f"sym:{sym}", reward)
        if kind == "julia":
            ring, quad = julia_bins(float(p.get("c_re", 0.0)), float(p.get("c_im", 0.0)))
            self.update_key(f"julia_ring:{ring}", reward)
            self.update_key(f"julia_quad:{quad}", reward)
        else:
            xb, yb = mandel_bins(float(p.get("center_x", -0.5)), float(p.get("center_y", 0.0)))
            self.update_key(f"mandel_x:{xb}", reward)
            self.update_key(f"mandel_y:{yb}", reward)


def load_priors(path: Path) -> Priors:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        return Priors.from_dict(data)
    return Priors.empty()


def save_priors(path: Path, priors: Priors) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(priors.to_dict(), indent=2), encoding="utf-8")


def weighted_choice(items: Dict[str, float], default_mu: float = 0.5, temperature: float = 0.5) -> str:
    # Convert mean rewards to softmax weights with temperature
    import math, random
    keys = list(items.keys())
    vals = [items[k] for k in keys]
    # Shift to avoid extreme zeros
    logits = [v / max(1e-6, temperature) for v in vals]
    m = max(logits)
    exps = [math.exp(l - m) for l in logits]
    s = sum(exps)
    if s <= 0:
        return random.choice(keys)
    probs = [e / s for e in exps]
    r = random.random()
    acc = 0.0
    for k, p in zip(keys, probs):
        acc += p
        if r <= acc:
            return k
    return keys[-1]

