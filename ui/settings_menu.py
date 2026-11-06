"""Settings panel (usable as a full screen or as an in-game overlay)."""

from __future__ import annotations

import pygame

from game import web
from game.settings import PREVIEW_MODES, QUALITY_LEVELS
from gfx import draw, theme
from gfx.background import AnimatedBackground

from .scene import Scene
from .widgets import Button, Cycler, Slider, Toggle


class SettingsPanel:
    def __init__(self, app, on_close, center=(640, 372)):
        self.app = app
        self.on_close = on_close
        s = app.settings
        self.rect = pygame.Rect(0, 0, 580, 600)
        self.rect.center = center
        x = self.rect.x + 40
        w = self.rect.w - 80
        y = self.rect.y + 78
        row = 42

        def rowrect(i):
            return (x, y + i * row, w, 34)

        def set_attr(name):
            def apply(v):
                setattr(s, name, v)
                if name.endswith("volume"):
                    app.audio.update_volumes()
            return apply

        rows = iter(range(20))
        self.fullscreen_toggle = None
        self.widgets = [
            Slider(rowrect(next(rows)), "Master volume", s.master_volume, set_attr("master_volume")),
            Slider(rowrect(next(rows)), "Music volume", s.music_volume, set_attr("music_volume")),
            Slider(rowrect(next(rows)), "Sound effects", s.sfx_volume, set_attr("sfx_volume")),
        ]
        if not web.IS_WEB:  # in the browser, the page (itch.io) provides its own fullscreen button
            self.fullscreen_toggle = Toggle(rowrect(next(rows)), "Fullscreen  (F11)", s.fullscreen, app.set_fullscreen)
            self.widgets.append(self.fullscreen_toggle)
        self.widgets += [
            Cycler(rowrect(next(rows)), "Graphics quality", QUALITY_LEVELS, QUALITY_LEVELS.index(s.graphics_quality),
                   lambda i: setattr(s, "graphics_quality", QUALITY_LEVELS[i]), value_width=220),
            Toggle(rowrect(next(rows)), "Screen shake", s.screen_shake, set_attr("screen_shake")),
            Toggle(rowrect(next(rows)), "Particle effects", s.particles, set_attr("particles")),
            Cycler(rowrect(next(rows)), "Trajectory preview", PREVIEW_MODES, PREVIEW_MODES.index(s.preview_mode),
                   lambda i: setattr(s, "preview_mode", PREVIEW_MODES[i]), value_width=220),
            Toggle(rowrect(next(rows)), "Damage numbers", s.damage_numbers, set_attr("damage_numbers")),
            Toggle(rowrect(next(rows)), "Show FPS", s.show_fps, set_attr("show_fps")),
        ]
        self.back = Button((self.rect.centerx - 110, self.rect.bottom - 64, 220, 46), "DONE", self.close, "primary")
        self.widgets.append(self.back)

    def sync(self) -> None:
        if self.fullscreen_toggle is not None:
            self.fullscreen_toggle.value = self.app.settings.fullscreen

    def close(self) -> None:
        self.app.settings.save()
        self.on_close()

    def handle_event(self, event) -> bool:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.close()
            return True
        for w in self.widgets:
            if w.handle_event(event):
                if web.IS_WEB and w is not self.back:
                    self.app.settings.save()  # a browser tab can close at any moment: persist each change
                return True
        return self.rect.collidepoint(getattr(event, "pos", (-1, -1)))

    def update(self, dt: float) -> None:
        self.sync()
        for w in self.widgets:
            w.update(dt)

    def draw(self, surf) -> None:
        draw.panel(surf, self.rect.inflate(12, 12), draw.scale_color(theme.BLUE, 0.3), None, radius=20, alpha=80)
        draw.panel(surf, self.rect, theme.PANEL, theme.BLUE, radius=16, alpha=248, width=2)
        draw.draw_text(surf, "SETTINGS", (self.rect.centerx, self.rect.y + 24), 30, theme.TEXT, "midtop", bold=True)
        for w in self.widgets:
            w.draw(surf)


class SettingsScene(Scene):
    def __init__(self, app, background=None):
        super().__init__(app)
        self.bg = background or AnimatedBackground(quality=app.settings.graphics_quality)
        self.panel = SettingsPanel(app, self._back)

    def _back(self) -> None:
        self.app.go_to_menu()

    def handle_event(self, event) -> None:
        self.panel.handle_event(event)

    def update(self, dt: float) -> None:
        self.bg.quality = self.app.settings.graphics_quality
        self.bg.update(dt)
        self.panel.update(dt)

    def draw(self, surf) -> None:
        self.bg.draw(surf)
        self.panel.draw(surf)
