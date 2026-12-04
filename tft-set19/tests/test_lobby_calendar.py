"""Eight-seat lobby on the round calendar (4-5 to entry to 6-1): round types, fielding, special rounds, saves."""

import json

import pytest

from tft_set19.cli import main
from tft_set19.lobby import (COACH_PLANS, Lobby, LobbyError, choice_effect, load_lobby, policy_by_name, replay)

from .conftest import ROOT

CONTESTED = ROOT / "lobbies" / "ahri_lobby_4-5_to_6-1_contested.json"
UNCONTESTED = ROOT / "lobbies" / "ahri_lobby_4-5_to_6-1_uncontested.json"
LEGACY = ROOT / "lobbies" / "ahri_lobby_4-5.json"
AHRI, TARIC, LUX = "DA_19_Ahri", "DA_Taric19", "DA_Lux19"
ROLL = policy_by_name("ahri_roll_4_5")


def norm(x):
    return json.loads(json.dumps(x))


def play(lb, coach=ROLL, check=None, until=None):
    while not lb.done and (until is None or not until(lb)):
        seat = lb.acting_seat()
        obs = lb.observation(seat)
        a = coach(obs) if seat == lb.spec.coach_seat else lb.policies[seat](obs)
        assert any(a is x or a == x for x in obs["legal_actions"])
        lb.step(a, seat)
        if check:
            check(lb)
    return lb


def no_errors(lb):
    assert lb.conservation_errors() == []


# ---- calendar and fixtures -------------------------------------------------------------------

def test_calendar_is_explicit_and_typed():
    spec = load_lobby(CONTESTED)
    assert [(r.stage, r.type) for r in spec.calendar] == [
        ("4-5", "pvp"), ("4-6", "pvp"), ("4-7", "pve"), ("5-1", "pvp"), ("5-2", "pvp"), ("5-3", "pvp"),
        ("5-4", "selection"), ("5-5", "pvp"), ("5-6", "pvp"), ("5-7", "pve")]
    assert spec.cutoff == "6-1" and spec.field_mode == "fielded" and spec.calendar_meta["status"] == "assumption"
    sel = next(r for r in spec.calendar if r.type == "selection")
    assert not sel.planning and not sel.economy_on_entry and sel.streak == "unchanged"
    legacy = load_lobby(LEGACY)
    assert legacy.calendar_meta is None and legacy.field_mode == "auto_lineup"
    assert [r.type for r in legacy.calendar] == ["pvp", "pvp"]


def test_contested_and_uncontested_differ_only_in_ahri_holders():
    c, u = Lobby(load_lobby(CONTESTED), 19), Lobby(load_lobby(UNCONTESTED), 19)
    assert c.copies(AHRI)["held"] == {0: 2, 4: 1, 6: 2} and c.copies(AHRI)["pool"] + sum(c.copies(AHRI)["shops"].values()) == 5
    assert u.copies(AHRI)["held"] == {0: 2} and u.copies(AHRI)["pool"] + sum(u.copies(AHRI)["shops"].values()) == 8


def test_auto_xp_is_applied_on_reaching_level_10_then_held():
    spec = load_lobby(UNCONTESTED, {"seats": {"0": {"level": 9, "xp": 67}}})
    lobby = play(Lobby(spec, 19), coach=policy_by_name("hold"), until=lambda lb: lb.stage == "4-7")
    crossing, capped = [entry for entry in lobby.ledger if entry["seat"] == 0 and entry["kind"] == "auto_xp"]
    assert crossing["level"] == [9, 10] and crossing["xp"] == [67, 1]
    assert "note" not in crossing
    assert capped["level"] == [10, 10] and capped["xp"] == [1, 1]
    assert "not applied" in capped["note"]


def test_special_rounds_need_scenario_outcomes_with_provenance():
    with pytest.raises(LobbyError, match="4-7 is a pve round with no sourced rule"):
        load_lobby(CONTESTED, {"scenario_outcomes": {"4-7": {"provenance": ""}}})
    with pytest.raises(LobbyError, match="settled by combat"):
        load_lobby(CONTESTED, {"scenario_outcomes": {"5-1": {"provenance": "x", "default": {"result": "win"}}}})


