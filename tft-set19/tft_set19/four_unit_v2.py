"""Direct fights under the flex-v2 profiles (``combatdata/set19_flex_v2.json``): the 2026-12-03 evidence corrections.

Boards use the v1 JSON format (``four_unit``). The API for other callers:

* ``fight(blue, red, seed=..., profile_name=...)`` plays one orientation and always returns one record with the
  same keys (``RECORD_KEYS``). ``outcome`` is ``blue``, ``red``, ``draw`` (mutual elimination), ``unresolved``
  (timeout or stalemate), ``unsupported`` (a legal board fields a Set 19 champion the profile cannot fight (stage
  ``roster``) or reached an effect the profile cannot resolve (``construction`` or ``combat``); ``unsupported``
  names the entity, field and stage) or ``assumption_dependent`` (a
  profile with an ``assumption_check`` found that a declared alternative movement speed or event order changes
  the result; ``profile_outcome`` and ``assumption_check`` give both sides). ``guarantee`` says which kind of label
  it is: ``frozen_assumptions`` (development replays) or ``assumption_checked``. Malformed boards, boards over a
  comparison budget (``validate=True``), boards that break a profile's mandatory ``board_legality`` and unknown
  profiles raise ``BoardError`` before anything runs. Units are identified by board state (``combat_id``), so the order
  of a board's ``units`` and its slot labels never change a fight under a ``board_state`` profile.
  ``OUTCOMES`` lists all six outcome classes.
* ``comp(doc, profile_name)`` validates a board against the profile's comparison fixture, when it has one, and
  returns its spend, Belt holders, coordinates and active traits.
* ``paired(a, b, seeds=..., profile_name=...)`` plays every seed in both orientations and returns summary rows;
  ``records=[]`` also collects each fight's full record. ``corrections_v2.records(profile)`` returns full records
  for the whole smoke set; ``corrections_v2.runs(profile)`` returns outcome summaries only.

Every public record is detached JSON-native data: ``json.loads(json.dumps(r)) == r``, and editing it never reaches
a later fight. Fights use one input snapshot pinned per process (``profile()`` reports its hash, ``stale_inputs()``
lists files edited on disk since, ``reload()`` starts a new snapshot generation for changed data with a new hash and
refuses changed engine sources, which need a fresh interpreter). Engine source hashes are taken from the bytes each
module executed (``tft_set19.LOADED``), whatever the import order. Every public operation reads one snapshot and
reads each board file once (``pinned()`` yields only the snapshot's identity and file hashes; ``read_board``), a
load begun before a ``reload()`` never replaces the newer snapshot, and every fight gets private copies of the
mutable rules and unit templates (``fight_inputs``). A completed Prismatic Quest is refused by name
(``prismatic.quest_activation``) whether or not the player fields any member of the trait.

``python -m tft_set19.four_unit_v2 corrections`` writes the paired correction replays to ``examples/four_unit_v2/``.
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import hashlib
import functools
import itertools
import json
import threading
from contextlib import contextmanager
from pathlib import Path
from types import MappingProxyType
from typing import Any

from . import LOADED as _EXECUTED
from .combat import abilities_v2, experimental  # noqa: F401  (register abilities)
from .combat.board import COLS, ROWS_PER_SIDE, Board, Placement, to_global
from .combat.data import MissingData, load_rules, load_trait_breakpoints, load_units
from .combat.flex import TraitEffect
from .combat.flex2 import FlexFight2, TraitImpl, Unsupported, V2Rules, canonical_key, resolve_traits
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
DDRAGON_CHAMPIONS = "research/riot-16.23.1/tft-champion.json"
INPUTS = ("combatdata/set19_rules.json", "rulesets/item_profiles_v3.json", "combatdata/set19_traits_v2.json",
          DDRAGON_CHAMPIONS,
          "research/evidence/set19_evidence_2026-12-03.json")
# JSON inputs whose parsed documents the snapshot keeps for evidence pointers (the bytes the fight runs on).
EVIDENCE_DOCS = ("combatdata/set19_rules.json", "rulesets/item_profiles_v3.json")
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
    "rules.unit_identity.value": ("identity", ("input_order", "board_state")),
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
    "gnar.rock_crit": ("gnar_rock_crit", ("refuse", "never", "attack_roll")),
    "gnar.rock_attack_speed": ("gnar_rock_attack_speed", ("refuse", "stack_now", "stack_after_next",
                                                           "single_now", "single_after_next")),
    "xayah.armor_floor": ("xayah_armor_floor", ("refuse", "cap_zero", "below_zero_league")),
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


class SourcesChanged(RuntimeError):
    """A Python source a fight runs differs on disk from the code this interpreter loaded. Python modules are not
    reloaded, so a new fingerprint would describe code that does not run: start a fresh interpreter."""


def _sha(path: Path) -> str:
    return hashlib.sha256(_lf(path)).hexdigest()


def loaded_sources() -> dict[str, str]:
    """The engine sources as this interpreter executed them: each hash is taken from the bytes the module was compiled
    from, when it was imported (``tft_set19.LOADED``), so an edit between importing one module and another, in any
    import order, is attributed to the code that runs. The profile fingerprint uses these, never later disk reads."""
    missing = [f for f in SOURCES if f not in _EXECUTED]
    if missing:
        raise SourcesChanged("engine sources not loaded through the tft_set19 import hook: " + ", ".join(missing))
    return {f: _EXECUTED[f] for f in SOURCES}


LOADED_SOURCES: dict[str, str] = loaded_sources()  # as of this module's import (kept for callers; see above)
_PIN = threading.local()
# The process's pinned snapshot. ``reload()`` advances the generation; a load that began in an older generation
# serves its own operation (consistent bytes) but never becomes the cached snapshot, so a slow cold load cannot
# overwrite a newer one. ``_AFTER_LOAD_CHECK`` is a test seam called once the byte checks of a load have passed.
_LOCK = threading.Lock()
_STATE: dict[str, Any] = {"generation": 0, "snap": None}
_AFTER_LOAD_CHECK = None


def _profile_from(doc: dict[str, Any], name: str) -> dict[str, Any]:
    if name not in doc["profiles"]:
        raise ProfileError(f"unknown profile {name!r}; known: {', '.join(doc['profiles'])}")
    rec = copy.deepcopy(doc["defaults"])
    for path, value in doc["profiles"][name]["set"].items():
        _set_path(rec, path, value)
    rec["purpose"] = doc["profiles"][name]["purpose"]
    return rec


def _load_snapshot() -> dict[str, Any]:
    """The pinned snapshot of the current generation, loading it if needed (see ``_read_snapshot``). A cached
    snapshot whose engine sources differ from the code now executing (a module re-imported) is not served."""
    with _LOCK:
        snap, gen = _STATE["snap"], _STATE["generation"]
        if snap is not None and dict(snap["sources"]) == loaded_sources():
            return snap
    snap = _read_snapshot(gen)
    with _LOCK:
        if _STATE["generation"] == gen:
            cur = _STATE["snap"]
            if cur is not None and cur["identity"] == snap["identity"]:
                return cur  # another thread loaded the same generation first: share one snapshot
            _STATE["snap"] = snap
        return snap


def _read_snapshot(generation: int) -> dict[str, Any]:
    """Every input a v2 fight reads, loaded once per process and pinned: the profile document, unit files, rules,
    the Belt item profile, the trait catalog and the bundled breakpoints. Each data file is hashed before and after
    loading; a file that changes during the load is retried, so the data and the fingerprint always describe the
    same bytes. Engine sources carry the hashes of the code this interpreter loaded (``LOADED_SOURCES``). Later
    edits on disk do not reach this process's fights (``stale_inputs()`` lists them); ``reload()`` pins a new
    snapshot of changed data with a new fingerprint."""
    for _ in range(3):
        doc_bytes = _lf(PROFILES_PATH)
        doc = json.loads(doc_bytes)
        resolved = {n: _profile_from(doc, n) for n in doc["profiles"]}
        unit_files = sorted({f for r in resolved.values() for f in r["unit_files"]})
        data = sorted(set(unit_files) | set(INPUTS))
        sources = loaded_sources()
        before = {**{f: _sha(ROOT / f) for f in data}, **sources}
        files = sorted(before)
        units = {f: load_units(ROOT / f) for f in unit_files}
        docs = _freeze({f: json.loads(_lf(ROOT / f)) for f in [*unit_files, *EVIDENCE_DOCS]})
        rules = {tp: load_rules().with_timing_profile(tp) for tp in sorted({r["timing_profile"] for r in resolved.values()})}
        belt = _freeze(item_profile("belt-v3"))
        dd = json.loads((ROOT / DDRAGON_CHAMPIONS).read_text(encoding="utf-8"))["data"]
        ddragon = _freeze({k: {"name": v["name"], "cost": v["cost"]} for k, v in dd.items()})
        cat = _freeze(json.loads((ROOT / "combatdata" / "set19_traits_v2.json").read_text(encoding="utf-8")))
        bps = _freeze(load_trait_breakpoints())
        if {f: _sha(ROOT / f) for f in data} == {f: before[f] for f in data} and _lf(PROFILES_PATH) == doc_bytes:
            if _AFTER_LOAD_CHECK is not None:
                _AFTER_LOAD_CHECK(generation)
            doc_sha = hashlib.sha256(doc_bytes).hexdigest()
            files_map = {f: before[f] for f in files}
            return {"doc": doc, "doc_sha256": doc_sha, "resolved": resolved, "files": files_map, "units": units,
                    "docs": docs, "sources": _freeze(sources), "generation": generation,
                    "rules": rules, "belt": belt, "catalog": cat, "breakpoints": bps, "engines": {}, "ddragon": ddragon,
                    "identity": hashlib.sha256(_canon({"doc": doc_sha, "files": files_map})).hexdigest()}
    raise InputsChanged("input files kept changing while the v2 snapshot was loading")


def _snapshot() -> dict[str, Any]:
    """The snapshot of the public operation in progress on this thread, else the process's pinned snapshot."""
    snap = getattr(_PIN, "snap", None)
    return snap if snap is not None else _load_snapshot()


