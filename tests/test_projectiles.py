import math
import unittest

from game import config
from game.collision import compute_impact, simulate_shot
from game.math_engine import (END_LIMIT, END_OUT, END_PLAYER, END_TERRAIN, END_UNDEFINED,
                              DomainError, trace)
from game.math_parser import parse_equation
from game.player import Player
from game.projectile import ProjectileAnimation
from game.terrain import DIRT, ROCK, Terrain

BOUNDS = config.WORLD_BOUNDS


def eq(text):
    return parse_equation(text)


class TestTrace(unittest.TestCase):
    def test_starts_at_shooter_and_is_anchored(self):
        traj = trace(eq("x^2/10 + 5"), (-10.0, 2.0), 1, BOUNDS)
        self.assertEqual(traj.points[0], (-10.0, 2.0))
        x, y = traj.points[1]
        self.assertAlmostEqual(y - 2.0, (x + 10.0) ** 2 / 10, places=6)

    def test_follows_function_exactly(self):
        f = eq("3*sin(x)")
        traj = trace(f, (-25.0, 0.0), 1, BOUNDS)
        for x, y in traj.points[1:-1]:
            self.assertAlmostEqual(y, 3 * math.sin(x + 25.0), places=6)

    def test_left_direction_mirrors(self):
        right = trace(eq("0.5*x"), (0.0, 0.0), 1, BOUNDS)
        left = trace(eq("0.5*x"), (0.0, 0.0), -1, BOUNDS)
        for (rx, ry), (lx, ly) in zip(right.points[:50], left.points[:50]):
            self.assertAlmostEqual(rx, -lx, places=9)
            self.assertAlmostEqual(ry, ly, places=9)

    def test_leaves_bounds(self):
        traj = trace(eq("0"), (0.0, 0.0), 1, BOUNDS)
        self.assertEqual(traj.end_reason, END_OUT)
        self.assertAlmostEqual(traj.end_point[0], BOUNDS[2], delta=0.1)
        steep = trace(eq("exp(x)"), (0.0, 0.0), 1, BOUNDS)
        self.assertEqual(steep.end_reason, END_OUT)

    def test_segments_are_short(self):
        traj = trace(eq("x^3"), (-20.0, -10.0), 1, BOUNDS)
        for (x0, y0), (x1, y1) in zip(traj.points, traj.points[1:]):
            self.assertLessEqual(math.hypot(x1 - x0, y1 - y0), config.TRACE_MAX_SEGMENT + 1e-9)

    def test_undefined_region_stops(self):
        traj = trace(eq("sqrt(4 - x)"), (0.0, 0.0), 1, BOUNDS)
        self.assertEqual(traj.end_reason, END_UNDEFINED)
        self.assertAlmostEqual(traj.end_point[0], 4.0, delta=0.05)

    def test_asymptote_is_handled(self):
        traj = trace(eq("1/(x - 5)"), (0.0, 0.0), 1, BOUNDS)
        self.assertIn(traj.end_reason, (END_OUT, END_UNDEFINED))
        self.assertLess(traj.end_point[0], 5.0)

    def test_log_starts_with_offset(self):
        traj = trace(eq("log(x)"), (0.0, 0.0), 1, BOUNDS)
        self.assertGreater(traj.start_t, 0.0)
        self.assertEqual(traj.points[0], (0.0, 0.0))

    def test_fully_undefined_raises(self):
        with self.assertRaises(DomainError):
            trace(eq("sqrt(-1 - x)"), (0.0, 0.0), 1, BOUNDS)

    def test_wild_oscillation_terminates(self):
        traj = trace(eq("100*sin(1000*x)"), (0.0, 0.0), 1, BOUNDS)
        self.assertIn(traj.end_reason, (END_OUT, END_LIMIT, END_UNDEFINED))
        self.assertLessEqual(len(traj.points), config.TRACE_MAX_POINTS)


