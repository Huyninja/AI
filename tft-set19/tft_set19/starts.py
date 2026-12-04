"""Seeded starting positions at 4-5 for the stage-5 calendar lobby, and a portable two-split corpus.

A *start* is a complete eight-seat lobby fixture (``tft-set19-lobby/1``, calendar mode, fielded combat) that
the existing ``load_lobby`` accepts unchanged. The generator builds one from a small, explicit settings
record and a **start seed**. The start seed drives only the construction of the opening state and the
scenario-fed round inputs. Gameplay randomness (shop refreshes, free shops, pairings, combat) comes from
the separate gameplay seed passed to ``Lobby(spec, seed)``. Every opening shop, including the seven
opponents' shops, is fixed in the fixture, so a lobby's opening state does not depend on the gameplay seed.

Four axes describe a start:

* **situation**, the decision the coach faces at 4-5:
  * ``finish-pair``: the third copy is in the opening shop.
  * ``roll-for-copy``: a pair with no copy offered and gold to roll.
  * ``save-threshold``: gold just under an interest step and/or XP one purchase from a level.
  * ``keep-or-pivot``: a fielded carry plus a different supported carry on the bench or in an affordable
    opening shop, with a legal path to field it.
* **carry**: the coach's fielded carry. One of the three roster carries (Ahri, Karthus, Neeko), always
  with a Taric frontline.
* **economy**: bands of HP, gold, level and streak (``low-hp``, ``mid``, ``healthy``).
* **pressure**: how the seven opponents use the shared pool.
  * ``contest``: two opponents hold copies of the coach's carry and buy more.
  * ``passive``: opponents hold the carry as a 2-star and never buy it.
  * ``alt-pressure``: two opponents contest the alternative carry.

The seven opponents use the existing scripted policies in ``opponent_policies.SEATS`` only. A policy
contests a carry through the holdings it starts with: a pair-collecting policy that holds a one-star copy
buys more copies. No new policy is added.

Copy accounting follows the lobby's rules:
* every star level counts as ``3 ** (star - 1)`` copies;
* every fixed opening offer reserves one copy;
* the generator never reserves more than the bag holds.

Bench capacity is the ruleset's ``bench_capacity`` (9), so ``bench_free_slots`` is always the capacity
minus the bench units. Boards hold only roster units on their roster hexes (one frontline, one carry, no
K/DA 3-star).

``state_hash`` is a deterministic digest of every game-relevant starting input:
* seats, holdings and shops;
* policies;
* effective PvE and selection outcomes;
* the calendar;
* settlement rules;
* the shop ruleset;
* the base scenario's mechanics.

Names, labels, descriptions, provenance wording, assumptions, generator metadata, file names and
formatting are left out. ``research/TRAINING_STARTS.md`` documents the normalization.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import random
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from .lobby import COMBAT_ROSTER, KDA, Lobby, LobbyError, LobbySpec, item_profile, load_lobby, norm_result
from .lobby import ROOT
from .lobby import SCHEMA as LOBBY_SCHEMA
from .opponent_policies import SEATS, SeatConfig, make_policy
from .ruleset import load_ruleset

GENERATOR = "tft_set19.starts"
GENERATOR_VERSION = "1.0.0"
MANIFEST_SCHEMA = "tft-coach-starts/v1"
STATE_SCHEMA = "tft-coach-state/v1"
SPLITS = ("development", "heldout")
ID_PREFIX = {"development": "dev", "heldout": "heldout"}
CORPUS_SEED = 2026
FROZEN = ROOT / "starts" / "frozen_v1.json"
EXAMPLES = ROOT / "starts" / "examples"
MAX_ATTEMPTS = 25

TARIC = "DA_Taric19"
CARRIES = {"ahri": "DA_19_Ahri", "karthus": "DA_Karthus19", "neeko": "DA_Neeko19"}
CARRY_NAME = {v: k for k, v in CARRIES.items()}
SITUATIONS = ("finish-pair", "roll-for-copy", "save-threshold", "keep-or-pivot")
ECONOMIES: dict[str, dict[str, Any]] = {
    "low-hp": {"hp": (8, 22), "gold": (14, 34), "levels": (7, 8), "streak": ("loss", 1, 4)},
    "mid": {"hp": (28, 50), "gold": (24, 48), "levels": (7, 8), "streak": (None, 1, 3)},
    "healthy": {"hp": (52, 80), "gold": (40, 72), "levels": (8, 9), "streak": ("win", 1, 4)},
}
PRESSURES = ("contest", "passive", "alt-pressure")
# (economy, carry, pressure) combinations that appear only in the held-out split.
HELDOUT_ONLY = (("healthy", "neeko", "contest"), ("low-hp", "karthus", "alt-pressure"))
ROUND_INPUT_SCHEMES = ("gold-loot", "champion-loot", "item-loot")
ITEMS = ("B.F. Sword", "Recurve Bow", "Needlessly Large Rod", "Tear of the Goddess", "Chain Vest",
         "Negatron Cloak", "Giant's Belt", "Sparring Gloves")

# Opponent policies (all from opponent_policies.SEATS). Contesters buy a carry they hold as a one-star.
CONTEST_POLICIES = ("seat2_fast8", "seat5_all_in_4_5")       # roll at 4-5 (all-in) or from 4-2 (fast 8)
COLLECT_POLICIES = ("seat4_slow_roll_50", "seat3_cheap_reroll")  # collect pairs while slow-rolling
HOLD_POLICIES = ("seat1_econ_cap", "seat7_level9_greedy")
FILLER_POLICIES = ("seat1_econ_cap", "seat2_fast8", "seat3_cheap_reroll", "seat4_slow_roll_50",
                   "seat5_all_in_4_5", "seat7_level9_greedy")
POLICY_LEVELS = {"seat3_cheap_reroll": (6, 6), "seat7_level9_greedy": (8, 8), "seat1_econ_cap": (7, 9)}

# Support files copied byte-for-byte into every corpus; fixtures reference them relative to their own folder.
SUPPORT_FILES = (
    "scenarios/ahri_third_copy_roll_vs_hold.json",
    "rulesets/set19_patch19_1.json",
    "rulesets/episode_rules_19_1.json",
    "calendars/set19_4-5_to_6-1.json",
    "research/riot-16.23.1/tft-champion.json",
    "research/riot-16.23.1/tft-unlockable.json",
    "research/riot-16.23.1/tft-shop-drop-rates-data.json",
)
SUPPORT_REFS = {
    "base_scenario": "scenarios/ahri_third_copy_roll_vs_hold.json",
    "settlement_rules": "rulesets/episode_rules_19_1.json",
    "calendar": "calendars/set19_4-5_to_6-1.json",
}
DESCRIPTIVE_KEYS = {"name", "description", "note", "notes", "label", "source", "provenance", "assumptions",
                    "checked_on", "url"}


class StartError(ValueError):
    """An infeasible or malformed start request. The message says what to change."""


def _seed_int(material: str) -> int:
    return int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big")


def _canon(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


_RS = None


def ruleset():
    global _RS
    if _RS is None:
        _RS = load_ruleset()
    return _RS


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StartSettings:
    """Everything the generator needs. ``None`` fields are drawn from the start seed within the bands."""

    situation: str
    carry: str
    economy: str
    pressure: str
    start_seed: int
    alternative: str | None = None      # the other supported carry (pivot target, or the alt-pressure target)
    round_inputs: str | None = None     # one of ROUND_INPUT_SCHEMES
    hp: int | None = None
    gold: int | None = None
    level: int | None = None
    xp: int | None = None
    bench_units: int | None = None      # non-roster units on the coach's bench (sets its free slots)
    contest_copies: int | None = None   # copies of the pressured carry held by the contesting opponents

    def to_json(self) -> dict[str, Any]:
        return {k: v for k, v in dataclasses.asdict(self).items()}

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> "StartSettings":
        return cls(**{f.name: d.get(f.name) for f in dataclasses.fields(cls)})

    def check(self) -> None:
        for name, value, allowed in (("situation", self.situation, SITUATIONS), ("carry", self.carry, tuple(CARRIES)),
                                     ("economy", self.economy, tuple(ECONOMIES)), ("pressure", self.pressure, PRESSURES)):
            if value not in allowed:
                raise StartError(f"{name} must be one of {', '.join(allowed)}; got {value!r}")
        if self.alternative is not None and (self.alternative not in CARRIES or self.alternative == self.carry):
            others = [c for c in CARRIES if c != self.carry]
            raise StartError(f"alternative must be a different roster carry ({' or '.join(others)}); got {self.alternative!r}")
        if self.round_inputs is not None and self.round_inputs not in ROUND_INPUT_SCHEMES:
            raise StartError(f"round_inputs must be one of {', '.join(ROUND_INPUT_SCHEMES)}; got {self.round_inputs!r}")
        rs = ruleset()
        if self.level is not None and not 2 <= self.level <= rs.max_level:
            raise StartError(f"level must be 2-{rs.max_level} (the board holds a frontline and a carry); got {self.level}")
        if self.xp is not None:
            lv = self.level
            if lv is None:
                raise StartError("xp needs an explicit level (the XP bar depends on it)")
            nxt = rs.xp_to_next(lv)
            if nxt is None and self.xp:
                raise StartError(f"level {lv} has no XP bar; use xp 0")
            if self.xp < 0 or (nxt is not None and self.xp >= nxt):
                raise StartError(f"xp must be 0-{(nxt or 1) - 1} at level {lv}; got {self.xp}")
        if self.hp is not None and self.hp < 1:
            raise StartError(f"hp must be at least 1 (a seat at 0 HP is already eliminated); got {self.hp}")
        if self.gold is not None and self.gold < 0:
            raise StartError(f"gold must be non-negative; got {self.gold}")
        if self.contest_copies is not None and not 0 <= self.contest_copies <= 4:
            raise StartError(f"contest_copies must be 0-4 (a contester's pair plus a collector's pair); got {self.contest_copies}")


# ---------------------------------------------------------------------------
# Copy stock while constructing a start
# ---------------------------------------------------------------------------

class _Stock:
    """Copies left in the bag while the generator places holdings and fixed offers."""

    def __init__(self):
        rs = ruleset()
        self.rs = rs
        self.left = {c: rs.bag_size(c) for t in range(1, 6) for c in rs.natural_ids(t)}

    def take(self, cid: str, n: int, why: str) -> None:
        if cid not in self.left:
            raise StartError(f"{why}: {cid} is not a shop champion in this ruleset")
        if self.left[cid] < n:
            bag = self.rs.bag_size(cid)
            raise StartError(f"{why}: {cid} has {bag} copies in the bag, {bag - self.left[cid]} already placed, "
                             f"so {n} more do not fit. Lower the copies requested for {cid}.")
        self.left[cid] -= n

    def draw(self, rng: random.Random, level: int, exclude: Iterable[str] = (), why: str = "offer") -> str:
        """One offer: tier by the 19.1 level odds, champion in proportion to copies left (constructed)."""
        ex = set(exclude)
        odds = self.rs.shop_odds[level]
        tiers = [t for t in range(1, 6) if odds[t - 1] > 0 and any(self.left[c] > 0 for c in self.rs.natural_ids(t) if c not in ex)]
        if not tiers:
            raise StartError(f"{why}: no copies left to offer at level {level}")
        t = rng.choices(tiers, weights=[odds[t - 1] for t in tiers])[0]
        cands = [c for c in self.rs.natural_ids(t) if c not in ex and self.left[c] > 0]
        c = rng.choices(cands, weights=[self.left[c] for c in cands])[0]
        self.take(c, 1, why)
        return c


def _unit(cid: str, star: int, location: str, count: int = 1) -> dict[str, Any]:
    return {"champion": cid, "star": star, "count": count, "location": location}


def _copies(holdings: list[dict[str, Any]], cid: str | None = None) -> int:
    return sum(int(h.get("count", 1)) * 3 ** (int(h["star"]) - 1) for h in holdings if cid is None or h["champion"] == cid)


def _bench_units(holdings: list[dict[str, Any]]) -> int:
    return sum(int(h.get("count", 1)) for h in holdings if h["location"] == "bench")


def _take_holdings(stock: _Stock, holdings: list[dict[str, Any]], who: str) -> None:
    for h in holdings:
        stock.take(h["champion"], int(h.get("count", 1)) * 3 ** (int(h["star"]) - 1), f"{who} holds {h['champion']}")


ROSTER = set(COMBAT_ROSTER)


def _streak(rng: random.Random, kind: str | None, lo: int, hi: int) -> dict[str, Any]:
    return {"type": kind or rng.choice(["win", "loss"]), "length": rng.randint(lo, hi)}


# ---------------------------------------------------------------------------
# Generating one start
# ---------------------------------------------------------------------------

def _coach_seat(st: StartSettings, alt: str, rng: random.Random, stock: _Stock) -> tuple[dict[str, Any], dict[str, Any]]:
    rs = ruleset()
    eco = ECONOMIES[st.economy]
    X, B = CARRIES[st.carry], CARRIES[alt]
    price = {c: rs.champions[c].price for c in (X, B)}
    refresh, xp_cost, xp_amount = rs.value("refresh_cost"), rs.value("xp_purchase_cost"), rs.value("xp_purchase_amount")
    detail: dict[str, Any] = {}

    level = st.level if st.level is not None else rng.choice(eco["levels"])
    nxt = rs.xp_to_next(level)
    variant = None
    if st.situation == "save-threshold":
        variant = rng.choice(["interest", "level", "both"])
        if nxt is None and variant != "interest":
            variant = "interest"
        detail["threshold"] = variant
    if st.xp is not None:
        xp = st.xp
    elif nxt is None:
        xp = 0
    elif variant in ("level", "both"):
        xp = nxt - rng.choice([k for k in (1, 2, 4) if k <= xp_amount and nxt - k >= 0])
    else:
        xp = rng.randrange(0, max(1, nxt - xp_amount))  # at least one purchase short, so XP is not the hinge
    hp = st.hp if st.hp is not None else rng.randint(*eco["hp"])
    lo, hi = eco["gold"]
    if st.gold is not None:
        gold = st.gold
    elif variant in ("interest", "both"):
        steps = [m for m in range(1, 5) if lo <= 10 * m + 9 and 10 * m + 6 <= hi + 9] or [1]
        gold = 10 * rng.choice(steps) + rng.randint(6, 9)
    else:
        gold = rng.randint(lo, hi)
        if st.situation == "save-threshold" and gold < 50 and gold % 10 >= 6:
            gold -= 4  # keep the level variant separate from the interest step
    kind, slo, shi = eco["streak"]
    streak = _streak(rng, kind, slo, shi)

    # Board: Taric frontline + the fielded carry. Bench: the decision's units, then non-roster filler units.
    taric_star = rng.choice([1, 1, 2])
    holdings = [_unit(TARIC, taric_star, "board")]
    shop_needs: list[str] = []
    shop_exclude = {X}
    if st.situation == "keep-or-pivot":
        a_star = rng.choice([1, 1, 2])
        holdings.append(_unit(X, a_star, "board"))
        how = "bench-two-star" if a_star == 2 else rng.choice(["bench-two-star", "pair-plus-shop", "pair-plus-shop"])
        if how == "bench-two-star":
            holdings.append(_unit(B, 2, "bench"))
        else:
            holdings.append(_unit(B, 1, "bench", 2))
            shop_needs.append(B)
            if st.gold is None:
                gold = max(gold, price[B] + refresh)
        shop_exclude |= {B}
        detail["pivot"] = {"fielded": {"champion": X, "star": a_star}, "alternative": B, "how": how}
    else:
        holdings += [_unit(X, 1, "board"), _unit(X, 1, "bench")]
        if st.situation == "finish-pair":
            shop_needs.append(X)
            if st.gold is None:
                gold = max(gold, price[X])
        elif st.situation == "roll-for-copy" and st.gold is None:
            gold = max(gold, price[X] + 3 * refresh)
    roster_bench = _bench_units(holdings)
    cap = rs.value("bench_capacity")
    room = cap - roster_bench
    if st.bench_units is not None and not 0 <= st.bench_units <= room:
        raise StartError(f"bench_units must be 0-{room}: the bench holds {cap} units and the {st.situation} start "
                         f"already puts {roster_bench} roster unit(s) there; got {st.bench_units}")
    n_fill = st.bench_units if st.bench_units is not None else rng.choice([0, 1, 2, 3, 4, 5, 6, room])
    n_fill = min(n_fill, room)
    _take_holdings(stock, holdings, "the coach")
    for _ in range(n_fill):
        c = stock.draw(rng, max(level, 3), exclude=ROSTER, why="a coach bench unit")
        holdings.append(_unit(c, 1, "bench"))
    # Opening shop: the situation's required offers in random slots; the rest drawn without the carry (and pivot target).
    slots: list[str | None] = [None] * rs.value("shop_slots")
    pos = rng.sample(range(len(slots)), len(shop_needs))
    for p, c in zip(pos, shop_needs):
        stock.take(c, 1, "the coach's opening offer")
        slots[p] = c
    for k in range(len(slots)):
        if slots[k] is None:
            slots[k] = stock.draw(rng, level, exclude=shop_exclude, why="the coach's opening shop")
    if st.situation == "finish-pair" and gold < price[X]:
        raise StartError(f"finish-pair needs gold of at least {price[X]} to buy {X}; got {gold}")
    if st.situation == "roll-for-copy" and gold < refresh:
        raise StartError(f"roll-for-copy needs gold of at least {refresh} to refresh; got {gold}")
    seat = {"seat": 0, "label": f"coach: {CARRY_NAME[X]} {st.situation}", "policy": None, "hp": hp, "gold": gold,
            "level": level, "xp": xp, "streak": streak, "bench_free_slots": cap - _bench_units(holdings),
            "holdings": holdings, "shop": slots}
    return seat, detail


def _opponent_roles(st: StartSettings, alt: str, rng: random.Random) -> list[dict[str, Any]]:
    X, B = CARRIES[st.carry], CARRIES[alt]
    target = X if st.pressure == "contest" else B if st.pressure == "alt-pressure" else None
    roles: list[dict[str, Any]] = []
    if target is not None:
        n = 3 if st.contest_copies is None else st.contest_copies
        first, second = min(2, n), max(0, n - 2)
        if first:
            pol = "seat6_ahri_contest" if target == CARRIES["ahri"] else rng.choice(CONTEST_POLICIES)
            roles.append({"role": "contester", "champion": target, "one_stars": first, "policy": pol})
        if second:
            pol = rng.choice([p for p in COLLECT_POLICIES if p != "seat3_cheap_reroll" or ruleset().champions[target].price <= 2])
            roles.append({"role": "collector", "champion": target, "one_stars": second, "policy": pol})
    if st.pressure in ("passive", "alt-pressure"):
        n_hold = 1 if X == CARRIES["ahri"] else rng.choice([1, 2])
        if st.pressure == "passive" and st.contest_copies is not None:
            n_hold = st.contest_copies // 3 if st.contest_copies >= 3 else 0
        for _ in range(n_hold):
            roles.append({"role": "holder", "champion": X, "two_stars": 1, "policy": rng.choice(HOLD_POLICIES)})
    avoid_ahri = CARRIES["ahri"] in (X, B)
    fillers = [p for p in FILLER_POLICIES] + ([] if avoid_ahri else ["seat6_ahri_contest"])
    while len(roles) < 7:
        roles.append({"role": "filler", "policy": rng.choice(fillers)})
    rng.shuffle(roles)
    return roles


def _opponent_seat(i: int, role: dict[str, Any], st: StartSettings, alt: str, rng: random.Random,
                   stock: _Stock) -> dict[str, Any]:
    rs = ruleset()
    X, B = CARRIES[st.carry], CARRIES[alt]
    pol = role["policy"]
    lo, hi = POLICY_LEVELS.get(pol, (7, 8))
    level = rng.randint(lo, hi)
    nxt = rs.xp_to_next(level)
    xp = rng.randrange(0, nxt) if nxt else 0
    hp = rng.choice([rng.randint(6, 20), rng.randint(21, 45), rng.randint(46, 85)])
    gold = rng.randint(8, 70)
    streak = _streak(rng, None, 1, 4)
    taric_star = 3 if rng.random() < 0.08 else rng.choice([1, 2])
    while 3 ** (taric_star - 1) > stock.left[TARIC] and taric_star > 1:
        taric_star -= 1  # adapt to the copies left rather than reject the start
    holdings = [_unit(TARIC, taric_star, "board")]
    r = role["role"]
    if r in ("contester", "collector"):
        c = role["champion"]
        n = role["one_stars"]
        holdings.append(_unit(c, 1, "board"))
        if n > 1:
            holdings.append(_unit(c, 1, "bench", n - 1))
    elif r == "holder":
        holdings.append(_unit(role["champion"], 2, "board"))
    else:
        free = [c for c in CARRIES.values() if c not in (X, B)]
        if st.pressure == "passive":
            free = [c for c in CARRIES.values() if c != X]
        if free and rng.random() < 0.8:
            c = rng.choice(free)
            star = rng.choice([1, 2, 2])
            if 3 ** (star - 1) > stock.left[c] - 2:
                star = 1
            holdings.append(_unit(c, star, "board"))
    for _ in range(rng.choice([0, 1, 2, 3])):
        holdings.append(_unit(stock_draw_filler(rng, stock, level, f"seat {i} bench unit"), 1, "bench"))
    _take_holdings(stock, [h for h in holdings if h["location"] == "board" or h["champion"] in ROSTER], f"seat {i}")
    cap = rs.value("bench_capacity")
    return {"seat": i, "label": f"{role['role']}" + (f" {CARRY_NAME[role['champion']]}" if "champion" in role else ""),
            "policy": pol, "hp": hp, "gold": gold, "level": level, "xp": xp, "streak": streak,
            "bench_free_slots": cap - _bench_units(holdings), "holdings": holdings, "shop": None}


def stock_draw_filler(rng: random.Random, stock: _Stock, level: int, why: str) -> str:
    # drawn copies are taken by draw(); roster units are excluded so opponents never contest by accident
    return stock.draw(rng, max(level, 3), exclude=ROSTER, why=why)


def _round_inputs(scheme: str, st: StartSettings, alt: str, seats: list[dict[str, Any]], rng: random.Random) -> dict[str, Any]:
    X, B = CARRIES[st.carry], CARRIES[alt]
    rs = ruleset()
    prov = (f"constructed by {GENERATOR} {GENERATOR_VERSION}, round-input scheme {scheme!r} drawn from the start seed; "
            "no sourced Set 19 PvE loot tables or selection-round contents")
    cheap = [c for t in (1, 2, 3) for c in rs.natural_ids(t) if c not in ROSTER]

    def pve(stage: str, hp_loss: tuple[int, int]) -> dict[str, Any]:
        seats_out: dict[str, Any] = {}
        default = {"result": "win", "rewards": {"gold": {"gold-loot": 3, "champion-loot": 1, "item-loot": 0}[scheme]}}
        for s in seats:
            o: dict[str, Any] = {}
            if rng.random() < 0.2:
                o = {"result": "loss", "hp_loss": rng.randint(*hp_loss), "rewards": {}}
            elif scheme == "gold-loot":
                o = {"result": "win", "rewards": {"gold": rng.randint(1, 5)}}
            elif scheme == "champion-loot":
                pick = rng.choice([X, B, rng.choice(cheap)]) if s["seat"] == 0 else rng.choice(cheap)
                o = {"result": "win", "rewards": {"gold": rng.randint(0, 2), "champions": [pick]}}
            else:
                o = {"result": "win", "rewards": {"gold": rng.randint(0, 2), "items": [rng.choice(ITEMS)]}}
            seats_out[str(s["seat"])] = o
        return {"provenance": prov, "default": default, "seats": seats_out}

    sel: dict[str, Any] = {}
    for s in seats:
        holds = {h["champion"] for h in s["holdings"]}
        if s["seat"] == 0:
            champ = rng.choice([X, X, B, None, rng.choice(cheap)])
        elif holds & {X, B}:
            champ = rng.choice(sorted(holds & {X, B}))
        else:
            champ = rng.choice([TARIC, rng.choice(cheap), rng.choice(list(CARRIES.values()))])
        sel[str(s["seat"])] = {"champion": champ, "item": rng.choice(ITEMS)}
    return {
        "4-7": pve("4-7", (2, 6)),
        "5-4": {"provenance": prov.replace("scheme", "selection picks for scheme"), "default": {"champion": None}, "seats": sel},
        "5-7": pve("5-7", (4, 8)),
    }


ROUND_INPUT_DISTRIBUTION = {
    "pve_4_7_and_5_7": "each seat independently: loss with probability 0.2 (hp_loss uniform 2-6 at 4-7, 4-8 at 5-7, "
                       "no reward); otherwise a win with the scheme's reward",
    "gold-loot": "gold uniform 1-5",
    "champion-loot": "gold uniform 0-2 plus one champion copy from the shared pool: the coach gets its carry, the "
                     "alternative or a 1-3 cost non-roster champion with equal probability; opponents a non-roster "
                     "1-3 cost champion",
    "item-loot": "gold uniform 0-2 plus one inert component item",
    "selection_5_4": "the coach picks its carry (2/5), the alternative (1/5), nothing (1/5) or a 1-3 cost non-roster "
                     "champion (1/5); an opponent holding the coach's carry or the alternative picks one it holds; "
                     "others pick Taric, a non-roster 1-3 cost champion or a roster carry; every seat also takes an inert "
                     "component item",
}


def generate(st: StartSettings, name: str | None = None) -> dict[str, Any]:
    """Build one fixture document (support paths relative to ``<dir>/fixtures/``). Raises StartError."""
    st.check()
    rng = random.Random(_seed_int(f"tft-coach-starts|{json.dumps(st.to_json(), sort_keys=True)}"))
    alt = st.alternative or rng.choice([c for c in CARRIES if c != st.carry])
    scheme = st.round_inputs or rng.choice(ROUND_INPUT_SCHEMES)
    stock = _Stock()
    coach, detail = _coach_seat(st, alt, rng, stock)
    roles = _opponent_roles(st, alt, rng)
    seats = [coach] + [_opponent_seat(i + 1, r, st, alt, rng, stock) for i, r in enumerate(roles)]
    for s in seats[1:]:  # fixed opening shops for every opponent: reservations, drawn after all holdings
        s["shop"] = [stock.draw(rng, s["level"], why=f"seat {s['seat']}'s opening shop") for _ in range(5)]
    outcomes = _round_inputs(scheme, st, alt, seats, rng)
    support = "../support/"
    doc = {
        "schema": LOBBY_SCHEMA,
        "name": name or f"start-{st.situation}-{st.carry}-{st.economy}-{st.pressure}-{st.start_seed}",
        "description": (f"Generated 4-5 start: {st.situation} with a fielded {CARRY_NAME[CARRIES[st.carry]]} "
                        f"(alternative {alt}), {st.economy} economy, {st.pressure} pressure."),
        "base_scenario": support + SUPPORT_REFS["base_scenario"],
        "settlement_rules": support + SUPPORT_REFS["settlement_rules"],
        "calendar": support + SUPPORT_REFS["calendar"],
        "start": "4-5",
        "field_mode": "fielded",
        "timing_profile": "live",
        "coach_seat": 0,
        "seats": seats,
        "scenario_outcomes": outcomes,
        "assumptions": {
            "starting_state": f"Constructed by {GENERATOR} {GENERATOR_VERSION} from the settings in 'generator'; "
                              "not from a real game. Opening offers are drawn by tier with the 19.1 level odds and by "
                              "champion in proportion to copies left (a constructed distribution, not the engine's draw).",
            "round_inputs": "PvE and selection outcomes are scenario inputs from a constructed distribution (see "
                            "'generator.round_input_distribution'); rewarded or picked champions come from the shared pool.",
            "calendar": "support/calendars/set19_4-5_to_6-1.json (status assumption).",
            "fielding": "Only units on the board fight: one Taric frontline (row 1 col 4) and one carry among Ahri, "
                        "Karthus and Neeko (row 1 col 3); no K/DA 3-star.",
            "economy": "Settlement values come from support/rulesets/episode_rules_19_1.json (labelled assumptions).",
            "items": "Items are inert labels on the item bench.",
        },
        "generator": {
            "name": GENERATOR, "version": GENERATOR_VERSION, "settings": st.to_json(), "alternative": alt,
            "round_inputs": scheme, "round_input_distribution": ROUND_INPUT_DISTRIBUTION,
            "opponent_roles": {str(s["seat"]): r for s, r in zip(seats[1:], roles)}, "coach_detail": detail,
            "rng": "start seed only (sha256 of the settings); gameplay uses the separate lobby seed",
        },
    }
    return doc


# ---------------------------------------------------------------------------
# Canonical state hash
# ---------------------------------------------------------------------------

def _strip(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip(v) for k, v in obj.items() if k not in DESCRIPTIVE_KEYS}
    if isinstance(obj, list):
        return [_strip(v) for v in obj]
    return obj


def _norm_holdings(holdings: list[dict[str, Any]]) -> list[list[Any]]:
    merged: dict[tuple[str, int, str, int], int] = {}
    for h in holdings:
        key = (h["champion"], int(h["star"]), h["location"], int(h.get("items", 0) or 0))
        merged[key] = merged.get(key, 0) + int(h.get("count", 1))
    return [[c, s, loc, it, n] for (c, s, loc, it), n in sorted(merged.items(), key=lambda kv: (kv[0][2], kv[0][0], kv[0][1], kv[0][3])) if n]


def _norm_outcome(kind: str, o: dict[str, Any]) -> dict[str, Any]:
    if kind == "selection":
        out = {"champion": o.get("champion")}
        if o.get("item"):
            out["item"] = o["item"]
        return out
    res = o.get("result")
    out: dict[str, Any] = {"result": res}
    if res == "loss":
        out["hp_loss"] = int(o.get("hp_loss", 0))
    rw = o.get("rewards") or {}
    r: dict[str, Any] = {}
    if int(rw.get("gold", 0) or 0):
        r["gold"] = int(rw["gold"])
    for k in ("items", "champions"):
        if rw.get(k):
            r[k] = list(rw[k])
    out["rewards"] = r
    return out


def canonical_state(doc: dict[str, Any], base: Path) -> dict[str, Any]:
    """The normalized, game-relevant starting inputs of a lobby fixture (see research/TRAINING_STARTS.md)."""
    load = lambda ref: json.loads((base / ref).read_text(encoding="utf-8"))  # noqa: E731
    scen_path = (base / doc["base_scenario"]).resolve()
    scen = json.loads(scen_path.read_text(encoding="utf-8"))
    rs_path = (scen_path.parent / scen["ruleset"]).resolve()
    rs_doc = json.loads(rs_path.read_text(encoding="utf-8"))
    rules_doc = load(doc["settlement_rules"])
    cal = load(doc["calendar"]) if isinstance(doc.get("calendar"), str) else doc.get("calendar")
    seats = []
    for s in sorted(doc["seats"], key=lambda s: s["seat"]):
        seats.append({"seat": s["seat"], "policy": s.get("policy"), "hp": int(s["hp"]), "gold": int(s["gold"]),
                      "level": int(s["level"]), "xp": int(s["xp"]),
                      "streak": {"type": s["streak"]["type"], "length": int(s["streak"]["length"])},
                      "bench_free_slots": int(s["bench_free_slots"]), "holdings": _norm_holdings(s["holdings"]),
                      "shop": None if s.get("shop") is None else list(s["shop"])})
        if s.get("item_bench"):  # opt-in item profiles only; historical fixtures have none (hashes unchanged)
            seats[-1]["item_bench"] = sorted(s["item_bench"])
    state: dict[str, Any] = {"schema": STATE_SCHEMA, "coach_seat": int(doc["coach_seat"]),
                             "field_mode": doc.get("field_mode", "auto_lineup"),
                             "timing_profile": doc.get("timing_profile", "live"), "seats": seats}
    if cal is not None:
        stages = [r["stage"] for r in cal["rounds"]]
        start = doc.get("start", stages[0])
        rounds = cal["rounds"][stages.index(start):]
        types = sorted({r["type"] for r in rounds})
        state["calendar"] = {"rounds": [[r["stage"], r["type"]] for r in rounds], "cutoff": cal["cutoff"],
                             "round_types": {t: {k: cal["round_types"][t][k] for k in ("planning", "economy_on_entry", "streak")}
                                             for t in types}}
        kinds = {r["stage"]: r["type"] for r in rounds}
        outs = {}
        for stage, spec in sorted((doc.get("scenario_outcomes") or {}).items()):
            per = {}
            for seat in range(8):
                o = dict(spec.get("default") or {})
                o.update((spec.get("seats") or {}).get(str(seat), {}))
                per[str(seat)] = _norm_outcome(kinds.get(stage, "pve"), o)
            outs[stage] = per
        state["scenario_outcomes"] = outs
    else:
        state["rounds"] = list(doc["rounds"])
        state["cutoff"] = doc["cutoff"]
    if doc.get("item_profile"):
        prof = item_profile(doc["item_profile"])  # the rule itself, so editing the profile changes the hash
        state["item_profile"] = {k: prof[k] for k in ("id", "component", "bonus", "max_equipped_per_seat", "auto_equip")}
    state["settlement_rules"] = {k: v["value"] for k, v in sorted(rules_doc["rules"].items())}
    state["shop_ruleset"] = {"patch": rs_doc.get("patch"), "data_version": rs_doc.get("data_version"),
                             "data_sha256": {k: v.get("sha256") for k, v in sorted(rs_doc["files"].items())},
                             "rules": {k: v["value"] for k, v in sorted(rs_doc["rules"].items())}}
    state["base_scenario"] = _strip({k: v for k, v in scen.items() if k not in (
        "schema", "ruleset", "player", "lobby", "current_shop", "branches", "variants")})
    return state


def state_hash_doc(doc: dict[str, Any], base: Path) -> str:
    return hashlib.sha256(_canon(canonical_state(doc, base))).hexdigest()


def state_hash(path: str | Path) -> str:
    p = Path(path).resolve()
    return state_hash_doc(json.loads(p.read_text(encoding="utf-8")), p.parent)


# ---------------------------------------------------------------------------
# Decision opportunities present after loading
# ---------------------------------------------------------------------------

def _carries(units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [u for u in units if u["champion"] in CARRY_NAME]


def _apply(lb: Lobby, want: dict[str, Any]) -> dict[str, Any] | None:
    """Apply the coach's first legal action matching ``want`` (type plus optional champion/location); None if absent."""
    seat = lb.spec.coach_seat
    for a in lb.legal_actions(seat):
        if all(a.get(k) == v for k, v in want.items()):
            gold = lb.sessions[seat].gold
            lb.step(a, seat)
            return {**a, "gold_delta": lb.sessions[seat].gold - gold}
    return None


