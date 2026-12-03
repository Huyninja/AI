"""The 5-1 decision checkpoint: reaching it, forking it, resuming it, and the state it must not leak or lose.

Each test names the regression it catches. "Support" says whether the rule under test is backed by the
4-5/4-6 launch footage in research/rounds-19.1 or is a simulation assumption (see the research note)."""

import copy
import json
import shutil

import pytest

from tft_set19 import planning_checkpoint as P
from tft_set19.checkpoint_cli import early_win_patch
from tft_set19.cli import main
from tft_set19.lobby import Lobby, load_lobby, norm_result, replay

from .conftest import ROOT

FX = ROOT / "starts" / "examples" / "fixtures"
DEV020 = FX / "dev-020.json"   # reaches 5-1 on seeds 0-3 under keep_later
DEV008 = FX / "dev-008.json"   # the coach is eliminated at 4-5 on seed 0


@pytest.fixture(scope="module")
def dec():
    return P.reach_decision(DEV020, 0, "keep_later")


def until_stage(lb, stage, coach=None):
    """Play scripted seats (and ``coach`` for the coach seat, holding by default) until the coach acts at ``stage``."""
    c = lb.spec.coach_seat
    while not lb.done:
        seat = lb.acting_seat()
        if seat == c and lb.stage == stage:
            return lb
        obs = lb.observation(seat)
        lb.step((coach or (lambda o: {"type": "hold"}))(obs) if seat == c else lb.policies[seat](obs), seat)
    raise AssertionError(f"the coach did not reach {stage}")


def edited(ck, fn):
    """A checkpoint whose save was changed by ``fn(lobby)``, keeping copy accounting exact."""
    lb = P.restore(ck)
    fn(lb)
    lb._share_tier_stock()
    assert lb.conservation_errors() == []
    return {**copy.deepcopy(ck), "save": lb.save()}


def offer(lb, seat, slot, cid):
    """Put ``cid`` in a seat's shop slot; the previous offer goes back to the pool."""
    s = lb.sessions[seat]
    if s.shop[slot] is not None:
        lb.pool[s.shop[slot]] += 1
    i = lb.index[cid]
    assert lb.pool[i] > 0
    lb.pool[i] -= 1
    s.shop[slot] = i


def give(lb, seat, cid, n=1):
    """Move ``n`` 1-star copies of ``cid`` from the pool to a seat's bench."""
    s, i = lb.sessions[seat], lb.index[cid]
    for _ in range(n):
        assert lb.pool[i] > 0 and s.bench_free > 0
        lb.pool[i] -= 1
        s.units.append([i, 1, "bench", 0])
        s.bench_free -= 1


# ---- reaching the decision and resuming ------------------------------------------------------------

def test_resumed_fork_reproduces_the_uninterrupted_game_exactly():
    """Catches: a checkpoint that loses state (RNG draw counters, turn index, streaks, ledger) or a controller
    that is rebuilt differently. Actions, per-seat state and ledger must all match the unstopped game."""
    for seed in (0, 1, 2):
        d = P.reach_decision(DEV020, seed, "keep_later")
        assert d.reached and d.checkpoint["stop_stage"] == "5-1"
        resumed = P.fork(d.checkpoint)
        straight = P.play_uninterrupted(DEV020, seed, "keep_later")
        assert P.compare(resumed, straight) == {"actions": True, "ledger": True, "seats": True, "rounds": True,
                                                "identical": True}


def test_stateful_controller_resumes_from_its_recorded_state():
    """Catches: a controller restarted from scratch instead of from its recorded state. The action-list controller
    remembers how many actions it used; resetting it changes the game."""
    script = [{"type": "buy_xp"}, {"type": "hold"}, {"type": "buy_xp"}, {"type": "hold"}, {"type": "buy_xp"},
              {"type": "hold"}, {"type": "buy_xp"}, {"type": "buy_xp"}, {"type": "hold"}]
    decl = {"kind": "actions", "actions": script}
    d = P.reach_decision(DEV020, 0, decl)
    assert d.reached and d.checkpoint["controller"]["state"] == {"next": 6}
    assert P.compare(P.fork(d.checkpoint), P.play_uninterrupted(DEV020, 0, decl))["identical"]
    reset = P.make_controller(decl)
    assert not P.compare(P.fork(d.checkpoint, reset), P.fork(d.checkpoint))["actions"]


