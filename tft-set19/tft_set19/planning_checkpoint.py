"""The 5-1 decision checkpoint: play a lobby from 4-5 to the coach's first 5-1 planning action, then fork.

Two outputs leave ``reach_decision``, for two different readers:

* ``observation`` -- the coach seat's own player view at the stop (``Lobby.observation``, deep-copied).
  This is the only thing a coach may see.
* ``checkpoint`` -- a JSON document for the harness: the full lobby save (every seat's private state,
  the shared pool, the action log, the ledger), the opening controller and its history, the outcome, and
  which logged actions form the shared prefix. Never pass the checkpoint to a coach: it holds hidden state.

The prefix is everything logged before the stop. It contains the coach's opening actions (4-5, 4-6, 4-7),
every opponent action in those rounds and -- because planning rotates each round -- any opponent actions
taken at 5-1 before the coach's first turn. Those last ones are listed separately: every fork inherits them.

``fork(checkpoint, controller)`` restores an independent lobby from the checkpoint and plays it to the end.
With no controller it resumes the declared opening controller, which reproduces the uninterrupted game
exactly (``play_uninterrupted``). Forks share nothing: each restores from a JSON copy of the save, and all
gameplay randomness is keyed by (seed, seat, stage, draw label, count) or (seed, combat trial), so the order
in which forks are played does not matter.

Outcomes: ``reached`` (the coach is about to act at the decision stage), ``eliminated_before`` (the coach was
eliminated first; the stop is right after that settlement) and ``lobby_finished_before`` (the lobby ended
first, i.e. the coach won early). ``finish(checkpoint)`` recovers the final result in every case.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .lobby import Lobby, LobbyError, LobbySpec, load_lobby, norm_result, policy_by_name

CHECKPOINT_SCHEMA = "tft-coach-checkpoint/v1"
DECISION_STAGE = "5-1"
OUTCOMES = ("reached", "eliminated_before", "lobby_finished_before")

Observation = dict[str, Any]
Action = dict[str, Any]


class CheckpointError(ValueError):
    """A checkpoint request that cannot be met (bad stage, controller, or checkpoint document)."""


def _digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ---------------------------------------------------------------------------
# Controllers: declared as JSON so a checkpoint can rebuild and resume them
# ---------------------------------------------------------------------------

class Controller:
    """A coach controller: ``act(obs) -> action``. ``state``/``load`` carry anything it remembers between
    calls; the stateless controllers here return None."""

    declaration: dict[str, Any]

    def act(self, obs: Observation) -> Action:  # pragma: no cover - interface
        raise NotImplementedError

    def state(self) -> Any:
        return None

    def load(self, state: Any) -> None:
        if state is not None:
            raise CheckpointError(f"{self.declaration.get('kind')} controller has no state to load")

    def __call__(self, obs: Observation) -> Action:
        return self.act(obs)


class _PlanController(Controller):
    """A coach_lab plan (keep/switch x free/now/later). The target carry is resolved from the coach's first
    observation, as coach_lab does, and then recorded in the declaration (controller history)."""

    def __init__(self, decl: dict[str, Any]):
        from . import coach_lab
        if decl.get("plan") not in coach_lab.PLANS:
            raise CheckpointError(f"unknown coach_lab plan {decl.get('plan')!r}; choose from {', '.join(coach_lab.PLANS)}")
        self.declaration = dict(decl)
        self._fn = coach_lab.controller(decl["plan"], decl["target"]) if decl.get("target") else None

    def act(self, obs: Observation) -> Action:
        if self._fn is None:
            from . import coach_lab
            keep, alt = coach_lab.targets(obs)
            switch = self.declaration["plan"].startswith("switch_")
            self.declaration["target"] = alt if (switch and alt) else keep
            self.declaration["target_resolved_at"] = obs["stage"]
            if switch and not alt:
                self.declaration["fallback"] = "no visible alternative: keeps the fielded carry"
            self._fn = coach_lab.controller(self.declaration["plan"], self.declaration["target"])
        return self._fn(obs)


class _PolicyController(Controller):
    """A named policy from ``lobby.policy_by_name`` (coach plans such as ``hold``, or a seat policy)."""

    def __init__(self, decl: dict[str, Any]):
        try:
            self._fn = policy_by_name(decl["name"])
        except (KeyError, LobbyError) as exc:
            raise CheckpointError(f"unknown policy {decl.get('name')!r}") from exc
        self.declaration = dict(decl)

    def act(self, obs: Observation) -> Action:
        return self._fn(obs)


class _ActionsController(Controller):
    """Plays a fixed list of coach actions, then holds. Its state is how many it has used."""

    def __init__(self, decl: dict[str, Any]):
        self.declaration = {"kind": "actions", "actions": [dict(a) for a in decl.get("actions", [])]}
        self._next = 0

    def act(self, obs: Observation) -> Action:
        acts = self.declaration["actions"]
        if self._next < len(acts):
            self._next += 1
            return dict(acts[self._next - 1])
        return {"type": "hold"}

    def state(self) -> Any:
        return {"next": self._next}

    def load(self, state: Any) -> None:
        self._next = int((state or {}).get("next", 0))


CONTROLLER_KINDS: dict[str, Callable[[dict[str, Any]], Controller]] = {
    "coach_lab": _PlanController, "policy": _PolicyController, "actions": _ActionsController}


def make_controller(decl: dict[str, Any] | str) -> Controller:
    """Build a controller from a declaration. A bare string is a coach_lab plan name (``keep_later``) or,
    failing that, a policy name. Declarations: {"kind": "coach_lab", "plan": ..., "target"?: ...},
    {"kind": "policy", "name": ...}, {"kind": "actions", "actions": [...]}."""
    if isinstance(decl, str):
        from . import coach_lab
        decl = {"kind": "coach_lab", "plan": decl} if decl in coach_lab.PLANS else {"kind": "policy", "name": decl}
    kind = decl.get("kind")
    if kind not in CONTROLLER_KINDS:
        raise CheckpointError(f"unknown controller kind {kind!r}; use one of {', '.join(CONTROLLER_KINDS)}")
    return CONTROLLER_KINDS[kind](decl)


def _as_callable(controller: Controller | Callable[[Observation], Action] | dict[str, Any] | str) -> Callable[[Observation], Action]:
    if isinstance(controller, (dict, str)):
        return make_controller(controller)
    if not callable(controller):
        raise CheckpointError("a controller is a declaration, a Controller or a callable obs -> action")
    return controller


# ---------------------------------------------------------------------------
# Reaching the decision
# ---------------------------------------------------------------------------

@dataclass
class Decision:
    """What ``reach_decision`` returns. ``observation`` is for the coach (None unless reached);
    ``checkpoint`` is for the harness only."""

    outcome: str
    observation: Observation | None
    checkpoint: dict[str, Any]

    @property
    def reached(self) -> bool:
        return self.outcome == "reached"


def _spec(fixture: str | Path | LobbySpec) -> LobbySpec:
    return fixture if isinstance(fixture, LobbySpec) else load_lobby(Path(fixture))


def _check_stage(spec: LobbySpec, stage: str) -> None:
    cal = spec.calendar or []
    stages = [r.stage for r in cal]
    if stage not in stages:
        raise CheckpointError(f"{stage} is not in this lobby's calendar ({', '.join(stages) or 'no calendar'})")
    if not cal[stages.index(stage)].planning:
        raise CheckpointError(f"{stage} is a {cal[stages.index(stage)].type} round without planning")
    if stages.index(stage) == 0:
        raise CheckpointError(f"{stage} is the first round: there is no prefix to play")


def _coach_status(lb: Lobby) -> dict[str, Any]:
    c = lb.spec.coach_seat
    elim = next((rd["stage"] for rd in lb.rounds_log
                 for e in (rd.get("settlement") or {}).get("eliminated", []) if e["seat"] == c), None)
    won = lb.done and lb.alive[c] and lb.placement.get(c) == 1
    return {"seat": c, "alive": lb.alive[c], "hp": lb.hp[c], "gold": lb.sessions[c].gold, "level": lb.sessions[c].level,
            "placement": lb.placement.get(c), "placement_confirmed": c in lb.placement,
            "eliminated_at": elim, "early_victory": bool(won and lb.stage != lb.spec.cutoff)}


def _prefix(lb: Lobby, stage: str) -> dict[str, Any]:
    c = lb.spec.coach_seat
    acts = lb.actions
    by_stage: dict[str, dict[str, int]] = {}
    for a in acts:
        row = by_stage.setdefault(a["stage"], {"coach": 0, "opponents": 0})
        row["coach" if a["seat"] == c else "opponents"] += 1
    return {"length": len(acts), "ledger_length": len(lb.ledger), "rounds_logged": len(lb.rounds_log),
            "coach_action_indices": [i for i, a in enumerate(acts) if a["seat"] == c],
            "opponent_actions_at_decision_stage": [i for i, a in enumerate(acts) if a["stage"] == stage and a["seat"] != c],
            "by_stage": by_stage,
            "note": "actions[0:length] are shared by every fork; opponent actions at the decision stage were taken "
                    "before the coach's first turn there and cannot be changed by a fork"}


def reach_decision(fixture: str | Path | LobbySpec, seed: int, opening: Controller | dict[str, Any] | str, *,
                   stage: str = DECISION_STAGE, overrides: dict[int, str] | None = None) -> Decision:
    """Play from the fixture's first round with ``opening`` driving the coach seat until the coach is about to
    take its first action at ``stage`` (default 5-1), the coach is eliminated, or the lobby ends."""
    spec = _spec(fixture)
    _check_stage(spec, stage)
    ctrl = opening if isinstance(opening, Controller) else make_controller(opening)
    declared = copy.deepcopy(ctrl.declaration)
    lb = Lobby(spec, seed, overrides=overrides)
    c = spec.coach_seat
    while True:
        if not lb.alive[c]:
            outcome = "eliminated_before"
            break
        if lb.done:
            outcome = "lobby_finished_before"
            break
        seat = lb.acting_seat()
        if seat is None:
            raise LobbyError("no acting seat during planning")
        if seat == c:
            if lb.stage == stage:
                outcome = "reached"
                break
            lb.step(ctrl.act(lb.observation(seat)), seat)
        else:
            lb.step(lb.policies[seat](lb.observation(seat)), seat)
    obs = copy.deepcopy(lb.observation(c)) if outcome == "reached" else None
    checkpoint = {
        "schema": CHECKPOINT_SCHEMA, "outcome": outcome, "decision_stage": stage, "stop_stage": lb.stage,
        "seed": seed, "coach_seat": c, "fixture_sha256": spec.sha256,
        "controller": {"declared": declared, "resolved": copy.deepcopy(ctrl.declaration), "state": ctrl.state()},
        "coach": _coach_status(lb), "prefix": _prefix(lb, stage),
        "observation_sha256": None if obs is None else _digest(obs),
        "save": lb.save(),
    }
    return Decision(outcome, obs, json.loads(json.dumps(checkpoint)))


# ---------------------------------------------------------------------------
# Forks
# ---------------------------------------------------------------------------

@dataclass
class Branch:
    """One continuation of a checkpoint. ``coach_actions`` are the coach's actions after the prefix, each with
    its index in the full action log and its gold cost (refund negative)."""

    lobby: Lobby
    controller: str
    coach_actions: list[dict[str, Any]] = field(default_factory=list)

    @property
    def result(self) -> dict[str, Any]:
        return norm_result(self.lobby)

    @property
    def coach(self) -> dict[str, Any]:
        return _coach_status(self.lobby)


def restore(checkpoint: dict[str, Any]) -> Lobby:
    """An independent live lobby at the checkpoint (the save is copied through JSON first)."""
    if checkpoint.get("schema") != CHECKPOINT_SCHEMA:
        raise CheckpointError(f"not a {CHECKPOINT_SCHEMA} document")
    lb = Lobby.restore(json.loads(json.dumps(checkpoint["save"])))
    if len(lb.actions) != checkpoint["prefix"]["length"]:
        raise CheckpointError("checkpoint prefix length does not match its save")
    return lb


def original_controller(checkpoint: dict[str, Any]) -> Controller:
    """The opening controller, rebuilt from its recorded declaration and state."""
    ctrl = make_controller(copy.deepcopy(checkpoint["controller"]["resolved"]))
    ctrl.load(copy.deepcopy(checkpoint["controller"]["state"]))
    return ctrl


def _play(lb: Lobby, coach: Callable[[Observation], Action], label: str) -> Branch:
    br = Branch(lb, label)
    c = lb.spec.coach_seat
    while True:
        seat = lb.advance()
        if seat is None:
            return br
        obs = lb.observation(seat)
        action = coach(obs)
        idx, n = len(lb.actions), len(lb.ledger)
        lb.step(action, seat)
        spent = -sum(e["gold_delta"] for e in lb.ledger[n:] if e["when"] == "planning" and e["seat"] == c)
        br.coach_actions.append({"index": idx, **lb.actions[idx], "cost": spent})


def fork(checkpoint: dict[str, Any], controller: Controller | Callable[[Observation], Action] | dict[str, Any] | str | None = None,
         *, label: str | None = None) -> Branch:
    """Restore the checkpoint and play to the end. ``controller=None`` resumes the original controller.
    Otherwise pass a declaration, a Controller, or any callable mapping the coach's observation to an action."""
    lb = restore(checkpoint)
    if controller is None:
        ctrl: Callable[[Observation], Action] = original_controller(checkpoint)
        label = label or "original"
    else:
        ctrl = _as_callable(controller)
        label = label or (json.dumps(controller, sort_keys=True) if isinstance(controller, dict) else
                          controller if isinstance(controller, str) else getattr(controller, "__name__", "alternate"))
    return _play(lb, ctrl, label)


