"""Procedurally synthesised sound effects and background music.

All audio is generated at start-up, so the game ships with no audio files. Every
call is guarded: if the system has no audio device the game simply runs silently.

Audio quality rules (see docs/AUDIO_DIAGNOSTICS.md for the measurements behind them):

* Gain staging: each sound is rendered, then normalised to a fixed peak target
  (combat about -6 dBFS, interface -12 to -20 dBFS). Nothing relies on hard clamping.
* Every sound has a short raised-cosine attack and a release fade to exactly zero,
  so no sound starts or stops with a click.
* A mix budget limits how loud overlapping effects can get: before a sound starts,
  the expected peak of everything already playing (from each sound's envelope) is
  checked, and the new sound's channel volume is reduced so the sum stays under
  -1 dBFS. Duplicate combat sounds started within 60 ms are merged, and interface
  sounds are rate-limited.
* Music: chords crossfade instead of dipping to silence, plucked notes have an
  attack and release, and all oscillators complete whole cycles over the 16 s loop,
  so the loop seam is continuous.
* The mixer runs at the device's usual rate (48 kHz) so SDL doesn't resample. The
  browser build uses a larger buffer because its audio callback shares the game's
  thread.
* The music is synthesised off the main thread (desktop) or in small per-frame
  slices (browser, no threads). Only the main thread touches the mixer.
"""

from __future__ import annotations

import math
import random
import sys
import threading
import time
from array import array

import pygame

from . import web

IS_WEB = sys.platform == "emscripten"
MIXER_FREQ = 48000          # most Mac/Windows outputs run at 48 kHz -> no resampling
DESKTOP_BUFFER = 1024       # 21 ms at 48 kHz: SDL's own audio thread, independent of frame times
WEB_BUFFER = 4096           # 85 ms: the browser's audio callback shares the game's thread
MIX_LIMIT = 0.89                         # -1 dBFS ceiling for the estimated sum of all playing audio
ENV_STEP = 0.01                          # envelope resolution used by the mix budget (seconds)

_TABLE_SIZE = 4096
_SINE = [math.sin(math.tau * i / _TABLE_SIZE) for i in range(_TABLE_SIZE)]

# name -> (duration s, peak target, kind). Combat sounds are the loud ones; UI sounds stay subtle.
SOUND_SPECS = {
    "click": (0.07, 0.22, "ui"), "hover": (0.045, 0.10, "ui"), "type": (0.03, 0.09, "ui"),
    "tick": (0.06, 0.20, "ui"), "error": (0.18, 0.24, "ui"),
    "fire": (0.45, 0.45, "combat"), "explode": (0.8, 0.50, "combat"), "hit": (0.5, 0.50, "combat"),
    "turn": (0.27, 0.26, "combat"), "eliminate": (0.95, 0.45, "combat"), "victory": (1.45, 0.40, "combat"),
}
UI_MIN_INTERVAL = {"hover": 0.05, "click": 0.03, "type": 0.035, "tick": 0.15, "error": 0.12}
DUPLICATE_WINDOW = 0.06


def mixer_config(web: bool = IS_WEB) -> tuple:
    """Arguments for pygame.mixer.pre_init(): must be called before pygame.init()."""
    return (MIXER_FREQ, -16, 2, WEB_BUFFER if web else DESKTOP_BUFFER)


def _raised_cosine(x: float) -> float:
    return 0.5 - 0.5 * math.cos(math.pi * min(1.0, max(0.0, x)))


def shape(samples: list, sr: int, peak: float, attack: float = 0.003, release: float = 0.02) -> list:
    """Apply a click-free attack/release and normalise to ``peak``."""
    n = len(samples)
    na, nr = max(1, int(attack * sr)), max(1, int(release * sr))
    for i in range(min(na, n)):
        samples[i] *= _raised_cosine(i / na)
    for i in range(min(nr, n)):
        samples[n - 1 - i] *= _raised_cosine(i / nr)
    if n:
        samples[-1] = 0.0
    top = max((abs(v) for v in samples), default=0.0)
    if top > 0:
        k = peak / top
        samples = [v * k for v in samples]
    return samples


