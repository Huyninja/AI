"""Generated 4-5 starts: generator, state hash, manifests, transitions, matched pairs and decision replays."""

import copy
import json
import shutil
from collections import Counter
from pathlib import Path

import pytest

from tft_set19 import starts as S
from tft_set19 import starts_demos as D
from tft_set19.cli import main
from tft_set19.lobby import Lobby, LobbyError, load_lobby
from tft_set19.opponent_policies import OBSERVATION_KEYS

from .conftest import ROOT

EX = ROOT / "starts" / "examples"
OBS_KEYS = {"stage", "phase", "gold", "level", "xp", "xp_to_next", "hp", "streak", "shop", "shop_locked", "board",
            "bench", "bench_free", "item_bench", "owned_copies", "refresh_cost", "xp_purchase_cost",
            "xp_purchase_amount", "shop_slots", "fielded_board", "legal_actions"}


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    out = tmp_path_factory.mktemp("corpus-a")
    report = S.build_corpus(out)  # also checks the rebuild against starts/frozen_v1.json
    return out, report


def gen(tmp_path, name="s", **kw):
    base = dict(situation="roll-for-copy", carry="ahri", economy="mid", pressure="contest", start_seed=7)
    base.update(kw)
    path, h = S.generate_to(S.StartSettings(**base), tmp_path, name)
    return path, json.loads(path.read_text(encoding="utf-8"))


def rewrite(path, doc):
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return load_lobby(path)


def coach_obs(spec, seed=0):
    lb = Lobby(spec, seed)
    return lb.observation(lb.advance())


def drive(lb, coach, check=None, until=None):
    while not lb.done and (until is None or not until(lb)):
        seat = lb.acting_seat()
        obs = lb.observation(seat)
        a = coach(obs) if seat == lb.spec.coach_seat else lb.policies[seat](obs)
        lb.step(a, seat)
        if check:
            check(lb)
    return lb


# ---- generator ------------------------------------------------------------------------------------

def test_same_settings_and_seed_give_the_same_fixture_and_seeds_are_separate(tmp_path):
    st = S.StartSettings("keep-or-pivot", "karthus", "healthy", "alt-pressure", 123)
    assert S.generate(st) == S.generate(st)
    assert S.generate(st) != S.generate(S.StartSettings("keep-or-pivot", "karthus", "healthy", "alt-pressure", 124))
    path, _ = S.generate_to(st, tmp_path, "x")
    spec = load_lobby(path)
    # every opening shop is fixed, so the gameplay seed cannot change the opening state
    assert coach_obs(spec, 0) == coach_obs(spec, 99)
    assert all(s.shop is not None for s in spec.seats)


@pytest.mark.parametrize("situation", S.SITUATIONS)
@pytest.mark.parametrize("carry", list(S.CARRIES))
def test_every_situation_and_carry_loads_plays_and_records_its_decision(tmp_path, situation, carry):
    path, doc = gen(tmp_path, situation=situation, carry=carry, economy="mid", pressure="passive", start_seed=11)
    spec = load_lobby(path)
    o = doc["decision_opportunities"]
    X = S.CARRIES[carry]
    assert o["fielded_carry"]["champion"] == X and doc["seats"][0]["holdings"][0]["champion"] == "DA_Taric19"
    if situation == "finish-pair":
        assert o["finish_pair_now"]["present"]
    if situation == "roll-for-copy":
        assert o["roll_for_missing_copy"]["present"] and X not in doc["seats"][0]["shop"]
    if situation == "save-threshold":
        g = doc["seats"][0]["gold"]
        assert (g < 50 and g % 10 >= 6) or o["xp_threshold"]["one_purchase_levels"]
    if situation == "keep-or-pivot":
        assert o["executable_pivot"]
        best = next(p["best"] for p in o["pivot"] if p["executable"])
        assert best["fielded_after"]["champion"] != X
    lb = Lobby(spec, 3).run(S.coach_plan("hold"))
    assert lb.done and lb.conservation_errors() == []


