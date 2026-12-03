"""Branch a 4-5 lobby immediately before its coach's first action at 5-1.

An opening is the (plan, target) pair accepted by coach_lab.controller. See
research/PLANNING_CHECKPOINT.md for the boundary, save format and runnable examples.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from .coach_lab import CARRIES, PLANS, controller
from .lobby import Lobby, LobbyError, LobbySpec


SAVE_SCHEMA = "tft-planning-checkpoint/v1"
DECISION_STAGE = "5-1"
Policy = Callable[[dict[str, Any]], dict[str, Any]]
Status = Literal["reached", "eliminated", "finished"]


def _validate_opening(plan: str, target: str) -> None:
    if plan not in PLANS or target not in CARRIES:
        raise LobbyError(f"invalid opening plan or carry: {plan!r}, {target!r}")


@dataclass(frozen=True, eq=False)
class Checkpoint:
    """Harness-owned game state. Only pass observation to a policy."""

    opening_plan: str
    opening_target: str
    _lobby: Lobby = field(repr=False)

    @property
    def status(self) -> Status:
        if not self._lobby.alive[self._lobby.spec.coach_seat]:
            return "eliminated"
        return "finished" if self._lobby.done else "reached"

    @property
    def stop_stage(self) -> str:
        """The coach's elimination round, early finish/cutoff, or decision stage."""
        if self.status == "eliminated":
            seat = self._lobby.spec.coach_seat
            return next(e["stage"] for e in reversed(self._lobby.ledger)
                        if e["seat"] == seat and e["kind"] == "eliminated")
        return self._lobby.stage

    @property
    def placement(self) -> int | None:
        """Confirmed coach place, including 1 for a sole survivor."""
        return self._lobby.placement.get(self._lobby.spec.coach_seat)

    @property
    def prefix_length(self) -> int:
        """Number of already executed actions of all seats in lobby.actions."""
        return len(self._lobby.actions)

    @property
    def observation(self) -> dict[str, Any] | None:
        if self.status == "reached":
            return self._lobby.observation(self._lobby.spec.coach_seat)
        return None

    def branch(self) -> Lobby:
        """Copy the current game, including reservations, draw counters and logs, in memory."""
        # RandomChooser stores a bound C method, which deepcopy normally shares.
        # Each session's chooser and fast draw path must point to the same private RNG.
        memo = {}
        for session in self._lobby.sessions:
            draw = session.chooser._random
            memo[id(draw)] = copy.deepcopy(draw.__self__).random
        return copy.deepcopy(self._lobby, memo)

    def fork(self, policy: Policy | None = None) -> Lobby:
        """Play a fresh branch to the ordinary endpoint using observation -> action."""
        if policy is None:
            policy = controller(self.opening_plan, self.opening_target)
        return self.branch().run(policy)

    def save(self) -> dict[str, Any]:
        """Portable JSON envelope around Lobby.save(), including the controller history."""
        return {"schema": SAVE_SCHEMA, "opening_plan": self.opening_plan,
                "opening_target": self.opening_target, "lobby": self._lobby.save()}

    @classmethod
    def restore(cls, saved: dict[str, Any]) -> Checkpoint:
        """Restore the portable envelope using the underlying fixture and its recorded hash."""
        if saved.get("schema") != SAVE_SCHEMA:
            raise LobbyError("not a 5-1 planning checkpoint")
        plan, target = saved["opening_plan"], saved["opening_target"]
        _validate_opening(plan, target)
        lobby = Lobby.restore(saved["lobby"])
        # Lobby.restore preserves historical JSON log keys as strings. Restore
        # their in-memory seat indices so historical and subsequent rounds agree.
        for record in lobby.rounds_log:
            record["opening"] = {int(k): v for k, v in record["opening"].items()}
            if "settlement" in record:
                settlement = record["settlement"]
                settlement["after"] = {int(k): v for k, v in settlement["after"].items()}
        checkpoint = cls(plan, target, lobby)
        seat = lobby.spec.coach_seat
        if checkpoint.status == "reached" and (
                lobby.stage != DECISION_STAGE or lobby.acting_seat() != seat or lobby.planning_actions[seat] != 0):
            raise LobbyError("saved lobby is not at the coach's first 5-1 action")
        return checkpoint


def reach(spec: LobbySpec, seed: int, opening_plan: str, opening_target: str) -> Checkpoint:
    """Play the declared opening, including scripted actions before the 5-1 coach turn."""
    if not spec.rounds or spec.rounds[0] != "4-5":
        raise LobbyError("the 5-1 checkpoint expects a 4-5 start")
    _validate_opening(opening_plan, opening_target)
    lobby = Lobby(spec, seed)
    coach = spec.coach_seat
    opening = controller(opening_plan, opening_target)
    # advance() would run the whole remaining game if the coach died during settlement.
    # Inspect the state after each action so the prefix ends at that very settlement.
    while lobby.alive[coach] and not lobby.done:
        seat = lobby.acting_seat()
        if seat == coach and lobby.stage == DECISION_STAGE:
            break
        policy = opening if seat == coach else lobby.policies[seat]
        lobby.step(policy(lobby.observation(seat)), seat)
    return Checkpoint(opening_plan, opening_target, lobby)
