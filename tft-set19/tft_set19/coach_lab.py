"""Train and evaluate an offline 4-5 carry and spending-plan selector."""

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from .lobby import COACH_PLANS, COMBAT_ROSTER, Lobby, LobbySpec, load_lobby
from .opponent_policies import make_policy
from .starts import state_hash


CARRIES = tuple(c for c, role in COMBAT_ROSTER.items() if role["role"] == "carry")
TIMINGS = {"free": None, "now": "4-5", "later": "5-1"}
PLANS = tuple(f"{route}_{timing}" for route in ("keep", "switch") for timing in TIMINGS)
MODEL_SCHEMA = "tft-opening-coach/v1"


def targets(obs):
    """Resolve a plan's targets once, using the acting player's opening view."""
    fielded = [u["champion"] for u in obs["board"] if u["champion"] in CARRIES]
    available = {a["champion"] for a in obs["legal_actions"]
                 if a["type"] in ("field", "buy") and a["champion"] in CARRIES}
    copies = obs["owned_copies"]
    ordered = sorted(available, key=lambda c: (-copies.get(c, 0), c))
    keep = fielded[0] if fielded else next(iter(ordered), CARRIES[0])
    alternate = next((c for c in ordered if c != keep), None) if fielded else None
    return keep, alternate


def features(obs):
    """Fixed scales put HP, gold, level and copy counts on comparable distances."""
    keep, alt = targets(obs)
    vector = [obs["hp"] / 100, obs["gold"] / 50, obs["level"] / 10,
              obs["xp"] / max(1, obs["xp_to_next"] or 1), obs["bench_free"] / 9,
              obs["streak"]["length"] / 6, int(obs["streak"]["type"] == "win")]
    for cid in CARRIES:
        vector.extend([int(cid == keep), int(cid == alt), obs["owned_copies"].get(cid, 0) / 3,
                       sum(slot.get("buyable", False) and slot["champion"] == cid for slot in obs["shop_slots"]),
                       max((u["star"] for u in obs["board"] if u["champion"] == cid), default=0) / 3])
    vector.append(max((u["star"] for u in obs["board"] if u["champion"] not in CARRIES), default=0) / 3)
    return tuple(vector)


def options(obs):
    keep, alternate = targets(obs)
    return {name: (alternate if name.startswith("switch_") else keep) for name in PLANS
            if alternate is not None or name.startswith("keep_")}


def controller(plan, target):
    """Keep the chosen carry on the board; delegate ordinary purchases, XP, and rolls."""
    stage = TIMINGS[plan.split("_")[1]]
    policy = make_policy(replace(COACH_PLANS["ahri_roll_4_5"], targets=(target,), roll_from=stage, roll_until=stage))

    def act(obs):
        legal = []
        for action in obs["legal_actions"]:
            if action["type"] == "field" and action["champion"] in CARRIES:
                if action["champion"] != target:
                    continue
                replaced = action["replaces"]
                if replaced is None or replaced["champion"] != target or action["star"] > replaced["star"]:
                    return action
            legal.append(action)
        return policy({**obs, "legal_actions": legal})
    return act


@dataclass
class Start:
    id: str
    family: str
    state_hash: str
    spec: LobbySpec


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def fingerprint(spec):
    """Independent duplicate check using resolved inputs; omits labels, paths and fixture IDs."""
    seats = []
    for seat, cp in zip(spec.seats, spec.cps):
        seats.append([seat.policy, seat.hp, seat.streak, seat.shop, cp.level0, cp.gold0, cp.xp0,
                      cp.bench_free0, sorted(cp.units0)])
    outcomes = {k: {field: v for field, v in row.items() if field != "provenance"}
                for k, row in spec.scenario_outcomes.items()}
    return digest([spec.coach_seat, seats, spec.timing_profile, spec.field_mode, spec.rules, outcomes,
                   [asdict(r) for r in spec.calendar], spec.cutoff])


def require_coach_horizon(spec):
    if spec.rounds[0] != "4-5" or spec.cutoff != "6-1" or spec.field_mode != "fielded":
        raise ValueError("coach lab expects a fielded 4-5 to 6-1 lobby")