def _public(snap: dict[str, Any]) -> MappingProxyType:
    """What a caller may see of a snapshot: its identity and file fingerprints, read-only. The data itself stays
    private, so nothing a caller does can change a fight that runs under the snapshot's hash."""
    return MappingProxyType({"identity": snap["identity"], "doc_sha256": snap["doc_sha256"],
                             "generation": snap["generation"], "files": MappingProxyType(dict(snap["files"]))})


@contextmanager
def _pinned():
    outer = getattr(_PIN, "snap", None)
    if outer is not None:
        yield outer
        return
    _PIN.snap, _PIN.board_bytes, _PIN.board_ids = _load_snapshot(), {}, {}
    try:
        yield _PIN.snap
    finally:
        _PIN.snap = _PIN.board_bytes = _PIN.board_ids = None


@contextmanager
def pinned():
    """One snapshot for a complete public operation: every input read inside (validation, boards, engine inputs,
    assumption variants, nested operations, board files read with ``read_board``) comes from the snapshot current
    when the outermost operation began, so a ``reload()`` or an edit on disk meanwhile cannot mix inputs. Yields a
    read-only view of the snapshot's identity and fingerprints (``identity`` keys derived caches), never its data."""
    with _pinned() as snap:
        yield _public(snap)


def read_board(path: Path) -> dict[str, Any]:
    """A board JSON file as the current operation sees it: read once per operation and returned as a fresh copy;
    its sha256 is recorded in the operation's ``boards`` so derived caches can key on the documents actually used."""
    path = Path(path)
    with _pinned():
        key = str(path.resolve())
        data = _PIN.board_bytes.get(key)
        if data is None:
            data = _PIN.board_bytes[key] = _lf(path)
            _PIN.board_ids[key] = hashlib.sha256(data).hexdigest()
        return json.loads(data)


