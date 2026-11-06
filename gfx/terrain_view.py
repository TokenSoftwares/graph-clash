"""Renders terrain cells to a small surface, scaled up and cached.

Only the region touched by an explosion is redrawn.
"""

from __future__ import annotations

import pygame

from game.terrain import EMPTY, ROCK

from . import draw


class TerrainRenderer:
    def __init__(self, terrain, theme):
        self.terrain = terrain
        self.theme = theme
        self.small = pygame.Surface((terrain.w, terrain.h), pygame.SRCALPHA)
        self.small.fill((0, 0, 0, 0))
        self._scaled = None
        self._redraw(0, 0, terrain.w - 1, terrain.h - 1)

    def _color(self, cx: int, cy: int, m: int) -> tuple:
        t = self.terrain
        th = self.theme
        noise = ((cx * 73856093) ^ (cy * 19349663)) & 15
        above = t.get(cx, cy - 1) == EMPTY and cy > 0
        side = t.get(cx - 1, cy) == EMPTY or t.get(cx + 1, cy) == EMPTY
        below = t.get(cx, cy + 1) == EMPTY and cy < t.h - 1
        if m == ROCK:
            base = th.rock
            if above or side or below:
                return (*th.rock_edge, 255)
            stripe = 1.12 if ((cx + cy) // 3) % 4 == 0 else 1.0
            return (*draw.scale_color(base, stripe * (0.94 + noise * 0.008)), 255)
        if above:
            return (*th.top, 255)
        if t.get(cx, cy - 2) == EMPTY and cy > 1:
            return (*draw.lerp_color(th.top, th.dirt, 0.6), 255)
        if side or below:
            return (*draw.lerp_color(th.dirt, th.top, 0.25), 255)
        depth_mix = 0.35 if (cx // 2 + cy // 2) % 2 else 0.0
        return (*draw.scale_color(draw.lerp_color(th.dirt, th.dirt_dark, depth_mix), 0.92 + noise * 0.01), 255)

    def _redraw(self, x0: int, y0: int, x1: int, y1: int) -> None:
        t = self.terrain
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(t.w - 1, x1), min(t.h - 1, y1)
        pa = pygame.PixelArray(self.small)
        try:
            cells = t.cells
            w = t.w
            mapc = self.small.map_rgb
            clear = mapc((0, 0, 0, 0))
            for cy in range(y0, y1 + 1):
                row = cy * w
                for cx in range(x0, x1 + 1):
                    m = cells[row + cx]
                    pa[cx, cy] = clear if m == EMPTY else mapc(self._color(cx, cy, m))
        finally:
            pa.close()
        self._scaled = None

    def sync(self) -> None:
        d = self.terrain.consume_dirty()
        if d:
            self._redraw(d[0] - 2, d[1] - 2, d[2] + 2, d[3] + 2)

    def draw(self, surf, view, offset=(0, 0)) -> None:
        self.sync()
        size = view.rect.size
        if self._scaled is None or self._scaled.get_size() != size:
            self._scaled = pygame.transform.scale(self.small, size)
        surf.blit(self._scaled, (view.rect.x + offset[0], view.rect.y + offset[1]))

    def thumbnail(self, size: tuple) -> pygame.Surface:
        return pygame.transform.smoothscale(self.small, size)

