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
import dataclasses
import hashlib
import json
from functools import cache
from pathlib import Path
from typing import Any

from .combat import experimental  # noqa: F401  (registers experimental abilities; unused by supported units)
from .combat.board import COLS, ROWS_PER_SIDE, Board, Placement, to_global
from .combat.data import MissingData, load_rules, load_trait_breakpoints, load_units
from .combat.flex import FlexFight, FlexRules, TraitEffect, run_flex_fight
from .combat.sim import NotModeled, UnresolvedRule
from .lobby import ROOT, item_profile

PROFILES_PATH = ROOT / "combatdata" / "set19_flex.json"
EXAMPLES = ROOT / "examples" / "four_unit"
FIXTURES = EXAMPLES / "fixtures"
BELT = "DA_Component_GiantsBelt"
SOURCES = ("tft_set19/combat/flex.py", "tft_set19/combat/experimental.py", "tft_set19/combat/sim.py",
           "tft_set19/combat/board.py", "tft_set19/combat/data.py", "tft_set19/four_unit.py")
BOARDS = EXAMPLES / "boards"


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
          trace: bool = False, trait_teams: tuple[str, ...] | None = None) -> dict[str, Any]:
    """One orientation of a direct fight. ``winner`` is "blue", "red" or None (draw or unresolved).
    ``trait_teams`` limits implemented trait effects to those sides (for one-sided matched comparisons)."""
    rec, units, rules, flex = _engine(profile_name)
    if trait_teams is not None:
        flex = dataclasses.replace(flex, trait_teams=tuple(trait_teams))
    res = run_flex_fight(board(blue, profile_name), board(red, profile_name), units, rules, flex=flex,
                         seed=seed, trial=trial, trace=trace)
    out = {"profile": profile_name, "profile_sha256": rec["sha256"], "seed": seed, "trial": trial,
           "trait_teams": list(flex.trait_teams),
           "winner": res.winner, "end_reason": res.end_reason, "duration": res.duration,
           "initiative_draws": res.deciding[0]["initiative_draws"], "traits": res.deciding[0]["traits"],
           "units": res.units}
    if trace:
        out["trace"] = res.trace
    return out


def board_sha256(doc: dict[str, Any]) -> str:
    return hashlib.sha256(_canon(doc)).hexdigest()


# ---------------------------------------------------------------------------
# Four-unit comps: validation and the fight API for other callers
# ---------------------------------------------------------------------------

def comp(doc: dict[str, Any], profile_name: str = "flex-v1") -> dict[str, Any]:
    """Check a four-unit board against the profile's shared allowance and return its accounting: unit spend,
    Belt holders, coordinates, active traits and hash. Raises BoardError naming every problem."""
    rec, units, rules, flex = _engine(profile_name)
    br = rec["board_rules"]
    b = board(doc, profile_name)
    problems = []
    if len(b.units) != br["units"]:
        problems.append(f"{len(b.units)} units; the profile fields exactly {br['units']} (level {br['level']})")
    twos = sum(u.star == 2 for u in b.units)
    if any(u.star not in br["stars"]["allowed"] for u in b.units):
        problems.append(f"stars must be one of {br['stars']['allowed']}")
    if twos > br["stars"]["max_two_star_units"]:
        problems.append(f"{twos} two-star units; at most {br['stars']['max_two_star_units']}")
    holders = [u.slot for u in b.units if u.bonus_hp]
    if len(holders) > br["belt"]["max_per_board"]:
        problems.append(f"{len(holders)} Belts; at most {br['belt']['max_per_board']}")
    spend = sum(units[u.champion].cost * 3 ** (u.star - 1) for u in b.units)
    if spend > br["unit_gold_ceiling"]:
        problems.append(f"unit spend {spend} gold exceeds the ceiling {br['unit_gold_ceiling']}")
    try:
        probe = FlexFight(b, b, units, rules, flex=flex, seed=0)
    except (NotModeled, UnresolvedRule, MissingData) as exc:
        problems.append(str(exc).split(":", 1)[-1].strip() if "traits" in str(exc) else str(exc))
        probe = None
    if problems:
        raise BoardError(f"{doc.get('name', 'board')} is not a legal {profile_name} comp:\n  - " + "\n  - ".join(problems))
    return {"name": b.name, "profile": profile_name, "sha256": board_sha256(doc), "unit_gold": spend,
            "unit_gold_ceiling": br["unit_gold_ceiling"], "level": br["level"], "belt_holders": holders,
            "frontline": [u.slot for u in b.units if units[u.champion].role_category == "Tank"],
            "coordinates": {u.slot: {"row": u.row, "col": u.col, "global": list(to_global("blue", u.row, u.col))}
                            for u in b.units},
            "active_traits": [{k: t[k] for k in ("trait", "count", "breakpoint", "enabled", "stat", "amount")}
                              for t in probe.trait_log if t["team"] == "blue"]}


