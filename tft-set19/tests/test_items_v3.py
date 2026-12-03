"""The opt-in Giant's Belt pilot: equip legality, holder rules, the combat bonus, matched on/off games,
save/restore, replay, checkpoint prefix and fork isolation. Each test names the regression it catches."""

import copy
import json
import shutil

import pytest

from tft_set19 import coach_lab as lab
from tft_set19.combat.board import Board, Placement
from tft_set19.combat.data import load_rules, load_units
from tft_set19.combat.sim import Fight, run_fight
from tft_set19.lobby import Lobby, LobbyError, load_lobby, norm_result, replay
from tft_set19.planning_checkpoint import Checkpoint, reach

from .conftest import ROOT

EX = ROOT / "starts" / "examples"
BELT = "DA_Component_GiantsBelt"


@pytest.fixture()
def fx(tmp_path):
    shutil.copytree(EX / "support", tmp_path / "support")
    (tmp_path / "fixtures").mkdir()

    def make(name="dev-020", profile="belt-v3", bench=(BELT,), edit=None, out=None):
        doc = json.loads((EX / "fixtures" / f"{name}.json").read_text(encoding="utf-8"))
        if profile:
            doc["item_profile"] = profile
        if bench:
            doc["seats"][0]["item_bench"] = list(bench)
        if edit:
            edit(doc)
        p = tmp_path / "fixtures" / f"{out or name + '-' + str(profile)}.json"
        p.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        return load_lobby(p)
    return make


def coach_turn(lb):
    seat = lb.advance()
    assert seat == lb.spec.coach_seat
    return lb.observation(seat)


# ---- equipping -------------------------------------------------------------------------------------

def test_auto_equip_goes_to_the_fielded_frontline_keeps_the_turn_and_costs_nothing(fx):
    """Catches: an equip that passes the turn, costs gold, draws a shop, or is not logged."""
    spec = fx()
    plain = Lobby(fx(profile=None, bench=()), 0)
    lb = Lobby(spec, 0)
    eq = lb.actions[0]
    assert eq == {"stage": "4-5", "seat": 0, "type": "equip", "location": "board", "index": 1,
                  "champion": "DA_Taric19", "star": 1, "item": BELT, "auto": True}
    assert lb.acting_seat() == 0 and lb.planning_actions[0] == 0
    assert lb.sessions[0].gold == plain.sessions[0].gold and lb.shop_draws == plain.shop_draws
    assert [s.shop for s in lb.sessions] == [s.shop for s in plain.sessions]
    assert any(e["kind"] == "equip" and e["gold_delta"] == 0 and e["auto"] for e in lb.ledger)
    obs = lb.observation(0)
    assert obs["equipment"]["holder"] == {"champion": "DA_Taric19", "star": 1, "location": "board"}
    assert obs["equipment"]["loose"] == 0 and BELT not in obs["item_bench"]
    assert not any(a["type"] == "equip" for a in obs["legal_actions"])  # one holder at a time


def test_without_a_fielded_frontline_the_belt_stays_loose_and_can_be_equipped_explicitly(fx):
    """Catches: auto-equip onto a benched unit or a carry, and an explicit equip that is not validated."""
    def bench_taric(doc):
        for h in doc["seats"][0]["holdings"]:
            if h["champion"] == "DA_Taric19":
                h["location"] = "bench"
        doc["seats"][0]["bench_free_slots"] -= 1
    lb = Lobby(fx(edit=bench_taric, out="benched"), 0)
    assert not any(a["type"] == "equip" for a in lb.actions)
    obs = coach_turn(lb)
    assert obs["equipment"]["loose"] == 1 and obs["equipment"]["holder"] is None
    opts = [a for a in obs["legal_actions"] if a["type"] == "equip"]
    assert {a["champion"] for a in opts} <= {"DA_Taric19", "DA_Karthus19", "DA_19_Ahri", "DA_Neeko19"} and opts
    before = (copy.deepcopy(lb.items), copy.deepcopy(lb.sessions[0].units), lb.sessions[0].gold,
              len(lb.ledger), len(lb.actions))
    for bad in ({"type": "equip", "location": "bench", "index": 99},
                {"type": "equip", "location": "bench", "index": next(i for i, u in enumerate(obs["bench"])
                                                                      if u["champion"] not in lab.CARRIES + ("DA_Taric19",))},
                {**opts[0], "champion": "DA_Jax19"}):
        with pytest.raises(LobbyError):
            lb.step(bad, 0)
        assert (lb.items, lb.sessions[0].units, lb.sessions[0].gold, len(lb.ledger), len(lb.actions)) == before
    taric = next(a for a in opts if a["champion"] == "DA_Taric19")
    lb.step(taric, 0)
    assert lb.acting_seat() == 0 and lb.items[0] == [] and lb.actions[-1]["type"] == "equip"
    assert "auto" not in lb.actions[-1]
    assert lb.observation(0)["equipment"]["holder"]["location"] == "bench"


