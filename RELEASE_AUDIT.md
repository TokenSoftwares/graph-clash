# Graph Clash — Release Audit (Phase 1)

Date: 2026-11-06 · Version audited: 1.0.0 · Branch: `release-audit` (baseline snapshot on `main`, commit `15fd28d`)

Environment: macOS (Darwin 23.5), Python 3.12.6, pygame 2.6.1 / SDL 2.28.4.

## How this was verified

| Method | Scope |
|---|---|
| Full source read | All 41 modules (~6,000 lines): engine, parser, tracer, collision, terrain, player physics, turns, bots, arenas, effects, audio, settings, every scene and widget |
| Existing unit tests | 42 tests, all passing before any change |
| Parser fuzzing | ~100 hand-written hostile inputs + 4,000 random expressions, each parsed, evaluated and traced |
| Headless match simulation | 36 complete bot-only matches: 2 / 3 / 6 players × Classic / Mountain / Chaos / Random × Easy / Medium / Hard, 30 s turn timer, rendering included |
| Spawn analysis | 900 generated arenas (3 maps × 300 seeds) × 2 / 4 / 6 players |
| Scripted UI flows | Real input events (mouse + keyboard) posted through the app loop with errors made fatal (`GRAPH_CLASH_STRICT=1`): menu keyboard navigation, every menu screen, setup (add players to 6, every option cycler), pause → settings → toggles, restart round, quit-confirm, practice (type, fire, zoom, wall, drag) |
| Real window smoke test | Menu, bot battle and practice rendered in a real macOS window with strict errors |

**Not verified in this phase:** sound output by ear, fullscreen/resize behaviour in a real window, human-vs-human feel, Windows, packaged builds.

## Verified working

- **Equation safety**: no `eval`/`exec`; whitelist AST compiler. 0 crashes across all fuzz input. Overflow, NaN, complex results, domain errors and huge literals all become "undefined" safely. Length (160 chars) and complexity (160 AST nodes) limits hold. No slow traces (>50 ms) found.
- **Preview = actual shot**: preview, human shots and bot shots all go through the single `simulate_shot` function; fired shots are re-simulated against the same world state. Verified identical point-for-point (new test).
- **Collision**: continuous sub-sampling (0.06 units) prevents tunnelling; shooter excluded from own hit test; indestructible rock respected.
- **Destructible terrain and falling**: craters carve dirt only; players fall and land, and are eliminated when they fall off the map.
- **Match flow**: all 36 simulated matches reached a champion; no stuck states, no timeouts misfiring. Turn limits, HP-tiebreak, draws and sudden death all exercised.
- **2–6 players**: setup enforces limits; unique colours; duplicate names de-duplicated.
- **Spawns**: in 900 arenas, no overlapping spawns, none inside terrain, none unsupported; minimum separation 3.0 units.
- **Error containment**: any exception inside a scene is logged and returns the player to the menu instead of closing the game.
- **Settings**: load is defensive against corrupt/hostile JSON; values clamped; saved on "Done" and on exit.
- **Performance**: steady frames well under 16 ms in simulation. One ~290 ms first-frame hitch when a battle starts (cache warm-up, hidden by the scene fade) and ~40 ms for each first-time turn banner.
- **Post-match statistics screen already exists** (rounds, damage, hits/shots, accuracy, KOs, rematch / change setup / menu).

## Confirmed bugs

| ID | Priority | Bug | Status |
|---|---|---|---|
| B1 | **Critical** | Holding Enter (OS key-repeat) carries over between screens. Reproduced: holding Enter on **NEXT ROUND** makes the next player **fire their previous equation** without meaning to. The same mechanism can skip the results screen (Enter = Rematch) and start a match straight from the menu. | **Fixed** |
| B2 | High | **Restart Round** did not undo the aborted round's stats (shots, hits, damage, KOs) or its shot-history entries, so post-match accuracy was wrong. Reproduced. | **Fixed** |
| B3 | High | **Practice mode ignored typing** until the player clicked the equation box (the box was never focused on entry). Reproduced. | **Fixed** |
| B4 | Medium | The **"Trajectory preview (default)"** setting only applies to the first match setup of a session; after that the remembered setup always overrides it. | **Fixed** (Step 1) |
| B5 | Medium | **Pause and Help freeze the turn timer**, so timed matches can be stalled indefinitely. | **Fixed** (Step 1) |
| B6 | Medium | Misleading equation messages: `sinx` → "Unknown name 'sinx'" (should suggest `sin(x)`); `x2` similar; very large constants (`y = 1e10`) report "undefined at x = 0"; `1.2.3` is silently read as `1.2*.3`. | **Fixed** (Step 1) |
| B7 | Medium | The help says `1/x` works ("starts at a tiny x > 0"), but in practice it always fizzles at once (the start is too steep). | **Fixed** (Step 1) |
| B8 | Low | The practice result line shows internal codes, e.g. "(out)". | **Fixed** (Step 1) |
| B9 | Low | `damage_dealt` counts overkill damage (a 25 hit on a 5 HP player counts as 25). | **Fixed** (match formats) |
| B10 | Low | The glow-title cache is unbounded; it grows slowly with each distinct name/colour title over a long session. | Open |

