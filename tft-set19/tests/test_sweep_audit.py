import copy
import json

import pytest

from tft_set19 import lobby_full_board as full, seat_sweep as sweep, sweep_audit as audit


def test_old_manifest_reorders_seeds_and_preserves_endpoints(tmp_path):
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    old, _ = sweep.sweep(spec, [19, 20], "hold", "hold", tmp_path, stop_before="4-5")
    same, _ = sweep.sweep(spec, [20, 19], "hold", "hold", tmp_path, stop_before="4-5")
    out = audit.compare(old, tmp_path, same, tmp_path)
    assert out["pairs"] == out["comparability"]["both"] == 16 and out["changed_prior_results"] == []
    assert out["arms"]["baseline"]["unchanged_completed_endpoints"] == 16
    bad = copy.deepcopy(same)
    bad["inputs"]["candidate"] = "seat2_fast8"
    with pytest.raises(ValueError, match="policies"):
        audit.compare(old, tmp_path, bad, tmp_path)
    bad = copy.deepcopy(same)
    bad["inputs"]["observe_fights"] = True
    with pytest.raises(ValueError, match="observation"):
        audit.compare(old, tmp_path, bad, tmp_path)


def test_recovered_unplaced_rank_and_changed_prior_rank_are_counted_independently(tmp_path):
    def saved(name, known, rank):
        cache = tmp_path / name
        inputs = {"fixture_sha256": "same", "baseline": "hold", "candidate": "hold", "stop_before": None, "code": name}
        key = sweep.digest(inputs)
        group = []
        for i in range(8):
            side = {"stop": "unsupported", "hp": 2, "stage": "5-2", "placement": None, "outcome": "censored"}
            if i == 0 and known:
                side.update(stop="finished", hp=0, outcome="eliminated", placement=4)
            if i == 1:
                side.update(hp=0, outcome="eliminated", placement=rank)
            group.append({"seed": 91, "seat": i, "baseline": side, "candidate": dict(side),
                          "comparable": side["placement"] is not None, "placement_result": "tie"})
        folder = cache / key
        folder.mkdir(parents=True)
        (folder / "91.json").write_text(json.dumps({"key": key, "seed": 91, "rows": group, "sha256": sweep.digest(group)}))
        shards = [{"seed": 91, "sha256": sweep.digest(group)}]
        return {"inputs": inputs, "key": key, "shards": shards, "sha256": sweep.digest(shards)}, cache
    before, bc = saved("before", False, 7)
    after, ac = saved("after", True, 6)
    r = audit.compare(before, bc, after, ac)
    assert r["comparability"] == {"both": 1, "newly_comparable": 1, "newly_excluded": 0, "neither": 6}
    assert r["arms"]["baseline"]["newly_ranked"] == 1
    assert r["arms"]["baseline"]["changed_known_placement"] == 1
    assert r["arms"]["baseline"]["previously_ranked_now_unknown"] == 0
    reverse = audit.compare(after, ac, before, bc)
    assert reverse["arms"]["candidate"]["previously_ranked_now_unknown"] == 1
    assert reverse["arms"]["candidate"]["changed_known_placement"] == 1
    assert [(z["seat"], z["arm"]) for z in r["changed_prior_results"]] == [(1, "baseline"), (1, "candidate")]


def test_counterbalanced_manifest_verified_case_by_case(tmp_path):
    from tft_set19.opening_benchmark import benchmark
    m, _ = benchmark(full.SELECTION_FIXTURE, [0, 1], [91], "hold", "hold", tmp_path, stop_before="4-5")
    result = audit.compare(m, tmp_path, m, tmp_path)
    assert result["pairs"] == 16 and result["strict_preference_reversals"] == 0
    assert result["changed_prior_results"] == [] and result["before"]["cases"] == 2
    changed = copy.deepcopy(m)
    changed["gameplay_seeds"].append(92)
    with pytest.raises(ValueError, match="seeds"):
        audit.compare(m, tmp_path, changed, tmp_path)