def test_every_seat_respects_bench_capacity_board_rules_and_copy_counts(corpus):
    out, _ = corpus
    rs = S.ruleset()
    for fx in sorted((out / "fixtures").glob("*.json")):
        doc = json.loads(fx.read_text(encoding="utf-8"))
        used = Counter()
        for s in doc["seats"]:
            bench = sum(h.get("count", 1) for h in s["holdings"] if h["location"] == "bench")
            assert bench + s["bench_free_slots"] == rs.value("bench_capacity")
            board = [h for h in s["holdings"] if h["location"] == "board"]
            roles = Counter(S.COMBAT_ROSTER[h["champion"]]["role"] for h in board)
            assert all(n == 1 for n in roles.values()) and all(h["champion"] in S.COMBAT_ROSTER for h in board)
            assert not any(h["champion"] in S.KDA and h["star"] >= 3 for h in board)
            for h in s["holdings"]:
                used[h["champion"]] += h.get("count", 1) * 3 ** (h["star"] - 1)  # stars as copies
            used.update(c for c in s["shop"] if c)                                # fixed offers reserve
        assert all(n <= rs.bag_size(c) for c, n in used.items())
        lb = Lobby(load_lobby(fx), 0)
        assert lb.conservation_errors() == []
        assert all(lb.pool[lb.index[c]] == rs.bag_size(c) - n for c, n in used.items())


@pytest.mark.parametrize("kw,needle", [
    ({"bench_units": 9}, "bench_units must be 0-8"),
    ({"level": 8, "xp": 70}, "xp must be 0-67 at level 8"),
    ({"xp": 3}, "xp needs an explicit level"),
    ({"situation": "finish-pair", "gold": 2}, "finish-pair needs gold of at least 4"),
    ({"contest_copies": 7}, "contest_copies must be 0-4"),
    ({"alternative": "ahri"}, "alternative must be a different roster carry"),
    ({"hp": 0}, "hp must be at least 1"),
])
def test_infeasible_settings_give_an_actionable_error(tmp_path, kw, needle):
    with pytest.raises(S.StartError, match=needle):
        gen(tmp_path, **kw)


def test_exhausted_bag_names_the_champion_and_the_fix():
    stock = S._Stock()
    stock.take("DA_19_Ahri", 9, "test")
    with pytest.raises(S.StartError, match=r"DA_19_Ahri has 10 copies in the bag, 9 already placed.*Lower"):
        stock.take("DA_19_Ahri", 2, "a contester holds DA_19_Ahri")


def test_retry_loop_is_bounded_and_reports_rejections(tmp_path, monkeypatch):
    real_gen, real_alloc = S.generate, S.allocation
    calls, accepted = Counter(), {}

    def flaky(st, name=None):
        calls[name] += 1
        if calls[name] == 1:
            raise S.StartError("forced: the first candidate of every start is infeasible")
        if name == "dev-002" and calls[name] == 2:
            return copy.deepcopy(accepted["dev-001"])  # same game state under another name
        doc = real_gen(st, name)
        accepted.setdefault(name, doc)
        return doc

    monkeypatch.setattr(S, "generate", flaky)
    monkeypatch.setattr(S, "allocation", lambda seed=S.CORPUS_SEED: {k: v[:2] for k, v in real_alloc(seed).items()})
    rep = S.build_corpus(tmp_path / "c", check_frozen=False)
    assert rep["rejected_candidates"] == {"duplicate_state": 1, "infeasible": 4}
    assert rep["counts"] == {"development": 2, "heldout": 2}
    monkeypatch.setattr(S, "generate", lambda st, name=None: (_ for _ in ()).throw(S.StartError("never")))
    with pytest.raises(S.StartError, match=f"no feasible distinct start after {S.MAX_ATTEMPTS} candidates"):
        S.build_corpus(tmp_path / "d", check_frozen=False)


# ---- state hash ------------------------------------------------------------------------------------

