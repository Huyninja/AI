"""Combat engine: hand-calculated duel, mechanics regressions, data provenance and the CLI."""

import json
import math
from dataclasses import replace

import pytest

from tft_set19.cli import main
from tft_set19.combat.board import board_from_dict, hex_distance, load_board, to_global
from tft_set19.combat.compare import compare, load_matchup
from tft_set19.combat.data import (
    MissingData, apply_unit_assumptions, load_rules, load_units, rules_document,
)
from tft_set19.combat.sim import Fight, NotModeled, UnresolvedRule, _scaled, run_fight
from tft_set19.ruleset import load_ruleset

from .conftest import ROOT

TEST_UNITS = ROOT / "tests" / "fixtures" / "combat_test_units.json"
BOARDS = ROOT / "boards"
MATCHUPS = ROOT / "matchups"
AHRI, TARIC, NEEKO, KARTHUS, SYNDRA = "DA_19_Ahri", "DA_Taric19", "DA_Neeko19", "DA_Karthus19", "DA_Syndra19"


def units(**assume):
    u = load_units()
    u.update(load_units(TEST_UNITS))
    return apply_unit_assumptions(u, assume or None)


def nocrit():
    return load_rules().with_overrides({"crit_chance": 0.0})


def board(*specs):
    return board_from_dict({"name": "t", "units": [
        {"champion": c, "star": s, "row": r, "col": col, "slot": slot} for c, s, r, col, slot in specs
    ]})


def events(res, kind, actor=None):
    return [e for e in res.trace if e["kind"] == kind and (actor is None or e.get("actor") == actor)]


# ---------------------------------------------------------------------------
# Data provenance
# ---------------------------------------------------------------------------

def test_unit_records_carry_sources_and_match_data_dragon():
    u = load_units()
    rs = load_ruleset()
    for uid, tpl in u.items():
        assert uid in rs.champions and rs.champions[uid].price == tpl.cost  # keyed by Riot ID
    a = u[AHRI]
    assert (a.stats["hp"], a.stat_status["hp"]) == (850, "agree")
    assert (a.stats["ad"], a.stat_status["ad"]) == (30, "agree")
    assert (a.stats["attack_speed"], a.stat_status["attack_speed"], a.stat_alternatives["attack_speed"]) == (
        0.8, "client_transcription", (0.85,))
    s = u[SYNDRA]
    assert (s.stats["ad"], s.stat_status["ad"], s.role) == (30, "client_transcription", "Magic Caster")
    assert not s.missing_fields()


def test_rules_carry_status_and_sources():
    doc = rules_document()["rules"]
    assert doc["mana_per_attack"]["status"] == "documented" and doc["mana_per_attack"]["value"]["Caster"] == 7
    assert doc["star_hp_multiplier"]["status"] == "historical_carry_forward"
    assert doc["first_attack_delay"]["status"] == "assumption"
    assert doc["cast_time"]["status"] == "assumption"
    assert all(r["status"] in ("documented", "historical_carry_forward", "community", "assumption") for r in doc.values())


# ---------------------------------------------------------------------------
# Geometry and star scaling
# ---------------------------------------------------------------------------

def test_hex_geometry_of_shipped_boards():
    taric, ahri, neeko = to_global("blue", 1, 4), to_global("blue", 4, 4), to_global("red", 1, 4)
    assert (taric, ahri, neeko) == ((3, 3), (0, 3), (4, 3))
    assert hex_distance(taric, neeko) == 1 and hex_distance(ahri, neeko) == 4 and hex_distance(ahri, taric) == 3
    assert to_global("red", 4, 1) == (7, 6)  # red's back-left corner is blue's far right
    for c in range(1, 8):  # the two front rows touch
        assert min(hex_distance(to_global("blue", 1, c), to_global("red", 1, k)) for k in range(1, 8)) == 1


def test_star_scaling_hp_x1_8_ad_x1_5_abilities_per_star():
    u = units()
    for star, hp, ad in ((1, 850, 30), (2, 1530, 45), (3, 2754, 67.5)):
        st = _scaled(u[AHRI], star, nocrit())
        assert math.isclose(st["hp"], hp) and math.isclose(st["ad"], ad)
        assert st["armor"] == 40 and st["mana_max"] == 30  # only HP and AD scale with stars
        assert u[AHRI].ability_params["foxfire_damage"][star - 1] == (28, 42, 400)[star - 1]
    f = Fight(board((AHRI, 2, 4, 4, "c")), board(("TEST_Dummy", 1, 1, 4, "d")), u, nocrit()).fighters[0]
    assert (f.hp, f.max_hp, f.ad) == (1530, 1530, 45)


# ---------------------------------------------------------------------------
# Hand-calculated duel
# ---------------------------------------------------------------------------

