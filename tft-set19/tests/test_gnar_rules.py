"""Gnar's unsourced rock rules as explicit experimental settings, and whether they change a coaching choice."""

import ast
import dataclasses
import json

import pytest

from tft_set19 import corrections_v2 as C
from tft_set19 import four_unit_v2 as V
from tft_set19 import full_board as FB
from tft_set19 import full_board_trials as T
from tft_set19 import gnar_rules as G

from .conftest import ROOT
from .test_four_unit_v2 import GX, _gnar_attacks, _gnar_fixture

CRIT = ("never", "attack_roll")
SPEED = ("stack_now", "stack_after_next", "single_now", "single_after_next")
RULES = [(c, s) for c in CRIT for s in SPEED]


def _run(crit, speed, seed=0, fx=None):
    f = C.build(fx or _gnar_fixture(), GX, seed=seed)
    f.flex = dataclasses.replace(f.flex, gnar_rock_crit=crit, gnar_rock_attack_speed=speed)
    return C.run(f)


def _expected_times(speed_rule, n=10, base=0.7, ap=100.0):
    """Attack times by hand: the first attack one interval in; after attack k the next interval is 1/speed, where a
    rock (k = 3, 6, 9) adds 0.09 x AP/100 x 0.7 = 0.063 (every rock under ``stack``, the first only under
    ``single``) and the interval right after the rock uses the new speed (``now``) or the old one (``after_next``)."""
    acc, timing = speed_rule.split("_", 1)
    t, speed, out, rocks = 1 / base, base, [], 0
    for k in range(1, n + 1):
        out.append(round(t, 4))
        interval_speed = speed
        if k % 3 == 0:
            rocks += 1
            if acc == "stack" or rocks == 1:
                speed += 0.09 * ap / 100 * base
            interval_speed = speed if timing == "now" else interval_speed
        t += 1 / interval_speed
    return out


@pytest.mark.parametrize("crit,speed", RULES)
def test_every_rule_setting_matches_the_hand_trace(crit, speed):
    """Attacks 3 and 6 (and 9) are rocks under every setting; each attack lands at the hand-computed time, including
    the very next attack after each rock; Attack Speed climbs per rock under ``stack`` and once under ``single``."""
    t = _run(crit, speed)["trace"]
    atk = _gnar_attacks(t, "blue")[:10]
    assert [a["attack_count"] for a in atk] == list(range(1, 11))
    assert [bool(a.get("rock")) for a in atk] == [k % 3 == 0 for k in range(1, 11)]
    assert [round(a["t"], 4) for a in atk] == pytest.approx(_expected_times(speed), abs=2e-4)
    states = [e["attack_speed"] for e in t if e["kind"] == "ability_state" and e.get("unit") == "blue:DA_Gnar19"][:3]
    want = [0.763, 0.826, 0.889] if speed.startswith("stack") else [0.763, 0.763, 0.763]
    assert states == [pytest.approx(x) for x in want]


def test_the_very_next_attack_after_each_rock():
    """Rock 1 at 3/0.7 = 4.2857 s. Next attack: +1/0.763 = 5.5963 (now) or +1/0.7 = 5.7143 (after_next). After rock 2
    the next interval is 1/0.826 (stack_now), 1/0.763 (stack_after_next and single_now) or 1/0.763 (single_after_next,
    the single bonus already in place)."""
    gap = {}
    for s in SPEED:
        a = _gnar_attacks(_run("never", s)["trace"], "blue")
        gap[s] = (a[3]["t"], a[6]["t"] - a[5]["t"])
    assert gap["stack_now"] == pytest.approx((5.5963, 1 / 0.826), abs=2e-4)
    assert gap["stack_after_next"] == pytest.approx((5.7143, 1 / 0.763), abs=2e-4)
    assert gap["single_now"] == pytest.approx((5.5963, 1 / 0.763), abs=2e-4)
    assert gap["single_after_next"] == pytest.approx((5.7143, 1 / 0.763), abs=2e-4)


