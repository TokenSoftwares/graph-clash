"""Practice sandbox: draggable shooter and target, zoomable grid, no pressure."""

from __future__ import annotations

import math

import pygame

from game import config
from game.camera import Camera
from game.collision import simulate_shot
from game.effects import EffectsManager
from game.math_engine import (END_LIMIT, END_OUT, END_PLAYER, END_TERRAIN, END_UNDEFINED, STEEP_START_HINT,
                              DomainError, initial_angle, instant_fizzle)
from game.math_parser import try_parse
from game.player import Player
from game.projectile import ProjectileAnimation
from game.terrain import DIRT, Terrain
from gfx import draw, theme
from gfx.arena_view import ArenaView, draw_local_axes, draw_mouse_readout
from gfx.characters import draw_dummy, draw_player
from gfx.terrain_view import TerrainRenderer
from game.arena import THEMES
from ui.equation_input import ERROR, INFO, OK, WARN, EquationBar
from ui.overlays import HelpOverlay
from ui.scene import Scene
from ui.widgets import Button, Toggle

ARENA_AREA = pygame.Rect(20, 72, 920, 470)
SIDE = pygame.Rect(960, 72, 300, 540)
BAR_RECT = pygame.Rect(28, 628, 1224, 78)
ZOOMS = [(10.0, 5.0), (20.0, 10.0), (30.0, 15.0), (40.0, 20.0)]

SUGGESTIONS = [
    ("0.5*x", "straight line"),
    ("-0.3*x", "downhill line"),
    ("0.05*x^2", "parabola"),
    ("-0.05*x^2 + 1.2*x", "arc (hill)"),
    ("3*sin(x)", "sine wave"),
    ("2*cos(x)", "cosine, shifted to start at you"),
    ("abs(x - 4)", "V shape"),
    ("sqrt(x)", "square root"),
    ("log(x + 1)", "logarithm"),
    ("exp(x/3)", "exponential"),
    ("x^3/10", "cubic"),
    ("tan(x/4)", "tangent - asymptote!"),
    ("5*exp(-((x-8)/3)^2)", "bump over a wall"),
    ("floor(x/3)", "staircase"),
]


class PracticeScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.settings = app.settings
        self.zoom = 2
        self.walls = False
        self.shooter = Player(0, "You", theme.GREEN, x=-14.0, y=-4.0)
        self.target = Player(1, "Target", theme.RED, x=10.0, y=2.0)
        self.effects = EffectsManager(self.settings)
        self.camera = Camera(self.settings)
        self.view = ArenaView(ARENA_AREA, self.bounds)
        self.bar = EquationBar(BAR_RECT, on_fire=self._fire, on_change=lambda _t: self._refresh(),
                               on_direction=lambda _d: self._refresh(), on_help=self._help,
                               recall_source=lambda: list(self.recent))
        self.bar.set_accent(theme.GREEN)
        self.help = HelpOverlay()
        self.recent: list = []
        self.buttons = [
            Button((20, 12, 120, 46), "BACK", self.app.go_to_menu, "ghost", 17),
            Button((560, 12, 46, 46), "-", lambda: self._set_zoom(self.zoom + 1), "primary", 24),
            Button((612, 12, 46, 46), "+", lambda: self._set_zoom(self.zoom - 1), "primary", 24),
            Button((822, 12, 118, 46), "RESET", self._reset, "danger", 17),
        ]
        self.wall_toggle = Toggle((672, 18, 136, 34), "Wall", False, self._toggle_walls, 16)
        self.dragging = None
        self.preview = None
        self.equation = None
        self.projectile = None
        self.trail = None
        self.shots = 0
        self.hits = 0
        self.hit_flash = 0.0
        self.result = "Drag the shooter or the target to move them."
        self.hover_suggestion = -1
        self.t = 0.0
        self._build_world()
        self.bar.set_text("0.5*x")
        self.bar.focus()  # typing works immediately, as in battle mode

    @property
    def bounds(self) -> tuple:
        hx, hy = ZOOMS[self.zoom]
        return (-hx, -hy, hx, hy)

    # ------------------------------------------------------------------ world
    def _build_world(self) -> None:
        b = self.bounds
        for p in (self.shooter, self.target):
            p.x = max(b[0] + 1, min(b[2] - 1, p.x))
            p.y = max(b[1] + 1, min(b[3] - 1, p.y))
        self.terrain = Terrain(b)
        if self.walls:
            wx = (self.shooter.x + self.target.x) / 2
            self.terrain.fill_rect(wx - 0.5, b[1], wx + 0.5, max(self.shooter.y, self.target.y) + 3, DIRT)
        self.terrain_view = TerrainRenderer(self.terrain, THEMES["classic"])
        self.view.configure(ARENA_AREA, b, theme.GREEN)
        self.effects.clear()
        self._refresh()

    def _set_zoom(self, z: int) -> None:
        z = max(0, min(len(ZOOMS) - 1, z))
        if z != self.zoom:
            self.zoom = z
            self._build_world()

    def _toggle_walls(self, value: bool) -> None:
        self.walls = value
        self._build_world()

    def _reset(self) -> None:
        self.shooter.x, self.shooter.y = -14.0, -4.0
        self.target.x, self.target.y = 10.0, 2.0
        self.shots = self.hits = 0
        self.projectile = None
        self.trail = None
        self.result = "Reset. Drag the shooter or the target to move them."
        self._build_world()

    # ----------------------------------------------------------------- aiming
    def _refresh(self) -> None:
        self.preview = None
        self.equation = None
        text = self.bar.text
        if not text.strip():
            self.bar.set_valid(False)
            self.bar.set_message("Type a function of x, or click a suggestion on the right.", INFO)
            return
        eq, err = try_parse(text)
        if eq is None:
            self.bar.set_valid(False)
            self.bar.set_message(err, ERROR)
            return
        try:
            traj = simulate_shot(eq, (self.shooter.x, self.shooter.y), self.bar.direction, 0,
                                 [self.shooter, self.target], self.terrain, self.bounds)
        except DomainError as exc:
            self.bar.set_valid(False)
            self.bar.set_message(str(exc), ERROR)
            return
        self.equation = eq
        self.preview = traj
        self.shooter.facing = self.bar.direction
        self.shooter.aim_angle = initial_angle(traj)
        self.bar.set_valid(self.projectile is None)
        if instant_fizzle(traj):
            self.bar.set_message(STEEP_START_HINT, WARN)
        elif traj.start_t > 0:
            self.bar.set_message(f"f(0) is undefined - the curve starts at x = {traj.start_t:g}", WARN)
        elif traj.end_reason == END_PLAYER:
            self.bar.set_message("On target! Press Enter to fire.", OK)
        else:
            d = traj.closest_distance(self.target.x, self.target.y)
            self.bar.set_message(f"Valid - closest approach to the target: {d:.2f} units", OK)

    def _fire(self) -> None:
        if self.equation is None or self.projectile is not None:
            return
        traj = simulate_shot(self.equation, (self.shooter.x, self.shooter.y), self.bar.direction, 0,
                             [self.shooter, self.target], self.terrain, self.bounds)
        self.projectile = ProjectileAnimation(traj)
        self.shooter.recoil = 1.0
        self.shots += 1
        text = self.bar.text.strip()
        if text in self.recent:
            self.recent.remove(text)
        self.recent.append(text)
        self.bar.set_valid(False)
        self.app.audio.play("fire")

    def _land(self) -> None:
        traj = self.projectile.traj
        self.trail = [self.projectile.trail(), 1.0]
        self.projectile = None
        x, y = traj.end_point
        if traj.end_reason == END_PLAYER:
            self.hits += 1
            self.hit_flash = 1.0
            self.effects.explosion(x, y, theme.YELLOW, big=True)
            self.effects.text(self.target.x, self.target.y + 1.6, "HIT! -25", theme.YELLOW, 24)
            self.camera.shake(8)
            self.app.audio.play("hit")
            self.result = "Direct hit!"
        elif traj.end_reason == END_TERRAIN:
            removed = self.terrain.carve_circle(x, y, config.CRATER_RADIUS)
            th = THEMES["classic"]
            self.effects.explosion(x, y, theme.GREEN)
            self.effects.debris(removed, (th.dirt, th.top))
            self.camera.shake(4)
            self.app.audio.play("explode")
            self.result = f"Hit the wall. Closest approach {traj.closest_distance(self.target.x, self.target.y):.2f} units."
        else:
            if traj.end_reason == END_UNDEFINED:
                self.effects.fizzle(x, y)
            d = traj.closest_distance(self.target.x, self.target.y)
            why = {END_OUT: "left the arena", END_UNDEFINED: "curve became undefined",
                   END_LIMIT: "path too long"}.get(traj.end_reason, "missed")
            self.result = f"Missed ({why}) - closest approach {d:.2f} units."
        self._refresh()

    # ----------------------------------------------------------------- events
    def _help(self) -> None:
        self.help.show()

    def _suggestion_at(self, pos) -> int:
        if not SIDE.collidepoint(pos):
            return -1
        i = (pos[1] - (SIDE.y + 46)) // 34
        return i if 0 <= i < len(SUGGESTIONS) else -1

    def handle_event(self, event) -> None:
        if self.help.visible:
            self.help.handle_event(event)
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.go_to_menu()
            return
        for b in self.buttons:
            if b.handle_event(event):
                return
        if self.wall_toggle.handle_event(event):
            return
        if event.type == pygame.MOUSEMOTION:
            self.hover_suggestion = self._suggestion_at(event.pos)
            if self.dragging is not None:
                wx, wy = self.view.s2w(*event.pos)
                b = self.bounds
                self.dragging.x = max(b[0] + 1, min(b[2] - 1, wx))
                self.dragging.y = max(b[1] + 1, min(b[3] - 1, wy))
                self._refresh()
                return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            i = self._suggestion_at(event.pos)
            if i >= 0:
                self.bar.set_text(SUGGESTIONS[i][0])
                self.bar.focus()
                return
            if self.view.contains(event.pos) and self.projectile is None:
                wx, wy = self.view.s2w(*event.pos)
                grab = max(1.2, 14 / self.view.scale)
                for p in (self.shooter, self.target):
                    if math.hypot(p.x - wx, p.y - wy) <= grab:
                        self.dragging = p
                        return
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.dragging is not None:
            self.dragging = None
            if self.walls:
                self._build_world()
            return
        self.bar.handle_event(event)

    # ----------------------------------------------------------------- update
    def update(self, dt: float) -> None:
        if self.help.visible:
            self.help.update(dt)
            return
        self.t += dt
        self.camera.update(dt)
        self.effects.update(dt)
        self.bar.update(dt)
        for b in self.buttons:
            b.update(dt)
        self.wall_toggle.update(dt)
        self.shooter.update(dt)
        self.hit_flash = max(0.0, self.hit_flash - dt * 2)
        if self.trail:
            self.trail[1] -= dt
            if self.trail[1] <= 0:
                self.trail = None
        if self.projectile is not None:
            self.projectile.update(dt)
            if self.projectile.done:
                self._land()

    # ------------------------------------------------------------------- draw
    def draw(self, surf) -> None:
        surf.fill(theme.BG_TOP)
        off = self.camera.offset
        self.view.draw_grid(surf, off)
        self.terrain_view.draw(surf, self.view, off)
        if self.projectile is None:
            draw_local_axes(surf, self.view, self.shooter.x, self.shooter.y, self.bar.direction, theme.GREEN, off)
            if self.preview is not None:
                pts = draw.thin_points(self.view.to_screen(self.preview.points, off), 3)
                draw.dashed_polyline(surf, pts, theme.GREEN, 2, 10, 7, phase=-self.t * 40)
        if self.trail:
            pts = draw.thin_points(self.view.to_screen(self.trail[0], off), 2)
            if len(pts) >= 2:
                pygame.draw.lines(surf, draw.scale_color(theme.GREEN, 0.6 * self.trail[1]), False, pts, 2)
        draw_dummy(surf, self.view, self.target.x, self.target.y, self.t, self.hit_flash, off)
        draw_player(surf, self.view, self.shooter, self.t, active=self.projectile is None, offset=off)
        if self.projectile is not None:
            pts = draw.thin_points(self.view.to_screen(self.projectile.trail(), off), 2)
            if len(pts) >= 2:
                pygame.draw.lines(surf, draw.scale_color(theme.GREEN, 0.3), False, pts, 7)
                pygame.draw.lines(surf, theme.GREEN, False, pts, 2)
                draw.blit_glow(surf, pts[-1], theme.GREEN, 28)
                pygame.draw.circle(surf, (255, 255, 255), (int(pts[-1][0]), int(pts[-1][1])), 4)
        self.effects.draw(surf, self.view, off)
        self.view.draw_frame(surf, off)
        draw_mouse_readout(surf, self.view, self.shooter, self.bar.direction)

        # Top bar
        draw.draw_text(surf, "PRACTICE MODE", (160, 35), 26, theme.TEXT, "midleft", bold=True)
        draw.draw_text(surf, "ZOOM", (550, 35), 13, theme.TEXT_DIM, "midright", bold=True)
        for b in self.buttons:
            b.draw(surf)
        self.wall_toggle.draw(surf)

        # Stats strip
        strip = pygame.Rect(20, 552, 920, 60)
        draw.panel(surf, strip, theme.PANEL, theme.BORDER, radius=10, alpha=230)
        draw.draw_text(surf, f"Shots {self.shots}   Hits {self.hits}", (strip.x + 16, strip.y + 10), 16, theme.TEXT,
                       bold=True)
        draw.draw_text(surf, self.result, (strip.x + 16, strip.y + 36), 14, theme.TEXT_DIM)
        draw.draw_text(surf, "drag shooter / target to move them", (strip.right - 14, strip.y + 12), 12,
                       theme.TEXT_FAINT, "topright")

        # Suggestions
        draw.panel(surf, SIDE, theme.PANEL, theme.BORDER, radius=14, alpha=235)
        draw.draw_text(surf, "TRY THESE", (SIDE.x + 16, SIDE.y + 14), 16, theme.TEXT, bold=True)
        for i, (eq, desc) in enumerate(SUGGESTIONS):
            r = pygame.Rect(SIDE.x + 8, SIDE.y + 46 + i * 34, SIDE.w - 16, 31)
            if i == self.hover_suggestion:
                draw.panel(surf, r, theme.PANEL_LIGHT, theme.GREEN, radius=7)
            draw.draw_text(surf, draw.fit_text(eq, 14, 170, mono=True), (r.x + 8, r.centery), 14, theme.GREEN,
                           "midleft", mono=True)
            draw.draw_text(surf, draw.fit_text(desc, 11, 110), (r.right - 8, r.centery), 11, theme.TEXT_DIM,
                           "midright")

        self.bar.draw(surf)
        if self.help.visible:
            self.help.draw(surf)
