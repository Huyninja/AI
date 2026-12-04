"""Which refused fights does Xayah's Armor floor decide, and does it change a coaching choice? (experimental; not
evidence, coach labels or training data)

No 19.1 source says whether Xayah's feathers can take Armor below 0 (``research/combat-19.1/
xayah_armor_floor_evidence.json``). The evidence profiles therefore refuse ``ability.armor_floor``, at the first
event whose outcome depends on the rule: a cut past 0 leaves Armor at 0 with the rest pending, and the fight stops
when that unit's Armor is next read. This module replays the ``gnar_rules`` development boards (same choices,
opponents, seats and seeds) under:

* ``refuse`` x Gnar's 8 rock settings: the ``flex-v2-board-gnar-rules`` profile, replayed here and cross-checked
  against that profile's own assumption check;
* ``cap_zero`` and ``below_zero_league`` x the same 8: the ``flex-v2-board-gnar-floor`` profile's 16 checked
  settings (baseline ``cap_zero`` + never + stack_now), cross-checked against its own assumption check.
  ``below_zero_league`` multiplies physical damage by 2 - 100/(100 - Armor) below 0 (League of Legends' formula;
  no TFT source states it). Order (damage, then the cut if the target lives) and duration (rest of combat) stay
  the recorded assumptions and are not varied.

Every count keeps the board/seat/seed identity: a cell is one choice x opponent x seat; a pair is one seed of one
cell; an arm-fight is one arm of a pair under one setting. A comparison between two settings is counted once per
(cell, seed, arm, Gnar setting). Nothing here is a coach label: ``use`` says so in every output.

``python -m tft_set19.xayah_floor`` writes ``examples/full_board/xayah_floor.json`` and ``xayah_floor.md``.
``python -m tft_set19.xayah_floor replay --choice C --opponent O --seat S --seed N --arm A [--gnar ID]`` replays
one arm-fight under the three floor rules with Xayah's casts, the zero crossing and the target's fate.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path
from typing import Any, Iterable

from . import four_unit_v2 as V
from . import full_board as FB
from . import full_board_trials as T
from . import gnar_rules as G

PROFILE = "flex-v2-board-gnar-floor"
RULES_PROFILE = G.PROFILE
FLOOR = "xayah.armor_floor"
FLOORS = ("refuse", "cap_zero", "below_zero_league")
ALTERNATIVES = ("cap_zero", "below_zero_league")
FIELD = "ability.armor_floor"
XAYAH = "DA_Xayah19"
SCHEMA = "tft-xayah-floor/v1"
USE = {"evidence": False, "coach_labels": False, "training_data": False,
       "note": "experimental sensitivity analysis: Xayah's Armor floor and Gnar's rock rules are unsourced for 19.1; "
               "no row here (recovered, settled or otherwise) may be used as an evidence-backed coach label, as "
               "training data, or to close a milestone"}
GNAR_FIELDS = ("gnar.rock_crit", "gnar.rock_attack_speed")


def _gnar_key(changed: dict[str, Any], base: dict[str, Any]) -> tuple[str, str]:
    return tuple(changed.get(p, base[p]) for p in GNAR_FIELDS)  # type: ignore[return-value]


def settings() -> list[dict[str, Any]]:
    """The 24 settings: the floor profile's 16 checked ones, then the 8 Gnar settings under ``refuse``. Each carries
    its floor rule, its Gnar rock setting (as ``gnar_rules`` names it), and how many fields differ from the floor
    profile's baseline (``fields_changed``: 1 = one at a time, 2+ = an interaction)."""
    rec = V.profile(PROFILE)
    base = {**{p: V._get_path(rec, p) for p in GNAR_FIELDS}, FLOOR: V._get_path(rec, FLOOR)}
    gnar_ids = {_gnar_key(s["changed"], base): s["id"] for s in G.settings()}
    out = []
    for s in T.settings_of(PROFILE):
        out.append({**s, "floor": s["changed"].get(FLOOR, base[FLOOR]), "gnar": gnar_ids[_gnar_key(s["changed"], base)],
                    "checked_by": PROFILE, "fields_changed": len(s["changed"])})
    for g in G.settings():
        changed = {**g["changed"], FLOOR: "refuse"}
        out.append({"id": T.setting_id(changed), "changed": changed, "label": f"refuse + {g['label']}",
                    "floor": "refuse", "gnar": g["id"], "checked_by": RULES_PROFILE, "fields_changed": len(changed)})
    if len({s["id"] for s in out}) != len(out) or len({(s["floor"], s["gnar"]) for s in out}) != 24:
        raise ValueError("settings do not cover 3 floor rules x 8 Gnar settings exactly once")
    return out


def _floor_trace(trace: list[dict[str, Any]]) -> dict[str, Any]:
    pend = [e for e in trace if e["kind"] == "armor_floor_pending"]
    cuts = [e for e in trace if e["kind"] == "armor_floor_cut"]
    first = (pend or cuts)[0] if (pend or cuts) else None
    return {"floor_crossed": first is not None, "floor_cuts": len(cuts), "pending_cuts": len(pend),
            "first_crossing_t": first["t"] if first else None,
            "min_armor": min((e["armor_after"] for e in cuts), default=None)}