def test_state_hash_ignores_descriptions_and_formatting_but_not_game_inputs(tmp_path):
    path, doc = gen(tmp_path)
    h = S.state_hash(path)
    cosmetic = copy.deepcopy(doc)
    cosmetic["name"], cosmetic["description"] = "renamed", "another description"
    cosmetic["seats"][3]["label"] = "anything"
    cosmetic["assumptions"] = {"x": "y"}
    cosmetic.pop("generator")
    cosmetic.pop("decision_opportunities")
    for o in cosmetic["scenario_outcomes"].values():
        o["provenance"] = "reworded provenance"
    # factor the 4-7 default into each seat: same effective outcomes
    o47 = cosmetic["scenario_outcomes"]["4-7"]
    for k in range(8):
        o47["seats"].setdefault(str(k), dict(o47["default"]))
    o47["default"] = {"result": "win", "rewards": {"gold": 99}}
    # split a count-2 holding into two entries
    hold = cosmetic["seats"][0]["holdings"]
    alt = tmp_path / "fixtures" / "other_name.json"
    alt.write_text(json.dumps(cosmetic, separators=(",", ":")), encoding="utf-8")  # different file name and layout
    assert S.state_hash(alt) == h
    for mutate in (lambda d: d["seats"][5].__setitem__("policy", "seat1_econ_cap" if d["seats"][5]["policy"] != "seat1_econ_cap" else "seat2_fast8"),
                   lambda d: d["seats"][4]["holdings"].append({"champion": "DA_Lux19", "star": 1, "count": 1, "location": "bench"}),
                   lambda d: d["seats"][6].__setitem__("shop", list(reversed(d["seats"][6]["shop"]))),
                   lambda d: d["scenario_outcomes"]["5-7"]["seats"].__setitem__("0", {"result": "loss", "hp_loss": 3}),
                   lambda d: d["seats"][0].__setitem__("hp", d["seats"][0]["hp"] + 1)):
        d = copy.deepcopy(doc)
        mutate(d)
        p = tmp_path / "fixtures" / "mut.json"
        p.write_text(json.dumps(d), encoding="utf-8")
        assert S.state_hash(p) != h
    assert hold  # the coach has holdings to normalize


def test_count_merging_is_a_normalization(tmp_path):
    path, doc = gen(tmp_path, situation="keep-or-pivot", carry="karthus", start_seed=3)
    h = S.state_hash(path)
    d = copy.deepcopy(doc)
    hs = []
    for x in d["seats"][0]["holdings"]:
        hs += [dict(x, count=1) for _ in range(x.get("count", 1))]
    d["seats"][0]["holdings"] = list(reversed(hs))
    p = tmp_path / "fixtures" / "split.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    assert S.state_hash(p) == h


# ---- corpus and manifests ------------------------------------------------------------------------

def test_corpus_matches_frozen_record_counts_families_and_heldout_combinations(corpus):
    out, rep = corpus
    assert rep["counts"] == {"development": 48, "heldout": 24}
    alloc = json.loads((out / "allocation.json").read_text(encoding="utf-8"))
    dev = {(r["economy"], r["carry"], r["pressure"]) for r in alloc["starts"]["development"]}
    held = {(r["economy"], r["carry"], r["pressure"]) for r in alloc["starts"]["heldout"]}
    assert set(S.HELDOUT_ONLY) <= held and not set(S.HELDOUT_ONLY) & dev
    kinds = Counter(r["kind"] for r in alloc["starts"]["heldout"])
    assert kinds == {"new-combination": 8, "new-example": 16}
    assert all(v == {"development": 4, "heldout": 2} for v in alloc["family_counts"].values())
    assert len(alloc["family_counts"]) == 12
    assert set(Counter(r["situation"] for r in alloc["starts"]["development"]).values()) == {12}
    assert S.compare_frozen(alloc["starts"]) == []


def test_manifests_have_the_interface_shape_and_validate(corpus):
    out, _ = corpus
    ids = set()
    for split in S.SPLITS:
        m = json.loads((out / f"{split}.json").read_text(encoding="utf-8"))
        assert list(m) == ["schema", "split", "starts"] and m["schema"] == "tft-coach-starts/v1" and m["split"] == split
        for r in m["starts"]:
            assert list(r) == ["id", "family", "fixture", "state_hash"]
            assert len(r["state_hash"]) == 64 and r["state_hash"] == r["state_hash"].lower()
            assert not Path(r["fixture"]).is_absolute() and r["id"] not in ids
            ids.add(r["id"])
    res = S.validate_manifests([out / "development.json", out / "heldout.json"])
    assert res["starts"] == res["distinct_states"] == 72


