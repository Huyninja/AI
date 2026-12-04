"""Eight-seat lobby from 4-5: shared pool, interleaved planning, pairings, ghosts, eliminations, save/replay."""

import itertools
import json

import pytest

from tft_set19.cli import main
from tft_set19.combat.board import board_from_dict
from tft_set19.combat.data import load_rules, load_units
from tft_set19.combat.sim import run_fight
from tft_set19.episode import Episode, load_episode
from tft_set19.lobby import COMBAT_ROSTER, EXCLUDED_FROM_COMBAT, Lobby, LobbyError, load_lobby, replay
from tft_set19.opponent_policies import OBSERVATION_KEYS, make_policy

from .conftest import ROOT

FIXTURE = ROOT / "lobbies" / "ahri_lobby_4-5.json"
AHRI, TARIC = "DA_19_Ahri", "DA_Taric19"
COACH = make_policy("seat6_ahri_contest")
HOLD = {"type": "hold"}


def norm(x):
    return json.loads(json.dumps(x))


def lobby(patch=None, seed=19):
    return Lobby(load_lobby(FIXTURE, patch), seed)


def play(lb, coach=COACH, check=None):
    """Drive every seat one action at a time; ``check(lb)`` runs after each action."""
    while not lb.done:
        seat = lb.acting_seat()
        obs = lb.observation(seat)
        a = coach(obs) if seat == lb.spec.coach_seat else lb.policies[seat](obs)
        assert any(a is x or a == x for x in obs["legal_actions"])
        lb.step(a, seat)
        if check:
            check(lb)
    return lb


def test_fixture_seats_and_shared_pool():
    lb = lobby()
    assert len(lb.sessions) == 8 and lb.spec.coach_seat == 0 and lb.spec.seats[0].policy is None
    assert all(s.policy for s in lb.spec.seats[1:])
    assert all(s.pool is lb.pool for s in lb.sessions)                      # one shared pool
    assert all(s.tier_stock is lb.sessions[0].tier_stock for s in lb.sessions)
    assert lb.conservation_errors() == []
    ahri = lb.copies(AHRI)
    assert ahri["held"] == {0: 2, 6: 2} and ahri["pool"] + sum(ahri["shops"].values()) == 6
    assert lb.copies(TARIC)["held"] == {0: 1, 1: 9, 2: 1, 3: 3, 4: 3, 5: 1, 6: 1}


def test_full_run_keeps_copy_accounting_and_carries_survivors_into_4_6():
    lb = play(lobby(), check=lambda lb: lb.conservation_errors() == [] or pytest.fail(lb.conservation_errors()))
    r = lb.result()
    assert (r["phase"], r["stopped_at"]) == ("done", "4-7")
    r45, r46 = r["rounds"]
    assert r45["stage"] == "4-5" and r46["stage"] == "4-6"
    out = [e["seat"] for e in r45["settlement"]["eliminated"]]
    assert out == [7] and r["seats"][7]["placement"] == 8 and not r["seats"][7]["alive"]
    assert sorted(r46["order"]) == [0, 1, 2, 3, 4, 5, 6]                    # survivors only
    assert {s for a in r["actions"] if a["stage"] == "4-6" for s in [a["seat"]]} <= set(range(7))
    types = {a["type"] for a in r["actions"]}
    assert {"buy", "sell", "refresh", "buy_xp", "hold"} <= types


def test_every_seat_sees_only_its_own_observation():
    lb = lobby()
    seat = lb.acting_seat()
    for other in range(8):
        if other != seat:
            with pytest.raises(LobbyError):
                lb.observation(other)
            assert lb.legal_actions(other) == []
    obs = lb.observation(seat)
    assert set(OBSERVATION_KEYS) <= set(obs)
    # the same player-view contract as the episode (codex/coach-observation)
    ep_obs = Episode(load_episode(ROOT / "episodes" / "ahri_pair_vs_taric3_4-5_to_4-6.json"), 19, 0).observation()
    assert set(obs) == set(ep_obs)
    assert set(obs["shop_slots"][0]) <= set(ep_obs["shop_slots"][0]) | {"slot", "champion"}
    assert "pool" not in json.dumps(obs) and "seat" not in obs
    assert obs["owned_copies"] == {u["champion"]: sum(3 ** (v["star"] - 1) for v in obs["board"] + obs["bench"]
                                                      if v["champion"] == u["champion"]) for u in obs["board"] + obs["bench"]}
    obs["gold"] = 999                                           # detached: editing the view changes nothing
    obs["board"].clear()
    assert lb.sessions[seat].gold != 999 and lb.observation(seat)["board"]
    with pytest.raises(LobbyError):
        lb.step(HOLD, seat=(seat + 1) % 8)
    with pytest.raises(LobbyError):
        lb.step({"type": "buy", "slot": 9})
    buy = next(a for a in lb.legal_actions(seat) if a["type"] == "buy")
    with pytest.raises(LobbyError):
        lb.step({**buy, "champion": "DA_Lux19" if buy["champion"] != "DA_Lux19" else AHRI})  # wrong champion


