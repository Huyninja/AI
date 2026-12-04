import json

import pytest

from tft_set19.lobby import Lobby, LobbyError, load_lobby
from tft_set19.scouting import ScoutingCombatRefused, ScoutingEnv, decision_actions, main
from tft_set19 import lobby_full_board as full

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


def test_full_board_scout_uses_true_hexes_and_keeps_opponent_moves_unseen():
    base = json.loads(full.FIXTURE.read_text(encoding="utf-8"))
    units = base["seats"][6]["holdings"]
    moving = next(u for u in units if u["location"] == "board" and u["champion"] == AHRI and u["col"] == 4)
    moving["col"] = 1
    shifted = full.load_full_board_lobby(full.FIXTURE, {"seats": {"6": {"holdings": units}}})
    env = ScoutingEnv(load_lobby(full.FIXTURE), 19)
    other = ScoutingEnv(shifted, 19)
    assert env.observation() == other.observation()
    assert env.step({"type": "scout", "seat": 1}) == other.step({"type": "scout", "seat": 1})
    sights = [e.step(SCOUT)["scouting"]["last_seen"][-1] for e in (env, other)]
    assert [[u["hex"] for u in s["board"] if u["champion"] == AHRI] for s in sights] == [
        [[4, 4]], [[4, 1]]]
    assert all("hex" not in u for s in sights for u in s["bench"])
    direct = full.replay(full.load_full_board_lobby(), 19, [], stop_after=1)
    next_view = env.step(HOLD)
    assert next_view["hp"] == 26 and next_view["gold"] == 39 and next_view["stage"] == "4-6"
    assert next_view["scouting"]["last_seen"][-1] == sights[0]
    assert env.lobby.rounds_log == direct.rounds_log and env.lobby.conservation_errors() == []
    back = ScoutingEnv.restore(json.loads(json.dumps(env.save())))
    assert back.observation() == next_view
    refreshed = env.step(SCOUT)
    assert back.step(SCOUT) == refreshed
    current = refreshed["scouting"]["last_seen"][-1]
    assert [u["hex"] for u in current["board"] if u["champion"] == AHRI] == [[4, 4], [4, 5]]


def test_opponent_equipment_is_attached_to_the_right_visible_hex():
    # Move the coach role to seat 1 so the fixture's Belt holder in seat 0 is scoutable.
    raw = json.loads(full.FIXTURE.read_text(encoding="utf-8"))
    policy = raw["seats"][1]["policy"]
    patch = {"coach_seat": 1, "seats": {"0": {"policy": policy}, "1": {"policy": None}}}
    env = ScoutingEnv(full.load_full_board_lobby(full.FIXTURE, patch), 19)
    seen, = env.step({"type": "scout", "seat": 0})["scouting"]["last_seen"]
    holder, = [u for u in seen["board"] if u.get("item")]
    assert (holder["champion"], holder["star"], holder["item_count"], holder["item"], holder["hex"]) == (
        "DA_Taric19", 2, 1, full.BELT, [1, 4])


def test_refusal_in_a_scripted_turn_restores_the_coach_and_hides_private_reasons():
    patch = {"seats": {"7": {"holdings": [{"champion": "DA_Lux19", "location": "board", "star": 1, "row": 3, "col": 4}]}}}
    env = ScoutingEnv(full.load_full_board_lobby(full.FIXTURE, patch), 19, scouts_per_decision=1)
    view = env.step(SCOUT)
    before = env.lobby.save()
    save = env.save()
    for _ in range(2):
        with pytest.raises(ScoutingCombatRefused, match="^unsupported combat at 4-5$"):
            env.step(HOLD)
        assert env.observation() == view and env.lobby.save() == before and env.save() == save
    assert env.step({"type": "refresh"})["stage"] == "4-5"


def test_public_candidates_respect_time_budget_and_eliminations():
    env = ScoutingEnv(load_lobby(FIXTURE), 115, scouts_per_decision=2)
    def scout_seats(view):
        return [a["seat"] for a in decision_actions(view) if a["type"] == "scout"]
    assert scout_seats(env.observation()) == list(range(1, 8))
    assert 6 not in scout_seats(env.step(SCOUT))
    assert scout_seats(env.step({"type": "scout", "seat": 7})) == []
    next_view = env.step(HOLD)
    assert scout_seats(next_view) == list(range(1, 7))
    assert all(a in decision_actions(next_view) for a in next_view["legal_actions"])
    assert decision_actions(None) == []
