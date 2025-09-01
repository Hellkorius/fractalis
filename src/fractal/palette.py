from __future__ import annotations

from typing import Tuple


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp3(a: Tuple[int, int, int], b: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    return (
        int(lerp(a[0], b[0], t)),
        int(lerp(a[1], b[1], t)),
        int(lerp(a[2], b[2], t)),
    )


def gradient(t: float, scheme: str = "neon") -> Tuple[int, int, int]:
    t = t % 1.0
    if scheme == "neon":
        stops = [
            (0.00, (20, 20, 30)),
            (0.25, (0, 210, 255)),
            (0.50, (255, 0, 200)),
            (0.75, (255, 200, 0)),
            (1.00, (20, 20, 30)),
        ]
    elif scheme == "sunset":
        stops = [
            (0.00, (10, 10, 30)),
            (0.25, (80, 20, 120)),
            (0.50, (200, 70, 30)),
            (0.75, (255, 180, 60)),
            (1.00, (10, 10, 30)),
        ]
    else:
        stops = [
            (0.00, (0, 0, 0)),
            (0.50, (255, 255, 255)),
            (1.00, (0, 0, 0)),
        ]

    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t0 <= t <= t1:
            k = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            return lerp3(c0, c1, k)
    return stops[-1][1]

