"""Render every main screen to PNG files (headless) for visual review and UX audits.

    python3 tools/screenshots.py [output_dir]          # default: build/screenshots

Uses worst-case content where it matters (6 players with 14-character names).
"""

from __future__ import annotations

import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import warnings  # noqa: E402

warnings.filterwarnings("ignore")

import pygame  # noqa: E402

from game import config  # noqa: E402
from game.engine import App  # noqa: E402
from game.match import MatchConfig, ParticipantConfig  # noqa: E402
from game.settings import Settings  # noqa: E402

LONG_NAMES = ["Wolfgang Maxim", "Bartholomew Q", "Euler", "Gauss", "Noether", "Lovelace"]


def main(out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    app = App(Settings())
    app.settings.save = lambda *a, **k: None
    screen = app.screen

    def settle(scene, seconds=1.0):
        for _ in range(int(seconds * 60)):
            scene.update(1 / 60)

    def save(name, scene=None):
        if scene is not None:
            scene.draw(screen)
        pygame.image.save(screen, os.path.join(out_dir, f"{name}.png"))
        print("saved", name)

    from ui.main_menu import MainMenu
    menu = MainMenu(app)
    settle(menu, 2.0)
    save("01_main_menu", menu)

    from ui.player_setup import PlayerSetupScene
    app.last_config = None
    setup = PlayerSetupScene(app)
    for i in range(4):
        setup._add(i % 2 == 0)
    for row, name in zip(setup.rows, LONG_NAMES):
        row["name"].set_text(name, notify=True)
    setup._build_rows()
    settle(setup, 0.5)
    save("02_match_setup_6_players", setup)

    from modes.battle import BattleScene
    parts = [ParticipantConfig(n, config.PLAYER_COLORS[i][1], is_bot=i >= 2) for i, n in enumerate(LONG_NAMES)]
    battle = BattleScene(app, MatchConfig(parts, map_key="mountain", format="rounds3", turn_timer=45, seed=3))
    app.scene = battle
    while battle.state != "aiming":
        battle.update(1 / 60)
    settle(battle, 2.0)
    battle.bar.set_text("-0.05*x^2 + 1.2*x")
    save("03_battle_aiming", battle)
    battle.bar.set_text("sinx + 2")
    save("04_battle_error_message", battle)
    battle.bar.set_text("0.4*x")
    battle._fire()
    for _ in range(40):
        battle.update(1 / 60)
    save("05_battle_projectile_in_flight", battle)
    for _ in range(600):
        battle.update(1 / 60)
        if battle.state == "resolving" and battle.resolve_t < 0.1:
            break
    save("06_battle_impact", battle)
    battle.help.show()
    battle.draw(screen)
    save("07_help_overlay")
    battle.help.hide()
    battle._pause()
    save("08_pause_timed_match", battle)
    battle.pause_menu.visible = False
    battle.history.toggle()
    save("09_shot_history", battle)
    battle.history.toggle()
    rng = random.Random(2)
    for p in battle.players:
        if p.id != 2:
            p.kill()
    battle.players[0].damage_dealt = 75
    battle._end_round()
    battle.round_overlay.update(1.0)
    save("10_round_over", battle)

    from ui.victory_screen import VictoryScene
    while not battle.match.is_over():  # finish the match: player 2 wins the remaining round(s)
        battle._continue()
        for p in battle.players:
            if p.id != 2:
                p.kill()
        battle._end_round()
    for p in battle.players:
        p.shots, p.hits = rng.randint(8, 20), rng.randint(2, 8)
    victory = VictoryScene(app, battle.players, battle.match, battle.config)
    settle(victory, 1.5)
    save("11_victory", victory)

    from ui.settings_menu import SettingsScene
    settings = SettingsScene(app)
    settle(settings, 0.5)
    save("12_settings", settings)

    from ui.how_to_play import HowToPlayScene
    howto = HowToPlayScene(app)
    for page in range(5):
        howto._set_page(page)
        settle(howto, 1.0)
        save(f"13_how_to_play_{page + 1}", howto)

    from modes.practice import PracticeScene
    practice = PracticeScene(app)
    settle(practice, 0.5)
    save("14_practice", practice)
    pygame.quit()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "screenshots"))