def test_fielded_mode_rejects_unsupported_boards():
    with pytest.raises(LobbyError, match="outside the combat roster"):
        load_lobby(CONTESTED, {"seats": {"1": {"holdings": [{"champion": LUX, "star": 1, "count": 1, "location": "board"}]}}})
    with pytest.raises(LobbyError, match="more than one carry"):
        load_lobby(CONTESTED, {"seats": {"7": {"holdings": [
            {"champion": "DA_Karthus19", "star": 1, "count": 1, "location": "board"},
            {"champion": "DA_Neeko19", "star": 1, "count": 1, "location": "board"}]}}})


# ---- field / bench --------------------------------------------------------------------------------

def test_field_and_bench_actions_and_only_fielded_units_fight():
    lb = Lobby(load_lobby(UNCONTESTED), 19)
    assert lb.acting_seat() == 0
    obs = lb.observation(0)
    assert obs["fielded_board"] == [{"champion": TARIC, "star": 1, "row": 1, "col": 4, "slot": TARIC},
                                    {"champion": AHRI, "star": 1, "row": 1, "col": 3, "slot": AHRI}]
    fields = [a for a in obs["legal_actions"] if a["type"] == "field"]
    benches = [a for a in obs["legal_actions"] if a["type"] == "bench"]
    assert fields == [{"type": "field", "index": 0, "champion": AHRI, "star": 1, "hex": [1, 3],
                       "replaces": {"champion": AHRI, "star": 1}}]
    assert [a["champion"] for a in benches] == [AHRI, TARIC]
    lb.step({"type": "bench", "index": 0}, 0)                     # take Ahri off the board
    assert lb.lineup(0) == [{"champion": TARIC, "star": 1, "row": 1, "col": 4}]
    assert lb.snapshot(0)["bench_free"] == 7 and [u["champion"] for u in lb.snapshot(0)["bench"]] == [AHRI, AHRI]
    while lb.acting_seat() != 0:
        seat = lb.acting_seat()
        lb.step(lb.policies[seat](lb.observation(seat)), seat)
    f = next(a for a in lb.legal_actions(0) if a["type"] == "field")
    assert f["replaces"] is None                                    # the carry hex is empty now
    lb.step(f, 0)
    assert [u["champion"] for u in lb.lineup(0)] == [TARIC, AHRI] and lb.snapshot(0)["bench_free"] == 8
    with pytest.raises(LobbyError):
        lb.step({"type": "field", "index": 7}, 0)
    no_errors(lb)


def test_non_roster_units_are_never_fieldable():
    lb = Lobby(load_lobby(CONTESTED), 19)
    while lb.acting_seat() != 3:
        seat = lb.acting_seat()
        lb.step(lb.policies[seat](lb.observation(seat)) if seat else ROLL(lb.observation(0)), seat)
    acts = lb.legal_actions(3)
    assert {a["champion"] for a in acts if a["type"] == "field"} <= {TARIC, AHRI, "DA_Karthus19", "DA_Neeko19"}
    assert any(a["type"] == "sell" and a["champion"] == LUX for a in acts)
    assert not any(a["type"] == "bench" for a in acts) or lb.snapshot(3)["bench_free"] >= 1


# ---- full runs, special rounds, early end ---------------------------------------------------------

