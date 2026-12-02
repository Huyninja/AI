"""Headless eight-seat lobby from 4-5 planning: one coach seat, seven scripted seats, one shared pool.

Every seat owns a shop-engine ``Session`` (holdings, gold, level, XP, shop, lock). All sessions share one
``pool`` list and one tier-stock list, so a copy reserved in one seat's shop or held by one seat cannot
appear in another seat's shop. Lobby-level copy accounting, for every champion at every step::

    shared pool + every seat's shop + every live seat's holdings == bag size

Planning is interleaved: seats act one action at a time in a fixed rotation (rotated each round) until
every live seat has held. Contested copies therefore go to whichever seat reaches them first in that
order, deterministically. A scripted seat sees only its own observation, built here from its own state
(the same public keys as the episode observation); the coach seat is driven from outside, one action at a
time, through the same observation and legal actions.

Combat uses the supported resolver with an explicit restricted roster (``COMBAT_ROSTER``). Each seat
fields at most a frontline Taric and one carry on fixed hexes, chosen from all its holdings; other units
are held but do not fight. Pairings are seeded per round; with an odd number of live seats one seat fights
a ghost (a copy of another seat's lineup) that reserves no copies and whose result does not touch its owner.
After combat: HP, streaks, win gold, eliminations (all of an eliminated seat's copies return to the pool),
then interest, income, streak gold, auto XP and new shops for survivors, with the episode's settlement rules.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import holdings as H
from .combat.board import Board, Placement
from .combat.data import load_rules, load_units
from .combat.sim import run_fight
from .engine import RandomChooser, Session, compile_branch
from .episode import load_rules_doc
from .opponent_policies import SEATS, make_policy
from .scenario import Target, deep_merge, load_raw, scenario_from_raw

SCHEMA = "tft-set19-lobby/1"
SAVE_SCHEMA = "tft-set19-lobby-save/1"
ROOT = Path(__file__).resolve().parent.parent

# The restricted combat roster: the only units the resolver fields in a lobby fight.
COMBAT_ROSTER: dict[str, dict[str, Any]] = {
    "DA_Taric19": {"role": "frontline", "hex": (1, 4)},
    "DA_19_Ahri": {"role": "carry", "hex": (1, 3), "carry_rank": 0},
    "DA_Karthus19": {"role": "carry", "hex": (1, 3), "carry_rank": 1},
    "DA_Neeko19": {"role": "carry", "hex": (1, 3), "carry_rank": 2},
}
EXCLUDED_FROM_COMBAT: dict[str, str] = {
    "DA_Syndra19": "her volleyball bounces to an enemy 'behind' the target, which no source defines",
    "(every other Set 19 champion)": "no sourced combat record in combatdata/set19_units.json",
    "DA_19_Ahri 3*, DA_Neeko19 3*": "a lone K/DA 3-star reaches the K/DA breakpoint (3 star levels); traits are not modelled",
}
KDA = {"DA_19_Ahri", "DA_Neeko19"}
MAX_ACTIONS_PER_PLANNING = 500


class LobbyError(ValueError):
    pass


def _seed_int(material: str) -> int:
    return int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big")


def _hold_policy(obs: dict[str, Any]) -> dict[str, Any]:
    return next(a for a in obs["legal_actions"] if a["type"] == "hold")


def policy_by_name(name: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """'hold' (never acts) or a seat configuration name from opponent_policies.SEATS."""
    if name == "hold":
        return _hold_policy
    if name not in SEATS:
        raise LobbyError(f"unknown policy {name!r}; use 'hold' or one of {', '.join(sorted(SEATS))}")
    return make_policy(name)


class LobbyShop(Session):
    """A seat's session: shops never auto-buy; purchases are the seat's actions."""

    def _after_shop(self) -> None:
        return None


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@dataclass
class SeatSpec:
    seat: int
    label: str
    policy: str | None
    hp: int
    streak: dict[str, Any]
    shop: list[str | None] | None


@dataclass
class LobbySpec:
    name: str
    description: str
    path: Path
    sha256: str
    patch: dict[str, Any]
    seats: list[SeatSpec]
    cps: list[Any]
    rounds: list[str]
    cutoff: str
    coach_seat: int
    timing_profile: str
    rules: dict[str, Any]
    rule_status: dict[str, str]
    assumptions: dict[str, str]


def load_lobby(path: str | Path, patch: dict[str, Any] | None = None, *,
               expected_sha256: str | None = None) -> LobbySpec:
    p = Path(path).resolve()
    raw = p.read_bytes().replace(b"\r\n", b"\n")
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and expected_sha256 != digest:
        # Old Windows saves recorded the CRLF checkout's hash. Preserve their replay identity.
        if expected_sha256 != hashlib.sha256(raw.replace(b"\n", b"\r\n")).hexdigest():
            raise LobbyError("the lobby fixture changed since this recording")
        digest = expected_sha256
    doc = json.loads(raw.decode("utf-8"))
    if doc.get("schema") != SCHEMA:
        raise LobbyError(f"{p.name}: schema must be {SCHEMA!r}")
    patch = copy.deepcopy(patch or {})
    if patch:
        seats_patch = patch.pop("seats", None)
        doc = deep_merge(doc, patch)
        if seats_patch:
            for k, sp in seats_patch.items():
                doc["seats"][int(k)] = deep_merge(doc["seats"][int(k)], sp)
        patch["seats"] = seats_patch
    base = p.parent
    seats_doc = doc["seats"]
    if len(seats_doc) != 8 or [s["seat"] for s in seats_doc] != list(range(8)):
        raise LobbyError("a lobby has exactly eight seats numbered 0-7")
    coach = int(doc["coach_seat"])
    copies_by_seat = []
    for s in seats_doc:
        c: dict[str, int] = {}
        for h in s["holdings"]:
            c[h["champion"]] = c.get(h["champion"], 0) + int(h.get("count", 1)) * 3 ** (int(h["star"]) - 1)
        copies_by_seat.append(c)
    scen_raw, scen_path, _ = load_raw(base / doc["base_scenario"])
    cps, seats = [], []
    for s in seats_doc:
        i = s["seat"]
        if (s.get("policy") is None) != (i == coach):
            raise LobbyError(f"seat {i}: the coach seat has no policy and every other seat names one")
        if s.get("policy") is not None and s["policy"] not in SEATS:
            raise LobbyError(f"seat {i}: unknown policy {s['policy']!r}")
        others: dict[str, int] = {}
        for j, c in enumerate(copies_by_seat):
            if j != i:
                for cid, n in c.items():
                    others[cid] = others.get(cid, 0) + n
        for j, t in enumerate(seats_doc):  # fixed opening shops of other seats reserve copies too
            if j != i:
                for cid in t.get("shop") or []:
                    if cid:
                        others[cid] = others.get(cid, 0) + 1
        sraw = deep_merge(scen_raw, {
            "player": {"level": s["level"], "xp": s["xp"], "gold": s["gold"], "bench_free_slots": s["bench_free_slots"],
                       "holdings": s["holdings"], "unlocked": []},
            "lobby": {"opponents_held": others, "unseen_held": {}, "other_shops_reserved": {}, "other_unlockers": {}},
            "current_shop": {"offers": s.get("shop") or [None] * 5},
        })
        sraw["branches"] = [{"name": "lobby", "description": "seat state (plan unused)",
                             "target": {"champion": "DA_19_Ahri", "owned_copies_goal": 9}, "plan": []}]
        sraw["variants"] = []
        try:
            sc = scenario_from_raw(sraw, path=scen_path, sha256="", branch_checks=False)
        except Exception as exc:  # ScenarioError carries the copy-accounting reason
            raise LobbyError(f"seat {i}: {exc}") from exc
        br = dataclasses.replace(sc.branches[0], target=Target("DA_19_Ahri", 9), plan=())
        cps.append(compile_branch(sc, br, run_label=f"lobby seat {i}"))
        seats.append(SeatSpec(i, s.get("label", f"seat {i}"), s.get("policy"), int(s["hp"]),
                              {"type": s["streak"]["type"], "length": int(s["streak"]["length"])}, s.get("shop")))
    rules_doc = load_rules_doc(base / doc["settlement_rules"])
    return LobbySpec(
        name=doc.get("name", p.stem), description=doc.get("description", ""), path=p,
        sha256=digest, patch=patch, seats=seats, cps=cps, rounds=list(doc["rounds"]),
        cutoff=doc["cutoff"], coach_seat=coach, timing_profile=doc.get("timing_profile", "live"),
        rules={k: v["value"] for k, v in rules_doc["rules"].items()},
        rule_status={k: v["status"] for k, v in rules_doc["rules"].items()},
        assumptions=dict(doc.get("assumptions") or {}),
    )


# ---------------------------------------------------------------------------
# Lobby
# ---------------------------------------------------------------------------

_SEAT_FIELDS = ("shop", "units", "bench_free", "gold", "level", "xp", "locked", "rolls", "spend_roll", "spend_xp",
                "spend_units", "free_shops")


class Lobby:
    def __init__(self, spec: LobbySpec, seed: int = 19, *, overrides: dict[int, str] | None = None,
                 capture_draws: bool = False, _fresh: bool = True):
        self.spec = spec
        self.seed = seed
        self.overrides = {int(k): v for k, v in (overrides or {}).items()}
        self.capture_draws = capture_draws
        self.draw_log: list[dict[str, Any]] = []  # diagnostics only (pool vector at every draw); not saved
        self.units_db = load_units()
        self.combat_rules = load_rules().with_timing_profile(spec.timing_profile)
        self.policies: dict[int, Callable] = {s.seat: make_policy(s.policy) for s in spec.seats if s.policy}
        for seat, name in self.overrides.items():
            if seat == spec.coach_seat or seat not in self.policies:
                raise LobbyError(f"override: seat {seat} is not a scripted seat")
            self.policies[seat] = policy_by_name(name)
        cp0 = spec.cps[0]
        self.ids, self.index, self.bag = cp0.ids, cp0.index, cp0.bag
        self.pool = list(cp0.pool0)  # seat 0's pool already excludes every seat's holdings and fixed shops
        self.sessions: list[LobbyShop] = []
        for cp in spec.cps:
            s = LobbyShop(cp, RandomChooser(random.Random(0)))
            if s.unlocked or s.is_elig != spec.cps[0].is_elig0:
                raise LobbyError("unlocked champions are not supported in the lobby yet")
            s.pool = self.pool
            self.sessions.append(s)
        self._share_tier_stock()
        self.hp = {s.seat: s.hp for s in spec.seats}
        self.streak = {s.seat: dict(s.streak) for s in spec.seats}
        self.alive = {s.seat: True for s in spec.seats}
        self.placement: dict[int, int] = {}
        self.round = 0
        self.phase = "planning"
        self.shop_draws: dict[str, int] = {}
        self.actions: list[dict[str, Any]] = []
        self.ledger: list[dict[str, Any]] = []
        self.rounds_log: list[dict[str, Any]] = []
        self.last_opponent: dict[int, int | None] = {s.seat: None for s in spec.seats}
        self.turn_order: list[int] = []
        self.turn_idx = 0
        self.planning_actions: dict[int, int] = {}
        self._settling: str | None = None
        self._pairing_attempt = 0
        if _fresh:
            for seat in self._rotation(0):
                if spec.seats[seat].shop is None:
                    self._draw(seat, "opening", paid=False)
            self._begin_planning()

    # ---- shared state helpers ---------------------------------------------
    def _share_tier_stock(self) -> None:
        s0 = self.sessions[0]
        ts = [sum(self.pool[c] for c in s0.eligible[t]) for t in range(5)]
        for s in self.sessions:
            s.pool = self.pool
            s.tier_stock = ts
            s._plain = [all(s.mult[c] == 1 for c in s.eligible[t]) for t in range(5)]

    @property
    def stage(self) -> str:
        return self.spec.rounds[self.round] if self.round < len(self.spec.rounds) else self.spec.cutoff

    @property
    def done(self) -> bool:
        return self.phase == "done"

    def live(self) -> list[int]:
        return [i for i in range(8) if self.alive[i]]

    def _rotation(self, r: int) -> list[int]:
        live = self.live()
        k = r % len(live) if live else 0
        return live[k:] + live[:k]

    def _draw(self, seat: int, label: str, paid: bool) -> list[str | None]:
        key = f"{seat}|{self.stage}|{label}"
        k = self.shop_draws.get(key, 0)
        ch = RandomChooser(random.Random(_seed_int(f"tft-set19-lobby|{self.seed}|seat {seat}|{self.stage}|{label} {k}")))
        s = self.sessions[seat]
        s.chooser, s._rnd = ch, ch._random
        old = [self._id(c) for c in s.shop]
        pool_before = list(self.pool) if self.capture_draws else None
        s.generate_shop(paid=paid)
        self.shop_draws[key] = k + 1
        if self.capture_draws:
            self.draw_log.append({"seat": seat, "stage": self.stage, "label": label, "k": k, "released": old,
                                  "pool_before": pool_before, "offers": [self._id(c) for c in s.shop],
                                  "action_index": len(self.actions)})
        return old

    def _id(self, c: int | None) -> str | None:
        return None if c is None else self.ids[c]

    def conservation_errors(self) -> list[str]:
        errs = []
        for i, b in enumerate(self.bag):
            shops = sum(1 for s in self.sessions for c in s.shop if c == i)
            held = sum(3 ** (u[1] - 1) for k, s in enumerate(self.sessions) if self.alive[k] for u in s.units if u[0] == i)
            if self.pool[i] < 0 or self.pool[i] + shops + held != b:
                errs.append(f"{self.ids[i]}: pool {self.pool[i]} + shops {shops} + held {held} != bag {b}")
        ts = self.sessions[0].tier_stock
        for t in range(5):
            if ts[t] != sum(self.pool[c] for c in self.sessions[0].eligible[t]):
                errs.append(f"tier {t + 1} stock out of sync")
        return errs

    def copies(self, cid: str) -> dict[str, Any]:
        i = self.index[cid]
        return {"bag": self.bag[i], "pool": self.pool[i],
                "shops": {k: sum(1 for c in s.shop if c == i) for k, s in enumerate(self.sessions) if any(c == i for c in s.shop)},
                "held": {k: H.copies_of(s.units, i) for k, s in enumerate(self.sessions)
                         if self.alive[k] and H.copies_of(s.units, i)}}

    # ---- per-seat views ---------------------------------------------------
    def _units(self, seat: int) -> list[dict[str, Any]]:
        out = [{"champion": self.ids[u[0]], "star": u[1], "location": u[2], "items": u[3]}
               for u in self.sessions[seat].units]
        return sorted(out, key=lambda u: (u["location"], u["champion"], -u["star"]))

    def lineup(self, seat: int) -> list[dict[str, Any]]:
        """The restricted-roster combat lineup: best Taric on (1,4), best carry on (1,3), from all holdings."""
        units = [u for u in self._units(seat) if u["champion"] in COMBAT_ROSTER]
        front = sorted((u for u in units if COMBAT_ROSTER[u["champion"]]["role"] == "frontline"),
                       key=lambda u: -u["star"])
        carries = sorted((u for u in units if COMBAT_ROSTER[u["champion"]]["role"] == "carry"
                          and not (u["champion"] in KDA and u["star"] >= 3)),
                         key=lambda u: (-u["star"], COMBAT_ROSTER[u["champion"]]["carry_rank"]))
        out = []
        for u in (front[:1] + carries[:1]):
            row, col = COMBAT_ROSTER[u["champion"]]["hex"]
            out.append({"champion": u["champion"], "star": u["star"], "row": row, "col": col})
        return out

    def _board(self, lineup: list[dict[str, Any]], name: str) -> Board:
        return Board(name, [Placement(u["champion"], u["star"], u["row"], u["col"], f"{u['champion']}") for u in lineup])

    def _player_state(self, seat: int) -> dict[str, Any]:
        """The seat's own visible state, with the same keys as the episode's player state."""
        s = self.sessions[seat]
        units = self._units(seat)
        return {"stage": self.stage, "phase": self.phase if self.alive[seat] else "eliminated",
                "gold": s.gold, "level": s.level, "xp": s.xp, "xp_to_next": s.cp.xp_next.get(s.level),
                "hp": self.hp[seat], "streak": dict(self.streak[seat]),
                "shop": [self._id(c) for c in s.shop], "shop_locked": s.locked,
                "board": [u for u in units if u["location"] == "board"],
                "bench": [u for u in units if u["location"] == "bench"], "bench_free": s.bench_free,
                "item_bench": []}

    def snapshot(self, seat: int) -> dict[str, Any]:
        """Diagnostic state for logs, saves and results (not given to policies)."""
        return {"seat": seat, **self._player_state(seat), "combat_lineup": self.lineup(seat)}

    def acting_seat(self) -> int | None:
        if self.phase != "planning" or not self.turn_order:
            return None
        return self.turn_order[self.turn_idx]

    def observation(self, seat: int) -> dict[str, Any]:
        """The acting seat's detached player view, in the episode's observation contract (same keys):
        its own state, owned copies, costs, shop offers, fielded board and legal actions. Nothing about
        other seats or the pool is included."""
        if seat != self.acting_seat():
            raise LobbyError(f"seat {seat} is not acting (acting: {self.acting_seat()})")
        s, cp = self.sessions[seat], self.sessions[seat].cp
        obs = self._player_state(seat)
        obs["owned_copies"] = {self.ids[c]: H.copies_of(s.units, c) for c in sorted({u[0] for u in s.units})}
        obs["refresh_cost"] = cp.refresh_cost
        obs["xp_purchase_cost"] = cp.xp_cost
        obs["xp_purchase_amount"] = cp.xp_amount
        slots = []
        for i, c in enumerate(s.shop):
            if c is None:
                slots.append({"slot": i, "champion": None})
                continue
            place = H.can_place(s.units, s.bench_free, c, cp.combine_free)
            slots.append({"slot": i, "champion": self.ids[c], "price": cp.price[c], "affordable": s.gold >= cp.price[c],
                          "fits": place, "buyable": s.gold >= cp.price[c] and place,
                          "combines_on_buy": cp.combine_free and sum(1 for u in s.units if u[0] == c and u[1] == 1) >= 2})
        obs["shop_slots"] = slots
        obs["fielded_board"] = [dataclasses.asdict(p) for p in self._board(self.lineup(seat), "fielded").units]
        obs["legal_actions"] = self.legal_actions(seat)
        return obs

    def legal_actions(self, seat: int) -> list[dict[str, Any]]:
        if seat != self.acting_seat():
            return []
        s, cp = self.sessions[seat], self.sessions[seat].cp
        acts: list[dict[str, Any]] = [{"type": "hold"}]
        if s.gold >= cp.refresh_cost:
            acts.append({"type": "refresh"})
        for i, c in enumerate(s.shop):
            if c is not None and s.can_buy_slot(i):
                acts.append({"type": "buy", "slot": i, "champion": self.ids[c]})
        snap = self.snapshot(seat)
        for loc in ("bench", "board"):
            for k, u in enumerate(snap[loc]):
                acts.append({"type": "sell", "location": loc, "index": k, "champion": u["champion"], "star": u["star"]})
        if s.level < cp.max_level and s.gold >= cp.xp_cost:
            acts.append({"type": "buy_xp"})
        acts.append({"type": "unlock"} if s.locked else {"type": "lock"})
        return acts

    IDENTIFYING = {"buy": ("slot",), "sell": ("location", "index")}

    def _match(self, seat: int, action: dict[str, Any]) -> dict[str, Any]:
        """The logged form of a legal action. Identifying keys select it; extra keys (champion, star) must agree."""
        t = action.get("type")
        ident = self.IDENTIFYING.get(t, ())
        for e in self.legal_actions(seat):
            if e["type"] == t and all(action.get(k) == e[k] for k in ident) and all(
                    e.get(k) == v for k, v in action.items() if k in e):
                return {"type": t, **{k: e[k] for k in ident}}
        raise LobbyError(f"seat {seat}: illegal action {action!r} at {self.stage}")

    def _unit_pos(self, seat: int, loc: str, index: int) -> int:
        snap = self.snapshot(seat)[loc][index]
        for pos, u in enumerate(self.sessions[seat].units):
            if (self.ids[u[0]], u[1], u[2], u[3]) == (snap["champion"], snap["star"], snap["location"], snap["items"]):
                return pos
        raise LobbyError("unit not found")

    def _log(self, seat: int | None, when: str, kind: str, gold_delta: int = 0, **detail: Any) -> None:
        gold = self.sessions[seat].gold if seat is not None else None
        self.ledger.append({"seq": len(self.ledger), "stage": self._stage_label, "seat": seat, "when": when,
                            "kind": kind, "gold_delta": gold_delta, "gold_after": gold, **detail})

    @property
    def _stage_label(self) -> str:
        return self._settling or self.stage

    # ---- planning ---------------------------------------------------------
    def _begin_planning(self) -> None:
        self.turn_order = self._rotation(self.round)
        self.turn_idx = 0
        self.planning_actions = {i: 0 for i in self.turn_order}
        self.rounds_log.append({"stage": self.stage, "order": list(self.turn_order),
                                "opening": {i: self.snapshot(i) for i in self.live()}})

    def step(self, action: dict[str, Any], seat: int | None = None) -> None:
        """Apply one action for the acting seat (the coach, when called from outside)."""
        seat = self.acting_seat() if seat is None else seat
        if self.phase != "planning" or seat != self.acting_seat():
            raise LobbyError(f"seat {seat} cannot act now (acting: {self.acting_seat()}, phase {self.phase})")
        a = self._match(seat, action)
        self.planning_actions[seat] += 1
        if self.planning_actions[seat] > MAX_ACTIONS_PER_PLANNING:
            raise LobbyError(f"seat {seat} exceeded {MAX_ACTIONS_PER_PLANNING} actions in one planning phase")
        self.actions.append({"stage": self.stage, "seat": seat, **a, **(
            {"champion": self._id(self.sessions[seat].shop[a["slot"]])} if a["type"] == "buy" else {})})
        s, cp = self.sessions[seat], self.sessions[seat].cp
        t = a["type"]
        if t == "refresh":
            old = self._draw(seat, "refresh", paid=True)
            self._log(seat, "planning", "refresh", -cp.refresh_cost, released=old, shop=[self._id(c) for c in s.shop])
        elif t == "buy":
            c = s.shop[a["slot"]]
            s.buy_slot(a["slot"])
            self._log(seat, "planning", "buy", -cp.price[c], champion=self.ids[c],
                      stars_after=sorted(u[1] for u in s.units if u[0] == c))
        elif t == "sell":
            pos = self._unit_pos(seat, a["location"], a["index"])
            champ, star = s.units[pos][0], s.units[pos][1]
            refund = s.sell_unit(pos)
            self._log(seat, "planning", "sell", refund, champion=self.ids[champ], star=star, copies_returned=3 ** (star - 1))
        elif t == "buy_xp":
            lv, xp = s.level, s.xp
            s.gold -= cp.xp_cost
            s.spend_xp += cp.xp_cost
            s.add_xp(cp.xp_amount)
            self._log(seat, "planning", "buy_xp", -cp.xp_cost, level=[lv, s.level], xp=[xp, s.xp])
        elif t in ("lock", "unlock"):
            s.locked = t == "lock"
            self._log(seat, "planning", t)
        if t == "hold":
            self.turn_order.pop(self.turn_idx)
            if self.turn_order:
                self.turn_idx %= len(self.turn_order)
            else:
                self._resolve_round()
        else:
            self.turn_idx = (self.turn_idx + 1) % len(self.turn_order)

    def _skip_turn(self, seat: int, note: str) -> None:
        """Counterfactual analysis only: the seat uses its turn without acting (not a player action)."""
        if self.phase != "planning" or seat != self.acting_seat():
            raise LobbyError(f"seat {seat} cannot skip now")
        self.actions.append({"stage": self.stage, "seat": seat, "type": "skip", "note": note})
        self.turn_idx = (self.turn_idx + 1) % len(self.turn_order)

    def advance(self) -> int | None:
        """Run scripted seats until the coach must act (returns the coach seat) or the lobby ends (None)."""
        while not self.done:
            seat = self.acting_seat()
            if seat is None:
                raise LobbyError("no acting seat during planning")
            if seat == self.spec.coach_seat:
                return seat
            self.step(self.policies[seat](self.observation(seat)), seat)
        return None

    # ---- combat and settlement ----------------------------------------------
    def _pairings(self) -> tuple[list[tuple[int, int]], tuple[int, int] | None]:
        live = self.live()
        best = None
        for attempt in range(64):
            rng = random.Random(_seed_int(f"tft-set19-lobby|{self.seed}|{self.stage}|pairing {attempt}"))
            order = list(live)
            rng.shuffle(order)
            pairs = [(order[i], order[i + 1]) for i in range(0, len(order) - 1, 2)]
            ghost = None
            if len(order) % 2:
                me = order[-1]
                ghost = (me, rng.choice([x for x in live if x != me]))
            repeats = sum(1 for a, b in pairs if self.last_opponent[a] == b) + (
                1 if ghost and self.last_opponent[ghost[0]] == ghost[1] else 0)
            if best is None or repeats < best[0]:
                best = (repeats, pairs, ghost, attempt)
            if repeats == 0:
                break
        self._pairing_attempt = best[3]
        return best[1], best[2]

    def _fight(self, blue: list[dict[str, Any]], red: list[dict[str, Any]], trial: int) -> dict[str, Any]:
        if not blue and not red:
            return {"winner": None, "end_reason": "both boards empty", "duration": 0.0, "blue_left": [], "red_left": []}
        if not blue or not red:
            w = "red" if not blue else "blue"
            return {"winner": w, "end_reason": "empty opposing board", "duration": 0.0,
                    "blue_left": [u["star"] for u in blue], "red_left": [u["star"] for u in red]}
        res = run_fight(self._board(blue, "blue"), self._board(red, "red"), self.units_db, self.combat_rules,
                        seed=self.seed, trial=trial)
        left = {"blue": [], "red": []}
        for u in res.units:
            if u["alive"]:
                left[u["unit"].split(":")[0]].append(u["star"])
        return {"winner": res.winner, "end_reason": res.end_reason, "duration": res.duration,
                "blue_left": left["blue"], "red_left": left["red"], "combat_seed": self.seed, "combat_trial": trial}

    def _rule(self, name: str, used: dict[str, str]) -> Any:
        used[name] = self.spec.rule_status[name]
        return self.spec.rules[name]

    def _apply_result(self, seat: int, result: str, enemy_left: list[int], used: dict[str, str]) -> dict[str, Any]:
        counted = self._rule("draw_counts_as", used) if result == "draw" else result
        dmg = 0
        if counted == "loss":
            per = self._rule("unit_damage_by_star", used)
            dmg = int(self._rule("stage_damage", used)[self.stage.split("-")[0]]) + sum(int(per[str(s)]) for s in enemy_left)
        hp0 = self.hp[seat]
        self.hp[seat] -= dmg
        self._log(seat, "combat", "combat_result", 0, result=result, counted_as=counted, hp=[hp0, self.hp[seat]])
        if counted == "win":
            g = int(self._rule("pvp_win_gold", used))
            self.sessions[seat].gold += g
            self._log(seat, "combat", "pvp_win_gold", g)
        kind = "win" if counted == "win" else "loss"
        st = self.streak[seat]
        self.streak[seat] = {"type": kind, "length": st["length"] + 1} if st["type"] == kind else {"type": kind, "length": 1}
        return {"seat": seat, "result": result, "counted_as": counted, "hp_before": hp0, "hp_after": self.hp[seat],
                "hp_change": -dmg, "streak_after": dict(self.streak[seat])}

    def _resolve_round(self) -> None:
        stage = self.stage
        self._settling = stage
        used: dict[str, str] = {}
        try:
            pairs, ghost = self._pairings()
            fights = []
            r = self.round
            for k, (a, b) in enumerate(pairs):
                la, lb = self.lineup(a), self.lineup(b)
                f = self._fight(la, lb, trial=100 * r + k)
                res_a = {"blue": "win", "red": "loss"}.get(f["winner"], "draw")
                res_b = {"blue": "loss", "red": "win"}.get(f["winner"], "draw")
                fights.append({"blue": a, "red": b, "blue_lineup": la, "red_lineup": lb, **f,
                               "outcomes": [self._apply_result(a, res_a, f["red_left"], used),
                                            self._apply_result(b, res_b, f["blue_left"], used)]})
                self.last_opponent[a], self.last_opponent[b] = b, a
            if ghost:
                me, src = ghost
                lm, lg = self.lineup(me), self.lineup(src)
                before = (list(self.pool), [list(s.shop) for s in self.sessions])
                f = self._fight(lm, lg, trial=100 * r + len(pairs))
                assert before == (list(self.pool), [list(s.shop) for s in self.sessions]), "a ghost changed the pool"
                res = {"blue": "win", "red": "loss"}.get(f["winner"], "draw")
                fights.append({"blue": me, "red": f"ghost of seat {src}", "blue_lineup": lm, "red_lineup": lg, **f,
                               "ghost_of": src, "outcomes": [self._apply_result(me, res, f["red_left"], used)]})
                self.last_opponent[me] = src
            # eliminations: all copies return to the pool
            out = [i for i in self.live() if self.hp[i] <= int(self._rule("eliminated_at_hp", used))]
            alive_before = len(self.live())
            out.sort(key=lambda i: (self.hp[i], -i))  # lowest HP places last
            eliminated = []
            for rank, i in enumerate(out):
                s = self.sessions[i]
                returned: dict[str, int] = {}
                for u in s.units:
                    s._give(u[0], 3 ** (u[1] - 1))
                    returned[self.ids[u[0]]] = returned.get(self.ids[u[0]], 0) + 3 ** (u[1] - 1)
                for c in s.shop:
                    if c is not None:
                        s._give(c)
                        returned[self.ids[c]] = returned.get(self.ids[c], 0) + 1
                s.units, s.shop, s.locked = [], [None] * len(s.shop), False
                self.alive[i] = False
                self.placement[i] = alive_before - rank
                eliminated.append({"seat": i, "hp": self.hp[i], "placement": self.placement[i],
                                   "copies_returned": dict(sorted(returned.items()))})
                self._log(i, "combat", "eliminated", 0, placement=self.placement[i], copies_returned=returned)
            record = {"stage": stage, "pairings": [list(p) for p in pairs], "ghost": list(ghost) if ghost else None,
                      "pairing_attempt": self._pairing_attempt, "fights": fights, "eliminated": eliminated}
            # round start for survivors
            live = self.live()
            if len(live) <= 1:
                for i in live:
                    self.placement[i] = 1
                self.round = len(self.spec.rounds)
                self.phase = "done"
                record["winner"] = live[0] if live else None
            else:
                for i in live:
                    s = self.sessions[i]
                    basis = s.gold
                    interest = min(basis // int(self._rule("interest_per_gold", used)), int(self._rule("interest_cap", used)))
                    s.gold += interest
                    self._log(i, "round_start", "interest", interest, basis_gold=basis)
                    base = int(self._rule("passive_income", used))
                    s.gold += base
                    self._log(i, "round_start", "passive_income", base)
                    table = self._rule("streak_gold", used)
                    n = self.streak[i]["length"]
                    sg = int(table.get(str(n), table.get("6+", 0) if n >= 6 else 0))
                    s.gold += sg
                    self._log(i, "round_start", "streak_gold", sg, streak=dict(self.streak[i]))
                    lv, xp = s.level, s.xp
                    s.add_xp(int(self._rule("auto_xp_per_round", used)))
                    self._log(i, "round_start", "auto_xp", 0, level=[lv, s.level], xp=[xp, s.xp])
                self.round += 1
                self._rule("shop_lock", used)
                for i in self._rotation(self.round):  # shared pool: free shops drawn in turn order
                    s = self.sessions[i]
                    if s.locked:
                        s.locked = False
                        self._log(i, "round_start", "shop_kept_locked", 0, shop=[self._id(c) for c in s.shop])
                    else:
                        old = self._draw(i, "free", paid=False)
                        self._log(i, "round_start", "free_shop", 0, released=old, shop=[self._id(c) for c in s.shop])
                self.phase = "done" if self.round >= len(self.spec.rounds) else "planning"
            record["rules_used"] = dict(sorted(used.items()))
            record["after"] = {i: self.snapshot(i) for i in range(8)}
            record["conservation_errors"] = self.conservation_errors()
            self.rounds_log[-1]["settlement"] = record
        finally:
            self._settling = None
        if self.phase == "planning":
            self._begin_planning()

    # ---- running --------------------------------------------------------------
    def run(self, coach: Callable[[dict[str, Any]], dict[str, Any]]) -> "Lobby":
        """Play to the end with ``coach`` choosing the coach seat's actions from its own observation."""
        while True:
            seat = self.advance()
            if seat is None:
                return self
            self.step(coach(self.observation(seat)), seat)

    def result(self) -> dict[str, Any]:
        return {
            "lobby": self.spec.name, "fixture_sha256": self.spec.sha256, "seed": self.seed, "phase": self.phase,
            "policy_overrides": {str(k): v for k, v in sorted(self.overrides.items())},
            "stopped_at": self.stage, "coach_seat": self.spec.coach_seat,
            "seats": {s.seat: {"label": s.label, "policy": s.policy or "coach", "alive": self.alive[s.seat],
                               "placement": self.placement.get(s.seat), **self.snapshot(s.seat)} for s in self.spec.seats},
            "rounds": self.rounds_log, "actions": self.actions, "ledger": self.ledger,
            "combat_roster": {k: {"role": v["role"], "hex": list(v["hex"])} for k, v in COMBAT_ROSTER.items()},
            "excluded_from_combat": EXCLUDED_FROM_COMBAT, "rule_status": self.spec.rule_status,
            "assumptions": self.spec.assumptions, "conservation_errors": self.conservation_errors(),
        }

    # ---- save / restore ---------------------------------------------------------
    def save(self) -> dict[str, Any]:
        return copy.deepcopy({
            "schema": SAVE_SCHEMA, "fixture": _portable(self.spec.path), "fixture_sha256": self.spec.sha256,
            "patch": self.spec.patch, "seed": self.seed, "overrides": self.overrides, "pool": list(self.pool),
            "seats": [{k: getattr(s, k) for k in _SEAT_FIELDS} for s in self.sessions],
            "hp": self.hp, "streak": self.streak, "alive": self.alive, "placement": self.placement,
            "round": self.round, "phase": self.phase, "shop_draws": self.shop_draws, "actions": self.actions,
            "ledger": self.ledger, "rounds_log": self.rounds_log, "last_opponent": self.last_opponent,
            "turn_order": self.turn_order, "turn_idx": self.turn_idx, "planning_actions": self.planning_actions,
        })

    @classmethod
    def restore(cls, saved: dict[str, Any]) -> "Lobby":
        if saved.get("schema") != SAVE_SCHEMA:
            raise LobbyError("not a lobby save")
        fx = Path(saved["fixture"])
        spec = load_lobby(fx if fx.is_absolute() else ROOT / fx, saved.get("patch") or None,
                          expected_sha256=saved["fixture_sha256"])
        lb = cls(spec, saved["seed"], overrides=saved.get("overrides"), _fresh=False)
        saved = json.loads(json.dumps(saved))
        intkeys = lambda d: {int(k): v for k, v in d.items()}  # noqa: E731
        lb.pool[:] = saved["pool"]
        for s, f in zip(lb.sessions, saved["seats"]):
            for k, v in f.items():
                setattr(s, k, v)
        lb._share_tier_stock()
        lb.hp, lb.streak, lb.alive = intkeys(saved["hp"]), intkeys(saved["streak"]), intkeys(saved["alive"])
        lb.placement, lb.last_opponent = intkeys(saved["placement"]), intkeys(saved["last_opponent"])
        lb.planning_actions = intkeys(saved["planning_actions"])
        for k in ("round", "phase", "shop_draws", "actions", "ledger", "rounds_log", "turn_order", "turn_idx"):
            setattr(lb, k, saved[k])
        if lb.conservation_errors():
            raise LobbyError("restored lobby breaks copy accounting: " + "; ".join(lb.conservation_errors()))
        return lb