@V.operation
def traced(blue: dict[str, Any], red: dict[str, Any], seed: int, seat: str) -> dict[str, dict[str, Any]]:
    """One arm-fight under all 24 settings, from the same boards, seed and engine inputs: result, margin, duration,
    refusal (entity and field) and what the floor rule did (the first zero crossing, cuts past zero)."""
    rec, units, rules, flex = V.fight_inputs(PROFILE)
    bb, rb = V.check_legal(blue, PROFILE), V.check_legal(red, PROFILE)
    quests = V.check_quests(None, flex.catalog)
    if V.roster_refusal([("blue", bb), ("red", rb)], rec, units, flex, quests) is not None:
        raise ValueError("roster refused")
    out = {}
    for s in settings():
        alt = dataclasses.replace(flex, **{V.ENGINE_FIELDS[p][0]: v for p, v in s["changed"].items()})
        r = V._play(bb, rb, units, rules, alt, seed=seed, trial=0, trace=True, quests=quests)
        u = r.get("unsupported")
        out[s["id"]] = {"result": T._side(r, seat), "margin": T.margin(r, seat), "duration": r["duration"],
                        "refusal": f"{u['entity']} {u['field']}" if u else None, **_floor_trace(r["trace"])}
    return out


def _verify(a: dict[str, Any], b: dict[str, Any], seed: int, seat: str, st: dict[str, dict[str, Any]],
            ss: list[dict[str, Any]]) -> dict[str, str]:
    """The replays against each profile's own record: the floor profile's 16 settings against its assumption check,
    the 8 refuse settings (renamed to ``gnar_rules``' ids) against the Gnar-rules profile's."""
    out = {}
    for prof in (PROFILE, RULES_PROFILE):
        own = {(s["gnar"] if prof == RULES_PROFILE else s["id"]): st[s["id"]] for s in ss if s["checked_by"] == prof}
        o = V.fight(a, b, seed=seed, profile_name=prof)
        out[prof] = G.verify(o, seat, {k: {"result": v["result"], "margin": v["margin"],
                                           "refusal": v["refusal"]} for k, v in own.items()})
    return out


def run_choice(c: dict[str, Any], seeds: tuple[int, ...], ss: list[dict[str, Any]]) -> dict[str, Any]:
    acc = G.check_choice(c)
    out: dict[str, Any] = {"changed": c["changed"], "question": c["question"], "base": c["base"]["name"],
                           "variant": c["variant"]["name"], "accounting": acc, "opponents": {}}
    for opp_name in FB.EIGHT:
        opp = FB.load(opp_name)
        o_out: dict[str, Any] = {"seats": {}}
        for seat in ("blue", "red"):
            arms: dict[str, dict[tuple, dict[str, Any]]] = {w: {} for w in T.ARMS}
            ver = {}
            for w in T.ARMS:
                for sd in seeds:
                    a, b = (c[w], opp) if seat == "blue" else (opp, c[w])
                    st = traced(a, b, sd, seat)
                    arms[w][(opp_name, PROFILE, seat, sd)] = {"result": None, "margin": None,
                                                              "margin_basis": "settings_only", "settings": st}
                    ver[(w, sd)] = _verify(a, b, sd, seat, st, ss)
            rows = T.pair_rows(arms)
            for r in rows:
                r["verification"] = {w: ver[(w, r["seed"])] for w in T.ARMS}
            o_out["seats"][seat] = {"summary": summarize(rows, ss), "rows": rows}
        out["opponents"][opp_name] = o_out
    return out


# --- analysis ------------------------------------------------------------------------------------------------

def _settled(x: dict[str, Any]) -> bool:
    return x["result"] in T.RESOLVED and x["margin"] is not None


