"""Animates a projectile along a pre-computed trajectory (delta-time based)."""

from __future__ import annotations

from . import config
from .math_engine import Trajectory


class ProjectileAnimation:
    def __init__(self, traj: Trajectory, speed: float = config.PROJECTILE_SPEED):
        self.traj = traj
        self.speed = max(speed, traj.length / config.MAX_FLIGHT_TIME)
        self.distance = 0.0
        self.done = traj.length <= 0.0

    def update(self, dt: float) -> None:
        if self.done:
            return
        self.distance = min(self.traj.length, self.distance + self.speed * dt)
        if self.distance >= self.traj.length:
            self.done = True

    @property
    def position(self) -> tuple:
        return self.traj.point_at(self.distance)

    @property
    def progress(self) -> float:
        return 1.0 if self.traj.length <= 0 else self.distance / self.traj.length

    def trail(self) -> list:
        """Points travelled so far, ending at the current position."""
        i = self.traj.index_at(self.distance)
        pts = self.traj.points[:i]
        pts.append(self.position)
        return pts
