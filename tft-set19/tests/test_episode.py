"""Headless two-round episode: 4-5 planning through 4-6 settlement, stopping at entry to 4-7."""

import json

import pytest

from tft_set19 import episode as E
from tft_set19.cli import main
from tft_set19.combat.board import load_board
from tft_set19.combat.data import load_rules, load_units
from tft_set19.combat.sim import FightResult, run_fight
from tft_set19.episode import POLICIES, Episode, EpisodeError, load_episode, play, replay, run_policy

from .conftest import ROOT

MAIN = ROOT / "episodes" / "ahri_pair_vs_taric3_4-5_to_4-6.json"
CONTROL = ROOT / "episodes" / "ahri_pair_control_vs_neeko2_4-5_to_4-6.json"
AHRI, TARIC = "DA_19_Ahri", "DA_Taric19"
SHOP_WITH_AHRI = {"scenario_patch": {"current_shop": {"offers": [AHRI, "DA_Elise19", "DA_Camille19", "DA_Amumu19",
                                                                  "DA_Braum19"]}}}


def run(policy, *, path=MAIN, variant="base", seed=19, episode=0, patch=None, **kw):
    return play(Episode(load_episode(path, variant, patch), seed, episode), POLICIES[policy], **kw)


def test_observation_and_legal_actions_one_at_a_time():
    ep = Episode(load_episode(MAIN), 19, 0)
    obs = ep.observation()
    assert (obs["stage"], obs["gold"], obs["level"], obs["xp"], obs["hp"]) == ("4-5", 30, 8, 10, 40)
    assert obs["streak"] == {"type": "loss", "length": 2}
    assert [u["champion"] for u in obs["board"]] == [AHRI, TARIC] and obs["bench"][0]["champion"] == AHRI
    assert obs["owned_copies"] == {AHRI: 2, TARIC: 1}
    assert (obs["refresh_cost"], obs["xp_purchase_cost"], obs["xp_purchase_amount"]) == (2, 4, 4)
    assert AHRI not in obs["shop"]
    assert [(u["champion"], u["row"], u["col"]) for u in obs["fielded_board"]] == [(AHRI, 1, 3), (TARIC, 1, 4)]
    assert ep.snapshot()["copies"][AHRI] == {"bag": 10, "mine": 2, "held_by_opponents": 0,
                                          "reserved_in_my_shop": 0, "in_pool": 8}
    types = [a["type"] for a in obs["legal_actions"]]
    assert types[:2] == ["hold", "refresh"] and "buy_xp" in types and "lock" in types
    assert any(a["type"] == "buy" for a in obs["legal_actions"])  # bench has 1 free slot
    with pytest.raises(EpisodeError):
        ep.step({"type": "buy", "slot": 7})
    ep.step({"type": "refresh"})
    assert ep.snapshot()["gold"] == 28 and len(ep.actions) == 1 and ep.ledger[-1]["kind"] == "refresh"


def test_hand_checked_ledger_hold_episode_0():
    """Hold, seed 19, episode 0.
    4-5: lose to Taric 3* -> 7 stage damage + 3 for one surviving 3-star = 10 HP (40 -> 30); streak loss 2 -> 3.
         gold 30: interest floor(30/10) = 3, base 5, loss-streak-3 gold 1 -> 39. XP 10 + 2 = 12.
    4-6: beat Karthus 2*: win gold 1 -> 40; interest 4; base 5; streak loss 3 -> win 1 pays 0 -> 49. XP 14."""
    ep = run("hold")
    led = ep.round_ledgers()
    assert led[0] == {"stage": "4-5", "opening_gold": 30, "closing_gold": 39, "balanced": True,
                      "entries": [("interest", 3), ("passive_income", 5), ("streak_gold", 1)]}
    assert led[1] == {"stage": "4-6", "opening_gold": 39, "closing_gold": 49, "balanced": True,
                      "entries": [("pvp_win_gold", 1), ("interest", 4), ("passive_income", 5)]}
    s45, s46 = ep.settlements["4-5"], ep.settlements["4-6"]
    assert (s45["result"], s45["hp_before"], s45["hp_change"], s45["hp_after"]) == ("loss", 40, -10, 30)
    assert s45["damage_parts"] == [{"stage_damage": 7}, {"unit": "red:Taric3*", "damage": 3}]
    assert s45["streak_after"] == {"type": "loss", "length": 3} and s46["streak_after"] == {"type": "win", "length": 1}
    assert s45["level_xp_after"] == [8, 12] and s46["level_xp_after"] == [8, 14]
    assert (ep.phase, ep.stage, ep.snapshot()["gold"], ep.hp) == ("done", "4-7", 49, 30)
    assert set(s45["rules_used"].values()) == {"assumption"} and s45["fixture_overrides"] == {}


