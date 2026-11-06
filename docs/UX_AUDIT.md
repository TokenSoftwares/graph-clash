# UI/UX & Eye-Comfort Audit (Step 3)

Date: 2026-11-06 · Branch `audit/ux` (from `polish/fonts`) · **Analysis and proposals only: no palette or layout changes have been made.**

Screens were rendered with `tools/screenshots.py` (worst-case content: 6 players, 14-character names). Numbers come from scripts run against the real theme values. Contrast uses the **WCAG 2.x** relative-luminance formula: AA needs 4.5:1 for normal text and 3:1 for large/bold text and UI parts. Colour-blind checks simulate full-severity protanopia, deuteranopia and tritanopia (Machado et al. 2009) and compare colours by CIELAB ΔE (under ~10 is hard to tell apart; 20+ is comfortable for small markers).

| Current screens | |
|---|---|
| ![menu](ux/current_main_menu.jpg) | ![battle](ux/current_battle.jpg) |
| ![setup](ux/current_setup.jpg) | ![round over](ux/current_round_over.jpg) |
| ![victory](ux/current_victory.jpg) | ![settings](ux/current_settings.jpg) |

## What already works well

- **A dark theme with restrained brightness.** Average screen luminance is 0.02–0.05, and only 1–3% of pixels are bright, so the neon reads as accents rather than glare.
- **Main text and accents pass WCAG AA or AAA everywhere.** `TEXT` is 12.7–16.3:1; blue, green, yellow and orange are 7–15:1; red, purple and pink are 4.5–7:1.
- **Clear button hierarchy.** One green primary action per screen (PLAY, START MATCH, FIRE, NEXT ROUND, REMATCH), red for destructive actions, ghost style for back.
- **Players aren't identified by colour alone.** Names are shown above characters and on HUD cards.
- **Some comfort controls already exist:** screen shake, particles and damage numbers can each be turned off; Graphics quality "Low" removes most glow.
- **Bundled fonts (Step 2) give one consistent look on every platform.** Inter for UI, JetBrains Mono for equations. **This is a visible change from Avenir Next on macOS and needs your sign-off.**

## Findings

| # | Area | Finding | Evidence | Severity |
|---|---|---|---|---|
| F1 | Contrast | `TEXT_FAINT` (88,96,138) is used for 11 pieces of text players need: input placeholder, keyboard hints, "BOT" tag, results-table headers, "first to 2", setup hints, history hint, arena scale label | **2.5–3.3:1**: fails AA for small text everywhere and fails 3:1 on lighter panels | High |
| F2 | Colour vision | Default player colours, in seat order Red, Blue, Green, Yellow, Purple, Orange. Under **deuteranopia** (about 5% of men) **Blue and Purple collide (ΔE 2)**, and Red/Green and Yellow/Orange are both ΔE 15. Trajectory previews and trails use colour only | Worst ΔE for 2/3/4/5/6 players: 65 / 15 / 15 / **2** / **2** | High |
| F3 | Font size | 37 text calls use 9–12 px at the 1280×720 base resolution, including the "BOT" tag (9 px), keyboard hints (12 px), history row headers (11 px) and the arena scale label (11 px). In a windowed game on a laptop these are tiny | Size inventory: 9 px ×2, 11 px ×20, 12 px ×16, 13 px ×24 | Medium |
| F4 | Motion | **Nothing reduces continuous motion** beyond shake and particles. Always moving: menu grid scroll, 22 drifting symbols, 4 animated curves with travelling glow dots, title bob, active-card pulse, FIRE-button pulse, aim pulse, idle character bob, dashed preview "marching ants", urgent-timer pulse, banners sliding in, victory avatar bob | 14 continuous animation sources found | Medium |
| F5 | Background distraction | Menu curves and symbols pass **behind the menu buttons and title**, and symbols overlap each other ("cos" + "f(x)") | See menu screenshot | Medium |
| F6 | Neon intensity | Glow titles use a pure-white core plus additive halo (the brightest thing on screen). Saturated neon green (80,255,170) is reused for valid-equation text, FIRE glow, player Green and the Classic terrain top, so status colour and player identity mix | 3% of battle pixels are saturated neon | Low–Medium |
| F7 | Colour semantics | Status colours double as player colours: red = error/danger and player Red; green = OK/FIRE and player Green; yellow = warning and player Yellow and round-win pips. Error text can look like "the red player's" message | Code review | Low |
| F8 | HUD clarity | 6 cards fit, but long names are cut at about 11 characters ("Wolfgang M…"). The HP number is 13 px mono. Turn order isn't shown (who's next). The timer ring is clear | Screenshots | Low |
| F9 | Victory screen | On a shared victory, the crown avatar still appears | Results-screen code | Low |
| F10 | Accessibility gaps | No UI scale option, no reduced-motion option, no colour-blind aid. Hot-seat also means one keyboard: there are no remappable keys (Tab/Enter/Esc only, which is acceptable) | — | Medium |

