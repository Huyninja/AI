"""Direct fights under the flex-v2 profiles (``combatdata/set19_flex_v2.json``): the 2026-12-03 evidence corrections.

Boards use the v1 JSON format (``four_unit``). The API for other callers:

* ``fight(blue, red, seed=..., profile_name=...)`` plays one orientation. ``outcome`` is ``blue``, ``red``,
  ``draw`` (mutual elimination), ``unresolved`` (timeout or stalemate) or ``unsupported`` (the fight reached an
  effect the profile cannot resolve; ``unsupported`` then names the entity and field). Invalid boards raise
  ``BoardError`` before anything runs.
* ``comp(doc, profile_name)`` validates a board against the profile's comparison fixture, when it has one, and
  returns its spend, Belt holders, coordinates and active traits.
* ``paired(a, b, seeds=..., profile_name=...)`` plays every seed in both orientations.

``python -m tft_set19.four_unit_v2 corrections`` writes the paired correction replays to ``examples/four_unit_v2/``.
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import hashlib
import json
from functools import cache
from pathlib import Path
from typing import Any

from .combat import abilities_v2, experimental  # noqa: F401  (register abilities)
from .combat.board import COLS, ROWS_PER_SIDE, Board, Placement, to_global
from .combat.data import MissingData, load_rules, load_trait_breakpoints, load_units
from .combat.flex import TraitEffect
from .combat.flex2 import FlexFight2, TraitImpl, Unsupported, V2Rules, run_flex2_fight
from .combat.sim import NotModeled, UnresolvedRule
from .four_unit import BELT, BoardError, board_sha256, load_board
from .lobby import ROOT, item_profile

PROFILES_PATH = ROOT / "combatdata" / "set19_flex_v2.json"
EXAMPLES = ROOT / "examples" / "four_unit_v2"
SOURCES = ("tft_set19/combat/flex2.py", "tft_set19/combat/abilities_v2.py", "tft_set19/combat/flex.py",
           "tft_set19/combat/sim.py", "tft_set19/combat/board.py", "tft_set19/combat/data.py",
           "tft_set19/four_unit_v2.py")
INPUTS = ("combatdata/set19_rules.json", "rulesets/item_profiles_v3.json", "combatdata/set19_traits_v2.json",
          "research/evidence/set19_evidence_2026-12-03.json")
OUTCOMES = ("blue", "red", "draw", "unresolved", "unsupported")


def _lf(path: Path) -> bytes:
    return path.read_bytes().replace(b"\r\n", b"\n")


def _canon(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


@cache
def _doc() -> dict[str, Any]:
    return json.loads(PROFILES_PATH.read_text(encoding="utf-8"))


def profile_names() -> list[str]:
    return list(_doc()["profiles"])


def _set_path(d: dict[str, Any], path: str, value: Any) -> None:
    keys = path.split(".")
    for k in keys[:-1]:
        if k not in d or not isinstance(d[k], dict):
            raise BoardError(f"profile path {path!r}: no key {k!r}")
        d = d[k]
    if keys[-1] not in d:
        raise BoardError(f"profile path {path!r}: no key {keys[-1]!r}")
    d[keys[-1]] = value


@cache
def _resolved(name: str) -> dict[str, Any]:
    doc = _doc()
    if name not in doc["profiles"]:
        raise BoardError(f"unknown profile {name!r}; known: {', '.join(doc['profiles'])}")
    rec = copy.deepcopy(doc["defaults"])
    for path, value in doc["profiles"][name]["set"].items():
        _set_path(rec, path, value)
    rec["purpose"] = doc["profiles"][name]["purpose"]
    return rec


def profile(name: str = "flex-v2-experimental") -> dict[str, Any]:
    """The resolved profile with its hash over the resolved entry, its data files and the engine sources."""
    rec = copy.deepcopy(_resolved(name))
    files = list(rec["unit_files"]) + list(INPUTS) + list(SOURCES)
    rec["id"] = name
    rec["input_sha256"] = {f: hashlib.sha256(_lf(ROOT / f)).hexdigest() for f in files}
    rec["sha256"] = hashlib.sha256(_canon({"profile": _resolved(name), "inputs": rec["input_sha256"]})).hexdigest()
    return rec


@cache
def catalog() -> dict[str, Any]:
    return json.loads((ROOT / "combatdata" / "set19_traits_v2.json").read_text(encoding="utf-8"))


def trait_impls(rec: dict[str, Any]) -> tuple[TraitImpl, ...]:
    out = []
    for tid, e in rec["traits"]["implementations"].items():
        out.append(TraitImpl(trait_id=tid, kind=e["kind"], tiers=tuple(e.get("tiers", ())), enabled=e.get("enabled", True),
                             formula=e.get("formula", "additive"),
                             missing=tuple((int(k), v) for k, v in e.get("missing", {}).items())))
    return tuple(out)


@cache
def _engine(name: str):
    rec = profile(name)
    units: dict = {}
    for f in rec["unit_files"]:
        units.update(load_units(ROOT / f))
    rules = load_rules().with_timing_profile(rec["timing_profile"])
    tr = rec["traits"]
    legacy = tuple(TraitEffect(trait=t, **{k: v for k, v in e.items() if k in (
        "breakpoint", "counts", "recipients", "stat", "amount", "enabled")}) for t, e in tr["legacy_effects"].items())
    rr = rec["rules"]
    flex = V2Rules(step_seconds=float(rr["step_seconds"]["value"]), trait_effects=legacy,
                   unknown_breakpoint_max_units=int(tr["unknown_breakpoint_max_units"]),
                   breakpoints=load_trait_breakpoints(), first_move_delay=float(rr["first_move_delay"]["value"]),
                   trait_mode=tr["mode"], catalog=catalog()["traits"], trait_impls=trait_impls(rec),
                   order_mode=rr["order_mode"]["value"], cone_geometry=rec["annie"]["cone_geometry"],
                   cone_geometries=rec["cone_geometries"], cone_sample=rec["annie"]["cone_sample"],
                   annie_debuffs=bool(rec["annie"]["debuffs"]), strict=bool(rec["strict"]))
    return rec, units, rules, flex


def board(doc: dict[str, Any], profile_name: str = "flex-v2-experimental") -> Board:
    """A Board from a JSON board, checked against the profile's roster, the hex grid and item names."""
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