def test_hand_checked_ledger_roll_episode_1_hits_and_changes_the_winner():
    """Roll, seed 19, episode 1: three refreshes (-6) find Ahri; buy (-4) -> 20; Ahri 2* beats Taric 3*: +1 -> 21;
    interest 2, base 5, win streak 1 pays 0 -> 28. 4-6: +1 -> 29, interest 2, base 5, win streak 2 pays 1 -> 37."""
    hold, roll = run("hold", episode=1), run("roll", episode=1)
    assert [a["type"] for a in roll.actions] == ["refresh"] * 3 + ["buy", "hold", "continue", "hold", "continue"]
    assert hold.settlements["4-5"]["result"] == "loss" and roll.settlements["4-5"]["result"] == "win"
    assert roll.settlements["4-5"]["combat"]["board"] == "DA_19_Ahri 2* @r1c3, DA_Taric19 1* @r1c4"
    assert hold.settlements["4-5"]["combat"]["combat_trial"] == roll.settlements["4-5"]["combat"]["combat_trial"] == 10
    led = roll.round_ledgers()
    assert led[0]["entries"] == [("refresh", -2)] * 3 + [("buy", -4), ("pvp_win_gold", 1), ("interest", 2),
                                                         ("passive_income", 5)]
    assert (led[0]["closing_gold"], led[1]["closing_gold"], roll.hp) == (28, 37, 40)
    assert led[1]["entries"] == [("pvp_win_gold", 1), ("interest", 2), ("passive_income", 5), ("streak_gold", 1)]
    u = load_units()
    live = load_rules().with_timing_profile("live")
    blue2 = load_board(ROOT / "boards" / "blue_taric1_ahri2_front.json")
    assert run_fight(blue2, load_board(ROOT / "boards" / "red_taric3.json"), u, live, seed=19, trial=10).winner == "blue"


def test_settlement_is_idempotent_and_survives_save_restore():
    ep = Episode(load_episode(MAIN), 19, 0)
    first = ep.settle()
    state = ep.snapshot()
    n = len(ep.ledger)
    assert ep.settle("4-5") is first and ep.snapshot() == state and len(ep.ledger) == n
    back = Episode.restore(json.loads(json.dumps(ep.save())))
    assert back.settle("4-5") == first and back.snapshot() == state and len(back.ledger) == n
    with pytest.raises(EpisodeError):
        ep.settle("4-7")


def test_save_restore_mid_planning_and_replay_equal_the_uninterrupted_run():
    full = run("roll", episode=1)
    ep = Episode(load_episode(MAIN), 19, 1)
    for a in full.actions[:2]:
        ep.step(a)
    saved = json.loads(json.dumps(ep.save()))
    back = Episode.restore(saved)
    for a in full.actions[2:]:
        back.step(a)
    assert back.result() == full.result()
    again = replay(load_episode(MAIN), 19, 1, full.actions)
    assert again.result() == full.result()
    bad = dict(saved, fixture_sha256="0" * 64)
    with pytest.raises(EpisodeError):
        Episode.restore(bad)