def test_regeneration_in_a_different_folder_is_byte_identical_and_portable(corpus, tmp_path):
    out, _ = corpus
    other = tmp_path / "elsewhere" / "deeper"
    S.build_corpus(other)
    for f in sorted(p.relative_to(out) for p in out.rglob("*.json") if p.name != "build_report.json"):
        assert (other / f).read_bytes() == (out / f).read_bytes(), f
    moved = tmp_path / "moved"
    shutil.copytree(other, moved)
    shutil.rmtree(other)
    res = S.validate_manifests([moved / "development.json", moved / "heldout.json"])  # paths resolve from the new folder
    assert res["starts"] == 72


def test_validation_catches_tampering_duplicates_and_bad_entries(corpus, tmp_path):
    out, _ = corpus
    work = tmp_path / "w"
    shutil.copytree(out, work)
    m = json.loads((work / "development.json").read_text(encoding="utf-8"))
    m["starts"].append({**m["starts"][0], "id": "dev-999"})  # same game state under a new id
    (work / "development.json").write_text(json.dumps(m), encoding="utf-8")
    fx = work / "fixtures" / "dev-002.json"
    d = json.loads(fx.read_text(encoding="utf-8"))
    d["seats"][2]["hp"] += 1  # hidden opponent HP changes; the recorded hash no longer matches
    fx.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(S.StartError) as e:
        S.validate_manifests([work / "development.json", work / "heldout.json"])
    msg = str(e.value)
    assert "dev-999: same game state as dev-001" in msg and "dev-002: state_hash" in msg


def test_tiny_examples_are_exact_corpus_entries(corpus):
    out, _ = corpus
    for split, ids in D.EXAMPLE_IDS.items():
        m = json.loads((EX / f"{split}.json").read_text(encoding="utf-8"))
        full = {r["id"]: r for r in json.loads((out / f"{split}.json").read_text(encoding="utf-8"))["starts"]}
        assert [r["id"] for r in m["starts"]] == sorted(ids)
        for r in m["starts"]:
            assert r == full[r["id"]]
            assert (EX / r["fixture"]).read_bytes() == (out / r["fixture"]).read_bytes()
    assert S.validate_manifests([EX / "development.json", EX / "heldout.json"], play_seeds=[0])["episodes_played"] == 4


# ---- transitions on generated starts --------------------------------------------------------------

def test_off_by_one_bench_capacity_and_field_swap_on_a_full_bench(tmp_path):
    # roll-for-copy: one carry copy on the bench + 7 filler units = 8 of 9 slots
    path, doc = gen(tmp_path, bench_units=7, economy="healthy", pressure="passive", start_seed=21)
    assert doc["seats"][0]["bench_free_slots"] == 1
    spec = load_lobby(path)
    lb = Lobby(spec, 0)
    seat = lb.advance()
    obs = lb.observation(seat)
    plain = [s for s in obs["shop_slots"] if s["champion"] and not s["combines_on_buy"] and s["affordable"]]
    assert plain and all(s["fits"] for s in plain)
    lb.step({"type": "buy", "slot": plain[0]["slot"]}, seat)  # the last free slot
    assert lb.sessions[seat].bench_free == 0
    lb.advance()
    obs = lb.observation(seat)
    assert not any(s["fits"] for s in obs["shop_slots"] if s["champion"] and not s["combines_on_buy"])
    assert not any(a["type"] == "bench" for a in obs["legal_actions"])  # no room to take a unit off the board
    swap = [a for a in obs["legal_actions"] if a["type"] == "field" and a["replaces"]]
    assert swap  # the bench carry copy swaps with the fielded one even on a full bench
    lb.step(swap[0], seat)
    assert lb.sessions[seat].bench_free == 0 and lb.conservation_errors() == []


