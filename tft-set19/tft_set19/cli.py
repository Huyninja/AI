"""Command-line entry point: ``python -m tft_set19 <command>``."""

from __future__ import annotations

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

from . import __version__
from .coverage import COVERAGE
from .engine import compile_branch
from .exact import PathLimitExceeded, exact_branch
from .experiment import run_experiment
from .montecarlo import resolve_workers
from .odds import full_pool, scenario_pool, slot_probability
from .quests import check_quest_data
from .report import render
from .ruleset import RulesetError, load_ruleset
from .scenario import ScenarioError, load_scenario
from .combat import cli as combat_cli
from . import advisor, checkpoint_cli, episode_cli, launch_rounds, lobby_cli, observed, starts_cli
from .lobby import LobbyError
from .episode import EpisodeError


def _kv(items: list[str] | None, what: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"{what} expects CHAMPION_ID=N, got {it!r}")
        k, v = it.split("=", 1)
        out[k.strip()] = int(v)
    return out


def cmd_compare(a: argparse.Namespace) -> int:
    edits = {
        "add_opponents_held": _kv(a.add_opponents_held, "--add-opponents-held"),
        "set_opponents_held": _kv(a.set_opponents_held, "--set-opponents-held"),
        "gold": a.gold,
        "min_gold_reserve": a.reserve,
    }
    workers = resolve_workers(a.workers, a.trials)
    result = run_experiment(
        a.scenario,
        trials=a.trials,
        seed=a.seed,
        workers=workers,
        variants=a.variant,
        edits=edits,
        branches=a.branch,
    )
    print(render(result))
    if a.json:
        Path(a.json).write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")
        print(f"\nJSON result written to {a.json}")
    return 0


def cmd_validate(a: argparse.Namespace) -> int:
    rs = load_ruleset(a.ruleset)
    print(f"Ruleset {rs.name}: patch {rs.patch}, Data Dragon {rs.data_version}")
    for f, h in rs.snapshot_sha256.items():
        print(f"  sha256 ok  {f}  {h[:16]}")
    for c in rs.checks:
        print(f"  ok  {c}")
    problems = check_quest_data(rs)
    for p in problems:
        print(f"  FAIL  {p}")
    if not problems:
        print("  ok  Tibbers unlock record is post-combat and requires fielding")
    print("Rules and evidence status:")
    for r in rs.rules.values():
        print(f"  {r.status:<25} {r.key} = {r.value}")
    for s in a.scenario or []:
        sc = load_scenario(s)
        print(f"Scenario {sc.name}: valid ({len(sc.branches)} branches)")
        for w in sc.warnings:
            print(f"  warning: {w}")
    return 1 if problems else 0


def cmd_odds(a: argparse.Namespace) -> int:
    if a.scenario:
        sc = load_scenario(a.scenario)
        rs = sc.ruleset
        pool = scenario_pool(sc)
        unlocked = set(sc.unlocked)
        mults = sc.unlock_weight_multipliers
        where = f"scenario {sc.name} (pool at next refresh)"
    else:
        rs = load_ruleset()
        pool = full_pool(rs)
        unlocked = set(a.unlocked or [])
        mults = {}
        where = "fresh pool, nothing held"
    if a.champion not in rs.champions:
        raise SystemExit(f"unknown champion id {a.champion!r}")
    levels = a.level or [7, 8]
    print(f"One ordinary slot, {where}:")
    for lv in levels:
        p = slot_probability(rs, lv, a.champion, pool, unlocked, mults)
        print(f"  level {lv}: P({a.champion}) = {p} = {float(p):.6%}")
    return 0


def cmd_exact(a: argparse.Namespace) -> int:
    sc = load_scenario(a.scenario, variant=a.variant)
    b = sc.branch(a.branch)
    cp = compile_branch(sc, b, exact=True)
    try:
        res = exact_branch(cp, max_paths=a.max_paths)
    except PathLimitExceeded as exc:
        print(f"exact enumeration stopped: {exc}")
        return 2
    print(f"Exact enumeration of {sc.name} / {b.name}: {res.paths} choice paths")
    for k in ("p_bought", "p_seen_enough", "e_end_gold", "e_spend_roll", "e_spend_xp", "e_spend_units", "e_rolls"):
        v: Fraction = getattr(res, k)
        print(f"  {k:<14} {v} = {float(v):.6f}")
    return 0


def cmd_coverage(_a: argparse.Namespace) -> int:
    w = max(len(m) for m, _, _ in COVERAGE)
    for m, s, h in COVERAGE:
        print(f"{m:<{w}}  [{s}]\n{'':<{w}}  {h}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m tft_set19", description="TFT Set 19 (patch 19.1) shop, economy and combat experiments")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("compare", help="run every branch (and variant) of a scenario and report")
    c.add_argument("scenario")
    c.add_argument("--trials", type=int, default=20_000)
    c.add_argument("--seed", type=int, default=19)
    c.add_argument("--workers", default="auto", help="process count, or 'auto' (1 below 100k trials)")
    c.add_argument("--variant", action="append", help="variant name; repeatable; default all (base + listed variants)")
    c.add_argument("--branch", action="append", help="run only these branches")
    c.add_argument("--add-opponents-held", action="append", metavar="ID=N", help="add N copies held by opponents")
    c.add_argument("--set-opponents-held", action="append", metavar="ID=N", help="set copies held by opponents")
    c.add_argument("--gold", type=int, help="override starting gold")
    c.add_argument("--reserve", type=int, help="override every branch's minimum gold reserve")
    c.add_argument("--json", help="also write the full result as JSON")
    c.set_defaults(func=cmd_compare)

    v = sub.add_parser("validate", help="validate the ruleset snapshot and optional scenarios")
    v.add_argument("scenario", nargs="*")
    v.add_argument("--ruleset", default=None)
    v.set_defaults(func=cmd_validate)

    o = sub.add_parser("odds", help="exact probability that one ordinary slot offers a champion")
    o.add_argument("--champion", required=True)
    o.add_argument("--level", type=int, action="append")
    o.add_argument("--scenario")
    o.add_argument("--unlocked", action="append", help="unlocked champion ids (fresh pool mode)")
    o.set_defaults(func=cmd_odds)

    e = sub.add_parser("exact", help="exact enumeration of one branch (tiny scenarios only)")
    e.add_argument("scenario")
    e.add_argument("--branch", required=True)
    e.add_argument("--variant", default=None)
    e.add_argument("--max-paths", type=int, default=200_000)
    e.set_defaults(func=cmd_exact)

    cv = sub.add_parser("coverage", help="print declared mechanics coverage")
    cv.set_defaults(func=cmd_coverage)

    combat_cli.add_parsers(sub)
    advisor.add_parser(sub)
    episode_cli.add_parsers(sub)
    observed.add_parser(sub)
    launch_rounds.add_parser(sub)
    lobby_cli.add_parser(sub)
    starts_cli.add_parser(sub)
    checkpoint_cli.add_parser(sub)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ScenarioError, RulesetError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except combat_cli.MissingData as exc:
        print(f"not simulated: {exc}", file=sys.stderr)
        return 3
    except (combat_cli.NotModeled, combat_cli.UnresolvedRule) as exc:
        print(f"not simulated: {exc}", file=sys.stderr)
        return 3
    except (advisor.AdvisorError, EpisodeError, observed.ObservedError, LobbyError, starts_cli.S.StartError,
            checkpoint_cli.P.CheckpointError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except combat_cli.COMBAT_ERRORS as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