def operation_boards() -> dict[str, str]:
    """sha256 of every board file read so far in the current operation (empty outside one)."""
    return dict(getattr(_PIN, "board_ids", None) or {})


def operation(fn):
    """Run ``fn`` as one public operation under ``pinned()``."""
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        with _pinned():
            return fn(*a, **kw)
    return wrapper


def stale_inputs() -> list[str]:
    """Input files and engine sources whose bytes on disk differ from the snapshot this process's fights use."""
    snap = _snapshot()
    out = [f for f, h in snap["files"].items() if _sha(ROOT / f) != h]
    if hashlib.sha256(_lf(PROFILES_PATH)).hexdigest() != snap["doc_sha256"]:
        out.append(str(PROFILES_PATH.relative_to(ROOT)))
    return out


def changed_sources() -> list[str]:
    """Engine sources whose bytes on disk differ from the code this interpreter executed."""
    return [f for f, h in loaded_sources().items() if _sha(ROOT / f) != h]


def reload() -> None:
    """Drop the pinned snapshot; the next operation loads the data files on disk with a new fingerprint. Refuses
    (``SourcesChanged``) when an engine source changed on disk: the loaded code would not match a fingerprint of the
    new source, and the old fingerprint would not describe the new data alone. An operation already running keeps
    its own snapshot."""
    changed = changed_sources()
    if changed:
        raise SourcesChanged("engine sources changed since this interpreter loaded them: " + ", ".join(changed)
                             + "; Python code is not reloaded, so start a fresh interpreter")
    with _LOCK:
        _STATE["generation"] += 1
        _STATE["snap"] = None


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


