"""Opt-in positioning behaviours for scripted opponents in the full-board lobby (training assumptions).

Every scripted seat keeps its economic policy (``opponent_policies.ScriptedPolicy``: buy, field, level, lock, roll,
hold). A positioning behaviour only acts where that policy would hold: it may first spend planning turns on ``move``
actions, at most ``MAX_MOVES_PER_PLANNING`` per planning phase, and then holds as before. A move is an ordinary legal
action from the seat's own ``legal_actions``: no gold, one planning turn, the same meaning as for the coach.

The behaviours and their weights are invented for training variety. They are named assumptions and make no claim about
how often real players position this way.

* ``stay``: never moves (the existing scripted behaviour).
* ``carry_corner``: moves its carry (the highest-star non-Tank on rows 3-4, then the Belt holder, then the lowest
  board index) to the nearer free back-row corner (row 4, column 1 or 7), unless it is already in a corner.
* ``front_spread``: when two front-row units stand in adjacent columns, moves the one farther from the centre column one
  column outward, so the front line has a gap.

Inputs. A behaviour reads the seat's ordinary observation (``stage``, ``phase``, ``board`` with hexes,
``legal_actions``) and the seat's own prior actions (``history``); the role of each champion (Tank or not) is static
public unit data. It never reads the pool, another seat's shop, board or behaviour, a save, pairings or combat.

Assignment. A fixture (or patch) opts in with ``"opponent_positioning"``::

    {"assumption": "...", "weights": {"stay": 1, "carry_corner": 1, "front_spread": 1},
     "seats": {"3": "carry_corner"}, "behavior_seed": 7}

Fixed ``seats`` entries win; every other scripted seat draws from ``weights`` with its own generator seeded from
``behavior_seed`` and the seat number only (``random.Random`` over ``_seed_int("tft-set19-opponent-positioning|...")``).
That stream is separate from shop draws, combat seeds and pairing draws, and it is used once, at episode creation.
The assignment is kept in saves and results (diagnostics), never in an observation.
"""

from __future__ import annotations

import math
import random
from typing import Any, Callable, Mapping

BEHAVIORS: dict[str, str] = {
    "stay": "never moves; the existing scripted positioning (training assumption)",
    "carry_corner": "moves the carry to the nearer free back-row corner once per planning phase (training assumption)",
    "front_spread": "opens a gap in an adjacent front line once per planning phase (training assumption)",
}
MAX_MOVES_PER_PLANNING = 1
ASSUMPTION = ("Invented positioning behaviours for scripted training opponents. Names and weights are training "
              "assumptions with no claim about real player frequencies.")
CONFIG_KEYS = {"assumption", "weights", "seats", "behavior_seed"}
CENTRE_COL = 4


class PositioningConfigError(ValueError):
    pass


def validate(cfg: Any, scripted: list[int]) -> dict[str, Any]:
    """The config with defaults filled in; raises on anything malformed."""
    if not isinstance(cfg, dict) or set(cfg) - CONFIG_KEYS:
        raise PositioningConfigError(f"opponent_positioning takes the keys {sorted(CONFIG_KEYS)}, got {cfg!r}")
    w = cfg.get("weights", {"stay": 1})
    if not isinstance(w, dict) or not w or any(k not in BEHAVIORS for k in w) or any(
            type(v) not in (int, float) or v < 0 for v in w.values()) or sum(w.values()) <= 0:
        raise PositioningConfigError(f"weights must map behaviours {sorted(BEHAVIORS)} to non-negative numbers with a "
                                     f"positive sum, got {w!r}")
    for k, v in w.items():  # NaN passes "v < 0"; infinities and huge integers have no float the sampler can use
        try:
            fv = float(v)
        except OverflowError:
            raise PositioningConfigError(f"weight {k} (an integer of {len(str(abs(v)))} digits) is not representable "
                                         "as a finite float") from None
        if not math.isfinite(fv):
            raise PositioningConfigError(f"weight {k}={v!r} must be finite")
    if max(float(v) for v in w.values()) <= 0:
        raise PositioningConfigError(f"weights need a positive sum, got {w!r}")
    seats = cfg.get("seats", {})
    if not isinstance(seats, dict) or any(k not in {str(i) for i in scripted} or v not in BEHAVIORS
                                          for k, v in seats.items()):
        raise PositioningConfigError(f"seats must map scripted seat numbers {scripted} (as strings) to behaviours")
    bs = cfg.get("behavior_seed", 0)
    if type(bs) is not int:
        raise PositioningConfigError(f"behavior_seed must be a JSON integer, got {bs!r}")
    return {"assumption": cfg.get("assumption", ASSUMPTION), "weights": dict(sorted(w.items())),
            "seats": dict(sorted(seats.items(), key=lambda kv: int(kv[0]))), "behavior_seed": bs}


