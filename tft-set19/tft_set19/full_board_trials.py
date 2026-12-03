"""Controlled trials at the eight-unit matched budget (milestone 2, checkpoint 2 follow-up).

The published head-to-head (``eight_front_anchor`` vs ``eight_back_carry``) changes units, duplicates, positions,
stars and Belt holders at once, so it cannot say which choice matters. Each trial here keeps a board's roster,
hexes, stars and opponent identical and changes one thing:

* ``belts_front_anchor``: ``eight_front_anchor`` with its two Belts on the 2-star Taric and Annie (shipped) or on its
  1-star Karthus and Yunara; opponent ``eight_back_carry`` unchanged.
* ``belts_back_carry``: ``eight_back_carry`` with its Belts on the 2-star Karthus and Yunara (shipped) or on its
  1-star Taric and Annie; opponent ``eight_front_anchor`` unchanged.
* ``position_back_carry``: ``eight_back_carry`` with its 2-star Belted carries in the back corners (shipped, r4c1 and
  r4c7) or moved to r4c3 and r4c5; nothing else changes; opponent ``eight_front_anchor``.

Every variant is fought on the same development seeds (950000-950063) from both seats, under ``flex-v2-board`` and
under ``flex-v2-board-checked``, against two fixed opponents: the cross board (the published matchup, which one side
wins on nearly every seed) and the trial's own base board (a near-even mirror, where a change is visible in the
win counts). Arms are paired by (opponent, rules profile, seat, seed). The win-rate comparison uses only pairs
where both arms resolve to win, loss or draw (a draw counts as not a win); assumption-dependent, timeout and refused
results are excluded with their reasons. The surviving-HP margin is compared where both fights have measured survivor
data; margins from disputed fights (the baseline-assumption run) are reported apart, and a refused fight has no margin.
Each (opponent, profile, seat) cell is a win-rate preference, a margin-only preference (a smaller loss when the
fights are still lost), identical observed outcomes, or inconclusive. ``belt_swap_checksum`` moves both boards'
Belts at once (a joint change, reported as an independent check, not a trial). Development results only: not
training data and not certification.

``python -m tft_set19.full_board_trials`` writes ``examples/full_board/trials.json`` and ``trials.md``.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from . import four_unit_v2 as V
from . import full_board as FB

BELT = "DA_Component_GiantsBelt"
PROFILES = (FB.PROFILE, FB.CHECKED)


def with_belts(doc: dict[str, Any], holders: list[tuple[str, int]], name: str) -> dict[str, Any]:
    """``doc`` with Belts on exactly the units given as (champion, star); nothing else changes."""
    d = copy.deepcopy(doc)
    d["name"] = name
    for u in d["units"]:
        u.pop("item", None)
    for champ, star in holders:
        hits = [u for u in d["units"] if u["champion"] == champ and u["star"] == star]
        if len(hits) != 1:
            raise ValueError(f"{name}: {len(hits)} units are {champ} {star}-star")
        hits[0]["item"] = BELT
    return d


def moved(doc: dict[str, Any], moves: dict[str, tuple[int, int]], name: str) -> dict[str, Any]:
    """``doc`` with the units of the given slots moved to new (row, col); nothing else changes."""
    d = copy.deepcopy(doc)
    d["name"] = name
    for u in d["units"]:
        if u.get("slot") in moves:
            u["row"], u["col"] = moves[u["slot"]]
    return d


def trials() -> dict[str, dict[str, Any]]:
    X, Y = FB.load("eight_front_anchor"), FB.load("eight_back_carry")
    return {
        "belts_front_anchor": {
            "changed": "Belt holders only", "opponent": Y,
            "base": with_belts(X, [("DA_Taric19", 2), ("DA_Annie19", 2)], "front_anchor, Belts on 2-star Taric/Annie"),
            "variant": with_belts(X, [("DA_Karthus19", 1), ("DA_Yunara19", 1)],
                                  "front_anchor, Belts on 1-star Karthus/Yunara")},
        "belts_back_carry": {
            "changed": "Belt holders only", "opponent": X,
            "base": with_belts(Y, [("DA_Karthus19", 2), ("DA_Yunara19", 2)], "back_carry, Belts on 2-star Karthus/Yunara"),
            "variant": with_belts(Y, [("DA_Taric19", 1), ("DA_Annie19", 1)], "back_carry, Belts on 1-star Taric/Annie")},
        "position_back_carry": {
            "changed": "two hexes only", "opponent": X,
            "base": moved(Y, {}, "back_carry, 2-star carries in the corners (r4c1, r4c7)"),
            "variant": moved(Y, {"Karthus_2": (4, 3), "Yunara_2": (4, 5)},
                             "back_carry, 2-star carries centred (r4c3, r4c5)")},
    }


def _same_except(a: dict[str, Any], b: dict[str, Any], what: str) -> None:
    """Fail unless the two boards differ only in ``what`` (Belt holders, or hexes)."""
    key = (lambda u: (u["champion"], u["star"], u.get("item"))) if what == "hexes" else \
        (lambda u: (u["champion"], u["star"], u["row"], u["col"]))
    if a["level"] != b["level"] or sorted(map(key, a["units"])) != sorted(map(key, b["units"])):
        raise ValueError(f"{a['name']} and {b['name']} differ in more than their {what}")


def margin(o: dict[str, Any], seat: str) -> float | None:
    """Surviving HP of the trial board's side minus the opponent's (shields excluded) at the end of the fight.

    ``None`` when the record has no survivor data (a refused fight never ran): a missing margin is not a measured
    zero. A mutual elimination has survivor data (nobody) and a measured margin of 0."""
    if o.get("survivors") is None:
        return None
    hp = {"blue": 0.0, "red": 0.0}
    for u in o["survivors"]:
        hp[u["unit"].split(":", 1)[0]] += u["hp"]
    other = "red" if seat == "blue" else "blue"
    return round(hp[seat] - hp[other], 2)


def sign_test(plus: int, minus: int) -> float:
    """Two-sided exact binomial p-value for ``plus`` vs ``minus`` non-tied pairs at 1/2."""
    from math import comb
    n, k = plus + minus, min(plus, minus)
    if n == 0:
        return 1.0
    return round(min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n), 4)


def _side(o: dict[str, Any], seat: str) -> str:
    """The trial board's result in one record: win, loss, draw, timeout, assumption_dependent or refused."""
    out = o["outcome"]
    if out in ("blue", "red"):
        return "win" if out == seat else "loss"
    return {"unresolved": "timeout", "unsupported": "refused"}.get(out, out)


