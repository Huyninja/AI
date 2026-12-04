"""Decision advisor: shop outcome -> fielded board -> next fight."""

import copy
import json
import math

import pytest

from tft_set19.advisor import AdvisorError, check_fixture, build_scenario, load_decision, run_decision
from tft_set19.cli import main
from tft_set19.combat.board import load_board
from tft_set19.combat.data import load_rules, load_units
from tft_set19.combat.sim import run_fight
from tft_set19.engine import compile_branch
from tft_set19.montecarlo import simulate
from tft_set19.scenario import load_scenario

from .conftest import MIDGAME, ROOT, TINY_SCENARIO, Z_TOL

DECISION = ROOT / "decisions" / "midgame_ahri_syndra.json"
BOARDS = ROOT / "boards"
TEST_UNITS = ROOT / "tests" / "fixtures" / "combat_test_units.json"


def write_decision(tmp_path, edit=None, name="d.json"):
    """Copy the shipped decision with absolute paths, apply ``edit(doc)``, and write it to tmp_path."""
    doc = json.loads(DECISION.read_text(encoding="utf-8"))
    base = DECISION.parent
    doc["scenario"] = str((base / doc["scenario"]).resolve())
    doc["opponent"]["board"] = str((base / doc["opponent"]["board"]).resolve())
    for pl in doc["plans"]:
        for k in ("on_hit", "on_miss"):
            pl[k]["board"] = str((base / pl[k]["board"]).resolve())
    if edit:
        edit(doc)
    p = tmp_path / name
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def plan(res, variant, name):
    v = next(x for x in res["variants"] if x["name"] == variant)
    return next(p for p in v["plans"] if p["name"] == name)


def test_shipped_fixture_counts_fielded_copies_once():
    dec = load_decision(DECISION)
    for v in dec.variants:
        sc = build_scenario(dec, v)
        assert check_fixture(dec, sc) == []
        assert sc.owned_copies("DA_Taric19") == 1 and sc.owned_copies("DA_19_Ahri") == 2
        assert sc.opponents_held["DA_Karthus19"] == 3  # the fielded Karthus 2-star
    assert build_scenario(dec, "ahri_contested").opponents_held["DA_19_Ahri"] == 3


def test_inconsistent_fixtures_are_rejected(tmp_path):
    def drop_taric(doc):
        doc["scenario_patch"]["player"]["holdings"] = [
            h for h in doc["scenario_patch"]["player"]["holdings"] if h["champion"] != "DA_Taric19"]
    with pytest.raises(AdvisorError, match="Taric"):
        run_decision(load_decision(write_decision(tmp_path, drop_taric)), trials=5, seed=1)

    def no_karthus(doc):
        doc["scenario_patch"]["lobby"]["opponents_held"] = {}
    with pytest.raises(AdvisorError, match="opponents_held"):
        run_decision(load_decision(write_decision(tmp_path, no_karthus)), trials=5, seed=1)

    def syndra_on_miss(doc):  # a miss cannot field Syndra 2-star: the player holds only two Syndra
        doc["plans"][2]["on_miss"]["board"] = str(BOARDS / "blue_taric1_syndra2.json")
    with pytest.raises(AdvisorError, match="Syndra"):
        run_decision(load_decision(write_decision(tmp_path, syndra_on_miss)), trials=5, seed=1)


def test_shop_half_matches_compare_command():
    """The fixture patch only touches tiers Ahri and Syndra do not use, so P(upgrade) equals compare's P(buy)."""
    res = run_decision(load_decision(DECISION), trials=3000, seed=19, variants=["base"])
    sc = load_scenario(MIDGAME)
    for name, branch in (("A", "A_roll7_ahri"), ("B", "B_save_lvl8_ahri"), ("C", "C_roll7_syndra")):
        acc, _ = simulate(compile_branch(sc, sc.branch(branch)), 3000, 19)
        p = plan(res, "base", name)
        assert p["upgrade"]["k"] == acc.bought
        assert math.isclose(p["gold_left_mean"], acc.mean("end_gold"))


