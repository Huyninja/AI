"""Direct fights under the flex-v2 profiles (``combatdata/set19_flex_v2.json``): the 2026-12-03 evidence corrections.

Boards use the v1 JSON format (``four_unit``). The API for other callers:

* ``fight(blue, red, seed=..., profile_name=...)`` plays one orientation and always returns one record with the
  same keys (``RECORD_KEYS``). ``outcome`` is ``blue``, ``red``, ``draw`` (mutual elimination), ``unresolved``
  (timeout or stalemate), ``unsupported`` (a legal board reached an effect the profile cannot resolve, at
  construction or in combat; ``unsupported`` names the entity, field and stage) or ``assumption_dependent`` (a
  profile with an ``assumption_check`` found that a declared alternative movement speed or event order changes
  the result; ``profile_outcome`` and ``assumption_check`` give both sides). ``guarantee`` says which kind of label
  it is: ``frozen_assumptions`` (development replays) or ``assumption_checked``. Malformed boards, boards over a
  comparison budget (``validate=True``) and unknown profiles raise ``BoardError`` before anything runs.
  ``OUTCOMES`` lists all six outcome classes.
* ``comp(doc, profile_name)`` validates a board against the profile's comparison fixture, when it has one, and
  returns its spend, Belt holders, coordinates and active traits.
* ``paired(a, b, seeds=..., profile_name=...)`` plays every seed in both orientations and returns summary rows;
  ``records=[]`` also collects each fight's full record. ``corrections_v2.records(profile)`` returns full records
  for the whole smoke set; ``corrections_v2.runs(profile)`` returns outcome summaries only.

Every public record is detached JSON-native data: ``json.loads(json.dumps(r)) == r``, and editing it never reaches
a later fight. Fights use one input snapshot pinned per process (``profile()`` reports its hash, ``stale_inputs()``
lists files edited on disk since, ``reload()`` pins a new snapshot with a new hash), and every fight gets private
copies of the mutable rules and unit templates (``fight_inputs``).

``python -m tft_set19.four_unit_v2 corrections`` writes the paired correction replays to ``examples/four_unit_v2/``.
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import hashlib
import itertools
import json
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .combat import abilities_v2, experimental  # noqa: F401  (register abilities)
from .combat.board import COLS, ROWS_PER_SIDE, Board, Placement, to_global
from .combat.data import MissingData, load_rules, load_trait_breakpoints, load_units
from .combat.flex import TraitEffect
from .combat.flex2 import FlexFight2, TraitImpl, Unsupported, V2Rules
from .combat.sim import NotModeled, UnresolvedRule
from .four_unit import BELT, BoardError, board_sha256, load_board
from .lobby import ROOT, item_profile

PROFILES_PATH = ROOT / "combatdata" / "set19_flex_v2.json"
EXAMPLES = ROOT / "examples" / "four_unit_v2"
DEFAULT_PROFILE = "flex-v2-experimental"
# Every tft_set19 module a v2 fight loads (the Belt loader lives in lobby.py); tests check this list against a fresh
# interpreter, so editing any gameplay dependency changes every v2 profile hash.
SOURCES = ("tft_set19/__init__.py", "tft_set19/combat/__init__.py", "tft_set19/combat/abilities_v2.py",
           "tft_set19/combat/board.py", "tft_set19/combat/data.py", "tft_set19/combat/experimental.py",
           "tft_set19/combat/flex.py", "tft_set19/combat/flex2.py", "tft_set19/combat/sim.py", "tft_set19/engine.py",
           "tft_set19/episode.py", "tft_set19/four_unit.py", "tft_set19/four_unit_v2.py", "tft_set19/holdings.py",
           "tft_set19/lobby.py", "tft_set19/opponent_policies.py", "tft_set19/quests.py", "tft_set19/ruleset.py",
           "tft_set19/scenario.py")
INPUTS = ("combatdata/set19_rules.json", "rulesets/item_profiles_v3.json", "combatdata/set19_traits_v2.json",
          "research/evidence/set19_evidence_2026-12-03.json")
OUTCOMES = ("blue", "red", "draw", "unresolved", "unsupported", "assumption_dependent")
RECORD_KEYS = ("profile", "profile_sha256", "guarantee", "seed", "trial", "blue", "red", "trait_teams",
               "prismatic_quests", "winner", "outcome", "end_reason", "duration", "unsupported", "profile_outcome",
               "assumption_check", "survivors", "initiative_draws", "traits", "cone_audit", "units")


class ProfileError(BoardError):
    """A profile sets a value the engine cannot honour."""


# Profile path -> (V2Rules field, allowed values or a type). Every value reaches the engine through this table.
ENGINE_FIELDS: dict[str, tuple[str, Any]] = {
    "rules.step_seconds.value": ("step_seconds", float),
    "rules.first_move_delay.value": ("first_move_delay", float),
    "rules.order_mode.value": ("order_mode", ("sequential", "simultaneous_damage")),
    "rules.burn.value": ("burn_ticks", ("four_complete_ticks",)),
    "rules.durability.value.curve": ("durability_curve", ("linear_missing_hp",)),
    "rules.durability.value.sampling": ("durability_sampling", ("before_hit", "after_hit")),
    "rules.durability.value.true_damage": ("durability_true_damage", ("exempt", "reduced")),
    "annie.debuffs": ("annie_debuffs", bool),
    "annie.cone_geometry": ("cone_geometry", "cone_geometries"),
    "annie.cone_sample": ("cone_sample", ("resolve", "cast_start")),
    "traits.mode": ("trait_mode", ("legacy", "catalog")),
    "traits.unknown_breakpoint_max_units": ("unknown_breakpoint_max_units", int),
    "strict": ("strict", bool),
}
# Values the engine implements in code and cannot vary: a profile may only restate them.
FIXED_FIELDS: dict[str, Any] = {
    "rules.dash.value": None,
    "rules.speed_buffs.value": None,
    "rules.durability.value.order": "after armor/MR, before shields",
    "traits.catalog": "combatdata/set19_traits_v2.json",
}
# Rule entries that document behaviour implemented in flex.py / flex2.py (prose, not switches).
DOCUMENTED_RULES = ("occupancy", "targeting", "target_tie", "unreachable_target", "movement",
                    "attack_timer_while_moving", "spell_range", "waiting", "simultaneous_events", "initiative_stream",
                    "time_limit")


def _lf(path: Path) -> bytes:
    return path.read_bytes().replace(b"\r\n", b"\n")


def _canon(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _freeze(x: Any) -> Any:
    """A read-only copy: dicts become mapping proxies and lists tuples, so engine state cannot be edited in place."""
    if isinstance(x, dict):
        return MappingProxyType({k: _freeze(v) for k, v in x.items()})
    if isinstance(x, (list, tuple)):
        return tuple(_freeze(v) for v in x)
    return x


class InputsChanged(RuntimeError):
    """An input file changed while the snapshot was being loaded, three times in a row."""


def _sha(path: Path) -> str:
    return hashlib.sha256(_lf(path)).hexdigest()


def _profile_from(doc: dict[str, Any], name: str) -> dict[str, Any]:
    if name not in doc["profiles"]:
        raise ProfileError(f"unknown profile {name!r}; known: {', '.join(doc['profiles'])}")
    rec = copy.deepcopy(doc["defaults"])
    for path, value in doc["profiles"][name]["set"].items():
        _set_path(rec, path, value)
    rec["purpose"] = doc["profiles"][name]["purpose"]
    return rec


@cache
def _snapshot() -> dict[str, Any]:
    """Every input a v2 fight reads, loaded once per process and pinned: the profile document, unit files, rules,
    the Belt item profile, the trait catalog and the bundled breakpoints. Each file is hashed before and after
    loading; a file that changes during the load is retried, so the data and the fingerprint always describe the
    same bytes. Later edits on disk do not reach this process's fights (``stale_inputs()`` lists them);
    ``reload()`` pins a new snapshot with a new fingerprint."""
    for _ in range(3):
        doc_bytes = _lf(PROFILES_PATH)
        doc = json.loads(doc_bytes)
        resolved = {n: _profile_from(doc, n) for n in doc["profiles"]}
        unit_files = sorted({f for r in resolved.values() for f in r["unit_files"]})
        files = sorted(set(unit_files) | set(INPUTS) | set(SOURCES))
        before = {f: _sha(ROOT / f) for f in files}
        units = {f: load_units(ROOT / f) for f in unit_files}
        rules = {tp: load_rules().with_timing_profile(tp) for tp in sorted({r["timing_profile"] for r in resolved.values()})}
        belt = _freeze(item_profile("belt-v3"))
        cat = _freeze(json.loads((ROOT / "combatdata" / "set19_traits_v2.json").read_text(encoding="utf-8")))
        bps = _freeze(load_trait_breakpoints())
        if {f: _sha(ROOT / f) for f in files} == before and _lf(PROFILES_PATH) == doc_bytes:
            return {"doc": doc, "doc_sha256": hashlib.sha256(doc_bytes).hexdigest(), "resolved": resolved,
                    "files": before, "units": units, "rules": rules, "belt": belt, "catalog": cat, "breakpoints": bps}
    raise InputsChanged("input files kept changing while the v2 snapshot was loading")


def stale_inputs() -> list[str]:
    """Input files whose bytes on disk differ from the snapshot this process's fights use."""
    snap = _snapshot()
    out = [f for f, h in snap["files"].items() if _sha(ROOT / f) != h]
    if hashlib.sha256(_lf(PROFILES_PATH)).hexdigest() != snap["doc_sha256"]:
        out.append(str(PROFILES_PATH.relative_to(ROOT)))
    return out


