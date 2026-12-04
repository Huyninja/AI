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
    assert items["ionic_spark"]["members"]["value"] == list(C.IONIC_NATURAL) and len(C.IONIC_NATURAL) == 10
    assert items["ionic_spark"]["members"]["quote"] == "Elise, Yunara, Annie, Lux, Briar, Tibbers, Aurora, Jinx, Shyvana, Gwen"
    champs = json.loads((ROOT / "research/riot-16.23.1/tft-champion.json").read_text(encoding="utf-8"))["data"]
    assert all(c in champs for c in C.IONIC_NATURAL)


def test_trait_catalog_gives_every_pinned_trait_id_a_status():
    """Catches: a Standard19 trait id with no catalog entry, or an implemented trait without an implementation."""
    ids = set(json.loads((ROOT / "research/riot-16.23.1/tft-trait.json").read_text(encoding="utf-8"))["data"])
    cat = V.catalog()["traits"]
    assert set(cat) == ids and len(ids) == 50
    assert all(e["status"] in ("identity_only", "implemented_experimental", "registered_inactive_only") for e in cat.values())
    impl = set(V.profile(EXP)["traits"]["implementations"])
    assert {t for t, e in cat.items() if e["status"] != "identity_only"} == impl
    assert cat["DA_IonicSpark19"]["breakpoints"] == [3, 5, 7] and cat["DA_IonicSpark19"]["prismatic"]["quest_gated"]
    assert cat["DA_IonicSpark19"]["members_known"] == list(C.IONIC_NATURAL)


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
    assert rows["3: Elise + Yunara + Annie"]["ionic_error"]["field"] == "tier3.gift_recipient_selection"


def test_ionic_spark_five_and_seven_natural_members_activate_without_emblems():
    """Catches: the partial three-member roster (PR #10 review finding 3): Riot lists ten natural members."""
    rows = {r["case"]: r for r in C.ionic_cases() if "ionic_count" in r}
    for case, n, fld in (("4: four natural members", 4, "tier3.gift_recipient_selection"),
                         ("5: five natural members", 5, "tier5.gift_recipient_selection"),
                         ("5: five natural members + duplicate Lux", 5, "tier5.gift_recipient_selection"),
                         ("6: six natural members", 6, "tier5.gift_recipient_selection"),
                         ("7: seven natural members", 7, "tier7.reward_tables")):
        r = rows[case]
        assert r["ionic_count"] == n and r["ionic_error"]["entity"] == "DA_IonicSpark19" and r["ionic_error"]["field"] == fld
        assert not r["other_errors"] and not any(c.startswith("TEST_") for c in C.IONIC_NATURAL)


def test_ionic_spark_prismatic_tier_needs_the_quest_flag():
    """Catches: ten members selecting the prismatic tier without a completed quest, or the quest ignored."""
    rows = {r["case"]: r for r in C.ionic_cases() if "ionic_count" in r}
    off = rows["10: all natural members, quest absent"]
    assert off["ionic_count"] == 10 and off["ionic_error"]["field"] == "tier7.reward_tables"
    on = rows["10: all natural members, quest complete"]
    assert on["ionic_error"]["field"] == "prismatic.quest_activation" and "quest" in on["ionic_error"]["reason"].lower()
    assert rows["3: three members, quest complete"]["ionic_error"]["field"] == "prismatic.quest_activation"
    assert rows["10: all natural members, another trait's quest"]["ionic_error"]["field"] == "tier7.reward_tables"
    # the flag reaches a real fight: two members are inactive without the quest and refused with it
    blue = C.ionic_fight()["blue"]
    red = {"name": "taric", "units": [{"champion": "DA_Taric19", "star": 1, "row": 1, "col": 4}]}
    assert V.fight(blue, red, seed=0)["outcome"] in ("blue", "red")
    q = V.fight(blue, red, seed=0, prismatic_quests={"blue": ["DA_IonicSpark19"]})
    assert q["outcome"] == "unsupported" and q["unsupported"]["field"] == "prismatic.quest_activation"
    assert q["prismatic_quests"] == {"blue": ["DA_IonicSpark19"]}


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


# ---- PR #10 review regressions ----------------------------------------------------------------------------

@pytest.mark.parametrize("seed", [0, 2])
def test_review_reciprocal_burn_ticks_due_together_both_resolve(seed):
    """Catches (review 2): one of two equal-time lethal Burn ticks dropped once the first ends the fight."""
    f = C.build(fixture("mutual_lethal"), "flex-v2-experimental-simultaneous", seed=seed)
    blue, red = f.fighters
    f.apply_burn(blue, red, 0.01, 4)
    f.apply_burn(red, blue, 0.01, 4)
    res = f.run()
    assert res.winner is None and res.end_reason == "mutual_elimination" and res.duration == 1.0
    assert [e["source"] for e in res.trace if e["kind"] == "damage"] == ["burn", "burn"]


@pytest.mark.parametrize("name", ["mutual_burn", "burn_vs_impact"])
@pytest.mark.parametrize("swap", [False, True])
def test_equal_time_lethal_burn_and_impact_draw_under_simultaneous_damage(name, swap):
    """Catches: Burn excluded from the simultaneous batch, or a side/kind bias in the sequential order."""
    seq = _outcomes(name, "flex-v2-x-none", swap)
    assert {r["outcome"] for r in seq} == {"blue", "red"}
    for r in seq:  # sequentially the effect owned by the unit first in initiative resolves and ends the fight
        assert r["outcome"] == r["initiative"][0].split(":")[0]
    for p in ("flex-v2-x-order", "flex-v2-experimental-simultaneous"):
        sim = _outcomes(name, p, swap)
        assert all(r["outcome"] == "draw" and r["end_reason"] == "mutual_elimination" for r in sim)


def test_true_burn_tick_bypasses_durability_by_default_and_strict_refuses_the_combination():
    """Catches (review 2): a 10-point true Burn tick reduced to 8.2 by 18% Durability without a declared rule."""
    b = C.burn_x_juggernaut()
    assert b["exempt (default)"]["hp_lost"] == 10.0
    assert b["reduced"]["hp_lost"] == pytest.approx(8.2)
    assert b["strict"]["unsupported"]["field"] == "durability.true_damage"
    assert V.profile(EXP)["rules"]["durability"]["value"]["true_damage"] == "exempt"


@pytest.mark.parametrize("seed, deciding, profile_outcome, alt_outcome", [
    (940003, "rules.step_seconds.value", "blue", "red"),
    (940004, "rules.order_mode.value", "blue", "draw")])
def test_strict_taric_mirror_labels_assumption_dependent_results(seed, deciding, profile_outcome, alt_outcome):
    """Catches (review 1): strict awarding a confirmed win that a declared movement or order alternative flips."""
    X = F1.load_board("taric_front")
    o = V.fight(X, X, seed=seed, profile_name="flex-v2-strict")
    assert o["outcome"] == "assumption_dependent" and o["winner"] is None and o["guarantee"] == "assumption_checked"
    assert o["profile_outcome"] == profile_outcome
    ac = o["assumption_check"]
    assert ac["deciding_assumptions"] == [deciding]
    single = next(v for v in ac["variants"] if list(v["changed"]) == [deciding])
    assert single["outcome"] == alt_outcome
    fast = V.fight(X, X, seed=seed, profile_name=EXP)  # the experimental profile keeps its fast, frozen label
    assert fast["outcome"] == profile_outcome and fast["guarantee"] == "frozen_assumptions"
    assert fast["assumption_check"] is None and fast["profile_outcome"] is None


def test_strict_confirmed_wins_survive_every_declared_alternative():
    """Catches: a confirmed strict label whose alternatives were never played."""
    recs = C.records("flex-v2-strict")["mirror:taric_front"]
    confirmed = [r for r in recs if r["outcome"] in ("blue", "red")]
    assert confirmed and all(r["guarantee"] == "assumption_checked" for r in recs)
    for r in confirmed:
        vs = r["assumption_check"]["variants"]
        assert len(vs) == 3 and all(v["outcome"] == r["outcome"] for v in vs)


AHRI3 = {"name": "ahri3", "units": [{"champion": "DA_19_Ahri", "star": 3, "row": 1, "col": 4}]}


@pytest.mark.parametrize("profile", ["flex-v2-strict", "flex-v2-x-none", "flex-v2-open"])
def test_unsupported_legal_board_returns_one_record_shape_on_every_path(profile, tmp_path, capsys):
    """Catches (review 5): construction-time refusal raising, the wrapper dropping hashes/trial/trace, or the legacy
    resolver escaping as NotModeled."""
    sha = F1.board_sha256(AHRI3)
    direct = V.fight(AHRI3, AHRI3, seed=7, trial=3, profile_name=profile, trace=True)
    wrapped = V.safe_fight(AHRI3, AHRI3, seed=7, trial=3, profile_name=profile, trace=True)
    bf = tmp_path / "ahri3.json"
    bf.write_text(json.dumps(AHRI3), encoding="utf-8")
    V.main(["fight", str(bf), str(bf), "--seed", "7", "--profile", profile])
    cli = json.loads(capsys.readouterr().out)
    paths = [direct, wrapped, cli]
    if profile == "flex-v2-open":  # no comparison budget: the validated path reaches the same record
        paths.append(V.fight(AHRI3, AHRI3, seed=7, trial=3, profile_name=profile, validate=True))
        assert V.comp(AHRI3, profile)["unsupported"]["errors"][0]["entity"] in ("DA_KDA19", "legacy_traits")
    for o in paths:
        assert set(o) - {"trace"} == set(V.RECORD_KEYS)
        assert o["outcome"] == "unsupported" and o["end_reason"] == "unsupported" and o["winner"] is None
        assert o["seed"] == 7 and o["profile_sha256"] == V.profile(profile)["sha256"]
        assert o["blue"]["sha256"] == sha and o["red"]["sha256"] == sha
        assert o["unsupported"]["stage"] == "construction" and o["unsupported"]["field"]
    assert direct["trial"] == wrapped["trial"] == 3 and direct == wrapped
    assert direct["trace"][-1]["kind"] == "unsupported"
    expect = "active_trait_effect" if profile == "flex-v2-x-none" else "tier3.effect"
    assert direct["unsupported"]["field"] == expect


def test_a_batch_continues_past_unsupported_fights():
    """Catches: one unsupported fight aborting a paired batch or losing its identifying fields."""
    rows = V.paired(AHRI3, F1.load_board("taric_front"), seeds=[0, 1], profile_name="flex-v2-open")
    assert len(rows) == 4 and all(r["a_result"] == "unsupported" for r in rows)
    assert all(r["blue_sha256"] and r["red_sha256"] and r["profile_sha256"] and r["unsupported"]["field"] for r in rows)
    mixed = C.records("flex-v2-strict")
    assert {r["outcome"] for rs in mixed.values() for r in rs} >= {"unsupported", "blue", "red", "assumption_dependent"}


def test_malformed_and_over_budget_boards_still_raise():
    """Catches: caller errors hidden as unsupported results."""
    with pytest.raises(F1.BoardError):
        V.fight({"name": "x", "units": [{"champion": "DA_Nope", "star": 1, "row": 1, "col": 1}]}, AHRI3, seed=0)
    with pytest.raises(F1.BoardError, match="units"):
        V.fight(AHRI3, AHRI3, seed=0, profile_name=EXP, validate=True)
    with pytest.raises(V.ProfileError):
        V.fight(AHRI3, AHRI3, seed=0, profile_name="flex-v2-nope")


def test_editing_the_returned_catalog_cannot_change_a_fight():
    """Catches (review 6): the same board, seed and profile digest giving two outcomes in one process."""
    first = V.fight(AHRI3, AHRI3, seed=0, profile_name=EXP)
    cat = V.catalog()
    cat["traits"]["DA_KDA19"]["breakpoints"] = [99]
    again = V.fight(AHRI3, AHRI3, seed=0, profile_name=EXP)
    assert first == again and again["outcome"] == "unsupported"
    assert V.catalog()["traits"]["DA_KDA19"]["breakpoints"] == [3, 5, 7, 10, 13, 15, 21]
    flex = V._engine(EXP)[3]
    with pytest.raises(TypeError):
        flex.catalog["DA_KDA19"]["breakpoints"] = (99,)
    with pytest.raises(TypeError):
        flex.cone_geometries["near_target_v1"]["radius"] = 9


def test_every_profile_setting_reaches_the_engine():
    """Catches (review 6): a profile field such as the Burn schedule or Durability sampling that the engine ignores."""
    for name in V.profile_names():
        rec = V.profile(name)
        flex = V._engine(name)[3]
        for path, (field, _) in V.ENGINE_FIELDS.items():
            assert getattr(flex, field) == V._get_path(rec, path), (name, path)
        units = V._engine(name)[1]
        for path in V._doc()["profiles"][name]["set"]:
            assert (path in V.ENGINE_FIELDS or path in V.FIXED_FIELDS or path.startswith("traits.implementations.")
                    or path in ("comparison_fixture", "assumption_check", "board_legality", "unit_files", "roster",
                                "excluded", "excluded_fields")), (name, path)
        # the roster set (board profiles add Xayah from their own unit file) is what the engine loads and refuses
        assert set(rec["roster"]) <= set(units) and set(rec["excluded"]) <= set(units)
        assert set(rec["excluded_fields"]) == set(rec["excluded"])
    rules = V._doc()["defaults"]["rules"]
    covered = {p.split(".")[1] for p in list(V.ENGINE_FIELDS) + list(V.FIXED_FIELDS) if p.startswith("rules.")}
    assert set(rules) == covered | set(V.DOCUMENTED_RULES)


@pytest.mark.parametrize("path, value", [("rules.burn.value", "three_ticks"),
                                         ("rules.durability.value.curve", "quadratic"),
                                         ("rules.durability.value.sampling", "midpoint"),
                                         ("rules.durability.value.true_damage", "halved"),
                                         ("rules.dash.value", 0.2),
                                         ("annie.cone_geometry", "circle"),
                                         ("rules.step_seconds.value", "fast")])
def test_profile_values_the_engine_cannot_honour_are_rejected(path, value):
    rec = V._resolved(EXP)
    V._set_path(rec, path, value)
    with pytest.raises(V.ProfileError):
        V.engine_settings(EXP, rec)


def test_declared_durability_sampling_changes_the_engine():
    rec = V._resolved(EXP)
    V._set_path(rec, "rules.durability.value.sampling", "after_hit")
    assert V.engine_settings(EXP, rec)["durability_sampling"] == "after_hit"
    f = C.build(fixture("mutual_lethal"), EXP)
    f.flex = dataclasses.replace(f.flex, durability_sampling="after_hit")
    blue, red = f.fighters
    red.max_hp = red.hp = 1000.0
    red.state["durability"] = ((0.18, 0.25), 1.0, "DA_Juggernaut19")
    f.deal_damage(blue, red, 500.0, "physical", "attack")
    assert ev(f.trace, "damage")[-1]["durability"] > 0.18


