"""flex-v2: the six PR #9 corrections (evidence of 2026-12-03). Each test names the regression it catches."""

import copy
import dataclasses
import json

import pytest

from tft_set19 import corrections_v2 as C
from tft_set19 import four_unit as F1
from tft_set19 import four_unit_v2 as V
from tft_set19.combat.flex2 import Unsupported, cone_hits, durability_at, resolve_traits

from .conftest import ROOT

EXP = "flex-v2-experimental"


def fixture(name):
    return C.load_fixture(name)


def ev(trace, kind, **match):
    return [e for e in trace if e["kind"] == kind and all(e.get(k) == v for k, v in match.items())]


# ---- control, evidence, catalog ------------------------------------------------------------------------

def test_v2_control_reproduces_flex_v1_experimental_event_for_event():
    """Catches: the v2 engine changing any v1 behaviour when every correction is switched off."""
    A, B = F1.load_board("taric_front"), F1.load_board("annie_front")
    for sd in range(940000, 940012):
        for x, y in ((A, B), (B, A), (B, B)):
            a = F1.fight(x, y, seed=sd, profile_name="flex-v1-experimental", trace=True)
            b = V.fight(x, y, seed=sd, profile_name="flex-v2-x-none", trace=True)
            assert a["trace"] == b["trace"] and a["units"] == b["units"], (sd, x["name"], y["name"])


def test_v1_profiles_and_published_hashes_are_unchanged():
    """Catches: a v2 edit leaking into a v1 source file or profile (v1 replays embed these hashes)."""
    assert F1.profile("flex-v1")["sha256"] == "09fabf3ec9eb0ebf7b63ecaa2fd66d96cc9bec8e9d4441ef278e303d0ef7eb8d"
    assert F1.profile("flex-v1-experimental")["sha256"] == \
        "d7f2b4702d663d73492d5fa13f2d61b70e6d3731d3d94fe1bff56f740f440649"


def test_evidence_file_is_offline_and_covers_the_six_questions():
    """Catches: an evidence item dropped or a provenance/status field missing."""
    doc = json.loads((ROOT / "research/evidence/set19_evidence_2026-12-03.json").read_text(encoding="utf-8"))
    items = doc["items"]
    for k in ("movement", "annie", "arcanist", "juggernaut", "event_order", "board_allowance", "ionic_spark"):
        assert k in items
    assert items["movement"]["observation"]["turn_to_stop_frames"] == 40
    assert items["annie"]["fields"]["cone_damage"]["conflict"]["wiki_extract"] == [325, 375, 525]
    assert items["annie"]["fields"]["wound"]["status"] == "inference"
    assert items["ionic_spark"]["members"]["value"] == ["DA_Annie19", "DA_Elise19", "DA_Yunara19"]


def test_trait_catalog_gives_every_pinned_trait_id_a_status():
    """Catches: a Standard19 trait id with no catalog entry, or an implemented trait without an implementation."""
    ids = set(json.loads((ROOT / "research/riot-16.23.1/tft-trait.json").read_text(encoding="utf-8"))["data"])
    cat = V.catalog()["traits"]
    assert set(cat) == ids and len(ids) == 50
    assert all(e["status"] in ("identity_only", "implemented_experimental", "registered_inactive_only") for e in cat.values())
    impl = set(V.profile(EXP)["traits"]["implementations"])
    assert {t for t, e in cat.items() if e["status"] != "identity_only"} == impl
    assert cat["DA_IonicSpark19"]["breakpoints"] == [3, 5, 7] and cat["DA_IonicSpark19"]["prismatic"]["quest_gated"]


