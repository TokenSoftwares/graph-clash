"""Player state: health, position, falling physics and animation timers."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Optional

from . import config


@dataclass
class Player:
    id: int
    name: str
    color: tuple
    is_bot: bool = False
    hp: int = config.MAX_HP
    alive: bool = True
    x: float = 0.0
    y: float = 0.0
    facing: int = 1
    vy: float = 0.0
    falling: bool = False
    fell_out: bool = False

    # match statistics
    shots: int = 0
    hits: int = 0
    damage_dealt: int = 0
    kills: int = 0

    # animation state (purely visual)
    anim_phase: float = field(default_factory=lambda: random.random() * math.tau)
    recoil: float = 0.0
    hurt_timer: float = 0.0
    death_timer: float = 0.0
    aim_angle: float = 0.0
    display_hp: float = config.MAX_HP

    def reset_for_round(self, x: float, y: float) -> None:
        self.hp = config.MAX_HP
        self.display_hp = float(config.MAX_HP)
        self.alive = True
        self.x, self.y = x, y
        self.vy = 0.0
        self.falling = False
        self.fell_out = False
        self.recoil = self.hurt_timer = self.death_timer = 0.0
        self.aim_angle = 0.0

    def take_damage(self, amount: int) -> bool:
        """Apply damage. Returns True if this eliminated the player."""
        if not self.alive or amount <= 0:
            return False
        self.hp = max(0, self.hp - amount)
        self.hurt_timer = 0.4
        if self.hp == 0:
            self.kill()
            return True
        return False

    def kill(self) -> None:
        self.alive = False
        self.hp = 0
        self.death_timer = 0.0
        self.falling = False

    # --- physics ------------------------------------------------------------------
    def _support_top(self, terrain) -> Optional[float]:
        foot = self.y - config.PLAYER_RADIUS - 0.02
        best = None
        for dx in (-0.35, 0.0, 0.35):
            x = self.x + dx
            if terrain.is_solid(x, foot):
                _, cy = terrain.cell_at(x, foot)
                top = terrain.cell_top(cy)
                if best is None or top > best:
                    best = top
        return best

    def update(self, dt: float, terrain=None) -> Optional[str]:
        """Advance timers and gravity. Returns 'fell_out' or 'landed' events."""
        self.recoil = max(0.0, self.recoil - dt * 4.0)
        self.hurt_timer = max(0.0, self.hurt_timer - dt)
        self.display_hp += (self.hp - self.display_hp) * min(1.0, dt * 8.0)
        if not self.alive:
            self.death_timer += dt
            return None
        if terrain is None:
            return None
        if self._support_top(terrain) is not None:
            self.falling = False
            self.vy = 0.0
            return None

        self.falling = True
        self.vy = max(self.vy - config.GRAVITY * dt, -config.MAX_FALL_SPEED)
        dist = -self.vy * dt
        steps = max(1, math.ceil(dist / 0.1))
        for _ in range(steps):
            self.y -= dist / steps
            top = self._support_top(terrain)
            if top is not None:
                self.y = top + config.PLAYER_RADIUS
                self.vy = 0.0
                self.falling = False
                return "landed"
        if self.y < terrain.ymin - 1.0:
            self.fell_out = True
            self.kill()
            return "fell_out"
        return None