RESULTS = ("win", "loss", "draw", "timeout", "assumption_dependent", "refused")
# Results that settle a fight under the rules profile: they can enter the win-rate comparison.
RESOLVED = ("win", "loss", "draw")
# A draw (mutual elimination) damages both players in TFT, so for the win-rate metric it counts as not a win: a
# draw/loss or draw/draw pair is concordant (neither arm wins), a win/draw pair favours the winning arm.
DRAW_RULE = "a draw (mutual elimination) counts as not a win"
ARMS = ("base", "variant")
SIGNIFICANCE = 0.05


def arm_row(o: dict[str, Any], seat: str) -> dict[str, Any]:
    """One arm's result for one seed: result, margin, the margin's basis and, if disputed, the baseline result."""
    r = {"result": _side(o, seat), "margin": margin(o, seat)}
    if r["margin"] is None:
        r["margin_basis"] = "missing"
    elif r["result"] == "assumption_dependent":
        # The rules profile's own run under the baseline assumptions; the checked variants disagree on the outcome.
        r["margin_basis"] = "baseline_assumption"
    else:
        r["margin_basis"] = "measured"
    if o["outcome"] == "assumption_dependent":
        r["profile_result"] = _side({"outcome": o["profile_outcome"]}, seat)
    return r


def pair_rows(arms: dict[str, dict[tuple, dict[str, Any]]]) -> list[dict[str, Any]]:
    """Join the two arms by (opponent, profile, seat, seed). Fails if either arm lacks a key the other has, so a seed
    can never be compared with a different seed, seat, opponent or rules profile."""
    keys = set(arms["base"])
    if keys != set(arms["variant"]):
        raise ValueError(f"arms are not paired: {sorted(keys ^ set(arms['variant']))[:4]}")
    rows = []
    for key in sorted(keys):
        opponent, profile_name, seat, seed = key
        r: dict[str, Any] = {"opponent": opponent, "profile": profile_name, "seat": seat, "seed": seed}
        for w in ARMS:
            a = arms[w][key]
            r[w], r[w + "_margin"], r[w + "_margin_basis"] = a["result"], a["margin"], a["margin_basis"]
            if "profile_result" in a:
                r[w + "_profile_result"] = a["profile_result"]
        rows.append(r)
    return rows


