"""CPU-to-GPU data interface for the two-stage coach (v3): encoder, schema, action sets and the labeled collector.

``encode(stage, observation, history=None)`` turns one player view into ``{"x", "mask", "reference"}``:

* ``x`` -- ``paired_policy.features`` (50 values, unchanged) followed by the v3 additions in
  ``V3_FEATURES``: a 5-1 stage flag and the public item features. Every value comes from the observation
  and, at 5-1, the opening history ``(plan, target)``. Nothing else is read.
* ``mask`` -- one entry per action in the stage's fixed order; 1 marks a *canonical legal* action.
  An action is 0 when it is illegal (``switch_*`` without a visible alternative) or when it is a legal
  alias of an earlier action in the order (``alias_of``). Row provenance keeps the two apart.
* ``reference`` -- the index of the fallback actually used by the fixed policy: at 4-5 the canonical of
  ``two_stage_rollout.opening_ref`` (``switch_now`` when available, else ``keep_now``), at 5-1 ``continue``.

**Aliases are established by construction, never by sampled results.** Two actions alias only when they
build the same controller from this point on: the same target carry and the same *effective* roll window.
A roll window is a no-op once the target has three copies: ``ScriptedPolicy.targets_complete`` then
disables target purchases, locking and rolling, and the controller never sells a target, so copies cannot
fall below three again. At 4-5 this aliases ``keep_free/now/later`` (and the three ``switch_*``) whenever
the target is already complete. At 5-1 it is ``two_stage_rollout.continuations`` (``continue`` after a
``*_now`` opening is the free-shop controller because 4-5 is over; after ``*_later`` it is the 5-1 roll).
Actions that merely share a first move, or tie on one seed, are separate canonical actions with their own
simulation label.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from . import coach_lab as lab
from . import paired_policy
from .lobby import COMBAT_ROSTER
from .two_stage_rollout import continuations, opening_ref

SCHEMA_ID = "tft-coach-data/v3"
OPENING_STAGE, REPLAN_STAGE = "4-5", "5-1"
STAGES = (OPENING_STAGE, REPLAN_STAGE)
ACTIONS = {
    OPENING_STAGE: ("keep_free", "keep_now", "keep_later", "switch_free", "switch_now", "switch_later"),
    REPLAN_STAGE: ("continue", "keep_free", "keep_roll", "switch_free", "switch_roll"),
}
ROSTER = tuple(COMBAT_ROSTER)


# ---------------------------------------------------------------------------
# Features
# ---------------------------------------------------------------------------

def _paired_feature_names() -> list[dict[str, Any]]:
    """Names and scales of paired_policy.features, in its order (checked against it by the tests)."""
    base = [("hp", 100, "HP / 100"), ("gold", 50, "gold / 50"), ("level", 10, "level / 10"),
            ("xp_fraction", 1, "XP / XP to next level (0 when no bar)"),
            ("missing_xp", 100, "XP missing to next level / 100"),
            ("xp_gold_shortfall", 50, "gold short of buying the missing XP / 50"),
            ("bench_free", 9, "free bench slots / 9"), ("streak_length", 6, "streak length / 6"),
            ("streak_is_win", 1, "1 when the streak is a win streak")]
    rows = [{"name": n, "scale": s, "description": d} for n, s, d in base]
    per = [("is_keep", 1, "1 when this is the fielded carry to keep"),
           ("is_alternate", 1, "1 when this is the visible alternative carry"),
           ("fielded_star", 3, "highest star on the board / 3"), ("copies", 9, "owned copies / 9"),
           ("copies_needed", 9, "copies to the next star (3, then 9) / 9"),
           ("affordable_offers", 5, "affordable shop offers of it / 5"),
           ("buyable_offers", 5, "buyable shop offers of it / 5"),
           ("gold_after_cheapest", 50, "gold after the cheapest buyable offer / 50 (0 when none)")]
    for champ in ROSTER:
        rows += [{"name": f"{champ}.{n}", "scale": s, "description": d} for n, s, d in per]
    rows += [{"name": f"history_plan.{p}", "scale": 1, "description": "5-1 only: the opening plan was this"}
             for p in lab.PLANS]
    rows += [{"name": f"history_target.{c}", "scale": 1, "description": "5-1 only: the opening target was this"}
             for c in lab.CARRIES]
    return rows


V3_FEATURES = [
    {"name": "stage_is_5_1", "scale": 1, "description": "1 at the 5-1 decision, 0 at the 4-5 opening"},
    {"name": "item.profile_active", "scale": 1,
     "description": "1 when the lobby runs an item profile (the observation has an 'equipment' block)"},
    {"name": "item.loose", "scale": 1, "description": "loose supported components on the item bench (0 or 1)"},
    {"name": "item.equipped", "scale": 1, "description": "1 when an owned unit holds the supported component"},
    {"name": "item.holder_fielded", "scale": 1, "description": "1 when that holder is on the board"},
    {"name": "item.holder_frontline", "scale": 1, "description": "1 when that holder is the frontline (Taric)"},
    {"name": "item.holder_bonus_hp", "scale": 1000,
     "description": "flat HP the profile gives the holder in combat / 1000 (0 under an inert or no profile)"},
    {"name": "item.inert_items", "scale": 5,
     "description": "other loot on the item bench (inert labels, no effect) / 5, capped at 1"},
]


def feature_names() -> list[dict[str, Any]]:
    return [{"index": i, **f} for i, f in enumerate(_paired_feature_names() + V3_FEATURES)]


def _item_features(obs: dict[str, Any]) -> list[float]:
    eq = obs.get("equipment")
    if not eq:
        other = len(obs.get("item_bench") or [])
        return [0, 0, 0, 0, 0, 0, min(other, 5) / 5]
    holder = eq.get("holder")
    bonus = (eq.get("bonus") or {}).get("hp", 0) if holder else 0
    return [1, min(int(eq.get("loose", 0)), 1), int(holder is not None),
            int(bool(holder) and holder["location"] == "board"),
            int(bool(holder) and COMBAT_ROSTER.get(holder["champion"], {}).get("role") == "frontline"),
            bonus / 1000, min(int(eq.get("inert", 0)), 5) / 5]


# ---------------------------------------------------------------------------
# Action sets
# ---------------------------------------------------------------------------

def _opening_arms(obs: dict[str, Any]) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """(canonical label -> target, alias label -> canonical label, illegal labels) at 4-5."""
    choices = lab.options(obs)
    canonical: dict[str, str] = {}
    aliases: dict[str, str] = {}
    keys: dict[tuple, str] = {}
    for label in ACTIONS[OPENING_STAGE]:
        if label not in choices:
            continue
        target = choices[label]
        window = lab.TIMINGS[label.split("_")[1]] if obs["owned_copies"].get(target, 0) < 3 else None
        key = (target, window)
        if key not in keys:
            keys[key] = label
            canonical[label] = target
        aliases[label] = keys[key]
    illegal = [a for a in ACTIONS[OPENING_STAGE] if a not in aliases]
    return canonical, aliases, illegal


def arms(stage: str, obs: dict[str, Any], history: tuple[str, str] | None = None) -> dict[str, Any]:
    """The stage's action set for this view: canonical actions (with what each simulates), every legal
    action's canonical representative, the illegal actions and the reference action."""
    if stage == OPENING_STAGE:
        canonical, aliases, illegal = _opening_arms(obs)
        reference = aliases[opening_ref(lab.options(obs))]
        sim = {k: {"plan": k, "target": t} for k, t in canonical.items()}
    elif stage == REPLAN_STAGE:
        if history is None:
            raise ValueError("the 5-1 decision needs the opening history (plan, target)")
        plan, target = history
        canon, aliases = continuations(obs, plan, target)
        illegal = [a for a in ACTIONS[REPLAN_STAGE] if a not in aliases]
        reference = "continue"
        sim = {k: ({"plan": plan, "target": target} if k == "continue" else
                   {"plan": "keep_later" if roll else "keep_free", "target": carry})
               for k, (carry, roll) in canon.items()}
    else:
        raise ValueError(f"stage must be one of {STAGES}, got {stage!r}")
    return {"canonical": sim, "alias_of": {k: v for k, v in aliases.items() if k != v},
            "illegal": illegal, "reference": reference}


