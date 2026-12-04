"""Full-board lobby, 4-5 to the coach's first 5-5 decision: 5-1/5-2/5-3 PvP and the scenario 5-4 selection round."""

import json
import subprocess
import sys

import pytest

from tft_set19 import lobby as L
from tft_set19 import lobby_full_board as F

from .conftest import ROOT

ECONOMY = ["auto_xp", "free_shop", "interest", "passive_income", "streak_gold"]
POSITIONING = json.loads((ROOT / "lobbies" / "opponent_positioning_dev.json").read_text(encoding="utf-8"))


def sel_spec(patch=None):
    return F.load_full_board_lobby(F.SELECTION_FIXTURE, patch)


def pos_spec(seed):
    return sel_spec({"opponent_positioning": {"behavior_seed": seed, **POSITIONING}})


@pytest.fixture(scope="module")
def runs():
    return {sd: F.calendar_demo(sd, spec=sel_spec(), stop=F.SELECTION_STOP) for sd in F.SELECTION_SEEDS}


def _round(d, stage):
    return next(r for r in d["rounds"] if r["stage"] == stage)


def gnar_refusal():
    h = json.loads(F.SELECTION_FIXTURE.read_text(encoding="utf-8"))["seats"][0]["holdings"]
    sp = sel_spec({"seats": {"0": {"holdings": h + [{"champion": "DA_Gnar19", "star": 1, "count": 1,
                                                      "location": "bench"}], "bench_free_slots": 7}}})
    fld = next(a for a in F.FullBoardLobby(sp, 970000).legal_actions(0)
               if a["type"] == "field" and a["champion"] == "DA_Gnar19")
    return sp, [{"type": "hold"}] * 3 + [fld]  # hold at 4-5, 4-6 and 4-7; field Gnar at the 5-1 decision


# ---- fixture ------------------------------------------------------------------------------------------------------

def test_the_fixture_is_a_labelled_eight_round_slice_with_a_scenario_selection():
    sp = sel_spec()
    shared = json.loads((ROOT / "calendars" / "set19_4-5_to_6-1.json").read_text(encoding="utf-8"))
    assert [(r.stage, r.type) for r in sp.calendar] == [
        ("4-5", "pvp"), ("4-6", "pvp"), ("4-7", "pve"), ("5-1", "pvp"), ("5-2", "pvp"), ("5-3", "pvp"),
        ("5-4", "selection"), ("5-5", "pvp")]
    assert [[r["stage"], r["type"]] for r in shared["rounds"][:8]] == [[r.stage, r.type] for r in sp.calendar]
    assert sp.calendar_meta["status"] == "assumption"
    doc = json.loads(F.SELECTION_FIXTURE.read_text(encoding="utf-8"))
    sel = doc["scenario_outcomes"]["5-4"]
    assert "scenario-specified" in sel["provenance"] and "no sourced Set 19 selection" in sel["provenance"]
    assert {"calendar", "selection"} <= set(doc["assumptions"])
    old = json.loads(F.CALENDAR_FIXTURE.read_text(encoding="utf-8"))
    assert doc["seats"] == old["seats"] and doc["scenario_outcomes"]["4-7"] == old["scenario_outcomes"]["4-7"]


def test_the_5_1_fixture_and_its_publication_keep_their_5_1_boundary():
    pub = json.loads((F.CALENDAR_OUT / "results.json").read_text(encoding="utf-8"))
    assert F.load_full_board_lobby(F.CALENDAR_FIXTURE).sha256 == pub["fixture_sha256"]
    assert pub["end"] == {"kind": "coach_decision", "stage": "5-1", "prefix": 3}
    assert [r["stage"] for r in pub["rounds"]] == ["4-5", "4-6", "4-7"] and pub["refused"] is None
    assert F.calendar_demo(F.DEMO_SEED)["end"]["stage"] == "5-1"


# ---- the two published seeds ----------------------------------------------------------------------------------------

def test_seed_19_coach_is_eliminated_before_5_5_and_970000_reaches_its_decision(runs):
    a, b = runs[19], runs[970000]
    assert a["end"] == {"kind": "coach_eliminated", "stage": "5-5", "eliminated_at": "5-3", "coach_placement": 3,
                        "prefix": 6} and a["coach_observation"] is None
    assert b["end"] == {"kind": "coach_decision", "stage": "5-5", "prefix": 6}
    assert b["stopped_at"]["stage"] == "5-5" and b["stopped_at"]["acting_seat"] == 0
    for d in runs.values():
        assert [r["stage"] for r in d["rounds"]] == ["4-5", "4-6", "4-7", "5-1", "5-2", "5-3", "5-4"]
        assert d["refused"] is None and d["conservation_errors"] == [] and d["formation_errors"] == []
        assert d["replay_log_identical"] and d["horizon_restore_identical"]
        assert d["restore_from_each_coach_decision"] and all(r["identical"] for r in d["restore_from_each_coach_decision"])
        assert all(s["gold"] == s["gold_from_ledger"] for s in d["seats"])


