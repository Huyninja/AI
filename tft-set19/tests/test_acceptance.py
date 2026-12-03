"""The 48-start acceptance corpus: allocation, duplicate rule, hash lock, relocation, and use with the checkpoint."""

import json
import shutil

import pytest

from tft_set19 import acceptance as A
from tft_set19 import planning_checkpoint as P
from tft_set19 import starts as S
from tft_set19.cli import main


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("acceptance")
    report = A.build(out)  # raises if any hash differs from starts/acceptance_v1.lock.json
    return out, report


def test_allocation_is_four_per_family_from_two_heldout_seeds():
    cells = A.cells()
    assert len(cells) == 48 and [c["id"] for c in cells] == [f"accept-{i:03d}" for i in range(1, 49)]
    assert [c["corpus_seed"] for c in cells] == [31901] * 24 + [31902] * 24
    s = A.summary(cells)
    assert set(s["family_counts"].values()) == {4} and len(s["family_counts"]) == 12
    assert (s["reserved_combination_starts"], s["shared_combination_starts"]) == (16, 32)
    assert s["carry_counts"] == {"ahri": 10, "karthus": 20, "neeko": 18}


def test_build_matches_the_lock_and_is_distinct_from_every_v1_start(built):
    out, report = built
    lock = json.loads(A.LOCK.read_text(encoding="utf-8"))
    assert report["digest"] == lock["digest"] == A.digest(lock["starts"])
    m = S.load_manifest(out / "heldout.json")
    assert m["split"] == "heldout" and len(m["starts"]) == 48
    assert [(r["id"], r["state_hash"]) for r in m["starts"]] == [(r["id"], r["state_hash"]) for r in lock["starts"]]
    assert A.check_against_v1(out / "heldout.json") == []
    assert not set(A.v1_hashes()) & {r["state_hash"] for r in m["starts"]}
    frozen = json.loads(S.FROZEN.read_text(encoding="utf-8"))
    v1_ids = {r["id"] for split in S.SPLITS for r in frozen["starts"][split]}
    assert not v1_ids & {r["id"] for r in m["starts"]}
    assert report["rejected_candidates"] == {"infeasible": 0, "duplicate_of_v1": 0, "duplicate_within": 0}


def test_relocated_corpus_validates_and_feeds_the_checkpoint(built, tmp_path):
    out, _ = built
    moved = shutil.copytree(out, tmp_path / "elsewhere" / "acceptance")
    res = S.validate_manifests([moved / "heldout.json"])
    assert res["starts"] == res["distinct_states"] == 48
    d = P.reach_decision(moved / "fixtures" / "accept-012.json", 0, "keep_later")
    assert d.outcome in P.OUTCOMES
    assert P.compare(P.fork(d.checkpoint), P.play_uninterrupted(moved / "fixtures" / "accept-012.json", 0, "keep_later"))["identical"]


def test_duplicate_of_a_v1_state_moves_the_cell_to_its_next_attempt(tmp_path, monkeypatch):
    first = A.cells()[0]
    st = S.StartSettings(first["situation"], first["carry"], first["economy"], first["pressure"],
                         S._cell_seed(first["corpus_seed"], "heldout", first["cell"], 0))
    S.write_support(tmp_path)
    (tmp_path / "fixtures").mkdir()
    h0 = S.state_hash_doc(S.generate(st, name=first["id"]), tmp_path / "fixtures")
    real = A.v1_hashes()
    monkeypatch.setattr(A, "v1_hashes", lambda: {**real, h0: "pretend-v1"})
    monkeypatch.setattr(A, "cells", lambda: [first])
    rep = A.build(tmp_path, check_lock=False)
    lock = json.loads((tmp_path / "lock.json").read_text(encoding="utf-8"))
    assert rep["rejected_candidates"]["duplicate_of_v1"] == 1
    assert lock["starts"][0]["attempt"] == 1 and lock["starts"][0]["state_hash"] != h0


def test_cli_materializes_and_reports_the_digest(tmp_path, capsys):
    assert main(["starts-accept-build", "--out", str(tmp_path / "acc")]) == 0
    out = capsys.readouterr().out
    lock = json.loads(A.LOCK.read_text(encoding="utf-8"))
    assert f"Digest {lock['digest']} (matches" in out and "Built 48 acceptance starts" in out
