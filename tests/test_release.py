"""Release-audit regression tests: robustness, match flow and UI behaviour.

These drive real scenes headlessly (SDL dummy drivers) so they exercise the
same code paths a player does.
"""

import math
import os
import random
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from game import config  # noqa: E402
from game.arena import build_arena, choose_spawns  # noqa: E402
from game.collision import simulate_shot  # noqa: E402
from game.math_engine import DomainError, trace  # noqa: E402
from game.math_parser import ParseError, try_parse  # noqa: E402
from game.player import Player  # noqa: E402
from game.settings import Settings  # noqa: E402

_APP = None


def get_app():
    """One shared headless App (pygame can only own one display)."""
    global _APP
    if _APP is None:
        from game.engine import App
        _APP = App(Settings())
        _APP.settings.save = lambda *a, **k: None  # never touch the real settings file
    return _APP


def run_frames(app, n=1):
    for _ in range(n):
        app._frame(1 / 60)


def post_key(key, down=True):
    etype = pygame.KEYDOWN if down else pygame.KEYUP
    pygame.event.post(pygame.event.Event(etype, key=key, mod=0, unicode="\r", scancode=0))


class TestParserRobustness(unittest.TestCase):
    HOSTILE = [
        "1" * 160, "1e999", "10^400", "x^x^x^x^x", "(" * 79 + "x" + ")" * 79, "-" * 150 + "x",
        "sin(" * 30 + "x" + ")" * 30, "2^2^2^2^2^2", "floor(1e400)", "ceil(0/0)", "1/0", "0^-1",
        "sqrt(-1)", "log(0)", "exp(exp(exp(x)))", "tan(x)", "1/x", "x*1e12", "min(x)", "max(1,2,3)",
        "sin()", "[x]", "x;1", "__import__('os')", "x.real", "lambda: 1", "x if x else 1", "x==1",
        "y=x=2", "", "   ", "\x00", "é", "x" * 161, "x//2", "x%2", "~x", "not x",
    ]

    def _exercise(self, text):
        eq, err = try_parse(text)
        if eq is None:
            self.assertIsInstance(err, str)
            self.assertTrue(err)
            return
        for x in (0.0, 1e-3, 1.0, -1.0, 1e6, float("inf")):
            v = eq(x)
            self.assertIsInstance(v, float)
        try:
            traj = trace(eq, (0.0, 0.0), 1, config.WORLD_BOUNDS)
            self.assertGreaterEqual(len(traj.points), 1)
        except DomainError:
            pass

    def test_hostile_inputs_never_crash(self):
        for text in self.HOSTILE:
            with self.subTest(text=text[:30]):
                self._exercise(text)

    def test_random_fuzz_never_crashes(self):
        rng = random.Random(1234)
        alphabet = list("x0123456789.+-*/^() ,e") + ["sin", "tan", "log", "exp", "sqrt", "abs", "floor",
                                                    "min", "max", "pi", "x", "x"]
        for _ in range(1500):
            text = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 30)))
            try:
                self._exercise(text)
            except ParseError:
                self.fail(f"ParseError escaped try_parse for {text!r}")


class TestPreviewMatchesShot(unittest.TestCase):
    def test_preview_and_fired_trajectory_identical(self):
        arena = build_arena("chaos", 42)
        rng = random.Random(3)
        spawns = choose_spawns(arena.terrain, 4, rng)
        players = [Player(i, f"P{i}", (255, 0, 0), x=x, y=y) for i, (x, y) in enumerate(spawns)]
        for text in ("0.5*x", "-0.05*x^2 + 1.2*x", "3*sin(x/2)", "5*exp(-((x-8)/3)^2)", "log(x)", "tan(x/4)"):
            eq, _ = try_parse(text)
            for d in (1, -1):
                a = simulate_shot(eq, (players[0].x, players[0].y), d, 0, players, arena.terrain,
                                  config.WORLD_BOUNDS)
                b = simulate_shot(eq, (players[0].x, players[0].y), d, 0, players, arena.terrain,
                                  config.WORLD_BOUNDS)
                self.assertEqual(a.points, b.points)
                self.assertEqual((a.end_reason, a.hit_player), (b.end_reason, b.hit_player))