def test_selection_picks_order_status_and_stock(runs):
    s = _round(runs[970000], "5-4")
    assert s["pick_order"] == [2, 0, 4, 1] and s["live_before"] == [0, 1, 2, 4]
    assert "assumption" in s["pick_order_rule"] and s["economy_on_entry"] is False
    assert [(p["seat"], p["champion"], p["item"], p["status"]) for p in s["picks"]] == [
        (2, "DA_Yunara19", None, "taken from the pool"), (0, "DA_19_Ahri", None, "taken from the pool"),
        (4, None, "DA_Component_GiantsBelt", "no pick"), (1, "DA_Karthus19", "DA_Component_GiantsBelt",
                                                          "taken from the pool")]
    for d in runs.values():
        s = _round(d, "5-4")
        assert s["pick_order"] == [p["seat"] for p in s["picks"]] == sorted(
            s["live_before"], key=lambda i: (_round(d, "5-3")["after"][i]["hp"], i))  # lowest HP first
        for c, st in s["stock"].items():  # every copy taken from the pool is held by the picker, nothing else moves
            taken = sum(1 for p in s["picks"] if p["champion"] == c)
            assert st["pool_before"] - st["pool_after"] == taken
            assert sum(st["held_after"].values()) - sum(st["held_before"].values()) == taken
        for seat, it in s["items"].items():
            got = [p["item"] for p in s["picks"] if p["seat"] == int(seat) and p["item"]]
            assert it["after"] == it["before"] + got
    assert [(p["seat"], p["champion"], p["status"]) for p in _round(runs[19], "5-4")["picks"]] == [
        (1, "DA_Karthus19", "taken from the pool"), (4, None, "no pick")]


def test_no_economy_or_shop_on_entry_to_selection_and_exactly_once_into_5_5(runs):
    for d in runs.values():
        e = d["entry_economy"]
        assert e["5-3"] == {}  # 5-3 settles straight into the selection round: no income, no shop
        live = sorted(str(i) for i in _round(d, "5-4")["live_before"])
        assert sorted(e["5-4"]) == live and all(v == ECONOMY for v in e["5-4"].values())
        for st in ("4-5", "4-6", "4-7", "5-1", "5-2"):
            assert all(v == ECONOMY for v in e[st].values())
    lb, pre, _, _ = F.play_calendar(sel_spec(), 970000, [], stop="5-5")
    entering = [x for x in lb.ledger if x["when"] == "round_start" and x["stage"] in ("5-3", "5-4")]
    assert sorted((x["seat"], x["kind"]) for x in entering) == sorted((i, k) for i in (0, 1, 2, 4) for k in ECONOMY)
    before = F.FullBoardLobby.restore(json.loads(json.dumps(pre["5-4"])))
    assert [before.sessions[i].shop for i in (0, 1, 2, 4)] != [lb.sessions[i].shop for i in (0, 1, 2, 4)]


def test_belts_have_a_holder_or_a_named_reason_and_follow_the_turn_order(runs):
    for d in runs.values():
        for b in d["belts"]:
            assert d["seats"][b["seat"]]["alive"]
            assert b["holder"] is not None or b["loose"] == 0 or b.get("why_loose")
    b = {x["seat"]: x for x in runs[970000]["belts"]}
    assert b[4]["holder"]["champion"] == "DA_Taric19" and b[4]["loose"] == 0  # the selection Belt, auto-equipped
    assert b[1]["holder"] is None and "5-5 rotation" in b[1]["why_loose"]  # seat 1 has not had its turn yet
    assert "max_equipped_per_seat 1" in b[0]["why_loose"]


def test_positions_persist_through_the_selection_round(runs):
    d = runs[970000]
    fight = next(f for f in _round(d, "5-3")["fights"] if 0 in (f["blue"], f["red"]))
    side = "blue" if fight["blue"] == 0 else "red"
    at_5_3 = {(u["champion"], u["row"], u["col"]): u["star"] for u in fight[f"{side}_board"]["units"]}
    now = {(u["champion"], *u["hex"]): u["star"] for u in d["coach_observation"]["board"]}
    assert set(at_5_3) == set(now)  # every unit on the same hex
    picked = {p["champion"] for p in _round(d, "5-4")["picks"] if p["seat"] == 0}
    assert {k[0] for k in now if now[k] != at_5_3[k]} == picked == {"DA_19_Ahri"}
    assert now[("DA_19_Ahri", 4, 4)] == 2  # the picked copy combined into the fielded Ahri, which kept its hex


def test_ranks_are_real_for_eliminated_seats_and_null_for_survivors(runs):
    for d in runs.values():
        for s in d["seats"]:
            r = d["ranks"][str(s["seat"])]
            assert (r is None) == s["alive"] and (r is None or r == s["placement"])
        gone = sorted(r for r in d["ranks"].values() if r is not None)
        assert gone == list(range(9 - len(gone), 9))  # the eliminated take the bottom places
    assert runs[970000]["ranks"] == {"0": None, "1": None, "2": None, "3": 5, "4": None, "5": 7, "6": 6, "7": 8}
    assert runs[19]["ranks"] == {"0": 3, "1": None, "2": 4, "3": 5, "4": None, "5": 7, "6": 6, "7": 8}


