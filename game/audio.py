"""Procedurally synthesised sound effects and background music.

All audio is generated at start-up from simple oscillators and noise, so the
game ships with no audio files. Every call is guarded: if the system has no
audio device the game simply runs silently.
"""

from __future__ import annotations

import math
import random
import threading
import time
from array import array

import pygame

from . import web

_TABLE_SIZE = 4096
_SINE = [math.sin(math.tau * i / _TABLE_SIZE) for i in range(_TABLE_SIZE)]


class Audio:
    def __init__(self, settings):
        self.settings = settings
        self.ok = False
        self.sounds: dict = {}
        self.music = None
        self.music_channel = None
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 2, 512)
            init = pygame.mixer.get_init()
            if not init:
                return
            self.freq, size, self.channels = init
            if size not in (-16, 16, 32):
                return
            self.float_samples = size == 32
            pygame.mixer.set_num_channels(16)
            pygame.mixer.set_reserved(1)
            self.music_channel = pygame.mixer.Channel(0)
            t0 = time.perf_counter()
            self._build_effects()
            self.ok = True
            web.log(f"[audio] mixer={init} effects built in {time.perf_counter() - t0:.2f}s")
        except Exception as exc:
            self.ok = False
            web.error(f"[audio] disabled: {exc!r}")
            return
        self._music_steps = None
        try:
            threading.Thread(target=self._build_music, daemon=True).start()
        except RuntimeError:
            # No threads (browser/WebAssembly): build the loop a slice at a time from pump().
            self._music_steps = self._music_generator()

    def pump(self, budget: float = 0.004) -> None:
        """Advance incremental music synthesis (browser builds only)."""
        if self._music_steps is None:
            return
        deadline = time.perf_counter() + budget
        try:
            while time.perf_counter() < deadline:
                next(self._music_steps)
        except StopIteration:
            self._music_steps = None
        except Exception:
            self._music_steps = None
            self.music = None

    # --- synthesis ----------------------------------------------------------------
    def _to_sound(self, samples: list):
        for _ in self._to_sound_steps(samples):
            pass
        return self._built_sound

    def _to_sound_steps(self, samples: list, chunk: int = 4096):
        """Convert float samples to a mixer Sound, yielding between chunks (stored in ``_built_sound``)."""
        ch = self.channels
        if self.float_samples:
            arr = array("f")
            convert = lambda v: max(-1.0, min(1.0, v))  # noqa: E731
        else:
            arr = array("h")
            convert = lambda v: int(max(-1.0, min(1.0, v)) * 32000)  # noqa: E731
        for start in range(0, len(samples), chunk):
            for v in samples[start:start + chunk]:
                arr.extend((convert(v),) * ch)
            yield
        self._built_sound = pygame.mixer.Sound(buffer=arr.tobytes())

    def _synth(self, duration: float, fn) -> list:
        n = int(duration * self.freq)
        sr = self.freq
        return [fn(i / sr, i / n) for i in range(n)]

    def _build_effects(self) -> None:
        rng = random.Random(7)
        sin, tau, exp = math.sin, math.tau, math.exp

        def noise():
            return rng.uniform(-1.0, 1.0)

        def click(t, k):
            return 0.35 * sin(tau * 900 * t) * exp(-t * 60)

        def hover(t, k):
            return 0.12 * sin(tau * 1400 * t) * exp(-t * 90)

        def typing(t, k):
            return 0.12 * noise() * exp(-t * 300)

        def fire(t, k):
            f = 260 + 900 * k
            return (0.35 * sin(tau * f * t) + 0.15 * sin(tau * f * 2.01 * t) + 0.1 * noise()) * exp(-t * 7)

        lp = [0.0]

        def explode(t, k):
            lp[0] += (noise() - lp[0]) * 0.18
            return (0.9 * lp[0] + 0.5 * sin(tau * (70 - 30 * k) * t)) * exp(-t * 5.5)

        def hit(t, k):
            return (0.6 * sin(tau * (180 - 120 * k) * t) + 0.25 * noise() * exp(-t * 30)) * exp(-t * 7)

        def turn(t, k):
            f = 660 if t < 0.09 else 990
            return 0.22 * sin(tau * f * t) * exp(-((t % 0.09) * 18))

        def error(t, k):
            return 0.2 * (1.0 if sin(tau * 140 * t) > 0 else -1.0) * (1 - k)

        def elim(t, k):
            f = 700 * (1 - k) + 90
            return (0.3 * sin(tau * f * t) + 0.18 * noise() * k) * (1 - k)

        notes = (523.25, 659.25, 783.99, 1046.5)

        def victory(t, k):
            idx = min(3, int(t / 0.16))
            local = t - idx * 0.16
            decay = exp(-local * (3 if idx == 3 else 9))
            f = notes[idx]
            return 0.28 * (sin(tau * f * t) + 0.3 * sin(tau * f * 2 * t)) * decay

        def tick(t, k):
            return 0.25 * sin(tau * 1800 * t) * exp(-t * 120)

        specs = {
            "click": (0.08, click), "hover": (0.04, hover), "type": (0.03, typing), "fire": (0.4, fire),
            "explode": (0.7, explode), "hit": (0.45, hit), "turn": (0.22, turn), "error": (0.16, error),
            "eliminate": (0.9, elim), "victory": (1.3, victory), "tick": (0.05, tick),
        }
        for name, (dur, fn) in specs.items():
            self.sounds[name] = self._to_sound(self._synth(dur, fn))

    def _build_music(self) -> None:
        try:
            for _ in self._music_generator():
                pass
        except Exception:
            self.music = None

    def _music_generator(self):
        """Calm 16-second synth loop (Am - F - C - G) built with a wavetable; yields between slices."""
        if True:
            sr = self.freq
            bar = 4.0
            chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (130.81, 196.0, 261.63), (196.0, 246.94, 293.66)]
            n = int(bar * 4 * sr)
            out = [0.0] * n
            table = _SINE
            size = _TABLE_SIZE
            for ci, chord in enumerate(chords):
                start = int(ci * bar * sr)
                length = int(bar * sr)
                incs = [f * size / sr for f in chord]
                bass_inc = chord[0] / 2 * size / sr
                arp = [chord[0] * 2, chord[1] * 2, chord[2] * 2, chord[1] * 2]
                phases = [0.0, 0.0, 0.0]
                bp = 0.0
                ap = 0.0
                step = length // 16
                for i in range(length):
                    k = i / length
                    env = min(1.0, k * 6) * min(1.0, (1 - k) * 6)
                    v = 0.0
                    for j in range(3):
                        phases[j] = (phases[j] + incs[j]) % size
                        v += table[int(phases[j])]
                    bp = (bp + bass_inc) % size
                    note = arp[(i // step) % 4]
                    ap = (ap + note * size / sr) % size
                    local = (i % step) / sr
                    pluck = table[int(ap)] * math.exp(-local * 9) * 0.5
                    out[start + i] = (v * 0.07 * env + table[int(bp)] * 0.12 * env + pluck * 0.18)
                    if i % 2048 == 0:
                        yield
            yield from self._to_sound_steps(out)  # converting 16 s of audio at once froze the browser ~0.5 s
            self.music = self._built_sound
            self.update_volumes()
            self.music_channel.play(self.music, loops=-1)
            web.log("[audio] music loop ready and playing")

    # --- playback -----------------------------------------------------------------
    def play(self, name: str) -> None:
        if not self.ok:
            return
        snd = self.sounds.get(name)
        if snd is None:
            return
        try:
            vol = self.settings.master_volume * self.settings.sfx_volume
            if vol <= 0:
                return
            snd.set_volume(vol)
            snd.play()
        except Exception:
            pass

    def update_volumes(self) -> None:
        if not self.ok or self.music_channel is None:
            return
        try:
            self.music_channel.set_volume(self.settings.master_volume * self.settings.music_volume)
        except Exception:
            pass