def _check_cell(rows: list[dict[str, Any]]) -> None:
    cells = {(r["opponent"], r["profile"], r["seat"]) for r in rows}
    seeds = [r["seed"] for r in rows]
    if len(cells) > 1 or len(set(seeds)) != len(seeds):
        raise ValueError("a comparison needs one row per seed for one opponent, rules profile and seat")


def _won(x: str) -> bool:
    return x == "win"


def compare_win_rate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Paired win-rate comparison on one (opponent, profile, seat) cell. A pair is eligible only when both arms
    resolve to win, loss or draw; every other pair is excluded with its reason and still counts once in
    ``paired_seeds``. The exact sign test runs on the eligible discordant pairs (exactly one arm wins)."""
    _check_cell(rows)
    elig = [r for r in rows if r["base"] in RESOLVED and r["variant"] in RESOLVED]
    eligible_seeds = {r["seed"] for r in elig}
    excluded = [r for r in rows if r["seed"] not in eligible_seeds]
    reasons: dict[str, int] = {}
    for r in excluded:
        k = f"base {r['base']}, variant {r['variant']}"
        reasons[k] = reasons.get(k, 0) + 1
    fav_v = [r["seed"] for r in elig if _won(r["variant"]) and not _won(r["base"])]
    fav_b = [r["seed"] for r in elig if _won(r["base"]) and not _won(r["variant"])]
    # How the excluded pairs would split if each disputed fight took its baseline-assumption result: shown for
    # sensitivity only, never used for a conclusion.
    def base_view(r, w):
        return r.get(w + "_profile_result", r[w])
    sens = [r for r in excluded if all(base_view(r, w) in RESOLVED for w in ARMS)]
    return {
        "metric": "win rate", "draw_rule": DRAW_RULE,
        "paired_seeds": len(rows), "eligible_pairs": len(elig), "excluded_pairs": len(excluded),
        "excluded_reasons": dict(sorted(reasons.items())),
        "base_wins": sum(_won(r["base"]) for r in elig), "variant_wins": sum(_won(r["variant"]) for r in elig),
        "base_draws": sum(r["base"] == "draw" for r in elig), "variant_draws": sum(r["variant"] == "draw" for r in elig),
        "both_win": sum(_won(r["base"]) and _won(r["variant"]) for r in elig),
        "both_loss": sum(r["base"] == r["variant"] == "loss" for r in elig),
        "neither_win_with_draw": sum(not _won(r["base"]) and not _won(r["variant"]) and "draw" in (r["base"], r["variant"])
                                     for r in elig),
        "favours_variant": len(fav_v), "favours_base": len(fav_b),
        "sign_test_p": sign_test(len(fav_v), len(fav_b)) if elig else None,
        "seeds_favouring_variant": fav_v, "seeds_favouring_base": fav_b,
        "excluded_under_baseline_assumptions": {
            "note": "not evidence: excluded pairs re-read with each disputed fight's baseline-assumption result",
            "pairs": len(sens),
            "favours_variant": sum(_won(base_view(r, "variant")) and not _won(base_view(r, "base")) for r in sens),
            "favours_base": sum(_won(base_view(r, "base")) and not _won(base_view(r, "variant")) for r in sens)},
    }


def _margin_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    hi = [r["seed"] for r in rows if r["variant_margin"] > r["base_margin"]]
    lo = [r["seed"] for r in rows if r["variant_margin"] < r["base_margin"]]
    n = len(rows)
    out: dict[str, Any] = {"pairs": n, "variant_higher": len(hi), "base_higher": len(lo), "tied": n - len(hi) - len(lo),
                           "sign_test_p": sign_test(len(hi), len(lo)) if n else None,
                           "base_mean": round(sum(r["base_margin"] for r in rows) / n, 1) if n else None,
                           "variant_mean": round(sum(r["variant_margin"] for r in rows) / n, 1) if n else None,
                           "seeds_variant_higher": hi, "seeds_base_higher": lo}
    out["mean_difference"] = None if not n else round(out["variant_mean"] - out["base_mean"], 1)
    pairs: dict[str, int] = {}
    for r in rows:
        k = f"{r['base']}/{r['variant']}"
        pairs[k] = pairs.get(k, 0) + 1
    out["outcome_pairs"] = dict(sorted(pairs.items()))  # base/variant results behind these margins
    return out


def compare_margin(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Paired surviving-HP comparison on one cell. ``measured``: both margins come from fights the rules profile
    settles (or times out). ``baseline_assumption``: at least one arm is a disputed fight, whose margin is the
    profile's own baseline run; reported apart and never used for a conclusion. Pairs with a missing margin are
    excluded with their reason."""
    _check_cell(rows)
    measured, baseline, reasons = [], [], {}
    for r in rows:
        basis = (r["base_margin_basis"], r["variant_margin_basis"])
        if "missing" in basis:
            k = "; ".join(f"{w} has no survivor data ({r[w]})" for w in ARMS if r[w + "_margin_basis"] == "missing")
            reasons[k] = reasons.get(k, 0) + 1
        elif basis == ("measured", "measured"):
            measured.append(r)
        else:
            baseline.append(r)
    return {"metric": "surviving-HP margin (trial board minus opponent, shields excluded)",
            "paired_seeds": len(rows), "measured": _margin_group(measured),
            "baseline_assumption": _margin_group(baseline),
            "excluded_pairs": sum(reasons.values()), "excluded_reasons": dict(sorted(reasons.items()))}


