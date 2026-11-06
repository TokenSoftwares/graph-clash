# Graph Clash 1.0 — Release Checklist (release candidate 1)

Date: 2026-11-07 · Branch `release/1.0` · Version `1.0.0`

Built from `release-audit` + `polish/fonts` + `fix/readability` + `fix/audio` (audio approved by the owner's listening test) + `browser-investigation` + `audit/ux` (docs/tools only). **Nothing has been published.**

Legend: **PASS** verified here · **FAIL** verified broken · **NOT TESTED** couldn't be verified in this environment · **OPEN** needs a decision or action by the owner.

## Automated tests

| Item | Status | Evidence |
|---|---|---|
| Full suite, pygame 2.6.1 | **PASS** | 119 tests |
| Full suite, pygame-ce 2.5.8 (browser library) | **PASS** | 119 tests |
| Audio regression (levels, clicks, loop, mix budget, real captured mix, shutdown) | **PASS** | `tests/test_audio.py` on both libraries |
| Licences/notices/version consistency | **PASS** | `tests/test_release_files.py` |

## Gameplay (desktop, macOS)

| Item | Status | Evidence |
|---|---|---|
| Launch via `python3 main.py` | **PASS** | Starts, no errors |
| Full bot matches, every arena × difficulty × 2/3/6 players | **PASS** | Earlier benchmarks: 288 matches, none stuck; formats cap rounds |
| 6-bot Hard match in a real window with real audio | **PASS** | About 57 fps, 48 kHz mixer, music on, clean mixer shutdown |
| Match formats (Single / 3 / 5 / First to 2), tiebreaks | **PASS** | Unit and scene tests |
| Practice, How to Play, Settings, pause, restart, quit to menu | **PASS** | Scripted UI flows and tests |
| Human vs human and human vs Hard (feel, fairness) | **NOT TESTED** | Needs human playtests |
| Windows desktop | **NOT TESTED** | No Windows machine here |

## Audio

| Item | Status | Evidence |
|---|---|---|
| No clipping, even at 100% volume pile-ups | **PASS** | Captured mix: 0 clipped samples (was 50–454) |
| No click tails / note-restart clicks / music ticks | **PASS** | `tools/audio_diagnostics.py` |
| Owner listening test (speakers + headphones, desktop) | **PASS** | Owner approved |
| Browser audio: starts after first click, 85 ms buffer | **PASS** | Chromium + Firefox: `suspended` → `running`, 4096 @ 48 kHz |
| Browser audio heard by ear (no dropouts in a 6-player match) | **NOT TESTED** | Headless browsers have no audio output; please listen once in Safari or Chrome |

## Browser (HTML5 build)

| Item | Status | Evidence |
|---|---|---|
| itch.io upload zip built | **PASS** | `build/web-stage/graph_clash/build/web.zip`, 791 KB: `index.html`, favicon, game `.apk` (game code, fonts, licences; no tests, docs, caches) |
| Exact zip runs when served from an itch.io-style host (`*.itch.zone`) | **PASS** | `tools/web_rc_check.py`, Chromium and Firefox |
| No diagnostics in the console by default; `?debug=1` enables them | **PASS** | Both browsers |
| Settings saved on change and after reload; blocked storage handled | **PASS** | Both browsers |
| Cross-origin iframe embed (like itch.io): keyboard and settings | **PASS** | Both browsers |
| 6-player battle performance | **PASS** | Chromium 60 fps, worst frame 17 ms; Firefox 58 fps average, worst 67–107 ms at match/round start |
| Safari / iOS | **NOT TESTED** | Can't be automated here |
| Runtime CDN dependency (pygame-web.github.io, pygbag 0.9.3) | **OPEN** (accepted) | Self-hosting isn't supported by pygbag 0.9.3; desktop builds are the fallback |
| Real upload to itch.io as a private draft, then tested | **NOT TESTED** | Needs your approval to upload |

## UI & readability

| Item | Status | Evidence |
|---|---|---|
| Bundled fonts (Inter, JetBrains Mono); every symbol renders | **PASS** | Font tests on pygame and pygame-ce |
| Faint text WCAG AA (≥ 4.5:1) | **PASS** | `tests/test_readability.py` |
| Colour-blind-safer default colour order | **PASS** | Worst-case ΔE 2 → 12–15 for 5–6 players |
| No overflow with 6 players and 14-character names | **PASS** | `tools/screenshots.py` |

## Licences, credits, metadata

| Item | Status | Evidence |
|---|---|---|
| Font licences shipped (OFL) | **PASS** | `assets/fonts/OFL-*.txt` inside the build |
| Third-party notices (pygame, pygame-ce, SDL, FreeType, Python, pygbag) + LGPL-2.1 text | **PASS** | `assets/licenses/`, inside the build |
| `CREDITS.md`, `CHANGELOG.md`, version 1.0.0 | **PASS** | Repo root |
| **Game licence terms** | **OPEN** | `LICENSE.txt` drafted as "© 2026 Token Softwares, all rights reserved (proprietary)". **Please confirm, or choose other terms** |
| README names "Math Wars (Roblox)" and "Graphwar" as inspiration | **OPEN** | Trademark caution: rephrase or remove before making anything public (the README isn't in the web build) |

## Remaining before public release

1. **Owner decisions:** confirm the game licence; decide on the README inspiration wording; write the itch.io page text, screenshots and price/"name your own price".
2. **Listen once in a real browser** (Safari and/or Chrome) to a 6-player match: no dropouts, music plays after the first click.
3. **Upload `web.zip` to itch.io as a private draft** (your approval needed) and test there in Safari, Chrome and Firefox.
4. **A short human playtest** (2 players and vs Hard), to catch anything bots can't.
5. **Desktop downloads (optional for launch):** macOS app (PyInstaller, plus a code-signing decision) and a reproducible Windows build tested on real Windows. Not started; the browser build can launch first.
6. **Known limitation:** match/round start can take 70–110 ms in Firefox (arena generation in one frame), the only moment a brief audio gap is possible.