## Gameplay / balance findings (measured bot-vs-bot)

| Difficulty | Direct-hit rate | Notes |
|---|---|---|
| Easy | 24% | Good "misses often" feel. On Chaos Lab it frequently cannot reach anyone → turn-limit draws (3 of 4 rounds drawn in one match) |
| Medium | 59% | Reasonable |
| Hard | **84%** | Too accurate: in 2-player Hard matches the bot that shoots first usually wins. Needs deliberate, human-like error (Phase 4) |

Bots use exactly the same parser, simulator and collision as humans (verified by reading and by test). They do read exact enemy positions, which humans can only estimate visually; this is acceptable, but Hard's lack of any noise is what makes it feel unfair.

## Suspected risks (not reproduced)

| Risk | Priority | Notes |
|---|---|---|
| Fullscreen toggle on macOS with `SCALED` | Medium | Uses `toggle_fullscreen()`; not exercised in a real window yet |
| `error.log` growth | Low | If a scene failed every frame, the log would grow without limit |
| Music synthesis thread | Low | Built on a daemon thread; exceptions are swallowed, so worst case is silence |
| Settings/log location | Medium (release) | `~/.graph_clash/` works but isn't the platform convention (macOS: `~/Library/Application Support`, Windows: `%APPDATA%`). Needed for Phase 6 |
| Accuracy definition | Low | Accuracy counts direct hits only; splash damage counts as a miss. Should be stated on the stats screen |

## Missing for public release

| Item | Priority |
|---|---|
| Standalone builds (macOS .app, Windows .exe) + reproducible build script | High |
| LICENSE, credits, asset-license note (all assets are procedurally generated — easy) | High |
| CHANGELOG, release README / itch.io page text | Medium |
| Platform user-data directory for settings and logs | Medium |
| Mid-match "Restart match" option (pause menu only has restart *round*) | Low |

## Fixes applied in this phase

1. **B1** — `game/engine.py`: the app tracks held Enter / Keypad-Enter / Escape keys and drops OS auto-repeat for them (cleared on key-up and when the window loses focus). Every press still works, and typing, Backspace, arrows and Tab still repeat normally.
2. **B2** — `modes/battle.py`: stats and history length are snapshotted at round start and restored by Restart Round.
3. **B3** — `modes/practice.py`: the equation box is focused on entry.

Regression tests: `tests/test_release.py` (10 tests). The three B-fix tests **fail on the original code and pass on the fixed code**. Full suite: **52 tests, all passing.**

## Recommended upgrade order

1. **Phase 2 quick fixes** (small, low-risk): B4–B9, friendlier parser messages (`sinx` → "did you mean sin(x)?"), bound the title cache and error log, freeze-proof timer policy.
2. **Phase 4 AI balance**: add calibrated human-like error to Hard (target ~55–65% direct hits), plus a fallback for Easy to lob shots on Chaos so rounds don't stall into draws. Highest gameplay value.
3. **Phase 6 release plumbing**: user-data directory, version/credits/license/changelog, PyInstaller macOS build + documented Windows build. Required before itch.io.
4. **Phase 5 UX polish**: restart-match option, clearer accuracy wording, better first-time guidance in battle.
5. **Phase 3 combat juice**: most effects already exist (trails, glow, particles, shake, damage numbers, death animation, confetti). Refine rather than add.
6. **Phase 7**: final checklist (`RELEASE_CHECKLIST.md`) with PASS / FAIL / NOT TESTED.

---

## Update — Steps 1 & 2 (gameplay fixes, AI balance)

### Step 1 — gameplay fixes

