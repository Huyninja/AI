"""1-star vs 2-star carry comparison against a fixed frontline and opponent.

Trial k of every arm reads the same crit streams (keyed by seed, k, side, row, col),
so the 1-star and 2-star fights in trial k face identical crit luck at each board
position. Crits on basic attacks are the only thing that varies between trials.
"""

from __future__ import annotations

import json
import math
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..montecarlo import wilson_interval
from .board import Board, load_board
from .data import CombatRules, UnitTemplate, apply_unit_assumptions
from .sim import run_fight


@dataclass
class Matchup:
    name: str
    description: str
    blue: Board
    red: Board
    side: str
    slot: str
    stars: list[int]
    path: str
    notes: list[str]


def load_matchup(path: str | Path) -> Matchup:
    p = Path(path)
    doc = json.loads(p.read_text(encoding="utf-8"))
    base = p.parent
    up = doc["upgrade"]
    if up.get("side", "blue") != "blue":
        raise ValueError("only the blue side's slot can be upgraded")
    blue = load_board(base / doc["blue"])
    red = load_board(base / doc["red"])
    blue.slot(up["slot"])  # validate
    return Matchup(doc.get("name", p.stem), doc.get("description", ""), blue, red, "blue", up["slot"],
                   list(up.get("stars", [1, 2])), str(p), list(doc.get("notes", [])))


def _arm_board(m: Matchup, star: int) -> Board:
    p = m.blue.slot(m.slot)
    return m.blue.replace_slot(m.slot, p.with_star(star))


def run_arm(m: Matchup, star: int, units, rules, trials: int, seed: int) -> list[dict[str, Any]]:
    blue = _arm_board(m, star)
    out = []
    for k in range(trials):
        r = run_fight(blue, m.red, units, rules, seed=seed, trial=k)
        out.append({
            "winner": r.winner, "duration": r.duration, "reason": r.end_reason,
            "units": {u["slot"]: (u["alive"], u["hp"], u["max_hp"], u["unit"]) for u in r.units},
            "survivors": tuple(s["unit"] for s in r.survivors),
        })
    return out


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(results)
    wins = sum(1 for r in results if r["winner"] == "blue")
    losses = sum(1 for r in results if r["winner"] == "red")
    lo, hi = wilson_interval(wins, n)
    durs = [r["duration"] for r in results]
    surv: dict[str, int] = {}
    for r in results:
        key = ", ".join(r["survivors"]) or "nobody"
        surv[key] = surv.get(key, 0) + 1
    per_unit = {}
    for slot in results[0]["units"]:
        rows = [r["units"][slot] for r in results]
        per_unit[slot] = {
            "unit": rows[0][3],
            "p_alive": sum(1 for a, *_ in rows if a) / n,
            "hp_left_mean": statistics.fmean(hp for _, hp, _, _ in rows),
            "max_hp": rows[0][2],
        }
    distinct = {(r["winner"], r["duration"], tuple(sorted((k, v[1]) for k, v in r["units"].items()))) for r in results}
    return {
        "trials": n,
        "p_blue_win": wins / n,
        "p_blue_win_ci95": [lo, hi],
        "p_red_win": losses / n,
        "p_timeout_or_draw": (n - wins - losses) / n,
        "duration_mean": statistics.fmean(durs),
        "duration_min": min(durs),
        "duration_max": max(durs),
        "units": per_unit,
        "survivor_sets": dict(sorted(surv.items(), key=lambda kv: -kv[1])),
        "distinct_outcomes": len(distinct),
    }