def test_fingerprint_lists_every_loaded_module_and_changes_with_a_gameplay_dependency(monkeypatch):
    """Catches (review 6): the Belt loader (lobby.py) or another loaded module missing from the profile hash."""
    import subprocess
    import sys
    code = ("import sys, os; sys.path.insert(0, '.'); from tft_set19 import four_unit_v2 as v, four_unit as f;"
            "b = f.load_board('taric_front'); v.fight(b, b, seed=0);"
            "print('\\n'.join(sorted(os.path.relpath(m.__file__).replace(os.sep, '/') for n, m in sys.modules.items()"
            " if n.startswith('tft_set19') and getattr(m, '__file__', None))))")
    out = subprocess.run([sys.executable, "-I", "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                         check=True)
    assert out.stdout.split() == sorted(V.SOURCES)
    before = V.profile(EXP)["sha256"]
    real = V._lf
    monkeypatch.setattr(V, "_lf", lambda p: real(p) + (b"#" if p.name == "lobby.py" else b""))
    try:
        assert V.profile(EXP)["sha256"] == before  # pinned: this process's fights still use the loaded snapshot
        assert V.stale_inputs() == ["tft_set19/lobby.py"]
        with pytest.raises(V.SourcesChanged, match="lobby.py"):  # loaded code cannot be re-fingerprinted
            V.reload()
        assert V.profile(EXP)["sha256"] == before
    finally:
        monkeypatch.undo()
    monkeypatch.setattr(V, "_lf", lambda p: real(p) + (b" " if p.name == "item_profiles_v3.json" else b""))
    try:
        assert V.stale_inputs() == ["rulesets/item_profiles_v3.json"]
        V.reload()  # a data-only change reloads under a new fingerprint
        assert V.profile(EXP)["sha256"] != before
    finally:
        monkeypatch.undo()
        V.reload()
    assert V.profile(EXP)["sha256"] == before and V.stale_inputs() == []


def test_report_counts_come_from_the_same_records_including_mirrors_and_trait_settings():
    """Catches (review 4): totals that skip the Annie mirror or replay the one-sided matchup without its setting."""
    cone = C.cone_audit_summary(C.CONTROL)
    assert cone["casts"] == 768 and cone["casts_where_shapes_disagree"] == 281
    assert cone["by_matchup"]["mirror:annie_front"]["casts"] == 128
    strict = C.census("flex-v2-strict")
    assert strict["fights"] == 512 and sum(strict["outcomes"].values()) == 512
    assert strict["unsupported_fields"] == {"ability.burn_tick_schedule": 303, "ability.cone_shape": 145}
    assert strict["assumption_dependent_by_sensitivity"] == {
        "each_alone": 4, "joint_only": 3, "rules.order_mode.value_only": 4, "rules.step_seconds.value_only": 22}
    assert strict["joint_only_seeds"] == [940027, 940044, 940046]
    one_sided = C.records(C.CONTROL)["trait_one_sided"]
    assert all(r["trait_teams"] == [r["a_side"]] for r in one_sided)


# ---- second review of PR #10 (at 5158a75) ------------------------------------------------------------------

BOARDS = ROOT / "examples" / "four_unit" / "boards"


def _cli(*args):
    import subprocess
    import sys
    out = subprocess.run([sys.executable, "-m", "tft_set19.four_unit_v2", "fight", *args], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout)


@pytest.mark.parametrize("trace", [True, False])
def test_public_fight_command_prints_json_for_a_confirmed_outcome_and_a_refusal(trace):
    """Catches (review 2.1): mappingproxy trait rows making the documented command raise TypeError."""
    extra = ["--trace"] if trace else []
    ok = _cli(str(BOARDS / "annie_front.json"), str(BOARDS / "taric_front.json"), "--seed", "940000",
              "--profile", EXP, "--comp", *extra)
    assert ok["outcome"] in ("blue", "red") and ok["guarantee"] == "frozen_assumptions"
    arc = next(t for t in ok["traits"] if t["trait"] == "Arcanist")
    assert type(arc["team_amounts"]) is dict and arc["team_amounts"] == {"ap": 12}
    assert ok == V.fight(F1.load_board("annie_front"), F1.load_board("taric_front"), seed=940000, profile_name=EXP,
                         validate=True, trace=trace)
    assert ("trace" in ok) is trace
    no = _cli(str(BOARDS / "annie_front.json"), str(BOARDS / "taric_front.json"), "--seed", "940000",
              "--profile", "flex-v2-strict", *extra)
    assert no["outcome"] == "unsupported" and no["unsupported"]["stage"] == "combat"
    assert type(no["unsupported"]["errors"]) is list and no["unsupported"]["errors"][0]["field"] == no["unsupported"]["field"]
    assert ("trace" in no) is trace


def _json_native(x):
    if isinstance(x, dict):
        return all(type(k) is str and _json_native(v) for k, v in x.items())
    if isinstance(x, list):
        return all(_json_native(v) for v in x)
    return x is None or type(x) in (str, int, float, bool)


@pytest.mark.parametrize("profile", [EXP, "flex-v2-strict"])
def test_every_smoke_record_round_trips_through_json(profile):
    """Catches: any public record (confirmed, refused or assumption-dependent) that json cannot carry unchanged."""
    recs = [r for rs in C.records(profile).values() for r in rs]
    assert len(recs) == 512
    kinds = set()
    for r in recs:
        back = json.loads(json.dumps(r))
        assert back == r and _json_native(r)
        kinds.add(r["outcome"])
    expect = {"blue", "red"} if profile == EXP else {"blue", "red", "unsupported", "assumption_dependent"}
    assert kinds == expect


def test_editing_a_public_record_cannot_change_a_later_fight():
    """Catches: public output sharing objects with engine state (trait rows, catalog, rules)."""
    A, B = F1.load_board("annie_front"), F1.load_board("taric_front")
    first = V.fight(A, B, seed=940000, profile_name=EXP, trace=True)
    keep = json.loads(json.dumps(first))
    for t in first["traits"]:
        for k in ("team_amounts", "member_amounts"):
            if k in t:
                t[k]["ap"] = 9999
        t["values"].clear()
    first["trace"].clear()
    first["units"][0]["hp"] = -1
    assert V.fight(A, B, seed=940000, profile_name=EXP, trace=True) == keep


def _shield_case(swap, seed):
    fx = fixture("mutual_burn")
    if swap:
        fx = C.swap_fixture(fx)
    f = C.build(fx, "flex-v2-experimental-simultaneous", seed=seed)
    blue, red = f.fighters
    blue.mana = blue.mana_max
    for d in f.dots:
        d["next"] = f.rules.cast_time
    return f, f.run()


@pytest.mark.parametrize("swap", [False, True])
def test_an_already_due_shield_settles_in_declared_order_after_elimination(swap):
    """Catches (review 2.2): the terminal filter deferring a living unit's due cast until after it is killed."""
    seen = set()
    for seed in range(16):
        f, res = _shield_case(swap, seed)
        first = sorted(f.rank, key=f.rank.get)[0]
        at = [(e["kind"], e.get("unit"), e.get("source"), e.get("target_unit")) for e in res.trace
              if abs(e["t"] - 0.5) < 1e-9 and e["kind"] in ("damage", "death", "shield", "combat_end")]
        if first.startswith("blue"):  # blue's cast end (blue's rank) precedes red's tick (red's rank)
            assert res.winner == "blue" and res.end_reason == "elimination" and res.duration == 0.5
            assert [k for k, *_ in at] == ["damage", "death", "shield", "damage", "combat_end"]
            assert at[2][1] == "blue:DA_Taric19" and at[3][2] == "burn" and at[3][3] == "blue:DA_Taric19"
            hit = [e for e in res.trace if e["kind"] == "damage" and e.get("target_unit") == "blue:DA_Taric19"][0]
            assert hit["absorbed"] == hit["post"] == 7.0
        else:  # red's tick resolves first: both lethal ticks land, blue's shield comes too late
            assert res.winner is None and res.end_reason == "mutual_elimination"
            assert [k for k, *_ in at][:4] == ["damage", "death", "damage", "death"]
        assert not [e for e in res.trace if e["t"] >= 0.5 and e["kind"] in ("cast_start", "move_start", "move")]
        seen.add(first.split(":")[0])
    assert seen == {"blue", "red"}


def _copy_repo(tmp_path):
    import shutil
    dst = tmp_path / "pkg"
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "corpus", "coach_data_v3",
                                                             "tests", ".git"))
    return dst


_REPRO_A = r"""
import copy, json, sys
sys.path.insert(0, '.')
from tft_set19 import four_unit_v2 as v, four_unit as f
blue = f.load_board('taric_front')
red = copy.deepcopy(blue); red['name'] = 'taric_front (no Belt)'
for u in red['units']:
    u.pop('item', None)
a = v.fight(blue, red, seed=1)
p = 'rulesets/item_profiles_v3.json'
doc = json.load(open(p, encoding='utf-8'))
doc['profiles']['belt-v3']['bonus']['hp'] = 10000
open(p, 'w', encoding='utf-8').write(json.dumps(doc, indent=1))
b = v.fight(blue, red, seed=1)
stale = v.stale_inputs()
v.reload()
c = v.fight(blue, red, seed=1)
print(json.dumps({k: [r['outcome'], r['profile_sha256'], r['duration']] for k, r in (('a', a), ('b', b), ('c', c))}
                 | {'stale': stale, 'fresh_profile': v.profile()['sha256']}))
"""


def test_item_data_edited_mid_process_cannot_change_a_fight_under_the_old_fingerprint(tmp_path):
    """Catches (review 2.3 A): the Belt read per fight while the fingerprint stayed cached."""
    import subprocess
    import sys
    pkg = _copy_repo(tmp_path)
    out = subprocess.run([sys.executable, "-I", "-c", _REPRO_A], cwd=pkg, capture_output=True, text=True,
                         encoding="utf-8")
    assert out.returncode == 0, out.stderr[-2000:]
    d = json.loads(out.stdout)
    assert d["a"] == d["b"]  # pinned: same data, same fingerprint
    assert d["a"][0] == "red" and d["c"][0] == "blue"  # the 10,000-HP Belt flips it once reloaded
    assert d["c"][1] != d["a"][1] and d["c"][1] == d["fresh_profile"]
    assert d["stale"] == ["rulesets/item_profiles_v3.json"]
    assert V.stale_inputs() == []  # the checked-in inputs were never touched


def test_fixture_edits_to_rules_or_units_stay_inside_that_fixture():
    """Catches (review 2.3 B): a fixture's rules.time_limit edit turning a later 22.5 s win into a timeout."""
    X = F1.load_board("taric_front")
    before = V.fight(X, X, seed=5)
    f = C.build(fixture("mutual_lethal"), V.DEFAULT_PROFILE)
    f.rules.time_limit = 0.1
    f.fighters[0].template.stats["hp"] = 1.0
    f.fighters[0].template.ability_params.clear()
    after = V.fight(X, X, seed=5)
    assert after == before and before["outcome"] == "red" and before["duration"] == 22.5
    assert V._engine(V.DEFAULT_PROFILE)[2].time_limit == 60.0


def test_a_joint_only_assumption_change_is_labelled_joint_only():
    """Catches: a result that only flips when both assumptions change reported as depending on each alone."""
    X = F1.load_board("taric_front")
    o = V.fight(X, X, seed=940027, profile_name="flex-v2-strict")
    ac = o["assumption_check"]
    assert o["outcome"] == "assumption_dependent" and ac["sensitivity"] == "joint_only"
    singles = [v for v in ac["variants"] if len(v["changed"]) == 1]
    joint = [v for v in ac["variants"] if len(v["changed"]) == 2]
    assert all(v["outcome"] == o["profile_outcome"] for v in singles)
    assert joint[0]["outcome"] != o["profile_outcome"]
    assert ac["deciding_assumptions"] == ["rules.order_mode.value", "rules.step_seconds.value"]
    assert "assumption_dependent" in V.OUTCOMES


# ---- milestone 2, checkpoint 1: full boards -----------------------------------------------------------------

from tft_set19 import full_board as FB  # noqa: E402


def test_two_full_board_formations_are_legal_distinct_and_larger_than_four_units():
    """Catches: a formation over its level, a duplicate of the other, or one that only fights as unsupported."""
    docs = {n: FB.load(n) for n in FB.FORMATIONS}
    infos = {n: V.comp(d, FB.PROFILE) for n, d in docs.items()}
    assert len({i["sha256"] for i in infos.values()}) == 2
    for n, i in infos.items():
        assert len(docs[n]["units"]) > 4 and len(docs[n]["units"]) <= docs[n]["level"] == i["level"]
        assert i["unsupported"] is None
        assert sorted((t["trait"], t["breakpoint"]) for t in i["active_traits"]) == [("Arcanist", 2), ("Juggernaut", 2)]
    shapes = {n: sorted((u["row"], u["col"]) for u in d["units"]) for n, d in docs.items()}
    assert shapes["six_front_wall"] != shapes["seven_corner_stack"]


def test_full_board_fight_completes_with_an_observable_result_and_replays_identically():
    A, B = (FB.load(n) for n in FB.FORMATIONS)
    r1 = FB.fight(A, B, seed=950000, trace=True)
    r2 = FB.fight(A, B, seed=950000, trace=True)
    assert r1 == r2 and FB.digest(r1) == FB.digest(r2)
    assert r1["outcome"] in ("blue", "red") and r1["end_reason"] == "elimination" and r1["duration"] < 60
    assert sum(e["kind"] == "death" for e in r1["trace"]) >= 7  # every loser unit died
    assert json.loads(json.dumps(r1)) == r1


def test_full_board_fight_command_replays_the_published_digest_in_a_fresh_process():
    """Catches: nondeterminism across processes (hash seeds, dict order, cached state)."""
    import subprocess
    import sys
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))
    for sd in (950000, 950031):
        row = next(r for r in pub["results"][FB.PROFILE]["A_blue"] if r["seed"] == sd)
        out = subprocess.run([sys.executable, "-m", "tft_set19.full_board", "fight",
                              str(FB.BOARDS / "six_front_wall.json"), str(FB.BOARDS / "seven_corner_stack.json"),
                              "--seed", str(sd)], cwd=ROOT, capture_output=True, text=True,
                             env={**__import__("os").environ, "PYTHONHASHSEED": str(sd % 97)}, encoding="utf-8")
        assert out.returncode == 0, out.stderr[-2000:]
        rec = json.loads(out.stdout)
        assert rec["digest"] == row["digest"] and rec["outcome"] == row["outcome"] and rec["duration"] == row["duration"]


def test_full_board_refusals_are_named():
    """Catches: an over-level or levelless board accepted, or a legal unsupported board raising."""
    A, B = (FB.load(n) for n in FB.FORMATIONS)
    over = {**A, "level": 5}
    with pytest.raises(F1.BoardError, match="6 units fielded at level 5"):
        FB.fight(over, B, seed=950000)
    with pytest.raises(F1.BoardError, match="level must be declared"):
        FB.fight({k: v for k, v in A.items() if k != "level"}, B, seed=950000)
    k = FB.fight(FB.load(FB.UNSUPPORTED_BOARD), A, seed=950000)
    assert k["outcome"] == "unsupported" and k["unsupported"]["entity"] == "DA_KDA19"
    assert k["unsupported"]["field"] == "tier3.effect" and k["blue"]["sha256"] == F1.board_sha256(FB.load("kda_three"))
    # the four-unit profiles keep their comparison fixture and ignore the level
    assert V.comp(F1.load_board("taric_front"), EXP)["level"] is None


def test_published_full_board_results_are_current(tmp_path):
    for p in FB.write(tmp_path):
        assert p.read_bytes() == (FB.OUT / p.name).read_bytes(), p.name


# ---- third review of PR #10 (A-D) ------------------------------------------------------------------------

BOARD = "flex-v2-board"


def normalized(rec):
    """The gameplay trace with every display label replaced by the unit's combat id (side, champion, star, item,
    starting hex) and the actor's display label dropped; board names and hashes are not part of it."""
    ids = {u["unit"]: u["combat_id"] for u in rec["units"]}

    def sub(x):
        if isinstance(x, str):
            return ids.get(x, x)
        if isinstance(x, list):
            return [sub(v) for v in x]
        if isinstance(x, dict):
            return {ids.get(k, k): sub(v) for k, v in x.items()}
        return x
    return [sub({k: v for k, v in e.items() if k != "actor"}) for e in rec["trace"]]


def shuffled(doc, rng, relabel):
    d = copy.deepcopy(doc)
    rng.shuffle(d["units"])
    if relabel:
        for k, u in enumerate(d["units"]):
            u["slot"] = f"s{rng.randrange(10**6)}_{k}"
    return d


def test_reordering_units_or_renaming_slots_cannot_change_a_full_board_fight():
    """Catches (review 3 A): seed 950006 flipping red -> blue when only blue's unit list was reversed (Taric's
    equal-distance ally tie read input order), and initiative following slot labels at seed 950001."""
    b = FB.load("seven_corner_stack")
    rev = copy.deepcopy(b)
    rev["units"] = list(reversed(rev["units"]))
    x, y = FB.fight(b, b, seed=950006, trace=True), FB.fight(rev, b, seed=950006, trace=True)
    assert normalized(x) == normalized(y) and (x["outcome"], x["duration"]) == (y["outcome"], y["duration"])
    ally = [ev(r["trace"], "shield", source="Taric ally") for r in (x, y)]
    assert [normalized({**x, "trace": a}) for a in ally[:1]] == [normalized({**y, "trace": ally[1]})]
    zzz = copy.deepcopy(b)
    zzz["units"][0]["slot"] = "ZZZ"
    p, q = FB.fight(b, b, seed=950001, trace=True), FB.fight(zzz, b, seed=950001, trace=True)
    assert normalized(p) == normalized(q) and p["outcome"] == q["outcome"] and p["duration"] == q["duration"]
    assert [e["initiative"] for e in ev(p["trace"], "combat_start")] != [e["initiative"] for e in ev(q["trace"], "combat_start")]


@pytest.mark.parametrize("formation", FB.FORMATIONS)
def test_permutations_and_labels_on_both_seats_give_the_same_gameplay(formation):
    """Catches: any remaining selection (targets, allies, cone victims, initiative, crits) that reads list order or
    labels; both seats, duplicates included, several seeds."""
    import random
    A, B = FB.load(formation), FB.load([n for n in FB.FORMATIONS if n != formation][0])
    rng = random.Random(7)
    for sd in (950000, 950006, 950013, 950021):
        for blue, red in ((A, B), (B, A), (A, A)):
            base = FB.fight(blue, red, seed=sd, trace=True)
            for relabel in (False, True):
                o = FB.fight(shuffled(blue, rng, relabel), shuffled(red, rng, relabel), seed=sd, trace=True)
                assert normalized(o) == normalized(base), (sd, blue["name"], red["name"], relabel)
                assert (o["outcome"], o["duration"], o["end_reason"]) == (base["outcome"], base["duration"],
                                                                          base["end_reason"])


_HASHSEED = r"""
import copy, hashlib, json, random, sys
sys.path.insert(0, '.')
from tft_set19 import full_board as FB
from tests.test_four_unit_v2 import normalized, shuffled
A, B = FB.load('seven_corner_stack'), FB.load('six_front_wall')
rng = random.Random(int(sys.argv[1]))
o = FB.fight(shuffled(A, rng, True), shuffled(B, rng, True), seed=950006, trace=True)
print(hashlib.sha256(json.dumps(normalized(o), sort_keys=True).encode()).hexdigest(), o['outcome'], o['duration'])
"""


def test_normalized_gameplay_is_identical_across_hash_seeds_and_permutations():
    """Catches: identity or tie order leaking from set/dict iteration that varies with PYTHONHASHSEED."""
    import os
    import subprocess
    import sys
    outs = set()
    for hs, perm in (("0", "1"), ("1", "2"), ("12345", "3")):
        env = {**os.environ, "PYTHONHASHSEED": hs}
        r = subprocess.run([sys.executable, "-c", _HASHSEED, perm], cwd=ROOT, env=env, capture_output=True, text=True,
                           encoding="utf-8")
        assert r.returncode == 0, r.stderr[-2000:]
        outs.add(r.stdout.strip())
    assert len(outs) == 1, outs


def test_v1_order_behaviour_is_kept_by_the_input_order_profiles():
    """Catches: the identity change leaking into the v1-equivalent control or the one-change fixtures."""
    rec = V.profile("flex-v2-x-none")
    assert rec["rules"]["unit_identity"]["value"] == "input_order"
    assert all(V.profile(n)["rules"]["unit_identity"]["value"] == "input_order" for n in V.profile_names()
               if n.startswith("flex-v2-x-") and n != "flex-v2-x-identity")
    assert all(V.profile(n)["rules"]["unit_identity"]["value"] == "board_state" for n in V.profile_names()
               if not n.startswith("flex-v2-x-") or n == "flex-v2-x-identity")
    X = F1.load_board("taric_front")
    o = V.fight(X, X, seed=0, profile_name="flex-v2-x-none")
    assert "combat_id" not in o["units"][0]


def cast_locked_kill(seed, swap):
    """Review 3 B: mutual_burn; both at full mana; red cast-locked until t = 1/AS + 0.2 (its cast ends then), blue
    locked 0.1 s longer; only the Burn on red remains, due at t."""
    fx = fixture("mutual_burn")
    if swap:
        fx = C.swap_fixture(fx)
    f = C.build(fx, "flex-v2-experimental-simultaneous", seed=seed)
    b, r = f.fighters
    if swap:
        b, r = r, b
    t = 1 / r.attack_speed + 0.2
    b.mana, r.mana = b.mana_max, r.mana_max
    r.mana_blocked_until = t - f.rules.cast_time
    b.mana_blocked_until = r.mana_blocked_until + 0.1
    f.dots = [d for d in f.dots if d["target"] is r]
    for d in f.dots:
        d["next"] = t
    return f, f.run(), b, r, t


