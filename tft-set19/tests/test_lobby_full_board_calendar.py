"""Full-board lobby on a round calendar: 4-5 and 4-6 PvP, the 4-7 PvE/loot step, stop at the coach's 5-1 decision."""

import json
import subprocess
import sys

import pytest

from tft_set19 import lobby as L
from tft_set19 import lobby_full_board as F
from tft_set19.four_unit import BELT

from .conftest import ROOT


def cal_spec(patch=None):
    return F.load_full_board_lobby(F.CALENDAR_FIXTURE, patch)


@pytest.fixture(scope="module")
def demo():
    return F.calendar_demo(F.DEMO_SEED)


@pytest.fixture(scope="module")
def played():
    return F.play_calendar(cal_spec(), F.DEMO_SEED, [])


def _round(demo, stage):
    return next(r for r in demo["rounds"] if r["stage"] == stage)


# ---- fixture ------------------------------------------------------------------------------------------------------

def test_calendar_fixture_is_a_labelled_four_round_slice_of_the_shared_calendar():
    sp = cal_spec()
    assert [(r.stage, r.type) for r in sp.calendar] == [("4-5", "pvp"), ("4-6", "pvp"), ("4-7", "pve"), ("5-1", "pvp")]
    shared = json.loads((ROOT / "calendars" / "set19_4-5_to_6-1.json").read_text(encoding="utf-8"))
    assert sp.calendar_meta["status"] == shared["status"] == "assumption"
    assert sp.calendar_meta["round_types"] == {k: shared["round_types"][k] for k in ("pvp", "pve")}
    assert sp.calendar_meta["rounds"] == shared["rounds"][:4]
    assert "scenario-specified" in sp.scenario_outcomes["4-7"]["provenance"]
    lb = F.FullBoardLobby(sp, 19)
    assert lb.conservation_errors() == [] and [e for i in range(8) for e in lb.formation_errors(i)] == []
    # the same eight seats as the two-round fixture, except seat 6's bench Ahri holding its Belt
    two = json.loads(F.FIXTURE.read_text(encoding="utf-8"))["seats"]
    cal = json.loads(F.CALENDAR_FIXTURE.read_text(encoding="utf-8"))["seats"]
    for a, b in zip(two, cal):
        hb = [{k: v for k, v in h.items() if not (b["seat"] == 6 and k == "items")} for h in b["holdings"]]
        assert a["holdings"] == hb and {k: v for k, v in a.items() if k not in ("holdings", "label")} == \
            {k: v for k, v in b.items() if k not in ("holdings", "label")}
    assert {"champion": "DA_19_Ahri", "star": 1, "count": 1, "location": "bench", "items": 1} in cal[6]["holdings"]


def test_the_two_round_fixture_and_its_publication_are_unchanged():
    pub = json.loads((F.OUT / "results.json").read_text(encoding="utf-8"))
    assert F.load_full_board_lobby(F.FIXTURE).sha256 == pub["demo"]["fixture_sha256"]
    assert [r.stage for r in F.load_full_board_lobby(F.FIXTURE).calendar] == ["4-5", "4-6"]


# ---- the slice ----------------------------------------------------------------------------------------------------

def test_the_slice_reaches_the_coach_s_5_1_decision_with_exact_accounting(demo):
    assert [(r["stage"], r["type"]) for r in demo["rounds"]] == [("4-5", "pvp"), ("4-6", "pvp"), ("4-7", "pve")]
    assert demo["stopped_at"]["stage"] == "5-1" and demo["stopped_at"]["acting_seat"] == 0
    assert demo["end"] == {"kind": "coach_decision", "stage": "5-1", "prefix": 3}
    assert demo["conservation_errors"] == [] and demo["formation_errors"] == []
    assert all(r["conservation_errors"] == [] for r in demo["rounds"])
    assert demo["replay_log_identical"]
    assert [(r["stage"], r["prefix"]) for r in demo["restore_from_each_coach_decision"]] == \
        [("4-5", 0), ("4-6", 1), ("4-7", 2), ("5-1", 3)]
    assert all(r["identical"] for r in demo["restore_from_each_coach_decision"])
    for r in demo["rounds"]:
        assert all(c["match"] for c in r.get("cross_check", []))
    assert sum(len(r.get("cross_check", [])) for r in demo["rounds"]) == 8


