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

Every variant is fought on the same seeds from both seats, under ``flex-v2-board`` and ``flex-v2-board-checked``,
against two fixed opponents: the cross board (the published matchup) and the trial's own base board (a near-even
mirror). The seed selection is materialised once, deduplicated, and reused by every arm, seat, profile and the
checksum; an empty selection is an error.

Evidence and analysis are kept apart. ``rows`` hold gameplay records (each arm's result and surviving-HP margin,
and under the checked profile its result and margin under every movement/event-order setting the profile checks).
Everything else is analysis of those rows:

* **Win rate.** Arms are paired by (opponent, rules profile, seat, seed). A pair counts only when both arms resolve
  to win, loss or draw (a draw counts as not a win); assumption-dependent, timeout and refused pairs are excluded
  with their reasons, and each seed counts once.
* **Surviving-HP margin.** Paired variant-minus-base differences at full precision, rounded once for display. A
  refused fight has no margin (not 0); a timeout's HP is labelled apart. Under ``flex-v2-board`` the margin is
  measured at the profile's own (baseline) settings and its sensitivity is unverified. Under
  ``flex-v2-board-checked`` both arms are replayed under every setting the profile checks (movement 1/3 or 0.5
  s/hex, sequential or simultaneous damage, and both together) and compared setting by setting; a margin claim
  holds there only if every setting gives a significant difference in the same direction. Per seed, a direction
  that reverses between settings can support the baseline result but is never called robust.
* **Conclusion per cell:** a win-rate preference, a margin-only preference (a *smaller loss* only when both arms
  lose on the supporting pairs, a *larger win* only when both win; loss-to-win flips are counted apart), a
  baseline-only margin difference that alternative rules do not sustain, identical outcomes on a stated number of
  eligible pairs, inconclusive, or no conclusion when no pair is eligible.

``belt_swap_checksum`` moves both boards' Belts at once (a joint change, reported as an independent check, not a
trial). Development results only: not training data and not certification.

``python -m tft_set19.full_board_trials`` writes ``examples/full_board/trials.json`` and ``trials.md``.
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import math
from pathlib import Path
from typing import Any, Iterable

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
    zero. A mutual elimination has survivor data (nobody) and a measured margin of 0. Survivor HP is recorded to
    0.01; the sum is rounded to 0.01 only to remove float noise."""
    if o.get("survivors") is None:
        return None
    hp = {"blue": 0.0, "red": 0.0}
    for u in o["survivors"]:
        hp[u["unit"].split(":", 1)[0]] += u["hp"]
    other = "red" if seat == "blue" else "blue"
    return round(hp[seat] - hp[other], 2)


def sign_test(plus: int, minus: int) -> float:
    """Two-sided exact binomial p-value for ``plus`` vs ``minus`` non-tied pairs at 1/2, at full precision."""
    n, k = plus + minus, min(plus, minus)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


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
BASELINE = "baseline"


# --- seeds -----------------------------------------------------------------------------------------------------

def select_seeds(seeds: Iterable[int]) -> tuple[int, ...]:
    """Materialise a seed selection once (any iterable, including a one-shot generator), keeping the first
    occurrence of each seed so that every seed counts once. An empty selection is an error, not a silent default."""
    out: list[int] = []
    for sd in seeds:
        if isinstance(sd, bool) or not isinstance(sd, int):
            raise ValueError(f"seed {sd!r} is not an integer")
        if sd not in out:
            out.append(sd)
    if not out:
        raise ValueError("no seeds selected: pass at least one integer seed")
    return tuple(out)


def describe_seeds(seeds: tuple[int, ...]) -> str:
    """'950000-950063 (64 seeds)', '42 (1 seed)' or '3, 9, 5 (3 seeds)'."""
    n = len(seeds)
    unit = "seed" if n == 1 else "seeds"
    if n > 2 and list(seeds) == list(range(seeds[0], seeds[0] + n)):
        return f"{seeds[0]}-{seeds[-1]} ({n} {unit})"
    return f"{', '.join(map(str, seeds))} ({n} {unit})"


# --- gameplay records ------------------------------------------------------------------------------------------

def setting_id(changed: dict[str, Any]) -> str:
    """A setting's identity: its exact engine field/value combination (``repr`` of each value, so 0.50001 and
    0.50002 stay apart), or ``baseline`` for the profile's own values. Display rounding is only for labels."""
    if not changed:
        return BASELINE
    return " + ".join(f"{V.ENGINE_FIELDS[p][0]}={v!r}" if isinstance(v, float) else f"{V.ENGINE_FIELDS[p][0]}={v}"
                      for p, v in changed.items())


def _short_label(changed: dict[str, Any]) -> str:
    if not changed:
        return BASELINE
    return " + ".join(f"{V.ENGINE_FIELDS[p][0]}={v:.4g}" if isinstance(v, float) else f"{V.ENGINE_FIELDS[p][0]}={v}"
                      for p, v in changed.items())


def settings_of(profile_name: str) -> list[dict[str, Any]]:
    """The settings a profile's ``assumption_check`` replays: the baseline run (always played, whether or not the
    listed values include the profile's own) and every alternative the engine plays, enumerated by
    ``four_unit_v2.assumption_settings`` and ordered baseline first, then by how many fields change. Each has an
    exact ``id`` and a display ``label`` (four significant figures, or the id when rounding would merge two)."""
    rec, _u, _r, flex = V.fight_inputs(profile_name)
    paths, _current, alternatives = V.assumption_settings(rec, flex)
    if not paths:
        return []
    out = [{"id": BASELINE, "changed": {}}] + [{"id": setting_id(c), "changed": c} for c in alternatives]
    out.sort(key=lambda s: (s["id"] != BASELINE, len(s["changed"])))
    short = [_short_label(s["changed"]) for s in out]
    for s, lab in zip(out, short):
        s["label"] = lab if short.count(lab) == 1 else s["id"]
    if len({s["id"] for s in out}) != len(out):
        raise ValueError(f"{profile_name}: two checked settings share an identity")
    return out


@V.operation
def replay_settings(blue: dict[str, Any], red: dict[str, Any], *, seed: int, profile_name: str,
                    seat: str) -> dict[str, dict[str, Any]]:
    """The trial board's result and margin under every setting the profile's ``assumption_check`` lists, from the
    same boards, seed and engine inputs as ``four_unit_v2.fight`` (which keeps only each alternative's winner)."""
    rec, units, rules, flex = V.fight_inputs(profile_name)
    bb, rb = V.check_legal(blue, profile_name), V.check_legal(red, profile_name)
    quests = V.check_quests(None, flex.catalog)
    refusal = V.roster_refusal([("blue", bb), ("red", rb)], rec, units, flex, quests)
    out = {}
    for s in settings_of(profile_name):
        if refusal is not None:
            r = {"outcome": "unsupported", "survivors": None}
        else:
            alt = dataclasses.replace(flex, **{V.ENGINE_FIELDS[p][0]: v for p, v in s["changed"].items()})
            r = V._play(bb, rb, units, rules, alt, seed=seed, trial=0, trace=False, quests=quests)
        out[s["id"]] = {"result": _side(r, seat), "margin": margin(r, seat)}
    return out


