"""Roll for the third Ahri or hold gold, before a fight the upgrade can change (Taric 3-star opponent)."""

import copy

import pytest

from tft_set19.advisor import (
    AdvisorError, build_scenario, check_fixture, load_decision, recommendation, run_decision, show_trial,
    summary_rows, summary_table,
)
from tft_set19.combat.board import load_board
from tft_set19.combat.data import load_rules, load_units
from tft_set19.combat.sim import run_fight
from tft_set19.scenario import validate_scenario

from .conftest import ROOT

MAIN = ROOT / "decisions" / "ahri_third_copy_vs_taric3.json"
CONTROL = ROOT / "decisions" / "ahri_third_copy_control_vs_neeko2.json"
BOARDS = ROOT / "boards"


def boards():
    return (load_board(BOARDS / "blue_taric1_ahri1_front.json"), load_board(BOARDS / "blue_taric1_ahri2_front.json"),
            load_board(BOARDS / "red_taric3.json"))


def test_matchup_upgrade_changes_the_fight_under_both_profiles():
    """Ahri 1-star never beats Taric 3-star; the same hexes with Ahri 2-star win often. No Karthus: profiles agree."""
    u = load_units()
    b1, b2, red = boards()
    res = {}
    for prof in ("original", "live"):
        rules = load_rules().with_timing_profile(prof)
        res[prof] = [(run_fight(b1, red, u, rules, seed=19, trial=k).winner,
                      run_fight(b2, red, u, rules, seed=19, trial=k).winner) for k in range(300)]
    assert res["original"] == res["live"]
    one, two = zip(*res["live"])
    assert set(one) == {"red"}
    assert 0.35 < two.count("blue") / 300 < 0.60


def test_upgrade_wins_every_fight_without_crits():
    """Deterministic reference: with no crits Ahri 2-star always wins and Ahri 1-star always loses."""
    u = load_units()
    b1, b2, red = boards()
    rules = load_rules().with_overrides({"crit_chance": 0.0}).with_timing_profile("live")
    assert run_fight(b1, red, u, rules).winner == "red"
    r2 = run_fight(b2, red, u, rules)
    assert r2.winner == "blue" and r2.duration == 31.5


def test_fixture_is_consistent_and_counts_the_opponents_copies():
    dec = load_decision(MAIN)
    for v in dec.variants:
        sc = build_scenario(dec, v)
        errors, _ = validate_scenario(sc)
        assert errors == [] and check_fixture(dec, sc) == []
        assert sc.opponents_held["DA_Taric19"] == 9
    bad = copy.deepcopy(dec)
    bad.scenario_raw["lobby"]["opponents_held"] = {"DA_Taric19": 8}
    assert any("9 copies of DA_Taric19" in e for e in check_fixture(bad, build_scenario(bad, "g12_held0")))
    assert build_scenario(dec, "g50_held8").pool_remaining("DA_19_Ahri") == 0
    assert build_scenario(dec, "g50_held6").pool_remaining("DA_19_Ahri") == 2
    assert build_scenario(dec, "g12_held0").current_shop and "DA_19_Ahri" not in build_scenario(dec, "g12_held0").current_shop


def _run(variants, trials=400, path=MAIN, seed=19):
    return {v["name"]: v for v in run_decision(load_decision(path), trials=trials, seed=seed, variants=variants,
                                                timing_profile="live")["variants"]}


def test_hold_never_refreshes_and_roll_pays_refresh_and_purchase():
    v = _run(["g12_held0"])["g12_held0"]
    h, r = v["_per_trial"]["H"], v["_per_trial"]["R"]
    assert set(h["rolls"]) == {0} and set(h["gold"]) == {12} and not any(h["bought"])
    # one refresh (2 gold) is all 12 gold allows above the 10 reserve; a hit then buys Ahri for 4
    assert set(r["rolls"]) == {1}
    assert {g for g, b in zip(r["gold"], r["bought"]) if b} == {6}
    assert {g for g, b in zip(r["gold"], r["bought"]) if not b} == {10}
    assert any(r["bought"]) and not all(r["bought"])


def test_gold_at_the_reserve_and_an_empty_bag_both_recommend_holding():
    vs = _run(["g10_held0", "g50_held8"])
    for name, rolls in (("g10_held0", 0), ("g50_held8", 20)):
        v = vs[name]
        r = v["_per_trial"]["R"]
        assert set(r["rolls"]) == {rolls} and not any(r["bought"])
        rec = recommendation(v)
        assert rec["top"] == "H" and rec["margin_ci95"] == [0.0, 0.0]


def test_contested_copies_lower_the_upgrade_chance():
    vs = _run(["g50_held0", "g50_held3", "g50_held6"], trials=600)
    up = [vs[n]["plans"][1]["upgrade"]["p"] for n in ("g50_held0", "g50_held3", "g50_held6")]
    assert up[0] > up[1] > up[2] > 0


def test_replayable_trial_where_rolling_hits_and_changes_the_winner():
    res = run_decision(load_decision(MAIN), trials=41, seed=19, variants=["g12_held0"], timing_profile="live")
    t = res["variants"][0]["_per_trial"]
    assert (t["H"]["bought"][40], t["H"]["wins"][40], t["H"]["gold"][40]) == (False, 0, 12)
    assert (t["R"]["bought"][40], t["R"]["rolls"][40], t["R"]["gold"][40], t["R"]["wins"][40]) == (True, 1, 6, 1)
    text = show_trial(res, 40)
    assert "R: HIT after 1 refreshes, 6 gold left, fields Taric 1* + Ahri 2*, WINS" in text
    u = load_units()
    b1, b2, red = boards()
    live = load_rules().with_timing_profile("live")
    assert run_fight(b1, red, u, live, seed=19, trial=40).winner == "red"
    assert run_fight(b2, red, u, live, seed=19, trial=40).winner == "blue"
    with pytest.raises(AdvisorError):
        show_trial(res, 41)


def test_control_already_wins_so_the_advisor_keeps_the_gold():
    vs = _run(["g30_held0"], path=CONTROL)
    v = vs["g30_held0"]
    assert all(p["win"]["k"] == p["trials"] for p in v["plans"])
    assert v["plans"][1]["upgrade"]["p"] > 0
    rec = recommendation(v)
    assert rec["top"] == "H" and rec["margin_ci95"] == [0.0, 0.0]


def test_summary_rows_report_gain_cost_and_closeness():
    res = run_decision(load_decision(MAIN), trials=2000, seed=19, variants=["g10_held0", "g12_held6", "g50_held0"],
                       timing_profile="live")
    rows = {r["lobby"]: r for r in summary_rows(res)}
    assert rows["g10_held0"]["recommended"] == "H" and not rows["g10_held0"]["close"]
    assert rows["g10_held0"]["decided_by"] == "gold (tied on win)"
    small, big = rows["g12_held6"], rows["g50_held0"]
    assert small["recommended"] == big["recommended"] == "R"
    assert small["close"] and not big["close"]
    assert 0 < small["win_gain_ci95"][0] < small["win_gain"] < 0.03
    assert small["gold_cost"] == pytest.approx(12 - small["plans"]["R"]["gold_left"])
    assert (small["start_gold"], small["target_held_by_opponents"]) == (12, {"DA_19_Ahri": 6})
    table = summary_table(list(rows.values()))
    assert table.count("\n") == 4 and "0 (identical in every trial)" in table and "CLOSE" in table
