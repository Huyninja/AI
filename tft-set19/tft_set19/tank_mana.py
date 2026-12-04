"""Tank mana from damage taken: evidence by component, a hand example, the Taric 3-star threshold, and experimental
one-factor variants (``examples/tank_mana``). Experimental: nothing here changes a launch or dated-balance output.

Both engines grant a Tank ``min(cap, pre * raw + post * post_mitigation)`` mana per damage instance
(``sim.Fight.deal_damage`` and ``flex2.FlexFight2.deal_damage``), where ``post_mitigation`` is measured before shields
absorb anything, so shield-absorbed damage counts in full. Gains are dropped while casting and for
``mana_lock_after_cast`` after the cast ends; overflow above max is kept up to one cast. Neither engine implements
Riot's 14.15 note that "units are mana-locked when self-shielded"; under that variant the hit that breaks the
shield is judged after its absorption by default (``ORDERS`` lists the unresolved alternative). The evidence for each component is in
``research/combat-19.1/tank_mana_evidence.json``.

Variants change one causal factor each, in a subclass of the core fight (``sim.py`` and every profile hash stay
unchanged):

* ``self_shield_lock`` - no mana while the unit's own ability shield (source ``"<name> self"``) is up; the lock ends
  when that shield breaks or expires (Riot 14.15, carried forward);
* ``damage_overflow_discarded`` - mana from damage taken stops at max; overflow from other sources still carries
  (Riot 14.15 grants above-max mana "from sources besides taking damage" after the cast and is silent on damage);
* ``pre_zero`` - no pre-mitigation term (Riot 11.9 introduced the 1%; no later Riot note restates or removes it);
* ``no_cap`` - no 42.5 cap (community source only).

``python -m tft_set19.tank_mana`` writes ``results.json`` and ``report.md``. The established coach decision
(roll or hold for the third Ahri against Taric 3-star, seed 19, 20,000 trials, live timing) is re-run only for a
variant that changes at least one fight its boards play. At the published budget the baseline is read from the
published examples (same data and code path); at any other trials or seed it is computed at that budget.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import balance as BAL
from .advisor import FightCache, load_decision, recommendation, run_decision
from .combat import sim
from .combat.board import board_from_dict, load_board
from .combat.data import load_rules, load_units

ROOT = BAL.ROOT
OUT = ROOT / "examples" / "tank_mana"
EVIDENCE = ROOT / "research" / "combat-19.1" / "tank_mana_evidence.json"
DEC = "19.1-2026-12-02"
VERSIONS = (BAL.LAUNCH, DEC)
EPS = sim.EPS
VARIANTS: dict[str, dict[str, Any]] = {
    "baseline": {"factor": "none (the published rule)", "rules": None},
    "self_shield_lock": {"factor": "mana lock while self-shielded", "rules": None},
    "damage_overflow_discarded": {"factor": "overflow from damage taken", "rules": None},
    "pre_zero": {"factor": "pre-mitigation rate 1% -> 0%", "rules": {"damage_mana_pre": 0.0}},
    "no_cap": {"factor": "per-instance cap 42.5 -> none", "rules": {"damage_mana_cap": 1e9}},
}
# Unresolved event order under self_shield_lock: is the hit that breaks the shield judged before or after it absorbs?
ORDERS = ("after_absorption", "before_absorption")
DECISION = ROOT / "decisions" / "ahri_third_copy_vs_taric3.json"
BOARDS = {"ahri1": "blue_taric1_ahri1_front.json", "ahri2": "blue_taric1_ahri2_front.json"}
SEED, TRIALS, TIMING = 19, 20_000, "live"
WORKED = {"seed": 19, "trial": 572}
PUBLISHED = {BAL.LAUNCH: ROOT / "examples" / "advise_ahri_third_copy_vs_taric3_live_seed19_20k.json",
             DEC: ROOT / "examples" / "balance_2026_12_02" / "results.json"}


class TankManaFight(sim.Fight):
    """``sim.Fight`` with one experimental mana factor changed. ``baseline`` is the unmodified engine."""

    def __init__(self, *a, variant: str = "baseline", order: str = "after_absorption", **kw):
        if variant not in VARIANTS:
            raise ValueError(f"unknown tank-mana variant {variant!r}; choose from {', '.join(VARIANTS)}")
        if order not in ORDERS:
            raise ValueError(f"unknown self-shield event order {order!r}; choose from {', '.join(ORDERS)}")
        self.variant, self.order = variant, order
        self.blocked: dict[str, float] = {}
        self._hit_start: dict[str, bool] = {}
        super().__init__(*a, **kw)

    @staticmethod
    def self_shielded(f, t: float) -> bool:
        return any(s.source.endswith(" self") and s.amount > EPS and s.expires > t + EPS for s in f.shields)

    def deal_damage(self, src, dst, raw: float, kind: str, what: str) -> float:
        if self.variant == "self_shield_lock" and self.order == "before_absorption":
            self._hit_start[dst.label] = self.self_shielded(dst, self.t)
            try:
                return super().deal_damage(src, dst, raw, kind, what)
            finally:
                self._hit_start.pop(dst.label, None)
        return super().deal_damage(src, dst, raw, kind, what)

    def locked_by_self_shield(self, f, why: str) -> bool:
        """``after_absorption`` (default): the shield state after this hit's absorption decides, so the hit that breaks
        the shield gains mana. ``before_absorption``: the state when the hit starts decides, so it gains none. No
        source settles which; a later hit gains mana under both."""
        if why == "damage taken" and f.label in self._hit_start:
            return self._hit_start[f.label]
        return self.self_shielded(f, self.t)

    def gain_mana(self, f, amount: float, why: str) -> None:
        if amount > 0 and not f.casting and self.t >= f.mana_blocked_until - EPS:
            if self.variant == "self_shield_lock" and self.locked_by_self_shield(f, why):
                self.blocked[f.label] = self.blocked.get(f.label, 0.0) + amount
                return
            if self.variant == "damage_overflow_discarded" and why == "damage taken" and f.mana + amount > f.mana_max:
                lost = f.mana + amount - max(f.mana, f.mana_max)
                self.blocked[f.label] = self.blocked.get(f.label, 0.0) + lost
                amount = max(f.mana_max - f.mana, 0.0)
        super().gain_mana(f, amount, why)


def rules_for(variant: str, timing: str = TIMING, crit: bool = True):
    r = load_rules().with_timing_profile(timing)
    if not crit:
        r = r.with_overrides({"crit_chance": 0.0})
    return r.with_overrides(VARIANTS[variant]["rules"])


def run_fight(blue, red, units, rules, *, variant: str, seed: int, trial: int, trace: bool = False,
              order: str = "after_absorption"):
    if variant == "baseline":
        return sim.run_fight(blue, red, units, rules, seed=seed, trial=trial, trace=trace)
    return TankManaFight(blue, red, units, rules, seed=seed, trial=trial, trace=trace, variant=variant,
                         order=order).run()


# ---------------------------------------------------------------------------------------------------------------
# Hand example: one Tank, shielded and unshielded hits, the cap, overflow, the cast lock, and a non-tank control.

HAND_BLUE = {"name": "hand tank", "units": [{"champion": "DA_Taric19", "star": 3, "row": 1, "col": 4, "slot": "tank"},
                                            {"champion": "DA_19_Ahri", "star": 1, "row": 4, "col": 4, "slot": "caster"}]}
HAND_RED = {"name": "hand source", "units": [{"champion": "DA_Karthus19", "star": 1, "row": 1, "col": 4,
                                              "slot": "source"}]}
# (label, target slot, raw, damage type, shield added just before the hit)
HAND_STEPS = (("unshielded physical", "tank", 100.0, "physical", 0.0),
              ("same hit into a 50 shield", "tank", 100.0, "physical", 50.0),
              ("large magic hit (capped)", "tank", 1500.0, "magic", 0.0),
              ("hit that overflows max mana", "tank", 600.0, "physical", 0.0),
              ("non-tank control: caster hit", "caster", 100.0, "physical", 0.0))


def hand_expected() -> list[dict[str, Any]]:
    """The same steps by hand: Taric 3-star 2268 HP, 40 Armor, 40 MR, 30/90 mana; Ahri (Caster) 0/30."""
    mana, hp, rows = {"tank": 30.0, "caster": 0.0}, {"tank": 700.0 * 1.8 * 1.8, "caster": 850.0}, []
    for label, slot, raw, kind, shield in HAND_STEPS:
        post = raw * 100.0 / 140.0
        hp[slot] -= max(post - shield, 0.0)
        gain = min(42.5, 0.01 * raw + 0.03 * post) if slot == "tank" else 0.0
        mana[slot] += gain
        rows.append({"step": label, "post": post, "absorbed": min(shield, post), "gain": gain, "mana": mana[slot],
                     "hp": hp[slot]})
    return rows


def _hand_core(variant: str) -> dict[str, Any]:
    units = load_units()
    rules = rules_for(variant, timing="original", crit=False)
    f = TankManaFight(board_from_dict(HAND_BLUE), board_from_dict(HAND_RED), units, rules, variant=variant, trace=True)
    return _drive(f, f.add_shield)


def _hand_flex() -> dict[str, Any]:
    from . import four_unit_v2 as V
    from .combat.flex2 import FlexFight2
    rec, units, rules, flex = V.fight_inputs(V.DEFAULT_PROFILE)
    rules = rules.with_overrides({"crit_chance": 0.0})
    f = FlexFight2(V.board(HAND_BLUE), V.board(HAND_RED), units, rules, flex=flex, seed=0, trace=True)
    return _drive(f, f.add_shield, profile=V.DEFAULT_PROFILE)


def _drive(f, add_shield, profile: str | None = None) -> dict[str, Any]:
    by = {x.uid.split(":")[1]: x for x in f.fighters}
    src = by["source"]
    rows = []
    for label, slot, raw, kind, shield in HAND_STEPS:
        dst = by[slot]
        if shield:
            add_shield(dst, shield, 4.0, "test shield")
        m0 = dst.mana
        f.deal_damage(src, dst, raw, kind, "hand")
        d = next(e for e in reversed(f.trace) if e["kind"] == "damage")
        rows.append({"step": label, "post": d["post"], "absorbed": d["absorbed"], "gain": round(dst.mana - m0, 6),
                     "mana": round(dst.mana, 6), "hp": round(dst.hp, 6)})
    # the cast: overflow carried, then a hit during the cast and lock gains nothing
    tank = by["tank"]
    f.start_cast(tank)
    after_cast = tank.mana
    m0 = tank.mana
    f.deal_damage(src, tank, 100.0, "physical", "hand")
    out = {"rows": rows, "overflow_after_cast_start": round(after_cast, 6),
           "gain_during_cast": round(tank.mana - m0, 6), "engine": type(f).__name__}
    if profile:
        out["profile"] = profile
    return out


SHIELD_HITS = (("absorbed, shield holds", 100.0), ("breaks the shield", 700.0), ("next hit, no shield", 100.0))


def _self_shield_demo(variant: str, order: str = "after_absorption") -> dict[str, Any]:
    """Taric 3-star casts (500 self shield, 4 s); after the 1 s lock three physical hits land: one the shield absorbs
    in full, one that breaks it, and one after it is gone. 40 Armor: post = raw x 100/140."""
    f = TankManaFight(board_from_dict(HAND_BLUE), board_from_dict(HAND_RED), load_units(),
                      rules_for(variant, timing="original", crit=False), variant=variant, order=order, trace=True)
    by = {x.uid.split(":")[1]: x for x in f.fighters}
    tank, src = by["tank"], by["source"]
    tank.mana = tank.mana_max
    f.start_cast(tank)
    f.t = tank.cast_end
    f.finish_cast(tank)
    f.t = tank.mana_blocked_until + 0.25
    m0, hits = tank.mana, []
    for label, raw in SHIELD_HITS:
        before = tank.mana
        f.deal_damage(src, tank, raw, "physical", "hand")
        d = next(e for e in reversed(f.trace) if e["kind"] == "damage")
        hits.append({"hit": label, "raw": raw, "post": d["post"], "absorbed": d["absorbed"],
                     "shield_after": round(sum(s.amount for s in tank.shields), 3), "gain": round(tank.mana - before, 6)})
    return {"t": round(f.t, 4), "mana_before": round(m0, 6), "hits": hits, "mana_after": round(tank.mana, 6),
            "event_order": order if variant == "self_shield_lock" else None}


def self_shield_expected() -> list[float]:
    """Hand gains per SHIELD_HITS row with no lock: min(42.5, 1% raw + 3% post)."""
    return [min(42.5, 0.01 * raw + 0.03 * raw * 100 / 140) for _, raw in SHIELD_HITS]


def hand() -> dict[str, Any]:
    core = {v: _hand_core(v) for v in ("baseline", "damage_overflow_discarded", "pre_zero", "no_cap")}
    flex = _hand_flex()
    exp = hand_expected()
    for v in ("baseline",):
        for a, b in zip(core[v]["rows"], exp):
            assert abs(a["gain"] - b["gain"]) < 1e-6 and abs(a["hp"] - b["hp"]) < 1e-6, (a, b)
    assert [(r["gain"], r["hp"]) for r in flex["rows"]] == [(r["gain"], r["hp"]) for r in core["baseline"]["rows"]]
    return {"expected": exp, "core": core, "flex2": flex,
            "self_shield": {"baseline": _self_shield_demo("baseline"),
                            "self_shield_lock": _self_shield_demo("self_shield_lock", "after_absorption"),
                            "self_shield_lock/before_absorption": _self_shield_demo("self_shield_lock",
                                                                                    "before_absorption")}}


# ---------------------------------------------------------------------------------------------------------------
# The worked replay: trial 572, Ahri 2-star vs Taric 3-star (live timing, crits on).

class _Probe(TankManaFight):
    """Snapshots Taric 3-star's engine state at two named Ahri events, after every earlier event at the same time:

    * ``ahri_cast_start`` - Ahri's mana spend (``start_cast``), the point where her final cast is committed;
    * ``ahri_cast_resolve`` - the cast time later (``finish_cast``), just before the fox-fires deal damage.
    """

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.snaps: list[dict[str, Any]] = []
        self.breaks: list[dict[str, Any]] = []  # Taric's self shield broken by a hit, and the next hit after it

    def _snap(self, event: str, f) -> None:
        if not f.label.startswith("blue:Ahri"):
            return
        tar = next(x for x in self.fighters if x.label.startswith("red:Taric"))
        self.snaps.append({"event": event, "t": round(self.t, 4), "trace_index": len(self.trace),
                           "taric": {"mana": round(tar.mana, 3), "casting": tar.casting,
                                     "mana_blocked_until": round(tar.mana_blocked_until, 4),
                                     "shield": round(tar.shield_total(self.t), 3), "alive": tar.alive,
                                     "self_shielded": self.self_shielded(tar, self.t)}})

    def deal_damage(self, src, dst, raw: float, kind: str, what: str) -> float:
        if not dst.label.startswith("red:Taric") or not dst.alive:
            return super().deal_damage(src, dst, raw, kind, what)
        before, m0 = self.self_shielded(dst, self.t), dst.mana
        out = super().deal_damage(src, dst, raw, kind, what)
        after = self.self_shielded(dst, self.t)
        hit = {"t": round(self.t, 4), "source": what, "gain": round(dst.mana - m0, 3)}
        if before and not after:
            self.breaks.append({"break_hit": hit, "next_hit": None})
        elif not before and self.breaks and self.breaks[-1]["next_hit"] is None:
            self.breaks[-1]["next_hit"] = hit
        return out

    def start_cast(self, f) -> None:
        self._snap("ahri_cast_start", f)
        super().start_cast(f)

    def finish_cast(self, f) -> None:
        self._snap("ahri_cast_resolve", f)
        super().finish_cast(f)


def ledger(version: str, variant: str, *, seed: int = WORKED["seed"], trial: int = WORKED["trial"],
           order: str = "after_absorption") -> dict[str, Any]:
    """Taric's mana at Ahri's final cast, read from the engine's state (not reconstructed from the last gain).

    The trace's last ``mana`` event before the cast is not the state: a later spend (``cast_start``) leaves only the
    overflow. At launch Taric reaches 90.24 at 23.75 s and spends it at once (0.24 left), so at Ahri's 25.0 s cast he
    holds 0.24."""
    units = BAL.apply(load_units(), version)
    f = _Probe(load_board(ROOT / "boards" / BOARDS["ahri2"]), load_board(ROOT / "boards" / "red_taric3.json"),
               units, rules_for(variant), seed=seed, trial=trial, trace=True, variant=variant, order=order)
    r = f.run()
    casts, acc = [], {"attack": 0.0, "damage taken": 0.0}
    for e in r.trace:
        if not (e.get("actor") or "").startswith("red:Taric"):
            continue
        if e["kind"] == "mana":
            acc[e["source"]] = acc.get(e["source"], 0.0) + e["gain"]
        elif e["kind"] == "cast_start":
            casts.append({"t": e["t"], "mana_after": e["mana_after"],
                          "since_last_cast": {k: round(v, 3) for k, v in acc.items()}})
            acc = {"attack": 0.0, "damage taken": 0.0}
        elif e["kind"] == "shield":
            casts[-1]["shield_at"] = e["t"]
    ahri = [e["t"] for e in r.trace if e["kind"] == "ability" and e.get("actor", "").startswith("blue:Ahri")]
    final = {}
    for s in f.snaps:
        if s["event"] == "ahri_cast_start":
            final = {"ahri_cast_start": s}
        elif final:
            final["ahri_cast_resolve"] = s
    for s in final.values():
        same = [e for e in r.trace[:s["trace_index"]] if e["t"] == s["t"]]
        s["same_time_events_before"] = [f"{e['kind']} {e.get('actor', '')}".strip() for e in same]
        s["taric_casts_before"] = [c["t"] for c in casts if c["t"] <= s["t"]]
        del s["trace_index"]
    taric = next(u for u in r.units if u["unit"].startswith("red:Taric"))
    blocked = {k: round(v, 3) for k, v in f.blocked.items()}
    return {"winner": r.winner, "duration": r.duration, "taric_casts": casts, "ahri_casts": ahri,
            "taric_at_ahri_final_cast": final, "taric_mana_max": 90, "taric_alive": taric["alive"],
            "variant_withheld_mana": blocked, "self_shield_breaks": f.breaks, "event_order": order,
            "command": (f"python -m tft_set19.tank_mana replay --balance {version} --variant {variant} "
                        f"--seed {seed} --trial {trial} --order {order}")}


# ---------------------------------------------------------------------------------------------------------------
# Fight sweep over every combat stream k of the decision's two boards, and the coach decision.

def sweep(version: str, variant: str, trials: int = TRIALS, seed: int = SEED,
          order: str = "after_absorption") -> dict[str, list[tuple]]:
    """Per board, per k: (blue won, duration, red shields cast, first red shield time)."""
    dec = load_decision(DECISION)
    units, rules = BAL.apply(load_units(), version), rules_for(variant)
    out = {}
    for name, b in BOARDS.items():
        board = load_board(ROOT / "boards" / b)
        rows = []
        for k in range(trials):
            r = run_fight(board, dec.opponent, units, rules, variant=variant, seed=seed, trial=k, trace=True,
                          order=order)
            sh = [e["t"] for e in r.trace if e["kind"] == "shield" and e["actor"].startswith("red:")]
            rows.append((r.winner == "blue", r.duration, len(sh), sh[0] if sh else None))
        out[name] = rows
    return out


def _sweep_summary(base: dict[str, list[tuple]], var: dict[str, list[tuple]]) -> dict[str, Any]:
    out = {}
    for name in BOARDS:
        a, b = base[name], var[name]
        first = [x[3] for x in b if x[3] is not None]
        out[name] = {"fights": len(b), "wins": sum(x[0] for x in b), "baseline_wins": sum(x[0] for x in a),
                     "win_to_loss": sum(x[0] and not y[0] for x, y in zip(a, b)),
                     "loss_to_win": sum(y[0] and not x[0] for x, y in zip(a, b)),
                     "fights_changed": sum(x != y for x, y in zip(a, b)),
                     "red_shields_mean": sum(x[2] for x in b) / len(b),
                     "first_red_shield_mean": sum(first) / len(first) if first else None,
                     "first_shield_moved": sum(x[3] != y[3] for x, y in zip(a, b))}
    return out


def _published_rows(version: str) -> list[dict[str, Any]]:
    """Baseline recommendations per lobby, from the published runs (same seed, trials, timing and code path)."""
    doc = json.loads(PUBLISHED[version].read_text(encoding="utf-8"))
    if version == BAL.LAUNCH:
        out = []
        for v in doc["variants"]:
            plans = sorted(v["plans"], key=lambda p: -p["win"]["p"])
            grp = sorted(v["indistinguishable_on_win"])
            top = plans[0]["name"] if len(grp) == 1 else max((p for p in v["plans"] if p["name"] in grp),
                                                               key=lambda p: p["gold_left_mean"])["name"]
            out.append({"lobby": v["name"], "top": top, "group": grp,
                        "win": {p["name"]: p["win"]["p"] for p in v["plans"]}})
        return out
    a = next(x for x in doc["advisor"] if x["decision"].endswith("ahri_third_copy_vs_taric3.json") and x["seed"] == SEED)
    return [{"lobby": r["lobby"], "top": r["top"][DEC], "group": None,
             "win": {n: p["win"][DEC] for n, p in r["plans"].items()}} for r in a["rows"]]


def baseline_rows(version: str, trials: int = TRIALS, seed: int = SEED) -> tuple[list[dict[str, Any]], str]:
    """Baseline recommendations per lobby at the same trials and seed as the variant runs.

    At the published budget they are read from the published runs (same data and code path); at any other budget
    they are computed here with no variant, so a comparison never pairs runs of different size or seed."""
    if (trials, seed) == (TRIALS, SEED):
        return _published_rows(version), "published"
    res = run_decision(load_decision(DECISION), trials=trials, seed=seed, timing_profile=TIMING, balance=version)
    rows = []
    for v in res["variants"]:
        rec = recommendation(v)
        rows.append({"lobby": v["name"], "top": rec["top"], "group": rec["group"],
                     "win": {q["name"]: q["win"]["p"] for q in v["plans"]}})
    return rows, f"computed here with no variant ({trials:,} trials, seed {seed})"


def coach(version: str, variant: str, base: dict[str, list[tuple]], trials: int = TRIALS, seed: int = SEED,
          baseline: tuple[list[dict[str, Any]], str] | None = None) -> dict[str, Any]:
    dec = load_decision(DECISION)
    res = run_decision(dec, trials=trials, seed=seed, timing_profile=TIMING, balance=version, keep_cache=True,
                       fight_variant=variant)
    cache: FightCache = res.pop("_cache")
    keys = {name: FightCache.key(load_board(ROOT / "boards" / b)) for name, b in BOARDS.items()}
    paired = {}
    for name, bk in keys.items():
        ks = [k for (_, b, k) in cache.cache if b == bk]
        changed = [k for k in ks if cache.cache[(cache.profile, bk, k)][0] != base[name][k][0]]
        paired[name] = {"fights": len(ks), "winner_changed": len(changed)}
    rows_b, source = baseline or baseline_rows(version, trials, seed)
    pub = {r["lobby"]: r for r in rows_b}
    rows = []
    for v in res["variants"]:
        rec = recommendation(v)
        p = pub[v["name"]]
        rows.append({"lobby": v["name"], "recommendation": rec["text"], "top": rec["top"], "group": rec["group"],
                     "margin": [rec["margin"], *rec["margin_ci95"]],
                     "win": {q["name"]: q["win"]["p"] for q in v["plans"]},
                     "baseline_top": p["top"], "baseline_win": p["win"], "action_changed": p["top"] != rec["top"]})
    return {"variant": variant, "balance": version, "fights": paired, "lobbies": len(rows), "baseline": source,
            "trials": trials, "seed": seed, "action_changes": sum(r["action_changed"] for r in rows), "rows": rows}


def order_sensitivity(version: str, trials: int = TRIALS, seed: int = SEED) -> dict[str, Any]:
    """self_shield_lock under both event orders for the hit that breaks the shield, paired fight by fight."""
    a = sweep(version, "self_shield_lock", trials, seed, order="after_absorption")
    b = sweep(version, "self_shield_lock", trials, seed, order="before_absorption")
    return _sweep_summary(a, b)


def collect(*, trials: int = TRIALS, seed: int = SEED) -> dict[str, Any]:
    res: dict[str, Any] = {"schema": "tft-set19-tank-mana/v2", "experimental": True,
                           "variants": {k: v["factor"] for k, v in VARIANTS.items()},
                           "evidence": str(EVIDENCE.relative_to(ROOT)).replace("\\", "/"),
                           "hand": hand(),
                           "worked": worked(),
                           "budget": {"trials": trials, "seed": seed, "timing": TIMING}}
    base = {v: sweep(v, "baseline", trials, seed) for v in VERSIONS}
    res["sweep"], res["coach"] = {}, []
    for version in VERSIONS:
        res["sweep"][version] = {}
        baseline = None
        for var in VARIANTS:
            s = base[version] if var == "baseline" else sweep(version, var, trials, seed)
            res["sweep"][version][var] = _sweep_summary(base[version], s)
            moved = sum(x["fights_changed"] for x in res["sweep"][version][var].values())
            if var != "baseline" and moved:
                baseline = baseline or baseline_rows(version, trials, seed)
                res["coach"].append(coach(version, var, base[version], trials, seed, baseline))
            elif var != "baseline":
                res["coach"].append({"variant": var, "balance": version, "skipped": True, "trials": trials,
                                     "seed": seed, "why": "0 of the decision's fights change (both boards, every k), "
                                     "so every lobby's result equals the baseline at the same budget by construction"})
    res["order_sensitivity"] = {v: order_sensitivity(v, trials, seed) for v in VERSIONS}
    return res


def worked() -> dict[str, Any]:
    out = {v: {var: ledger(v, var) for var in VARIANTS} for v in VERSIONS}
    for v in VERSIONS:
        out[v]["self_shield_lock/before_absorption"] = ledger(v, "self_shield_lock", order="before_absorption")
    return out


# ---------------------------------------------------------------------------------------------------------------

def _f(x, n=3):
    return "—" if x is None else f"{x:.{n}f}"


def render(res: dict[str, Any]) -> str:
    ev = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    L = ["# Tank mana from damage taken (experimental)", "",
         "Evidence per component (full quotes and dates in "
         f"`{res['evidence']}`). A search that finds no newer text is a carry-forward, not launch confirmation.", "",
         "| Component | Engine value | Status | Latest source | Applies from |", "|---|---|---|---|---|"]
    for c in ev["components"]:
        L.append(f"| {c['component']} | {c['engine']} | {c['status']} | {c['latest_source']} | {c['applies_from']} |")
    h = res["hand"]
    L += ["", "## Hand example (Taric 3★ tank, Karthus source, Ahri as the non-tank control)", "",
          "Gain = min(42.5, 1% × raw + 3% × post-mitigation); post = raw × 100 / 140 at 40 Armor or MR. "
          "Both engines (core `Fight`, full-board `FlexFight2`) give the same numbers.", "",
          "| Step | Post | Absorbed | Hand gain | Core gain | Full-board gain | Mana | HP |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for e, c, x in zip(h["expected"], h["core"]["baseline"]["rows"], h["flex2"]["rows"]):
        L.append(f"| {e['step']} | {e['post']:.3f} | {e['absorbed']:.3f} | {e['gain']:.4f} | {c['gain']:.4f} | "
                 f"{x['gain']:.4f} | {c['mana']:.4f} | {c['hp']:.3f} |")
    hb, hd = h["core"]["baseline"], h["core"]["damage_overflow_discarded"]
    L += ["", f"Cast start keeps the overflow: {hb['overflow_after_cast_start']:.4f} mana "
              f"(damage-overflow variant: {hd['overflow_after_cast_start']:.4f}). A hit during the cast gains "
              f"{hb['gain_during_cast']:g}. Pre-zero: the capped hit gains "
              f"{h['core']['pre_zero']['rows'][2]['gain']:.4f}; no-cap: {h['core']['no_cap']['rows'][2]['gain']:.4f}.",
          ""]
    ss = h["self_shield"]
    L += [f"Self-shield (Riot 14.15 lock, experimental): Taric casts (500 shield), the 1 s lock ends at "
          f"{ss['baseline']['t']:g} s, then three physical hits land. The order is not settled by any source: "
          "`after_absorption` judges the breaking hit after its absorption (it gains), `before_absorption` before "
          "(it gains nothing). A later hit gains under both.", "",
          "| Hit | Raw | Post | Absorbed | Shield after | Gain: engine | Gain: lock, after_absorption | "
          "Gain: lock, before_absorption |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for a, b, c in zip(ss["baseline"]["hits"], ss["self_shield_lock"]["hits"],
                       ss["self_shield_lock/before_absorption"]["hits"]):
        L.append(f"| {a['hit']} | {a['raw']:g} | {a['post']:.3f} | {a['absorbed']:.3f} | {a['shield_after']:.3f} | "
                 f"{a['gain']:.4f} | {b['gain']:.4f} | {c['gain']:.4f} |")
    L += ["", f"## Worked replay: seed {WORKED['seed']}, trial {WORKED['trial']} "
              "(Ahri 2★ + Taric 1★ vs Taric 3★, live timing, crits on)", "",
          "Taric's mana is read from the engine at two named events of Ahri's final cast, after every earlier event "
          "at the same time and every earlier spend: `cast start` (her mana spend) and `cast resolve` (0.5 s later, "
          "before her fox-fires deal damage). Taric casts at 90.", "",
          "| Balance | Variant | Winner | Duration | Taric casts (t: attack + damage mana since previous) | "
          "Taric mana at Ahri's final cast start / resolve | Taric shield broken by a hit (that hit's gain; next hit) |",
          "|---|---|---|---:|---|---:|---|"]
    for v in VERSIONS:
        for var, w in res["worked"][v].items():
            casts = "; ".join(f"{c['t']:g} s: {c['since_last_cast']['attack']:g} + {c['since_last_cast']['damage taken']:g}"
                              for c in w["taric_casts"])
            fin = w["taric_at_ahri_final_cast"]
            cs, cr = fin["ahri_cast_start"], fin.get("ahri_cast_resolve")
            at = (f"{cs['taric']['mana']:.3f} at {cs['t']:g} s / "
                  + (f"{cr['taric']['mana']:.3f} at {cr['t']:g} s" if cr else "—"))
            br = "; ".join(f"{b['break_hit']['t']:g} s {b['break_hit']['source']} (+{b['break_hit']['gain']:g}; "
                           + (f"next {b['next_hit']['t']:g} s +{b['next_hit']['gain']:g})" if b["next_hit"] else "no next hit)")
                           for b in w["self_shield_breaks"]) or "none"
            L.append(f"| {v} | {var} | {w['winner']} | {w['duration']:.4f} | {casts} | {at} | {br} |")
    L += ["", "```", res["worked"][BAL.LAUNCH]["baseline"]["command"], res["worked"][DEC]["baseline"]["command"], "```",
          "", f"## Every combat stream of the decision's boards ({res['budget']['trials']:,} k per board, seed "
              f"{res['budget']['seed']}, live timing)", "",
          "| Balance | Variant | Board | Wins (baseline → variant) | Win→loss | Loss→win | Fights changed | "
          "First Taric shield moved | Mean first shield (s) | Mean shields |", "|---|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for v in VERSIONS:
        for var, s in res["sweep"][v].items():
            for b, x in s.items():
                L.append(f"| {v} | {var} | {b} | {x['baseline_wins']:,} → {x['wins']:,} of {x['fights']:,} | "
                         f"{x['win_to_loss']:,} | {x['loss_to_win']:,} | {x['fights_changed']:,} | "
                         f"{x['first_shield_moved']:,} | {_f(x['first_red_shield_mean'])} | {x['red_shields_mean']:.3f} |")
    n_k = res["budget"]["trials"]
    L += ["", "**What each variant moves** (decision boards, every k, both balance versions). Fight winners are "
              "matched fights (same board, k and balance version, baseline vs variant); coach actions are the "
              "recommended plan per lobby against a baseline at the same trials and seed.", "",
          "| Variant | First Taric shield moved | Ahri 2★ board mean Taric shields, baseline/variant (launch; Dec 2) | "
          "Fight winners changed | Coach actions changed |", "|---|---|---|---|---|"]
    for var in VARIANTS:
        if var == "baseline":
            continue
        sw = [res["sweep"][v][var] for v in VERSIONS]
        n = sum(x["fights"] for s in sw for x in s.values())
        moved = sum(x["first_shield_moved"] for s in sw for x in s.values())
        count = "; ".join(f"{res['sweep'][v]['baseline']['ahri2']['red_shields_mean']:.3f}/"
                          f"{res['sweep'][v][var]['ahri2']['red_shields_mean']:.3f}" for v in VERSIONS)
        wins = sum(x["win_to_loss"] + x["loss_to_win"] for s in sw for x in s.values())
        ran = [c for c in res["coach"] if c["variant"] == var and not c.get("skipped")]
        acts = (f"{sum(c['action_changes'] for c in ran)} of {sum(c['lobbies'] for c in ran)} lobby runs" if ran
                else "not re-run (0 fights change)")
        L.append(f"| {var} | {moved:,} of {n:,} | {count} | {wins:,} of {n:,} | {acts} |")
    osens = res.get("order_sensitivity")
    if osens:
        n = sum(x["fights"] for s in osens.values() for x in s.values())
        ch = sum(x["fights_changed"] for s in osens.values() for x in s.values())
        wc = sum(x["win_to_loss"] + x["loss_to_win"] for s in osens.values() for x in s.values())
        L += ["", f"Event order under `self_shield_lock` (breaking hit gains vs gains nothing), paired over the same "
                  f"fights: {ch:,} of {n:,} fights differ in any recorded field and {wc:,} change winner. "
                  "The order is unresolved but does not affect these boards."]
    trials, seed = res["budget"]["trials"], res["budget"]["seed"]
    L += ["", f"## Coach action: roll or hold for the third Ahri (19 lobbies, seed {seed}, {trials:,} trials per plan)",
          ""]
    srcs = sorted({c["baseline"] for c in res["coach"] if not c.get("skipped")})
    if srcs == ["published"]:
        L.append("Baselines are the published runs at the same budget (launch: "
                 "`examples/advise_ahri_third_copy_vs_taric3_live_seed19_20k.json`; December 2: "
                 "`examples/balance_2026_12_02/results.json`), whose data and code path this checkpoint does not change.")
    else:
        L.append("Baselines: " + "; ".join(srcs) + ".")
    L += ["Seed 2026 and the full-board engine were not re-run: the variants live in the core engine only.", "",
          "| Balance | Variant | Decision fights re-run (Ahri 1★ / 2★) | Winner changed | Lobbies whose action "
          "changed | Largest change in R's win rate | Detail |", "|---|---|---|---|---|---|---|"]
    for c in res["coach"]:
        if c.get("skipped"):
            L.append(f"| {c['balance']} | {c['variant']} | — | 0 | not re-run | 0 | {c['why']} |")
            continue
        f1, f2 = c["fights"]["ahri1"], c["fights"]["ahri2"]
        detail = "; ".join(f"{r['lobby']}: {r['baseline_top']} → {r['top']}" for r in c["rows"] if r["action_changed"]) \
            or "same recommended plan in every lobby"
        big = max(c["rows"], key=lambda r: abs(r["win"]["R"] - r["baseline_win"]["R"]))
        shift = f"{big['lobby']}: {100 * big['baseline_win']['R']:.2f}% → {100 * big['win']['R']:.2f}%"
        L.append(f"| {c['balance']} | {c['variant']} | {f1['fights']:,} / {f2['fights']:,} | "
                 f"{f1['winner_changed']:,} / {f2['winner_changed']:,} | {c['action_changes']} of {c['lobbies']} | "
                 f"{shift} | {detail} |")
    L += ["", "Per-lobby win rates for every re-run variant are in `results.json` (`coach[].rows`).", "",
          "## Reproduce", "", "```", "python -m tft_set19.tank_mana          # writes examples/tank_mana",
          "python -m tft_set19.tank_mana --trials 30 --out <dir>   # reduced budget, matched baseline computed",
          "python -m pytest tests/test_tank_mana.py -q", "```"]
    return "\n".join(L) + "\n"


def _is_publication(out: Path) -> bool:
    return Path(out).resolve() == OUT.resolve()


def write(res: dict[str, Any], out: Path = OUT) -> None:
    b = res["budget"]
    if _is_publication(out) and (b["trials"], b["seed"]) != (TRIALS, SEED):
        raise ValueError(f"refusing to write a {b['trials']:,}-trial, seed {b['seed']} run over the published "
                         f"{TRIALS:,}-trial directory {OUT}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    (out / "report.md").write_text(render(res), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["replay"]:
        replay = argparse.ArgumentParser(prog="python -m tft_set19.tank_mana replay",
                                         description="Replay one tank-mana fight and print its event ledger as JSON.")
        replay.add_argument("--balance", choices=VERSIONS, default=BAL.LAUNCH)
        replay.add_argument("--variant", choices=VARIANTS, default="baseline")
        replay.add_argument("--seed", type=int, default=WORKED["seed"])
        replay.add_argument("--trial", type=int, default=WORKED["trial"])
        replay.add_argument("--order", choices=ORDERS, default="after_absorption")
        args = replay.parse_args(argv[1:])
        print(json.dumps(ledger(args.balance, args.variant, seed=args.seed, trial=args.trial, order=args.order),
                         indent=2))
        return 0
    ap = argparse.ArgumentParser(prog="python -m tft_set19.tank_mana", description=__doc__.split("\n\n")[0])
    ap.epilog = "Run the replay subcommand with --help to inspect a single fight."
    ap.add_argument("--trials", type=int, default=TRIALS, help="combat streams per board and shop trials per plan")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", type=Path, default=None,
                    help="output directory (required, and not the published one, unless trials and seed are default)")
    a = ap.parse_args(argv)
    full = (a.trials, a.seed) == (TRIALS, SEED)
    if not full and (a.out is None or _is_publication(a.out)):
        ap.error("a reduced or reseeded budget needs --out pointing outside the published directory "
                 f"({OUT.relative_to(ROOT)} holds the {TRIALS:,}-trial, seed {SEED} run only)")
    res = collect(trials=a.trials, seed=a.seed)
    write(res, a.out or OUT)
    report = render(res)
    try:
        print(report)
    except UnicodeEncodeError as exc:
        # Windows redirects stdout using the active code page. The saved report remains UTF-8.
        print(report.encode(exc.encoding, errors="backslashreplace").decode(exc.encoding))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
