"""Measure match pacing with bot players through the real BattleScene.

    python3 tools/pacing_report.py [--seeds N]

Reports per-turn time breakdown, waiting time between a player's turns,
time spent eliminated, how rounds end, and shot outcomes. Bots stand in for
humans, so "thinking" time is the bots' (about 2-4 s); human thinking time is unknown
and must come from playtests.
"""

from __future__ import annotations

import argparse
import collections
import os
import statistics as st
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import warnings  # noqa: E402

warnings.filterwarnings("ignore")

from game import config  # noqa: E402
from game.engine import App  # noqa: E402
from game.match import MatchConfig, ParticipantConfig  # noqa: E402
from game.settings import Settings  # noqa: E402

DT = 1 / 60
ARENAS = ("classic", "mountain", "chaos")


def play(app, n, arena, seed, difficulty="Medium"):
    import modes.battle as battle
    parts = [ParticipantConfig(f"P{i}", config.PLAYER_COLORS[i][1], True) for i in range(n)]
    b = battle.BattleScene(app, MatchConfig(parts, map_key=arena, format="rounds3", ai_difficulty=difficulty, seed=seed))
    t = 0.0
    phase_time = collections.Counter()
    turn_starts = collections.defaultdict(list)   # player -> [time]
    elim_wait = []                                # seconds from elimination to round end
    eliminated_at = {}
    rounds = []                                   # (duration, turns, by_limit, draw)
    round_start = 0.0
    last_state, last_player = None, None
    while True:
        state = b.state
        if state == "round_over" and last_state != "round_over":
            winner = b.match.round_winners[-1] if b.match.round_winners else None
            by_limit = b.turns.turn_number >= b.turn_limit
            rounds.append((t - round_start, b.turns.turn_number, by_limit, winner is None))
            elim_wait.extend(t - te for te in eliminated_at.values())
            eliminated_at.clear()
        if state in ("bot_thinking",) and (last_state != state or b.current is not last_player):
            turn_starts[b.current.id].append(t)
            last_player = b.current
        for p in b.players:
            if not p.alive and p.id not in eliminated_at and state != "round_over":
                eliminated_at[p.id] = t
        phase_time[state] += DT
        last_state = state
        b.update(DT)
        t += DT
        if state == "round_over" and b.round_overlay and b.round_overlay.age > 0.7:
            if b.match.is_over():
                break
            b._continue()
            round_start = t
            last_state = None
        if t > 3 * 3600:
            break
    waits = [y - x for times in turn_starts.values() for x, y in zip(times, times[1:]) if y - x < 600]
    outcomes = collections.Counter()
    for r in b.records:
        res = r.result
        outcomes["direct hit" if res.startswith("HIT") else "splash only" if res.startswith("splash")
                 else res] += 1
    return {"phase": phase_time, "waits": waits, "elim_wait": elim_wait, "rounds": rounds, "outcomes": outcomes,
            "turns": sum(len(v) for v in turn_starts.values()), "match_time": t}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--difficulty", default="Medium")
    args = ap.parse_args()
    app = App(Settings())
    app.settings.save = lambda *a, **k: None
    print(f"Bot difficulty: {args.difficulty}; format: 3 Rounds; arenas: {', '.join(ARENAS)}; seeds: {args.seeds}\n")
    print("| Players | Avg turn (s) | Wait between your turns (s, median / p90) | Round (min, median) | Turns/round "
          "| Rounds ending at turn limit | Time eliminated per elimination (s, median / max) | Match (min, median) |")
    print("|---|---|---|---|---|---|---|---|")
    all_outcomes = collections.Counter()
    phase_tot = collections.Counter()
    for n in (2, 3, 4, 6):
        results = [play(app, n, a, s, args.difficulty) for a in ARENAS for s in range(args.seeds)]
        turns = sum(r["turns"] for r in results)
        phase = collections.Counter()
        for r in results:
            phase.update(r["phase"])
            all_outcomes.update(r["outcomes"])
        phase_tot.update(phase)
        busy = sum(v for k, v in phase.items() if k != "round_over")
        waits = sorted(w for r in results for w in r["waits"])
        rounds = [x for r in results for x in r["rounds"]]
        elim = sorted(e for r in results for e in r["elim_wait"])
        limit = sum(1 for x in rounds if x[2])
        p90 = waits[int(0.9 * (len(waits) - 1))] if waits else 0
        print(f"| {n} | {busy / max(1, turns):.1f} | {st.median(waits):.0f} / {p90:.0f} "
              f"| {st.median(x[0] for x in rounds) / 60:.1f} | {st.median(x[1] for x in rounds):.0f} "
              f"| {100 * limit / len(rounds):.0f}% | {(st.median(elim) if elim else 0):.0f} / {(max(elim) if elim else 0):.0f} "
              f"| {st.median(r['match_time'] for r in results) / 60:.1f} |")
    total = sum(v for k, v in phase_tot.items() if k != "round_over")
    print("\nWhere turn time goes (all games):", ", ".join(
        f"{k} {100 * v / total:.0f}%" for k, v in phase_tot.most_common() if k != "round_over"))
    shots = sum(all_outcomes.values())
    print("Shot outcomes:", ", ".join(f"{k} {100 * v / shots:.0f}%" for k, v in all_outcomes.most_common()))


if __name__ == "__main__":
    main()
