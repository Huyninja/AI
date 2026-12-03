"""Command line for the 5-1 decision checkpoint: an offline example of reaching, forking and resuming."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from . import planning_checkpoint as P
from .lobby import ROOT, load_lobby

EXAMPLE_FIXTURES = ROOT / "starts" / "examples" / "fixtures"



def early_win_patch(coach_seat: int = 0) -> dict[str, Any]:
    """Every opponent starts on 1 HP and loses the 4-7 PvE round: the coach wins before 5-1."""
    others = [str(k) for k in range(8) if k != coach_seat]
    return {"seats": {k: {"hp": 1} for k in others},
            "scenario_outcomes": {"4-7": {"seats": {k: {"result": "loss", "hp_loss": 5, "rewards": {}} for k in others}}}}


CASES = (
    {"title": "reached: dev-020, seed 0, opening keep_later (roll at 5-1), alternate keep_free",
     "fixture": "dev-020.json", "seed": 0, "opening": "keep_later", "alternate": "keep_free"},
    {"title": "eliminated before the decision: dev-008, seed 0 (coach dies at 4-5)",
     "fixture": "dev-008.json", "seed": 0, "opening": "keep_later", "alternate": "keep_free"},
    {"title": "lobby finished before the decision: dev-041, seed 0, every opponent on 1 HP and losing 4-7",
     "fixture": "dev-041.json", "seed": 0, "opening": "keep_later", "alternate": "keep_free", "early_win": True},
)


def _units(units: list[dict[str, Any]]) -> str:
    return ", ".join(f"{u['champion']} {u['star']}*" for u in units) or "-"


def _short(a: dict[str, Any] | None) -> str:
    if a is None:
        return "(no action)"
    return " ".join(str(a[k]) for k in ("type", "slot", "champion", "location", "index") if k in a)


def _coach_line(c: dict[str, Any], where: str = "at the cutoff") -> str:
    if c["alive"] and not c["placement_confirmed"]:
        return f"alive {where}, {c['hp']} HP, {c['gold']} gold, level {c['level']} (no confirmed place)"
    if c["early_victory"] or (c["alive"] and c["placement"] == 1):
        return f"won (place 1), {c['hp']} HP"
    return f"eliminated at {c['eliminated_at']}, place {c['placement']}"


def run_case(fixture: str | Path, seed: int, opening: str, alternate: str, *, patch: dict | None = None,
             title: str | None = None, checkpoint_out: str | None = None, observation_out: str | None = None) -> dict[str, Any]:
    t0 = time.time()
    spec = load_lobby(Path(fixture), json.loads(json.dumps(patch)) if patch else None)
    d = P.reach_decision(spec, seed, opening)
    ck = d.checkpoint
    try:
        shown = Path(fixture).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        shown = str(fixture)
    lines = [f"== {title or Path(fixture).name}", f"fixture {shown}, gameplay seed {seed}, coach seat {ck['coach_seat']}"]
    res = ck["controller"]["resolved"]
    lines.append(f"opening controller: {json.dumps(res, sort_keys=True)}")
    lines.append(f"outcome: {d.outcome}; stopped at {ck['stop_stage']}; coach {_coach_line(ck['coach'], 'at the stop')}")
    pre = ck["prefix"]
    lines.append(f"prefix: {pre['length']} actions ({len(pre['coach_action_indices'])} by the coach); "
                 f"opponent actions at {ck['decision_stage']} before the coach's turn: {len(pre['opponent_actions_at_decision_stage'])}")
    if d.observation is not None:
        o = d.observation
        lines.append(f"{o['stage']} observation: {o['hp']} HP, {o['gold']} gold, level {o['level']} ({o['xp']}/{o['xp_to_next']} XP), "
                     f"streak {o['streak']['type']} {o['streak']['length']}, bench free {o['bench_free']}")
        lines.append(f"  board {_units(o['board'])}; bench {_units(o['bench'])}")
        lines.append(f"  shop {o['shop']}{' (locked)' if o['shop_locked'] else ''}; "
                     f"{len(o['legal_actions'])} legal actions: {sorted({a['type'] for a in o['legal_actions']})}")
    orig = P.fork(ck, label="original")
    again = P.play_uninterrupted(spec, seed, opening)
    cmp = P.compare(orig, again)
    lines.append(f"resumed original vs uninterrupted game: actions {cmp['actions']}, ledger {cmp['ledger']}, "
                 f"per-seat state {cmp['seats']} -> {'identical' if cmp['identical'] else 'DIFFERENT'}")
    alt = P.fork(ck, alternate, label="alternate")
    alt_first = P.fork(ck, alternate, label="alternate")
    orig_after = P.fork(ck, label="original")
    order_ok = alt_first.result == alt.result and orig_after.result == orig.result
    lines.append(f"fork order (alternate first, then original) gives the same results: {order_ok}")
    diff = P.first_difference(ck, orig, alt)
    if diff is None:
        lines.append(f"first differing action: none (the alternate '{alternate}' plays the same actions)")
    else:
        lines.append(f"first differing action: #{diff['index']} at {diff['stage']} ({diff['after_prefix']} after the prefix): "
                     f"original {_short(diff['original'])} (cost {diff['cost']['original']}) vs "
                     f"alternate {_short(diff['alternate'])} (cost {diff['cost']['alternate']})")
    lines.append(f"original  ({opening}): {_coach_line(orig.coach)}")
    lines.append(f"alternate ({alternate}): {_coach_line(alt.coach)}")
    if orig.coach == alt.coach:
        lines.append("tie: both continuations end in the same coach result")
    lines.append(f"({time.time() - t0:.1f} s)")
    if checkpoint_out:
        Path(checkpoint_out).write_text(json.dumps(ck, indent=1) + "\n", encoding="utf-8")
    if observation_out and d.observation is not None:
        Path(observation_out).write_text(json.dumps(d.observation, indent=1) + "\n", encoding="utf-8")
    return {"text": "\n".join(lines), "outcome": d.outcome, "identical": cmp["identical"], "order_independent": order_ok}


def cmd_example(args) -> int:
    if args.fixture:
        cases = [{"fixture": args.fixture, "seed": args.seed, "opening": args.opening, "alternate": args.alternate}]
    else:
        cases = [{**c, "fixture": str(EXAMPLE_FIXTURES / c["fixture"])} for c in CASES]
    ok = True
    for c in cases:
        fx = c["fixture"]
        if args.coach_seat:
            out = Path(fx).with_name(Path(fx).stem + f".seat{args.coach_seat}.json")
            fx = str(P.coach_seat_variant(fx, args.coach_seat, out))
        patch = early_win_patch(args.coach_seat) if c.get("early_win") else None
        r = run_case(fx, c["seed"], c["opening"], c["alternate"], patch=patch, title=c.get("title"),
                     checkpoint_out=args.checkpoint_out, observation_out=args.observation_out)
        print(r["text"] + "\n")
        ok &= r["identical"] and r["order_independent"]
    return 0 if ok else 1


def add_parser(sub) -> None:
    e = sub.add_parser("checkpoint-example",
                       help="reach the 5-1 decision, fork twice and check resumption (three canned cases by default)")
    e.add_argument("fixture", nargs="?", help="a lobby fixture (default: the three checked-in example cases)")
    e.add_argument("--seed", type=int, default=0)
    e.add_argument("--opening", default="keep_later", help="coach_lab plan or policy name for 4-5 to 4-7")
    e.add_argument("--alternate", default="keep_free", help="controller for the alternate fork from 5-1")
    e.add_argument("--coach-seat", type=int, default=0,
                   help="move the coach to this seat first (writes <fixture>.seat<N>.json next to the fixture)")
    e.add_argument("--checkpoint-out", help="write the checkpoint (harness only) to this file")
    e.add_argument("--observation-out", help="write the coach's 5-1 observation to this file")
    e.set_defaults(func=cmd_example)
