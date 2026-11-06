"""Top bar: round/turn info, player cards, turn timer; plus turn banners."""

from __future__ import annotations

import math

import pygame

from game import config
from gfx import draw, theme

CARD_W, CARD_H, CARD_GAP = 148, 50, 8
CARDS_X = 188


class HUD:
    def draw_top(self, surf, *, players, current, match, turn_no, timer_left, timer_total, t) -> None:
        bar = pygame.Rect(0, 0, config.SCREEN_W, 66)
        draw.panel(surf, bar.inflate(0, 0), (10, 12, 28), None, radius=0, alpha=230)
        pygame.draw.line(surf, theme.BORDER, (0, bar.bottom), (bar.right, bar.bottom))

        fmt = match.format
        final = match.is_final_round and fmt.max_rounds > 1
        title = f"ROUND {match.round_number} / {fmt.max_rounds}"
        draw.draw_text(surf, title, (18, 14), 17, theme.PINK if final else theme.TEXT, bold=True)
        draw.draw_text(surf, f"TURN {turn_no}", (18, 38), 13, theme.TEXT_DIM, bold=True)
        note = f"first to {fmt.target_wins}" if fmt.target_wins else ("final round" if final else "most wins")
        draw.draw_text(surf, note, (90, 38), 12, theme.TEXT_FAINT)
        wins = match.wins
        pips = fmt.target_wins or fmt.max_rounds

        for i, p in enumerate(players):
            self._card(surf, pygame.Rect(CARDS_X + i * (CARD_W + CARD_GAP), 8, CARD_W, CARD_H), p,
                       p is current, wins.get(p.id, 0), pips, t)

        if timer_total:
            self._timer(surf, (1166, 33), timer_left, timer_total, t)

    def _card(self, surf, rect, p, active, wins, target, t) -> None:
        alive = p.alive
        if active and alive:
            pulse = 0.5 + 0.5 * math.sin(t * 4)
            draw.panel(surf, rect.inflate(8, 8), draw.scale_color(p.color, 0.5), None, radius=12,
                       alpha=int(60 + 50 * pulse))
            rect = rect.move(0, 1)
        border = p.color if active else (draw.scale_color(p.color, 0.5) if alive else theme.BORDER)
        draw.panel(surf, rect, theme.PANEL_LIGHT if active else theme.PANEL, border, radius=9,
                   width=2 if active else 1)
        stripe = pygame.Rect(rect.x + 4, rect.y + 6, 4, rect.h - 12)
        pygame.draw.rect(surf, p.color if alive else theme.TEXT_FAINT, stripe, border_radius=2)
        name_color = theme.TEXT if alive else theme.TEXT_FAINT
        label = draw.fit_text(p.name, 13, rect.w - 62, bold=True)
        draw.draw_text(surf, label, (rect.x + 14, rect.y + 7), 13, name_color, bold=True)
        if p.is_bot:
            draw.draw_text(surf, "BOT", (rect.x + 14, rect.y + 25), 9, theme.TEXT_FAINT, bold=True)
        # Round-win pips
        for k in range(min(target, 5)):
            c = (rect.right - 10 - k * 10, rect.y + 13)
            if k < wins:
                pygame.draw.circle(surf, theme.YELLOW, c, 4)
            else:
                pygame.draw.circle(surf, theme.TEXT_FAINT, c, 4, 1)
        if alive:
            hb = pygame.Rect(rect.x + 14 + (24 if p.is_bot else 0), rect.bottom - 15, rect.w - 58 - (24 if p.is_bot else 0), 7)
            pygame.draw.rect(surf, (8, 10, 22), hb, border_radius=4)
            frac = max(0.0, p.display_hp / config.MAX_HP)
            col = theme.GREEN if frac > 0.5 else theme.YELLOW if frac > 0.25 else theme.RED
            pygame.draw.rect(surf, col, (hb.x, hb.y, int(hb.w * frac), hb.h), border_radius=4)
            draw.draw_text(surf, str(p.hp), (rect.right - 10, hb.centery), 13, theme.TEXT, "midright", bold=True, mono=True)
        else:
            draw.draw_text(surf, "ELIMINATED", (rect.x + 14, rect.bottom - 11), 11, theme.RED, "midleft", bold=True)

    def _timer(self, surf, center, left, total, t) -> None:
        frac = max(0.0, min(1.0, left / total))
        urgent = left <= 5
        color = theme.RED if urgent else theme.BLUE
        r = 20
        pygame.draw.circle(surf, theme.PANEL_LIGHT, center, r)
        if frac > 0:
            rect = pygame.Rect(0, 0, r * 2, r * 2)
            rect.center = center
            pygame.draw.arc(surf, color, rect, math.pi / 2, math.pi / 2 + math.tau * frac, 4)
        size = 16 if not urgent else int(16 + 3 * (0.5 + 0.5 * math.sin(t * 12)))
        draw.draw_text(surf, str(max(0, math.ceil(left))), center, size, color, "center", bold=True, mono=True)


def draw_banner(surf, text, color, age, duration, sub=None, center=(640, 300)) -> None:
    """Big centered banner that slides in, holds and fades out."""
    if age >= duration:
        return
    k_in = draw.ease_out_back(min(1.0, age / 0.35))
    k_out = max(0.0, (age - (duration - 0.35)) / 0.35)
    alpha = 255 * (1.0 - k_out)
    cx = center[0] + (1 - k_in) * -220 + k_out * 220
    band = pygame.Rect(0, 0, config.SCREEN_W, 96 if sub else 80)
    band.center = (center[0], center[1])
    draw.panel(surf, band, (8, 10, 24), None, radius=0, alpha=int(170 * (1 - k_out)))
    pygame.draw.line(surf, draw.scale_color(color, 1 - k_out), band.topleft, band.topright, 2)
    pygame.draw.line(surf, draw.scale_color(color, 1 - k_out), band.bottomleft, band.bottomright, 2)
    title = draw.glow_title(text, 44, (255, 255, 255), color)
    draw.blit_add(surf, title, title.get_rect(center=(cx, center[1] - (10 if sub else 0))), alpha / 255)
    if sub:
        draw.draw_text(surf, sub, (cx, center[1] + 30), 16, theme.TEXT_DIM, "center", bold=True, alpha=alpha)
