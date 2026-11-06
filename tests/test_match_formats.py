"""Bounded match formats driven through the real battle, setup and victory scenes."""

import random
import unittest

from tests.test_release import get_app  # sets up the headless SDL drivers

from game import config  # noqa: E402
from game.match import MatchConfig, ParticipantConfig  # noqa: E402
from game.turn_manager import MATCH_FORMATS  # noqa: E402


def make_config(n, fmt, bots=0, seed=0):
    parts = [ParticipantConfig(f"P{i}", config.PLAYER_COLORS[i][1], is_bot=i >= n - bots) for i in range(n)]
    return MatchConfig(parts, map_key="random", format=fmt, seed=seed)


def finish_round(battle, rng):
    """End the current round with a random survivor (or nobody, for a draw)."""
    alive = [p for p in battle.players if p.alive]
    survivor = rng.choice(alive + [None])
    for p in alive:
        if p is not survivor:
            p.kill()
    battle._end_round()


class TestFormatsInBattle(unittest.TestCase):
    def setUp(self):
        self.app = get_app()

    def test_every_format_ends_within_its_round_cap_for_2_to_6_players(self):
        from modes.battle import BattleScene
        from ui.victory_screen import VictoryScene
        for fmt in MATCH_FORMATS:
            for n in range(2, 7):
                for seed in range(4):
                    with self.subTest(format=fmt.key, players=n, seed=seed):
                        rng = random.Random(seed)
                        b = BattleScene(self.app, make_config(n, fmt.key, bots=n // 2, seed=seed))
                        rounds = 0
                        while True:
                            finish_round(b, rng)
                            rounds += 1
                            self.assertLessEqual(rounds, fmt.max_rounds)
                            if b.match.is_over():
                                break
                            b._continue()
                        victory = VictoryScene(self.app, b.players, b.match, b.config)
                        victory.update(0.1)
                        victory.draw(self.app.screen)
                        self.assertTrue(victory.summary.startswith(fmt.label))
                        if fmt.target_wins and max(b.match.wins.values()) >= fmt.target_wins:
                            self.assertIsNotNone(victory.winner)

    def test_round_overlay_and_hud_render_for_each_format(self):
        from modes.battle import BattleScene
        for fmt in MATCH_FORMATS:
            b = BattleScene(self.app, make_config(6, fmt.key, bots=3))
            b.draw(self.app.screen)
            finish_round(b, random.Random(1))
            b.round_overlay.update(1.0)
            b.draw(self.app.screen)

    def test_damage_dealt_excludes_overkill(self):
        from modes.battle import BattleScene
        from game.math_engine import END_PLAYER, Trajectory
        from game.projectile import ProjectileAnimation
        b = BattleScene(self.app, make_config(2, "rounds3"))
        shooter = b.current
        victim = next(p for p in b.players if p is not shooter)
        victim.hp = 5
        traj = Trajectory([(shooter.x, shooter.y), (victim.x, victim.y)], [0.0, 1.0], END_PLAYER, victim.id)
        b._launch(shooter, "x", traj, 1)
        b.projectile = ProjectileAnimation(traj)
        b._resolve()
        self.assertFalse(victim.alive)
        self.assertEqual(shooter.damage_dealt, 5)
        self.assertEqual(shooter.kills, 1)


class TestSetupScreen(unittest.TestCase):
    def setUp(self):
        self.app = get_app()
        self.app.last_config = None

    def test_format_cycler_and_rules_text(self):
        from ui.player_setup import PlayerSetupScene
        s = PlayerSetupScene(self.app)
        cycler = next(w for w in s.option_widgets if getattr(w, "label", "") == "Match format")
        self.assertEqual(cycler.options, [f.label for f in MATCH_FORMATS])
        for i, fmt in enumerate(MATCH_FORMATS):
            cycler.set_index(i)
            self.assertEqual(s.cfg.format, fmt.key)
            s.draw(self.app.screen)

    def test_old_or_unknown_format_is_replaced_with_default(self):
        from ui.player_setup import PlayerSetupScene
        cfg = MatchConfig.default()
        cfg.format = "best-of-9"
        s = PlayerSetupScene(self.app, cfg)
        self.assertEqual(s.cfg.format, "rounds3")


if __name__ == "__main__":
    unittest.main()
