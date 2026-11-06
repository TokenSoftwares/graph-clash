# Changelog

## 1.0.0 — release candidate

First public release by Token Softwares.

### Gameplay
- Equation artillery for 2–6 players in local hot-seat, with Easy / Medium / Hard bots, three destructible arenas (plus random layouts), Practice mode and How to Play.
- **Match formats:** Single round, 3 Rounds, 5 Rounds, First to 2 wins (5 rounds at most). Ties are broken by damage dealt, then KOs, then direct hits.
- **AI:** bots misjudge distances like a person and improve after misses. Hard about 57% direct hits (was 72%); shooting first no longer decides most Hard duels (88% → 57%).
- The turn clock keeps running while Help is open. Pause stops it, and hides the arena in timed matches.

### Fixes
- Holding Enter no longer fires the next player's shot or skips screens.
- Restart Round correctly undoes that round's statistics.
- Practice mode accepts typing immediately.
- The trajectory-preview setting (Full / Partial / Off) now applies to every match.
- Friendlier equation errors with suggestions (e.g. `sinx` → "did you mean sin(x)?").
- Damage dealt no longer counts overkill.

### Audio
- No more clipping when effects overlap (a mix limiter keeps the output under -1 dBFS).
- Click-free sound starts and endings; softer typing and error sounds.
- Smoother, seamless music loop.
- 48 kHz mixer (no resampling on most devices); larger audio buffer in the browser to prevent dropouts.

### Visuals & readability
- Bundled fonts (Inter, JetBrains Mono) for the same look on every platform. Math symbols always render.
- Hint text meets WCAG AA contrast.
- Default player colours ordered to be distinguishable by colour-blind players.
- No more text-rendering stutters (cached titles, background warm-up).

### Browser version
- Playable in the browser (pygbag). Settings are saved in the browser and kept even if storage is blocked; browser-specific controls and text.
