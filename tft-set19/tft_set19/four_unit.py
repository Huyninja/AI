"""Four-versus-four direct fights under the opt-in flexible-formation profiles (``combatdata/set19_flex.json``).

Boards are plain JSON: ``{"name": ..., "units": [{"champion", "star", "row", "col", "slot"?, "item"?}]}`` in the
side's own coordinates (row 1 = front, col 1 = left). ``item`` may be the pilot Giant's Belt
(``DA_Component_GiantsBelt``, +150 HP from the ``belt-v3`` item profile, unchanged semantics).

* ``fight(blue, red, seed=..., profile="flex-v1", trace=False)`` plays one orientation and returns the winner,
  end reason, duration, per-unit results and (optionally) the trace.
* ``python -m tft_set19.four_unit mechanics`` writes the movement-and-retargeting replay to
  ``examples/four_unit/``.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from functools import cache
from pathlib import Path
from typing import Any

from .combat.board import COLS, ROWS_PER_SIDE, Board, Placement, to_global
from .combat.data import load_rules, load_trait_breakpoints, load_units
from .combat.flex import FlexRules, TraitEffect, run_flex_fight
from .lobby import ROOT, item_profile

PROFILES_PATH = ROOT / "combatdata" / "set19_flex.json"
EXAMPLES = ROOT / "examples" / "four_unit"
FIXTURES = EXAMPLES / "fixtures"
BELT = "DA_Component_GiantsBelt"
SOURCES = ("tft_set19/combat/flex.py", "tft_set19/combat/sim.py", "tft_set19/combat/board.py",
           "tft_set19/combat/data.py", "tft_set19/four_unit.py")


class BoardError(ValueError):
    pass


def _lf(path: Path) -> bytes:
    return path.read_bytes().replace(b"\r\n", b"\n")


def _canon(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


@cache
def _profiles_doc() -> dict[str, Any]:
    return json.loads(PROFILES_PATH.read_text(encoding="utf-8"))


def profile_names() -> list[str]:
    return list(_profiles_doc()["profiles"])


def profile(name: str = "flex-v1") -> dict[str, Any]:
    """The profile record, with its hash over the profile entry, its unit files and the engine sources."""
    doc = _profiles_doc()["profiles"]
    if name not in doc:
        raise BoardError(f"unknown profile {name!r}; known: {', '.join(doc)}")
    rec = copy.deepcopy(doc[name])
    files = list(rec["unit_files"]) + ["combatdata/set19_rules.json", "rulesets/item_profiles_v3.json", *SOURCES]
    rec["id"] = name
    rec["input_sha256"] = {f: hashlib.sha256(_lf(ROOT / f)).hexdigest() for f in files}
    rec["sha256"] = hashlib.sha256(_canon({"profile": doc[name], "inputs": rec["input_sha256"]})).hexdigest()
    return rec


@cache
def _engine(name: str):
    rec = profile(name)
    units: dict = {}
    for f in rec["unit_files"]:
        units.update(load_units(ROOT / f))
    rules = load_rules().with_timing_profile(rec["timing_profile"])
    effects = tuple(TraitEffect(trait=t, **{k: v for k, v in e.items() if k in (
        "breakpoint", "counts", "recipients", "stat", "amount", "enabled")}) for t, e in rec["trait_effects"].items())
    flex = FlexRules(step_seconds=float(rec["rules"]["step_seconds"]["value"]), trait_effects=effects,
                     unknown_breakpoint_max_units=int(rec["unknown_breakpoint_max_units"]),
                     breakpoints=load_trait_breakpoints())
    return rec, units, rules, flex


def board(doc: dict[str, Any], profile_name: str = "flex-v1") -> Board:
    """A Board from a JSON board, checked against the profile's roster and the hex grid."""
    rec, units, _, _ = _engine(profile_name)
    belt = item_profile("belt-v3")
    problems, seen, slots, placements = [], set(), set(), []
    for i, u in enumerate(doc.get("units", [])):
        where = f"{doc.get('name', 'board')} units[{i}]"
        champ, star, row, col = u.get("champion"), u.get("star"), u.get("row"), u.get("col")
        slot = u.get("slot", champ)
        if champ not in rec["roster"]:
            problems.append(f"{where}: {champ!r} is not in profile {profile_name} (roster {', '.join(rec['roster'])})")
            continue
        if star not in (1, 2, 3):
            problems.append(f"{where}: star must be 1, 2 or 3")
        if not isinstance(row, int) or not 1 <= row <= ROWS_PER_SIDE or not isinstance(col, int) or not 1 <= col <= COLS:
            problems.append(f"{where}: row must be 1-{ROWS_PER_SIDE} and col 1-{COLS}")
            continue
        if (row, col) in seen:
            problems.append(f"{where}: two units on row {row} col {col}")
        if slot in slots:
            problems.append(f"{where}: slot {slot!r} is used twice (give duplicates their own 'slot')")
        seen.add((row, col))
        slots.add(slot)
        item = u.get("item")
        if item not in (None, BELT):
            problems.append(f"{where}: item must be {BELT} or absent")
        placements.append(Placement(champ, star, row, col, slot, belt["bonus"]["hp"] if item == BELT else 0.0))
    if not placements and not problems:
        problems.append(f"{doc.get('name', 'board')}: no units")
    if problems:
        raise BoardError("invalid board:\n  - " + "\n  - ".join(problems))
    return Board(doc.get("name", "board"), placements)


