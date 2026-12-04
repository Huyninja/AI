"""Run an offline coach policy against seven scripted seats using player-visible inputs."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from . import lobby_armor
from . import lobby_balance
from . import scout_strategies

from .lobby import LobbySpec, load_lobby
from .lobby_full_board import load_full_board_lobby
from .opening_cases import with_opening
from .scouting import ScoutingCombatRefused, ScoutingEnv, decision_actions
from .selection_draft import DRAFT_CONTROLS, draft_control, with_file


def run_episode(spec: LobbySpec, seed: int, policy: Callable[[dict[str, Any], list[dict[str, Any]]], int],
                *, scouts_per_decision: int = 1, stop_before: str | None = None,
                record: bool = False, observe_fights: bool = False) -> dict[str, Any]:
    """The policy returns the index of a visible candidate. Only completed placements receive a rank."""
    if stop_before is not None and not any(r.stage == stop_before and r.planning for r in spec.calendar):
        raise ValueError(f"{stop_before!r} is not a planning stage in this fixture")
    env = ScoutingEnv(spec, seed, scouts_per_decision=scouts_per_decision, stop_on_elimination=True,
                      observe_fights=observe_fights)
    view = env.observation()
    steps = []
    accepted = 0
    while view is not None:
        if view["stage"] == stop_before:
            kind = "selection_checkpoint" if view["phase"] == "selection" else "planning_checkpoint"
            outcome = {"kind": kind, "stage": stop_before, "hp": view["hp"], "placement": None}
            break
        actions = decision_actions(view)
        policy_view, policy_actions = copy.deepcopy((view, actions))
        index = policy(policy_view, policy_actions)
        if type(index) is not int or not 0 <= index < len(actions):
            raise ValueError(f"policy returned {index!r} for {len(actions)} candidate actions")
        action = actions[index]
        if record:
            steps.append({"observation": view, "action_index": index, "action": action, "accepted": False})
        try:
            view = env.step(action)
        except ScoutingCombatRefused as exc:
            outcome = {"kind": "unsupported", "stage": exc.stage, "hp": None, "placement": None}
            break
        accepted += 1
        if record:
            steps[-1]["accepted"] = True
    else:
        outcome = env.outcome()
        if outcome is None:
            raise RuntimeError("coach decision stream ended without an outcome")

    patch = json.loads(json.dumps(spec.patch or {}))
    patch_bytes = json.dumps(patch, sort_keys=True, separators=(",", ":")).encode("utf-8")
    result = {"schema": "tft-set19-policy-rollout/1", "fixture_sha256": spec.sha256,
              "patch_sha256": hashlib.sha256(patch_bytes).hexdigest(), "seed": seed,
              "coach_seat": spec.coach_seat, "scouts_per_decision": scouts_per_decision, "stop_before": stop_before,
              "accepted_decisions": accepted, "outcome": outcome}
    result.update(lobby_balance.stamp(getattr(env.lobby.spec, "combat_profile", None)))
    result.update(lobby_balance.damage_stamp(env.lobby.spec))
    if observe_fights:
        result["observe_fights"] = True
    if record:
        result["steps"] = steps
        if outcome["kind"] in ("planning_checkpoint", "selection_checkpoint"):
            result["checkpoint_observation"] = view
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fixture", type=Path)
    ap.add_argument("--seed", type=int, default=19)
    ap.add_argument("--scouts-per-decision", type=int, default=1)
    ap.add_argument("--stop-before", help="stop at the first coach choice in this planning stage")
    ap.add_argument("--selection-draft", type=Path)
    ap.add_argument("--observe-fights", action="store_true")
    lobby_armor.add_options(ap)
    ap.add_argument("--opening-case", type=int)
    ap.add_argument("--policy", choices=("hold", "scout-hold", *DRAFT_CONTROLS, *scout_strategies.NAMES), default="hold",
                    help="deterministic controls for testing the training interface")
    ap.add_argument("--record", type=Path, help="write player observations and accepted or refused choices as JSON")
    args = ap.parse_args(argv)
    scout_policy = scout_strategies.ScoutPolicy(args.policy) if args.policy in scout_strategies.NAMES else None

    def choose(view, actions):
        if scout_policy is not None:
            return scout_policy(view, actions)
        if view["phase"] == "selection" and args.policy in DRAFT_CONTROLS:
            return draft_control(args.policy, actions)
        if args.policy == "scout-hold":
            for i, action in enumerate(actions):
                if action["type"] == "scout":
                    return i
        return next(i for i, a in enumerate(actions) if a["type"] == "hold")

    patch = with_file(lobby_armor.with_modes(None, args), args.selection_draft)
    patch = with_opening(args.fixture, args.opening_case, patch)
    spec = load_full_board_lobby(args.fixture, patch) if patch else load_lobby(args.fixture)
    result = run_episode(spec, args.seed, choose, scouts_per_decision=args.scouts_per_decision,
                         stop_before=args.stop_before, record=args.record is not None,
                         observe_fights=args.observe_fights or scout_policy is not None)
    if args.record:
        args.record.write_text(json.dumps(result, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("steps", "checkpoint_observation")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
