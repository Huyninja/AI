"""The v3 data interface: encoder, action sets, aliases, hidden-state invariance, shards and manifest."""

import copy
import json
import shutil

import pytest

from tft_set19 import coach_collect_v3 as C
from tft_set19 import coach_data_v3 as D
from tft_set19 import coach_lab as lab
from tft_set19 import paired_policy
from tft_set19.lobby import Lobby, load_lobby
from tft_set19.planning_checkpoint import reach

from .conftest import ROOT

EX = ROOT / "starts" / "examples"


def first_view(path, seed=0):
    lb = Lobby(load_lobby(path), seed)
    return lb.observation(lb.advance())


@pytest.fixture()
def tmp_examples(tmp_path):
    shutil.copytree(EX / "support", tmp_path / "support")
    shutil.copytree(EX / "fixtures", tmp_path / "fixtures")
    return tmp_path


def rewrite(path, fn, new=None):
    doc = json.loads(path.read_text(encoding="utf-8"))
    fn(doc)
    out = new or path
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return out


def test_feature_names_match_the_vector_and_reuse_paired_features():
    obs = first_view(EX / "fixtures" / "dev-020.json")
    enc = D.encode("4-5", obs)
    names = D.feature_names()
    assert len(names) == len(enc["x"]) == 58
    assert enc["x"][:50] == paired_policy.features(obs)
    assert names[0]["name"] == "hp" and enc["x"][0] == obs["hp"] / 100
    assert [n["name"] for n in names[50:]][:2] == ["stage_is_5_1", "item.profile_active"]
    assert json.loads(json.dumps(enc)) == enc  # JSON compatible


def test_opening_mask_reference_and_illegal_switches():
    enc = D.encode("4-5", first_view(EX / "fixtures" / "dev-020.json"))
    assert enc["mask"] == [1] * 6 and D.ACTIONS["4-5"][enc["reference"]] == "switch_now"
    obs = first_view(EX / "fixtures" / "dev-026.json")
    enc = D.encode("4-5", obs)
    a = D.arms("4-5", obs)
    assert enc["mask"] == [1, 1, 1, 0, 0, 0] and D.ACTIONS["4-5"][enc["reference"]] == "keep_now"
    assert a["illegal"] == ["switch_free", "switch_now", "switch_later"] and a["alias_of"] == {}


def test_history_is_required_at_5_1_and_forbidden_at_4_5():
    obs = first_view(EX / "fixtures" / "dev-020.json")
    with pytest.raises(ValueError, match="no history"):
        D.encode("4-5", obs, ("keep_free", "DA_Karthus19"))
    cp = reach(load_lobby(EX / "fixtures" / "dev-020.json"), 0, "keep_later", "DA_Karthus19")
    with pytest.raises(ValueError, match="history"):
        D.encode("5-1", cp.observation)
    with pytest.raises(ValueError, match="not 5-1"):
        D.encode("5-1", obs, ("keep_later", "DA_Karthus19"))
    enc = D.encode("5-1", cp.observation, ("keep_later", "DA_Karthus19"))
    assert enc["reference"] == 0 and enc["mask"][0] == 1 and enc["x"][50] == 1


def test_complete_target_aliases_the_opening_timings_by_construction(tmp_examples):
    """With three copies of the target, keep_free/now/later build the same controller from 4-5 on (rolling,
    locking and target buying are disabled once the target is complete), so they alias. The opening games
    are identical move for move; that is a check of the construction, not its justification."""
    def complete(doc):
        h = doc["seats"][0]["holdings"]
        for u in h:
            if u["champion"] == "DA_Karthus19":
                u["star"] = 2
    fx = rewrite(tmp_examples / "fixtures" / "dev-020.json", complete, tmp_examples / "fixtures" / "k2.json")
    spec = load_lobby(fx)
    obs = first_view(fx)
    a = D.arms("4-5", obs)
    assert a["alias_of"] == {"keep_now": "keep_free", "keep_later": "keep_free"}
    enc = D.encode("4-5", obs)
    assert enc["mask"][:3] == [1, 0, 0]
    games = [Lobby(spec, 0).run(lab.controller(p, "DA_Karthus19")).actions for p in ("keep_free", "keep_now", "keep_later")]
    assert games[0] == games[1] == games[2]


def test_shared_first_move_is_not_an_alias():
    """On dev-020 at 4-5 the three keep timings all start by buying the same offer, yet they differ in their
    roll window, so they stay three canonical actions with their own labels. At 5-1, continue after a
    keep_later opening is the 5-1 roll controller for Karthus, so keep_roll is its alias; Ahri 2* is already
    complete, so switch_roll aliases switch_free."""
    obs = first_view(EX / "fixtures" / "dev-020.json")
    a = D.arms("4-5", obs)
    first = {k: lab.controller(v["plan"], v["target"])(obs) for k, v in a["canonical"].items()}
    assert first["keep_free"] == first["keep_now"] == first["keep_later"] and first["keep_free"]["type"] == "buy"
    assert a["alias_of"] == {} and D.encode("4-5", obs)["mask"] == [1] * 6
    cp = reach(load_lobby(EX / "fixtures" / "dev-020.json"), 0, "keep_later", "DA_Karthus19")
    a = D.arms("5-1", cp.observation, ("keep_later", "DA_Karthus19"))
    assert a["alias_of"] == {"keep_roll": "continue", "switch_roll": "switch_free"}
    assert set(a["canonical"]) == {"continue", "keep_free", "switch_free"}


