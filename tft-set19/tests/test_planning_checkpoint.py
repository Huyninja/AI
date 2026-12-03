import json

import pytest

from tft_set19.coach_lab import controller
from tft_set19.lobby import Lobby, LobbyError, load_lobby, replay
from tft_set19.planning_checkpoint import Checkpoint, reach

from .conftest import AHRI, ROOT


CALENDAR = ROOT / "lobbies" / "ahri_lobby_4-5_to_6-1_uncontested.json"
EXAMPLES = ROOT / "starts" / "examples" / "fixtures"
KARTHUS = "DA_Karthus19"


def json_roundtrip(value):
    return json.loads(json.dumps(value))


@pytest.fixture(scope="module")
def reached():
    return reach(load_lobby(CALENDAR), 31, "keep_later", AHRI)


def test_branch_matches_uninterrupted_and_replay_in_both_orders(reached):
    original = Lobby(load_lobby(CALENDAR), 31).run(controller("keep_later", AHRI))
    alternate = controller("keep_free", AHRI)
    first_a, first_b = reached.fork(), reached.fork(alternate)
    second_b, second_a = reached.fork(alternate), reached.fork()
    assert first_a.result() == second_a.result() == original.result()
    assert first_b.result() == second_b.result()
    for result in (first_a, first_b):
        assert replay(original.spec, 31, result.actions).result() == result.result()
        assert not result.conservation_errors()
        assert all(not r["settlement"]["conservation_errors"] for r in result.rounds_log)
    n = reached.prefix_length
    assert first_a.actions[:n] == first_b.actions[:n] == original.actions[:n]
    assert first_a.actions[n]["type"] == "refresh" and first_b.actions[n]["type"] == "hold"
    assert reached.status == "reached" and reached.stop_stage == "5-1" and reached.placement is None
    assert any(a["stage"] == "5-1" for a in first_a.actions[:n])  # scripted actions in rotation
    assert not any(a["stage"] == "5-1" and a["seat"] == 0 for a in first_a.actions[:n])
    # This fixture plays a real odd-survivor round on both sides of the fork.
    for branch in (first_a, first_b):
        fight = next(r["settlement"] for r in branch.rounds_log if r["stage"] == "5-1")
        assert fight["ghost"] == [0, 2]
        ghost = next(f for f in fight["fights"] if f.get("ghost_of") == 2)
        assert [o["seat"] for o in ghost["outcomes"]] == [0]


def test_json_save_restores_twice_and_preserves_pending_plan_and_observation(reached):
    saved = json_roundtrip(reached.save())
    assert saved["lobby"]["fixture"] == "lobbies/ahri_lobby_4-5_to_6-1_uncontested.json"
    expected = reached.fork().result()
    for _ in range(2):
        back = Checkpoint.restore(saved)
        assert back.observation == reached.observation
        assert back.prefix_length == reached.prefix_length
        assert back.opening_plan == "keep_later" and back.opening_target == AHRI
        assert back.fork().result() == expected
    saved["lobby"]["fixture_sha256"] = "0" * 64
    with pytest.raises(LobbyError, match="fixture changed"):
        Checkpoint.restore(saved)


def test_in_memory_branch_rng_cursor_is_private_and_starts_at_identical_position(reached):
    a, b = reached.branch(), reached.branch()
    for sa, sb in zip(a.sessions, b.sessions):
        assert sa.chooser._random is sa._rnd
        assert sa._rnd is not sb._rnd
        assert [sa._rnd() for _ in range(3)] == [sb._rnd() for _ in range(3)]


def test_nonzero_coach_gets_first_action_after_4_7_settlement():
    patch = {"coach_seat": 1, "seats": {"0": {"policy": "seat1_econ_cap"}, "1": {"policy": None}}}
    spec = load_lobby(CALENDAR, patch)
    cp = reach(spec, 31, "keep_later", KARTHUS)
    expected = Lobby(spec, 31)
    policy = controller("keep_later", KARTHUS)
    while expected.advance() == 1 and expected.stage != "5-1":
        expected.step(policy(expected.observation(1)), 1)
    assert cp.observation == expected.observation(1)
    assert cp.branch().actions == expected.actions
    assert cp.observation["legal_actions"]
    assert not any(a["stage"] == "5-1" and a["seat"] == 1 for a in expected.actions)
    assert [r["settlement"]["stage"] for r in expected.rounds_log[:-1]] == ["4-5", "4-6", "4-7"]
    assert cp.fork().result() == expected.run(policy).result()


def test_elimination_keeps_fatal_stage_and_place_and_completes_ordinary_game():
    spec = load_lobby(EXAMPLES / "dev-041.json", {"seats": {"0": {"hp": 1}}})
    cp = reach(spec, 0, "keep_later", AHRI)
    assert (cp.status, cp.observation, cp.stop_stage, cp.placement) == ("eliminated", None, "4-5", 8)
    boundary = cp.branch()
    assert not boundary.done and boundary.stage == "4-6"  # settlement also generated next opening
    assert all(a["stage"] == "4-5" for a in boundary.actions)
    expected = Lobby(spec, 0).run(controller("keep_later", AHRI))
    for restored in (cp, Checkpoint.restore(json_roundtrip(cp.save()))):
        assert restored.prefix_length == len(boundary.actions)
        assert restored.stop_stage == "4-5" and restored.placement == 8
        final = restored.fork(lambda _: pytest.fail("eliminated coach should never act"))
        assert final.stage == "6-1" and final.placement[0] == 8
        assert final.result() == expected.result()


