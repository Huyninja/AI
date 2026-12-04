"""Flexible-formation combat, version 2: the evidence corrections of 2026-12-03 as opt-in profile switches.

``FlexFight2`` subclasses ``flex.FlexFight``; ``sim.py`` and ``flex.py`` are unchanged, so every v1 profile, replay
and hash is unchanged. Each correction is a separate switch in ``V2Rules`` so it can be varied alone:

* **Movement.** ``step_seconds`` (0.5 published, 1/3 observed) and ``first_move_delay`` (missing; 0 by assumption).
  Dashes and speed buffs are not modelled; a blocked unit waits as in v1.
* **Annie.** ``annie_debuffs`` turns on Burn (true damage, a fraction of target maximum HP per tick) and Wound (a
  fraction of healing removed). ``cone_geometry`` picks the victim shape; ``cone_sample`` picks whether positions
  are read at cast start or at resolution.
* **Traits.** ``trait_mode="catalog"`` resolves every trait by its Data Dragon id from ``set19_traits_v2.json``.
  An implemented effect applies at its tier; any other active trait is refused with a structured ``Unsupported``
  error naming the trait id and the missing field. ``trait_mode="legacy"`` keeps the v1 resolver.
* **Event order.** ``order_mode="sequential"`` keeps v1 (time, kind, initiative). ``"simultaneous_damage"`` is a
  declared alternative: a unit killed at time t still resolves its own attacks, impacts and cast ends at t, and once
  a side is eliminated every resolution already due at t settles in the ordinary order before victory is evaluated.
  "Already due" is fixed when it happens: a unit killed at t keeps only the actions that were eligible at the moment
  it died (a cast ending at t, an impact landing at t, an attack due at t on a target in range, never during a move
  in progress), read before death cleanup releases its hex and move lock; a due attack goes to the target it had
  at that moment and is dropped if that target has died since. Once a side is
  eliminated only the events eligible at that moment settle. An action that becomes possible during settlement (an
  attack unlocked by a cast that ended at t, a new cast) does not start.
* **Durability and true damage.** ``durability_true_damage="exempt"`` (default) lets true damage such as Burn
  bypass Durability; ``"reduced"`` is the declared alternative. Neither is documented for 19.1.
* **Unit identity.** ``identity="input_order"`` keeps v1: the fighter list follows the board file's unit order and
  seeded draws sort units by display label (``slot``). ``"board_state"`` (every v2 profile beyond the one-change
  ``x-`` fixtures) makes combat independent of how a board is serialized. A unit's combat identity is its side, champion,
  star, item and starting hex (``combat_id``, e.g. ``blue:DA_Taric19:2@r1c1``); hexes are unique, so it is unique.
  Units are ordered by (side, champion, star, item HP, row, column), never by list position or label. That order
  drives the fighter list (ally and enemy iteration, Ahri's split, Annie's cone victims), the initiative permutation
  (one shuffle from the seed's initiative stream) and target ties (a draw from that stream among the tied units in
  that order). Taric's ally shield goes to the nearest damaged ally; equal distance goes to the earlier unit in the
  seeded initiative order (an assumption: no 19.1 record breaks the tie). Display labels appear in the trace and
  records but decide nothing.
* **Strict.** ``strict=True`` raises ``Unsupported`` when a fight reaches a field whose value is missing or only
  inferred (Annie's burn tick schedule, cone shape where the candidate shapes disagree, the Wound percentage, the
  Juggernaut curve off full HP, true damage against Durability, Yunara's disputed orb). Global movement and
  event-order rules are not re-checked per event; the API (``four_unit_v2.fight``) replays the fight under each
  declared alternative and labels a result that depends on them.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from typing import Any

from . import sim
from .board import Board, hex_distance
from .data import CombatRules, UnitTemplate
from .flex import KIND_PRIORITY as V1_PRIORITY
from .flex import MAX_EVENTS_PER_INSTANT, FlexFight, FlexRules
from .sim import EPS, FightResult, Fighter, NotModeled

KIND_PRIORITY = {**V1_PRIORITY, "dot": 0}
DYING_KINDS = ("impact", "finish_cast", "attack")
# Under simultaneous damage, once a side is eliminated at time t the instant is settled: every resolution already due
# at t (an impact in flight, a cast ending, a periodic tick, the attack of a unit killed at t) still runs, in the
# ordinary (time, kind, initiative) order. Nothing new starts: no cast start, step or arrival.
SETTLE_KINDS = ("impact", "finish_cast", "dot", "attack")


class Unsupported(NotModeled):
    """The fight reached an effect this profile cannot resolve. ``errors`` lists ``{entity, field, reason}``."""

    def __init__(self, errors: list[dict[str, Any]]):
        self.errors = [dict(e) for e in errors]
        self.entity, self.field = self.errors[0]["entity"], self.errors[0]["field"]
        super().__init__("unsupported: " + "; ".join(
            f"{e.get('team', '') + ' ' if e.get('team') else ''}{e['entity']} {e['field']} ({e['reason']})"
            for e in self.errors))

    def to_dict(self) -> dict[str, Any]:
        return {"entity": self.entity, "field": self.field, "errors": self.errors}


@dataclass(frozen=True)
class TraitImpl:
    """An executable trait. ``stat_tiers``: each tier row gives ``team`` amounts to every non-member ally and
    ``members`` amounts (the listed total) to every fielded member. ``durability_tiers``: members take
    ``1 - d`` of incoming damage, ``d`` from ``range[0]`` at full HP to ``range[1]`` at the missing-HP fraction
    ``max_at``. ``refuse_active``: thresholds are known; an active tier raises ``Unsupported`` naming ``missing``."""

    trait_id: str
    kind: str
    tiers: tuple = ()
    enabled: bool = True
    formula: str = "additive"
    missing: tuple = ()          # ((tier, field), ...) for refuse_active


@dataclass(frozen=True)
class V2Rules(FlexRules):
    first_move_delay: float = 0.0
    trait_mode: str = "legacy"                  # "legacy" (flex v1) | "catalog"
    catalog: Any = None                         # {trait_id: entry} from set19_traits_v2.json
    trait_impls: tuple = ()
    order_mode: str = "sequential"              # "sequential" | "simultaneous_damage"
    cone_geometry: str = "near_target_v1"
    cone_geometries: Any = None                 # {name: definition}; strict compares every entry
    cone_sample: str = "resolve"                # "resolve" | "cast_start"
    annie_debuffs: bool = False
    burn_ticks: str = "four_complete_ticks"     # one tick per second, first at +1 s, duration ticks in total
    durability_curve: str = "linear_missing_hp"
    durability_sampling: str = "before_hit"     # "before_hit" | "after_hit"
    durability_true_damage: str = "exempt"      # "exempt" | "reduced"
    strict: bool = False
    identity: str = "input_order"               # "input_order" (v1) | "board_state"
    gnar_rock_crit: str = "refuse"              # "refuse" | "never" | "attack_roll"
    gnar_rock_attack_speed: str = "refuse"      # "refuse" | "<stack|single>_<now|after_next>"
    xayah_armor_floor: str = "refuse"           # "refuse" | "cap_zero" | "below_zero_league"


def canonical_key(p) -> tuple:
    """Board-state order of one placement on its own side: champion, star, item HP, row, column (labels excluded)."""
    return (p.champion, p.star, float(p.bonus_hp), p.row, p.col)


def canonical_board(b: Board) -> Board:
    return Board(b.name, sorted(b.units, key=canonical_key), b.path, b.sha256, list(b.notes))


def combat_id(team: str, p) -> str:
    item = f"+{p.bonus_hp:g}hp" if p.bonus_hp else ""
    return f"{team}:{p.champion}:{p.star}{item}@r{p.row}c{p.col}"


# ---------------------------------------------------------------------------
# Trait resolution (pure; also used for membership-only fixtures without combat records)
# ---------------------------------------------------------------------------

def resolve_traits(units: list[dict[str, Any]], catalog: dict[str, Any], impls: dict[str, TraitImpl],
                   unknown_max: int = 1, prismatic_quests: frozenset | tuple = ()) -> dict[str, Any]:
    """One side's trait state. ``units``: ``[{"uid", "champion", "star", "traits": [display names]}]``.
    A champion counts once (its highest star for star-level traits); stars never add unit-counted members.
    ``prismatic_quests``: trait ids whose Prismatic Quest this player has completed. Riot: a completed quest
    "grants the player the prismatic tier of a Trait"; without it the count selects an ordinary tier only.
    Returns counts, active tiers (implemented), inactive traits and structured errors."""
    by_name = {e["name"]: tid for tid, e in catalog.items()}
    best: dict[tuple[str, str], int] = {}
    for u in units:
        for nm in u["traits"]:
            key = (nm, u["champion"])
            best[key] = max(best.get(key, 0), int(u["star"]))
    counts: dict[str, int] = {}
    for (nm, _cid), star in best.items():
        tid = by_name.get(nm)
        mode = catalog[tid]["counts"] if tid else "units"
        counts[nm] = counts.get(nm, 0) + (star if mode == "star_levels" else 1)
    for tid in prismatic_quests:  # a completed quest is resolved even with no member fielded: what the prismatic
        if tid in catalog:        # tier does at zero (or any) members is in no record, so it is refused by name
            counts.setdefault(catalog[tid]["name"], 0)
    out: dict[str, Any] = {"counts": {}, "active": [], "inactive": [], "errors": []}
    for nm, n in sorted(counts.items()):
        tid = by_name.get(nm)
        ident = tid or nm
        out["counts"][ident] = n
        prism = catalog[tid].get("prismatic") if tid else None
        if tid and tid in prismatic_quests:
            if not prism:
                out["errors"].append({"entity": tid, "field": "prismatic.tier",
                                      "reason": f"{nm}: a Prismatic Quest is marked complete but no prismatic tier "
                                                "is recorded"})
            else:
                why = (f"{nm}: Prismatic Quest complete with no member fielded; what the prismatic tier "
                       f"({prism['count']}) does at zero members is in no record") if n == 0 else (
                       f"{nm}: Prismatic Quest complete at {n} units; whether the prismatic tier ({prism['count']}) "
                       "needs the count, and its effect, are in no record")
                out["errors"].append({"entity": tid, "field": "prismatic.quest_activation", "reason": why})
            continue
        bps = catalog[tid]["breakpoints"] if tid else None
        if not bps:
            if n > unknown_max:
                out["errors"].append({"entity": ident, "field": "breakpoints",
                                      "reason": f"{nm}: {n} units and no breakpoint record"})
            else:
                out["inactive"].append({"trait_id": ident, "name": nm, "count": n, "next": None})
            continue
        reached = [b for b in bps if b <= n]
        if not reached:
            out["inactive"].append({"trait_id": tid, "name": nm, "count": n, "next": bps[0]})
            continue
        tier = max(reached)
        rec = {"trait_id": tid, "name": nm, "count": n, "tier": tier}
        impl = impls.get(tid)
        if impl is None:
            out["errors"].append({"entity": tid, "field": f"tier{tier}.effect",
                                  "reason": f"{nm} active at {n} (tier {tier}); effect not implemented"})
        elif impl.kind == "refuse_active":
            fld = dict(impl.missing).get(tier, f"tier{tier}.effect")
            out["errors"].append({"entity": tid, "field": fld,
                                  "reason": f"{nm} active at {n} (tier {tier}); needs {fld}, which no record supplies"})
        else:
            out["active"].append(rec)
    return out


def tier_row(impl: TraitImpl, tier: int) -> dict[str, Any]:
    return next(t for t in impl.tiers if int(t["count"]) == tier)


def durability_at(rng: tuple[float, float], missing: float, curve: str = "linear_missing_hp", max_at: float = 1.0) -> float:
    lo, hi = rng
    if curve != "linear_missing_hp":
        raise ValueError(curve)
    x = min(max(missing / max_at, 0.0), 1.0)
    return lo + (hi - lo) * x


# ---------------------------------------------------------------------------
# Cone geometry (pure)
# ---------------------------------------------------------------------------

def pixel(p: tuple[int, int]) -> tuple[float, float]:
    """Hex centre in units of one hex width (odd rows offset right)."""
    r, c = p
    return (c + 0.5 * (r & 1), r * math.sqrt(3) / 2)


def cone_hits(geom: dict[str, Any], caster: tuple[int, int], target: tuple[int, int],
              enemies: dict[str, tuple[int, int]], params: dict[str, Any] | None = None) -> list[str]:
    """Enemy uids hit besides the target (which is always hit), sorted by uid."""
    out = []
    if geom["kind"] == "near_target":
        radius = (params or {}).get("cone_radius_hexes", geom.get("radius", 1))
        length = (params or {}).get("cone_length_hexes", geom.get("length", 2))
        for uid, p in enemies.items():
            if p != target and hex_distance(target, p) <= radius and hex_distance(caster, p) <= length:
                out.append(uid)
        return sorted(out)
    if geom["kind"] != "sector":
        raise ValueError(geom["kind"])
    half = math.radians(geom["angle"]) / 2
    cx, cy = pixel(caster)
    tx, ty = pixel(target)
    ax, ay = tx - cx, ty - cy
    an = math.hypot(ax, ay)
    for uid, p in enemies.items():
        if p == target or p == caster:
            continue
        d = hex_distance(caster, p)
        if d < 1 or d > geom["depth"]:
            continue
        ex, ey = pixel(p)
        vx, vy = ex - cx, ey - cy
        cos = (vx * ax + vy * ay) / (math.hypot(vx, vy) * an)
        ang = math.acos(max(-1.0, min(1.0, cos)))
        if ang < half - 1e-9 or (geom.get("edges") == "inclusive" and abs(ang - half) <= 1e-9):
            out.append(uid)
    return sorted(out)


# ---------------------------------------------------------------------------
# The fight
# ---------------------------------------------------------------------------

class FlexFight2(FlexFight):
    def __init__(self, blue: Board, red: Board, units: dict[str, UnitTemplate], rules: CombatRules, *,
                 flex: V2Rules = V2Rules(), seed: int = 0, trial: int = 0, trace: bool = False,
                 prismatic_quests: dict[str, Any] | None = None):
        self.prismatic_quests = {k: tuple(v) for k, v in (prismatic_quests or {}).items()}
        self.dots: list[dict[str, Any]] = []
        self.trait_state: dict[str, Any] = {}
        self.cone_audit: list[dict[str, Any]] = []  # every candidate shape's victims at each cone (not in the trace)
        self._dot_seq = 0
        if flex.identity not in ("input_order", "board_state"):
            raise ValueError(flex.identity)
        self.board_state = flex.identity == "board_state"
        if self.board_state:
            blue, red = canonical_board(blue), canonical_board(red)
        placements = [("blue", p) for p in blue.units] + [("red", p) for p in red.units]
        super().__init__(blue, red, units, rules, flex=flex, seed=seed, trial=trial, trace=trace)
        ids = {f"{t}:{p.slot}": combat_id(t, p) for t, p in placements}
        for k, f in enumerate(self.fighters):
            f.state["move_ready"] = flex.first_move_delay
            f.state["dying_at"] = None
            f.state["due_at_death"] = None
            f.state["target_at_death"] = None
            f.combat_id = ids[f.uid]
            f.canon = k
        if self.board_state:
            # Redraw the initiative permutation over the board-state order (same stream, same single shuffle).
            self.initiative = random.Random(int.from_bytes(hashlib.sha256(
                f"tft-set19-flex-initiative|{seed}|{trial}".encode()).digest()[:8], "big"))
            order = list(self.fighters)
            self.initiative.shuffle(order)
            self.rank = {f.uid: k for k, f in enumerate(order)}
            for f in self.fighters:
                f.order = self.rank[f.uid]  # Taric's equal-distance ally tie reads ``order``: seeded initiative

    # ---- targeting ties -----------------------------------------------------
    def _choose_target(self, f: Fighter, foes: list[Fighter], reason: str) -> Fighter | None:
        if not self.board_state:
            return super()._choose_target(f, foes, reason)
        if not foes:
            f.target = None
            return None
        best_d = min(self.distance(f, e) for e in foes)
        near = [e for e in foes if self.distance(f, e) == best_d]
        top = min(sim.ROLE_PRIORITY.get(e.role, 1) for e in near)
        near = sorted((e for e in near if sim.ROLE_PRIORITY.get(e.role, 1) == top), key=lambda e: e.canon)
        tgt = self._tiebreak(near, "target")
        old = f.target
        f.target = tgt
        self.log("target", f, unit=f.uid, target=tgt.uid, distance=best_d, previous=old.uid if old else None,
                 reason=reason, tied=[e.uid for e in near] if len(near) > 1 else None)
        return tgt

    # ---- strict ---------------------------------------------------------
    def unsupported(self, entity: str, field: str, reason: str) -> None:
        self.log("unsupported", None, entity=entity, field=field, reason=reason)
        raise Unsupported([{"entity": entity, "field": field, "reason": reason}])

    # ---- traits ----------------------------------------------------------
    def check_traits(self) -> None:
        fx: V2Rules = self.flex
        if fx.trait_mode == "legacy":
            quests = sorted((team, tid) for team, ids in self.prismatic_quests.items() for tid in ids)
            if quests:  # the v1 resolver has no quest input; a declared quest is refused, never ignored
                raise Unsupported([{"entity": tid, "field": "prismatic.quest_activation", "team": team,
                                    "reason": "a completed Prismatic Quest is declared; the legacy trait resolver "
                                              "has no record of its activation"} for team, tid in quests])
            try:
                return super().check_traits()
            except Unsupported:
                raise
            except NotModeled as exc:  # the v1 resolver refuses by message; keep one structured contract
                raise Unsupported([{"entity": "legacy_traits", "field": "active_trait_effect",
                                    "reason": str(exc)}]) from exc
        impls = {i.trait_id: i for i in fx.trait_impls}
        errors = []
        for team in ("blue", "red"):
            side = [f for f in self.fighters if f.team == team]
            res = resolve_traits([{"uid": f.uid, "champion": f.template.id, "star": f.star,
                                   "traits": f.template.traits} for f in side],
                                 fx.catalog, impls, fx.unknown_breakpoint_max_units,
                                 frozenset(self.prismatic_quests.get(team, ())))
            self.trait_state[team] = res
            errors += [{**e, "team": team} for e in res["errors"]]
            for a in res["active"]:
                impl = impls[a["trait_id"]]
                on = impl.enabled and team in fx.trait_teams
                row = tier_row(impl, a["tier"])
                members = [f for f in side if a["name"] in f.template.traits]
                rec = {"team": team, "trait": a["name"], "trait_id": a["trait_id"], "count": a["count"],
                       "breakpoint": a["tier"], "enabled": on, "effect_kind": impl.kind, "values": {}}
                if impl.kind == "stat_tiers":
                    rec.update(formula=impl.formula, team_amounts=dict(row["team"]), member_amounts=dict(row["members"]),
                               recipients=[f.uid for f in side], members=[f.uid for f in members])
                    for f in side:
                        amounts = row["members"] if f in members else row["team"]
                        for stat, amt in amounts.items():
                            before = getattr(f, stat)
                            if on:
                                setattr(f, stat, before + amt if impl.formula == "additive" else before * (1 + amt / 100))
                            rec["values"][f.uid] = [before, getattr(f, stat)]
                elif impl.kind == "durability_tiers":
                    rec.update(range=list(row["range"]), max_at=row.get("max_at", 1.0), recipients=[f.uid for f in members])
                    for f in members:
                        if on:
                            f.state["durability"] = (tuple(row["range"]), float(row.get("max_at", 1.0)), a["trait_id"])
                        rec["values"][f.uid] = list(row["range"]) if on else [0.0, 0.0]
                else:
                    raise ValueError(impl.kind)
                self.trait_log.append(rec)
                self.log("trait", None, **rec)
        if errors:
            raise Unsupported(errors)

    # ---- damage, healing and periodic effects ----------------------------
    def _durability(self, dst: Fighter, raw_post: float, kind: str = "physical") -> float:
        d = dst.state.get("durability")
        if not d:
            return 0.0
        rng, max_at, tid = d
        if kind == "true":
            if self.flex.strict:
                self.unsupported(tid, "durability.true_damage", f"true damage on {dst.uid}: no 19.1 record says "
                                 "whether Durability reduces it")
            if self.flex.durability_true_damage == "exempt":
                return 0.0
            if self.flex.durability_true_damage != "reduced":
                raise ValueError(self.flex.durability_true_damage)
        hp = dst.hp if self.flex.durability_sampling == "before_hit" else max(dst.hp - raw_post, 0.0)
        missing = 1.0 - hp / dst.max_hp
        if self.flex.strict and missing > EPS:
            self.unsupported(tid, "durability_curve", f"{dst.uid} at {missing:.1%} missing HP; only the full-HP "
                             "endpoint is defined")
        return durability_at(rng, missing, self.flex.durability_curve, max_at)

    # ---- Armor reduction below zero (Xayah's feathers) ---------------------
    def reduce_armor(self, src: Fighter, dst: Fighter, cut: float) -> None:
        """Lower ``dst``'s Armor by ``cut`` for the rest of combat. Above zero every rule agrees. A cut past zero
        depends on ``xayah_armor_floor``: ``cap_zero`` stops at 0; ``below_zero_league`` goes negative (and
        ``_armor_multiplier`` then uses League's negative-Armor formula); ``refuse`` sets Armor to 0 and keeps the
        rest as a pending deficit, refused only when that unit's Armor is next read or written, because until then
        every rule gives the same fight."""
        rule = self.flex.xayah_armor_floor
        after = dst.armor - cut
        if after >= -EPS:  # the pre-floor engine's own test and arithmetic, unchanged
            dst.armor -= cut
            return
        if rule in ("cap_zero", "below_zero_league"):
            dst.armor = 0.0 if rule == "cap_zero" else after
            self.log("armor_floor_cut", src, target=dst.uid, rule=rule, armor_after=round(dst.armor, 3))
            return
        if rule != "refuse":
            raise ValueError(rule)
        d = dst.state.setdefault("armor_deficit", {"points": 0.0, "entity": src.template.id, "since": self.t})
        d["points"] += -after
        dst.armor = 0.0
        self.log("armor_floor_pending", src, target=dst.uid, deficit=round(d["points"], 3))

    def _armor_multiplier(self, dst: Fighter, what: str) -> float:
        d = dst.state.get("armor_deficit")
        if d:
            self.unsupported(d["entity"], "ability.armor_floor",
                             f"{dst.uid}: {d['points']:g} Armor reduction below 0 pending since {d['since']:g} s and "
                             f"this {what} hit reads Armor; no 19.1 source says whether Armor can fall below 0")
        if dst.armor >= -EPS:
            return 100.0 / (100.0 + dst.armor)
        if self.flex.xayah_armor_floor != "below_zero_league":
            raise ValueError(f"{dst.uid} at {dst.armor:g} Armor under {self.flex.xayah_armor_floor}")
        return 2.0 - 100.0 / (100.0 - dst.armor)  # League: 2 - 100/(100 - Armor) below zero (not a TFT source)

    def deal_damage(self, src: Fighter, dst: Fighter, raw: float, kind: str, what: str) -> float:
        """``sim.Fight.deal_damage`` plus Durability, attribution of periodic damage and the simultaneous-damage
        alternative. With neither Durability nor the alternative it is event-for-event identical to v1."""
        if not dst.alive:
            return 0.0
        prev = getattr(self, "_ctx", None)
        self._ctx = (src, dst)
        try:
            if kind == "physical":
                mult = self._armor_multiplier(dst, what)
            elif kind == "magic":
                mult = 100.0 / (100.0 + dst.mr)
            elif kind == "true":
                mult = 1.0
            else:
                raise ValueError(kind)
            dur = self._durability(dst, raw * mult, kind)
            post = raw * mult * (1.0 - dur)
            left, absorbed = post, 0.0
            for s in sorted(dst.shields, key=lambda s: s.expires):
                if s.expires <= self.t + EPS or left <= 0:
                    continue
                take = min(s.amount, left)
                s.amount -= take
                left -= take
                absorbed += take
            dst.shields = [s for s in dst.shields if s.amount > EPS and s.expires > self.t + EPS]
            dst.hp -= left
            src.stats["damage_dealt"] += post
            dst.stats["damage_taken"] += post
            dst.stats["shield_absorbed"] += absorbed
            r = self.rules
            if dst.role in r.damage_mana_roles:
                gain = min(r.damage_mana_cap, r.damage_mana_pre * raw + r.damage_mana_post * post)
                self.gain_mana(dst, gain, "damage taken")
            extra = {"durability": round(dur, 4)} if dur else {}
            self.log("damage", src, target=dst.label, source=what, damage_type=kind, raw=round(raw, 3),
                     post=round(post, 3), absorbed=round(absorbed, 3), hp_after=round(max(dst.hp, 0.0), 3), **extra)
            if dst.hp <= EPS:
                dst.hp = 0.0
                dst.alive = False
                dst.died_at = self.t
                simultaneous = self.flex.order_mode == "simultaneous_damage"
                if simultaneous:  # read what was eligible at the instant of death before any cleanup (a move in
                    # progress, a cast, the target, impacts in flight); _release below clears the move lock
                    dst.state["dying_at"] = self.t
                    dst.state["due_at_death"] = self._due_now(dst)
                    tgt = dst.target if dst.target is not None and dst.target.alive else None
                    dst.state["target_at_death"] = tgt
                else:  # a unit killed at t still finishes a cast ending at t under the alternative
                    dst.casting = False
                self.log("death", dst, killed_by=src.label, source=what)
                sim.ABILITIES[src.template.ability_kind].on_kill(self, src, dst)
                self._release(dst)
                self.dots = [d for d in self.dots if d["target"] is not dst]
            return post
        finally:
            self._ctx = prev

    def heal(self, src: Fighter, dst: Fighter, amount: float, what: str) -> float:
        """Restore HP, reduced by an active Wound. Shields are separate and never wounded."""
        if not dst.alive:
            return 0.0
        w = dst.state.get("wound")
        active = w is not None and w["expires"] > self.t + EPS
        if active and self.flex.strict and w["status"] != "documented":
            self.unsupported(w["entity"], "ability.wound_fraction", f"Wound on {dst.uid} is {w['status']}")
        eff = amount * (1.0 - w["fraction"]) if active else amount
        restored = min(eff, dst.max_hp - dst.hp)
        dst.hp += restored
        self.log("heal", src, target=dst.uid, source=what, amount=round(amount, 3),
                 wound=w["fraction"] if active else 0.0, restored=round(restored, 3), hp_after=round(dst.hp, 3))
        return restored

    def apply_wound(self, src: Fighter, dst: Fighter, fraction: float, duration: float, status: str) -> None:
        if not dst.alive:
            return
        cur = dst.state.get("wound")
        if cur is not None and cur["expires"] > self.t + EPS and cur["fraction"] > fraction + EPS:
            self.log("wound_kept", src, target=dst.uid, kept=cur["fraction"], offered=fraction)
            return
        dst.state["wound"] = {"fraction": fraction, "expires": self.t + duration, "entity": src.template.id,
                              "status": status, "source": src.uid}
        self.log("wound", src, target=dst.uid, fraction=fraction, expires=round(self.t + duration, 4), status=status)

    def apply_burn(self, src: Fighter, dst: Fighter, fraction: float, duration: float) -> None:
        if not dst.alive:
            return
        if self.flex.strict:
            self.unsupported(src.template.id, "ability.burn_tick_schedule",
                             "first tick, tick interval and partial final tick are not in any record")
        cur = next((d for d in self.dots if d["target"] is dst), None)
        if cur is not None and cur["fraction"] > fraction + EPS:
            self.log("burn_kept", src, target=dst.uid, kept=cur["fraction"], offered=fraction)
            return
        if cur is not None:
            self.dots.remove(cur)
        if self.flex.burn_ticks != "four_complete_ticks":
            raise ValueError(self.flex.burn_ticks)
        ticks = int(round(duration))
        self._dot_seq += 1
        self.dots.append({"src": src, "target": dst, "fraction": fraction, "next": self.t + 1.0, "left": ticks,
                          "seq": self._dot_seq, "replaced": cur is not None})
        self.log("burn", src, target=dst.uid, fraction=fraction, ticks=ticks, first_tick=round(self.t + 1.0, 4),
                 last_tick=round(self.t + ticks, 4), replaced=cur is not None)

    def _dot_tick(self, d: dict[str, Any]) -> None:
        d["left"] -= 1
        d["next"] += 1.0
        if d["left"] <= 0:
            self.dots.remove(d)
        dst = d["target"]
        self.deal_damage(d["src"], dst, d["fraction"] * dst.max_hp, "true", "burn")

    # ---- Annie's cone ----------------------------------------------------
    def _geom(self, name: str) -> dict[str, Any]:
        return (self.flex.cone_geometries or {})[name]

    def cone_victims(self, f: Fighter, target: Fighter) -> list[Fighter]:
        """The target plus every other enemy the profile's cone covers, read at cast start or at resolution."""
        snap = f.state.pop("cone_snapshot", None)
        if snap is not None:
            return [u for u in snap if u.alive]
        foes = {e.uid: e.pos for e in self.enemies(f)}
        params = f.template.ability_params
        names = list(self.flex.cone_geometries or {}) or [self.flex.cone_geometry]
        sets = {n: tuple(cone_hits(self._geom(n), f.pos, target.pos, foes, params)) for n in names}
        self.cone_audit.append({"t": round(self.t, 4), "caster": f.uid, "target": target.uid,
                                "chosen": self.flex.cone_geometry, "sets": {n: list(v) for n, v in sets.items()},
                                "agree": len(set(sets.values())) == 1})
        if self.flex.strict and len(set(sets.values())) > 1:
            self.unsupported(f.template.id, "ability.cone_shape",
                             "candidate shapes disagree: " + "; ".join(f"{n}={list(v)}" for n, v in sets.items()))
        hit = sets[self.flex.cone_geometry] if self.flex.cone_geometry in sets else next(iter(sets.values()))
        by_uid = {e.uid: e for e in self.enemies(f)}
        victims = [by_uid[u] for u in hit]
        if self.board_state:
            victims.sort(key=lambda e: e.canon)
        return [target] + victims

    def start_cast(self, f: Fighter) -> None:
        super().start_cast(f)
        ab = sim.ABILITIES[f.template.ability_kind]
        if getattr(ab, "samples_cone", False) and self.flex.cone_sample == "cast_start" and f.target is not None:
            f.state["cone_snapshot"] = self.cone_victims(f, f.target)
            self.log("cone_sampled", f, targets=[u.uid for u in f.state["cone_snapshot"]])

    # ---- attacks ---------------------------------------------------------
    def attack(self, f: Fighter) -> None:
        own = getattr(sim.ABILITIES[f.template.ability_kind], "replace_attack", None)
        if own is not None:   # a passive that changes the basic attack itself (Gnar's rock)
            own(self, f)
        else:
            super().attack(f)
        hook = getattr(sim.ABILITIES[f.template.ability_kind], "on_attack", None)
        if hook is not None:
            hook(self, f, f.target)

    # ---- main loop ---------------------------------------------------------
    def _due_now(self, f: Fighter) -> set[str]:
        """The actions of ``f`` already eligible at this instant (read at the moment it dies)."""
        due = set()
        if f.casting and f.cast_end <= self.t + EPS:
            due.add("finish_cast")
        if any(x[2] is f and x[0] <= self.t + EPS for x in self.pending):
            due.add("impact")
        tgt = f.target if f.target is not None and f.target.alive else None
        if not f.casting and f.state.get("moving") is None and tgt is not None and self.in_range(f, tgt) \
                and f.next_attack <= self.t + EPS:
            due.add("attack")
        return due

    def _candidates(self) -> list[tuple]:
        out = []
        for item in self.pending:
            out.append((item[0], KIND_PRIORITY["impact"], self.rank[item[2].uid], "impact", item[2]))
        for d in self.dots:  # a tick takes its source's initiative, as an impact does; equal keys keep list order
            out.append((d["next"], KIND_PRIORITY["dot"], self.rank[d["src"].uid], "dot", d))
        for f in self.fighters:
            dying = not f.alive and f.state.get("dying_at") is not None and abs(f.state["dying_at"] - self.t) <= EPS
            if not f.alive and not dying:
                continue
            r = self.rank[f.uid]
            if f.casting:
                out.append((f.cast_end, KIND_PRIORITY["finish_cast"], r, "finish_cast", f))
                continue
            m = f.state["moving"]
            if m is not None:
                if not dying:
                    out.append((m["arrive"], KIND_PRIORITY["arrive"], r, "arrive", f))
                continue
            tgt = f.target if f.target is not None and f.target.alive else None
            ready = tgt is not None and self.in_range(f, tgt)
            needs = sim.ABILITIES[f.template.ability_kind].needs_target
            mt = self.mana_full_time(f)
            if mt is not None and (ready or not needs) and not dying:
                out.append((mt, KIND_PRIORITY["start_cast"], r, "start_cast", f))
            if ready:
                out.append((max(f.next_attack, self.t), KIND_PRIORITY["attack"], r, "attack", f))
            elif f.state["wait_version"] != self.occ_version and not dying:
                out.append((max(f.state["move_ready"], self.t), KIND_PRIORITY["move"], r, "move", f))
        if any(not f.alive for f in self.fighters):  # a dying unit acts only at the instant it died,
            out = [c for c in out if c[3] in ("impact", "dot") or c[4].alive or (  # and only as it was due when
                c[0] <= self.t + EPS and c[3] in (c[4].state.get("due_at_death") or ()))]  # it died
        return out

    def run(self) -> FightResult:
        r = self.rules
        for f in sorted(self.fighters, key=lambda f: self.rank[f.uid]):
            self.acquire_target(f)
            f.next_attack = 0.0 if r.first_attack == "immediate" else 1.0 / f.attack_speed
        self.log("combat_start", None, blue=[f.uid for f in self.fighters if f.team == "blue"],
                 red=[f.uid for f in self.fighters if f.team == "red"],
                 initiative=sorted(self.rank, key=self.rank.get),
                 positions={f.uid: list(f.pos) for f in self.fighters},
                 **({"combat_ids": {f.uid: f.combat_id for f in self.fighters}} if self.board_state else {}))
        end_reason = "elimination"
        same_instant, last_t = 0, -1.0
        settle: set | None = None
        while True:
            cands = self._candidates()
            if self.winner() is not None:
                # simultaneous damage: settle the instant before victory is evaluated, but only what was already
                # due when the side was eliminated (SETTLE_KINDS); nothing unlocked during settlement starts
                if self.flex.order_mode != "simultaneous_damage":
                    break
                if settle is None:
                    settle = {(c[3], id(c[4])) for c in cands if c[0] <= self.t + EPS and c[3] in SETTLE_KINDS}
                cands = [c for c in cands if c[0] <= self.t + EPS and (c[3], id(c[4])) in settle]
                if not cands:
                    break
            if not cands:
                end_reason = "stalemate"
                self.log("stalemate", None, detail="every living unit is waiting for a path that never opens")
                break
            best = min(cands, key=lambda c: c[:3])
            t_next = best[0]
            if t_next > r.time_limit + EPS:
                self.advance_mana(r.time_limit)
                self.t = r.time_limit
                end_reason = "timeout"
                self.log("timeout", None)
                break
            same_instant = same_instant + 1 if abs(t_next - last_t) <= EPS else 0
            if same_instant > MAX_EVENTS_PER_INSTANT:
                raise RuntimeError(f"more than {MAX_EVENTS_PER_INSTANT} events at t={t_next}: zero-time loop")
            last_t = t_next
            self.advance_mana(t_next)
            self.t = t_next
            kind, f = best[3], best[4]
            if kind in ("attack", "finish_cast") and not f.alive and f.state.get("due_at_death"):
                f.state["due_at_death"].discard(kind)  # each due action of a dying unit resolves once
            if settle is not None and kind in ("attack", "finish_cast"):
                settle.discard((kind, id(f)))
            if kind == "dot":
                self._dot_tick(f)
            elif kind == "impact":
                self.pending = [x for x in self.pending if x[2] is not f or x[0] != t_next]
                self._as_living(f, self.impact)
            elif kind == "finish_cast":
                self._as_living(f, self.finish_cast)
            elif kind == "arrive":
                self.arrive(f)
            elif kind == "start_cast":
                self.start_cast(f)
                if r.cast_time <= EPS:
                    self.finish_cast(f)
            elif kind == "attack":
                if f.alive:
                    tgt = self.acquire_target(f)
                else:  # a dying unit's due attack goes to the target it had when it died, or not at all
                    tgt = f.state.get("target_at_death")
                    tgt = tgt if tgt is not None and tgt.alive else None
                if tgt is not None and self.in_range(f, tgt):
                    self._as_living(f, self.attack)
            else:
                self.move(f)
            self._check_invariants()
        win = self.winner() if end_reason == "elimination" else None
        if win == "draw":
            win, end_reason = None, "mutual_elimination"
        self.log("combat_end", None, winner=win, reason=end_reason)
        survivors = [{"unit": f.uid, "hp": round(f.hp, 2), "max_hp": round(f.max_hp, 2),
                      "shield": round(f.shield_total(self.t), 2), "pos": list(f.pos)} for f in self.fighters if f.alive]
        units = [{"unit": f.uid, **({"combat_id": f.combat_id} if self.board_state else {}), "champion": f.template.id, "star": f.star, "alive": f.alive, "hp": round(f.hp, 2),
                  "max_hp": round(f.max_hp, 2), "ap": f.ap, "pos": list(f.pos),
                  "died_at": None if f.died_at is None else round(f.died_at, 4), "crit_draws": f.crit.draws,
                  **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in f.stats.items()}}
                 for f in self.fighters]
        res = FightResult(winner=win, end_reason=end_reason, duration=round(self.t, 4), survivors=survivors,
                          units=units, trace=self.trace if self.trace_on else None)
        res.deciding = [{"initiative_draws": self.initiative_draws, "traits": self.trait_log,
                         "trait_state": self.trait_state, "cone_audit": self.cone_audit}]
        return res

    def _as_living(self, f: Fighter, action) -> None:
        """Run ``action(f)``; a unit killed at this instant (simultaneous damage only) acts as if alive."""
        at = f.state.get("dying_at")
        dying = not f.alive and at is not None and abs(at - self.t) <= EPS
        if dying:
            f.alive = True
        try:
            action(f)
        finally:
            if dying:
                f.alive = False


def run_flex2_fight(blue: Board, red: Board, units: dict[str, UnitTemplate], rules: CombatRules, *,
                    flex: V2Rules = V2Rules(), seed: int = 0, trial: int = 0, trace: bool = False,
                    prismatic_quests: dict[str, Any] | None = None) -> FightResult:
    return FlexFight2(blue, red, units, rules, flex=flex, seed=seed, trial=trial, trace=trace,
                      prismatic_quests=prismatic_quests).run()
