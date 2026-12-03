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

Calendar mode (a fixture with ``"calendar"``): the lobby follows an explicit round calendar (PvP, PvE and
selection rounds, from ``calendars/``) to its cutoff, ending early when one seat remains. PvE and selection
rounds have no sourced 19.1 rules here, so their outcomes come from the fixture's ``scenario_outcomes`` and
every record carries that provenance. With ``"field_mode": "fielded"`` only units the seat actually placed on
its board fight: seats move units with ``field`` and ``bench`` actions, onto the roster hexes only. Fixtures
without a calendar keep the original two-round behaviour and output exactly.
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
from .engine import RandomChooser, Session, UnresolvedRule, compile_branch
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


# Coach plans that differ only in what they do at 4-5 (otherwise the same Ahri-first play).
COACH_PLANS = {
    "ahri_roll_4_5": dataclasses.replace(SEATS["seat6_ahri_contest"], name="ahri_roll_4_5",
                                         description="At 4-5: roll to 10 gold for the third Ahri. Afterwards: buy Ahri when "
                                                     "offered, field, level 8 at 4-1+, never roll."),
    "ahri_hold_4_5": dataclasses.replace(SEATS["seat6_ahri_contest"], name="ahri_hold_4_5", roll_from=None,
                                         roll_until=None,
                                         description="At 4-5: hold (no refresh). Afterwards: the same as ahri_roll_4_5."),
}


def _hold_policy(obs: dict[str, Any]) -> dict[str, Any]:
    return next(a for a in obs["legal_actions"] if a["type"] == "hold")


