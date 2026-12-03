"""The v3 start corpus: train, validation and blind splits with item exposure groups, locked before any game.

Splits (generator ``tft_set19.starts`` 1.0.0, unchanged):

* ``train``: the development allocation of corpus seeds 42001-42004 (4 x 48 = 192 starts), gameplay seeds
  61000-61011.
* ``validation``: the development allocation of corpus seed 42005 (48 starts), gameplay seeds 62000-62011.
* ``blind``: the held-out allocation of corpus seeds 42101-42104 (4 x 24 = 96 starts), gameplay seeds
  63000-63015. Inputs only: this module never plays a game, and nothing here scores the blind split.

The development allocation never uses the reserved (held-out-only) combinations, so train and validation
exclude them by construction; the blind split contains them.

**Exclusions and duplicates.** Every candidate is compared with all 120 prior starts (72 from
``starts/frozen_v1.json`` and 48 from ``starts/blind_v2.lock.json``, each regenerated and checked against its
published hash) and with every accepted v3 start, using two hashes of the original generated start:

* ``item_stripped_hash``: the canonical state hash with every item input removed (unit items, item benches,
  loot items, selection items and the item profile). HP and gold are part of it, so equal stripped hashes
  mean equal HP and gold. An equal stripped hash is an exact duplicate: the candidate is rejected and the
  cell's next attempt is drawn.
* ``near_hash``: the stripped state without the coach's starting HP and gold. An equal near hash against a
  prior start or a start of another v3 split is rejected the same way (matched variants stay in one split).
  Within one v3 split it is allowed and reported with the HP and gold differences.

**Exposure groups.** After the original start is generated (its RNG streams are untouched), the coach's item
exposure is set with ``items_v3.apply_exposure`` and the ``belt-v3`` profile: within each split, the k-th start
of a family (in allocation order) gets ``none``, ``start`` or ``loot-4-7`` cyclically, offset by the family's
index so each split is balanced. The allocation uses only the family and position, never an outcome. The fixture
written is the exposed start; its ``state_hash`` covers the item inputs. The lock records both the original
hash and the effective one. Whether the coach actually equips is recorded later by the collector.

``python -m tft_set19.starts_v3 --out DIR`` materializes and verifies the published lock
``starts/v3.lock.json``; ``--write-lock`` (maintainers) rebuilds the lock itself.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from . import blind_starts, items_v3, starts
from .lobby import LobbyError

LOCK = starts.ROOT / "starts" / "v3.lock.json"
LOCK_SCHEMA = "tft-coach-starts-v3-lock/v1"
PROFILE = items_v3.PROFILE
SPLITS = {
    "train": {"allocation": "development", "corpus_seeds": (42001, 42002, 42003, 42004),
              "gameplay_seeds": tuple(range(61000, 61012))},
    "validation": {"allocation": "development", "corpus_seeds": (42005,),
                   "gameplay_seeds": tuple(range(62000, 62012))},
    "blind": {"allocation": "heldout", "corpus_seeds": (42101, 42102, 42103, 42104),
              "gameplay_seeds": tuple(range(63000, 63016))},
}
MANIFEST_SPLIT = {"train": "development", "validation": "development", "blind": "heldout"}
AXES = blind_starts.AXES


def _json_bytes(doc: Any) -> bytes:
    return (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def _h(value: Any) -> str:
    return hashlib.sha256(starts._canon(value)).hexdigest()


# ---------------------------------------------------------------------------
# Item-stripped and near-duplicate hashes
# ---------------------------------------------------------------------------

def stripped_state(doc: dict[str, Any], base: Path) -> dict[str, Any]:
    """The canonical state with every item input removed."""
    st = copy.deepcopy(starts.canonical_state(doc, base))
    st.pop("item_profile", None)
    for seat in st["seats"]:
        seat.pop("item_bench", None)
        merged: dict[tuple, int] = {}
        for c, s, loc, _items, n in seat["holdings"]:
            merged[(c, s, loc)] = merged.get((c, s, loc), 0) + n
        seat["holdings"] = [[c, s, loc, n] for (c, s, loc), n in sorted(merged.items(), key=lambda kv: (kv[0][2], kv[0][0], kv[0][1]))]
    for per in (st.get("scenario_outcomes") or {}).values():
        for o in per.values():
            o.pop("item", None)
            (o.get("rewards") or {}).pop("items", None)
    return st


def dedup_hashes(doc: dict[str, Any], base: Path) -> dict[str, Any]:
    """``item_stripped_hash``, ``near_hash`` and the coach's starting HP and gold."""
    st = stripped_state(doc, base)
    c = st["coach_seat"]
    coach = next(s for s in st["seats"] if s["seat"] == c)
    hp, gold = coach["hp"], coach["gold"]
    exact = _h(st)
    coach.pop("hp")
    coach.pop("gold")
    return {"item_stripped_hash": exact, "near_hash": _h(st), "coach_hp": hp, "coach_gold": gold}


# ---------------------------------------------------------------------------
# Prior starts
# ---------------------------------------------------------------------------