def _run_path(spec: LobbySpec, alt: str, buy: bool) -> dict[str, Any] | None:
    """Execute one pivot path on a fresh lobby (other seats act between the coach's actions as usual):
    optionally [sell a non-roster bench unit when the bought copy would not fit] + buy ``alt``, then field the
    highest-star ``alt``. None when the path is not available."""
    lb = Lobby(spec, 0)
    seat = lb.advance()
    steps: list[dict[str, Any]] = []
    if buy:
        o = lb.observation(seat)
        offer = next((s for s in o["shop_slots"] if s.get("champion") == alt and s.get("affordable")), None)
        if offer is None:
            return None
        if not offer.get("fits"):
            sell = next((a for a in o["legal_actions"] if a["type"] == "sell" and a["location"] == "bench"
                         and a["champion"] not in ROSTER), None)
            if sell is None:
                return None
            steps.append(_apply(lb, {"type": "sell", "location": "bench", "index": sell["index"]}))
            lb.advance()
        steps.append(_apply(lb, {"type": "buy", "slot": offer["slot"]}))
        lb.advance()
    best = max((a for a in lb.observation(seat)["legal_actions"] if a["type"] == "field" and a["champion"] == alt),
               key=lambda a: a["star"], default=None)
    if best is None:
        return None
    steps.append(_apply(lb, {"type": "field", "index": best["index"]}))
    carry = next((u for u in lb.lineup(seat) if u["champion"] in CARRY_NAME), None)
    ok = carry is not None and carry["champion"] == alt and not lb.conservation_errors()
    return {"executable": ok, "steps": steps, "fielded_after": carry,
            "gold_cost": -sum(s["gold_delta"] for s in steps)}


