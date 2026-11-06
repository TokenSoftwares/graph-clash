import random
import unittest

from game import config
from game.arena import MAP_KEYS, build_arena, choose_spawns
from game.bot import BotPlanner, build_equation, random_params
from game.collision import compute_impact, simulate_shot
from game.math_engine import END_PLAYER
from game.math_parser import parse_equation
from game.player import Player
from game.terrain import Terrain
from game.turn_manager import MatchState, TurnManager


def make_players(n, bots=0):
    return [Player(i, f"P{i}", config.PLAYER_COLORS[i][1], is_bot=i >= n - bots) for i in range(n)]


class TestTurnManager(unittest.TestCase):
    def test_cycles_all_players_2_to_6(self):
        for n in range(2, 7):
            players = make_players(n)
            tm = TurnManager(players, random.Random(n))
            first = tm.start()
            seen = [first.id]
            for _ in range(n - 1):
                seen.append(tm.advance().id)
            self.assertEqual(sorted(seen), list(range(n)))
            self.assertEqual(tm.turn_number, n)

    def test_random_first_player(self):
        firsts = {TurnManager(make_players(4), random.Random(s)).start().id for s in range(40)}
        self.assertGreater(len(firsts), 1)

    def test_skips_dead_players(self):
        players = make_players(5)
        tm = TurnManager(players, random.Random(1))
        tm.start()
        tm.current_index = 0
        players[1].kill()
        players[2].kill()
        self.assertEqual(tm.advance().id, 3)
        self.assertEqual(tm.advance().id, 4)
        self.assertEqual(tm.advance().id, 0)

    def test_round_over_and_winner(self):
        players = make_players(3)
        tm = TurnManager(players)
        tm.start()
        self.assertFalse(tm.round_over())
        players[0].take_damage(1000)
        players[2].take_damage(1000)
        self.assertTrue(tm.round_over())
        self.assertEqual(tm.round_winner().id, 1)

    def test_multiple_players_die_at_once(self):
        players = make_players(3)
        tm = TurnManager(players)
        tm.start()
        for p in players:
            p.kill()
        self.assertTrue(tm.round_over())
        self.assertIsNone(tm.round_winner())
        self.assertIsNone(tm.advance())

    def test_hp_leader_for_turn_limit(self):
        players = make_players(3)
        tm = TurnManager(players)
        players[0].take_damage(50)
        players[1].take_damage(25)
        players[2].kill()
        self.assertEqual(tm.hp_leader().id, 1)
        players[0].hp = players[1].hp
        self.assertIsNone(tm.hp_leader())

    def test_eliminated_by_damage(self):
        p = make_players(1)[0]
        for _ in range(3):
            self.assertFalse(p.take_damage(config.DIRECT_HIT_DAMAGE))
        self.assertTrue(p.take_damage(config.DIRECT_HIT_DAMAGE))
        self.assertFalse(p.alive)
        self.assertFalse(p.take_damage(config.DIRECT_HIT_DAMAGE))


class TestMatchState(unittest.TestCase):
    """Bounded match formats (replaces the old best-of-N with sudden death)."""

    def test_three_rounds_ends_early_once_decided(self):
        m = MatchState("rounds3", [0, 1])
        m.start_round(); m.record_round(0)
        self.assertFalse(m.is_over())
        m.start_round(); m.record_round(0)
        self.assertTrue(m.is_over())  # 2-0 with one round left can't be caught
        self.assertEqual(m.champion(make_players(2)), 0)

    def test_fixed_length_never_exceeds_max_rounds(self):
        for key, cap in (("single", 1), ("rounds3", 3), ("rounds5", 5), ("first2", 5)):
            m = MatchState(key, list(range(6)))
            for r in range(cap):
                self.assertFalse(m.is_over(), (key, r))
                m.start_round()
                m.record_round(r % 6 if r % 2 == 0 else None)  # spread wins + draws
            self.assertTrue(m.is_over(), key)
            self.assertEqual(m.round_number, cap)

    def test_first_to_two(self):
        m = MatchState("first2", [0, 1, 2])
        for w in (0, 1, 2):
            m.start_round(); m.record_round(w)
        self.assertFalse(m.is_over())
        m.start_round(); m.record_round(1)
        self.assertTrue(m.is_over())
        self.assertEqual(m.champion(make_players(3)), 1)

    def test_tie_on_wins_broken_by_damage_then_kos_then_hits(self):
        players = make_players(3)
        m = MatchState("rounds3", [0, 1, 2])
        for w in (0, 1, 2):
            m.start_round(); m.record_round(w)
        self.assertTrue(m.is_over())
        players[0].damage_dealt, players[1].damage_dealt, players[2].damage_dealt = 90, 140, 140
        players[1].kills, players[2].kills = 2, 3
        self.assertEqual(m.champion(players), 2)
        self.assertEqual(m.decided_by(players), "KOs (3 vs 2)")
        players[2].kills = 2
        players[1].hits = 5
        self.assertEqual(m.champion(players), 1)
        self.assertEqual([p.id for p in m.standings(players)], [1, 2, 0])

    def test_complete_tie_has_no_single_champion(self):
        players = make_players(2)
        m = MatchState("single", [0, 1])
        m.start_round(); m.record_round(None)
        self.assertTrue(m.is_over())
        self.assertIsNone(m.champion(players))

    def test_unknown_format_falls_back(self):
        self.assertEqual(MatchState("best-of-99", [0, 1]).format_key, "rounds3")