def _margin_kind(rows: list[dict[str, Any]], seeds: list[int], better: str) -> str:
    """Describe a margin advantage by the outcomes behind it: a better margin in fights the better arm still lost
    is a smaller loss."""
    want = set(seeds)
    res = [r[better] for r in rows if r["seed"] in want]
    if set(res) == {"loss"}:
        return "smaller loss"
    if set(res) == {"win"}:
        return "larger win"
    plural = {"win": "wins", "loss": "losses", "draw": "draws", "timeout": "timeouts"}
    counts = ", ".join(f"{res.count(k)} {k if res.count(k) == 1 else plural[k]}" for k in plural if res.count(k))
    return f"higher surviving-HP margin (the preferred build's results on those pairs: {counts})"


def cell_verdict(rows: list[dict[str, Any]], win: dict[str, Any], mar: dict[str, Any]) -> dict[str, Any]:
    """One of: ``win_rate`` (a supported win-rate preference), ``margin`` (a preference supported only by measured
    surviving-HP margin), ``identical_outcomes`` (every seed gives both arms the same result, margins not separated),
    ``no_eligible_pairs`` or ``inconclusive`` (observed differences that the sign tests do not separate)."""
    identical = all(r["base"] == r["variant"] for r in rows)
    m = mar["measured"]
    v: dict[str, Any] = {"identical_outcomes": identical, "direction": None}
    if win["eligible_pairs"] and win["sign_test_p"] < SIGNIFICANCE:
        v["category"] = "win_rate"
        v["direction"] = "variant" if win["favours_variant"] > win["favours_base"] else "base"
        v["supporting_seeds"] = win["seeds_favouring_" + v["direction"]]
    elif m["pairs"] and m["sign_test_p"] < SIGNIFICANCE:
        v["category"] = "margin"
        v["direction"] = "variant" if m["variant_higher"] > m["base_higher"] else "base"
        v["supporting_seeds"] = m["seeds_variant_higher" if v["direction"] == "variant" else "seeds_base_higher"]
        v["kind"] = _margin_kind(rows, v["supporting_seeds"], v["direction"])
    elif identical:
        v["category"] = "identical_outcomes"
    elif not win["eligible_pairs"]:
        v["category"] = "no_eligible_pairs"
    else:
        v["category"] = "inconclusive"
    return v


