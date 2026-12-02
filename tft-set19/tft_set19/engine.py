"""Shop, pool and economy engine for one branch of one scenario.

One ``Session`` is one trial. Randomness enters only through
``chooser.pick(weights, total)``, so the same code serves seeded sampling
(``RandomChooser``) and exact enumeration (``exact.ScriptedChooser``).

Copy accounting, for every champion at every step::

    pool + copies offered in this player's shop + this player's holdings
         + copies outside (opponents, unseen, other shops) == bag size

* drawing an offer moves a copy pool -> shop (reserved)
* a refresh releases unbought offers shop -> pool
* a purchase moves the reserved copy shop -> holdings, exactly once
* a sale moves all underlying copies holdings -> pool
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, NamedTuple

from . import holdings as H
from . import quests as Q
from .scenario import Branch, Scenario


class UnresolvedRule(RuntimeError):
    """A rule Riot has not documented decides the outcome and the scenario gives no assumption."""

    def __init__(self, rule: str, message: str):
        self.rule = rule
        super().__init__(message)


class RandomChooser:
    __slots__ = ("_random",)

    def __init__(self, rng) -> None:
        self._random = rng.random

    def pick(self, weights, total) -> int:
        r = self._random() * total
        i = 0
        for w in weights:
            r -= w
            if r < 0:
                return i
            i += 1
        for j in range(len(weights) - 1, -1, -1):  # float round-off at the top end
            if weights[j] > 0:
                return j
        raise ValueError("pick() called with no positive weight")


class TrialOutcome(NamedTuple):
    bought: bool            # owned the goal number of copies by the deadline
    seen_enough: bool       # target offers seen >= copies needed (seeing is not buying)
    seen_offers: int        # target offers across all shops generated or held
    end_gold: int
    spend_roll: int
    spend_xp: int
    spend_units: int
    rolls: int              # paid refreshes
    end_level: int
    xp_plan_failed: bool    # a planned XP purchase could not be made
    unbuyable_sightings: int  # shops that showed the target but it could not be bought
    hit_phase: int          # phase index of the hit, -1 if none


@dataclass
class QuestSpec:
    champion: int
    subject: int
    condition: Any
    field_in_combat: bool
    required_level: int


@dataclass
class CompiledPhase:
    label: str
    income: int
    auto_xp: int
    free_shop: bool
    opponent_purchases: tuple[tuple[int, int], ...]
    resolved_unlocks: tuple[int, ...]


@dataclass
class CompiledBranch:
    """Everything a trial needs, as flat index-based arrays."""

    scenario_name: str
    variant: str
    branch_name: str
    run_label: str
    ids: list[str]
    index: dict[str, int]
    tier: list[int]
    price: list[int]
    bag: list[int]
    pool0: list[int]
    external0: list[int]
    shop0: list[int | None]
    eligible0: list[list[int]]   # per tier index 0..4
    is_elig0: list[bool]
    mult0: list[Any]
    unlocked0: frozenset[int]
    pending0: list[int]
    units0: list[list]
    bench_free0: int
    gold0: int
    level0: int
    xp0: int
    odds: dict[int, tuple[int, ...]]
    tier_by_percentile: dict[int, tuple[int, ...]]
    slots: int
    refresh_cost: int
    xp_cost: int
    xp_amount: int
    xp_next: dict[int, int]
    max_level: int
    generate_shop_at_start: bool
    phases: list[CompiledPhase]
    round_start_order: tuple[str, ...]
    economy: dict[str, Any]
    quests: list[QuestSpec]
    target: int
    goal: int
    need: int
    reserve: int
    purchase_floor: int
    stop_when_unbuyable: bool
    lock_when_unbuyable: bool
    plan: dict[int, list]
    release_then_draw: bool
    guarantee_first: bool
    combine_free: bool
    simultaneous: str | None
    sold_out: str | None
    pass_decay: str | None
    explicit_mult: dict[int, Any]
    floor_mult: Any
    competition_mult: Any
    competition_min_held: int
    competition_threshold: int
    unlockers0: dict[int, int]
    sell_refund: str
    exact: bool
    assumptions_used: dict[str, Any] = field(default_factory=dict)


def _num(x: Fraction, exact: bool):
    if x == 1:
        return 1
    return x if exact else float(x)


def compile_branch(
    sc: Scenario,
    branch: Branch,
    *,
    exact: bool = False,
    pass_decay: str | None = None,
    competition_multiplier: Fraction | None = None,
    run_label: str = "",
) -> CompiledBranch:
    rs = sc.ruleset
    ids = sorted(rs.champions)
    index = {cid: i for i, cid in enumerate(ids)}
    n = len(ids)
    tier = [rs.champions[c].shop_tier for c in ids]
    price = [rs.champions[c].price for c in ids]
    bag = [rs.bag_size(c) for c in ids]

    external = [0] * n
    for src in (sc.opponents_held, sc.unseen_held, sc.other_shops_reserved):
        for cid, k in src.items():
            external[index[cid]] += k
    owned = [0] * n
    for u in sc.holdings:
        owned[index[u.champion]] += u.copies
    shop = [None if c is None else index[c] for c in (sc.current_shop or (None,) * rs.value("shop_slots"))]
    in_shop = [0] * n
    for c in shop:
        if c is not None:
            in_shop[c] += 1
    pool = [bag[i] - external[i] - owned[i] - in_shop[i] for i in range(n)]

    unlocked = {index[c] for c in sc.unlocked}
    is_elig = [(not rs.champions[ids[i]].is_unlockable) or (i in unlocked) for i in range(n)]
    eligible = [[i for i in range(n) if is_elig[i] and tier[i] == t] for t in (1, 2, 3, 4, 5)]

    floor = rs.value("pass_decay_floor")
    explicit = {index[c]: m for c, m in sc.unlock_weight_multipliers.items()}
    comp_min = int(rs.value("competition_reduction_min_held"))
    comp_thr = int(rs.value("competition_reduction_unlocker_threshold"))
    unlockers = {index[c]: sc.unlockers(c) for c in rs.unlockable_ids()}

    def base_mult(i: int, owned_i: int) -> Fraction:
        if not rs.champions[ids[i]].is_unlockable:
            return Fraction(1)
        if i in explicit:
            m = Fraction(explicit[i])
        elif pass_decay == "floor" and owned_i == 0:
            m = Fraction(floor)
        else:
            m = Fraction(1)
        if (
            competition_multiplier is not None
            and tier[i] >= 4
            and owned_i >= comp_min
            and unlockers.get(i, 0) < comp_thr
        ):
            m *= competition_multiplier
        return m

    mult = [_num(base_mult(i, owned[i]) if i in unlocked else Fraction(1), exact) for i in range(n)]

    t_idx = index[branch.target.champion]
    goal = branch.target.owned_copies_goal
    phases = [
        CompiledPhase(
            label=p.label,
            income=p.income,
            auto_xp=p.auto_xp,
            free_shop=p.free_shop,
            opponent_purchases=tuple((index[c], k) for c, k in p.opponent_purchases),
            resolved_unlocks=tuple(index[c] for c in p.resolved_unlocks),
        )
        for p in sc.phases
    ]
    plan: dict[int, list] = {}
    for s in branch.plan:
        plan.setdefault(s.phase, []).append(s)

    quests = []
    for cid in sc.track_quests:
        spec = Q.SUPPORTED_QUESTS[cid]
        req = rs.champions[cid].unlock
        quests.append(
            QuestSpec(
                champion=index[cid],
                subject=index[spec["subject"]],
                condition=spec["condition"],
                field_in_combat=req.field_in_combat,
                required_level=req.required_player_level,
            )
        )

    xp_next = {}
    for key, rule in rs.rules.items():
        if key.startswith("xp_to_next_level."):
            xp_next[int(key.split(".")[1])] = int(rule.value)

    return CompiledBranch(
        scenario_name=sc.name,
        variant=sc.variant,
        branch_name=branch.name,
        run_label=run_label,
        ids=ids,
        index=index,
        tier=tier,
        price=price,
        bag=bag,
        pool0=pool,
        external0=external,
        shop0=shop,
        eligible0=eligible,
        is_elig0=is_elig,
        mult0=mult,
        unlocked0=frozenset(unlocked),
        pending0=[index[c] for c in sc.pending_guarantees],
        units0=[[index[u.champion], u.star, u.location, u.items] for u in sc.holdings],
        bench_free0=sc.bench_free_slots,
        gold0=sc.gold,
        level0=sc.level,
        xp0=sc.xp,
        odds=dict(rs.shop_odds),
        tier_by_percentile={
            level: tuple(t for t, rate in enumerate(odds) for _ in range(rate))
            for level, odds in rs.shop_odds.items()
        },
        slots=int(rs.value("shop_slots")),
        refresh_cost=int(rs.value("refresh_cost")),
        xp_cost=int(rs.value("xp_purchase_cost")),
        xp_amount=int(rs.value("xp_purchase_amount")),
        xp_next=xp_next,
        max_level=rs.max_level,
        generate_shop_at_start=sc.generate_shop_at_start,
        phases=phases,
        round_start_order=sc.round_start_order,
        economy=dict(sc.economy),
        quests=quests,
        target=t_idx,
        goal=goal,
        need=goal - owned[t_idx],
        reserve=branch.min_gold_reserve,
        purchase_floor=branch.min_gold_reserve if branch.unit_purchases_respect_reserve else 0,
        stop_when_unbuyable=branch.stop_rolling_when_target_unaffordable,
        lock_when_unbuyable=branch.lock_shop_when_target_unaffordable,
        plan=plan,
        release_then_draw=rs.value("refresh_release_order") == "release_then_draw",
        guarantee_first=bool(rs.value("guarantee_reserved_before_ordinary_slots")),
        combine_free=bool(rs.value("combine_needs_no_bench_slot")),
        simultaneous=sc.assumptions.get("simultaneous_guarantees"),
        sold_out=sc.assumptions.get("sold_out_guarantee"),
        pass_decay=pass_decay,
        explicit_mult={i: _num(Fraction(m), exact) for i, m in explicit.items()},
        floor_mult=_num(Fraction(floor), exact),
        competition_mult=None if competition_multiplier is None else _num(Fraction(competition_multiplier), exact),
        competition_min_held=comp_min,
        competition_threshold=comp_thr,
        unlockers0=unlockers,
        sell_refund=str(rs.value("sell_refund_per_copy")),
        exact=exact,
    )


class Session:
    """Mutable state of one trial. Public methods are also the unit-test API."""

    def __init__(self, cp: CompiledBranch, chooser) -> None:
        self.cp = cp
        self.chooser = chooser
        self.pool = list(cp.pool0)
        self.external = list(cp.external0)
        self.shop: list[int | None] = list(cp.shop0)
        self.eligible = [list(t) for t in cp.eligible0]
        self.is_elig = list(cp.is_elig0)
        self.mult = list(cp.mult0)
        self.tier_stock = [sum(self.pool[c] for c in self.eligible[t]) for t in range(5)]
        # tiers whose eligible champions all have weight multiplier 1 (weights == copies)
        self._plain = [all(self.mult[c] == 1 for c in self.eligible[t]) for t in range(5)]
        # sampling fast path: draw directly from the random stream (same algorithm as RandomChooser.pick)
        self._rnd = chooser._random if type(chooser) is RandomChooser else None
        self.unlocked = set(cp.unlocked0)
        self.unlockers = dict(cp.unlockers0)
        self.pending = list(cp.pending0)
        self.quest_fired: set[int] = set()
        self.units = [list(u) for u in cp.units0]
        self.bench_free = cp.bench_free0
        self.gold = cp.gold0
        self.level = cp.level0
        self.xp = cp.xp0
        self.owned = H.copies_of(self.units, cp.target)
        self.locked = False
        self.phase = 0
        self.seen_offers = 0
        self.spend_roll = 0
        self.spend_xp = 0
        self.spend_units = 0
        self.rolls = 0
        self.free_shops = 0
        self.xp_plan_failed = False
        self.unbuyable = 0
        self.hit_phase = -1
        self.events: list[tuple] = []  # (phase, kind, detail) for tests and traces
        self.shops_by_level: dict[int, int] = {}

    # ---- pool primitives -------------------------------------------
    def _take(self, c: int, k: int = 1) -> None:
        if self.pool[c] < k:
            raise AssertionError(f"pool underflow for {self.cp.ids[c]}")
        self.pool[c] -= k
        if self.is_elig[c]:
            self.tier_stock[self.cp.tier[c] - 1] -= k

    def _give(self, c: int, k: int = 1) -> None:
        self.pool[c] += k
        if self.is_elig[c]:
            self.tier_stock[self.cp.tier[c] - 1] += k

    def conservation_errors(self) -> list[str]:
        errs = []
        in_shop = [0] * len(self.pool)
        for c in self.shop:
            if c is not None:
                in_shop[c] += 1
        held = [0] * len(self.pool)
        for u in self.units:
            held[u[0]] += 3 ** (u[1] - 1)
        for i, b in enumerate(self.cp.bag):
            total = self.pool[i] + in_shop[i] + held[i] + self.external[i]
            if total != b or self.pool[i] < 0:
                errs.append(f"{self.cp.ids[i]}: pool {self.pool[i]} + shop {in_shop[i]} + held {held[i]} + outside {self.external[i]} != {b}")
        for t in range(5):
            if self.tier_stock[t] != sum(self.pool[c] for c in self.eligible[t]):
                errs.append(f"tier {t + 1} stock cache out of sync")
        return errs

    # ---- unlocks -----------------------------------------------------
    def unlock(self, c: int, guarantee: bool) -> None:
        if c in self.unlocked:
            return
        self.unlocked.add(c)
        self.unlockers[c] = self.unlockers.get(c, 0) + 1
        if not self.is_elig[c]:
            self.is_elig[c] = True
            t = self.cp.tier[c] - 1
            self.eligible[t].append(c)
            self.tier_stock[t] += self.pool[c]
        cp = self.cp
        if c in cp.explicit_mult:
            self._set_mult(c, cp.explicit_mult[c])
        elif cp.pass_decay == "floor" and H.copies_of(self.units, c) == 0:
            self._set_mult(c, cp.floor_mult)
        else:
            self._set_mult(c, 1)
        if guarantee:
            self.pending.append(c)
        self.events.append((self.phase, "unlock", cp.ids[c]))

    def _set_mult(self, c: int, m) -> None:
        self.mult[c] = m
        t = self.cp.tier[c] - 1
        self._plain[t] = all(self.mult[x] == 1 for x in self.eligible[t])

    # ---- shop generation ---------------------------------------------
    def _draw_slot(self) -> int | None:
        rnd = self._rnd
        if rnd is not None:
            return self._draw_slot_fast(rnd)
        odds = self.cp.odds[self.level]
        ts = self.tier_stock
        tw = [odds[0] if ts[0] > 0 else 0, odds[1] if ts[1] > 0 else 0, odds[2] if ts[2] > 0 else 0,
              odds[3] if ts[3] > 0 else 0, odds[4] if ts[4] > 0 else 0]
        tot = tw[0] + tw[1] + tw[2] + tw[3] + tw[4]
        if not tot:
            return None
        pick = self.chooser.pick
        t = pick(tw, tot)
        elig = self.eligible[t]
        pool = self.pool
        mult = self.mult
        w = [pool[c] * mult[c] for c in elig]
        c = elig[pick(w, sum(w))]
        pool[c] -= 1
        ts[t] -= 1
        return c

    def _draw_slot_fast(self, rnd, stocked_tiers=None) -> int | None:
        """Same draw as the generic path with RandomChooser, without building weight lists."""
        ts = self.tier_stock
        if stocked_tiers is None:
            odds = self.cp.odds[self.level]
            weights = [rate if stock else 0 for rate, stock in zip(odds, ts)]
            total = sum(weights)
            if not total:
                return None
            t = self.chooser.pick(weights, total)
        else:
            t = stocked_tiers[int(rnd() * 100)]
        elig = self.eligible[t]
        pool = self.pool
        if self._plain[t]:
            r = rnd() * ts[t]
            for c in elig:
                r -= pool[c]
                if r < 0:
                    break
            else:
                c = [x for x in elig if pool[x] > 0][-1]
        else:
            mult = self.mult
            w = [pool[x] * mult[x] for x in elig]
            r = rnd() * sum(w)
            for k, wk in enumerate(w):
                r -= wk
                if r < 0:
                    c = elig[k]
                    break
            else:
                c = elig[max(k for k, wk in enumerate(w) if wk > 0)]
        pool[c] -= 1
        ts[t] -= 1
        return c

    def _release(self, old: list[int | None]) -> None:
        pool, ts, tier, el = self.pool, self.tier_stock, self.cp.tier, self.is_elig
        for c in old:
            if c is not None:
                pool[c] += 1
                if el[c]:
                    ts[tier[c] - 1] += 1

    def generate_shop(self, paid: bool) -> None:
        """Refresh: release unbought offers, then draw a new shop at the current level."""
        cp = self.cp
        self.locked = False  # any refresh replaces a locked shop
        if paid and self.gold < cp.refresh_cost:
            raise ValueError(f"cannot afford a refresh: {self.gold} gold, cost {cp.refresh_cost}")
        if paid:
            self.gold -= cp.refresh_cost
            self.spend_roll += cp.refresh_cost
            self.rolls += 1
        else:
            self.free_shops += 1
        old = self.shop
        self.shop = [None] * cp.slots
        if cp.release_then_draw:
            self._release(old)
        new = self.shop
        guaranteed = False
        if self.pending:
            if len(self.pending) > 1 and cp.simultaneous is None:
                raise UnresolvedRule(
                    "simultaneous_guarantees",
                    "two unlocks are waiting for the same roll ("
                    + ", ".join(cp.ids[c] for c in self.pending)
                    + "). Riot does not document their order or slots. Set assumptions.simultaneous_guarantees "
                    "to 'one_per_roll_in_listed_order' to run an assumption-based result.",
                )
            g = self.pending[0]
            if self.pool[g] > 0:
                self._take(g)
                new[-1] = g
                guaranteed = True
                self.pending.pop(0)
                self.events.append((self.phase, "guarantee", cp.ids[g]))
            elif cp.sold_out is None:
                raise UnresolvedRule(
                    "sold_out_guarantee",
                    f"{cp.ids[g]} unlocked but every copy is held, so its guaranteed offer has no stock. Riot does "
                    "not document this case. Set assumptions.sold_out_guarantee to 'drop' or 'keep_pending'.",
                )
            elif cp.sold_out == "drop":
                self.pending.pop(0)
                self.events.append((self.phase, "guarantee_dropped", cp.ids[g]))
        last = cp.slots - 1 if guaranteed else cp.slots
        rnd = self._rnd
        if rnd is not None:
            draw = self._draw_slot_fast
            # No tier can run out before the final draw. Reuse the ordinary
            # level odds for the whole shop instead of rebuilding each row.
            stocked_tiers = cp.tier_by_percentile[self.level] if min(self.tier_stock) >= last else None
            for i in range(last):
                new[i] = draw(rnd, stocked_tiers)
        else:
            for i in range(last):
                new[i] = self._draw_slot()
        if not cp.release_then_draw:
            self._release(old)
        self.shops_by_level[self.level] = self.shops_by_level.get(self.level, 0) + 1
        self._after_shop()

    def _after_shop(self) -> None:
        t = self.cp.target
        k = 0
        for c in self.shop:
            if c == t:
                k += 1
        if k:
            self.seen_offers += k
            self.try_buy_target()
            if self.target_visible_unbought():
                self.unbuyable += 1

    def observe_current_shop(self) -> None:
        """Count and act on the scenario's existing shop (it was generated before the scenario starts)."""
        self._after_shop()

    # ---- purchases -----------------------------------------------------
    def can_buy_slot(self, i: int, floor: int = 0) -> bool:
        c = self.shop[i]
        if c is None:
            return False
        if self.gold - self.cp.price[c] < floor:
            return False
        return H.can_place(self.units, self.bench_free, c, self.cp.combine_free)

    def buy_slot(self, i: int, floor: int = 0) -> bool:
        """Transfer the reserved offer in slot ``i`` to holdings, paying its purchase price."""
        if not self.can_buy_slot(i, floor):
            return False
        cp = self.cp
        c = self.shop[i]
        self.shop[i] = None  # the reserved copy leaves the shop exactly once
        self.gold -= cp.price[c]
        self.spend_units += cp.price[c]
        self.bench_free = H.add_copy(self.units, self.bench_free, c)
        if c == cp.target:
            self.owned += 1
            if self.owned >= cp.goal and self.hit_phase < 0:
                self.hit_phase = self.phase
        if c in self.unlocked:
            self._update_owned_weight(c)
        return True

    def _update_owned_weight(self, c: int) -> None:
        """A purchase resets pass decay. Competition depends on current ownership."""
        cp = self.cp
        copies = self.owned if c == cp.target else H.copies_of(self.units, c)
        weight = cp.floor_mult if copies == 0 and cp.pass_decay == "floor" else 1
        if (cp.competition_mult is not None and cp.tier[c] >= 4
                and copies >= cp.competition_min_held and self.unlockers[c] < cp.competition_threshold):
            weight *= cp.competition_mult
        if self.mult[c] != weight:
            self._set_mult(c, weight)

    def try_buy_target(self) -> None:
        cp = self.cp
        for i in range(cp.slots):
            if self.owned >= cp.goal:
                return
            if self.shop[i] == cp.target:
                self.buy_slot(i, cp.purchase_floor)

    def target_visible_unbought(self) -> bool:
        return self.owned < self.cp.goal and self.cp.target in self.shop

    def sell_unit(self, unit_pos: int) -> int:
        """Sell a held unit: all its underlying copies return to the pool. Returns the refund."""
        champ, star, loc, _items = self.units.pop(unit_pos)
        copies = 3 ** (star - 1)
        self._give(champ, copies)
        if loc == "bench":
            self.bench_free += 1
        refund = self.cp.price[champ] * copies  # assumption: see rule sell_refund_per_copy
        self.gold += refund
        if champ == self.cp.target:
            self.owned -= copies
        if champ in self.unlocked:
            self._update_owned_weight(champ)
        return refund

    # ---- XP ------------------------------------------------------------
    def add_xp(self, amount: int) -> None:
        cp = self.cp
        self.xp += amount
        while self.xp > 0 and self.level < cp.max_level:
            need = cp.xp_next.get(self.level)
            if need is None:
                raise UnresolvedRule(
                    "xp_to_next_level",
                    f"XP needed to leave level {self.level} is not in the ruleset. Add "
                    f"mechanics_overrides.xp_to_next_level.{self.level} to the scenario.",
                )
            if self.xp < need:
                break
            self.xp -= need
            self.level += 1
            self.events.append((self.phase, "level_up", self.level))

    def buy_xp(self) -> bool:
        """One XP purchase. Never touches the shop: an existing shop keeps the level it was drawn at."""
        cp = self.cp
        if self.level >= cp.max_level or self.gold - cp.xp_cost < cp.reserve:
            return False
        self.gold -= cp.xp_cost
        self.spend_xp += cp.xp_cost
        self.add_xp(cp.xp_amount)
        return True

    # ---- policy --------------------------------------------------------
    def roll(self, max_rolls: int | None = None) -> int:
        """Roll until the goal is met, the reserve would be broken, or ``max_rolls``."""
        cp = self.cp
        if cp.refresh_cost == 0 and max_rolls is None:
            raise ValueError("zero-cost rolls require a finite max_rolls")
        n = 0
        while self.owned < cp.goal:
            if max_rolls is not None and n >= max_rolls:
                break
            if self.gold - cp.refresh_cost < cp.reserve:
                break
            if cp.stop_when_unbuyable and self.target_visible_unbought():
                break
            self.generate_shop(paid=True)
            n += 1
        return n

    def _income(self, ph: CompiledPhase) -> int:
        e = self.cp.economy
        if e.get("model") == "base_plus_interest":
            return e["base"] + min(self.gold // e["interest_per_gold"], e["interest_cap"]) + e["streak_bonus"]
        return ph.income

    def combat(self, next_phase: CompiledPhase) -> None:
        """Participation only. No combat outcome is simulated; post-combat unlocks are checked."""
        self.events.append((self.phase, "combat", None))
        for q in self.cp.quests:
            if q.champion in self.unlocked or q.champion in self.quest_fired:
                continue
            if self.level < q.required_level:
                continue
            if q.condition(self.units, q.subject, q.field_in_combat):
                self.quest_fired.add(q.champion)
                self.unlock(q.champion, guarantee=True)
        for c in next_phase.resolved_unlocks:
            if c not in self.unlocked:
                self.unlock(c, guarantee=True)

    def round_start(self, ph: CompiledPhase) -> None:
        for step in self.cp.round_start_order:
            if step == "opponent_purchases":
                for c, k in ph.opponent_purchases:
                    k = min(k, self.pool[c])
                    if k:
                        self._take(c, k)
                        self.external[c] += k
            elif step == "income":
                self.gold += self._income(ph)
            elif step == "auto_xp":
                if ph.auto_xp:
                    self.add_xp(ph.auto_xp)
            elif step == "free_shop":
                if ph.free_shop:
                    if self.locked:
                        self.locked = False
                        self.events.append((self.phase, "lock_kept_shop", None))
                    else:
                        self.generate_shop(paid=False)
        self.try_buy_target()

    def run(self) -> TrialOutcome:
        cp = self.cp
        if cp.generate_shop_at_start:
            self.generate_shop(paid=False)
        else:
            self.observe_current_shop()
        for i, ph in enumerate(cp.phases):
            if i > 0:
                self.combat(ph)
                self.phase = i
                self.round_start(ph)
            for step in cp.plan.get(i, ()):
                self.try_buy_target()
                if step.do == "roll":
                    self.roll(step.max_rolls)
                elif step.do == "buy_xp":
                    for _ in range(step.times or 1):
                        if not self.buy_xp():
                            self.xp_plan_failed = True
                            break
                elif step.do == "buy_xp_to_level":
                    while self.level < step.level:
                        if not self.buy_xp():
                            self.xp_plan_failed = True
                            break
            if cp.lock_when_unbuyable and self.target_visible_unbought():
                self.locked = True
        return self.outcome()

    def outcome(self) -> TrialOutcome:
        cp = self.cp
        return TrialOutcome(
            bought=self.owned >= cp.goal,
            seen_enough=self.seen_offers >= cp.need,
            seen_offers=self.seen_offers,
            end_gold=self.gold,
            spend_roll=self.spend_roll,
            spend_xp=self.spend_xp,
            spend_units=self.spend_units,
            rolls=self.rolls,
            end_level=self.level,
            xp_plan_failed=self.xp_plan_failed,
            unbuyable_sightings=self.unbuyable,
            hit_phase=self.hit_phase,
        )


def run_trial(cp: CompiledBranch, chooser) -> TrialOutcome:
    return Session(cp, chooser).run()
