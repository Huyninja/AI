"""Train, freeze, and independently evaluate the 4-5 / 5-1 headless coach."""
import argparse
import gzip
import hashlib
import io
import json
import time
from collections import Counter
from pathlib import Path

from . import blind_starts, coach_lab as lab, paired_policy as policy
from .planning_checkpoint import reach
from .two_stage_data import DEV_SEEDS, FRESH_SEEDS, PROTOCOL, ROOT, V1, collect, read, run_jobs, save
from .two_stage_rollout import decision, opening_ref, outcome, paired_checkpoint


SCHEMA = "tft-two-stage/v1"


def source_hash(path):
    return hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def frozen_inputs():
    files = ["paired_policy.py", "planning_checkpoint.py", "two_stage_rollout.py", "two_stage_fit.py",
             "two_stage_data.py", "two_stage_report.py", "two_stage.py"]
    return {"protocol": source_hash(PROTOCOL), "code": {f: source_hash(ROOT / "tft_set19" / f) for f in files},
            "v1": lab.digest(read(V1)), "blind_lock": blind_starts.lock_digest(read(blind_starts.LOCK))}


def verify_development(starts):
    locked = read(ROOT / "starts/frozen_v1.json")["starts"]["development"]
    if [(s.id, s.family, s.state_hash) for s in starts] != [
            (r["id"], r["family"], r["state_hash"]) for r in locked]:
        raise ValueError("expected the ordered 48 locked development starts")


def validate_seal(model, seal):
    if model.get("schema") != SCHEMA or seal.get("model") != lab.digest(model):
        raise ValueError("frozen model digest mismatch")
    if model["inputs"] != frozen_inputs() or model["inputs"] != seal["inputs"]:
        raise ValueError("experiment sources differ from the freeze")


def oof_worker(job):
    from .two_stage_fit import fold
    start, rows, predictions, suffix, path, signature = job
    if path.exists():
        cached = read(path)
        if cached["signature"] == signature:
            return cached["rows"]
    out = []
    for row, opening in zip(rows, predictions):
        seed = row["seed"]
        expected = row["full"][opening]
        check = row["checks"].get(opening)
        extra = check is None
        if extra:
            check = paired_checkpoint(start, seed, opening, row["choices"][opening], expected)
        picked, alive = "continue", expected["alive"]
        if check["status"] == "reached":
            picked = policy.choose(suffix, check["x"], check["outcomes"], "continue")
            alive = check["outcomes"][picked]
        out.append({"start": start.id, "seed": seed, "fold": fold(start.family), "opening": opening,
                    "status": check["status"], "replan": picked, "alive": alive,
                    "opening_alive": expected["alive"], "fixed_alive": row["outcomes"][row["reference"]],
                    "extra_prefix": int(extra), "extra_suffixes": len(check.get("outcomes", {})) if extra else 0})
    save(path, {"signature": signature, "rows": out})
    return out


def train(manifest, work, out, workers):
    from .two_stage_fit import fold, plan_folds
    starts = lab.read_manifest(manifest, "development")
    verify_development(starts)
    rows = collect(starts, work, workers)
    opening, continuation, predictions, outer_suffix, diagnostics = plan_folds(rows)
    inputs = frozen_inputs()
    model = {"schema": SCHEMA, "inputs": inputs, "training": {**lab.identities(starts), "seeds": list(DEV_SEEDS)},
             "opening": opening, "continuation": continuation}
    seal = {"model": lab.digest(model), "inputs": inputs}
    out.mkdir(parents=True, exist_ok=True)
    if (out / "freeze.json").exists() and read(out / "freeze.json") != seal:
        raise ValueError("different model already frozen in output directory; choose a new directory")
    save(out / "model.json", model)
    save(out / "freeze.json", seal)
    jobs = []
    for start in starts:
        batch = [r for r in rows if r["start"] == start.id]
        selected = [predictions[start.id, r["seed"]] for r in batch]
        suffix = outer_suffix[fold(start.family)]
        signature = lab.digest([seal["model"], start.state_hash, selected, suffix])
        jobs.append((start, batch, selected, suffix, work / "oof" / f"{start.id}.json", signature))
    oof = [row for batch in run_jobs(oof_worker, jobs, workers) for row in batch]
    vals = [r["alive"] - r["opening_alive"] for r in oof]
    diagnostics["two_stage_oof"] = {"cases": len(oof), "survived": sum(r["alive"] for r in oof),
        "opening_survived": sum(r["opening_alive"] for r in oof), "fixed_survived": sum(r["fixed_alive"] for r in oof),
        "status": dict(Counter(r["status"] for r in oof)), "changed": sum(r["replan"] != "continue" for r in oof),
        "help": vals.count(1), "harm": vals.count(-1), "tied": vals.count(0),
        "additional_prefixes": sum(r["extra_prefix"] for r in oof),
        "additional_suffix_runs": sum(r["extra_suffixes"] for r in oof)}
    save(out / "development.json", diagnostics)
    save(work / "oof_rows.json", oof)
    print(f"Frozen model {seal['model']}; {len(rows)} development cases.", flush=True)


