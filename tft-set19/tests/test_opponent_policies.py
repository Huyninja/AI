"""Scripted opponent policies: legal choices, determinism and the end of every planning phase."""

import copy
import itertools

import pytest

from tft_set19.episode import Episode, load_episode
from tft_set19.opponent_policies import (
    OBSERVATION_KEYS, SEATS, PolicyError, ScriptedPolicy, SeatConfig, make_policy, seat_policies, stage_key,
)

from .conftest import ROOT

MAIN = ROOT / "episodes" / "ahri_pair_vs_taric3_4-5_to_4-6.json"
CONTROL = ROOT / "episodes" / "ahri_pair_control_vs_neeko2_4-5_to_4-6.json"
AHRI = "DA_19_Ahri"
HOLD, REFRESH, XP, LOCK, UNLOCK, CONT = ({"type": t} for t in ("hold", "refresh", "buy_xp", "lock", "unlock", "continue"))


def public(obs):
    """Only the documented observation keys reach a policy."""
    return {k: obs[k] for k in OBSERVATION_KEYS}


def drive(policy, path=MAIN, variant="base", episode=0, patch=None, max_planning_steps=200):
    """Play one episode with ``policy`` as the player. Returns the action log and steps per planning phase."""
    ep = Episode(load_episode(path, variant, patch), 19, episode)
    log, steps, n = [], [], 0
    while not ep.done:
        obs = ep.observation()
        a = policy(public(obs))
        assert any(a is x for x in obs["legal_actions"]), f"{policy.name} returned an unlisted action {a}"
        log.append(dict(a))
        ep.step(a)
        n += 1
        if a["type"] in ("hold", "continue"):
            steps.append(n)
            n = 0
        assert n <= max_planning_steps, f"{policy.name} did not end planning"
    return log, steps, ep


def obs(stage="4-5", gold=30, level=8, phase="planning", board=None, bench=None, shop=None, legal=None, hp=40):
    """A synthetic observation in the public contract."""
    shop = shop if shop is not None else [{"slot": i, "champion": None} for i in range(5)]
    if legal is None:
        legal = [HOLD] + ([REFRESH] if gold >= 2 else []) + [
            {"type": "buy", "slot": s["slot"], "champion": s["champion"]} for s in shop if s.get("buyable")
        ] + ([XP] if gold >= 4 and level < 10 else []) + [LOCK]
    return {"stage": stage, "phase": phase, "gold": gold, "level": level, "hp": hp,
            "board": board if board is not None else [{"champion": AHRI, "star": 1, "location": "board", "items": 0}],
            "bench": bench if bench is not None else [], "shop_slots": shop, "legal_actions": legal}


def offer(slot, champ, price, gold, combines=False, fits=True):
    return {"slot": slot, "champion": champ, "price": price, "affordable": gold >= price, "fits": fits,
            "buyable": gold >= price and fits, "combines_on_buy": combines}


def test_seven_seats_from_a_few_strategies():
    assert len(SEATS) == 7
    strategies = {c.strategy for c in SEATS.values()}
    assert strategies == {"econ", "tempo_level", "reroll", "all_in"}
    assert all(isinstance(p, ScriptedPolicy) for p in seat_policies().values())


@pytest.mark.parametrize("seat", sorted(SEATS))
def test_every_choice_is_listed_and_planning_ends_in_real_episodes(seat):
    pol = make_policy(seat)
    for path, variant, k in [(MAIN, "base", 0), (MAIN, "base", 1), (MAIN, "ahri_contested", 2),
                             (MAIN, "ahri_sold_out", 3), (CONTROL, "base", 4)]:
        log, steps, ep = drive(pol, path, variant, k)
        assert ep.phase in ("done", "eliminated")
        assert log.count(HOLD) == len(ep.settlements)  # one hold per fought round
        for e in ep.ledger:  # every paid action kept gold non-negative
            assert e["gold_after"] >= 0


