"""Xayah's Armor floor: the evidence refusal at the first ambiguous Armor read and the two opt-in alternatives.

Hand checks use a 1-star Xayah alone (55 AD, 100 AP, no active trait): 0.23 x 55 + 3 x 100/100 = 15.65 raw per
feather, physical. Each feather deals its damage, then lowers Armor by 1 if the target lives (the recorded order
assumption, not varied here). Against Armor A >= 0 the multiplier is 100/(100 + A); ``below_zero_league`` uses
2 - 100/(100 - A) for A < 0 (League of Legends' formula, stated by no TFT source)."""
from __future__ import annotations

import dataclasses

import pytest

from tft_set19 import corrections_v2 as C
from tft_set19 import four_unit_v2 as V
from tft_set19.combat.sim import Shield

from .test_four_unit_v2 import BOARD, _xayah_fixture, ev

RULES = ("refuse", "cap_zero", "below_zero_league")
PER = 15.65
FLOOR = "flex-v2-board-gnar-floor"


def _run(fx, rule, shield=None):
    f = C.build(fx, BOARD)
    f.flex = dataclasses.replace(f.flex, xayah_armor_floor=rule)
    if shield is not None:
        uid, amount = shield
        next(u for u in f.fighters if u.uid == uid).shields.append(Shield(amount, 99.0, "test"))
    return C.run(f)


def _cast_hits(r, seat="blue"):
    t = r["trace"]
    cast = ev(t, "ability", unit=f"{seat}:DA_Xayah19")[0]
    return cast, [e for e in ev(t, "damage", source="feather") if e["t"] == cast["t"]]


def _league(a):
    return 2 - 100 / (100 - a) if a < 0 else 100 / (100 + a)


def test_exactly_reaching_zero_is_the_same_under_every_rule():
    """Armor 30: the 30th feather hits at 1 Armor (one above zero) and takes it to exactly 0; nothing is pending,
    so all three rules play the identical fight until a later reduction would pass zero."""
    traces = {}
    for rule in RULES:
        r = _run(_xayah_fixture(armor=30), rule)
        cast, hits = _cast_hits(r)
        assert len(hits) == 30
        assert [h["post"] for h in hits] == [round(PER * 100 / (130 - k), 3) for k in range(30)]
        end = ev(r["trace"], "ability_state", unit="blue:DA_Xayah19")[0]
        assert end["armor_after"] == 0 and "armor_deficit_pending" not in end
        cut = next(i for i, e in enumerate(r["trace"]) if e["kind"] == "ability" and e["t"] > cast["t"])
        traces[rule] = r["trace"][:cut]  # up to Xayah's second cast
        assert not [e for e in traces[rule] if e["kind"] == "armor_floor_pending"]
    assert traces["refuse"] == traces["cap_zero"] == traces["below_zero_league"]


def test_refusal_waits_for_the_first_armor_read_after_the_cut_passes_zero():
    """Armor 29: the 30th (last) feather hits at 0 and its cut would reach -1. Under ``refuse`` nothing is decided
    yet: the cast completes (30 feathers, Armor shown 0, 1 point pending) and the fight refuses at the next physical
    hit on that unit, Xayah's next attack, which is the first event whose damage differs between the rules."""
    r = _run(_xayah_fixture(armor=29), "refuse")
    cast, hits = _cast_hits(r)
    assert len(hits) == 30 and hits[-1]["post"] == PER  # 30th feather at 0 Armor: x 1.0
    end = ev(r["trace"], "ability_state", unit="blue:DA_Xayah19")[0]
    assert (end["armor_after"], end["armor_deficit_pending"]) == (0, 1)
    assert ev(r["trace"], "armor_floor_pending")[0]["deficit"] == 1
    assert r["outcome"] == "unsupported" and r["duration"] > cast["t"]
    u = r["unsupported"]
    assert (u["entity"], u["field"]) == ("DA_Xayah19", "ability.armor_floor")
    assert "this attack hit reads Armor" in u["errors"][0]["reason"]
    # the alternatives play that attack: x 1.0 when capped, x (2 - 100/101) at -1 Armor
    raw = {}
    for rule in ("cap_zero", "below_zero_league"):
        x = _run(_xayah_fixture(armor=29), rule)
        assert x["outcome"] != "unsupported"
        nxt = next(e for e in ev(x["trace"], "damage", source="attack") if e["t"] > cast["t"]
                   and e["unit"] == "blue:DA_Xayah19")
        raw[rule] = nxt
        assert nxt["t"] == pytest.approx(r["duration"])
    assert raw["cap_zero"]["raw"] == raw["below_zero_league"]["raw"]
    assert raw["cap_zero"]["post"] == raw["cap_zero"]["raw"]
    assert raw["below_zero_league"]["post"] == pytest.approx(raw["cap_zero"]["raw"] * (2 - 100 / 101), abs=1e-3)


