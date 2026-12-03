"""Six pre-equipped boards for direct, seeded fights under the bundled Set 19.1 rules."""

from __future__ import annotations

import copy
import hashlib
import json
from functools import cache

from .combat.board import Board, Placement
from .combat.data import DEFAULT_RULES, DEFAULT_UNITS, MissingData, load_rules, load_units, rules_document
from .combat.sim import NotModeled, UnresolvedRule, run_fight
from .lobby import COMBAT_ROSTER, ITEM_PROFILES_PATH, ROOT, item_profile

FRONTLINE = "DA_Taric19"
CARRIES = ("DA_19_Ahri", "DA_Karthus19", "DA_Neeko19")
HOLDERS = ("frontline", "carry")
FEATURE_ORDER = tuple(f"carry:{carry}" for carry in CARRIES) + tuple(f"holder:{role}" for role in HOLDERS)
STAR = 2
COPIES = 3 ** (STAR - 1)
BELT_PROFILE = "belt-v3"
TIMING = "live"


@cache
def _combat_inputs():
    return load_units(), load_rules().with_timing_profile(TIMING), item_profile(BELT_PROFILE)


@cache
def _catalog() -> dict[str, tuple[dict, Board]]:
    units, _, belt = _combat_inputs()
    catalog = {}
    for carry in CARRIES:
        for holder in HOLDERS:
            build_id = f"{carry}--belt-{holder}"
            placements = []
            lineup = []
            for champion in (FRONTLINE, carry):
                spec = COMBAT_ROSTER[champion]
                row, col = spec["hex"]
                unit = {"champion": champion, "star": STAR, "row": row, "col": col}
                if holder == spec["role"]:
                    unit.update(item=belt["component"], bonus_hp=belt["bonus"]["hp"])
                lineup.append(unit)
                placements.append(Placement(champion, STAR, row, col, champion, unit.get("bonus_hp", 0)))
            features = [int(carry == option) for option in CARRIES] + [int(holder == role) for role in HOLDERS]
            build = {"id": build_id, "carry": carry, "holder": holder, "features": features, "units": lineup,
                     "purchase_gold": COPIES * (units[FRONTLINE].cost + units[carry].cost)}
            catalog[build_id] = (build, Board(build_id, placements))
    return catalog


def archive() -> list[dict]:
    """Return independent JSON records, ordered by carry and then Belt holder."""
    return [copy.deepcopy(row) for row, _ in _catalog().values()]


def _registered_board(row: dict) -> Board | None:
    if isinstance(row, dict) and isinstance(row.get("id"), str):
        entry = _catalog().get(row["id"])
        if entry is not None and row == entry[0]:
            return entry[1]
    return None


def duel(blue: dict, red: dict, seed: int) -> str:
    """Run one orientation at trial 0. Supply the complete records returned by archive()."""
    left, right = _registered_board(blue), _registered_board(red)
    if left is None or right is None:
        return "unresolved"
    units, rules, _ = _combat_inputs()
    try:
        result = run_fight(left, right, units, rules, seed=seed, trial=0)
    except (NotModeled, UnresolvedRule, MissingData):
        return "unresolved"
    if result.end_reason == "elimination" and result.winner in ("blue", "red"):
        return result.winner
    if result.end_reason == "mutual_elimination" and result.winner is None:
        return "draw"
    return "unresolved"


@cache
def _profile() -> dict:
    units, rules, belt = _combat_inputs()
    item_source = ROOT / belt["source"]
    evidence = json.loads(item_source.read_text(encoding="utf-8"))
    rules_doc = rules_document()
    inputs = (DEFAULT_RULES, DEFAULT_UNITS, ITEM_PROFILES_PATH, item_source, ROOT / "tft_set19/lobby.py",
              ROOT / "tft_set19/combat/board.py", ROOT / "tft_set19/combat/data.py", ROOT / "tft_set19/combat/sim.py",
              ROOT / "tft_set19/tournament_boards.py")
    costs = {champion: units[champion].cost for champion in (FRONTLINE, *CARRIES)}
    return {
        "id": "set19-19.1-taric-duos-belt-v3",
        "patch": rules_doc["patch"],
        "mode": "direct combat between pre-equipped boards",
        "fielded": {"frontline": FRONTLINE, "carries": list(CARRIES), "units_per_side": 2, "stars_each": STAR,
                    "hex_by_champion": {champion: list(COMBAT_ROSTER[champion]["hex"]) for champion in costs},
                    "placement_order": list(HOLDERS)},
        "budget": {"purchase_gold_ceiling": max(row["purchase_gold"] for row, _ in _catalog().values()),
                   "copies_per_unit": COPIES, "one_star_gold": costs,
                   "purchase_gold_by_carry": {carry: COPIES * (costs[FRONTLINE] + costs[carry]) for carry in CARRIES},
                   "accounting": "Purchase cost of the fielded copies only. Leftover gold has no combat effect."},
        "feature_order": list(FEATURE_ORDER),
        "item": {"profile": belt["id"], "component": belt["component"], "per_board": 1,
                 "holder_choices": list(HOLDERS), "bonus_hp": belt["bonus"]["hp"], "source": belt["source"],
                 "confidence": evidence["confidence"], "unverified": evidence["not_verified"],
                 "application": "Flat current and maximum health at combat start, after star scaling.",
                 "equip_policy": "Boards start equipped. The lobby auto-equip rule for loose Belts runs only in planning."},
        "combat": {
            "engine": "tft_set19.combat.sim.run_fight", "timing_profile": rules.timing_profile,
            "timing_description": rules_doc["timing_profiles"][TIMING]["description"],
            "trial": 0, "seed_streams": "Independent crit streams keyed by seed, trial, side, row and column.",
            "sides": "Each call plays the specified orientation. Mirror matches also use the native side order.",
            "results": {"blue": "Blue eliminated red.", "red": "Red eliminated blue.",
                        "draw": "Native mutual elimination.",
                        "unresolved": "Timeout, unsupported board, missing combat data or unresolved mechanic."},
            "trait_policy": "Native trait validation runs on every duel. An active trait is unsupported.",
            "assumed_rules": {k: v["value"] for k, v in rules_doc["rules"].items() if v["status"] == "assumption"},
            "rule_status": rules.statuses,
            "unit_stat_alternatives": {f"{champion}.{stat}": {"used": units[champion].stats[stat],
                                                              "alternatives": list(alts)}
                                       for champion in costs for stat, alts in units[champion].stat_alternatives.items()
                                       if alts},
        },
        "input_hash_method": "SHA-256 of file bytes with CRLF normalized to LF",
        "input_sha256": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                         for p in inputs},
    }


def profile() -> dict:
    """Return a fresh, JSON-friendly description of the archive and native fight inputs."""
    return copy.deepcopy(_profile())