@pytest.mark.parametrize("seat", sorted(SEATS))
def test_runs_are_deterministic(seat):
    a = drive(make_policy(seat), MAIN, "base", 1)
    b = drive(make_policy(seat), MAIN, "base", 1)
    assert a[0] == b[0] and a[2].result() == b[2].result()
    o = Episode(load_episode(MAIN), 19, 1).observation()
    pol = make_policy(seat)
    first = pol(public(o))
    assert all(pol(public(copy.deepcopy(o))) == first for _ in range(5))


def test_policies_read_only_the_public_keys():
    o = public(Episode(load_episode(MAIN), 19, 0).observation())
    for pol in seat_policies().values():
        pol(o)
        for k in OBSERVATION_KEYS:
            with pytest.raises(KeyError):
                pol({x: v for x, v in o.items() if x != k})


def test_checkpoint_and_end_of_episode():
    for pol in seat_policies().values():
        assert pol(obs(phase="combat_settled", legal=[CONT])) == CONT
        with pytest.raises(PolicyError):
            pol(obs(legal=[]))


# ---- strategy behaviour on synthetic observations -----------------------------------------------

def test_econ_keeps_the_interest_floor():
    pol = make_policy("seat1_econ_cap")
    assert pol(obs(stage="4-5", gold=50, level=8)) == HOLD           # buying XP would drop below 50
    assert pol(obs(stage="4-5", gold=54, level=8)) == XP             # 54 - 4 = 50
    pair = [offer(0, AHRI, 4, 52)]
    assert pol(obs(gold=52, level=9, shop=pair)) == HOLD             # 52 - 4 < 50
    pair = [offer(0, AHRI, 4, 60)]
    assert pol(obs(gold=60, level=9, shop=pair))["type"] == "buy"


def test_tempo_levels_on_schedule_then_rolls_to_its_floor():
    pol = make_policy("seat2_fast8")
    assert pol(obs(stage="3-5", gold=40, level=6)) == XP             # plan says 7 from 3-2
    assert pol(obs(stage="3-5", gold=40, level=7)) == HOLD           # 8 only from 4-1; no rolling before 4-2
    assert pol(obs(stage="4-1", gold=40, level=7)) == XP
    assert pol(obs(stage="4-2", gold=22, level=8)) == REFRESH        # 22 - 2 = 20 floor
    assert pol(obs(stage="4-2", gold=21, level=8)) == HOLD


def test_reroll_collects_only_cheap_pairs_and_slow_rolls():
    pol = make_policy("seat3_cheap_reroll")
    bench = [{"champion": "DA_Lux19", "star": 1, "location": "bench", "items": 0}]
    cheap = [offer(0, "DA_Lux19", 2, 40), offer(1, "DA_Xayah19", 4, 40)]
    assert pol(obs(stage="2-5", gold=40, level=6, bench=bench, shop=cheap)) == {"type": "buy", "slot": 0, "champion": "DA_Lux19"}
    dear = [offer(0, AHRI, 4, 40)]
    assert pol(obs(stage="2-5", gold=40, level=6, shop=dear)) == REFRESH  # Ahri pair is above its price cap
    assert pol(obs(stage="2-5", gold=31, level=6, shop=dear)) == HOLD


def test_all_in_rolls_to_zero_only_at_its_stage():
    pol = make_policy("seat5_all_in_4_5")
    assert pol(obs(stage="4-4", gold=60, level=8)) == HOLD
    assert pol(obs(stage="4-5", gold=2, level=8)) == REFRESH
    assert pol(obs(stage="4-6", gold=60, level=8)) == HOLD