def test_encode_ignores_hidden_state_future_outcomes_and_ids(tmp_examples):
    """Another seat's private shop, every future round input and the fixture's name and file give the same
    encoding for the same player view, at 4-5 and at 5-1."""
    src = tmp_examples / "fixtures" / "dev-020.json"
    base45 = D.encode("4-5", first_view(src))
    spec = load_lobby(src)
    cp = reach(spec, 0, "keep_later", "DA_Karthus19")
    base51 = D.encode("5-1", cp.observation, ("keep_later", "DA_Karthus19"))

    def future(doc):  # 5-4 selection and 5-7 PvE happen after the 5-1 decision
        for stage in ("5-4", "5-7"):
            for seat in doc["scenario_outcomes"][stage]["seats"].values():
                seat.clear()
                seat.update({"champion": None} if stage == "5-4" else {"result": "loss", "hp_loss": 20, "rewards": {}})
    fut = rewrite(src, future, tmp_examples / "fixtures" / "future.json")
    assert D.encode("4-5", first_view(fut)) == base45
    cp2 = reach(load_lobby(fut), 0, "keep_later", "DA_Karthus19")
    assert D.encode("5-1", cp2.observation, ("keep_later", "DA_Karthus19")) == base51

    def ident(doc):
        doc["name"], doc["description"] = "renamed", "another id"
    ren = rewrite(src, ident, tmp_examples / "fixtures" / "zzz-999.json")
    assert D.encode("4-5", first_view(ren)) == base45

    def hidden(doc):  # seat 5 acts after the coach at 4-5; give it a different opening shop
        shop = doc["seats"][5].get("shop")
        doc["seats"][5]["shop"] = ["DA_Jax19"] + (shop[1:] if shop else [None] * 4)
    hid = rewrite(src, hidden, tmp_examples / "fixtures" / "hidden.json")
    assert Lobby(load_lobby(hid), 0).sessions[5].shop != Lobby(spec, 0).sessions[5].shop
    assert D.encode("4-5", first_view(hid)) == base45


def test_sample_shard_rows_are_consistent_and_checksummed(tmp_path):
    m = C.sample(tmp_path)
    assert m["shards_complete"] == 2 and m["totals"]["rows_4_5"] == 4 and m["totals"]["rows_5_1"] >= 4
    seen_alias = seen_illegal = False
    for row, prov in C.iter_rows(tmp_path):
        order = D.ACTIONS[row["stage"]]
        assert set(row) == {"stage", "x", "mask", "reference", "alive"}
        assert row["mask"][row["reference"]] == 1
        for k, a in enumerate(order):
            assert (row["alive"][k] is None) == (row["mask"][k] == 0)
            if row["mask"][k] == 0:
                assert (a in prov["illegal"]) != (a in prov["alias_of"])  # illegal and alias never mixed
            if a in prov["alias_of"]:
                assert row["mask"][order.index(prov["alias_of"][a])] == 1
        seen_alias |= bool(prov["alias_of"])
        seen_illegal |= bool(prov["illegal"])
        assert prov["row_id"].startswith(prov["start"] + "|")
        assert "start" not in row and "seed" not in row
    assert seen_alias and seen_illegal
    again = C.sample(tmp_path)  # cached shards are reused unchanged
    assert again["digest"] == m["digest"]


def test_interrupted_or_incompatible_shards_are_excluded(tmp_path):
    m = C.sample(tmp_path)
    p = tmp_path / m["shards"][0]["path"]
    p.write_bytes(p.read_bytes()[:40])  # truncated by an interrupted write
    starts = [{"id": sid, "family": "example", "split": "sample", "profile": "parent", "exposure": "none",
               "state_hash": "x", "fixture": str(ROOT / rel)} for sid, rel in C.SAMPLE]
    m2 = C.write_manifest(tmp_path, starts, [0, 1])
    assert m2["shards_complete"] == 0 and len(m2["missing"]) == 2  # wrong signature and a broken file
    m3 = C.sample(tmp_path)
    assert m3["shards_complete"] == 2 and m3["digest"] == m["digest"]


def test_published_schema_file_matches_the_code():
    doc = json.loads((ROOT / "coach_data_v3" / "schema.json").read_text(encoding="utf-8"))
    assert doc == D.schema()
    assert [f["name"] for f in doc["features"]] == [f["name"] for f in D.feature_names()]


@pytest.mark.parametrize("split,starts,seeds", [("train", 192, 12), ("validation", 48, 12)])
def test_published_split_data_is_complete_current_and_consistent(split, starts, seeds):
    """Catches: a truncated or edited shard, data collected by an older simulator (regenerate with
    `python -m tft_set19.coach_collect_v3 collect --split <split>`), a masked action with a label, or a
    control-group row holding a Belt."""
    out = ROOT / "coach_data_v3" / split
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert m["shards_complete"] == starts and not m["missing"] and len(m["seeds"]) == seeds
    assert m["sources"] == C.source_hashes() and m["schema_sha256"] == D.schema_hash()
    eq = [f["name"] for f in D.feature_names()].index("item.equipped")
    n = 0
    for row, prov in C.iter_rows(out):  # checks every shard's SHA-256
        n += 1
        assert prov["split"] == split and row["mask"][row["reference"]] == 1
        assert all((a is None) == (k == 0) for a, k in zip(row["alive"], row["mask"]))
        if prov["exposure"] == "none":
            assert row["x"][eq] == 0 and prov["equipped"] == []
    assert n == m["totals"]["rows"]