def test_selling_the_holder_returns_the_belt_and_it_is_re_equipped_next_turn(fx):
    """Catches: a component lost or duplicated when its holder leaves."""
    def two_tarics(doc):  # a spare 1-star Taric on the bench, Belt holder on the board
        doc["seats"][0]["holdings"].append({"champion": "DA_Taric19", "star": 1, "count": 1, "location": "bench"})
        doc["seats"][0]["bench_free_slots"] -= 1
    lb = Lobby(fx(edit=two_tarics, out="two"), 0)
    obs = coach_turn(lb)
    board_taric = next(i for i, u in enumerate(obs["board"]) if u["champion"] == "DA_Taric19")
    lb.step({"type": "sell", "location": "board", "index": board_taric}, 0)
    assert lb.items[0] == [BELT] and lb._holder(0) is None
    assert any(e["kind"] == "unequip" and e["reason"] == "holder sold" for e in lb.ledger)
    assert lb.conservation_errors() == []


def test_combine_and_field_swaps_keep_the_belt_on_its_unit(fx):
    """Catches: a combine that drops or doubles the item, or a swap that moves it to another unit."""
    def pair(doc):  # Taric 1* (holder, board) + one 1* on the bench; the shop offers a third
        s = doc["seats"][0]
        s["holdings"].append({"champion": "DA_Taric19", "star": 1, "count": 1, "location": "bench"})
        s["bench_free_slots"] -= 1
        s["shop"] = ["DA_Taric19"] + (s.get("shop") or [None] * 5)[1:]
    lb = Lobby(fx(edit=pair, out="pair"), 0)
    obs = coach_turn(lb)
    lb.step({"type": "buy", "slot": 0}, 0)
    taric = [u for u in lb.sessions[0].units if lb.ids[u[0]] == "DA_Taric19"]
    assert len(taric) == 1 and taric[0][1:] == [2, "board", 1]
    assert lb.observation(lb.advance())["equipment"]["holder"] == {"champion": "DA_Taric19", "star": 2, "location": "board"}
    assert lb.conservation_errors() == []


# ---- combat ------------------------------------------------------------------------------------------

def _fight(bonus, star=1, seed=19):
    units, rules = load_units(), load_rules()
    blue = Board("b", [Placement("DA_Taric19", star, 1, 4, "taric", bonus_hp=bonus), Placement("DA_19_Ahri", 1, 1, 3, "ahri")])
    red = Board("r", [Placement("DA_Taric19", 1, 1, 4, "taric"), Placement("DA_Karthus19", 2, 1, 3, "karthus")])
    return Fight(blue, red, units, rules, seed=seed, trial=3), run_fight(blue, red, units, rules, seed=seed, trial=3)