@pytest.mark.parametrize("swap", (False, True))
def test_a_unit_killed_while_cast_locked_cannot_start_an_attack_during_settlement(swap):
    """Catches (review 3 B): at 1.7385 the Burn killed red during its cast; its due self-shield resolved and then
    unlocked a new attack from dead red that killed blue (draw). Only actions eligible at death may resolve."""
    seen = set()
    for seed in range(16):
        f, res, b, r, t = cast_locked_kill(seed, swap)
        tr = [e for e in res.trace if e["t"] == round(t, 4)]
        burn_first = f.rank[b.uid] < f.rank[r.uid]
        if burn_first:  # the burner acts first: its Burn kills the cast-locked unit, whose due shield still resolves
            death = next(i for i, e in enumerate(tr) if e["kind"] == "death")
            assert tr[death]["unit"] == r.uid
            after = tr[death + 1:]
            assert [e["kind"] for e in after if e.get("unit") == r.uid] == ["cast_resolve", "shield"]
            assert not ev(after, "attack", unit=r.uid)
            assert res.winner == b.team and res.end_reason == "elimination"
        else:  # the cast-locked unit acts first: its shield lands, absorbs the Burn, and its attack follows normally
            assert [e["kind"] for e in tr if e.get("unit") == r.uid][:2] == ["cast_resolve", "shield"]
            assert ev(tr, "damage", source="burn")[0]["absorbed"] == 7.0
            assert res.winner == r.team
        seen.add(burn_first)
    assert seen == {True, False}  # both initiatives occur over the 16 seeds


def killed_mid_step(seed, swap, moving):
    """Follow-up 1: mutual_burn; the burned unit v has its first attack due at t = 1/AS and 1 HP; a Burn tick due at
    t kills it. With ``moving`` it is mid-step at t (arrives t + 0.3), so no attack is eligible when it dies."""
    fx = fixture("mutual_burn")
    if swap:
        fx = C.swap_fixture(fx)
    f = C.build(fx, "flex-v2-experimental-simultaneous", seed=seed)
    k, v = f.fighters
    if swap:
        k, v = v, k
    t = 1 / v.attack_speed
    for u in (k, v):
        u.mana, u.mana_blocked_until = 0, 99.0
    v.hp = 1.0
    f.dots = [d for d in f.dots if d["target"] is v]
    for d in f.dots:
        d["next"] = t
    if moving:
        dest = next(p for p in ((v.pos[0], v.pos[1] + 1), (v.pos[0], v.pos[1] - 1)) if p not in f.occupied)
        v.state["moving"] = {"origin": v.pos, "dest": dest, "arrive": t + 0.3}
        f.occupied[dest] = v
    return f, f.run(), k, v, t


@pytest.mark.parametrize("swap", (False, True))
def test_a_unit_killed_mid_step_starts_no_attack_but_a_due_attack_still_resolves(swap):
    """Catches (follow-up 1): deal_damage released the dying unit's hex and move lock before reading what was due,
    so a unit killed mid-step started an attack at its death instant (draw instead of elimination). Control: the
    same unit standing still keeps its genuinely due reciprocal attack (mutual elimination)."""
    seen = set()
    for seed in range(8):
        for moving in (True, False):
            f, res, k, v, t = killed_mid_step(seed, swap, moving)
            death = ev(res.trace, "death", unit=v.uid)
            assert death and death[0]["t"] == round(t, 4) and death[0]["source"] == "burn"
            attacks = ev(res.trace, "attack", unit=v.uid)
            if moving:
                assert not attacks and res.winner == k.team and res.end_reason == "elimination"
            else:
                assert [e["target_unit"] for e in attacks] == [k.uid]
                assert res.end_reason == "mutual_elimination"
        seen.add(f.rank[v.uid] < f.rank[k.uid])
    assert seen == {True, False}  # both initiative orders


@pytest.mark.parametrize("seats", ("back_carry_blue", "back_carry_red"))
def test_shipped_boards_seed_950061_no_attack_from_a_unit_killed_mid_step(seats):
    """Catches (follow-up 1): eight_back_carry (blue) vs six_front_wall (red), seed 950061: blue Yunara_1 started a
    step at 15.6619 (due 15.9952), Requiem killed her at 15.9 (event 784) and she then attacked (786) for 38.462 +
    7.585 orb damage. No unit attacks or casts after its death while a step it started is unfinished."""
    X, Y = FB.load("eight_back_carry"), FB.load("six_front_wall")
    b, r = (X, Y) if seats == "back_carry_blue" else (Y, X)
    o = V.fight(b, r, seed=950061, profile_name="flex-v2-experimental-simultaneous", trace=True)
    moving, dead = {}, {}
    for e in o["trace"]:
        u = e.get("unit")
        if e["kind"] == "move_start":
            moving[u] = e["arrive"]
        elif e["kind"] == "move" and u in moving:
            moving.pop(u)
        elif e["kind"] == "death":
            dead[u] = moving.get(u)
        elif e["kind"] in ("attack", "cast_start") and u in dead:
            assert dead[u] is None, (u, e)
    if seats == "back_carry_blue":
        assert not ev(o["trace"], "attack", unit="blue:Yunara_1", t=15.9)
        assert ev(o["trace"], "death", unit="blue:Yunara_1")[0]["t"] == 15.9
        assert (o["outcome"], o["duration"]) == ("blue", 30.2286)


def test_genuine_same_instant_lethals_still_settle_as_draws():
    """Catches: the due-at-death rule dropping a reciprocal lethal that was eligible when its unit died."""
    for name in ("mutual_lethal", "mutual_burn", "burn_vs_impact"):
        for sd in range(16):
            f = C.build(fixture(name), "flex-v2-experimental-simultaneous", seed=sd)
            res = f.run()
            assert res.end_reason == "mutual_elimination", (name, sd)


# ---- C: legality on every path ------------------------------------------------------------------------------

def _level(doc, level):
    d = copy.deepcopy(doc)
    if level is None:
        d.pop("level", None)
    else:
        d["level"] = level
    return d


@pytest.mark.parametrize("profile_name", (FB.PROFILE, FB.CHECKED))
@pytest.mark.parametrize("level", (1, None, True, 6.0))
def test_full_board_legality_is_enforced_on_every_entry_point(profile_name, level):
    """Catches (review 3 C): level 1 or a missing level accepted by four_unit_v2.fight and paired."""
    A, B = _level(FB.load("six_front_wall"), level), FB.load("seven_corner_stack")
    calls = (lambda: V.fight(A, B, seed=950000, profile_name=profile_name),
             lambda: V.safe_fight(A, B, seed=950000, profile_name=profile_name),
             lambda: V.paired(A, B, seeds=[950000], profile_name=profile_name),
             lambda: V.fight(B, A, seed=950000, profile_name=profile_name, validate=True),
             lambda: FB.fight(A, B, seed=950000, profile_name=profile_name))
    for call in calls:
        with pytest.raises(F1.BoardError, match="level"):
            call()