def test_target_already_at_zero():
    """Armor 0 from the start: the first feather hits at x 1.0 and its cut is the first past zero; ``refuse`` stops
    at the second feather's read. Capped, all 30 hit at x 1.0. League: feather k (k = 0..29) hits at -k Armor,
    x (2 - 100/(100 + k)); Armor ends at -30."""
    r = _run(_xayah_fixture(armor=0), "refuse")
    assert len(ev(r["trace"], "damage", source="feather")) == 1
    assert (r["unsupported"]["field"], r["duration"]) == ("ability.armor_floor", 0.5)
    _, hits = _cast_hits(_run(_xayah_fixture(armor=0), "cap_zero"))
    assert [h["post"] for h in hits] == [PER] * 30
    lg = _run(_xayah_fixture(armor=0), "below_zero_league")
    _, hits = _cast_hits(lg)
    assert [h["post"] for h in hits] == [round(PER * _league(-k), 3) for k in range(30)]
    assert hits[1]["post"] == 15.805 and hits[-1]["post"] == 19.168  # 15.65 x 1.00990, x 1.22481
    assert ev(lg["trace"], "ability_state", unit="blue:DA_Xayah19")[0]["armor_after"] == -30


def test_repeated_hits_cross_zero_mid_cast():
    """Armor 10: feathers 1-10 take it to 0, feather 11 hits at 0. Refuse: the 12th feather's read refuses (11
    landed). League: feathers 12..30 hit at -1..-19."""
    r = _run(_xayah_fixture(armor=10), "refuse")
    assert len(ev(r["trace"], "damage", source="feather")) == 11 and r["duration"] == 0.5
    _, hits = _cast_hits(_run(_xayah_fixture(armor=10), "below_zero_league"))
    assert [h["post"] for h in hits] == [round(PER * _league(10 - k), 3) for k in range(30)]
    _, cap = _cast_hits(_run(_xayah_fixture(armor=10), "cap_zero"))
    assert [h["post"] for h in cap][10:] == [PER] * 20


def test_a_lethal_feather_cuts_nothing_and_needs_no_rule():
    """Armor 0, 15 HP: the first feather (15.65) kills, so no cut is applied and nothing is pending; every rule
    gives the same finished fight."""
    out = []
    for rule in RULES:
        fx = _xayah_fixture(armor=0)
        fx["setup"]["red:near"].update(hp=15, max_hp=15)
        r = _run(fx, rule)
        assert r["outcome"] == "blue" and not ev(r["trace"], "armor_floor_pending")
        assert len(ev(r["trace"], "damage", source="feather")) == 1
        out.append(r["trace"])
    assert out[0] == out[1] == out[2]