def reload() -> None:
    """Drop the pinned snapshot; the next call loads the files on disk with a new fingerprint."""
    for f in (_snapshot, _engine):
        f.cache_clear()


def _doc() -> dict[str, Any]:
    return _snapshot()["doc"]


def profile_names() -> list[str]:
    return list(_doc()["profiles"])


def _get_path(d: dict[str, Any], path: str) -> Any:
    for k in path.split("."):
        d = d[k]
    return d


def _set_path(d: dict[str, Any], path: str, value: Any) -> None:
    keys = path.split(".")
    for k in keys[:-1]:
        if k not in d or not isinstance(d[k], dict):
            raise ProfileError(f"profile path {path!r}: no key {k!r}")
        d = d[k]
    if keys[-1] not in d:
        raise ProfileError(f"profile path {path!r}: no key {keys[-1]!r}")
    d[keys[-1]] = value


def _resolved(name: str) -> dict[str, Any]:
    snap = _snapshot()
    if name not in snap["resolved"]:
        raise ProfileError(f"unknown profile {name!r}; known: {', '.join(snap['resolved'])}")
    return copy.deepcopy(snap["resolved"][name])


def guarantee(rec: dict[str, Any]) -> str:
    return "assumption_checked" if rec.get("assumption_check") else "frozen_assumptions"


