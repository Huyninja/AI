"""Paired policy evaluation on the published two-round Ahri lobby.

Run with python -m tft_set19.lobby_benchmark. CSV rows are paired by seed.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import replace
from pathlib import Path
from statistics import mean

from .lobby import Lobby, load_lobby
from .opponent_policies import SEATS, make_policy


FIXTURE = Path(__file__).resolve().parents[1] / "lobbies" / "ahri_lobby_4-5.json"
AHRI = "DA_19_Ahri"
ROLL = SEATS["seat6_ahri_contest"]
COACHES = {
    "free_shops": make_policy(replace(ROLL, roll_from=None)),
    "roll_to_10": make_policy(ROLL),
}
OPPONENTS = {"holds": {6: "hold"}, "contests": {}}
METRICS = ("upgraded", "hp", "gold")


def evaluate(spec, seed, coach, overrides):
    lobby = Lobby(spec, seed, overrides=overrides).run(coach)
    seat = spec.coach_seat
    # Count the upgrade before combat. Elimination can subsequently release it.
    upgraded = any(
        entry["seat"] == seat and entry["kind"] == "buy"
        and entry["champion"] == AHRI and max(entry["stars_after"]) >= 2
        for entry in lobby.ledger
    )
    return {"upgraded": int(upgraded), "hp": lobby.hp[seat], "gold": lobby.sessions[seat].gold}


def run(seed_start, seeds):
    if seeds < 1:
        raise ValueError("seeds must be positive")
    spec = load_lobby(FIXTURE)
    rows = []
    for seed in range(seed_start, seed_start + seeds):
        for opponent, overrides in OPPONENTS.items():
            for plan, coach in COACHES.items():
                metrics = evaluate(spec, seed, coach, overrides)
                rows.append({"seed": seed, "seat6": opponent, "coach": plan, **metrics})
    return rows


def summarize(rows):
    indexed = {(row["seed"], row["seat6"], row["coach"]): row for row in rows}
    seeds = sorted({row["seed"] for row in rows})
    lines = [f"{len(seeds)} paired seeds ({seeds[0]}..{seeds[-1]}) | {len(rows)} two-round lobbies",
             "Seat 6    Coach        Ahri 2-star   Mean HP   Mean gold"]
    for opponent in OPPONENTS:
        for plan in COACHES:
            arm = [indexed[seed, opponent, plan] for seed in seeds]
            upgrade, hp, gold = (mean(row[k] for row in arm) for k in METRICS)
            lines.append(f"{opponent:8}  {plan:11}  {upgrade:10.1%}  {hp:8.2f}  {gold:10.2f}")

    lines.append("Contesting minus holding, same seeds (upgrade percentage points, HP, gold):")
    for plan in COACHES:
        diff = [mean(indexed[seed, "contests", plan][k] - indexed[seed, "holds", plan][k]
                     for seed in seeds) for k in METRICS]
        lines.append(f"  {plan:11} {100 * diff[0]:+6.2f} pp  {diff[1]:+6.2f} HP  {diff[2]:+6.2f} gold")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-start", type=int, default=0)
    parser.add_argument("--seeds", type=int, default=256)
    parser.add_argument("--csv", type=Path, help="one row per seed and policy combination")
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    rows = run(args.seed_start, args.seeds)
    if args.csv:
        with args.csv.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    print(summarize(rows))


if __name__ == "__main__":
    main()
