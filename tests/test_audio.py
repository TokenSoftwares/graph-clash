"""Audio regression tests: formats, levels, clicks, mix budget, music loop, fallback, shutdown.

Most tests run against the shared headless app (SDL dummy audio driver, which really initialises
the mixer). Tests that must own the mixer (real mixed-output capture, shutdown) run in a
subprocess with SDL's "disk" audio driver, which writes exactly what SDL_mixer outputs.
"""

import math
import os
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from array import array
from unittest import mock

from tests.test_release import get_app  # headless SDL setup

import pygame  # noqa: E402

from game import audio as audio_mod  # noqa: E402
from game.audio import MIX_LIMIT, SOUND_SPECS, Audio, mixer_config  # noqa: E402
from game.settings import Settings  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def samples_of(sound, channels):
    raw = sound.get_raw()
    a = array("h")
    a.frombytes(raw)
    return [v / 32768.0 for v in a[::channels]]


class AudioTestCase(unittest.TestCase):
    def setUp(self):
        self.app = get_app()
        self.audio = self.app.audio
        if not self.audio.ok:
            self.skipTest("mixer unavailable in this environment")
        self.channels = pygame.mixer.get_init()[2]


class TestMixerSetup(AudioTestCase):
    def test_mixer_configured_before_init_and_format_respected(self):
        freq, size, channels = pygame.mixer.get_init()
        self.assertEqual(freq, mixer_config()[0])
        self.assertIn(size, (-16, 16, 32))
        self.assertEqual(self.audio.freq, freq)
        self.assertEqual(self.audio.channels, channels)

    def test_desktop_and_browser_buffers(self):
        self.assertEqual(mixer_config(web=False), (48000, -16, 2, 1024))
        self.assertEqual(mixer_config(web=True), (48000, -16, 2, 4096))


class TestEffectLevels(AudioTestCase):
    def test_pcm_buffers_have_expected_length(self):
        for name, (dur, _, _) in SOUND_SPECS.items():
            raw = self.audio.sounds[name].get_raw()
            frames = len(raw) // (2 * self.channels)
            self.assertEqual(frames, int(dur * self.audio.freq), name)

    def test_peaks_follow_gain_staging_and_never_clip(self):
        for name, (_, peak, kind) in SOUND_SPECS.items():
            s = samples_of(self.audio.sounds[name], self.channels)
            top = max(abs(v) for v in s)
            self.assertAlmostEqual(top, peak, delta=0.01, msg=name)
            self.assertLess(top, 0.6, name)  # at least 4.4 dB headroom per effect
            if kind == "ui":
                self.assertLessEqual(top, 0.25, name)

    def test_no_click_at_start_or_end(self):
        ms = self.audio.freq // 1000
        for name in SOUND_SPECS:
            s = samples_of(self.audio.sounds[name], self.channels)
            self.assertLess(abs(s[0]), 1e-3, f"{name} starts with a jump")
            self.assertLess(max(abs(v) for v in s[-ms:]), 10 ** (-60 / 20), f"{name} ends with a click")

    def test_no_sample_jumps_in_tonal_sounds(self):
        # tonal sounds: the largest sample-to-sample step stays a small fraction of the peak
        for name in ("click", "hover", "tick", "error", "turn", "victory", "hit", "fire", "eliminate"):
            s = samples_of(self.audio.sounds[name], self.channels)
            top = max(abs(v) for v in s)
            step = max(abs(b - a) for a, b in zip(s, s[1:])) / top
            self.assertLess(step, 0.3, name)