# ---- 1. movement ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("profile,two_steps", [("flex-v2-x-none", 1.0), ("flex-v2-x-movement", 0.6667)])
def test_two_unobstructed_steps_take_two_step_times(profile, two_steps):
    """Catches: a step rate other than the profile's (0.5 published, 1/3 observed)."""
    r = C.run(C.build(fixture("two_step_walk"), profile))
    starts = [e["t"] for e in ev(r["trace"], "move_start", unit="blue:DA_Taric19")]
    arrive = [e["t"] for e in ev(r["trace"], "move", unit="blue:DA_Taric19")]
    assert starts[0] == 0.0 and len(arrive) == 2 and arrive[1] - starts[0] == pytest.approx(two_steps, abs=1e-4)


def test_first_move_delay_is_separate_from_traversal():
    """Catches: a first-move delay folded into the step time (or ignored)."""
    f = C.build(fixture("two_step_walk"), "flex-v2-x-movement")
    f.flex = dataclasses.replace(f.flex, first_move_delay=0.25)
    for u in f.fighters:
        u.state["move_ready"] = 0.25
    r = C.run(f)
    starts = [e["t"] for e in ev(r["trace"], "move_start", unit="blue:DA_Taric19")]
    arrive = [e["t"] for e in ev(r["trace"], "move", unit="blue:DA_Taric19")]
    assert starts[0] == 0.25 and arrive[1] - starts[0] == pytest.approx(2 / 3, abs=1e-4)


# ---- 2. Annie ------------------------------------------------------------------------------------------

def annie_run(**setup):
    fx = copy.deepcopy(fixture("annie_cast"))
    for uid, attrs in setup.items():
        fx["setup"].setdefault(uid, {}).update(attrs)
    return C.run(C.build(fx, "flex-v2-x-annie"))["trace"]


def test_annie_two_star_shields_375_and_hits_120_separately_at_100_ap_and_zero_mr():
    """Catches: the wiki's repeated shield triplet used as damage, or shield and damage merged."""
    t = annie_run()
    shield = ev(t, "shield", unit="blue:DA_Annie19")[0]
    hit = ev(t, "damage", source="cone of fire", target_unit="red:near")[0]
    assert shield["amount"] == 375 and shield["expires"] - shield["t"] == 4.0
    assert hit["raw"] == 120 and hit["post"] == 120 and hit["t"] == shield["t"]


def test_annie_scales_with_ap_and_is_mitigated_by_mr_independently():
    """Catches: AP not scaling one of the two numbers, or MR applied to the shield."""
    t = annie_run(**{"blue:DA_Annie19": {"ap": 150}})
    assert ev(t, "shield", unit="blue:DA_Annie19")[0]["amount"] == 562.5
    assert ev(t, "damage", source="cone of fire")[0]["raw"] == 180
    t = annie_run(**{"red:near": {"mr": 50}})
    hit = ev(t, "damage", source="cone of fire")[0]
    assert hit["raw"] == 120 and hit["post"] == pytest.approx(80)
    assert ev(t, "shield", unit="blue:DA_Annie19")[0]["amount"] == 375


def test_burn_deals_four_ten_point_true_ticks_to_a_thousand_hp_target_and_spares_unhit_units():
    """Catches: Burn on magic damage, a wrong tick count, or Burn/Wound on an enemy outside the cone."""
    t = annie_run()
    burn = ev(t, "burn")[0]
    ticks = [e for e in ev(t, "damage", source="burn") if e["t"] <= burn["last_tick"]]
    assert [e["t"] for e in ticks] == [1.5, 2.5, 3.5, 4.5]
    assert all(e["damage_type"] == "true" and e["post"] == 10.0 for e in ticks) and sum(e["post"] for e in ticks) == 40
    assert not [e for e in t if e.get("target") == "red:far" and e["kind"] in ("burn", "wound")]


def test_wound_cuts_a_heal_to_67_and_expires_without_touching_shields():
    """Catches: Wound applied to unhit units, persisting after expiry, or reducing shields."""
    f = C.build(fixture("annie_cast"), "flex-v2-x-annie")
    annie, near, far = (next(u for u in f.fighters if u.uid == k) for k in ("blue:DA_Annie19", "red:near", "red:far"))
    near.hp = far.hp = 500.0
    f.t = 0.5
    f.apply_wound(annie, near, 0.33, 4.0, "inference")
    f.add_shield(near, 100.0, 4.0, "test")
    f.t = 1.0
    assert f.heal(near, near, 100.0, "t") == pytest.approx(67.0)
    assert f.heal(far, far, 100.0, "t") == 100.0
    assert near.shield_total(f.t) == 100.0
    f.t = 4.5
    assert f.heal(near, near, 100.0, "t") == 100.0


