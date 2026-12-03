import copy
import json

from tft_set19 import paired_policy, two_stage_play
from tft_set19.lobby import Lobby, load_lobby, norm_result, replay
from tft_set19.planning_checkpoint import reach

from .conftest import ROOT


CALENDAR = ROOT / "lobbies" / "ahri_lobby_4-5_to_6-1_uncontested.json"
DEV = ROOT / "starts" / "examples" / "fixtures" / "dev-041.json"


def illustrative_model(spec, seed, opening="keep_later", continuation="keep_free"):
    # A single synthetic positive example per head makes the choice reproducible.
    start = Lobby(spec, seed)
    x = paired_policy.features(start.observation(start.advance()))
    model = {}
    for key, reference, desired in (("opening", "keep_now", opening), ("continuation", "continue", continuation)):
        example = {"start": "synthetic", "x": x, "reference": reference, "outcomes": {reference: 0, desired: 1}}
        model[key] = paired_policy.fit([example], reference, "knn")
    return model


def test_disk_model_cli_records_cost_and_replays_with_the_stock_lobby(capsys, tmp_path):
    spec = load_lobby(CALENDAR)
    model = tmp_path / "model.json"
    model.write_text(json.dumps(illustrative_model(spec, 31)), encoding="utf-8")
    output = tmp_path / "replays" / "game.json"
    two_stage_play.main([str(CALENDAR), "--model", str(model), "--seed", "31", "--replay-out", str(output)])
    summary = json.loads(capsys.readouterr().out)
    rec = json.loads(output.read_bytes())
    assert norm_result(replay(spec, rec["seed"], rec["actions"])) == rec
    assert summary["replay_identical"] and summary["replay_actions"] == len(rec["actions"])
    assert summary["opening"]["visible"]["stage"] == "4-5"
    assert summary["opening"]["paid_roll_stage"] == "5-1"
    assert summary["decision"]["visible"]["stage"] == "5-1"
    assert summary["decision"]["label"] == "keep_free" and summary["decision"]["paid_roll_stage"] is None
    diff = summary["first_differing_action"]
    assert diff["action_index"] == summary["shared_prefix_actions"] == summary["checkpoint"]["prefix_actions"]
    assert diff["opening_only"]["action"] == summary["decision"]["continue_first_action"] == {"type": "refresh"}
    assert diff["opening_only"]["gold_delta"] == -2 and diff["opening_only"]["paid_gold"] == 2
    assert diff["opening_only"]["ledger_seq"] is not None
    assert diff["two_stage"]["action"] == summary["decision"]["proposed_first_action"] == {"type": "hold"}
    assert diff["two_stage"]["paid_gold"] == 0 and diff["two_stage"]["ledger_seq"] is None


def test_changed_schedule_can_execute_an_identical_game():
    spec = load_lobby(CALENDAR)
    trace, lobby = two_stage_play.play(spec, 0, illustrative_model(spec, 0))
    assert trace["decision"]["label"] == "keep_free"
    assert trace["decision"]["proposed_first_action"] == trace["decision"]["continue_first_action"]
    assert trace["shared_prefix_actions"] == len(lobby.actions)
    assert trace["first_differing_action"] is None and trace["opening_only"] == trace["two_stage"]


def test_first_actual_difference_can_follow_a_shared_initial_action_and_other_seats():
    spec = load_lobby(CALENDAR)
    cp = reach(spec, 31, "keep_later", "DA_19_Ahri")
    common = cp.branch()
    common.step({"type": "lock"})
    common.advance()
    left, right = copy.deepcopy(common), copy.deepcopy(common)
    buy = next(a for a in common.legal_actions(spec.coach_seat) if a["type"] == "buy")
    sell = next(a for a in common.legal_actions(spec.coach_seat) if a["type"] == "sell")
    left.step(buy)
    right.step(sell)
    index, diff = two_stage_play._divergence(left, right, cp.branch().actions)
    assert index == len(common.actions) > cp.prefix_length
    assert diff["opening_only"]["action"] == buy and diff["two_stage"]["action"] == sell
    for case, branch in (("opening_only", left), ("two_stage", right)):
        entry = branch.ledger[diff[case]["ledger_seq"]]
        assert entry["kind"] == diff[case]["action"]["type"] and entry["gold_delta"] == diff[case]["gold_delta"]
    assert diff["opening_only"]["paid_gold"] > 0
    assert diff["two_stage"]["paid_gold"] == 0 and diff["two_stage"]["gold_delta"] > 0


def test_early_elimination_has_one_outcome_and_no_second_observation():
    spec = load_lobby(DEV, {"seats": {"0": {"hp": 1}}})
    trace, lobby = two_stage_play.play(spec, 0, illustrative_model(spec, 0))
    assert trace["checkpoint"]["status"] == "eliminated" and trace["checkpoint"]["stage"] == "4-5"
    assert trace["decision"] is None and trace["first_differing_action"] is None
    assert trace["opening_only"] == trace["two_stage"]
    assert trace["two_stage"]["alive"] == 0 and trace["two_stage"]["placement"] == 8
    assert trace["two_stage"]["eliminated_at"] == "4-5" and lobby.done
