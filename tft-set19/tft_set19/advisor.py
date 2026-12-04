"""Decision advisor: shop plan -> fielded board -> the next fight.

For each lobby variant and each plan, trial k:

1. runs the plan's shop branch (shop stream: seed, chunk; identical to ``compare``);
2. fields the plan's hit board if ``TrialOutcome.bought`` is true, otherwise its miss board
   (seeing an offer without buying it is a miss);
3. fights the fixed opponent with combat crit streams keyed by (seed, k, side, row, col).

Shop and combat streams use different seed material, so they are independent. Every plan
and variant uses combat stream k for trial k, so competing plans get comparable combat luck.
Fight results are cached per (board, k): a cached result is reused only for the same board
and the same combat stream, so no combat variation is lost. Each trial is one independent
(shop, combat) sample, and intervals use the number of trials actually run.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import balance as BAL
from . import holdings as H
from .combat.board import Board, board_from_dict, load_board
from .combat.data import apply_unit_assumptions, load_rules, load_units, parse_assumptions
from .combat.sim import run_fight
from .coverage import plan_branch
from .engine import compile_branch
from .montecarlo import iter_outcomes, wilson_interval
from .scenario import Scenario, deep_merge, load_raw, scenario_from_raw

Z95 = 1.959963984540054


class AdvisorError(ValueError):
    pass


@dataclass
class PlanSpec:
    name: str
    branch: str
    label: str
    hit: Board
    miss: Board
    disclosures: list[str]


@dataclass
class Decision:
    name: str
    description: str
    objective: str
    path: Path
    sha256: str
    scenario_path: Path
    scenario_raw: dict[str, Any]
    variants: list[str]
    fixture_note: str
    opponent: Board
    plans: list[PlanSpec]
    combat_rules: dict[str, Any] = field(default_factory=dict)
    unit_assumptions: dict[str, Any] = field(default_factory=dict)
    extra_unit_files: list[Path] = field(default_factory=list)
    allow_non_ruleset_units: bool = False


def _board(spec: dict[str, Any], base: Path, where: str) -> Board:
    if "board" in spec:
        return load_board(base / spec["board"])
    if "units" in spec:
        return board_from_dict(spec, path=where)
    raise AdvisorError(f"{where}: give a board file ('board') or inline 'units'")


def load_decision(path: str | Path) -> Decision:
    p = Path(path).resolve()
    raw_bytes = p.read_bytes()
    doc = json.loads(raw_bytes.decode("utf-8"))
    base = p.parent
    scen_path = (base / doc["scenario"]).resolve()
    scen_raw, _, _ = load_raw(scen_path)
    patched = deep_merge(scen_raw, doc.get("scenario_patch") or {})
    plans = []
    names = set()
    for i, pl in enumerate(doc.get("plans", [])):
        name = pl.get("name") or f"plan{i}"
        if name in names:
            raise AdvisorError(f"duplicate plan name {name!r}")
        names.add(name)
        plans.append(PlanSpec(
            name=name,
            branch=pl["branch"],
            label=pl.get("label", pl["branch"]),
            hit=_board(pl["on_hit"], base, f"plans[{i}].on_hit"),
            miss=_board(pl["on_miss"], base, f"plans[{i}].on_miss"),
            disclosures=list(pl.get("disclosures", [])),
        ))
    if not plans:
        raise AdvisorError("decision defines no plans")
    return Decision(
        name=doc.get("name", p.stem),
        description=doc.get("description", ""),
        objective=doc.get("objective", "Win the next fight against the specified opponent."),
        path=p,
        sha256=hashlib.sha256(raw_bytes).hexdigest(),
        scenario_path=scen_path,
        scenario_raw=patched,
        variants=list(doc.get("variants", ["base"])),
        fixture_note=doc.get("fixture_note", ""),
        opponent=_board(doc["opponent"], base, "opponent"),
        plans=plans,
        combat_rules=dict(doc.get("combat_rules") or {}),
        unit_assumptions=dict(doc.get("unit_assumptions") or {}),
        extra_unit_files=[(base / f).resolve() for f in doc.get("extra_combat_units", [])],
        allow_non_ruleset_units=bool(doc.get("allow_non_ruleset_units", False)),
    )


def build_scenario(dec: Decision, variant: str) -> Scenario:
    raw = copy.deepcopy(dec.scenario_raw)
    sha = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
    return scenario_from_raw(raw, path=dec.scenario_path, sha256=sha, variant=variant)


# ---------------------------------------------------------------------------
# Fixture consistency: fielded copies are held copies, counted once
# ---------------------------------------------------------------------------

def _end_units(sc: Scenario, target: str, goal: int, hit: bool) -> list[tuple[str, int]]:
    units = [[u.champion, u.star, u.location, u.items] for u in sc.holdings]
    if hit:
        free = 99
        while H.copies_of(units, target) < goal:
            free = H.add_copy(units, free, target)
    return sorted((u[0], u[1]) for u in units)


def _sub_multiset(need: list[tuple[str, int]], have: list[tuple[str, int]]) -> list[tuple[str, int]]:
    pool = list(have)
    missing = []
    for item in need:
        if item in pool:
            pool.remove(item)
        else:
            missing.append(item)
    return missing


def check_fixture(dec: Decision, sc: Scenario) -> list[str]:
    errors = []
    rs = sc.ruleset
    for pl in dec.plans:
        try:
            br = sc.branch(pl.branch)
        except KeyError:
            errors.append(f"plan {pl.name}: scenario has no branch {pl.branch!r}")
            continue
        for outcome, board in (("hit", pl.hit), ("miss", pl.miss)):
            fielded = []
            for u in board.units:
                if u.champion not in rs.champions:
                    if not dec.allow_non_ruleset_units:
                        errors.append(f"plan {pl.name} {outcome} board: {u.champion} is not a Set 19 champion")
                    continue
                fielded.append((u.champion, u.star))
            have = _end_units(sc, br.target.champion, br.target.owned_copies_goal, outcome == "hit")
            missing = _sub_multiset(sorted(fielded), have)
            if missing:
                errors.append(
                    f"plan {pl.name} {outcome} board fields {', '.join(f'{c} {s}*' for c, s in missing)} that the "
                    f"player does not hold after a {outcome} (holdings: {', '.join(f'{c} {s}*' for c, s in have) or 'none'})"
                )
            if len(board.units) > sc.level:
                errors.append(f"plan {pl.name} {outcome} board fields {len(board.units)} units at level {sc.level}")
    need: dict[str, int] = {}
    for u in dec.opponent.units:
        if u.champion not in rs.champions:
            if not dec.allow_non_ruleset_units:
                errors.append(f"opponent board: {u.champion} is not a Set 19 champion")
            continue
        need[u.champion] = need.get(u.champion, 0) + 3 ** (u.star - 1)
    for cid, n in need.items():
        held = sc.opponents_held.get(cid, 0)
        if held < n:
            errors.append(
                f"opponent fields {n} copies of {cid} but the lobby lists {held} in opponents_held; "
                "add them so the shared pool counts the fielded copies"
            )
    return errors


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------

def _mean_ci(values: list[float]) -> tuple[float, float, float]:
    n = len(values)
    m = statistics.fmean(values)
    if n < 2:
        return m, m, m
    sd = statistics.stdev(values)
    h = Z95 * sd / math.sqrt(n)
    return m, m - h, m + h


def _rate(k: int, n: int) -> dict[str, Any]:
    if n == 0:
        return {"k": 0, "n": 0, "p": None, "ci95": None}
    lo, hi = wilson_interval(k, n)
    return {"k": k, "n": n, "p": k / n, "ci95": [lo, hi]}


class FightCache:
    """Fight results keyed by (board identity, combat trial). One entry = one independent combat sample."""

    def __init__(self, dec: Decision, units, rules, seed: int, balance: str = BAL.LAUNCH,
                 fight_variant: str | None = None):
        self.dec, self.units, self.rules, self.seed = dec, units, rules, seed
        # the key carries timing and balance: fights under different profiles or balance versions never share entries
        self.profile = (rules.timing_profile, BAL.identity(balance)["balance_sha256"])
        self.variant = fight_variant
        if fight_variant is not None:  # experimental tank-mana variant (tank_mana.py): keyed and run separately
            from . import tank_mana
            self.rules = rules.with_overrides(tank_mana.VARIANTS[fight_variant]["rules"])
            self.profile = (*self.profile, "tank_mana:" + fight_variant)
        self.cache: dict[tuple[str, str, int], tuple[bool, float, str | None]] = {}
        self.boards: dict[str, Board] = {}
        self.hits = 0

    @staticmethod
    def key(board: Board) -> str:
        return json.dumps([[u.champion, u.star, u.row, u.col] for u in board.units])

    def fight(self, board: Board, k: int) -> tuple[bool, float, str | None]:
        bk = self.key(board)
        self.boards.setdefault(bk, board)
        hit = self.cache.get((self.profile, bk, k))
        if hit is not None:
            self.hits += 1
            return hit
        if self.variant is None:
            r = run_fight(board, self.dec.opponent, self.units, self.rules, seed=self.seed, trial=k)
        else:
            from . import tank_mana
            r = tank_mana.run_fight(board, self.dec.opponent, self.units, self.rules, variant=self.variant,
                                    seed=self.seed, trial=k)
        res = (r.winner == "blue", r.duration, r.winner)
        self.cache[(self.profile, bk, k)] = res
        return res

    def samples(self) -> list[dict[str, Any]]:
        out = []
        for bk, board in self.boards.items():
            rows = [v for (_, b, _), v in self.cache.items() if b == bk]
            out.append({
                "board": board_label(board, self.units),
                "board_hexes": board.describe(),
                "independent_fights": len(rows),
                "wins": sum(1 for w, _, _ in rows if w),
                "duration_mean": statistics.fmean(d for _, d, _ in rows) if rows else None,
            })
        return out


def board_label(board: Board, units) -> str:
    return " + ".join(f"{units[u.champion].name if u.champion in units else u.champion} {u.star}*" for u in board.units)


def evaluate_plan(dec: Decision, sc: Scenario, pl: PlanSpec, cache: FightCache, trials: int, seed: int) -> dict[str, Any]:
    br = sc.branch(pl.branch)
    bp = plan_branch(sc, br)
    if bp.blocked:
        raise AdvisorError(f"plan {pl.name}: shop branch cannot run: {' '.join(bp.blocked)}")
    if len(bp.runs) != 1:
        raise AdvisorError(
            f"plan {pl.name}: an undocumented shop rule needs a sensitivity run ({'; '.join(bp.notes)}); "
            "set the scenario assumption so the advisor has a single shop model"
        )
    spec = bp.runs[0]
    cp = compile_branch(sc, br, pass_decay=spec.pass_decay, competition_multiplier=spec.competition_multiplier,
                        run_label=spec.label)
    wins, gold, dur, bought, seen, rolls = [], [], [], [], [], []
    xp_spend, levels = 0, {}
    for k, o in enumerate(iter_outcomes(cp, trials, seed)):
        xp_spend += o.spend_xp
        levels[o.end_level] = levels.get(o.end_level, 0) + 1
        board = pl.hit if o.bought else pl.miss
        w, d, _ = cache.fight(board, k)
        wins.append(1 if w else 0)
        gold.append(o.end_gold)
        dur.append(d)
        bought.append(bool(o.bought))
        seen.append(bool(o.seen_enough))
        rolls.append(o.rolls)
    n = len(wins)
    hit_idx = [i for i in range(n) if bought[i]]
    miss_idx = [i for i in range(n) if not bought[i]]

    def cond(idx: list[int]) -> dict[str, Any]:
        return {
            "trials": len(idx),
            "win": _rate(sum(wins[i] for i in idx), len(idx)),
            "gold_mean": statistics.fmean(gold[i] for i in idx) if idx else None,
            "duration_mean": statistics.fmean(dur[i] for i in idx) if idx else None,
        }

    g = _mean_ci(gold)
    dd = _mean_ci(dur)
    return {
        "name": pl.name,
        "label": pl.label,
        "branch": pl.branch,
        "target": {"champion": br.target.champion, "owned_copies_goal": br.target.owned_copies_goal},
        "board_on_hit": board_label(pl.hit, cache.units),
        "board_on_miss": board_label(pl.miss, cache.units),
        "board_on_hit_hexes": pl.hit.describe(),
        "board_on_miss_hexes": pl.miss.describe(),
        "spend_xp_mean": xp_spend / n if n else 0.0,
        "end_level": {str(k): v for k, v in sorted(levels.items())},
        "disclosures": pl.disclosures,
        "trials": n,
        "upgrade": _rate(sum(bought), n),
        "seen_but_not_bought": sum(1 for i in range(n) if seen[i] and not bought[i]) / n,
        "win": _rate(sum(wins), n),
        "gold_left_mean": g[0],
        "gold_left_ci95": [g[1], g[2]],
        "rolls_mean": statistics.fmean(rolls) if rolls else 0.0,
        "duration_mean": dd[0],
        "duration_ci95": [dd[1], dd[2]],
        "on_hit": cond(hit_idx),
        "on_miss": cond(miss_idx),
        "_wins": wins,
        "_gold": gold,
        "_dur": dur,
        "_bought": bought,
        "_rolls": rolls,
    }


def paired(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """a minus b over the same trial indices (same combat streams)."""
    out = {"plans": [a["name"], b["name"]]}
    for key, vals in (("win", "_wins"), ("gold_left", "_gold"), ("duration", "_dur")):
        diffs = [x - y for x, y in zip(a[vals], b[vals])]
        m, lo, hi = _mean_ci(diffs)
        if all(d == diffs[0] for d in diffs):
            lo = hi = m
        out[key] = {"mean": m, "ci95": [lo, hi]}
    return out


def _fmt_pct(p: float | None) -> str:
    return "n/a" if p is None else f"{100 * p:.1f}%"


def _ci(r: dict[str, Any], digits: int = 2) -> str:
    if r["p"] is None:
        return "n/a"
    lo, hi = r["ci95"]
    return f"{100 * r['p']:.{digits}f}% [{100 * lo:.{digits}f}, {100 * hi:.{digits}f}]"


def _diff(pairs: dict[tuple[str, str], dict[str, Any]], x: str, y: str, key: str) -> tuple[float, float, float]:
    """Mean and 95% CI of plan x minus plan y over the shared trials."""
    if (x, y) in pairs:
        d = pairs[(x, y)][key]
        return d["mean"], d["ci95"][0], d["ci95"][1]
    d = pairs[(y, x)][key]
    return -d["mean"], -d["ci95"][1], -d["ci95"][0]


def _join(items: list[str]) -> str:
    if not items:
        return ""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def explain(plans: list[dict[str, Any]], pairs: dict[tuple[str, str], dict[str, Any]], opponent: str) -> dict[str, Any]:
    """Short verdict plus what each plan gains and gives up, from the numbers only.

    Plans whose paired win-probability difference from the best plan has a 95% interval containing zero
    form the "tied on win" group; gold and fight length decide among them. Plans outside it are reported
    with their win-probability gap.
    """
    names = [p["name"] for p in plans]
    by = {p["name"]: p for p in plans}
    best = max(plans, key=lambda p: p["win"]["p"])
    n = plans[0]["trials"]

    def tied(x: str) -> bool:
        if x == best["name"]:
            return True
        _, lo, hi = _diff(pairs, best["name"], x, "win")
        return lo <= 0 <= hi

    group = [x for x in names if tied(x)]
    behind = [x for x in names if x not in group]
    lines: list[str] = []
    if all(p["win"]["k"] == p["trials"] for p in plans):
        lines.append(
            f"All {len(plans)} plans won the next fight against {opponent} in all {n:,} trials, so win probability "
            f"cannot separate them (each 95% interval is [{100 * plans[0]['win']['ci95'][0]:.2f}%, 100%]). "
            "Choose on gold and fight length."
        )
    elif all(p["win"]["k"] == 0 for p in plans):
        lines.append(f"All {len(plans)} plans lost the next fight against {opponent} in all {n:,} trials; none of "
                     "these shop plans changes this fight's result. Compare gold and fight length.")
    elif len(plans) == 1:
        lines.append(f"Plan {best['name']} ({best['label']}) wins the next fight against {opponent} {_ci(best['win'])} "
                     f"with a {_fmt_pct(best['upgrade']['p'])} upgrade chance; there is no other plan to compare.")
    elif len(group) == 1:
        leads = []
        for x in names:
            if x != best["name"]:
                m, lo, hi = _diff(pairs, best["name"], x, "win")
                leads.append(f"{x} by {100 * m:+.1f} points [{100 * lo:+.1f}, {100 * hi:+.1f}]")
        lines.append(f"Plan {best['name']} ({best['label']}) gives the best chance to win the next fight against "
                     f"{opponent}: {_ci(best['win'])}. It leads {_join(leads)} (paired 95% intervals).")
    else:
        lines.append(
            f"Win probability cannot separate plans {_join(group)} ("
            + "; ".join(f"{x} {_ci(by[x]['win'])}" for x in group)
            + "; the paired 95% intervals of their differences include zero). Choose among them on gold and fight length."
        )
    if behind and len(group) > 1 and not all(p["win"]["k"] == 0 for p in plans):
        gaps = []
        for x in behind:
            m, lo, hi = _diff(pairs, x, best["name"], "win")
            gaps.append(f"{x} {100 * m:+.1f} points vs {best['name']} [{100 * lo:+.1f}, {100 * hi:+.1f}]")
        lines.append(("Plan " if len(behind) == 1 else "Plans ") + _join(behind)
                     + (" is" if len(behind) == 1 else " are") + " behind on win probability: " + "; ".join(gaps) + ".")
    grp = [by[x] for x in group]
    if len(grp) > 1:
        rich = max(grp, key=lambda p: p["gold_left_mean"])
        fast = min(grp, key=lambda p: p["duration_mean"])
        lines.append(f"Gold: {rich['name']} keeps the most ({rich['gold_left_mean']:.1f} on average; "
                     + ", ".join(f"{p['name']} {p['gold_left_mean']:.1f}" for p in grp if p is not rich) + ").")
        lines.append(f"Fight length: {fast['name']} ends the fight fastest ({fast['duration_mean']:.1f} s on average; "
                     + ", ".join(f"{p['name']} {p['duration_mean']:.1f} s" for p in grp if p is not fast) + ").")

    per_plan = {}
    best_up = max(plans, key=lambda p: p["upgrade"]["p"])
    best_gold = max(plans, key=lambda p: p["gold_left_mean"])
    best_dur = min(grp, key=lambda p: p["duration_mean"])
    for p in plans:
        gains, gives = [], []
        gains.append(f"{_fmt_pct(p['upgrade']['p'])} chance to field {p['board_on_hit']}"
                     + (" (the most likely upgrade)" if p is best_up and p["upgrade"]["p"] > 0 else ""))
        if p["name"] in group and len(group) < len(plans):
            gains.append(f"{'the best' if len(group) == 1 else 'a top'} win chance ({_ci(p['win'])})")
        if p["spend_xp_mean"] > 0:
            top = max(int(k) for k in p["end_level"])
            share = p["end_level"].get(str(top), 0) / p["trials"]
            gains.append(f"level {top} in {_fmt_pct(share)} of trials")
            gives.append(f"{p['spend_xp_mean']:.1f} gold on XP")
        if p is best_gold:
            gains.append(f"the most gold left ({p['gold_left_mean']:.1f})")
        else:
            gives.append(f"{best_gold['gold_left_mean'] - p['gold_left_mean']:.1f} gold vs {best_gold['name']}")
        if p["name"] in group:
            if p is best_dur:
                if len(grp) > 1:
                    gains.append(f"the shortest fights among plans tied on win chance ({p['duration_mean']:.1f} s)")
            elif p["duration_mean"] - best_dur["duration_mean"] >= 0.05:
                gives.append(f"{p['duration_mean'] - best_dur['duration_mean']:.1f} s longer fights vs {best_dur['name']}")
        else:
            m, lo, hi = _diff(pairs, p["name"], best["name"], "win")
            gives.append(f"{-100 * m:.1f} points of win chance vs {best['name']} [{-100 * hi:.1f}, {-100 * lo:.1f}]")
        if p is not best_up and best_up["upgrade"]["p"] > p["upgrade"]["p"]:
            gives.append(f"{100 * (best_up['upgrade']['p'] - p['upgrade']['p']):.1f} points of upgrade chance vs "
                         f"{best_up['name']}")
        miss = p["on_miss"]
        on_miss = (f"in {100 * miss['trials'] / p['trials']:.1f}% of trials it misses, fields {p['board_on_miss']} "
                   f"and wins {_fmt_pct(miss['win']['p'])}") if miss["trials"] else "it never misses in these trials"
        per_plan[p["name"]] = {"gains": gains, "gives_up": gives, "on_miss": on_miss}
    return {"verdict": lines, "plans": per_plan, "indistinguishable": group}


def run_decision(dec: Decision, *, trials: int, seed: int, variants: list[str] | None = None,
                 timing_profile: str = "original", balance: str = BAL.LAUNCH,
                 keep_cache: bool = False, fight_variant: str | None = None) -> dict[str, Any]:
    t0 = time.perf_counter()
    units = load_units()
    for f in dec.extra_unit_files:
        units.update(load_units(f))
    units = BAL.apply(units, balance)
    units = apply_unit_assumptions(units, dec.unit_assumptions or None)
    rules = load_rules().with_overrides(dec.combat_rules or None).with_timing_profile(timing_profile)
    cache = FightCache(dec, units, rules, seed, balance, fight_variant)
    out_variants = []
    first_sc = None
    for v in variants or dec.variants:
        sc = build_scenario(dec, v)
        first_sc = first_sc or sc
        errs = check_fixture(dec, sc)
        if errs:
            raise AdvisorError(f"decision fixture is inconsistent ({v}):\n  - " + "\n  - ".join(errs))
        tv = time.perf_counter()
        plans = [evaluate_plan(dec, sc, pl, cache, trials, seed) for pl in dec.plans]
        pairs = {}
        for i, a in enumerate(plans):
            for b in plans[i + 1:]:
                pairs[(a["name"], b["name"])] = paired(a, b)
        ex = explain(plans, pairs, board_label(dec.opponent, units))
        spec = next((x for x in dec.scenario_raw.get("variants", []) if x["name"] == v), None)
        out_variants.append({
            "name": v,
            "description": spec.get("description", "") if spec else "scenario as written",
            "opponents_held": dict(sc.opponents_held),
            "plans": [{k: val for k, val in p.items() if not k.startswith("_")} for p in plans],
            "start_gold": sc.gold,
            "level": sc.level,
            "target_held_by_opponents": {c: sc.opponents_held.get(c, 0)
                                         for c in sorted({sc.branch(pl.branch).target.champion for pl in dec.plans})},
            "_per_trial": {p["name"]: {"wins": p["_wins"], "gold": p["_gold"], "dur": p["_dur"], "bought": p["_bought"],
                                       "rolls": p["_rolls"]} for p in plans},
            "paired": [{"a": a, "b": b, **{k: d[k] for k in ("win", "gold_left", "duration")}} for (a, b), d in pairs.items()],
            "verdict": ex["verdict"],
            "explanations": ex["plans"],
            "indistinguishable_on_win": ex["indistinguishable"],
            "runtime_seconds": round(time.perf_counter() - tv, 3),
        })
    sc = first_sc
    extra = {"_cache": cache} if keep_cache else {}
    return {
        **extra,
        "tool": "tft-set19 advise",
        "decision": dec.name,
        "decision_file": str(dec.path),
        "decision_sha256": dec.sha256,
        "description": dec.description,
        "objective": dec.objective,
        "fixture_note": dec.fixture_note,
        "patch": sc.ruleset.patch,
        "data_version": sc.ruleset.data_version,
        "scenario": sc.name,
        "deadline": sc.deadline_label,
        "start": {
            "level": sc.level, "xp": sc.xp, "gold": sc.gold,
            "holdings": [f"{units[u.champion].name if u.champion in units else u.champion} {u.star}* ({u.location})"
                         for u in sc.holdings],
        },
        "opponent": board_label(dec.opponent, units),
        "opponent_hexes": dec.opponent.describe(),
        "seed": seed,
        "trials_per_plan": trials,
        "randomness": (
            "Shop trial k draws from the shop stream (seed, chunk of 2,000 trials), identical to the compare command. "
            "Its fight draws basic-attack crits from the combat stream (seed, k, side, row, col), identical to the "
            "fight/upgrade commands with --trial k. The two streams use different seed material and are independent. "
            "Every plan and lobby uses combat stream k for trial k. Fights are cached per (board, k), so each trial "
            "is one independent sample and intervals use the number of trials."
        ),
        "combat_samples": cache.samples(),
        "combat_cache_reuses": cache.hits,
        "combat_rule_overrides": dict(rules.overrides),
        "timing_profile": rules.timing_profile,
        **BAL.stamp(balance),
        **({"tank_mana_variant": fight_variant} if fight_variant is not None else {}),
        "variants": out_variants,
        "runtime_seconds": round(time.perf_counter() - t0, 3),
    }


def render(res: dict[str, Any]) -> str:
    L = []
    L.append(f"Decision advisor | TFT Set 19, patch {res['patch']} (Data Dragon {res['data_version']}) | {res['decision']}")
    L.append(f"File      : {res['decision_file'].replace(chr(92), '/').split('/tft-set19/')[-1]} "
             f"(sha256 {res['decision_sha256'][:12]})")
    L.append(f"Question  : {res['description']}")
    L.append(f"Objective : {res['objective']}")
    st = res["start"]
    L.append(f"Start     : level {st['level']} ({st['xp']} XP), {st['gold']} gold; holdings {', '.join(st['holdings'])}")
    L.append(f"Opponent  : red {res['opponent']} ({res['opponent_hexes']}); fought right after the deadline "
             f"({res['deadline']})")
    if res["fixture_note"]:
        L.append(f"Fixture   : {res['fixture_note']}")
    L.append(f"Run       : seed {res['seed']} | timing profile {res.get('timing_profile', 'original')} | "
             + (f"balance {res['balance']} | " if "balance" in res else "")
             + f"{res['trials_per_plan']:,} trials per plan per lobby | runtime "
             f"{res['runtime_seconds']:.1f} s (measured)")
    L.append(f"Randomness: {res['randomness']}")
    samples = "; ".join(f"{s['board']}: {s['independent_fights']:,} fights, {s['wins']:,} won"
                        for s in res["combat_samples"])
    L.append(f"Fights simulated (independent samples per board): {samples}; cache reuses {res['combat_cache_reuses']:,}")
    if res["combat_rule_overrides"]:
        L.append(f"Combat rule overrides: {res['combat_rule_overrides']}")
    for v in res["variants"]:
        L.append("")
        L.append("=" * 110)
        L.append(f"Lobby: {v['name']} - {v['description']} | opponents hold "
                 + (", ".join(f"{k} {n}" for k, n in v["opponents_held"].items()) or "nothing"))
        L.append("=" * 110)
        L.append(f"{'plan':<5}{'upgrade':>9}  {'win next fight [95% CI]':<30}{'gold left':>10}{'fight s':>9}  board on hit -> on miss")
        for p in v["plans"]:
            L.append(f"{p['name']:<5}{_fmt_pct(p['upgrade']['p']):>9}  {_ci(p['win']):<30}{p['gold_left_mean']:>10.1f}"
                     f"{p['duration_mean']:>9.2f}  {p['board_on_hit']} -> {p['board_on_miss']}")
        for p in v["plans"]:
            h, m = p["on_hit"], p["on_miss"]
            parts = [f"{p['name']} {p['label']}:"]
            for tag, c in (("hit", h), ("miss", m)):
                if c["trials"]:
                    parts.append(f"{tag} {c['trials']:,} trials, wins {_fmt_pct(c['win']['p'])}, "
                                 f"{c['duration_mean']:.2f} s, {c['gold_mean']:.1f} gold")
                else:
                    parts.append(f"{tag} 0 trials")
            if p["seen_but_not_bought"]:
                parts.append(f"saw enough copies but could not buy in {_fmt_pct(p['seen_but_not_bought'])} (counted as misses)")
            L.append("  " + " | ".join(parts))
        for p in v["plans"]:
            for d in p["disclosures"]:
                L.append(f"  NOTE {p['name']}: {d}")
        L.append("  Paired differences (same trials, same combat streams), 95% CI:")
        for d in v["paired"]:
            w, g, t = d["win"], d["gold_left"], d["duration"]
            L.append(f"    {d['a']} - {d['b']}: win {100 * w['mean']:+.2f} pts [{100 * w['ci95'][0]:+.2f}, {100 * w['ci95'][1]:+.2f}]"
                     f" | gold {g['mean']:+.2f} [{g['ci95'][0]:+.2f}, {g['ci95'][1]:+.2f}]"
                     f" | fight {t['mean']:+.2f} s [{t['ci95'][0]:+.2f}, {t['ci95'][1]:+.2f}]")
        L.append("  What each plan gains and gives up:")
        for p in v["plans"]:
            e = v["explanations"][p["name"]]
            L.append(f"    {p['name']} ({p['label']})")
            L.append("      gets: " + "; ".join(e["gains"]) + ".")
            L.append("      gives up: " + ("; ".join(e["gives_up"]) if e["gives_up"] else "nothing measured here") + ".")
            L.append("      " + e["on_miss"][0].upper() + e["on_miss"][1:] + ".")
        L.append(f"  Verdict ({v['name']}): " + " ".join(v["verdict"]))
    L.append("")
    L.append("Scope: this ranks plans for one fight against one specified opponent. It does not estimate placement, "
             "later rounds, or the strongest comp for the season.")
    return "\n".join(L)


def cmd_advise(args) -> int:
    dec = load_decision(args.decision)
    res = run_decision(dec, trials=args.trials, seed=args.seed, variants=args.variant,
                       timing_profile=args.timing_profile, balance=args.balance)
    print(render(res))
    rows = summary_rows(res)
    print()
    print(f"Summary (one row per lobby; seed {res['seed']}, {res['trials_per_plan']:,} paired trials per plan, "
          f"timing profile {res['timing_profile']}):")
    print(summary_table(rows))
    confirm = None
    close = [r["lobby"] for r in rows if r["close"]]
    if args.confirm_seed is not None:
        if close:
            res2 = run_decision(dec, trials=args.trials, seed=args.confirm_seed, variants=close,
                                timing_profile=args.timing_profile, balance=args.balance)
            confirm = summary_rows(res2)
            print()
            print(f"Close lobbies re-run at independent seed {args.confirm_seed} ({args.trials:,} trials per plan):")
            print(summary_table(confirm))
        else:
            print(f"\nNo close lobby to confirm at seed {args.confirm_seed}.")
    for k in args.show_trial or []:
        print()
        print(show_trial(res, k))
    if args.markdown:
        md = [summary_table(rows)]
        if confirm:
            md += ["", f"Close lobbies re-run at independent seed {args.confirm_seed}:", "", summary_table(confirm)]
        Path(args.markdown).write_text("\n".join(md) + "\n", encoding="utf-8")
        print(f"\nMarkdown summary written to {args.markdown}")
    if args.json:
        out = strip_private(res)
        out["summary"] = rows
        if confirm is not None:
            out["confirmation"] = {"seed": args.confirm_seed, "rows": confirm}
        Path(args.json).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
        print(f"\nJSON result written to {args.json}")
    return 0


# ---------------------------------------------------------------------------
# One row per lobby, and single-trial replay
# ---------------------------------------------------------------------------

CLOSE_POINTS = 0.02  # a lead whose paired 95% lower bound is under 2 win points counts as close


def summary_rows(res: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per lobby: start gold, target copies held by opponents, upgrade and win chance per plan,
    gold left per plan, the recommendation, and the leader's paired win gain over the runner-up.

    A row is *close* when the leader's paired 95% interval against the runner-up starts below
    CLOSE_POINTS, or when the plans tie on win without being identical in every trial.
    """
    rows = []
    for v in res["variants"]:
        rec = recommendation(v)
        by = {p["name"]: p for p in v["plans"]}
        lo = rec["margin_ci95"][0]
        exact = rec["margin_ci95"] == [0.0, 0.0] and rec["margin"] == 0.0
        if len(rec["group"]) == 1:
            close = lo < CLOSE_POINTS
        else:
            close = not exact
        top = by[rec["top"]]
        rows.append({
            "lobby": v["name"], "start_gold": v.get("start_gold"), "level": v.get("level"),
            "target_held_by_opponents": v.get("target_held_by_opponents", {}),
            "plans": {p["name"]: {"label": p["label"], "upgrade": p["upgrade"]["p"], "win": p["win"]["p"],
                                  "win_ci95": p["win"]["ci95"], "gold_left": p["gold_left_mean"],
                                  "rolls_mean": p.get("rolls_mean")} for p in v["plans"]},
            "recommended": rec["top"], "recommended_label": top["label"],
            "decided_by": "win probability" if len(rec["group"]) == 1 else "gold (tied on win)",
            "leader": rec["leader"], "runner_up": rec["runner_up"],
            "win_gain": rec["margin"], "win_gain_ci95": rec["margin_ci95"],
            "gold_cost": by[rec["runner_up"]]["gold_left_mean"] - by[rec["leader"]]["gold_left_mean"],
            "close": close, "seed": res["seed"], "trials": res["trials_per_plan"],
        })
    return rows


