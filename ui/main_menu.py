"""Title screen."""

from __future__ import annotations

import math

import pygame

from game import config, web
from gfx import draw, theme
from gfx.background import AnimatedBackground

from .scene import Scene
from .widgets import Button


class MainMenu(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.bg = AnimatedBackground(quality=app.settings.graphics_quality)
        self.age = 0.0
        items = [
            ("PLAY", self._play, "success"),
            ("PRACTICE MODE", self._practice, "primary"),
            ("HOW TO PLAY", self._how_to, "accent"),
            ("SETTINGS", self._settings, "accent"),
            ("QUIT", self._quit, "danger"),
        ]
        if web.IS_WEB:
            items.pop()  # a browser tab can't be quit from inside the page
        self.buttons = [Button((640 - 170, 330 + i * 68, 340, 56), text, fn, style, 22)
                        for i, (text, fn, style) in enumerate(items)]
        from .how_to_play import warmup_jobs
        for job in warmup_jobs():
            draw.queue_warmup(job)
        self.selected = -1

    def _play(self) -> None:
        from .player_setup import PlayerSetupScene
        self.app.change_scene(PlayerSetupScene(self.app))

    def _practice(self) -> None:
        from modes.practice import PracticeScene
        self.app.change_scene(PracticeScene(self.app))

    def _how_to(self) -> None:
        from .how_to_play import HowToPlayScene
        self.app.change_scene(HowToPlayScene(self.app, self.bg))

    def _settings(self) -> None:
        from .settings_menu import SettingsScene
        self.app.change_scene(SettingsScene(self.app, self.bg))

    def _quit(self) -> None:
        self.app.running = False

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % len(self.buttons)
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % len(self.buttons)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and self.selected >= 0:
                self.buttons[self.selected].click()
            for i, b in enumerate(self.buttons):
                b.focused = i == self.selected
            return
        if event.type == pygame.MOUSEMOTION:
            self.selected = -1
            for b in self.buttons:
                b.focused = False
        for b in self.buttons:
            if b.handle_event(event):
                break

    def update(self, dt: float) -> None:
        self.age += dt
        self.bg.quality = self.app.settings.graphics_quality
        self.bg.update(dt)
        for b in self.buttons:
            b.update(dt)

    def draw(self, surf) -> None:
        self.bg.draw(surf)
        bob = math.sin(self.age * 1.6) * 4
        title = draw.glow_title(config.GAME_TITLE, 84, (255, 255, 255), theme.BLUE)
        k = draw.ease_out_cubic(self.age / 0.8)
        draw.blit_add(surf, title, title.get_rect(center=(640, 160 + bob - (1 - k) * 30)), k)
        sub = f"{config.GAME_SUBTITLE.upper()}  ·  y = f(x) IS YOUR WEAPON"
        draw.draw_text(surf, sub, (640, 232), 18, theme.GREEN, "center", bold=True, alpha=255 * k)
        draw.draw_text(surf, "Local hot-seat battles for 2-6 players  ·  bots  ·  destructible arenas",
                       (640, 262), 15, theme.TEXT_DIM, "center", alpha=255 * k)
        for i, b in enumerate(self.buttons):
            kb = draw.ease_out_back((self.age - 0.15 - i * 0.07) / 0.45)
            base = b.rect.copy()
            b.rect.x = int(base.x + (1 - kb) * -60)
            if kb > 0:
                b.draw(surf)
            b.rect = base
        footer = ("click the game once so it receives your keyboard  ·  arrows + Enter to navigate" if web.IS_WEB
                  else "offline  ·  F11 fullscreen  ·  arrows + Enter to navigate")
        draw.draw_text(surf, f"v{config.VERSION}  ·  {footer}",
                       (640, config.SCREEN_H - 18), 12, theme.TEXT_FAINT, "center")