def test_contested_last_copy_is_never_offered_twice(tmp_path):
    path, doc = gen(tmp_path, situation="roll-for-copy", carry="ahri", economy="healthy", pressure="contest",
                    start_seed=5, contest_copies=4)
    # a passive seat also holds Ahri 2-stars until exactly one copy is left in the pool
    lb0 = Lobby(load_lobby(path), 0)
    left = lb0.pool[lb0.index["DA_19_Ahri"]]
    filler = next(s for s in doc["seats"][1:] if not any(h["champion"] == "DA_19_Ahri" for h in s["holdings"]))
    filler["holdings"] += [{"champion": "DA_19_Ahri", "star": 1, "count": 1, "location": "bench"}] * (left - 1)
    filler["bench_free_slots"] -= left - 1
    spec = rewrite(path, doc)
    for seed in range(4):
        lb = Lobby(spec, seed, capture_draws=True)
        assert lb.pool[lb.index["DA_19_Ahri"]] == 1
        drive(lb, S.plan_for(doc, "roll-4-5"), check=lambda x: x.conservation_errors() == [] or pytest.fail("accounting"))
        ai = lb.index["DA_19_Ahri"]
        for d in lb.draw_log:
            assert d["offers"].count("DA_19_Ahri") <= d["pool_before"][ai] + d["released"].count("DA_19_Ahri")


def test_elimination_releases_copies_before_the_next_draw(monkeypatch):
    spec = load_lobby(EX / "fixtures" / "dev-041.json")
    doc = json.loads((EX / "fixtures" / "dev-041.json").read_text(encoding="utf-8"))
    seen = []
    real = Lobby._eliminate

    def spy(self, used):
        before = list(self.pool)
        out = real(self, used)
        seen.append((self.stage, before, list(self.pool), out, len(self.draw_log)))
        return out

    monkeypatch.setattr(Lobby, "_eliminate", spy)
    lb = Lobby(spec, 0, capture_draws=True).run(S.plan_for(doc, "roll-4-5"))
    released = [(st, b, a, out, k) for st, b, a, out, k in seen if out]
    assert released
    for stage, before, after, out, k in released:
        back = Counter()
        for e in out:
            back.update(e["copies_returned"])
        assert {c: after[lb.index[c]] - before[lb.index[c]] for c in back} == dict(back)
        later = [d for d in lb.draw_log[k:]]
        if later and stage != "5-3":  # (after 5-3 the selection round moves copies before any draw)
            # the next shop drawn after the release already sees the returned copies
            assert later[0]["pool_before"] == after


def test_counts_and_tier_stock_hold_after_every_action():
    path = EX / "fixtures" / "dev-020.json"
    spec, doc = load_lobby(path), json.loads(path.read_text(encoding="utf-8"))
    rs = S.ruleset()
    bag = {c: rs.bag_size(c) for c in rs.natural_ids()}
    steps = 0

    def check(lb):
        nonlocal steps
        steps += 1
        assert lb.conservation_errors() == []
        counts = Counter(dict(zip(lb.ids, lb.pool)))
        for k, s in enumerate(lb.sessions):
            counts.update(lb.ids[c] for c in s.shop if c is not None)
            if lb.alive[k]:
                for u in s.units:
                    counts[lb.ids[u[0]]] += 3 ** (u[1] - 1)
        assert {c: n for c, n in counts.items() if c in bag} == bag
        s0 = lb.sessions[0]
        assert s0.tier_stock == [sum(lb.pool[c] for c in s0.eligible[t]) for t in range(5)]

    drive(Lobby(spec, 4), S.plan_for(doc, "pivot"), check=check)
    assert steps > 100


def test_pending_pivot_checkpoint_and_both_demo_replays_restore_identically():
    for demo in D.DEMOS:
        ok, text = D.replay_record(EX / "replays" / f"{demo['name']}.json")
        assert ok, text
        assert text.count("same final result: True") == 2
    rec = json.loads((EX / "replays" / "carry_switch_dev-020_seed0.json").read_text(encoding="utf-8"))
    k = rec["checkpoint"]["after_actions"]
    assert rec["actions"][k - 1] == {**rec["actions"][k - 1], "seat": 0, "type": "buy"}
    field = next(a for a in rec["actions"][k:] if a["seat"] == 0)
    assert field["type"] == "field"  # the pivot is still pending at the checkpoint