def summary_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return ""
    names = list(rows[0]["plans"])
    head = (["Lobby", "Start gold", "Target copies held by opponents"]
            + [f"Upgrade P ({n})" for n in names] + [f"Win next fight ({n})" for n in names]
            + [f"Avg gold left ({n})" for n in names]
            + ["Leader's win gain over runner-up [paired 95% CI]", "Gold given up for it", "Recommended action"])
    L = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        held = ", ".join(f"{n}" for n in r["target_held_by_opponents"].values()) or "0"
        g, (glo, ghi) = r["win_gain"], r["win_gain_ci95"]
        gain = (f"{r['leader']} - {r['runner_up']}: {100 * g:+.2f} pts [{100 * glo:+.2f}, {100 * ghi:+.2f}]"
                if not (g == 0 and glo == 0 and ghi == 0) else "0 (identical in every trial)")
        cells = ([r["lobby"], str(r["start_gold"]), held]
                 + [f"{100 * r['plans'][n]['upgrade']:.2f}%" for n in names]
                 + [f"{100 * r['plans'][n]['win']:.2f}%" for n in names]
                 + [f"{r['plans'][n]['gold_left']:.2f}" for n in names]
                 + [gain, f"{r['gold_cost']:.2f}" if r["decided_by"] == "win probability" else "-",
                    f"{r['recommended']}: {r['recommended_label']} (by {r['decided_by']})" + (" - CLOSE" if r["close"] else "")])
        L.append("| " + " | ".join(cells) + " |")
    return "\n".join(L)


