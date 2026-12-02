"""Hypothetical-lobby scenarios: parsing, variants, edits and whole-scenario validation.

A scenario is a JSON file. ``scenarios/midgame_ahri_syndra.json`` is the
annotated reference; README.md documents every field.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

from .ruleset import Ruleset, load_ruleset
from . import holdings, quests

LOCATIONS = ("board", "bench")
PLAN_ACTIONS = ("roll", "buy_xp", "buy_xp_to_level")
ROUND_START_STEPS = ("opponent_purchases", "income", "auto_xp", "free_shop")
ECONOMY_MODELS = ("fixture", "base_plus_interest")
SIMULTANEOUS_GUARANTEE_CHOICES = ("one_per_roll_in_listed_order",)
SOLD_OUT_GUARANTEE_CHOICES = ("drop", "keep_pending")
PASS_DECAY_CHOICES = ("none", "floor")
MAX_OTHER_PLAYERS = 7

DEFAULT_ASSUMPTION_TEXT = {
    "unseen_holdings": (
        "lobby.opponents_held is the complete aggregate of copies held by opponents; "
        "lobby.unseen_held adds any assumed unscouted copies. No other copies are outside the pool."
    ),
    "opponent_purchases_before_deadline": (
        "Opponents buy nothing before the deadline except the per-phase opponent_purchases events. "
        "Their shops reserve nothing except lobby.other_shops_reserved, which stays reserved through the deadline."
    ),
}


class ScenarioError(ValueError):
    """The scenario is invalid. ``issues`` lists every problem found."""

    def __init__(self, issues: list[str], name: str = "scenario"):
        self.issues = list(issues)
        super().__init__(f"{name} is invalid:\n  - " + "\n  - ".join(self.issues))


@dataclass(frozen=True)
class UnitSpec:
    champion: str
    star: int
    location: str
    items: int = 0

    @property
    def copies(self) -> int:
        return 3 ** (self.star - 1)


@dataclass(frozen=True)
class Target:
    champion: str
    owned_copies_goal: int


@dataclass(frozen=True)
class PlanStep:
    phase: int
    do: str
    max_rolls: int | None = None
    times: int | None = None
    level: int | None = None


@dataclass(frozen=True)
class Branch:
    name: str
    description: str
    target: Target
    plan: tuple[PlanStep, ...]
    min_gold_reserve: int
    unit_purchases_respect_reserve: bool
    stop_rolling_when_target_unaffordable: bool
    lock_shop_when_target_unaffordable: bool


@dataclass(frozen=True)
class Phase:
    label: str
    income: int
    auto_xp: int
    free_shop: bool
    opponent_purchases: tuple[tuple[str, int], ...]
    resolved_unlocks: tuple[str, ...]


@dataclass
class Scenario:
    name: str
    description: str
    path: Path | None
    sha256: str
    variant: str
    ruleset: Ruleset
    level: int
    xp: int
    gold: int
    holdings: tuple[UnitSpec, ...]
    bench_free_slots: int
    unlocked: frozenset[str]
    pending_guarantees: tuple[str, ...]
    opponents_held: dict[str, int]
    unseen_held: dict[str, int]
    other_shops_reserved: dict[str, int]
    other_unlockers: dict[str, int]
    current_shop: tuple[str | None, ...] | None
    current_shop_guaranteed: str | None
    generate_shop_at_start: bool
    phases: tuple[Phase, ...]
    round_start_order: tuple[str, ...]
    economy: dict[str, Any]
    branches: tuple[Branch, ...]
    assumptions: dict[str, Any]
    unlock_weight_multipliers: dict[str, Fraction]
    special_shop_slots: str
    track_quests: tuple[str, ...]
    edits: tuple[str, ...]
    warnings: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    # ---- derived quantities -------------------------------------------
    def owned_copies(self, champion: str) -> int:
        return sum(u.copies for u in self.holdings if u.champion == champion)

    def outside_copies(self, champion: str) -> int:
        """Copies outside the pool that are not this player's holdings or own shop."""
        return (
            self.opponents_held.get(champion, 0)
            + self.unseen_held.get(champion, 0)
            + self.other_shops_reserved.get(champion, 0)
        )

    def own_shop_copies(self, champion: str) -> int:
        return sum(1 for c in (self.current_shop or ()) if c == champion)

    def pool_remaining(self, champion: str) -> int:
        return (
            self.ruleset.bag_size(champion)
            - self.owned_copies(champion)
            - self.outside_copies(champion)
            - self.own_shop_copies(champion)
        )

    def stock_at_refresh(self, champion: str) -> int:
        stock = self.pool_remaining(champion)
        if self.ruleset.value("refresh_release_order") == "release_then_draw":
            stock += self.own_shop_copies(champion)
        return stock

    def unlockers(self, champion: str) -> int:
        mine = 1 if champion in self.unlocked else 0
        return mine + self.other_unlockers.get(champion, 0)

    def branch(self, name: str) -> Branch:
        for b in self.branches:
            if b.name == name:
                return b
        raise KeyError(name)

    @property
    def deadline_label(self) -> str:
        return f"end of planning in phase {len(self.phases) - 1} ('{self.phases[-1].label}'), before its combat"