def test_both_command_lines_refuse_an_illegal_full_board(tmp_path):
    import subprocess
    import sys
    bad = tmp_path / "level1.json"
    bad.write_text(json.dumps(_level(FB.load("six_front_wall"), 1)), encoding="utf-8")
    good = FB.BOARDS / "seven_corner_stack.json"
    for cmd in (["tft_set19.four_unit_v2", "fight", str(bad), str(good), "--profile", BOARD, "--seed", "950000"],
                ["tft_set19.full_board", "fight", str(bad), str(good), "--seed", "950000"]):
        r = subprocess.run([sys.executable, "-m", *cmd], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        assert r.returncode != 0 and "6 units fielded at level 1" in r.stderr and not r.stdout


def test_four_unit_comparison_budget_stays_opt_in():
    """The historical four-unit budget applies only with validate=True; full-board legality is not applied there."""
    X, Y = F1.load_board("taric_front"), F1.load_board("annie_front")
    big = copy.deepcopy(X)
    big["units"][0]["star"] = 3
    assert V.fight(big, Y, seed=0)["outcome"] in V.OUTCOMES
    with pytest.raises(F1.BoardError):
        V.fight(big, Y, seed=0, validate=True)


def test_three_identical_one_star_copies_cannot_be_fielded():
    """Catches: a post-planning board holding three 1-star copies that the holdings rules would have combined."""
    t = copy.deepcopy(FB.load("seven_corner_stack"))
    k = next(i for i, u in enumerate(t["units"]) if u["champion"] == "DA_Karthus19")
    t["units"][k] = {"champion": "DA_Yunara19", "star": 1, "row": t["units"][k]["row"], "col": t["units"][k]["col"],
                     "slot": "Yunara_c"}
    for call in (lambda: V.fight(t, FB.load("six_front_wall"), seed=950000, profile_name=BOARD),
                 lambda: FB.fight(t, FB.load("six_front_wall"), seed=950000)):
        with pytest.raises(F1.BoardError, match="3 copies of DA_Yunara19 1-star.*holdings.py"):
            call()


@pytest.mark.parametrize("field,value,needle", [
    ("star", True, "star must be the integer 1, 2 or 3, got true"),
    ("star", 2.0, "star must be the integer 1, 2 or 3, got 2.0"),
    ("row", True, "row must be an integer 1-4 and col an integer 1-7, got row true"),
    ("col", False, "got row 1, col false"),
    (None, None, "units[1]: a placement must be an object, got null"),
])
def test_malformed_placements_are_named(field, value, needle):
    A = copy.deepcopy(FB.load("six_front_wall"))
    if field is None:
        A["units"][1] = None
    else:
        A["units"][0][field] = value
    for profile_name in (BOARD, EXP):
        with pytest.raises(F1.BoardError) as e:
            V.fight(A, FB.load("seven_corner_stack"), seed=950000, profile_name=profile_name)
        assert needle in str(e.value) or profile_name == EXP and "not in profile" in str(e.value)


def test_completed_prismatic_quests_have_a_full_board_route():
    """Catches (review 3 C): no way to declare a completed quest through the full-board API or CLI."""
    import subprocess
    import sys
    A, B = FB.load("six_front_wall"), FB.load("seven_corner_stack")
    q = {"blue": ["DA_IonicSpark19"]}
    top, low = FB.fight(A, B, seed=950000, prismatic_quests=q), V.fight(A, B, seed=950000, profile_name=BOARD,
                                                                         prismatic_quests=q)
    assert top["outcome"] == low["outcome"] == "unsupported" and top["unsupported"] == low["unsupported"]
    assert top["unsupported"]["field"] == "prismatic.quest_activation" and top["prismatic_quests"] == q
    plain = FB.fight(A, B, seed=950000)
    published = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["results"][BOARD]["A_blue"][0]
    assert plain["outcome"] == published["outcome"] and plain["duration"] == published["duration"]
    r = subprocess.run([sys.executable, "-m", "tft_set19.full_board", "fight", str(FB.BOARDS / "six_front_wall.json"),
                        str(FB.BOARDS / "seven_corner_stack.json"), "--seed", "950000", "--quest",
                        "blue:DA_IonicSpark19"], cwd=ROOT, capture_output=True, text=True, check=True, encoding="utf-8")
    assert json.loads(r.stdout)["unsupported"]["field"] == "prismatic.quest_activation"
    for bad in ({"blue": ["DA_NotATrait"]}, {"green": ["DA_IonicSpark19"]}, {"blue": "DA_IonicSpark19"}):
        with pytest.raises(F1.BoardError):
            FB.fight(A, B, seed=950000, prismatic_quests=bad)


def _solo(champion):
    return {"name": f"solo {champion}", "level": 1, "units": [{"champion": champion, "star": 1, "row": 1, "col": 4}]}


@pytest.mark.parametrize("profile_name", (BOARD, FB.CHECKED, EXP, "flex-v2-x-none"))
def test_a_completed_quest_is_refused_with_zero_one_or_opposite_seat_members(profile_name):
    """Catches (follow-up 2): a lone 1-star Taric vs a lone 1-star Karthus (level 1, r1c4), seed 950000, with blue's
    Ionic Spark quest complete returned blue at 16.9231 with unsupported=None: resolve_traits only visited traits
    on the board. Zero-member semantics are in no record, so the quest is refused by name; no quest, no change."""
    T, K, A = _solo("DA_Taric19"), _solo("DA_Karthus19"), _solo("DA_Annie19")  # Annie is an Ionic Spark member
    plain = V.fight(T, K, seed=950000, profile_name=profile_name)
    assert plain["unsupported"] is None and plain["prismatic_quests"] is None
    if profile_name in (BOARD, FB.CHECKED):
        assert (plain["outcome"], plain["duration"]) == ("blue", 16.9231)
    cases = {"zero members": (T, K, "blue"), "zero, red seat": (K, T, "red"), "one member": (A, K, "blue"),
             "member on the opposite seat": (T, A, "blue")}
    for why, (b, r, side) in cases.items():
        q = {side: ["DA_IonicSpark19"]}
        o = V.fight(b, r, seed=950000, profile_name=profile_name, prismatic_quests=q)
        assert o["outcome"] == "unsupported" and o["prismatic_quests"] == q, why
        u = o["unsupported"]
        assert (u["entity"], u["field"], u["errors"][0]["team"]) == ("DA_IonicSpark19", "prismatic.quest_activation",
                                                                      side), why
        assert o["duration"] == 0.0 and o["winner"] is None, why
        if "member" in why and profile_name != "flex-v2-x-none":
            assert ("no member fielded" in u["errors"][0]["reason"]) == (why != "one member"), why


def test_a_zero_member_quest_is_refused_by_both_command_lines(tmp_path):
    import subprocess
    import sys
    t, k = tmp_path / "taric.json", tmp_path / "karthus.json"
    t.write_text(json.dumps(_solo("DA_Taric19")), encoding="utf-8")
    k.write_text(json.dumps(_solo("DA_Karthus19")), encoding="utf-8")
    for mod, extra in (("tft_set19.full_board", []), ("tft_set19.four_unit_v2", ["--profile", BOARD])):
        for quest in (["--quest", "blue:DA_IonicSpark19"], []):
            r = subprocess.run([sys.executable, "-m", mod, "fight", str(t), str(k), "--seed", "950000", *extra, *quest],
                               cwd=ROOT, capture_output=True, text=True, check=True, encoding="utf-8")
            o = json.loads(r.stdout[:r.stdout.rindex("}") + 1]) if mod.endswith("full_board") else json.loads(r.stdout)
            if quest:
                assert o["unsupported"]["field"] == "prismatic.quest_activation", mod
            else:
                assert (o["outcome"], o["duration"], o["unsupported"]) == ("blue", 16.9231, None), mod


# ---- D: labels describe the executed inputs ------------------------------------------------------------

_D1 = r"""
# D1: a Python source edited after import. Run inside a temporary package copy.
import copy, json, subprocess, sys
sys.path.insert(0, '.')
from tft_set19 import four_unit_v2 as v, four_unit as f
blue = f.load_board('taric_front')
red = copy.deepcopy(blue); red['name'] = 'taric_front (no Belt)'
for u in red['units']:
    u.pop('item', None)
a = v.fight(blue, red, seed=1)
src = 'tft_set19/lobby.py'
text = open(src, encoding='utf-8').read()
old = '    return {"id": name, **doc["profiles"][name]}\n'
assert text.count(old) == 1
text = text.replace(old, '    out = {"id": name, **doc["profiles"][name]}\n    if name == "belt-v3":\n'
                    '        out["bonus"] = {**out["bonus"], "hp": out["bonus"]["hp"] + 9850}\n    return out\n')
open(src, 'w', encoding='utf-8').write(text)
try:
    v.reload(); reload_error = None
except Exception as e:
    reload_error = type(e).__name__ + ': ' + str(e)[:120]
b = v.fight(blue, red, seed=1)
FRESH = ("import copy,json,sys; sys.path.insert(0,'.'); from tft_set19 import four_unit_v2 as v, four_unit as f;"
         "blue=f.load_board('taric_front'); red=copy.deepcopy(blue)\n"
         "for u in red['units']: u.pop('item', None)\n"
         "r=v.fight(blue,red,seed=1); print(json.dumps([r['outcome'], r['profile_sha256'][:16], r['duration']]))")
fresh = json.loads(subprocess.run([sys.executable, '-I', '-c', FRESH], capture_output=True, text=True, check=True).stdout)
print(json.dumps({"before_edit": [a['outcome'], a['profile_sha256'][:16], a['duration']], "reload_error": reload_error,
                  "warm_after_reload": [b['outcome'], b['profile_sha256'][:16], b['duration']], "fresh_worker": fresh}))
"""
_D2 = r"""
# D2: a data reload interleaved with a fight (deterministic: a synchronous hook at board construction).
import copy, json, sys
sys.path.insert(0, '.')
from tft_set19 import four_unit_v2 as v, four_unit as f
blue = f.load_board('taric_front')
red = copy.deepcopy(blue); red['name'] = 'taric_front (no Belt)'
for u in red['units']:
    u.pop('item', None)
orig = v.board
state = {"done": False}
def paused_board(*a, **kw):
    if not state["done"]:  # fight_inputs has run; edit the Belt and reload before the boards are built
        state["done"] = True
        p = 'rulesets/item_profiles_v3.json'
        doc = json.load(open(p, encoding='utf-8'))
        doc['profiles']['belt-v3']['bonus']['hp'] = 10000
        open(p, 'w', encoding='utf-8').write(json.dumps(doc, indent=1))
        v.reload()
    return orig(*a, **kw)
v.board = paused_board
old_hash = v.profile()['sha256'][:16]
mid = v.fight(blue, red, seed=1)
v.board = orig
after = v.fight(blue, red, seed=1)
print(json.dumps({"old_hash": old_hash, "interleaved": [mid['outcome'], mid['profile_sha256'][:16], mid['duration']],
                  "next_fight": [after['outcome'], after['profile_sha256'][:16], after['duration']]}))
"""
_D3 = r"""
# D3: derived caches. Prime records(), edit the copied time limit to 0.1, reload; then edit a returned row.
import copy, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, '.')
from tft_set19 import four_unit_v2 as v, four_unit as f, corrections_v2 as C
P = 'flex-v2-experimental'
first = C.records(P, (940000,))
row0 = lambda r: [r['outcome'], r['profile_sha256'][:16], r['duration']]
k = next(iter(first))
p = 'combatdata/set19_rules.json'
doc = json.load(open(p, encoding='utf-8'))
doc['rules']['combat_time_limit']['value'] = 0.1
open(p, 'w', encoding='utf-8').write(json.dumps(doc, indent=1))
v.reload()
cached = C.records(P, (940000,))
m = C.matchups()[k]
fresh = v.fight(m['a'], m['b'], seed=940000, profile_name=P,
                trait_teams=None if m['teams_a'] is None else (('blue',) if m['teams_a'] else ()))
report_hash = v.profile(P)['sha256'][:16]   # the hash a report written now carries
census = C.census(P, (940000,))
# editing a returned row
a = C.records(P, (940000,)); a[k][0]['outcome'] = 'EDITED'
b = C.records(P, (940000,)); runs = C.runs(P, (940000,))
print(json.dumps({"primed": row0(first[k][0]), "cached_after_reload": row0(cached[k][0]),
                  "fresh_fight": row0(fresh), "report_hash": report_hash,
                  "census_after_reload": {k2: n for k2, n in census["outcomes"].items() if n},
                  "edit_leaks_into_records": b[k][0]['outcome'] == 'EDITED',
                  "edit_leaks_into_runs": runs[k][0]['outcome'] == 'EDITED'}))
"""


def _run_copy(tmp_path, script):
    import subprocess
    import sys
    pkg = _copy_repo(tmp_path)
    out = subprocess.run([sys.executable, "-I", "-c", script], cwd=pkg, capture_output=True, text=True,
                         encoding="utf-8")
    assert out.returncode == 0, out.stderr[-3000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_a_source_edit_after_import_cannot_be_reloaded_under_a_new_fingerprint(tmp_path):
    """Catches (review 3 D): Belt code edited (+9850 HP) after import; reload() gave the warm worker a new hash while
    it still ran the old code (red), and a fresh worker returned blue under that same hash."""
    d = _run_copy(tmp_path, _D1)
    assert d["reload_error"].startswith("SourcesChanged") and "lobby.py" in d["reload_error"]
    assert d["warm_after_reload"] == d["before_edit"] and d["before_edit"][0] == "red"
    assert d["fresh_worker"][0] == "blue" and d["fresh_worker"][1] != d["before_edit"][1]


def test_a_data_reload_during_a_fight_cannot_mix_snapshots(tmp_path):
    """Catches (review 3 D): Belt data reloaded between fight_inputs and board construction; the fight ran the new
    10,000-HP Belt (blue) under the old red-win fingerprint."""
    d = _run_copy(tmp_path, _D2)
    assert d["interleaved"] == ["red", d["old_hash"], 25.7333]
    assert d["next_fight"][0] == "blue" and d["next_fight"][1] != d["old_hash"]


def test_cached_records_follow_the_snapshot_and_are_independent_copies(tmp_path):
    """Catches (review 3 D): records() returning blue rows after a 0.1 s time-limit reload while a fresh fight was
    unresolved under the new hash, and edits to a returned row reaching later records() and runs()."""
    d = _run_copy(tmp_path, _D3)
    assert d["primed"][0] == "blue"
    assert d["cached_after_reload"] == d["fresh_fight"] == ["unresolved", d["report_hash"], 0.1]
    assert d["census_after_reload"] == {"unresolved": 8}
    assert not d["edit_leaks_into_records"] and not d["edit_leaks_into_runs"]


def test_every_public_operation_reads_one_snapshot():
    """Inside an operation, reload() starts a new snapshot for later operations only."""
    with V.pinned() as snap:
        inner = V._snapshot()
        V.reload()
        assert V._snapshot() is inner and V.profile(EXP)["sha256"] == V.profile(EXP)["sha256"]
        assert inner["identity"] == snap["identity"] and inner["generation"] == snap["generation"]
    after = V._snapshot()
    assert after is not inner and after["identity"] == snap["identity"] and after["generation"] > snap["generation"]



# ---- follow-up 3: provenance and cache boundaries -------------------------------------------------------------

_F3A = r"""
# 3(a): the Belt loader (lobby.py) edited (+9850 HP) between two imports, in either order. Temporary package copy.
import copy, json, subprocess, sys
sys.path.insert(0, '.')
ORDER = '__ORDER__'
def edit():
    src = 'tft_set19/lobby.py'
    text = open(src, encoding='utf-8').read()
    old = '    return {"id": name, **doc["profiles"][name]}\n'
    assert text.count(old) == 1
    text = text.replace(old, '    out = {"id": name, **doc["profiles"][name]}\n    if name == "belt-v3":\n'
                        '        out["bonus"] = {**out["bonus"], "hp": out["bonus"]["hp"] + 9850}\n    return out\n')
    open(src, 'w', encoding='utf-8').write(text)
if ORDER == 'lobby_first':
    import tft_set19.lobby  # noqa: F401
    edit()
    from tft_set19 import four_unit_v2 as v, four_unit as f
else:
    from tft_set19 import four_unit_v2 as v, four_unit as f
    edit()
blue = f.load_board('taric_front')
red = copy.deepcopy(blue)
for u in red['units']:
    u.pop('item', None)
a = v.fight(blue, red, seed=1)
try:
    v.reload(); reload_error = None
except Exception as e:
    reload_error = type(e).__name__
FRESH = ("import copy,json,sys; sys.path.insert(0,'.'); from tft_set19 import four_unit_v2 as v, four_unit as f;"
         "blue=f.load_board('taric_front'); red=copy.deepcopy(blue)\n"
         "for u in red['units']: u.pop('item', None)\n"
         "r=v.fight(blue,red,seed=1); print(json.dumps([r['outcome'], r['profile_sha256'], r['duration']]))")
fresh = json.loads(subprocess.run([sys.executable, '-I', '-c', FRESH], capture_output=True, text=True, check=True).stdout)
print(json.dumps({"warm": [a['outcome'], a['profile_sha256'], a['duration']], "changed": v.changed_sources(),
                  "reload_error": reload_error, "fresh": fresh}))
"""


@pytest.mark.parametrize("order", ("lobby_first", "four_unit_v2_first"))
def test_a_source_edited_between_imports_is_attributed_to_the_code_that_runs(tmp_path, order):
    """Catches (follow-up 3a): lobby imported first, its Belt loader edited, then four_unit_v2 imported; the warm
    worker (old code, red 25.7333) and a fresh worker (new code, blue 16.8) reported the same digest, because the
    fingerprint hashed the disk at four_unit_v2's import. Hashes now come from the bytes each module executed."""
    d = _run_copy(tmp_path, _F3A.replace("__ORDER__", order))
    assert d["warm"][0] == "red" and d["warm"][2] == 25.7333
    assert d["fresh"][0] == "blue" and d["fresh"][2] == 16.8
    assert d["warm"][1] != d["fresh"][1]
    assert d["changed"] == ["tft_set19/lobby.py"] and d["reload_error"] == "SourcesChanged"


def test_every_engine_source_is_hashed_from_the_bytes_it_executed():
    import tft_set19
    assert V.loaded_sources() == {f: tft_set19.LOADED[f] for f in V.SOURCES}
    assert V.profile(EXP)["input_sha256"]["tft_set19/lobby.py"] == tft_set19.LOADED["tft_set19/lobby.py"]


def test_the_public_snapshot_view_exposes_identity_only():
    """Catches (follow-up 3b): V.pinned() yielded the live snapshot; setting its rules' time_limit to 0.1 turned the
    seed-950000 eight-unit fight (blue 22.6667) into a 0.1 s timeout under the original hash."""
    X, Y = (FB.load(n) for n in FB.EIGHT)
    a = V.fight(X, Y, seed=950000, profile_name=BOARD)
    with V.pinned() as snap:
        assert set(snap) == {"identity", "doc_sha256", "generation", "files"}
        with pytest.raises(TypeError):
            snap["rules"] = {}
        with pytest.raises(TypeError):
            snap["files"]["combatdata/set19_rules.json"] = "0" * 64
    b = V.fight(X, Y, seed=950000, profile_name=BOARD)
    assert (a["outcome"], a["duration"], a["profile_sha256"]) == (b["outcome"], b["duration"], b["profile_sha256"])
    assert (a["outcome"], a["duration"]) == ("blue", 22.6667)
    rec, units, rules, flex = V.fight_inputs(BOARD)
    rules.time_limit = 0.1  # a caller's copy, never the pinned one
    assert V.fight(X, Y, seed=950000, profile_name=BOARD)["duration"] == 22.6667


_F3C = r"""
# 3(c): a cold load paused right after its byte checks; the time limit edited and reloaded on a second thread.
import json, sys, threading
sys.path.insert(0, '.')
from tft_set19 import four_unit_v2 as V, full_board as FB
paused, release = threading.Event(), threading.Event()
def hook(generation):
    if threading.current_thread().name == "cold":
        paused.set()
        assert release.wait(60)
V._AFTER_LOAD_CHECK = hook
X, Y = (json.loads((FB.BOARDS / f"{n}.json").read_text(encoding="utf-8")) for n in FB.EIGHT)
out = {}
def cold():
    r = V.fight(X, Y, seed=950000, profile_name=FB.PROFILE)
    out["in_flight"] = [r["outcome"], r["duration"], r["profile_sha256"]]
def edit_and_reload():
    p = V.ROOT / "combatdata" / "set19_rules.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["rules"]["combat_time_limit"]["value"] = 0.1
    p.write_text(json.dumps(d, indent=1), encoding="utf-8")
    V.reload()
    out["new_hash"] = V.profile(FB.PROFILE)["sha256"]
a = threading.Thread(target=cold, name="cold"); a.start()
assert paused.wait(60)
b = threading.Thread(target=edit_and_reload, name="reloader"); b.start(); b.join()
release.set(); a.join()
r = V.fight(X, Y, seed=950000, profile_name=FB.PROFILE)
out["later"] = [r["outcome"], r["duration"], r["profile_sha256"]]
print(json.dumps(out))
"""


def test_a_slow_cold_load_cannot_overwrite_a_newer_snapshot(tmp_path):
    """Catches (follow-up 3c): the first (cold) load, released after a reload on another thread had published a new
    snapshot, stored its old snapshot over the new one, so later fights ran the old time limit under the old hash."""
    d = _run_copy(tmp_path, _F3C)
    assert d["in_flight"][:2] == ["blue", 22.6667] and d["in_flight"][2] != d["new_hash"]  # consistent, old data
    assert d["later"] == ["unresolved", 0.1, d["new_hash"]]  # later operations stay on the new generation


_F3D = r"""
# 3(d): a board edited on disk after records() was primed; a unit file edited on disk without reload().
import json, sys
sys.path.insert(0, '.')
from tft_set19 import corrections_v2 as C, four_unit_v2 as V, four_unit as F1, full_board as FB
P = "flex-v2-experimental"
before = C.records(P, (940000,))["mirror:taric_front"][0]["blue"]["sha256"]
bp = F1.BOARDS / "taric_front.json"
d = json.loads(bp.read_text(encoding="utf-8")); d["units"][0]["col"] += 1 if d["units"][0]["col"] < 6 else -1
bp.write_text(json.dumps(d, indent=1), encoding="utf-8")
V.reload()
cached = C.records(P, (940000,))["mirror:taric_front"][0]["blue"]["sha256"]
table = C.hashes()["boards"]["taric_front"]
def status():
    return [s for s in FB.mechanics_sources(FB.EIGHT) if s["mechanic"] == "DA_Yunara19 hp"][0]
src = status()
uf = V.ROOT / src["file"]
u = json.loads(uf.read_text(encoding="utf-8")); u["units"]["DA_Yunara19"]["stats"]["hp"]["status"] = "EDITED_ON_DISK"
uf.write_text(json.dumps(u, indent=1), encoding="utf-8")
no_reload = status()["status"]
h1 = V.profile(FB.PROFILE)["sha256"]
V.reload()
print(json.dumps({"before": before, "cached": cached, "table": table, "original": src["status"],
                  "no_reload": no_reload, "after_reload": status()["status"], "same_hash": h1 == V.profile(FB.PROFILE)["sha256"]}))
"""


def test_result_caches_and_the_evidence_table_follow_the_documents_actually_used(tmp_path):
    """Catches (follow-up 3d): records() kept the board hash of a board edited on disk (the published hash table had
    the new one); the evidence table read unit JSON from disk, reporting an edit the fights did not run."""
    d = _run_copy(tmp_path, _F3D)
    assert d["cached"] == d["table"] != d["before"]
    assert d["no_reload"] == d["original"] != "EDITED_ON_DISK"
    assert d["after_reload"] == "EDITED_ON_DISK" and not d["same_hash"]


def test_one_operation_reads_each_board_file_once():
    with V.pinned():
        a = FB.load("eight_front_anchor")
        a["units"].clear()  # a returned document is a private copy
        b = FB.load("eight_front_anchor")
        assert b["units"] and list(V.operation_boards().values())[0] == V._sha(FB.BOARDS / "eight_front_anchor.json")
    assert V.operation_boards() == {}

# ---- milestone 2, checkpoint 2: eight units ------------------------------------------------------------

def test_eight_unit_boards_are_legal_and_budget_matched():
    """The checkpoint-2 matchup: two level-8 boards of eight units at the same level, unit-gold ceiling, star counts
    and Belt allowance; the 23-vs-13-gold checkpoint-1 pair is not budget-matched and stays a replay benchmark."""
    X, Y = (FB.load(n) for n in FB.EIGHT)
    acc = FB.matched_budget([X, Y])
    assert all(a["level"] == 8 and a["unit_gold"] == 20 and a["belts"] == 2 for a in acc.values())
    for d in (X, Y):
        assert len(d["units"]) == 8 and V.check_legal(d, BOARD)
        assert V.comp(d, BOARD)["unsupported"] is None
    assert {u["champion"] for u in X["units"]} == {u["champion"] for u in Y["units"]}  # same six champions
    with pytest.raises(F1.BoardError, match="not budget-matched"):
        FB.matched_budget([FB.load(n) for n in FB.FORMATIONS])


def test_eight_unit_fights_complete_and_replay_the_published_digest():
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["eight"]
    X, Y = (FB.load(n) for n in FB.EIGHT)
    o = FB.fight(X, Y, seed=FB.SEEDS[0], trace=True)
    assert o["outcome"] in ("blue", "red") and FB.digest(o) == pub["replay"]["digest"]
    for p, res in pub["counts"].items():
        for k, c in res.items():
            assert c == {"fights": 64, "completed": 64, "refused": 0}, (p, k)
            assert sum(pub["tallies"][p][k].values()) == 64


def test_eight_distinct_champions_are_refused_by_name_on_every_path():
    """Catches: a recorded-but-unexecutable champion crashing, being silently dropped or refused with a different
    first blocker depending on seat or unit order. Elise has a record since the eight-distinct follow-up; her first
    undefined ability field is the blocker."""
    D, X = FB.load(FB.DISTINCT), FB.load(FB.EIGHT[0])
    assert len({u["champion"] for u in D["units"]}) == 8 and V.check_legal(D, BOARD)
    recs = [FB.fight(D, X, seed=950000, trace=True), FB.fight(X, D, seed=950000),
            FB.fight(dict(D, units=list(reversed(D["units"]))), X, seed=950000),
            V.fight(D, X, seed=950000, profile_name=FB.CHECKED)]
    for r in recs:
        u = r["unsupported"]
        assert r["outcome"] == "unsupported" and u["stage"] == "roster" and r["duration"] == 0.0
        assert (u["entity"], u["field"]) == ("DA_Elise19", "ability.spider_form_health")
        assert [(e["entity"], e["field"]) for e in u["errors"]][:2] == [("DA_Elise19", "ability.spider_form_health"),
                                                                      ("DA_Syndra19", "ability.bounce_target")]
    assert ev(recs[0]["trace"], "unsupported", stage="roster")
    rows = V.paired(D, X, seeds=[950000], profile_name=BOARD)
    assert [r["a_result"] for r in rows] == ["unsupported", "unsupported"]
    assert V.comp(D, BOARD)["unsupported"]["entity"] == "DA_Elise19"
    bad = copy.deepcopy(D)
    bad["units"][2]["champion"] = "DA_NotAChampion19"
    with pytest.raises(F1.BoardError, match="DA_NotAChampion19"):
        FB.fight(bad, X, seed=950000)
    four = copy.deepcopy(F1.load_board("taric_front"))
    four["units"][0]["champion"] = "DA_Elise19"
    with pytest.raises(F1.BoardError, match="not in profile"):
        V.fight(four, four, seed=0)


# ---- follow-up 4: denominators, budget keys, evidence pointers --------------------------------------------------

def test_aggregate_keeps_timeouts_assumption_dependence_and_refusals_apart():
    rows = [{"outcome": o} for o in ("blue", "red", "red", "draw", "unresolved", "assumption_dependent", "unsupported")]
    a = FB.aggregate(rows)
    assert a == {"fights": 7, "blue": 1, "red": 2, "draw": 1, "resolved": 4, "timeout": 1, "assumption_dependent": 1,
                 "refused": 1, "completed": 6}


def test_published_denominators_come_from_the_primary_records():
    """Catches (follow-up 4): the report called 1,024 eight-unit fights completed; the eight-unit dataset has 512
    primary rows (2 profiles x 4 pairings x 64 seeds), the checkpoint-1 dataset the other 512, and the eight-distinct
    probe one refusal counted separately."""
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))
    for name, results in (("checkpoint_1", pub["results"]), ("checkpoint_2", pub["eight"]["results"])):
        rows = [r for res in results.values() for rs in res.values() for r in rs]
        t = pub["totals"][name]
        assert len(rows) == 512 and t["all"] == FB.aggregate(rows) and (t["profiles"], t["pairings"], t["seeds"]) == (2, 4, 64)
        assert sum(t["by_profile"][p]["fights"] for p in t["by_profile"]) == 512
    eight = pub["totals"]["checkpoint_2"]["all"]
    assert eight["refused"] == 0 and eight["resolved"] + eight["timeout"] + eight["assumption_dependent"] == 512
    assert pub["totals"]["eight_distinct_probe"] == FB.aggregate([{"outcome": "unsupported"}])
    report = (FB.OUT / "report.md").read_text(encoding="utf-8")
    assert f"Primary records: 512 fights (2 profiles x 4 pairings x 64 seeds): {eight['resolved']} resolved" in report


