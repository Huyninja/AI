"""Opt-in full-board PvP lobby: holdings -> hexes -> full_board.fight -> the lobby's normal settlement."""

import json
import subprocess
import sys

import pytest

from tft_set19 import full_board as FB
from tft_set19 import lobby as L
from tft_set19 import lobby_cli
from tft_set19 import lobby_full_board as F
from tft_set19.combat.board import to_global
from tft_set19.four_unit import BELT

from .conftest import ROOT

LEGACY = ROOT / "lobbies" / "ahri_lobby_4-5.json"


def spec(patch=None):
    return F.load_full_board_lobby(F.FIXTURE, patch)


def coach_turn(lb):
    seat = lb.advance()
    assert seat == lb.spec.coach_seat
    return seat


def check(lb):
    assert lb.conservation_errors() == []
    assert [e for i in range(8) for e in lb.formation_errors(i)] == []


# ---- legality ---------------------------------------------------------------------------------------------------

def test_development_start_is_legal_and_shared_pool_feasible():
    sp = spec()
    lb = F.FullBoardLobby(sp, 19)
    check(lb)
    coach = sp.formations0[0]
    assert len({u["champion"] for u in coach}) >= 4 and all(u["champion"] in lb.fieldable for u in coach)
    assert any(len(sp.formations0[i]) >= 4 for i in range(1, 8))
    for i in range(8):
        d = lb.board_doc(i, f"seat {i}")
        FB.V.check_legal(d, sp.combat_profile)  # every opening board passes the resolver's own legality
        assert len(d["units"]) <= d["level"]
    assert lb.board_doc(0, "coach")["units"][1] == {"champion": "DA_Taric19", "star": 2, "row": 1, "col": 4,
                                                     "slot": "DA_Taric19@r1c4", "item": BELT}


@pytest.mark.parametrize("seat_patch, match", [
    ({"0": {"holdings": [{"champion": "DA_Taric19", "star": 2, "count": 1, "location": "board", "items": 1}]}},
     "needs row"),
    ({"0": {"holdings": [{"champion": "DA_Taric19", "star": 2, "count": 1, "location": "board", "row": 5, "col": 4}]}},
     "needs row"),
    ({"0": {"holdings": [{"champion": "DA_Taric19", "star": 1, "count": 1, "location": "board", "row": 1, "col": 4},
                         {"champion": "DA_Annie19", "star": 1, "count": 1, "location": "board", "row": 1, "col": 4}]}},
     "two fielded units"),
    ({"0": {"holdings": [{"champion": "DA_Taric19", "star": 1, "count": 2, "location": "board", "row": 1, "col": 4}]}},
     "own entry"),
])
def test_bad_formations_are_refused_at_load(seat_patch, match):
    with pytest.raises(L.LobbyError, match=match):
        spec({"seats": seat_patch})


def test_legacy_fixture_and_legacy_commands_are_kept_apart():
    with pytest.raises(L.LobbyError, match="combat_mode"):
        F.load_full_board_lobby(LEGACY)
    with pytest.raises(L.LobbyError, match="lobby_full_board"):
        lobby_cli._refuse_full_board(str(F.FIXTURE))
    lobby_cli._refuse_full_board(str(LEGACY))  # legacy fixtures are untouched


def test_field_actions_respect_level_roster_and_hexes():
    lb = F.FullBoardLobby(spec(), 19)
    seat = coach_turn(lb)
    legal = lb.legal_actions(seat)
    fields = [a for a in legal if a["type"] == "field"]
    # the coach is level 7 with 5 fielded: the bench Ahri goes to the back row's first free central hex
    assert fields == [{"type": "field", "index": 0, "champion": "DA_19_Ahri", "star": 1, "hex": [4, 2],
                       "replaces": None}]
    moves = [a for a in legal if a["type"] == "move"]
    assert len(moves) == 5 * (28 - 5) and all(a["hex"] not in [b["hex"] for b in lb.snapshot(seat)["board"]]
                                              for a in moves)
    with pytest.raises(L.LobbyError, match="illegal"):
        lb.step({"type": "move", "index": 0, "hex": [1, 4]}, seat)  # occupied by Taric
    with pytest.raises(L.LobbyError, match="illegal"):
        lb.step({"type": "move", "index": 0, "hex": [5, 4]}, seat)  # the enemy's side