def test_contest_seat_buys_ahri_locks_when_short_and_stops_when_complete():
    pol = make_policy("seat6_ahri_contest")
    ahri = [offer(0, AHRI, 4, 3)]
    assert pol(obs(stage="4-5", gold=3, level=8, shop=ahri)) == LOCK
    locked = obs(stage="4-5", gold=3, level=8, shop=ahri, legal=[HOLD, REFRESH, XP, UNLOCK])
    assert pol(locked) == HOLD                                        # already locked: no lock loop, no roll
    ahri = [offer(0, AHRI, 4, 20)]
    assert pol(obs(stage="4-5", gold=20, level=8, shop=ahri))["type"] == "buy"
    three = [{"champion": AHRI, "star": 2, "location": "board", "items": 0}]
    assert pol(obs(stage="4-5", gold=40, level=8, board=three)) == HOLD  # 3 copies: stops rolling


def test_level9_greedy_never_rolls():
    pol = make_policy("seat7_level9_greedy")
    assert pol(obs(stage="4-5", gold=10, level=8)) == XP
    assert pol(obs(stage="4-5", gold=100, level=9)) == HOLD


def test_refresh_or_buy_xp_are_never_chosen_when_unlisted():
    for pol in seat_policies().values():
        for stage, gold, level in itertools.product(("2-1", "4-2", "4-5", "5-1"), (0, 1, 3, 30, 80), (5, 8, 9)):
            o = obs(stage=stage, gold=gold, level=level, legal=[HOLD])
            assert pol(o) is o["legal_actions"][0]


# ---- termination on a toy planning model ----------------------------------------------------

class ToyPlanning:
    """Minimal planning loop in the public contract: paid actions cost gold, a refresh redraws a fixed rotation
    of offers, a lock toggles. Used to check that every seat reaches hold from any gold, level and stage."""

    ROTATION = [AHRI, "DA_Lux19", "DA_Swain19", "DA_Xayah19", "DA_Syndra19", "DA_Taric19"]
    PRICE = {AHRI: 4, "DA_Lux19": 2, "DA_Swain19": 3, "DA_Xayah19": 4, "DA_Syndra19": 3, "DA_Taric19": 1}

    def __init__(self, stage, gold, level):
        self.stage, self.gold, self.level, self.locked, self.k = stage, gold, level, False, 0
        self.units = [{"champion": AHRI, "star": 1, "location": "board", "items": 0},
                      {"champion": AHRI, "star": 1, "location": "bench", "items": 0}]
        self.shop = self._draw()

    def _draw(self):
        self.k += 1
        return [self.ROTATION[(self.k + i) % len(self.ROTATION)] for i in range(5)]

    def observation(self):
        ones = sum(1 for u in self.units if u["champion"] == AHRI and u["star"] == 1)
        slots = []
        for i, c in enumerate(self.shop):
            if c is None:
                slots.append({"slot": i, "champion": None})
            else:
                slots.append(offer(i, c, self.PRICE[c], self.gold, combines=(c == AHRI and ones >= 2)))
        legal = [HOLD] + ([REFRESH] if self.gold >= 2 else []) + [
            {"type": "buy", "slot": s["slot"], "champion": s["champion"]} for s in slots if s.get("buyable")
        ] + ([XP] if self.gold >= 4 and self.level < 10 else []) + [UNLOCK if self.locked else LOCK]
        return {"stage": self.stage, "phase": "planning", "gold": self.gold, "level": self.level, "hp": 50,
                "board": [u for u in self.units if u["location"] == "board"],
                "bench": [u for u in self.units if u["location"] == "bench"], "shop_slots": slots,
                "legal_actions": legal}

    def step(self, a):
        t = a["type"]
        if t == "refresh":
            self.gold -= 2
            self.shop, self.locked = self._draw(), False
        elif t == "buy_xp":
            self.gold -= 4
            self.level = min(10, self.level + 1)
        elif t in ("lock", "unlock"):
            self.locked = t == "lock"
        elif t == "buy":
            c = self.shop[a["slot"]]
            self.gold -= self.PRICE[c]
            self.shop[a["slot"]] = None
            self.units.append({"champion": c, "star": 1, "location": "bench", "items": 0})
            ones = [u for u in self.units if u["champion"] == c and u["star"] == 1]
            if len(ones) >= 3:
                for u in ones[:3]:
                    self.units.remove(u)
                self.units.append({"champion": c, "star": 2, "location": "board", "items": 0})