def policy_by_name(name: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """'hold' (never acts), a coach plan from COACH_PLANS, or a seat configuration from opponent_policies.SEATS."""
    if name == "hold":
        return _hold_policy
    if name in COACH_PLANS:
        return make_policy(COACH_PLANS[name])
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


ROUND_TYPES = ("pvp", "pve", "selection")


@dataclass
class RoundSpec:
    stage: str
    type: str
    planning: bool
    economy_on_entry: bool
    streak: str  # "updates" | "unchanged"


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
    calendar: list[RoundSpec] = dataclasses.field(default_factory=list)
    calendar_meta: dict[str, Any] | None = None   # None: legacy two-round fixture (no calendar)
    field_mode: str = "auto_lineup"
    scenario_outcomes: dict[str, Any] = dataclasses.field(default_factory=dict)
    item_profile: dict[str, Any] | None = None    # None: parent rules (items are inert labels)
    item_bench0: dict[int, list[str]] = dataclasses.field(default_factory=dict)


ITEM_PROFILES_PATH = ROOT / "rulesets" / "item_profiles_v3.json"


def item_profile(name: str) -> dict[str, Any]:
    """A named opt-in item profile from rulesets/item_profiles_v3.json, with its id."""
    doc = json.loads(ITEM_PROFILES_PATH.read_text(encoding="utf-8"))
    if name not in doc["profiles"]:
        raise LobbyError(f"unknown item profile {name!r}; known: {', '.join(sorted(doc['profiles']))}")
    return {"id": name, **doc["profiles"][name]}


def _load_calendar(doc: dict[str, Any], base: Path) -> tuple[list[RoundSpec], str, dict[str, Any] | None]:
    if "calendar" not in doc:
        cal = [RoundSpec(st, "pvp", True, True, "updates") for st in doc["rounds"]]
        return cal, doc["cutoff"], None
    ref = doc["calendar"]
    meta = json.loads((base / ref).read_text(encoding="utf-8")) if isinstance(ref, str) else copy.deepcopy(ref)
    if meta.get("schema") != "tft-set19-calendar/1":
        raise LobbyError("calendar schema must be tft-set19-calendar/1")
    types = meta["round_types"]
    for t in types:
        if t not in ROUND_TYPES:
            raise LobbyError(f"calendar: unknown round type {t!r}")
    start = doc.get("start", meta["rounds"][0]["stage"])
    stages = [r["stage"] for r in meta["rounds"]]
    if start not in stages:
        raise LobbyError(f"start stage {start} is not in the calendar")
    cal = []
    for r in meta["rounds"][stages.index(start):]:
        t = types[r["type"]]
        cal.append(RoundSpec(r["stage"], r["type"], bool(t["planning"]), bool(t["economy_on_entry"]), t["streak"]))
    if not cal[0].planning:
        raise LobbyError("the first calendar round must have a planning phase")
    meta = {**meta, "source": ref if isinstance(ref, str) else "inline"}
    return cal, meta["cutoff"], meta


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
    cal, cutoff, meta = _load_calendar(doc, base)
    field_mode = doc.get("field_mode", "auto_lineup")
    if field_mode not in ("auto_lineup", "fielded"):
        raise LobbyError(f"field_mode must be auto_lineup or fielded, got {field_mode!r}")
    if field_mode == "fielded":
        for s in seats_doc:
            roles: dict[str, int] = {}
            for h in s["holdings"]:
                if h["location"] != "board":
                    continue
                if h["champion"] not in COMBAT_ROSTER:
                    raise LobbyError(f"seat {s['seat']}: {h['champion']} is on the board but outside the combat roster")
                if h["champion"] in KDA and int(h["star"]) >= 3:
                    raise LobbyError(f"seat {s['seat']}: a K/DA 3-star cannot be fielded (trait not modelled)")
                role = COMBAT_ROSTER[h["champion"]]["role"]
                roles[role] = roles.get(role, 0) + int(h.get("count", 1))
                if roles[role] > 1:
                    raise LobbyError(f"seat {s['seat']}: more than one {role} on the board")
    profile = item_profile(doc["item_profile"]) if doc.get("item_profile") else None
    item_bench0 = {}
    for s in seats_doc:
        bench = s.get("item_bench") or []
        if not isinstance(bench, list) or not all(isinstance(x, str) for x in bench):
            raise LobbyError(f"seat {s['seat']}: item_bench must be a list of item names")
        if bench:
            item_bench0[s["seat"]] = list(bench)
        held = [h for h in s["holdings"] if int(h.get("items", 0) or 0)]
        if held and profile is None:
            continue  # parent rules: item counts on units are inert state
        if profile is not None:
            n = sum(int(h.get("count", 1)) * int(h.get("items", 0) or 0) for h in held)
            if n > profile["max_equipped_per_seat"] or any(h["champion"] not in COMBAT_ROSTER for h in held):
                raise LobbyError(f"seat {s['seat']}: at most {profile['max_equipped_per_seat']} equipped "
                                 f"{profile['component']} per seat, on a combat roster unit")
    outcomes = dict(doc.get("scenario_outcomes") or {})
    for r in cal:
        if r.type in ("pve", "selection"):
            o = outcomes.get(r.stage)
            if not o or not o.get("provenance"):
                raise LobbyError(f"{r.stage} is a {r.type} round with no sourced rule: give scenario_outcomes"
                                 f"[{r.stage!r}] with a provenance label")
        elif r.stage in outcomes:
            raise LobbyError(f"scenario_outcomes[{r.stage!r}]: {r.stage} is a {r.type} round, settled by combat")
    return LobbySpec(
        name=doc.get("name", p.stem), description=doc.get("description", ""), path=p,
        sha256=digest, patch=patch, seats=seats, cps=cps, rounds=[r.stage for r in cal],
        cutoff=cutoff, coach_seat=coach, timing_profile=doc.get("timing_profile", "live"),
        rules={k: v["value"] for k, v in rules_doc["rules"].items()},
        rule_status={k: v["status"] for k, v in rules_doc["rules"].items()},
        assumptions=dict(doc.get("assumptions") or {}), calendar=cal, calendar_meta=meta, field_mode=field_mode,
        scenario_outcomes=outcomes, item_profile=profile, item_bench0=item_bench0,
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
        self.items: dict[int, list[str]] = {s.seat: list(spec.item_bench0.get(s.seat, [])) for s in spec.seats}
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
    def round_spec(self) -> RoundSpec | None:
        return self.spec.calendar[self.round] if self.round < len(self.spec.calendar) else None

    @property
    def calendar_mode(self) -> bool:
        return self.spec.calendar_meta is not None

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
        """The combat lineup. Fielded mode: the units on the board, on their roster hexes (frontline first).
        Auto-lineup mode (legacy): best Taric on (1,4), best carry on (1,3), from all holdings."""
        if self.spec.field_mode == "fielded":
            board = [u for u in self._units(seat) if u["location"] == "board" and u["champion"] in COMBAT_ROSTER
                     and not (u["champion"] in KDA and u["star"] >= 3)]
            board.sort(key=lambda u: (COMBAT_ROSTER[u["champion"]]["role"] != "frontline",))
            return [{"champion": u["champion"], "star": u["star"], "row": COMBAT_ROSTER[u["champion"]]["hex"][0],
                     "col": COMBAT_ROSTER[u["champion"]]["hex"][1], **self._bonus(u)} for u in board]
        units = [u for u in self._units(seat) if u["champion"] in COMBAT_ROSTER]
        front = sorted((u for u in units if COMBAT_ROSTER[u["champion"]]["role"] == "frontline"),
                       key=lambda u: -u["star"])
        carries = sorted((u for u in units if COMBAT_ROSTER[u["champion"]]["role"] == "carry"
                          and not (u["champion"] in KDA and u["star"] >= 3)),
                         key=lambda u: (-u["star"], COMBAT_ROSTER[u["champion"]]["carry_rank"]))
        out = []
        for u in (front[:1] + carries[:1]):
            row, col = COMBAT_ROSTER[u["champion"]]["hex"]
            out.append({"champion": u["champion"], "star": u["star"], "row": row, "col": col, **self._bonus(u)})
        return out

    def _bonus(self, unit: dict[str, Any]) -> dict[str, Any]:
        """The holder's combat bonus under the item profile (an empty dict under the parent rules)."""
        prof = self.spec.item_profile
        if not prof or not unit["items"]:
            return {}
        return {"item": prof["component"], "bonus_hp": prof["bonus"].get("hp", 0)}

    def _board(self, lineup: list[dict[str, Any]], name: str) -> Board:
        return Board(name, [Placement(u["champion"], u["star"], u["row"], u["col"], f"{u['champion']}",
                                      bonus_hp=u.get("bonus_hp", 0)) for u in lineup])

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
                "item_bench": list(self.items[seat]),
                **({"equipment": self.equipment(seat)} if self.spec.item_profile else {})}

    def snapshot(self, seat: int) -> dict[str, Any]:
        """Diagnostic state for logs, saves and results (not given to policies)."""
        return {"seat": seat, **self._player_state(seat), "combat_lineup": self.lineup(seat)}

    # ---- items (opt-in profile) -------------------------------------------
    def _holder(self, seat: int) -> list | None:
        """The unit holding the seat's pilot component (unit item count > 0), under an item profile."""
        if not self.spec.item_profile:
            return None
        return next((u for u in self.sessions[seat].units if u[3] > 0), None)

    def equipment(self, seat: int) -> dict[str, Any]:
        """The seat's visible equipment state under the item profile (part of its own player view)."""
        prof = self.spec.item_profile
        comp = prof["component"]
        h = self._holder(seat)
        return {"profile": prof["id"], "component": comp, "loose": self.items[seat].count(comp),
                "holder": None if h is None else {"champion": self.ids[h[0]], "star": h[1], "location": h[2]},
                "bonus": dict(prof["bonus"]), "inert": sum(1 for x in self.items[seat] if x != comp)}

    def _equip_actions(self, seat: int, snap: dict[str, Any]) -> list[dict[str, Any]]:
        prof = self.spec.item_profile
        if not prof or prof["component"] not in self.items[seat] or self._holder(seat) is not None:
            return []
        acts = []
        for loc in ("board", "bench"):
            for k, u in enumerate(snap[loc]):
                if u["champion"] in COMBAT_ROSTER and not (u["champion"] in KDA and u["star"] >= 3) and not u["items"]:
                    acts.append({"type": "equip", "location": loc, "index": k, "champion": u["champion"],
                                 "star": u["star"], "item": prof["component"]})
        return acts

    def _maybe_auto_equip(self) -> None:
        """Scenario policy of the item profile: when a seat takes its turn holding a loose pilot component and
        no equipped one, equip it to the fielded frontline if there is one. Logged as an ordinary action with
        ``auto``; the seat keeps its turn, pays nothing and no RNG is drawn."""
        prof = self.spec.item_profile
        if not prof or prof.get("auto_equip") != "fielded_frontline" or self.phase != "planning":
            return
        seat = self.acting_seat()
        if seat is None:
            return
        snap = self.snapshot(seat)
        for a in self._equip_actions(seat, snap):
            if a["location"] == "board" and COMBAT_ROSTER[a["champion"]]["role"] == "frontline":
                self._equip(seat, a, auto=True)
                return

    def _equip(self, seat: int, action: dict[str, Any], *, auto: bool = False) -> None:
        a = self._match(seat, action)  # validates ownership, a loose copy and the recipient before any change
        s = self.sessions[seat]
        comp = self.spec.item_profile["component"]
        pos = self._unit_pos(seat, a["location"], a["index"])
        u = s.units[pos]
        self.items[seat].remove(comp)
        u[3] = 1
        self.actions.append({"stage": self.stage, "seat": seat, **a, "champion": self.ids[u[0]], "star": u[1],
                             "item": comp, **({"auto": True} if auto else {})})
        self._log(seat, "planning", "equip", 0, item=comp, champion=self.ids[u[0]], star=u[1], location=u[2],
                  auto=auto)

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
        obs["fielded_board"] = [{k: v for k, v in dataclasses.asdict(p).items()
                                 if k != "bonus_hp" or self.spec.item_profile}
                                for p in self._board(self.lineup(seat), "fielded").units]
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
        if s.level < cp.max_level and s.gold >= cp.xp_cost and cp.xp_next.get(s.level) is not None:
            acts.append({"type": "buy_xp"})
        acts.append({"type": "unlock"} if s.locked else {"type": "lock"})
        if self.spec.field_mode == "fielded":
            acts.extend(self._field_actions(seat, snap))
        acts.extend(self._equip_actions(seat, snap))
        return acts

    def _field_actions(self, seat: int, snap: dict[str, Any]) -> list[dict[str, Any]]:
        """Fielded mode: put a roster unit on its role's hex (swapping out the unit there), or take one off."""
        s = self.sessions[seat]
        on_board = {COMBAT_ROSTER[u["champion"]]["role"]: u for u in snap["board"] if u["champion"] in COMBAT_ROSTER}
        acts = []
        for k, u in enumerate(snap["bench"]):
            c = u["champion"]
            if c not in COMBAT_ROSTER or (c in KDA and u["star"] >= 3):
                continue
            role = COMBAT_ROSTER[c]["role"]
            here = on_board.get(role)
            if here is None and len(snap["board"]) >= s.level:
                continue
            acts.append({"type": "field", "index": k, "champion": c, "star": u["star"],
                         "hex": list(COMBAT_ROSTER[c]["hex"]),
                         "replaces": None if here is None else {"champion": here["champion"], "star": here["star"]}})
        if s.bench_free >= 1:
            for k, u in enumerate(snap["board"]):
                acts.append({"type": "bench", "index": k, "champion": u["champion"], "star": u["star"]})
        return acts

    IDENTIFYING = {"buy": ("slot",), "sell": ("location", "index"), "field": ("index",), "bench": ("index",),
                   "equip": ("location", "index")}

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
        entry = {"stage": self.stage, "order": list(self.turn_order),
                 "opening": {i: self.snapshot(i) for i in self.live()}}
        if self.calendar_mode:
            entry = {"stage": self.stage, "type": self.round_spec.type, **{k: v for k, v in entry.items() if k != "stage"}}
        self.rounds_log.append(entry)
        self._maybe_auto_equip()

    def step(self, action: dict[str, Any], seat: int | None = None) -> None:
        """Apply one action for the acting seat (the coach, when called from outside)."""
        seat = self.acting_seat() if seat is None else seat
        if self.phase != "planning" or seat != self.acting_seat():
            raise LobbyError(f"seat {seat} cannot act now (acting: {self.acting_seat()}, phase {self.phase})")
        if action.get("type") == "equip":
            self._equip(seat, action)  # keeps the turn: no planning-action count, no gold, no RNG
            return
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
            champ, star, held = s.units[pos][0], s.units[pos][1], s.units[pos][3]
            refund = s.sell_unit(pos)
            self._log(seat, "planning", "sell", refund, champion=self.ids[champ], star=star, copies_returned=3 ** (star - 1))
            if held and self.spec.item_profile:  # the holder departs: its component returns to the item bench
                self.items[seat].append(self.spec.item_profile["component"])
                self._log(seat, "planning", "unequip", 0, item=self.spec.item_profile["component"],
                          champion=self.ids[champ], star=star, reason="holder sold")
        elif t == "buy_xp":
            lv, xp = s.level, s.xp
            s.gold -= cp.xp_cost
            s.spend_xp += cp.xp_cost
            _add_xp(s, cp.xp_amount)
            self._log(seat, "planning", "buy_xp", -cp.xp_cost, level=[lv, s.level], xp=[xp, s.xp])
        elif t in ("lock", "unlock"):
            s.locked = t == "lock"
            self._log(seat, "planning", t)
        elif t == "field":
            pos = self._unit_pos(seat, "bench", a["index"])
            u = s.units[pos]
            role = COMBAT_ROSTER[self.ids[u[0]]]["role"]
            out = next((x for x in s.units if x[2] == "board" and self.ids[x[0]] in COMBAT_ROSTER
                        and COMBAT_ROSTER[self.ids[x[0]]]["role"] == role), None)
            if out is not None:
                out[2] = "bench"
            else:
                s.bench_free += 1
            u[2] = "board"
            self._log(seat, "planning", "field", champion=self.ids[u[0]], star=u[1],
                      hex=list(COMBAT_ROSTER[self.ids[u[0]]]["hex"]),
                      replaced=None if out is None else {"champion": self.ids[out[0]], "star": out[1]})
        elif t == "bench":
            pos = self._unit_pos(seat, "board", a["index"])
            u = s.units[pos]
            u[2] = "bench"
            s.bench_free -= 1
            self._log(seat, "planning", "bench", champion=self.ids[u[0]], star=u[1])
        if t == "hold":
            self.turn_order.pop(self.turn_idx)
            if self.turn_order:
                self.turn_idx %= len(self.turn_order)
            else:
                self._resolve_round()
        else:
            self.turn_idx = (self.turn_idx + 1) % len(self.turn_order)
        self._maybe_auto_equip()

    def _skip_turn(self, seat: int, note: str) -> None:
        """Counterfactual analysis only: the seat uses its turn without acting (not a player action)."""
        if self.phase != "planning" or seat != self.acting_seat():
            raise LobbyError(f"seat {seat} cannot skip now")
        self.actions.append({"stage": self.stage, "seat": seat, "type": "skip", "note": note})
        self.turn_idx = (self.turn_idx + 1) % len(self.turn_order)
        self._maybe_auto_equip()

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

    def _settle_pvp(self, used: dict[str, str]) -> dict[str, Any]:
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
        return {"pairings": [list(p) for p in pairs], "ghost": list(ghost) if ghost else None,
                "pairing_attempt": self._pairing_attempt, "fights": fights}

    def _outcome(self, stage: str, seat: int) -> dict[str, Any]:
        spec = self.spec.scenario_outcomes[stage]
        o = dict(spec.get("default") or {})
        o.update((spec.get("seats") or {}).get(str(seat), {}))
        return o

    def _grant_copy(self, seat: int, cid: str, why: str) -> str:
        """Move one copy from the shared pool to a seat (scenario reward or selection pick)."""
        if cid not in self.index:
            raise LobbyError(f"{why}: unknown champion {cid!r}")
        c = self.index[cid]
        s = self.sessions[seat]
        if self.pool[c] < 1:
            return "unavailable: no copy left in the pool"
        if not H.can_place(s.units, s.bench_free, c, s.cp.combine_free):
            return "not taken: no bench slot and no combine"
        s._take(c, 1)
        s.bench_free = H.add_copy(s.units, s.bench_free, c)
        return "taken from the pool"

    def _settle_pve(self, used: dict[str, str]) -> dict[str, Any]:
        stage = self.stage
        spec = self.spec.scenario_outcomes[stage]
        rows = []
        for seat in self.live():
            o = self._outcome(stage, seat)
            result = o.get("result")
            if result not in ("win", "loss"):
                raise LobbyError(f"{stage} seat {seat}: PvE outcome needs result win or loss")
            if result == "loss" and "hp_loss" not in o:
                raise LobbyError(f"{stage} seat {seat}: a PvE loss needs hp_loss")
            loss = int(o.get("hp_loss", 0)) if result == "loss" else 0
            hp0 = self.hp[seat]
            self.hp[seat] -= loss
            self._log(seat, "combat", "pve_result", 0, result=result, hp=[hp0, self.hp[seat]],
                      provenance=spec["provenance"])
            rw = o.get("rewards") or {}
            granted = []
            if rw.get("gold"):
                self.sessions[seat].gold += int(rw["gold"])
                self._log(seat, "combat", "pve_reward_gold", int(rw["gold"]), provenance=spec["provenance"])
            for item in rw.get("items", []):
                self.items[seat].append(item)
            for cid in rw.get("champions", []):
                granted.append({"champion": cid, "status": self._grant_copy(seat, cid, f"{stage} reward")})
            if rw.get("items") or granted:
                self._log(seat, "combat", "pve_reward", 0, items=list(rw.get("items", [])), champions=granted,
                          provenance=spec["provenance"])
            rows.append({"seat": seat, "result": result, "hp_before": hp0, "hp_after": self.hp[seat],
                         "hp_change": -loss, "rewards": rw, "champions_granted": granted,
                         "streak_after": dict(self.streak[seat])})
        return {"provenance": spec["provenance"], "outcomes": rows,
                "streak": "unchanged (calendar round type pve)"}

    def _settle_selection(self) -> dict[str, Any]:
        stage = self.stage
        spec = self.spec.scenario_outcomes[stage]
        order = sorted(self.live(), key=lambda i: (self.hp[i], i))  # lowest HP picks first (assumption)
        picks = []
        for seat in order:
            o = self._outcome(stage, seat)
            cid = o.get("champion")
            status = "no pick" if cid is None else self._grant_copy(seat, cid, f"{stage} selection")
            if o.get("item"):
                self.items[seat].append(o["item"])
            self._log(seat, "selection", "selection_pick", 0, champion=cid, item=o.get("item"), status=status,
                      provenance=spec["provenance"])
            picks.append({"seat": seat, "champion": cid, "item": o.get("item"), "status": status})
        return {"provenance": spec["provenance"], "pick_order": order,
                "pick_order_rule": "lowest HP first, then seat number (assumption)", "picks": picks}

    def _eliminate(self, used: dict[str, str]) -> list[dict[str, Any]]:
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
        return eliminated

    def _round_start_economy(self, used: dict[str, str]) -> None:
        for i in self.live():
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
            applied = _add_xp(s, int(self._rule("auto_xp_per_round", used)))
            self._log(i, "round_start", "auto_xp", 0, level=[lv, s.level], xp=[xp, s.xp],
                      **({} if applied else {"note": f"no XP bar for level {s.level} in the ruleset; XP held, not applied"}))

    def _new_shops(self, used: dict[str, str]) -> None:
        self._rule("shop_lock", used)
        for i in self._rotation(self.round):  # shared pool: free shops drawn in turn order
            s = self.sessions[i]
            if s.locked:
                s.locked = False
                self._log(i, "round_start", "shop_kept_locked", 0, shop=[self._id(c) for c in s.shop])
            else:
                old = self._draw(i, "free", paid=False)
                self._log(i, "round_start", "free_shop", 0, released=old, shop=[self._id(c) for c in s.shop])

    def _finish(self, entry: dict[str, Any], record: dict[str, Any], used: dict[str, str]) -> None:
        record["rules_used"] = dict(sorted(used.items()))
        record["after"] = {i: self.snapshot(i) for i in range(8)}
        record["conservation_errors"] = self.conservation_errors()
        entry["settlement"] = record

    def _resolve_round(self) -> None:
        """Settle the round whose planning just ended, then move through the calendar to the next planning
        round (settling selection rounds on the way), the cutoff, or the end of the game."""
        stage = self.stage
        rs = self.round_spec
        entry = self.rounds_log[-1]
        self._settling = stage
        used: dict[str, str] = {}
        try:
            if rs.type == "pvp":
                record = {"stage": stage, **self._settle_pvp(used)}
            else:
                record = {"stage": stage, "type": rs.type, **self._settle_pve(used)}
            record["eliminated"] = self._eliminate(used)
            if self.calendar_mode and "type" not in record:
                record = {"stage": stage, "type": rs.type, **{k: v for k, v in record.items() if k != "stage"}}
            while True:
                live = self.live()
                if len(live) <= 1:
                    for i in live:
                        self.placement[i] = 1
                    self.phase = "done"
                    record["winner"] = live[0] if live else None
                    if self.calendar_mode:
                        record["ended_early"] = f"one seat left after {self._settling}"
                    self._finish(entry, record, used)
                    return
                nxt = self.spec.calendar[self.round + 1] if self.round + 1 < len(self.spec.calendar) else None
                economy = nxt is None or nxt.economy_on_entry
                if economy:
                    self._round_start_economy(used)
                self.round += 1
                if economy:
                    self._new_shops(used)
                if nxt is None:
                    self.phase = "done"
                    self._finish(entry, record, used)
                    return
                if nxt.planning:
                    self.phase = "planning"
                    self._finish(entry, record, used)
                    break
                # a round without planning (selection): settle it now, then continue the calendar
                self._finish(entry, record, used)
                self._settling = self.stage
                used = {}
                entry = {"stage": self.stage, "type": nxt.type, "order": [], "opening": {i: self.snapshot(i) for i in self.live()}}
                self.rounds_log.append(entry)
                record = {"stage": self.stage, "type": nxt.type, **self._settle_selection(), "eliminated": []}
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
            **({"calendar": {"source": self.spec.calendar_meta["source"], "status": self.spec.calendar_meta.get("status"),
                             "rounds": [dataclasses.asdict(r) for r in self.spec.calendar], "cutoff": self.spec.cutoff},
                "field_mode": self.spec.field_mode,
                "scenario_outcome_provenance": {k: v["provenance"] for k, v in self.spec.scenario_outcomes.items()},
                "standing": self.standing()} if self.calendar_mode else {}),
        }

    def standing(self) -> list[dict[str, Any]]:
        """Final placements for eliminated seats; survivors ranked by HP (ties: seat) and marked provisional."""
        alive = sorted(self.live(), key=lambda i: (-self.hp[i], i))
        rows = [{"seat": i, "place": k + 1, "hp": self.hp[i], "status": "winner" if self.placement.get(i) == 1
                 else "alive (provisional, by HP)"} for k, i in enumerate(alive)]
        out = sorted((i for i in range(8) if not self.alive[i]), key=lambda i: self.placement[i])
        rows += [{"seat": i, "place": self.placement[i], "hp": self.hp[i], "status": "eliminated"} for i in out]
        return rows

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
            "items": self.items,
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
        lb.items = intkeys(saved.get("items") or {str(i): [] for i in range(8)})
        for k in ("round", "phase", "shop_draws", "actions", "ledger", "rounds_log", "turn_order", "turn_idx"):
            setattr(lb, k, saved[k])
        if lb.conservation_errors():
            raise LobbyError("restored lobby breaks copy accounting: " + "; ".join(lb.conservation_errors()))
        return lb


