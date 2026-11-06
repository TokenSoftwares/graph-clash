"""Tutorial screen with tabbed pages and live animated equation demos."""

from __future__ import annotations

import pygame

from game import web
from game.math_engine import trace
from game.math_parser import parse_equation
from gfx import draw, theme
from gfx.background import AnimatedBackground

from .scene import Scene
from .widgets import Button

PAGES = [
    ("Basics", [
        "Graph Clash is a turn-based artillery game where your weapon is a mathematical function.",
        "2 to 6 people share one computer. When it's your turn, type an equation y = f(x) and fire.",
        "Your projectile flies along the graph of your function, starting at your character.",
        "A direct hit deals 25 damage. Explosions also deal 10 splash damage and blow holes in soft terrain.",
        "Bright-topped blocks are destructible. Steel (grey) blocks are not.",
        "If the ground under someone is destroyed, they fall. Falling off the map eliminates them.",
        "Last player standing wins the round. Win the most rounds to become match champion (see Matches).",
    ]),
    ("Equations", [
        "The curve is anchored at you: the game draws  y = f(x) - f(0),  so every shot starts at your feet.",
        "x is the distance travelled in your firing direction. Press Tab to fire left instead of right.",
        "1 unit = 1 grid square. Positive y is up. Hover over the arena to read coordinates relative to you.",
        "Functions undefined at 0 (like log(x)) start at a tiny x > 0. Ones that blow up there, like 1/x, fizzle -"
        " shift them instead: 1/(x + 1).",
        "The shot stops when it hits a player, terrain, leaves the arena, or becomes undefined.",
    ]),
    ("Controls", [
        "Type  -  enter your equation (cursor keys, shift-select, Cmd/Ctrl + A / C / V all work)",
        "Enter  -  fire (only when the equation is valid)",
        "Tab  -  flip firing direction",
        "Up / Down  -  recall earlier equations from this match",
        "Esc  -  pause menu (resume, restart round, settings, quit)",
        "HISTORY button  -  see every shot this match; click one to reuse it",
        "?  -  quick reference of functions" + ("" if web.IS_WEB else ";  F11  -  fullscreen"),
    ]),
    ("Matches", [
        "Last player standing wins the round. If the turn limit runs out (15 turns each), most HP wins it.",
        "A round where nobody survives, or the leaders have equal HP at the limit, is a draw - no win for anyone.",
        "3 Rounds / 5 Rounds: most round wins is champion. The match ends early once nobody can catch up.",
        "First to 2 wins: the first player to win two rounds is champion. It stops after 5 rounds at most.",
        "Single round: one round decides it.",
        "Tied on round wins? Most damage dealt wins, then most KOs, then most direct hits.",
    ]),
    ("Tips", [
        "Start with lines: target 10 units away and 2 units up?  y = 0.2*x.",
        "Arc over walls with a negative x^2 term:  y = -0.05*x^2 + 1*x",
        "Gaussian bumps hop a single obstacle:  y = 5*exp(-((x-8)/3)^2)",
        "Sine waves can sneak through gaps:  y = 2*sin(x/2)",
        "Dig out an enemy's floor - they'll fall, and might fall off the map!",
        "Use Practice Mode to experiment with no pressure.",
    ]),
]

DEMOS = ["0.3*x", "-0.06*x^2 + 1.2*x", "3*sin(x/2)", "x^3/300 - 0.5*x", "abs(x - 8) - 8", "log(x + 1)*2"]


BODY_TEXT_SIZE = 17
BODY_TEXT_WIDTH = 760 - 70


def warmup_jobs() -> list:
    """Pre-render every tutorial line (queued while the main menu is idle) so opening it doesn't stall."""
    jobs = []
    for _, lines in PAGES:
        for line in lines:
            jobs.append(lambda line=line: [draw.render_text(part, BODY_TEXT_SIZE, theme.TEXT)
                                           for part in draw.wrap_text(line, BODY_TEXT_SIZE, BODY_TEXT_WIDTH)])
    return jobs


