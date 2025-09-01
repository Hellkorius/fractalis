from __future__ import annotations

import math
import random
from typing import List, Tuple


class ThompsonBandit:
    """
    Bernoulli Thompson Sampling for CTR selection among K variants.
    Maintains alpha/beta counts, returns index to try next.
    """

    def __init__(self, k: int):
        assert k > 0
        self.alpha = [1.0] * k
        self.beta = [1.0] * k

    def update(self, i: int, clicks: int, impressions: int):
        if impressions < clicks:
            impressions = clicks
        self.alpha[i] += clicks
        self.beta[i] += max(0, impressions - clicks)

    def select(self) -> int:
        samples = [random.gammavariate(self.alpha[i], 1) / (random.gammavariate(self.beta[i], 1)) for i in range(len(self.alpha))]
        return max(range(len(samples)), key=lambda i: samples[i])

    def get_params(self) -> List[Tuple[float, float]]:
        return list(zip(self.alpha, self.beta))

