"""Headless AI benchmark for Graph Clash.

Plays complete bot-only matches through the real BattleScene (same parser,
simulator, collision, terrain and turn rules as human games) and reports
accuracy, win rates, draws and match length.

Usage (from the project root):
    python3 tools/ai_benchmark.py                  # default suite
    python3 tools/ai_benchmark.py --seeds 4 --json out.json
    python3 tools/ai_benchmark.py --root /path/to/other/checkout

Suites:
  mirror  - every arena x difficulty x player count (2, 3, 6), all bots same difficulty
  mixed   - 3 bots (Easy, Medium, Hard) per match, seats rotated, every arena
  duel    - extra 2-player mirror matches (4x seeds) to measure first-shooter advantage
  shots   - single-shot accuracy: one planned shot per scenario, no match dynamics
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import random
import sys
import time
from collections import defaultdict

ARENAS = ("classic", "mountain", "chaos", "random")
DIFFICULTIES = ("Easy", "Medium", "Hard")
PLAYER_COUNTS = (2, 3, 6)
SIM_DT = 1 / 60
MAX_SIM_SECONDS = 60 * 120


def _setup(root: str) -> None:
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    os.environ["GRAPH_CLASH_STRICT"] = "1"
    import warnings
    warnings.filterwarnings("ignore")
    sys.path.insert(0, root)
    os.chdir(root)


_APP = None


def _app():
    global _APP
    if _APP is None:
        from game.engine import App
        from game.settings import Settings
        _APP = App(Settings())
        _APP.settings.save = lambda *a, **k: None
    return _APP


def play_match(job: dict) -> dict:
    """Play one full match. job: arena, difficulties (one per seat), seed, rounds."""
    _setup(job["root"])
    import modes.battle as battle
    from game import bot as bot_mod
    from game import config
    from game.match import MatchConfig, ParticipantConfig

    app = _app()
    diffs = job["difficulties"]
    real_planner = bot_mod.BotPlanner

    def planner_factory(b, players, terrain, bounds, difficulty="Medium", rng=None, **kw):
        return real_planner(b, players, terrain, bounds, diffs[b.id], rng, **kw)

    battle.BotPlanner = planner_factory
    try:
        parts = [ParticipantConfig(f"{d[0]}{i}", config.PLAYER_COLORS[i][1], True) for i, d in enumerate(diffs)]
        cfg = MatchConfig(parts, map_key=job["arena"], format=job["format"], ai_difficulty=diffs[0],
                          turn_timer=0, seed=job["seed"])
        scene = battle.BattleScene(app, cfg)
        starters = [scene.turns.current.id]
        rounds = []
        frames = 0
        round_turns = []
        while frames < MAX_SIM_SECONDS / SIM_DT:
            scene.update(SIM_DT)
            frames += 1
            if scene.state == battle.ROUND_OVER and scene.round_overlay and scene.round_overlay.age > 0.7:
                round_turns.append(scene.turns.turn_number)
                if scene.match.is_over():
                    break
                scene._continue()
                starters.append(scene.turns.current.id)
        stuck = not scene.match.is_over()
        winners = list(scene.match.round_winners)
        per_seat = []
        for p in scene.players:
            splash = sum(1 for r in scene.records if r.player_id == p.id and r.result.startswith("splash"))
            per_seat.append({"difficulty": diffs[p.id], "shots": p.shots, "hits": p.hits, "splash": splash,
                             "damage": p.damage_dealt, "kills": p.kills, "round_wins": scene.match.wins[p.id]})
        return {
            "suite": job["suite"], "arena": job["arena"], "difficulties": diffs, "seed": job["seed"],
            "players": len(diffs), "round_winners": winners, "starters": starters[:len(winners)],
            "round_turns": round_turns, "champion": scene.match.champion(scene.players), "stuck": stuck,
            "sim_seconds": frames * SIM_DT, "seats": per_seat,
        }
    finally:
        battle.BotPlanner = real_planner


def shot_scenarios(job: dict) -> dict:
    """Single planned shots in fresh arenas (2 players, bot vs. stationary enemy)."""
    _setup(job["root"])
    import inspect
    from game import config
    from game.arena import build_arena, choose_spawns
    from game.bot import BotPlanner
    from game.collision import simulate_shot
    from game.math_engine import END_PLAYER
    from game.math_parser import parse_equation
    from game.player import Player

    has_memory = "memory" in inspect.signature(BotPlanner.__init__).parameters
    out = defaultdict(lambda: [0, 0, 0, 0])  # first-shot hits, first shots, follow-up hits, follow-ups
    for seed in range(job["seed"], job["seed"] + job["count"]):
        rng = random.Random(seed)
        arena = build_arena(job["arena"], seed)
        spawns = choose_spawns(arena.terrain, 2, rng)
        for diff in DIFFICULTIES:
            players = [Player(i, f"P{i}", (255, 255, 255), is_bot=True, x=x, y=y) for i, (x, y) in enumerate(spawns)]
            memory = {}
            for shot in range(2):
                kw = {"memory": memory} if has_memory else {}
                planner = BotPlanner(players[0], players, arena.terrain, config.WORLD_BOUNDS, diff,
                                     random.Random(seed * 7 + shot), **kw)
                text, direction = planner.run_to_completion()
                traj = simulate_shot(parse_equation(text), (players[0].x, players[0].y), direction, 0, players,
                                     None if False else arena.terrain, config.WORLD_BOUNDS)
                hit = traj.end_reason == END_PLAYER and traj.hit_player == 1
                if hasattr(planner, "observe"):
                    planner.observe(traj)
                rec = out[diff]
                if shot == 0:
                    rec[0] += hit
                    rec[1] += 1
                else:
                    rec[2] += hit
                    rec[3] += 1
    return {"suite": "shots", "arena": job["arena"], "results": dict(out)}


def build_jobs(root: str, seeds: int, suites: list) -> list:
    jobs = []
    for s in range(seeds):
        if "mirror" in suites:
            for n in PLAYER_COUNTS:
                for arena in ARENAS:
                    for d in DIFFICULTIES:
                        jobs.append({"root": root, "suite": "mirror", "arena": arena, "difficulties": [d] * n,
                                     "seed": 1000 * s + n * 10 + ARENAS.index(arena), "format": "rounds3"})
        if "duel" in suites:
            for rep in range(4):
                for arena in ARENAS:
                    for d in DIFFICULTIES:
                        jobs.append({"root": root, "suite": "duel", "arena": arena, "difficulties": [d] * 2,
                                     "seed": 9000 + 1000 * s + 100 * rep + ARENAS.index(arena), "format": "rounds3"})
        if "mixed" in suites:
            for arena in ARENAS:
                for rot in range(3):
                    order = [DIFFICULTIES[(i + rot) % 3] for i in range(3)]
                    jobs.append({"root": root, "suite": "mixed", "arena": arena, "difficulties": order,
                                 "seed": 5000 + 1000 * s + 10 * rot + ARENAS.index(arena), "format": "rounds3"})
    return jobs


def pct(a, b) -> str:
    return f"{100 * a / b:.0f}%" if b else "-"


def summarize(results: list, shot_results: list) -> str:
    lines = []
    mirror = [r for r in results if r["suite"] == "mirror"]
    mixed = [r for r in results if r["suite"] == "mixed"]
    stuck = sum(r["stuck"] for r in results)
    lines.append(f"Matches: {len(results)} ({len(mirror)} mirror, {len(results) - len(mirror) - len(mixed)} duel, {len(mixed)} mixed), unfinished within 2 sim-hours: {stuck}")

    if mirror:
        lines.append("\n### Mirror matches (all bots same difficulty)\n")
        lines.append("| Difficulty | Direct-hit accuracy | Hit-or-splash | Rounds drawn | Avg turns/round "
                     "| Avg match length (sim min) | 2p first-shooter round wins |")
        lines.append("|---|---|---|---|---|---|---|")
        for d in DIFFICULTIES:
            rs = [r for r in mirror if r["difficulties"][0] == d]
            shots = sum(s["shots"] for r in rs for s in r["seats"])
            hits = sum(s["hits"] for r in rs for s in r["seats"])
            splash = sum(s["splash"] for r in rs for s in r["seats"])
            rounds = [w for r in rs for w in r["round_winners"]]
            draws = sum(w is None for w in rounds)
            turns = [t for r in rs for t in r["round_turns"]]
            length = sum(r["sim_seconds"] for r in rs) / max(1, len(rs)) / 60
            two = [(w, st) for r in rs if r["players"] == 2 for w, st in zip(r["round_winners"], r["starters"])
                   if w is not None]
            first = sum(w == st for w, st in two)
            lines.append(f"| {d} | {pct(hits, shots)} ({hits}/{shots}) | {pct(hits + splash, shots)} "
                         f"| {pct(draws, len(rounds))} ({draws}/{len(rounds)}) | {sum(turns) / max(1, len(turns)):.1f} "
                         f"| {length:.1f} | {pct(first, len(two))} ({first}/{len(two)}) |")
        lines.append("\n#### Draw rate by arena (mirror)\n")
        lines.append("| Arena | " + " | ".join(DIFFICULTIES) + " |")
        lines.append("|---|---|---|---|")
        for a in ARENAS:
            cells = []
            for d in DIFFICULTIES:
                rounds = [w for r in mirror if r["arena"] == a and r["difficulties"][0] == d for w in r["round_winners"]]
                cells.append(pct(sum(w is None for w in rounds), len(rounds)))
            lines.append(f"| {a} | " + " | ".join(cells) + " |")
        lines.append("\n#### Direct-hit accuracy by player count (mirror)\n")
        lines.append("| Players | " + " | ".join(DIFFICULTIES) + " |")
        lines.append("|---|---|---|---|")
        for n in PLAYER_COUNTS:
            cells = []
            for d in DIFFICULTIES:
                seats = [s for r in mirror if r["players"] == n and r["difficulties"][0] == d for s in r["seats"]]
                cells.append(pct(sum(s["hits"] for s in seats), sum(s["shots"] for s in seats)))
            lines.append(f"| {n} | " + " | ".join(cells) + " |")

    duels = [r for r in results if r["suite"] == "duel" or (r["suite"] == "mirror" and r["players"] == 2)]
    if duels:
        lines.append("\n### 2-player duels: does shooting first decide the round?\n")
        lines.append("| Difficulty | Decided rounds | Won by the player who shot first | Draws |")
        lines.append("|---|---|---|---|")
        for d in DIFFICULTIES:
            rs = [r for r in duels if r["difficulties"][0] == d]
            pairs = [(w, st) for r in rs for w, st in zip(r["round_winners"], r["starters"])]
            decided = [(w, st) for w, st in pairs if w is not None]
            first = sum(w == st for w, st in decided)
            lines.append(f"| {d} | {len(decided)} | {pct(first, len(decided))} ({first}/{len(decided)}) "
                         f"| {pct(len(pairs) - len(decided), len(pairs))} |")

    if mixed:
        lines.append("\n### Mixed matches (Easy vs Medium vs Hard, seats rotated)\n")
        lines.append("| Difficulty | Match wins | Round wins | Direct-hit accuracy |")
        lines.append("|---|---|---|---|")
        for d in DIFFICULTIES:
            mw = sum(1 for r in mixed if r["champion"] is not None and r["difficulties"][r["champion"]] == d)
            seats = [s for r in mixed for s in r["seats"] if s["difficulty"] == d]
            rw = sum(s["round_wins"] for s in seats)
            total_rounds = sum(len(r["round_winners"]) for r in mixed)
            lines.append(f"| {d} | {pct(mw, len(mixed))} ({mw}/{len(mixed)}) | {pct(rw, total_rounds)} "
                         f"| {pct(sum(s['hits'] for s in seats), sum(s['shots'] for s in seats))} |")

    if shot_results:
        lines.append("\n### Single-shot scenarios (fresh arena, stationary target)\n")
        lines.append("| Difficulty | First shot | Follow-up shot (same target) |")
        lines.append("|---|---|---|")
        for d in DIFFICULTIES:
            agg = [0, 0, 0, 0]
            for sr in shot_results:
                for i, v in enumerate(sr["results"].get(d, [0, 0, 0, 0])):
                    agg[i] += v
            lines.append(f"| {d} | {pct(agg[0], agg[1])} ({agg[0]}/{agg[1]}) | {pct(agg[2], agg[3])} ({agg[2]}/{agg[3]}) |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--seeds", type=int, default=3, help="repetitions of each match configuration")
    ap.add_argument("--suites", default="mirror,duel,mixed,shots")
    ap.add_argument("--shots", type=int, default=60, help="single-shot scenarios per arena")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--json", help="write raw results to this file")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    suites = args.suites.split(",")
    t0 = time.time()
    jobs = build_jobs(root, args.seeds, suites)
    shot_jobs = [{"root": root, "arena": a, "seed": 100, "count": args.shots} for a in ARENAS[:3]] \
        if "shots" in suites else []
    ctx = mp.get_context("spawn")
    with ctx.Pool(args.workers) as pool:
        shot_async = pool.map_async(shot_scenarios, shot_jobs)
        results = pool.map(play_match, jobs, chunksize=1)
        shot_results = shot_async.get()
    print(summarize(results, shot_results))
    print(f"\n(benchmark wall time {time.time() - t0:.0f}s, root={root})")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"matches": results, "shots": shot_results}, fh, indent=1)


if __name__ == "__main__":
    main()
