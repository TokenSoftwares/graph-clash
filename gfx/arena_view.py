"""Maps world (math) coordinates to the screen and draws the coordinate grid."""

from __future__ import annotations

import math

import pygame

from . import draw, theme


def nice_step(px_per_unit: float, min_px: float) -> float:
    for step in (0.5, 1, 2, 5, 10, 20, 50):
        if step * px_per_unit >= min_px:
            return step
    return 100


class ArenaView:
    def __init__(self, area: pygame.Rect, bounds: tuple):
        self.accent = theme.BLUE
        self.configure(area, bounds)

    def configure(self, area: pygame.Rect, bounds: tuple, accent: tuple | None = None) -> None:
        self.area = pygame.Rect(area)
        self.bounds = bounds
        if accent is not None:
            self.accent = accent
        self.xmin, self.ymin, self.xmax, self.ymax = bounds
        self.scale = min(self.area.w / (self.xmax - self.xmin), self.area.h / (self.ymax - self.ymin))
        w = round((self.xmax - self.xmin) * self.scale)
        h = round((self.ymax - self.ymin) * self.scale)
        self.rect = pygame.Rect(0, 0, w, h)
        self.rect.center = self.area.center
        self.major = nice_step(self.scale, 70)
        self.minor = nice_step(self.scale, 12)
        self._grid = None

    # --- transforms ---------------------------------------------------------------
    def w2s(self, x: float, y: float) -> tuple:
        return (self.rect.x + (x - self.xmin) * self.scale, self.rect.y + (self.ymax - y) * self.scale)

    def s2w(self, sx: float, sy: float) -> tuple:
        return (self.xmin + (sx - self.rect.x) / self.scale, self.ymax - (sy - self.rect.y) / self.scale)

    def to_screen(self, points: list, offset=(0, 0)) -> list:
        ox = self.rect.x - self.xmin * self.scale + offset[0]
        oy = self.rect.y + self.ymax * self.scale + offset[1]
        s = self.scale
        return [(ox + x * s, oy - y * s) for x, y in points]

    def contains(self, pos) -> bool:
        return self.rect.collidepoint(pos)

    # --- grid ---------------------------------------------------------------------
    def _build_grid(self) -> pygame.Surface:
        w, h = self.rect.size
        surf = draw.vertical_gradient((w, h), theme.ARENA_BG_TOP, theme.ARENA_BG_BOTTOM).copy()  # drawn on

        def lines(step, color):
            k0 = math.ceil(self.xmin / step)
            k1 = math.floor(self.xmax / step)
            for k in range(k0, k1 + 1):
                sx = (k * step - self.xmin) * self.scale
                pygame.draw.line(surf, color, (sx, 0), (sx, h))
            k0 = math.ceil(self.ymin / step)
            k1 = math.floor(self.ymax / step)
            for k in range(k0, k1 + 1):
                sy = (self.ymax - k * step) * self.scale
                pygame.draw.line(surf, color, (0, sy), (w, sy))

        lines(self.minor, theme.GRID_MINOR)
        lines(self.major, theme.GRID_MAJOR)

        # Axes
        ax_y = (self.ymax - 0) * self.scale
        ax_x = (0 - self.xmin) * self.scale
        axis = draw.lerp_color(theme.AXIS, self.accent, 0.35)
        pygame.draw.line(surf, axis, (0, ax_y), (w, ax_y), 2)
        pygame.draw.line(surf, axis, (ax_x, 0), (ax_x, h), 2)

        # Labels
        label_color = theme.TEXT_FAINT
        step = self.major
        for k in range(math.ceil(self.xmin / step), math.floor(self.xmax / step) + 1):
            v = k * step
            if v == 0 or abs(v - self.xmin) < 1e-9 or abs(v - self.xmax) < 1e-9:
                continue
            sx = (v - self.xmin) * self.scale
            pygame.draw.line(surf, axis, (sx, ax_y - 4), (sx, ax_y + 4), 1)
            draw.draw_text(surf, f"{v:g}", (sx, ax_y + 6), 11, label_color, "midtop", mono=True)
        for k in range(math.ceil(self.ymin / step), math.floor(self.ymax / step) + 1):
            v = k * step
            if v == 0 or abs(v - self.ymin) < 1e-9 or abs(v - self.ymax) < 1e-9:
                continue
            sy = (self.ymax - v) * self.scale
            pygame.draw.line(surf, axis, (ax_x - 4, sy), (ax_x + 4, sy), 1)
            draw.draw_text(surf, f"{v:g}", (ax_x - 7, sy), 11, label_color, "midright", mono=True)
        draw.draw_text(surf, "0", (ax_x - 6, ax_y + 5), 11, label_color, "topright", mono=True)
        draw.draw_text(surf, "x", (w - 8, ax_y - 6), 14, axis, "bottomright", mono=True, bold=True)
        draw.draw_text(surf, "y", (ax_x + 8, 6), 14, axis, "topleft", mono=True, bold=True)
        return surf

    def draw_grid(self, surf, offset=(0, 0)) -> None:
        if self._grid is None:
            self._grid = self._build_grid()
        surf.blit(self._grid, (self.rect.x + offset[0], self.rect.y + offset[1]))

    def draw_frame(self, surf, offset=(0, 0)) -> None:
        r = self.rect.move(offset)
        pygame.draw.rect(surf, draw.scale_color(self.accent, 0.55), r.inflate(4, 4), 2, border_radius=4)
        pygame.draw.rect(surf, draw.scale_color(self.accent, 0.2), r.inflate(10, 10), 2, border_radius=8)

    def scale_label(self) -> str:
        return f"1 unit = {self.scale:.1f} px  ·  grid {self.minor:g} u  ·  labels every {self.major:g} u"