@pytest.mark.parametrize("order", ("renamed_first", "renamed_second"))
def test_matched_budget_checks_each_board_before_keying_by_name(order):
    """Catches (follow-up 4): six_front_wall (23 gold, level 6) renamed eight_front_anchor passed matched_budget with
    the real eight_front_anchor, because the accounting was keyed by display name."""
    good = FB.load("eight_front_anchor")
    bad = dict(FB.load("six_front_wall"), name=good["name"])
    docs = [bad, good] if order == "renamed_first" else [good, bad]
    with pytest.raises(F1.BoardError) as e:
        FB.matched_budget(docs)
    msg = str(e.value)
    assert "23 unit gold over the 20 ceiling" in msg and "level 6" in msg and "2 boards are named" in msg
    pos = 1 if order == "renamed_first" else 2
    assert f"board {pos} ('eight_front_anchor'): level 6" in msg
    with pytest.raises(F1.BoardError, match="2 boards are named"):
        FB.matched_budget([good, copy.deepcopy(good)])
    assert set(FB.matched_budget([FB.load(n) for n in FB.EIGHT])) == set(FB.EIGHT)


def test_every_evidence_pointer_resolves_in_the_json_the_fight_reads():
    """Catches (follow-up 4): the mechanics table named fields without resolvable pointers and gave whole-ability
    statuses, hiding Taric's assumed 2-hex ally radius, Yunara's disputed orb coefficients and missing target/recast
    rules, and Karthus's 0.90 s live timing override."""
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["eight"]
    rows = pub["mechanics_sources"]
    disk = {}
    for r in rows:
        doc = disk.setdefault(r["file"], json.loads((ROOT / r["file"]).read_text(encoding="utf-8")))
        assert FB.pointer_get(doc, r["pointer"]) == r["value"], r["mechanic"]
        if r["evidence"]:
            f, _, ptr = r["evidence"].partition("#")
            FB.pointer_get(disk.setdefault(f, json.loads((ROOT / f).read_text(encoding="utf-8"))), ptr)
    by = {r["mechanic"]: r for r in rows}
    taric = by["DA_Taric19 Good Reverberations: ally_radius_hexes"]
    assert (taric["value"], taric["status"]) == (2, "assumption")
    assert "assumption" in FB.pointer_get(disk["combatdata/set19_units.json"], taric["evidence"].partition("#")[2])
    for k in ("orb_ad", "orb_ap"):
        assert by[f"DA_Yunara19 Cultivation of Teen Spirit: {k}"]["status"] == "conflict"
    assert "alternatives [[17, 26, 40]]" in by["DA_Yunara19 Cultivation of Teen Spirit: orb_damage"]["note"]
    for k in ("orb_target", "recast"):
        assert by[f"DA_Yunara19 Cultivation of Teen Spirit: {k}"]["status"] == "missing"
    k = by["DA_Karthus19 Requiem impact after mana spend (s)"]
    rules = disk["combatdata/set19_rules.json"]
    assert k["value"] == 0.9 == rules["timing_profiles"]["live"]["requiem_impact_after_spend"]
    assert rules["timing_profiles"]["original"]["requiem_impact_after_spend"] is None
    flex = json.loads(V.PROFILES_PATH.read_text(encoding="utf-8"))
    assert flex["defaults"]["timing_profile"] == "live" and "timing_profile" not in flex["profiles"][BOARD]["set"]
    assert "/defaults/timing_profile" in k["origin"] and "overrides the 'original'" in k["note"]
    assert by["rules.step_seconds"]["origin"] == "profile override"
    assert by["rules.order_mode"]["origin"] == "default"
    assert taric["ran"] == pub["effects_ran"]["fights"].get("shield:Taric ally", 0)
    assert k["ran"] == pub["effects_ran"]["fights"]["damage:requiem"] > 0


def test_eight_distinct_shows_its_recorded_traits_not_none():
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["eight"]
    dt = pub["distinct_traits"]
    assert [(t["name"], t["tier"]) for t in dt["active"]] == [("Arcanist", 2), ("Juggernaut", 2)]
    assert [(e["entity"], e["field"]) for e in dt["refused"]] == [("DA_Choreographer19", "tier2.effect"),
                                                                 ("DA_IonicSpark19", "tier3.gift_recipient_selection")]
    assert dt["membership_incomplete"] == []  # Elise's traits now come from her unit record
    assert dt["counts"]["DA_Frontman19"] == 1 and dt["counts"]["DA_IonicSpark19"] == 3
    line = next(x for x in (FB.OUT / "report.md").read_text(encoding="utf-8").splitlines() if x.startswith(f"| {FB.DISTINCT} |"))
    assert "Arcanist 2, Juggernaut 2 (recorded members)" in line and "membership incomplete: none" in line
    assert "| none |" not in line


# ---- follow-up 5: controlled trials ------------------------------------------------------------------------------

def test_controlled_trials_change_one_thing_and_replay_the_published_rows():
    from tft_set19 import full_board_trials as T
    pub = json.loads((FB.OUT / "trials.json").read_text(encoding="utf-8"))
    for k, t in T.trials().items():
        T._same_except(t["base"], t["variant"], "hexes" if t["changed"] == "two hexes only" else "items")
        FB.matched_budget([t["base"], t["variant"]])
        for p in T.PROFILES:
            for seat in ("blue", "red"):
                row = pub["trials"][k]["opponents"]["cross"]["profiles"][p][seat]["rows"][0]
                for which in ("base", "variant"):
                    a, b = (t[which], t["opponent"]) if seat == "blue" else (t["opponent"], t[which])
                    o = V.fight(a, b, seed=row["seed"], profile_name=p)
                    assert T._side(o, seat) == row[which] and T.margin(o, seat) == row[which + "_margin"], (k, p, seat)
                    if p == FB.CHECKED:
                        assert T.replay_settings(a, b, seed=row["seed"], profile_name=p, seat=seat) == \
                            row[which + "_settings"]
                cell = pub["trials"][k]["opponents"]["cross"]["profiles"][p][seat]
                assert cell["win_rate"]["paired_seeds"] == len(cell["rows"]) == 64
                assert {(r["opponent"], r["profile"], r["seat"]) for r in cell["rows"]} == {(t["opponent"]["name"], p, seat)}


def test_moving_both_boards_belts_keeps_the_anchor_formation_ahead():
    """Independent checksum from the review: under the frozen profile, the front anchor's Belts on its 1-star
    Karthus/Yunara and the back carry's on its 1-star Taric/Annie; the anchor formation wins 125/128 (63 + 62)."""
    from tft_set19 import full_board_trials as T
    c = T.belt_swap_checksum()
    assert (c["anchor_wins"], c["anchor_wins_as_blue"], c["anchor_wins_as_red"], c["fights"]) == (125, 63, 62, 128)


# --- Coaching interpretation of the controlled trials (reviews of 6fa1a08 and 50b98d3) --------------------------

def _trials_json():
    return json.loads((FB.OUT / "trials.json").read_text(encoding="utf-8"))


def _trial_cell(trial, opponent, profile_name, seat):
    pub = _trials_json()
    return pub, pub["trials"][trial]["opponents"][opponent]["profiles"][profile_name][seat]


def _row(seed, base, variant, base_margin=0.0, variant_margin=0.0, cell=("opp", "flex-v2-board", "blue"),
         settings=None):
    def basis(res, m):
        return ("missing" if m is None else "baseline_assumption" if res == "assumption_dependent" else
                "timeout" if res == "timeout" else "measured")
    r = {"opponent": cell[0], "profile": cell[1], "seat": cell[2], "seed": seed,
         "base": base, "base_margin": base_margin, "base_margin_basis": basis(base, base_margin),
         "variant": variant, "variant_margin": variant_margin, "variant_margin_basis": basis(variant, variant_margin)}
    if settings is not None:    # {label: ((base result, base margin), (variant result, variant margin))}
        for i, w in enumerate(("base", "variant")):
            r[w + "_settings"] = {k: {"result": v[i][0], "margin": v[i][1]} for k, v in settings.items()}
        r["settings_verified"] = True
    return r


def test_win_rate_compares_only_pairs_where_both_builds_resolve():
    """Acceptance example: front-anchor Belt trial against its own base board, blue seat, checked profile. 64 paired
    seeds, 51 with both builds resolved: 21 win/win, 25 loss/loss, 5 favour frontline Belts, 0 favour backline Belts,
    two-sided exact sign test p = 0.0625 (the 6fa1a08 count, 8 vs 1 at p = 0.0391, scored wins against
    assumption-dependent results)."""
    from tft_set19 import full_board_trials as T
    _pub, cell = _trial_cell("belts_front_anchor", "base_mirror", FB.CHECKED, "blue")
    w = cell["win_rate"]
    assert (w["paired_seeds"], w["eligible_pairs"], w["excluded_pairs"]) == (64, 51, 13)
    assert (w["both_win"], w["both_loss"], w["favours_base"], w["favours_variant"]) == (21, 25, 5, 0)
    assert w["sign_test_p"] == 0.0625 == T.sign_test(0, 5)
    assert sum(w["excluded_reasons"].values()) == 13
    assert all("assumption_dependent" in k for k in w["excluded_reasons"])
    assert cell["verdict"]["category"] != "win_rate"
    assert cell["tally"]["base"]["assumption_dependent"] == 8 and cell["tally"]["variant"]["assumption_dependent"] == 7
    assert T.compare_win_rate(cell["rows"]) == w
    t = T.trials()["belts_front_anchor"]
    key = lambda sd: (t["base"]["name"], FB.CHECKED, "blue", sd)  # noqa: E731
    arms = {wh: {key(sd): T.arm_row(V.fight(t[wh], t["base"], seed=sd, profile_name=FB.CHECKED), "blue",
                                    T.replay_settings(t[wh], t["base"], seed=sd, profile_name=FB.CHECKED, seat="blue"))
                 for sd in FB.SEEDS} for wh in T.ARMS}
    assert T.pair_rows(arms) == cell["rows"]


def test_seed_950002_reverses_the_positioning_margin_when_movement_slows():
    """Review reproduction: back-carry positioning against the front anchor, blue, seed 950002, boards, items, RNG
    and event order fixed. At 1/3 s/hex the corners and centre end at -3780.46 and -3882.86 HP; at 0.5 s/hex at
    -3953.04 and -3500.77; blue loses all four. The seed supports the baseline result but is not robust."""
    from tft_set19 import full_board_trials as T
    t = T.trials()["position_back_carry"]
    got = {w: T.replay_settings(t[w], t["opponent"], seed=950002, profile_name=FB.CHECKED, seat="blue")
           for w in T.ARMS}
    for w, (b, slow) in (("base", (-3780.46, -3953.04)), ("variant", (-3882.86, -3500.77))):
        assert got[w]["baseline"] == {"result": "loss", "margin": b}
        assert got[w]["step_seconds=0.5"] == {"result": "loss", "margin": slow}
        assert {x["result"] for x in got[w].values()} == {"loss"}
    _pub, cell = _trial_cell("position_back_carry", "cross", FB.CHECKED, "blue")
    m, v = cell["margin"], cell["verdict"]
    assert 950002 in m["seeds"]["reverses"] and 950002 not in v["supporting_seeds"]
    assert 950002 in m["by_setting"]["baseline"]["seeds_base_higher"]
    assert 950002 in m["by_setting"]["step_seconds=0.5"]["seeds_variant_higher"]
    # independent aggregate controls: corners 46/18 at baseline, 47/17 at 0.5 s/hex with sequential events
    base, slow = m["by_setting"]["baseline"], m["by_setting"]["step_seconds=0.5"]
    assert (base["base_higher"], base["variant_higher"], slow["base_higher"], slow["variant_higher"]) == (46, 18, 47, 17)
    assert m["settings_verified"] and m["robust_direction"] == "base"
    assert (v["category"], v["direction"], v["kind"]) == ("margin", "base", "smaller loss")
    assert len(v["supporting_seeds"]) == len(m["seeds"]["robust_base"]) < 46
    md = (FB.OUT / "trials.md").read_text(encoding="utf-8")
    assert "950002" not in md or "+2" in md


def test_a_margin_preference_needs_every_checked_setting():
    """Front-anchor Belt holders against the back carry, blue: baseline margins favour the variant 40/24
    (p = 0.05994), slower movement alone 41/23 (p = 0.03277); red does not corroborate. The seat-specific result
    is shown and the overall verdict stays 'no recommendation'."""
    from tft_set19 import full_board_trials as T
    pub, cell = _trial_cell("belts_front_anchor", "cross", FB.CHECKED, "blue")
    by = cell["margin"]["by_setting"]
    assert (by["baseline"]["variant_higher"], by["baseline"]["base_higher"]) == (40, 24)
    assert by["baseline"]["sign_test_p"] == pytest.approx(0.05994119, rel=1e-6) == T.sign_test(40, 24)
    assert (by["step_seconds=0.5"]["variant_higher"], by["step_seconds=0.5"]["base_higher"]) == (41, 23)
    assert by["step_seconds=0.5"]["sign_test_p"] == pytest.approx(0.03276579, rel=1e-6)
    v = cell["verdict"]
    assert v["direction"] is None and v["settings_significant"] == {"step_seconds=0.5": "variant",
                                                                     "step_seconds=0.5 + order_mode=simultaneous_damage": "variant"}
    assert "significant only under step_seconds=0.5" in v["text"]
    red = pub["trials"]["belts_front_anchor"]["opponents"]["cross"]["profiles"][FB.CHECKED]["red"]
    assert not red["verdict"]["settings_significant"]
    sc = pub["trials"]["belts_front_anchor"]["opponents"]["cross"]["scope"]
    assert sc["prefer"] is None and sc["text"].startswith("no recommendation")


def test_margin_not_robust_when_a_checked_setting_disagrees():
    from tft_set19 import full_board_trials as T
    cell = ("opp", FB.CHECKED, "blue")
    rows = []
    for i in range(10):
        st = {"baseline": (("loss", -500.0), ("loss", -400.0)),
              "step_seconds=0.5": (("loss", -500.0), ("loss", -400.0 if i < 5 else -600.0))}
        rows.append(_row(i, "loss", "loss", -500.0, -400.0, cell=cell, settings=st))
    w, m = T.compare_win_rate(rows), T.compare_margin(rows)
    assert m["by_setting"]["baseline"]["direction"] == "variant" and m["robust_direction"] is None
    assert m["seeds"]["reverses"] == [5, 6, 7, 8, 9] and m["seeds"]["robust_variant"] == [0, 1, 2, 3, 4]
    v = T.cell_verdict(rows, w, m)
    assert (v["category"], v["direction"], v["baseline_direction"]) == ("margin_not_robust", None, "variant")
    assert v["settings_not_significant"] == ["step_seconds=0.5"]
    # an unverified replay never supports a robust claim
    for r in rows:
        r["settings_verified"] = False
    assert T.compare_margin(rows)["robust_direction"] is None


def test_inconclusive_differences_are_not_reported_as_no_difference():
    """Acceptance example: frozen back-carry positioning trial against its own base board. Centring the carries
    raised observed wins 38 -> 47 (blue) and 26 -> 34 (red) with paired p = 0.1221 and 0.2153: inconclusive on these
    64 seeds, with the counts visible, not 'no difference'."""
    pub = _trials_json()
    opp = pub["trials"]["position_back_carry"]["opponents"]["base_mirror"]
    for seat, wins, p in (("blue", (38, 47), 0.1221), ("red", (26, 34), 0.2153)):
        c = opp["profiles"][FB.PROFILE][seat]
        assert (c["tally"]["base"]["win"], c["tally"]["variant"]["win"]) == wins
        assert c["win_rate"]["sign_test_p"] == pytest.approx(p, abs=5e-5)
        assert c["verdict"]["category"] == "inconclusive" and c["verdict"]["direction"] is None
        assert c["verdict"]["text"].startswith("inconclusive on these 64 seeds: wins %d → %d" % wins)
    assert opp["scope"]["prefer"] is None and "inconclusive on these 64 seeds" in opp["scope"]["text"]
    md = (FB.OUT / "trials.md").read_text(encoding="utf-8")
    assert "no difference" not in md and "no difference" not in json.dumps(pub)
    assert "inconclusive on these 64 seeds: wins 38 → 47" in md


def test_conclusions_distinguish_identical_inconclusive_win_rate_and_smaller_loss():
    pub = _trials_json()["trials"]
    cat = lambda k, o, p, s: pub[k]["opponents"][o]["profiles"][p][s]["verdict"]  # noqa: E731
    v = cat("belts_front_anchor", "cross", FB.PROFILE, "blue")
    assert v["category"] == "identical_outcomes" and v["eligible_pairs"] == 64
    assert "identical outcomes on all 64 eligible pairs of 64" in v["text"]
    for k, d in (("position_back_carry", "base"), ("belts_back_carry", "variant")):
        v = cat(k, "cross", FB.PROFILE, "blue")
        assert (v["category"], v["direction"], v["kind"], v["identical_outcomes"]) == ("margin", d, "smaller loss", True)
        assert v["outcome_classes"]["smaller_loss"] == len(v["supporting_seeds"])
    # red: the variant won one supporting seed, so the margin claim is not called a smaller loss there
    v = cat("belts_back_carry", "cross", FB.PROFILE, "red")
    assert v["category"] == "margin" and v["kind"] != "smaller loss"
    assert (v["outcome_classes"]["loss_to_win"], v["outcome_classes"]["smaller_loss"]) == (1, 58)
    s = pub["belts_back_carry"]["opponents"]["base_mirror"]["scope"]
    assert s["prefer"] is None and "`flex-v2-board` red: variant win rate" in s["text"]
    for k, t in pub.items():
        for o in t["opponents"].values():
            for p, res in o["profiles"].items():
                for seat, c in res.items():
                    v, rows = c["verdict"], {r["seed"]: r for r in c["rows"]}
                    if v["category"] == "win_rate":
                        assert all(rows[sd][v["direction"]] == "win" for sd in v["supporting_seeds"])
                    if v["category"] == "margin":
                        other = "base" if v["direction"] == "variant" else "variant"
                        for sd in v["supporting_seeds"]:
                            r = rows[sd]
                            if p == FB.CHECKED:     # higher under every setting
                                assert all(r[v["direction"] + "_settings"][lab]["margin"] >
                                           r[other + "_settings"][lab]["margin"] for lab in r["base_settings"])
                            else:
                                assert r[v["direction"] + "_margin"] > r[other + "_margin"]


