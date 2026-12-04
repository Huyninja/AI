"""Evaluate a pair of full-board policies across matched board, economy and seat assignments."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import LOADED
from .kda_three import MODES
from .lobby_full_board import load_full_board_lobby
from .matchup_net import _write as write_json_atomic
from .opening_cases import N_CASES, assignments, with_opening
from .seat_comparison import POLICIES, aggregate
from .seat_sweep import digest, sweep, verified_rows
from .selection_draft import with_file


def _case_job(job):
    path, case, patch, seeds, baseline, candidate, cache, stop = job
    spec = load_full_board_lobby(path, with_opening(path, case, patch))
    manifest, cache_counts = sweep(spec, seeds, baseline, candidate, cache, stop_before=stop)
    return case, manifest, cache_counts


def _groups(rows, key):
    groups = [[] for _ in range(8)]
    for row in rows:
        groups[row[key]].append(row)
    return {str(i): aggregate(group) for i, group in enumerate(groups)}


def benchmark(path, cases, seeds, baseline, candidate, cache, *, patch=None, stop_before=None, workers=1):
    cases, seeds = tuple(cases), tuple(seeds)
    if not cases or len(set(cases)) != len(cases):
        raise ValueError("provide distinct opening cases")
    for case in cases:
        assignments(case)
    if not seeds or any(type(s) is not int for s in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("provide distinct integer gameplay seeds")
    if baseline not in POLICIES or candidate not in POLICIES:
        raise ValueError("unknown comparison policy")
    if type(workers) is not int or workers <= 0:
        raise ValueError("workers must be a positive integer")
    path, cache = Path(path), Path(cache)
    jobs = [(path, c, patch, seeds, baseline, candidate, cache, stop_before) for c in cases]
    if workers == 1 or len(jobs) == 1:
        completed = list(map(_case_job, jobs))
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as pool:
            completed = list(pool.map(_case_job, jobs))
    rows = []
    index = []
    counts = {"computed": 0, "reused": 0}
    for case, manifest, cache_counts in completed:
        board_economy = assignments(case)
        for row in verified_rows(cache, manifest):
            board, economy = board_economy[row["seat"]]
            rows.append({**row, "board": board, "economy": economy})
        index.append({"case": case, "spec_sha256": manifest["inputs"]["spec_sha256"],
                      "cache_key": manifest["key"], "shards": manifest["shards"], "sha256": manifest["sha256"]})
        for key in counts:
            counts[key] += cache_counts[key]
    by_seat, by_board, by_economy = (_groups(rows, k) for k in ("seat", "board", "economy"))
    first_inputs = completed[0][1]["inputs"]
    shared_inputs = {k: v for k, v in first_inputs.items() if k != "spec_sha256"}
    if any(any(m["inputs"][k] != v for k, v in shared_inputs.items()) for _, m, _ in completed):
        raise ValueError("opening cases used different simulator or policy versions")
    return {"schema": "tft-set19-opening-benchmark/1", "shared_inputs": shared_inputs,
            "evaluator_sha256": LOADED["tft_set19/opening_benchmark.py"], "gameplay_seeds": list(seeds),
            "cases": index, "case_sha256": digest(index), "combined": aggregate(rows),
            "by_seat": by_seat, "by_starting_board": by_board, "by_starting_economy": by_economy}, counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fixture", type=Path)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--cases", nargs="+", type=int, default=range(N_CASES))
    ap.add_argument("--first-seed", type=int, default=988000)
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--baseline", choices=POLICIES, required=True)
    ap.add_argument("--candidate", choices=POLICIES, required=True)
    ap.add_argument("--experimental-kda-three", choices=MODES)
    ap.add_argument("--selection-draft", type=Path)
    ap.add_argument("--stop-before")
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args(argv)
    patch = {"experimental_kda_three": args.experimental_kda_three} if args.experimental_kda_three else None
    result, stats = benchmark(args.fixture, args.cases, range(args.first_seed, args.first_seed + args.seeds),
                              args.baseline, args.candidate, args.cache, patch=with_file(patch, args.selection_draft),
                              workers=args.workers, stop_before=args.stop_before)
    write_json_atomic(args.output, result)
    print(json.dumps({**stats, **result["combined"], "case_sha256": result["case_sha256"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
