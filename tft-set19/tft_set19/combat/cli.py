"""Combat subcommands: ``fight`` (one fight, optional trace) and ``upgrade`` (1-star vs 2-star)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .. import balance as BAL
from .board import BoardError, load_board
from .compare import compare, load_matchup, render_compare
from .data import (
    CombatDataError, MissingData, apply_unit_assumptions, load_rules, load_units, parse_assumptions, rules_document,
)
from .sim import NotModeled, UnresolvedRule, run_fight

COMBAT_ERRORS = (CombatDataError, BoardError, NotModeled, UnresolvedRule, BAL.BalanceError)


def _rule_overrides(items: list[str] | None, no_crit: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for it in items or []:
        if "=" not in it:
            raise CombatDataError(f"--rule expects name=value, got {it!r}")
        k, v = it.split("=", 1)
        try:
            out[k.strip()] = float(v)
        except ValueError:
            out[k.strip()] = v.strip()
    if no_crit:
        out["crit_chance"] = 0.0
    return out


def _setup(args):
    units = apply_unit_assumptions(BAL.apply(load_units(), args.balance), parse_assumptions(args.assume))
    rules = load_rules().with_overrides(_rule_overrides(args.rule, args.no_crit)).with_timing_profile(args.timing_profile)
    return units, rules


def _assumption_lines(units, rules) -> list[str]:
    doc = rules_document()["rules"]
    lines = []
    for key, rec in doc.items():
        if rec["status"] in ("assumption", "community", "historical_carry_forward"):
            lines.append(f"{rec['status']:<24} {key} = {rec['value']}")
    for k, v in rules.overrides.items():
        lines.append(f"{'RULE OVERRIDE':<24} {k} = {v}")
    for u in units.values():
        for a in u.assumed:
            lines.append(f"{'ASSUMED UNIT VALUE':<24} {a}")
    return lines


def _fmt_event(e: dict[str, Any]) -> str:
    rest = {k: v for k, v in e.items() if k not in ("t", "kind", "actor")}
    detail = " ".join(f"{k}={v}" for k, v in rest.items())
    return f"{e['t']:8.4f}  {e['kind']:<13} {e.get('actor', ''):<18} {detail}"


def cmd_fight(args: argparse.Namespace) -> int:
    units, rules = _setup(args)
    blue, red = load_board(args.blue), load_board(args.red)
    res = run_fight(blue, red, units, rules, seed=args.seed, trial=args.trial, trace=True)
    print(f"Fight: blue '{blue.name}' vs red '{red.name}' | seed {args.seed}, trial {args.trial} | Set 19 patch 19.1 data")
    if args.balance != BAL.LAUNCH:
        print(f"  {BAL.describe(args.balance)}")
    print(f"  blue: {blue.describe()}")
    print(f"  red:  {red.describe()}")
    print("  Combat outcome only (simulated). Basic-attack crits are the only random element; "
          f"crit chance {rules.crit_chance:.0%}.")
    print(f"Winner: {res.winner or 'none'} | duration {res.duration:.4f} s | end: {res.end_reason}")
    surv = "; ".join(f"{s['unit']} {s['hp']:.1f}/{s['max_hp']:.0f} HP" + (f" (+{s['shield']:.0f} shield)" if s["shield"] else "")
                     for s in res.survivors) or "none"
    print(f"Surviving units: {surv}")
    print("Per unit:")
    for u in res.units:
        died = f"died at {u['died_at']:.4f} s" if u["died_at"] is not None else "alive"
        print(f"  {u['unit']:<16} {died:<20} attacks {u['attacks']:>3} (crits {u['crits']:>2})  casts {u['casts']:>2}  "
              f"dealt {u['damage_dealt']:>8.1f}  taken {u['damage_taken']:>8.1f}  shield absorbed {u['shield_absorbed']:>6.1f}")
    key = [e for e in res.trace if e["kind"] in ("target", "cast_resolve", "death", "ability_state")]
    print("Key events (target changes, ability resolutions, deaths):")
    for e in key:
        print("  " + _fmt_event(e))
    tail = [e for e in res.trace if e["kind"] != "mana"][-args.tail:]
    print(f"Last {len(tail)} events before the end:")
    for e in tail:
        print("  " + _fmt_event(e))
    if args.trace:
        print("Full event trace" + (" (mana gains omitted; --trace-mana to include)" if not args.trace_mana else "") + ":")
        for e in res.trace:
            if e["kind"] == "mana" and not args.trace_mana:
                continue
            print("  " + _fmt_event(e))
    if args.trace_json:
        Path(args.trace_json).write_text(json.dumps({
            "blue": blue.describe(), "red": red.describe(), "seed": args.seed, "trial": args.trial,
            "winner": res.winner, "duration": res.duration, "end_reason": res.end_reason,
            "survivors": res.survivors, "units": res.units, "trace": res.trace,
            "rule_overrides": rules.overrides, **BAL.stamp(args.balance),
        }, indent=1) + "\n", encoding="utf-8")
        print(f"Trace JSON written to {args.trace_json}")
    print("Rules not documented by Riot for 19.1 (status = value):")
    for line in _assumption_lines(units, rules):
        print("  " + line)
    return 0


def cmd_upgrade(args: argparse.Namespace) -> int:
    units, rules = _setup(args)
    m = load_matchup(args.matchup)
    res = compare(m, units, rules, rules_document(), trials=args.trials, seed=args.seed,
                  sensitivity=not args.no_sensitivity)
    res.update(BAL.stamp(args.balance))
    if args.balance != BAL.LAUNCH:
        print(BAL.describe(args.balance))
    print(render_compare(res))
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        print(f"\nJSON result written to {args.json}")
    return 0


def add_parsers(sub) -> None:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--seed", type=int, default=19)
    common.add_argument("--assume", action="append", metavar="UNIT_ID.field=value",
                        help="supply a unit value explicitly (reported as an assumption), e.g. DA_Syndra19.ad=40")
    common.add_argument("--rule", action="append", metavar="name=value",
                        help="override a combat rule, e.g. cast_time=0 or crit_damage=1.3")
    common.add_argument("--no-crit", action="store_true", help="crit chance 0: a fully deterministic fight")
    common.add_argument("--timing-profile", default="original", choices=["original", "live"],
                        help="combat timing profile (live: Requiem lands 0.90 s after mana spend)")
    common.add_argument("--balance", default=BAL.LAUNCH, choices=BAL.versions(),
                        help="dated balance version (default: the 19.1 launch snapshot); "
                             "19.1-2026-12-02 applies the December 2 Ahri fox-fire change")

    f = sub.add_parser("fight", parents=[common], help="simulate one fight between two editable boards")
    f.add_argument("blue", help="blue board JSON")
    f.add_argument("red", help="red board JSON")
    f.add_argument("--trial", type=int, default=0, help="trial index (selects the crit streams)")
    f.add_argument("--trace", action="store_true", help="print the full event trace")
    f.add_argument("--trace-mana", action="store_true", help="include mana gains in the trace")
    f.add_argument("--trace-json", help="write the full trace as JSON")
    f.add_argument("--tail", type=int, default=12, help="events shown before the end (default 12)")
    f.set_defaults(func=cmd_fight)

    u = sub.add_parser("upgrade", parents=[common], help="compare a 1-star and 2-star carry in a fixed matchup")
    u.add_argument("matchup", help="matchup JSON")
    u.add_argument("--trials", type=int, default=2000)
    u.add_argument("--no-sensitivity", action="store_true")
    u.add_argument("--json", help="also write the full result as JSON")
    u.set_defaults(func=cmd_upgrade)
