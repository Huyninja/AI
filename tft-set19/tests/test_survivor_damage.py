import json
from itertools import product

import pytest

from tft_set19 import lobby_balance as balance, lobby_full_board as full, seat_sweep
from tft_set19.arena import run_arena
from tft_set19.seat_comparison import hold


def lobby(flat):
    patch = {"player_damage": balance.FLAT_SURVIVORS} if flat else None
    return full.FullBoardLobby(full.load_full_board_lobby(full.CALENDAR_FIXTURE, patch), 19)


@pytest.mark.parametrize("survivors,legacy,flat", [([], 7, 7), ([1], 8, 8), ([2], 9, 8),
                                                   ([3], 10, 8), ([1, 2, 3], 13, 10)])
def test_stage_four_loss_includes_the_base_and_the_surviving_champions(survivors, legacy, flat):
    for use_flat, amount in ((False, legacy), (True, flat)):
        game = lobby(use_flat)
        used = {}
        settled = game._apply_result(0, "loss", survivors, used)
        assert settled["hp_change"] == -amount
        assert used["unit_damage_by_star"] == ("historical_carry_forward" if use_flat else "assumption")
        assert game._apply_result(0, "win", survivors, {})["hp_change"] == 0


def test_replay_restores_damage_mode_and_legacy_keeps_its_format():
    default, flat = lobby(False), lobby(True)
    restored = full.FullBoardLobby.restore(json.loads(json.dumps(flat.save())))
    assert restored.spec.rules == flat.spec.rules and restored.spec.rule_status == flat.spec.rule_status
    assert default.spec.rules["unit_damage_by_star"] == {"1": 1, "2": 2, "3": 3}
    assert "player_damage" not in default.result()
    for spec in (flat.spec, restored.spec):
        settings = seat_sweep.inputs(spec, "hold", "hold", None)
        outcome = run_arena(spec, 19, {0: hold}, stop_before="4-6")
        for result in (settings, outcome):
            assert result["player_damage"] == balance.FLAT_SURVIVORS
            assert result["player_damage_status"] == "historical_carry_forward"
            assert result["player_damage_source"] == balance.PLAYER_DAMAGE_SOURCE
    with pytest.raises(full.L.LobbyError, match="player_damage"):
        full.load_full_board_lobby(full.CALENDAR_FIXTURE, {"player_damage": "bad"})


def test_launch_footage_totals_match_for_every_possible_assignment_of_unobserved_stars():
    evidence = full.ROOT / "research" / "rounds-19.1"
    footage = json.loads((evidence / "survivor-damage-observations.json").read_text(encoding="utf-8"))
    economy = json.loads((evidence / "launch-round-transitions.json").read_text(encoding="utf-8"))
    same_match = next(source for source in economy["sources"] if source["replay"] == footage["vod"])
    earlier = {r["round"]: r for r in same_match["round_results"]}
    for r in footage["rounds"]:
        start, intermediate, end = (r[k]["hp"] for k in ("precombat", "intermediate", "settled"))
        n = r["enemy_survivors"]
        assert r["survivor_stars"] is None
        assert earlier[r["stage"]]["hp_loss"] == start - end
        assert (start - intermediate, intermediate - end) == (n, 7)
        for stars in product((1, 2, 3), repeat=n):
            game = lobby(True)
            game.round = next(i for i, entry in enumerate(game.spec.calendar) if entry.stage == r["stage"])
            game.hp[0] = start
            assert game._apply_result(0, "loss", list(stars), {})["hp_after"] == end