def test_opening_plan_and_target_are_kept_as_controller_history(dec):
    """Catches: a resumed switch/keep plan that re-resolves its target from the 5-1 view instead of the 4-5 one."""
    ctl = dec.checkpoint["controller"]
    assert ctl["declared"] == {"kind": "coach_lab", "plan": "keep_later"}
    assert ctl["resolved"]["target"] == "DA_Karthus19" and ctl["resolved"]["target_resolved_at"] == "4-5"
    assert P.original_controller(dec.checkpoint).declaration["target"] == "DA_Karthus19"


def test_forks_are_independent_and_order_does_not_matter(dec):
    """Catches: shared mutable state between forks (a pool list, a session, a cached controller) or global RNG use."""
    ck = dec.checkpoint
    a1 = P.fork(ck).result
    b1 = P.fork(ck, "keep_free").result
    b2 = P.fork(ck, "keep_free").result
    a2 = P.fork(ck).result
    assert a1 == a2 and b1 == b2 and a1 != b1


def test_prefix_is_shared_and_opponent_moves_at_5_1_are_designated(dec):
    """Catches: forks that replay or re-decide prefix actions, and a prefix that hides the opponents who already
    acted at 5-1 before the coach's first turn there."""
    ck = dec.checkpoint
    pre = ck["prefix"]
    n = pre["length"]
    a, b = P.fork(ck), P.fork(ck, "keep_free")
    assert a.lobby.actions[:n] == b.lobby.actions[:n] == ck["save"]["actions"]
    opp = pre["opponent_actions_at_decision_stage"]
    assert opp == list(range(n - len(opp), n)) and len(opp) == 5
    assert all(ck["save"]["actions"][i]["seat"] != 0 and ck["save"]["actions"][i]["stage"] == "5-1" for i in opp)
    assert all(ck["save"]["actions"][i]["seat"] == 0 for i in pre["coach_action_indices"])
    assert {x["stage"] for x in (ck["save"]["actions"][i] for i in pre["coach_action_indices"])} <= {"4-5", "4-6", "4-7"}
    first = P.first_difference(ck, a, b)
    assert first["index"] == n and first["original"]["type"] == "refresh" and first["cost"] == {"original": 2, "keep_free": 0}


def test_outcomes_reached_eliminated_and_finished_early():
    """Catches: an eliminated or already-winning coach being given a 5-1 observation, a lost placement, and a
    final result that cannot be recovered from the checkpoint."""
    reached = P.reach_decision(DEV020, 0, "keep_later")
    dead = P.reach_decision(DEV008, 0, "keep_later")
    won = P.reach_decision(load_lobby(FX / "dev-041.json", early_win_patch(0)), 0, "keep_later")
    assert (reached.outcome, dead.outcome, won.outcome) == ("reached", "eliminated_before", "lobby_finished_before")
    assert reached.observation["stage"] == "5-1" and dead.observation is None and won.observation is None
    want = {"alive": False, "placement": 8, "placement_confirmed": True, "eliminated_at": "4-5", "early_victory": False}
    assert {k: dead.checkpoint["coach"][k] for k in want} == want
    assert dead.checkpoint["stop_stage"] == "4-6" and dead.checkpoint["observation_sha256"] is None
    assert won.checkpoint["coach"]["early_victory"] and won.checkpoint["coach"]["placement"] == 1
    assert won.checkpoint["stop_stage"] == "4-7"
    # the final result is recoverable, and equals the uninterrupted game
    assert P.finish(dead.checkpoint) == P.play_uninterrupted(DEV008, 0, "keep_later").result
    final = P.finish(won.checkpoint)
    assert final["phase"] == "done" and final["standing"][0] == {"seat": 0, "place": 1, "hp": won.checkpoint["coach"]["hp"],
                                                               "status": "winner"}
    # with nothing left to decide, every controller ties
    assert P.fork(dead.checkpoint, "keep_free").result == P.fork(dead.checkpoint).result


