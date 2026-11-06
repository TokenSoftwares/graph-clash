"""Collision tests and impact resolution for shots."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from . import config
from .math_engine import END_PLAYER, END_TERRAIN, Trajectory, trace


def make_hit_test(terrain, players, shooter_id: Optional[int]):
    """Build a fast point test used during continuous collision detection."""
    radius = config.PLAYER_RADIUS + config.PROJECTILE_RADIUS
    r2 = radius * radius
    targets = [(p.id, p.x, p.y) for p in players if p.alive and p.id != shooter_id]
    solid = terrain.is_solid if terrain is not None else None

    def hit_test(x: float, y: float):
        for pid, px, py in targets:
            dx = x - px
            dy = y - py
            if dx * dx + dy * dy <= r2:
                return (END_PLAYER, pid)
        if solid is not None and solid(x, y):
            return (END_TERRAIN, None)
        return None

    return hit_test


def simulate_shot(equation, origin, direction, shooter_id, players, terrain, bounds) -> Trajectory:
    """The single shot simulator used by previews, real shots and bots."""
    return trace(equation, origin, direction, bounds, make_hit_test(terrain, players, shooter_id))


@dataclass
class ImpactResult:
    point: tuple
    explodes: bool
    direct_hit: Optional[int] = None
    damage: dict = field(default_factory=dict)


def compute_impact(traj: Trajectory, players, shooter_id: Optional[int]) -> ImpactResult:
    """Work out damage for a finished trajectory (does not mutate anything)."""
    point = traj.end_point
    if traj.end_reason not in (END_TERRAIN, END_PLAYER):
        return ImpactResult(point, False)
    result = ImpactResult(point, True)
    if traj.end_reason == END_PLAYER and traj.hit_player is not None:
        result.direct_hit = traj.hit_player
        result.damage[traj.hit_player] = config.DIRECT_HIT_DAMAGE
    ix, iy = point
    for p in players:
        if not p.alive or p.id in result.damage:
            continue
        if p.id == shooter_id and not config.SELF_DAMAGE:
            continue
        edge_dist = math.hypot(p.x - ix, p.y - iy) - config.PLAYER_RADIUS
        if edge_dist <= config.SPLASH_RADIUS:
            result.damage[p.id] = config.SPLASH_DAMAGE
    return result