def fight(blue: dict[str, Any], red: dict[str, Any], *, seed: int, profile_name: str = "flex-v1", trial: int = 0,
          trace: bool = False) -> dict[str, Any]:
    """One orientation of a direct fight. ``winner`` is "blue", "red" or None (draw or unresolved)."""
    rec, units, rules, flex = _engine(profile_name)
    res = run_flex_fight(board(blue, profile_name), board(red, profile_name), units, rules, flex=flex,
                         seed=seed, trial=trial, trace=trace)
    out = {"profile": profile_name, "profile_sha256": rec["sha256"], "seed": seed, "trial": trial,
           "winner": res.winner, "end_reason": res.end_reason, "duration": res.duration,
           "initiative_draws": res.deciding[0]["initiative_draws"], "traits": res.deciding[0]["traits"],
           "units": res.units}
    if trace:
        out["trace"] = res.trace
    return out


def board_sha256(doc: dict[str, Any]) -> str:
    return hashlib.sha256(_canon(doc)).hexdigest()


# ---------------------------------------------------------------------------
# Checkpoint 1: the movement-and-retargeting replay
# ---------------------------------------------------------------------------

def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def _first(trace: list[dict[str, Any]], pred) -> dict[str, Any] | None:
    return next((e for e in trace if pred(e)), None)


def check_trace(trace: list[dict[str, Any]], result: dict[str, Any], step: float,
                profile_name: str = "flex-v1") -> dict[str, Any]:
    """Independent checks over a trace: no shared hexes, no out-of-range attacks, every step one hex taking
    ``step`` seconds."""
    from .combat.board import hex_distance
    units = _engine(profile_name)[1]
    ranges = {u["unit"]: int(units[u["champion"]].stats["range"]) for u in result["units"]}
    pos = {u: tuple(p) for u, p in _first(trace, lambda e: e["kind"] == "combat_start")["positions"].items()}
    reserved: dict[str, tuple] = {}
    alive = set(pos)
    problems = []
    max_same_t, run, last_t = 0, 0, None
    for e in trace:
        run = run + 1 if e["t"] == last_t else 1
        last_t = e["t"]
        max_same_t = max(max_same_t, run)
        k = e["kind"]
        if k == "move_start":
            if tuple(e["origin"]) != pos[e["unit"]]:
                problems.append(f"{e['unit']} starts a step from {e['origin']} but stands on {pos[e['unit']]}")
            if hex_distance(tuple(e["origin"]), tuple(e["dest"])) != 1:
                problems.append(f"{e['unit']} step is not one hex")
            if abs(e["arrive"] - e["t"] - step) > 1e-6:
                problems.append(f"{e['unit']} step does not take {step} s")
            reserved[e["unit"]] = tuple(e["dest"])
        elif k == "move":
            pos[e["unit"]] = tuple(e["new"])
            reserved.pop(e["unit"], None)
        elif k == "death":
            alive.discard(e["unit"])
            reserved.pop(e["unit"], None)
        elif k == "attack":
            a, b = e["unit"], e["target_unit"]
            d = hex_distance(pos[a], pos[b])
            if d > ranges[a]:
                problems.append(f"{a} attacks {b} from {d} hexes (range {ranges[a]})")
            if a not in alive or b not in alive:
                problems.append(f"{a} attacks {b} but one of them is dead")
        held = [pos[u] for u in alive] + [reserved[u] for u in reserved if u in alive]
        if len(held) != len(set(held)):
            problems.append(f"two units share a hex at t={e['t']}")
    return {"problems": problems, "max_events_at_one_instant": max_same_t}


def _summary(trace: list[dict[str, Any]]) -> dict[str, Any]:
    first_move = _first(trace, lambda e: e["kind"] == "move")
    retarget = _first(trace, lambda e: e["kind"] == "target" and e.get("reason") == "previous target dead")
    blocked = _first(trace, lambda e: e["kind"] == "blocked")
    after_block = None
    if blocked:
        after_block = _first(trace, lambda e: e["kind"] == "move_start" and e["unit"] == blocked["unit"]
                             and e["t"] > blocked["t"])
    return {"first_move": first_move, "first_retarget_after_death": retarget, "first_blocked": blocked,
            "first_step_after_blocked": after_block}