def test_non_zero_coach_seat(tmp_path):
    """Catches: code that assumes the coach is seat 0 (observation, prefix designation, forks, resumption)."""
    shutil.copytree(FX.parent / "support", tmp_path / "support")
    (tmp_path / "fixtures").mkdir()
    src = shutil.copy(DEV020, tmp_path / "fixtures" / "dev-020.json")
    fx = P.coach_seat_variant(src, 3, tmp_path / "fixtures" / "dev-020-seat3.json")
    d = P.reach_decision(fx, 0, "keep_later")
    assert d.reached and d.checkpoint["coach_seat"] == 3 and d.observation["stage"] == "5-1"
    assert all(d.checkpoint["save"]["actions"][i]["seat"] == 3 for i in d.checkpoint["prefix"]["coach_action_indices"])
    assert P.compare(P.fork(d.checkpoint), P.play_uninterrupted(fx, 0, "keep_later"))["identical"]
    alt = P.fork(d.checkpoint, "keep_free")
    assert alt.coach_actions and all(x["seat"] == 3 for x in alt.coach_actions)


def test_bad_decision_stage_is_rejected():
    for stage, needle in (("4-5", "first round"), ("5-4", "without planning"), ("9-9", "not in this lobby")):
        with pytest.raises(P.CheckpointError, match=needle):
            P.reach_decision(DEV020, 0, "keep_later", stage=stage)
    with pytest.raises(P.CheckpointError, match="unknown"):
        P.reach_decision(DEV020, 0, "no_such_plan")


# ---- audit: state that must survive a fork ----------------------------------------------------------

def test_locked_shop_survives_the_round_boundary_in_a_fork(dec):
    """Catches: the lock flag lost on restore, or the free shop drawn over a locked one. Support: assumption
    (19.1 lock behaviour is not in the launch footage; it follows the engine's shop_lock rule)."""
    lb = P.restore(dec.checkpoint)
    shop = list(lb.sessions[0].shop)
    lb.step({"type": "lock"}, 0)
    until_stage(lb, "5-2")
    assert lb.sessions[0].shop == shop and not lb.sessions[0].locked
    assert any(e["kind"] == "shop_kept_locked" and e["seat"] == 0 for e in lb.ledger[dec.checkpoint["prefix"]["ledger_length"]:])
    free = until_stage(P.restore(dec.checkpoint), "5-2")
    assert free.sessions[0].shop != shop


def test_level_up_at_5_1_changes_the_next_shop():
    """Catches: the next free shop drawn with the level from before the level-up (or before the save).
    Support: paid XP (4 gold for 4 XP) is footage-backed; shop odds per level come from the 19.1 data."""
    differs = 0
    for seed in range(4):
        d = P.reach_decision(DEV020, seed, "keep_later")
        lb = P.restore(d.checkpoint)
        lv = lb.sessions[0].level
        while lb.sessions[0].level == lv:
            lb.step({"type": "buy_xp"}, 0)
            lb.advance()
        saved = lb.save()
        up = until_stage(Lobby.restore(saved), "5-2")
        again = until_stage(Lobby.restore(saved), "5-2")
        low = copy.deepcopy(saved)
        low["seats"][0]["level"], low["seats"][0]["xp"] = lv, 0
        down = until_stage(Lobby.restore(low), "5-2")
        assert up.sessions[0].level == lv + 1 and down.sessions[0].level == lv
        assert up.sessions[0].shop == again.sessions[0].shop  # same draw key, same level: same shop
        # only the coach's level differs; its draw key and the pool it draws from do not
        differs += up.sessions[0].shop != down.sessions[0].shop
    assert differs >= 1