def finish(checkpoint: dict[str, Any]) -> dict[str, Any]:
    """The final lobby result reached from this checkpoint with the original controller (for an eliminated or
    finished coach this is the only result: the coach does not act again)."""
    return fork(checkpoint).result


def play_uninterrupted(fixture: str | Path | LobbySpec, seed: int, opening: Controller | dict[str, Any] | str, *,
                       overrides: dict[int, str] | None = None) -> Branch:
    """The same game without stopping: the reference a resumed fork must reproduce."""
    spec = _spec(fixture)
    ctrl = opening if isinstance(opening, Controller) else make_controller(opening)
    return _play(Lobby(spec, seed, overrides=overrides), ctrl, "uninterrupted")


def compare(a: Branch, b: Branch) -> dict[str, Any]:
    """Which parts of two finished games differ: the action log, the ledger, per-seat state, rounds."""
    ra, rb = a.result, b.result
    return {"actions": ra["actions"] == rb["actions"], "ledger": ra["ledger"] == rb["ledger"],
            "seats": ra["seats"] == rb["seats"], "rounds": ra["rounds"] == rb["rounds"],
            "identical": ra == rb}


def first_difference(checkpoint: dict[str, Any], a: Branch, b: Branch) -> dict[str, Any] | None:
    """The first action after the prefix where two forks differ, with each side's action and gold cost."""
    start = checkpoint["prefix"]["length"]
    xa, xb = a.lobby.actions, b.lobby.actions
    for i in range(start, max(len(xa), len(xb))):
        pa = xa[i] if i < len(xa) else None
        pb = xb[i] if i < len(xb) else None
        if pa != pb:
            cost = {br.controller: next((x["cost"] for x in br.coach_actions if x["index"] == i), None) for br in (a, b)}
            return {"index": i, "after_prefix": i - start, "stage": (pa or pb)["stage"],
                    a.controller: pa, b.controller: pb, "cost": cost}
    return None


