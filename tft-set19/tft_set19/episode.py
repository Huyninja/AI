"""Headless two-round episode: planning at 4-5 through settlement of 4-6, stopping at entry to 4-7.

The player sees its own observation and chooses one legal action at a time (hold, refresh, buy,
buy XP, lock, unlock). ``hold`` ends planning: the fielded board is derived from the holdings,
the round's scripted opponent is fought with the supported combat resolver, and the round is
settled. Settlement is recorded once per round and is idempotent.

Randomness, all derived from (seed, episode) so that save/restore needs only counters:

* shop number ``k`` drawn during round ``stage`` uses ``random.Random`` seeded from
  sha256("tft-set19-episode|seed|episode|stage|shop k"), through the shop engine's own draw code;
* the round-``r`` fight uses the combat stream ``(seed, trial = 10 * episode + r)``, the same
  material as ``fight --seed S --trial T``.

Two policies run on the same (seed, episode) therefore share every stream position they both reach.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import holdings as H
from .combat.board import Board, Placement, board_from_dict, load_board
from .combat.data import load_rules, load_units
from .combat.sim import run_fight
from .engine import RandomChooser, Session, compile_branch
from .scenario import ScenarioError, Target, deep_merge, load_raw, scenario_from_raw, validate_scenario

SCHEMA = "tft-set19-episode/1"
SAVE_SCHEMA = "tft-set19-episode-save/1"
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RULES = ROOT / "rulesets" / "episode_rules_19_1.json"


class EpisodeError(ValueError):
    pass


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@dataclass
class RoundSpec:
    stage: str
    opponent: Board
    opponent_file: str


@dataclass
class EpisodeSpec:
    name: str
    description: str
    path: Path
    sha256: str
    variant: str
    patch: dict[str, Any]
    scenario: Any
    cp: Any
    rounds: list[RoundSpec]
    cutoff: str
    start_hp: int
    start_streak: dict[str, Any]
    item_bench: list[str]
    formation: dict[str, list[tuple[int, int]]]
    timing_profile: str
    rules: dict[str, Any]
    rule_status: dict[str, str]
    overrides: dict[str, Any]
    target: str
    goal: int
    tracked: list[str]
    assumptions: dict[str, str]
    fixture_notes: list[str] = field(default_factory=list)


def load_rules_doc(path: str | Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or DEFAULT_RULES).read_text(encoding="utf-8"))


def load_episode(path: str | Path, variant: str = "base", patch: dict[str, Any] | None = None) -> EpisodeSpec:
    """Load an episode fixture. ``patch`` is deep-merged into the fixture document (tests, what-ifs)."""
    p = Path(path).resolve()
    raw_bytes = p.read_bytes()
    doc = json.loads(raw_bytes.decode("utf-8"))
    if doc.get("schema") != SCHEMA:
        raise EpisodeError(f"{p.name}: schema must be {SCHEMA!r}")
    patch = copy.deepcopy(patch or {})
    if patch:
        doc = deep_merge(doc, patch)
    base = p.parent
    ep = copy.deepcopy(doc["episode"])
    var_specs = {v["name"]: v for v in doc.get("variants", [])}
    if variant != "base":
        if variant not in var_specs:
            raise EpisodeError(f"unknown variant {variant!r}; available: base, {', '.join(var_specs) or 'none'}")
        ep = deep_merge(ep, var_specs[variant].get("episode_set") or {})

    scen_raw, scen_path, _ = load_raw(base / doc["scenario"])
    patched = deep_merge(scen_raw, doc.get("scenario_patch") or {})
    # the episode's variants replace the scenario's: each may set scenario fields and add opponent copies
    # the scenario's branch plans and deadline checks do not apply to an episode: one neutral branch remains
    patched["branches"] = [{"name": "episode", "description": "episode target (plan unused)",
                            "target": {"champion": ep["target"]["champion"],
                                       "owned_copies_goal": int(ep["target"]["owned_copies_goal"])}, "plan": []}]
    patched["variants"] = [{k: v for k, v in s.items() if k in ("name", "description", "set", "add_opponents_held")}
                           for s in doc.get("variants", [])]
    try:
        sc = scenario_from_raw(patched, path=scen_path, sha256=_sha(patched), variant=variant, branch_checks=False)
    except ScenarioError as exc:
        raise EpisodeError(f"episode scenario is invalid: {exc}") from exc
    errors, _warnings = validate_scenario(sc, branch_checks=False)
    if errors:
        raise EpisodeError("episode scenario is invalid:\n  - " + "\n  - ".join(errors))
    if not sc.branches:
        raise EpisodeError("the scenario needs one branch (its plan is not used)")
    target = ep["target"]["champion"]
    goal = int(ep["target"]["owned_copies_goal"])
    br = dataclasses.replace(sc.branches[0], target=Target(target, goal), plan=())
    cp = compile_branch(sc, br, run_label="episode")

    rounds = [RoundSpec(r["stage"], load_board(base / r["opponent"]), r["opponent"]) for r in ep["rounds"]]
    rules_doc = load_rules_doc(base / ep["rules"] if ep.get("rules") else None)
    rules = {k: v["value"] for k, v in rules_doc["rules"].items()}
    status = {k: v["status"] for k, v in rules_doc["rules"].items()}
    overrides = dict(ep.get("rule_overrides") or {})
    for k, v in overrides.items():
        if k not in rules:
            raise EpisodeError(f"rule_overrides: unknown rule {k!r}")
        rules[k] = v
        status[k] = "fixture_override"
    formation = {c: [tuple(h) for h in (hs if isinstance(hs[0], list) else [hs])] for c, hs in ep["formation"].items()}
    spec = EpisodeSpec(
        name=doc.get("name", p.stem), description=doc.get("description", ""), path=p,
        sha256=hashlib.sha256(raw_bytes).hexdigest(), variant=variant, patch=patch, scenario=sc, cp=cp,
        rounds=rounds, cutoff=ep["cutoff"], start_hp=int(ep["hp"]),
        start_streak={"type": ep["streak"].get("type"), "length": int(ep["streak"].get("length", 0))},
        item_bench=list(ep.get("item_bench", [])), formation=formation,
        timing_profile=ep.get("timing_profile", "live"), rules=rules, rule_status=status, overrides=overrides,
        target=target, goal=goal, tracked=list(ep.get("tracked", [target])),
        assumptions=dict(doc.get("assumptions") or {}), fixture_notes=list(doc.get("fixture_notes", [])),
    )
    errs = check_episode(spec)
    if errs:
        raise EpisodeError("episode fixture is inconsistent:\n  - " + "\n  - ".join(errs))
    return spec


def check_episode(spec: EpisodeSpec) -> list[str]:
    """Every scripted opponent's copies are held outside the pool; every fielded unit has a hex."""
    errs = []
    sc = spec.scenario
    need: dict[str, int] = {}
    for r in spec.rounds:
        for u in r.opponent.units:
            need[u.champion] = need.get(u.champion, 0) + 3 ** (u.star - 1)
    for cid, n in need.items():
        if sc.opponents_held.get(cid, 0) < n:
            errs.append(f"scripted opponents field {n} copies of {cid} across the rounds but opponents_held lists "
                        f"{sc.opponents_held.get(cid, 0)}")
    for u in sc.holdings:
        if u.location == "board" and u.champion not in spec.formation:
            errs.append(f"{u.champion} is on the board but the formation gives it no hex")
    return errs


