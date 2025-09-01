from __future__ import annotations

from typing import Dict, Iterable, Tuple


class RewardModel:
    """
    Lightweight feature → uplift model.
    Stores mean reward per onehot feature and backs off to global mean.
    Reward is a scalar R (e.g., normalized blend of CTR, retention).
    """

    def __init__(self):
        self.global_sum = 0.0
        self.global_n = 0
        self.feat_sum: Dict[str, float] = {}
        self.feat_n: Dict[str, int] = {}

    def update(self, features: Dict[str, float], reward: float):
        self.global_sum += reward
        self.global_n += 1
        for k, v in features.items():
            if v <= 0:
                continue
            self.feat_sum[k] = self.feat_sum.get(k, 0.0) + reward
            self.feat_n[k] = self.feat_n.get(k, 0) + 1

    def predict(self, features: Dict[str, float]) -> float:
        base = (self.global_sum / self.global_n) if self.global_n else 0.5
        if not features:
            return base
        contribs = []
        for k, v in features.items():
            if v <= 0:
                continue
            n = self.feat_n.get(k, 0)
            if n == 0:
                continue
            mu = self.feat_sum.get(k, 0.0) / n
            # simple shrinkage toward global mean
            weight = min(1.0, n / 50.0)
            contribs.append(base * (1 - weight) + mu * weight)
        if not contribs:
            return base
        return sum(contribs) / len(contribs)

    def to_dict(self) -> Dict:
        return {
            "global_sum": self.global_sum,
            "global_n": self.global_n,
            "feat_sum": self.feat_sum,
            "feat_n": self.feat_n,
        }

    @classmethod
    def from_dict(cls, d: Dict) -> "RewardModel":
        m = cls()
        m.global_sum = float(d.get("global_sum", 0.0))
        m.global_n = int(d.get("global_n", 0))
        m.feat_sum = {str(k): float(v) for k, v in d.get("feat_sum", {}).items()}
        m.feat_n = {str(k): int(v) for k, v in d.get("feat_n", {}).items()}
        return m

