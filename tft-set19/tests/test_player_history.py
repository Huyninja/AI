import copy
import json

import pytest

from tft_set19 import lobby_full_board as full
from tft_set19 import player_history as history
from tft_set19.arena import PolicyArena, run_arena
from tft_set19.lobby import LobbyError
from tft_set19.rollouts import run_episode
from tft_set19.scouting import ScoutingEnv, SeatScouting
from tft_set19.seat_comparison import hold


SEED = 970000


@pytest.fixture(scope="module")
def spec():
    return full.load_full_board_lobby(full.SELECTION_FIXTURE)


def play_to(game, stage):
    while not game.done and game.stage != stage:
        seat = game.acting_seat()
        game.step({"type": "hold"} if seat == game.spec.coach_seat else game.policies[seat](game.observation(seat)), seat)


def test_standings_are_detached_and_unplayed_fights_and_opponent_shops_are_private(spec):
    env = PolicyArena(spec, SEED, observe_fights=True)
    first = env.observation()
    assert first["personal_fights"] == [] and first["scouting"]["last_seen"] == []
    assert [r["seat"] for r in first["standings"]] == list(range(8))
    assert all(set(row) == {"seat", "hp", "alive", "placement"} for row in first["standings"])
    assert all(row["alive"] and row["placement"] is None for row in first["standings"])
    first["standings"][1]["hp"] = 999
    assert env.observation()["standings"][1]["hp"] == 55
    # Simulate changes to an opponent's private state between observations without a public event.
    other = env._lobby.sessions[1]
    saved = list(other.shop)
    before = env.observation()
    other.gold += 50
    other.shop.reverse()
    assert before == env.observation()
    other.gold -= 50
    other.shop[:] = saved
    assert "standings" not in PolicyArena(spec, SEED).observation()
    with pytest.raises(LobbyError, match="boolean"):
        SeatScouting(0, 1, observe_fights=1)


def test_ghost_recipient_sees_the_copy_and_donor_sees_only_its_own_fight(spec):
    game = full.FullBoardLobby(spec, SEED)
    play_to(game, "5-1")
    r = next(e["settlement"] for e in game.rounds_log if e["stage"] == "4-6")
    recipient, donor = r["ghost"]
    assert [recipient, donor] == [5, 6]
    ghost = history.personal_fights(game, recipient)[-1]
    donor_fight = history.personal_fights(game, donor)[-1]
    assert (ghost["stage"], ghost["ghost"], ghost["opponent_seat"]) == ("4-6", True, donor)
    assert donor_fight["stage"] == "4-6" and not donor_fight["ghost"] and donor_fight["opponent_seat"] != recipient
    assert len(history.personal_fights(game, donor)) == 2
    ghost_record = next(f for f in r["fights"] if "ghost_of" in f)
    assert [u["champion"] for u in ghost["opponent_starting_board"]] == [u["champion"] for u in ghost_record["red_board"]["units"]]
    assert all(set(u) <= {"champion", "star", "row", "col", "item"} for u in ghost["opponent_starting_board"])
    assert set(ghost) == {"stage", "opponent_seat", "ghost", "result", "hp_before", "hp_after", "opponent_starting_board"}
    assert [u["stage"] for u in history.personal_fights(game, 7)] == ["4-5"]
    assert history.standings(game)[7] == {"seat": 7, "hp": 0, "alive": False, "placement": 8}
    ghost["opponent_starting_board"].clear()
    assert history.personal_fights(game, recipient)[-1]["opponent_starting_board"]


def test_later_repositioning_leaves_seen_board_and_unscouted_bench_private(spec):
    game = full.FullBoardLobby(spec, SEED)
    play_to(game, "4-6")
    seen = history.personal_fights(game, 0)
    opponent = seen[0]["opponent_seat"]
    assert opponent == 5
    known = copy.deepcopy(seen)
    game.formations[opponent][0]["col"] = 7
    assert history.personal_fights(game, 0) == known
    for x in seen:
        assert "bench" not in x and "shop" not in x and "seed" not in x


def test_json_save_preserves_personal_history_and_separate_scout_memory(spec):
    env = ScoutingEnv(spec, SEED, observe_fights=True, scouts_per_decision=1)
    env.step({"type": "scout", "seat": 1})
    env.step({"type": "hold"})
    view = env.observation()
    assert view["personal_fights"][0]["opponent_seat"] == 5
    assert [(x["seat"], x["observed_stage"]) for x in view["scouting"]["last_seen"]] == [(1, "4-5")]
    saved = json.loads(json.dumps(env.save()))
    restored = ScoutingEnv.restore(saved)
    assert restored.observation() == view and restored.save() == saved
    normal = ScoutingEnv(spec, SEED)
    assert "observe_fights" not in normal.save()


def test_enabling_history_never_changes_simulation_rng_or_places(spec):
    policies = {n: hold for n in range(8)}
    for seed in (19, SEED):
        base = run_arena(spec, seed, policies, stop_before="5-5", record=True)
        observed = run_arena(spec, seed, policies, stop_before="5-5", record=True, observe_fights=True)
        assert observed.pop("observe_fights") is True
        for seat, steps in observed["trajectories"].items():
            last = 0
            for step in steps:
                view = step["observation"]
                own = view.pop("standings")[int(seat)]
                records = view.pop("personal_fights")
                assert own["hp"] == view["hp"] and own["placement"] is None and own["alive"]
                assert len(records) >= last and all(f["opponent_seat"] != int(seat) for f in records)
                last = len(records)
        assert observed == base


def test_single_seat_rollout_emits_personal_history_at_checkpoint(spec):
    result = run_episode(spec, SEED, hold, record=True, observe_fights=True, stop_before="5-1")
    view = result["checkpoint_observation"]
    assert result["observe_fights"] and result["outcome"]["kind"] == "planning_checkpoint"
    assert [(f["stage"], f["opponent_seat"]) for f in view["personal_fights"]] == [("4-5", 5), ("4-6", 6)]
    assert not view["scouting"]["last_seen"]