def _portable(p: Path) -> str:
    """Fixture path relative to the project root when it lies inside it (saves stay valid in another checkout)."""
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def replay(spec: LobbySpec, seed: int, actions: list[dict[str, Any]],
           overrides: dict[int, str] | None = None) -> Lobby:
    """Rebuild a lobby from its full action log. Scripted actions are re-derived and must match the log."""
    lb = Lobby(spec, seed, overrides=overrides)
    for k, a in enumerate(actions):
        seat = lb.acting_seat()
        if seat is None or a["seat"] != seat or a["stage"] != lb.stage:
            raise LobbyError(f"replay diverged at action {k}: log says seat {a['seat']} at {a['stage']}, "
                             f"lobby has seat {seat} at {lb.stage}")
        if seat != spec.coach_seat:
            mine = lb.policies[seat](lb.observation(seat))
            if lb._match(seat, mine) != lb._match(seat, a):
                raise LobbyError(f"replay diverged at action {k}: seat {seat} policy chose {mine}, log has {a}")
        lb.step(a, seat)
    return lb


def coach_from_actions(actions: list[dict[str, Any]]) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """A coach that plays back a list of coach actions, then holds."""
    it = iter(actions)

    def coach(obs: dict[str, Any]) -> dict[str, Any]:
        return next(it, {"type": "hold"})
    return coach