def test_runs_are_deterministic_and_seed_dependent():
    a, b = play(lobby()).result(), play(lobby()).result()
    assert norm(a) == norm(b)
    c = play(lobby(seed=20)).result()
    assert norm(c)["actions"] != norm(a)["actions"]


@pytest.mark.parametrize("stop", [1, 37, 59, 70])
def test_save_restore_at_any_point_matches_the_uninterrupted_run(stop):
    full = norm(play(lobby()).result())
    lb = lobby()
    while len(lb.actions) < stop:
        seat = lb.acting_seat()
        obs = lb.observation(seat)
        lb.step(COACH(obs) if seat == 0 else lb.policies[seat](obs), seat)
    back = Lobby.restore(norm(lb.save()))
    assert back.conservation_errors() == [] and back.acting_seat() == lb.acting_seat()
    assert norm(play(back).result()) == full


def test_replay_from_the_action_log_and_divergence_is_caught():
    full = play(lobby()).result()
    again = replay(load_lobby(FIXTURE), 19, full["actions"])
    assert norm(again.result()) == norm(full)
    bad = [dict(a) for a in full["actions"]]
    i = next(k for k, a in enumerate(bad) if a["seat"] != 0 and a["type"] == "refresh")
    bad[i] = {**bad[i], "type": "hold"}
    with pytest.raises(LobbyError, match="diverged"):
        replay(load_lobby(FIXTURE), 19, bad)


# ---- contested last copy -----------------------------------------------------------------

LAST_AHRI = {"seats": {"4": {"holdings": [{"champion": TARIC, "star": 2, "count": 1, "location": "board"},
                                         {"champion": AHRI, "star": 2, "count": 1, "location": "board"},
                                         {"champion": AHRI, "star": 1, "count": 2, "location": "bench"}],
                             "bench_free_slots": 4},
                       "0": {"shop": [AHRI, "DA_Elise19", "DA_Camille19", "DA_Amumu19", "DA_Braum19"]}}}


def test_contested_last_copy_reserved_in_one_shop_never_appears_in_another():
    """10 Ahri: coach 2, seat 6 2, seat 4 5, and the last one reserved in the coach's opening shop."""
    lb = lobby(LAST_AHRI)
    assert lb.copies(AHRI) == {"bag": 10, "pool": 0, "shops": {0: 1}, "held": {0: 2, 4: 5, 6: 2}}
    lb.step({"type": "lock"}, 0)                       # the coach keeps the offer while everyone else acts
    seen_elsewhere = []
    while lb.acting_seat() != 0:
        seat = lb.acting_seat()
        lb.step(lb.policies[seat](lb.observation(seat)), seat)
        seen_elsewhere += [k for k, s in enumerate(lb.sessions) if k != 0 and lb.index[AHRI] in s.shop]
    assert seen_elsewhere == []
    assert sum(1 for a in lb.actions if a["seat"] == 6 and a["type"] == "refresh") > 0  # seat 6 rolled for it
    lb.step({"type": "buy", "slot": 0}, 0)
    assert lb.copies(AHRI) == {"bag": 10, "pool": 0, "shops": {}, "held": {0: 3, 4: 5, 6: 2}}
    assert [(u["champion"], u["star"]) for u in lb.snapshot(0)["board"] if u["champion"] == AHRI] == [(AHRI, 2)]
    play(lb, coach=lambda o: HOLD)
    assert lb.conservation_errors() == []


def test_contested_last_copy_in_the_pool_goes_to_one_seat_at_most():
    patch = {"seats": {"4": LAST_AHRI["seats"]["4"]}}
    for seed in range(19, 27):
        lb = play(lobby(patch, seed), coach=make_policy("seat6_ahri_contest"),
                  check=lambda lb: lb.conservation_errors() == [] or pytest.fail(lb.conservation_errors()))
        held = {k: v for k, v in lb.copies(AHRI)["held"].items() if k in (0, 6)}
        assert sum(held.values()) <= 5 and sorted(held.values()) in ([2, 2], [2, 3])
        winners = [k for k in (0, 6) if lb.copies(AHRI)["held"].get(k) == 3]
        assert len(winners) <= 1


# ---- ghost ---------------------------------------------------------------------------------