def _add_xp(s: Session, amount: int) -> bool:
    """Add XP. The 19.1 ruleset has no XP bar above level 9 -> 10, so a seat at level 10 gains no further XP
    and XP left over when it reaches 10 is held, not converted. Returns False when XP could not be applied."""
    if s.cp.xp_next.get(s.level) is None:
        return False
    try:
        s.add_xp(amount)
    except UnresolvedRule:
        # add_xp credited the gain and carried the excess into the level with no XP bar.
        if s.cp.xp_next.get(s.level) is not None:
            raise
    return True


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
        if a.get("auto"):  # the item profile's automatic equip: the lobby re-creates it and it must agree
            if k >= len(lb.actions) or lb.actions[k] != a:
                raise LobbyError(f"replay diverged at action {k}: automatic {a} was not re-created")
            continue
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
        if a.get("auto"):
            if k >= len(lb.actions) or lb.actions[k] != a:
                raise LobbyError(f"log action {k}: automatic {a} was not re-created")
            continue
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


# ---------------------------------------------------------------------------
# A coach choice at one stage and its effect later
# ---------------------------------------------------------------------------

def coach_timeline(lb: Lobby) -> list[dict[str, Any]]:
    """The coach seat round by round: result, HP, gold, level and fielded lineup after each settlement."""
    c = lb.spec.coach_seat
    rows = []
    for rd in lb.rounds_log:
        st = rd.get("settlement")
        if not st:
            continue
        after = st["after"].get(c) or st["after"].get(str(c))
        result = None
        for f in st.get("fights", []):
            for o in f["outcomes"]:
                if o["seat"] == c:
                    result = (o["result"] + (f" vs ghost of {f['ghost_of']}" if "ghost_of" in f else
                                             f" vs seat {f['red'] if f['blue'] == c else f['blue']}"))
        for o in st.get("outcomes", []):
            if o["seat"] == c:
                result = f"{o['result']} (PvE, scenario outcome)"
        for pk in st.get("picks", []):
            if pk["seat"] == c:
                result = f"picks {pk['champion']} ({pk['status']})"
        out = [e for e in st.get("eliminated", []) if e["seat"] == c]
        rows.append({"stage": rd["stage"], "type": rd.get("type", "pvp"), "result": result,
                     "hp": after["hp"], "gold": after["gold"], "level": after["level"],
                     "lineup": [f"{u['champion']} {u['star']}*" for u in after["combat_lineup"]],
                     "eliminated": out[0]["placement"] if out else None,
                     "alive": not any(e["seat"] == c for r2 in lb.rounds_log[:lb.rounds_log.index(rd) + 1]
                                      for e in (r2.get("settlement") or {}).get("eliminated", []))})
    return rows