def test_seven_survivors_fight_three_real_pairings_and_a_ghost(demo):
    r = _round(demo, "4-6")
    assert r["live_before"] == [0, 1, 2, 3, 4, 5, 6] and len(r["pairings"]) == 3 and r["ghost"] == [3, 6]
    seats = [s for p in r["pairings"] for s in p] + [r["ghost"][0]]
    assert sorted(seats) == r["live_before"]  # every survivor fights exactly once
    ghost = [f for f in r["fights"] if "ghost_of" in f]
    real = [f for f in r["fights"] if "ghost_of" not in f]
    assert len(ghost) == 1 and len(real) == 3 and all(len(f["outcomes"]) == 2 for f in real)
    assert [o["seat"] for o in ghost[0]["outcomes"]] == [3]  # only the seat facing the ghost is settled
    g = r["ghost_check"]
    assert g["donor"] == 6 and g["ghost_board_is_donor_board"]
    assert g["donor_hp_change"] == g["donor_real_fight_hp_change"] == -15  # the donor only through its real fight
    # the ghost is a copy of the donor's board, not a second set of units: holdings and copies stay exact
    assert r["conservation_errors"] == []


def test_ghost_fights_do_not_move_copies_or_items(played):
    lb, pre, _, _ = played
    before = F.FullBoardLobby.restore(json.loads(json.dumps(pre["4-6"])))
    plan = before.plan_fights()
    assert plan["ghost"] == [3, 6]
    again = F.FullBoardLobby.restore(json.loads(json.dumps(pre["4-6"])))
    assert L.norm_result(again) == L.norm_result(before)  # resolving every fight, ghost included, changed nothing
    assert before.items == again.items and before.pool == again.pool


def test_eliminations_release_exactly_the_seat_s_holdings_and_shop(demo, played):
    lb = played[0]
    out = {x["seat"]: x for r in demo["rounds"] for x in r["eliminated_release"]}
    assert sorted(out) == [5, 7]
    for seat, x in out.items():
        assert x["copies_returned"] == x["expected_from_holdings_and_shop"]
        assert lb.sessions[seat].units == [] and lb.sessions[seat].shop == [None] * len(lb.sessions[seat].shop)
        assert lb.formations[seat] == [] and not lb.alive[seat]
    assert (lb.placement[7], lb.placement[5]) == (8, 7)
    assert _round(demo, "4-5")["eliminated"][0]["seat"] == 7  # by its PvP loss
    assert _round(demo, "4-7")["eliminated"][0]["seat"] == 5  # by its labelled PvE loss
    assert lb.conservation_errors() == []
    released = {cid for x in out.values() for cid in x["copies_returned"]}
    for cid in sorted(released):  # every released champion: bag = pool + shops + holdings of the living seats
        c = lb.copies(cid)
        assert c["bag"] == c["pool"] + sum(c["shops"].values()) + sum(c["held"].values())
        assert not ({5, 7} & ({int(k) for k in c["held"]} | {int(k) for k in c["shops"]}))


