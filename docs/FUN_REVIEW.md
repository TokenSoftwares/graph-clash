# Fun-Factor Review (Step 4)

Date: 2026-11-06 · Branch `audit/ux` · Analysis only: no gameplay changes made.

Measurements come from `python3 tools/pacing_report.py --seeds 2`: 72 complete "3 Rounds" matches with Medium bots across Classic, Mountain and Chaos, played through the real `BattleScene`. Bots take about 5 s per turn. **Human turns will be longer** (thinking and typing), so the waiting figures below are a lower bound.

## The core loop

Read the arena → think of a curve → type it → watch the preview → adjust → fire → watch the flight → see the damage → pass the keyboard.

What's distinctive (keep it and protect it): **the weapon is a mathematical idea.** The most satisfying moment is "my curve did exactly what I imagined", for example a gaussian hop over a wall or a sine wave through a gap. The design should reward that moment above everything else.

## Measured: engineering problems

| # | Problem | Evidence | Suggested direction |
|---|---|---|---|
| E1 | **Long waits in 4–6 player games.** Time between your own turns grows with player count, and humans multiply it | Median wait **10 s (2p) → 17 s (6p)**, p90 27 s, with 5-second bot turns. With human turns of 20–40 s, a 6-player hot-seat game means about **2–3 min between turns** | Default the turn timer to 45 s when 4+ humans play; let 4+ player games use a lower turn limit (e.g. 10 per player instead of 15) |
| E2 | **Sitting out after elimination** | Time eliminated per elimination: median **74 s, max 405 s** in 6p (bot speed). With humans, an early KO in a 6-player round can mean **10–20+ minutes** of watching | Keep eliminations rare early on (tune splash and HP?), shorten late rounds (E1), and give eliminated players something small to do. Options under "Opportunities" |
| E3 | **Bot turns are mostly theatre.** Thinking, typing and aiming are 57% of bot turn time (about 2.8 s of ~5 s) | Phase breakdown: thinking 27%, typing 16%, aim hold 14%, flight 25%, resolve 18% | A "Bot speed: Normal / Fast" setting (fast = instant typing, short hold) would cut bot turns to about 2.5 s without changing gameplay |
| E4 | **Full trajectory preview removes the skill.** The default "Full" preview draws the exact path and an ✕ on the player it will hit. A patient player can edit until the ✕ lands on an enemy, every turn | AI test: with perfect information, Hard connects on **≥85%** of first shots. A human with the Full preview has perfect information. Bots are tuned to **57%** by misjudging distances, so **a careful human with Full preview will beat Hard easily**, and difficulty becomes meaningless | Make **Partial** (first 9 units) the default for battles and keep Full for Practice and as an opt-in "learning" setting. **Must be confirmed by playtests** (it changes the feel the most) |
| E5 | **Misses teach nothing in battle.** Practice reports "closest approach 4.13 units", but battle only says "miss" or "terrain" | `ShotRecord.result` values | Show "missed Euler by 1.8 units" in the shot message and history. It's the cheapest and most direct learning feedback |
| E6 | **One-third of shots end in terrain** | Outcomes: direct 44%, splash-only 15%, **terrain 34%**, out of arena 6% | Not bad by itself (craters reshape the map), but terrain hits with no splash feel like nothing happened. Pair with E5 so the shot still tells the player something |
| E7 | **Rounds ending at the turn limit** | 0% (2p), 6% (3p), **11–12% (4–6p)** of rounds; decided by HP | Acceptable, but 15 turns each × 6 players = 90 turns before the limit; see E1 |

## Feedback inventory: what happens after a hit

Present: explosion particles and shockwave, screen shake (scaled by direct/splash), floating damage number (red 28 px for direct, orange 20 px for splash), hit sound, target hurt-shake, HP bar animation, history entry "HIT Euler", and on elimination a bigger explosion, "ELIMINATED" text and a sound.

Missing, in order of value:
1. **No acknowledgement of the shot's mathematical quality.** A one-line straight shot and a clever curve that hops two walls feel identical. A short callout for genuinely notable shots (e.g. "Over the wall!" when the path rose over terrain, "Long shot! 38 units") rewards the core fantasy. Keep it rare and factual.
2. **No miss distance** (E5).
3. **Damage done this turn isn't summarised** when splash hits several players; each number floats separately.
4. **Round wins are quiet:** the round-over panel appears with no "moment". Fine for pacing, but a short winner highlight on the character before the panel would help.

## Unclear mechanics (from reading the tutorial and UI as a first-time player)

- **"The curve is anchored at you: y = f(x) − f(0)".** The single most important rule is explained only in text. A first-timer who types `y = 5` expects a flat line at height 5 and gets a flat shot at their own height. The live preview helps, but the rule should be shown visually (the local axes drawn at the player do this partly).
- **Direction:** Tab flips the direction and x becomes "distance travelled". The meaning of negative x isn't explained (it's never used).
- **Why a shot stopped:** "undefined", "left the arena" and "path too long" are now readable in Practice but terse in battle.
- **Splash vs direct:** 25 vs 10 damage, with splash radius measured "to the player's edge". The HUD never shows the radius.
- **Turn limit:** shown only as a yellow warning in the last 2 laps; new players don't know it exists until then.

## Frustrating interactions

- **Typing maths on a keyboard:** `*` is needed except for simple implicit products, `^` is on a shifted key, and brackets are needed for functions. The new error suggestions ("did you mean sin(x)?") remove most dead ends. Players who don't know function names have no picker; the `?` help is the only reference.
- **Hot-seat handover:** nothing makes the next player look up. The turn banner exists but there's no sound or colour sweep naming whose turn it is, and the bar is prefilled with that player's last equation, which they might fire by accident with Enter.
- **No mouse aiming at all.** That's correct for the game's identity, but it means touch and mobile are out of scope for 1.0.

## Opportunities for replayability (deliberately few)

Only ideas that strengthen the core identity: none of these are scheduled.

1. **Challenge puzzles (single-player):** "hit the target using only sin", "pass through both rings", "use at most 8 characters". This reuses Practice's engine, is the strongest long-term replay driver for a math game, and is natural for classrooms. Post-1.0.
2. **Arena variety:** 3 arenas plus random layouts are enough for 1.0. A 4th arena only if playtests show map fatigue.
3. **Eliminated players (E2):** let them *predict* the round winner (one click), or show a live "shot replay" of the best shot of the round. Tiny, social, and keeps them watching. Only if playtests confirm boredom.
4. **No unlocks or progression systems for 1.0.** They'd add scope without improving the core moment.

## Requires human players (cannot be measured here)

| Question | How to test |
|---|---|
| Is the Full preview too easy, and is Partial too hard for newcomers? | A/B: same pair of players, 2 matches each mode; count edits per shot, hit rate, enjoyment rating |
| Real human turn time (thinking + typing) | Time 20 turns per player across skill levels; feeds E1/E2 |
| Do new players understand the f(x) − f(0) anchoring without help? | First-time players, no explanation; note the first 3 equations they try and any confusion |
| Hard bot fairness vs humans (with each preview mode) | 5 matches vs Hard per preview mode; win rate and frustration |
| 6-player hot-seat: boredom while waiting or eliminated | Observe one full 6-human match; note phones coming out |
| Keyboard handover in hot-seat | Watch for accidental fires and "is it my turn?" moments |
| Is the glow and motion comfortable over 30–60 min? | Session diary after playing at normal monitor brightness |
| Classroom fit (teachers, ages 12–16) | One session; which functions students try; whether the help suffices |
