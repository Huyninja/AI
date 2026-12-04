"""Run independent policies in any of the eight seats of a headless full-board lobby."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Mapping

from . import lobby_armor
from . import lobby_balance
from . import scout_strategies

from .lobby import MAX_ACTIONS_PER_PLANNING
from .lobby_full_board import CombatRefused, FullBoardLobby, FullBoardSpec, load_full_board_lobby
from .opening_cases import with_opening
from .scouting import SeatScouting, decision_actions
from .selection_draft import DRAFT_CONTROLS, draft_control, with_file


Policy = Callable[[dict[str, Any], list[dict[str, Any]]], int]


class PolicyArena:
    """Turn-based environment. Each call to observation exposes only the acting player's view."""

    def __init__(self, spec: FullBoardSpec, seed: int, *, scouts_per_decision: int = 1,
                 stop_before: str | None = None, decision_limit: int | None = None, observe_fights: bool = False):
        if stop_before is not None and not any(r.stage == stop_before and r.planning for r in spec.calendar):
            raise ValueError(f"{stop_before!r} is not a planning stage in this fixture")
        if decision_limit is not None and (type(decision_limit) is not int or decision_limit < 0):
            raise ValueError("decision_limit must be a nonnegative integer or None")
        self._memory = [SeatScouting(i, scouts_per_decision, observe_fights=observe_fights) for i in range(8)]
        self._lobby = FullBoardLobby(spec, seed)
        self._seed = seed
        self._stop_before = stop_before
        self._limit = decision_limit
        self._counts = [0] * 8
        self._stop = None
        self._refusal = None
        self._update_stop()

    def _update_stop(self) -> None:
        lb = self._lobby
        if lb.done:
            self._stop = "finished" if len(lb.live()) <= 1 else "cutoff"
        elif lb.stage == self._stop_before:
            self._stop = "selection_checkpoint" if lb.phase == "selection" else "planning_checkpoint"
        elif self._limit is not None and sum(self._counts) >= self._limit:
            self._stop = "decision_limit"

    @property
    def actor(self) -> int | None:
        return self._lobby.acting_seat() if self._stop is None else None

    def observation(self) -> dict[str, Any] | None:
        seat = self.actor
        return None if seat is None else self._memory[seat].view(self._lobby)

    def step(self, seat: int, index: int) -> bool:
        """Apply an index into decision_actions(observation()). Refused choices return False and end the run."""
        if type(seat) is not int or seat != self.actor:
            raise ValueError(f"seat {seat!r} cannot act (current actor {self.actor!r})")
        choices = decision_actions(self.observation())
        if type(index) is not int or not 0 <= index < len(choices):
            raise ValueError(f"policy returned {index!r} for {len(choices)} candidate actions")
        return self._apply(seat, choices[index])

    def _apply(self, seat: int, action: dict[str, Any]) -> bool:
        lb = self._lobby
        if action["type"] == "scout":
            self._memory[seat].inspect(lb, action["seat"])
        else:
            if action["type"] != "equip" and lb.planning_actions[seat] >= MAX_ACTIONS_PER_PLANNING:
                self._stop = "planning_action_limit"
                return False
            try:
                lb.step(action, seat)
            except CombatRefused as exc:
                self._refusal = {"stage": exc.record["stage"],
                                 "fights": [{"label": f["label"], "reason": f["reason"]}
                                            for f in exc.record["fights"] if f.get("reason")]}
                self._stop = "unsupported"
                return False
            self._memory[seat].acted()
        self._counts[seat] += 1
        self._update_stop()
        return True

    def result(self) -> dict[str, Any]:
        """Evaluator output. A surviving seat at a cutoff or refusal has no placement label."""
        if self._stop is None:
            raise ValueError("the episode is still in progress")
        lb = self._lobby
        eliminated = {e["seat"]: e["stage"] for e in lb.ledger if e["kind"] == "eliminated"}
        seats = []
        for i in range(8):
            rank = lb.placement.get(i)
            kind = "eliminated" if i in eliminated else "winner" if rank == 1 else "censored"
            seats.append({"seat": i, "outcome": kind, "stage": eliminated.get(i, lb.stage),
                          "hp": lb.hp[i], "placement": rank, "accepted_decisions": self._counts[i]})
        patch = json.dumps(lb.spec.patch or {}, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return {"schema": "tft-set19-policy-arena/1", "fixture_sha256": lb.spec.sha256,
                **lobby_balance.stamp(lb.spec.combat_profile),
                **lobby_balance.damage_stamp(lb.spec),
                "patch_sha256": hashlib.sha256(patch).hexdigest(), "seed": self._seed,
                "stop": self._stop, "stage": lb.stage, "stop_before": self._stop_before,
                "decision_limit": self._limit, "scouts_per_decision": self._memory[0].budget, "seats": seats,
                **({"observe_fights": True} if self._memory[0].observe_fights else {}),
                **({"refusal": copy.deepcopy(self._refusal)} if self._refusal is not None else {})}


def run_arena(spec: FullBoardSpec, seed: int, policies: Mapping[int, Policy], *,
              scouts_per_decision: int = 1, stop_before: str | None = None, decision_limit: int | None = None,
              record: bool = False, observe_fights: bool = False) -> dict[str, Any]:
    """Override one to eight seats. Others use their fixture scripts. Supply per-seat recurrent state in callbacks."""
    if (spec.coach_seat not in policies or any(type(i) is not int or i not in range(8) for i in policies)
            or not all(callable(p) for p in policies.values())):
        raise ValueError("policies must map seat numbers 0..7 to callbacks and include the fixture's coach seat")
    env = PolicyArena(spec, seed, scouts_per_decision=scouts_per_decision, stop_before=stop_before,
                      decision_limit=decision_limit, observe_fights=observe_fights)
    histories: list[list[dict[str, Any]]] = [[] for _ in range(8)]
    while (seat := env.actor) is not None:
        lb = env._lobby
        if seat not in policies:
            env._apply(seat, lb.policies[seat](lb.observation(seat)))
            continue
        view = env.observation()
        choices = decision_actions(view)
        index = policies[seat](*copy.deepcopy((view, choices)))
        if type(index) is not int or not 0 <= index < len(choices):
            raise ValueError(f"seat {seat} returned {index!r} for {len(choices)} candidate actions")
        accepted = env._apply(seat, choices[index])
        if record:
            histories[seat].append({"observation": view, "action_index": index,
                                    "action": choices[index], "accepted": accepted})
    result = env.result()
    result["controlled_seats"] = sorted(policies)
    if record:
        result["trajectories"] = {str(i): histories[i] for i in sorted(policies)}
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fixture", type=Path)
    ap.add_argument("--seed", type=int, default=19)
    ap.add_argument("--controlled", type=int, nargs="+", default=list(range(8)), metavar="SEAT")
    ap.add_argument("--policy", choices=("hold", "scout-hold", *DRAFT_CONTROLS, *scout_strategies.NAMES), default="hold")
    ap.add_argument("--scouts-per-decision", type=int, default=1)
    ap.add_argument("--stop-before")
    ap.add_argument("--decision-limit", type=int)
    ap.add_argument("--formation-actions", choices=("default_hex", "all_hexes"))
    ap.add_argument("--selection-draft", type=Path)
    ap.add_argument("--observe-fights", action="store_true")
    lobby_armor.add_options(ap)
    ap.add_argument("--opening-case", type=int, help="development board/economy assignment, 0 to 63")
    args = ap.parse_args(argv)
    scout_policy = scout_strategies.ScoutPolicy(args.policy) if args.policy in scout_strategies.NAMES else None

    def control(view, choices):
        if scout_policy is not None:
            return scout_policy(view, choices)
        if view["phase"] == "selection" and args.policy in DRAFT_CONTROLS:
            return draft_control(args.policy, choices)
        if args.policy == "scout-hold":
            scout = next((i for i, a in enumerate(choices) if a["type"] == "scout"), None)
            if scout is not None:
                return scout
        return next(i for i, a in enumerate(choices) if a["type"] == "hold")

    patch = {"formation_actions": args.formation_actions} if args.formation_actions else None
    patch = with_file(lobby_armor.with_modes(patch, args), args.selection_draft)
    patch = with_opening(args.fixture, args.opening_case, patch)
    result = run_arena(load_full_board_lobby(args.fixture, patch), args.seed, dict.fromkeys(args.controlled, control),
                       scouts_per_decision=args.scouts_per_decision, stop_before=args.stop_before,
                       decision_limit=args.decision_limit, observe_fights=args.observe_fights or scout_policy is not None)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