def test_pve_outcomes_are_labelled_applied_once_and_keep_streaks(demo, played):
    lb = played[0]
    r = _round(demo, "4-7")
    assert r["provenance"].startswith("scenario-specified")
    by = {o["seat"]: o for o in r["outcomes"]}
    assert sorted(by) == [0, 1, 2, 3, 4, 5, 6]
    assert (by[5]["result"], by[5]["hp_before"], by[5]["hp_after"]) == ("loss", 1, -2)
    assert by[0]["rewards"] == {"gold": 1, "items": [BELT]} and by[2]["rewards"]["items"] == [BELT]
    pve = [e for e in lb.ledger if e["stage"] == "4-7" and e["kind"] in ("pve_result", "pve_reward_gold", "pve_reward")]
    assert all(e["provenance"] == r["provenance"] for e in pve)
    assert sum(e["kind"] == "pve_result" for e in pve) == 7
    after_46 = _round(demo, "4-6")
    streak_46 = {o["seat"]: o["streak_after"] for f in after_46["fights"] for o in f["outcomes"]}
    assert all(by[s]["streak_after"] == streak_46[s] for s in by)


def test_hp_gold_and_xp_reconcile_with_the_ledger(demo, played):
    lb = played[0]
    start = {s["seat"]: s for s in json.loads(F.CALENDAR_FIXTURE.read_text(encoding="utf-8"))["seats"]}
    for s in demo["seats"]:
        assert s["gold"] == s["gold_from_ledger"]
        changes = [o["hp_change"] for r in demo["rounds"] for f in r.get("fights", []) for o in f["outcomes"]
                   if o["seat"] == s["seat"]] + [o["hp_change"] for r in demo["rounds"] for o in r.get("outcomes", [])
                                                if o["seat"] == s["seat"]]
        assert s["hp"] == start[s["seat"]]["hp"] + sum(changes)
        xp = [e for e in lb.ledger if e["seat"] == s["seat"] and "xp" in e]
        if xp:
            assert xp[-1]["xp"][1] == s["xp"] and xp[-1]["level"][1] == s["level"]


def test_belts_from_the_bench_and_from_loot_have_a_named_holder_or_reason(demo, played):
    belts = {b["seat"]: b for b in demo["belts"]}
    assert belts[0]["holder"] == {"champion": "DA_Taric19", "star": 2, "location": "board"} and belts[0]["loose"] == 1
    assert "max_equipped_per_seat 1" in belts[0]["why_loose"]
    assert belts[2]["holder"] is None and belts[2]["loose"] == 1 and "acts after seat 0" in belts[2]["why_loose"]
    # seat 6 started with its Belt on a bench Ahri; its policy fielded that Ahri, and the Belt came with it
    assert belts[6]["holder"] == {"champion": "DA_19_Ahri", "star": 1, "location": "board"} and belts[6]["loose"] == 0
    f = next(f for f in _round(demo, "4-5")["fights"] if 6 in (f["blue"], f["red"]))
    side = "blue" if f["blue"] == 6 else "red"
    assert [u["champion"] for u in f[f"{side}_board"]["units"] if u.get("item") == BELT] == ["DA_19_Ahri"]
    # four Belts in all (two equipped at the start, two looted), none created or lost
    lb = played[0]
    assert sum(lb.items[i].count(BELT) + (lb.equipment(i)["holder"] is not None) for i in range(8)) == 4
    # continuing: seat 2's first 5-1 turn equips its looted Belt to its fielded Tank
    back = F.FullBoardLobby.restore(json.loads(json.dumps(lb.save())))
    back.step({"type": "hold"}, 0)
    while back.acting_seat() != 2:
        s = back.acting_seat()
        back.step(back.policies[s](back.observation(s)), s)
    h = back.equipment(2)["holder"]
    assert back.items[2] == [] and h["location"] == "board" and back.roles[h["champion"]] == "Tank"


def test_coach_5_1_observation_is_private_and_every_legal_action_applies(played):
    lb = played[0]
    obs = lb.observation(0)
    first = F.FullBoardLobby(cal_spec(), 19)
    first.advance()
    assert set(obs) == set(first.observation(0))
    text = json.dumps(obs)
    assert "pool" not in text and "seat" not in text
    assert obs["stage"] == "5-1" and obs["equipment"]["loose"] == 1
    saved = json.dumps(lb.save())
    for a in obs["legal_actions"]:
        trial = F.FullBoardLobby.restore(json.loads(saved))
        trial.step(a, 0)
        assert trial.conservation_errors() == [] and [e for i in range(8) for e in trial.formation_errors(i)] == []


