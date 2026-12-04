import json

from tft_set19.cli import main

from .conftest import MIDGAME, TIBBERS, TINY_RULESET, TINY_SCENARIO


def test_compare_runs_all_variants_and_writes_json(tmp_path, capsys):
    out = tmp_path / "r.json"
    assert main(["compare", str(MIDGAME), "--trials", "400", "--seed", "3", "--json", str(out)]) == 0
    text = capsys.readouterr().out
    for s in ("patch 19.1", "Data Dragon 16.23.1", "seed 3", "400 trials", "A_roll7_ahri", "B_save_lvl8_ahri",
              "C_roll7_syndra", "ahri_contested", "95% CI", "FIXTURE", "Combat is not simulated",
              "Mechanics overrides : none", "assumption", "1/160"):
        assert s in text, s
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["seed"] == 3 and res["trials_per_run"] == 400 and res["patch"] == "19.1"
    names = [v["name"] for v in res["variants"]]
    assert names == ["base", "ahri_contested"]
    run = res["variants"][0]["branches"][0]["runs"][0]
    assert run["trials"] == 400 and 0 <= run["p_bought"] <= 1 and run["runtime_seconds"] >= 0


def test_compare_with_enemy_holdings_edit(capsys):
    assert main(["compare", str(MIDGAME), "--trials", "200", "--variant", "base",
                 "--add-opponents-held", "DA_19_Ahri=4", "--branch", "A_roll7_ahri"]) == 0
    text = capsys.readouterr().out
    assert "opponents_held[DA_19_Ahri] += 4" in text and "Ahri 4" in text
    assert "C_roll7_syndra" not in text.split("Why the targets")[0].split("branch ")[-1]


def test_invalid_edit_is_reported_not_crashed(capsys):
    assert main(["compare", str(MIDGAME), "--trials", "10", "--set-opponents-held", "DA_19_Ahri=11"]) == 2
    assert "invalid" in capsys.readouterr().err


def test_tibbers_scenario_reports_explanations(capsys):
    assert main(["compare", str(TIBBERS), "--trials", "100"]) == 0
    text = capsys.readouterr().out
    assert "UNRESOLVED" in text and "sold_out_guarantee" in text and "NOT RUN" in text


def test_validate_odds_exact_coverage(capsys):
    assert main(["validate", str(MIDGAME)]) == 0
    assert "94 champion IDs" in capsys.readouterr().out
    assert main(["odds", "--champion", "DA_19_Ahri"]) == 0
    text = capsys.readouterr().out
    assert "level 7: P(DA_19_Ahri) = 1/130" in text and "level 8: P(DA_19_Ahri) = 3/130" in text
    assert main(["exact", str(TINY_SCENARIO), "--branch", "level_then_roll"]) == 0
    assert "p_bought       51/100" in capsys.readouterr().out
    assert main(["validate", "--ruleset", str(TINY_RULESET)]) == 0
    assert main(["coverage"]) == 0
    assert "Tibbers quest" in capsys.readouterr().out
