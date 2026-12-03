from copy import deepcopy
from math import log, sqrt

import pytest

from tft_set19.comp_tournament import certify, render


def counts(blue, red, draws=0, missing=0):
    return {"blue": blue, "red": red, "draw": draws, "unresolved": missing}


def pair(a, b, a_wins, n=1024):
    return {"a": a, "b": b, "ab": counts(a_wins, n - a_wins),
            "ba": counts(n - a_wins, a_wins)}


def matrix(rows, ids=("A", "B", "C"), n=1024):
    return {"schema": "tft-matchup-matrix/v1", "archive": [{"id": i} for i in ids],
            "seeds": n, "pairs": rows}


def test_winner_requires_every_opponent_and_sweep_requires_every_fight():
    rows = [pair("A", "B", 800), pair("A", "C", 1024), pair("B", "C", 700)]
    result = certify(matrix(rows))
    assert result["champions"] == ["A"] and not result["perfect_sweeps"]
    assert result["status"] == "certified"
    assert result["simultaneous_radius"] == pytest.approx(sqrt(log(2*6/0.05)/(2*1024)))
    assert result["standings"]["A"]["worst_opponents"] == ["B"]
    assert "78.12%" in render(result)
    rows[0] = pair("A", "B", 1024)
    assert certify(matrix(rows))["perfect_sweeps"] == ["A"]


def test_counter_cycle_rules_out_high_average_contender():
    r = certify(matrix([pair("A", "B", 1024), pair("A", "C", 400), pair("B", "C", 850)]))
    assert r["status"] == "all_ruled_out" and r["champions"] == []
    assert r["standings"]["A"]["ruled_out_by"] == ["C"]


def test_blue_side_winning_every_time_is_even_and_inconclusive():
    ab = {"a": "A", "b": "B", "ab": counts(1024, 0), "ba": counts(1024, 0)}
    r = certify(matrix([ab], ("A", "B")))
    assert r["standings"]["A"]["worst_rate"] == r["standings"]["B"]["worst_rate"] == .5
    assert r["status"] == "inconclusive" and r["perfect_sweeps"] == []


def test_draws_are_nonwins_but_unsupported_results_block_a_title():
    ab = {"a": "A", "b": "B", "ab": counts(0, 0, 1024), "ba": counts(0, 0, 1024)}
    m = matrix([ab], ("A", "B"))
    assert certify(m)["status"] == "all_ruled_out"
    missing = deepcopy(m)
    missing["pairs"][0]["ab"] = counts(0, 0, 1023, 1)
    r = certify(missing)
    assert r["status"] == "incomplete" and r["unresolved"] == 1
    assert r["standings"]["A"]["opponents"]["B"]["win_rate"] is None


def test_missing_matchup_or_lone_board_cannot_be_called_best():
    assert certify(matrix([pair("A", "B", 1024)]))["status"] == "incomplete"
    assert certify(matrix([], ("A",)))["champions"] == []


@pytest.mark.parametrize("rows", [
    [pair("A", "B", 512), pair("B", "A", 512)], [pair("A", "A", 100)],
    [pair("C", "D", 512)], [pair("A", "B", -1)], [pair("A", "B", 5, 10)]])
def test_invalid_counts_and_duplicate_pairs_raise(rows):
    with pytest.raises(ValueError):
        certify(matrix(rows))