def profile(name: str = DEFAULT_PROFILE) -> dict[str, Any]:
    """The resolved profile with its hash over the resolved entry, its data files and the engine sources, as pinned
    in this process's snapshot (the hash every fight record carries)."""
    rec = _resolved(name)
    files = list(rec["unit_files"]) + list(INPUTS) + list(SOURCES)
    rec["id"] = name
    rec["guarantee"] = guarantee(rec)
    rec["input_sha256"] = {f: _snapshot()["files"][f] for f in files}
    rec["sha256"] = hashlib.sha256(_canon({"profile": _resolved(name), "inputs": rec["input_sha256"]})).hexdigest()
    return rec


def _thaw(x: Any) -> Any:
    if isinstance(x, (MappingProxyType, dict)):
        return {k: _thaw(v) for k, v in x.items()}
    if isinstance(x, (tuple, list)):
        return [_thaw(v) for v in x]
    return x


def _plain(x: Any) -> Any:
    """A detached, JSON-native copy (dict, list, str, int, float, bool, None) of public output."""
    if isinstance(x, (MappingProxyType, dict)):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, (tuple, list)):
        return [_plain(v) for v in x]
    if x is None or isinstance(x, (str, bool, int, float)):
        return x
    raise TypeError(f"public output holds a {type(x).__name__}")