def test_guaranteed_hit_fields_the_hit_board_every_trial(tmp_path):
    def offer_ahri(doc):
        doc["scenario_patch"]["current_shop"] = {"offers": ["DA_19_Ahri", None, None, None, None]}
    res = run_decision(load_decision(write_decision(tmp_path, offer_ahri)), trials=400, seed=5, variants=["base"])
    a = plan(res, "base", "A")
    assert a["upgrade"]["p"] == 1.0 and a["on_miss"]["trials"] == 0
    assert a["on_hit"]["trials"] == 400 and a["board_on_hit"] == "Taric 1* + Ahri 2*"
    # every trial fought with Ahri 2-star: compare to the fight engine directly
    units, rules = load_units(), load_rules()
    blue, red = load_board(BOARDS / "blue_taric1_ahri2.json"), load_board(BOARDS / "red_karthus2.json")
    durs = [run_fight(blue, red, units, rules, seed=5, trial=k).duration for k in range(400)]
    assert math.isclose(a["on_hit"]["duration_mean"], sum(durs) / 400)


def test_unaffordable_offer_counts_as_a_miss(tmp_path):
    """Ahri is offered, but buying her (4 gold) would break the 2-gold reserve the plan keeps for units."""
    def unaffordable(doc):
        sp = doc["scenario_patch"]
        sp["player"]["gold"] = 5
        sp["current_shop"] = {"offers": ["DA_19_Ahri", None, None, None, None]}
        sp["timeline"] = {"economy": {"model": "fixture"}, "phases": [{"label": "now"}]}
        sp["defaults"] = {"min_gold_reserve": 2, "unit_purchases_respect_reserve": True}
        sp["branches"] = [{"name": "hold", "target": {"champion": "DA_19_Ahri", "owned_copies_goal": 3}, "plan": []}]
        sp["variants"] = []
        doc["variants"] = ["base"]
        doc["plans"] = [dict(doc["plans"][0], name="H", branch="hold")]
    res = run_decision(load_decision(write_decision(tmp_path, unaffordable)), trials=50, seed=1)
    h = plan(res, "base", "H")
    assert h["upgrade"]["p"] == 0.0 and h["seen_but_not_bought"] == 1.0
    assert h["on_miss"]["trials"] == 50 and h["gold_left_mean"] == 5
    assert res["combat_samples"][0]["board"] == "Taric 1* + Ahri 1*"


def test_missed_pivot_keeps_playing_ahri(tmp_path):
    def exhaust_syndra(doc):
        doc["scenario_patch"]["lobby"]["opponents_held"]["DA_Syndra19"] = 16  # 18 copies - 2 held
    res = run_decision(load_decision(write_decision(tmp_path, exhaust_syndra)), trials=300, seed=7, variants=["base"])
    c = plan(res, "base", "C")
    assert c["upgrade"]["p"] == 0.0 and c["on_miss"]["trials"] == 300
    assert c["board_on_miss"] == "Taric 1* + Ahri 1*"
    units, rules = load_units(), load_rules()
    blue, red = load_board(BOARDS / "blue_taric1_ahri1.json"), load_board(BOARDS / "red_karthus2.json")
    fights = [run_fight(blue, red, units, rules, seed=7, trial=k) for k in range(300)]
    assert c["win"]["k"] == sum(f.winner == "blue" for f in fights)
    assert math.isclose(c["duration_mean"], sum(f.duration for f in fights) / 300)


def test_reproducible_and_combat_independent_of_shop():
    dec = load_decision(DECISION)
    a = run_decision(dec, trials=300, seed=11)
    b = run_decision(dec, trials=300, seed=11)
    for r in (a, b):
        r.pop("runtime_seconds")
        for v in r["variants"]:
            v.pop("runtime_seconds")
    assert a == b
    c = run_decision(dec, trials=300, seed=12)
    assert plan(c, "base", "A")["upgrade"]["k"] != plan(a, "base", "A")["upgrade"]["k"]
    # each board was fought at most once per trial index, and never more often than there are trials
    for s in a["combat_samples"]:
        assert s["independent_fights"] <= 300