def choice_effect(spec: LobbySpec, seed: int, plan_a: str, plan_b: str) -> dict[str, Any]:
    """Run the same lobby and seed twice with two coach plans and line up the coach's rounds."""
    runs = {}
    for plan in (plan_a, plan_b):
        lb = Lobby(spec, seed)
        lb.run(policy_by_name(plan))
        runs[plan] = lb
    c = spec.coach_seat
    tl = {k: coach_timeline(v) for k, v in runs.items()}
    first_actions = {k: [{x: a[x] for x in ("type", "slot", "champion") if x in a} for a in v.actions
                         if a["seat"] == c and a["stage"] == spec.calendar[0].stage] for k, v in runs.items()}
    standing = {k: next(x for x in v.standing() if x["seat"] == c) for k, v in runs.items()}
    diffs = []
    for ra, rb in zip(tl[plan_a], tl[plan_b]):
        d = {k: (ra[k], rb[k]) for k in ("result", "hp", "gold", "level", "lineup", "alive") if ra[k] != rb[k]}
        if d:
            diffs.append({"stage": ra["stage"], **d})
    return {"seed": seed, "plans": [plan_a, plan_b], "coach_seat": c,
            "plan_descriptions": {p: (COACH_PLANS[p].description if p in COACH_PLANS else p) for p in (plan_a, plan_b)},
            "first_stage_actions": first_actions, "timelines": tl, "differences": diffs, "standing": standing,
            "results": {k: norm_result(v) for k, v in runs.items()}}