def show_trial(res: dict[str, Any], k: int) -> str:
    """Trial k of every plan and lobby. Replay the fight with ``fight <board> <opponent> --seed S --trial k``."""
    L = [f"Trial {k} (seed {res['seed']}, timing profile {res['timing_profile']}): the same shop stream position and "
         "combat stream k for every plan"]
    for v in res["variants"]:
        pt = v["_per_trial"]
        if k >= len(next(iter(pt.values()))["wins"]):
            raise AdvisorError(f"--show-trial {k}: only {res['trials_per_plan']} trials were run")
        parts = []
        for p in v["plans"]:
            t = pt[p["name"]]
            board = p["board_on_hit"] if t["bought"][k] else p["board_on_miss"]
            parts.append(f"{p['name']}: {'HIT' if t['bought'][k] else 'miss'} after {t['rolls'][k]} refreshes, "
                         f"{t['gold'][k]} gold left, fields {board}, {'WINS' if t['wins'][k] else 'loses'} "
                         f"({t['dur'][k]:.2f} s)")
        L.append(f"  {v['name']}: " + " | ".join(parts))
    return "\n".join(L)


def add_parser(sub) -> None:
    a = sub.add_parser("advise", help="compare shop plans by their effect on the next fight")
    a.add_argument("decision", help="decision JSON (scenario, plans, hit/miss boards, opponent)")
    a.add_argument("--trials", type=int, default=20_000, help="shop trials per plan per lobby (default 20000)")
    a.add_argument("--seed", type=int, default=19)
    a.add_argument("--variant", action="append", help="lobby variant(s) to run; default: those listed in the decision")
    a.add_argument("--json", help="also write the full result as JSON")
    a.add_argument("--timing-profile", default="original", choices=["original", "live"],
                   help="combat timing profile (live: Requiem lands 0.90 s after mana spend)")
    a.add_argument("--balance", default=BAL.LAUNCH, choices=BAL.versions(),
                   help="dated balance version (default: the 19.1 launch snapshot); printed and keyed into the fight cache")
    a.add_argument("--markdown", help="also write one summary row per lobby as a Markdown table")
    a.add_argument("--show-trial", type=int, action="append", metavar="K",
                   help="print trial K of every plan and lobby: shop result, refreshes, gold and fight winner")
    a.add_argument("--confirm-seed", type=int,
                   help="re-run every close lobby (see summary) at this independent seed and report both")
    a.set_defaults(func=cmd_advise)

    t = sub.add_parser("advise-timing", help="run decisions under the original and live timing profiles, paired by trial")
    t.add_argument("decisions", nargs="+", help="decision JSON files")
    t.add_argument("--trials", type=int, default=20_000)
    t.add_argument("--seed", type=int, default=19)
    t.add_argument("--json", help="also write the comparison as JSON")
    t.add_argument("--markdown", help="also write the results table as Markdown")
    t.add_argument("--balance", default=BAL.LAUNCH, choices=BAL.versions(),
                   help="dated balance version both timing profiles run under (default: the 19.1 launch snapshot)")
    t.set_defaults(func=cmd_advise_timing)