@operation
def profile(name: str = DEFAULT_PROFILE) -> dict[str, Any]:
    """The resolved profile with its hash over the resolved entry, its data files and the engine sources, as pinned
    in this process's snapshot (the hash every fight record carries)."""
    snap = _snapshot()
    rec = _resolved(name)
    files = list(rec["unit_files"]) + list(INPUTS) + list(SOURCES)
    rec["id"] = name
    rec["guarantee"] = guarantee(rec)
    rec["input_sha256"] = {f: snap["files"][f] for f in files}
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


@operation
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


@operation
def _engine(name: str):
    """The shared engine inputs for a profile in the current snapshot (cached inside that snapshot). Callers that
    run a fight use ``fight_inputs``."""
    snap = _snapshot()
    if name in snap["engines"]:
        return snap["engines"][name]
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
    snap["engines"][name] = (rec, units, rules, flex)
    return rec, units, rules, flex


@operation
def fight_inputs(name: str):
    """``(profile record, units, rules, flex)`` for one fight: private copies of the mutable rules and unit
    templates, so a caller or fixture that edits them cannot change any other fight under the same hash."""
    rec, units, rules, flex = _engine(name)
    return copy.deepcopy(rec), copy.deepcopy(units), copy.deepcopy(rules), flex


def _is_int(x: Any) -> bool:
    return type(x) is int  # bool and float are not accepted where the format says integer


