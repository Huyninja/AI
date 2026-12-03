"""An optional PyTorch emulator for a fixed archive of direct fight matchups.

Each input row is an ordered (blue board, red board) pair. The model estimates
blue win, red win and draw conditional on a resolved fight. Candidate ranking
gives both sides equal weight against each opponent and maximizes the minimum
win probability. Only public board feature vectors enter the network.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


CLASSES = ("blue", "red", "draw")
OUTCOMES = (*CLASSES, "unresolved")
MODEL_SCHEMA = "tft-matchup-net/v1"
SCOPE = "Unseen simulation seeds for the same archived boards and profile."


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _json_digest(value):
    return _digest(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def _write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False) as f:
        temporary = Path(f.name)
        try:
            json.dump(value, f, allow_nan=False, indent=2, sort_keys=True)
            f.write("\n")
        except BaseException:
            f.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass
class Matrix:
    archive: list
    profile: dict
    rows: list
    summary: dict


def _read(path, role):
    raw = Path(path).read_bytes()
    doc = json.loads(raw)
    if doc.get("schema") != "tft-matchup-matrix/v1" or not isinstance(doc.get("profile"), dict):
        raise ValueError("expected tft-matchup-matrix/v1 with a profile object")
    allowed = {"train": {"train"}, "validation": {"validation"}, "test": {"test", "blind", "certification"}}
    if "split" in doc and doc["split"] not in allowed[role]:
        raise ValueError(f"{role} cannot consume split {doc['split']!r}")
    start, seeds = doc["seed_start"], doc["seeds"]
    if type(start) is not int or type(seeds) is not int or seeds <= 0:
        raise ValueError("seed_start must be an integer and seeds a positive integer")

    archive = []
    for row in doc["archive"]:
        vector = row["features"]
        if not isinstance(row["id"], str) or not row["id"]:
            raise ValueError("expected a nonempty string board id")
        if not isinstance(vector, list) or not vector or any(
            type(x) not in (int, float) or not math.isfinite(x) for x in vector
        ):
            raise ValueError("board features must be finite numeric vectors")
        archive.append({k: row[k] for k in ("id", "carry", "holder")} | {"features": list(map(float, vector))})
    archive.sort(key=lambda board: board["id"])
    ids = [board["id"] for board in archive]
    if len(ids) < 2 or len(set(ids)) != len(ids) or len({len(b["features"]) for b in archive}) != 1:
        raise ValueError("archive needs distinct board ids with equal-width vectors")
    expected = list(itertools.combinations(ids, 2))
    counts = {}
    for pair in doc["pairs"]:
        a, b = pair["a"], pair["b"]
        for blue, red, side in ((a, b, "ab"), (b, a, "ba")):
            if (blue, red) in counts:
                raise ValueError(f"duplicate matchup {blue}, {red}")
            tally = pair[side]
            if set(tally) != set(OUTCOMES) or any(type(tally[k]) is not int or tally[k] < 0 for k in OUTCOMES):
                raise ValueError("expected nonnegative integer blue/red/draw/unresolved counts")
            if sum(tally.values()) != seeds:
                raise ValueError("side outcome counts must sum to seeds")
            counts[blue, red] = [tally[k] for k in OUTCOMES]
    ordered = [side for a, b in expected for side in ((a, b), (b, a))]
    if counts.keys() != set(ordered):
        raise ValueError("expected every distinct pair in a complete round robin")
    rows = [counts[side] for side in ordered]
    unresolved = sum(row[3] for row in rows)
    total = seeds * len(rows)
    summary = {
        "split": doc.get("split", role), "sha256": _digest(raw), "seed_start": start, "seeds": seeds,
        "archive_sha256": _json_digest(archive), "profile_sha256": _json_digest(doc["profile"]),
        "boards": len(ids), "pairs": len(expected), "fights": total, "resolved": total - unresolved,
        "unresolved": unresolved, "coverage": (total - unresolved) / total,
        "directions_without_resolved_fights": sum(not any(row[:3]) for row in rows),
    }
    return Matrix(archive, doc["profile"], rows, summary)


def _check_splits(first, second):
    for key in ("archive_sha256", "profile_sha256"):
        if first[key] != second[key]:
            raise ValueError(f"split {key} differs from the frozen matrix")
    first_start, second_start = first["seed_start"], second["seed_start"]
    if max(first_start, second_start) < min(first_start + first["seeds"], second_start + second["seeds"]):
        raise ValueError("simulation seed ranges overlap")


def _runtime(device, seed):
    # Required by deterministic CUDA matrix multiplication, before the first CUDA operation.
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    try:
        import torch
    except ImportError as e:
        raise RuntimeError("Install PyTorch in the interpreter running matchup_net.") from e
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but is unavailable in this PyTorch installation.")
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)
    if device == "cuda":
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.cuda.reset_peak_memory_stats()
    return torch, device


def _hardware(torch, device):
    return {
        "device": device, "name": torch.cuda.get_device_name() if device == "cuda" else "CPU",
        "torch": str(torch.__version__), "cuda": torch.version.cuda,
        "cudnn": torch.backends.cudnn.version(), "python": sys.version.split()[0],
        "peak_cuda_allocated_bytes": torch.cuda.max_memory_allocated() if device == "cuda" else 0,
        "deterministic_algorithms": torch.are_deterministic_algorithms_enabled(),
    }


def _network(torch, width, hidden, device):
    nn = torch.nn

    class MatchupNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = nn.Sequential(nn.Linear(width, hidden), nn.Tanh())
            self.head = nn.Sequential(nn.Linear(3 * hidden, hidden), nn.Tanh(), nn.Linear(hidden, len(CLASSES)))

        def forward(self, vectors, sides):
            encoded = self.encoder(vectors)
            blue, red = encoded[sides[:, 0]], encoded[sides[:, 1]]
            return self.head(torch.cat((blue, red, blue * red), dim=1))

    return MatchupNet().to(device)


def _inputs(torch, archive, device, normalization=None):
    vectors = torch.tensor([board["features"] for board in archive], dtype=torch.float64)
    if normalization is None:
        mean = vectors.mean(0)
        scale = vectors.std(0, unbiased=False)
        normalization = {"mean": mean.tolist(), "scale": torch.where(scale > 0, scale, 1.0).tolist()}
    mean, scale = (vectors.new_tensor(normalization[key]) for key in ("mean", "scale"))
    vectors = ((vectors - mean) / scale).to(device=device, dtype=torch.float32)
    pairs = itertools.combinations(range(len(archive)), 2)
    sides = torch.tensor([side for a, b in pairs for side in ((a, b), (b, a))], device=device)
    return vectors, sides, normalization


def _loss(torch, logits, counts):
    return -(counts * torch.log_softmax(logits, dim=-1)).sum() / counts.sum()


def _baselines(rows):
    counts = [sum(r[c] for r in rows) + 0.5 for c in range(len(CLASSES))]
    prior = [n / sum(counts) for n in counts]
    # Each ordered matchup receives three prior pseudo-fights.
    lookup = [[(r[c] + 3 * p) / (sum(r[:3]) + 3) for c, p in enumerate(prior)] for r in rows]
    return {"prior": prior, "lookup": lookup}


def _metrics(rows, distributions):
    resolved = sum(sum(r[:3]) for r in rows)
    if not resolved:
        return {"cross_entropy": None, "brier": None}
    entropy = 0.0
    brier = 0.0
    for row, probs in zip(rows, distributions):
        for c, count in enumerate(row[:3]):
            entropy -= count * math.log(max(probs[c], 1e-300))
            brier += count * sum((p - int(i == c)) ** 2 for i, p in enumerate(probs))
    return {"cross_entropy": entropy / resolved, "brier": brier / resolved}


def _comparisons(matrix, probs, baselines):
    return {
        "model": _metrics(matrix.rows, probs),
        "empirical_prior": _metrics(matrix.rows, [baselines["prior"]] * len(probs)),
        "smoothed_lookup": _metrics(matrix.rows, baselines["lookup"]),
    }


def _ranking(ids, distributions):
    opponents = {candidate: {} for candidate in ids}
    paired = itertools.combinations(ids, 2)
    for i, (a, b) in enumerate(paired):
        ab, ba = distributions[2*i:2*i+2]
        if ab is None or ba is None:
            return None
        opponents[a][b] = (ab[0] + ba[1]) / 2
        opponents[b][a] = (ab[1] + ba[0]) / 2
    rows = []
    for candidate, matches in opponents.items():
        worst = min(matches.values())
        weakest = [other for other, value in matches.items() if math.isclose(value, worst, rel_tol=0, abs_tol=1e-10)]
        rows.append({
            "candidate": candidate, "worst_opponent_win_rate": worst, "weakest_matchups": weakest,
            "mean_win_rate": sum(matches.values()) / len(matches), "opponent_win_rates": matches,
        })
    rows.sort(key=lambda row: (-row["worst_opponent_win_rate"], row["candidate"]))
    best = rows[0]["worst_opponent_win_rate"]
    winners = [r["candidate"] for r in rows if math.isclose(r["worst_opponent_win_rate"], best, rel_tol=0, abs_tol=1e-10)]
    return {"top_candidates": winners, "standings": rows}


def _state(net):
    return {k: v.detach().cpu().tolist() for k, v in net.state_dict().items()}


def _predict(torch, net, vectors, sides):
    with torch.no_grad():
        return net(vectors, sides).double().softmax(1).cpu().tolist()


def train(train_file, validation_file, out, *, device="cuda", seed=19, epochs=200, hidden=16, lr=0.01):
    training = _read(train_file, "train")
    validation = _read(validation_file, "validation")
    _check_splits(training.summary, validation.summary)
    if any(m.summary["resolved"] == 0 for m in (training, validation)):
        raise ValueError("train and validation must each have at least one resolved fight")
    if epochs < 1 or hidden < 1 or not math.isfinite(lr) or lr <= 0:
        raise ValueError("epochs, hidden width and learning rate must be positive")
    out = Path(out)
    if any((out / f).resolve() in (Path(train_file).resolve(), Path(validation_file).resolve())
           for f in ("model.json", "training.json")):
        raise ValueError("model output would overwrite input data")
    torch, device = _runtime(device, seed)
    vectors, sides, norm = _inputs(torch, training.archive, device)
    net = _network(torch, vectors.shape[1], hidden, device)
    initial = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
    initial_digest = _json_digest(_state(net))
    optimizer = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=0.001)
    counts, validation_counts = [
        torch.tensor([row[:3] for row in m.rows], dtype=torch.float32, device=device)
        for m in (training, validation)
    ]
    trace = []
    best_state, best_epoch, best_ce = None, None, math.inf
    with torch.no_grad():
        logits = net(vectors, sides)
        initial_loss = {"train": _loss(torch, logits, counts).item(),
                        "validation": _loss(torch, logits, validation_counts).item()}
    for epoch in range(1, epochs + 1):
        optimizer.zero_grad()
        _loss(torch, net(vectors, sides), counts).backward()
        optimizer.step()
        with torch.no_grad():
            logits = net(vectors, sides)
            train_ce = _loss(torch, logits, counts).item()
            validation_ce = _loss(torch, logits, validation_counts).item()
        if not math.isfinite(train_ce) or not math.isfinite(validation_ce):
            raise ValueError("non-finite loss, check training inputs")
        trace.append({"epoch": epoch, "train": train_ce, "validation": validation_ce})
        if validation_ce < best_ce:
            best_epoch, best_ce = epoch, validation_ce
            best_state = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
    net.load_state_dict(best_state)
    state = _state(net)
    delta = torch.cat([(best_state[k] - v).flatten().double() for k, v in initial.items()])
    proof = {
        "initial_sha256": initial_digest, "selected_sha256": _json_digest(state),
        "changed_scalars": int(delta.count_nonzero()), "total_scalars": delta.numel(),
        "l2_delta": delta.norm().item(), "max_abs_delta": delta.abs().max().item(),
    }
    baselines = _baselines(training.rows)
    probs = _predict(torch, net, vectors, sides)
    splits = {"train": training.summary, "validation": validation.summary}
    config = {
        "input_width": vectors.shape[1], "hidden": hidden, "seed": seed, "epochs": epochs, "lr": lr,
        "optimizer": "AdamW", "weight_decay": 0.001, "classes": list(CLASSES), "normalization": norm,
        "checkpoint_rule": "Minimum validation cross entropy after optimizer steps. Earliest epoch breaks ties.",
        "ranking_rule": "Maximize the minimum resolved win rate, equally weighting sides. Draws count as zero wins.",
    }
    artifact = {"schema": MODEL_SCHEMA, "scope": SCOPE, "config": config, "state": state, "splits": splits,
                "archive": training.archive, "profile": training.profile,
                "selected_epoch": best_epoch, "state_sha256": proof["selected_sha256"], "baselines": baselines}
    _write(out / "model.json", artifact)
    report = {
        "schema": "tft-matchup-net-training/v1", "scope": SCOPE, "config": config, "splits": splits,
        "hardware": _hardware(torch, device), "model_sha256": _digest((out / "model.json").read_bytes()),
        "parameter_change": proof, "selected_epoch": best_epoch, "initial_cross_entropy": initial_loss,
        "epoch_cross_entropy": trace, "train_metrics": _comparisons(training, probs, baselines),
        "validation_metrics": _comparisons(validation, probs, baselines),
        "predicted": _ranking([board["id"] for board in training.archive], probs),
        "ranking_complete_coverage": all(s["unresolved"] == 0 for s in splits.values()),
    }
    _write(out / "training.json", report)
    return report


def score(model_dir, test_file, out, *, device="auto"):
    model_file = Path(model_dir) / "model.json"
    if Path(out).resolve() in (model_file.resolve(), (model_file.parent / "training.json").resolve(),
                              Path(test_file).resolve()):
        raise ValueError("score output would overwrite an input or frozen training artifact")
    raw = model_file.read_bytes()
    model = json.loads(raw)
    if model.get("schema") != MODEL_SCHEMA or _json_digest(model["state"]) != model["state_sha256"]:
        raise ValueError("invalid matchup checkpoint or state digest")
    test = _read(test_file, "test")
    for split in model["splits"].values():
        _check_splits(split, test.summary)
    cfg = model["config"]
    torch, device = _runtime(device, cfg["seed"])
    vectors, sides, _ = _inputs(torch, test.archive, device, cfg["normalization"])
    net = _network(torch, cfg["input_width"], cfg["hidden"], device)
    net.load_state_dict({k: torch.tensor(v) for k, v in model["state"].items()})
    net.eval()
    probs = _predict(torch, net, vectors, sides)
    ids = [board["id"] for board in test.archive]
    predicted = _ranking(ids, probs)
    direct_probs = [[n / sum(row[:3]) for n in row[:3]] if any(row[:3]) else None for row in test.rows]
    observed = _ranking(ids, direct_probs)
    splits = {**model["splits"], "test": test.summary}
    complete = all(s["unresolved"] == 0 for s in splits.values())
    agreement = None
    if observed is not None and complete:
        pred, obs = set(predicted["top_candidates"]), set(observed["top_candidates"])
        agreement = {"same_top_set": pred == obs, "any_shared_top": bool(pred & obs),
                     "shared_candidates": sorted(pred & obs)}
    report = {
        "schema": "tft-matchup-net-score/v1", "scope": SCOPE, "splits": splits, "model_sha256": _digest(raw),
        "seed": cfg["seed"], "selected_epoch": model["selected_epoch"], "hardware": _hardware(torch, device),
        "classes": list(CLASSES), "metrics": _comparisons(test, probs, model["baselines"]),
        "predicted": predicted, "direct": observed, "ranking_complete_coverage": complete,
        "agreement": agreement, "ranking_rule": cfg["ranking_rule"],
        "directions": [
            {"blue": ids[a], "red": ids[b], "probabilities": dict(zip(CLASSES, p)), "counts": dict(zip(OUTCOMES, r))}
            for (a, b), p, r in zip(sides.cpu().tolist(), probs, test.rows)
        ],
    }
    _write(out, report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    fit = subs.add_parser("train")
    fit.add_argument("--train", required=True)
    fit.add_argument("--validation", required=True)
    fit.add_argument("--seed", type=int, default=19)
    fit.add_argument("--epochs", type=int, default=200)
    fit.add_argument("--hidden", type=int, default=16)
    fit.add_argument("--lr", type=float, default=0.01)
    evaluate = subs.add_parser("score")
    evaluate.add_argument("--model", required=True)
    evaluate.add_argument("--test", required=True)
    for sub, default_device in ((fit, "cuda"), (evaluate, "auto")):
        sub.add_argument("--out", required=True)
        sub.add_argument("--device", choices=("auto", "cpu", "cuda"), default=default_device)
    args = parser.parse_args(argv)
    if args.command == "train":
        r = train(args.train, args.validation, args.out, device=args.device, seed=args.seed,
                  epochs=args.epochs, hidden=args.hidden, lr=args.lr)
        print(json.dumps({"selected_epoch": r["selected_epoch"], "validation": r["validation_metrics"],
                          "parameter_change": r["parameter_change"], "hardware": r["hardware"]}))
    else:
        r = score(args.model, args.test, args.out, device=args.device)
        print(json.dumps({"metrics": r["metrics"], "top_candidates": r["predicted"]["top_candidates"],
                          "ranking_complete_coverage": r["ranking_complete_coverage"], "agreement": r["agreement"]}))


if __name__ == "__main__":
    main()