def test_hand_calculated_duel_ahri_1star_vs_dummy():
    """Ahri 1-star (AD 30, AS 0.8, mana 0/30, Caster: 7 per attack + 2/s) vs a dummy (650 HP, armor 20, MR 30)
    that never acts. Crits off, cast time 0.5 s, mana lock 1 s after the cast, overflow carried.

    P = 1.25 s. One attack deals 25 damage and one fox-fire deals 28 * 100/130.
    The first three attacks grant 21 mana. Passive regeneration fills the remaining 9 by 4.5 s.
    Cast 1 resolves at 5 s with six fox-fires before attack 4 at that same instant. Mana locks until 6 s.
    By 10 s four more attacks and four seconds of regeneration yield 36 mana. Cast 2 retains 6 overflow.
    Cast 2 resolves at 10.5 s with eight fox-fires. Mana locks until 11.5 s, covering the attack at 11.25.
    At 15 s, 6 overflow + 7 regeneration + 21 from three attacks gives 34. Cast 3 kills at 15.5 s.
    """
    u = units()
    res = run_fight(board((AHRI, 1, 4, 4, "carry")), board(("TEST_Dummy", 1, 1, 4, "dummy")), u, nocrit(), trace=True)
    P = 1.25
    ff = 28 * 100 / 130
    casts = events(res, "cast_start", "blue:Ahri1*")
    assert [round(e["t"], 4) for e in casts] == [4.5, round(5 + 4 * P, 4), round(5 + 8 * P, 4)]
    assert math.isclose(casts[1]["mana_after"], 2 * (5 + 4 * P - 6) + 28 - 30, abs_tol=1e-3)
    assert [e["detail"] for e in events(res, "ability", "blue:Ahri1*")] == [
        "launch 6 fox-fires", "launch 8 fox-fires", "launch 10 fox-fires"]
    hp = [e["hp_after"] for e in events(res, "damage", "blue:Ahri1*")]
    assert hp[:3] == [625.0, 600.0, 575.0]
    assert math.isclose(hp[8], 575 - 6 * ff, abs_tol=1e-3)           # after cast 1
    assert math.isclose(hp[9], 575 - 6 * ff - 25, abs_tol=1e-3)      # simultaneous attack 4
    assert math.isclose(hp[-1], 0.0)
    assert res.winner == "blue" and res.end_reason == "elimination"
    assert math.isclose(res.duration, 5 + 8 * P + 0.5, abs_tol=1e-4)
    mana_gain_in_lock = [e for e in events(res, "mana", "blue:Ahri1*") if 5.0 <= e["t"] < 6.0]
    assert mana_gain_in_lock == []  # the attack at 5.0 s grants nothing: mana lock


# ---------------------------------------------------------------------------
# Mechanics used by the example
# ---------------------------------------------------------------------------

def test_tank_mana_from_damage_and_taric_shield():
    """Taric (Tank: 5 per attack, 1% pre + 3% post of damage taken) vs a 50-AD, 1.0-AS hitter with 0 armor/MR."""
    u = units(**{"TEST_Hitter.ad": 50})
    res = run_fight(board((TARIC, 1, 1, 4, "front")), board(("TEST_Hitter", 1, 1, 4, "hitter")), u, nocrit(), trace=True)
    dmg_mana = [e["gain"] for e in events(res, "mana", "blue:Taric1*") if e["source"] == "damage taken"]
    assert dmg_mana and all(math.isclose(g, 0.01 * 50 + 0.03 * 50 * 100 / 140, abs_tol=1e-3) for g in dmg_mana)
    atk_mana = [e["gain"] for e in events(res, "mana", "blue:Taric1*") if e["source"] == "attack"]
    assert atk_mana and set(atk_mana) == {5}
    shields = events(res, "shield", "blue:Taric1*")
    assert shields and shields[0]["amount"] == 275 and math.isclose(shields[0]["expires"] - shields[0]["t"], 4.0)
    hits = [e for e in events(res, "damage", "red:Hitter1*")]
    t0, t1 = shields[0]["t"], shields[0]["expires"]
    absorbed_in = sum(e["absorbed"] for e in hits if t0 < e["t"] < t1)
    absorbed_after = sum(e["absorbed"] for e in hits if e["t"] > t1 and e["t"] < t1 + 0.9)
    assert 0 < absorbed_in <= 275 + 1e-6 and absorbed_after == 0


