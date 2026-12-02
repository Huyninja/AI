"""Declared mechanics coverage, and per-branch handling of rules Riot has not fully documented."""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from .quests import SUPPORTED_QUESTS as QUESTS
from .scenario import Branch, Scenario

COVERAGE: list[tuple[str, str, str]] = [
    ("ordinary tier odds", "verified",
     "Per-slot tier odds from the 16.23.1 shop table; 11 level rows, each summing to 100%."),
    ("copy weighting and reservation", "implemented",
     "Within the rolled tier, eligible champion IDs are weighted by remaining copies x multiplier. Offers are "
     "reserved; a refresh releases unbought offers; a purchase moves the reserved copy to holdings once."),
    ("bag sizes", "partly documented",
     "Nine per legendary (incl. the seven-gold champions) is documented for 19.1; tiers 1-4 (30/25/18/10) are "
     "carried forward from patch 14.15."),
    ("refresh cost, XP purchases, shop slots and XP thresholds", "mixed evidence",
     "The launch notes document 7->8. Refresh price, XP purchase price, shop width, and levels 2-6, 8-9 use "
     "historical Riot evidence. The base XP amount per purchase remains an assumption."),
    ("Tibbers quest", "end-to-end",
     "2-star Annie holding an item must be fielded in a combat; the unlock fires after that combat, once, and "
     "reserves Tibbers in the rightmost slot of the next roll when stock exists."),
    ("other unlocks", "scenario input",
     "Already-resolved eligibility via player.unlocked, pending_guarantees or a phase's resolved_unlocks."),
    ("single pending guarantee", "implemented", "Rightmost slot of the next roll (paid or free) when stock exists."),
    ("simultaneous guarantees", "unresolved by Riot",
     "Explanation, unless assumptions.simultaneous_guarantees = one_per_roll_in_listed_order."),
    ("sold-out guarantee", "unresolved by Riot",
     "Explanation, unless assumptions.sold_out_guarantee = drop | keep_pending."),
    ("special shop slots (Malzahar instruments)", "not modeled",
     "Scenarios declare special_shop_slots = none; anything else returns an explanation."),
    ("pass-decay weight curve", "undisclosed",
     "Only the 20% floor and the reset on purchase are documented. When it can affect a target, the branch runs "
     "twice as an assumption-based sensitivity: weight 1.0 and weight 0.2."),
    ("competition reduction (4-5 cost unlockables)", "undisclosed",
     "Thresholds documented, multipliers not. Runs without the reduction and explains the bias direction, unless "
     "assumptions.competition_multiplier is given."),
    ("combat", "out of scope",
     "No combat outcomes are simulated. Combat steps only record who was fielded for post-combat unlock checks."),
]


@dataclass
class RunSpec:
    label: str
    pass_decay: str | None = None
    competition_multiplier: Fraction | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class BranchPlan:
    branch: Branch
    runs: list[RunSpec]
    blocked: list[str]
    notes: list[str]


def _may_unlock_before_deadline(sc: Scenario, branch: Branch) -> set[str]:
    """Champions this player has unlocked, or could unlock, before the deadline."""
    out = set(sc.unlocked) | set(sc.pending_guarantees)
    for ph in sc.phases[1:]:
        out |= set(ph.resolved_unlocks)
    if len(sc.phases) > 1:
        units = [[u.champion, u.star, u.location, u.items] for u in sc.holdings]
        for cid in sc.track_quests:
            spec = QUESTS[cid]
            req = sc.ruleset.champions[cid].unlock
            # Only the target changes during a run, so the quest can fire only if its condition already
            # holds or the target is the quest's subject.
            if spec["condition"](units, spec["subject"], req.field_in_combat) or branch.target.champion == spec["subject"]:
                out.add(cid)
    return out