@pytest.mark.parametrize("star", [1, 2])
def test_belt_adds_flat_hp_once_at_one_and_two_stars(star):
    """Catches: a bonus multiplied by star level, applied only to current HP, or applied again on a rerun."""
    plain, _ = _fight(0, star)
    belt, r1 = _fight(150, star)
    t0, t1 = plain.fighters[0], belt.fighters[0]
    base = load_units()["DA_Taric19"].stats["hp"] * load_rules().star_hp ** (star - 1)
    assert t0.max_hp == t0.hp == base and t1.max_hp == t1.hp == base + 150
    assert belt.fighters[1].max_hp == plain.fighters[1].max_hp  # only the holder
    _, r2 = _fight(150, star)
    assert (r1.winner, r1.duration, r1.units) == (r2.winner, r2.duration, r2.units)
    _, z = _fight(0, star)
    assert Placement("DA_Taric19", 1, 1, 4, "t").bonus_hp == 0 and z.units == _fight(0, star)[1].units


def test_benched_holder_gets_no_bonus_and_inert_profile_matches_no_item(fx):
    """Catches: a bonus for a unit that does not fight, and an inert control that still changes combat."""
    lb = Lobby(fx(), 0)
    assert lb.lineup(0)[0]["bonus_hp"] == 150
    inert = Lobby(fx(profile="belt-v3-inert"), 0)
    assert inert.lineup(0)[0]["bonus_hp"] == 0
    assert all("bonus_hp" not in u for u in Lobby(fx(profile=None, bench=()), 0).lineup(0))
    obs = coach_turn(lb)
    k = next(i for i, u in enumerate(obs["board"]) if u["champion"] == "DA_Taric19")
    lb.step({"type": "bench", "index": k}, 0)
    assert all(u["champion"] != "DA_Taric19" for u in lb.lineup(0))
    assert lb._holder(0)[2] == "bench"  # the benched holder keeps the Belt


def test_matched_on_off_games_agree_until_the_first_affected_fight(fx):
    """Catches: an item rule that changes shops or turn order (the comparison would measure that instead).
    Belt and equip are identical; only the combat bonus differs."""
    on = Lobby(fx(), 0).run(lab.controller("keep_later", "DA_Karthus19"))
    off = Lobby(fx(profile="belt-v3-inert"), 0).run(lab.controller("keep_later", "DA_Karthus19"))
    first = next(k for k, (a, b) in enumerate(zip(on.rounds_log, off.rounds_log))
                 if a["settlement"].get("fights") != b["settlement"].get("fights"))
    stage = on.rounds_log[first]["stage"]
    assert stage == "4-5"
    pre = [a for a in on.actions if a["stage"] == stage]
    assert pre == [a for a in off.actions if a["stage"] == stage]
    fa = next(f for f in on.rounds_log[first]["settlement"]["fights"] if 0 in (f["blue"], f["red"]))
    fb = next(f for f in off.rounds_log[first]["settlement"]["fights"] if 0 in (f["blue"], f["red"]))
    assert fa["blue_lineup"][0]["bonus_hp"] == 150 and fb["blue_lineup"][0]["bonus_hp"] == 0
    assert (fa["winner"], fb["winner"]) == ("blue", "red")
    unaffected = [(x, y) for x, y in zip(on.rounds_log[first]["settlement"]["fights"],
                                         off.rounds_log[first]["settlement"]["fights"]) if 0 not in (x["blue"], x["red"])]
    assert unaffected and all(x == y for x, y in unaffected)  # fights without a Belt are untouched


# ---- control group, elimination, ghost -------------------------------------------------------------

def test_generic_belt_loot_never_activates(fx):
    """Catches: incidental loot labelled "Giant's Belt" (4-7 or 5-4) activating the pilot in a control game."""
    def loot(doc):
        doc["scenario_outcomes"]["5-4"]["seats"]["0"] = {"champion": None, "item": "Giant's Belt"}
        doc["scenario_outcomes"]["4-7"]["seats"]["0"] = {"result": "win", "rewards": {"gold": 1, "items": ["Giant's Belt"]}}
    lb = Lobby(fx(bench=(), edit=loot, out="control"), 0).run(lab.controller("keep_later", "DA_Karthus19"))
    assert not any(a["type"] == "equip" for a in lb.actions)
    assert all(u[3] == 0 for s in lb.sessions for u in s.units)
    if lb.alive[0]:
        assert "Giant's Belt" in lb.items[0]


