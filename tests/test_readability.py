"""Readability fixes approved for 1.0: faint-text contrast, colour-blind-safer defaults, shared-victory crown."""

import itertools
import unittest

from tests.test_release import get_app  # headless SDL setup

from game import config  # noqa: E402
from gfx import theme  # noqa: E402

CVD = {"protanopia": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
       "deuteranopia": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
       "tritanopia": [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]]}


def lin(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def contrast(a, b):
    la, lb = (0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]) for c in (a, b))
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def lab(l):
    r, g, b = l
    x, y, z = 0.4124 * r + 0.3576 * g + 0.1805 * b, 0.2126 * r + 0.7152 * g + 0.0722 * b, 0.0193 * r + 0.1192 * g + 0.9505 * b
    f = lambda t: t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116  # noqa: E731
    fx, fy, fz = f(x / 0.95047), f(y), f(z / 1.08883)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def seen(rgb, m):
    v = [lin(c) for c in rgb]
    return lab(v if m is None else [max(0, min(1, sum(m[i][j] * v[j] for j in range(3)))) for i in range(3)])


def worst_pair(colours):
    return min(sum((p - q) ** 2 for p, q in zip(seen(a, m), seen(b, m))) ** 0.5
               for m in [None, *CVD.values()] for a, b in itertools.combinations(colours, 2))


class TestReadability(unittest.TestCase):
    def test_faint_text_meets_wcag_aa_everywhere(self):
        panel = tuple(round(f * 235 / 255 + b * 20 / 255) for f, b in zip(theme.PANEL, theme.BG_TOP))
        for bg in (theme.BG_TOP, theme.BG_BOTTOM, panel, theme.PANEL_LIGHT, theme.ARENA_BG_TOP):
            self.assertGreaterEqual(contrast(theme.TEXT_FAINT, bg), 4.45, bg)

    def test_default_colour_order_is_colour_blind_safer(self):
        defaults = [c for _, c in config.PLAYER_COLORS]
        # worst-case CIELAB difference across normal + 3 colour-vision types, for 2..6 players
        thresholds = {2: 60, 3: 25, 4: 20, 5: 12, 6: 10}
        for n, minimum in thresholds.items():
            self.assertGreaterEqual(worst_pair(defaults[:n]), minimum, f"{n} players")
        self.assertEqual(len({c for c in defaults}), 8)  # still all 8 colours available

    def test_player_colours_still_readable_on_arena(self):
        for name, c in config.PLAYER_COLORS:
            self.assertGreaterEqual(contrast(c, theme.ARENA_BG_TOP), 4.5, name)

    def test_no_crown_on_shared_victory(self):
        app = get_app()
        from game.match import MatchConfig
        from game.turn_manager import MatchState
        from ui.victory_screen import VictoryScene
        from game.player import Player
        players = [Player(i, f"P{i}", c) for i, (_, c) in enumerate(config.PLAYER_COLORS[:2])]
        tie = MatchState("single", [0, 1])
        tie.start_round()
        tie.record_round(None)
        v = VictoryScene(app, players, tie, MatchConfig.default())
        self.assertIsNone(v.winner)
        self.assertFalse(v.shows_crown)
        v.draw(app.screen)
        win = MatchState("single", [0, 1])
        win.start_round()
        win.record_round(1)
        v = VictoryScene(app, players, win, MatchConfig.default())
        self.assertTrue(v.shows_crown)
        v.draw(app.screen)


if __name__ == "__main__":
    unittest.main()