DOOMED = {"seats": {"7": {"hp": 1, "holdings": [{"champion": "DA_Lux19", "star": 1, "count": 1, "location": "board"}]}}}


def test_simulated_ghost_reserves_no_extra_units(monkeypatch):
    """Seat 7 has no roster unit and 1 HP, so it is out at 4-5; 4-6 has seven seats and one ghost."""
    lb = lobby(DOOMED)
    seen = {}
    real_fight = Lobby._fight

    def spy(self, blue, red, trial):
        if self.stage == "4-6" and trial % 100 == 3:  # the ghost fight comes after the three real pairs
            seen["before"] = (list(self.pool), [list(s.shop) for s in self.sessions],
                              [json.dumps(s.units) for s in self.sessions], self.conservation_errors())
        out = real_fight(self, blue, red, trial)
        if "before" in seen and "after" not in seen:
            seen["after"] = (list(self.pool), [list(s.shop) for s in self.sessions],
                             [json.dumps(s.units) for s in self.sessions], self.conservation_errors())
        return out
    monkeypatch.setattr(Lobby, "_fight", spy)
    play(lb)
    st = lb.rounds_log[1]["settlement"]
    assert [e["seat"] for e in lb.rounds_log[0]["settlement"]["eliminated"]] == [7]
    me, src = st["ghost"]
    assert seen["before"] == seen["after"] and seen["after"][3] == []
    ghost_fight = st["fights"][-1]
    assert ghost_fight["ghost_of"] == src and [o["seat"] for o in ghost_fight["outcomes"]] == [me]
    real = [f for f in st["fights"][:-1] if src in (f["blue"], f["red"])]
    assert len(real) == 1  # the ghost's owner is settled once, by its own fight
    owner = [o for f in st["fights"] for o in f["outcomes"] if o["seat"] == src]
    assert len(owner) == 1


def test_elimination_returns_every_copy_and_shop_offer():
    lb = lobby(DOOMED)
    pool_before = list(lb.pool)
    held7 = {lb.ids[u[0]]: 3 ** (u[1] - 1) for u in lb.sessions[7].units}
    play(lb)
    e = lb.rounds_log[0]["settlement"]["eliminated"][0]
    assert e["seat"] == 7 and e["placement"] == 8 and lb.sessions[7].units == [] and lb.sessions[7].shop == [None] * 5
    for cid, n in held7.items():
        assert e["copies_returned"][cid] >= n          # holdings, plus any copies in its shop
    assert sum(e["copies_returned"].values()) == len(held7) + 5 and lb.conservation_errors() == []
    assert pool_before != list(lb.pool)


# ---- restricted combat roster ------------------------------------------------------------------

def test_restricted_roster_is_explicit_and_every_lineup_pair_resolves():
    assert set(COMBAT_ROSTER) == {TARIC, AHRI, "DA_Karthus19", "DA_Neeko19"}
    assert "DA_Syndra19" in EXCLUDED_FROM_COMBAT
    U, R = load_units(), load_rules().with_timing_profile("live")
    carries = [None] + [(c, s) for c in (AHRI, "DA_Neeko19") for s in (1, 2)] + [("DA_Karthus19", s) for s in (1, 2, 3)]
    lineups = [(f, c) for f in (None, 1, 2, 3) for c in carries if f or c]

    def board(f, c):
        u = [{"champion": TARIC, "star": f, "row": 1, "col": 4, "slot": "f"}] if f else []
        return board_from_dict({"name": "x", "units": u + ([{"champion": c[0], "star": c[1], "row": 1, "col": 3,
                                                               "slot": "c"}] if c else [])})
    for a, b in itertools.product(lineups, repeat=2):
        run_fight(board(*a), board(*b), U, R, seed=19, trial=0)


def test_lineup_uses_only_roster_units_and_skips_kda_three_stars():
    lb = lobby({"seats": {"0": {"holdings": [{"champion": AHRI, "star": 3, "count": 1, "location": "board"},
                                             {"champion": "DA_Neeko19", "star": 1, "count": 1, "location": "bench"},
                                             {"champion": "DA_Lux19", "star": 2, "count": 1, "location": "board"}],
                                "bench_free_slots": 1},
                          "6": {"holdings": [{"champion": TARIC, "star": 1, "count": 1, "location": "board"}]}}})
    assert lb.lineup(0) == [{"champion": "DA_Neeko19", "star": 1, "row": 1, "col": 3}]
    assert lb.lineup(1) == [{"champion": TARIC, "star": 3, "row": 1, "col": 4}]


