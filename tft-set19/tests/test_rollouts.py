import json

import pytest

from tft_set19 import lobby_full_board as full
from tft_set19.lobby import load_lobby
from tft_set19.rollouts import main, run_episode
from tft_set19.scouting import ScoutingEnv, decision_actions

from .conftest import ROOT


LEGACY = ROOT / "lobbies/ahri_lobby_4-5.json"
CALENDAR = ROOT / "lobbies/ahri_lobby_4-5_to_6-1_uncontested.json"


def hold(view, actions):
    return next(i for i, a in enumerate(actions) if a["type"] == "hold")


def test_cutoff_survivor_has_no_rank_and_observations_replay_every_choice():
    spec = full.load_full_board_lobby()
    def scout_then_hold(view, actions):
        return next((i for i, a in enumerate(actions) if a == {"type": "scout", "seat": 6}), hold(view, actions))
    run = run_episode(spec, 19, scout_then_hold, record=True)
    assert run["outcome"] == {"kind": "cutoff_alive", "stage": "4-7", "hp": 26, "placement": None}
    env = ScoutingEnv(spec, 19, scouts_per_decision=1, stop_on_elimination=True)
    assert run["accepted_decisions"] == len(run["steps"]) == 4
    for step in run["steps"]:
        view = env.observation()
        assert view == step["observation"]
        assert step["accepted"] and decision_actions(view)[step["action_index"]] == step["action"]
        assert not ({"pool", "rounds", "seed", "placement", "last_opponent"} & set(view))
        env.step(step["action"])
    assert env.observation() is None and env.outcome() == run["outcome"]
    assert run_episode(spec, 19, hold, scouts_per_decision=0)["outcome"] == run["outcome"]


def test_coach_elimination_ends_its_episode_while_other_seats_are_still_planning():
    patch = {"coach_seat": 7, "seats": {"0": {"policy": "seat7_level9_greedy"}, "7": {"policy": None}}}
    spec = load_lobby(LEGACY, patch)
    run = run_episode(spec, 19, hold, record=True)
    assert run["accepted_decisions"] == 1
    assert run["outcome"] == {"kind": "eliminated", "stage": "4-5", "hp": -3, "placement": 8}
    env = ScoutingEnv(spec, 19, stop_on_elimination=True)
    assert env.step({"type": "hold"}) is None and not env.lobby.done and env.lobby.stage == "4-6"
    back = ScoutingEnv.restore(json.loads(json.dumps(env.save())))
    assert back.observation() is None and back.outcome() == run["outcome"]
    assert all(a["stage"] == "4-5" for a in back.lobby.actions)


def test_lobby_winner_is_a_real_first_place():
    depleted = {"hp": 1, "holdings": [{"champion": "DA_Lux19", "star": 1, "count": 1, "location": "bench"}]}
    spec = load_lobby(CALENDAR, {"seats": {str(i): depleted for i in range(1, 8)}})
    run = run_episode(spec, 19, hold)
    assert run["outcome"] == {"kind": "winner", "stage": "4-5", "hp": 24, "placement": 1}
    assert "steps" not in run


def test_unsupported_opponent_is_censored_and_its_private_fields_never_reach_the_record():
    patch = {"seats": {"7": {"holdings": [{"champion": "DA_Lux19", "location": "board", "star": 1, "row": 3, "col": 4}]}}}
    spec = full.load_full_board_lobby(full.FIXTURE, patch)
    run = run_episode(spec, 19, hold, record=True)
    assert run["outcome"] == {"kind": "unsupported", "stage": "4-5", "hp": None, "placement": None}
    assert run["accepted_decisions"] == 0 and [s["accepted"] for s in run["steps"]] == [False]
    assert "DA_Lux19" not in json.dumps(run) and "patch" not in run
    assert run["patch_sha256"] != run_episode(full.load_full_board_lobby(), 19, hold)["patch_sha256"]


def test_policy_input_mutation_does_not_change_the_record_or_applied_action():
    def modifies_input(view, actions):
        index = hold(view, actions)
        view["hp"] = -999
        actions[index]["type"] = "refresh"
        return index
    run = run_episode(load_lobby(LEGACY), 19, modifies_input, record=True)
    assert run == run_episode(load_lobby(LEGACY), 19, hold, record=True)
    for choice in (True, -1, 0.5, 10000):
        with pytest.raises(ValueError, match="candidate actions"):
            run_episode(load_lobby(LEGACY), 19, lambda _v, _a: choice)


def test_public_rollout_command_writes_replayable_steps(tmp_path, capsys):
    path = tmp_path / "public-steps.json"
    assert main([str(full.FIXTURE), "--seed", "19", "--policy", "scout-hold", "--record", str(path)]) == 0
    saved = json.loads(path.read_text(encoding="utf-8"))
    steps = saved.pop("steps")
    assert len(steps) == 4 and saved == json.loads(capsys.readouterr().out)


def test_checkpoint_precedes_all_choices_in_the_requested_stage():
    spec = full.load_full_board_lobby()
    run = run_episode(spec, 19, hold, stop_before="4-6", record=True)
    assert run["outcome"] == {"kind": "planning_checkpoint", "stage": "4-6", "hp": 26, "placement": None}
    assert run["accepted_decisions"] == 1 and run["steps"][0]["observation"]["stage"] == "4-5"
    assert run["checkpoint_observation"]["gold"] == 39 and run["checkpoint_observation"]["scouting"]["last_seen"] == []
    assert run_episode(spec, 19, hold, stop_before="4-5")["accepted_decisions"] == 0
    with pytest.raises(ValueError, match="planning stage"):
        run_episode(spec, 19, hold, stop_before="9-9")