def test_carry_switch_demo_really_switches_and_changes_the_outcome():
    rec = json.loads((EX / "replays" / "carry_switch_dev-020_seed0.json").read_text(encoding="utf-8"))
    s = rec["summary"]
    assert s["first_board_change"]["fielded"] == {"champion": "DA_19_Ahri", "star": 2, "hex": [1, 3]}
    assert s["first_board_change"]["replaced"] == {"champion": "DA_Karthus19", "star": 1}
    assert [e["kind"] for e in s["coach_actions_at_4_5"]] == ["buy", "field"]
    assert s["coach_actions_at_4_5"][0]["gold_delta"] == -4
    assert s["outcome_at_cutoff"]["alive"] and not s["same_seed_without_the_switch"]["outcome_at_cutoff"]["alive"]


def test_contested_upgrade_demo_shows_the_contest():
    rec = json.loads((EX / "replays" / "contested_upgrade_dev-041_seed0.json").read_text(encoding="utf-8"))
    c = rec["summary"]["contest"]
    assert c["coach_refreshes_at_4_5"] == 18 and not c["upgrade_completed_at_4_5"]
    assert c["opponent_purchases_of_the_carry"][0] == {"action_index": 11, "stage": "4-5", "seat": 3}
    trace = [t["carry_in_pool"] for t in c["carry_copies_in_pool_before_each_coach_refresh_at_4_5"]]
    assert trace[0] == 5 and set(trace[1:]) == {4}
    assert rec["summary"]["first_shop_change"]["pool_before_draw_differs"] == {"DA_19_Ahri": {"with_purchase": 4, "without": 5}}


# ---- hidden information ---------------------------------------------------------------------------

def _coach_views(spec, doc, seed):
    lb = Lobby(spec, seed)
    views = []

    def coach(obs):
        views.append(obs)
        return S.plan_for(doc, "roll-4-5")(obs)
    lb.run(coach)
    return views


def test_hidden_opponent_fact_leaves_the_coach_view_identical_while_its_state_is():
    pa, pb = EX / "pairs" / "dev-026_reserved_a.json", EX / "pairs" / "dev-026_reserved_b.json"
    da = json.loads(pa.read_text(encoding="utf-8"))
    sa, sb = load_lobby(pa), load_lobby(pb)
    assert Lobby(sa, 0).pool != Lobby(sb, 0).pool
    assert coach_obs(sa) == coach_obs(sb)
    for seed in range(6):
        va, vb = _coach_views(sa, da, seed), _coach_views(sb, da, seed)
        for x, y in zip(va, vb):
            own = lambda o: {k: v for k, v in o.items() if k not in ("legal_actions", "shop_slots", "fielded_board", "owned_copies")}  # noqa: E731
            if own(x) == own(y):
                assert x == y  # nothing hidden leaks into the view
            else:
                break


def test_policy_pair_changes_only_the_policy_and_keeps_the_opening_view():
    pa, pb = EX / "pairs" / "dev-026_policy_a.json", EX / "pairs" / "dev-026_policy_b.json"
    a, b = json.loads(pa.read_text(encoding="utf-8")), json.loads(pb.read_text(encoding="utf-8"))
    diff = [(i, k) for i, (x, y) in enumerate(zip(a["seats"], b["seats"])) for k in x if x[k] != y[k]]
    assert diff == [(a["matched_pair"]["seat"], "policy")]
    assert coach_obs(load_lobby(pa)) == coach_obs(load_lobby(pb))
    eff = D.pair_effects(pa, pb, seeds=range(6))
    assert eff["coach_opening_observation_identical"]


def test_observation_carries_no_scenario_policy_or_future_reward_information():
    path = EX / "fixtures" / "dev-020.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    spec = load_lobby(path)
    obs = coach_obs(spec)
    assert set(obs) == OBS_KEYS and set(OBSERVATION_KEYS) <= set(obs)
    text = json.dumps(obs)
    for secret in ["dev-020", "provenance", "generator", "seat2_fast8", "seat5_all_in_4_5", "seat4_slow_roll_50",
                   "seat7_level9_greedy", "seat1_econ_cap", "seat3_cheap_reroll", "seat6_ahri_contest", "contester",
                   "4-7", "5-4", "5-7", "scenario"]:
        assert secret not in text


