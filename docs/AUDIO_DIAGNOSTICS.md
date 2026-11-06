# Audio Diagnostics & Fix

Date: 2026-11-06 · Branch `fix/audio` (from `release-audit`) · Not merged, not pushed.

Tools (reproducible):

- `python3 tools/audio_diagnostics.py`: mixer, synthesis, levels, clicks, loop seam, and the **real mixed output** captured with SDL's `disk` audio driver (exactly what SDL_mixer sends to the device), at 22.05 / 44.1 / 48 kHz.
- `python tools/web_audio_probe.py URL`: browser buffer size, audio-context state, frame times (Playwright).
- `python3 tools/audio_listen.py`: interactive listening bench with **A/B between old and new audio** and between mixer rates.

Machine: MacBook Pro speakers (CoreAudio device rate **48,000 Hz**), pygame 2.6.1 / SDL 2.28.4 and pygame-ce 2.5.8 / SDL 2.32.10.

## 1. Root causes (confirmed by measurement)

| # | Cause | Evidence (before) | Affects |
|---|---|---|---|
| **R1** | **Mix-bus clipping when combat sounds overlap.** Each effect was near full scale (explode/hit peaks -1.4/-2.0 dBFS), and SDL_mixer just sums channels and clamps | Captured output: splash multi-kill peaks **-0.6 dBFS at default volume**; at 100% volume the output **hard-clips 50–454 samples** per combat moment at every sample rate | Desktop + browser |
| **R2** | **Clicks at the end of sounds**: waveforms cut off while still audible | Last-millisecond level: `turn` **-19.6 dBFS**, `fire` -30.7, `victory` -31.6 (anything above about -40 dBFS clicks) | Desktop + browser |
| **R3** | **Clicks inside sounds**: notes restarting at full amplitude, and a raw square wave | Largest sample-to-sample jump / peak: `error` **2.0** (raw square), `turn` 0.77, `victory` 0.77, `type` 1.86, `hit` 0.51 | Desktop + browser |
| **R4** | **Music "ticks"**: every plucked note (64 per loop) started instantly, and chords dipped to silence between bars | Music: **41 jumps > 0.04** per loop, max step 0.082–0.096; pad level dropped to ~0 every 4 s | Desktop + browser |
| **R5** | **Typing hiss**: a white-noise burst played 26×/s while bots type | `type`: **64–66% of energy above 6 kHz** at 44.1/48 kHz | Desktop + browser |
| **R6** | **Browser dropouts**: pygbag's SDL plays through a Web Audio ScriptProcessor whose callback runs on the game's thread, with a **512-frame buffer = 10.7 ms** at 48 kHz, shorter than one 60 fps frame | Buffer read from the page: `512 @ 48000 Hz`; battle frames reached **90–170 ms** | Browser |
| R7 | Resampling: the mixer ran at 22,050 Hz while the device runs at 48,000 Hz, so SDL resampled everything (×2.18, non-integer) | Device rate from `system_profiler`; mixer `get_init()` = 22050 | Desktop (contributing; not measurable from Python) |
| R8 | Thread safety: the music thread created the `Sound` and started playback on the music channel while the main thread was also calling the mixer | Code review | Desktop (rare race) |
| R9 | No fade at exit, so quitting mid-sound cut the waveform (pop) | Code review | Desktop |

**Ruled out:** clipping inside individual generated sounds (0 samples at the clamp before and after), main-thread stalls from music synthesis on desktop (worst frame 13 ms before, ≤ 6 ms after, since it runs on a thread), and mixer misconfiguration (pre-init happens before `pygame.init()`, and the returned format is honoured).

**Not observable from Python:** device-level underruns (CoreAudio/WASAPI) and the audible quality of SDL's resampler. **Headless browsers never run the audio callback**, so browser dropouts were assessed from buffer size versus frame times, not by counting them.

## 2. Mixer settings tested

