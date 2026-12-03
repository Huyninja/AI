"""Seed-stable, restartable collection for the two-stage coach experiment."""
import argparse
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import coach_lab as lab
from .two_stage_rollout import training_case


ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "examples/coach_lab/frozen_v1/model.json"
PROTOCOL = ROOT / "research/TWO_STAGE_PROTOCOL.md"
DEV_SEEDS = tuple(range(34000, 34016))
FRESH_SEEDS = tuple(range(54000, 54016))


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_jobs(worker, jobs, workers):
    if workers < 1:
        raise ValueError("workers must be positive")
    if workers == 1:
        for job in jobs:
            yield worker(job)
    else:
        with ProcessPoolExecutor(workers) as pool:
            yield from pool.map(worker, jobs)


def development_worker(job):
    start, path, signature = job
    if path.exists():
        cached = read(path)
        if cached["signature"] == signature:
            return cached["rows"]
    model = read(V1)
    rows = [training_case(start, seed, model) for seed in DEV_SEEDS]
    save(path, {"signature": signature, "rows": rows})
    return rows


def collect(starts, work, workers):
    import inspect
    from . import planning_checkpoint, two_stage_rollout, paired_policy
    code = [sha(PROTOCOL), sha(V1)] + [sha(inspect.getfile(m)) for m in
                                      (two_stage_rollout, paired_policy, planning_checkpoint)]
    jobs = [(s, work / "development" / f"{s.id}.json",
             lab.digest([s.state_hash, lab.fingerprint(s.spec), DEV_SEEDS, code])) for s in starts]
    rows = []
    for batch in run_jobs(development_worker, jobs, workers):
        rows.extend(batch)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    starts = lab.read_manifest(args.manifest, "development")
    rows = collect(starts, args.work, args.workers)
    print(f"Collected {len(rows)} development cases.")


if __name__ == "__main__":
    main()
