# Browser Build Investigation (pygbag + pygame-ce)

Date: 2026-11-06 · Branch: `browser-investigation` (forked from `release-audit` at `663363c`; the desktop branch is untouched)

## Verdict

**Feasible, and working.** A browser build of Graph Clash loads and plays in real browsers. I tested it with scripted mouse and keyboard input, not just compiled it. This covered the menu, settings (persisted across reloads), a 6-player match (1 human + 5 bots), the tutorial and practice mode, inside a cross-origin iframe like itch.io's embed. It held 58–60 fps in Chromium and Firefox. Before launch it needs **bundled fonts** and a few small polish items (listed below).

## How it's built

```
python -m pip install pygbag==0.9.3 certifi
PYTHON=python tools/build_web.sh            # -> build/web-stage/graph_clash/build/web.zip (itch.io HTML upload)
PYTHON=python tools/build_web.sh --serve    # local test server on http://localhost:8000
```

The script stages only `main.py`, `game/`, `gfx/`, `ui/`, `modes/` and `assets/`. Tests, docs, tools and `.git` are never shipped. The game archive is **110 KB**. At page load the browser also fetches pygbag's runtime from its CDN (`pygame-web.github.io`): CPython 3.12 for WebAssembly plus pygame-ce 2.5.7, about **22.5 MB uncompressed** (`main.wasm` 13.4 MB, `main.data` 6.7 MB, `main.js` 0.8 MB, pygame-ce wheel 1.5 MB), cached by the browser after the first visit.

## What changed for the browser (this branch only)

| Area | Change | Desktop effect |
|---|---|---|
| Game loop | `App.run_async()` yields to the browser every frame (`await asyncio.sleep(0)`); `main.py` uses it only when `sys.platform == "emscripten"` | None: desktop still calls `App.run()` |
| Music | WebAssembly has no threads, so the 16 s music loop is synthesised a slice per frame (`Audio.pump`, 4 ms budget) when a thread can't start | Desktop still uses the background thread |
| Settings | Saved to `localStorage["graph_clash.settings"]` in the browser (`game/web.py`) | Still `~/.graph_clash/settings.json` |
| Quit | The QUIT button is hidden in the browser (a page can't close its tab) | None |
| Diagnostics | Browser-only console logs: `[perf]` every 5 s, `[turn]`, `[shot]`, `[audio]`, `[error]` | `web.log` is a no-op on desktop |

No changes were needed to the parser, simulator, AI, rendering or input code.

## Evaluation

| Area | Finding | Evidence |
|---|---|---|
| Dependencies | Only pygame is used. The full suite passes on **pygame-ce 2.5.8** (desktop) unchanged, and the browser runs pygame-ce 2.5.7. No numpy or other wheels needed | 83/83 tests on pygame and on pygame-ce |
| Game loop | Async wrapper only; frame logic identical | Plays in Chromium and Firefox |
| Equations | Parser, tracer and AI run unchanged in WebAssembly CPython | Human `0.3*x` and bot `-0.0069*x^3 + 0.507*x`, `0.561*sin(0.314*x) + 0.0281*x` fired and resolved; `sinx` showed the "did you mean sin(x)?" message |
| Keyboard and mouse | Typing, Backspace, Enter, Escape and clicks all work, including inside a cross-origin iframe after one click. The canvas maps mouse coordinates correctly when scaled | Scripted playthroughs; iframe test |
| Rendering and scaling | Canvas is 1280×720 and scales with letterboxing (0.75× at a 960×600 window), aspect preserved | Screenshots |
| Fonts | **Problem.** System fonts (Avenir/Menlo) don't exist in the browser, so text falls back to pygame's default font. Monospace text renders smaller and isn't monospaced, and math glyphs in the menu background (∫ √ ∞ Σ) show as empty boxes | Screenshots |
| Sound | Mixer starts at 44.1 kHz; effects built in 0.25 s; music finishes building about 6.5 s after start and plays. **Not heard:** headless browsers can't verify audible output, and browsers may hold audio until the first click | `[audio]` console logs |
| Settings persistence | Survives reload, including in a cross-origin iframe, in Chromium and Firefox | localStorage read back after reload |
| Performance (6 players, 5 bots) | Chromium: 58–60 fps, worst frame ≤ 22 ms. Firefox: 54–60 fps with occasional **one-off hitches of 140–260 ms** (first-time glow-text rendering for new banners/names). Entering How to Play has a single 517 ms hitch | `[perf]` logs over 75 s of play |
| Load time | Playable menu about 7–9 s after navigation on this machine (fast connection, CDN files not yet cached) | First `[perf]` log at 12–14 s minus the 5 s window |
| Browsers | **Chromium: PASS. Firefox: PASS. Safari/WebKit: NOT TESTED.** Playwright's WebKit can't open even a blank page in this sandboxed environment, so this is a tooling limit, not a game failure | — |

## Browser-specific problems to fix before launch

1. **Fonts (required).** Bundle open-licence fonts (for example a UI sans plus a monospace such as JetBrains Mono, both SIL OFL) in `assets/fonts/` and load them with `pygame.font.Font(path)` on **both** desktop and web. This also makes Windows and Linux look like macOS. The background glyphs need a font that includes ∫ √ ∞ Σ.
2. **First-use hitches.** Pre-render the round/turn banners and player-name titles during the scene fade (cache warm-up), and pre-trace the How to Play demo curves. Hitches are 140–520 ms in the browser, and about 40–290 ms on desktop too.
3. **Desktop-only text on the web.** The menu footer says "offline · F11 fullscreen". On the web, show "click the game first to use the keyboard" instead and hide the Fullscreen toggle (itch.io has its own fullscreen button).
4. **Safari.** Must be checked by hand in real Safari, on macOS and iOS/iPadOS if mobile matters (keyboard-only text entry makes phones impractical anyway).
5. **CDN dependency.** The runtime loads from `pygame-web.github.io`. If that CDN is slow or down, the web version won't start. pygbag can self-host the runtime files alongside the game, but that adds about 22 MB to the upload (itch.io allows up to 500 MB). Worth deciding before launch.
6. **Diagnostics.** The `[turn]`/`[shot]` console logs are for testing. Gate them behind a debug flag (keep `[error]`) before release.

## Recommendation

Ship **desktop builds (macOS, then Windows) as the primary 1.0 download**. Offer the **browser version on the same itch.io page as "Play in browser"**, once fonts are bundled and it has been checked in Safari. The browser build costs little to maintain: the code differences are small and isolated in `game/web.py` plus the async loop. It also lowers the barrier for first-time players, which matters for a hot-seat party game. If Safari can't be verified in time, launch desktop-only and add the web build in a 1.0.x update. Nothing in the game needs to change to allow that.
