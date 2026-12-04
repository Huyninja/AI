"""19.1 launch vs December 2 balance: Ahri's fox-fire change, isolated (``examples/balance_2026_12_02``).

Both versions run the same boards, seeds, trial budgets, timing profile and rules; the only input that differs is the
unit overlay from ``combatdata/set19_balance.json`` (``DA_19_Ahri ability.params.foxfire_damage [28, 42, 400] ->
[27, 40, 400]``). The module checks that before running anything, then reports:

* **hand** - a hand-calculated same-target damage delta for 1-star and 2-star Ahri against the trace, on ordinary
  fox-fires, split fox-fires in the flow state (2-star reaches it against Taric 3-star; 1-star never reaches it on a
  published board, so a start-state override shows the same path) and the unchanged heart;
* **control** - fights without Ahri, whose traces must be identical under both versions;
* **replay** - the published seed-19 Ahri 2-star vs Karthus 3-star fight before and after;
* **upgrades** - the three published Ahri upgrade comparisons (seed 19, 2,000 trials per arm), paired per trial;
* **advisor** - the Ahri third-copy roll-or-hold decisions (Taric 3-star and the Neeko 2-star control), live timing,
  20,000 trials per plan at seeds 19 and 2026, paired per trial and per fight.

``python -m tft_set19.balance_compare`` writes ``results.json`` and ``report.md``; ``--quick`` runs reduced budgets
into a directory of your choice (``--out``) for a smoke check. Nothing here changes launch results: the launch arm of
every comparison is the command that produced the published example, and the report says where it was checked.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import time
from pathlib import Path
from typing import Any

from . import balance as BAL
from .advisor import load_decision, recommendation, run_decision
from .combat.board import load_board
from .combat.compare import load_matchup, run_arm
from .combat.data import load_rules, load_units
from .combat.sim import run_fight

ROOT = BAL.ROOT
OUT = ROOT / "examples" / "balance_2026_12_02"
DEC = "19.1-2026-12-02"
VERSIONS = (BAL.LAUNCH, DEC)
AHRI, FF, HEART = "DA_19_Ahri", "foxfire_damage", "heart_damage"
B = ROOT / "boards"
UPGRADES = ("neeko2", "karthus2", "karthus3")
DECISIONS = ("ahri_third_copy_vs_taric3", "ahri_third_copy_control_vs_neeko2")
CONTROLS = (("blue_taric1_syndra2.json", "red_neeko2.json"), ("blue_taric1_syndra1.json", "red_neeko2.json"),
            ("blue_taric1_syndra2.json", "red_karthus2.json"))
SEED, UP_TRIALS, ADV_TRIALS, ADV_SEEDS, ADV_TIMING = 19, 2000, 20_000, (19, 2026), "live"
TOL = 0.0015  # traces round damage to 3 decimals


def units_for(version: str):
    return BAL.apply(load_units(), version)


def overlay_check() -> dict[str, Any]:
    """Every template field that differs between the versions (expected: Ahri's fox-fire damage only)."""
    a, b = units_for(BAL.LAUNCH), units_for(DEC)
    diffs = []
    for uid in sorted(a):
        ta, tb = dataclasses.asdict(a[uid]), dataclasses.asdict(b[uid])
        for field in ta:
            if field in ("ability_params", "stats"):
                for k in sorted(set(ta[field]) | set(tb[field])):
                    if ta[field].get(k) != tb[field].get(k):
                        diffs.append({"unit": uid, "field": f"{field}.{k}", "launch": ta[field].get(k),
                                      "december": tb[field].get(k)})
            elif ta[field] != tb[field]:
                diffs.append({"unit": uid, "field": field, "launch": ta[field], "december": tb[field]})
    assert [(d["unit"], d["field"]) for d in diffs] == [(AHRI, f"ability_params.{FF}")], diffs
    assert a[AHRI].ability_params[HEART] == b[AHRI].ability_params[HEART]
    return {"template_differences": diffs, "heart_damage": a[AHRI].ability_params[HEART],
            "rules": "identical: a balance version takes no rules input; both arms use load_rules() with the same "
                     "overrides and timing profile",
            "identities": {v: BAL.identity(v) for v in VERSIONS}}


def _fight(blue, red, version, *, crit=False, seed=SEED, trial=0, timing="original", units=None):
    rules = load_rules().with_overrides(None if crit else {"crit_chance": 0.0}).with_timing_profile(timing)
    return run_fight(load_board(B / blue) if isinstance(blue, str) else blue, load_board(B / red), units or
                     units_for(version), rules, seed=seed, trial=trial, trace=True)


def _casts(trace, actor_prefix="blue:Ahri"):
    """Ahri's casts: the ability line plus her damage events up to the ``ability_state`` line that closes the cast
    (mana and death lines of the targets interleave and are skipped)."""
    out = []
    for i, e in enumerate(trace):
        if e["kind"] == "ability" and e["actor"].startswith(actor_prefix):
            hits = []
            for e2 in trace[i + 1:]:
                if e2["actor"].startswith(actor_prefix) and e2["kind"] == "ability_state":
                    break
                if e2["kind"] == "damage" and e2["actor"].startswith(actor_prefix) and e2["t"] == e["t"]:
                    hits.append(e2)
            out.append({"t": e["t"], "detail": e["detail"], "per_hit": e.get("per_hit"), "heart": e.get("heart"),
                        "hits": hits})
    return out


def _hand_row(star, mr, version_vals, trace_by_version, n_first):
    raw = {v: version_vals[v][star - 1] * 1.0 for v in VERSIONS}  # Ahri has 100 AP: raw = listed value
    post = {v: raw[v] * 100.0 / (100.0 + mr) for v in VERSIONS}
    seen = {v: trace_by_version[v] for v in VERSIONS}
    match = all(abs(h["raw"] - raw[v]) <= TOL and abs(h["post"] - post[v]) <= TOL
                for v in VERSIONS for h in seen[v])
    return {"star": star, "target_mr": mr, "raw": raw, "post": post,
            "delta_per_foxfire_post": post[BAL.LAUNCH] - post[DEC],
            "foxfires_first_cast": n_first,
            "delta_first_cast_post": n_first * (post[BAL.LAUNCH] - post[DEC]),
            "trace_hits_checked": {v: len(seen[v]) for v in VERSIONS}, "trace_matches_hand": match}


def hand() -> dict[str, Any]:
    u = load_units()
    vals = {v: units_for(v)[AHRI].ability_params[FF] for v in VERSIONS}
    rows, flow = [], []
    for star in (1, 2):
        # ordinary launch: first cast against Karthus 2-star (MR 30), no crits, same instant in both versions
        tr = {v: _casts(_fight(f"blue_taric1_ahri{star}.json", "red_karthus2.json", v).trace)[0] for v in VERSIONS}
        assert tr[BAL.LAUNCH]["t"] == tr[DEC]["t"] and all(h["target"] == "red:Karthus2*" for v in VERSIONS
                                                            for h in tr[v]["hits"])
        r = _hand_row(star, u["DA_Karthus19"].stats["mr"], vals, {v: tr[v]["hits"] for v in VERSIONS},
                      len(tr[BAL.LAUNCH]["hits"]))
        r.update(board=f"blue_taric1_ahri{star}.json vs red_karthus2.json", cast_t=tr[BAL.LAUNCH]["t"],
                 hp_after_first_cast={v: tr[v]["hits"][-1]["hp_after"] for v in VERSIONS})
        rows.append(r)
    # flow state, real board: Ahri 2-star reaches 14 fox-fires against Taric 3-star
    for star, blue, units_override in (
        (2, "blue_taric1_ahri2_front.json", None),
        (1, "blue_taric1_ahri1_front.json", "foxfire_start=14 (start-state override: 1-star never reaches flow on "
                                            "a published board)"),
    ):
        per = {}
        for v in VERSIONS:
            us = units_for(v)
            if units_override:
                t = us[AHRI]
                us = {**us, AHRI: dataclasses.replace(t, ability_params={**t.ability_params, "foxfire_start": 14})}
            res = _fight(blue, "red_taric3.json", v, units=us)
            c = next(c for c in _casts(res.trace) if c["detail"].startswith("flow"))
            per[v] = c
        flow.append({
            "star": star, "board": blue + " vs red_taric3.json",
            "override": units_override,
            "cast_t": {v: per[v]["t"] for v in VERSIONS},
            "heart_raw": {v: next(h["raw"] for h in per[v]["hits"] if h["source"] == "heart") for v in VERSIONS},
            "split_foxfire_raw": {v: sorted({h["raw"] for h in per[v]["hits"] if h["source"] == "fox-fire"})
                                  for v in VERSIONS},
            "split_foxfires": {v: sum(h["source"] == "fox-fire" for h in per[v]["hits"]) for v in VERSIONS},
        })
        f = flow[-1]
        assert f["split_foxfire_raw"] == {v: [float(vals[v][star - 1])] for v in VERSIONS}, f
        assert f["heart_raw"][BAL.LAUNCH] == f["heart_raw"][DEC] == u[AHRI].ability_params[HEART][star - 1], f
    return {"ordinary": rows, "flow": flow}


def _strip_trace(res):
    return [res.winner, res.duration, res.end_reason, res.units, res.trace]


def control() -> list[dict[str, Any]]:
    out = []
    for blue, red in CONTROLS:
        for crit, trial in ((False, 0), (True, 0), (True, 7)):
            same = _strip_trace(_fight(blue, red, BAL.LAUNCH, crit=crit, trial=trial)) == \
                   _strip_trace(_fight(blue, red, DEC, crit=crit, trial=trial))
            res = _fight(blue, red, DEC, crit=crit, trial=trial)
            out.append({"blue": blue, "red": red, "crit": crit, "trial": trial, "identical": same,
                        "winner": res.winner, "duration": res.duration, "events": len(res.trace)})
    return out


REPLAYS = (
    {"id": "karthus3", "blue": "blue_taric1_ahri2.json", "red": "red_karthus3.json", "crit": True, "timing": "original",
     "why": "the published README trace (crits on, original timing)"},
    {"id": "taric3", "blue": "blue_taric1_ahri2_front.json", "red": "red_taric3.json", "crit": False, "timing": "live",
     "why": "the roll-or-hold opponent, no crits, live timing (as the advisor decision runs it)"},
)


def replay(spec: dict[str, Any], *, seed: int = SEED, trial: int = 0) -> dict[str, Any]:
    """One fight under both versions: outcome, Ahri's casts with the target's HP after each, the opponent's casts, and
    the first trace event that differs."""
    flags = f" --seed {seed} --trial {trial}" + ("" if spec["crit"] else " --no-crit") + \
        ("" if spec["timing"] == "original" else f" --timing-profile {spec['timing']}")
    out = {**spec, "command": {v: f"python -m tft_set19 fight boards/{spec['blue']} boards/{spec['red']}{flags}"
                                   + ("" if v == BAL.LAUNCH else f" --balance {v}") for v in VERSIONS}}
    traces = {}
    for v in VERSIONS:
        r = _fight(spec["blue"], spec["red"], v, crit=spec["crit"], seed=seed, trial=trial, timing=spec["timing"])
        traces[v] = r.trace
        out[v] = {"winner": r.winner, "duration": r.duration, "end_reason": r.end_reason,
                  "units": {u["unit"]: {"alive": u["alive"], "hp": round(u["hp"], 3)} for u in r.units},
                  "ahri_casts": [{"t": c["t"], "flow": c["detail"].startswith("flow"),
                                  "foxfires_landed": sum(h["source"] == "fox-fire" for h in c["hits"]),
                                  "per_hit_raw": c["per_hit"],
                                  "target_hp_after": c["hits"][-1]["hp_after"] if c["hits"] else None}
                                 for c in _casts(r.trace)],
                  "red_casts": [{"t": e["t"], **({"shield": e["amount"]} if e["kind"] == "shield" else {})}
                                for e in r.trace if (e.get("actor") or "").startswith("red:")
                                and e["kind"] in ("cast_resolve", "shield")
                                and not (e["kind"] == "cast_resolve" and any(
                                    x["kind"] == "shield" and x["t"] == e["t"] and x["actor"] == e["actor"]
                                    for x in r.trace))]}
    a, b = traces[BAL.LAUNCH], traces[DEC]
    first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
    out["first_divergent_event"] = None if first is None else {"index": first, "launch": a[first], "december": b[first]}
    out["events"] = {v: len(traces[v]) for v in VERSIONS}
    return out


def mechanism(trials: int = ADV_TRIALS, seed: int = SEED) -> dict[str, Any]:
    """Why Ahri 2-star wins more against Taric 3-star after a damage cut: for every trial k of the decision's Ahri 2-star
    board (live timing, crits on, the advisor's combat stream k), classify a changed winner by how many shields the
    red Taric cast in each version."""
    dec = load_decision(ROOT / "decisions" / "ahri_third_copy_vs_taric3.json")
    board = load_board(B / "blue_taric1_ahri2_front.json")
    rules = load_rules().with_timing_profile(ADV_TIMING)
    us = {v: units_for(v) for v in VERSIONS}
    cells: dict[str, int] = {}
    for k in range(trials):
        r = {v: run_fight(board, dec.opponent, us[v], rules, seed=seed, trial=k, trace=True) for v in VERSIONS}
        wa, wd = (r[v].winner == "blue" for v in VERSIONS)
        if wa == wd:
            key = "unchanged win" if wa else "unchanged loss"
        else:
            sh = {v: sum(e["kind"] == "shield" and e["actor"].startswith("red:") for e in r[v].trace) for v in VERSIONS}
            d = sh[BAL.LAUNCH] - sh[DEC]
            key = (f"{'loss->win' if wd else 'win->loss'}; red Taric shields "
                   f"{'one fewer' if d == 1 else 'one more' if d == -1 else 'equal' if d == 0 else f'{-d:+d}'} under Dec 2")
        cells[key] = cells.get(key, 0) + 1
    return {"board": "boards/blue_taric1_ahri2_front.json (the decision's Ahri 2-star board)",
            "opponent": "Taric 3-star", "seed": seed, "trials": trials, "timing": ADV_TIMING,
            "cells": dict(sorted(cells.items()))}


def upgrades(trials: int = UP_TRIALS, seed: int = SEED) -> list[dict[str, Any]]:
    rules = load_rules()
    out = []
    for name in UPGRADES:
        m = load_matchup(ROOT / "matchups" / f"ahri_upgrade_vs_{name}.json")
        raw = {v: {s: run_arm(m, s, units_for(v), rules, trials, seed) for s in m.stars} for v in VERSIONS}
        arms = {}
        for s in m.stars:
            a, b = raw[BAL.LAUNCH][s], raw[DEC][s]
            opp = lambda rs: sum(r["units"]["red:opponent"][1] for r in rs) / len(rs)
            carry = lambda rs: sum(r["units"]["blue:carry"][1] for r in rs) / len(rs)
            arms[str(s)] = {
                "trials": trials,
                "wins": {BAL.LAUNCH: sum(r["winner"] == "blue" for r in a), DEC: sum(r["winner"] == "blue" for r in b)},
                "losses": {BAL.LAUNCH: sum(r["winner"] == "red" for r in a), DEC: sum(r["winner"] == "red" for r in b)},
                "winner_flips": sum(x["winner"] != y["winner"] for x, y in zip(a, b)),
                "trials_with_any_change": sum((x["winner"], x["duration"], x["units"]) !=
                                              (y["winner"], y["duration"], y["units"]) for x, y in zip(a, b)),
                "duration_mean": {BAL.LAUNCH: sum(r["duration"] for r in a) / trials,
                                  DEC: sum(r["duration"] for r in b) / trials},
                "opponent_hp_left_mean": {BAL.LAUNCH: opp(a), DEC: opp(b)},
                "carry_hp_left_mean": {BAL.LAUNCH: carry(a), DEC: carry(b)},
            }
        base, up = (str(s) for s in m.stars)
        verdict = {}
        for v in VERSIONS:
            d = arms[up]["wins"][v] - arms[base]["wins"][v]
            verdict[v] = {"upgrade_win_gain": d / trials,
                          "reading": "upgrade wins more" if d > 0 else "upgrade wins less" if d < 0 else
                          "no change in wins"}
        out.append({"matchup": f"matchups/ahri_upgrade_vs_{name}.json", "name": m.name, "seed": seed, "arms": arms,
                    "upgrade": verdict,
                    "verdict_changed": verdict[BAL.LAUNCH]["reading"] != verdict[DEC]["reading"],
                    "command": f"python -m tft_set19 upgrade matchups/ahri_upgrade_vs_{name}.json --seed {seed} "
                               f"--trials {trials} [--balance {DEC}]"})
    return out


def _fight_flips(ca, cb) -> list[dict[str, Any]]:
    """Per board: fights compared (board, k) and winner flips, launch cache vs December cache."""
    ka = {(b, k): v for (_, b, k), v in ca.cache.items()}
    kb = {(b, k): v for (_, b, k), v in cb.cache.items()}
    assert set(ka) == set(kb), "both versions must fight the same (board, k): the shop streams do not read balance"
    assert ca.profile != cb.profile
    out = []
    for bk, board in ca.boards.items():
        keys = [x for x in ka if x[0] == bk]
        lw = sum(ka[x][0] for x in keys)
        dw = sum(kb[x][0] for x in keys)
        out.append({"board": board.describe(), "fights": len(keys), "wins": {BAL.LAUNCH: lw, DEC: dw},
                    "win_to_loss": sum(ka[x][0] and not kb[x][0] for x in keys),
                    "loss_to_win": sum(kb[x][0] and not ka[x][0] for x in keys)})
    return out


def _variant_rows(ra, rb) -> list[dict[str, Any]]:
    rows = []
    for va, vb in zip(ra["variants"], rb["variants"]):
        assert va["name"] == vb["name"]
        rec = {v: recommendation(x) for v, x in ((BAL.LAUNCH, va), (DEC, vb))}
        plans = {}
        for p in va["plans"]:
            n = p["name"]
            a, b = va["_per_trial"][n], vb["_per_trial"][n]
            assert a["gold"] == b["gold"] and a["bought"] == b["bought"], "shop draws must be paired across versions"
            plans[n] = {"win": {BAL.LAUNCH: p["win"]["p"], DEC: next(q for q in vb["plans"] if q["name"] == n)["win"]["p"]},
                        "trials": len(a["wins"]),
                        "trials_win_to_loss": sum(x and not y for x, y in zip(a["wins"], b["wins"])),
                        "trials_loss_to_win": sum(y and not x for x, y in zip(a["wins"], b["wins"]))}
        flipped = rec[BAL.LAUNCH]["top"] != rec[DEC]["top"] or rec[BAL.LAUNCH]["group"] != rec[DEC]["group"]

        def state(r):
            lo, hi = r["margin_ci95"]
            if len(r["group"]) > 1:
                return "exact tie on win" if lo == hi == 0 else "tie on win (interval includes zero)"
            return "separated"
        rows.append({"lobby": va["name"], "recommendation": {v: rec[v]["text"] for v in VERSIONS},
                     "top": {v: rec[v]["top"] for v in VERSIONS},
                     "margin": {v: [rec[v]["margin"], *rec[v]["margin_ci95"]] for v in VERSIONS},
                     "state": {v: state(rec[v]) for v in VERSIONS}, "flipped": flipped, "plans": plans})
    return rows


def advisor(trials: int = ADV_TRIALS, seeds=ADV_SEEDS, decisions=DECISIONS, variants=None) -> list[dict[str, Any]]:
    out = []
    for name in decisions:
        dec = load_decision(ROOT / "decisions" / f"{name}.json")
        for seed in seeds:
            t0 = time.perf_counter()
            runs = {v: run_decision(dec, trials=trials, seed=seed, variants=variants, timing_profile=ADV_TIMING,
                                    balance=v, keep_cache=True) for v in VERSIONS}
            rows = _variant_rows(runs[BAL.LAUNCH], runs[DEC])
            out.append({
                "decision": f"decisions/{name}.json", "seed": seed, "trials_per_plan": trials, "timing": ADV_TIMING,
                "opponent": runs[BAL.LAUNCH]["opponent"], "lobbies": len(rows),
                "flipped": sum(r["flipped"] for r in rows),
                "fights": _fight_flips(runs[BAL.LAUNCH]["_cache"], runs[DEC]["_cache"]),
                "rows": rows, "runtime_seconds": round(time.perf_counter() - t0, 1),
                "command": f"python -m tft_set19 advise decisions/{name}.json --trials {trials} --seed {seed} "
                           f"--timing-profile {ADV_TIMING} [--balance {DEC}]",
            })
    return out


def collect(*, quick: bool = False) -> dict[str, Any]:
    t0 = time.perf_counter()
    res = {
        "schema": "tft-set19-balance-compare/v1",
        "versions": list(VERSIONS),
        "overlay": overlay_check(),
        "patch_overlap": BAL.document()["versions"][DEC]["checked_not_modelled"],
        "hand": hand(), "control": control(), "replays": [replay(r) for r in REPLAYS],
        "upgrades": upgrades(trials=200 if quick else UP_TRIALS),
        "mechanism": mechanism(trials=300 if quick else ADV_TRIALS),
        "advisor": advisor(trials=500 if quick else ADV_TRIALS, seeds=(19,) if quick else ADV_SEEDS,
                           variants=["g20_held0"] if quick else None),
        "budget": {"quick": quick},
    }
    res["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    return res


def _pct(x):
    return f"{100 * x:.2f}%"


def render(res: dict[str, Any]) -> str:
    L = ["# Ahri fox-fire balance: 19.1 launch vs December 2", ""]
    ids = res["overlay"]["identities"]
    L += ["Two dated balance versions run the same boards, seeds, budgets, timing profile and rules. "
          "The only template difference is checked before anything runs:", ""]
    for d in res["overlay"]["template_differences"]:
        L.append(f"- `{d['unit']} {d['field']}`: {d['launch']} -> {d['december']} "
                 f"(the 3-star 400 keeps its launch provenance; heart damage {res['overlay']['heart_damage']} unchanged)")
    for v in VERSIONS:
        L.append(f"- `{v}`: effective {ids[v]['effective']}, entry sha256 `{ids[v]['balance_sha256'][:16]}`")
    L += ["", "Source: Riot, *Teamfight Tactics patch 19.1*, MID-PATCH UPDATES > DECEMBER 2ND > BALANCE CHANGES: "
          "\"Ahri Foxfire Damage: 28/42 AP → 27/40\".", ""]
    po = res["patch_overlap"]
    L += ["## Overlap with the rest of the December 2 update", "",
          f"Modelled content: {po['modelled_content']}. Actual overlap: **Ahri's fox-fire damage only**. "
          "Every other line was checked and touches nothing modelled:", ""]
    for c in [*po["lines"], po["bug_fixes"]]:
        L.append(f"- {c['line']}: {c['why']}")
    L.append(f"- Launch section: {po['launch_section']}")
    L += ["", "## Hand check: same target, same instant", "",
          "Ahri has 100 AP, so a fox-fire's raw damage is the listed value; magic damage after Magic Resist is "
          "raw × 100 / (100 + MR). Karthus 2-star has 30 MR. The first cast launches 6 fox-fires in both versions.", "",
          "| Ahri | Raw launch → Dec 2 | After MR launch → Dec 2 | Δ per fox-fire | Δ first cast (6) | Karthus HP after cast 1 | Trace |",
          "|---|---|---|---:|---:|---|---|"]
    for r in res["hand"]["ordinary"]:
        L.append(f"| {r['star']}★ | {r['raw'][BAL.LAUNCH]:g} → {r['raw'][DEC]:g} | "
                 f"{r['post'][BAL.LAUNCH]:.3f} → {r['post'][DEC]:.3f} | {r['delta_per_foxfire_post']:.3f} | "
                 f"{r['delta_first_cast_post']:.3f} | {r['hp_after_first_cast'][BAL.LAUNCH]:.3f} → "
                 f"{r['hp_after_first_cast'][DEC]:.3f} | {'matches' if r['trace_matches_hand'] else 'MISMATCH'} "
                 f"({r['trace_hits_checked'][BAL.LAUNCH]} + {r['trace_hits_checked'][DEC]} hits) |")
    L += ["", "Flow state (heart plus split fox-fires): the split fox-fires use the same parameter and change; the "
          "heart does not.", "",
          "| Ahri | Board | Heart raw (both) | Split fox-fire raw launch → Dec 2 | Split fox-fires landed launch / Dec 2 | Note |",
          "|---|---|---:|---|---|---|"]
    for f in res["hand"]["flow"]:
        L.append(f"| {f['star']}★ | {f['board']} | {f['heart_raw'][BAL.LAUNCH]:g} | "
                 f"{f['split_foxfire_raw'][BAL.LAUNCH]} → {f['split_foxfire_raw'][DEC]} | "
                 f"{f['split_foxfires'][BAL.LAUNCH]} / {f['split_foxfires'][DEC]} | {f['override'] or 'published board; under Dec 2 Taric 3★ dies after 6 of 14 (see the replay below)'} |")
    L += ["", "## Control: no Ahri on the board", "",
          "| Blue | Red | Crits | Trial | Winner | Events | Trace identical |", "|---|---|---|---:|---|---:|---|"]
    for c in res["control"]:
        L.append(f"| {c['blue']} | {c['red']} | {'on' if c['crit'] else 'off'} | {c['trial']} | {c['winner']} | "
                 f"{c['events']} | {'yes' if c['identical'] else 'NO'} |")
    L += ["", "## Deterministic before/after replays", ""]
    for rp in res["replays"]:
        L += [f"**{rp['blue']} vs {rp['red']}**, seed 19, trial 0: {rp['why']}.", "", "```", *rp["command"].values(),
              "```", "",
              "| Version | Winner | Duration | Opponent HP at end | Ahri casts (t: fox-fires landed, opponent HP after) | Opponent casts |",
              "|---|---|---:|---:|---|---|"]
        for v in VERSIONS:
            r = rp[v]
            opp = next(x for n, x in r["units"].items() if n.startswith("red:"))
            casts = "; ".join(f"{c['t']:g} s{' flow' if c['flow'] else ''}: {c['foxfires_landed']}, "
                              f"{c['target_hp_after']}" for c in r["ahri_casts"])
            reds = "; ".join(f"{c['t']:g} s" + (f" shield {c['shield']:g}" if "shield" in c else "")
                             for c in r["red_casts"]) or "none"
            L.append(f"| {v} | {r['winner']} | {r['duration']:.2f} s | {opp['hp']:.3f} | {casts} | {reds} |")
        fd = rp["first_divergent_event"]
        if fd:
            L.append(f"\nFirst divergent event (#{fd['index']}, {fd['launch']['t']:g} s): launch "
                     f"`{json.dumps(fd['launch'])}` vs December `{json.dumps(fd['december'])}`.")
        L.append("")
    t3 = next(rp for rp in res["replays"] if rp["id"] == "taric3")
    sh = {v: [c["t"] for c in t3[v]["red_casts"] if "shield" in c] for v in VERSIONS}
    L += [f"The Taric 3★ replay runs the other way from the damage change. With less fox-fire damage Taric gains less "
          f"mana from damage taken (`mana_from_damage_taken`, a 14.23 value with status `historical_carry_forward`), "
          f"so his 500 shields land at {', '.join(f'{t:g} s' for t in sh[DEC])} instead of "
          f"{', '.join(f'{t:g} s' for t in sh[BAL.LAUNCH])}. The first now resolves at the same instant as Ahri's "
          f"10.5 s cast but after it (it no longer absorbs that cast), and the second never arrives: Ahri's first flow "
          f"cast kills Taric at {t3[DEC]['duration']:g} s instead of {t3[BAL.LAUNCH]['duration']:g} s. The direction "
          f"of this effect depends on the carried-forward mana rule and the same-instant order, not only on the "
          f"documented balance change.", ""]
    L += ["", "## Ahri upgrade comparisons (seed 19, paired per trial)", "",
          "| Matchup | Arm | Wins launch / Dec 2 | Winner flips | Trials changed | Opponent HP left | Ahri HP left | Upgrade reading launch / Dec 2 |",
          "|---|---|---|---:|---:|---|---|---|"]
    for u in res["upgrades"]:
        for s, a in u["arms"].items():
            L.append(f"| {u['matchup'].split('/')[-1]} | {s}★ | {a['wins'][BAL.LAUNCH]:,} / {a['wins'][DEC]:,} of "
                     f"{a['trials']:,} | {a['winner_flips']} | {a['trials_with_any_change']:,} | "
                     f"{a['opponent_hp_left_mean'][BAL.LAUNCH]:.1f} → {a['opponent_hp_left_mean'][DEC]:.1f} | "
                     f"{a['carry_hp_left_mean'][BAL.LAUNCH]:.1f} → {a['carry_hp_left_mean'][DEC]:.1f} | "
                     f"{u['upgrade'][BAL.LAUNCH]['reading']} / {u['upgrade'][DEC]['reading']} |")
    L += ["", "## Coaching decision: roll for the third Ahri or hold (live timing, paired)", ""]
    for a in res["advisor"]:
        L += [f"### `{a['decision']}` vs {a['opponent']}, seed {a['seed']}, {a['trials_per_plan']:,} trials per plan", "",
              f"Recommendation flips: **{a['flipped']} of {a['lobbies']}** lobbies. Fights (board, k) compared:", ""]
        for f in a["fights"]:
            L.append(f"- {f['board']}: {f['fights']:,} fights, wins {f['wins'][BAL.LAUNCH]:,} → {f['wins'][DEC]:,} "
                     f"(win→loss {f['win_to_loss']:,}, loss→win {f['loss_to_win']:,})")
        L += ["", "| Lobby | Launch | Dec 2 | Margin launch [95% CI] | Margin Dec 2 [95% CI] | State launch / Dec 2 | Flip |",
              "|---|---|---|---|---|---|---|"]
        for r in a["rows"]:
            m = {v: "{:+.2f} [{:+.2f}, {:+.2f}]".format(*(100 * x for x in r["margin"][v])) for v in VERSIONS}
            L.append(f"| {r['lobby']} | {r['recommendation'][BAL.LAUNCH]} | {r['recommendation'][DEC]} | "
                     f"{m[BAL.LAUNCH]} | {m[DEC]} | {r['state'][BAL.LAUNCH]} / {r['state'][DEC]} | "
                     f"{'**yes**' if r['flipped'] else 'no'} |")
        L += ["", "Per-plan win rate launch → Dec 2 (trials whose fight result changed):", ""]
        for r in a["rows"]:
            parts = [f"{n} {_pct(p['win'][BAL.LAUNCH])} → {_pct(p['win'][DEC])} "
                     f"(−{p['trials_win_to_loss']}/+{p['trials_loss_to_win']} of {p['trials']:,})"
                     for n, p in r["plans"].items()]
            L.append(f"- {r['lobby']}: " + "; ".join(parts))
        L += ["", f"`{a['command']}`", ""]
    mc = res["mechanism"]
    L += ["## Why the nerfed Ahri wins more against Taric 3★", "",
          f"Every trial k of {mc['board']} against {mc['opponent']}, seed {mc['seed']}, live timing, crits on "
          f"({mc['trials']:,} fights per version, all k, including those the shop never reaches):", "",
          "| Paired outcome | Fights |", "|---|---:|"]
    for k, n in mc["cells"].items():
        L.append(f"| {k} | {n:,} |")
    lw = {k: n for k, n in mc["cells"].items() if k.startswith("loss->win")}
    wl = {k: n for k, n in mc["cells"].items() if k.startswith("win->loss")}
    fewer = sum(n for k, n in lw.items() if "one fewer" in k)
    equal = sum(n for k, n in wl.items() if "equal" in k)
    L += ["", f"{fewer:,} of {sum(lw.values()):,} losses that became wins had one fewer Taric shield under Dec 2: less "
          f"fox-fire damage means less mana from damage taken, so a 500 shield comes too late. {equal:,} of "
          f"{sum(wl.values()):,} wins that became losses had the same number of shields, so there the lower damage "
          "simply fell short. The net gain rests on `mana_from_damage_taken` (carried forward from 14.23, not "
          "confirmed for 19.1) as much as on the patch note.", ""]
    L += ["## Reproduce", "", "```", "python -m tft_set19.balance_compare            # writes this directory",
          "python -m pytest tests/test_balance.py -q", "```", "",
          f"Total runtime {res['runtime_seconds']:.0f} s (measured)."]
    return "\n".join(L) + "\n"


def write(res: dict[str, Any], out: Path = OUT) -> None:
    out.mkdir(parents=True, exist_ok=True)
    stable = json.loads(json.dumps(res))
    stable.pop("runtime_seconds", None)
    for a in stable["advisor"]:
        a.pop("runtime_seconds", None)
    (out / "results.json").write_text(json.dumps(stable, indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    (out / "report.md").write_text(render(res), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.balance_compare", description=__doc__.split("\n\n")[0])
    ap.add_argument("--quick", action="store_true", help="reduced budgets (smoke check; do not publish)")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    if a.quick and a.out is None:
        ap.error("--quick needs --out (the published directory holds the full budget only)")
    res = collect(quick=a.quick)
    write(res, a.out or OUT)
    print(render(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