class TestCollisions(unittest.TestCase):
    def setUp(self):
        self.terrain = Terrain(BOUNDS)
        self.shooter = Player(0, "A", (255, 0, 0), x=-10.0, y=0.0)
        self.target = Player(1, "B", (0, 0, 255), x=10.0, y=0.0)
        self.players = [self.shooter, self.target]

    def test_direct_hit(self):
        traj = simulate_shot(eq("0"), (-10.0, 0.0), 1, 0, self.players, self.terrain, BOUNDS)
        self.assertEqual(traj.end_reason, END_PLAYER)
        self.assertEqual(traj.hit_player, 1)
        impact = compute_impact(traj, self.players, 0)
        self.assertEqual(impact.damage[1], config.DIRECT_HIT_DAMAGE)

    def test_shooter_does_not_hit_self(self):
        traj = simulate_shot(eq("0"), (-10.0, 0.0), -1, 0, self.players, self.terrain, BOUNDS)
        self.assertEqual(traj.end_reason, END_OUT)

    def test_thin_wall_blocks_steep_shot(self):
        # One cell thick wall; a steep curve must not tunnel through it.
        self.terrain.fill_rect(0.0, -15.0, 0.25, 15.0, ROCK)
        for text in ("0", "x^3", "8*sin(x)", "0.3*x^2", "-x^2"):
            traj = simulate_shot(eq(text), (-10.0, 0.0), 1, 0, self.players, self.terrain, BOUNDS)
            if traj.end_reason == END_OUT and traj.end_point[0] < 0:
                continue  # left the arena before reaching the wall
            self.assertEqual(traj.end_reason, END_TERRAIN, msg=text)
            self.assertLess(traj.end_point[0], 0.3, msg=text)

    def test_terrain_destruction(self):
        self.terrain.fill_rect(-2.0, -5.0, 2.0, 5.0, DIRT)
        before = self.terrain.count(DIRT)
        traj = simulate_shot(eq("0"), (-10.0, 0.0), 1, 0, self.players, self.terrain, BOUNDS)
        self.assertEqual(traj.end_reason, END_TERRAIN)
        removed = self.terrain.carve_circle(*traj.end_point, config.CRATER_RADIUS)
        self.assertTrue(removed)
        self.assertLess(self.terrain.count(DIRT), before)
        self.assertIsNotNone(self.terrain.consume_dirty())
        # Rock is indestructible.
        self.terrain.fill_rect(5.0, -5.0, 6.0, 5.0, ROCK)
        rock = self.terrain.count(ROCK)
        self.terrain.carve_circle(5.5, 0.0, 2.0)
        self.assertEqual(self.terrain.count(ROCK), rock)

    def test_splash_damage(self):
        self.terrain.fill_rect(9.0, -15.0, 9.5, 15.0, DIRT)
        self.target.x = 10.3
        traj = simulate_shot(eq("0"), (-10.0, 0.0), 1, 0, self.players, self.terrain, BOUNDS)
        self.assertEqual(traj.end_reason, END_TERRAIN)
        impact = compute_impact(traj, self.players, 0)
        self.assertEqual(impact.damage.get(1), config.SPLASH_DAMAGE)

    def test_preview_matches_fired_shot(self):
        a = simulate_shot(eq("0.2*x^2 - 3*x"), (-10.0, 0.0), 1, 0, self.players, self.terrain, BOUNDS)
        b = simulate_shot(eq("0.2*x^2 - 3*x"), (-10.0, 0.0), 1, 0, self.players, self.terrain, BOUNDS)
        self.assertEqual(a.points, b.points)
        self.assertEqual(a.end_reason, b.end_reason)


class TestPlayerPhysics(unittest.TestCase):
    def test_falls_when_ground_removed_and_dies_off_map(self):
        t = Terrain(BOUNDS)
        t.fill_rect(-5.0, -2.0, 5.0, 0.0, DIRT)
        p = Player(0, "A", (1, 1, 1), x=0.0, y=config.PLAYER_RADIUS)
        p.update(0.016, t)
        self.assertFalse(p.falling)
        t.carve_circle(0.0, -1.0, 3.0)
        events = [p.update(0.016, t) for _ in range(600)]
        self.assertIn("fell_out", events)
        self.assertFalse(p.alive)

    def test_lands_on_lower_ground(self):
        t = Terrain(BOUNDS)
        t.fill_rect(-5.0, -10.0, 5.0, -8.0, ROCK)
        p = Player(0, "A", (1, 1, 1), x=0.0, y=5.0)
        for _ in range(300):
            p.update(0.016, t)
        self.assertTrue(p.alive)
        self.assertAlmostEqual(p.y, -8.0 + config.PLAYER_RADIUS, places=6)


class TestProjectileAnimation(unittest.TestCase):
    def test_reaches_end(self):
        traj = trace(eq("0.1*x"), (0.0, 0.0), 1, BOUNDS)
        anim = ProjectileAnimation(traj)
        for _ in range(1000):
            anim.update(1 / 60)
            if anim.done:
                break
        self.assertTrue(anim.done)
        self.assertEqual(anim.position, traj.end_point)
        self.assertLessEqual(traj.length / anim.speed, config.MAX_FLIGHT_TIME + 1e-6)


if __name__ == "__main__":
    unittest.main()
