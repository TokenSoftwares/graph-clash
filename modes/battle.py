"""Hot-seat battle mode: 2-6 humans and/or bots sharing one computer."""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass

import pygame

from game import config, web
from game.arena import FIXED_SEEDS, MAP_KEYS, build_arena, choose_spawns
from game.bot import BotPlanner
from game.camera import Camera
from game.collision import compute_impact, simulate_shot
from game.effects import EffectsManager
from game.math_engine import (END_LIMIT, END_OUT, END_PLAYER, END_TERRAIN, END_UNDEFINED, STEEP_START_HINT,
                              DomainError, initial_angle, instant_fizzle)
from game.math_parser import try_parse
from game.player import Player
from game.projectile import ProjectileAnimation
from game.turn_manager import MatchState, TurnManager
from gfx import draw, theme
from gfx.arena_view import ArenaView, draw_local_axes, draw_mouse_readout
from gfx.characters import DEATH_ANIM, draw_player
from gfx.terrain_view import TerrainRenderer
from ui.equation_input import ERROR, INFO, OK, WARN, EquationBar
from ui.hud import HUD, draw_banner
from ui.overlays import HelpOverlay, HistoryPanel, PauseMenu, RoundOverlay
from ui.scene import Scene
from ui.settings_menu import SettingsPanel
from ui.widgets import Button

ARENA_AREA = pygame.Rect(40, 74, 1200, 538)
BAR_RECT = pygame.Rect(40, 628, 1200, 78)
PAUSE_RECT = pygame.Rect(1208, 10, 56, 46)
HISTORY_RECT = pygame.Rect(870, 84, 360, 520)

AIMING, BOT_THINKING, BOT_TYPING, BOT_AIM, FIRING, RESOLVING, ROUND_OVER = (
    "aiming", "bot_thinking", "bot_typing", "bot_aim", "firing", "resolving", "round_over")

_PREFIX = re.compile(r"^\s*(?:y|f\s*\(\s*x\s*\))\s*=\s*", re.IGNORECASE)


@dataclass
class ShotRecord:
    round: int
    turn: int
    player_id: int
    name: str
    color: tuple
    equation: str
    direction: int
    result: str = "..."


def pause_icon(surf, rect, color) -> None:
    for dx in (-6, 6):
        pygame.draw.rect(surf, color, (rect.centerx + dx - 3, rect.centery - 10, 6, 20), border_radius=2)


def clean_equation(text: str) -> str:
    return _PREFIX.sub("", text.strip())


