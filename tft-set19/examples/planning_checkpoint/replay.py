"""Run either 5-1 development example from the project root (branch or eliminated)."""

import argparse
import json

from tft_set19.coach_lab import controller
from tft_set19.lobby import ROOT, load_lobby, replay
from tft_set19.planning_checkpoint import reach


AHRI = "DA_19_Ahri"


def outcome(lobby):
    seat = lobby.spec.coach_seat
    return {"lobby_end": lobby.stage, "alive": lobby.alive[seat], "hp": lobby.hp[seat],
            "gold": lobby.sessions[seat].gold, "confirmed_place": lobby.placement.get(seat)}


def branch_example():
    spec = load_lobby(ROOT / "lobbies" / "ahri_lobby_4-5_to_6-1_uncontested.json")
    cp = reach(spec, 31, "keep_later", AHRI)
    original = cp.fork()
    free = cp.fork(controller("keep_free", cp.opening_target))
    index = next(i for i, (a, b) in enumerate(zip(original.actions, free.actions)) if a != b)
    common = original.actions[:index]
    ledger_start = len(cp.branch().ledger)
    rows = {}
    for label, final in [("continue_keep_later", original), ("change_to_keep_free", free)]:
        before = replay(spec, 31, common)
        seat = before.acting_seat()
        action = final.actions[index]
        n = len(before.ledger)
        before.step(action, seat)
        delta = sum(e["gold_delta"] for e in before.ledger[n:] if e["when"] == "planning" and e["seat"] == seat)
        spend = -sum(min(0, e["gold_delta"]) for e in final.ledger[ledger_start:]
                     if e["when"] == "planning" and e["seat"] == spec.coach_seat)
        rows[label] = {"first_differing_action": action, "action_gold_delta": delta,
                       "coach_spending_after_checkpoint": spend, **outcome(final)}
    return {"fixture": spec.name, "seed": 31, "opening_plan": cp.opening_plan, "opening_target": cp.opening_target,
            "checkpoint_prefix_length": cp.prefix_length, "common_prefix_length": index,
            "observation": cp.observation, "continuations": rows}


def eliminated_example():
    patch = {"seats": {"0": {"hp": 1}}}
    spec = load_lobby(ROOT / "starts" / "examples" / "fixtures" / "dev-041.json", patch)
    cp = reach(spec, 0, "keep_later", AHRI)
    return {"fixture": spec.name, "fixture_patch": patch, "seed": 0, "opening_plan": cp.opening_plan,
            "opening_target": cp.opening_target, "prefix_length": cp.prefix_length, "status": cp.status,
            "stop_stage": cp.stop_stage, "confirmed_place": cp.placement, "observation": cp.observation,
            "ordinary_final_result": outcome(cp.fork())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("branch", "eliminated"))
    args = parser.parse_args()
    print(json.dumps(branch_example() if args.case == "branch" else eliminated_example(), indent=2))