def prior_index(fixtures: Path) -> list[dict[str, Any]]:
    """The 120 prior starts (v1 72 + v2 48), regenerated and checked against their published hashes."""
    rows = []
    frozen = json.loads(starts.FROZEN.read_text(encoding="utf-8"))["starts"]
    v2 = json.loads(blind_starts.LOCK.read_text(encoding="utf-8"))["starts"]["heldout"]
    refs = [("v1-" + split, r) for split in starts.SPLITS for r in frozen[split]] + [("v2-blind", r) for r in v2]
    for source, r in refs:
        doc = starts.generate(starts.StartSettings(**{k: r[k] for k in (*AXES, "start_seed")}), name=r["id"])
        if starts.state_hash_doc(doc, fixtures) != r["state_hash"]:
            raise starts.StartError(f"{r['id']}: prior start does not regenerate to its published hash")
        rows.append({"id": r["id"], "source": source, **dedup_hashes(doc, fixtures)})
    if len(rows) != 120 or len({r["id"] for r in rows}) != 120:
        raise starts.StartError("the prior reference must contain 120 distinct starts")
    return rows


# ---------------------------------------------------------------------------
# Building
# ---------------------------------------------------------------------------

FAMILIES = tuple(f"{e}-{s}" for e in sorted(starts.ECONOMIES) for s in starts.SITUATIONS)


def _exposure(family: str, family_position: int) -> str:
    """Cycle none / start / loot-4-7 through a family's starts, offset by the family's index so every split
    is balanced overall. Only the family and the start's position in it are used."""
    return items_v3.EXPOSURES[(family_position + FAMILIES.index(family)) % len(items_v3.EXPOSURES)]


def _build(directory: Path) -> dict[str, Any]:
    fixtures = directory / "fixtures"
    fixtures.mkdir(parents=True)
    starts.write_support(directory)
    prior = prior_index(fixtures)
    exact = {r["item_stripped_hash"]: r["id"] for r in prior}
    near: dict[str, dict[str, Any]] = {r["near_hash"]: {**r, "split": "prior"} for r in prior}
    rejected = {"infeasible": 0, "duplicate_prior": 0, "duplicate_v3": 0, "near_duplicate_prior": 0,
                "near_duplicate_other_split": 0}
    near_pairs: list[dict[str, Any]] = []
    out: dict[str, list[dict[str, Any]]] = {}
    for split, cfg in SPLITS.items():
        rows = []
        per_family: dict[str, int] = {}
        for seed in cfg["corpus_seeds"]:
            for index, cell in enumerate(starts.allocation(seed)[cfg["allocation"]]):
                sid = f"v3-{split}-{seed}-{index + 1:03d}"
                axes = {k: cell[k] for k in AXES}
                for attempt in range(starts.MAX_ATTEMPTS):
                    start_seed = starts._cell_seed(seed, cfg["allocation"], index, attempt)
                    try:
                        doc = starts.generate(starts.StartSettings(**axes, start_seed=start_seed), name=sid)
                        d = dedup_hashes(doc, fixtures)
                    except (starts.StartError, LobbyError):
                        rejected["infeasible"] += 1
                        continue
                    if d["item_stripped_hash"] in exact:
                        rejected["duplicate_v3" if exact[d["item_stripped_hash"]].startswith("v3-")
                                 else "duplicate_prior"] += 1
                        continue
                    other = near.get(d["near_hash"])
                    if other and other["split"] == "prior":
                        rejected["near_duplicate_prior"] += 1
                        continue
                    if other and other["split"] != split:
                        rejected["near_duplicate_other_split"] += 1
                        continue
                    break
                else:
                    raise starts.StartError(f"{sid}: no feasible distinct start after {starts.MAX_ATTEMPTS} attempts")
                original = starts.state_hash_doc(doc, fixtures)
                pos = per_family.get(cell["family"], 0)
                per_family[cell["family"]] = pos + 1
                exposure = _exposure(cell["family"], pos)
                exposed = items_v3.apply_exposure(doc, exposure, PROFILE)
                path = fixtures / f"{sid}.json"
                starts.write_fixture(exposed, path)
                effective = starts.state_hash(path)
                if effective != starts.state_hash_doc(exposed, fixtures):
                    raise starts.StartError(f"{sid}: resolved state changed when the fixture was written")
                if other:
                    near_pairs.append({"split": split, "a": other["id"], "b": sid,
                                       "coach_hp": [other["coach_hp"], d["coach_hp"]],
                                       "coach_gold": [other["coach_gold"], d["coach_gold"]]})
                row = {"id": sid, "split": split, "family": cell["family"], "kind": cell["kind"], **axes,
                       "corpus_seed": seed, "source_cell": index + 1, "start_seed": start_seed, "attempt": attempt,
                       "original_state_hash": original, **d, "profile": PROFILE, "exposure": exposure,
                       "state_hash": effective}
                exact[d["item_stripped_hash"]] = sid
                near.setdefault(d["near_hash"], {**row, "split": split})
                rows.append(row)
        out[split] = rows
    lock = {
        "schema": LOCK_SCHEMA, "generator": starts.GENERATOR, "generator_version": starts.GENERATOR_VERSION,
        "profile": PROFILE, "item_profile_sha256": hashlib.sha256(
            (starts.ROOT / "rulesets" / "item_profiles_v3.json").read_bytes()).hexdigest(),
        "splits": {s: {"allocation": c["allocation"], "corpus_seeds": list(c["corpus_seeds"]),
                       "gameplay_seeds": list(c["gameplay_seeds"]), "starts": len(out[s]), "scored": s != "blind"}
                   for s, c in SPLITS.items()},
        "prior_reference": {"count": len(prior), "sources": {k: sum(r["source"] == k for r in prior)
                                                             for k in sorted({r["source"] for r in prior})},
                            "digest": _h(sorted((r["id"], r["item_stripped_hash"], r["near_hash"]) for r in prior))},
        "rejected_candidates": rejected,
        "near_duplicates_within_split": near_pairs,
        "family_counts": {s: _count(rows, "family") for s, rows in out.items()},
        "exposure_counts": {s: _count(rows, "exposure") for s, rows in out.items()},
        "family_exposure_counts": {s: {f: _count([r for r in rows if r["family"] == f], "exposure")
                                       for f in sorted({r["family"] for r in rows})} for s, rows in out.items()},
        "reserved_combinations": [list(c) for c in starts.HELDOUT_ONLY],
        "reserved_in_split": {s: sum((r["economy"], r["carry"], r["pressure"]) in starts.HELDOUT_ONLY for r in rows)
                              for s, rows in out.items()},
        "frozen_before_outcomes": True,
        "starts": out,
    }
    for split, rows in out.items():
        (directory / f"{split}.json").write_bytes(_json_bytes(_manifest(split, rows)))
    (directory / "lock.json").write_bytes(_json_bytes(lock))
    return lock


