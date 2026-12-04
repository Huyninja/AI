"""Explicit scouting and last-seen opponent holdings in the headless training lobby."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from .lobby import ROOT, Lobby, LobbyError, LobbySpec, load_lobby
from .lobby_full_board import COMBAT_MODE, CombatRefused, FullBoardLobby, FullBoardSpec, load_full_board_lobby
from .player_history import personal_fights, standings


class ScoutingCombatRefused(LobbyError):
    """The attempted decision reached unsupported combat. The prior coach decision is restored."""

    def __init__(self, stage: str):
        super().__init__(f"unsupported combat at {stage}")
        self.stage = stage


def decision_actions(view: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Candidate actions for a policy using only its current observation."""
    if view is None:
        return []
    actions = list(view["legal_actions"])
    scouting = view["scouting"]
    if scouting["remaining_scouts"] != 0:
        seen_now = {s["seat"] for s in scouting["last_seen"] if s["after_coach_actions"] == scouting["coach_actions_taken"]}
        actions.extend({"type": "scout", "seat": seat} for seat in scouting["available_seats"] if seat not in seen_now)
    return actions


class SeatScouting:
    """A single seat's private memory of its public inspections."""

    def __init__(self, seat: int, budget: int | None, *, observe_fights: bool = False):
        if budget is not None and (type(budget) is not int or budget < 0):
            raise LobbyError("scouts_per_decision must be a nonnegative integer or None")
        self.seat = seat
        if type(observe_fights) is not bool:
            raise LobbyError("observe_fights must be a boolean")
        self.observe_fights = observe_fights
        self.budget = budget
        self.used = 0
        self.actions_taken = 0
        self.seen: dict[int, dict[str, Any]] = {}

    def view(self, lb: Lobby) -> dict[str, Any]:
        obs = lb.observation(self.seat)
        obs["scouting"] = {
            "coach_actions_taken": self.actions_taken,
            "available_seats": [i for i in lb.live() if i != self.seat],
            "remaining_scouts": None if self.budget is None else self.budget - self.used,
            "last_seen": copy.deepcopy([self.seen[i] for i in sorted(self.seen)]),
        }
        if lb.phase == "selection":
            obs["scouting"].update(available_seats=[], remaining_scouts=0)
        if self.observe_fights:
            if not isinstance(lb, FullBoardLobby):
                raise LobbyError("personal fight observations require the full-board lobby")
            obs["standings"] = standings(lb)
            obs["personal_fights"] = personal_fights(lb, self.seat)
        return obs

    def inspect(self, lb: Lobby, target: int) -> None:
        if lb.phase == "selection":
            raise LobbyError("scouting is unavailable during the selection draft")
        if type(target) is not int or target == self.seat or target not in lb.live():
            raise LobbyError(f"scout requires a living opponent seat, got {target!r}")
        if self.budget is not None and self.used >= self.budget:
            raise LobbyError("scouting budget exhausted for this coach decision")
        # Whitelist visible fields. Legacy auto-lineups may include units on the bench.
        board, bench = [], []
        for unit in lb._units(target):
            visible = {"champion": unit["champion"], "star": unit["star"], "item_count": unit["items"]}
            if "hex" in unit:
                visible["hex"] = list(unit["hex"])
            if unit["items"] == 1 and lb.spec.item_profile:
                visible["item"] = lb.spec.item_profile["component"]
            (board if unit["location"] == "board" else bench).append(visible)
        self.seen[target] = {
            "seat": target, "observed_stage": lb.stage, "after_coach_actions": self.actions_taken,
            "hp": lb.hp[target], "level": lb.sessions[target].level, "board": board, "bench": bench,
        }
        self.used += 1

    def acted(self) -> None:
        self.actions_taken += 1
        self.used = 0