def test_reapplied_burn_restarts_and_a_weaker_burn_does_not_replace_a_stronger_one():
    """Catches: Burn stacking, ticking twice per second, or a weaker source overriding a stronger one."""
    f = C.build(fixture("annie_cast"), "flex-v2-x-annie")
    annie, near = (next(u for u in f.fighters if u.uid == k) for k in ("blue:DA_Annie19", "red:near"))
    f.t = 0.5
    f.apply_burn(annie, near, 0.01, 4.0)
    f.t = 2.0
    f.apply_burn(annie, near, 0.01, 4.0)
    assert len(f.dots) == 1 and f.dots[0]["next"] == 3.0 and f.dots[0]["left"] == 4
    f.apply_burn(annie, near, 0.005, 4.0)
    assert f.dots[0]["fraction"] == 0.01


def test_strict_profile_returns_the_unresolved_annie_field_instead_of_a_winner():
    """Catches: strict mode silently using the assumed burn schedule."""
    r = C.run(C.build(fixture("annie_cast"), "flex-v2-strict"))
    assert r["outcome"] == "unsupported"
    assert r["unsupported"]["entity"] == "DA_Annie19" and r["unsupported"]["field"] == "ability.burn_tick_schedule"
    o = V.safe_fight(F1.load_board("annie_front"), F1.load_board("taric_front"), seed=940000, profile_name="flex-v2-strict")
    assert o["outcome"] == "unsupported" and o["winner"] is None and o["end_reason"] == "unsupported"


# ---- 2b. cone geometry -----------------------------------------------------------------------------------

EXPECTED_CONE = {
    "near_target_v1": {"ahead 2", "flank left 1 (60 deg)", "flank right 1 (60 deg)", "edge left 2 (30 deg)",
                       "edge right 2 (30 deg)"},
    "sector60_d2_inclusive": {"ahead 2", "edge left 2 (30 deg)", "edge right 2 (30 deg)"},
    "sector60_d2_exclusive": {"ahead 2"},
    "sector120_d2_inclusive": {"ahead 2", "flank left 1 (60 deg)", "flank right 1 (60 deg)", "edge left 2 (30 deg)",
                               "edge right 2 (30 deg)", "wide left 2 (60 deg)", "wide right 2 (60 deg)"},
    "sector60_d3_inclusive": {"ahead 2", "ahead 3", "edge left 2 (30 deg)", "edge right 2 (30 deg)"},
}


@pytest.mark.parametrize("geom", sorted(EXPECTED_CONE))
def test_cone_shapes_hit_ahead_flanks_and_edges_but_never_behind_and_are_rotation_invariant(geom):
    """Catches: a shape that hits behind Annie, misses straight ahead, or depends on board orientation."""
    g = V.profile(EXP)["cone_geometries"][geom]
    params = V._engine(EXP)[1]["DA_Annie19"].ability_params
    tgt = "target (ahead, 1)"
    seen = 0
    for _name, tf in C.transforms():
        fx = C.cone_fixture(tf=tf)
        if fx is None:
            continue
        p = fx["positions"]
        hit = set(cone_hits(g, fx["caster"], p[tgt], p, params))
        assert hit == EXPECTED_CONE[geom]
        assert "behind 1 (180 deg)" not in hit and "side left 1 (120 deg)" not in hit
        seen += 1
    assert seen == 12