# ---------------------------------------------------------------------------
# Loading, variants and edits
# ---------------------------------------------------------------------------

def load_raw(path: str | Path) -> tuple[dict[str, Any], Path, str]:
    p = Path(path).resolve()
    text = p.read_bytes()
    return json.loads(text.decode("utf-8")), p, hashlib.sha256(text).hexdigest()


def deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _add_opponent_copies(held: dict, deltas: dict) -> None:
    issues = []
    if not isinstance(held, dict) or not isinstance(deltas, dict):
        raise ScenarioError(["opponents_held and its deltas must be maps of champion IDs to counts"])
    for cid, delta in deltas.items():
        base = _copies_from_spec(held.get(cid, 0), cid, issues)
        if isinstance(delta, bool) or not isinstance(delta, int):
            issues.append(f"add_opponents_held[{cid}] must be an integer delta")
        elif base + delta < 0:
            issues.append(f"add_opponents_held[{cid}] would yield a negative copy count")
        else:
            held[cid] = base + delta
    if issues:
        raise ScenarioError(issues)


def apply_variant(raw: dict[str, Any], variant: dict[str, Any]) -> dict[str, Any]:
    """Apply one variant: ``set`` (deep merge) then ``add_opponents_held`` (copy deltas)."""
    out = copy.deepcopy(raw)
    if variant.get("set"):
        out = deep_merge(out, variant["set"])
    adds = variant.get("add_opponents_held") or {}
    if adds:
        lobby = out.setdefault("lobby", {})
        held = lobby.setdefault("opponents_held", {})
        _add_opponent_copies(held, adds)
    out.pop("variants", None)
    return out