| Item | Change |
|---|---|
| B4 preview setting | Settings now stores a **Full / Partial / Off** preview mode and is the single source of truth. Match Setup reads it every time and writes changes back, a rematch follows it, and changing it from the in-game Settings applies to the current match straight away. Old settings files are migrated: `trajectory_preview: false` becomes `Off`. |
| B5 timer policy | **Help and History are reference panels: the match and the turn clock keep running** while they're open, with a visible "Ns left" notice above Help. **Pause (and Settings opened from it) is a true pause:** the clock stops, and in timed matches the arena is hidden while paused, so pausing can't be used to plan a shot. |
| B6 error messages | Specific suggestions: `sinx` → "did you mean sin(x)?", `x2` → "x^2 or 2*x?", `xx` → "x*x?", `sin x` → "sin needs brackets", plus messages for unbalanced brackets, leading/trailing operators, `1.2.3`, `|x|`, `[ ]`, `%`, `<`, single-letter variables other than x, empty brackets, and numbers too large to draw. |
| B7 `1/x` | Help and How to Play now say curves that blow up at 0 fizzle and suggest `1/(x + 1)`. The equation bar warns "Too steep at the start" for any shot that would fizzle at once. |
| B8 practice text | Practice misses read "left the arena", "curve became undefined" and so on. |

### Step 2 — AI balance

Bots now misjudge enemy positions (more at long range), plan in that believed world, type rounded coefficients, and correct after misses. Easy gained the ability to arc over obstacles. Headline results, 288 benchmark matches against the original code:

| | Before | After |
|---|---|---|
| Hard direct-hit accuracy | 72% | **57%** |
| Hard: rounds won by first shooter (duels) | 88% | **57%** |
| Easy rounds drawn (Chaos Lab) | 34% | **12%** |
| Easy / Medium / Hard accuracy | 26 / 51 / 72% | 23 / 46 / 57% |

Full tables, method and trade-offs: [`docs/AI_BALANCE.md`](docs/AI_BALANCE.md). Reproduce with `python3 tools/ai_benchmark.py`.

### Tests

- New `tests/test_timer_settings.py` (12 tests): clock runs during Help; timeout still fires during Help; clock frozen while paused and in Settings; arena hidden only in timed pauses; preview-mode persistence, migration and invalid values; setting applies across matches, to rematches and mid-match; parser suggestions; `1/x` flagged.
- New `tests/test_ai.py` (10 tests): bot output is valid player input; perception never moves real players; with perfect perception Hard nearly always connects (proving misses come from judgement, not forced errors); rounding; Easy < Medium < Hard first-shot ordering with Hard < 80%; bounded learning that resets when targets move; Easy clears a wall.
- **Full suite: 72 tests, all passing.**

### New limitations noted

- ~~Very long 6-player matches are possible~~ — resolved in the next update (bounded match formats).
- The pause cover only applies to timed matches. Untimed games keep the old dimmed pause, since there's no clock to exploit.

---

## Update — Match formats (Task 1)

"Best of N" with open-ended sudden death has been replaced by **bounded formats**, chosen under **Match format** in Match Setup:

| Format | Rounds | Champion |
|---|---|---|
| Single round | 1 | Round winner |
| 3 Rounds | at most 3 (ends early once nobody can catch up) | Most round wins |
| 5 Rounds | at most 5 (ends early once nobody can catch up) | Most round wins |
| First to 2 wins | at most 5 | First to 2 wins, otherwise most round wins |

**Tiebreakers** (all formats): round wins → damage dealt → KOs → direct hits. If every statistic is equal, the results screen shows a **shared victory** rather than inventing a winner. The results screen names the format and, when a tiebreak decided it, which statistic and the values (e.g. "decided by damage dealt (140 vs 120)").

- Damage dealt no longer counts overkill (B9), since it now breaks ties.
- Rules are shown under the options in Match Setup, and on a new **Matches** page in How to Play. The HUD shows `ROUND n / max`, and the last round gets a "FINAL ROUND" banner.
- Removed options: Best of 2, 4, 6, 7, 8, 9 and 10, and sudden death. Single round is kept.
- Measured (108 bot matches, all arenas and difficulties): at most 3 rounds per "3 Rounds" match. The longest 6-player match is 20 simulated minutes, down from 45+ with 6 rounds before. 1 of 108 ended in a complete statistical tie.
- Tests: `tests/test_match_formats.py` (every format × 2–6 players × mixed human/bot ends within its round cap and renders; overkill excluded; setup cycler and rules), plus rewritten `TestMatchState` in `tests/test_turns.py`. **80 tests, all passing.**
