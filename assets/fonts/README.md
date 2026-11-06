# Bundled fonts

| File | Family | Version | Source | License |
|---|---|---|---|---|
| `Inter-Regular.ttf`, `Inter-SemiBold.ttf` | Inter (static TTF, "extras/ttf") | 4.1 | https://github.com/rsms/inter/releases/tag/v4.1 | SIL Open Font License 1.1 — `OFL-Inter.txt` |
| `JetBrainsMono-Regular.ttf`, `JetBrainsMono-Bold.ttf` | JetBrains Mono | 2.304 | https://github.com/JetBrains/JetBrainsMono/releases/tag/v2.304 | SIL Open Font License 1.1 — `OFL-JetBrainsMono.txt` |

Files are unmodified copies of the upstream releases. The OFL permits bundling with commercial
software; the license text must ship with the fonts (it does: these `.txt` files are packaged
alongside them). Inter covers every non-ASCII symbol the game draws (π √ ∑ ∫ ∞ Δ ² ³ · → ← × ÷ −),
checked by `tests/test_fonts.py`.