def _cell_text(v: dict[str, Any], win: dict[str, Any], mar: dict[str, Any], names: dict[str, str]) -> str:
    m, n = mar["measured"], win["paired_seeds"]
    wr = (f"wins {win['base_wins']} → {win['variant_wins']} ({win['eligible_pairs']} of {n} pairs eligible; "
          f"favour variant {win['favours_variant']}, favour base {win['favours_base']}, {_pe(win['sign_test_p'])})"
          if win["eligible_pairs"] else f"no eligible pairs for the win rate (all {n} excluded)")
    mt = (f"measured margin {m['base_mean']} → {m['variant_mean']} on {m['pairs']} pairs "
          f"(variant higher {m['variant_higher']}, lower {m['base_higher']}, {_pe(m['sign_test_p'])})"
          if m["pairs"] else "no measured margin pairs")
    c = v["category"]
    if c == "win_rate":
        return f"win-rate preference for {names[v['direction']]}: {wr}"
    if c == "margin":
        same = "identical outcomes on every seed; " if v["identical_outcomes"] else ""
        return f"{same}{v['kind']} with {names[v['direction']]} (margin only): {mt}; win rate not separated: {wr}"
    if c == "identical_outcomes":
        return f"identical observed outcomes on all {n} seeds; margins not separated: {mt}"
    if c == "no_eligible_pairs":
        return f"no conclusion: {wr}; {mt}"
    return f"inconclusive on these {n} seeds: {wr}; {mt}"