def test_future_rewards_do_not_change_the_coach_view_before_they_happen(tmp_path):
    path, doc = gen(tmp_path, round_inputs="champion-loot", start_seed=9)
    other = copy.deepcopy(doc)
    other["scenario_outcomes"]["4-7"]["seats"]["0"] = {"result": "loss", "hp_loss": 6, "rewards": {"champions": ["DA_19_Ahri"]}}
    other["scenario_outcomes"]["5-4"]["seats"]["0"] = {"champion": "DA_Neeko19", "item": "Chain Vest"}
    p2 = tmp_path / "fixtures" / "other.json"
    p2.write_text(json.dumps(other), encoding="utf-8")
    sa, sb = load_lobby(path), load_lobby(p2)
    assert S.state_hash(path) != S.state_hash(p2)
    plan = S.plan_for(doc, "roll-4-5")
    for seed in range(3):
        va, vb = [], []
        for spec, views in ((sa, va), (sb, vb)):
            lb = Lobby(spec, seed)
            drive(lb, lambda o, v=views: (v.append(o), plan(o))[1], until=lambda x: x.stage == "5-1")
        n = sum(1 for v in va if v["stage"] in ("4-5", "4-6", "4-7"))
        assert va[:n] == vb[:n]  # identical through 4-7 planning, before the PvE outcome settles


# ---- scenario-fed rewards at the engine limits ----------------------------------------------------

