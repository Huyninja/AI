"""Do Gnar's unsourced rock rules change a coaching choice? (experimental; not evidence, labels or training data)

Gnar's Hard Rock leaves two mechanics unsourced for patch 19.1 (``research/combat-19.1/gnar_rock_evidence.json``):
whether the rock can critically strike (``passive.rock_crit``) and how its Attack Speed accumulates and when the next
attack uses it (``passive.rock_attack_speed``). The evidence profiles refuse at his first rock. This module asks the
coaching question instead: on the same own roster (``eight_distinct_gnar``), does the preferred planning choice change
when those rules change?

* **Rules.** ``flex-v2-board-gnar-rules`` plays every fight under 2 x 4 = 8 settings: the rock never crits
  (``never``) or uses the attack's own crit draw (``attack_roll``); its Attack Speed stacks per rock or is granted
  once (``stack``/``single``), applied to the very next attack (``now``) or from the attack after next
  (``after_next``). Movement and event order stay at the board baseline. The baseline setting is ``never`` +
  ``stack_now`` (the ``flex-v2-board-gnar-x`` profile).
* **Choices.** ``gnar_position``: Gnar front (r1c5, as shipped) or back (r4c4); nothing else changes.
  ``gnar_belt``: two Giant's Belts on Taric and Annie, or on Gnar and Annie (one Belt moves from Taric to Gnar).
  Both arms of a choice are legal level-8 boards with eight distinct champion IDs and identical accounting (16 unit
  gold, eight 1-star units). They are not at the two-2-star matched budget of the eight-unit comps.
* **Pairing.** Arms are paired by (opponent, seat, seed) on the 64 published development seeds, against
  ``eight_front_anchor`` and ``eight_back_carry`` from both seats; every arm is replayed under every setting with the
  same seed and boards, and the replays are cross-checked against the engine's own assumption check.
* **Comparable randomness.** The only random elements are each unit's crit stream (keyed by seed, side and hex) and
  the per-fight initiative permutation (keyed by seed); neither depends on the rules or on event order. Every Gnar
  attack, the rock included, consumes exactly one draw under every setting (under ``never`` the rock's draw is read
  and discarded), so a unit's n-th attack sees the same draw in every setting. Moving Gnar's hex
  (``gnar_position``) changes his own stream, as any hex change does; every other unit keeps its stream. Moving a
  Belt changes no stream.

The analysis reuses ``full_board_trials``: per setting, a paired win-rate sign test on the pairs both arms resolve
(``setting_resolved``) and a paired surviving-HP sign test on settled pairs; timeouts and refusals are counted
apart. A setting *prefers* an arm when its win-rate test is significant, or failing that its margin test (alpha
0.05). A recommendation *reverses* when two settings prefer different arms; it *agrees* when every setting gives
the same preference (including none).

``python -m tft_set19.gnar_rules`` writes ``examples/full_board/gnar_rules.json`` and ``gnar_rules.md``.
``python -m tft_set19.gnar_rules seed --choice C --opponent O --seat S --seed N`` replays one seed of one cell under
every setting.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any, Iterable

from . import four_unit_v2 as V
from . import full_board as FB
from . import full_board_trials as T

PROFILE = "flex-v2-board-gnar-rules"
EVIDENCE_PROFILES = (FB.PROFILE, FB.CHECKED)
GNAR = "DA_Gnar19"
SCHEMA = "tft-gnar-rules/v1"
USE = {"evidence": False, "coach_labels": False, "training_data": False,
       "note": "experimental sensitivity analysis under stated assumptions for two unsourced mechanics; no result here "
               "may be used as an evidence-backed coach label, as training data, or to close a milestone"}


def _move(doc: dict[str, Any], champion: str, hex_: tuple[int, int], name: str) -> dict[str, Any]:
    d = copy.deepcopy(doc)
    d["name"] = name
    hits = [u for u in d["units"] if u["champion"] == champion]
    if len(hits) != 1 or any((u["row"], u["col"]) == hex_ for u in d["units"]):
        raise ValueError(f"{name}: cannot move {champion} to {hex_}")
    hits[0]["row"], hits[0]["col"] = hex_
    return d


def choices() -> dict[str, dict[str, Any]]:
    """The planning choices on the Gnar roster: two arms each that differ in one thing."""
    G = FB.load(FB.GNAR_BOARD)
    front = copy.deepcopy(G)
    front["name"] = "gnar front (r1c5)"
    return {
        "gnar_position": {
            "changed": "two hexes only", "question": "Gnar in the front row (as shipped) or the back row?",
            "base": front, "variant": _move(G, GNAR, (4, 4), "gnar back (r4c4)")},
        "gnar_belt": {
            "changed": "Belt holders only",
            "question": "second Belt on Taric (both Belts on the front two) or on Gnar?",
            "base": T.with_belts(G, [("DA_Taric19", 1), ("DA_Annie19", 1)], "Belts on Taric and Annie"),
            "variant": T.with_belts(G, [(GNAR, 1), ("DA_Annie19", 1)], "Belts on Gnar and Annie")},
    }


def check_choice(c: dict[str, Any]) -> dict[str, Any]:
    """Both arms legal under the profile, eight distinct IDs, identical accounting, within the Belt allowance."""
    T._same_except(c["base"], c["variant"], "hexes" if c["changed"] == "two hexes only" else "items")
    acc = {}
    for w in T.ARMS:
        b = c[w]
        V.check_legal(b, PROFILE)
        ids = [u["champion"] for u in b["units"]]
        if len(set(ids)) != len(ids) or len(ids) != b["level"] or b["level"] != FB.BUDGET["level"]:
            raise ValueError(f"{b['name']}: not eight distinct champions at level {FB.BUDGET['level']}")
        acc[w] = FB.budget_of(b)
        if acc[w]["belts"] > FB.BUDGET["belts"]:
            raise ValueError(f"{b['name']}: {acc[w]['belts']} Belts, at most {FB.BUDGET['belts']}")
    if acc["base"] != acc["variant"]:
        raise ValueError(f"{c['base']['name']} and {c['variant']['name']} differ in accounting")
    return acc["base"]


def settings() -> list[dict[str, Any]]:
    return T.settings_of(PROFILE)


def _pref(win: dict[str, Any], mar: dict[str, Any]) -> dict[str, Any]:
    if win["direction"]:
        return {"prefers": win["direction"], "by": "win_rate"}
    if mar["direction"]:
        return {"prefers": mar["direction"], "by": "margin"}
    return {"prefers": None, "by": None}


def _lean(win: dict[str, Any], mar: dict[str, Any]) -> str | None:
    """The observed direction (significant or not): win-rate discordance first, then the margin sign count."""
    for a, b in ((win["favours_variant"], win["favours_base"]), (mar["variant_higher"], mar["base_higher"])):
        if a != b:
            return "variant" if a > b else "base"
    return None


ARM_CLASSES = ("stable", "winner_change", "winner_change_and_incomplete", "incomplete", "unresolved_everywhere")
PAIR_CLASSES = ("robust_variant", "robust_base", "reverses", "reverses_and_incomplete", "tied_in_some_setting",
                "incomplete")


def _arm_changes(rows: list[dict[str, Any]], arm: str, ids: list[str]) -> dict[str, list[int]]:
    """Per seed, whether this arm's result is one result under every setting (``stable``), two or more results
    with every setting resolved (``winner_change``), two or more results among the resolved settings while another
    setting is refused or times out (``winner_change_and_incomplete``: both facts kept visible), resolved under some
    settings only with one result there (``incomplete``), or resolved under none (``unresolved_everywhere``)."""
    out: dict[str, list[int]] = {k: [] for k in ARM_CLASSES}
    for r in rows:
        res = [r[arm + "_settings"][s]["result"] for s in ids]
        resolved = {x for x in res if x in T.RESOLVED}
        complete = all(x in T.RESOLVED for x in res)
        key = ("unresolved_everywhere" if not resolved else
               ("winner_change" if complete else "winner_change_and_incomplete") if len(resolved) > 1 else
               "stable" if complete else "incomplete")
        out[key].append(r["seed"])
    return out


def _pair_classes(rows: list[dict[str, Any]], ids: list[str]) -> dict[str, list[int]]:
    """Per seed, the sign of the paired margin (variant minus base) under each setting where both arms settle.
    Unlike ``full_board_trials.compare_margin``'s ``seeds`` (which files any seed with an unsettled setting as
    ``incomplete`` first), a reversal among the settled settings stays visible: ``reverses_and_incomplete``."""
    out: dict[str, list[int]] = {k: [] for k in PAIR_CLASSES}
    for r in rows:
        signs, unsettled = set(), False
        for s in ids:
            b, v = r["base_settings"][s], r["variant_settings"][s]
            if b["result"] in T.RESOLVED and v["result"] in T.RESOLVED and None not in (b["margin"], v["margin"]):
                signs.add((v["margin"] > b["margin"]) - (v["margin"] < b["margin"]))
            else:
                unsettled = True
        if {1, -1} <= signs:
            key = "reverses_and_incomplete" if unsettled else "reverses"
        elif unsettled:
            key = "incomplete"
        else:
            key = "tied_in_some_setting" if 0 in signs else "robust_variant" if signs == {1} else "robust_base"
        out[key].append(r["seed"])
    return out


def summarize(rows: list[dict[str, Any]], ids: list[str]) -> dict[str, Any]:
    win, mar = T.compare_win_rate(rows), T.compare_margin(rows)
    per: dict[str, Any] = {}
    for s in ids:
        w, m = win["by_setting"][s], mar["by_setting"][s]
        timeouts = sum(any(r[a + "_settings"][s]["result"] == "timeout" for a in T.ARMS) for r in rows)
        refused = sum(any(r[a + "_settings"][s]["result"] == "refused" for a in T.ARMS) for r in rows)
        per[s] = {"paired_seeds": len(rows), "win": {k: w[k] for k in (
                      "eligible_pairs", "unresolved_pairs", "base_wins", "variant_wins", "favours_base",
                      "favours_variant", "sign_test_p", "direction", "discordance", "unresolved_reasons")},
                  "margin": {k: m[k] for k in ("pairs", "base_higher", "variant_higher", "tied", "sign_test_p",
                                               "direction", "mean_difference", "excluded_pairs")},
                  "both_draw": sum(r["base_settings"][s]["result"] == r["variant_settings"][s]["result"] == "draw"
                                   for r in rows),
                  "both_loss": sum(r["base_settings"][s]["result"] == r["variant_settings"][s]["result"] == "loss"
                                   for r in rows),
                  "both_win": sum(r["base_settings"][s]["result"] == r["variant_settings"][s]["result"] == "win"
                                  for r in rows),
                  "timeout_pairs": timeouts, "refused_pairs": refused,
                  "refusals": T._count(r[a + "_settings"][s]["refusal"] for r in rows for a in T.ARMS
                                       if r[a + "_settings"][s].get("refusal")),
                  "arm_fights_with_rock": sum(r[a + "_settings"][s].get("rocks", 0) > 0 for r in rows
                                              for a in T.ARMS if r[a + "_settings"][s]["result"] in T.RESOLVED),
                  "arm_fights_with_rock_crit": sum(r[a + "_settings"][s].get("rock_crits", 0) > 0 for r in rows
                                                   for a in T.ARMS),
                  **_pref(w, m), "lean": _lean(w, m)}
    prefs = {p["prefers"] for p in per.values()}
    leans = {p["lean"] for p in per.values()} - {None}
    status = ("reverses" if {"base", "variant"} <= prefs else
              "agrees" if len(prefs) == 1 else "partial")
    return {"by_setting": per, "recommendation": status,
            "preferred": next(iter(prefs)) if status == "agrees" else None,
            "lean_agrees": len(leans) <= 1, "lean": next(iter(leans)) if len(leans) == 1 else None,
            "seeds": _pair_classes(rows, ids),
            "arm_results": {a: _arm_changes(rows, a, ids) for a in T.ARMS},
            "common_resolved": {k: win[k] for k in ("eligible_pairs", "base_wins", "variant_wins",
                                                     "favours_base", "favours_variant", "sign_test_p")}}


VERIFIED = "verified"
BASELINE_REFUSED = "baseline_refused_alternatives_replayed_here_only"
MISMATCH = "mismatch"


def verify(o: dict[str, Any], seat: str, st: dict[str, dict[str, Any]]) -> str:
    """How far one arm's per-setting replays are cross-checked against the engine's own record (``four_unit_v2.fight``
    with the profile's assumption check). ``verified``: the baseline result and margin and every alternative's outcome
    match. When the engine's baseline run is refused it plays no alternatives, so only the baseline (refused, with the
    same entity and field) can be checked; the alternatives exist only as this module's replays. Anything else is a
    ``mismatch``."""
    if T._settings_verified(o, seat, st):
        return VERIFIED
    u = o.get("unsupported")
    if o["outcome"] == "unsupported" and u and not (o.get("assumption_check") or {}).get("variants") \
            and st[T.BASELINE]["result"] == "refused" and st[T.BASELINE]["refusal"] == f"{u['entity']} {u['field']}":
        return BASELINE_REFUSED
    return MISMATCH


def _evidence_tally(c: dict[str, Any], opp: dict[str, Any], seeds: tuple[int, ...]) -> dict[str, Any]:
    out = {}
    for p in EVIDENCE_PROFILES:
        tally: dict[str, int] = {}
        for w in T.ARMS:
            for seat in ("blue", "red"):
                for sd in seeds:
                    a, b = (c[w], opp) if seat == "blue" else (opp, c[w])
                    o = V.fight(a, b, seed=sd, profile_name=p)
                    k = o["outcome"] if o["outcome"] != "unsupported" else \
                        f"unsupported: {o['unsupported']['entity']} {o['unsupported']['field']}"
                    tally[k] = tally.get(k, 0) + 1
        out[p] = dict(sorted(tally.items()))
    return out


def run_choice(c: dict[str, Any], seeds: tuple[int, ...]) -> dict[str, Any]:
    acc = check_choice(c)
    ids = [s["id"] for s in settings()]
    out: dict[str, Any] = {"changed": c["changed"], "question": c["question"], "base": c["base"]["name"],
                           "variant": c["variant"]["name"], "accounting": acc,
                           "boards": {w: c[w] for w in T.ARMS}, "opponents": {}}
    for opp_name in FB.EIGHT:
        opp = FB.load(opp_name)
        o_out: dict[str, Any] = {"evidence_profiles": _evidence_tally(c, opp, seeds), "seats": {}}
        for seat in ("blue", "red"):
            arms: dict[str, dict[tuple, dict[str, Any]]] = {w: {} for w in T.ARMS}
            ver: dict[tuple[str, int], str] = {}
            for w in T.ARMS:
                for sd in seeds:
                    a, b = (c[w], opp) if seat == "blue" else (opp, c[w])
                    o = V.fight(a, b, seed=sd, profile_name=PROFILE)
                    st = _traced_settings(a, b, sd, seat)
                    arms[w][(opp_name, PROFILE, seat, sd)] = T.arm_row(o, seat, st)
                    ver[(w, sd)] = verify(o, seat, st)
            rows = T.pair_rows(arms)
            for r in rows:
                r["verification"] = {w: ver[(w, r["seed"])] for w in T.ARMS}
            summary = summarize(rows, ids)
            summary["verification"] = T._count(v for r in rows for v in r["verification"].values())
            o_out["seats"][seat] = {"summary": summary, "rows": rows}
        out["opponents"][opp_name] = o_out
    return out


def most_informative(d: dict[str, Any]) -> dict[str, Any] | None:
    """The seed whose per-setting comparison reverses (one arm better under some settings, the other under others)
    with the most distinct per-setting outcomes; failing that, a seed where an arm's winner changes."""
    best = None
    for ck, c in d["choices"].items():
        for ok, o in c["opponents"].items():
            for seat, cell in o["seats"].items():
                rev = set(cell["summary"]["seeds"]["reverses"]) | set(
                    cell["summary"]["seeds"]["reverses_and_incomplete"])
                for r in cell["rows"]:
                    changes = sum(r["seed"] in cell["summary"]["arm_results"][a][k] for a in T.ARMS
                                  for k in ("winner_change", "winner_change_and_incomplete"))
                    if r["seed"] not in rev and not changes:
                        continue
                    distinct = len({(r["base_settings"][s]["result"], r["variant_settings"][s]["result"])
                                    for s in r["base_settings"]})
                    score = (r["seed"] in rev, changes, distinct, -r["seed"])
                    if best is None or score > best[0]:
                        best = (score, {"choice": ck, "opponent": ok, "seat": seat, "seed": r["seed"],
                                        "reverses": r["seed"] in rev, "arms_with_winner_change": changes})
    if best is None:
        return None
    b = best[1]
    b["command"] = (f"python -m tft_set19.gnar_rules seed --choice {b['choice']} --opponent {b['opponent']} "
                    f"--seat {b['seat']} --seed {b['seed']}")
    return b