def test_unsupported_fight_at_4_6_is_named_and_leaves_the_pre_settlement_state():
    h = json.loads(F.CALENDAR_FIXTURE.read_text(encoding="utf-8"))["seats"][0]["holdings"]
    sp = cal_spec({"seats": {"0": {"holdings": h + [{"champion": "DA_Gnar19", "star": 1, "count": 1,
                                                      "location": "bench"}], "bench_free_slots": 7}}})
    lb = F.FullBoardLobby(sp, 19)
    while lb.stage == "4-5":  # Gnar on the bench does not fight: 4-5 settles
        s = lb.acting_seat()
        lb.step({"type": "hold"} if s == 0 else lb.policies[s](lb.observation(s)), s)
    assert lb.advance() == 0 and lb.stage == "4-6"
    lb.step(next(a for a in lb.legal_actions(0) if a["type"] == "field" and a["champion"] == "DA_Gnar19"), 0)
    while True:
        s = lb.acting_seat()
        a = {"type": "hold"} if s == 0 else lb.policies[s](lb.observation(s))
        before = json.dumps(lb.save(), sort_keys=True)
        try:
            lb.step(a, s)
        except F.CombatRefused as e:
            exc = e
            break
        assert lb.stage == "4-6", "the round settled with an unsupported unit fielded"
    assert json.dumps(lb.save(), sort_keys=True) == before
    assert "DA_Gnar19" in str(exc) and lb.rounds_log[-1].get("settlement") is None
    assert all(f["outcome"] in F.SETTLED for f in exc.record["fights"] if not f.get("reason"))


def test_pairings_are_the_same_after_restore_and_replay(played):
    lb, pre, decisions, end = played
    for d in decisions:
        back = F.FullBoardLobby.restore(json.loads(json.dumps(d["save"])))
        assert F.continue_calendar(back, [], d["prefix"]) == end
        for st in ("4-5", "4-6"):
            a, b = F.settled_round(lb, st), F.settled_round(back, st)
            assert (a["pairings"], a["ghost"], [f["digest"] for f in a["fights"]]) == \
                   (b["pairings"], b["ghost"], [f["digest"] for f in b["fights"]])
    again = F.replay_log(cal_spec(), F.DEMO_SEED, lb.actions)
    assert L.norm_result(again) == L.norm_result(lb)


# ---- every coach decision, by action prefix -------------------------------------------------------------------------

REFRESH_HOLD = [{"type": "refresh"}, {"type": "hold"}]


