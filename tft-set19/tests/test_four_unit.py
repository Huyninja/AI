"""Flexible-formation combat (flex-v1): movement, blocking, retargeting, tie-breaks, determinism and side
neutrality. Each test names the regression it catches."""

import json
import random

import pytest

from tft_set19 import four_unit as F
from tft_set19.combat.board import hex_distance, to_global
from tft_set19.combat.flex import FlexFight
from tft_set19.combat.sim import CritStream

from .conftest import ROOT

ROSTER = ("DA_Taric19", "DA_19_Ahri", "DA_Karthus19", "DA_Neeko19")


def run(name, swap=False, seed=None):
    fx = F.load_fixture(name)
    b, r = (fx["red"], fx["blue"]) if swap else (fx["blue"], fx["red"])
    return fx, F.fight(b, r, seed=fx["seed"] if seed is None else seed, trace=True)


def test_melee_routes_around_its_blocker_and_retargets_after_a_death():
    """Catches: a melee unit walking through an ally, never reaching its target, or keeping a dead target."""
    fx, res = run("route_and_retarget")
    t = res["trace"]
    first = next(e for e in t if e["kind"] == "move_start" and e["unit"] == "blue:DA_Taric19")
    blocker = to_global("blue", 1, 4)
    assert first["t"] == 0 and tuple(first["origin"]) == to_global("blue", 2, 4)
    assert hex_distance(tuple(first["origin"]), blocker) == 1 and tuple(first["dest"]) != blocker
    taric_attacks = [e for e in t if e["kind"] == "attack" and e["actor"].startswith("blue:Taric")]
    assert taric_attacks and taric_attacks[0]["target"] == "red:Neeko1*"
    death = next(e for e in t if e["kind"] == "death" and e["actor"] == "red:Neeko1*")
    retarget = next(e for e in t if e["kind"] == "target" and e["unit"] == "blue:DA_Taric19" and e["previous"])
    assert retarget["t"] == death["t"] and retarget["target"] == "red:DA_Karthus19"
    assert F.check_trace(t, res, 0.5)["problems"] == []


def test_ranged_unit_attacks_from_its_starting_hex():
    """Catches: a ranged unit that moves although its target is already within range."""
    _, res = run("route_and_retarget")
    t = res["trace"]
    first_attack = next(e for e in t if e["kind"] == "attack" and e["actor"] == "blue:Ahri1*")
    assert not any(e["kind"] == "move_start" and e["unit"] == "blue:DA_19_Ahri" and e["t"] <= first_attack["t"] for e in t)


def test_blocked_unit_waits_without_retrying_and_moves_when_the_path_opens():
    """Catches: a blocked unit that retries at the same instant forever, or ignores a path that opens."""
    _, res = run("blocked_then_open")
    t = res["trace"]
    blocked = [e for e in t if e["kind"] == "blocked" and e["unit"] == "blue:DA_Taric19"]
    first_step = next(e for e in t if e["kind"] == "move_start" and e["unit"] == "blue:DA_Taric19")
    opened = next(e for e in t if e["kind"] == "death" and e["actor"] == "blue:Ahri1*")
    assert blocked[0]["t"] == 0 and first_step["t"] == opened["t"]
    changes = sum(1 for e in t if e["kind"] in ("move", "death") and e["t"] < first_step["t"])
    assert len(blocked) <= changes + 1  # one retry per occupancy change, never more
    assert tuple(first_step["dest"]) == to_global("blue", 3, 1)  # Ahri's old hex
    assert F.check_trace(t, res, 0.5)["problems"] == []


@pytest.mark.parametrize("name", F.MECHANICS)
def test_same_input_and_seed_replay_identically(name):
    """Catches: hidden state (dict order, global RNG) leaking into a fight."""
    assert run(name)[1] == run(name)[1]


def test_published_mechanics_replay_is_current(tmp_path):
    """Catches: a stale examples/four_unit replay."""
    F.write_mechanics(tmp_path)
    for p in tmp_path.iterdir():
        pub = ROOT / "examples" / "four_unit" / p.name
        assert p.read_bytes() == pub.read_bytes(), p.name