def unit_gold(b: Board, units: dict) -> int:
    return sum(units[u.champion].cost * 3 ** (u.star - 1) for u in b.units)


def comp(doc: dict[str, Any], profile_name: str = "flex-v2-experimental") -> dict[str, Any]:
    """Validate a board against the profile's comparison fixture (if any) and its trait support; return its
    accounting. Each violated limit is named. A profile without a fixture accepts any legal formation."""
    rec, units, rules, flex = _engine(profile_name)
    fx = rec["comparison_fixture"]
    b = board(doc, profile_name)
    problems = []
    spend = unit_gold(b, units)
    holders = [u.slot for u in b.units if u.bonus_hp]
    if fx is not None:
        if len(b.units) != fx["units"]:
            problems.append(f"{len(b.units)} units; the comparison fixture fields exactly {fx['units']} (level {fx['level']})")
        if any(u.star not in fx["stars"]["allowed"] for u in b.units):
            problems.append(f"stars must be one of {fx['stars']['allowed']}")
        twos = sum(u.star == 2 for u in b.units)
        if twos > fx["stars"]["max_two_star_units"]:
            problems.append(f"{twos} two-star units; at most {fx['stars']['max_two_star_units']}")
        if len(holders) > fx["belt"]["max_per_board"]:
            problems.append(f"{len(holders)} Belts; at most {fx['belt']['max_per_board']}")
        if spend > fx["unit_gold_ceiling"]:
            problems.append(f"unit spend {spend} gold exceeds the ceiling {fx['unit_gold_ceiling']}")
    probe = None
    try:
        probe = FlexFight2(b, b, units, rules, flex=flex, seed=0)
    except Unsupported as exc:
        problems += [f"{e['entity']} {e['field']}: {e['reason']}" for e in exc.errors if e.get("team") == "blue"]
    except (NotModeled, UnresolvedRule, MissingData) as exc:
        problems.append(str(exc))
    if problems:
        raise BoardError(f"{doc.get('name', 'board')} is not a legal {profile_name} comp:\n  - " + "\n  - ".join(problems))
    return {"name": b.name, "profile": profile_name, "profile_sha256": rec["sha256"], "sha256": board_sha256(doc),
            "unit_gold": spend, "comparison_fixture": None if fx is None else {
                k: fx[k] for k in ("units", "level", "unit_gold_ceiling")},
            "belt_holders": holders,
            "frontline": [u.slot for u in b.units if units[u.champion].role_category == "Tank"],
            "coordinates": {u.slot: {"row": u.row, "col": u.col, "global": list(to_global("blue", u.row, u.col))}
                            for u in b.units},
            "active_traits": [{k: t.get(k) for k in ("trait", "trait_id", "count", "breakpoint", "enabled")}
                              for t in probe.trait_log if t["team"] == "blue"],
            "trait_counts": (probe.trait_state.get("blue") or {}).get("counts")}


