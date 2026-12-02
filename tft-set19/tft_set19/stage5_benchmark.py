"""Compare when to spend on an Ahri pair in both published stage-5 scenarios."""

import argparse
import csv
from collections import Counter
from dataclasses import replace
from pathlib import Path

from .lobby import COACH_PLANS, Lobby, load_lobby
from .opponent_policies import make_policy


FIXTURES = Path(__file__).resolve().parents[1] / "lobbies"
EARLY = COACH_PLANS["ahri_roll_4_5"]
PLANS = {
    "roll_4_5": EARLY,
    "roll_5_1": replace(EARLY, name="roll_5_1", roll_from="5-1", roll_until="5-1"),
    "free_shops": COACH_PLANS["ahri_hold_4_5"],
}


def evaluate(spec, seeds):
    policies = {name: make_policy(config) for name, config in PLANS.items()}
    seat = spec.coach_seat
    for seed in seeds:
        for plan, policy in policies.items():
            lobby = Lobby(spec, seed).run(policy)
            for rd in lobby.rounds_log:
                errors = rd["settlement"]["conservation_errors"]
                if errors:
                    raise ValueError(f"{spec.name}, seed {seed}, {plan}, {rd['stage']}: {errors}")
            yield {"fixture": spec.name, "seed": seed, "plan": plan, "alive": lobby.alive[seat],
                   "stopped_at": lobby.stage, "placement": lobby.placement.get(seat),
                   "hp": lobby.hp[seat], "gold": lobby.sessions[seat].gold}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=256, help="paired seeds starting at zero")
    parser.add_argument("--csv", type=Path, help="save one row per run, leaving unfinished placements blank")
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    rows = []
    for scenario in ("contested", "uncontested"):
        spec = load_lobby(FIXTURES / f"ahri_lobby_4-5_to_6-1_{scenario}.json")
        batch = list(evaluate(spec, range(args.seeds)))
        rows.extend(batch)
        print(f"{scenario}, seeds 0..{args.seeds - 1}, alive at cutoff or early victory")
        for plan in PLANS:
            arm = [r for r in batch if r["plan"] == plan]
            alive = sum(r["alive"] for r in arm)
            wins = sum(r["alive"] and r["placement"] == 1 for r in arm)
            print(f"  {plan}: {alive}/{args.seeds} ({alive / args.seeds:.1%}), including {wins} early wins")
        # The two plans share a seed, so compare survival within each pair.
        survived = {(r["seed"], r["plan"]): r["alive"] for r in batch}
        pairs = Counter((survived[s, "roll_4_5"], survived[s, "roll_5_1"]) for s in range(args.seeds))
        print(f"  Early roll alone survived: {pairs[True, False]}. Delayed roll alone: {pairs[False, True]}.")
    if args.csv:
        with args.csv.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
