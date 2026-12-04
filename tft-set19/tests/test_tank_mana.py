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
    ss, exp = h["self_shield"], T.self_shield_expected()
    assert [x["gain"] for x in ss["baseline"]["hits"]] == pytest.approx(exp)


def test_self_shield_lock_separates_the_breaking_hit_from_the_next_hit():
    ss = T.hand()["self_shield"]
    held, brk, nxt = ss["self_shield_lock"]["hits"]
    assert held["shield_after"] > 0 and held["gain"] == 0  # shield holds: locked
    assert brk["absorbed"] > 0 and brk["shield_after"] == 0 and brk["post"] > brk["absorbed"]
    assert brk["gain"] == pytest.approx(0.07 * 100 + 0.03 * 500)  # after_absorption: the breaking hit gains (22)
    assert nxt["absorbed"] == 0 and nxt["gain"] == pytest.approx(1 + 3 * 100 / 140)
    b_held, b_brk, b_nxt = ss["self_shield_lock/before_absorption"]["hits"]
    assert (b_held["gain"], b_brk["gain"]) == (0, 0) and b_nxt["gain"] == pytest.approx(nxt["gain"])
    assert ss["self_shield_lock"]["event_order"] == "after_absorption"
    with pytest.raises(ValueError):
        T.TankManaFight(load_board(ROOT / "boards" / T.BOARDS["ahri2"]), load_decision(T.DECISION).opponent,
                        load_units(), load_rules(), variant="self_shield_lock", order="simultaneous")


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


def _at_cast_start(w):
    return w["taric_at_ahri_final_cast"]["ahri_cast_start"]


def test_trial_572_threshold_and_variants():
    lb, db = T.ledger(B.LAUNCH, "baseline"), T.ledger(DEC, "baseline")
    assert (lb["winner"], lb["duration"]) == ("red", 30.7692) and (db["winner"], db["duration"]) == ("blue", 25.5)
    assert [c["t"] for c in lb["taric_casts"]] == [9.2308, 23.75] and [c["t"] for c in db["taric_casts"]] == [10.0]
    for v in ("self_shield_lock", "pre_zero"):
        w = T.ledger(B.LAUNCH, v)
        assert (w["winner"], w["duration"], len(w["taric_casts"])) == ("blue", 25.5, 1)
    for v in ("damage_overflow_discarded", "no_cap"):
        assert T.ledger(B.LAUNCH, v)["winner"] == "red"


def test_taric_mana_is_the_engine_state_at_ahris_final_cast():
    """The last positive gain (90.24 at 23.75 s) precedes Taric's own spend at 23.75 s: at Ahri's 25.0 s cast start he
    holds the 0.24 overflow. The snapshot is taken after every earlier event at the same time."""
    lb = T.ledger(B.LAUNCH, "baseline")
    cs = _at_cast_start(lb)
    assert cs["event"] == "ahri_cast_start" and cs["t"] == 25.0 and lb["ahri_casts"][-1] == 25.5
    assert cs["taric"]["mana"] == pytest.approx(0.24) and cs["taric_casts_before"] == [9.2308, 23.75]
    assert cs["same_time_events_before"] == ["attack blue:Ahri2*", "mana blue:Ahri2*", "damage blue:Ahri2*"]
    assert cs["taric"]["mana_blocked_until"] == 25.25 and cs["taric"]["self_shielded"]  # the 25.0 hit gave him nothing
    assert lb["taric_at_ahri_final_cast"]["ahri_cast_resolve"]["taric"]["mana"] == pytest.approx(0.24)
    assert _at_cast_start(T.ledger(B.LAUNCH, "damage_overflow_discarded"))["taric"]["mana"] == 0.0
    d = _at_cast_start(T.ledger(DEC, "baseline"))
    assert d["taric"]["mana"] == pytest.approx(89.894) and d["taric_casts_before"] == [10.0]  # 0.106 short of 90
    assert "taric_mana_before_last_ahri_cast" not in lb


def test_trial_572_shield_break_and_event_order():
    lb = T.ledger(B.LAUNCH, "baseline")
    (b,) = lb["self_shield_breaks"]  # engine: the 25.5 s fox-fire volley breaks the 23.75 s cast's shield
    assert b["break_hit"]["t"] == b["next_hit"]["t"] == 25.5 and b["break_hit"]["gain"] == pytest.approx(1.32)
    for v in T.VERSIONS:  # under the lock Taric never casts a second shield here, so no hit breaks one
        a, z = T.ledger(v, "self_shield_lock"), T.ledger(v, "self_shield_lock", order="before_absorption")
        assert a["self_shield_breaks"] == z["self_shield_breaks"] == []
        assert (a["winner"], a["duration"], _at_cast_start(a)) == (z["winner"], z["duration"], _at_cast_start(z))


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


def test_reduced_run_needs_an_output_directory_outside_the_publication(tmp_path):
    with pytest.raises(SystemExit):
        T.main(["--trials", "5"])
    for alias in (T.OUT, T.OUT / ".." / "tank_mana"):
        with pytest.raises(SystemExit):
            T.main(["--trials", "5", "--out", str(alias)])
    with pytest.raises(SystemExit):
        T.main(["--seed", "2026", "--out", str(T.OUT)])
    res = {"budget": {"trials": 5, "seed": 19, "timing": "live"}}
    with pytest.raises(ValueError, match="refusing"):
        T.write(res, T.OUT)


