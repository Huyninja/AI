import copy
import itertools
import json
from collections import Counter

import pytest

from tft_set19 import lobby_full_board as full
from tft_set19 import opening_benchmark, opening_cases, seat_comparison, seat_sweep
from tft_set19.scouting import SeatScouting


FIXTURE = full.ROOT / "lobbies" / "full_board_dev_4-5_through_stage6.json"
PATCH = {"experimental_kda_three": "agreement"}


def test_complete_design_balances_board_economy_and_physical_seat():
    observed = [Counter() for _ in range(8)]
    for case in range(64):
        assignment = opening_cases.assignments(case)
        assert sorted(b for b, _ in assignment) == sorted(e for _, e in assignment) == list(range(8))
        for i, sources in enumerate(assignment):
            observed[i][sources] += 1
    balanced = Counter(itertools.product(range(8), repeat=2))
    assert all(c == balanced for c in observed)
    for bad in (True, 4.0, -1, 64):
        with pytest.raises(ValueError, match="opening case"):
            opening_cases.with_opening(FIXTURE, bad)


def test_original_case_uses_exact_original_patch_and_trajectory():
    assert opening_cases.with_opening(FIXTURE, None) is None
    assert opening_cases.with_opening(FIXTURE, 0, PATCH) is PATCH
    base = full.FullBoardLobby(full.load_full_board_lobby(FIXTURE, PATCH), 19)
    same = full.FullBoardLobby(full.load_full_board_lobby(FIXTURE, opening_cases.with_opening(FIXTURE, 0, PATCH)), 19)
    for game in (base, same):
        game.step({"type": "hold"}, 0)
        game.advance()
    assert base.save() == same.save()


def test_all_openings_load_with_exact_holdings_and_conserved_shared_stock():
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    stock = full.load_full_board_lobby(FIXTURE).cps[0].pool0
    keys = set()
    for case in range(64):
        patch = opening_cases.with_opening(FIXTURE, case)
        spec = full.load_full_board_lobby(FIXTURE, patch)
        lb = full.FullBoardLobby(spec, 988000)
        combined = full._merged_doc(FIXTURE, patch)
        assert not lb.conservation_errors() and spec.cps[0].pool0 == stock
        for i, (board, economy) in enumerate(opening_cases.assignments(case)):
            seat, b, e = combined["seats"][i], doc["seats"][board], doc["seats"][economy]
            assert {k: seat[k] for k in opening_cases.ECONOMY} == {k: e[k] for k in opening_cases.ECONOMY}
            for k in ("holdings", "bench_free_slots", "shop"):
                assert seat.get(k) == b.get(k)
            assert seat.get("item_bench", []) == b.get("item_bench", [])
            assert seat["policy"] == doc["seats"][i]["policy"] and seat["seat"] == i
            assert not lb.formation_errors(i) and len(lb.formations[i]) <= lb.sessions[i].level
        assert combined["scenario_outcomes"] == doc["scenario_outcomes"]
        keys.add(tuple((s.gold0, s.level0, str(s.units0)) for s in spec.cps))
    assert len(keys) == 64


def test_seat_patch_composes_and_explicitly_clears_fixed_shop_and_loose_items():
    belt = "DA_Component_GiantsBelt"
    raw = {**PATCH, "seats": {1: {"hp": 51, "item_bench": [belt]}}}
    untouched = copy.deepcopy(raw)
    spec = full.load_full_board_lobby(FIXTURE, opening_cases.with_opening(FIXTURE, 8, raw))
    assert raw == untouched
    # A rotation of one place moves board 1's loose component to seat 0. The HP stays at seat 1.
    assert spec.item_bench0 == {0: [belt]}
    assert spec.seats[0].shop is None and spec.seats[7].shop and spec.seats[1].hp == 51
    lb = full.FullBoardLobby(spec, 19)
    obs = SeatScouting(0, 1).view(lb)
    assert {"board_source", "economy_source", "case", "pool", "label"}.isdisjoint(obs)
    assert obs["scouting"]["last_seen"] == []
    settings = {"seats": {"1": {"level": 2, "xp": 0}}}
    with pytest.raises(full.L.LobbyError, match="fielded units exceed level"):
        opening_cases.with_opening(FIXTURE, 8, settings)


def test_parallel_benchmark_resumes_and_matches_individual_pair_comparisons(tmp_path):
    args = (FIXTURE, [1, 8], [988000], "hold", "seat2_fast8", tmp_path)
    manifest, stats = opening_benchmark.benchmark(*args, stop_before="4-6", workers=2)
    assert stats == {"computed": 2, "reused": 0}
    same, stats = opening_benchmark.benchmark(*args, stop_before="4-6", workers=1)
    assert same == manifest and stats == {"computed": 0, "reused": 2}
    rows = []
    for case in (1, 8):
        spec = full.load_full_board_lobby(FIXTURE, opening_cases.with_opening(FIXTURE, case))
        result = seat_comparison.compare_seats(spec, [988000], "hold", "seat2_fast8", stop_before="4-6")
        for r in result["rows"]:
            board, economy = opening_cases.assignments(case)[r["seat"]]
            rows.append({**r, "board": board, "economy": economy})
    assert seat_comparison.aggregate(rows) == manifest["combined"]
    for label, key in (("by_seat", "seat"), ("by_starting_board", "board"), ("by_starting_economy", "economy")):
        for i in range(8):
            assert manifest[label][str(i)] == seat_comparison.aggregate([r for r in rows if r[key] == i])


def test_verified_shard_detects_resigned_content_and_pins_policy_and_shop_code(tmp_path):
    spec = full.load_full_board_lobby(FIXTURE)
    manifest, _ = seat_sweep.sweep(spec, [19], "hold", "hold", tmp_path, stop_before="4-5")
    sources = manifest["inputs"]["sources"]
    assert all(n in sources for n in ("opponent_policies", "engine", "holdings", "lobby", "ruleset"))
    rows = list(seat_sweep.verified_rows(tmp_path, manifest))
    path = tmp_path / manifest["key"] / "19.json"
    shard = json.loads(path.read_text())
    shard["rows"][0]["baseline"]["hp"] += 7
    shard["sha256"] = seat_sweep.digest(shard["rows"])
    path.write_text(json.dumps(shard))
    assert len(rows) == 8
    with pytest.raises(ValueError, match="differs from the manifest"):
        list(seat_sweep.verified_rows(tmp_path, manifest))
