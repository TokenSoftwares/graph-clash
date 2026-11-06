# AI Balance — Before / After (Step 2)

Date: 2026-11-06 · Branch `release-audit`

## How the AI now aims

Bots still build ordinary equations as text, parse them with the player parser, and fire through the same simulator, collision and damage code as humans. What changed is **how they decide**:

1. **Judging distances.** Each turn a bot estimates every enemy's position with a random error: `aim_error + aim_error_per_unit × distance` (standard deviation, in grid units). It then searches for its best curve in that *believed* world: real terrain, but enemies where it thinks they are. The equation is then fired in the real world, so a misjudged distance becomes a natural near-miss rather than a scripted one.
2. **Learning from misses.** Repeated shots at an enemy that hasn't moved (and from a bot that hasn't moved) are judged more accurately, down to a floor. Learning resets when either side moves (falls, or the next round starts).
3. **Typing like a person.** Coefficients are rounded to 2 significant figures (Easy) or 3 (Medium/Hard), so the bot types `-0.053*x^2 + 1.2*x`, not `-0.05312*x^2 + 1.2047*x`. Easy and Medium sometimes fumble a number (`slip_chance`), which keeps Easy's funny misses.
4. **Smarter search.** Easy now considers every enemy (in random order) and gets a 40-candidate budget of tall arcs when nothing connects, so it can get over Chaos Lab's walls. Medium can use gaussian "hops" for its tall arcs. Hard knows every curve family: line, quadratic, sine, cubic, gaussian, abs and plateau. When two candidates score the same, the simpler curve wins.

| Profile | Easy | Medium | Hard |
|---|---|---|---|
| Position error (base + per unit of distance) | 0.7 + 0.05/u | 0.4 + 0.022/u | 0.35 + 0.02/u |
| Learning per repeat shot / floor | ×0.85 / 0.70 | ×0.80 / 0.60 | ×0.70 / 0.50 |
| Typed precision | 2 sig. figs | 3 sig. figs | 3 sig. figs |
| Number fumbles | 60% chance, ±15% | 20% chance, ±8% | none |
| Curve families | line, quad | + sine, cubic (gaussian arcs) | all 7 |
| Targeting | anyone reachable | nearest two | weakest first |

All values live in `PROFILES` in `game/bot.py`.

## Benchmark

`python3 tools/ai_benchmark.py --seeds 3 --shots 60` runs **288 complete matches** through the real `BattleScene`:

- **mirror:** 108 matches; every arena (Classic, Mountain, Chaos, Random) × every difficulty × 2, 3 and 6 players, best of 3.
- **duel:** 144 extra 2-player matches, to measure first-shooter advantage.
- **mixed:** 36 matches of Easy vs Medium vs Hard, seats rotated.
- **shots:** 540 single planned shots in fresh arenas (first shot, then a follow-up at the same stationary target).

The baseline is the original `main` code, measured with the same tool and seeds. All matches finished in both runs (none ran past 2 simulated hours).

### Mirror matches

| Difficulty | Direct-hit accuracy | Hit-or-splash | Rounds drawn | Avg turns / round | Avg match length (sim min) |
|---|---|---|---|---|---|
| Easy | 26% → **23%** | 32% → **36%** | 11% → **4%** | 43.6 → 47.6 | 10.5 → 11.4 |
| Medium | 51% → **46%** | 58% → **61%** | 3% → **2%** | 25.7 → 28.0 | 6.4 → 7.0 |
| Hard | 72% → **57%** | 75% → **69%** | 2% → **0%** | 19.1 → 23.0 | 5.3 → 6.1 |

Draw rate on **Chaos Lab**: Easy 34% → **12%**, Medium 10% → **7%**, Hard 7% → **0%**. Classic, Mountain and Random are now 0–2% for every difficulty (Mountain/Easy was 7%).

Hard direct-hit accuracy by player count (after): 2 players 64%, 3 players 49%, 6 players 59%.

### Does shooting first decide the round? (2-player duels)

| Difficulty | Rounds won by the first shooter | Draws |
|---|---|---|
| Easy | 57% → **49%** | 21% → **9%** |
| Medium | 69% → **62%** | 10% → **3%** |
| Hard | **88% → 57%** | 2% → 1% |

50% would mean shooting first gives no advantage. With alternating turns and 4 direct hits needed for a kill, some first-mover edge is built into the rules.

### Mixed matches (Easy vs Medium vs Hard)

| Difficulty | Match wins | Round wins | Direct-hit accuracy |
|---|---|---|---|
| Easy | 8% → 0% | 15% → 10% | 18% → 18% |
| Medium | 14% → **25%** | 17% → **27%** | 54% → 40% |
| Hard | 78% → 75% | 66% → 63% | 80% → 60% |

### Single planned shots (fresh arena, stationary target)

| Difficulty | First shot | Follow-up at the same target |
|---|---|---|
| Easy | 30% → 18% | 32% → 23% |
| Medium | 60% → 36% | 61% → 55% |
| Hard | 84% → **49%** | 86% → **73%** |

A bot's first shot at a new target is now an honest estimate. It "zeroes in" over the next shots the way a person does, so match accuracy is higher than first-shot accuracy.

## Trade-offs and limitations

- **Easy's direct hits fell slightly (26% → 23%)**, but it does more damage overall (hit-or-splash 32% → 36%) and draws far less. Against two stronger bots it now almost never wins a match (0/36). That fits its role as a beginner opponent for humans.
- **Medium is a bit less accurate than before (51% → 46%)**. This is deliberate: it keeps a clear step between Medium and Hard now that Hard sits in the 55–65% band. Medium actually wins more often in mixed games (14% → 25% of matches), because Hard no longer dominates.
- **Hard varies with player count**: 64% in duels, 49% in 3-player games (more distant, shifting targets), 59% overall in 6-player games. The overall 57% is within the 55–65% target. Duels sit at the top of the range.
- **Hard is still the clear favourite in mixed games (75% of matches)**, as the hardest setting should be. Against humans, it now usually misses its first shot at a new target, and the advantage of shooting first is much smaller.
- **Bots still perceive terrain perfectly** and know everyone's HP (shown in the HUD for humans too). Only enemy positions are misjudged.
- **Very long matches remain possible with 6 Easy bots.** One baseline-config match ran over 45 simulated minutes. Every round hit the turn limit and each round had a different winner, so "best of 3" kept going into sudden death until someone won twice. It always ends, but this is a match-format question (for example, a cap on sudden-death rounds) rather than an AI bug. Left unchanged pending review.
- **Bots are slightly slower to settle a round** (Hard 19 → 23 turns per round), because they miss more.