def totals(d: dict[str, Any]) -> dict[str, Any]:
    cells = [(ck, ok, seat, cell["summary"]) for ck, c in d["choices"].items() for ok, o in c["opponents"].items()
             for seat, cell in o["seats"].items()]
    n_set = len(d["settings"])
    t: dict[str, Any] = {"cells": len(cells), "settings": n_set, "cell_settings": len(cells) * n_set,
                         "recommendation": {k: sum(s["recommendation"] == k for *_x, s in cells)
                                            for k in ("agrees", "partial", "reverses")},
                         "lean_agrees": sum(s["lean_agrees"] for *_x, s in cells)}
    pairs = [p for *_x, s in cells for p in s["by_setting"].values()]
    t["pairs"] = {"paired": sum(p["paired_seeds"] for p in pairs),
                  "win_eligible": sum(p["win"]["eligible_pairs"] for p in pairs),
                  "margin_settled": sum(p["margin"]["pairs"] for p in pairs),
                  "margin_tied": sum(p["margin"]["tied"] for p in pairs),
                  "both_draw": sum(p["both_draw"] for p in pairs),
                  "timeout_pairs": sum(p["timeout_pairs"] for p in pairs),
                  "refused_pairs": sum(p["refused_pairs"] for p in pairs)}
    t["significant_cell_settings"] = sum(p["prefers"] is not None for p in pairs)
    arm_seeds = [(s["arm_results"][a]) for *_x, s in cells for a in T.ARMS]
    t["arm_seeds"] = {k: sum(len(x[k]) for x in arm_seeds) for k in ARM_CLASSES}
    ref: dict[str, int] = {}
    for p in pairs:
        for k, v in p["refusals"].items():
            ref[k] = ref.get(k, 0) + v
    t["refused_arm_fights"] = dict(sorted(ref.items()))
    t["arm_fights"] = 2 * t["pairs"]["paired"]
    t["resolved_arm_fights_with_rock"] = sum(p["arm_fights_with_rock"] for p in pairs)
    t["arm_fights_with_rock_crit"] = sum(p["arm_fights_with_rock_crit"] for p in pairs)
    t["margin_only_both_loss_pairs"] = sum(p["both_loss"] for p in pairs)
    ver: dict[str, int] = {}
    for *_x, s in cells:
        for k, v in s["verification"].items():
            ver[k] = ver.get(k, 0) + v
    t["verification"] = dict(sorted(ver.items()))
    t["pair_seeds"] = {k: sum(len(s["seeds"][k]) for *_x, s in cells) for k in PAIR_CLASSES}
    return t