# ---- copies, items, placement --------------------------------------------------------------------------------------

def test_placement_changes_keep_every_copy_and_the_item():
    lb = F.FullBoardLobby(spec(), 19)
    seat = coach_turn(lb)
    before = sorted((u["champion"], u["star"], u["items"]) for u in lb._units(seat))
    lb.step({"type": "move", "index": 1, "hex": [2, 4]}, seat)  # Taric (Belt) one row back
    seat = coach_turn(lb)
    board = lb.snapshot(seat)["board"]
    assert {"champion": "DA_Taric19", "star": 2, "location": "board", "items": 1, "hex": [2, 4]} in board
    lb.step({"type": "field", "index": 0, "hex": [4, 2]}, seat)  # the second Ahri copy
    seat = coach_turn(lb)
    tar = next(k for k, u in enumerate(lb.snapshot(seat)["board"]) if u["champion"] == "DA_Taric19")
    lb.step({"type": "bench", "index": tar}, seat)
    seat = coach_turn(lb)
    snap = lb.snapshot(seat)
    assert {"champion": "DA_Taric19", "star": 2, "location": "bench", "items": 1} in snap["bench"]
    assert sorted((u["champion"], u["star"], u["items"]) for u in lb._units(seat)) == before
    check(lb)
    # two identical Ahri 1-stars on the board: each keeps its own hex
    ahris = [u["hex"] for u in snap["board"] if u["champion"] == "DA_19_Ahri"]
    assert sorted(ahris) == [[4, 2], [4, 4]]
    k = next(k for k, u in enumerate(snap["board"]) if u["hex"] == [4, 2])
    lb.step({"type": "move", "index": k, "hex": [3, 1]}, seat)
    seat = coach_turn(lb)
    assert sorted(u["hex"] for u in lb.snapshot(seat)["board"] if u["champion"] == "DA_19_Ahri") == [[3, 1], [4, 4]]
    # selling the Belt holder returns the Belt to the item bench and the copies to the pool
    tar = next(k for k, u in enumerate(lb.snapshot(seat)["bench"]) if u["champion"] == "DA_Taric19")
    pool = lb.copies("DA_Taric19")["pool"]
    lb.step({"type": "sell", "location": "bench", "index": tar}, seat)
    assert lb.items[0] == [BELT] and lb.copies("DA_Taric19")["pool"] == pool + 3
    check(lb)


def test_a_combine_on_the_board_takes_its_copy_s_hex():
    lb = F.FullBoardLobby(spec({"seats": {"0": {"shop": ["DA_19_Ahri", "DA_Camille19", "DA_Amumu19", "DA_Braum19",
                                                          "DA_Garen19"]}}}), 19)
    seat = coach_turn(lb)
    lb.step({"type": "buy", "slot": 0}, seat)
    check(lb)
    board = lb.snapshot(0)["board"]
    assert {"champion": "DA_19_Ahri", "star": 2, "location": "board", "items": 0, "hex": [4, 4]} in board
    assert not any(u["champion"] == "DA_19_Ahri" for u in lb.snapshot(0)["bench"])
    assert L.H.copies_of(lb.sessions[0].units, lb.index["DA_19_Ahri"]) == 3


def test_selling_one_of_two_identical_fielded_copies_keeps_the_other_s_hex():
    lb = F.FullBoardLobby(spec(), 19)
    seat = coach_turn(lb)
    lb.step({"type": "field", "index": 0, "hex": [4, 2]}, seat)
    seat = coach_turn(lb)
    k = next(k for k, u in enumerate(lb.snapshot(seat)["board"]) if u["hex"] == [4, 4])
    lb.step({"type": "sell", "location": "board", "index": k}, seat)
    assert [u["hex"] for u in lb.snapshot(0)["board"] if u["champion"] == "DA_19_Ahri"] == [[4, 2]]
    check(lb)


# ---- edge cases: selling the Belt holder, JSON integers ----------------------------------------------------------

def _coach_alone(lb):
    """Every other seat holds; the coach locks/unlocks on its turns until only seat 0 is left in the rotation."""
    while lb.turn_order != [0]:
        seat = lb.acting_seat()
        if seat == 0:
            lb.step({"type": "unlock"} if lb.sessions[0].locked else {"type": "lock"}, 0)
        else:
            lb.step({"type": "hold"}, seat)
    return lb


