"""Turn-clock pause policy, preview-mode setting and friendly parser messages."""

import json
import os
import tempfile
import unittest

from tests.test_release import get_app, run_frames  # sets up the headless SDL drivers

import pygame  # noqa: E402

from game import config  # noqa: E402
from game.match import MatchConfig, ParticipantConfig  # noqa: E402
from game.math_engine import instant_fizzle, trace  # noqa: E402
from game.math_parser import try_parse  # noqa: E402
from game.settings import Settings  # noqa: E402


def timed_battle(app, seconds=30):
    from modes.battle import BattleScene
    parts = [ParticipantConfig("A", config.PLAYER_COLORS[0][1]), ParticipantConfig("B", config.PLAYER_COLORS[1][1])]
    scene = BattleScene(app, MatchConfig(parts, map_key="classic", turn_timer=seconds, seed=2))
    app.change_scene(scene, fade=False)
    while not scene.clock_running:
        scene.update(1 / 60)
    return scene


class TestTurnClockPolicy(unittest.TestCase):
    def setUp(self):
        self.app = get_app()
        pygame.event.clear()
        self.app.settings.preview_mode = "Full"

    def test_clock_keeps_running_while_help_is_open(self):
        b = timed_battle(self.app)
        start = b.timer_left
        b.help.show()
        for _ in range(120):
            b.update(1 / 60)
        self.assertTrue(b.help.visible)
        self.assertAlmostEqual(start - b.timer_left, 2.0, delta=0.05)

    def test_timeout_happens_even_with_help_open(self):
        b = timed_battle(self.app)
        b.help.show()
        b.timer_left = 0.04
        for _ in range(4):
            b.update(1 / 60)
        self.assertNotEqual(b.state, "aiming")
        self.assertEqual(b.records[-1].result, "timed out")

    def test_clock_frozen_while_paused_and_in_settings(self):
        b = timed_battle(self.app)
        b._pause()
        before = b.timer_left
        for _ in range(300):
            b.update(1 / 60)
        self.assertEqual(b.timer_left, before)
        b._open_settings()
        for _ in range(300):
            b.update(1 / 60)
        self.assertEqual(b.timer_left, before)
        b._close_settings()
        b._resume()
        b.update(1 / 60)
        self.assertLess(b.timer_left, before)

    def test_timed_pause_hides_arena_untimed_does_not(self):
        for seconds, expect_cover in ((30, True), (0, False)):
            b = timed_battle(self.app, seconds) if seconds else self._untimed()
            calls = []
            b._draw_pause_cover = lambda surf, calls=calls: calls.append(1)
            b._pause()
            b.draw(self.app.screen)
            self.assertEqual(bool(calls), expect_cover, seconds)

    def _untimed(self):
        from modes.battle import BattleScene
        parts = [ParticipantConfig("A", config.PLAYER_COLORS[0][1]), ParticipantConfig("B", config.PLAYER_COLORS[1][1])]
        b = BattleScene(self.app, MatchConfig(parts, seed=2))
        self.app.change_scene(b, fade=False)
        return b


class TestPreviewSetting(unittest.TestCase):
    def setUp(self):
        self.app = get_app()
        self.app.settings.preview_mode = "Full"
        self.app.last_config = None

    def test_round_trip_and_migration(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "settings.json")
            Settings(preview_mode="Partial").save(path)
            self.assertEqual(Settings.load(path).preview_mode, "Partial")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"trajectory_preview": False}, fh)  # file written by v1.0.0
            self.assertEqual(Settings.load(path).preview_mode, "Off")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"preview_mode": "Sometimes"}, fh)
            self.assertEqual(Settings.load(path).preview_mode, "Full")

    def test_setting_applies_to_every_new_match(self):
        from modes.battle import BattleScene
        from ui.player_setup import PlayerSetupScene
        self.app.settings.preview_mode = "Off"
        self.app.last_config = MatchConfig.default()  # remembered setup said "Full"
        self.assertEqual(self.app.last_config.preview, "Full")
        setup = PlayerSetupScene(self.app)
        self.assertEqual(setup.cfg.preview, "Off")
        # Changing it in match setup updates the persisted setting.
        preview_cycler = setup.option_widgets[4]
        preview_cycler.set_index(config.PREVIEW_MODES.index("Partial"))
        self.assertEqual(self.app.settings.preview_mode, "Partial")
        # A rematch built from an old config still follows the setting.
        b = BattleScene(self.app, MatchConfig.default())
        self.assertEqual(b.config.preview, "Partial")

    def test_changing_setting_mid_match_applies_immediately(self):
        from modes.battle import BattleScene
        b = BattleScene(self.app, MatchConfig.default())
        self.app.change_scene(b, fade=False)
        b._open_settings()
        self.app.settings.preview_mode = "Off"
        b._close_settings()
        self.assertEqual(b.config.preview, "Off")

    def test_settings_screen_offers_all_modes(self):
        from ui.settings_menu import SettingsPanel
        from ui.widgets import Cycler
        panel = SettingsPanel(self.app, lambda: None)
        cyclers = [w for w in panel.widgets if isinstance(w, Cycler) and w.label == "Trajectory preview"]
        self.assertEqual(len(cyclers), 1)
        self.assertEqual(cyclers[0].options, list(config.PREVIEW_MODES))
        cyclers[0].set_index(2)
        self.assertEqual(self.app.settings.preview_mode, config.PREVIEW_MODES[2])
        run_frames(self.app)


class TestFriendlyMessages(unittest.TestCase):
    CASES = {
        "sinx": "sin(x)", "sin2x": "sin(2x)", "sqrtx": "sqrt(x)", "x2": "x^2", "xx": "x*x", "sin x": "sin(x)",
        "t": "Only x", "1.2.3": "not a valid number", "(x+1": "closing bracket", "x+1)": "without a matching",
        "x^": "can't end", "*x": "can't start", "|x|": "abs", "[x]": "round brackets", "x%2": "division",
        "x<1": "Comparisons", "sin()": "Empty brackets",
    }

    def test_messages_suggest_fixes(self):
        for text, fragment in self.CASES.items():
            with self.subTest(text=text):
                eq, err = try_parse(text)
                self.assertIsNone(eq)
                self.assertIn(fragment, err)

    def test_valid_forms_still_parse(self):
        for text in ("2x", "2 3", "2(x+1)", "(x)(x)", "x^2", "2pi x", "e^x", "y = 0.5x", "f(x) = sin(x/2)"):
            with self.subTest(text=text):
                eq, err = try_parse(text)
                self.assertIsNotNone(eq, err)

    def test_one_over_x_is_flagged_as_instant_fizzle(self):
        eq, _ = try_parse("1/x")
        self.assertTrue(instant_fizzle(trace(eq, (0.0, 0.0), 1, config.WORLD_BOUNDS)))
        eq, _ = try_parse("1/(x + 1)")
        self.assertFalse(instant_fizzle(trace(eq, (0.0, 0.0), 1, config.WORLD_BOUNDS)))


if __name__ == "__main__":
    unittest.main()
