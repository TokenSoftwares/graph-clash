"""Drawing helpers: cached text, panels, glow sprites, dashed lines, easing."""

from __future__ import annotations

import math
import time
from collections import OrderedDict, deque

import pygame

from . import theme

_text_cache: "OrderedDict[tuple, pygame.Surface]" = OrderedDict()
_TEXT_CACHE_MAX = 800
_panel_cache: dict = {}
_glow_cache: "OrderedDict[tuple, pygame.Surface]" = OrderedDict()
_GLOW_CACHE_MAX = 400
_title_cache: "OrderedDict[tuple, pygame.Surface]" = OrderedDict()
_TITLE_CACHE_MAX = 48
_wrap_cache: "OrderedDict[tuple, list]" = OrderedDict()
_warmup: deque = deque()


# --- warm-up ---------------------------------------------------------------------
def queue_warmup(fn) -> None:
    """Defer an expensive cache fill (font size, glow title...) to an idle slice of a later frame."""
    _warmup.append(fn)


def run_warmup(budget: float = 0.003) -> None:
    """Run queued warm-up work for up to ``budget`` seconds (at least one item if any is queued)."""
    deadline = time.perf_counter() + budget
    while _warmup:
        fn = _warmup.popleft()
        try:
            fn()
        except Exception:
            pass
        if time.perf_counter() >= deadline:
            break


# --- math helpers ---------------------------------------------------------------
def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(a: tuple, b: tuple, t: float) -> tuple:
    t = max(0.0, min(1.0, t))
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def scale_color(c: tuple, k: float) -> tuple:
    return (max(0, min(255, int(c[0] * k))), max(0, min(255, int(c[1] * k))), max(0, min(255, int(c[2] * k))))


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2


# --- text ---------------------------------------------------------------------
def render_text(text: str, size: int, color: tuple, bold: bool = False, mono: bool = False) -> pygame.Surface:
    key = (text, size, color, bold, mono)
    surf = _text_cache.get(key)
    if surf is not None:
        _text_cache.move_to_end(key)
        return surf
    f = theme.font(size, bold, mono)
    surf = f.render(theme.drawable(text, f), True, color)
    _text_cache[key] = surf
    if len(_text_cache) > _TEXT_CACHE_MAX:
        _text_cache.popitem(last=False)
    return surf


def draw_text(surf, text, pos, size=20, color=theme.TEXT, anchor="topleft", bold=False, mono=False,
              shadow=False, alpha=None) -> pygame.Rect:
    img = render_text(str(text), size, color, bold, mono)
    rect = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if shadow:
        sh = render_text(str(text), size, (0, 0, 0), bold, mono)
        surf.blit(sh, rect.move(2, 2))
    if alpha is not None and alpha < 255:
        img = img.copy()
        img.set_alpha(max(0, int(alpha)))
    surf.blit(img, rect)
    return rect


def fit_text(text: str, size: int, max_width: int, bold: bool = False, mono: bool = False) -> str:
    f = theme.font(size, bold, mono)
    if f.size(text)[0] <= max_width:
        return text
    while text and f.size(text + "...")[0] > max_width:
        text = text[:-1]
    return text + "..."


def wrap_text(text: str, size: int, max_width: int, bold: bool = False) -> list:
    key = (text, size, max_width, bold)
    cached = _wrap_cache.get(key)
    if cached is not None:
        return cached
    lines = _wrap(text, size, max_width, bold)
    _wrap_cache[key] = lines
    if len(_wrap_cache) > 256:
        _wrap_cache.popitem(last=False)
    return lines