def _by(ss: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    return {(s["floor"], s["gnar"]): s["id"] for s in ss}


def recovery(rows: list[dict[str, Any]], ss: list[dict[str, Any]]) -> dict[str, Any]:
    """Per (seed, arm, Gnar setting): what ``refuse`` did and what the two alternatives do with the same fight.

    ``old_rule_refusals``: arm-fights the pre-deferral engine refused (it stopped at the first cut past 0: a pending
    cut under ``refuse``, whether or not it is later read). ``deferral_finished``: of those, the ones ``refuse`` now
    finishes because the pending cut is never read (every floor rule gives that same fight); the rest read the
    pending cut later and are refused at that read. ``recovered_both`` /
    ``recovered_one``: refused by ``refuse`` and settled by both / one alternative; ``still_blocked``: neither."""
    by = _by(ss)
    gnar = sorted({s["gnar"] for s in ss}, key=[s["gnar"] for s in ss].index)
    cnt = {k: 0 for k in ("arm_fights", "old_rule_refusals", "deferral_finished", "refused_floor_now",
                          "refused_other_now", "recovered_both", "recovered_one", "still_blocked",
                          "floor_winner_change", "floor_hp_only", "floor_identical", "floor_draw_vs_result")}
    blocked: dict[str, int] = {}
    items = []
    for r in rows:
        for w in T.ARMS:
            for g in gnar:
                ref = r[w + "_settings"][by[("refuse", g)]]
                alt = {f: r[w + "_settings"][by[(f, g)]] for f in ALTERNATIVES}
                cnt["arm_fights"] += 1
                old = ref["floor_crossed"] or (ref["refusal"] or "").endswith(FIELD)
                cnt["old_rule_refusals"] += old
                if old and not (ref["refusal"] or "").endswith(FIELD):
                    cnt["deferral_finished"] += 1
                if ref["refusal"]:
                    cnt["refused_floor_now" if ref["refusal"].endswith(FIELD) else "refused_other_now"] += 1
                if (ref["refusal"] or "").endswith(FIELD):
                    ok = [f for f in ALTERNATIVES if _settled(alt[f])]
                    k = "recovered_both" if len(ok) == 2 else "recovered_one" if ok else "still_blocked"
                    cnt[k] += 1
                    if k != "recovered_both":
                        for f in ALTERNATIVES:
                            if not _settled(alt[f]):
                                why = f"{f}: {alt[f]['refusal'] or alt[f]['result']}"
                                blocked[why] = blocked.get(why, 0) + 1
                    items.append({"seed": r["seed"], "arm": w, "gnar": g, "class": k,
                                  **{f: [alt[f]["result"], alt[f]["margin"]] for f in ALTERNATIVES}})
                c, lg = alt["cap_zero"], alt["below_zero_league"]
                if _settled(c) and _settled(lg):
                    if c["result"] != lg["result"]:
                        cnt["floor_winner_change"] += 1
                        if "draw" in (c["result"], lg["result"]):
                            cnt["floor_draw_vs_result"] += 1
                    elif c["margin"] != lg["margin"]:
                        cnt["floor_hp_only"] += 1
                    else:
                        cnt["floor_identical"] += 1
    return {**cnt, "blocked_by": dict(sorted(blocked.items())), "recovered": items}


def floor_comparisons(rows: list[dict[str, Any]], ss: list[dict[str, Any]]) -> dict[str, Any]:
    """``cap_zero`` against ``below_zero_league`` at the same Gnar setting, per seed: the better arm on the seed
    (result first, then margin; ``gnar_rules._better``) under each rule. Counted once per (seed, Gnar setting)."""
    by = _by(ss)
    gnar = sorted({s["gnar"] for s in ss}, key=[s["gnar"] for s in ss].index)
    out = {"comparisons": 0, "both_settled": 0, "same_better_arm": 0, "action_reversals": 0, "tie_vs_arm": 0,
           "reversal_seeds": []}
    for r in rows:
        for g in gnar:
            out["comparisons"] += 1
            pick = {}
            for f in ALTERNATIVES:
                b, v = r["base_settings"][by[(f, g)]], r["variant_settings"][by[(f, g)]]
                pick[f] = G._better(b, v) if _settled(b) and _settled(v) else None
            if None in pick.values():
                continue
            out["both_settled"] += 1
            p, q = pick["cap_zero"], pick["below_zero_league"]
            if p == q:
                out["same_better_arm"] += 1
            elif "tie" in (p, q):
                out["tie_vs_arm"] += 1
            else:
                out["action_reversals"] += 1
                out["reversal_seeds"].append({"seed": r["seed"], "gnar": g, "cap_zero": p, "below_zero_league": q})
    return out


def winner_changes(rows: list[dict[str, Any]], ss: list[dict[str, Any]]) -> dict[str, Any]:
    """Arm results that change, by cause. ``floor``: cap_zero vs below_zero_league at the same Gnar setting, one
    entry per (seed, arm, Gnar setting). ``gnar``: across the 8 Gnar settings under one floor rule (both
    alternatives listed separately), one entry per (seed, arm); ``hidden_by_refuse`` marks those where ``refuse``
    refused at least one of the fights involved."""
    by = _by(ss)
    gnar = sorted({s["gnar"] for s in ss}, key=[s["gnar"] for s in ss].index)
    floor, by_gnar = [], {f: [] for f in ALTERNATIVES}
    for r in rows:
        for w in T.ARMS:
            st = r[w + "_settings"]
            for g in gnar:
                c, lg = st[by[("cap_zero", g)]], st[by[("below_zero_league", g)]]
                if _settled(c) and _settled(lg) and c["result"] != lg["result"]:
                    floor.append({"seed": r["seed"], "arm": w, "gnar": g, "cap_zero": [c["result"], c["margin"]],
                                  "below_zero_league": [lg["result"], lg["margin"]]})
            for f in ALTERNATIVES:
                res = {g: st[by[(f, g)]]["result"] for g in gnar if _settled(st[by[(f, g)]])}
                if len(set(res.values())) > 1:
                    by_gnar[f].append({"seed": r["seed"], "arm": w, "results": res,
                                       "hidden_by_refuse": any(st[by[("refuse", g)]]["result"] == "refused"
                                                               for g in gnar)})
    return {"floor": floor, "gnar": by_gnar}


def _common(rows: list[dict[str, Any]], ids: list[str]) -> list[dict[str, Any]]:
    return [r for r in rows if all(_settled(r[w + "_settings"][s]) for w in T.ARMS for s in ids)]


def summarize(rows: list[dict[str, Any]], ss: list[dict[str, Any]]) -> dict[str, Any]:
    ids = {f: [s["id"] for s in ss if s["floor"] == f] for f in FLOORS}
    checked = [s["id"] for s in ss if s["checked_by"] == PROFILE]
    full = G.summarize(rows, checked)                    # cap_zero and below_zero_league x 8 Gnar settings
    per_floor = {f: G.summarize(rows, ids[f]) for f in FLOORS}
    common = _common(rows, checked)
    on_common = G.summarize(common, checked) if common else None
    base = per_floor["refuse"]["by_setting"]
    one, inter = [], []
    b0 = full["by_setting"][T.BASELINE]
    for s in ss:
        if s["checked_by"] != PROFILE or s["id"] == T.BASELINE:
            continue
        p = full["by_setting"][s["id"]]
        rec = {"setting": s["id"], "fields_changed": s["fields_changed"], "prefers": p["prefers"],
               "lean": p["lean"], "differs_from_baseline": p["prefers"] != b0["prefers"],
               "lean_differs": p["lean"] != b0["lean"]}
        (one if s["fields_changed"] == 1 else inter).append(rec)
    return {
        "checked": {k: full[k] for k in ("recommendation", "preferred", "lean_agrees", "lean", "seeds",
                                         "arm_results", "common_resolved")},
        "by_setting": {sid: {k: p[k] for k in ("win", "margin", "prefers", "by", "lean", "refusals",
                                                "refused_pairs", "timeout_pairs", "both_loss", "both_draw")}
                       for sid, p in {**full["by_setting"], **per_floor["refuse"]["by_setting"]}.items()},
        "per_floor": {f: {k: per_floor[f][k] for k in ("recommendation", "preferred", "lean_agrees", "lean")}
                      | {"prefers": {sid: per_floor[f]["by_setting"][sid]["prefers"] for sid in ids[f]},
                         "win_eligible": sum(per_floor[f]["by_setting"][sid]["win"]["eligible_pairs"]
                                             for sid in ids[f]),
                         "margin_settled": sum(per_floor[f]["by_setting"][sid]["margin"]["pairs"] for sid in ids[f])}
                      for f in FLOORS},
        "refuse_matches_gnar_rules_settings": sorted(base) == sorted(ids["refuse"]),
        "common_settled": {"pairs": len(common), "of": len(rows),
                           "recommendation": on_common["recommendation"] if on_common else None,
                           "preferred": on_common["preferred"] if on_common else None,
                           "prefers": {sid: on_common["by_setting"][sid]["prefers"] for sid in checked}
                           if on_common else None},
        "one_at_a_time": one, "interactions": inter,
        "recovery": recovery(rows, ss), "floor_comparisons": floor_comparisons(rows, ss),
        "winner_changes": winner_changes(rows, ss),
        "verification": T._count(f"{p}: {v}" for r in rows for x in r["verification"].values()
                                 for p, v in x.items()),
    }


def totals(d: dict[str, Any]) -> dict[str, Any]:
    cells = [(ck, ok, seat, cell["summary"]) for ck, c in d["choices"].items() for ok, o in c["opponents"].items()
             for seat, cell in o["seats"].items()]
    add = lambda key: {k: sum(s["recovery"][k] for *_x, s in cells) for k in key}  # noqa: E731
    rec_keys = ("arm_fights", "old_rule_refusals", "deferral_finished", "refused_floor_now", "refused_other_now",
                "recovered_both", "recovered_one", "still_blocked", "floor_winner_change", "floor_hp_only",
                "floor_identical", "floor_draw_vs_result")
    blocked: dict[str, int] = {}
    for *_x, s in cells:
        for k, v in s["recovery"]["blocked_by"].items():
            blocked[k] = blocked.get(k, 0) + v
    fc = {k: sum(s["floor_comparisons"][k] for *_x, s in cells)
          for k in ("comparisons", "both_settled", "same_better_arm", "action_reversals", "tie_vs_arm")}
    rec = {f: {k: sum(s["per_floor"][f]["recommendation"] == k for *_x, s in cells)
               for k in ("agrees", "partial", "reverses")} for f in FLOORS}
    t = {"cells": len(cells), "settings": len(d["settings"]),
         "recovery": add(rec_keys), "blocked_by": dict(sorted(blocked.items())), "floor_comparisons": fc,
         "recommendation": {"checked_16": {k: sum(s["checked"]["recommendation"] == k for *_x, s in cells)
                                           for k in ("agrees", "partial", "reverses")}, **rec},
         "preferred_changes": [], "direction_reversal_cells": 0, "win_count_changes": [],
         "winner_changes": {"floor_arm_fights": 0, "floor_arm_seeds": 0,
                            "gnar_arm_seeds": {f: 0 for f in ALTERNATIVES},
                            "gnar_hidden_by_refuse": {f: 0 for f in ALTERNATIVES}},
         "one_at_a_time_differs": 0, "interactions_differ": 0,
         "one_at_a_time_comparisons": 0, "interaction_comparisons": 0,
         "arm_seeds": {k: sum(len(s["checked"]["arm_results"][a][k]) for *_x, s in cells for a in T.ARMS)
                       for k in G.ARM_CLASSES},
         "pair_seeds": {k: sum(len(s["checked"]["seeds"][k]) for *_x, s in cells) for k in G.PAIR_CLASSES},
         "denominators": {f: {"win_eligible": sum(s["per_floor"][f]["win_eligible"] for *_x, s in cells),
                              "margin_settled": sum(s["per_floor"][f]["margin_settled"] for *_x, s in cells)}
                          for f in FLOORS},
         "common_settled_pairs": sum(s["common_settled"]["pairs"] for *_x, s in cells),
         "paired_seeds": sum(s["common_settled"]["of"] for *_x, s in cells)}
    for ck, ok, seat, s in cells:
        t["one_at_a_time_comparisons"] += len(s["one_at_a_time"])
        t["interaction_comparisons"] += len(s["interactions"])
        t["one_at_a_time_differs"] += sum(x["differs_from_baseline"] for x in s["one_at_a_time"])
        t["interactions_differ"] += sum(x["differs_from_baseline"] for x in s["interactions"])
        prefs = {f: sorted({str(v) for v in s["per_floor"][f]["prefers"].values()}) for f in FLOORS}
        arms = {v for f in FLOORS for v in s["per_floor"][f]["prefers"].values()} - {None}
        if len({tuple(v) for v in prefs.values()}) > 1:
            t["preferred_changes"].append({"choice": ck, "opponent": ok, "seat": seat, "prefers": prefs,
                                           "kind": "direction_reversal" if len(arms) > 1 else "significance_only"})
        t["direction_reversal_cells"] += len(arms) > 1
        wc = s["winner_changes"]
        t["winner_changes"]["floor_arm_fights"] += len(wc["floor"])
        t["winner_changes"]["floor_arm_seeds"] += len({(x["seed"], x["arm"]) for x in wc["floor"]})
        for f in ALTERNATIVES:
            t["winner_changes"]["gnar_arm_seeds"][f] += len(wc["gnar"][f])
            t["winner_changes"]["gnar_hidden_by_refuse"][f] += sum(x["hidden_by_refuse"] for x in wc["gnar"][f])
        for g in [x["gnar"] for x in d["settings"] if x["floor"] == "refuse"]:
            wc_ = {f: s["by_setting"][_by(d["settings"])[(f, g)]]["win"] for f in ALTERNATIVES}
            if (wc_["cap_zero"]["base_wins"], wc_["cap_zero"]["variant_wins"]) != (
                    wc_["below_zero_league"]["base_wins"], wc_["below_zero_league"]["variant_wins"]):
                t["win_count_changes"].append({"choice": ck, "opponent": ok, "seat": seat, "gnar": g, **{
                    f: {k: wc_[f][k] for k in ("eligible_pairs", "base_wins", "variant_wins", "sign_test_p")}
                    for f in ALTERNATIVES}})
    t["verification"] = {}
    for *_x, s in cells:
        for k, v in s["verification"].items():
            t["verification"][k] = t["verification"].get(k, 0) + v
    return t


# --- worked replay ---------------------------------------------------------------------------------------------

def _casts(trace: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out, cur = [], None
    for e in trace:
        if e["kind"] == "ability" and e.get("unit", "").endswith(XAYAH):
            cur = {"t": e["t"], "caster": e["actor"], "target": e["target"], "per_hit": e["per_hit"],
                   "armor_before": e["armor_before"], "feathers": [], "crossing": None}
            out.append(cur)
        elif cur is not None and e["kind"] == "damage" and e.get("source") == "feather" and e["t"] == cur["t"]:
            cur["feathers"].append({"post": e["post"], "absorbed": e["absorbed"], "hp_after": e["hp_after"]})
        elif cur is not None and e["kind"] in ("armor_floor_pending", "armor_floor_cut") and cur["crossing"] is None:
            cur["crossing"] = {"feather": len(cur["feathers"]), "kind": e["kind"],
                               **{k: e[k] for k in ("deficit", "rule", "armor_after") if k in e}}
        elif cur is not None and e["kind"] == "ability_state" and e.get("unit", "").endswith(XAYAH):
            cur.update(feathers_landed=e["feathers_landed"], armor_after=e["armor_after"],
                       pending=e.get("armor_deficit_pending"))
            cur = None
    return out


@V.operation
def replay(choice: str, opponent: str, seat: str, seed: int, arm: str, gnar: str = T.BASELINE) -> dict[str, Any]:
    """One arm-fight under the three floor rules at one Gnar setting: Xayah's casts (target, Armor before and after,
    feather count, where Armor crossed 0), the refusal, the crossing target's fate, the result and margin."""
    c = G.choices()[choice]
    G.check_choice(c)
    opp = FB.load(opponent)
    a, b = (c[arm], opp) if seat == "blue" else (opp, c[arm])
    rec, units, rules, flex = V.fight_inputs(PROFILE)
    bb, rb = V.check_legal(a, PROFILE), V.check_legal(b, PROFILE)
    quests = V.check_quests(None, flex.catalog)
    by = _by(settings())
    out: dict[str, Any] = {"choice": choice, "opponent": opponent, "seat": seat, "seed": seed, "arm": arm,
                           "board": c[arm]["name"], "gnar": gnar, "profile": PROFILE, "use": USE, "rules": {}}
    ss = {s["id"]: s for s in settings()}
    for f in FLOORS:
        s = ss[by[(f, gnar)]]
        alt = dataclasses.replace(flex, **{V.ENGINE_FIELDS[p][0]: v for p, v in s["changed"].items()})
        r = V._play(bb, rb, units, rules, alt, seed=seed, trial=0, trace=True, quests=quests)
        casts = _casts(r["trace"])
        tgt = next((x["target"] for x in casts if x["crossing"]), None)
        tdeath = next((e for e in r["trace"] if e["kind"] == "death" and tgt and e.get("unit") == tgt), None)
        u = r.get("unsupported")
        surv = {s_["unit"]: s_["hp"] for s_ in (r.get("survivors") or [])}
        out["rules"][f] = {"setting": s["id"], "result": T._side(r, seat), "margin": T.margin(r, seat),
                           "duration": r["duration"],
                           "refusal": {k: u[k] for k in ("entity", "field")} | {"reason": u["errors"][0]["reason"]}
                           if u else None,
                           "casts": [{k: v for k, v in x.items() if k != "feathers"} | {
                               "feather_posts": [h["post"] for h in x["feathers"]],
                               "hp_after_last_feather": x["feathers"][-1]["hp_after"] if x["feathers"] else None}
                               for x in casts],
                           "crossing_target": tgt,
                           "crossing_target_death": {"t": tdeath["t"], "killed_by": tdeath.get("killed_by"),
                                                     "source": tdeath.get("source")} if tdeath else None,
                           "crossing_target_end_hp": surv.get(tgt) if tgt else None}
    return out


def pick_worked(d: dict[str, Any]) -> dict[str, Any] | None:
    """A recovered arm-fight to replay: preferring one whose two alternatives disagree on the winner, then on HP only,
    then any recovered one; the lowest seed within a class."""
    best = None
    for ck, c in d["choices"].items():
        for ok, o in c["opponents"].items():
            for seat, cell in o["seats"].items():
                for it in cell["summary"]["recovery"]["recovered"]:
                    if it["class"] != "recovered_both":
                        continue
                    cz, lg = it["cap_zero"], it["below_zero_league"]
                    rank = 2 if cz[0] != lg[0] else 1 if cz[1] != lg[1] else 0
                    key = (rank, -it["seed"], it["arm"] == "base", it["gnar"] == T.BASELINE)
                    if best is None or key > best[0]:
                        best = (key, {"choice": ck, "opponent": ok, "seat": seat, "seed": it["seed"],
                                      "arm": it["arm"], "gnar": it["gnar"],
                                      "why": ["recovered, identical result and margin under both alternatives",
                                              "recovered, same winner, HP differs between the alternatives",
                                              "recovered, the alternatives disagree on the winner"][rank]})
    if best is None:
        return None
    w = best[1]
    w["command"] = (f"python -m tft_set19.xayah_floor replay --choice {w['choice']} --opponent {w['opponent']} "
                    f"--seat {w['seat']} --seed {w['seed']} --arm {w['arm']} --gnar '{w['gnar']}'")
    return w


@V.operation
def collect(seeds: Iterable[int] = FB.SEEDS) -> dict[str, Any]:
    chosen = T.select_seeds(list(seeds))
    ss = settings()
    d: dict[str, Any] = {
        "schema": SCHEMA, "use": USE, "profile": PROFILE, "profile_sha256": V.profile(PROFILE)["sha256"],
        "rules_profile": RULES_PROFILE, "rules_profile_sha256": V.profile(RULES_PROFILE)["sha256"],
        "evidence_file": "research/combat-19.1/xayah_armor_floor_evidence.json",
        "floor_rules": {"refuse": "evidence default: a cut past 0 stays pending; refused at the next Armor read",
                        "cap_zero": "Armor stops at 0",
                        "below_zero_league": "Armor goes negative; physical damage x (2 - 100/(100 - Armor)) below 0 "
                                             "(League of Legends' formula; no TFT source)"},
        "fixed_assumptions": {"armor_reduction_order": "damage, then the cut if the target lives (not varied)",
                              "armor_reduction_duration": "rest of combat (not varied)"},
        "settings": ss, "seeds": list(chosen), "significance": T.SIGNIFICANCE, "draw_rule": T.DRAW_RULE,
        "margin_direction": G.MARGIN_RULE,
        "choices": {k: run_choice(c, chosen, ss) for k, c in G.choices().items()}}
    d["totals"] = totals(d)
    w = pick_worked(d)
    d["worked_replay"] = {**w, "replay": replay(w["choice"], w["opponent"], w["seat"], w["seed"], w["arm"],
                                                w["gnar"])} if w else None
    return d


# --- report --------------------------------------------------------------------------------------------------

def _f(x: float | None, nd: int = 6) -> str:
    return "n/a" if x is None else f"{x:.{nd}g}"


def render(d: dict[str, Any]) -> str:
    t = d["totals"]
    rc, fc = t["recovery"], t["floor_comparisons"]
    glab = {s["id"]: s["label"] for s in G.settings()}
    L = ["# Xayah's Armor floor: refused fights and coaching choices (experimental)", "",
         "**Not evidence.** " + d["use"]["note"] + ". Regenerate with `python -m tft_set19.xayah_floor`.", "",
         f"Floor profile `{d['profile']}` (`{d['profile_sha256'][:12]}…`, baseline cap_zero) and rules profile "
         f"`{d['rules_profile']}` (`{d['rules_profile_sha256'][:12]}…`, refuse). Sources checked: "
         f"`{d['evidence_file']}`; none settles the floor for 19.1. Floor rules: " +
         "; ".join(f"`{k}` = {v}" for k, v in d["floor_rules"].items()) + ". Fixed (not varied): " +
         "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in d["fixed_assumptions"].items()) + ".", "",
         f"Same development boards as `gnar_rules`: {t['cells']} cells (choice x opponent x seat), seeds "
         f"{d['seeds'][0]}-{d['seeds'][-1]} ({len(d['seeds'])}), {t['settings']} settings (3 floor rules x 8 Gnar "
         f"rock settings). {G.MARGIN_RULE}.", "",
         "## Refusals the floor rule decides", "",
         f"- Arm-fights per floor rule: {rc['arm_fights']} ({t['cells']} cells x {len(d['seeds'])} seeds x 2 arms x "
         "8 Gnar settings).",
         f"- The pre-deferral rule (stop at the first cut past 0) refused **{rc['old_rule_refusals']}**. Deferring "
         f"the refusal to the next Armor read recovers **{rc['deferral_finished']}** of them: in "
         f"{rc['old_rule_refusals'] - rc['deferral_finished']} the pending Armor reduction was actually read by a "
         "later hit, so the evidence rule `refuse` still stops there, and "
         f"{rc['deferral_finished']} finished under it (a fight finishes under `refuse` only if the pending "
         "reduction is never read, and then every floor rule gives the same result).",
         f"- Still refused under `refuse`: {rc['refused_floor_now']} at `{FIELD}`; "
         f"{rc['refused_other_now']} for other reasons.",
         f"- Of the {rc['refused_floor_now']} floor refusals: **{rc['recovered_both']} settle under both "
         f"alternatives**, {rc['recovered_one']} under one, {rc['still_blocked']} under neither"
         + (f" (blocked by: {t['blocked_by']})" if t["blocked_by"] else "") + ".",
         f"- `cap_zero` vs `below_zero_league` on the same arm-fight (both settled): "
         f"{rc['floor_winner_change']} different winners ({rc['floor_draw_vs_result']} involving a draw), "
         f"{rc['floor_hp_only']} same winner with different HP, {rc['floor_identical']} identical.", "",
         "## Does a coaching choice change?", "",
         f"- Per-seed better arm (result first, then margin), `cap_zero` vs `below_zero_league` at the same Gnar "
         f"setting, counted once per (cell, seed, Gnar setting): {fc['comparisons']} comparisons, "
         f"{fc['both_settled']} with all four arm-fights settled: {fc['same_better_arm']} same better arm, "
         f"**{fc['action_reversals']} action reversals**, {fc['tie_vs_arm']} tie vs an arm.",
         "- Recommendation per cell (sign test, alpha 0.05, per setting; *agrees* = one preference under every "
         "setting): " + "; ".join(f"`{k}`: {v}" for k, v in t["recommendation"].items()) + ".",
         f"- Cells where any setting prefers the opposite arm (a direction reversal): "
         f"**{t['direction_reversal_cells']} of {t['cells']}**. Cells whose set of per-setting preferences differs "
         f"between floor rules: {len(t['preferred_changes'])}"
         + (": " + "; ".join(f"{x['choice']} vs {x['opponent']} {x['seat']} ({x['kind'].replace('_', ' ')}: "
                             + ", ".join(f"{f} {'/'.join('none' if v == 'None' else v for v in p)}"
                                         for f, p in x["prefers"].items()) + ")" for x in t["preferred_changes"])
            if t["preferred_changes"] else "") + ". 'none' = no significant preference under some setting; the "
         "refused fights shrink `refuse`'s denominators, so settling them can make a preference significant without "
         "changing its direction.",
         f"- Winner changes caused by the floor rule (cap_zero vs below_zero_league, same Gnar setting): "
         f"{t['winner_changes']['floor_arm_fights']} arm-fights from {t['winner_changes']['floor_arm_seeds']} "
         f"arm-seed(s). Winner changes across Gnar's 8 settings under one floor rule (arm-seeds): " + "; ".join(
             f"`{f}` {t['winner_changes']['gnar_arm_seeds'][f]} ({t['winner_changes']['gnar_hidden_by_refuse'][f]} "
             "hidden under `refuse` by a refusal)" for f in ALTERNATIVES) + ".",
         "- Win counts that differ between cap_zero and below_zero_league (an actual win-rate change, not HP): "
         + ("; ".join(f"{x['choice']} vs {x['opponent']} {x['seat']}, {glab.get(x['gnar'], x['gnar'])}: base/variant "
                      f"wins {x['cap_zero']['base_wins']}/{x['cap_zero']['variant_wins']} (p {_f(x['cap_zero']['sign_test_p'], 2)})"
                      f" vs {x['below_zero_league']['base_wins']}/{x['below_zero_league']['variant_wins']} "
                      f"(p {_f(x['below_zero_league']['sign_test_p'], 2)}) of {x['cap_zero']['eligible_pairs']}"
                      for x in t["win_count_changes"]) or "none") + ".",
         f"- One field changed from the floor baseline (cap_zero, never, stack_now): {t['one_at_a_time_differs']} "
         f"of {t['one_at_a_time_comparisons']} cell-settings prefer differently from the baseline. Two or more "
         f"fields (interactions): {t['interactions_differ']} of {t['interaction_comparisons']}.",
         f"- Denominators (pairs, summed over cells and Gnar settings): " + "; ".join(
             f"`{f}` win-eligible {v['win_eligible']}, margin-settled {v['margin_settled']}"
             for f, v in t["denominators"].items()) + f". Pairs settled under all 16 alternative settings "
         f"(common denominator): {t['common_settled_pairs']} of {t['paired_seeds']}.",
         f"- Arm-seeds across the 16 alternative settings: {t['arm_seeds']}. Pair-seeds: {t['pair_seeds']}.",
         f"- Cross-check of the replays against each profile's own assumption check (arm-seeds): "
         f"{t['verification']}.", ""]
    w = d.get("worked_replay")
    if w:
        rp = w["replay"]
        L += ["## Worked replay", "",
              f"{w['choice']} vs {w['opponent']}, {w['seat']}, seed {w['seed']}, {w['arm']} arm ({rp['board']}), "
              f"Gnar setting {glab.get(w['gnar'], w['gnar'])}: {w['why']}.", "", "```sh", w["command"], "```", ""]
        for f, x in rp["rules"].items():
            L.append(f"**{f}**: {x['result']}, margin {_f(x['margin'])}, {x['duration']} s"
                     + (f"; refused {x['refusal']['entity']} {x['refusal']['field']}: {x['refusal']['reason']}"
                        if x["refusal"] else "") + ".")
            for c in x["casts"]:
                cr = c["crossing"]
                L.append(f"- {c['t']} s {c['caster']} -> {c['target']}: Armor {c['armor_before']} before, "
                         f"{len(c['feather_posts'])} feathers landed ({c['per_hit']} raw each), "
                         + (f"Armor after {c['armor_after']}" if "armor_after" in c else "cast interrupted by the refusal") + (f", {c['pending']} pending" if c.get("pending") else "")
                         + (f"; crossed 0 at feather {cr['feather']} ({cr['kind']})" if cr else "")
                         + f"; target HP after the last feather {c['hp_after_last_feather']}.")
            L.append(f"- Crossing target {x['crossing_target']}: " + (
                f"died at {x['crossing_target_death']['t']} s ({x['crossing_target_death']['source']} by "
                f"{x['crossing_target_death']['killed_by']})" if x["crossing_target_death"] else
                f"alive at the end with {x['crossing_target_end_hp']} HP" if x["crossing_target_end_hp"] is not None
                else "no result (refused before the end)") + ".")
            L.append("")
    for ck, c in d["choices"].items():
        L += [f"## {ck}: {c['question']}", "", f"Base: {c['base']}; variant: {c['variant']}.", ""]
        for ok, o in c["opponents"].items():
            for seat, cell in o["seats"].items():
                s = cell["summary"]
                r = s["recovery"]
                L += [f"### vs `{ok}`, {seat}", "",
                      "Recommendation: " + "; ".join(
                          f"`{f}` {p['recommendation']}" + (f" ({p['preferred'] or 'none'})"
                                                            if p["recommendation"] == "agrees" else "")
                          for f, p in s["per_floor"].items()) +
                      f"; all 16 alternative settings: {s['checked']['recommendation']}"
                      + (f" ({s['checked']['preferred'] or 'none'})" if s["checked"]["recommendation"] == "agrees"
                         else "") + f". Floor refusals {r['refused_floor_now']}: recovered by both "
                      f"{r['recovered_both']}, one {r['recovered_one']}, neither {r['still_blocked']}. "
                      f"Floor winner changes {r['floor_winner_change']}, HP-only {r['floor_hp_only']}; action "
                      f"reversals {s['floor_comparisons']['action_reversals']}"
                      + (" (seeds " + ", ".join(f"{x['seed']} {glab.get(x['gnar'], x['gnar'])}"
                                                for x in s["floor_comparisons"]["reversal_seeds"]) + ")"
                         if s["floor_comparisons"]["reversal_seeds"] else "")
                      + f". Common settled pairs: {s['common_settled']['pairs']} of {s['common_settled']['of']}.", "",
                      "| Gnar setting | refuse: win pairs, b/v wins, p, prefers | cap_zero | below_zero_league |",
                      "|---|---|---|---|"]
                by = _by(d["settings"])
                for g in [x["id"] for x in G.settings()]:
                    cells_ = []
                    for f in FLOORS:
                        p = s["by_setting"][by[(f, g)]]
                        w_, m = p["win"], p["margin"]
                        cells_.append(f"{w_['eligible_pairs']}, {w_['base_wins']}/{w_['variant_wins']}, "
                                      f"{_f(w_['sign_test_p'], 2)}; margin {m['pairs']} ({m['base_higher']}/"
                                      f"{m['variant_higher']}), {_f(m['sign_test_p'], 2)}; "
                                      f"**{p['prefers'] or '—'}**")
                    L.append(f"| {glab.get(g, g)} | " + " | ".join(cells_) + " |")
                L.append("")
    return "\n".join(L).rstrip() + "\n"


def write(out: Path = FB.OUT, seeds: Iterable[int] = FB.SEEDS) -> list[Path]:
    d = collect(seeds)
    p = out / "xayah_floor.json"
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    md = out / "xayah_floor.md"
    md.write_text(render(d), encoding="utf-8")
    return [p, md]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tft_set19.xayah_floor", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("replay", help="replay one arm-fight under the three floor rules")
    s.add_argument("--choice", required=True, choices=sorted(G.choices()))
    s.add_argument("--opponent", required=True, choices=FB.EIGHT)
    s.add_argument("--seat", required=True, choices=("blue", "red"))
    s.add_argument("--seed", type=int, required=True)
    s.add_argument("--arm", required=True, choices=T.ARMS)
    s.add_argument("--gnar", default=T.BASELINE, help="a gnar_rules setting id (default: baseline)")
    args = ap.parse_args(argv)
    if args.cmd == "replay":
        print(json.dumps(replay(args.choice, args.opponent, args.seat, args.seed, args.arm, args.gnar), indent=1,
                         ensure_ascii=False))
        return 0
    for p in write():
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
