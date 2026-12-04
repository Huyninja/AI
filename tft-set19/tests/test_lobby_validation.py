import hashlib
import json
from collections import Counter

import pytest

from tft_set19.lobby import Lobby, LobbyError, coach_from_actions, load_lobby, norm_result, replay, replay_log
from tft_set19.lobby_benchmark import FIXTURE, run
from tft_set19.stage5_benchmark import evaluate

from .conftest import ROOT


def test_in_memory_checkpoint_survives_continued_play():
    lb = Lobby(load_lobby(FIXTURE), 19)
    checkpoint = lb.save()
    frozen = json.dumps(checkpoint, sort_keys=True)
    hold = lambda obs: {"type": "hold"}
    lb.run(hold)
    assert json.dumps(checkpoint, sort_keys=True) == frozen
    assert norm_result(Lobby.restore(checkpoint).run(hold)) == norm_result(lb)


@pytest.mark.parametrize("mode", ["scripted", "as_written", "coach"])
def test_replay_rejects_purchase_label_from_a_different_shop(mode):
    spec = load_lobby(FIXTURE)
    lb = Lobby(spec, 19)
    buy = next(a for a in lb.legal_actions(0) if a["type"] == "buy")
    stale = {**buy, "stage": lb.stage, "seat": 0, "champion": "DA_19_Ahri"}
    assert buy["champion"] != stale["champion"]
    with pytest.raises(LobbyError):
        if mode == "coach":
            lb.step(coach_from_actions([stale])(lb.observation(0)))
        elif mode == "as_written":
            replay_log(spec, 19, [stale])
        else:
            replay(spec, 19, [stale])


def test_published_replay_and_checkpoint_survive_checkout_line_endings():
    examples = ROOT / "examples" / "lobby"
    rec = json.loads((examples / "ahri_lobby_seed19.json").read_text(encoding="utf-8"))
    checkpoint = json.loads((examples / "ahri_lobby_seed19_save_after_50.json").read_text(encoding="utf-8"))
    restored = Lobby.restore(checkpoint)
    assert restored.spec.sha256 == rec["fixture_sha256"]
    assert norm_result(replay(load_lobby(FIXTURE), rec["seed"], rec["actions"])) == rec
    # Previously written Windows checkpoints retain their original fixture identity.
    crlf = FIXTURE.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    checkpoint["fixture_sha256"] = hashlib.sha256(crlf).hexdigest()
    assert Lobby.restore(checkpoint).save()["fixture_sha256"] == checkpoint["fixture_sha256"]
    checkpoint["fixture_sha256"] = "0" * 64
    with pytest.raises(LobbyError):
        Lobby.restore(checkpoint)


def test_private_opponent_shop_changes_leave_coach_decision_identical():
    def opening(private_offer):
        spec = load_lobby(FIXTURE, {"seats": {"6": {"shop": [private_offer] + [None] * 4}}})
        return Lobby(spec, 19)

    a, b = opening("DA_19_Ahri"), opening("DA_Elise19")
    assert a.sessions[6].shop != b.sessions[6].shop
    assert a.pool != b.pool
    assert a.observation(0) == b.observation(0)


@pytest.mark.parametrize("seed", [0, 19, 44, 115])
def test_physical_copies_match_rules_after_each_action(seed, rs):
    spec = load_lobby(FIXTURE)
    lb = Lobby(spec, seed)
    expected = {cid: rs.bag_size(cid) for cid in rs.champions}
    while True:
        counts = Counter(dict(zip(lb.ids, lb.pool)))
        assert min(counts.values()) >= 0
        for seat in range(8):
            view = lb.snapshot(seat)
            if not lb.alive[seat]:
                assert not any(view["shop"]) and not view["board"] and not view["bench"]
            counts.update(c for c in view["shop"] if c is not None)
            for unit in view["board"] + view["bench"]:
                counts[unit["champion"]] += 3 ** (unit["star"] - 1)
        assert dict(counts) == expected
        if lb.done:
            break
        seat = lb.acting_seat()
        policy = lb.policies[6] if seat == spec.coach_seat else lb.policies[seat]
        lb.step(policy(lb.observation(seat)), seat)


def test_all_policy_comparisons_use_the_same_seeds():
    rows = run(18, 2)
    assert len(rows) == 8
    assert {(r["seed"], r["seat6"], r["coach"]) for r in rows} == {
        (seed, seat6, coach) for seed in (18, 19) for seat6 in ("holds", "contests")
        for coach in ("free_shops", "roll_to_10")
    }
    assert rows == run(18, 2)


def test_delayed_spending_comparison_counts_alive_without_assigning_a_final_place():
    path = ROOT / "lobbies" / "ahri_lobby_4-5_to_6-1_uncontested.json"
    rows = {r["plan"]: r for r in evaluate(load_lobby(path), [31])}
    for plan in ("roll_4_5", "roll_5_1"):
        assert rows[plan]["alive"] and rows[plan]["stopped_at"] == "6-1"
        assert rows[plan]["placement"] is None and rows[plan]["hp"] == 11
    assert rows["roll_5_1"]["gold"] - rows["roll_4_5"]["gold"] == 11
    assert not rows["free_shops"]["alive"] and rows["free_shops"]["placement"] == 4
