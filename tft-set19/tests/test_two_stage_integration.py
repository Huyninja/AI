import gzip
import json
from copy import deepcopy

import pytest

from tft_set19 import coach_lab as lab
from tft_set19.two_stage import frozen_inputs, validate_seal, write_rows, SCHEMA
from tft_set19.two_stage_rollout import continuations, opening_ref


def view(actions, copies):
    return {"board": [{"champion": lab.CARRIES[0], "star": 1}],
            "owned_copies": copies, "legal_actions": actions}


def test_completed_offer_alone_cannot_make_a_switch_executable():
    a, b = lab.CARRIES[:2]
    obs = view([{"type": "buy", "champion": b}, {"type": "hold"}], {a: 2, b: 3})
    arms, aliases = continuations(obs, "keep_now", a)
    assert arms == {"continue": (a, False), "keep_roll": (a, True)}
    assert aliases["keep_free"] == "continue"
    assert "switch_free" not in aliases
    obs["legal_actions"].append({"type": "field", "champion": b})
    arms, aliases = continuations(obs, "keep_later", a)
    assert arms["continue"] == (a, True)
    assert arms["switch_free"] == (b, False)
    assert aliases["keep_roll"] == "continue"
    assert aliases["switch_roll"] == "switch_free"
    assert opening_ref(["keep_now"]) == "keep_now"


def test_seal_rejects_modified_model_and_source_hash():
    inputs = frozen_inputs()
    model = {"schema": SCHEMA, "inputs": inputs, "opening": {"variant": "fixed"}}
    seal = {"inputs": inputs, "model": lab.digest(model)}
    validate_seal(model, seal)
    with pytest.raises(ValueError, match="model digest"):
        validate_seal({**model, "opening": {}}, seal)
    changed = deepcopy(model)
    changed["inputs"]["protocol"] = "0" * 64
    with pytest.raises(ValueError, match="sources"):
        validate_seal(changed, {"model": lab.digest(changed), "inputs": changed["inputs"]})


def test_archived_rows_reproduce_under_another_filename(tmp_path):
    rows = [{"seed": 2, "placement": None}, {"seed": 4, "placement": 3}]
    a, b = tmp_path / "one.gz", tmp_path / "two.gz"
    for file in (a, b):
        write_rows(file, rows)
    assert a.read_bytes() == b.read_bytes()
    with gzip.open(a, "rt", encoding="utf-8") as reader:
        assert [json.loads(line) for line in reader] == rows