def test_a_crit_eligible_rock_uses_the_attacks_own_draw():
    """Seed 3: Gnar's 3rd and 6th draws are crits. Under attack_roll both rocks crit for 1.2 x 40 x 1.4 = 67.2 raw;
    under never the same draws are consumed and discarded (48 raw, crit false). Every ordinary attack keeps its crit
    flag and time, so only the rocks differ."""
    roll, never = _run("attack_roll", "stack_now", seed=3), _run("never", "stack_now", seed=3)
    dmg = lambda r: [e for e in r["trace"] if e["kind"] == "damage" and e.get("unit") == "blue:DA_Gnar19"][:6]  # noqa
    ar, an = _gnar_attacks(roll["trace"], "blue")[:9], _gnar_attacks(never["trace"], "blue")[:9]
    assert [a["crit"] for a in ar][2:6:3] == [True, True] and [a["crit"] for a in an][2:6:3] == [False, False]
    assert [d["raw"] for d in dmg(roll)][2:6:3] == [pytest.approx(67.2)] * 2
    assert [d["raw"] for d in dmg(never)][2:6:3] == [48.0, 48.0]
    for x, y in zip(ar, an):
        assert x["t"] == y["t"] and (x.get("rock") or x["crit"] == y["crit"])
    gn = lambda r: next(u for u in r["units"] if u["unit"] == "blue:DA_Gnar19")  # noqa: E731
    assert gn(roll)["crit_draws"] == gn(never)["crit_draws"]


@pytest.mark.parametrize("crit,speed", [("attack_roll", "single_after_next"), ("never", "stack_after_next")])
def test_the_counter_survives_a_retarget_under_other_rules(crit, speed):
    fx = _gnar_fixture(dummies=(("weak", 1, 4, 80), ("far", 1, 6, 100000)))
    t = _run(crit, speed, fx=fx)["trace"]
    atk = _gnar_attacks(t, "blue")
    dead = next(e["t"] for e in t if e["kind"] == "death" and e.get("unit") == "red:weak")
    after = [a for a in atk if a["t"] > dead]
    assert after and all("weak" not in a["target"] for a in after)
    assert [a["attack_count"] for a in atk if a.get("rock")][:2] == [3, 6]


def test_unknown_speed_rule_is_rejected_and_evidence_profiles_still_refuse():
    assert V.ENGINE_FIELDS["gnar.rock_attack_speed"][1] == ("refuse",) + SPEED
    for p in (FB.PROFILE, FB.CHECKED):
        r = C.run(C.build(_gnar_fixture(), p))
        assert (r["unsupported"]["entity"], r["unsupported"]["field"]) == ("DA_Gnar19", "passive.rock_crit")
    f = C.build(_gnar_fixture(), GX)
    f.flex = dataclasses.replace(f.flex, gnar_rock_crit="never", gnar_rock_attack_speed="refuse")
    assert C.run(f)["unsupported"]["field"] == "passive.rock_attack_speed"


def test_rules_profile_varies_only_gnars_two_mechanics():
    st = G.settings()
    assert len(st) == 8 and st[0]["id"] == T.BASELINE
    assert {p for s in st for p in s["changed"]} == {"gnar.rock_crit", "gnar.rock_attack_speed"}
    pr = V.profile(G.PROFILE)
    assert set(pr["assumption_check"]) == {"gnar.rock_crit", "gnar.rock_attack_speed"}
    base = V.profile(FB.GNAR_X)
    SKIP = ("assumption_check", "sha256", "name", "id", "purpose", "guarantee")
    assert {k: v for k, v in pr.items() if k not in SKIP} == {k: v for k, v in base.items() if k not in SKIP}