def catalog() -> dict[str, Any]:
    """A fresh, editable copy of the pinned trait catalog. Editing it never reaches a fight: the engine holds its
    own read-only copy, fingerprinted by the profile hash."""
    return _thaw(_snapshot()["catalog"])


def trait_impls(rec: dict[str, Any]) -> tuple[TraitImpl, ...]:
    out = []
    for tid, e in rec["traits"]["implementations"].items():
        out.append(TraitImpl(trait_id=tid, kind=e["kind"], tiers=_freeze(list(e.get("tiers", ()))),
                             enabled=e.get("enabled", True), formula=e.get("formula", "additive"),
                             missing=tuple((int(k), v) for k, v in e.get("missing", {}).items())))
    return tuple(out)


def _check_value(name: str, rec: dict[str, Any], path: str, value: Any) -> Any:
    field, allowed = ENGINE_FIELDS[path]
    if allowed == "cone_geometries":
        allowed = tuple(rec["cone_geometries"])
    if isinstance(allowed, tuple):
        if value not in allowed:
            raise ProfileError(f"profile {name}: {path} = {value!r}; the engine implements {', '.join(map(str, allowed))}")
        return value
    if allowed is bool:
        if not isinstance(value, bool):
            raise ProfileError(f"profile {name}: {path} must be true or false")
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProfileError(f"profile {name}: {path} must be a number")
    return allowed(value)


def engine_settings(name: str, rec: dict[str, Any] | None = None) -> dict[str, Any]:
    """The V2Rules field values a profile selects, each checked against what the engine implements."""
    rec = _resolved(name) if rec is None else rec
    for path, want in FIXED_FIELDS.items():
        if _get_path(rec, path) != want:
            raise ProfileError(f"profile {name}: {path} = {_get_path(rec, path)!r}; the engine implements only {want!r}")
    out = {ENGINE_FIELDS[p][0]: _check_value(name, rec, p, _get_path(rec, p)) for p in ENGINE_FIELDS}
    for path, values in (rec.get("assumption_check") or {}).items():
        if path not in ENGINE_FIELDS:
            raise ProfileError(f"profile {name}: assumption_check path {path!r} is not an engine setting")
        for v in values:
            _check_value(name, rec, path, v)
    return out


@cache
def _engine(name: str):
    """The pinned, shared engine inputs for a profile. Callers that run a fight use ``fight_inputs``."""
    snap = _snapshot()
    rec = profile(name)
    units: dict = {}
    for f in rec["unit_files"]:
        units.update(snap["units"][f])
    rules = snap["rules"][rec["timing_profile"]]
    tr = rec["traits"]
    legacy = tuple(TraitEffect(trait=t, **{k: v for k, v in e.items() if k in (
        "breakpoint", "counts", "recipients", "stat", "amount", "enabled")}) for t, e in tr["legacy_effects"].items())
    flex = V2Rules(trait_effects=legacy, breakpoints=snap["breakpoints"], catalog=snap["catalog"]["traits"],
                   trait_impls=trait_impls(rec), cone_geometries=_freeze(rec["cone_geometries"]),
                   **engine_settings(name, rec))
    return rec, units, rules, flex


def fight_inputs(name: str):
    """``(profile record, units, rules, flex)`` for one fight: private copies of the mutable rules and unit
    templates, so a caller or fixture that edits them cannot change any other fight under the same hash."""
    rec, units, rules, flex = _engine(name)
    return copy.deepcopy(rec), copy.deepcopy(units), copy.deepcopy(rules), flex


