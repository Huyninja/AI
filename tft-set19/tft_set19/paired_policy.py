"""Observation-only selectors trained on paired development rollouts.

For each feasible alternative, choose its three nearest distinct training feature
vectors (or all available if fewer). Distance is Euclidean on the fixed scales
below. Equal distances use lexicographic feature order. Average the within-context
mean survival deltas with equal weight per context, including exact matches in the
same rule. Each paired rollout within a context has equal weight and uses that
rollout's actual feasible reference. The reference has gain zero. An arm must
beat it strictly, and tied positive arms use the supplied feasible order.

The guarded selector also requires mean gain strictly above 0.08 and at least
two development starts with positive net delta across the selected records.
Repeated seeds or histories of the same start count as one source of support.
"""

import math
from collections import Counter, defaultdict
from fractions import Fraction

from .coach_lab import CARRIES, PLANS, targets
from .lobby import COMBAT_ROSTER


SCHEMA = "tft-paired-gain/v1"
VARIANTS = ("fixed", "knn", "guarded")


def features(obs, history=None):
    """A JSON feature vector from the acting player's current view and opening decision."""
    keep, alternate = targets(obs)
    gold, xp = obs["gold"], obs["xp"]
    xp_to_next = obs["xp_to_next"]
    missing_xp = max(0, xp_to_next - xp) if xp_to_next is not None else 0
    xp_gold = math.ceil(missing_xp / obs["xp_purchase_amount"]) * obs["xp_purchase_cost"]
    vector = [
        obs["hp"] / 100, gold / 50, obs["level"] / 10,
        xp / max(1, xp_to_next or 0), missing_xp / 100,
        max(0, xp_gold - gold) / 50, obs["bench_free"] / 9,
        obs["streak"]["length"] / 6, int(obs["streak"]["type"] == "win"),
    ]
    for champion in COMBAT_ROSTER:
        copies = obs["owned_copies"].get(champion, 0)
        needed = 3 - copies if copies < 3 else max(0, 9 - copies)
        stars = max((u["star"] for u in obs["board"] if u["champion"] == champion), default=0)
        slots = [slot for slot in obs["shop_slots"] if slot["champion"] == champion]
        prices = [slot["price"] for slot in slots if slot["buyable"]]
        # Prices concern one immediate purchase. The offer count distinguishes
        # buying down to zero from having no executable purchase.
        vector.extend([
            int(champion == keep), int(champion == alternate), stars / 3,
            copies / 9, needed / 9, sum(slot["affordable"] for slot in slots) / 5,
            len(prices) / 5, (gold - min(prices)) / 50 if prices else 0,
        ])
    plan, target = history if history is not None else (None, None)
    vector.extend(int(plan == name) for name in PLANS)
    vector.extend(int(target == champion) for champion in CARRIES)
    return vector


def fit(records, reference, variant):
    """Aggregate paired outcomes. The nominal reference may have a legal fallback."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown paired policy variant: {variant}")
    model = {"schema": SCHEMA, "variant": variant, "reference": reference, "contexts": []}
    if variant == "fixed":
        return model

    # Group labels only during fitting. Anonymous indices let the guard deduplicate
    # training starts across neighbors without exposing any fixture or seed to inference.
    records = list(records)
    start_index = {name: i for i, name in enumerate(sorted({row["start"] for row in records}))}
    contexts = defaultdict(dict)
    dimension = None
    for row in records:
        x = tuple(row["x"])
        if not x or not all(math.isfinite(value) for value in x):
            raise ValueError("training feature vectors must be finite and nonempty")
        if dimension is not None and len(x) != dimension:
            raise ValueError("training feature dimensions differ")
        dimension = len(x)
        outcomes = row["outcomes"]
        if row["reference"] not in outcomes or any(value not in (0, 1) for value in outcomes.values()):
            raise ValueError("expected paired binary outcomes including the actual reference")
        ref_alive = outcomes[row["reference"]]
        arms = contexts[x]
        for arm, alive in outcomes.items():
            if arm not in arms:
                arms[arm] = [0, 0, Counter()]
            delta = alive - ref_alive
            arms[arm][0] += delta
            arms[arm][1] += 1
            arms[arm][2][start_index[row["start"]]] += delta

    for x, arms in sorted(contexts.items()):
        summary = {}
        for arm, (total, count, starts) in sorted(arms.items()):
            # Zero net contributions cannot affect another context's net sum.
            summary[arm] = [total, count, sorted([i, net] for i, net in starts.items() if net)]
        model["contexts"].append({"x": list(x), "arms": summary})
    return model


def choose(model, x, feasible, reference):
    """Select an executable arm, defaulting to the actual reference in sparse regions."""
    if model["schema"] != SCHEMA or model["variant"] not in VARIANTS:
        raise ValueError("expected a paired-gain policy")
    feasible = tuple(feasible)
    if reference not in feasible:
        raise ValueError("the actual reference must be feasible")
    if model["variant"] == "fixed" or not model["contexts"]:
        return reference

    # fit emits sorted contexts, so a stable distance sort preserves feature order.
    neighbors = sorted(model["contexts"], key=lambda row: math.dist(x, row["x"]))
    guarded = model["variant"] == "guarded"
    best_gain = Fraction(2, 25) if guarded else 0
    best = reference
    for arm in feasible:
        if arm == reference:
            continue
        local = []
        for row in neighbors:
            if arm in row["arms"]:
                local.append(row["arms"][arm])
                if len(local) == 3:
                    break
        if not local:
            continue
        gain = sum(Fraction(total, count) for total, count, _ in local) / len(local)
        if gain <= best_gain:
            continue
        if guarded:
            by_start = Counter()
            for _, _, starts in local:
                for i, net in starts:
                    by_start[i] += net
            if sum(net > 0 for net in by_start.values()) < 2:
                continue
        best, best_gain = arm, gain
    return best
