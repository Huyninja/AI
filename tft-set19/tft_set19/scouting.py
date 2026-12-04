"""Explicit scouting and last-seen opponent holdings in the headless training lobby."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from .lobby import ROOT, Lobby, LobbyError, LobbySpec, load_lobby


class ScoutingEnv:
    """One coach controls the ordinary lobby and can inspect opponents during planning."""

    def __init__(self, spec: LobbySpec, seed: int = 19, *, overrides: dict[int, str] | None = None,
                 scouts_per_decision: int | None = None):
        if scouts_per_decision is not None and (type(scouts_per_decision) is not int or scouts_per_decision < 0):
            raise LobbyError("scouts_per_decision must be a nonnegative integer or None")
        self.lobby = Lobby(spec, seed, overrides=overrides)
        self.coach = spec.coach_seat
        self.scouts_per_decision = scouts_per_decision
        self._scouts_used = 0
        self._seen: dict[int, dict[str, Any]] = {}
        self._actions_taken = 0
        self._commands: list[dict[str, Any]] = []
        self.lobby.advance()

    def observation(self) -> dict[str, Any] | None:
        lb = self.lobby
        if lb.done:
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
            lb.step(action, self.coach)
            self._actions_taken += 1
            self._scouts_used = 0
            lb.advance()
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
                              "commands": self._commands})

    @classmethod
    def restore(cls, saved: dict[str, Any]) -> ScoutingEnv:
        if saved.get("schema") != "tft-set19-scouting/1":
            raise LobbyError("not a scouting save")
        spec = load_lobby(ROOT / saved["fixture"], saved["patch"], expected_sha256=saved["fixture_sha256"])
        env = cls(spec, saved["seed"], overrides=saved["overrides"], scouts_per_decision=saved["scouts_per_decision"])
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