def board(doc: dict[str, Any], profile_name: str = DEFAULT_PROFILE) -> Board:
    """A Board from a JSON board, checked against the profile's roster, the hex grid and item names."""
    rec, units, _, _ = _engine(profile_name)
    belt = _snapshot()["belt"]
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


def comp(doc: dict[str, Any], profile_name: str = DEFAULT_PROFILE) -> dict[str, Any]:
    """Validate a board against the profile's comparison fixture (if any); return its accounting. Each violated
    limit is named in a ``BoardError``. A legal board whose traits need an effect the profile cannot resolve is not
    an error: ``unsupported`` names it (``None`` when every active trait is supported). A profile without a fixture
    accepts any legal formation."""
    rec, units, rules, flex = fight_inputs(profile_name)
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
    legal = rec.get("board_legality")
    level = doc.get("level")
    if legal is not None:
        lo, hi = legal["levels"]
        if not isinstance(level, int) or isinstance(level, bool) or not lo <= level <= hi:
            problems.append(f"level must be declared as an integer {lo}-{hi} (got {level!r})")
        elif len(b.units) > level:
            problems.append(f"{len(b.units)} units fielded at level {level}; at most {level}")
    probe, unsupported = _construct(b, b, units, rules, flex, seed=0, trial=0, trace=False, quests=None)
    if problems:
        raise BoardError(f"{doc.get('name', 'board')} is not a legal {profile_name} comp:\n  - " + "\n  - ".join(problems))
    return _plain({"name": b.name, "profile": profile_name, "profile_sha256": rec["sha256"], "sha256": board_sha256(doc),
            "unit_gold": spend, "level": level, "comparison_fixture": None if fx is None else {
                k: fx[k] for k in ("units", "level", "unit_gold_ceiling")},
            "belt_holders": holders,
            "frontline": [u.slot for u in b.units if units[u.champion].role_category == "Tank"],
            "coordinates": {u.slot: {"row": u.row, "col": u.col, "global": list(to_global("blue", u.row, u.col))}
                            for u in b.units},
            "active_traits": [{k: t.get(k) for k in ("trait", "trait_id", "count", "breakpoint", "enabled")}
                              for t in getattr(probe, "trait_log", []) if t["team"] == "blue"],
            "trait_counts": (getattr(probe, "trait_state", {}).get("blue") or {}).get("counts"),
            "unsupported": None if unsupported is None else {
                **unsupported, "errors": [e for e in unsupported["errors"] if e.get("team") in (None, "blue")]}})


def _unsupported(exc: Exception, stage: str) -> dict[str, Any]:
    if isinstance(exc, Unsupported):
        d = exc.to_dict()
    else:  # an engine refusal without a structured field (e.g. an ability kind that is not implemented)
        d = {"entity": "engine", "field": type(exc).__name__, "errors": [
            {"entity": "engine", "field": type(exc).__name__, "reason": str(exc)}]}
    return {**d, "stage": stage}


def _construct(bb: Board, rb: Board, units, rules, flex, *, seed: int, trial: int, trace: bool, quests):
    """Build a fight; a legal board that needs an unresolvable effect returns ``(partial fight, unsupported)``."""
    fx = object.__new__(FlexFight2)
    try:
        FlexFight2.__init__(fx, bb, rb, units, rules, flex=flex, seed=seed, trial=trial, trace=trace,
                            prismatic_quests=quests)
    except (NotModeled, UnresolvedRule, MissingData) as exc:
        return fx, _unsupported(exc, "construction")
    return fx, None