def assign(cfg: dict[str, Any], scripted: list[int], seed_int: Callable[[str], int]) -> dict[int, str]:
    """Each scripted seat's behaviour: fixed, else one draw from the weights on the seat's own stream."""
    names = list(cfg["weights"])
    weights = {n: float(v) for n, v in cfg["weights"].items()}
    total = math.fsum(weights.values()) if math.isfinite(sum(weights.values())) else math.inf
    if not math.isfinite(total):
        # The finite weights' sum overflows: sample on weights scaled by the largest one (the same proportions).
        top = max(weights.values())
        weights = {n: v / top for n, v in weights.items()}
        total = math.fsum(weights.values())
    else:
        total = float(sum(cfg["weights"].values()))  # unchanged arithmetic: existing assignments stay identical
    positive = [n for n in names if weights[n] > 0]
    out = {}
    for i in scripted:
        fixed = cfg["seats"].get(str(i))
        if fixed is not None:
            out[i] = fixed
            continue
        r = random.Random(seed_int(f"tft-set19-opponent-positioning|{cfg['behavior_seed']}|seat {i}")).random() * total
        acc = 0.0
        pick = positive[-1]  # only if rounding puts r at the total: never a zero-weight behaviour
        for n in names:
            acc += weights[n]
            if r < acc and weights[n] > 0:
                pick = n
                break
        out[i] = pick
    return out


def _find_move(legal: list[Mapping[str, Any]], index: int, hx: list[int]) -> dict[str, Any] | None:
    return next((dict(a) for a in legal if a["type"] == "move" and a["index"] == index and list(a["hex"]) == hx), None)


def choose_move(behavior: str, obs: Mapping[str, Any], roles: Mapping[str, str]) -> dict[str, Any] | None:
    """The behaviour's move from the seat's own observation, or None. Pure: the same visible input, the same move."""
    board = list(obs["board"])
    legal = list(obs["legal_actions"])
    if behavior == "carry_corner":
        cands = [(k, u) for k, u in enumerate(board) if roles.get(u["champion"]) != "Tank" and u["hex"][0] >= 3]
        if not cands:
            return None
        k, u = max(cands, key=lambda kv: (kv[1]["star"], kv[1]["items"], -kv[0]))
        if u["hex"] in ([4, 1], [4, 7]):
            return None
        near = [4, 1] if u["hex"][1] <= CENTRE_COL else [4, 7]
        far = [4, 7] if near == [4, 1] else [4, 1]
        return _find_move(legal, k, near) or _find_move(legal, k, far)
    if behavior == "front_spread":
        front = sorted(((k, u) for k, u in enumerate(board) if u["hex"][0] == 1), key=lambda kv: kv[1]["hex"][1])
        for (ka, a), (kb, b) in zip(front, front[1:]):
            ca, cb = a["hex"][1], b["hex"][1]
            if cb - ca != 1:
                continue
            first = [(ka, [1, ca - 1]), (kb, [1, cb + 1])]
            if abs(cb - CENTRE_COL) > abs(ca - CENTRE_COL):
                first.reverse()
            for k, hx in first:
                m = _find_move(legal, k, hx)
                if m is not None:
                    return m
        return None
    return None


class PositioningPolicy:
    """``policy(observation) -> action``: the seat's economic policy, with the behaviour's moves before a hold."""

    def __init__(self, base: Callable[[Mapping[str, Any]], dict[str, Any]], behavior: str,
                 history: Callable[[], list[dict[str, Any]]], roles: Mapping[str, str]):
        if behavior not in BEHAVIORS:
            raise PositioningConfigError(f"unknown behaviour {behavior!r}")
        self.base, self.behavior, self.history, self.roles = base, behavior, history, dict(roles)

    def __repr__(self) -> str:
        return f"PositioningPolicy({self.base!r}, {self.behavior!r})"

    def __call__(self, obs: Mapping[str, Any]) -> dict[str, Any]:
        a = self.base(obs)
        if a.get("type") != "hold" or self.behavior == "stay" or obs.get("phase") != "planning":
            return a
        moved = sum(1 for x in self.history() if x.get("stage") == obs["stage"] and x.get("type") == "move")
        if moved >= MAX_MOVES_PER_PLANNING:
            return a
        return choose_move(self.behavior, obs, self.roles) or a