MARGIN_RULE = ("margin = the trial board's surviving HP minus the opponent's (shields excluded) at the end. On a "
               "loss the trial board has 0 left, so the margin is minus the HP the opponent kept: -3197 is a smaller "
               "loss than -3227 (the opponent kept 30 HP less). 'Variant higher' means the variant won by more or "
               "lost by less")


def _sign(x: float | int | None) -> int:
    return 0 if not x else (x > 0) - (x < 0)


def reading_guide(d: dict[str, Any]) -> dict[str, Any]:
    """The three levels a coach reads, each with its own unit and count, kept apart: a cell's recommendation, a
    cell's observed lean, and one paired seed's per-setting margin direction. Also where the mean of the paired
    differences and the sign count point different ways (a few large differences against many small ones)."""
    t = d["totals"]
    seeds = [{"choice": ck, "opponent": ok, "seat": seat, "seed": sd, "class": k}
             for ck, c in d["choices"].items() for ok, o in c["opponents"].items()
             for seat, cell in o["seats"].items() for k in ("reverses", "reverses_and_incomplete")
             for sd in cell["summary"]["seeds"][k]]
    split = []
    for ck, c in d["choices"].items():
        for ok, o in c["opponents"].items():
            for seat, cell in o["seats"].items():
                for sid, p in cell["summary"]["by_setting"].items():
                    m = p["margin"]
                    count = _sign(m["variant_higher"] - m["base_higher"])
                    if m["pairs"] and _sign(m["mean_difference"]) and count and _sign(m["mean_difference"]) != count:
                        split.append({"choice": ck, "opponent": ok, "seat": seat, "setting": sid,
                                      "mean_difference": m["mean_difference"], "variant_higher": m["variant_higher"],
                                      "base_higher": m["base_higher"], "pairs": m["pairs"]})
    return {
        "aggregate_recommendation_reversals": {
            "count": t["recommendation"]["reverses"], "of": t["cells"], "unit": "cell (choice x opponent x seat)",
            "definition": "two settings each give a significant preference (sign test, alpha 0.05), for different "
                          "arms"},
        "stable_observed_lean": {
            "count": t["lean_agrees"], "of": t["cells"], "unit": "cell",
            "definition": "the observed direction (win-rate discordance, else margin sign count; significant or "
                          "not) is the same under every setting that has one"},
        "per_seed_margin_reversals": {
            "count": len(seeds), "of": t["pairs"]["paired"] // t["settings"], "unit": "paired seed in one cell",
            "definition": "on one seed of one cell the variant-minus-base margin is positive under one setting and "
                          "negative under another (among settings where both arms settle); a single seed, never a "
                          "recommendation", "seeds": seeds},
        "margin_direction": MARGIN_RULE,
        "mean_vs_sign_count": {
            "definition": "mean_difference is the mean of the paired variant-minus-base margins; the sign count is "
                          "how many pairs the variant is higher or lower. The sign test uses the count only",
            "cell_settings_where_they_disagree": len(split), "cases": split},
    }


