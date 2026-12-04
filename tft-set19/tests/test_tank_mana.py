"""Tank mana from damage taken: hand example in both engines, the trial-572 threshold, experimental variants."""

import json

import pytest

from tft_set19 import balance as B
from tft_set19 import tank_mana as T
from tft_set19.advisor import FightCache, load_decision, run_decision
from tft_set19.combat import sim
from tft_set19.combat.board import load_board
from tft_set19.combat.data import load_rules, load_units

from .conftest import ROOT

DEC = "19.1-2026-12-02"


def test_hand_example_matches_both_engines():
    h = T.hand()
    exp, core, flex = h["expected"], h["core"]["baseline"], h["flex2"]
    gains = [r["gain"] for r in core["rows"]]
    assert gains == pytest.approx([1 + 3 * 100 / 140, 1 + 3 * 100 / 140, 42.5, 6 + 3 * 600 / 140, 0.0])
    assert gains[0] == gains[1]  # a hit into a shield gives the same mana: post-mitigation is counted before absorption
    assert core["rows"][1]["absorbed"] == 50.0 and core["rows"][1]["hp"] == pytest.approx(exp[1]["hp"])
    assert [(r["gain"], r["hp"]) for r in flex["rows"]] == [(r["gain"], r["hp"]) for r in core["rows"]]
    assert core["overflow_after_cast_start"] == pytest.approx(97.642857 - 90) and core["gain_during_cast"] == 0
    assert h["core"]["damage_overflow_discarded"]["overflow_after_cast_start"] == 0
    assert h["core"]["pre_zero"]["rows"][2]["gain"] == pytest.approx(3 * 1500 / 140)
    assert h["core"]["no_cap"]["rows"][2]["gain"] == pytest.approx(15 + 3 * 1500 / 140)
    ss = h["self_shield"]
    assert ss["baseline"]["mana_after_three_hits"] == pytest.approx(3 * (1 + 3 * 100 / 140))
    assert ss["self_shield_lock"]["mana_after_three_hits"] == 0 and ss["self_shield_lock"]["shield_left"] > 0


def test_baseline_variant_is_the_unmodified_engine():
    dec = load_decision(T.DECISION)
    board = load_board(ROOT / "boards" / T.BOARDS["ahri2"])
    units, rules = load_units(), load_rules().with_timing_profile("live")
    for k in (0, 572, 1999):
        a = sim.run_fight(board, dec.opponent, units, rules, seed=19, trial=k, trace=True)
        b = T.TankManaFight(board, dec.opponent, units, rules, seed=19, trial=k, trace=True, variant="baseline").run()
        assert (a.winner, a.duration, a.trace) == (b.winner, b.duration, b.trace)
    with pytest.raises(ValueError):
        T.TankManaFight(board, dec.opponent, units, rules, variant="half_rate")


def test_trial_572_threshold_and_variants():
    lb, db = T.ledger(B.LAUNCH, "baseline"), T.ledger(DEC, "baseline")
    assert (lb["winner"], lb["duration"]) == ("red", 30.7692) and (db["winner"], db["duration"]) == ("blue", 25.5)
    assert [c["t"] for c in lb["taric_casts"]] == [9.2308, 23.75] and [c["t"] for c in db["taric_casts"]] == [10.0]
    assert db["taric_mana_before_last_ahri_cast"] == pytest.approx(89.894)  # 0.106 short of Taric's 90
    for v in ("self_shield_lock", "pre_zero"):
        w = T.ledger(B.LAUNCH, v)
        assert (w["winner"], w["duration"], len(w["taric_casts"])) == ("blue", 25.5, 1)
    for v in ("damage_overflow_discarded", "no_cap"):
        assert T.ledger(B.LAUNCH, v)["winner"] == "red"


def test_advisor_variant_is_keyed_and_launch_output_unchanged():
    dec = load_decision(T.DECISION)
    kw = dict(trials=120, seed=19, variants=["g20_held0"], timing_profile="live", keep_cache=True)
    a, b = run_decision(dec, **kw), run_decision(dec, fight_variant="self_shield_lock", **kw)
    ca, cb = a.pop("_cache"), b.pop("_cache")
    assert "tank_mana_variant" not in a and b["tank_mana_variant"] == "self_shield_lock"
    assert ca.profile != cb.profile and cb.profile[-1] == "tank_mana:self_shield_lock"
    assert set(ca.cache).isdisjoint(cb.cache)
    assert a["variants"][0]["_per_trial"]["R"]["gold"] == b["variants"][0]["_per_trial"]["R"]["gold"]
    assert FightCache(dec, load_units(), load_rules(), 19).profile == ("original", B.identity()["balance_sha256"])


def test_reduced_run_needs_an_output_directory(tmp_path):
    with pytest.raises(SystemExit):
        T.main(["--trials", "5"])
    assert T.main(["--trials", "20", "--out", str(tmp_path)]) == 0
    res = json.loads((tmp_path / "results.json").read_text())
    assert res["experimental"] is True and res["budget"]["trials"] == 20


def test_evidence_records_each_component_separately():
    ev = json.loads(T.EVIDENCE.read_text(encoding="utf-8"))
    names = [c["component"] for c in ev["components"]]
    assert len(names) == len(set(names)) == 8
    for c in ev["components"]:
        assert c["applies_from"] and c["status"] and all(q["source"] in ev["sources"] for q in c["quotes"])
    lock = next(c for c in ev["components"] if c["component"] == "mana lock while self-shielded")
    assert "NOT implemented" in lock["engine"] and ev["footage"]["status"] == "unavailable"


@pytest.mark.skipif(not (T.OUT / "results.json").exists(), reason="tank-mana run not published")
def test_published_tank_mana_reproduces_its_deterministic_parts():
    pub = json.loads((T.OUT / "results.json").read_text(encoding="utf-8"))
    assert pub["budget"] == {"trials": 20_000, "seed": 19, "timing": "live"}
    fresh = json.loads(json.dumps({"hand": T.hand(), "worked": {v: {x: T.ledger(v, x) for x in T.VARIANTS}
                                                                for v in T.VERSIONS}}))
    assert pub["hand"] == fresh["hand"] and pub["worked"] == fresh["worked"]
    base = {v: pub["sweep"][v]["baseline"] for v in T.VERSIONS}
    # the baseline sweep agrees with the published balance comparison's fight counts at seed 19
    bc = json.loads((ROOT / "examples" / "balance_2026_12_02" / "results.json").read_text(encoding="utf-8"))
    cells = bc["mechanism"]["cells"]
    dec_wins = cells["unchanged win"] + sum(n for k, n in cells.items() if k.startswith("loss->win"))
    launch_wins = cells["unchanged win"] + sum(n for k, n in cells.items() if k.startswith("win->loss"))
    assert base[B.LAUNCH]["ahri2"]["wins"] == launch_wins and base[DEC]["ahri2"]["wins"] == dec_wins
    for c in pub["coach"]:
        assert c.get("skipped") or c["lobbies"] == 19