def _holder_index(lb, seat=0):
    return next(k for k, u in enumerate(lb.snapshot(seat)["board"]) if u["items"])


def _sell_holder(lb):
    k = _holder_index(lb)
    held = lb.snapshot(0)["board"][k]
    gold, pool = lb.sessions[0].gold, lb.copies(held["champion"])["pool"]
    n_actions, n_ledger = len(lb.actions), len(lb.ledger)
    lb.step({"type": "sell", "location": "board", "index": k}, 0)
    new_ledger = lb.ledger[n_ledger:]
    sells = [e for e in new_ledger if e["kind"] == "sell"]
    assert len(sells) == 1 and sells[0]["champion"] == held["champion"] and sells[0]["star"] == held["star"]
    assert lb.sessions[0].gold == gold + sells[0]["gold_delta"] > gold
    assert lb.copies(held["champion"])["pool"] == pool + 3 ** (held["star"] - 1)
    assert [e["kind"] for e in new_ledger].count("unequip") == 1
    check(lb)
    return held, lb.actions[n_actions:], new_ledger


def test_selling_the_belt_holder_when_the_coach_is_alone_in_the_rotation_reequips_once():
    """Reproduction: seat 0 alone in the rotation sells its fielded Belt holder (Taric 2*) by its snapshot index. The
    sale applies once, the Belt returns and is auto-equipped once to the fielded Tank left (Annie), and every hex but
    Taric's stays."""
    lb = _coach_alone(F.FullBoardLobby(spec(), 19))
    before = {(e["champion"], e["row"], e["col"]) for e in lb.formations[0]}
    bench = lb.snapshot(0)["bench"]
    held, acts, ledger = _sell_holder(lb)
    assert held == {"champion": "DA_Taric19", "star": 2, "location": "board", "items": 1, "hex": [1, 4]}
    assert [a["type"] for a in acts] == ["sell", "equip"] and acts[1]["auto"] and acts[1]["champion"] == "DA_Annie19"
    assert [e["kind"] for e in ledger] == ["sell", "unequip", "equip"]
    assert lb.items[0] == [] and lb.equipment(0)["holder"] == {"champion": "DA_Annie19", "star": 1,
                                                               "location": "board"}
    assert {(e["champion"], e["row"], e["col"]) for e in lb.formations[0]} == before - {("DA_Taric19", 1, 4)}
    assert next(e for e in lb.formations[0] if e["champion"] == "DA_Annie19")["items"] == 1
    assert lb.snapshot(0)["bench"] == bench and lb.acting_seat() == 0
    assert L.H.copies_of(lb.sessions[0].units, lb.index["DA_Taric19"]) == 0
    # the round still settles from here, and the save restores mid-phase to the same game
    saved = json.loads(json.dumps(lb.save()))
    back = F.FullBoardLobby.restore(saved)
    assert L.norm_result(back) == L.norm_result(lb) and back.observation(0) == lb.observation(0)
    lb.step({"type": "hold"}, 0)
    back.step({"type": "hold"}, 0)
    assert L.norm_result(back) == L.norm_result(lb) and lb.rounds_log[0]["settlement"]["stage"] == "4-5"
    check(lb)


def test_selling_the_belt_holder_with_no_fielded_tank_left_keeps_the_belt_loose():
    lb = _coach_alone(F.FullBoardLobby(spec(), 19))
    annie = next(k for k, u in enumerate(lb.snapshot(0)["board"]) if u["champion"] == "DA_Annie19")
    lb.step({"type": "bench", "index": annie}, 0)
    held, acts, ledger = _sell_holder(lb)
    assert held["champion"] == "DA_Taric19" and [a["type"] for a in acts] == ["sell"]
    assert lb.items[0] == [BELT] and lb.equipment(0)["holder"] is None
    eq = [a for a in lb.legal_actions(0) if a["type"] == "equip"]
    assert eq and {a["champion"] for a in eq} <= set(lb.fieldable)  # the Belt can still be placed by hand
    assert {"champion": "DA_Annie19", "star": 1, "location": "bench", "items": 0} in lb.snapshot(0)["bench"]