| Config | Actual | Effects build | Music ready (thread) | Latency | Clipping (fixed code) |
|---|---|---|---|---|---|
| 22,050 Hz / 512 (old) | 22050, s16, 2 | 0.17 s | 0.53 s | 23.2 ms | 0 |
| 44,100 Hz / 1024 | 44100, s16, 2 | 0.33 s | 1.05 s | 23.2 ms | 0 |
| **48,000 Hz / 1024 (chosen, desktop)** | 48000, s16, 2 | 0.36 s | 1.08 s | 21.3 ms | 0 |
| **48,000 Hz / 4096 (chosen, browser)** | 48000 (browser rate) | — | sliced per frame | 85.3 ms | 0 |

**Choice:** 48 kHz matches the Mac's output (and the most common Windows default), so SDL doesn't resample, with the same latency as before. The cost is about 0.2 s more start-up synthesis, which happens before the menu appears. **The sample-rate benefit is a reasoned choice, not a measured one.** Clipping, clicks and hiss were fixed at every rate. Please confirm by ear with `R` in the listening tool. In the browser, 4096 frames (85 ms latency) is a good fit for a turn-based game and covers every in-battle frame measured.

## 3. Changes (all in `game/audio.py` plus three lines in `game/engine.py`)

- **Gain staging:** every sound is rendered, then normalised: combat -6 to -8 dBFS, interface -12 to -21 dBFS. No reliance on clamping.
- **Envelopes:** a raised-cosine attack (3–4 ms) and a release to exactly zero on every sound (8 ms for UI, up to 80 ms for combat).
- **Sound fixes:** `error` uses a band-limited square (odd harmonics 1–7) instead of a raw square; `turn` and `victory` are built from enveloped plucks instead of restarting notes; `type` is low-passed noise plus a soft 2.4 kHz tick; the noise in `fire`/`hit`/`eliminate` is low-passed.
- **Mix budget:** each sound's 10 ms envelope is stored. Before playing, the predicted peak of everything already sounding (plus the music) is checked, and the new sound's **channel** volume is set so the total stays at or below **-1 dBFS**. Combat duplicates within 60 ms are merged (two eliminations, one sound). UI sounds are rate-limited (hover 50 ms, click 30 ms, typing 35 ms, so normal bot typing at 38 ms intervals is never dropped). Per-channel volume replaces `Sound.set_volume`, which also changed copies of the same sound that were already playing.
- **Music:** equal-power 0.4 s crossfades between chords (no dips), plucks with attack and release from a precomputed envelope, and every oscillator rounded to whole cycles per 16 s, so the **loop seam is continuous**. Same level as before (-8.6 dBFS peak) and the same chords.
- **Threading:** the background thread only computes samples. The main thread creates the `Sound` and starts the music in `Audio.pump()`, called once per frame. In the browser (no threads), synthesis runs in 4 ms slices per frame. Music now fades in over 0.6 s.
- **Mixer config** comes from `audio.mixer_config()` and is applied with `pre_init()` before `pygame.init()`.
- **Shutdown:** 120 ms fade-out, then `mixer.quit()`. Called at the end of `App.run()`.
- **Unchanged:** every volume setting (master/music/sfx), all sound names and triggers, gameplay, UI. No diagnostic output in normal builds.

## 4. Before / after (48 kHz; full tables from `tools/audio_diagnostics.py`)

| Measure | Before | After |
|---|---|---|
| Captured mix peak, splash multi-kill, default volume | -0.6 to -1.7 dBFS | **-3.9 to -4.2 dBFS** |
| Clipped output samples, worst case at 100% volume | **50–454** | **0** |
| Sounds ending above -40 dBFS (clicks) | turn, fire, victory | **none** (all ≤ -80 dBFS) |
| Largest jump / peak: error, turn, victory, type, hit | 2.0, 0.77, 0.77, 1.86, 0.51 | **0.08, 0.12, 0.17, 0.43, 0.15** |
| Music: jumps > 0.04 per loop / max step / max step ÷ peak | 41 / 0.082 / 0.22 | **0 / 0.012 / 0.03** |
| `type` energy above 6 kHz | 66% | **7%** |
| Browser audio buffer | 512 frames = 10.7 ms | **4096 frames = 85.3 ms** |
| Desktop main-thread worst frame while audio builds | 13 ms | ≤ 6 ms |

