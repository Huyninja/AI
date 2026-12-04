import json
import shutil

import pytest

from tft_set19 import lobby_full_board as full
from tft_set19 import seat_sweep as s
from tft_set19.seat_comparison import compare_seats


def test_partial_resume_parallel_recovery_and_independent_comparison(tmp_path):
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    def run(seeds, workers):
        return s.sweep(spec, seeds, "hold", "seat2_fast8", tmp_path, workers=workers, stop_before="4-6")
    one, stats = run([19], 1)
    assert stats == {"computed": 1, "reused": 0}
    parallel, stats = run([19, 20, 21], 2)
    assert stats == {"computed": 2, "reused": 1}
    shard = tmp_path / one["key"] / "19.json"
    saved = json.loads(shard.read_text())
    saved["rows"][0]["baseline"]["hp"] = 400
    shard.write_text(json.dumps(saved))
    (shard.parent / "20.json").write_text("{")
    repaired, stats = run([19, 20, 21], 1)
    assert stats == {"computed": 2, "reused": 1} and repaired == parallel
    shutil.copyfile(shard, shard.parent / "21.json")
    assert run([19, 20, 21], 1) == (parallel, {"computed": 1, "reused": 2})
    regular = compare_seats(spec, [19, 20, 21], "hold", "seat2_fast8", stop_before="4-6")
    assert parallel["combined"] == regular["combined"] and parallel["by_seat"] == regular["by_seat"]


def test_changed_inputs_and_workers_cannot_reuse_other_rules(tmp_path):
    spec = full.load_full_board_lobby(full.CALENDAR_FIXTURE)
    patched = full.load_full_board_lobby(full.CALENDAR_FIXTURE, {"seats": {"0": {"hp": 8}}})
    first = s.inputs(spec, "hold", "hold", None)
    altered = s.inputs(patched, "hold", "hold", None)
    assert first["fixture_sha256"] == altered["fixture_sha256"] and first["spec_sha256"] != altered["spec_sha256"]
    assert s.digest(first) != s.digest(s.inputs(spec, "hold", "hold", "4-5"))
    with pytest.raises(RuntimeError, match="worker simulator inputs"):
        s._compute((spec, 19, "hold", "hold", None, tmp_path / "19.json", s.digest(altered)))
    assert not (tmp_path / "19.json").exists()