def apply_edits(raw: dict[str, Any], edits: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Command-line edits. Returns the edited raw scenario and a description of each edit."""
    out = copy.deepcopy(raw)
    described: list[str] = []
    lobby = out.setdefault("lobby", {})
    held = lobby.setdefault("opponents_held", {})
    for cid, n in (edits.get("set_opponents_held") or {}).items():
        held[cid] = n
        described.append(f"opponents_held[{cid}] = {n}")
    adds = edits.get("add_opponents_held") or {}
    _add_opponent_copies(held, adds)
    for cid, n in adds.items():
        described.append(f"opponents_held[{cid}] += {n}")
    if edits.get("gold") is not None:
        out.setdefault("player", {})["gold"] = edits["gold"]
        described.append(f"player.gold = {edits['gold']}")
    if edits.get("min_gold_reserve") is not None:
        out.setdefault("defaults", {})["min_gold_reserve"] = edits["min_gold_reserve"]
        for b in out.get("branches", []):
            b.pop("min_gold_reserve", None)
        described.append(f"min_gold_reserve = {edits['min_gold_reserve']} (all branches)")
    return out, described


def load_scenario(
    path: str | Path,
    *,
    variant: str | None = None,
    edits: dict[str, Any] | None = None,
    ruleset: Ruleset | None = None,
) -> Scenario:
    raw, p, digest = load_raw(path)
    return scenario_from_raw(raw, path=p, sha256=digest, variant=variant, edits=edits, ruleset=ruleset)


def variant_names(raw: dict[str, Any]) -> list[str]:
    return [v["name"] for v in raw.get("variants", [])]


def scenario_from_raw(
    raw: dict[str, Any],
    *,
    path: Path | None = None,
    sha256: str = "",
    variant: str | None = None,
    edits: dict[str, Any] | None = None,
    ruleset: Ruleset | None = None,
    branch_checks: bool = True,
) -> Scenario:
    """Parse and validate. ``branch_checks=False`` skips the per-branch deadline checks (goal not yet met,
    copies affordable by the deadline), which do not apply when a player chooses actions one at a time."""
    work = copy.deepcopy(raw)
    vname = "base"
    if variant and variant != "base":
        specs = {v["name"]: v for v in raw.get("variants", [])}
        if variant not in specs:
            raise ScenarioError([f"unknown variant {variant!r}; available: {sorted(specs) or 'none'}"], raw.get("name", "scenario"))
        work = apply_variant(work, specs[variant])
        vname = variant
    described: list[str] = []
    if edits:
        work, described = apply_edits(work, edits)

    if ruleset is None:
        rs_ref = work.get("ruleset")
        if rs_ref:
            base_dir = path.parent if path else Path.cwd()
            ruleset = load_ruleset((base_dir / rs_ref).resolve())
        else:
            ruleset = load_ruleset()
    overrides = work.get("mechanics_overrides") or {}
    ruleset = ruleset.with_overrides(overrides, label=work.get("name", "scenario"))
    return _parse(work, ruleset, path, sha256, vname, tuple(described), branch_checks)


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def _copies_from_spec(spec: Any, cid: str, issues: list[str]) -> int:
    """Opponent/unseen holdings: an int of underlying copies, or star counts."""
    if isinstance(spec, bool):
        issues.append(f"{cid}: copy count must be a number")
        return 0
    if isinstance(spec, int):
        if spec < 0:
            issues.append(f"{cid}: negative copy count {spec}")
            return 0
        return spec
    if isinstance(spec, dict):
        total = 0
        for key, mult in (("one_star", 1), ("two_star", 3), ("three_star", 9), ("copies", 1)):
            n = spec.get(key, 0)
            if isinstance(n, bool) or not isinstance(n, int) or n < 0:
                issues.append(f"{cid}: {key} must be a non-negative integer")
                continue
            total += n * mult
        unknown = set(spec) - {"one_star", "two_star", "three_star", "copies"}
        if unknown:
            issues.append(f"{cid}: unknown holding keys {sorted(unknown)}")
        return total
    issues.append(f"{cid}: holding must be an integer copy count or star counts, got {spec!r}")
    return 0


def _int(d: dict, key: str, default: Any, issues: list[str], where: str, minimum: int | None = 0) -> Any:
    v = d.get(key, default)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int):
        issues.append(f"{where}.{key} must be an integer, got {v!r}")
        return default if isinstance(default, int) else 0
    if minimum is not None and v < minimum:
        issues.append(f"{where}.{key} must be >= {minimum}, got {v}")
    return v


def _parse(raw: dict[str, Any], rs: Ruleset, path: Path | None, sha: str, variant: str, edits: tuple[str, ...],
           branch_checks: bool = True) -> Scenario:
    issues: list[str] = []
    name = raw.get("name", path.stem if path else "scenario")
    known = rs.champions

    def check_id(cid: Any, where: str) -> bool:
        if not isinstance(cid, str) or cid not in known:
            hint = ""
            if isinstance(cid, str):
                by_name = [c.id for c in known.values() if c.name.lower() == cid.lower()]
                if by_name:
                    hint = f" (did you mean {', '.join(by_name)}? champions are keyed by Riot ID)"
            issues.append(f"{where}: unknown champion id {cid!r}{hint}")
            return False
        return True

    player = raw.get("player") or {}
    level = _int(player, "level", 1, issues, "player", 1)
    xp = _int(player, "xp", 0, issues, "player", 0)
    gold = _int(player, "gold", 0, issues, "player", 0)
    bench_free = _int(player, "bench_free_slots", 0, issues, "player", 0)

    holdings: list[UnitSpec] = []
    for i, h in enumerate(player.get("holdings", [])):
        where = f"player.holdings[{i}]"
        cid = h.get("champion")
        if not check_id(cid, where):
            continue
        star = h.get("star", 1)
        if star not in (1, 2, 3):
            issues.append(f"{where}: star must be 1, 2 or 3, got {star!r}")
            continue
        count = h.get("count", 1)
        if not isinstance(count, int) or count < 1:
            issues.append(f"{where}: count must be a positive integer, got {count!r}")
            continue
        loc = h.get("location", "bench")
        if loc not in LOCATIONS:
            issues.append(f"{where}: location must be 'board' or 'bench', got {loc!r}")
            continue
        items = h.get("items", 0)
        cap = rs.value("item_cap_per_unit")
        if not isinstance(items, int) or items < 0 or items > cap:
            issues.append(f"{where}: items must be an integer 0..{cap}, got {items!r}")
            continue
        holdings.extend(UnitSpec(cid, star, loc, items) for _ in range(count))

    unlocked: set[str] = set()
    for cid in player.get("unlocked", []):
        if check_id(cid, "player.unlocked"):
            if not known[cid].is_unlockable:
                issues.append(f"player.unlocked: {cid} is available without a quest; only unlockable champions belong here")
            unlocked.add(cid)

    pending: list[str] = []
    for cid in raw.get("pending_guarantees", []):
        if not check_id(cid, "pending_guarantees"):
            continue
        if not known[cid].is_unlockable:
            issues.append(f"pending_guarantees: {cid} is not an unlockable champion")
            continue
        if cid in pending:
            issues.append(f"pending_guarantees: {cid} is listed twice (double-counted guarantee)")
            continue
        pending.append(cid)
        unlocked.add(cid)  # a pending guarantee means the unlock already fired

    lobby = raw.get("lobby") or {}

    def copy_map(key: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for cid, spec in (lobby.get(key) or {}).items():
            if not check_id(cid, f"lobby.{key}"):
                continue
            n = _copies_from_spec(spec, cid, issues)
            if n:
                out[cid] = n
        return out

    opponents_held = copy_map("opponents_held")
    unseen_held = copy_map("unseen_held")
    other_shops = copy_map("other_shops_reserved")

    other_unlockers: dict[str, int] = {}
    for cid, n in (lobby.get("other_unlockers") or {}).items():
        if not check_id(cid, "lobby.other_unlockers"):
            continue
        if not known[cid].is_unlockable:
            issues.append(f"lobby.other_unlockers: {cid} is not an unlockable champion")
        if not isinstance(n, int) or not 0 <= n <= MAX_OTHER_PLAYERS:
            issues.append(f"lobby.other_unlockers[{cid}] must be 0..{MAX_OTHER_PLAYERS}, got {n!r}")
            continue
        other_unlockers[cid] = n

    # current shop
    shop_spec = raw.get("current_shop")
    current_shop: tuple[str | None, ...] | None = None
    guaranteed_in_shop: str | None = None
    generate_at_start = False
    n_slots = rs.value("shop_slots")
    if shop_spec is None:
        current_shop = None
    elif isinstance(shop_spec, dict) and shop_spec.get("generate_at_start"):
        generate_at_start = True
        if shop_spec.get("offers"):
            issues.append("current_shop: give either offers or generate_at_start, not both")
    elif isinstance(shop_spec, dict):
        offers = shop_spec.get("offers", [])
        if not isinstance(offers, list) or len(offers) > n_slots:
            issues.append(f"current_shop.offers must be a list of at most {n_slots} champion ids or nulls")
            offers = []
        clean: list[str | None] = []
        for cid in offers:
            if cid is None:
                clean.append(None)
            elif check_id(cid, "current_shop.offers"):
                clean.append(cid)
        clean += [None] * (n_slots - len(clean))
        current_shop = tuple(clean)
        guaranteed_in_shop = shop_spec.get("guaranteed")
        if guaranteed_in_shop is not None and check_id(guaranteed_in_shop, "current_shop.guaranteed"):
            if not known[guaranteed_in_shop].is_unlockable:
                issues.append(f"current_shop.guaranteed: {guaranteed_in_shop} has no unlock quest")
            if current_shop[-1] != guaranteed_in_shop:
                issues.append(
                    f"current_shop.guaranteed is {guaranteed_in_shop} but the rightmost offer is {current_shop[-1]}"
                )
            if guaranteed_in_shop in pending:
                issues.append(
                    f"{guaranteed_in_shop} is both delivered in the current shop's rightmost slot and still in "
                    "pending_guarantees (double-counted reservation)"
                )
            unlocked.add(guaranteed_in_shop)
    else:
        issues.append("current_shop must be an object with offers or generate_at_start")

    # timeline
    tl = raw.get("timeline") or {}
    economy = dict(tl.get("economy") or {"model": "fixture"})
    if economy.get("model") not in ECONOMY_MODELS:
        issues.append(f"timeline.economy.model must be one of {ECONOMY_MODELS}")
    if economy.get("model") == "base_plus_interest":
        for k, d in (("base", 5), ("interest_per_gold", 10), ("interest_cap", 5), ("streak_bonus", 0)):
            economy[k] = _int(economy, k, d, issues, "timeline.economy", 0)
        if economy["interest_per_gold"] == 0:
            issues.append("timeline.economy.interest_per_gold must be positive")
    order = tuple(tl.get("round_start_order", ROUND_START_STEPS))
    if sorted(order) != sorted(ROUND_START_STEPS):
        issues.append(f"timeline.round_start_order must list each of {ROUND_START_STEPS} once, got {list(order)}")
    phases: list[Phase] = []
    for i, ph in enumerate(tl.get("phases", [])):
        where = f"timeline.phases[{i}]"
        if i == 0:
            bad = [k for k in ("income", "auto_xp", "free_shop", "opponent_purchases", "resolved_unlocks") if ph.get(k)]
            if bad:
                issues.append(f"{where} is the current planning phase; round-start fields {bad} belong to later phases")
        income = _int(ph, "income", 0, issues, where, 0)
        if economy.get("model") == "base_plus_interest" and ph.get("income"):
            issues.append(f"{where}.income: the base_plus_interest economy computes income; remove the fixture value")
        opp: list[tuple[str, int]] = []
        for cid, n in (ph.get("opponent_purchases") or {}).items():
            if check_id(cid, f"{where}.opponent_purchases"):
                if not isinstance(n, int) or n < 0:
                    issues.append(f"{where}.opponent_purchases[{cid}] must be a non-negative integer")
                else:
                    opp.append((cid, n))
        resolved: list[str] = []
        for cid in ph.get("resolved_unlocks", []):
            if check_id(cid, f"{where}.resolved_unlocks"):
                if not known[cid].is_unlockable:
                    issues.append(f"{where}.resolved_unlocks: {cid} is not an unlockable champion")
                else:
                    resolved.append(cid)
        phases.append(
            Phase(
                label=str(ph.get("label", f"phase {i}")),
                income=income,
                auto_xp=_int(ph, "auto_xp", 0, issues, where, 0),
                free_shop=bool(ph.get("free_shop", False)),
                opponent_purchases=tuple(opp),
                resolved_unlocks=tuple(resolved),
            )
        )
    if not phases:
        issues.append("timeline.phases must contain at least the current phase")

    # assumptions
    assumptions = dict(DEFAULT_ASSUMPTION_TEXT)
    assumptions.update(raw.get("assumptions") or {})
    sim = assumptions.get("simultaneous_guarantees")
    if sim is not None and sim not in SIMULTANEOUS_GUARANTEE_CHOICES:
        issues.append(f"assumptions.simultaneous_guarantees must be one of {SIMULTANEOUS_GUARANTEE_CHOICES} or null")
    so = assumptions.get("sold_out_guarantee")
    if so is not None and so not in SOLD_OUT_GUARANTEE_CHOICES:
        issues.append(f"assumptions.sold_out_guarantee must be one of {SOLD_OUT_GUARANTEE_CHOICES} or null")
    pd = assumptions.get("pass_decay")
    if pd is not None and pd not in PASS_DECAY_CHOICES:
        issues.append(f"assumptions.pass_decay must be one of {PASS_DECAY_CHOICES} or null")
    cm = assumptions.get("competition_multiplier")
    if cm is not None:
        try:
            cmv = Fraction(str(cm))
            if not 0 < cmv <= 1:
                raise ValueError
        except (ValueError, ZeroDivisionError):
            issues.append("assumptions.competition_multiplier must be a number in (0, 1]")

    multipliers: dict[str, Fraction] = {}
    floor = rs.value("pass_decay_floor")
    for cid, m in (raw.get("unlock_weight_multipliers") or {}).items():
        if not check_id(cid, "unlock_weight_multipliers"):
            continue
        try:
            mv = Fraction(str(m))
        except (ValueError, ZeroDivisionError):
            issues.append(f"unlock_weight_multipliers[{cid}] is not a number")
            continue
        if not floor <= mv <= 1:
            issues.append(f"unlock_weight_multipliers[{cid}] = {m} is outside the documented range [{float(floor)}, 1]")
        if not known[cid].is_unlockable:
            issues.append(f"unlock_weight_multipliers[{cid}]: only unlockable champions have weight curves")
        multipliers[cid] = mv

    special = raw.get("special_shop_slots", "none")
    default_track = [c for c in quests.SUPPORTED_QUESTS if c in known]
    track = tuple(raw.get("track_quests", default_track))
    for cid in track:
        if cid not in quests.SUPPORTED_QUESTS:
            issues.append(f"track_quests: {cid} has no end-to-end quest model; give its eligibility as resolved input instead")
        elif cid not in known or quests.SUPPORTED_QUESTS[cid]["subject"] not in known:
            issues.append(f"track_quests: {cid} or its quest subject is not in this ruleset")

    # branches
    defaults = raw.get("defaults") or {}
    branches: list[Branch] = []
    seen_names: set[str] = set()
    for i, b in enumerate(raw.get("branches", [])):
        where = f"branches[{i}]"
        bname = b.get("name") or f"branch_{i}"
        if bname in seen_names:
            issues.append(f"{where}: duplicate branch name {bname!r}")
        seen_names.add(bname)
        t = b.get("target") or {}
        tcid = t.get("champion")
        if not check_id(tcid, f"{where}.target"):
            continue
        goal = t.get("owned_copies_goal")
        if not isinstance(goal, int) or goal < 1:
            issues.append(f"{where}.target.owned_copies_goal must be a positive integer")
            continue
        plan: list[PlanStep] = []
        for j, s in enumerate(b.get("plan", [])):
            sw = f"{where}.plan[{j}]"
            do = s.get("do")
            if do not in PLAN_ACTIONS:
                issues.append(f"{sw}.do must be one of {PLAN_ACTIONS}, got {do!r}")
                continue
            ph_i = s.get("phase")
            if not isinstance(ph_i, int) or not 0 <= ph_i < max(1, len(phases)):
                issues.append(f"{sw}.phase must index timeline.phases (0..{len(phases) - 1}), got {ph_i!r}")
                continue
            step = PlanStep(
                phase=ph_i,
                do=do,
                max_rolls=_int(s, "max_rolls", None, issues, sw, 0),
                times=_int(s, "times", 1 if do == "buy_xp" else None, issues, sw, 1),
                level=_int(s, "level", None, issues, sw, 1),
            )
            if do == "buy_xp_to_level" and step.level is None:
                issues.append(f"{sw}: buy_xp_to_level needs a level")
            if do == "roll" and rs.value("refresh_cost") == 0 and step.max_rolls is None:
                issues.append(f"{sw}: zero-cost rolls require a finite max_rolls")
            plan.append(step)
        plan.sort(key=lambda s: s.phase)  # stable: keeps listed order within a phase

        def opt(key: str, default: Any) -> Any:
            return b.get(key, defaults.get(key, default))

        reserve = opt("min_gold_reserve", 0)
        if not isinstance(reserve, int) or reserve < 0:
            issues.append(f"{where}.min_gold_reserve must be a non-negative integer")
            reserve = 0
        branches.append(
            Branch(
                name=bname,
                description=b.get("description", ""),
                target=Target(tcid, goal),
                plan=tuple(plan),
                min_gold_reserve=reserve,
                unit_purchases_respect_reserve=bool(opt("unit_purchases_respect_reserve", False)),
                stop_rolling_when_target_unaffordable=bool(opt("stop_rolling_when_target_unaffordable", True)),
                lock_shop_when_target_unaffordable=bool(opt("lock_shop_when_target_unaffordable", False)),
            )
        )
    if not raw.get("branches"):
        issues.append("scenario defines no branches")

    sc = Scenario(
        name=name,
        description=raw.get("description", ""),
        path=path,
        sha256=sha,
        variant=variant,
        ruleset=rs,
        level=level,
        xp=xp,
        gold=gold,
        holdings=tuple(holdings),
        bench_free_slots=bench_free,
        unlocked=frozenset(unlocked),
        pending_guarantees=tuple(pending),
        opponents_held=opponents_held,
        unseen_held=unseen_held,
        other_shops_reserved=other_shops,
        other_unlockers=other_unlockers,
        current_shop=current_shop,
        current_shop_guaranteed=guaranteed_in_shop,
        generate_shop_at_start=generate_at_start,
        phases=tuple(phases),
        round_start_order=order,
        economy=economy,
        branches=tuple(branches),
        assumptions=assumptions,
        unlock_weight_multipliers=multipliers,
        special_shop_slots=special,
        track_quests=track,
        edits=edits,
        raw=raw,
    )
    if issues:
        raise ScenarioError(issues, name)
    errors, warnings = validate_scenario(sc, branch_checks=branch_checks)
    if errors:
        raise ScenarioError(errors, name)
    sc.warnings = warnings
    return sc


# ---------------------------------------------------------------------------
# Whole-scenario validation
# ---------------------------------------------------------------------------

def max_gold_by_phase(sc: Scenario) -> list[int]:
    """Upper bound on gold at each phase if nothing is spent."""
    out = []
    g = sc.gold
    for i, ph in enumerate(sc.phases):
        if i > 0:
            if sc.economy.get("model") == "base_plus_interest":
                e = sc.economy
                g += e["base"] + min(g // e["interest_per_gold"], e["interest_cap"]) + e["streak_bonus"]
            else:
                g += ph.income
        out.append(g)
    return out


def can_unlock_before_deadline(sc: Scenario, champion: str) -> str | None:
    """How an unlockable target could become available before the deadline, or None."""
    if champion in sc.unlocked:
        return "unlocked"
    for i, ph in enumerate(sc.phases[1:], start=1):
        if champion in ph.resolved_unlocks:
            return f"resolved unlock before phase {i}"
    if champion in sc.track_quests and len(sc.phases) > 1:
        return "tracked quest (post-combat)"
    return None


def _planned_xp_costs(sc: Scenario, branch: Branch) -> Iterator[tuple[int, int]]:
    """Cumulative XP spending at each planned purchase, using only XP available by that phase."""
    rs = sc.ruleset
    level, xp, cost = sc.level, sc.xp, 0
    step_cost, step_xp = rs.value("xp_purchase_cost"), rs.value("xp_purchase_amount")

    def gain(amount: int) -> None:
        nonlocal level, xp
        xp += amount
        while level < rs.max_level:
            need = rs.xp_to_next(level)
            if need is None or xp < need:
                break
            xp -= need
            level += 1

    by_phase: dict[int, list[PlanStep]] = {}
    for s in branch.plan:
        by_phase.setdefault(s.phase, []).append(s)
    for i, ph in enumerate(sc.phases):
        if i > 0:
            gain(ph.auto_xp)
        for s in by_phase.get(i, []):
            if s.do == "buy_xp":
                for _ in range(s.times or 1):
                    if level == rs.max_level:
                        break
                    cost += step_cost
                    gain(step_xp)
            elif s.do == "buy_xp_to_level":
                while level < min(s.level or 0, rs.max_level):
                    threshold = rs.xp_to_next(level)
                    if threshold is None:
                        return  # The engine reports the unresolved threshold if the path reaches it.
                    purchases = max(0, (threshold - xp + step_xp - 1) // step_xp)
                    cost += purchases * step_cost
                    gain(purchases * step_xp)
            else:
                continue
            yield i, cost


def _bench_shortfall(sc: Scenario, champion: str, to_buy: int) -> int | None:
    """Buy ``to_buy`` copies one at a time; return the copy number that would not fit, else None."""
    combine_free = bool(sc.ruleset.value("combine_needs_no_bench_slot"))
    units = [[u.champion, u.star, u.location, u.items] for u in sc.holdings]
    free = sc.bench_free_slots
    for k in range(1, to_buy + 1):
        if not holdings.can_place(units, free, champion, combine_free):
            return k
        free = holdings.add_copy(units, free, champion)
    return None


def validate_scenario(sc: Scenario, *, branch_checks: bool = True) -> tuple[list[str], list[str]]:
    rs = sc.ruleset
    errors: list[str] = []
    warnings: list[str] = []

    if sc.level not in rs.shop_odds:
        errors.append(f"player.level {sc.level} has no shop-odds row (levels {rs.levels[0]}-{rs.levels[-1]})")
    need = rs.xp_to_next(sc.level)
    if need is not None and sc.level < rs.max_level and sc.xp >= need:
        errors.append(f"player.xp {sc.xp} >= {need} needed to leave level {sc.level}: impossible state")

    board = [u for u in sc.holdings if u.location == "board"]
    bench = [u for u in sc.holdings if u.location == "bench"]
    if rs.value("board_slots_equal_level") and len(board) > sc.level:
        errors.append(f"impossible inventory: {len(board)} units on board at level {sc.level}")
    cap = rs.value("bench_capacity")
    if len(bench) + sc.bench_free_slots > cap:
        errors.append(
            f"impossible inventory: {len(bench)} bench units + {sc.bench_free_slots} free slots exceed bench capacity {cap}"
        )
    for u in sc.holdings:
        champ = rs.champions[u.champion]
        if champ.is_unlockable and u.champion not in sc.unlocked:
            errors.append(f"impossible inventory: holds {u.champion} but it is not unlocked for this player")
            break

    # per-champion copy accounting
    involved = (
        {u.champion for u in sc.holdings}
        | set(sc.opponents_held) | set(sc.unseen_held) | set(sc.other_shops_reserved)
        | {c for c in (sc.current_shop or ()) if c}
    )
    for cid in sorted(involved):
        bag = rs.bag_size(cid)
        parts = {
            "you": sc.owned_copies(cid),
            "opponents": sc.opponents_held.get(cid, 0),
            "unseen": sc.unseen_held.get(cid, 0),
            "other shops": sc.other_shops_reserved.get(cid, 0),
            "your shop": sc.own_shop_copies(cid),
        }
        total = sum(parts.values())
        if total > bag:
            detail = ", ".join(f"{k} {v}" for k, v in parts.items() if v)
            kind = "double-counted reservation" if parts["your shop"] or parts["other shops"] else "impossible inventory"
            errors.append(f"{kind}: {cid} accounts for {total} copies ({detail}) but its pool holds {bag}")

    # current shop eligibility
    for cid in sc.current_shop or ():
        if cid and rs.champions[cid].is_unlockable and cid not in sc.unlocked:
            errors.append(f"current_shop offers {cid}, which this player has not unlocked")

    # guarantees
    if len(sc.pending_guarantees) > 1 and sc.assumptions.get("simultaneous_guarantees") is None:
        warnings.append(
            "two or more pending guarantees: Riot does not document their order or slots; branches will return an "
            "explanation unless assumptions.simultaneous_guarantees is set"
        )
    for cid in sc.pending_guarantees:
        if sc.stock_at_refresh(cid) <= 0 and sc.assumptions.get("sold_out_guarantee") is None:
            warnings.append(
                f"pending guarantee for {cid} has no stock: Riot does not document this case; branches will return "
                "an explanation unless assumptions.sold_out_guarantee is set"
            )

    if sc.special_shop_slots != "none":
        warnings.append(
            f"special_shop_slots = {sc.special_shop_slots!r}: special slots (e.g. Malzahar instruments) are not modeled; "
            "branches will return an explanation"
        )

    gold_cap = max_gold_by_phase(sc)
    for b in (sc.branches if branch_checks else ()):
        cid = b.target.champion
        champ = rs.champions[cid]
        owned = sc.owned_copies(cid)
        need_copies = b.target.owned_copies_goal - owned
        if need_copies <= 0:
            errors.append(f"branch {b.name}: target already met ({owned} copies owned, goal {b.target.owned_copies_goal})")
            continue
        if b.target.owned_copies_goal > rs.bag_size(cid):
            errors.append(
                f"branch {b.name}: goal of {b.target.owned_copies_goal} copies exceeds the {rs.bag_size(cid)}-copy pool"
            )
        if champ.is_unlockable and can_unlock_before_deadline(sc, cid) is None:
            errors.append(
                f"branch {b.name}: target {cid} is unavailable: it requires an unlock "
                f"({'; '.join(c.description for c in champ.unlock.conditions)}) that is neither resolved nor tracked"
            )
        avail = sc.pool_remaining(cid) + sc.own_shop_copies(cid)
        if avail < need_copies:
            warnings.append(
                f"branch {b.name}: target {cid} is exhausted for this goal ({avail} copies left in pool and shop, "
                f"{need_copies} needed); it cannot be purchased"
            )
        unit_cost = need_copies * champ.price
        if gold_cap and unit_cost > gold_cap[-1]:
            errors.append(
                f"branch {b.name}: insufficient gold: {need_copies} x {cid} costs {unit_cost} but at most "
                f"{gold_cap[-1]} gold is available by the deadline"
            )
        for i, xp_cost in _planned_xp_costs(sc, b):
            if xp_cost and xp_cost > gold_cap[i] - b.min_gold_reserve:
                errors.append(
                    f"branch {b.name}: insufficient gold for the XP plan in phase {i} "
                    f"({xp_cost} gold spent by then, {gold_cap[i]} available before the "
                    f"{b.min_gold_reserve}-gold reserve)"
                )
                break
        blocked_at = _bench_shortfall(sc, cid, need_copies)
        if blocked_at is not None:
            errors.append(
                f"branch {b.name}: not enough bench space: copy {blocked_at} of {need_copies} more {cid} would not fit "
                f"({sc.bench_free_slots} free slots)"
            )
        for s in b.plan:
            if s.do == "buy_xp_to_level" and s.level is not None and not sc.level < s.level <= rs.max_level:
                errors.append(f"branch {b.name}: buy_xp_to_level {s.level} must be above level {sc.level} and <= {rs.max_level}")
    return errors, warnings