# ---------------------------------------------------------------------------
# Shop: the engine's Session, with purchases left to the player
# ---------------------------------------------------------------------------

class EpisodeShop(Session):
    """Session whose shops never auto-buy. Sightings of the target are counted; unbuyable ones too."""

    def _after_shop(self) -> None:
        t = self.cp.target
        k = sum(1 for c in self.shop if c == t)
        if k:
            self.seen_offers += k
            if not any(self.can_buy_slot(i) for i, c in enumerate(self.shop) if c == t):
                self.unbuyable += 1

    def buy_xp_free_of_reserve(self) -> bool:
        cp = self.cp
        if self.level >= cp.max_level or self.gold < cp.xp_cost:
            return False
        self.gold -= cp.xp_cost
        self.spend_xp += cp.xp_cost
        self.add_xp(cp.xp_amount)
        return True


_SESSION_FIELDS = ("pool", "external", "shop", "units", "bench_free", "gold", "level", "xp", "locked", "owned",
                   "seen_offers", "spend_roll", "spend_xp", "spend_units", "rolls", "free_shops", "unbuyable",
                   "hit_phase", "pending", "eligible", "is_elig", "mult")


# ---------------------------------------------------------------------------
# Episode
# ---------------------------------------------------------------------------

class Episode:
    def __init__(self, spec: EpisodeSpec, seed: int = 19, episode: int = 0, *, _fresh: bool = True):
        self.spec = spec
        self.seed = seed
        self.episode = episode
        self.units_db = load_units()
        self.combat_rules = load_rules().with_timing_profile(spec.timing_profile)
        self.shop = EpisodeShop(spec.cp, RandomChooser(random.Random(0)))
        self.round = 0
        self.phase = "planning"
        self.hp = spec.start_hp
        self.streak = dict(spec.start_streak)
        self.item_bench = list(spec.item_bench)
        self.shop_draws: dict[str, int] = {}
        self.ledger: list[dict[str, Any]] = []
        self.actions: list[dict[str, Any]] = []
        self.settlements: dict[str, dict[str, Any]] = {}
        self.openings: dict[str, dict[str, Any]] = {}
        self._settling: str | None = None
        if _fresh:
            if spec.cp.generate_shop_at_start:
                self._draw_shop(self.stage, paid=False)
            else:
                self.shop.observe_current_shop()
            self.openings[self.stage] = self.snapshot()

    # ---- basic views ----------------------------------------------------
    @property
    def stage(self) -> str:
        return self.spec.rounds[self.round].stage if self.round < len(self.spec.rounds) else self.spec.cutoff

    @property
    def done(self) -> bool:
        return self.phase in ("done", "eliminated")

    def _ids(self, i: int | None) -> str | None:
        return None if i is None else self.spec.cp.ids[i]

    def _units(self) -> list[dict[str, Any]]:
        out = [{"champion": self._ids(u[0]), "star": u[1], "location": u[2], "items": u[3]} for u in self.shop.units]
        return sorted(out, key=lambda u: (u["location"], u["champion"], -u["star"]))

    def copies(self) -> dict[str, dict[str, int]]:
        s, cp = self.shop, self.spec.cp
        out = {}
        for cid in self.spec.tracked:
            i = cp.index[cid]
            out[cid] = {
                "bag": cp.bag[i],
                "mine": H.copies_of(s.units, i),
                "held_by_opponents": s.external[i],
                "reserved_in_my_shop": sum(1 for c in s.shop if c == i),
                "in_pool": s.pool[i],
            }
        return out

    def _player_state(self) -> dict[str, Any]:
        s = self.shop
        units = self._units()
        return {
            "stage": self.stage, "phase": self.phase, "gold": s.gold, "level": s.level, "xp": s.xp,
            "xp_to_next": self.spec.cp.xp_next.get(s.level), "hp": self.hp, "streak": dict(self.streak),
            "shop": [self._ids(c) for c in s.shop], "shop_locked": s.locked,
            "board": [u for u in units if u["location"] == "board"],
            "bench": [u for u in units if u["location"] == "bench"],
            "bench_free": s.bench_free, "item_bench": list(self.item_bench),
        }

    def snapshot(self) -> dict[str, Any]:
        """Diagnostic state for openings, settlement and replay. Includes hidden pool information."""
        s = self.shop
        return {
            **self._player_state(), "copies": self.copies(),
            "target_sightings": s.seen_offers, "unbuyable_target_sightings": s.unbuyable,
            "paid_refreshes": s.rolls, "free_shops": s.free_shops,
        }

    def fielded_board(self) -> Board:
        """The fielded board, derived from holdings on the board and the fixture's formation."""
        used: dict[str, int] = {}
        placements = []
        for u in sorted(self.shop.units, key=lambda u: (self.spec.cp.ids[u[0]], -u[1])):
            if u[2] != "board":
                continue
            cid = self.spec.cp.ids[u[0]]
            hexes = self.spec.formation.get(cid)
            k = used.get(cid, 0)
            if not hexes or k >= len(hexes):
                raise EpisodeError(f"no formation hex left for {cid} (#{k + 1})")
            used[cid] = k + 1
            row, col = hexes[k]
            placements.append(Placement(cid, u[1], row, col, f"{cid}#{k + 1}"))
        if len(placements) > self.shop.level:
            raise EpisodeError(f"{len(placements)} fielded units at level {self.shop.level}")
        return Board(f"episode board at {self.stage}", placements)

    # ---- observation and legal actions ------------------------------------
    def observation(self) -> dict[str, Any]:
        """Detached player view for policies. Only the player's holdings and offers are visible."""
        s, cp = self.shop, self.spec.cp
        obs = self._player_state()
        obs["owned_copies"] = {
            cp.ids[c]: H.copies_of(s.units, c) for c in sorted({u[0] for u in s.units})
        }
        obs["refresh_cost"] = cp.refresh_cost
        obs["xp_purchase_cost"] = cp.xp_cost
        obs["xp_purchase_amount"] = cp.xp_amount
        slots = []
        for i, c in enumerate(s.shop):
            if c is None:
                slots.append({"slot": i, "champion": None})
                continue
            price = cp.price[c]
            place = H.can_place(s.units, s.bench_free, c, cp.combine_free)
            slots.append({"slot": i, "champion": cp.ids[c], "price": price, "affordable": s.gold >= price,
                          "fits": place, "buyable": self.phase == "planning" and s.gold >= price and place,
                          "combines_on_buy": cp.combine_free and sum(1 for u in s.units if u[0] == c and u[1] == 1) >= 2})
        obs["shop_slots"] = slots
        obs["fielded_board"] = [dataclasses.asdict(p) for p in self.fielded_board().units]
        obs["legal_actions"] = self.legal_actions()
        return obs

    def legal_actions(self) -> list[dict[str, Any]]:
        if self.done:
            return []
        if self.phase == "combat_settled":
            return [{"type": "continue"}]
        s, cp = self.shop, self.spec.cp
        acts: list[dict[str, Any]] = [{"type": "hold"}]
        if s.gold >= cp.refresh_cost:
            acts.append({"type": "refresh"})
        for i, c in enumerate(s.shop):
            if c is not None and s.can_buy_slot(i):
                acts.append({"type": "buy", "slot": i, "champion": cp.ids[c]})
        if s.level < cp.max_level and s.gold >= cp.xp_cost:
            acts.append({"type": "buy_xp"})
        acts.append({"type": "unlock"} if s.locked else {"type": "lock"})
        return acts

    # ---- shop and ledger primitives ---------------------------------------
    def _stream(self, stage: str, k: int) -> RandomChooser:
        material = f"tft-set19-episode|{self.seed}|{self.episode}|{stage}|shop {k}"
        return RandomChooser(random.Random(int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big")))

    def _draw_shop(self, stage: str, paid: bool) -> list[str | None]:
        k = self.shop_draws.get(stage, 0)
        ch = self._stream(stage, k)
        self.shop.chooser = ch
        self.shop._rnd = ch._random
        old = [self._ids(c) for c in self.shop.shop]
        self.shop.generate_shop(paid=paid)
        self.shop_draws[stage] = k + 1
        return old

    def _log(self, when: str, kind: str, gold_delta: int = 0, **detail: Any) -> dict[str, Any]:
        e = {"seq": len(self.ledger), "stage": self._settling or self.stage, "when": when, "kind": kind, "gold_delta": gold_delta,
             "gold_after": self.shop.gold, **detail}
        self.ledger.append(e)
        return e

    def _sightings(self) -> list[dict[str, Any]]:
        s, cp = self.shop, self.spec.cp
        out = []
        for i, c in enumerate(s.shop):
            if c is not None and cp.ids[c] in self.spec.tracked:
                ok_gold = s.gold >= cp.price[c]
                ok_place = H.can_place(s.units, s.bench_free, c, cp.combine_free)
                out.append({"slot": i, "champion": cp.ids[c], "buyable": ok_gold and ok_place,
                            "why_not": None if ok_gold and ok_place else ("unaffordable" if not ok_gold else "no bench slot")})
        return out

    # ---- actions ---------------------------------------------------------
    def step(self, action: dict[str, Any]) -> dict[str, Any]:
        if self.done:
            raise EpisodeError(f"the episode has ended ({self.phase} at {self.stage})")
        a = {k: action[k] for k in ("type", "slot") if k in action}
        candidate = a
        if a.get("type") == "buy":
            slot = a.get("slot")
            if type(slot) is not int or not 0 <= slot < len(self.shop.shop):
                raise EpisodeError("buy requires a valid integer slot")
            offered = self._ids(self.shop.shop[slot])
            candidate = {**a, "champion": action.get("champion", offered)}
        legal = self.legal_actions()
        if candidate not in legal:
            raise EpisodeError(f"illegal action {action!r} at {self.stage}; legal: {legal}")
        self.actions.append({"stage": self.stage, **a})
        s, cp = self.shop, self.spec.cp
        t = a["type"]
        if t == "refresh":
            was_locked = s.locked
            old = self._draw_shop(self.stage, paid=True)
            self._log("planning", "refresh", -cp.refresh_cost, released=old, shop=[self._ids(c) for c in s.shop],
                      cleared_lock=was_locked, sightings=self._sightings())
        elif t == "buy":
            i = a["slot"]
            c = s.shop[i]
            before = H.copies_of(s.units, c)
            stars_before = sorted(u[1] for u in s.units if u[0] == c)
            s.buy_slot(i)
            self._log("planning", "buy", -cp.price[c], champion=cp.ids[c], slot=i, copies_after=before + 1,
                      stars_before=stars_before, stars_after=sorted(u[1] for u in s.units if u[0] == c),
                      bench_free_after=s.bench_free)
        elif t == "buy_xp":
            lv, xp = s.level, s.xp
            s.buy_xp_free_of_reserve()
            self._log("planning", "buy_xp", -cp.xp_cost, level=[lv, s.level], xp=[xp, s.xp])
        elif t in ("lock", "unlock"):
            s.locked = t == "lock"
            self._log("planning", t, 0)
        elif t == "hold":
            self.settle_combat(self.stage)
        elif t == "continue":
            self.start_next_round(self.stage)
        return self.observation()

    # ---- combat and settlement ---------------------------------------------
    def combat_trial(self, r: int) -> int:
        return 10 * self.episode + r

    def settle(self, stage: str | None = None) -> dict[str, Any]:
        """Both settlement parts for ``stage`` (default: the current round). Idempotent."""
        stage = stage or self.stage
        rec = self.settle_combat(stage) if stage not in self.settlements else self.settlements[stage]
        if not rec["eliminated"]:
            self.start_next_round(stage)
        return self.settlements[stage]

    def _rule(self, rec: dict[str, Any], name: str) -> Any:
        rec["rules_used"][name] = self.spec.rule_status[name]
        if name in self.spec.overrides:
            rec["fixture_overrides"][name] = self.spec.overrides[name]
        return self.spec.rules[name]

    def settle_combat(self, stage: str | None = None, outcome: dict[str, Any] | None = None) -> dict[str, Any]:
        """Part 1, at the end of the round's combat: result, HP, PvP win gold, streak, elimination.

        Afterwards the episode is at the ``combat_settled`` checkpoint: the HUD state the launch footage shows
        on the *before* side of a round boundary (damage taken, new streak already displayed).

        ``outcome`` feeds a known result instead of simulating the fight:
        ``{"result": "win"|"loss"|"draw", "hp_loss": n}`` applies that loss and the usual streak and win-gold
        rules; ``{"result": ..., "already_applied": true}`` marks a checkpoint whose HP, streak and gold
        already include the fight (an observed boundary), so nothing is applied again.
        A second call for the same stage returns the first record and changes nothing.
        """
        stage = stage or self.stage
        if stage in self.settlements:
            return self.settlements[stage]
        if self.phase != "planning" or stage != self.stage:
            raise EpisodeError(f"cannot settle {stage}: the episode is at {self.stage} ({self.phase})")
        self._settling = stage
        try:
            return self._settle_combat(stage, outcome)
        finally:
            self._settling = None

    def _settle_combat(self, stage: str, outcome: dict[str, Any] | None) -> dict[str, Any]:
        s = self.shop
        r = self.round
        rnd = self.spec.rounds[r]
        before = self.snapshot()
        first_seq = len(self.ledger)
        rec: dict[str, Any] = {"stage": stage, "rules_used": {}, "fixture_overrides": {},
                               "planning_opening": self.openings.get(stage), "planning_close": before}
        rule = lambda name: self._rule(rec, name)  # noqa: E731
        applied = True
        if outcome is None:
            board = self.fielded_board()
            trial = self.combat_trial(r)
            res = run_fight(board, rnd.opponent, self.units_db, self.combat_rules, seed=self.seed, trial=trial)
            result = {"blue": "win", "red": "loss"}.get(res.winner, "draw")
            enemy_left = [u for u in res.units if u["unit"].startswith("red:") and u["alive"]]
            combat = {"source": "simulated", "opponent": rnd.opponent.describe(), "opponent_file": rnd.opponent_file,
                      "board": board.describe(), "board_units": [dataclasses.asdict(p) for p in board.units],
                      "winner": res.winner, "end_reason": res.end_reason, "duration": res.duration,
                      "survivors": res.survivors, "combat_seed": self.seed, "combat_trial": trial,
                      "timing_profile": self.combat_rules.timing_profile}
        else:
            result = outcome["result"]
            if result not in ("win", "loss", "draw"):
                raise EpisodeError(f"fed outcome result must be win, loss or draw, got {result!r}")
            applied = not outcome.get("already_applied", False)
            enemy_left = []
            combat = {"source": "fed outcome" if applied else "observed checkpoint (already applied)",
                      "outcome": dict(outcome), "board": self.fielded_board().describe(),
                      "board_units": [dataclasses.asdict(p) for p in self.fielded_board().units],
                      "opponent": rnd.opponent.describe()}
        as_result = rule("draw_counts_as") if result == "draw" else result
        dmg, parts = 0, []
        if applied and as_result == "loss":
            if outcome is not None and "hp_loss" in outcome:
                dmg = int(outcome["hp_loss"])
                parts = [{"fed_hp_loss": dmg}]
            else:
                base = int(rule("stage_damage")[stage.split("-")[0]])
                per = rule("unit_damage_by_star")
                units_dmg = [int(per[str(u["star"])]) for u in enemy_left]
                dmg = base + sum(units_dmg)
                parts = [{"stage_damage": base}] + [{"unit": u["unit"], "damage": d} for u, d in zip(enemy_left, units_dmg)]
        hp_before = self.hp
        self.hp -= dmg
        self._log("combat", "combat_result", 0, result=result, counted_as=as_result, hp_change=-dmg, hp_after=self.hp,
                  damage_parts=parts, source=combat["source"])
        if applied and as_result == "win":
            g = int(rule("pvp_win_gold"))
            s.gold += g
            self._log("combat", "pvp_win_gold", g)
        streak_before = dict(self.streak)
        if applied:
            kind = "win" if as_result == "win" else "loss"
            self.streak = ({"type": kind, "length": self.streak["length"] + 1} if self.streak["type"] == kind
                           else {"type": kind, "length": 1})
        rule("transition_order")
        if self.hp <= int(rule("eliminated_at_hp")):
            self.phase = "eliminated"
            self._log("combat", "eliminated", 0, hp_after=self.hp)
        else:
            self.phase = "combat_settled"
        checkpoint = self.snapshot()
        rec.update({
            "result": result, "counted_as": as_result, "combat": combat,
            "hp_before": hp_before, "hp_change": -dmg, "hp_after": self.hp, "damage_parts": parts,
            "streak_before": streak_before, "streak_after": dict(self.streak),
            "gold_before": before["gold"], "level_xp_before": [before["level"], before["xp"]],
            "boundary_before": checkpoint, "eliminated": self.phase == "eliminated",
            "transition": None, "ledger_seq": [first_seq, len(self.ledger)],
            # filled by start_next_round; for an elimination they stay at the checkpoint
            "gold_after": checkpoint["gold"], "level_xp_after": [checkpoint["level"], checkpoint["xp"]],
            "shop_transition": {"behavior": "none: eliminated" if self.phase == "eliminated" else "pending",
                                "shop_after": checkpoint["shop"]},
            "state_after": checkpoint,
        })
        rec["gold_entries"] = [{"kind": e["kind"], "gold_delta": e["gold_delta"]}
                               for e in self.ledger[first_seq:] if e["gold_delta"]]
        self.settlements[stage] = rec
        return rec

    def start_next_round(self, stage: str | None = None) -> dict[str, Any]:
        """Part 2, the round boundary: interest, base income, streak gold, auto XP, then the new shop
        (free refresh, or the locked shop kept once). HP and streak are not touched here. Idempotent."""
        stage = stage or self.stage
        rec = self.settlements.get(stage)
        if rec is None:
            raise EpisodeError(f"{stage} has no combat settlement yet")
        if rec["transition"] is not None or rec["eliminated"]:
            return rec
        if self.phase != "combat_settled" or stage != self.stage:
            raise EpisodeError(f"cannot start the round after {stage}: the episode is at {self.stage} ({self.phase})")
        self._settling = stage
        try:
            s = self.shop
            rule = lambda name: self._rule(rec, name)  # noqa: E731
            first_seq = len(self.ledger)
            basis = s.gold
            interest = min(basis // int(rule("interest_per_gold")), int(rule("interest_cap")))
            rule("interest_basis")
            s.gold += interest
            self._log("round_start", "interest", interest, basis_gold=basis)
            base = int(rule("passive_income"))
            s.gold += base
            self._log("round_start", "passive_income", base)
            table = rule("streak_gold")
            n = self.streak["length"]
            sg = int(table.get(str(n), table.get("6+", 0) if n >= 6 else 0))
            s.gold += sg
            self._log("round_start", "streak_gold", sg, streak=dict(self.streak))
            lv, xp = s.level, s.xp
            s.add_xp(int(rule("auto_xp_per_round")))
            self._log("round_start", "auto_xp", 0, level=[lv, s.level], xp=[xp, s.xp])
            self.round += 1
            self.phase = "done" if self.round >= len(self.spec.rounds) else "planning"
            rule("shop_lock")
            if s.locked:
                s.locked = False
                shop_transition = {"behavior": "kept: shop was locked; lock released",
                                   "shop_after": [self._ids(c) for c in s.shop]}
                self._log("round_start", "shop_kept_locked", 0, shop=shop_transition["shop_after"],
                          sightings=self._sightings())
            else:
                old = self._draw_shop(self.stage, paid=False)
                shop_transition = {"behavior": "free refresh", "released": old,
                                   "shop_after": [self._ids(c) for c in s.shop]}
                self._log("round_start", "free_shop", 0, released=old, shop=shop_transition["shop_after"],
                          sightings=self._sightings())
        finally:
            self._settling = None
        after = self.snapshot()
        entries = self.ledger[first_seq:]
        rec["transition"] = {"entries": [{"kind": e["kind"], "gold_delta": e["gold_delta"]} for e in entries],
                             "ledger_seq": [first_seq, len(self.ledger)], "boundary_after": after}
        rec.update({"gold_after": after["gold"], "level_xp_after": [after["level"], after["xp"]],
                    "shop_transition": shop_transition, "state_after": after,
                    "ledger_seq": [rec["ledger_seq"][0], len(self.ledger)]})
        rec["gold_entries"] = rec["gold_entries"] + [{"kind": e["kind"], "gold_delta": e["gold_delta"]}
                                                     for e in entries if e["gold_delta"]]
        rec["rules_used"] = dict(sorted(rec["rules_used"].items()))
        if not self.done:
            self.openings[self.stage] = after
        return rec

    # ---- summaries -------------------------------------------------------
    def round_ledgers(self) -> list[dict[str, Any]]:
        """Opening and closing gold per round with every entry; closing = opening + sum of entries."""
        out = []
        for stage, rec in self.settlements.items():
            opening = rec["planning_opening"]
            entries = [e for e in self.ledger if e["stage"] == stage and e["gold_delta"]]
            # settlement entries are logged under the round being settled
            out.append({"stage": stage, "opening_gold": opening["gold"], "closing_gold": rec["gold_after"],
                        "entries": [(e["kind"], e["gold_delta"]) for e in entries],
                        "balanced": opening["gold"] + sum(e["gold_delta"] for e in entries) == rec["gold_after"]})
        return out

    def result(self) -> dict[str, Any]:
        return {
            "fixture": self.spec.name, "fixture_file": str(self.spec.path), "fixture_sha256": self.spec.sha256,
            "variant": self.spec.variant, "seed": self.seed, "episode": self.episode, "phase": self.phase,
            "stopped_at": self.stage, "actions": self.actions, "settlements": self.settlements,
            "round_ledgers": self.round_ledgers(), "ledger": self.ledger, "final_state": self.snapshot(),
            "rule_status": self.spec.rule_status, "fixture_overrides": self.spec.overrides,
            "assumptions": self.spec.assumptions,
        }

    # ---- save / restore ----------------------------------------------------
    def save(self) -> dict[str, Any]:
        sess = {k: copy.deepcopy(getattr(self.shop, k)) for k in _SESSION_FIELDS}
        return {
            "schema": SAVE_SCHEMA, "fixture": str(self.spec.path), "fixture_sha256": self.spec.sha256,
            "variant": self.spec.variant, "patch": self.spec.patch, "seed": self.seed, "episode": self.episode,
            "round": self.round, "phase": self.phase, "hp": self.hp, "streak": self.streak,
            "item_bench": self.item_bench, "shop_draws": self.shop_draws, "ledger": self.ledger,
            "actions": self.actions, "settlements": self.settlements, "openings": self.openings, "session": sess,
            "state_check": _sha(self.snapshot()),
        }

    @classmethod
    def restore(cls, saved: dict[str, Any]) -> "Episode":
        if saved.get("schema") != SAVE_SCHEMA:
            raise EpisodeError("not an episode save")
        spec = load_episode(saved["fixture"], saved["variant"], saved.get("patch") or None)
        if spec.sha256 != saved["fixture_sha256"]:
            raise EpisodeError("the fixture file changed since this save was written")
        ep = cls(spec, saved["seed"], saved["episode"], _fresh=False)
        saved = copy.deepcopy(saved)
        for k in ("round", "phase", "hp", "streak", "item_bench", "shop_draws", "ledger", "actions", "settlements",
                  "openings"):
            setattr(ep, k, saved[k])
        s = ep.shop
        for k, v in saved["session"].items():
            setattr(s, k, v)
        s.tier_stock = [sum(s.pool[c] for c in s.eligible[t]) for t in range(5)]
        s._plain = [all(s.mult[c] == 1 for c in s.eligible[t]) for t in range(5)]
        if _sha(ep.snapshot()) != saved["state_check"]:
            raise EpisodeError("restored state does not match the saved state")
        return ep


# ---------------------------------------------------------------------------
# Scripted players and replay
# ---------------------------------------------------------------------------

def policy_hold(obs: dict[str, Any], target: str, goal: int, **_: Any) -> dict[str, Any]:
    """Never refresh. Buy the target only if a shop already offers it and it is still needed."""
    if obs["owned_copies"].get(target, 0) < goal:
        for a in obs["legal_actions"]:
            if a["type"] == "buy" and a["champion"] == target:
                return a
    return {"type": "hold"}


def policy_roll(obs: dict[str, Any], target: str, goal: int, reserve: int = 10,
                roll_stages: tuple[str, ...] = ("4-5",), **_: Any) -> dict[str, Any]:
    """Buy the target when offered; in ``roll_stages`` refresh while gold stays at or above ``reserve``."""
    need = obs["owned_copies"].get(target, 0) < goal
    if need:
        for a in obs["legal_actions"]:
            if a["type"] == "buy" and a["champion"] == target:
                return a
        if obs["stage"] in roll_stages and obs["gold"] - obs["refresh_cost"] >= reserve and {"type": "refresh"} in obs["legal_actions"]:
            return {"type": "refresh"}
    return {"type": "hold"}


POLICIES = {"hold": policy_hold, "roll": policy_roll}


def run_policy(ep: Episode, choose_action: Callable[[dict[str, Any]], dict[str, Any]],
               max_steps: int = 500) -> Episode:
    """Run a coach or opponent from its player view, including the continue action at checkpoints."""
    obs = ep.observation()
    for _ in range(max_steps):
        if ep.done:
            return ep
        obs = ep.step(choose_action(obs))
    if ep.done:
        return ep
    raise EpisodeError("policy did not finish the episode")


def play(ep: Episode, policy, max_steps: int = 500, **kw: Any) -> Episode:
    """Run an existing goal-directed policy and handle the round boundary on its behalf."""
    def choose_action(obs: dict[str, Any]) -> dict[str, Any]:
        if obs["phase"] == "combat_settled":
            return {"type": "continue"}
        return policy(obs, ep.spec.target, ep.spec.goal, **kw)

    return run_policy(ep, choose_action, max_steps)


def replay(spec: EpisodeSpec, seed: int, episode: int, actions: list[dict[str, Any]]) -> Episode:
    ep = Episode(spec, seed, episode)
    for a in actions:
        if a.get("stage") and a["stage"] != ep.stage:
            raise EpisodeError(f"replay: action {a} recorded at {a['stage']} but the episode is at {ep.stage}")
        ep.step(a)
    return ep
