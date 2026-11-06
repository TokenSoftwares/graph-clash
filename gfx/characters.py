"""Procedural player characters and the practice target dummy."""

from __future__ import annotations

import math

import pygame

from game import config

from . import draw, theme

DEATH_ANIM = 0.8


def draw_player(surf, view, p, t: float, *, active=False, thinking=False, offset=(0, 0),
                glow=True, show_label=True) -> None:
    sx, sy = view.w2s(p.x, p.y)
    sx += offset[0]
    sy += offset[1]
    r = config.PLAYER_RADIUS * view.scale

    if not p.alive:
        if p.death_timer < DEATH_ANIM:
            k = 1.0 - p.death_timer / DEATH_ANIM
            if glow:
                draw.blit_glow(surf, (sx, sy), p.color, int(r * (2 + 3 * (1 - k))))
            pygame.draw.circle(surf, draw.lerp_color((255, 255, 255), p.color, 1 - k), (sx, sy), max(1, int(r * k)))
        elif not p.fell_out:
            c = draw.scale_color(p.color, 0.35)
            d = r * 0.5
            pygame.draw.line(surf, c, (sx - d, sy - d), (sx + d, sy + d), 3)
            pygame.draw.line(surf, c, (sx - d, sy + d), (sx + d, sy - d), 3)
        return

    bob = 0.0 if p.falling else math.sin(t * 3.0 + p.anim_phase) * r * 0.07
    shake = math.sin(t * 60) * r * 0.15 if p.hurt_timer > 0 else 0.0
    cx = sx - p.facing * p.recoil * r * 0.45 + shake
    cy = sy + bob

    if active:
        pulse = 0.5 + 0.5 * math.sin(t * 5)
        if glow:
            draw.blit_glow(surf, (cx, cy), p.color, int(r * (2.6 + pulse * 0.6)))
        pygame.draw.circle(surf, p.color, (int(cx), int(cy)), int(r * (1.55 + pulse * 0.2)), 1)

    # Barrel follows the launch angle of the current trajectory.
    ang = p.aim_angle
    bx = cx + math.cos(ang) * p.facing * r * 1.45
    by = cy - math.sin(ang) * r * 1.45
    dark = draw.scale_color(p.color, 0.45)
    pygame.draw.line(surf, dark, (cx, cy), (bx, by), max(3, int(r * 0.55)))
    pygame.draw.circle(surf, draw.scale_color(p.color, 0.8), (int(bx), int(by)), max(2, int(r * 0.3)))

    body = p.color
    if p.hurt_timer > 0:
        body = draw.lerp_color(p.color, (255, 255, 255), min(1.0, p.hurt_timer * 3))
    if p.is_bot:
        ax, ay = cx - p.facing * r * 0.2, cy - r * 1.55
        pygame.draw.line(surf, dark, (cx, cy - r * 0.8), (ax, ay), 2)
        pygame.draw.circle(surf, draw.lerp_color(body, (255, 255, 255), 0.5 + 0.5 * math.sin(t * 6)), (int(ax), int(ay)), 3)
    pygame.draw.circle(surf, draw.scale_color(body, 0.55), (int(cx), int(cy)), int(r) + 2)
    pygame.draw.circle(surf, body, (int(cx), int(cy)), int(r))
    pygame.draw.circle(surf, draw.lerp_color(body, (255, 255, 255), 0.45),
                       (int(cx - r * 0.35), int(cy - r * 0.4)), max(1, int(r * 0.22)))

    # Eyes look toward the firing direction.
    blink = ((t + p.anim_phase) % 4.0) < 0.12
    for ex in (0.05, 0.5):
        exx = cx + p.facing * r * ex
        eyy = cy - r * 0.12
        if blink:
            pygame.draw.line(surf, (20, 20, 30), (exx - r * 0.16, eyy), (exx + r * 0.16, eyy), 2)
        else:
            pygame.draw.circle(surf, (250, 250, 255), (int(exx), int(eyy)), max(2, int(r * 0.22)))
            pygame.draw.circle(surf, (16, 16, 28), (int(exx + p.facing * r * 0.08), int(eyy)), max(1, int(r * 0.11)))

    if show_label:
        name = draw.fit_text(p.name, 12, 110, bold=True)
        draw.draw_text(surf, name, (cx, cy - r * 2.3 - 8), 12, draw.lerp_color(p.color, (255, 255, 255), 0.3),
                       "midbottom", bold=True, shadow=True)
        bw, bh = 38, 5
        bar = pygame.Rect(0, 0, bw, bh)
        bar.midbottom = (int(cx), int(cy - r * 2.3 - 2))
        pygame.draw.rect(surf, (20, 22, 40), bar.inflate(2, 2), border_radius=3)
        frac = max(0.0, p.display_hp / config.MAX_HP)
        hp_color = theme.GREEN if frac > 0.5 else theme.YELLOW if frac > 0.25 else theme.RED
        pygame.draw.rect(surf, hp_color, (bar.x, bar.y, int(bw * frac), bh), border_radius=3)

    if thinking:
        bx0, by0 = cx + r * 1.2, cy - r * 3.6
        pygame.draw.circle(surf, theme.PANEL_LIGHT, (int(cx + r * 0.7), int(cy - r * 1.9)), 3)
        bubble = pygame.Rect(0, 0, 56, 26)
        bubble.midbottom = (int(bx0), int(by0))
        draw.panel(surf, bubble, theme.PANEL_LIGHT, p.color, radius=12, alpha=240)
        for i in range(3):
            phase = (t * 3 - i * 0.4) % 1.5
            lift = math.sin(min(1.0, phase) * math.pi) * 4
            pygame.draw.circle(surf, p.color, (bubble.x + 16 + i * 12, int(bubble.centery - lift)), 3)


def draw_dummy(surf, view, x, y, t, hit_flash=0.0, offset=(0, 0)) -> None:
    sx, sy = view.w2s(x, y)
    sx += offset[0]
    sy += offset[1]
    r = config.PLAYER_RADIUS * view.scale
    rings = [(1.0, theme.RED), (0.7, (240, 240, 250)), (0.4, theme.RED)]
    if hit_flash > 0:
        draw.blit_glow(surf, (sx, sy), theme.YELLOW, int(r * 4 * hit_flash + r))
    pygame.draw.circle(surf, (60, 20, 30), (int(sx), int(sy)), int(r) + 2)
    for k, c in rings:
        pygame.draw.circle(surf, draw.lerp_color(c, (255, 255, 255), hit_flash), (int(sx), int(sy)), max(1, int(r * k)))
    draw.draw_text(surf, "TARGET", (sx, sy - r - 6), 11, theme.TEXT_DIM, "midbottom", bold=True)
