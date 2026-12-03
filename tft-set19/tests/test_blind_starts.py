import hashlib
import json
from collections import Counter

import pytest

from tft_set19 import blind_starts as blind, starts


def read(path):
    return json.loads(path.read_bytes())


def test_allocation_covers_each_family_and_matches_the_actual_v1_development_combinations():
    old = read(starts.FROZEN)["starts"]
    rows = read(blind.LOCK)["starts"]["heldout"]
    all_rows = old["development"] + old["heldout"] + rows
    assert len({r["id"] for r in all_rows}) == len({r["state_hash"] for r in all_rows}) == 120
    assert Counter(r["family"] for r in rows) == {
        f"{e}-{s}": 4 for e in starts.ECONOMIES for s in starts.SITUATIONS
    }
    assert Counter(r["carry"] for r in rows) == {"ahri": 10, "karthus": 20, "neeko": 18}
    assert Counter(r["corpus_seed"] for r in rows) == {31901: 24, 31902: 24}
    assert Counter(r["kind"] for r in rows) == {"new-example": 32, "new-combination": 16}

    def combination(row):
        return row["economy"], row["carry"], row["pressure"]

    shared = {combination(r) for r in old["development"]}
    reserved = Counter(combination(r) for r in rows if r["kind"] == "new-combination")
    assert reserved == {("healthy", "neeko", "contest"): 8, ("low-hp", "karthus", "alt-pressure"): 8}
    for r in rows:
        assert (combination(r) in shared) == (r["kind"] == "new-example")
        source = old["heldout"][r["source_cell"] - 1]
        assert all(r[k] == source[k] for k in (*blind.AXES, "family", "kind"))


def test_cli_build_moves_with_support_and_detects_post_move_fixture_damage(tmp_path, monkeypatch):
    def unexpected_game(*args, **kwargs):
        pytest.fail("corpus preparation must never roll out a policy")

    monkeypatch.setattr(starts.Lobby, "run", unexpected_game)
    original = tmp_path / "original"
    assert blind.main(["--out", str(original)]) == 0
    moved = tmp_path / "relocated blind corpus"
    original.rename(moved)
    digest = blind.verify(moved)
    assert hashlib.sha256((moved / "lock.json").read_bytes()).hexdigest() == digest
    assert digest == blind.lock_digest(read(blind.LOCK))
    index = {r["id"]: r for r in read(moved / "lock.json")["starts"]["heldout"]}
    manifest = read(moved / "heldout.json")
    assert (manifest["schema"], manifest["split"]) == ("tft-coach-starts/v1", "heldout")
    for row in manifest["starts"]:
        fixture = moved / row["fixture"]
        doc = read(fixture)
        coach = next(s for s in doc["seats"] if s["seat"] == doc["coach_seat"])
        carry = starts.CARRIES[index[row["id"]]["carry"]]
        assert [unit["champion"] for unit in coach["holdings"]
                if unit["location"] == "board" and unit["champion"] in starts.CARRY_NAME] == [carry]
        assert starts.state_hash(fixture) == index[row["id"]]["state_hash"]
    doc["seats"][0]["hp"] += 1
    fixture.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(starts.StartError, match="does not match the fixture"):
        blind.verify(moved)


def test_v1_reference_is_resolved_before_accepting_new_hashes(tmp_path, monkeypatch):
    starts.write_support(tmp_path)
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    reference = read(starts.FROZEN)
    reference["starts"]["development"][0]["state_hash"] = "0" * 64
    path = tmp_path / "reference.json"
    path.write_text(json.dumps(reference), encoding="utf-8")
    monkeypatch.setattr(starts, "FROZEN", path)
    with pytest.raises(starts.StartError, match="dev-001: v1 reference hash mismatch"):
        blind._v1_index(fixtures)


def test_infeasible_and_duplicate_candidates_advance_only_the_same_cell(tmp_path, monkeypatch):
    starts.write_support(tmp_path)
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    seed = blind.CORPUS_SEEDS[0]
    cell = starts.allocation(seed)["heldout"][0]
    axes = {k: cell[k] for k in blind.AXES}
    rejected = {"duplicate_state": 0, "infeasible": 0}
    seeds = [starts._cell_seed(seed, "heldout", 0, attempt) for attempt in range(3)]
    duplicate = starts.generate(starts.StartSettings(**axes, start_seed=seeds[1]))
    reserved_hash = starts.state_hash_doc(duplicate, fixtures)
    generate = starts.generate

    def reject_first(settings, name):
        if settings.start_seed == seeds[0]:
            raise starts.StartError("forced infeasible opening")
        return generate(settings, name=name)

    monkeypatch.setattr(starts, "generate", reject_first)
    row = blind._generate_cell(fixtures, cell, seed, 0, "blind-31901-001", {reserved_hash}, rejected)
    assert row["attempt"] == 2 and row["start_seed"] == seeds[2]
    assert all(row[k] == cell[k] for k in (*blind.AXES, "family", "kind"))
    assert rejected == {"duplicate_state": 1, "infeasible": 1}
