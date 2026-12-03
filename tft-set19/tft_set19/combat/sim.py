"""Event-driven fight between two boards.

Time advances from one event to the next: an attack falling due, a mana bar
filling (regeneration is continuous), or a cast finishing. Each unit keeps its
target until that target dies, then picks the nearest living enemy. Damage is
mitigated by ``100 / (100 + resist)``; shields absorb post-mitigation damage first.

The only randomness is basic-attack critical strikes. Each unit reads its crit
rolls from its own stream, keyed by (seed, trial, side, row, col). Two fights that
share a seed, trial and positions therefore see the same crit roll on the k-th attack
from each position.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from typing import Any, Callable

from .board import Board, hex_distance, to_global
from .data import CombatRules, MissingData, UnitTemplate, load_trait_breakpoints

EPS = 1e-9
ROLE_PRIORITY = {"Tank": 0, "Fighter": 1, "Marksman": 1, "Caster": 1, "Specialist": 1, "Assassin": 2}


class NotModeled(RuntimeError):
    """The fight needs a mechanic this engine does not model (e.g. movement)."""


class UnresolvedRule(RuntimeError):
    """An undocumented rule decides what happens next."""


class CritStream:
    """Lazy stream of uniform draws; ``next_crit`` consumes one draw per basic attack."""

    __slots__ = ("_rng", "chance", "draws")

    def __init__(self, material: str, chance: float):
        seed = int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big")
        self._rng = random.Random(seed)
        self.chance = chance
        self.draws = 0

    def next_crit(self) -> bool:
        self.draws += 1
        return self._rng.random() < self.chance


@dataclass
class Shield:
    amount: float
    expires: float
    source: str


@dataclass
class Fighter:
    uid: str
    team: str
    order: int
    template: UnitTemplate
    star: int
    pos: tuple[int, int]
    hp: float
    max_hp: float
    ad: float
    attack_speed: float
    armor: float
    mr: float
    range: int
    mana: float
    mana_max: float
    role: str
    crit: CritStream
    ap: float = 100.0
    alive: bool = True
    target: "Fighter | None" = None
    next_attack: float = 0.0
    casting: bool = False
    cast_end: float = 0.0
    mana_t: float = 0.0
    mana_blocked_until: float = 0.0
    shields: list[Shield] = field(default_factory=list)
    state: dict[str, Any] = field(default_factory=dict)
    died_at: float | None = None
    stats: dict[str, float] = field(default_factory=lambda: {
        "attacks": 0, "crits": 0, "casts": 0, "damage_dealt": 0.0, "damage_taken": 0.0, "shield_absorbed": 0.0,
    })

    @property
    def label(self) -> str:
        return f"{self.team}:{self.template.name}{self.star}*"

    def shield_total(self, t: float) -> float:
        return sum(s.amount for s in self.shields if s.expires > t + EPS)


@dataclass
class FightResult:
    winner: str | None
    end_reason: str
    duration: float
    survivors: list[dict[str, Any]]
    units: list[dict[str, Any]]
    trace: list[dict[str, Any]] | None
    deciding: list[dict[str, Any]] = field(default_factory=list)


def _scaled(template: UnitTemplate, star: int, rules: CombatRules) -> dict[str, float]:
    s = template.stats
    return {
        "hp": s["hp"] * rules.star_hp ** (star - 1),
        "ad": s["ad"] * rules.star_ad ** (star - 1),
        "attack_speed": s["attack_speed"],
        "armor": s["armor"],
        "mr": s["mr"],
        "range": int(s["range"]),
        "mana_start": s["mana_start"],
        "mana_max": s["mana_max"],
    }


class Fight:
    def __init__(
        self,
        blue: Board,
        red: Board,
        units: dict[str, UnitTemplate],
        rules: CombatRules,
        *,
        seed: int = 0,
        trial: int = 0,
        trace: bool = False,
    ):
        self.rules = rules
        self.t = 0.0
        self.trace_on = trace
        self.trace: list[dict[str, Any]] = []
        self.fighters: list[Fighter] = []
        missing: list[str] = []
        order = 0
        for team, board in (("blue", blue), ("red", red)):
            for p in board.units:
                if p.champion not in units:
                    raise MissingData([f"{p.champion}: no combat record in combatdata/set19_units.json"])
                tpl = units[p.champion]
                m = tpl.missing_fields()
                if m:
                    missing.extend(m)
                    continue
                if tpl.ability_kind not in ABILITIES:
                    raise NotModeled(f"{p.champion}: ability kind {tpl.ability_kind!r} is not implemented")
                st = _scaled(tpl, p.star, rules)
                if p.bonus_hp:  # an item's flat HP: added once, after star scaling, to current and maximum HP
                    st["hp"] = st["hp"] + p.bonus_hp
                pos = to_global(team, p.row, p.col)
                material = f"tft-set19-combat|{seed}|{trial}|{team}|{p.row}|{p.col}"
                f = Fighter(
                    uid=f"{team}:{p.slot}", team=team, order=order, template=tpl, star=p.star, pos=pos,
                    hp=st["hp"], max_hp=st["hp"], ad=st["ad"], attack_speed=st["attack_speed"],
                    armor=st["armor"], mr=st["mr"], range=st["range"], mana=st["mana_start"],
                    mana_max=st["mana_max"], role=tpl.role_category, crit=CritStream(material, rules.crit_chance),
                )
                ABILITIES[tpl.ability_kind].init(f)
                self.fighters.append(f)
                order += 1
        self.pending: list[list] = []  # scheduled ability impacts: [time, order, caster]
        if missing:
            raise MissingData(sorted(set(missing)))
        self.check_traits()
        for team in ("blue", "red"):
            if not any(f.team == team for f in self.fighters):
                raise NotModeled(f"{team} board is empty")

    def check_traits(self) -> None:
        """Traits are not modelled, so refuse any board on which one would activate."""
        bps = load_trait_breakpoints()
        for team in ("blue", "red"):
            seen: dict[str, tuple[str, int]] = {}
            for f in self.fighters:
                if f.team == team:
                    for tr in f.template.traits:
                        # duplicates of one champion count once (unique units), keep the highest star
                        prev = seen.get(f"{tr}|{f.template.id}")
                        if prev is None or f.star > prev[1]:
                            seen[f"{tr}|{f.template.id}"] = (tr, f.star)
            counts: dict[str, int] = {}
            for tr, star in seen.values():
                bp = bps.get(tr)
                if bp is None:
                    continue
                counts[tr] = counts.get(tr, 0) + (star if bp["counts"] == "star_levels" else 1)
            for tr, n in counts.items():
                need = bps[tr]["value"]
                if n >= need:
                    raise NotModeled(
                        f"{team} trait {tr} would be active ({n} {bps[tr]['counts'].replace('_', ' ')}, first "
                        f"breakpoint {need}); traits are not modelled"
                    )

    # ---- helpers ----------------------------------------------------
    def log(self, kind: str, actor: Fighter | None, **detail: Any) -> None:
        if self.trace_on:
            rec = {"t": round(self.t, 4), "kind": kind}
            if actor is not None:
                rec["actor"] = actor.label
            rec.update(detail)
            self.trace.append(rec)

    def enemies(self, f: Fighter) -> list[Fighter]:
        return [e for e in self.fighters if e.alive and e.team != f.team]

    def allies(self, f: Fighter) -> list[Fighter]:
        return [a for a in self.fighters if a.alive and a.team == f.team]

    def distance(self, a: Fighter, b: Fighter) -> int:
        return hex_distance(a.pos, b.pos)

    def acquire_target(self, f: Fighter) -> Fighter | None:
        if f.target is not None and f.target.alive:
            return f.target
        foes = self.enemies(f)
        if not foes:
            f.target = None
            return None
        best_d = min(self.distance(f, e) for e in foes)
        near = [e for e in foes if self.distance(f, e) == best_d]
        if len(near) > 1:
            top = min(ROLE_PRIORITY.get(e.role, 1) for e in near)
            near = [e for e in near if ROLE_PRIORITY.get(e.role, 1) == top]
        if len(near) > 1:
            raise UnresolvedRule(
                f"{f.label} has {len(near)} equally near targets of equal role priority "
                f"({', '.join(e.label for e in near)}); Riot documents no further tie-break"
            )
        tgt = near[0]
        if best_d > f.range:
            raise NotModeled(
                f"{f.label} would have to move: nearest enemy {tgt.label} is {best_d} hexes away, range {f.range}. "
                "Movement is not modelled; place units so every target stays in range."
            )
        old = f.target
        f.target = tgt
        self.log("target", f, target=tgt.label, distance=best_d, previous=old.label if old else None)
        return tgt

    # ---- mana ---------------------------------------------------------
    def advance_mana(self, t: float) -> None:
        regen = self.rules.caster_regen
        for f in self.fighters:
            if not f.alive:
                continue
            if f.role == "Caster" and not f.casting:
                start = max(f.mana_t, f.mana_blocked_until)
                if t > start and f.mana < f.mana_max:
                    f.mana = min(f.mana_max, f.mana + regen * (t - start))
            f.mana_t = t

    def gain_mana(self, f: Fighter, amount: float, why: str) -> None:
        if amount <= 0 or f.casting or self.t < f.mana_blocked_until - EPS:
            return
        f.mana += amount
        self.log("mana", f, gain=round(amount, 3), source=why, mana=round(f.mana, 3))

    def mana_full_time(self, f: Fighter) -> float | None:
        if f.casting:
            return None
        if f.mana >= f.mana_max - EPS:
            return max(self.t, f.mana_blocked_until)
        if f.role == "Caster" and self.rules.caster_regen > 0:
            start = max(self.t, f.mana_blocked_until)
            return start + (f.mana_max - f.mana) / self.rules.caster_regen
        return None

    # ---- damage -------------------------------------------------------
    def deal_damage(self, src: Fighter, dst: Fighter, raw: float, kind: str, what: str) -> float:
        if not dst.alive:
            return 0.0
        if kind == "physical":
            mult = 100.0 / (100.0 + dst.armor)
        elif kind == "magic":
            mult = 100.0 / (100.0 + dst.mr)
        elif kind == "true":
            mult = 1.0
        else:
            raise ValueError(kind)
        post = raw * mult
        left = post
        absorbed = 0.0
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
        if dst.role in self.rules.damage_mana_roles:
            gain = min(self.rules.damage_mana_cap, self.rules.damage_mana_pre * raw + self.rules.damage_mana_post * post)
            self.gain_mana(dst, gain, "damage taken")
        self.log("damage", src, target=dst.label, source=what, damage_type=kind, raw=round(raw, 3), post=round(post, 3),
                 absorbed=round(absorbed, 3), hp_after=round(max(dst.hp, 0.0), 3))
        if dst.hp <= EPS:
            dst.hp = 0.0
            dst.alive = False
            dst.died_at = self.t
            dst.casting = False
            self.log("death", dst, killed_by=src.label, source=what)
            ABILITIES[src.template.ability_kind].on_kill(self, src, dst)
        return post

    def add_shield(self, f: Fighter, amount: float, duration: float, source: str) -> None:
        f.shields.append(Shield(amount, self.t + duration, source))
        self.log("shield", f, amount=round(amount, 3), expires=round(self.t + duration, 4), source=source)

    # ---- actions ------------------------------------------------------
    def start_cast(self, f: Fighter) -> None:
        kind = ABILITIES[f.template.ability_kind]
        if kind.needs_target:
            self.acquire_target(f)
        overflow = min(max(f.mana - f.mana_max, 0.0), f.mana_max)
        f.mana = overflow
        f.casting = True
        f.cast_end = self.t + self.rules.cast_time
        f.mana_blocked_until = f.cast_end + self.rules.mana_lock
        f.stats["casts"] += 1
        delay = kind.impact_after_spend(self, f)
        if delay is not None:
            # Live timing: the damage lands at spend + delay; the cast time still ends the action lock.
            self.pending.append([self.t + delay, f.order, f])
            f.state["impact_pending"] = True
            self.log("cast_start", f, ability=f.template.ability_name, event="mana spend",
                     action_unlock_at=round(f.cast_end, 4), impact_at=round(self.t + delay, 4),
                     mana_after=round(f.mana, 3))
        else:
            self.log("cast_start", f, ability=f.template.ability_name, resolves_at=round(f.cast_end, 4),
                     mana_after=round(f.mana, 3))

    def recast(self, f: Fighter, why: str) -> None:
        """Start a free cast (no mana spent, no new mana lock) that resolves after the cast time."""
        f.casting = True
        f.cast_end = self.t + self.rules.cast_time
        f.mana_blocked_until = max(f.mana_blocked_until, f.cast_end + self.rules.mana_lock)
        self.log("cast_start", f, ability=f.template.ability_name, resolves_at=round(f.cast_end, 4), detail=why)
        if self.rules.cast_time <= EPS:
            self.finish_cast(f)

    def finish_cast(self, f: Fighter) -> None:
        f.casting = False
        kind = ABILITIES[f.template.ability_kind]
        if f.state.get("impact_pending"):
            self.log("action_unlock", f, ability=f.template.ability_name, detail="cast time over; damage still in flight")
            return
        tgt = self.acquire_target(f) if kind.needs_target else None
        if kind.needs_target and tgt is None:
            self.log("cast_fizzle", f, reason="no living enemy")
            return
        self.log("cast_resolve", f, ability=f.template.ability_name, target=tgt.label if tgt else None)
        kind.cast(self, f, tgt)

    def impact(self, f: Fighter) -> None:
        """A scheduled ability impact (live timing). It is lost if the caster died before it lands."""
        f.state["impact_pending"] = False
        if not f.alive:
            return
        kind = ABILITIES[f.template.ability_kind]
        tgt = self.acquire_target(f)
        if tgt is None:
            self.log("cast_fizzle", f, reason="no living enemy at impact")
            return
        self.log("impact", f, ability=f.template.ability_name, target=tgt.label)
        kind.cast(self, f, tgt)

    def attack(self, f: Fighter) -> None:
        tgt = self.acquire_target(f)
        if tgt is None:
            return
        d = self.distance(f, tgt)
        if d > f.range:
            raise NotModeled(f"{f.label} target {tgt.label} is {d} hexes away (range {f.range}); movement is not modelled")
        crit = f.crit.next_crit()
        raw = f.ad * (self.rules.crit_damage if crit else 1.0)
        f.stats["attacks"] += 1
        f.stats["crits"] += crit
        self.log("attack", f, target=tgt.label, crit=crit)
        per_attack = self.rules.mana_per_attack.get(f.role or "", 0.0)
        self.gain_mana(f, per_attack, "attack")  # on attack, before the hit resolves
        self.deal_damage(f, tgt, raw, "physical", "attack")
        f.next_attack = self.t + 1.0 / f.attack_speed

    # ---- main loop ----------------------------------------------------
    def winner(self) -> str | None:
        teams = {f.team for f in self.fighters if f.alive}
        if teams == {"blue"}:
            return "blue"
        if teams == {"red"}:
            return "red"
        if not teams:
            return "draw"
        return None

    def run(self) -> FightResult:
        r = self.rules
        for f in self.fighters:
            self.acquire_target(f)
            f.next_attack = 0.0 if r.first_attack == "immediate" else 1.0 / f.attack_speed
        self.log("combat_start", None, blue=[f.label for f in self.fighters if f.team == "blue"],
                 red=[f.label for f in self.fighters if f.team == "red"])
        end_reason = "elimination"
        while self.winner() is None:
            best: tuple | None = None
            for f in self.fighters:
                if not f.alive:
                    continue
                if f.casting:
                    cand = (f.cast_end, 0, f.order, "finish_cast", f)
                    best = cand if best is None or cand[:3] < best[:3] else best
                    continue
                mt = self.mana_full_time(f)
                if mt is not None:
                    cand = (mt, 1, f.order, "start_cast", f)
                    best = cand if best is None or cand[:3] < best[:3] else best
                cand = (max(f.next_attack, self.t), 2, f.order, "attack", f)
                best = cand if best is None or cand[:3] < best[:3] else best
            for item in self.pending:
                cand = (item[0], 0, item[1], "impact", item[2])
                best = cand if best is None or cand[:3] < best[:3] else best
            assert best is not None
            t_next = best[0]
            if t_next > r.time_limit + EPS:
                self.advance_mana(r.time_limit)
                self.t = r.time_limit
                end_reason = "timeout"
                self.log("timeout", None)
                break
            self.advance_mana(t_next)
            self.t = t_next
            f = best[4]
            if best[3] == "impact":
                self.pending = [x for x in self.pending if x[2] is not f or x[0] != t_next]
                self.impact(f)
            elif best[3] == "finish_cast":
                self.finish_cast(f)
            elif best[3] == "start_cast":
                self.start_cast(f)
                if r.cast_time <= EPS:
                    self.finish_cast(f)
            else:
                self.attack(f)
        win = self.winner() if end_reason == "elimination" else None
        if win == "draw":
            win = None
            end_reason = "mutual_elimination"
        self.log("combat_end", None, winner=win, reason=end_reason)
        survivors = [
            {"unit": f.label, "hp": round(f.hp, 2), "max_hp": round(f.max_hp, 2), "shield": round(f.shield_total(self.t), 2)}
            for f in self.fighters if f.alive
        ]
        units = [
            {"unit": f.label, "slot": f.uid, "star": f.star, "alive": f.alive, "hp": round(f.hp, 2),
             "max_hp": round(f.max_hp, 2), "died_at": None if f.died_at is None else round(f.died_at, 4),
             "crit_draws": f.crit.draws, **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in f.stats.items()}}
            for f in self.fighters
        ]
        return FightResult(
            winner=win, end_reason=end_reason, duration=round(self.t, 4), survivors=survivors, units=units,
            trace=self.trace if self.trace_on else None,
        )


# ---------------------------------------------------------------------------
# Abilities
# ---------------------------------------------------------------------------

class Ability:
    needs_target = True

    def init(self, f: Fighter) -> None:
        pass

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        raise NotImplementedError

    def on_kill(self, fight: Fight, f: Fighter, victim: Fighter) -> None:
        pass

    def impact_after_spend(self, fight: "Fight", f: Fighter) -> float | None:
        """Seconds from mana spend to damage when a timing profile measures it; None = resolve at cast end."""
        return None


class AhriBurnItDown(Ability):
    def init(self, f: Fighter) -> None:
        p = f.template.ability_params
        f.state.update(foxfires=p["foxfire_start"], flow=False)

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        p = f.template.ability_params
        i = f.star - 1
        scale = f.ap / 100.0
        ff = p["foxfire_damage"][i] * scale
        n = f.state["foxfires"]
        if not f.state["flow"]:
            fight.log("ability", f, detail=f"launch {n} fox-fires", per_hit=round(ff, 3))
            for _ in range(n):
                fight.deal_damage(f, target, ff, "magic", "fox-fire")
        else:
            heart = p["heart_damage"][i] * scale
            near = [e for e in fight.enemies(f) if fight.distance(target, e) <= p["split_radius_hexes"]]
            fight.log("ability", f, detail=f"flow: heart + split {n} fox-fires over {len(near)} enemies",
                      heart=round(heart, 3), per_hit=round(ff, 3))
            fight.deal_damage(f, target, heart, "magic", "heart")
            if near:
                for k in range(n):  # round-robin split, target first
                    fight.deal_damage(f, near[k % len(near)], ff, "magic", "fox-fire")
        before = f.state["foxfires"]
        f.state["foxfires"] = min(p["foxfire_cap"], before + p["foxfire_gain"][i])
        if not f.state["flow"] and f.state["foxfires"] >= p["foxfire_cap"]:
            f.state["flow"] = True
            fight.log("ability_state", f, detail="enters flow state", foxfires=f.state["foxfires"])
        else:
            fight.log("ability_state", f, foxfires=f.state["foxfires"], flow=f.state["flow"])


class TaricGoodReverberations(Ability):
    needs_target = False

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        p = f.template.ability_params
        amount = p["shield"][f.star - 1] * f.ap / 100.0
        fight.add_shield(f, amount, p["duration"], "Taric self")
        damaged = [a for a in fight.allies(f) if a is not f and a.hp < a.max_hp - EPS
                   and fight.distance(f, a) <= p["ally_radius_hexes"]]
        if damaged:
            damaged.sort(key=lambda a: (fight.distance(f, a), a.order))
            fight.add_shield(damaged[0], amount, p["duration"], "Taric ally")


class NeekoFanClub(Ability):
    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        p = f.template.ability_params
        for _ in range(p["streams"]):
            fight.deal_damage(f, target, p["stream_damage"][f.star - 1] * f.ap / 100.0, "magic", "confetti stream")

    def on_kill(self, fight: Fight, f: Fighter, victim: Fighter) -> None:
        f.ap += f.template.ability_params["ap_on_kill"]
        fight.log("ability_state", f, detail="kill grants Ability Power", ap=f.ap)


class SyndraServesUp(Ability):
    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        p = f.template.ability_params
        others = [e for e in fight.enemies(f) if e is not target]
        fight.deal_damage(f, target, p["primary_damage"][f.star - 1] * f.ap / 100.0, "magic", "volleyball")
        if others:
            raise UnresolvedRule(
                "Syndra's volleyball bounces 'to an enemy behind them with the least items'; no source defines 'behind'. "
                "Use a board with a single enemy."
            )


class KarthusRequiem(Ability):
    def init(self, f: Fighter) -> None:
        f.state.update(recast_scale=None)

    def impact_after_spend(self, fight: "Fight", f: Fighter) -> float | None:
        # Only ordinary (mana-spending) casts were measured; on-kill recasts keep the cast-time delay.
        return fight.rules.requiem_impact_after_spend

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        p = f.template.ability_params
        scale = f.state["recast_scale"] or 1.0
        f.state["recast_scale"] = None
        fight.deal_damage(f, target, p["damage"][f.star - 1] * scale * f.ap / 100.0, "magic",
                          "requiem" if scale == 1.0 else f"requiem recast x{scale:.3g}")
        if not target.alive and fight.enemies(f):
            nxt = scale * p["recast_effectiveness"]
            f.state["recast_scale"] = nxt
            fight.recast(f, f"recast at {nxt:.0%}")


class NoAbility(Ability):
    """Test dummies: never casts anything."""

    needs_target = False

    def cast(self, fight: Fight, f: Fighter, target: Fighter | None) -> None:
        pass


ABILITIES: dict[str, Ability] = {
    "none": NoAbility(),
    "ahri_burn_it_down": AhriBurnItDown(),
    "taric_good_reverberations": TaricGoodReverberations(),
    "neeko_fan_club": NeekoFanClub(),
    "syndra_serves_up": SyndraServesUp(),
    "karthus_requiem": KarthusRequiem(),
}


def run_fight(
    blue: Board, red: Board, units: dict[str, UnitTemplate], rules: CombatRules,
    *, seed: int = 0, trial: int = 0, trace: bool = False,
) -> FightResult:
    return Fight(blue, red, units, rules, seed=seed, trial=trial, trace=trace).run()