def envelope(samples: list, sr: int, step: float = ENV_STEP) -> list:
    """Peak level per ``step`` seconds (used to predict how loud overlapping sounds get)."""
    w = max(1, int(step * sr))
    return [max(abs(v) for v in samples[i:i + w]) for i in range(0, len(samples), w)]


class Audio:
    def __init__(self, settings):
        self.settings = settings
        self.ok = False
        self.sounds: dict = {}
        self.envelopes: dict = {}
        self.kinds: dict = {}
        self.music = None
        self.music_channel = None
        self.music_peak = 0.0
        self._active: list = []          # [start_time, name, volume]
        self._last_play: dict = {}
        self._music_bytes = None
        self._music_steps = None
        self._music_error = None
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(*mixer_config())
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
            self._build_effects()
            self.ok = True
        except Exception as exc:
            self.ok = False
            web.error(f"[audio] disabled: {exc!r}")  # browser console only; no-op on desktop
            return
        try:
            threading.Thread(target=self._music_thread, daemon=True).start()
        except RuntimeError:
            # No threads (browser/WebAssembly): synthesise a slice per frame from pump().
            self._music_steps = self._music_job()

    # --- encoding -----------------------------------------------------------------
    def _encode(self, samples: list) -> bytes:
        ch = self.channels
        if self.float_samples:
            arr = array("f", (v for v in samples for _ in range(ch)))
        else:
            arr = array("h", (int(v * 32767) for v in samples for _ in range(ch)))
        return arr.tobytes()

    def _synth(self, duration: float, fn) -> list:
        sr = self.freq
        n = int(duration * sr)
        return [fn(i / sr, i / n) for i in range(n)]

    # --- effects ------------------------------------------------------------------
    def _build_effects(self) -> None:
        rng = random.Random(7)
        sin, tau, exp = math.sin, math.tau, math.exp
        sr = self.freq

        def lowpassed_noise(alpha: float):
            state = [0.0]

            def next_value():
                state[0] += (rng.uniform(-1.0, 1.0) - state[0]) * alpha
                return state[0]
            return next_value

        def square_bl(f, t, harmonics=(1, 3, 5, 7)):  # band-limited square: no aliasing harshness
            return sum(sin(tau * f * h * t) / h for h in harmonics) * 4 / math.pi

        n_type = lowpassed_noise(0.35)
        n_fire = lowpassed_noise(0.25)
        n_boom = lowpassed_noise(0.18)
        n_hit = lowpassed_noise(0.3)
        n_elim = lowpassed_noise(0.3)

        def pluck(t, start, f, decay):
            local = t - start
            if local < 0:
                return 0.0
            return sin(tau * f * local) * exp(-local * decay) * _raised_cosine(local / 0.004)

        notes = (523.25, 659.25, 783.99, 1046.5)
        gens = {
            "click": lambda t, k: sin(tau * 900 * t) * exp(-t * 60),
            "hover": lambda t, k: sin(tau * 1400 * t) * exp(-t * 90),
            "type": lambda t, k: (0.6 * n_type() + 0.4 * sin(tau * 2400 * t)) * exp(-t * 220),
            "tick": lambda t, k: sin(tau * 1800 * t) * exp(-t * 80),
            "error": lambda t, k: square_bl(140, t) * (1 - k),
            "fire": lambda t, k: (0.35 * sin(tau * (260 + 450 * k) * t) + 0.15 * sin(tau * (260 + 450 * k) * 2.01 * t)
                                  + 0.12 * n_fire()) * exp(-t * 7),
            "explode": lambda t, k: (0.9 * n_boom() + 0.5 * sin(tau * (70 - 30 * k) * t)) * exp(-t * 5.5),
            "hit": lambda t, k: (0.6 * sin(tau * (180 - 120 * k) * t) + 0.25 * n_hit() * exp(-t * 30)) * exp(-t * 7),
            "turn": lambda t, k: pluck(t, 0.0, 660, 22) + pluck(t, 0.09, 990, 16),
            "eliminate": lambda t, k: (0.3 * sin(tau * (700 * (1 - k) + 90) * t) + 0.18 * n_elim() * k) * (1 - k),
            "victory": lambda t, k: 0.28 * sum(pluck(t, j * 0.16, f, 3.0 if j == 3 else 6.0)
                                               + 0.3 * pluck(t, j * 0.16, 2 * f, 3.0 if j == 3 else 6.0)
                                               for j, f in enumerate(notes)),
        }
        for name, (dur, peak, kind) in SOUND_SPECS.items():
            release = 0.008 if kind == "ui" else min(0.08, dur * 0.15)
            samples = shape(self._synth(dur, gens[name]), sr, peak, release=release)
            self.envelopes[name] = envelope(samples, sr)
            self.kinds[name] = kind
            self.sounds[name] = pygame.mixer.Sound(buffer=self._encode(samples))

    # --- music --------------------------------------------------------------------
    def _music_job(self):
        """Calm 16-second loop (Am - F - C - G). Yields between slices; stores bytes in _music_bytes."""
        sr = self.freq
        loop_s = 16.0
        n = int(loop_s * sr)
        bar = n // 4
        size = _TABLE_SIZE
        table = _SINE

        def q(f: float) -> float:  # whole cycles per loop: the seam is continuous
            return round(f * loop_s) / loop_s

        chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (130.81, 196.0, 261.63), (196.0, 246.94, 293.66)]
        pads = [[q(f) * size / sr for f in c] for c in chords]
        basses = [q(c[0] / 2) * size / sr for c in chords]
        arps = [[q(f * 2) for f in (c[0], c[1], c[2], c[1])] for c in chords]
        fade = int(0.4 * sr)             # chord crossfade length
        step = bar // 16                 # 16 plucks per bar
        attack = max(1, int(0.004 * sr))
        release = max(1, int(0.006 * sr))
        # one pluck's envelope (attack, exponential decay, release to zero), computed once
        pluck_env = [math.exp(-9.0 * k / sr) * (_raised_cosine(k / attack) if k < attack else 1.0)
                     * (_raised_cosine((step - k) / release) if k > step - release else 1.0) for k in range(step)]
        out = [0.0] * n
        for i in range(n):
            c = i // bar
            local = i - c * bar
            nxt = (c + 1) % 4
            # equal-power crossfade into the next chord over the last 0.4 s of each bar
            x = (local - (bar - fade)) / fade if local > bar - fade else 0.0
            wa, wb = math.cos(x * math.pi / 2), math.sin(x * math.pi / 2)
            pa = sum(table[int(i * inc) % size] for inc in pads[c])
            bs = table[int(i * basses[c]) % size]
            if wb > 0:
                pa = pa * wa + sum(table[int(i * inc) % size] for inc in pads[nxt]) * wb
                bs = bs * wa + table[int(i * basses[nxt]) % size] * wb
            # plucked arpeggio: each note has its own oscillator, attack and release (no jumps)
            k = local % step
            note = arps[c][(local // step) % 4]
            pl = table[int(k * note * size / sr) % size] * pluck_env[k]
            out[i] = pa * 0.07 + bs * 0.12 + pl * 0.09
            if i % 4096 == 0:
                yield
        peak = max(abs(v) for v in out) or 1.0
        gain = 0.37 / peak  # about -8.6 dBFS, the level the old loop had
        self.music_peak = 0.37
        chunk = []
        for start in range(0, n, 16384):
            chunk.append(self._encode([v * gain for v in out[start:start + 16384]]))
            yield
        self._music_bytes = b"".join(chunk)

    def _music_thread(self) -> None:
        try:
            for _ in self._music_job():
                pass
        except Exception as exc:  # pragma: no cover - logged, game continues without music
            self._music_error = exc

    def pump(self, budget: float = 0.004) -> None:
        """Call once per frame on the main thread: advances browser synthesis and starts the music."""
        if self._music_steps is not None:
            deadline = time.perf_counter() + budget
            try:
                while time.perf_counter() < deadline:
                    next(self._music_steps)
            except StopIteration:
                self._music_steps = None
            except Exception as exc:
                self._music_steps = None
                self._music_error = exc
        if self._music_bytes is not None and self.music is None and self.ok:
            try:
                self.music = pygame.mixer.Sound(buffer=self._music_bytes)
                self._music_bytes = None
                self.update_volumes()
                self.music_channel.play(self.music, loops=-1, fade_ms=600)
            except Exception as exc:
                self._music_error = exc
                self._music_bytes = None

    # --- playback -----------------------------------------------------------------
    def _bus_level(self, now: float, horizon: float) -> list:
        """Predicted peak of all playing effects for each ENV_STEP slot over ``horizon`` seconds."""
        slots = int(horizon / ENV_STEP) + 1
        level = [0.0] * slots
        alive = []
        for start, name, vol in self._active:
            env = self.envelopes[name]
            offset = int((now - start) / ENV_STEP)
            if offset >= len(env):
                continue
            alive.append((start, name, vol))
            for j in range(slots):
                if offset + j < len(env):
                    level[j] += env[offset + j] * vol
        self._active = alive
        music = self.music_peak * self._music_volume() if self.music is not None else 0.0
        return [v + music for v in level]

    def _music_volume(self) -> float:
        return self.settings.master_volume * self.settings.music_volume

    def volume_for(self, name: str, now: float | None = None) -> float:
        """Channel volume a new ``name`` would get right now (0 = skip). Public for tests/diagnostics."""
        if name not in self.sounds:
            return 0.0
        now = time.perf_counter() if now is None else now
        vol = self.settings.master_volume * self.settings.sfx_volume
        if vol <= 0:
            return 0.0
        last = self._last_play.get(name)
        if self.kinds[name] == "ui":
            if last is not None and now - last < UI_MIN_INTERVAL.get(name, 0.03):
                return 0.0
        elif last is not None and now - last < DUPLICATE_WINDOW:
            return 0.0  # e.g. two eliminations in the same frame: one sound says it
        env = self.envelopes[name]
        others = self._bus_level(now, len(env) * ENV_STEP)
        allowed = vol
        for j, e in enumerate(env):
            if e > 0.02 and j < len(others):
                allowed = min(allowed, max(0.0, (MIX_LIMIT - others[j]) / e))
        # Never exceed the ceiling. A combat sound is only skipped when almost no room is left
        # (it would be inaudible under the others anyway); UI sounds give way earlier.
        if allowed < vol * (0.3 if self.kinds[name] == "ui" else 0.12):
            return 0.0
        return allowed

    def play(self, name: str) -> None:
        if not self.ok:
            return
        try:
            now = time.perf_counter()
            vol = self.volume_for(name, now)
            if vol <= 0:
                return
            channel = self.sounds[name].play()
            if channel is None:
                return
            channel.set_volume(vol)
            self._last_play[name] = now
            self._active.append([now, name, vol])
        except Exception:
            pass

    def update_volumes(self) -> None:
        if not self.ok or self.music_channel is None:
            return
        try:
            self.music_channel.set_volume(self._music_volume())
        except Exception:
            pass

    def shutdown(self) -> None:
        """Fade out instead of cutting the waveform (a hard stop clicks), then close the mixer."""
        if not self.ok:
            return
        try:
            pygame.mixer.fadeout(120)
            pygame.time.wait(140)
            pygame.mixer.quit()
        except Exception:
            pass
        self.ok = False