def draw_local_axes(surf, view, x, y, direction, color, offset=(0, 0)) -> None:
    """Dashed shooter-relative axes: +x points in the firing direction."""
    d = 1 if direction >= 0 else -1
    s = view.scale
    sx, sy = view.w2s(x, y)
    sx += offset[0]
    sy += offset[1]
    c = draw.scale_color(color, 0.55)
    length = 5 * s
    draw.dashed_polyline(surf, [(sx, sy), (sx + d * length, sy)], c, 1, 5, 4)
    draw.dashed_polyline(surf, [(sx, sy), (sx, sy - 3 * s)], c, 1, 5, 4)
    for k in range(1, 6):
        tx = sx + d * k * s
        pygame.draw.line(surf, c, (tx, sy - 3), (tx, sy + 3))
    draw.arrow(surf, (sx + d * (length + 4), sy), d, 5, c)
    draw.draw_text(surf, "+x", (sx + d * (length + 14), sy), 12, c, "center", bold=True, mono=True)
    draw.draw_text(surf, "+y", (sx, sy - 3 * s - 9), 12, c, "center", bold=True, mono=True)


def draw_mouse_readout(surf, view, shooter=None, direction=1) -> None:
    """Scale legend plus world and shooter-relative coordinates under the mouse."""
    r = view.rect
    draw.draw_text(surf, view.scale_label(), (r.right - 8, r.bottom - 6), 11, theme.TEXT_FAINT, "bottomright",
                   mono=True)
    mouse = pygame.mouse.get_pos()
    if not r.collidepoint(mouse):
        return
    wx, wy = view.s2w(*mouse)
    lines = [(f"x {wx:6.2f}   y {wy:6.2f}", theme.TEXT)]
    if shooter is not None:
        lx = (wx - shooter.x) * (1 if direction >= 0 else -1)
        ly = wy - shooter.y
        name = draw.fit_text(shooter.name, 12, 90)
        lines.append((f"from {name}:  x {lx:6.2f}   y {ly:6.2f}", shooter.color))
    box = pygame.Rect(r.x + 8, r.bottom - 10 - 20 * len(lines), 300, 20 * len(lines) + 4)
    draw.panel(surf, box, (8, 10, 24), theme.BORDER, radius=6, alpha=210)
    for i, (line, color) in enumerate(lines):
        draw.draw_text(surf, line, (box.x + 8, box.y + 4 + i * 20), 13, color, mono=True)
    pygame.draw.line(surf, theme.TEXT_FAINT, (mouse[0] - 6, mouse[1]), (mouse[0] + 6, mouse[1]))
    pygame.draw.line(surf, theme.TEXT_FAINT, (mouse[0], mouse[1] - 6), (mouse[0], mouse[1] + 6))
