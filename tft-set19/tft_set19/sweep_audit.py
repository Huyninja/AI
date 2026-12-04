"""Compare verified paired policy sweeps across two simulator revisions with the same input fixture and policies."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .matchup_net import _write as write_json_atomic
from .seat_sweep import digest, verified_rows


def _read_cases(manifest, cache):
    if "cases" not in manifest:
        return {(None, r["seed"], r["seat"]): r for r in verified_rows(cache, manifest)}
    shared = manifest["shared_inputs"]
    cases = manifest["cases"]
    if not cases or digest(cases) != manifest["case_sha256"]:
        raise ValueError("opening benchmark case fingerprints differ")
    ids = [c["case"] for c in cases]
    if any(type(i) is not int or not 0 <= i < 64 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("opening benchmark requires distinct case IDs")
    rows = {}
    for case in cases:
        seeds = [s["seed"] for s in case["shards"]]
        if seeds != manifest["gameplay_seeds"]:
            raise ValueError("gameplay seeds differ between the opening cases and their manifest")
        sweep = {"inputs": {**shared, "spec_sha256": case["spec_sha256"]}, "key": case["cache_key"],
                 "shards": case["shards"], "sha256": case["sha256"]}
        rows.update({(case["case"], r["seed"], r["seat"]): r for r in verified_rows(cache, sweep)})
    return rows


def _identity(manifest):
    if "cases" in manifest:
        return {"case_sha256": manifest["case_sha256"], "cases": len(manifest["cases"])}
    return {"input_key": manifest["key"], "shards_sha256": manifest["sha256"]}


def compare(before, before_cache, after, after_cache):
    left = before["shared_inputs"] if "cases" in before else before["inputs"]
    right = after["shared_inputs"] if "cases" in after else after["inputs"]
    fields = ("fixture_sha256", "baseline", "candidate", "stop_before")
    if any(left[k] != right[k] for k in fields):
        raise ValueError("comparison requires the same fixture, policies and stop")
    if left.get("observe_fights", False) != right.get("observe_fights", False):
        raise ValueError("comparison requires the same observation settings")
    old = _read_cases(before, Path(before_cache))
    new = _read_cases(after, Path(after_cache))
    if not old or old.keys() != new.keys():
        raise ValueError("comparison requires the same nonempty set of openings, gameplay seeds and seats")
    arms = {}
    regressions = []
    for side in ("baseline", "candidate"):
        stops = Counter()
        preserved = newly_known = old_known = new_known = 0
        changed_rank = lost_rank = 0
        prior_completions = identical_completions = 0
        for key in sorted(old):
            a, b = old[key][side], new[key][side]
            stops[a["stop"], b["stop"]] += 1
            ka, kb = a["placement"] is not None, b["placement"] is not None
            old_known += ka
            new_known += kb
            newly_known += not ka and kb
            lost_rank += ka and not kb
            changed_rank += ka and kb and a["placement"] != b["placement"]
            focal = ("outcome", "stage", "hp", "placement")
            same = all(a[k] == b[k] for k in focal)
            preserved += ka and same
            prior_complete = a["stop"] in ("finished", "cutoff", "planning_checkpoint", "selection_checkpoint")
            same_endpoint = a["stop"] == b["stop"] and same
            prior_completions += prior_complete
            identical_completions += prior_complete and same_endpoint
            if (ka and not same) or (prior_complete and not same_endpoint):
                keys = (*focal, "stop")
                regressions.append({**({"case": key[0]} if key[0] is not None else {}), "seed": key[1], "seat": key[2], "arm": side,
                                    "before": {k: a[k] for k in keys}, "after": {k: b[k] for k in keys}})
        arms[side] = {"old_known_ranks": old_known, "new_known_ranks": new_known, "newly_ranked": newly_known,
                      "previously_ranked_now_unknown": lost_rank, "changed_known_placement": changed_rank,
                      "unchanged_previously_ranked_players": preserved, "old_completed_episodes": prior_completions,
                      "unchanged_completed_endpoints": identical_completions,
                      "stop_transitions": [{"before": a, "after": b, "episodes": n} for (a, b), n in sorted(stops.items())]}
    crossing = Counter((r["comparable"], new[key]["comparable"]) for key, r in old.items())
    def preference(row):
        return row["placement_result"] if row["comparable"] else "excluded"
    directions = Counter((preference(r), preference(new[k])) for k, r in old.items())
    return {"schema": "tft-set19-sweep-audit/2", "pairs": len(old), "fixture_sha256": left["fixture_sha256"],
            "before": _identity(before), "after": _identity(after),
            "comparability": {"both": crossing[True, True], "newly_comparable": crossing[False, True],
                              "newly_excluded": crossing[True, False], "neither": crossing[False, False]},
            "policies": {k: left[k] for k in ("baseline", "candidate")},
            "preference_transitions": [{"before": a, "after": b, "pairs": n} for (a, b), n in sorted(directions.items())],
            "strict_preference_reversals": directions["better", "worse"] + directions["worse", "better"],
            "arms": arms, "changed_prior_results": regressions}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("before", type=Path)
    ap.add_argument("after", type=Path)
    ap.add_argument("--before-cache", type=Path, required=True)
    ap.add_argument("--after-cache", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--require-preserved", action="store_true", help="fail if a known placement or completed endpoint changes")
    args = ap.parse_args(argv)
    read = lambda p: json.loads(p.read_text(encoding="utf-8"))
    result = compare(read(args.before), args.before_cache, read(args.after), args.after_cache)
    write_json_atomic(args.output, result)
    print(json.dumps({"sha256": digest(result), "pairs": result["pairs"], "comparability": result["comparability"],
                      "changed_prior_results": len(result["changed_prior_results"])}, sort_keys=True))
    return int(args.require_preserved and bool(result["changed_prior_results"]))


if __name__ == "__main__":
    raise SystemExit(main())
