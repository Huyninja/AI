import copy
import json

import pytest

from tft_set19 import full_board as fb
from tft_set19 import kda_three as song
from tft_set19 import lobby_full_board as lobby
from tft_set19.arena import run_arena
from tft_set19.opponent_policies import make_policy
from tft_set19.seat_comparison import hold


def boards():
    blue = fb.load("kda_three")
    next(u for u in blue["units"] if u["champion"] == "DA_Taric19")["star"] = 3
    return blue, fb.load("six_front_wall")


def test_song_changes_only_members_and_changes_real_cast_readiness():
    blue, red = boards()
    runs = {v: song.fight(blue, red, seed=3, variant=v, trace=True) for v in song.AFTER_EIGHT}
    for mode, run in runs.items():
        first, second = [e for e in run["trace"] if e["kind"] == "kda_song"]
        assert first["t"] == 0 and second["t"] == 8
        assert first["costs"] == {"blue:DA_19_Ahri": 27, "blue:DA_Neeko19": 36}
        assert second["costs"]["blue:DA_19_Ahri"] == pytest.approx(30 * song.AFTER_EIGHT[mode])
        assert set(second["costs"]) <= set(first["costs"])
        assert run["guarantee"] == "experimental_kda_three" and len(run["experiment"]["source_sha256"]) == 64
    def ahri_times(mode):
        return [e["t"] for e in runs[mode]["trace"] if e["kind"] == "cast_start" and e["actor"].startswith("blue:Ahri")]
    assert ahri_times("refresh")[:3] == [3.75, 8.75, 13.75]
    assert ahri_times("additive")[:3] == [3.75, 8.75, 12.5]
    assert len({r["profile_sha256"] for r in runs.values()}) == 3
    assert fb.fight(blue, red, seed=3)["unsupported"]["field"] == "tier3.effect"


def test_combat_stars_can_change_lobby_damage_even_when_the_winner_agrees():
    blue, red = boards()
    rec = song.fight(blue, red, seed=15, variant="agreement", trace=True)
    assert rec["winner"] is None and rec["survivors"] is None and rec["units"] is None
    assert rec["outcome"] == "assumption_dependent" and not rec["experiment"]["settlement_agrees"]
    arms = rec["experiment"]["arms"]
    assert {v["outcome"] for v in arms.values()} == {"red"}
    assert arms["refresh"]["surviving_stars"]["red"] != arms["additive"]["surviving_stars"]["red"]
    accepted = song.fight(fb.load("kda_three"), red, seed=19, variant="agreement")
    assert accepted["experiment"]["settlement_agrees"] and accepted["winner"] == "red"
    assert "trace" not in accepted


def test_disabled_lower_and_higher_tiers_and_quests_remain_identical():
    blue, red = boards()
    duplicate = copy.deepcopy(blue)
    next(u for u in duplicate["units"] if u["champion"] == "DA_Neeko19").update(champion="DA_19_Ahri", slot="copy")
    higher = copy.deepcopy(blue)
    next(u for u in higher["units"] if u["champion"] == "DA_Neeko19")["star"] = 3
    for b, q, expected in [(duplicate, None, None), (higher, None, "tier5.effect"),
                           (blue, {"blue": [song.TRAIT]}, "prismatic.tier")]:
        original = fb.fight(b, red, seed=3, trace=True, prismatic_quests=q)
        assert (original["unsupported"] or {}).get("field") == expected
        for variant in ("refresh", "agreement"):
            assert song.fight(b, red, seed=3, variant=variant, trace=True, prismatic_quests=q) == original


def test_policy_replay_clears_the_measured_single_trait_refusal_only_when_opted_in():
    active = make_policy("seat6_ahri_contest")
    policies = {0: hold, 5: lambda view, actions: actions.index(active(view))}
    baseline = run_arena(lobby.load_full_board_lobby(lobby.CALENDAR_FIXTURE), 983007, policies, stop_before="5-1")
    assert baseline["stop"] == "unsupported" and "tier3.effect" in str(baseline["refusal"])
    patch = {"experimental_kda_three": "refresh"}
    spec = lobby.load_full_board_lobby(lobby.CALENDAR_FIXTURE, patch)
    run = run_arena(spec, 983007, policies, stop_before="5-1")
    assert run["stop"] == "planning_checkpoint" and run["patch_sha256"] != baseline["patch_sha256"]
    lb = lobby.FullBoardLobby(spec, 983007)
    while not lb.done and lb.stage != "5-1":
        seat = lb.acting_seat()
        obs = lb.observation(seat)
        action = {"type": "hold"} if seat == 0 else active(obs) if seat == 5 else lb.policies[seat](obs)
        lb.step(action, seat)
    fights = [f for r in lb.rounds_log if r.get("settlement") and r["type"] == "pvp"
              for f in r["settlement"]["fights"] if f.get("experimental_kda_three")]
    assert fights and all(f["guarantee"] == "experimental_kda_three" for f in fights)
    assert all(c["match"] for c in lobby.cross_check({"stage": "test", "fights": fights}))
    restored = lobby.FullBoardLobby.restore(json.loads(json.dumps(lb.save())))
    assert restored.spec.kda_three == "refresh" and restored.formations == lb.formations
    assert not lb.conservation_errors()


def test_cli_and_invalid_experiment_inputs(tmp_path, capsys):
    blue, red = boards()
    a, b = tmp_path / "blue.json", tmp_path / "red.json"
    a.write_text(json.dumps(blue))
    b.write_text(json.dumps(red))
    assert song.main([str(a), str(b), "--seed", "15", "--variant", "agreement"]) == 0
    assert json.loads(capsys.readouterr().out)["outcome"] == "assumption_dependent"
    with pytest.raises(ValueError, match="experiments require"):
        song.fight(blue, red, seed=3, variant="typo")
    with pytest.raises(lobby.L.LobbyError):
        lobby.load_full_board_lobby(lobby.FIXTURE, {"experimental_kda_three": []})