def worked_seed(d: dict[str, Any]) -> dict[str, Any] | None:
    """The most informative seed replayed: each arm's result and actual margin under every setting."""
    mi = d["most_informative"]
    if not mi:
        return None
    r = replay_seed(mi["choice"], mi["opponent"], mi["seat"], mi["seed"])
    rows = [{"setting": s, "base": {k: r["arms"]["base"]["settings"][s][k] for k in ("result", "margin")},
             "variant": {k: r["arms"]["variant"]["settings"][s][k] for k in ("result", "margin")},
             "better": r["comparison"][s]} for s in r["comparison"]]
    return {**{k: mi[k] for k in ("choice", "opponent", "seat", "seed", "command")},
            "base_board": r["arms"]["base"]["board"], "variant_board": r["arms"]["variant"]["board"],
            "settings": rows}


@V.operation
def collect(seeds: Iterable[int] = FB.SEEDS) -> dict[str, Any]:
    chosen = T.select_seeds(list(seeds))
    st = settings()
    d: dict[str, Any] = {
        "schema": SCHEMA, "use": USE, "profile": PROFILE, "profile_sha256": V.profile(PROFILE)["sha256"],
        "evidence_profiles": {p: V.profile(p)["sha256"] for p in EVIDENCE_PROFILES},
        "evidence_file": "research/combat-19.1/gnar_rock_evidence.json",
        "settings": st, "seeds": list(chosen), "significance": T.SIGNIFICANCE, "draw_rule": T.DRAW_RULE,
        "choices": {k: run_choice(c, chosen) for k, c in choices().items()}}
    d["totals"] = totals(d)
    d["most_informative"] = most_informative(d)
    d["reading_guide"] = reading_guide(d)
    d["worked_seed"] = worked_seed(d)
    return d


