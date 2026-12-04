import json

import pytest

from tft_set19 import lobby_full_board as full
from tft_set19 import seat_comparison as comparison


def test_nonfocal_actors_and_start_are_held_fixed(monkeypatch):
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    original = comparison.run_arena
    calls = []
    def spy(s, seed, policies, **kw):
        calls.append((s, seed, policies.copy(), kw))
        return original(s, seed, policies, **kw)
    monkeypatch.setattr(comparison, "run_arena", spy)
    row = comparison.compare_pair(spec, 983000, 6, lambda: comparison.hold,
                                  lambda: comparison.builtin("seat6_ahri_contest"), stop_before="5-1")
    assert row["seed"] == 983000 and row["seat"] == 6 and row["comparable"]
    assert len(calls) == 2
    for s, seed, policies, kw in calls:
        assert s is spec and seed == 983000 and kw == {"stop_before": "5-1", "observe_fights": False}
        assert set(policies) == {0, 6} and policies[0] is comparison.hold
    assert calls[0][2][6] is not calls[1][2][6]


def test_live_ranks_stay_unresolved_and_refused_arms_remain_in_denominator(monkeypatch):
    def end(rank, last, stop):
        seats = [{"placement": i + 1 if i >= last else None} for i in range(8)]
        if rank is not None:
            # Put the focal player in that eliminated position without changing the remaining rank range.
            seats[0], seats[rank - 1] = seats[rank - 1], seats[0]
        seats[0].update(stage="4-6", hp=-4 if rank else 17, outcome="eliminated" if rank else "censored")
        return {"seats": seats, "stop": stop}
    spec = full.load_full_board_lobby()
    def paired(base, cand):
        samples = iter([base, cand])
        monkeypatch.setattr(comparison, "run_arena", lambda *a, **kw: next(samples))
        return comparison.compare_pair(spec, 19, 0, lambda: comparison.hold, lambda: comparison.hold)
    win = paired(end(7, 5, "cutoff"), end(None, 4, "cutoff"))
    assert win["placement_gain_bounds"] == [3, 6] and win["placement_result"] == "better"
    assert win["survival_gain"] == 1 and win["remaining_hp_gain"] == 17
    ambiguous = paired(end(None, 6, "cutoff"), end(5, 4, "cutoff"))
    assert ambiguous["placement_gain_bounds"] == [-4, 1] and ambiguous["placement_result"] == "unresolved"
    refused = paired(end(None, 6, "unsupported"), end(5, 4, "cutoff"))
    assert not refused["comparable"] and "placement_gain_bounds" not in refused
    settled = paired(end(7, 4, "unsupported"), end(5, 4, "finished"))
    assert settled["comparable"] and settled["placement_gain_bounds"] == [2, 2]
    assert comparison.aggregate([settled])["comparable_after_other_players_stopped"] == 1
    summary = comparison.aggregate([win, ambiguous, refused])
    assert summary["pairs"] == 3 and summary["comparable"] == 2 and summary["excluded"] == 1
    assert summary["both_final_placements_known"] == 0
    assert summary["mean_placement_gain_bounds"] == [-0.5, 3.5]
    assert summary["survival"] == {"gained": 1, "lost": 1, "same": 0}
    assert comparison.aggregate([refused])["mean_remaining_hp_gain"] is None


def test_eight_seats_per_seed_worker_invariance_and_frozen_hold_control(tmp_path, capsys):
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    single = comparison.compare_seats(spec, iter([19, 20]), "hold", "hold", stop_before="4-6")
    multi = comparison.compare_seats(spec, [19, 20], "hold", "hold", stop_before="4-6", workers=2)
    assert single == multi
    assert [(r["seat"], r["seed"]) for r in single["rows"]] == [(i, s) for s in (19, 20) for i in range(8)]
    assert all(r["baseline"] == r["candidate"] and r["survival_gain"] == 0 for r in single["rows"])
    assert single["combined"]["placement"]["unresolved"] > 0 and single["combined"]["mean_remaining_hp_gain"] == 0
    out = tmp_path / "rows.json"
    comparison.main([str(full.CALENDAR_FIXTURE), "--candidate", "hold", "--first-seed", "19", "--seeds", "2",
                     "--stop-before", "4-6", "--json", str(out)])
    assert single["combined"] == json.loads(capsys.readouterr().out)
    assert single == json.loads(out.read_text(encoding="utf-8"))


@pytest.mark.parametrize("seeds,workers", [([], 1), ([1, 1], 1), ([True], 1), ([1], 0)])
def test_invalid_experiment_cannot_duplicate_seed_or_silent_skip(seeds, workers):
    with pytest.raises(ValueError):
        comparison.compare_seats(full.load_full_board_lobby(), seeds, "hold", "hold", workers=workers)