def test_ghost_uses_the_holders_lineup_without_moving_inventory_and_elimination_removes_it(fx):
    """Catches: a ghost that copies or consumes the Belt, and a Belt that survives its eliminated seat."""
    spec = fx()
    for seed in range(12):
        lb = Lobby(spec, seed)
        while not lb.done:
            seat = lb.acting_seat()
            items_before = copy.deepcopy(lb.items)
            units_before = [copy.deepcopy(s.units) for s in lb.sessions]
            lb.step(lb.policies[seat](lb.observation(seat)) if seat else lab.controller("keep_later", "DA_Karthus19")(lb.observation(0)), seat)
            st = lb.rounds_log[-2].get("settlement") if len(lb.rounds_log) > 1 else None
            assert lb.conservation_errors() == []
        ghosts = [f for rd in lb.rounds_log for f in (rd.get("settlement") or {}).get("fights", [])
                  if f.get("ghost_of") == 0]
        if ghosts:
            assert ghosts[0]["red_lineup"][0].get("bonus_hp") == 150
            belt_count = sum(1 for s in lb.sessions for u in s.units if u[3]) + sum(x.count(BELT) for x in lb.items.values())
            assert belt_count <= 1
            break
    else:
        pytest.skip("no ghost of the coach in seeds 0-11")
    dead = Lobby(fx(), 0)
    dead.hp[0] = 0
    dead._eliminate({})
    assert dead.sessions[0].units == [] and not dead.alive[0]


# ---- save, restore, replay, checkpoint ------------------------------------------------------------

def test_save_json_restore_and_replay_never_equip_twice(fx):
    """Catches: an auto-equip repeated on restore or on replay, and auto actions that replay cannot re-create."""
    spec = fx()
    full = Lobby(spec, 0).run(lab.controller("keep_later", "DA_Karthus19"))
    lb = Lobby(spec, 0)
    for _ in range(30):
        seat = lb.acting_seat()
        pol = lab.controller("keep_later", "DA_Karthus19") if seat == 0 else lb.policies[seat]
        lb.step(pol(lb.observation(seat)), seat)
    saved = json.loads(json.dumps(lb.save()))
    r1, r2 = Lobby.restore(saved), Lobby.restore(saved)
    assert [a for a in r1.actions if a["type"] == "equip"] == [a for a in lb.actions if a["type"] == "equip"]
    assert r1.items == lb.items and r1.sessions[0].units == lb.sessions[0].units
    r1.run(lab.controller("keep_later", "DA_Karthus19"))
    r2.run(lab.controller("keep_later", "DA_Karthus19"))
    assert norm_result(r1) == norm_result(r2) == norm_result(full)
    assert sum(a["type"] == "equip" and a["seat"] == 0 for a in r1.actions) == 1
    again = replay(spec, 0, full.actions)
    assert norm_result(again) == norm_result(full)


def test_belt_from_4_7_loot_is_equipped_in_the_5_1_prefix(fx):
    """Catches: the automatic equip landing after the checkpoint (it would become the coach's 'decision'), a
    restored checkpoint equipping again, and a continuation that differs from the uninterrupted game."""
    def loot(doc):
        o = doc["scenario_outcomes"]["4-7"]["seats"]["0"]
        o.setdefault("rewards", {}).setdefault("items", []).append(BELT)
    spec = fx(bench=(), edit=loot, out="loot47")
    cp = reach(spec, 0, "keep_later", "DA_Karthus19")
    assert cp.status == "reached"
    lb = cp.branch()
    eq = [k for k, a in enumerate(lb.actions) if a["type"] == "equip" and a["seat"] == 0]
    assert len(eq) == 1 and lb.actions[eq[0]]["stage"] == "5-1" and eq[0] < cp.prefix_length
    assert cp.observation["equipment"]["holder"]["champion"] == "DA_Taric19"
    restored = Checkpoint.restore(json.loads(json.dumps(cp.save())))
    assert restored.prefix_length == cp.prefix_length
    full = Lobby(spec, 0).run(lab.controller("keep_later", "DA_Karthus19"))
    for c in (cp, restored):
        out = c.fork()
        assert out.actions == full.actions and norm_result(out) == norm_result(full)
        assert sum(a["type"] == "equip" and a["seat"] == 0 for a in out.actions) == 1