def test_cli_run_save_restore_and_replay(tmp_path, capsys):
    out_full, save, out_rest = tmp_path / "full.json", tmp_path / "save.json", tmp_path / "rest.json"
    assert main(["episode", str(MAIN), "--policy", "roll", "--episode", "1", "--json", str(out_full)]) == 0
    assert main(["episode", str(MAIN), "--policy", "roll", "--episode", "1", "--stop-after", "2", "--save", str(save)]) == 0
    assert main(["episode", "--restore", str(save), "--policy", "roll", "--json", str(out_rest)]) == 0
    a, b = json.loads(out_full.read_text(encoding="utf-8")), json.loads(out_rest.read_text(encoding="utf-8"))
    assert a == b
    out_replay = tmp_path / "replay.json"
    assert main(["episode", str(MAIN), "--episode", "1", "--actions", str(out_full), "--json", str(out_replay)]) == 0
    assert json.loads(out_replay.read_text(encoding="utf-8")) == a
    out = capsys.readouterr().out
    assert "4-5: 30 -2 refresh -2 refresh -2 refresh -4 buy +1 pvp_win_gold +2 interest +5 passive_income = 28 (balanced)" in out
    assert "4-6: 28 +1 pvp_win_gold +2 interest +5 passive_income +1 streak_gold = 37 (balanced)" in out


def test_locked_shop_is_kept_once_and_a_refresh_clears_the_lock():
    ep = Episode(load_episode(MAIN), 19, 0)
    shop = ep.snapshot()["shop"]
    ep.step({"type": "lock"})
    assert {"type": "unlock"} in ep.legal_actions()
    ep.step({"type": "hold"})
    assert ep.legal_actions() == [{"type": "continue"}] and ep.snapshot()["shop"] == shop
    ep.step({"type": "continue"})
    rec = ep.settlements["4-5"]
    assert rec["shop_transition"]["behavior"].startswith("kept") and ep.snapshot()["shop"] == shop
    assert not ep.snapshot()["shop_locked"] and "free_shops" in ep.snapshot()
    ep.step({"type": "lock"})
    ep.step({"type": "refresh"})
    assert not ep.snapshot()["shop_locked"] and ep.ledger[-1]["cleared_lock"] is True


def test_sold_out_pool_never_offers_the_target():
    ep = run("roll", variant="ahri_sold_out")
    assert ep.snapshot()["copies"][AHRI] == {"bag": 10, "mine": 2, "held_by_opponents": 8, "reserved_in_my_shop": 0,
                                             "in_pool": 0}
    assert ep.snapshot()["paid_refreshes"] == 10 and ep.snapshot()["target_sightings"] == 0
    assert ep.shop.conservation_errors() == []


def test_unaffordable_sighting_is_visible_but_not_buyable():
    ep = Episode(load_episode(MAIN, patch={**SHOP_WITH_AHRI, "scenario_patch": {**SHOP_WITH_AHRI["scenario_patch"],
                                                                                  "player": {"gold": 3}}}), 19, 0)
    obs = ep.observation()
    slot = obs["shop_slots"][0]
    assert slot["champion"] == AHRI and not slot["affordable"] and slot["fits"] and not slot["buyable"]
    assert not any(a["type"] == "buy" and a["champion"] == AHRI for a in obs["legal_actions"])
    assert ep.snapshot()["unbuyable_target_sightings"] == 1 and {"type": "refresh"} in obs["legal_actions"]
    assert ep._sightings()[0]["why_not"] == "unaffordable"
    with pytest.raises(EpisodeError):
        ep.step({"type": "buy", "slot": 0})