def test_smaller_loss_and_larger_win_need_both_arms_results():
    from tft_set19 import full_board_trials as T
    rows = [_row(1, "loss", "win", -100.0, 200.0), _row(2, "win", "win", 100.0, 300.0),
            _row(3, "loss", "loss", -300.0, -100.0), _row(4, "draw", "win", 0.0, 50.0)]
    c = T._outcome_classes(rows, [1, 2, 3, 4], "variant", None)
    assert c == {"smaller_loss": 1, "larger_win": 1, "both_draw": 0, "loss_to_win": 1, "draw_to_win": 1,
                 "loss_to_draw": 0, "win_to_loss": 0, "win_to_draw": 0, "draw_to_loss": 0, "varies_by_setting": 0,
                 "other": 0}
    assert T._kind(c) == "higher surviving-HP margin (1 smaller loss, 1 larger win, 1 loss to win, 1 draw to win)"
    assert T._kind(T._outcome_classes(rows, [3], "variant", None)) == "smaller loss"
    assert T._kind(T._outcome_classes(rows, [2], "variant", None)) == "larger win"
    assert T._kind(T._outcome_classes(rows, [], "variant", None)) == "higher surviving-HP margin (no pairs)"


def test_no_usable_evidence_gives_no_outcome_conclusion():
    from tft_set19 import full_board_trials as T
    empty_w, empty_m = T.compare_win_rate([]), T.compare_margin([])
    v = T.cell_verdict([], empty_w, empty_m)
    assert (v["category"], v["direction"], v["identical_outcomes"]) == ("no_pairs", None, False)
    for res in ("refused", "assumption_dependent"):
        m0 = None if res == "refused" else 10.0
        rows = [_row(i, res, res, m0, m0) for i in range(5)]
        w, m = T.compare_win_rate(rows), T.compare_margin(rows)
        v = T.cell_verdict(rows, w, m)
        assert (v["category"], v["identical_outcomes"], w["paired_seeds"], w["eligible_pairs"]) == \
            ("no_eligible_pairs", False, 5, 0), res
        assert T._cell_text(v, w, m, {"base": "B", "variant": "V"}).startswith("no outcome conclusion")
    # some pairs resolve: an identical-outcomes claim states its denominator
    rows = [_row(1, "win", "win", 10.0, 10.0), _row(2, "loss", "loss", -5.0, -5.0), _row(3, "refused", "refused", None, None),
            _row(4, "assumption_dependent", "win", 3.0, 4.0)]
    w, m = T.compare_win_rate(rows), T.compare_margin(rows)
    v = T.cell_verdict(rows, w, m)
    assert (v["category"], v["eligible_pairs"], v["paired_seeds"]) == ("identical_outcomes", 2, 4)
    assert T._cell_text(v, w, m, {"base": "B", "variant": "V"}).startswith("identical outcomes on all 2 eligible pairs of 4")


def test_a_batch_with_zero_eligible_pairs_reaches_no_conclusion():
    from tft_set19 import full_board_trials as T
    rows = [_row(1, "assumption_dependent", "win", 50.0, 900.0), _row(2, "timeout", "timeout", 10.0, 20.0),
            _row(3, "refused", "refused", None, None), _row(4, "win", "assumption_dependent", 300.0, -40.0)]
    w = T.compare_win_rate(rows)
    assert (w["paired_seeds"], w["eligible_pairs"], w["excluded_pairs"]) == (4, 0, 4)   # each seed counted once
    assert w["sign_test_p"] is None and w["favours_variant"] == w["favours_base"] == 0
    assert w["excluded_reasons"] == {"base assumption_dependent, variant win": 1, "base refused, variant refused": 1,
                                     "base timeout, variant timeout": 1, "base win, variant assumption_dependent": 1}
    m = T.compare_margin(rows)
    b = m["baseline"]
    assert (b["resolved"]["pairs"], b["timeout"]["pairs"], b["disputed"]["pairs"], m["excluded_pairs"]) == (0, 1, 2, 1)
    assert b["timeout"]["seeds_variant_higher"] == [2]        # measured timeout HP kept, labelled apart
    v = T.cell_verdict(rows, w, m)
    assert (v["category"], v["direction"]) == ("no_eligible_pairs", None)


def test_a_missing_hp_margin_is_not_a_measured_zero():
    from tft_set19 import full_board_trials as T
    refused = {"outcome": "unsupported", "survivors": None}
    draw = {"outcome": "draw", "survivors": []}
    assert T.margin(refused, "blue") is None and T.margin(draw, "blue") == 0.0
    a = T.arm_row(refused, "blue")
    assert (a["result"], a["margin"], a["margin_basis"]) == ("refused", None, "missing")
    assert T.arm_row(draw, "red")["margin_basis"] == "measured"
    rows = [_row(1, "loss", "loss", -100.0, -50.0), _row(2, "loss", "refused", -100.0, None),
            _row(3, "loss", "loss", -100.0, -60.0), _row(4, "draw", "loss", 0.0, -10.0)]
    m = T.compare_margin(rows)
    g = m["baseline"]["resolved"]
    assert g["pairs"] == 3 and m["excluded_reasons"] == {"variant has no survivor data (refused)": 1}
    assert g["variant_mean"] == pytest.approx((-50 - 60 - 10) / 3)      # the refused seed is not averaged as 0
    assert g["seeds_variant_higher"] == [1, 3] and g["seeds_base_higher"] == [4]
    rows.append(_row(5, "assumption_dependent", "loss", 400.0, -10.0))
    m = T.compare_margin(rows)
    assert m["baseline"]["resolved"]["pairs"] == 3 and m["baseline"]["disputed"]["seeds_base_higher"] == [5]
    for t in _trials_json()["trials"].values():
        for o in t["opponents"].values():
            for res in o["profiles"].values():
                for c in res.values():
                    for r in c["rows"]:
                        for w in T.ARMS:
                            assert (r[w + "_margin_basis"] == "baseline_assumption") == (r[w] == "assumption_dependent")
                    b = c["margin"]["baseline"]
                    assert sum(b[k]["pairs"] for k in ("resolved", "timeout", "disputed")) + \
                        c["margin"]["excluded_pairs"] == len(c["rows"])


def test_hp_differences_are_paired_and_rounded_once():
    """Mean differences come from paired variant-minus-base margins, rounded once for display: the checked red
    front-anchor mirror's resolved pairs average -408.4051 HP and display -408.4 (a difference of rounded means
    gave -408.5). p-values stay at full precision."""
    from tft_set19 import full_board_trials as T
    _pub, cell = _trial_cell("belts_front_anchor", "base_mirror", FB.CHECKED, "red")
    g = cell["margin"]["baseline"]["resolved"]
    diffs = [r["variant_margin"] - r["base_margin"] for r in cell["rows"]
             if r["base"] in T.RESOLVED and r["variant"] in T.RESOLVED]
    assert g["pairs"] == len(diffs) == 51
    assert g["mean_difference"] == pytest.approx(sum(diffs) / 51) == pytest.approx(-408.4051, abs=1e-4)
    assert T._hp(g["mean_difference"]) == "-408.4"
    assert "| -408.4 |" in (FB.OUT / "trials.md").read_text(encoding="utf-8")
    assert T.sign_test(150, 117) == pytest.approx(0.04998318, rel=1e-6) and T.sign_test(150, 117) < T.SIGNIFICANCE
    assert T.sign_test(54, 10) == pytest.approx(1.9965e-8, rel=1e-4)
    assert T._p(T.sign_test(150, 117)) == "0.04998" and T._p(T.sign_test(54, 10)) == "2e-08"
    pub = _trials_json()
    bf = pub["trials"]["belts_back_carry"]["opponents"]["cross"]["profiles"][FB.PROFILE]["blue"]["margin"]
    assert bf["baseline"]["resolved"]["sign_test_p"] == T.sign_test(54, 10)        # not rounded to 0.0000


def test_scope_follows_the_seeds_actually_evaluated():
    from tft_set19 import full_board_trials as T
    with pytest.raises(ValueError, match="no seeds selected"):
        T.select_seeds([])
    with pytest.raises(ValueError, match="no seeds selected"):
        T.run_trial(T.trials()["position_back_carry"], seeds=iter(()))
    assert T.select_seeds([5, 3, 5, 3, 9]) == (5, 3, 9)
    t = T.trials()["position_back_carry"]
    one = T.run_trial(t, seeds=[42])
    sc = one["opponents"]["cross"]["scope"]
    assert one["seeds"] == [42] and sc["applies_to"]["seeds"] == [42] and "42 (1 seed)" in sc["text"]
    assert "950000" not in sc["text"] and "64" not in sc["text"]
    for o in one["opponents"].values():
        for res in o["profiles"].values():
            for c in res.values():
                assert [r["seed"] for r in c["rows"]] == [42] and c["win_rate"]["paired_seeds"] == 1
    gen = (s for s in (950009, 950001, 950009, 950005))            # one-shot, noncontiguous, repeated
    sparse = T.run_trial(t, seeds=gen)
    assert sparse["seeds"] == [950009, 950001, 950005]
    for o in sparse["opponents"].values():
        assert "950009, 950001, 950005 (3 seeds)" in o["scope"]["text"]
        for res in o["profiles"].values():
            for c in res.values():
                assert sorted(r["seed"] for r in c["rows"]) == [950001, 950005, 950009]
    c = T.belt_swap_checksum(seeds=(s for s in (950000, 950000)))
    assert (c["seeds"], c["fights"]) == ([950000], 2)


def test_collect_and_render_keep_a_sparse_selection_reconstructible():
    from tft_set19 import full_board_trials as T
    d = T.collect(seeds=iter([950003, 950001, 950003]))
    assert d["seeds"] == [950003, 950001] and d["seed_selection"] == {"requested": 3, "unique": 2, "duplicates_dropped": 1}
    assert d["belt_swap_checksum"]["seeds"] == [950003, 950001] and d["belt_swap_checksum"]["fights"] == 4
    assert all(t["seeds"] == [950003, 950001] for t in d["trials"].values())
    md = T.render(d)
    assert "950003, 950001 (2 seeds)" in md and "950000-950063" not in md and "64 seeds" not in md


def test_checked_setting_replays_match_the_engines_own_assumption_check():
    for t in _trials_json()["trials"].values():
        for o in t["opponents"].values():
            for p, res in o["profiles"].items():
                for c in res.values():
                    for r in c["rows"]:
                        if p == FB.CHECKED:
                            assert r["settings_verified"] is True
                            assert list(r["base_settings"]) == ["baseline", "order_mode=simultaneous_damage",
                                                                "step_seconds=0.5",
                                                                "step_seconds=0.5 + order_mode=simultaneous_damage"]
                            for w in ("base", "variant"):
                                assert r[w + "_settings"]["baseline"]["margin"] == r[w + "_margin"]
                        else:
                            assert "base_settings" not in r and c["margin"]["sensitivity"].startswith("unverified")


