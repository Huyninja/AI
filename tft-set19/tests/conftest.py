import copy
import json
from pathlib import Path

import pytest

from tft_set19.ruleset import build_ruleset, load_ruleset
from tft_set19.scenario import scenario_from_raw

ROOT = Path(__file__).resolve().parent.parent
MIDGAME = ROOT / "scenarios" / "midgame_ahri_syndra.json"
TIBBERS = ROOT / "scenarios" / "tibbers_quest.json"
TINY_RULESET = ROOT / "tests" / "fixtures" / "tiny_ruleset.json"
TINY_SCENARIO = ROOT / "tests" / "fixtures" / "tiny_exact_scenario.json"
REAL_MANIFEST = ROOT / "rulesets" / "set19_patch19_1.json"

AHRI = "DA_19_Ahri"
SYNDRA = "DA_Syndra19"
TIBBERS_ID = "DA_Tibbers19"
ANNIE = "DA_Annie19"

# Declared statistical tolerance for sampling-vs-exact comparisons: |estimate - exact| <= Z_TOL standard errors.
Z_TOL = 4.0


@pytest.fixture(scope="session")
def rs():
    return load_ruleset()


def midgame_raw():
    return json.loads(MIDGAME.read_text(encoding="utf-8"))


def tibbers_raw():
    return json.loads(TIBBERS.read_text(encoding="utf-8"))


def make(raw, rs=None, **kw):
    """Build a scenario from a raw dict; ``rs`` defaults to the real ruleset."""
    return scenario_from_raw(copy.deepcopy(raw), path=MIDGAME, ruleset=rs or load_ruleset(), **kw)


def base_raw(**player):
    """A minimal valid midgame-style scenario: level 7, no holdings, one 'now' phase, Ahri target."""
    raw = {
        "name": "unit-test",
        "player": {"level": 7, "xp": 0, "gold": 50, "bench_free_slots": 5, "holdings": []},
        "lobby": {},
        "current_shop": {"offers": []},
        "timeline": {"phases": [{"label": "now"}]},
        "branches": [
            {"name": "b", "target": {"champion": AHRI, "owned_copies_goal": 1}, "plan": []}
        ],
    }
    raw["player"].update(player)
    return raw


def synthetic_ruleset(champs, bags, odds, *, slots=1, refresh_cost=1, rules=None, unlocks=None):
    """champs: list of (id, tier, price). bags: {tier: copies}. odds: {level: [t1..t5]}."""
    manifest = json.loads(TINY_RULESET.read_text(encoding="utf-8"))
    r = manifest["rules"]
    for t in range(1, 6):
        r[f"bag_size.tier_{t}"] = {"value": bags.get(t, 1), "status": "assumption", "source": "test"}
    r["shop_slots"] = {"value": slots, "status": "assumption", "source": "test"}
    r["refresh_cost"] = {"value": refresh_cost, "status": "assumption", "source": "test"}
    for k, v in (rules or {}).items():
        r[k] = {"value": v, "status": "assumption", "source": "test"}
    champ_doc = {"version": "syn", "data": {c: {"id": c, "name": c, "tier": t, "cost": p} for c, t, p in champs}}
    unlock_doc = {"version": "syn", "data": unlocks or {}}
    shop_doc = {
        "version": "syn",
        "data": {
            "Shop": [
                {"level": lv, "dropRatesByTier": [{"cost": t, "rate": x} for t, x in zip(range(1, 6), row)]}
                for lv, row in odds.items()
            ]
        },
    }
    return build_ruleset(
        name="synthetic", patch="test", data_version="syn",
        champion_json=champ_doc, unlock_json=unlock_doc, shop_json=shop_doc, rules_json=r,
    )