def test_selling_one_of_two_same_champion_holders_on_different_hexes():
    holdings = [{"champion": "DA_Taric19", "star": 1, "count": 1, "location": "board", "items": 1, "row": 1, "col": 4},
                {"champion": "DA_Taric19", "star": 1, "count": 1, "location": "board", "row": 1, "col": 2},
                {"champion": "DA_19_Ahri", "star": 1, "count": 1, "location": "board", "row": 4, "col": 4},
                {"champion": "DA_Karthus19", "star": 1, "count": 1, "location": "board", "row": 4, "col": 3}]
    lb = _coach_alone(F.FullBoardLobby(spec({"seats": {"0": {"holdings": holdings}}}), 19))
    held, acts, _ = _sell_holder(lb)
    assert held["hex"] == [1, 4]
    # the other Taric keeps its own hex and receives the returned Belt (the only fielded Tank)
    assert [(e["champion"], e["row"], e["col"], e["items"]) for e in lb.formations[0]
            if e["champion"] == "DA_Taric19"] == [("DA_Taric19", 1, 2, 1)]
    assert [a["type"] for a in acts] == ["sell", "equip"]
    assert lb.equipment(0)["holder"] == {"champion": "DA_Taric19", "star": 1, "location": "board"}


def test_saving_before_the_sale_and_selling_after_restore_gives_the_same_game():
    lb = _coach_alone(F.FullBoardLobby(spec(), 19))
    back = F.FullBoardLobby.restore(json.loads(json.dumps(lb.save())))
    _sell_holder(lb)
    _sell_holder(back)
    assert L.norm_result(back) == L.norm_result(lb)


def _fixture_with(tmp_path, mutate):
    doc = json.loads(F.FIXTURE.read_text(encoding="utf-8"))
    mutate(doc)
    p = F.FIXTURE.parent / f"_tmp_{tmp_path.name}.json"  # beside the fixture: its relative paths stay valid
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


@pytest.mark.parametrize("field, value", [("row", True), ("col", True), ("row", 1.0), ("star", True),
                                          ("count", 1.0), ("items", True)])
def test_fixture_numbers_must_be_json_integers(tmp_path, field, value):
    p = _fixture_with(tmp_path, lambda d: d["seats"][0]["holdings"][0].__setitem__(field, value))
    try:
        with pytest.raises(L.LobbyError, match="JSON integers"):
            F.load_full_board_lobby(p)
    finally:
        p.unlink()


@pytest.mark.parametrize("action", [
    {"type": "move", "index": 1, "hex": [True, 4]},
    {"type": "move", "index": 1, "hex": [2.0, 4]},
    {"type": "move", "index": True, "hex": [2, 4]},
    {"type": "move", "index": 1.0, "hex": [2, 4]},
    {"type": "move", "index": 1, "hex": [2, 4, 1]},
    {"type": "move", "index": 1, "hex": "2,4"},
    {"type": "field", "index": False, "hex": [4, 2]},
    {"type": "bench", "index": True},
    {"type": "sell", "location": "board", "index": True},
    {"type": "sell", "location": "board", "index": 1, "star": 2.0},
    {"type": "buy", "slot": False},
    {"type": "equip", "location": "board", "index": 1.5},
    {"type": True},
    ["move", 1, [2, 4]],
])
def test_malformed_public_actions_are_refused_and_change_nothing(action):
    lb = F.FullBoardLobby(spec(), 19)
    seat = coach_turn(lb)
    if action == {"type": "equip", "location": "board", "index": 1.5}:  # give the coach a loose Belt to equip
        lb = F.FullBoardLobby(spec({"seats": {"0": {"holdings": [
            {**u, "items": 0} if u.get("items") else u for u in json.loads(F.FIXTURE.read_text(
                encoding="utf-8"))["seats"][0]["holdings"]], "items": [BELT]}}}), 19)
        seat = coach_turn(lb)
    before = json.dumps(lb.save(), sort_keys=True)
    with pytest.raises(L.LobbyError, match="malformed action"):
        lb.step(action, seat)
    assert json.dumps(lb.save(), sort_keys=True) == before


def test_integer_equal_actions_still_work_and_log_plain_integers():
    lb = F.FullBoardLobby(spec(), 19)
    seat = coach_turn(lb)
    lb.step({"type": "move", "index": 1, "hex": [2, 4]}, seat)
    a = lb.actions[-1]
    assert a["hex"] == [2, 4] and all(type(x) is int for x in a["hex"]) and type(a["index"]) is int


