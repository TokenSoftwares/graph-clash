"""Interactive listening test for Graph Clash audio (speakers and headphones).

    python3 tools/audio_listen.py

Opens a small window. Keys:
  1-9, 0, V   play one effect (list on screen)
  M           music on/off
  O           overlapping combat burst (explosion + hit + 2 eliminations)
  C           full combat mix: music + a scripted turn (typing, fire, hit, elimination) - repeats
  U           interface burst (hover/click/typing)
  A           switch OLD (release-audit, before the fix) / NEW audio  - for A/B comparison
  R           switch mixer: 48000 Hz / 1024 (new default) <-> 22050 Hz / 512 (old)
  L           loud mode on/off (all volumes 100%, the worst case for clipping)
  + / -       master volume
  Esc         quit
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import warnings  # noqa: E402

warnings.filterwarnings("ignore")

import pygame  # noqa: E402

from game import audio as new_audio  # noqa: E402
from game.settings import Settings  # noqa: E402

EFFECT_KEYS = [("1", "click"), ("2", "hover"), ("3", "type"), ("4", "tick"), ("5", "error"), ("6", "fire"),
               ("7", "explode"), ("8", "hit"), ("9", "turn"), ("0", "eliminate"), ("v", "victory")]
MIXERS = [(48000, 1024), (22050, 512)]


def load_old_audio():
    """The pre-fix audio module, straight from git (branch release-audit)."""
    try:
        src = subprocess.run(["git", "-C", ROOT, "show", "release-audit:game/audio.py"], capture_output=True,
                             text=True, check=True).stdout
    except Exception:
        return None
    path = os.path.join(tempfile.mkdtemp(), "audio_old.py")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src)
    spec = importlib.util.spec_from_file_location("audio_old", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Bench:
    def __init__(self):
        self.old_mod = load_old_audio()
        self.use_old = False
        self.mixer_index = 0
        self.loud = False
        self.settings = Settings()
        self.audio = None
        self.music_on = True
        self.script = []      # [(time, action)] for combat-mix playback
        self.combat = False
        self.rebuild()

    def rebuild(self):
        pygame.mixer.quit()
        freq, buf = MIXERS[self.mixer_index]
        pygame.mixer.pre_init(freq, -16, 2, buf)
        pygame.mixer.init()
        mod = self.old_mod if (self.use_old and self.old_mod) else new_audio
        self.apply_volumes()
        t0 = time.perf_counter()
        self.audio = mod.Audio(self.settings)
        self.build_time = time.perf_counter() - t0
        self.music_started = False

    def apply_volumes(self):
        s = self.settings
        if self.loud:
            s.master_volume = s.sfx_volume = s.music_volume = 1.0
        else:
            defaults = Settings()
            s.sfx_volume, s.music_volume = defaults.sfx_volume, defaults.music_volume
        if self.audio:
            self.audio.update_volumes()

    def play(self, name):
        self.audio.play(name)

    def schedule(self, items):
        now = time.perf_counter()
        self.script += [(now + dt, name) for dt, name in items]

    def combat_turn(self):
        typing = [(0.6 + i / 26, "type") for i in range(14)]
        self.schedule([(0.0, "turn")] + typing + [(1.4, "fire"), (2.6, "hit"), (2.62, "eliminate"),
                                                  (3.6, "turn"), (4.4, "fire"), (5.4, "explode")])

    def update(self):
        a = self.audio
        if hasattr(a, "pump"):
            a.pump()
        if a.music is not None and a.music_channel is not None:
            playing = a.music_channel.get_busy()
            if not self.music_on and playing:
                a.music_channel.pause()
            elif self.music_on:
                a.music_channel.unpause()
        now = time.perf_counter()
        due = [x for x in self.script if x[0] <= now]
        self.script = [x for x in self.script if x[0] > now]
        for _, name in due:
            self.play(name)
        if self.combat and not self.script:
            self.combat_turn()


def main():
    pygame.init()
    screen = pygame.display.set_mode((900, 560))
    pygame.display.set_caption("Graph Clash - audio listening test")
    from gfx import draw, theme
    bench = Bench()
    clock = pygame.time.Clock()
    running = True
    while running:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                ch = e.unicode.lower()
                if e.key == pygame.K_ESCAPE:
                    running = False
                elif ch in dict(EFFECT_KEYS):
                    bench.play(dict(EFFECT_KEYS)[ch])
                elif ch == "m":
                    bench.music_on = not bench.music_on
                elif ch == "o":
                    bench.schedule([(0, "explode"), (0, "hit"), (0.02, "eliminate"), (0.03, "eliminate")])
                elif ch == "c":
                    bench.combat = not bench.combat
                    bench.script = []
                elif ch == "u":
                    bench.schedule([(i * 0.04, "hover") for i in range(10)] + [(i * 0.09, "click") for i in range(5)]
                                   + [(0.5 + i / 26, "type") for i in range(26)])
                elif ch == "a":
                    bench.use_old = not bench.use_old and bench.old_mod is not None
                    bench.rebuild()
                elif ch == "r":
                    bench.mixer_index = (bench.mixer_index + 1) % len(MIXERS)
                    bench.rebuild()
                elif ch == "l":
                    bench.loud = not bench.loud
                    bench.apply_volumes()
                elif ch in ("+", "="):
                    bench.settings.master_volume = min(1.0, bench.settings.master_volume + 0.1)
                    bench.audio.update_volumes()
                elif ch == "-":
                    bench.settings.master_volume = max(0.0, bench.settings.master_volume - 0.1)
                    bench.audio.update_volumes()
        bench.update()
        screen.fill(theme.BG_TOP)
        s = bench.settings
        freq, buf = MIXERS[bench.mixer_index]
        actual = pygame.mixer.get_init()
        head = f"Audio: {'OLD (before fix)' if bench.use_old else 'NEW (fixed)'}   Mixer: {freq} Hz / {buf} (actual {actual})"
        draw.draw_text(screen, head, (24, 20), 18, theme.YELLOW if bench.use_old else theme.GREEN, bold=True)
        draw.draw_text(screen, f"master {s.master_volume:.0%}  sfx {s.sfx_volume:.0%}  music {s.music_volume:.0%}"
                       f"   loud mode {'ON' if bench.loud else 'off'}   music {'on' if bench.music_on else 'off'}"
                       f"   combat loop {'ON' if bench.combat else 'off'}   built in {bench.build_time:.2f}s",
                       (24, 52), 14, theme.TEXT_DIM)
        y = 100
        for key, name in EFFECT_KEYS:
            draw.draw_text(screen, f"{key.upper()}   {name}", (40, y), 16, theme.TEXT)
            y += 30
        help_lines = ["M  music on/off", "O  overlapping combat burst", "C  combat mix loop (music + full turn)",
                      "U  interface burst", "A  OLD / NEW audio (A/B)", "R  48 kHz / 22 kHz mixer",
                      "L  loud mode (all volumes 100%)", "+ / -  master volume", "Esc  quit"]
        for i, line in enumerate(help_lines):
            draw.draw_text(screen, line, (380, 100 + i * 32), 16, theme.TEXT)
        pygame.display.flip()
        clock.tick(60)
    if hasattr(bench.audio, "shutdown"):
        bench.audio.shutdown()
    pygame.quit()


if __name__ == "__main__":
    main()