def scope(tr: dict[str, Any], opp: dict[str, Any]) -> dict[str, Any]:
    """Combine the four cells (2 rules profiles × 2 seats) of one opponent. A recommendation needs the same direction
    from both seats under the frozen profile, and no cell of the checked profile may point the other way. Its basis
    is stated per cell (win rate, or margin only, with a smaller loss called that). Cells that disagree are named.
    Its scope is these two boards, this opponent, this budget, these seats, these rules profiles and these seeds."""
    names = {"base": tr["base"], "variant": tr["variant"]}
    cells = [(p, seat, r["verdict"]) for p, res in opp["profiles"].items() for seat, r in res.items()]
    frozen = [(s, v) for p, s, v in cells if p == FB.PROFILE]
    dirs = {v["direction"] for _s, v in frozen}
    opposed = None
    if len(dirs) == 1 and None not in dirs:
        d = dirs.pop()
        opposed = [(p, s) for p, s, v in cells if v["direction"] not in (None, d)]
    def label(p, s, v):
        c = v["category"]
        what = {"win_rate": "win rate", "margin": v.get("kind", "margin") + ", margin only",
                "identical_outcomes": "identical outcomes", "no_eligible_pairs": "no eligible pairs",
                "inconclusive": "inconclusive"}[c]
        side = f"{v['direction']} " if v["direction"] else ""
        return f"`{p}` {s}: {side}{what}"
    by_cell = "; ".join(label(p, s, v) for p, s, v in cells)
    applies = {"boards": [tr["base"], tr["variant"]], "opponent": opp["opponent"],
               "budget": {k: FB.BUDGET[k] for k in ("level", "unit_gold_ceiling", "stars", "belts")},
               "seats": ["blue", "red"], "profiles": list(PROFILES), "seeds": [FB.SEEDS[0], FB.SEEDS[-1]]}
    where = (f"against '{opp['opponent']}' at the level-8, 20-unit-gold budget, from both seats, on development seeds "
             f"{FB.SEEDS[0]}-{FB.SEEDS[-1]}")
    if opposed == []:
        better = names[d]
        per_seat = {s: "win rate" if v["category"] == "win_rate" else f"{v['kind']} (margin only)" for s, v in frozen}
        if len(set(per_seat.values())) == 1:
            basis = f"{per_seat['blue']}, from both seats"
        else:
            basis = ", ".join(f"{s}: {b}" for s, b in per_seat.items())
        text = f"prefer '{better}' ({tr['changed']} differ; basis under `{FB.PROFILE}`: {basis}) {where}"
        return {"prefer": better, "basis": basis, "text": text, "cells": by_cell, "applies_to": applies}
    cats = {v["category"] for _p, _s, v in cells}
    if all(v["direction"] is None for _p, _s, v in cells):
        if cats == {"identical_outcomes"}:
            why = "identical observed outcomes on every seed, seat and profile; margins not separated"
        else:
            why = f"inconclusive on these {len(FB.SEEDS)} seeds (observed counts in the tables)"
    elif any(a["direction"] and b["direction"] and a["direction"] != b["direction"]
             for _p, _s, a in cells for _q, _t, b in cells):
        why = f"the cells point opposite ways ({by_cell})"
    else:
        why = f"supported in some cells only ({by_cell})"
    return {"prefer": None, "basis": None, "text": f"no recommendation {where}: {why}", "cells": by_cell,
            "applies_to": applies}


def run_trial(t: dict[str, Any], seeds=FB.SEEDS) -> dict[str, Any]:
    _same_except(t["base"], t["variant"], "hexes" if t["changed"] == "two hexes only" else "items")
    FB.matched_budget([t["base"], t["variant"]])
    FB.matched_budget([t["opponent"]])
    out: dict[str, Any] = {"changed": t["changed"], "base": t["base"]["name"], "variant": t["variant"]["name"],
                           "opponent": t["opponent"]["name"], "opponents": {}}
    names = {"base": t["base"]["name"], "variant": t["variant"]["name"]}
    for opp_key, opp in (("cross", t["opponent"]), ("base_mirror", t["base"])):
        o_out: dict[str, Any] = {"opponent": opp["name"], "profiles": {}}
        for p in PROFILES:
            res = {}
            for seat in ("blue", "red"):
                arms: dict[str, dict[tuple, dict[str, Any]]] = {w: {} for w in ARMS}
                for w in ARMS:
                    for sd in seeds:
                        a, b = (t[w], opp) if seat == "blue" else (opp, t[w])
                        arms[w][(opp["name"], p, seat, sd)] = arm_row(V.fight(a, b, seed=sd, profile_name=p), seat)
                rows = pair_rows(arms)
                tally = {w: {k: sum(x[w] == k for x in rows) for k in RESULTS} for w in ARMS}
                win, mar = compare_win_rate(rows), compare_margin(rows)
                verdict = cell_verdict(rows, win, mar)
                verdict["text"] = _cell_text(verdict, win, mar, names)
                res[seat] = {"tally": tally, "win_rate": win, "margin": mar, "verdict": verdict, "rows": rows}
            o_out["profiles"][p] = res
        o_out["scope"] = scope(out, o_out)
        out["opponents"][opp_key] = o_out
    return out