@pytest.mark.parametrize("bad", [
    lambda f: f["0"][0].__setitem__("row", True),
    lambda f: f["0"][0].__setitem__("col", 4.0),
    lambda f: f["0"][0].__setitem__("star", True),
    lambda f: f["0"][0].pop("items"),
    lambda f: f.pop("7"),
])
def test_full_board_save_restoration_checks_formation_types(bad):
    lb = F.FullBoardLobby(spec(), 19)
    coach_turn(lb)
    saved = json.loads(json.dumps(lb.save()))
    bad(saved[F.SAVE_KEY]["formations"])
    with pytest.raises(L.LobbyError):
        F.FullBoardLobby.restore(saved)


# ---- settlement, cross-check, orientation -----------------------------------------------------------------------

@pytest.fixture(scope="module")
def demo():
    return F.demo(F.DEMO_SEED)


def test_one_round_settles_all_four_fights_through_the_normal_path(demo):
    st = demo["settlement"]
    assert st["stage"] == "4-5" and len(st["fights"]) == 4 and st["ghost"] is None
    assert sorted(s for f in st["fights"] for s in (f["blue"], f["red"])) == list(range(8))
    for f in st["fights"]:
        assert f["outcome"] in F.SETTLED and f["digest"] and len(f["outcomes"]) == 2
        for o in f["outcomes"]:
            assert o["hp_after"] - o["hp_before"] == o["hp_change"]
    assert st["combat"] == {"mode": "full_board", "profile": "flex-v2-board", "guarantee": ["frozen_assumptions"]}
    assert demo["conservation_errors"] == [] and demo["formation_errors"] == []
    assert demo["replay_log_identical"] and demo["restore_identical"]
    obs = demo["next_observation"]
    assert obs["stage"] == "4-6" and obs["phase"] == "planning"


