"""Arena (map) generation, colour themes and fair spawn selection."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from . import config
from .terrain import DIRT, EMPTY, ROCK, Terrain


@dataclass(frozen=True)
class Theme:
    dirt: tuple
    dirt_dark: tuple
    top: tuple
    rock: tuple
    rock_edge: tuple
    accent: tuple
    bg: tuple


MAP_INFO = [
    ("classic", "Classic Grid", "Flat ground and a few obstacles. Ideal for learning."),
    ("mountain", "Mountain Battle", "Rolling hills, rock ledges and breakable barriers."),
    ("chaos", "Chaos Laboratory", "Steel walls, narrow gaps and a hollow core."),
]
MAP_KEYS = [k for k, _, _ in MAP_INFO]
MAP_NAMES = {k: n for k, n, _ in MAP_INFO}
FIXED_SEEDS = {"classic": 1101, "mountain": 2202, "chaos": 3303}

THEMES = {
    "classic": Theme((40, 56, 110), (28, 38, 78), (80, 255, 170), (58, 62, 82), (120, 128, 156), (64, 196, 255), (9, 12, 26)),
    "mountain": Theme((84, 58, 104), (58, 40, 74), (236, 240, 255), (62, 56, 76), (130, 122, 150), (176, 110, 255), (12, 9, 24)),
    "chaos": Theme((26, 76, 78), (18, 52, 56), (60, 232, 236), (72, 72, 88), (255, 196, 70), (80, 255, 170), (7, 14, 18)),
}


@dataclass
class Arena:
    key: str
    name: str
    terrain: Terrain
    theme: Theme
    seed: int


def _spread_positions(rng: random.Random, count: int, lo: float, hi: float, min_gap: float) -> list:
    xs: list = []
    for _ in range(count * 30):
        if len(xs) >= count:
            break
        x = rng.uniform(lo, hi)
        if all(abs(x - o) >= min_gap for o in xs):
            xs.append(x)
    return sorted(xs)


def _build_classic(t: Terrain, rng: random.Random) -> None:
    t.fill_rect(t.xmin, t.ymin, t.xmax, -13.0, ROCK)
    t.fill_rect(t.xmin, -13.0, t.xmax, -10.0, DIRT)
    for x in _spread_positions(rng, rng.randint(4, 6), -22, 22, 6.5):
        kind = rng.choice(("pillar", "block", "blob"))
        if kind == "pillar":
            w, h = rng.uniform(1.0, 2.2), rng.uniform(2.5, 6.0)
            t.fill_rect(x - w / 2, -10.0, x + w / 2, -10.0 + h, DIRT)
        elif kind == "block":
            w, h, y = rng.uniform(3.0, 6.0), rng.uniform(0.75, 1.5), rng.uniform(-3.0, 5.0)
            t.fill_rect(x - w / 2, y, x + w / 2, y + h, DIRT)
        else:
            t.fill_circle(x, rng.uniform(-6.0, 3.0), rng.uniform(1.4, 2.4), DIRT)


def _build_mountain(t: Terrain, rng: random.Random) -> None:
    p1, p2, p3 = (rng.uniform(0, math.tau) for _ in range(3))

    def height(x: float) -> float:
        return -6.5 + 3.4 * math.sin(0.15 * x + p1) + 1.8 * math.sin(0.37 * x + p2) + 0.7 * math.sin(0.83 * x + p3)

    t.fill_below(height, DIRT)
    t.fill_below(lambda x: height(x) - 3.0, ROCK)
    t.fill_rect(t.xmin, t.ymin, t.xmax, -13.5, ROCK)
    for x in _spread_positions(rng, 3, -20, 20, 10):
        w = rng.uniform(3.5, 5.0)
        y = min(9.0, height(x) + rng.uniform(5.5, 8.0))
        t.fill_rect(x - w / 2, y, x + w / 2, y + 0.5, ROCK)
        t.fill_rect(x - w / 2, y + 0.5, x + w / 2, y + 1.0, DIRT)
    for x in _spread_positions(rng, rng.randint(3, 4), -24, 24, 7):
        w = rng.uniform(0.75, 1.25)
        base = height(x)
        t.fill_rect(x - w / 2, base - 0.5, x + w / 2, base + rng.uniform(3.5, 6.0), DIRT)


def _build_chaos(t: Terrain, rng: random.Random) -> None:
    t.fill_rect(t.xmin, t.ymin, t.xmax, -12.5, ROCK)
    t.fill_rect(t.xmin, -12.5, t.xmax, -11.0, DIRT)
    # Steel walls with a single gap each.
    for side in (-1, 1):
        wx = side * rng.uniform(8.5, 12.0)
        top = rng.uniform(2.5, 6.0)
        t.fill_rect(wx - 0.4, -11.0, wx + 0.4, top, ROCK)
        gy = rng.uniform(-7.0, 1.5)
        t.fill_rect(wx - 0.6, gy, wx + 0.6, gy + 3.2, EMPTY)
    # Rock shelves.
    for x in _spread_positions(rng, 4, -25, 25, 9):
        w = rng.uniform(4.0, 6.0)
        y = rng.uniform(-5.0, 6.0)
        t.fill_rect(x - w / 2, y, x + w / 2, y + 0.5, ROCK)
    # Destructible blobs.
    for x in _spread_positions(rng, rng.randint(3, 4), -24, 24, 8):
        t.fill_circle(x, rng.uniform(-8.0, 8.0), rng.uniform(1.0, 1.8), DIRT)
    # Hollow core with a narrow opening.
    cx, cy = rng.uniform(-3.0, 3.0), rng.uniform(-3.0, 3.0)
    t.fill_circle(cx, cy, 3.2, DIRT)
    t.fill_circle(cx, cy, 2.3, EMPTY)
    side = rng.choice((-1, 1))
    t.fill_rect(cx + side * 2.0, cy - 0.7, cx + side * 3.5, cy + 0.7, EMPTY)
    # Hanging steel.
    for x in _spread_positions(rng, 2, -20, 20, 12):
        w = rng.uniform(1.0, 1.5)
        t.fill_rect(x - w / 2, rng.uniform(9.0, 11.0), x + w / 2, t.ymax, ROCK)


_BUILDERS = {"classic": _build_classic, "mountain": _build_mountain, "chaos": _build_chaos}


def build_arena(key: str, seed: int, bounds: tuple = config.WORLD_BOUNDS) -> Arena:
    if key not in _BUILDERS:
        key = "classic"
    terrain = Terrain(bounds)
    _BUILDERS[key](terrain, random.Random(seed))
    return Arena(key, MAP_NAMES[key], terrain, THEMES[key], seed)


def choose_spawns(terrain: Terrain, n: int, rng: random.Random, min_dist: float = 5.0) -> list:
    """Pick ``n`` spread-out standing positions (player centre coordinates)."""
    spots = terrain.standing_spots()
    if not spots:
        # Should never happen with built-in maps; fall back to a mid-air row.
        return [(-25 + i * 50 / max(1, n - 1), 0.0) for i in range(n)]
    lo_x, hi_x = terrain.xmin + 3.0, terrain.xmax - 3.0
    slot_w = (hi_x - lo_x) / n
    chosen: list = []

    def far_enough(s, d):
        return all(math.hypot(s[0] - c[0], s[1] - c[1]) >= d for c in chosen)

    for i in range(n):
        lo = lo_x + i * slot_w + 0.8
        hi = lo + slot_w - 1.6
        cands = [s for s in spots if lo <= s[0] <= hi and far_enough(s, min_dist)]
        if not cands:
            cands = [s for s in spots if far_enough(s, min_dist * 0.6)] or spots
        chosen.append(rng.choice(cands))
    rng.shuffle(chosen)
    return [(x, y + config.PLAYER_RADIUS) for x, y in chosen]