def test_ahri_foxfires_grow_to_14_then_flow_heart_and_split():
    u = units(**{"TEST_Dummy.hp": 1e6})
    for star in (1, 2):
        res = run_fight(board((AHRI, star, 4, 4, "c")), board(("TEST_Dummy", 1, 1, 4, "d")), u, nocrit(), trace=True)
        label = f"blue:Ahri{star}*"
        states = [e.get("foxfires") for e in events(res, "ability_state", label)]
        assert states[:5] == [8, 10, 12, 14, 14]
        flow = [e for e in events(res, "ability", label) if e["detail"].startswith("flow")]
        assert flow and flow[0]["heart"] == (235, 350)[star - 1] and flow[0]["per_hit"] == (28, 42)[star - 1]
        resolves = [e["t"] for e in events(res, "cast_resolve", label)]
        fifth = [e for e in events(res, "damage", label) if e["t"] == resolves[4]]
        assert [e["source"] for e in fifth] == ["heart"] + ["fox-fire"] * 14  # single enemy: all 14 on the target


def test_neeko_three_streams_and_karthus_recast():
    u = units(**{"TEST_Dummy.hp": 1e6})
    res = run_fight(board(("TEST_Dummy", 1, 1, 4, "d")), board((NEEKO, 2, 1, 4, "n")), u, nocrit(), trace=True)
    first = [e for e in events(res, "damage", "red:Neeko2*") if e["source"] == "confetti stream"][:3]
    assert len(first) == 3 and all(e["raw"] == 105 for e in first) and len({e["t"] for e in first}) == 1
    # Karthus 3-star: 1000 magic at Taric (MR 40) = 714 > 700 HP kills, then recasts 700 at Ahri
    res = run_fight(load_board(BOARDS / "blue_taric1_ahri1.json"), load_board(BOARDS / "red_karthus3.json"),
                    load_units(), nocrit(), trace=True)
    req = [e for e in events(res, "damage", "red:Karthus3*") if e["source"].startswith("requiem")]
    assert req[0]["target"] == "blue:Taric1*" and req[0]["raw"] == 1000
    assert req[1]["target"] == "blue:Ahri1*" and math.isclose(req[1]["raw"], 700)
    assert math.isclose(req[1]["t"] - req[0]["t"], load_rules().cast_time)


def test_targeting_role_tiebreak_and_refusals():
    u = units()
    # equidistant Tank (Taric) and Caster (Neeko): the Tank is chosen (15.1 role priority)
    f = Fight(board((AHRI, 1, 4, 4, "c")), board((TARIC, 1, 1, 4, "t"), (NEEKO, 1, 1, 3, "n")), u, nocrit())
    assert f.acquire_target(f.fighters[0]).template.id == TARIC
    # two equidistant Casters: no published tie-break -> refuse
    f = Fight(board((AHRI, 1, 4, 4, "c")), board((NEEKO, 1, 1, 4, "n"), (KARTHUS, 1, 1, 3, "k")), u, nocrit())
    with pytest.raises(UnresolvedRule):
        f.acquire_target(f.fighters[0])
    # a melee unit whose nearest enemy is out of range would have to move -> refuse
    with pytest.raises(NotModeled, match="move"):
        run_fight(board((TARIC, 1, 1, 1, "t")), board((NEEKO, 1, 1, 1, "n")), u, nocrit())


def test_active_trait_boards_are_refused():
    u = units()
    with pytest.raises(NotModeled, match="K/DA"):  # a lone 3-star Ahri reaches K/DA (3 star levels)
        Fight(board((AHRI, 3, 4, 4, "c")), board(("TEST_Dummy", 1, 1, 4, "d")), u, nocrit())
    with pytest.raises(NotModeled, match="Choreographer"):
        Fight(board((AHRI, 1, 4, 4, "c"), (SYNDRA, 1, 4, 3, "s")), board(("TEST_Dummy", 1, 1, 4, "d")),
              u, nocrit())


def test_timeout_has_no_winner():
    u = units()
    res = run_fight(board(("TEST_Dummy", 1, 4, 4, "a")), board(("TEST_Dummy", 1, 1, 4, "b")), u, nocrit())
    assert res.winner is None and res.end_reason == "timeout" and res.duration == 60.0


# ---------------------------------------------------------------------------
# Missing values, overrides and Syndra's bounce target
# ---------------------------------------------------------------------------

def test_missing_fields_are_named_and_explicit_replacements_are_reported():
    m = load_matchup(MATCHUPS / "syndra_upgrade_vs_neeko2.json")
    incomplete = load_units()
    s = incomplete[SYNDRA]
    incomplete[SYNDRA] = replace(s, role=None, stats={**s.stats, "ad": None})
    with pytest.raises(MissingData) as e:
        compare(m, incomplete, load_rules(), rules_document(), trials=2, seed=1, sensitivity=False)
    assert [x.split(" ")[0] for x in e.value.missing] == ["DA_Syndra19.ad", "DA_Syndra19.role"]
    assumed = apply_unit_assumptions(incomplete, {"DA_Syndra19.ad": 40, "DA_Syndra19.role": "Magic Caster"})
    res = compare(m, assumed, load_rules(), rules_document(), trials=5, seed=1, sensitivity=False)
    assert res["assumed_unit_values"] == ["DA_Syndra19.ad=40", "DA_Syndra19.role=Magic Caster"]


