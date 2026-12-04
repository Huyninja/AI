"""Resume paired eight-seat policy comparisons from verified per-seed results."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import platform
import types
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Iterable

from . import LOADED, four_unit_v2
from . import lobby_armor
from . import lobby_balance
from . import scout_strategies
from .lobby_full_board import FullBoardSpec, load_full_board_lobby
from .matchup_net import _write as write_json_atomic
from .opening_cases import with_opening
from .seat_comparison import POLICIES, _seed_rows, aggregate
from .selection_draft import with_file


def _encode(obj):
    if dataclasses.is_dataclass(obj):
        return vars(obj)
    if isinstance(obj, (set, frozenset)):
        return sorted(obj)
    if isinstance(obj, types.FunctionType):
        source = obj.__module__.replace(".", "/") + ".py"
        return {"function": obj.__qualname__, "module": source, "code_sha256": LOADED[source],
                "closure": [c.cell_contents for c in obj.__closure__ or ()],
                "defaults": obj.__defaults__, "kwdefaults": obj.__kwdefaults__}
    raise TypeError(f"unrecognised simulator input in sweep fingerprint: {type(obj).__name__}")


def digest(obj) -> str:
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=_encode, allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def inputs(spec: FullBoardSpec, baseline: str, candidate: str, stop_before: str | None) -> dict:
    modules = ("seat_sweep", "seat_comparison", "arena", "scouting", "lobby_full_board", "full_board",
               "opponent_policies", "opponent_positioning", "kda_three", "selection_draft", "opening_cases",
               "lobby", "episode", "engine", "scenario", "ruleset", "holdings", "quests", "lobby_armor",
               "player_history", "scout_strategies", "lobby_balance")
    # Hash the compiled seat configurations, calendar, scenario outcomes and parsed rules. Exclude the checkout path.
    state = {f.name: getattr(spec, f.name) for f in dataclasses.fields(spec) if f.name != "path"}
    sources = {n: LOADED["tft_set19/" + n + ".py"] for n in modules}
    return {"schema": "tft-set19-seat-sweep/2", "fixture_sha256": spec.sha256, "spec_sha256": digest(state),
            **lobby_balance.stamp(spec.combat_profile),
            **lobby_balance.damage_stamp(spec),
            "profile_sha256": four_unit_v2.profile(spec.combat_profile)["sha256"], "sources": sources,
            "python": platform.python_version(), "baseline": baseline, "candidate": candidate, "stop_before": stop_before,
            "observe_fights": any(n in scout_strategies.NAMES for n in (baseline, candidate))}


def _load(path: Path, key: str, seed: int):
    try:
        shard = json.loads(path.read_text(encoding="utf-8"))
        if shard["key"] != key or shard["seed"] != seed:
            return None
        rows = shard["rows"]
        if shard["sha256"] != digest(rows) or len(rows) != 8:
            return None
        if [(r["seed"], r["seat"]) for r in rows] != [(seed, i) for i in range(8)]:
            return None
        return rows
    except (FileNotFoundError, UnicodeError, ValueError, KeyError, TypeError):
        return None


def verified_rows(cache: Path, manifest: dict):
    """Read the requested shards, checking against the independent digest embedded in the manifest."""
    key = manifest["key"]
    shards = manifest["shards"]
    if digest(manifest["inputs"]) != key or digest(shards) != manifest["sha256"]:
        raise ValueError("sweep manifest fingerprint differs")
    seeds = [s["seed"] for s in shards]
    if any(type(s) is not int for s in seeds) or len(seeds) != len(set(seeds)):
        raise ValueError("sweep manifest requires distinct integer seeds")
    for shard in shards:
        seed = shard["seed"]
        rows = _load(cache / key / f"{seed}.json", key, seed)
        if rows is None or digest(rows) != shard["sha256"]:
            raise ValueError(f"sweep shard for seed {seed} differs from the manifest")
        yield from rows


def _compute(job):
    spec, seed, baseline, candidate, stop_before, path, key = job
    if digest(inputs(spec, baseline, candidate, stop_before)) != key:
        raise RuntimeError("worker simulator inputs differ from the requested sweep")
    rows = _seed_rows((spec, seed, baseline, candidate, stop_before))
    write_json_atomic(path, {"key": key, "seed": seed, "sha256": digest(rows), "rows": rows})
    return seed, rows


def sweep(spec: FullBoardSpec, seeds: Iterable[int], baseline: str, candidate: str, cache: Path,
          *, stop_before: str | None = None, workers: int = 1):
    chosen = tuple(seeds)
    if not chosen or any(type(s) is not int for s in chosen) or len(set(chosen)) != len(chosen):
        raise ValueError("provide distinct integer seeds")
    if type(workers) is not int or workers <= 0:
        raise ValueError("workers must be a positive integer")
    if any(name not in POLICIES for name in (baseline, candidate)):
        raise ValueError("unknown comparison policy")
    if stop_before is not None and not any(r.stage == stop_before and r.planning for r in spec.calendar):
        raise ValueError(f"{stop_before!r} is not a planning stage")
    manifest = inputs(spec, baseline, candidate, stop_before)
    key = digest(manifest)
    groups = {}
    jobs = []
    for seed in chosen:
        path = cache / key / f"{seed}.json"
        group = _load(path, key, seed)
        if group is None:
            jobs.append((spec, seed, baseline, candidate, stop_before, path, key))
        else:
            groups[seed] = group
    if workers == 1 or len(jobs) <= 1:
        groups.update(map(_compute, jobs))
    elif jobs:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as pool:
            groups.update(pool.map(_compute, jobs))
    rows = [r for seed in chosen for r in groups[seed]]
    shard_ids = [{"seed": seed, "sha256": digest(groups[seed])} for seed in chosen]
    result = {"inputs": manifest, "key": key, "shards": shard_ids, "sha256": digest(shard_ids),
              "combined": aggregate(rows), "by_seat": {str(i): aggregate([r for r in rows if r["seat"] == i])
                                                     for i in range(8)}}
    return result, {"reused": len(chosen) - len(jobs), "computed": len(jobs)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fixture", type=Path)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--baseline", choices=POLICIES, default="hold")
    ap.add_argument("--candidate", choices=POLICIES, required=True)
    ap.add_argument("--first-seed", type=int, default=984000)
    ap.add_argument("--seeds", type=int, default=16)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--stop-before")
    lobby_armor.add_options(ap)
    ap.add_argument("--selection-draft", type=Path)
    ap.add_argument("--opening-case", type=int)
    args = ap.parse_args(argv)
    patch = lobby_armor.with_modes(None, args)
    patch = with_file(patch, args.selection_draft)
    patch = with_opening(args.fixture, args.opening_case, patch)
    spec = load_full_board_lobby(args.fixture, patch)
    manifest, stats = sweep(spec, range(args.first_seed, args.first_seed + args.seeds), args.baseline, args.candidate,
                            args.cache, stop_before=args.stop_before, workers=args.workers)
    write_json_atomic(args.output, manifest)
    print(json.dumps({**stats, "sha256": manifest["sha256"], **manifest["combined"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