def test_cone_out_of_range_enemy_is_never_hit():
    """Catches: a depth check missing from a shape."""
    labels = {"target": C.D[0], "ahead 4": C._mul(4, C.D[0])}
    fx = C.cone_fixture(labels)
    for name, g in V.profile(EXP)["cone_geometries"].items():
        assert cone_hits(g, fx["caster"], fx["positions"]["target"], fx["positions"], {}) == [], name


def test_strict_refuses_a_cone_whose_candidate_shapes_disagree():
    """Catches: strict mode accepting an assumed shape where the alternatives pick different victims."""
    fx = {"name": "cone", "description": "",
          "blue": {"name": "a", "units": [{"champion": "DA_Annie19", "star": 1, "row": 1, "col": 4}]},
          "red": {"name": "r", "units": [{"champion": "DA_Neeko19", "star": 1, "row": 1, "col": 4, "slot": "t"},
                                         {"champion": "DA_Neeko19", "star": 1, "row": 1, "col": 3, "slot": "flank"}]},
          "setup": {"blue:DA_Annie19": {"mana": 80}}}
    f = C.build(fx, "flex-v2-strict")
    annie = next(u for u in f.fighters if u.team == "blue")
    tgt = next(u for u in f.fighters if u.uid == "red:t")
    with pytest.raises(Unsupported) as exc:
        f.cone_victims(annie, tgt)
    assert exc.value.field == "ability.cone_shape"


# ---- 3. Arcanist and Juggernaut --------------------------------------------------------------------------

def test_arcanist_tiers_two_four_six_give_team_and_member_totals_and_duplicates_count_once():
    """Catches: the old flat +20, team plus member added together, a duplicate counted twice or left unbuffed."""
    rows = {r["distinct_arcanists"]: r for r in C.arcanist_tiers()}
    assert rows[1]["tier"] is None and set(rows[1]["ap"].values()) == {100.0}
    for n, (team, member) in {2: (112, 125), 4: (118, 150), 6: (130, 175)}.items():
        ap = rows[n]["ap"]
        assert rows[n]["tier"] == n
        assert ap["blue:ally"] == team and ap["red:enemy"] == 100
        assert all(ap[f"blue:arc{i}"] == member for i in range(1, n + 1)) and ap["blue:arc1_dup"] == member
    assert rows[3]["tier"] == 2 and rows[5]["tier"] == 4


def test_arcanist_formula_is_visible_at_a_non_100_starting_ap():
    """Catches: an additive/multiplicative switch that cannot be told apart (they agree at 100 AP)."""
    add = C.arcanist_tiers(start_ap=120.0)[1]["ap"]
    mul = C.arcanist_tiers(start_ap=120.0, formula="multiplicative")[1]["ap"]
    assert (add["blue:arc1"], add["blue:ally"]) == (145.0, 132.0)
    assert (mul["blue:arc1"], mul["blue:ally"]) == pytest.approx((150.0, 134.4))
    assert add["red:enemy"] == mul["red:enemy"] == 120.0


def test_arcanist_old_corrected_and_disabled_replays_differ_only_after_the_stat_change():
    """Catches: the trait switch perturbing initiative, crits or anything before the first buffed event."""
    rp = C.arcanist_replay()
    stat = rp["first_changed_stat"]
    assert stat["old (+20, v1)"]["blue:DA_Annie19"] == [100.0, 120.0]
    assert stat["corrected (12/25%)"]["blue:DA_Annie19"] == [100.0, 125.0]
    assert stat["corrected (12/25%)"]["blue:DA_19_Ahri"] == [100.0, 112.0]
    first = rp["pairs"]["old (+20, v1) vs corrected (12/25%)"]["first_changed_event"]
    assert first["a"]["unit"] == "blue:DA_19_Ahri" and first["a"]["per_hit"] == 28.0 and first["b"]["per_hit"] == 31.36


