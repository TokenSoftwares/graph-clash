"""Trajectory tracing shared by previews, real shots and the AI.

Coordinate convention
---------------------
World coordinates are mathematical: +x right, +y up. A shot is traced in the
shooter's *local* frame, where local x is the distance travelled in the
firing direction and the curve is anchored at the shooter:

    world_x = origin_x + direction * (t - t0)
    world_y = origin_y + f(t) - f(t0)

``t0`` is 0 for functions defined at zero; otherwise it is the first small
offset in ``config.START_OFFSETS`` where f is defined (e.g. log(x)).
The preview and the fired projectile use this exact same function, so they are
always identical.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass
from typing import Callable, Optional

from . import config

HitTest = Callable[[float, float], Optional[tuple]]

END_TERRAIN = "terrain"
END_PLAYER = "player"
END_OUT = "out"
END_UNDEFINED = "undefined"
END_LIMIT = "limit"


class DomainError(ValueError):
    """The function cannot be anchored at the shooter."""


@dataclass
class Trajectory:
    points: list
    cumulative: list
    end_reason: str
    hit_player: Optional[int] = None
    start_t: float = 0.0
    direction: int = 1

    @property
    def length(self) -> float:
        return self.cumulative[-1] if self.cumulative else 0.0

    @property
    def end_point(self) -> tuple:
        return self.points[-1]

    def index_at(self, distance: float) -> int:
        return min(len(self.points) - 1, bisect_left(self.cumulative, distance))

    def point_at(self, distance: float) -> tuple:
        if distance <= 0 or len(self.points) == 1:
            return self.points[0]
        if distance >= self.length:
            return self.points[-1]
        i = bisect_left(self.cumulative, distance)
        d0, d1 = self.cumulative[i - 1], self.cumulative[i]
        s = (distance - d0) / (d1 - d0) if d1 > d0 else 0.0
        (x0, y0), (x1, y1) = self.points[i - 1], self.points[i]
        return (x0 + (x1 - x0) * s, y0 + (y1 - y0) * s)

    def closest_distance(self, x: float, y: float, stride: int = 1) -> float:
        best = float("inf")
        for px, py in self.points[::stride]:
            d = (px - x) ** 2 + (py - y) ** 2
            if d < best:
                best = d
        return math.sqrt(best)


def _finite(v: float) -> bool:
    return v == v and -1e9 < v < 1e9


def find_start(f: Callable[[float], float]) -> float:
    huge = False
    for t0 in config.START_OFFSETS:
        v = f(t0)
        if _finite(v):
            return t0
        huge = huge or v == v  # a real number, just enormous (or infinite)
    if huge:
        raise DomainError("The numbers are too large to draw - use smaller values")
    raise DomainError("f(x) is undefined at x = 0 - try shifting it, e.g. log(x + 1)")


def instant_fizzle(traj: "Trajectory") -> bool:
    """True when a shot dies right at the shooter (curve far too steep there, like 1/x)."""
    return traj.end_reason == END_UNDEFINED and traj.length < 0.5


STEEP_START_HINT = "Too steep at the start - the shot fizzles at once (for 1/x try 1/(x + 1), or use smaller numbers)"


def trace(
    f: Callable[[float], float],
    origin: tuple,
    direction: int,
    bounds: tuple,
    hit_test: Optional[HitTest] = None,
) -> Trajectory:
    """Trace y = f(x) from ``origin`` until it hits something or leaves bounds."""
    direction = 1 if direction >= 0 else -1
    t0 = find_start(f)
    y0 = f(t0)
    ox, oy = origin
    xmin, ymin, xmax, ymax = bounds

    points = [(ox, oy)]
    cumulative = [0.0]
    end_reason = END_LIMIT
    hit_player = None

    t = t0
    px, py = ox, oy
    dt = config.TRACE_INITIAL_DT
    total = 0.0
    max_seg = config.TRACE_MAX_SEGMENT
    target_seg = config.TRACE_TARGET_SEGMENT
    min_dt = config.TRACE_MIN_DT
    step_len = config.COLLISION_STEP

    while len(points) < config.TRACE_MAX_POINTS:
        nt = t + dt
        v = f(nt)
        if not _finite(v):
            if dt > min_dt:
                dt = max(dt * 0.5, min_dt)
                continue
            end_reason = END_UNDEFINED
            break
        nx = ox + direction * (nt - t0)
        ny = oy + (v - y0)
        seg = math.hypot(nx - px, ny - py)
        if seg > max_seg and dt > min_dt:
            dt = max(dt * 0.5, min_dt)
            continue
        if seg > config.TRACE_MAX_JUMP:
            end_reason = END_UNDEFINED  # discontinuity / asymptote
            break

        # Continuous collision detection along the segment.
        n = max(1, math.ceil(seg / step_len))
        stopped = False
        for i in range(1, n + 1):
            s = i / n
            qx = px + (nx - px) * s
            qy = py + (ny - py) * s
            if qx < xmin or qx > xmax or qy < ymin or qy > ymax:
                end_reason = END_OUT
                stopped = True
            elif hit_test is not None:
                hit = hit_test(qx, qy)
                if hit:
                    end_reason, hit_player = hit
                    stopped = True
            if stopped:
                total += math.hypot(qx - px, qy - py)
                points.append((qx, qy))
                cumulative.append(total)
                break
        if stopped:
            break

        total += seg
        points.append((nx, ny))
        cumulative.append(total)
        px, py, t = nx, ny, nt
        if total > config.TRACE_MAX_LENGTH:
            end_reason = END_LIMIT
            break
        if seg < target_seg * 0.5:
            dt = min(dt * 1.6, config.TRACE_MAX_DT)
        elif seg > target_seg:
            dt = max(dt * 0.75, min_dt)

    return Trajectory(points, cumulative, end_reason, hit_player, t0, direction)


def initial_angle(traj: Trajectory) -> float:
    """Launch angle (radians) relative to the firing direction, for aiming visuals."""
    if len(traj.points) < 2:
        return 0.0
    (x0, y0) = traj.points[0]
    x1, y1 = traj.points[min(len(traj.points) - 1, 4)]
    return math.atan2(y1 - y0, abs(x1 - x0) + 1e-9)