def test_trial_fixtures_are_read_as_utf8_under_a_non_utf8_default(tmp_path):
    """The published trial files contain '→'. Under Windows' CP1252 default, ``read_text()`` without an encoding
    misreads them; the tests read them as UTF-8. Here a child interpreter runs with a non-UTF-8 locale (C locale,
    no coercion, UTF-8 mode off), so its default text encoding is ASCII: the default read fails or differs, the
    explicit read finds the text."""
    import os
    import subprocess
    import sys
    code = (
        "import locale, pathlib, sys\n"
        "enc = locale.getpreferredencoding(False)\n"
        "print('ENCODING', enc)\n"
        "p = pathlib.Path(sys.argv[1])\n"
        "needle = 'wins 38 \\u2192 47'\n"
        "assert 'inconclusive on these 64 seeds: ' + needle in p.read_text(encoding='utf-8')\n"
        "try:\n"
        "    default_ok = needle in p.read_text()\n"
        "except UnicodeDecodeError:\n"
        "    default_ok = False\n"
        "print('DEFAULT_OK', default_ok)\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LC_", "LANG", "PYTHONUTF8", "PYTHONIOENCODING"))}
    env.update(LC_ALL="C", PYTHONCOERCECLOCALE="0", PYTHONUTF8="0")
    r = subprocess.run([sys.executable, "-X", "utf8=0", "-c", code, str(FB.OUT / "trials.md")], env=env,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    enc = r.stdout.split("ENCODING ", 1)[1].split()[0].lower().replace("-", "").replace("_", "")
    if enc in ("utf8",):
        pytest.skip("this platform gives a UTF-8 default even in the C locale")
    assert "DEFAULT_OK False" in r.stdout        # the default encoding really cannot read the fixture


def test_evidence_paths_are_serialized_with_forward_slashes():
    from pathlib import PureWindowsPath
    assert FB.evidence_id(PureWindowsPath(r"C:\repo\tft-set19\combatdata\set19_flex_v2.json"),
                          PureWindowsPath(r"C:\repo\tft-set19")) == "combatdata/set19_flex_v2.json"
    assert FB.evidence_id(V.PROFILES_PATH, V.ROOT) == "combatdata/set19_flex_v2.json"
    text = (FB.OUT / "results.json").read_text(encoding="utf-8")
    assert "\\\\" not in text
    for row in json.loads(text)["eight"]["mechanics_sources"]:
        assert "\\" not in row["file"] and "\\" not in (row["origin"] or "")


def test_pairs_cannot_cross_seeds_seats_opponents_or_profiles():
    from tft_set19 import full_board_trials as T
    a = {"result": "win", "margin": 1.0, "margin_basis": "measured"}
    with pytest.raises(ValueError, match="not paired"):
        T.pair_rows({"base": {("o", "p", "blue", 1): a}, "variant": {("o", "p", "red", 1): a}})
    with pytest.raises(ValueError, match="one row per seed"):
        T.compare_win_rate([_row(1, "win", "win"), _row(1, "loss", "win")])
    with pytest.raises(ValueError, match="one row per seed"):
        T.compare_win_rate([_row(1, "win", "win"), _row(2, "win", "win", cell=("opp", "flex-v2-board", "red"))])


def test_draws_count_as_not_a_win_for_the_win_rate():
    from tft_set19 import full_board_trials as T
    w = T.compare_win_rate([_row(1, "draw", "loss"), _row(2, "win", "draw"), _row(3, "draw", "draw")])
    assert (w["eligible_pairs"], w["favours_base"], w["favours_variant"], w["neither_win_with_draw"]) == (3, 1, 0, 2)
    assert (w["base_draws"], w["variant_draws"]) == (2, 2) and "not a win" in w["draw_rule"]


# ---- eight distinct champions: Elise's record, Xayah, the replacement board ---------------------------------------

def _xayah_fixture(armor=40, star=1, xayah_seat="blue"):
    other = "red" if xayah_seat == "blue" else "blue"
    return {xayah_seat: {"name": "x", "level": 1, "units": [{"champion": "DA_Xayah19", "star": star, "row": 1, "col": 4}]},
            other: {"name": "k", "level": 1, "units": [{"champion": "DA_Karthus19", "star": 1, "row": 1, "col": 4,
                                                        "slot": "near"}]},
            "setup": {f"{xayah_seat}:DA_Xayah19": {"mana": 60},
                      f"{other}:near": {"armor": armor, "max_hp": 10000, "hp": 10000}}}


@pytest.mark.parametrize("seat", ["blue", "red"])
def test_xayah_lands_thirty_feathers_and_strips_one_armor_after_each(seat):
    """Hand check: 1-star Xayah (55 AD, 100 AP) -> 0.23 x 55 + 3 x 100/100 = 15.65 raw per feather. Against 40
    Armor the k-th feather (k = 0..29) deals 15.65 x 100 / (140 - k): 11.179, 11.259, ... 14.099; Armor ends at 10.
    Catches: OP.GG's combined 26 used as AD%, the reduction applied before the hit, or a seat-dependent result."""
    other = "red" if seat == "blue" else "blue"
    t = C.run(C.build(_xayah_fixture(xayah_seat=seat), BOARD))["trace"]
    cast = ev(t, "ability", unit=f"{seat}:DA_Xayah19")[0]
    assert cast["t"] == 0.5 and cast["per_hit"] == 15.65 and cast["armor_before"] == 40
    hits = [e for e in ev(t, "damage", source="feather") if e["t"] == cast["t"]]
    assert len(hits) == 30 and all(h["raw"] == 15.65 and h["target_unit"] == f"{other}:near" for h in hits)
    assert [h["post"] for h in hits] == [round(15.65 * 100 / (140 - k), 3) for k in range(30)]
    assert hits[0]["post"] == 11.179 and hits[-1]["post"] == 14.099
    end = ev(t, "ability_state", unit=f"{seat}:DA_Xayah19")[0]
    assert end["feathers_landed"] == 30 and end["armor_after"] == 10


@pytest.mark.parametrize("seat", ["blue", "red"])
def test_xayah_refuses_a_feather_that_would_take_armor_below_zero(seat):
    """Catches: Armor clamped at 0 or allowed to go negative, either of which no source states."""
    r = C.run(C.build(_xayah_fixture(armor=20, xayah_seat=seat), BOARD))
    assert r["outcome"] == "unsupported"
    assert (r["unsupported"]["entity"], r["unsupported"]["field"]) == ("DA_Xayah19", "ability.armor_floor")
    assert len(ev(r["trace"], "damage", source="feather")) == 21  # 20 reductions to 0, then the 21st hit lands


def test_three_star_xayah_is_refused_on_the_conflicting_feather_count():
    r = C.run(C.build(_xayah_fixture(star=3), BOARD))
    assert (r["unsupported"]["entity"], r["unsupported"]["field"]) == ("DA_Xayah19", "ability.feathers")


def test_elise_and_xayah_records_label_each_value_by_source():
    """Catches: a single-source value presented as corroborated, or Elise fielded on a guessed ability."""
    rec, units, *_ = V.fight_inputs(BOARD)
    doc = json.loads((ROOT / "combatdata" / "set19_units_board_v3.json").read_text(encoding="utf-8"))["units"]
    e, x = doc["DA_Elise19"], doc["DA_Xayah19"]
    # the build card (review of 9f3c1e0) adds a second source for the wiki-only AD and range
    assert {k: v["status"] for k, v in e["stats"].items()} == {k: "agree" for k in e["stats"]}
    assert (e["stats"]["ad"]["build_card"], e["stats"]["range"]["build_card"], e["role"]["status"]) == (50, 1, "agree")
    assert [e["stats"][k]["value"] for k in ("hp", "ad", "attack_speed", "armor", "mr", "range", "mana_start",
                                             "mana_max")] == [700, 50, 0.6, 40, 40, 1, 60, 120]
    assert e["traits"]["value"] == ["Ionic Spark", "Frontman"] and e["traits"]["status"] == "agree"
    assert [k for k, v in e["ability"]["fields"].items() if v["status"] == "missing"] == [
        "spider_form_health", "webbing_target", "webbing_path"]
    assert x["ability"]["fields"]["armor_floor"]["status"] == "missing"
    assert x["ability"]["params"]["feathers"] == [30, 30, None]
    assert [a + p for a, p in zip([23, 35, 150], x["ability"]["params"]["feather_ap"])] == [26, 40, 166]  # OP.GG
    assert "DA_Xayah19" in rec["roster"] and "DA_Elise19" not in rec["roster"]
    assert rec["excluded_fields"]["DA_Elise19"] == "ability.spider_form_health"
    assert units["DA_Elise19"].traits == ("Ionic Spark", "Frontman") and units["DA_Xayah19"].cost == 4
    for name in ("flex-v2-experimental", "flex-v2-strict", "flex-v2-open"):  # only the board profiles field them
        assert "DA_Xayah19" not in V.profile(name)["roster"]
    src = json.loads((ROOT / "research" / "combat-19.1" / "eight_distinct_extract.json").read_text(encoding="utf-8"))
    assert src["wiki"]["raw_sha256"] == json.loads((ROOT / "research" / "combat-19.1" /
                                                   "wiki_unitdata_set19_extract.json").read_text(encoding="utf-8"))["raw_sha256"]


def test_replacement_board_reaches_elise_then_ionic_spark_three_from_both_seats():
    """Catches: the replacement board resolving by dropping Elise, or a first blocker that depends on seat or on
    unit order. Duplicates never count toward the eight."""
    D = FB.load("eight_distinct_xayah")
    assert len({u["champion"] for u in D["units"]}) == len(D["units"]) == 8 and V.check_legal(D, BOARD)
    for opp in FB.EIGHT:
        O = FB.load(opp)
        for r in (FB.fight(D, O, seed=950000), FB.fight(O, D, seed=950000),
                  FB.fight(dict(D, units=list(reversed(D["units"]))), O, seed=950000),
                  V.fight(O, D, seed=950000, profile_name=FB.CHECKED)):
            u = r["unsupported"]
            assert r["outcome"] == "unsupported" and u["stage"] == "roster"
            assert [(e["entity"], e["field"]) for e in u["errors"]] == [
                ("DA_Elise19", "ability.spider_form_health"), ("DA_IonicSpark19", "tier3.gift_recipient_selection")]


@pytest.mark.parametrize("seat", ["blue", "red"])
def test_xayah_fights_a_full_board_from_either_seat_and_unit_order(seat):
    """Catches: Xayah only working in one seat, or the result depending on how the board file lists its units."""
    S, O = FB.load(FB.XAYAH_BOARD), FB.load(FB.EIGHT[0])
    R = dict(S, units=list(reversed(S["units"])))
    pair = (lambda x, sd, **k: FB.fight(x, O, seed=sd, **k)) if seat == "blue" else \
        (lambda x, sd, **k: FB.fight(O, x, seed=sd, **k))
    a, b = pair(S, 950001, trace=True), pair(R, 950001)
    assert a["outcome"] in ("blue", "red") and ev(a["trace"], "ability", unit=f"{seat}:DA_Xayah19")
    assert (a["outcome"], a["duration"], a["survivors"]) == (b["outcome"], b["duration"], b["survivors"])
    if seat == "red":  # seed 950000 from the red seat reaches the Armor floor; reversing the list changes nothing
        for r in (pair(S, 950000), pair(R, 950000)):
            assert (r["outcome"], r["unsupported"]["field"]) == ("unsupported", "ability.armor_floor")


def test_published_distinct_section_matches_a_fresh_run():
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["eight"]["distinct"]
    S, O = FB.load(FB.XAYAH_BOARD), FB.load(FB.EIGHT[0])
    again = FB.fight(S, O, seed=950000, trace=True)
    assert pub["xayah_replay"]["digest"] == FB.digest(again)
    assert pub["xayah_replay"]["cast"]["per_hit"] == pytest.approx(0.23 * 55 + 3 * 1.12)  # Arcanist 2: 112 AP
    assert set(pub["probes"]) == set(FB.DISTINCT_PROBES)
    md = (FB.OUT / "report.md").read_text(encoding="utf-8")
    assert "### Eight distinct champions: which gate each board reaches" in md and "ability.armor_floor" in md


# --- Review of 9f3c1e0, section 1: setting identity, settled-fight margins, draw wording -------------------------

def _patched_check(monkeypatch, check):
    """Reload the profiles with ``flex-v2-board-checked``'s assumption_check replaced (restored by the caller)."""
    real = V._lf

    def lf(path):
        raw = real(path)
        if path.name != "set19_flex_v2.json":
            return raw
        doc = json.loads(raw)
        doc["profiles"][FB.CHECKED]["set"]["assumption_check"] = check
        return json.dumps(doc).encode()
    monkeypatch.setattr(V, "_lf", lf)
    V.reload()


@pytest.mark.parametrize("check, ids", [
    ({"rules.step_seconds.value": [0.5]}, ["baseline", "step_seconds=0.5"]),
    ({"rules.step_seconds.value": [1 / 3, 0.50001, 0.50002],
      "rules.order_mode.value": ["sequential", "simultaneous_damage"]},
     ["baseline", "order_mode=simultaneous_damage", "step_seconds=0.50001", "step_seconds=0.50002",
      "step_seconds=0.50001 + order_mode=simultaneous_damage", "step_seconds=0.50002 + order_mode=simultaneous_damage"]),
])
def test_trial_settings_are_the_engines_settings_by_exact_value(monkeypatch, check, ids):
    """Review of 9f3c1e0, 1(d): a list without the profile's own value still plays the baseline (was
    KeyError('baseline')), and 0.50001/0.50002 stay two settings (were merged into one '0.5' label, four of six
    saved and marked verified). Real fights, both seats."""
    from tft_set19 import full_board_trials as T
    t = T.trials()["belts_front_anchor"]
    try:
        _patched_check(monkeypatch, check)
        st = T.settings_of(FB.CHECKED)
        assert [x["id"] for x in st] == ids
        assert len({x["label"] for x in st}) == len(st)          # display labels never merge two settings
        rec, _u, _r, flex = V.fight_inputs(FB.CHECKED)
        # the same settings the engine plays (the trial lists them baseline first, then by how many fields change)
        assert sorted(T.setting_id(c) for c in V.assumption_settings(rec, flex)[2]) == sorted(ids[1:])
        for seat in ("blue", "red"):
            a, b = (t["base"], t["opponent"]) if seat == "blue" else (t["opponent"], t["base"])
            o = V.fight(a, b, seed=950000, profile_name=FB.CHECKED)
            assert len(o["assumption_check"]["variants"]) == len(ids) - 1
            got = T.replay_settings(a, b, seed=950000, profile_name=FB.CHECKED, seat=seat)
            assert list(got) == ids
            row = T.arm_row(o, seat, got)
            assert row["settings_verified"] is True
            # a replay that dropped a setting, or merged two, is not verified
            short = {k: v for k, v in got.items() if k != ids[-1]}
            assert T._settings_verified(o, seat, short) is False
    finally:
        monkeypatch.undo()
        V.reload()


def test_timed_out_hp_never_decides_a_settled_fight_margin():
    """Review of 9f3c1e0, 1(c): one settled pair tied in HP plus six pairs that time out under every setting with the
    variant ahead. The six timeouts are reported apart and give no margin preference (they gave 6-0, p = 0.03125,
    under every setting)."""
    from tft_set19 import full_board_trials as T
    cell = ("opp", FB.CHECKED, "blue")
    labs = ("baseline", "step_seconds=0.5")
    rows = [_row(0, "loss", "loss", -300.0, -300.0, cell=cell,
                 settings={k: (("loss", -300.0), ("loss", -300.0)) for k in labs})]
    for i in range(1, 7):
        rows.append(_row(i, "timeout", "timeout", -100.0, 200.0, cell=cell,
                         settings={k: (("timeout", -100.0), ("timeout", 200.0)) for k in labs}))
    w, m = T.compare_win_rate(rows), T.compare_margin(rows)
    for k in labs:
        assert (m["by_setting"][k]["pairs"], m["by_setting"][k]["tied"], m["by_setting"][k]["direction"]) == (1, 1, None)
        assert m["by_setting"][k]["excluded_reasons"] == {"timeout/timeout": 6}
        to = m["by_setting_timeout"][k]
        assert (to["pairs"], to["variant_higher"], to["base_higher"]) == (6, 6, 0)
    assert m["baseline"]["resolved"]["pairs"] == 1 and m["baseline"]["timeout"]["pairs"] == 6
    assert m["robust_direction"] is None and m["seeds"]["incomplete"] == [1, 2, 3, 4, 5, 6]
    v = T.cell_verdict(rows, w, m)
    assert v["direction"] is None and v["settings_significant"] == {}
    v["text"] = T._cell_text(v, w, m, {"base": "B", "variant": "X"})
    assert "timed-out HP kept apart, not used: profile run 6 pairs (variant higher 6, lower 0, tied 0)" in v["text"]
    assert "step_seconds=0.5 6 pairs" in v["text"]


def test_win_rate_narration_names_draws_and_states_its_cohort():
    """Review of 9f3c1e0, 1(b)/(c): a draw counts as not a win for the statistic, but a draw->win pair is narrated as
    draw to win (it was called loss to win); the headline cohort and each setting's own cohort are both stated."""
    from tft_set19 import full_board_trials as T
    cell = ("opp", FB.CHECKED, "blue")
    rows = [_row(0, "draw", "win", 0.0, 50.0, cell=cell, settings={"baseline": (("draw", 0.0), ("win", 50.0)),
                                                                   "step_seconds=0.5": (("loss", -9.0), ("win", 9.0))}),
            _row(1, "win", "loss", 40.0, -40.0, cell=cell, settings={"baseline": (("win", 40.0), ("loss", -40.0)),
                                                                     "step_seconds=0.5": (("win", 1.0), ("draw", 0.0))}),
            _row(2, "assumption_dependent", "loss", 5.0, -5.0, cell=cell,
                 settings={"baseline": (("win", 5.0), ("loss", -5.0)), "step_seconds=0.5": (("loss", -5.0), ("win", 5.0))})]
    w = T.compare_win_rate(rows)
    assert w["cohort"].startswith("common_resolved") and w["eligible_pairs"] == 2
    assert w["discordance"] == {"loss_to_win": 0, "draw_to_win": 1, "win_to_loss": 1, "win_to_draw": 0}
    slow = w["by_setting"]["step_seconds=0.5"]
    assert slow["cohort"].startswith("setting_resolved") and slow["eligible_pairs"] == 3
    assert slow["discordance"] == {"loss_to_win": 2, "draw_to_win": 0, "win_to_loss": 0, "win_to_draw": 1}
    assert w["by_setting"]["baseline"]["eligible_pairs"] == 3
    text = T._wr_text(w)
    assert "2 of 3 pairs resolved the same way for both builds under every checked setting" in text
    assert "favour variant 1 (1 draw→win), favour base 1 (1 win→loss)" in text


def test_red_front_anchor_mirror_cohorts_are_published_apart():
    """Review of 9f3c1e0, 1(b): red front-anchor mirror under the checked profile is 6-0 (p = 0.03125) on the 51
    common resolved pairs, and 9-2 (p = 0.06543) on all 64 pairs replayed under slow movement with simultaneous
    damage; both cohorts and their seeds are in the JSON and the report's audit table."""
    _pub, cell = _trial_cell("belts_front_anchor", "base_mirror", FB.CHECKED, "red")
    w = cell["win_rate"]
    assert (w["eligible_pairs"], w["favours_base"], w["favours_variant"], w["sign_test_p"]) == (51, 6, 0, 0.03125)
    j = w["by_setting"]["step_seconds=0.5 + order_mode=simultaneous_damage"]
    assert (j["eligible_pairs"], j["favours_base"], j["favours_variant"]) == (64, 9, 2)
    assert j["sign_test_p"] == pytest.approx(0.06543, abs=5e-6) and j["direction"] is None
    rows = {r["seed"]: r for r in cell["rows"]}
    for sd in j["seeds_favouring_base"]:
        r = rows[sd]["base_settings"]["step_seconds=0.5 + order_mode=simultaneous_damage"]["result"]
        assert r == "win"
    md = (FB.OUT / "trials.md").read_text(encoding="utf-8")
    assert "| red | common resolved (headline) | 51 / 64 | 0 (0, 0) | 6 (6, 0) | 0.03125 |" in md
    assert "| red | step_seconds=0.5 + order_mode=simultaneous_damage resolved | 64 / 64 | 2 (2, 0) | 9 (9, 0) | 0.06543 |" in md


def test_blue_front_anchor_belts_result_is_reported_without_a_recommendation():
    """Review of 9f3c1e0, 1(a): the conclusion names the blue setting-specific margin (41/23 at 0.5 s/hex,
    p = 0.03277; 40/24 at baseline, p = 0.05994) instead of 'margins not separated', and still recommends nothing."""
    pub = _trials_json()
    sc = pub["trials"]["belts_front_anchor"]["opponents"]["cross"]["scope"]
    assert sc["prefer"] is None and "margins not separated" not in sc["text"]
    assert "blue: margin favours 'front_anchor, Belts on 1-star Karthus/Yunara'" in sc["text"]
    assert "step_seconds=0.5 (41/23 of 64, p = 0.03277)" in sc["text"]
    assert "baseline (40/24 of 64, p = 0.05994)" in sc["text"]
    assert [(x["seat"], x["metric"]) for x in sc["setting_specific"]] == [("blue", "margin")]


# --- Review of 9f3c1e0, section 2: Xayah's labels, evidence pointers, cast summary, provenance ---------------------

def test_xayah_assumption_dependent_rows_are_incomplete_not_winner_changes():
    """All 28 checked Xayah rows labelled assumption_dependent have one winner among the settings that finish, and
    at least one alternative refuses ability.armor_floor: they are 'incomplete', not winner changes. Real case:
    seven-distinct blue vs front-anchor red, seed 950017."""
    o = FB.fight(FB.load(FB.XAYAH_BOARD), FB.load(FB.EIGHT[0]), seed=950017, profile_name=FB.CHECKED)
    r = FB.assumption_resolution(o)
    assert o["outcome"] == "assumption_dependent" and r["class"] == "incomplete" and r["finished_results"] == ["red"]
    assert [(u["setting"], u["outcome"], u["field"]) for u in r["unfinished"]] == [
        ("step_seconds=0.5", "unsupported", "ability.armor_floor"),
        ("step_seconds=0.5 + order_mode=simultaneous_damage", "unsupported", "ability.armor_floor")]
    assert r["settings"][0] == {"setting": "baseline", "changed": {}, "outcome": "red", "end_reason": "elimination",
                                "unsupported": None}
    assert r["settings"][2]["unsupported"] == {"entity": "DA_Xayah19", "field": "ability.armor_floor",
                                               "stage": "combat"}
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["eight"]["distinct"]
    summ = pub["xayah_assumption"][FB.CHECKED]
    assert sum(g["assumption_dependent"] for g in summ.values()) == 28
    assert sum(g["incomplete"] for g in summ.values()) == 28
    assert sum(g["winner_change"] + g["mixed"] for g in summ.values()) == 0
    for k, g in summ.items():
        # primary fights and replays apart: a refused primary fight replays nothing, every other one three settings
        assert g["primary_fights"] == 64 and g["variant_replays"] == 3 * (64 - g["primary_refused"])
        rows = pub["xayah_results"][FB.CHECKED][k]
        assert sorted(g["seeds"]["incomplete"]) == sorted(r["seed"] for r in rows if r["outcome"] == "assumption_dependent")
    row = next(r for r in pub["xayah_results"][FB.CHECKED]["xayah_blue_vs_eight_front_anchor"] if r["seed"] == 950017)
    assert row["assumption"] == json.loads(json.dumps(r))
    md = (FB.OUT / "report.md").read_text(encoding="utf-8")
    assert "| Matchup | Primary fights | Assumption-dependent | Winner change | Incomplete | Mixed |" in md


def test_a_genuine_winner_change_is_classed_apart():
    """Front-anchor mirror, seed 950011: blue wins at 1/3 s/hex, red at 0.5 s/hex; every setting finishes."""
    A = FB.load(FB.EIGHT[0])
    o = FB.fight(A, A, seed=950011, profile_name=FB.CHECKED)
    r = FB.assumption_resolution(o)
    assert (r["class"], r["finished_results"], r["unfinished"]) == ("winner_change", ["blue", "red"], [])
    assert [(x["setting"], x["outcome"]) for x in r["settings"]] == [
        ("baseline", "blue"), ("order_mode=simultaneous_damage", "blue"), ("step_seconds=0.5", "red"),
        ("step_seconds=0.5 + order_mode=simultaneous_damage", "red")]
    # one more setting that cannot finish makes it mixed
    extra = {"changed": {"rules.step_seconds.value": 0.4}, "outcome": "unsupported", "end_reason": "unsupported",
             "duration": 1.0, "unsupported": {"entity": "E", "field": "f", "stage": "combat"}}
    m = FB.assumption_resolution({**o, "assumption_check": {**o["assumption_check"],
                                                            "variants": o["assumption_check"]["variants"] + [extra]}})
    assert (m["class"], m["unfinished"]) == ("mixed", [{"setting": "step_seconds=0.4", "outcome": "unsupported",
                                                        "field": "f"}])
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["eight"]
    assert pub["assumption"]["X_mirror"]["winner_change"] > 0 and pub["assumption"]["X_mirror"]["incomplete"] == 0


@pytest.mark.parametrize("names", [(FB.XAYAH_BOARD,), (FB.DISTINCT,), ("eight_distinct_xayah",)])
def test_mechanics_sources_resolve_for_boards_with_refused_and_missing_fields(names):
    """mechanics_sources raised KeyError('value') on every board with Xayah or Elise. Each row's pointer now resolves
    in the snapshot and in the file on disk to the row's value; missing fields point at what is missing."""
    rows = FB.mechanics_sources(names)
    for r in rows:
        doc = json.loads((ROOT / r["file"]).read_text(encoding="utf-8"))
        assert FB.pointer_get(doc, r["pointer"]) == r["value"], r["mechanic"]
        if r["evidence"]:
            f, ptr = r["evidence"].split("#", 1)
            FB.pointer_get(json.loads((ROOT / f).read_text(encoding="utf-8")), ptr)
    by = {r["mechanic"]: r for r in rows}
    if "DA_Xayah19" in {u["champion"] for n in names for u in FB.load(n)["units"]}:
        floor = by["DA_Xayah19 Feathers Flying Like Leaves on the Wind: armor_floor"]
        assert floor["pointer"].endswith("/fields/armor_floor/missing") and floor["status"] == "missing"
        assert "ability.armor_floor" in floor["note"]
        assert by["DA_Xayah19 Feathers Flying Like Leaves on the Wind: feather_ad"]["status"] == "single_source"
        assert by["DA_Xayah19 Feathers Flying Like Leaves on the Wind: feathers"]["status"] == \
            "per star: 1-star agree, 2-star agree, 3-star conflict"
    if "DA_Elise19" in {u["champion"] for n in names for u in FB.load(n)["units"]}:
        assert by["DA_Elise19 Cocoon: spider_form_health"]["status"] == "missing"
        assert by["DA_Elise19 Cocoon: webbing_path"]["pointer"].endswith("/fields/webbing_path/text")
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["eight"]["distinct"]["mechanics_sources"]
    assert pub[names[0]] == json.loads(json.dumps(rows))


def _cast_of(blue, red, seed, **kw):
    return FB.xayah_cast(FB.fight(blue, red, seed=seed, trace=True, **kw))


def test_xayah_cast_summary_keeps_only_her_events():
    """Review reproduction: front-anchor blue vs seven-distinct red, seed 950000. Xayah's cast at 9.25 s lands 30
    feathers on Annie while Annie's mana gains interleave with them; the old summary stopped at the first mana
    event and returned no hits."""
    c = _cast_of(FB.load(FB.EIGHT[0]), FB.load(FB.XAYAH_BOARD), 950000)
    assert (c["t"], c["caster"], c["target"], c["status"]) == (9.25, "red:DA_Xayah19", "blue:Annie_2", "complete")
    assert c["feathers_landed"] == 30 == len(c["hits"]) and c["armor_before"] == 45 and c["armor_after"] == 15
    assert all(h["raw"] == c["per_hit"] for h in c["hits"]) and not c["target_died"]
    hp = [h["hp_after"] for h in c["hits"]]
    assert hp == sorted(hp, reverse=True)
    # lethal: the target dies on the third feather and the cast still ends with Xayah's own record
    c = _cast_of(FB.load(FB.XAYAH_BOARD), FB.load(FB.EIGHT[0]), 950000)
    assert (c["feathers_landed"], c["target_died"], c["status"], c["hits"][-1]["hp_after"]) == (3, True, "complete", 0.0)


def test_interrupted_first_cast_returns_its_partial_trace_and_refusal():
    """Back-carry blue vs seven-distinct red, seed 950016: the first cast reaches the Armor floor after 26 feathers
    and ends without an ability_state record (the old summary raised StopIteration)."""
    c = _cast_of(FB.load(FB.EIGHT[1]), FB.load(FB.XAYAH_BOARD), 950016)
    assert (c["status"], c["feathers_landed"], len(c["hits"]), c["armor_after"]) == ("interrupted", 26, 26, None)
    assert (c["refusal"]["entity"], c["refusal"]["field"]) == ("DA_Xayah19", "ability.armor_floor")
    assert c["armor_before"] == 25 and FB._xayah_cast is not None


def test_xayah_cast_found_under_a_custom_slot_label():
    S = FB.load(FB.XAYAH_BOARD)
    L = dict(S, units=[dict(u, slot="Carry") if u["champion"] == "DA_Xayah19" else u for u in S["units"]])
    a, b = _cast_of(L, FB.load(FB.EIGHT[0]), 950000), _cast_of(S, FB.load(FB.EIGHT[0]), 950000)
    assert a["caster"] == "blue:Carry" and b["caster"] == "blue:DA_Xayah19"
    assert {k: v for k, v in a.items() if k != "caster"} == {k: v for k, v in b.items() if k != "caster"}
    assert _cast_of(FB.load(FB.EIGHT[0]), FB.load(FB.EIGHT[1]), 950000) is None


def test_xayah_and_elise_provenance_is_per_field_and_per_star():
    doc = json.loads((ROOT / "combatdata" / "set19_units_board_v3.json").read_text(encoding="utf-8"))
    x = doc["units"]["DA_Xayah19"]
    f = x["ability"]["fields"]
    assert [(p["star"], p["status"]) for p in f["feathers"]["per_star"]] == [(1, "agree"), (2, "agree"), (3, "conflict")]
    assert (f["feathers"]["per_star"][2]["build_card"], f["feathers"]["per_star"][2]["wiki"]) == (60, 30)
    assert f["feather_damage"]["status"] == "single_source"
    assert f["feather_damage"]["combined_tooltip"] == {**f["feather_damage"]["combined_tooltip"], "status": "agree",
                                                       "value": [26, 40, 166]}
    assert (f["armor_reduction"]["status"], f["armor_reduction_order"]["status"],
            f["armor_reduction_duration"]["status"]) == ("agree", "assumption", "assumption")
    assert (x["role"]["status"], x["stats"]["ad"]["status"], x["stats"]["ad"]["build_card"]) == ("agree", "agree", 55)
    src = json.loads((ROOT / "research" / "combat-19.1" / "eight_distinct_extract.json").read_text(encoding="utf-8"))
    card = src["build_card"]
    assert card["build"] == "19.1.0.6056524" and card["accessed"] == "2026-12-03" and "lineage" in card
    for uid in ("DA_Xayah19", "DA_Elise19"):
        u = doc["units"][uid]
        for k, st in u["stats"].items():
            assert st["build_card"] == card["units"][uid][k] == st["value"]
    assert doc["sources"]["build_card"].startswith("tft.ninja")


def test_record_requirements_match_what_the_loader_reads():
    """The written requirements name exactly the stat fields the loader reads (combat.data.STAT_FIELDS) and the
    record keys load_units takes; crit is a global rule, not a unit field."""
    from tft_set19.combat.data import STAT_FIELDS
    read = [k for r in FB.RECORD_REQUIREMENTS for k in r["read_as"]]
    assert [k.split(".")[1] for k in read if k.startswith("stats.") and k.endswith(".value")] == list(STAT_FIELDS)
    for key in ("name", "cost", "traits.value", "role.value", "ability.kind", "ability.name", "ability.params"):
        assert key in read
    assert not any("crit" in k for k in read)


# --- Review of 9f3c1e0, section 3: Gnar as the eighth champion -----------------------------------------------------

GX = "flex-v2-board-gnar-x"


def _gnar_fixture(seat="blue", dummies=(("near", 1, 4, 100000),), gnar_setup=None):
    """Gnar (1-star, r1c4 on his side) against still dummies: Karthus records given huge HP and no mana."""
    other = "red" if seat == "blue" else "blue"
    fx = {seat: {"name": "g", "level": 1, "units": [{"champion": "DA_Gnar19", "star": 1, "row": 1, "col": 4}]},
          other: {"name": "d", "level": len(dummies), "units": [
              {"champion": "DA_Karthus19", "star": 1, "row": r, "col": c, "slot": s} for s, r, c, _hp in dummies]},
          "setup": {f"{other}:{s}": {"max_hp": hp, "hp": hp, "ad": 0.0, "mana_max": 1e9, "armor": 0.0}
                    for s, _r, _c, hp in dummies}}
    if gnar_setup:
        fx["setup"][f"{seat}:DA_Gnar19"] = gnar_setup
    return fx


def _gnar_attacks(trace, seat):
    return [e for e in trace if e["kind"] == "attack" and e.get("unit") == f"{seat}:DA_Gnar19"]


@pytest.mark.parametrize("seat", ["blue", "red"])
def test_gnar_hand_trace_two_rocks_and_the_attacks_between(seat):
    """Hand check under the experimental gnar-x profile (rock never crits; its Attack Speed stacks and applies to
    the interval that starts with it). 40 AD, 0.7 attacks/s, first attack one interval in:
    attacks 1-2 at 1/0.7 and 2/0.7; attack 3 is a rock at 3/0.7 = 4.2857 s dealing 1.2 x 40 = 48 raw (no crit);
    Attack Speed becomes 0.7 + 0.09 x 0.7 = 0.763, so attacks 4, 5, 6 follow every 1/0.763 s; the rock at attack 6
    makes it 0.826. Ordinary attacks deal 40, or 56 on a crit (1.4x). Same from either seat."""
    t = C.run(C.build(_gnar_fixture(seat), GX))["trace"]
    atk = _gnar_attacks(t, seat)[:7]
    exp_t, now, speed = [], 0.0, 0.7
    for n in range(1, 8):
        now += 1 / speed
        exp_t.append(round(now, 4))
        if n % 3 == 0:
            speed += 0.09 * 0.7
    assert [round(a["t"], 4) for a in atk] == pytest.approx(exp_t, abs=2e-4)
    assert [a["attack_count"] for a in atk] == list(range(1, 8))
    assert [bool(a.get("rock")) for a in atk] == [False, False, True, False, False, True, False]
    dmg = [e for e in t if e["kind"] == "damage" and e.get("unit") == f"{seat}:DA_Gnar19"][:7]
    for a, d in zip(atk, dmg):
        if a.get("rock"):
            assert (d["source"], d["raw"], a["crit"]) == ("rock", 48.0, False)
        else:
            assert d["source"] == "attack" and d["raw"] == (56.0 if a["crit"] else 40.0)
    states = [e for e in t if e["kind"] == "ability_state" and e.get("unit") == f"{seat}:DA_Gnar19"]
    assert [s["attack_speed"] for s in states[:2]] == [pytest.approx(0.763), pytest.approx(0.826)]
    assert not ev(t, "cast_resolve", unit=f"{seat}:DA_Gnar19")      # a passive: Gnar never casts


@pytest.mark.parametrize("seat", ["blue", "red"])
def test_evidence_profiles_refuse_at_gnars_first_rock(seat):
    """Under the profiles that cite evidence Gnar fights normally until his third attack, then the fight stops
    with the first missing mechanic: whether the rock can critically strike."""
    for p in (BOARD, FB.CHECKED):
        r = C.run(C.build(_gnar_fixture(seat), p))
        assert r["outcome"] == "unsupported"
        assert (r["unsupported"]["entity"], r["unsupported"]["field"]) == ("DA_Gnar19", "passive.rock_crit")
        assert [a["attack_count"] for a in _gnar_attacks(r["trace"], seat)] == [1, 2]
        assert r["duration"] == pytest.approx(3 / 0.7, abs=1e-3)


def test_unsupported_rock_settings_give_their_own_named_refusals(monkeypatch):
    """rock_crit stated but the Attack Speed rule not: the refusal names passive.rock_attack_speed. Mana from any
    other source (here 1 mana at the start) is refused as passive.mana_counter at his first attack."""
    real = V._lf

    def lf(path):
        raw = real(path)
        if path.name != "set19_flex_v2.json":
            return raw
        doc = json.loads(raw)
        doc["profiles"][GX]["set"]["gnar.rock_attack_speed"] = "refuse"
        return json.dumps(doc).encode()
    try:
        monkeypatch.setattr(V, "_lf", lf)
        V.reload()
        r = C.run(C.build(_gnar_fixture(), GX))
        assert r["unsupported"]["field"] == "passive.rock_attack_speed"
    finally:
        monkeypatch.undo()
        V.reload()
    r = C.run(C.build(_gnar_fixture(gnar_setup={"mana": 1}), GX))
    assert (r["unsupported"]["field"], r["duration"]) == ("passive.mana_counter", pytest.approx(1 / 0.7, abs=1e-3))


def test_gnar_counter_survives_a_retarget():
    """The first target dies to attacks 1-2 (80 HP, 0 Armor, two 40 hits or a crit); the rock (attack 3) goes to
    the next enemy: the count is per Gnar, not per target."""
    fx = _gnar_fixture(dummies=(("weak", 1, 4, 80), ("far", 1, 6, 100000)))
    t = C.run(C.build(fx, GX))["trace"]
    atk = _gnar_attacks(t, "blue")
    first_dead = next(e["t"] for e in t if e["kind"] == "death" and e.get("unit") == "red:weak")
    after = [a for a in atk if a["t"] > first_dead]
    assert after and after[0]["target"].startswith("red:Karthus") and all("weak" not in a["target"] for a in after)
    rocks = [a["attack_count"] for a in atk if a.get("rock")]
    assert rocks[:2] == [3, 6]


def test_rock_attack_speed_timing_alternative_changes_only_the_next_interval():
    """stack_after_next: the interval that starts with the rock keeps the old speed (1/0.7), later ones use the new
    one. Every attack consumes one crit draw in both modes, so the crit flags of ordinary attacks are identical."""
    base = C.build(_gnar_fixture(), GX)
    alt = C.build(_gnar_fixture(), GX)
    alt.flex = dataclasses.replace(alt.flex, gnar_rock_attack_speed="stack_after_next")
    a, b = _gnar_attacks(C.run(base)["trace"], "blue")[:5], _gnar_attacks(C.run(alt)["trace"], "blue")[:5]
    assert b[3]["t"] - b[2]["t"] == pytest.approx(1 / 0.7, abs=2e-4)
    assert a[3]["t"] - a[2]["t"] == pytest.approx(1 / 0.763, abs=2e-4)
    assert b[4]["t"] - b[3]["t"] == pytest.approx(1 / 0.763, abs=2e-4)
    assert [x["crit"] for x in a] == [x["crit"] for x in b]
    crit = C.build(_gnar_fixture(), GX)
    crit.flex = dataclasses.replace(crit.flex, gnar_rock_crit="attack_roll")
    c = C.run(crit)["trace"]
    for x, y in zip(_gnar_attacks(c, "blue")[:12], _gnar_attacks(C.run(C.build(_gnar_fixture(), GX))["trace"], "blue")[:12]):
        assert x["t"] == y["t"] and (x["crit"] == y["crit"] or y.get("rock"))   # the same draws, rock may now crit


def test_gnar_board_is_legal_eight_distinct_and_order_independent():
    """eight_distinct_gnar: level 8, eight different champion IDs, Arcanist 2 and Juggernaut 2 the only active
    traits; a fight is identical with the unit list reversed, from either seat."""
    G = FB.load(FB.GNAR_BOARD)
    assert len({u["champion"] for u in G["units"]}) == len(G["units"]) == G["level"] == 8 and V.check_legal(G, GX)
    tr = V.recorded_traits(G, BOARD)
    assert [(t["name"], t["tier"]) for t in tr["active"]] == [("Arcanist", 2), ("Juggernaut", 2)]
    R = dict(G, units=list(reversed(G["units"])))
    O = FB.load(FB.EIGHT[0])
    for a, b in (((G, O), (R, O)), ((O, G), (O, R))):
        x, y = FB.fight(*a, seed=950001, profile_name=GX), FB.fight(*b, seed=950001, profile_name=GX)
        assert (x["outcome"], x["duration"], x["survivors"]) == (y["outcome"], y["duration"], y["survivors"])


def test_published_gnar_replay_shows_eight_champions_and_two_rocks():
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["eight"]["gnar"]
    rp = pub["replay"]
    rec = FB.fight(FB.load(rp["blue"]), FB.load(rp["red"]), seed=rp["seed"], profile_name=rp["profile"], trace=True)
    assert FB.digest(rec) == rp["digest"] and rec["outcome"] in ("blue", "red", "draw")
    assert len({u["champion"] for u in FB.load(rp["blue"])["units"]}) == 8 and rp["rocks"] >= 2
    rocks = [a for a in rp["gnar_attacks"] if a.get("rock")]
    assert [a["attack"] for a in rocks] == [3, 6] and all(a["raw"] == 48.0 for a in rocks)
    gate = pub["evidence_gate"]
    assert (gate["unsupported"]["entity"], gate["unsupported"]["field"]) == ("DA_Gnar19", "passive.rock_crit")
    for p in (BOARD, FB.CHECKED):        # no evidence-profile fight resolves with a rock thrown
        for k, rows in pub["results"][p].items():
            for r in rows:
                assert r["outcome"] in ("unsupported", "assumption_dependent") or not (r["effects"] or {}).get("damage:rock")
    md = (FB.OUT / "report.md").read_text(encoding="utf-8")
    assert "### Gnar as the eighth champion" in md and rp["command"] in md


def test_gnar_replay_command_prints_the_rocks(capsys):
    pub = json.loads((FB.OUT / "results.json").read_text(encoding="utf-8"))["eight"]["gnar"]["replay"]
    args = pub["command"].split()[3:]
    assert FB.main(args) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["distinct_champions"]["blue"] == 8 and out["digest"] == pub["digest"]
    assert [a["attack"] for a in out["gnar_attacks"] if a.get("rock")] == [3, 6]


def test_kennen_alternative_is_refused_before_combat():
    K = FB.load(FB.KENNEN_BOARD)
    for r in (FB.fight(K, FB.load(FB.EIGHT[0]), seed=950000), FB.fight(FB.load(FB.EIGHT[1]), K, seed=950000)):
        assert r["outcome"] == "unsupported" and r["unsupported"]["stage"] == "roster"
        assert (r["unsupported"]["entity"], r["unsupported"]["field"]) == ("DA_Kennen19", "passive.damage_reduction_order")