def test_juggernaut_durability_endpoints_intermediate_and_sampling():
    """Catches: the endpoints swapped, a non-monotone curve, or sampling after the hit used silently."""
    assert durability_at((0.18, 0.25), 0.0) == 0.18 and durability_at((0.18, 0.25), 1.0) == 0.25
    assert durability_at((0.18, 0.25), 0.5) == pytest.approx(0.215)
    assert durability_at((0.35, 0.48), 0.5) == pytest.approx(0.415)
    board = {"name": "jugg", "units": [{"champion": "DA_Taric19", "star": 1, "row": 1, "col": 4},
                                       {"champion": "DA_Annie19", "star": 1, "row": 1, "col": 3}]}
    foe = {"name": "foe", "units": [{"champion": "DA_Neeko19", "star": 1, "row": 4, "col": 4}]}
    r = V.fight(board, foe, seed=0, profile_name=EXP, trace=True)
    jug = next(t for t in r["traits"] if t["trait"] == "Juggernaut")
    assert jug["breakpoint"] == 2 and jug["range"] == [0.18, 0.25]
    first = next(e for e in r["trace"] if e["kind"] == "damage" and e.get("target_unit", "").startswith("blue:")
                 and e["source"] != "burn")
    assert first["durability"] == pytest.approx(0.18)
    later = [e for e in r["trace"] if e["kind"] == "damage" and e.get("target_unit", "").startswith("blue:")
             and e.get("durability", 0) > 0.18]
    assert later and all(0.18 < e["durability"] <= 0.25 for e in later)


# ---- 4. event order ---------------------------------------------------------------------------------------

def _outcomes(name, profile, swap=False):
    fx = fixture(name)
    if swap:
        fx = C.swap_fixture(fx)
    return [C.run(C.build(fx, profile, seed=sd)) for sd in range(16)]


@pytest.mark.parametrize("swap", [False, True])
def test_mutual_lethal_has_an_initiative_winner_sequentially_and_is_a_draw_under_simultaneous_damage(swap):
    """Catches: one side always winning a mutual-lethal exchange, or the alternative not resolving both attacks."""
    seq = _outcomes("mutual_lethal", "flex-v2-x-none", swap)
    sim = _outcomes("mutual_lethal", "flex-v2-x-order", swap)
    assert {r["outcome"] for r in seq} == {"blue", "red"}
    assert all(r["outcome"] == "draw" and r["end_reason"] == "mutual_elimination" for r in sim)
    for r in seq:
        assert r["outcome"] == r["initiative"][0].split(":")[0]


@pytest.mark.parametrize("swap", [False, True])
def test_lethal_impact_versus_shield_is_decided_by_initiative_and_both_orders_occur(swap):
    """Catches: a hidden side bias in same-time impact/shield ordering."""
    rs = _outcomes("lethal_impact_vs_shield", "flex-v2-x-none", swap)
    taric_side = "red" if swap else "blue"
    for r in rs:
        shield_first = C._order_key("lethal_impact_vs_shield", r) == "shield before impact"
        assert (r["outcome"] == taric_side) == shield_first
    assert {r["outcome"] for r in rs} == {"blue", "red"}


def test_two_units_claiming_one_hex_never_share_it_and_either_may_win_it():
    """Catches: double occupancy on a contested hex, or the same side always winning the claim."""
    winners = set()
    for swap in (False, True):
        for r in _outcomes("hex_claim", "flex-v2-x-none", swap):
            first = next(e for e in r["trace"] if e["kind"] == "move_start")
            other = [e for e in r["trace"] if e["kind"] == "move_start" and e["t"] == first["t"] and e is not first]
            assert all(e["dest"] != first["dest"] for e in other)
            winners.add(first["unit"].split(":")[0])
    assert winners == {"blue", "red"}


# ---- 5. board allowance -----------------------------------------------------------------------------------

