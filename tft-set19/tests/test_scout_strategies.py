import copy

from tft_set19 import arena, lobby_full_board as full, scout_strategies as s
from tft_set19.scouting import decision_actions
from tft_set19.seat_comparison import builtin, compare_pair, compare_seats


def unit(name, star):
    return {"champion": name, "star": star}


def scout(seat, stage, board=(), bench=()):
    return {"seat": seat, "observed_stage": stage, "board": list(board), "bench": list(bench)}


def fight(seat, stage, board):
    return {"opponent_seat": seat, "stage": stage, "opponent_starting_board": list(board)}


def test_sighting_order_and_missing_bench_are_explicit():
    view = {"stage": "5-1", "owned_copies": {}, "scouting": {
        "available_seats": [1, 2, 3], "last_seen": [scout(1, "4-6", bench=[unit(s.AHRI, 2)]), scout(2, "5-1"),
                                                    scout(3, "4-5", board=[unit(s.AHRI, 3)]), scout(4, "5-1")]},
            "personal_fights": [fight(2, "4-5", [unit(s.AHRI, 2)]), fight(1, "4-6", [unit(s.AHRI, 1)])]}
    rows = s.sightings(view, s.AHRI)
    assert [(r["seat"], r["source"], r["board_copies"], r["bench_copies"]) for r in rows] == [
        (1, "fight", 1, None), (2, "scout", 0, 0), (3, "scout", 9, 0)]
    assert s.contention(view)["observed_copies"] == 1 and not s.contention(view)["pivot"]
    view["standings"] = [{"seat": 1, "alive": False}, {"seat": 2, "alive": True}, {"seat": 3, "alive": False}]
    assert [r["seat"] for r in s.sightings(view, s.AHRI)] == [2]


def test_scout_controls_share_inspection_then_can_take_different_legal_actions():
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE, {"seats": {"0": {"gold": 22, "level": 8, "xp": 0}}})
    game = arena.PolicyArena(spec, 19, observe_fights=True)
    view = game.observation()
    choices = decision_actions(view)
    fixed, adaptive = builtin("scout-commit"), builtin("scout-pivot")
    assert choices[fixed(view, choices)] == choices[adaptive(view, choices)] == {"type": "scout", "seat": 1}
    game.step(game.actor, adaptive(view, choices))
    view = game.observation()
    # Match all private state the player knows, the shop, legal moves and timing. Vary one visible opponent board.
    view["owned_copies"][s.AHRI] = 1
    view["scouting"]["last_seen"] = [scout(1, "4-5", board=[unit(s.AHRI, 2)])]
    view["scouting"]["last_seen"][0]["after_coach_actions"] = 0
    view["shop_slots"] = [{"champion": None, "slot": i} for i in range(5)]
    view["level"] = 8
    view["gold"] = 18
    view["legal_actions"] = [{"type": "hold"}, {"type": "refresh"}]
    choices = decision_actions(view)
    assert choices[fixed(view, choices)] == {"type": "refresh"}
    assert choices[adaptive(view, choices)] == {"type": "hold"}
    for fake in ({"opponent_gold": 0}, {"opponent_shop": [s.AHRI] * 5}, {"pool": {s.AHRI: 0}}):
        assert adaptive({**view, **fake}, choices) == adaptive(view, choices)
    own_pair = copy.deepcopy(view)
    own_pair["owned_copies"][s.AHRI] = 2
    assert adaptive(own_pair, choices) == fixed(own_pair, choices)


def test_no_observation_means_no_claim_of_contention():
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    env = arena.PolicyArena(spec, 19, scouts_per_decision=0)
    view = env.observation()
    assert s.contention(view)["sightings"] == []
    actions = decision_actions(view)
    assert builtin("scout-pivot")(view, actions) == builtin("seat6_ahri_contest")(view, actions)


def test_scans_are_bounded_and_each_policy_reaches_the_next_round():
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    for name in s.NAMES:
        policy = builtin(name)
        run = arena.run_arena(spec, 19, {0: policy}, stop_before="5-1", record=True, observe_fights=True)
        assert run["stop"] == "planning_checkpoint"
        scans = [r for r in run["trajectories"]["0"] if r["action"]["type"] == "scout"]
        assert [r["observation"]["stage"] for r in scans] == ["4-5", "4-6", "4-7"]
        assert [r["action"]["seat"] for r in scans][:2] == [1, 2]
    pairs = compare_seats(spec, [19], *s.NAMES, stop_before="4-6")
    repeat = compare_pair(spec, 19, 3, lambda: builtin(s.NAMES[0]), lambda: builtin(s.NAMES[1]),
                          stop_before="4-6", observe_fights=True)
    assert pairs["rows"][3] == repeat