@V.operation
def replay_seed(choice: str, opponent: str, seat: str, seed: int) -> dict[str, Any]:
    """One seed of one cell: each arm's result, surviving-HP margin and Gnar's rock count under every setting."""
    c = choices()[choice]
    check_choice(c)
    opp = FB.load(opponent)
    out: dict[str, Any] = {"choice": choice, "opponent": opponent, "seat": seat, "seed": seed,
                           "profile": PROFILE, "use": USE, "arms": {}}
    for w in T.ARMS:
        a, b = (c[w], opp) if seat == "blue" else (opp, c[w])
        out["arms"][w] = {"board": c[w]["name"], "settings": _traced_settings(a, b, seed, seat)}
    out["comparison"] = {s: _better(out["arms"]["base"]["settings"][s], out["arms"]["variant"]["settings"][s])
                         for s in out["arms"]["base"]["settings"]}
    return out


def _better(b: dict[str, Any], v: dict[str, Any]) -> str | None:
    """Which arm did better on this seed under one setting: result first (win > draw > loss), then margin."""
    rank = {"win": 2, "draw": 1, "loss": 0}
    if b["result"] not in rank or v["result"] not in rank:
        return None
    key = lambda x: (rank[x["result"]], x["margin"])  # noqa: E731
    return "tie" if key(b) == key(v) else "variant" if key(v) > key(b) else "base"


