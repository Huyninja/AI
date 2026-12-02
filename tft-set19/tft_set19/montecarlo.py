"""Seeded, chunked Monte Carlo over one compiled branch.

Trials are split into fixed-size chunks. Chunk ``k`` uses
``random.Random(sha256(seed | k))``, and every accumulated quantity is an
integer, so results are identical for any worker count.

Every branch, variant and sensitivity run uses the same streams (common random
numbers). Each run is still an unbiased estimate on its own, and differences
between runs come from the decisions and inputs rather than from different luck.
Every slot draw consumes exactly two random numbers, so a change confined to
one tier (e.g. more Ahri held by opponents) leaves the draws of other tiers
aligned.
"""

from __future__ import annotations

import hashlib
import math
import os
import random
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

from .engine import CompiledBranch, RandomChooser, Session

CHUNK_SIZE = 2_000

_SUM_FIELDS = ("end_gold", "spend_roll", "spend_xp", "spend_units", "rolls", "seen_offers", "unbuyable_sightings")


def chunk_seed(seed: int, cp: CompiledBranch, chunk: int) -> int:
    material = f"tft-set19|{seed}|{chunk}"
    return int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big")


@dataclass
class Accumulator:
    n: int = 0
    bought: int = 0
    seen_enough: int = 0
    xp_plan_failed: int = 0
    sums: dict[str, int] = field(default_factory=lambda: {k: 0 for k in _SUM_FIELDS})
    sumsq: dict[str, int] = field(default_factory=lambda: {k: 0 for k in _SUM_FIELDS})
    end_level: dict[int, int] = field(default_factory=dict)
    hit_phase: dict[int, int] = field(default_factory=dict)

    def add(self, o) -> None:
        self.n += 1
        self.bought += o.bought
        self.seen_enough += o.seen_enough
        self.xp_plan_failed += o.xp_plan_failed
        s, q = self.sums, self.sumsq
        for k in _SUM_FIELDS:
            v = getattr(o, k)
            s[k] += v
            q[k] += v * v
        self.end_level[o.end_level] = self.end_level.get(o.end_level, 0) + 1
        self.hit_phase[o.hit_phase] = self.hit_phase.get(o.hit_phase, 0) + 1

    def merge(self, other: "Accumulator") -> None:
        self.n += other.n
        self.bought += other.bought
        self.seen_enough += other.seen_enough
        self.xp_plan_failed += other.xp_plan_failed
        for k in _SUM_FIELDS:
            self.sums[k] += other.sums[k]
            self.sumsq[k] += other.sumsq[k]
        for d, od in ((self.end_level, other.end_level), (self.hit_phase, other.hit_phase)):
            for k, v in od.items():
                d[k] = d.get(k, 0) + v

    def mean(self, k: str) -> float:
        return self.sums[k] / self.n if self.n else float("nan")

    def stderr(self, k: str) -> float:
        if self.n < 2:
            return float("nan")
        m = self.sums[k] / self.n
        var = (self.sumsq[k] - self.n * m * m) / (self.n - 1)
        return math.sqrt(max(var, 0.0) / self.n)


def wilson_interval(successes: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson score interval (default 95%) for a binomial proportion."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    lo = 0.0 if successes == 0 else max(0.0, centre - half)
    hi = 1.0 if successes == n else min(1.0, centre + half)
    return (lo, hi)


def run_chunk(cp: CompiledBranch, seed: int, chunk: int, n: int) -> Accumulator:
    rng = random.Random(chunk_seed(seed, cp, chunk))
    chooser = RandomChooser(rng)
    acc = Accumulator()
    for _ in range(n):
        acc.add(Session(cp, chooser).run())
    return acc


def iter_outcomes(cp: CompiledBranch, trials: int, seed: int):
    """Yield each trial's TrialOutcome in trial order, from the same streams as ``simulate``."""
    k = 0
    left = trials
    while left > 0:
        n = min(CHUNK_SIZE, left)
        chooser = RandomChooser(random.Random(chunk_seed(seed, cp, k)))
        for _ in range(n):
            yield Session(cp, chooser).run()
        left -= n
        k += 1


def _chunk_job(args):
    cp, seed, chunk, n = args
    return run_chunk(cp, seed, chunk, n)


def resolve_workers(workers: int | str | None, trials: int) -> int:
    if workers in (None, "auto"):
        return min(os.cpu_count() or 1, 8) if trials >= 100_000 else 1
    return max(1, int(workers))


def simulate(cp: CompiledBranch, trials: int, seed: int, workers: int = 1) -> tuple[Accumulator, float]:
    """Run ``trials`` seeded trials. Returns the accumulator and wall-clock seconds."""
    if cp.exact:
        raise ValueError("compile with exact=False for sampling")
    chunks = []
    k = 0
    left = trials
    while left > 0:
        n = min(CHUNK_SIZE, left)
        chunks.append((cp, seed, k, n))
        left -= n
        k += 1
    t0 = time.perf_counter()
    total = Accumulator()
    if workers <= 1 or len(chunks) == 1:
        for job in chunks:
            total.merge(_chunk_job(job))
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for acc in ex.map(_chunk_job, chunks, chunksize=1):
                total.merge(acc)
    return total, time.perf_counter() - t0
