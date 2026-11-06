"""The 'y = [ ... ]' input bar with FIRE, direction, clear, help and history."""

from __future__ import annotations

import math

import pygame

from game import config
from gfx import draw, theme

from .widgets import Button, TextInput, play_sound

INFO, OK, WARN, ERROR = "info", "ok", "warn", "error"
_MSG_COLORS = {INFO: theme.TEXT_DIM, OK: theme.GREEN, WARN: theme.YELLOW, ERROR: theme.RED}


class EquationBar:
    def __init__(self, rect, on_fire, on_change, on_direction=None, on_help=None, on_history=None,
                 recall_source=None):
        self.rect = pygame.Rect(rect)
        self.on_fire = on_fire
        self.on_change = on_change
        self.on_direction = on_direction
        self.recall_source = recall_source
        self.recall_index = None
        self.direction = 1
        self.valid = False
        self.enabled = True
        self.accent = theme.BLUE
        self.message = ("", INFO)
        self.t = 0.0

        x, y = self.rect.topleft
        bh = 46
        by = y + 4
        right = self.rect.right
        self.history_btn = None
        if on_history:
            self.history_btn = Button((right - 112, by, 112, bh), "HISTORY", on_history, "accent", 15)
            right -= 122
        self.fire_btn = Button((right - 140, by, 140, bh), "FIRE", self._fire, "success", 22)
        right -= 150
        self.dir_btn = Button((right - 124, by, 124, bh), "", self.toggle_direction, "primary", 16, icon=self._dir_icon)
        right -= 134
        self.clear_btn = Button((right - 84, by, 84, bh), "CLEAR", self._clear, "ghost", 15)
        right -= 94
        self.help_btn = Button((x, by, 46, bh), "?", on_help, "accent", 22)
        self.input = TextInput((x + 112, by, right - (x + 112), bh), placeholder="type a function of x, e.g. 0.5*x",
                               size=20, mono=True, max_len=config.MAX_EQUATION_LENGTH,
                               on_change=self._changed, on_submit=self._fire, blur_on_outside=False)
        self.widgets = [w for w in (self.input, self.help_btn, self.clear_btn, self.dir_btn, self.fire_btn,
                                    self.history_btn) if w is not None]

    # --- state --------------------------------------------------------------------
    @property
    def text(self) -> str:
        return self.input.text

    def set_text(self, text: str, notify: bool = True) -> None:
        self.input.set_text(text, notify=False)
        self.recall_index = None
        if notify:
            self.on_change(self.input.text)

    def set_accent(self, color) -> None:
        self.accent = color
        self.input.accent = color

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self.input.enabled = enabled
        self.input.focused = enabled
        self.clear_btn.enabled = enabled
        self.dir_btn.enabled = enabled
        self._sync_fire()

    def set_valid(self, valid: bool) -> None:
        self.valid = valid
        self.input.valid = valid
        self._sync_fire()

    def _sync_fire(self) -> None:
        self.fire_btn.enabled = self.enabled and self.valid

    def set_message(self, text: str, kind: str = INFO) -> None:
        self.message = (text, kind)

    def set_direction(self, d: int, notify: bool = False) -> None:
        self.direction = 1 if d >= 0 else -1
        if notify and self.on_direction:
            self.on_direction(self.direction)

    def toggle_direction(self) -> None:
        if not self.enabled:
            return
        self.set_direction(-self.direction, notify=True)

    def focus(self) -> None:
        self.input.focused = True

    # --- actions ------------------------------------------------------------------
    def _fire(self) -> None:
        if self.enabled and self.valid:
            self.on_fire()
        elif self.enabled:
            play_sound("error")

    def _clear(self) -> None:
        self.set_text("")
        self.input.focused = True

    def _changed(self, text: str) -> None:
        self.recall_index = None
        self.on_change(text)

    def _recall(self, step: int) -> None:
        items = self.recall_source() if self.recall_source else []
        if not items:
            return
        if self.recall_index is None:
            idx = len(items) - 1 if step < 0 else None
        else:
            idx = self.recall_index + step
            if idx < 0:
                idx = 0
            elif idx >= len(items):
                idx = None
        if idx is None:
            self.input.set_text("")
        else:
            self.input.set_text(items[idx])
        self.on_change(self.input.text)
        self.recall_index = idx

    def handle_event(self, event) -> bool:
        if event.type == pygame.KEYDOWN and self.enabled:
            if event.key == pygame.K_TAB:
                self.toggle_direction()
                play_sound("click")
                return True
            if event.key == pygame.K_UP:
                self._recall(-1)
                return True
            if event.key == pygame.K_DOWN:
                self._recall(1)
                return True
        for w in self.widgets:
            if w.handle_event(event):
                return True
        return False

    def update(self, dt: float) -> None:
        self.t += dt
        for w in self.widgets:
            w.update(dt)

    # --- drawing ------------------------------------------------------------------
    def _dir_icon(self, surf, rect, color) -> None:
        d = self.direction
        ax = rect.right - 22 if d > 0 else rect.x + 22
        label_x = rect.centerx + (-10 if d > 0 else 10)
        draw.arrow(surf, (ax, rect.centery), d, 9, self.accent if self.enabled else theme.TEXT_FAINT)
        draw.draw_text(surf, "RIGHT" if d > 0 else "LEFT", (label_x, rect.centery), 16, color, "center", bold=True)

    def draw(self, surf) -> None:
        r = self.rect
        draw.panel(surf, r.inflate(16, 10), (12, 15, 34), draw.scale_color(self.accent, 0.5), radius=14, alpha=235)
        if self.fire_btn.enabled:
            pulse = 0.5 + 0.5 * math.sin(self.t * 5)
            draw.blit_glow(surf, self.fire_btn.rect.center, draw.scale_color(theme.GREEN, 0.25 + 0.2 * pulse), 70)
        for w in self.widgets:
            w.draw(surf)
        draw.draw_text(surf, "y =", (self.input.rect.x - 10, self.input.rect.centery), 24, self.accent, "midright",
                       bold=True, mono=True)
        text, kind = self.message
        my = self.input.rect.bottom + 13
        if text:
            draw.draw_text(surf, draw.fit_text(text, 14, self.input.rect.w + 160), (self.input.rect.x, my), 14,
                           _MSG_COLORS.get(kind, theme.TEXT_DIM), "midleft", bold=kind != INFO)
        hint = "Enter fire  ·  Tab direction  ·  Up/Down recall  ·  Esc pause"
        draw.draw_text(surf, hint, (self.rect.right, my), 12, theme.TEXT_FAINT, "midright")
