"""Paired, side-swapped direct combat for a frozen archive of completed boards."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import json
import math
import os
from pathlib import Path


SPLITS = {"train": (712000, 256), "validation": (812000, 128), "certification": (912000, 1024)}
LABELS = ("blue", "red", "draw", "unresolved")
ALPHA = 0.05


def run_pair(job):
    from .tournament_boards import duel
    a, b, start, n = job
    counts = {order: dict.fromkeys(LABELS, 0) for order in ("ab", "ba")}
    for seed in range(start, start + n):
        counts["ab"][duel(a, b, seed)] += 1
        counts["ba"][duel(b, a, seed)] += 1
    return {"a": a["id"], "b": b["id"], **counts}


def simulate(split, workers=1):
    from .tournament_boards import archive, profile
    if workers < 1:
        raise ValueError("workers must be positive")
    starts, n = SPLITS[split]
    boards = archive()
    jobs = [(a, b, starts, n) for a, b in combinations(boards, 2)]
    if workers == 1 or len(jobs) < 2:
        pairs = list(map(run_pair, jobs))
    else:
        with ProcessPoolExecutor(min(workers, len(jobs))) as pool:
            pairs = list(pool.map(run_pair, jobs))
    return {"schema": "tft-matchup-matrix/v1", "split": split, "profile": profile(),
            "archive": boards, "seed_start": starts, "seeds": n, "pairs": pairs}


def _observed_pair(row, n):
    for key in ("ab", "ba"):
        counts = row[key]
        if (set(counts) != set(LABELS)
                or any(type(v) is not int or v < 0 for v in counts.values())
                or sum(counts.values()) != n):
            raise ValueError(f"invalid {key} counts for {row['a']} vs {row['b']}")
    ab, ba = row["ab"], row["ba"]
    return (ab["blue"] + ba["red"], ab["red"] + ba["blue"],
            ab["draw"] + ba["draw"], ab["unresolved"] + ba["unresolved"])


def certify(matrix):
    ids = [b["id"] for b in matrix["archive"]]
    n = matrix["seeds"]
    if matrix.get("schema") != "tft-matchup-matrix/v1" or len(set(ids)) != len(ids):
        raise ValueError("invalid schema or duplicate board")
    if type(n) is not int or n < 1:
        raise ValueError("at least one seed is required")
    opponents = {bid: {} for bid in ids}
    expected = {frozenset(pair) for pair in combinations(ids, 2)}
    seen = set()
    radius = math.sqrt(math.log(4 * len(expected) / ALPHA) / (2 * n)) if expected else None
    unresolved = 0
    for row in matrix["pairs"]:
        a, b = row["a"], row["b"]
        key = frozenset((a, b))
        if key not in expected or key in seen:
            raise ValueError("unknown, repeated or self matchup")
        seen.add(key)
        wa, wb, draws, missing = _observed_pair(row, n)
        unresolved += missing
        for bid, other, wins, losses in ((a, b, wa, wb), (b, a, wb, wa)):
            p = wins / (2 * n) if not missing else None
            opponents[bid][other] = {
                "wins": wins, "losses": losses, "draws": draws, "unresolved": missing,
                "win_rate": p, "lower": max(0., p - radius) if p is not None else None,
                "upper": min(1., p + radius) if p is not None else None}
    complete = bool(expected) and seen == expected and unresolved == 0
    standings = {}
    qualified, sweeps = [], []
    for bid, other in opponents.items():
        known = {k: v for k, v in other.items() if v["win_rate"] is not None}
        worst = min((v["win_rate"] for v in known.values()), default=None)
        worst_ids = [k for k, v in known.items() if v["win_rate"] == worst]
        counters = [k for k, v in known.items() if v["upper"] <= 0.5]
        if complete and all(v["lower"] > 0.5 for v in other.values()):
            qualified.append(bid)
        if complete and all(v["wins"] == 2 * n for v in other.values()):
            sweeps.append(bid)
        standings[bid] = {"worst_rate": worst, "worst_opponents": worst_ids,
                          "ruled_out_by": counters, "opponents": other}
    if not complete:
        status = "incomplete"
    elif qualified:
        status = "certified"
    elif all(row["ruled_out_by"] for row in standings.values()):
        status = "all_ruled_out"
    else:
        status = "inconclusive"
    return {"status": status, "champions": qualified, "perfect_sweeps": sweeps,
            "seeds_per_pair": n, "confidence": 1 - ALPHA, "simultaneous_radius": radius,
            "expected_pairs": len(expected), "observed_pairs": len(seen),
            "fights": len(seen) * 2 * n, "unresolved": unresolved, "standings": standings}


def render(report):
    ids = list(report["standings"])
    lines = ["# Direct combat on held-back seeds", "",
             f"Result: **{report['status']}**. Certified boards: {', '.join(report['champions']) or 'none'}. "
             f"Perfect observed sweeps: {', '.join(report['perfect_sweeps']) or 'none'}.", "",
             f"{report['fights']:,} fights, {report['observed_pairs']} of {report['expected_pairs']} pairs, "
             f"{report['seeds_per_pair']:,} paired seeds per matchup and {report['unresolved']} unresolved fights.",
             "", "Each cell is the row board’s win rate against the column board, averaging both sides.", "",
             "| Board | " + " | ".join(ids) + " |", "|---|" + "---:|" * len(ids)]
    for bid, s in report["standings"].items():
        values = []
        for oid in ids:
            data = s["opponents"].get(oid, {})
            rate = data.get("win_rate")
            values.append("—" if bid == oid else "unknown" if rate is None else f"{rate:.2%}")
        lines.append("| " + " | ".join([bid, *values]) + " |")
    lines.extend(["", "| Board | Worst observed matchup | Win rate | Simultaneous 95% interval |",
                  "|---|---|---:|---:|"])
    for bid, row in report["standings"].items():
        names = row["worst_opponents"]
        if names:
            value = row["opponents"][names[0]]
            lines.append(f"| {bid} | {', '.join(names)} | {value['win_rate']:.2%} | "
                         f"{value['lower']:.2%} to {value['upper']:.2%} |")
    lines.extend(["", "See the frozen protocol for the resource budget, seed splits and statistical test."])
    return "\n".join(lines) + "\n"


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes((json.dumps(obj, indent=1, allow_nan=False) + "\n").encode("utf-8"))
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=list(SPLITS), required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    matrix = simulate(args.split, args.workers)
    report = certify(matrix)
    write_json(args.out / f"{args.split}.json", matrix)
    if args.split == "certification":
        write_json(args.out / "standings.json", report)
        (args.out / "matchups.md").write_bytes(render(report).encode("utf-8"))
    print(f"{args.split}: {report['fights']} fights, {report['unresolved']} unresolved")


if __name__ == "__main__":
    main()