@pytest.mark.parametrize("path", [CONTESTED, UNCONTESTED])
def test_full_calendar_run_keeps_copy_accounting(path):
    lb = play(Lobby(load_lobby(path), 19), check=no_errors)
    r = lb.result()
    assert r["phase"] == "done" and r["stopped_at"] == "6-1"
    stages = [rd["stage"] for rd in r["rounds"]]
    assert stages == ["4-5", "4-6", "4-7", "5-1", "5-2", "5-3", "5-4", "5-5", "5-6", "5-7"]
    for rd in r["rounds"]:
        st = rd["settlement"]
        assert st["type"] == rd["type"] and st["conservation_errors"] == []
        if rd["type"] in ("pve", "selection"):
            assert st["provenance"].startswith("scenario-specified")
            assert rd["type"] != "selection" or rd["order"] == []      # no planning in a selection round
    assert set(r["scenario_outcome_provenance"]) == {"4-7", "5-4", "5-7"}
    eliminated = [e for rd in r["rounds"] for e in rd["settlement"]["eliminated"]]
    assert any(rd["stage"].startswith("5-") and rd["settlement"]["eliminated"] for rd in r["rounds"])
    assert sorted(x["place"] for x in r["standing"]) == list(range(1, 9)) and len(eliminated) >= 4


def test_pve_streaks_are_unchanged_and_selection_pays_no_income():
    lb = play(Lobby(load_lobby(UNCONTESTED), 31))
    rds = {rd["stage"]: rd for rd in lb.result()["rounds"]}
    pve = rds["4-7"]["settlement"]
    before = {int(k): v["streak"] for k, v in rds["4-7"]["opening"].items()}
    for o in pve["outcomes"]:
        assert o["streak_after"] == before[o["seat"]]
    sel_ledger = [e for e in lb.ledger if e["stage"] == "5-3" and e["when"] == "round_start"]
    assert sel_ledger == []      # entering the 5-4 selection round pays nothing
    assert any(e["stage"] == "5-4" and e["kind"] == "passive_income" for e in lb.ledger)  # entering 5-5 does


def test_contested_selection_pick_goes_to_the_lowest_hp_seat():
    lb = Lobby(load_lobby(CONTESTED), 19)
    a = lb.index[AHRI]
    s4 = lb.sessions[4]
    while lb.pool[a] > 1:                     # constructed: seat 4 takes Ahri copies until one is left
        s4._take(a, 1)
        s4.units.append([a, 1, "bench", 0])
    no_errors(lb)
    lb.round = [r.stage for r in lb.spec.calendar].index("5-4")
    rec = lb._settle_selection()
    picks = {p["seat"]: p["status"] for p in rec["picks"]}
    assert rec["pick_order"][:3] == [7, 3, 5] and rec["pick_order"].index(0) < rec["pick_order"].index(6)
    assert picks[0] == "taken from the pool" and picks[6] == "unavailable: no copy left in the pool"
    assert lb.pool[a] == 0 and "Rabadon's Deathcap" in lb.items[0]
    no_errors(lb)


def test_pve_champion_reward_comes_from_the_pool():
    lb = play(Lobby(load_lobby(CONTESTED), 19), until=lambda lb: lb.stage == "5-1")
    rd = next(x for x in lb.rounds_log if x["stage"] == "4-7")
    granted = [o for o in rd["settlement"]["outcomes"] if o["champions_granted"]]
    assert all(g["champions_granted"][0]["status"] in ("taken from the pool", "not taken: no bench slot and no combine",
                                                       "unavailable: no copy left in the pool") for g in granted)
    assert "Needlessly Large Rod" in lb.items[0]
    no_errors(lb)


def test_early_termination_when_one_seat_remains():
    doomed = {"hp": 1, "holdings": [{"champion": LUX, "star": 1, "count": 1, "location": "bench"}]}
    lb = Lobby(load_lobby(UNCONTESTED, {"seats": {str(i): doomed for i in range(1, 8)}}), 19)
    play(lb)
    r = lb.result()
    assert (r["phase"], r["stopped_at"]) == ("done", "4-5")
    st = r["rounds"][0]["settlement"]
    assert st["winner"] == 0 and st["ended_early"] == "one seat left after 4-5"
    assert r["standing"][0] == {"seat": 0, "place": 1, "hp": 24, "status": "winner"}
    assert sorted(x["place"] for x in r["standing"]) == list(range(1, 9)) and lb.conservation_errors() == []


# ---- save / restore / replay ---------------------------------------------------------------------