def fresh_case(start, seed, kind, model, v1):
    lobby, obs = lab.begin(start, seed)
    choices = lab.options(obs)
    ref = opening_ref(choices)
    old = lab.recommend(v1, obs)["plan"]
    opening = policy.choose(model["opening"], policy.features(obs), choices, ref)
    target = choices[opening]
    cp = reach(start.spec, seed, opening, target)
    reached = cp.status == "reached"
    choice, first, original, aliases = "continue", None, None, {}
    if reached:
        choice, controller, first, original, aliases = decision(cp, model["continuation"])
    # Every model decision for this start/seed has now been made.
    full = lab.play_options(start, seed, lobby, obs)
    base = outcome(cp.fork() if reached else cp.branch())
    if base != full[opening]:
        raise ValueError(f"parity failed at {start.id} seed {seed}")
    result = outcome(cp.fork(controller)) if choice != "continue" else base
    arms = {k: full[k if k in choices else k.replace("switch_", "keep_")] for k in lab.PLANS}
    arms.update(fixed=full[ref], v1=full[old], opening=base, two_stage=result)
    return {"start": start.id, "family": start.family, "kind": kind, "seed": seed, "opening": opening,
            "target": target, "v1": old, "reference": ref, "status": cp.status, "reached": reached,
            "stop_stage": cp.stop_stage, "prefix_length": cp.prefix_length, "continuation": choice,
            "changed": choice != "continue", "first_action_changed": first != original, "first_action": first,
            "continue_first_action": original, "aliases": aliases, "arms": arms, "full_opening_rollouts": len(full)}


def fresh_worker(job):
    start, kind, model_path, digest, path = job
    signature = lab.digest([digest, start.state_hash, kind, FRESH_SEEDS])
    if path.exists():
        cached = read(path)
        if cached["signature"] == signature:
            return cached["rows"]
    model, v1 = read(model_path), read(V1)
    if lab.digest(model) != digest:
        raise ValueError("model changed during evaluation")
    rows = [fresh_case(start, seed, kind, model, v1) for seed in FRESH_SEEDS]
    save(path, {"signature": signature, "rows": rows})
    return rows


def write_rows(path, rows):
    # mtime=0 and an empty embedded filename keep the archived export reproducible.
    with path.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
        with io.TextIOWrapper(gz, encoding="utf-8", newline="") as out:
            for row in rows:
                out.write(json.dumps(row, separators=(",", ":")) + "\n")


def evaluate(manifest, work, out, model_path, workers):
    from .two_stage_report import render, summarize
    model = read(model_path)
    seal = read(model_path.with_name("freeze.json"))
    validate_seal(model, seal)
    if manifest.name != "heldout.json" or blind_starts.verify(manifest.parent) != model["inputs"]["blind_lock"]:
        raise ValueError("expected the locked fresh manifest")
    starts = lab.read_manifest(manifest, "heldout")
    lab.check_split(model["training"], starts, FRESH_SEEDS)
    kinds = {r["id"]: r["kind"] for r in read(blind_starts.LOCK)["starts"]["heldout"]}
    jobs = [(s, kinds[s.id], model_path, seal["model"], work / "fresh" / f"{s.id}.json") for s in starts]
    rows = [r for batch in run_jobs(fresh_worker, jobs, workers) for r in batch]
    if len(rows) != 48 * 16:
        raise ValueError("incomplete fresh run")
    report = summarize(rows)
    report["model_digest"] = seal["model"]
    report["rollouts"] = {"full_openings": sum(r["full_opening_rollouts"] for r in rows),
                          "prefixes": len(rows), "unchanged_suffixes": sum(r["reached"] for r in rows),
                          "changed_suffixes": sum(r["changed"] for r in rows)}
    out.mkdir(parents=True, exist_ok=True)
    write_rows(out / "heldout.jsonl.gz", rows)
    save(out / "evaluation.json", report)
    (out / "evaluation.md").write_text(render(report), encoding="utf-8")
    print(f"Scored {len(rows)} paired cases; promote={report['promote']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("train", "evaluate"):
        p = commands.add_parser(name)
        p.add_argument("manifest", type=Path)
        p.add_argument("--out", required=True, type=Path)
        p.add_argument("--work", required=True, type=Path)
        p.add_argument("--workers", type=int, default=1)
        if name == "evaluate":
            p.add_argument("--model", required=True, type=Path)
    args = parser.parse_args()
    started = time.monotonic()
    if args.command == "train":
        train(args.manifest, args.work, args.out, args.workers)
    else:
        evaluate(args.manifest, args.work, args.out, args.model, args.workers)
    print(f"Elapsed {time.monotonic() - started:.1f}s", flush=True)


if __name__ == "__main__":
    main()
