"""End-of-match results with confetti, stats and rematch options."""

from __future__ import annotations

import math
import random

import pygame

from game import config
from gfx import draw, theme
from gfx.background import AnimatedBackground

from .scene import Scene
from .widgets import Button


class VictoryScene(Scene):
    def __init__(self, app, players, match, match_config):
        super().__init__(app)
        self.players = players
        self.match = match
        self.config = match_config
        champ = match.champion(players)
        self.winner = next((p for p in players if p.id == champ), None)
        self.ranking = match.standings(players)
        self.shows_crown = self.winner is not None  # no crown on a shared victory
        reason = match.decided_by(players)
        if self.winner is None:
            self.summary = f"{match.format.label}  ·  complete tie on wins, damage, KOs and hits"
        elif reason:
            self.summary = f"{match.format.label}  ·  tied on round wins - decided by {reason}"
        else:
            self.summary = f"{match.format.label}  ·  most round wins"
        self.bg = AnimatedBackground(quality=app.settings.graphics_quality)
        self.age = 0.0
        self.rng = random.Random()
        self.confetti = []
        self.buttons = [
            Button((640 - 390, 640, 240, 54), "REMATCH", self._rematch, "success", 20),
            Button((640 - 120, 640, 240, 54), "CHANGE SETUP", self._setup, "primary", 20),
            Button((640 + 150, 640, 240, 54), "MAIN MENU", self.app.go_to_menu, "ghost", 20),
        ]

    def on_enter(self) -> None:
        self.app.audio.play("victory")

    def _rematch(self) -> None:
        from modes.battle import BattleScene
        self.app.change_scene(BattleScene(self.app, self.config))

    def _setup(self) -> None:
        from .player_setup import PlayerSetupScene
        self.app.change_scene(PlayerSetupScene(self.app, self.config))

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._rematch()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.go_to_menu()
            return
        for b in self.buttons:
            if b.handle_event(event):
                break

    def update(self, dt: float) -> None:
        self.age += dt
        self.bg.update(dt)
        for b in self.buttons:
            b.update(dt)
        if self.app.settings.particles and len(self.confetti) < 160:
            colors = [p.color for p in self.players] + [theme.YELLOW, theme.GREEN]
            for _ in range(3):
                self.confetti.append([self.rng.uniform(0, config.SCREEN_W), -10, self.rng.uniform(-40, 40),
                                      self.rng.uniform(80, 200), self.rng.choice(colors), self.rng.uniform(0, math.tau)])
        for c in self.confetti:
            c[0] += c[2] * dt
            c[1] += c[3] * dt
            c[5] += dt * 6
        self.confetti = [c for c in self.confetti if c[1] < config.SCREEN_H + 20]

    def draw(self, surf) -> None:
        self.bg.draw(surf)
        for x, y, _, _, color, rot in self.confetti:
            w = abs(math.cos(rot)) * 6 + 1
            pygame.draw.rect(surf, color, (x, y, w, 9))

        color = self.winner.color if self.winner else theme.TEXT
        k = draw.ease_out_back(self.age / 0.6)
        draw.draw_text(surf, self.summary, (640, 26), 14, theme.TEXT_DIM, "center", bold=True)
        draw.draw_text(surf, "MATCH CHAMPION" if self.winner else "SHARED VICTORY", (640, 60), 20, theme.YELLOW,
                       "center", bold=True)
        name = self.winner.name.upper() if self.winner else "IT'S A TIE"
        title = draw.glow_title(name, 72, (255, 255, 255), color)
        w, h = title.get_size()
        scaled = pygame.transform.smoothscale(title, (max(1, int(w * k)), max(1, int(h * k)))) if k < 0.999 else title
        draw.blit_add(surf, scaled, scaled.get_rect(center=(640, 130)))

        # Champion avatar
        cx, cy = 640, 222 + math.sin(self.age * 3) * 6
        draw.blit_glow(surf, (cx, cy), color, 70)
        pygame.draw.circle(surf, draw.scale_color(color, 0.55), (int(cx), int(cy)), 32)
        pygame.draw.circle(surf, color, (int(cx), int(cy)), 29)
        for ex in (-9, 9):
            pygame.draw.circle(surf, (250, 250, 255), (int(cx + ex), int(cy - 5)), 7)
            pygame.draw.circle(surf, (16, 16, 28), (int(cx + ex), int(cy - 5)), 3)
        pygame.draw.arc(surf, (16, 16, 28), (cx - 12, cy - 2, 24, 16), math.pi + 0.3, math.tau - 0.3, 3)
        if self.shows_crown:
            crown = [(cx - 20, cy - 34), (cx - 20, cy - 50), (cx - 10, cy - 40), (cx, cy - 56), (cx + 10, cy - 40),
                     (cx + 20, cy - 50), (cx + 20, cy - 34)]
            pygame.draw.polygon(surf, theme.YELLOW, crown)

        table = pygame.Rect(170, 284, 940, 60 + 44 * len(self.players))
        draw.panel(surf, table, theme.PANEL, theme.BORDER, radius=14, alpha=235)
        cols = [("PLAYER", 30), ("WINS", 330), ("DAMAGE", 450), ("HITS", 570), ("ACCURACY", 680), ("KOs", 820)]
        for label, x in cols:
            draw.draw_text(surf, label, (table.x + x, table.y + 18), 13, theme.TEXT_FAINT, bold=True)
        for i, p in enumerate(self.ranking):
            y = table.y + 50 + i * 44
            row = pygame.Rect(table.x + 14, y, table.w - 28, 38)
            if p is self.winner:
                draw.panel(surf, row, draw.scale_color(p.color, 0.25), p.color, radius=8)
            pygame.draw.circle(surf, p.color, (row.x + 22, row.centery), 7)
            name = draw.fit_text(p.name + ("  (bot)" if p.is_bot else ""), 16, 260, bold=True)
            draw.draw_text(surf, name, (row.x + 38, row.centery), 16, theme.TEXT, "midleft", bold=True)
            acc = f"{100 * p.hits / p.shots:.0f}%" if p.shots else "-"
            values = [str(self.match.wins.get(p.id, 0)), str(p.damage_dealt), f"{p.hits}/{p.shots}", acc, str(p.kills)]
            for (label, x), v in zip(cols[1:], values):
                draw.draw_text(surf, v, (table.x + x, row.centery), 16, theme.TEXT, "midleft", mono=True)
        for b in self.buttons:
            b.draw(surf)
