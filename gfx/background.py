"""Animated menu background: drifting grid, neon function graphs and symbols."""

from __future__ import annotations

import math
import random

import pygame

from game import config

from . import draw, theme

SYMBOLS = ["π", "√", "∑", "∫", "x²", "sin", "cos", "eˣ", "Δ", "∞", "f(x)", "dy/dx"]


class AnimatedBackground:
    def __init__(self, size=(config.SCREEN_W, config.SCREEN_H), quality: str = "High"):
        self.w, self.h = size
        self.base = draw.vertical_gradient(size, theme.BG_TOP, theme.BG_BOTTOM)
        self.t = 0.0
        self.quality = quality
        rng = random.Random(42)
        self.symbols = [
            [rng.uniform(0, self.w), rng.uniform(0, self.h), rng.uniform(8, 22), rng.choice(SYMBOLS),
             rng.randint(16, 34), rng.uniform(0, math.tau)]
            for _ in range(22)
        ]
        self.dots = [[rng.uniform(0, self.w), rng.uniform(0, self.h), rng.uniform(4, 16), rng.uniform(0.5, 1.6)]
                     for _ in range(60)]
        self.curves = [
            (theme.BLUE, lambda x, t: 90 * math.sin(x * 0.012 + t * 0.7)),
            (theme.PURPLE, lambda x, t: 60 * math.sin(x * 0.02 - t * 0.9) + 30 * math.cos(x * 0.005 + t * 0.3)),
            (theme.GREEN, lambda x, t: 140 * math.tanh((x - self.w / 2) / 220) * math.sin(t * 0.5)),
            (theme.PINK, lambda x, t: ((x - self.w / 2) / 26) ** 2 * 0.35 * math.sin(t * 0.4) - 120),
        ]

    def update(self, dt: float) -> None:
        self.t += dt
        for s in self.symbols:
            s[1] -= s[2] * dt
            if s[1] < -40:
                s[1] = self.h + 40
                s[0] = random.uniform(0, self.w)
        for d in self.dots:
            d[1] -= d[2] * dt
            if d[1] < 0:
                d[1] = self.h
                d[0] = random.uniform(0, self.w)

    def draw(self, surf) -> None:
        surf.blit(self.base, (0, 0))
        t = self.t
        # Scrolling grid
        step = 40
        off = (t * 12) % step
        for x in range(-step, self.w + step, step):
            pygame.draw.line(surf, (16, 20, 42), (x + off, 0), (x + off, self.h))
        for y in range(-step, self.h + step, step):
            pygame.draw.line(surf, (16, 20, 42), (0, y + off), (self.w, y + off))
        cy = self.h * 0.55
        pygame.draw.line(surf, (30, 38, 78), (0, cy), (self.w, cy), 2)
        pygame.draw.line(surf, (30, 38, 78), (self.w / 2, 0), (self.w / 2, self.h), 2)

        for d in self.dots:
            c = draw.scale_color(theme.BLUE, 0.25 + 0.15 * math.sin(t * d[3] + d[0]))
            pygame.draw.circle(surf, c, (int(d[0]), int(d[1])), 1)

        for s in self.symbols:
            a = 0.13 + 0.06 * math.sin(t + s[5])
            draw.draw_text(surf, s[3], (s[0], s[1]), s[4], draw.scale_color(theme.PURPLE, a * 3), "center")

        hi = self.quality != "Low"
        for color, fn in self.curves:
            pts = [(x, cy - fn(x, t)) for x in range(0, self.w + 10, 10)]
            if hi:
                pygame.draw.lines(surf, draw.scale_color(color, 0.18), False, pts, 7)
            pygame.draw.lines(surf, draw.scale_color(color, 0.42), False, pts, 2)
            # Travelling glow dot on each curve
            px = (t * 160 + hash(color) % 500) % (self.w + 200) - 100
            if 0 <= px <= self.w:
                py = cy - fn(px, t)
                if hi:
                    draw.blit_glow(surf, (px, py), color, 22)
                pygame.draw.circle(surf, draw.lerp_color(color, (255, 255, 255), 0.5), (int(px), int(py)), 3)
