"""The acceptance corpus: 48 fresh held-out starts for final evaluation, pinned by a compact hash lock.

Allocation, fixed before generation (no gameplay results are used):

* Two corpus seeds, ``ACCEPT_SEEDS = (31901, 31902)``. For each, the 24 held-out cells of the frozen v1
  allocation (``starts.allocation``): 2 per family x 12 families, 8 on the two held-out-only combinations and
  16 new examples of shared combinations. Together: 48 starts, 4 per family.
* IDs ``accept-001`` .. ``accept-048``: seed 31901's cells in allocation order, then seed 31902's.
* Start seed of a cell: ``starts._cell_seed(corpus_seed, "heldout", cell, attempt)`` -- the v1 rule, so a cell's
  first candidate is the one a v1-style build with that corpus seed would draw.
* Duplicate rule: a candidate is rejected and the cell moves to the next attempt only if it is infeasible
  (``StartError``) or its state hash equals any v1 start (all 72 in ``starts/frozen_v1.json``) or any earlier
  acceptance start. Ties, early eliminations and policy results are never looked at. At most
  ``starts.MAX_ATTEMPTS`` candidates per cell.

The lock (``starts/acceptance_v1.lock.json``) records each start's id, family, cell, attempt, start seed and
state hash, plus a digest: SHA-256 of the lines ``"<id> <state_hash>\\n"`` in id order. ``build`` regenerates
the corpus into any folder and fails if a hash differs from the lock.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from . import starts as S

ACCEPT_SEEDS = (31901, 31902)
ID_PREFIX = "accept"
LOCK = S.ROOT / "starts" / "acceptance_v1.lock.json"
LOCK_SCHEMA = "tft-coach-starts-lock/v1"
SPLIT = "heldout"

RULES = {
    "allocation": "for each corpus seed in order, the 24 held-out cells of starts.allocation(); "
                  "2 per economy-situation family, 8 held-out-only combinations and 16 shared combinations per seed",
    "ids": "accept-001..accept-048: corpus seed 31901 cells 1-24, then corpus seed 31902 cells 1-24",
    "start_seed": "starts._cell_seed(corpus_seed, 'heldout', cell index from 0, attempt)",
    "duplicate_rule": "retry the cell (next attempt) only when generation is infeasible or the state hash equals a v1 "
                      "start or an earlier acceptance start; never because of ties, early deaths or policy results",
    "max_attempts_per_cell": S.MAX_ATTEMPTS,
    "digest": "sha256 of the lines '<id> <state_hash>\\n' in id order",
}


def v1_hashes() -> dict[str, str]:
    frozen = json.loads(S.FROZEN.read_text(encoding="utf-8"))
    return {r["state_hash"]: r["id"] for split in S.SPLITS for r in frozen["starts"][split]}


def cells() -> list[dict[str, Any]]:
    out = []
    for cs in ACCEPT_SEEDS:
        for idx, cell in enumerate(S.allocation(cs)["heldout"]):
            out.append({"id": f"{ID_PREFIX}-{len(out) + 1:03d}", "corpus_seed": cs, "cell": idx, "source_cell": cell["id"],
                        **{k: cell[k] for k in ("family", "kind", "economy", "carry", "pressure", "situation")}})
    return out


def digest(rows: list[dict[str, Any]]) -> str:
    text = "".join(f"{r['id']} {r['state_hash']}\n" for r in sorted(rows, key=lambda r: r["id"]))
    return hashlib.sha256(text.encode()).hexdigest()


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    reserved = {tuple(c) for c in S.HELDOUT_ONLY}
    return {"starts": len(rows),
            "family_counts": dict(sorted(Counter(r["family"] for r in rows).items())),
            "carry_counts": dict(sorted(Counter(r["carry"] for r in rows).items())),
            "reserved_combination_starts": sum((r["economy"], r["carry"], r["pressure"]) in reserved for r in rows),
            "shared_combination_starts": sum((r["economy"], r["carry"], r["pressure"]) not in reserved for r in rows),
            "situation_counts": dict(sorted(Counter(r["situation"] for r in rows).items())),
            "pressure_counts": dict(sorted(Counter(r["pressure"] for r in rows).items()))}


def build(out: str | Path, *, check_lock: bool = True, log: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Generate the 48 starts into ``out`` (manifest heldout.json, fixtures/, support/, build_report.json)."""
    t0 = time.time()
    out = Path(out)
    (out / "fixtures").mkdir(parents=True, exist_ok=True)
    S.write_support(out)
    v1 = v1_hashes()
    seen: dict[str, str] = {}
    rejected = {"infeasible": 0, "duplicate_of_v1": 0, "duplicate_within": 0}
    rows, lock_rows = [], []
    for cell in cells():
        for attempt in range(S.MAX_ATTEMPTS):
            st = S.StartSettings(cell["situation"], cell["carry"], cell["economy"], cell["pressure"],
                                 S._cell_seed(cell["corpus_seed"], SPLIT, cell["cell"], attempt))
            try:
                doc = S.generate(st, name=cell["id"])
            except S.StartError:
                rejected["infeasible"] += 1
                continue
            h = S.state_hash_doc(doc, out / "fixtures")
            if h in v1:
                rejected["duplicate_of_v1"] += 1
                continue
            if h in seen:
                rejected["duplicate_within"] += 1
                continue
            break
        else:
            raise S.StartError(f"{cell['id']}: no feasible distinct start after {S.MAX_ATTEMPTS} candidates")
        p = out / "fixtures" / f"{cell['id']}.json"
        S.write_fixture(doc, p)
        if S.state_hash(p) != h:
            raise S.StartError(f"{cell['id']}: state hash changed when the fixture was written")
        seen[h] = cell["id"]
        rows.append({"id": cell["id"], "family": cell["family"], "fixture": f"fixtures/{cell['id']}.json", "state_hash": h})
        lock_rows.append({**cell, "attempt": attempt, "start_seed": st.start_seed, "state_hash": h})
        if log:
            log(f"{cell['id']} {cell['family']:<28} {cell['carry']:<8} {cell['pressure']:<13} {h[:12]}")
    manifest = {"schema": S.MANIFEST_SCHEMA, "split": SPLIT, "starts": rows}
    (out / f"{SPLIT}.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    lock = lock_document(lock_rows)
    (out / "lock.json").write_text(json.dumps(lock, indent=1) + "\n", encoding="utf-8")
    report = {"corpus": "acceptance-v1", "generator": S.GENERATOR, "generator_version": S.GENERATOR_VERSION,
              "source_commit": S._git_commit(), "corpus_seeds": list(ACCEPT_SEEDS), "rules": RULES,
              "rejected_candidates": rejected, "digest": lock["digest"], **summary(lock_rows),
              "runtime_seconds": round(time.time() - t0, 2)}
    (out / "build_report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if check_lock:
        diffs = compare_lock(lock)
        if diffs:
            raise S.StartError("the rebuilt acceptance corpus differs from " + LOCK.name + ": " + "; ".join(diffs[:5]))
    return report


def lock_document(lock_rows: list[dict[str, Any]]) -> dict[str, Any]:
    keys = ("id", "family", "corpus_seed", "cell", "attempt", "start_seed", "state_hash")
    return {"schema": LOCK_SCHEMA, "corpus": "acceptance-v1", "split": SPLIT, "generator_version": S.GENERATOR_VERSION,
            "corpus_seeds": list(ACCEPT_SEEDS), "rules": RULES, "summary": summary(lock_rows),
            "note": "Frozen before any candidate or baseline was scored on these starts.",
            "digest": digest(lock_rows), "starts": [{k: r[k] for k in keys} for r in lock_rows]}


def compare_lock(lock: dict[str, Any]) -> list[str]:
    if not LOCK.exists():
        return [f"{LOCK} is missing"]
    want = json.loads(LOCK.read_text(encoding="utf-8"))
    diffs = []
    if want["digest"] != lock["digest"]:
        diffs.append(f"digest {lock['digest'][:12]} != locked {want['digest'][:12]}")
    for a, b in zip(want["starts"], lock["starts"]):
        if a != b:
            diffs.append(f"{a['id']}: locked {a['state_hash'][:12]}, rebuilt {b['state_hash'][:12]}")
    if len(want["starts"]) != len(lock["starts"]):
        diffs.append(f"{len(want['starts'])} locked starts, {len(lock['starts'])} rebuilt")
    return diffs


def check_against_v1(manifest: str | Path) -> list[str]:
    """Problems if any start in this manifest repeats a v1 state or another start in the manifest."""
    m = S.load_manifest(manifest)
    v1 = v1_hashes()
    seen: dict[str, str] = {}
    problems = []
    for r in m["starts"]:
        if r["state_hash"] in v1:
            problems.append(f"{r['id']}: same game state as v1 {v1[r['state_hash']]}")
        if r["state_hash"] in seen:
            problems.append(f"{r['id']}: same game state as {seen[r['state_hash']]}")
        seen[r["state_hash"]] = r["id"]
    return problems
