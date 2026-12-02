"""Exact outcome distributions by enumerating every random choice of the real engine.

``ScriptedChooser`` replays a prefix of choice indices and then takes the
first positive-weight option. A depth-first walk over all prefixes visits each
complete choice path once; the product of ``weight / total`` along a path is
its exact probability (``fractions.Fraction``). Because it drives the same
``Session`` code as the sampler, it checks the sampler's randomness, and the
hand-derived tests in ``tests/`` check the mechanics independently.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from .engine import CompiledBranch, TrialOutcome, run_trial


class PathLimitExceeded(RuntimeError):
    pass


class ScriptedChooser:
    __slots__ = ("prefix", "trace")

    def __init__(self, prefix: tuple[int, ...]):
        self.prefix = prefix
        self.trace: list[tuple[int, tuple, object]] = []

    def pick(self, weights, total) -> int:
        pos = len(self.trace)
        w = tuple(weights)
        if pos < len(self.prefix):
            i = self.prefix[pos]
        else:
            i = next(k for k, x in enumerate(w) if x > 0)
        self.trace.append((i, w, total))
        return i


@dataclass
class ExactResult:
    paths: int
    p_bought: Fraction
    p_seen_enough: Fraction
    e_end_gold: Fraction
    e_spend_roll: Fraction
    e_spend_xp: Fraction
    e_spend_units: Fraction
    e_rolls: Fraction
    distribution: list[tuple[Fraction, TrialOutcome]]


def enumerate_paths(trial: Callable[[ScriptedChooser], object], max_paths: int = 200_000):
    """Yield ``(probability, result)`` for every complete choice path of ``trial``."""
    stack: list[tuple[int, ...]] = [()]
    count = 0
    while stack:
        prefix = stack.pop()
        chooser = ScriptedChooser(prefix)
        result = trial(chooser)
        count += 1
        if count > max_paths:
            raise PathLimitExceeded(f"more than {max_paths} paths; use sampling for this scenario")
        p = Fraction(1)
        for i, w, total in chooser.trace:
            p *= Fraction(w[i]) / Fraction(total)
        yield p, result
        trace = chooser.trace
        for pos in range(len(prefix), len(trace)):
            i, w, _ = trace[pos]
            base = tuple(t[0] for t in trace[:pos])
            for j in range(len(w) - 1, i, -1):
                if w[j] > 0:
                    stack.append(base + (j,))


def exact_branch(cp: CompiledBranch, max_paths: int = 200_000) -> ExactResult:
    if not cp.exact:
        raise ValueError("compile the branch with exact=True for exact enumeration")
    dist = list(enumerate_paths(lambda ch: run_trial(cp, ch), max_paths))
    total = sum(p for p, _ in dist)
    if total != 1:
        raise AssertionError(f"path probabilities sum to {total}, not 1")

    def e(attr: str) -> Fraction:
        return sum((p * getattr(o, attr) for p, o in dist), Fraction(0))

    return ExactResult(
        paths=len(dist),
        p_bought=sum((p for p, o in dist if o.bought), Fraction(0)),
        p_seen_enough=sum((p for p, o in dist if o.seen_enough), Fraction(0)),
        e_end_gold=e("end_gold"),
        e_spend_roll=e("spend_roll"),
        e_spend_xp=e("spend_xp"),
        e_spend_units=e("spend_units"),
        e_rolls=e("rolls"),
        distribution=dist,
    )