def fight(blue: dict[str, Any], red: dict[str, Any], *, seed: int, profile_name: str = "flex-v2-experimental",
          trial: int = 0, trace: bool = False, trait_teams: tuple[str, ...] | None = None,
          validate: bool = False) -> dict[str, Any]:
    """One orientation. ``validate=True`` checks both boards with ``comp`` first."""
    rec, units, rules, flex = _engine(profile_name)
    if validate:
        comp(blue, profile_name)
        comp(red, profile_name)
    if trait_teams is not None:
        flex = dataclasses.replace(flex, trait_teams=tuple(trait_teams))
    bb, rb = board(blue, profile_name), board(red, profile_name)
    out = {"profile": profile_name, "profile_sha256": rec["sha256"], "seed": seed, "trial": trial,
           "blue": {"name": blue.get("name"), "sha256": board_sha256(blue)},
           "red": {"name": red.get("name"), "sha256": board_sha256(red)}, "trait_teams": list(flex.trait_teams)}
    fx = FlexFight2(bb, rb, units, rules, flex=flex, seed=seed, trial=trial, trace=trace)
    try:
        res = fx.run()
    except Unsupported as exc:
        out.update(winner=None, outcome="unsupported", end_reason="unsupported", duration=round(fx.t, 4),
                   unsupported=exc.to_dict(), survivors=None, units=None)
        if trace:
            out["trace"] = fx.trace
        return out
    outcome = (res.winner if res.winner in ("blue", "red") else
               "draw" if res.end_reason == "mutual_elimination" else "unresolved")
    out.update(winner=res.winner, outcome=outcome, end_reason=res.end_reason, duration=res.duration,
               survivors=res.survivors, initiative_draws=res.deciding[0]["initiative_draws"],
               traits=res.deciding[0]["traits"], cone_audit=res.deciding[0]["cone_audit"], units=res.units)
    if trace:
        out["trace"] = res.trace
    return out


def safe_fight(blue: dict[str, Any], red: dict[str, Any], **kw: Any) -> dict[str, Any]:
    """``fight``, but an unsupported trait at construction time is also returned as ``outcome: unsupported``."""
    try:
        return fight(blue, red, **kw)
    except Unsupported as exc:
        rec = profile(kw.get("profile_name", "flex-v2-experimental"))
        return {"profile": rec["id"], "profile_sha256": rec["sha256"], "seed": kw.get("seed"), "winner": None,
                "outcome": "unsupported", "end_reason": "unsupported", "duration": 0.0, "unsupported": exc.to_dict()}


def paired(a: dict[str, Any], b: dict[str, Any], *, seeds, profile_name: str, trait_teams_a: bool | None = None) -> list[dict]:
    """Every seed in both orientations; ``a_result`` is a's result (win/loss/draw/unresolved/unsupported).
    ``trait_teams_a``: True applies implemented trait effects to ``a`` only (matched one-sided comparison)."""
    rows = []
    for sd in seeds:
        for a_side in ("blue", "red"):
            teams = None if trait_teams_a is None else ((a_side,) if trait_teams_a else ())
            o = safe_fight(a, b, seed=sd, profile_name=profile_name, trait_teams=teams) if a_side == "blue" else \
                safe_fight(b, a, seed=sd, profile_name=profile_name, trait_teams=teams)
            res = {"blue": "win" if a_side == "blue" else "loss", "red": "win" if a_side == "red" else "loss"}.get(
                o["outcome"], o["outcome"])
            rows.append({"seed": sd, "a_side": a_side, "a_result": res, "end_reason": o["end_reason"],
                         "duration": o["duration"], **({"unsupported": o["unsupported"]} if "unsupported" in o else {})})
    return rows


def tally(rows: list[dict]) -> dict[str, dict[str, int]]:
    keys = ("win", "loss", "draw", "unresolved", "unsupported")
    out = {}
    for side in ("blue", "red"):
        rs = [r["a_result"] for r in rows if r["a_side"] == side]
        out[side] = {k: rs.count(k) for k in keys}
    out["total"] = {k: out["blue"][k] + out["red"][k] for k in keys}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.four_unit_v2", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fight", help="one fight between two board files")
    f.add_argument("blue", type=Path)
    f.add_argument("red", type=Path)
    f.add_argument("--seed", type=int, default=0)
    f.add_argument("--profile", default="flex-v2-experimental")
    f.add_argument("--trace", action="store_true")
    f.add_argument("--comp", action="store_true", help="validate both boards against the comparison fixture first")
    sub.add_parser("profiles", help="list profiles with their hashes")
    c = sub.add_parser("corrections", help="write the paired correction replays")
    c.add_argument("--out", type=Path, default=EXAMPLES)
    args = ap.parse_args(argv)
    if args.cmd == "fight":
        load = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
        print(json.dumps(safe_fight(load(args.blue), load(args.red), seed=args.seed, profile_name=args.profile,
                                    trace=args.trace, validate=args.comp), indent=1))
    elif args.cmd == "profiles":
        for n in profile_names():
            print(n, profile(n)["sha256"])
    elif args.cmd == "corrections":
        from . import corrections_v2
        for p in corrections_v2.write(args.out):
            print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