def _play(bb: Board, rb: Board, units, rules, flex, *, seed: int, trial: int, trace: bool, quests) -> dict[str, Any]:
    fx, unsupported = _construct(bb, rb, units, rules, flex, seed=seed, trial=trial, trace=trace, quests=quests)
    res = None
    if unsupported is None:
        try:
            res = fx.run()
        except (NotModeled, UnresolvedRule, MissingData) as exc:
            unsupported = _unsupported(exc, "combat")
    if unsupported is not None:
        out = {"winner": None, "outcome": "unsupported", "end_reason": "unsupported",
               "duration": round(getattr(fx, "t", 0.0), 4), "unsupported": unsupported, "survivors": None,
               "initiative_draws": getattr(fx, "initiative_draws", None), "traits": getattr(fx, "trait_log", None),
               "cone_audit": getattr(fx, "cone_audit", None), "units": None}
        if trace:
            out["trace"] = list(getattr(fx, "trace", None) or [])
            if unsupported["stage"] == "construction":
                out["trace"].append({"t": 0.0, "kind": "unsupported", "stage": "construction",
                                     "errors": unsupported["errors"]})
        return out
    outcome = (res.winner if res.winner in ("blue", "red") else
               "draw" if res.end_reason == "mutual_elimination" else "unresolved")
    out = {"winner": res.winner, "outcome": outcome, "end_reason": res.end_reason, "duration": res.duration,
           "unsupported": None, "survivors": res.survivors, "initiative_draws": res.deciding[0]["initiative_draws"],
           "traits": res.deciding[0]["traits"], "cone_audit": res.deciding[0]["cone_audit"], "units": res.units}
    if trace:
        out["trace"] = res.trace
    return out


def fight(blue: dict[str, Any], red: dict[str, Any], *, seed: int, profile_name: str = DEFAULT_PROFILE,
          trial: int = 0, trace: bool = False, trait_teams: tuple[str, ...] | None = None,
          validate: bool = False, prismatic_quests: dict[str, Any] | None = None) -> dict[str, Any]:
    """One orientation; always one record with ``RECORD_KEYS`` (plus ``trace`` when requested).

    ``validate=True`` first checks both boards against the comparison fixture (a ``BoardError`` names each
    violated limit). ``prismatic_quests``: ``{"blue": [trait ids], "red": [...]}`` whose Prismatic Quest is
    complete. Under a profile with an ``assumption_check`` the fight is replayed under every combination of the
    listed alternative values; any different result makes the outcome ``assumption_dependent``."""
    rec, units, rules, flex = fight_inputs(profile_name)
    if validate:
        comp(blue, profile_name)
        comp(red, profile_name)
    if trait_teams is not None:
        flex = dataclasses.replace(flex, trait_teams=tuple(trait_teams))
    bb, rb = board(blue, profile_name), board(red, profile_name)
    quests = {k: sorted(v) for k, v in (prismatic_quests or {}).items() if v}
    out: dict[str, Any] = {
        "profile": profile_name, "profile_sha256": rec["sha256"], "guarantee": rec["guarantee"], "seed": seed,
        "trial": trial, "blue": {"name": blue.get("name"), "sha256": board_sha256(blue)},
        "red": {"name": red.get("name"), "sha256": board_sha256(red)}, "trait_teams": list(flex.trait_teams),
        "prismatic_quests": quests or None, "profile_outcome": None, "assumption_check": None}
    kw = dict(seed=seed, trial=trial, quests=quests)
    out.update(_play(bb, rb, units, rules, flex, trace=trace, **kw))
    check = rec.get("assumption_check")
    if check and out["outcome"] != "unsupported":
        paths = list(check)
        current = {p: getattr(flex, ENGINE_FIELDS[p][0]) for p in paths}
        variants = []
        for combo in itertools.product(*(check[p] for p in paths)):
            changed = {p: v for p, v in zip(paths, combo) if v != current[p]}
            if not changed:
                continue
            alt = dataclasses.replace(flex, **{ENGINE_FIELDS[p][0]: v for p, v in changed.items()})
            r = _play(bb, rb, units, rules, alt, trace=False, **kw)
            variants.append({"changed": changed, "outcome": r["outcome"], "end_reason": r["end_reason"],
                             "duration": r["duration"],
                             "unsupported": None if r["unsupported"] is None else
                             {k: r["unsupported"][k] for k in ("entity", "field", "stage")}})
        differ = [v for v in variants if v["outcome"] != out["outcome"]]
        single = sorted({p for v in differ if len(v["changed"]) == 1 for p in v["changed"]})
        deciding = single or sorted({p for v in differ for p in v["changed"]})
        sensitivity = (None if not differ else "joint_only" if not single else
                       f"{single[0]}_only" if len(single) == 1 else "each_alone")
        out["assumption_check"] = {"paths": paths, "profile_values": current, "variants": variants,
                                   "deciding_assumptions": deciding, "sensitivity": sensitivity}
        if differ:
            out["profile_outcome"] = out["outcome"]
            out["winner"] = None
            out["outcome"] = "assumption_dependent"
    ordered = {k: out[k] for k in RECORD_KEYS}
    if trace:
        ordered["trace"] = out["trace"]
    return _plain(ordered)


