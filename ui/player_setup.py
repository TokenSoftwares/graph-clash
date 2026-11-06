"""Match setup: players (human/bot, names, colours) and match options."""

from __future__ import annotations

import copy
import random

import pygame

from game import config
from game.arena import FIXED_SEEDS, MAP_INFO, build_arena
from game.match import MatchConfig, ParticipantConfig
from game.turn_manager import MATCH_FORMATS, TIEBREAK_RULE, get_format
from gfx import draw, theme
from gfx.background import AnimatedBackground
from gfx.terrain_view import TerrainRenderer

from .scene import Scene
from .widgets import Button, Cycler, TextInput, Toggle, play_sound

LEFT = pygame.Rect(40, 92, 700, 528)
RIGHT = pygame.Rect(770, 92, 470, 528)
ROW_Y0 = LEFT.y + 64
ROW_H = 60

MAP_OPTIONS = [k for k, _, _ in MAP_INFO] + ["random"]
MAP_LABELS = [n for _, n, _ in MAP_INFO] + ["Random each round"]
MAP_DESCRIPTIONS = [d for _, _, d in MAP_INFO] + ["A different arena every round."]


class PlayerSetupScene(Scene):
    def __init__(self, app, base_config: MatchConfig | None = None):
        super().__init__(app)
        self.bg = AnimatedBackground(quality=app.settings.graphics_quality)
        cfg = copy.deepcopy(base_config or app.last_config or MatchConfig.default())
        # The preview mode is a persisted setting shared with the Settings screen.
        cfg.preview = app.settings.preview_mode
        self.cfg = cfg
        self.participants = [ParticipantConfig(p.name, p.color, p.is_bot) for p in cfg.participants]
        self.rows: list = []
        self._build_rows()

        x, w = RIGHT.x + 24, RIGHT.w - 48
        map_index = MAP_OPTIONS.index(cfg.map_key) if cfg.map_key in MAP_OPTIONS else 0
        cfg.format = get_format(cfg.format).key
        format_keys = [f.key for f in MATCH_FORMATS]
        timers = list(config.TURN_TIMER_OPTIONS)
        self.map_cycler = Cycler((x, RIGHT.y + 56, w, 40), "Arena", MAP_LABELS, map_index, self._map_changed,
                                 value_width=270)
        y = RIGHT.y + 246
        self.option_widgets = [
            self.map_cycler,
            Cycler((x, y, w, 36), "Match format", [f.label for f in MATCH_FORMATS], format_keys.index(cfg.format),
                   lambda i: setattr(self.cfg, "format", format_keys[i]), value_width=220),
            Cycler((x, y + 44, w, 36), "AI difficulty", config.AI_DIFFICULTIES,
                   config.AI_DIFFICULTIES.index(cfg.ai_difficulty) if cfg.ai_difficulty in config.AI_DIFFICULTIES else 1,
                   lambda i: setattr(self.cfg, "ai_difficulty", config.AI_DIFFICULTIES[i]), value_width=220),
            Cycler((x, y + 88, w, 36), "Turn timer", ["Off" if t == 0 else f"{t} seconds" for t in timers],
                   timers.index(cfg.turn_timer) if cfg.turn_timer in timers else 0,
                   lambda i: setattr(self.cfg, "turn_timer", timers[i]), value_width=220),
            Cycler((x, y + 132, w, 36), "Trajectory preview", config.PREVIEW_MODES,
                   config.PREVIEW_MODES.index(cfg.preview) if cfg.preview in config.PREVIEW_MODES else 0,
                   self._preview_changed, value_width=220),
            Toggle((x, y + 176, w, 36), "Random obstacle layouts", cfg.randomize, self._randomize_changed),
        ]
        self.add_human = Button((LEFT.x + 24, LEFT.bottom - 64, 210, 46), "+ ADD PLAYER", self._add_human, "primary", 17)
        self.add_bot = Button((LEFT.x + 246, LEFT.bottom - 64, 190, 46), "+ ADD BOT", self._add_bot, "accent", 17)
        self.back = Button((40, 640, 180, 54), "BACK", self.app.go_to_menu, "ghost")
        self.start = Button((1000, 640, 240, 54), "START MATCH", self._start, "success", 22)
        self.preview_surface = None
        self._preview_seed = random.randrange(1 << 30)
        self._update_map_preview()
        self._sync_buttons()

    # ------------------------------------------------------------ participants
    def _used_colors(self, exclude=None) -> set:
        return {p.color for p in self.participants if p is not exclude}

    def _free_color(self) -> tuple:
        used = self._used_colors()
        for _, c in config.PLAYER_COLORS:
            if c not in used:
                return c
        return config.PLAYER_COLORS[0][1]

    def _default_name(self, is_bot: bool) -> str:
        names = {p.name for p in self.participants}
        if is_bot:
            for n in config.BOT_NAMES:
                if n not in names:
                    return n
            return f"Bot {len(self.participants) + 1}"
        k = 1
        while f"Player {k}" in names:
            k += 1
        return f"Player {k}"

    def _build_rows(self) -> None:
        self.rows = []
        for i, part in enumerate(self.participants):
            y = ROW_Y0 + i * ROW_H
            row = {"p": part}
            row["color"] = Button((LEFT.x + 24, y, 48, 48), "", lambda p=part: self._cycle_color(p), "ghost",
                                  icon=lambda s, r, c, p=part: self._swatch(s, r, p))
            row["name"] = TextInput((LEFT.x + 84, y, 300, 48), part.name, "name", 19, max_len=14,
                                    on_change=lambda text, p=part: setattr(p, "name", text), accent=part.color)
            row["type"] = Button((LEFT.x + 396, y, 160, 48), "BOT" if part.is_bot else "HUMAN",
                                 lambda p=part: self._toggle_type(p), "accent" if part.is_bot else "primary", 17)
            row["remove"] = Button((LEFT.x + 568, y, 48, 48), "x", lambda p=part: self._remove(p), "danger", 18)
            self.rows.append(row)
        self._sync_buttons()

    def _swatch(self, surf, rect, part) -> None:
        pygame.draw.circle(surf, draw.scale_color(part.color, 0.5), rect.center, 16)
        pygame.draw.circle(surf, part.color, rect.center, 13)
        pygame.draw.circle(surf, (255, 255, 255), (rect.centerx - 4, rect.centery - 4), 3)

    def _cycle_color(self, part) -> None:
        colors = [c for _, c in config.PLAYER_COLORS]
        used = self._used_colors(exclude=part)
        i = colors.index(part.color) if part.color in colors else -1
        for step in range(1, len(colors) + 1):
            c = colors[(i + step) % len(colors)]
            if c not in used:
                part.color = c
                break
        self._build_rows()

    def _toggle_type(self, part) -> None:
        part.is_bot = not part.is_bot
        if part.is_bot and (part.name.startswith("Player") or not part.name.strip()):
            part.name = self._default_name(True)
        elif not part.is_bot and part.name in config.BOT_NAMES:
            part.name = self._default_name(False)
        self._build_rows()

    def _remove(self, part) -> None:
        if len(self.participants) > config.MIN_PARTICIPANTS:
            self.participants.remove(part)
            self._build_rows()

    def _add(self, is_bot: bool) -> None:
        if len(self.participants) >= config.MAX_PARTICIPANTS:
            play_sound("error")
            return
        self.participants.append(ParticipantConfig(self._default_name(is_bot), self._free_color(), is_bot))
        self._build_rows()

    def _add_human(self) -> None:
        self._add(False)

    def _add_bot(self) -> None:
        self._add(True)

    def _sync_buttons(self) -> None:
        full = len(self.participants) >= config.MAX_PARTICIPANTS
        if hasattr(self, "add_human"):
            self.add_human.enabled = not full
            self.add_bot.enabled = not full
            self.start.enabled = len(self.participants) >= config.MIN_PARTICIPANTS
        for row in self.rows:
            row["remove"].enabled = len(self.participants) > config.MIN_PARTICIPANTS

    # ---------------------------------------------------------------- options
    def _map_changed(self, i: int) -> None:
        self.cfg.map_key = MAP_OPTIONS[i]
        self._preview_seed = random.randrange(1 << 30)
        self._update_map_preview()

    def _preview_changed(self, i: int) -> None:
        self.cfg.preview = config.PREVIEW_MODES[i]
        self.app.settings.preview_mode = self.cfg.preview
        self.app.settings.save()

    def _randomize_changed(self, value: bool) -> None:
        self.cfg.randomize = value
        self._update_map_preview()

    def _update_map_preview(self) -> None:
        key = self.cfg.map_key
        if key == "random":
            self.preview_surface = None
            return
        seed = self._preview_seed if self.cfg.randomize else FIXED_SEEDS[key]
        arena = build_arena(key, seed)
        thumb = TerrainRenderer(arena.terrain, arena.theme).thumbnail((400, 200))
        surf = draw.vertical_gradient((400, 200), theme.ARENA_BG_TOP, theme.ARENA_BG_BOTTOM).copy()  # drawn on
        for gx in range(0, 400, 20):
            pygame.draw.line(surf, theme.GRID_MINOR, (gx, 0), (gx, 200))
        for gy in range(0, 200, 20):
            pygame.draw.line(surf, theme.GRID_MINOR, (0, gy), (400, gy))
        pygame.draw.line(surf, theme.AXIS, (0, 100), (400, 100))
        pygame.draw.line(surf, theme.AXIS, (200, 0), (200, 200))
        surf.blit(thumb, (0, 0))
        self.preview_surface = surf

    # ------------------------------------------------------------------ start
    def _start(self) -> None:
        if len(self.participants) < config.MIN_PARTICIPANTS:
            play_sound("error")
            return
        seen: dict = {}
        final = []
        for i, p in enumerate(self.participants):
            name = p.name.strip() or (self._default_name(p.is_bot) if p.is_bot else f"Player {i + 1}")
            if name in seen:
                seen[name] += 1
                name = f"{name[:11]} {seen[name]}"
            else:
                seen[name] = 1
            final.append(ParticipantConfig(name, p.color, p.is_bot))
        self.cfg.participants = final
        self.cfg.seed = None
        self.app.last_config = copy.deepcopy(self.cfg)
        from modes.battle import BattleScene
        self.app.change_scene(BattleScene(self.app, copy.deepcopy(self.cfg)))

    # ----------------------------------------------------------------- events
    def _widgets(self) -> list:
        out = []
        for row in self.rows:
            out.extend((row["name"], row["color"], row["type"], row["remove"]))
        out.extend(self.option_widgets)
        out.extend((self.add_human, self.add_bot, self.back, self.start))
        return out

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN:
            typing = any(row["name"].focused for row in self.rows)
            if event.key == pygame.K_ESCAPE:
                if typing:
                    for row in self.rows:
                        row["name"].focused = False
                else:
                    self.app.go_to_menu()
                return
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if typing:
                    for row in self.rows:
                        row["name"].focused = False
                else:
                    self._start()
                return
        for w in list(self._widgets()):
            if w.handle_event(event):
                break

    def update(self, dt: float) -> None:
        self.bg.update(dt)
        for w in self._widgets():
            w.update(dt)

    # ------------------------------------------------------------------- draw
    def draw(self, surf) -> None:
        self.bg.draw(surf)
        draw.draw_text(surf, "MATCH SETUP", (40, 28), 34, theme.TEXT, bold=True)
        draw.draw_text(surf, "Everyone shares this keyboard and mouse - pass it along when your turn ends.",
                       (330, 44), 15, theme.TEXT_DIM, "midleft")

        draw.panel(surf, LEFT, theme.PANEL, theme.BORDER, radius=16, alpha=230)
        n = len(self.participants)
        humans = sum(1 for p in self.participants if not p.is_bot)
        draw.draw_text(surf, f"PLAYERS  {n}/{config.MAX_PARTICIPANTS}", (LEFT.x + 24, LEFT.y + 20), 18, theme.TEXT,
                       bold=True)
        draw.draw_text(surf, f"{humans} human · {n - humans} bot", (LEFT.right - 24, LEFT.y + 24), 14,
                       theme.TEXT_DIM, "topright")
        for i, row in enumerate(self.rows):
            row["name"].accent = row["p"].color
            draw.draw_text(surf, str(i + 1), (LEFT.x + 12, row["name"].rect.centery), 13, theme.TEXT_FAINT, "center",
                           bold=True)
            for key in ("color", "name", "type", "remove"):
                row[key].draw(surf)
        self.add_human.draw(surf)
        self.add_bot.draw(surf)
        draw.draw_text(surf, "Click a colour to change it", (LEFT.right - 24, LEFT.bottom - 41), 13, theme.TEXT_FAINT,
                       "midright")

        draw.panel(surf, RIGHT, theme.PANEL, theme.BORDER, radius=16, alpha=230)
        draw.draw_text(surf, "MATCH OPTIONS", (RIGHT.x + 24, RIGHT.y + 20), 18, theme.TEXT, bold=True)
        prev = pygame.Rect(RIGHT.x + 24, RIGHT.y + 104, RIGHT.w - 48, 110)
        if self.preview_surface is not None:
            img = pygame.transform.smoothscale(self.preview_surface, (220, 110))
            surf.blit(img, img.get_rect(center=prev.center))
            pygame.draw.rect(surf, theme.BORDER, img.get_rect(center=prev.center), 1)
        else:
            draw.panel(surf, prev, theme.PANEL_LIGHT, theme.BORDER, radius=10)
            draw.draw_text(surf, "?", prev.center, 64, theme.PURPLE, "center", bold=True)
        desc = MAP_DESCRIPTIONS[self.map_cycler.index]
        draw.draw_text(surf, desc, (RIGHT.centerx, prev.bottom + 14), 13, theme.TEXT_DIM, "center")
        for w in self.option_widgets:
            w.draw(surf)
        rules_y = self.option_widgets[-1].rect.bottom + 10
        rules = get_format(self.cfg.format).rules + "  " + TIEBREAK_RULE
        for k, line in enumerate(draw.wrap_text(rules, 12, RIGHT.w - 48)[:3]):
            draw.draw_text(surf, line, (RIGHT.x + 24, rules_y + k * 16), 12, theme.TEXT_DIM)

        self.back.draw(surf)
        self.start.draw(surf)