def mechanics_replay(name: str) -> dict[str, Any]:
    fx = load_fixture(name)
    rec, *_ = _engine(fx.get("profile", "flex-v1"))
    step = float(rec["rules"]["step_seconds"]["value"])
    run = lambda b, r: fight(b, r, seed=fx["seed"], profile_name=fx.get("profile", "flex-v1"), trace=True)  # noqa: E731
    a, b = run(fx["blue"], fx["red"]), run(fx["blue"], fx["red"])
    swapped = run(fx["red"], fx["blue"])
    side_of = {"blue": fx["blue"]["name"], "red": fx["red"]["name"], None: None}
    side_of_swapped = {"blue": fx["red"]["name"], "red": fx["blue"]["name"], None: None}
    first_attack, first_step = {}, {}
    for e in a["trace"]:
        if e["kind"] == "attack":
            first_attack.setdefault(e["actor"], e["t"])
        if e["kind"] == "move_start":
            first_step.setdefault(e["actor"], e["t"])
    ranged = sorted(x for x, t in first_attack.items() if t < first_step.get(x, float("inf")) and "Taric" not in x)
    return {
        "schema": "tft-four-unit-mechanics/v1", "fixture": name, "description": fx["description"],
        "profile": a["profile"], "profile_sha256": a["profile_sha256"], "seed": fx["seed"],
        "boards": {"blue": fx["blue"], "red": fx["red"]},
        "result": {k: a[k] for k in ("winner", "end_reason", "duration", "initiative_draws")},
        "winner_board": side_of[a["winner"]],
        "replayed_identically": a == b,
        "checks": check_trace(a["trace"], a, step, fx.get("profile", "flex-v1")),
        "step_seconds": step,
        "ranged_units_attacking_before_any_step": ranged,
        "summary": _summary(a["trace"]),
        "sides_swapped": {"winner": swapped["winner"], "winner_board": side_of_swapped[swapped["winner"]],
                          "end_reason": swapped["end_reason"], "duration": swapped["duration"],
                          "same_winning_board": side_of_swapped[swapped["winner"]] == side_of[a["winner"]]},
        "units": a["units"],
        "trace": a["trace"],
    }


def _fmt(e: dict[str, Any] | None) -> str:
    if not e:
        return "none"
    keep = {k: v for k, v in e.items() if k not in ("actor",)}
    return "`" + json.dumps(keep) + "`"


def render_mechanics(recs: list[dict[str, Any]]) -> str:
    lines = ["# Four-unit mechanics replay (flex-v1)", "",
             "Generated by `python -m tft_set19.four_unit mechanics`. Positions are global `[row, col]` (blue rows 0-3, "
             "red rows 4-7); `*_local` is the side's own `[row, col]`, which goes to 0 or below once a unit crosses "
             "into the enemy half.", ""]
    for r in recs:
        s, sw, c = r["summary"], r["sides_swapped"], r["checks"]
        lines += [f"## {r['fixture']}", "", r["description"], "",
                  f"- Seed {r['seed']}, profile `{r['profile']}` (`{r['profile_sha256'][:16]}…`).",
                  f"- Result: **{r['winner_board']}** ({r['result']['winner']}) by {r['result']['end_reason']} after "
                  f"{r['result']['duration']} s.",
                  f"- Replaying the same input and seed gives an identical result and trace: {r['replayed_identically']}.",
                  f"- Sides swapped: {sw['winner_board']} ({sw['winner']}) by {sw['end_reason']} after {sw['duration']} s; "
                  f"same winning board: {sw['same_winning_board']}.",
                  f"- Checks: {'no problems' if not c['problems'] else c['problems']} (no shared hex, no out-of-range "
                  f"attack, every step one hex and {r['step_seconds']} s); at most {c['max_events_at_one_instant']} events at one instant.",
                  f"- Ranged units whose first attack came before any step: "
                  f"{', '.join(r['ranged_units_attacking_before_any_step']) or 'none'}.",
                  f"- First movement: {_fmt(s['first_move'])}",
                  f"- First retarget after a death: {_fmt(s['first_retarget_after_death'])}"]
        if s["first_blocked"]:
            lines += [f"- First blocked unit: {_fmt(s['first_blocked'])}",
                      f"- Its first step once the path opened: {_fmt(s['first_step_after_blocked'])}"]
        lines.append("")
    lines += ["```sh", "python -m tft_set19.four_unit mechanics", "python -m pytest -q tests/test_four_unit.py", "```", ""]
    return "\n".join(lines)


MECHANICS = ("route_and_retarget", "blocked_then_open")


def write_mechanics(out: Path = EXAMPLES) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    recs = [mechanics_replay(n) for n in MECHANICS]
    paths = []
    for r in recs:
        p = out / f"mechanics_{r['fixture']}.json"
        p.write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
        paths.append(p)
    md = out / "mechanics_replay.md"
    md.write_text(render_mechanics(recs), encoding="utf-8")
    return paths + [md]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.four_unit", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mechanics", help="write the movement-and-retargeting replay")
    m.add_argument("--out", type=Path, default=EXAMPLES)
    f = sub.add_parser("fight", help="one fight between two board files")
    f.add_argument("blue", type=Path)
    f.add_argument("red", type=Path)
    f.add_argument("--seed", type=int, default=0)
    f.add_argument("--profile", default="flex-v1")
    f.add_argument("--trace", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "mechanics":
        for p in write_mechanics(args.out):
            print(p)
    elif args.cmd == "fight":
        load = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
        print(json.dumps(fight(load(args.blue), load(args.red), seed=args.seed, profile_name=args.profile,
                               trace=args.trace), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
