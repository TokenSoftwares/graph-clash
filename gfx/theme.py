"""UI colour palette and font loading."""

from __future__ import annotations

import io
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
TEXT_FAINT = (88, 96, 138)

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
_font_data: dict = {}

# Sizes the UI actually uses; pre-loaded a few per frame at start-up so that no screen has to
# load a font mid-animation (noticeable in the browser build).
UI_SIZES = (9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 22, 24, 26, 28, 30, 34, 44, 72, 84)
MONO_SIZES = (11, 12, 13, 14, 15, 16, 18, 20, 24)


def _font_bytes(name: str) -> bytes:
    data = _font_data.get(name)
    if data is None:
        with open(asset_path("fonts", name), "rb") as fh:
            data = fh.read()
        _font_data[name] = data
    return data


def font(size: int, bold: bool = False, mono: bool = False) -> pygame.font.Font:
    key = (size, bold, mono)
    f = _fonts.get(key)
    if f is None:
        try:
            f = pygame.font.Font(io.BytesIO(_font_bytes(FONT_FILES[(bold, mono)])), size)
        except (OSError, pygame.error, FileNotFoundError):
            try:
                f = pygame.font.SysFont(MONO_FONTS if mono else UI_FONTS, size, bold=bold)
            except Exception:
                f = pygame.font.Font(None, int(size * 1.3))
        _fonts[key] = f
    return f


def drawable(text: str, f: pygame.font.Font) -> str:
    """Replace characters the font has no glyph for (e.g. emoji in a name) with '?' instead of tofu boxes."""
    if text.isascii():
        return text
    try:
        metrics = f.metrics(text)
    except pygame.error:
        return text
    return "".join(ch if m is not None or ch in " \t" else "?" for ch, m in zip(text, metrics))


def font_warmup_jobs() -> list:
    """Callables that pre-load every font size the UI uses (see gfx.draw.queue_warmup)."""
    jobs = [lambda s=s, b=b: font(s, b) for s in UI_SIZES for b in (False, True)]
    jobs += [lambda s=s, b=b: font(s, b, True) for s in MONO_SIZES for b in (False, True)]
    return jobs