@operation
def board(doc: dict[str, Any], profile_name: str = DEFAULT_PROFILE) -> Board:
    """A Board from a JSON board, checked against the profile's roster, the hex grid and item names. Every
    malformed entry is named: a null or non-object placement, a non-string champion or slot, a star that is not
    the integer 1, 2 or 3 (``true`` and ``2.0`` are rejected), a row or column that is not an integer."""
    rec, units, _, _ = _engine(profile_name)
    belt = _snapshot()["belt"]
    if not isinstance(doc, dict):
        raise BoardError(f"invalid board: a board must be a JSON object, got {type(doc).__name__}")
    entries = doc.get("units")
    if not isinstance(entries, list):
        raise BoardError(f"invalid board: {doc.get('name', 'board')}: 'units' must be a list, got {entries!r}")
    problems, seen, slots, placements = [], set(), set(), []
    for i, u in enumerate(entries):
        where = f"{doc.get('name', 'board')} units[{i}]"
        if not isinstance(u, dict):
            problems.append(f"{where}: a placement must be an object, got {json.dumps(u)}")
            continue
        champ, star, row, col = u.get("champion"), u.get("star"), u.get("row"), u.get("col")
        slot = u.get("slot", champ)
        if isinstance(champ, str) and champ not in rec["roster"] and rec.get("board_legality") is not None \
                and champ in _snapshot()["ddragon"]:
            pass  # a Set 19 champion with no fieldable record: legal on the board, refused by name when fought
        elif not isinstance(champ, str) or champ not in rec["roster"]:
            problems.append(f"{where}: {champ!r} is not in profile {profile_name} (roster {', '.join(rec['roster'])})")
            continue
        if not isinstance(slot, str):
            problems.append(f"{where}: slot must be a string, got {json.dumps(slot)}")
            continue
        if not _is_int(star) or star not in (1, 2, 3):
            problems.append(f"{where}: star must be the integer 1, 2 or 3, got {json.dumps(star)}")
        if not _is_int(row) or not 1 <= row <= ROWS_PER_SIDE or not _is_int(col) or not 1 <= col <= COLS:
            problems.append(f"{where}: row must be an integer 1-{ROWS_PER_SIDE} and col an integer 1-{COLS}, "
                            f"got row {json.dumps(row)}, col {json.dumps(col)}")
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


def roster_refusal(sides: list[tuple[str, Board]], rec: dict[str, Any], units: dict, flex: V2Rules,
                   quests: dict[str, list[str]] | None = None) -> dict[str, Any] | None:
    """The structured refusal for boards that field a Set 19 champion the profile cannot fight (``None`` when every
    unit is fieldable). Errors list each such unit (``combat_record`` when no bundled 19.1 record has its stats and
    ability; the profile's named field for an excluded unit), then the trait tiers those units would activate as far
    as membership is recorded (unit records, or a trait's Riot-listed ``members_known``). Errors are ordered by side
    and board state, so the first error is the same however the board is written."""
    dd, excluded, fields = _snapshot()["ddragon"], rec.get("excluded") or {}, rec.get("excluded_fields") or {}
    files = ", ".join(rec["unit_files"])
    errors, trait_errors = [], []
    for team, b in sides:
        gaps = sorted((u for u in b.units if u.champion not in rec["roster"]), key=canonical_key)
        for u in gaps:
            if u.champion in excluded:
                errors.append({"entity": u.champion, "field": fields.get(u.champion, "excluded"), "team": team,
                               "reason": f"{dd[u.champion]['name']}: {excluded[u.champion]}"})
            else:
                errors.append({"entity": u.champion, "field": "combat_record", "team": team,
                               "reason": f"{dd[u.champion]['name']} ({dd[u.champion]['cost']}-cost in Data Dragon): no "
                                         "bundled 19.1 stats, role, ability or trait list; the unit records "
                                         f"({files}) cover only {', '.join(sorted(rec['roster']))} (fieldable)"
                                         f"{' and ' + ', '.join(sorted(excluded)) + ' (excluded)' if excluded else ''}"})
        if gaps:
            members = []
            for u in b.units:
                if u.champion in units:
                    traits = list(units[u.champion].traits)
                else:
                    traits = [e["name"] for e in flex.catalog.values() if u.champion in (e.get("members_known") or ())]
                members.append({"uid": u.slot, "champion": u.champion, "star": u.star, "traits": traits})
            res = resolve_traits(members, flex.catalog, {i.trait_id: i for i in flex.trait_impls},
                                 flex.unknown_breakpoint_max_units, frozenset((quests or {}).get(team, ())))
            trait_errors += [{**e, "team": team, "membership": "recorded members only"} for e in res["errors"]]
    if not errors:
        return None
    errors += trait_errors
    return {"entity": errors[0]["entity"], "field": errors[0]["field"], "errors": errors, "stage": "roster"}