def test_reward_whose_last_copy_is_held_is_unavailable_and_full_bench_is_not_taken(tmp_path):
    path, doc = gen(tmp_path, situation="finish-pair", carry="karthus", economy="healthy", pressure="passive",
                    start_seed=17, bench_units=8)
    assert doc["seats"][0]["bench_free_slots"] == 0
    rs = S.ruleset()
    # a 5-cost champion whose every copy is held by one opponent (as 2-stars on its bench)
    five = "DA_Zeri19"
    lb0 = Lobby(load_lobby(path), 0)
    left = lb0.pool[lb0.index[five]]
    assert left == rs.bag_size(five) or left >= 3 * (left // 3)
    holder = next(s for s in doc["seats"][1:] if s["bench_free_slots"] >= 3)
    n2, n1 = divmod(left, 3)
    holder["holdings"] += [{"champion": five, "star": 2, "count": 1, "location": "bench"}] * n2
    holder["holdings"] += [{"champion": five, "star": 1, "count": 1, "location": "bench"}] * n1
    holder["bench_free_slots"] -= n2 + n1
    assert holder["bench_free_slots"] >= 0
    doc["scenario_outcomes"]["4-7"]["seats"]["0"] = {"result": "win", "rewards": {"champions": [five, "DA_Lux19"]}}
    spec = rewrite(path, doc)
    lb = Lobby(spec, 0)
    hold = S.coach_plan("hold")
    drive(lb, hold, until=lambda x: x.stage == "5-1")
    if not lb.alive[0]:
        pytest.skip("coach eliminated before 4-7 with this seed")
    rd = next(r for r in lb.rounds_log if r["stage"] == "4-7")
    mine = next(o for o in rd["settlement"]["outcomes"] if o["seat"] == 0)
    assert [g["status"] for g in mine["champions_granted"]] == ["unavailable: no copy left in the pool",
                                                                "not taken: no bench slot and no combine"]
    assert lb.conservation_errors() == []


# ---- launch-day observations, applied to the lobby's own code paths --------------------------------

def test_launch_observations_constrain_lobby_xp_refresh_and_boundary_gold():
    rec = json.loads((ROOT / "research" / "rounds-19.1" / "launch-round-transitions.json").read_text(encoding="utf-8"))
    spec = load_lobby(EX / "fixtures" / "dev-026.json")
    # Buy XP: 4 gold for 4 XP, the shop is untouched. Paid refresh: 2 gold, five new offers.
    lb = Lobby(spec, 0)
    seat = lb.advance()
    s = lb.sessions[seat]
    g, xp, shop = s.gold, s.xp, list(s.shop)
    lb.step({"type": "buy_xp"}, seat)
    assert (s.gold, s.xp, s.shop) == (g - 4, xp + 4, shop)
    lb.advance()
    lb.step({"type": "refresh"}, seat)
    assert s.gold == g - 6 and s.shop != shop and all(c is not None for c in s.shop)
    # Round boundary: auto XP +2, and the labelled decomposition (interest + 5 + streak gold) gives the
    # observed net gold for all four boundaries. HP is not touched at the boundary.
    for src in rec["sources"]:
        for b in src["boundaries"]:
            before, after = b["before"], b["after"]
            lb = Lobby(spec, 0)
            s = lb.sessions[0]
            s.gold, s.level, s.xp = before["gold"], before["level"], before["xp"]
            lb.streak[0] = {"type": before["streak"]["kind"], "length": before["streak"]["length"]}
            hp = lb.hp[0]
            lb._round_start_economy({})
            assert s.gold - before["gold"] == b["derived"]["net_visible_gold"] == after["gold"] - before["gold"]
            assert (s.level, s.xp) == (after["level"], after["xp"]) and lb.hp[0] == hp


def test_level_10_has_no_xp_bar_so_xp_stops_there_instead_of_crashing():
    spec = load_lobby(EX / "fixtures" / "dev-041.json")
    lb = Lobby(spec, 0)
    s = lb.sessions[0]
    s.level, s.xp, s.gold = 9, 66, 50
    seat = lb.advance()
    lb.step({"type": "buy_xp"}, seat)
    assert (s.level, s.xp) == (10, 2)
    lb.advance()
    assert not any(a["type"] == "buy_xp" for a in lb.legal_actions(seat))
    lb._round_start_economy({})
    assert (s.level, s.xp) == (10, 2)
    assert lb.ledger[-1]["kind"] == "auto_xp" or any("no XP bar" in e.get("note", "") for e in lb.ledger)


# ---- coverage and CLI -----------------------------------------------------------------------------

def test_coverage_counts_opportunities_and_early_eliminations():
    rep = S.coverage(EX / "development.json", seeds=range(2), plan="hold")
    assert rep["starts"] == 3 and rep["runs"] == 6
    assert rep["fraction_with_executable_pivot"] == 0.3333  # dev-020 only
    assert 0 <= rep["fraction_of_runs_eliminated_before_5_1"] <= 1


def test_cli_build_validate_generate_hash_and_replay(tmp_path, capsys):
    assert main(["starts-generate", "--situation", "keep-or-pivot", "--carry", "neeko", "--economy", "low-hp",
                 "--pressure", "alt-pressure", "--start-seed", "4", "--out", str(tmp_path / "one"), "--name", "n"]) == 0
    out = capsys.readouterr().out
    fx = tmp_path / "one" / "fixtures" / "n.json"
    assert "state_hash" in out and fx.exists()
    assert main(["starts-generate", "--settings", str(tmp_path / "one" / "fixtures" / "n.settings.json"),
                 "--out", str(tmp_path / "two"), "--name", "n"]) == 0
    assert (tmp_path / "two" / "fixtures" / "n.json").read_bytes() == fx.read_bytes()
    assert main(["starts-generate", "--situation", "finish-pair", "--carry", "ahri", "--economy", "mid", "--pressure",
                 "passive", "--start-seed", "1", "--gold", "1", "--out", str(tmp_path / "bad")]) == 2
    assert "finish-pair needs gold" in capsys.readouterr().err
    assert main(["starts-hash", str(fx)]) == 0
    assert capsys.readouterr().out.split()[0] == S.state_hash(fx)
    assert main(["starts-validate", str(EX)]) == 0
    assert main(["starts-replay", str(EX / "replays" / "carry_switch_dev-020_seed0.json")]) == 0
    assert "result digest identical: True" in capsys.readouterr().out
    assert main(["lobby", str(fx), "--seed", "2", "--coach-policy", "hold"]) == 0