def strip_private(res: dict[str, Any]) -> dict[str, Any]:
    out = dict(res)
    out["variants"] = [{k: v for k, v in var.items() if not k.startswith("_")} for var in res["variants"]]
    return out


# ---------------------------------------------------------------------------
# Timing-profile comparison
# ---------------------------------------------------------------------------

def recommendation(var: dict[str, Any]) -> dict[str, Any]:
    """The advisor's recommendation for one lobby, read from its unchanged objective and tie-breaks.

    Objective: next-fight win probability. Plans whose paired 95% interval against the leader includes
    zero are tied on win probability; the verdict then names the plan that keeps the most gold.
    Score margin: win probability of the leader minus the runner-up, with the paired 95% interval.
    """
    plans = sorted(var["plans"], key=lambda p: -p["win"]["p"])
    group = var["indistinguishable_on_win"]
    by = {p["name"]: p for p in var["plans"]}
    lead, second = plans[0]["name"], plans[1]["name"]
    pt = var["_per_trial"]
    diffs = [a - b for a, b in zip(pt[lead]["wins"], pt[second]["wins"])]
    m, lo, hi = _mean_ci(diffs)
    if all(d == diffs[0] for d in diffs):
        lo = hi = m
    if len(group) == 1:
        rec = f"{lead} (wins most)"
        top = lead
    else:
        rich = max((by[x] for x in group), key=lambda p: p["gold_left_mean"])
        rec = f"tie {'='.join(sorted(group))} on win; most gold {rich['name']}"
        top = rich["name"]
    return {"text": rec, "top": top, "group": sorted(group), "leader": lead, "runner_up": second,
            "margin": m, "margin_ci95": [lo, hi]}


