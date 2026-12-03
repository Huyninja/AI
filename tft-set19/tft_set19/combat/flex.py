"""Opt-in flexible-formation combat: occupied hexes, one-hex steps, retargeting and a trait hook.

``FlexFight`` reuses ``sim.Fight`` for damage, mana, shields and spells. It replaces only what the direct
fight engine refuses: a unit whose target is out of range moves instead of raising ``NotModeled``, equal
target ties are broken reproducibly instead of raising ``UnresolvedRule``, and active traits are counted
by a profile (an unsupported active trait is still refused, by name). ``sim.py`` and the legacy profile
are untouched, so every legacy fight, replay and source hash is unchanged.

Rules (all marked ``assumption`` in the profile unless stated):

* **Occupancy.** Every living unit occupies its hex. A unit that starts a step also reserves the
  destination; it keeps its origin until it arrives. No two units ever share a hex.
* **Targeting** (documented part): the nearest enemy by hex distance; equal distance broken by role
  (Tank first, Assassin last). A unit keeps its target until the target dies. **Assumption:** remaining
  ties are broken by a draw from the fight's initiative stream among the tied units sorted by stable id.
  If no free path reaches any hex within range of the current target, the unit switches to the nearest
  enemy it can reach (logged with reason ``unreachable``); if it can reach none, it waits.
* **Movement.** A unit outside attack range takes one step to an adjacent free hex on a shortest free
  path to any free hex within range of its target. A step takes ``step_seconds``. Among equally short
  first steps it prefers the one nearer the target, then draws from the initiative stream. The attack
  timer keeps running while moving; a unit attacks only from its current hex and only within range.
* **Spells.** A spell that needs a target starts only when the target is in range (spells that need no
  target, such as Taric's shield, start anywhere). A spell resolving after its target died picks a new
  target as the direct engine does.
* **Waiting.** A blocked unit waits until the occupancy changes (an arrival or a death). It then tries
  once more; it never retries at the same occupancy, so there are no zero-time retry loops.
* **Simultaneous events.** Ordered by time, then kind (impacts, cast ends and arrivals; cast starts;
  attacks; steps), then by a per-fight initiative order: a random permutation of all units drawn from the
  initiative stream. The initiative stream is keyed by seed and trial only and is separate from the crit
  streams, so neither side is favoured in expectation and crit rolls are unchanged by initiative draws.
"""

from __future__ import annotations

import hashlib
import random
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from . import sim
from .board import COLS, ROWS_PER_SIDE, Board, hex_distance
from .data import CombatRules, UnitTemplate, load_trait_breakpoints
from .sim import EPS, ROLE_PRIORITY, Fight, FightResult, Fighter, NotModeled

ROWS = 2 * ROWS_PER_SIDE
CELLS = tuple((r, c) for r in range(ROWS) for c in range(COLS))
NEIGHBOURS = {p: tuple(q for q in CELLS if hex_distance(p, q) == 1) for p in CELLS}
KIND_PRIORITY = {"impact": 0, "finish_cast": 0, "arrive": 0, "start_cast": 1, "attack": 2, "move": 3}
MAX_EVENTS_PER_INSTANT = 10_000


def local(team: str, pos: tuple[int, int]) -> list[int]:
    """Global (row, col) back to the side's own (row, col): row 1 is its front row, col 1 its left."""
    r, c = pos
    if team == "blue":
        return [ROWS_PER_SIDE - r, c + 1]
    return [r - ROWS_PER_SIDE + 1, COLS - c]


@dataclass(frozen=True)
class TraitEffect:
    """One implemented trait breakpoint. ``stat`` is a Fighter attribute raised by ``amount`` on every
    recipient at combat start. ``enabled=False`` counts the trait as active but applies nothing (the
    matched control)."""

    trait: str
    breakpoint: int
    counts: str            # "units" (unique champions) or "star_levels"
    recipients: str        # "trait_members" (every fielded unit with the trait, duplicates included)
    stat: str
    amount: float
    enabled: bool = True


@dataclass(frozen=True)
class FlexRules:
    step_seconds: float = 0.5
    trait_effects: tuple[TraitEffect, ...] = ()
    unknown_breakpoint_max_units: int = 1   # a trait with no breakpoint record may appear on one unit only
    breakpoints: dict[str, dict[str, Any]] | None = None
    trait_teams: tuple[str, ...] = ("blue", "red")  # sides whose implemented effects apply (others: counted only)

    def effect(self, trait: str) -> TraitEffect | None:
        return next((e for e in self.trait_effects if e.trait == trait), None)