class TestSettingsPersistence(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "settings.json")
            s = Settings(master_volume=0.3, fullscreen=True, graphics_quality="Low", show_fps=True)
            s.save(path)
            loaded = Settings.load(path)
            self.assertEqual(loaded, s)

    def test_corrupt_or_hostile_file_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "settings.json")
            for content in ("{not json", "[1, 2]", '{"master_volume": "loud", "graphics_quality": "Ultra",'
                                                   ' "sfx_volume": 99, "fullscreen": "yes"}'):
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(content)
                s = Settings.load(path)
                self.assertIn(s.graphics_quality, ("Low", "Medium", "High"))
                self.assertTrue(0.0 <= s.sfx_volume <= 1.0)
                self.assertIsInstance(s.fullscreen, bool)


class TestSpawns(unittest.TestCase):
    def test_spawns_are_separated_and_supported(self):
        for key in ("classic", "mountain", "chaos"):
            for seed in range(25):
                arena = build_arena(key, seed)
                spawns = choose_spawns(arena.terrain, 6, random.Random(seed))
                for i, (x, y) in enumerate(spawns):
                    p = Player(0, "p", (0, 0, 0), x=x, y=y)
                    self.assertFalse(arena.terrain.is_solid(x, y), (key, seed))
                    p.update(1 / 60, arena.terrain)
                    self.assertFalse(p.falling, (key, seed))
                    for x2, y2 in spawns[i + 1:]:
                        self.assertGreater(math.hypot(x - x2, y - y2), 2 * config.PLAYER_RADIUS + 0.5)


class TestSceneFlows(unittest.TestCase):
    def setUp(self):
        self.app = get_app()
        pygame.event.clear()
        getattr(self.app, "_held_keys", set()).clear()

    def _battle(self, bots=0, fmt="rounds3", seed=5, difficulty="Medium"):
        from game.match import MatchConfig, ParticipantConfig
        from modes.battle import BattleScene
        parts = [ParticipantConfig(f"P{i}", config.PLAYER_COLORS[i][1], is_bot=i < bots) for i in range(2)]
        cfg = MatchConfig(parts, map_key="classic", format=fmt, ai_difficulty=difficulty, seed=seed)
        scene = BattleScene(self.app, cfg)
        self.app.change_scene(scene, fade=False)
        return scene

    def test_held_enter_on_next_round_does_not_fire(self):
        b = self._battle()
        while b.state != "aiming":
            run_frames(self.app)
        b.last_equation = {0: "0.5*x", 1: "0.5*x"}
        victim = next(p for p in b.players if p is not b.current)
        victim.take_damage(config.MAX_HP)
        b._end_turn()
        run_frames(self.app, 60)
        self.assertEqual(b.state, "round_over")
        shots = sum(p.shots for p in b.players)
        post_key(pygame.K_RETURN)
        run_frames(self.app)
        self.assertEqual(b.match.round_number, 2)
        for _ in range(8):  # OS key-repeat while Enter is still held
            post_key(pygame.K_RETURN)
            run_frames(self.app, 2)
        self.assertEqual(sum(p.shots for p in b.players), shots)
        self.assertEqual(b.state, "aiming")
        post_key(pygame.K_RETURN, down=False)
        post_key(pygame.K_RETURN)  # a fresh press still fires
        run_frames(self.app)
        self.assertEqual(sum(p.shots for p in b.players), shots + 1)

    def test_restart_round_rolls_back_statistics(self):
        b = self._battle()
        while b.state != "aiming":
            run_frames(self.app)
        b.bar.set_text("0.5*x")
        b._fire()
        self.assertEqual(sum(p.shots for p in b.players), 1)
        for _ in range(600):
            run_frames(self.app)
            if b.state == "aiming":
                break
        b._restart_round()
        self.assertEqual(b.match.round_number, 1)
        self.assertEqual([(p.shots, p.hits, p.damage_dealt, p.kills) for p in b.players], [(0, 0, 0, 0)] * 2)
        self.assertEqual(b.records, [])
        self.assertIs(b.history.records, b.records)

    def test_bot_match_completes(self):
        from modes.battle import ROUND_OVER
        b = self._battle(bots=2, fmt="single", seed=11, difficulty="Hard")
        for _ in range(60 * 60 * 20):
            b.update(1 / 60)
            if b.state == ROUND_OVER and b.round_overlay.age > 0.7:
                if b.match.is_over():
                    break
                b._continue()
        self.assertTrue(b.match.is_over())
        self.assertIsNotNone(b.match.champion(b.players))

    def test_practice_input_focused_on_entry(self):
        from modes.practice import PracticeScene
        p = PracticeScene(self.app)
        self.app.change_scene(p, fade=False)
        pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text="+1"))
        run_frames(self.app)
        self.assertEqual(p.bar.text, "0.5*x+1")


if __name__ == "__main__":
    unittest.main()