def test_instant_combine_at_full_bench():
    patch = {"scenario_patch": {**SHOP_WITH_AHRI["scenario_patch"], "player": {"bench_free_slots": 0}}}
    ep = Episode(load_episode(MAIN, patch=patch), 19, 0)
    obs = ep.observation()
    assert obs["bench_free"] == 0 and obs["shop_slots"][0]["combines_on_buy"]
    legal = obs["legal_actions"]
    assert {"type": "buy", "slot": 0, "champion": AHRI} in legal
    assert not any(a["type"] == "buy" and a["slot"] == 1 for a in legal)  # Elise would need a bench slot
    ep.step({"type": "buy", "slot": 0})
    snap = ep.snapshot()
    assert [(u["champion"], u["star"]) for u in snap["board"]] == [(AHRI, 2), (TARIC, 1)]
    assert snap["bench"] == [] and snap["bench_free"] == 1 and snap["gold"] == 26
    assert ep.fielded_board().describe() == "DA_19_Ahri 2* @r1c3, DA_Taric19 1* @r1c4"


def test_public_view_hides_fixture_knowledge_until_a_visible_event():
    base = Episode(load_episode(MAIN), seed=19, episode=1)
    sold_out = Episode(load_episode(MAIN, "ahri_sold_out"), seed=2026)
    other_opponent = Episode(load_episode(CONTROL, patch={"episode": {"tracked": [AHRI]}}))
    assert base.copies()[AHRI]["in_pool"] == 8 and sold_out.copies()[AHRI]["in_pool"] == 0
    assert base.spec.rounds[0].opponent != other_opponent.spec.rounds[0].opponent
    assert base.observation() == sold_out.observation() == other_opponent.observation()
    for action in ({"type": "lock"}, {"type": "buy_xp"}):
        assert base.step(action) == sold_out.step(action) == other_opponent.step(action)
    assert Episode.restore(sold_out.save()).observation() == base.observation()
    public = base.observation()
    public["board"][0]["star"] = 3
    public["legal_actions"].clear()
    assert base.observation() == sold_out.observation()


def test_policy_sees_only_player_state_at_every_decision():
    ep = Episode(load_episode(MAIN), seed=19, episode=1)
    forbidden = {"copies", "held_by_opponents", "in_pool", "next_opponent", "seed", "target_sightings",
                 "unbuyable_target_sightings", "combat_trial", "tracked", "variant", "knowledge_note"}
    stages = []

    def check_view(value):
        if isinstance(value, dict):
            assert forbidden.isdisjoint(value)
            for child in value.values():
                check_view(child)
        elif isinstance(value, list):
            for child in value:
                check_view(child)

    def choose(obs):
        check_view(obs)
        stages.append((obs["stage"], obs["phase"]))
        if obs["phase"] == "combat_settled":
            assert all(not offer.get("buyable") for offer in obs["shop_slots"])
            return obs["legal_actions"][0]
        return {"type": "hold"}

    assert run_policy(ep, choose, max_steps=4) is ep
    assert stages == [("4-5", "planning"), ("4-5", "combat_settled"), ("4-6", "planning"), ("4-6", "combat_settled")]
    check_view(ep.observation())
    assert ep.observation()["legal_actions"] == []


def test_stale_labelled_purchase_leaves_the_episode_untouched():
    ep = Episode(load_episode(MAIN))
    stale = next(a for a in ep.legal_actions() if a["type"] == "buy")
    fresh = ep.step({"type": "refresh"})
    assert stale["champion"] != fresh["shop"][stale["slot"]]
    saved = ep.save()
    for invalid in (stale, {"type": "buy", "slot": True}, {"type": "buy", "slot": 1.0}):
        with pytest.raises(EpisodeError):
            ep.step(invalid)
        assert ep.save() == saved
    assert ep.observation() == fresh


def test_elimination_before_the_cutoff():
    ep = run("hold", patch={"episode": {"hp": 5}})
    rec = ep.settlements["4-5"]
    assert (ep.phase, ep.stage, ep.hp) == ("eliminated", "4-5", -5) and rec["eliminated"]
    assert [e["kind"] for e in ep.ledger] == ["combat_result", "eliminated"]
    assert "4-6" not in ep.settlements and ep.legal_actions() == []
    with pytest.raises(EpisodeError):
        ep.step({"type": "hold"})


