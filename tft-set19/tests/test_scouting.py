import json

import pytest

from tft_set19.lobby import Lobby, LobbyError, load_lobby
from tft_set19.scouting import ScoutingEnv, main

from .conftest import AHRI, ROOT


FIXTURE = ROOT / "lobbies/ahri_lobby_4-5.json"
COMMANDS = ROOT / "examples/scouting/ahri_contest.json"
SCOUT = {"type": "scout", "seat": 6}
HOLD = {"type": "hold"}


def test_actual_opponent_upgrade_stays_hidden_until_next_scout():
    env = ScoutingEnv(load_lobby(FIXTURE), seed=115)
    assert env.observation()["scouting"]["last_seen"] == []
    first = env.step(SCOUT)["scouting"]["last_seen"][0]
    assert [(u["star"], u["champion"]) for u in first["bench"]] == [(1, AHRI)]
    assert [u["star"] for u in first["board"] if u["champion"] == AHRI] == [1]
    view = env.step(HOLD)
    assert view["stage"] == "4-6"
    assert first["observed_stage"] == "4-5"
    assert view["scouting"]["last_seen"] == [first]
    assert view["scouting"]["coach_actions_taken"] - first["after_coach_actions"] == 1
    view = env.step(SCOUT)
    seen, = view["scouting"]["last_seen"]
    assert seen["observed_stage"] == "4-6" and seen["after_coach_actions"] == 1
    assert seen["bench"] == []
    assert [u["star"] for u in seen["board"] if u["champion"] == AHRI] == [2]


def test_hidden_shop_gold_xp_and_pool_cannot_change_a_sighting():
    env = ScoutingEnv(load_lobby(FIXTURE))
    left = env.step(SCOUT)
    lb = env.lobby
    target = lb.sessions[6]
    target.gold += 999
    target.xp += 99
    target.shop[:] = [None] * len(target.shop)
    lb.pool[0] += 1
    assert env.step(SCOUT) == left
    seen, = left["scouting"]["last_seen"]
    assert set(seen) == {"seat", "observed_stage", "after_coach_actions", "hp", "level", "board", "bench"}
    assert set(seen["bench"][0]) == {"champion", "star", "item_count"}
    seen["bench"][0]["champion"] = "mutated"
    assert env.observation()["scouting"]["last_seen"][0]["bench"][0]["champion"] == AHRI


def test_scout_sequence_preserves_turn_randomness_and_lobby_replay():
    spec = load_lobby(FIXTURE)
    ordinary = Lobby(spec, 115)
    env = ScoutingEnv(spec, 115)
    while ordinary.advance() is not None:
        before = ordinary.save()
        seats = env.observation()["scouting"]["available_seats"]
        for seat in reversed(seats):
            view = env.step({"type": "scout", "seat": seat})
        assert env.lobby.save() == before
        assert [s["seat"] for s in view["scouting"]["last_seen"]] == list(range(1, 8))
        env.step(HOLD)
        ordinary.step(HOLD)
    assert env.observation() is None
    assert env.lobby.result() == ordinary.result()
    assert env.lobby.conservation_errors() == []
    with pytest.raises(LobbyError):
        env.step(SCOUT)


def test_json_replay_restores_stale_sightings_and_future_decisions():
    env = ScoutingEnv(load_lobby(FIXTURE), 115, overrides={1: "hold"})
    env.step(SCOUT)
    env.step(HOLD)
    assert env.observation()["stage"] == "4-6"
    saved = json.loads(json.dumps(env.save()))
    back = ScoutingEnv.restore(saved)
    assert back.observation() == env.observation()
    assert back.step(SCOUT) == env.step(SCOUT)
    assert back.step(HOLD) == env.step(HOLD)
    assert back.lobby.result() == env.lobby.result()
    with pytest.raises(LobbyError, match="fixture changed"):
        ScoutingEnv.restore({**saved, "fixture_sha256": "changed"})


def test_bad_or_eliminated_targets_leave_memory_and_lobby_unchanged():
    env = ScoutingEnv(load_lobby(FIXTURE))
    for bad in (0, 8, -1, True, "6", None):
        with pytest.raises(LobbyError):
            env.step({"type": "scout", "seat": bad})
    assert env.save()["commands"] == []
    assert env.observation()["scouting"]["last_seen"] == []
    env.step({"type": "scout", "seat": 7})
    view = env.step(HOLD)
    assert 7 not in view["scouting"]["available_seats"]
    save = env.save()
    with pytest.raises(LobbyError):
        env.step({"type": "scout", "seat": 7})
    assert env.observation() == view and env.save() == save


def test_public_replay_command_outputs_the_three_observations(capsys):
    assert main([str(FIXTURE), str(COMMANDS), "--seed", "115"]) == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [row["stage"] for row in rows] == ["4-5", "4-6", "4-6"]
    sightings = [r["scouting"]["last_seen"][0] for r in rows]
    assert sightings[0] == sightings[1] and sightings[2] != sightings[1]


def test_scouting_budget_replays_then_renews_on_the_next_coach_action():
    env = ScoutingEnv(load_lobby(FIXTURE), 115, scouts_per_decision=1)
    assert env.observation()["scouting"]["remaining_scouts"] == 1
    env.step(SCOUT)
    restored = ScoutingEnv.restore(json.loads(json.dumps(env.save())))
    for game in (env, restored):
        assert game.observation()["scouting"]["remaining_scouts"] == 0
        with pytest.raises(LobbyError, match="budget"):
            game.step({"type": "scout", "seat": 5})
        assert game.step(HOLD)["scouting"]["remaining_scouts"] == 1
        assert game.step(SCOUT)["scouting"]["remaining_scouts"] == 0
    assert env.save() == restored.save()
    blind = ScoutingEnv(load_lobby(FIXTURE), scouts_per_decision=0)
    with pytest.raises(LobbyError, match="budget"):
        blind.step(SCOUT)
    assert blind.observation()["scouting"]["last_seen"] == []