def test_comparison_fixture_boundaries_and_an_open_profile():
    """Catches: the fixture's 17-gold/2-star/1-Belt/4-unit limits leaking into a profile without the fixture, or
    one violated limit masking another."""
    al = C.allowance()
    exp, open_ = al[EXP]["cases"], al["flex-v2-open"]["cases"]
    assert exp["taric_front (14 gold)"]["unit_gold"] == 14
    assert exp["annie_front (17 gold, at the ceiling)"]["unit_gold"] == 17
    for k, msg in (("18 gold", "18 gold exceeds the ceiling 17"), ("third two-star", "3 two-star units"),
                   ("second Belt", "2 Belts"), ("fifth unit", "5 units")):
        case = next(v for n, v in exp.items() if n.startswith(k))
        assert not case["accepted"] and len(case["reasons"]) == 1 and msg in case["reasons"][0]
        assert next(v for n, v in open_.items() if n.startswith(k))["accepted"]
    assert al["flex-v2-open"]["fixture"] is None


# ---- 6. Ionic Spark ---------------------------------------------------------------------------------------

def test_ionic_spark_counts_members_once_and_needs_three():
    """Catches: the generic two-member refusal for Ionic Spark, stars adding members, or a duplicate counted twice."""
    rows = {r["case"]: r for r in C.ionic_cases() if "ionic_count" in r}
    for case, n in (("0 members", 0), ("1: Annie", 1), ("2: Annie + Elise", 2), ("2: Annie + Yunara", 2),
                    ("2: Annie + Elise + duplicate Annie", 2), ("2: Annie 3★ + Elise 1★ (stars add nothing)", 2)):
        r = rows[case]
        assert r["ionic_count"] == n and r["ionic_error"] is None and not r["ionic_active_effect"]
        assert not r["other_errors"]
    for case, fld in (("3: Annie + Elise + Yunara", "tier3.gift_recipient_selection"),
                      ("5: three members + two emblems", "tier5.gift_recipient_selection"),
                      ("7: three members + four emblems", "tier7.reward_tables")):
        assert rows[case]["ionic_error"]["entity"] == "DA_IonicSpark19" and rows[case]["ionic_error"]["field"] == fld


def test_generic_refusal_still_protects_an_unknown_trait():
    """Catches: the Ionic fix disabling the refusal for traits with no breakpoint record."""
    r = resolve_traits([{"uid": "a", "champion": "X1", "star": 1, "traits": ["Made-up"]},
                        {"uid": "b", "champion": "X2", "star": 1, "traits": ["Made-up"]}], V.catalog()["traits"], {})
    assert r["errors"] and r["errors"][0]["field"] == "breakpoints"


def test_annie_and_yunara_fight_with_ionic_spark_inactive():
    """Catches: the two-member Ionic case refused or given an effect in a real fight."""
    res = C.ionic_fight()["results"]
    assert res["flex-v1-experimental"]["outcome"] == "refused"  # v1 roster has no Yunara
    r = res[EXP]
    assert r["outcome"] in ("blue", "red") and not [t for t in r["traits"] if t["trait"] == "Ionic Spark"]
    assert r["orb_hits"] > 0


# ---- API and published outputs ----------------------------------------------------------------------------

def test_fight_api_keeps_outcome_classes_distinct_and_reports_hashes():
    """Catches: unsupported folded into unresolved, or missing board/profile hashes."""
    A, B = F1.load_board("taric_front"), F1.load_board("annie_front")
    o = V.fight(A, B, seed=940000, profile_name=EXP, validate=True)
    assert o["outcome"] in V.OUTCOMES and o["profile_sha256"] == V.profile(EXP)["sha256"]
    assert o["blue"]["sha256"] == F1.board_sha256(A) and o["red"]["sha256"] == F1.board_sha256(B)
    assert o["survivors"] is not None and "trace" not in o
    rows = V.paired(B, A, seeds=[940000], profile_name="flex-v2-strict")
    assert [r["a_result"] for r in rows] == ["unsupported", "unsupported"]


def test_published_corrections_report_is_current(tmp_path):
    """Catches: stale paired tables, fixtures or hashes in examples/four_unit_v2."""
    for p in C.write(tmp_path):
        assert p.read_bytes() == (ROOT / "examples" / "four_unit_v2" / p.name).read_bytes(), p.name