def test_empty_boards_lose_and_two_empty_boards_draw():
    lb = lobby()
    f = lb._fight([], [{"champion": TARIC, "star": 1, "row": 1, "col": 4}], trial=0)
    assert f["winner"] == "red" and f["red_left"] == [1]
    assert lb._fight([], [], trial=0)["winner"] is None


def test_cli_run_replay_save_restore(tmp_path, capsys):
    run, save, rest = tmp_path / "run.json", tmp_path / "save.json", tmp_path / "rest.json"
    coach = tmp_path / "coach.json"
    assert main(["lobby", str(FIXTURE), "--coach-policy", "seat6_ahri_contest", "--json", str(run),
                 "--coach-log", str(coach)]) == 0
    assert main(["lobby", str(FIXTURE), "--replay", str(run)]) == 0
    assert "result identical: True" in capsys.readouterr().out
    assert main(["lobby", str(FIXTURE), "--coach-policy", "seat6_ahri_contest", "--stop-after", "50",
                 "--save", str(save)]) == 0
    assert main(["lobby", "--restore", str(save), "--coach-policy", "seat6_ahri_contest", "--json", str(rest)]) == 0
    assert json.loads(rest.read_text(encoding="utf-8")) == json.loads(run.read_text(encoding="utf-8"))
    again = tmp_path / "again.json"
    assert main(["lobby", str(FIXTURE), "--coach-actions", str(coach), "--json", str(again)]) == 0
    assert json.loads(again.read_text(encoding="utf-8")) == json.loads(run.read_text(encoding="utf-8"))


# ---- an opponent's purchase and the coach's shop -----------------------------------------------

def test_opponent_purchase_changes_the_coachs_later_shop_seed_115():
    """Seed 115: seat 6 buys an Ahri at 4-5. Replaying the identical log with that purchase replaced by a skipped
    turn leaves exactly one extra Ahri in the pool once seat 6's shop is redrawn, and the coach's 4-7 opening shop
    (same random numbers) offers Ahri in slot 4 instead of Aurora."""
    from tft_set19.lobby import shop_effect
    r = shop_effect(load_lobby(FIXTURE), 115, COACH, 6, AHRI)
    rp = r["removed_purchase"]
    assert (rp["seat"], rp["champion"], rp["stage"]) == (6, AHRI, "4-5")
    f = r["first_difference"]
    assert (f["draw"]["stage"], f["draw"]["kind"], f["draw"]["number"]) == ("4-7", "free", 0)
    assert f["slots_changed"] == [4]
    assert f["coach_offers"]["with_purchase"][4] == "DA_Aurora19" and f["coach_offers"]["without"][4] == AHRI
    assert f["pool_before_draw_differs"] == {AHRI: {"with_purchase": 4, "without": 5}}
    assert r["unbought_copy_returned_to_pool"]["when"] == "round_start"
    w, wo = r["logs"]["with_purchase"], r["logs"]["without_purchase"]
    assert len(w) == len(wo) and [a for a in wo if a["type"] == "skip"] == [wo[rp["action_index"]]]
    assert all(x == y for k, (x, y) in enumerate(zip(w, wo)) if k != rp["action_index"])
    for res in r["results"].values():
        assert res["conservation_errors"] == []


def test_one_extra_copy_can_change_a_different_champion_in_the_coachs_shop_seed_44():
    from tft_set19.lobby import shop_effect
    r = shop_effect(load_lobby(FIXTURE), 44, COACH, 6, AHRI)
    f = r["first_difference"]
    assert f["pool_before_draw_differs"] == {AHRI: {"with_purchase": 4, "without": 5}}
    assert AHRI not in f["coach_offers"]["with_purchase"] + f["coach_offers"]["without"]
    assert len(f["slots_changed"]) == 1  # another 4-cost is picked from the same random number


def test_log_replay_with_a_skip_and_policy_overrides(tmp_path):
    from tft_set19.lobby import replay_log
    base = play(lobby())
    again = replay_log(load_lobby(FIXTURE), 19, base.actions)
    assert norm(again.result()) == norm(base.result())
    lb = Lobby(load_lobby(FIXTURE), 19, overrides={6: "hold"})
    play(lb)
    assert {a["type"] for a in lb.actions if a["seat"] == 6} == {"hold"}
    back = Lobby.restore(norm(lb.save()))
    assert back.overrides == {6: "hold"} and norm(back.result()) == norm(lb.result())
    with pytest.raises(LobbyError):
        Lobby(load_lobby(FIXTURE), 19, overrides={0: "hold"})  # the coach seat has no scripted policy
    assert main(["lobby", str(FIXTURE), "--override-seat", "6=hold", "--json", str(tmp_path / "o.json")]) == 0
    assert main(["lobby", str(FIXTURE), "--replay", str(tmp_path / "o.json")]) == 0