class ScoutingEnv:
    """One coach controls the ordinary lobby and can inspect opponents during planning."""

    def __init__(self, spec: LobbySpec, seed: int = 19, *, overrides: dict[int, str] | None = None,
                 scouts_per_decision: int | None = None, stop_on_elimination: bool = False,
                 observe_fights: bool = False):
        self._memory = SeatScouting(spec.coach_seat, scouts_per_decision, observe_fights=observe_fights)
        if not isinstance(spec, FullBoardSpec):
            # Bare load_lobby also accepts full-board fixtures. Honour their declared resolver.
            fixture = json.loads(spec.path.read_text(encoding="utf-8"))
            mode = (spec.patch or {}).get("combat_mode", fixture.get("combat_mode"))
            if mode == COMBAT_MODE:
                spec = load_full_board_lobby(spec.path, spec.patch, expected_sha256=spec.sha256)
            elif mode is not None:
                raise LobbyError(f"unsupported scouting lobby combat mode {mode!r}")
        lobby_type = FullBoardLobby if isinstance(spec, FullBoardSpec) else Lobby
        if observe_fights and lobby_type is not FullBoardLobby:
            raise LobbyError("personal fight observations require the full-board lobby")
        self.lobby = lobby_type(spec, seed, overrides=overrides)
        self.coach = spec.coach_seat
        self.scouts_per_decision = scouts_per_decision
        self.stop_on_elimination = stop_on_elimination
        self._commands: list[dict[str, Any]] = []
        self._advance()

    def _advance(self) -> None:
        lb = self.lobby
        if not self.stop_on_elimination:
            lb.advance()
            return
        while not lb.done and lb.alive[self.coach] and lb.acting_seat() != self.coach:
            seat = lb.acting_seat()
            if seat is None:
                raise LobbyError("no acting seat during planning")
            lb.step(lb.policies[seat](lb.observation(seat)), seat)

    def outcome(self) -> dict[str, Any] | None:
        """Final coach placement when known. A surviving coach at the fixture cutoff is censored."""
        lb = self.lobby
        if not lb.alive[self.coach]:
            last = next(row for row in reversed(lb.ledger) if row["kind"] == "eliminated" and row["seat"] == self.coach)
            return {"kind": "eliminated", "stage": last["stage"], "hp": lb.hp[self.coach],
                    "placement": lb.placement[self.coach]}
        if not lb.done:
            return None
        winner = lb.placement.get(self.coach) == 1
        return {"kind": "winner" if winner else "cutoff_alive", "stage": lb.stage, "hp": lb.hp[self.coach],
                "placement": 1 if winner else None}

    def observation(self) -> dict[str, Any] | None:
        lb = self.lobby
        if lb.done or not lb.alive[self.coach]:
            return None
        return self._memory.view(lb)

    def step(self, action: dict[str, Any]) -> dict[str, Any] | None:
        lb = self.lobby
        if lb.acting_seat() != self.coach:
            raise LobbyError("scouting environment needs an active coach planning decision")
        if action.get("type") == "scout":
            if set(action) != {"type", "seat"}:
                raise LobbyError("a scout action takes exactly one seat")
            self._memory.inspect(lb, action["seat"])
        else:
            try:
                lb.step(action, self.coach)
                self._advance()
            except CombatRefused as exc:
                # A later scripted seat can end planning after the coach has already acted.
                # Replay the accepted commands only on refusal, without copying the lobby each turn.
                self.lobby = self.restore(self.save()).lobby
                raise ScoutingCombatRefused(exc.record["stage"]) from None
            self._memory.acted()
        self._commands.append(copy.deepcopy(action))
        return self.observation()

    def save(self) -> dict[str, Any]:
        """Save the command prefix. Replaying it reconstructs what was visible at each scout."""
        spec = self.lobby.spec
        path = spec.path.resolve()
        fixture = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
        return copy.deepcopy({"schema": "tft-set19-scouting/1", "fixture": fixture,
                              "fixture_sha256": spec.sha256, "patch": spec.patch, "seed": self.lobby.seed,
                              "overrides": self.lobby.overrides, "scouts_per_decision": self.scouts_per_decision,
                              **({"stop_on_elimination": True} if self.stop_on_elimination else {}),
                              **({"observe_fights": True} if self._memory.observe_fights else {}),
                              **({"dated_profile_sha256": self.lobby.dated_profile_sha256}
                                 if getattr(self.lobby, "dated_profile_sha256", None) is not None else {}),
                              "commands": self._commands})

    @classmethod
    def restore(cls, saved: dict[str, Any]) -> ScoutingEnv:
        if saved.get("schema") != "tft-set19-scouting/1":
            raise LobbyError("not a scouting save")
        spec = load_lobby(ROOT / saved["fixture"], saved["patch"], expected_sha256=saved["fixture_sha256"])
        env = cls(spec, saved["seed"], overrides=saved["overrides"], scouts_per_decision=saved["scouts_per_decision"],
                  stop_on_elimination=saved.get("stop_on_elimination", False),
                  observe_fights=saved.get("observe_fights", False))
        if "dated_profile_sha256" in saved and saved["dated_profile_sha256"] != getattr(env.lobby, "dated_profile_sha256", None):
            raise LobbyError("the dated combat profile differs from the scouting save")
        for command in saved["commands"]:
            env.step(command)
        return env


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("commands", type=Path, help="JSON list of scout and ordinary coach actions")
    parser.add_argument("--seed", type=int, default=19)
    parser.add_argument("--scouts-per-decision", type=int, help="optional training limit on inspections per decision")
    args = parser.parse_args(argv)
    env = ScoutingEnv(load_lobby(args.fixture), args.seed, scouts_per_decision=args.scouts_per_decision)
    for command in json.loads(args.commands.read_text(encoding="utf-8")):
        view = env.step(command)
        print(json.dumps({"action": command, "stage": env.lobby.stage,
                          "scouting": view["scouting"] if view is not None else None}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
