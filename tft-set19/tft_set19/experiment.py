"""Run every branch of a scenario (and its variants) and collect a JSON-serializable result."""

from __future__ import annotations

import datetime as _dt
import platform
import time
from fractions import Fraction
from pathlib import Path
from typing import Any

from . import __version__
from .coverage import coverage_rows, plan_branch
from .engine import UnresolvedRule, compile_branch
from .montecarlo import CHUNK_SIZE, simulate, wilson_interval
from .odds import scenario_pool, slot_probability
from .scenario import Scenario, load_raw, load_scenario, variant_names

OUTCOME_KIND = (
    "Simulated shop and economy outcomes only. Combat is not simulated: combat steps only record which units "
    "were fielded, for post-combat unlock checks. No win/loss, damage or placement is produced."
)


def _frac(x: Fraction) -> dict[str, Any]:
    return {"exact": f"{x.numerator}/{x.denominator}", "value": float(x)}


def target_analysis(sc: Scenario) -> list[dict[str, Any]]:
    rs = sc.ruleset
    pool = scenario_pool(sc)
    out = []
    levels = sorted({sc.level, min(sc.level + 1, rs.max_level)})
    seen = set()
    for b in sc.branches:
        cid = b.target.champion
        if cid in seen:
            continue
        seen.add(cid)
        ch = rs.champions[cid]
        tier_ids = [
            c for c, cc in rs.champions.items()
            if cc.shop_tier == ch.shop_tier and (not cc.is_unlockable or c in sc.unlocked)
        ]
        out.append(
            {
                "champion": cid,
                "name": ch.name,
                "shop_tier": ch.shop_tier,
                "price": ch.price,
                "bag_size": rs.bag_size(cid),
                "owned_copies": sc.owned_copies(cid),
                "outside_copies": sc.outside_copies(cid),
                "pool_at_next_refresh": pool[cid],
                "eligible_in_tier": len(tier_ids),
                "tier_pool_at_next_refresh": sum(pool[c] for c in tier_ids),
                "tier_odds_by_level": {str(lv): rs.shop_odds[lv][ch.shop_tier - 1] for lv in levels},
                "p_slot_by_level": {
                    str(lv): _frac(
                        slot_probability(rs, lv, cid, pool, set(sc.unlocked), sc.unlock_weight_multipliers)
                    )
                    for lv in levels
                },
            }
        )
    return out


def rules_used(sc: Scenario, max_level_reached: int) -> list[dict[str, Any]]:
    rs = sc.ruleset
    keys = [f"bag_size.tier_{t}" for t in (1, 2, 3, 4, 5)] + [
        "unlockable_bag_matches_tier",
        "shop_slots",
        "refresh_cost",
        "refresh_release_order",
        "empty_tier_policy",
        "combine_needs_no_bench_slot",
    ]
    uses_xp = any(s.do != "roll" for b in sc.branches for s in b.plan) or any(p.auto_xp for p in sc.phases)
    if uses_xp:
        keys += ["xp_purchase_cost", "xp_purchase_amount"]
        keys += [f"xp_to_next_level.{lv}" for lv in range(sc.level, max(sc.level, max_level_reached) + 1)]
    if sc.pending_guarantees or len(sc.phases) > 1 and (sc.track_quests or any(p.resolved_unlocks for p in sc.phases)):
        keys += ["guarantee_slot", "guarantee_reserved_before_ordinary_slots"]
    out = []
    for k in keys:
        if rs.has_rule(k):
            r = rs.rule(k)
            out.append({"key": k, "value": str(r.value), "status": r.status, "source": r.source, "note": r.note})
    return out