def pivot_paths(spec: LobbySpec) -> list[dict[str, Any]]:
    """For each alternative roster carry the coach can see (bench or opening shop), the legal paths that field
    it during 4-5 planning, executed on a fresh lobby: field it from the bench as it is, and/or
    [sell a non-roster bench unit,] buy the offered copy, then field the highest star. ``best`` is the path
    ending with the highest fielded star (then the cheapest)."""
    probe = Lobby(spec, 0)
    seat = probe.advance()
    obs = probe.observation(seat)
    fielded = next((u for u in obs["board"] if u["champion"] in CARRY_NAME), None)
    seen = {u["champion"] for u in _carries(obs["bench"])} | {s["champion"] for s in obs["shop_slots"]
                                                                 if s.get("champion") in CARRY_NAME}
    out = []
    for alt in sorted(seen - ({fielded["champion"]} if fielded else set())):
        paths = [p for p in (_run_path(spec, alt, False), _run_path(spec, alt, True)) if p and p["executable"]]
        best = max(paths, key=lambda p: (p["fielded_after"]["star"], -p["gold_cost"]), default=None)
        out.append({"alternative": alt, "executable": bool(paths), "paths": paths, "best": best,
                    "replaces": fielded and {"champion": fielded["champion"], "star": fielded["star"]}})
    return out


