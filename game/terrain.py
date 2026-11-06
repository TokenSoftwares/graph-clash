"""Cell-based destructible terrain.

The arena is divided into square cells (``config.CELL_SIZE`` world units).
Row 0 is the top of the arena. Cells are EMPTY, DIRT (destructible) or ROCK
(indestructible). Stored in a flat bytearray for fast lookups.
"""

from __future__ import annotations

import math
from typing import Callable, Optional

from . import config

EMPTY, DIRT, ROCK = 0, 1, 2


class Terrain:
    def __init__(self, bounds: tuple = config.WORLD_BOUNDS, cell: float = config.CELL_SIZE):
        self.bounds = bounds
        self.xmin, self.ymin, self.xmax, self.ymax = bounds
        self.cell = cell
        self.inv = 1.0 / cell
        self.w = int(round((self.xmax - self.xmin) * self.inv))
        self.h = int(round((self.ymax - self.ymin) * self.inv))
        self.cells = bytearray(self.w * self.h)
        self.version = 0
        self._dirty: Optional[list] = None

    # --- lookup -----------------------------------------------------------------
    def get(self, cx: int, cy: int) -> int:
        if 0 <= cx < self.w and 0 <= cy < self.h:
            return self.cells[cy * self.w + cx]
        return EMPTY

    def set(self, cx: int, cy: int, material: int) -> None:
        if 0 <= cx < self.w and 0 <= cy < self.h:
            self.cells[cy * self.w + cx] = material

    def cell_at(self, x: float, y: float) -> tuple:
        return (math.floor((x - self.xmin) * self.inv), math.floor((self.ymax - y) * self.inv))

    def cell_center(self, cx: int, cy: int) -> tuple:
        return (self.xmin + (cx + 0.5) * self.cell, self.ymax - (cy + 0.5) * self.cell)

    def cell_top(self, cy: int) -> float:
        return self.ymax - cy * self.cell

    def is_solid(self, x: float, y: float) -> bool:
        if x < self.xmin or x >= self.xmax or y <= self.ymin or y > self.ymax:
            return False
        cx = min(self.w - 1, int((x - self.xmin) * self.inv))
        cy = min(self.h - 1, int((self.ymax - y) * self.inv))
        return self.cells[cy * self.w + cx] != EMPTY

    def material_at(self, x: float, y: float) -> int:
        cx, cy = self.cell_at(x, y)
        return self.get(cx, cy)

    # --- ranges -------------------------------------------------------------------
    def _x_range(self, x0: float, x1: float) -> range:
        a = max(0, math.ceil((x0 - self.xmin) * self.inv - 0.5))
        b = min(self.w - 1, math.floor((x1 - self.xmin) * self.inv - 0.5))
        return range(a, b + 1)

    def _y_range(self, y0: float, y1: float) -> range:
        a = max(0, math.ceil((self.ymax - y1) * self.inv - 0.5))
        b = min(self.h - 1, math.floor((self.ymax - y0) * self.inv - 0.5))
        return range(a, b + 1)

    # --- generation ---------------------------------------------------------------
    def fill_rect(self, x0: float, y0: float, x1: float, y1: float, material: int) -> None:
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        for cy in self._y_range(y0, y1):
            row = cy * self.w
            for cx in self._x_range(x0, x1):
                self.cells[row + cx] = material

    def fill_circle(self, xc: float, yc: float, r: float, material: int) -> None:
        r2 = r * r
        for cy in self._y_range(yc - r, yc + r):
            wy = self.ymax - (cy + 0.5) * self.cell
            for cx in self._x_range(xc - r, xc + r):
                wx = self.xmin + (cx + 0.5) * self.cell
                if (wx - xc) ** 2 + (wy - yc) ** 2 <= r2:
                    self.cells[cy * self.w + cx] = material

    def fill_where(self, predicate: Callable[[float, float], bool], material: int) -> None:
        for cy in range(self.h):
            wy = self.ymax - (cy + 0.5) * self.cell
            for cx in range(self.w):
                wx = self.xmin + (cx + 0.5) * self.cell
                if predicate(wx, wy):
                    self.cells[cy * self.w + cx] = material

    def fill_below(self, height: Callable[[float], float], material: int, depth: float = 1e9) -> None:
        """Fill every column from height(x) down by ``depth`` units."""
        for cx in range(self.w):
            wx = self.xmin + (cx + 0.5) * self.cell
            top = height(wx)
            for cy in self._y_range(top - depth, top):
                self.cells[cy * self.w + cx] = material

    # --- destruction --------------------------------------------------------------
    def carve_circle(self, xc: float, yc: float, r: float) -> list:
        """Remove DIRT cells within radius. Returns [(x, y, material), ...]."""
        removed = []
        r2 = r * r
        xs = self._x_range(xc - r, xc + r)
        ys = self._y_range(yc - r, yc + r)
        for cy in ys:
            wy = self.ymax - (cy + 0.5) * self.cell
            for cx in xs:
                wx = self.xmin + (cx + 0.5) * self.cell
                if (wx - xc) ** 2 + (wy - yc) ** 2 <= r2:
                    i = cy * self.w + cx
                    if self.cells[i] == DIRT:
                        self.cells[i] = EMPTY
                        removed.append((wx, wy, DIRT))
        if removed and len(xs) and len(ys):
            self.version += 1
            self._mark_dirty(xs.start, ys.start, xs.stop - 1, ys.stop - 1)
        return removed

    def _mark_dirty(self, x0: int, y0: int, x1: int, y1: int) -> None:
        if self._dirty is None:
            self._dirty = [x0, y0, x1, y1]
        else:
            d = self._dirty
            self._dirty = [min(d[0], x0), min(d[1], y0), max(d[2], x1), max(d[3], y1)]

    def consume_dirty(self) -> Optional[list]:
        d, self._dirty = self._dirty, None
        return d

    # --- queries ------------------------------------------------------------------
    def count(self, material: int) -> int:
        return self.cells.count(material)

    def standing_spots(self, clearance: float = 1.8, top_margin: float = 3.0) -> list:
        """World (x, surface_y) points where a player can stand."""
        need = math.ceil(clearance * self.inv)
        spots = []
        for cx in range(2, self.w - 2):
            for cy in range(need, self.h):
                if self.get(cx, cy) == EMPTY or self.get(cx, cy - 1) != EMPTY:
                    continue
                if self.get(cx - 1, cy) == EMPTY or self.get(cx + 1, cy) == EMPTY:
                    continue
                top = self.cell_top(cy)
                if top > self.ymax - top_margin:
                    continue
                clear = all(
                    self.get(cx + dx, cy - k) == EMPTY
                    for k in range(1, need + 1)
                    for dx in (-2, -1, 0, 1, 2)
                )
                if clear:
                    spots.append((self.xmin + (cx + 0.5) * self.cell, top))
        return spots