@V.operation
def _traced_settings(blue: dict[str, Any], red: dict[str, Any], seed: int, seat: str) -> dict[str, dict[str, Any]]:
    """``full_board_trials.replay_settings`` with each setting's trace read: the trial board's result and margin,
    Gnar's rocks (and how many crit) and the refusal, if any, named as entity and field. Its baseline and every
    alternative are cross-checked against the engine's own assumption check (``arm_row``)."""
    rec, units, rules, flex = V.fight_inputs(PROFILE)
    bb, rb = V.check_legal(blue, PROFILE), V.check_legal(red, PROFILE)
    quests = V.check_quests(None, flex.catalog)
    if V.roster_refusal([("blue", bb), ("red", rb)], rec, units, flex, quests) is not None:
        raise ValueError("roster refused")
    out = {}
    for s in settings():
        alt = T.dataclasses.replace(flex, **{V.ENGINE_FIELDS[p][0]: v for p, v in s["changed"].items()})
        r = V._play(bb, rb, units, rules, alt, seed=seed, trial=0, trace=True, quests=quests)
        rocks = [e for e in r["trace"] if e["kind"] == "attack" and e.get("rock")]
        u = r.get("unsupported")
        out[s["id"]] = {"result": T._side(r, seat), "margin": T.margin(r, seat), "duration": r["duration"],
                        "rocks": len(rocks), "rock_crits": sum(bool(e["crit"]) for e in rocks),
                        "refusal": f"{u['entity']} {u['field']}" if u else None}
    return out


def _f(x: float | None, nd: int = 4) -> str:
    return "n/a" if x is None else f"{x:.{nd}g}"


