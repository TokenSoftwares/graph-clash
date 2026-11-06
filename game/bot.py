"""Computer opponents.

Bots build candidate equations as text, parse them with the same safe parser
and simulate them with the same shot simulator as human players. They never
get damage without a real, valid trajectory. Planning is incremental (a
generator) so it can be spread over several frames without blocking.
"""

from __future__ import annotations

import math
import random
import time
from typing import Optional

from . import config
from .collision import compute_impact, simulate_shot
from .math_engine import END_PLAYER, END_TERRAIN, DomainError
from .terrain import ROCK
from .math_parser import ParseError, parse_equation

PROFILES = {
    "Easy": {"count": 5, "extra": 0, "families": ("line", "quad"), "noise_chance": 0.8, "noise": 0.3},
    "Medium": {"count": 24, "extra": 16, "families": ("line", "quad", "sine", "cubic"), "noise_chance": 0.45, "noise": 0.1},
    "Hard": {"count": 120, "extra": 80, "families": ("line", "quad", "sine", "cubic", "gauss", "abs", "plateau"),
             "noise_chance": 0.0, "noise": 0.0},
}


def fmt(v: float, nd: int = 4) -> str:
    s = f"{v:.{nd}f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def join_terms(terms: list) -> str:
    """[(coef, body), ...] -> '0.5*x**2 - 1.2*x'."""
    out = ""
    for coef, body in terms:
        mag = fmt(abs(coef))
        if mag == "0":
            continue
        piece = body if mag == "1" else f"{mag}*{body}"
        if not out:
            out = ("-" if coef < 0 else "") + piece
        else:
            out += (" - " if coef < 0 else " + ") + piece
    return out or "0*x"


def _shifted(c: float) -> str:
    return f"x - {fmt(c, 3)}" if c >= 0 else f"x + {fmt(-c, 3)}"


def random_params(family: str, X: float, Y: float, rng: random.Random, wide: bool = False) -> dict:
    """Coefficients for a curve from the shooter (0, 0) through the target (X, Y).

    ``wide`` allows much taller arcs, used when no ordinary shot connects.
    """
    k = 2.6 if wide else 1.0
    sag = rng.choice((-1, 1)) * rng.uniform(0.5, 10.0) * k if family != "line" else 0.0
    if family == "quad":
        sag = rng.uniform(-3.0, 12.0) * k
    if family == "line":
        return {"m": Y / X}
    if family == "quad":
        a = -4.0 * sag / (X * X)
        return {"a": a, "b": (Y - a * X * X) / X}
    if family == "sine":
        return {"A": sag, "k": math.pi / X, "m": Y / X}
    if family == "cubic":
        c = rng.choice((-1, 1)) * rng.uniform(0.0003, 0.012)
        return {"c": c, "b": (Y - c * X ** 3) / X}
    if family == "gauss":
        c = rng.uniform(0.25, 0.75) * X
        w = rng.uniform(X / 8, X / 3)
        H = rng.choice((-1, 1)) * rng.uniform(2.0, 12.0) * k
        g = lambda t: math.exp(-(((t - c) / w) ** 2))
        return {"H": H, "c": c, "w": w, "m": (Y - H * (g(X) - g(0))) / X}
    if family == "plateau":
        # Smooth step up near a, flat top, step down near b: clears walls on both sides.
        a = rng.uniform(0.05, 0.3) * X
        b = rng.uniform(0.7, 0.97) * X
        s = rng.uniform(0.25, 1.5)
        H = rng.uniform(4.0, 14.0) * k
        p = lambda t: (math.tanh((t - a) / s) - math.tanh((t - b) / s)) / 2
        return {"H": H, "a": a, "b": b, "s": s, "m": (Y - H * (p(X) - p(0))) / X}
    if family == "abs":
        c = rng.uniform(0.3, 0.7) * X
        a = rng.choice((-1, 1)) * rng.uniform(0.3, 1.6)
        return {"a": a, "c": c, "m": (Y - a * (abs(X - c) - c)) / X}
    raise ValueError(family)


def build_equation(family: str, p: dict) -> str:
    if family == "line":
        return join_terms([(p["m"], "x")])
    if family == "quad":
        return join_terms([(p["a"], "x^2"), (p["b"], "x")])
    if family == "sine":
        return join_terms([(p["A"], f"sin({fmt(p['k'])}*x)"), (p["m"], "x")])
    if family == "cubic":
        return join_terms([(p["c"], "x^3"), (p["b"], "x")])
    if family == "gauss":
        return join_terms([(p["H"], f"exp(-(({_shifted(p['c'])})/{fmt(p['w'], 3)})^2)"), (p["m"], "x")])
    if family == "abs":
        return join_terms([(p["a"], f"abs({_shifted(p['c'])})"), (p["m"], "x")])
    if family == "plateau":
        s = fmt(p["s"], 3)
        body = f"(tanh(({_shifted(p['a'])})/{s}) - tanh(({_shifted(p['b'])})/{s}))"
        return join_terms([(p["H"] / 2, body), (p["m"], "x")])
    raise ValueError(family)