def test_planning_choices_are_legal_eight_distinct_and_differ_in_one_thing():
    for k, c in G.choices().items():
        acc = G.check_choice(c)
        assert acc["level"] == 8 and acc["belts"] <= FB.BUDGET["belts"]
        diff = [(a, b) for a, b in zip(c["base"]["units"], c["variant"]["units"]) if a != b]
        if k == "gnar_position":
            assert len(diff) == 1 and diff[0][0]["champion"] == "DA_Gnar19"
            assert (diff[0][0]["row"], diff[0][0]["col"], diff[0][1]["row"], diff[0][1]["col"]) == (1, 5, 4, 4)
        else:
            holders = {w: sorted(u["champion"] for u in c[w]["units"] if u.get("item")) for w in T.ARMS}
            assert holders == {"base": ["DA_Annie19", "DA_Taric19"], "variant": ["DA_Annie19", "DA_Gnar19"]}


def test_published_comparison_is_marked_experimental_and_reproduces_a_seed():
    pub = json.loads((FB.OUT / "gnar_rules.json").read_text(encoding="utf-8"))
    assert pub["use"] == G.USE and not any(pub["use"][k] for k in ("evidence", "coach_labels", "training_data"))
    assert pub["profile_sha256"] == V.profile(G.PROFILE)["sha256"] and len(pub["settings"]) == 8
    assert pub["seeds"] == list(FB.SEEDS)
    t = pub["totals"]
    assert t["cells"] == 8 and t["cell_settings"] == 64 and t["pairs"]["paired"] == 64 * 64
    assert sum(t["recommendation"].values()) == 8
    for c in pub["choices"].values():
        for o in c["opponents"].values():
            for p, tally in o["evidence_profiles"].items():     # the evidence profiles never resolve a Gnar fight
                assert set(tally) == {"unsupported: DA_Gnar19 passive.rock_crit"} and sum(tally.values()) == 256
            for cell in o["seats"].values():
                assert len(cell["rows"]) == 64 and G.MISMATCH not in cell["summary"]["verification"]
                for r in cell["rows"]:
                    for w in T.ARMS:     # only an arm refused at baseline lacks the engine's own alternatives
                        assert (r["verification"][w] == G.BASELINE_REFUSED) == (r[w] == "refused")
    mi = pub["most_informative"]
    if mi:
        cell = pub["choices"][mi["choice"]]["opponents"][mi["opponent"]]["seats"][mi["seat"]]
        row = next(r for r in cell["rows"] if r["seed"] == mi["seed"])
        rep = G.replay_seed(mi["choice"], mi["opponent"], mi["seat"], mi["seed"])
        for w in T.ARMS:
            for sid, x in row[w + "_settings"].items():
                assert (rep["arms"][w]["settings"][sid]["result"], rep["arms"][w]["settings"][sid]["margin"]) == \
                    (x["result"], x["margin"])
    md = (FB.OUT / "gnar_rules.md").read_text(encoding="utf-8")
    assert md.startswith("# Gnar's rock rules vs coaching choices (experimental)") and "**Not evidence.**" in md


def test_experimental_results_cannot_reach_coach_labels_or_training_data():
    """The coach data pipeline (coach_* modules) imports neither the full-board engine nor this module, and the
    evidence-backed full-board results never list the rules profile."""
    for f in sorted((ROOT / "tft_set19").glob("coach*.py")):
        mods = set()
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                mods |= {node.module or ""} | {a.name for a in node.names}
            elif isinstance(node, ast.Import):
                mods |= {a.name for a in node.names}
        assert not mods & {"gnar_rules", "xayah_floor", "full_board", "full_board_trials", "four_unit_v2"}, f.name
    res = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))
    assert G.PROFILE not in json.dumps(res)


def _synthetic(per_setting):
    """Rows for one cell: ``per_setting`` maps setting id -> list of (base margin, variant margin) per seed; every
    fight is a loss (as in the Gnar board's settled pairs), so only the margin can prefer an arm."""
    ids = list(per_setting)
    n = len(per_setting[ids[0]])
    rows = []
    for i in range(n):
        st = {w: {s: {"result": "loss", "margin": per_setting[s][i][j]} for s in ids} for j, w in enumerate(T.ARMS)}
        rows.append({"opponent": "o", "profile": G.PROFILE, "seat": "blue", "seed": 950000 + i,
                     "base": "loss", "variant": "loss", "base_margin": st["base"][ids[0]]["margin"],
                     "variant_margin": st["variant"][ids[0]]["margin"], "base_margin_basis": "measured",
                     "variant_margin_basis": "measured", "base_settings": st["base"], "variant_settings": st["variant"],
                     "settings_verified": True})
    return rows, ids


