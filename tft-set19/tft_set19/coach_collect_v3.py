"""Labeled CPU rollouts for the v3 coach data: per-start shards, a checked manifest, deterministic order.

For each start and gameplay seed:

1. **Opening row (4-5).** Every canonical opening action is played to the end from the identical start and
   seed; its label is whether the coach reached 6-1 alive or won earlier.
2. **5-1 rows.** Two openings produce checkpoints: the fixed reference opening and one deterministic
   rotating alternative (``others[seed_index % len(others)]`` over the remaining canonical openings in
   action order). Each reached checkpoint is forked once per canonical 5-1 action. The ``continue`` fork
   must reproduce the uninterrupted opening game exactly (actions, ledger, final state); otherwise the
   case fails.
3. **Episodes.** One row per opening trajectory that produced a checkpoint attempt: reached, or the coach
   was eliminated / the lobby finished before 5-1. Early exits are counted once there and have no 5-1 row.

A shard is one start: ``shards/<split>/<start>.json.gz`` with its signature (schema hash, profile, source
hashes, start hash, seeds). A shard whose signature differs, or a temporary file left by an interrupted
run, is ignored and rebuilt. The manifest lists only complete shards with their SHA-256 and row counts.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import inspect
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from . import coach_data_v3 as D
from . import coach_lab as lab
from .lobby import Lobby, LobbySpec, load_lobby, norm_result
from .planning_checkpoint import reach
from .two_stage_rollout import outcome

SHARD_SCHEMA = "tft-coach-data-shard/v3"
MANIFEST_SCHEMA = "tft-coach-data-manifest/v3"


def _alive(lobby: Lobby) -> int:
    return outcome(lobby)["alive"]


def _equips(lobby: Lobby, upto: int | None = None) -> list[dict[str, Any]]:
    c = lobby.spec.coach_seat
    return [{"index": i, "stage": a["stage"], "champion": a.get("champion"), "star": a.get("star"),
             "auto": bool(a.get("auto"))}
            for i, a in enumerate(lobby.actions[:upto]) if a["seat"] == c and a["type"] == "equip"]


def _same_game(a: Lobby, b: Lobby) -> bool:
    return a.actions == b.actions and norm_result(a) == norm_result(b)


def collect_case(start: dict[str, Any], spec: LobbySpec, seed: int, seed_index: int) -> dict[str, Any]:
    """Rows, provenance and episodes for one start and gameplay seed."""
    sid = start["id"]
    base_prov = {"start": sid, "family": start["family"], "split": start["split"], "seed": seed,
                 "profile": start.get("profile", "parent"), "state_hash": start["state_hash"],
                 "exposure": start.get("exposure", "none")}
    lobby = Lobby(spec, seed)
    seat = lobby.advance()
    if seat is None:
        raise ValueError(f"{sid} seed {seed}: the coach never acts")
    obs = lobby.observation(seat)
    a45 = D.arms(D.OPENING_STAGE, obs)
    enc = D.encode(D.OPENING_STAGE, obs)
    equipped_45 = _equips(lobby)
    games: dict[str, Lobby] = {}
    for k, (label, sim) in enumerate(a45["canonical"].items()):
        trial = lobby if k == 0 else Lobby(spec, seed)
        if k and (trial.advance() != seat or trial.observation(seat) != obs):
            raise RuntimeError(f"{sid} seed {seed}: paired openings diverged")
        games[label] = trial.run(lab.controller(sim["plan"], sim["target"]))
    labels = {label: _alive(g) for label, g in games.items()}
    rows = [{"stage": D.OPENING_STAGE, **enc,
             "alive": [labels.get(a) for a in D.ACTIONS[D.OPENING_STAGE]]}]
    prov = [{"row_id": f"{sid}|{seed}|4-5", **base_prov, "stage": D.OPENING_STAGE, "history": None,
             "alias_of": a45["alias_of"], "illegal": a45["illegal"], "arms": a45["canonical"],
             "equipped": equipped_45}]
    # 5-1 checkpoints: the reference opening plus one rotating alternative.
    ref = a45["reference"]
    others = [a for a in D.ACTIONS[D.OPENING_STAGE] if a in a45["canonical"] and a != ref]
    mix = [ref] + ([others[seed_index % len(others)]] if others else [])
    episodes = []
    for plan in mix:
        target = a45["canonical"][plan]["target"]
        cp = reach(spec, seed, plan, target)
        ep = {"start": sid, "family": start["family"], "split": start["split"], "seed": seed, "opening": plan,
              "target": target, "role": "reference" if plan == ref else "rotating", "status": cp.status,
              "stop_stage": cp.stop_stage, "placement": cp.placement, "prefix_length": cp.prefix_length,
              "alive": labels[plan]}
        episodes.append(ep)
        if cp.status != "reached":
            if outcome(cp.branch()) != outcome(games[plan]):
                raise ValueError(f"{sid} seed {seed} {plan}: terminal outcome differs from the full game")
            continue
        view = cp.observation
        hist = (plan, target)
        a51 = D.arms(D.REPLAN_STAGE, view, hist)
        enc51 = D.encode(D.REPLAN_STAGE, view, hist)
        out = {}
        for label, sim in a51["canonical"].items():
            fork = cp.fork(lab.controller(sim["plan"], sim["target"]))
            if label == "continue" and not _same_game(fork, games[plan]):
                raise ValueError(f"{sid} seed {seed} {plan}: continuing differs from the uninterrupted opening")
            out[label] = _alive(fork)
        rows.append({"stage": D.REPLAN_STAGE, **enc51, "alive": [out.get(a) for a in D.ACTIONS[D.REPLAN_STAGE]]})
        prov.append({"row_id": f"{sid}|{seed}|5-1|{plan}", **base_prov, "stage": D.REPLAN_STAGE,
                     "history": list(hist), "alias_of": a51["alias_of"], "illegal": a51["illegal"],
                     "arms": a51["canonical"], "prefix_length": cp.prefix_length,
                     "equipped": _equips(games[plan], cp.prefix_length)})
        ep["rows"] = 1
    return {"rows": rows, "provenance": prov, "episodes": episodes}


# ---------------------------------------------------------------------------
# Shards and manifest
# ---------------------------------------------------------------------------

def source_hashes() -> dict[str, str]:
    from . import (coach_lab, lobby, opponent_policies, paired_policy, planning_checkpoint, two_stage_rollout)
    from .combat import sim, board
    mods = (D, coach_lab, lobby, opponent_policies, paired_policy, planning_checkpoint, two_stage_rollout, sim, board)
    return {Path(inspect.getfile(m)).name: hashlib.sha256(Path(inspect.getfile(m)).read_bytes()).hexdigest()
            for m in mods} | {"coach_collect_v3.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


def _gz(value: Any) -> bytes:
    raw = D.canonical_json(value) + b"\n"
    return gzip.compress(raw, compresslevel=9, mtime=0)


def shard_signature(start: dict[str, Any], seeds: list[int]) -> str:
    return hashlib.sha256(D.canonical_json({"schema": D.schema_hash(), "sources": source_hashes(),
                                            "start": {k: start[k] for k in sorted(start) if k != "fixture"},
                                            "seeds": seeds})).hexdigest()


def read_shard(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(gzip.decompress(path.read_bytes()))
    except (OSError, ValueError, EOFError):
        return None


def shard_job(job: tuple) -> dict[str, Any]:
    start, fixture, seeds, path, signature = job
    path = Path(path)
    if path.exists():
        cached = read_shard(path)
        if cached and cached.get("signature") == signature and cached.get("complete"):
            return {"start": start["id"], "cached": True, "seconds": 0.0}
    t0 = time.time()
    spec = load_lobby(fixture)
    rows, prov, eps = [], [], []
    for i, seed in enumerate(seeds):
        r = collect_case(start, spec, seed, i)
        rows += r["rows"]
        prov += r["provenance"]
        eps += r["episodes"]
    doc = {"schema": SHARD_SCHEMA, "signature": signature, "start": start["id"], "split": start["split"],
           "seeds": seeds, "rows": rows, "provenance": prov, "episodes": eps, "complete": True}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(_gz(doc))
    tmp.replace(path)
    return {"start": start["id"], "cached": False, "seconds": round(time.time() - t0, 2)}


def collect(starts: list[dict[str, Any]], seeds: list[int], out: Path, *, workers: int = 1,
            log=print) -> dict[str, Any]:
    """Collect every start (restartable) and write ``out/manifest.json``."""
    out = Path(out)
    jobs = []
    for s in starts:
        sig = shard_signature(s, seeds)
        jobs.append((s, s["fixture"], seeds, str(out / "shards" / s["split"] / f"{s['id']}.json.gz"), sig))
    t0 = time.time()
    done = []
    if workers <= 1:
        it = map(shard_job, jobs)
        for r in it:
            done.append(r)
            if log:
                log(f"{r['start']} {'cached' if r['cached'] else str(r['seconds']) + ' s'}")
    else:
        with ProcessPoolExecutor(workers) as pool:
            for r in pool.map(shard_job, jobs):
                done.append(r)
                if log:
                    log(f"{r['start']} {'cached' if r['cached'] else str(r['seconds']) + ' s'}")
    return write_manifest(out, starts, seeds, wall_seconds=round(time.time() - t0, 1),
                          cpu_seconds=round(sum(r["seconds"] for r in done), 1))


def write_manifest(out: Path, starts: list[dict[str, Any]], seeds: list[int], **timing: Any) -> dict[str, Any]:
    shards, totals = [], {"rows": 0, "rows_4_5": 0, "rows_5_1": 0, "episodes": 0}
    for s in starts:
        path = out / "shards" / s["split"] / f"{s['id']}.json.gz"
        doc = read_shard(path)
        if not doc or not doc.get("complete") or doc.get("signature") != shard_signature(s, seeds):
            continue
        n45 = sum(r["stage"] == D.OPENING_STAGE for r in doc["rows"])
        entry = {"start": s["id"], "split": s["split"], "path": path.relative_to(out).as_posix(),
                 "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "rows": len(doc["rows"]),
                 "rows_4_5": n45, "rows_5_1": len(doc["rows"]) - n45, "episodes": len(doc["episodes"])}
        shards.append(entry)
        for k in totals:
            totals[k] += entry[k]
    splits = sorted({s["split"] for s in starts})
    manifest = {"schema": MANIFEST_SCHEMA, "data_schema": D.SCHEMA_ID, "schema_sha256": D.schema_hash(),
                "profiles": sorted({s.get("profile", "parent") for s in starts}), "splits": splits,
                "seeds": seeds, "starts_expected": len(starts), "shards_complete": len(shards),
                "missing": sorted({s["id"] for s in starts} - {e["start"] for e in shards}),
                "totals": totals, "sources": source_hashes(), "shards": shards, **({"timing": timing} if timing else {})}
    manifest["digest"] = hashlib.sha256(D.canonical_json({k: v for k, v in manifest.items() if k != "timing"})).hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest


def iter_rows(out: Path, split: str | None = None):
    """Rows and their provenance from a manifest's complete shards, in manifest order (checksums checked)."""
    out = Path(out)
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    for e in m["shards"]:
        if split and e["split"] != split:
            continue
        data = (out / e["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != e["sha256"]:
            raise ValueError(f"{e['path']}: checksum mismatch")
        doc = json.loads(gzip.decompress(data))
        yield from zip(doc["rows"], doc["provenance"])


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

DATA_DIR = Path(__file__).resolve().parent.parent / "coach_data_v3"
SAMPLE = [("dev-020", "starts/examples/fixtures/dev-020.json"), ("dev-026", "starts/examples/fixtures/dev-026.json")]


def write_schema(path: Path = DATA_DIR / "schema.json") -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = D.schema()
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return D.schema_hash(doc)


def sample(out: Path) -> dict[str, Any]:
    """A tiny shard from two checked-in example fixtures (parent rules): both stages, an illegal switch,
    legal aliases. For interface checks only; not training data."""
    from . import starts as S
    root = Path(__file__).resolve().parent.parent
    starts = [{"id": sid, "family": "example", "split": "sample", "profile": "parent", "exposure": "none",
               "state_hash": S.state_hash(root / rel), "fixture": str(root / rel)} for sid, rel in SAMPLE]
    return collect(starts, [0, 1], out, workers=1, log=None)


LABELED_SPLITS = ("train", "validation")


def split_starts(corpus: Path, split: str) -> tuple[list[dict[str, Any]], list[int]]:
    """Start records and gameplay seeds for a labeled split of a materialized v3 corpus (checked against the
    published lock). The blind split is inputs only and is refused."""
    from . import starts_v3
    if split not in LABELED_SPLITS:
        raise ValueError(f"only {' and '.join(LABELED_SPLITS)} are collected; the blind split is inputs only")
    starts_v3.verify(corpus)
    lock = json.loads((Path(corpus) / "lock.json").read_text(encoding="utf-8"))
    return starts_v3.collector_starts(corpus, split), list(lock["splits"][split]["gameplay_seeds"])


def report(out: Path) -> dict[str, Any]:
    """Coverage of a collected split: starts, checkpoints, distinct inputs, item exposure, masks, label spread."""
    out = Path(out)
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    names = [f["name"] for f in D.feature_names()]
    eq = names.index("item.equipped")
    starts, vectors = set(), set()
    n = {D.OPENING_STAGE: 0, D.REPLAN_STAGE: 0}
    belt = {D.OPENING_STAGE: 0, D.REPLAN_STAGE: 0}
    masked = {D.OPENING_STAGE: 0, D.REPLAN_STAGE: 0}
    aliased = {D.OPENING_STAGE: 0, D.REPLAN_STAGE: 0}
    illegal = {D.OPENING_STAGE: 0, D.REPLAN_STAGE: 0}
    disagree = {D.OPENING_STAGE: 0, D.REPLAN_STAGE: 0}
    single = {D.OPENING_STAGE: 0, D.REPLAN_STAGE: 0}
    by_exposure: dict[str, dict[str, int]] = {}
    for row, prov in iter_rows(out):
        st = row["stage"]
        n[st] += 1
        starts.add(prov["start"])
        vectors.add((st, tuple(row["x"]), tuple(row["mask"])))
        belt[st] += int(row["x"][eq] == 1)
        masked[st] += int(0 in row["mask"])
        aliased[st] += int(bool(prov["alias_of"]))
        illegal[st] += int(bool(prov["illegal"]))
        labels = {v for v in row["alive"] if v is not None}
        disagree[st] += int(len(labels) > 1)
        single[st] += int(sum(row["mask"]) == 1)
        e = by_exposure.setdefault(f"{prov['exposure']} {st}", {"rows": 0, "belt_equipped": 0})
        e["rows"] += 1
        e["belt_equipped"] += int(row["x"][eq] == 1)
    eps = {"reached": 0, "early_exit": 0}
    for e in m["shards"]:
        doc = read_shard(out / e["path"])
        for ep in doc["episodes"]:
            eps["reached" if ep["status"] == "reached" else "early_exit"] += 1
    t = m.get("timing") or {}
    cases = m["starts_expected"] * len(m["seeds"])
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    return {
        "splits": m["splits"], "digest": m["digest"], "shards_complete": m["shards_complete"],
        "missing": len(m["missing"]), "distinct_starts": len(starts), "seeds": len(m["seeds"]), "cases": cases,
        "rows": n, "checkpoint_attempts": eps, "distinct_visible_vectors": len(vectors),
        "belt_equipped_at_decision_pct": {k: pct(belt[k], n[k]) for k in n},
        "rows_with_a_masked_action": masked, "rows_with_an_alias": aliased, "rows_with_an_illegal_action": illegal,
        "rows_with_one_canonical_action": single,
        "rows_where_canonical_actions_disagree_on_survival": {k: [disagree[k], pct(disagree[k], n[k])] for k in n},
        "by_exposure": dict(sorted(by_exposure.items())),
        "timing": t, "cases_per_cpu_second": round(cases / t["cpu_seconds"], 2) if t.get("cpu_seconds") else None,
        "cases_per_wall_second": round(cases / t["wall_seconds"], 2) if t.get("wall_seconds") else None,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.coach_collect_v3", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("schema", help="write coach_data_v3/schema.json and print its hash")
    s = sub.add_parser("sample", help="write the tiny example shard")
    s.add_argument("--out", type=Path, default=DATA_DIR / "sample")
    c = sub.add_parser("collect", help="label one split of a materialized v3 corpus (restartable)")
    c.add_argument("--corpus", type=Path, required=True, help="directory made by python -m tft_set19.starts_v3 --out")
    c.add_argument("--split", choices=LABELED_SPLITS, required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    c.add_argument("--limit", type=int, help="first N starts only (smoke runs)")
    c.add_argument("--quiet", action="store_true")
    r = sub.add_parser("report", help="coverage summary of a collected split")
    r.add_argument("out", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "schema":
        print(write_schema())
    elif args.cmd == "sample":
        m = sample(args.out)
        print(f"{m['totals']} manifest digest {m['digest']}")
    elif args.cmd == "collect":
        starts, seeds = split_starts(args.corpus, args.split)
        m = collect(starts[:args.limit] if args.limit else starts, seeds, args.out, workers=args.workers,
                    log=None if args.quiet else print)
        print(f"{m['shards_complete']}/{m['starts_expected']} shards, {m['totals']}, missing {len(m['missing'])}; "
              f"manifest digest {m['digest']}")
    elif args.cmd == "report":
        print(json.dumps(report(args.out), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
