"""Launch-day round observations (research/rounds-19.1) replayed through the episode's code paths."""

import json

import pytest

from tft_set19.cli import main
from tft_set19.episode import EpisodeError
from tft_set19.launch_rounds import DEFAULT_RECORD, checkpoint_episode, load_record, run_checks, supply_offers
from tft_set19.ruleset import load_ruleset


@pytest.fixture(scope="module")
def res():
    return run_checks()


def rows(res, check, field=None):
    return [r for r in res["rows"] if r["check"] == check and (field is None or r["field"] == field)]


def test_every_direct_observation_matches(res):
    bad = [r for r in res["rows"] if r["kind"] == "direct" and r["status"] != "match"]
    assert bad == [] and res["direct"]["total"] == 82


def test_buy_xp_costs_4_gold_for_4_xp_and_keeps_the_shop(res):
    deltas = [(r["observed"], r["model"]) for r in rows(res, "buy_xp", "gold change")]
    assert deltas == [(-4, -4), (-4, -4)]
    assert [r["model"] for r in rows(res, "buy_xp", "xp")] == [44, 48]
    assert all(r["model"] == ["DA_Swain19", None, "DA_Xayah19", "DA_Lux19", "DA_Syndra19"]
               for r in rows(res, "buy_xp", "shop unchanged (same five positions)"))


def test_paid_refresh_costs_2_and_regenerates_five_offers_only_when_paid(res):
    assert [r["model"] for r in rows(res, "paid_refresh", "gold")] == [5, 5, 3]
    assert [r["model"] for r in rows(res, "paid_refresh", "offer identities changed")] == [True, False, True]
    assert all(r["model"] == [1, 2, 3, 4, 5] for r in rows(res, "paid_refresh", "occupied slots")[1:])
    assert rows(res, "paid_refresh", "Buy XP available at 3 gold")[0]["model"] is False


def test_hp_paths_apply_each_fight_once_through_save_and_restore(res):
    hp = {r["where"]: r["model"] for r in rows(res, "hp_path", "HP after restore + round start")}
    assert hp == {"match A 4-5": 66, "match A 4-6": 66, "match B 4-5": 79, "match B 4-6": 71}


def test_boundaries_add_2_xp_and_leave_hp_and_streak(res):
    assert [r["model"] for r in rows(res, "boundary", "XP change (auto XP)")] == [2, 2, 2, 2]
    assert all(r["status"] == "match" for r in rows(res, "boundary", "streak unchanged at the boundary"))


def test_net_gold_is_compared_only_as_a_labelled_decomposition(res):
    cur = rows(res, "boundary", "net visible gold change")
    prev = rows(res, "boundary", "net visible gold change, previous streak table")
    assert all(r["kind"] == "assumed decomposition" for r in cur)
    assert [r["observed"] for r in cur] == [7, 6, 10, 11] and all(r["status"] == "match" for r in cur)
    # the previous streak table (length 2 pays 0) misses both length-2 boundaries by exactly 1 gold
    assert [r["observed"] - r["model"] for r in prev] == [1, 0, 0, 1]


def test_hud_shop_odds_match_the_ruleset():
    """Odds bars read (by Claude) from research/rounds-19.1/paid-actions.png: level 8 and level 9 HUD rows."""
    rs = load_ruleset()
    assert rs.shop_odds[8] == (15, 20, 32, 30, 3)
    assert rs.shop_odds[9] == (10, 17, 25, 33, 15)


def test_supplied_offers_keep_copy_accounting_exact():
    ep = checkpoint_episode("4-6", level=9, xp=2, gold=7, hp=50, streak={"type": "win", "length": 2})
    supply_offers(ep, [1, 2, 4, 5])
    assert ep.snapshot()["shop"][2] is None and ep.shop.conservation_errors() == []


def test_cli_and_record_check(tmp_path, capsys):
    out = tmp_path / "checks.json"
    assert main(["rounds-observed", "--json", str(out)]) == 0
    assert "Direct checks: 82 of 82 match" in capsys.readouterr().out
    assert json.loads(out.read_text(encoding="utf-8"))["direct"] == {"match": 82, "total": 82}
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({**load_record(DEFAULT_RECORD), "mode": "other"}), encoding="utf-8")
    with pytest.raises(EpisodeError):
        load_record(bad)