def read_manifest(path, split):
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("schema") != "tft-coach-starts/v1" or doc.get("split") != split or not doc.get("starts"):
        raise ValueError(f"expected a nonempty {split} manifest")
    starts = []
    for row in doc["starts"]:
        fixture = Path(row["fixture"])
        if fixture.is_absolute() or not re.fullmatch(r"[0-9a-f]{64}", row["state_hash"]):
            raise ValueError("expected a relative fixture path and a lowercase SHA-256 state hash")
        fixture_path = path.parent / fixture
        spec = load_lobby(fixture_path)
        require_coach_horizon(spec)
        # The original four pilot fixtures used the resolved-input fingerprint.
        if row["state_hash"] != state_hash(fixture_path) and row["state_hash"] != fingerprint(spec):
            raise ValueError(f"{row['id']}: fixture does not match the manifest state hash")
        starts.append(Start(row["id"], row["family"], row["state_hash"], spec))
    identities(starts)
    return starts


def identities(starts):
    ids = {"id": [s.id for s in starts], "state_hash": [s.state_hash for s in starts],
           "resolved": [fingerprint(s.spec) for s in starts]}
    for key, values in ids.items():
        if len(values) != len(set(values)):
            raise ValueError(f"duplicate {key} in manifest")
    return ids


def check_split(training, starts, seeds):
    held = identities(starts)
    for key, values in held.items():
        if set(values).intersection(training[key]):
            raise ValueError(f"development and heldout overlap on {key}")
    if set(training["seeds"]).intersection(seeds):
        raise ValueError("development and heldout gameplay seeds overlap")


def begin(start, seed):
    lobby = Lobby(start.spec, seed)
    seat = lobby.advance()
    return lobby, lobby.observation(seat)


def play_options(start, seed, lobby, opening):
    """All alternatives begin at the same decision. Rollouts see only seat observations."""
    seat = start.spec.coach_seat
    choices = options(opening)
    # Reconstruct each start without disk I/O. Different actions then consume their own resources.
    outcomes = {}
    for i, (name, target) in enumerate(choices.items()):
        trial = lobby if i == 0 else Lobby(start.spec, seed)
        if i:
            if trial.advance() != seat or trial.observation(seat) != opening:
                raise RuntimeError("paired openings diverged")
        trial.run(controller(name, target))
        for rd in trial.rounds_log:
            if rd["settlement"]["conservation_errors"]:
                raise ValueError(f"copy accounting failed at {rd['stage']}, {start.id}, {seed}, {name}")
        outcomes[name] = {"alive": int(trial.alive[seat]), "hp": trial.hp[seat], "gold": trial.sessions[seat].gold,
                          "placement": trial.placement.get(seat)}
    return outcomes


def train(starts, seeds):
    groups = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    metadata = identities(starts)
    for start in starts:
        for seed in seeds:
            lobby, obs = begin(start, seed)
            outcomes = play_options(start, seed, lobby, obs)
            rewards = groups[features(obs)]
            for name, value in outcomes.items():
                pair = rewards[name]
                pair[0] += value["alive"]
                pair[1] += 1
    return {"schema": MODEL_SCHEMA, "training": {**metadata, "seeds": list(seeds)},
            "examples": [{"features": list(x), "rewards": dict(rewards)} for x, rewards in sorted(groups.items())]}


def recommend(model, obs):
    """Nearest visible openings, per-plan empirical survival, deterministic tie order."""
    if model.get("schema") != MODEL_SCHEMA or obs["stage"] != "4-5" or obs["phase"] != "planning":
        raise ValueError("expected an opening-coach model and a 4-5 planning observation")
    x = features(obs)
    candidates = options(obs)
    scores = {}
    for name in candidates:
        neighbors = sorted((math.dist(x, row["features"]), tuple(row["features"]), row["rewards"][name])
                           for row in model["examples"] if name in row["rewards"])
        if not neighbors:
            continue
        nearest = neighbors[:3]
        if nearest[0][0] == 0:
            nearest = nearest[:1]
        wins, n = 0., 0.
        for distance, _, (success, trials) in nearest:
            weight = 1 / (1 + distance)
            wins += success * weight
            n += trials * weight
        scores[name] = wins / n
    if not scores:
        raise ValueError("model has no examples for a feasible opening plan")
    best = max(scores, key=scores.get)
    target = candidates[best]
    return {"plan": best, "target": target, "scores": scores, "first_action": controller(best, target)(obs)}