def test_a_shielded_feather_still_cuts_armor():
    """A 100-point shield absorbs the first feathers whole, but the target lives, so each still lowers Armor (the
    recorded order: damage, then the cut if the target lives). At Armor 0 the first feather's cut is pending and the
    second feather refuses even though the shield takes it."""
    r = _run(_xayah_fixture(armor=0), "refuse", shield=("red:near", 100.0))
    first = ev(r["trace"], "damage", source="feather")
    assert len(first) == 1 and first[0]["absorbed"] == PER and first[0]["hp_after"] == 10000
    assert r["unsupported"]["field"] == "ability.armor_floor"
    lg = _run(_xayah_fixture(armor=0), "below_zero_league", shield=("red:near", 100.0))
    _, hits = _cast_hits(lg)
    assert hits[1]["absorbed"] == round(PER * _league(-1), 3)  # the cut applied behind the shield


def _two_xayah(armor):
    fx = _xayah_fixture(armor=armor)
    fx["blue"] = {"name": "xx", "level": 2, "units": [
        {"champion": "DA_Xayah19", "star": 1, "row": 1, "col": 4, "slot": "x1"},
        {"champion": "DA_Xayah19", "star": 1, "row": 1, "col": 5, "slot": "x2"}]}
    fx["setup"] = {"blue:x1": {"mana": 60}, "blue:x2": {"mana": 60}, "red:near": fx["setup"]["red:near"]}
    return fx


def test_two_xayahs_reducing_one_target():
    """Two 1-star Xayahs (a legal level-2 board; three would combine) both cast on the same target at 0.5 s. Armor
    45: the first cast takes it to 15, the second to 0 after 15 feathers; its 16th hits at 0 and its 17th reads a
    pending point (refuse). Capped: the second cast's last 15 feathers hit at x 1.0. League: they hit at -0..-14."""
    f = C.build(_two_xayah(45), BOARD)
    assert len([u for u in f.fighters if u.template.id == "DA_Xayah19"]) == 2
    r = C.run(f)
    casts = ev(r["trace"], "ability")
    assert [c["armor_before"] for c in casts] == [45, 15] and casts[0]["t"] == casts[1]["t"] == 0.5
    assert len(ev(r["trace"], "damage", source="feather")) == 30 + 16
    assert (r["unsupported"]["entity"], r["unsupported"]["field"]) == ("DA_Xayah19", "ability.armor_floor")
    for rule, tail in (("cap_zero", [PER] * 14), ("below_zero_league", [round(PER * _league(-k), 3)
                                                                         for k in range(1, 15)])):
        f = C.build(_two_xayah(45), BOARD)
        f.flex = dataclasses.replace(f.flex, xayah_armor_floor=rule)
        x = C.run(f)
        second = [e for e in ev(x["trace"], "damage", source="feather")][30:60]
        assert [h["post"] for h in second][16:] == tail
        states = ev(x["trace"], "ability_state")
        assert states[1]["armor_after"] == (0 if rule == "cap_zero" else -15)


def test_profiles_wire_the_floor_rule():
    """Every evidence profile refuses; only the experimental floor profile sets cap_zero and checks both
    alternatives; an unknown value is rejected before any fight."""
    for name in ("flex-v2-board", "flex-v2-board-checked", "flex-v2-board-gnar-x", "flex-v2-board-gnar-rules"):
        assert V.engine_settings(name)["xayah_armor_floor"] == "refuse"
    rec = V.profile(FLOOR)
    assert V.engine_settings(FLOOR)["xayah_armor_floor"] == "cap_zero"
    assert rec["assumption_check"]["xayah.armor_floor"] == ["cap_zero", "below_zero_league"]
    assert set(rec["assumption_check"]) == {"gnar.rock_crit", "gnar.rock_attack_speed", "xayah.armor_floor"}
    assert rec["xayah"]["status"]["armor_reduction_order"].startswith("assumption, not varied")
    bad = V._resolved(FLOOR)
    bad["xayah"]["armor_floor"] = "floor_minus_ten"
    with pytest.raises(V.ProfileError, match="xayah.armor_floor"):
        V.engine_settings(FLOOR, bad)


# ---- the paired re-run (tft_set19.xayah_floor) ----------------------------------------------------------------

def _x():
    from tft_set19 import xayah_floor as X
    return X