def test_draw_counts_as_a_loss_by_labelled_assumption(monkeypatch):
    def draw(*a, **k):
        return FightResult(winner=None, end_reason="timeout", duration=30.0, survivors=[], trace=None,
                           units=[{"unit": "red:Taric3*", "alive": True, "star": 3}])
    monkeypatch.setattr(E, "run_fight", draw)
    ep = Episode(load_episode(MAIN), 19, 0)
    rec = ep.settle()
    assert (rec["result"], rec["counted_as"], rec["hp_change"]) == ("draw", "loss", -10)
    assert rec["rules_used"]["draw_counts_as"] == "assumption"


def test_fixture_override_is_labelled():
    ep = run("hold", patch={"episode": {"rule_overrides": {"passive_income": 4}}})
    rec = ep.settlements["4-5"]
    assert rec["rules_used"]["passive_income"] == "fixture_override" and rec["fixture_overrides"] == {"passive_income": 4}
    assert ep.round_ledgers()[0]["closing_gold"] == 38


def test_fixture_consistency_is_checked():
    with pytest.raises(EpisodeError, match="opponents_held"):
        load_episode(MAIN, patch={"scenario_patch": {"lobby": {"opponents_held": {"DA_Taric19": 8}}}})
    with pytest.raises(EpisodeError, match="unknown variant"):
        load_episode(MAIN, "nope")


def test_paired_policies_share_streams_and_the_control_keeps_gold():
    for k in range(5):
        h, r = run("hold", path=CONTROL, episode=k), run("roll", path=CONTROL, episode=k)
        assert [s["result"] for s in h.settlements.values()] == ["win", "win"] == [s["result"] for s in r.settlements.values()]
        assert r.snapshot()["gold"] < h.snapshot()["gold"] and h.hp == r.hp == 40
    from tft_set19.episode_cli import compare_policies
    res = compare_policies(str(MAIN), "base", episodes=60, seed=19)
    m = res["metrics"]
    assert m["win_4_5"]["hold"] == 0 and m["win_4_5"]["roll"] > 0 and m["gold"]["roll_minus_hold"][0] < 0
    assert res["example_episode"] == 1


def test_boundary_checkpoint_save_restore_does_not_double_count():
    """The launch HUD shows damage and the new streak before the round boundary. Restoring that checkpoint and
    continuing must not apply the fight again."""
    full = run("hold")
    ep = Episode(load_episode(MAIN), 19, 0)
    ep.step({"type": "hold"})
    cp = ep.snapshot()
    assert ep.phase == "combat_settled" and ep.legal_actions() == [{"type": "continue"}]
    assert (cp["hp"], cp["streak"], cp["gold"], cp["xp"]) == (30, {"type": "loss", "length": 3}, 30, 10)
    assert ep.settle_combat("4-5")["hp_after"] == 30 and ep.hp == 30  # second call: no second loss
    back = Episode.restore(json.loads(json.dumps(ep.save())))
    assert back.settle_combat("4-5") == ep.settlements["4-5"] and back.hp == 30
    back.step({"type": "continue"})
    after = back.snapshot()
    assert (after["hp"], after["streak"], after["gold"], after["xp"]) == (30, {"type": "loss", "length": 3}, 39, 12)
    assert back.start_next_round("4-5") is back.settlements["4-5"] and back.snapshot() == after
    play(back, POLICIES["hold"])
    assert back.result() == full.result()


def test_fed_outcomes_drive_settlement_without_combat():
    ep = Episode(load_episode(MAIN), 19, 0)
    rec = ep.settle_combat(outcome={"result": "loss", "hp_loss": 9})
    assert (rec["hp_before"], rec["hp_after"], rec["combat"]["source"]) == (40, 31, "fed outcome")
    assert rec["damage_parts"] == [{"fed_hp_loss": 9}] and "stage_damage" not in rec["rules_used"]
    with pytest.raises(EpisodeError):
        ep.start_next_round("4-6")  # 4-6 has not been fought
    with pytest.raises(EpisodeError):
        Episode(load_episode(MAIN), 19, 0).settle_combat(outcome={"result": "tie"})