def decision_opportunities(spec: LobbySpec) -> dict[str, Any]:
    """What the coach can actually do at its first 4-5 decision (computed from the loaded lobby)."""
    rs = ruleset()
    lb = Lobby(spec, 0)
    seat = lb.advance()
    obs = lb.observation(seat)
    legal = obs["legal_actions"]
    board_carry = next((u for u in obs["board"] if u["champion"] in CARRY_NAME), None)
    carry = board_carry["champion"] if board_carry else None
    copies = obs["owned_copies"].get(carry, 0) if carry else 0
    gold, level, xp, nxt = obs["gold"], obs["level"], obs["xp"], obs["xp_to_next"]
    buys = [a for a in legal if a["type"] == "buy"]
    slot = {s["slot"]: s for s in obs["shop_slots"]}
    finish = [a for a in buys if a["champion"] == carry and slot[a["slot"]]["combines_on_buy"]]
    carry_offered = any(s.get("champion") == carry for s in obs["shop_slots"])
    can_refresh = any(a["type"] == "refresh" for a in legal)
    xp_buy = any(a["type"] == "buy_xp" for a in legal)
    purchases = None if nxt is None else -(-(nxt - xp) // obs["xp_purchase_amount"])
    interest_now = min(gold // 10, 5)
    paths = pivot_paths(spec)
    spend = set()
    if finish or any(a["champion"] == carry for a in buys):
        spend.add("buy_carry_copy")
    if any(a["champion"] in CARRY_NAME and a["champion"] != carry for a in buys):
        spend.add("buy_alternative_carry")
    if can_refresh:
        spend.add("refresh")
    if xp_buy:
        spend.add("buy_xp")
    # fielding choices that change the combat lineup (not a same-unit swap, not taking a unit off)
    fielding = sorted({f"field {a['champion']} {a['star']}*" for a in legal if a["type"] == "field" and (
        a["replaces"] is None or (a["replaces"]["champion"], a["replaces"]["star"]) != (a["champion"], a["star"]))})
    # plan-level spending options (each is a different use of this round's gold, not just a legal button)
    plans = []
    if finish:
        plans.append("complete the carry upgrade now")
    if bool(carry) and copies % 3 != 0 and not carry_offered and can_refresh:
        plans.append("roll for the missing carry copy")
    if purchases is not None and xp_buy and purchases * obs["xp_purchase_cost"] <= gold:
        plans.append(f"buy XP to level {level + 1}")
    if any(q["gold_cost"] for p in paths for q in p["paths"]):
        plans.append("buy into the alternative carry")
    return {
        "computed_from": "the coach's first observation after load_lobby (gameplay-seed independent: every opening shop is fixed)",
        "fielded_carry": board_carry and {"champion": carry, "star": board_carry["star"]},
        "carry_copies": copies,
        "finish_pair_now": {"present": bool(finish), "slot": finish[0]["slot"] if finish else None},
        "roll_for_missing_copy": {"present": bool(carry) and copies % 3 != 0 and not carry_offered and can_refresh,
                                  "refreshes_affordable_above_10": max(0, (gold - 10) // rs.value("refresh_cost"))},
        "xp_threshold": {"xp_needed": None if nxt is None else nxt - xp, "purchases_to_level": purchases,
                         "one_purchase_levels": purchases == 1 and xp_buy},
        "interest_threshold": {"interest_now": interest_now, "gold_to_next_step": 0 if gold >= 50 else 10 - gold % 10,
                               "a_refresh_lowers_interest": gold < 60 and (gold - rs.value("refresh_cost")) // 10 < gold // 10,
                               "an_xp_purchase_lowers_interest": gold < 60 and (gold - rs.value("xp_purchase_cost")) // 10 < gold // 10},
        "pivot": paths,
        "executable_pivot": any(p["executable"] for p in paths),
        "spending_choices": sorted(spend),
        "two_distinct_spending_choices": len(spend) >= 2,
        "spending_plans": plans,
        "two_distinct_spending_plans": len(plans) >= 2,
        "fielding_choices": fielding,
        "two_distinct_spending_or_fielding_choices": len(spend) + len(fielding) >= 2,
    }


# ---------------------------------------------------------------------------
# Writing fixtures and corpora
# ---------------------------------------------------------------------------

def write_support(out: Path) -> None:
    for rel in SUPPORT_FILES:
        dst = out / "support" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dst)


def write_fixture(doc: dict[str, Any], path: Path) -> LobbySpec:
    """Write a generated fixture, load it with load_lobby, record its decision opportunities, and rewrite."""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {k: v for k, v in doc.items() if k != "decision_opportunities"}
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    spec = load_lobby(path)
    lb = Lobby(spec, 0)
    if lb.conservation_errors():
        raise StartError(f"{path.name}: copy accounting fails after loading: {lb.conservation_errors()}")
    doc["decision_opportunities"] = decision_opportunities(spec)
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return load_lobby(path)


def generate_to(st: StartSettings, out: Path, name: str) -> tuple[Path, str]:
    """Generate one start into ``out/fixtures/<name>.json`` with its support files. Returns (path, state_hash)."""
    out = Path(out)
    write_support(out)
    p = out / "fixtures" / f"{name}.json"
    write_fixture(generate(st, name=name), p)
    return p, state_hash(p)


def allocation(corpus_seed: int = CORPUS_SEED) -> dict[str, list[dict[str, Any]]]:
    """The frozen split design (no gameplay results are used). Per economy band:

    * development: 16 starts, 4 per situation, each shared (carry, pressure) combination at least once;
    * held-out: 8 starts, 2 per situation. Where the economy has a held-out-only combination, 4 of them use
      it (new combination) and 4 use shared combinations (new examples); otherwise all 8 are new examples.
    """
    plan: dict[str, list[dict[str, Any]]] = {"development": [], "heldout": []}
    for e in ECONOMIES:
        shared = [(c, p) for c in CARRIES for p in PRESSURES if (e, c, p) not in HELDOUT_ONLY]
        excl = [(c, p) for (ee, c, p) in HELDOUT_ONLY if ee == e]
        n = len(shared)
        for k in range(16):
            j = k % n
            c, p = shared[j]
            plan["development"].append({"economy": e, "carry": c, "pressure": p,
                                        "situation": SITUATIONS[(k // n + j) % 4], "kind": "development"})
        held = []
        for c, p in excl:
            held += [{"economy": e, "carry": c, "pressure": p, "situation": s, "kind": "new-combination"} for s in SITUATIONS]
        k = 0
        while len(held) < 8:
            c, p = shared[(2 * k + 1) % n]
            held.append({"economy": e, "carry": c, "pressure": p, "situation": SITUATIONS[k % 4], "kind": "new-example"})
            k += 1
        plan["heldout"] += held
    for split, cells in plan.items():
        for i, cell in enumerate(cells):
            cell["id"] = f"{ID_PREFIX[split]}-{i + 1:03d}"
            cell["family"] = f"{cell['economy']}-{cell['situation']}"
    return plan


def _cell_seed(corpus_seed: int, split: str, idx: int, attempt: int) -> int:
    return _seed_int(f"tft-coach-starts|corpus {corpus_seed}|{split}|{idx}|attempt {attempt}") % (2 ** 31)


def build_corpus(out: str | Path, corpus_seed: int = CORPUS_SEED, *, check_frozen: bool = True,
                 log: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Generate both splits into ``out``. Returns the build report (also written to out/build_report.json)."""
    t0 = time.time()
    out = Path(out)
    (out / "fixtures").mkdir(parents=True, exist_ok=True)
    write_support(out)
    plan = allocation(corpus_seed)
    seen: dict[str, str] = {}
    rejected: dict[str, int] = {"duplicate_state": 0, "infeasible": 0}
    manifests: dict[str, dict[str, Any]] = {}
    alloc_rows: dict[str, list[dict[str, Any]]] = {}
    for split in SPLITS:
        rows, alloc = [], []
        for idx, cell in enumerate(plan[split]):
            for attempt in range(MAX_ATTEMPTS):
                st = StartSettings(cell["situation"], cell["carry"], cell["economy"], cell["pressure"],
                                   _cell_seed(corpus_seed, split, idx, attempt))
                try:
                    doc = generate(st, name=cell["id"])
                except StartError:
                    rejected["infeasible"] += 1
                    continue
                h = state_hash_doc(doc, out / "fixtures")
                if h in seen:
                    rejected["duplicate_state"] += 1
                    continue
                break
            else:
                raise StartError(f"{cell['id']}: no feasible distinct start after {MAX_ATTEMPTS} candidates")
            p = out / "fixtures" / f"{cell['id']}.json"
            write_fixture(doc, p)
            h2 = state_hash(p)
            assert h2 == h, "the state hash must not depend on recorded decision opportunities"
            seen[h] = cell["id"]
            rows.append({"id": cell["id"], "family": cell["family"], "fixture": f"fixtures/{cell['id']}.json", "state_hash": h})
            alloc.append({**{k: cell[k] for k in ("id", "family", "kind", "economy", "carry", "pressure", "situation")},
                          "start_seed": st.start_seed, "attempt": attempt, "state_hash": h})
            if log:
                log(f"{cell['id']} {cell['family']:<28} {cell['carry']:<8} {cell['pressure']:<13} {h[:12]}")
        manifests[split] = {"schema": MANIFEST_SCHEMA, "split": split, "starts": rows}
        alloc_rows[split] = alloc
        (out / f"{split}.json").write_text(json.dumps(manifests[split], indent=1) + "\n", encoding="utf-8")
    alloc_doc = allocation_summary(alloc_rows, corpus_seed)
    (out / "allocation.json").write_text(json.dumps(alloc_doc, indent=1) + "\n", encoding="utf-8")
    report = {"generator": GENERATOR, "generator_version": GENERATOR_VERSION, "source_commit": _git_commit(),
              "corpus_seed": corpus_seed, "max_attempts_per_start": MAX_ATTEMPTS, "rejected_candidates": rejected,
              "counts": {s: len(manifests[s]["starts"]) for s in SPLITS}, "family_counts": alloc_doc["family_counts"],
              "runtime_seconds": round(time.time() - t0, 2)}
    (out / "build_report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if check_frozen and corpus_seed == CORPUS_SEED and FROZEN.exists():
        diff = compare_frozen(alloc_rows)
        if diff:
            raise StartError("the rebuilt corpus differs from starts/frozen_v1.json: " + "; ".join(diff[:5]))
    return report


def allocation_summary(alloc_rows: dict[str, list[dict[str, Any]]], corpus_seed: int) -> dict[str, Any]:
    fam: dict[str, dict[str, int]] = {}
    combos: dict[str, set] = {s: set() for s in SPLITS}
    for split, rows in alloc_rows.items():
        for r in rows:
            fam.setdefault(r["family"], {s: 0 for s in SPLITS})[split] += 1
            combos[split].add((r["economy"], r["carry"], r["pressure"]))
    return {"schema": "tft-coach-starts-allocation/v1", "generator_version": GENERATOR_VERSION,
            "corpus_seed": corpus_seed, "frozen_before_policy_comparison": True,
            "axes": {"situation": list(SITUATIONS), "carry": list(CARRIES), "economy": list(ECONOMIES), "pressure": list(PRESSURES)},
            "family": "economy-situation",
            "heldout_only_combinations": [list(c) for c in HELDOUT_ONLY],
            "heldout_only_check": sorted(" / ".join(c) for c in combos["heldout"] - combos["development"]),
            "family_counts": dict(sorted(fam.items())),
            "kind_counts": {s: {k: sum(1 for r in rows if r["kind"] == k) for k in sorted({r["kind"] for r in rows})}
                            for s, rows in alloc_rows.items()},
            "starts": alloc_rows}


def frozen_record(alloc_rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    return {"schema": "tft-coach-starts-frozen/v1", "generator_version": GENERATOR_VERSION, "corpus_seed": CORPUS_SEED,
            "note": "Frozen before any strategy comparison. starts-build checks a rebuild against these hashes.",
            "starts": {s: [{k: r[k] for k in ("id", "family", "kind", "economy", "carry", "pressure", "situation",
                                               "start_seed", "state_hash")} for r in rows] for s, rows in alloc_rows.items()}}


def compare_frozen(alloc_rows: dict[str, list[dict[str, Any]]]) -> list[str]:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    now = frozen_record(alloc_rows)
    diffs = []
    for s in SPLITS:
        a, b = frozen["starts"].get(s, []), now["starts"][s]
        if len(a) != len(b):
            diffs.append(f"{s}: {len(a)} frozen starts, {len(b)} rebuilt")
        for x, y in zip(a, b):
            if x != y:
                diffs.append(f"{s} {x['id']}: frozen {x['state_hash'][:12]}, rebuilt {y['state_hash'][:12]}")
    return diffs


def _git_commit() -> str | None:
    import subprocess
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", check=True).stdout.strip() or None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Validating manifests
# ---------------------------------------------------------------------------

def load_manifest(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    m = json.loads(p.read_text(encoding="utf-8"))
    if m.get("schema") != MANIFEST_SCHEMA:
        raise StartError(f"{p}: schema must be {MANIFEST_SCHEMA!r}")
    if m.get("split") not in SPLITS:
        raise StartError(f"{p}: split must be development or heldout")
    return m


def validate_manifests(paths: list[str | Path], *, play_seeds: Iterable[int] = ()) -> dict[str, Any]:
    """Check manifests and every fixture they name. Raises StartError listing every problem."""
    problems: list[str] = []
    ids: dict[str, str] = {}
    hashes: dict[str, str] = {}
    counts: dict[str, dict[str, int]] = {}
    played = 0
    for mp in paths:
        mp = Path(mp)
        m = load_manifest(mp)
        split = m["split"]
        counts[split] = {}
        for row in m["starts"]:
            if set(row) != {"id", "family", "fixture", "state_hash"}:
                problems.append(f"{mp.name} {row.get('id')}: entry keys must be id, family, fixture, state_hash")
            sid = row["id"]
            if sid in ids:
                problems.append(f"{sid}: id used in both {ids[sid]} and {mp.name}")
            ids[sid] = mp.name
            if Path(row["fixture"]).is_absolute() or "\\" in row["fixture"]:
                problems.append(f"{sid}: fixture path must be relative with forward slashes")
            fx = (mp.parent / row["fixture"]).resolve()
            if not fx.exists():
                problems.append(f"{sid}: fixture {row['fixture']} not found next to {mp.name}")
                continue
            h = state_hash(fx)
            if h != row["state_hash"]:
                problems.append(f"{sid}: state_hash {row['state_hash'][:12]} does not match the fixture ({h[:12]})")
            if not (len(row["state_hash"]) == 64 and all(ch in "0123456789abcdef" for ch in row["state_hash"])):
                problems.append(f"{sid}: state_hash must be 64 lowercase hex characters")
            if h in hashes:
                problems.append(f"{sid}: same game state as {hashes[h]}")
            hashes[h] = sid
            counts[split][row["family"]] = counts[split].get(row["family"], 0) + 1
            try:
                spec = load_lobby(fx)
                lb = Lobby(spec, 0)
                if lb.conservation_errors():
                    problems.append(f"{sid}: copy accounting fails at load: {lb.conservation_errors()[:2]}")
                _check_fixture_rules(json.loads(fx.read_text(encoding="utf-8")), sid, problems)
                for seed in play_seeds:
                    lbx = Lobby(spec, seed).run(coach_plan("hold"))
                    bad = [rd["stage"] for rd in lbx.rounds_log if (rd.get("settlement") or {}).get("conservation_errors")]
                    if bad:
                        problems.append(f"{sid} seed {seed}: copy accounting fails at {bad}")
                    played += 1
            except (LobbyError, StartError) as exc:
                problems.append(f"{sid}: {exc}")
    if problems:
        raise StartError("manifest validation failed:\n  " + "\n  ".join(problems))
    return {"starts": len(ids), "distinct_states": len(hashes), "family_counts": counts, "episodes_played": played}


def _check_fixture_rules(doc: dict[str, Any], sid: str, problems: list[str]) -> None:
    cap = ruleset().value("bench_capacity")
    for s in doc["seats"]:
        n = _bench_units(s["holdings"])
        if n + int(s["bench_free_slots"]) != cap:
            problems.append(f"{sid} seat {s['seat']}: {n} bench units + {s['bench_free_slots']} free != capacity {cap}")
        board = [h for h in s["holdings"] if h["location"] == "board"]
        if sum(int(h.get("count", 1)) for h in board) > int(s["level"]):
            problems.append(f"{sid} seat {s['seat']}: more board units than its level")
    for stage, spec in (doc.get("scenario_outcomes") or {}).items():
        if not spec.get("provenance"):
            problems.append(f"{sid} {stage}: outcome without provenance")


# ---------------------------------------------------------------------------
# Named fixed coach plans (coverage measurements and demonstrations only; Codex owns the baselines)
# ---------------------------------------------------------------------------

def _hold(obs: dict[str, Any]) -> dict[str, Any]:
    return next(a for a in obs["legal_actions"] if a["type"] == "hold")


def coach_plan(name: str, carry: str | None = None, alternative: str | None = None) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Fixed plans built from opponent_policies.SeatConfig:

    * ``hold``: never acts.
    * ``free-shops``: buys the carry when offered (and any offer that completes a combine), fields a higher
      star when one is on the bench, never rolls or levels.
    * ``keep``: ``free-shops`` that never buys or fields a roster carry other than its own.
    * ``roll-4-5``: the same, but rolls to 10 gold at 4-5 for the carry.
    * ``pivot``: buys the alternative when offered and fields it when its star level is higher.
    """
    if name == "hold":
        return _hold
    if name == "keep":
        return _restrict(coach_plan("free-shops", carry), keep=carry)
    if name == "free-shops":
        cfg = SeatConfig(name="free-shops", strategy="coach", targets=(carry,), collect_pairs=False)
    elif name == "roll-4-5":
        cfg = SeatConfig(name="roll-4-5", strategy="coach", targets=(carry,), collect_pairs=False,
                         roll_from="4-5", roll_until="4-5", roll_floor=10)
    elif name == "pivot":
        cfg = SeatConfig(name="pivot", strategy="coach", targets=(alternative,), collect_pairs=False)
    else:
        raise StartError(f"unknown coach plan {name!r}; use one of {', '.join(COACH_PLAN_NAMES)}")
    return make_policy(cfg)


def _restrict(policy: Callable[[dict[str, Any]], dict[str, Any]], keep: str | None) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """The same policy, shown only actions that never buy or field a roster carry other than ``keep``."""
    def other(a: dict[str, Any]) -> bool:
        return a["type"] in ("buy", "field") and a.get("champion") in CARRY_NAME and a.get("champion") != keep

    def restricted(obs: dict[str, Any]) -> dict[str, Any]:
        return policy({**obs, "legal_actions": [a for a in obs["legal_actions"] if not other(a)]})
    return restricted


COACH_PLAN_NAMES = ("hold", "free-shops", "keep", "roll-4-5", "pivot")


def fixture_axes(doc: dict[str, Any]) -> dict[str, Any]:
    g = doc.get("generator") or {}
    st = g.get("settings") or {}
    return {**st, "carry": CARRIES.get(st.get("carry")), "alternative": CARRIES.get(g.get("alternative"))}


def plan_for(doc: dict[str, Any], name: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    ax = fixture_axes(doc)
    return coach_plan(name, ax["carry"], ax["alternative"])


__all__ = [
    "StartSettings", "StartError", "generate", "generate_to", "build_corpus", "allocation", "state_hash",
    "state_hash_doc", "canonical_state", "validate_manifests", "decision_opportunities", "pivot_paths",
    "coach_plan", "plan_for", "norm_result",
]


# ---------------------------------------------------------------------------
# Coverage measurements (not targets: the corpus is frozen before these are run)
# ---------------------------------------------------------------------------

PRE_5_1 = ("4-5", "4-6", "4-7")


def coach_elimination(lb: Lobby) -> str | None:
    """The stage whose settlement eliminated the coach, or None."""
    c = lb.spec.coach_seat
    for rd in lb.rounds_log:
        for e in (rd.get("settlement") or {}).get("eliminated", []):
            if e["seat"] == c:
                return rd["stage"]
    return None


def coverage(manifest: str | Path, seeds: Iterable[int] = range(8), plan: str = "hold") -> dict[str, Any]:
    """Coverage of one manifest: decision opportunities present after loading, and full episodes under a named
    fixed coach plan on shared gameplay seeds (copy accounting checked at every settlement)."""
    mp = Path(manifest)
    m = load_manifest(mp)
    seeds = list(seeds)
    rows = []
    for row in m["starts"]:
        fx = mp.parent / row["fixture"]
        doc = json.loads(fx.read_text(encoding="utf-8"))
        spec = load_lobby(fx)
        opp = doc.get("decision_opportunities") or decision_opportunities(spec)
        early, alive_at_cutoff, ended_early = 0, 0, 0
        for seed in seeds:
            lb = Lobby(spec, seed).run(plan_for(doc, plan))
            bad = [rd["stage"] for rd in lb.rounds_log if (rd.get("settlement") or {}).get("conservation_errors")]
            if bad or lb.conservation_errors():
                raise StartError(f"{row['id']} seed {seed}: copy accounting fails at {bad}")
            out = coach_elimination(lb)
            early += out in PRE_5_1
            alive_at_cutoff += lb.alive[spec.coach_seat] and lb.stage == spec.cutoff
            ended_early += lb.stage != spec.cutoff
        rows.append({"id": row["id"], "family": row["family"], "executable_pivot": opp["executable_pivot"],
                     "two_distinct_spending_plans": opp["two_distinct_spending_plans"],
                     "two_distinct_spending_choices": opp["two_distinct_spending_choices"],
                     "two_distinct_spending_or_fielding_choices": opp["two_distinct_spending_or_fielding_choices"],
                     "spending_plans": opp["spending_plans"],
                     "eliminated_before_5_1": early, "alive_at_cutoff": alive_at_cutoff, "lobby_ended_early": ended_early})
    n, runs = len(rows), len(rows) * len(seeds)
    frac = lambda k: round(sum(1 for r in rows if r[k]) / n, 4) if n else None  # noqa: E731
    return {"split": m["split"], "starts": n, "gameplay_seeds": seeds, "fixed_coach_plan": plan,
            "fraction_with_executable_pivot": frac("executable_pivot"),
            "fraction_with_two_distinct_spending_plans": frac("two_distinct_spending_plans"),
            "fraction_with_two_distinct_legal_spending_actions": frac("two_distinct_spending_choices"),
            "fraction_with_two_distinct_spending_or_fielding_choices": frac("two_distinct_spending_or_fielding_choices"),
            "fraction_of_starts_eliminated_before_5_1_on_some_seed": frac("eliminated_before_5_1"),
            "fraction_of_runs_eliminated_before_5_1": round(sum(r["eliminated_before_5_1"] for r in rows) / runs, 4) if runs else None,
            "fraction_of_runs_coach_alive_at_6_1": round(sum(r["alive_at_cutoff"] for r in rows) / runs, 4) if runs else None,
            "fraction_of_runs_lobby_ended_before_6_1": round(sum(r["lobby_ended_early"] for r in rows) / runs, 4) if runs else None,
            "runs": runs, "per_start": rows}
