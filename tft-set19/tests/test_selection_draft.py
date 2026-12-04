"""Public 5-4 decisions, stock allocation, replay and placement labels."""

import copy
import json

import pytest

from tft_set19 import lobby_full_board as full
from tft_set19 import selection_draft as draft
from tft_set19.arena import run_arena
from tft_set19.lobby import LobbyError
from tft_set19.rollouts import run_episode
from tft_set19.scouting import SeatScouting, decision_actions
from tft_set19.seat_comparison import builtin


FILE = full.ROOT / "lobbies" / "selection_draft_dev.json"
SEED = 970000
BELT = "DA_Component_GiantsBelt"
TARIC = "DA_Taric19"
AHRI = "DA_19_Ahri"


@pytest.fixture(scope="module")
def opening():
    spec = full.load_full_board_lobby(full.SELECTION_FIXTURE, draft.with_file(None, FILE))
    lb = full.FullBoardLobby(spec, SEED)
    while lb.phase != "selection":
        seat = lb.acting_seat()
        action = {"type": "hold"} if seat == spec.coach_seat else lb.policies[seat](lb.observation(seat))
        lb.step(action, seat)
    return lb.save()


def finish_draft(lb):
    while lb.phase == "selection":
        lb.step({"type": "hold"})
    return next(r for r in lb.rounds_log if r["stage"] == "5-4")


def test_public_order_visibility_and_legal_picks(opening):
    lb = full.FullBoardLobby.restore(opening)
    assert lb.turn_order == sorted(lb.live(), key=lambda i: (lb.hp[i], i)) == [2, 0, 4, 1]
    assert lb.legal_actions(0) == []
    memory = SeatScouting(2, None)
    view = memory.view(lb)
    assert view["scouting"]["available_seats"] == [] and view["scouting"]["remaining_scouts"] == 0
    with pytest.raises(LobbyError, match="unavailable"):
        memory.inspect(lb, 0)
    assert set(view["selection"]) == {"offers", "picks"}
    assert all(set(o) == {"slot", "champion", "item"} for o in view["selection"]["offers"])
    assert {a["type"] for a in decision_actions(view)} == {"hold", "pick"}
    assert "pool" not in view and "seats" not in view
    view["selection"]["offers"].clear()
    assert len(lb.observation(2)["selection"]["offers"]) == 8
    assert lb.policies[2](lb.observation(2))["slot"] == 0


@pytest.mark.parametrize("action", [
    {"type": "pick", "slot": True}, {"type": "pick", "slot": 0.0}, {"type": "pick", "slot": -1},
    {"type": "pick", "slot": 9}, {"type": "pick", "slot": 1, "champion": AHRI}, {"type": "refresh"},
    {"type": "pick", "slot": 1, "seat": 2.0}, {"type": "hold", "stage": "5-5"},
])
def test_refused_choices_preserve_turn_pool_and_inventory(opening, action):
    lb = full.FullBoardLobby.restore(opening)
    before = lb.save()
    with pytest.raises(LobbyError):
        lb.step(action)
    assert lb.save() == before


def test_shared_slot_is_exclusive_and_component_follows_successful_pick(opening):
    lb = full.FullBoardLobby.restore(opening)
    before = lb.pool[lb.index[TARIC]]
    cash = lb.sessions[2].gold
    draws = lb.shop_draws
    previous_items = list(lb.items[2])
    assert len([u for u in lb.formations[2] if u["champion"] == TARIC and u["star"] == 1]) == 2
    lb.step({"type": "pick", "slot": 1})
    assert lb.sessions[2].gold == cash and lb.shop_draws == draws
    assert lb.pool[lb.index[TARIC]] == before - 1 and lb.items[2] == previous_items + [BELT]
    assert len([u for u in lb.formations[2] if u["champion"] == TARIC and u["star"] == 2]) == 1
    public = lb.observation(0)["selection"]
    assert public["picks"] == [{"seat": 2, "slot": 1, "champion": TARIC, "item": BELT}]
    assert 1 not in {o["slot"] for o in public["offers"]}
    assert 7 in {a.get("slot") for a in lb.legal_actions(0)}
    saved = lb.save()
    with pytest.raises(LobbyError):
        lb.step({"type": "pick", "slot": 1})
    assert saved == lb.save() and not lb.conservation_errors() and not lb.formation_errors(2)
    lb.step({"type": "pick", "slot": 0})
    assert any(u["champion"] == AHRI and u["star"] == 2 for u in lb.formations[0])