def render_reading(d: dict[str, Any], lab: dict[str, str]) -> list[str]:
    g = d["reading_guide"]
    a, le, ps = g["aggregate_recommendation_reversals"], g["stable_observed_lean"], g["per_seed_margin_reversals"]
    L = ["## How to read this", "",
         "Three different levels, each counted once in its own unit:", "",
         f"1. **Recommendation (per cell).** A cell is one choice x opponent x seat ({a['of']} cells). It *reverses* "
         f"when {a['definition']}. Reversals: **{a['count']} of {a['of']}**.",
         f"2. **Observed lean (per cell).** {le['definition'][0].upper() + le['definition'][1:]}. Stable in "
         f"**{le['count']} of {le['of']}** cells. A lean is not a recommendation: most leans are not significant.",
         f"3. **Per-seed margin reversal (one paired seed).** {ps['definition'][0].upper() + ps['definition'][1:]}. "
         f"**{ps['count']}** of {ps['of']} paired seeds (identities in `reading_guide.per_seed_margin_reversals`). "
         "A seed reversing does not move a recommendation unless enough seeds move together.", "",
         f"**HP-margin direction.** {g['margin_direction'][0].upper() + g['margin_direction'][1:]}.", "",
         f"**Mean difference vs sign count.** {g['mean_vs_sign_count']['definition']}. They point different ways "
         f"in {g['mean_vs_sign_count']['cell_settings_where_they_disagree']} cell-settings"]
    cases = g["mean_vs_sign_count"]["cases"]
    if cases:
        c = cases[0]
        L[-1] += (f"; e.g. {c['choice']} vs {c['opponent']}, {c['seat']}, {lab.get(c['setting'], c['setting'])}: "
                  f"mean {c['mean_difference']:+.1f} HP but the variant is higher on {c['variant_higher']} and lower "
                  f"on {c['base_higher']} of {c['pairs']} pairs")
    L[-1] += "."
    w = d.get("worked_seed")
    if w:
        L += ["", f"**Worked seed** ({w['choice']} vs {w['opponent']}, {w['seat']}, seed {w['seed']}; base = "
              f"{w['base_board']}, variant = {w['variant_board']}):", "",
              "| Setting | Base result, margin | Variant result, margin | Better on this seed |",
              "|---|---|---|---|"]
        for r in w["settings"]:
            L.append(f"| {lab.get(r['setting'], r['setting'])} | {r['base']['result']}, {_f(r['base']['margin'], 6)} | "
                     f"{r['variant']['result']}, {_f(r['variant']['margin'], 6)} | {r['better'] or 'n/a'} |")
        L += ["", "```sh", w["command"], "```"]
    return L + [""]


