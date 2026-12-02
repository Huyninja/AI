"""Scripted opponent policies: configurable seats built from a few reusable strategies.

A policy is a pure function of one player observation. It reads only these keys::

    stage, phase, gold, level, hp, board, bench, shop_slots, legal_actions

and returns one action dict taken from ``legal_actions`` (the same object, unmodified). No randomness and
no hidden state: the same observation always gives the same action.

Each decision walks the seat's rules in a fixed order and takes the first that applies:

1. ``continue`` at a round-boundary checkpoint (it is then the only legal action);
2. **buy**: a listed, buyable offer the seat wants (a target, a copy that combines, or a pair it collects),
   if gold after the purchase stays at or above ``buy_floor``; if a wanted, affordable offer does not fit
   on the bench, **sell** a *spare* bench unit first (a 1-star with no other copy held, not a target);
2b. **field** (only when ``field`` actions are listed): put a bench unit on an empty board hex, or swap it for
   a lower-star unit on that hex (the higher star level is fielded);
3. **level**: ``buy_xp`` while the level is below the seat's plan for this stage and gold after the
   purchase stays at or above ``xp_floor``;
4. **lock**: when a wanted offer is visible but unaffordable, lock once (only if ``lock`` is listed);
5. **roll**: ``refresh`` in the seat's roll stages while gold after the refresh stays at or above ``roll_floor``;
6. ``hold``.

Planning always ends: every buy, XP purchase and refresh costs at least 1 gold, so gold strictly falls; a
lock is chosen only while ``lock`` (not ``unlock``) is listed, so it cannot repeat without a paid action in
between; a field action fills an empty hex or raises the fielded star total, both bounded; a sale removes a spare unit, purchases never create one (a target is never spare and a collected
pair leaves two copies), so sales are bounded by the spare units held at the start; and ``hold`` is always
the fallback. Lobby and pool integration (seating these policies against
each other in one shared pool) is the next batch; here they act on single-player observations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

OBSERVATION_KEYS = ("stage", "phase", "gold", "level", "hp", "board", "bench", "shop_slots", "legal_actions")
REFRESH_COST_HINT = 2  # used only to keep a floor; legality always comes from legal_actions
XP_COST_HINT = 4


class PolicyError(ValueError):
    pass


def stage_key(stage: str) -> tuple[int, int]:
    a, b = str(stage).split("-")
    return int(a), int(b)


def _stage_at_least(stage: str, start: str | None) -> bool:
    return start is None or stage_key(stage) >= stage_key(start)


@dataclass(frozen=True)
class SeatConfig:
    """One seat. Strategies are the presets below; every field can be set directly."""

    name: str
    strategy: str
    description: str = ""
    # buying
    targets: tuple[str, ...] = ()          # champions bought whenever offered and affordable
    collect_pairs: bool = True             # buy a champion already held as a 1-star (towards a 2-star)
    max_collect_price: int = 5             # pair collection only for offers at or below this price
    buy_floor: int = 0                     # gold must stay >= this after a purchase (targets and combines)
    collect_floor: int = 0                 # same, for pair collection
    # levelling: (from_stage, level) steps; the last step reached applies
    level_plan: tuple[tuple[str, int], ...] = ()
    xp_floor: int = 0
    # rolling
    roll_from: str | None = None           # first stage that rolls (None: never roll)
    roll_until: str | None = None          # last stage that rolls (None: no end)
    roll_floor: int = 50
    stop_rolling_when_targets_complete: bool = True
    # locking
    lock_unaffordable_targets: bool = False
    # selling
    sell_to_make_room: bool = True         # sell a spare bench unit when a wanted offer does not fit

    def level_target(self, stage: str) -> int:
        want = 0
        for start, lv in self.level_plan:
            if _stage_at_least(stage, start):
                want = max(want, lv)
        return want

    def rolls_in(self, stage: str) -> bool:
        if self.roll_from is None or not _stage_at_least(stage, self.roll_from):
            return False
        return self.roll_until is None or stage_key(stage) <= stage_key(self.roll_until)


# ---------------------------------------------------------------------------
# Reusable strategies (presets) and the seven seats
# ---------------------------------------------------------------------------

def econ(name: str, *, interest_floor: int = 50, **kw: Any) -> SeatConfig:
    """Keep the interest cap: spend only gold above ``interest_floor``; level and collect pairs with the excess."""
    base = dict(strategy="econ", buy_floor=interest_floor, collect_floor=interest_floor, xp_floor=interest_floor,
                level_plan=(("2-1", 9),), roll_from=None)
    base.update(kw)
    return SeatConfig(name=name, **base)


def tempo_level(name: str, *, level_plan: tuple[tuple[str, int], ...], roll_from: str, roll_floor: int,
                **kw: Any) -> SeatConfig:
    """Level on a stage schedule, then roll down to ``roll_floor`` from ``roll_from``."""
    base = dict(strategy="tempo_level", level_plan=level_plan, xp_floor=0, roll_from=roll_from,
                roll_floor=roll_floor, collect_floor=0)
    base.update(kw)
    return SeatConfig(name=name, **base)


def reroll(name: str, *, roll_floor: int, max_collect_price: int, level_cap: int, **kw: Any) -> SeatConfig:
    """Stay low and slow-roll every stage above ``roll_floor`` for cheap pairs and targets."""
    base = dict(strategy="reroll", roll_from="2-1", roll_floor=roll_floor, max_collect_price=max_collect_price,
                level_plan=(("2-1", level_cap),), xp_floor=roll_floor, collect_floor=0,
                stop_rolling_when_targets_complete=False)
    base.update(kw)
    return SeatConfig(name=name, **base)


def all_in(name: str, *, stage: str, **kw: Any) -> SeatConfig:
    """Save until ``stage``, then roll to 0 in that stage only."""
    base = dict(strategy="all_in", roll_from=stage, roll_until=stage, roll_floor=0, buy_floor=0, collect_floor=0,
                level_plan=(("4-1", 8),), xp_floor=30, stop_rolling_when_targets_complete=False)
    base.update(kw)
    return SeatConfig(name=name, **base)


SEATS: dict[str, SeatConfig] = {s.name: s for s in (
    econ("seat1_econ_cap", description="Holds 50 gold; levels and collects pairs only with the excess."),
    tempo_level("seat2_fast8", level_plan=(("3-2", 7), ("4-1", 8)), roll_from="4-2", roll_floor=20,
                description="Level 7 at 3-2 and 8 at 4-1, then roll to 20 gold from 4-2."),
    reroll("seat3_cheap_reroll", roll_floor=30, max_collect_price=2, level_cap=6,
           description="Level 6 at most; slow-roll above 30 gold every stage for 1- and 2-cost pairs."),
    reroll("seat4_slow_roll_50", roll_floor=50, max_collect_price=5, level_cap=8,
           description="Level 8 at most; roll only gold above 50 every stage."),
    all_in("seat5_all_in_4_5", stage="4-5", description="Save to 4-5, then roll to 0 at 4-5 only."),
    tempo_level("seat6_ahri_contest", level_plan=(("4-1", 8),), roll_from="4-5", roll_until="4-5", roll_floor=10,
                targets=("DA_19_Ahri",), lock_unaffordable_targets=True, collect_pairs=False,
                description="Plays Ahri: rolls to 10 at 4-5 for her, locks a shop showing an unaffordable Ahri."),
    tempo_level("seat7_level9_greedy", level_plan=(("4-1", 8), ("4-5", 9)), roll_from=None, roll_floor=0,
                collect_floor=20, description="Buys XP to 8 at 4-1 and 9 at 4-5; never rolls; collects pairs above 20 gold."),
)}


# ---------------------------------------------------------------------------
# The policy
# ---------------------------------------------------------------------------

def _copies(units: list[Mapping[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for u in units:
        out[u["champion"]] = out.get(u["champion"], 0) + 3 ** (int(u["star"]) - 1)
    return out


def _one_stars(units: list[Mapping[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for u in units:
        if int(u["star"]) == 1:
            out[u["champion"]] = out.get(u["champion"], 0) + 1
    return out


def _find(legal: list[dict[str, Any]], **want: Any) -> dict[str, Any] | None:
    for a in legal:
        if all(a.get(k) == v for k, v in want.items()):
            return a
    return None


class ScriptedPolicy:
    """Callable: ``policy(observation) -> action``. Stateless; reads only OBSERVATION_KEYS."""

    def __init__(self, config: SeatConfig):
        self.config = config

    @property
    def name(self) -> str:
        return self.config.name

    def __repr__(self) -> str:
        return f"ScriptedPolicy({self.config.name!r}, strategy={self.config.strategy!r})"

    def wanted(self, offer: Mapping[str, Any], units: list[Mapping[str, Any]]) -> str | None:
        """Why this seat wants an offer: 'target', 'combine', 'pair', or None."""
        c = self.config
        champ = offer.get("champion")
        if champ is None:
            return None
        if champ in c.targets:
            return "target"
        if offer.get("combines_on_buy"):
            return "combine"
        if c.collect_pairs and _one_stars(units).get(champ, 0) >= 1 and int(offer.get("price", 99)) <= c.max_collect_price:
            return "pair"
        return None

    def targets_complete(self, units: list[Mapping[str, Any]]) -> bool:
        have = _copies(units)
        return bool(self.config.targets) and all(have.get(t, 0) >= 3 for t in self.config.targets)

    def spare(self, unit: Mapping[str, Any], units: list[Mapping[str, Any]]) -> bool:
        return (int(unit["star"]) == 1 and unit["champion"] not in self.config.targets
                and _copies(units).get(unit["champion"], 0) == 1)

    def __call__(self, obs: Mapping[str, Any]) -> dict[str, Any]:
        o = {k: obs[k] for k in OBSERVATION_KEYS}  # KeyError if the contract is not met; nothing else is read
        legal = o["legal_actions"]
        if not legal:
            raise PolicyError(f"{self.name}: no legal action (the episode has ended)")
        c = self.config
        gold, stage = int(o["gold"]), str(o["stage"])
        units = list(o["board"]) + list(o["bench"])

        if o["phase"] != "planning" or (len(legal) == 1 and legal[0]["type"] == "continue"):
            a = _find(legal, type="continue") or _find(legal, type="hold")
            if a is None:
                raise PolicyError(f"{self.name}: no continue or hold in {legal}")
            return a

        # 2. buy: targets and combines first, then pairs; leftmost slot first within a reason
        offers = [s for s in o["shop_slots"] if s.get("champion") is not None]
        for reason in ("target", "combine", "pair"):
            floor = c.collect_floor if reason == "pair" else c.buy_floor
            for s in offers:
                if self.wanted(s, units) != reason or (reason == "target" and self.targets_complete(units)):
                    continue
                a = _find(legal, type="buy", slot=s["slot"])
                if a is not None and gold - int(s["price"]) >= floor:
                    return a
                if (a is None and c.sell_to_make_room and s.get("affordable") and not s.get("fits", True)
                        and gold - int(s["price"]) >= floor):
                    bench = list(o["bench"])
                    for k, u in enumerate(bench):
                        if u["champion"] != s["champion"] and self.spare(u, units):
                            sell = _find(legal, type="sell", location="bench", index=k)
                            if sell is not None:
                                return sell

        # 2b. field: fill an empty hex first, then upgrade a hex to a higher star (never benches a unit on its own)
        fields = [a for a in legal if a["type"] == "field"]
        empty = [a for a in fields if a.get("replaces") is None]
        if empty:
            return max(empty, key=lambda a: (int(a["star"]), -int(a["index"])))
        better = [a for a in fields if int(a["star"]) > int(a["replaces"]["star"])]
        if better:
            return max(better, key=lambda a: (int(a["star"]), -int(a["index"])))

        # 3. level
        if int(o["level"]) < c.level_target(stage) and gold - XP_COST_HINT >= c.xp_floor:
            a = _find(legal, type="buy_xp")
            if a is not None:
                return a

        # 4. lock a shop showing a wanted target the seat cannot afford yet
        if c.lock_unaffordable_targets and not self.targets_complete(units):
            if any(self.wanted(s, units) == "target" and not s.get("affordable", False) for s in offers):
                a = _find(legal, type="lock")
                if a is not None:
                    return a
                return _find(legal, type="hold") or legal[0]

        # 5. roll
        done = c.stop_rolling_when_targets_complete and self.targets_complete(units)
        if c.rolls_in(stage) and not done and gold - REFRESH_COST_HINT >= c.roll_floor:
            a = _find(legal, type="refresh")
            if a is not None:
                return a

        # 6. hold
        a = _find(legal, type="hold")
        if a is None:
            raise PolicyError(f"{self.name}: hold is not listed in {legal}")
        return a


def make_policy(seat: str | SeatConfig) -> Callable[[Mapping[str, Any]], dict[str, Any]]:
    cfg = SEATS[seat] if isinstance(seat, str) else seat
    return ScriptedPolicy(cfg)


def seat_policies() -> dict[str, ScriptedPolicy]:
    return {name: ScriptedPolicy(cfg) for name, cfg in SEATS.items()}
