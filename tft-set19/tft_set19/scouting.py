"""Explicit scouting and last-seen opponent holdings in the headless training lobby."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from .lobby import ROOT, Lobby, LobbyError, LobbySpec, load_lobby
from .lobby_full_board import COMBAT_MODE, CombatRefused, FullBoardLobby, FullBoardSpec, load_full_board_lobby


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


class ScoutingEnv:
    """One coach controls the ordinary lobby and can inspect opponents during planning."""

    def __init__(self, spec: LobbySpec, seed: int = 19, *, overrides: dict[int, str] | None = None,
                 scouts_per_decision: int | None = None, stop_on_elimination: bool = False):
        if scouts_per_decision is not None and (type(scouts_per_decision) is not int or scouts_per_decision < 0):
            raise LobbyError("scouts_per_decision must be a nonnegative integer or None")
        if not isinstance(spec, FullBoardSpec):
            # Bare load_lobby also accepts full-board fixtures. Honour their declared resolver.
            fixture = json.loads(spec.path.read_text(encoding="utf-8"))
            mode = (spec.patch or {}).get("combat_mode", fixture.get("combat_mode"))
            if mode == COMBAT_MODE:
                spec = load_full_board_lobby(spec.path, spec.patch, expected_sha256=spec.sha256)
            elif mode is not None:
                raise LobbyError(f"unsupported scouting lobby combat mode {mode!r}")
        lobby_type = FullBoardLobby if isinstance(spec, FullBoardSpec) else Lobby
        self.lobby = lobby_type(spec, seed, overrides=overrides)
        self.coach = spec.coach_seat
        self.scouts_per_decision = scouts_per_decision
        self.stop_on_elimination = stop_on_elimination
        self._scouts_used = 0
        self._seen: dict[int, dict[str, Any]] = {}
        self._actions_taken = 0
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
        view = lb.observation(self.coach)
        view["scouting"] = {
            "coach_actions_taken": self._actions_taken,
            "available_seats": [seat for seat in lb.live() if seat != self.coach],
            "remaining_scouts": (None if self.scouts_per_decision is None
                                 else self.scouts_per_decision - self._scouts_used),
            "last_seen": copy.deepcopy([self._seen[seat] for seat in sorted(self._seen)]),
        }
        return view

    def _scout(self, seat: int) -> None:
        lb = self.lobby
        if type(seat) is not int or seat == self.coach or seat not in lb.live():
            raise LobbyError(f"scout requires a living opponent seat, got {seat!r}")
        if self.scouts_per_decision is not None and self._scouts_used >= self.scouts_per_decision:
            raise LobbyError("scouting budget exhausted for this coach decision")
        # Use the actual planning holdings. Legacy auto-lineups can pull a carry off the bench.
        # Whitelist each visible field here so newly added session fields stay private by default.
        board, bench = [], []
        for unit in lb._units(seat):
            visible = {"champion": unit["champion"], "star": unit["star"], "item_count": unit["items"]}
            if "hex" in unit:
                visible["hex"] = list(unit["hex"])
            if unit["items"] == 1 and lb.spec.item_profile:
                visible["item"] = lb.spec.item_profile["component"]
            (board if unit["location"] == "board" else bench).append(visible)
        self._seen[seat] = {
            "seat": seat, "observed_stage": lb.stage, "after_coach_actions": self._actions_taken,
            "hp": lb.hp[seat], "level": lb.sessions[seat].level, "board": board, "bench": bench,
        }

    def step(self, action: dict[str, Any]) -> dict[str, Any] | None:
        lb = self.lobby
        if lb.acting_seat() != self.coach:
            raise LobbyError("scouting environment needs an active coach planning decision")
        if action.get("type") == "scout":
            if set(action) != {"type", "seat"}:
                raise LobbyError("a scout action takes exactly one seat")
            self._scout(action["seat"])
            self._scouts_used += 1
        else:
            try:
                lb.step(action, self.coach)
                self._advance()
            except CombatRefused as exc:
                # A later scripted seat can end planning after the coach has already acted.
                # Replay the accepted commands only on refusal, without copying the lobby each turn.
                self.lobby = self.restore(self.save()).lobby
                raise ScoutingCombatRefused(exc.record["stage"]) from None
            self._actions_taken += 1
            self._scouts_used = 0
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
                              "commands": self._commands})

    @classmethod
    def restore(cls, saved: dict[str, Any]) -> ScoutingEnv:
        if saved.get("schema") != "tft-set19-scouting/1":
            raise LobbyError("not a scouting save")
        spec = load_lobby(ROOT / saved["fixture"], saved["patch"], expected_sha256=saved["fixture_sha256"])
        env = cls(spec, saved["seed"], overrides=saved["overrides"], scouts_per_decision=saved["scouts_per_decision"],
                  stop_on_elimination=saved.get("stop_on_elimination", False))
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