def test_twenty_four_settings_cover_three_floors_by_eight_gnar_rules_once():
    X = _x()
    ss = X.settings()
    assert len(ss) == 24 and len({(s["floor"], s["gnar"]) for s in ss}) == 24
    assert sum(s["checked_by"] == X.PROFILE for s in ss) == 16 and sum(s["floor"] == "refuse" for s in ss) == 8
    one = {s["id"] for s in ss if s["checked_by"] == X.PROFILE and s["fields_changed"] == 1}
    assert one == {"xayah_armor_floor=below_zero_league", "gnar_rock_crit=attack_roll",
                   "gnar_rock_attack_speed=stack_after_next", "gnar_rock_attack_speed=single_now",
                   "gnar_rock_attack_speed=single_after_next"}
    from tft_set19 import gnar_rules as G
    assert {s["gnar"] for s in ss} == {s["id"] for s in G.settings()}


def _cell(cases):
    """One seed per case; ``cases`` maps (floor, gnar id) -> overrides for the base arm (the variant always loses
    at -100 with nothing refused)."""
    X = _x()
    ss = X.settings()
    rows = []
    for i, over in enumerate(cases):
        arm = {}
        for w in ("base", "variant"):
            arm[w] = {}
            for s in ss:
                x = {"result": "loss", "margin": -100.0, "duration": 30.0, "refusal": None, "floor_crossed": False,
                     "floor_cuts": 0, "pending_cuts": 0, "first_crossing_t": None, "min_armor": None}
                if w == "base":
                    x.update(over.get((s["floor"], s["gnar"]), {}))
                arm[w][s["id"]] = x
        rows.append({"seed": 950000 + i, "base_settings": arm["base"], "variant_settings": arm["variant"]})
    return rows, ss


REF = {"result": "refused", "margin": None, "refusal": "DA_Xayah19 ability.armor_floor", "floor_crossed": True}


def test_recovery_counts_each_arm_fight_once_with_its_reason():
    """Seed 0: refused at the floor, both alternatives settle with different HP (recovered, HP-only). Seed 1: the
    pending cut is never read, so refuse finishes (old rule refused it; deferral finished it). Seed 2: refused; the
    League rule times out (recovered by one; blocker named). Seed 3: refused; cap wins, League loses (a floor
    winner change)."""
    X = _x()
    b = "baseline"
    rows, ss = _cell([
        {("refuse", b): REF, ("cap_zero", b): {"margin": -90.0}, ("below_zero_league", b): {"margin": -80.0}},
        {("refuse", b): {"floor_crossed": True}},
        {("refuse", b): REF, ("below_zero_league", b): {"result": "timeout", "margin": -5.0}},
        {("refuse", b): REF, ("cap_zero", b): {"result": "win", "margin": 50.0}},
    ])
    r = X.recovery(rows, ss)
    assert r["arm_fights"] == 4 * 2 * 8
    assert (r["old_rule_refusals"], r["deferral_finished"], r["refused_floor_now"]) == (4, 1, 3)
    assert (r["recovered_both"], r["recovered_one"], r["still_blocked"]) == (2, 1, 0)
    assert r["blocked_by"] == {"below_zero_league: timeout": 1}
    assert (r["floor_winner_change"], r["floor_hp_only"]) == (1, 1)
    assert r["floor_identical"] == 4 * 2 * 8 - 1 - 1 - 1   # seed 2's League timeout is not a settled pair
    assert [(x["seed"], x["class"]) for x in r["recovered"]] == [(950000, "recovered_both"),
                                                                 (950002, "recovered_one"),
                                                                 (950003, "recovered_both")]


