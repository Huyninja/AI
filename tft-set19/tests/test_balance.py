"""Dated balance versions: 19.1 launch vs the December 2 Ahri fox-fire change (balance-only, launch untouched)."""

import json

import pytest

from tft_set19 import balance as B
from tft_set19 import balance_compare as C
from tft_set19.advisor import load_decision, render, run_decision
from tft_set19.cli import main
from tft_set19.combat.data import load_units

from .conftest import ROOT

DEC = "19.1-2026-12-02"
TARIC3 = ROOT / "decisions" / "ahri_third_copy_vs_taric3.json"
PUBLISHED = ROOT / "examples" / "balance_2026_12_02" / "results.json"


def test_launch_is_the_identity_overlay():
    u = load_units()
    assert B.versions() == (B.LAUNCH, DEC) and B.document()["default"] == B.LAUNCH
    assert B.apply(u, B.LAUNCH) is u and B.apply(u) is u
    assert B.stamp(B.LAUNCH) == {} and B.stamp(DEC) == B.identity(DEC)
    with pytest.raises(B.BalanceError):
        B.identity("19.1-2026-12-03")
    with pytest.raises(B.BalanceError):
        B.stamp("live")


def test_december_changes_ahri_foxfire_only_and_keeps_3_star_and_heart():
    u = load_units()
    d = B.apply(u, DEC)
    assert u["DA_19_Ahri"].ability_params["foxfire_damage"] == [28, 42, 400]  # input never mutated
    assert d["DA_19_Ahri"].ability_params["foxfire_damage"] == [27, 40, 400]
    assert d["DA_19_Ahri"].ability_params["heart_damage"] == u["DA_19_Ahri"].ability_params["heart_damage"]
    chk = C.overlay_check()
    assert [(x["unit"], x["field"]) for x in chk["template_differences"]] == [
        ("DA_19_Ahri", "ability_params.foxfire_damage")]
    star3 = B.changes(DEC)["DA_19_Ahri"]["ability.params.foxfire_damage"]["stars"]["3"]
    assert star3["status"] == "launch_value_retained" and star3["value"] == star3["was"] == 400
    a, b = B.identity(B.LAUNCH), B.identity(DEC)
    assert a["balance_sha256"] != b["balance_sha256"] and B.identity(DEC) == b


def test_overlay_refuses_to_stack_on_edited_data():
    import dataclasses
    u = load_units()
    t = u["DA_19_Ahri"]
    edited = {**u, "DA_19_Ahri": dataclasses.replace(t, ability_params={**t.ability_params,
                                                                       "foxfire_damage": [27, 40, 400]})}
    with pytest.raises(B.BalanceError, match="written against"):
        B.apply(edited, DEC)


def test_hand_delta_matches_the_trace_for_1_and_2_star():
    h = C.hand()
    rows = {r["star"]: r for r in h["ordinary"]}
    # Karthus 2-star, 30 MR: post = raw / 1.3; first cast launches 6 fox-fires
    assert rows[1]["raw"] == {B.LAUNCH: 28.0, DEC: 27.0} and rows[2]["raw"] == {B.LAUNCH: 42.0, DEC: 40.0}
    assert rows[1]["delta_per_foxfire_post"] == pytest.approx(1 / 1.3)
    assert rows[1]["delta_first_cast_post"] == pytest.approx(6 / 1.3)
    assert rows[2]["delta_per_foxfire_post"] == pytest.approx(2 / 1.3)
    assert rows[2]["delta_first_cast_post"] == pytest.approx(12 / 1.3)
    for r in rows.values():
        assert r["trace_matches_hand"] and r["foxfires_first_cast"] == 6
        assert r["hp_after_first_cast"][DEC] - r["hp_after_first_cast"][B.LAUNCH] == pytest.approx(
            r["delta_first_cast_post"], abs=0.002)
    flow = {f["star"]: f for f in h["flow"]}
    assert flow[2]["heart_raw"] == {B.LAUNCH: 350.0, DEC: 350.0}
    assert flow[1]["heart_raw"] == {B.LAUNCH: 235.0, DEC: 235.0}
    assert flow[2]["split_foxfire_raw"] == {B.LAUNCH: [42.0], DEC: [40.0]}
    assert flow[1]["split_foxfire_raw"] == {B.LAUNCH: [28.0], DEC: [27.0]}


def test_control_boards_without_ahri_are_identical():
    rows = C.control()
    assert rows and all(r["identical"] for r in rows)


def test_replays_diverge_first_at_ahris_first_cast():
    for spec in C.REPLAYS:
        r = C.replay(spec)
        fd = r["first_divergent_event"]
        assert fd["launch"]["kind"] == "ability" and fd["launch"]["per_hit"] == 42.0 and fd["december"]["per_hit"] == 40.0
        assert {k: v for k, v in fd["launch"].items() if k != "per_hit"} == \
               {k: v for k, v in fd["december"].items() if k != "per_hit"}
    k3 = C.replay(C.REPLAYS[0])
    assert k3[B.LAUNCH]["units"]["red:Karthus3*"]["hp"] == 302.0  # the README tie trace, unchanged at launch