@pytest.mark.parametrize("seat", sorted(SEATS))
def test_planning_ends_from_any_gold_level_and_stage(seat):
    pol = make_policy(seat)
    for stage, gold, level in itertools.product(("2-1", "3-2", "4-1", "4-2", "4-5", "4-6", "5-3"),
                                                (0, 1, 2, 5, 13, 30, 51, 99), (4, 6, 8, 9)):
        env = ToyPlanning(stage, gold, level)
        for n in range(gold + 3):  # each paid action costs >= 1 gold; a lock costs 0 but cannot repeat
            o = env.observation()
            a = pol(o)
            assert any(a is x for x in o["legal_actions"])
            if a == HOLD:
                break
            env.step(a)
        else:
            pytest.fail(f"{seat} did not hold from {stage}, {gold} gold, level {level}")
        assert env.gold >= 0


def test_custom_config_and_stage_order():
    assert stage_key("4-10") > stage_key("4-9") > stage_key("3-7")
    cfg = SeatConfig(name="x", strategy="custom", roll_from="4-5", roll_floor=0, targets=(AHRI,))
    pol = make_policy(cfg)
    assert pol(obs(stage="4-5", gold=2)) == REFRESH and pol(obs(stage="4-4", gold=40)) == HOLD


def test_sells_a_spare_bench_unit_only_to_make_room_for_a_wanted_offer():
    pol = make_policy("seat6_ahri_contest")
    bench = [{"champion": "DA_Lux19", "star": 1, "location": "bench", "items": 0},
             {"champion": "DA_Swain19", "star": 1, "location": "bench", "items": 0},
             {"champion": "DA_Swain19", "star": 1, "location": "bench", "items": 0}]
    full = [offer(0, AHRI, 4, 20, fits=False)]
    sells = [{"type": "sell", "location": "bench", "index": k, "champion": u["champion"], "star": 1}
             for k, u in enumerate(bench)]
    o = obs(stage="4-5", gold=20, level=8, bench=bench, shop=full, legal=[HOLD, REFRESH, XP, LOCK] + sells)
    assert pol(o) is sells[0]                      # Lux is the only spare: Swain is a pair
    no_spare = obs(stage="4-5", gold=20, level=8, bench=bench[1:], shop=full, legal=[HOLD, REFRESH, XP, LOCK] + sells[1:])
    assert pol(no_spare) == REFRESH                # nothing spare: keeps rolling instead
    room = [offer(0, AHRI, 4, 20)]
    assert pol(obs(stage="4-5", gold=20, level=8, bench=bench, shop=room))["type"] == "buy"  # fits: no sale


def test_fields_into_empty_hexes_and_upgrades_but_never_loops():
    pol = make_policy("seat1_econ_cap")
    f1 = {"type": "field", "index": 0, "champion": "DA_Karthus19", "star": 1, "hex": [1, 3], "replaces": None}
    f2 = {"type": "field", "index": 1, "champion": "DA_Neeko19", "star": 2, "hex": [1, 3], "replaces": None}
    assert pol(obs(gold=10, legal=[HOLD, LOCK, f1, f2])) is f2          # the higher star fills the empty hex
    up = {"type": "field", "index": 0, "champion": AHRI, "star": 2, "hex": [1, 3],
          "replaces": {"champion": "DA_Neeko19", "star": 1}}
    side = {"type": "field", "index": 1, "champion": "DA_Karthus19", "star": 1, "hex": [1, 3],
            "replaces": {"champion": "DA_Neeko19", "star": 1}}
    assert pol(obs(gold=10, legal=[HOLD, LOCK, side, up])) is up        # a swap only for a higher star
    assert pol(obs(gold=10, legal=[HOLD, LOCK, side])) == HOLD           # equal star: no swap, so no loop