def test_syndra_still_refuses_ambiguous_bounce_targets():
    with pytest.raises(UnresolvedRule, match="behind"):  # a second enemy makes the bounce target undefined
        run_fight(board((SYNDRA, 1, 4, 4, "s")), board((NEEKO, 1, 1, 4, "n"), ("TEST_Hitter", 1, 2, 4, "h")),
                  units(), nocrit())


# ---------------------------------------------------------------------------
# Randomness, reproducibility and the shipped comparison
# ---------------------------------------------------------------------------

def test_both_arms_read_the_same_crit_streams():
    u = load_units()
    blue = load_board(BOARDS / "blue_taric1_ahri1.json")
    red = load_board(BOARDS / "red_neeko2.json")
    two = blue.replace_slot("carry", blue.slot("carry").with_star(2))
    for trial in range(5):
        a = Fight(blue, red, u, load_rules(), seed=7, trial=trial)
        b = Fight(two, red, u, load_rules(), seed=7, trial=trial)
        for fa, fb in zip(a.fighters, b.fighters):
            assert [fa.crit.next_crit() for _ in range(40)] == [fb.crit.next_crit() for _ in range(40)]
    x = Fight(blue, red, u, load_rules(), seed=7, trial=0).fighters[0]
    y = Fight(blue, red, u, load_rules(), seed=7, trial=1).fighters[0]
    assert [x.crit.next_crit() for _ in range(40)] != [y.crit.next_crit() for _ in range(40)]


def test_same_seed_reproducible_and_no_crit_is_deterministic():
    m = load_matchup(MATCHUPS / "ahri_upgrade_vs_neeko2.json")
    u, r, d = load_units(), load_rules(), rules_document()
    a = compare(m, u, r, d, trials=60, seed=3, sensitivity=False)
    b = compare(m, u, r, d, trials=60, seed=3, sensitivity=False)
    a.pop("runtime_seconds"), b.pop("runtime_seconds")
    assert a == b and not a["deterministic"]
    c = compare(m, u, r.with_overrides({"crit_chance": 0.0}), d, trials=20, seed=3, sensitivity=False)
    assert c["deterministic"] and all(c["arms"][s]["distinct_outcomes"] == 1 for s in ("1", "2"))


def test_shipped_matchup_regression():
    u, r = load_units(), load_rules()
    blue = load_board(BOARDS / "blue_taric1_ahri1.json")
    red = load_board(BOARDS / "red_neeko2.json")
    one = run_fight(blue, red, u, r, seed=19, trial=0)
    two = run_fight(blue.replace_slot("carry", blue.slot("carry").with_star(2)), red, u, r, seed=19, trial=0)
    assert (one.winner, one.duration) == ("blue", 10.7692)
    assert (two.winner, two.duration) == ("blue", 10.5)
    det1 = run_fight(blue, red, u, nocrit())
    assert (det1.winner, det1.duration) == ("blue", 12.3077)


def test_cli_fight_and_upgrade(tmp_path, capsys):
    trace = tmp_path / "t.json"
    assert main(["fight", str(BOARDS / "blue_taric1_ahri1.json"), str(BOARDS / "red_neeko2.json"),
                 "--seed", "19", "--trace", "--trace-json", str(trace)]) == 0
    out = capsys.readouterr().out
    assert "Winner: blue | duration 10.7692 s" in out and "Surviving units:" in out and "Full event trace" in out
    doc = json.loads(trace.read_text(encoding="utf-8"))
    assert doc["winner"] == "blue" and any(e["kind"] == "death" for e in doc["trace"])
    assert main(["upgrade", str(MATCHUPS / "ahri_upgrade_vs_neeko2.json"), "--trials", "40"]) == 0
    out = capsys.readouterr().out
    assert "1-star" in out and "2-star" in out and "Sensitivity" in out and "varies across trials" in out
    assert main(["upgrade", str(MATCHUPS / "syndra_upgrade_vs_neeko2.json"), "--trials", "5"]) == 0
    out = capsys.readouterr().out
    assert "blue:Syndra2*" in out and "ASSUMED unit values" not in out
    assert main(["upgrade", str(MATCHUPS / "syndra_upgrade_vs_neeko2.json"), "--trials", "5", "--no-sensitivity",
                 "--assume", "DA_Syndra19.ad=40", "--assume", "DA_Syndra19.role=Magic Caster"]) == 0
    assert "ASSUMED unit values" in capsys.readouterr().out