def comp_fight(blue: dict[str, Any], red: dict[str, Any], *, seed: int, profile_name: str = "flex-v1",
               trial: int = 0, trace: bool = False, trait_teams: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Validate two four-unit comps and play one orientation. Returns ``winner`` ("blue", "red" or None),
    ``outcome`` ("blue", "red", "draw" or "unresolved"), ``end_reason``, ``duration`` and optionally ``trace``.
    Invalid boards raise BoardError; a timeout or stalemate is "unresolved"."""
    comp(blue, profile_name)
    comp(red, profile_name)
    out = fight(blue, red, seed=seed, profile_name=profile_name, trial=trial, trace=trace, trait_teams=trait_teams)
    out["outcome"] = (out["winner"] if out["winner"] in ("blue", "red") else
                      "draw" if out["end_reason"] == "mutual_elimination" else "unresolved")
    return out


def load_board(name: str) -> dict[str, Any]:
    return json.loads((BOARDS / f"{name}.json").read_text(encoding="utf-8"))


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


# ---------------------------------------------------------------------------
# Checkpoint 2: trait effect replay, side-swapped smoke run, annotated fight
# ---------------------------------------------------------------------------

EXP, EXP_OFF = "flex-v1-experimental", "flex-v1-experimental-arcanist-off"
SMOKE_SEEDS = tuple(range(940000, 940064))
TRAIT_SEED = 940000


def breakpoint_cases(profile_name: str = EXP) -> list[dict[str, Any]]:
    """Arcanist counts just below and at its breakpoint, with a duplicate champion."""
    _, units, rules, flex = _engine(profile_name)
    dummy = {"name": "dummy", "units": [{"champion": "DA_Neeko19", "star": 1, "row": 4, "col": 7}]}
    cases = {
        "below: Karthus": [("DA_Karthus19", 2, 4, 3, "k1")],
        "below: Karthus + duplicate Karthus": [("DA_Karthus19", 2, 4, 3, "k1"), ("DA_Karthus19", 1, 4, 4, "k2")],
        "at: Karthus + Annie": [("DA_Karthus19", 2, 4, 3, "k1"), ("DA_Annie19", 2, 1, 4, "annie")],
        "at: Karthus + duplicate Karthus + Annie": [("DA_Karthus19", 2, 4, 3, "k1"), ("DA_Karthus19", 1, 4, 4, "k2"),
                                                    ("DA_Annie19", 2, 1, 4, "annie")],
    }
    out = []
    for label, us in cases.items():
        doc = {"name": label, "units": [{"champion": c, "star": st, "row": r, "col": col, "slot": sl}
                                        for c, st, r, col, sl in us]}
        f = FlexFight(board(doc, profile_name), board(dummy, profile_name), units, rules, flex=flex, seed=0)
        act = [t for t in f.trait_log if t["team"] == "blue" and t["trait"] == "Arcanist"]
        out.append({"case": label, "active": bool(act), "count": act[0]["count"] if act else
                    len({c for c, *_ in us if "Arcanist" in units[c].traits}),
                    "ap": {x.uid: x.ap for x in f.fighters if x.team == "blue"}})
    return out


def trait_replay(seed: int = TRAIT_SEED) -> dict[str, Any]:
    """annie_front (blue) vs taric_front (red), identical except the Arcanist effect is applied or not."""
    A, B = load_board("taric_front"), load_board("annie_front")
    on = comp_fight(B, A, seed=seed, profile_name=EXP, trace=True)
    off = comp_fight(B, A, seed=seed, profile_name=EXP_OFF, trace=True)
    ta = [e for e in on["trace"] if e["kind"] != "trait"]
    tb = [e for e in off["trace"] if e["kind"] != "trait"]
    k = next((i for i, (x, y) in enumerate(zip(ta, tb)) if x != y), None)
    stat = next(e for e in on["trace"] if e["kind"] == "trait")
    stat_off = next(e for e in off["trace"] if e["kind"] == "trait")
    return {"schema": "tft-four-unit-trait-replay/v1", "seed": seed, "blue": B["name"], "red": A["name"],
            "profiles": {"on": EXP, "off": EXP_OFF},
            "trait": {"name": "Arcanist", "breakpoint": 2, "counts": "units (a duplicate champion counts once)",
                      "recipients": "every fielded Arcanist on the side", "magnitude": "+20 Ability Power (experimental)",
                      "timing": "combat start", "stacking": "once per unit"},
            "first_changed_stat": {"on": stat, "off": stat_off},
            "first_changed_event": None if k is None else {"index": k, "on": ta[k], "off": tb[k]},
            "events_identical_before_it": k is not None and ta[:k] == tb[:k],
            "first_changed_damage": next(({"on": x, "off": y} for x, y in zip(ta, tb)
                                          if x["kind"] == "damage" and x != y), None),
            "result": {"on": {x: on[x] for x in ("outcome", "end_reason", "duration")},
                       "off": {x: off[x] for x in ("outcome", "end_reason", "duration")}},
            "breakpoint_cases": breakpoint_cases()}


def _relabel(doc: dict[str, Any], name: str, **changes: Any) -> dict[str, Any]:
    out = copy.deepcopy(doc)
    out["name"] = name
    out.pop("description", None)
    for k, v in changes.items():
        out[k] = v
    return out


def _in_formation(units_from: dict[str, Any], formation_of: dict[str, Any], name: str) -> dict[str, Any]:
    """``units_from``'s champions, stars and Belt on ``formation_of``'s hexes (frontline to frontline, the
    same carry to the same carry)."""
    hexes = {("front" if u.get("item") else u["champion"]): (u["row"], u["col"]) for u in formation_of["units"]}
    units = []
    for u in units_from["units"]:
        r, c = hexes["front" if u.get("item") else u["champion"]]
        units.append({**u, "row": r, "col": c})
    return {"name": name, "units": units}


def _series(X: dict[str, Any], Y: dict[str, Any], prof: str, seeds, teams_x=None) -> dict[str, Any]:
    """X against Y from both sides on every seed; counts are X's. ``teams_x``: trait effects only on X."""
    by_side = {}
    for side in ("blue", "red"):
        rows = []
        for sd in seeds:
            teams = None if teams_x is None else ((side,) if teams_x else ())
            o = comp_fight(X, Y, seed=sd, profile_name=prof, trait_teams=teams) if side == "blue" else \
                comp_fight(Y, X, seed=sd, profile_name=prof, trait_teams=teams)
            rows.append({"draw": "draw", "unresolved": "unresolved"}.get(
                o["outcome"], "win" if o["outcome"] == side else "loss"))
        by_side[side] = _tally(rows)
    tot = {k: by_side["blue"][k] + by_side["red"][k] for k in by_side["blue"]}
    return {"challenger": X["name"], "opponent": Y["name"], "profile": prof,
            "trait_effects": "both sides" if teams_x is None else ("challenger only" if teams_x else "neither"),
            "challenger_on": by_side, "total": tot, "win_rate": round(tot["win"] / (2 * len(seeds)), 4)}


def _tally(rows: list[str]) -> dict[str, int]:
    return {k: rows.count(k) for k in ("win", "loss", "draw", "unresolved")}


def smoke(seeds: tuple[int, ...] = SMOKE_SEEDS) -> dict[str, Any]:
    A, B = load_board("taric_front"), load_board("annie_front")
    B_in_A = _in_formation(B, A, "annie_units_in_taric_formation")
    A_in_B = _in_formation(A, B, "taric_units_in_annie_formation")
    res: dict[str, Any] = {"schema": "tft-four-unit-smoke/v1", "seeds": [seeds[0], seeds[-1]], "n_seeds": len(seeds),
                           "comps": {n: comp(load_board(n), EXP) for n in ("taric_front", "annie_front")}}
    res["pair"] = _series(B, A, EXP, seeds)
    res["mirrors"] = {}
    for X, prof in ((A, "flex-v1"), (B, EXP)):
        out = [comp_fight(X, X, seed=sd, profile_name=prof)["outcome"] for sd in seeds]
        res["mirrors"][X["name"]] = {k: out.count(k) for k in ("blue", "red", "draw", "unresolved")}
    res["isolated"] = {
        "units: Annie side vs Taric side in the same (taric) formation, Arcanist off":
            _series(B_in_A, A, EXP_OFF, seeds),
        "trait: annie_front with Arcanist vs annie_front without (mirror, effect on one side)":
            _series(B, _relabel(B, "annie_front (Arcanist off)"), EXP, seeds, teams_x=True),
        "formation: annie units, annie formation vs taric formation (Arcanist on both)":
            _series(B, B_in_A, EXP, seeds),
        "formation: taric units, taric formation vs annie formation":
            _series(A, A_in_B, "flex-v1", seeds),
    }
    res["variant_boards"] = {b["name"]: b for b in (B_in_A, A_in_B)}
    return res


def annotated(seed: int = TRAIT_SEED) -> dict[str, Any]:
    A, B = load_board("taric_front"), load_board("annie_front")
    o = comp_fight(A, B, seed=seed, profile_name=EXP, trace=True)
    t = o["trace"]
    pick = lambda pred: next((e for e in t if pred(e)), None)  # noqa: E731
    marks = {
        "trait": pick(lambda e: e["kind"] == "trait"),
        "first_target_tie": pick(lambda e: e["kind"] == "target" and e.get("tied")),
        "first_step": pick(lambda e: e["kind"] == "move_start"),
        "first_arrival": pick(lambda e: e["kind"] == "move"),
        "first_attack": pick(lambda e: e["kind"] == "attack"),
        "first_spell": pick(lambda e: e["kind"] in ("cast_start",)),
        "first_annie_cone": pick(lambda e: e["kind"] == "ability" and "cone" in str(e.get("detail"))),
        "first_death": pick(lambda e: e["kind"] == "death"),
        "first_retarget": pick(lambda e: e["kind"] == "target" and e.get("reason") == "previous target dead"),
        "end": pick(lambda e: e["kind"] == "combat_end"),
    }
    return {"blue": A["name"], "red": B["name"], "seed": seed, "profile": EXP, "outcome": o["outcome"],
            "end_reason": o["end_reason"], "duration": o["duration"], "marks": marks, "units": o["units"],
            "command": f"python -m tft_set19.four_unit fight examples/four_unit/boards/taric_front.json "
                       f"examples/four_unit/boards/annie_front.json --seed {seed} --profile {EXP} --comp --trace",
            "trace": t}


def render_ck2(tr: dict[str, Any], sm: dict[str, Any], an: dict[str, Any]) -> str:
    L = ["# Four-unit comps, trait effect and side-swapped smoke run", "",
         "Generated by `python -m tft_set19.four_unit comps`. Profile `flex-v1-experimental`: Annie's cone damage "
         "(disputed) and shape (missing) and the Arcanist magnitude are experimental choices; see "
         "`combatdata/set19_units_experimental.json` and `combatdata/set19_flex.json`.", "", "## Boards", "",
         "| Board | Units (row, col) | Unit gold | Belt | Active traits | SHA-256 |", "|---|---|---:|---|---|---|"]
    for name, c in sm["comps"].items():
        us = ", ".join(f"{k} ({v['row']},{v['col']})" for k, v in c["coordinates"].items())
        tr_ = ", ".join(f"{t['trait']} {t['count']}" for t in c["active_traits"]) or "none"
        L.append(f"| {name} | {us} | {c['unit_gold']} / {c['unit_gold_ceiling']} | {', '.join(c['belt_holders'])} | "
                 f"{tr_} | `{c['sha256'][:16]}…` |")
    L += ["", "Both: level 4, four units, at most two 2★ units, one pilot Belt (+150 HP at combat start).", "",
          f"## Arcanist on vs off (annie_front blue vs taric_front red, seed {tr['seed']})", ""]
    on, off = tr["first_changed_stat"]["on"], tr["first_changed_stat"]["off"]
    L += [f"- First changed stat (t=0): Ability Power {json.dumps(on['values'])} with the effect, "
          f"{json.dumps(off['values'])} without.",
          f"- First changed combat event (#{tr['first_changed_event']['index']}; all earlier events identical: "
          f"{tr['events_identical_before_it']}):",
          f"  - on: `{json.dumps(tr['first_changed_event']['on'])}`",
          f"  - off: `{json.dumps(tr['first_changed_event']['off'])}`",
          f"- The first change is the mana red Taric gains from the first Arcanist spell hit (the engine logs damage-taken "
          f"mana just before the damage event); the damage itself follows: `{json.dumps(tr['first_changed_damage'])}`.",
          f"- Result: on {tr['result']['on']}, off {tr['result']['off']}.", "", "Breakpoint cases:", ""]
    for c in tr["breakpoint_cases"]:
        L.append(f"- {c['case']}: {'active' if c['active'] else 'inactive'} (count {c['count']}); AP {c['ap']}")
    f = lambda d: f"{d['win']}/{d['loss']}/{d['draw']}/{d['unresolved']}"  # noqa: E731
    L += ["", f"## Smoke run: {sm['n_seeds']} seeds ({sm['seeds'][0]}-{sm['seeds'][1]}), both orientations", "",
          "Every row plays each seed twice, once with the challenger on blue and once on red. Counts are the "
          "challenger's wins/losses/draws/unresolved.", "",
          "| Comparison | Challenger | Opponent | Profile | Trait effects | On blue | On red | Win rate |",
          "|---|---|---|---|---|---|---|---:|"]
    rows = [("the pair", sm["pair"])] + list(sm["isolated"].items())
    for label, c in rows:
        L.append(f"| {label} | {c['challenger']} | {c['opponent']} | `{c['profile']}` | {c['trait_effects']} | "
                 f"{f(c['challenger_on']['blue'])} | {f(c['challenger_on']['red'])} | {c['win_rate']:.1%} |")
    L += ["", "Mirrored self-matches (same board on both sides; blue/red/draw/unresolved):", ""]
    for name, m in sm["mirrors"].items():
        L.append(f"- {name}: {m['blue']}/{m['red']}/{m['draw']}/{m['unresolved']}")
    L += ["", f"## Annotated fight: taric_front (blue) vs annie_front (red), seed {an['seed']}", "",
          f"Outcome **{an['outcome']}** by {an['end_reason']} after {an['duration']} s.", ""]
    for k, e in an["marks"].items():
        L.append(f"- {k.replace('_', ' ')}: `{json.dumps(e)}`")
    L += ["", "```sh", an["command"], "python -m tft_set19.four_unit comps", "```", ""]
    return "\n".join(L)


def write_comps(out: Path = EXAMPLES) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    tr, sm, an = trait_replay(), smoke(), annotated()
    paths = []
    for name, doc in (("trait_arcanist_replay", tr), ("smoke", sm), ("annotated_fight", an)):
        p = out / f"{name}.json"
        p.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        paths.append(p)
    md = out / "comps_report.md"
    md.write_text(render_ck2(tr, sm, an), encoding="utf-8")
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
    f.add_argument("--comp", action="store_true", help="validate both boards as four-unit comps first")
    c = sub.add_parser("comps", help="write the trait replay, the smoke run and the annotated fight")
    c.add_argument("--out", type=Path, default=EXAMPLES)
    args = ap.parse_args(argv)
    if args.cmd == "mechanics":
        for p in write_mechanics(args.out):
            print(p)
    elif args.cmd == "comps":
        for p in write_comps(args.out):
            print(p)
    elif args.cmd == "fight":
        load = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
        run = comp_fight if args.comp else fight
        print(json.dumps(run(load(args.blue), load(args.red), seed=args.seed, profile_name=args.profile,
                             trace=args.trace), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