class HowToPlayScene(Scene):
    def __init__(self, app, background=None):
        super().__init__(app)
        self.bg = background or AnimatedBackground(quality=app.settings.graphics_quality)
        self.page = 0
        self.tabs = [Button((40 + i * 176, 110, 164, 44), name, lambda i=i: self._set_page(i), "primary", 17)
                     for i, (name, _) in enumerate(PAGES)]
        self.back = Button((40, 640, 180, 54), "BACK", self.app.go_to_menu, "ghost")
        self.demo_index = 0
        self.demo_t = 0.0
        self.demo_rect = pygame.Rect(820, 180, 380, 260)
        self._build_demo()

    def _set_page(self, i: int) -> None:
        self.page = i

    def _build_demo(self) -> None:
        eq = parse_equation(DEMOS[self.demo_index])
        self.demo_traj = trace(eq, (-8.0, 0.0), 1, (-10.0, -7.0, 10.0, 7.0))

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.app.go_to_menu()
            elif event.key == pygame.K_RIGHT:
                self.page = (self.page + 1) % len(PAGES)
            elif event.key == pygame.K_LEFT:
                self.page = (self.page - 1) % len(PAGES)
            return
        for b in self.tabs + [self.back]:
            if b.handle_event(event):
                break

    def update(self, dt: float) -> None:
        self.bg.update(dt)
        for i, b in enumerate(self.tabs):
            b.focused = i == self.page
            b.update(dt)
        self.back.update(dt)
        self.demo_t += dt
        if self.demo_t > 3.2:
            self.demo_t = 0.0
            self.demo_index = (self.demo_index + 1) % len(DEMOS)
            self._build_demo()

    def _w2s(self, x, y):
        r = self.demo_rect
        return (r.x + (x + 10) / 20 * r.w, r.y + (7 - y) / 14 * r.h)

    def draw(self, surf) -> None:
        self.bg.draw(surf)
        draw.draw_text(surf, "HOW TO PLAY", (40, 30), 34, theme.TEXT, bold=True)
        for b in self.tabs:
            b.draw(surf)
        body = pygame.Rect(40, 170, 760, 450)
        draw.panel(surf, body, theme.PANEL, theme.BORDER, radius=16, alpha=235)
        y = body.y + 26
        for line in PAGES[self.page][1]:
            for k, part in enumerate(draw.wrap_text(line, BODY_TEXT_SIZE, BODY_TEXT_WIDTH)):
                if k == 0:
                    pygame.draw.circle(surf, theme.GREEN, (body.x + 26, y + 11), 3)
                draw.draw_text(surf, part, (body.x + 40, y), BODY_TEXT_SIZE, theme.TEXT)
                y += 26
            y += 12

        # Live demo
        r = self.demo_rect
        draw.panel(surf, r.inflate(30, 90).move(0, 20), theme.PANEL, theme.BORDER, radius=16, alpha=235)
        pygame.draw.rect(surf, theme.ARENA_BG_TOP, r)
        for gx in range(-10, 11, 2):
            pygame.draw.line(surf, theme.GRID_MINOR, self._w2s(gx, -7), self._w2s(gx, 7))
        for gy in range(-6, 7, 2):
            pygame.draw.line(surf, theme.GRID_MINOR, self._w2s(-10, gy), self._w2s(10, gy))
        pygame.draw.line(surf, theme.AXIS, self._w2s(-10, 0), self._w2s(10, 0))
        traj = self.demo_traj
        dist = min(traj.length, self.demo_t * 12)
        pts = [self._w2s(x, y) for x, y in traj.points[: traj.index_at(dist) + 1]]
        if len(pts) >= 2:
            pygame.draw.lines(surf, draw.scale_color(theme.GREEN, 0.35), False, pts, 6)
            pygame.draw.lines(surf, theme.GREEN, False, pts, 2)
            draw.blit_glow(surf, pts[-1], theme.GREEN, 18)
        sx, sy = self._w2s(-8, 0)
        pygame.draw.circle(surf, theme.BLUE, (int(sx), int(sy)), 8)
        draw.draw_text(surf, f"y = {DEMOS[self.demo_index]}", (r.centerx, r.bottom + 26), 18, theme.GREEN, "center",
                       mono=True, bold=True)
        draw.draw_text(surf, "LIVE EXAMPLE", (r.centerx, r.y - 22), 13, theme.TEXT_DIM, "center", bold=True)
        draw.draw_text(surf, "Left / Right arrows switch pages", (1240, 680), 13, theme.TEXT_FAINT, "midright")
        self.back.draw(surf)