class BattleScene(Scene):
    def __init__(self, app, match_config):
        super().__init__(app)
        self.config = match_config
        self.settings = app.settings
        self.config.preview = self.settings.preview_mode  # the setting is the single source of truth
        self.rng = random.Random(match_config.seed)
        self.players = [Player(i, pc.name, pc.color, is_bot=pc.is_bot)
                        for i, pc in enumerate(match_config.participants)]
        self.by_id = {p.id: p for p in self.players}
        self.match = MatchState(match_config.format, [p.id for p in self.players])
        self.view = ArenaView(ARENA_AREA, config.WORLD_BOUNDS)
        self.effects = EffectsManager(self.settings)
        self.camera = Camera(self.settings)
        self.hud = HUD()
        self.bar = EquationBar(BAR_RECT, on_fire=self._fire, on_change=self._on_text, on_direction=self._on_direction,
                               on_help=self._show_help, on_history=self._toggle_history,
                               recall_source=self._recall_list)
        self.pause_btn = Button(PAUSE_RECT, "", self._pause, "ghost", icon=pause_icon)
        self.pause_menu = PauseMenu(self._resume, self._restart_round, self._open_settings, self._quit_to_menu)
        self.settings_panel = None
        self.help = HelpOverlay()
        self.history = HistoryPanel(HISTORY_RECT, self._pick_history)
        self.round_overlay = None
        self.records: list = []
        self.history.records = self.records
        self.last_equation: dict = {}
        self.t = 0.0
        self.state = None
        self.trail_fade = None
        self.current = None
        self._start_round()

    # ------------------------------------------------------------------ rounds
    STAT_FIELDS = ("shots", "hits", "damage_dealt", "kills")

    def _start_round(self) -> None:
        self.match.start_round()
        # Snapshot so "Restart round" can undo the aborted round's statistics.
        self._round_start_stats = {p.id: tuple(getattr(p, f) for f in self.STAT_FIELDS) for p in self.players}
        self._round_start_records = len(self.records)
        key = self.config.map_key if self.config.map_key in MAP_KEYS else self.rng.choice(MAP_KEYS)
        seed = self.rng.randrange(1 << 30) if self.config.randomize else FIXED_SEEDS[key]
        self.arena = build_arena(key, seed)
        self.terrain = self.arena.terrain
        self.terrain_view = TerrainRenderer(self.terrain, self.arena.theme)
        self.view.configure(ARENA_AREA, config.WORLD_BOUNDS, self.arena.theme.accent)
        self.bg = draw.vertical_gradient((config.SCREEN_W, config.SCREEN_H), self.arena.theme.bg, theme.BG_BOTTOM)
        for p, (x, y) in zip(self.players, choose_spawns(self.terrain, len(self.players), self.rng)):
            p.reset_for_round(x, y)
            p.facing = 1 if x < 0 else -1
        self.turns = TurnManager(self.players, self.rng)
        self.bot_memory = {}  # per-bot aiming memory; positions change every round
        self.effects.clear()
        self.projectile = None
        self.preview = None
        self.equation = None
        self.planner = None
        self.trail_fade = None
        self.round_overlay = None
        self.round_banner_age = 0.0
        self.turn_limit = config.TURNS_PER_PLAYER_LIMIT * len(self.players)
        self._queue_title_warmup()
        self._begin_turn(self.turns.start(), delay=1.3)

    def _queue_title_warmup(self) -> None:
        """Pre-render this round's banner/result titles during idle frames (avoids first-use hitches)."""
        white = (255, 255, 255)
        for p in self.players:
            draw.queue_warmup(lambda p=p: draw.glow_title(f"{p.name.upper()}'S TURN", 44, white, p.color))
            for suffix in ("WINS THE ROUND", "WINS ON HEALTH"):
                draw.queue_warmup(lambda p=p, suffix=suffix: draw.glow_title(
                    draw.fit_text(f"{p.name.upper()} {suffix}", 34, 560, bold=True), 34, white, p.color))
            draw.queue_warmup(lambda p=p: draw.glow_title(p.name.upper(), 72, white, p.color))

    def _end_round(self, by_limit: bool = False) -> None:
        winner = self.turns.hp_leader() if by_limit else self.turns.round_winner()
        self.match.record_round(winner.id if winner else None)
        self.state = ROUND_OVER
        self.bar.set_enabled(False)
        self.bar.set_message("Round over", INFO)
        self.history.visible = False
        self.round_overlay = RoundOverlay(self.match.standings(self.players), self.match.wins, winner,
                                          self.match.round_number, self.match.is_over(), self._continue, by_limit,
                                          max_rounds=self.match.max_rounds)
        self.app.audio.play("victory")

    def _continue(self) -> None:
        if self.match.is_over():
            from ui.victory_screen import VictoryScene
            self.app.change_scene(VictoryScene(self.app, self.players, self.match, self.config))
        else:
            self._start_round()

    def _restart_round(self) -> None:
        self.pause_menu.visible = False
        for p in self.players:
            for f, v in zip(self.STAT_FIELDS, self._round_start_stats[p.id]):
                setattr(p, f, v)
        del self.records[self._round_start_records:]  # in place: the history panel shares this list
        self.match.round_number -= 1
        self._start_round()

    # ------------------------------------------------------------------- turns
    def _begin_turn(self, p, delay: float = 0.0) -> None:
        self.current = p
        self.turn_banner_age = -delay
        self.timer_left = float(self.config.turn_timer)
        self.preview = None
        self.equation = None
        self.bar.set_accent(p.color)
        self.bar.set_direction(p.facing)
        self.history.can_pick = not p.is_bot
        self.app.audio.play("turn")
        web.log(f"[turn] {p.name} {'bot' if p.is_bot else 'human'} round={self.match.round_number}")
        if p.is_bot:
            self.state = BOT_THINKING
            self.bar.set_enabled(False)
            self.bar.set_text("", notify=False)
            self.bar.set_valid(False)
            self.bar.set_message(f"{p.name} is thinking...", INFO)
            self.planner = BotPlanner(p, self.players, self.terrain, config.WORLD_BOUNDS,
                                      self.config.ai_difficulty, self.rng, memory=self.bot_memory.setdefault(p.id, {}))
            self.bot_wait = self.rng.uniform(0.9, 1.6) + delay
        else:
            self.state = AIMING
            self.bar.set_enabled(True)
            self.bar.set_text(self.last_equation.get(p.id, ""), notify=True)

    def _end_turn(self) -> None:
        if self.turns.round_over():
            self._end_round()
            return
        if self.turns.turn_number >= self.turn_limit:
            self._end_round(by_limit=True)
            return
        nxt = self.turns.advance()
        if nxt is None:
            self._end_round()
        else:
            self._begin_turn(nxt)

    def _timeout(self) -> None:
        p = self.current
        self.records.append(ShotRecord(self.match.round_number, self.turns.turn_number, p.id, p.name, p.color,
                                       "-", p.facing, "timed out"))
        self.effects.text(p.x, p.y + 2.4, "TIME'S UP", theme.YELLOW, 20, 1.4)
        self.app.audio.play("error")
        self.bar.set_enabled(False)
        self.bar.set_message(f"{p.name} ran out of time", WARN)
        self.state = RESOLVING
        self.resolve_t = 0.2

    # ------------------------------------------------------------- aiming/firing
    def _on_text(self, _text) -> None:
        if self.state == AIMING:
            self._refresh_preview()

    def _on_direction(self, d: int) -> None:
        if self.current is not None:
            self.current.facing = d
        if self.state == AIMING:
            self._refresh_preview()

    def _refresh_preview(self) -> None:
        p = self.current
        text = self.bar.text
        self.equation = None
        self.preview = None
        if not text.strip():
            self.bar.set_valid(False)
            self.bar.set_message("Type a function of x - e.g. 0.5*x or 3*sin(x/2).  Press ? for help.", INFO)
            return
        eq, err = try_parse(text)
        if eq is None:
            self.bar.set_valid(False)
            self.bar.set_message(err, ERROR)
            return
        try:
            traj = simulate_shot(eq, (p.x, p.y), self.bar.direction, p.id, self.players, self.terrain,
                                 config.WORLD_BOUNDS)
        except DomainError as exc:
            self.bar.set_valid(False)
            self.bar.set_message(str(exc), ERROR)
            return
        self.equation = eq
        self.preview = traj
        p.facing = self.bar.direction
        p.aim_angle = initial_angle(traj)
        self.bar.set_valid(True)
        if instant_fizzle(traj):
            self.bar.set_message(STEEP_START_HINT, WARN)
        elif traj.start_t > 0:
            self.bar.set_message(f"f(0) is undefined - the curve starts at x = {traj.start_t:g}", WARN)
        elif traj.end_reason == END_UNDEFINED:
            self.bar.set_message("Valid - but the curve becomes undefined mid-flight", WARN)
        else:
            self.bar.set_message("Ready - press Enter or FIRE", OK)

    def _fire(self) -> None:
        if self.state != AIMING or self.equation is None:
            return
        p = self.current
        traj = simulate_shot(self.equation, (p.x, p.y), self.bar.direction, p.id, self.players, self.terrain,
                             config.WORLD_BOUNDS)
        self._launch(p, clean_equation(self.bar.text), traj, self.bar.direction)

    def _launch(self, p, text, traj, direction) -> None:
        p.facing = direction
        p.aim_angle = initial_angle(traj)
        p.recoil = 1.0
        p.shots += 1
        self.last_equation[p.id] = text
        self.current_record = ShotRecord(self.match.round_number, self.turns.turn_number, p.id, p.name, p.color,
                                         text, direction)
        self.records.append(self.current_record)
        self.projectile = ProjectileAnimation(traj)
        self.state = FIRING
        self.bar.set_enabled(False)
        self.bar.set_message(f"{p.name} fired  y = {text}", INFO)
        self.app.audio.play("fire")
        self.effects.burst(p.x + direction * 0.7, p.y, p.color, 16, speed=7, life=0.35, size=2.5, gravity=0)

    def _resolve(self) -> None:
        traj = self.projectile.traj
        shooter = self.current
        self.trail_fade = [self.projectile.trail(), shooter.color, 0.9]
        self.projectile = None
        impact = compute_impact(traj, self.players, shooter.id)
        x, y = traj.end_point
        rec = self.current_record
        if impact.explodes:
            removed = self.terrain.carve_circle(x, y, config.CRATER_RADIUS)
            direct = impact.direct_hit is not None
            self.effects.explosion(x, y, shooter.color, big=direct)
            th = self.arena.theme
            self.effects.debris(removed, (th.dirt, th.top, th.dirt_dark))
            self.camera.shake(10 if direct else 5)
            self.app.audio.play("hit" if direct else "explode")
        elif traj.end_reason == END_UNDEFINED:
            self.effects.fizzle(x, y)
            self.effects.text(x, y + 1.0, "undefined!", theme.YELLOW, 16)
        for pid, dmg in impact.damage.items():
            victim = self.by_id[pid]
            direct = pid == impact.direct_hit
            dealt = min(dmg, victim.hp)  # count real damage only (no overkill): it breaks match ties
            killed = victim.take_damage(dmg)
            shooter.damage_dealt += dealt
            self.effects.text(victim.x, victim.y + 1.8, f"-{dmg}", theme.RED if direct else theme.ORANGE,
                              28 if direct else 20)
            if killed:
                shooter.kills += 1
                self._on_eliminated(victim)
        if impact.direct_hit is not None:
            shooter.hits += 1
            rec.result = f"HIT {self.by_id[impact.direct_hit].name}"
        elif impact.damage:
            rec.result = f"splash x{len(impact.damage)}"
        else:
            rec.result = {END_OUT: "miss", END_UNDEFINED: "undefined", END_TERRAIN: "terrain",
                          END_LIMIT: "fizzled"}.get(traj.end_reason, "miss")
        self.state = RESOLVING
        self.resolve_t = 0.0
        web.log(f"[shot] {shooter.name} y={rec.equation} -> {rec.result}")

    def _on_eliminated(self, p, fell: bool = False) -> None:
        y = max(p.y, config.WORLD_BOUNDS[1] + 1.0)
        self.effects.explosion(p.x, y, p.color, big=True)
        self.effects.burst(p.x, y, (255, 255, 255), 30, speed=12, life=0.6)
        self.effects.text(p.x, y + 2.4, "FELL OUT" if fell else "ELIMINATED", p.color, 18, 1.8)
        self.camera.shake(12)
        self.app.audio.play("eliminate")

    # ---------------------------------------------------------------- overlays
    def _pause(self) -> None:
        if self.state != ROUND_OVER:
            self.pause_menu.open()

    def _resume(self) -> None:
        self.pause_menu.visible = False
        if self.state == AIMING:
            self.bar.focus()

    def _open_settings(self) -> None:
        self.settings_panel = SettingsPanel(self.app, self._close_settings)

    def _close_settings(self) -> None:
        self.settings_panel = None
        self.config.preview = self.settings.preview_mode  # applies immediately to this match

    def _quit_to_menu(self) -> None:
        self.app.go_to_menu()

    def _show_help(self) -> None:
        self.help.show()

    def _toggle_history(self) -> None:
        self.history.toggle()

    def _pick_history(self, rec) -> None:
        if self.state == AIMING and rec.equation != "-":
            self.bar.set_text(rec.equation, notify=True)
            self.bar.focus()

    def _recall_list(self) -> list:
        seen, out = set(), []
        for rec in reversed(self.records):
            if rec.equation != "-" and rec.equation not in seen:
                seen.add(rec.equation)
                out.append(rec.equation)
        return list(reversed(out))

    # ------------------------------------------------------------------ events
    def handle_event(self, event) -> None:
        if self.settings_panel:
            self.settings_panel.handle_event(event)
            return
        if self.pause_menu.visible:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self._resume()
                return
            self.pause_menu.handle_event(event)
            return
        if self.round_overlay is not None:
            self.round_overlay.handle_event(event)
            return
        if self.help.visible:
            self.help.handle_event(event)
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.history.visible:
                self.history.toggle()
            else:
                self._pause()
            return
        if self.pause_btn.handle_event(event):
            return
        if self.history.handle_event(event):
            return
        self.bar.handle_event(event)

    # ------------------------------------------------------------------ update
    def update(self, dt: float) -> None:
        if self.settings_panel:
            self.settings_panel.update(dt)
            return
        if self.pause_menu.visible:
            self.pause_menu.update(dt)
            return
        if self.help.visible:
            # Help is a reference card, not a pause: the match (and turn clock) keeps running.
            self.help.update(dt)
        self.t += dt
        self.round_banner_age += dt
        self.turn_banner_age += dt
        self.camera.update(dt)
        self.effects.update(dt)
        self.bar.update(dt)
        self.pause_btn.update(dt)
        self.history.update(dt)
        for p in self.players:
            if p.update(dt, self.terrain) == "fell_out":
                self._on_eliminated(p, fell=True)
        if self.trail_fade:
            self.trail_fade[2] -= dt
            if self.trail_fade[2] <= 0:
                self.trail_fade = None

        state = self.state
        if state == AIMING:
            if self.clock_running:
                before = math.ceil(self.timer_left)
                self.timer_left -= dt
                if math.ceil(self.timer_left) != before and 0 < self.timer_left <= 5:
                    self.app.audio.play("tick")
                if self.timer_left <= 0:
                    self._timeout()
        elif state == BOT_THINKING:
            self.planner.step(0.005)
            self.bot_wait -= dt
            if self.planner.done and self.bot_wait <= 0:
                self.bot_text = self.planner.equation
                self.bar.set_direction(self.planner.direction)
                self.current.facing = self.planner.direction
                self.bot_typed = 0.0
                self.bar.input.valid = True
                self.bar.set_message(f"{self.current.name} is aiming...", INFO)
                self.state = BOT_TYPING
        elif state == BOT_TYPING:
            before = int(self.bot_typed)
            self.bot_typed += dt * 26
            n = int(self.bot_typed)
            if n != before:
                self.app.audio.play("type")
            self.bar.set_text(self.bot_text[:n], notify=False)
            if n >= len(self.bot_text):
                self._refresh_preview()
                self.bot_hold = 0.7
                self.state = BOT_AIM
        elif state == BOT_AIM:
            self.bot_hold -= dt
            if self.bot_hold <= 0:
                p = self.current
                if self.equation is not None:
                    traj = simulate_shot(self.equation, (p.x, p.y), self.bar.direction, p.id, self.players,
                                         self.terrain, config.WORLD_BOUNDS)
                    self._launch(p, self.bot_text, traj, self.bar.direction)
                else:
                    self._timeout()
        elif state == FIRING:
            self.projectile.update(dt)
            if self.effects.enabled and self.rng.random() < 0.7:
                x, y = self.projectile.position
                self.effects.sparks(x, y, self.current.color, 1)
            if self.projectile.done:
                self._resolve()
        elif state == RESOLVING:
            self.resolve_t += dt
            settling = any(p.falling for p in self.players)
            dying = any(not p.alive and p.death_timer < DEATH_ANIM for p in self.players)
            if self.resolve_t > 0.85 and not settling and not dying:
                self._end_turn()
        elif state == ROUND_OVER and self.round_overlay is not None:
            self.round_overlay.update(dt)

    # -------------------------------------------------------------------- draw
    def draw(self, surf) -> None:
        surf.blit(self.bg, (0, 0))
        off = self.camera.offset
        glow = self.settings.graphics_quality != "Low"
        self.view.draw_grid(surf, off)
        self.terrain_view.draw(surf, self.view, off)
        if self.state == AIMING:
            self._draw_local_axes(surf, off)
        self._draw_preview(surf, off)
        self._draw_trails(surf, off, glow)
        thinking = self.state == BOT_THINKING and self.turn_banner_age > 0
        for p in self.players:
            draw_player(surf, self.view, p, self.t, active=p is self.current and self.state != ROUND_OVER,
                        thinking=thinking and p is self.current, offset=off, glow=glow)
        self._draw_projectile(surf, off, glow)
        self.effects.draw(surf, self.view, off)
        self.view.draw_frame(surf, off)
        self._draw_readout(surf)

        self.hud.draw_top(surf, players=self.players, current=self.current, match=self.match,
                          turn_no=self.turns.turn_number,
                          timer_left=self.timer_left, timer_total=self.config.turn_timer if self.state == AIMING else 0,
                          t=self.t)
        self.pause_btn.draw(surf)
        self.bar.draw(surf)
        left = self.turn_limit - self.turns.turn_number
        if 0 <= left < 2 * len(self.players) and self.state != ROUND_OVER:
            msg = f"TURN LIMIT: {left + 1} turn{'s' if left else ''} left - then most HP wins the round"
            draw.draw_text(surf, msg, (self.view.rect.centerx, self.view.rect.y + 12), 14, theme.YELLOW, "midtop",
                           bold=True, shadow=True)

        center = (self.view.rect.centerx, self.view.rect.y + 150)
        title = "FINAL ROUND" if self.match.is_final_round and self.match.max_rounds > 1 \
            else f"ROUND {self.match.round_number}"
        draw_banner(surf, title, theme.PURPLE, self.round_banner_age, 1.4, sub=self.arena.name, center=center)
        if self.turn_banner_age >= 0 and self.current is not None and self.state != ROUND_OVER:
            p = self.current
            sub = "computer player" if p.is_bot else "type an equation, then press Enter"
            draw_banner(surf, f"{p.name.upper()}'S TURN", p.color, self.turn_banner_age, 1.3, sub=sub, center=center)

        self.history.draw(surf)
        if self.help.visible:
            self.help.draw(surf)
            self._draw_help_clock(surf)
        if self.round_overlay is not None:
            self.round_overlay.draw(surf)
        paused = self.pause_menu.visible or self.settings_panel is not None
        if paused and self.config.turn_timer:
            self._draw_pause_cover(surf)
        if self.pause_menu.visible:
            self.pause_menu.draw(surf)
        if self.settings_panel:
            draw.dim_screen(surf, 120)
            self.settings_panel.draw(surf)

    @property
    def clock_running(self) -> bool:
        """The turn clock runs while a human is aiming, unless the game is paused."""
        return (bool(self.config.turn_timer) and self.state == AIMING and self.turn_banner_age > 0
                and not self.pause_menu.visible and self.settings_panel is None)

    def _draw_help_clock(self, surf) -> None:
        if not self.clock_running:
            return
        secs = max(0, math.ceil(self.timer_left))
        color = theme.RED if secs <= 5 else theme.YELLOW
        draw.draw_text(surf, f"{self.current.name}: {secs}s left - the clock keeps running while help is open",
                       (config.SCREEN_W // 2, self.help.rect.top - 14), 16, color, "center", bold=True, shadow=True)

    def _draw_pause_cover(self, surf) -> None:
        """Timed matches hide the arena while paused, so pausing can't be used to plan a shot."""
        surf.fill(theme.BG_TOP)
        draw.draw_text(surf, "Arena hidden while paused (timed match)", (config.SCREEN_W // 2, config.SCREEN_H - 60),
                       15, theme.TEXT_FAINT, "center")

    def _draw_local_axes(self, surf, off) -> None:
        p = self.current
        if p is not None and p.alive:
            draw_local_axes(surf, self.view, p.x, p.y, self.bar.direction, p.color, off)

    def _draw_preview(self, surf, off) -> None:
        mode = self.config.preview
        if mode == "Off" or self.preview is None or self.state not in (AIMING, BOT_AIM):
            return
        traj = self.preview
        points = traj.points
        if mode == "Partial":
            points = points[: traj.index_at(config.PARTIAL_PREVIEW_LENGTH) + 1]
        color = self.current.color
        pts = draw.thin_points(self.view.to_screen(points, off), 3)
        draw.dashed_polyline(surf, pts, color, 2, 10, 7, phase=-self.t * 40)
        if mode == "Full" and pts:
            ex, ey = pts[-1]
            if traj.end_reason in (END_TERRAIN, END_PLAYER):
                pygame.draw.circle(surf, color, (int(ex), int(ey)), 7, 2)
                pygame.draw.line(surf, color, (ex - 5, ey - 5), (ex + 5, ey + 5), 2)
                pygame.draw.line(surf, color, (ex - 5, ey + 5), (ex + 5, ey - 5), 2)
            else:
                pygame.draw.circle(surf, color, (int(ex), int(ey)), 4)

    def _draw_trails(self, surf, off, glow) -> None:
        if not self.trail_fade:
            return
        pts, color, life = self.trail_fade
        k = max(0.0, life / 0.9)
        spts = draw.thin_points(self.view.to_screen(pts, off), 2)
        if len(spts) >= 2:
            pygame.draw.lines(surf, draw.scale_color(color, 0.6 * k), False, spts, 2)

    def _draw_projectile(self, surf, off, glow) -> None:
        if self.projectile is None:
            return
        color = self.current.color
        spts = draw.thin_points(self.view.to_screen(self.projectile.trail(), off), 2)
        if len(spts) >= 2:
            if glow:
                pygame.draw.lines(surf, draw.scale_color(color, 0.3), False, spts, 7)
            pygame.draw.lines(surf, color, False, spts, 2)
            if glow:
                for q in spts[-8::2]:
                    draw.blit_glow(surf, q, draw.scale_color(color, 0.5), 12)
        hx, hy = spts[-1] if spts else self.view.w2s(*self.projectile.position)
        if glow:
            draw.blit_glow(surf, (hx, hy), color, 30)
        pygame.draw.circle(surf, (255, 255, 255), (int(hx), int(hy)), 4)
        pygame.draw.circle(surf, color, (int(hx), int(hy)), 6, 2)

    def _draw_readout(self, surf) -> None:
        if self.round_overlay is not None:
            return
        p = self.current
        aiming = p is not None and p.alive and self.state in (AIMING, BOT_THINKING, BOT_TYPING, BOT_AIM)
        draw_mouse_readout(surf, self.view, p if aiming else None, self.bar.direction)
