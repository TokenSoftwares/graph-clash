"""Reproducible audio diagnostics for Graph Clash.

    python3 tools/audio_diagnostics.py                 # all mixer configs, report to stdout
    python3 tools/audio_diagnostics.py --json out.json # also save raw numbers
    python3 tools/audio_diagnostics.py --configs 22050:512

What it measures (for the game/audio.py currently in the working tree):
  * the mixer configuration actually initialised (requested vs. returned)
  * synthesis time of the effects and of the music loop
  * per-sound peak / RMS, samples at the clamp ceiling, level of the last
    millisecond (a non-zero tail = click), largest sample-to-sample jump (clicks), HF content
  * music loop: seam discontinuity, largest jumps, level
  * the REAL mixed output (SDL "disk" audio driver captures exactly what SDL_mixer
    sends to the device) for overlapping-effect scenarios at default and maximum volume
  * main-thread frame-time spikes while the music is being generated

It cannot tell whether something *sounds* good: speaker/headphone listening is
still required (see tools/audio_listen.py and docs/AUDIO_DIAGNOSTICS.md).
Device-level underruns (CoreAudio/WASAPI) are not observable from Python either.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from array import array

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIGS = [(22050, 512), (44100, 1024), (48000, 1024)]
CLAMP = 0.976          # synthesized samples at/above this are at the generator's clamp ceiling
CLICK_DB = -40.0       # a sound whose last millisecond is louder than this ends with a click


# --------------------------------------------------------------------------- analysis
def db(x: float) -> float:
    return 20 * math.log10(x) if x > 1e-9 else -180.0


def mono(samples: list, channels: int) -> list:
    return samples[::channels] if channels > 1 else samples


def analyze(samples: list, freq: int, ceiling: float = CLAMP) -> dict:
    """samples: floats in [-1, 1] (one channel)."""
    n = len(samples)
    if not n:
        return {}
    peak = max(abs(v) for v in samples)
    rms = math.sqrt(sum(v * v for v in samples) / n)
    clipped = sum(1 for v in samples if abs(v) >= ceiling)
    ms = max(1, freq // 1000)
    tail = max(abs(v) for v in samples[-ms:])
    head = max(abs(v) for v in samples[:ms])
    # Click indicator: the largest jump between two consecutive samples, relative to the peak.
    # A smooth waveform at these pitches moves a few % of its peak per sample; a click (a
    # waveform that restarts or is cut off) jumps a large fraction of it at once. Noise-based
    # sounds are naturally high, so compare a sound against its own earlier version.
    max_step_rel = max((abs(b - a) for a, b in zip(samples, samples[1:])), default=0.0) / (peak or 1.0)
    out = {"duration_s": round(n / freq, 3), "peak_dbfs": round(db(peak), 1), "rms_dbfs": round(db(rms), 1),
           "clipped_samples": clipped, "tail_dbfs": round(db(tail), 1), "head_dbfs": round(db(head), 1),
           "max_step_rel": round(max_step_rel, 3)}
    try:
        import numpy as np
        spec = np.abs(np.fft.rfft(np.asarray(samples) * np.hanning(n))) ** 2
        f = np.fft.rfftfreq(n, 1 / freq)
        total = spec.sum() or 1.0
        out["energy_above_6khz_pct"] = round(float(spec[f > 6000].sum() / total * 100), 1)
    except Exception:
        pass
    return out


def raw_to_floats(raw: bytes, size: int) -> list:
    if size == 32:
        a = array("f")
        a.frombytes(raw)
        return list(a)
    a = array("h")
    a.frombytes(raw)
    return [v / 32768.0 for v in a]


# --------------------------------------------------------------------------- worker
def worker(freq: int, buffer: int, out_path: str, disk_file: str) -> None:
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    sys.path.insert(0, ROOT)
    import warnings
    warnings.filterwarnings("ignore")
    import pygame

    import game.audio as audio_mod
    from game.settings import Settings

    result = {"requested": [freq, -16, 2, buffer]}
    pygame.mixer.pre_init(freq, -16, 2, buffer)
    pygame.init()
    init = pygame.mixer.get_init()
    result["actual"] = list(init) if init else None
    result["sdl"] = ".".join(map(str, pygame.get_sdl_version()))
    result["pygame"] = pygame.version.ver + (" (ce)" if getattr(pygame, "IS_CE", False) else "")
    if not init:
        json.dump(result, open(out_path, "w"))
        return
    afreq, size, channels = init
    size = abs(size)
    settings = Settings()

    # --- frame spikes while the game builds its audio (main thread simulates 60 fps frames)
    t0 = time.perf_counter()
    audio = audio_mod.Audio(settings)
    result["effects_build_s"] = round(time.perf_counter() - t0, 3)
    frames, start = [], time.perf_counter()
    music_ready = None
    while time.perf_counter() - start < 4.0:
        f0 = time.perf_counter()
        sum(i * i for i in range(3000))  # ~ a light frame's worth of Python work
        if hasattr(audio, "pump"):
            audio.pump()
        frames.append(time.perf_counter() - f0)
        if music_ready is None and audio.music is not None:
            music_ready = time.perf_counter() - start
        time.sleep(max(0.0, 1 / 60 - (time.perf_counter() - f0)))
    result["music_ready_s"] = round(music_ready, 3) if music_ready is not None else None
    result["frame_worst_ms"] = round(max(frames) * 1000, 1)
    result["frames_over_33ms"] = sum(1 for f in frames if f > 0.033)

    # --- per-sound analysis (what the generator produced, before mixing)
    sounds = {}
    for name, snd in sorted(audio.sounds.items()):
        sounds[name] = analyze(mono(raw_to_floats(snd.get_raw(), size), channels), afreq)
    result["sounds"] = sounds
    if audio.music is not None:
        m = mono(raw_to_floats(audio.music.get_raw(), size), channels)
        ma = analyze(m, afreq)
        ma["loop_seam_jump"] = round(abs(m[-1] - m[0]), 4)
        ma["max_step"] = round(max(abs(b - a) for a, b in zip(m, m[1:])), 4)
        # steps far larger than the smooth signal's slope: instantaneous jumps (clicks)
        ma["steps_over_0.04"] = sum(1 for a, b in zip(m, m[1:]) if abs(b - a) > 0.04)
        result["music"] = ma

    # --- mixed output scenarios via the disk driver (exactly what goes to the device)
    def capture(seconds: float, actions) -> dict:
        pygame.time.wait(150)
        start_size = os.path.getsize(disk_file)
        t_start = time.perf_counter()
        pending = sorted(actions, key=lambda a: a[0])
        while time.perf_counter() - t_start < seconds:
            now = time.perf_counter() - t_start
            while pending and pending[0][0] <= now:
                pending.pop(0)[1]()
            time.sleep(0.002)
        pygame.time.wait(150)
        with open(disk_file, "rb") as fh:
            fh.seek(start_size)
            raw = fh.read()
        samples = raw_to_floats(raw, size)
        left = mono(samples, channels)
        out = analyze(left, afreq, ceiling=32767 / 32768 if size == 16 else 1.0)
        out["clipped_samples_both_channels"] = sum(1 for v in samples if abs(v) >= (32767 / 32768 if size == 16 else 1.0))
        return {k: out[k] for k in ("peak_dbfs", "rms_dbfs", "clipped_samples_both_channels")
                if k in out}

    play = audio.play
    scenarios = {
        "music only": (3.0, []),
        "direct hit + elimination": (2.0, [(0.1, lambda: play("hit")), (0.12, lambda: play("eliminate"))]),
        "splash multi-kill": (2.0, [(0.1, lambda: play("explode")), (0.1, lambda: play("hit")),
                                    (0.12, lambda: play("eliminate")), (0.14, lambda: play("eliminate"))]),
        "round-end pile-up": (2.5, [(0.1, lambda: play("hit")), (0.12, lambda: play("eliminate")),
                                    (0.2, lambda: play("explode")), (0.3, lambda: play("victory"))]),
        "UI burst (hover/click/typing)": (1.5, [(i * 0.04, lambda: play("hover")) for i in range(12)]
                                          + [(0.05 + i * 0.09, lambda: play("click")) for i in range(6)]
                                          + [(0.6 + i / 26, lambda: play("type")) for i in range(26)]),
    }
    mixes = {}
    for name, (secs, actions) in scenarios.items():
        mixes[name + " @default volume"] = capture(secs, actions)
    settings.master_volume = settings.sfx_volume = settings.music_volume = 1.0
    audio.update_volumes()
    for name in ("splash multi-kill", "round-end pile-up"):
        secs, actions = scenarios[name]
        mixes[name + " @max volume"] = capture(secs, actions)
    result["mixes"] = mixes
    pygame.mixer.quit()
    pygame.quit()
    json.dump(result, open(out_path, "w"))


# --------------------------------------------------------------------------- report
def run_config(freq: int, buffer: int, python: str) -> dict:
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "result.json")
        disk = os.path.join(d, "mix.raw")
        env = dict(os.environ, SDL_AUDIODRIVER="disk", SDL_DISKAUDIOFILE=disk)
        subprocess.run([python, os.path.abspath(__file__), "--worker", str(freq), str(buffer), out, disk],
                       env=env, check=True, capture_output=True, timeout=300)
        return json.load(open(out))


def report(results: list) -> str:
    lines = []
    for r in results:
        req, act = r["requested"], r.get("actual")
        lines.append(f"\n## Mixer requested {req[0]} Hz / {req[3]}-sample buffer -> actual {act}  "
                     f"(pygame {r.get('pygame')}, SDL {r.get('sdl')})")
        if not act:
            continue
        lines.append(f"- effects synthesised in {r['effects_build_s']} s; music ready after "
                     f"{r['music_ready_s']} s; main-thread worst frame during build {r['frame_worst_ms']} ms "
                     f"({r['frames_over_33ms']} frames > 33 ms); buffer latency "
                     f"{1000 * req[3] / act[0]:.1f} ms")
        lines.append("\n| Sound | Dur s | Peak dBFS | RMS dBFS | Samples at clamp | Last 1 ms dBFS | Max step / peak | >6 kHz % |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for name, s in r["sounds"].items():
            click = " ⚠" if s["tail_dbfs"] > CLICK_DB else ""
            lines.append(f"| {name} | {s['duration_s']} | {s['peak_dbfs']} | {s['rms_dbfs']} | {s['clipped_samples']} "
                         f"| {s['tail_dbfs']}{click} | {s['max_step_rel']} | {s.get('energy_above_6khz_pct', '-')} |")
        m = r.get("music")
        if m:
            lines.append(f"\nMusic loop: {m['duration_s']} s, peak {m['peak_dbfs']} dBFS, RMS {m['rms_dbfs']} dBFS, "
                         f"seam jump {m['loop_seam_jump']}, max sample step {m['max_step']}, steps > 0.04: {m['steps_over_0.04']}, "
                         f"max step / peak {m['max_step_rel']}")
        lines.append("\n| Mixed output (captured) | Peak dBFS | RMS dBFS | Clipped samples (L+R) |")
        lines.append("|---|---|---|---|")
        for name, x in r["mixes"].items():
            lines.append(f"| {name} | {x['peak_dbfs']} | {x['rms_dbfs']} | {x['clipped_samples_both_channels']} |")
    return "\n".join(lines)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        worker(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5])
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--configs", default=",".join(f"{f}:{b}" for f, b in CONFIGS))
    ap.add_argument("--python", default=sys.executable, help="interpreter to test (e.g. a pygame-ce venv)")
    ap.add_argument("--json")
    args = ap.parse_args()
    results = []
    for item in args.configs.split(","):
        f, b = (int(v) for v in item.split(":"))
        results.append(run_config(f, b, args.python))
    print("# Graph Clash audio diagnostics")
    print(report(results))
    if args.json:
        json.dump(results, open(args.json, "w"), indent=1)


if __name__ == "__main__":
    main()
