"""Opt-in positioning behaviours for scripted full-board opponents (training assumptions)."""

import json

import pytest

from tft_set19 import lobby as L
from tft_set19 import lobby_full_board as F
from tft_set19 import opponent_positioning as OP
from tft_set19.opponent_policies import OBSERVATION_KEYS, ScriptedPolicy

MIX = {"weights": {"stay": 1, "carry_corner": 1, "front_spread": 1}, "behavior_seed": 0}


def varied(cfg=MIX, patch=None):
    return F.load_full_board_lobby(F.CALENDAR_FIXTURE, {**(patch or {}), "opponent_positioning": cfg})


def moves(lb):
    return [a for a in lb.actions if a["type"] == "move" and a["seat"] != lb.spec.coach_seat]


# ---- configuration and assignment ------------------------------------------------------------------------------------

@pytest.mark.parametrize("cfg, match", [
    ({"weights": {"teleport": 1}}, "weights"),
    ({"weights": {"stay": 0}}, "positive sum"),
    ({"weights": {"stay": True}}, "weights"),
    ({"behavior_seed": True}, "JSON integer"),
    ({"behavior_seed": 1.0}, "JSON integer"),
    ({"seats": {"0": "stay"}}, "scripted seat"),
    ({"seats": {"3": "orbit"}}, "scripted seat"),
    ({"mood": "aggressive"}, "keys"),
])
def test_malformed_configs_are_refused_at_load(cfg, match):
    with pytest.raises(L.LobbyError, match=match):
        varied(cfg)


def test_default_fixtures_keep_their_policies_saves_and_results():
    for fx in (F.FIXTURE, F.CALENDAR_FIXTURE):
        lb = F.FullBoardLobby(F.load_full_board_lobby(fx), 19)
        assert lb.behaviors == {} and lb.spec.positioning is None
        assert all(type(p) is ScriptedPolicy for p in lb.policies.values())
        assert "behaviors" not in lb.save()[F.SAVE_KEY] and "positioning" not in lb.result()


def test_assignment_is_fixed_or_drawn_per_seat_and_recorded_outside_observations():
    lb = F.FullBoardLobby(varied(), 19)
    assert lb.behaviors == {1: "carry_corner", 2: "stay", 3: "carry_corner", 4: "stay", 5: "stay", 6: "carry_corner",
                            7: "front_spread"}
    fixed = F.FullBoardLobby(varied({**MIX, "seats": {"2": "front_spread"}}), 19)
    assert fixed.behaviors == {**lb.behaviors, 2: "front_spread"}  # the other seats' draws are unchanged
    assert F.FullBoardLobby(varied(), 23).behaviors == lb.behaviors  # the lobby seed does not draw behaviours
    assert lb.result()["positioning"]["behaviors"]["7"] == "front_spread"
    assert "assumption" in lb.result()["positioning"] and "no claim about real player frequencies" in OP.ASSUMPTION


def test_the_behaviour_seed_alone_cannot_change_shops_or_holdings():
    a, b = F.FullBoardLobby(varied(), 19), F.FullBoardLobby(varied({**MIX, "behavior_seed": 5}), 19)
    assert a.behaviors != b.behaviors
    sa, sb = a.save(), b.save()
    for d in (sa, sb):
        d.pop("patch")
        d[F.SAVE_KEY].pop("behaviors")
    assert sa == sb  # pool, every seat's shop and holdings, formations, HP, gold: the same before any action
    base = F.FullBoardLobby(F.load_full_board_lobby(F.CALENDAR_FIXTURE), 19).save()
    base.pop("patch")
    assert sa == base


# ---- weights: finite, proportional, never a zero-weight draw ---------------------------------------------------------

@pytest.mark.parametrize("weights", [{"stay": float("nan")}, {"stay": 1, "front_spread": float("nan")},
                                     {"stay": float("inf")}, {"carry_corner": 1, "stay": float("-inf")},
                                     {"stay": 10 ** 400}, {"stay": 0.0, "carry_corner": 0}])
def test_non_finite_or_unrepresentable_weights_are_refused(weights):
    with pytest.raises(OP.PositioningConfigError):
        OP.validate({"weights": weights}, [1, 2])
    with pytest.raises(L.LobbyError):
        varied({"weights": weights})