def test_combat_cli_balance_flag(tmp_path, capsys):
    blue, red = str(ROOT / "boards" / "blue_taric1_ahri1.json"), str(ROOT / "boards" / "red_karthus2.json")
    for v in (B.LAUNCH, DEC):
        p = tmp_path / f"{v}.json"
        args = ["fight", blue, red, "--no-crit", "--trace-json", str(p)] + ([] if v == B.LAUNCH else ["--balance", v])
        assert main(args) == 0
        out = capsys.readouterr().out
        doc = json.loads(p.read_text())
        if v == B.LAUNCH:
            assert "balance" not in out.split("\n")[1] and "balance" not in doc
        else:
            assert f"balance {DEC} (effective 2026-12-02" in out and doc["balance"] == DEC
            assert doc["balance_sha256"] == B.identity(DEC)["balance_sha256"]
        hits = {e["raw"] for e in doc["trace"] if e.get("source") == "fox-fire"}
        assert hits == ({28.0} if v == B.LAUNCH else {27.0})
    m = str(ROOT / "matchups" / "ahri_upgrade_vs_karthus2.json")
    for v in (B.LAUNCH, DEC):
        p = tmp_path / f"up_{v}.json"
        assert main(["upgrade", m, "--trials", "3", "--no-sensitivity", "--json", str(p), "--balance", v]) == 0
        doc = json.loads(p.read_text())
        assert doc.get("balance") == (None if v == B.LAUNCH else DEC)
    capsys.readouterr()


def test_advisor_keys_cache_and_output_by_balance():
    dec = load_decision(TARIC3)
    kw = dict(trials=150, seed=19, variants=["g20_held0"], timing_profile="live", keep_cache=True)
    old = run_decision(dec, trials=150, seed=19, variants=["g20_held0"], timing_profile="live")
    la, de = run_decision(dec, balance=B.LAUNCH, **kw), run_decision(dec, balance=DEC, **kw)
    ca, cd = la.pop("_cache"), de.pop("_cache")
    assert ca.profile != cd.profile and ca.profile[0] == cd.profile[0] == "live"
    assert {k for k in ca.cache} & {k for k in cd.cache} == set()  # entries can never be shared across versions
    strip = lambda r: json.dumps({k: v for k, v in r.items() if "runtime" not in k}, sort_keys=True, default=str)
    old["variants"][0].pop("runtime_seconds"); la["variants"][0].pop("runtime_seconds")
    assert strip(old) == strip(la) and "balance" not in la  # launch output unchanged by the new option
    assert de["balance"] == DEC and de["balance_sha256"] == B.identity(DEC)["balance_sha256"]
    assert f"balance {DEC} |" in render(de) and "balance " not in render(la).split("Run       :")[1].split("\n")[0]
    # both versions play the same shops: the comparison is paired
    assert la["variants"][0]["_per_trial"]["R"]["gold"] == de["variants"][0]["_per_trial"]["R"]["gold"]


def test_advise_cli_balance_flag(tmp_path, capsys):
    out = tmp_path / "a.json"
    assert main(["advise", str(TARIC3), "--trials", "100", "--variant", "g20_held0", "--timing-profile", "live",
                 "--balance", DEC, "--json", str(out)]) == 0
    assert f"balance {DEC}" in capsys.readouterr().out
    assert json.loads(out.read_text())["balance"] == DEC


def test_quick_comparison_runs(tmp_path):
    assert C.main(["--quick", "--out", str(tmp_path)]) == 0
    res = json.loads((tmp_path / "results.json").read_text())
    assert res["budget"] == {"quick": True} and (tmp_path / "report.md").exists()
    with pytest.raises(SystemExit):
        C.main(["--quick"])  # never overwrite the published full-budget directory


@pytest.mark.skipif(not PUBLISHED.exists(), reason="published comparison not generated")
def test_published_comparison_reproduces_its_deterministic_parts():
    pub = json.loads(PUBLISHED.read_text())
    fresh = json.loads(json.dumps({"overlay": C.overlay_check(), "hand": C.hand(), "control": C.control(),
                                   "replays": [C.replay(r) for r in C.REPLAYS]}))
    for k, v in fresh.items():
        assert pub[k] == v, k
    assert pub["budget"] == {"quick": False}
    assert [u["arms"]["1"]["trials"] for u in pub["upgrades"]] == [2000] * 3
    adv = {(a["decision"], a["seed"]): a for a in pub["advisor"]}
    assert set(adv) == {(f"decisions/{d}.json", s) for d in C.DECISIONS for s in (19, 2026)}
    lobbies = {f"decisions/{d}.json": len(load_decision(ROOT / "decisions" / f"{d}.json").variants) for d in C.DECISIONS}
    assert lobbies == {"decisions/ahri_third_copy_vs_taric3.json": 19,
                       "decisions/ahri_third_copy_control_vs_neeko2.json": 6}
    for a in adv.values():
        assert a["trials_per_plan"] == 20_000 and a["lobbies"] == len(a["rows"]) == lobbies[a["decision"]]
        assert a["flipped"] == sum(r["flipped"] for r in a["rows"])
    mc = pub["mechanism"]["cells"]
    assert all("one fewer" in k for k in mc if k.startswith("loss->win"))
