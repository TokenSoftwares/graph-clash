# Graph Clash — Equation Artillery

A turn-based mathematical artillery game for **2–6 players sharing one computer**. Your weapon is a function: type `y = f(x)` and your shot flies along its graph, starting from your character. Arc over walls with a parabola, slip through gaps with a sine wave, or dig out an opponent's footing and watch them fall.

- **Local multiplayer:** pass the keyboard between up to six players.
- **AI opponents:** Easy, Medium and Hard bots that aim like people: they misjudge distances and improve after a miss.
- **Destructible arenas:** three hand-shaped arena styles with random layouts; soft terrain craters, steel doesn't.
- **Match formats:** single round, 3 or 5 rounds, or first to 2 wins.
- **Practice mode and tutorial:** experiment freely with any function.

Plays offline on desktop, or in the browser. No accounts, no external art: every graphic and sound is generated in code.

© 2026 Token Softwares. All rights reserved. Third-party licences: see `assets/licenses/` and `assets/fonts/`.

---

## Install & run

Requires **Python 3.11+** and **pygame 2.5+**.

### macOS
```bash
cd graph-clash
python3 -m pip install -r requirements.txt
python3 main.py
```
If `python3` isn't found, install Python from python.org or with `brew install python`.

### Windows
```bat
cd graph-clash
py -m pip install -r requirements.txt
py main.py
```

### Run the tests
```bash
python3 -m unittest discover -s tests -t .
```

---

## How to play

1. **Play** → set up the match: add humans and bots (2–6 total), rename players, click the colour swatch to change colours, then choose the arena, rounds, AI difficulty, turn timer and preview mode.
2. A random player goes first. On your turn, type a function and press **Enter**.
3. The curve is **anchored at you**: the game draws `y = f(x) − f(0)`, with `x` measured in your firing direction. Press **Tab** to fire left.
4. A direct hit deals **25** damage, and explosions deal **10** splash damage. Players start with **100 HP**.
5. Explosions destroy soft terrain (bright-topped blocks). Steel (grey) is indestructible. If the ground under a player is destroyed, they fall, and falling off the map eliminates them.
6. Last player standing wins the round. Win a majority of rounds (best of N) to become champion. A tie after N rounds goes to sudden death.

### Supported math
`+ - * /`, powers with `^` or `**`, parentheses, implicit multiplication (`2x`, `3(x+1)`)
`sin cos tan asin acos atan sinh cosh tanh sec csc cot sqrt cbrt abs log ln log10 log2 exp floor ceil sign min(a,b) max(a,b)`
Constants: `pi`, `e`, `tau`. `y =` and `f(x) =` prefixes are optional.

If `f(0)` is undefined (e.g. `log(x)`, `1/x`), the curve starts at a tiny `x > 0` and a warning is shown. A shot stops on hitting a player, hitting terrain, leaving the arena, or reaching an undefined region or asymptote.

### Controls
| Input | Action |
|---|---|
| Typing | Enter the equation (←/→, Shift-select, Home/End, Option/Alt word jumps, Cmd/Ctrl + A/C/X/V) |
| **Enter** | Fire (only when the equation is valid) |
| **Tab** | Flip firing direction |
| **↑ / ↓** | Recall equations used earlier in the match |
| **Esc** | Pause menu (resume, restart round, settings, main menu) |
| **HISTORY** button | Shot history; click an entry to reuse it |
| **?** button | Function reference |
| **F11** / Alt+Enter | Toggle fullscreen |
| Mouse | Menus; hover the arena to read world and shooter-relative coordinates |
| Practice mode | Drag the shooter or target, use zoom −/+, toggle a wall, click suggestions |

---

## Features

- **Hot-seat multiplayer** for 2–6 players, with any mix of humans and bots
- **Three AI levels** that use the same parser, simulator and damage rules as humans:
  - Easy uses lines and parabolas, with deliberate error.
  - Medium adds sines and cubics.
  - Hard searches ~120 candidates (Gaussian bumps, |x| kinks…) that account for terrain.
- **Three arenas**: Classic Grid, Mountain Battle and Chaos Laboratory (or random each round), with randomized obstacle layouts and fair, spread-out spawns
- **Destructible cell terrain**, players falling when the ground is removed, craters, debris
- **Trajectory preview** in Full, Partial (first 9 units) or Off mode. The preview is computed by the same function as the real shot, so they are identical.
- Rounds (single, best of 3/5/7/…), scoreboard, sudden death, match statistics, rematch
- Optional turn timer, shot history with reuse, pause menu, in-game settings
- Practice sandbox with a draggable target, zoom levels, a destructible wall and closest-approach feedback
- Procedural neon visuals, particles, glow, screen shake, damage numbers, and synthesized sound effects and music
- Settings: master, music and SFX volume; fullscreen; graphics quality; and toggles for shake, particles, preview default, damage numbers and FPS. Settings are saved to `~/.graph_clash/settings.json`.

Balance values (HP, damage, splash radius, crater size, projectile speed…) live in `game/config.py`.

---

## Architecture

```
main.py                 entry point
game/                   logic (no drawing; the core modules are pure Python and unit-tested)
  config.py             all tunable constants
  math_parser.py        SAFE parser: tokenizer → ast whitelist → compiled closures (no eval/exec)
  math_engine.py        trajectory tracing: anchoring, adaptive sampling, continuous collision
  collision.py          hit tests, the single shared shot simulator, impact/damage resolution
  terrain.py            bytearray cell grid: dirt/rock/empty, carving, spawn-spot search
  arena.py              the three map generators, themes, fair spawn selection
  player.py             health, gravity/falling, animation timers
  turn_manager.py       turn order (skips the dead), round & match scoring
  bot.py                incremental (frame-sliced) AI planner
  projectile.py         delta-time animation along a trajectory
  effects.py, camera.py particles, floating text, shockwaves, screen shake
  audio.py              procedurally synthesized SFX + music (silent fallback)
  settings.py           persisted user settings
  engine.py             window, main loop, scene fades, crash guard
gfx/                    rendering helpers: theme, text/panel/glow caches, arena view & grid,
                        terrain renderer (dirty-region updates), characters, menu background
ui/                     scenes & widgets: main menu, player setup, HUD, equation bar,
                        overlays (pause/help/history/round results), settings, how-to-play, victory
modes/                  battle.py (hot-seat match), practice.py (sandbox)
tests/                  unit tests for math, projectiles/collisions/physics, turns/rounds/maps/AI
```

**Key design points**

- *Safety:* player input is tokenized, parsed with `ast.parse(mode="eval")`, checked against a whitelist (numbers, `x`, constants, `+ - * / **`, whitelisted single-name function calls) and compiled into closures. Attribute access, names, strings, lambdas, comprehensions and so on are rejected. Math errors (division by zero, domain errors, overflow, complex results) evaluate to NaN instead of raising. Length and node-count limits are enforced.
- *One simulator:* previews, real shots and every bot candidate go through `collision.simulate_shot`, so what you see is exactly what happens.
- *Continuous collision:* the path is sampled adaptively (≤ 0.15 units per step) and each step is sub-sampled every 0.06 units against terrain cells (0.25 units) and player circles, so nothing tunnels through thin walls.
- *Non-blocking:* AI planning runs as a generator with a ~5 ms per-frame budget, behind a visible "thinking" animation.
- *Resolution:* the game renders at a logical 1280×720 using `pygame.SCALED | RESIZABLE`, so resizing and fullscreen scale cleanly and mouse coordinates stay correct.
- *Robustness:* unexpected errors are logged to `~/.graph_clash/error.log` and the game returns to the main menu instead of closing.