def compare_profiles(path: str | Path, *, trials: int, seed: int, balance: str = BAL.LAUNCH) -> dict[str, Any]:
    dec = load_decision(path)
    t0 = time.perf_counter()
    runs = {prof: run_decision(dec, trials=trials, seed=seed, timing_profile=prof, balance=balance)
            for prof in ("original", "live")}
    rows = []
    for vo, vl in zip(runs["original"]["variants"], runs["live"]["variants"]):
        ro, rl = recommendation(vo), recommendation(vl)
        shifts = {}
        for p in vo["plans"]:
            a, b = vo["_per_trial"][p["name"]], vl["_per_trial"][p["name"]]
            dw = [y - x for x, y in zip(a["wins"], b["wins"])]
            dd = [y - x for x, y in zip(a["dur"], b["dur"])]
            assert a["gold"] == b["gold"], "shop draws must be paired across profiles"
            mw, lw, hw = _mean_ci(dw)
            md, ld, hd = _mean_ci(dd)
            shifts[p["name"]] = {
                "win_original": p["win"]["p"],
                "win_live": next(q for q in vl["plans"] if q["name"] == p["name"])["win"]["p"],
                "win_change": [mw, lw, hw],
                "trials_with_different_winner": sum(1 for d in dw if d),
                "duration_change": [md, ld, hd],
            }
        flipped = ro["top"] != rl["top"] or ro["group"] != rl["group"]
        near = (not flipped) and (ro["margin_ci95"][0] <= 0 <= ro["margin_ci95"][1] or rl["margin_ci95"][0] <= 0 <= rl["margin_ci95"][1]
                                  or abs(ro["margin"]) < 0.02 or abs(rl["margin"]) < 0.02)
        rows.append({
            "decision": dec.name, "decision_file": str(Path(path)), "lobby": vo["name"],
            "opponent": runs["original"]["opponent"],
            "original": ro, "live": rl, "flipped": flipped, "near_tie": near,
            "plan_shifts": shifts, "trials": trials, "seed": seed,
        })
    return {"rows": rows, "runtime_seconds": round(time.perf_counter() - t0, 3)}


