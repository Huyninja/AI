import hashlib
import itertools
import json
from dataclasses import replace

import pytest

from tft_set19 import tournament_boards as tb
from tft_set19.combat.board import Board
from tft_set19.combat.data import MissingData
from tft_set19.combat.sim import Fight, FightResult, NotModeled, UnresolvedRule
from tft_set19.lobby import Lobby, ROOT, item_profile, load_lobby


def test_archive_and_profile_are_reproducible_json_with_equal_resource_ceilings():
    builds = tb.archive()
    profile = tb.profile()
    assert json.loads(json.dumps(builds)) == builds
    assert json.loads(json.dumps(profile)) == profile
    assert len({b["id"] for b in builds}) == len(builds) == 6
    assert profile["feature_order"] == [
        "carry:DA_19_Ahri", "carry:DA_Karthus19", "carry:DA_Neeko19", "holder:frontline", "holder:carry",
    ]
    assert profile["budget"]["purchase_gold_ceiling"] == 15
    assert [b["purchase_gold"] for b in builds] == [15, 15, 9, 9, 6, 6]
    assert profile["item"]["bonus_hp"] == 150
    assert profile["item"]["profile"] == "belt-v3"
    for b in builds:
        names = [name for name, enabled in zip(profile["feature_order"], b["features"]) if enabled]
        assert names == [f"carry:{b['carry']}", f"holder:{b['holder']}"]
        assert len(b["features"]) == 5 and set(b["features"]) == {0, 1}
        assert [u["champion"] for u in b["units"]] == ["DA_Taric19", b["carry"]]
        assert [(u["star"], u["row"], u["col"]) for u in b["units"]] == [(2, 1, 4), (2, 1, 3)]
        assert [u.get("bonus_hp", 0) for u in b["units"]] == ([150, 0] if b["holder"] == "frontline" else [0, 150])
        assert [u["item"] for u in b["units"] if "item" in u] == ["DA_Component_GiantsBelt"]
    for path, digest in profile["input_sha256"].items():
        raw = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
        assert digest == hashlib.sha256(raw).hexdigest()
    builds[0]["units"].clear()
    profile["combat"]["rule_status"].clear()
    assert len(tb.archive()[0]["units"]) == 2 and tb.profile()["combat"]["rule_status"]


@pytest.fixture(scope="module")
def fielded_lobby():
    # The real lobby loads six pre-equipped builds and verifies their holdings, item and field legality.
    fixture = ROOT / "starts/examples/fixtures/dev-020.json"
    seats = {}
    for seat, build in enumerate(tb.archive()):
        lineup = []
        for role, champion in (("frontline", "DA_Taric19"), ("carry", build["carry"])):
            lineup.append({"champion": champion, "star": 2, "count": 1, "location": "board",
                           "items": int(role == build["holder"])})
        seats[str(seat)] = {"holdings": lineup, "bench_free_slots": 9, "shop": [None] * 5}
    return Lobby(load_lobby(fixture, patch={"item_profile": "belt-v3", "seats": seats}), seed=19)


def test_duel_matches_native_fielded_lobby_including_both_sides_and_mirrors(fielded_lobby):
    lb = fielded_lobby
    builds = tb.archive()
    assert lb.spec.field_mode == "fielded" and lb.combat_rules.timing_profile == "live"
    assert not any(a["type"] == "equip" for a in lb.actions)
    for i, b in enumerate(builds):
        assert b["units"] == lb.lineup(i)
    for i, j in itertools.product(range(6), repeat=2):
        native = lb._fight(lb.lineup(i), lb.lineup(j), trial=0)
        assert native["end_reason"] == "elimination"
        assert tb.duel(builds[i], builds[j], lb.seed) == native["winner"]


def test_both_holder_roles_receive_only_the_native_flat_hp_delta(fielded_lobby):
    lb = fielded_lobby
    inert_hp = item_profile("belt-v3-inert")["bonus"]["hp"]
    for i, b in enumerate(tb.archive()):
        active = lb._board(b["units"], "active")
        inert = Board("inert", [replace(p, bonus_hp=inert_hp) for p in active.units])
        f = Fight(active, inert, lb.units_db, lb.combat_rules, seed=19)
        for role, blue, red in zip(("frontline", "carry"), f.fighters[:2], f.fighters[2:]):
            base = lb.units_db[red.template.id].stats["hp"] * lb.combat_rules.star_hp
            assert red.hp == red.max_hp == base
            assert blue.hp == blue.max_hp == base + (150 if role == b["holder"] else 0)


@pytest.mark.parametrize(("reason", "winner", "label"), [
    ("mutual_elimination", None, "draw"), ("timeout", None, "unresolved"),
    ("elimination", None, "unresolved"), ("timeout", "blue", "unresolved"),
])
def test_labels_require_native_evidence(monkeypatch, reason, winner, label):
    result = FightResult(winner, reason, 0.0, [], [], None)
    monkeypatch.setattr(tb, "run_fight", lambda *a, **kw: result)
    assert tb.duel(*tb.archive()[:2], 1) == label


@pytest.mark.parametrize("error", [NotModeled("movement"), UnresolvedRule("tie"), MissingData(["unit stat"])])
def test_native_refusals_and_unregistered_builds_are_unresolved(monkeypatch, error):
    def refuse(*args, **kwargs):
        raise error

    left, right = tb.archive()[:2]
    monkeypatch.setattr(tb, "run_fight", refuse)
    assert tb.duel(left, right, 1) == "unresolved"
    monkeypatch.setattr(tb, "run_fight", lambda *a, **kw: pytest.fail("invalid build reached native combat"))
    assert tb.duel(dict(left, id="unknown"), right, 1) == "unresolved"
    right["units"][0]["star"] = 3
    assert tb.duel(left, right, 1) == "unresolved"