def test_every_coach_decision_is_recorded_by_prefix_including_two_at_4_5():
    sp = cal_spec()
    lb, pre, decisions, end = F.play_calendar(sp, F.DEMO_SEED, REFRESH_HOLD)
    assert [(d["stage"], d["prefix"]) for d in decisions] == [("4-5", 0), ("4-5", 1), ("4-6", 2), ("4-7", 3),
                                                              ("5-1", 4)]
    assert end == {"kind": "coach_decision", "stage": "5-1", "prefix": 4}
    coach = [a for a in lb.actions if a["seat"] == 0 and not a.get("auto")]
    assert [(a["stage"], a["type"]) for a in coach] == [("4-5", "refresh"), ("4-5", "hold"), ("4-6", "hold"),
                                                         ("4-7", "hold")]
    # the save before the hold that followed the accepted refresh: the refresh is applied, the hold is not
    second = F.FullBoardLobby.restore(json.loads(json.dumps(decisions[1]["save"])))
    first = F.FullBoardLobby.restore(json.loads(json.dumps(decisions[0]["save"])))
    assert second.sessions[0].gold == first.sessions[0].gold - first.sessions[0].cp.refresh_cost
    assert second.sessions[0].shop != first.sessions[0].shop and second.acting_seat() == 0
    assert [a["type"] for a in second.actions if a["seat"] == 0] == ["refresh"]
    for d in decisions:  # restore at every decision and replay the rest of the same coach input
        back = F.FullBoardLobby.restore(json.loads(json.dumps(d["save"])))
        assert F.continue_calendar(back, REFRESH_HOLD, d["prefix"]) == end
        assert L.norm_result(back) == L.norm_result(lb)
    # restoring the second 4-5 decision with the wrong prefix would replay the refresh: it diverges
    wrong = F.FullBoardLobby.restore(json.loads(json.dumps(decisions[1]["save"])))
    F.continue_calendar(wrong, REFRESH_HOLD, 0)
    assert L.norm_result(wrong) != L.norm_result(lb)
    d = F.calendar_demo(F.DEMO_SEED, REFRESH_HOLD)
    assert [(r["stage"], r["prefix"], r["identical"]) for r in d["restore_from_each_coach_decision"]] == \
        [("4-5", 0, True), ("4-5", 1, True), ("4-6", 2, True), ("4-7", 3, True), ("5-1", 4, True)]
    assert d["coach_observation"]["gold"] == 55  # 60 at the default decision, less one refresh


def test_a_coach_eliminated_before_5_1_ends_without_a_5_1_decision():
    sp = cal_spec({"seats": {"0": {"hp": 5}}})  # the coach loses 14 HP to seat 1 at 4-5 (HP -9, below seat 7)
    lb, pre, decisions, end = F.play_calendar(sp, F.DEMO_SEED, [])
    assert end == {"kind": "coach_eliminated", "stage": "5-1", "eliminated_at": "4-5", "coach_placement": 8,
                   "prefix": 1}
    assert [(d["stage"], d["prefix"]) for d in decisions] == [("4-5", 0)]  # no decision after elimination
    assert not lb.alive[0] and lb.stage == "5-1" and lb.phase == "planning" and lb.acting_seat() != 0
    assert lb.planning_actions == {i: 0 for i in lb.turn_order}  # stopped as 5-1 planning begins
    d = F.calendar_demo(F.DEMO_SEED, spec=sp)
    assert d["end"]["kind"] == "coach_eliminated" and d["coach_observation"] is None
    assert all(r["identical"] for r in d["restore_from_each_coach_decision"]) and d["replay_log_identical"]
    text = F.render_calendar(d)
    assert "no coach decision: the coach was eliminated at 4-5 (placement 8)" in text
    assert "Coach's 5-1 observation" not in text


def test_a_lobby_that_ends_before_the_stop_stage_is_reported_as_ended():
    lb, _, decisions, end = F.play_calendar(cal_spec(), F.DEMO_SEED, [], stop="6-1")
    assert end["kind"] == "lobby_done" and end["coach_alive"] and lb.done
    assert decisions[-1]["stage"] == "5-1"  # the coach's 5-1 decision was played, then the calendar's cutoff ended it


# ---- publication --------------------------------------------------------------------------------------------------

def test_public_calendar_command():
    p = subprocess.run([sys.executable, "-m", "tft_set19.lobby_full_board", "calendar"], cwd=ROOT,
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert p.stdout.count("standalone digest match") == 8 and "Stopped at 5-1 planning, seat 0 to act" in p.stdout
    assert "not a full match" in p.stdout


@pytest.mark.skipif(not (F.CALENDAR_OUT / "results.json").exists(), reason="calendar example not published")
def test_published_calendar_example_reproduces(demo):
    pub = json.loads((F.CALENDAR_OUT / "results.json").read_text(encoding="utf-8"))
    assert {k: v for k, v in pub.items() if k not in ("schema", "experimental")} == json.loads(json.dumps(demo))
    assert F.render_calendar(demo).rstrip() in (F.CALENDAR_OUT / "report.md").read_text(encoding="utf-8")
