"""Live timing profile: Requiem impact at mana spend + 0.90 s, everything else on the original assumptions."""

import math

import pytest

from tft_set19 import balance
from tft_set19.advisor import FightCache, load_decision, run_decision
from tft_set19.combat.board import board_from_dict, load_board
from tft_set19.combat.data import CombatDataError, load_rules, load_units
from tft_set19.combat.sim import Fight, run_fight

from .conftest import ROOT

BOARDS = ROOT / "boards"
TEST_UNITS = ROOT / "tests" / "fixtures" / "combat_test_units.json"
CONTROL = ROOT / "decisions" / "constructed" / "hold_vs_roll_neeko2.json"


def units():
    u = load_units()
    u.update(load_units(TEST_UNITS))
    return u


def ev(res, kind, actor):
    return [e for e in res.trace if e["kind"] == kind and e.get("actor") == actor]


def test_profiles_load_and_unknown_profile_is_refused():
    r = load_rules()
    assert r.timing_profile == "original" and r.requiem_impact_after_spend is None
    live = r.with_timing_profile("live")
    assert live.requiem_impact_after_spend == 0.90 and live.cast_time == r.cast_time and live.mana_lock == r.mana_lock
    with pytest.raises(CombatDataError):
        r.with_timing_profile("fast")


def test_live_requiem_lands_090_s_after_mana_spend():
    """Karthus 1-star against a tanky dummy: every ordinary Requiem deals its damage exactly 0.90 s after the spend."""
    u = units()
    from tft_set19.combat.data import apply_unit_assumptions
    u = apply_unit_assumptions(u, {"TEST_Dummy.hp": 1e6})
    rules = load_rules().with_overrides({"crit_chance": 0.0}).with_timing_profile("live")
    res = run_fight(board_from_dict({"name": "d", "units": [{"champion": "TEST_Dummy", "row": 4, "col": 4}]}),
                    board_from_dict({"name": "k", "units": [{"champion": "DA_Karthus19", "row": 1, "col": 4}]}),
                    u, rules, trace=True)
    spends = [e["t"] for e in ev(res, "cast_start", "red:Karthus1*")]
    hits = [e["t"] for e in ev(res, "damage", "red:Karthus1*") if e["source"] == "requiem"]
    assert len(spends) >= 3 and len(hits) == len(spends)
    assert all(math.isclose(h - s, 0.90, abs_tol=1e-9) for s, h in zip(spends, hits))
    unlocks = [e["t"] for e in ev(res, "action_unlock", "red:Karthus1*")]
    assert all(math.isclose(x - s, rules.cast_time, abs_tol=1e-9) for s, x in zip(spends, unlocks))


def test_live_keeps_attack_lock_mana_lock_and_recast_delay():
    """Taric + Ahri 2-star vs Karthus 3-star, trial 0 (the shipped close fight)."""
    u = load_units()
    blue, red = load_board(BOARDS / "blue_taric1_ahri2.json"), load_board(BOARDS / "red_karthus3.json")
    live = load_rules().with_timing_profile("live")
    res = run_fight(blue, red, u, live, seed=19, trial=0, trace=True)
    k = "red:Karthus3*"
    spend = ev(res, "cast_start", k)[0]
    assert (spend["t"], spend["action_unlock_at"], spend["impact_at"]) == (6.0, 6.5, 6.9)
    # attack lock ends at the cast time: Karthus attacks at 6.667 s, before his Requiem lands
    assert any(6.5 <= e["t"] < 6.9 for e in ev(res, "attack", k))
    impact = ev(res, "impact", k)[0]
    assert impact["t"] == 6.9 and impact["target"] == "blue:Taric1*"
    # the on-kill recast keeps the original cast-time delay after the killing impact
    recast = [e for e in ev(res, "cast_start", k) if e.get("detail", "").startswith("recast")][0]
    assert recast["t"] == 6.9 and recast["resolves_at"] == 7.4
    # mana lock: the cast-time end + 1 s rule, unchanged by the later impact
    f = Fight(blue, red, u, live, seed=19, trial=0)
    kar = [x for x in f.fighters if x.team == "red"][0]
    f.t = 0.0
    kar.mana = kar.mana_max
    f.start_cast(kar)
    assert kar.cast_end == pytest.approx(0.5) and kar.mana_blocked_until == pytest.approx(1.5)
    assert f.pending and f.pending[0][0] == pytest.approx(0.9)


