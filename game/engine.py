"""Application shell: window, main loop, scene switching with fades."""

from __future__ import annotations

import math
import os
import sys
import time
import traceback

import pygame

from . import config, web
from .audio import Audio, mixer_config
from .settings import Settings

CRASH_LOG = os.path.join(os.path.expanduser("~"), ".graph_clash", "error.log")


class App:
    FADE_TIME = 0.22

    def __init__(self, settings: Settings | None = None):
        pygame.mixer.pre_init(*mixer_config())  # must precede pygame.init()
        pygame.init()
        self.settings = settings or Settings.load()
        pygame.display.set_caption(f"{config.GAME_TITLE} - {config.GAME_SUBTITLE}")
        self._set_icon()
        flags = pygame.SCALED | pygame.RESIZABLE
        try:
            self.screen = pygame.display.set_mode((config.SCREEN_W, config.SCREEN_H), flags, vsync=1)
        except pygame.error:
            self.screen = pygame.display.set_mode((config.SCREEN_W, config.SCREEN_H), flags)
        if self.settings.fullscreen:
            self._apply_fullscreen(True)
        pygame.key.set_repeat(380, 35)
        pygame.key.start_text_input()
        self.clock = pygame.time.Clock()
        self.audio = Audio(self.settings)
        self.time = 0.0
        self.running = True
        self.scene = None
        self._pending = None
        self._fade = 0.0          # 0 = clear, 1 = black
        self._fade_dir = 0        # +1 fading out, -1 fading in
        self.last_config = None   # remembered match setup
        self.toast = None         # (text, time_left)
        self._held_keys: set = set()

        from ui import widgets
        widgets.SOUND_HOOK = self.audio.play
        from gfx import draw, theme
        for job in theme.font_warmup_jobs():
            draw.queue_warmup(job)

    def _set_icon(self) -> None:
        icon = pygame.Surface((32, 32), pygame.SRCALPHA)
        pygame.draw.circle(icon, (16, 20, 42), (16, 16), 16)
        pts = [(x, 16 - 10 * math.sin((x - 4) / 24 * 6.28)) for x in range(4, 29)]
        pygame.draw.lines(icon, (80, 255, 170), False, pts, 3)
        pygame.display.set_icon(icon)

    # --- scenes -------------------------------------------------------------------
    def change_scene(self, scene, fade: bool = True) -> None:
        if self.scene is None or not fade:
            self.scene = scene
            scene.on_enter()
            self._fade = 1.0 if fade else 0.0
            self._fade_dir = -1 if fade else 0
            return
        self._pending = scene
        self._fade_dir = 1

    def go_to_menu(self) -> None:
        from ui.main_menu import MainMenu
        self.change_scene(MainMenu(self))

    # --- display ------------------------------------------------------------------
    def _apply_fullscreen(self, want: bool) -> None:
        try:
            is_full = bool(pygame.display.get_surface().get_flags() & pygame.FULLSCREEN)
            if want != is_full:
                pygame.display.toggle_fullscreen()
        except pygame.error:
            pass

    def set_fullscreen(self, value: bool) -> None:
        self.settings.fullscreen = value
        self._apply_fullscreen(value)

    def show_toast(self, text: str, seconds: float = 2.5) -> None:
        self.toast = [text, seconds]

    # --- loop -----------------------------------------------------------------------
    def run(self, max_frames: int | None = None) -> None:
        if self.scene is None:
            self.go_to_menu()
        frames = 0
        while self.running:
            dt = min(self.clock.tick(config.FPS) / 1000.0, 0.05)
            self.time += dt
            self._frame(dt)
            frames += 1
            if max_frames is not None and frames >= max_frames:
                break
        self.settings.save()
        self.audio.shutdown()
        pygame.quit()

    # Keys that trigger one-shot actions (fire, continue, confirm, back). Holding
    # one down must not repeat the action: OS key-repeat would otherwise fire the
    # next player's shot or skip a screen after a scene change.
    ACTION_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE)

    def _is_key_repeat(self, event) -> bool:
        if event.type == pygame.KEYUP:
            self._held_keys.discard(event.key)
            return False
        if event.type != pygame.KEYDOWN or event.key not in self.ACTION_KEYS:
            return False
        if event.key in self._held_keys:
            return True
        self._held_keys.add(event.key)
        return False

    async def run_async(self) -> None:
        """Browser main loop: identical frames, but yields to the browser every frame."""
        import asyncio
        if self.scene is None:
            self.go_to_menu()
        frames, worst, window_start = 0, 0.0, self.time
        while self.running:
            dt = min(self.clock.tick(config.FPS) / 1000.0, 0.05)
            self.time += dt
            t0 = time.perf_counter()
            self._frame(dt)  # also advances audio (Audio.pump) exactly once per frame
            worst = max(worst, time.perf_counter() - t0)
            frames += 1
            if self.time - window_start >= 5.0:
                web.log(f"[perf] scene={type(self.scene).__name__} fps={frames / (self.time - window_start):.1f} "
                        f"worst_frame_ms={worst * 1000:.0f}")
                frames, worst, window_start = 0, 0.0, self.time
            await asyncio.sleep(0)
        self.settings.save()

    def _frame(self, dt: float) -> None:
        t0 = time.perf_counter()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                return
            if event.type == pygame.WINDOWFOCUSLOST:
                self._held_keys.clear()  # key-ups are not delivered while unfocused
            if self._is_key_repeat(event):
                continue
            if not web.IS_WEB and event.type == pygame.KEYDOWN and (
                event.key == pygame.K_F11
                or (event.key == pygame.K_RETURN and event.mod & pygame.KMOD_ALT)
                or (event.key == pygame.K_f and event.mod & pygame.KMOD_META and event.mod & pygame.KMOD_CTRL)
            ):
                self.set_fullscreen(not self.settings.fullscreen)
                continue
            if self._fade_dir == 0:
                self._guard(self.scene.handle_event, event)

        t1 = time.perf_counter()
        self._guard(self.scene.update, dt)
        if self._fade_dir:
            self._fade += self._fade_dir * dt / self.FADE_TIME
            if self._fade >= 1.0 and self._pending is not None:
                self._fade = 1.0
                self.scene = self._pending
                self._pending = None
                self._guard(self.scene.on_enter)
                self._fade_dir = -1
            elif self._fade <= 0.0:
                self._fade = 0.0
                self._fade_dir = 0

        t2 = time.perf_counter()
        self._guard(self.scene.draw, self.screen)
        if self._fade > 0:
            shade = pygame.Surface(self.screen.get_size())
            shade.fill((4, 5, 12))
            shade.set_alpha(int(255 * min(1.0, self._fade)))
            self.screen.blit(shade, (0, 0))
        self._draw_overlay(dt)
        pygame.display.flip()
        self.audio.pump()  # starts the music once synthesised; only the main thread touches the mixer
        t3 = time.perf_counter()
        from gfx import draw
        draw.run_warmup(0.003)  # fill font/title caches in idle slices so later screens don't hitch
        t4 = time.perf_counter()
        if web.DEBUG and t4 - t0 > 0.08:
            web.log(f"[slow] {(t4 - t0) * 1000:.0f} ms scene={type(self.scene).__name__} events={(t1 - t0) * 1000:.0f} "
                    f"update={(t2 - t1) * 1000:.0f} draw={(t3 - t2) * 1000:.0f} warmup={(t4 - t3) * 1000:.0f}")

    def _draw_overlay(self, dt: float) -> None:
        from gfx import draw, theme
        if self.toast:
            self.toast[1] -= dt
            if self.toast[1] <= 0:
                self.toast = None
            else:
                img = draw.render_text(self.toast[0], 18, theme.TEXT, bold=True)
                r = img.get_rect(midtop=(config.SCREEN_W // 2, 14)).inflate(28, 14)
                draw.panel(self.screen, r, theme.PANEL_LIGHT, theme.PINK, radius=10)
                self.screen.blit(img, img.get_rect(center=r.center))
        if self.settings.show_fps:
            draw.draw_text(self.screen, f"{self.clock.get_fps():.0f} FPS", (config.SCREEN_W - 8, config.SCREEN_H - 6),
                           12, theme.TEXT_DIM, "bottomright", mono=True)

    def _guard(self, fn, *args) -> None:
        """Never let an unexpected error close the game: log it and recover to the menu."""
        try:
            fn(*args)
        except Exception:
            text = traceback.format_exc()
            sys.stderr.write(text)
            web.error("[error] " + text)
            try:
                os.makedirs(os.path.dirname(CRASH_LOG), exist_ok=True)
                with open(CRASH_LOG, "a", encoding="utf-8") as fh:
                    fh.write(text + "\n")
            except OSError:
                pass
            if os.environ.get("GRAPH_CLASH_STRICT"):
                raise
            from ui.main_menu import MainMenu
            self.show_toast("Something went wrong - returned to the menu (details in error.log)", 4.0)
            self._pending = None
            self._fade_dir = 0
            self._fade = 0.0
            if not isinstance(self.scene, MainMenu):
                self.scene = MainMenu(self)
                self.scene.on_enter()