def test_a_zero_weight_behaviour_is_never_drawn_even_when_the_total_overflows():
    seats = list(range(1, 8))
    cfg = {"weights": {"carry_corner": 1e308, "front_spread": 1e308, "stay": 0}}
    assert sum(cfg["weights"].values()) == float("inf")  # the case that used to give every seat "stay"
    seen = {}
    for bs in range(300):
        got = OP.assign(OP.validate({**cfg, "behavior_seed": bs}, seats), seats, L._seed_int)
        for b in got.values():
            seen[b] = seen.get(b, 0) + 1
    assert set(seen) == {"carry_corner", "front_spread"}
    assert abs(seen["carry_corner"] - seen["front_spread"]) < 0.1 * 2100  # equal weights: about half each
    # the same proportions at a small scale give the same split, seat by seat
    small = {"weights": {"carry_corner": 1, "front_spread": 1, "stay": 0}}
    for bs in range(50):
        a = OP.assign(OP.validate({**cfg, "behavior_seed": bs}, seats), seats, L._seed_int)
        b = OP.assign(OP.validate({**small, "behavior_seed": bs}, seats), seats, L._seed_int)
        assert a == b and "stay" not in a.values()
    lb = F.FullBoardLobby(varied({**cfg, "behavior_seed": 0}), 19)
    assert "stay" not in lb.behaviors.values()


def test_the_rounding_fallback_takes_a_positive_weight(monkeypatch):
    class Top:  # a draw at the very top of the range, where rounding can put r at the total
        def __init__(self, seed):
            pass

        def random(self):
            return 1.0

    monkeypatch.setattr(OP.random, "Random", Top)
    for w in ({"carry_corner": 1, "stay": 0}, {"carry_corner": 2, "front_spread": 1, "stay": 0},
              {"carry_corner": 1e308, "front_spread": 1e308, "stay": 0}):
        got = OP.assign(OP.validate({"weights": w}, [1, 2]), [1, 2], L._seed_int)
        assert set(got.values()) <= {n for n, v in w.items() if v > 0}


def test_existing_assignments_are_unchanged():
    seats = list(range(1, 8))
    mix = {"weights": {"stay": 1, "carry_corner": 1, "front_spread": 1}}
    got0 = OP.assign(OP.validate({**mix, "behavior_seed": 0}, seats), seats, L._seed_int)
    assert got0 == {1: "carry_corner", 2: "stay", 3: "carry_corner", 4: "stay", 5: "stay", 6: "carry_corner",
                    7: "front_spread"}
    got = OP.assign(OP.validate({**mix, "behavior_seed": 970000}, seats), seats, L._seed_int)
    assert got == {1: "front_spread", 2: "carry_corner", 3: "stay", 4: "front_spread", 5: "front_spread", 6: "stay",
                   7: "carry_corner"}


# ---- what a behaviour reads ------------------------------------------------------------------------------------------

class Recording(dict):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.read = set()

    def __getitem__(self, k):
        self.read.add(k)
        return super().__getitem__(k)

    def get(self, k, default=None):
        self.read.add(k)
        return super().get(k, default)


def _to_seat(lb, seat):
    while lb.acting_seat() != seat:
        s = lb.acting_seat()
        lb.step({"type": "hold"} if s == 0 else lb.policies[s](lb.observation(s)), s)


def test_a_behaviour_reads_only_the_player_view_and_its_own_history():
    lb = F.FullBoardLobby(varied(), 19)
    pol = lb.policies[1]  # carry_corner
    real, seen = pol.history, []
    pol.history = lambda: seen.append(1) or real()
    reads = set()
    while lb.stage == "4-5":
        s = lb.acting_seat()
        if s == 1:
            obs = Recording(lb.observation(1))
            a = pol(obs)
            reads |= obs.read
            assert a in lb.legal_actions(1)
            lb.step(a, 1)
        else:
            lb.step({"type": "hold"} if s == 0 else lb.policies[s](lb.observation(s)), s)
    assert reads <= set(OBSERVATION_KEYS)
    assert seen  # the only other input: the seat's own actions, consulted before it holds
    assert real() and all(x["seat"] == 1 for x in real())
    assert [a["type"] for a in real()][-2:] == ["move", "hold"]


def test_an_unscouted_private_change_cannot_change_a_behaviour():
    lb = F.FullBoardLobby(varied(), 19)
    _to_seat(lb, 1)  # carry_corner
    saved = json.loads(json.dumps(lb.save()))
    # private to seat 1: seat 4's formation (moved Yunara) and seat 4's shop, with every observable field identical
    saved[F.SAVE_KEY]["formations"]["4"][3]["col"] = 7
    saved["seats"][4]["shop"] = list(reversed(saved["seats"][4]["shop"]))
    other = F.FullBoardLobby.restore(saved)
    assert other.formations[4] != lb.formations[4] and other.sessions[4].shop != lb.sessions[4].shop
    assert other.observation(1) == lb.observation(1)
    assert other.policies[1](other.observation(1)) == lb.policies[1](lb.observation(1))
    for s in range(8):  # no behaviour, seed or opponent internals in any observation
        if lb.acting_seat() == s:
            text = json.dumps(lb.observation(s))
            assert not any(b in text for b in OP.BEHAVIORS) and "behavior" not in text and "seed" not in text


# ---- moves are ordinary, bounded actions -----------------------------------------------------------------------------