def run_scenario(
    sc: Scenario,
    *,
    trials: int,
    seed: int,
    workers: int = 1,
    branches: list[str] | None = None,
) -> dict[str, Any]:
    vres: dict[str, Any] = {
        "name": sc.variant,
        "warnings": list(sc.warnings),
        "edits": list(sc.edits),
        "assumptions": {k: v for k, v in sc.assumptions.items()},
        "mechanics_overrides": [
            {"key": r.key, "value": str(r.value), "note": r.note} for r in sc.ruleset.overrides()
        ],
        "start": {
            "level": sc.level,
            "xp": sc.xp,
            "gold": sc.gold,
            "bench_free_slots": sc.bench_free_slots,
            "holdings": [
                {"champion": u.champion, "star": u.star, "location": u.location, "items": u.items, "copies": u.copies}
                for u in sc.holdings
            ],
            "opponents_held": dict(sc.opponents_held),
            "unseen_held": dict(sc.unseen_held),
            "other_shops_reserved": dict(sc.other_shops_reserved),
            "unlocked": sorted(sc.unlocked),
            "pending_guarantees": list(sc.pending_guarantees),
            "current_shop": list(sc.current_shop) if sc.current_shop else ("generate_at_start" if sc.generate_shop_at_start else None),
            "special_shop_slots": sc.special_shop_slots,
        },
        "timeline": {
            "economy": sc.economy,
            "round_start_order": list(sc.round_start_order),
            "phases": [
                {
                    "index": i,
                    "label": p.label,
                    "income": p.income,
                    "auto_xp": p.auto_xp,
                    "free_shop": p.free_shop,
                    "opponent_purchases": dict(p.opponent_purchases),
                    "resolved_unlocks": list(p.resolved_unlocks),
                }
                for i, p in enumerate(sc.phases)
            ],
            "deadline": sc.deadline_label,
        },
        "targets": target_analysis(sc),
        "branches": [],
    }
    max_level_reached = sc.level
    for b in sc.branches:
        if branches and b.name not in branches:
            continue
        plan = plan_branch(sc, b)
        bres: dict[str, Any] = {
            "name": b.name,
            "description": b.description,
            "target": {"champion": b.target.champion, "owned_copies_goal": b.target.owned_copies_goal},
            "copies_needed": b.target.owned_copies_goal - sc.owned_copies(b.target.champion),
            "min_gold_reserve": b.min_gold_reserve,
            "unit_purchases_respect_reserve": b.unit_purchases_respect_reserve,
            "stop_rolling_when_target_unaffordable": b.stop_rolling_when_target_unaffordable,
            "lock_shop_when_target_unaffordable": b.lock_shop_when_target_unaffordable,
            "plan": [
                {k: v for k, v in (("phase", s.phase), ("do", s.do), ("max_rolls", s.max_rolls),
                                   ("times", s.times if s.do == "buy_xp" else None), ("level", s.level)) if v is not None}
                for s in b.plan
            ],
            "notes": plan.notes,
            "blocked": plan.blocked,
            "runs": [],
        }
        for spec in plan.runs:
            cp = compile_branch(
                sc, b, pass_decay=spec.pass_decay, competition_multiplier=spec.competition_multiplier, run_label=spec.label
            )
            try:
                acc, secs = simulate(cp, trials, seed, workers)
            except UnresolvedRule as exc:
                if str(exc) not in bres["blocked"]:
                    bres["blocked"].append(str(exc))
                continue
            lo, hi = wilson_interval(acc.bought, acc.n)
            max_level_reached = max([max_level_reached] + list(acc.end_level))
            bres["runs"].append(
                {
                    "label": spec.label or "base",
                    "trials": acc.n,
                    "runtime_seconds": round(secs, 3),
                    "p_bought": acc.bought / acc.n,
                    "p_bought_ci95_wilson": [lo, hi],
                    "p_seen_enough": acc.seen_enough / acc.n,
                    "mean": {k: acc.mean(k) for k in acc.sums},
                    "stderr": {k: acc.stderr(k) for k in acc.sums},
                    "end_level": {str(k): v for k, v in sorted(acc.end_level.items())},
                    "hit_phase": {str(k): v for k, v in sorted(acc.hit_phase.items())},
                    "xp_plan_failed": acc.xp_plan_failed,
                }
            )
        vres["branches"].append(bres)
    vres["rules_used"] = rules_used(sc, max_level_reached)
    return vres


def run_experiment(
    scenario_path: str | Path,
    *,
    trials: int = 20_000,
    seed: int = 19,
    workers: int = 1,
    variants: list[str] | None = None,
    edits: dict[str, Any] | None = None,
    branches: list[str] | None = None,
) -> dict[str, Any]:
    raw, path, digest = load_raw(scenario_path)
    names = ["base"] + variant_names(raw)
    chosen = names if not variants or variants == ["all"] else variants
    t0 = time.perf_counter()
    started = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    results = []
    first: Scenario | None = None
    for v in chosen:
        sc = load_scenario(path, variant=v, edits=edits)
        first = first or sc
        vres = run_scenario(sc, trials=trials, seed=seed, workers=workers, branches=branches)
        spec = next((x for x in raw.get("variants", []) if x["name"] == v), None)
        vres["description"] = spec.get("description", "") if spec else "scenario as written"
        results.append(vres)
    assert first is not None
    rs = first.ruleset
    return {
        "tool": f"tft-set19 {__version__}",
        "set": 19,
        "patch": rs.patch,
        "data_version": rs.data_version,
        "ruleset": rs.name,
        "snapshot_sha256": rs.snapshot_sha256,
        "scenario": {
            "name": first.name,
            "file": str(path),
            "sha256": digest,
            "description": first.description,
        },
        "seed": seed,
        "trials_per_run": trials,
        "workers": workers,
        "chunk_size": CHUNK_SIZE,
        "started_utc": started,
        "runtime_seconds_total": round(time.perf_counter() - t0, 3),
        "python": platform.python_version(),
        "outcome_kind": OUTCOME_KIND,
        "variants": results,
        "coverage": coverage_rows(),
    }