class FlexFight(Fight):
    def __init__(self, blue: Board, red: Board, units: dict[str, UnitTemplate], rules: CombatRules, *,
                 flex: FlexRules = FlexRules(), seed: int = 0, trial: int = 0, trace: bool = False):
        self.flex = flex
        self.trait_log: list[dict[str, Any]] = []
        super().__init__(blue, red, units, rules, seed=seed, trial=trial, trace=trace)
        self.initiative = random.Random(int.from_bytes(hashlib.sha256(
            f"tft-set19-flex-initiative|{seed}|{trial}".encode()).digest()[:8], "big"))
        self.initiative_draws = 0
        order = sorted(self.fighters, key=lambda f: f.uid)
        self.initiative.shuffle(order)
        self.initiative_draws += 1
        self.rank = {f.uid: k for k, f in enumerate(order)}
        self.occupied: dict[tuple[int, int], Fighter] = {}
        for f in self.fighters:
            if f.pos in self.occupied:
                raise NotModeled(f"{f.uid} and {self.occupied[f.pos].uid} start on the same hex {f.pos}")
            self.occupied[f.pos] = f
            f.state.update(moving=None, wait_version=None, move_ready=0.0)
        self.occ_version = 0

    # ---- traits -------------------------------------------------------
    def check_traits(self) -> None:
        """Count traits per side. An implemented effect applies at its breakpoint; any other active trait,
        or a trait without a breakpoint record on more than one unit, is refused by name."""
        bps = self.flex.breakpoints if self.flex.breakpoints is not None else load_trait_breakpoints()
        refused = []
        for team in ("blue", "red"):
            best: dict[tuple[str, str], int] = {}
            for f in self.fighters:
                if f.team == team:
                    for tr in f.template.traits:
                        key = (tr, f.template.id)  # one champion counts once; its highest star counts
                        best[key] = max(best.get(key, 0), f.star)
            counts: dict[str, int] = {}
            for (tr, _cid), star in best.items():
                eff = self.flex.effect(tr)
                mode = eff.counts if eff else (bps.get(tr) or {}).get("counts", "units")
                counts[tr] = counts.get(tr, 0) + (star if mode == "star_levels" else 1)
            for tr, n in sorted(counts.items()):
                eff = self.flex.effect(tr)
                need = eff.breakpoint if eff else (bps.get(tr) or {}).get("value")
                if need is None:
                    if n > self.flex.unknown_breakpoint_max_units:
                        refused.append(f"{team} {tr} ({n} units; no breakpoint record)")
                    continue
                if n < need:
                    continue
                if eff is None:
                    refused.append(f"{team} {tr} ({n} {(bps[tr]['counts']).replace('_', ' ')}, breakpoint {need})")
                    continue
                members = [f for f in self.fighters if f.team == team and tr in f.template.traits]
                on = eff.enabled and team in self.flex.trait_teams
                rec = {"team": team, "trait": tr, "count": n, "breakpoint": need, "enabled": on,
                       "stat": eff.stat, "amount": eff.amount if on else 0,
                       "recipients": [f.uid for f in members]}
                for f in members:
                    before = getattr(f, eff.stat)
                    if on:
                        setattr(f, eff.stat, before + eff.amount)
                    rec.setdefault("values", {})[f.uid] = [before, getattr(f, eff.stat)]
                self.trait_log.append(rec)
                self.log("trait", None, **rec)
        if refused:
            raise NotModeled("unsupported active traits: " + "; ".join(refused))

    # ---- geometry -----------------------------------------------------
    def in_range(self, f: Fighter, tgt: Fighter) -> bool:
        return self.distance(f, tgt) <= f.range

    def _tiebreak(self, items: list, what: str):
        if len(items) == 1:
            return items[0]
        self.initiative_draws += 1
        return items[self.initiative.randrange(len(items))]

    def _first_steps(self, f: Fighter, tgt: Fighter) -> tuple[int, list[tuple[int, int]]] | None:
        """(path length, candidate first steps) toward any free hex within range of ``tgt``; None when no
        free path exists."""
        free = lambda p: p not in self.occupied  # noqa: E731
        goals = [p for p in CELLS if hex_distance(p, tgt.pos) <= f.range and (free(p) or p == f.pos)]
        if not goals:
            return None
        dist = {p: 0 for p in goals}
        q = deque(goals)
        while q:
            p = q.popleft()
            for n in NEIGHBOURS[p]:
                if n not in dist and (free(n) or n == f.pos):
                    dist[n] = dist[p] + 1
                    q.append(n)
        if f.pos not in dist:
            return None
        d = dist[f.pos]
        steps = [n for n in NEIGHBOURS[f.pos] if free(n) and dist.get(n) == d - 1]
        return (d, steps) if steps else None

    # ---- targeting ----------------------------------------------------
    def acquire_target(self, f: Fighter) -> Fighter | None:
        if f.target is not None and f.target.alive:
            return f.target
        return self._choose_target(f, self.enemies(f), "previous target dead" if f.target else "first target")

    def _choose_target(self, f: Fighter, foes: list[Fighter], reason: str) -> Fighter | None:
        if not foes:
            f.target = None
            return None
        best_d = min(self.distance(f, e) for e in foes)
        near = [e for e in foes if self.distance(f, e) == best_d]
        top = min(ROLE_PRIORITY.get(e.role, 1) for e in near)
        near = sorted((e for e in near if ROLE_PRIORITY.get(e.role, 1) == top), key=lambda e: e.uid)
        tgt = self._tiebreak(near, "target")
        old = f.target
        f.target = tgt
        self.log("target", f, unit=f.uid, target=tgt.uid, distance=best_d, previous=old.uid if old else None,
                 reason=reason, tied=[e.uid for e in near] if len(near) > 1 else None)
        return tgt

    # ---- stable ids in the trace -------------------------------------
    def log(self, kind: str, actor: Fighter | None, **detail: Any) -> None:
        """Every event names its units by stable id (``unit``, and ``target_unit`` / ``killer_unit`` for
        attacks, damage and deaths), so duplicate champions stay distinguishable."""
        if self.trace_on:
            if actor is not None:
                detail.setdefault("unit", actor.uid)
            ctx = getattr(self, "_ctx", None)
            if ctx is not None:
                if kind in ("attack", "damage"):
                    detail.setdefault("target_unit", ctx[1].uid)
                elif kind == "death":
                    detail.setdefault("killer_unit", ctx[0].uid)
        super().log(kind, actor, **detail)

    # ---- damage hooks -------------------------------------------------
    def deal_damage(self, src: Fighter, dst: Fighter, raw: float, kind: str, what: str) -> float:
        was, prev = dst.alive, getattr(self, "_ctx", None)
        self._ctx = (src, dst)
        try:
            out = super().deal_damage(src, dst, raw, kind, what)
        finally:
            self._ctx = prev
        if was and not dst.alive:
            self._release(dst)
        return out

    def _release(self, f: Fighter) -> None:
        for p in [p for p, u in self.occupied.items() if u is f]:
            del self.occupied[p]
        f.state["moving"] = None
        self.occ_version += 1

    # ---- actions ------------------------------------------------------
    def move(self, f: Fighter) -> None:
        tgt = self.acquire_target(f)
        if tgt is None or self.in_range(f, tgt):
            return
        plan = self._first_steps(f, tgt)
        if plan is None:
            options = []
            for e in self.enemies(f):
                if e is tgt:
                    continue
                p = self._first_steps(f, e)
                if p is not None or self.in_range(f, e):
                    options.append(e)
            if not options:
                f.state["wait_version"] = self.occ_version
                self.log("blocked", f, unit=f.uid, target=tgt.uid, at=list(f.pos), local=local(f.team, f.pos))
                return
            tgt = self._choose_target(f, options, "unreachable")
            if self.in_range(f, tgt):
                return
            plan = self._first_steps(f, tgt)
        _d, steps = plan
        nearest = min(hex_distance(s, tgt.pos) for s in steps)
        step = self._tiebreak(sorted(s for s in steps if hex_distance(s, tgt.pos) == nearest), "step")
        arrive = self.t + self.flex.step_seconds
        f.state["moving"] = {"origin": f.pos, "dest": step, "arrive": arrive}
        f.state["wait_version"] = None
        self.occupied[step] = f
        self.log("move_start", f, unit=f.uid, target=tgt.uid, origin=list(f.pos), dest=list(step),
                 origin_local=local(f.team, f.pos), dest_local=local(f.team, step), arrive=round(arrive, 4))

    def arrive(self, f: Fighter) -> None:
        m = f.state["moving"]
        f.state["moving"] = None
        if self.occupied.get(m["origin"]) is f:
            del self.occupied[m["origin"]]
        f.pos = m["dest"]
        f.state["move_ready"] = self.t
        self.occ_version += 1
        self.log("move", f, unit=f.uid, target=f.target.uid if f.target and f.target.alive else None,
                 old=list(m["origin"]), new=list(f.pos), old_local=local(f.team, m["origin"]),
                 new_local=local(f.team, f.pos))

    # ---- main loop ----------------------------------------------------
    def _candidates(self) -> list[tuple]:
        out = []
        for item in self.pending:
            out.append((item[0], KIND_PRIORITY["impact"], self.rank[item[2].uid], "impact", item[2]))
        for f in self.fighters:
            if not f.alive:
                continue
            r = self.rank[f.uid]
            if f.casting:
                out.append((f.cast_end, KIND_PRIORITY["finish_cast"], r, "finish_cast", f))
                continue
            m = f.state["moving"]
            if m is not None:
                out.append((m["arrive"], KIND_PRIORITY["arrive"], r, "arrive", f))
                continue
            tgt = f.target if f.target is not None and f.target.alive else None
            ready = tgt is not None and self.in_range(f, tgt)
            needs = sim.ABILITIES[f.template.ability_kind].needs_target
            mt = self.mana_full_time(f)
            if mt is not None and (ready or not needs):
                out.append((mt, KIND_PRIORITY["start_cast"], r, "start_cast", f))
            if ready:
                out.append((max(f.next_attack, self.t), KIND_PRIORITY["attack"], r, "attack", f))
            elif f.state["wait_version"] != self.occ_version:
                out.append((max(f.state["move_ready"], self.t), KIND_PRIORITY["move"], r, "move", f))
        return out

    def run(self) -> FightResult:
        r = self.rules
        for f in sorted(self.fighters, key=lambda f: self.rank[f.uid]):
            self.acquire_target(f)
            f.next_attack = 0.0 if r.first_attack == "immediate" else 1.0 / f.attack_speed
        self.log("combat_start", None, blue=[f.uid for f in self.fighters if f.team == "blue"],
                 red=[f.uid for f in self.fighters if f.team == "red"],
                 initiative=sorted(self.rank, key=self.rank.get),
                 positions={f.uid: list(f.pos) for f in self.fighters})
        end_reason = "elimination"
        same_instant, last_t = 0, -1.0
        while self.winner() is None:
            cands = self._candidates()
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
            if kind == "impact":
                self.pending = [x for x in self.pending if x[2] is not f or x[0] != t_next]
                self.impact(f)
            elif kind == "finish_cast":
                self.finish_cast(f)
            elif kind == "arrive":
                self.arrive(f)
            elif kind == "start_cast":
                self.start_cast(f)
                if r.cast_time <= EPS:
                    self.finish_cast(f)
            elif kind == "attack":
                tgt = self.acquire_target(f)
                if tgt is not None and self.in_range(f, tgt):
                    self.attack(f)
            else:
                self.move(f)
            self._check_invariants()
        win = self.winner() if end_reason == "elimination" else None
        if win == "draw":
            win, end_reason = None, "mutual_elimination"
        self.log("combat_end", None, winner=win, reason=end_reason)
        survivors = [{"unit": f.uid, "hp": round(f.hp, 2), "max_hp": round(f.max_hp, 2),
                      "shield": round(f.shield_total(self.t), 2), "pos": list(f.pos)} for f in self.fighters if f.alive]
        units = [{"unit": f.uid, "champion": f.template.id, "star": f.star, "alive": f.alive, "hp": round(f.hp, 2),
                  "max_hp": round(f.max_hp, 2), "ap": f.ap, "pos": list(f.pos),
                  "died_at": None if f.died_at is None else round(f.died_at, 4), "crit_draws": f.crit.draws,
                  **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in f.stats.items()}}
                 for f in self.fighters]
        res = FightResult(winner=win, end_reason=end_reason, duration=round(self.t, 4), survivors=survivors,
                          units=units, trace=self.trace if self.trace_on else None)
        res.deciding = [{"initiative_draws": self.initiative_draws, "traits": self.trait_log}]
        return res

    def _check_invariants(self) -> None:
        seen: dict[tuple[int, int], str] = {}
        for f in self.fighters:
            if not f.alive:
                continue
            for p in (f.pos, (f.state["moving"] or {}).get("dest")):
                if p is None:
                    continue
                if p in seen and seen[p] != f.uid:
                    raise AssertionError(f"{f.uid} and {seen[p]} share hex {p} at t={self.t}")
                seen[p] = f.uid

    def attack(self, f: Fighter) -> None:
        tgt = self.acquire_target(f)
        if tgt is not None and not self.in_range(f, tgt):
            raise AssertionError(f"{f.uid} attacked {tgt.uid} out of range at t={self.t}")
        prev = getattr(self, "_ctx", None)
        self._ctx = (f, tgt)
        try:
            super().attack(f)
        finally:
            self._ctx = prev


def run_flex_fight(blue: Board, red: Board, units: dict[str, UnitTemplate], rules: CombatRules, *,
                   flex: FlexRules = FlexRules(), seed: int = 0, trial: int = 0, trace: bool = False) -> FightResult:
    return FlexFight(blue, red, units, rules, flex=flex, seed=seed, trial=trial, trace=trace).run()