def test_moves_are_legal_free_bounded_and_every_seat_still_holds():
    lb, pre, decisions, end = F.play_calendar(varied(), 19, [])
    assert end["kind"] == "coach_decision"
    ms = moves(lb)
    assert [(a["stage"], a["seat"], a["hex"]) for a in ms] == [("4-5", 1, [4, 1]), ("4-5", 6, [4, 7]),
                                                                ("4-5", 3, [4, 1])]
    per = {}
    for a in ms:
        per[(a["stage"], a["seat"])] = per.get((a["stage"], a["seat"]), 0) + 1
    assert max(per.values()) <= OP.MAX_MOVES_PER_PLANNING
    moved_ledger = [e for e in lb.ledger if e["kind"] == "move"]
    assert len(moved_ledger) == len(ms) and all(e["gold_delta"] == 0 for e in moved_ledger)
    for e in lb.rounds_log[:3]:  # every scripted seat held in each settled round
        assert "settlement" in e
    assert lb.conservation_errors() == [] and [x for i in range(8) for x in lb.formation_errors(i)] == []


@pytest.mark.parametrize("behavior, board, legal_hexes, expect", [
    ("carry_corner", [{"champion": "DA_Taric19", "star": 2, "items": 0, "hex": [1, 4]},
                      {"champion": "DA_19_Ahri", "star": 1, "items": 0, "hex": [4, 4]},
                      {"champion": "DA_Karthus19", "star": 2, "items": 0, "hex": [4, 5]}], [[4, 1], [4, 7]], (2, [4, 7])),
    ("carry_corner", [{"champion": "DA_19_Ahri", "star": 2, "items": 0, "hex": [4, 7]}], [[4, 1]], None),
    ("front_spread", [{"champion": "DA_Taric19", "star": 2, "items": 0, "hex": [1, 4]},
                      {"champion": "DA_Annie19", "star": 1, "items": 0, "hex": [1, 5]}], [[1, 6], [1, 3]], (1, [1, 6])),
    ("front_spread", [{"champion": "DA_Taric19", "star": 2, "items": 0, "hex": [1, 3]},
                      {"champion": "DA_Annie19", "star": 1, "items": 0, "hex": [1, 5]}], [[1, 6], [1, 2]], None),
    ("stay", [{"champion": "DA_19_Ahri", "star": 1, "items": 0, "hex": [4, 4]}], [[4, 1]], None),
])
def test_choose_move_by_hand(behavior, board, legal_hexes, expect):
    roles = {"DA_Taric19": "Tank", "DA_Annie19": "Tank", "DA_19_Ahri": "Caster", "DA_Karthus19": "Caster"}
    legal = [{"type": "hold"}] + [{"type": "move", "index": k, "champion": u["champion"], "star": u["star"],
                                   "from": u["hex"], "hex": hx} for k, u in enumerate(board) for hx in legal_hexes]
    m = OP.choose_move(behavior, {"stage": "4-5", "phase": "planning", "board": board, "legal_actions": legal}, roles)
    assert (None if m is None else (m["index"], m["hex"])) == expect


# ---- determinism -----------------------------------------------------------------------------------------------------

def test_restore_and_replay_reproduce_behaviours_and_outcomes_through_5_1():
    sp = varied()
    lb, pre, decisions, end = F.play_calendar(sp, 19, [{"type": "refresh"}])
    assert [d["stage"] for d in decisions] == ["4-5", "4-5", "4-6", "4-7", "5-1"]
    for d in decisions:
        back = F.FullBoardLobby.restore(json.loads(json.dumps(d["save"])))
        assert back.behaviors == lb.behaviors
        assert F.continue_calendar(back, [{"type": "refresh"}], d["prefix"]) == end
        assert L.norm_result(back) == L.norm_result(lb)
    again = F.replay_log(sp, 19, lb.actions)  # every scripted action, moves included, re-derived from its policy
    assert L.norm_result(again) == L.norm_result(lb)


def test_a_save_with_other_behaviours_is_refused():
    lb = F.FullBoardLobby(varied(), 19)
    saved = json.loads(json.dumps(lb.save()))
    saved[F.SAVE_KEY]["behaviors"]["7"] = "stay"
    with pytest.raises(L.LobbyError, match="behaviours"):
        F.FullBoardLobby.restore(saved)


def test_all_stay_plays_exactly_like_the_default_policies():
    a, *_ = F.play_calendar(varied({"weights": {"stay": 1}}), 19, [])
    b, *_ = F.play_calendar(F.load_full_board_lobby(F.CALENDAR_FIXTURE), 19, [])
    ra, rb = L.norm_result(a), L.norm_result(b)
    ra.pop("positioning")
    assert ra["actions"] == rb["actions"] and ra["rounds"] == rb["rounds"] and ra["seats"] == rb["seats"]