def test_public_cli_reduced_budget_compares_against_a_matched_baseline(tmp_path):
    import os
    import subprocess
    import sys
    outs = []
    for name in ("a", "b"):
        out = tmp_path / name
        encoding = "cp1252" if name == "a" else "utf-8"
        p = subprocess.run([sys.executable, "-m", "tft_set19.tank_mana", "--trials", "30", "--out", str(out)],
                           cwd=ROOT, capture_output=True, encoding=encoding,
                           env={**os.environ, "PYTHONIOENCODING": encoding})
        assert p.returncode == 0, p.stderr
        assert "30 trials per plan" in p.stdout
        outs.append(((out / "results.json").read_bytes(), (out / "report.md").read_bytes()))
    assert outs[0] == outs[1]  # deterministic: no runtime or other run-to-run field
    res = json.loads(outs[0][0])
    md = outs[0][1].decode("utf-8")
    assert res["experimental"] and res["budget"] == {"trials": 30, "seed": 19, "timing": "live"}
    assert "runtime" not in outs[0][0].decode() and "Runtime" not in md
    ran = [c for c in res["coach"] if not c.get("skipped")]
    assert ran and all(c["baseline"].startswith("computed here") and c["trials"] == 30 for c in ran)
    for c in ran:
        assert c["action_changes"] == sum(r["top"] != r["baseline_top"] for r in c["rows"]) and c["lobbies"] == 19
    # the baseline at 30 trials is the advisor's own no-variant run at the same seed
    base, _ = T.baseline_rows(B.LAUNCH, 30, 19)
    c0 = next(c for c in ran if c["balance"] == B.LAUNCH)
    assert [r["baseline_top"] for r in c0["rows"]] == [r["top"] for r in base]
    assert "30 trials per plan" in md and "20,000 trials" not in md
    total = sum(c["action_changes"] for c in ran)
    assert f"{sum(c['lobbies'] for c in ran if c['variant'] == 'pre_zero')} lobby runs" in md and total >= 0


def test_worked_replay_commands_execute_the_exact_recorded_variants(capsys):
    import shlex
    for variants in T.worked().values():
        for row in variants.values():
            prefix = ["python", "-m", "tft_set19.tank_mana"]
            command = shlex.split(row["command"])
            assert command[:len(prefix)] == prefix
            assert T.main(command[len(prefix):]) == 0
            assert json.loads(capsys.readouterr().out) == row


def test_evidence_records_each_component_separately():
    ev = json.loads(T.EVIDENCE.read_text(encoding="utf-8"))
    names = [c["component"] for c in ev["components"]]
    assert len(names) == len(set(names)) == 8
    for c in ev["components"]:
        assert c["applies_from"] and c["status"] and all(q["source"] in ev["sources"] for q in c["quotes"])
    comp = {c["component"]: c for c in ev["components"]}
    pre = comp["pre-mitigation rate 1%"]
    assert pre["status"].startswith("historical Riot") and pre["applies_from"].startswith("2021-04-27")
    assert any(q["source"] == "riot_11_9" and "1% pre-mitigation and 7% post-mitigation" in q["text"]
               for q in pre["quotes"])
    assert ev["sources"]["riot_11_9"]["published"].startswith("2021-04-27")
    assert [h["rate"] for h in comp["post-mitigation rate 3%"]["history"]] == ["7%", "5%", "3%"]
    assert ev["sources"]["riot_16_1"]["url"].endswith("/teamfight-tactics-patch-16-1/")
    lock = comp["mana lock while self-shielded"]
    assert "NOT implemented" in lock["engine"] and ev["footage"]["status"] == "unavailable"
    tf = ev["sources"]["tftflow_taric"]
    assert "third-party" in tf["confidence"] and "not fetched" in tf["verification"]
    assert "Riot" not in lock["status"].split(";")[1]  # the Set 19 lead is not Riot confirmation
    assert "community only" not in json.dumps(pre)


@pytest.mark.skipif(not (T.OUT / "results.json").exists(), reason="tank-mana run not published")
def test_published_tank_mana_reproduces_its_deterministic_parts():
    pub = json.loads((T.OUT / "results.json").read_text(encoding="utf-8"))
    assert pub["budget"] == {"trials": 20_000, "seed": 19, "timing": "live"} and "runtime_seconds" not in pub
    fresh = json.loads(json.dumps({"hand": T.hand(), "worked": T.worked()}))
    assert pub["hand"] == fresh["hand"] and pub["worked"] == fresh["worked"]
    assert (T.OUT / "report.md").read_text(encoding="utf-8") == T.render(pub)
    base = {v: pub["sweep"][v]["baseline"] for v in T.VERSIONS}
    # the baseline sweep agrees with the published balance comparison's fight counts at seed 19
    bc = json.loads((ROOT / "examples" / "balance_2026_12_02" / "results.json").read_text(encoding="utf-8"))
    cells = bc["mechanism"]["cells"]
    dec_wins = cells["unchanged win"] + sum(n for k, n in cells.items() if k.startswith("loss->win"))
    launch_wins = cells["unchanged win"] + sum(n for k, n in cells.items() if k.startswith("win->loss"))
    assert base[B.LAUNCH]["ahri2"]["wins"] == launch_wins and base[DEC]["ahri2"]["wins"] == dec_wins
    for c in pub["coach"]:
        assert c.get("skipped") or (c["lobbies"] == 19 and c["baseline"] == "published" and c["trials"] == 20_000)
    # matched fight winners and coach actions are reported separately: overflow flips fights, not actions
    flips = {var: sum(x["win_to_loss"] + x["loss_to_win"] for v in T.VERSIONS for x in pub["sweep"][v][var].values())
             for var in T.VARIANTS}
    assert flips["damage_overflow_discarded"] == 92 and flips["no_cap"] == 0
    assert sum(x["fights_changed"] for s in pub["order_sensitivity"].values() for x in s.values()) >= 0
