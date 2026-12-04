import json

import pytest

from tft_set19.ruleset import EVIDENCE_STATUSES, RulesetError, load_ruleset
from tft_set19.quests import check_quest_data

from .conftest import AHRI, REAL_MANIFEST, SYNDRA, TIBBERS_ID


def test_snapshot_counts_and_rows(rs):
    assert rs.patch == "19.1" and rs.data_version == "16.23.1"
    assert len(rs.champions) == 94
    unlockables = [c for c in rs.champions.values() if c.is_unlockable]
    assert len(unlockables) == 32
    assert sorted(rs.shop_odds) == list(range(1, 12))
    assert all(sum(row) == 100 for row in rs.shop_odds.values())
    assert rs.shop_odds[7] == (16, 30, 43, 10, 1)
    assert rs.shop_odds[8] == (15, 20, 32, 30, 3)


def test_seven_gold_champions_use_tier_5_and_nine_copies(rs):
    seven = sorted(c.name for c in rs.champions.values() if c.price == 7)
    assert seven == ["Baron Nashor", "Rakan", "Smeech", "Sona"]
    for c in rs.champions.values():
        if c.price == 7:
            assert c.shop_tier == 5 and c.is_unlockable
        if c.shop_tier == 5:
            assert rs.bag_size(c.id) == 9


def test_tier_price_and_unlock_are_separate_fields(rs):
    ahri, syndra, tib = rs.champions[AHRI], rs.champions[SYNDRA], rs.champions[TIBBERS_ID]
    assert (ahri.shop_tier, ahri.price, ahri.unlock) == (4, 4, None)
    assert (syndra.shop_tier, syndra.price, syndra.unlock) == (3, 3, None)
    assert (tib.shop_tier, tib.price) == (3, 3)
    assert tib.unlock.requires_post_combat_unlock and tib.unlock.field_in_combat
    assert check_quest_data(rs) == []
    baron = rs.champions["DA_BaronNashor19"]
    assert (baron.shop_tier, baron.price) == (5, 7)


def test_akalis_are_distinct_ids(rs):
    akalis = sorted(c.id for c in rs.champions.values() if c.name == "Akali")
    assert akalis == ["DA_AkaliKDA19", "DA_Akali_TrueDamage19"]


def test_rules_carry_source_and_status(rs):
    for r in rs.rules.values():
        assert r.status in EVIDENCE_STATUSES and r.source
    assert rs.rule("bag_size.tier_5").status == "documented"
    assert rs.rule("bag_size.tier_4").status == "historical_carry_forward"
    assert rs.rule("refresh_cost").status == "historical_carry_forward"
    assert rs.rule("xp_purchase_amount").status == "assumption"
    for level in (8, 9):
        rule = rs.rule(f"xp_to_next_level.{level}")
        assert (rule.value, rule.status) == (68, "historical_carry_forward")
    assert rs.rule("xp_to_next_level.7").value == 60 and rs.rule("xp_to_next_level.7").status == "documented"


def test_overrides_are_labelled(rs):
    o = rs.with_overrides({"refresh_cost": 3, "xp_to_next_level": {"8": 90}})
    assert o.value("refresh_cost") == 3 and o.rule("refresh_cost").status == "scenario_override"
    assert o.rule("xp_to_next_level.8").status == "scenario_override"
    assert rs.value("refresh_cost") == 2  # original untouched
    with pytest.raises(RulesetError):
        rs.with_overrides({"refresh_cost": -1})


def test_hash_mismatch_is_rejected(tmp_path):
    m = json.loads(REAL_MANIFEST.read_text(encoding="utf-8"))
    m["data_dir"] = str((REAL_MANIFEST.parent / m["data_dir"]).resolve())
    m["files"]["champions"]["sha256"] = "0" * 64
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(RulesetError, match="sha256"):
        load_ruleset(p)


def test_expectation_mismatch_is_rejected(tmp_path):
    m = json.loads(REAL_MANIFEST.read_text(encoding="utf-8"))
    m["data_dir"] = str((REAL_MANIFEST.parent / m["data_dir"]).resolve())
    m["expected"]["champion_count"] = 95
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(RulesetError, match="95"):
        load_ruleset(p)