class TestMusicLoop(unittest.TestCase):
    def test_loop_is_seamless_and_click_free(self):
        app = get_app()
        a = app.audio
        if not a.ok:
            self.skipTest("mixer unavailable")
        for _ in a._music_job():  # deterministic synthesis on this thread
            pass
        arr = array("h")
        arr.frombytes(a._music_bytes)
        m = [v / 32768.0 for v in arr[::a.channels]]
        self.assertAlmostEqual(len(m) / a.freq, 16.0, delta=0.01)
        steps = [abs(y - x) for x, y in zip(m, m[1:])]
        typical = sorted(steps)[int(len(steps) * 0.999)]
        self.assertLess(max(steps), 0.04, "instantaneous jump inside the loop")
        self.assertLessEqual(abs(m[0] - m[-1]), typical * 2 + 1e-4, "loop seam discontinuity")
        peak = max(abs(v) for v in m)
        self.assertAlmostEqual(20 * math.log10(peak), -8.6, delta=0.3)
        # no 'dip to silence' between chords: the quietest 50 ms window stays well above silence
        w = a.freq // 20
        rms = [math.sqrt(sum(v * v for v in m[i:i + w]) / w) for i in range(0, len(m) - w, w)]
        self.assertGreater(min(rms), 0.02)


class TestMixBudget(AudioTestCase):
    def setUp(self):
        super().setUp()
        self.audio._active.clear()
        self.audio._last_play.clear()

    def predicted_peak(self, now):
        return max(self.audio._bus_level(now, 1.5))

    def test_pile_up_stays_under_ceiling_at_max_volume(self):
        s = self.app.settings
        saved = (s.master_volume, s.sfx_volume, s.music_volume)
        s.master_volume = s.sfx_volume = s.music_volume = 1.0
        try:
            now = time.perf_counter()
            for k, name in enumerate(("explode", "hit", "eliminate", "victory", "fire", "turn")):
                vol = self.audio.volume_for(name, now + k * 0.01)
                if vol > 0:
                    self.audio._active.append([now + k * 0.01, name, vol])
                    self.audio._last_play[name] = now + k * 0.01
            self.assertLessEqual(self.predicted_peak(now + 0.06), MIX_LIMIT + 1e-6)
            self.assertGreaterEqual(len(self.audio._active), 4, "combat sounds must still be heard")
        finally:
            s.master_volume, s.sfx_volume, s.music_volume = saved

    def test_duplicates_merged_and_ui_rate_limited(self):
        now = time.perf_counter()
        self.assertGreater(self.audio.volume_for("eliminate", now), 0)
        self.audio._last_play["eliminate"] = now
        self.assertEqual(self.audio.volume_for("eliminate", now + 0.02), 0.0)
        self.assertGreater(self.audio.volume_for("eliminate", now + 0.2), 0)
        self.audio._last_play["hover"] = now
        self.assertEqual(self.audio.volume_for("hover", now + 0.01), 0.0)
        played = 0
        for i in range(26):  # bot typing at 26 characters per second
            if self.audio.volume_for("type", now + i / 26) > 0:
                self.audio._last_play["type"] = now + i / 26
                played += 1
        self.assertEqual(played, 26)  # 38 ms apart > 35 ms limit: normal typing is never dropped

    def test_volume_settings(self):
        s = self.app.settings
        saved = (s.master_volume, s.sfx_volume, s.music_volume)
        try:
            s.master_volume, s.sfx_volume = 0.5, 0.4
            self.assertAlmostEqual(self.audio.volume_for("click", time.perf_counter() + 10), 0.2, places=3)
            s.sfx_volume = 0.0
            self.assertEqual(self.audio.volume_for("hit", time.perf_counter() + 10), 0.0)
            s.music_volume = 0.3
            self.audio.update_volumes()
            self.assertAlmostEqual(self.audio.music_channel.get_volume(), 0.15, delta=0.01)
        finally:
            s.master_volume, s.sfx_volume, s.music_volume = saved
            self.audio.update_volumes()

    def test_play_uses_channel_volume_not_shared_sound_volume(self):
        self.audio.play("hit")
        self.assertAlmostEqual(self.audio.sounds["hit"].get_volume(), 1.0, places=2)