def _count(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        out[r[key]] = out.get(r[key], 0) + 1
    return dict(sorted(out.items()))


def _manifest(split: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"schema": starts.MANIFEST_SCHEMA, "split": MANIFEST_SPLIT[split],
            "starts": [{"id": r["id"], "family": r["family"], "fixture": f"fixtures/{r['id']}.json",
                        "state_hash": r["state_hash"]} for r in rows]}


# ---------------------------------------------------------------------------
# Lock, verification and materialization
# ---------------------------------------------------------------------------

def lock_digest(doc: dict[str, Any]) -> str:
    return hashlib.sha256(_json_bytes(doc)).hexdigest()


def verify(directory: Path, expected: dict[str, Any] | None = None) -> str:
    """Check a (possibly relocated) corpus against the published lock: lock, manifests and every fixture."""
    directory = Path(directory)
    expected = expected or json.loads(LOCK.read_text(encoding="utf-8"))
    if json.loads((directory / "lock.json").read_text(encoding="utf-8")) != expected:
        raise starts.StartError("v3 corpus differs from the published lock")
    paths = []
    for split, rows in expected["starts"].items():
        p = directory / f"{split}.json"
        if json.loads(p.read_text(encoding="utf-8")) != _manifest(split, rows):
            raise starts.StartError(f"{p.name} differs from the published lock")
        paths.append(p)
    starts.validate_manifests(paths)
    return lock_digest(expected)


def materialize(out: Path) -> str:
    """Build into a temporary directory, verify against the lock, then publish atomically (or re-verify an
    existing build)."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and any(out.iterdir()):
        return verify(out)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "corpus"
        _build(stage)
        digest = verify(stage)
        if out.is_dir() and not any(out.iterdir()):
            out.rmdir()
        try:
            stage.rename(out)
        except OSError:
            if not out.is_dir():
                raise
            return verify(out)
    return digest


def write_lock() -> str:
    with TemporaryDirectory() as tmp:
        lock = _build(Path(tmp) / "corpus")
        LOCK.write_bytes(_json_bytes(lock))
        return verify(Path(tmp) / "corpus", lock)


def collector_starts(directory: Path, split: str) -> list[dict[str, Any]]:
    """The collector's start records for one split of a materialized corpus (fixture paths absolute)."""
    lock = json.loads((Path(directory) / "lock.json").read_text(encoding="utf-8"))
    return [{"id": r["id"], "family": r["family"], "split": split, "profile": r["profile"], "exposure": r["exposure"],
             "state_hash": r["state_hash"], "fixture": str((Path(directory) / "fixtures" / f"{r['id']}.json").resolve())}
            for r in lock["starts"][split]]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.starts_v3", description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, help="corpus directory to materialize and verify")
    ap.add_argument("--write-lock", action="store_true", help="rebuild starts/v3.lock.json (maintainers)")
    args = ap.parse_args(argv)
    if args.write_lock:
        print(f"{LOCK}\nlock SHA-256 {write_lock()}")
    if args.out:
        try:
            digest = materialize(args.out)
        except (OSError, ValueError) as exc:
            ap.exit(1, f"{exc}\n")
        print(f"{args.out}\nlock SHA-256 {digest}")
    if not (args.out or args.write_lock):
        ap.error("give --out DIR or --write-lock")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