def _margin(r: dict[str, Any]) -> str:
    lo, hi = r["margin_ci95"]
    return f"{r['leader']}-{r['runner_up']} {100 * r['margin']:+.2f} [{100 * lo:+.2f}, {100 * hi:+.2f}]"


def timing_table(rows: list[dict[str, Any]]) -> str:
    L = ["| Scenario | Original recommendation | Live-timing recommendation | Score margin before -> after "
         "(win pts, paired 95% CI) | Trials | Verdict |", "|---|---|---|---|---|---|"]
    for r in rows:
        exact_tie = all(x["margin_ci95"] == [0.0, 0.0] and len(x["group"]) > 1 for x in (r["original"], r["live"]))
        verdict = ("FLIPPED" if r["flipped"] else
                   "unchanged (exact tie on win in every trial; gold tie-break is shop-only)" if exact_tie else
                   "unchanged (near tie)" if r["near_tie"] else "unchanged")
        L.append(f"| {r['decision']} / {r['lobby']} vs {r['opponent']} | {r['original']['text']} | {r['live']['text']} | "
                 f"{_margin(r['original'])} -> {_margin(r['live'])} | {r['trials']:,} (seed {r['seed']}) | {verdict} |")
    return "\n".join(L)


def cmd_advise_timing(args) -> int:
    all_rows = []
    total = 0.0
    for d in args.decisions:
        res = compare_profiles(d, trials=args.trials, seed=args.seed, balance=args.balance)
        all_rows.extend(res["rows"])
        total += res["runtime_seconds"]
    if args.balance != BAL.LAUNCH:
        print(BAL.describe(args.balance))
    print(timing_table(all_rows))
    print()
    changed = sum(r["flipped"] for r in all_rows)
    print(f"{changed} of {len(all_rows)} recommendations changed under live timing. Runtime {total:.1f} s (measured).")
    print("Per-plan win-probability change, live minus original (paired by trial), and fights whose winner changed:")
    for r in all_rows:
        parts = []
        for name, s in r["plan_shifts"].items():
            c = s["win_change"]
            parts.append(f"{name} {100 * s['win_original']:.2f}%->{100 * s['win_live']:.2f}% "
                         f"({100 * c[0]:+.2f} [{100 * c[1]:+.2f}, {100 * c[2]:+.2f}]; {s['trials_with_different_winner']} trials; "
                         f"fight {s['duration_change'][0]:+.2f} s)")
        print(f"  {r['decision']} / {r['lobby']}: " + "; ".join(parts))
    if args.json:
        Path(args.json).write_text(json.dumps({"rows": all_rows, "runtime_seconds": total,
                                               **BAL.stamp(args.balance)}, indent=1) + "\n",
                                   encoding="utf-8")
    if args.markdown:
        Path(args.markdown).write_text(timing_table(all_rows) + "\n", encoding="utf-8")
    return 0
