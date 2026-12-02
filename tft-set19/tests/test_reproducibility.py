"""Seeding: same seed -> same numbers, for any worker count; different seed -> different numbers."""

from tft_set19.engine import compile_branch
from tft_set19.montecarlo import CHUNK_SIZE, simulate, wilson_interval
from tft_set19.scenario import load_scenario

from .conftest import MIDGAME


def _acc_tuple(acc):
    return (acc.n, acc.bought, acc.seen_enough, dict(acc.sums), dict(acc.sumsq), acc.end_level, acc.hit_phase)


def test_same_seed_is_reproducible_and_worker_count_invariant():
    sc = load_scenario(MIDGAME)
    cp = compile_branch(sc, sc.branch("A_roll7_ahri"))
    n = 2 * CHUNK_SIZE + 500  # three chunks, the last one partial
    a, _ = simulate(cp, n, seed=123)
    b, _ = simulate(cp, n, seed=123)
    c, _ = simulate(cp, n, seed=123, workers=2)
    d, _ = simulate(cp, n, seed=124)
    assert _acc_tuple(a) == _acc_tuple(b) == _acc_tuple(c)
    assert _acc_tuple(a) != _acc_tuple(d)
    assert a.n == n


def test_common_random_numbers_keep_unrelated_branches_identical_across_variants():
    """Adding Ahri copies to opponents changes only tier-4 weights; the Syndra branch sees the same draws."""
    base = load_scenario(MIDGAME)
    contested = load_scenario(MIDGAME, variant="ahri_contested")
    a, _ = simulate(compile_branch(base, base.branch("C_roll7_syndra")), 3000, seed=9)
    b, _ = simulate(compile_branch(contested, contested.branch("C_roll7_syndra")), 3000, seed=9)
    assert (a.bought, a.sums) == (b.bought, b.sums)
    x, _ = simulate(compile_branch(base, base.branch("A_roll7_ahri")), 3000, seed=9)
    y, _ = simulate(compile_branch(contested, contested.branch("A_roll7_ahri")), 3000, seed=9)
    assert y.bought < x.bought  # fewer Ahri copies left, same luck


def test_wilson_interval_contains_estimate():
    lo, hi = wilson_interval(42, 100)
    assert lo < 0.42 < hi and 0.32 < lo and hi < 0.52
    assert wilson_interval(0, 100)[0] == 0.0