@pytest.mark.parametrize("b_setting,expect", [("variant_better", "reverses"), ("even", "partial"),
                                              ("base_better", "agrees")])
def test_recommendation_classes_agree_partial_reverse(b_setting, expect):
    """Ten seeds per setting. Setting A: the base arm loses by less on every seed (p = 0.002). Setting B: the variant
    does (reverses), the arms alternate (partial: significant only under A), or the base again (agrees)."""
    a = [(-100.0, -200.0)] * 10
    b = {"variant_better": [(-200.0, -100.0)] * 10, "even": [(-100.0, -200.0), (-200.0, -100.0)] * 5,
         "base_better": [(-100.0, -150.0)] * 10}[b_setting]
    rows, ids = _synthetic({T.BASELINE: a, "B": b})
    s = G.summarize(rows, ids)
    assert s["recommendation"] == expect
    assert s["by_setting"][T.BASELINE]["prefers"] == "base" and s["by_setting"][T.BASELINE]["by"] == "margin"
    assert s["by_setting"][T.BASELINE]["both_loss"] == 10
    assert s["preferred"] == ("base" if expect == "agrees" else None)
    assert s["arm_results"]["base"]["stable"] == [r["seed"] for r in rows]
    assert "verification" not in s          # added per cell by run_choice from the engine records


def _rows(per_seed):
    """Rows from explicit (result, margin) per arm and setting: ``per_seed`` is a list of
    {setting: ((base result, base margin), (variant result, variant margin))}."""
    rows = []
    for i, st in enumerate(per_seed):
        arms = {w: {s: {"result": v[j][0], "margin": v[j][1]} for s, v in st.items()} for j, w in enumerate(T.ARMS)}
        first = next(iter(st))
        rows.append({"opponent": "o", "profile": G.PROFILE, "seat": "blue", "seed": 950000 + i,
                     "base": arms["base"][first]["result"], "variant": arms["variant"][first]["result"],
                     "base_margin": arms["base"][first]["margin"], "variant_margin": arms["variant"][first]["margin"],
                     **{w + "_margin_basis": "missing" if arms[w][first]["margin"] is None else "measured"
                        for w in T.ARMS},
                     "base_settings": arms["base"], "variant_settings": arms["variant"], "settings_verified": True})
    return rows


def test_a_winner_change_next_to_a_refusal_stays_visible_as_both():
    """Seed 0: the base arm wins under A, loses under B and is refused under C: a winner change *and* incomplete
    (before, ``winner_change`` hid the refusal). Seed 1: a winner change with every setting resolved. Seed 2: one
    result where resolved, refused elsewhere (incomplete). Seed 3: refused everywhere. Pairs: seed 0's margins
    reverse between A and B while C is unsettled (``reverses_and_incomplete``; the trial helper files it under
    ``incomplete`` only); seed 1 reverses with all settled."""
    W, L, R = "win", "loss", "refused"
    rows = _rows([
        {"A": ((W, 300.0), (L, -50.0)), "B": ((L, -100.0), (W, 80.0)), "C": ((R, None), (L, -60.0))},
        {"A": ((W, 300.0), (L, -50.0)), "B": ((L, -100.0), (W, 80.0)), "C": ((L, -10.0), (L, -60.0))},
        {"A": ((L, -30.0), (L, -50.0)), "B": ((R, None), (L, -40.0)), "C": ((L, -20.0), (L, -60.0))},
        {"A": ((R, None), (L, -50.0)), "B": ((R, None), (L, -40.0)), "C": ((R, None), (L, -60.0))},
    ])
    ids = ["A", "B", "C"]
    arm = G._arm_changes(rows, "base", ids)
    assert arm == {"stable": [], "winner_change": [950001], "winner_change_and_incomplete": [950000],
                   "incomplete": [950002], "unresolved_everywhere": [950003]}
    assert G._arm_changes(rows, "variant", ids)["winner_change"] == [950000, 950001]
    pairs = G._pair_classes(rows, ids)
    assert pairs["reverses_and_incomplete"] == [950000] and pairs["reverses"] == [950001]
    assert pairs["incomplete"] == [950002, 950003]
    assert T.compare_margin(rows)["seeds"]["incomplete"] == [950000, 950002, 950003]  # the helper's coarser view
    s = G.summarize(rows, ids)
    assert s["seeds"] == pairs and s["arm_results"]["base"] == arm