def test_full_bench_combine_and_swap_change_the_legal_actions(dec):
    """Catches: combine-on-buy refused on a full bench, a swap that needs a free slot, or bench capacity lost in a
    fork. Support: bench capacity 9 and combine-on-buy are 19.1 rules; the two-unit field is a simulation limit."""
    ck = edited(dec.checkpoint, lambda lb: (give(lb, 0, "DA_Jax19", 2), offer(lb, 0, 0, "DA_Jax19")))
    lb = P.restore(ck)
    obs = lb.observation(0)
    assert obs["bench_free"] == 0
    buys = {a["slot"] for a in obs["legal_actions"] if a["type"] == "buy"}
    assert buys == {0} and obs["shop_slots"][0]["combines_on_buy"]
    lb.step({"type": "buy", "slot": 0}, 0)
    lb.advance()
    obs = lb.observation(0)
    assert obs["bench_free"] == 1 and obs["owned_copies"]["DA_Jax19"] == 3
    assert {a["slot"] for a in obs["legal_actions"] if a["type"] == "buy"} == {
        s["slot"] for s in obs["shop_slots"] if s["champion"] and s["affordable"]}
    # fill the freed slot, then swap carries on the full bench
    lb.step({"type": "buy", "slot": next(a["slot"] for a in obs["legal_actions"] if a["type"] == "buy")}, 0)
    lb.advance()
    obs = lb.observation(0)
    assert obs["bench_free"] == 0 and not any(a["type"] == "bench" for a in obs["legal_actions"])
    swap = next(a for a in obs["legal_actions"] if a["type"] == "field" and a["champion"] == "DA_19_Ahri")
    assert swap["replaces"] == {"champion": "DA_Karthus19", "star": 1}
    lb.step(swap, 0)
    lb.advance()
    obs = lb.observation(0)
    assert obs["bench_free"] == 0 and {u["champion"] for u in obs["fielded_board"]} == {"DA_19_Ahri", "DA_Taric19"}
    back = [a for a in obs["legal_actions"] if a["type"] == "field" and a["champion"] == "DA_Karthus19"]
    assert back and back[0]["replaces"] == {"champion": "DA_19_Ahri", "star": 2}
    assert lb.conservation_errors() == []


def test_copies_and_tier_stock_are_conserved_after_every_step_of_a_fork(dec):
    """Catches: a restored pool that is no longer shared by every session, or tier stock that drifts from the
    pool, during heavy rolling. Support: one shared pool per champion is the game's rule; bag sizes are 19.1 data."""
    lb = P.restore(dec.checkpoint)
    ctl = P.make_controller({"kind": "coach_lab", "plan": "keep_now", "target": "DA_Karthus19"})
    pools = {id(s.pool) for s in lb.sessions}
    assert pools == {id(lb.pool)}
    steps = 0
    while not lb.done:
        seat = lb.acting_seat()
        obs = lb.observation(seat)
        lb.step(ctl(obs) if seat == 0 else lb.policies[seat](obs), seat)
        assert lb.conservation_errors() == [], lb.stage
        steps += 1
    assert steps > 50
    assert not any((rd.get("settlement") or {}).get("conservation_errors") for rd in lb.rounds_log)


def test_odd_survivor_fights_a_ghost_that_reserves_nothing_and_changes_nothing():
    """Catches: a ghost fight that moves copies, damages the ghost's owner, or breaks pairing after a restore.
    Support: assumption (ghost pairing follows the usual TFT rule, not 19.1 footage)."""
    d = P.reach_decision(DEV020, 1, "keep_later")
    b = P.fork(d.checkpoint)
    ghosts = [rd for rd in b.lobby.rounds_log[d.checkpoint["prefix"]["rounds_logged"]:]
              if (rd.get("settlement") or {}).get("ghost")]
    assert ghosts
    for rd in ghosts:
        st = rd["settlement"]
        me, src = st["ghost"]
        ghost_fight = next(f for f in st["fights"] if f.get("ghost_of") == src)
        assert [o["seat"] for o in ghost_fight["outcomes"]] == [me]
        src_outcomes = [o for f in st["fights"] for o in f["outcomes"] if o["seat"] == src]
        assert len(src_outcomes) == 1  # only its own fight
        assert not st["conservation_errors"]
    # the coach itself fights a ghost at 5-2 on this seed, after the fork
    assert any(rd["settlement"]["ghost"][0] == 0 for rd in ghosts)


