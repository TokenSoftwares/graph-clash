"""Release packaging: licences, notices and version metadata are present and consistent."""

import os
import re
import unittest

from game import config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class TestReleaseFiles(unittest.TestCase):
    def test_licences_ship_inside_assets(self):
        # assets/ is what both the desktop and the browser builds package
        lgpl = read("assets", "licenses", "LGPL-2.1.txt")
        self.assertIn("GNU LESSER GENERAL PUBLIC LICENSE", lgpl)
        self.assertIn("Version 2.1, February 1999", lgpl)
        self.assertIn("END OF TERMS AND CONDITIONS", lgpl)
        self.assertIn("Token Softwares", read("assets", "licenses", "GRAPH_CLASH_LICENSE.txt"))
        for font_licence in ("OFL-Inter.txt", "OFL-JetBrainsMono.txt"):
            self.assertIn("SIL Open Font License", read("assets", "fonts", font_licence))

    def test_notices_cover_every_bundled_font_and_library(self):
        notices = read("assets", "licenses", "THIRD_PARTY_NOTICES.txt")
        for name in ("Inter", "JetBrains Mono", "pygame", "pygame-ce", "SDL", "FreeType", "Python", "pygbag"):
            self.assertIn(name, notices)
        fonts = [f for f in os.listdir(os.path.join(ROOT, "assets", "fonts")) if f.endswith(".ttf")]
        self.assertTrue(fonts)
        for f in fonts:
            family = "JetBrains Mono" if f.startswith("JetBrains") else "Inter"
            self.assertIn(family, notices, f)

    def test_version_is_consistent(self):
        self.assertRegex(config.VERSION, r"^\d+\.\d+\.\d+$")
        changelog = read("CHANGELOG.md")
        self.assertIn(f"## {config.VERSION}", changelog)
        self.assertIn("Token Softwares", read("CREDITS.md"))

    def test_web_build_script_ships_assets_but_not_dev_files(self):
        script = read("tools", "build_web.sh")
        staged = re.search(r"for pkg in ([^;]+);", script).group(1).split()
        self.assertIn("assets", staged)
        for dev in ("tests", "tools", "docs", "build"):
            self.assertNotIn(dev, staged)


if __name__ == "__main__":
    unittest.main()