class TestThreadingAndFallback(unittest.TestCase):
    def test_mixer_only_touched_from_main_thread(self):
        get_app()
        main = threading.get_ident()
        creators = []
        real_sound = pygame.mixer.Sound

        def tracking(*a, **k):
            creators.append(threading.get_ident())
            return real_sound(*a, **k)

        with mock.patch.object(pygame.mixer, "Sound", side_effect=tracking):
            a = Audio(Settings())
            if not a.ok:
                self.skipTest("mixer unavailable")
            deadline = time.time() + 30
            while a.music is None and time.time() < deadline:
                a.pump()
                time.sleep(0.01)
        self.assertIsNotNone(a.music)
        self.assertEqual(set(creators), {main})

    def test_browser_style_synthesis_without_threads(self):
        get_app()

        def no_threads(*a, **k):
            raise RuntimeError("can't start new thread")

        with mock.patch.object(threading.Thread, "start", no_threads):
            a = Audio(Settings())
        if not a.ok:
            self.skipTest("mixer unavailable")
        self.assertIsNotNone(a._music_steps)
        worst = 0.0
        for _ in range(20000):
            t0 = time.perf_counter()
            a.pump(0.004)
            worst = max(worst, time.perf_counter() - t0)
            if a.music is not None:
                break
        self.assertIsNotNone(a.music)
        self.assertLess(worst, 0.05, "a pump slice blocked the frame")

    def test_silent_fallback_without_audio_device(self):
        with mock.patch.object(pygame.mixer, "get_init", return_value=None), \
                mock.patch.object(pygame.mixer, "init", side_effect=pygame.error("no audio device")):
            a = Audio(Settings())
        self.assertFalse(a.ok)
        a.play("explode")
        a.pump()
        a.update_volumes()
        a.shutdown()


SUBPROCESS = textwrap.dedent('''
    import os, sys, time, warnings
    warnings.filterwarnings("ignore")
    sys.path.insert(0, {root!r})
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    import pygame
    from game.audio import Audio, mixer_config
    from game.settings import Settings
    pygame.mixer.pre_init(*mixer_config(web=False))
    pygame.init()
    s = Settings(); s.master_volume = s.sfx_volume = s.music_volume = 1.0
    a = Audio(s)
    assert a.ok
    t0 = time.time()
    while a.music is None and time.time() - t0 < 20:
        a.pump(); time.sleep(0.01)
    time.sleep(0.3)
    start = os.path.getsize(os.environ["SDL_DISKAUDIOFILE"])
    for name in ("explode", "hit", "eliminate", "eliminate", "victory"):
        a.play(name)
    time.sleep(1.6)
    a.shutdown()
    assert pygame.mixer.get_init() is None, "mixer still open after shutdown"
    print("START", start)
''')


class TestRealMixedOutput(unittest.TestCase):
    def test_worst_case_combat_mix_does_not_clip_and_shutdown_is_clean(self):
        with tempfile.TemporaryDirectory() as d:
            disk = os.path.join(d, "mix.raw")
            env = dict(os.environ, SDL_AUDIODRIVER="disk", SDL_DISKAUDIOFILE=disk, PYGAME_HIDE_SUPPORT_PROMPT="1")
            r = subprocess.run([sys.executable, "-c", SUBPROCESS.format(root=ROOT)], env=env,
                               capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            start = int(r.stdout.split("START")[1].split()[0])
            with open(disk, "rb") as fh:
                fh.seek(start)
                raw = fh.read()
        a = array("h")
        a.frombytes(raw[: len(raw) // 2 * 2])
        self.assertGreater(len(a), 48000)
        clipped = sum(1 for v in a if v >= 32767 or v <= -32768)
        self.assertEqual(clipped, 0, "mixed output clipped")
        self.assertGreater(max(abs(v) for v in a), 32768 * 0.3, "combat should still be loud")
        # shutdown fades out: the final 10 ms (stereo, 48 kHz) are silent, so closing the device can't pop,
        # and the 100 ms before that ramp down instead of stopping abruptly
        self.assertLess(max(abs(v) for v in a[-960:]), 50)
        fade = [max(abs(v) for v in a[i:i + 960]) for i in range(len(a) - 9600, len(a), 960)]
        self.assertLess(fade[-2], fade[0] * 0.5 + 50)


if __name__ == "__main__":
    unittest.main()