def test_checkpoint_json_round_trip_two_restores_and_replay(dec, tmp_path):
    """Catches: non-JSON state in the checkpoint (tuples, int keys, sets), restores that alias each other, and a
    log that a full replay cannot reproduce."""
    path = tmp_path / "ck.json"
    path.write_text(json.dumps(dec.checkpoint), encoding="utf-8")
    ck = json.loads(path.read_text(encoding="utf-8"))
    assert ck == dec.checkpoint
    r1, r2 = P.restore(ck), P.restore(ck)
    assert r1.observation(0) == r2.observation(0) == dec.observation
    r1.step({"type": "refresh"}, 0)
    assert r2.sessions[0].shop != r1.sessions[0].shop and r2.observation(0) == dec.observation
    a, b = P.fork(ck, "keep_free"), P.fork(ck, "keep_free")
    assert a.result == b.result
    again = replay(load_lobby(DEV020), 0, a.lobby.actions)
    assert norm_result(again) == a.result


# ---- audit: what the coach can and cannot see -------------------------------------------------------

def test_another_seats_private_shop_does_not_change_the_coach_observation(dec):
    """Catches: hidden state (another seat's shop, the pool) leaking into the coach's view."""
    ck = dec.checkpoint
    lb0 = P.restore(ck)
    other = 3
    old = lb0.sessions[other].shop[0]
    new = next(cid for cid in ("DA_Jax19", "DA_Elise19", "DA_Graves19") if lb0.index[cid] != old)
    changed = edited(ck, lambda lb: offer(lb, other, 0, new))
    lb1 = P.restore(changed)
    assert lb1.sessions[other].shop != lb0.sessions[other].shop and lb1.pool != lb0.pool
    assert lb1.observation(0) == lb0.observation(0) == dec.observation


def test_mutating_observations_leaves_live_state_and_sibling_forks_intact(dec):
    """Catches: an observation that aliases live lobby lists or dicts, so a coach that edits what it is given
    changes the game for itself or for another fork."""
    ck = dec.checkpoint
    reference = P.fork(ck, "hold").result
    obs = dec.observation
    before = copy.deepcopy(obs)
    obs["shop"].clear()
    obs["board"][0]["star"] = 3
    obs["streak"]["length"] = 99
    obs["legal_actions"].clear()
    obs["owned_copies"]["DA_19_Ahri"] = 9
    assert P.restore(ck).observation(0) == before
    assert P._digest(before) == ck["observation_sha256"]

    def vandal(o):
        o["shop"].clear(); o["bench"].clear(); o["board"].clear(); o["streak"]["length"] = 0
        o["shop_slots"].clear(); o["owned_copies"].clear(); o["fielded_board"].clear()
        return {"type": "hold"}

    assert P.fork(ck, vandal).result == reference
    assert P.fork(ck, "hold").result == reference


def test_checkpoint_is_harness_only_and_observation_is_the_coach_contract(dec):
    """Catches: the coach view gaining hidden keys, or the observation being stored inside the checkpoint."""
    from .test_starts import OBS_KEYS  # the episode observation contract
    assert set(dec.observation) == OBS_KEYS
    assert "observation" not in dec.checkpoint and "save" in dec.checkpoint


def test_checkpoint_example_command_runs_the_three_cases(capsys):
    assert main(["checkpoint-example"]) == 0
    out = capsys.readouterr().out
    assert out.count("-> identical") == 3 and "eliminated_before" in out and "lobby_finished_before" in out
    assert "first differing action: #120 at 5-1" in out