def test_early_winner_returns_finished_with_first_place():
    doomed = {"hp": 1, "holdings": [{"champion": "DA_Lux19", "star": 1, "count": 1, "location": "bench"}]}
    spec = load_lobby(CALENDAR, {"seats": {str(i): doomed for i in range(1, 8)}})
    cp = reach(spec, 19, "keep_later", AHRI)
    assert (cp.status, cp.observation, cp.stop_stage, cp.placement) == ("finished", None, "4-5", 1)
    expected = Lobby(spec, 19).run(controller("keep_later", AHRI))
    assert cp.fork(lambda _: pytest.fail("finished coach should never act")).result() == expected.result()
    assert Checkpoint.restore(json_roundtrip(cp.save())).placement == 1


def test_private_reservation_and_mutated_public_observation_are_isolated(reached):
    original = reached.observation
    changed = reached.observation
    changed["shop"][0] = None
    changed["board"][0]["star"] = 99
    changed["legal_actions"].clear()
    assert original == reached.observation == reached.branch().observation(0)
    saved = reached.save()
    pool, shop = saved["lobby"]["pool"], saved["lobby"]["seats"][1]["shop"]
    old = next(c for c in shop if c is not None)
    new = next(i for i, n in enumerate(pool) if n > 0 and i != old)
    shop[shop.index(old)] = new
    pool[old] += 1
    pool[new] -= 1
    other = Checkpoint.restore(saved)
    assert other.observation == original
    assert other.branch().sessions[1].shop != reached.branch().sessions[1].shop
    assert not other.branch().conservation_errors()


def test_lock_preserves_the_reserved_shop_across_the_next_round(reached):
    locked, free = reached.branch(), reached.branch()
    offers = reached.observation["shop"]
    locked.step({"type": "lock"})
    for lobby in (locked, free):
        while lobby.advance() == 0 and lobby.stage == "5-1":
            lobby.step({"type": "hold"})
        assert lobby.stage == "5-2" and not lobby.observation(0)["shop_locked"]
        assert not lobby.conservation_errors()
    assert locked.observation(0)["shop"] == offers
    assert free.observation(0)["shop"] != offers
    assert any(e["kind"] == "shop_kept_locked" and e["seat"] == 0 and e["shop"] == offers for e in locked.ledger)


def test_paid_level_up_changes_next_generated_shop_but_preserves_current_shop():
    spec = load_lobby(CALENDAR, {"seats": {"0": {"level": 8, "xp": 58, "hp": 100}}})
    cp = reach(spec, 31, "keep_free", AHRI)
    assert (cp.observation["level"], cp.observation["xp"]) == (8, 64)
    raised, base = cp.branch(), cp.branch()
    raised.step({"type": "buy_xp"})
    base.step({"type": "lock"})  # spend the same interleaved turn without drawing; refresh clears it
    raised.advance()
    base.advance()
    assert raised.pool == base.pool and raised.shop_draws == base.shop_draws
    assert raised.observation(0)["shop"] == cp.observation["shop"]
    assert raised.observation(0)["gold"] == cp.observation["gold"] - 4
    for lobby in (raised, base):
        lobby.step({"type": "refresh"})
        lobby.advance()
        assert lobby.shop_draws["0|5-1|refresh"] == 1
        assert not lobby.conservation_errors()
    assert (raised.observation(0)["level"], base.observation(0)["level"]) == (9, 8)
    tiers = [[lb.sessions[0].cp.tier[c] for c in lb.sessions[0].shop] for lb in (raised, base)]
    assert tiers == [[3, 4, 5, 5, 4], [2, 3, 4, 4, 3]]


def test_field_swap_on_full_bench_changes_legal_return_swap_and_conserves_tiers():
    cp = reach(load_lobby(EXAMPLES / "dev-020.json"), 0, "keep_later", KARTHUS)
    lobby = cp.branch()
    while lobby.sessions[0].bench_free:
        obs = lobby.observation(0)
        plain = next(s for s in obs["shop_slots"] if s.get("buyable") and not s["combines_on_buy"])
        lobby.step({"type": "buy", "slot": plain["slot"]})
        lobby.advance()
    obs = lobby.observation(0)
    assert not any(a["type"] == "bench" for a in obs["legal_actions"])
    swap = next(a for a in obs["legal_actions"] if a["type"] == "field" and a["champion"] != KARTHUS
                and a["replaces"] and a["replaces"]["champion"] == KARTHUS)
    lobby.step(swap)
    lobby.advance()
    assert lobby.sessions[0].bench_free == 0
    assert any(a["type"] == "field" and a["champion"] == KARTHUS and a["replaces"]["champion"] == swap["champion"]
               for a in lobby.observation(0)["legal_actions"])
    assert not lobby.conservation_errors()
    stock = lobby.sessions[0].tier_stock
    assert all(s.tier_stock is stock for s in lobby.sessions)
    assert stock == [sum(lobby.pool[c] for c in eligible) for eligible in lobby.sessions[0].eligible]
    assert cp.observation["bench_free"] > 0