def _doc(rows, ids):
    s = G.summarize(rows, ids)
    s["verification"] = {}
    d = {"settings": [{"id": i, "label": i} for i in ids],
         "choices": {"c": {"opponents": {"o": {"seats": {"blue": {"summary": s, "rows": rows}}}}}}}
    d["totals"] = G.totals(d)
    return d


def test_reading_guide_keeps_the_three_levels_and_flags_mean_against_sign():
    """Setting A: the variant is higher on 7 pairs by 1 HP and lower on 3 by 100 HP: the sign count leans variant,
    the mean difference is (7 x 1 - 3 x 100) / 10 = -29.3 (base). Setting B: base higher on all 10. One seed reverses
    (variant higher under A, lower under B) on 7 seeds; the recommendation is partial (B significant only)."""
    a = [(-101.0, -100.0)] * 7 + [(-100.0, -200.0)] * 3
    b = [(-100.0, -150.0)] * 10
    rows = _rows([{"A": (("loss", x[0]), ("loss", x[1])), "B": (("loss", y[0]), ("loss", y[1]))}
                  for x, y in zip(a, b)])
    d = _doc(rows, ["A", "B"])
    g = G.reading_guide(d)
    assert g["aggregate_recommendation_reversals"]["count"] == 0 and d["totals"]["recommendation"]["partial"] == 1
    assert g["per_seed_margin_reversals"]["count"] == 7 and g["per_seed_margin_reversals"]["of"] == 10
    assert {x["seed"] for x in g["per_seed_margin_reversals"]["seeds"]} == {950000 + i for i in range(7)}
    assert g["stable_observed_lean"]["count"] == 0          # A leans variant (7 vs 3), B base
    case = g["mean_vs_sign_count"]["cases"]
    assert [(c["setting"], c["variant_higher"], c["base_higher"]) for c in case] == [("A", 7, 3)]
    assert case[0]["mean_difference"] == pytest.approx(-29.3)
    assert "minus the HP the opponent kept" in g["margin_direction"]


def test_published_reading_guide_and_worked_seed_reproduce():
    """The published guide's counts are the totals' own, and the worked seed's two margins per setting replay."""
    pub = json.loads((FB.OUT / "gnar_rules.json").read_text(encoding="utf-8"))
    t, g = pub["totals"], pub["reading_guide"]
    assert g["aggregate_recommendation_reversals"]["count"] == t["recommendation"]["reverses"]
    assert g["stable_observed_lean"]["count"] == t["lean_agrees"]
    assert g["per_seed_margin_reversals"]["count"] == t["pair_seeds"]["reverses"] + \
        t["pair_seeds"]["reverses_and_incomplete"]
    assert sum(t["arm_seeds"].values()) == 2 * t["pairs"]["paired"] // t["settings"]
    w = pub["worked_seed"]
    rep = G.replay_seed(w["choice"], w["opponent"], w["seat"], w["seed"])
    for r in w["settings"]:
        for arm in T.ARMS:
            x = rep["arms"][arm]["settings"][r["setting"]]
            assert (x["result"], x["margin"]) == (r[arm]["result"], r[arm]["margin"])
        assert rep["comparison"][r["setting"]] == r["better"]
    md = (FB.OUT / "gnar_rules.md").read_text(encoding="utf-8")
    assert "## How to read this" in md and "**Worked seed**" in md and w["command"] in md
