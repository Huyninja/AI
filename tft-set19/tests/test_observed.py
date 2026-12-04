"""Observed-economy comparison: only fields marked observed at the recorded boundary are compared."""

import json

import pytest

from tft_set19.cli import main
from tft_set19.observed import ObservedError, compare_record

from .conftest import ROOT

RECORD = ROOT / "tests" / "fixtures" / "observed_economy_format_test.json"


def rows():
    return {(r["transition"], r["field"]): r for r in compare_record(json.loads(RECORD.read_text(encoding="utf-8")))["rows"]}


def test_components_and_hud_totals_are_separate_facts():
    r = rows()
    # t1: every component and both HUD totals observed, no other income: all comparable
    assert r[("t1", "interest")]["status"] == "match" and r[("t1", "interest")]["predicted"] == 3
    assert r[("t1", "hud_gold_change vs recorded components")]["status"] == "match"
    assert r[("t1", "hud_gold_change vs model")]["status"] == "match"
    assert r[("t1", "xp_change")]["status"] == "match"
    # t2: only HUD totals observed; components are not inferred from the HUD difference
    for c in ("pvp_win_gold", "interest", "passive_income", "streak_gold"):
        assert r[("t2", c)]["status"] == "not_compared"
    assert r[("t2", "hud_gold_change vs recorded components")]["status"] == "not_compared"
    assert r[("t2", "hud_gold_change vs model")]["status"] == "not_compared"
    # t3: an augment paid gold (other_income observed, non-zero): interest timing unknown, so not compared
    assert r[("t3", "interest")]["status"] == "not_compared"
    assert r[("t3", "passive_income")]["status"] == "mismatch"  # the record says 4; the model says 5
    # t4: streak only inferred, so streak gold is not compared; HUD only half observed
    assert r[("t4", "streak_gold")]["status"] == "not_compared"
    assert r[("t4", "hud_gold_change")]["status"] == "not_compared"


def test_cli_and_schema_check(tmp_path, capsys):
    assert main(["economy-observed", str(RECORD)]) == 0
    assert "Only fields marked observed" in capsys.readouterr().out
    assert main(["economy-observed", str(RECORD), "--fail-on-mismatch"]) == 1
    with pytest.raises(ObservedError):
        compare_record({"schema": "x"})