def test_hand_checkable_upgrade_probability_is_not_win_probability(tmp_path):
    """Tiny ruleset, branch level_then_roll: P(upgrade) = 0.3 + 0.7 * 0.3 = 0.51 exactly (see test_exact_vs_sampling).

    Hit board: a dummy that never damages anyone -> the fight times out, which is not a win.
    Miss board: a 100-AD hitter that always kills the dummy opponent.
    So P(win next fight) = P(miss) = 0.49, not the upgrade probability 0.51.
    With both boards set to the hitter, P(win) = 1 while P(upgrade) is still 0.51.
    Declared tolerance: 4 standard errors.
    """
    def decision(hit_board, miss_board):
        return {
            "name": "hand-check",
            "objective": "Win the next fight against the dummy.",
            "scenario": str(TINY_SCENARIO),
            "variants": ["base"],
            "opponent": {"units": [{"champion": "TEST_Dummy", "star": 1, "row": 1, "col": 4}]},
            "extra_combat_units": [str(TEST_UNITS)],
            "allow_non_ruleset_units": True,
            "plans": [{"name": "L", "branch": "level_then_roll",
                       "on_hit": {"units": [{"champion": hit_board, "star": 1, "row": 4, "col": 4}]},
                       "on_miss": {"units": [{"champion": miss_board, "star": 1, "row": 4, "col": 4}]}}],
        }
    n = 4000
    tol = Z_TOL * math.sqrt(0.25 / n)
    p = tmp_path / "hand.json"
    p.write_text(json.dumps(decision("TEST_Dummy", "TEST_Hitter")), encoding="utf-8")
    r = plan(run_decision(load_decision(p), trials=n, seed=3), "base", "L")
    assert abs(r["upgrade"]["p"] - 0.51) <= tol
    assert abs(r["win"]["p"] - 0.49) <= tol
    assert r["win"]["k"] + r["upgrade"]["k"] == n  # win exactly on the misses
    assert r["on_hit"]["win"]["p"] == 0.0 and r["on_miss"]["win"]["p"] == 1.0
    p.write_text(json.dumps(decision("TEST_Hitter", "TEST_Hitter")), encoding="utf-8")
    r = plan(run_decision(load_decision(p), trials=n, seed=3), "base", "L")
    assert r["win"]["p"] == 1.0 and abs(r["upgrade"]["p"] - 0.51) <= tol


def test_verdict_when_plans_differ_on_win(tmp_path):
    """If one plan's hit board loses, the verdict must rank on win probability, not on upgrade odds."""
    def c_hit_loses(doc):
        doc["plans"][2]["on_hit"] = {"units": [{"champion": "TEST_Dummy", "star": 1, "row": 4, "col": 4}]}
        doc["extra_combat_units"] = [str(TEST_UNITS)]
        doc["allow_non_ruleset_units"] = True
    res = run_decision(load_decision(write_decision(tmp_path, c_hit_loses)), trials=400, seed=19, variants=["base"])
    v = res["variants"][0]
    c = plan(res, "base", "C")
    assert c["upgrade"]["p"] > 0.8 and c["win"]["p"] < 0.2  # likeliest upgrade, worst fight
    assert "C" not in v["indistinguishable_on_win"]
    assert any("Plans C are behind" in line or "behind on win probability" in line for line in v["verdict"])


def test_cli_advise(tmp_path, capsys):
    out_json = tmp_path / "advise.json"
    assert main(["advise", str(DECISION), "--trials", "300", "--seed", "19", "--json", str(out_json)]) == 0
    text = capsys.readouterr().out
    for s in ("Verdict (base)", "Verdict (ahri_contested)", "no combat credit", "Declared fallback",
              "win next fight [95% CI]", "board on hit -> on miss", "Taric 1* + Syndra 2*", "One fight only"):
        assert s in text, s
    doc = json.loads(out_json.read_text(encoding="utf-8"))
    assert doc["trials_per_plan"] == 300 and [v["name"] for v in doc["variants"]] == ["base", "ahri_contested"]
    # existing commands still work
    assert main(["upgrade", str(ROOT / "matchups" / "ahri_upgrade_vs_karthus2.json"), "--trials", "20",
                 "--no-sensitivity"]) == 0


def test_verdict_prefers_win_probability_over_upgrade_odds(tmp_path):
    """C upgrades most often, but if A's and C's miss boards lose, B gives the best chance to win."""
    def b_only_safe(doc):
        for i in (0, 2):
            doc["plans"][i]["on_miss"] = {"units": [{"champion": "TEST_Dummy", "star": 1, "row": 4, "col": 4}]}
        doc["extra_combat_units"] = [str(TEST_UNITS)]
        doc["allow_non_ruleset_units"] = True
    res = run_decision(load_decision(write_decision(tmp_path, b_only_safe)), trials=400, seed=19, variants=["base"])
    v = res["variants"][0]
    b, c = plan(res, "base", "B"), plan(res, "base", "C")
    assert c["upgrade"]["p"] > b["upgrade"]["p"] and b["win"]["p"] > c["win"]["p"]
    assert v["indistinguishable_on_win"] == ["B"]
    assert v["verdict"][0].startswith("Plan B (Save, level to 8")
    assert "the best win chance" in "; ".join(v["explanations"]["B"]["gains"])
