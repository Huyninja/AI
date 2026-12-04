"""Dated full-board profile resolved through the existing pinned combat snapshot."""

from __future__ import annotations

import copy
import json

from . import balance
from .balance import BalanceError


LAUNCH = balance.LAUNCH
DECEMBER = "19.1-2026-12-02"
BASE_PROFILE = "flex-v2-board"
DATED_PROFILE = "flex-v2-board-dec02"
BOARD_PROFILES = (BASE_PROFILE, DATED_PROFILE)
VERSIONS = (LAUNCH, DECEMBER)
OVERLAY = "combatdata/set19_units_board_dec02.json"
FLAT_SURVIVORS = "flat_survivors"
PLAYER_DAMAGE_SOURCE = "https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-16-1/"


def damage_stamp(spec):
    if getattr(spec, "player_damage", None) != FLAT_SURVIVORS:
        return {}
    return {"player_damage": FLAT_SURVIVORS, "player_damage_status": "historical_carry_forward",
            "player_damage_source": PLAYER_DAMAGE_SOURCE}


def select(profile, version):
    if version is None:
        return profile
    if version not in VERSIONS or profile not in BOARD_PROFILES:
        raise BalanceError(f"full-board balance {version!r} requires a supported version and base board profile")
    return BASE_PROFILE if version == LAUNCH else DATED_PROFILE


def stamp(profile_name):
    if profile_name != DATED_PROFILE:
        return {}
    # The profile's unit file is read and hashed by the same immutable snapshot that ran the fight.
    from . import four_unit_v2 as v
    with v.pinned():
        source = v._snapshot()["docs"][OVERLAY]
        return dict(source["balance_identity"])


def expected_files():
    """Derive the small unit override and its profile descriptor from the repository's canonical launch and dated data."""
    from .combat.data import load_units
    root = balance.ROOT
    base_file = root / "combatdata" / "set19_units.json"
    base = json.loads(base_file.read_text(encoding="utf-8"))
    transformed = balance.apply(load_units(base_file), DECEMBER)
    changes = balance.changes(DECEMBER)
    records = {}
    for champion, fields in changes.items():
        record = copy.deepcopy(base["units"][champion])
        for key, change in fields.items():
            if key.startswith("ability.params."):
                name = key.split(".")[-1]
                record["ability"]["params"][name] = transformed[champion].ability_params[name]
            elif key.startswith("stats."):
                name = key.split(".")[-1]
                record["stats"][name]["value"] = transformed[champion].stats[name]
            record.setdefault("dated_changes", {})[key] = {k: copy.deepcopy(change[k]) for k in ("was", "value", "quote", "stars")}
        records[champion] = record
    units = {"schema": base["schema"], "patch": base["patch"], "data_version": base["data_version"],
             "balance_identity": balance.identity(DECEMBER), "source": balance.document()["versions"][DECEMBER]["source"],
             "note": "The original tooltip text and launch source notes are preserved. The dated numeric changes below are used in combat.",
             "units": records}
    profiles = json.loads((root / "combatdata" / "set19_flex_v2.json").read_text(encoding="utf-8"))
    profile = copy.deepcopy(profiles["profiles"][BASE_PROFILE])
    profile["purpose"] = "Full-board Set 19 combat with Riot's December 2 balance update and the launch board rules."
    profile["set"]["unit_files"].append(OVERLAY)
    return units, profile