class TestArenas(unittest.TestCase):
    def test_all_maps_have_fair_spawns(self):
        for key in MAP_KEYS:
            for seed in range(8):
                arena = build_arena(key, seed)
                for n in (2, 6):
                    spawns = choose_spawns(arena.terrain, n, random.Random(seed))
                    self.assertEqual(len(spawns), n)
                    for i, a in enumerate(spawns):
                        self.assertFalse(arena.terrain.is_solid(*a), msg=key)
                        self.assertTrue(arena.terrain.is_solid(a[0], a[1] - config.PLAYER_RADIUS - 0.05), msg=key)
                        for b in spawns[i + 1:]:
                            self.assertGreater(abs(a[0] - b[0]) + abs(a[1] - b[1]), 2.0)


class TestBots(unittest.TestCase):
    def test_bot_equations_parse(self):
        rng = random.Random(3)
        for family in ("line", "quad", "sine", "cubic", "gauss", "abs", "plateau"):
            for _ in range(20):
                text = build_equation(family, random_params(family, rng.uniform(3, 40), rng.uniform(-10, 10), rng))
                parse_equation(text)

    def test_bot_uses_real_trajectory(self):
        terrain = Terrain(config.WORLD_BOUNDS)
        players = make_players(2, bots=1)
        players[0].x, players[0].y = 12.0, -3.0
        players[1].x, players[1].y = -12.0, 2.0
        for difficulty in config.AI_DIFFICULTIES:
            planner = BotPlanner(players[1], players, terrain, config.WORLD_BOUNDS, difficulty, random.Random(7))
            text, direction = planner.run_to_completion()
            self.assertGreater(planner.evaluated, 0)
            traj = simulate_shot(parse_equation(text), (players[1].x, players[1].y), direction,
                                 players[1].id, players, terrain, config.WORLD_BOUNDS)
            self.assertIsNotNone(compute_impact(traj, players, players[1].id))

    def test_hard_bot_hits_in_open_field(self):
        terrain = Terrain(config.WORLD_BOUNDS)
        players = make_players(3, bots=1)
        players[0].x, players[0].y = 15.0, -5.0
        players[1].x, players[1].y = -18.0, 6.0
        players[2].x, players[2].y = -5.0, 0.0
        planner = BotPlanner(players[2], players, terrain, config.WORLD_BOUNDS, "Hard", random.Random(1))
        text, direction = planner.run_to_completion()
        traj = simulate_shot(parse_equation(text), (players[2].x, players[2].y), direction,
                             players[2].id, players, terrain, config.WORLD_BOUNDS)
        self.assertEqual(traj.end_reason, END_PLAYER)

    def test_hard_bot_in_real_map(self):
        arena = build_arena("chaos", 5)
        players = make_players(4, bots=4)
        for p, (x, y) in zip(players, choose_spawns(arena.terrain, 4, random.Random(5))):
            p.reset_for_round(x, y)
        planner = BotPlanner(players[0], players, arena.terrain, config.WORLD_BOUNDS, "Hard", random.Random(2))
        text, _ = planner.run_to_completion()
        parse_equation(text)


if __name__ == "__main__":
    unittest.main()