## Proposals (for your approval; nothing applied yet)

Ordered by value for effort. "Identity impact" says how much the recognisable neon look changes.

| # | Proposal | Fixes | Effort | Identity impact |
|---|---|---|---|---|
| **P1** | Raise `TEXT_FAINT` to **(126,136,180)**: 4.5:1 on light panels, 5.7:1 on the background. One constant | F1 | XS | None: same hue, slightly lighter |
| **P2** | **Reorder default player colours** to Blue, Orange, Red, Cyan, Yellow, Pink. Same 8 colours, players can still choose any | F2 | XS | None |
| **P3** | **Per-player shape markers** (circle, triangle, square, diamond, star, plus) on the character, HUD card, preview end-marker and trail dashes, so colour is never the only cue | F2, F7 | M | Low: small glyphs |
| **P4** | **Reduce motion** setting: static menu background (no scroll, drift or glow dots), no pulses or bobbing, banners fade instead of slide, preview dashes static, shake off. Defaults to off | F4 | S–M | None when off |
| **P5** | **Calmer menu background:** half the symbols, about 45% dimmer curves and symbols, a soft dark panel behind the button column, no glow dots crossing behind buttons. Preview below | F5 | S | Low: still the same animated graph backdrop |
| **P6** | **Minimum text size of 13 px** for anything a player must read (BOT tag 9→11 px bold, hints 12→13 px, history headers 11→13 px, scale label 11→12 px). Plus an optional **UI text size: Normal / Large** setting (×1.15) | F3 | S (sizes), M (setting) | None |
| **P7** | Soften glow titles slightly: core from pure white to `TEXT` (226,232,255) and halo about 25% weaker, behind a "Glow intensity: Full / Soft" choice that defaults to Full. Lowers halation for long sessions | F6 | XS | Low (default unchanged) |
| **P8** | Separate status colours from player colours: errors use a dedicated coral red with an ⚠ prefix, "Ready" uses a check mark, so meaning doesn't rely on colour | F7 | S | None |
| **P9** | HUD: show **next player** (a small "next: ▸ Euler" under the turn number), allow 2-line names on cards, hide the crown on shared victories | F8, F9 | S | None |

**Not recommended:** replacing the palette (no 6-colour palette is safe for every type of colour blindness, and the neon palette is the game's identity), light themes, or removing glow altogether.

### Previews

**P1: faint text** (HUD and equation bar, current vs proposed):

![faint text](ux/proposal_faint_text.jpg)

**P5: calmer menu background** (the dark panel in this preview is a rough mock-up; the final one would end above the footer):

![calm menu](ux/proposal_calm_menu.jpg)

**P2: default colour order**, normal vision and simulated deuteranopia. Worst-case ΔE improves from 65/15/15/2/2 to **90/31/25/15/12** for 2–6 players. Orange vs Yellow (P2/P5) remains the weakest pair, which is why P3 matters:

![colour order](ux/proposal_colour_order.jpg)

## Decisions needed from you

1. **Fonts:** keep Inter + JetBrains Mono (already on `polish/fonts`), or try a different OFL face closer to Avenir Next (for example Nunito Sans)?
2. **Which proposals to implement:** suggested batch is **P1 + P2 + P5 + P6 (sizes only) + P9** (all small, low risk). Then **P3 + P4** as a second batch, since they're larger and benefit from playtesting.
3. **P7 (glow) and P8 (status colours)** are taste decisions: approve, adjust or skip.

## Needs human eyes (can't be measured here)

- Comfort over a 30–60 minute session on a real monitor, at the brightness players actually use.
- Whether the bundled fonts feel "Graph Clash" enough.
- Readability from a couch distance when the game is on a TV (hot-seat parties).
- Real colour-blind players checking P2/P3 (simulation is an approximation).
