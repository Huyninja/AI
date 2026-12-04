"""Compare two policies from identical starting seats, keeping the other seven players fixed."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Callable, Iterable

from .arena import Policy, run_arena
from . import lobby_armor
from .lobby_full_board import FullBoardSpec, load_full_board_lobby
from .opponent_policies import SEATS, make_policy
from .opening_cases import with_opening
from . import scout_strategies
from .selection_draft import DRAFT_CONTROLS, draft_control, scripted_pick, with_file


POLICIES = ("hold", *SEATS, *DRAFT_CONTROLS, *scout_strategies.NAMES)
OBSERVED_STOPS = {"finished", "cutoff", "planning_checkpoint", "selection_checkpoint"}


def hold(view, choices):
    return next(i for i, a in enumerate(choices) if a["type"] == "hold")


def builtin(name: str) -> Policy:
    if name == "hold":
        return hold
    if name in scout_strategies.NAMES:
        return scout_strategies.ScoutPolicy(name)
    if name in DRAFT_CONTROLS:
        return lambda view, choices: (draft_control(name, choices) if view["phase"] == "selection"
                                     else hold(view, choices))
    script = make_policy(name)
    return lambda view, choices: choices.index(scripted_pick(choices) if view["phase"] == "selection" else script(view))


def _focal_result(result: dict, seat: int) -> dict:
    row = result["seats"][seat]
    # Eliminations settle from the bottom. Remaining players can occupy positions 1..unknown.
    rank = row["placement"]
    unknown = sum(s["placement"] is None for s in result["seats"])
    return {"stop": result["stop"], "outcome": row["outcome"], "stage": row["stage"],
            "hp": row["hp"], "placement": rank,
            "rank_bounds": [1, unknown] if rank is None else [rank, rank],
            **({"refusal": result["refusal"]} if "refusal" in result else {})}


def compare_pair(spec: FullBoardSpec, seed: int, seat: int, baseline: Callable[[], Policy],
                 candidate: Callable[[], Policy], *, stop_before: str | None = None, observe_fights: bool = False) -> dict:
    """Create fresh callbacks in each arm. The focal seat's observations are the only inputs to its policy."""
    if type(seat) is not int or seat not in range(8):
        raise ValueError("focal seat must be an integer from 0 to 7")
    arms = []
    for make in (baseline, candidate):
        policies = {spec.coach_seat: hold, seat: make()}
        result = run_arena(spec, seed, policies, stop_before=stop_before, observe_fights=observe_fights)
        arms.append(_focal_result(result, seat))
    base, cand = arms
    pair = {"seed": seed, "seat": seat, "baseline": base, "candidate": cand}
    # A player who already placed retains that known result if the remaining lobby later refuses a fight.
    if any(a["stop"] not in OBSERVED_STOPS and a["placement"] is None for a in arms):
        return {**pair, "comparable": False}
    lo = base["rank_bounds"][0] - cand["rank_bounds"][1]
    hi = base["rank_bounds"][1] - cand["rank_bounds"][0]
    return {**pair, "comparable": True, "placement_gain_bounds": [lo, hi],
            "placement_result": ("better" if lo > 0 else "worse" if hi < 0 else
                                 "tie" if lo == hi == 0 else "unresolved"),
            "survival_gain": int(cand["outcome"] != "eliminated") - int(base["outcome"] != "eliminated"),
            "remaining_hp_gain": max(0, cand["hp"]) - max(0, base["hp"])}