def test_floor_action_reversal_is_counted_once_per_seed_and_gnar_setting():
    """Under cap_zero the base arm loses by less than the variant (-90 vs -100); under League by more (-110): the
    better arm on that seed reverses. A tie under one rule is kept apart."""
    X = _x()
    b = "baseline"
    rows, ss = _cell([{("cap_zero", b): {"margin": -90.0}, ("below_zero_league", b): {"margin": -110.0}},
                      {("cap_zero", b): {"margin": -90.0}}])
    fc = X.floor_comparisons(rows, ss)
    assert (fc["comparisons"], fc["both_settled"], fc["action_reversals"], fc["tie_vs_arm"]) == (16, 16, 1, 1)
    assert fc["reversal_seeds"] == [{"seed": 950000, "gnar": b, "cap_zero": "base", "below_zero_league": "variant"}]


def test_published_floor_rerun_reproduces_and_stays_out_of_coach_labels():
    """The published re-run: use flags off, current profile hashes, every refuse replay equal to the published
    gnar_rules row for the same board/seat/seed/arm/Gnar setting, every arm-seed cross-checked, the old-rule
    refusal count equal to the 2,500 refused arm-fights published before the deferral (be62276), and the worked
    replay reproduced."""
    import json
    from tft_set19 import full_board as FB
    from tft_set19 import gnar_rules as G
    X = _x()
    pub = json.loads((FB.OUT / "xayah_floor.json").read_text(encoding="utf-8"))
    gr = json.loads((FB.OUT / "gnar_rules.json").read_text(encoding="utf-8"))
    assert pub["use"] == X.USE and not any(pub["use"][k] for k in ("evidence", "coach_labels", "training_data"))
    assert pub["profile_sha256"] == V.profile(X.PROFILE)["sha256"]
    assert pub["rules_profile_sha256"] == gr["profile_sha256"] == V.profile(G.PROFILE)["sha256"]
    t = pub["totals"]
    assert t["recovery"]["arm_fights"] == 8192 and t["recovery"]["old_rule_refusals"] == 2500
    assert t["recovery"]["refused_floor_now"] == gr["totals"]["refused_arm_fights"].get(
        "DA_Xayah19 ability.armor_floor", 0)
    assert not any("mismatch" in k for k in t["verification"])
    by = {(s["floor"], s["gnar"]): s["id"] for s in pub["settings"]}
    for ck, c in pub["choices"].items():
        for ok, o in c["opponents"].items():
            for seat, cell in o["seats"].items():
                old = {r["seed"]: r for r in gr["choices"][ck]["opponents"][ok]["seats"][seat]["rows"]}
                for r in cell["rows"]:
                    for w in ("base", "variant"):
                        for g in old[r["seed"]][w + "_settings"]:
                            a, b = r[w + "_settings"][by[("refuse", g)]], old[r["seed"]][w + "_settings"][g]
                            assert (a["result"], a["margin"], a["refusal"]) == (b["result"], b["margin"], b["refusal"])
    w = pub["worked_replay"]
    rep = X.replay(w["choice"], w["opponent"], w["seat"], w["seed"], w["arm"], w["gnar"])
    assert json.loads(json.dumps(rep)) == w["replay"]
    md = (FB.OUT / "xayah_floor.md").read_text(encoding="utf-8")
    assert md.startswith("# Xayah's Armor floor") and "**Not evidence.**" in md and w["command"] in md


def test_published_report_says_the_pending_reduction_was_read():
    """The deferral-only sentence: every old-rule refusal read its pending Armor reduction later, none finished
    under refuse, and the published Markdown is exactly what the generator renders from the published JSON."""
    import json
    from tft_set19 import full_board as FB
    X = _x()
    pub = json.loads((FB.OUT / "xayah_floor.json").read_text(encoding="utf-8"))
    r = pub["totals"]["recovery"]
    assert (r["old_rule_refusals"], r["deferral_finished"], r["refused_floor_now"]) == (2500, 0, 2500)
    md = X.render(pub)
    assert md == (FB.OUT / "xayah_floor.md").read_text(encoding="utf-8")
    line = next(x for x in md.splitlines() if x.startswith("- The pre-deferral rule"))
    assert "recovers **0**" in line and "in 2500 the pending Armor reduction was actually read" in line
    assert "0 finished under it" in line and "is never read" in line