def coach_seat_variant(fixture: str | Path, seat: int, out: str | Path) -> Path:
    """Write a copy of a generated fixture with the coach moved to ``seat``: seat entries and per-seat round
    inputs are swapped with seat 0's. The copy is a different game (turn order and tie-breaks change), for
    testing a non-zero coach seat. ``out`` should sit next to the original so its relative paths resolve."""
    src = Path(fixture)
    doc = json.loads(src.read_text(encoding="utf-8"))
    c = int(doc["coach_seat"])
    if seat == c:
        raise CheckpointError(f"the coach is already seat {seat}")
    seats = doc["seats"]
    seats[c], seats[seat] = seats[seat], seats[c]
    seats[c]["seat"], seats[seat]["seat"] = c, seat
    for spec in (doc.get("scenario_outcomes") or {}).values():
        per = spec.get("seats")
        if isinstance(per, dict):
            a, b = per.pop(str(c), None), per.pop(str(seat), None)
            if b is not None:
                per[str(c)] = b
            if a is not None:
                per[str(seat)] = a
    doc["coach_seat"] = seat
    doc["name"] = f"{doc.get('name', src.stem)} (coach in seat {seat})"
    doc.pop("decision_opportunities", None)
    out = Path(out)
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    load_lobby(out)
    return out