def belt_swap_checksum(profile_name: str = FB.PROFILE, seeds=FB.SEEDS) -> dict[str, Any]:
    """Both boards' Belts moved at once: the front anchor's onto its 1-star Karthus/Yunara, the back carry's onto its
    1-star Taric/Annie; everything else fixed. Counts the anchor formation's wins over both orientations."""
    X = with_belts(FB.load("eight_front_anchor"), [("DA_Karthus19", 1), ("DA_Yunara19", 1)], "front_anchor (Belts back)")
    Y = with_belts(FB.load("eight_back_carry"), [("DA_Taric19", 1), ("DA_Annie19", 1)], "back_carry (Belts front)")
    blue = [V.fight(X, Y, seed=sd, profile_name=profile_name)["outcome"] for sd in seeds]
    red = [V.fight(Y, X, seed=sd, profile_name=profile_name)["outcome"] for sd in seeds]
    return {"profile": profile_name, "anchor_wins_as_blue": blue.count("blue"), "anchor_wins_as_red": red.count("red"),
            "anchor_wins": blue.count("blue") + red.count("red"), "fights": len(blue) + len(red),
            "outcomes_anchor_blue": {k: blue.count(k) for k in sorted(set(blue))},
            "outcomes_anchor_red": {k: red.count(k) for k in sorted(set(red))}}


@V.operation
def collect() -> dict[str, Any]:
    return {"schema": "tft-full-board-trials/v2", "profiles": {p: V.profile(p)["sha256"] for p in PROFILES},
            "seeds": [FB.SEEDS[0], FB.SEEDS[-1]], "budget": FB.BUDGET, "significance": SIGNIFICANCE,
            "draw_rule": DRAW_RULE, "trials": {k: run_trial(t) for k, t in trials().items()},
            "belt_swap_checksum": belt_swap_checksum()}


def _p(x: float | None) -> str:
    if x is None:
        return "n/a"
    return "<0.0001" if x < 0.0001 else f"{x:.4f}"


def _pe(x: float | None) -> str:
    """``p = 0.1234`` or ``p < 0.0001`` for prose."""
    s = _p(x)
    return f"p {s[0]} {s[1:]}" if s.startswith("<") else f"p = {s}"


def _seeds(seeds: list[int], base: int) -> str:
    return ", ".join(f"+{s - base}" for s in seeds) if seeds else "none"


