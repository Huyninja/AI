import json

import pytest

from tft_set19 import lobby_full_board as full
from tft_set19.arena import run_arena
from tft_set19.seat_comparison import hold


FIXTURE = full.ROOT / "lobbies/full_board_dev_4-5_through_stage6.json"


@pytest.mark.parametrize("seed", [19, 970000])
def test_previous_prefix_is_identical_for_every_seat(seed):
    old = full.load_full_board_lobby(full.SELECTION_FIXTURE)
    new = full.load_full_board_lobby(FIXTURE)
    old_lobby, _, _, old_end = full.play_calendar(old, seed, [], stop="5-5")
    new_lobby, _, _, new_end = full.play_calendar(new, seed, [], stop="5-5")
    assert old_end == new_end
    def gameplay(lb):
        return {k: v for k, v in lb.save().items() if k not in ("fixture", "fixture_sha256")}
    assert gameplay(old_lobby) == gameplay(new_lobby)


def test_resume_5_5_through_final_placement_and_compare_all_stage_6_fights(tmp_path):
    spec = full.load_full_board_lobby(FIXTURE)
    lb, _, _, end = full.play_calendar(spec, 970000, [], stop="5-5")
    assert end["kind"] == "coach_decision"
    back = full.FullBoardLobby.restore(json.loads(json.dumps(lb.save())))
    for game in (lb, back):
        game.run(lambda view: {"type": "hold"})
    assert json.loads(json.dumps(back.result())) == json.loads(json.dumps(lb.result()))
    assert lb.phase == "done" and lb.stage == "6-1"
    assert sorted(lb.placement.values()) == list(range(1, 9)) and lb.placement[0] == 4 and lb.placement[1] == 1
    assert lb.live() == [1] and not lb.conservation_errors()
    for record in lb.rounds_log:
        settled = record["settlement"]
        assert not settled["conservation_errors"]
        if record["type"] == "pvp" and record["stage"] >= "5-5":
            assert all(r["match"] for r in full.cross_check(settled, tmp_path))
    pve = full.settled_round(lb, "5-7")
    assert all(row["rewards"] == {"gold": 2} and row["hp_change"] == 0 for row in pve["outcomes"])
    run = run_arena(spec, 970000, {0: hold})
    assert run["stop"] == "finished"
    assert {s["seat"]: s["placement"] for s in run["seats"]} == lb.placement
    assert run["seats"][0]["stage"] == "5-5" and run["seats"][1]["stage"] == "6-1"


def test_surviving_players_at_a_finite_horizon_receive_no_final_rank():
    # Stress run with artificial health so every player reaches the last calendar entry.
    spec = full.load_full_board_lobby(FIXTURE, {"seats": {str(i): {"hp": 1000} for i in range(8)}})
    result = run_arena(spec, 42, dict.fromkeys(range(8), hold))
    assert result["stop"] == "cutoff" and result["stage"] == "7-1"
    assert all(r["placement"] is None and r["outcome"] == "censored" for r in result["seats"])
