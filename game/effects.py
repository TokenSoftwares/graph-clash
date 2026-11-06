"""Particles, shockwaves and floating damage numbers (world-space)."""

from __future__ import annotations

import math
import random

import pygame

QUALITY_SCALE = {"Low": 0.35, "Medium": 0.7, "High": 1.0}


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "size", "color", "gravity", "drag")

    def __init__(self, x, y, vx, vy, life, size, color, gravity=0.0, drag=0.0):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.life = self.max_life = life
        self.size = size
        self.color = color
        self.gravity = gravity
        self.drag = drag


class FloatingText:
    __slots__ = ("x", "y", "text", "color", "life", "max_life", "size")

    def __init__(self, x, y, text, color, life=1.2, size=22):
        self.x, self.y, self.text, self.color = x, y, text, color
        self.life = self.max_life = life
        self.size = size


class Shockwave:
    __slots__ = ("x", "y", "radius", "life", "max_life", "color")

    def __init__(self, x, y, radius, color, life=0.45):
        self.x, self.y, self.radius, self.color = x, y, radius, color
        self.life = self.max_life = life


class EffectsManager:
    MAX_PARTICLES = 1500

    def __init__(self, settings=None):
        self.settings = settings
        self.particles: list = []
        self.texts: list = []
        self.waves: list = []
        self.rng = random.Random()

    # --- settings -----------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return self.settings is None or self.settings.particles

    @property
    def scale(self) -> float:
        if self.settings is None:
            return 1.0
        return QUALITY_SCALE.get(self.settings.graphics_quality, 1.0)

    @property
    def glow(self) -> bool:
        return self.settings is None or self.settings.graphics_quality != "Low"

    def clear(self) -> None:
        self.particles.clear()
        self.texts.clear()
        self.waves.clear()

    # --- emitters -----------------------------------------------------------------
    def burst(self, x, y, color, count, speed=8.0, life=0.7, size=3.0, gravity=-12.0, drag=1.5) -> None:
        if not self.enabled:
            return
        n = max(1, int(count * self.scale))
        rng = self.rng
        for _ in range(n):
            if len(self.particles) >= self.MAX_PARTICLES:
                break
            a = rng.uniform(0, math.tau)
            s = rng.uniform(0.25, 1.0) * speed
            self.particles.append(Particle(x, y, math.cos(a) * s, math.sin(a) * s, rng.uniform(0.5, 1.0) * life,
                                           rng.uniform(0.6, 1.0) * size, color, gravity, drag))

    def explosion(self, x, y, color, big=False) -> None:
        k = 1.6 if big else 1.0
        self.burst(x, y, (255, 240, 200), 30 * k, speed=10 * k, life=0.45, size=3.2)
        self.burst(x, y, color, 50 * k, speed=8 * k, life=0.9, size=3.0)
        self.burst(x, y, (90, 90, 120), 18 * k, speed=3, life=1.2, size=4.5, gravity=2.0, drag=2.5)
        if self.enabled:
            self.waves.append(Shockwave(x, y, 2.2 * k, color))

    def debris(self, removed_cells: list, colors: tuple) -> None:
        if not self.enabled or not removed_cells:
            return
        rng = self.rng
        sample = removed_cells if len(removed_cells) < 50 else rng.sample(removed_cells, 50)
        n = max(1, int(len(sample) * self.scale))
        for wx, wy, _ in sample[:n]:
            self.particles.append(Particle(wx, wy, rng.uniform(-6, 6), rng.uniform(3, 12), rng.uniform(0.6, 1.3),
                                           rng.uniform(2.5, 4.5), rng.choice(colors), gravity=-30.0, drag=0.4))

    def sparks(self, x, y, color, count=2) -> None:
        self.burst(x, y, color, count, speed=2.5, life=0.35, size=2.2, gravity=-4.0)

    def fizzle(self, x, y) -> None:
        self.burst(x, y, (160, 160, 190), 25, speed=4, life=0.6, size=2.5, gravity=0.0)

    def text(self, x, y, text, color, size=22, life=1.2) -> None:
        if self.settings is not None and not self.settings.damage_numbers and text.startswith("-"):
            return
        self.texts.append(FloatingText(x, y, text, color, life, size))

    # --- update/draw --------------------------------------------------------------
    def update(self, dt: float) -> None:
        alive = []
        for p in self.particles:
            p.life -= dt
            if p.life <= 0:
                continue
            p.vy += p.gravity * dt
            damp = max(0.0, 1.0 - p.drag * dt)
            p.vx *= damp
            p.vy *= damp
            p.x += p.vx * dt
            p.y += p.vy * dt
            alive.append(p)
        self.particles = alive
        for tx in self.texts:
            tx.life -= dt
            tx.y += dt * 1.6
        self.texts = [tx for tx in self.texts if tx.life > 0]
        for w in self.waves:
            w.life -= dt
        self.waves = [w for w in self.waves if w.life > 0]

    @property
    def busy(self) -> bool:
        return bool(self.waves) or any(p.life > 0.25 for p in self.particles)

    def draw(self, surf, view, offset=(0, 0)) -> None:
        from gfx import draw as gdraw  # local import keeps game logic free of UI at import time

        ox, oy = offset
        for w in self.waves:
            k = 1.0 - w.life / w.max_life
            sx, sy = view.w2s(w.x, w.y)
            r = int(w.radius * view.scale * (0.3 + k))
            if r > 1:
                pygame.draw.circle(surf, gdraw.scale_color(w.color, 1.0 - k), (int(sx + ox), int(sy + oy)), r,
                                   max(1, int(4 * (1 - k))))
        glow = self.glow
        for p in self.particles:
            k = p.life / p.max_life
            sx, sy = view.w2s(p.x, p.y)
            c = gdraw.scale_color(p.color, 0.3 + 0.7 * k)
            size = max(1, int(p.size * (0.4 + 0.6 * k)))
            if glow and size >= 3:
                gdraw.blit_glow(surf, (sx + ox, sy + oy), gdraw.scale_color(p.color, 0.5 * k), size * 3)
            pygame.draw.circle(surf, c, (int(sx + ox), int(sy + oy)), size)
        for tx in self.texts:
            k = tx.life / tx.max_life
            sx, sy = view.w2s(tx.x, tx.y)
            pop = 1.0 + 0.25 * max(0.0, (k - 0.85) / 0.15)
            gdraw.draw_text(surf, tx.text, (sx + ox, sy + oy), int(tx.size * pop), tx.color, "center", bold=True,
                            shadow=True, alpha=255 * min(1.0, k * 2.5))