def test_every_fight_matches_the_standalone_resolver(demo, tmp_path):
    assert [c["match"] for c in demo["cross_check"]] == [True] * 4
    again = F.cross_check(demo["settlement"], tmp_path)  # written to disk and read back, as the CLI reads boards
    assert [c["standalone_digest"] for c in again] == [c["standalone_digest"] for c in demo["cross_check"]]
    for k, f in enumerate(demo["settlement"]["fights"]):
        p = subprocess.run([sys.executable, "-m", "tft_set19.full_board", "fight",
                            str(tmp_path / f"4-5_fight{k}_blue.json"), str(tmp_path / f"4-5_fight{k}_red.json"),
                            "--seed", str(f["seed"])], cwd=ROOT, capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
        assert f["digest"] in p.stdout


def test_each_seat_is_written_in_its_own_frame_and_mirrored_once(demo):
    f = next(x for x in demo["settlement"]["fights"] if 0 in (x["blue"], x["red"]))
    sp = spec()
    side = "blue" if f["blue"] == 0 else "red"
    # the lobby passes the coach's own-frame hexes unchanged on either side
    assert sorted((u["row"], u["col"]) for u in f[f"{side}_board"]["units"]) == \
        sorted((u["row"], u["col"]) for u in sp.formations0[0])
    # front rows face each other: both Tarics on their own row 1, col 4 are adjacent once the resolver mirrors red
    assert to_global("blue", 1, 4) == (3, 3) and to_global("red", 1, 4) == (4, 3)
    rec = FB.fight(f["blue_board"], f["red_board"], seed=f["seed"], trace=True)
    first = {e["unit"]: e for e in rec["trace"] if e["kind"] == "target" and e["previous"] is None}
    assert first["blue:DA_Taric19@r1c4"]["target"] == "red:DA_Taric19@r1c4"
    assert first["blue:DA_Taric19@r1c4"]["distance"] == 1


def test_observation_keeps_other_seats_and_the_pool_private():
    lb = F.FullBoardLobby(spec(), 19)
    seat = coach_turn(lb)
    obs = lb.observation(seat)
    legacy = L.Lobby(L.load_lobby(LEGACY), 19)
    legacy.advance()
    assert set(obs) == set(legacy.observation(0)) | {"equipment"}
    text = json.dumps(obs)
    assert "pool" not in text and "seat" not in text
    other_shops = [c for i in range(1, 8) for c in lb.sessions[i].shop if c is not None]
    assert obs["shop"] == [lb._id(c) for c in lb.sessions[0].shop] and other_shops


# ---- determinism and refusal --------------------------------------------------------------------------------------

COACH = [{"type": "move", "index": 0, "hex": [4, 2]}, {"type": "field", "index": 0, "hex": [4, 6]}]


def _finish(lb, acts):
    it = iter(acts)
    while not lb.done:
        seat = lb.advance()
        if seat is None:
            break
        lb.step(next(it, {"type": "hold"}), seat)
    return L.norm_result(lb)


def test_save_and_restore_mid_planning_and_mid_game_are_deterministic():
    sp = spec()
    whole = _finish(F.FullBoardLobby(sp, 23), COACH)
    lb = F.FullBoardLobby(sp, 23)
    coach_turn(lb)
    lb.step(COACH[0], 0)
    mid = F.FullBoardLobby.restore(json.loads(json.dumps(lb.save())))
    assert _finish(mid, COACH[1:]) == whole
    lb2 = F.replay(sp, 23, COACH, stop_after=1)
    later = F.FullBoardLobby.restore(json.loads(json.dumps(lb2.save())))
    assert later.formations == lb2.formations
    assert _finish(later, []) == _finish(lb2, []) == whole
    assert whole["phase"] == "done" and len(whole["rounds"]) == 2


def _run_until_refused(lb):
    while True:
        seat = lb.acting_seat()
        a = lb.policies[seat](lb.observation(seat)) if seat != lb.spec.coach_seat else {"type": "hold"}
        before = json.dumps(lb.save(), sort_keys=True)
        try:
            lb.step(a, seat)
        except F.CombatRefused as exc:
            return exc, before


@pytest.mark.parametrize("patch, reason", [
    ({"seats": {"7": {"holdings": [{"champion": "DA_Karthus19", "star": 1, "count": 1, "location": "board", "row": 4,
                                    "col": 4},
                                   {"champion": "DA_Lux19", "star": 1, "count": 1, "location": "board", "row": 3,
                                    "col": 4}]}}}, "DA_Lux19"),
    ({"item_profile": None}, "equipped item not modelled"),
])
def test_an_unresolved_pairing_refuses_the_whole_round_atomically(patch, reason):
    lb = F.FullBoardLobby(spec(patch), 19)
    exc, before = _run_until_refused(lb)
    assert json.dumps(lb.save(), sort_keys=True) == before  # no HP, gold, streak, placement or formation changed
    assert lb.phase == "planning" and lb.rounds_log[-1].get("settlement") is None
    bad = [f for f in exc.record["fights"] if f.get("reason")]
    assert bad and any(reason in f["reason"] for f in bad) and exc.record["refused"]
    assert reason in str(exc)
    settled = [f for f in exc.record["fights"] if not f.get("reason")]
    assert all(f["outcome"] in F.SETTLED for f in settled)  # the other pairings resolved but were not applied


def test_legacy_lobby_replay_is_unchanged():
    rec = json.loads((ROOT / "examples" / "lobby" / "ahri_lobby_seed19.json").read_text(encoding="utf-8"))
    sp = L.load_lobby(LEGACY, expected_sha256=rec["fixture_sha256"])
    assert L.norm_result(L.replay(sp, rec["seed"], rec["actions"], rec.get("policy_overrides"))) == rec


# ---- positioning and publication ----------------------------------------------------------------------------------

def test_matched_positioning_comparison_on_a_few_seeds():
    r = F.positioning(seeds=F.DEV_SEEDS[:4])
    assert r["n"] == r["matched"] == r["holdings_equal"] == 4
    for name in F.PLACEMENTS:
        assert sum(r["results"][name].values()) == 4


@pytest.mark.skipif(not (F.OUT / "results.json").exists(), reason="full-board lobby example not published")
def test_published_example_reproduces():
    pub = json.loads((F.OUT / "results.json").read_text(encoding="utf-8"))
    fresh = json.loads(json.dumps(F.collect()))
    assert pub == fresh
    assert (F.OUT / "report.md").read_text(encoding="utf-8") == F.render(pub)


def test_public_replay_command():
    p = subprocess.run([sys.executable, "-m", "tft_set19.lobby_full_board", "replay"], cwd=ROOT, capture_output=True,
                       text=True)
    assert p.returncode == 0, p.stderr
    assert p.stdout.count("standalone resolver: same record") == 4 and "Next planning observation" in p.stdout
