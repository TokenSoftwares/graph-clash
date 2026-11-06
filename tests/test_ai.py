"""AI behaviour: fairness, human-like error, difficulty ordering and obstacle navigation."""

import copy
import random
import unittest

from game import config
from game.arena import build_arena, choose_spawns
from game.bot import PROFILES, BotPlanner, round_sig
from game.collision import simulate_shot
from game.math_engine import END_PLAYER
from game.math_parser import parse_equation
from game.player import Player
from game.terrain import DIRT, ROCK, Terrain

BOUNDS = config.WORLD_BOUNDS


def scenario(arena_key, seed, n=2):
    arena = build_arena(arena_key, seed)
    spawns = choose_spawns(arena.terrain, n, random.Random(seed))
    players = [Player(i, f"P{i}", (200, 200, 200), is_bot=True, x=x, y=y) for i, (x, y) in enumerate(spawns)]
    return arena.terrain, players


def fire(planner, players, terrain):
    text, direction = planner.run_to_completion()
    bot = planner.bot
    return text, simulate_shot(parse_equation(text), (bot.x, bot.y), direction, bot.id, players, terrain, BOUNDS)


class ProfilePatch:
    """Temporarily override one difficulty profile."""

    def __init__(self, difficulty, **changes):
        self.difficulty, self.changes = difficulty, changes

    def __enter__(self):
        self.saved = copy.deepcopy(PROFILES[self.difficulty])
        PROFILES[self.difficulty].update(self.changes)

    def __exit__(self, *exc):
        PROFILES[self.difficulty] = self.saved


def first_shot_hit_rate(difficulty, seeds=range(12), arenas=("classic", "mountain", "chaos")):
    hits = total = 0
    for key in arenas:
        for seed in seeds:
            terrain, players = scenario(key, seed)
            planner = BotPlanner(players[0], players, terrain, BOUNDS, difficulty, random.Random(seed))
            _, traj = fire(planner, players, terrain)
            hits += traj.end_reason == END_PLAYER
            total += 1
    return hits / total


class TestBotFairness(unittest.TestCase):
    def test_output_is_ordinary_valid_player_input(self):
        for difficulty in PROFILES:
            for seed in range(6):
                terrain, players = scenario(("classic", "mountain", "chaos")[seed % 3], seed, n=3)
                planner = BotPlanner(players[0], players, terrain, BOUNDS, difficulty, random.Random(seed))
                text, direction = planner.run_to_completion()
                self.assertLessEqual(len(text), config.MAX_EQUATION_LENGTH)
                self.assertIn(direction, (1, -1))
                parse_equation(text)  # raises if a human couldn't type it either

    def test_perception_never_moves_real_players(self):
        terrain, players = scenario("chaos", 3, n=4)
        before = [(p.x, p.y, p.hp) for p in players]
        planner = BotPlanner(players[0], players, terrain, BOUNDS, "Hard", random.Random(1))
        planner.run_to_completion()
        self.assertEqual([(p.x, p.y, p.hp) for p in players], before)
        moved = [b for b, p in zip(planner.believed[1:], players[1:]) if (b.x, b.y) != (p.x, p.y)]
        self.assertTrue(moved, "enemies should be perceived with some error")

    def test_misses_come_from_judgement_not_forced_errors(self):
        # With perfect perception and no fumbles, Hard nearly always connects in open play:
        # the planner is honest, so lowering accuracy really comes from misjudged positions.
        with ProfilePatch("Hard", aim_error=0.0, aim_error_per_unit=0.0):
            perfect = first_shot_hit_rate("Hard", seeds=range(8), arenas=("classic",))
        self.assertGreaterEqual(perfect, 0.85)

    def test_rounded_like_a_person(self):
        self.assertEqual(round_sig(0.012345, 2), 0.012)
        self.assertEqual(round_sig(-12.345, 3), -12.3)
        terrain, players = scenario("classic", 4)
        text, _ = BotPlanner(players[0], players, terrain, BOUNDS, "Easy", random.Random(2)).run_to_completion()
        digits = max((len(tok.strip("-").replace(".", "").lstrip("0")) for tok in
                      text.replace("*", " ").replace("x", " ").replace("^", " ").replace("(", " ")
                      .replace(")", " ").replace("+", " ").split() if tok.replace(".", "").replace("-", "").isdigit()),
                     default=0)
        self.assertLessEqual(digits, 2, text)


class TestDifficultyBalance(unittest.TestCase):
    def test_difficulty_ordering_on_first_shots(self):
        rates = {d: first_shot_hit_rate(d) for d in ("Easy", "Medium", "Hard")}
        self.assertLess(rates["Easy"], rates["Medium"], rates)
        self.assertLess(rates["Medium"], rates["Hard"], rates)
        self.assertLess(rates["Hard"], 0.8, f"Hard first shots should not be near-perfect: {rates}")
        self.assertGreater(rates["Easy"], 0.0, rates)

    def test_learning_from_misses_is_bounded(self):
        terrain, players = scenario("classic", 7)
        memory = {}
        sds = []
        for _ in range(6):
            planner = BotPlanner(players[0], players, terrain, BOUNDS, "Hard", random.Random(0), memory=memory)
            sds.append(planner.aim_sd(players[1]))
            planner.run_to_completion()
        self.assertTrue(all(a >= b for a, b in zip(sds, sds[1:])), sds)
        self.assertAlmostEqual(sds[-1] / sds[0], PROFILES["Hard"]["learn_floor"], places=6)

    def test_learning_resets_when_target_moves(self):
        terrain, players = scenario("classic", 7)
        memory = {}
        planner = BotPlanner(players[0], players, terrain, BOUNDS, "Hard", random.Random(0), memory=memory)
        first = planner.aim_sd(players[1])
        planner.run_to_completion()
        players[1].x += 2.0
        planner = BotPlanner(players[0], players, terrain, BOUNDS, "Hard", random.Random(0), memory=memory)
        self.assertGreater(planner.aim_sd(players[1]), first * 0.99)


class TestObstacleNavigation(unittest.TestCase):
    def _walled(self):
        t = Terrain(BOUNDS)
        t.fill_rect(t.xmin, t.ymin, t.xmax, -13.0, ROCK)
        t.fill_rect(t.xmin, -13.0, t.xmax, -10.0, DIRT)
        t.fill_rect(-0.5, -10.0, 0.5, 2.0, ROCK)  # indestructible wall between the players
        players = [Player(0, "bot", (1, 1, 1), x=-12.0, y=-9.4), Player(1, "foe", (1, 1, 1), x=12.0, y=-9.4)]
        return t, players

    def test_easy_finds_arcs_over_a_wall(self):
        t, players = self._walled()
        with ProfilePatch("Easy", aim_error=0.0, aim_error_per_unit=0.0, slip_chance=0.0):
            hits = sum(fire(BotPlanner(players[0], players, t, BOUNDS, "Easy", random.Random(s)), players, t)[1]
                       .end_reason == END_PLAYER for s in range(10))
        self.assertGreaterEqual(hits, 7)

    def test_every_difficulty_sometimes_clears_the_wall_for_real(self):
        t, players = self._walled()
        for difficulty in PROFILES:
            outcomes = [fire(BotPlanner(players[0], players, t, BOUNDS, difficulty, random.Random(s)), players, t)[1]
                        for s in range(12)]
            cleared = sum(o.end_reason == END_PLAYER or o.end_point[0] > 1.0 for o in outcomes)
            self.assertGreater(cleared, 0, difficulty)


if __name__ == "__main__":
    unittest.main()