def paired(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> dict[str, Any]:
    cells = {"both_win": 0, "only_upgrade_wins": 0, "only_base_wins": 0, "neither_wins": 0}
    flips = []
    for k, (x, y) in enumerate(zip(a, b)):
        xa, ya = x["winner"] == "blue", y["winner"] == "blue"
        key = "both_win" if xa and ya else "only_upgrade_wins" if ya else "only_base_wins" if xa else "neither_wins"
        cells[key] += 1
        if xa != ya and len(flips) < 5:
            flips.append(k)
    d = [y["duration"] - x["duration"] for x, y in zip(a, b)]
    lost_change = {}
    for slot in a[0]["units"]:
        lost_change[slot] = statistics.fmean(
            (y["units"][slot][2] - y["units"][slot][1]) - (x["units"][slot][2] - x["units"][slot][1])
            for x, y in zip(a, b)
        )
    return {
        **cells,
        "example_flip_trials": flips,
        "duration_change_mean": statistics.fmean(d),
        "hp_lost_change_mean": lost_change,
    }


def sensitivity_variants(m: Matchup, units: dict[str, UnitTemplate], rules: CombatRules, rules_doc: dict) -> list[dict]:
    """One variant per published alternative value of a unit stat or rule used by the boards."""
    out = []
    champs = {u.champion for u in m.blue.units} | {u.champion for u in m.red.units}
    for cid in sorted(champs):
        tpl = units.get(cid)
        if not tpl:
            continue
        for fld, alts in tpl.stat_alternatives.items():
            for v in alts:
                out.append({"label": f"{tpl.name} {fld} {v} (conflicting source)", "assume": {f"{cid}.{fld}": v}})
    for v in rules_doc["rules"]["crit_damage"].get("alternatives", []):
        out.append({"label": f"crit damage {int(round(v * 100))}%", "rules": {"crit_damage": v}})
    for v in rules_doc["rules"]["cast_time"].get("alternatives", []):
        out.append({"label": f"cast time {v:g} s", "rules": {"cast_time": v}})
    out.append({"label": "first attack immediately", "rules": {"first_attack": "immediate"}})
    out.append({"label": "no crits (deterministic reference)", "rules": {"crit_chance": 0.0}})
    return out


def compare(
    m: Matchup, units: dict[str, UnitTemplate], rules: CombatRules, rules_doc: dict, *,
    trials: int, seed: int, sensitivity: bool = True,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    arms = {}
    raw = {}
    for star in m.stars:
        raw[star] = run_arm(m, star, units, rules, trials, seed)
        arms[str(star)] = summarize(raw[star])
    base, up = m.stars[0], m.stars[-1]
    deterministic = rules.crit_chance == 0 or all(arms[str(s)]["distinct_outcomes"] == 1 for s in m.stars)
    result: dict[str, Any] = {
        "matchup": m.name,
        "description": m.description,
        "matchup_file": m.path,
        "blue_boards": {str(s): _arm_board(m, s).describe() for s in m.stars},
        "red_board": m.red.describe(),
        "board_sha256": {"blue": m.blue.sha256, "red": m.red.sha256},
        "slot": m.slot,
        "seed": seed,
        "trials": trials,
        "what_varies": (
            "Only basic-attack critical strikes (chance %.0f%%, damage %.0f%%). Trial k gives each board position its "
            "own crit stream seeded from (seed, k, side, row, col); the %d-star and %d-star fights in trial k read the "
            "same streams, so the n-th attack from a position crits in both fights or in neither."
            % (rules.crit_chance * 100, rules.crit_damage * 100, base, up)
        ) if rules.crit_chance > 0 else "Nothing: crit chance is 0, so every trial is identical.",
        "deterministic": deterministic,
        "arms": arms,
        "paired": paired(raw[base], raw[up]),
        "rules_overrides": dict(rules.overrides),
        "assumed_unit_values": sorted({a for u in units.values() for a in u.assumed}),
    }
    if sensitivity:
        rows = []
        for v in sensitivity_variants(m, units, rules, rules_doc):
            u2 = apply_unit_assumptions(units, v.get("assume"))
            r2 = rules.with_overrides(v.get("rules"))
            s_arms = {}
            s_raw = {}
            for star in m.stars:
                s_raw[star] = run_arm(m, star, u2, r2, trials, seed)
                s_arms[str(star)] = summarize(s_raw[star])
            rows.append({"label": v["label"], "arms": s_arms, "paired": paired(s_raw[base], s_raw[up])})
        result["sensitivity"] = rows
    result["runtime_seconds"] = round(time.perf_counter() - t0, 3)
    return result


def render_compare(res: dict[str, Any]) -> str:
    L = []
    stars = list(res["arms"])
    b, u = stars[0], stars[-1]
    L.append(f"Upgrade comparison: {res['matchup']}")
    if res["description"]:
        L.append(f"  {res['description']}")
    for s in stars:
        L.append(f"  blue ({s}-star {res['slot']}): {res['blue_boards'][s]}")
    L.append(f"  red: {res['red_board']}")
    L.append(f"  seed {res['seed']} | {res['trials']} trials per arm | runtime {res['runtime_seconds']:.2f} s (measured)")
    L.append(f"  varies across trials: {res['what_varies']}")
    if res["rules_overrides"]:
        L.append(f"  rule overrides: {res['rules_overrides']}")
    if res["assumed_unit_values"]:
        L.append(f"  ASSUMED unit values (no source): {', '.join(res['assumed_unit_values'])}")
    L.append("")
    L.append(f"  {'arm':<10}{'P(blue wins) [95% CI]':<30}{'P(red wins)':>12}{'duration s mean (min-max)':>30}")
    for s in stars:
        a = res["arms"][s]
        lo, hi = a["p_blue_win_ci95"]
        win = f"{a['p_blue_win']:.1%} [{lo:.1%}, {hi:.1%}]"
        dur = f"{a['duration_mean']:.2f} ({a['duration_min']:.2f}-{a['duration_max']:.2f})"
        L.append(f"  {s + '-star':<10}{win:<30}{a['p_red_win']:>12.1%}{dur:>30}")
    L.append("  per unit at the end (P alive, mean HP left / max):")
    for s in stars:
        parts = [f"{u['unit']} {u['p_alive']:.0%} alive, {u['hp_left_mean']:.0f}/{u['max_hp']:.0f}"
                 for u in res["arms"][s]["units"].values()]
        L.append(f"    {s}-star: " + "; ".join(parts))
    p = res["paired"]
    hp = ", ".join(f"{k} {v:+.0f}" for k, v in p["hp_lost_change_mean"].items())
    L.append(f"  paired trials: both win {p['both_win']}, only {u}-star wins {p['only_upgrade_wins']}, "
             f"only {b}-star wins {p['only_base_wins']}, neither {p['neither_wins']}")
    L.append(f"  paired mean change from {b}-star to {u}-star: duration {p['duration_change_mean']:+.2f} s; "
             f"HP lost (damage taken after shields): {hp}")
    if p["example_flip_trials"]:
        L.append(f"  trials where the upgrade flips the winner (inspect with fight --trial K --trace): "
                 f"{p['example_flip_trials']}")
    if res["deterministic"]:
        L.append("  The outcome is identical in every trial for each arm (deterministic under these rules).")
    if "sensitivity" in res:
        L.append("")
        L.append("  Sensitivity (same seed and trials; one change at a time):")
        L.append(f"  {'variant':<44}" + "".join(f"{s + '-star P(win)':>16}{s + '-star dur':>13}" for s in stars)
                 + f"{'winner flips':>14}")
        for row in res["sensitivity"]:
            line = f"  {row['label']:<44}"
            for s in stars:
                a = row["arms"][s]
                line += f"{a['p_blue_win']:>16.1%}{a['duration_mean']:>13.2f}"
            pp = row["paired"]
            line += f"{pp['only_upgrade_wins'] + pp['only_base_wins']:>14d}"
            L.append(line)
    return "\n".join(L)