def safe_fight(blue: dict[str, Any], red: dict[str, Any], **kw: Any) -> dict[str, Any]:
    """Kept for callers of the first version: identical to ``fight``, which now returns every unsupported case."""
    return fight(blue, red, **kw)


def paired(a: dict[str, Any], b: dict[str, Any], *, seeds, profile_name: str, trait_teams_a: bool | None = None,
           records: list | None = None) -> list[dict]:
    """Every seed in both orientations. Returns **summary rows**: ``a_result`` is a's result (win, loss, draw,
    unresolved, unsupported, assumption_dependent) with the seed, trial, side, end reason, duration, profile and
    board hashes, the unsupported reason and the deciding assumptions. Pass a list as ``records`` to also collect the
    **full** ``fight`` record of every fight (``RECORD_KEYS`` plus ``a_side``). ``trait_teams_a``: True applies
    implemented trait effects to ``a`` only (matched one-sided comparison)."""
    rows = []
    for sd in seeds:
        for a_side in ("blue", "red"):
            teams = None if trait_teams_a is None else ((a_side,) if trait_teams_a else ())
            o = fight(a, b, seed=sd, profile_name=profile_name, trait_teams=teams) if a_side == "blue" else \
                fight(b, a, seed=sd, profile_name=profile_name, trait_teams=teams)
            if records is not None:
                records.append({"a_side": a_side, **o})
            res = {"blue": "win" if a_side == "blue" else "loss", "red": "win" if a_side == "red" else "loss"}.get(
                o["outcome"], o["outcome"])
            rows.append({"seed": sd, "trial": o["trial"], "a_side": a_side, "a_result": res, "outcome": o["outcome"],
                         "end_reason": o["end_reason"], "duration": o["duration"],
                         "profile_sha256": o["profile_sha256"], "blue_sha256": o["blue"]["sha256"],
                         "red_sha256": o["red"]["sha256"], "unsupported": o["unsupported"],
                         "profile_outcome": o["profile_outcome"],
                         "deciding_assumptions": (o["assumption_check"] or {}).get("deciding_assumptions")})
    return rows


def tally(rows: list[dict]) -> dict[str, dict[str, int]]:
    keys = ("win", "loss", "draw", "unresolved", "unsupported", "assumption_dependent")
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
    f.add_argument("--profile", default=DEFAULT_PROFILE)
    f.add_argument("--trace", action="store_true")
    f.add_argument("--comp", action="store_true", help="validate both boards against the comparison fixture first")
    sub.add_parser("profiles", help="list profiles with their hashes")
    c = sub.add_parser("corrections", help="write the paired correction replays")
    c.add_argument("--out", type=Path, default=EXAMPLES)
    args = ap.parse_args(argv)
    if args.cmd == "fight":
        load = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
        print(json.dumps(fight(load(args.blue), load(args.red), seed=args.seed, profile_name=args.profile,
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