@operation
def recorded_traits(doc: dict[str, Any], profile_name: str = DEFAULT_PROFILE) -> dict[str, Any]:
    """A legal board's trait activation as far as membership is recorded, also for a board the roster refuses:
    implemented tiers that would run (``active``), active tiers refused by name (``refused``), inactive traits, and
    every fielded champion whose trait list is incomplete (no bundled unit record; only a trait's Riot-listed
    ``members_known`` places it)."""
    rec, units, rules, flex = fight_inputs(profile_name)
    b = board(doc, profile_name)
    members, incomplete = [], []
    for u in sorted(b.units, key=canonical_key):
        if u.champion in units:
            traits = list(units[u.champion].traits)
        else:
            traits = [e["name"] for e in flex.catalog.values() if u.champion in (e.get("members_known") or ())]
            incomplete.append({"champion": u.champion, "known_traits": traits,
                               "reason": "no bundled 19.1 unit record: its trait list is unknown beyond Riot-listed "
                                         "trait memberships (members_known)"})
        members.append({"uid": u.slot, "champion": u.champion, "star": u.star, "traits": traits})
    res = resolve_traits(members, flex.catalog, {i.trait_id: i for i in flex.trait_impls},
                         flex.unknown_breakpoint_max_units)
    return _plain({"counts": res["counts"], "active": res["active"], "refused": res["errors"],
                   "inactive": res["inactive"], "membership_incomplete": incomplete})


def unit_gold(b: Board, units: dict) -> int:
    return sum(units[u.champion].cost * 3 ** (u.star - 1) for u in b.units)


@operation
def comp(doc: dict[str, Any], profile_name: str = DEFAULT_PROFILE) -> dict[str, Any]:
    """Validate a board against the profile's comparison fixture (if any); return its accounting. Each violated
    limit is named in a ``BoardError``. A legal board whose traits need an effect the profile cannot resolve is not
    an error: ``unsupported`` names it (``None`` when every active trait is supported). A profile without a fixture
    accepts any legal formation."""
    rec, units, rules, flex = fight_inputs(profile_name)
    fx = rec["comparison_fixture"]
    b = board(doc, profile_name)
    problems = []
    dd = _snapshot()["ddragon"]
    spend = sum((units[u.champion].cost if u.champion in units else dd[u.champion]["cost"]) * 3 ** (u.star - 1)
                for u in b.units)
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
    level = doc.get("level")
    problems += legality_problems(doc, b, rec)
    refusal = roster_refusal([("blue", b)], rec, units, flex)
    probe, unsupported = (None, refusal) if refusal else _construct(b, b, units, rules, flex, seed=0, trial=0,
                                                                    trace=False, quests=None)
    if problems:
        raise BoardError(f"{doc.get('name', 'board')} is not a legal {profile_name} comp:\n  - " + "\n  - ".join(problems))
    return _plain({"name": b.name, "profile": profile_name, "profile_sha256": rec["sha256"], "sha256": board_sha256(doc),
            "unit_gold": spend, "level": level, "comparison_fixture": None if fx is None else {
                k: fx[k] for k in ("units", "level", "unit_gold_ceiling")},
            "belt_holders": holders,
            "frontline": [u.slot for u in b.units if u.champion in units and units[u.champion].role_category == "Tank"],
            "coordinates": {u.slot: {"row": u.row, "col": u.col, "global": list(to_global("blue", u.row, u.col))}
                            for u in b.units},
            "active_traits": [{k: t.get(k) for k in ("trait", "trait_id", "count", "breakpoint", "enabled")}
                              for t in getattr(probe, "trait_log", []) if t["team"] == "blue"],
            "trait_counts": (getattr(probe, "trait_state", {}).get("blue") or {}).get("counts"),
            "unsupported": None if unsupported is None else {
                **unsupported, "errors": [e for e in unsupported["errors"] if e.get("team") in (None, "blue")]}})


