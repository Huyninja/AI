"""The v3 start corpus: dedup hashes, prior-start exclusion, exposure allocation, the published lock and the
materializer. Each test names the regression it catches."""

import copy
import json

import pytest

from tft_set19 import coach_collect_v3 as C
from tft_set19 import items_v3, starts, starts_v3

from .conftest import ROOT

EX = ROOT / "starts" / "examples"
LOCK = json.loads(starts_v3.LOCK.read_text(encoding="utf-8"))


def _doc(name="dev-020"):
    return json.loads((EX / "fixtures" / f"{name}.json").read_text(encoding="utf-8"))


def test_item_stripped_hash_ignores_items_and_near_hash_ignores_coach_hp_and_gold():
    """Catches: a dedup key that splits starts differing only in item inputs, or a near key that still sees
    the coach's HP and gold (or ignores anything else)."""
    base = EX / "fixtures"
    doc = _doc()
    d0 = starts_v3.dedup_hashes(doc, base)
    for exposure in items_v3.EXPOSURES:  # exposure groups change only item inputs
        ex = items_v3.apply_exposure(doc, exposure)
        assert starts_v3.dedup_hashes(ex, base) == d0
        assert starts.state_hash_doc(ex, base) != starts.state_hash_doc(doc, base)  # the effective hash sees them
    loot = copy.deepcopy(doc)
    loot["seats"][0]["holdings"][0]["items"] = 1
    for spec in loot["scenario_outcomes"].values():
        spec.setdefault("default", {}).setdefault("rewards", {})["items"] = ["Giant's Belt"]
    assert starts_v3.dedup_hashes(loot, base)["item_stripped_hash"] == d0["item_stripped_hash"]
    rich = copy.deepcopy(doc)
    rich["seats"][0]["hp"] += 7
    rich["seats"][0]["gold"] += 3
    d1 = starts_v3.dedup_hashes(rich, base)
    assert d1["item_stripped_hash"] != d0["item_stripped_hash"] and d1["near_hash"] == d0["near_hash"]
    other = copy.deepcopy(doc)
    other["seats"][1]["gold"] += 1  # an opponent's gold is not part of the near-duplicate relaxation
    assert starts_v3.dedup_hashes(other, base)["near_hash"] != d0["near_hash"]


def test_historical_state_hashes_are_unchanged_by_the_item_fields():
    """Catches: canonical_state picking up item keys for fixtures that have none (every published hash would
    change)."""
    m = json.loads((EX / "development.json").read_text(encoding="utf-8"))
    for row in m["starts"][:6]:
        assert starts.state_hash(EX / row["fixture"]) == row["state_hash"]


def test_lock_counts_seeds_and_reserved_combinations():
    """Catches: a split with the wrong size, seeds or allocation, or a reserved combination in train/validation."""
    sp = LOCK["splits"]
    assert {k: (v["starts"], v["corpus_seeds"], v["gameplay_seeds"][0], len(v["gameplay_seeds"]), v["allocation"])
            for k, v in sp.items()} == {
        "train": (192, [42001, 42002, 42003, 42004], 61000, 12, "development"),
        "validation": (48, [42005], 62000, 12, "development"),
        "blind": (96, [42101, 42102, 42103, 42104], 63000, 16, "heldout")}
    assert sp["blind"]["scored"] is False
    assert LOCK["reserved_in_split"]["train"] == LOCK["reserved_in_split"]["validation"] == 0
    assert LOCK["reserved_in_split"]["blind"] > 0
    assert LOCK["prior_reference"]["count"] == 120 and LOCK["frozen_before_outcomes"] is True


def test_lock_has_no_duplicates_against_prior_starts_or_across_splits(tmp_path):
    """Catches: a v3 start equal (items ignored) to one of the 120 prior starts or another v3 start, or a
    near-duplicate (coach HP and gold ignored) that crosses splits."""
    rows = [r for split in LOCK["starts"].values() for r in split]
    assert len({r["id"] for r in rows}) == len(rows) == 336
    assert len({r["item_stripped_hash"] for r in rows}) == 336 and len({r["state_hash"] for r in rows}) == 336
    starts.write_support(tmp_path)
    (tmp_path / "fixtures").mkdir()
    prior = starts_v3.prior_index(tmp_path / "fixtures")
    assert {r["item_stripped_hash"] for r in prior}.isdisjoint(r["item_stripped_hash"] for r in rows)
    assert {r["near_hash"] for r in prior}.isdisjoint(r["near_hash"] for r in rows)
    near_split: dict[str, set] = {}
    for r in rows:
        near_split.setdefault(r["near_hash"], set()).add(r["split"])
    assert all(len(s) == 1 for s in near_split.values())
    within = [p for p in LOCK["near_duplicates_within_split"]]
    assert len(within) == sum(1 for r in rows) - len(near_split)


def test_exposure_allocation_is_balanced_and_uses_only_family_and_position():
    """Catches: an exposure schedule that depends on anything but the family and the start's position in it,
    or a split missing a group."""
    for split, rows in LOCK["starts"].items():
        pos: dict[str, int] = {}
        for r in rows:
            k = pos.get(r["family"], 0)
            pos[r["family"]] = k + 1
            assert r["exposure"] == starts_v3._exposure(r["family"], k) and r["profile"] == "belt-v3"
        counts = LOCK["exposure_counts"][split]
        assert set(counts) == set(items_v3.EXPOSURES) and len(set(counts.values())) == 1


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    out = tmp_path_factory.mktemp("v3") / "corpus"
    return out, starts_v3.materialize(out)


def test_materializer_rebuilds_the_published_lock_and_survives_a_move(corpus, tmp_path):
    """Catches: a generator, profile or hash change that silently changes the frozen corpus, or fixtures that
    only load from their build location."""
    out, digest = corpus
    assert digest == starts_v3.lock_digest(LOCK)
    moved = tmp_path / "moved"
    out.rename(moved)
    fx = moved / "fixtures" / "v3-train-42001-002.json"
    try:
        assert starts_v3.verify(moved) == digest
        good = fx.read_bytes()
        doc = json.loads(good)
        doc["seats"][0]["gold"] += 1
        fx.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(starts.StartError, match="v3-train-42001-002"):
            starts_v3.verify(moved)
        fx.write_bytes(good)
    finally:
        moved.rename(out)


def test_fixtures_carry_their_exposure_and_original_start(corpus):
    """Catches: an exposure transform that changes more than the coach's item inputs."""
    out, _ = corpus
    for r in LOCK["starts"]["validation"][:6]:
        doc = json.loads((out / "fixtures" / f"{r['id']}.json").read_text(encoding="utf-8"))
        assert doc["item_profile"] == "belt-v3" and doc["item_exposure"] == r["exposure"]
        orig = starts.generate(starts.StartSettings(**{k: r[k] for k in (*starts_v3.AXES, "start_seed")}), name=r["id"])
        assert starts.state_hash_doc(orig, out / "fixtures") == r["original_state_hash"]
        assert items_v3.apply_exposure(orig, r["exposure"])["seats"] == doc["seats"]


def test_collector_refuses_the_blind_split_and_reads_seeds_from_the_lock(corpus):
    """Catches: labels computed for blind starts, or a collector using seeds other than the locked ones."""
    out, _ = corpus
    with pytest.raises(ValueError, match="blind"):
        C.split_starts(out, "blind")
    st, seeds = C.split_starts(out, "validation")
    assert seeds == list(range(62000, 62012)) and len(st) == 48
    assert {s["exposure"] for s in st} == set(items_v3.EXPOSURES) and all(s["split"] == "validation" for s in st)
