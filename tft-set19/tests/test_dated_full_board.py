import copy
import json

import pytest

from tft_set19 import balance, four_unit_v2 as v, full_board as fb, kda_three, lobby_armor
from tft_set19 import lobby_balance as dated, lobby_full_board as full, seat_sweep
from tft_set19.arena import run_arena
from tft_set19.rollouts import run_episode
from tft_set19.seat_comparison import hold
from tft_set19.scouting import ScoutingEnv


AHRI = "DA_19_Ahri"
FIXTURE = full.ROOT / "lobbies" / "full_board_dev_4-5_through_stage6.json"


def test_profile_and_override_reproduce_from_canonical_balance_record():
    units, profile = dated.expected_files()
    assert json.loads((full.ROOT / dated.OVERLAY).read_text(encoding="utf-8")) == units
    assert json.loads(v.PROFILES_PATH.read_text(encoding="utf-8"))["profiles"][dated.DATED_PROFILE] == profile
    assert units["balance_identity"] == balance.identity(dated.DECEMBER)
    assert set(units["units"]) == {AHRI}
    _, launch_units, launch_rules, launch_flex = v.fight_inputs(dated.BASE_PROFILE)
    _, current_units, current_rules, current_flex = v.fight_inputs(dated.DATED_PROFILE)
    assert balance.apply(launch_units, dated.DECEMBER) == current_units
    assert current_rules == launch_rules and current_flex == launch_flex
    assert launch_units[AHRI].ability_params["foxfire_damage"] == [28, 42, 400]
    assert current_units[AHRI].ability_params["foxfire_damage"] == [27, 40, 400]
    # The launch board profile is the same immutable profile used in the published 512-seed sweep.
    m = json.loads((full.ROOT / "examples/seat_sweep/fast8_vs_ahri_512.json").read_text())
    assert m["inputs"]["profile_sha256"] == v.profile(dated.BASE_PROFILE)["sha256"]


@pytest.mark.parametrize("star,expected", [(1, (28, 27)), (2, (42, 40))])
def test_real_full_board_trace_changes_the_foxfire_raw_damage(star, expected):
    blue = {"name": "Ahri", "level": 2, "units": [{"champion": AHRI, "star": star, "row": 4, "col": 4},
                                                  {"champion": "DA_Taric19", "star": 2, "row": 1, "col": 4}]}
    red = fb.load("six_front_wall")
    first = []
    for profile in dated.BOARD_PROFILES:
        rr = fb.fight(blue, red, seed=19, trace=True, profile_name=profile)
        event = next(e for e in rr["trace"] if e["kind"] == "ability" and e["actor"].startswith("blue:Ahri"))
        first.append((event["t"], event["per_hit"]))
    assert first[0][0] == first[1][0] and (first[0][1], first[1][1]) == expected


def test_no_ahri_fight_has_identical_trace_and_outcome_on_both_profiles():
    b, r = [v.read_board(full.ROOT / "examples/lobby_armor" / f"{s}.json") for s in ("blue", "red")]
    records = [lobby_armor.fight(b, r, seed=804197262, profile_name=p, trace=True) for p in dated.BOARD_PROFILES]
    before, after = records
    assert before["outcome"] == after["outcome"] == "red"
    assert before["trace"] == after["trace"] and before["units"] == after["units"]
    assert before["profile_sha256"] != after["profile_sha256"]
    assert set(before["armor_experiment"]["arms"]) == set(after["armor_experiment"]["arms"])
    red_song = copy.deepcopy(r)
    u = next(x for x in red_song["units"] if x["champion"] == "DA_Karthus19")
    u.update(champion=AHRI, star=2, slot="Ahri")
    joint = lobby_armor.fight(b, red_song, seed=804197262, song="agreement", profile_name=dated.DATED_PROFILE)
    assert joint["profile"] == dated.DATED_PROFILE and len(joint["armor_experiment"]["arms"]) == 6
    assert kda_three.fight(fb.load("kda_three"), fb.load("six_front_wall"), seed=3, variant="refresh",
                           profile_name=dated.DATED_PROFILE)["experiment"]["base_profile_sha256"] == v.profile(dated.DATED_PROFILE)["sha256"]


def test_balance_identity_reaches_arena_rollouts_save_replay_and_cache():
    old = full.load_full_board_lobby(FIXTURE)
    new = full.load_full_board_lobby(FIXTURE, {"balance": dated.DECEMBER})
    original = full.load_full_board_lobby(FIXTURE, {"balance": dated.LAUNCH})
    assert old.combat_profile == original.combat_profile == dated.BASE_PROFILE
    identity = balance.identity(dated.DECEMBER)
    for data in (run_arena(new, 970000, {0: hold}, stop_before="4-6"),
                 run_episode(new, 970000, hold, stop_before="4-6"),
                 seat_sweep.inputs(new, "hold", "hold", None)):
        assert all(data[k] == val for k, val in identity.items())
    game = full.FullBoardLobby(new, 970000)
    while game.stage == "4-5":
        i = game.acting_seat()
        game.step({"type": "hold"} if i == 0 else game.policies[i](game.observation(i)), i)
    settled = game.rounds_log[0]["settlement"]
    assert all(f["balance_sha256"] == identity["balance_sha256"] for f in settled["fights"])
    assert all(r["match"] for r in full.cross_check(settled))
    twin = full.FullBoardLobby.restore(json.loads(json.dumps(game.save())))
    assert twin.spec.combat_profile == dated.DATED_PROFILE and full.L.norm_result(twin) == full.L.norm_result(game)
    assert "balance" not in run_arena(old, 19, {0: hold}, stop_before="4-6")
    assert seat_sweep.digest(seat_sweep.inputs(new, "hold", "hold", None)) != seat_sweep.digest(seat_sweep.inputs(old, "hold", "hold", None))
    with pytest.raises(full.L.LobbyError, match="balance"):
        full.load_full_board_lobby(FIXTURE, {"balance": "unpublished"})


def test_dated_saves_detect_changed_profile_and_preserve_previous_launch_format(monkeypatch):
    spec = full.load_full_board_lobby(FIXTURE, {"balance": dated.DECEMBER})
    game = full.FullBoardLobby(spec, 970000)
    original = game.save()
    assert original[full.SAVE_KEY]["dated_profile_sha256"] == v.profile(dated.DATED_PROFILE)["sha256"]
    damaged = copy.deepcopy(original)
    damaged[full.SAVE_KEY]["dated_profile_sha256"] = "stale"
    with pytest.raises(full.L.LobbyError, match="saved lobby"):
        full.FullBoardLobby.restore(damaged)
    legacy = copy.deepcopy(original)
    del legacy[full.SAVE_KEY]["dated_profile_sha256"]
    assert full.FullBoardLobby.restore(legacy).dated_profile_sha256 == game.dated_profile_sha256
    scout = ScoutingEnv(spec, 970000, observe_fights=True)
    prior = scout.save()
    assert ScoutingEnv.restore(prior).observation() == scout.observation()
    prior["dated_profile_sha256"] = "stale"
    with pytest.raises(full.L.LobbyError, match="scouting save"):
        ScoutingEnv.restore(prior)
    launch = full.FullBoardLobby(full.load_full_board_lobby(FIXTURE), 19)
    assert "dated_profile_sha256" not in launch.save()[full.SAVE_KEY]
    actual = v.profile
    monkeypatch.setattr(v, "profile", lambda name: {**actual(name), "sha256": "different"})
    with pytest.raises(full.L.LobbyError, match="changed during"):
        game.plan_fights()
    assert game.save() == original