def encode(stage: str, observation: dict[str, Any], history: tuple[str, str] | list | None = None) -> dict[str, Any]:
    """JSON-compatible ``x``, ``mask`` and ``reference`` for one decision (see the module docstring)."""
    if observation.get("stage") != stage:
        raise ValueError(f"observation is at {observation.get('stage')}, not {stage}")
    if stage == OPENING_STAGE and history is not None:
        raise ValueError("the 4-5 opening has no history")
    hist = None if history is None else (history[0], history[1])
    a = arms(stage, observation, hist)
    x = paired_policy.features(observation, hist) + [int(stage == REPLAN_STAGE)] + _item_features(observation)
    order = ACTIONS[stage]
    return {"x": x, "mask": [int(k in a["canonical"]) for k in order], "reference": order.index(a["reference"])}


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def schema() -> dict[str, Any]:
    return {
        "schema": SCHEMA_ID,
        "encoder": "tft_set19.coach_data_v3.encode(stage, observation, history=None)",
        "features": feature_names(),
        "stages": {
            OPENING_STAGE: {"actions": list(ACTIONS[OPENING_STAGE]), "history": None,
                            "reference": "canonical of switch_now when a visible alternative exists, else keep_now"},
            REPLAN_STAGE: {"actions": list(ACTIONS[REPLAN_STAGE]), "history": "[opening plan, opening target]",
                           "reference": "continue (index 0)"},
        },
        "row": {
            "stage": "4-5 or 5-1",
            "x": "the visible feature vector (features, in order, already scaled)",
            "mask": "1 = canonical legal action; 0 = illegal or a legal alias (see provenance)",
            "reference": "index of the fixed fallback action",
            "alive": "per action: 1/0 = the coach reached 6-1 alive or won earlier with this action; "
                     "null for every masked action (illegal or alias). One simulation label per canonical action.",
        },
        "provenance": {
            "row_id": "start|seed|stage[|opening] -- the row's key",
            "start": "start id", "family": "economy-situation family", "split": "train or validation",
            "seed": "gameplay seed", "history": "5-1: [plan, target] of the opening that produced the checkpoint",
            "profile": "simulator item profile id", "state_hash": "starting-state hash",
            "exposure": "assigned item exposure group", "equipped": "the coach's actual equip actions so far",
            "alias_of": "legal alias -> canonical action (shares its label and weight)",
            "illegal": "actions not legal in this view",
            "arms": "what each canonical action simulates (plan, target)",
        },
        "zero_features": {
            "parent": "no item profile: every item.* feature is 0 except item.inert_items (loot is inert)",
            "belt-v3": "item.profile_active is 1; item.holder_bonus_hp is 0.15 once the Belt is equipped",
            "belt-v3-inert": "the same mechanics with no combat bonus: item.holder_bonus_hp stays 0",
        },
        "item_profiles": {
            "parent": "historical rules: items are inert labels on the item bench",
            "belt-v3": {"component": "DA_Component_GiantsBelt", "bonus": {"hp": 150}, "status": "draft",
                        "rule": "auto-equip a loose pilot Belt to the fielded frontline at the seat's first eligible "
                                "turn; equip keeps the turn, costs 0 gold, draws no RNG"},
            "belt-v3-inert": {"component": "DA_Component_GiantsBelt", "bonus": {"hp": 0},
                              "rule": "identical give and equip; no combat bonus (matched control)"},
        },
        "network_inputs": ["x", "mask"],
        "evaluator_only": ["provenance (ids, seeds, hashes, history labels)", "alive", "future draws",
                           "other seats' private state"],
    }


def schema_hash(doc: dict[str, Any] | None = None) -> str:
    return hashlib.sha256(canonical_json(doc or schema())).hexdigest()