def render(d: dict[str, Any]) -> str:
    s0 = d["seeds"][0]
    L = ["# Controlled trials at the eight-unit budget", "",
         f"Development replays on seeds {s0}-{d['seeds'][1]}, both seats, paired by seed, seat, opponent and rules "
         "profile. Each trial keeps the roster, stars, opponent and every other hex or item fixed and changes one "
         "thing. Not training data and not certification. Regenerate with `python -m tft_set19.full_board_trials`.", "",
         "Profiles: " + ", ".join(f"`{p}` (`{h[:16]}…`)" for p, h in d["profiles"].items()) + ".", "",
         "**How to read this.**",
         "- *Win rate*: a pair counts only when both builds resolve to win, loss or draw. Assumption-dependent, "
         "timeout and refused results are excluded with their reason, and each seed counts once among the paired "
         f"seeds. For this metric, {d['draw_rule']}. The p-value is a two-sided exact sign test on the eligible pairs "
         "where exactly one build wins.",
         "- *Measured margin*: the trial board's surviving HP minus the opponent's, compared only where both fights "
         "have survivor data from a settled (or timed-out) fight. Margins from disputed fights are the baseline-"
         "assumption run and are reported apart, never used for a conclusion. A refused fight has no margin, "
         "not a zero.",
         f"- *Conclusion per cell*: a win-rate preference (p < {d['significance']}), else a margin-only preference "
         "(a better margin in fights still lost is a *smaller loss*), else identical observed outcomes, else "
         "inconclusive on these seeds.",
         "- *Recommendation*: needs the same direction from both seats under `flex-v2-board`, with no "
         "`flex-v2-board-checked` cell pointing the other way.", ""]
    for k, tr in d["trials"].items():
        L += [f"## {k}: {tr['changed']}", "", f"Base `{tr['base']}`; variant `{tr['variant']}`.", ""]
        for opp in tr["opponents"].values():
            L += [f"### Opponent `{opp['opponent']}`", "",
                  "| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | "
                  "Excluded (reason) | Both win / both loss | Favour variant / base | p |",
                  "|---|---|---|---|---|---|---|---|---:|"]
            f = lambda t: "/".join(str(t[x]) for x in RESULTS)  # noqa: E731
            for p, res in opp["profiles"].items():
                for seat, r in res.items():
                    w = r["win_rate"]
                    ex = "; ".join(f"{n} × {k}" for k, n in w["excluded_reasons"].items()) or "none"
                    L.append(f"| `{p}` | {seat} | {f(r['tally']['base'])} | {f(r['tally']['variant'])} | "
                             f"{w['eligible_pairs']} / {w['paired_seeds']} | {ex} | {w['both_win']} / {w['both_loss']} | "
                             f"{w['favours_variant']} / {w['favours_base']} | {_p(w['sign_test_p'])} |")
            L += ["", "| Profile | Seat | Measured pairs | Mean margin base → variant | Variant higher / lower / tied "
                  "| p | Baseline-assumption pairs (not evidence): mean, higher / lower | Excluded |",
                  "|---|---|---:|---|---|---:|---|---|"]
            for p, res in opp["profiles"].items():
                for seat, r in res.items():
                    m, b = r["margin"]["measured"], r["margin"]["baseline_assumption"]
                    bt = (f"{b['pairs']}: {b['base_mean']} → {b['variant_mean']}, {b['variant_higher']} / "
                          f"{b['base_higher']}") if b["pairs"] else "0"
                    ex = "; ".join(f"{n} × {k}" for k, n in r["margin"]["excluded_reasons"].items()) or "none"
                    mm = f"{m['base_mean']} → {m['variant_mean']}" if m["pairs"] else "n/a"
                    L.append(f"| `{p}` | {seat} | {m['pairs']} | {mm} | {m['variant_higher']} / {m['base_higher']} / "
                             f"{m['tied']} | {_p(m['sign_test_p'])} | {bt} | {ex} |")
            L += ["", "Per cell:"]
            for p, res in opp["profiles"].items():
                for seat, r in res.items():
                    v = r["verdict"]
                    line = f"- `{p}` {seat}: {v['text']}."
                    if v.get("supporting_seeds") is not None:
                        line += f" Supporting seeds ({s0}+): {_seeds(v['supporting_seeds'], s0)}."
                    L.append(line)
            L += ["", f"**Conclusion:** {opp['scope']['text']}."]
            if opp["scope"]["prefer"]:
                L.append(f"By cell: {opp['scope']['cells']}.")
            L.append("")
    c = d["belt_swap_checksum"]
    L += ["## Checksum: both boards' Belts moved at once", "",
          f"Under `{c['profile']}`, with the front anchor's Belts on its 1-star Karthus/Yunara and the back carry's on "
          f"its 1-star Taric/Annie, the anchor formation wins {c['anchor_wins']}/{c['fights']} "
          f"({c['anchor_wins_as_blue']} as blue, {c['anchor_wins_as_red']} as red). This is a joint change, not a "
          "controlled trial.", "", "W/L/D/T/AD/R: win, loss, draw (mutual elimination), timeout, assumption-dependent, "
          "refused, for the trial board, over all paired seeds.", ""]
    return "\n".join(L)


@V.operation
def write(out: Path = FB.OUT) -> list[Path]:
    d = collect()
    p = out / "trials.json"
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    md = out / "trials.md"
    md.write_text(render(d), encoding="utf-8")
    return [p, md]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.full_board_trials", description=__doc__.split("\n")[0])
    ap.parse_args(argv)
    for p in write():
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
