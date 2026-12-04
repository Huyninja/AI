"""Baseline vs varied opponent positioning on the full-board calendar slice (development seeds)."""

import json
import subprocess
import sys

import pytest

from tft_set19 import lobby as L
from tft_set19 import lobby_full_board as F
from tft_set19 import opponent_variation as V

from .conftest import ROOT

FEW = V.SEEDS[:4]


@pytest.fixture(scope="module")
def few():
    return V.compare(FEW)


def test_the_development_mixture_is_labelled_as_a_training_assumption():
    m = V.mixture()
    assert set(m) == {"assumption", "weights"} and "training assumption" in m["assumption"].lower()
    assert "no claim about real player frequencies" in m["assumption"]
    assert V.varied_spec(1).positioning["behavior_seed"] == 1


def test_denominators_add_up_and_the_arms_actually_differ(few):
    assert few["n_seeds"] == 4 and few["n_comparable"] + len(few["unsupported"]) == 4
    assert few["baseline_moves_total"] == 0 and few["moves_total"] > 0 and few["episodes_with_a_move"] >= 1
    assert few["episodes_boards_changed"] >= 1 and few["seat_boards_changed"] >= few["seat_episodes_moved"]
    assert sum(few["assigned"].values()) == few["scripted_seat_episodes"] == 4 * 7
    assert few["fights_compared"] == 4 * 8 and few["conservation_errors"] == 0
    assert few["coach"]["alive_at_5_1"]["baseline"] <= 4
    for r in few["rows"]:
        assert r["comparable"] and r["end"] == {"baseline": "coach_decision", "varied": "coach_decision"}
        assert sorted({m["seat"] for m in r["moves"]}) == r["seats_moved"]
        assert all(r["behaviors"][str(m["seat"])] != "stay" for m in r["moves"])


def test_visible_boards_differ_where_a_seat_moved():
    seed = V.SEEDS[0]
    b, v = V.run(V.baseline_spec(), seed), V.run(V.varied_spec(seed), seed)
    for m in v["moves"]:
        if m["stage"] == "4-5":  # the mover's 4-5 board, as fought, holds the moved unit on its new hex
            units = v["boards"][f"4-5|{m['seat']}"]
            assert any(u["champion"] == m["champion"] and [u["row"], u["col"]] == m["hex"] for u in units)
            assert units != b["boards"][f"4-5|{m['seat']}"]
            assert sorted((u["champion"], u["star"]) for u in units) == \
                sorted((u["champion"], u["star"]) for u in b["boards"][f"4-5|{m['seat']}"])  # same holdings


def test_varied_and_baseline_start_from_the_same_shops_and_holdings():
    for seed in FEW:
        a, b = F.FullBoardLobby(V.baseline_spec(), seed), F.FullBoardLobby(V.varied_spec(seed), seed)
        assert a.rounds_log[0]["opening"] == b.rounds_log[0]["opening"]
        assert a.pool == b.pool and [s.shop for s in a.sessions] == [s.shop for s in b.sessions]
        assert a.observation(0) == b.observation(0)  # the coach's first view is the same in both arms


def test_a_spent_move_turn_does_not_reorder_shop_draws_before_a_changed_fight(few):
    for r in few["rows"]:
        e = r["economy"]
        if e is not None:
            assert e["cause"] == "combat" and e["first_changed_fight_stage"] is not None
    pub = json.loads((V.OUT / "results.json").read_text(encoding="utf-8"))
    assert pub["economy_changed"]["turn"] == []


def test_a_restored_varied_game_reproduces_behaviours_and_outcomes():
    seed = V.SEEDS[1]
    sp = V.varied_spec(seed)
    lb, pre, decisions, end = F.play_calendar(sp, seed, [])
    for d in decisions:
        back = F.FullBoardLobby.restore(json.loads(json.dumps(d["save"])))
        assert F.continue_calendar(back, [], d["prefix"]) == end
        assert L.norm_result(back) == L.norm_result(lb)
    assert L.norm_result(F.replay_log(sp, seed, lb.actions)) == L.norm_result(lb)


def test_the_baseline_arm_is_the_unchanged_calendar_fixture():
    pub = json.loads((F.CALENDAR_OUT / "results.json").read_text(encoding="utf-8"))
    r = V.run(V.baseline_spec(), F.DEMO_SEED)
    assert (r["coach"]["hp"], r["coach"]["gold"]) == (26, 60) == (pub["coach_observation"]["hp"],
                                                                   pub["coach_observation"]["gold"])
    assert r["moves"] == [] and r["behaviors"] == {}


@pytest.mark.skipif(not (V.OUT / "results.json").exists(), reason="variation example not published")
def test_published_comparison_reproduces(few):
    pub = json.loads((V.OUT / "results.json").read_text(encoding="utf-8"))
    assert pub["n_seeds"] == 64 and pub["n_comparable"] + len(pub["unsupported"]) == 64
    assert pub["rows"][:4] == json.loads(json.dumps(few["rows"]))
    report = (V.OUT / "report.md").read_text(encoding="utf-8")
    assert V.render({k: v for k, v in pub.items() if k not in ("schema", "experimental")}).rstrip() in report


def test_public_episode_command():
    p = subprocess.run([sys.executable, "-m", "tft_set19.opponent_variation", "episode", "--seed", "970000"],
                       cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "behaviours: seat 1 front_spread" in p.stdout and "moves: 4-5 seat 1 Annie -> [1, 2]" in p.stdout
    assert p.stdout.count("standalone digest match") == 8