class BotPlanner:
    def __init__(self, bot, players, terrain, bounds, difficulty: str = "Medium", rng: Optional[random.Random] = None):
        self.bot = bot
        self.players = players
        self.terrain = terrain
        self.bounds = bounds
        self.difficulty = difficulty if difficulty in PROFILES else "Medium"
        self.profile = PROFILES[self.difficulty]
        self.rng = rng or random.Random()
        self.done = False
        self.equation: Optional[str] = None
        self.direction: int = bot.facing
        self.evaluated = 0
        self._gen = self._plan()

    def step(self, budget: float = 0.006) -> bool:
        if self.done:
            return True
        deadline = time.perf_counter() + budget
        try:
            while time.perf_counter() < deadline:
                next(self._gen)
        except StopIteration as stop:
            self.equation, self.direction = stop.value
            self.done = True
        return self.done

    def run_to_completion(self) -> tuple:
        while not self.step(1.0):
            pass
        return self.equation, self.direction

    # --- planning -----------------------------------------------------------------
    def _targets(self, enemies: list) -> list:
        bot = self.bot
        dist = lambda p: math.hypot(p.x - bot.x, p.y - bot.y)
        if self.difficulty == "Easy":
            return [self.rng.choice(enemies)]
        if self.difficulty == "Medium":
            return sorted(enemies, key=dist)[:2]
        return sorted(enemies, key=lambda p: (p.hp, dist(p)))

    def _local(self, target) -> tuple:
        dx = target.x - self.bot.x
        direction = 1 if dx >= 0 else -1
        return max(abs(dx), 0.5), target.y - self.bot.y, direction

    def _score(self, eq_text: str, direction: int, target) -> float:
        try:
            eq = parse_equation(eq_text)
            traj = simulate_shot(eq, (self.bot.x, self.bot.y), direction, self.bot.id,
                                 self.players, self.terrain, self.bounds)
        except (ParseError, DomainError):
            return -1e9
        self.evaluated += 1
        if traj.end_reason == END_PLAYER and traj.hit_player is not None:
            victim = next(p for p in self.players if p.id == traj.hit_player)
            lethal = 300 if victim.hp <= config.DIRECT_HIT_DAMAGE else 0
            return 1000 + lethal + (config.MAX_HP - victim.hp)
        impact = compute_impact(traj, self.players, self.bot.id)
        splash = sum(v for pid, v in impact.damage.items() if pid != self.bot.id)
        if splash:
            return 400 + splash * 5
        miss = traj.closest_distance(target.x, target.y, stride=2)
        if traj.end_reason == END_TERRAIN and self.terrain is not None and \
                self.terrain.material_at(*traj.end_point) == ROCK:
            miss += 6.0  # wasted on indestructible terrain
        return -miss

    def _plan(self):
        enemies = [p for p in self.players if p.alive and p.id != self.bot.id]
        if not enemies:
            return ("0.5*x", self.bot.facing)
        targets = self._targets(enemies)
        families = self.profile["families"]
        best = None  # (score, family, params, direction, target)
        for i in range(self.profile["count"]):
            target = targets[i % len(targets)]
            X, Y, direction = self._local(target)
            family = families[i % len(families)] if i < len(families) else self.rng.choice(families)
            params = random_params(family, X, Y, self.rng)
            score = self._score(build_equation(family, params), direction, target)
            if best is None or score > best[0]:
                best = (score, family, params, direction, target)
            yield
            if best[0] >= 1300 and i >= 12:
                break  # found a finishing blow

        # Nothing connects: search much taller arcs to clear walls and overhangs.
        if best[0] < 400:
            for i in range(self.profile["extra"]):
                target = targets[i % len(targets)]
                X, Y, direction = self._local(target)
                family = self.rng.choice([f for f in families if f != "line"])
                params = random_params(family, X, Y, self.rng, wide=True)
                score = self._score(build_equation(family, params), direction, target)
                if score > best[0]:
                    best = (score, family, params, direction, target)
                yield
                if best[0] >= 1000:
                    break

        _, family, params, direction, target = best
        if self.rng.random() < self.profile["noise_chance"]:
            sd = self.profile["noise"]
            params = {k: v * (1.0 + self.rng.gauss(0.0, sd)) for k, v in params.items()}
        return (build_equation(family, params), direction)
