import json
from dataclasses import replace

import pytest

from examples.coach_lab.build_pilot import build
from tft_set19.coach_lab import (
    begin, check_split, controller, evaluate, features, identities, options, play_frozen, read_manifest, recommend, train,
)
from tft_set19.lobby import norm_result, replay


@pytest.fixture(scope="module")
def splits(tmp_path_factory):
    path = tmp_path_factory.mktemp("coach")
    build(path)
    return [read_manifest(path / f"{split}.json", split) for split in ("development", "heldout")]


def test_visible_alternative_has_an_executable_switch_and_never_flips_back(splits):
    lobby, opening = begin(splits[0][1], 3)
    target = options(opening)["switch_free"]
    policy = controller("switch_free", target)
    first = policy(opening)
    assert first in opening["legal_actions"]
    assert first["type"] == "field" and first["champion"] == target == "DA_Karthus19"
    lobby.step(first, lobby.spec.coach_seat)
    lobby.advance()
    own = lobby.observation(lobby.spec.coach_seat)
    assert any(u["champion"] == target for u in own["fielded_board"])
    assert policy(own)["type"] == "hold"
    lobby.run(policy)
    assert not lobby.conservation_errors()


def test_no_pivot_is_offered_without_a_visible_alternative(splits):
    _, opening = begin(splits[0][0], 8)
    assert set(options(opening)) == {"keep_free", "keep_now", "keep_later"}


def test_only_public_information_affects_advice(splits):
    dev, held = splits
    _, obs = begin(dev[0], 12)
    _, other = begin(held[0], 12)
    assert dev[0].spec.seats[6].policy != held[0].spec.seats[6].policy
    assert obs == other
    model = train(dev[:1], range(2))
    adversarial = {**other, "seed": 2**40, "next_opponent": "secret", "family": "heldout", "pool": {}}
    assert recommend(model, adversarial) == recommend(model, obs)
    assert recommend(model, obs)["first_action"] in obs["legal_actions"]


def test_selector_uses_empirical_outcomes(splits):
    _, obs = begin(splits[0][0], 0)
    model = {"schema": "tft-opening-coach/v1", "examples": [
        {"features": list(features(obs)), "rewards": {"keep_free": [0, 4], "keep_now": [4, 4]}}]}
    assert recommend(model, obs)["plan"] == "keep_now"
    model["examples"][0]["rewards"]["keep_free"] = [4, 4]
    model["examples"][0]["rewards"]["keep_now"] = [0, 4]
    assert recommend(model, obs)["plan"] == "keep_free"


def test_split_guard_rejects_renamed_state_and_shared_gameplay_seed(splits):
    dev, held = splits
    metadata = {**identities(dev), "seeds": [4]}
    duplicate = replace(dev[0], id="different-id", state_hash="0" * 64,
                        spec=replace(dev[0].spec, name="new-name"))
    with pytest.raises(ValueError, match="resolved"):
        check_split(metadata, [duplicate], range(8, 10))
    with pytest.raises(ValueError, match="seeds"):
        check_split(metadata, held, range(4, 5))


def test_training_and_reloaded_evaluation_are_reproducible(splits):
    dev, held = splits
    model = train(dev, range(2))
    assert model == train(dev, range(2))
    rows = evaluate(json.loads(json.dumps(model)), held, range(12, 13))
    assert len(rows) == 14
    for start in held:
        arm = {r["policy"]: r for r in rows if r["start"] == start.id}
        selected = arm["learned"]
        assert selected["alive"] == arm[selected["executed"]]["alive"]
        assert selected["placement"] == arm[selected["executed"]]["placement"]
    assert rows == evaluate(model, held, range(12, 13))


def test_edited_start_rejected_at_the_coach_entry_point(tmp_path):
    build(tmp_path)
    manifest = tmp_path / "development.json"
    entry = json.loads(manifest.read_text(encoding="utf-8"))["starts"][0]
    fixture = tmp_path / entry["fixture"]
    doc = json.loads(fixture.read_text(encoding="utf-8"))
    doc["seats"][0]["gold"] += 1
    fixture.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="manifest state hash"):
        read_manifest(manifest, "development")


def test_frozen_coach_game_replays_through_lobby(splits):
    dev, held = splits
    model = train(dev[:1], range(1))
    outcome, lobby = play_frozen(held[0].spec, model, 17)
    row = next(r for r in evaluate(model, held[:1], [17]) if r["policy"] == "learned")
    assert (outcome["recommendation"]["plan"], outcome["hp"], outcome["gold"]) == (
        row["executed"], row["hp"], row["gold"])
    assert norm_result(replay(lobby.spec, 17, lobby.actions)) == norm_result(lobby)