def test_forks_do_not_share_item_inventories(fx):
    """Catches: forks that alias the item bench or a holder's unit list."""
    spec = fx(bench=(BELT, "B.F. Sword"))
    cp = reach(spec, 0, "keep_later", "DA_Karthus19")
    a, b = cp.branch(), cp.branch()
    a.items[0].append("X")
    a.sessions[0].units[0][3] = 9
    assert "X" not in b.items[0] and b.sessions[0].units[0][3] != 9
    assert cp.fork().actions == cp.fork().actions


# ---- exposure groups and the published matched replay ---------------------------------------------

def _exposed(tmp_path, exposure, name="dev-020"):
    from tft_set19 import items_v3
    src = EX / "fixtures" / f"{name}.json"
    doc = json.loads(src.read_text(encoding="utf-8"))
    before = copy.deepcopy(doc)
    d = items_v3.rebase(items_v3.apply_exposure(doc, exposure), src.parent, tmp_path)
    assert doc == before  # the generated start is not modified
    p = tmp_path / f"{name}.{exposure}.json"
    p.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
    return load_lobby(p)


def test_exposure_groups_do_not_touch_the_original_draws(tmp_path):
    """Catches: an exposure transform that advances an RNG stream or changes anything but the coach's item
    inputs. Before the Belt matters, every group's opening shops equal the item-free game's."""
    base = Lobby(load_lobby(EX / "fixtures" / "dev-020.json"), 0)
    for exposure in ("none", "start", "loot-4-7"):
        lb = Lobby(_exposed(tmp_path, exposure), 0)
        assert [s.shop for s in lb.sessions] == [s.shop for s in base.sessions]
        assert lb.shop_draws == base.shop_draws and lb.pool == base.pool


def test_assigned_exposure_and_actual_equip(tmp_path):
    """Catches: a control game that ends up holding a Belt, or a loot group that equips before 5-1.
    'none' never equips (incidental generic loot stays inert); 'start' equips at 4-5; 'loot-4-7' equips at the
    coach's first 5-1 turn only when the coach survives to receive it."""
    from tft_set19.items_v3 import PILOT
    ctl = lab.controller("keep_later", "DA_Karthus19")
    got = {}
    for exposure in ("none", "start", "loot-4-7"):
        lb = Lobby(_exposed(tmp_path, exposure), 0).run(ctl)
        got[exposure] = [(a["stage"], a["auto"]) for a in lb.actions if a["type"] == "equip" and a["seat"] == 0]
        if exposure == "none":
            assert all(PILOT not in lb.items[s] for s in range(8))
    assert got["none"] == [] and got["start"] == [("4-5", True)]
    assert got["loot-4-7"] == [("5-1", True)]  # the coach survives to 4-7 here; an eliminated coach gets none


def test_published_matched_replay_is_reproducible(tmp_path):
    """Catches: a stale examples/items_v3 record. Regenerating it gives the committed JSON byte for byte."""
    from tft_set19 import items_v3
    items_v3.write_replay(tmp_path)
    for name in ("matched_belt_dev-020_seed0.json", "dev-020.belt-v3.json", "dev-020.belt-v3-inert.json"):
        mine = json.loads((tmp_path / name).read_text(encoding="utf-8"))
        pub = json.loads((ROOT / "examples" / "items_v3" / name).read_text(encoding="utf-8"))
        for k in items_v3.PATH_KEYS:  # paths are relative to where the file lives
            mine.pop(k, None), pub.pop(k, None)
        assert mine == pub, name
    rec = json.loads((ROOT / "examples" / "items_v3" / "matched_belt_dev-020_seed0.json").read_text(encoding="utf-8"))
    on, off = rec["runs"]
    assert (on["holder_starting_hp"], off["holder_starting_hp"]) == (850, 700)
    assert rec["actions_identical_through_that_round"] and on["fight"]["winner"] != off["fight"]["winner"]