@pytest.mark.parametrize("stage", ["4-7", "5-3", "5-5", "5-7"])
def test_save_restore_mid_planning_and_across_special_rounds(stage):
    """4-7: a PvE round's planning; 5-3: the selection round settles right after; 5-5: just after it."""
    full = norm(play(Lobby(load_lobby(UNCONTESTED), 31)).result())
    lb = Lobby(load_lobby(UNCONTESTED), 31)
    play(lb, until=lambda lb: lb.stage == stage)
    for _ in range(3):                             # a few actions into that planning phase
        seat = lb.acting_seat()
        lb.step(ROLL(lb.observation(seat)) if seat == 0 else lb.policies[seat](lb.observation(seat)), seat)
    back = Lobby.restore(norm(lb.save()))
    assert back.stage == stage and back.acting_seat() == lb.acting_seat() and back.items == lb.items
    assert norm(play(back).result()) == full


def test_replay_of_a_calendar_run():
    full = play(Lobby(load_lobby(CONTESTED), 19)).result()
    assert norm(replay(load_lobby(CONTESTED), 19, full["actions"]).result()) == norm(full)


def test_legacy_two_round_fixture_and_sample_replay_are_unchanged():
    rec = json.loads((ROOT / "examples" / "lobby" / "ahri_lobby_seed19.json").read_text(encoding="utf-8"))
    lb = replay(load_lobby(LEGACY), rec["seed"], rec["actions"], rec.get("policy_overrides"))
    out = norm(lb.result())
    assert out == rec and "calendar" not in out and "type" not in out["rounds"][0]


# ---- a choice at 4-5 and stage 5 -------------------------------------------------------------------

def test_choice_at_4_5_decides_survival_in_stage_5_seed_31():
    r = choice_effect(load_lobby(UNCONTESTED), 31, "ahri_roll_4_5", "ahri_hold_4_5")
    roll, hold = r["first_stage_actions"]["ahri_roll_4_5"], r["first_stage_actions"]["ahri_hold_4_5"]
    assert [a["type"] for a in hold] == ["hold"] and roll[-2] == {"type": "buy", "slot": 1, "champion": AHRI}
    tl_r = {x["stage"]: x for x in r["timelines"]["ahri_roll_4_5"]}
    tl_h = {x["stage"]: x for x in r["timelines"]["ahri_hold_4_5"]}
    assert tl_r["4-5"]["lineup"] == [f"{TARIC} 1*", f"{AHRI} 2*"] and tl_h["4-5"]["lineup"] == [f"{TARIC} 1*", f"{AHRI} 1*"]
    assert tl_r["5-1"]["hp"] == 24 and tl_h["5-1"]["hp"] == 12
    assert tl_h["5-2"]["eliminated"] == 4 and tl_r["5-2"]["alive"]
    assert r["standing"]["ahri_roll_4_5"]["status"].startswith("alive") and r["standing"]["ahri_hold_4_5"]["place"] == 4
    assert {d["stage"] for d in r["differences"]} >= {"5-1", "5-2", "5-3"}
    assert set(COACH_PLANS) == {"ahri_roll_4_5", "ahri_hold_4_5"}


def test_cli_choice_and_calendar_lobby(tmp_path, capsys):
    runs = tmp_path / "runs"
    assert main(["lobby-choice", str(UNCONTESTED), "--seed", "31", "--runs", str(runs)]) == 0
    out = capsys.readouterr().out
    assert "ELIMINATED, place 4" in out and "Stage-5 rounds where" in out
    for plan in ("ahri_roll_4_5", "ahri_hold_4_5"):
        assert main(["lobby", str(UNCONTESTED), "--replay", str(runs / f"{plan}.json")]) == 0
        assert "result identical: True" in capsys.readouterr().out
    save = tmp_path / "save.json"
    assert main(["lobby", str(CONTESTED), "--coach-policy", "ahri_roll_4_5", "--stop-after", "120",
                 "--save", str(save)]) == 0
    capsys.readouterr()
    assert main(["lobby", "--restore", str(save), "--coach-policy", "ahri_roll_4_5", "--json",
                 str(tmp_path / "r.json")]) == 0
    assert json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["stopped_at"] == "6-1"