def render(d: dict[str, Any]) -> str:
    lab = {s["id"]: s["label"].replace("gnar_rock_", "") for s in d["settings"]}
    t = d["totals"]
    L = ["# Gnar's rock rules vs coaching choices (experimental)", "",
         "**Not evidence.** " + d["use"]["note"] + ". Regenerate with `python -m tft_set19.gnar_rules`.", "",
         f"Rules profile `{d['profile']}` (`{d['profile_sha256'][:12]}…`): {t['settings']} settings of the two "
         "unsourced mechanics, baseline = the rock never crits, its Attack Speed stacks and applies to the next "
         "attack. Sources checked are in `" + d["evidence_file"] + "`; none states either mechanic.", "",
         f"Seeds {d['seeds'][0]}-{d['seeds'][-1]} ({len(d['seeds'])}), both seats, against `eight_front_anchor` and "
         "`eight_back_carry`. Arms are paired by opponent, seat and seed; each setting is tested on the pairs both "
         f"arms settle under it (sign test, alpha {d['significance']}; {d['draw_rule']}).", "",
         *render_reading(d, lab),
         "## Summary", "",
         f"- Cells (choice x opponent x seat): {t['cells']}; cell-settings: {t['cell_settings']}.",
         f"- Recommendation across the {t['settings']} settings: {t['recommendation']['agrees']} agree, "
         f"{t['recommendation']['partial']} partial (significant under some settings only), "
         f"{t['recommendation']['reverses']} reverse.",
         f"- Observed lean (significant or not) is the same under every setting in {t['lean_agrees']} of "
         f"{t['cells']} cells.",
         f"- Significant preferences: {t['significant_cell_settings']} of {t['cell_settings']} cell-settings.",
         f"- Pairs: {t['pairs']['paired']} paired; {t['pairs']['win_eligible']} win-rate eligible; "
         f"{t['pairs']['margin_settled']} settled margins ({t['pairs']['margin_tied']} tied); "
         f"{t['pairs']['both_draw']} both-draw; {t['pairs']['timeout_pairs']} with a timeout; "
         f"{t['pairs']['refused_pairs']} with a refusal.",
         f"- Arm-seeds across settings: {t['arm_seeds']['stable']} one result under all settings, "
         f"{t['arm_seeds']['winner_change']} winner changes with every setting resolved, "
         f"{t['arm_seeds']['winner_change_and_incomplete']} winner changes with another setting unresolved, "
         f"{t['arm_seeds']['incomplete']} incomplete (one result where resolved, unresolved elsewhere), "
         f"{t['arm_seeds']['unresolved_everywhere']} unresolved under every setting.",
         f"- Refused arm-fights (of {t['arm_fights']}), by entity and field: {t['refused_arm_fights']}. Gnar threw a "
         f"rock in {t['resolved_arm_fights_with_rock']} resolved arm-fights; a rock crit in "
         f"{t['arm_fights_with_rock_crit']} arm-fights (only possible under attack_roll).",
         f"- Settled pairs where both arms lose (a preference there can only be a smaller loss): "
         f"{t['margin_only_both_loss_pairs']} of {t['pairs']['margin_settled']}.",
         f"- Pair-seeds by margin direction across settings: {t['pair_seeds']}.",
         f"- Cross-check of the per-setting replays against the engine's own assumption check (arm-seeds): "
         f"{t['verification']}. A baseline the engine refuses plays no alternatives, so for those arm-seeds the "
         "alternatives are this module's replays only.", ""]
    mi = d["most_informative"]
    if mi:
        L += [f"Most informative seed: {mi['choice']} vs {mi['opponent']}, {mi['seat']}, seed {mi['seed']} "
              f"(comparison reverses: {mi['reverses']}; arms with a winner change: {mi['arms_with_winner_change']}).",
              "", "```sh", mi["command"], "```", ""]
    for ck, c in d["choices"].items():
        L += [f"## {ck}: {c['question']}", "",
              f"Base: {c['base']}; variant: {c['variant']}. Accounting (both arms): {c['accounting']}.", ""]
        for ok, o in c["opponents"].items():
            L += [f"### vs `{ok}`", "", "Evidence profiles (both arms, both seats): " +
                  "; ".join(f"`{p}`: {v}" for p, v in o["evidence_profiles"].items()), ""]
            for seat, cell in o["seats"].items():
                s = cell["summary"]
                L += [f"**{seat}**: recommendation {s['recommendation']}"
                      + (f" ({s['preferred'] or 'no preference'})" if s["recommendation"] == "agrees" else "")
                      + f"; lean {'agrees (' + str(s['lean']) + ')' if s['lean_agrees'] else 'differs'}; "
                      f"winner changes: base {len(s['arm_results']['base']['winner_change'])}, variant "
                      f"{len(s['arm_results']['variant']['winner_change'])}; incomplete: base "
                      f"{len(s['arm_results']['base']['incomplete'])}, variant "
                      f"{len(s['arm_results']['variant']['incomplete'])}; unresolved under every setting: base "
                      f"{len(s['arm_results']['base']['unresolved_everywhere'])}, variant "
                      f"{len(s['arm_results']['variant']['unresolved_everywhere'])}; margin reverses on "
                      f"{len(s['seeds']['reverses'])} seeds.", "",
                      "Refusals by setting (arm-fights): " + "; ".join(
                          f"{lab[sid]}: " + (", ".join(f"{k} x{v}" for k, v in p["refusals"].items()) or "none")
                          for sid, p in s["by_setting"].items()) + ".", "",
                      "| Setting | Win pairs | Base/variant wins | Favours b/v | p | Margin pairs (b>, v>, tie) | p "
                      "| Both lose | Draw/timeout/refused | Prefers |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
                for sid, p in s["by_setting"].items():
                    w, m = p["win"], p["margin"]
                    L.append(f"| {lab[sid]} | {w['eligible_pairs']}/{p['paired_seeds']} | {w['base_wins']}/"
                             f"{w['variant_wins']} | {w['favours_base']}/{w['favours_variant']} | "
                             f"{_f(w['sign_test_p'])} | {m['pairs']} ({m['base_higher']}, {m['variant_higher']}, "
                             f"{m['tied']}) | {_f(m['sign_test_p'])} | {p['both_loss']} | {p['both_draw']}/"
                             f"{p['timeout_pairs']}/"
                             f"{p['refused_pairs']} | {p['prefers'] or '—'}"
                             + (f" ({p['by']})" if p["by"] else "") + " |")
                L.append("")
    return "\n".join(L).rstrip() + "\n"


def write(out: Path = FB.OUT, seeds: Iterable[int] = FB.SEEDS) -> list[Path]:
    d = collect(seeds)
    p = out / "gnar_rules.json"
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    md = out / "gnar_rules.md"
    md.write_text(render(d), encoding="utf-8")
    return [p, md]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.gnar_rules", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("seed", help="replay one seed of one cell under every setting")
    s.add_argument("--choice", required=True, choices=sorted(choices()))
    s.add_argument("--opponent", required=True, choices=FB.EIGHT)
    s.add_argument("--seat", required=True, choices=("blue", "red"))
    s.add_argument("--seed", type=int, required=True)
    args = ap.parse_args(argv)
    if args.cmd == "seed":
        print(json.dumps(replay_seed(args.choice, args.opponent, args.seat, args.seed), indent=1, ensure_ascii=False))
        return 0
    for p in write():
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
