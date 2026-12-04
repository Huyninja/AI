import copy
import json
from itertools import product

import pytest

from tft_set19 import four_unit_v2 as v, full_board as fb, kda_three as song, lobby_armor as armor
from tft_set19 import lobby_full_board as lobby
from tft_set19.seat_comparison import builtin, hold


SEED = 804197262
EXAMPLE = lobby.ROOT / "examples" / "lobby_armor"
TERMINAL = lobby.ROOT / "lobbies" / "full_board_dev_4-5_through_stage6.json"


def boards(replace=None):
    blue, red = (v.read_board(EXAMPLE / f"{side}.json") for side in ("blue", "red"))
    if replace:
        for unit in red["units"]:
            if unit["champion"] == replace:
                unit.update(champion="DA_19_Ahri", star=2, slot="ahri-pair")
    return blue, red


def test_real_lobby_floor_refusal_recovers_and_matches_fixed_arms():
    blue, red = boards()
    old = fb.fight(blue, red, seed=SEED)
    assert old["unsupported"]["field"] == "ability.armor_floor"
    result = armor.fight(blue, red, seed=SEED, trace=True)
    assert result["outcome"] == "red"
    meta = result["armor_experiment"]
    assert meta["settlement_agrees"] and meta["representative"] == "inactive/cap_zero"
    assert set(meta["arms"]) == {"inactive/cap_zero", "inactive/below_zero_league"}
    profiles = set()
    for f in armor.FLOORS:
        arm = armor.fight(blue, red, seed=SEED, floor=f, trace=True)
        assert arm["outcome"] == "red"
        assert any(e["kind"] == "armor_floor_cut" and e["rule"] == f for e in arm["trace"])
        assert arm["armor_experiment"]["arms"][f"inactive/{f}"] == meta["arms"][f"inactive/{f}"]
        profiles.add(arm["profile_sha256"])
    assert len(profiles | {result["profile_sha256"], old["profile_sha256"]}) == 4
    assert "trace" not in armor.fight(blue, red, seed=SEED)


@pytest.mark.parametrize("replacement,agree", [("DA_Karthus19", True), ("DA_Annie19", False)])
def test_joint_floor_and_song_compare_every_requested_combination(replacement, agree):
    blue, red = boards(replacement)
    old = fb.fight(blue, red, seed=SEED)
    assert old["unsupported"]["field"] == "tier3.effect"
    assert armor.fight(blue, red, seed=SEED) == old
    r = armor.fight(blue, red, seed=SEED, song="agreement", trace=True)
    meta = r["armor_experiment"]
    grid = list(product(song.AFTER_EIGHT, armor.FLOORS))
    assert set(meta["arms"]) == {f"{s}/{f}" for s, f in grid} and meta["settlement_agrees"] == agree
    for s, f in grid:
        fixed = armor.fight(blue, red, seed=SEED, song=s, floor=f)
        if "armor_experiment" in fixed:
            rule = fixed["armor_experiment"]["arms"][f"{s}/{f}"]
        else:
            # This fixed song finished without an ambiguous armor read.
            rule = armor._summary(fixed)
        target = meta["arms"][f"{s}/{f}"]
        assert (rule["outcome"], rule["surviving_stars"]) == (target["outcome"], target["surviving_stars"])
    if agree:
        assert r["outcome"] == "red" and r["winner"] == "red"
    else:
        assert r["outcome"] == "assumption_dependent" and r["winner"] is r["units"] is r["survivors"] is None
        assert set(r["assumption_check"]["deciding_assumptions"]) == {"xayah.armor_floor", "kda_three.eight_second_mana_cost"}
    assert r["trace"] and meta["representative"] == "refresh/cap_zero"


def test_refusals_and_unaffected_strict_fights_are_preserved():
    red = fb.load("six_front_wall")
    fixture = fb.load("kda_three")
    assert armor.fight(fixture, red, seed=3) == fb.fight(fixture, red, seed=3)
    for unit in fixture["units"]:
        if unit["champion"] == "DA_Taric19":
            unit["star"] = 3
    assert armor.fight(fixture, red, seed=15, song="agreement") == song.fight(fixture, red, seed=15, variant="agreement")
    blue, red = boards()
    # A legal quest activation remains an unrelated construction refusal.
    quest = {"red": ["DA_IonicSpark19"]}
    assert armor.fight(blue, red, seed=SEED, prismatic_quests=quest) == fb.fight(blue, red, seed=SEED, prismatic_quests=quest)
    with pytest.raises(ValueError):
        armor.fight(blue, red, seed=SEED, floor="guess")
    with pytest.raises(lobby.L.LobbyError, match="experimental_xayah_floor"):
        lobby.load_full_board_lobby(TERMINAL, {"experimental_xayah_floor": ["agreement"]})


def test_shared_refusal_and_surviving_star_disagreement():
    blue, red = boards()
    r = fb.fight(blue, red, seed=SEED)
    arms = {(None, f): copy.deepcopy(r) for f in armor.FLOORS}
    refusal = armor._summarize(arms, "agreement", None)
    assert refusal["outcome"] == "unsupported" and refusal["unsupported"] == r["unsupported"]
    for result in arms.values():
        result.update(outcome="blue", winner="blue", unsupported=None,
                      units=[{"unit": "blue:Taric", "star": 1, "alive": True}])
    arms[None, "below_zero_league"]["units"][0]["star"] = 2
    different = armor._summarize(arms, "agreement", None)
    assert different["winner"] is None and different["assumption_check"]["deciding_assumptions"] == ["xayah.armor_floor"]


def test_seeded_lobby_standalone_checkpoint_and_ranks():
    spec = lobby.load_full_board_lobby(TERMINAL, {"experimental_kda_three": "agreement", "experimental_xayah_floor": "agreement"})
    lb = lobby.FullBoardLobby(spec, 984035)
    policy = builtin("seat6_ahri_contest")
    while not lb.done:
        i = lb.acting_seat()
        view = lb.observation(i)
        choices = view["legal_actions"]
        act = (choices[policy(view, choices)] if i == 7 else choices[hold(view, choices)] if i == 0
               else lb.policies[i](view))
        lb.step(act, i)
    records = [f for r in lb.rounds_log for f in r["settlement"].get("fights", []) if f.get("experimental_xayah_floor")]
    assert records and any(f["seed"] == SEED and f["winner"] == "red" for f in records)
    assert all(c["match"] for c in lobby.cross_check({"stage": "real", "fights": records}))
    assert not lb.conservation_errors() and sorted(lb.placement.values()) == list(range(1, 9))
    twin = lobby.FullBoardLobby.restore(json.loads(json.dumps(lb.save())))
    assert twin.spec.xayah_floor == "agreement" and twin.placement == lb.placement