Trade-off: at 100% volume, big pile-ups are held to about -4 dBFS instead of clipping, so "loud mode" is not louder than default during a pile-up (the budget compresses it). Single sounds still scale with the sliders.

## 5. Regression tests

`tests/test_audio.py`, 15 tests, all passing on **pygame 2.6.1 and pygame-ce 2.5.8**. They cover: mixer format honoured and configured before init; desktop/browser buffers; PCM buffer lengths; per-sound peaks and headroom; no click at start or end; no sample jumps in tonal sounds; music loop seam, jumps, level and no dips; mix budget at 100% volume; duplicate merging and UI rate limits; volume settings and channel-volume behaviour; mixer touched only from the main thread; browser-style threadless synthesis without frame blocking; silent fallback with no audio device; and a **real captured mix** (SDL disk driver) with zero clipping and a clean fade at shutdown.

Full suite: **95 tests, all passing** on both pygame versions.

## 6. Compatibility status

| Platform | Status |
|---|---|
| macOS desktop (pygame 2.6.1) | PASS: tests, diagnostics, and a real window on the real CoreAudio device (48 kHz, music started, mixer closed cleanly) |
| pygame-ce 2.5.8 (desktop) | PASS: tests and diagnostics identical |
| Browser, Chromium and Firefox | PASS, from a **temporary build** (browser branch plus this audio, not committed or merged). Buffer 4096 @ 48 kHz; context `suspended` → `running` after the first click; 6-bot battle at 58.5–59.9 fps average, in-battle worst frames 17–32 ms. **Remaining risk:** the START MATCH and new-round frames take 70–110 ms (arena generation), which can exceed the 85 ms buffer once at that moment |
| Safari | NOT TESTED (can't be automated here) |
| Windows | NOT TESTED (48 kHz/1024 is a standard configuration; needs a check on real Windows) |
| Audible output | **NOT VERIFIED BY EAR**: needs your listening test below |

Merging into `browser-investigation` will need a small conflict resolution: keep this `audio.py`, and call `audio.pump()` only once per frame (the browser loop already calls it).

## 7. Manual listening checklist

Run `python3 tools/audio_listen.py` (desktop). For the browser, compare **old** http://127.0.0.1:8000 and **new** http://127.0.0.1:8001 in Safari, if the local servers are still running.

Do each on **MacBook speakers** and on **headphones**, at a normal listening level:

1. Music (`M`) for 1 minute: no ticks on each note, no pop every 16 s at the loop, no volume dip every 4 s.
2. Each effect `1`–`0`, `V`: no click at the start or end; `5` (error) is a soft buzz, not harsh; `3` (typing) is a soft tick, not hiss.
3. Overlap `O`, then loud mode `L` + `O`: impactful but not distorted or crunchy.
4. Combat loop `C` with music for 1–2 minutes: comfortable, nothing piercing; typing doesn't sound like crackle.
5. Interface burst `U`: no buzzing pile-up.
6. A/B with `A` (old ↔ new) on items 1–4: is the new version clearly cleaner? Is anything you liked lost?
7. Mixer `R` (48 kHz ↔ 22 kHz) on items 1 and 4: any audible difference on your speakers? If none, 48 kHz stays for the no-resampling reason.
8. Game: a full 6-bot battle on desktop; pause/resume; move the volume sliders during music.
9. Browser (new build): click once, then play a 6-bot battle and listen for dropouts, especially when the match and each new round start.

Report anything you hear with the step number and whether it was speakers or headphones.
