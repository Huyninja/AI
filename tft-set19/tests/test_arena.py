import json

import pytest

from tft_set19 import lobby_full_board as full
from tft_set19.arena import PolicyArena, main, run_arena
from tft_set19.rollouts import run_episode
from tft_set19.scouting import decision_actions


def hold(view, choices):
    return next(i for i, a in enumerate(choices) if a["type"] == "hold")


def scout_then_hold(view, choices):
    return next((i for i, a in enumerate(choices) if a["type"] == "scout"), hold(view, choices))


def test_same_seven_scripts_as_the_single_coach_runner():
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    one = run_episode(spec, 19, scout_then_hold, stop_before="5-1", record=True)
    many = run_arena(spec, 19, {spec.coach_seat: scout_then_hold}, stop_before="5-1", record=True)
    assert many["trajectories"] == {str(spec.coach_seat): one["steps"]}
    seat = many["seats"][spec.coach_seat]
    assert seat["hp"] == one["outcome"]["hp"] == 26
    assert seat["placement"] is None and many["stop"] == "planning_checkpoint"


def test_scout_memory_and_history_are_separate_for_all_eight_players():
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    run = run_arena(spec, 19, dict.fromkeys(range(8), scout_then_hold), stop_before="5-1", record=True)
    assert len(run["trajectories"]) == 8
    for seat, trajectory in run["trajectories"].items():
        first, second = trajectory[:2]
        initial = first["observation"]["scouting"]
        assert initial["last_seen"] == [] and initial["remaining_scouts"] == 1
        assert int(seat) not in initial["available_seats"]
        visible = second["observation"]["scouting"]["last_seen"]
        assert len(visible) == 1 and visible[0]["seat"] == first["action"]["seat"]
        assert set(visible[0]) == {"seat", "observed_stage", "after_coach_actions", "hp", "level", "board", "bench"}
        for row in trajectory:
            assert decision_actions(row["observation"])[row["action_index"]] == row["action"] and row["accepted"]
        assert len(trajectory) == run["seats"][int(seat)]["accepted_decisions"]
    assert [s["placement"] for s in run["seats"]] == [None, None, None, None, None, 7, None, 8]
    plain = run_arena(spec, 19, dict.fromkeys(range(8), hold), stop_before="5-1")
    assert [s["hp"] for s in plain["seats"]] == [s["hp"] for s in run["seats"]]
    assert all(a["accepted_decisions"] * 2 == b["accepted_decisions"] for a, b in zip(plain["seats"], run["seats"]))


def test_index_and_seat_validation_precede_any_mutation():
    env = PolicyArena(full.load_full_board_lobby(), 19)
    seat, view = env.actor, env.observation()
    for bad_seat, idx in [(True, 0), (1 - seat, 0), (seat, True), (seat, 3.4), (seat, -1), (seat, 100000)]:
        with pytest.raises(ValueError):
            env.step(bad_seat, idx)
        assert env.actor == seat and env.observation() == view
    view["board"].clear()
    assert env.observation()["board"]
    with pytest.raises(ValueError, match="still in progress"):
        env.result()


def test_outcome_after_unsupported_combat_only_censors_surviving_seats():
    patch = {"seats": {"7": {"holdings": [{"champion": "DA_Lux19", "location": "board", "star": 1,
                                          "row": 3, "col": 4}]}}}
    spec = full.load_full_board_lobby(full.FIXTURE, patch)
    result = run_arena(spec, 19, dict.fromkeys(range(8), hold), record=True)
    assert result["stop"] == "unsupported"
    assert result["refusal"]["stage"] == "4-5"
    assert "DA_Lux19" in json.dumps(result["refusal"]["fights"])
    assert all(s["placement"] is None for s in result["seats"])
    assert sum(s["accepted_decisions"] for s in result["seats"]) == 7
    assert sum(not step["accepted"] for steps in result["trajectories"].values() for step in steps) == 1
    assert "DA_Lux19" not in json.dumps(result["trajectories"]["0"])


def test_cutoff_action_limit_and_real_eliminations_have_distinct_labels(capsys):
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    policies = dict.fromkeys(range(8), hold)
    limited = run_arena(spec, 19, policies, decision_limit=8)
    assert limited["stop"] == "decision_limit" and limited["seats"][7]["placement"] == 8
    assert limited["seats"][7]["stage"] == "4-5" and limited["seats"][0]["placement"] is None
    zero = run_arena(spec, 19, policies, decision_limit=0)
    assert all(s["accepted_decisions"] == 0 and s["placement"] is None for s in zero["seats"])
    assert main([str(full.CALENDAR_FIXTURE), "--seed", "19", "--stop-before", "5-1"]) == 0
    assert json.loads(capsys.readouterr().out) == run_arena(spec, 19, policies, stop_before="5-1")


def test_callback_mutation_is_private_and_record_is_detached():
    def vandal(view, choices):
        i = hold(view, choices)
        view["hp"] = -666
        choices[i]["type"] = "refresh"
        return i
    spec = full.load_full_board_lobby()
    def run(policy):
        return run_arena(spec, 19, {0: policy, 1: hold}, record=True)
    assert run(vandal) == run(hold)
    for policies in ({0: None}, {1: hold}, {True: hold, 0: hold}, {0: hold, 8: hold}):
        with pytest.raises(ValueError, match="policies"):
            run_arena(spec, 19, policies)
    with pytest.raises(ValueError, match="candidate actions"):
        run_arena(spec, 19, {0: lambda view, choices: True})
