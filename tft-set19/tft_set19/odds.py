"""Closed-form probability that one ordinary shop slot offers a given champion.

    P(slot = X) = P(tier of X | level) * w(X) / sum of w over eligible champions of that tier
    w(c)        = remaining copies of c * weight multiplier of c

Tiers whose eligible stock is empty are skipped and the level odds renormalized
(ruleset assumption ``empty_tier_policy``). A locked unlockable is not eligible,
so its ordinary probability is exactly zero.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Mapping

from .ruleset import TIERS, Ruleset


def slot_probability(
    rs: Ruleset,
    level: int,
    champion: str,
    remaining: Mapping[str, int],
    unlocked: set[str] | frozenset[str] = frozenset(),
    multipliers: Mapping[str, Fraction] | None = None,
) -> Fraction:
    multipliers = multipliers or {}
    champ = rs.champions[champion]

    def eligible(cid: str) -> bool:
        c = rs.champions[cid]
        return not c.is_unlockable or cid in unlocked

    if not eligible(champion) or remaining.get(champion, 0) <= 0:
        return Fraction(0)
    odds = rs.shop_odds[level]
    tier_weight: dict[int, Fraction] = {t: Fraction(0) for t in TIERS}
    for cid, c in rs.champions.items():
        if eligible(cid):
            tier_weight[c.shop_tier] += remaining.get(cid, 0) * Fraction(multipliers.get(cid, 1))
    stocked_odds = sum(Fraction(odds[t - 1]) for t in TIERS if tier_weight[t] > 0)
    if stocked_odds == 0:
        return Fraction(0)
    p_tier = Fraction(odds[champ.shop_tier - 1]) / stocked_odds
    w = remaining[champion] * Fraction(multipliers.get(champion, 1))
    return p_tier * w / tier_weight[champ.shop_tier]


def full_pool(rs: Ruleset) -> dict[str, int]:
    return {cid: rs.bag_size(cid) for cid in rs.champions}


def scenario_pool(sc) -> dict[str, int]:
    """Copies available at the scenario's next refresh (its current shop's offers released)."""
    return {cid: sc.ruleset.bag_size(cid) - sc.owned_copies(cid) - sc.outside_copies(cid) for cid in sc.ruleset.champions}


def shop_probability_at_least_one(p_slot: Fraction, slots: int) -> float:
    """Approximation (independent slots) used only for explanatory text."""
    return 1 - (1 - float(p_slot)) ** slots