def evaluate(model, starts, seeds):
    check_split(model["training"], starts, seeds)
    rows = []
    for start in starts:
        for seed in seeds:
            lobby, obs = begin(start, seed)
            chosen = recommend(model, obs)["plan"]
            outcomes = play_options(start, seed, lobby, obs)
            for label in (*PLANS, "learned"):
                actual = chosen if label == "learned" else label
                if actual not in outcomes:
                    actual = actual.replace("switch_", "keep_")
                rows.append({"start": start.id, "family": start.family, "seed": seed, "policy": label,
                             "executed": actual, **outcomes[actual]})
    return rows


def summary(rows):
    output = {}
    for name in (*PLANS, "learned"):
        arm = [r for r in rows if r["policy"] == name]
        output[name] = {"survived": sum(r["alive"] for r in arm), "episodes": len(arm),
                        "mean_hp": sum(r["hp"] for r in arm) / len(arm),
                        "mean_gold": sum(r["gold"] for r in arm) / len(arm),
                        "executed": dict(Counter(r["executed"] for r in arm))}
    learned = {(r["start"], r["seed"]): r["alive"] for r in rows if r["policy"] == "learned"}
    for name in PLANS:
        deltas = [learned[r["start"], r["seed"]] - r["alive"] for r in rows if r["policy"] == name]
        output[name]["learned_only_survived"] = deltas.count(1)
        output[name]["baseline_only_survived"] = deltas.count(-1)
    return output


def play_frozen(spec, model, seed):
    """Play one lobby with the frozen opening recommendation, through the ordinary seat interface."""
    require_coach_horizon(spec)
    lobby = Lobby(spec, seed)
    seat = lobby.advance()
    obs = lobby.observation(seat)
    advice = recommend(model, obs)
    lobby.run(controller(advice["plan"], advice["target"]))
    result = {"seed": seed, "stage": obs["stage"], "opening_hp": obs["hp"], "opening_gold": obs["gold"],
              "recommendation": advice, "alive": lobby.alive[seat], "placement": lobby.placement.get(seat),
              "hp": lobby.hp[seat], "gold": lobby.sessions[seat].gold, "stopped_at": lobby.stage}
    return result, lobby


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("train", "evaluate"):
        cmd = sub.add_parser(name)
        cmd.add_argument("manifest", type=Path)
        cmd.add_argument("--model", type=Path, required=True)
        cmd.add_argument("--seed-start", type=int, default=0 if name == "train" else 10000)
        cmd.add_argument("--seeds", type=int, default=8)
        if name == "evaluate":
            cmd.add_argument("--csv", type=Path)
    predict = sub.add_parser("recommend")
    predict.add_argument("observation", type=Path)
    predict.add_argument("--model", type=Path, required=True)
    play = sub.add_parser("play", help="play a generated lobby with a frozen model")
    play.add_argument("fixture", type=Path)
    play.add_argument("--model", type=Path, required=True)
    play.add_argument("--seed", type=int, default=0)
    play.add_argument("--replay-out", type=Path, help="write the full lobby result for the lobby --replay command")
    args = parser.parse_args()
    if args.command == "play":
        model = json.loads(args.model.read_text(encoding="utf-8"))
        result, lobby = play_frozen(load_lobby(args.fixture), model, args.seed)
        if args.replay_out:
            args.replay_out.write_text(json.dumps(lobby.result(), separators=(",", ":")) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        return
    if args.command == "recommend":
        model = json.loads(args.model.read_text(encoding="utf-8"))
        obs = json.loads(args.observation.read_text(encoding="utf-8"))
        print(json.dumps(recommend(model, obs), indent=2))
        return
    if args.seeds <= 0:
        parser.error("--seeds must be positive")
    seeds = range(args.seed_start, args.seed_start + args.seeds)
    if args.command == "train":
        model = train(read_manifest(args.manifest, "development"), seeds)
        args.model.write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
        print(f"Trained on {len(model['training']['id'])} starts, {len(seeds)} seeds, "
              f"{len(model['examples'])} distinct visible feature vectors.")
    else:
        model = json.loads(args.model.read_text(encoding="utf-8"))
        rows = evaluate(model, read_manifest(args.manifest, "heldout"), seeds)
        if args.csv:
            with args.csv.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        families = defaultdict(list)
        for row in rows:
            families[row["family"]].append(row)
        report = {"overall": summary(rows), "by_family": {k: summary(v) for k, v in sorted(families.items())}}
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