def legality_problems(doc: dict[str, Any], b: Board, rec: dict[str, Any]) -> list[str]:
    """The profile's mandatory ``board_legality`` checks (empty when the profile has none). ``board_legality`` is
    enforced on every fight under the profile, whatever the entry point; the four-unit comparison fixture is a
    separate, opt-in budget (``validate=True``)."""
    legal = rec.get("board_legality")
    if legal is None:
        return []
    problems = []
    lo, hi = legal["levels"]
    level = doc.get("level")
    if not _is_int(level) or not lo <= level <= hi:
        problems.append(f"level must be declared as an integer {lo}-{hi} (got {json.dumps(level)})")
    elif len(b.units) > level:
        problems.append(f"{len(b.units)} units fielded at level {level}; at most {level}")
    if legal.get("combine") == "three_of_a_kind":
        copies: dict[tuple[str, int], int] = {}
        for u in b.units:
            copies[(u.champion, u.star)] = copies.get((u.champion, u.star), 0) + 1
        for (champ, star), n in sorted(copies.items()):
            if n >= 3 and star < 3:
                problems.append(f"{n} copies of {champ} {star}-star on the board: three of a kind combine into one "
                                f"{star + 1}-star (tft_set19/holdings.py add_copy), so this board cannot exist after "
                                "planning")
    return problems


@operation
def check_legal(doc: dict[str, Any], profile_name: str) -> Board:
    """``board()`` plus the profile's mandatory legality; a ``BoardError`` names every problem."""
    rec = _engine(profile_name)[0]
    b = board(doc, profile_name)
    problems = legality_problems(doc, b, rec)
    if problems:
        raise BoardError(f"{doc.get('name', 'board')} is not a legal {profile_name} board:\n  - " + "\n  - ".join(problems))
    return b


def check_quests(prismatic_quests: Any, catalog: Any) -> dict[str, list[str]]:
    """``{"blue": [trait ids], "red": [...]}``: a malformed declaration or an unknown trait id is a ``BoardError``."""
    if prismatic_quests is None:
        return {}
    if not isinstance(prismatic_quests, dict):
        raise BoardError(f"prismatic_quests must map a side to trait ids, got {prismatic_quests!r}")
    out = {}
    for side, ids in prismatic_quests.items():
        if side not in ("blue", "red"):
            raise BoardError(f"prismatic_quests: side must be blue or red, got {side!r}")
        if not isinstance(ids, (list, tuple)) or not all(isinstance(t, str) for t in ids):
            raise BoardError(f"prismatic_quests[{side!r}] must be a list of trait ids, got {ids!r}")
        unknown = [t for t in ids if t not in catalog]
        if unknown:
            raise BoardError(f"prismatic_quests[{side!r}]: unknown trait id(s) {unknown}")
        if ids:
            out[side] = sorted(set(ids))
    return out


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


def assumption_settings(rec: dict[str, Any], flex: V2Rules) -> tuple[list[str], dict[str, Any], list[dict[str, Any]]]:
    """What an ``assumption_check`` replays: its paths, the profile's own values (the baseline run, always played,
    whether or not a listed value equals it) and, in order, every combination of listed values that differs from
    the baseline (``{path: value}`` for the changed paths only, each combination once). ``fight`` and the controlled
    trials both use it, so a trial replays exactly the settings the engine checked."""
    check = rec.get("assumption_check") or {}
    paths = list(check)
    current = {p: getattr(flex, ENGINE_FIELDS[p][0]) for p in paths}
    alternatives = []
    for combo in itertools.product(*(check[p] for p in paths)):
        changed = {p: v for p, v in zip(paths, combo) if v != current[p]}
        if changed and changed not in alternatives:
            alternatives.append(changed)
    return paths, current, alternatives


