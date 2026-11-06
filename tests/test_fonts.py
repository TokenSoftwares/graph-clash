"""Bundled fonts, glyph coverage and text-cache behaviour."""

import glob
import os
import unittest

from tests.test_release import get_app  # headless SDL setup

import pygame  # noqa: E402

from gfx import draw, theme  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def game_text_characters() -> str:
    chars = set()
    for path in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True):
        rel = os.path.relpath(path, ROOT)
        if rel.startswith(("tests", "tools", "build")):
            continue
        with open(path, encoding="utf-8") as fh:
            chars.update(ch for ch in fh.read() if ord(ch) > 126)
    return "".join(sorted(chars))


class TestBundledFonts(unittest.TestCase):
    def setUp(self):
        get_app()

    def test_font_files_and_licenses_are_bundled(self):
        for name in theme.FONT_FILES.values():
            self.assertTrue(os.path.isfile(theme.asset_path("fonts", name)), name)
        for lic in ("OFL-Inter.txt", "OFL-JetBrainsMono.txt"):
            with open(theme.asset_path("fonts", lic), encoding="utf-8") as fh:
                self.assertIn("SIL Open Font License", fh.read())

    def test_fonts_load_from_bundle_not_system(self):
        theme._fonts.clear()
        with unittest.mock.patch.object(pygame.font, "SysFont", side_effect=AssertionError("system font used")):
            for (bold, mono) in theme.FONT_FILES:
                theme.font(17, bold, mono)

    def test_every_character_the_game_draws_has_a_glyph(self):
        chars = game_text_characters()
        self.assertIn("∫", chars)
        for (bold, mono) in theme.FONT_FILES:
            f = theme.font(20, bold, mono)
            missing = [c for c, m in zip(chars, f.metrics(chars)) if m is None]
            self.assertEqual(missing, [], f"bold={bold} mono={mono}")

    def test_undrawable_characters_become_question_marks(self):
        f = theme.font(16)
        self.assertEqual(theme.drawable("Kim 😀", f), "Kim ?")
        self.assertEqual(theme.drawable("π · x² → ∫", f), "π · x² → ∫")  # supported symbols are kept
        draw.render_text("名前 😀", 16, (255, 255, 255))  # must not raise

    def test_title_and_glow_caches_are_bounded(self):
        for i in range(draw._TITLE_CACHE_MAX + 20):
            draw.glow_title(f"T{i}", 20, (255, 255, 255), (10, 200, 255))
        self.assertLessEqual(len(draw._title_cache), draw._TITLE_CACHE_MAX)
        for i in range(draw._GLOW_CACHE_MAX + 50):
            draw.glow_sprite((i % 256, (i * 7) % 256, 100), 3 + i % 20)
        self.assertLessEqual(len(draw._glow_cache), draw._GLOW_CACHE_MAX)

    def test_warmup_queue_runs_in_slices(self):
        ran = []
        for i in range(5):
            draw.queue_warmup(lambda i=i: ran.append(i))
        draw.queue_warmup(lambda: 1 / 0)  # a failing job must not break the frame
        draw.run_warmup(budget=1.0)
        self.assertEqual(ran, list(range(5)))
        self.assertEqual(len(draw._warmup), 0)


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()


class TestFontFallback(unittest.TestCase):
    def test_any_font_loading_error_falls_back(self):
        get_app()
        real_font = pygame.font.Font
        calls = []

        def flaky(path, size):  # simulates the browser build's "can't access resource on platform"
            calls.append(path)
            if path is not None:
                raise RuntimeError("can't access resource on platform")
            return real_font(None, size)

        theme._fonts.clear()
        with unittest.mock.patch.object(pygame.font, "Font", side_effect=flaky), \
                unittest.mock.patch.object(pygame.font, "SysFont", side_effect=RuntimeError("no system fonts")):
            f = theme.font(23)
        self.assertIsNotNone(f)
        self.assertIsNone(calls[-1])
        theme._fonts.clear()