def _wrap(text: str, size: int, max_width: int, bold: bool) -> list:
    f = theme.font(size, bold)
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if f.size(trial)[0] <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def glow_title(text: str, size: int, color: tuple, glow_color: tuple) -> pygame.Surface:
    """Bright text with a soft neon halo (for use with BLEND_RGB_ADD). Cached, LRU-bounded.

    The halo is blurred on a quarter-size canvas and scaled up once, which looks the same as
    blurring at full size but costs a fraction of the time (this matters in the browser build).
    """
    key = (text, size, color, glow_color)
    cached = _title_cache.get(key)
    if cached is not None:
        _title_cache.move_to_end(key)
        return cached
    f = theme.font(size, bold=True)
    text = theme.drawable(text, f)
    core = f.render(text, True, color)
    pad = size // 2
    w, h = core.get_width() + pad * 2, core.get_height() + pad * 2
    base = pygame.Surface((w, h))
    base.fill((0, 0, 0))
    base.blit(f.render(text, True, glow_color), (pad, pad))
    qw, qh = max(1, w // 4), max(1, h // 4)
    quarter = pygame.transform.smoothscale(base, (qw, qh))
    halo = pygame.Surface((qw, qh))
    halo.fill((0, 0, 0))
    wide = pygame.transform.smoothscale(pygame.transform.smoothscale(quarter, (max(1, qw // 2), max(1, qh // 2))),
                                        (qw, qh))
    for _ in range(3):
        halo.blit(wide, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    for _ in range(2):
        halo.blit(quarter, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    out = pygame.transform.smoothscale(halo, (w, h))
    half = pygame.transform.smoothscale(pygame.transform.smoothscale(base, (max(1, w // 2), max(1, h // 2))), (w, h))
    out.blit(half, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    out.blit(core, (pad, pad))
    _title_cache[key] = out
    if len(_title_cache) > _TITLE_CACHE_MAX:
        _title_cache.popitem(last=False)
    return out


def blit_add(surf, img, rect, k: float = 1.0) -> None:
    """Additively blend ``img`` (black = transparent), optionally faded by ``k``."""
    if k <= 0:
        return
    if k < 0.999:
        img = img.copy()
        v = int(255 * k)
        img.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
    surf.blit(img, rect, special_flags=pygame.BLEND_RGB_ADD)


# --- panels -------------------------------------------------------------------
def panel_surface(size: tuple, fill: tuple = theme.PANEL, border: tuple | None = theme.BORDER,
                  radius: int = 12, alpha: int = 235, width: int = 1) -> pygame.Surface:
    key = (size, fill, border, radius, alpha, width)
    s = _panel_cache.get(key)
    if s is None:
        s = pygame.Surface(size, pygame.SRCALPHA)
        r = pygame.Rect(0, 0, *size)
        pygame.draw.rect(s, (*fill, alpha), r, border_radius=radius)
        if border is not None and width > 0:
            pygame.draw.rect(s, (*border, 255), r, width=width, border_radius=radius)
        if len(_panel_cache) > 400:
            _panel_cache.clear()
        _panel_cache[key] = s
    return s


def panel(surf, rect, fill=theme.PANEL, border=theme.BORDER, radius=12, alpha=235, width=1) -> None:
    rect = pygame.Rect(rect)
    if rect.w <= 0 or rect.h <= 0:
        return
    surf.blit(panel_surface(rect.size, fill, border, radius, alpha, width), rect.topleft)


def dim_screen(surf, alpha: int = 150) -> None:
    shade = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    shade.fill((4, 5, 12, alpha))
    surf.blit(shade, (0, 0))


# --- glow -----------------------------------------------------------------------
def glow_sprite(color: tuple, radius: int) -> pygame.Surface:
    radius = max(2, int(radius))
    # Fading particles change colour every frame; quantising keeps the cache from churning.
    color = tuple(min(255, (c + 4) & ~7) for c in color)
    key = (color, radius)
    s = _glow_cache.get(key)
    if s is not None:
        _glow_cache.move_to_end(key)
        return s
    s = pygame.Surface((radius * 2, radius * 2))
    s.fill((0, 0, 0))
    for r in range(radius, 0, -1):
        k = (1.0 - r / radius) ** 2
        pygame.draw.circle(s, scale_color(color, k * 0.9), (radius, radius), r)
    _glow_cache[key] = s
    if len(_glow_cache) > _GLOW_CACHE_MAX:
        _glow_cache.popitem(last=False)
    return s


def blit_glow(surf, pos, color, radius) -> None:
    g = glow_sprite(color, radius)
    surf.blit(g, (int(pos[0] - g.get_width() / 2), int(pos[1] - g.get_height() / 2)),
              special_flags=pygame.BLEND_RGB_ADD)


# --- lines --------------------------------------------------------------------
def thin_points(points: list, min_px: float = 2.5) -> list:
    if len(points) < 3:
        return list(points)
    out = [points[0]]
    lx, ly = points[0]
    m2 = min_px * min_px
    for x, y in points[1:-1]:
        if (x - lx) ** 2 + (y - ly) ** 2 >= m2:
            out.append((x, y))
            lx, ly = x, y
    out.append(points[-1])
    return out


def dashed_polyline(surf, points, color, width=2, dash=10.0, gap=7.0, phase=0.0) -> None:
    if len(points) < 2:
        return
    period = dash + gap
    pos = phase % period
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg <= 0:
            continue
        done = 0.0
        while done < seg:
            in_dash = pos < dash
            remain = (dash - pos) if in_dash else (period - pos)
            step = min(remain, seg - done)
            if in_dash:
                a = done / seg
                b = (done + step) / seg
                pygame.draw.line(surf, color, (x0 + (x1 - x0) * a, y0 + (y1 - y0) * a),
                                 (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b), width)
            done += step
            pos = (pos + step) % period


_gradient_cache: dict = {}


def vertical_gradient(size: tuple, top: tuple, bottom: tuple) -> pygame.Surface:
    """Cached; callers blit it and must not draw on it."""
    key = (tuple(size), tuple(top), tuple(bottom))
    s = _gradient_cache.get(key)
    if s is None:
        w, h = size
        s = pygame.Surface((w, h))
        for y in range(h):
            pygame.draw.line(s, lerp_color(top, bottom, y / max(1, h - 1)), (0, y), (w, y))
        if len(_gradient_cache) > 16:
            _gradient_cache.clear()
        _gradient_cache[key] = s
    return s


def arrow(surf, center, direction, size, color) -> None:
    cx, cy = center
    d = 1 if direction >= 0 else -1
    pts = [(cx + d * size, cy), (cx - d * size * 0.6, cy - size * 0.8), (cx - d * size * 0.6, cy + size * 0.8)]
    pygame.draw.polygon(surf, color, pts)