def test_original_profile_reproduces_previous_engine():
    """Selecting 'original' explicitly gives the same fights as before the profile existed (shipped regressions)."""
    u = load_units()
    blue = load_board(BOARDS / "blue_taric1_ahri2.json")
    for redf, dur in (("red_karthus3.json", 15.5), ("red_karthus2.json", 10.5)):
        a = run_fight(blue, load_board(BOARDS / redf), u, load_rules(), seed=19, trial=0, trace=True)
        b = run_fight(blue, load_board(BOARDS / redf), u, load_rules().with_timing_profile("original"), seed=19,
                      trial=0, trace=True)
        assert a.trace == b.trace and a.duration == dur
    dec = load_decision(ROOT / "decisions" / "midgame_ahri_syndra.json")
    x = run_decision(dec, trials=200, seed=19, variants=["base"])
    y = run_decision(dec, trials=200, seed=19, variants=["base"], timing_profile="original")
    assert x["variants"][0]["plans"] == y["variants"][0]["plans"]


def test_no_karthus_control_is_identical_under_both_profiles():
    dec = load_decision(CONTROL)
    o = run_decision(dec, trials=300, seed=19, variants=["base"], timing_profile="original")
    l = run_decision(dec, trials=300, seed=19, variants=["base"], timing_profile="live")
    assert o["variants"][0]["_per_trial"] == l["variants"][0]["_per_trial"]


def test_cache_key_includes_profile():
    dec = load_decision(CONTROL)
    cache = FightCache(dec, load_units(), load_rules().with_timing_profile("live"), 19)
    cache.fight(dec.plans[0].miss, 0)
    # the key carries the timing profile and the balance version's hash (launch by default)
    assert list(cache.cache)[0][0] == ("live", balance.identity(balance.LAUNCH)["balance_sha256"])
    dec2 = FightCache(dec, balance.apply(load_units(), "19.1-2026-12-02"), load_rules().with_timing_profile("live"),
                      19, "19.1-2026-12-02")
    dec2.fight(dec.plans[0].miss, 0)
    assert list(dec2.cache)[0][0] != list(cache.cache)[0][0] and list(dec2.cache)[0][1:] == list(cache.cache)[0][1:]


def test_continuous_regen_matches_launch_footage():
    """Itemless Draven at +2 mana/s: 18 -> 19 in 31 frames at 60 fps; Karthus at +4 mana/s: 20 -> 21 -> 22 in 14 and
    16 frames. Continuous regeneration predicts one displayed point every 30 and 15 frames. The integer display is
    read on frame boundaries, so each observed interval can differ from the true one by up to one frame."""
    u = units()
    for rate, observed in ((2.0, [31]), (4.0, [14, 16])):
        rules = load_rules().with_overrides({"caster_regen": rate, "crit_chance": 0.0})
        f = Fight(board_from_dict({"name": "a", "units": [{"champion": "DA_19_Ahri", "row": 4, "col": 4}]}),
                  board_from_dict({"name": "d", "units": [{"champion": "TEST_Dummy", "row": 1, "col": 4}]}), u, rules)
        ahri = f.fighters[0]
        crossings, last = [], 0
        for frame in range(1, 61):  # 1 s at 60 fps, before Ahri's first attack (1.25 s)
            f.advance_mana(frame / 60)
            shown = math.floor(ahri.mana + 1e-9)
            if shown > last:
                crossings.append(frame)
                last = shown
        intervals = [b - a for a, b in zip(crossings, crossings[1:])]
        assert set(intervals) == {round(60 / rate)}
        assert all(abs(o - 60 / rate) <= 1 for o in observed)
