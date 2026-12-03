"""Materialize the preregistered held-out openings without running any games."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import starts
from .lobby import LobbyError


CORPUS_SEEDS = (31901, 31902)
LOCK = starts.ROOT / "starts" / "blind_v2.lock.json"
AXES = ("situation", "carry", "economy", "pressure")


def _read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def _json_bytes(doc: dict) -> bytes:
    # Force LF on Windows as well, including the final newline.
    return (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def lock_digest(doc: dict) -> str:
    return hashlib.sha256(_json_bytes(doc)).hexdigest()


def _v1_index(fixtures: Path) -> tuple[set[str], set[str]]:
    """Resolve every v1 state against this build's support files and check the published hash."""
    frozen = _read(starts.FROZEN)["starts"]
    if (len(frozen["development"]), len(frozen["heldout"])) != (48, 24):
        raise starts.StartError("the v1 reference must contain 48 development and 24 held-out starts")
    ids, hashes = set(), set()
    for split in starts.SPLITS:
        for row in frozen[split]:
            sid = row["id"]
            settings = starts.StartSettings(**{k: row[k] for k in (*AXES, "start_seed")})
            digest = starts.state_hash_doc(starts.generate(settings, name=sid), fixtures)
            if digest != row["state_hash"] or digest in hashes or sid in ids:
                raise starts.StartError(f"{sid}: v1 reference hash mismatch or duplicate")
            ids.add(sid)
            hashes.add(digest)
    return ids, hashes


def _generate_cell(fixtures: Path, cell: dict, seed: int, index: int, sid: str,
                   known_hashes: set[str], rejected: dict) -> dict:
    axes = {key: cell[key] for key in AXES}
    path = fixtures / f"{sid}.json"
    for attempt in range(starts.MAX_ATTEMPTS):
        start_seed = starts._cell_seed(seed, "heldout", index, attempt)
        try:
            doc = starts.generate(starts.StartSettings(**axes, start_seed=start_seed), name=sid)
            digest = starts.state_hash_doc(doc, fixtures)
            if digest in known_hashes:
                rejected["duplicate_state"] += 1
                continue
            starts.write_fixture(doc, path)
        except (starts.StartError, LobbyError):
            rejected["infeasible"] += 1
            continue
        if starts.state_hash(path) != digest:
            raise starts.StartError(f"{sid}: resolved state changed when the fixture was written")
        return {"id": sid, "family": cell["family"], "kind": cell["kind"], **axes,
                "corpus_seed": seed, "source_cell": index + 1, "start_seed": start_seed,
                "attempt": attempt, "state_hash": digest}
    raise starts.StartError(f"{sid}: no feasible distinct start after {starts.MAX_ATTEMPTS} attempts")


def _manifest(lock: dict) -> dict:
    entries = [{"id": row["id"], "family": row["family"], "fixture": f"fixtures/{row['id']}.json",
                "state_hash": row["state_hash"]} for row in lock["starts"]["heldout"]]
    return {"schema": starts.MANIFEST_SCHEMA, "split": "heldout", "starts": entries}


def _build(directory: Path) -> dict:
    fixtures = directory / "fixtures"
    fixtures.mkdir(parents=True)
    starts.write_support(directory)
    ids, hashes = _v1_index(fixtures)
    rejected = {"duplicate_state": 0, "infeasible": 0}
    rows = []
    for seed in CORPUS_SEEDS:
        for index, cell in enumerate(starts.allocation(seed)["heldout"]):
            sid = f"blind-{seed}-{index + 1:03d}"
            if sid in ids:
                raise starts.StartError(f"{sid}: ID already in use")
            row = _generate_cell(fixtures, cell, seed, index, sid, hashes, rejected)
            ids.add(sid)
            hashes.add(row["state_hash"])
            rows.append(row)
    lock = {"schema": "tft-coach-blind-lock/v1", "generator_version": starts.GENERATOR_VERSION,
            "corpus_seeds": list(CORPUS_SEEDS), "v1_reference_count": 72,
            "rejected_candidates": rejected, "starts": {"heldout": rows}}
    (directory / "heldout.json").write_bytes(_json_bytes(_manifest(lock)))
    (directory / "lock.json").write_bytes(_json_bytes(lock))
    return lock


def verify(directory: Path) -> str:
    """Check the published lock, exact manifest and all fixtures in a possibly relocated corpus."""
    expected = _read(LOCK)
    if _read(directory / "lock.json") != expected:
        raise starts.StartError("blind corpus differs from the published lock")
    manifest = directory / "heldout.json"
    if _read(manifest) != _manifest(expected):
        raise starts.StartError("blind manifest differs from the published lock")
    starts.validate_manifests([manifest])
    return lock_digest(expected)


def materialize(out: Path) -> str:
    """Publish a validated build atomically, or revalidate an existing build."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and any(out.iterdir()):
        return verify(out)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "corpus"
        _build(stage)
        digest = verify(stage)
        # An existing empty output directory is a supported destination on Windows.
        if out.is_dir() and not any(out.iterdir()):
            out.rmdir()
        try:
            stage.rename(out)
        except OSError:
            if not out.is_dir():
                raise
            # A concurrent materializer may already have published the same build.
            return verify(out)
    return digest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="blind corpus directory")
    args = parser.parse_args(argv)
    try:
        digest = materialize(args.out)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"{args.out / 'heldout.json'}\nlock SHA-256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
