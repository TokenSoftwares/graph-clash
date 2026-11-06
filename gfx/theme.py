"""UI colour palette and font loading."""

from __future__ import annotations

import os
import sys

import pygame

BG_TOP = (7, 9, 22)
BG_BOTTOM = (18, 12, 38)
PANEL = (16, 20, 42)
PANEL_LIGHT = (28, 34, 66)
BORDER = (58, 68, 128)
TEXT = (226, 232, 255)
TEXT_DIM = (140, 150, 192)
TEXT_FAINT = (126, 136, 180)  # >= 4.5:1 on every panel (WCAG AA, docs/UX_AUDIT.md P1)

BLUE = (64, 196, 255)
PURPLE = (170, 104, 255)
GREEN = (80, 255, 170)
PINK = (255, 92, 180)
RED = (255, 84, 104)
YELLOW = (255, 214, 90)
ORANGE = (255, 150, 60)

ARENA_BG_TOP = (11, 14, 32)
ARENA_BG_BOTTOM = (8, 10, 22)
GRID_MINOR = (20, 26, 50)
GRID_MAJOR = (34, 44, 84)
AXIS = (92, 112, 196)

# Bundled fonts (SIL Open Font License 1.1, see assets/fonts/README.md) give the same look on macOS,
# Windows, Linux and the browser. System fonts are only a fallback if the files are missing.
FONT_FILES = {
    (False, False): "Inter-Regular.ttf",
    (True, False): "Inter-SemiBold.ttf",
    (False, True): "JetBrainsMono-Regular.ttf",
    (True, True): "JetBrainsMono-Bold.ttf",
}
UI_FONTS = "avenirnext,avenir,segoeui,helveticaneue,helvetica,arial"
MONO_FONTS = "menlo,consolas,dejavusansmono,couriernew,monospace"


def asset_path(*parts: str) -> str:
    """Path to a bundled asset, also inside a packaged (PyInstaller) build."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", *parts)


_fonts: dict = {}

# Sizes the UI actually uses; pre-loaded a few per frame at start-up so that no screen has to
# load a font mid-animation (noticeable in the browser build).
UI_SIZES = (9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 22, 24, 26, 28, 30, 34, 44, 72, 84)
MONO_SIZES = (11, 12, 13, 14, 15, 16, 18, 20, 24)


def font(size: int, bold: bool = False, mono: bool = False) -> pygame.font.Font:
    key = (size, bold, mono)
    f = _fonts.get(key)
    if f is None:
        # Load by path: the browser (pygame-ce/WebAssembly) build can't open fonts from file objects.
        try:
            f = pygame.font.Font(asset_path("fonts", FONT_FILES[(bold, mono)]), size)
        except Exception:
            try:
                f = pygame.font.SysFont(MONO_FONTS if mono else UI_FONTS, size, bold=bold)
            except Exception:
                f = pygame.font.Font(None, int(size * 1.3))
        _fonts[key] = f
    return f


_MISSING_PROBE = "\U000F0000"  # private-use codepoint no bundled font defines: renders as the .notdef box
_glyph_cache: dict = {}


def _has_glyph(f: pygame.font.Font, ch: str, metric) -> bool:
    if metric is None:  # pygame reports missing glyphs as None ...
        return False
    key = (id(f), ch)
    known = _glyph_cache.get(key)
    if known is None:
        # ... pygame-ce (used by the browser build) reports the .notdef box's metrics instead,
        # so compare the rendering with the font's .notdef glyph.
        try:
            probe = f.render(_MISSING_PROBE, False, (255, 255, 255))
            img = f.render(ch, False, (255, 255, 255))
            known = not (img.get_size() == probe.get_size()
                         and pygame.image.tobytes(img, "RGB") == pygame.image.tobytes(probe, "RGB"))
        except (pygame.error, ValueError):
            known = True
        _glyph_cache[key] = known
    return known


def drawable(text: str, f: pygame.font.Font) -> str:
    """Replace characters the font has no glyph for (e.g. emoji in a name) with '?' instead of tofu boxes."""
    if text.isascii():
        return text
    try:
        metrics = f.metrics(text)
    except pygame.error:
        return text
    return "".join(ch if ch in " \t" or ch.isascii() or _has_glyph(f, ch, m) else "?"
                   for ch, m in zip(text, metrics))


def font_warmup_jobs() -> list:
    """Callables that pre-load every font size the UI uses (see gfx.draw.queue_warmup)."""
    jobs = [lambda s=s, b=b: font(s, b) for s in UI_SIZES for b in (False, True)]
    jobs += [lambda s=s, b=b: font(s, b, True) for s in MONO_SIZES for b in (False, True)]
    return jobs