def test_every_new_pvp_fight_matches_standalone_combat(runs):
    n = 0
    for d in runs.values():
        for st in ("5-1", "5-2", "5-3"):
            for c in _round(d, st)["cross_check"]:
                if c["fought"]:
                    assert c["match"] and c["lobby_digest"] == c["standalone_digest"]
                    n += 1
    assert n >= 6


# ---- continuation vs save/restore -------------------------------------------------------------------------------------

def test_direct_run_to_5_5_equals_stopping_at_5_1_save_restore_and_continue():
    sp = sel_spec()
    direct, _, ddec, dend = F.play_calendar(sp, 970000, [], stop="5-5")
    lb51, _, dec51, end51 = F.play_calendar(sp, 970000, [], stop="5-1")
    assert end51 == {"kind": "coach_decision", "stage": "5-1", "prefix": 3}
    back = F.FullBoardLobby.restore(json.loads(json.dumps(lb51.save())))
    assert F.continue_calendar(back, [], end51["prefix"], stop="5-5") == dend
    assert L.norm_result(back) == L.norm_result(direct) and back.observation(0) == direct.observation(0)
    at55 = F.FullBoardLobby.restore(json.loads(json.dumps(direct.save())))
    assert at55.observation(0) == direct.observation(0) and L.norm_result(at55) == L.norm_result(direct)
    assert [(d["stage"], d["prefix"]) for d in ddec][-1] == ("5-5", 6)


@pytest.mark.parametrize("seed", F.SELECTION_SEEDS)
def test_with_the_optional_opponent_positioning_profile(seed):
    a = F.calendar_demo(seed, spec=pos_spec(seed), stop=F.SELECTION_STOP)
    b = F.calendar_demo(seed, spec=pos_spec(seed), stop=F.SELECTION_STOP)
    assert json.dumps(a) == json.dumps(b)  # deterministic
    assert a["refused"] is None and a["conservation_errors"] == [] and a["formation_errors"] == []
    assert a["replay_log_identical"] and a["horizon_restore_identical"]
    assert all(r["identical"] for r in a["restore_from_each_coach_decision"])
    assert a["end"]["stage"] == "5-5" and a["entry_economy"]["5-3"] == {}
    s = _round(a, "5-4")
    assert all(v == ECONOMY for v in a["entry_economy"]["5-4"].values())
    assert sorted(a["entry_economy"]["5-4"]) == sorted(str(i) for i in s["live_before"])
    lb, _, _, _ = F.play_calendar(pos_spec(seed), seed, [], stop="5-5")
    assert lb.behaviors and any(x["type"] == "move" for x in lb.actions if x["seat"] != 0)


# ---- refusal ---------------------------------------------------------------------------------------------------------

def test_an_unsupported_board_at_5_1_is_refused_and_earlier_rounds_stand():
    sp, acts = gnar_refusal()
    d = F.calendar_demo(970000, acts, spec=sp, stop=F.SELECTION_STOP)
    assert d["end"]["kind"] == "refused" and d["refused"]["stage"] == "5-1"
    assert any("DA_Gnar19" in r for r in d["refused"]["reasons"])
    assert [r["stage"] for r in d["rounds"]] == ["4-5", "4-6", "4-7"]  # real placements and results kept
    assert d["conservation_errors"] == [] and d["formation_errors"] == [] and d["replay_log_identical"]
    assert all(r["identical"] for r in d["restore_from_each_coach_decision"]) and d["horizon_restore_identical"]
    assert d["ranks"]["7"] == 8 and d["seats"][7]["alive"] is False  # the 4-5 elimination is still a real rank
    text = F.render_calendar(d)
    assert "Refused at 5-1: seat 0 vs ghost of seat 4: unsupported: DA_Gnar19" in text


# ---- publication ------------------------------------------------------------------------------------------------------

def test_public_5_5_commands():
    fx = F.SELECTION_FIXTURE.relative_to(ROOT).as_posix()
    p = subprocess.run([sys.executable, "-m", "tft_set19.lobby_full_board", "calendar", "--fixture", fx, "--seed",
                        "970000"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "Stopped at 5-5 planning, seat 0 to act" in p.stdout and p.stdout.count("standalone digest match") >= 14
    q = subprocess.run([sys.executable, "-m", "tft_set19.lobby_full_board", "calendar", "--fixture", fx, "--seed",
                        "19", "--positioning", "lobbies/opponent_positioning_dev.json"], cwd=ROOT,
                       capture_output=True, text=True)
    assert q.returncode == 0, q.stderr


@pytest.mark.skipif(not (F.SELECTION_OUT / "results.json").exists(), reason="5-5 example not published")
def test_published_5_5_example_reproduces(runs):
    pub = json.loads((F.SELECTION_OUT / "results.json").read_text(encoding="utf-8"))
    assert pub["runs"] == json.loads(json.dumps({str(k): v for k, v in runs.items()}))
    report = (F.SELECTION_OUT / "report.md").read_text(encoding="utf-8")
    for d in runs.values():
        assert F.render_calendar(json.loads(json.dumps(d))).rstrip() in report