def _random_board(rng, name):
    units, hexes = [], set()
    champs = rng.sample(ROSTER, 3) + [rng.choice(ROSTER)]
    for i, c in enumerate(champs):
        while True:
            h = (rng.randint(1, 4), rng.randint(1, 7))
            if h not in hexes:
                break
        hexes.add(h)
        units.append({"champion": c, "star": 1, "row": h[0], "col": h[1], "slot": f"{c}#{i}"})
    if sum(u["champion"] in ("DA_19_Ahri", "DA_Neeko19") for u in units) >= 3:  # K/DA 3 star levels
        units = [u for u in units if u["champion"] != "DA_Neeko19"] or units[:1]
    return {"name": name, "units": units}


def test_random_formations_never_overlap_attack_out_of_range_or_loop():
    """Catches: two movers taking the same hex, a stale reservation, an attack from too far, or a zero-time
    loop, across 120 random formations and seeds (including duplicates and contested hexes)."""
    rng = random.Random(4)
    outcomes = {}
    for k in range(120):
        b, r = _random_board(rng, "b"), _random_board(rng, "r")
        res = F.fight(b, r, seed=k, trace=True)
        chk = F.check_trace(res["trace"], res, 0.5)
        assert chk["problems"] == [], (k, chk["problems"])
        assert chk["max_events_at_one_instant"] < 200
        outcomes[res["end_reason"]] = outcomes.get(res["end_reason"], 0) + 1
    assert outcomes.get("elimination", 0) >= 100


def test_mirrored_self_match_is_side_neutral_in_expectation():
    """Catches: a fixed blue-first order deciding simultaneous events (the legacy direct engine's side bias).
    The same board on both sides, 64 seeds: neither side may win more than 75%."""
    fx = F.load_fixture("route_and_retarget")
    wins = {"blue": 0, "red": 0, None: 0}
    for seed in range(64):
        wins[F.fight(fx["blue"], fx["blue"], seed=seed)["winner"]] += 1
    assert max(wins["blue"], wins["red"]) <= 48, wins


def test_initiative_stream_is_independent_of_crit_streams():
    """Catches: initiative draws consuming or reseeding crit rolls. Each unit's crit stream is the legacy
    one (keyed by seed, trial, side and starting hex), whatever the initiative draws."""
    fx = F.load_fixture("route_and_retarget")
    rec, units, rules, flex = F._engine("flex-v1")
    fight = FlexFight(F.board(fx["blue"]), F.board(fx["red"]), units, rules, flex=flex, seed=11)
    for f in fight.fighters:
        team, slot = f.uid.split(":")
        p = next(u for u in fx[team]["units"] if u.get("slot", u["champion"]) == slot)
        ref = CritStream(f"tft-set19-combat|11|0|{team}|{p['row']}|{p['col']}", rules.crit_chance)
        assert [f.crit.next_crit() for _ in range(20)] == [ref.next_crit() for _ in range(20)]
    other = FlexFight(F.board(fx["blue"]), F.board(fx["red"]), units, rules, flex=flex, seed=12)
    assert fight.rank != other.rank or fight.initiative.random() != other.initiative.random()


def test_unsupported_active_traits_and_unknown_units_are_refused_by_name():
    """Catches: a board running with a trait whose effect is not implemented."""
    kda = {"name": "kda", "units": [{"champion": "DA_19_Ahri", "star": 2, "row": 4, "col": 1},
                                    {"champion": "DA_Neeko19", "star": 1, "row": 4, "col": 2}]}
    other = {"name": "o", "units": [{"champion": "DA_Taric19", "star": 1, "row": 1, "col": 4}]}
    with pytest.raises(Exception, match="K/DA"):
        F.fight(kda, other, seed=0)
    with pytest.raises(F.BoardError, match="DA_Syndra19"):
        F.board({"name": "s", "units": [{"champion": "DA_Syndra19", "star": 1, "row": 4, "col": 1}]})


def test_legacy_engine_and_profile_files_are_untouched():
    """Catches: flex logic leaking into the fingerprinted legacy engine (2v2 tournament, lobby, v3 data)."""
    from tft_set19 import coach_collect_v3 as C
    m = json.loads((ROOT / "coach_data_v3" / "train" / "manifest.json").read_text(encoding="utf-8"))
    assert m["sources"] == C.source_hashes()