def test_full_bench_only_allows_an_immediate_combine(opening):
    lb = full.FullBoardLobby.restore(opening)
    lb.sessions[2].bench_free = 0
    assert [a.get("slot") for a in lb.legal_actions(2)] == [None, 1, 7]
    before = lb.save()
    with pytest.raises(LobbyError):
        lb.step({"type": "pick", "slot": 0})
    assert lb.save() == before
    lb.step({"type": "pick", "slot": 1})
    assert any(u["champion"] == TARIC and u["star"] == 2 for u in lb.formations[2])


def test_short_stock_filters_later_duplicate_at_opening():
    offers = [{"slot": i, "champion": c, "item": None} for i, c in enumerate([TARIC, AHRI, TARIC, TARIC])]
    assert draft.available_offers(offers, {TARIC: {"pool": 2}, AHRI: {"pool": 0}}) == [offers[0], offers[2]]


def test_mid_pick_json_restore_and_round_economy(opening):
    lb = full.FullBoardLobby.restore(opening)
    lb.step({"type": "pick", "slot": 1})
    twin = full.FullBoardLobby.restore(json.loads(json.dumps(lb.save())))
    for game in (lb, twin):
        game.step({"type": "pick", "slot": 0})
        record = finish_draft(game)
        selection = record["settlement"]
        assert selection["pick_order"] == [2, 0, 4, 1]
        assert [p["slot"] for p in selection["picks"]] == [1, 0, None, None]
        assert selection["stock"][AHRI]["pool_before"] - selection["stock"][AHRI]["pool_after"] == 1
        assert selection["stock"][TARIC]["pool_before"] - selection["stock"][TARIC]["pool_after"] == 1
        assert selection["items"][2]["after"].count(BELT) == selection["items"][2]["before"].count(BELT) + 1
        assert game.stage == "5-5" and not game.conservation_errors()
        assert all(not game.formation_errors(i) for i in range(8))
        entries = [r for r in game.ledger if r["kind"] == "passive_income"]
        assert not any(r["stage"] == "5-3" for r in entries)
        assert sorted(r["seat"] for r in entries if r["stage"] == "5-4") == [0, 1, 2, 4]
    assert json.dumps(lb.result(), sort_keys=True) == json.dumps(twin.result(), sort_keys=True)


@pytest.mark.parametrize("damage", ["order", "offer", "claim", "opening-pool", "removed-action"])
def test_tampered_mid_draft_fails_restore(opening, damage):
    lb = full.FullBoardLobby.restore(opening)
    lb.step({"type": "pick", "slot": 1})
    save = lb.save()
    entry = save["rounds_log"][-1]
    d = entry["draft"]
    if damage == "order":
        save["turn_order"].reverse()
    elif damage == "offer":
        d["offers"].pop()
    elif damage == "claim":
        d["picks"][0]["champion"] = AHRI
    elif damage == "opening-pool":
        d["before"][TARIC]["pool"] += 1
    else:
        save["actions"].pop()
    with pytest.raises(LobbyError, match="selection save"):
        full.FullBoardLobby.restore(save)


def test_policy_and_checkpoint_use_only_the_remaining_offers(opening):
    spec = full.FullBoardLobby.restore(opening).spec
    episode = run_episode(spec, SEED, builtin("pick-belt"), record=True, stop_before="5-4")
    assert episode["outcome"]["kind"] == "selection_checkpoint"
    assert episode["checkpoint_observation"]["selection"]["picks"][0]["slot"] == 0
    for name, slot in (("pick-first", 1), ("pick-belt", 1)):
        result = run_arena(spec, SEED, {0: builtin(name)}, record=True, stop_before="5-5")
        picks = [r for r in result["trajectories"]["0"] if r["action"]["type"] == "pick"]
        assert len(picks) == 1 and picks[0]["accepted"] and picks[0]["action"]["slot"] == slot
    both = {0: builtin("hold"), 2: builtin("hold")}
    for name, slot in (("pick-first", 0), ("pick-belt", 1)):
        both[0] = builtin(name)
        result = run_arena(spec, SEED, both, record=True, stop_before="5-5")
        assert [r["action"]["slot"] for r in result["trajectories"]["0"] if r["action"]["type"] == "pick"] == [slot]


def test_invalid_stage_and_unsupported_component_refused():
    patch = draft.with_file(None, FILE)
    bad = copy.deepcopy(patch)
    bad["scenario_outcomes"]["5-4"]["offers"][0]["item"] = "unknown"
    with pytest.raises(LobbyError, match="unsupported component"):
        full.load_full_board_lobby(full.SELECTION_FIXTURE, bad)
    with pytest.raises(LobbyError, match="outside this calendar"):
        full.load_full_board_lobby(full.CALENDAR_FIXTURE, patch)
