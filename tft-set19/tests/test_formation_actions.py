import json

import pytest

from tft_set19 import lobby_full_board as full
from tft_set19.arena import PolicyArena, run_arena
from tft_set19.scouting import decision_actions


def spec(extra=None):
    return full.load_full_board_lobby(full.CALENDAR_FIXTURE, {"formation_actions": "all_hexes", **(extra or {})})


def make():
    return full.FullBoardLobby(spec(), 19)


def after_other_players_hold(lb):
    while lb.acting_seat() != 0:
        lb.step({"type": "hold"}, lb.acting_seat())


def at(lb, hx):
    obs = lb.observation(0)
    return next(k for k, u in enumerate(obs["board"]) if u["hex"] == hx)


def test_all_field_destinations_and_unique_swaps_in_owner_frame():
    lb = make()
    acts = lb.legal_actions(0)
    fields = [a for a in acts if a["type"] == "field" and a["index"] == 0]
    assert len(fields) == 28 and {tuple(a["hex"]) for a in fields} == {
        (r, c) for r in range(1, 5) for c in range(1, 8)}
    assert sum(a["replaces"] is not None for a in fields) == 5
    swaps = [tuple(sorted((tuple(a["from"]), tuple(a["hex"])))) for a in acts if a["type"] == "swap"]
    assert len(swaps) == len(set(swaps)) == 10
    parent = full.FullBoardLobby(full.load_full_board_lobby(full.CALENDAR_FIXTURE), 19)
    assert len([a for a in parent.legal_actions(0) if a["type"] == "field"]) == 1
    assert not [a for a in parent.legal_actions(0) if a["type"] == "swap"]
    with pytest.raises(full.L.LobbyError):
        parent.step({"type": "swap", "index": 0, "hex": [1, 4]}, 0)


def test_one_slot_swap_keeps_the_belt_and_equals_three_ordinary_moves():
    direct, via = make(), make()
    a, b, spare = [1, 3], [1, 4], [2, 1]
    direct.step({"type": "swap", "index": at(direct, a), "hex": b}, 0)
    after_other_players_hold(direct)
    for src, dest in [(a, spare), (b, a), (spare, b)]:
        via.step({"type": "move", "index": at(via, src), "hex": dest}, 0)
        after_other_players_hold(via)
    assert direct.planning_actions[0] == 1 and via.planning_actions[0] == 3
    assert direct.board_doc(0, "board") == via.board_doc(0, "board")
    assert direct.formations[0] == via.formations[0] and direct.pool == via.pool
    assert direct.sessions[0].gold == via.sessions[0].gold
    assert direct.sessions[0].units == via.sessions[0].units
    assert next(e for e in direct.formations[0] if e["items"])["col"] == 3
    assert direct.plan_fights() == via.plan_fights()
    back = full.FullBoardLobby.restore(json.loads(json.dumps(direct.save())))
    assert back.spec.formation_actions == "all_hexes" and back.plan_fights() == direct.plan_fights()
    assert not direct.conservation_errors() and not direct.formation_errors(0)


def test_field_to_any_hex_and_replace_while_below_level_cap():
    empty, occupied = make(), make()
    before = empty.sessions[0].bench_free
    empty.step({"type": "field", "index": 0, "hex": [2, 7]}, 0)
    assert len(empty.formations[0]) == 6 and empty.sessions[0].bench_free == before + 1
    assert any(e["champion"] == "DA_19_Ahri" and [e["row"], e["col"]] == [2, 7] for e in empty.formations[0])
    occupied.step({"type": "field", "index": 0, "hex": [1, 4]}, 0)
    assert len(occupied.formations[0]) == 5 and occupied.sessions[0].bench_free == before
    assert occupied.equipment(0)["holder"]["location"] == "bench"
    assert not occupied.formation_errors(0) and not occupied.conservation_errors()


def test_formation_aliases_and_invalid_destinations_do_not_mutate_state():
    lb = make()
    save = lb.save()
    for action in ({"type": "swap", "index": 0, "hex": [1, 3]}, {"type": "swap", "index": 0, "hex": [2, 1]},
                   {"type": "swap", "index": True, "hex": [4, 3]}, {"type": "swap", "index": 0, "hex": [1.0, 4]}):
        with pytest.raises(full.L.LobbyError):
            lb.step(action, 0)
        assert save == lb.save()
    lb.step({"type": "field", "index": 0, "hex": [2, 1]}, 0)
    after_other_players_hold(lb)
    assert not any(a["type"] == "swap" and {tuple(a["from"]), tuple(a["hex"])} == {(2, 1), (4, 4)}
                   for a in lb.legal_actions(0))


def test_full_board_and_full_bench_still_permit_exchanges():
    own = json.loads(full.CALENDAR_FIXTURE.read_text(encoding="utf-8"))["seats"][0]
    for champion in ("DA_Karthus19", "DA_Yunara19", "DA_Gnar19", "DA_Xayah19", "DA_Taric19",
                     "DA_Annie19", "DA_Neeko19", "DA_Lux19"):
        own["holdings"].append({"champion": champion, "star": 1, "location": "bench", "count": 1})
    cfg = {"seats": {"0": {"level": 5, "xp": 0, "holdings": own["holdings"], "bench_free_slots": 0}}}
    lb = full.FullBoardLobby(spec(cfg), 19)
    choices = lb.legal_actions(0)
    assert not any(a["type"] == "bench" for a in choices)
    assert all(a["replaces"] is not None for a in choices if a["type"] == "field")
    lb.step(next(a for a in choices if a["type"] == "field" and a["champion"] == "DA_Neeko19"), 0)
    after_other_players_hold(lb)
    lb.step(next(a for a in lb.legal_actions(0) if a["type"] == "swap"), 0)
    assert lb.sessions[0].bench_free == 0 and len(lb.formations[0]) == 5
    assert not lb.formation_errors(0) and not lb.conservation_errors()


def test_scouting_remains_stale_until_the_swapped_opponent_is_inspected_again():
    env = PolicyArena(spec(), 19)
    def act(kind, **fields):
        choices = decision_actions(env.observation())
        idx = next(i for i, a in enumerate(choices) if a["type"] == kind and all(a.get(k) == v for k, v in fields.items()))
        assert env.step(env.actor, idx)
    act("scout", seat=1)
    before = env.observation()["scouting"]["last_seen"][0]
    act("refresh")
    assert env.actor == 1
    act("swap")
    while env.actor != 0:
        act("hold")
    assert env.observation()["scouting"]["last_seen"] == [before]
    act("scout", seat=1)
    again = env.observation()["scouting"]["last_seen"][0]
    assert again["board"] != before["board"]


def test_player_policy_can_choose_the_new_action_by_index():
    def choose(view, actions):
        if view["scouting"]["coach_actions_taken"] == 0:
            return next(i for i, a in enumerate(actions) if a["type"] == "swap")
        return next(i for i, a in enumerate(actions) if a["type"] == "hold")
    result = run_arena(spec(), 19, {0: choose}, stop_before="4-6", record=True)
    assert result["trajectories"]["0"][0]["action"]["type"] == "swap"
    assert result["trajectories"]["0"][0]["accepted"] and result["stop"] == "planning_checkpoint"