# ---------------------------------------------------------------------------
# Counterfactual: how one opponent's purchases change the coach's shop
# ---------------------------------------------------------------------------

def _purchases(lb: Lobby, upto: int) -> list[tuple[int, str]]:
    return [(a["seat"], a["champion"]) for a in lb.actions[:upto] if a["type"] == "buy"]


def replay_log(spec: LobbySpec, seed: int, actions: list[dict[str, Any]], *, capture_draws: bool = False,
               overrides: dict[int, str] | None = None) -> Lobby:
    """Apply a logged action sequence as given (no policy re-derivation). Each action must still be legal."""
    lb = Lobby(spec, seed, overrides=overrides, capture_draws=capture_draws)
    for k, a in enumerate(actions):
        if lb.acting_seat() != a["seat"] or lb.stage != a["stage"]:
            raise LobbyError(f"log action {k} is for seat {a['seat']} at {a['stage']}, but seat {lb.acting_seat()} "
                             f"acts at {lb.stage}")
        if a["type"] == "skip":
            lb._skip_turn(a["seat"], a.get("note", ""))
        else:
            lb.step(a, a["seat"])
    return lb


def shop_effect(spec: LobbySpec, seed: int, coach: Callable[[dict[str, Any]], dict[str, Any]], seat: int,
                champion: str | None = None) -> dict[str, Any]:
    """How one opponent purchase changes the coach's later shops.

    1. Play the lobby (coach + scripted seats) and keep the full action log.
    2. Replay that exact log with one action changed: ``seat``'s first purchase (of ``champion``, if given)
       becomes a skipped turn, so the copy stays in that seat's shop and every other action, including the
       coach's, keeps its place in the turn order. Each later action must still be legal.
    3. Every shop draw uses a random stream keyed by (seed, seat, stage, draw kind, draw number), never by other
       seats' actions, so the coach's n-th draw uses the same random numbers in both runs. Any difference in its
       offers comes only from the shared pool, and the pool differs only through the skipped purchase: the
       copy that was bought stays out of the pool; unbought, it returns at that seat's next refresh.
    """
    base = Lobby(spec, seed, capture_draws=True)
    base.run(coach)
    log = base.actions
    idx = next((k for k, a in enumerate(log) if a["seat"] == seat and a["type"] == "buy"
                and (champion is None or a["champion"] == champion)), None)
    if idx is None:
        raise LobbyError(f"seat {seat} made no purchase" + (f" of {champion}" if champion else "") + f" with seed {seed}")
    alt_log = log[:idx] + [{"stage": log[idx]["stage"], "seat": seat, "type": "skip",
                            "note": f"counterfactual: does not buy {log[idx]['champion']}"}] + log[idx + 1:]
    alt = replay_log(spec, seed, alt_log, capture_draws=True)
    same = replay_log(spec, seed, log, capture_draws=True)
    assert norm_result(same) == norm_result(base), "log replay must reproduce the scripted run"
    c = spec.coach_seat
    da = [d for d in base.draw_log if d["seat"] == c]
    db = {(d["stage"], d["label"], d["k"]): d for d in alt.draw_log if d["seat"] == c}
    first = None
    for d in da:
        key = (d["stage"], d["label"], d["k"])
        if key in db and d["offers"] != db[key]["offers"]:
            first = (d, db[key])
            break
    removed = log[idx]
    out: dict[str, Any] = {
        "seed": seed, "coach_seat": c, "removed_purchase": {"action_index": idx, **removed},
        "coach_draws_compared": sum(1 for d in da if (d["stage"], d["label"], d["k"]) in db), "first_difference": None,
        "pool_difference_at_end": {base.ids[i]: {"with_purchase": base.pool[i], "without": alt.pool[i]}
                                   for i in range(len(base.ids)) if base.pool[i] != alt.pool[i]},
        "logs": {"with_purchase": log, "without_purchase": alt_log},
    }
    if first is not None:
        x, y = first
        pool_diff = {base.ids[i]: {"with_purchase": x["pool_before"][i], "without": y["pool_before"][i]}
                     for i in range(len(base.ids)) if x["pool_before"][i] != y["pool_before"][i]}
        slots = [i for i, (p, q) in enumerate(zip(x["offers"], y["offers"])) if p != q]
        out["first_difference"] = {
            "draw": {"stage": x["stage"], "kind": x["label"], "number": x["k"], "action_index": x["action_index"]},
            "coach_offers": {"with_purchase": x["offers"], "without": y["offers"]}, "slots_changed": slots,
            "pool_before_draw_differs": pool_diff,
        }
    champ = removed["champion"]
    back = next((e for e in alt.ledger if e["seat"] == seat and e["seq"] > 0 and champ in (e.get("released") or [])
                 and e["kind"] in ("refresh", "free_shop")), None)
    out["unbought_copy_returned_to_pool"] = (None if back is None else
                                             {"stage": back["stage"], "when": back["when"], "kind": back["kind"],
                                              "ledger_seq": back["seq"]})
    out["results"] = {"with_purchase": norm_result(base), "without_purchase": norm_result(alt)}
    return out


def norm_result(lb: Lobby) -> dict[str, Any]:
    return json.loads(json.dumps(lb.result()))