def _settings_verified(o: dict[str, Any], seat: str, settings: dict[str, dict[str, Any]]) -> bool:
    """The replayed settings reproduce the engine's own record: the baseline run's result and margin, and every
    alternative's outcome in ``assumption_check``."""
    base = settings.get(BASELINE)
    profile_result = _side({"outcome": o["profile_outcome"] or o["outcome"]}, seat)
    if base is None or base["result"] != profile_result or base["margin"] != margin(o, seat):
        return False
    listed = (o.get("assumption_check") or {}).get("variants", ())
    variants = {setting_id(v["changed"]): _side(v, seat) for v in listed}
    return len(variants) == len(listed) and BASELINE not in variants and \
        all(settings.get(k, {}).get("result") == v for k, v in variants.items()) and \
        set(variants) | {BASELINE} == set(settings)


def arm_row(o: dict[str, Any], seat: str, settings: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """One arm's gameplay record for one seed: result, margin, the margin's basis, the baseline result of a disputed
    fight and, under a checked profile, the result and margin under each checked setting."""
    r: dict[str, Any] = {"result": _side(o, seat), "margin": margin(o, seat)}
    if r["margin"] is None:
        r["margin_basis"] = "missing"
    elif r["result"] == "assumption_dependent":
        # The rules profile's own run under the baseline assumptions; the checked variants disagree on the outcome.
        r["margin_basis"] = "baseline_assumption"
    elif r["result"] == "timeout":
        r["margin_basis"] = "timeout"           # HP measured when the time limit ended the fight
    else:
        r["margin_basis"] = "measured"
    if o["outcome"] == "assumption_dependent":
        r["profile_result"] = _side({"outcome": o["profile_outcome"]}, seat)
    if settings is not None:
        r["settings"] = settings
        r["settings_verified"] = _settings_verified(o, seat, settings)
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
            if "settings" in a:
                r[w + "_settings"] = a["settings"]
        if any("settings" in arms[w][key] for w in ARMS):
            r["settings_verified"] = all(arms[w][key].get("settings_verified") for w in ARMS)
        rows.append(r)
    return rows


# --- analysis --------------------------------------------------------------------------------------------------

def _check_cell(rows: list[dict[str, Any]]) -> None:
    cells = {(r["opponent"], r["profile"], r["seat"]) for r in rows}
    seeds = [r["seed"] for r in rows]
    if len(cells) > 1 or len(set(seeds)) != len(seeds):
        raise ValueError("a comparison needs one row per seed for one opponent, rules profile and seat")


def _won(x: str) -> bool:
    return x == "win"


def _eligible(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if r["base"] in RESOLVED and r["variant"] in RESOLVED]


# Discordant win-rate pairs named by the observed results, base result first: ``draw_to_win`` is a pair where the base
# drew and the variant won. A draw counts as not a win for the statistic, but the narration keeps the starting result.
DISCORDANT = {("loss", "win"): "loss_to_win", ("draw", "win"): "draw_to_win",
              ("win", "loss"): "win_to_loss", ("win", "draw"): "win_to_draw"}
COHORT_COMMON = ("common_resolved: both builds resolve under the profile record; under a checked profile that "
                 "means the same result under every checked setting")
COHORT_SETTING = "setting_resolved: both builds resolve (win, loss or draw) when replayed under this setting"


def _discordance(pairs: list[tuple[str, str]]) -> dict[str, int]:
    return {name: sum(p == k for p in pairs) for k, name in DISCORDANT.items()}


def _win_group(pairs: list[tuple[int, str, str]], paired: int) -> dict[str, Any]:
    """Sign test on (seed, base result, variant result) pairs that are all resolved."""
    fav_v = [sd for sd, b, v in pairs if _won(v) and not _won(b)]
    fav_b = [sd for sd, b, v in pairs if _won(b) and not _won(v)]
    p = sign_test(len(fav_v), len(fav_b)) if pairs else None
    return {"cohort": COHORT_SETTING, "paired_seeds": paired, "eligible_pairs": len(pairs),
            "unresolved_pairs": paired - len(pairs),
            "base_wins": sum(_won(b) for _s, b, _v in pairs), "variant_wins": sum(_won(v) for _s, _b, v in pairs),
            "favours_variant": len(fav_v), "favours_base": len(fav_b),
            "discordance": _discordance([(b, v) for _s, b, v in pairs]),
            "sign_test_p": p,
            "direction": None if p is None or p >= SIGNIFICANCE else
            "variant" if len(fav_v) > len(fav_b) else "base",
            "seeds_favouring_variant": fav_v, "seeds_favouring_base": fav_b}


def compare_win_rate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Paired win-rate comparison on one (opponent, profile, seat) cell. A pair is eligible only when both arms
    resolve to win, loss or draw; every other pair is excluded with its reason and still counts once in
    ``paired_seeds``. The exact sign test runs on the eligible discordant pairs (exactly one arm wins).

    The headline uses the ``common_resolved`` cohort (the profile record; under a checked profile a pair is in it
    only if both builds keep one result across every setting). ``by_setting`` (checked profiles) recomputes the
    test per setting on every pair both builds resolve under that setting, so its denominators differ by setting."""
    _check_cell(rows)
    elig = _eligible(rows)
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
    by = None
    if rows and all("base_settings" in r and "variant_settings" in r for r in rows):
        by = {}
        for sid in rows[0]["base_settings"]:
            res = [(r["seed"], r["base_settings"][sid]["result"], r["variant_settings"][sid]["result"]) for r in rows]
            by[sid] = _win_group([x for x in res if x[1] in RESOLVED and x[2] in RESOLVED], len(rows))
            by[sid]["unresolved_reasons"] = _count(f"base {b}, variant {v}" for _s, b, v in res
                                                   if not (b in RESOLVED and v in RESOLVED))
    return {
        "metric": "win rate", "draw_rule": DRAW_RULE, "cohort": COHORT_COMMON,
        "paired_seeds": len(rows), "eligible_pairs": len(elig), "excluded_pairs": len(excluded),
        "excluded_reasons": dict(sorted(reasons.items())),
        "base_wins": sum(_won(r["base"]) for r in elig), "variant_wins": sum(_won(r["variant"]) for r in elig),
        "base_draws": sum(r["base"] == "draw" for r in elig), "variant_draws": sum(r["variant"] == "draw" for r in elig),
        "both_win": sum(_won(r["base"]) and _won(r["variant"]) for r in elig),
        "both_loss": sum(r["base"] == r["variant"] == "loss" for r in elig),
        "neither_win_with_draw": sum(not _won(r["base"]) and not _won(r["variant"]) and "draw" in (r["base"], r["variant"])
                                     for r in elig),
        "identical_eligible": sum(r["base"] == r["variant"] for r in elig),
        "favours_variant": len(fav_v), "favours_base": len(fav_b),
        "discordance": _discordance([(r["base"], r["variant"]) for r in elig]),
        "sign_test_p": sign_test(len(fav_v), len(fav_b)) if elig else None,
        "seeds_favouring_variant": fav_v, "seeds_favouring_base": fav_b, "by_setting": by,
        "excluded_under_baseline_assumptions": {
            "note": "not evidence: excluded pairs re-read with each disputed fight's baseline-assumption result",
            "pairs": len(sens),
            "favours_variant": sum(_won(base_view(r, "variant")) and not _won(base_view(r, "base")) for r in sens),
            "favours_base": sum(_won(base_view(r, "base")) and not _won(base_view(r, "variant")) for r in sens)},
    }


def _margin_group(pairs: list[tuple[int, float, float]]) -> dict[str, Any]:
    """Paired (seed, base margin, variant margin) values: counts, exact sign test and means at full precision.
    ``mean_difference`` is the mean of the paired variant-minus-base differences, not a difference of means."""
    hi = [sd for sd, b, v in pairs if v > b]
    lo = [sd for sd, b, v in pairs if v < b]
    n = len(pairs)
    return {"pairs": n, "variant_higher": len(hi), "base_higher": len(lo), "tied": n - len(hi) - len(lo),
            "sign_test_p": sign_test(len(hi), len(lo)) if n else None,
            "direction": None if not n or sign_test(len(hi), len(lo)) >= SIGNIFICANCE else
            "variant" if len(hi) > len(lo) else "base",
            "base_mean": math.fsum(b for _s, b, _v in pairs) / n if n else None,
            "variant_mean": math.fsum(v for _s, _b, v in pairs) / n if n else None,
            "mean_difference": math.fsum(v - b for _s, b, v in pairs) / n if n else None,
            "seeds_variant_higher": hi, "seeds_base_higher": lo,
            "seeds_tied": [sd for sd, b, v in pairs if v == b]}


def _pairs(rows, pred) -> list[tuple[int, float, float]]:
    return [(r["seed"], r["base_margin"], r["variant_margin"]) for r in rows if pred(r)]


def compare_margin(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Paired surviving-HP comparison on one cell.

    ``baseline``: margins from the rules profile's own run. ``resolved`` pairs have both arms settled (win, loss or
    draw); ``timeout`` pairs hold HP measured when the time limit ended a fight; ``disputed`` pairs have an arm whose
    outcome the checked settings change (its margin is the baseline run). Pairs with a missing margin are excluded.

    ``by_setting`` (checked profiles only): the pairs whose two builds both settle (win, loss or draw) under a
    setting, compared under that setting. HP measured when a time limit ended either fight never enters it; it is
    kept per setting in ``by_setting_timeout``, and refused replays are counted in ``excluded_pairs``. ``seeds``
    classifies each seed by its direction across all settings (``incomplete`` when any setting has an unsettled
    arm), and ``robust_direction`` is set only when every setting gives a significant settled-fight difference the
    same way."""
    _check_cell(rows)
    reasons: dict[str, int] = {}
    for r in rows:
        missing = [w for w in ARMS if r[w + "_margin_basis"] == "missing"]
        if missing:
            k = "; ".join(f"{w} has no survivor data ({r[w]})" for w in missing)
            reasons[k] = reasons.get(k, 0) + 1
    present = lambda r: all(r[w + "_margin_basis"] != "missing" for w in ARMS)  # noqa: E731
    bases = lambda r: {r[w + "_margin_basis"] for w in ARMS}  # noqa: E731
    out: dict[str, Any] = {
        "metric": "surviving-HP margin (trial board minus opponent, shields excluded)",
        "paired_seeds": len(rows),
        "baseline": {
            "resolved": _margin_group(_pairs(rows, lambda r: present(r) and bases(r) == {"measured"})),
            "timeout": _margin_group(_pairs(rows, lambda r: present(r) and "timeout" in bases(r)
                                            and "baseline_assumption" not in bases(r))),
            "disputed": _margin_group(_pairs(rows, lambda r: present(r) and "baseline_assumption" in bases(r)))},
        "excluded_pairs": sum(reasons.values()), "excluded_reasons": dict(sorted(reasons.items())),
        "by_setting": None, "by_setting_timeout": None, "seeds": None, "robust_direction": None,
        "sensitivity": "unverified: this rules profile does not replay alternative settings"}
    if not rows or not all("base_settings" in r and "variant_settings" in r for r in rows):
        return out
    labels = list(rows[0]["base_settings"])
    by: dict[str, Any] = {}
    by_to: dict[str, Any] = {}

    def settled(r, lab):
        return all(r[w + "_settings"][lab]["result"] in RESOLVED for w in ARMS)

    def measured(r, lab):
        return all(r[w + "_settings"][lab]["margin"] is not None for w in ARMS)

    for lab in labels:
        ok = [r for r in rows if settled(r, lab) and measured(r, lab)]
        to = [r for r in rows if measured(r, lab) and not settled(r, lab)
              and "timeout" in {r[w + "_settings"][lab]["result"] for w in ARMS}]
        g = _margin_group([(r["seed"], r["base_settings"][lab]["margin"], r["variant_settings"][lab]["margin"])
                           for r in ok])
        g["excluded_pairs"] = len(rows) - len(ok)
        g["excluded_reasons"] = _count(
            f"{r['base_settings'][lab]['result']}/{r['variant_settings'][lab]['result']}" for r in rows if r not in ok)
        g["outcome_pairs"] = _count(f"{r['base_settings'][lab]['result']}/{r['variant_settings'][lab]['result']}"
                                    for r in ok)
        by[lab] = g
        t = _margin_group([(r["seed"], r["base_settings"][lab]["margin"], r["variant_settings"][lab]["margin"])
                           for r in to])
        t["note"] = "HP when a time limit ended at least one of the two fights; not used for any conclusion"
        by_to[lab] = t
    seeds = {"robust_variant": [], "robust_base": [], "reverses": [], "tied_in_some_setting": [], "incomplete": []}
    for r in rows:
        signs = set()
        for lab in labels:
            b, v = r["base_settings"][lab]["margin"], r["variant_settings"][lab]["margin"]
            signs.add(None if not (settled(r, lab) and measured(r, lab)) else (v > b) - (v < b))
        key = ("incomplete" if None in signs else "reverses" if {1, -1} <= signs else
               "tied_in_some_setting" if 0 in signs else "robust_variant" if signs == {1} else "robust_base")
        seeds[key].append(r["seed"])
    dirs = {g["direction"] for g in by.values()}
    verified = all(r.get("settings_verified") for r in rows)
    out.update({"by_setting": by, "by_setting_timeout": by_to, "seeds": seeds, "settings_verified": verified,
                "robust_direction": dirs.pop() if len(dirs) == 1 and None not in dirs and verified else None,
                "sensitivity": "checked: both arms replayed under every listed setting and cross-checked against "
                               "the engine's assumption check" if verified else
                               "unverified: a replayed setting did not reproduce the engine's own record"})
    return out


def _count(items: Iterable[str]) -> dict[str, int]:
    c: dict[str, int] = {}
    for k in items:
        c[k] = c.get(k, 0) + 1
    return dict(sorted(c.items()))


def _outcome_classes(rows: list[dict[str, Any]], seeds: list[int], better: str, labels: list[str] | None) -> dict[str, int]:
    """Classify the pairs behind a margin claim by both arms' results (under every setting when ``labels`` is given),
    named *other arm's result*_to_*preferred arm's result*: smaller_loss (both lose), larger_win (both win),
    both_draw, loss_to_win, draw_to_win, loss_to_draw (the preferred arm does better), win_to_loss, win_to_draw,
    draw_to_loss (the preferred arm does worse despite the higher margin), varies_by_setting, other (timeouts,
    disputed or refused results)."""
    worse = "base" if better == "variant" else "variant"
    names = {("loss", "loss"): "smaller_loss", ("win", "win"): "larger_win", ("draw", "draw"): "both_draw",
             ("win", "loss"): "loss_to_win", ("win", "draw"): "draw_to_win", ("draw", "loss"): "loss_to_draw",
             ("loss", "win"): "win_to_loss", ("draw", "win"): "win_to_draw", ("loss", "draw"): "draw_to_loss"}
    want = set(seeds)
    out = {k: 0 for k in ["smaller_loss", "larger_win", "both_draw", "loss_to_win", "draw_to_win", "loss_to_draw",
                          "win_to_loss", "win_to_draw", "draw_to_loss", "varies_by_setting", "other"]}
    for r in rows:
        if r["seed"] not in want:
            continue
        if labels:
            pairs = {(r[better + "_settings"][lab]["result"], r[worse + "_settings"][lab]["result"]) for lab in labels}
        else:
            pairs = {(r[better], r[worse])}
        if len(pairs) > 1:
            out["varies_by_setting"] += 1
            continue
        out[names.get(pairs.pop(), "other")] += 1
    return out


def _kind(classes: dict[str, int]) -> str:
    n = sum(classes.values())
    if n and classes["smaller_loss"] == n:
        return "smaller loss"
    if n and classes["larger_win"] == n:
        return "larger win"
    parts = [f"{v} {k.replace('_', ' ')}" for k, v in classes.items() if v]
    return "higher surviving-HP margin (" + (", ".join(parts) or "no pairs") + ")"


def cell_verdict(rows: list[dict[str, Any]], win: dict[str, Any], mar: dict[str, Any]) -> dict[str, Any]:
    """One of:

    * ``no_pairs`` / ``no_eligible_pairs``: no outcome conclusion (empty input, or every pair refused, disputed or
      timed out);
    * ``win_rate``: a supported win-rate preference on the eligible pairs;
    * ``margin``: a preference supported only by surviving-HP margin; under a profile without alternative settings
      the baseline margin decides and its sensitivity is unverified, under a checked profile every setting must agree;
    * ``margin_not_robust``: the baseline margin is significant but some checked setting is not (no direction);
    * ``identical_outcomes``: every eligible pair gives both arms the same result (the denominator is stated);
    * ``inconclusive``: observed differences that the sign tests do not separate."""
    v: dict[str, Any] = {"direction": None, "eligible_pairs": win["eligible_pairs"], "paired_seeds": len(rows),
                         "identical_outcomes": bool(win["eligible_pairs"])
                         and win["identical_eligible"] == win["eligible_pairs"]}
    checked = mar["by_setting"] is not None
    if checked:
        v["settings_significant"] = {k: g["direction"] for k, g in mar["by_setting"].items() if g["direction"]}
    if win.get("by_setting"):
        # Per-setting win rates on that setting's own resolved pairs: reported, never a conclusion on their own.
        v["win_settings_significant"] = {k: g["direction"] for k, g in win["by_setting"].items() if g["direction"]}
    if not rows:
        v["category"] = "no_pairs"
        return v
    if not win["eligible_pairs"]:
        v["category"] = "no_eligible_pairs"
        return v
    if win["sign_test_p"] < SIGNIFICANCE:
        v.update(category="win_rate", direction="variant" if win["favours_variant"] > win["favours_base"] else "base")
        v["supporting_seeds"] = win["seeds_favouring_" + v["direction"]]
        return v
    labels = list(mar["by_setting"]) if checked else None
    if checked:
        claim = mar["robust_direction"]
        base_dir = mar["by_setting"][BASELINE]["direction"]
    else:
        claim = base_dir = mar["baseline"]["resolved"]["direction"]
    if claim:
        v.update(category="margin", direction=claim)
        if checked:
            v["supporting_seeds"] = mar["seeds"]["robust_" + claim]
            v["reversing_seeds"] = mar["seeds"]["reverses"]
        else:
            g = mar["baseline"]["resolved"]
            v["supporting_seeds"] = g["seeds_variant_higher" if claim == "variant" else "seeds_base_higher"]
        v["outcome_classes"] = _outcome_classes(rows, v["supporting_seeds"], claim, labels)
        v["kind"] = _kind(v["outcome_classes"])
        v["sensitivity"] = mar["sensitivity"]
        return v
    if checked and base_dir:
        v.update(category="margin_not_robust", baseline_direction=base_dir,
                 settings_not_significant=[k for k, g in mar["by_setting"].items() if g["direction"] != base_dir],
                 reversing_seeds=mar["seeds"]["reverses"])
        return v
    v["category"] = "identical_outcomes" if v["identical_outcomes"] else "inconclusive"
    return v


def _p(x: float | None) -> str:
    """Concise display of a full-precision p-value (four significant figures)."""
    if x is None:
        return "n/a"
    return f"{x:.4g}" if x >= 1e-4 else f"{x:.3g}"


def _pe(x: float | None) -> str:
    return f"p = {_p(x)}"


def _hp(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1f}"


def _disc_text(win: dict[str, Any], side: str) -> str:
    keys = ("loss_to_win", "draw_to_win") if side == "variant" else ("win_to_loss", "win_to_draw")
    parts = [f"{win['discordance'][k]} {k.replace('_to_', '→')}" for k in keys if win["discordance"][k]]
    return f" ({', '.join(parts)})" if parts else ""


def _wr_text(win: dict[str, Any]) -> str:
    n = win["paired_seeds"]
    if not win["eligible_pairs"]:
        return f"no eligible pairs for the win rate (all {n} excluded)"
    cohort = ("resolved the same way for both builds under every checked setting" if win.get("by_setting") is not None
              else "resolved for both builds")
    return (f"wins {win['base_wins']} → {win['variant_wins']} ({win['eligible_pairs']} of {n} pairs {cohort}; "
            f"favour variant {win['favours_variant']}{_disc_text(win, 'variant')}, favour base "
            f"{win['favours_base']}{_disc_text(win, 'base')}, {_pe(win['sign_test_p'])}; base→variant results)")


def _timeout_text(mar: dict[str, Any], labels: dict[str, str]) -> str:
    """Timed-out HP, reported apart and never used for a conclusion."""
    groups = [("profile run", mar["baseline"]["timeout"])]
    groups += [(labels.get(k, k), g) for k, g in (mar.get("by_setting_timeout") or {}).items()]
    parts = [f"{lab} {g['pairs']} pairs (variant higher {g['variant_higher']}, lower {g['base_higher']}, tied "
             f"{g['tied']})" for lab, g in groups if g["pairs"]]
    return "; timed-out HP kept apart, not used: " + ", ".join(parts) if parts else ""


def _mg_text(g: dict[str, Any], what: str) -> str:
    if not g["pairs"]:
        return f"no {what} pairs"
    return (f"{what} margin {_hp(g['base_mean'])} → {_hp(g['variant_mean'])}, mean difference "
            f"{_hp(g['mean_difference'])} on {g['pairs']} pairs (variant higher {g['variant_higher']}, lower "
            f"{g['base_higher']}, tied {g['tied']}, {_pe(g['sign_test_p'])})")


def _cell_text(v: dict[str, Any], win: dict[str, Any], mar: dict[str, Any], names: dict[str, str],
               labels: dict[str, str] | None = None) -> str:
    text = _cell_core(v, win, mar, names, labels or {})
    if v["category"] in ("no_pairs", "no_eligible_pairs"):
        return text
    wonly = v.get("win_settings_significant") or {}
    if wonly and v["category"] != "win_rate":
        text += "; win rate significant only under " + ", ".join(
            f"{(labels or {}).get(k, k)} ({names[d]}: {win['by_setting'][k]['favours_variant']}/"
            f"{win['by_setting'][k]['favours_base']} on {win['by_setting'][k]['eligible_pairs']} pairs resolved under "
            f"that setting, {_pe(win['by_setting'][k]['sign_test_p'])})" for k, d in wonly.items())
    return text + _timeout_text(mar, labels or {})


def _cell_core(v: dict[str, Any], win: dict[str, Any], mar: dict[str, Any], names: dict[str, str],
               labels: dict[str, str]) -> str:
    n, c = win["paired_seeds"], v["category"]
    lab = lambda k: labels.get(k, k)  # noqa: E731
    checked = mar["by_setting"] is not None
    base_g = mar["by_setting"][BASELINE] if checked else mar["baseline"]["resolved"]
    mt = _mg_text(base_g, "baseline")
    if c == "no_pairs":
        return "no conclusion: no paired seeds"
    if c == "no_eligible_pairs":
        return f"no outcome conclusion: {_wr_text(win)} ({'; '.join(f'{k}: {m}' for k, m in win['excluded_reasons'].items())})"
    wr = _wr_text(win)
    if c == "win_rate":
        return f"win-rate preference for {names[v['direction']]}: {wr}"
    same = (f"identical outcomes on all {v['eligible_pairs']} eligible pairs of {n}; " if v["identical_outcomes"] else "")
    if c == "margin":
        if checked:
            per = "; ".join(f"{lab(k)}: {g['variant_higher']}/{g['base_higher']}/{g['tied']}, {_pe(g['sign_test_p'])}"
                            for k, g in mar["by_setting"].items())
            basis = (f"significant the same way under every checked setting (variant higher/lower/tied: {per}); "
                     f"{len(v['supporting_seeds'])} seeds favour it in every setting, "
                     f"{len(v['reversing_seeds'])} reverse between settings")
        else:
            basis = f"{mt}; sensitivity to movement and event order not checked under this profile"
        return f"{same}{v['kind']} with {names[v['direction']]} (margin only): {basis}; win rate not separated: {wr}"
    if c == "margin_not_robust":
        bad = ", ".join(map(lab, v["settings_not_significant"]))
        return (f"{same}baseline margin favours {names[v['baseline_direction']]} ({mt}), but not under {bad}; "
                f"{len(v['reversing_seeds'])} seeds reverse between settings; no margin conclusion; win rate: {wr}")
    only = ""
    if v.get("settings_significant"):
        only = "; margin significant only under " + ", ".join(
            f"{lab(k)} ({names[d2]} higher on settled pairs: {mar['by_setting'][k]['variant_higher']}/"
            f"{mar['by_setting'][k]['base_higher']}, {_pe(mar['by_setting'][k]['sign_test_p'])})"
            for k, d2 in v["settings_significant"].items()) + ", so no margin conclusion"
    if c == "identical_outcomes":
        return (f"identical outcomes on all {v['eligible_pairs']} eligible pairs of {n}; margins not separated at "
                f"baseline: {mt}{only}")
    return f"inconclusive on these {n} seeds: {wr}; {mt}{only}"


def _label(v: dict[str, Any]) -> str:
    c = v["category"]
    side = f"{v['direction']} " if v["direction"] else ""
    what = {"win_rate": "win rate", "margin": f"{v.get('kind', '')}, margin only",
            "margin_not_robust": f"baseline margin favours {v.get('baseline_direction')}, not robust",
            "identical_outcomes": f"identical outcomes ({v['eligible_pairs']} eligible)",
            "no_eligible_pairs": "no eligible pairs", "no_pairs": "no pairs", "inconclusive": "inconclusive"}[c]
    return side + what


def setting_specific(opp: dict[str, Any], names: dict[str, str], labels: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Significant results that hold under some checked settings only (settled-fight margins, or win rates on the
    pairs resolved under that setting), one item per cell, metric and direction, with the baseline figures beside
    them. Reported with the conclusion; never a recommendation."""
    out = []
    for p, res in opp["profiles"].items():
        for seat, r in res.items():
            v = r["verdict"]
            for metric, key, groups, hi, lo, n in (
                    ("margin", "settings_significant", r["margin"].get("by_setting"), "variant_higher",
                     "base_higher", "pairs"),
                    ("win rate", "win_settings_significant", r["win_rate"].get("by_setting"), "favours_variant",
                     "favours_base", "eligible_pairs")):
                sig = v.get(key) or {}
                for d in sorted(set(sig.values())):
                    def fig(g):
                        return {"variant": g[hi], "base": g[lo], "pairs": g[n], "sign_test_p": g["sign_test_p"]}
                    every = all(sig.get(sid) == d for sid in groups)
                    if every and v["direction"] == d:
                        continue        # the cell's own conclusion already states it
                    out.append({"profile": p, "seat": seat, "metric": metric, "direction": d, "prefers": names[d],
                                "settings": {sid: fig(groups[sid]) for sid, dd in sig.items() if dd == d},
                                "not_significant": {sid: fig(groups[sid]) for sid in groups if sig.get(sid) != d}})
    return out


def _specific_text(items: list[dict[str, Any]], labels: dict[str, str] | None = None) -> str:
    lb = labels or {}

    def f(x):
        return f"{x['variant']}/{x['base']} of {x['pairs']}, {_pe(x['sign_test_p'])}"
    parts = []
    for x in items:
        unit = "settled pairs" if x["metric"] == "margin" else "pairs resolved under that setting"
        under = " and ".join(f"{lb.get(k, k)} ({f(g)})" for k, g in x["settings"].items())
        rest = ", ".join(f"{lb.get(k, k)} ({f(g)})" for k, g in x["not_significant"].items())
        parts.append(f"`{x['profile']}` {x['seat']}: {x['metric']} favours '{x['prefers']}' (variant/base on {unit}) "
                     f"under {under}; " + (f"not under {rest}" if rest else
                                           "under every setting, but not in the common resolved cohort"))
    return "; ".join(parts)


def scope(tr: dict[str, Any], opp: dict[str, Any], seeds: tuple[int, ...],
          labels: dict[str, str] | None = None) -> dict[str, Any]:
    """Combine the four cells (2 rules profiles × 2 seats) of one opponent. A recommendation needs the same direction
    from both seats under the frozen profile, and no checked-profile cell may point the other way. Each seat's frozen
    conclusion is then marked robust (the checked profile gives the same direction for that seat, across its
    settings) or baseline only, and the advice is qualified accordingly. Its scope is these two boards, this
    opponent, this budget, both seats, these rules profiles and exactly the seeds evaluated."""
    names = {"base": tr["base"], "variant": tr["variant"]}
    cells = [(p, seat, r["verdict"]) for p, res in opp["profiles"].items() for seat, r in res.items()]
    by_cell = "; ".join(f"`{p}` {s}: {_label(v)}" for p, s, v in cells)
    frozen = {s: v for p, s, v in cells if p == FB.PROFILE}
    checked = {s: v for p, s, v in cells if p == FB.CHECKED}
    per_seat = {}
    for s, v in frozen.items():
        cv = checked.get(s)
        if v["direction"] is None:
            status = "no frozen-profile conclusion"
        elif cv is None:
            status = "unverified: no checked-profile run"
        elif cv["direction"] == v["direction"]:
            status = "robust: the checked profile gives the same direction across its settings"
        elif cv["direction"] is not None:
            status = "contradicted by the checked profile"
        else:
            status = f"baseline only: checked profile {_label(cv)}"
        per_seat[s] = {"frozen": _label(v), "checked": _label(cv) if cv else None, "status": status}
    applies = {"boards": [tr["base"], tr["variant"]], "opponent": opp["opponent"],
               "budget": {k: FB.BUDGET[k] for k in ("level", "unit_gold_ceiling", "stars", "belts")},
               "seats": ["blue", "red"], "profiles": list(PROFILES), "seeds": list(seeds)}
    where = (f"against '{opp['opponent']}' at the level-8, 20-unit-gold budget, from both seats, on seeds "
             f"{describe_seeds(seeds)}")
    dirs = {v["direction"] for v in frozen.values()}
    specific = setting_specific(opp, names, labels)
    out = {"cells": by_cell, "per_seat": per_seat, "applies_to": applies, "setting_specific": specific}
    if len(dirs) == 1 and None not in dirs:
        d = dirs.pop()
        opposed = [f"`{p}` {s}" for p, s, v in cells if v["direction"] not in (None, d)]
        if not opposed:
            basis = ", ".join(f"{s}: {_label(v)}" for s, v in frozen.items())
            robust = [s for s, ps in per_seat.items() if ps["status"].startswith("robust")]
            qual = ("robust under the checked profile on both seats" if len(robust) == len(frozen) else
                    "baseline only on " + ", ".join(s for s in per_seat if s not in robust) +
                    " (the checked profile does not sustain it there)" +
                    (f"; robust on {', '.join(robust)}" if robust else ""))
            text = (f"prefer '{names[d]}' ({tr['changed']} differ; basis under `{FB.PROFILE}`: {basis}; {qual}) "
                    f"{where}")
            return {**out, "prefer": names[d], "basis": basis, "robust_seats": robust, "text": text}
        why = f"cells point opposite ways ({by_cell})"
    elif all(v["direction"] is None for _p2, _s, v in cells):
        cats = {v["category"] for _p2, _s, v in cells}
        if cats <= {"no_pairs", "no_eligible_pairs"}:
            why = "no eligible pairs, so no outcome conclusion"
        elif cats == {"identical_outcomes"}:
            why = ("identical outcomes on every eligible pair, seat and profile; no margin difference is "
                   "significant at baseline or under every checked setting" if specific else
                   "identical outcomes on every eligible pair, seat and profile; margins not separated")
        else:
            why = f"inconclusive on these {len(seeds)} seeds ({by_cell})"
    elif any(a["direction"] and b["direction"] and a["direction"] != b["direction"]
             for _p, _s, a in cells for _q, _t, b in cells):
        why = f"cells point opposite ways ({by_cell})"
    else:
        why = f"supported in some cells only ({by_cell})"
    if specific:
        why += f". Setting-specific results, not enough for a recommendation: {_specific_text(specific, labels)}"
    return {**out, "prefer": None, "basis": None, "robust_seats": [], "text": f"no recommendation {where}: {why}"}


def run_trial(t: dict[str, Any], seeds: Iterable[int] = FB.SEEDS) -> dict[str, Any]:
    seeds = select_seeds(seeds)
    _same_except(t["base"], t["variant"], "hexes" if t["changed"] == "two hexes only" else "items")
    FB.matched_budget([t["base"], t["variant"]])
    FB.matched_budget([t["opponent"]])
    out: dict[str, Any] = {"changed": t["changed"], "base": t["base"]["name"], "variant": t["variant"]["name"],
                           "opponent": t["opponent"]["name"], "seeds": list(seeds), "opponents": {}}
    names = {"base": t["base"]["name"], "variant": t["variant"]["name"]}
    labels = {x["id"]: x["label"] for p in PROFILES for x in settings_of(p)}
    for opp_key, opp in (("cross", t["opponent"]), ("base_mirror", t["base"])):
        o_out: dict[str, Any] = {"opponent": opp["name"], "profiles": {}}
        for p in PROFILES:
            res = {}
            has_settings = bool(settings_of(p))
            for seat in ("blue", "red"):
                arms: dict[str, dict[tuple, dict[str, Any]]] = {w: {} for w in ARMS}
                for w in ARMS:
                    for sd in seeds:
                        a, b = (t[w], opp) if seat == "blue" else (opp, t[w])
                        o = V.fight(a, b, seed=sd, profile_name=p)
                        st = replay_settings(a, b, seed=sd, profile_name=p, seat=seat) if has_settings else None
                        arms[w][(opp["name"], p, seat, sd)] = arm_row(o, seat, st)
                rows = pair_rows(arms)
                tally = {w: {k: sum(x[w] == k for x in rows) for k in RESULTS} for w in ARMS}
                win, mar = compare_win_rate(rows), compare_margin(rows)
                verdict = cell_verdict(rows, win, mar)
                verdict["text"] = _cell_text(verdict, win, mar, names, labels)
                res[seat] = {"tally": tally, "win_rate": win, "margin": mar, "verdict": verdict, "rows": rows}
            o_out["profiles"][p] = res
        o_out["scope"] = scope(out, o_out, seeds, labels)
        out["opponents"][opp_key] = o_out
    return out


def belt_swap_checksum(profile_name: str = FB.PROFILE, seeds: Iterable[int] = FB.SEEDS) -> dict[str, Any]:
    """Both boards' Belts moved at once: the front anchor's onto its 1-star Karthus/Yunara, the back carry's onto its
    1-star Taric/Annie; everything else fixed. Counts the anchor formation's wins over both orientations."""
    seeds = select_seeds(seeds)
    X = with_belts(FB.load("eight_front_anchor"), [("DA_Karthus19", 1), ("DA_Yunara19", 1)], "front_anchor (Belts back)")
    Y = with_belts(FB.load("eight_back_carry"), [("DA_Taric19", 1), ("DA_Annie19", 1)], "back_carry (Belts front)")
    blue = [V.fight(X, Y, seed=sd, profile_name=profile_name)["outcome"] for sd in seeds]
    red = [V.fight(Y, X, seed=sd, profile_name=profile_name)["outcome"] for sd in seeds]
    return {"profile": profile_name, "seeds": list(seeds), "anchor_wins_as_blue": blue.count("blue"),
            "anchor_wins_as_red": red.count("red"),
            "anchor_wins": blue.count("blue") + red.count("red"), "fights": len(blue) + len(red),
            "outcomes_anchor_blue": {k: blue.count(k) for k in sorted(set(blue))},
            "outcomes_anchor_red": {k: red.count(k) for k in sorted(set(red))}}


@V.operation
def collect(seeds: Iterable[int] = FB.SEEDS) -> dict[str, Any]:
    requested = list(seeds)                      # a one-shot iterable is read exactly once
    chosen = select_seeds(requested)
    return {"schema": "tft-full-board-trials/v4",
            "layout": "rows hold gameplay records (results, margins, per-setting replays); win_rate, margin, verdict "
                      "and scope are analysis of those rows",
            "profiles": {p: V.profile(p)["sha256"] for p in PROFILES},
            "settings": {p: settings_of(p) for p in PROFILES},
            "seeds": list(chosen), "seed_selection": {"requested": len(requested), "unique": len(chosen),
                                                      "duplicates_dropped": len(requested) - len(chosen)},
            "budget": FB.BUDGET, "significance": SIGNIFICANCE, "draw_rule": DRAW_RULE,
            "trials": {k: run_trial(t, chosen) for k, t in trials().items()},
            "belt_swap_checksum": belt_swap_checksum(seeds=chosen)}


def _seed_list(seeds: list[int], base: int) -> str:
    return ", ".join(f"+{s - base}" if s >= base else str(s) for s in seeds) if seeds else "none"


def render(d: dict[str, Any]) -> str:
    seeds = tuple(d["seeds"])
    s0 = min(seeds)
    labels = {x["id"]: x["label"] for ss in d["settings"].values() for x in ss}
    lbl = lambda k: labels.get(k, k)  # noqa: E731
    L = ["# Controlled trials at the eight-unit budget", "",
         f"Development replays on seeds {describe_seeds(seeds)}, both seats, paired by seed, seat, opponent and rules "
         "profile. Each trial keeps the roster, stars, opponent and every other hex or item fixed and changes one "
         "thing. Not training data and not certification. Regenerate with `python -m tft_set19.full_board_trials`.",
         "",
         "Profiles: " + ", ".join(f"`{p}` (`{h[:16]}…`)" for p, h in d["profiles"].items()) + ". Settings replayed "
         "under `flex-v2-board-checked`: " + ", ".join(s["label"] for s in d["settings"][FB.CHECKED]) + ".", "",
         "**How to read this.** `trials.json` keeps gameplay records (`rows`) apart from the analysis.",
         "- *Win rate*: a pair counts only when both builds resolve to win, loss or draw. Assumption-dependent, "
         "timeout and refused results are excluded with their reason, and each seed counts once among the paired "
         f"seeds. For this metric, {d['draw_rule']}; the narration still names the observed results (base→variant: "
         "loss→win, draw→win, win→loss, win→draw). Two-sided exact sign test on the eligible pairs where exactly "
         "one build wins. The headline cohort is *common resolved*: under `flex-v2-board-checked` a pair enters it "
         "only when both builds keep one resolved result under every checked setting. The audit table also tests "
         "each setting on its own *setting-resolved* pairs (every pair both builds resolve under that setting), so "
         "its denominators differ by setting; a result significant there only is reported, never recommended.",
         "- *Baseline margin*: the trial board's surviving HP minus the opponent's in the profile's own run; the mean "
         "difference is the mean of paired variant-minus-base differences. Under `flex-v2-board` its sensitivity to "
         "movement and event order is unverified.",
         "- *Margin by setting* (`flex-v2-board-checked`): both builds replayed under each setting the profile "
         "checks, compared setting by setting on the pairs where both builds settle (win, loss or draw) under that "
         "setting. HP measured when a time limit ended either fight is listed apart and never supports a conclusion. "
         "A margin conclusion needs a significant settled-fight difference the same way in every setting; a seed "
         "whose direction reverses between settings is counted as reversing, never as robust, and a seed with an "
         "unsettled fight under any setting is incomplete.",
         f"- *Seeds*: offsets are from {s0} (`+17` is seed {s0 + 17}). The gameplay record of a seed is the row with "
         "that `seed` under `trials.<trial>.opponents.<cross|base_mirror>.profiles.<profile>.<seat>.rows` in "
         "`trials.json`; `<arm>_settings.<setting id>` holds its result and margin under each checked setting.",
         f"- *Conclusion per cell* (p < {d['significance']}): win-rate preference; else margin-only preference "
         "(*smaller loss* only when both builds lose on every supporting pair, *larger win* only when both win, "
         "loss-to-win flips counted apart); else a baseline-only margin difference that alternative settings do not "
         "sustain; else identical outcomes on the stated eligible pairs; else inconclusive. No eligible pair means "
         "no outcome conclusion.",
         "- *Recommendation*: the same direction from both seats under `flex-v2-board`, with no "
         "`flex-v2-board-checked` cell pointing the other way; each seat is then marked robust or baseline only.",
         "- p-values are computed exactly and shown to four significant figures; HP to 0.1.", ""]
    f = lambda t: "/".join(str(t[x]) for x in RESULTS)  # noqa: E731
    for k, tr in d["trials"].items():
        L += [f"## {k}: {tr['changed']}", "", f"Base `{tr['base']}`; variant `{tr['variant']}`.", ""]
        for opp in tr["opponents"].values():
            L += [f"### Opponent `{opp['opponent']}`", "",
                  "| Profile | Seat | Observed base W/L/D/T/AD/R | Observed variant W/L/D/T/AD/R | Eligible / paired | "
                  "Excluded (reason) | Both win / both loss | Favour variant / base | p |",
                  "|---|---|---|---|---|---|---|---|---:|"]
            for p, res in opp["profiles"].items():
                for seat, r in res.items():
                    w = r["win_rate"]
                    ex = "; ".join(f"{n} × {k2}" for k2, n in w["excluded_reasons"].items()) or "none"
                    L.append(f"| `{p}` | {seat} | {f(r['tally']['base'])} | {f(r['tally']['variant'])} | "
                             f"{w['eligible_pairs']} / {w['paired_seeds']} | {ex} | {w['both_win']} / {w['both_loss']} | "
                             f"{w['favours_variant']} / {w['favours_base']} | {_p(w['sign_test_p'])} |")
            L += ["", "Margins (HP). Baseline = the profile's own run; under the checked profile each setting replays "
                  "both builds.", "",
                  "| Profile | Seat | Setting | Pairs | Mean base → variant | Mean difference | Variant higher / "
                  "lower / tied | p |",
                  "|---|---|---|---:|---|---:|---|---:|"]
            for p, res in opp["profiles"].items():
                for seat, r in res.items():
                    m = r["margin"]
                    b = m["baseline"]
                    if m["by_setting"]:
                        groups = [("profile run: resolved pairs", b["resolved"]),
                                  ("profile run: disputed pairs (not evidence)", b["disputed"])]
                        groups += [(f"setting {lbl(k)}: settled pairs", g) for k, g in m["by_setting"].items()]
                        groups += [(f"setting {lbl(k)}: timeout HP (not evidence)", g)
                                   for k, g in m["by_setting_timeout"].items() if g["pairs"]]
                    else:
                        groups = [("profile run (sensitivity unverified)", b["resolved"])]
                    if b["timeout"]["pairs"]:
                        groups.append(("profile run: timeout HP (not evidence)", b["timeout"]))
                    for lab, g in groups:
                        L.append(f"| `{p}` | {seat} | {lab} | {g['pairs']} | {_hp(g['base_mean'])} → "
                                 f"{_hp(g['variant_mean'])} | {_hp(g['mean_difference'])} | {g['variant_higher']} / "
                                 f"{g['base_higher']} / {g['tied']} | {_p(g['sign_test_p'])} |")
            L += ["", "Win-rate audit by cohort (`flex-v2-board-checked`; base→variant discordances; seeds as "
                  f"offsets from {s0}):", "",
                  "| Seat | Cohort | Resolved / paired | Favour variant (loss→win, draw→win) | Favour base "
                  "(win→loss, win→draw) | p | Seeds favouring variant | Seeds favouring base |",
                  "|---|---|---|---|---|---:|---|---|"]
            for seat, r in opp["profiles"][FB.CHECKED].items():
                w = r["win_rate"]
                cohorts = [("common resolved (headline)", w)]
                cohorts += [(f"{lbl(k)} resolved", g) for k, g in (w["by_setting"] or {}).items()]
                for name, g in cohorts:
                    dc = g["discordance"]
                    L.append(f"| {seat} | {name} | {g['eligible_pairs']} / {g['paired_seeds']} | "
                             f"{g['favours_variant']} ({dc['loss_to_win']}, {dc['draw_to_win']}) | "
                             f"{g['favours_base']} ({dc['win_to_loss']}, {dc['win_to_draw']}) | {_p(g['sign_test_p'])} | "
                             f"{_seed_list(g['seeds_favouring_variant'], s0)} | {_seed_list(g['seeds_favouring_base'], s0)} |")
            L += ["", "Per seed across the checked settings (`flex-v2-board-checked`):", ""]
            for seat, r in opp["profiles"][FB.CHECKED].items():
                sd = r["margin"]["seeds"]
                if sd is None:
                    continue
                L.append(f"- {seat}: variant higher in every setting {len(sd['robust_variant'])}, base higher in every "
                         f"setting {len(sd['robust_base'])}, direction reverses {len(sd['reverses'])}"
                         + (f" (seeds {s0}{_seed_list(sd['reverses'], s0)})" if sd["reverses"] else "")
                         + f", tied in some setting {len(sd['tied_in_some_setting'])}, incomplete "
                           f"{len(sd['incomplete'])}.")
            L += ["", "Per cell:"]
            for p, res in opp["profiles"].items():
                for seat, r in res.items():
                    v = r["verdict"]
                    line = f"- `{p}` {seat}: {v['text']}."
                    if v.get("supporting_seeds") is not None:
                        line += f" Supporting seeds ({s0}+): {_seed_list(v['supporting_seeds'], s0)}."
                    if v.get("outcome_classes"):
                        line += " Results on those pairs: " + ", ".join(
                            f"{n} {k2.replace('_', ' ')}" for k2, n in v["outcome_classes"].items() if n) + "."
                    L.append(line)
            sc = opp["scope"]
            L += ["", f"**Conclusion:** {sc['text']}."]
            L.append("Per seat: " + "; ".join(f"{s}: frozen {ps['frozen']} → {ps['status']}"
                                              for s, ps in sc["per_seat"].items()) + ".")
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
def write(out: Path = FB.OUT, seeds: Iterable[int] = FB.SEEDS) -> list[Path]:
    d = collect(seeds)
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