def plan_branch(sc: Scenario, branch: Branch) -> BranchPlan:
    rs = sc.ruleset
    blocked: list[str] = []
    notes: list[str] = []
    target = rs.champions[branch.target.champion]

    if sc.special_shop_slots != "none":
        blocked.append(
            f"special_shop_slots = {sc.special_shop_slots!r}. Special slots such as Malzahar's instruments replace "
            "ordinary offers by rules this milestone does not model, so ordinary-slot odds would be wrong."
        )
    if len(sc.pending_guarantees) > 1 and sc.assumptions.get("simultaneous_guarantees") is None:
        blocked.append(
            "Two or more guarantees are pending (" + ", ".join(sc.pending_guarantees) + "). Riot does not document "
            "their order, slots or timing. Set assumptions.simultaneous_guarantees to run an assumption-based result."
        )
    for cid in sc.pending_guarantees:
        if sc.stock_at_refresh(cid) <= 0 and sc.assumptions.get("sold_out_guarantee") is None:
            blocked.append(
                f"The pending guarantee for {cid} has no stock left. Riot does not document what happens. Set "
                "assumptions.sold_out_guarantee to 'drop' or 'keep_pending'."
            )
    if blocked:
        return BranchPlan(branch, [], blocked, notes)

    # pass-decay curve
    decay_affected = sorted(
        c
        for c in _may_unlock_before_deadline(sc, branch)
        if rs.champions[c].shop_tier == target.shop_tier
        and sc.owned_copies(c) == 0
        and c not in sc.unlock_weight_multipliers
    )
    decay_choice = sc.assumptions.get("pass_decay")
    decay_runs: list[tuple[str | None, str]] = [(None, "")]
    if decay_affected:
        if decay_choice:
            decay_runs = [(decay_choice, f"assumption: pass decay = {decay_choice}")]
            notes.append(
                f"Pass-decay weights for {', '.join(decay_affected)} follow the scenario assumption "
                f"'{decay_choice}' (Riot documents only the 20% floor)."
            )
        else:
            decay_runs = [("none", "sensitivity: unlock weight 1.0"), ("floor", "sensitivity: unlock weight 0.2 (floor)")]
            notes.append(
                "Unresolved rule can affect this target: "
                + ", ".join(decay_affected)
                + f" (tier {target.shop_tier}, same as the target) "
                + ("is" if len(decay_affected) == 1 else "are")
                + " unlocked, or can unlock before the deadline, with no copies owned, so Riot's undisclosed "
                "pass-decay curve changes the weights. Reported as an assumption-based sensitivity: constant "
                "unlock weight 1.0 vs the documented 0.2 floor."
            )

    # competition reduction
    comp_m = sc.assumptions.get("competition_multiplier")
    thr = int(rs.value("competition_reduction_unlocker_threshold"))
    min_held = int(rs.value("competition_reduction_min_held"))
    target_hit = (
        target.is_unlockable
        and target.shop_tier >= 4
        and branch.target.owned_copies_goal > min_held
        and sc.unlockers(target.id) < thr
    )
    rivals = [
        c
        for c in sc.unlocked
        if c != target.id
        and rs.champions[c].shop_tier == target.shop_tier
        and rs.champions[c].shop_tier >= 4
        and sc.owned_copies(c) >= min_held
        and sc.unlockers(c) < thr
    ]
    comp_value: Fraction | None = None
    if target_hit or rivals:
        if comp_m is not None:
            comp_value = Fraction(str(comp_m))
            notes.append(f"Competition reduction applied with assumed multiplier {comp_m} (undisclosed by Riot).")
        else:
            direction = []
            if target_hit:
                direction.append("overstates the target's odds once you hold three copies")
            if rivals:
                direction.append(f"understates them because {', '.join(rivals)} would be suppressed")
            notes.append(
                "Unresolved rule can affect this target: the competition reduction for 4-5 cost unlockables has no "
                "published multiplier. This run omits it, which " + " and ".join(direction)
                + ". Set assumptions.competition_multiplier for an assumption-based run."
            )

    runs = []
    for choice, label in decay_runs:
        lab = label
        if comp_value is not None:
            lab = (lab + "; " if lab else "") + f"assumption: competition multiplier {comp_m}"
        runs.append(RunSpec(label=lab, pass_decay=choice, competition_multiplier=comp_value))
    return BranchPlan(branch, runs, [], notes)


def coverage_rows() -> list[dict[str, Any]]:
    return [{"mechanic": m, "status": s, "handling": h} for m, s, h in COVERAGE]
