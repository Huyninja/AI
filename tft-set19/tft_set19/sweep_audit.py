"""Compare verified paired policy sweeps across two simulator revisions with the same input fixture and policies."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .matchup_net import _write as write_json_atomic
from .seat_sweep import digest, verified_rows


def compare(before, before_cache, after, after_cache):
    fields = ("fixture_sha256", "baseline", "candidate", "stop_before")
    if any(before["inputs"][k] != after["inputs"][k] for k in fields):
        raise ValueError("comparison requires the same fixture, policies and stop")
    if before["inputs"].get("observe_fights", False) != after["inputs"].get("observe_fights", False):
        raise ValueError("comparison requires the same observation settings")
    def indexed(manifest, cache):
        return {(r["seed"], r["seat"]): r for r in verified_rows(Path(cache), manifest)}
    old, new = indexed(before, before_cache), indexed(after, after_cache)
    if not old or old.keys() != new.keys():
        raise ValueError("comparison requires the same nonempty set of gameplay seeds and seats")
    arms = {}
    regressions = []
    for side in ("baseline", "candidate"):
        stops = Counter()
        preserved = newly_known = old_known = new_known = 0
        prior_completions = identical_completions = 0
        for key in sorted(old):
            a, b = old[key][side], new[key][side]
            stops[a["stop"], b["stop"]] += 1
            ka, kb = a["placement"] is not None, b["placement"] is not None
            old_known += ka
            new_known += kb
            newly_known += not ka and kb
            focal = ("outcome", "stage", "hp", "placement")
            same = all(a[k] == b[k] for k in focal)
            preserved += ka and same
            prior_complete = a["stop"] in ("finished", "cutoff", "planning_checkpoint", "selection_checkpoint")
            same_endpoint = a["stop"] == b["stop"] and same
            prior_completions += prior_complete
            identical_completions += prior_complete and same_endpoint
            if (ka and not same) or (prior_complete and not same_endpoint):
                keys = (*focal, "stop")
                regressions.append({"seed": key[0], "seat": key[1], "arm": side,
                                    "before": {k: a[k] for k in keys}, "after": {k: b[k] for k in keys}})
        arms[side] = {"old_known_ranks": old_known, "new_known_ranks": new_known, "newly_ranked": newly_known,
                      "unchanged_previously_ranked_players": preserved, "old_completed_episodes": prior_completions,
                      "unchanged_completed_endpoints": identical_completions,
                      "stop_transitions": [{"before": a, "after": b, "episodes": n} for (a, b), n in sorted(stops.items())]}
    crossing = Counter((r["comparable"], new[key]["comparable"]) for key, r in old.items())
    return {"schema": "tft-set19-sweep-audit/1", "pairs": len(old), "fixture_sha256": before["inputs"]["fixture_sha256"],
            "before": {"input_key": before["key"], "shards_sha256": before["sha256"]},
            "after": {"input_key": after["key"], "shards_sha256": after["sha256"]},
            "comparability": {"both": crossing[True, True], "newly_comparable": crossing[False, True],
                              "newly_excluded": crossing[True, False], "neither": crossing[False, False]},
            "policies": {k: before["inputs"][k] for k in ("baseline", "candidate")},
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
