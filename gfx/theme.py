"""UI colour palette and font loading."""

from __future__ import annotations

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

UI_FONTS = "avenirnext,avenir,segoeui,helveticaneue,helvetica,arial"
MONO_FONTS = "menlo,consolas,dejavusansmono,couriernew,monospace"

_fonts: dict = {}


def font(size: int, bold: bool = False, mono: bool = False) -> pygame.font.Font:
    key = (size, bold, mono)
    f = _fonts.get(key)
    if f is None:
        try:
            f = pygame.font.SysFont(MONO_FONTS if mono else UI_FONTS, size, bold=bold)
        except Exception:
            f = pygame.font.Font(None, int(size * 1.3))
        _fonts[key] = f
    return f