@operation
def fight(blue: dict[str, Any], red: dict[str, Any], *, seed: int, profile_name: str = DEFAULT_PROFILE,
          trial: int = 0, trace: bool = False, trait_teams: tuple[str, ...] | None = None,
          validate: bool = False, prismatic_quests: dict[str, Any] | None = None) -> dict[str, Any]:
    """One orientation; always one record with ``RECORD_KEYS`` (plus ``trace`` when requested).

    ``validate=True`` first checks both boards against the comparison fixture (a ``BoardError`` names each
    violated limit). A profile's mandatory ``board_legality`` (player level, unit cap, no uncombined three of a
    kind) is checked on every call, with or without ``validate``. ``prismatic_quests``: ``{"blue": [trait ids], "red": [...]}`` whose Prismatic Quest is
    complete. Under a profile with an ``assumption_check`` the fight is replayed under every combination of the
    listed alternative values; any different result makes the outcome ``assumption_dependent``."""
    rec, units, rules, flex = fight_inputs(profile_name)
    if validate:
        comp(blue, profile_name)
        comp(red, profile_name)
    if trait_teams is not None:
        flex = dataclasses.replace(flex, trait_teams=tuple(trait_teams))
    bb, rb = check_legal(blue, profile_name), check_legal(red, profile_name)
    quests = check_quests(prismatic_quests, flex.catalog)
    out: dict[str, Any] = {
        "profile": profile_name, "profile_sha256": rec["sha256"], "guarantee": rec["guarantee"], "seed": seed,
        "trial": trial, "blue": {"name": blue.get("name"), "sha256": board_sha256(blue)},
        "red": {"name": red.get("name"), "sha256": board_sha256(red)}, "trait_teams": list(flex.trait_teams),
        "prismatic_quests": quests or None, "profile_outcome": None, "assumption_check": None}
    kw = dict(seed=seed, trial=trial, quests=quests)
    refusal = roster_refusal([("blue", bb), ("red", rb)], rec, units, flex, quests)
    if refusal is not None:
        out.update({"winner": None, "outcome": "unsupported", "end_reason": "unsupported", "duration": 0.0,
                    "unsupported": refusal, "survivors": None, "initiative_draws": None, "traits": None,
                    "cone_audit": None, "units": None})
        if trace:
            out["trace"] = [{"t": 0.0, "kind": "unsupported", "stage": "roster", "errors": refusal["errors"]}]
    else:
        out.update(_play(bb, rb, units, rules, flex, trace=trace, **kw))
    paths, current, alternatives = assumption_settings(rec, flex)
    if paths and out["outcome"] != "unsupported":
        variants = []
        for changed in alternatives:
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


@operation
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
    f.add_argument("--quest", action="append", metavar="SIDE:TRAIT_ID",
                   help="a completed Prismatic Quest for that side (repeatable), e.g. blue:DA_IonicSpark19")
    sub.add_parser("profiles", help="list profiles with their hashes")
    c = sub.add_parser("corrections", help="write the paired correction replays")
    c.add_argument("--out", type=Path, default=EXAMPLES)
    args = ap.parse_args(argv)
    if args.cmd == "fight":
        load = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
        quests: dict[str, list[str]] = {}
        for it in args.quest or ():
            side, sep, tid = it.partition(":")
            if not sep or not tid:
                raise BoardError(f"--quest takes SIDE:TRAIT_ID, got {it!r}")
            quests.setdefault(side, []).append(tid)
        print(json.dumps(fight(load(args.blue), load(args.red), seed=args.seed, profile_name=args.profile,
                               trace=args.trace, validate=args.comp, prismatic_quests=quests or None), indent=1))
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