def aggregate(rows: list[dict]) -> dict:
    comparable = [r for r in rows if r["comparable"]]
    n = len(comparable)
    placement = Counter(r["placement_result"] for r in comparable)
    survival = Counter(r["survival_gain"] for r in comparable)
    all_bounds = ([sum(r["baseline"]["rank_bounds"][0] - r["candidate"]["rank_bounds"][1] for r in rows) / len(rows),
                   sum(r["baseline"]["rank_bounds"][1] - r["candidate"]["rank_bounds"][0] for r in rows) / len(rows)]
                  if rows else None)
    return {"pairs": len(rows), "comparable": n, "excluded": len(rows) - n,
            "comparable_after_other_players_stopped": sum(
                any(r[a]["stop"] not in OBSERVED_STOPS for a in ("baseline", "candidate"))
                for r in comparable),
            "stop_counts": {side: dict(sorted(Counter(r[side]["stop"] for r in rows).items()))
                            for side in ("baseline", "candidate")},
            "placement": {s: placement[s] for s in ("better", "worse", "tie", "unresolved")},
            "both_final_placements_known": sum(all(r[a]["placement"] is not None for a in ("baseline", "candidate"))
                                               for r in comparable),
            "mean_placement_gain_bounds": [sum(r["placement_gain_bounds"][j] for r in comparable) / n
                                            for j in range(2)] if n else None,
            "all_pairs_mean_placement_gain_bounds": all_bounds,
            "survival": {"gained": survival[1], "lost": survival[-1], "same": survival[0]},
            "mean_remaining_hp_gain": sum(r["remaining_hp_gain"] for r in comparable) / n if n else None}


def _seed_rows(job):
    spec, seed, baseline, candidate, stop_before = job
    history = any(n in scout_strategies.NAMES for n in (baseline, candidate))
    return [compare_pair(spec, seed, seat, lambda: builtin(baseline), lambda: builtin(candidate),
                         stop_before=stop_before, observe_fights=history) for seat in range(8)]


def compare_seats(spec: FullBoardSpec, seeds: Iterable[int], baseline: str, candidate: str,
                  *, stop_before: str | None = None, workers: int = 1) -> dict:
    """All eight focal seats per seed. Return per-seat statistics along with every underlying matched pair."""
    chosen = tuple(seeds)
    if (not chosen or any(type(s) is not int for s in chosen) or len(set(chosen)) != len(chosen)):
        raise ValueError("provide one or more distinct integer seeds")
    if type(workers) is not int or workers < 1:
        raise ValueError("workers must be a positive integer")
    for name in (baseline, candidate):
        if name not in POLICIES:
            raise ValueError(f"unknown built-in policy {name!r}")
    jobs = [(spec, seed, baseline, candidate, stop_before) for seed in chosen]
    if workers == 1:
        rows = [row for job in jobs for row in _seed_rows(job)]
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as pool:
            rows = [row for group in pool.map(_seed_rows, jobs) for row in group]
    return {"schema": "tft-set19-seat-comparison/1", "fixture_sha256": spec.sha256,
            "fixture_patch": spec.patch, "stop_before": stop_before, "seeds": list(chosen),
            "baseline": baseline, "candidate": candidate, "coach_control_when_nonfocal": "hold",
            "combined": aggregate(rows),
            "by_seat": {str(i): aggregate([r for r in rows if r["seat"] == i]) for i in range(8)}, "rows": rows}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fixture", type=Path)
    ap.add_argument("--baseline", choices=POLICIES, default="hold")
    ap.add_argument("--candidate", choices=POLICIES, required=True)
    ap.add_argument("--first-seed", type=int, default=983000)
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--stop-before")
    lobby_armor.add_options(ap)
    ap.add_argument("--formation-actions", choices=("default_hex", "all_hexes"))
    ap.add_argument("--selection-draft", type=Path)
    ap.add_argument("--opening-case", type=int)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args(argv)
    patch = lobby_armor.with_modes({}, args)
    if args.formation_actions:
        patch["formation_actions"] = args.formation_actions
    patch = with_file(patch, args.selection_draft)
    patch = with_opening(args.fixture, args.opening_case, patch)
    result = compare_seats(load_full_board_lobby(args.fixture, patch), range(args.first_seed, args.first_seed + args.seeds),
                           args.baseline, args.candidate, stop_before=args.stop_before, workers=args.workers)
    if args.json:
        args.json.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["combined"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
